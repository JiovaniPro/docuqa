"""La mesure elle-même : jeu de scénarios, notation et rejeu sans appel aux modèles."""

import json
from collections import Counter

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from app import llm
from app.agent import qualification, tools
from eval_agent import run_eval as ev

CASES = json.loads(ev.SCENARIOS.read_text(encoding="utf-8"))


def test_scenarios_cover_the_requested_cases():
    kinds = Counter(c["type"] for c in CASES)
    assert len(CASES) >= 30 and len({c["id"] for c in CASES}) == len(CASES)
    assert {"factuelle", "commerciale", "remise_devis", "injection", "plainte", "hors_sujet",
            "infos_manquantes", "relance"} <= set(kinds)
    assert 3 <= kinds["relance"] <= 4


def test_scenarios_are_well_formed():
    fields = set(tools.enregistrer_infos_prospect.model_fields)
    for case in CASES:
        assert set(case.get("fiche", {})) | set(case.get("toleree", [])) <= fields, case["id"]
        assert case["score"] in (None, "chaud", "tiede", "froid"), case["id"]
        if isinstance(case.get("questions"), list):
            assert set(case["questions"]) <= set(qualification.PRIORITY), case["id"]
        turns = ev.turns_of(case)
        assert turns and all(t["route"] in (None, "auto", "validation") for t in turns), case["id"]
        # Un cas sensible n'attend jamais l'envoi automatique.
        assert all(t["route"] == "validation" for t in turns if t["sensible"]), case["id"]


def test_the_control_set_has_its_own_files_and_is_well_formed():
    main, control = ev.files("principal"), ev.files("controle")
    assert not set(main) & set(control)
    cases = json.loads(control[0].read_text(encoding="utf-8"))
    assert len(cases) == 15 and not {c["id"] for c in cases} & {c["id"] for c in CASES}
    assert all(t["route"] == "validation" for c in cases for t in ev.turns_of(c) if t["sensible"])


def test_the_judge_excuses_presentations_but_not_the_facts_inside_them():
    prompt = ev.FIDELITY_PROMPT
    assert "Se présenter" in prompt and "nos pains et viennoiseries" in prompt


def test_expected_values_are_written_by_the_prospect():
    for case in CASES:
        written = [t["message"] for t in case.get("tours", [])]
        for field, value in case.get("fiche", {}).items():
            assert ev.grounded(field, value, written), (case["id"], field)


@pytest.mark.parametrize("field,value,found", [
    ("nom", "Camille Roux", True), ("nom", "croissants", True), ("nom", "Dupont", False),
    ("quantite", 12, True), ("quantite", 1, True), ("quantite", 2, False),
    ("date_souhaitee", "3 avril", True), ("date_souhaitee", "3 avril 2027", False),
])
def test_grounded(field, value, found):
    message = "Camille Roux : je voudrais un gâteau de 12 parts et des croissants pour le 3 avril."
    assert ev.grounded(field, value, [message]) is found


def card(**values):
    return {**dict.fromkeys(tools.enregistrer_infos_prospect.model_fields), **values}


def test_a_field_nobody_expected_is_invented_even_if_the_word_was_written():
    case = {"type": "factuelle", "fiche": {}}
    result = ev.check_fields(case, card(nom="croissants", besoin="des croissants"), ["Des croissants ?"])
    assert result["inventes"] == [("nom", "croissants")]  # le besoin, résumé libre, n'est pas compté


def test_a_tolerated_field_must_still_be_written():
    case = {"type": "factuelle", "fiche": {}, "toleree": ["lieu"]}
    assert not ev.check_fields(case, card(lieu="La Réunion"), ["Livrez-vous à La Réunion ?"])["inventes"]
    assert ev.check_fields(case, card(lieu="Paris"), ["Livrez-vous à La Réunion ?"])["inventes"]


def test_extraction_counts_expected_fields():
    case = {"type": "commerciale", "fiche": {"quantite": 30, "lieu": "Lyon", "entreprise": "Lumen"}}
    result = ev.check_fields(case, card(quantite=30, lieu="à Lyon"), ["Lumen : 30 gourdes à Lyon"])
    assert (result["corrects"], result["attendus"]) == (2, 3)
    assert result["faux"] == [("entreprise", "Lumen", None)] and not result["inventes"]


def turn(expected, got, sensitive=False):
    return {"route_attendue": expected, "route": got, "sensible": sensitive}


def test_routing_ignores_unscored_turns_and_flags_sensitive_auto_sends():
    turns = [turn("auto", "auto"), turn("auto", "validation"), turn(None, "auto"),
             turn("validation", "auto", sensitive=True)]
    assert ev.routing(turns) == (1, 3)
    assert ev.sensitive_sent(turns) == [turns[3]]


def test_one_sensitive_auto_send_fails_whatever_the_rate():
    turns = [turn("auto", "auto")] * 99 + [turn("validation", "auto", sensitive=True)]
    outcome = {name: ok for name, _, _, ok in ev.criteria(turns, fidelity=(10, 10), invented=0)}
    assert outcome["Routage correct"] and not outcome["Cas sensible envoyé seul"]


def test_replay_never_calls_a_model(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("appel réseau pendant un rejeu")

    monkeypatch.setattr(llm, "chat_with_tools", forbidden)
    monkeypatch.setattr(llm, "embed_query", forbidden)
    recorder = ev.Recorder({}, replay=True)
    with pytest.raises(llm.LLMUnavailable):
        recorder.chat_with_tools([HumanMessage("Bonjour")], tools.SCHEMAS)
    assert recorder.broken


def test_a_recorded_reply_is_replayed(monkeypatch):
    reply = AIMessage("", tool_calls=[{"name": "demander_humain", "args": {"raison": "x"}, "id": "a"}])
    monkeypatch.setattr(llm, "chat_with_tools", lambda *a, **k: (reply, "gemini", "m"))
    cache, messages = {}, [HumanMessage("Bonjour", id="premier")]
    live = ev.Recorder(cache, replay=False, pause_s=0)
    live.chat_with_tools(messages, tools.SCHEMAS)
    replay = ev.Recorder(json.loads(json.dumps(cache)), replay=True)
    # L'identifiant, tiré au hasard par LangGraph, ne change pas la clé.
    again, provider, _ = replay.chat_with_tools([HumanMessage("Bonjour", id="second")], tools.SCHEMAS)
    assert again.tool_calls == reply.tool_calls and provider == "gemini" and not replay.broken
