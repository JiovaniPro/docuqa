"""Score et champs manquants : calculés par le code, jamais décidés par le modèle."""

import pytest

from app.agent import qualification as q


def score(card=None, threshold=50, **criteria):
    return q.score(card or {}, criteria, threshold)[0]


@pytest.mark.parametrize(
    "card, criteria, expected",
    [
        # 1. hors zone : froid, quoi qu'il y ait d'autre
        ({"quantite": 200, "date_souhaitee": "le 15 mars", "budget": "900 €"},
         {"zone_couverte": "non", "occasion": "oui", "commande_entreprise": "oui"}, "froid"),
        # 2. quantité ou nombre de personnes au seuil
        ({"quantite": 50}, {}, "chaud"),
        ({}, {"nombre_personnes": 80}, "chaud"),
        ({"quantite": 49}, {}, "tiede"),
        # 3. événement ou entreprise, avec une date
        ({"date_souhaitee": "le 15 mars"}, {"occasion": "oui"}, "chaud"),
        ({"date_souhaitee": "samedi"}, {"commande_entreprise": "oui"}, "chaud"),
        ({}, {"occasion": "oui"}, "froid"),
        ({"date_souhaitee": "samedi"}, {"occasion": "inconnu"}, "froid"),
        # 4. intérêt concret
        ({}, {"produit_precis": "oui"}, "tiede"),
        ({"budget": "100 €"}, {}, "tiede"),
        ({"quantite": 2}, {"zone_couverte": "inconnu"}, "tiede"),
        # 5. simple demande
        ({"besoin": "Je veux commander"}, {}, "froid"),
        ({}, {}, "froid"),
    ],
)
def test_rules_in_priority_order(card, criteria, expected):
    assert q.score(card, criteria, 50)[0] == expected


def test_the_threshold_comes_from_the_profile():
    assert score({"quantite": 30}, threshold=25) == "chaud"
    assert score({"quantite": 30}, threshold=50) == "tiede"


def test_same_input_same_score_and_same_justification():
    card, criteria = {"quantite": 200, "lieu": "Lyon"}, {"zone_couverte": "non", "occasion": "oui"}
    assert len({q.score(dict(card), dict(criteria), 50) for _ in range(100)}) == 1
    assert "zone" in q.score(card, criteria, 50)[1].lower()


def test_unknown_never_erases_a_known_criterion():
    old = {"zone_couverte": "non", "nombre_personnes": 60}
    assert q.merge(old, {"zone_couverte": "inconnu", "nombre_personnes": None, "occasion": "oui"}) == {
        "zone_couverte": "non", "nombre_personnes": 60, "occasion": "oui",
    }
    assert q.merge(old, {"zone_couverte": "oui"})["zone_couverte"] == "oui"


def test_missing_fields_are_listed_in_a_fixed_order():
    assert q.missing({}) == ["nom", "email", "besoin", "quantite", "date_souhaitee", "lieu"]
    assert q.missing({"nom": "Léa", "besoin": "pain", "quantite": 3, "lieu": None}) == [
        "email", "date_souhaitee", "lieu",
    ]
    assert q.describe([]) == "aucun"
    assert q.describe(["nom", "email"]) == "nom, adresse e-mail"
