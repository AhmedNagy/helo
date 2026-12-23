"""Who may sign in: the first setup in the browser, and the sign-ins a household's manager looks after (R24, D82).

The first setup runs through one database function that works only while nobody has a password. Everything else stays
inside the manager's own household, like every other request (rule 9).
"""

from __future__ import annotations

import re
from uuid import UUID

import psycopg

from helo.db import Database

from . import store
from .auth import hash_password

LOGIN = re.compile(r"[a-z0-9][a-z0-9._@-]{0,253}")
MOST = 30  # as many sign-ins as people


def login_name(value) -> str:
    login = str(value or "").strip().lower()
    if not LOGIN.fullmatch(login):
        raise store.Refused("A sign-in name uses small letters, digits and . _ @ - only.", "login_letters")
    return login


def _language(value) -> str:
    if value not in store.LANGUAGES:
        raise store.Refused("Choose German, English or Arabic.", "app_language")
    return value


def _taken(login: str) -> store.Refused:
    return store.Refused(f"The sign-in name {login} is taken.", "login_taken", status=409, login=login)


# --- The first setup --------------------------------------------------------------------------------------------------

def setup_needed(db: Database) -> bool:
    with db.without_household() as conn:
        return conn.execute("SELECT setup_needed() AS needed").fetchone()["needed"]


def first_setup(db: Database, *, household, name, login, password, language) -> str:
    """The first household and the person who manages it. Returns the sign-in name as it was stored."""
    household = str(household or "").strip()
    if not 1 <= len(household) <= 120:
        raise store.Refused("Give the household a name.", "household_missing")
    name, login, language = store.person_name(name), login_name(login), _language(language)
    try:
        with db.without_household() as conn:
            conn.execute("SELECT first_household(%s, %s, %s, %s, %s)", [household, name, login, language, hash_password(str(password or ""))])
    except psycopg.errors.UniqueViolation:
        raise _taken(login) from None
    except psycopg.Error as e:
        if e.sqlstate == "HL001":
            raise store.Refused("Helo is already set up. Sign in instead.", "already_set_up", status=409) from None
        raise
    return login


# --- The sign-ins of one household. Only its managers get here --------------------------------------------------------

def sign_ins(conn: psycopg.Connection) -> list[dict]:
    return conn.execute("""SELECT id, login, name, person_id AS person, is_admin AS manages, disabled_at IS NOT NULL AS stopped,
                                  password_hash IS NOT NULL AS has_password FROM users ORDER BY created_at""").fetchall()


def add(conn: psycopg.Connection, by: UUID, *, person, login, password, language) -> dict:
    """Lets a person of the household sign in. They see its letters, and do not manage it."""
    row = conn.execute("SELECT id, name FROM people WHERE id = %s FOR UPDATE", [store.person_id(conn, person)]).fetchone()
    if not row:
        raise store.NotFound("This person is not part of the household.", "person_unknown")
    if conn.execute("SELECT 1 FROM users WHERE person_id = %s", [row["id"]]).fetchone():
        raise store.Refused("This person has a sign-in already.", "has_sign_in", status=409)
    if conn.execute("SELECT count(*) AS n FROM users").fetchone()["n"] >= MOST:
        raise store.Refused("A household can have at most 30 people.", "too_many_people")
    login, language = login_name(login), _language(language)
    try:
        added = conn.execute("""INSERT INTO users (person_id, login, name, language, explain_in, password_hash) VALUES (%s, %s, %s, %s, %s, %s)
                                RETURNING id, login""", [row["id"], login, row["name"], language, [language], hash_password(str(password or ""))]).fetchone()
    except psycopg.errors.UniqueViolation:
        raise _taken(login) from None
    store.log(conn, "user.add", user=by)
    return added


def _other(conn: psycopg.Connection, id, by: UUID) -> UUID:
    """A sign-in of this household that is not one's own: nobody locks themselves out, or skips their current password."""
    try:
        id = UUID(str(id))
    except ValueError:
        raise store.NotFound("This sign-in does not exist.", "sign_in_unknown") from None
    if id == by:
        raise store.Refused("This is your own sign-in.", "own_sign_in")
    if not conn.execute("SELECT 1 FROM users WHERE id = %s", [id]).fetchone():
        raise store.NotFound("This sign-in does not exist.", "sign_in_unknown")
    return id


def set_password(conn: psycopg.Connection, by: UUID, id, password) -> None:
    """For somebody who forgot theirs. Signs them out everywhere."""
    id = _other(conn, id, by)
    conn.execute("UPDATE users SET password_hash = %s WHERE id = %s", [hash_password(str(password or "")), id])
    conn.execute("DELETE FROM sessions WHERE user_id = %s", [id])
    store.log(conn, "user.password", user=by)


def stop(conn: psycopg.Connection, by: UUID, id, stopped: bool) -> None:
    """Stopping signs the person out everywhere. Their letters stay, and it can be allowed again."""
    id = _other(conn, id, by)
    conn.execute("UPDATE users SET disabled_at = CASE WHEN %s THEN coalesce(disabled_at, now()) END WHERE id = %s", [stopped, id])
    if stopped:
        conn.execute("DELETE FROM sessions WHERE user_id = %s", [id])
    store.log(conn, "user.stop" if stopped else "user.allow", user=by)
