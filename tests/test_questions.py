"""Questions in a person's own words (R19): the model sorts and words, code answers money and dates, every sentence
rests on passages of the household's own letters, and nothing unchecked reaches the person."""

import logging
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from database import household
from helo.app import queue, questions, store
from helo.app.auth import Person
from helo.app.cache import Cache
from helo.app.server import create_app
from helo.app.worker import Worker
from helo.reading.models import Reader, ReaderError
from helo.reading.pages import Page

PDF = (Path(__file__).parent.parent / "samples" / "s-de-01" / "original.pdf").read_bytes()
TODAY = date(2026, 12, 20)
CURRENT = ("15", "1")
TAX = "Einkommensteuer für 2025. Gegen diesen Bescheid ist der Einspruch gegeben. Die Frist beträgt einen Monat."
RENT = "Ihre Miete steigt ab 01.03.2027 um 53,00 € auf 795,00 €. Bitte stimmen Sie bis zum 31.01.2027 zu."


class Model(Reader):
    """Answers the form with `plan`, and the answer with `sentences`. Remembers what it was asked."""

    def __init__(self, plan=None, sentences=(), values=()):
        super().__init__("m", "Stand-in", "1", True, 10_000)
        self.plan, self.sentences, self.values, self.prompts = plan or {}, list(sentences), list(values), []

    def ask(self, instructions, prompt, schema, max_tokens):
        self.prompts.append(prompt)
        if schema is questions.PLAN_SCHEMA:
            return {"kind": "find", "period": "any", "sender": "", "words": ""} | self.plan
        return {"sentences": self.sentences, "values": self.values}


def letter(conn, text, sender, *, amount=None, deadline=None, content=b"", type="invoice"):
    id = store.add_document(conn, [store.Upload(PDF + content)], language="de")["id"]
    facts = [{"id": 0, "kind": "sender", "value": sender, "page": 1, "source_text": sender, "certain": True, "found_by": "model"}]
    if amount:
        facts.append({"id": 1, "kind": "amount", "value": amount, "detail": "payment_due", "page": 1, "source_text": amount, "certain": True, "found_by": "model"})
    result = {"reader": {"id": "m", "name": "m", "version": "1", "local": True}, "pipeline": CURRENT[0], "prompt": CURRENT[1],
              "read_at": "2026-12-19T10:00:00", "steps": [], "error": None, "type": type, "facts": facts,
              "deadlines": [{"action": deadline[0], "date": deadline[1], "certain": True, "critical": True}] if deadline else []}
    store.save_reading(conn, id, result, [Page(1, "page-1.jpg", 100, 100, [{"text": row, "confidence": 1, "box": [0, 0, 1, 1]} for row in text.splitlines()], "file")])
    return id


@pytest.fixture
def home(db, admin_url, clean):
    id, user = household(admin_url, "home", "home")
    with db.household(id) as conn:
        ids = {"tax": letter(conn, TAX, "Finanzamt Musterstadt", amount="312.40 EUR", deadline=("pay", "2027-01-14"), content=b"tax"),
               "rent": letter(conn, RENT, "Hausverwaltung Musterhof GmbH", deadline=("agree", "2027-01-31"), content=b"rent")}
    return id, user, ids


def ask(db, home, model, text="Was steht im Steuerbescheid?", language="en"):
    with db.household(home[0]) as conn:
        return questions.answer(conn, model, None, False, text, language, "m", CURRENT, today=TODAY)


# --- The form ---------------------------------------------------------------------------------------------------------

def test_a_sender_is_matched_only_when_it_is_clear():
    senders = ["Finanzamt Musterstadt", "Stadt Musterstadt", "Stadtwerke Musterstadt"]
    assert questions.match_sender("finanzamt", senders) == "Finanzamt Musterstadt"
    assert questions.match_sender("Bundesagentur", senders) is None
    assert questions.match_sender("Musterstadt", senders) is None  # three fit equally: Helo does not pick one


def test_periods_are_whole_months_and_years():
    assert questions.period("this_month", TODAY) == (date(2026, 12, 1), date(2026, 12, 31))
    assert questions.period("next_month", TODAY) == (date(2027, 1, 1), date(2027, 1, 31))
    assert questions.period("last_year", TODAY) == (date(2025, 1, 1), date(2025, 12, 31))
    assert questions.period("any", TODAY) == (None, None)
    assert questions.period("until_end_of_next_month", TODAY) == (None, date(2027, 1, 31))  # overdue dates included


def test_a_form_outside_the_choices_becomes_a_search():
    plan = questions.plan(Model({"kind": "delete_everything", "period": "forever"}), "?", [], TODAY)
    assert (plan.kind, plan.start, plan.end) == ("find", None, None)


# --- Answers by code ------------------------------------------------------------------------------------------------

def test_money_is_added_up_by_code_and_the_model_writes_nothing(db, home):
    model = Model({"kind": "to_pay"}, sentences=[{"text": "You must pay 1000 €.", "sources": [1]}])
    got = ask(db, home, model, "How much do I have to pay?")
    assert got["kind"] == "to_pay" and got["to_pay"]["totals"] == [{"currency": "EUR", "amount": "312.40"}]
    assert "sentences" not in got and len(model.prompts) == 1  # only the form was asked


def test_dates_due_come_from_code_for_the_period_and_sender_asked(db, home):
    got = ask(db, home, Model({"kind": "due", "period": "next_month", "sender": "Hausverwaltung"}))
    assert got["sender"] == "Hausverwaltung Musterhof GmbH"
    assert [(d["action"], d["date"]) for d in got["dates"]] == [("agree", date(2027, 1, 31))]


def test_dates_outside_the_period_are_counted_so_a_narrow_reading_hides_nothing(db, home):
    got = ask(db, home, Model({"kind": "due", "period": "this_month"}))  # asked "by the end of January", read as December
    assert got["dates"] == [] and got["outside"] == 2


def test_a_sender_the_household_does_not_have_is_said_so(db, home):
    got = ask(db, home, Model({"kind": "from_sender", "sender": "Jobcenter"}))
    assert got["sender"] is None and got["sender_not_found"] == "Jobcenter" and got["kind"] == "find"


# --- Answers from passages --------------------------------------------------------------------------------------------

def test_a_sentence_resting_on_its_passage_is_kept_with_its_source_and_the_letters_deadline(db, home):
    model = Model({"words": "Einspruch"}, [{"text": "You can object to the tax notice (Einspruch).", "quote": "ist der Einspruch gegeben", "sources": [1]}])
    got = ask(db, home, model)
    assert got["sentences"] == [{"text": "You can object to the tax notice (Einspruch).", "sources": [1], "quote": {"source": 1, "rows": [TAX]}}]
    [source] = got["sources"]
    assert source["document"] == home[2]["tax"] and source["page"] == 1 and "Einspruch" in source["text"]
    assert [(d["action"], d["date"]) for d in got["dates"]] == [("pay", date(2027, 1, 14))]  # by code, beside the answer
    assert '"""' in model.prompts[-1] and "Einspruch" in model.prompts[-1]  # the letter goes in fenced, as data


@pytest.mark.parametrize("sentence", [
    {"text": "You have until 20.01.2027 to object.", "sources": [1]},  # a date the passage does not name
    {"text": "The tax office asks for 500 €.", "sources": [1]},  # an amount the passage does not name
    {"text": "You can object within two weeks.", "sources": [1]},  # a period the passage does not name
    {"text": "You should object.", "sources": [1]},  # advice
    {"text": "Nothing is due.", "sources": [1]},  # an all-clear Helo cannot know
    {"text": "You can object.", "sources": [7]},  # a passage that was never given
    {"text": "You can object.", "sources": []},  # no passage at all
])
def test_a_sentence_that_its_passages_do_not_carry_is_dropped(db, home, sentence):
    got = ask(db, home, Model({"words": "Einspruch"}, [sentence]))
    assert got["sentences"] == [] and got["dropped"] == 1 and got["sources"]  # the passages remain the answer


def test_nothing_found_is_no_answer_and_no_sources(db, home):
    model = Model({"words": "Kindergeld"}, [{"text": "Your child benefit continues.", "sources": [1]}])
    got = ask(db, home, model, "What about child benefit?")
    assert got["sources"] == [] and got["sentences"] == [] and len(model.prompts) == 1


# --- Values asked for ------------------------------------------------------------------------------------------------

PAYSLIP = """Abrechnung der Brutto/Netto-Bezüge für November 2026
Gesamt-Brutto Steuer-Brutto Lohnsteuer
3.000,00 3.000,00 222,22
9010 Netto-Verdienst 2.345,67
9500 Überweisung VL -40,00
Bankverbindung Steuer-Brutto Jahr Auszahlungsbetrag
Musterbank DE89 3704 0044 0532 0130 00 33.000,00 2.305,67
Eintritt 01.01.2020"""


@pytest.fixture
def payslip(db, home):
    with db.household(home[0]) as conn:
        return letter(conn, PAYSLIP, "Beispiel Handel GmbH", content=b"payslip", type="payslip")


def value(name="Net pay", term="Netto-Verdienst", value="2.345,67", source=1):
    return {"name": name, "term": term, "value": value, "source": source}


def test_a_value_asked_for_is_shown_with_its_row_and_nothing_else(db, home, payslip):
    model = Model({"words": "Netto, Gehaltsabrechnung", "type": "payslip"}, values=[
        value(), value("Amount paid out", "Auszahlungsbetrag", "2.305,67")])
    got = ask(db, home, model, "What was the net pay?")
    assert [(v["name"], v["amount"], v["rows"]) for v in got["values"]] == [
        ("Net pay", "2345.67", ["9010 Netto-Verdienst 2.345,67"]),
        ("Amount paid out", "2305.67", ["Bankverbindung Steuer-Brutto Jahr Auszahlungsbetrag",
                                        "Musterbank DE89 3704 0044 0532 0130 00 33.000,00 2.305,67"])]
    assert [x["document"] for x in got["sources"]] == [payslip]  # the letters it does not rest on are gone
    assert "9010 Netto-Verdienst 2.345,67\n9500" in model.prompts[-1]  # the model sees the table's rows


@pytest.mark.parametrize("wrong", [
    value(value="3.200,00"),  # not on the page
    value(term="Nettolohn"),  # words the page does not have
    value(term="Netto-Verdienst", value="222,22"),  # a figure from elsewhere under a wrong name: no heading beside or above it
    value(source=9),  # a page it was not given
    value("Joined on", "Eintritt", "01.01.2020"),  # dates come from code
    value("You should object to", "Netto-Verdienst"),  # advice in the name
])
def test_a_value_code_cannot_place_is_left_out(db, home, payslip, wrong):
    got = ask(db, home, Model({"words": "Netto", "type": "payslip"}, values=[wrong]))
    assert got["values"] == [] and got["dropped"] == 1 and got["sources"]


def test_a_number_that_is_no_money_stays_as_written(db, home, payslip):
    [got] = ask(db, home, Model({"words": "Netto"}, values=[value("Account", "Bankverbindung", "DE89 3704 0044 0532 0130 00")]))["values"]
    assert got["amount"] is None and got["value"] == "DE89 3704 0044 0532 0130 00"


def test_other_letters_are_looked_at_when_the_kind_asked_for_has_no_answer(db, home, payslip):
    model = Model({"words": "Einspruch, Netto", "type": "payslip"})  # answers nothing, whichever page it gets
    got = ask(db, home, model)
    assert got["values"] == got["sentences"] == [] and len(model.prompts) == 3  # the form, the payslip, then the others
    assert "Einkommensteuer" not in model.prompts[1] and "Einkommensteuer" in model.prompts[2]


# --- Through the app -----------------------------------------------------------------------------------------------

@pytest.fixture
def client(db, home, tmp_path):
    app = create_app(db, Cache(tmp_path / "data"), acting_as=Person(home[0], home[1], "Home", "home"), port=8400, work=False,
                     readers=lambda: [Model()], can_embed=lambda: False)
    with TestClient(app, base_url="http://localhost:8400", headers={"X-Helo": "1"}) as c:
        yield c


def test_a_question_is_answered_in_the_background_and_never_logged(client, db, home, tmp_path, caplog, monkeypatch):
    monkeypatch.setattr("helo.app.worker.usual_reader", lambda: "m")
    monkeypatch.setattr("helo.app.worker.PIPELINE_VERSION", CURRENT[0])
    monkeypatch.setattr("helo.app.worker.PROMPT_VERSION", CURRENT[1])
    caplog.set_level(logging.INFO)
    asked = client.post("/api/questions", json={"text": "  Was steht   zum Einspruch?  "}).json()
    assert asked["text"] == "Was steht zum Einspruch?" and asked["state"] == "waiting"
    with db.household(home[0]) as conn:
        assert queue.active(conn) == []  # not shown as work on a letter
        conn.execute("UPDATE jobs SET reader = 'm'")
    model = Model({"words": "Einspruch"}, [{"text": "The letter says that you can object (Einspruch).", "sources": [1]}])
    with caplog.at_level(logging.INFO):
        assert Worker(db, Cache(tmp_path / "w"), lambda: [model], can_embed=lambda: False).run_once()
    got = client.get(f"/api/questions/{asked['id']}").json()
    assert got["state"] == "answered" and got["answer"]["sentences"][0]["sources"] == [1]
    assert got["answer"]["sources"][0]["document"] == str(home[2]["tax"])
    for secret in ("Einspruch", "Was steht", "Finanzamt", "object"):
        assert secret not in caplog.text
    for step in ("asked, waiting", "answering, model Stand-in", "sorting it", "something to look up", "search by words", "reading letter 1 page 1",
                 "the model gave 0 values and 1 sentence", "answered in"):
        assert step in caplog.text, step  # the console shows what Helo does
    assert [q["id"] for q in client.get("/api/questions").json()] == [asked["id"]]
    assert client.delete(f"/api/questions/{asked['id']}").json() == {"ok": True}
    assert client.get(f"/api/questions/{asked['id']}").status_code == 404


def test_a_model_that_fails_is_said_so_instead_of_showing_places(client, db, home, tmp_path):
    class Broken(Model):
        def ask(self, *_):
            raise ReaderError("The model took too long to answer.")
    asked = client.post("/api/questions", json={"text": "Was steht zum Einspruch?"}).json()
    with db.household(home[0]) as conn:
        conn.execute("UPDATE jobs SET reader = 'm'")
    assert Worker(db, Cache(tmp_path / "w"), lambda: [Broken()], can_embed=lambda: False).run_once()
    assert client.get(f"/api/questions/{asked['id']}").json()["state"] == "failed"


def test_empty_and_long_questions_are_refused(client):
    assert client.post("/api/questions", json={"text": "   "}).json()["code"] == "question_empty"
    assert client.post("/api/questions", json={"text": "x" * 301}).json()["code"] == "question_long"


def test_another_households_questions_cannot_be_read(client, db, admin_url):
    other, user = household(admin_url, "other", "other")
    with db.household(other) as conn:
        theirs = store.add_question(conn, "Wie viel?", "de", user)["id"]
    assert client.get(f"/api/questions/{theirs}").status_code == 404
    assert client.get("/api/questions").json() == []
