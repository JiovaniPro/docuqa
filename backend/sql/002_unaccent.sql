-- Recherche plein texte insensible aux accents : on retire les accents AVANT la racinisation
-- française, à l'indexation comme à la recherche ("patisserie" retrouve "pâtisserie").
CREATE EXTENSION IF NOT EXISTS unaccent;

CREATE TEXT SEARCH CONFIGURATION french_unaccent (COPY = french);
ALTER TEXT SEARCH CONFIGURATION french_unaccent
  ALTER MAPPING FOR hword, hword_part, word WITH unaccent, french_stem;

-- La colonne tsv est calculée à partir de content : la recréer ne perd aucune donnée.
ALTER TABLE chunks DROP COLUMN tsv;  -- supprime aussi son index
ALTER TABLE chunks
  ADD COLUMN tsv tsvector GENERATED ALWAYS AS (to_tsvector('french_unaccent', content)) STORED;
CREATE INDEX chunks_tsv_idx ON chunks USING gin (tsv);
