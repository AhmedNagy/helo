"""Combine what a letter states with the rules for its type.

The letter's own instructions come first. If they disagree with a rule, the
earlier date is shown and the conflict is flagged.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from .calendar import why_not_working_day
from .rules import RULES, Dates, Outcome, Rule, calculate

# Missing one of these could cost money, a right or a service.
CRITICAL_ACTIONS = {"object", "sue", "defend", "pay", "cancel", "agree", "reply", "appear"}

RULE_FOR_TYPE = {
    "tax_notice": "tax_notice_objection",
    "official_decision": "official_decision_objection",
    "court_payment_order": "court_payment_order",
    "enforcement_order": "enforcement_order",
    "insurance_increase": "insurance_increase",
    "rent_increase": "rent_increase",
}


@dataclass(frozen=True)
class Stated:
    """A deadline written in the letter: either a date or a period, plus its source."""

    action: str
    date: date | None = None
    number: int | None = None
    unit: str | None = None
    starts_with: str = "unknown"
    fact: int | None = None  # which extracted passage it came from
    doubts: tuple[str, ...] = ()


@dataclass
class Deadline:
    action: str
    critical: bool
    outcome: Outcome
    basis: str  # letter, rule, letter_and_rule
    rule: str | None = None
    facts: list[int] = field(default_factory=list)


def _from_letter(s: Stated, dates: Dates, rule: Rule | None) -> Deadline:
    if s.date:
        out = Outcome(s.date, True, [f"The letter names this date: {s.date:%a} {s.date.day} {s.date:%b %Y}."], possible=[s.date])
        if closed := why_not_working_day(s.date):
            out.steps.append(f"That is {closed}. Helo does not move a date the letter names.")
    elif s.number and s.unit:
        starts, moves = s.starts_with, None
        if rule and rule.action == s.action:
            # The letter names the period; the rule says how such a period is counted.
            moves = rule.weekend_moves
            if starts in ("notification", "unknown"):
                starts = rule.starts_with
        out = calculate(Rule("stated", "", s.action, s.number, s.unit, starts, moves), dates)
    else:
        out = Outcome(None, False, reasons=["The letter mentions a deadline, but Helo could not read the date."])
    if s.doubts:
        out.certain = False
        out.reasons = [*s.doubts, *out.reasons]
    return Deadline(s.action, s.action in CRITICAL_ACTIONS, out, "letter", facts=[] if s.fact is None else [s.fact])


def _merge(a: Deadline, b: Deadline, rule_id: str | None) -> Deadline:
    """a comes from the letter, b from a rule or another passage."""
    merged = Deadline(a.action, a.critical or b.critical, a.outcome, a.basis, rule_id, sorted({*a.facts, *b.facts}))
    if rule_id:
        merged.basis = "letter_and_rule"
    da, db = a.outcome.date, b.outcome.date
    if da == db:
        # The same date reached twice. The more certain route wins.
        merged.outcome = a.outcome if a.outcome.certain or not b.outcome.certain else b.outcome
        return merged
    first, other = sorted([a.outcome, b.outcome], key=lambda o: o.date or date.max)
    reasons = [*first.reasons]
    if da and db:
        reasons.insert(0, f"The letter and the usual rule lead to different dates ({da} and {db}). Helo uses the earlier one.")
    merged.outcome = Outcome(first.date, False, first.steps, reasons or other.reasons,
                             [*first.questions, *(q for q in other.questions if q not in first.questions)],
                             sorted({*first.possible, *other.possible}))
    return merged


def deadlines_for_letter(letter_type: str, dates: Dates, stated: list[Stated], *, labour_court: bool = False, fine: bool = False,
                         type_doubts: tuple[str, ...] = ()) -> list[Deadline]:
    """`fine`: the official decision is a fine notice (Bußgeldbescheid), which has two weeks from service (OWiG § 67)."""
    rule_id = RULE_FOR_TYPE.get(letter_type)
    if rule_id and labour_court and letter_type in ("court_payment_order", "enforcement_order"):
        rule_id = "labour_court_order"
    if fine and letter_type == "official_decision":
        rule_id = "fine_notice_objection"
    rule = RULES[rule_id] if rule_id else None
    found = [_from_letter(s, dates, rule) for s in stated]

    # The same deadline is often mentioned twice in one letter.
    unique: list[Deadline] = []
    for d in found:
        twin = next((u for u in unique if u.action == d.action and u.outcome.date == d.outcome.date), None)
        if twin:
            unique[unique.index(twin)] = _merge(twin, d, None)
        else:
            unique.append(d)

    if rule:
        by_rule = Deadline(rule.action, True, calculate(rule, dates), "rule", rule_id)
        # A decision may only be open to court action (Klage), never assume which.
        sue = next((u for u in unique if u.action == "sue"), None)
        same = [u for u in unique if u.action == rule.action]
        if same:
            i = unique.index(same[0])
            unique[i] = _merge(same[0], by_rule, rule_id)
        elif letter_type in ("official_decision", "tax_notice"):
            # The short period only starts if the letter explains how to object (AO § 356, VwGO § 58, SGG § 66).
            if not sue or letter_type == "tax_notice":
                by_rule.outcome.certain = False
                by_rule.outcome.reasons.insert(0, "Helo found no instructions on how to object (Rechtsbehelfsbelehrung) in the letter.")
                unique.append(by_rule)
        else:
            unique.append(by_rule)
        # The model may call the rule's own deadline "other". The same day must not appear twice.
        ruled = next((u for u in unique if u.rule), None)
        for u in [u for u in unique if ruled and u.action == "other" and u.outcome.date and u.outcome.date == ruled.outcome.date]:
            unique.remove(u)
            ruled.facts = sorted({*ruled.facts, *u.facts})
            ruled.basis = "letter_and_rule"
        if type_doubts:
            for u in unique:
                if u.rule:
                    u.outcome.certain = False
                    u.outcome.reasons = [*type_doubts, *u.outcome.reasons]

    return sorted(unique, key=lambda d: (d.outcome.date or date.max, d.action))
