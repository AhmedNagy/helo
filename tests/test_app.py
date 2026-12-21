"""The family app's server and worker, on a throwaway database, with a stand-in model."""

import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from database import household
from helo.app import queue, store, worker as worker_module
from helo.app.cache import Cache
from helo.app.auth import Person
from helo.app.server import create_app
from helo.app.worker import MISSING, Worker
from helo.reading.models import Reader

SAMPLES = Path(__file__).parent.parent / "samples"
PDF = (SAMPLES / "s-de-01" / "original.pdf").read_bytes()
FAKE = Reader("unsloth/Qwen4-35B-A3B-MLX-4bit", "Stand-in", "1", True, 10_000)
pytestmark = pytest.mark.usefixtures("clean")


def reading(files, folder, reader, *, arrived, served, invented, redacted, explain_in, progress, finished=lambda *_: None):
    progress("Read the pages")
    return {"reader": {"id": reader.id, "name": reader.name, "version": "1", "local": True}, "pipeline": "14", "prompt": "1",
            "read_at": "2026-12-18T10:00:00", "arrival_date": arrived and arrived.isoformat(), "served_date": None, "steps": [],
            "error": None, "seconds": 1.0, "type": "invoice",
            "facts": [{"id": 0, "kind": "sender", "value": "Muster GmbH", "detail": "", "page": 1, "boxes": [], "source_text": "Muster GmbH", "certain": True, "found_by": "model"}],
            "deadlines": [{"action": "pay", "date": "2027-01-15", "certain": False, "critical": True, "rule": None, "facts": [], "steps": [], "reasons": [], "questions": [], "possible": []}],
            "explanations": {"en": {"summary": "A bill.", "request": "Pay it.", "important": {"points": [], "left_out": []}}}}


@pytest.fixture
def cache(tmp_path):
    return Cache(tmp_path / "data")


@pytest.fixture
def home(admin_url):
    return household(admin_url, "home", "home")


@pytest.fixture
def work(db, cache, monkeypatch):
    monkeypatch.setattr(worker_module, "read_document", reading)
    return Worker(db, cache, lambda: [FAKE])


@pytest.fixture
def client(db, cache, home):
    app = create_app(db, cache, acting_as=Person(home[0], home[1], "Home", "home"), port=8400, work=False, readers=lambda: [FAKE])
    with TestClient(app, base_url="http://localhost:8400", headers={"X-Helo": "1"}) as c:
        yield c


def add(client, content=PDF, **form):
    return client.post("/api/documents", files=[("files", ("letter.pdf", content, "application/pdf"))], data={"language": "de", **form})


# --- The worker -------------------------------------------------------------------------------------------------------

def test_the_worker_reads_a_waiting_letter_and_keeps_its_pages(db, home, work):
    with db.household(home[0]) as conn:
        id = store.add_document(conn, [store.Upload(PDF)], language="de", arrival_date="2026-12-10")["id"]
        job = queue.add(conn, id, "read", FAKE.id, ["en"])
    assert work.run_once() and not work.run_once()
    with db.household(home[0]) as conn:
        assert queue.get(conn, job)["state"] == "done"
        shown = store.shown_reading(conn, id, FAKE.id)
        assert shown["result"]["arrival_date"] == "2026-12-10"
        assert [p["number"] for p in store.pages(conn, id)] == [1]
        assert "Steuer" in conn.execute("SELECT text FROM pages").fetchone()["text"]


def test_without_the_model_letters_wait_instead_of_failing(db, cache, home):
    with db.household(home[0]) as conn:
        job = queue.add(conn, store.add_document(conn, [store.Upload(PDF)], language="de")["id"], "read", FAKE.id, ["en"])
    lonely = Worker(db, cache, lambda: [])
    assert lonely.run_once()
    assert not lonely.run_once()  # paused for a minute rather than trying again at once
    with db.household(home[0]) as conn:
        waiting = queue.get(conn, job)
    assert (waiting["state"], waiting["step"], waiting["attempts"]) == ("waiting", MISSING, 0)


def test_a_letter_deleted_while_it_is_read_is_dropped_quietly(db, cache, home, monkeypatch):
    with db.household(home[0]) as conn:
        id = store.add_document(conn, [store.Upload(PDF)], language="de")["id"]
        queue.add(conn, id, "read", FAKE.id, ["en"])

    def deleted_meanwhile(*args, **kwargs):
        with db.household(home[0]) as conn:
            store.delete_document(conn, id)
        return reading(*args, **kwargs)

    monkeypatch.setattr(worker_module, "read_document", deleted_meanwhile)
    assert Worker(db, cache, lambda: [FAKE]).run_once()
    assert not (cache.root / "documents" / str(home[0]) / str(id)).exists()


def test_a_fault_fails_one_letter_without_quoting_it(db, home, work, monkeypatch):
    def broken(*args, **kwargs):
        raise KeyError("Kontonummer DE12 3456")

    monkeypatch.setattr(worker_module, "read_document", broken)
    with db.household(home[0]) as conn:
        job = queue.add(conn, store.add_document(conn, [store.Upload(PDF)], language="de")["id"], "read", FAKE.id, ["en"])
    work.run_once()
    with db.household(home[0]) as conn:
        failed = queue.get(conn, job)
    assert failed["state"] == "failed" and failed["error"] == "Helo had a fault (KeyError). Try again later."


def test_a_real_letter_never_goes_to_an_outside_model(db, cache, home):
    outside = Reader(FAKE.id, "Outside", "1", False, 10_000)
    with db.household(home[0]) as conn:
        job = queue.add(conn, store.add_document(conn, [store.Upload(PDF)], language="de")["id"], "read", FAKE.id, ["en"])
    Worker(db, cache, lambda: [outside]).run_once()
    with db.household(home[0]) as conn:
        assert "Only local models" in queue.get(conn, job)["error"]
        assert conn.execute("SELECT count(*) AS n FROM readings").fetchone()["n"] == 0


def test_the_running_worker_wakes_up_for_a_new_letter(db, home, work):
    stop = threading.Event()
    thread = threading.Thread(target=work.run, args=(stop,), daemon=True)
    thread.start()
    try:
        with db.household(home[0]) as conn:
            job = queue.add(conn, store.add_document(conn, [store.Upload(PDF)], language="de")["id"], "read", FAKE.id, ["en"])
        for _ in range(100):
            with db.household(home[0]) as conn:
                if queue.get(conn, job)["state"] == "done":
                    break
            time.sleep(0.05)
        else:
            pytest.fail("The worker did not read the letter")
    finally:
        stop.set()
        thread.join(10)


# --- The API ------------------------------------------------------------------------------------------------------------

def test_adding_a_letter_queues_its_reading(client):
    added = add(client, arrival_date="2026-12-10")
    assert added.status_code == 200 and added.json()["number"] == 1
    overview = client.get("/api/documents").json()
    assert [d["number"] for d in overview["documents"]] == [1]
    assert overview["jobs"][0]["kind"] == "read" and overview["jobs"][0]["state"] == "waiting"


def test_the_same_letter_twice_points_to_the_first(client):
    first = add(client).json()
    again = add(client)
    assert again.status_code == 409 and again.json()["id"] == str(first["id"]) and "number 1" in again.json()["detail"]


def test_a_read_letter_shows_its_reading_answers_and_pages(client, work, db, home):
    id = add(client).json()["id"]
    work.run_once()
    letter = client.get(f"/api/documents/{id}").json()
    deadline = letter["reading"]["deadlines"][0]
    assert deadline["key"] == "pay:2027-01-15" and letter["pages"][0]["number"] == 1
    assert client.put(f"/api/documents/{id}/answers", json={"key": deadline["key"], "date": "2027-01-14"}).status_code == 200
    assert client.get(f"/api/documents/{id}").json()["answers"] == {"pay:2027-01-15": "2027-01-14"}
    assert client.get("/api/documents").json()["documents"][0]["result"]["deadlines"][0]["answer"] == "2027-01-14"
    page = client.get(f"/api/documents/{id}/pages/1")
    assert page.status_code == 200 and page.headers["content-type"] == "image/jpeg"
    original = client.get(f"/api/documents/{id}/files/1")
    assert original.content == PDF and "attachment" in original.headers["content-disposition"]
    with db.household(home[0]) as conn:
        actions = [r["action"] for r in conn.execute("SELECT action FROM access_log ORDER BY id").fetchall()]
    assert actions == ["document.add", "document.read", "document.open", "document.answer", "document.download"]  # opened twice, written once


def test_a_new_arrival_date_reads_the_letter_again(client, work):
    id = add(client).json()["id"]
    work.run_once()
    changed = client.patch(f"/api/documents/{id}", json={"arrival_date": "2026-12-11"}).json()
    assert changed == {"changed": ["arrival_date"], "reading_again": True}
    assert client.patch(f"/api/documents/{id}", json={"title": "Bill"}).json() == {"changed": ["title"], "reading_again": False}


def test_deleting_a_letter_removes_its_files_on_disk(client, work, cache, home):
    id = add(client).json()["id"]
    work.run_once()
    assert (cache.root / "documents" / str(home[0]) / id).exists()
    assert client.delete(f"/api/documents/{id}").status_code == 200
    assert not (cache.root / "documents" / str(home[0]) / id).exists()
    assert client.get(f"/api/documents/{id}").status_code == 404


def test_a_letter_of_another_household_does_not_exist_here(client, db, admin_url):
    other, _ = household(admin_url, "other", "other")
    with db.household(other) as conn:
        theirs = store.add_document(conn, [store.Upload(PDF)], language="de")["id"]
    for response in (client.get(f"/api/documents/{theirs}"), client.get(f"/api/documents/{theirs}/files/1"),
                     client.delete(f"/api/documents/{theirs}"), client.patch(f"/api/documents/{theirs}", json={"title": "x"})):
        assert response.status_code == 404


@pytest.mark.parametrize("host, header, status", [("localhost:8400", "1", 200), ("evil.example:8400", "1", 403), ("localhost:8400", None, 403)])
def test_other_websites_cannot_reach_the_letters(client, host, header, status):
    headers = {"host": host} | ({"x-helo": header} if header else {"x-helo": ""})
    assert client.patch("/api/me", json={"language": "de"}, headers=headers).status_code == status


def test_the_interface_is_served_for_its_own_addresses(db, cache, home, tmp_path):
    web = tmp_path / "dist"
    (web / "assets").mkdir(parents=True)
    (web / "index.html").write_text("<!doctype html><title>Helo</title>")
    (web / "assets" / "app.js").write_text("1")
    app = create_app(db, cache, acting_as=Person(home[0], home[1], "Home", "home"), port=8400, work=False, readers=lambda: [FAKE], web=web)
    with TestClient(app, base_url="http://localhost:8400") as c:
        assert "Helo" in c.get("/letters/1").text
        assert c.get("/assets/app.js").text == "1"
        assert "Helo" in c.get("/../../etc/passwd").text  # never a file outside the app
        assert c.get("/api/nothing").status_code == 404


def test_people_and_who_a_letter_is_for(client):
    sam = client.post("/api/people", json={"name": "Sam"}).json()
    assert client.post("/api/people", json={"name": " "}).status_code == 400
    id = add(client, concerns=sam["id"]).json()["id"]
    assert client.get("/api/documents").json()["documents"][0]["concerns"] == sam["id"]
    assert client.get("/api/people").json() == [{"id": sam["id"], "name": "Sam", "letters": 1}]
    assert client.patch(f"/api/documents/{id}", json={"concerns": None, "title": "School trip"}).json()["changed"] == ["concerns", "title"]
    history = client.get(f"/api/documents/{id}").json()["history"]
    assert {h["field"] for h in history} == {"concerns", "title"} and all(h["by"] == "Home" for h in history)
    assert client.delete(f"/api/people/{sam['id']}").status_code == 200


def test_a_new_photo_takes_the_place_of_a_poor_one(client, work, cache, home):
    poor = add(client, arrival_date="2026-12-10").json()["id"]
    work.run_once()
    better = add(client, PDF + b"%sharper", arrival_date="2026-12-10", replaces=poor).json()["id"]
    assert [d["id"] for d in client.get("/api/documents").json()["documents"]] == [better]
    assert client.get(f"/api/documents/{poor}").status_code == 404
    assert not (cache.root / "documents" / str(home[0]) / poor).exists()


def test_the_manifest_lets_a_phone_add_helo_to_its_home_screen(db, cache, home, tmp_path):
    web = tmp_path / "dist"
    web.mkdir()
    (web / "index.html").write_text("<!doctype html>")
    (web / "manifest.webmanifest").write_text("{}")
    app = create_app(db, cache, acting_as=Person(home[0], home[1], "Home", "home"), port=8400, work=False, readers=lambda: [FAKE], web=web)
    with TestClient(app, base_url="http://localhost:8400") as c:
        assert c.get("/manifest.webmanifest").headers["content-type"].startswith("application/manifest+json")


def test_letters_read_by_an_older_helo_can_be_read_again_in_one_go(client, work, db, home):
    old = add(client).json()["id"]
    done = add(client, PDF + b"%done").json()["id"]
    work.run_once(), work.run_once()  # the stand-in reads with pipeline 14 and prompt 1, never the current versions
    client.patch(f"/api/documents/{done}", json={"done": True})
    assert client.get("/api/read-again").json() == {"letters": 1}
    assert client.post("/api/read-again").json() == {"queued": 1}
    assert client.post("/api/read-again").json() == {"queued": 0}  # already waiting
    assert [j["document_id"] for j in client.get("/api/documents").json()["jobs"]] == [old]
