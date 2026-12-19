-- Calendar reminders (D49, R15-R17): each person can subscribe their own calendar app to the household's deadlines.
-- A calendar app cannot sign in, so it fetches a long secret address. Only the address's SHA-256 is kept, as for sessions.

CREATE TABLE calendars (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  household_id uuid NOT NULL DEFAULT household(),
  user_id uuid NOT NULL,
  name text NOT NULL CHECK (length(name) BETWEEN 1 AND 80),  -- such as "Sam's iPhone", so the person recognises it
  person_id uuid,  -- only this person's letters and those for the whole household; NULL: every letter
  token_hash text NOT NULL UNIQUE CHECK (token_hash ~ '^[0-9a-f]{64}$'),
  created_at timestamptz NOT NULL DEFAULT now(),
  last_fetched_at timestamptz,  -- R17: when the calendar app last took its dates
  FOREIGN KEY (household_id, user_id) REFERENCES users (household_id, id) ON DELETE CASCADE,
  FOREIGN KEY (household_id, person_id) REFERENCES people (household_id, id) ON DELETE CASCADE
);
CREATE INDEX calendars_of_household ON calendars (household_id);
ALTER TABLE calendars ENABLE ROW LEVEL SECURITY;
CREATE POLICY own ON calendars USING (household_id = household()) WITH CHECK (household_id = household());
COMMENT ON TABLE calendars IS 'Calendar subscriptions. A calendar of a person who can no longer sign in stops working.';

CREATE FUNCTION calendar_of(hash text) RETURNS TABLE (calendar uuid, household uuid, person uuid)
  LANGUAGE plpgsql SECURITY DEFINER SET search_path = helo, pg_temp
  AS $$
DECLARE found calendars;
BEGIN
  SELECT c.* INTO found FROM calendars c JOIN users u ON u.id = c.user_id
   WHERE c.token_hash = hash AND u.disabled_at IS NULL;
  IF found.id IS NULL THEN
    RETURN;
  END IF;
  UPDATE calendars SET last_fetched_at = now() WHERE id = found.id;
  RETURN QUERY SELECT found.id, found.household_id, found.person_id;
END $$;
COMMENT ON FUNCTION calendar_of(text) IS 'Which calendar a secret address belongs to, and that it was fetched now. Nothing else.';

REVOKE ALL ON FUNCTION calendar_of(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION calendar_of(text) TO helo_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON calendars TO helo_app;
