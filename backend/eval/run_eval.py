"""Évaluation du RAG sur eval/dataset.json. Écrit eval/report.md.

Usage : docker compose exec backend python -m eval.run_eval [--min-similarity 0.6] [--top-k 5]

Reprise : chaque résultat est enregistré dans eval/cache.json dès qu'il est obtenu. Si un quota
est épuisé, le script s'arrête ; le relancer reprend là où il en était.
"""

import argparse
import hashlib
import json
import re
import statistics
import sys
import time
from datetime import date
from pathlib import Path

from pydantic import BaseModel, ValidationError

from app import chat, config, db, llm, retrieval

HERE = Path(__file__).parent
DATASET, CACHE, REPORT = HERE / "dataset.json", HERE / "cache.json", HERE / "report.md"
NOTES = HERE / "notes.md"  # décisions et relecture humaine, reprises dans le rapport
DEPTH = 10  # chunks conservés par question, pour comparer plusieurs TOP_K sans nouvel appel
THRESHOLDS = [0.55, 0.57, 0.58, 0.59, 0.60, 0.61, 0.62, 0.63, 0.64, 0.66, 0.68]
TOP_KS = [1, 3, 4, 5, 6, 8]
ANSWER_PAUSE_S = 5  # ménage le quota par minute de Gemini
JUDGE_TOKENS_PER_MIN = 7000  # le palier gratuit de Groq en autorise environ 8 000

# LLM-as-judge : un second modèle note la réponse selon une grille fixe. La sortie est un JSON
# validé par Pydantic : une réponse du juge mal formée est rejetée, jamais interprétée au hasard.
JUDGE_PROMPT = """Tu évalues la réponse d'un assistant documentaire.
Réponds uniquement par un objet JSON : {"correct": bool, "faithful": bool, "reason": str}
- correct : la réponse contient les informations de la réponse attendue et ne les contredit pas.
  La formulation est libre et des détails supplémentaires exacts sont acceptés.
- faithful : chaque affirmation de la réponse est appuyée par les extraits fournis. Une seule
  information absente des extraits ou déformée donne false. Juge uniquement d'après les extraits.
- reason : une phrase en français expliquant la note."""


class Verdict(BaseModel):
    correct: bool
    faithful: bool
    reason: str


# ---------------------------------------------------------------- mesures


def is_refusal(answer: str) -> bool:
    """Refus net : la phrase prévue et rien d'autre (citations et guillemets ignorés)."""
    text = re.sub(r"\[\d+\]|【\d+】|[\"«»]", "", answer)
    return " ".join(text.split()).rstrip(" .") == chat.NOT_FOUND.rstrip(".")


def accepted(case: dict) -> list[tuple[str, int]]:
    if not case["expected_document"]:
        return []
    main = [(case["expected_document"], case["expected_page"])]
    return main + [(a["document"], a["page"]) for a in case.get("also_accepted", [])]


def passed_chunks(retrieved: dict, min_similarity: float, top_k: int) -> list[dict]:
    """Même règle que l'application : rien sous le seuil, sinon les top_k après fusion."""
    return retrieved["ranked"][:top_k] if retrieved["best"] >= min_similarity else []


def hit(case: dict, chunks: list[dict], with_page: bool = False) -> bool:
    # Hit rate @k : le document attendu figure-t-il parmi les k extraits donnés au LLM ?
    if with_page:
        return any((c["filename"], c["page"]) in accepted(case) for c in chunks)
    return any(c["filename"] in {d for d, _ in accepted(case)} for c in chunks)


def score(case: dict, chunks: list[dict], answer: str, verdict: dict | None) -> dict:
    """Note une question. None = la mesure ne s'applique pas à ce cas."""
    refused = is_refusal(answer)
    answerable = case["type"] != "sans_reponse"
    cited = {int(n) for n in re.findall(r"[\[【](\d+)[\]】]", answer)}
    cited_chunks = [c for n, c in enumerate(chunks, start=1) if n in cited]
    correct = bool(verdict and verdict["correct"]) and not refused if answerable else refused
    return {
        "refused": refused,
        "hit_doc": hit(case, chunks) if answerable else None,
        "hit_page": hit(case, chunks, with_page=True) if answerable else None,
        "correct": correct,
        # Fidélité : tout ce qui est affirmé vient-il des extraits ? Un refus n'affirme rien.
        "faithful": None if refused else bool(verdict and verdict["faithful"]),
        "negative_ok": (correct and hit(case, cited_chunks)) if case["type"] == "negative_sourcee" else None,
    }


def rate(rows: list[dict], key: str) -> tuple[int, int]:
    values = [r[key] for r in rows if r[key] is not None]
    return sum(values), len(values)


def percent(pair: tuple[int, int]) -> str:
    ok, total = pair
    return f"{100 * ok / total:.0f} % ({ok}/{total})" if total else "—"


def summarize(rows: list[dict]) -> dict:
    answerable = [r for r in rows if r["type"] != "sans_reponse"]
    unanswerable = [r for r in rows if r["type"] == "sans_reponse"]
    times = [r["latency_ms"] for r in rows]
    return {
        "Hit rate (document)": percent(rate(answerable, "hit_doc")),
        "Hit rate (document + page)": percent(rate(answerable, "hit_page")),
        "Exactitude (questions avec réponse)": percent(rate(answerable, "correct")),
        "Fidélité aux sources (réponses données)": percent(rate(rows, "faithful")),
        "Refus correct (sans réponse)": percent(rate(unanswerable, "correct")),
        "Réponse négative correcte et sourcée": percent(rate(rows, "negative_ok")),
        "Latence moyenne / médiane": f"{statistics.mean(times):.0f} / {statistics.median(times):.0f} ms"
        if times else "—",
    }


def failure_reason(r: dict) -> str | None:
    if r["type"] == "sans_reponse":
        return None if r["correct"] else f"n'a pas refusé. Juge : {r['judge_reason']}"
    if r["refused"]:
        if not r["passed"]:
            return f"refus à tort : sous le seuil (cosinus {r['best']:.3f})"
        where = "le bon passage était pourtant fourni" if r["hit_page"] else "bon passage non retrouvé"
        return f"refus à tort par le modèle ({where})"
    problems = []
    if not r["correct"]:
        problems.append("réponse incorrecte")
    if r["faithful"] is False:
        problems.append("infidèle aux sources")
    if r["negative_ok"] is False and r["correct"]:
        problems.append("négation sans citation du bon document")
    if not problems:
        return None
    return f"{', '.join(problems)}. Juge : {r['judge_reason']}"


# ---------------------------------------------------------------- exécution


def load_cache() -> dict:
    if CACHE.exists():
        return json.loads(CACHE.read_text(encoding="utf-8"))
    return {"retrieval": {}, "answers": {}, "runs": {}}


def save_cache(cache: dict) -> None:
    tmp = CACHE.with_suffix(".tmp")
    tmp.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(CACHE)  # écriture atomique : une interruption ne corrompt pas la reprise


def digest(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()[:16]


def corpus_fingerprint() -> str:
    with db.connect() as conn:
        rows = conn.execute(  # les seules démos : les espaces des visiteurs n'invalident pas le cache
            "SELECT k.id, md5(k.content) FROM chunks k JOIN documents d ON d.id = k.document_id"
            " JOIN collections c ON c.id = d.collection_id WHERE c.is_demo ORDER BY k.id"
        ).fetchall()
    return digest(rows)


def retrieve(case: dict, cache: dict, corpus: str) -> dict:
    key = digest(corpus, config.EMBEDDING_MODEL, case["collection"], case["question"])
    if key not in cache["retrieval"]:
        wanted, config.TOP_K = config.TOP_K, DEPTH
        try:
            started = time.perf_counter()
            result = retrieval.search(case["collection"], case["question"])
            elapsed = int((time.perf_counter() - started) * 1000)
        finally:
            config.TOP_K = wanted
        cache["retrieval"][key] = {
            "best": result.best_similarity,
            "ms": elapsed,
            "ranked": [
                {"id": h.id, "filename": h.filename, "page": h.page, "content": h.content}
                for h in result.ranked
            ],
        }
        save_cache(cache)
    return cache["retrieval"][key]


def ask_judge(case: dict, chunks: list[dict], answer: str) -> dict:
    excerpts = "\n\n".join(f"[{n}] {c['content']}" for n, c in enumerate(chunks, start=1))
    prompt = (
        f"Question : {case['question']}\nRéponse attendue : {case['expected_answer']}\n\n"
        f"Extraits fournis à l'assistant :\n{excerpts}\n\nRéponse de l'assistant :\n{answer}"
    )
    for attempt in range(3):
        reply = llm.judge([("system", JUDGE_PROMPT), ("human", prompt)])
        tokens = (reply.usage_metadata or {}).get("total_tokens", 2000)
        time.sleep(tokens * 60 / JUDGE_TOKENS_PER_MIN)
        try:
            return Verdict.model_validate_json(reply.text).model_dump()
        except ValidationError:
            print(f"  juge : JSON invalide (essai {attempt + 1}/3)")
    raise llm.LLMUnavailable("Le juge n'a pas produit de JSON valide.")


def evaluate(case: dict, cache: dict, corpus: str) -> dict:
    found = retrieve(case, cache, corpus)
    chunks = passed_chunks(found, config.MIN_SIMILARITY, config.TOP_K)
    key = digest(chat.ANSWER_PROMPT, config.LLM_MODEL, case["question"], [c["id"] for c in chunks])
    entry = cache["answers"].get(key)
    if entry is None:
        if chunks:
            hits = [retrieval.Hit(c["id"], c["filename"], c["page"], c["content"], 0, None, None, 0)
                    for c in chunks]
            messages = chat.answer_messages(case["question"], hits)
            started = time.perf_counter()
            # Sans bascule : on évalue Gemini ; un quota épuisé interrompt au lieu de fausser.
            answer = "".join(llm.stream_chat(messages, operation="answer", fallback=False))
            entry = {"answer": answer, "ms": int((time.perf_counter() - started) * 1000)}
            time.sleep(ANSWER_PAUSE_S)
        else:
            entry = {"answer": chat.NOT_FOUND, "ms": 0}
        cache["answers"][key] = entry
        save_cache(cache)
    judged_key = digest(JUDGE_PROMPT, config.FALLBACK_LLM_MODEL, case["expected_answer"])
    verdict = entry.get("verdicts", {}).get(judged_key)
    if verdict is None and not is_refusal(entry["answer"]):
        verdict = ask_judge(case, chunks, entry["answer"])
        entry.setdefault("verdicts", {})[judged_key] = verdict
        save_cache(cache)
    return {
        **{k: case[k] for k in ("id", "collection", "type", "question", "expected_answer")},
        **score(case, chunks, entry["answer"], verdict),
        "answer": entry["answer"],
        "judge_reason": verdict["reason"] if verdict else "",
        "best": found["best"],
        "passed": len(chunks),
        "latency_ms": found["ms"] + entry["ms"],
    }


def evaluate_with_retries(case: dict, cache: dict, corpus: str, pause_s: int = 15) -> dict:
    """Un incident réseau (délai dépassé...) est réessayé ; s'il persiste, on s'arrête proprement."""
    for attempt in range(1, 4):
        try:
            return evaluate(case, cache, corpus)
        except llm.LLMUnavailable:
            raise
        except Exception as exc:
            print(f"  {case['id']} : {type(exc).__name__}, essai {attempt}/3", flush=True)
            last = exc
            time.sleep(pause_s)
    raise llm.LLMUnavailable(llm.redact(f"Échec répété : {type(last).__name__}: {last}"))


# ---------------------------------------------------------------- rapport


def table(headers: list[str], rows: list[list]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines += ["| " + " | ".join(str(c).replace("|", "\\|").replace("\n", " ") for c in r) + " |" for r in rows]
    return lines + [""]


def grouped(rows: list[dict], field: str) -> list[str]:
    names = sorted({r[field] for r in rows})
    summaries = [summarize([r for r in rows if r[field] == name]) for name in names]
    return table(["Mesure", *names], [[m, *(s[m] for s in summaries)] for m in summaries[0]])


def calibration(cases: list[dict], retrieved: list[dict], top_k: int) -> list[str]:
    pairs = list(zip(cases, retrieved))
    answerable = [(c, r) for c, r in pairs if c["type"] != "sans_reponse"]
    others = [(c, r) for c, r in pairs if c["type"] == "sans_reponse"]
    threshold_rows = [
        [f"{t:.2f}",
         f"{sum(r['best'] < t for _, r in answerable)}/{len(answerable)}",
         f"{sum(r['best'] < t for _, r in others)}/{len(others)}",
         percent((sum(hit(c, passed_chunks(r, t, top_k)) for c, r in answerable), len(answerable)))]
        for t in THRESHOLDS
    ]
    k_rows = [
        [k,
         percent((sum(hit(c, r["ranked"][:k]) for c, r in answerable), len(answerable))),
         percent((sum(hit(c, r["ranked"][:k], True) for c, r in answerable), len(answerable))),
         f"{statistics.mean(sum(len(x['content']) for x in r['ranked'][:k]) for _, r in pairs):.0f}"]
        for k in TOP_KS
    ]
    low = min(r["best"] for _, r in answerable)
    high = max(r["best"] for _, r in others)
    return [
        "## Calibrage de MIN_SIMILARITY (recherche seule)", "",
        f"Cosinus le plus bas d'une question avec réponse : **{low:.3f}**. "
        f"Le plus haut d'une question sans réponse : **{high:.3f}**.", "",
        *table(["Seuil", "Questions avec réponse bloquées à tort", "Sans réponse bloquées par le seuil",
                f"Hit rate document @{top_k}"], threshold_rows),
        "## Calibrage de TOP_K (avant seuil)", "",
        *table(["TOP_K", "Hit rate (document)", "Hit rate (document + page)", "Caractères envoyés au LLM (moyenne)"], k_rows),
    ]


def write_report(cases, retrieved, rows, cache) -> None:
    failures = [(r, failure_reason(r)) for r in rows]
    failures = [(r, why) for r, why in failures if why]
    runs = cache["runs"]
    comparison = []
    if len(runs) > 1:
        metrics = next(iter(runs.values()))
        comparison = ["## Comparaison des réglages", "",
                      *table(["Mesure", *runs], [[m, *(run[m] for run in runs.values())] for m in metrics])]
    lines = [
        "# Rapport d'évaluation DocuQA", "",
        f"- Date : {date.today().isoformat()}",
        f"- Génération : `{config.LLM_MODEL}` · Juge : `{config.FALLBACK_LLM_MODEL}` (Groq) · "
        f"Embeddings : `{config.EMBEDDING_MODEL}`",
        f"- Réglages de ce rapport : `MIN_SIMILARITY={config.MIN_SIMILARITY:.2f}`, `TOP_K={config.TOP_K}`",
        f"- Questions : {len(cases)}", "",
        "## Résultats globaux", "",
        *table(["Mesure", "Résultat"], [list(kv) for kv in summarize(rows).items()]),
        "## Par type", "", *grouped(rows, "type"),
        "## Par collection", "", *grouped(rows, "collection"),
        *comparison,
        *([NOTES.read_text(encoding="utf-8")] if NOTES.exists() else []),
        *calibration(cases, retrieved, config.TOP_K),
        f"## Questions ratées ({len(failures)})", "",
        *(table(["Id", "Question", "Attendu", "Obtenu", "Raison"],
                [[r["id"], r["question"], r["expected_answer"], r["answer"], why] for r, why in failures])
          if failures else ["Aucune.", ""]),
        "## Toutes les réponses", "",
        *table(["Id", "Type", "Cosinus", "Correct", "Fidèle", "Réponse"],
               [[r["id"], r["type"], f"{r['best']:.3f}", "oui" if r["correct"] else "non",
                 {True: "oui", False: "non", None: "—"}[r["faithful"]], r["answer"]] for r in rows]),
        "## Limites de cette mesure", "",
        "- Corpus très petit (31 chunks) : le hit rate est plus facile à atteindre qu'en situation réelle.",
        "- Le juge est un LLM : ses notes peuvent être fausses et méritent une relecture.",
        "- Une seule exécution par question ; le modèle de génération n'est pas déterministe.",
        "- Questions rédigées par la personne qui connaît les documents.", "",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8", newline="\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--min-similarity", type=float, default=config.MIN_SIMILARITY)
    parser.add_argument("--top-k", type=int, default=config.TOP_K)
    args = parser.parse_args()
    config.MIN_SIMILARITY, config.TOP_K = args.min_similarity, args.top_k

    cases = json.loads(DATASET.read_text(encoding="utf-8"))
    cache, corpus, rows = load_cache(), corpus_fingerprint(), []
    print(f"{len(cases)} questions, MIN_SIMILARITY={config.MIN_SIMILARITY}, TOP_K={config.TOP_K}")
    try:
        for case in cases:
            row = evaluate_with_retries(case, cache, corpus)
            rows.append(row)
            state = "ok" if failure_reason(row) is None else "RATÉ"
            print(f"{case['id']} {state:<5} cos={row['best']:.3f}  {case['question']}", flush=True)
    except llm.LLMUnavailable as exc:
        print(f"\nInterrompu après {len(rows)}/{len(cases)} questions : {exc}\n"
              "Les résultats sont enregistrés. Relancez la même commande pour reprendre.")
        return 2
    cache["runs"][f"seuil {config.MIN_SIMILARITY:.2f}, top {config.TOP_K}"] = summarize(rows)
    save_cache(cache)
    write_report(cases, [retrieve(c, cache, corpus) for c in cases], rows, cache)
    print()
    for name, value in summarize(rows).items():
        print(f"{name:<42} {value}")
    print(f"\nRapport : {REPORT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
