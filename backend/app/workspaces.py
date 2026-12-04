"""Espaces personnels sans compte : un jeton secret par espace, des quotas et une expiration."""

import hashlib
import hmac
import logging
import secrets

import psycopg
from psycopg.rows import dict_row

from app import config, db
from app.agent import memory

log = logging.getLogger(__name__)

TOKEN_HEADER = "x-workspace-token"
MAX_TOKENS = 50  # un navigateur ne présente jamais plus de jetons que cela
DAILY_LIMIT = "La démo a atteint sa limite du jour, réessayez demain."
_LOCK = 20_260_001  # verrou Postgres : les créations d'espaces passent une par une


class Refused(Exception):
    """Demande refusée pour cause de limite ; le message est affichable."""

    def __init__(self, message: str, status: int = 429):
        super().__init__(message)
        self.status = status


def token_hash(token: str) -> str:
    # Empreinte : calcul à sens unique. Une fuite de la base ne livre aucun jeton utilisable. SHA-256
    # simple suffit ici, car le jeton est tiré au hasard sur 256 bits : rien à deviner par essais.
    return hashlib.sha256(token.encode()).hexdigest()


def ip_hash(ip: str) -> str:
    # HMAC avec un secret du serveur : une simple empreinte d'IPv4 se retrouverait en essayant toutes
    # les adresses possibles.
    key = (config.IP_HASH_SECRET or config.ACCESS_CODE).encode()
    return hmac.new(key, ip.encode(), hashlib.sha256).hexdigest()


def hashes_from(header: str) -> list[str]:
    """Empreintes des jetons présentés (un, ou plusieurs séparés par des virgules)."""
    tokens = [t.strip() for t in header.split(",") if t.strip()]
    return [token_hash(t) for t in tokens[:MAX_TOKENS]]


def owns(stored_hash: str | None, presented: list[str]) -> bool:
    return bool(stored_hash) and any(secrets.compare_digest(stored_hash, h) for h in presented)


def visible(presented: list[str]) -> list[dict]:
    """Les démos, plus les seuls espaces non expirés dont on présente le jeton."""
    with db.connect() as conn:
        rows = conn.cursor(row_factory=dict_row).execute(
            "SELECT slug, name, is_demo, created_at, expires_at FROM collections"
            " WHERE is_demo OR (token_hash = ANY(%s) AND expires_at > now())"
            " ORDER BY is_demo DESC, name",
            (presented,),
        ).fetchall()
    return rows


def create(name: str, ip: str) -> dict:
    """Crée un espace et renvoie son jeton, qui ne pourra plus jamais être relu."""
    token = secrets.token_urlsafe(32)  # 256 bits aléatoires
    slug = f"esp-{secrets.token_hex(8)}"
    who = ip_hash(ip)
    with db.connect() as conn:  # une transaction : compter puis insérer sans course entre visiteurs
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (_LOCK,))
        mine = conn.execute(
            "SELECT count(*) FROM workspace_creations"
            " WHERE ip_hash = %s AND created_at > now() - interval '1 day'",
            (who,),
        ).fetchone()[0]
        if mine >= config.WORKSPACE_CREATIONS_PER_IP:
            raise Refused(
                f"Vous avez déjà créé {config.WORKSPACE_CREATIONS_PER_IP} espaces en 24 heures."
                " Réessayez demain."
            )
        active = conn.execute(
            "SELECT count(*) FROM collections WHERE NOT is_demo AND expires_at > now()"
        ).fetchone()[0]
        if active >= config.MAX_ACTIVE_WORKSPACES:
            raise Refused(DAILY_LIMIT)
        row = conn.cursor(row_factory=dict_row).execute(
            "INSERT INTO collections (slug, name, token_hash, expires_at)"
            " VALUES (%s, %s, %s, now() + make_interval(days => %s))"
            " RETURNING slug, name, is_demo, created_at, expires_at",
            (slug, name, token_hash(token), config.WORKSPACE_TTL_DAYS),
        ).fetchone()
        conn.execute("INSERT INTO workspace_creations (ip_hash) VALUES (%s)", (who,))
    return {**row, "token": token}


def delete(collection_id: int) -> None:
    # Documents et chunks partent en cascade. Les fichiers envoyés ne sont jamais écrits sur disque :
    # seul leur texte découpé est conservé, dans ces tables.
    with db.connect() as conn:
        conn.execute("DELETE FROM collections WHERE id = %s AND NOT is_demo", (collection_id,))
    memory.purge_orphans()  # les états de l'agent contiennent les messages des prospects


def cleanup() -> int:
    """Supprime les espaces expirés et les traces devenues inutiles."""
    with db.connect() as conn:
        count = conn.execute(
            "DELETE FROM collections WHERE NOT is_demo AND expires_at <= now()"
        ).rowcount
        conn.execute("DELETE FROM workspace_creations WHERE created_at <= now() - interval '1 day'")
        conn.execute("DELETE FROM daily_usage WHERE day < current_date - 30")
    memory.purge_orphans()
    if count:
        log.info("%d espace(s) expiré(s) supprimé(s)", count)
    return count


# ---------------------------------------------------------------- quotas d'ingestion


def used_today(conn: psycopg.Connection) -> int:
    row = conn.execute("SELECT chunks FROM daily_usage WHERE day = current_date").fetchone()
    return row[0] if row else 0


def reserve_chunks(conn: psycopg.Connection, document_id: int, count: int) -> None:
    """Avant de vectoriser : vérifie le plafond de l'espace puis débite le budget global du jour.

    Dans la transaction de l'appelant : si une limite est atteinte, rien n'est débité.
    """
    row = conn.execute(
        "SELECT c.id, c.is_demo FROM documents d JOIN collections c ON c.id = d.collection_id"
        " WHERE d.id = %s FOR UPDATE OF c",  # deux uploads du même espace passent l'un après l'autre
        (document_id,),
    ).fetchone()
    if row is None or row[1]:  # document supprimé entre-temps, ou démo (chargée par l'administrateur)
        return
    used = conn.execute(
        "SELECT coalesce(sum(chunk_count), 0) FROM documents"
        " WHERE collection_id = %s AND status <> 'error' AND id <> %s",
        (row[0], document_id),
    ).fetchone()[0]
    if used + count > config.WORKSPACE_MAX_CHUNKS:
        raise Refused(
            f"Ce document dépasse la place restante dans votre espace ({count} passages pour"
            f" {config.WORKSPACE_MAX_CHUNKS - used} disponibles).",
            422,
        )
    # Une seule instruction, atomique : le total du jour ne peut pas dépasser le budget.
    debited = conn.execute(
        "INSERT INTO daily_usage (day, chunks) SELECT current_date, %(n)s WHERE %(n)s <= %(max)s"
        " ON CONFLICT (day) DO UPDATE SET chunks = daily_usage.chunks + %(n)s"
        " WHERE daily_usage.chunks + %(n)s <= %(max)s RETURNING chunks",
        {"n": count, "max": config.DAILY_CHUNK_BUDGET},
    ).fetchone()
    if debited is None:
        raise Refused(DAILY_LIMIT)
    conn.execute("UPDATE documents SET chunk_count = %s WHERE id = %s", (count, document_id))
