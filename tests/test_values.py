from datetime import date
from decimal import Decimal

import pytest

from helo.reading.values import (currency_of, deadline_hints, find_amounts, find_dates, find_periods, from_hijri,
                                 start_of_period)

D = date


@pytest.mark.parametrize("text,expected", [
    ("Musterstadt, den 01.03.2027", D(2027, 3, 1)),
    ("am 1. März 2027", D(2027, 3, 1)),
    ("bis zum 5.4.27 zahlen", D(2027, 4, 5)),
    ("2027-03-01", D(2027, 3, 1)),
    ("on March 5, 2027", D(2027, 3, 5)),
    ("5th April 2027", D(2027, 4, 5)),
    ("في موعد أقصاه ١٥ مارس ٢٠٢٧", D(2027, 3, 15)),
    ("١٥/٠٣/٢٠٢٧", D(2027, 3, 15)),
])
def test_dates(text, expected):
    [found] = find_dates(text, "ar" if "م" in text else "de")
    assert found.date == expected and found.doubt is None


def test_impossible_date_is_ignored():
    assert find_dates("31.02.2027") == []


def test_english_slash_date_is_ambiguous_and_earlier_wins():
    [found] = find_dates("pay by 04/03/2027", "en")
    assert found.date == D(2027, 3, 4) and found.doubt
    [found] = find_dates("pay by 25/03/2027", "en")
    assert found.date == D(2027, 3, 25) and not found.doubt
    [found] = find_dates("Zahlung bis 04/03/2027", "de")
    assert found.date == D(2027, 3, 4) and not found.doubt


def test_missing_year_is_filled_in_and_doubted():
    [found] = find_dates("bis zum 15. Januar", reference=D(2026, 12, 10))
    assert found.date == D(2027, 1, 15) and found.doubt


def test_hijri_dates_are_always_doubted():
    assert abs((from_hijri(1446, 9, 1) - D(2025, 3, 1)).days) <= 1  # Ramadan 2025
    assert abs((from_hijri(1445, 1, 1) - D(2023, 7, 19)).days) <= 1
    [found] = find_dates("١ رمضان ١٤٤٦", "ar")
    assert found.doubt


@pytest.mark.parametrize("text,number,unit", [
    ("innerhalb eines Monats nach Bekanntgabe", 1, "months"),
    ("binnen zwei Wochen seit der Zustellung", 2, "weeks"),
    ("innerhalb von 14 Tagen", 14, "days"),
    ("bis zum Ablauf des zweiten Kalendermonats nach dem Zugang", 2, "calendar_months"),
    ("within fourteen days of receipt", 14, "days"),
    ("خلال ١٤ يوماً من استلام", 14, "days"),
    ("خلال شهر من", 1, "months"),
])
def test_periods(text, number, unit):
    found = find_periods(text)[0]
    assert (found.number, found.unit) == (number, unit)


def test_start_of_period():
    assert start_of_period("einen Monat nach Bekanntgabe") == "notification"
    assert start_of_period("zwei Wochen seit der Zustellung") == "service"
    assert start_of_period("14 Tage nach Erhalt") == "arrival"
    assert start_of_period("within 14 days of the date of this letter") == "printed"
    assert start_of_period("innerhalb von 14 Tagen") == "unknown"


@pytest.mark.parametrize("text,value", [
    ("312,40 €", "312.40"), ("1.234,56 EUR", "1234.56"), ("£1,234.56", "1234.56"), ("850 Euro", "850.00"),
    ("1.250 €", "1250.00"), ("49,- €", "49.00"), ("٣٥٠٫٥٠ جنيه", "350.50"),
])
def test_amounts(text, value):
    assert find_amounts(text) == [Decimal(value)]


def test_currency():
    assert [currency_of(t) for t in ("5 €", "£5", "٥ جنيه", "5")] == ["EUR", "GBP", "EGP", None]


def test_hints_find_deadlines_and_skip_time_spans():
    ref = D(2027, 3, 1)
    [h] = deadline_hints("Bitte zahlen Sie bis spätestens 15.03.2027.", "de", ref)
    assert h.date == D(2027, 3, 15)
    [h] = deadline_hints("Die Frist zur Einlegung beträgt einen Monat.", "de", ref)
    assert (h.number, h.unit) == (1, "months")
    assert deadline_hints("Abrechnung vom 01.01.2028 bis 31.12.2028", "de", ref) == []
    [h] = deadline_hints("die Summe von 312,40 € bis spätestens 08.04.2027", "de", ref)
    assert h.date == D(2027, 4, 8)
    [h] = deadline_hints("die Summe von 312,40 EUR bis 08.04.2027", "de", ref)
    assert h.date == D(2027, 4, 8)
    assert deadline_hints("Ihr Schreiben vom 15.03.2027", "de", ref) == []
