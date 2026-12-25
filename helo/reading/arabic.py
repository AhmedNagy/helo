"""Arabic pages read by PaddleOCR are read once more by the model that can see.

PaddleOCR finds the lines of an Arabic page, but its Arabic model leaves out digits (docs/evaluation.md). So its places
are kept, which every fact needs (rule 6), and the model copies the text of each line from enlarged cut-outs. Pages read
by Apple's text recognition never come here.

This is one reading, not two: PaddleOCR cannot confirm the digits, and the same model looking again would repeat its own
mistakes. So no number on such a page is ever certain (check.py), and look.py does not look at its numbers again.
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from pathlib import Path

from .look import INSTRUCTIONS, answers, cut_out
from .models import Reader, ReaderError
from .pages import Page, arrange, keep_pages

AT_ONCE = 12  # lines in one picture. More would be made smaller than the model can read
MARGIN = 0.1  # of a line's height. With more, the model also copied the line above or below in a dense invoice


def needs_copy(pages: list[Page], reader: Reader) -> bool:
    return reader.sees and any(p.found and p.copied_by != _name(reader) for p in pages)


def _name(reader: Reader) -> str:
    return f"{reader.id}@{reader.version}"


def copy_pages(reader: Reader, pages: list[Page], folder: Path, progress: Callable[[str], None] = lambda _: None) -> list[Page]:
    """The pages with the model's text, kept in `folder` like every page, so that all later steps see the same text."""
    for page in pages:
        if not page.found or page.copied_by == _name(reader):
            continue
        progress(f"Arabic text of page {page.number}")
        lines = [dict(l) for l in page.found["lines"]]
        copied = 0
        for first in range(0, len(lines), AT_ONCE):
            part = lines[first:first + AT_ONCE]
            for n, text in _copy(reader, folder / page.image, part).items():
                part[n].update(text=text, words=_words(text, part[n]["box"]))
                copied += 1
        if copied:  # else PaddleOCR's reading stays, and the next reading tries again
            page.lines, page.copied_by = arrange(lines, page.found["signs"], page.found["filled"], folder, page.image), _name(reader)
    keep_pages(pages, folder)
    return pages


def _copy(reader: Reader, picture: Path, lines: list[dict]) -> dict[int, str]:
    """What stands on each line. A line that is missing or unclear keeps what PaddleOCR read."""
    count = len(lines)
    schema = {"type": "object", "required": ["answers"], "properties": {"answers": {"type": "array", "minItems": count, "maxItems": count, "items": {
        "type": "object", "required": ["number", "answer"], "properties": {
            "number": {"type": "integer", "description": "number of the strip"}, "answer": {"type": "string", "description": "its text, nothing else"}}}}}}
    with tempfile.TemporaryDirectory() as tmp:
        strips = Path(tmp) / "lines.png"
        cut_out(picture, [l["box"] for l in lines], MARGIN).save(strips)
        try:
            answer = reader.look(INSTRUCTIONS, f"The picture shows {count} numbered strips cut from a letter. For each strip, copy its text exactly as printed, in its own "
                                 "language. Write every digit as 0 to 9, also when it is printed in Arabic (٠١٢٣٤٥٦٧٨٩) or Persian form (۰۱۲۳۴۵۶۷۸۹). Keep numbers, dates "
                                 "and signs as they stand.", strips, schema, 60 + 60 * count)
        except ReaderError:
            return {}
    return dict(answers(answer, count))


def _words(text: str, box: list[float]) -> list[dict]:
    """Where each word stands, by its share of the letters: the model does not say. Arabic runs from the right."""
    x, y, w, h = box
    words, whole, at, out = text.split(), max(len(text), 1), 0, []
    arabic = any("\u0600" <= c <= "\u06ff" and c.isalpha() for c in text)
    for word in words:
        at = text.index(word, at)
        left = 1 - (at + len(word)) / whole if arabic else at / whole
        out.append({"text": word, "box": [x + w * left, y, w * len(word) / whole, h]})
        at += len(word)
    return out
