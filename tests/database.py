"""A throwaway PostgreSQL database for tests. Skips the tests when no PostgreSQL runs on this computer."""

from __future__ import annotations

import os
import uuid

import psycopg
import pytest

from helo.db import APP, Database
from helo.db.migrate import setup

ADMIN = os.environ.get("HELO_TEST_DATABASE_ADMIN", "postgresql://localhost:5432/postgres")
TABLES = ["passages", "questions", "calendars", "sessions", "access_log", "changes", "answers", "jobs", "pages", "deadlines", "facts", "detailed_explanations", "readings",
          "document_files", "documents", "users", "people", "households"]


def _url(name: str, user: str | None = None) -> str:
    base = ADMIN.rsplit("/", 1)[0]
    if user:
        base = base.replace("postgresql://", f"postgresql://{user}@", 1)
    return f"{base}/{name}"


@pytest.fixture(scope="session")
def database_name():
    try:
        psycopg.connect(ADMIN, connect_timeout=3).close()
    except psycopg.OperationalError:
        pytest.skip("No PostgreSQL on this computer. Start it, or name another one with HELO_TEST_DATABASE_ADMIN, to run these tests.")
    name = f"helo_test_{uuid.uuid4().hex[:10]}"
    setup(_url(name))
    yield name
    with psycopg.connect(ADMIN, autocommit=True) as conn:
        conn.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")


@pytest.fixture(scope="session")
def admin_url(database_name):
    return _url(database_name)


@pytest.fixture(scope="session")
def db(database_name):
    database = Database(_url(database_name, APP), size=4)
    yield database
    database.close()


@pytest.fixture
def clean(admin_url):
    """Empty tables before each test that asks for it."""
    with psycopg.connect(admin_url, autocommit=True) as conn:
        conn.execute("TRUNCATE " + ", ".join(f"helo.{t}" for t in TABLES) + " RESTART IDENTITY CASCADE")
    yield


def household(admin_url: str, name: str, login: str) -> tuple[uuid.UUID, uuid.UUID]:
    from helo.app.admin import create_household

    return create_household(name, login, name.title(), "en", url=admin_url)
