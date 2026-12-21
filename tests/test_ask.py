"""Questions answered by code (R19, first layer): money to pay, who writes, and the same letter added twice."""

from datetime import date
from pathlib import Path

import pytest

from database import household
from helo.app import ask, store
from helo.reading.pages import Page

PDF = (Path(__file__).parent.parent / "samples" / "s-de-01" / "original.pdf").read_bytes()
pytestmark = pytest.mark.usefixtures("clean")
FORM = ("Bescheinigung des Arbeitgebers. Hiermit bestätigen wir, dass Frau Erika Beispiel seit dem 1. Januar 2020 bei uns "
        "beschäftigt ist. Das monatliche Bruttogehalt beträgt 3.000,00 EUR. Die regelmäßige Arbeitszeit beträgt 40 Stunden "
        "in der Woche. Das Arbeitsverhältnis ist unbefristet und ungekündigt. Musterstadt, den 10.12.2026.")


def amount(value, detail="payment_due", certain=True, source="Bitte zahlen Sie"):
    return {"kind": "amount", "value": value, "detail": detail, "page": 1, "source_text": source, "certain": certain}


def letter(conn, *, sender="Muster GmbH", facts=(), deadlines=(), text="Rechnung", printed=None, warning=False, arrival="2026-12-01",
           done=False, content=None):
    id = store.add_document(conn, [store.Upload(content or PDF + text.encode() + sender.encode())], language="de", arrival_date=arrival)["id"]
    all_facts = [{"kind": "sender", "value": sender, "page": 1, "source_text": sender, "certain": True}, *facts]
    if printed:
        all_facts.append({"kind": "printed_date", "value": printed, "page": 1, "source_text": printed, "certain": True})
    if warning:
        all_facts.append({"kind": "warning", "value": "gift_cards", "page": 1, "source_text": "Gutscheine", "certain": True})
    result = {"reader": {"id": "m", "name": "m", "version": "1", "local": True}, "pipeline": "15", "prompt": "1",
              "read_at": "2026-12-19T10:00:00", "steps": [], "error": None, "type": "invoice",
              "deadlines": [{"action": a, "date": d, "certain": c, "critical": False} for a, d, c in deadlines],
              "facts": [f | {"id": i, "found_by": "model"} for i, f in enumerate(all_facts)]}
    store.save_reading(conn, id, result, [Page(1, "page-1.jpg", 100, 100, [{"text": text, "confidence": 1, "box": [0, 0, 1, 1]}], "file")])
    if done:
        store.change_document(conn, id, {"done": True})
    return id


def answer(db, home, **period):
    with db.household(home) as conn:
        letters = store.documents(conn, "m", ("15", "1"))
        return ask.to_pay(conn, letters, "m", **period)


@pytest.fixture
def home(db, admin_url):
    id, _ = household(admin_url, "home", "home")
    return id


def test_only_amounts_code_can_vouch_for_are_added_and_every_other_says_why(db, home):
    with db.household(home) as conn:
        power = letter(conn, sender="Stadtwerke", facts=[amount("312.40 EUR"), amount("2000.00 EUR", "other")], deadlines=[("pay", "2027-01-15", True)])
        school = letter(conn, sender="Schule", facts=[amount("150.00 EUR")])
        unsure = letter(conn, sender="Übersetzer", facts=[amount("85.00 EUR", certain=False)], deadlines=[("pay", "2027-01-02", True)])
        scam = letter(conn, sender="Gebührenstelle", facts=[amount("89.90 EUR")], deadlines=[("pay", "2026-12-28", True)], warning=True)
        two = letter(conn, sender="Versand", facts=[amount("40.00 EUR"), amount("45.90 EUR")])
        letter(conn, sender="Alt", facts=[amount("99.00 EUR")], done=True)
        letter(conn, sender="Refund", facts=[amount("39.99 EUR", "refund")])
    got = answer(db, home)
    assert got["totals"] == [{"currency": "EUR", "amount": "462.40"}]  # 312.40 + 150.00, nothing else
    why = {(i["document"], i["amount"]): i["not_counted"] for i in got["items"]}
    assert why == {(power, "312.40 EUR"): None, (school, "150.00 EUR"): None, (unsure, "85.00 EUR"): ask.UNSURE,
                   (scam, "89.90 EUR"): ask.CAREFUL, (two, "40.00 EUR"): ask.SEVERAL, (two, "45.90 EUR"): ask.SEVERAL}
    first = got["items"][0]
    assert first["counted"] and first["page"] == 1 and first["source_text"] == "Bitte zahlen Sie"  # rule 6: where it was read


def test_a_period_counts_letters_by_payment_date_and_lists_letters_without_one(db, home):
    with db.household(home) as conn:
        january = letter(conn, facts=[amount("100.00 EUR")], deadlines=[("pay", "2027-01-20", True)])
        letter(conn, sender="Februar", facts=[amount("200.00 EUR")], deadlines=[("pay", "2027-02-03", True)])
        undated = letter(conn, sender="Ohne", facts=[amount("50.00 EUR")])
    got = answer(db, home, start=date(2027, 1, 1), end=date(2027, 1, 31))
    assert got["totals"] == [{"currency": "EUR", "amount": "100.00"}]
    assert [(i["document"], i["not_counted"]) for i in got["items"]] == [(january, None), (undated, ask.NO_DATE)]


def test_the_earlier_payment_date_and_a_persons_answer_count(db, home):
    with db.household(home) as conn:
        id = letter(conn, facts=[amount("100.00 EUR")], deadlines=[("pay", "2027-01-20", True), ("pay", "2027-01-10", False)])
    [item] = answer(db, home)["items"]
    assert (item["date"], item["date_certain"]) == (date(2027, 1, 10), False)  # rule 5: the earlier date, still to confirm
    with db.household(home) as conn:
        store.answer(conn, id, "pay:2027-01-10", "2027-02-01")
    [item] = answer(db, home)["items"]
    assert (item["date"], item["date_certain"]) == (date(2027, 1, 20), True)


def test_currencies_are_never_added_together(db, home):
    with db.household(home) as conn:
        letter(conn, facts=[amount("10.00 EUR")])
        letter(conn, sender="Swiss", facts=[amount("20.00 CHF")])
        letter(conn, sender="Odd", facts=[amount("zwanzig Euro")])
    got = answer(db, home)
    assert got["totals"] == [{"currency": "CHF", "amount": "20.00"}, {"currency": "EUR", "amount": "10.00"}]
    assert [i["not_counted"] for i in got["items"] if i["amount"] == "zwanzig Euro"] == [ask.UNREAD]


def test_senders_group_spellings_and_keep_the_readable_one(db, home):
    with db.household(home) as conn:
        letter(conn, sender="STADT MUSTERSTADT", arrival="2026-12-15")
        letter(conn, sender="Stadt Musterstadt.", arrival="2026-11-02", done=True)
        letter(conn, sender="Finanzamt", arrival="2026-10-01")
        letters = store.documents(conn, "m", ("15", "1"))
    groups = ask.senders(letters)
    assert [(g["name"], len(g["letters"]), g["open"]) for g in groups] == [("Stadt Musterstadt.", 2, 1), ("Finanzamt", 1, 1)]
    assert [x["date"] for x in groups[0]["letters"]] == [date(2026, 12, 15), date(2026, 11, 2)]


def test_the_same_letter_added_as_another_file_is_shown_but_bills_of_one_sender_are_not(db, home):
    with db.household(home) as conn:
        pdf = letter(conn, text=FORM, printed="2026-12-10", content=PDF + b"pdf")
        photo = letter(conn, text=FORM.replace("ä", "a"), printed="2026-12-10", content=PDF + b"photo")
        next_month = letter(conn, text=FORM, printed="2027-01-10", content=PDF + b"next")
        other = letter(conn, text="Ganz anderer Brief über die Müllabfuhr und die Gebühren im neuen Jahr. " * 4, content=PDF + b"other")
        assert [x["id"] for x in ask.look_alikes(conn, pdf, "m")] == [photo]
        assert ask.look_alikes(conn, next_month, "m") == []
        assert ask.look_alikes(conn, other, "m") == []


def test_another_households_letters_are_never_part_of_an_answer(db, admin_url, home):
    with db.household(home) as conn:
        letter(conn, text=FORM, printed="2026-12-10", content=PDF + b"mine")
    other, _ = household(admin_url, "other", "other")
    with db.household(other) as conn:
        theirs = letter(conn, text=FORM, printed="2026-12-10", content=PDF + b"theirs", facts=[amount("10.00 EUR")])
        assert ask.look_alikes(conn, theirs, "m") == []
    assert answer(db, home)["items"] == []
