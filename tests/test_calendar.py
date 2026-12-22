"""Calendar reminders (R15-R17, D49, D64): the iCalendar file, and the secret address calendar apps fetch it from."""

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

from database import household
from helo.app import admin, calendar, store
from helo.app.auth import Person
from helo.app.cache import Cache
from helo.app.server import create_app

PDF = (Path(__file__).parent.parent / "samples" / "s-de-01" / "original.pdf").read_bytes()
NOW = datetime(2027, 1, 10, 8, 0, tzinfo=timezone.utc)


def due(action="pay", when=date(2027, 1, 20), confirmed=False, careful=False, title="", type="invoice", number=12, certain=True):
    return calendar.Due(uuid4(), number, title, type, f"{action}:{when}", action, when, confirmed, careful, certain)


def unfold(text: str) -> list[str]:
    return text.replace("\r\n ", "").split("\r\n")


# --- The file ----------------------------------------------------------------------------------------------------------------

def test_each_date_is_an_all_day_event_with_two_alarms_before_it():
    lines = unfold(calendar.ics([due(certain=False)], "en", "https://helo.local:8400", NOW))
    assert "DTSTART;VALUE=DATE:20270120" in lines and "DTEND;VALUE=DATE:20270121" in lines
    assert [l for l in lines if l.startswith("TRIGGER")] == ["TRIGGER;RELATED=START:-P6DT15H", "TRIGGER;RELATED=START:-PT15H"]
    assert "SUMMARY:Pay: bill (letter 12) – please confirm the date" in lines and "STATUS:TENTATIVE" in lines
    assert any(l.startswith("URL:https://helo.local:8400/letters/") for l in lines)


def test_only_a_date_helo_doubts_asks_for_confirmation_in_its_title():
    """On every event the request would soon mean nothing. The event itself still says that nobody confirmed the date (R13)."""
    lines = unfold(calendar.ics([due()], "en", "x", NOW))
    assert "SUMMARY:Pay: bill (letter 12)" in lines and "STATUS:TENTATIVE" in lines
    assert any("confirm it in Helo" in l for l in lines if l.startswith("DESCRIPTION"))


def test_an_event_names_no_sender_and_no_amount():
    text = calendar.ics([due(confirmed=True, title="Electricity")], "de", "https://helo.local:8400", NOW)
    assert "SUMMARY:Zahlen: Electricity (Brief 12)" in unfold(text) and "STATUS:CONFIRMED" in unfold(text)
    assert "€" not in text and "EUR" not in text


def test_appointments_and_end_dates_are_reminded_at_other_times():
    appointment = unfold(calendar.ics([due("appear")], "en", "x", NOW))
    card = unfold(calendar.ics([due("expire", type="identity_document")], "en", "x", NOW))
    assert [l for l in appointment if l.startswith("TRIGGER")] == ["TRIGGER;RELATED=START:-PT15H", "TRIGGER;RELATED=START:PT7H"]
    assert [l for l in card if l.startswith("TRIGGER")] == ["TRIGGER;RELATED=START:-P29DT15H", "TRIGGER;RELATED=START:-P6DT15H"]


def test_lines_are_folded_and_text_escaped_as_the_standard_says():
    text = calendar.ics([due(title="Strom, Gas; und \\ Wasser " + "ä" * 60)], "ar", "x", NOW)
    raw = text.split("\r\n")
    assert all(len(l.encode()) <= 75 for l in raw)
    assert any("Strom\\, Gas\\; und \\\\ Wasser" in l for l in unfold(text))
    assert text.endswith("END:VCALENDAR\r\n") and "\n" not in text.replace("\r\n", "")


def test_a_suspicious_letter_never_says_pay():
    lines = unfold(calendar.ics([due(careful=True)], "en", "x", NOW))
    assert "SUMMARY:Check this suspicious letter before you act: bill (letter 12)" in lines
    assert not any(l.startswith(("SUMMARY:Pay", "DESCRIPTION:Due")) and "Pay" in l for l in lines)


def letter(id, deadlines, done=False, concerns=None, error=None, warnings=0):
    return {"id": id, "number": 3, "title": "", "done": done, "concerns": concerns,
            "result": {"type": "invoice", "error": error, "warnings": warnings,
                       "deadlines": [{"key": f"{a}:{d}", "action": a, "date": d, "answer": answer, "certain": True} for a, d, answer in deadlines]}}


def test_only_open_letters_with_a_date_and_the_confirmed_date_counts():
    today, sam, kim = date(2027, 1, 10), uuid4(), uuid4()
    letters = [letter("a", [("pay", date(2027, 1, 20), date(2027, 1, 18))]),
               letter("b", [("pay", date(2027, 1, 25), None)], done=True),
               letter("c", [("reply", None, None)]),
               letter("d", [("pay", date(2026, 11, 1), None)]),  # long past
               letter("e", [("pay", date(2027, 2, 1), None)], concerns=kim),
               letter("f", [("pay", date(2027, 2, 2), None)], concerns=sam),
               letter("g", [("pay", date(2027, 2, 3), None)], error="No text")]
    assert [(x.document, x.date, x.confirmed) for x in calendar.dues(letters, today=today)] == [
        ("a", date(2027, 1, 18), True), ("e", date(2027, 2, 1), False), ("f", date(2027, 2, 2), False)]
    assert [x.document for x in calendar.dues(letters, sam, today)] == ["a", "f"]  # their own, and those for everybody


# --- The address ----------------------------------------------------------------------------------------------------------------



@pytest.fixture
def home(admin_url, clean):
    return household(admin_url, "home", "home")


@pytest.fixture
def client(db, tmp_path, home):
    app = create_app(db, Cache(tmp_path / "data"), port=8400, acting_as=Person(home[0], home[1], "Home", "home"), work=False, readers=lambda: [])
    with TestClient(app, base_url="http://localhost:8400", headers={"X-Helo": "1"}) as c:
        yield c


def read(db, home, id, when):
    """A reading with one date, as the worker would keep it."""
    result = {"reader": {"id": "m", "name": "m", "version": "1", "local": True}, "pipeline": "14", "prompt": "1", "read_at": "2026-12-19T10:00:00",
              "steps": [], "error": None, "type": "invoice", "facts": [],
              "deadlines": [{"action": "pay", "date": when, "certain": True, "critical": True, "rule": None}]}
    with db.household(home[0]) as conn:
        store.save_reading(conn, id, result, None)


def test_a_calendar_app_fetches_the_dates_with_the_secret_address(client, db, home):
    id = client.post("/api/documents", files=[("files", ("a.pdf", PDF, "application/pdf"))], data={"language": "de"}).json()["id"]
    when = (date.today() + timedelta(days=20)).isoformat()
    read(db, home, id, when)
    made = client.post("/api/calendars", json={"name": "My iPhone"}).json()
    assert made["webcal"].startswith("webcal://localhost:8400/calendar/") and made["url"].startswith("http://localhost:8400/calendar/")
    assert client.get("/api/calendars").json()[0]["last_fetched_at"] is None
    feed = TestClient(client.app, base_url="http://localhost:8400").get(made["url"].replace("http://localhost:8400", ""))  # no cookie, no header
    assert feed.status_code == 200 and feed.headers["content-type"].startswith("text/calendar")
    assert f"DTSTART;VALUE=DATE:{when.replace('-', '')}" in feed.text
    assert client.get("/api/calendars").json()[0]["last_fetched_at"] is not None


def test_a_wrong_or_removed_address_learns_nothing(client):
    made = client.post("/api/calendars", json={"name": "Old phone"}).json()
    path = made["url"].replace("http://localhost:8400", "")
    assert client.get("/calendar/" + "x" * 43 + ".ics").status_code == 404
    client.delete(f"/api/calendars/{made['id']}")
    assert client.get(path).status_code == 404


def test_a_disabled_persons_calendar_stops(client, admin_url):
    made = client.post("/api/calendars", json={"name": "Phone"}).json()
    admin.disable("home", url=admin_url)
    assert client.get(made["url"].replace("http://localhost:8400", "")).status_code == 404


def test_a_calendar_that_stopped_fetching_is_reported(client, admin_url):
    client.post("/api/calendars", json={"name": "Phone"})
    assert client.get("/api/documents").json()["calendars"][0]["stale"] is False
    with psycopg.connect(admin_url) as conn:
        conn.execute("UPDATE helo.calendars SET created_at = now() - interval '3 days'")
    assert client.get("/api/documents").json()["calendars"][0]["stale"] is True  # R17: never fetched in three days


def test_a_calendar_shows_only_its_own_household(client, db, admin_url, home):
    other, theirs = household(admin_url, "other", "other")
    with db.household(other) as conn:
        doc = store.add_document(conn, [store.Upload(PDF)], language="de")["id"]
    read(db, (other, theirs), doc, (date.today() + timedelta(days=5)).isoformat())
    made = client.post("/api/calendars", json={"name": "Phone"}).json()
    assert "VEVENT" not in client.get(made["url"].replace("http://localhost:8400", "")).text
    with db.without_household() as conn:
        assert conn.execute("SELECT count(*) AS n FROM calendars").fetchone()["n"] == 0


def test_names_and_people_are_checked(client):
    assert client.post("/api/calendars", json={"name": " "}).status_code == 400
    assert client.post("/api/calendars", json={"name": "Phone", "person": str(uuid4())}).status_code == 400
    assert client.delete(f"/api/calendars/{uuid4()}").status_code == 404
