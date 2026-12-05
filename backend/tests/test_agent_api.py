"""Phase 4 : routes publiques du prospect, back-office, plafonds et relance des tours en erreur."""

import pytest
from fastapi.testclient import TestClient

from app import access, config, db, llm, main, workspaces
from app.agent import graph, journal, profiles
from test_agent_graph import Model, agent, ai, call, propose, search  # noqa: F401 (fixtures)
from test_workspaces import as_, client, database, space, sql  # noqa: F401 (fixtures)

AUTO = profiles.default("Démo").model_copy(update={"mode_envoi": "auto_si_sur"})
QUESTION = "Bonjour, vous livrez à Angers ?"
PRICE = "Vous faites un prix pour 200 pièces ?"


@pytest.fixture
def api(agent, monkeypatch):
    """(prospect sans code d'accès, gérant avec code, scénario du modèle)."""
    sql("TRUNCATE agent_daily_usage")
    monkeypatch.setattr(config, "CONTACT_RATE_LIMIT", "1000/minute")
    monkeypatch.setattr(config, "CONTACT_READ_LIMIT", "1000/minute")

    def scenario(*replies):
        model = Model(*(replies or (ai(search()), ai(propose()))))
        monkeypatch.setattr(llm, "chat_with_tools", model)
        return model

    scenario()
    api.visitor = TestClient(main.app)
    api.owner = TestClient(main.app, headers={"X-Access-Code": "code-de-test"})
    api.scenario, api.collection = scenario, agent.collection
    return api


def write(api, message=QUESTION, slug="demo", talk=None, **body):
    headers = {}
    if talk:
        headers, body["conversation_id"] = {"X-Conversation-Token": talk["token"]}, talk["conversation_id"]
    return api.visitor.post(f"/api/contact/{slug}", json={"message": message, **body}, headers=headers)


def started(api, message=QUESTION, **kwargs):
    response = write(api, message, **kwargs)
    assert response.status_code == 202, response.text
    return response.json()


def read(api, talk, token=None):
    return api.visitor.get(
        f"/api/contact/conversations/{talk['conversation_id']}",
        headers={"X-Conversation-Token": talk["token"] if token is None else token},
    )


def pending(api, headers=None):
    return api.owner.get("/api/approvals?statut=en_attente", headers=headers or {}).json()


def count(table):
    return sql(f"SELECT count(*) FROM {table}")[0][0]


# ------------------------------------------------------------ page contact (publique)


def test_a_prospect_writes_without_access_code_and_reads_the_sourced_reply(api):
    profiles.save(api.collection, AUTO)
    talk = started(api)
    assert len(talk["token"]) >= 43 and talk["statut"] == "en_cours" and talk["message_attente"] is None
    stored = sql("SELECT token_hash FROM conversations WHERE id = %s", (talk["conversation_id"],))[0][0]
    assert stored == workspaces.token_hash(talk["token"])
    seen = read(api, talk).json()
    assert seen["statut"] == "repondu"
    assert [m["auteur"] for m in seen["messages"]] == ["prospect", "entreprise"]
    assert seen["messages"][1]["citations"][0] == {
        "n": 1, "document": "CGV.pdf", "page": 2, "content": "Livraison dans un rayon de 8 km."
    }
    assert set(seen) == {"statut", "messages", "coulisses"}  # ni score, ni raisons, ni trace ici


def test_a_held_reply_stays_invisible(api):
    talk = started(api, PRICE)
    seen = read(api, talk).json()
    assert seen["statut"] == "en_attente" and [m["auteur"] for m in seen["messages"]] == ["prospect"]


def test_the_conversation_continues_with_its_token(api):
    profiles.save(api.collection, AUTO)
    talk = started(api)
    api.scenario(ai(propose("Merci.", ())))
    again = started(api, "Merci beaucoup", talk=talk)
    assert again["conversation_id"] == talk["conversation_id"] and again["token"] is None
    assert count("conversations") == 2  # celle de la fixture et celle-ci


def test_without_the_right_token_a_conversation_does_not_exist(api):
    mine, other = started(api), started(api)
    unknown = {"conversation_id": 999_999, "token": mine["token"]}
    answers = [read(api, mine, ""), read(api, mine, "faux"), read(api, mine, other["token"]), read(api, unknown)]
    answers.append(write(api, talk={**mine, "token": other["token"]}))
    ws = space(api.owner)
    answers.append(write(api, slug=ws["slug"], talk=mine))  # conversation d'une autre entreprise
    assert {(r.status_code, r.json()["detail"]) for r in answers} == {(404, "Conversation inconnue.")}


def test_the_contact_page_gets_only_the_company_name(api):
    assert api.visitor.get("/api/contact/demo").json() == {"slug": "demo", "nom": "Démo"}
    profiles.save(api.collection, AUTO.model_copy(update={"nom": "Chez Démo", "signature": "secrète"}))
    assert api.visitor.get("/api/contact/demo").json() == {"slug": "demo", "nom": "Chez Démo"}
    ws = space(api.owner, "Privé")
    sql("UPDATE collections SET expires_at = now() - interval '1 minute' WHERE slug = %s", (ws["slug"],))
    for slug in (ws["slug"], "inconnue"):
        assert api.visitor.get(f"/api/contact/{slug}").status_code == 404


def test_unknown_or_expired_companies_do_not_exist(api):
    ws = space(api.owner)
    assert write(api, slug=ws["slug"]).status_code == 202  # un espace privé a sa page contact
    sql("UPDATE collections SET expires_at = now() - interval '1 minute' WHERE slug = %s", (ws["slug"],))
    for slug in (ws["slug"], "inconnue"):
        assert write(api, slug=slug).status_code == 404


def test_the_honeypot_pretends_to_accept_and_keeps_nothing(api):
    before = count("conversations"), count("messages"), count("agent_runs")
    talk = write(api, site_web="http://spam.example").json()
    assert set(talk) == {"conversation_id", "token", "statut", "message_attente"}
    assert (count("conversations"), count("messages"), count("agent_runs")) == before
    assert read(api, talk).status_code == 404


@pytest.mark.parametrize("message, code", [("   ", 422), ("x" * 2001, 422), ("x" * 40_000, 413)])
def test_message_size_is_bounded(api, message, code):
    assert write(api, message).status_code == code and count("agent_runs") == 0


def test_messages_are_limited_per_address(api, monkeypatch):
    monkeypatch.setattr(config, "CONTACT_RATE_LIMIT", "2/minute")
    access.limiter.reset()
    assert [write(api).status_code for _ in range(3)] == [202, 202, 429]


def test_messages_are_limited_per_conversation(api, monkeypatch):
    monkeypatch.setattr(config, "CONTACT_MESSAGES_PER_CONVERSATION", 2)
    talk = started(api)
    assert write(api, talk=talk).status_code == 202
    assert write(api, talk=talk).status_code == 429
    assert sql("SELECT count(*) FROM messages WHERE conversation_id = %s AND auteur = 'prospect'",
               (talk["conversation_id"],)) == [(2,)]


def test_one_turn_at_a_time_per_conversation(api):
    talk = started(api)
    journal.start_run(talk["conversation_id"], "message")  # un tour encore en cours
    response = write(api, talk=talk)
    assert response.status_code == 409 and "en cours" in response.json()["detail"]
    assert read(api, talk).json()["statut"] == "en_cours"


def test_over_the_daily_cap_the_manager_takes_over(api, monkeypatch):
    monkeypatch.setattr(config, "AGENT_DAILY_RUNS", 1)
    started(api)
    model = api.scenario()
    talk = started(api, "Une autre question")
    assert talk["statut"] == "en_attente" and "gérant" in talk["message_attente"]
    assert model.seen == []  # aucun appel au modèle
    held = pending(api)[-1]  # la file commence par la plus ancienne
    assert "plafond quotidien" in held["raison"] and held["reponse_proposee"] == ""
    done = api.owner.post(f"/api/approvals/{held['id']}", json={"decision": "modifie", "texte": "Nous revenons vers vous."})
    assert done.status_code == 202
    assert read(api, talk).json()["messages"][-1]["texte"] == "Nous revenons vers vous."


def test_deleting_a_space_does_not_give_the_daily_cap_back(api, monkeypatch):
    monkeypatch.setattr(config, "AGENT_DAILY_RUNS", 1)
    ws = space(api.owner)
    started(api, slug=ws["slug"])
    api.owner.delete(f"/api/workspaces/{ws['slug']}", headers=as_(ws))
    assert started(api)["statut"] == "en_attente"


# ------------------------------------------------------------ back-office


@pytest.mark.parametrize(
    "method, path",
    [("get", "/api/prospects"), ("get", "/api/prospects/1"), ("get", "/api/approvals"),
     ("post", "/api/approvals/1"), ("get", "/api/runs"), ("get", "/api/runs/1"), ("post", "/api/runs/1/relancer")],
)
def test_the_back_office_needs_the_access_code(api, method, path):
    assert getattr(api.visitor, method)(path).status_code == 401


def test_prospects_are_listed_filtered_and_detailed(api):
    api.scenario(ai(call("enregistrer_infos_prospect", quantite=200, besoin="pièces")), ai(propose("Ok", ())))
    started(api, PRICE)
    rows = api.owner.get("/api/prospects?collection=demo&score=chaud").json()
    assert [(r["score"], r["statut"], r["validations_en_attente"]) for r in rows] == [("chaud", "a_valider", 1)]
    assert api.owner.get("/api/prospects?score=froid").json() == []
    assert api.owner.get("/api/prospects?statut=repondue").json() == []
    detail = api.owner.get(f"/api/prospects/{rows[0]['id']}").json()
    assert detail["fiche"]["quantite"] == 200 and detail["informations_manquantes"][0] == "nom"
    assert [m["auteur"] for m in detail["messages"]] == ["prospect"]
    assert detail["validations"][0]["decision"] is None
    assert detail["tours"][0]["statut"] == "a_valider" and detail["tours"][0]["relancable"] is False


def test_a_private_back_office_needs_the_workspace_token(api):
    ws = space(api.owner)
    started(api, PRICE, slug=ws["slug"])
    held = pending(api, as_(ws))[0]
    prospect = api.owner.get(f"/api/prospects?collection={ws['slug']}", headers=as_(ws)).json()[0]
    run = api.owner.get(f"/api/prospects/{prospect['id']}", headers=as_(ws)).json()["tours"][0]["id"]
    # Sans le jeton, seules les démos apparaissent.
    assert pending(api) == [] and {r["collection"] for r in api.owner.get("/api/prospects").json()} == {"demo"}
    assert ws["slug"] not in str(api.owner.get("/api/runs").json())
    other = as_(space(api.owner, "autre"))
    for method, path, body in [
        ("get", f"/api/prospects?collection={ws['slug']}", None),
        ("get", f"/api/approvals?collection={ws['slug']}", None),
        ("get", f"/api/prospects/{prospect['id']}", None),
        ("post", f"/api/approvals/{held['id']}", {"decision": "approuve"}),
        ("get", f"/api/runs/{run}", None),
        ("post", f"/api/runs/{run}/relancer", None),
    ]:
        kwargs = {"json": body} if body else {}
        assert getattr(api.owner, method)(path, headers=other, **kwargs).status_code == 404, path
    assert sql("SELECT decision FROM approvals WHERE id = %s", (held["id"],)) == [(None,)]


def test_the_manager_approves_on_a_demo(api):
    talk = started(api, PRICE)
    held = pending(api)[0]
    assert held["collection"] == "demo" and held["citations"][0]["document"] == "CGV.pdf"
    assert held["dernier_message"] == PRICE
    done = api.owner.post(f"/api/approvals/{held['id']}", json={"decision": "approuve"})
    assert done.status_code == 202 and done.json()["run_id"]
    assert read(api, talk).json()["statut"] == "repondu" and pending(api) == []
    assert api.owner.get("/api/approvals?statut=traitees").json()[0]["decision"] == "approuve"
    again = api.owner.post(f"/api/approvals/{held['id']}", json={"decision": "approuve"})
    assert again.status_code == 409


@pytest.mark.parametrize(
    "body, code",
    [({"decision": "modifie"}, 422), ({"decision": "rejete"}, 422), ({"decision": "autre"}, 422),
     ({"decision": "modifie", "texte": "x" * 4001}, 422)],
)
def test_incomplete_decisions_are_refused(api, body, code):
    started(api, PRICE)
    held = pending(api)[0]
    assert api.owner.post(f"/api/approvals/{held['id']}", json=body).status_code == code
    assert pending(api)[0]["id"] == held["id"]


def test_rejecting_through_the_api_gives_a_new_proposal(api):
    started(api, PRICE)
    held = pending(api)[0]
    api.scenario(ai(propose("Plus court [1].")))
    api.scenario(ai(search()), ai(propose("Plus court [1].")))
    api.owner.post(f"/api/approvals/{held['id']}", json={"decision": "rejete", "consigne": "Plus court"})
    assert pending(api)[0]["reponse_proposee"] == "Plus court [1]."


def test_the_trace_shows_steps_tools_and_model_calls(api):
    started(api)
    run = sql("SELECT max(id) FROM agent_runs")[0][0]
    sql("INSERT INTO llm_calls (operation, provider, model, success, error, run_id)"
        " VALUES ('agent', 'gemini', 'm', false, 'RateLimitError: organisation org_secrete', %s)", (run,))
    trace = api.owner.get(f"/api/runs/{run}").json()
    assert [t["outil"] for t in trace["outils"]] == ["chercher_dans_documents", "proposer_reponse", "politique"]
    assert trace["appels"][-1]["erreur"] == "RateLimitError" and "org_secrete" not in str(trace)
    assert api.owner.get("/api/runs/999999").status_code == 404


# ------------------------------------------------------------ tours coupés ou en échec


def cut(api):
    """Un message reçu dont le tour est interrompu par un redémarrage avant d'avoir tourné."""
    conversation = graph.new_conversation(api.collection)
    job = graph.receive(conversation, QUESTION)
    with db.connect() as conn:
        assert db.fail_interrupted_runs(conn) == 1
    return conversation, job.run_id


def errors(api):
    return api.owner.get("/api/runs?statut=erreur").json()


def test_a_cut_turn_is_visible_and_can_be_run_again(api):
    profiles.save(api.collection, AUTO)
    conversation, run = cut(api)
    (shown,) = errors(api)
    assert (shown["id"], shown["relancable"], shown["raison_arret"]) == (run, True, "interrompu par un redémarrage")
    assert api.owner.get("/api/prospects?statut=erreur").json()[0]["conversation_id"] == conversation
    assert api.owner.post(f"/api/runs/{run}/relancer").status_code == 202
    assert sql("SELECT auteur FROM messages WHERE conversation_id = %s ORDER BY id", (conversation,)) == [
        ("prospect",), ("agent",),
    ]
    assert errors(api)[0]["relancable"] is False  # l'historique reste visible
    assert api.owner.post(f"/api/runs/{run}/relancer").status_code == 409


def test_a_failing_turn_started_by_the_api_ends_visible(api):
    api.scenario(ValueError("modèle inconnu"))
    talk = started(api)
    assert errors(api)[0]["relancable"] is True
    assert read(api, talk).json()["statut"] == "en_attente"


def test_a_run_that_did_not_fail_cannot_be_run_again(api):
    started(api)
    run = sql("SELECT max(id) FROM agent_runs")[0][0]
    assert api.owner.post(f"/api/runs/{run}/relancer").status_code == 409


def test_an_approval_cut_before_sending_is_sent_as_approved(api, monkeypatch):
    talk = started(api, PRICE)
    held = pending(api)[0]

    def crash(*args, **kwargs):
        raise RuntimeError("coupure")

    with monkeypatch.context() as patched:
        patched.setattr(journal, "log_tool", crash)
        api.owner.post(f"/api/approvals/{held['id']}", json={"decision": "modifie", "texte": "Texte validé."})
    assert read(api, talk).json()["statut"] == "en_attente"
    model = api.scenario()
    assert api.owner.post(f"/api/runs/{errors(api)[0]['id']}/relancer").status_code == 202
    assert read(api, talk).json()["messages"][-1]["texte"] == "Texte validé." and model.seen == []


def test_a_rejection_cut_before_the_new_proposal_keeps_the_instruction(api):
    started(api, PRICE)
    held = pending(api)[0]
    api.scenario(ValueError("coupure"))
    api.owner.post(f"/api/approvals/{held['id']}", json={"decision": "rejete", "consigne": "Soyez bref"})
    profiles.save(api.collection, AUTO)
    model = api.scenario()
    assert api.owner.post(f"/api/runs/{errors(api)[0]['id']}/relancer").status_code == 202
    assert any("Soyez bref" in str(m.content) for m in model.seen[0])
    assert "rejet" in pending(api)[0]["raison"]  # toujours validée, même en mode automatique


def test_cors_allows_the_conversation_header():
    from fastapi import FastAPI

    app = FastAPI()
    main.enable_cors(app, "https://exemple.test")
    response = TestClient(app).options(
        "/x",
        headers={"Origin": "https://exemple.test", "Access-Control-Request-Method": "GET",
                 "Access-Control-Request-Headers": "x-conversation-token"},
    )
    assert response.status_code == 200
