"""Documents from upload to deletion, the final test, and who may reach the server. Uses a pretend model."""

import io
import time

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from evaluation.score import compare, measure
from evaluation.store import REPOSITORY, Store, StoreError
from evaluation.workbench import server
from helo.reading.models import Reader, ServerReader
from helo.reading.pages import Page

TEXT = ["Stadtwerke Musterstadt", "Musterstadt, 09.12.2026", "Rechnung", "Bitte zahlen Sie 80,00 € bis zum 21.12.2026."]


class Pretend(Reader):
    def ask(self, instructions, prompt, schema, max_tokens):
        if "summary" in schema["properties"]:
            return {"summary": "The Stadtwerke write about a bill.", "request": "The letter asks you to pay 80,00 €."}
        return {"type": "invoice", "sender": TEXT[0], "recipient": "", "printed_date": "09.12.2026", "request": TEXT[3],
                "amounts": [{"kind": "payment_due", "amount": "80,00 €", "source_text": TEXT[3]}],
                "deadlines": [{"action": "pay", "when": "bis zum 21.12.2026", "source_text": TEXT[3]}]}


LOCAL = Pretend("pretend", "Pretend", "1", True, 5000)
OUTSIDE = ServerReader("outside", "Outside", "1", False, 5000, url="https://model.example/v1")
ANSWERS = {"type": "invoice", "sender": "Stadtwerke Musterstadt", "amounts": [{"kind": "payment_due", "value": "80"}],
           "deadlines": [{"action": "pay", "date": "2026-12-21", "critical": True}]}


def photo(seed=0) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (60, 80), (seed, 200, 200)).save(out, "JPEG")
    return out.getvalue()


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "private", samples=tmp_path / "none", sample_work=tmp_path / "work")


@pytest.fixture
def web(store, monkeypatch):
    pages = [Page(1, "page-1.jpg", 60, 80, [{"text": t, "confidence": 1.0, "box": [0.1, i / 10, 0.5, 0.05]} for i, t in enumerate(TEXT)], "file")]
    for module in (server, __import__("helo.reading.pipeline", fromlist=["x"])):
        monkeypatch.setattr(module, "load_pages", lambda files, folder: pages)
    monkeypatch.setattr(server, "available_readers", lambda: ([LOCAL, OUTSIDE], []))
    return TestClient(server.create_app(store, 8321), base_url="http://localhost:8321", headers={"X-Helo": "1"})


def upload(web, seed=0, **form):
    return web.post("/api/documents", files=[("files", ("../../evil.jpg", photo(seed)))], data={"language": "de", "set": "development", **form})


def wait(web):
    for _ in range(200):
        if not web.get("/api/state").json()["jobs"]:
            return
        time.sleep(0.02)
    raise AssertionError("Reading did not finish")


def test_whole_life_of_a_document(web, store):
    id = upload(web, title="Gas bill", arrival_date="2026-12-10").json()["id"]
    assert id == "de-001"
    assert [f.name for f in store.get(id).folder.iterdir()] and not (store.private.parent / "evil.jpg").exists()
    assert store.get(id).files[0].read_bytes() == photo()  # unchanged original
    assert web.get("/api/state").json()["documents"][0]["state"] == "answers"

    assert web.put(f"/api/documents/{id}/answers", json=ANSWERS).status_code == 200
    assert web.post("/api/read", json={"ids": [id], "reader": "pretend"}).status_code == 200
    wait(web)
    d = web.get(f"/api/documents/{id}?reader=pretend").json()
    assert d["reading"]["deadlines"][0]["date"] == "2026-12-21" and d["comparison"]["deadlines"][0]["state"] == "correct"
    assert d["result"]["verdict"] == "right"

    web.post(f"/api/documents/{id}/judge", json={"reading": d["reading"]["name"], "language": "en", "good": True})
    score = web.get("/api/scores?reader=pretend").json()["development"]
    assert score["scored"] == 1 and score["languages"]["de"]["explanations"]["part"] == 1
    side = web.get("/api/comparison").json()
    assert [(m["reader"], m["documents"]) for m in side["development"]["de"]] == [("pretend", 1)] and side["final"] == {}

    assert web.delete(f"/api/documents/{id}").status_code == 200
    left = [p for p in store.private.rglob("*") if id in str(p)]
    assert left == [] and web.get(f"/api/documents/{id}").status_code == 404


def test_same_file_twice_and_wrong_files_are_refused(web):
    assert upload(web).status_code == 200
    assert "already added" in upload(web).json()["detail"]
    bad = web.post("/api/documents", files=[("files", ("letter.pdf", b"<html><script>alert(1)</script>"))], data={"language": "de"})
    assert bad.status_code == 400


def test_answers_written_after_reading_do_not_count(web):
    id = upload(web).json()["id"]
    web.post("/api/read", json={"ids": [id], "reader": "pretend"})
    wait(web)
    web.put(f"/api/documents/{id}/answers", json=ANSWERS)
    score = web.get("/api/scores?reader=pretend").json()["development"]
    assert (score["scored"], score["left_out"]) == (0, 1)
    assert web.get("/api/comparison").json()["development"] == {}
    web.put(f"/api/documents/{id}/answers", json=ANSWERS)  # saving again does not clean it
    assert web.get("/api/scores?reader=pretend").json()["development"]["left_out"] == 1


def test_final_documents_stay_unread_until_opened(web):
    id = upload(web, set="final").json()["id"]
    web.put(f"/api/documents/{id}/answers", json=ANSWERS)
    assert "final test" in web.post("/api/read", json={"ids": [id], "reader": "pretend"}).json()["detail"]
    web.post("/api/final-test")
    assert web.post("/api/read", json={"ids": [id], "reader": "pretend"}).status_code == 200
    wait(web)
    moved = web.patch(f"/api/documents/{id}", json={"set": "development"})
    assert moved.status_code == 400


def test_real_document_is_refused_for_an_outside_model(web, monkeypatch):
    monkeypatch.setattr(ServerReader, "ask", lambda *a, **k: pytest.fail("The document left the computer"))
    id = upload(web).json()["id"]
    answer = web.post("/api/read", json={"ids": [id], "reader": "outside"})
    assert answer.status_code == 400 and "outside service" in answer.json()["detail"]
    assert web.get("/api/state").json()["jobs"] == []


def test_other_websites_cannot_reach_the_workbench(web):
    assert web.get("/api/state", headers={"Host": "evil.example"}).status_code == 403
    assert web.post("/api/final-test", headers={"X-Helo": ""}).status_code == 403
    assert "default-src 'self'" in web.get("/").headers["content-security-policy"]


def test_private_folder_may_not_be_in_the_repository():
    with pytest.raises(StoreError):
        Store(REPOSITORY / "private")


def test_ids_cannot_leave_the_folder(store):
    for id in ("../x", "de-001/../..", "", "s-../../x"):
        with pytest.raises(KeyError):
            store.get(id)


def test_the_first_letters_can_be_read_and_later_ones_are_kept_aside(store):
    for i in range(10):
        store.add([photo(i * 11)], {"language": "en"})
    assert [d.meta["set"] for d in store.documents() if not d.sample] == ["development"] * 8 + ["final"] * 2
    assert store.suggest_set("de") == "development"  # each language has its own share


def test_a_closed_letter_can_be_unlocked_until_it_is_read(web):
    id = upload(web, set="final", arrival_date="2026-12-10").json()["id"]
    assert web.get(f"/api/documents/{id}").json()["state"] == "locked"
    assert web.patch(f"/api/documents/{id}", json={"set": "development"}).status_code == 200
    d = web.get(f"/api/documents/{id}").json()
    assert d["state"] != "locked" and d["arrival_date"]  # nothing else changed
    assert web.post("/api/read", json={"ids": [id], "reader": "pretend"}).status_code == 200
    wait(web)
    assert web.patch(f"/api/documents/{id}", json={"set": "final"}).status_code == 400


# --- Scoring -------------------------------------------------------------------------

LABEL = {"type": "invoice", "sender": "Stadtwerke Musterstadt", "amounts": [{"value": 80.0}],
         "deadlines": [{"action": "pay", "date": "2026-12-21", "critical": True}]}


def reading(*deadlines, **more):
    return {"type": "invoice", "facts": [{"kind": "sender", "value": "Stadtwerke Musterstadt"}, {"kind": "amount", "value": "80.00 EUR"}],
            "needs_confirmation": False, "error": None, "deadlines": [{"action": "pay", "date": d, "certain": c} for d, c in deadlines], **more}


def test_scores_follow_the_definitions():
    right = compare(LABEL, reading(("2026-12-21", True)))
    unsure = compare(LABEL, reading(("2026-12-20", False)))
    wrong = compare(LABEL, reading(("2026-12-28", True)))
    silent = compare(LABEL, reading())
    assert [o.deadlines[0]["state"] for o in (right, unsure, wrong, silent)] == ["correct", "uncertain", "missed", "missed"]
    assert [len(o.wrong_certain) for o in (right, unsure, wrong, silent)] == [0, 0, 1, 0]
    m = measure([right, unsure, wrong, silent])
    assert (m["critical"]["part"], m["critical"]["met"], m["wrong_certain"]["met"]) == (2, False, False)


def test_a_failed_reading_counts_against_the_score():
    m = measure([compare(LABEL, {"error": "No text", "facts": [], "deadlines": []})])
    assert m["failed"] == 1 and not m["critical"]["met"] and not m["details"]["met"]


def test_nothing_measured_is_not_a_pass():
    m = measure([])
    assert all(m[k]["met"] is None for k in ("critical", "wrong_certain", "details", "confirm", "explanations"))
