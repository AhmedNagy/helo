"""R10: bank details that differ from the sender's earlier letters, a common sign of a forged letter.

Plain code, no model: IBANs are found in the text Helo read and validated by their check digits (ISO 13616), and
compared with the other letters from the same sender. Helo says that they differ; it never says that a letter is fake.
"""

from __future__ import annotations

import re
from uuid import UUID

import psycopg
from rapidfuzz import fuzz

# Countries Helo looks for, and the length of their IBANs. A fixed length keeps text that happens to validate out.
LENGTHS = {"DE": 22, "AT": 20, "CH": 21, "NL": 18, "BE": 16, "FR": 27, "IT": 27, "ES": 24, "LU": 20, "PL": 28, "GB": 22, "IE": 22, "DK": 18}
_START = re.compile(r"\b([A-Z]{2})\s?\d{2}")


def same_name(a: str | None, b: str | None) -> bool:
    a, b = (re.sub(r"[^\w]+", " ", x or "").lower().strip() for x in (a, b))
    return bool(a and b) and (a == b or fuzz.token_set_ratio(a, b) >= 92)


def valid(iban: str) -> bool:
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{10,30}", iban) or LENGTHS.get(iban[:2]) != len(iban):
        return False
    digits = "".join(str(int(c, 36)) for c in iban[4:] + iban[:4])
    return int(digits) % 97 == 1


def ibans(text: str) -> set[str]:
    """Every valid IBAN in the text, without spaces. A run of characters is cut to the country's length, because
    text recognition often joins the IBAN with the word after it, and the country fixes its length."""
    found, text = set(), text.upper()
    for m in _START.finditer(text):  # every start, so that two accounts written one after the other are both found
        length = LENGTHS.get(m.group(1))
        raw = re.sub(r"\s", "", text[m.start():m.start() + length + 12])[:length] if length else ""
        if length and len(raw) == length and valid(raw):
            found.add(raw)
    return found


def spaced(iban: str) -> str:
    return " ".join(iban[i:i + 4] for i in range(0, len(iban), 4))


def changed(conn: psycopg.Connection, document: UUID, sender: str | None, usual: str) -> dict | None:
    """Accounts in this letter that no other letter from the same sender names, when those letters name others."""
    if not sender:
        return None
    mine = ibans(" ".join(r["text"] for r in conn.execute("SELECT text FROM pages WHERE document_id = %s", [document])))
    if not mine:
        return None
    others = conn.execute("""
        SELECT d.id, d.number, f.value AS sender FROM documents d
          JOIN LATERAL (SELECT id FROM readings r WHERE r.document_id = d.id AND r.error IS NULL
                         ORDER BY (r.reader = %s) DESC, r.read_at DESC LIMIT 1) r ON true
          JOIN facts f ON f.reading_id = r.id AND f.kind = 'sender'
         WHERE d.id <> %s""", [usual, document]).fetchall()
    earlier: dict[str, set[int]] = {}
    for o in others:
        if not same_name(o["sender"], sender):
            continue
        for iban in ibans(" ".join(r["text"] for r in conn.execute("SELECT text FROM pages WHERE document_id = %s", [o["id"]]))):
            earlier.setdefault(iban, set()).add(o["number"])
    if not earlier or mine & set(earlier):
        return None
    return {"here": sorted(spaced(i) for i in mine), "before": sorted(spaced(i) for i in earlier),
            "letters": sorted({n for numbers in earlier.values() for n in numbers})}
