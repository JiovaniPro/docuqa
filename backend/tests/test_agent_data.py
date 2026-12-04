"""Agent, phase 1 : tables, profils par collection et seed, sur la base Postgres temporaire."""

import psycopg
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import main
from scripts import seed
from test_workspaces import as_, client, database, space, sql  # noqa: F401 (fixtures)

PROFILE = {
    "nom": "Chez Exemple",
    "signature": "L'équipe",
    "ton": "vous",
    "grille": "séminaire = événement",
    "seuil_quantite_chaud": 30,
    "sujets_sensibles": ["allergies"],
    "delai_relance_jours": 5,
    "max_relances": 2,
    "mode_envoi": "auto_si_sur",
}
AGENT_TABLES = (
    "agent_profiles", "prospects", "conversations", "messages",
    "agent_runs", "tool_calls", "approvals", "outbox",
)


def cid(slug):
    return sql("SELECT id FROM collections WHERE slug = %s", (slug,))[0][0]


def prospect(collection_id):
    return sql("INSERT INTO prospects (collection_id) VALUES (%s) RETURNING id", (collection_id,))[0][0]


def conversation(collection_id, prospect_id, thread="t1"):
    return sql(
        "INSERT INTO conversations (prospect_id, collection_id, thread_id, token_hash)"
        " VALUES (%s, %s, %s, 'h') RETURNING id",
        (prospect_id, collection_id, thread),
    )[0][0]


def url(slug):
    return f"/api/agent-profiles/{slug}"


# ------------------------------------------------------------ tables


def test_deleting_a_workspace_erases_all_agent_data(client):
    ws = space(client)
    collection = cid(ws["slug"])
    assert client.put(url(ws["slug"]), json=PROFILE, headers=as_(ws)).status_code == 200
    talk = conversation(collection, prospect(collection))
    sql("INSERT INTO messages (conversation_id, auteur, texte) VALUES (%s, 'prospect', 'Bonjour')", (talk,))
    run = sql(
        "INSERT INTO agent_runs (conversation_id, declencheur) VALUES (%s, 'message') RETURNING id", (talk,)
    )[0][0]
    sql("INSERT INTO tool_calls (run_id, ordre, outil) VALUES (%s, 1, 'x')", (run,))
    sql(
        "INSERT INTO approvals (conversation_id, run_id, raison, reponse_proposee) VALUES (%s, %s, 'r', 't')",
        (talk, run),
    )
    sql("INSERT INTO outbox (conversation_id, destinataire, sujet, corps) VALUES (%s, 'd', 's', 'c')", (talk,))
    call = sql(
        "INSERT INTO llm_calls (operation, provider, model, success, run_id)"
        " VALUES ('agent', 'gemini', 'm', true, %s) RETURNING id",
        (run,),
    )[0][0]

    assert client.delete(f"/api/workspaces/{ws['slug']}", headers=as_(ws)).status_code == 204

    assert {t: sql(f"SELECT count(*) FROM {t}")[0][0] for t in AGENT_TABLES} == dict.fromkeys(AGENT_TABLES, 0)
    # Le journal des appels reste (quotas, supervision), détaché du tour effacé.
    assert sql("SELECT run_id FROM llm_calls WHERE id = %s", (call,)) == [(None,)]


def test_a_conversation_cannot_cross_collections(client):
    mine, other = cid(space(client, "A")["slug"]), cid(space(client, "B")["slug"])
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        conversation(other, prospect(mine))


@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO prospects (collection_id, score) VALUES (%s, 'brûlant')",
        "INSERT INTO agent_profiles (collection_id, nom, mode_envoi) VALUES (%s, 'n', 'toujours_auto')",
    ],
)
def test_database_rejects_unknown_values(client, statement):
    with pytest.raises(psycopg.errors.CheckViolation):
        sql(statement, (cid("demo"),))


# ------------------------------------------------------------ API des profils


def test_a_collection_without_profile_gets_safe_defaults(client):
    ws = space(client, "Atelier test")
    assert client.get(url(ws["slug"]), headers=as_(ws)).json() == {
        "nom": "Atelier test",
        "signature": "",
        "ton": "vous",
        "grille": "",
        "seuil_quantite_chaud": 50,
        "sujets_sensibles": [],
        "delai_relance_jours": 3,
        "max_relances": 1,
        "mode_envoi": "validation_toujours",
    }
    assert sql("SELECT count(*) FROM agent_profiles") == [(0,)]  # lire n'écrit rien


def test_a_profile_is_saved_then_replaced(client):
    ws = space(client)
    assert client.put(url(ws["slug"]), json=PROFILE, headers=as_(ws)).json() == PROFILE
    changed = {**PROFILE, "sujets_sensibles": [], "mode_envoi": "validation_toujours"}
    assert client.put(url(ws["slug"]), json=changed, headers=as_(ws)).status_code == 200
    assert client.get(url(ws["slug"]), headers=as_(ws)).json() == changed


def test_demo_profiles_are_readable_but_read_only(client):
    assert client.get(url("demo")).status_code == 200
    assert client.put(url("demo"), json=PROFILE).status_code == 403


@pytest.mark.parametrize("method", ["get", "put"])
def test_a_private_profile_needs_its_own_token(client, method):
    ws, other = space(client, "A"), space(client, "B")
    body = {"json": PROFILE} if method == "put" else {}
    for slug, headers in [(ws["slug"], {}), (ws["slug"], as_(other)), ("inconnue", as_(ws))]:
        response = getattr(client, method)(url(slug), headers=headers, **body)
        assert (response.status_code, response.json()) == (404, {"detail": "Collection inconnue."})
    assert sql("SELECT count(*) FROM agent_profiles") == [(0,)]


def test_profiles_need_the_access_code(client):
    assert TestClient(main.app).get(url("demo")).status_code == 401


@pytest.mark.parametrize(
    "change",
    [
        {"mode_envoi": "toujours_auto"},
        {"ton": "familier"},
        {"nom": "   "},
        {"delai_relance_jours": 0},
        {"max_relances": 6},
        {"seuil_quantite_chaud": 0},
        {"grille": "x" * 2001},
        {"sujets_sensibles": [" "]},
        {"sujets_sensibles": ["a"] * 21},
        {"mode_envoie": "auto_si_sur"},  # faute de frappe : refusée, pas ignorée
        {"mode_envoi": None},
    ],
)
def test_invalid_profiles_are_refused(client, change):
    ws = space(client)
    assert client.put(url(ws["slug"]), json={**PROFILE, **change}, headers=as_(ws)).status_code == 422


def test_a_partial_profile_is_refused(client):
    ws = space(client)
    partial = {k: v for k, v in PROFILE.items() if k != "mode_envoi"}
    assert client.put(url(ws["slug"]), json=partial, headers=as_(ws)).status_code == 422


def test_cors_allows_updating_a_profile():
    app = FastAPI()
    main.enable_cors(app, "https://exemple.test")
    response = TestClient(app).options(
        "/x", headers={"Origin": "https://exemple.test", "Access-Control-Request-Method": "PUT"}
    )
    assert response.status_code == 200


# ------------------------------------------------------------ seed


def test_seed_creates_the_two_demo_profiles_and_can_be_rerun(client):
    for slug, name in seed.COLLECTIONS.items():
        seed.collection_id(slug, name)
    seed.seed_profiles()
    seed.seed_profiles()
    assert sql("SELECT count(*) FROM agent_profiles") == [(2,)]
    for slug in seed.COLLECTIONS:
        profile = client.get(url(slug)).json()
        assert profile["grille"] and profile["signature"] and profile["ton"] == "vous"
        assert profile["mode_envoi"] == "auto_si_sur"
