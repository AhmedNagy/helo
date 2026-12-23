-- The first household can be made in the browser. Helo's own role still cannot create households: it may only call
-- first_household(), which works while nobody has a password and never again after that.

CREATE FUNCTION setup_needed() RETURNS boolean
  LANGUAGE sql STABLE SECURITY DEFINER SET search_path = helo, pg_temp
  AS $$ SELECT NOT EXISTS (SELECT 1 FROM users WHERE password_hash IS NOT NULL) $$;
COMMENT ON FUNCTION setup_needed() IS 'Whether nobody can sign in yet. Says nothing else about any household.';

CREATE FUNCTION first_household(household_name text, person_name text, wanted_login text, person_language text, hash text) RETURNS uuid
  LANGUAGE plpgsql SECURITY DEFINER SET search_path = helo, pg_temp
  AS $$
DECLARE home uuid; person uuid;
BEGIN
  LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE;  -- two setups at the same time: the second one sees the first
  IF NOT setup_needed() THEN
    RAISE EXCEPTION 'Helo is already set up' USING ERRCODE = 'HL001';
  END IF;
  IF hash IS NULL OR hash NOT LIKE '$argon2id$%' THEN
    RAISE EXCEPTION 'A password hash is needed' USING ERRCODE = 'HL002';
  END IF;
  INSERT INTO households (name) VALUES (household_name) RETURNING id INTO home;
  INSERT INTO people (household_id, name) VALUES (home, person_name) RETURNING id INTO person;
  INSERT INTO users (household_id, person_id, login, name, language, explain_in, is_admin, password_hash)
    VALUES (home, person, wanted_login, person_name, person_language, ARRAY[person_language], true, hash);
  RETURN home;
END $$;
COMMENT ON FUNCTION first_household(text, text, text, text, text) IS 'The first household with the person who manages it. Refused as soon as anybody has a password.';

REVOKE ALL ON FUNCTION setup_needed(), first_household(text, text, text, text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION setup_needed(), first_household(text, text, text, text, text) TO helo_app;
