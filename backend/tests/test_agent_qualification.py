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


# ------------------------------------------------------------ questions à poser


@pytest.mark.parametrize(
    "card, criteria",
    [
        ({}, {}),
        ({"lieu": "Villeurbanne"}, {"zone_couverte": "oui"}),
        ({"nom": "Léa", "email": "lea@exemple.fr", "besoin": "Vos horaires"}, {"produit_precis": "non"}),
        ({"budget": "50 €"}, {"commande_entreprise": "oui", "occasion": "inconnu"}),
    ],
)
def test_an_information_question_gets_no_mandatory_question(card, criteria):
    assert q.questions(card, criteria) == []


@pytest.mark.parametrize(
    "card, criteria, expected",
    [
        ({}, {"produit_precis": "oui"}, ["email", "date_souhaitee", "quantite"]),
        ({}, {"occasion": "oui"}, ["email", "date_souhaitee", "quantite"]),
        ({}, {"nombre_personnes": 80}, ["email", "date_souhaitee", "quantite"]),
        ({"quantite": 3}, {}, ["email", "date_souhaitee", "nom"]),
        ({"date_souhaitee": "samedi"}, {}, ["email", "quantite", "nom"]),
        ({"email": "a@b.fr", "date_souhaitee": "samedi", "quantite": 3}, {}, ["nom", "besoin", "lieu"]),
        ({"email": "a@b.fr", "date_souhaitee": "samedi", "quantite": 3, "nom": "L", "besoin": "pain"}, {}, ["lieu"]),
    ],
)
def test_a_commercial_request_gets_at_most_three_questions_in_a_fixed_order(card, criteria, expected):
    assert q.questions(card, criteria) == expected


def test_same_card_same_questions():
    card, criteria = {"quantite": 3, "lieu": "Lyon"}, {"occasion": "oui"}
    assert len({tuple(q.questions(dict(card), dict(criteria))) for _ in range(100)}) == 1


def test_the_sentence_follows_the_tone():
    assert q.sentence(["email"], "vous") == "Pour avancer sur votre demande, pourriez-vous nous indiquer votre adresse e-mail ?"
    assert q.sentence(["nom", "lieu"], "tu") == (
        "Pour avancer sur ta demande, pourrais-tu nous indiquer ton nom et le lieu de livraison ou de l'événement ?"
    )
    assert q.sentence([], "vous") == ""
