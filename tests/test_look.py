"""The second look at the picture, with a pretend model. All letters are invented."""

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pytest

from helo.reading import look as look_module
from helo.reading.check import check
from helo.reading.look import second_look
from helo.reading.models import Reader, ReaderError
from helo.reading.pages import Page

INVOICE = "شركة المثال للتجارة\nتاريخ الفاتورة: ١/٣/٢٠٢٦\nتاريخ الاستحقاق: ١٥/٣/٢٠٢٦\nالمبلغ المستحق  ١٣٬١١١٫٠٠ ر.س\nيرجى دفع المبلغ المستحق في موعده وشكرا لتعاملكم معنا"
RAW = {"type": "invoice", "sender": "شركة المثال للتجارة", "recipient": "", "printed_date": "١/٣/٢٠٢٦", "request": "",
       "amounts": [{"kind": "payment_due", "amount": "١٣٬١١١٫٠٠ ر.س", "source_text": "المبلغ المستحق  ١٣٬١١١٫٠٠ ر.س"}],
       "deadlines": [{"action": "pay", "when": "١٥/٣/٢٠٢٦", "source_text": "تاريخ الاستحقاق: ١٥/٣/٢٠٢٦"}]}
FORM = "Beispiel Handel GmbH\nMusterstadt, 03.12.2026\nWie entstand der Schaden am Rad?\n☐ Zusammenstoß\n☒ Sturz\nWurde eine Reparatur bezahlt? ☒ Ja ☐ Nein\nGab es Zeugen? X Ja ☐ Nein\nWurde fotografiert? ☒? Ja ☐ Nein"
PLAIN = {"type": "other", "sender": "Beispiel Handel GmbH", "recipient": "", "printed_date": "03.12.2026", "amounts": [], "deadlines": [], "request": ""}


@dataclass(frozen=True)
class Eyes(Reader):
    answers: tuple = ()  # (words in the task, answer)
    asked: list = None

    def look(self, instructions, prompt, picture, schema, max_tokens):
        self.asked.append(prompt)
        tasks = prompt.split("\n")[1:] if "This page is a form" in prompt else CUT[-1]
        return {"answers": [{"number": i, "answer": next((a for w, a in self.answers if w in t), "unclear")} for i, t in enumerate(tasks, 1)]}


CUT: list[list[str]] = []


@pytest.fixture(autouse=True)
def strips(monkeypatch):
    """The pretend model is told which lines it sees, because there is no picture."""
    class Sheet:
        def save(self, path): ...

    monkeypatch.setattr(look_module, "_cut_out", lambda picture, boxes: CUT.append([LINES[round(b[1] * 50)] for b in boxes]) or Sheet())


LINES: list[str] = []


def read(text, raw, *answers, text_from="image", sees=True, arrived=date(2026, 12, 7)):
    LINES[:] = text.split("\n")
    pages = [Page(1, "p.jpg", 100, 100, [{"text": t, "confidence": 1.0, "box": [0.1, i / 50, 0.8, 0.02]} for i, t in enumerate(LINES)], text_from)]
    eyes = Eyes("eyes", "Eyes", "1", True, 24_000, sees=sees, answers=answers, asked=[])
    look = second_look(eyes, pages, Path("."), check(raw, pages, arrived, None))
    return check(raw, pages, arrived, None, look), eyes.asked


def invoice(*answers, **more):
    return read(INVOICE, RAW, *answers, arrived=date(2026, 3, 3), **more)


def test_the_same_digits_twice_are_certain():
    out, asked = invoice(("الاستحقاق:", "تاريخ الاستحقاق: ١٥/٣/٢٠٢٦"), ("المستحق", "المبلغ المستحق 13,111.00 ر.س"), ("الفاتورة", "تاريخ الفاتورة: ١/٣/٢٠٢٦"))
    assert [(d["date"], d["certain"]) for d in out["deadlines"]] == [("2026-03-15", True)] and not out["needs_confirmation"]
    assert "١٥/٣" not in asked[0] and "15/3" not in asked[0]  # the model is not told what Helo read


def test_two_different_dates_give_the_earlier_one_and_a_question():
    out, _ = invoice(("الاستحقاق:", "تاريخ الاستحقاق: ١٢/٣/٢٠٢٦"))
    assert [(d["date"], d["certain"]) for d in out["deadlines"]] == [("2026-03-12", False)]
    later, _ = invoice(("الاستحقاق:", "تاريخ الاستحقاق: ١٨/٣/٢٠٢٦"))
    assert [(d["date"], d["certain"]) for d in later["deadlines"]] == [("2026-03-15", False)]
    assert any("١٨/٣/٢٠٢٦" in r for f in later["facts"] for r in f["reasons"])


def test_a_line_nobody_could_read_twice_stays_in_doubt():
    out, _ = invoice()
    assert not out["deadlines"][0]["certain"] and any("often misread" in r for f in out["facts"] for r in f["reasons"])


def test_a_due_date_only_the_second_look_can_read_is_shown_but_not_certain():
    text = INVOICE.replace("١٥/٣/٢٠٢٦", "١٥/ ٢٠٢٦٣٣")
    out, _ = read(text, RAW | {"deadlines": []}, ("الاستحقاق:", "تاريخ الاستحقاق: ١٥/٣/٢٠٢٦"), arrived=date(2026, 3, 3))
    assert [(d["date"], d["certain"]) for d in out["deadlines"]] == [("2026-03-15", False)]


def choices(out):
    return {(f["detail"].split("?")[0], f["value"]): (f["certain"], f["twice"], " ".join(f["reasons"])) for f in out["facts"] if f["kind"] == "choice"}


def test_ticks_are_compared():
    agree = read(FORM, PLAIN, ("fotografiert", "Ja"), ("Zeugen", "Ja"), ("Reparatur", "Ja"), ("Schaden am Rad", "Sturz"))[0]
    found = choices(agree)
    assert found["Wie entstand der Schaden am Rad", "Sturz"][:2] == (True, True) and found["Wurde eine Reparatur bezahlt", "Ja"][:2] == (True, True)
    assert "sees “Ja” ticked" in found["Gab es Zeugen", None][2] and not found["Gab es Zeugen", None][0]
    assert "sees a tick" in found["Wurde fotografiert", "Ja"][2] and not found["Wurde fotografiert", "Ja"][0]  # one clear reading is not two

    differ = choices(read(FORM, PLAIN, ("Reparatur", "Nein"), ("Schaden am Rad", "Zusammenstoß"))[0])
    assert not differ["Wie entstand der Schaden am Rad", "Sturz"][0] and "sees a tick" in differ["Wie entstand der Schaden am Rad", "Zusammenstoß"][2]
    assert "does not" in differ["Wurde eine Reparatur bezahlt", "Ja"][2]


def test_no_second_look_for_exact_text_or_a_model_that_cannot_see():
    assert invoice(text_from="file")[1] == [] and invoice(sees=False)[1] == []


def test_a_failed_look_changes_nothing():
    class Blind(Eyes):
        def look(self, *a):
            raise ReaderError("No.")
    pages = [Page(1, "p.jpg", 100, 100, [{"text": t, "confidence": 1.0, "box": [0.1, i / 50, 0.8, 0.02]} for i, t in enumerate(INVOICE.split("\n"))], "image")]
    first = check(RAW, pages, date(2026, 3, 3), None)
    look = second_look(Blind("b", "B", "1", True, 9, sees=True), pages, Path("."), first)
    assert look.failed == [1] and check(RAW, pages, date(2026, 3, 3), None, look) == first


def test_one_difference_on_a_page_puts_all_its_arabic_digits_in_doubt():
    """Persian digits: both readings made the same mistake in the due date, but not in the total."""
    out, _ = invoice(("الاستحقاق:", "تاريخ الاستحقاق: 15/3/2026"), ("المستحق", "المبلغ المستحق 16,111.00 ر.س"), ("الفاتورة", "تاريخ الفاتورة: 1/3/2026"))
    assert [(d["date"], d["certain"]) for d in out["deadlines"]] == [("2026-03-15", False)]


def test_lines_are_cut_out_and_enlarged(tmp_path, monkeypatch):
    from PIL import Image

    monkeypatch.undo()
    Image.new("RGB", (800, 1100), "white").save(tmp_path / "p.jpg")
    sheet = look_module._cut_out(tmp_path / "p.jpg", [[0.1, 0.1, 0.3, 0.02], [0.0, 0.97, 1.0, 0.03]])
    assert sheet.width <= 1600 and sheet.height > 120


def test_two_options_read_as_one_are_told_apart():
    form = "Beispiel Handel GmbH\nMusterstadt, 03.12.2026\nWurde eine Reparatur bezahlt? ☒ Ja • Nein\nGab es Zeugen? ☒ Ja E Nein"
    found = choices(read(form, PLAIN, ("Reparatur", "Ja"))[0])
    assert found["Wurde eine Reparatur bezahlt", "Ja"][:2] == (True, True)
    assert not found["Gab es Zeugen", "Ja E Nein"][0]


def test_an_overlooked_tick_is_no_contradiction():
    found = choices(read(FORM, PLAIN, ("Reparatur", "all boxes empty"))[0])
    assert found["Wurde eine Reparatur bezahlt", "Ja"][:2] == (True, False)


def test_the_same_strip_copied_for_every_number_is_no_second_reading():
    """Qwen once answered "number: 1 text: Berlin, 01.08.2026" for each strip, and Helo took it for a contradiction."""
    from helo.reading.look import _ECHO, _of_another_line
    own, others = "Bitte überweisen Sie 315,64 EUR", ["Berlin, 01.08.2026"]
    said = _ECHO.sub("", "number: 1 text: Berlin, 01.08.2026")
    assert said == "Berlin, 01.08.2026" and _of_another_line(said, own, others)
    assert not _of_another_line("Bitte überweisen Sie 375,64 EUR", own, others)  # a different digit is a real contradiction
    assert not _of_another_line("01.09.2026", own, others) and not _of_another_line("something else", own, others)
