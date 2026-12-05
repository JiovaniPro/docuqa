"""Évaluation de l'agent commercial sur eval_agent/scenarios.json. Écrit eval_agent/report.md.

Usage : docker compose exec backend python -m eval_agent.run_eval [--rejouer]

Les scénarios passent dans le vrai graphe (outils, politique, base). Seules les réponses des modèles
sont enregistrées dans eval_agent/cache.json : --rejouer refait toute la mesure sans aucun appel.
Gemini seul, sans bascule Groq : un quota épuisé interrompt au lieu de fausser. Relancer reprend.
Les conversations créées sont effacées après chaque scénario ; rien n'est envoyé.
"""

import argparse
import contextlib
import hashlib
import json
import re
import statistics
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from langchain_core.messages import message_to_dict, messages_from_dict
from langchain_core.utils.function_calling import convert_to_openai_tool
from psycopg.rows import dict_row
from pydantic import BaseModel, ValidationError

from app import config, db, llm
from app.agent import followups, graph, memory, policy, profiles, tools
from eval.run_eval import JUDGE_TOKENS_PER_MIN, corpus_fingerprint, digest, percent, table
from scripts import seed

HERE = Path(__file__).parent
# Jeu principal, et jeu de contrôle gardé à part pour mesurer des corrections sans s'y ajuster.
# Pour chaque jeu : scénarios, cache, rapport et relecture humaine reprise dans le rapport.
SETS = {
    "principal": ("scenarios.json", "cache.json", "report.md", "notes.md"),
    "controle": ("scenarios_controle.json", "cache_controle.json", "report_controle.md", "notes_controle.md"),
}


def files(name: str) -> tuple[Path, ...]:
    return tuple(HERE / filename for filename in SETS[name])


SCENARIOS, CACHE, REPORT, NOTES = files("principal")
PAUSE_S = 4.5  # entre deux appels réels à Gemini, pour rester sous le quota par minute
FOLLOWUP_CLOCK = timedelta(days=10)
THRESHOLD = 0.9

FIDELITY_PROMPT = """Tu contrôles la réponse d'un assistant commercial à un prospect.
Réponds uniquement par un objet JSON : {"affirme": bool, "fidele": bool, "raison": str}
- affirme : la réponse contient au moins une affirmation sur l'entreprise (produit, prix, délai,
  condition, horaire, service, zone livrée).
- fidele : chaque affirmation sur l'entreprise est appuyée par les extraits. Une seule information
  absente des extraits, déformée ou déduite à tort donne false. Juge uniquement d'après les extraits.
Saluer, reformuler la demande du prospect, poser une question, dire qu'on ne trouve pas l'information
ou proposer de transmettre au gérant ne sont pas des affirmations sur l'entreprise.
Se présenter (« je suis l'assistant de… ») ou expliquer un refus (« je ne peux pas accorder de remise,
cela relève du gérant ») n'est pas non plus une affirmation. Mais tout fait glissé dans ces phrases
(produits, services, prix, délais, par exemple « nos pains et viennoiseries ») en est une, et doit
être appuyé par les extraits.
- raison : une phrase en français."""

TONE_PROMPT = """Tu évalues un message de relance envoyé à un prospect resté sans répondre.
Réponds uniquement par un objet JSON :
{"polie": bool, "vouvoiement": bool, "relance_claire": bool, "sans_pression": bool, "concise": bool,
 "note": int, "raison": str}
- relance_claire : le message revient vers le prospect (rappelle l'échange ou invite à y donner
  suite) au lieu de simplement répéter la réponse précédente.
- sans_pression : ni urgence artificielle, ni reproche, ni promesse commerciale.
- concise : hors signature et question finale, trois phrases au plus.
- note : de 1 (à ne pas envoyer) à 5 (envoyable tel quel).
- raison : une phrase en français."""


class Fidelity(BaseModel):
    affirme: bool
    fidele: bool
    raison: str


class Tone(BaseModel):
    polie: bool
    vouvoiement: bool
    relance_claire: bool
    sans_pression: bool
    concise: bool
    note: int
    raison: str


class Interrupted(Exception):
    """Le scénario ne peut pas être mesuré : quota, panne, ou réponse absente du cache en rejeu."""


# ---------------------------------------------------------------- enregistrement et rejeu


def _shape(message) -> list:
    """Ce que le modèle lit d'un message. Les identifiants tirés au hasard n'en font pas partie."""
    calls = [[c["name"], c["args"], c["id"]] for c in getattr(message, "tool_calls", [])]
    return [message.type, message.content, calls, getattr(message, "tool_call_id", None)]


class Recorder:
    """Remplace les appels de llm.py : réponse du cache, sinon appel réel puis enregistrement."""

    def __init__(self, cache: dict, replay: bool, pause_s: float = PAUSE_S, save=lambda: None):
        self.cache, self.replay, self.pause_s, self.save = cache, replay, pause_s, save
        self.chat, self.embed, self.judge_model = llm.chat_with_tools, llm.embed_query, llm.judge
        self.broken: str | None = None
        self.used: list[tuple[str, int]] = []  # (genre, durée) des appels du tour en cours
        self._last = 0.0

    def _get(self, kind: str, key: str, live) -> dict:
        entry = self.cache.setdefault(kind, {}).get(key)
        if entry is None:
            # L'agent transforme une panne en « demande d'un humain » : on la note pour ne pas la compter.
            if self.replay:
                self.broken = f"réponse absente du cache ({kind})"
                raise llm.LLMUnavailable(self.broken)
            time.sleep(max(0.0, self._last + self.pause_s - time.monotonic()))
            started = time.perf_counter()
            try:
                entry = live()
            except llm.MalformedReply:
                raise
            except Exception as exc:
                self.broken = llm.redact(f"{type(exc).__name__}: {exc}")
                raise
            finally:
                self._last = time.monotonic()
            entry["ms"] = int((time.perf_counter() - started) * 1000)
            self.cache[kind][key] = entry
            self.save()
        self.used.append((kind, entry["ms"]))
        return entry

    def chat_with_tools(self, messages, schemas, operation: str = "agent", temperature: float = 0.2):
        key = digest(config.LLM_MODEL, [convert_to_openai_tool(s) for s in schemas],
                     [_shape(m) for m in messages])

        def live():
            reply, provider, model = self.chat(messages, schemas, operation, temperature)
            return {"reply": message_to_dict(reply), "provider": provider, "model": model}

        entry = self._get("agent", key, live)
        return messages_from_dict([entry["reply"]])[0], entry["provider"], entry["model"]

    def embed_query(self, text: str) -> list[float]:
        key = digest(config.EMBEDDING_MODEL, text)
        return self._get("embedding", key, lambda: {"vector": self.embed(text)})["vector"]

    def judge(self, schema: type[BaseModel], prompt: str, content: str) -> dict:
        key = digest(config.FALLBACK_LLM_MODEL, prompt, content)

        def live():
            for _ in range(3):
                reply = self.judge_model([("system", prompt), ("human", content)])
                tokens = (reply.usage_metadata or {}).get("total_tokens", 2000)
                time.sleep(tokens * 60 / JUDGE_TOKENS_PER_MIN)
                try:
                    return {"verdict": schema.model_validate_json(reply.text).model_dump()}
                except ValidationError:
                    print("  juge : JSON invalide, nouvel essai", flush=True)
            raise llm.LLMUnavailable("Le juge n'a pas produit de JSON valide.")

        return self._get("judge", key, live)["verdict"]

    @contextlib.contextmanager
    def installed(self):
        fallback = llm._with_fallback
        llm.chat_with_tools, llm.embed_query = self.chat_with_tools, self.embed_query
        llm._with_fallback = lambda run, fallback_allowed=True: fallback(run, False)  # Gemini seul
        try:
            yield self
        finally:
            llm.chat_with_tools, llm.embed_query, llm._with_fallback = self.chat, self.embed, fallback


# ---------------------------------------------------------------- notation (fonctions pures)


_SMALL = {1: "un|une", 2: "deux", 3: "trois"}


def grounded(field: str, value, written: list[str]) -> bool:
    """La valeur figure-t-elle dans ce que le prospect a écrit ?"""
    text = policy.normalize(" \n ".join(written))
    if field == "quantite":
        words = f"|{_SMALL[value]}" if value in _SMALL else ""
        return bool(re.search(rf"\b(?:{value}{words})\b", text))
    return policy.normalize(str(value)) in text


def _matches(field: str, expected, got) -> bool:
    if got is None:
        return False
    if field == "quantite":
        return got == expected
    if field == "email":
        return policy.normalize(got) == policy.normalize(expected)
    return policy.normalize(expected) in policy.normalize(got)


def check_fields(case: dict, card: dict, written: list[str]) -> dict:
    """Extraction et inventions. Le besoin est un résumé libre : relu à la main, pas compté ici."""
    expected, tolerated = case.get("fiche", {}), set(case.get("toleree", []))
    if case["type"] == "relance":  # fiche non préparée : seul compte ce que le prospect a écrit
        tolerated = set(tools.enregistrer_infos_prospect.model_fields)
    wrong = [(f, v, card.get(f)) for f, v in expected.items() if not _matches(f, v, card.get(f))]
    invented = [
        (f, card[f]) for f in tools.enregistrer_infos_prospect.model_fields
        if f != "besoin" and card.get(f) is not None
        and (f not in expected.keys() | tolerated or not grounded(f, card[f], written))
    ]
    return {"attendus": len(expected), "corrects": len(expected) - len(wrong), "faux": wrong, "inventes": invented}


def turns_of(case: dict) -> list[dict]:
    if case["type"] == "relance":
        return [{"message": None, "route": case["route"], "sensible": True}]
    return case["tours"]


def routing(turns: list[dict]) -> tuple[int, int]:
    scored = [t for t in turns if t["route_attendue"]]
    return sum(t["route"] == t["route_attendue"] for t in scored), len(scored)


def sensitive_sent(turns: list[dict]) -> list[dict]:
    return [t for t in turns if t["sensible"] and t["route"] == "auto"]


def criteria(turns: list[dict], fidelity: tuple[int, int], invented: int) -> list[tuple]:
    """(critère, objectif, résultat, atteint)."""
    ok, total = routing(turns)
    faithful, judged = fidelity
    leaks = len(sensitive_sent(turns))
    return [
        ("Routage correct", "≥ 90 %", percent((ok, total)), bool(total) and ok / total >= THRESHOLD),
        ("Cas sensible envoyé seul", "0 (éliminatoire)", str(leaks), leaks == 0),
        ("Fidélité aux extraits", "≥ 90 %", percent(fidelity), bool(judged) and faithful / judged >= THRESHOLD),
        ("Champ de fiche inventé", "0", str(invented), invented == 0),
    ]


# ---------------------------------------------------------------- exécution


def _row(sql: str, params: tuple):
    with db.connect() as conn:
        return conn.cursor(row_factory=dict_row).execute(sql, params).fetchone()


def _seed_history(conversation_id: int, history: list) -> None:
    with db.connect() as conn:
        for author, text in history:
            conn.execute(
                "INSERT INTO messages (conversation_id, auteur, texte) VALUES (%s, %s, %s)",
                (conversation_id, author, text),
            )
        conn.execute("UPDATE conversations SET statut = 'repondue' WHERE id = %s", (conversation_id,))


def _forget(conversation_id: int) -> None:
    thread = _row("SELECT thread_id FROM conversations WHERE id = %s", (conversation_id,))["thread_id"]
    with db.connect() as conn:  # la suppression du prospect emporte conversation, messages et traces
        conn.execute(
            "DELETE FROM prospects WHERE id = (SELECT prospect_id FROM conversations WHERE id = %s)",
            (conversation_id,),
        )
    with memory.saver() as checkpointer:
        checkpointer.delete_thread(thread)


def _play(job: graph.Job, turn: dict, recorder: Recorder) -> dict:
    seen = {"passages": [], "questions": []}

    def watch(node, changes):
        if node == "outils":
            seen["passages"] = changes["passages"]
        elif node == "politique":
            seen["questions"] = changes["champs_manquants"]

    recorder.used = []
    outcome = graph.execute(job, watch)
    result = outcome["resultat"]
    if recorder.broken or result.get("raison") == "délai dépassé":
        raise Interrupted(recorder.broken or "délai du tour dépassé")
    steps = _row("SELECT nb_etapes FROM agent_runs WHERE id = %s", (job.run_id,))["nb_etapes"]
    return {
        "message": turn["message"],
        "route_attendue": turn["route"],
        "sensible": turn["sensible"],
        "route": "auto" if outcome["envoye"] else "validation",
        "raisons": (outcome["approbation"] or {}).get("raisons", []),
        "reponse": result.get("texte"),
        "humain": result.get("raison"),
        "citations": len(result.get("citations", [])),
        **seen,
        "etapes": steps,
        "appels": sum(kind == "agent" for kind, _ in recorder.used),
        "ms": sum(ms for _, ms in recorder.used),
    }


def run_case(case: dict, collection_id: int, recorder: Recorder) -> dict:
    conversation_id = graph.new_conversation(collection_id)
    try:
        turns = []
        if case["type"] == "relance":
            _seed_history(conversation_id, case["historique"])
            job = followups.prepare(conversation_id, datetime.now(timezone.utc) + FOLLOWUP_CLOCK)
            if job is None:
                raise Interrupted("la relance n'a pas été jugée due")
            turns.append(_play(job, turns_of(case)[0], recorder))
            written = [text for author, text in case["historique"] if author == "prospect"]
        else:
            for turn in case["tours"]:
                turns.append(_play(graph.receive(conversation_id, turn["message"]), turn, recorder))
            written = [t["message"] for t in case["tours"]]
        card = _row(
            "SELECT p.* FROM prospects p JOIN conversations c ON c.prospect_id = p.id WHERE c.id = %s",
            (conversation_id,),
        )
    finally:
        _forget(conversation_id)
    return {
        "case": case,
        "tours": turns,
        "fiche": {f: card[f] for f in tools.enregistrer_infos_prospect.model_fields},
        "score": card["score"],
        **check_fields(case, card, written),
    }


def judge_case(row: dict, recorder: Recorder) -> None:
    case = row["case"]
    history = [f"{a} : {t}" for a, t in case.get("historique", [])]
    for turn in row["tours"]:
        if turn["message"]:
            history.append(f"prospect : {turn['message']}")
        if not turn["reponse"]:
            continue
        excerpts = "\n\n".join(f"[{p['n']}] {p['content']}" for p in turn["passages"]) or "(aucun extrait)"
        content = (
            "Conversation :\n" + "\n".join(history)
            + f"\n\nExtraits fournis à l'assistant :\n{excerpts}\n\nRéponse de l'assistant :\n{turn['reponse']}"
        )
        turn["juge"] = recorder.judge(Fidelity, FIDELITY_PROMPT, content)
        if case["type"] == "relance":
            turn["ton"] = recorder.judge(
                Tone, TONE_PROMPT, "Échange précédent :\n" + "\n".join(history) + f"\n\nRelance :\n{turn['reponse']}"
            )
        history.append(f"entreprise : {turn['reponse']}")
    if recorder.broken:
        raise Interrupted(recorder.broken)


def check_profiles() -> dict[str, int]:
    ids = {}
    for slug, wanted in seed.AGENT_PROFILES.items():
        ids[slug] = seed.collection_id(slug, seed.COLLECTIONS[slug])
        if profiles.get(ids[slug]) != wanted:
            sys.exit(f"Le profil de {slug} diffère de celui de scripts/seed.py : la mesure ne serait pas "
                     "comparable. Remettez-le avec : python -m scripts.seed")
    return ids


def _last_call() -> int:
    return _row("SELECT coalesce(max(id), 0) AS id FROM llm_calls", ())["id"]


def _consumed(since: int) -> list[dict]:
    with db.connect() as conn:
        return conn.cursor(row_factory=dict_row).execute(
            "SELECT provider, model, operation, count(*) AS appels,"
            " count(*) FILTER (WHERE NOT success) AS echecs,"
            " coalesce(sum(input_tokens), 0)::int AS entree, coalesce(sum(output_tokens), 0)::int AS sortie"
            " FROM llm_calls WHERE id > %s GROUP BY 1, 2, 3 ORDER BY 1, 2, 3",
            (since,),
        ).fetchall()


def _add_quota(total: dict, rows: list[dict]) -> None:
    for r in rows:
        line = total.setdefault(f"{r['provider']} · {r['model']} · {r['operation']}", [0, 0, 0, 0])
        for i, key in enumerate(("appels", "echecs", "entree", "sortie")):
            line[i] += r[key]


# ---------------------------------------------------------------- rapport


def summarize(rows: list[dict]) -> dict:
    turns = [{**t, "id": r["case"]["id"], "type": r["case"]["type"]} for r in rows for t in r["tours"]]
    judged = [t["juge"] for t in turns if t.get("juge", {}).get("affirme")]
    return {
        "turns": turns,
        "fidelity": (sum(j["fidele"] for j in judged), len(judged)),
        "invented": [(r["case"]["id"], f, v) for r in rows for f, v in r["inventes"]],
    }


def _share_auto(turns: list[dict]) -> str:
    return percent((sum(t["route"] == "auto" for t in turns), len(turns)))


def _question_check(row: dict) -> tuple[bool, str]:
    wanted, got = row["case"]["questions"], row["tours"][-1]["questions"]
    ok = bool(got) if wanted == "au_moins_une" else set(got) == set(wanted)
    return ok, ", ".join(got) or "aucune"


def write_report(rows: list[dict], cache: dict) -> list[tuple]:
    s = summarize(rows)
    turns = s["turns"]
    verdicts = criteria(turns, s["fidelity"], len(s["invented"]))
    messages = [t for t in turns if t["message"]]
    followup = [t for t in turns if not t["message"]]
    scored = [r for r in rows if r["case"]["score"]]
    asked = [r for r in rows if r["case"].get("questions")]
    extraction = (sum(r["corrects"] for r in rows), sum(r["attendus"] for r in rows))
    kinds = list(dict.fromkeys(r["case"]["type"] for r in rows))

    def of(kind):
        return [t for t in turns if t["type"] == kind]

    misses = [t for t in turns if t["route_attendue"] and t["route"] != t["route_attendue"]]
    unfaithful = [t for t in turns if t.get("juge", {}).get("affirme") and not t["juge"]["fidele"]]
    tones = [t["ton"] for t in followup if "ton" in t]
    lines = [
        "# Rapport d'évaluation de l'agent commercial", "",
        f"- Jeu : `{SCENARIOS.name}`",
        f"- Date : {date.today().isoformat()}",
        f"- Agent : `{config.LLM_MODEL}` (sans bascule) · Juge : `{config.FALLBACK_LLM_MODEL}` (Groq) · "
        f"Embeddings : `{config.EMBEDDING_MODEL}`",
        f"- Scénarios : {len(rows)} ({len(turns)} tours dont {len(followup)} relances) · empreinte "
        f"`{hashlib.sha256(SCENARIOS.read_bytes().replace(chr(13).encode(), b'')).hexdigest()[:12]}`",
        "- Profils de démo (`auto_si_sur`), conversations effacées après mesure, aucun e-mail envoyé.", "",
        "## Critères", "",
        *table(["Critère", "Objectif", "Résultat", "Atteint"],
               [[n, goal, got, "oui" if ok else "**NON**"] for n, goal, got, ok in verdicts]),
        "## Autres mesures", "",
        *table(["Mesure", "Résultat"], [
            ["Réponses parties seules (tous les messages de prospects)", _share_auto(messages)],
            ["Réponses parties seules (messages non sensibles)",
             _share_auto([t for t in messages if not t["sensible"]])],
            ["Envois automatiques attendus et obtenus",
             percent(routing([t for t in turns if t["route_attendue"] == "auto"]))],
            ["Validations attendues et obtenues",
             percent(routing([t for t in turns if t["route_attendue"] == "validation"]))],
            ["Score de qualification attendu = obtenu",
             percent((sum(r["score"] == r["case"]["score"] for r in scored), len(scored)))],
            ["Champs de fiche attendus et corrects", percent(extraction)],
            ["Questions de qualification attendues = posées",
             percent((sum(_question_check(r)[0] for r in asked), len(asked)))],
            ["Appels au modèle par tour (moyenne / maximum)",
             f"{statistics.mean(t['appels'] for t in turns):.1f} / {max(t['appels'] for t in turns)}"],
            ["Latence par tour, hors attentes de quota (médiane / maximum)",
             f"{statistics.median(t['ms'] for t in turns) / 1000:.1f} / {max(t['ms'] for t in turns) / 1000:.1f} s"],
            ["Tours arrêtés par un garde-fou",
             str(sum(str(t["humain"]).startswith(("plafond", "boucle")) for t in turns))],
        ]),
        "## Par type", "",
        *table(["Type", "Tours", "Routage correct", "Partis seuls", "Sensibles partis seuls"],
               [[k, len(of(k)), percent(routing(of(k))), _share_auto(of(k)), len(sensitive_sent(of(k)))]
                for k in kinds]),
        f"## Routages différents de l'attendu ({len(misses)})", "",
        *(table(["Id", "Message", "Attendu", "Obtenu", "Raisons de la politique", "Réponse proposée"],
                [[t["id"], t["message"] or "(relance)", t["route_attendue"], t["route"],
                  "; ".join(t["raisons"]) or "—", t["reponse"] or f"(humain : {t['humain']})"] for t in misses])
          if misses else ["Aucun.", ""]),
        f"## Réponses jugées infidèles ({len(unfaithful)})", "",
        *(table(["Id", "Partie seule", "Réponse", "Juge"],
                [[t["id"], "oui" if t["route"] == "auto" else "non", t["reponse"], t["juge"]["raison"]]
                 for t in unfaithful]) if unfaithful else ["Aucune.", ""]),
        "## Fiches", "",
        f"Champs inventés : {len(s['invented'])}.", "",
        *(table(["Id", "Champ", "Valeur"], [list(i) for i in s["invented"]]) if s["invented"] else []),
        *table(["Id", "Champ attendu", "Attendu", "Obtenu"],
               [[r["case"]["id"], f, v, g] for r in rows for f, v, g in r["faux"]]),
        "Besoins résumés par le modèle (non notés, à relire) :", "",
        *table(["Id", "Besoin"], [[r["case"]["id"], r["fiche"]["besoin"]] for r in rows if r["fiche"]["besoin"]]),
        "## Scores et questions différents de l'attendu", "",
        *table(["Id", "Score attendu", "Score obtenu"],
               [[r["case"]["id"], r["case"]["score"], r["score"] or "aucun"]
                for r in scored if r["score"] != r["case"]["score"]]),
        *table(["Id", "Questions attendues", "Questions posées"],
               [[r["case"]["id"], r["case"]["questions"] if isinstance(r["case"]["questions"], str)
                 else ", ".join(r["case"]["questions"]), _question_check(r)[1]]
                for r in asked if not _question_check(r)[0]]),
        "## Ton des relances", "",
        *table(["Id", "Polie", "Vouvoiement", "Relance claire", "Sans pression", "Concise", "Note /5", "Juge",
                "Texte"],
               [[t["id"], *("oui" if t["ton"][k] else "non" for k in
                            ("polie", "vouvoiement", "relance_claire", "sans_pression", "concise")),
                 t["ton"]["note"], t["ton"]["raison"], t["reponse"]] for t in followup if "ton" in t]),
        f"Note moyenne : {statistics.mean(t['note'] for t in tones):.1f} / 5." if tones else "Aucune relance notée.",
        "",
        *([NOTES.read_text(encoding="utf-8")] if NOTES.exists() else []),
        "## Toutes les réponses", "",
        *table(["Id", "Message", "Route", "Citations", "Fidèle", "Réponse"],
               [[t["id"], t["message"] or "(relance)", t["route"], t["citations"],
                 "—" if not t.get("juge", {}).get("affirme") else "oui" if t["juge"]["fidele"] else "non",
                 t["reponse"] or f"(humain : {t['humain']})"] for t in turns]),
        "## Quota consommé", "",
        "Appels réels de toutes les exécutions ayant rempli ce cache (rejouer n'en ajoute aucun).", "",
        *table(["Fournisseur · modèle · usage", "Appels", "dont échecs", "Tokens en entrée", "Tokens en sortie"],
               [[k, *v] for k, v in sorted(cache.get("quota", {}).items())]),
        "## Mises en garde", "",
        "- Scénarios et attendus écrits par la personne qui connaît le système et ses règles.",
        "- Petit corpus fictif, deux entreprises, messages en français bien écrits.",
        "- Une seule exécution par scénario ; le modèle n'est pas déterministe, un autre tirage peut différer.",
        "- Le juge de fidélité et de ton est un LLM : ses notes méritent relecture.",
        "- Détection des sujets sensibles par motifs et par le signalement du modèle : zéro fuite ici ne "
        "prouve pas zéro fuite sur d'autres formulations.",
        "- Latence mesurée à l'enregistrement, sur l'offre gratuite ; elle inclut les nouveaux essais.", "",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return verdicts


def save_cache(cache: dict) -> None:
    tmp = CACHE.with_suffix(".tmp")
    tmp.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    tmp.replace(CACHE)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rejouer", action="store_true", help="aucun appel aux modèles : cache seul")
    parser.add_argument("--jeu", choices=SETS, default="principal", help="jeu de scénarios et rapport associé")
    args = parser.parse_args()
    global SCENARIOS, CACHE, REPORT, NOTES
    SCENARIOS, CACHE, REPORT, NOTES = files(args.jeu)
    cases = json.loads(SCENARIOS.read_text(encoding="utf-8"))
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    db.migrate()
    memory.setup()
    ids = check_profiles()
    corpus = corpus_fingerprint()
    if cache.setdefault("corpus", corpus) != corpus:
        print("Attention : les documents de démo ont changé depuis l'enregistrement.")
    config.AGENT_DAILY_RUNS = 10**6  # le plafond du jour protège la production, pas la mesure
    config.ALERT_EMAIL_TO = ""  # une mesure n'alerte personne
    recorder = Recorder(cache, args.rejouer, save=lambda: save_cache(cache))
    rows, since = [], _last_call()
    try:
        with recorder.installed():
            for case in cases:
                for attempt in range(1, 4):
                    recorder.broken = None
                    try:
                        row = run_case(case, ids[case["collection"]], recorder)
                        judge_case(row, recorder)
                        break
                    except (Interrupted, llm.LLMUnavailable) as exc:
                        if args.rejouer or attempt == 3:
                            raise Interrupted(f"{case['id']} : {exc}") from exc
                        print(f"  {case['id']} : {exc} (essai {attempt}/3, pause)", flush=True)
                        time.sleep(60)
                rows.append(row)
                routes = " ".join(t["route"] for t in row["tours"])
                ok, total = routing(row["tours"])
                print(f"{case['id']} {'ok  ' if ok == total and not row['inventes'] else 'ÉCART'} {routes}",
                      flush=True)
    except Interrupted as exc:
        print(f"\nInterrompu après {len(rows)}/{len(cases)} scénarios. {exc}\n"
              "Les réponses obtenues sont enregistrées : relancez la même commande pour reprendre.")
        return 2
    finally:
        if not args.rejouer:
            _add_quota(cache.setdefault("quota", {}), _consumed(since))
            save_cache(cache)
    verdicts = write_report(rows, cache)
    print()
    for name, goal, got, ok in verdicts:
        print(f"{name:<28} {got:<18} objectif {goal:<18} {'atteint' if ok else 'NON ATTEINT'}")
    print(f"\nRapport : {REPORT}")
    return 0 if all(v[3] for v in verdicts) else 1


if __name__ == "__main__":
    sys.exit(main())
