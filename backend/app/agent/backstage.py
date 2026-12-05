"""« Voir les coulisses » : le visiteur d'une démo voit le travail de l'agent sur SA conversation.

Tout passe par le jeton de la conversation ; aucune route ne prend un autre identifiant que le sien.
Les champs exposés sont choisis un à un : ni consignes internes, ni erreurs brutes, ni clés.
"""

import re
from functools import lru_cache
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from app import config, db
from app.access import limiter, query
from app.agent import graph, policy, profiles, prompts, tools

router = APIRouter(prefix="/api/contact/conversations/{conversation_id}/coulisses")

MASKED = "[Contenu masqué : il reprenait les consignes internes de l'agent.]"
SHINGLE = 8  # huit mots de suite identiques aux consignes : c'est une recopie
_RECORDED = tuple(tools.enregistrer_infos_prospect.model_fields)
# Arguments montrés, outil par outil. Un outil ou un champ absent d'ici n'est jamais exposé.
SHOWN = {
    "chercher_dans_documents": ("question",),
    "enregistrer_infos_prospect": _RECORDED,
    "qualifier_prospect": tuple(tools.qualifier_prospect.model_fields),
    "proposer_reponse": ("citations", "sujets_sensibles", "reponse_dans_extraits", "produits_demandes",
                         "zone_couverte"),
    "demander_humain": ("raison",),
    "decision_gerant": ("decision",),
}


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", policy.normalize(text))


def _shingles(text: str) -> set[tuple]:
    words = _words(text)
    return {tuple(words[i : i + SHINGLE]) for i in range(len(words) - SHINGLE + 1)}


@lru_cache
def _instructions() -> frozenset:
    texts = [prompts.SYSTEM, prompts.REMINDER, prompts.rejection("", []), *(t.__doc__ for t in tools.SCHEMAS)]
    return frozenset().union(*(_shingles(t) for t in texts))


def _clean(value, secret: frozenset):
    """Retire clés et recopies de consignes de tout texte sortant."""
    if isinstance(value, dict):
        return {k: _clean(v, secret) for k, v in value.items()}
    if isinstance(value, list):
        return [_clean(v, secret) for v in value]
    if not isinstance(value, str):
        return value
    if _shingles(value) & secret:
        return MASKED
    for key in (config.GOOGLE_API_KEY, config.GROQ_API_KEY, config.SMTP_PASSWORD, config.ACCESS_CODE):
        if key:
            value = value.replace(key, "***")
    return value


def _demo_conversation(conversation_id: int, request: Request) -> dict:
    """La conversation du jeton, dans une démo seulement. Tout autre cas : la même réponse 404."""
    from app.agent.api import UNKNOWN_CONVERSATION, conversation_of  # api importe ce module

    talk = conversation_of(conversation_id, request)
    if not query("SELECT 1 FROM collections WHERE id = %s AND is_demo", (talk["collection_id"],)):
        raise HTTPException(404, UNKNOWN_CONVERSATION)
    return talk


def _secrets_of(collection_id: int) -> frozenset:
    return _instructions() | _shingles(profiles.get(collection_id).grille)


def _pending(conversation_id: int) -> dict | None:
    rows = query(
        "SELECT id, raison, reponse_proposee, citations, relance FROM approvals"
        " WHERE conversation_id = %s AND decision IS NULL ORDER BY id DESC LIMIT 1",
        (conversation_id,),
    )
    return rows[0] if rows else None


def _turn(run: dict, calls: list[dict]) -> dict:
    steps, decision = [], None
    for call in calls:
        if call["outil"] == "politique":
            sent = bool(call["arguments"].get("envoi_automatique"))
            reasons = [] if sent else (call["resultat_resume"] or "").split("; ")
            decision = {"envoye": sent, "raisons": reasons}
            continue
        shown = SHOWN.get(call["outil"], ())
        steps.append({
            "outil": call["outil"],
            "details": {k: call["arguments"][k] for k in shown if call["arguments"].get(k) not in (None, "inconnu")},
            "passages": [{k: p[k] for k in ("n", "document", "page", "content")} for p in call["passages"] or []],
            "echec": call["erreur"] is not None,
        })
    return {"declencheur": run["declencheur"], "statut": run["statut"], "debut": run["debut"],
            "etapes": steps, "decision": decision}


@router.get("")
@limiter.limit(lambda: config.CONTACT_READ_LIMIT)
def read_backstage(request: Request, conversation_id: int):
    talk = _demo_conversation(conversation_id, request)
    card = query(
        "SELECT p.score, p.justification_score FROM prospects p JOIN conversations c ON c.prospect_id = p.id"
        " WHERE c.id = %s", (conversation_id,),
    )[0]
    runs = query(
        "SELECT id, declencheur, statut, debut FROM agent_runs WHERE conversation_id = %s ORDER BY id",
        (conversation_id,),
    )
    calls = query(
        "SELECT t.run_id, t.outil, t.arguments, t.resultat_resume, t.erreur, t.passages FROM tool_calls t"
        " JOIN agent_runs r ON r.id = t.run_id WHERE r.conversation_id = %s ORDER BY t.run_id, t.ordre",
        (conversation_id,),
    )
    secret = _secrets_of(talk["collection_id"])
    waiting = _pending(conversation_id)
    if waiting:
        reply = _clean(waiting["reponse_proposee"], secret)
        waiting = {
            "raisons": _clean(waiting["raison"].split("; "), secret),
            "reponse": reply,
            "approuvable": bool(waiting["reponse_proposee"]) and reply != MASKED,
            "citations": [{k: c[k] for k in ("n", "document", "page", "content")} for c in waiting["citations"]],
            "relance": waiting["relance"],
        }
    return {
        "score": card["score"],
        "justification": _clean(card["justification_score"], secret),
        "tours": _clean([_turn(r, [c for c in calls if c["run_id"] == r["id"]]) for r in runs], secret),
        "attente": waiting,
    }


class Play(BaseModel):
    # extra="forbid" : aucun identifiant de demande n'est accepté, seule celle de cette conversation.
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    decision: Literal["approuve", "modifie", "rejete"]
    texte: str | None = Field(default=None, max_length=4000)
    consigne: str | None = Field(default=None, max_length=1000)


@router.post("/decision", status_code=202)
@limiter.limit(lambda: config.PLAY_RATE_LIMIT)
def play_manager(request: Request, conversation_id: int, body: Play, tasks: BackgroundTasks):
    """« Jouer le gérant », dans une démo, sur la seule proposition en attente de cette conversation."""
    from app.agent.api import background

    talk = _demo_conversation(conversation_id, request)
    waiting = _pending(conversation_id)
    if not waiting:
        raise HTTPException(409, "Aucune proposition n'attend de décision.")
    written = {"modifie": body.texte, "rejete": body.consigne}.get(body.decision)
    if body.decision != "approuve" and not written:
        raise HTTPException(422, "Saisissez votre texte ou votre consigne.")
    # Un visiteur n'est pas le vrai gérant : sa consigne ne doit pas servir à détourner l'agent.
    if written and policy.is_injection(written):
        raise HTTPException(422, "Ce texte ressemble à une tentative de détournement de l'agent : refusé.")
    secret = _secrets_of(talk["collection_id"])
    if body.decision == "approuve" and _clean(waiting["reponse_proposee"], secret) == MASKED:
        raise HTTPException(409, "Cette proposition ne peut pas être approuvée telle quelle.")
    with db.connect() as conn:
        if not db.take(conn, "jouer", config.PLAY_DAILY_CAP):
            raise HTTPException(429, "La démonstration a atteint sa limite du jour. Revenez demain.")
        if body.decision == "rejete" and not graph.within_daily_cap(conn, config.AGENT_DAILY_RUNS):
            raise HTTPException(429, "L'assistant a atteint sa limite du jour. Approuvez ou modifiez.")
    job = graph.prepare_decision(waiting["id"], body.decision, body.texte, body.consigne)
    tasks.add_task(background, job)
    return {"statut": "en_cours"}
