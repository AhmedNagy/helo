"""Documents from upload to deletion, the final test, and who may reach the server. Uses a pretend model."""

import io
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from evaluation.score import compare, measure
from evaluation.store import REPOSITORY, Store, StoreError
from evaluation.workbench import server
from evaluation.workbench.access import Access, is_home_address
from helo.reading.models import Reader, ReaderError, ServerReader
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
    assert d["result"]["verdict"] == "right" and list(d["reading"]["explanations"]) == ["en"]  # English only, unless chosen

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


# --- Other devices in the home network -------------------------------------------------------------

@pytest.fixture
def phone(store, monkeypatch):
    monkeypatch.setattr(server, "available_readers", lambda: ([LOCAL], []))
    access = Access("192.168.1.5", 8321)
    app = server.create_app(store, 8321, access=access)
    return access, lambda **k: TestClient(app, **{"base_url": access.url, "headers": {"X-Helo": "1"}, "client": ("192.168.1.9", 5000)} | k)


def test_other_devices_see_nothing_without_the_code(phone):
    access, device = phone
    web = device()
    assert web.get("/", follow_redirects=False).headers["location"] == "/sign-in" and web.get("/sign-in").status_code == 200
    for path in ("/api/state", "/api/documents/de-001/pages/1", "/app.js", "//api/state", "/sign-in/../api/state"):
        assert web.get(path).status_code in (401, 404), path
    assert upload(web).status_code == 401 and web.delete("/api/documents/de-001").status_code == 401
    # Pretending to visit the computer itself, or to be forwarded by it, does not help
    assert web.get("/api/state", headers={"Host": "localhost:8321", "X-Forwarded-For": "127.0.0.1"}).status_code == 401
    assert web.get("/api/state", headers={"Cookie": f"{access.cookie}=guess"}).status_code == 401
    assert device(client=("127.0.0.1", 5000), base_url="http://localhost:8321").get("/api/state").status_code == 200


def test_the_code_opens_the_workbench_for_one_device(phone):
    access, device = phone
    web = device()
    assert web.post("/api/sign-in", json={"code": "wrong"}).status_code == 403
    answer = web.post("/api/sign-in", json={"code": f" {access.code.upper()} "})
    assert answer.status_code == 200 and "HttpOnly" in answer.headers["set-cookie"] and "strict" in answer.headers["set-cookie"].lower()
    assert web.get("/api/state").json()["network"] == access.url
    assert device().get("/api/state").status_code == 401


def test_codes_cannot_be_tried_endlessly(phone):
    access, device = phone
    web = device()
    assert [web.post("/api/sign-in", json={"code": "ü"}).status_code for _ in range(6)] == [403] * 5 + [429]
    assert web.post("/api/sign-in", json={"code": access.code}).status_code == 429
    assert Access("192.168.1.5", 1).code != access.code


def test_only_home_addresses_are_offered():
    assert all(map(is_home_address, ["192.168.1.20", "10.0.0.2", "172.16.4.4"]))
    assert not any(map(is_home_address, ["8.8.8.8", "127.0.0.1", "169.254.1.1", "0.0.0.0", "", "192.0.2.1"]))


def test_the_languages_of_the_explanation_can_be_chosen(web):
    id = upload(web).json()["id"]
    web.put(f"/api/documents/{id}/answers", json=ANSWERS)
    for bad in ([], ["fr"], "en", [["en"]]):
        assert web.post("/api/read", json={"ids": [id], "reader": "pretend", "explain_in": bad}).status_code == 400
    assert web.post("/api/read", json={"ids": [id], "reader": "pretend", "explain_in": ["ar", "de"]}).status_code == 200
    wait(web)
    assert list(web.get(f"/api/documents/{id}?reader=pretend").json()["reading"]["explanations"]) == ["de", "ar"]


def test_the_detailed_explanation_is_written_on_request(web, store, monkeypatch):
    from evaluation import jobs

    id = upload(web).json()["id"]
    web.put(f"/api/documents/{id}/answers", json=ANSWERS)
    ask = lambda **k: web.post(f"/api/documents/{id}/detail", json={"reader": "pretend", "language": "en"} | k)
    assert ask().status_code == 400  # not read yet
    web.post("/api/read", json={"ids": [id], "reader": "pretend"})
    wait(web)
    assert ask(language="fr").status_code == 400 and ask(reader="outside").status_code == 400
    written = {"sections": [], "missed": [], "seconds": 1.0}
    monkeypatch.setattr(jobs, "load_pages", lambda files, folder: [])
    monkeypatch.setattr(jobs, "explain_in_detail", lambda *a: written)
    assert ask().status_code == 200
    wait(web)
    reading = lambda: web.get(f"/api/documents/{id}?reader=pretend").json()["reading"]
    assert reading()["detailed"] == {"en": written} and reading()["explanations"]["en"]["summary"]

    def fails(*a):
        raise ReaderError("Too hard.")
    monkeypatch.setattr(jobs, "explain_in_detail", fails)
    ask(), ask(language="de")
    wait(web)
    assert reading()["detailed"] == {"en": written, "de": {"error": "Too hard."}}  # an error never replaces an explanation


# --- The simple page -------------------------------------------------------------------------------

def test_letters_of_the_simple_page_are_read_at_once_and_never_scored(web, store):
    id = upload(web, set="household").json()["id"]
    before = web.get("/api/state").json()["collection"]
    assert before["total"] == 0 and store.get(id).meta["set"] == "household"
    d = next(x for x in web.get("/api/state?reader=simple").json()["documents"] if x["id"] == id)
    assert d["state"] == "ready"
    assert web.post("/api/read", json={"ids": [id], "reader": "pretend"}).status_code == 200
    wait(web)
    assert next(x for x in web.get("/api/state?reader=simple").json()["documents"] if x["id"] == id)["state"] == "read"
    assert web.get("/api/scores?reader=pretend").json()["development"]["scored"] == 0


def test_a_confirmed_date_is_kept_beside_the_one_helo_read(web):
    id = upload(web, set="household").json()["id"]
    change = lambda body: web.patch(f"/api/documents/{id}", json=body)
    assert change({"confirmed": {"pay:2027-01-14": "2027-01-12"}, "done": True}).status_code == 200
    d = web.get(f"/api/documents/{id}").json()
    assert d["confirmed"] == {"pay:2027-01-14": "2027-01-12"} and d["done"] is True
    change({"confirmed": {"pay:2027-01-14": None}})
    assert web.get(f"/api/documents/{id}").json()["confirmed"] == {}
    for wrong in ({"<b>": "2027-01-12"}, {"pay:2027-01-14": "soon"}, ["pay"]):
        assert change({"confirmed": wrong}).status_code == 400


def test_letters_are_shown_by_the_family_app_only(web, phone):
    """The workbench is the test tool. Its own page for letters was a second interface (D76)."""
    assert web.get("/letters").status_code == web.get("/letters.html").status_code == 404
    _, device = phone
    assert device().get("/letters").status_code == 401


def test_the_demo_folder_is_deleted_when_the_program_is_stopped(tmp_path):
    import os
    import signal
    import subprocess
    import sys
    import time
    code = "import time; from evaluation.cli import demo_folder\nwith demo_folder() as t: print(t, flush=True); time.sleep(30)"
    run = lambda: subprocess.Popen([sys.executable, "-c", code], cwd=REPOSITORY, env=os.environ | {"TMPDIR": str(tmp_path)}, stdout=subprocess.PIPE, text=True)
    stopped, killed = run(), run()
    a, b = Path(stopped.stdout.readline().strip()), Path(killed.stdout.readline().strip())
    assert a.exists() and b.exists()
    stopped.send_signal(signal.SIGTERM), stopped.wait(10)
    assert not a.exists()
    killed.kill(), killed.wait(10)
    assert b.exists()
    third = run()
    c = Path(third.stdout.readline().strip())
    assert not b.exists() and c.exists()
    third.terminate(), third.wait(10)


def test_the_usual_model_is_used_unless_another_one_is_named(web, store, monkeypatch):
    id = upload(web, set="household").json()["id"]
    assert web.get("/api/state").json()["default_reader"] is None  # missing here, and no weaker model takes its place
    answer = web.post("/api/read", json={"ids": [id]})
    assert answer.status_code == 400 and "not available" in answer.json()["detail"]
    monkeypatch.setenv("HELO_READER", "pretend")
    assert web.get("/api/state").json()["reader"] == web.get("/api/state").json()["default_reader"] == "pretend"
    assert web.post("/api/read", json={"ids": [id]}).status_code == 200
    wait(web)
    assert store.get(id).reading()["reader"]["id"] == "pretend"


def test_the_simple_page_shows_the_usual_model_first(web, store, monkeypatch):
    monkeypatch.setenv("HELO_READER", "usual")
    id = upload(web, set="household").json()["id"]
    d, shown = store.get(id), lambda: web.get(f"/api/documents/{id}?reader=simple").json()["reading"]["reader"]["id"]
    base = {"error": None, "pipeline": "x", "prompt": "x", "facts": [], "type": "other", "deadlines": []}
    d.save_reading(base | {"reader": {"id": "other"}})
    assert shown() == "other"  # better than nothing
    d.save_reading(base | {"reader": {"id": "usual"}})
    d.save_reading(base | {"reader": {"id": "other"}})
    assert shown() == "usual"


def test_two_readings_that_differ_are_both_shown(web, store, monkeypatch):
    monkeypatch.setenv("HELO_READER", "thorough")
    id = upload(web, set="household").json()["id"]
    d = store.get(id)
    base = {"error": None, "pipeline": "x", "prompt": "x", "facts": [], "type": "invoice", "arrival_date": None, "served_date": None}
    due = lambda day: {"action": "pay", "date": day, "certain": True, "critical": True}
    d.save_reading(base | {"reader": {"id": "quick"}, "deadlines": [due("2027-01-10"), due("2027-01-20")]})
    d.save_reading(base | {"reader": {"id": "thorough"}, "deadlines": [due("2027-01-20")]})
    assert web.get(f"/api/documents/{id}?reader=simple").json()["reading"]["also_found"] == [{"action": "pay", "date": "2027-01-10"}]
    d.save_reading(base | {"reader": {"id": "thorough"}, "error": "broken", "deadlines": []})  # a failed reading hides nothing
    assert web.get(f"/api/documents/{id}?reader=simple").json()["reading"]["error"] is None
    web.patch(f"/api/documents/{id}", json={"arrival_date": "2027-01-02"})  # the old readings did not know this
    assert web.get(f"/api/documents/{id}?reader=simple").json()["reading"]["also_found"] == []


def test_a_request_without_a_date_reaches_the_overview(web, store, monkeypatch):
    monkeypatch.setenv("HELO_READER", "usual")
    id = upload(web, set="household").json()["id"]
    point = lambda kind, text: {"kind": kind, "text": text, "doubts": [], "page": 1, "boxes": [], "source_text": ""}
    reading = {"error": None, "pipeline": "x", "prompt": "x", "facts": [{"kind": "request", "page": 1}], "type": "information", "deadlines": [], "reader": {"id": "usual"}}
    def shown(*points):
        store.get(id).save_reading(reading | {"explanations": {"en": {"important": {"points": list(points), "left_out": []}}}})
        d = next(x for x in web.get("/api/state?reader=simple").json()["documents"] if x["id"] == id)
        return d["result"]["headline"], d["result"]["asks"]
    assert shown(point("danger", "It can burn."), point("do", "Stop using it.")) == ("It can burn.", "Stop using it.")
    assert shown(point("danger", "A probation period applies.")) == ("A probation period applies.", None)
    assert shown() == (None, None)
    reading["facts"] = []
    assert shown(point("do", "A second job needs consent.")) == ("A second job needs consent.", None)


def test_a_request_that_stands_nowhere_in_the_letter_is_marked(tmp_path, monkeypatch):
    from helo.reading import pipeline
    from helo.reading.explain import UNBACKED

    class Contract(Reader):
        def ask(self, instructions, prompt, schema, max_tokens):
            if "summary" in schema["properties"]:
                return {"summary": "The company sends a contract.", "request": "The letter asks the reader to sign the contract."}
            return {"type": "contract", "sender": "Beispiel Handel GmbH", "recipient": "", "printed_date": "04.12.2026", "amounts": [], "deadlines": [], "request": REQUEST[0]}

    def problems(*lines):
        page = Page(1, "p", 60, 80, [{"text": t, "confidence": 1.0, "box": [0.1, i / 10, 0.5, 0.05]} for i, t in enumerate(["Beispiel Handel GmbH", "04.12.2026", "Arbeitsvertrag", *lines])], "file")
        monkeypatch.setattr(pipeline, "load_pages", lambda files, folder: [page])
        out = pipeline.read_document([], tmp_path, Contract("c", "C", "1", True, 5000), arrived=None, served=None, invented=True, redacted=False)
        assert out["error"] is None
        return out["explanations"]["en"]["problems"]

    REQUEST = [""]
    assert UNBACKED in problems("Das Arbeitsverhältnis beginnt am 01.02.2027.")
    assert UNBACKED in problems("Sie können bis zum 31.12.2026 kündigen.")  # possible, not asked
    REQUEST[0] = "Bitte unterschreiben Sie den Vertrag."
    assert UNBACKED not in problems("Bitte unterschreiben Sie den Vertrag.")


def test_the_lines_of_the_letter_can_be_picked_for_the_answers(web):
    id = upload(web).json()["id"]
    page, = web.get(f"/api/documents/{id}").json()["pages"]
    assert page["text_from"] == "file"
    line = next(l for l in page["lines"] if l["text"] == TEXT[3])
    assert line["dates"] == [{"date": "2026-12-21", "doubt": None}] and line["amounts"] == ["80.00"]


def test_days_can_be_counted_while_writing_the_answers(web):
    assert web.get("/api/count", params={"start": "2027-01-02", "number": 2, "unit": "weeks"}).json()["next_working"] == "2027-01-18"
    wrong = web.get("/api/count", params={"start": "2027-01-02", "number": 2, "unit": "years"})
    assert wrong.status_code == 400 and "days, weeks or months" in wrong.json()["detail"]
    assert web.get("/api/count", params={"start": "soon", "number": 2, "unit": "weeks"}).json()["detail"] == "Choose the day to count from."
