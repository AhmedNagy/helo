"""R10: a bank account that differs from the sender's other letters. The IBANs are invented, with valid check digits."""

from pathlib import Path

import pytest

from database import household
from helo.app import bank, store
from helo.reading.pages import Page

PDF = (Path(__file__).parent.parent / "samples" / "s-de-01" / "original.pdf").read_bytes()
OLD, NEW, OTHER = "DE89 3704 0044 0532 0130 00", "DE02 1203 0000 0000 2020 51", "DE12 5001 0517 0648 4898 90"


def test_ibans_are_found_with_or_without_spaces_and_only_when_valid():
    assert bank.ibans(f"Bitte überweisen Sie auf IBAN {OLD} BIC COBADEFFXXX") == {OLD.replace(" ", "")}
    assert bank.ibans("konto de89370400440532013000.") == {"DE89370400440532013000"}
    assert bank.ibans(f"{OLD} {NEW}") == {OLD.replace(" ", ""), NEW.replace(" ", "")}
    assert bank.ibans("DE89 3704 0044 0532 0130 01") == set()  # one digit wrong
    assert bank.ibans("AT61 1904 3002 3457 3201") == {"AT611904300234573201"}
    assert bank.ibans("Bestellnummer DE12 3456, Kundennummer 7890") == set()


def letter(conn, text, sender):
    id = store.add_document(conn, [store.Upload(PDF + text.encode() + sender.encode())], language="de")["id"]
    result = {"reader": {"id": "m", "name": "m", "version": "1", "local": True}, "pipeline": "14", "prompt": "1", "read_at": "2026-12-19T10:00:00",
              "steps": [], "error": None, "type": "invoice", "deadlines": [],
              "facts": [{"id": 0, "kind": "sender", "value": sender, "page": 1, "source_text": sender, "certain": True, "found_by": "model"}]}
    store.save_reading(conn, id, result, [Page(1, "page-1.jpg", 100, 100, [{"text": text, "confidence": 1, "box": [0, 0, 1, 1]}], "file")])
    return id


@pytest.fixture
def home(db, admin_url, clean):
    return household(admin_url, "home", "home")[0]


def check(db, home, id, sender):
    with db.household(home) as conn:
        return bank.changed(conn, id, sender, "m")


def test_a_new_account_from_a_known_sender_is_pointed_out(db, home):
    with db.household(home) as conn:
        letter(conn, f"Rechnung März. IBAN {OLD}", "Stadtwerke Musterstadt GmbH")
        new = letter(conn, f"Rechnung April. Neue Bankverbindung: IBAN {NEW}", "Stadtwerke Musterstadt")
    assert check(db, home, new, "Stadtwerke Musterstadt") == {"here": [NEW], "before": [OLD], "letters": [1]}


def test_no_warning_when_the_known_account_is_still_named(db, home):
    with db.household(home) as conn:
        letter(conn, f"IBAN {OLD}", "Stadtwerke Musterstadt")
        new = letter(conn, f"IBAN {OLD} oder IBAN {NEW}", "Stadtwerke Musterstadt")
    assert check(db, home, new, "Stadtwerke Musterstadt") is None


def test_no_warning_for_another_sender_a_first_letter_or_no_account(db, home):
    with db.household(home) as conn:
        letter(conn, f"IBAN {OLD}", "Stadtwerke Musterstadt")
        other = letter(conn, f"IBAN {NEW}", "Muster Versicherung AG")
        first = letter(conn, f"IBAN {OTHER}", "Finanzamt Neuss")
        none = letter(conn, "Ihr Termin am 5. Januar", "Stadtwerke Musterstadt")
    assert check(db, home, other, "Muster Versicherung AG") is None
    assert check(db, home, first, "Finanzamt Neuss") is None
    assert check(db, home, none, "Stadtwerke Musterstadt") is None
    assert check(db, home, other, None) is None


def test_another_households_letters_are_never_compared(db, admin_url, home):
    other, _ = household(admin_url, "other", "other")
    with db.household(other) as conn:
        letter(conn, f"IBAN {OLD}", "Stadtwerke Musterstadt")
    with db.household(home) as conn:
        mine = letter(conn, f"IBAN {NEW}", "Stadtwerke Musterstadt")
    assert check(db, home, mine, "Stadtwerke Musterstadt") is None
