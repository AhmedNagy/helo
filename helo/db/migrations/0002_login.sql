-- Login (D50, R24): sessions, and the two lookups that happen before Helo knows the household.
-- Sessions are kept apart by household like every other record. The token itself is never stored, only its SHA-256.

CREATE TABLE sessions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  household_id uuid NOT NULL DEFAULT household(),
  user_id uuid NOT NULL,
  token_hash text NOT NULL UNIQUE CHECK (token_hash ~ '^[0-9a-f]{64}$'),
  device text NOT NULL DEFAULT '' CHECK (length(device) <= 120),  -- such as "iPhone, Safari", so a person recognises it
  created_at timestamptz NOT NULL DEFAULT now(),
  last_seen_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL,
  FOREIGN KEY (household_id, user_id) REFERENCES users (household_id, id) ON DELETE CASCADE
);
CREATE INDEX sessions_of_user ON sessions (user_id);
ALTER TABLE sessions ENABLE ROW LEVEL SECURITY;
CREATE POLICY own ON sessions USING (household_id = household()) WITH CHECK (household_id = household());
COMMENT ON TABLE sessions IS 'Signed-in devices. Unused for 90 days, or a year old: signed out.';

CREATE FUNCTION sign_in_lookup(wanted text) RETURNS TABLE (user_id uuid, household uuid, password_hash text)
  LANGUAGE sql STABLE SECURITY DEFINER SET search_path = helo, pg_temp
  AS $$
  SELECT id, household_id, password_hash FROM users
   WHERE login = lower(wanted) AND disabled_at IS NULL AND password_hash IS NOT NULL
$$;
COMMENT ON FUNCTION sign_in_lookup(text) IS 'For signing in: the one person with this sign-in name, and nothing about anybody else.';

CREATE FUNCTION session_of(hash text) RETURNS TABLE (session uuid, user_id uuid, household uuid)
  LANGUAGE plpgsql SECURITY DEFINER SET search_path = helo, pg_temp
  AS $$
DECLARE found sessions;
BEGIN
  SELECT s.* INTO found FROM sessions s JOIN users u ON u.id = s.user_id
   WHERE s.token_hash = hash AND s.expires_at > now() AND u.disabled_at IS NULL;
  IF found.id IS NULL THEN
    RETURN;
  END IF;
  IF found.last_seen_at < now() - interval '5 minutes' THEN  -- not a write for every request
    UPDATE sessions SET last_seen_at = now(), expires_at = least(now() + interval '90 days', created_at + interval '365 days')
     WHERE id = found.id;
  END IF;
  RETURN QUERY SELECT found.id, found.user_id, found.household_id;
END $$;
COMMENT ON FUNCTION session_of(text) IS 'Who a session belongs to. Unused for 90 days, or a year old, it no longer counts.';

REVOKE ALL ON FUNCTION sign_in_lookup(text), session_of(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION sign_in_lookup(text), session_of(text) TO helo_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON sessions TO helo_app;
