-- Agent commercial (brique 2). Uniquement des ajouts : aucune table existante n'est modifiée, hormis
-- la colonne facultative llm_calls.run_id. Les tables du checkpointer LangGraph seront créées par la
-- bibliothèque (phase 3).
-- ON DELETE CASCADE partout : supprimer ou laisser expirer un espace efface aussi ses prospects.

CREATE TABLE agent_profiles (
  collection_id       INT PRIMARY KEY REFERENCES collections(id) ON DELETE CASCADE,
  nom                 TEXT NOT NULL,
  signature           TEXT NOT NULL DEFAULT '',
  ton                 TEXT NOT NULL DEFAULT 'vous' CHECK (ton IN ('vous', 'tu')),
  grille              TEXT NOT NULL DEFAULT '',           -- un critère par ligne
  sujets_sensibles    TEXT[] NOT NULL DEFAULT '{}',       -- en plus des règles de la politique
  delai_relance_jours INT NOT NULL DEFAULT 3 CHECK (delai_relance_jours BETWEEN 1 AND 30),
  max_relances        INT NOT NULL DEFAULT 1 CHECK (max_relances BETWEEN 0 AND 5),
  mode_envoi          TEXT NOT NULL DEFAULT 'validation_toujours'
                      CHECK (mode_envoi IN ('validation_toujours', 'auto_si_sur'))
);

CREATE TABLE prospects (
  id                   SERIAL PRIMARY KEY,
  collection_id        INT NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
  -- Tout est facultatif : NULL veut dire « le prospect ne l'a pas dit ».
  nom                  TEXT,
  email                TEXT,
  entreprise           TEXT,
  besoin               TEXT,
  quantite             INT CHECK (quantite > 0),
  date_souhaitee       TEXT,  -- telle qu'écrite (« le 15 mars ») : convertir obligerait à deviner l'année
  lieu                 TEXT,
  budget               TEXT,
  score                TEXT CHECK (score IN ('chaud', 'tiede', 'froid')),
  justification_score  TEXT,
  statut               TEXT NOT NULL DEFAULT 'nouveau',
  created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (id, collection_id)  -- cible de la clé composée de conversations
);
CREATE INDEX prospects_collection_idx ON prospects (collection_id);

CREATE TABLE conversations (
  id                          SERIAL PRIMARY KEY,
  prospect_id                 INT NOT NULL,
  collection_id               INT NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
  thread_id                   TEXT NOT NULL UNIQUE,  -- identifiant du fil chez LangGraph
  token_hash                  TEXT NOT NULL,         -- empreinte du jeton du prospect, comme les espaces
  statut                      TEXT NOT NULL DEFAULT 'ouverte',
  derniere_activite_prospect  TIMESTAMPTZ NOT NULL DEFAULT now(),
  relances_envoyees           INT NOT NULL DEFAULT 0,
  -- Clé composée : la base elle-même interdit de rattacher un prospect d'une entreprise à une autre.
  FOREIGN KEY (prospect_id, collection_id) REFERENCES prospects (id, collection_id) ON DELETE CASCADE
);
CREATE INDEX conversations_prospect_idx ON conversations (prospect_id);
CREATE INDEX conversations_collection_idx ON conversations (collection_id);

CREATE TABLE messages (
  id               BIGSERIAL PRIMARY KEY,
  conversation_id  INT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
  auteur           TEXT NOT NULL CHECK (auteur IN ('prospect', 'agent', 'gerant')),
  texte            TEXT NOT NULL,
  citations        JSONB NOT NULL DEFAULT '[]',
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX messages_conversation_idx ON messages (conversation_id);

CREATE TABLE agent_runs (
  id                BIGSERIAL PRIMARY KEY,
  conversation_id   INT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
  declencheur       TEXT NOT NULL CHECK (declencheur IN ('message', 'relance', 'reprise')),
  debut             TIMESTAMPTZ NOT NULL DEFAULT now(),
  fin               TIMESTAMPTZ,
  statut            TEXT NOT NULL DEFAULT 'en_cours',
  nb_etapes         INT NOT NULL DEFAULT 0,
  raison_arret      TEXT,
  modele_principal  TEXT,
  bascule_groq      BOOLEAN NOT NULL DEFAULT false
);
CREATE INDEX agent_runs_conversation_idx ON agent_runs (conversation_id);

CREATE TABLE tool_calls (
  id             BIGSERIAL PRIMARY KEY,
  run_id         BIGINT NOT NULL REFERENCES agent_runs(id) ON DELETE CASCADE,
  ordre          INT NOT NULL,
  outil          TEXT NOT NULL,
  arguments      JSONB NOT NULL DEFAULT '{}',
  resultat_resume TEXT,
  duree_ms       INT,
  erreur         TEXT
);
CREATE INDEX tool_calls_run_idx ON tool_calls (run_id);

CREATE TABLE approvals (
  id               BIGSERIAL PRIMARY KEY,
  conversation_id  INT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
  run_id           BIGINT REFERENCES agent_runs(id) ON DELETE CASCADE,
  raison           TEXT NOT NULL,
  reponse_proposee TEXT NOT NULL,
  citations        JSONB NOT NULL DEFAULT '[]',
  decision         TEXT CHECK (decision IN ('approuve', 'modifie', 'rejete')),  -- NULL = en attente
  texte_final      TEXT,
  consigne         TEXT,
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  decided_at       TIMESTAMPTZ
);
CREATE INDEX approvals_conversation_idx ON approvals (conversation_id);
CREATE INDEX approvals_pending_idx ON approvals (created_at) WHERE decision IS NULL;

-- Ce qui AURAIT été envoyé par e-mail. Aucun envoi réel.
CREATE TABLE outbox (
  id               BIGSERIAL PRIMARY KEY,
  conversation_id  INT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
  destinataire     TEXT NOT NULL,
  sujet            TEXT NOT NULL,
  corps            TEXT NOT NULL,
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX outbox_conversation_idx ON outbox (conversation_id);

-- Rattache un appel de modèle à un tour d'agent (préparation de la supervision, brique 3).
-- SET NULL : le journal survit à la suppression d'un espace, sans lien vers ses données.
ALTER TABLE llm_calls ADD COLUMN run_id BIGINT REFERENCES agent_runs(id) ON DELETE SET NULL;
CREATE INDEX llm_calls_run_idx ON llm_calls (run_id) WHERE run_id IS NOT NULL;
