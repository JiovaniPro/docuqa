"""Routes de l'agent : page contact (publique) et back-office (code d'accès).

Un tour dure plusieurs secondes : la route enregistre, répond 202, et le graphe tourne en tâche de
fond. Le client suit en relisant la conversation.
"""

import logging
import secrets
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from app import config, llm, workspaces
from app.access import accessible_ids, collection_id, limiter, query
from app.agent import graph, qualification

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api")

TOKEN_HEADER = "x-conversation-token"
UNKNOWN_CONVERSATION = "Conversation inconnue."
BUSY_DAY = (
    "Merci pour votre message. Notre assistant a atteint sa limite du jour : le gérant vous répondra."
)


def background(job: graph.Job) -> None:
    try:
        graph.execute(job)
    except Exception as exc:  # déjà inscrit dans agent_runs : visible et relançable au back-office
        log.error("Tour %d en échec : %s", job.run_id, llm.redact(f"{type(exc).__name__}: {exc}"))


# ---------------------------------------------------------------- page contact (publique)


class ContactMessage(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    message: str = Field(min_length=1, max_length=2000)
    conversation_id: int | None = Field(default=None, ge=1, le=2_000_000_000)
    # Champ piège : caché aux humains, rempli par les robots qui complètent tous les champs.
    site_web: str = Field(default="", max_length=500)


def conversation_of(conversation_id: int, request: Request, collection: int | None = None) -> dict:
    """La conversation, seulement avec son jeton. Sinon toujours la même réponse 404."""
    rows = query(
        "SELECT c.id, c.collection_id, c.statut, c.token_hash, col.is_demo FROM conversations c"
        " JOIN collections col ON col.id = c.collection_id"
        " WHERE c.id = %s AND (col.is_demo OR col.expires_at > now())",
        (conversation_id,),
    )
    given = workspaces.token_hash(request.headers.get(TOKEN_HEADER, ""))
    if not rows or not secrets.compare_digest(rows[0]["token_hash"], given):
        raise HTTPException(404, UNKNOWN_CONVERSATION)
    if collection is not None and rows[0]["collection_id"] != collection:
        raise HTTPException(404, UNKNOWN_CONVERSATION)
    return rows[0]


def _accepted(conversation_id: int, token: str | None, held: bool) -> dict:
    return {
        "conversation_id": conversation_id,
        "token": token,  # remis une seule fois, à la création
        "statut": "en_attente" if held else "en_cours",
        "message_attente": BUSY_DAY if held else None,
    }


@router.post("/contact/{slug}", status_code=202)
@limiter.limit(lambda: config.CONTACT_RATE_LIMIT)
def contact(request: Request, slug: str, body: ContactMessage, tasks: BackgroundTasks):
    rows = query(
        "SELECT id FROM collections WHERE slug = %s AND (is_demo OR expires_at > now())", (slug,)
    )
    if not rows:
        raise HTTPException(404, "Entreprise inconnue.")
    if body.site_web:  # le robot croit avoir réussi ; rien n'est enregistré
        return _accepted(secrets.randbelow(10**9) + 10**6, secrets.token_urlsafe(32), False)
    token = None
    if body.conversation_id is None:
        token = secrets.token_urlsafe(32)
        conversation_id = graph.new_conversation(rows[0]["id"], workspaces.token_hash(token))
    else:
        conversation_id = conversation_of(body.conversation_id, request, rows[0]["id"])["id"]
        recent = query(
            "SELECT count(*) AS n FROM messages WHERE conversation_id = %s AND auteur = 'prospect'"
            " AND created_at > now() - interval '1 day'",
            (conversation_id,),
        )[0]["n"]
        if recent >= config.CONTACT_MESSAGES_PER_CONVERSATION:
            raise HTTPException(429, "Cette conversation a atteint sa limite du jour. Réessayez demain.")
    job = graph.receive(conversation_id, body.message, daily_cap=config.AGENT_DAILY_RUNS)
    tasks.add_task(background, job)
    return _accepted(conversation_id, token, job.held)


@router.get("/contact/{slug}")
@limiter.limit(lambda: config.CONTACT_READ_LIMIT)
def read_company(request: Request, slug: str):
    """Le strict nécessaire pour afficher la page contact."""
    rows = query(
        "SELECT col.slug, coalesce(a.nom, col.name) AS nom FROM collections col"
        " LEFT JOIN agent_profiles a ON a.collection_id = col.id"
        " WHERE col.slug = %s AND (col.is_demo OR col.expires_at > now())",
        (slug,),
    )
    if not rows:
        raise HTTPException(404, "Entreprise inconnue.")
    return rows[0]


@router.get("/contact/conversations/{conversation_id}")
@limiter.limit(lambda: config.CONTACT_READ_LIMIT)
def read_conversation(request: Request, conversation_id: int):
    talk = conversation_of(conversation_id, request)
    running = query(
        "SELECT 1 FROM agent_runs WHERE conversation_id = %s AND statut = 'en_cours'", (conversation_id,)
    )
    messages = query(
        "SELECT auteur, texte, citations, created_at FROM messages WHERE conversation_id = %s ORDER BY id",
        (conversation_id,),
    )
    # Le prospect ne voit que les messages : ni score, ni raisons, ni trace, ni relance en préparation.
    answered = bool(messages) and messages[-1]["auteur"] != "prospect"
    return {
        "statut": "repondu" if answered else "en_cours" if running else "en_attente",
        "coulisses": talk["is_demo"],  # les espaces privés ne les montrent qu'à leur propriétaire
        "messages": [
            {
                "auteur": "prospect" if m["auteur"] == "prospect" else "entreprise",
                "texte": m["texte"],
                "citations": [{k: c[k] for k in ("n", "document", "page", "content")} for c in m["citations"]],
                "date": m["created_at"],
            }
            for m in messages
        ],
    }


# ---------------------------------------------------------------- back-office


def guard(request: Request, sql: str, item: int, unknown: str) -> None:
    """L'accès à un élément est celui de sa collection ; sinon il est « inconnu », jamais « interdit »."""
    rows = query(sql, (item,))
    if rows:
        try:
            collection_id(rows[0]["slug"], request)
            return
        except HTTPException:
            pass
    raise HTTPException(404, unknown)


@router.get("/prospects")
def list_prospects(
    request: Request, collection: str | None = None, score: str | None = None, statut: str | None = None
):
    return query(
        "SELECT p.id, col.slug AS collection, c.id AS conversation_id, p.nom, p.email, p.entreprise,"
        " p.besoin, p.score, c.statut, c.derniere_activite_prospect AS derniere_activite,"
        " (SELECT count(*) FROM approvals a WHERE a.conversation_id = c.id AND a.decision IS NULL)"
        "   AS validations_en_attente"
        " FROM prospects p JOIN conversations c ON c.prospect_id = p.id"
        " JOIN collections col ON col.id = p.collection_id"
        " WHERE p.collection_id = ANY(%(ids)s)"
        " AND (%(score)s::text IS NULL OR p.score = %(score)s)"
        " AND (%(statut)s::text IS NULL OR c.statut = %(statut)s)"
        " ORDER BY c.derniere_activite_prospect DESC, p.id DESC LIMIT 200",
        {"ids": accessible_ids(request, collection), "score": score, "statut": statut},
    )


RUNS = """
SELECT r.id, col.slug AS collection, r.conversation_id, c.prospect_id, r.declencheur, r.statut,
       r.raison_arret, r.debut, r.fin, r.nb_etapes, r.modele_principal, r.bascule_groq,
       r.statut = 'erreur'
       AND NOT EXISTS (SELECT 1 FROM agent_runs n WHERE n.conversation_id = r.conversation_id AND n.id > r.id)
       AND (r.approval_id IS NOT NULL OR r.declencheur = 'relance' OR (SELECT m.auteur FROM messages m
            WHERE m.conversation_id = r.conversation_id ORDER BY m.id DESC LIMIT 1) = 'prospect')
       AS relancable
FROM agent_runs r
JOIN conversations c ON c.id = r.conversation_id
JOIN collections col ON col.id = c.collection_id
"""


@router.get("/prospects/{prospect_id}")
def read_prospect(prospect_id: int, request: Request):
    guard(
        request,
        "SELECT col.slug FROM prospects p JOIN collections col ON col.id = p.collection_id WHERE p.id = %s",
        prospect_id,
        "Prospect inconnu.",
    )
    card = query("SELECT * FROM prospects WHERE id = %s", (prospect_id,))[0]
    talk = query(
        "SELECT id, statut, relances_envoyees FROM conversations WHERE prospect_id = %s ORDER BY id",
        (prospect_id,),
    )[0]
    return {
        "fiche": card,
        "informations_manquantes": qualification.missing(card),
        "conversation": talk,
        "messages": query(
            "SELECT auteur, texte, citations, created_at FROM messages WHERE conversation_id = %s ORDER BY id",
            (talk["id"],),
        ),
        "validations": query(
            "SELECT id, run_id, raison, reponse_proposee, relance, decision, texte_final, consigne, created_at,"
            " decided_at FROM approvals WHERE conversation_id = %s ORDER BY id DESC",
            (talk["id"],),
        ),
        "tours": query(RUNS + " WHERE r.conversation_id = %s ORDER BY r.id DESC", (talk["id"],)),
    }


@router.get("/approvals")
def list_approvals(
    request: Request, statut: Literal["en_attente", "traitees"] = "en_attente", collection: str | None = None
):
    waiting = statut == "en_attente"
    return query(
        "SELECT a.id, col.slug AS collection, c.prospect_id, a.conversation_id, a.run_id, p.nom, p.email,"
        " p.score, a.raison, a.reponse_proposee, a.citations, a.relance, a.decision, a.texte_final, a.consigne,"
        " a.created_at, a.decided_at,"
        " (SELECT m.texte FROM messages m WHERE m.conversation_id = c.id AND m.auteur = 'prospect'"
        "   ORDER BY m.id DESC LIMIT 1) AS dernier_message"
        " FROM approvals a JOIN conversations c ON c.id = a.conversation_id"
        " JOIN prospects p ON p.id = c.prospect_id JOIN collections col ON col.id = c.collection_id"
        " WHERE c.collection_id = ANY(%(ids)s) AND (a.decision IS NULL) = %(waiting)s"
        # La plus ancienne d'abord dans la file ; la plus récente d'abord dans l'historique.
        f" ORDER BY {'a.created_at, a.id' if waiting else 'a.decided_at DESC, a.id DESC'} LIMIT 200",
        {"ids": accessible_ids(request, collection), "waiting": waiting},
    )


class Decision(BaseModel):
    decision: str = Field(max_length=20)
    texte: str | None = Field(default=None, max_length=4000)
    consigne: str | None = Field(default=None, max_length=1000)


@router.post("/approvals/{approval_id}", status_code=202)
def decide(approval_id: int, body: Decision, request: Request, tasks: BackgroundTasks):
    guard(
        request,
        "SELECT col.slug FROM approvals a JOIN conversations c ON c.id = a.conversation_id"
        " JOIN collections col ON col.id = c.collection_id WHERE a.id = %s",
        approval_id,
        "Demande de validation inconnue.",
    )
    if body.decision == "abandonne":  # relance classée sans suite : le graphe n'est pas repris
        graph.abandon(approval_id)
        return {"run_id": None}
    job = graph.prepare_decision(approval_id, body.decision, body.texte, body.consigne)
    tasks.add_task(background, job)  # un rejet relance le modèle : plusieurs secondes
    return {"run_id": job.run_id}


@router.get("/runs")
def list_runs(request: Request, statut: str | None = None, collection: str | None = None):
    return query(
        RUNS + " WHERE c.collection_id = ANY(%(ids)s) AND (%(statut)s::text IS NULL OR r.statut = %(statut)s)"
        " ORDER BY r.id DESC LIMIT 200",
        {"ids": accessible_ids(request, collection), "statut": statut},
    )


RUN_OWNER = (
    "SELECT col.slug FROM agent_runs r JOIN conversations c ON c.id = r.conversation_id"
    " JOIN collections col ON col.id = c.collection_id WHERE r.id = %s"
)


@router.get("/runs/{run_id}")
def read_run(run_id: int, request: Request):
    guard(request, RUN_OWNER, run_id, "Tour inconnu.")
    calls = query(
        "SELECT operation, provider AS fournisseur, model AS modele, success AS reussi,"
        " latency_ms AS duree_ms, input_tokens, output_tokens, error AS erreur"
        " FROM llm_calls WHERE run_id = %s ORDER BY id",
        (run_id,),
    )
    for item in calls:  # le type de l'erreur suffit : le détail peut contenir des identifiants de compte
        item["erreur"] = item["erreur"] and item["erreur"].split(":", 1)[0]
    return {
        **query(RUNS + " WHERE r.id = %s", (run_id,))[0],
        "outils": query(
            "SELECT ordre, outil, arguments, resultat_resume, duree_ms, erreur FROM tool_calls"
            " WHERE run_id = %s ORDER BY ordre",
            (run_id,),
        ),
        "appels": calls,
    }


@router.post("/runs/{run_id}/relancer", status_code=202)
def relaunch(run_id: int, request: Request, tasks: BackgroundTasks):
    guard(request, RUN_OWNER, run_id, "Tour inconnu.")
    job = graph.prepare_relaunch(run_id)
    tasks.add_task(background, job)
    return {"run_id": job.run_id}
