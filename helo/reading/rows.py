"""Puts every answer back beside its question, and every line back where it stands on the page.

A form is not stored the way a person reads it. Many programs write all printed questions into
the PDF first and all answers after them, and text recognition returns the right-hand side of a
page as pieces of its own. A model then gets a pile of "ja, nein, nein" and deals them out by guessing.
Only the position says which answer belongs to which question, so plain code joins them.
"""

from __future__ import annotations

import re

_YES = r"ja|yes|نعم"
_NO = r"nein|no|لا"
_OPEN = r"unbekannt|nicht bekannt|keine angaben?|unknown|not known|غير معروف"
_NONE = r"entfällt|keine?|none|n/a|لا يوجد"
ANSWER = re.compile(rf"^[\W_]*(?:{_YES}|{_NO}|{_OPEN}|{_NONE})[\W_]*$", re.I)
CHOICE = re.compile(rf"^(?:{_YES}|{_NO}|entfällt|n/a)$", re.I)
MARK = re.compile(r"^[xX×✓✔✗✘]$")
LABEL = re.compile(r"[:?؟][.…_]*$")  # a word that waits for an answer
_GOES_ON = re.compile(r"^(?:am|ab|bis|zum|von|vom|seit|um|from|to|until|since|on)\b", re.I)  # "am: 14.09.   zum: 31.10."
UNREAD = "[?]"  # something is written there that Helo cannot read
EMPTY_CELL = "–"
_LONGEST, _WORDS = 45, 6  # an entry is short. Longer pieces are sentences of another column.
_FAR = 0.25  # of the page width, between a question and an entry that is not simply yes or no


_AFTER = r"(?=\s*$|\s+[^:?]{1,40}:)"
_GIVEN = re.compile(rf"[:?؟]\s*(?:(?P<yes>{_YES})|(?P<no>{_NO}|{_NONE})|(?P<open>{_OPEN})){_AFTER}", re.I)
# Without a colon only words that do not end half a sentence. "We have no" and "es gibt keine" go on in the next line.
_GIVEN_PLAIN = re.compile(rf"\s(?:(?P<yes>ja|yes)|(?P<no>nein|entfällt)|(?P<open>{_OPEN}))\s*$", re.I)


def given(text: str) -> list[str]:
    """What a line of a form answers: "yes", "no", "open" for unknown, "unread", or "empty" for a question without an answer.

    Ticked boxes are not among them, see forms.choices().
    """
    if text.rstrip().endswith(".") or ANSWER.match(text) or "☐" in text or "☒" in text:
        return []
    found = [m.lastgroup for m in _GIVEN.finditer(text)] or [m.lastgroup for m in _GIVEN_PLAIN.finditer(text)]
    return (["unread"] if UNREAD in text else []) + found or (["empty"] if LABEL.search(text.strip()) else [])


def _tilt(lines: list[dict]) -> float:
    """How far lines fall per page width on a photo taken at an angle."""
    long = sorted(l.get("slope", 0) for l in lines if l["box"][2] > 0.25)
    return long[len(long) // 2] if long else 0


def _level(box: list[float], tilt: float) -> float:
    return box[1] + box[3] / 2 - tilt * (box[0] + box[2] / 2)


def _upright(line: dict) -> bool:
    return line["box"][3] < 0.06 and (line["box"][2] > line["box"][3] / 2 or len(line["text"]) < 4)


def _text(words: list[dict]) -> str:
    return " ".join(w["text"] for w in words)


def _arabic(words: list[dict]) -> bool:
    return sum("؀" <= c <= "ۿ" for w in words for c in w["text"]) > 3


def _host(piece: dict, lines: list[dict], tilt: float) -> dict | None:
    """The line whose question this piece answers."""
    words, (x, y, w, h) = piece["words"], piece["box"]
    text = _text(words)
    rest = _text(words[1:]) if ANSWER.match(words[0]["text"]) else text
    labelled = any(LABEL.search(t["text"]) for t in words)
    goes_on = labelled and bool(_GOES_ON.match(rest))
    answer = bool(ANSWER.match(text) or (len(words) == 1 and MARK.match(text)) or (goes_on and rest != text))
    if len(words) > _WORDS or len(text) > _LONGEST or (labelled and not goes_on):
        return None
    best = None
    for o in lines:
        if o is piece or not o.get("words") or not _upright(o):
            continue
        mirrored = _arabic(o["words"])
        before = [t for t in o["words"] if (t["box"][0] > x + w / 2 if mirrored else t["box"][0] + t["box"][2] < x + w / 2)]
        if not before or any(t["box"][0] < x + w and x < t["box"][0] + t["box"][2] for t in o["words"] if t not in before):
            continue
        last = min(before, key=lambda t: t["box"][0]) if mirrored else max(before, key=lambda t: t["box"][0] + t["box"][2])
        gap = last["box"][0] - x - w if mirrored else x - last["box"][0] - last["box"][2]
        waits = bool(LABEL.search(last["text"]))
        off = abs(_level(last["box"], tilt) - _level(piece["box"], tilt)) / max(min(h, o["box"][3], 0.03), 0.004)
        if gap < -0.01 or off > (1.2 if answer and waits else 0.55):
            continue
        if not (answer or (goes_on and any(LABEL.search(t["text"]) for t in o["words"])) or (waits and gap < _FAR)):
            continue
        rank = (not waits, off > 0.55, gap)
        if best is None or rank < best[0]:
            best = (rank, o)
    if best and not answer and not goes_on and _beside_a_text(piece, lines, tilt):
        return None
    return best[1] if best else None


def _beside_a_text(piece: dict, lines: list[dict], tilt: float) -> bool:
    """Part of a column of its own, such as "Your contact: Ms Muster, room 12" next to a letter: the entry above or below it answers nothing."""
    (x, _, _, h), level = piece["box"], _level(piece["box"], tilt)
    for o in lines:
        if o is piece or abs(o["box"][0] - x) > 0.01 or not 0.6 * h < abs(_level(o["box"], tilt) - level) < 2.2 * h:
            continue
        beside = [l for l in lines if l is not o and l.get("words") and l["box"][0] + l["box"][2] < x and abs(_level(l["box"], tilt) - _level(o["box"], tilt)) < 0.6 * h]
        if beside and not any(LABEL.search(l["words"][-1]["text"]) for l in beside):
            return True
    return False


def _union(boxes: list[list[float]]) -> list[float]:
    left, top = min(b[0] for b in boxes), min(b[1] for b in boxes)
    return [left, top, max(b[0] + b[2] for b in boxes) - left, max(b[1] + b[3] for b in boxes) - top]


def _split(piece: dict) -> list[dict]:
    """Entries stored as one line although they stand far apart, such as two dates for "am: ... zum: ..."."""
    groups: list[list[dict]] = []
    for w in sorted(piece["words"], key=lambda w: w["box"][0]):
        if groups and w["box"][0] - groups[-1][-1]["box"][0] - groups[-1][-1]["box"][2] < 1.5 * piece["box"][3]:
            groups[-1].append(w)
        else:
            groups.append([w])
    return [piece | {"words": g, "box": _union([w["box"] for w in g])} for g in groups]


def join_rows(lines: list[dict]) -> list[dict]:
    """Join short entries with the question in the same row. `lines` carry their `words`."""
    lines = [dict(l) for l in lines]
    tilt = _tilt(lines)
    pieces = [l for l in lines if l.get("words") and _upright(l)]
    for piece in sorted(pieces, key=lambda l: l["box"][0], reverse=sum(map(_arabic, (l["words"] for l in pieces))) > len(pieces) / 2):
        others = [l for l in lines if l is not piece]
        parts = [(part, _host(part, others, tilt)) for part in _split(piece)]
        if len(parts) > 1 and not all(host for _, host in parts):
            parts = [(piece, _host(piece, others, tilt))]
        if not parts[0][1]:
            continue
        for part, host in parts:
            kept = [w for w in part["words"] if any(c.isalnum() for c in w["text"]) or MARK.match(w["text"])] or part["words"]  # text recognition adds "•"
            host["words"], host["changed"] = sorted([*host["words"], *kept], key=lambda w: w["box"][0]), True
            host["box"], host["confidence"] = _union([host["box"], part["box"]]), min(host["confidence"], part["confidence"])
            host["text"] = _text(host["words"])
        lines = others
    return lines


def gaps(lines: list[dict], signs: list[dict], picture) -> list[tuple[dict, tuple[int, int, int, int]]]:
    """Questions without an answer although something is written beside them, with the place in the picture.

    Text recognition overlooks a short "ja" at the edge of a page now and then.
    """
    from PIL import Image, ImageChops, ImageFilter

    column = [l["words"][-1]["box"] for l in lines if len(l.get("words") or []) > 1 and ANSWER.match(l["words"][-1]["text"])
              and l["words"][-1]["box"][0] - l["words"][-2]["box"][0] - l["words"][-2]["box"][2] > 0.05]
    column = [b for b in column if sum(abs(b[0] - o[0]) < 0.06 for o in column) > 1]  # at least two answers below each other
    waiting = []  # each with the part of the page to look at
    for l in lines:
        if not l.get("words") or not _upright(l):
            continue
        mirrored = _arabic(l["words"])
        last = min(l["words"], key=lambda w: w["box"][0]) if mirrored else max(l["words"], key=lambda w: w["box"][0])
        if LABEL.search(last["text"]):
            waiting.append((l, last["box"], mirrored, None))
        elif column and not ANSWER.match(last["text"]) and not mirrored:
            waiting.append((l, last["box"], False, (min(b[0] for b in column) - 0.02, max(b[0] + b[2] for b in column) + 0.02)))
    if not waiting:
        return []
    grey = picture.convert("L")
    width, height = grey.size
    small = grey.resize((max(1, width // 4), max(1, height // 4)), Image.Resampling.BOX)
    paper = small.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.BoxBlur(6)).resize(grey.size, Image.Resampling.BILINEAR)
    ink = ImageChops.subtract(paper, grey).point(lambda v: 255 if v > 45 else 0)
    for x, y, w, h in [*(s["box"] for s in signs), *(w["box"] for l in lines if _upright(l) for w in l.get("words", []))]:  # what was read is no news
        ink.paste(0, (int((x - 0.002) * width), int((y - 0.15 * h) * height), int((x + w + 0.002) * width) + 1, int((y + 1.15 * h) * height) + 1))
    tilt, out = _tilt(lines), []
    first_edge, last_edge = min(l["box"][0] for l in lines), max(l["box"][0] + l["box"][2] for l in lines)
    for l, last, mirrored, only in waiting:
        tall, level = min(last[3], 0.03), _level(last, tilt)
        space = 0.5 * tall * height / width
        # Entries beside the question that were read belong to another one. Look only as far as they begin.
        beside = [o["box"] for o in lines if o is not l and _upright(o) and abs(_level(o["box"], tilt) - level) < 0.8 * tall]
        if mirrored:
            right = last[0] - space
            left = max([first_edge - 0.01, *(b[0] + b[2] + 0.01 for b in beside if b[0] < right)])
        else:
            left = last[0] + last[2] + space
            right = min([last_edge + 0.01, *(b[0] - 0.01 for b in beside if b[0] > left)])
        if only:
            left, right = max(left, only[0]), min(right, only[1])
        # Cut along the line, which is not level on a photo taken at an angle.
        wide, high, fall = int((right - left) * width), int(1.3 * tall * height), tilt * height / width
        if right - left < 0.02 or high < 6:
            continue
        x0, y0 = left * width, (level + tilt * left) * height - high / 2
        strip = ink.transform((wide, high), Image.Transform.AFFINE, (1, 0, x0, fall, 1, y0))
        columns, rows = strip.transpose(Image.Transpose.TRANSPOSE).tobytes(), strip.tobytes()
        filled = [x for x in range(wide) if 0 < columns[x * high: (x + 1) * high].count(b"\xff") < 0.8 * high]  # a full column is a frame
        if len(filled) < 0.3 * high or any(rows[y * wide: (y + 1) * wide].count(b"\xff") > 0.5 * wide for y in range(high)):
            continue  # a speck, or a line to write on
        first, end = filled[0], filled[-1] + 1
        tops = [y for y in range(high) if b"\xff" in rows[y * wide + first: y * wide + end]]
        if tops and tops[-1] - tops[0] >= 0.3 * high:
            x1, y1 = x0 + first - high // 2, y0 + fall * (first + end) / 2 - high // 2
            out.append((l, (max(0, int(x1)), max(0, int(y1)), min(width, int(x1) + end - first + high), min(height, int(y1) + 2 * high))))
    return out


def empty_cells(lines: list[dict]) -> list[dict]:
    """If a row of entries leaves out a column, write every heading beside its entry, so that none slips below the wrong one.

    Only for text from the file: on a photo, the entry may be there and just not recognised.
    """
    tilt, lines = _tilt(lines), [dict(l) for l in lines]
    rows: list[list[dict]] = []
    for l in sorted((l for l in lines if l.get("words") and _upright(l)), key=lambda l: _level(l["box"], tilt)):
        if rows and abs(_level(rows[-1][0]["box"], tilt) - _level(l["box"], tilt)) < 0.5 * min(rows[-1][0]["box"][3], l["box"][3]):
            rows[-1].append(l)
        else:
            rows.append([l])
    for upper, lower in zip(rows, rows[1:]):
        heads = sorted((c for l in upper for c in _split(l)), key=lambda c: c["box"][0])
        cells = sorted((c for l in lower for c in _split(l)), key=lambda c: c["box"][0])
        high = lower[0]["box"][3]
        if not 1 < len(cells) < len(heads) <= 8 or _level(lower[0]["box"], tilt) - _level(upper[0]["box"], tilt) > 3 * high:
            continue
        if any(len(_text(c["words"])) > 32 or re.search(r"\d|[:?.]$", _text(c["words"])) or any(w.get("sign") for w in c["words"]) for c in heads):
            continue
        below = [min(range(len(heads)), key=lambda i: abs(heads[i]["box"][0] - c["box"][0])) for c in cells]
        if len(set(below)) < len(cells) or any(abs(heads[i]["box"][0] - c["box"][0]) > 0.012 for i, c in zip(below, cells)):
            continue
        # "Familienname: Beispiel Geburtsname: – Pflegegrad: 3". A model overlooks a lonely "–" and gives everyone a wrong birth name.
        named = []
        for i, head in enumerate(heads):
            cell = next((c for at, c in zip(below, cells) if at == i), None)
            x, y = (cell or head)["box"][0], cells[0]["box"][1]
            named.append({"text": _text(head["words"]) + ":", "box": [x - 0.0002, y, 0.0001, high]})
            named += cell["words"] if cell else [{"text": EMPTY_CELL, "box": [x, y, 0.005, high]}]
        row = lower[0]
        row["words"], row["changed"], row["box"], row["text"] = named, True, _union([w["box"] for w in named]), _text(named)
        lines = [l for l in lines if not any(l is o for o in lower[1:])]
    return lines


def in_order(lines: list[dict]) -> list[dict]:
    """Put lines that were stored late back between those they stand between.

    Columns stay as they are: only lines above or below each other have an order.
    """
    tilt, out = _tilt(lines), []
    for l in lines:
        at = len(out)
        if _upright(l):
            x, _, w, h = l["box"]
            above, below = [], []
            for i, o in enumerate(out):
                ox, _, ow, oh = o["box"]
                if not _upright(o) or min(x + w, ox + ow) - max(x, ox) < 0.3 * min(w, ow):
                    continue
                apart = _level(o["box"], tilt) - _level(l["box"], tilt)
                if abs(apart) > 0.6 * min(h, oh):
                    (below if apart > 0 else above).append(i)
            if above and below and 0 < min(below) - max(above) <= 2:  # an exact gap. Letterheads and footers stay where they are.
                at = min(below)
        out.insert(at, l)
    return out


def _centre(word: dict) -> float:
    return word["box"][0] + word["box"][2] / 2


def _marks(word: dict) -> bool:
    """A tick, a cross, or something small that could not be read."""
    return bool(word.get("sign") or MARK.match(word["text"]) or (word["text"] == UNREAD and word["box"][2] < 0.06))


def under_headings(lines: list[dict]) -> list[dict]:
    """Ticks in a table often stand below "ja | nein", far away from the words. Write the heading beside each tick."""
    heads = []
    for l in lines:
        found = [w for w in l.get("words", []) if CHOICE.match(w["text"])]
        if not found or any(w.get("sign") or MARK.match(w["text"]) for w in l["words"]):
            continue
        found.sort(key=lambda w: w["box"][0])
        if len(found) == 1 and len(l["words"]) == 1:  # the other heading was not recognised
            heads.append((l["box"][1] + l["box"][3] / 2, found, l))
            continue
        if len(found) < 2:
            continue
        space = min(b["box"][0] - a["box"][0] - a["box"][2] for a, b in zip(found, found[1:]))
        if space > l["box"][3]:  # "ja nein" side by side in a sentence is no heading
            heads.append((l["box"][1] + l["box"][3] / 2, found, l))
    used = {}
    for l in lines if heads else []:
        y = l["box"][1] + l["box"][3] / 2
        above = [(at, found, head) for at, found, head in heads if at < y - 0.5 * l["box"][3]]
        if not above or any(CHOICE.match(w["text"]) for w in l.get("words", [])):
            continue
        (_, columns, head), words, changed = max(above, key=lambda a: a[0]), [], False
        near = 0.5 * min((b["box"][0] - a["box"][0] for a, b in zip(columns, columns[1:])), default=0.05)
        ordered = sorted(l.get("words", []), key=lambda w: w["box"][0])
        alone = len(columns) == 1
        if alone and (sum(map(_marks, ordered)) < 2 or not any(_marks(w) and abs(_centre(w) - _centre(columns[0])) < near for w in ordered)):
            continue
        for i, w in enumerate(ordered):
            words.append(w)
            if not _marks(w) or any(not _marks(o) for o in ordered[i + 1: i + 2]):
                continue
            column = min(columns, key=lambda c: abs(_centre(c) - _centre(w)))
            if abs(_centre(column) - _centre(w)) > near:
                if not alone:
                    continue
                column = {"text": UNREAD}
            words[-1] = w if w.get("sign") else {"text": "☒", "box": w["box"], "sign": True}
            words.append({"text": column["text"], "box": [w["box"][0] + w["box"][2], w["box"][1], 0.0, w["box"][3]]})
            changed = True
        if changed:
            l["words"], l["changed"] = words, True
            used.setdefault(id(head), (head, l))
    for head, first in used.values():  # text recognition often reports the headings last
        if head["words"] and lines.index(head) > lines.index(first):
            lines = [l for l in lines if l is not head]
            lines.insert(lines.index(first), head)
    return lines
