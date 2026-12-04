"""Phase 8 : délais, redémarrage, limites de débit, code d'accès, CORS, fichiers."""

import contextlib
import io
import re
import socket
import threading
import zipfile

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessageChunk
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq

from app import config, db, ingest, llm, main, retrieval

CODE = {"X-Access-Code": "code-de-test"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(config, "ACCESS_CODE", "code-de-test")
    monkeypatch.setattr(main, "collection_id", lambda *a, **k: 1)
    monkeypatch.setattr(retrieval, "search_documents", lambda *a: retrieval.Retrieval(0.0, []))
    monkeypatch.setattr(ingest, "register", lambda *a: 1)
    monkeypatch.setattr(ingest, "process", lambda *a: "ready")
    main.limiter.reset()
    yield TestClient(main.app, headers=CODE)
    main.limiter.reset()


def ask(client, slug="x", **headers):
    return client.post(f"/api/collections/{slug}/chat", json={"question": "q"}, headers=headers)


def upload(client, slug="x", **headers):
    files = {"file": ("a.txt", b"texte")}
    return client.post(f"/api/collections/{slug}/documents", files=files, headers=headers)


# ------------------------------------------------------------ délai dépassé


@pytest.fixture
def silent_server():
    """Accepte la connexion et ne répond jamais : produit les vraies exceptions de délai."""
    sink = socket.socket()
    sink.bind(("127.0.0.1", 0))
    sink.listen(20)
    yield f"http://127.0.0.1:{sink.getsockname()[1]}"
    sink.close()


def test_gemini_timeout_falls_back_to_groq(silent_server, monkeypatch):
    gemini = ChatGoogleGenerativeAI(
        model="m", google_api_key="x", timeout=1, max_retries=1, base_url=silent_server
    )

    class Up:
        def stream(self, messages):
            return iter([AIMessageChunk(content="secours")])

    rows = []
    monkeypatch.setattr(llm, "_record", lambda op, provider, *a, error=None, **k: rows.append((provider, error is None)))
    monkeypatch.setattr(llm, "_gemini", lambda t: gemini)
    monkeypatch.setattr(llm, "_groq", lambda t: Up())
    assert "".join(llm.stream_chat("q", operation="answer")) == "secours"
    # Un seul nouvel essai sur délai dépassé (et non trois), puis bascule.
    assert rows == [("gemini", False), ("gemini", False), ("groq", True)]


@pytest.mark.parametrize(
    "failures, expected",
    [
        (["quota"] * 3, 3),
        (["timeout"] * 3, 2),
        (["quota", "timeout", "quota"], 3),
        (["timeout", "quota", "timeout"], 3),
    ],
)
def test_attempts_depend_on_the_kind_of_failure(failures, expected, monkeypatch):
    class Quota(Exception):
        status_code = 429

    calls = []

    def fail():
        calls.append(1)
        raise {"quota": Quota, "timeout": TimeoutError}[failures[len(calls) - 1]]()

    monkeypatch.setattr(llm, "_record", lambda *a, **k: None)
    with pytest.raises((Quota, TimeoutError)):
        llm._call("answer", "gemini", "m", fail, base_wait=0)
    assert len(calls) == expected


def test_groq_and_embedding_timeouts_are_retryable(silent_server, monkeypatch):
    groq = ChatGroq(model="m", api_key="x", timeout=1, max_retries=0, base_url=silent_server)
    with pytest.raises(Exception) as caught:
        groq.invoke("q")
    assert llm.is_retryable(caught.value)

    monkeypatch.setattr(config, "LLM_TIMEOUT_S", 1)
    monkeypatch.setattr(config, "GOOGLE_API_KEY", "x")
    monkeypatch.setenv("GOOGLE_GEMINI_BASE_URL", silent_server)
    llm._embedder.cache_clear()
    try:
        with pytest.raises(Exception) as caught:
            llm._embedder().embed_query("q")
        assert llm.is_retryable(caught.value)
    finally:
        llm._embedder.cache_clear()


def test_every_llm_client_has_an_explicit_timeout(monkeypatch):
    monkeypatch.setattr(config, "GOOGLE_API_KEY", "x")
    monkeypatch.setattr(config, "GROQ_API_KEY", "x")
    for cached in (llm._gemini, llm._groq, llm._embedder):
        cached.cache_clear()
    try:
        assert llm._gemini(0).timeout == config.LLM_TIMEOUT_S
        assert llm._groq(0).request_timeout == config.LLM_TIMEOUT_S
        assert llm._embedder().client._api_client._http_options.timeout == config.LLM_TIMEOUT_S * 1000
    finally:
        for cached in (llm._gemini, llm._groq, llm._embedder):
            cached.cache_clear()


# ------------------------------------------------------------ erreurs réseau


@pytest.fixture
def cutting_server():
    """Accepte la connexion puis raccroche sans répondre."""
    server = socket.create_server(("127.0.0.1", 0))

    def serve():
        with contextlib.suppress(OSError):  # fermeture du serveur en fin de test
            while True:
                conn, _ = server.accept()
                conn.recv(1000)
                conn.close()

    threading.Thread(target=serve, daemon=True).start()
    yield f"http://127.0.0.1:{server.getsockname()[1]}"
    server.close()


# DNS introuvable, connexion refusée, connexion coupée : de vraies pannes, les vraies exceptions.
@pytest.fixture(params=["dns", "refusee", "coupee"])
def broken_url(request, cutting_server):
    return {
        "dns": "http://hote-inexistant.invalid",
        "refusee": "http://127.0.0.1:1",
        "coupee": cutting_server,
    }[request.param]


def test_network_errors_are_retried_then_fall_back(broken_url, monkeypatch):
    gemini = ChatGoogleGenerativeAI(
        model="m", google_api_key="x", timeout=10, max_retries=1, base_url=broken_url
    )

    class Up:
        def stream(self, messages):
            return iter([AIMessageChunk(content="secours")])

    rows = []
    monkeypatch.setattr(llm, "_record", lambda op, provider, *a, error=None, **k: rows.append((provider, error is None)))
    monkeypatch.setattr(llm, "_gemini", lambda t: gemini)
    monkeypatch.setattr(llm, "_groq", lambda t: Up())
    monkeypatch.setattr("tenacity.nap.time.sleep", lambda s: None)  # backoff sans attente
    assert "".join(llm.stream_chat("q", operation="answer")) == "secours"
    assert rows == [("gemini", False)] * llm.MAX_ATTEMPTS + [("groq", True)]


def test_groq_and_embedding_network_errors_are_retryable(broken_url, monkeypatch):
    groq = ChatGroq(model="m", api_key="x", timeout=10, max_retries=0, base_url=broken_url)
    with pytest.raises(Exception) as caught:
        groq.invoke("q")
    assert llm.is_retryable(caught.value)

    monkeypatch.setattr(config, "GOOGLE_API_KEY", "x")
    monkeypatch.setenv("GOOGLE_GEMINI_BASE_URL", broken_url)
    llm._embedder.cache_clear()
    try:
        with pytest.raises(Exception) as caught:
            llm._embedder().embed_query("q")
        assert llm.is_retryable(caught.value)
    finally:
        llm._embedder.cache_clear()


def test_client_side_errors_are_not_retried():
    assert not llm.is_retryable(ValueError("modèle inconnu"))
    assert not llm.is_retryable(FileNotFoundError())  # une OSError, mais pas réseau


# ------------------------------------------------------------ redémarrage


def test_interrupted_documents_become_errors():
    """Contre la vraie base, dans une transaction annulée : rien n'est modifié."""
    with db.connect() as conn:
        try:
            cid = conn.execute(
                "INSERT INTO collections (slug, name) VALUES ('zz-test-restart', 't') RETURNING id"
            ).fetchone()[0]
            for sha, status in (("a", "processing"), ("b", "ready")):
                conn.execute(
                    "INSERT INTO documents (collection_id, filename, sha256, status) VALUES (%s, %s, %s, %s)",
                    (cid, f"{sha}.txt", sha, status),
                )
            assert db.fail_interrupted(conn) >= 1
            rows = conn.execute(
                "SELECT status, error FROM documents WHERE collection_id = %s ORDER BY sha256", (cid,)
            ).fetchall()
            assert rows == [("error", db.INTERRUPTED), ("ready", None)]
        finally:
            conn.rollback()


# ------------------------------------------------------------ limites de débit


def test_chat_limit_per_minute_is_shared_by_all_collections(client):
    codes = [ask(client, slug="a" if i % 2 else "b").status_code for i in range(11)]
    assert codes == [200] * 10 + [429]
    assert "Trop de requêtes" in ask(client).json()["detail"]


def test_chat_limit_per_day(client, monkeypatch):
    monkeypatch.setattr(config, "CHAT_RATE_LIMIT", "1000/minute;100/day")
    codes = [ask(client).status_code for _ in range(101)]
    assert codes.count(200) == 100 and codes[-1] == 429


def test_upload_limit_per_day(client):
    codes = [upload(client, slug=f"c{i}").status_code for i in range(21)]
    assert codes == [202] * 20 + [429]


def test_forged_forwarded_header_does_not_escape_the_limit(client):
    # Sans proxy de confiance, X-Forwarded-For est ignoré par l'application.
    codes = [ask(client, **{"X-Forwarded-For": f"10.0.0.{i}"}).status_code for i in range(11)]
    assert codes[-1] == 429


def test_rejected_code_does_not_consume_the_quota(client):
    for _ in range(15):
        assert ask(client, **{"X-Access-Code": "faux"}).status_code == 401
    assert ask(client).status_code == 200


# ------------------------------------------------------------ code d'accès et CORS


def test_every_api_route_but_health_requires_the_code(client):
    paths = main.app.openapi()["paths"]
    checked = 0
    for path, operations in paths.items():
        if path == "/api/health" or path.startswith("/api/contact/"):  # page contact : publique
            continue
        url = re.sub(r"\{\w+\}", "1", path)
        for method in operations:
            assert client.request(method, url, headers={"X-Access-Code": ""}).status_code == 401, path
            checked += 1
    assert checked >= 6


def test_cors_allows_only_the_configured_origin():
    app = FastAPI()
    main.enable_cors(app, "https://demo.example")
    app.get("/x")(lambda: "ok")
    client = TestClient(app)

    def preflight(origin):
        headers = {"Origin": origin, "Access-Control-Request-Method": "POST"}
        return client.options("/x", headers=headers).headers.get("access-control-allow-origin")

    assert preflight("https://demo.example") == "https://demo.example"
    assert preflight("https://pirate.example") is None


# ------------------------------------------------------------ fichiers


def docx(extra: int = 0, name: str = "word/document.xml") -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(name, b"<x/>" + b"0" * extra)
    return buffer.getvalue()


@pytest.mark.parametrize(
    "name, data, status",
    [
        ("a.exe", b"MZ", 415),
        ("a.pdf", b"MZ renomme", 415),
        ("a.txt", b"MZ\x00\x00binaire", 415),
        ("a.docx", b"pas une archive", 415),
        ("a.docx", docx(name="autre.xml"), 415),
        ("bombe.docx", docx(extra=ingest.MAX_UNZIPPED), 413),
        ("a.txt", b"a" * (ingest.MAX_BYTES + 1), 413),
    ],
    ids=["exe", "faux-pdf", "faux-txt", "faux-docx", "zip", "bombe", "trop-gros"],
)
def test_invalid_files_are_rejected(name, data, status):
    with pytest.raises(ingest.Rejected) as caught:
        ingest.validate(name, data)
    assert caught.value.status == status


def test_valid_files_are_accepted():
    ingest.validate("a.pdf", b"%PDF-1.7 ...")
    ingest.validate("a.docx", docx())
    ingest.validate("a.md", "# Été".encode("cp1252"))


def test_oversized_body_is_refused_before_being_read(client, monkeypatch):
    monkeypatch.setattr(ingest, "register", lambda *a: pytest.fail("le corps ne devait pas être lu"))
    files = {"file": ("a.txt", b"a" * (ingest.MAX_BYTES + 200_000))}
    assert client.post("/api/collections/x/documents", files=files).status_code == 413
