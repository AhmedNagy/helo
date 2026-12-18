"""Answers go back to their questions by position. Every form is invented."""

import pytest
from PIL import Image, ImageDraw

from helo.reading.deep import _against_the_form
from helo.reading.extract import ANSWER_NOTE, _form
from helo.reading.forms import put_back
from helo.reading.pages import _one_reading
from helo.reading.rows import UNREAD, empty_cells, gaps, given, in_order, join_rows, under_headings

H = 0.012


def line(text, x, y, width=None):
    """A piece of text whose words stand where they would on a page."""
    out, at, step = [], x, (width or len(text) * 0.008) / max(1, len(text))
    for word in text.split():
        out.append({"text": word, "box": [at, y, len(word) * step, H]})
        at += (len(word) + 1) * step
    return {"text": text, "confidence": 1.0, "box": [x, y, at - step - x, H], "words": out}


def texts(lines):
    return [l["text"] for l in lines]


def read(lines, signs=(), recognised=False):
    rows = join_rows(lines)
    return texts(put_back(rows if recognised else empty_cells(rows), list(signs), [], recognised))


def test_answers_stored_after_all_questions():
    questions = ["Die Meldung erfolgte schriftlich:", "Anzeige wurde erstattet:", "Eine Reparatur wurde vorgenommen:"]
    answers = ["ja", "unbekannt", "nein"]
    stored = [line(q, 0.1, 0.1 + i * 0.03) for i, q in enumerate(questions)] + [line(a, 0.9, 0.1 + i * 0.03) for i, a in enumerate(answers)]
    assert read(stored) == [f"{q} {a}" for q, a in zip(questions, answers)]


def test_a_question_without_an_answer_stays_empty():
    """The next answer must not move up."""
    stored = [line("Verlängert bis:", 0.1, 0.1), line("Verlängerung schriftlich:", 0.1, 0.13), line("nein", 0.9, 0.13)]
    assert read(stored) == ["Verlängert bis:", "Verlängerung schriftlich: nein"]


def test_two_dates_fill_two_gaps():
    question = line("Geliehen am:", 0.1, 0.1)
    question["words"] += line("zum:", 0.6, 0.1)["words"]
    question |= {"text": "Geliehen am: zum:", "box": [0.1, 0.1, 0.54, H]}
    entries = line("03.08.2026", 0.25, 0.1)
    entries["words"] += line("21.08.2026", 0.65, 0.1)["words"]
    entries |= {"text": "03.08.2026 21.08.2026", "box": [0.25, 0.1, 0.48, H]}
    assert read([question, entries]) == ["Geliehen am: 03.08.2026 zum: 21.08.2026"]


def test_questions_without_a_colon_and_answers_between_two_lines():
    assert read([line("Es wurden Zeugen genannt", 0.1, 0.1), line("ja", 0.9, 0.1)]) == ["Es wurden Zeugen genannt ja"]
    two = [line("Hat sie noch Fragen zur", 0.1, 0.1), line("Zahlung der Kosten:", 0.1, 0.114), line("nein", 0.9, 0.107)]
    assert read(two) == ["Hat sie noch Fragen zur", "Zahlung der Kosten: nein"]


def test_arabic_answers_stand_on_the_left():
    question = {"text": "هل يوجد عمل آخر:", "confidence": 1.0, "box": [0.6, 0.1, 0.3, H],
                "words": [{"text": t, "box": [0.84 - i * 0.08, 0.1, 0.06, H]} for i, t in enumerate(["هل", "يوجد", "عمل", "آخر:"])]}
    assert read([question, line("لا", 0.1, 0.1)]) == ["هل يوجد عمل آخر: لا"]


def test_a_letter_with_a_contact_column_stays_as_it_is():
    left = ["vielen Dank für Ihren Antrag vom 02.11.2026.", "Es fehlen noch Unterlagen:", "Mietvertrag und Abrechnungen."]
    right = ["Frau Muster", "Zimmer 12", "Mo bis Fr"]
    stored = [line(t, 0.1, 0.1 + i * 0.018) for i, t in enumerate(left)] + [line(t, 0.55, 0.1 + i * 0.018) for i, t in enumerate(right)]
    assert read(stored) == left + right


def test_crosses_below_headings():
    head = line("ja", 0.7, 0.1) | {"text": "ja nein"}
    head["words"] += line("nein", 0.85, 0.1)["words"]
    head["box"] = [0.7, 0.1, 0.18, H]
    rows = [line("Wohngeld beantragt?", 0.1, 0.13), line("X", 0.705, 0.13), line("Weitere Arbeit?", 0.1, 0.16), line("X", 0.86, 0.16)]
    assert read([head, *rows]) == ["ja nein", "Wohngeld beantragt? ☒ ja", "Weitere Arbeit? ☒ nein"]


def test_boxes_below_a_heading_that_was_only_half_recognised():
    def box(sign, x):
        return {"text": sign, "box": [x, 0.13, 0.012, H], "sign": True}
    row = line("Wohngeld beantragt?", 0.1, 0.13)
    row["words"] += [box("☒", 0.705), box("☐", 0.86)]
    out = under_headings([line("nein", 0.85, 0.1), row])[1]["words"]
    assert " ".join(w["text"] for w in out).endswith(f"☒ {UNREAD} ☐ nein")


def test_late_lines_return_but_footers_stay():
    body = [line("Erster Satz des Briefes", 0.1, 0.1), line("Dritter Satz des Briefes", 0.1, 0.14)]
    assert texts(in_order([*body, line("Zweiter Satz des Briefes", 0.1, 0.12)])) == [body[0]["text"], "Zweiter Satz des Briefes", body[1]["text"]]
    footer = line("Seite 1 von 2 des Briefes", 0.1, 0.95)
    assert texts(in_order([footer, *body])) == texts([footer, *body])


def test_an_empty_cell_is_shown():
    def row(y, *cells):
        words = [w for text, x in cells for w in line(text, x, y)["words"]]
        return {"text": " ".join(t for t, _ in cells), "confidence": 1.0, "box": [cells[0][1], y, 0.7, H], "words": words}
    heads = row(0.1, ("Familienname", 0.1), ("Geburtsname", 0.4), ("Pflegegrad", 0.7))
    assert read([heads, row(0.12, ("Beispiel", 0.1), ("3", 0.7))]) == ["Familienname Geburtsname Pflegegrad", "Familienname: Beispiel Geburtsname: – Pflegegrad: 3"]


@pytest.mark.parametrize("written", [True, False])
def test_something_written_that_was_not_recognised(written):
    image = Image.new("RGB", (1500, 2100), "white")
    if written:
        ImageDraw.Draw(image).text((1350, 210), "ja", fill="black", font_size=28)
    question = line("Wurde sie informiert:", 0.1, 0.1)
    found = gaps([question, line("Eine lange Zeile bis zum Rand der Seite", 0.1, 0.3, 0.85)], [], image)
    assert len(found) == written
    if written:
        x1, y1, x2, y2 = found[0][1]
        assert x1 < 1350 and x2 > 1370 and y1 < 215 and y2 > 235


def test_what_a_line_answers():
    assert given("Eine Reparatur wurde vorgenommen: nein") == ["no"]
    assert given("Besichtigung vereinbart: nein ab: 01.10.2026") == ["no"]
    assert given("Anzeige erstattet: unbekannt") == ["open"]
    assert given("Datum der Besichtigung:") == ["empty"]
    assert given(f"Kinder: {UNREAD}") == ["unread"]
    assert given("Wohngeld wurde beantragt ja") == ["yes"]
    for sentence in ("Wurde Ersatz angeboten? ☒ Ja ☐ Nein", "Für diesen Monat haben wir keine", "We have no", "Sehr geehrte Frau Beispiel,"):
        assert given(sentence) == []


def test_a_sentence_against_the_form_is_marked():
    no, yes, unknown = "Regen war der Anlass: nein", "Regen war der Anlass: ja", "Anzeige erstattet: unbekannt"
    assert _against_the_form("The rain was the reason.", [no])
    assert not _against_the_form("The rain was not the reason.", [no])
    assert _against_the_form("The form asks whether the rain was the reason. The answer is no.", [yes])
    assert not _against_the_form("The rain was the reason.", [yes])
    assert _against_the_form("The rain was not the reason.", [yes])
    assert not _against_the_form("The rain was the reason. A note says what must not be left out.", [yes, "Hinweis: ..."])
    assert not _against_the_form("It was not paid out.", ["Wurde nicht ausgezahlt: ja"])
    assert _against_the_form("She reported it to the police.", [unknown])
    assert not _against_the_form("It is not known whether she reported it to the police.", [unknown])
    assert _against_the_form("She has two children.", [f"Kinder: {UNREAD}"])


def test_the_model_is_told_how_answers_stand():
    assert ANSWER_NOTE in _form("[1] Schriftlich: ja\n[2] Anzeige erstattet: unbekannt")
    assert ANSWER_NOTE in _form("[1] Schriftlich:\n[2] nein\n[3] ja")
    assert not _form("Sehr geehrte Frau Beispiel,\nvielen Dank für Ihr Schreiben.")


def test_a_word_reported_twice_counts_once():
    def found(text, x, confidence=1.0, y=0.48):
        return {"text": text, "confidence": confidence, "box": [x, y, 0.2, 0.04]}
    assert _one_reading([found("ni", 0.4), found("Ja", 0.41, 0.5)]) == "ja"
    assert _one_reading([found("ja", 0.5), found("ni", 0.2, y=0.55)]) == "ja"  # the tip of a note in the next line made "ni ja" of it
    assert _one_reading([found("postalisch", 0.6), found("nicht", 0.3)]) == "nicht postalisch"
    assert _one_reading([found("•", 0.4), found("xy", 0.4, 0.1)]) == ""
