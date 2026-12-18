"""Uses the models already installed with the Unsloth app, without copying them.

Helo starts Unsloth's own Python with `worker.py`. The process runs in a macOS
sandbox without any network access, so a letter cannot leave this computer
whatever Unsloth's settings are. It needs neither Unsloth's server nor an API key.
"""

from __future__ import annotations

import atexit
import json
import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path

WORKER = Path(__file__).with_name("worker.py")
CONTEXT = 16_384  # tokens; a letter of eight pages fits
LOAD_SECONDS, ANSWER_SECONDS, IDLE_SECONDS = 600, 600, 600
TOO_BIG = "This model needs more memory than this computer has. Choose a smaller model."

# Everything else stays allowed, because the model needs the graphics processor and its own files.
NO_NETWORK = ("(version 1)(allow default)(deny network-outbound (remote ip))"
              "(deny network-inbound (local ip))(deny network-bind (local ip))")


class UnslothError(RuntimeError):
    """Safe to show and store: never quotes the document."""


@dataclass(frozen=True)
class Model:
    id: str  # such as unsloth/Qwen4-35B-A3B-MLX-4bit
    version: str
    sees: bool = False  # can read pictures


def _python() -> Path:
    return Path.home() / ".unsloth/studio/unsloth_studio/bin/python"


def _model_folder() -> Path:
    if folder := os.environ.get("HF_HUB_CACHE"):
        return Path(folder)
    return Path(os.environ.get("HF_HOME") or Path.home() / ".cache/huggingface") / "hub"


def installed() -> bool:
    return sys.platform == "darwin" and shutil.which("sandbox-exec") is not None and _python().exists()


def models() -> list[Model]:
    """Completely downloaded language models in Apple's MLX format."""
    found = []
    for folder in sorted(_model_folder().glob("models--*")):
        try:
            revision = (folder / "refs/main").read_text().strip()
            snapshot = folder / "snapshots" / revision
            config = json.loads((snapshot / "config.json").read_text())
            index = snapshot / "model.safetensors.index.json"
            files = set(json.loads(index.read_text())["weight_map"].values()) if index.exists() else {"model.safetensors"}
        except (OSError, ValueError, KeyError):
            continue
        name = folder.name.removeprefix("models--").replace("--", "/")
        if "quantization" not in config or "embed" in name.lower() or not all((snapshot / f).exists() for f in files):
            continue
        found.append(Model(name, f"{name}@{revision[:8]}", "vision_config" in config))
    return found


class _Process:
    """One loaded model. It keeps about 20 GB of memory, so there is only ever one, and it ends when idle."""

    def __init__(self):
        self._lock = threading.RLock()
        self._running: subprocess.Popen | None = None
        self._model = ""
        self._answers: queue.Queue = queue.Queue()
        self._idle: threading.Timer | None = None
        self._closing = False

    def ready(self, model: str) -> bool:
        return self._model == model and self._running is not None and self._running.poll() is None

    def start(self, model: str) -> None:
        with self._lock:
            if self.ready(model):
                return
            self.stop()
            env = os.environ | {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}
            self._answers = queue.Queue()
            self._running = subprocess.Popen(
                ["sandbox-exec", "-p", NO_NETWORK, str(_python()), str(WORKER), model, str(CONTEXT)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", env=env,
                start_new_session=True)
            threading.Thread(target=self._listen, args=(self._running, self._answers), daemon=True).start()
            self._model = model
            self._receive(LOAD_SECONDS, "Unsloth could not load the model in time.")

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
            raise UnslothError(too_late) from None
        if line is None:
            if self._closing:
                threading.Event().wait()  # Helo is ending. An interrupted letter must not be saved as a failed one.
            self.stop()
            raise UnslothError("Unsloth stopped unexpectedly. Another loaded model may be using the memory: close it and try again.")
        answer = json.loads(line)
        if "error" in answer:
            raise UnslothError(answer["error"])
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
                raise UnslothError("Unsloth stopped unexpectedly.") from None
            try:
                text = self._receive(ANSWER_SECONDS, "The model took too long to answer.")["text"]
                if text.startswith("Error:"):  # Unsloth reports some failures as the answer. Its wording is not shown.
                    if re.search(r"insufficient memory|out ?of ?memory", text, re.I):
                        self.stop()  # it cannot answer anything, and holds memory others need
                        raise UnslothError(TOO_BIG)
                    raise UnslothError("Unsloth could not answer.")
                return text
            finally:
                self._idle = threading.Timer(IDLE_SECONDS, self.stop)
                self._idle.daemon = True
                self._idle.start()

    def stop(self) -> None:
        with self._lock:
            if self._idle:
                self._idle.cancel()
            process, self._running, self._model = self._running, None, ""
            if not process:
                return
            try:
                process.stdin.close()  # lets Unsloth end its own child process
                process.wait(10)
            except (OSError, subprocess.TimeoutExpired):
                pass
            try:
                os.killpg(process.pid, signal.SIGKILL)  # whatever is left of the group Helo started
            except (ProcessLookupError, PermissionError):
                pass
            process.wait()

    def close(self) -> None:
        """Helo is ending: free the memory now, even in the middle of an answer."""
        if self._lock.acquire(timeout=0.5):
            try:
                return self.stop()
            finally:
                self._lock.release()
        self._closing = True
        if process := self._running:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass


_process = _Process()
atexit.register(_process.close)
prepare, ask, stop = _process.start, _process.ask, _process.stop
