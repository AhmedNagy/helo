"""The detailed explanation, with a pretend model. All letters are invented."""

from datetime import date

import pytest

from helo.reading.check import check
from helo.reading.deep import explain_in_detail, without_echo, written
from helo.reading.extract import breaks_off, finished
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
        if "answers" in schema["properties"]:
            return {"answers": []}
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


def test_german_dates_and_numbers_are_written_the_english_way():
    assert written("Valid until 01.08.2031, from 5. February 2027, costs 1.860,00 €.", "en") == "Valid until 1 August 2031, from 5 February 2027, costs 1,860.00 €."
    assert written("Version 99.99.2031 and 1.2.3", "en") == "Version 99.99.2031 and 1.2.3"
    assert written("Gültig bis 01.08.2031", "de") == "Gültig bis 01.08.2031"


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
    assert [p["text"] for s in out["sections"] for p in s["points"]] == ["The bicycle was damaged in a fall on 17 September 2026."]


def test_numbers_are_written_as_in_the_language_of_the_explanation():
    assert written("[7] It was 1.860,00 € and 14,20 ct, from 01.04.2021, see 1.2.3.", "en") == "It was 1,860.00 € and 14.20 ct, from 1 April 2021, see 1.2.3."
    assert written("1,860.00 EUR on pages 3,4", "en") == "1,860.00 EUR on pages 3,4" and written("1.860,00 €", "de") == "1.860,00 €"


def test_a_year_may_stand_elsewhere_in_the_letter():
    assert doubts(run(("In 2026 the repair was 1,860.00 EUR.", [7]))) == [[]]


def test_a_refused_point_shows_up_as_not_explained():
    out = run(("The bicycle was damaged in a fall on 17.09.2026.", [5]), ("You should object to this.", [3]))
    assert "Wie entstand der Schaden am Rad?" in [m["text"] for m in out["missed"]]


def test_words_of_another_language_are_marked():
    out = run(("تضررت الدراجة بسبب سقوط (Sturz) بتاريخ 17.09.2026.", [5]), ("الشركة located in المدينة وقد تضررت الدراجة بسقوط بتاريخ 17.09.2026.", [5]), language="ar")
    assert [bool(d) for d in doubts(out)] == [False, True]


def test_usual_questions_point_to_the_letter_and_gaps_are_shown():
    out = run(("The bicycle was damaged in a fall on 17.09.2026.", [5]))
    assert out["kind"] == "Any letter" and {q["state"] for q in out["questions"]} == {"not_found"}

    class Finds(Pretend):
        def ask(self, instructions, prompt, schema, max_tokens):
            if "answers" in schema["properties"]:
                return {"answers": [{"question": 2, "numbers": [1]}] if "Numbered notes" in prompt else [{"question": 1, "numbers": [3]}]}
            return super().ask(instructions, prompt, schema, max_tokens)

    out = explain_in_detail(Finds("pretend", "Pretend", "1", True, 24_000), pages(), check(RAW, pages(), date(2026, 12, 7), None), "en")
    a, b = out["questions"][:2]
    assert a["quotes"][0]["source_text"] == "Wie entstand der Schaden am Rad?" and a["quotes"][0]["page"] == 1 and b["points"] == [0] and "quotes" not in b


def test_it_goes_on_where_the_model_stopped_and_marks_answers_against_the_form():
    """A model stopped after eight topics of a long form, and nobody was told."""
    form = ["Beispiel Handel GmbH", "Musterstadt, 03.12.2026"] + [f"Frage {w} trifft zu: {a}" for w, a in zip("ABCDEF", ["ja", "nein", "ja", "nein", "unbekannt", "nein"])]
    asked = []

    class Stops(Reader):
        def ask(self, instructions, prompt, schema, max_tokens):
            if "sections" not in schema["properties"]:
                return {"answers": [], "overview": ""}
            asked.append(prompt)
            if len(asked) == 1:
                return {"sections": [{"title": "Start", "points": [{"text": "Question A applies.", "lines": [3]}, {"text": "Question B applies.", "lines": [4]}]}]}
            return {"sections": [{"title": "End", "points": [{"text": "Question C applies, D does not.", "lines": [5, 6]}, {"text": "Question E applies.", "lines": [7]}]}]}

    text = pages("\n".join(form))
    out = explain_in_detail(Stops("pretend", "Pretend", "1", True, 24_000), text, check(RAW, text, date(2026, 12, 7), None), "en")
    assert len(asked) == 3 and "Frage A" not in asked[1] and "[5] Frage C" in asked[1] and "Frage E" not in asked[2] and "[8] Frage F" in asked[2]
    assert [bool(d) for d in doubts(out)] == [False, True, False, True]  # B is "nein", E is "unbekannt"
    assert [m["text"] for m in out["missed"]][-1] == "Frage F trifft zu: nein"


def test_yes_and_no_are_not_repeated_behind_a_finished_sentence():
    assert without_echo("The contract was not extended: nein. The date was left blank.") == "The contract was not extended. The date was left blank."
    assert without_echo("The report was made in writing: ja (yes).") == "The report was made in writing."
    for needed in ("Whether the contract was extended: nein (no).", "Contract extended: no.", "The form asks if it was not in writing: yes.", "It was not in writing: ja."):
        assert without_echo(needed) == needed


def test_a_sentence_that_breaks_off_is_asked_again_and_marked():
    """A quotation mark ends the model's text, so 'answered with "ja"' arrived as 'answered with'."""
    assert breaks_off("The question about the repair was answered with") and not breaks_off("It was answered with yes.")
    assert finished("The company writes. The question was answered with") == "The company writes."
    calls = []

    class Breaks(Pretend):
        def ask(self, instructions, prompt, schema, max_tokens):
            assert "answers" in schema["properties"] or "double quotation marks" in instructions
            if "sections" in schema["properties"]:
                calls.append(prompt)
                if len(calls) == 1 or self.version == "never":
                    return {"sections": [{"title": "Pay", "points": [{"text": "Whether the repair was paid was answered with", "lines": [6]}]}]}
            return super().ask(instructions, prompt, schema, max_tokens)

    POINTS[:] = [("The repair was paid.", [6])]
    for version, text, marked in (("1", "The repair was paid.", False), ("never", "Whether the repair was paid was answered with", True)):
        calls.clear()
        out = explain_in_detail(Breaks("pretend", "Pretend", version, True, 24_000), pages(), check(RAW, pages(), date(2026, 12, 7), None), "en")
        assert out["sections"][0]["points"][0]["text"] == text and bool(doubts(out)[0]) == marked and "finish every sentence" in calls[1]
