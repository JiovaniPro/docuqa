"""Trace de l'agent : une ligne agent_runs par tour, une ligne tool_calls par appel d'outil."""

from psycopg.types.json import Jsonb

from app import db

SUMMARY_CHARS = 300


def start_run(conversation_id: int, trigger: str, conn=None, approval_id: int | None = None) -> int:
    """Ouvre un tour. La base refuse un second tour « en cours » sur la même conversation."""
    sql = "INSERT INTO agent_runs (conversation_id, declencheur, approval_id) VALUES (%s, %s, %s) RETURNING id"
    params = (conversation_id, trigger, approval_id)
    if conn is not None:
        return conn.execute(sql, params).fetchone()[0]
    with db.connect() as own:
        return own.execute(sql, params).fetchone()[0]


def log_tool(run_id: int, name: str, arguments: dict, result: str, duration_ms: int, error: bool,
             passages: list[dict] | None = None) -> None:
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO tool_calls (run_id, ordre, outil, arguments, resultat_resume, duree_ms, erreur, passages)"
            " SELECT %(run)s, coalesce(max(ordre), 0) + 1, %(name)s, %(args)s, %(result)s, %(ms)s, %(error)s,"
            " %(passages)s"
            " FROM tool_calls WHERE run_id = %(run)s",
            {
                "run": run_id,
                "name": name,
                "args": Jsonb(arguments),
                "result": None if error else result[:SUMMARY_CHARS],
                "ms": duration_ms,
                "error": result[:SUMMARY_CHARS] if error else None,
                "passages": None if passages is None else Jsonb(passages),
            },
        )


def finish_run(run_id: int, status: str, steps: int, reason: str, models: list) -> None:
    """models : (fournisseur, modèle) de chaque appel réussi, dans l'ordre."""
    with db.connect() as conn:
        if status == "erreur":  # la conversation le montre au gérant, qui pourra relancer
            conn.execute(
                "UPDATE conversations SET statut = 'erreur'"
                " WHERE id = (SELECT conversation_id FROM agent_runs WHERE id = %s)",
                (run_id,),
            )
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
