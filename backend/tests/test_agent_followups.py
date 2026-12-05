"""Phase 6 : relances. Horloge simulée : « maintenant » est passé en paramètre, on n'attend pas 3 jours."""

import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from app import config, llm, main
from app.agent import followups, graph, journal, profiles
from test_agent_api import api, pending, read, started  # noqa: F401 (fixtures)
from test_agent_graph import Model, agent, ai, propose, search  # noqa: F401 (fixtures)
from test_workspaces import as_, client, database, space, sql  # noqa: F401 (fixtures)

AUTO = profiles.default("Démo").model_copy(update={"mode_envoi": "auto_si_sur"})
FOLLOWUP = "Avez-vous encore une question sur la livraison dans un rayon de 8 km [1] ?"


def later(days):
    return datetime.now(timezone.utc) + timedelta(days=days)


@pytest.fixture
def talk(agent, monkeypatch):
    """Une conversation à laquelle l'entreprise a répondu ; le prospect ne dit plus rien."""
    sql("TRUNCATE agent_daily_usage")
    profiles.save(agent.collection, AUTO)
    assert agent(ai(search()), ai(propose()))[0]["envoye"]

    def scenario(*replies):
        model = Model(*(replies or (ai(search()), ai(propose(FOLLOWUP)))))
        monkeypatch.setattr(llm, "chat_with_tools", model)
        return model

    talk.id, talk.collection, talk.scenario, talk.agent = agent.conversation, agent.collection, scenario, agent
    talk.model = scenario()
    return talk


def held(conversation):
    return sql(
        "SELECT id, relance, reponse_proposee, raison FROM approvals"
        " WHERE conversation_id = %s AND decision IS NULL", (conversation,)
    )


def company_messages(conversation):
    return sql(
        "SELECT texte FROM messages WHERE conversation_id = %s AND auteur <> 'prospect' ORDER BY id",
        (conversation,),
    )


def state(conversation):
    return sql("SELECT statut, relances_envoyees FROM conversations WHERE id = %s", (conversation,))[0]


def followup_runs(conversation):
    return sql(
        "SELECT statut FROM agent_runs WHERE conversation_id = %s AND declencheur = 'relance' ORDER BY id",
        (conversation,),
    )


# ------------------------------------------------------------ déclenchement


def test_nothing_before_the_delay_then_a_followup_that_waits_for_the_manager(talk):
    assert followups.run_due(later(2)) == 0 and held(talk.id) == []
    assert followups.run_due(later(4)) == 1
    ((_, is_followup, text, reason),) = held(talk.id)
    assert is_followup and text.startswith("Avez-vous encore") and "Relance : validation obligatoire" in reason
    assert len(company_messages(talk.id)) == 1  # rien n'est parti, même en mode automatique
    assert state(talk.id) == ("a_valider", 0) and followup_runs(talk.id) == [("a_valider",)]
    instruction = talk.model.seen[0][-1].content
    assert "n'a pas répondu depuis 3 jours" in instruction and "relance" in instruction.lower()


def test_the_delay_comes_from_the_profile(talk):
    profiles.save(talk.collection, AUTO.model_copy(update={"delai_relance_jours": 10}))
    assert followups.run_due(later(9)) == 0
    assert followups.run_due(later(11)) == 1


def test_one_attempt_per_silence_even_if_the_scheduler_runs_again(talk):
    followups.run_due(later(4))
    assert [followups.run_due(later(d)) for d in (5, 30)] == [0, 0]
    assert len(held(talk.id)) == 1


@pytest.mark.parametrize("maximum", [0, 1, 2])
def test_the_number_of_followups_is_capped(talk, maximum):
    profiles.save(talk.collection, AUTO.model_copy(update={"max_relances": maximum}))
    for round_number in range(1, 5):
        talk.scenario()
        if followups.run_due(later(4 * round_number)):
            graph.decide(held(talk.id)[0][0], "approuve")
    assert state(talk.id)[1] == maximum and len(company_messages(talk.id)) == 1 + maximum


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE conversations SET statut = 'a_valider' WHERE id = %s",
        "UPDATE conversations SET statut = 'erreur' WHERE id = %s",
        "INSERT INTO messages (conversation_id, auteur, texte) VALUES (%s, 'prospect', 'Merci')",
        "INSERT INTO agent_runs (conversation_id, declencheur) VALUES (%s, 'message')",
        "INSERT INTO approvals (conversation_id, raison, reponse_proposee) VALUES (%s, 'r', 't')",
    ],
)
def test_a_conversation_that_is_not_waiting_for_the_prospect_is_left_alone(talk, change):
    sql(change, (talk.id,))
    assert followups.run_due(later(30)) == 0 and talk.model.seen == []


def test_an_expired_workspace_gets_no_followup(talk):
    sql("UPDATE collections SET is_demo = false, expires_at = now() - interval '1 minute' WHERE id = %s",
        (talk.collection,))
    assert followups.run_due(later(30)) == 0


# ------------------------------------------------------------ décisions


def test_approving_sends_and_counts_it(talk):
    followups.run_due(later(4))
    assert graph.decide(held(talk.id)[0][0], "approuve")["envoye"]
    assert company_messages(talk.id)[-1][0].startswith("Avez-vous encore")
    assert state(talk.id) == ("repondue", 1) and sql("SELECT count(*) FROM outbox") == [(2,)]


def test_the_manager_can_decide_not_to_follow_up(talk):
    followups.run_due(later(4))
    approval = held(talk.id)[0][0]
    graph.abandon(approval)
    assert sql("SELECT decision, decided_at IS NOT NULL FROM approvals WHERE id = %s", (approval,)) == [
        ("abandonne", True)
    ]
    assert len(company_messages(talk.id)) == 1 and state(talk.id) == ("repondue", 0)
    assert followups.run_due(later(30)) == 0  # pas reproposée pour le même silence
    with pytest.raises(graph.DecisionRefused):
        graph.abandon(approval)


def test_only_a_followup_can_be_abandoned(talk):
    talk.scenario(ai(propose("Ok", ())))
    talk.agent(ai(propose("Ok", ())), message="Un devis ?")
    with pytest.raises(graph.DecisionRefused) as caught:
        graph.abandon(held(talk.id)[0][0])
    assert caught.value.status == 422


def test_a_rejected_followup_is_rewritten_and_still_counts_as_one(talk):
    followups.run_due(later(4))
    talk.scenario(ai(propose("Toujours là si besoin [1].")))
    again = graph.decide(held(talk.id)[0][0], "rejete", consigne="Plus court")
    ((approval, is_followup, text, _),) = held(talk.id)
    assert (approval, is_followup, text) == (again["approbation"]["id"], True, "Toujours là si besoin [1].")
    graph.decide(approval, "approuve")
    assert state(talk.id) == ("repondue", 1)


def test_a_prospect_who_writes_replaces_the_pending_followup(talk):
    followups.run_due(later(4))
    approval = held(talk.id)[0][0]
    talk.agent(ai(search()), ai(propose()), message="Finalement, une question ?")
    assert sql("SELECT decision FROM approvals WHERE id = %s", (approval,)) == [("perime",)]
    assert state(talk.id) == ("repondue", 0)
    talk.scenario()
    assert followups.run_due(later(4)) == 1  # nouveau silence, nouvelle relance possible


def test_a_followup_must_be_sourced(talk):
    model = talk.scenario(ai(propose("Toujours intéressé ?", ())), ai(search()), ai(propose(FOLLOWUP)))
    followups.run_due(later(4))
    assert "au moins un extrait" in model.seen[1][-1].content
    assert held(talk.id)[0][2] == FOLLOWUP


# ------------------------------------------------------------ quotas et pannes


def test_followups_respect_the_daily_cap_and_try_again_later(talk, monkeypatch):
    with monkeypatch.context() as patched:
        patched.setattr(config, "AGENT_DAILY_RUNS", 0)
        assert followups.run_due(later(4)) == 0
    assert followup_runs(talk.id) == [] and talk.model.seen == []
    assert followups.run_due(later(4)) == 1


def test_only_a_few_followups_per_pass(talk, monkeypatch):
    other = graph.new_conversation(talk.collection)
    talk.agent(ai(search()), ai(propose()), conversation=other)
    talk.scenario()
    monkeypatch.setattr(config, "FOLLOWUP_BATCH", 1)
    assert followups.run_due(later(4)) == 1
    talk.scenario()
    assert followups.run_due(later(4)) == 1
    assert len(held(talk.id)) == len(held(other)) == 1


def test_a_failed_followup_is_visible_not_retried_alone_and_can_be_run_again(talk):
    talk.scenario(ValueError("panne"))
    followups.run_due(later(4))  # l'échec n'arrête pas la tâche
    assert followup_runs(talk.id) == [("erreur",)] and state(talk.id)[0] == "erreur"
    assert followups.run_due(later(30)) == 0
    run = sql("SELECT max(id) FROM agent_runs")[0][0]
    talk.scenario()
    graph.execute(graph.prepare_relaunch(run))
    assert held(talk.id)[0][1] is True and len(company_messages(talk.id)) == 1


# ------------------------------------------------------------ API et tâche périodique


def test_the_prospect_sees_nothing_of_a_followup_before_approval(api, monkeypatch):
    profiles.save(api.collection, AUTO)
    talk = started(api)
    api.scenario(ai(search()), ai(propose(FOLLOWUP)))
    assert followups.run_due(later(4)) == 1
    seen = read(api, talk).json()
    assert seen["statut"] == "repondu" and len(seen["messages"]) == 2
    waiting = pending(api)[-1]
    assert waiting["relance"] is True
    assert api.owner.post(f"/api/approvals/{waiting['id']}", json={"decision": "abandonne"}).status_code == 202
    assert read(api, talk).json() == seen


def test_a_running_followup_is_invisible_to_the_prospect(api):
    profiles.save(api.collection, AUTO)
    talk = started(api)
    journal.start_run(talk["conversation_id"], "relance")
    assert read(api, talk).json()["statut"] == "repondu"


def test_the_scheduler_runs_with_the_server_and_survives_a_failure(monkeypatch):
    calls = []

    def failing():
        calls.append(True)
        if len(calls) == 1:
            raise RuntimeError("base indisponible")
        raise asyncio.CancelledError

    monkeypatch.setattr(followups, "run_due", failing)
    monkeypatch.setattr(config, "FOLLOWUP_INTERVAL_MINUTES", 0.0001)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(main.followups_forever())
    assert len(calls) == 2
