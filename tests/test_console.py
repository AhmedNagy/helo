"""What the terminal shows, and above all what it must not show. All letters are invented."""

import io
import re
import sys
import threading
import time

import pytest

from evaluation.console import Console, Progress
from evaluation.jobs import Jobs, read
from evaluation.store import Store
from helo.reading import pipeline, process as programs, unsloth
from helo.reading.pages import Page

from test_workbench import LOCAL, TEXT, photo


class Terminal(io.StringIO):
    def isatty(self):
        return True


def document(tmp_path, monkeypatch, text=TEXT):
    pages = [Page(1, "page-1.jpg", 60, 80, [{"text": t, "confidence": 1.0, "box": [0.1, i / 10, 0.5, 0.05]} for i, t in enumerate(text)], "file")]
    monkeypatch.setattr(pipeline, "load_pages", lambda files, folder: pages)
    store = Store(tmp_path / "private", samples=tmp_path / "none", sample_work=tmp_path / "work")
    return store, store.add([photo()], {"language": "de", "title": "Secret gas bill", "arrival_date": "2026-12-10", "set": "development"})


def test_every_step_is_shown_and_nothing_from_the_letter(tmp_path, monkeypatch):
    store, d = document(tmp_path, monkeypatch)
    for out in (io.StringIO(), Terminal()):
        read(store, d, LOCAL, console=Console(out), place="1 of 1")
        shown = out.getvalue()
        assert all(f"{i}/5 {name}" in shown for i, name in enumerate(pipeline.STEPS, 1)) and "Done in" in shown
        for secret in ("Secret", "gas bill", "Stadtwerke", "Musterstadt", "80", "21.12", "2026-12"):
            assert secret not in shown, secret


def test_a_fault_names_the_place_but_not_the_message(tmp_path, monkeypatch):
    store, d = document(tmp_path, monkeypatch)
    monkeypatch.setattr(pipeline, "check", lambda *a: int("Frau Beispiel, 80,00 €"))
    out = io.StringIO()
    jobs = Jobs(store, Console(out))
    jobs.add(d, LOCAL)
    for _ in range(200):
        if not jobs.list():
            break
        time.sleep(0.02)
    time.sleep(0.05)
    assert "fault in Helo: ValueError" in out.getvalue() and "Beispiel" not in out.getvalue()


def test_text_cannot_control_the_terminal():
    out = io.StringIO()
    Console(out).say("a\x1b[2Jb\nc")
    assert re.fullmatch(r"\d\d:\d\d:\d\d  a\[2Jbc\n", out.getvalue())


def test_loading_is_shown_only_when_it_took_time(monkeypatch):
    clock = iter([0, 0, 47, 47, 100, 100, 100.2, 100.2])
    monkeypatch.setattr("evaluation.console.time.monotonic", lambda: next(clock))
    out = io.StringIO()
    for _ in range(2):
        p = Progress(Console(out), "de-001")
        p.step(pipeline.LOAD_MODEL)
        p.step("Extract facts")
    assert out.getvalue().count("Model loaded in 47 s") == 1 and out.getvalue().count("Model loaded") == 1


def test_a_closed_terminal_does_not_stop_the_reading():
    out = io.StringIO()
    out.close()
    Console(Terminal()).now("x")
    broken = Console.__new__(Console)
    broken._out, broken._live, broken._lock, broken._now = out, False, threading.RLock(), None
    broken.say("still fine")


def test_closing_does_not_wait_for_a_long_answer(tmp_path, monkeypatch):
    if not programs.sandbox():
        pytest.skip("needs a sandbox: macOS, or bubblewrap on Linux")
    worker = tmp_path / "worker.py"
    worker.write_text("import sys, time\nprint('{\"ready\": 1}', flush=True)\nfor _ in sys.stdin: time.sleep(60)\n")
    monkeypatch.setattr(unsloth, "WORKER", worker)
    monkeypatch.setattr(unsloth, "_python", lambda: __import__("pathlib").Path(sys.executable))
    monkeypatch.setattr(programs, "NO_NETWORK", "(version 1)(allow default)")
    monkeypatch.setattr(programs, "_lock", threading.RLock())  # the interrupted question keeps it until Helo has ended
    monkeypatch.setattr(programs, "_loaded", None)
    process, outcome = unsloth._Process(), []

    def ask():
        try:
            outcome.append(process.ask("m", {}))
        except unsloth.UnslothError as e:
            outcome.append(e)

    threading.Thread(target=ask, daemon=True).start()
    for _ in range(100):
        if process._running and process._running.poll() is None and process._model:
            break
        time.sleep(0.05)
    time.sleep(0.5)
    begun = time.monotonic()
    process.close()
    assert time.monotonic() - begun < 5
    process._running.wait(5)
    time.sleep(0.2)
    assert outcome == []  # the interrupted question ends neither as an answer nor as a failure
