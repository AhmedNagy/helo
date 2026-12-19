"""Dates come from the worked examples in docs/german-letters.md, plus the edge cases AGENTS.md asks for."""

from datetime import date

import pytest

from helo.deadlines import RULES, Dates, Stated, calculate, deadlines_for_letter
from helo.deadlines.calendar import add_months, add_period, easter_sunday, nationwide_holidays, next_working_day


def run(rule, **dates):
    return calculate(RULES[rule], Dates(**dates))


# --- Worked examples ---------------------------------------------------------

def test_tax_notice():
    out = run("tax_notice_objection", posted=date(2027, 3, 1))
    assert (out.date, out.certain) == (date(2027, 4, 5), True)


def test_official_decision_over_easter():
    # Assumes the 4-day rule applies. Arrival on that same 4th day leaves one possibility.
    out = run("official_decision_objection", posted=date(2027, 2, 24), arrived=date(2027, 2, 28))
    assert (out.date, out.certain) == (date(2027, 3, 30), True)


def test_premium_increase_shows_the_earlier_date():
    # Whether the weekend rule applies is not reviewed: show Sunday, mention Monday.
    out = run("insurance_increase", arrived=date(2027, 1, 30))
    assert out.date == date(2027, 2, 28)
    assert out.possible == [date(2027, 2, 28), date(2027, 3, 1)]
    assert not out.certain


def test_court_payment_order():
    assert run("court_payment_order", served=date(2027, 2, 5)).date == date(2027, 2, 19)
    assert run("labour_court_order", served=date(2027, 2, 5)).date == date(2027, 2, 12)


# --- Calendar ------------------------------------------------------------------

@pytest.mark.parametrize("year,expected", [(2024, (3, 31)), (2025, (4, 20)), (2026, (4, 5)), (2027, (3, 28)), (2038, (4, 25))])
def test_easter(year, expected):
    assert easter_sunday(year) == date(year, *expected)


def test_nine_nationwide_holidays():
    days = nationwide_holidays(2027)
    assert len(days) == 9
    assert {date(2027, 3, 26), date(2027, 3, 29), date(2027, 5, 6), date(2027, 5, 17)} <= set(days)


def test_month_ends():
    assert add_months(date(2027, 1, 31), 1) == date(2027, 2, 28)
    assert add_months(date(2028, 1, 31), 1) == date(2028, 2, 29)
    assert add_months(date(2027, 12, 31), 2) == date(2028, 2, 29)
    assert add_months(date(2027, 2, 28), 1) == date(2027, 3, 28)  # not the 31st


def test_one_month_is_not_four_weeks():
    assert add_period(date(2027, 3, 1), 1, "months") != add_period(date(2027, 3, 1), 4, "weeks")


def test_christmas_chain():
    # Fri 25, Sat 26, Sun 27 December 2026
    assert next_working_day(date(2026, 12, 25)) == date(2026, 12, 28)


# --- Rules -----------------------------------------------------------------------

def test_tax_notice_before_2025_uses_three_days():
    out = run("tax_notice_objection", posted=date(2024, 12, 30))
    assert out.date == date(2025, 2, 3)  # received 2 Jan, 2 Feb is a Sunday


def test_deemed_day_on_weekend_is_not_moved():
    # Posted Tue 2 Mar, 4th day is Sat 6 Mar. Moving it to Monday would be later.
    assert run("tax_notice_objection", posted=date(2027, 3, 2)).date == date(2027, 4, 6)


def test_printed_date_stands_in_for_posting_date():
    out = run("tax_notice_objection", printed=date(2027, 3, 1))
    assert (out.date, out.certain) == (date(2027, 4, 5), True)
    assert "earliest possible posting date" in out.steps[0]


def test_late_arrival_keeps_the_earlier_date():
    out = run("tax_notice_objection", printed=date(2027, 3, 1), arrived=date(2027, 3, 12))
    assert (out.date, out.certain) == (date(2027, 4, 5), False)


def test_early_arrival_of_a_decision_gives_the_earlier_date():
    out = run("official_decision_objection", printed=date(2027, 3, 1), arrived=date(2027, 3, 2))
    assert (out.date, out.certain) == (date(2027, 4, 2), False)


def test_missing_service_date_asks_for_the_envelope():
    out = run("court_payment_order", printed=date(2027, 2, 1))
    assert out.date == date(2027, 2, 15) and not out.certain
    assert "envelope" in out.questions[0]


def test_nothing_known_gives_no_date_and_is_never_certain():
    for rule in RULES:
        out = run(rule)
        assert out.date is None and not out.certain and out.questions


def test_rent_increase_runs_to_the_end_of_the_second_month():
    out = run("rent_increase", arrived=date(2027, 3, 10))
    assert out.date == date(2027, 5, 31)
    assert run("rent_increase", arrived=date(2026, 12, 31)).date == date(2027, 2, 28)  # a Sunday, not moved


def test_no_rule_claims_to_be_reviewed():
    assert not any(r.reviewed for r in RULES.values())


# --- Letter and rule together -------------------------------------------------

TAX = Dates(printed=date(2027, 3, 1), arrived=date(2027, 3, 4))


def test_letter_confirms_the_rule():
    [d] = deadlines_for_letter("tax_notice", TAX, [Stated("object", number=1, unit="months", starts_with="notification")])
    assert (d.outcome.date, d.outcome.certain, d.basis) == (date(2027, 4, 5), True, "letter_and_rule")


def test_conflict_uses_the_earlier_date_and_flags_it():
    [d] = deadlines_for_letter("tax_notice", TAX, [Stated("object", number=2, unit="weeks", starts_with="notification")])
    assert (d.outcome.date, d.outcome.certain) == (date(2027, 3, 19), False)
    assert "different dates" in d.outcome.reasons[0]


def test_rule_applies_even_if_the_model_missed_the_deadline():
    [d] = deadlines_for_letter("court_payment_order", Dates(served=date(2027, 2, 5)), [])
    assert d.outcome.date == date(2027, 2, 19) and d.critical


def test_labour_court_is_shorter():
    [d] = deadlines_for_letter("court_payment_order", Dates(served=date(2027, 2, 5)), [], labour_court=True)
    assert d.outcome.date == date(2027, 2, 12)


def test_decision_open_only_to_court_action_gets_no_objection():
    found = deadlines_for_letter("official_decision", TAX, [Stated("sue", number=1, unit="months", starts_with="notification")])
    assert [d.action for d in found] == ["sue"]


def test_decision_without_instructions_is_uncertain():
    [d] = deadlines_for_letter("official_decision", TAX, [])
    assert d.action == "object" and not d.outcome.certain


def test_named_date_is_not_moved():
    [d] = deadlines_for_letter("invoice", TAX, [Stated("pay", date=date(2027, 3, 14))])  # a Sunday
    assert d.outcome.date == date(2027, 3, 14) and d.outcome.certain


def test_doubt_about_a_passage_makes_the_deadline_uncertain():
    [d] = deadlines_for_letter("invoice", TAX, [Stated("pay", date=date(2027, 3, 14), doubts=("Not found in the letter.",))])
    assert not d.outcome.certain


def test_weekend_end_is_not_a_conflict():
    # Posted Wed 27 Jan: received Sun 31 Jan, then Sun 28 Feb, which moves to Mon 1 Mar.
    [d] = deadlines_for_letter("tax_notice", Dates(printed=date(2027, 1, 27)),
                               [Stated("object", number=1, unit="months", starts_with="notification")])
    assert (d.outcome.date, d.outcome.certain) == (date(2027, 3, 1), True)


def test_the_rule_and_an_unnamed_action_on_the_same_day_are_one_deadline():
    found = deadlines_for_letter("rent_increase", Dates(arrived=date(2026, 12, 9)),
                                 [Stated("other", number=2, unit="calendar_months", starts_with="arrival", fact=6)])
    assert [(d.action, d.outcome.date, d.outcome.certain, d.facts) for d in found] == [("agree", date(2027, 2, 28), True, [6])]
    # A different day is never swallowed.
    found = deadlines_for_letter("rent_increase", Dates(arrived=date(2026, 12, 9)), [Stated("other", date=date(2027, 1, 15))])
    assert len(found) == 2


def test_a_tax_notice_that_never_mentions_an_objection_is_uncertain():
    """AO § 356: the month only starts if the notice explains the right to object. The date stays, as the earliest possible one."""
    [d] = deadlines_for_letter("tax_notice", TAX, [])
    assert d.outcome.date == run("tax_notice_objection", printed=TAX.printed, posted=TAX.posted, arrived=TAX.arrived).date
    assert not d.outcome.certain and "Rechtsbehelfsbelehrung" in d.outcome.reasons[0]
    both = deadlines_for_letter("tax_notice", TAX, [Stated("sue", number=1, unit="months", starts_with="notification")])
    assert {d.action for d in both} == {"object", "sue"}  # naming the court hides nothing
    [named] = deadlines_for_letter("tax_notice", TAX, [Stated("object", number=1, unit="months", starts_with="notification")])
    assert named.outcome.certain


# --- Fine notice (Bußgeldbescheid): two weeks from service, OWiG § 67 (1), § 46 (1) with StPO § 43. Checked 19 Dec 2026 ---

@pytest.mark.parametrize("served,expected", [
    (date(2027, 2, 8), date(2027, 2, 22)),     # Monday to Monday
    (date(2027, 2, 6), date(2027, 2, 22)),     # served on a Saturday: ends on Saturday 20 Feb, moves to Monday
    (date(2027, 12, 11), date(2027, 12, 27)),  # ends on Christmas Day, then a Sunday: Monday 27 Dec
    (date(2027, 1, 22), date(2027, 2, 5)),     # across a month end
    (date(2026, 12, 24), date(2027, 1, 7)),    # across the year, past New Year's Day
])
def test_fine_notice(served, expected):
    out = run("fine_notice_objection", served=served)
    assert (out.date, out.certain) == (expected, True)


def test_fine_notice_without_the_envelope_date_asks_and_uses_the_earlier_date():
    out = run("fine_notice_objection", printed=date(2027, 2, 8), arrived=date(2027, 2, 11))
    assert out.date == date(2027, 2, 25) and not out.certain
    assert "Which date is written on the envelope (Zustellung)?" in out.questions


def test_an_official_decision_is_a_fine_notice_only_when_it_says_so():
    served = Dates(served=date(2027, 2, 8))
    [fine] = deadlines_for_letter("official_decision", served, [Stated("object", number=2, unit="weeks", starts_with="service")], fine=True)
    assert (fine.outcome.date, fine.rule, fine.outcome.certain) == (date(2027, 2, 22), "fine_notice_objection", True)
    [other] = deadlines_for_letter("court_payment_order", served, [], fine=True)
    assert other.rule == "court_payment_order"
