"""Relances : quand un prospect ne répond plus, l'agent prépare un message court, toujours validé.

Une seule tentative par silence : abandonnée, rejetée ou en échec, elle n'est pas recréée tant
qu'aucun nouveau message n'a été échangé.
"""

import logging
from datetime import datetime, timezone

from app import config, db, llm
from app.agent import graph, profiles

log = logging.getLogger(__name__)

# %(now)s est un paramètre : les tests avancent l'horloge au lieu d'attendre des jours.
DUE = """
SELECT c.id, c.thread_id
FROM conversations c
JOIN collections col ON col.id = c.collection_id
LEFT JOIN agent_profiles a ON a.collection_id = c.collection_id
JOIN LATERAL (SELECT auteur, created_at FROM messages WHERE conversation_id = c.id
              ORDER BY id DESC LIMIT 1) m ON true
WHERE (col.is_demo OR col.expires_at > now())
  AND c.statut = 'repondue'
  AND c.relances_envoyees < coalesce(a.max_relances, %(max)s)
  AND m.auteur <> 'prospect'
  AND m.created_at <= %(now)s - make_interval(days => coalesce(a.delai_relance_jours, %(days)s))
  AND NOT EXISTS (SELECT 1 FROM approvals p WHERE p.conversation_id = c.id AND p.decision IS NULL)
  AND NOT EXISTS (SELECT 1 FROM agent_runs r WHERE r.conversation_id = c.id AND r.id <> %(own)s
                  AND (r.statut = 'en_cours' OR (r.declencheur = 'relance' AND r.debut >= m.created_at)))
  AND (%(only)s::int IS NULL OR c.id = %(only)s)
ORDER BY m.created_at, c.id
LIMIT %(limit)s
"""


class _Skip(Exception):
    """Annule la transaction : cette relance n'a plus lieu d'être, ou le quota du jour est atteint."""


def _due(conn, now: datetime, only: int | None = None, own: int = 0) -> list[tuple]:
    default = profiles.default("-")
    params = {"now": now, "only": only, "own": own, "limit": config.FOLLOWUP_BATCH,
              "max": default.max_relances, "days": default.delai_relance_jours}
    return conn.execute(DUE, params).fetchall()


def prepare(conversation_id: int, now: datetime) -> graph.Job | None:
    """Ouvre le tour de relance, après avoir revérifié sous transaction qu'elle est toujours due."""
    try:
        with db.connect() as conn:
            run_id = graph.open_run(conn, conversation_id, "relance")
            rows = _due(conn, now, only=conversation_id, own=run_id)
            if not rows or not graph.within_daily_cap(conn, config.AGENT_DAILY_RUNS):
                raise _Skip
    except (_Skip, graph.DecisionRefused):  # un message du prospect a pu arriver entre-temps
        return None
    return graph.Job(run_id, conversation_id, rows[0][1],
                     lambda: graph.turn_input(conversation_id, run_id, followup=True))


def run_due(now: datetime | None = None) -> int:
    """Un passage de la tâche périodique ; renvoie le nombre de relances lancées."""
    now = now or datetime.now(timezone.utc)
    with db.connect() as conn:
        candidates = _due(conn, now)
    launched = 0
    # ponytail: une par une, et peu par passage, pour ménager les quotas par minute.
    for conversation_id, _ in candidates:
        job = prepare(conversation_id, now)
        if job is None:
            continue
        launched += 1
        try:
            graph.execute(job)
        except Exception as exc:  # inscrit dans agent_runs : visible et relançable au back-office
            log.error("Relance du tour %d en échec : %s", job.run_id, llm.redact(f"{type(exc).__name__}: {exc}"))
    return launched
