"""Slow work, kept in the database so it survives a restart (R28). A local model reads one letter at a time."""

from __future__ import annotations

from uuid import UUID

import psycopg

from helo.db import Database

CHANNEL = "helo_jobs"  # a NOTIFY on it wakes the worker. It carries no household and no document


def add(conn: psycopg.Connection, document: UUID, kind: str, reader: str, languages: list[str], user: UUID | None = None) -> int | None:
    """None if the same job is already waiting or running."""
    row = conn.execute(
        """INSERT INTO jobs (document_id, kind, reader, languages, requested_by) VALUES (%s, %s, %s, %s, %s)
           ON CONFLICT DO NOTHING RETURNING id""", [document, kind, reader, languages, user]).fetchone()
    if row:
        conn.execute(f"NOTIFY {CHANNEL}")  # sent when the transaction commits
    return row["id"] if row else None


def add_question(conn: psycopg.Connection, question: UUID, reader: str, language: str, user: UUID | None = None) -> int:
    row = conn.execute("""INSERT INTO jobs (question_id, kind, reader, languages, requested_by) VALUES (%s, 'question', %s, %s, %s)
                          RETURNING id""", [question, reader, [language], user]).fetchone()
    conn.execute(f"NOTIFY {CHANNEL}")
    return row["id"]


def active(conn: psycopg.Connection) -> list[dict]:
    """Waiting and running jobs of this household, oldest first. Jobs of other households stay invisible.

    Making vectors for search by meaning, and answering questions, are left out: they are not work on a letter."""
    rows = conn.execute("""SELECT id, document_id, kind, languages, state, step, created_at FROM jobs
                            WHERE state IN ('waiting', 'running') AND kind NOT IN ('meaning', 'question') ORDER BY created_at, id""").fetchall()
    return rows


def get(conn: psycopg.Connection, id: int) -> dict | None:
    return conn.execute("SELECT * FROM jobs WHERE id = %s", [id]).fetchone()


def claim(db: Database) -> tuple[int, UUID] | None:
    with db.without_household() as conn:
        row = conn.execute("SELECT job, household FROM claim_job()").fetchone()
    return (row["job"], row["household"]) if row else None


def recover(db: Database, quiet: str = "0 seconds") -> int:
    """Jobs left running by a worker that stopped. Only the one worker may call this, while it holds the lock."""
    with db.without_household() as conn:
        return conn.execute("SELECT recover_jobs(%s::interval) AS n", [quiet]).fetchone()["n"]


def step(conn: psycopg.Connection, id: int, text: str) -> None:
    conn.execute("UPDATE jobs SET step = %s, heartbeat_at = now() WHERE id = %s AND state = 'running'", [text[:200], id])


def finish(conn: psycopg.Connection, id: int, error: str | None = None) -> None:
    conn.execute("UPDATE jobs SET state = %s, error = %s, step = '', finished_at = now() WHERE id = %s",
                 ["failed" if error else "done", error[:500] if error else None, id])


def cancel_waiting(conn: psycopg.Connection, document: UUID | None = None) -> int:
    where = " AND document_id = %s" if document else ""
    return conn.execute(f"UPDATE jobs SET state = 'cancelled', finished_at = now() WHERE state = 'waiting'{where}",
                        [document] if document else []).rowcount
