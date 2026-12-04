-- Phase 4 : un seul tour actif par conversation, relance des tours en erreur, plafond quotidien.

-- Les tours restés « en cours » avant cette règle ne finiront plus.
UPDATE agent_runs SET statut = 'erreur', raison_arret = 'interrompu par un redémarrage', fin = now()
 WHERE statut = 'en_cours';
-- Index unique partiel : la base elle-même refuse un second tour actif sur la même conversation.
CREATE UNIQUE INDEX agent_runs_one_active ON agent_runs (conversation_id) WHERE statut = 'en_cours';

-- Pour relancer une reprise : quelle décision du gérant ce tour appliquait.
ALTER TABLE agent_runs ADD COLUMN approval_id BIGINT REFERENCES approvals(id) ON DELETE SET NULL;

-- Exécutions déclenchées par les prospects. Table à part : supprimer un espace ne rend pas de quota.
CREATE TABLE agent_daily_usage (
  day   DATE PRIMARY KEY,
  runs  INT NOT NULL
);
