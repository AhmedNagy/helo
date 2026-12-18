"""Pages are prepared once and completely, even when two parts of Helo ask for them at the same moment."""

import threading
import time

import pytest

from helo.reading import pages as module
from helo.reading.pages import Page, UnreadableFile, load_pages


def test_two_requests_at_once_prepare_the_pages_once(tmp_path, monkeypatch):
    """Both used to write the same picture. Text recognition could see half of it and lose a deadline without a word."""
    begun = []

    def slow(files, folder):
        begun.append(folder)
        (folder / "page-1.jpg").write_bytes(b"half")
        time.sleep(0.15)
        (folder / "page-1.jpg").write_bytes(b"half and half")
        return [Page(1, "page-1.jpg", 10, 10, [{"text": "Termin: 15.09.2026", "confidence": 1.0, "box": [0, 0, 1, 1]}])]

    monkeypatch.setattr(module, "_read_pages", slow)
    out = []
    threads = [threading.Thread(target=lambda: out.append(load_pages([], tmp_path / "x"))) for _ in range(4)]
    [t.start() for t in threads]
    time.sleep(0.05)
    assert not (tmp_path / "x" / "page-1.jpg").exists()  # nobody sees an unfinished picture
    [t.join() for t in threads]
    assert len(begun) == 1 and len(out) == 4 and all(p[0].text == "Termin: 15.09.2026" for p in out)
    assert (tmp_path / "x" / "page-1.jpg").read_bytes() == b"half and half"
    assert not [f for f in (tmp_path / "x").iterdir() if f.is_dir()]


def test_a_failure_leaves_nothing_that_looks_complete(tmp_path, monkeypatch):
    def broken(files, folder):
        (folder / "page-1.jpg").write_bytes(b"x")
        raise UnreadableFile("broken")

    monkeypatch.setattr(module, "_read_pages", broken)
    for _ in range(2):  # and the next request may try again
        with pytest.raises(UnreadableFile):
            load_pages([], tmp_path / "x")
    assert not list((tmp_path / "x").glob("page*"))


def line(text, x, y, w=0.1, h=0.01):
    return {"text": text, "confidence": 1.0, "box": [x, y, w, h]}


def test_an_amount_goes_back_beside_its_label():
    joined = module.join_amounts([line("Noch zu zahlen", 0.1, 0.5), line("312,40 €", 0.8, 0.5)])
    assert [l["text"] for l in joined] == ["Noch zu zahlen  312,40 €"]


def test_a_date_goes_back_beside_a_label_in_a_table():
    joined = module.join_amounts([line("Schulbedarf § 28 Abs.3 SGB II", 0.1, 0.5), line("01.06.2010", 0.8, 0.5)])
    assert [l["text"] for l in joined] == ["Schulbedarf § 28 Abs.3 SGB II  01.06.2010"]


def test_the_date_of_the_letter_stays_apart_from_a_sentence_beside_it():
    """Seen in a public notice: joined, the letter's date seemed to belong to the body, and Helo found no date of the letter."""
    sentence = line("2. Sie müssen die Gaststätte am gleichen Tag schließen, an dem Ihnen dieser", 0.15, 0.56, w=0.58)
    joined = module.join_amounts([sentence, line("19.12.2012", 0.755, 0.564, w=0.08)])
    assert [l["text"] for l in joined] == [sentence["text"], "19.12.2012"]


def test_a_poor_photo_is_named_with_its_page():
    from helo.reading.pages import Page, photo_problem, poor_photo

    clear = Page(1, "page-1.jpg", 100, 100, [{"text": "Sehr geehrte Frau Beispiel, bitte zahlen Sie bis zum 21.12.2026.", "confidence": 0.9, "box": [0, 0, 1, 1]}])
    blurred = Page(2, "page-2.jpg", 100, 100, [{"text": "Sehr geehrte Frau Beispiel, bitte zahlen Sie bis zum 21.12.2026.", "confidence": 0.3, "box": [0, 0, 1, 1]}])
    empty = Page(3, "page-3.jpg", 100, 100, [{"text": "Seite 3", "confidence": 0.9, "box": [0, 0, 1, 1]}])
    printed = Page(1, "page-1.jpg", 100, 100, [], text_from="file")  # a PDF with text is never a poor photo
    assert poor_photo([clear, printed]) is None and photo_problem([clear]) is None
    assert poor_photo([clear, blurred, empty]) == {"page": 2, "kind": "unclear"}
    assert poor_photo([empty]) == {"page": 3, "kind": "empty"}
    assert photo_problem([empty]) == "Almost no text could be read on page 3. A new photo may help."
