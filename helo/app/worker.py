"""Reads letters from the job queue, one at a time, for every household.

Only one worker runs at a time, also across programs: a session lock in PostgreSQL decides. One model fits in memory,
and a second worker would load another copy. The worker logs numbers, steps and times, never what a letter says.
"""

from __future__ import annotations

import logging
import threading
import time
import traceback
from collections.abc import Callable
from uuid import UUID

import psycopg

from helo.db import Database
from helo.reading.deep import explain_in_detail
from helo.reading.mac import MacError
from helo.reading.models import Reader, ReaderError, available_readers, check_allowed
from helo.reading.pages import UnreadableFile, load_pages
from helo.reading.pipeline import LOAD_MODEL, explanation_languages, read_document

from . import queue, store
from .cache import Cache

LOCK = 0x68656C77  # "helw": the one worker
MISSING = "Helo's reading model was not found on this computer. The letter waits until it is back."
log = logging.getLogger("helo.worker")


def installed_readers() -> list[Reader]:
    return available_readers()[0]


class Worker:
    def __init__(self, db: Database, cache: Cache, readers: Callable[[], list[Reader]] = installed_readers):
        self.db, self.cache, self.readers = db, cache, readers
        self.paused_until = 0.0  # while the model is missing, letters wait instead of failing

    # --- The loop ---------------------------------------------------------------------------------------------------

    def run(self, stop: threading.Event) -> None:
        """Until `stop` is set. Waits for another worker, and for the database when it is gone."""
        said = None
        while not stop.is_set():
            try:
                with self.db.connection() as conn:
                    if not conn.execute("SELECT pg_try_advisory_lock(%s) AS mine", [LOCK]).fetchone()["mine"]:
                        if said != "other":
                            log.info("Another Helo is reading letters. Waiting until it stops")
                            said = "other"
                        stop.wait(30)
                        continue
                    if moved := queue.recover(self.db):
                        log.info("%d letter%s interrupted earlier will be read again", moved, "" if moved == 1 else "s")
                    conn.execute(f"LISTEN {queue.CHANNEL}")
                    said = None
                    while not stop.is_set():
                        if not self.run_once():
                            for _ in conn.notifies(timeout=5, stop_after=1):
                                pass
            except psycopg.OperationalError:
                if said != "database":
                    log.warning("The database cannot be reached. Trying again every 10 seconds")
                    said = "database"
                stop.wait(10)

    def run_once(self) -> bool:
        """Do the oldest waiting job. False if there was none, or while the model is missing."""
        if time.monotonic() < self.paused_until or not (claimed := queue.claim(self.db)):
            return False
        self.process(*claimed)
        return True

    # --- One job ----------------------------------------------------------------------------------------------------

    def process(self, id: int, household: UUID) -> None:
        with self.db.household(household) as conn:
            job = queue.get(conn, id)
            if not job:
                return  # its letter was deleted after the job was taken, and the job with it
            document = store.document(conn, job["document_id"])
            files = store.files(conn, document["id"])
        paths = self.cache.originals(household, document["id"], files)
        folder = self.cache.pages(household, document["id"])
        name = f"Letter {document['number']}"

        def step(text: str) -> None:
            with self.db.household(household) as conn:
                queue.step(conn, id, text)

        reader = next((r for r in self.readers() if r.id == job["reader"]), None)
        if reader is None:
            log.warning("%s: %s", name, MISSING)
            self.paused_until = time.monotonic() + 60
            return self._finish(household, id, MISSING, waiting=True)
        begun = time.monotonic()
        try:
            check_allowed(reader, invented=document["invented"], redacted=document["redacted"])
            if job["kind"] == "read":
                log.info("%s: reading, model %s", name, reader.name)
                result = read_document(paths, folder, reader, arrived=document["arrival_date"], served=document["served_date"],
                                       invented=document["invented"], redacted=document["redacted"],
                                       explain_in=explanation_languages(job["languages"]), progress=step)
                try:
                    pages = load_pages(paths, folder)  # already prepared by the reading, so this is quick
                except UnreadableFile:
                    pages = None
                with self.db.household(household) as conn:
                    store.save_reading(conn, document["id"], result, pages)
                    queue.finish(conn, id, result["error"])
                log.info("%s: %s in %d s", name, "could not be read" if result["error"] else "read", time.monotonic() - begun)
            else:
                (language,) = job["languages"]
                with self.db.household(household) as conn:
                    reading = store.newest_reading(conn, document["id"], reader.id)
                if not reading:
                    return self._finish(household, id, "Let Helo read this letter first.")
                log.info("%s: detailed explanation, model %s", name, reader.name)
                try:
                    step(LOAD_MODEL)
                    reader.prepare()
                    detail = explain_in_detail(reader, load_pages(paths, folder), reading["result"], language, lambda part: step(f"Detailed explanation: {part}"))
                except (ReaderError, MacError, UnreadableFile) as e:
                    with self.db.household(household) as conn:
                        if not conn.execute("SELECT 1 FROM detailed_explanations WHERE reading_id = %s AND language = %s",
                                            [reading["id"], language]).fetchone():
                            store.save_detail(conn, reading["id"], language, {"error": str(e)})  # an earlier explanation is worth more
                        queue.finish(conn, id, str(e))
                    log.info("%s: not explained in detail: %s", name, e)
                    return
                with self.db.household(household) as conn:
                    store.save_detail(conn, reading["id"], language, detail)
                    queue.finish(conn, id)
                log.info("%s: explained in detail in %d s", name, time.monotonic() - begun)
        except psycopg.errors.ForeignKeyViolation:
            # Deleted while it was being read. Its job went with it.
            self.cache.forget(household, document["id"])
            log.info("%s was deleted while Helo worked on it", name)
        except (ReaderError, MacError, UnreadableFile) as e:
            self._finish(household, id, str(e))
            log.info("%s: not done: %s", name, e)
        except Exception as e:  # noqa: BLE001 - one bad letter must not stop the others
            at = traceback.extract_tb(e.__traceback__)[-1]
            # The kind and place only: the message itself could quote the letter.
            log.error("%s: fault in Helo: %s in %s, line %d", name, type(e).__name__, at.filename.rsplit("/", 1)[-1], at.lineno)
            self._finish(household, id, f"Helo had a fault ({type(e).__name__}). Try again later.")

    def _finish(self, household: UUID, id: int, error: str, waiting: bool = False) -> None:
        with self.db.household(household) as conn:
            if waiting:
                conn.execute("UPDATE jobs SET state = 'waiting', step = %s, attempts = attempts - 1 WHERE id = %s", [error, id])
            else:
                queue.finish(conn, id, error)
