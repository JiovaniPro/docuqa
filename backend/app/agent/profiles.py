"""Profil de l'agent : une ligne par collection (identité, grille de qualification, mode d'envoi)."""

from typing import Annotated, Literal

from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app import db

Subject = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class Profile(BaseModel):
    # extra="forbid" : un champ mal orthographié est refusé au lieu d'être ignoré en silence.
    # Aucun défaut ici : un enregistrement remplace tout le profil, un oubli ne doit rien réinitialiser.
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    nom: str = Field(min_length=1, max_length=80)
    signature: str = Field(max_length=200)
    ton: Literal["vous", "tu"]
    grille: str = Field(max_length=2000)  # indications pour relever les faits ; le score vient du code
    seuil_quantite_chaud: int = Field(ge=1, le=1_000_000)  # unités ou personnes
    sujets_sensibles: list[Subject] = Field(max_length=20)
    delai_relance_jours: int = Field(ge=1, le=30)
    max_relances: int = Field(ge=0, le=5)
    mode_envoi: Literal["validation_toujours", "auto_si_sur"]


FIELDS = tuple(Profile.model_fields)
_COLUMNS = ", ".join(FIELDS)  # noms issus du code, jamais d'une saisie


def default(name: str) -> Profile:
    """Profil le plus prudent : chaque réponse passe par la validation du gérant."""
    return Profile(
        nom=name, signature="", ton="vous", grille="", seuil_quantite_chaud=50, sujets_sensibles=[],
        delai_relance_jours=3, max_relances=1, mode_envoi="validation_toujours",
    )


def get(collection_id: int) -> Profile:
    """Le profil enregistré, sinon le profil par défaut (lire n'écrit rien)."""
    with db.connect() as conn:
        cursor = conn.cursor(row_factory=dict_row)
        row = cursor.execute(
            f"SELECT {_COLUMNS} FROM agent_profiles WHERE collection_id = %s", (collection_id,)
        ).fetchone()
        if row:
            return Profile(**row)
        name = cursor.execute("SELECT name FROM collections WHERE id = %s", (collection_id,)).fetchone()
    return default(name["name"][:80])


def save(collection_id: int, profile: Profile) -> Profile:
    placeholders = ", ".join(f"%({f})s" for f in FIELDS)
    updates = ", ".join(f"{f} = EXCLUDED.{f}" for f in FIELDS)
    with db.connect() as conn:
        conn.execute(
            f"INSERT INTO agent_profiles (collection_id, {_COLUMNS})"
            f" VALUES (%(collection_id)s, {placeholders})"
            f" ON CONFLICT (collection_id) DO UPDATE SET {updates}",
            {"collection_id": collection_id, **profile.model_dump()},
        )
    return profile
