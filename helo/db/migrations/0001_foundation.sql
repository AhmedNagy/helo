-- Phase 2 foundation (D47): households and everything that belongs to one.
--
-- Rule 9: every record belongs to a household, and every query is limited to one household.
-- The database keeps that rule itself, not only the application:
--   * Every table but households has household_id, and its default is the household named for the transaction.
--   * Row-level security lets a connection see and write only rows of that household. Without one it sees nothing.
--   * Links between records repeat household_id in the foreign key, so no record can point into another household.
--   * Helo connects as helo_app, which is no superuser and cannot bypass these policies (helo/db/__init__.py checks it).
--   * The few steps that must look across households, such as picking the next letter to read, are functions
--     owned by helo_owner that return as little as possible.
--
-- Rule 6 and R3: what Helo read and the original files are never changed. The grants below leave out UPDATE for them.

CREATE FUNCTION household() RETURNS uuid
  LANGUAGE sql STABLE PARALLEL SAFE
  AS $$ SELECT nullif(current_setting('helo.household', true), '')::uuid $$;
COMMENT ON FUNCTION household() IS 'The household this transaction works for. NULL, and so no rows, when none was named.';

CREATE TABLE households (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL CHECK (length(name) BETWEEN 1 AND 120),
  documents_added integer NOT NULL DEFAULT 0 CHECK (documents_added >= 0),  -- numbers its documents 1, 2, 3 and never reuses one
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE people (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  household_id uuid NOT NULL DEFAULT household() REFERENCES households ON DELETE CASCADE,
  name text NOT NULL CHECK (length(name) BETWEEN 1 AND 120),
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (household_id, id)
);
COMMENT ON TABLE people IS 'Who documents concern. Not everybody signs in: a child has letters too.';

CREATE TABLE users (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  household_id uuid NOT NULL DEFAULT household() REFERENCES households ON DELETE CASCADE,
  person_id uuid,
  login text NOT NULL UNIQUE CHECK (login = lower(login) AND length(login) BETWEEN 1 AND 254),
  name text NOT NULL CHECK (length(name) BETWEEN 1 AND 120),
  language text NOT NULL DEFAULT 'en' CHECK (language IN ('de', 'en', 'ar')),                 -- of the app's own words
  explain_in text[] NOT NULL DEFAULT '{en}' CHECK (explain_in <@ '{de,en,ar}' AND cardinality(explain_in) BETWEEN 1 AND 3),
  is_admin boolean NOT NULL DEFAULT false,
  password_hash text,  -- set in the login step (D50)
  created_at timestamptz NOT NULL DEFAULT now(),
  disabled_at timestamptz,
  UNIQUE (household_id, id),
  FOREIGN KEY (household_id, person_id) REFERENCES people (household_id, id) ON DELETE SET NULL (person_id)
);

CREATE TABLE documents (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  household_id uuid NOT NULL DEFAULT household() REFERENCES households ON DELETE CASCADE,
  number integer NOT NULL,  -- set by number_document()
  title text NOT NULL DEFAULT '' CHECK (length(title) <= 120),
  language text NOT NULL CHECK (language IN ('de', 'en', 'ar')),  -- of the document, as the person said
  arrival_date date,  -- R5. Unknown is allowed: Helo then shows the earliest possible date (rule 5)
  served_date date,   -- the date written on the envelope of a formal delivery (Zustellung)
  concerns uuid,
  added_by uuid,
  added_at timestamptz NOT NULL DEFAULT now(),
  fingerprint text NOT NULL CHECK (fingerprint ~ '^[0-9a-f]{64}$'),  -- of the files together, to notice the same letter twice
  done_at timestamptz,
  invented boolean NOT NULL DEFAULT false,  -- invented letters may go to outside models; real ones never (rule 2)
  redacted boolean NOT NULL DEFAULT false,
  UNIQUE (household_id, id),
  UNIQUE (household_id, number),
  UNIQUE (household_id, fingerprint),
  FOREIGN KEY (household_id, concerns) REFERENCES people (household_id, id) ON DELETE SET NULL (concerns),
  FOREIGN KEY (household_id, added_by) REFERENCES users (household_id, id) ON DELETE SET NULL (added_by)
);

CREATE FUNCTION number_document() RETURNS trigger
  LANGUAGE plpgsql
  AS $$
BEGIN
  -- The row lock on the household makes two documents added at once get different numbers.
  UPDATE households SET documents_added = documents_added + 1 WHERE id = NEW.household_id
    RETURNING documents_added INTO NEW.number;
  IF NEW.number IS NULL THEN
    RAISE EXCEPTION 'unknown household' USING ERRCODE = 'foreign_key_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER number_document BEFORE INSERT ON documents FOR EACH ROW EXECUTE FUNCTION number_document();

CREATE TABLE document_files (
  household_id uuid NOT NULL DEFAULT household(),
  document_id uuid NOT NULL,
  position smallint NOT NULL CHECK (position BETWEEN 1 AND 100),  -- several photos make one document, in order (R2)
  kind text NOT NULL CHECK (kind IN ('.pdf', '.jpg', '.png', '.heic', '.tif')),  -- judged by content, not by name
  name text NOT NULL DEFAULT '' CHECK (length(name) <= 255),
  size integer NOT NULL CHECK (size BETWEEN 1 AND 41943040),
  sha256 text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
  content bytea NOT NULL,
  PRIMARY KEY (document_id, position),
  FOREIGN KEY (household_id, document_id) REFERENCES documents (household_id, id) ON DELETE CASCADE
);
ALTER TABLE document_files ALTER COLUMN content SET STORAGE EXTERNAL;  -- PDFs and photos are compressed already
COMMENT ON TABLE document_files IS 'The originals, unchanged (R3). In the database, so that one backup, one export and one deletion cover them (D52).';

CREATE TABLE readings (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  household_id uuid NOT NULL DEFAULT household(),
  document_id uuid NOT NULL,
  reader text NOT NULL,
  reader_name text NOT NULL,
  reader_version text NOT NULL,
  local boolean NOT NULL,
  pipeline text NOT NULL,
  prompt text NOT NULL,
  read_at timestamptz NOT NULL,
  seconds real,
  arrival_date date,  -- what Helo was told when it read
  served_date date,
  error text,
  result jsonb NOT NULL,  -- the whole result of read_document, sources included (rule 6)
  UNIQUE (household_id, id),
  FOREIGN KEY (household_id, document_id) REFERENCES documents (household_id, id) ON DELETE CASCADE
);
CREATE INDEX readings_newest ON readings (document_id, read_at DESC);
COMMENT ON TABLE readings IS 'What Helo read. Never changed: a person''s answers are kept beside it (R21).';

CREATE TABLE detailed_explanations (
  household_id uuid NOT NULL DEFAULT household(),
  reading_id uuid NOT NULL,
  language text NOT NULL CHECK (language IN ('de', 'en', 'ar')),
  written_at timestamptz NOT NULL DEFAULT now(),
  detail jsonb NOT NULL,  -- or {"error": ...} when writing it failed
  PRIMARY KEY (reading_id, language),
  FOREIGN KEY (household_id, reading_id) REFERENCES readings (household_id, id) ON DELETE CASCADE
);

-- Facts and deadlines repeat parts of readings.result as rows, so that lists, search and the calendar need no JSON.
CREATE TABLE facts (
  household_id uuid NOT NULL DEFAULT household(),
  reading_id uuid NOT NULL,
  document_id uuid NOT NULL,
  number smallint NOT NULL,  -- the fact's id in the reading
  kind text NOT NULL,
  value text,
  detail text NOT NULL DEFAULT '',
  page smallint,
  source_text text NOT NULL DEFAULT '',
  certain boolean NOT NULL,
  found_by text NOT NULL,
  PRIMARY KEY (reading_id, number),
  FOREIGN KEY (household_id, reading_id) REFERENCES readings (household_id, id) ON DELETE CASCADE,
  FOREIGN KEY (household_id, document_id) REFERENCES documents (household_id, id) ON DELETE CASCADE
);

CREATE TABLE deadlines (
  household_id uuid NOT NULL DEFAULT household(),
  reading_id uuid NOT NULL,
  document_id uuid NOT NULL,
  number smallint NOT NULL,  -- order in the reading
  key text NOT NULL,  -- action:date as Helo read it. A person's answer refers to it, so it survives reading again
  action text NOT NULL,
  date date,  -- NULL: Helo could not tell the date
  certain boolean NOT NULL,
  critical boolean NOT NULL,
  rule text,
  PRIMARY KEY (reading_id, number),
  FOREIGN KEY (household_id, reading_id) REFERENCES readings (household_id, id) ON DELETE CASCADE,
  FOREIGN KEY (household_id, document_id) REFERENCES documents (household_id, id) ON DELETE CASCADE
);
CREATE INDEX deadlines_by_date ON deadlines (household_id, date);

CREATE TABLE pages (
  household_id uuid NOT NULL DEFAULT household(),
  document_id uuid NOT NULL,
  number smallint NOT NULL CHECK (number >= 1),
  width integer NOT NULL,
  height integer NOT NULL,
  text_from text NOT NULL CHECK (text_from IN ('file', 'image')),
  text text NOT NULL,
  PRIMARY KEY (document_id, number),
  FOREIGN KEY (household_id, document_id) REFERENCES documents (household_id, id) ON DELETE CASCADE
);
COMMENT ON TABLE pages IS 'The text of each page, for search. The pictures are a cache on disk, made again from the originals when missing.';

CREATE TABLE answers (
  household_id uuid NOT NULL DEFAULT household(),
  document_id uuid NOT NULL,
  key text NOT NULL,  -- the deadline Helo showed (deadlines.key)
  date date NOT NULL,  -- the date that counts, as the person said (R13)
  user_id uuid,
  at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (document_id, key),
  FOREIGN KEY (household_id, document_id) REFERENCES documents (household_id, id) ON DELETE CASCADE,
  FOREIGN KEY (household_id, user_id) REFERENCES users (household_id, id) ON DELETE SET NULL (user_id)
);
COMMENT ON TABLE answers IS 'Dates a person confirmed or corrected. Helo''s own date stays in its reading.';

CREATE TABLE changes (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  household_id uuid NOT NULL DEFAULT household(),
  document_id uuid NOT NULL,
  field text NOT NULL CHECK (field IN ('title', 'arrival_date', 'served_date', 'done', 'answer')),
  key text NOT NULL DEFAULT '',  -- for an answer: which deadline
  old_value text,
  new_value text,
  user_id uuid,
  at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (household_id, document_id) REFERENCES documents (household_id, id) ON DELETE CASCADE,
  FOREIGN KEY (household_id, user_id) REFERENCES users (household_id, id) ON DELETE SET NULL (user_id)
);
CREATE INDEX changes_of_document ON changes (document_id, at);
COMMENT ON TABLE changes IS 'Every change a person made to a document, with the value before it (R21). Only ever added to.';

CREATE TABLE jobs (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  household_id uuid NOT NULL DEFAULT household(),
  document_id uuid NOT NULL,
  kind text NOT NULL CHECK (kind IN ('read', 'detail')),
  reader text NOT NULL,
  languages text[] NOT NULL CHECK (languages <@ '{de,en,ar}' AND cardinality(languages) BETWEEN 1 AND 3),
  state text NOT NULL DEFAULT 'waiting' CHECK (state IN ('waiting', 'running', 'done', 'failed', 'cancelled')),
  step text NOT NULL DEFAULT '',   -- what Helo is doing, never what the letter says
  error text,                      -- safe to show: never quotes the letter
  attempts smallint NOT NULL DEFAULT 0,
  requested_by uuid,
  created_at timestamptz NOT NULL DEFAULT now(),
  started_at timestamptz,
  heartbeat_at timestamptz,
  finished_at timestamptz,
  FOREIGN KEY (household_id, document_id) REFERENCES documents (household_id, id) ON DELETE CASCADE,
  FOREIGN KEY (household_id, requested_by) REFERENCES users (household_id, id) ON DELETE SET NULL (requested_by)
);
-- One waiting reading, and one waiting detailed explanation per language, for each document. Another may wait while one
-- runs: a date changed during a reading must lead to a reading with the new date.
CREATE UNIQUE INDEX jobs_once ON jobs (document_id, kind, (CASE WHEN kind = 'detail' THEN languages[1] ELSE '' END))
  WHERE state = 'waiting';
CREATE INDEX jobs_waiting ON jobs (created_at, id) WHERE state = 'waiting';
COMMENT ON TABLE jobs IS 'Slow work in order: a local model reads one letter at a time (R28).';

CREATE TABLE access_log (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  household_id uuid NOT NULL DEFAULT household() REFERENCES households ON DELETE CASCADE,
  at timestamptz NOT NULL DEFAULT now(),
  user_id uuid,      -- no foreign keys: the log outlives what it names
  document_id uuid,
  action text NOT NULL CHECK (action ~ '^[a-z]+(\.[a-z]+)*$'),
  client text CHECK (length(client) <= 64)
);
CREATE INDEX access_log_of_household ON access_log (household_id, at DESC);
COMMENT ON TABLE access_log IS 'Who opened or changed what, and when. Never what a document says. Only ever added to.';

-- --- Each household sees itself only -------------------------------------------------------------------

ALTER TABLE households ENABLE ROW LEVEL SECURITY;
CREATE POLICY own ON households USING (id = household()) WITH CHECK (id = household());

DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['people', 'users', 'documents', 'document_files', 'readings', 'detailed_explanations', 'facts',
                           'deadlines', 'pages', 'answers', 'changes', 'jobs', 'access_log'] LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('CREATE POLICY own ON %I USING (household_id = household()) WITH CHECK (household_id = household())', t);
  END LOOP;
END $$;

-- --- Across households: only through these functions ------------------------------------------------------

CREATE FUNCTION claim_job() RETURNS TABLE (job bigint, household uuid)
  LANGUAGE sql SECURITY DEFINER SET search_path = helo, pg_temp
  AS $$
  UPDATE jobs SET state = 'running', started_at = now(), heartbeat_at = now(), attempts = attempts + 1, step = ''
   WHERE id = (SELECT id FROM jobs WHERE state = 'waiting' ORDER BY created_at, id LIMIT 1 FOR UPDATE SKIP LOCKED)
  RETURNING id, household_id
$$;
COMMENT ON FUNCTION claim_job() IS 'Takes the oldest waiting job of any household. Returns only its number and household.';

CREATE FUNCTION recover_jobs(quiet interval) RETURNS integer
  LANGUAGE sql SECURITY DEFINER SET search_path = helo, pg_temp
  AS $$
  WITH moved AS (
    UPDATE jobs SET state = CASE WHEN attempts >= 3 THEN 'failed' ELSE 'waiting' END,
                    error = CASE WHEN attempts >= 3 THEN 'Helo stopped three times while working on this letter.' END,
                    finished_at = CASE WHEN attempts >= 3 THEN now() END,
                    step = ''
     WHERE state = 'running' AND heartbeat_at < now() - quiet
    RETURNING 1)
  SELECT count(*)::integer FROM moved
$$;
COMMENT ON FUNCTION recover_jobs(interval) IS 'Puts back jobs whose worker stopped without finishing. A job that stopped Helo three times fails.';

-- --- What Helo itself may do ---------------------------------------------------------------------------------

GRANT USAGE ON SCHEMA helo TO helo_app;
GRANT EXECUTE ON FUNCTION household() TO helo_app;
REVOKE ALL ON FUNCTION claim_job(), recover_jobs(interval) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION claim_job(), recover_jobs(interval) TO helo_app;

GRANT SELECT, DELETE ON households TO helo_app;
GRANT UPDATE (name, documents_added) ON households TO helo_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON people, users, documents, pages, answers, detailed_explanations TO helo_app;
GRANT SELECT, INSERT, DELETE ON document_files, readings, facts, deadlines TO helo_app;  -- never changed (R3, rule 6)
GRANT SELECT, INSERT ON changes, access_log TO helo_app;                                -- only ever added to
GRANT SELECT, INSERT, UPDATE ON jobs TO helo_app;
