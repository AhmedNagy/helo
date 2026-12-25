"""Qwen4 through Strata's engine, on a Mac (D78) or on a PC with an NVIDIA card (D86). `hardware.py` tells which.

Strata (MIT) is a C++ engine for the graphics processor. Helo starts it through `worker.py` in a sandbox without
network, and enforces the shape of every answer. `install.py` fetches and prepares the pinned files once:

    uv run python -m helo.reading.strata.install

They live in models/strata, beside the code and never committed. The model is the same file on both, only the engine
differs. The worker needs two libraries, a tokenizer and llguidance: on a Mac the Unsloth app's Python has them, on a PC
Helo's own (pyproject.toml).
"""

from __future__ import annotations

import atexit
import json
import sys
from pathlib import Path

from .. import unsloth
from ..hardware import machine
from ..process import ModelProcess, sandbox, without_network

WORKER = Path(__file__).with_name("worker.py")
FOLDER = Path(__file__).resolve().parents[3] / "models" / "strata"
DONE = "installed.json"  # written last, so a half-finished installation is never used
CONTEXT = 16_384  # tokens, as with the Unsloth app
MODEL = "Qwen4-35B-A3B-UD-IQ4_XS"


class StrataError(RuntimeError):
    """Safe to show and store: never quotes the document."""


def _python() -> Path:
    return unsloth._python() if machine().kind == "metal" else Path(sys.executable)


def missing() -> str:
    """Why this computer cannot run the engine at all. Empty if it can."""
    here = machine()
    if here.kind is None:
        return here.why
    if sandbox() is None:
        return "No sandbox that blocks the network. On Linux, install bubblewrap: sudo apt install bubblewrap"
    if not _python().exists():
        return "This needs the Unsloth app: Helo uses its Python."
    return ""


def version() -> str | None:
    """What is installed, such as "Qwen4-35B-A3B-UD-IQ4_XS@252c8a4e, Strata 0.1.89". None if nothing usable is."""
    try:
        done = json.loads((FOLDER / DONE).read_text())
        whole = all((FOLDER / name).stat().st_size == size for name, size in done["files"].items())
        fits = done.get("kind", "metal") == machine().kind  # a folder copied from the other computer has the wrong engine
        return done["version"] if whole and fits and not missing() else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _command(model: str, pictures: str) -> list[str]:
    here = machine()
    if here.kind is None:
        raise StrataError(here.why)
    return without_network([_python(), WORKER, FOLDER, CONTEXT, pictures, here.kind, here.gpu])


_process = ModelProcess("Strata", _command, StrataError)
atexit.register(_process.close)
prepare, ask, stop = _process.start, _process.ask, _process.stop
