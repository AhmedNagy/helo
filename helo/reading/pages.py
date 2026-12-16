"""Pages with their text and the position of every line."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from . import mac
from .forms import put_back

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

    @property
    def text(self) -> str:
        return "\n".join(l["text"] for l in self.lines)


def load_pages(files: list[Path], folder: Path) -> list[Page]:
    """Render and read all files in order. The result is kept in `folder` and reused."""
    index = folder / "pages-3.json"  # raise when pages are read differently
    if index.exists():
        return [Page(**p) for p in json.loads(index.read_text())]
    folder.mkdir(parents=True, exist_ok=True)
    pages: list[Page] = []
    found: list[tuple[list, list]] = []  # ticked boxes and filled-in words of each page
    with tempfile.TemporaryDirectory() as tmp:
        for source in files:
            if source.suffix.lower() == ".heic":
                source = _from_heic(source, Path(tmp))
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
            page.lines = mac.run("ocr", str(folder / page.image))["lines"]
        page.lines = join_amounts(put_back(page.lines, signs, filled, page.text_from == "image"))
    index.write_text(json.dumps([vars(p) for p in pages], ensure_ascii=False))
    return pages


_ONLY_NUMBERS = re.compile(r"^[-+\d٠-٩.,٫٬%\s]*\d[\d٠-٩.,٫٬%\s-]*(?:€|EUR|Euro|CHF|USD|\$|£|يورو|ريال|جنيه|درهم|دولار|ر\.?\s?س\.?|ج\.?\s?م\.?|د\.?\s?إ\.?)?$|^[€£$]\s?[\d.,]+$"
                           r"|^[\d٠-٩۰-۹]{1,4}([./-])[\d٠-٩۰-۹]{1,2}\1[\d٠-٩۰-۹]{2,4}$")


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


def photo_problem(pages: list[Page]) -> str | None:
    """R4: say so when an image is too poor to read."""
    for p in pages:
        if p.text_from == "file":
            continue
        letters = sum(len(l["text"]) for l in p.lines)
        if letters < 40:
            return f"Almost no text could be read on page {p.number}. A new photo may help."
        sure = sum(l["confidence"] * len(l["text"]) for l in p.lines) / letters
        if sure < 0.45:
            return f"The text on page {p.number} is hard to read. A new photo may help."
    return None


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
