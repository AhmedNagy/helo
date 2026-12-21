-- Search by meaning (R18, R19, Q17): passages of each letter's text with a vector from a local embedding model.
-- pgvector is not a trusted extension: `helo setup` creates it as the administrator before the migrations run.
-- Here it is only named, so that a database without it stops with a clear error instead of a missing type.

CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA helo;

CREATE TABLE passages (
  household_id uuid NOT NULL DEFAULT household(),
  document_id uuid NOT NULL,
  model text NOT NULL,          -- the embedding model and its version, such as bge-m3@5617a9f. Vectors of two models never meet
  number smallint NOT NULL,     -- order in the letter
  page smallint NOT NULL,       -- rule 6: where the passage stands
  start integer NOT NULL CHECK (start >= 0),  -- where it begins in the page's text
  text text NOT NULL,
  embedding vector NOT NULL,
  PRIMARY KEY (document_id, model, number),
  FOREIGN KEY (household_id, document_id) REFERENCES documents (household_id, id) ON DELETE CASCADE
);
-- No approximate index: a household has hundreds of letters, and an exact search over them is quick and finds every match.
CREATE INDEX passages_of_household ON passages (household_id, model);
ALTER TABLE passages ENABLE ROW LEVEL SECURITY;
CREATE POLICY own ON passages USING (household_id = household()) WITH CHECK (household_id = household());
COMMENT ON TABLE passages IS 'Parts of the page text with their vectors, for search by meaning. Made again when the pages or the model change.';
GRANT SELECT, INSERT, DELETE ON passages TO helo_app;

-- Vectors are made by the one worker, after a letter was read, or for letters read before a model was installed.
ALTER TABLE jobs DROP CONSTRAINT jobs_kind_check;
ALTER TABLE jobs ADD CONSTRAINT jobs_kind_check CHECK (kind IN ('read', 'detail', 'meaning'));
DROP INDEX jobs_once;
CREATE UNIQUE INDEX jobs_once ON jobs (document_id, kind, (CASE WHEN kind = 'detail' THEN languages[1] ELSE '' END))
  WHERE state = 'waiting';
