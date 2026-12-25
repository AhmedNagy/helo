"""Arabic pages that PaddleOCR read, copied by a pretend model. All letters are invented."""

from dataclasses import dataclass
from datetime import date

import pytest
from PIL import Image

from helo.reading import arabic, recognition
from helo.reading.arabic import copy_pages, needs_copy
from helo.reading.check import check
from helo.reading.look import second_look
from helo.reading.models import Reader, ReaderError
from helo.reading.pages import Page, load_pages

PADDLE = ["شركة المثال للتجارة", "تاريخ الاستحقاق:", "المبلغ المستحق ر.س", "يرجى دفع المبلغ المستحق في موعده وشكرا لتعاملكم معنا"]
MODEL = ["شركة المثال للتجارة", "تاريخ الاستحقاق: 15/3/2026", "المبلغ المستحق 13,111.00 ر.س", "يرجى دفع المبلغ المستحق في موعده وشكرا لتعاملكم معنا"]
RAW = {"type": "invoice", "sender": "شركة المثال للتجارة", "recipient": "", "printed_date": "", "request": "",
       "amounts": [{"kind": "payment_due", "amount": "13,111.00 ر.س", "source_text": MODEL[2]}],
       "deadlines": [{"action": "pay", "when": "15/3/2026", "source_text": MODEL[1]}]}


@dataclass(frozen=True)
class Eyes(Reader):
    texts: tuple = tuple(MODEL)
    asked: list = None
    broken: bool = False

    def look(self, instructions, prompt, picture, schema, max_tokens):
        self.asked.append(schema["properties"]["answers"]["maxItems"])
        if self.broken:
            raise ReaderError("no")
        return {"answers": [{"number": i, "answer": t} for i, t in enumerate(self.texts, 1)]}


def eyes(**more):
    return Eyes("eyes", "Eyes", "1", True, 24_000, asked=[], **{"sees": True} | more)


@pytest.fixture
def letter(tmp_path, monkeypatch):
    """A page as PaddleOCR reads it: the lines are there, the digits are not."""
    class Paddle:
        id, texts = "paddleocr", PADDLE

        def lines(self, image):
            return [{"text": t, "confidence": 0.9, "box": [0.1, 0.1 + i / 20, 0.8, 0.03], "slope": 0.0, "words": []} for i, t in enumerate(self.texts)]

    engine = Paddle()
    monkeypatch.setattr(recognition, "engine", lambda name=None: engine)
    source = tmp_path / "letter.png"
    Image.new("RGB", (800, 1000), "white").save(source)
    return engine, lambda: load_pages([source], tmp_path / "pages"), tmp_path / "pages"


def test_the_model_copies_the_lines_paddleocr_found_and_every_later_step_sees_them(letter):
    _, load, folder = letter
    reader = eyes()
    assert needs_copy(load(), reader)
    [page] = copy_pages(reader, load(), folder)
    assert [l["text"] for l in page.lines] == MODEL
    assert page.lines[1]["box"] == pytest.approx([0.1, 0.15, 0.8, 0.03])  # the place stays: every fact needs it
    assert [vars(p) for p in load()] == [vars(page)]
    assert not needs_copy(load(), reader) and reader.asked == [4]


def test_no_number_on_a_copied_page_is_certain_even_after_a_second_look(letter):
    _, load, folder = letter
    reader = eyes()
    pages = copy_pages(reader, load(), folder)
    checked = check(RAW, pages, date(2026, 3, 3), None)
    assert second_look(reader, pages, folder, checked) is None  # the same model would only repeat itself
    numbers = [f for f in checked["facts"] if f["kind"] in ("amount", "deadline")]
    assert {f["value"] for f in numbers} >= {"13111.00 SAR", "2026-03-15"}
    assert not any(f["certain"] or f["twice"] for f in numbers)
    assert [(d["date"], d["certain"]) for d in checked["deadlines"]] == [("2026-03-15", False)]


def test_a_failed_copy_keeps_what_was_read_and_is_tried_again(letter):
    _, load, folder = letter
    [page] = copy_pages(eyes(broken=True), load(), folder)
    assert [l["text"] for l in page.lines] == PADDLE and needs_copy(load(), eyes())


def test_an_unclear_line_keeps_what_paddleocr_read(letter):
    _, load, folder = letter
    [page] = copy_pages(eyes(texts=("unclear", *MODEL[1:])), load(), folder)
    assert [l["text"] for l in page.lines] == [PADDLE[0], *MODEL[1:]]


def test_long_pages_are_copied_in_parts(letter):
    engine, load, folder = letter
    engine.texts = [f"{PADDLE[0]} {'ا' * (i + 1)}" for i in range(8)] * 2
    reader = eyes(texts=())
    copy_pages(reader, load(), folder)
    assert reader.asked == [12, 4]


def test_other_pages_and_models_that_cannot_see_change_nothing(letter):
    engine, load, _ = letter
    assert not needs_copy(load(), eyes(sees=False))
    assert not needs_copy([Page(1, "p.jpg", 1, 1)], eyes())  # Latin script, exact text, or read by Apple's


def test_german_and_apples_pages_are_not_kept_for_copying(letter):
    engine, load, _ = letter
    engine.texts = ["Beispiel Handel GmbH", "Bitte zahlen Sie bis zum 15.03.2026"]
    assert load()[0].found is None


def test_apples_arabic_is_never_copied(letter):
    engine, load, _ = letter
    engine.id = "apple"
    assert load()[0].found is None


def test_words_run_from_the_right_in_arabic():
    first, last = arabic._words("المبلغ 150", [0.0, 0.0, 1.0, 0.1])
    assert first["box"][0] > last["box"][0] and first["box"][0] + first["box"][2] == pytest.approx(1)
