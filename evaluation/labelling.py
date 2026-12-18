"""Help for writing the correct answers: lines of the page to pick from, and plain counting of days.

Only code is used here, never a model, so that answers stay independent of what Helo's model reads.
The person still decides: every value shown here is a suggestion that they see beside the line it came from.
"""

from __future__ import annotations

from datetime import date

from helo.deadlines.calendar import add_period, next_working_day, why_not_working_day
from helo.reading.pages import Page
from helo.reading.values import currency_of, find_amounts, find_dates, find_periods, money_role, western

UNITS = ("days", "weeks", "months")


def pickable(page: Page, language: str) -> list[dict]:
    """Each line of a page with its place, and the dates, amounts and periods that code finds in it."""
    lines = []
    texts = [l.get("text", "").strip() for l in page.lines]
    for i, line in enumerate(page.lines):
        text = texts[i]
        if not text or not line.get("box"):
            continue
        # A period may go on in the next line: "beträgt einen / Monat". It belongs to the line where it starts.
        joined = f"{text} {texts[i + 1]}" if i + 1 < len(texts) else text
        dates = find_dates(text, language)
        plain = western(text)
        for f in dates:  # 21.12.2026 holds no amount 21.12
            plain = plain[:f.start] + " " * (f.end - f.start) + plain[f.end:]
        amounts = [a for a in find_amounts(plain) if money_role(text, a) != "unit"]
        lines.append({
            "text": text, "box": line["box"],
            "dates": [{"date": f.date.isoformat(), "doubt": f.doubt} for f in dates],
            "amounts": [f"{a:.2f}" for a in dict.fromkeys(amounts)],
            "currency": currency_of(text),
            "periods": [{"number": p.number, "unit": p.unit} for p in find_periods(joined) if p.unit in UNITS and not p.doubt and p.start < len(text)],
        })
    return lines


def count(start: date, number: int, unit: str) -> dict:
    """Plain counting from a day. Which day to start from, and whether the next working day counts, is for the person to decide."""
    if unit not in UNITS:
        raise ValueError("Count in days, weeks or months.")
    if not 0 < number <= 400:
        raise ValueError("Enter a number from 1 to 400.")
    end = add_period(start, number, unit)
    why = why_not_working_day(end)
    return {"date": end.isoformat(), "not_working": why, "next_working": next_working_day(end).isoformat() if why else None}
