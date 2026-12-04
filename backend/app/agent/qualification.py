"""Qualification par le code : le modèle relève des faits, ces règles décident.

Fonctions pures : la même fiche et les mêmes critères donnent toujours le même résultat.
"""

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


def describe(fields: list[str]) -> str:
    return ", ".join(REQUIRED[name] for name in fields) or "aucun"
