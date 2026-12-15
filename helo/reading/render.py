"""Turn one untrusted file into page images, and text where the file contains it.

Runs as its own process (see pages.py), so a broken or hostile file can only
crash this step: python -m helo.reading.render FILE OUTPUT_FOLDER FIRST_PAGE_NUMBER
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

LONGEST_SIDE = 2200
MAX_PAGES = 40


def _save(image, out: Path, number: int) -> dict:
    from PIL import ImageOps

    image = ImageOps.exif_transpose(image).convert("RGB")
    image.thumbnail((LONGEST_SIDE, LONGEST_SIDE))
    name = f"page-{number}.jpg"
    image.save(out / name, quality=88)
    return {"number": number, "image": name, "width": image.width, "height": image.height, "lines": [], "text_from": "image"}


def _pdf_lines(page) -> list[dict]:
    """Lines built from single characters. Ready-made text blocks in PDFs are often broken up."""
    width, height = page.get_size()
    text = page.get_textpage()
    lines, words, box = [], "", None

    def close() -> None:
        nonlocal words, box
        clean = " ".join(words.split())
        if clean and box:
            l, b, r, t = box
            lines.append({"text": clean, "confidence": 1.0, "box": [l / width, 1 - t / height, (r - l) / width, (t - b) / height]})
        words, box = "", None

    for i in range(text.count_chars()):
        char = text.get_text_range(i, 1)
        if char in ("\r", "\n", "\r\n"):
            close()
            continue
        words += char.replace("\ufffe", "-").replace("\x02", "-")  # hyphen at the end of a line
        if char.strip():
            l, b, r, t = text.get_charbox(i)
            box = (l, b, r, t) if box is None else (min(box[0], l), min(box[1], b), max(box[2], r), max(box[3], t))
    close()
    return lines


def _usable(lines: list[dict]) -> bool:
    """Arabic text inside PDFs is often stored in a broken order, so it is read from the image instead."""
    text = "".join(l["text"] for l in lines)
    arabic = sum("\u0600" <= c <= "\u06ff" or "\ufb50" <= c <= "\ufeff" for c in text)
    return len(text) > 60 and arabic < 10


def render(source: Path, out: Path, first: int) -> list[dict]:
    if source.suffix.lower() == ".pdf":
        import pypdfium2

        pdf = pypdfium2.PdfDocument(source)
        if len(pdf) > MAX_PAGES:
            raise ValueError(f"The file has more than {MAX_PAGES} pages.")
        pages = []
        for i, page in enumerate(pdf):
            scale = min(LONGEST_SIDE / max(page.get_size()), 4)
            entry = _save(page.render(scale=scale).to_pil(), out, first + i)
            lines = _pdf_lines(page)
            if _usable(lines):
                entry.update(lines=lines, text_from="file")
            pages.append(entry)
        return pages

    from PIL import Image

    Image.MAX_IMAGE_PIXELS = 120_000_000
    with Image.open(source) as image:
        frames = getattr(image, "n_frames", 1)
        pages = []
        for i in range(min(frames, MAX_PAGES)):
            image.seek(i)
            pages.append(_save(image.copy(), out, first + i))
        return pages


if __name__ == "__main__":
    try:
        print(json.dumps(render(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]))))
    except Exception as e:  # noqa: BLE001 - the message must not quote the document
        print(str(e) if isinstance(e, ValueError) else type(e).__name__, file=sys.stderr)
        sys.exit(1)
