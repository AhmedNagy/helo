"""Documents, answers and results as plain files. No database in Phase 1.

Two places, never mixed:
  samples/            invented letters, kept out of the public repository, with results in .helo-work/
  HELO_PRIVATE_DIR    real documents and everything derived from them, outside this repository
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import yaml

from helo.reading.pages import file_kind

REPOSITORY = Path(__file__).resolve().parent.parent
LANGUAGES = ("de", "en", "ar")
# docs/evaluation.md#the-documents
TARGET_COUNTS = {"de": 60, "en": 20, "ar": 20}
TARGET_EXTRA = {"suspicious": 5, "needs_professional": 5}
TARGET_TOTAL, TARGET_DEVELOPMENT, TARGET_FINAL = 110, 40, 70
MAX_FILE = 40 * 1024 * 1024

_ID = re.compile(r"[a-z]{1,3}(?:-[a-z]{2})?-\d{2,4}")
_META = {"title", "language", "set", "invented", "redacted", "arrival_date", "served_date", "done", "confirmed"}
SETS = ("development", "final", "household")  # "household": everyday letters added before the family app (D76). Never part of the test
_DEADLINE = re.compile(r"[a-z]{2,12}:(?:\d{4}-\d{2}-\d{2})?")


class StoreError(ValueError):
    """A problem the user can fix. The message is shown as it is."""


def _load(path: Path):
    """YAML with dates as plain text, so JSON and YAML agree."""
    def plain(v):
        if isinstance(v, (date, datetime)):
            return v.isoformat()
        if isinstance(v, dict):
            return {k: plain(x) for k, x in v.items()}
        return [plain(x) for x in v] if isinstance(v, list) else v
    return plain(yaml.safe_load(path.read_text(encoding="utf-8")))


def _write(path: Path, text: str) -> None:
    """Whole file or nothing, and readable by this user only."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.chmod(0o600)
    tmp.replace(path)


def _dump(path: Path, data: dict) -> None:
    _write(path, yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=120))


def _iso(value, name: str) -> str | None:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)).isoformat()
    except ValueError:
        raise StoreError(f"{name} is not a valid date.") from None


@dataclass
class Document:
    id: str
    meta: dict
    folder: Path
    work: Path
    sample: bool

    @property
    def files(self) -> list[Path]:
        return [self.folder / Path(f).name for f in self.meta["files"]]

    @property
    def pages(self) -> Path:
        return self.work / "pages" / self.id

    @property
    def arrived(self) -> date | None:
        return date.fromisoformat(self.meta["arrival_date"]) if self.meta.get("arrival_date") else None

    @property
    def served(self) -> date | None:
        return date.fromisoformat(self.meta["served_date"]) if self.meta.get("served_date") else None

    # --- Answers ---

    @property
    def label(self) -> dict | None:
        path = self.folder / "label.yaml"
        return _load(path) if path.exists() else None

    def save_label(self, label: dict) -> None:
        if self.sample:
            raise StoreError("The invented samples come with fixed answers.")
        old = self.label
        # Decided once: an answer written after seeing a result is not independent.
        seen = old["written_after_reading"] if old else bool(self.readings())
        _dump(self.folder / "label.yaml", clean_label(label) | {"written": date.today().isoformat(), "written_after_reading": seen})

    # --- Results ---

    def readings(self) -> list[Path]:
        return sorted((self.work / "readings" / self.id).glob("*.json"))

    def shown(self, preferred: str) -> dict | None:
        """For the simple page: the newest result of the preferred model that worked, or else of any model."""
        for path in reversed(self.readings()):
            result = json.loads(path.read_text(encoding="utf-8"))
            if result["reader"]["id"] == preferred and not result["error"]:
                return result | {"name": path.stem}
        return self.reading()

    def reading(self, reader: str | None = None) -> dict | None:
        """The newest result of one reader. Of any reader: the newest that worked, so that a failed second reading hides nothing."""
        failed = None
        for path in reversed(self.readings()):
            result = json.loads(path.read_text(encoding="utf-8"))
            if reader is None and result["error"]:
                failed = failed or result | {"name": path.stem}
            elif reader is None or result["reader"]["id"] == reader:
                return result | {"name": path.stem}
        return failed

    def newest_by_reader(self) -> dict[str, dict]:
        out: dict[str, dict] = {}
        for path in self.readings():  # oldest first, so a newer result replaces an older one
            result = json.loads(path.read_text(encoding="utf-8"))
            out[result["reader"]["id"]] = result
        return out

    def save_reading(self, result: dict) -> None:
        name = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        _write(self.work / "readings" / self.id / f"{name}.json", json.dumps(result, ensure_ascii=False, indent=1))

    def add_detail(self, name: str, language: str, detail: dict) -> None:
        """The detailed explanation belongs to one reading and is written later, when somebody asks for it."""
        path = self.work / "readings" / self.id / f"{name}.json"
        if path not in self.readings():
            raise StoreError("This result no longer exists.")
        result = json.loads(path.read_text(encoding="utf-8"))
        result.setdefault("detailed", {})[language] = detail
        _write(path, json.dumps(result, ensure_ascii=False, indent=1))

    def judge(self, name: str, language: str, good: bool | None) -> None:
        path = self.work / "readings" / self.id / f"{name}.json"
        if path not in self.readings() or language not in LANGUAGES:
            raise StoreError("This result no longer exists.")
        result = json.loads(path.read_text(encoding="utf-8"))
        result.setdefault("judged", {})[language] = good
        _write(path, json.dumps(result, ensure_ascii=False, indent=1))


def clean_label(raw: dict) -> dict:
    from helo.reading.extract import ACTIONS, AMOUNT_KINDS, TYPES

    if raw.get("type") not in TYPES:
        raise StoreError("Choose the type of letter.")
    if not str(raw.get("sender") or "").strip():
        raise StoreError("Enter the sender.")
    amounts, deadlines = [], []
    for a in raw.get("amounts") or []:
        try:
            value = round(float(str(a.get("value")).replace(",", ".")), 2)
        except ValueError:
            raise StoreError("An amount is not a number. Write it like 312.40.") from None
        amounts.append({"kind": a.get("kind") if a.get("kind") in AMOUNT_KINDS else "other", "value": value, "currency": str(a.get("currency") or "EUR")[:3].upper()})
    for d in raw.get("deadlines") or []:
        if d.get("action") not in ACTIONS:
            raise StoreError("Choose what each deadline is for.")
        if not d.get("date"):
            raise StoreError("Every deadline needs a date.")
        deadlines.append({"action": d["action"], "date": _iso(d["date"], "A deadline"), "critical": bool(d.get("critical", True)),
                          "rule": d.get("rule") or None, "source_text": str(d.get("source_text") or "")})
    text = {k: str(raw.get(k) or "").strip() for k in ("sender", "concerns", "request", "note")}
    return {
        "type": raw["type"], "sender": text["sender"], "concerns": text["concerns"],
        "printed_date": _iso(raw.get("printed_date"), "The printed date"), "posted_date": _iso(raw.get("posted_date"), "The posting date"),
        "served_formally": bool(raw.get("served_formally")), "amounts": amounts, "deadlines": deadlines, "request": text["request"],
        "needs_professional": bool(raw.get("needs_professional")), "suspicious": bool(raw.get("suspicious")),
        "image_quality": raw.get("image_quality") if raw.get("image_quality") in ("good", "poor", "unreadable") else "good", "note": text["note"],
    }


def private_location() -> Path:
    return Path(os.environ.get("HELO_PRIVATE_DIR") or "~/Helo-private").expanduser()


class Store:
    def __init__(self, private: Path | None, samples: Path = REPOSITORY / "samples", sample_work: Path = REPOSITORY / ".helo-work"):
        self.samples, self.sample_work = samples, sample_work
        self.private = private.expanduser().resolve() if private else None
        if self.private and (self.private == REPOSITORY or REPOSITORY in self.private.parents):
            raise StoreError("The private folder must be outside the repository.")

    @classmethod
    def from_environment(cls) -> Store:
        """Opens the private folder only if it already exists. It is never created without being asked."""
        where = private_location()
        return cls(where if where.is_dir() else None)

    def create_private(self) -> None:
        where = private_location()
        Store(where)  # refuses a place inside the repository
        where.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.private = where.resolve()

    def _folder(self, sample: bool) -> tuple[Path, Path]:
        if sample:
            return self.samples, self.sample_work
        if not self.private:
            raise StoreError("No private folder is set up yet.")
        return self.private / "documents", self.private / "work"

    def documents(self) -> list[Document]:
        found = []
        for sample in (False, True):
            if not sample and not self.private:
                continue
            root, work = self._folder(sample)
            for path in sorted(root.glob("*/document.yaml")):
                found.append(Document(path.parent.name, _load(path), path.parent, work, sample))
        return found

    def get(self, id: str) -> Document:
        if _ID.fullmatch(id):
            for sample in (True, False) if id.startswith("s-") else (False,):
                if sample or self.private:
                    root, work = self._folder(sample)
                    if (root / id / "document.yaml").exists():
                        return Document(id, _load(root / id / "document.yaml"), root / id, work, sample)
        raise KeyError(id)

    def suggest_set(self, language: str) -> str:
        """The first letters of each language can be read at once. When its share of the 40 is full, the rest is kept aside."""
        used = sum(d.meta["set"] == "development" for d in self.documents() if not d.meta["invented"] and d.meta["language"] == language)
        share = TARGET_COUNTS[language] * TARGET_DEVELOPMENT / sum(TARGET_COUNTS.values())
        return "development" if used < share else "final"

    def add(self, uploads: list[bytes], meta: dict) -> Document:
        root, work = self._folder(False)
        if not uploads:
            raise StoreError("Choose at least one file.")
        kinds = [file_kind(u[:16]) for u in uploads]
        if None in kinds:
            raise StoreError("Only PDF, JPEG, PNG, HEIC and TIFF files can be added.")
        if any(len(u) > MAX_FILE for u in uploads):
            raise StoreError("A file is larger than 40 MB.")
        if meta.get("language") not in LANGUAGES:
            raise StoreError("Choose the language of the document.")
        fingerprint = hashlib.sha256(b"".join(hashlib.sha256(u).digest() for u in uploads)).hexdigest()
        documents = self.documents()
        if twin := next((d for d in documents if d.meta.get("fingerprint") == fingerprint), None):
            raise StoreError(f"This document was already added as {twin.id}.")
        numbers = [int(d.id.rsplit("-", 1)[1]) for d in documents if d.id.startswith(meta["language"] + "-")]
        id = f"{meta['language']}-{max(numbers, default=0) + 1:03d}"
        folder = root / id
        folder.mkdir(parents=True, mode=0o700)
        names = [f"original{kinds[0]}"] if len(uploads) == 1 else [f"original-{i}{k}" for i, k in enumerate(kinds, 1)]
        for name, data in zip(names, uploads):
            (folder / name).write_bytes(data)
            (folder / name).chmod(0o400)  # R3: the original stays unchanged
        data = {"id": id, "title": "", "language": meta["language"], "set": meta.get("set") or ("development" if meta.get("invented") else self.suggest_set(meta["language"])),
                "invented": False, "redacted": False, "arrival_date": None, "served_date": None, "added": date.today().isoformat(),
                "files": names, "fingerprint": fingerprint}
        _dump(folder / "document.yaml", data | self._clean_meta(meta))
        return self.get(id)

    @staticmethod
    def _clean_meta(meta: dict) -> dict:
        out = {k: v for k, v in meta.items() if k in _META and v is not None}
        for key, name in (("arrival_date", "The arrival date"), ("served_date", "The date on the envelope")):
            if key in out:
                out[key] = _iso(out[key], name)
        for key in ("invented", "redacted"):
            if key in out:
                out[key] = out[key] is True
        if "title" in out:
            out["title"] = str(out["title"]).strip()[:120]
        if "done" in out:
            out["done"] = out["done"] is True
        if "confirmed" in out:
            # What the user said about a date: which deadline Helo showed, and the date that counts. Helo's own date stays in the reading.
            if not isinstance(out["confirmed"], dict) or len(out["confirmed"]) > 40 or not all(_DEADLINE.fullmatch(str(k)) for k in out["confirmed"]):
                raise StoreError("This deadline is not known.")
            out["confirmed"] = {k: _iso(v, "The date") for k, v in out["confirmed"].items() if v}
        if out.get("set", "final") not in SETS or out.get("language", "de") not in LANGUAGES:
            raise StoreError("Unknown language or set.")
        return out

    def update(self, id: str, meta: dict) -> Document:
        document = self.get(id)
        if document.sample:
            raise StoreError("The invented samples cannot be changed.")
        change = self._clean_meta(meta)
        if change.get("set", document.meta["set"]) != document.meta["set"] and document.readings():
            raise StoreError("This document was already read, so it cannot change its set. That would weaken the final test.")
        _dump(document.folder / "document.yaml", document.meta | change)
        return self.get(id)

    def delete(self, id: str) -> None:
        """Removes the original and everything derived from it."""
        document = self.get(id)
        if document.sample:
            raise StoreError("The invented samples cannot be deleted here.")
        for folder in (document.folder, document.pages, document.work / "readings" / id):
            shutil.rmtree(folder, ignore_errors=True)
        if document.folder.exists():
            raise StoreError("The document could not be deleted completely. Check the private folder.")

    # --- The final test -----------------------------------------------------------

    @property
    def _final(self) -> Path | None:
        return self.private / "final-test.yaml" if self.private else None

    def final_opened(self) -> str | None:
        return _load(self._final)["opened"] if self._final and self._final.exists() else None

    def open_final(self) -> None:
        if not self._final:
            raise StoreError("No private folder is set up yet.")
        if not self.final_opened():
            _dump(self._final, {"opened": datetime.now().isoformat(timespec="minutes")})

    def check_readable(self, document: Document) -> None:
        if document.meta["set"] == "final" and not self.final_opened():
            raise StoreError(f"{document.id} is kept aside for the final test, so it is not read yet.")
