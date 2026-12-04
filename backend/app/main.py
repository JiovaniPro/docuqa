import logging
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

from app import db, ingest

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.migrate()
    yield


app = FastAPI(title="DocuQA", lifespan=lifespan)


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
