-- Coulisses : les extraits trouvés par chaque recherche, pour les montrer avec leurs sources.
ALTER TABLE tool_calls ADD COLUMN passages JSONB;

-- Plafonds par jour tous confondus (alertes envoyées, décisions « jouer le gérant »).
CREATE TABLE daily_counters (
  day   DATE NOT NULL,
  name  TEXT NOT NULL,
  n     INT NOT NULL,
  PRIMARY KEY (day, name)
);
