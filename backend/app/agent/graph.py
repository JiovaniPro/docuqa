"""Le graphe de l'agent (LangGraph).

agent → outils → agent… puis politique → envoyer, ou validation (pause) → envoyer ou retour à l'agent.

Graphe : des nœuds (fonctions) reliés par des flèches. Chaque nœud lit l'état partagé et renvoie
seulement ce qu'il y change ; une flèche conditionnelle choisit le nœud suivant.
"""

import json
import logging
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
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
from app.agent import alerts, journal, memory, policy, profiles, prompts, qualification, tools

log = logging.getLogger(__name__)

KNOWN_FIELDS = (
    "nom", "email", "entreprise", "besoin", "quantite", "date_souhaitee", "lieu", "budget", "score",
)
DECISIONS = ("approuve", "modifie", "rejete")
BUSY = "Un tour est déjà en cours sur cette conversation. Réessayez dans un instant."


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
    champs_manquants: list[str]  # les questions choisies par le code pour cette réponse
    resultat: dict | None  # ce que l'agent propose
    raisons: list[str]  # pourquoi la politique demande une validation
    approbation_id: int | None
    apres_rejet: bool
    relance: bool  # message à l'initiative de l'entreprise : toujours validé
    sources_exigees: bool  # relance, ou nouvelle proposition après le rejet d'une réponse sourcée
    refus_citation: int
    envoi: dict | None  # ce qui part réellement


class DecisionRefused(Exception):
    """Message, décision ou relance impossible pour le moment ; le message est affichable."""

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
            journal.log_tool(state["run_id"], name, arguments, content, elapsed, error, turn.pop("trouves", None))
        answers.append(
            ToolMessage(content, tool_call_id=request["id"], name=name, status="error" if error else "success")
        )
    return {
        "messages": answers,
        "passages": turn["passages"],
        "appels_outils": seen,
        "refus_citation": turn.get("refus_citation", 0),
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


def _card_of(conversation_id: int) -> dict:
    return _one(
        "SELECT p.* FROM prospects p JOIN conversations c ON c.prospect_id = p.id WHERE c.id = %s",
        (conversation_id,),
    )


def _with_questions(state: State, result: dict, current: list[str], every: list[str], profile) -> tuple[dict, list[str]]:
    """Ajoute à la réponse les questions que la fiche, désormais complète pour ce tour, justifie."""
    # Une relance rappelle un échange : elle n'y ajoute aucune question.
    if result["type"] != "reponse" or state.get("relance") or policy.is_complaint(current):
        return result, []
    row = _card_of(state["conversation_id"])
    fields = qualification.questions(row, row["criteres"], every)
    asked = qualification.sentence(fields, profile.ton)
    if not asked:
        return result, []
    body, signature = result["texte"].rstrip(), profile.signature or profile.nom
    if body.endswith(signature):
        text = f"{body[: -len(signature)].rstrip()}\n\n{asked}\n\n{signature}"
    else:
        text = f"{body}\n\n{asked}"
    return {**result, "texte": text}, fields


def policy_node(state: State) -> dict:
    result, fields = state["resultat"], []
    try:
        profile = profiles.get(state["collection_id"])
        current, every = _prospect_messages(state["conversation_id"])
        result, fields = _with_questions(state, result, current, every, profile)
        card = _card_of(state["conversation_id"])
        verdict = policy.evaluate(
            result, current, every, profile.mode_envoi, profile.sujets_sensibles, state["apres_rejet"],
            state.get("relance", False),
            policy.business_order(card, card["criteres"], every, profile.seuil_quantite_chaud),
        )
    except Exception:  # une règle en panne ne doit jamais laisser partir une réponse
        log.exception("Politique d'envoi en échec")
        verdict = policy.Verdict(["Contrôle impossible : validation par sécurité"], False)
    reasons = "; ".join(verdict.reasons)
    journal.log_tool(
        state["run_id"], "politique", {"injection": verdict.injection, "envoi_automatique": verdict.auto},
        reasons or "envoi automatique autorisé", 0, False,
    )
    done = {"resultat": result, "champs_manquants": fields}
    if verdict.auto:
        send = {"auteur": "agent", "texte": result["texte"], "citations": result["citations"]}
        return {**done, "raisons": [], "envoi": send}
    # La demande de validation est créée ici et non dans le nœud suivant, qui sera rejoué à la reprise.
    with db.connect() as conn:
        approval_id = conn.execute(
            "INSERT INTO approvals (conversation_id, run_id, raison, reponse_proposee, citations, relance)"
            " VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
            (state["conversation_id"], state["run_id"], reasons, result.get("texte", ""),
             Jsonb(result.get("citations", [])), state.get("relance", False)),
        ).fetchone()[0]
        conn.execute("UPDATE conversations SET statut = 'a_valider' WHERE id = %s", (state["conversation_id"],))
    alerts.notify(state["collection_id"], verdict.reasons)  # en arrière-plan, après l'enregistrement
    return {**done, "raisons": verdict.reasons, "approbation_id": approval_id, "envoi": None}


def validation_node(state: State) -> dict:
    # interrupt() met le graphe en pause. À la reprise, ce nœud repart du début et interrupt() renvoie
    # la décision : rien ne doit donc être écrit avant cette ligne. La décision elle-même est déjà
    # enregistrée (prepare_decision) : une coupure ici ne la fait pas perdre.
    answer = interrupt({"approbation_id": state["approbation_id"]})
    decision, instruction = answer["decision"], answer.get("consigne")
    result = state["resultat"]
    text = answer["texte"] if decision == "modifie" else result.get("texte", "")
    journal.log_tool(answer["run_id"], "decision_gerant", {"decision": decision}, instruction or text, 0, False)
    turn = {**_fresh_turn(), "run_id": answer["run_id"]}
    if decision == "rejete":
        # Les extraits du tour rejeté restent dans l'état : ils demeurent citables sans nouvelle recherche.
        passages = state["passages"]
        return {
            **turn,
            "resultat": None,
            "apres_rejet": True,
            "sources_exigees": state.get("relance", False) or bool(result.get("citations")),
            "refus_citation": 0,
            "messages": [HumanMessage(prompts.rejection(instruction, passages))],
        }
    return {**turn, "envoi": _manual_send(decision, text, result.get("citations", []))}


def _manual_send(decision: str, text: str, citations: list[dict]) -> dict:
    kept = [c for c in citations if f"[{c['n']}]" in text]
    return {"auteur": "gerant" if decision == "modifie" else "agent", "texte": text, "citations": kept}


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
            conn.execute(
                "UPDATE conversations SET statut = 'repondue', relances_envoyees = relances_envoyees + %s"
                " WHERE id = %s",
                (int(state.get("relance", False)), state["conversation_id"]),
            )
    return {}


# ---------------------------------------------------------------- assemblage


def at_start(state: State) -> str:
    if state["envoi"]:  # relance d'une réponse déjà validée mais jamais partie
        return "envoyer"
    return "politique" if state["resultat"] else "agent"  # plafond du jour : droit au gérant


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
    builder.add_conditional_edges(START, at_start, ["agent", "politique", "envoyer"])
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


@dataclass
class Job:
    """Un tour ouvert et enregistré, prêt à être exécuté (tout de suite ou en tâche de fond)."""

    run_id: int
    conversation_id: int
    thread_id: str
    build: Callable  # fabrique l'entrée du graphe au moment de l'exécution
    held: bool = False  # plafond du jour atteint : aucun appel au modèle


def execute(job: Job, on_update=None) -> dict:
    """Fait avancer le graphe jusqu'à la fin ou jusqu'à la pause, et clôt la ligne agent_runs."""
    last = {"appels_llm": 0, "modeles": []}
    try:
        with llm.tracking_run(job.run_id), memory.saver() as checkpointer:
            compiled = BUILDER.compile(checkpointer=checkpointer)
            stream = compiled.stream(job.build(), _config(job.thread_id), stream_mode=["updates", "values"])
            for mode, chunk in stream:
                if mode == "values":
                    last = chunk
                elif on_update:
                    for node, changes in chunk.items():
                        if changes and not node.startswith("__"):
                            on_update(node, changes)
            snapshot = compiled.get_state(_config(job.thread_id))
    except BaseException as exc:  # y compris une interruption clavier : le tour ne reste pas « en cours »
        reason = llm.redact(f"{type(exc).__name__}: {exc}")
        journal.finish_run(job.run_id, "erreur", last.get("appels_llm", 0), reason, last.get("modeles", []))
        raise
    state, waiting = snapshot.values, bool(snapshot.interrupts)
    result = state["resultat"]
    reason = "reponse_proposee" if result["type"] == "reponse" else result["raison"]
    journal.finish_run(job.run_id, "a_valider" if waiting else "envoye", state["appels_llm"], reason, state["modeles"])
    return {
        "run_id": job.run_id,
        "resultat": result,
        "envoye": not waiting,
        "approbation": {"id": state["approbation_id"], "raisons": state["raisons"]} if waiting else None,
    }


def new_conversation(collection_id: int, token_hash: str | None = None) -> int:
    """Crée la fiche prospect et sa conversation."""
    with db.connect() as conn:
        prospect_id = conn.execute(
            "INSERT INTO prospects (collection_id) VALUES (%s) RETURNING id", (collection_id,)
        ).fetchone()[0]
        return conn.execute(
            "INSERT INTO conversations (prospect_id, collection_id, thread_id, token_hash)"
            " VALUES (%s, %s, %s, %s) RETURNING id",
            (prospect_id, collection_id, secrets.token_hex(16),
             token_hash or workspaces.token_hash(secrets.token_urlsafe(32))),
        ).fetchone()[0]


def _one(sql: str, params: tuple, conn=None) -> dict | None:
    if conn is not None:
        return conn.cursor(row_factory=dict_row).execute(sql, params).fetchone()
    with db.connect() as own:
        return own.cursor(row_factory=dict_row).execute(sql, params).fetchone()


def open_run(conn, conversation_id: int, trigger: str, approval_id: int | None = None) -> int:
    try:
        return journal.start_run(conversation_id, trigger, conn, approval_id)
    except psycopg.errors.UniqueViolation as exc:
        raise DecisionRefused(BUSY, 409) from exc


def _replace_pending(conn, conversation_id: int) -> None:
    """Une proposition en attente ne répond plus à la situation : elle est remplacée."""
    conn.execute(
        "UPDATE approvals SET decision = 'perime', decided_at = now()"
        " WHERE conversation_id = %s AND decision IS NULL",
        (conversation_id,),
    )
    conn.execute("UPDATE conversations SET statut = 'ouverte' WHERE id = %s", (conversation_id,))


def turn_input(conversation_id: int, run_id: int, result: dict | None = None, send: dict | None = None,
               instruction: str | None = None, passages: list[dict] | None = None,
               followup: bool = False) -> State:
    """État de départ d'un tour, reconstruit depuis la base."""
    row = _one(
        f"SELECT c.collection_id, {', '.join('p.' + f for f in KNOWN_FIELDS)}"
        " FROM conversations c JOIN prospects p ON p.id = c.prospect_id WHERE c.id = %s",
        (conversation_id,),
    )
    collection_id = row.pop("collection_id")
    known = {name: value for name, value in row.items() if value is not None}
    build_prompt = prompts.followup if followup else prompts.messages
    prompt = build_prompt(profiles.get(collection_id), tools.history(conversation_id), known)
    passages = passages or []
    if instruction:
        prompt.append(HumanMessage(prompts.rejection(instruction, passages, quote=True)))
    return {
        # Le fil garde l'état d'un tour à l'autre : on repart des messages reconstruits depuis la base.
        "messages": [RemoveMessage(id=REMOVE_ALL_MESSAGES), *prompt],
        "collection_id": collection_id,
        "conversation_id": conversation_id,
        "run_id": run_id,
        **_fresh_turn(),
        "passages": passages,
        "champs_manquants": [],
        "resultat": result,
        "raisons": [],
        "approbation_id": None,
        "apres_rejet": bool(instruction),
        "relance": followup,
        "sources_exigees": followup or bool(passages),
        "refus_citation": 0,
        "envoi": send,
    }


def within_daily_cap(conn, cap: int) -> bool:
    """Débite une exécution du jour, en une instruction atomique."""
    return conn.execute(
        "INSERT INTO agent_daily_usage (day, runs) SELECT current_date, 1 WHERE %(cap)s >= 1"
        " ON CONFLICT (day) DO UPDATE SET runs = agent_daily_usage.runs + 1"
        " WHERE agent_daily_usage.runs < %(cap)s RETURNING runs",
        {"cap": cap},
    ).fetchone() is not None


def receive(conversation_id: int, message: str, daily_cap: int | None = None) -> Job:
    """Enregistre le message du prospect et ouvre son tour, en une seule transaction."""
    with db.connect() as conn:
        talk = _one("SELECT thread_id FROM conversations WHERE id = %s", (conversation_id,), conn)
        if talk is None:
            raise ValueError(f"Conversation inconnue : {conversation_id}")
        run_id = open_run(conn, conversation_id, "message")
        held = daily_cap is not None and not within_daily_cap(conn, daily_cap)
        conn.execute(
            "INSERT INTO messages (conversation_id, auteur, texte) VALUES (%s, 'prospect', %s)",
            (conversation_id, message),
        )
        _replace_pending(conn, conversation_id)
        conn.execute(
            "UPDATE conversations SET derniere_activite_prospect = now() WHERE id = %s", (conversation_id,)
        )
    result = {"type": "humain", "raison": "plafond quotidien atteint"} if held else None
    return Job(run_id, conversation_id, talk["thread_id"],
               lambda: turn_input(conversation_id, run_id, result=result), held)


def prepare_decision(approval_id: int, decision: str, texte: str | None = None,
                     consigne: str | None = None) -> Job:
    """Contrôle et enregistre la décision du gérant ; le graphe reprendra à l'exécution."""
    texte, consigne = (texte or "").strip(), (consigne or "").strip()
    if decision not in DECISIONS:
        raise DecisionRefused("Décision inconnue.", 422)
    if decision == "modifie" and not texte:
        raise DecisionRefused("Saisissez le texte modifié.", 422)
    if decision == "rejete" and not consigne:
        raise DecisionRefused("Indiquez une consigne pour la nouvelle proposition.", 422)
    row = _one(
        "SELECT a.conversation_id, a.decision, a.reponse_proposee, c.thread_id FROM approvals a"
        " JOIN conversations c ON c.id = a.conversation_id WHERE a.id = %s",
        (approval_id,),
    )
    if row is None:
        raise DecisionRefused("Demande de validation inconnue.", 404)
    done = "Cette demande a déjà été traitée ou remplacée."
    if row["decision"]:
        raise DecisionRefused(done, 409)
    if decision == "approuve" and not row["reponse_proposee"]:
        raise DecisionRefused("Il n'y a aucune réponse à approuver : rédigez-la ou rejetez.", 422)
    with memory.saver() as checkpointer:
        snapshot = BUILDER.compile(checkpointer=checkpointer).get_state(_config(row["thread_id"]))
    if [i.value.get("approbation_id") for i in snapshot.interrupts] != [approval_id]:
        raise DecisionRefused("Le tour correspondant ne peut plus être repris.", 409)
    final = texte if decision == "modifie" else row["reponse_proposee"]
    with db.connect() as conn:  # ouvrir le tour et décider : les deux, ou rien
        run_id = open_run(conn, row["conversation_id"], "reprise", approval_id)
        updated = conn.execute(
            "UPDATE approvals SET decision = %s, texte_final = %s, consigne = %s, decided_at = now()"
            " WHERE id = %s AND decision IS NULL RETURNING id",
            (decision, None if decision == "rejete" else final, consigne or None, approval_id),
        ).fetchone()
        if updated is None:
            raise DecisionRefused(done, 409)
        if decision == "rejete":
            conn.execute("UPDATE conversations SET statut = 'ouverte' WHERE id = %s", (row["conversation_id"],))
    # Command(resume=...) : la valeur devient le résultat de interrupt() dans le nœud en pause.
    answer = {"decision": decision, "texte": texte, "consigne": consigne or None, "run_id": run_id}
    return Job(run_id, row["conversation_id"], row["thread_id"], lambda: Command(resume=answer))


def abandon(approval_id: int) -> None:
    """« Ne pas relancer » : la proposition de relance est classée, rien ne part."""
    row = _one("SELECT conversation_id, relance FROM approvals WHERE id = %s", (approval_id,))
    if row is None:
        raise DecisionRefused("Demande de validation inconnue.", 404)
    if not row["relance"]:
        raise DecisionRefused("Seule une relance peut être abandonnée.", 422)
    with db.connect() as conn:
        updated = conn.execute(
            "UPDATE approvals SET decision = 'abandonne', decided_at = now()"
            " WHERE id = %s AND decision IS NULL RETURNING id",
            (approval_id,),
        ).fetchone()
        if updated is None:
            raise DecisionRefused("Cette demande a déjà été traitée ou remplacée.", 409)
        conn.execute("UPDATE conversations SET statut = 'repondue' WHERE id = %s", (row["conversation_id"],))


def prepare_relaunch(run_id: int) -> Job:
    """Rouvre un tour en erreur (redémarrage, panne). Une décision déjà prise par le gérant est gardée."""
    row = _one(
        "SELECT r.conversation_id, r.statut, r.declencheur, r.approval_id, c.thread_id,"
        " (SELECT m.auteur FROM messages m WHERE m.conversation_id = c.id ORDER BY m.id DESC LIMIT 1) AS dernier"
        " FROM agent_runs r JOIN conversations c ON c.id = r.conversation_id WHERE r.id = %s",
        (run_id,),
    )
    if row is None:
        raise DecisionRefused("Tour inconnu.", 404)
    if row["statut"] != "erreur":
        raise DecisionRefused("Seul un tour en erreur peut être relancé.", 409)
    conversation_id = row["conversation_id"]
    approval = row["approval_id"] and _one(
        "SELECT decision, texte_final, consigne, citations, relance FROM approvals WHERE id = %s",
        (row["approval_id"],),
    )
    followup = row["declencheur"] == "relance" or bool(approval and approval["relance"])
    if not approval and not followup and row["dernier"] != "prospect":
        raise DecisionRefused("Le prospect a déjà reçu une réponse.", 409)
    with db.connect() as conn:
        new_id = open_run(conn, conversation_id, row["declencheur"], row["approval_id"])
        if _one("SELECT 1 FROM agent_runs WHERE conversation_id = %s AND id > %s AND id <> %s",
                (conversation_id, run_id, new_id), conn):
            raise DecisionRefused("Ce tour a déjà été remplacé par un autre.", 409)
        if _one("SELECT 1 FROM messages WHERE run_id = %s", (run_id,), conn):
            raise DecisionRefused("La réponse de ce tour est déjà partie.", 409)
        _replace_pending(conn, conversation_id)
    options = {"followup": followup}
    if approval and approval["decision"] == "rejete":
        options |= {"instruction": approval["consigne"], "passages": approval["citations"]}
    elif approval:
        send = _manual_send(approval["decision"], approval["texte_final"], approval["citations"])
        options |= {"send": send, "result": {"type": "reponse", **send, "sujets_sensibles": []}}
    return Job(new_id, conversation_id, row["thread_id"],
               lambda: turn_input(conversation_id, new_id, **options))


def run_turn(conversation_id: int, message: str, on_update=None) -> dict:
    """Un tour complet et immédiat (ligne de commande, tests, évaluation)."""
    return execute(receive(conversation_id, message), on_update)


def decide(approval_id: int, decision: str, texte: str | None = None, consigne: str | None = None,
           on_update=None) -> dict:
    """Décision du gérant appliquée immédiatement : approuve, modifie ou rejete."""
    return execute(prepare_decision(approval_id, decision, texte, consigne), on_update)
