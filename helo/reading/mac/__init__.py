"""Runs helper.swift: macOS text recognition and the built-in language model, both on-device."""

from __future__ import annotations

import hashlib
import json
import platform
import shutil
import subprocess
import time
import sys
from functools import lru_cache
from pathlib import Path

SOURCE = Path(__file__).with_name("helper.swift")


_TEMPORARY = "Something failed inside macOS"  # see helper.swift


class MacError(RuntimeError):
    pass


def supported() -> bool:
    return sys.platform == "darwin" and shutil.which("swiftc") is not None


@lru_cache
def _binary() -> Path:
    if not supported():
        raise MacError("This needs macOS with Apple's command line tools (xcode-select --install).")
    digest = hashlib.sha256(SOURCE.read_bytes() + platform.mac_ver()[0].encode()).hexdigest()[:12]
    target = Path.home() / "Library/Caches/helo" / f"helper-{digest}"
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        built = subprocess.run(["swiftc", "-O", "-parse-as-library", str(SOURCE), "-o", str(target)], capture_output=True, text=True)
        if built.returncode:
            raise MacError(f"The macOS helper did not compile:\n{built.stderr[-2000:]}")
    return target


def run(*args: str, stdin: dict | None = None, timeout: int = 180) -> dict:
    for attempt in (1, 2):
        try:
            done = subprocess.run([str(_binary()), *args], input=json.dumps(stdin) if stdin else None,
                                  capture_output=True, text=True, timeout=timeout,
                                  start_new_session=True)  # Ctrl+C must not look like a failed reading
        except subprocess.TimeoutExpired:
            raise MacError("The model took too long to answer.") from None
        if not done.returncode:
            return json.loads(done.stdout)
        # macOS sometimes fails while it loads its own models, and works a moment later.
        if attempt == 2 or not done.stderr.startswith(_TEMPORARY):
            raise MacError(done.stderr.strip()[:300] or "The macOS helper failed.")
        time.sleep(2)


def version() -> str:
    return platform.mac_ver()[0]
