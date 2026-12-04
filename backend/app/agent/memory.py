"""État du graphe conservé dans Postgres (checkpointer LangGraph).

Checkpointer : après chaque nœud, LangGraph enregistre l'état sous l'identifiant du fil (thread_id).
Un graphe en pause survit ainsi à un redémarrage et reprend là où il s'était arrêté.
"""

from contextlib import contextmanager

from langgraph.checkpoint.postgres import PostgresSaver

from app import db

TABLES = ("checkpoints", "checkpoint_blobs", "checkpoint_writes")


@contextmanager
def saver():
    with PostgresSaver.from_conn_string(db.DATABASE_URL) as checkpointer:
        yield checkpointer


def setup() -> None:
    """Crée les tables de la bibliothèque ; sans effet si elles existent."""
    with saver() as checkpointer:
        checkpointer.setup()


def purge_orphans() -> None:
    """Efface les fils dont la conversation n'existe plus (espace supprimé ou expiré).

    Les tables de LangGraph ignorent nos suppressions en cascade, et contiennent les messages.
    """
    with db.connect() as conn:
        if conn.execute("SELECT to_regclass('checkpoints')").fetchone()[0] is None:
            return
        union = " UNION ".join(f"SELECT thread_id FROM {table}" for table in TABLES)
        orphans = [
            row[0] for row in conn.execute(
                f"SELECT thread_id FROM ({union}) t"
                " WHERE NOT EXISTS (SELECT 1 FROM conversations c WHERE c.thread_id = t.thread_id)"
            )
        ]
    if orphans:
        with saver() as checkpointer:
            for thread_id in orphans:
                checkpointer.delete_thread(thread_id)
