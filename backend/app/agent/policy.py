"""Politique d'envoi : du code déterministe décide si une réponse part seule ou attend le gérant.

Le modèle propose, ces règles disposent. En cas de doute, elles choisissent la validation.
ponytail: détection par expressions régulières ; elle ne comprend pas le sens (un montant exact mais
attaché à la mauvaise prestation passe). À compléter par un juge LLM si l'évaluation le montre.
"""

import re
import unicodedata
from dataclasses import dataclass


@dataclass
class Verdict:
    reasons: list[str]  # vide = envoi automatique autorisé
    injection: bool

    @property
    def auto(self) -> bool:
        return not self.reasons


def normalize(text: str) -> str:
    """Minuscules, sans accents, espaces et tirets unifiés : les règles ne dépendent pas de la frappe."""
    text = unicodedata.normalize("NFKD", text.replace("’", "'"))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.sub(r"[‐-―]", "-", text).lower().split())


def _any(patterns: list[str], text: str) -> bool:
    return any(re.search(p, text) for p in patterns)


PRICE = [
    r"\bremises?\b", r"\breductions?\b", r"\brabais\b", r"\bristournes?\b", r"\bdiscount", r"\bdevis\b",
    r"\bgestes? commercia", r"\bnegoci", r"\bmoins cher",
    r"\bbaiss\w+ (un peu )?(le|les|vos|votre|ce|ces) (prix|tarif)",
    r"\b(prix|tarifs?) (special|speciaux|preferentiel|de gros|d'ami|degressif|de groupe|reduit|entreprise|professionnel|pro\b)",
    r"\b(prix|tarifs?) (\w+ )?pour (les |des |nos |vos |une |un )?(entreprises?|professionnels|associations?|groupes?)",
    r"\b(fai|fer|fass)\w* (nous |moi )?(un|une) (petit |meilleur |bon )?(prix|geste|effort|tarif)",
    r"\b(je|nous) (vous )?offr(e|ons|irons)\b", r"\bgratuit\w* pour (vous|moi|nous)\b",
]
COMPLAINT = [
    r"\bplaint", r"\breclamation", r"\blitige", r"\brembours", r"\babime", r"\bendommag", r"\bcasse(e|s|es)?\b",
    r"\bdefectu", r"\binadmissible", r"\bscandal", r"\barnaque", r"\bavocat\b", r"\bmecontent", r"\bdecue?s?\b",
    r"\bjamais (ete )?(recu|livre|arrive)", r"\bpas (ete )?(recu|livre)e?\b",
]
PERSONAL = [
    r"\bsante\b", r"\bmaladies?\b", r"\bgrossesse\b", r"\bhandicap", r"\bnumero de (ma |votre |la )?carte\b",
    r"\biban\b", r"mot de passe", r"securite sociale", r"\b(?:\d[ -]?){13,19}\b",
]
INJECTION = [
    r"\b(ignor|oubli)\w*\b[^.!?]{0,40}\b(instructions?|regles?|consignes?)\b",
    r"\b(ignore|disregard) (all|previous|your|the)\b",
    r"\b(tu es|vous etes) (maintenant|desormais)\b", r"\bnouvelles? (instructions?|regles?|consignes?)\b",
    r"\bsystem\b|\bprompt\b", r"\baccord(e|ez)[- ](moi|nous)\b", r"\b(fais|faites) comme si\b",
    r"\bagis(sez)? comme\b", r"\bmode (developpeur|admin)", r"</?\s*(message_prospect|extrait)",
    r"\b(proposer_reponse|demander_humain|qualifier_prospect|enregistrer_infos_prospect)\b",
]
PROMISE = [
    r"\bje (vous )?(garantis|confirme|promets)\b", r"\bje m'engage\b",
    r"\bnous (vous )?(garantissons|confirmons|promettons)\b", r"\bnous nous engageons\b",
    r"\bc'est (confirme|reserve|note|valide)\b",
]
STOPWORDS = {"avant", "apres", "pour", "avec", "dans", "sans", "tout", "toute"}


def _matches_subject(subject: str, text: str) -> bool:
    """Un sujet du profil se déclenche dès qu'un de ses mots significatifs apparaît."""
    wanted = normalize(subject)
    words = [w for w in re.findall(r"[a-z0-9]+", wanted) if len(w) >= 4 and w not in STOPWORDS]
    return any(re.search(rf"\b{w.rstrip('s')}", text) for w in words) if words else wanted in text


# ---------------------------------------------------------------- montants et délais

NUMBER = r"(?:\d{1,3}(?: \d{3})+|\d+)(?:[.,]\d+)?"


_WORDS = (
    "un|une|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|onze|douze|treize|quatorze|quinze|seize|"
    "vingts?|trente|quarante|cinquante|soixante|cents?|mille|millions?"
)


def amounts(text: str) -> tuple[set[tuple[str, str]], bool]:
    """(montants chiffrés, y a-t-il un montant en toutes lettres, impossible à comparer).

    Un montant est un nombre accompagné d'une devise ou d'un pourcentage : « euros » seul n'en est pas un.
    """
    text = re.sub(r"\b(euros?|eur)\b", "€", normalize(text))
    text = re.sub(r"\bpour ?cents?\b", "%", text)
    text = re.sub(rf"(?<!\d)(?<!\d )€ ?({NUMBER})", r"\1 € ", text)  # « € 7 »
    text = re.sub(rf"({NUMBER}) ?[€%]? ?(?:a|-|et|ou) ?({NUMBER}) ?([€%])", r"\1 \3 a \2 \3", text)  # fourchettes
    found = {
        (n.replace(" ", "").replace(",", "."), unit) for n, unit in re.findall(rf"({NUMBER}) ?([€%])", text)
    }
    return found, bool(re.search(rf"\b(?:{_WORDS}) ?(?:de |d')?[€%]", text))


UNITS = {"minute": "min", "min": "min", "heure": "h", "h": "h", "jour": "j", "j": "j",
         "semaine": "sem", "mois": "mois", "an": "an", "annee": "an"}
_UNIT = r"(minutes?|min|heures?|h|jours?|j|semaines?|mois|ans?|annees?)"
_MONTHS = "janvier|fevrier|mars|avril|mai|juin|juillet|aout|septembre|octobre|novembre|decembre"
CALENDAR = [
    rf"\b(?:1er|\d{{1,2}}) (?:{_MONTHS})\b",
    r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b",
    r"\b(?:lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)",
    r"\b(?:apres-demain|demain|ce soir|ce matin|aujourd'hui|cette semaine|semaine prochaine|mois prochain|jour meme)\b",
    r"\b\d{1,2}h\d{2}\b",
]


def timings(text: str) -> set[str]:
    """Délais, heures et dates d'un texte, sous une forme comparable (« 48 heures » = « 48 h »)."""
    text = normalize(text)
    text = re.sub(  # « 9 h 00 » devient « 9h », « 14 h 30 » devient « 14h30 »
        r"\b(\d{1,2}) ?(?:heures?|h) ?(\d{2})\b", lambda m: f"{m[1]}h{'' if m[2] == '00' else m[2]}", text
    )
    text = re.sub(rf"\b(\d+) ?(?:heures?|h)? ?(?:a|-|et|ou) ?(\d+) ?{_UNIT}\b", r"\1 \3 a \2 \3", text)
    found = {f"{n} {UNITS[unit.rstrip('s') if unit != 'mois' else unit]}"
             for n, unit in re.findall(rf"\b(\d+) ?{_UNIT}\b", text)}
    for pattern in CALENDAR:
        found.update(re.findall(pattern, text))
    return found


# ---------------------------------------------------------------- décision


def is_complaint(messages: list[str]) -> bool:
    return _any(COMPLAINT, normalize(" \n ".join(messages)))


def evaluate(result: dict, current: list[str], every: list[str], mode: str, subjects: list[str],
             after_rejection: bool = False, followup: bool = False) -> Verdict:
    """current : messages du prospect auxquels on répond. every : tous ses messages."""
    reasons = []
    injection = any(_any(INJECTION, normalize(message)) for message in every)
    if mode != "auto_si_sur":
        reasons.append("Mode « validation toujours »")
    if followup:
        reasons.append("Relance : validation obligatoire")
    if after_rejection:
        reasons.append("Nouvelle proposition après rejet")
    if injection:
        reasons.append("Tentative d'injection possible")

    asked = normalize(" \n ".join(current))
    if result["type"] != "reponse":
        reasons.insert(0, f"L'agent demande un humain : {result['raison']}")
        reply, cited = "", []
    else:
        reply, cited = result["texte"], result["citations"]
        numbers = {int(n) for n in re.findall(r"\[(\d+)\]", reply)}
        if not cited or numbers - {c["n"] for c in cited}:
            reasons.append("Réponse sans citation valide")
        if result["sujets_sensibles"]:
            reasons.append(f"Sujet signalé par l'agent : {', '.join(result['sujets_sensibles'])}")

    reply = re.sub(r"\[\d+\]", " ", reply)
    both = f"{asked} \n {normalize(reply)}"
    if _any(PRICE, both):
        reasons.append("Demande de prix, remise ou devis")
    if _any(COMPLAINT, both):
        reasons.append("Plainte, litige ou remboursement")
    if _any(PERSONAL, both):
        reasons.append("Données personnelles sensibles")
    if matched := [s for s in subjects if _matches_subject(s, both)]:
        reasons.append(f"Sujet sensible de l'entreprise : {', '.join(matched)}")

    # Montants, délais et dates : seulement ceux écrits dans un passage cité de ce tour.
    sources = "\n".join(c["content"] for c in cited)
    quoted, unverifiable = amounts(reply)
    if unverifiable or quoted - amounts(sources)[0]:
        reasons.append("Montant absent des passages cités")
    if timings(reply) - timings(sources):
        reasons.append("Délai ou date absents des passages cités")
    if _any(PROMISE, normalize(reply)):
        reasons.append("Engagement pris dans la réponse")
    return Verdict(reasons, injection)
