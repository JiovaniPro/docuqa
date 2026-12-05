"""Qualification par le code : le modèle relève des faits, ces règles décident.

Fonctions pures : la même fiche et les mêmes critères donnent toujours le même résultat.
"""

import re

from app.agent.policy import normalize

_COMPANY_BEFORE = r"(societe|entreprise|association|cabinet|agence|menuiserie|mairie)\s*$"
_WANT = (r"\b(veux|voudrais|voudrait|voulons|voudrions|souhaite|souhaitons|souhaiterais|souhaiterions|"
         r"aimerais|aimerait|aimerions|desire|desirons)\b")
# « Je veux commander » : une intention, même sans produit, quantité ni date.
ORDER = [
    rf"{_WANT}(?:(?!annul|modifi)[^.!?]){{0,25}}?\b(commander|reserver|(passer|faire) (une |ma )?commande)\b",
    r"\bje commande\b",
]


def is_company_name(name: str, company: str | None, written: list[str]) -> bool:
    """Le « nom » est celui de l'entreprise, ou n'apparaît qu'après un mot comme « société »."""
    wanted, text = normalize(name), normalize(" \n ".join(written))
    if company and wanted == normalize(company):
        return True
    found = list(re.finditer(rf"\b{re.escape(wanted)}\b", text))
    return bool(found) and all(re.search(_COMPANY_BEFORE, text[: m.start()]) for m in found)


def wants_to_order(messages) -> bool:
    return any(re.search(pattern, normalize(message)) for message in messages for pattern in ORDER)


REQUIRED = {
    "nom": "nom",
    "email": "adresse e-mail",
    "besoin": "besoin",
    "quantite": "quantité",
    "date_souhaitee": "date souhaitée",
    "lieu": "lieu de livraison ou de l'événement",
}


def merge(old: dict, new: dict) -> dict:
    """« inconnu » ou null n'efface jamais un critère déjà relevé."""
    return {**old, **{k: v for k, v in new.items() if v not in (None, "inconnu")}}


def score(card: dict, criteria: dict, threshold: int) -> tuple[str, str]:
    """(chaud | tiede | froid, justification). La première règle qui s'applique l'emporte."""
    volume = max(card.get("quantite") or 0, criteria.get("nombre_personnes") or 0)
    if criteria.get("zone_couverte") == "non":
        return "froid", "Hors zone de livraison."
    if volume >= threshold:
        return "chaud", f"Volume de {volume}, au moins égal au seuil de {threshold}."
    occasion = "oui" in (criteria.get("occasion"), criteria.get("commande_entreprise"))
    if occasion and card.get("date_souhaitee"):
        return "chaud", "Événement ou commande d'entreprise avec une date."
    if criteria.get("produit_precis") == "oui" or card.get("budget") or volume:
        return "tiede", "Intérêt concret (produit, quantité ou budget), sans les critères d'un prospect chaud."
    return "froid", "Simple demande d'information."


def missing(card: dict) -> list[str]:
    return [name for name in REQUIRED if not card.get(name)]


# Ordre fixe des questions d'une demande commerciale ; les suivantes attendront le message suivant.
PRIORITY = ("email", "date_souhaitee", "quantite", "nom", "besoin", "lieu")
MAX_QUESTIONS = 3
NO_QUESTION = "aucune question obligatoire ; au plus une invitation légère en fin de réponse"


def is_commercial(card: dict, criteria: dict) -> bool:
    """Un produit, une quantité, une date ou un événement relevé. Sinon : simple demande d'information."""
    noted = card.get("quantite") or card.get("date_souhaitee") or criteria.get("nombre_personnes")
    return bool(noted) or "oui" in (criteria.get("produit_precis"), criteria.get("occasion"))


def questions(card: dict, criteria: dict, messages=()) -> list[str]:
    if not (is_commercial(card, criteria) or wants_to_order(messages)):
        return []
    absent = set(missing(card))
    return [name for name in PRIORITY if name in absent][:MAX_QUESTIONS]


_ASKED = {
    "email": "{votre} adresse e-mail",
    "date_souhaitee": "la date souhaitée",
    "quantite": "la quantité souhaitée",
    "nom": "{votre} nom",
    "besoin": "{votre} besoin",
    "lieu": "le lieu de livraison ou de l'événement",
}


def sentence(fields: list[str], tone: str) -> str:
    """La phrase de questions, écrite par le code : le modèle ne peut ni l'oublier ni l'allonger."""
    if not fields:
        return ""
    your = "votre" if tone == "vous" else "ton"
    items = [_ASKED[name].format(votre=your) for name in fields]
    listed = " et ".join(filter(None, [", ".join(items[:-1]), items[-1]]))
    opening = "Pour avancer sur votre demande, pourriez-vous" if tone == "vous" else "Pour avancer sur ta demande, pourrais-tu"
    return f"{opening} nous indiquer {listed} ?"
