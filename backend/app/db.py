import logging
from pathlib import Path

import psycopg

from app.config import DATABASE_URL

log = logging.getLogger(__name__)
SQL_DIR = Path(__file__).parent.parent / "sql"


def connect() -> psycopg.Connection:
    # ponytail: une connexion par appel ; passer à psycopg_pool si la charge l'exige.
    return psycopg.connect(DATABASE_URL)


def migrate() -> None:
    """Applique une seule fois, dans l'ordre, chaque fichier sql/NNN_*.sql."""
    with connect() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (filename TEXT PRIMARY KEY)")
        done = {r[0] for r in conn.execute("SELECT filename FROM schema_migrations")}
        for path in sorted(SQL_DIR.glob("*.sql")):
            if path.name in done:
                continue
            log.info("Migration %s", path.name)
            conn.execute(path.read_text(encoding="utf-8"))
            conn.execute("INSERT INTO schema_migrations VALUES (%s)", (path.name,))
        # `with connect()` valide la transaction en sortie : tout passe ou rien.


def take(conn: psycopg.Connection, name: str, cap: int) -> bool:
    """Débite un compteur du jour en une instruction atomique ; faux si le plafond est atteint."""
    return conn.execute(
        "INSERT INTO daily_counters (day, name, n) SELECT current_date, %(name)s, 1 WHERE %(cap)s >= 1"
        " ON CONFLICT (day, name) DO UPDATE SET n = daily_counters.n + 1"
        " WHERE daily_counters.n < %(cap)s RETURNING n",
        {"name": name, "cap": cap},
    ).fetchone() is not None


INTERRUPTED = "Traitement interrompu par un redémarrage du serveur. Renvoyez le fichier pour le relancer."


def fail_interrupted(conn: psycopg.Connection) -> int:
    """Au démarrage, aucune ingestion n'est en cours : un document resté "processing" ne finira jamais.

    ponytail: suppose un seul processus serveur ; avec plusieurs, il faudrait une file de tâches.
    """
    return conn.execute(
        "UPDATE documents SET status = 'error', error = %s WHERE status = 'processing'", (INTERRUPTED,)
    ).rowcount


def fail_interrupted_runs(conn: psycopg.Connection) -> int:
    """Même principe pour les tours d'agent : ils passent en erreur, visibles et relançables. Une
    validation en attente n'est pas concernée : son tour est terminé."""
    return conn.execute(
        "WITH cut AS (UPDATE agent_runs SET statut = 'erreur', raison_arret = 'interrompu par un redémarrage',"
        " fin = now() WHERE statut = 'en_cours' RETURNING conversation_id)"
        " UPDATE conversations SET statut = 'erreur' WHERE id IN (SELECT conversation_id FROM cut)"
    ).rowcount
