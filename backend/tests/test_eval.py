import json
from collections import Counter
from pathlib import Path

import pytest
from pydantic import ValidationError

from app import chat, ingest
from eval import run_eval as ev

CASES = json.loads(ev.DATASET.read_text(encoding="utf-8"))
DEMO = Path(__file__).resolve().parents[2] / "demo-docs"
CHUNKS = [{"filename": "FAQ.md", "page": 1}, {"filename": "CGV.pdf", "page": 2}]


def test_dataset_shape():
    assert len({c["id"] for c in CASES}) == len(CASES) == 40
    for slug in ("boulangerie-demo", "ecommerce-demo"):
        kinds = Counter(c["type"] for c in CASES if c["collection"] == slug)
        assert sum(kinds.values()) == 20 and kinds["sans_reponse"] >= 4
        assert set(kinds) == {"factuelle", "negative_sourcee", "sans_reponse"}


def test_expected_sources_exist():
    for case in CASES:
        assert bool(ev.accepted(case)) == (case["type"] != "sans_reponse"), case["id"]
        for name, page in ev.accepted(case):
            path = DEMO / case["collection"] / name
            assert 1 <= page <= len(ingest.extract_pages(name, path.read_bytes())), case["id"]


def test_refusal_must_be_the_sentence_alone():
    assert ev.is_refusal(f'"{chat.NOT_FOUND}" [1]')
    assert not ev.is_refusal(f"Le prix est de 2 euros [1]. {chat.NOT_FOUND}")


def test_scoring():
    case = {"type": "negative_sourcee", "expected_document": "CGV.pdf", "expected_page": 2}
    good = {"correct": True, "faithful": True, "reason": ""}
    assert ev.score(case, CHUNKS, "Non [2].", good)["negative_ok"] is True
    assert ev.score(case, CHUNKS, "Non [1].", good)["negative_ok"] is False  # mauvais document cité
    refused = ev.score(case, CHUNKS, chat.NOT_FOUND, None)
    assert refused["correct"] is False and refused["faithful"] is None and refused["hit_page"]
    unknown = {"type": "sans_reponse", "expected_document": None}
    assert ev.score(unknown, [], chat.NOT_FOUND, None)["correct"] is True


def test_threshold_and_top_k():
    found = {"best": 0.6, "ranked": CHUNKS}
    assert ev.passed_chunks(found, 0.61, 5) == []
    assert ev.passed_chunks(found, 0.60, 1) == CHUNKS[:1]


def test_judge_output_is_validated():
    with pytest.raises(ValidationError):
        ev.Verdict.model_validate_json('{"correct": "peut-être"}')


def test_network_errors_are_retried_then_interrupt(monkeypatch):
    calls = []

    def flaky(case, cache, corpus):
        calls.append(1)
        if len(calls) < 2:
            raise TimeoutError("lecture")
        return {"ok": True}

    monkeypatch.setattr(ev, "evaluate", flaky)
    assert ev.evaluate_with_retries({"id": "x"}, {}, "", pause_s=0) == {"ok": True}
    monkeypatch.setattr(ev, "evaluate", lambda *a: (_ for _ in ()).throw(TimeoutError()))
    with pytest.raises(ev.llm.LLMUnavailable):
        ev.evaluate_with_retries({"id": "x"}, {}, "", pause_s=0)
