-- Questions about the household's letters (R19, Q17, third layer). A person asks in their own words; the worker answers
-- with the model, from facts and passages of the household's letters only, and every answer names its sources.
-- What a person asks can say what their letters are about: it stays in the household, is exported with it (R22),
-- and is deleted with it. It is never logged.

CREATE TABLE questions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  household_id uuid NOT NULL DEFAULT household(),
  user_id uuid,
  text text NOT NULL CHECK (length(text) BETWEEN 1 AND 300),
  language text NOT NULL CHECK (language IN ('de', 'en', 'ar')),  -- the language to answer in: the person's
  asked_at timestamptz NOT NULL DEFAULT now(),
  state text NOT NULL DEFAULT 'waiting' CHECK (state IN ('waiting', 'answered', 'failed')),
  answer jsonb,  -- what Helo found, with its sources; or {"error": ...}
  answered_at timestamptz,
  UNIQUE (household_id, id),
  FOREIGN KEY (household_id, user_id) REFERENCES users (household_id, id) ON DELETE SET NULL (user_id)
);
CREATE INDEX questions_newest ON questions (household_id, asked_at DESC);
ALTER TABLE questions ENABLE ROW LEVEL SECURITY;
CREATE POLICY own ON questions USING (household_id = household()) WITH CHECK (household_id = household());
COMMENT ON TABLE questions IS 'Questions a person asked about the letters, and the answers with their sources. Deleted with the household.';
GRANT SELECT, INSERT, UPDATE, DELETE ON questions TO helo_app;

-- A job works on a letter or answers a question, never both.
ALTER TABLE jobs ALTER COLUMN document_id DROP NOT NULL;
ALTER TABLE jobs ADD COLUMN question_id uuid;
ALTER TABLE jobs ADD CONSTRAINT jobs_question FOREIGN KEY (household_id, question_id) REFERENCES questions (household_id, id) ON DELETE CASCADE;
ALTER TABLE jobs ADD CONSTRAINT jobs_one_subject CHECK ((document_id IS NULL) <> (question_id IS NULL));
ALTER TABLE jobs DROP CONSTRAINT jobs_kind_check;
ALTER TABLE jobs ADD CONSTRAINT jobs_kind_check CHECK (kind IN ('read', 'detail', 'meaning', 'question'));
ALTER TABLE jobs ADD CONSTRAINT jobs_question_kind CHECK ((kind = 'question') = (question_id IS NOT NULL));
