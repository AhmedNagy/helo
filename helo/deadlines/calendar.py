"""Calendar arithmetic for German periods (BGB §§ 187, 188, 193)."""

from __future__ import annotations

import calendar
from datetime import date, timedelta
from functools import lru_cache


def easter_sunday(year: int) -> date:
    """Gregorian Easter (Meeus/Jones/Butcher)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    g = (b - (b + 8) // 25 + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return date(year, month, day + 1)


@lru_cache
def nationwide_holidays(year: int) -> dict[date, str]:
    """The nine holidays that apply in every state.

    State holidays are left out on purpose. Ignoring one can only make a
    deadline earlier, never later.
    """
    easter = easter_sunday(year)
    return {
        date(year, 1, 1): "Neujahr",
        easter - timedelta(days=2): "Karfreitag",
        easter + timedelta(days=1): "Ostermontag",
        date(year, 5, 1): "Tag der Arbeit",
        easter + timedelta(days=39): "Christi Himmelfahrt",
        easter + timedelta(days=50): "Pfingstmontag",
        date(year, 10, 3): "Tag der Deutschen Einheit",
        date(year, 12, 25): "1. Weihnachtstag",
        date(year, 12, 26): "2. Weihnachtstag",
    }


def why_not_working_day(day: date) -> str | None:
    if name := nationwide_holidays(day.year).get(day):
        return f"a public holiday ({name})"
    return {5: "a Saturday", 6: "a Sunday"}.get(day.weekday())


def next_working_day(day: date) -> date:
    while why_not_working_day(day):
        day += timedelta(days=1)
    return day


def add_months(day: date, months: int) -> date:
    """Same day number N months later, or the last day of that month."""
    index = day.year * 12 + day.month - 1 + months
    year, month = divmod(index, 12)
    last = calendar.monthrange(year, month + 1)[1]
    return date(year, month + 1, min(day.day, last))


def end_of_month(day: date) -> date:
    return day.replace(day=calendar.monthrange(day.year, day.month)[1])


def add_period(start: date, number: int, unit: str) -> date:
    """End of a period. The day of the event itself does not count."""
    if unit == "days":
        return start + timedelta(days=number)
    if unit == "weeks":
        return start + timedelta(weeks=number)
    if unit == "months":
        return add_months(start, number)
    if unit == "calendar_months":
        return end_of_month(add_months(start.replace(day=1), number))
    raise ValueError(f"Unknown unit: {unit}")
