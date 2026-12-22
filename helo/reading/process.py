"""A model in a program of its own, without network. The same handling for every engine that runs on this Mac.

The program gets one JSON request per line and gives one JSON answer per line. It runs in a macOS sandbox that blocks
the network, so a letter cannot leave this computer whatever the engine's settings are.
"""

from __future__ import annotations

import json
import os
import queue
import signal
import subprocess
import tempfile
import threading
from collections.abc import Callable

LOAD_SECONDS, ANSWER_SECONDS, IDLE_SECONDS = 600, 600, 600
TOO_BIG = "This model needs more memory than this computer has. Choose a smaller model."

# Everything else stays allowed, because the model needs the graphics processor and its own files.
NO_NETWORK = ("(version 1)(allow default)(deny network-outbound (remote ip))"
              "(deny network-inbound (local ip))(deny network-bind (local ip))")

_lock = threading.RLock()  # one for all engines: a loaded model takes about 20 GB, so there is only ever one
_loaded: ModelProcess | None = None


class ModelProcess:
    """One loaded model. It ends when idle, and when another engine needs the memory."""

    def __init__(self, engine: str, command: Callable[[str, str], list[str]], error: type[RuntimeError]):
        self.engine, self.command, self.error = engine, command, error  # command(model, folder for pictures) is what to run
        self._lock = _lock
        self._running: subprocess.Popen | None = None
        self._model = ""
        self._answers: queue.Queue = queue.Queue()
        self._idle: threading.Timer | None = None
        self._folder: tempfile.TemporaryDirectory | None = None
        self._closing = False

    def ready(self, model: str) -> bool:
        return self._model == model and self._running is not None and self._running.poll() is None

    def start(self, model: str) -> None:
        global _loaded
        with self._lock:
            if self.ready(model):
                return
            self.stop()
            if _loaded and _loaded is not self:
                _loaded.stop()
            env = os.environ | {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}
            self._answers = queue.Queue()
            self._folder = tempfile.TemporaryDirectory(prefix="helo-")  # only this user can open it
            self._running = subprocess.Popen(
                self.command(model, self._folder.name), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                text=True, encoding="utf-8", env=env, start_new_session=True)
            _loaded = self
            threading.Thread(target=self._listen, args=(self._running, self._answers), daemon=True).start()
            self._model = model
            self._receive(LOAD_SECONDS, f"{self.engine} could not load the model in time.")

    @staticmethod
    def _listen(process: subprocess.Popen, answers: queue.Queue) -> None:
        for line in process.stdout:
            answers.put(line)
        answers.put(None)

    def _receive(self, seconds: int, too_late: str) -> dict:
        try:
            line = self._answers.get(timeout=seconds)
        except queue.Empty:
            self.stop()
            raise self.error(too_late) from None
        if line is None:
            if self._closing:
                threading.Event().wait()  # Helo is ending. An interrupted letter must not be saved as a failed one.
            self.stop()
            raise self.error(f"{self.engine} stopped unexpectedly. Another loaded model may be using the memory: close it and try again.")
        answer = json.loads(line)
        if answer.get("stopped"):
            self.stop()  # it cannot answer anything, and holds memory others need
        if "error" in answer:
            raise self.error(answer["error"])
        return answer

    def ask(self, model: str, request: dict) -> str:
        with self._lock:
            if self._idle:
                self._idle.cancel()
            self.start(model)
            try:
                self._running.stdin.write(json.dumps(request) + "\n")
                self._running.stdin.flush()
            except OSError:
                self.stop()
                raise self.error(f"{self.engine} stopped unexpectedly.") from None
            try:
                return self.checked(self._receive(ANSWER_SECONDS, "The model took too long to answer.")["text"])
            finally:
                self._idle = threading.Timer(IDLE_SECONDS, self.stop)
                self._idle.daemon = True
                self._idle.start()

    def checked(self, text: str) -> str:
        """The answer, or an error for an engine that reports failures as an answer."""
        return text

    def stop(self) -> None:
        with self._lock:
            if self._idle:
                self._idle.cancel()
            process, self._running, self._model = self._running, None, ""
            if not process:
                return
            try:
                process.stdin.close()  # lets the engine end its own child process
                process.wait(10)
            except (OSError, subprocess.TimeoutExpired):
                pass
            self._kill(process)
            process.wait()
            if self._folder:
                self._folder.cleanup()

    def close(self) -> None:
        """Helo is ending: free the memory now, even in the middle of an answer."""
        if self._lock.acquire(timeout=0.5):
            try:
                return self.stop()
            finally:
                self._lock.release()
        self._closing = True
        if process := self._running:
            self._kill(process)
        if self._folder:
            self._folder.cleanup()

    @staticmethod
    def _kill(process: subprocess.Popen) -> None:
        try:
            os.killpg(process.pid, signal.SIGKILL)  # whatever is left of the group Helo started
        except (ProcessLookupError, PermissionError):
            pass
