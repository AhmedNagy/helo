"""Qwen4 through Strata's engine: the same model as the one from the Unsloth app, about twice as fast on this Mac (D78).

Strata (MIT) is a C++ engine for the graphics processor. Helo starts it through `worker.py` in a macOS sandbox without
network, and enforces the shape of every answer. `install.py` fetches and prepares the pinned files once:

    uv run python -m helo.reading.strata.install

They live in models/strata, beside the code and never committed. Helo runs the worker in the Unsloth app's Python,
because that already has the two libraries it needs (a tokenizer and llguidance).
"""

from __future__ import annotations

import atexit
import json
from pathlib import Path

from .. import unsloth
from ..process import NO_NETWORK, ModelProcess

WORKER = Path(__file__).with_name("worker.py")
FOLDER = Path(__file__).resolve().parents[3] / "models" / "strata"
DONE = "installed.json"  # written last, so a half-finished installation is never used
CONTEXT = 16_384  # tokens, as with the Unsloth app
MODEL = "Qwen4-35B-A3B-UD-IQ4_XS"


class StrataError(RuntimeError):
    """Safe to show and store: never quotes the document."""


def version() -> str | None:
    """What is installed, such as "Qwen4-35B-A3B-UD-IQ4_XS@252c8a4e, Strata 0.1.89". None if nothing usable is."""
    try:
        done = json.loads((FOLDER / DONE).read_text())
        whole = all((FOLDER / name).stat().st_size == size for name, size in done["files"].items())
        return done["version"] if whole and unsloth.installed() else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


_process = ModelProcess("Strata", lambda model, pictures: [
    "sandbox-exec", "-p", NO_NETWORK, str(unsloth._python()), str(WORKER), str(FOLDER), str(CONTEXT), pictures], StrataError)
atexit.register(_process.close)
prepare, ask, stop = _process.start, _process.ask, _process.stop
