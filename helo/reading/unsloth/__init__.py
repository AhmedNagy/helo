"""Uses the models already installed with the Unsloth app, without copying them.

Helo starts Unsloth's own Python with `worker.py`. The process runs in a macOS
sandbox without any network access, so a letter cannot leave this computer
whatever Unsloth's settings are. It needs neither Unsloth's server nor an API key.
"""

from __future__ import annotations

import atexit
import json
import os
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from ..process import NO_NETWORK, TOO_BIG, ModelProcess

WORKER = Path(__file__).with_name("worker.py")
CONTEXT = 16_384  # tokens; a letter of eight pages fits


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


class _Process(ModelProcess):
    def __init__(self):
        super().__init__("Unsloth", lambda model, folder: ["sandbox-exec", "-p", NO_NETWORK, str(_python()), str(WORKER), model, str(CONTEXT)],
                         UnslothError)

    def checked(self, text: str) -> str:
        if not text.startswith("Error:"):
            return text
        # Unsloth reports some failures as the answer. Its wording is not shown.
        if re.search(r"insufficient memory|out ?of ?memory", text, re.I):
            self.stop()  # it cannot answer anything, and holds memory others need
            raise UnslothError(TOO_BIG)
        raise UnslothError("Unsloth could not answer.")


_process = _Process()
atexit.register(_process.close)
prepare, ask, stop = _process.start, _process.ask, _process.stop
