import pytest

from app import config
from app.retrieval import Retrieval, any_word_query, rrf


def test_score_is_sum_of_reciprocal_ranks():
    scores = dict(rrf([1, 2], [2, 3]))
    assert scores[1] == pytest.approx(1 / 61)
    assert scores[2] == pytest.approx(1 / 62 + 1 / 61)
    assert scores[3] == pytest.approx(1 / 62)


def test_item_found_by_both_searches_wins():
    # 7 n'est que 3e partout, mais devant les premiers cités par une seule recherche.
    assert rrf([1, 2, 7], [3, 4, 7])[0][0] == 7


def test_single_ranking_keeps_its_order_and_empty_is_empty():
    assert [item for item, _ in rrf([5, 3, 9], [])] == [5, 3, 9]
    assert rrf([], []) == []


def test_ties_are_deterministic():
    assert [item for item, _ in rrf([8], [2])] == [2, 8]


def test_threshold_guard(monkeypatch):
    monkeypatch.setattr(config, "MIN_SIMILARITY", 0.6)
    assert Retrieval(0.59, ["chunk"]).hits == []
    assert Retrieval(0.60, ["chunk"]).hits == ["chunk"]


def test_any_word_query():
    assert any_word_query("Délai d'envoi, or -retour ?") == "Délai or d or envoi or retour"
    assert any_word_query("?!") == ""
