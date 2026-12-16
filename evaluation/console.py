"""Says in the terminal what Helo is doing and how far it has got.

Never prints anything from a letter: no title, sender, amount or date. Only its
number, the step, counts and times. Terminal output gets copied and saved.
"""

from __future__ import annotations

import shutil
import sys
import threading
import time
from contextlib import contextmanager
from typing import TextIO

from helo.reading.extract import LANGUAGES
from helo.reading.pipeline import LOAD_MODEL, STEPS


def duration(seconds: float) -> str:
    return f"{seconds:.1f} s" if seconds < 10 and isinstance(seconds, float) else f"{seconds:.0f} s" if seconds < 60 else f"{int(seconds // 60)} min {int(seconds % 60):02d} s"


class Console:
    """Finished steps become lines. In a terminal, the current step stays below them with a running clock."""

    def __init__(self, out: TextIO | None = None):
        self._out = out or sys.stdout
        self._live = self._out.isatty()
        self._lock = threading.RLock()
        self._now: tuple[str, float] | None = None

    def say(self, text: str = "", stamp: bool = True) -> None:
        # Unprintable characters could control the terminal.
        text = "".join(c for c in text if c.isprintable())
        with self._lock:
            self._write(("\r\x1b[K" if self._live else "") + (time.strftime("%H:%M:%S  ") if stamp and text else "") + text + "\n")
            self._draw()

    def now(self, text: str | None) -> None:
        with self._lock:
            self._now = (text, time.monotonic()) if text else None
            if self._live:
                self._write("\r\x1b[K")
                self._draw()
            elif text:
                self.say(text)

    def _draw(self) -> None:
        if self._live and self._now:
            text, since = self._now
            line = f"          {text} … {duration(int(time.monotonic() - since))}"
            self._write("\r\x1b[K" + line[: shutil.get_terminal_size().columns - 1])

    def _write(self, text: str) -> None:
        try:
            self._out.write(text)
            self._out.flush()
        except (OSError, ValueError):
            pass  # a closed terminal must not stop the reading

    @contextmanager
    def clock(self):
        """Moves the clock of the current step while something is being read."""
        stop = threading.Event()

        def run() -> None:
            while not stop.wait(1):
                with self._lock:
                    self._draw()

        thread = threading.Thread(target=run, daemon=True)
        if self._live:
            thread.start()
        try:
            yield
        finally:
            stop.set()
            if self._live:
                thread.join()
            self.now(None)


class Silent(Console):
    def say(self, text: str = "", stamp: bool = True) -> None: ...

    def now(self, text: str | None) -> None: ...


class Progress:
    """Reports on one letter. `step` and `finished` are called by the pipeline."""

    def __init__(self, console: Console, document: str, place: str = ""):
        self.console, self.document, self.place = console, document, place
        self._loading: float | None = None

    def begin(self, reader: str) -> None:
        self.console.say(f"{self.document}  Reading, model: {reader}{f' ({self.place})' if self.place else ''}")

    def step(self, text: str) -> None:
        if self._loading is not None and (took := time.monotonic() - self._loading) >= 1:
            self.console.say(f"{self.document}  Model loaded in {duration(took)}")
        self._loading = time.monotonic() if text == LOAD_MODEL else None
        number = next((f"{i}/{len(STEPS)} " for i, s in enumerate(STEPS, 1) if text.startswith(s)), "")
        self.console.now(f"{self.document}  {number}{text}")

    def finished(self, number: int, step: dict) -> None:
        self.console.say(f"{self.document}  {number}/{len(STEPS)} {step['name']:19}  {duration(step['seconds']):>12}  "
                         f"{'' if step['ok'] else '! '}{step['note']}")

    def end(self, result: dict) -> None:
        if result["error"]:
            text = f"FAILED after {duration(result['seconds'])}"
        else:
            text = f"Done in {duration(result['seconds'])}, " + ("please check the uncertain details" if result["needs_confirmation"] else "all details confirmed in the letter")
            if flagged := [LANGUAGES[l] for l, e in result["explanations"].items() if e.get("problems")]:
                text += f". Explanation may be wrong in: {', '.join(flagged)}"
        self.console.now(None)
        self.console.say(f"{self.document}  {text}")
