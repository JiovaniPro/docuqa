"""Crée les collections de démo, leurs profils d'agent, et ingère demo-docs/. Relançable.

Usage : docker compose exec backend python -m scripts.seed
"""

import logging
import sys
from pathlib import Path

from app import db, ingest
from app.agent import profiles

COLLECTIONS = {
    "boulangerie-demo": "Le Fournil des Trois Tilleuls (boulangerie fictive)",
    "ecommerce-demo": "Atelier Cordelune (boutique en ligne fictive)",
}
# Profils d'agent fictifs. Mode "auto_si_sur" pour montrer les deux chemins (envoi et validation) ;
# les cas sensibles restent soumis à la politique. La grille ne sert qu'à qualifier : les faits
# donnés au prospect viennent uniquement des documents.
_COMMON = {"ton": "vous", "delai_relance_jours": 3, "max_relances": 1, "mode_envoi": "auto_si_sur"}
AGENT_PROFILES = {
    "boulangerie-demo": profiles.Profile(
        nom="Le Fournil des Trois Tilleuls",
        signature="L'équipe du Fournil des Trois Tilleuls",
        grille="""Commande de 50 pièces ou plus, ou pour 50 personnes ou plus : chaud
Événement professionnel ou fête avec une date précise : chaud
Besoin précis mais sans date ni quantité : tiède
Simple demande d'information : froid
Livraison demandée loin d'Angers : froid""",
        sujets_sensibles=["allergies et régimes alimentaires"],
        **_COMMON,
    ),
    "ecommerce-demo": profiles.Profile(
        nom="Atelier Cordelune",
        signature="L'équipe de l'Atelier Cordelune",
        grille="""Commande d'entreprise ou de 25 articles ou plus : chaud
Cadeaux avec une date précise : chaud
Intérêt pour un produit précis sans date : tiède
Simple demande d'information : froid
Destination non desservie : froid""",
        sujets_sensibles=["délai garanti avant une date"],
        **_COMMON,
    ),
}
DEMO_DIR = Path(__file__).resolve().parents[2] / "demo-docs"  # /demo-docs dans le conteneur


def collection_id(slug: str, name: str) -> int:
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO collections (slug, name, is_demo) VALUES (%s, %s, true) ON CONFLICT (slug) DO NOTHING",
            (slug, name),
        )
        return conn.execute("SELECT id FROM collections WHERE slug = %s", (slug,)).fetchone()[0]


def seed_profiles() -> None:
    """Recrée les profils de démo (les collections doivent exister)."""
    for slug, profile in AGENT_PROFILES.items():
        profiles.save(collection_id(slug, COLLECTIONS[slug]), profile)


def main() -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    db.migrate()
    for slug, name in COLLECTIONS.items():
        files = sorted(p for p in (DEMO_DIR / slug).glob("*") if p.is_file())
        if not files:
            sys.exit(f"Aucun fichier dans {DEMO_DIR / slug}")
        cid = collection_id(slug, name)
        for path in files:
            data = path.read_bytes()
            try:
                document_id = ingest.register(cid, path.name, data)
            except ingest.Rejected as exc:
                print(f"{slug}/{path.name} : ignoré ({exc})")
                continue
            print(f"{slug}/{path.name} : {ingest.process(document_id, path.name, data)}", flush=True)
    seed_profiles()
    print(f"Profils d'agent : {len(AGENT_PROFILES)}")

    with db.connect() as conn:
        rows = conn.execute(
            "SELECT c.slug, d.filename, d.status, d.pages, count(k.id)"
            " FROM documents d JOIN collections c ON c.id = d.collection_id"
            " LEFT JOIN chunks k ON k.document_id = d.id"
            " WHERE c.slug = ANY(%s) GROUP BY c.slug, d.id ORDER BY c.slug, d.filename",
            (list(COLLECTIONS),),
        ).fetchall()
    print("\ncollection | document | statut | pages | chunks")
    for row in rows:
        print(" | ".join(str(v) for v in row))
    print(f"Total : {len(rows)} documents, {sum(r[4] for r in rows)} chunks")
    return int(any(r[2] != "ready" for r in rows))


if __name__ == "__main__":
    sys.exit(main())
