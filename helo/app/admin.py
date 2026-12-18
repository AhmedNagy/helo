"""Households and their users, run from the command line with the admin connection. The app itself cannot create households."""

from __future__ import annotations

import re
from uuid import UUID

import psycopg
from psycopg.rows import dict_row

from helo.db import OWNER, DatabaseError, admin_url

_LOGIN = re.compile(r"[a-z0-9][a-z0-9._@-]{0,253}")


def _connect(url: str | None) -> psycopg.Connection:
    try:
        conn = psycopg.connect(url or admin_url(), autocommit=True, row_factory=dict_row, connect_timeout=10, application_name="helo-admin")
    except psycopg.OperationalError as e:
        raise DatabaseError("Helo cannot reach PostgreSQL. Is Postgres.app running?") from e
    conn.execute(f"SET ROLE {OWNER}")
    conn.execute("SET search_path = helo, pg_temp")
    return conn


def create_household(name: str, login: str, user_name: str, language: str = "en", url: str | None = None) -> tuple[UUID, UUID]:
    """A household with its first user, who may manage it."""
    login = login.strip().lower()
    if not _LOGIN.fullmatch(login):
        raise DatabaseError("A sign-in name uses small letters, digits and . _ @ - only.")
    if not name.strip() or not user_name.strip():
        raise DatabaseError("Give the household and the person a name.")
    with _connect(url) as conn, conn.transaction():
        if conn.execute("SELECT 1 FROM users WHERE login = %s", [login]).fetchone():
            raise DatabaseError(f"The sign-in name {login} is taken.")
        household = conn.execute("INSERT INTO households (name) VALUES (%s) RETURNING id", [name.strip()]).fetchone()["id"]
        user = conn.execute("INSERT INTO users (household_id, login, name, language, is_admin) VALUES (%s, %s, %s, %s, true) RETURNING id",
                            [household, login, user_name.strip(), language]).fetchone()["id"]
    return household, user


def households(url: str | None = None) -> list[dict]:
    with _connect(url) as conn:
        return conn.execute("""SELECT h.id, h.name, h.created_at,
                                      (SELECT count(*) FROM documents d WHERE d.household_id = h.id)::int AS documents,
                                      (SELECT count(*) FROM users u WHERE u.household_id = h.id)::int AS users,
                                      (SELECT count(*) FROM jobs j WHERE j.household_id = h.id AND j.state = 'waiting')::int AS waiting
                                 FROM households h ORDER BY h.created_at""").fetchall()


def find(which: str | None, url: str | None = None) -> dict:
    """A household by name or id. Without one: the only household there is."""
    found = households(url)
    if which:
        found = [h for h in found if str(h["id"]) == which or h["name"].lower() == which.lower()]
    if not found:
        raise DatabaseError("No such household. Create one with `helo setup` or `helo household add`.")
    if len(found) > 1:
        raise DatabaseError("There are several households. Choose one with --household: " + ", ".join(h["name"] for h in found))
    return found[0]


def first_user(household: UUID, url: str | None = None) -> dict:
    """The person this Mac acts for until the login step exists: the household's first admin."""
    with _connect(url) as conn:
        user = conn.execute("""SELECT id, login, name, language, explain_in FROM users
                                WHERE household_id = %s AND disabled_at IS NULL ORDER BY NOT is_admin, created_at LIMIT 1""", [household]).fetchone()
    if not user:
        raise DatabaseError("This household has no user yet.")
    return user


def user(login: str, url: str | None = None) -> dict:
    with _connect(url) as conn:
        found = conn.execute("""SELECT u.id, u.login, u.name, u.household_id, h.name AS household_name, u.disabled_at IS NOT NULL AS disabled
                                  FROM users u JOIN households h ON h.id = u.household_id WHERE u.login = %s""", [login.strip().lower()]).fetchone()
    if not found:
        raise DatabaseError(f"Nobody signs in as {login}.")
    return found


def add_user(household: UUID, login: str, name: str, language: str = "en", is_admin: bool = False, url: str | None = None) -> UUID:
    login = login.strip().lower()
    if not _LOGIN.fullmatch(login):
        raise DatabaseError("A sign-in name uses small letters, digits and . _ @ - only.")
    with _connect(url) as conn, conn.transaction():
        if conn.execute("SELECT 1 FROM users WHERE login = %s", [login]).fetchone():
            raise DatabaseError(f"The sign-in name {login} is taken.")
        return conn.execute("INSERT INTO users (household_id, login, name, language, is_admin) VALUES (%s, %s, %s, %s, %s) RETURNING id",
                            [household, login, name.strip(), language, is_admin]).fetchone()["id"]


def set_password(login: str, password_hash: str, url: str | None = None) -> None:
    """Also signs the person out everywhere: whoever knew the old password is out."""
    found = user(login, url)
    with _connect(url) as conn, conn.transaction():
        conn.execute("UPDATE users SET password_hash = %s WHERE id = %s", [password_hash, found["id"]])
        conn.execute("DELETE FROM sessions WHERE user_id = %s", [found["id"]])
        conn.execute("INSERT INTO access_log (household_id, user_id, action) VALUES (%s, %s, 'user.password')", [found["household_id"], found["id"]])


def disable(login: str, url: str | None = None) -> None:
    found = user(login, url)
    with _connect(url) as conn, conn.transaction():
        conn.execute("UPDATE users SET disabled_at = now() WHERE id = %s", [found["id"]])
        conn.execute("DELETE FROM sessions WHERE user_id = %s", [found["id"]])
