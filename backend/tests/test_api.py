"""Route de chat, sans réseau ni base : recherche et LLM sont simulés."""

import json

import pytest
from fastapi.testclient import TestClient
from google.genai import errors
from langchain_core.messages import AIMessage, AIMessageChunk

from app import chat, config, llm, main, retrieval

HIT = retrieval.Hit(1, "CGV.pdf", 2, "Livraison : 5,90 euros.", 0.8, 1, 1, 0.03)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main, "collection_id", lambda *a, **k: 1)
    monkeypatch.setattr(llm, "_record", lambda *args, **kwargs: None)
    monkeypatch.setattr(config, "ACCESS_CODE", "code-de-test")
    main.limiter.reset()
    # sans `with` : pas de migration au démarrage
    return TestClient(main.app, headers={"X-Access-Code": "code-de-test"})


def found(monkeypatch, similarity):
    seen = []
    monkeypatch.setattr(
        retrieval,
        "search_documents",
        lambda cid, q, k: seen.append((cid, q, k)) or retrieval.Retrieval(similarity, [HIT]),
    )
    return seen


def post(client, question="Combien ?", history=()):
    response = client.post(
        "/api/collections/x/chat", json={"question": question, "history": list(history)}
    )
    assert response.headers["content-type"].startswith("text/event-stream")
    blocks = [b.split("\n") for b in response.text.strip().split("\n\n")]
    return [(name.removeprefix("event: "), json.loads(data[6:])) for name, data in blocks]


def forbidden(*args, **kwargs):
    raise AssertionError("le LLM ne devait pas être appelé")


def test_below_threshold_never_calls_the_llm(client, monkeypatch):
    found(monkeypatch, 0.1)
    monkeypatch.setattr(llm, "chat", forbidden)
    monkeypatch.setattr(llm, "stream_chat", forbidden)
    events = post(client)
    assert events[:2] == [("sources", []), ("token", chat.NOT_FOUND)]
    assert events[2][0] == "done"


def test_sources_then_tokens_then_done(client, monkeypatch):
    found(monkeypatch, 0.9)
    monkeypatch.setattr(llm, "chat", forbidden)  # pas d'historique : pas de reformulation
    monkeypatch.setattr(llm, "stream_chat", lambda *a, **k: iter(["5,90 euros ", "[1]."]))
    events = post(client)
    assert [name for name, _ in events] == ["sources", "token", "token", "done"]
    assert events[0][1][0] == {
        "n": 1, "document": "CGV.pdf", "page": 2, "excerpt": HIT.content, "content": HIT.content
    }


def test_follow_up_is_rewritten_with_last_six_messages(client, monkeypatch):
    seen = found(monkeypatch, 0.1)
    prompts = []
    monkeypatch.setattr(
        llm, "chat", lambda messages, **k: prompts.append(messages[1][1]) or AIMessage("Reformulée ?")
    )
    history = [{"role": "user", "content": f"message-{i}"} for i in range(8)]
    events = post(client, "Et là ?", history)
    assert seen == [(1, "Reformulée ?", config.TOP_K)]  # la collection contrôlée par la route
    assert events[-1][1]["search_question"] == "Reformulée ?"
    assert "message-1" not in prompts[0] and "message-2" in prompts[0]


class Down:
    def stream(self, messages):
        raise errors.ServerError(503, {"error": {"message": "panne", "status": "UNAVAILABLE"}})


def test_both_providers_down_gives_a_readable_error(client, monkeypatch):
    found(monkeypatch, 0.9)
    monkeypatch.setattr(llm, "MAX_ATTEMPTS", 1)
    monkeypatch.setattr(llm, "_gemini", lambda t: Down())
    monkeypatch.setattr(llm, "_groq", lambda t: Down())
    name, message = post(client)[-1]
    assert name == "error" and "momentanément indisponible" in message


def test_stream_falls_back_to_second_provider(client, monkeypatch):
    class Up:
        def stream(self, messages):
            return iter([AIMessageChunk(content="Réponse "), AIMessageChunk(content="[1]")])

    found(monkeypatch, 0.9)
    monkeypatch.setattr(llm, "MAX_ATTEMPTS", 1)
    monkeypatch.setattr(llm, "_gemini", lambda t: Down())
    monkeypatch.setattr(llm, "_groq", lambda t: Up())
    assert [d for n, d in post(client) if n == "token"] == ["Réponse ", "[1]"]


def test_blank_question_is_rejected(client):
    assert client.post("/api/collections/x/chat", json={"question": "   "}).status_code == 422


@pytest.mark.parametrize("code", ["", "mauvais"])
def test_access_code_is_required(client, code):
    response = client.get("/api/collections", headers={"X-Access-Code": code})
    assert response.status_code == 401


def test_empty_configured_code_rejects_everything(client, monkeypatch):
    monkeypatch.setattr(config, "ACCESS_CODE", "")
    assert client.get("/api/collections", headers={"X-Access-Code": ""}).status_code == 401
