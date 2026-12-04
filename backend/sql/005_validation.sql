-- Phase 3 : score calculé par le code, envoi unique par tour, propositions remplacées.

-- Seuil de quantité (ou de personnes) à partir duquel un prospect est « chaud ».
ALTER TABLE agent_profiles
  ADD COLUMN seuil_quantite_chaud INT NOT NULL DEFAULT 50 CHECK (seuil_quantite_chaud >= 1);

-- Critères factuels relevés par le modèle ; le score en est déduit par le code.
ALTER TABLE prospects ADD COLUMN criteres JSONB NOT NULL DEFAULT '{}';

-- Un tour envoie au plus un message : rejouer le nœud d'envoi après une panne ne double rien.
ALTER TABLE messages ADD COLUMN run_id BIGINT UNIQUE REFERENCES agent_runs(id) ON DELETE SET NULL;

-- « perime » : le prospect a écrit de nouveau avant la décision du gérant.
ALTER TABLE approvals DROP CONSTRAINT approvals_decision_check;
ALTER TABLE approvals ADD CONSTRAINT approvals_decision_check
  CHECK (decision IN ('approuve', 'modifie', 'rejete', 'perime'));
