"""Turn one untrusted file into page images, and text where the file contains it.

Runs as its own process (see pages.py), so a broken or hostile file can only
crash this step: python -m helo.reading.render FILE OUTPUT_FOLDER FIRST_PAGE_NUMBER
"""

from __future__ import annotations

import json
import sys
import unicodedata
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


SMALLEST_TEXT = 2.0  # points. Nobody can read a line whose tallest letter is lower than this.
WEAKEST_INK = 40  # difference in brightness, of 255, between a word and the paper around it


def _pdf_lines(page, picture) -> tuple[list[dict], int]:
    """Lines built from single characters, and how many words were left out because they cannot be seen.

    A file can contain text that a person never sees: white on white, tiny, or
    beside the page. It has been used to give orders to AI models. Helo reads what
    the reader of the letter can read, so each word must leave ink on the picture.
    """
    width, height = page.get_size()
    text = page.get_textpage()
    grey = picture.convert("L")
    sx, sy = grey.width / width, grey.height / height
    lines, word, line, hidden = [], None, [], 0  # word: [text, l, b, r, t]

    def seen(w: list) -> bool:
        _, l, b, r, t = w
        area = (max(0, int(l * sx)), max(0, int((height - t) * sy)), min(grey.width, int(r * sx) + 1), min(grey.height, int((height - b) * sy) + 1))
        if area[2] <= area[0] or area[3] <= area[1]:
            return False  # beside the page
        dark, light = grey.crop(area).getextrema()
        return light - dark >= WEAKEST_INK

    def close_word() -> None:
        nonlocal word
        if word and word[0].strip():
            line.append(word)
        word = None

    def close_line() -> None:
        nonlocal hidden
        close_word()
        tiny = line and max(w[4] - w[2] for w in line) < SMALLEST_TEXT and any(c.isalnum() for w in line for c in w[0])
        shown = [] if tiny else [w for w in line if seen(w)]
        hidden += len(line) - len(shown)
        if shown:
            l, b, r, t = min(w[1] for w in shown), min(w[2] for w in shown), max(w[3] for w in shown), max(w[4] for w in shown)
            lines.append({"text": " ".join(w[0] for w in shown), "confidence": 1.0,
                          "box": [l / width, 1 - t / height, (r - l) / width, (t - b) / height]})
        line.clear()

    for i in range(text.count_chars()):
        char = text.get_text_range(i, 1)
        if char in ("\r", "\n", "\r\n"):
            close_line()
            continue
        char = char.replace("\ufffe", "-").replace("\x02", "-").replace("\xad", "-")  # hyphen at the end of a line
        if not char.strip():
            close_word()
        elif unicodedata.category(char[0]) != "Cf":  # characters without a shape, such as zero-width spaces
            l, b, r, t = text.get_charbox(i)
            word = [char, l, b, r, t] if word is None else [word[0] + char, min(word[1], l), min(word[2], b), max(word[3], r), max(word[4], t)]
    close_line()
    return lines, hidden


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
            picture = page.render(scale=scale).to_pil()
            entry = _save(picture, out, first + i)
            lines, hidden = _pdf_lines(page, picture)
            words = sum(len(l["text"].split()) for l in lines)
            # If much of the text seems invisible, the positions may be wrong. The picture decides then.
            if _usable(lines) and hidden < 0.4 * (words + hidden):
                entry.update(lines=lines, text_from="file")
            entry["hidden"] = hidden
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
