-- Phase 6 : relances.

-- Une validation de relance se reconnaît, y compris après un rejet et une nouvelle proposition.
ALTER TABLE approvals ADD COLUMN relance BOOLEAN NOT NULL DEFAULT false;

-- « abandonne » : le gérant décide de ne pas relancer. Rien ne part.
ALTER TABLE approvals DROP CONSTRAINT approvals_decision_check;
ALTER TABLE approvals ADD CONSTRAINT approvals_decision_check
  CHECK (decision IN ('approuve', 'modifie', 'rejete', 'perime', 'abandonne'));
