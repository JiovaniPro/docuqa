CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE collections (
  id          SERIAL PRIMARY KEY,
  slug        TEXT UNIQUE NOT NULL,
  name        TEXT NOT NULL,
  created_at  TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE documents (
  id             SERIAL PRIMARY KEY,
  collection_id  INT NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
  filename       TEXT NOT NULL,
  sha256         TEXT NOT NULL,
  status         TEXT NOT NULL DEFAULT 'processing',  -- processing | ready | error
  error          TEXT,
  pages          INT,
  created_at     TIMESTAMPTZ DEFAULT now(),
  UNIQUE (collection_id, sha256)                       -- anti-doublon par collection
);

CREATE TABLE chunks (
  id           BIGSERIAL PRIMARY KEY,
  document_id  INT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  page         INT,
  position     INT NOT NULL,
  content      TEXT NOT NULL,
  -- Embedding : le sens du chunk encodé en 768 nombres ; deux textes proches ont des vecteurs proches.
  embedding    vector(768) NOT NULL,
  -- Version "plein texte" du chunk (mots racinisés en français), recalculée automatiquement par Postgres.
  tsv          tsvector GENERATED ALWAYS AS (to_tsvector('french', content)) STORED
);
-- HNSW : index de graphe pour trouver les plus proches voisins sans comparer à tous les vecteurs.
CREATE INDEX chunks_embedding_idx ON chunks USING hnsw (embedding vector_cosine_ops);
-- GIN : index inversé (mot -> lignes) pour la recherche plein texte.
CREATE INDEX chunks_tsv_idx ON chunks USING gin (tsv);

CREATE TABLE llm_calls (
  id             BIGSERIAL PRIMARY KEY,
  created_at     TIMESTAMPTZ DEFAULT now(),
  project        TEXT NOT NULL DEFAULT 'docuqa',
  operation      TEXT NOT NULL,          -- embed_docs | embed_query | rewrite | answer | judge
  provider       TEXT NOT NULL,          -- gemini | groq
  model          TEXT NOT NULL,
  input_tokens   INT,
  output_tokens  INT,
  latency_ms     INT,
  success        BOOLEAN NOT NULL,
  error          TEXT
);
