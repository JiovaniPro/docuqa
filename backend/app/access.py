"""Contrôle d'accès aux collections et limites de débit, partagés par toutes les routes."""

from fastapi import HTTPException, Request
from psycopg.rows import dict_row
from slowapi import Limiter
from slowapi.util import get_remote_address

from app import db, workspaces

READ_ONLY = "Les collections de démonstration sont en lecture seule."

# Limitation de débit par IP : elle protège le quota gratuit des LLM. request.client.host est la
# vraie IP du visiteur en production, car uvicorn ne croit X-Forwarded-For que venant de Caddy.
# key_style="endpoint" : la limite vaut pour la route, quelle que soit la collection.
# ponytail: compteurs en mémoire, propres à un processus ; Redis si plusieurs workers.
limiter = Limiter(key_func=get_remote_address, key_style="endpoint")


def query(sql: str, params=()) -> list[dict]:
    with db.connect() as conn:
        return conn.cursor(row_factory=dict_row).execute(sql, params).fetchall()


def presented(request: Request) -> list[str]:
    return workspaces.hashes_from(request.headers.get(workspaces.TOKEN_HEADER, ""))


def collection_id(slug: str, request: Request, write: bool = False) -> int:
    """Contrôle d'accès de toutes les routes d'une collection.

    Espace privé sans le bon jeton, expiré ou inexistant : toujours la même réponse 404. Un 403
    confirmerait à un curieux que l'espace existe.
    """
    rows = query(
        "SELECT id, is_demo, token_hash FROM collections"
        " WHERE slug = %s AND (is_demo OR expires_at > now())",
        (slug,),
    )
    if rows and rows[0]["is_demo"]:
        if write:
            raise HTTPException(403, READ_ONLY)
        return rows[0]["id"]
    if rows and workspaces.owns(rows[0]["token_hash"], presented(request)):
        return rows[0]["id"]
    raise HTTPException(404, "Collection inconnue.")


def accessible_ids(request: Request, slug: str | None = None) -> list[int]:
    """La collection demandée, sinon toutes les démos et les espaces dont on présente le jeton."""
    if slug:
        return [collection_id(slug, request)]
    rows = query(
        "SELECT id FROM collections WHERE is_demo OR (token_hash = ANY(%s) AND expires_at > now())",
        (presented(request),),
    )
    return [row["id"] for row in rows]
