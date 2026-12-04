"""Espaces personnels, sur une vraie base Postgres temporaire (créée puis supprimée)."""

import psycopg
import pytest
from fastapi.testclient import TestClient

from app import config, db, ingest, llm, main, retrieval, workspaces

CODE = "code-de-test"
VECTOR = [1.0] + [0.0] * 767  # même vecteur partout : seul le filtre par collection peut isoler
TEXT = "Le code secret de cet espace est {}."


@pytest.fixture(scope="module")
def database():
    base = db.DATABASE_URL.rsplit("/", 1)[0]
    name = "docuqa_test_espaces"
    with psycopg.connect(db.DATABASE_URL, autocommit=True) as admin:
        admin.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
        admin.execute(f"CREATE DATABASE {name}")
    yield f"{base}/{name}"
    with psycopg.connect(db.DATABASE_URL, autocommit=True) as admin:
        admin.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")


@pytest.fixture
def client(database, monkeypatch):
    monkeypatch.setattr(db, "DATABASE_URL", database)
    db.migrate()
    with db.connect() as conn:
        conn.execute("TRUNCATE collections, workspace_creations, daily_usage CASCADE")
        conn.execute("INSERT INTO collections (slug, name, is_demo) VALUES ('demo', 'Démo', true)")
    monkeypatch.setattr(config, "ACCESS_CODE", CODE)
    monkeypatch.setattr(config, "MIN_SIMILARITY", 0.0)
    monkeypatch.setattr(llm, "embed_docs", lambda texts: [VECTOR] * len(texts))
    monkeypatch.setattr(llm, "embed_query", lambda text: VECTOR)
    monkeypatch.setattr(llm, "stream_chat", lambda *a, **k: iter(["réponse [1]"]))
    main.limiter.reset()
    yield TestClient(main.app, headers={"X-Access-Code": CODE})
    main.limiter.reset()


def sql(query, params=()):
    with db.connect() as conn:
        cursor = conn.execute(query, params)
        return cursor.fetchall() if cursor.description else None


def space(client, name="Mon espace"):
    response = client.post("/api/workspaces", json={"name": name, "accept_terms": True})
    assert response.status_code == 201, response.text
    return response.json()


def as_(workspace):
    return {"X-Workspace-Token": workspace["token"]}


def send(client, slug, text, headers=None, name="a.txt"):
    return client.post(
        f"/api/collections/{slug}/documents", files={"file": (name, text.encode())}, headers=headers or {}
    )


def filled(client, name, secret):
    ws = space(client, name)
    assert send(client, ws["slug"], TEXT.format(secret), as_(ws)).status_code == 202
    ws["document"] = client.get(f"/api/collections/{ws['slug']}/documents", headers=as_(ws)).json()[0]
    assert ws["document"]["status"] == "ready", ws["document"]
    return ws


# ------------------------------------------------------------ jeton et isolation


def test_only_the_token_hash_is_stored(client):
    ws = space(client)
    assert len(ws["token"]) >= 43
    stored = sql("SELECT token_hash FROM collections WHERE slug = %s", (ws["slug"],))[0][0]
    assert stored == workspaces.token_hash(ws["token"]) != ws["token"]
    dump = str(sql("SELECT * FROM collections")) + str(sql("SELECT * FROM workspace_creations"))
    assert ws["token"] not in dump and "testclient" not in dump  # ni jeton ni adresse en clair


def test_listing_shows_demos_and_only_owned_spaces(client):
    a, b = space(client, "A"), space(client, "B")

    def slugs(headers):
        return {c["slug"] for c in client.get("/api/collections", headers=headers).json()}

    assert slugs({}) == {"demo"}
    assert slugs(as_(a)) == {"demo", a["slug"]}
    assert slugs({"X-Workspace-Token": f"{a['token']},{b['token']}"}) == {"demo", a["slug"], b["slug"]}
    assert slugs({"X-Workspace-Token": "faux"}) == {"demo"}
    assert "token_hash" not in client.get("/api/collections", headers=as_(a)).text


@pytest.mark.parametrize("headers", ["none", "wrong", "other"])
def test_no_access_to_another_space_always_404(client, headers):
    a, b = filled(client, "A", "AAA"), filled(client, "B", "BBB")
    credentials = {"none": {}, "wrong": {"X-Workspace-Token": "faux"}, "other": as_(a)}[headers]
    url = f"/api/collections/{b['slug']}"
    attempts = [
        client.get(f"{url}/documents", headers=credentials),
        send(client, b["slug"], "intrus", credentials, "intrus.txt"),
        client.post(f"{url}/chat", json={"question": "code secret ?"}, headers=credentials),
        client.delete(f"/api/documents/{b['document']['id']}", headers=credentials),
        client.delete(f"/api/workspaces/{b['slug']}", headers=credentials),
    ]
    assert [r.status_code for r in attempts] == [404] * 5
    # Indiscernable d'un espace qui n'existe pas.
    ghost = client.get("/api/collections/esp-inexistant/documents", headers=credentials)
    assert attempts[0].json() == ghost.json()
    assert sql("SELECT count(*) FROM documents")[0][0] == 2


def test_search_never_returns_chunks_from_another_space(client):
    a, b = filled(client, "A", "AAA"), filled(client, "B", "BBB")
    for mine, theirs in ((a, "BBB"), (b, "AAA")):
        result = retrieval.search(mine["slug"], "code secret de cet espace AAA BBB")
        assert result.ranked and all(theirs not in hit.content for hit in result.ranked)
        assert any(hit.text_rank for hit in result.ranked)  # le plein texte a bien participé
        assert any(hit.vector_rank for hit in result.ranked)
    assert retrieval.search("demo", "code secret AAA").ranked == []
    events = client.post(
        f"/api/collections/{a['slug']}/chat", json={"question": "code secret ?"}, headers=as_(a)
    ).text
    assert "AAA" in events and "BBB" not in events


def test_demos_are_read_only(client):
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO documents (collection_id, filename, sha256, status)"
            " SELECT id, 'd.txt', 'x', 'ready' FROM collections WHERE slug = 'demo'"
        )
    document = client.get("/api/collections/demo/documents").json()[0]
    mine = space(client)
    for headers in ({}, as_(mine)):
        assert send(client, "demo", "ajout", headers).status_code == 403
        assert client.delete(f"/api/documents/{document['id']}", headers=headers).status_code == 403
        assert client.delete("/api/workspaces/demo", headers=headers).status_code == 403
    assert sql("SELECT count(*) FROM documents")[0][0] == 1
    assert client.post("/api/collections/demo/chat", json={"question": "q"}).status_code == 200


def test_the_warning_must_be_accepted_and_the_name_given(client):
    for body in ({"name": "A"}, {"name": "A", "accept_terms": False}, {"name": "  ", "accept_terms": True}):
        assert client.post("/api/workspaces", json=body).status_code == 422
    assert sql("SELECT count(*) FROM collections")[0][0] == 1


def test_deleting_a_space_removes_everything(client):
    a, b = filled(client, "A", "AAA"), filled(client, "B", "BBB")
    assert client.delete(f"/api/workspaces/{a['slug']}", headers=as_(a)).status_code == 204
    assert client.get(f"/api/collections/{a['slug']}/documents", headers=as_(a)).status_code == 404
    assert sql("SELECT count(*) FROM documents")[0][0] == 1
    assert sql("SELECT count(*) FROM chunks WHERE content LIKE '%%AAA%%'")[0][0] == 0
    assert client.get(f"/api/collections/{b['slug']}/documents", headers=as_(b)).status_code == 200


# ------------------------------------------------------------ limites


def test_creations_per_ip(client):
    for i in range(config.WORKSPACE_CREATIONS_PER_IP):
        ws = space(client, f"n{i}")
    client.delete(f"/api/workspaces/{ws['slug']}", headers=as_(ws))  # supprimer ne rend pas de droit
    refused = client.post("/api/workspaces", json={"name": "x", "accept_terms": True})
    assert refused.status_code == 429 and "3 espaces" in refused.json()["detail"]
    sql("UPDATE workspace_creations SET created_at = now() - interval '25 hours'")
    space(client, "le lendemain")


def test_global_cap_on_active_spaces(client, monkeypatch):
    monkeypatch.setattr(config, "MAX_ACTIVE_WORKSPACES", 1)
    space(client)
    refused = client.post("/api/workspaces", json={"name": "x", "accept_terms": True})
    assert refused.status_code == 429 and refused.json()["detail"] == workspaces.DAILY_LIMIT
    sql("UPDATE collections SET expires_at = now() WHERE NOT is_demo")  # un expiré ne compte plus
    space(client)


def test_documents_per_space(client, monkeypatch):
    monkeypatch.setattr(config, "WORKSPACE_MAX_DOCUMENTS", 2)
    ws = space(client)
    codes = [send(client, ws["slug"], f"texte {i}", as_(ws), f"{i}.txt").status_code for i in range(3)]
    assert codes == [202, 202, 409]
    assert sql("SELECT count(*) FROM documents")[0][0] == 2


def last_document(client, ws):
    return client.get(f"/api/collections/{ws['slug']}/documents", headers=as_(ws)).json()[-1]


def long_text(chunks, tag):
    return "\n\n".join(f"{tag}-{i} " + "mot " * 220 for i in range(chunks))


def test_chunks_per_space(client, monkeypatch):
    monkeypatch.setattr(config, "WORKSPACE_MAX_CHUNKS", 5)
    embedded = []
    monkeypatch.setattr(llm, "embed_docs", lambda t: embedded.append(len(t)) or [VECTOR] * len(t))
    ws = space(client)
    send(client, ws["slug"], long_text(3, "a"), as_(ws), "a.txt")
    assert last_document(client, ws)["status"] == "ready"
    send(client, ws["slug"], long_text(3, "b"), as_(ws), "b.txt")
    refused = last_document(client, ws)
    assert refused["status"] == "error" and "dépasse la place" in refused["error"]
    assert embedded == [3]  # le document refusé n'a rien coûté
    assert sql("SELECT chunks FROM daily_usage")[0][0] == 3


def test_daily_global_budget(client, monkeypatch):
    monkeypatch.setattr(config, "DAILY_CHUNK_BUDGET", 4)
    a, b = space(client, "A"), space(client, "B")
    send(client, a["slug"], long_text(3, "a"), as_(a))
    send(client, b["slug"], long_text(3, "b"), as_(b))
    assert last_document(client, b)["error"] == workspaces.DAILY_LIMIT
    client.delete(f"/api/workspaces/{a['slug']}", headers=as_(a))  # supprimer ne rend pas de quota
    send(client, b["slug"], long_text(1, "c"), as_(b), "c.txt")
    assert last_document(client, b)["status"] == "ready"
    refused = send(client, b["slug"], "encore", as_(b), "d.txt")  # budget épuisé : refus immédiat
    assert refused.status_code == 429 and refused.json()["detail"] == workspaces.DAILY_LIMIT


def test_demo_ingestion_is_not_counted(client, monkeypatch):
    monkeypatch.setattr(config, "DAILY_CHUNK_BUDGET", 0)
    cid = sql("SELECT id FROM collections WHERE slug = 'demo'")[0][0]
    assert ingest.process(ingest.register(cid, "s.txt", b"seed"), "s.txt", b"seed") == "ready"
    assert sql("SELECT count(*) FROM daily_usage")[0][0] == 0


# ------------------------------------------------------------ expiration


def test_expired_space_is_hidden_then_removed_with_its_content(client):
    old, new = filled(client, "vieux", "AAA"), filled(client, "récent", "BBB")
    assert sql(
        "SELECT round(extract(epoch FROM expires_at - created_at) / 86400) FROM collections WHERE slug = %s",
        (old["slug"],),
    )[0][0] == config.WORKSPACE_TTL_DAYS
    sql("UPDATE collections SET expires_at = now() - interval '1 second' WHERE slug = %s", (old["slug"],))
    # Inaccessible dès l'expiration, avant même le nettoyage.
    assert client.get(f"/api/collections/{old['slug']}/documents", headers=as_(old)).status_code == 404
    assert workspaces.cleanup() == 1
    assert [r[0] for r in sql("SELECT slug FROM collections ORDER BY is_demo, slug")] == [new["slug"], "demo"]
    assert sql("SELECT count(*) FROM documents")[0][0] == 1
    assert sql("SELECT count(*) FROM chunks WHERE content LIKE '%%AAA%%'")[0][0] == 0


def test_cleanup_runs_when_the_server_starts(client):
    ws = space(client)
    sql("UPDATE collections SET expires_at = now() - interval '1 day' WHERE slug = %s", (ws["slug"],))
    with TestClient(main.app):  # `with` déclenche le démarrage de l'application
        for _ in range(100):
            if sql("SELECT count(*) FROM collections")[0][0] == 1:
                break
            import time

            time.sleep(0.05)
    assert sql("SELECT count(*) FROM collections")[0][0] == 1


def test_migration_keeps_existing_data(database, monkeypatch):
    """Rejoue les migrations sur une base remplie à l'ancien format."""
    monkeypatch.setattr(db, "DATABASE_URL", database)
    with db.connect() as conn:
        conn.execute("DROP SCHEMA public CASCADE")
        conn.execute("CREATE SCHEMA public")
        conn.execute("CREATE TABLE schema_migrations (filename TEXT PRIMARY KEY)")
        for name in ("001_init.sql", "002_unaccent.sql"):
            conn.execute((db.SQL_DIR / name).read_text(encoding="utf-8"))
            conn.execute("INSERT INTO schema_migrations VALUES (%s)", (name,))
        cid = conn.execute("INSERT INTO collections (slug, name) VALUES ('ancienne', 'A') RETURNING id").fetchone()[0]
        did = conn.execute(
            "INSERT INTO documents (collection_id, filename, sha256, status) VALUES (%s, 'f', 'h', 'ready') RETURNING id",
            (cid,),
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO chunks (document_id, position, content, embedding) VALUES (%s, 0, 'texte', %s::vector)",
            (did, str(VECTOR)),
        )
    db.migrate()
    assert sql("SELECT slug, is_demo FROM collections") == [("ancienne", True)]
    assert sql("SELECT count(*) FROM chunks")[0][0] == 1
