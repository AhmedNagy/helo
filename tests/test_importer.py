"""Moving “My letters” from the workbench into the database, with an invented letter in a temporary private folder."""

from pathlib import Path

import pytest

from database import household
from evaluation.store import Store
from helo.app import store
from helo.app.cache import Cache
from helo.app.importer import import_letters

PDF = (Path(__file__).parent.parent / "samples" / "s-de-01" / "original.pdf").read_bytes()
pytestmark = pytest.mark.usefixtures("clean")


@pytest.fixture
def workbench(tmp_path):
    source = Store(tmp_path / "private", samples=tmp_path / "no-samples", sample_work=tmp_path / "no-work")
    mine = source.add([PDF], {"language": "de", "set": "household", "arrival_date": "2026-12-10", "title": "Bill"})
    source.add([PDF + b"test"], {"language": "de", "set": "development"})  # a test letter stays in the workbench
    mine.save_reading({"reader": {"id": "unsloth/Qwen", "name": "Qwen", "version": "1", "local": True}, "pipeline": "14", "prompt": "1",
                       "read_at": "2026-12-18T10:00:00", "arrival_date": "2026-12-10", "served_date": None, "steps": [], "error": None,
                       "facts": [], "deadlines": [{"action": "pay", "date": "2027-01-15", "certain": True, "critical": True, "rule": None}],
                       "detailed": {"en": {"sections": []}}, "judged": {"en": True}})
    source.update(mine.id, {"confirmed": {"pay:2027-01-15": "2027-01-15", "reply:2027-01-01": "2027-01-01"}, "done": True})
    return source


def test_my_letters_move_over_with_readings_and_answers(db, admin_url, workbench, tmp_path):
    home, user = household(admin_url, "home", "home")
    before = sorted((p.relative_to(workbench.private), p.read_bytes()) for p in workbench.private.rglob("*") if p.is_file())
    said = []
    counts = import_letters(db, Cache(tmp_path / "data"), home, user, workbench, say=said.append)
    assert counts == {"added": 1, "skipped": 0, "readings": 1}
    assert any("no longer matches" in s for s in said)  # an answer for a date Helo did not read is not invented
    with db.household(home) as conn:
        [letter] = store.documents(conn, "unsloth/Qwen", ("14", "1"))
        shown = store.shown_reading(conn, letter["id"], "unsloth/Qwen")
    assert (letter["title"], letter["done"], str(letter["arrival_date"])) == ("Bill", True, "2026-12-10")
    assert letter["result"]["deadlines"][0]["answer"].isoformat() == "2027-01-15"
    assert shown["detailed"] == {"en": {"sections": []}} and "judged" not in shown["result"]
    again = import_letters(db, Cache(tmp_path / "data"), home, user, workbench, say=said.append)
    assert again == {"added": 0, "skipped": 1, "readings": 0}
    assert sorted((p.relative_to(workbench.private), p.read_bytes()) for p in workbench.private.rglob("*") if p.is_file()) == before
