"""Crée les collections de démo et ingère demo-docs/. Relançable : les doublons sont ignorés.

Usage : docker compose exec backend python -m scripts.seed
"""

import logging
import sys
from pathlib import Path

from app import db, ingest

COLLECTIONS = {
    "boulangerie-demo": "Le Fournil des Trois Tilleuls (boulangerie fictive)",
    "ecommerce-demo": "Atelier Cordelune (boutique en ligne fictive)",
}
DEMO_DIR = Path(__file__).resolve().parents[2] / "demo-docs"  # /demo-docs dans le conteneur


def collection_id(slug: str, name: str) -> int:
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO collections (slug, name, is_demo) VALUES (%s, %s, true) ON CONFLICT (slug) DO NOTHING",
            (slug, name),
        )
        return conn.execute("SELECT id FROM collections WHERE slug = %s", (slug,)).fetchone()[0]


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
