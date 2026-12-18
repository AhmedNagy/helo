"""What a letter normally answers, with a pretend model. All letters are invented."""

from helo.reading.extract import TYPES
from helo.reading.models import Reader, ReaderError
from helo.reading.questions import GENERAL, KINDS, TITLES, Kind, Question, find_answers, kind_of

KIND = Kind("Test", (Question("How did the job end?"), Question("How much was paid?", "money"), Question("When did it end?", "date"), Question("Who helps?")))
POINTS = [{"text": "The bicycle was damaged in a fall.", "doubts": []}, {"text": "The repair was 1,860.00 EUR.", "doubts": ["It is doubtful."]},
          {"text": "A repair was paid.", "doubts": []}]
LINES = [(0, "Beispiel Handel GmbH"), (4, "☐ Zusammenstoß mit einem Auto"), (5, "☒ Sturz"), (6, "Ende: 30.11.2026"), (7, "Fragen an Frau Muster")]


class Pretend(Reader):
    def __init__(self, notes, lines=None, max_chars=24_000):
        super().__init__("pretend", "Pretend", "1", True, max_chars)
        self.notes, self.lines, self.prompts = notes, lines or {}, []

    def ask(self, instructions, prompt, schema, max_tokens):
        self.prompts.append(prompt)
        answers = self.notes if "Numbered notes" in prompt else self.lines
        if answers == "broken":
            raise ReaderError("broken")
        return {"answers": [{"question": q, "numbers": n} for q, n in answers.items()]}


def run(*a, **k):
    reader = Pretend(*a, **k)
    return reader, find_answers(reader, KIND, POINTS, LINES, "en", "de")


def test_answers_are_points_first_and_then_lines_of_the_letter():
    reader, out = run({1: [1], 2: [2]}, {3: [7], 4: [8]})
    assert [(a["state"], a["points"], a["lines"]) for a in out] == [("explained", [0], []), ("explained", [1], []), ("in_letter", [], [6]), ("in_letter", [], [7])]
    assert "How did the job end?" not in reader.prompts[1] and "When did it end?" in reader.prompts[1]  # only open questions are looked up


def test_an_answer_without_the_amount_or_date_is_none():
    _, out = run({1: [1], 2: [3], 3: [1]}, {2: [1], 3: [8]})
    assert [a["state"] for a in out] == ["explained", "not_found", "not_found", "not_found"]


def test_invented_numbers_and_wrong_shapes_are_ignored():
    _, out = run({1: [99, 0, -1, True, "1"], 9: [1], 2: None})
    assert {a["state"] for a in out} == {"not_found"}


def test_an_empty_box_is_never_shown_as_an_answer():
    reader, out = run({}, {1: [5]})
    assert "Zusammenstoß mit" not in reader.prompts[1] and "☒ Sturz" in reader.prompts[1] and out[0]["state"] == "not_found"


def test_doubtful_points_come_last():
    _, out = run({1: [2, 1]})
    assert out[0]["points"] == [0, 1]


def test_a_failed_search_is_not_called_not_found():
    _, out = run({1: [1]}, "broken")
    assert [a["state"] for a in out] == ["explained", "not_checked", "not_checked", "not_checked"]


def test_a_long_letter_is_searched_in_parts():
    lines = [(i, f"Zeile {i} " + "x" * 90) for i in range(60)]
    reader = Pretend({}, {4: [60]}, max_chars=4_000)
    out = find_answers(reader, KIND, POINTS, lines, "en", "de")
    assert len(reader.prompts) > 3 and out[3]["lines"] == [59]


def test_kinds():
    assert set(KINDS) | {"information", "other"} == set(TYPES)
    assert kind_of("other", ["Firma", "Arbeitsbescheinigung nach § 312 SGB III"]) is TITLES[0][1]
    assert kind_of("other", ["Firma", "Arbeitsbescheinigung bitte bis Montag schicken."]) is GENERAL
    assert kind_of("other", ["Bitte senden Sie uns die Arbeitsbescheinigung"]) is GENERAL
    assert kind_of("invoice", []) is KINDS["invoice"] and kind_of(None, []) is GENERAL


def test_no_question_asks_for_a_deadline_or_gives_advice():
    for kind in (GENERAL, *KINDS.values(), *(k for _, k in TITLES)):
        assert 4 <= len(kind.questions) <= 12
        for q in kind.questions:
            assert q.needs in ("", "money", "date")
            assert not any(w in q.text.lower() for w in ("by when", "until when", "deadline", "should you object", "should you pay"))


def test_a_special_subject_must_be_named_in_the_letter():
    """Qwen answered whether the job was interrupted with a sentence that only named its beginning and end."""
    kind = Kind("Test", (Question("Was the job interrupted?", "", "unterbr"),))
    for source, own, state in (("vom 01.04.2021 bis 30.11.2026", "de", "not_found"), ("Unterbrechung: keine", "de", "explained"), ("انقطاع", "ar", "explained")):
        points = [{"text": "It ran from 01.04.2021 to 30.11.2026.", "doubts": [], "source_text": source}]
        assert find_answers(Pretend({1: [1]}), kind, points, [], "en", own)[0]["state"] == state


def test_the_words_of_every_question_are_valid():
    import re
    for kind in (GENERAL, *KINDS.values(), *(k for _, k in TITLES)):
        for q in kind.questions:
            re.compile(q.names)


def test_a_refund_is_not_the_tax_that_was_set():
    """Qwen answered both questions from a letter that only announced a refund."""
    tax = {q.text: q for q in KINDS["tax_notice"].questions}
    ask = lambda text, source: find_answers(Pretend({1: [1]}), Kind("Test", (tax[text],)), [{"text": "187.50 EUR", "doubts": [], "source_text": source}], [], "en", "de")[0]["state"]
    assert ask("How much tax was set?", "ein Erstattungsbetrag von 187,50 EUR") == "not_found" and ask("How much tax was set?", "Festgesetzte Einkommensteuer 2.312,40 €") == "explained"
    assert ask("What reasons or explanations are given?", "Die Überweisung erfolgt automatisch") == "not_found"
    assert ask("What reasons or explanations are given?", "Der Bescheid weicht von Ihrer Erklärung ab") == "explained"


def test_an_address_or_signature_is_no_contact_for_questions():
    """Qwen named the sender of a fraudulent letter, only because the address stood there."""
    kind = Kind("Test", (GENERAL.questions[-1],))
    for source, own, state in (("Zentrale Gebührenstelle, Postfach 00, 00000 Berlin", "de", "not_found"), ("Bei Fragen: Tel. 030 000000", "de", "explained"),
                               ("إدارة المدرسة", "ar", "not_found"), ("للاستفسار: هاتف 000", "ar", "explained"), ("Any questions? Write to us.", "en", "explained")):
        points = [{"text": "You can contact them.", "doubts": [], "source_text": source}]
        assert find_answers(Pretend({1: [1]}), kind, points, [], "en", own)[0]["state"] == state, source
