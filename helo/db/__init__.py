"""PostgreSQL for the Phase 2 application (D47).

Two connections, two roles:
  HELO_DATABASE        Helo itself, as helo_app. Sees one household per transaction and nothing else.
  HELO_DATABASE_ADMIN  Setup and migrations, as a user that may create roles and databases. Never used to serve requests.

Postgres.app, and compose.yaml on a PC, trust every program on this computer, so neither needs a password here. A hosted database will need both
URLs with passwords, kept outside the repository.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool, PoolTimeout

OWNER, APP = "helo_owner", "helo_app"  # the same names on every server, see 0001_foundation.sql
SCHEMA = "helo"
DEFAULT_URL = f"postgresql://{APP}@localhost:5432/helo"
DEFAULT_ADMIN_URL = "postgresql://localhost:5432/helo"


NOT_REACHED = ("Helo cannot reach its database. Is PostgreSQL running (on a Mac: Postgres.app; on a PC: docker compose up -d)? If it uses "
               "another port than 5432, or that port belongs to another program, set HELO_DATABASE and HELO_DATABASE_ADMIN (README).")


class DatabaseError(RuntimeError):
    """Safe to show: says what to do, never what a document says."""


def app_url() -> str:
    return os.environ.get("HELO_DATABASE") or DEFAULT_URL


def admin_url() -> str:
    return os.environ.get("HELO_DATABASE_ADMIN") or DEFAULT_ADMIN_URL


def _settings(conn: psycopg.Connection) -> None:
    conn.execute(f"SET search_path = {SCHEMA}, pg_temp")
    conn.execute("SET TIME ZONE 'Europe/Berlin'")  # letters count days in German time


class Database:
    """A pool of connections as helo_app. Every use names its household first (rule 9)."""

    def __init__(self, url: str | None = None, *, size: int = 6):
        self.url = url or app_url()
        self.pool = ConnectionPool(self.url, min_size=1, max_size=size, open=False, name="helo",
                                   kwargs={"autocommit": True, "row_factory": dict_row, "application_name": "helo"},
                                   configure=_settings, check=ConnectionPool.check_connection)
        try:
            self.pool.open(wait=True, timeout=10)
        except PoolTimeout as e:
            raise DatabaseError(NOT_REACHED + " Then run `helo setup` once.") from e
        with self.pool.connection() as conn:
            role = conn.execute("SELECT rolsuper OR rolbypassrls AS bypasses FROM pg_roles WHERE rolname = current_user").fetchone()
            ready = conn.execute("SELECT to_regclass('helo.documents') IS NOT NULL AS ready").fetchone()
        if not role or role["bypasses"]:
            self.close()
            raise DatabaseError("Helo must not use a database user that bypasses row security: households would not be kept apart. "
                                f"Use {APP}, as `helo setup` creates it.")
        if not ready["ready"]:
            self.close()
            raise DatabaseError("The database has no tables yet. Run `helo setup` once.")

    def close(self) -> None:
        self.pool.close()

    @contextmanager
    def household(self, household: UUID | str) -> Iterator[psycopg.Connection]:
        """One transaction for one household. Rows of other households are invisible and cannot be written."""
        with self.pool.connection() as conn, conn.transaction():
            conn.execute("SELECT set_config('helo.household', %s, true)", [str(UUID(str(household)))])
            yield conn

    @contextmanager
    def without_household(self) -> Iterator[psycopg.Connection]:
        """For the functions that look across households (claim_job, recover_jobs). Tables show nothing here."""
        with self.pool.connection() as conn, conn.transaction():
            yield conn

    @contextmanager
    def connection(self) -> Iterator[psycopg.Connection]:
        """A connection of its own, outside the pool's transactions: for LISTEN and session locks."""
        with psycopg.connect(self.url, autocommit=True, row_factory=dict_row, application_name="helo-worker") as conn:
            _settings(conn)
            yield conn
