"""Moves the letters of “My letters” from the workbench's private folder into the database.

Run by the owner (rule 3). Nothing in the private folder is changed or removed. A letter already in the database is
recognised by its files and skipped, so it is safe to run again.
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from uuid import UUID

from evaluation.store import Store
from helo.db import Database
from helo.reading.pages import index_name, load_pages

from . import store
from .cache import Cache


def import_letters(db: Database, cache: Cache, household: UUID, user: UUID, source: Store, *, samples: bool = False,
                   say: Callable[[str], None] = print) -> dict[str, int]:
    """With `samples`, the invented samples instead of the owner's letters: for trying the app without real letters."""
    counts = {"added": 0, "skipped": 0, "readings": 0}
    for d in source.documents():
        if d.sample != samples or (not samples and d.meta["set"] != "household"):
            continue
        uploads = [store.Upload(p.read_bytes(), p.name) for p in d.files]
        with db.household(household) as conn:
            try:
                row = store.add_document(conn, uploads, language=d.meta["language"], title=d.meta.get("title") or "",
                                         arrival_date=d.meta.get("arrival_date"), served_date=d.meta.get("served_date"), user=user,
                                         invented=bool(d.meta.get("invented")), redacted=bool(d.meta.get("redacted")))
            except store.Duplicate as e:
                say(f"{d.id}: already there as letter {e.number}")
                counts["skipped"] += 1
                continue
            conn.execute("UPDATE documents SET added_at = %s::date WHERE id = %s", [d.meta.get("added") or "today", row["id"]])
            if d.meta.get("done"):
                conn.execute("UPDATE documents SET done_at = now() WHERE id = %s", [row["id"]])
            for path in d.readings():
                result = json.loads(path.read_text(encoding="utf-8"))
                detailed, _ = result.pop("detailed", {}), result.pop("judged", None)
                reading = store.save_reading(conn, row["id"], result, None)
                for language, detail in detailed.items():
                    store.save_detail(conn, reading, language, detail)
                counts["readings"] += 1
            for key, day in (d.meta.get("confirmed") or {}).items():
                try:
                    store.answer(conn, row["id"], key, day, user)
                except store.Refused:
                    say(f"{d.id}: a confirmed date no longer matches what Helo read, and was left out")
            files = store.files(conn, row["id"])
        _pages(db, cache, household, row["id"], files, d.pages)
        counts["added"] += 1
        say(f"{d.id}: now letter {row['number']}")
    return counts


def _pages(db: Database, cache: Cache, household: UUID, document: UUID, files: list[dict], old) -> None:
    """Pictures already made are copied. The text of the pages is kept for search when it was read the current way."""
    folder = cache.pages(household, document)
    if not (old / index_name()).exists():
        return  # made again when somebody opens the letter, and kept for search at the next reading
    for item in old.iterdir():
        if item.is_file() and not item.name.startswith("."):
            shutil.copy2(item, folder / item.name)
    pages = load_pages(cache.originals(household, document, files), folder)
    with db.household(household) as conn:
        conn.execute("DELETE FROM pages WHERE document_id = %s", [document])
        with conn.cursor() as cur:
            cur.executemany("INSERT INTO pages (document_id, number, width, height, text_from, text) VALUES (%s, %s, %s, %s, %s, %s)",
                            [(document, p.number, p.width, p.height, p.text_from, p.text) for p in pages])
