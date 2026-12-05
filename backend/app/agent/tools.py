"""Les cinq outils de l'agent. Aucun n'envoie quoi que ce soit au prospect.

Appel d'outil : le modèle n'exécute rien. Il demande « appelle tel outil avec tels arguments » ; les
classes ci-dessous décrivent ces arguments (Pydantic les valide) et run() exécute notre code.
"""

import re
from typing import Literal

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, field_validator

from app import config, db, retrieval
from app.agent import profiles, qualification

CITATION_REMINDERS = 2  # au-delà, la réponse est acceptée : la politique la signale au gérant
UNKNOWN = {"", "null", "none", "n/a", "inconnu", "inconnue", "non précisé", "non précisée"}
# Les modèles écrivent aussi 【1】 ou [1, 2] : tout est ramené à [1][2] avant contrôle.
CITATION_GROUP = re.compile(r"[\[【]\s*(\d+(?:\s*[,;]\s*\d+)*)\s*[\]】]")


class ToolError(Exception):
    """Message renvoyé à l'agent pour qu'il se corrige."""


def data(text: str) -> str:
    """Un texte non fiable ne doit pas pouvoir fermer le cadre qui le désigne comme donnée."""
    return re.sub(r"<(/?\s*(?:message_prospect|extrait))", r"‹\1", text, flags=re.IGNORECASE)


# Les noms de classes sont les noms d'outils vus par le modèle ; les docstrings, leurs descriptions.
class chercher_dans_documents(BaseModel):
    """Cherche des extraits dans les documents de l'entreprise. Chaque extrait reçoit un numéro à citer."""

    question: str = Field(
        min_length=1, max_length=500, description="Question précise et autonome, en français."
    )


def _field(description: str, **limits):
    return Field(default=None, description=f"{description} null si le prospect ne l'a pas écrit.", **limits)


class enregistrer_infos_prospect(BaseModel):
    """Met à jour la fiche du prospect avec ce qu'il a lui-même écrit. Ne devinez et ne déduisez rien."""

    nom: str | None = _field(
        "Nom ou prénom de la personne qui écrit ; jamais un produit, une entreprise ou une ville.",
        max_length=120,
    )
    email: str | None = _field("Adresse e-mail recopiée exactement du message.", max_length=200)
    entreprise: str | None = _field(
        "Nom de l'entreprise ou de l'association du prospect, pas celle à qui il écrit.", max_length=120
    )
    besoin: str | None = _field(
        "Ce que le prospect veut obtenir, résumé en une phrase avec ses mots.", max_length=500
    )
    quantite: int | None = _field("Nombre d'unités demandées, seulement si un nombre est donné.", ge=1, le=1_000_000)
    date_souhaitee: str | None = _field(
        "Date ou échéance telle qu'écrite (« le 15 mars ») ; n'ajoutez ni année ni jour.", max_length=120
    )
    lieu: str | None = _field("Ville ou adresse de livraison ou d'événement citée par le prospect.", max_length=200)
    budget: str | None = _field("Budget annoncé par le prospect, recopié avec sa devise.", max_length=120)

    @field_validator("*", mode="before")
    @classmethod
    def blank_is_unknown(cls, value):
        return None if isinstance(value, str) and value.strip().lower() in UNKNOWN else value


Fact = Literal["oui", "non", "inconnu"]


def _fact(description: str):
    return Field(default="inconnu", description=f"{description} « inconnu » en cas de doute.")


ZONE = "« non » seulement si un extrait montre que le lieu demandé n'est pas livré ; « oui » s'il l'est."


class qualifier_prospect(BaseModel):
    """Relève des faits sur la demande. Vous ne choisissez pas le score : le système le calcule."""

    zone_couverte: Fact = _fact(ZONE)
    occasion: Fact = _fact("« oui » si la demande concerne un événement, une fête ou des cadeaux.")
    commande_entreprise: Fact = _fact("« oui » si le prospect écrit pour une entreprise ou une association.")
    produit_precis: Fact = _fact("« oui » si un produit ou un service précis est nommé.")
    nombre_personnes: int | None = Field(
        default=None, ge=1, le=1_000_000,
        description="Nombre de personnes ou de convives écrit par le prospect ; null sinon.",
    )


class proposer_reponse(BaseModel):
    """Termine le tour en proposant la réponse au prospect. Elle sera contrôlée avant tout envoi."""

    texte: str = Field(
        min_length=1, max_length=4000,
        description="Réponse complète au prospect ; chaque fait issu des documents porte son numéro [n].",
    )
    citations: list[int] = Field(default_factory=list, description="Numéros des extraits cités dans le texte.")
    sujets_sensibles: list[str] = Field(
        default_factory=list, max_length=10,
        description="Sujets délicats que le prospect soulève lui-même : remise ou devis, plainte, santé ou "
        "allergie, urgence. Liste vide sinon : ne signalez rien parce que votre réponse cite un délai ou "
        "recopie une fiche.",
    )
    # Obligatoire, sans valeur par défaut : un oubli est renvoyé au modèle, jamais supposé « oui ».
    reponse_dans_extraits: Literal["oui", "non"] = Field(
        description="« oui » si les extraits cités répondent à la demande, ou si votre texte n'affirme rien ; "
        "« non » si l'information demandée n'y est pas, même si vous pensez pouvoir la déduire.",
    )
    produits_demandes: list[str] = Field(
        max_length=10,
        description="Produits ou services que le prospect nomme dans son dernier message, recopiés avec ses "
        "mots, sans les quantités. Liste vide s'il n'en nomme aucun.",
    )
    # Redemandée ici : au moment de conclure, le modèle a lu tous les extraits.
    zone_couverte: Fact = _fact(f"Conclusion sur le lieu demandé après lecture des extraits. {ZONE}")


class demander_humain(BaseModel):
    """Termine le tour en transmettant la conversation au gérant (plainte, litige, cas hors périmètre)."""

    raison: str = Field(min_length=1, max_length=500, description="Pourquoi un humain doit reprendre.")


SCHEMAS = [
    chercher_dans_documents, enregistrer_infos_prospect, qualifier_prospect,
    proposer_reponse, demander_humain,
]
BY_NAME = {schema.__name__: schema for schema in SCHEMAS}


# ---------------------------------------------------------------- exécution
# turn : l'état du tour (collection, conversation, extraits déjà vus). La collection vient de là,
# jamais des arguments du modèle : aucun message ne peut faire chercher chez une autre entreprise.


def _search(args: chercher_dans_documents, turn: dict) -> str:
    hits = retrieval.search_documents(turn["collection_id"], args.question, config.TOP_K).hits
    if not hits:
        return "Aucun extrait pertinent : les documents ne répondent pas à cette question."
    known = {p["chunk_id"]: p["n"] for p in turn["passages"]}
    blocks, found = [], []
    for hit in hits:
        if hit.id not in known:  # le même extrait garde son numéro d'une recherche à l'autre
            known[hit.id] = max(known.values(), default=0) + 1
            turn["passages"].append(
                {"n": known[hit.id], "chunk_id": hit.id, "document": hit.filename,
                 "page": hit.page, "content": hit.content}
            )
        blocks.append(f'<extrait n="[{known[hit.id]}]">\n{data(hit.content)}\n</extrait>')
        found.append({"n": known[hit.id], "document": hit.filename, "page": hit.page, "content": hit.content})
    turn["trouves"] = found  # pour la trace : les coulisses montrent les extraits avec leur source
    return "\n".join(blocks)


def _record(args: enregistrer_infos_prospect, turn: dict) -> str:
    values = args.model_dump(exclude_none=True)  # un champ inconnu n'efface jamais une valeur connue
    refused = dropped = ""
    with db.connect() as conn:
        if "nom" in values or "entreprise" in values:
            name, company = conn.execute(
                "SELECT p.nom, p.entreprise FROM prospects p JOIN conversations c ON c.prospect_id = p.id"
                " WHERE c.id = %s",
                (turn["conversation_id"],),
            ).fetchone()
            written = [m[0] for m in conn.execute(
                "SELECT texte FROM messages WHERE conversation_id = %s AND auteur = 'prospect'",
                (turn["conversation_id"],),
            )]
            company = values.get("entreprise") or company
            if "nom" in values and qualification.is_company_name(values["nom"], company, written):
                dropped = f" « {values.pop('nom')} » désigne une entreprise : pas enregistré comme nom."
            if "nom" not in values and name and qualification.is_company_name(name, company, written):
                values["nom"] = None  # enregistré trop tôt : c'était l'entreprise
        if email := values.get("email"):
            # Contrôle par le code : cette adresse servira de destinataire, elle doit avoir été écrite.
            written = conn.execute(
                "SELECT 1 FROM messages WHERE conversation_id = %s AND auteur = 'prospect'"
                " AND position(lower(%s) in lower(texte)) > 0",
                (turn["conversation_id"], email),
            ).fetchone()
            if not written:
                del values["email"]
                refused = f"L'e-mail « {email} » ne figure dans aucun message du prospect : refusé."
        if values:
            assignments = ", ".join(f"{name} = %({name})s" for name in values)  # noms issus du schéma
            conn.execute(
                f"UPDATE prospects p SET {assignments}, updated_at = now() FROM conversations c"
                " WHERE c.prospect_id = p.id AND c.id = %(conversation_id)s",
                {**values, "conversation_id": turn["conversation_id"]},
            )
    saved = f"Champs enregistrés : {', '.join(values) or 'aucun'}. {_requalify(turn, {})}{dropped}"
    if refused:
        raise ToolError(f"{refused} {saved}")
    return saved


def _requalify(turn: dict, new_criteria: dict) -> str:
    """Score et champs manquants, calculés par le code à partir de la fiche et des critères relevés."""
    threshold = profiles.get(turn["collection_id"]).seuil_quantite_chaud
    with db.connect() as conn:
        card = conn.cursor(row_factory=dict_row).execute(
            "SELECT p.* FROM prospects p JOIN conversations c ON c.prospect_id = p.id"
            " WHERE c.id = %s FOR UPDATE OF p",
            (turn["conversation_id"],),
        ).fetchone()
        criteria = qualification.merge(card["criteres"], new_criteria)
        score, why = qualification.score(card, criteria, threshold)
        conn.execute(
            "UPDATE prospects SET criteres = %s, score = %s, justification_score = %s, updated_at = now()"
            " WHERE id = %s",
            (Jsonb(criteria), score, why, card["id"]),
        )
    return f"Score calculé : {score}."


def _qualify(args: qualifier_prospect, turn: dict) -> str:
    return _requalify(turn, args.model_dump())


def _propose(args: proposer_reponse, turn: dict) -> str:
    text = CITATION_GROUP.sub(lambda m: "".join(f"[{n}]" for n in re.findall(r"\d+", m[1])), args.texte)
    cited = set(args.citations) | {int(n) for n in re.findall(r"\[(\d+)\]", text)}
    passages = {p["n"]: p for p in turn["passages"]}
    if unknown := sorted(cited - passages.keys()):
        numbers = " ".join(f"[{n}]" for n in unknown)
        raise ToolError(
            f"Citation inconnue {numbers} : ne citez que les extraits reçus, ou faites une nouvelle recherche."
        )
    if turn.get("sources_exigees") and not cited and turn.get("refus_citation", 0) < CITATION_REMINDERS:
        turn["refus_citation"] = turn.get("refus_citation", 0) + 1
        usable = ", ".join(f"[{n}]" for n in sorted(passages)) or "aucun pour l'instant"
        raise ToolError(
            "La réponse doit citer au moins un extrait [n] à côté du fait concerné. Extraits utilisables : "
            f"{usable}. Pour citer autre chose, appelez chercher_dans_documents."
        )
    _requalify(turn, {"zone_couverte": args.zone_couverte})
    turn["resultat"] = {
        "type": "reponse",
        "texte": text,
        "citations": [passages[n] for n in sorted(cited)],
        "sujets_sensibles": args.sujets_sensibles,
        "dans_extraits": args.reponse_dans_extraits,
        "produits": args.produits_demandes,
    }
    return "Réponse proposée. Le tour est terminé."


def _ask_human(args: demander_humain, turn: dict) -> str:
    turn["resultat"] = {"type": "humain", "raison": args.raison}
    return "Conversation transmise au gérant. Le tour est terminé."


_RUN = {
    chercher_dans_documents: _search,
    enregistrer_infos_prospect: _record,
    qualifier_prospect: _qualify,
    proposer_reponse: _propose,
    demander_humain: _ask_human,
}


def run(name: str, arguments: dict, turn: dict) -> str:
    schema = BY_NAME.get(name)
    if schema is None:
        raise ToolError(f"Outil inconnu : {name}. Outils disponibles : {', '.join(BY_NAME)}.")
    return _RUN[schema](schema.model_validate(arguments), turn)


def history(conversation_id: int) -> list[dict]:
    with db.connect() as conn:
        return conn.cursor(row_factory=dict_row).execute(
            "SELECT auteur, texte FROM messages WHERE conversation_id = %s ORDER BY id", (conversation_id,)
        ).fetchall()
