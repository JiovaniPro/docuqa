import asyncio
import logging
import secrets
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app import chat, config, db, ingest, workspaces
from app.access import collection_id, limiter, presented, query
from app.agent import api, backstage, followups, graph, memory, profiles

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


async def cleanup_forever():
    """Au démarrage puis à intervalle régulier : supprime les espaces expirés."""
    while True:
        try:
            await asyncio.to_thread(workspaces.cleanup)
        except Exception:
            logging.exception("Nettoyage des espaces expirés impossible")
        await asyncio.sleep(config.CLEANUP_INTERVAL_HOURS * 3600)


async def followups_forever():
    """Prépare à intervalle régulier les relances dues (toujours soumises à validation)."""
    while True:
        try:
            await asyncio.to_thread(followups.run_due)
        except Exception:
            logging.exception("Passage des relances impossible")
        await asyncio.sleep(config.FOLLOWUP_INTERVAL_MINUTES * 60)


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.migrate()
    memory.setup()  # tables du checkpointer LangGraph
    with db.connect() as conn:
        if count := db.fail_interrupted(conn):
            logging.warning("%d document(s) interrompu(s) passé(s) en erreur", count)
    with db.connect() as conn:
        if count := db.fail_interrupted_runs(conn):
            logging.warning("%d tour(s) d'agent interrompu(s)", count)
    tasks = [asyncio.create_task(cleanup_forever())]
    if config.FOLLOWUP_INTERVAL_MINUTES > 0:
        tasks.append(asyncio.create_task(followups_forever()))
    yield
    for task in tasks:
        task.cancel()


app = FastAPI(title="DocuQA", lifespan=lifespan)

app.state.limiter = limiter


@app.exception_handler(RateLimitExceeded)
def too_many_requests(request, exc):
    return JSONResponse(
        {"detail": "Trop de requêtes depuis votre adresse. Réessayez plus tard."}, status_code=429
    )


CONTACT_MAX_BYTES = 16 * 1024  # un message de 2 000 caractères tient largement


@app.middleware("http")
async def require_access_code(request, call_next):
    """Toutes les routes /api exigent X-Access-Code, sauf /api/health et la page contact (publique)."""
    path = request.url.path
    public_route = path == "/api/health" or path.startswith("/api/contact/")
    if path.startswith("/api/") and not public_route:
        given = request.headers.get("x-access-code", "").encode("latin-1")
        # compare_digest : durée constante, pour ne pas laisser deviner le code caractère par caractère.
        if not config.ACCESS_CODE or not secrets.compare_digest(given, config.ACCESS_CODE.encode()):
            return JSONResponse({"detail": "Code d'accès invalide."}, status_code=401)
    # Refus avant lecture d'un corps manifestement trop gros (marge pour l'enveloppe multipart).
    length = request.headers.get("content-length", "")
    if path.startswith("/api/contact/") and length.isdigit() and int(length) > CONTACT_MAX_BYTES:
        return JSONResponse({"detail": "Message trop long."}, status_code=413)
    if length.isdigit() and int(length) > ingest.MAX_BYTES + 64 * 1024:
        return JSONResponse(
            {"detail": f"Fichier trop volumineux (max {config.MAX_UPLOAD_MB} Mo)."}, status_code=413
        )
    return await call_next(request)


def enable_cors(application: FastAPI, origin: str) -> None:
    """CORS : seul le domaine indiqué peut appeler l'API depuis une page web d'une autre origine."""
    if origin:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=[origin],
            allow_methods=["GET", "POST", "PUT", "DELETE"],
            allow_headers=["Content-Type", "X-Access-Code", "X-Workspace-Token", "X-Conversation-Token"],
        )


# Ajouté après le contrôle du code, donc exécuté avant : la requête préliminaire OPTIONS passe.
enable_cors(app, config.CORS_ORIGIN)


@app.exception_handler(ingest.Rejected)
@app.exception_handler(workspaces.Refused)
@app.exception_handler(graph.DecisionRefused)
def rejected(request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=exc.status)


@app.get("/api/health")
def health():
    try:
        with db.connect() as conn:
            conn.execute("SELECT 1")
    except Exception:
        logging.exception("Health check DB")
        return JSONResponse({"status": "degraded", "db": "error"}, status_code=503)
    return {"status": "ok", "db": "ok"}


def public(row: dict) -> dict:
    limit = None if row["is_demo"] else config.WORKSPACE_MAX_DOCUMENTS
    return {**row, "max_documents": limit}


@app.get("/api/limits")
def limits():
    return {"ttl_days": config.WORKSPACE_TTL_DAYS, "max_documents": config.WORKSPACE_MAX_DOCUMENTS}


@app.get("/api/collections")
def list_collections(request: Request):
    return [public(row) for row in workspaces.visible(presented(request))]


class NewWorkspace(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=60)
    accept_terms: Literal[True]  # l'avertissement de confidentialité est obligatoire


@app.post("/api/workspaces", status_code=201)
def create_workspace(request: Request, body: NewWorkspace):
    return public(workspaces.create(body.name, get_remote_address(request)))


@app.delete("/api/workspaces/{slug}", status_code=204)
def delete_workspace(slug: str, request: Request):
    workspaces.delete(collection_id(slug, request, write=True))


@app.get("/api/collections/{slug}/documents")
def list_documents(slug: str, request: Request):
    return query(
        "SELECT id, filename, status, error, pages, created_at FROM documents"
        " WHERE collection_id = %s ORDER BY id",
        (collection_id(slug, request),),
    )


@app.post("/api/collections/{slug}/documents", status_code=202)
@limiter.limit(lambda: config.UPLOAD_RATE_LIMIT)
def upload_document(request: Request, slug: str, file: UploadFile, background: BackgroundTasks):
    cid = collection_id(slug, request, write=True)
    filename = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1]  # jamais de chemin
    data = file.file.read(ingest.MAX_BYTES + 1)  # +1 octet suffit à détecter le dépassement
    document_id = ingest.register(cid, filename, data)
    # La réponse part tout de suite ; l'ingestion continue après, le client suit le statut.
    background.add_task(ingest.process, document_id, filename, data)
    return {"id": document_id, "filename": filename, "status": "processing"}


@app.delete("/api/documents/{document_id}", status_code=204)
def delete_document(document_id: int, request: Request):
    unknown = HTTPException(404, "Document inconnu.")
    rows = query(
        "SELECT c.slug FROM documents d JOIN collections c ON c.id = d.collection_id WHERE d.id = %s",
        (document_id,),
    )
    if not rows:
        raise unknown
    try:
        collection_id(rows[0]["slug"], request, write=True)
    except HTTPException as exc:
        raise unknown if exc.status_code == 404 else exc
    # Les chunks partent avec le document (ON DELETE CASCADE).
    query("DELETE FROM documents WHERE id = %s RETURNING id", (document_id,))


@app.get("/api/agent-profiles/{slug}")
def read_agent_profile(slug: str, request: Request) -> profiles.Profile:
    return profiles.get(collection_id(slug, request))


@app.put("/api/agent-profiles/{slug}")
def update_agent_profile(slug: str, request: Request, body: profiles.Profile) -> profiles.Profile:
    # write=True : le profil d'une démo, partagé par tous les visiteurs, ne se modifie que par le seed.
    return profiles.save(collection_id(slug, request, write=True), body)


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=8000)


class ChatRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    question: str = Field(min_length=1, max_length=1000)
    history: list[Message] = Field(default_factory=list, max_length=100)


@app.post("/api/collections/{slug}/chat")
@limiter.limit(lambda: config.CHAT_RATE_LIMIT)
def chat_with_collection(request: Request, slug: str, body: ChatRequest):
    cid = collection_id(slug, request)  # 404 avant d'ouvrir le flux
    return StreamingResponse(
        chat.stream(cid, body.question, [m.model_dump() for m in body.history]),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},  # ni tampon ni compression
    )


app.include_router(api.router)  # page contact et back-office de l'agent
app.include_router(backstage.router)  # les coulisses d'une démo
