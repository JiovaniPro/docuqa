"""Ingestion : vérifications, hash, extraction par page, découpage, embeddings, insertion."""

import hashlib
import logging
import re
import zipfile
from io import BytesIO
from pathlib import Path

import docx2txt
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

from app import config, db, llm, workspaces

log = logging.getLogger(__name__)

EXTENSIONS = {".pdf", ".docx", ".md", ".txt"}
MAX_BYTES = config.MAX_UPLOAD_MB * 1024 * 1024
MAX_UNZIPPED = 50 * 1024 * 1024  # un DOCX est une archive : borne sa taille une fois décompressé

# Chunking : on découpe le texte en morceaux assez petits pour que chaque embedding porte sur un
# sujet précis. Le chevauchement répète la fin d'un chunk au début du suivant, pour qu'une phrase
# à la frontière ne soit pas coupée de son contexte. Le splitter coupe d'abord aux paragraphes,
# puis aux lignes, puis aux mots.
splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=150)


class Rejected(Exception):
    """Fichier refusé ou inexploitable ; le message est affichable à l'utilisateur."""

    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def validate(filename: str, data: bytes) -> None:
    if Path(filename).suffix.lower() not in EXTENSIONS:
        raise Rejected("Format non accepté (PDF, DOCX, MD ou TXT uniquement).", 415)
    if len(data) > MAX_BYTES:
        raise Rejected(f"Fichier trop volumineux (max {config.MAX_UPLOAD_MB} Mo).", 413)
    if not data:
        raise Rejected("Fichier vide.")
    check_content(Path(filename).suffix.lower(), data)


def check_content(suffix: str, data: bytes) -> None:
    """L'extension est déclarée par l'envoyeur : on vérifie que le contenu y correspond."""
    if suffix == ".pdf":
        valid = b"%PDF-" in data[:1024]
    elif suffix == ".docx":
        try:
            with zipfile.ZipFile(BytesIO(data)) as archive:
                if sum(item.file_size for item in archive.infolist()) > MAX_UNZIPPED:
                    raise Rejected("Document trop volumineux une fois décompressé.", 413)
                valid = "word/document.xml" in archive.namelist()
        except zipfile.BadZipFile:
            valid = False
    else:
        valid = b"\x00" not in data  # un octet nul trahit un fichier binaire renommé
    if not valid:
        raise Rejected("Le contenu du fichier ne correspond pas à son extension.", 415)


def register(collection_id: int, filename: str, data: bytes) -> int:
    """Valide le fichier et crée la ligne `documents` en statut processing."""
    validate(filename, data)
    # Hash SHA-256 : empreinte du contenu. Même fichier = même empreinte, même sous un autre nom.
    sha256 = hashlib.sha256(data).hexdigest()
    with db.connect() as conn:
        # FOR UPDATE : deux envois simultanés dans le même espace ne peuvent pas dépasser la limite.
        space = conn.execute(
            "SELECT is_demo FROM collections WHERE id = %s FOR UPDATE", (collection_id,)
        ).fetchone()
        private = space is not None and not space[0]
        if private and workspaces.used_today(conn) >= config.DAILY_CHUNK_BUDGET:
            raise Rejected(workspaces.DAILY_LIMIT, 429)
        # Un essai précédent en erreur ne doit pas bloquer un nouvel envoi.
        conn.execute(
            "DELETE FROM documents WHERE collection_id = %s AND sha256 = %s AND status = 'error'",
            (collection_id, sha256),
        )
        row = conn.execute(
            "INSERT INTO documents (collection_id, filename, sha256) VALUES (%s, %s, %s)"
            " ON CONFLICT (collection_id, sha256) DO NOTHING RETURNING id",
            (collection_id, filename, sha256),
        ).fetchone()
        if row is None:
            raise Rejected("Ce fichier existe déjà dans cette collection.", 409)
        count = conn.execute(
            "SELECT count(*) FROM documents WHERE collection_id = %s AND status <> 'error'",
            (collection_id,),
        ).fetchone()[0]
        if private and count > config.WORKSPACE_MAX_DOCUMENTS:
            # L'exception annule la transaction : la ligne insérée disparaît.
            raise Rejected(
                f"Limite atteinte : {config.WORKSPACE_MAX_DOCUMENTS} documents par espace.", 409
            )
    return row[0]


def clean(text: str) -> str:
    text = text.replace("\x00", "").replace("\r\n", "\n")  # Postgres refuse l'octet nul
    text = re.sub(r"[^\S\n]+", " ", text)  # espaces multiples, tabulations, insécables
    text = re.sub(r" ?\n ?", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def extract_pages(filename: str, data: bytes) -> list[str]:
    """Texte page par page. Seul le PDF a de vraies pages ; les autres formats en ont une."""
    suffix = Path(filename).suffix.lower()
    if suffix in (".md", ".txt"):
        try:
            return [clean(data.decode("utf-8-sig"))]
        except UnicodeDecodeError:
            return [clean(data.decode("cp1252", errors="replace"))]  # anciens fichiers Windows
    try:
        if suffix == ".pdf":
            return [clean(page.extract_text()) for page in PdfReader(BytesIO(data)).pages]
        return [clean(docx2txt.process(BytesIO(data)))]
    except Exception as exc:
        log.warning("Extraction impossible (%s)", type(exc).__name__)
        raise Rejected("Fichier illisible ou corrompu.") from exc


def chunk_pages(pages: list[str]) -> list[tuple[int, int, str]]:
    """Renvoie (page, position, contenu). On découpe page par page : une citation = une page."""
    chunks = []
    for number, text in enumerate(pages, start=1):
        for piece in splitter.split_text(text):
            chunks.append((number, len(chunks), piece))
    return chunks


def process(document_id: int, filename: str, data: bytes) -> str:
    """Traite un document enregistré. Ne lève jamais : le résultat est écrit dans son statut."""
    # ponytail: tâche en mémoire ; si le serveur redémarre en cours de route, le document reste
    # "processing" et doit être supprimé à la main. File de tâches persistante si ça arrive.
    try:
        pages = extract_pages(filename, data)
        chunks = chunk_pages(pages)
        if not chunks:
            raise Rejected("Aucun texte extrait (PDF scanné ou document vide ?).")
        with db.connect() as conn:
            workspaces.reserve_chunks(conn, document_id, len(chunks))
        vectors = llm.embed_docs([content for _, _, content in chunks])
        # Une seule transaction : les chunks et le statut "ready" arrivent ensemble, ou pas du tout.
        with db.connect() as conn:
            conn.cursor().executemany(
                "INSERT INTO chunks (document_id, page, position, content, embedding)"
                " VALUES (%s, %s, %s, %s, %s::vector)",
                [
                    (document_id, page, position, content, str(vector))
                    for (page, position, content), vector in zip(chunks, vectors, strict=True)
                ],
            )
            conn.execute(
                "UPDATE documents SET status = 'ready', pages = %s WHERE id = %s",
                (len(pages), document_id),
            )
        log.info("Document %s prêt : %d pages, %d chunks", document_id, len(pages), len(chunks))
        return "ready"
    except Exception as exc:
        if isinstance(exc, (Rejected, llm.LLMUnavailable, workspaces.Refused)):
            message = str(exc)
        else:
            message = "Erreur interne pendant le traitement."
        log.error("Document %s en erreur : %s", document_id, llm.redact(f"{type(exc).__name__}: {exc}"))
        with db.connect() as conn:
            conn.execute(
                "UPDATE documents SET status = 'error', error = %s WHERE id = %s",
                (message, document_id),
            )
        return "error"
