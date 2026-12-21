"""Creates Helo's database and keeps its tables up to date.

Migrations are plain SQL files in `migrations/`, applied once each and in order (D51). An applied file must never change:
its checksum is kept, and a changed file stops the migration. To change something, add a new file.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import psycopg
from psycopg import sql

from . import APP, OWNER, SCHEMA, DatabaseError, admin_url

MIGRATIONS = Path(__file__).parent / "migrations"
_NAME = re.compile(r"(\d{4})_[a-z0-9_]+\.sql")
_LOCK = 0x68656C6F  # "helo". Any number, the same for every Helo: one migration at a time


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    text: str

    @property
    def checksum(self) -> str:
        return hashlib.sha256(self.text.encode()).hexdigest()


def migrations(folder: Path = MIGRATIONS) -> list[Migration]:
    found = []
    for path in sorted(folder.glob("*.sql")):
        if not (m := _NAME.fullmatch(path.name)):
            raise DatabaseError(f"{path.name} is not named like 0002_what_it_does.sql.")
        found.append(Migration(int(m[1]), path.stem, path.read_text(encoding="utf-8")))
    if [m.version for m in found] != list(range(1, len(found) + 1)):
        raise DatabaseError("Migrations must be numbered 0001, 0002 and so on, without gaps.")
    return found


def _database_of(url: str) -> str:
    name = urlsplit(url).path.lstrip("/")
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", name):
        raise DatabaseError("Name the database in the address, in small letters, for example postgresql://localhost/helo.")
    return name


def _with_database(url: str, name: str) -> str:
    parts = urlsplit(url)
    return urlunsplit(parts._replace(path="/" + name))


def _connect(url: str) -> psycopg.Connection:
    try:
        return psycopg.connect(url, autocommit=True, connect_timeout=10, application_name="helo-setup")
    except psycopg.OperationalError as e:
        raise DatabaseError("Helo cannot reach PostgreSQL. Is Postgres.app running?") from e


def setup(url: str | None = None) -> list[str]:
    """Roles, database, schema and tables. Safe to run again. Returns what it did."""
    url = url or admin_url()
    name, done = _database_of(url), []
    with _connect(_with_database(url, "postgres")) as conn:
        done += ensure_roles(conn)
        if not conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", [name]).fetchone():
            conn.execute(sql.SQL("CREATE DATABASE {} OWNER {} ENCODING 'UTF8' TEMPLATE template0").format(sql.Identifier(name), sql.Identifier(OWNER)))
            done.append(f"Created the database {name}")
    with _connect(url) as conn:
        conn.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(name)))
        conn.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(sql.Identifier(name), sql.Identifier(APP)))
        conn.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {} AUTHORIZATION {}").format(sql.Identifier(SCHEMA), sql.Identifier(OWNER)))
        conn.execute("REVOKE ALL ON SCHEMA public FROM PUBLIC")
        # pgvector is not trusted, so only the administrator may add it. Its functions work for everybody once it is there.
        if not conn.execute("SELECT 1 FROM pg_extension WHERE extname = 'vector'").fetchone():
            if not conn.execute("SELECT 1 FROM pg_available_extensions WHERE name = 'vector'").fetchone():
                raise DatabaseError("This PostgreSQL has no pgvector. Postgres.app includes it; elsewhere install pgvector first.")
            conn.execute(sql.SQL("CREATE EXTENSION vector WITH SCHEMA {}").format(sql.Identifier(SCHEMA)))
            done.append("Added pgvector, for search by meaning")
    done += migrate(url)
    return done


def ensure_roles(conn: psycopg.Connection) -> list[str]:
    """The owner of the tables, and the role Helo uses, which must never bypass row security."""
    done = []
    roles = {r for (r,) in conn.execute("SELECT rolname FROM pg_roles WHERE rolname IN (%s, %s)", [OWNER, APP])}
    if OWNER not in roles:
        conn.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(OWNER)))
        done.append(f"Created the role {OWNER}, which owns the tables")
    if APP not in roles:
        conn.execute(sql.SQL("CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOREPLICATION").format(sql.Identifier(APP)))
        done.append(f"Created the role {APP}, which Helo uses")
    if conn.execute("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = %s", [APP]).fetchone()[0]:
        raise DatabaseError(f"The role {APP} may bypass row security. Remove that right first.")
    return done


def applied(url: str | None = None) -> dict[int, str]:
    with _connect(url or admin_url()) as conn:
        if not conn.execute("SELECT to_regclass('helo.migrations')").fetchone()[0]:
            return {}
        return dict(conn.execute("SELECT version, checksum FROM helo.migrations").fetchall())


def migrate(url: str | None = None, folder: Path = MIGRATIONS) -> list[str]:
    """Apply what is missing, each file in one transaction, as the owner of the tables."""
    url, done = url or admin_url(), []
    wanted = migrations(folder)
    with _connect(url) as conn:
        conn.execute("SELECT pg_advisory_lock(%s)", [_LOCK])
        try:
            with conn.transaction():
                conn.execute(sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(OWNER)))
                conn.execute("""CREATE TABLE IF NOT EXISTS helo.migrations (
                    version integer PRIMARY KEY, name text NOT NULL, checksum text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now())""")
            known = dict(conn.execute("SELECT version, checksum FROM helo.migrations").fetchall())
            for m in wanted:
                if m.version in known:
                    if known[m.version] != m.checksum:
                        raise DatabaseError(f"{m.name}.sql was changed after it was applied. Undo that change and add a new migration instead.")
                    continue
                with conn.transaction():
                    conn.execute(sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(OWNER)))
                    conn.execute(sql.SQL("SET LOCAL search_path = {}, pg_temp").format(sql.Identifier(SCHEMA)))
                    conn.execute(m.text)  # type: ignore[arg-type]  # our own files, several statements each
                    conn.execute("INSERT INTO helo.migrations (version, name, checksum) VALUES (%s, %s, %s)", [m.version, m.name, m.checksum])
                done.append(f"Applied {m.name}")
            if extra := sorted(set(known) - {m.version for m in wanted}):
                raise DatabaseError(f"The database is newer than this Helo (migration {extra[-1]}). Update Helo.")
        finally:
            conn.execute("SELECT pg_advisory_unlock(%s)", [_LOCK])
    return done
