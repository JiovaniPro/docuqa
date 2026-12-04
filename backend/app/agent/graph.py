"""Le graphe de l'agent (LangGraph).

agent → outils → agent… puis politique → envoyer, ou validation (pause) → envoyer ou retour à l'agent.

Graphe : des nœuds (fonctions) reliés par des flèches. Chaque nœud lit l'état partagé et renvoie
seulement ce qu'il y change ; une flèche conditionnelle choisit le nœud suivant.
"""

import json
import logging
import secrets
import time
from contextlib import contextmanager
from typing import Annotated, TypedDict

import psycopg
from langchain_core.messages import AnyMessage, HumanMessage, RemoveMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import REMOVE_ALL_MESSAGES, add_messages
from langgraph.types import Command, interrupt
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import ValidationError

from app import config, db, llm, workspaces
from app.agent import journal, memory, policy, profiles, prompts, qualification, tools

log = logging.getLogger(__name__)

KNOWN_FIELDS = (
    "nom", "email", "entreprise", "besoin", "quantite", "date_souhaitee", "lieu", "budget", "score",
)
DECISIONS = ("approuve", "modifie", "rejete")
_LOCK = 20_260_002  # verrou Postgres : un seul tour à la fois par conversation


# Uniquement des valeurs simples : l'état est sauvegardé par le checkpointer.
class State(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]  # réducteur : les messages s'ajoutent
    collection_id: int
    conversation_id: int
    run_id: int
    echeance: float
    appels_llm: int
    modeles: list
    passages: list[dict]  # extraits vus pendant ce tour, seuls citables
    appels_outils: list[str]
    champs_manquants: list[str]  # calculés par le code, à demander au prospect
    resultat: dict | None  # ce que l'agent propose
    raisons: list[str]  # pourquoi la politique demande une validation
    approbation_id: int | None
    apres_rejet: bool
    envoi: dict | None  # ce qui part réellement


class DecisionRefused(Exception):
    """Décision du gérant impossible ; le message est affichable."""

    def __init__(self, message: str, status: int):
        super().__init__(message)
        self.status = status


def _fresh_turn() -> dict:
    """Compteurs des garde-fous, remis à zéro à chaque tour (message ou reprise)."""
    return {
        "echeance": time.monotonic() + config.AGENT_TURN_TIMEOUT_S,
        "appels_llm": 0,
        "modeles": [],
        "appels_outils": [],
    }


# ---------------------------------------------------------------- boucle agent / outils


def _stop(state: State, reason: str) -> dict:
    """Arrêt décidé par le code : équivaut à un appel à demander_humain, et se voit dans la trace."""
    journal.log_tool(state["run_id"], "demander_humain", {"raison": reason}, "Arrêt automatique.", 0, False)
    return {"type": "humain", "raison": reason}


def agent_node(state: State) -> dict:
    if state["appels_llm"] >= config.AGENT_MAX_LLM_CALLS:
        return {"resultat": _stop(state, "plafond atteint")}
    # ponytail: l'échéance est vérifiée entre deux appels ; un appel en cours la dépasse d'au plus
    # sa propre durée (délais et bascule de llm.py).
    if time.monotonic() >= state["echeance"]:
        return {"resultat": _stop(state, "délai dépassé")}
    try:
        reply, provider, model = llm.chat_with_tools(state["messages"], tools.SCHEMAS)
    except llm.LLMUnavailable:
        return {"resultat": _stop(state, "service d'IA indisponible")}
    except llm.MalformedReply:  # le modèle recommence, dans la limite du plafond d'étapes
        return {"messages": [HumanMessage(prompts.REMINDER)], "appels_llm": state["appels_llm"] + 1}
    added = [reply]
    if not (reply.tool_calls or reply.invalid_tool_calls):
        added.append(HumanMessage(prompts.REMINDER))
    return {
        "messages": added,
        "appels_llm": state["appels_llm"] + 1,
        "modeles": [*state["modeles"], (provider, model)],
    }


def _execute(name: str, arguments: dict, turn: dict) -> tuple[str, bool]:
    """Un échec d'outil devient un message pour l'agent : il ne casse jamais le graphe."""
    try:
        return tools.run(name, arguments, turn), False
    except tools.ToolError as exc:
        return str(exc), True
    except ValidationError as exc:
        details = "; ".join(f"{'.'.join(map(str, e['loc']))} : {e['msg']}" for e in exc.errors())
        return f"Arguments invalides. {details}", True
    except Exception as exc:
        log.error("Outil %s : %s", name, llm.redact(f"{type(exc).__name__}: {exc}"))
        return f"L'outil {name} a échoué ({type(exc).__name__}).", True


def tools_node(state: State) -> dict:
    reply = state["messages"][-1]
    turn = {**state, "passages": list(state["passages"]), "resultat": None}
    seen = list(state["appels_outils"])
    searching = any(c["name"] == "chercher_dans_documents" for c in reply.tool_calls)
    # Chaque demande doit recevoir une réponse, sinon le fournisseur rejette la suite de l'historique.
    answers = [
        ToolMessage("Arguments illisibles : recommencez.", tool_call_id=c["id"] or "", status="error")
        for c in reply.invalid_tool_calls
    ]
    for request in reply.tool_calls:
        name, arguments = request["name"], request["args"]
        signature = f"{name} {json.dumps(arguments, sort_keys=True, ensure_ascii=False)}"
        if turn["resultat"]:
            content, error = "Ignoré : le tour est terminé.", True
        elif seen.count(signature) >= config.AGENT_MAX_IDENTICAL_CALLS:
            turn["resultat"] = _stop(state, f"boucle détectée : {name} répété à l'identique")
            content, error = "Appel répété : tour arrêté.", True
        else:
            seen.append(signature)
            started = time.perf_counter()
            if searching and name == "proposer_reponse":
                content, error = "Lisez d'abord les résultats de la recherche, puis proposez.", True
            else:
                content, error = _execute(name, arguments, turn)
            elapsed = int((time.perf_counter() - started) * 1000)
            journal.log_tool(state["run_id"], name, arguments, content, elapsed, error)
        answers.append(
            ToolMessage(content, tool_call_id=request["id"], name=name, status="error" if error else "success")
        )
    return {
        "messages": answers,
        "passages": turn["passages"],
        "appels_outils": seen,
        "champs_manquants": turn["champs_manquants"],
        "resultat": turn["resultat"],
    }


# ---------------------------------------------------------------- politique, validation, envoi


def _prospect_messages(conversation_id: int) -> tuple[list[str], list[str]]:
    """(ceux auxquels on répond, tous)."""
    history = tools.history(conversation_id)
    current = []
    for message in reversed(history):
        if message["auteur"] != "prospect":
            break
        current.insert(0, message["texte"])
    return current, [m["texte"] for m in history if m["auteur"] == "prospect"]


def policy_node(state: State) -> dict:
    result = state["resultat"]
    try:
        profile = profiles.get(state["collection_id"])
        current, every = _prospect_messages(state["conversation_id"])
        verdict = policy.evaluate(
            result, current, every, profile.mode_envoi, profile.sujets_sensibles, state["apres_rejet"]
        )
    except Exception:  # une règle en panne ne doit jamais laisser partir une réponse
        log.exception("Politique d'envoi en échec")
        verdict = policy.Verdict(["Contrôle impossible : validation par sécurité"], False)
    reasons = "; ".join(verdict.reasons)
    journal.log_tool(
        state["run_id"], "politique", {"injection": verdict.injection, "envoi_automatique": verdict.auto},
        reasons or "envoi automatique autorisé", 0, False,
    )
    if verdict.auto:
        return {"raisons": [], "envoi": {"auteur": "agent", "texte": result["texte"], "citations": result["citations"]}}
    # La demande de validation est créée ici et non dans le nœud suivant, qui sera rejoué à la reprise.
    with db.connect() as conn:
        approval_id = conn.execute(
            "INSERT INTO approvals (conversation_id, run_id, raison, reponse_proposee, citations)"
            " VALUES (%s, %s, %s, %s, %s) RETURNING id",
            (state["conversation_id"], state["run_id"], reasons, result.get("texte", ""),
             Jsonb(result.get("citations", []))),
        ).fetchone()[0]
        conn.execute("UPDATE conversations SET statut = 'a_valider' WHERE id = %s", (state["conversation_id"],))
    return {"raisons": verdict.reasons, "approbation_id": approval_id, "envoi": None}


def validation_node(state: State) -> dict:
    # interrupt() met le graphe en pause. À la reprise, ce nœud repart du début et interrupt() renvoie
    # la décision : rien ne doit donc être écrit avant cette ligne.
    answer = interrupt({"approbation_id": state["approbation_id"]})
    decision, instruction = answer["decision"], answer.get("consigne")
    result = state["resultat"]
    text = answer["texte"] if decision == "modifie" else result.get("texte", "")
    with db.connect() as conn:
        conn.execute(
            "UPDATE approvals SET decision = %s, texte_final = %s, consigne = %s, decided_at = now()"
            " WHERE id = %s AND decision IS NULL",
            (decision, None if decision == "rejete" else text, instruction, state["approbation_id"]),
        )
        if decision == "rejete":
            conn.execute("UPDATE conversations SET statut = 'ouverte' WHERE id = %s", (state["conversation_id"],))
    journal.log_tool(answer["run_id"], "decision_gerant", {"decision": decision}, instruction or text, 0, False)
    turn = {**_fresh_turn(), "run_id": answer["run_id"]}
    if decision == "rejete":
        return {**turn, "resultat": None, "apres_rejet": True, "messages": [HumanMessage(prompts.rejection(instruction))]}
    kept = [c for c in result.get("citations", []) if f"[{c['n']}]" in text]
    author = "gerant" if decision == "modifie" else "agent"
    return {**turn, "envoi": {"auteur": author, "texte": text, "citations": kept}}


def send_node(state: State) -> dict:
    """Envoi simulé : message visible dans la conversation et trace dans outbox. Aucun e-mail réel."""
    send = state["envoi"]
    with db.connect() as conn:
        new = conn.execute(
            "INSERT INTO messages (conversation_id, auteur, texte, citations, run_id)"
            " VALUES (%s, %s, %s, %s, %s) ON CONFLICT (run_id) DO NOTHING RETURNING id",
            (state["conversation_id"], send["auteur"], send["texte"], Jsonb(send["citations"]), state["run_id"]),
        ).fetchone()
        if new:
            conn.execute(
                "INSERT INTO outbox (conversation_id, destinataire, sujet, corps)"
                " SELECT c.id, coalesce(p.email, '(e-mail non communiqué)'),"
                " 'Réponse de ' || coalesce(a.nom, col.name), %s"
                " FROM conversations c JOIN prospects p ON p.id = c.prospect_id"
                " JOIN collections col ON col.id = c.collection_id"
                " LEFT JOIN agent_profiles a ON a.collection_id = c.collection_id WHERE c.id = %s",
                (send["texte"], state["conversation_id"]),
            )
            conn.execute("UPDATE conversations SET statut = 'repondue' WHERE id = %s", (state["conversation_id"],))
    return {}


# ---------------------------------------------------------------- assemblage


def after_agent(state: State) -> str:
    if state["resultat"]:
        return "politique"
    last = state["messages"][-1]
    return "agent" if isinstance(last, HumanMessage) else "outils"  # rappel : le modèle recommence


def after_tools(state: State) -> str:
    return "politique" if state["resultat"] else "agent"


def after_policy(state: State) -> str:
    return "envoyer" if state["envoi"] else "validation"


def after_validation(state: State) -> str:
    return "envoyer" if state["resultat"] else "agent"


def build() -> StateGraph:
    builder = StateGraph(State)
    builder.add_node("agent", agent_node)
    builder.add_node("outils", tools_node)
    builder.add_node("politique", policy_node)
    builder.add_node("validation", validation_node)
    builder.add_node("envoyer", send_node)
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", after_agent, ["agent", "outils", "politique"])
    builder.add_conditional_edges("outils", after_tools, ["agent", "politique"])
    builder.add_conditional_edges("politique", after_policy, ["envoyer", "validation"])
    builder.add_conditional_edges("validation", after_validation, ["envoyer", "agent"])
    builder.add_edge("envoyer", END)
    return builder


BUILDER = build()


def _config(thread_id: str) -> dict:
    # recursion_limit : filet de sécurité de LangGraph ; le vrai plafond est compté dans l'état.
    return {"configurable": {"thread_id": thread_id}, "recursion_limit": 3 * config.AGENT_MAX_LLM_CALLS + 10}


@contextmanager
def _locked(conversation_id: int):
    """Deux messages ou deux décisions sur la même conversation passent l'un après l'autre."""
    with psycopg.connect(db.DATABASE_URL, autocommit=True) as conn:
        conn.execute("SELECT pg_advisory_lock(%s, %s)", (_LOCK, conversation_id))
        yield  # le verrou est rendu à la fermeture de la connexion


def _drive(graph_input, thread_id: str, run_id: int, on_update) -> dict:
    """Fait avancer le graphe jusqu'à la fin ou jusqu'à la pause, et clôt la ligne agent_runs."""
    last = {"appels_llm": 0, "modeles": []}
    try:
        with llm.tracking_run(run_id), memory.saver() as checkpointer:
            compiled = BUILDER.compile(checkpointer=checkpointer)
            for mode, chunk in compiled.stream(graph_input, _config(thread_id), stream_mode=["updates", "values"]):
                if mode == "values":
                    last = chunk
                elif on_update:
                    for node, changes in chunk.items():
                        if changes and not node.startswith("__"):
                            on_update(node, changes)
            snapshot = compiled.get_state(_config(thread_id))
    except Exception as exc:
        reason = llm.redact(f"{type(exc).__name__}: {exc}")
        journal.finish_run(run_id, "erreur", last.get("appels_llm", 0), reason, last.get("modeles", []))
        raise
    state, waiting = snapshot.values, bool(snapshot.interrupts)
    result = state["resultat"]
    reason = "reponse_proposee" if result["type"] == "reponse" else result["raison"]
    journal.finish_run(run_id, "a_valider" if waiting else "envoye", state["appels_llm"], reason, state["modeles"])
    return {
        "run_id": run_id,
        "resultat": result,
        "envoye": not waiting,
        "approbation": {"id": state["approbation_id"], "raisons": state["raisons"]} if waiting else None,
    }


def new_conversation(collection_id: int) -> int:
    """Crée la fiche prospect et sa conversation. Le jeton du prospect sera remis par l'API (phase 4)."""
    with db.connect() as conn:
        prospect_id = conn.execute(
            "INSERT INTO prospects (collection_id) VALUES (%s) RETURNING id", (collection_id,)
        ).fetchone()[0]
        return conn.execute(
            "INSERT INTO conversations (prospect_id, collection_id, thread_id, token_hash)"
            " VALUES (%s, %s, %s, %s) RETURNING id",
            (prospect_id, collection_id, secrets.token_hex(16),
             workspaces.token_hash(secrets.token_urlsafe(32))),
        ).fetchone()[0]


def _receive(conversation_id: int, message: str) -> tuple[dict, dict]:
    """Enregistre le message du prospect ; renvoie la conversation et la fiche connue."""
    with db.connect() as conn:
        row = conn.cursor(row_factory=dict_row).execute(
            f"SELECT c.collection_id, c.thread_id, {', '.join('p.' + f for f in KNOWN_FIELDS)}"
            " FROM conversations c JOIN prospects p ON p.id = c.prospect_id WHERE c.id = %s",
            (conversation_id,),
        ).fetchone()
        if row is None:
            raise ValueError(f"Conversation inconnue : {conversation_id}")
        conn.execute(
            "INSERT INTO messages (conversation_id, auteur, texte) VALUES (%s, 'prospect', %s)",
            (conversation_id, message),
        )
        # Une proposition en attente ne répond plus à la dernière question : elle est remplacée.
        conn.execute(
            "UPDATE approvals SET decision = 'perime', decided_at = now()"
            " WHERE conversation_id = %s AND decision IS NULL",
            (conversation_id,),
        )
        conn.execute(
            "UPDATE conversations SET derniere_activite_prospect = now(), statut = 'ouverte' WHERE id = %s",
            (conversation_id,),
        )
    conversation = {"collection_id": row.pop("collection_id"), "thread_id": row.pop("thread_id")}
    return conversation, {name: value for name, value in row.items() if value is not None}


def run_turn(conversation_id: int, message: str, on_update=None) -> dict:
    """Un tour : du message du prospect à l'envoi, ou à la mise en attente d'une validation.

    on_update(nœud, changements) est appelé après chaque nœud, pour afficher la trace en direct.
    """
    with _locked(conversation_id):
        conversation, known = _receive(conversation_id, message)
        run_id = journal.start_run(conversation_id, "message")
        missing = qualification.missing(known)
        prompt = prompts.messages(
            profiles.get(conversation["collection_id"]), tools.history(conversation_id), known, missing
        )
        state: State = {
            # Le fil garde l'état d'un tour à l'autre : on repart des messages reconstruits depuis la base.
            "messages": [RemoveMessage(id=REMOVE_ALL_MESSAGES), *prompt],
            "collection_id": conversation["collection_id"],
            "conversation_id": conversation_id,
            "run_id": run_id,
            **_fresh_turn(),
            "passages": [],
            "champs_manquants": missing,
            "resultat": None,
            "raisons": [],
            "approbation_id": None,
            "apres_rejet": False,
            "envoi": None,
        }
        return _drive(state, conversation["thread_id"], run_id, on_update)


def decide(approval_id: int, decision: str, texte: str | None = None, consigne: str | None = None,
           on_update=None) -> dict:
    """Décision du gérant : approuve, modifie (avec texte) ou rejete (avec consigne). Reprend le graphe."""
    texte, consigne = (texte or "").strip(), (consigne or "").strip()
    if decision not in DECISIONS:
        raise DecisionRefused("Décision inconnue.", 422)
    if decision == "modifie" and not texte:
        raise DecisionRefused("Saisissez le texte modifié.", 422)
    if decision == "rejete" and not consigne:
        raise DecisionRefused("Indiquez une consigne pour la nouvelle proposition.", 422)
    query = (
        "SELECT a.conversation_id, a.decision, a.reponse_proposee, c.thread_id FROM approvals a"
        " JOIN conversations c ON c.id = a.conversation_id WHERE a.id = %s"
    )

    def load() -> dict:
        with db.connect() as conn:
            row = conn.cursor(row_factory=dict_row).execute(query, (approval_id,)).fetchone()
        if row is None:
            raise DecisionRefused("Demande de validation inconnue.", 404)
        return row

    with _locked(load()["conversation_id"]):
        row = load()  # relu sous verrou : une autre décision a pu passer
        if row["decision"]:
            raise DecisionRefused("Cette demande a déjà été traitée ou remplacée.", 409)
        if decision == "approuve" and not row["reponse_proposee"]:
            raise DecisionRefused("Il n'y a aucune réponse à approuver : rédigez-la ou rejetez.", 422)
        with memory.saver() as checkpointer:
            snapshot = BUILDER.compile(checkpointer=checkpointer).get_state(_config(row["thread_id"]))
        if [i.value.get("approbation_id") for i in snapshot.interrupts] != [approval_id]:
            raise DecisionRefused("Le tour correspondant ne peut plus être repris.", 409)
        run_id = journal.start_run(row["conversation_id"], "reprise")
        # Command(resume=...) : la valeur devient le résultat de interrupt() dans le nœud en pause.
        answer = {"decision": decision, "texte": texte, "consigne": consigne or None, "run_id": run_id}
        return _drive(Command(resume=answer), row["thread_id"], run_id, on_update)
