"""Reads documents one after another in the background, because a local model can only do one at a time."""

from __future__ import annotations

import itertools
import queue
import threading
import time
import traceback

from helo.reading.models import Reader, ReaderError
from helo.reading.pipeline import read_document

from .console import Console, Progress, Silent
from .store import Document, Store, StoreError


class Jobs:
    def __init__(self, store: Store, console: Console | None = None):
        self.store, self.console = store, console or Silent()
        self._queue: queue.Queue = queue.Queue()
        self._jobs: dict[int, dict] = {}
        self._ids = itertools.count(1)
        self._lock = threading.Lock()
        threading.Thread(target=self._work, daemon=True, name="helo-reading").start()

    def add(self, document: Document, reader: Reader) -> None:
        self.store.check_readable(document)
        with self._lock:
            if any(j["document"] == document.id and j["reader"] == reader.id and j["state"] in ("waiting", "reading") for j in self._jobs.values()):
                return
            id = next(self._ids)
            self._jobs[id] = {"id": id, "document": document.id, "reader": reader.id, "state": "waiting", "step": "Waiting", "since": time.time()}
        self._queue.put((id, document.id, reader))

    def cancel_waiting(self) -> None:
        with self._lock:
            waiting = [j for j in self._jobs.values() if j["state"] == "waiting"]
            for j in waiting:
                j["state"] = "cancelled"
        self.console.say(f"Stopped. {len(waiting)} waiting letter{'s' if len(waiting) != 1 else ''} will not be read")

    def list(self) -> list[dict]:
        with self._lock:
            return [dict(j) for j in self._jobs.values() if j["state"] in ("waiting", "reading")]

    def busy(self, document: str) -> bool:
        return any(j["document"] == document for j in self.list())

    def _set(self, id: int, **change) -> None:
        with self._lock:
            self._jobs[id].update(change)

    def _work(self) -> None:
        while True:
            id, document_id, reader = self._queue.get()
            if self._jobs[id]["state"] == "cancelled":
                continue
            self._set(id, state="reading", since=time.time())
            waiting = sum(j["state"] == "waiting" for j in self.list())
            try:
                read(self.store, self.store.get(document_id), reader, lambda step: self._set(id, step=step), self.console,
                     f"{waiting} more waiting" if waiting else "")
                self._set(id, state="done")
            except (KeyError, StoreError, ReaderError) as e:
                self._set(id, state="failed", step=str(e))
                self.console.say(f"{document_id}  NOT READ: {e}")
            except Exception as e:  # noqa: BLE001 - one bad document must not stop the rest
                self._set(id, state="failed", step=type(e).__name__)
                # The kind and place only: the message itself could quote the letter.
                at = traceback.extract_tb(e.__traceback__)[-1]
                self.console.say(f"{document_id}  NOT READ, fault in Helo: {type(e).__name__} in {at.filename.rsplit('/', 1)[-1]}, line {at.lineno}")


def read(store: Store, document: Document, reader: Reader, progress=lambda _: None,
         console: Console | None = None, place: str = "") -> dict:
    """Read one document and keep the result, including a failure."""
    store.check_readable(document)
    report = Progress(console or Silent(), document.id, place)
    report.begin(reader.name)

    def step(text: str) -> None:
        progress(text)
        report.step(text)

    with report.console.clock():
        result = read_document(document.files, document.pages, reader, arrived=document.arrived, served=document.served,
                               invented=document.meta["invented"], redacted=document.meta["redacted"], progress=step, finished=report.finished)
    document.save_reading(result)
    report.end(result)
    return result
