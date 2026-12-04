"""Trace de l'agent : une ligne agent_runs par tour, une ligne tool_calls par appel d'outil."""

from psycopg.types.json import Jsonb

from app import db

SUMMARY_CHARS = 300


def start_run(conversation_id: int, trigger: str) -> int:
    with db.connect() as conn:
        return conn.execute(
            "INSERT INTO agent_runs (conversation_id, declencheur) VALUES (%s, %s) RETURNING id",
            (conversation_id, trigger),
        ).fetchone()[0]


def log_tool(run_id: int, name: str, arguments: dict, result: str, duration_ms: int, error: bool) -> None:
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO tool_calls (run_id, ordre, outil, arguments, resultat_resume, duree_ms, erreur)"
            " SELECT %(run)s, coalesce(max(ordre), 0) + 1, %(name)s, %(args)s, %(result)s, %(ms)s, %(error)s"
            " FROM tool_calls WHERE run_id = %(run)s",
            {
                "run": run_id,
                "name": name,
                "args": Jsonb(arguments),
                "result": None if error else result[:SUMMARY_CHARS],
                "ms": duration_ms,
                "error": result[:SUMMARY_CHARS] if error else None,
            },
        )


def finish_run(run_id: int, status: str, steps: int, reason: str, models: list) -> None:
    """models : (fournisseur, modèle) de chaque appel réussi, dans l'ordre."""
    with db.connect() as conn:
        conn.execute(
            "UPDATE agent_runs SET fin = now(), statut = %s, nb_etapes = %s, raison_arret = %s,"
            " modele_principal = %s, bascule_groq = %s WHERE id = %s",
            (
                status,
                steps,
                reason[:SUMMARY_CHARS],
                models[0][1] if models else None,
                any(provider == "groq" for provider, _ in models),
                run_id,
            ),
        )
