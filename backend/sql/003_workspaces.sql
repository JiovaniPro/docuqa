-- Espaces personnels : une collection est soit une démo (publique, en lecture seule), soit un espace
-- privé protégé par un jeton et supprimé à expiration. Aucune donnée existante n'est modifiée,
-- hormis le marquage en démo des collections déjà présentes.
ALTER TABLE collections
  ADD COLUMN is_demo    BOOLEAN NOT NULL DEFAULT false,
  ADD COLUMN token_hash TEXT,           -- empreinte SHA-256 du jeton ; le jeton n'est jamais stocké
  ADD COLUMN expires_at TIMESTAMPTZ;    -- NULL pour les démos
-- (created_at existe depuis 001_init.sql)
UPDATE collections SET is_demo = true;

-- Nombre de passages réservés sur le quota pour ce document (espaces privés).
ALTER TABLE documents ADD COLUMN chunk_count INT NOT NULL DEFAULT 0;

-- Créations d'espaces des dernières 24 h. L'adresse IP n'est conservée que sous forme d'empreinte.
CREATE TABLE workspace_creations (
  ip_hash    TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX workspace_creations_ip_idx ON workspace_creations (ip_hash, created_at);

-- Passages envoyés à l'API d'embeddings par les espaces privés, par jour. La table survit à la
-- suppression d'un espace : supprimer puis recréer ne rend pas de quota.
CREATE TABLE daily_usage (
  day    DATE PRIMARY KEY,
  chunks INT NOT NULL
);
