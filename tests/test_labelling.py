"""Help for writing the correct answers: picking from lines of the letter, and plain counting. Only code, no model."""

from datetime import date

import pytest

from evaluation.labelling import count, pickable
from helo.reading.pages import Page


def page(*texts, box=(0.1, 0.1, 0.5, 0.03)):
    return Page(1, "page-1.jpg", 60, 80, [{"text": t, "confidence": 1.0, "box": list(box)} for t in texts], "image")


def test_a_line_offers_its_dates_amounts_and_periods():
    line, = pickable(page("Bitte zahlen Sie 80,00 € innerhalb von 2 Wochen, spätestens bis zum 21.12.2026."), "de")
    assert line["dates"] == [{"date": "2026-12-21", "doubt": None}]
    assert line["amounts"] == ["80.00"] and line["currency"] == "EUR"
    assert line["periods"] == [{"number": 2, "unit": "weeks"}]
    assert line["box"] == [0.1, 0.1, 0.5, 0.03]


def test_parts_of_a_date_are_not_offered_as_amounts():
    line, = pickable(page("Zahlbar bis 21.12.2026: 1.250,00"), "de")
    assert line["amounts"] == ["1250.00"]


def test_quantities_are_not_offered_as_amounts():
    line, = pickable(page("Verbrauch 3.577 kWh, Betrag 312,40 €"), "de")
    assert line["amounts"] == ["312.40"]


def test_a_doubtful_date_says_why():
    line, = pickable(page("Due 03/04/2027"), "en")
    assert line["dates"][0]["doubt"]


def test_working_days_are_not_offered_as_a_period():
    """Helo cannot count working days yet, so it must not suggest counting calendar days instead."""
    line, = pickable(page("Bitte antworten Sie innerhalb von 14 Werktagen."), "de")
    assert line["periods"] == []


def test_a_period_that_goes_on_in_the_next_line_belongs_to_the_first():
    first, second = pickable(page("Die Frist beträgt einen", "Monat. Sie beginnt mit der Bekanntgabe."), "de")
    assert first["periods"] == [{"number": 1, "unit": "months"}] and second["periods"] == []


def test_empty_lines_and_lines_without_a_place_are_left_out():
    p = Page(1, "page-1.jpg", 60, 80, [{"text": "  ", "box": [0, 0, 1, 1]}, {"text": "Ohne Ort"}, {"text": "Mit Ort", "box": [0, 0, 1, 1]}])
    assert [l["text"] for l in pickable(p, "de")] == ["Mit Ort"]


def test_counting_a_month_ends_on_the_last_day_of_a_short_month():
    assert count(date(2027, 3, 31), 1, "months") == {"date": "2027-04-30", "not_working": None, "next_working": None}


def test_counting_to_a_weekend_offers_the_next_working_day():
    r = count(date(2027, 1, 2), 2, "weeks")  # a Saturday
    assert r == {"date": "2027-01-16", "not_working": "a Saturday", "next_working": "2027-01-18"}


def test_counting_to_a_public_holiday_offers_the_next_working_day():
    r = count(date(2026, 12, 11), 2, "weeks")
    assert r["date"] == "2026-12-25" and "holiday" in r["not_working"] and r["next_working"] == "2026-12-28"


@pytest.mark.parametrize("number, unit", [(0, "days"), (401, "days"), (3, "years")])
def test_counting_refuses_what_it_cannot_do(number, unit):
    with pytest.raises(ValueError):
        count(date(2027, 1, 4), number, unit)
