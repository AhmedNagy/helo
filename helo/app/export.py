"""Everything of one household as a ZIP file (R22): the original files unchanged, and the data as JSON, an open format.

Left out on purpose: password hashes, and the fingerprints of sessions and calendar addresses. They would help nobody
read their letters, and could help somebody who finds the file.
"""

from __future__ import annotations

import json
import zipfile
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import psycopg

README = """Helo export of the household "{name}", made {made}.

letters.json   every letter: its details, what Helo read (readings), the dates you confirmed (answers) and every change
people.json    the people of the household and who signs in (without passwords)
calendars.json calendar subscriptions (without their secret addresses)
questions.json the questions asked about the letters, and what Helo answered
files/         the original files, unchanged, named after the letter's number and the page's position

JSON is an open format: any text editor can open it, and other programs can read it.
"""


def _plain(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, (UUID, Decimal)):
        return str(value)
    if isinstance(value, memoryview):
        return None
    raise TypeError(type(value).__name__)


def _dump(data) -> str:
    return json.dumps(data, ensure_ascii=False, indent=1, default=_plain)


def export(conn: psycopg.Connection, target: Path) -> dict:
    """Writes the ZIP file. `conn` belongs to one household, so nothing of another can end up in it. Returns counts."""
    household = conn.execute("SELECT id, name, created_at FROM households").fetchone()
    letters = conn.execute("""SELECT id, number, title, language, arrival_date, served_date, added_at, done_at, invented, redacted,
                                     concerns AS concerns_person
                                FROM documents ORDER BY number""").fetchall()
    by_letter = {d["id"]: d | {"files": [], "readings": [], "answers": [], "changes": []} for d in letters}
    for f in conn.execute("SELECT document_id, position, kind, name, size, sha256 FROM document_files ORDER BY document_id, position"):
        by_letter[f["document_id"]]["files"].append({k: f[k] for k in ("position", "kind", "name", "size", "sha256")})
    detailed: dict = {}
    for x in conn.execute("SELECT reading_id, language, detail, written_at FROM detailed_explanations"):
        detailed.setdefault(x["reading_id"], {})[x["language"]] = x["detail"] | {"written_at": x["written_at"]}
    for r in conn.execute("SELECT id, document_id, reader, reader_name, pipeline, read_at, error, result FROM readings ORDER BY read_at"):
        by_letter[r["document_id"]]["readings"].append({k: r[k] for k in ("id", "reader", "reader_name", "pipeline", "read_at", "error", "result")}
                                                       | {"detailed": detailed.get(r["id"], {})})
    for a in conn.execute("SELECT document_id, key, date, at FROM answers"):
        by_letter[a["document_id"]]["answers"].append({k: a[k] for k in ("key", "date", "at")})
    for c in conn.execute("""SELECT c.document_id, c.field, c.key, c.old_value, c.new_value, c.at, u.name AS by
                               FROM changes c LEFT JOIN users u ON u.id = c.user_id ORDER BY c.at, c.id"""):
        by_letter[c["document_id"]]["changes"].append({k: c[k] for k in ("field", "key", "old_value", "new_value", "at", "by")})
    people = conn.execute("SELECT id, name, created_at FROM people ORDER BY created_at").fetchall()
    users = conn.execute("""SELECT id, login, name, person_id, language, explain_in, is_admin, created_at, disabled_at
                              FROM users ORDER BY created_at""").fetchall()
    calendars = conn.execute("SELECT id, name, person_id, created_at, last_fetched_at FROM calendars ORDER BY created_at").fetchall()
    asked = conn.execute("SELECT id, user_id, text, language, asked_at, state, answer, answered_at FROM questions ORDER BY asked_at").fetchall()

    files = 0
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("README.txt", README.format(name=household["name"], made=datetime.now().strftime("%d %B %Y, %H:%M")))
        z.writestr("letters.json", _dump(list(by_letter.values())))
        z.writestr("people.json", _dump({"household": household, "people": people, "users": users}))
        z.writestr("calendars.json", _dump(calendars))
        z.writestr("questions.json", _dump(asked))
        # One file at a time: a household's originals can be larger than memory.
        for d in letters:
            for f in by_letter[d["id"]]["files"]:
                row = conn.execute("SELECT content FROM document_files WHERE document_id = %s AND position = %s", [d["id"], f["position"]]).fetchone()
                z.writestr(f"files/letter-{d['number']:04d}-{f['position']}{f['kind']}", bytes(row["content"]), compress_type=zipfile.ZIP_STORED)
                files += 1
    return {"letters": len(letters), "files": files}
