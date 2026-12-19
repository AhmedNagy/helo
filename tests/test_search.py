"""Search (R18): words in the letters' pages, names and senders, with filters, inside one household only."""

from pathlib import Path

import pytest

from database import household
from helo.app import store
from helo.reading.pages import Page

PDF = (Path(__file__).parent.parent / "samples" / "s-de-01" / "original.pdf").read_bytes()
pytestmark = pytest.mark.usefixtures("clean")


def letter(conn, text, *, sender="Muster GmbH", type="invoice", title="", arrival=None, content=None):
    id = store.add_document(conn, [store.Upload(content or PDF + text.encode())], language="de", title=title, arrival_date=arrival)["id"]
    result = {"reader": {"id": "m", "name": "m", "version": "1", "local": True}, "pipeline": "14", "prompt": "1", "read_at": "2026-12-19T10:00:00",
              "steps": [], "error": None, "type": type, "deadlines": [],
              "facts": [{"id": 0, "kind": "sender", "value": sender, "page": 1, "source_text": sender, "certain": True, "found_by": "model"}]}
    store.save_reading(conn, id, result, [Page(1, "page-1.jpg", 100, 100, [{"text": text, "confidence": 1, "box": [0, 0, 1, 1]}], "file")])
    return id


@pytest.fixture
def home(db, admin_url):
    id, _ = household(admin_url, "home", "home")
    with db.household(id) as conn:
        ids = {
            "power": letter(conn, "Jahresabrechnung Strom 2026. Bitte zahlen Sie 312,40 EUR bis zum 15.01.2027.", sender="Stadtwerke Musterstadt", arrival="2026-12-01"),
            "tax": letter(conn, "Einkommensteuerbescheid für 2025. Einspruch innerhalb eines Monats.", sender="Finanzamt Neuss", type="tax_notice", arrival="2026-06-03"),
            "arabic": letter(conn, "فاتورة الكهرباء لشهر نوفمبر", sender="مكتب المثال", title="Translation office", arrival="2026-11-20"),
            "percent": letter(conn, "Zinsen 5% auf den Betrag", sender="Bank", arrival="2026-10-01"),
        }
    return id, ids


def found(db, home, words="", **filters):
    with db.household(home[0]) as conn:
        return [r["id"] for r in store.search(conn, words, "m", **filters)]


def test_a_part_of_a_word_finds_the_letter_and_shows_where(db, home):
    with db.household(home[0]) as conn:
        [hit] = store.search(conn, "strom", "m")
    assert hit["id"] == home[1]["power"] and hit["sender"] == "Stadtwerke Musterstadt"
    assert hit["passage"]["page"] == 1 and "Strom" in hit["passage"]["text"]


def test_every_word_must_stand_in_the_letter(db, home):
    assert found(db, home, "Einspruch Monats") == [home[1]["tax"]]
    assert found(db, home, "Einspruch Strom") == []


def test_senders_names_and_arabic_are_found(db, home):
    assert found(db, home, "neuss") == [home[1]["tax"]]
    assert found(db, home, "translation") == [home[1]["arabic"]]
    assert found(db, home, "الكهرباء") == [home[1]["arabic"]]


def test_filters_by_kind_and_date_newest_first(db, home):
    assert found(db, home, type="tax_notice") == [home[1]["tax"]]
    assert found(db, home, start="2026-10-01", end="2026-11-30") == [home[1]["arabic"], home[1]["percent"]]


def test_signs_are_words_not_wildcards(db, home):
    assert found(db, home, "5%") == [home[1]["percent"]]
    assert found(db, home, "%%") == []
    assert found(db, home, "") == [] and found(db, home, "a") == []  # nothing, rather than everything


def test_another_households_letters_are_never_found(db, admin_url, home):
    other, _ = household(admin_url, "other", "other")
    with db.household(other) as conn:
        letter(conn, "Jahresabrechnung Strom bei den Nachbarn", content=PDF + b"neighbours")
    assert found(db, home, "Nachbarn") == []
    assert found(db, home, "Strom") == [home[1]["power"]]
