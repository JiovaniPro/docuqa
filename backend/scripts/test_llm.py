"""Test réel de la couche LLM (consomme un peu de quota).

Usage : docker compose exec backend python -m scripts.test_llm
"""

import sys
from unittest.mock import patch

from google.genai import errors
from langchain_google_genai import ChatGoogleGenerativeAI

from app import config, db, llm

QUESTION = "En une phrase : qu'est-ce qu'une PME ?"
results = []


def step(name, fn):
    print(f"\n=== {name} ===")
    try:
        fn()
        results.append((name, "OK"))
    except Exception as exc:
        print(llm.redact(f"{type(exc).__name__}: {exc}"))
        results.append((name, "KO"))


def last_provider():
    with db.connect() as conn:
        return conn.execute("SELECT provider FROM llm_calls ORDER BY id DESC LIMIT 1").fetchone()[0]


def chat_gemini():
    msg = llm.chat(QUESTION, operation="answer")
    print(f"Modèle : {msg.response_metadata.get('model_name')}\nRéponse : {msg.text}")
    assert msg.text.strip()
    assert last_provider() == "gemini", "Gemini n'a pas répondu (bascule vers Groq)"


def embeddings():
    query = llm.embed_query("délai de retour")
    docs = llm.embed_docs(["Retours sous 14 jours.", "Livraison en 48 h."])
    print(f"Taille embedding question : {len(query)}")
    print(f"Taille embeddings documents : {[len(v) for v in docs]}")
    assert len(query) == 768 and [len(v) for v in docs] == [768, 768]


def fallback():
    boom = errors.ServerError(503, {"error": {"message": "panne simulée", "status": "UNAVAILABLE"}})
    with patch.object(ChatGoogleGenerativeAI, "invoke", side_effect=boom) as fake:
        msg = llm.chat(QUESTION, operation="answer")
    print(f"Essais Gemini simulés en échec : {fake.call_count}")
    print(f"Modèle : {msg.response_metadata.get('model_name')}\nRéponse : {msg.text}")
    assert fake.call_count == llm.MAX_ATTEMPTS
    assert last_provider() == "groq"


def show_calls():
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT id, operation, provider, model, input_tokens, output_tokens, latency_ms,"
            " success, left(error, 60) FROM llm_calls ORDER BY id DESC LIMIT 10"
        ).fetchall()
    print("id | operation | provider | model | in | out | ms | success | error")
    for row in reversed(rows):
        print(" | ".join("-" if v is None else str(v) for v in row))
    assert rows


missing = [
    name
    for name in ("GOOGLE_API_KEY", "GROQ_API_KEY", "LLM_MODEL", "FALLBACK_LLM_MODEL", "EMBEDDING_MODEL")
    if not getattr(config, name)
]
if missing:
    sys.exit("Variables vides dans .env : " + ", ".join(missing))

step("1. Chat Gemini", chat_gemini)
step("2. Embeddings 768", embeddings)
step("3. Bascule vers Groq", fallback)
step("4. Journal llm_calls", show_calls)

print("\n=== Bilan ===")
for name, status in results:
    print(f"{status}  {name}")
sys.exit(any(status == "KO" for _, status in results))
