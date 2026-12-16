"""The detailed explanation, with a pretend model. All letters are invented."""

from datetime import date

import pytest

from helo.reading.check import check
from helo.reading.deep import explain_in_detail
from helo.reading.models import Reader, ReaderError
from helo.reading.pages import Page

FORM = """Beispiel Handel GmbH
Musterstadt, 03.12.2026
Wie entstand der Schaden am Rad?
☐ Zusammenstoß mit einem Auto
☒ Sturz vom 17.09.2026
Wurde eine Reparatur bezahlt? ☒ Ja ☐ Nein
Wert der Reparatur: 1.860,00 €
Wurde Ersatz angeboten? ☐ Ja ☒ Nein
November 2026 1.240,00 €"""


def pages(text=FORM):
    return [Page(1, "p", 100, 100, [{"text": t, "confidence": 1.0, "box": [0.1, i / 50, 0.8, 0.02]} for i, t in enumerate(text.split("\n"))], "file")]


RAW = {"type": "other", "sender": "Beispiel Handel GmbH", "recipient": "", "printed_date": "03.12.2026", "amounts": [], "deadlines": [], "request": ""}


class Pretend(Reader):
    def ask(self, instructions, prompt, schema, max_tokens):
        if "overview" in schema["properties"]:
            NOTES.append(prompt)
            return {"overview": "The insurer confirms that the bicycle was damaged in a fall on 17.09.2026."}
        assert "[5] ☒ Sturz" in prompt and "☐ before those of an empty box" in instructions
        return {"sections": [{"title": "The damage", "points": [{"text": t, "lines": l} for t, l in POINTS]}]}


NOTES: list[str] = []
POINTS: list[tuple[str, list[int]]] = []


def run(*points, language="en"):
    NOTES.clear()
    POINTS[:] = points
    reader = Pretend("pretend", "Pretend", "1", True, 24_000)
    return explain_in_detail(reader, pages(), check(RAW, pages(), date(2026, 12, 7), None), language)


def doubts(out):
    return [p["doubts"] for s in out["sections"] for p in s["points"]]


def test_every_point_keeps_its_place_in_the_letter():
    out = run(("The bicycle was damaged in a fall (Sturz) of 17.09.2026.", [5]))
    point = out["sections"][0]["points"][0]
    assert point["page"] == 1 and point["boxes"] == [[0.1, 4 / 50, 0.8, 0.02]] and "Sturz" in point["source_text"] and not point["doubts"]


def test_wrong_numbers_unticked_boxes_and_missing_places_are_marked():
    out = run(("The repair was 1,860.00 EUR.", [7]), ("The repair was 1,240.00 EUR.", [7]), ("The total was 3,100.00 EUR.", [7, 9]),
              ("A car hit the bicycle.", [4]), ("A collision with a car is not ticked.", [4]), ("The company is friendly to everyone.", [99]))
    a, b, c, d, e, f = doubts(out)
    assert a == [] and "does not stand there" in b[0] and "not in the letter" in c[0] and "not ticked" in d[0] and e == [] and "could not find" in f[0]
    assert "3,100" not in NOTES[0] and "car hit the bicycle" not in NOTES[0]  # doubtful points do not reach the overview


def test_what_the_explanation_leaves_out_is_listed():
    out = run(("The repair was 1,860.00 EUR.", [7]))
    missed = [m["text"] for m in out["missed"]]
    assert "November 2026 1.240,00 €" in missed and "☒ Sturz vom 17.09.2026" in missed and "Wurde Ersatz angeboten? ☐ Ja ☒ Nein" in missed
    assert not any("1.860,00" in m or "mit einem Auto" in m for m in missed)


def test_advice_and_all_clear_are_left_out():
    out = run(("You should object to this certificate.", [5]), ("No action is needed from you.", [5]), ("The bicycle was damaged in a fall on 17.09.2026.", [5]))
    assert len(doubts(out)) == 1


def test_deadlines_come_from_code_and_an_empty_answer_is_an_error():
    assert "does not mean that nothing is due" in run(("The bicycle was damaged in a fall on 17.09.2026.", [5]))["deadlines"][0]
    with pytest.raises(ReaderError):
        run()


def test_a_copied_line_is_no_explanation():
    out = run(("[5] ☒ Sturz vom 17.09.2026", [5]), ("[5] The bicycle was damaged in a fall on 17.09.2026.", [5]))
    assert [p["text"] for s in out["sections"] for p in s["points"]] == ["The bicycle was damaged in a fall on 17.09.2026."]


def test_numbers_are_written_as_in_the_language_of_the_explanation():
    from helo.reading.deep import _written

    assert _written("[7] It was 1.860,00 € and 14,20 ct, from 01.04.2021, see 1.2.3.", "en") == "It was 1,860.00 € and 14.20 ct, from 01.04.2021, see 1.2.3."
    assert _written("1,860.00 EUR on pages 3,4", "en") == "1,860.00 EUR on pages 3,4" and _written("1.860,00 €", "de") == "1.860,00 €"


def test_a_year_may_stand_elsewhere_in_the_letter():
    assert doubts(run(("In 2026 the repair was 1,860.00 EUR.", [7]))) == [[]]


def test_a_refused_point_shows_up_as_not_explained():
    out = run(("The bicycle was damaged in a fall on 17.09.2026.", [5]), ("You should object to this.", [3]))
    assert "Wie entstand der Schaden am Rad?" in [m["text"] for m in out["missed"]]


def test_words_of_another_language_are_marked():
    out = run(("تضررت الدراجة بسبب سقوط (Sturz) بتاريخ 17.09.2026.", [5]), ("الشركة located in المدينة وقد تضررت الدراجة بسقوط بتاريخ 17.09.2026.", [5]), language="ar")
    assert [bool(d) for d in doubts(out)] == [False, True]
