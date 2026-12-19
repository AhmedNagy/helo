"""Ticked boxes and filled-in fields, put back where they stand on the page.

Text alone loses them: a tick is a drawing, and the entries of a fillable PDF are not
part of its text. AI models are unreliable here too (docs/document-reading.md), so plain
code looks at the picture and writes a sign in front of the words the box belongs to.
"""

from __future__ import annotations

import re

from .rows import in_order, under_headings

TICKED, EMPTY, UNCLEAR = "☒", "☐", "☒?"
SIGNS = re.compile(r"☒\?|☒|☐")

SMALLEST, LARGEST = 15, 52  # side of a box in a picture whose long side has 2200 points, about 2 to 7 mm
_TICKS = set("xv✓✔✗✘☒☑☐□■•●○\uf0fe\uf0a8\uf078\uf06f")
_MISREAD = _TICKS | set("&%*+/\\-–·.ondmw区")  # what text recognition makes of a box


def find_boxes(picture) -> list[dict]:
    """Small square frames in a page picture, and whether something stands in them. Positions from 0 to 1."""
    from PIL import Image, ImageChops, ImageFilter

    grey = picture.convert("L")
    grey.thumbnail((2200, 2200))
    if max(grey.size) < 1400:
        return []  # a box would be too small to judge
    # Ink is what is darker than its surroundings, so that shadows on a photo do not count.
    small = grey.resize((grey.width // 4, grey.height // 4), Image.Resampling.BOX)
    paper = small.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.BoxBlur(6)).resize(grey.size, Image.Resampling.BILINEAR)
    ink = ImageChops.subtract(paper, grey).point(lambda v: 255 if v > 45 else 0)
    thick = ink.filter(ImageFilter.MaxFilter(3))  # forgives gaps and slightly tilted lines
    width, height = thick.size
    across, down = thick.tobytes(), thick.transpose(Image.Transpose.TRANSPOSE).tobytes()

    def runs(row: bytes) -> list[tuple[int, int]]:
        return [m.span() for m in re.finditer(rb"\xff{%d,%d}" % (SMALLEST, LARGEST + 40), row)
                if (m.start() == 0 or row[m.start() - 1] == 0) and (m.end() == len(row) or row[m.end()] == 0)]

    def solid(x: int, y1: int, y2: int) -> bool:
        """A vertical line near x from y1 to y2."""
        best = 0
        for c in range(max(0, x - 2), min(width, x + 3)):
            column = down[c * height + y1: c * height + y2]
            best = max(best, column.count(b"\xff"))
        return best >= 0.94 * (y2 - y1)

    tops: list[tuple[int, int, int]] = []  # x1, x2, y of lines still waiting for the opposite side
    found: list[tuple[int, int, int, int]] = []
    for y in range(height):
        line = runs(across[y * width: (y + 1) * width])
        if not line:
            continue
        tops = [t for t in tops if y - t[2] <= LARGEST]
        for x1, x2 in line:
            for tx1, tx2, ty in tops:
                # A tick by hand can cross a side and make it look longer, so the part both sides share counts.
                left, right, h = max(x1, tx1), min(x2, tx2), y - ty + 1
                w = right - left
                if (h >= SMALLEST and SMALLEST <= w <= LARGEST + 4 and 0.8 <= w / h <= 1.25 and max(x2 - x1, tx2 - tx1) <= 1.8 * w
                        and solid(left + 1, ty, y) and solid(right - 2, ty, y)):
                    found.append((left, ty, right, y + 1))
            tops.append((x1, x2, y))

    boxes: list[tuple[int, int, int, int]] = []
    for b in sorted(found, key=lambda b: (b[0] - b[2]) * (b[3] - b[1])):  # the outermost frame of each box
        if not any(b[0] < o[2] and o[0] < b[2] and b[1] < o[3] and o[1] < b[3] for o in boxes):
            boxes.append(b)

    def share(area: tuple[int, int, int, int]) -> float:
        area = (max(0, area[0]), max(0, area[1]), min(width, area[2]), min(height, area[3]))
        size = (area[2] - area[0]) * (area[3] - area[1])
        return ink.crop(area).histogram()[255] / size if size > 0 else 0.0

    def framed(x1: int, y1: int, x2: int, y2: int) -> bool:
        """Four straight sides that meet. Letters such as "B" and "D" are round on one side."""
        deep = max(3, min(x2 - x1, y2 - y1) // 8)  # one point of it is only the thickening
        for area, upright in (((x1, y1, x2, y1 + deep), False), ((x1, y2 - deep, x2, y2), False), ((x1, y1, x1 + deep, y2), True), ((x2 - deep, y1, x2, y2), True)):
            side = ink.crop(area)
            rows = (side if upright else side.transpose(Image.Transpose.TRANSPOSE)).tobytes()
            inked = [b"\xff" in rows[i:i + deep] for i in range(0, len(rows), deep)][1:-1]
            if not (any(inked[:3]) and any(inked[-3:])) or sum(inked) < 0.93 * len(inked):
                return False
        return True

    def alone(x1: int, y1: int, x2: int, y2: int) -> bool:
        """White space on all four sides. A letter drawn with thick lines, or the corner of a coloured area, has none."""
        sides = [(x1, y1 - 4, x2, y1 - 1), (x1, y2 + 1, x2, y2 + 4), (x1 - 4, y1, x1 - 1, y2), (x2 + 1, y1, x2 + 4, y2)]
        light = [sorted(grey.crop(a).tobytes())[(a[2] - a[0]) * (a[3] - a[1]) // 2] for a in sides if a[0] >= 0 and a[1] >= 0 and a[2] <= width and a[3] <= height]
        return (len(light) == 4 and max(light) - min(light) < 45
                and all(ink.crop(a).histogram()[255] < 0.5 * (a[2] - a[0]) * (a[3] - a[1]) for a in sides))

    def thin(x1: int, y1: int, x2: int, y2: int) -> bool:
        """Frames are lines of less than 0.7 mm. A thicker ring is a letter."""
        side = min(x2 - x1, y2 - y1)
        at, a, b = 5, round(side * 0.3), round(side * 0.7)
        bands = [(x1 + a, y1 + at, x1 + b, y1 + at + 1), (x1 + a, y2 - at - 1, x1 + b, y2 - at), (x1 + at, y1 + a, x1 + at + 1, y1 + b), (x2 - at - 1, y1 + a, x2 - at, y1 + b)]
        return min(map(share, bands)) < 0.9 or share((x1 + a, y1 + a, x1 + b, y1 + b)) > 0.8  # or blackened all over

    boxes = [b for b in boxes if framed(*b) and alone(*b) and thin(*b)]
    out = []
    for x1, y1, x2, y2 in boxes:
        side = min(x2 - x1, y2 - y1)
        around, own = share((x1 - side, y1 - side, x2 + side, y2 + side)), share((x1, y1, x2, y2))
        if around * 9 - own > 8 * 0.32:
            continue  # inside a picture or pattern
        third = round(side * 0.36)
        if around * 9 - own > 8 * 0.07 and share((x1 + third, y1 + third, x2 - third, y2 - third)) > 0.95:
            continue  # the corner of a QR code: a frame around a solid square, beside a pattern
        # Fields for single letters and digits stand side by side. They are no choice.
        beside = [o for o in boxes if o != (x1, y1, x2, y2) and abs(o[1] - y1) < side / 3 and abs((o[3] - o[1]) - (y2 - y1)) < side / 3
                  and min(abs(o[0] - x2), abs(x1 - o[2])) < side * 0.6]
        if beside:
            continue
        inset = max(4, round(side * 0.22))
        filled = share((x1 + inset, y1 + inset, x2 - inset, y2 - inset))
        # A box blackened all over can be a correction: "not this one".
        state = EMPTY if filled < 0.03 else UNCLEAR if filled < 0.09 or filled > 0.8 else TICKED
        # A letter such as "O" or "D" has no ink in at least one corner.
        c = max(3, side // 7)
        corners = all(ink.crop(a).histogram()[255] for a in ((x1, y1, x1 + c, y1 + c), (x2 - c, y1, x2, y1 + c), (x1, y2 - c, x1 + c, y2), (x2 - c, y2 - c, x2, y2)))
        out.append({"box": [x1 / width, y1 / height, (x2 - x1) / width, (y2 - y1) / height], "sign": state, "corners": corners})
    return out


def _middle(box: list[float]) -> tuple[float, float]:
    return box[0] + box[2] / 2, box[1] + box[3] / 2


def _inside(word: dict, box: list[float]) -> bool:
    x, y = _middle(word["box"])
    return box[0] <= x <= box[0] + box[2] and box[1] <= y <= box[1] + box[3]


def _union(boxes: list[list[float]]) -> list[float]:
    left, top = min(b[0] for b in boxes), min(b[1] for b in boxes)
    return [left, top, max(b[0] + b[2] for b in boxes) - left, max(b[1] + b[3] for b in boxes) - top]


def _spaced(words: list[dict], word: dict) -> bool:
    """Part of a word written with spaces, such as "B e s c h e i d"."""
    i = words.index(word)
    return any(len(w["text"]) == 1 and w["text"].isalpha() for w in [*words[max(0, i - 1): i], *words[i + 1: i + 2]])


def put_back(lines: list[dict], signs: list[dict], filled: list[dict], recognised: bool = True) -> list[dict]:
    """Write the signs and the filled-in words into the lines they stand on.

    `lines` carry their `words`, each with text and box. Lines that get nothing stay exactly as they were.
    `recognised` says that the words come from text recognition, which takes a box for a letter now and then.
    """
    lines = [dict(l) for l in lines]
    kept = []

    def covering(sign: dict) -> list[dict]:
        """Words that the sign stands in: usually a letter that looks like a frame."""
        x, y = _middle(sign["box"])
        return [w for w in [*filled, *(w for l in lines for w in l.get("words", []))]
                if w["box"][0] - 0.001 < x < w["box"][0] + w["box"][2] and w["box"][1] < y < w["box"][1] + w["box"][3]
                and sum(c.isalnum() for c in w["text"]) > 1 and w["box"][2] > 1.3 * sign["box"][2]]

    def letter(sign: dict) -> bool:
        """A letter or digit stands where the sign is: it is that letter, or a field with an entry such as a tax class."""
        inside = [w for l in lines for w in l.get("words", []) if _inside(w, sign["box"])]
        spaced = any(_spaced(l["words"], w) for l in lines for w in inside if w in l.get("words", []))
        if sign["sign"] == EMPTY and recognised and not spaced and inside and all(len(w["text"]) == 1 for w in inside):
            return False  # nothing stands in it, so the letter is the frame itself
        ticks = _MISREAD if recognised and not spaced else _TICKS
        return any(w["text"].isalnum() and w["text"].lower() not in ticks for w in inside)

    clear = [s["box"] for s in signs if not covering(s) and not letter(s)]

    def joined(sign: dict) -> bool:
        """Text recognition took a box and the word beside it for one word. The choices of a form stand in a row
        or below each other and their boxes have one size. A letter in a heading has no such neighbour."""
        (x, y), (_, _, w, h) = _middle(sign["box"]), sign["box"]
        for b in clear if recognised and sign.get("corners") else []:
            bx, by = _middle(b)
            alike = abs(b[2] - w) <= 0.12 * w and abs(b[3] - h) <= 0.12 * h
            if alike and (abs(by - y) < 0.6 * h or (abs(bx - x) < 0.6 * w and abs(by - y) < 6 * h)):
                return True
        return False

    for sign in signs:
        if (covering(sign) and not joined(sign)) or letter(sign):
            continue
        inside = [w for l in lines for w in l.get("words", []) if _inside(w, sign["box"])]
        for l in lines:
            if any(w in inside for w in l.get("words", [])):
                l["words"], l["changed"] = [w for w in l["words"] if w not in inside], True
        kept.append({"text": sign["sign"], "box": sign["box"], "sign": True})

    for item in [*filled, *kept]:
        x, y = _middle(item["box"])
        best = None
        for l in lines:
            if not l.get("words"):
                continue
            lx, ly, lw, lh = l["box"]
            level = ly + lh / 2 + l.get("slope", 0) * (x - lx - lw / 2)
            if abs(level - y) > 0.5 * max(min(lh, 0.03), min(item["box"][3], 0.03)):
                continue
            gaps = [(w["box"][0] - x if w["box"][0] + w["box"][2] / 2 > x else (x - w["box"][0] - w["box"][2]) * (1.5 if item.get("sign") else 1)) for w in l["words"]]
            gap = max(0.0, min(gaps))
            if best is None or gap < best[0]:
                best = (gap, l)
        if best:
            best[1]["words"], best[1]["changed"] = [*best[1]["words"], item], True
        elif not item.get("sign"):  # a box without words beside it says nothing
            at = next((i for i, l in enumerate(lines) if l["box"][1] > y), len(lines))
            # Its text at once: the steps before it is rewritten below read the text of every line.
            lines.insert(at, {"text": item["text"], "confidence": 1.0, "box": item["box"], "words": [item], "changed": True})

    out = []
    lines = under_headings(_same_row(lines))
    for l in lines if recognised else in_order(lines):
        words, changed = l.pop("words", []), l.pop("changed", False)
        if changed:
            if not words:
                continue
            arabic = sum("؀" <= c <= "ۿ" for w in words for c in w["text"]) > 3
            words = sorted(words, key=lambda w: _middle(w["box"])[0], reverse=arabic)
            l["text"] = _signs_first(words)
            l["box"] = _union([w["box"] for w in words])
        out.append(l)
    return out


def _same_row(lines: list[dict]) -> list[dict]:
    """Text recognition can split "Reparatur? ☐ Ja ☒ Nein" in two. Pieces with a sign go back to the row they stand in."""
    out: list[dict] = []
    for l in lines:
        signed = any(w.get("sign") for w in l.get("words", []))
        for o in out:
            if not (signed or any(w.get("sign") for w in o.get("words", []))) or not l.get("words") or not o.get("words"):
                continue
            (x1, y1, w1, h1), (x2, y2, w2, h2) = o["box"], l["box"]
            slope = o.get("slope", 0) or l.get("slope", 0)
            apart = max(x2 - x1 - w1, x1 - x2 - w2)
            if abs((y1 + h1 / 2) + slope * (x2 + w2 / 2 - x1 - w1 / 2) - (y2 + h2 / 2)) < 0.4 * min(h1, h2) and -0.01 < apart < 0.1:
                o["words"], o["changed"], o["box"] = [*o["words"], *l["words"]], True, _union([o["box"], l["box"]])
                break
        else:
            out.append(l)
    return out


def _signs_first(words: list[dict]) -> str:
    """ "Ja ☒ Nein ☐" becomes "☒ Ja ☐ Nein", so that every sign stands before its own words."""
    if len(words) < 2 or not words[-1].get("sign") or words[0].get("sign"):
        return " ".join(w["text"] for w in words)
    if any(a.get("sign") and b.get("sign") for a, b in zip(words, words[1:])):
        return " ".join(w["text"] for w in words)  # the words between two signs were not recognised, so it is open what belongs where
    out, group = [], []
    for w in words:
        if not w.get("sign"):
            group.append(w["text"])
            continue
        # The question before the first answer is not part of that answer.
        start = max((i + 1 for i, t in enumerate(group[:-1]) if t.endswith(("?", ":", "؟"))), default=0)
        out += [*group[:start], w["text"], *group[start:]]
        group = []
    return " ".join(out + group)


def choices(line: str) -> list[tuple[str, str, int, int]]:
    """Every sign in a line with the words that belong to it, and where those words stand."""
    marks = list(SIGNS.finditer(line))
    out = []
    for m, following in zip(marks, [*marks[1:], None]):
        end = following.start() if following else len(line)
        text = line[m.end():end]
        out.append((m.group(), text.strip(), m.end() + len(text) - len(text.lstrip()), m.end() + len(text.rstrip())))
    return out
