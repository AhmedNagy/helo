"""Copies of originals and page pictures on disk, for the programs that need a file. Made again from the database when missing.

Real letters live here too, so the folder is outside the repository (rule 1), readable by this user only, and a document's
folder is removed with the document.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import sys
from pathlib import Path
from uuid import UUID

REPOSITORY = Path(__file__).resolve().parents[2]


def default_folder() -> Path:
    if folder := os.environ.get("HELO_DATA_DIR"):
        return Path(folder).expanduser()
    if sys.platform == "darwin":
        return Path("~/Library/Application Support/Helo").expanduser()
    return Path(os.environ.get("XDG_DATA_HOME") or "~/.local/share").expanduser() / "helo"


class Cache:
    def __init__(self, root: Path | None = None):
        self.root = (root or default_folder()).expanduser().resolve()
        if self.root == REPOSITORY or REPOSITORY in self.root.parents:
            raise ValueError("Helo's data folder must be outside the repository: it holds copies of real letters.")
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)

    def folder(self, household: UUID, document: UUID) -> Path:
        path = self.root / "documents" / str(UUID(str(household))) / str(UUID(str(document)))
        path.mkdir(parents=True, exist_ok=True, mode=0o700)
        return path

    def pages(self, household: UUID, document: UUID) -> Path:
        path = self.folder(household, document) / "pages"
        path.mkdir(exist_ok=True, mode=0o700)
        return path

    def originals(self, household: UUID, document: UUID, files: list[dict]) -> list[Path]:
        """The files in order, written from the database when missing or different."""
        folder, paths = self.folder(household, document), []
        for f in files:
            path = folder / f"original-{f['position']}{f['kind']}"
            if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != f["sha256"]:
                tmp = path.with_suffix(".tmp")
                tmp.unlink(missing_ok=True)
                tmp.write_bytes(bytes(f["content"]))
                tmp.chmod(0o400)
                tmp.replace(path)
            paths.append(path)
        return paths

    def forget(self, household: UUID, document: UUID) -> None:
        shutil.rmtree(self.root / "documents" / str(household) / str(document), ignore_errors=True)

    def forget_household(self, household: UUID) -> None:
        shutil.rmtree(self.root / "documents" / str(household), ignore_errors=True)
