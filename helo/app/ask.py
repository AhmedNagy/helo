"""Questions about the household's letters that code answers exactly (R19, Q17, first layer).

No model takes part: the answers come from the facts Helo already checked against the letters. Each answer names every
letter it used, with the page and the words an amount was read from (rule 6). Code adds up money only when it can
vouch for each part, and says why it left any amount out, so a total is never larger or smaller in silence.

Answers never say that nothing is to pay or nothing is due (rule 7): they say what Helo found in the letters it has.
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from uuid import UUID

import psycopg

from . import store

# Why an amount is not part of a total. The app explains each in words.
UNSURE = "unsure"  # Helo could not confirm the amount in the letter
SEVERAL = "several"  # the letter asks for more than one amount: adding them could count one twice
CAREFUL = "careful"  # the letter shows signs of a scam: its amount must not look like a bill to pay
NO_DATE = "no_date"  # no payment date found, and a period was asked for
UNREAD = "unread"  # the amount could not be understood as a number and a currency

_AMOUNT = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s+([A-Z]{3})\s*$")


def _money(value: str | None) -> tuple[Decimal, str] | None:
    match = _AMOUNT.match(value or "")
    if not match:
        return None
    try:
        return Decimal(match[1]), match[2]
    except InvalidOperation:
        return None


def _pay_date(deadlines: list[dict]) -> tuple[date | None, bool]:
    """The earliest date to pay, a person's answer first (rule 5: of two dates, the earlier one)."""
    days = [(x["answer"] or x["date"], x["answer"] is not None or x["certain"]) for x in deadlines if x["action"] == "pay"]
    days = [d for d in days if d[0] is not None]
    return min(days, key=lambda d: d[0]) if days else (None, True)


def to_pay(conn: psycopg.Connection, letters: list[dict], usual: str, *, start: date | None = None, end: date | None = None,
           person: UUID | None = None) -> dict:
    """What the open letters ask to be paid, with a total per currency of the amounts code can vouch for.

    `letters`: the overview's letters (store.documents), read with the usual model `usual`, so that both use the same
    reading. With a period, a letter counts when its payment date falls in it.
    """
    wanted = {d["id"]: d for d in letters
              if not d["done"] and d["result"] and not d["result"]["error"] and (not person or d.get("concerns") in (None, person))}
    if not wanted:
        return {"start": start, "end": end, "totals": [], "items": []}
    rows = conn.execute(f"""
        SELECT d.id AS document, f.number, f.value, f.page, f.source_text, f.certain
          FROM documents d JOIN LATERAL ({store._SHOWN}) r ON true
          JOIN facts f ON f.reading_id = r.id AND f.kind = 'amount' AND f.detail = 'payment_due'
         WHERE d.id = ANY(%(ids)s)
         ORDER BY d.number, f.number""", {"ids": list(wanted), "usual": usual}).fetchall()
    per_letter: dict[UUID, list[dict]] = {}
    for row in rows:
        per_letter.setdefault(row["document"], []).append(row)

    items, totals = [], {}
    for id, amounts in per_letter.items():
        d = wanted[id]
        r = d["result"]
        when, when_certain = _pay_date(r["deadlines"])
        if (start or end) and when is not None and ((start and when < start) or (end and when > end)):
            continue
        for a in amounts:
            money = _money(a["value"])
            why = (UNREAD if not money else CAREFUL if r["warnings"] else UNSURE if not a["certain"]
                   else SEVERAL if len(amounts) > 1 else NO_DATE if (start or end) and when is None else None)
            if why is None:
                totals[money[1]] = totals.get(money[1], Decimal(0)) + money[0]
            items.append({"document": id, "number": d["number"], "title": d["title"], "type": r["type"], "sender": r["sender"],
                          "amount": a["value"], "page": a["page"], "source_text": a["source_text"],
                          "date": when, "date_certain": when_certain, "counted": why is None, "not_counted": why})
    items.sort(key=lambda x: (not x["counted"], x["date"] is None, x["date"] or date.max, x["number"]))
    return {"start": start, "end": end, "items": items,
            "totals": [{"currency": c, "amount": f"{v:.2f}"} for c, v in sorted(totals.items())]}


def senders(letters: list[dict]) -> list[dict]:
    """Who writes to the household: letters grouped by sender as Helo read it, the most recent first.

    Names are compared without case, punctuation and extra spaces, so "Stadt Musterstadt" and "STADT MUSTERSTADT."
    are one sender, shown in the first spelling that is not all capitals. Different spellings of one office stay apart: Helo does not guess that two names are the same.
    """
    groups: dict[str, dict] = {}
    for d in letters:
        r = d["result"]
        if not r or r["error"] or not (r.get("sender") or "").strip():
            continue
        key = " ".join(re.sub(r"[^\w]+", " ", r["sender"].casefold()).split())
        when = d["arrival_date"] or d["added_at"].date()
        group = groups.setdefault(key, {"name": r["sender"], "letters": [], "open": 0, "newest": when})
        group["letters"].append({"id": d["id"], "number": d["number"], "title": d["title"], "type": r["type"], "date": when, "done": d["done"]})
        group["open"] += not d["done"]
        if when and (not group["newest"] or when > group["newest"]):
            group["newest"] = when
        if group["name"].isupper() and not r["sender"].isupper():  # "Stadt Musterstadt" reads better than "STADT MUSTERSTADT"
            group["name"] = r["sender"]
    out = sorted(groups.values(), key=lambda g: (g["newest"] or date.min, len(g["letters"])), reverse=True)
    for g in out:
        g["letters"].sort(key=lambda x: (x["date"] or date.min, x["number"]), reverse=True)
    return out


LOOK_ALIKE = 0.8  # trigram similarity of the whole text; different letters of the Demo household stay below 0.5


def look_alikes(conn: psycopg.Connection, id: UUID, usual: str) -> list[dict]:
    """Other letters of the household with nearly the same text and the same printed date: perhaps the same letter twice.

    The fingerprint finds the same files added twice. This also finds a letter added once as a PDF and once as a photo.
    Two bills of the same sender differ in their printed date, so they are not shown as alike. Helo deletes nothing itself.
    """
    return conn.execute(f"""
        WITH texts AS (SELECT p.document_id, string_agg(p.text, ' ' ORDER BY p.number) AS text FROM pages p GROUP BY p.document_id),
             printed AS (SELECT d.id, (SELECT f.value FROM facts f WHERE f.reading_id = r.id AND f.kind = 'printed_date' ORDER BY f.number LIMIT 1) AS value
                           FROM documents d LEFT JOIN LATERAL ({store._SHOWN}) r ON true)
        SELECT o.id, o.number, o.title, o.done_at IS NOT NULL AS done
          FROM texts mine JOIN texts other ON other.document_id <> mine.document_id
          JOIN documents o ON o.id = other.document_id
          JOIN printed pm ON pm.id = mine.document_id JOIN printed po ON po.id = other.document_id
         WHERE mine.document_id = %(id)s AND length(mine.text) >= 200
           AND similarity(mine.text, other.text) >= %(limit)s
           AND (pm.value IS NULL OR po.value IS NULL OR pm.value = po.value)
         ORDER BY o.number""", {"id": id, "usual": usual, "limit": LOOK_ALIKE}).fetchall()
