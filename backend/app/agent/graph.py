"""La boucle de l'agent (LangGraph) : agent → outils → agent… jusqu'à une proposition ou un humain.

Graphe : des nœuds (fonctions) reliés par des flèches. Chaque nœud lit l'état partagé et renvoie
seulement ce qu'il y change ; une flèche conditionnelle choisit le nœud suivant.
"""

import json
import logging
import secrets
import time
from typing import Annotated, TypedDict

from langchain_core.messages import AnyMessage, HumanMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from psycopg.rows import dict_row
from pydantic import ValidationError

from app import config, db, llm, workspaces
from app.agent import journal, profiles, prompts, tools

log = logging.getLogger(__name__)

KNOWN_FIELDS = (
    "nom", "email", "entreprise", "besoin", "quantite", "date_souhaitee", "lieu", "budget", "score",
)


# Uniquement des valeurs simples : l'état devra être sauvegardé par le checkpointer (phase 3).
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
    resultat: dict | None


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
        "resultat": turn["resultat"],
    }


def after_agent(state: State) -> str:
    if state["resultat"]:
        return END
    last = state["messages"][-1]
    return "agent" if isinstance(last, HumanMessage) else "outils"  # rappel : le modèle recommence


def after_tools(state: State) -> str:
    return END if state["resultat"] else "agent"


def build():
    builder = StateGraph(State)
    builder.add_node("agent", agent_node)
    builder.add_node("outils", tools_node)
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", after_agent, ["agent", "outils", END])
    builder.add_conditional_edges("outils", after_tools, ["agent", END])
    return builder.compile()


GRAPH = build()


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


def _receive(conversation_id: int, message: str) -> tuple[int, dict]:
    """Enregistre le message du prospect ; renvoie la collection et la fiche connue."""
    with db.connect() as conn:
        row = conn.cursor(row_factory=dict_row).execute(
            f"SELECT c.collection_id, {', '.join('p.' + f for f in KNOWN_FIELDS)}"
            " FROM conversations c JOIN prospects p ON p.id = c.prospect_id WHERE c.id = %s",
            (conversation_id,),
        ).fetchone()
        if row is None:
            raise ValueError(f"Conversation inconnue : {conversation_id}")
        conn.execute(
            "INSERT INTO messages (conversation_id, auteur, texte) VALUES (%s, 'prospect', %s)",
            (conversation_id, message),
        )
        conn.execute(
            "UPDATE conversations SET derniere_activite_prospect = now() WHERE id = %s", (conversation_id,)
        )
    collection_id = row.pop("collection_id")
    return collection_id, {name: value for name, value in row.items() if value is not None}


def run_turn(conversation_id: int, message: str, on_update=None) -> dict:
    """Un tour : du message du prospect à une proposition (ou à une demande d'humain). N'envoie rien.

    on_update(nœud, changements) est appelé après chaque nœud, pour afficher la trace en direct.
    """
    collection_id, known = _receive(conversation_id, message)
    run_id = journal.start_run(conversation_id, "message")
    state: State = {
        "messages": prompts.messages(profiles.get(collection_id), tools.history(conversation_id), known),
        "collection_id": collection_id,
        "conversation_id": conversation_id,
        "run_id": run_id,
        "echeance": time.monotonic() + config.AGENT_TURN_TIMEOUT_S,
        "appels_llm": 0,
        "modeles": [],
        "passages": [],
        "appels_outils": [],
        "resultat": None,
    }
    final = state
    try:
        with llm.tracking_run(run_id):  # les appels de modèle du tour portent son identifiant
            for mode, chunk in GRAPH.stream(
                state,
                # Filet de sécurité de LangGraph ; le vrai plafond est compté dans l'état.
                {"recursion_limit": 3 * config.AGENT_MAX_LLM_CALLS + 5},
                stream_mode=["updates", "values"],
            ):
                if mode == "values":
                    final = chunk
                elif on_update:
                    for node, changes in chunk.items():
                        on_update(node, changes)
    except Exception as exc:
        reason = llm.redact(f"{type(exc).__name__}: {exc}")
        journal.finish_run(run_id, "erreur", final["appels_llm"], reason, final["modeles"])
        raise
    result = final["resultat"]
    status, reason = ("termine", "reponse_proposee") if result["type"] == "reponse" else ("humain", result["raison"])
    journal.finish_run(run_id, status, final["appels_llm"], reason, final["modeles"])
    return {"run_id": run_id, "resultat": result}
