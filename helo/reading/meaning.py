"""Search by meaning: the text of each page cut into passages, and a vector for each from a local embedding model.

One multilingual model for every letter, so that a question in English or Arabic finds a German letter (D57, D73).
The model runs in Unsloth's Python on this computer, in a sandbox without network, like the reading model. Each vector
records the model and version that made it: vectors of two models are never compared, and a new model means making
them again, in the background (a lesson from paperless-ngx). Until then, search by words still works.

A model only places texts near each other. It writes nothing, and nothing it does decides a date or an amount.
"""

from __future__ import annotations

import json
import os
import queue
import re
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path

from . import unsloth

NAME = "BAAI/bge-m3"
REVISION = "5617a9f61b028005a4858fdac845db406aefb181"  # pinned: the files downloaded can never change under Helo
MODEL = f"bge-m3@{REVISION[:7]}"
DIMENSIONS = 1024
WORKER = Path(__file__).parent / "unsloth" / "embed_worker.py"
_FILES = ("pytorch_model.bin", "config.json", "modules.json", "tokenizer.json", "sentencepiece.bpe.model")

PASSAGE = 700  # characters: about a paragraph, so a match points to a place a person can find
OVERLAP = 120  # a sentence cut at a border still stands whole in one of the two passages
LOAD_SECONDS, ANSWER_SECONDS, IDLE_SECONDS = 180, 120, 600


class MeaningError(RuntimeError):
    """Safe to show and store: never quotes a letter."""


@dataclass(frozen=True)
class Passage:
    page: int
    number: int
    start: int
    text: str


MODELS = Path(__file__).resolve().parents[2] / "models"  # beside the code, never committed (.gitignore)


def folder() -> Path | None:
    """The pinned model's files in models/bge-m3 beside the code, with a REVISION file naming this version.

    Only there: the owner keeps Helo's models in the project, not in the Hugging Face cache. A copy of another version
    is not used, because its vectors would not match the ones already made. Nothing else on the computer is searched."""
    own = Path(os.environ.get("HELO_MODELS") or MODELS) / "bge-m3"
    try:
        if (own / "REVISION").read_text().strip() == REVISION and all((own / f).exists() for f in _FILES):
            return own
    except OSError:
        pass
    return None


def installed() -> bool:
    """Whether the pinned model is completely in models/bge-m3, and Unsloth's Python can run it."""
    return unsloth.installed() and folder() is not None


_END = re.compile(r"(?<=[.!?:;؟۔])\s+|\n\s*\n")


def cut(pages: list[tuple[int, str]], size: int = PASSAGE, overlap: int = OVERLAP) -> list[Passage]:
    """Passages of about `size` characters, ending after a sentence where one ends near the border.

    Spaces are made single, so `start` counts in the page's text with single spaces. Empty pages give nothing.
    """
    out: list[Passage] = []
    for page, raw in pages:
        text = " ".join(raw.split())
        at = 0
        while at < len(text):
            end = min(len(text), at + size)
            if end < len(text):
                ends = [m.end() for m in _END.finditer(text, at + size // 2, end)]
                if ends:
                    end = ends[-1]
                elif (space := text.rfind(" ", at + size // 2, end)) > at:
                    end = space + 1
            part = text[at:end].strip()
            if part:
                out.append(Passage(page, len(out), at, part))
            if end >= len(text):
                break
            following = max(end - overlap, at + 1)
            if sentence := _END.search(text, following, end):  # the overlap starts with a whole sentence
                at = sentence.end()
            else:
                space = text.find(" ", following, end)
                at = space + 1 if space >= 0 else following
    return out


def literal(vector: list[float]) -> str:
    """A vector as pgvector reads it, without a dependency on pgvector's Python package."""
    return "[" + ",".join(f"{x:.6f}" for x in vector) + "]"


class Embedder:
    """The embedding model in its own process: started when first needed, ended after ten idle minutes or by close().

    One instance serves the worker and the search requests of the server; a lock keeps their requests apart.
    """

    model = MODEL

    def __init__(self):
        self._lock = threading.Lock()
        self._running: subprocess.Popen | None = None
        self._answers: queue.Queue = queue.Queue()
        self._idle: threading.Timer | None = None

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        with self._lock:
            if self._idle:
                self._idle.cancel()
            self._start()
            try:
                self._running.stdin.write(json.dumps({"texts": texts}) + "\n")
                self._running.stdin.flush()
            except OSError:
                self._stop()
                raise MeaningError("The embedding model stopped unexpectedly.") from None
            vectors = self._receive(ANSWER_SECONDS)["vectors"]
            self._idle = threading.Timer(IDLE_SECONDS, self.close)
            self._idle.daemon = True
            self._idle.start()
        if len(vectors) != len(texts) or any(len(v) != DIMENSIONS for v in vectors):
            raise MeaningError("The embedding model gave an unexpected answer.")
        return vectors

    def close(self) -> None:
        with self._lock:
            self._stop()

    def _start(self) -> None:
        if self._running and self._running.poll() is None:
            return
        where = folder()
        if not unsloth.installed() or where is None:
            raise MeaningError("The model for search by meaning is not installed on this computer.")
        env = os.environ | {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "TOKENIZERS_PARALLELISM": "false"}
        self._answers = queue.Queue()
        self._running = subprocess.Popen(
            ["sandbox-exec", "-p", unsloth.NO_NETWORK, str(unsloth._python()), str(WORKER), str(where)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", env=env,
            start_new_session=True)
        threading.Thread(target=self._listen, args=(self._running, self._answers), daemon=True).start()
        self._receive(LOAD_SECONDS)

    @staticmethod
    def _listen(process: subprocess.Popen, answers: queue.Queue) -> None:
        for line in process.stdout:
            answers.put(line)
        answers.put(None)

    def _receive(self, seconds: int) -> dict:
        try:
            line = self._answers.get(timeout=seconds)
        except queue.Empty:
            self._stop()
            raise MeaningError("The embedding model took too long.") from None
        if line is None:
            self._stop()
            raise MeaningError("The embedding model stopped unexpectedly.")
        answer = json.loads(line)
        if "error" in answer:
            self._stop()
            raise MeaningError(answer["error"])
        return answer

    def _stop(self) -> None:
        if self._idle:
            self._idle.cancel()
            self._idle = None
        if self._running and self._running.poll() is None:
            self._running.terminate()
            try:
                self._running.wait(10)
            except subprocess.TimeoutExpired:
                self._running.kill()
        self._running = None
