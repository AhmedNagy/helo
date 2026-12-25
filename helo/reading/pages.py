"""Pages with their text and the position of every line."""

from __future__ import annotations

import copy
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

try:
    import fcntl
except ImportError:  # Windows: one program at a time
    fcntl = None

from . import recognition
from .forms import put_back
from .rows import ANSWER, UNREAD, empty_cells, gaps, join_rows

# First bytes of the file types Helo accepts. The name of a file proves nothing.
_SIGNATURES = [
    (b"%PDF-", ".pdf"), (b"\xff\xd8\xff", ".jpg"), (b"\x89PNG\r\n\x1a\n", ".png"),
    (b"II*\x00", ".tif"), (b"MM\x00*", ".tif"),
]


def file_kind(head: bytes) -> str | None:
    """The extension for a supported file, judged by its content."""
    if head[4:8] == b"ftyp" and head[8:12] in (b"heic", b"heix", b"mif1", b"msf1", b"hevc"):
        return ".heic"
    return next((ext for sig, ext in _SIGNATURES if head.startswith(sig)), None)


class UnreadableFile(RuntimeError):
    pass


@dataclass
class Page:
    number: int
    image: str
    width: int
    height: int
    lines: list[dict] = field(default_factory=list)  # text, confidence, box [x, y, w, h] from 0 to 1
    text_from: str = "image"  # "file" when the PDF contains text, else "image"
    hidden: int = 0  # words in the file that nobody can see on the page. Helo does not read them.
    found: dict | None = None  # an Arabic page read by PaddleOCR: its lines before they were arranged, see arabic.py
    copied_by: str = ""  # the model that copied the text of such a page. Its numbers are never certain

    @property
    def text(self) -> str:
        return "\n".join(l["text"] for l in self.lines)


INDEX = "pages-9.json"  # raise when pages are read differently. Pages read by Apple's text recognition


def index_name() -> str:
    """The file that keeps a letter's pages. Each text recognition has its own, so pages read by one engine are never
    taken for another's. Apple's keeps the name it always had."""
    name = recognition.engine().id
    return INDEX if name == "apple" else INDEX.replace(".json", f"-{name}-2.json")  # 2: Arabic pages keep the lines found
MOST_GAPS = 15  # on a page
_locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)


@contextmanager
def _alone(folder: Path):
    """One at a time for each letter, also across programs. Opening a letter and reading it can start at the same moment:
    text recognition then ran on a half-written picture, and a line with a deadline went missing without a word."""
    with _locks[str(folder)], (folder / ".lock").open("w") as file:
        if fcntl:
            fcntl.flock(file, fcntl.LOCK_EX)
        yield


def load_pages(files: list[Path], folder: Path) -> list[Page]:
    """Render and read all files in order. The result is kept in `folder` and reused."""
    folder.mkdir(parents=True, exist_ok=True)
    with _alone(folder):
        index = folder / index_name()
        if not index.exists():
            with tempfile.TemporaryDirectory(dir=folder) as tmp:
                pages = _read_pages(files, Path(tmp))
                (Path(tmp) / index.name).write_text(json.dumps([vars(p) for p in pages], ensure_ascii=False))
                for p in pages:
                    (Path(tmp) / p.image).replace(folder / p.image)
                (Path(tmp) / index.name).replace(index)  # last, so it only exists when everything else is complete
        return [Page(**p) for p in json.loads(index.read_text())]


def keep_pages(pages: list[Page], folder: Path) -> None:
    """Whole or not at all, like load_pages()."""
    with _alone(folder), tempfile.TemporaryDirectory(dir=folder) as tmp:
        new = Path(tmp) / index_name()
        new.write_text(json.dumps([vars(p) for p in pages], ensure_ascii=False))
        new.replace(folder / new.name)


def _read_pages(files: list[Path], folder: Path) -> list[Page]:
    pages: list[Page] = []
    found: list[tuple[list, list]] = []  # ticked boxes and filled-in words of each page
    for source in files:
        if source.suffix.lower() == ".heic":
            source = _from_heic(source, folder)
        try:
            done = subprocess.run(
                [sys.executable, "-m", "helo.reading.render", str(source), str(folder), str(len(pages) + 1)],
                capture_output=True, text=True, timeout=180, start_new_session=True)
        except subprocess.TimeoutExpired:
            raise UnreadableFile("Opening the file took too long.") from None
        if done.returncode:
            raise UnreadableFile(f"The file could not be opened: {done.stderr.strip()[-200:] or 'unknown reason'}")
        for p in json.loads(done.stdout):
            found.append((p.pop("signs"), p.pop("filled")))
            pages.append(Page(**p))
    for page, (signs, filled) in zip(pages, found):
        if page.text_from == "image":
            page.lines = recognition.engine().lines(folder / page.image)
            if recognition.engine().id == "paddleocr" and recognition.arabic_share(page.text) > recognition.ARABIC_SHARE:
                page.found = {"lines": copy.deepcopy(page.lines), "signs": signs, "filled": filled}
            page.lines = arrange(page.lines, signs, filled, folder, page.image)
        else:
            page.lines = join_amounts(put_back(empty_cells(join_rows(page.lines)), signs, filled, False))
    return pages


def arrange(lines: list[dict], signs: list, filled: list, folder: Path, name: str) -> list[dict]:
    """The lines of a picture as the rows a person sees."""
    return join_amounts(put_back(_read_again(join_rows(lines), signs, folder, name), signs, filled, True))


def _one_reading(found: list[dict]) -> str:
    """What stands at the height of the question. The cut-out can catch the tip of the next line, and one word can be reported twice."""
    kept: list[dict] = []
    for l in sorted((l for l in found if l["confidence"] >= 0.3 and abs(l["box"][1] + l["box"][3] / 2 - 0.5) < 0.036 and any(c.isalnum() for c in l["text"])),
                    key=lambda l: (not ANSWER.match(l["text"]), -l["confidence"])):
        x, _, w, _ = l["box"]
        if not any(x < k["box"][0] + k["box"][2] and k["box"][0] < x + w for k in kept):
            kept.append(l)
    return " ".join(l["text"].lower() if ANSWER.match(l["text"]) else l["text"] for l in sorted(kept, key=lambda l: l["box"][0]))


def _read_again(lines: list[dict], signs: list[dict], folder: Path, name: str) -> list[dict]:
    """Read what stands behind a question once more, enlarged, if text recognition saw nothing there."""
    from PIL import Image

    with Image.open(folder / name) as picture:
        for line, (x1, y1, x2, y2) in gaps(lines, signs, picture)[:MOST_GAPS]:
            cut = folder / "gap.png"
            part = picture.crop((x1, y1, x2, y2)).convert("RGB")
            part = part.resize((part.width * 3, part.height * 3), Image.Resampling.LANCZOS)
            around = 3 * part.height  # a single word is only recognised with much empty paper around it
            sheet = Image.new("RGB", (part.width + 2 * around, part.height + 2 * around), part.getpixel((2, 2)))
            sheet.paste(part, (around, around))
            sheet.save(cut)
            found = recognition.engine().lines(cut)
            cut.unlink()
            text = _one_reading(found)
            edge, tall = (y2 - y1) / 4, (y2 - y1) / picture.height / 2
            box = [(x1 + edge) / picture.width, (y1 + edge) / picture.height, (x2 - x1 - 2 * edge) / picture.width, tall]
            line["words"], line["changed"] = [*line["words"], {"text": text or UNREAD, "box": box}], True
    return lines


_ONLY_NUMBERS = re.compile(r"^[-+\d٠-٩.,٫٬%\s]*\d[\d٠-٩.,٫٬%\s-]*(?:€|EUR|Euro|CHF|USD|\$|£|يورو|ريال|جنيه|درهم|دولار|ر\.?\s?س\.?|ج\.?\s?م\.?|د\.?\s?إ\.?)?$|^[€£$]\s?[\d.,]+$"
                           r"|^[\d٠-٩۰-۹]{1,4}([./-])[\d٠-٩۰-۹]{1,2}\1[\d٠-٩۰-۹]{2,4}$")
_DATE_ONLY = re.compile(r"^[\d٠-٩۰-۹]{1,4}([./-])\s?[\d٠-٩۰-۹]{1,2}\1\s?[\d٠-٩۰-۹]{2,4}$")
_LABEL_WORDS = 8  # a label in a table is short, such as "Schulbedarf § 28 Abs.3 SGB II". A line with more words is a sentence


def join_amounts(lines: list[dict]) -> list[dict]:
    """Put a table's amounts back beside their labels. Text recognition reads columns one after another."""
    out = [dict(l) for l in lines]
    long = sorted(l.get("slope", 0) for l in out if l["box"][2] > 0.25)
    slope = long[len(long) // 2] if long else 0

    def level(line: dict) -> float:
        x, y, w, h = line["box"]
        return y + h / 2 - slope * (x + w / 2)

    for number in [l for l in out if _ONLY_NUMBERS.match(l["text"].strip())]:
        x, y, w, h = number["box"]
        row = [l for l in out if l is not number and abs(level(l) - level(number)) < 0.5 * max(h, 0.008)
               and not _ONLY_NUMBERS.match(l["text"].strip())]
        if _DATE_ONLY.match(number["text"].strip()):
            # A date beside a label ("Fällig am") belongs to it. Beside a sentence of the body it is the date of the letter,
            # printed in a column of its own: joined, it would seem to belong to that sentence.
            row = [l for l in row if len(l["text"].split()) <= _LABEL_WORDS]
        if not row:
            continue
        label = min(row, key=lambda l: min(abs(x - l["box"][0] - l["box"][2]), abs(l["box"][0] - x - w)))
        lx, ly, lw, lh = label["box"]
        left, top, right, bottom = min(lx, x), min(ly, y), max(lx + lw, x + w), max(ly + lh, y + h)
        label["text"] += "  " + number["text"]
        label["confidence"] = min(label["confidence"], number["confidence"])
        label["box"] = [left, top, right - left, bottom - top]
        out.remove(number)
    return out


def _from_heic(source: Path, tmp: Path) -> Path:
    if not shutil.which("sips"):
        raise UnreadableFile("HEIC photos can only be opened on macOS. Export the photo as JPEG.")
    target = tmp / (source.stem + ".jpg")
    if subprocess.run(["sips", "-s", "format", "jpeg", str(source), "--out", str(target)], capture_output=True).returncode:
        raise UnreadableFile("The HEIC photo could not be opened.")
    return target


def poor_photo(pages: list[Page]) -> dict | None:
    """R4: the first page whose picture is too poor to read. "empty": almost no text, "unclear": text read with little confidence."""
    for p in pages:
        if p.text_from == "file":
            continue
        letters = sum(len(l["text"]) for l in p.lines)
        if letters < 40:
            return {"page": p.number, "kind": "empty"}
        sure = sum(l["confidence"] * len(l["text"]) for l in p.lines) / letters
        if sure < 0.45:
            return {"page": p.number, "kind": "unclear"}
    return None


def photo_problem(pages: list[Page]) -> str | None:
    """The same in words."""
    if not (poor := poor_photo(pages)):
        return None
    if poor["kind"] == "empty":
        return f"Almost no text could be read on page {poor['page']}. A new photo may help."
    return f"The text on page {poor['page']} is hard to read. A new photo may help."


_GERMAN = set("der die das und ist nicht sie ihr ihre wir mit für von den dem des ein eine einen bei zum zur auf werden bitte".split())
_ENGLISH = set("the and is not you your we with for of to a an at by be please this that are our will from".split())


def language_of(text: str) -> str:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return "unknown"
    if sum("؀" <= c <= "ۿ" or "ﭐ" <= c <= "﻿" for c in letters) / len(letters) > 0.4:
        return "ar"
    words = re.findall(r"[a-zäöüß]+", text.lower())
    german, english = sum(w in _GERMAN for w in words), sum(w in _ENGLISH for w in words)
    if max(german, english) < 3:
        return "unknown"
    return "de" if german >= english else "en"
