import logging
import secrets
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import BackgroundTasks, FastAPI, HTTPException, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, Field

from app import chat, config, db, ingest

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.migrate()
    yield


app = FastAPI(title="DocuQA", lifespan=lifespan)


@app.middleware("http")
async def require_access_code(request, call_next):
    """Toutes les routes /api sauf /api/health exigent l'en-tête X-Access-Code."""
    path = request.url.path
    if path.startswith("/api/") and path != "/api/health":
        given = request.headers.get("x-access-code", "").encode("latin-1")
        # compare_digest : durée constante, pour ne pas laisser deviner le code caractère par caractère.
        if not config.ACCESS_CODE or not secrets.compare_digest(given, config.ACCESS_CODE.encode()):
            return JSONResponse({"detail": "Code d'accès invalide."}, status_code=401)
    return await call_next(request)


@app.exception_handler(ingest.Rejected)
def rejected(request, exc: ingest.Rejected):
    return JSONResponse({"detail": str(exc)}, status_code=exc.status)


def query(sql: str, params: tuple = ()) -> list[dict]:
    with db.connect() as conn:
        return conn.cursor(row_factory=dict_row).execute(sql, params).fetchall()


def collection_id(slug: str) -> int:
    rows = query("SELECT id FROM collections WHERE slug = %s", (slug,))
    if not rows:
        raise HTTPException(404, "Collection inconnue.")
    return rows[0]["id"]


@app.get("/api/health")
def health():
    try:
        with db.connect() as conn:
            conn.execute("SELECT 1")
    except Exception:
        logging.exception("Health check DB")
        return JSONResponse({"status": "degraded", "db": "error"}, status_code=503)
    return {"status": "ok", "db": "ok"}


class NewCollection(BaseModel):
    slug: str = Field(pattern=r"^[a-z0-9-]{1,60}$")
    name: str = Field(min_length=1, max_length=120)


@app.get("/api/collections")
def list_collections():
    return query("SELECT slug, name, created_at FROM collections ORDER BY name")


@app.post("/api/collections", status_code=201)
def create_collection(body: NewCollection):
    rows = query(
        "INSERT INTO collections (slug, name) VALUES (%s, %s)"
        " ON CONFLICT (slug) DO NOTHING RETURNING slug, name, created_at",
        (body.slug, body.name),
    )
    if not rows:
        raise HTTPException(409, "Ce slug est déjà utilisé.")
    return rows[0]


@app.get("/api/collections/{slug}/documents")
def list_documents(slug: str):
    return query(
        "SELECT id, filename, status, error, pages, created_at FROM documents"
        " WHERE collection_id = %s ORDER BY id",
        (collection_id(slug),),
    )


@app.post("/api/collections/{slug}/documents", status_code=202)
def upload_document(slug: str, file: UploadFile, background: BackgroundTasks):
    cid = collection_id(slug)
    filename = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1]  # jamais de chemin
    data = file.file.read(ingest.MAX_BYTES + 1)  # +1 octet suffit à détecter le dépassement
    document_id = ingest.register(cid, filename, data)
    # La réponse part tout de suite ; l'ingestion continue après, le client suit le statut.
    background.add_task(ingest.process, document_id, filename, data)
    return {"id": document_id, "filename": filename, "status": "processing"}


@app.delete("/api/documents/{document_id}", status_code=204)
def delete_document(document_id: int):
    # Les chunks partent avec le document (ON DELETE CASCADE).
    if not query("DELETE FROM documents WHERE id = %s RETURNING id", (document_id,)):
        raise HTTPException(404, "Document inconnu.")


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=8000)


class ChatRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    question: str = Field(min_length=1, max_length=1000)
    history: list[Message] = Field(default_factory=list, max_length=100)


@app.post("/api/collections/{slug}/chat")
def chat_with_collection(slug: str, body: ChatRequest):
    collection_id(slug)  # 404 avant d'ouvrir le flux
    return StreamingResponse(
        chat.stream(slug, body.question, [m.model_dump() for m in body.history]),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},  # ni tampon ni compression
    )
