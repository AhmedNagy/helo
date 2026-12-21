"""Reads letters from the job queue, one at a time, for every household.

Only one worker runs at a time, also across programs: a session lock in PostgreSQL decides. One model fits in memory,
and a second worker would load another copy. The worker logs every step with numbers, counts and times, so that the
console shows what Helo is doing, but never what a letter, a question or an answer says.
"""

from __future__ import annotations

import logging
import threading
import time
import traceback
from collections.abc import Callable
from datetime import datetime, timezone
from uuid import UUID

import psycopg

from helo.db import Database
from helo.reading.deep import explain_in_detail
from helo.reading import meaning
from helo.reading.mac import MacError
from helo.reading.recognition import RecognitionError
from helo.reading.models import Reader, ReaderError, available_readers, check_allowed, usual_reader
from helo.reading.pages import UnreadableFile, load_pages
from helo.reading.extract import PROMPT_VERSION
from helo.reading.pipeline import LOAD_MODEL, PIPELINE_VERSION, STEPS, explanation_languages, read_document

from . import queue, questions, store
from .cache import Cache

LOCK = 0x68656C77  # "helw": the one worker
MISSING = "Helo's reading model was not found on this computer. The letter waits until it is back."
log = logging.getLogger("helo.worker")


def installed_readers() -> list[Reader]:
    return available_readers()[0]


class Worker:
    def __init__(self, db: Database, cache: Cache, readers: Callable[[], list[Reader]] = installed_readers,
                 embedder: meaning.Embedder | None = None, can_embed: Callable[[], bool] | None = None):
        self.db, self.cache, self.readers = db, cache, readers
        self.embedder, self.can_embed = embedder or meaning.Embedder(), can_embed or (lambda: meaning.installed())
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
            if job["kind"] == "question":
                return self._question(household, job)
            document = store.document(conn, job["document_id"])
            files = store.files(conn, document["id"])
        paths = self.cache.originals(household, document["id"], files)
        folder = self.cache.pages(household, document["id"])
        name = f"Letter {document['number']}"
        if job["kind"] == "meaning":
            return self._meaning(household, id, document, name)

        def step(text: str) -> None:
            with self.db.household(household) as conn:
                queue.step(conn, id, text)
            if text == LOAD_MODEL or text.startswith(("Detailed explanation: ", f"{STEPS[4]} in ")):  # the long ones, as they start
                log.info("%s:   %s", name, text[0].lower() + text[1:])

        def finished(number: int, done: dict) -> None:
            log.info("%s:   %d/%d %s: %s (%.1f s)", name, number, len(STEPS), done["name"].lower(), done["note"], done["seconds"])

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
                                       explain_in=explanation_languages(job["languages"]), progress=step, finished=finished)
                try:
                    pages = load_pages(paths, folder)  # already prepared by the reading, so this is quick
                except UnreadableFile:
                    pages = None
                with self.db.household(household) as conn:
                    store.save_reading(conn, document["id"], result, pages)
                    queue.finish(conn, id, result["error"])
                    if pages and self.can_embed():
                        queue.add(conn, document["id"], "meaning", self.embedder.model, [document["language"]])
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
                except (ReaderError, MacError, RecognitionError, UnreadableFile) as e:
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
        except (ReaderError, MacError, RecognitionError, UnreadableFile) as e:
            self._finish(household, id, str(e))
            log.info("%s: not done: %s", name, e)
        except Exception as e:  # noqa: BLE001 - one bad letter must not stop the others
            at = traceback.extract_tb(e.__traceback__)[-1]
            # The kind and place only: the message itself could quote the letter.
            log.error("%s: fault in Helo: %s in %s, line %d", name, type(e).__name__, at.filename.rsplit("/", 1)[-1], at.lineno)
            self._finish(household, id, f"Helo had a fault ({type(e).__name__}). Try again later.")

    def _question(self, household: UUID, job: dict) -> None:
        """A question in a person's own words. What Helo does is logged step by step, never the question or the answer."""
        name = f"Question {str(job['question_id'])[:4]}"

        def say(text: str) -> None:
            log.info("%s:   %s", name, text)
        reader = next((r for r in self.readers() if r.id == job["reader"]), None)
        if reader is None:
            log.warning("%s: %s", name, "Helo's reading model was not found on this computer. The question waits until it is back.")
            self.paused_until = time.monotonic() + 60
            return self._finish(household, job["id"], MISSING, waiting=True)
        waited = (datetime.now(timezone.utc) - job["created_at"]).total_seconds()
        log.info("%s: answering, model %s%s", name, reader.name, f", after waiting {waited:.0f} s" if waited >= 2 else "")
        begun = time.monotonic()
        try:
            reader.prepare()
            if (took := time.monotonic() - begun) >= 1:
                say(f"model loaded ({took:.1f} s)")
            with self.db.household(household) as conn:
                asked = conn.execute("SELECT text, language FROM questions WHERE id = %s", [job["question_id"]]).fetchone()
                if not asked:
                    return
                found = questions.answer(conn, reader, self.embedder, self.can_embed(), asked["text"], asked["language"],
                                         usual_reader(), (PIPELINE_VERSION, PROMPT_VERSION), say=say)
                store.answer_question(conn, job["question_id"], found)
                queue.finish(conn, job["id"])
        except psycopg.errors.ForeignKeyViolation:
            return  # deleted while Helo worked on it
        except ReaderError as e:  # the model failed: say so, instead of showing places as if it had looked and found no answer
            log.info("%s: not answered: %s", name, e)
            with self.db.household(household) as conn:
                store.answer_question(conn, job["question_id"], {"error": str(e)}, failed=True)
                queue.finish(conn, job["id"], str(e))
            return
        except Exception as e:  # noqa: BLE001 - the kind only: a message could quote a letter
            at = traceback.extract_tb(e.__traceback__)[-1]
            log.error("%s: fault in Helo: %s in %s, line %d", name, type(e).__name__, at.filename.rsplit("/", 1)[-1], at.lineno)
            with self.db.household(household) as conn:
                store.answer_question(conn, job["question_id"], {"error": f"Helo had a fault ({type(e).__name__}). Try again later."}, failed=True)
                queue.finish(conn, job["id"], f"Helo had a fault ({type(e).__name__}).")
            return
        log.info("%s: answered in %.1f s", name, time.monotonic() - begun)

    def _meaning(self, household: UUID, id: int, document: dict, name: str) -> None:
        """Vectors for the letter's passages. A letter that cannot get them is still found by its words."""
        if not self.can_embed():
            return self._finish(household, id, "The model for search by meaning is not installed on this computer.")
        with self.db.household(household) as conn:
            pages = [(p["number"], p["text"]) for p in conn.execute("SELECT number, text FROM pages WHERE document_id = %s ORDER BY number",
                                                                     [document["id"]])]
        passages = meaning.cut(pages)
        begun = time.monotonic()
        try:
            vectors = self.embedder.embed([p.text for p in passages])
        except meaning.MeaningError as e:
            log.info("%s: no search by meaning: %s", name, e)
            return self._finish(household, id, str(e))
        try:
            with self.db.household(household) as conn:
                store.save_passages(conn, document["id"], self.embedder.model, passages, vectors)
                queue.finish(conn, id)
        except psycopg.errors.ForeignKeyViolation:
            log.info("%s was deleted while Helo worked on it", name)
            return
        log.info("%s: %d passages for search by meaning in %.1f s", name, len(passages), time.monotonic() - begun)

    def _finish(self, household: UUID, id: int, error: str, waiting: bool = False) -> None:
        with self.db.household(household) as conn:
            if waiting:
                conn.execute("UPDATE jobs SET state = 'waiting', step = %s, attempts = attempts - 1 WHERE id = %s", [error, id])
            else:
                queue.finish(conn, id, error)
