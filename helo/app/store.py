"""Documents of one household, in PostgreSQL.

Every function takes a connection from `Database.household()`, so it can only see and change that household (rule 9).
Messages of `Refused` are shown to the person as they are.
"""

from __future__ import annotations

import json

import hashlib
import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from uuid import UUID

import psycopg
from psycopg import errors
from psycopg.types.json import Jsonb

from helo.reading.pages import Page, file_kind

LANGUAGES = ("de", "en", "ar")
MAX_FILE = 40 * 1024 * 1024
MAX_FILES = 30  # photos of one letter
KEY = re.compile(r"[a-z]{2,12}:(?:\d{4}-\d{2}-\d{2})?")  # a deadline as Helo read it: action:date
_TITLE = 120


class Refused(ValueError):
    """Something the person can fix. The message is in English; the app shows its own words for `code` (R25),
    filled in with `params`, and the English message only for a code it does not know."""

    status = 400

    def __init__(self, message: str, code: str = "refused", status: int | None = None, **params):
        super().__init__(message)
        self.code, self.params = code, params
        if status:
            self.status = status


class NotFound(Refused):
    status = 404

    def __init__(self, message: str = "This letter does not exist, or it was deleted.", code: str = "letter_not_found"):
        super().__init__(message, code)


class Duplicate(Refused):
    status = 409

    def __init__(self, number: int, id: UUID):
        super().__init__(f"You already added this letter, as number {number}.", "duplicate", number=number)
        self.number, self.id = number, id


@dataclass(frozen=True)
class Upload:
    content: bytes
    name: str = ""


def fingerprint(contents: list[bytes]) -> str:
    """Of the files together and in order. The same formula as the workbench, so letters moved over are recognised."""
    return hashlib.sha256(b"".join(hashlib.sha256(c).digest() for c in contents)).hexdigest()


_DATE_NAMES = {"arrival": "The arrival date", "envelope": "The date on the envelope", "date": "The date", "first": "The first day", "last": "The last day"}


def _day(value: Any, field: str, *, past: bool = True) -> date | None:
    """`field` names the date in a message: arrival, envelope, date, first or last."""
    if value in (None, ""):
        return None
    try:
        day = value if isinstance(value, date) else date.fromisoformat(str(value))
    except ValueError:
        raise Refused(f"{_DATE_NAMES[field]} is not a valid date.", "date_invalid", field=field) from None
    if past and day > date.today():
        raise Refused(f"{_DATE_NAMES[field]} cannot be in the future.", "date_future", field=field)
    return day


def _uuid(value: Any) -> UUID:
    try:
        return value if isinstance(value, UUID) else UUID(str(value))
    except ValueError:
        raise NotFound() from None


# --- Adding and changing -------------------------------------------------------------------------------------------

def add_document(conn: psycopg.Connection, uploads: list[Upload], *, language: str, title: str = "", arrival_date=None,
                 served_date=None, user: UUID | None = None, invented: bool = False, redacted: bool = False,
                 concerns: UUID | str | None = None, replaces: UUID | str | None = None) -> dict:
    """Keeps the files unchanged (R3), in order (R2). The same letter twice is refused with its number.
    `replaces`: a letter whose photos were too poor (R4). It is deleted once the new one is in, in the same transaction."""
    if not uploads:
        raise Refused("Choose at least one photo or file.", "no_files")
    if len(uploads) > MAX_FILES:
        raise Refused(f"A letter can have at most {MAX_FILES} pages or files.", "too_many_files", most=MAX_FILES)
    kinds = [file_kind(u.content[:16]) for u in uploads]
    if None in kinds:
        raise Refused("Only PDF, JPEG, PNG, HEIC and TIFF files can be added.", "file_kind")
    if any(len(u.content) > MAX_FILE for u in uploads):
        raise Refused("A file is larger than 40 MB.", "file_too_large")
    if language not in LANGUAGES:
        raise Refused("Choose the language of the letter.", "letter_language")
    arrived, served = _day(arrival_date, "arrival"), _day(served_date, "envelope")
    person = person_id(conn, concerns)
    old = document(conn, replaces)["id"] if replaces else None
    print_ = fingerprint([u.content for u in uploads])
    try:
        with conn.transaction():
            row = conn.execute(
                """INSERT INTO documents (title, language, arrival_date, served_date, added_by, fingerprint, invented, redacted, concerns)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id, number""",
                [str(title or "").strip()[:_TITLE], language, arrived, served, user, print_, invented, redacted, person]).fetchone()
    except errors.UniqueViolation:
        twin = conn.execute("SELECT id, number FROM documents WHERE fingerprint = %s", [print_]).fetchone()
        raise Duplicate(twin["number"], twin["id"]) from None
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO document_files (document_id, position, kind, name, size, sha256, content) VALUES (%s, %s, %s, %s, %s, %s, %s)",
            [(row["id"], i, kind, u.name[:255], len(u.content), hashlib.sha256(u.content).hexdigest(), u.content)
             for i, (u, kind) in enumerate(zip(uploads, kinds), 1)])
    log(conn, "document.add", user=user, document=row["id"])
    if old:
        delete_document(conn, old, user)
    return row


_FIELDS = {"title", "arrival_date", "served_date", "done", "concerns"}


def change_document(conn: psycopg.Connection, id: UUID | str, change: dict, user: UUID | None = None) -> set[str]:
    """Stores each change with the value before it (R21). Returns the fields that really changed."""
    id = _uuid(id)
    if unknown := set(change) - _FIELDS:
        raise Refused(f"Cannot change {', '.join(sorted(unknown))}.", "cannot_change")
    now = conn.execute("SELECT title, arrival_date, served_date, done_at IS NOT NULL AS done, concerns FROM documents WHERE id = %s FOR UPDATE",
                       [id]).fetchone()
    if not now:
        raise NotFound()
    new = {}
    if "title" in change:
        new["title"] = str(change["title"] or "").strip()[:_TITLE]
    if "arrival_date" in change:
        new["arrival_date"] = _day(change["arrival_date"], "arrival")
    if "served_date" in change:
        new["served_date"] = _day(change["served_date"], "envelope")
    if "done" in change:
        if not isinstance(change["done"], bool):
            raise Refused("Say whether you are done with this letter.", "done_yes_no")
        new["done"] = change["done"]
    if "concerns" in change:
        new["concerns"] = person_id(conn, change["concerns"])
    changed = {k for k, v in new.items() if v != now[k]}
    for k in sorted(changed):
        conn.execute("INSERT INTO changes (document_id, field, old_value, new_value, user_id) VALUES (%s, %s, %s, %s, %s)",
                     [id, k, _text(now[k]), _text(new[k]), user])
        if k == "done":
            conn.execute("UPDATE documents SET done_at = CASE WHEN %s THEN now() END WHERE id = %s", [new[k], id])
        else:
            conn.execute(f"UPDATE documents SET {k} = %s WHERE id = %s", [new[k], id])  # k is one of _FIELDS
    if changed:
        log(conn, "document.change", user=user, document=id)
    return changed


def person_id(conn: psycopg.Connection, value) -> UUID | None:
    """A person of this household, or nobody."""
    if value in (None, ""):
        return None
    try:
        id = value if isinstance(value, UUID) else UUID(str(value))
    except ValueError:
        raise Refused("This person is not part of the household.", "person_unknown") from None
    if not conn.execute("SELECT 1 FROM people WHERE id = %s", [id]).fetchone():
        raise Refused("This person is not part of the household.", "person_unknown")
    return id


def people(conn: psycopg.Connection) -> list[dict]:
    return conn.execute("""SELECT p.id, p.name, (SELECT count(*) FROM documents d WHERE d.concerns = p.id)::int AS letters
                             FROM people p ORDER BY p.created_at""").fetchall()


def person_name(value) -> str:
    name = str(value or "").strip()
    if not 1 <= len(name) <= 120:
        raise Refused("Give the person a name.", "person_name")
    return name


def add_person(conn: psycopg.Connection, name, user: UUID | None = None) -> dict:
    if conn.execute("SELECT count(*) AS n FROM people").fetchone()["n"] >= 30:
        raise Refused("A household can have at most 30 people.", "too_many_people")
    row = conn.execute("INSERT INTO people (name) VALUES (%s) RETURNING id, name", [person_name(name)]).fetchone()
    log(conn, "person.add", user=user)
    return row


def rename_person(conn: psycopg.Connection, id, name, user: UUID | None = None) -> None:
    id, name = person_id(conn, id), person_name(name)
    if not conn.execute("UPDATE people SET name = %s WHERE id = %s", [name, id]).rowcount:
        raise NotFound("This person is not part of the household.", "person_unknown")
    conn.execute("UPDATE users SET name = %s WHERE person_id = %s", [name, id])  # the same person, if they sign in
    log(conn, "person.change", user=user)


def remove_person(conn: psycopg.Connection, id, user: UUID | None = None) -> None:
    """Their letters stay, concerning nobody in particular."""
    id = person_id(conn, id)
    if conn.execute("SELECT 1 FROM users WHERE person_id = %s AND disabled_at IS NULL", [id]).fetchone():
        raise Refused("This person can sign in. Stop that first.", "person_signs_in", status=409)
    conn.execute("DELETE FROM people WHERE id = %s", [id])
    log(conn, "person.remove", user=user)


def history(conn: psycopg.Connection, id: UUID) -> list[dict]:
    """What people changed, newest first, with who did it (R21)."""
    return conn.execute("""SELECT c.field, c.key, c.old_value, c.new_value, c.at, u.name AS by
                             FROM changes c LEFT JOIN users u ON u.id = c.user_id
                            WHERE c.document_id = %s ORDER BY c.at DESC, c.id DESC LIMIT 100""", [id]).fetchall()


def _text(value) -> str | None:
    if value is None:
        return None
    return value.isoformat() if isinstance(value, date) else str(value).lower() if isinstance(value, bool) else str(value)


def answer(conn: psycopg.Connection, id: UUID | str, key: str, day, user: UUID | None = None) -> None:
    """The date that counts for one deadline, as the person says (R13). None takes the answer back."""
    id = _uuid(id)
    if not KEY.fullmatch(key or "") or not conn.execute("SELECT 1 FROM deadlines WHERE document_id = %s AND key = %s LIMIT 1", [id, key]).fetchone():
        raise Refused("Helo did not show this date for this letter.", "unknown_deadline")
    new = _day(day, "date", past=False)
    before = conn.execute("SELECT date FROM answers WHERE document_id = %s AND key = %s FOR UPDATE", [id, key]).fetchone()
    old = before["date"] if before else None
    if old == new:
        return
    if new:
        conn.execute("""INSERT INTO answers (document_id, key, date, user_id) VALUES (%s, %s, %s, %s)
                        ON CONFLICT (document_id, key) DO UPDATE SET date = excluded.date, user_id = excluded.user_id, at = now()""",
                     [id, key, new, user])
    else:
        conn.execute("DELETE FROM answers WHERE document_id = %s AND key = %s", [id, key])
    conn.execute("INSERT INTO changes (document_id, field, key, old_value, new_value, user_id) VALUES (%s, 'answer', %s, %s, %s, %s)",
                 [id, key, _text(old), _text(new), user])
    log(conn, "document.answer", user=user, document=id)


def delete_document(conn: psycopg.Connection, id: UUID | str, user: UUID | None = None) -> None:
    """The originals and everything derived from them (R23). The access log keeps that it happened."""
    id = _uuid(id)
    if not conn.execute("DELETE FROM documents WHERE id = %s RETURNING id", [id]).fetchone():
        raise NotFound()
    log(conn, "document.delete", user=user, document=id)


def log(conn: psycopg.Connection, action: str, *, user: UUID | None = None, document: UUID | None = None, client: str | None = None,
        once_in: str | None = None) -> None:
    """Who did what to which document. Never what it says. With `once_in`, such as '5 minutes', the same person opening the
    same letter again within that time is not written again: a page refreshes itself while Helo reads."""
    if once_in and conn.execute(
            """SELECT 1 FROM access_log WHERE action = %s AND user_id IS NOT DISTINCT FROM %s AND document_id IS NOT DISTINCT FROM %s
                AND at > now() - %s::interval LIMIT 1""", [action, user, document, once_in]).fetchone():
        return
    conn.execute("INSERT INTO access_log (action, user_id, document_id, client) VALUES (%s, %s, %s, %s)", [action, user, document, client])


# --- Reading results -----------------------------------------------------------------------------------------------

def save_reading(conn: psycopg.Connection, document: UUID, result: dict, pages: list[Page] | None) -> UUID:
    """Keeps the whole result, and its facts and deadlines as rows. Pages are kept for search when they could be read."""
    reader = result["reader"]
    row = conn.execute(
        """INSERT INTO readings (document_id, reader, reader_name, reader_version, local, pipeline, prompt, read_at, seconds,
                                 arrival_date, served_date, error, result)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
        [document, reader["id"], reader["name"], reader["version"], reader["local"], result["pipeline"], result["prompt"],
         datetime.fromisoformat(result["read_at"]), result.get("seconds"), result.get("arrival_date"), result.get("served_date"),
         result["error"], Jsonb(result)]).fetchone()
    with conn.cursor() as cur:
        cur.executemany(
            """INSERT INTO facts (reading_id, document_id, number, kind, value, detail, page, source_text, certain, found_by)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            [(row["id"], document, f["id"], f["kind"], None if f.get("value") is None else str(f["value"]), f.get("detail") or "",
              f.get("page"), f.get("source_text") or "", bool(f.get("certain")), f.get("found_by") or "model") for f in result.get("facts", [])])
        cur.executemany(
            """INSERT INTO deadlines (reading_id, document_id, number, key, action, date, certain, critical, rule)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            [(row["id"], document, i, deadline_key(d), d["action"], d.get("date"), bool(d.get("certain")), bool(d.get("critical")), d.get("rule"))
             for i, d in enumerate(result.get("deadlines", []))])
        if pages:
            cur.execute("DELETE FROM pages WHERE document_id = %s", [document])
            cur.execute("DELETE FROM passages WHERE document_id = %s", [document])  # made again from the new pages
            cur.executemany("INSERT INTO pages (document_id, number, width, height, text_from, text) VALUES (%s, %s, %s, %s, %s, %s)",
                            [(document, p.number, p.width, p.height, p.text_from, p.text) for p in pages])
    log(conn, "document.read", document=document)
    return row["id"]


def deadline_key(deadline: dict) -> str:
    return f"{deadline['action']}:{deadline.get('date') or ''}"


def save_detail(conn: psycopg.Connection, reading: UUID, language: str, detail: dict) -> None:
    conn.execute("""INSERT INTO detailed_explanations (reading_id, language, detail) VALUES (%s, %s, %s)
                    ON CONFLICT (reading_id, language) DO UPDATE SET detail = excluded.detail, written_at = now()""",
                 [reading, language, Jsonb(detail)])


_SHOWN = """SELECT * FROM readings r WHERE r.document_id = d.id
            ORDER BY (r.reader = %(usual)s AND r.error IS NULL) DESC, (r.error IS NULL) DESC, r.read_at DESC LIMIT 1"""


def shown_reading(conn: psycopg.Connection, id: UUID, usual: str) -> dict | None:
    """The reading a person sees: the newest of Helo's usual model that worked, else the newest that worked, else the newest."""
    row = conn.execute(f"SELECT r.* FROM documents d, LATERAL ({_SHOWN}) r WHERE d.id = %(id)s", {"id": id, "usual": usual}).fetchone()
    if not row:
        return None
    detailed = conn.execute("SELECT language, detail FROM detailed_explanations WHERE reading_id = %s", [row["id"]]).fetchall()
    return row | {"detailed": {d["language"]: d["detail"] for d in detailed}}


def newest_reading(conn: psycopg.Connection, id: UUID, reader: str) -> dict | None:
    """The newest reading by one model that worked: the detailed explanation builds on it."""
    return conn.execute("SELECT * FROM readings WHERE document_id = %s AND reader = %s AND error IS NULL ORDER BY read_at DESC LIMIT 1",
                        [id, reader]).fetchone()


# --- Lists ----------------------------------------------------------------------------------------------------------

def documents(conn: psycopg.Connection, usual: str, current: tuple[str, str]) -> list[dict]:
    """Every document of the household with what the overview needs, from the reading a person sees."""
    rows = conn.execute(f"""
        SELECT d.id, d.number, d.title, d.language, d.arrival_date, d.served_date, d.added_at, d.done_at IS NOT NULL AS done, d.concerns,
               r.id AS reading, r.error, r.reader, r.result->>'type' AS type, (r.pipeline, r.prompt) <> (%(pipeline)s, %(prompt)s) AS old,
               (SELECT value FROM facts f WHERE f.reading_id = r.id AND f.kind = 'sender' ORDER BY number LIMIT 1) AS sender,
               (SELECT count(*) FROM facts f WHERE f.reading_id = r.id AND f.kind = 'warning')::int AS warnings,
               EXISTS (SELECT 1 FROM facts f WHERE f.reading_id = r.id AND f.kind = 'request' AND f.page IS NOT NULL) AS asked,
               (SELECT e.value->'important'->'points' FROM jsonb_each(r.result->'explanations') e
                 WHERE e.value ? 'important' ORDER BY e.key = 'en' DESC, e.key LIMIT 1) AS points
          FROM documents d LEFT JOIN LATERAL ({_SHOWN}) r ON true
         ORDER BY d.number""", {"usual": usual, "pipeline": current[0], "prompt": current[1]}).fetchall()
    readings = [r["reading"] for r in rows if r["reading"]]
    deadlines: dict[UUID, list[dict]] = {}
    for x in conn.execute("""SELECT reading_id, key, action, date, certain, critical FROM deadlines
                              WHERE reading_id = ANY(%s) ORDER BY reading_id, number""", [readings]).fetchall():
        deadlines.setdefault(x.pop("reading_id"), []).append(x)
    answers = answers_by_document(conn)
    out = []
    for r in rows:
        points = r.pop("points") or []
        result = None
        if r["reading"]:
            result = {"type": r.pop("type"), "error": r.pop("error"), "old": r.pop("old"), "reader": r.pop("reader"),
                      "sender": r.pop("sender"), "warnings": r.pop("warnings"),
                      "headline": points[0]["text"] if points else None,
                      "asks": next((p["text"] for p in points if p.get("kind") == "do"), None) if r["asked"] else None,
                      "deadlines": [x | {"answer": answers.get(r["id"], {}).get(x["key"])} for x in deadlines.get(r["reading"], [])]}
        out.append({k: r[k] for k in ("id", "number", "title", "language", "arrival_date", "served_date", "added_at", "done", "concerns")}
                   | {"result": result})
    return out


def answers_by_document(conn: psycopg.Connection, id: UUID | None = None) -> dict[UUID, dict[str, date]]:
    rows = conn.execute("SELECT document_id, key, date FROM answers" + (" WHERE document_id = %s" if id else ""), [id] if id else []).fetchall()
    out: dict[UUID, dict[str, date]] = {}
    for r in rows:
        out.setdefault(r["document_id"], {})[r["key"]] = r["date"]
    return out


def document(conn: psycopg.Connection, id: UUID | str) -> dict:
    row = conn.execute("""SELECT id, number, title, language, arrival_date, served_date, added_at, done_at IS NOT NULL AS done, invented, redacted, concerns,
                                 (SELECT count(*) FROM document_files f WHERE f.document_id = d.id)::int AS files
                            FROM documents d WHERE id = %s""", [_uuid(id)]).fetchone()
    if not row:
        raise NotFound()
    return row


def pages(conn: psycopg.Connection, id: UUID) -> list[dict]:
    return conn.execute("SELECT number, width, height, text_from FROM pages WHERE document_id = %s ORDER BY number", [id]).fetchall()


def files(conn: psycopg.Connection, id: UUID, *, content: bool = True) -> list[dict]:
    return conn.execute(f"SELECT position, kind, name, size, sha256{', content' if content else ''} FROM document_files "
                        "WHERE document_id = %s ORDER BY position", [id]).fetchall()


def also_found(conn: psycopg.Connection, id: UUID, shown: dict) -> list[dict]:
    """Dates another model found in this letter that the shown reading lacks. Two readings that differ are never settled silently."""
    return conn.execute("""
        SELECT DISTINCT x.action, x.date FROM (
            SELECT DISTINCT ON (reader) id FROM readings
             WHERE document_id = %(id)s AND reader <> %(reader)s AND error IS NULL AND pipeline = %(pipeline)s
               AND arrival_date IS NOT DISTINCT FROM %(arrival)s AND served_date IS NOT DISTINCT FROM %(served)s
             ORDER BY reader, read_at DESC) other
          JOIN deadlines x ON x.reading_id = other.id
         WHERE x.date IS NOT NULL AND x.date NOT IN (SELECT date FROM deadlines WHERE reading_id = %(shown)s AND date IS NOT NULL)
         ORDER BY x.date""",
        {"id": id, "reader": shown["reader"], "pipeline": shown["pipeline"], "arrival": shown["arrival_date"],
         "served": shown["served_date"], "shown": shown["id"]}).fetchall()


# --- Calendar subscriptions (R15-R17) ----------------------------------------------------------------------------------

STALE_DAYS = 2  # R17: a calendar that has not fetched its dates for longer is reported


def add_calendar(conn: psycopg.Connection, user: UUID, name, token_hash: str, person=None) -> dict:
    name = str(name or "").strip()[:80]
    if not name:
        raise Refused("Give the calendar a name, such as the device it is on.", "calendar_name")
    if conn.execute("SELECT count(*) AS n FROM calendars WHERE user_id = %s", [user]).fetchone()["n"] >= 10:
        raise Refused("You have ten calendars already. Remove one first.", "too_many_calendars")
    row = conn.execute("INSERT INTO calendars (user_id, name, person_id, token_hash) VALUES (%s, %s, %s, %s) RETURNING id",
                       [user, name, person_id(conn, person), token_hash]).fetchone()
    log(conn, "calendar.add", user=user)
    return row


def calendars(conn: psycopg.Connection, user: UUID) -> list[dict]:
    """A person's own calendars, and whether each has fetched its dates lately (R17)."""
    return conn.execute(f"""
        SELECT id, name, person_id, created_at, last_fetched_at,
               coalesce(last_fetched_at, created_at) < now() - interval '{STALE_DAYS} days' AS stale
          FROM calendars WHERE user_id = %s ORDER BY created_at""", [user]).fetchall()


def remove_calendar(conn: psycopg.Connection, user: UUID, id) -> None:
    try:
        id = UUID(str(id))
    except ValueError:
        raise NotFound("This calendar does not exist.", "calendar_not_found") from None
    if not conn.execute("DELETE FROM calendars WHERE id = %s AND user_id = %s", [id, user]).rowcount:
        raise NotFound("This calendar does not exist.", "calendar_not_found")
    log(conn, "calendar.remove", user=user)


# --- Search (R18) -------------------------------------------------------------------------------------------------------------

def _like(term: str) -> str:
    return "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def search(conn: psycopg.Connection, words: str, usual: str, *, type: str | None = None, start=None, end=None, limit: int = 50) -> list[dict]:
    """Letters in which every word stands: in a page, the name, or the sender Helo read. Newest first.

    Each result has a short passage around the first word found, as plain text. Dates filter by arrival, else by adding.
    """
    terms = [t for t in dict.fromkeys(str(words or "").split()) if len(t) >= 2][:8]
    start, end = _day(start, "first", past=False), _day(end, "last", past=False)
    if not terms and not type and not start and not end:
        return []
    conditions, params = [], {"usual": usual, "limit": limit}
    for i, term in enumerate(terms):
        params[f"t{i}"] = _like(term)
        conditions.append(f"""(d.title ILIKE %(t{i})s OR EXISTS (SELECT 1 FROM pages p WHERE p.document_id = d.id AND p.text ILIKE %(t{i})s)
                              OR EXISTS (SELECT 1 FROM facts f WHERE f.reading_id = r.id AND f.kind = 'sender' AND f.value ILIKE %(t{i})s))""")
    if type:
        conditions.append("r.result->>'type' = %(type)s")
        params["type"] = type
    if start:
        conditions.append("coalesce(d.arrival_date, d.added_at::date) >= %(start)s")
        params["start"] = start
    if end:
        conditions.append("coalesce(d.arrival_date, d.added_at::date) <= %(end)s")
        params["end"] = end
    rows = conn.execute(f"""
        SELECT d.id, d.number, d.title, d.arrival_date, d.added_at, d.done_at IS NOT NULL AS done, d.concerns,
               r.result->>'type' AS type,
               (SELECT value FROM facts f WHERE f.reading_id = r.id AND f.kind = 'sender' ORDER BY number LIMIT 1) AS sender
          FROM documents d LEFT JOIN LATERAL ({_SHOWN}) r ON true
         WHERE {" AND ".join(conditions)}
         ORDER BY coalesce(d.arrival_date, d.added_at::date) DESC, d.number DESC
         LIMIT %(limit)s""", params).fetchall()
    for row in rows:
        row["passage"] = _passage(conn, row["id"], terms) if terms else None
    return rows


def _passage(conn: psycopg.Connection, id: UUID, terms: list[str]) -> dict | None:
    """About 160 characters around the first word found, cut at spaces, with the page it is on."""
    for page in conn.execute("SELECT number, text FROM pages WHERE document_id = %s ORDER BY number", [id]):
        text = " ".join(page["text"].split())
        low = text.casefold()
        hits = [i for t in terms if (i := low.find(t.casefold())) >= 0]
        if not hits:
            continue
        at = min(hits)
        begin, finish = max(0, at - 70), min(len(text), at + 90)
        if begin:
            begin = text.find(" ", begin) + 1 or begin
        if finish < len(text):
            finish = text.rfind(" ", at, finish) if text.rfind(" ", at, finish) > at else finish
        return {"page": page["number"], "text": ("… " if begin else "") + text[begin:finish] + (" …" if finish < len(text) else "")}
    return None


# --- Search by meaning (R18, R19) --------------------------------------------------------------------------------

def without_meaning(conn: psycopg.Connection, model: str) -> list[dict]:
    """Letters with page text but no passages of this model, and no job waiting to make them."""
    return conn.execute("""SELECT d.id, d.language FROM documents d
                            WHERE EXISTS (SELECT 1 FROM pages p WHERE p.document_id = d.id AND p.text <> '')
                              AND NOT EXISTS (SELECT 1 FROM passages x WHERE x.document_id = d.id AND x.model = %(model)s)
                              AND NOT EXISTS (SELECT 1 FROM jobs j WHERE j.document_id = d.id AND j.kind = 'meaning'
                                                AND j.state IN ('waiting', 'running'))
                            ORDER BY d.number""", {"model": model}).fetchall()


def save_passages(conn: psycopg.Connection, document: UUID, model: str, passages: list, vectors: list[list[float]]) -> None:
    """Replaces the letter's passages of this model. Passages of other models stay until that model is gone."""
    from helo.reading.meaning import literal

    conn.execute("DELETE FROM passages WHERE document_id = %s AND model = %s", [document, model])
    with conn.cursor() as cur:
        cur.executemany("""INSERT INTO passages (document_id, model, number, page, start, text, embedding)
                           VALUES (%s, %s, %s, %s, %s, %s, %s::vector)""",
                        [(document, model, p.number, p.page, p.start, p.text, literal(v)) for p, v in zip(passages, vectors, strict=True)])


# Cosine similarity, measured on the Demo letters on 20 December 2026 (docs/evaluation.md): unrelated questions stayed
# below 0.40, and the right letter was always within 0.05 of the closest one.
MEANING_LEAST = 0.45
MEANING_MARGIN = 0.05


def search_meaning(conn: psycopg.Connection, vector: list[float], model: str, usual: str, *, limit: int = 10,
                   least: float = MEANING_LEAST, margin: float | None = MEANING_MARGIN) -> list[dict]:
    """Letters with a passage close in meaning to the question, closest first, each with its closest passage and page.

    Only the closest letters count: those within `margin` of the best one, and none below `least`. A model places every
    letter somewhere, so without this each search would list half the household.
    An exact search over the household's passages: row security keeps it to the household, and nothing is approximated.
    """
    from helo.reading.meaning import literal

    rows = conn.execute(f"""
        WITH near AS (
          SELECT DISTINCT ON (x.document_id) x.document_id, x.page, x.text, 1 - (x.embedding <=> %(v)s::vector) AS close
            FROM passages x WHERE x.model = %(model)s
           ORDER BY x.document_id, x.embedding <=> %(v)s::vector)
        SELECT d.id, d.number, d.title, d.arrival_date, d.added_at, d.done_at IS NOT NULL AS done, d.concerns,
               r.result->>'type' AS type,
               (SELECT value FROM facts f WHERE f.reading_id = r.id AND f.kind = 'sender' ORDER BY number LIMIT 1) AS sender,
               n.page, n.text, n.close
          FROM near n JOIN documents d ON d.id = n.document_id LEFT JOIN LATERAL ({_SHOWN}) r ON true
         WHERE n.close >= %(least)s
         ORDER BY n.close DESC, d.number LIMIT %(limit)s""",
        {"v": literal(vector), "model": model, "usual": usual, "least": least, "limit": limit}).fetchall()
    if rows and margin is not None:
        rows = [r for r in rows if r["close"] >= rows[0]["close"] - margin]
    for row in rows:
        page, text, close = row.pop("page"), row.pop("text"), row.pop("close")
        row["passage"] = {"page": page, "text": text}
        row["close"] = round(float(close), 3)
    return rows


def passages_near(conn: psycopg.Connection, vector: list[float], model: str, *, limit: int = 6, per_letter: int = 2,
                  least: float = MEANING_LEAST, documents: list[UUID] | None = None) -> list[dict]:
    """The passages of the household closest in meaning, at most `per_letter` of one letter, closest first.
    `documents`: only these letters. Chosen here, so that closer passages of other letters never push them out."""
    from helo.reading.meaning import literal

    rows = conn.execute("""
        SELECT * FROM (
          SELECT x.document_id, x.page, x.text, 1 - (x.embedding <=> %(v)s::vector) AS close,
                 row_number() OVER (PARTITION BY x.document_id ORDER BY x.embedding <=> %(v)s::vector) AS rank
            FROM passages x WHERE x.model = %(model)s AND (%(only)s::uuid[] IS NULL OR x.document_id = ANY(%(only)s::uuid[]))) near
         WHERE rank <= %(per)s AND close >= %(least)s
         ORDER BY close DESC LIMIT %(limit)s""",
        {"v": literal(vector), "model": model, "per": per_letter, "least": least, "limit": limit, "only": documents}).fetchall()
    return [{"document": r["document_id"], "page": r["page"], "text": r["text"], "close": round(float(r["close"]), 3)} for r in rows]


# --- Questions (R19) ----------------------------------------------------------------------------------------------

def add_question(conn: psycopg.Connection, text, language: str, user: UUID | None) -> dict:
    text = " ".join(str(text or "").split())
    if not text:
        raise Refused("Write a question.", "question_empty")
    if len(text) > 300:
        raise Refused("Ask in fewer words.", "question_long")
    if language not in LANGUAGES:
        raise Refused("Unknown language.", "language_unknown")
    return conn.execute("""INSERT INTO questions (user_id, text, language) VALUES (%s, %s, %s)
                           RETURNING id, text, language, asked_at, state, answer""", [user, text, language]).fetchone()


def question(conn: psycopg.Connection, id) -> dict:
    try:
        key = _uuid(id)
    except NotFound:
        raise NotFound("This question does not exist, or it was deleted.", "question_not_found") from None
    row = conn.execute("SELECT id, text, language, asked_at, state, answer, answered_at FROM questions WHERE id = %s", [key]).fetchone()
    if not row:
        raise NotFound("This question does not exist, or it was deleted.", "question_not_found")
    return row


def questions(conn: psycopg.Connection, limit: int = 10) -> list[dict]:
    return conn.execute("""SELECT id, text, language, asked_at, state, answer, answered_at FROM questions
                            ORDER BY asked_at DESC LIMIT %s""", [limit]).fetchall()


def answer_question(conn: psycopg.Connection, id: UUID, answer: dict, failed: bool = False) -> None:
    plain = json.loads(json.dumps(answer, default=str))  # dates and ids as text, as the app receives them
    conn.execute("UPDATE questions SET answer = %s, state = %s, answered_at = now() WHERE id = %s",
                 [Jsonb(plain), "failed" if failed else "answered", id])


def delete_question(conn: psycopg.Connection, id) -> None:
    question(conn, id)
    conn.execute("DELETE FROM questions WHERE id = %s", [_uuid(id)])


def old_readings(conn: psycopg.Connection, usual: str, current: tuple[str, str]) -> list[UUID]:
    """Open letters whose reading was made by an older Helo, or by another model than the usual one."""
    return [r["id"] for r in conn.execute(f"""
        SELECT d.id FROM documents d JOIN LATERAL ({_SHOWN}) r ON true
         WHERE d.done_at IS NULL AND ((r.pipeline, r.prompt) <> (%(pipeline)s, %(prompt)s) OR r.reader <> %(usual)s)
         ORDER BY d.number""", {"usual": usual, "pipeline": current[0], "prompt": current[1]})]
