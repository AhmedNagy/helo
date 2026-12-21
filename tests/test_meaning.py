"""Search by meaning (R18, R19): passages, their vectors, and finding letters near a question, with a stand-in model."""

import math
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from database import household
from helo.app import queue, store, worker as worker_module
from helo.app.auth import Person
from helo.app.cache import Cache
from helo.app.server import create_app
from helo.app.worker import Worker
from helo.reading import meaning
from helo.reading.models import Reader
from helo.reading.pages import Page

PDF = (Path(__file__).parent.parent / "samples" / "s-de-01" / "original.pdf").read_bytes()
FAKE = Reader("unsloth/Qwen4-35B-A3B-MLX-4bit", "Stand-in", "1", True, 10_000)
TOPICS = ["steuer", "miete", "schule", "strom", "tax", "rent"]
SAME = {"tax": "steuer", "rent": "miete"}  # the stand-in places a word and its translation together


class StandIn:
    """Places a text by the topics it names: texts about the same topic come close, as with a real model."""

    model = "stand-in@1"

    def __init__(self):
        self.calls: list[list[str]] = []

    def embed(self, texts):
        self.calls.append(list(texts))
        out = []
        for text in texts:
            v = [0.0] * meaning.DIMENSIONS
            low = text.casefold()
            for i, topic in enumerate(TOPICS):
                if topic in low:
                    v[TOPICS.index(SAME.get(topic, topic))] += 1
            v[-1] = 0.3  # something in common, as real texts have
            norm = math.sqrt(sum(x * x for x in v))
            out.append([x / norm for x in v])
        return out

    def close(self):
        pass


def letter(conn, text, content=b"", sender="Muster GmbH"):
    id = store.add_document(conn, [store.Upload(PDF + content + text.encode())], language="de")["id"]
    result = {"reader": {"id": FAKE.id, "name": "m", "version": "1", "local": True}, "pipeline": "15", "prompt": "1",
              "read_at": "2026-12-19T10:00:00", "steps": [], "error": None, "type": "invoice", "deadlines": [],
              "facts": [{"id": 0, "kind": "sender", "value": sender, "page": 1, "source_text": sender, "certain": True, "found_by": "model"}]}
    store.save_reading(conn, id, result, [Page(1, "page-1.jpg", 100, 100, [{"text": text, "confidence": 1, "box": [0, 0, 1, 1]}], "file")])
    return id


def index(conn, id, embedder, model=None):
    pages = [(p["number"], p["text"]) for p in conn.execute("SELECT number, text FROM pages WHERE document_id = %s", [id])]
    passages = meaning.cut(pages)
    store.save_passages(conn, id, model or embedder.model, passages, embedder.embed([p.text for p in passages]))


# --- Cutting pages into passages --------------------------------------------------------------------------------------

def test_passages_end_after_a_sentence_overlap_and_point_to_their_place():
    text = " ".join(f"Satz {i} sagt etwas über die Frist und den Betrag." for i in range(40))
    passages = meaning.cut([(1, text), (2, "   "), (3, "Kurz.")])
    first = [p for p in passages if p.page == 1]
    assert len(first) > 2 and [p.page for p in passages] == [1] * len(first) + [3]
    assert [p.number for p in passages] == list(range(len(passages)))
    for p in first:
        assert text[p.start:p.start + len(p.text)] == p.text and len(p.text) <= meaning.PASSAGE
        assert p.text.startswith("Satz") and p.text.endswith(".")  # whole sentences
    assert passages[1].start < passages[0].start + len(passages[0].text)  # they overlap
    assert passages[-1].text == "Kurz."


def test_arabic_sentences_and_long_words_are_cut_without_losing_text():
    arabic = "يرجى دفع المبلغ قبل نهاية الشهر؟ " * 40
    passages = meaning.cut([(1, arabic), (2, "x" * 2000)])
    assert all(p.text for p in passages)
    joined = " ".join(arabic.split())
    assert all(joined[p.start:p.start + len(p.text)] == p.text for p in passages if p.page == 1)
    assert sum(len(p.text) for p in passages if p.page == 2) >= 2000


def test_the_model_is_taken_only_from_the_projects_models_folder_at_the_pinned_version(tmp_path, monkeypatch):
    monkeypatch.setenv("HELO_MODELS", str(tmp_path))
    own = tmp_path / "bge-m3"
    own.mkdir()
    for name in meaning._FILES:
        (own / name).write_text("x")
    assert meaning.folder() is None  # without REVISION
    (own / "REVISION").write_text("0" * 40)
    assert meaning.folder() is None  # another version
    (own / "REVISION").write_text(meaning.REVISION + "\n")
    assert meaning.folder() == own
    (own / "pytorch_model.bin").unlink()
    assert meaning.folder() is None  # incomplete


# --- The database -----------------------------------------------------------------------------------------------------

@pytest.fixture
def home(admin_url, clean):
    return household(admin_url, "home", "home")


def test_a_question_finds_letters_close_in_meaning_with_their_passage_and_page(db, home):
    embedder = StandIn()
    with db.household(home[0]) as conn:
        tax = letter(conn, "Einkommensteuer für 2025. Gegen diesen Bescheid ist der Einspruch gegeben.")
        rent = letter(conn, "Ihre Miete steigt ab März um 53 Euro.", b"rent")
        index(conn, tax, embedder)
        index(conn, rent, embedder)
        [found] = store.search_meaning(conn, embedder.embed(["When is the tax due?"])[0], embedder.model, FAKE.id)
    assert found["id"] == tax and found["passage"]["page"] == 1 and "Einspruch" in found["passage"]["text"]
    assert found["sender"] == "Muster GmbH" and 0.5 <= found["close"] <= 1


def test_vectors_of_another_model_are_never_compared(db, home):
    embedder = StandIn()
    with db.household(home[0]) as conn:
        tax = letter(conn, "Einkommensteuer für 2025.")
        index(conn, tax, embedder, model="older@0")
        assert store.search_meaning(conn, embedder.embed(["tax"])[0], embedder.model, FAKE.id) == []
        assert [d["id"] for d in store.without_meaning(conn, embedder.model)] == [tax]
        index(conn, tax, embedder)
        assert store.without_meaning(conn, embedder.model) == []
        assert [d["id"] for d in store.search_meaning(conn, embedder.embed(["tax"])[0], embedder.model, FAKE.id)] == [tax]


def test_new_pages_remove_the_old_passages(db, home):
    embedder = StandIn()
    with db.household(home[0]) as conn:
        id = letter(conn, "Einkommensteuer für 2025.")
        index(conn, id, embedder)
        result = conn.execute("SELECT result FROM readings WHERE document_id = %s", [id]).fetchone()["result"]
        store.save_reading(conn, id, result, [Page(1, "page-1.jpg", 100, 100, [{"text": "Neue Seite", "confidence": 1, "box": [0, 0, 1, 1]}], "file")])
        assert conn.execute("SELECT count(*) AS n FROM passages").fetchone()["n"] == 0


def test_another_households_passages_are_never_found(db, admin_url, home):
    embedder = StandIn()
    with db.household(home[0]) as conn:
        index(conn, letter(conn, "Einkommensteuer für 2025."), embedder)
    other, _ = household(admin_url, "other", "other")
    with db.household(other) as conn:
        assert store.search_meaning(conn, embedder.embed(["Steuer"])[0], embedder.model, FAKE.id) == []
        assert conn.execute("SELECT count(*) AS n FROM passages").fetchone()["n"] == 0


# --- The worker and the server ----------------------------------------------------------------------------------------

def reading(files, folder, reader, **_):
    return {"reader": {"id": reader.id, "name": reader.name, "version": "1", "local": True}, "pipeline": "15", "prompt": "1",
            "read_at": "2026-12-18T10:00:00", "arrival_date": None, "served_date": None, "steps": [], "error": None, "seconds": 1.0,
            "type": "tax_notice", "facts": [], "deadlines": [], "explanations": {}}


def test_after_reading_the_worker_makes_the_letters_vectors(db, home, tmp_path, monkeypatch):
    monkeypatch.setattr(worker_module, "read_document", reading)
    embedder = StandIn()
    work = Worker(db, Cache(tmp_path / "data"), lambda: [FAKE], embedder, lambda: True)
    with db.household(home[0]) as conn:
        id = store.add_document(conn, [store.Upload(PDF)], language="de")["id"]
        queue.add(conn, id, "read", FAKE.id, ["en"])
    assert work.run_once()  # the reading
    with db.household(home[0]) as conn:
        assert queue.active(conn) == []  # vectors are made quietly: no "reading" shown for them
        assert conn.execute("SELECT kind, reader FROM jobs WHERE state = 'waiting'").fetchone() == {"kind": "meaning", "reader": "stand-in@1"}
    assert work.run_once() and not work.run_once()
    with db.household(home[0]) as conn:
        rows = conn.execute("SELECT model, page FROM passages WHERE document_id = %s", [id]).fetchall()
    assert rows and {r["model"] for r in rows} == {"stand-in@1"} and embedder.calls


def test_without_the_model_reading_queues_no_vectors(db, home, tmp_path, monkeypatch):
    monkeypatch.setattr(worker_module, "read_document", reading)
    work = Worker(db, Cache(tmp_path / "data"), lambda: [FAKE], StandIn(), lambda: False)
    with db.household(home[0]) as conn:
        id = store.add_document(conn, [store.Upload(PDF)], language="de")["id"]
        queue.add(conn, id, "read", FAKE.id, ["en"])
    assert work.run_once() and not work.run_once()


@pytest.fixture
def client(db, home, tmp_path):
    embedder = StandIn()
    app = create_app(db, Cache(tmp_path / "data"), acting_as=Person(home[0], home[1], "Home", "home"), port=8400, work=False,
                     readers=lambda: [FAKE], embedder=embedder, can_embed=lambda: True)
    with TestClient(app, base_url="http://localhost:8400", headers={"X-Helo": "1"}) as c:
        yield c, embedder


def test_search_shows_word_matches_first_then_letters_close_in_meaning(client, db, home):
    c, embedder = client
    with db.household(home[0]) as conn:
        tax = letter(conn, "Einkommensteuer für 2025. Einspruch innerhalb eines Monats.")
        rent = letter(conn, "Ihre Miete steigt. Tax office nicht beteiligt.", b"rent")
        index(conn, tax, embedder)
        index(conn, rent, embedder)
    found = c.get("/api/search", params={"q": "tax office"}).json()
    assert [(r["id"], r["by"]) for r in found] == [(str(rent), "words"), (str(tax), "meaning")]
    assert found[1]["passage"]["page"] == 1


def test_one_word_and_filters_search_by_words_only(client, db, home):
    c, embedder = client
    with db.household(home[0]) as conn:
        index(conn, letter(conn, "Einkommensteuer für 2025."), embedder)
    embedder.calls.clear()
    assert c.get("/api/search", params={"q": "tax"}).json() == []
    assert c.get("/api/search", params={"q": "tax notice", "type": "invoice"}).json() == []
    assert embedder.calls == []


def test_the_overview_queues_vectors_for_letters_read_before_the_model_came(client, db, home):
    c, _ = client
    with db.household(home[0]) as conn:
        id = letter(conn, "Einkommensteuer für 2025.")
    c.get("/api/documents")
    c.get("/api/documents")  # the second visit queues nothing twice
    with db.household(home[0]) as conn:
        jobs = conn.execute("SELECT document_id, kind FROM jobs WHERE state = 'waiting'").fetchall()
    assert jobs == [{"document_id": id, "kind": "meaning"}]
