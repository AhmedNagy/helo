"""What somebody needs to know besides deadlines, with a pretend model. All letters are invented."""

from helo.reading.explain import NO_REQUEST, request_or_gap
from helo.reading.important import MOST, important_points
from helo.reading.models import Reader, ReaderError
from helo.reading.pages import Page

RECALL = """Beispiel Haushalt AG
Rückruf des Toasters T-200
Durch einen Fehler im Netzkabel kann es zu einem Brand kommen.
Bitte benutzen Sie das Gerät nicht mehr.
Sie erhalten 39,99 € zurück."""


class Pretend(Reader):
    answers: list = []

    def ask(self, instructions, prompt, schema, max_tokens):
        ASKED.append(prompt)
        answer = ANSWERS[min(len(ASKED), len(ANSWERS)) - 1]
        if isinstance(answer, Exception):
            raise answer
        return answer


ASKED: list[str] = []
ANSWERS: list = []


def run(*answers, text=RECALL, pages=1, max_chars=24_000, language="en", deadlines=()):
    ASKED.clear()
    ANSWERS[:] = [a if isinstance(a, Exception) else {"points": a} for a in answers]
    all_pages = [Page(n + 1, "p", 100, 100, [{"text": t, "confidence": 1.0, "box": [0.1, i / 50, 0.8, 0.02]} for i, t in enumerate(text.split("\n"))], "file") for n in range(pages)]
    return important_points(Pretend("p", "P", "1", True, max_chars), all_pages, language, deadlines)


def point(text, *lines, kind="do"):
    return {"kind": kind, "text": text, "lines": list(lines)}


STOP = point("The letter asks you not to use the toaster any more.", 4)


def test_a_point_keeps_its_place_in_the_letter():
    out = run([STOP, point("A fault in the cable can cause a fire.", 3, kind="danger")])
    assert [p["kind"] for p in out["points"]] == ["do", "danger"] and len(ASKED) == 1 and out["left_out"] == []
    assert out["points"][0]["page"] == 1 and out["points"][0]["boxes"] == [[0.1, 3 / 50, 0.8, 0.02]] and "nicht mehr" in out["points"][0]["source_text"]


def test_an_amount_that_is_not_there_is_marked():
    out = run([point("You get 49.99 € back.", 5, kind="money"), point("You get 39.99 € back.", 5, kind="money")])
    assert [bool(p["doubts"]) for p in out["points"]] == [True, False]


def test_advice_is_refused_and_asked_for_again():
    out = run([point("You should throw it away.", 4)], [STOP])
    assert len(ASKED) == 2 and [p["text"] for p in out["points"]] == [STOP["text"]]


def test_no_all_clear_and_no_point_without_a_place():
    bad = [point("Nothing is due.", 4), point("The company is very sorry."), point("The company is very sorry.", 99)]
    assert run(bad, bad)["points"] == []


def test_the_better_of_two_answers_counts():
    out = run([STOP, point("You should wait.", 4)], ReaderError("broken"))
    assert [p["text"] for p in out["points"]] == [STOP["text"]] and out["left_out"] == []


def test_a_date_that_is_uncertain_for_the_deadline_is_uncertain_here():
    unsure = [{"certain": False, "date": "2027-01-05", "possible": ["2027-01-05", "2027-05-01"]}]
    asks = point("The letter asks you to pay by 05/01/2027.", 1)
    assert run([asks], text="Please pay by 05/01/2027.", deadlines=unsure)["points"][0]["doubts"]
    assert not run([asks], text="Please pay by 05/01/2027.", deadlines=[unsure[0] | {"certain": True}])["points"][0]["doubts"]


def test_minor_details_do_not_bury_the_rest():
    minor = [point(f"The card shows the {x}.", 1, kind="other") for x in ("name", "town", "height", "colour")]
    out = run([*minor, point("The card is valid until 01.08.2031.", 2, kind="other")], text="Name, Ort\nGültig bis 01.08.2031")["points"]
    assert [p["kind"] for p in out] == ["other", "other", "valid"] and out[-1]["text"] == "The card is valid until 1 August 2031."


def test_what_is_only_possible_is_not_called_asked():
    text = "Das Gerät kann getauscht werden.\nBitte tauschen Sie das Gerät."
    out = run([point("The device can be swapped by either side.", 1), point("The letter asks you to swap the device.", 2)], text=text)
    assert [p["kind"] for p in out["points"]] == ["right", "do"]


def test_pages_that_could_not_be_searched_are_named():
    assert run(ReaderError("broken")) == {"points": [], "left_out": [1]}


def test_a_long_letter_is_searched_in_parts_and_every_part_is_heard():
    lines = "\n".join(f"Zeile {i} " + "x" * 90 for i in range(48))
    out = run([], text=lines, pages=6)
    assert len(ASKED) >= 3 and all(f"part {n} of" in " ".join(ASKED) for n in (1, 2, 3))

    class Many(Pretend):
        def ask(self, instructions, prompt, schema, max_tokens):
            first = int(prompt.split('"""\n[')[1].split("]")[0])
            return {"points": [point(f"Point {'abcde'[i]} of the part that begins with {'one' if first == 1 else 'another'} line {'i' * (first // 48)}.", first + i, kind="change") for i in range(5)]}

    many = [Page(n + 1, "p", 100, 100, [{"text": f"{t} {n}", "confidence": 1.0, "box": [0, 0, 1, 1]} for t in lines.split("\n")], "file") for n in range(6)]
    points = important_points(Many("p", "P", "1", True, 24_000), many, "en")["points"]
    assert len(points) == MOST and len({p["page"] for p in points[:3]}) == 3  # the first of every part comes first


def test_a_gap_is_named_instead_of_an_all_clear():
    none = NO_REQUEST[1]
    for text in ("", "The letter does not ask the reader to do anything.", "It is a card with no request or action required.", "No action is needed.", "It is purely informational.", "It is a certificate provided for information purposes.", "The letter asks for nothing.", "The letter asks nothing of the reader."):
        assert request_or_gap(text, "en") == none, text
    assert request_or_gap("Der Brief bittet um nichts.", "de") == NO_REQUEST[0]


def test_a_real_request_survives():
    recall = "The letter asks you to stop using the toaster and to unplug it."
    assert request_or_gap(recall, "en") == recall
    assert request_or_gap("The letter asks you to return the form. It does not ask for a payment.", "en") == "The letter asks you to return the form."


def test_a_right_is_not_called_asked():
    """"You can cancel within three months" became "The letter asks you to cancel" (rule 10)."""
    text = "Der Tarif kostet 34,99 €.\nSie können den Vertrag innerhalb von drei Monaten kündigen."
    out = run([point("The letter asks you to cancel the contract within three months.", 2)], text=text)
    assert out["points"][0]["kind"] == "right" and out["points"][0]["doubts"]
