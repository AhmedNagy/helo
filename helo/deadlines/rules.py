"""The documented rules, and one function that applies any of them.

When two dates are possible, every possibility is calculated and the earliest is
shown. A result is only `certain` when no input was missing and all possibilities
lead to the same date.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from .calendar import add_period, next_working_day, why_not_working_day

CHECKED = "2026-12-15"


@dataclass(frozen=True)
class Rule:
    id: str
    letter: str  # English name, German term
    action: str
    number: int
    unit: str  # days, weeks, months, calendar_months
    starts_with: str  # deemed, notification, service, arrival, printed, unknown
    # True: moves to the next working day. False: never. None: to be reviewed, so
    # both dates are calculated and the earlier one is shown.
    weekend_moves: bool | None
    source: str = ""
    checked: str = CHECKED
    reviewed: bool = False  # by a lawyer, see docs/german-letters.md


RULES: dict[str, Rule] = {
    r.id: r
    for r in [
        Rule("tax_notice_objection", "Tax notice (Steuerbescheid)", "object", 1, "months", "deemed", True,
             "https://www.gesetze-im-internet.de/ao_1977/__355.html"),
        Rule("official_decision_objection", "Official decision (Bescheid)", "object", 1, "months", "notification", True,
             "https://www.gesetze-im-internet.de/vwgo/__70.html"),
        Rule("court_payment_order", "Court payment order (Mahnbescheid)", "object", 2, "weeks", "service", True,
             "https://www.gesetze-im-internet.de/zpo/__692.html"),
        Rule("enforcement_order", "Enforcement order (Vollstreckungsbescheid)", "object", 2, "weeks", "service", True,
             "https://e-justice.europa.eu/pdf-export/2082_de"),
        Rule("labour_court_order", "Either order from a labour court (Arbeitsgericht)", "object", 1, "weeks", "service", True,
             "https://www.gesetze-im-internet.de/arbgg/__46a.html"),
        # Weeks end on the same weekday, and a Saturday, Sunday or holiday moves the end to the next working day:
        # OWiG § 46 (1) applies the StPO, whose § 43 says so.
        Rule("fine_notice_objection", "Fine notice (Bußgeldbescheid)", "object", 2, "weeks", "service", True,
             "https://www.gesetze-im-internet.de/owig_1968/__67.html", checked="2026-12-19"),
        Rule("insurance_increase", "Insurance premium increase (Beitragserhöhung)", "cancel", 1, "months", "arrival", None,
             "https://www.gesetze-im-internet.de/vvg_2008/__40.html"),
        Rule("rent_increase", "Request to agree to a rent increase (Mieterhöhung)", "agree", 2, "calendar_months", "arrival", False,
             "https://www.gesetze-im-internet.de/bgb/__558b.html"),
    ]
}


@dataclass(frozen=True)
class Dates:
    printed: date | None = None
    posted: date | None = None
    arrived: date | None = None
    served: date | None = None


@dataclass
class Outcome:
    date: date | None
    certain: bool
    steps: list[str] = field(default_factory=list)  # how the shown date was reached
    reasons: list[str] = field(default_factory=list)  # why it is not certain
    questions: list[str] = field(default_factory=list)  # what the user could answer
    possible: list[date] = field(default_factory=list)  # every date considered


def _day(d: date) -> str:
    return f"{d:%a} {d.day} {d:%b %Y}"


def _deemed(d: Dates) -> tuple[date, str] | None:
    posted = d.posted or d.printed
    if not posted:
        return None
    days = 4 if posted >= date(2025, 1, 1) else 3
    what = "Posted" if d.posted else "Printed (used as the earliest possible posting date)"
    received = posted + timedelta(days=days)
    return received, f"{what} {_day(posted)}. Counts as received {days} days later: {_day(received)}."


def _starts(rule: Rule, d: Dates, out: Outcome) -> list[tuple[date, str]]:
    """Every possible start of the period, each with its explanation."""
    starts: list[tuple[date, str]] = []
    ask_arrival = "When did the letter arrive?"
    deemed = _deemed(d)
    printed = d.printed and (d.printed, f"Printed {_day(d.printed)}, used because no later date is known.")
    arrived = d.arrived and (d.arrived, f"Arrived {_day(d.arrived)}.")

    if rule.starts_with == "deemed":
        if deemed:
            starts.append(deemed)
            if d.arrived and d.arrived > deemed[0]:
                starts.append(arrived)
                out.reasons.append("It arrived later than the law assumes. That may allow more time, but Helo uses the earlier date.")
        else:
            out.questions.append("Which date is printed on the letter?")
    elif rule.starts_with == "notification":
        if deemed:
            starts.append(deemed)
        if arrived:
            starts.append(arrived)
        else:
            if printed:
                starts.append(printed)
            out.questions.append(ask_arrival)
    elif rule.starts_with == "service":
        if d.served:
            starts.append((d.served, f"Formally served {_day(d.served)}."))
        else:
            if arrived or printed:
                starts.append(arrived or printed)
            out.questions.append("Which date is written on the envelope (Zustellung)?")
    elif rule.starts_with == "arrival":
        if arrived:
            starts.append(arrived)
        else:
            if printed:
                starts.append(printed)
            out.questions.append(ask_arrival)
    elif rule.starts_with == "printed":
        if printed:
            starts.append((d.printed, f"Printed {_day(d.printed)}."))
        else:
            out.questions.append("Which date is printed on the letter?")
    else:
        if printed:
            starts.append(printed)
        elif arrived:
            starts.append(arrived)
        out.reasons.append("The letter does not say clearly when the period starts.")
    return starts


_UNITS = {"days": "day", "weeks": "week", "months": "month"}


def _period(rule: Rule) -> str:
    if rule.unit == "calendar_months":
        return f"Until the end of calendar month {rule.number} after that"
    return f"Plus {rule.number} {_UNITS[rule.unit]}{'s' if rule.number != 1 else ''}"


def calculate(rule: Rule, dates: Dates) -> Outcome:
    out = Outcome(date=None, certain=False)
    candidates: list[tuple[date, list[str]]] = []
    for start, why in _starts(rule, dates, out):
        end = add_period(start, rule.number, rule.unit)
        steps = [why, f"{_period(rule)}: {_day(end)}."]
        closed = why_not_working_day(end)
        moved = next_working_day(end)
        if not closed:
            candidates.append((end, steps))
        elif rule.weekend_moves is True:
            candidates.append((moved, [*steps, f"That is {closed}, so it moves to {_day(moved)}."]))
        elif rule.weekend_moves is False:
            candidates.append((end, [*steps, f"That is {closed}. This kind of period is not moved."]))
        else:
            candidates.append((end, [*steps, f"That is {closed}. It might move to {_day(moved)}, but this is not confirmed."]))
            candidates.append((moved, steps))
            out.reasons.append("It is not settled whether the weekend rule applies here, so Helo uses the earlier date.")

    if not candidates:
        out.reasons.append("A date needed for the calculation is missing.")
        return out
    candidates.sort(key=lambda c: c[0])
    out.date, out.steps = candidates[0]
    out.possible = sorted({c[0] for c in candidates})
    if out.questions:
        out.reasons.append("A date is missing, so Helo used the earliest possible one.")
    elif len(out.possible) > 1 and not out.reasons:
        out.reasons.append("Two dates are possible, so Helo uses the earlier one.")
    out.certain = len(out.possible) == 1 and not out.questions and rule.starts_with != "unknown"
    if out.certain:
        out.reasons = []
    return out
