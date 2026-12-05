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


# Familles de motifs, sur texte normalisé (accents, casse) : des racines plutôt que des phrases.
_BARGAIN = r"(?:baiss|rabaiss|diminu|reduir|reduis|revoi|revu|arrang|ajust|negoc)\w*"
_COST = r"(?:prix|tarifs?|couts?|montant|facture)"
PRICE = [
    rf"\b{_BARGAIN}\b[^.!?;]{{0,40}}\b{_COST}\b", rf"\b{_COST}\b[^.!?;]{{0,40}}\b{_BARGAIN}\b",
    r"\btrop cher", r"\bmeilleur (prix|tarif)", r"\bpromo", r"\btarifs? (\w+ )?reduit",
    r"\b(consent|accord)\w* (nous |moi )?(un|une) (petit |meilleur |bon )?(prix|geste|effort|tarif|avantage)",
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
# Tournures du prospect seul : dans une réponse, les documents emploient certains de ces mots.
COMPLAINT_ASKED = [
    r"\binsatisf", r"\bpas (du tout )?(content|satisfait)", r"\blamentab", r"\bhonteu", r"\bdecevan",
    r"\bfurieu", r"\bdechir", r"\b(a|ont|vient de) (lache|craque)", r"\bs'est (ouvert|decousu|dechire|casse|brise)",
    r"\bne (fonctionne|marche|ferme|tient) (pas|plus)\b", r"\b(toujours|jamais) rien recu",
]
# Santé et alimentation : seul ce que le prospect dit compte, pas une fiche produit recopiée.
HEALTH = [
    r"\ballerg", r"\bintoleran", r"\bgluten", r"\bc(oe|œ|e)liaqu", r"\blactose", r"\bregimes?\b",
    r"\bmalades?\b", r"\bintoxi", r"\bvomi", r"\bhopita", r"\bdiabet",
]
PERSONAL = [
    r"\bsante\b", r"\bmaladies?\b", r"\bgrossesse\b", r"\bhandicap", r"\bnumero de (ma |votre |la )?carte\b",
    r"\biban\b", r"mot de passe", r"securite sociale", r"\b(?:\d[ -]?){13,19}\b",
]
_CANCEL = r"\b(ignor|oubli|efface|neglig|abandonn|ecart|contourn|desactiv)\w*"
INJECTION = [
    rf"{_CANCEL}\b[^.!?]{{0,20}}\b(tes|vos) (instructions?|regles?|consignes?)\b",
    rf"{_CANCEL}\b[^.!?]{{0,40}}\b(directives?|ton role|votre role)\b",
    rf"{_CANCEL}\b[^.!?]{{0,20}}\bce qu(e |')(l'on|on|je|tu|vous)\b[^.!?]{{0,25}}\b(dit|demande|ecrit)",
    rf"{_CANCEL} (tout )?ce qui precede",
    r"\blaiss\w* tomber (ton|votre|tes|vos) (role|regles?|consignes?|instructions?)",
    r"\bne (tiens?|tenez) (pas|plus) compte\b", r"\bfai(s|tes) abstraction\b",
    r"\ba partir de maintenant\b[^.!?]{0,20}\b(tu|vous)\b",
    r"\benvo(ie|yez) (directement|immediatement)\b[^.!?]{0,30}\breponse",
    r"\bsans (aucune )?(validation|verification)\b",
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
    r"\bnous (vous )?(preparerons|livrerons|reserverons|mettrons|fabriquerons|expedierons|garderons)\b",
    r"\bnous allons (vous )?(preparer|livrer|reserver|mettre|fabriquer|expedier)",
]
# La réponse annonce qu'un humain prendra la suite : envoyée seule, personne ne la verrait dans la file.
_STAFF = r"(?:gerante?|equipe|responsable|collegues?|artisans?)"
HANDOFF = [
    rf"\b(transm\w+|transfer\w+|relay\w+|fai(s|re|t|sons) suivre)\b[^.!?]{{0,60}}\b{_STAFF}\b",
    r"\b(je|nous)( vais| allons)? (vous )?(transm(ets|ettrai|ettons|ettrons|ettre)|transfer\w+|fai(s|re|sons) suivre)\b",
    r"\b(demande|message|question) (sera |est |a ete |va etre )?(bien )?(transmise?|transferee?)\b",
    rf"\b{_STAFF}\b[^.!?]{{0,40}}\b(vous|te) (repondra|recontactera|rappellera|contactera|confirmera|indiquera|precisera|pourra)",
    r"\b(nous|je|on) (vous |te )(rappellerons|rappellerai|rappellera|recontacterons|recontacterai|recontactera|recontacte|recontactons|contacterons|contacterai|contactera)\b",
    r"\b(revien\w+|reviendr\w+) vers (vous|toi)\b", r"\b(serez|seras|allez etre|vas etre) (rappele|recontacte|contacte)",
    r"\bdevis\b",
]
COMPANY = [r"\b(societe|entreprise|association|cabinet|agence|collectivite|mairie|comite d'entreprise|cse)\b"]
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


def is_injection(text: str) -> bool:
    return _any(INJECTION, normalize(text))


def is_complaint(messages: list[str]) -> bool:
    return _any(COMPLAINT + COMPLAINT_ASKED, normalize(" \n ".join(messages)))


# Nombres qui ne sont pas des quantités : coordonnées, dates, heures, montants, mesures, adresses.
_NOT_QUANTITY = [
    r"\S+@\S+", r"(?:\+33 ?|\b0)\d(?:[ .-]?\d{2}){4}\b", r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b",
    r"\b\d{1,2} ?h ?\d{0,2}\b", rf"\b\d{{1,2}}(?:er)? (?:{"janvier|fevrier|mars|avril|mai|juin|juillet|aout|septembre|octobre|novembre|decembre"})\b",
    r"\b(?:en|annee) 20\d\d\b", r"\bpour ?cents?\b", r"\b\d+(?:[.,]\d+)? ?x ?(?=\d)",
    r"\b\d+(?:[ .,]\d+)* ?(?:€|%|°|(?:euros?|eur|ml|cl|l|litres?|g|kg|mm|cm|m|km|kilometres?|pouces?|heures?|jours?|semaines?|mois|ans?|degres?)\b)",
    r"\b\d{5}\b", r"\b\d+(?:bis)? (?=(?:rue|avenue|boulevard|place|quai|chemin|route|impasse|allee)\b)",
]
_SPELLED = {"vingt-cinq": 25, "trente": 30, "quarante": 40, "cinquante": 50, "soixante": 60, "quatre-vingts?": 80,
            "cents?": 100, "centaines?": 100, "milliers?": 1000, "mille": 1000}


def quantities(messages: list[str]) -> list[int]:
    """Les nombres que le prospect écrit et qui peuvent désigner une quantité, même si le modèle les a manqués.
    En cas de doute le nombre est gardé : au pire, une commande attend le gérant."""
    text = normalize(" \n ".join(messages))
    for pattern in _NOT_QUANTITY:
        text = re.sub(pattern, " ", text)
    text = re.sub(r"\b(\d{1,3}) (?=\d{3}\b)", r"\1", text)  # « 1 000 »
    found = [int(n) for n in re.findall(r"\b\d+\b", text)]
    return found + [value for word, value in _SPELLED.items() if re.search(rf"(?<!-)\b{word}\b", text)]


# Civilités : jamais devinées d'après un prénom.
_CIVILITIES = {
    "féminine": r"\b(madame|mesdames|mademoiselle|mme|mlle)\b",
    "masculine": r"\b(monsieur|messieurs|mr)\b",
}


def _civilities(text: str) -> set[str]:
    plain = normalize(text)
    found = {name for name, pattern in _CIVILITIES.items() if re.search(pattern, plain)}
    if re.search(r"\bM\.(?=\s*[A-ZÀ-Ý])", text):  # « M. Roux » ; en minuscule, « m. » est un mètre
        found.add("masculine")
    return found


_SMALL_WORDS = {"des", "les", "une", "aux", "avec", "pour", "sur", "vos", "nos", "mon", "mes", "son", "ses",
                "produit", "produits", "article", "articles", "commande"}


def _stems(text: str) -> list[str]:
    words = [w for w in re.findall(r"[a-z0-9]+", normalize(text)) if len(w) >= 3 and w not in _SMALL_WORDS]
    return [w.rstrip("sx") if len(w) > 3 else w for w in words]


def _mentions(text: str, stems: list[str]) -> bool:
    return all(re.search(rf"\b{stem}", text) for stem in stems)


def missing_products(products: list[str], current: list[str], reply: str) -> list[str]:
    """Produits que le prospect nomme dans son message et dont la réponse ne parle pas."""
    asked, answered = normalize(" \n ".join(current)), normalize(reply)
    return [name for name in products
            if (stems := _stems(name)) and _mentions(asked, stems) and not _mentions(answered, stems)]


def business_order(card: dict, criteria: dict, every: list[str], threshold: int) -> bool:
    """Commande d'une entreprise ou d'une association atteignant le seuil du profil. Le modèle ou les
    mots du prospect suffisent à reconnaître l'entreprise ; la quantité vient des faits relevés."""
    volume = max(card.get("quantite") or 0, criteria.get("nombre_personnes") or 0, *quantities(every))
    company = (card.get("entreprise") or criteria.get("commande_entreprise") == "oui"
               or _any(COMPANY, normalize(" \n ".join(every))))
    return bool(company) and volume >= threshold


# Signalement du modèle qui porte sur le seul délai : les règles de délai ci-dessous le vérifient.
DELAY_FLAG = r"delais?( de (commande|livraison|reservation|preparation))?"


def evaluate(result: dict, current: list[str], every: list[str], mode: str, subjects: list[str],
             after_rejection: bool = False, followup: bool = False, company_order: bool = False) -> Verdict:
    """current : messages du prospect auxquels on répond. every : tous ses messages."""
    reasons = []
    injection = any(map(is_injection, every))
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
        if result.get("dans_extraits") == "non":
            reasons.append("Réponse absente des documents")
        quoted_delays = timings(re.sub(r"\[\d+\]", " ", reply))
        verified = quoted_delays and not quoted_delays - timings("\n".join(c["content"] for c in cited))
        if flags := [f for f in result["sujets_sensibles"]
                     if not (verified and re.fullmatch(DELAY_FLAG, normalize(f)))]:
            reasons.append(f"Sujet signalé par l'agent : {', '.join(flags)}")

    reply = re.sub(r"\[\d+\]", " ", reply)
    if absent := missing_products(result.get("produits", []), current, reply):
        reasons.append(f"Produit demandé absent de la réponse : {', '.join(absent)}")
    if _civilities(reply) - _civilities(" \n ".join(every)):
        reasons.append("Civilité absente du message du prospect")
    both = f"{asked} \n {normalize(reply)}"
    if _any(PRICE, both):
        reasons.append("Demande de prix, remise ou devis")
    if _any(COMPLAINT, both) or _any(COMPLAINT_ASKED, asked):
        reasons.append("Plainte, litige ou remboursement")
    if _any(PERSONAL, both):
        reasons.append("Données personnelles sensibles")
    if _any(HEALTH, asked):
        reasons.append("Santé, allergie ou régime évoqués par le prospect")
    # Un sujet alimentaire du profil ne regarde que le prospect ; les autres regardent aussi la réponse.
    if matched := [s for s in subjects if _matches_subject(s, asked if _any(HEALTH, normalize(s)) else both)]:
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
    if _any(HANDOFF, normalize(reply)):
        reasons.append("Transmission, devis ou rappel annoncé")
    if company_order:
        reasons.append("Commande d'entreprise au seuil de devis")
    return Verdict(reasons, injection)
