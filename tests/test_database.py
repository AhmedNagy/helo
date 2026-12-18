"""The database keeps households apart by itself (rule 9), and keeps what must not change unchanged (R3, R21, rule 6)."""

from datetime import date, timedelta
from pathlib import Path

import psycopg
import pytest
from psycopg import errors

from database import household
from helo.app import queue, store
from helo.db import Database, DatabaseError
from helo.db.migrate import migrate, migrations

PDF = (Path(__file__).parent.parent / "samples" / "s-de-01" / "original.pdf").read_bytes()
pytestmark = pytest.mark.usefixtures("clean")


def letter(conn, content: bytes = PDF, **more) -> dict:
    return store.add_document(conn, [store.Upload(content, "letter.pdf")], language="de", **more)


def result(deadlines=(("pay", "2027-01-15", True),), sender="Muster GmbH", reader="unsloth/Qwen", error=None, read_at="2026-12-18T10:00:00"):
    return {"reader": {"id": reader, "name": "Qwen", "version": "1", "local": True}, "pipeline": "14", "prompt": "1", "read_at": read_at,
            "arrival_date": None, "served_date": None, "steps": [], "error": error, "seconds": 3.0, "type": "invoice",
            "facts": [{"id": 0, "kind": "sender", "value": sender, "detail": "", "page": 1, "boxes": [], "source_text": sender, "certain": True, "found_by": "model"},
                      {"id": 1, "kind": "request", "value": "Pay", "detail": "", "page": 1, "boxes": [], "source_text": "Bitte zahlen", "certain": True, "found_by": "model"}],
            "deadlines": [{"action": a, "date": d, "certain": c, "critical": True, "rule": None, "facts": [], "steps": [], "reasons": [], "questions": [], "possible": [d]}
                          for a, d, c in deadlines],
            "explanations": {"en": {"important": {"points": [{"kind": "do", "text": "Pay the bill."}], "left_out": []}}}}


# --- Setting up ------------------------------------------------------------------------------------------------------

def test_migrations_are_numbered_without_gaps_and_applied_once(admin_url):
    assert [m.version for m in migrations()] == list(range(1, len(migrations()) + 1))
    assert migrate(admin_url) == []  # already applied by the fixture


def test_a_changed_migration_is_refused(admin_url, tmp_path):
    first = migrations()[0]
    (tmp_path / f"{first.name}.sql").write_text(first.text + "\n-- changed\n")
    with pytest.raises(DatabaseError, match="changed after it was applied"):
        migrate(admin_url, tmp_path)


def test_helo_refuses_a_user_that_bypasses_row_security(admin_url):
    with pytest.raises(DatabaseError, match="bypasses row security"):
        Database(admin_url)  # the admin is a superuser


# --- Households are kept apart -------------------------------------------------------------------------------------

def test_a_household_sees_only_its_own_letters(db, admin_url):
    a, _ = household(admin_url, "a", "a")
    b, _ = household(admin_url, "b", "b")
    with db.household(a) as conn:
        mine = letter(conn)
    with db.household(b) as conn:
        assert conn.execute("SELECT count(*) AS n FROM documents").fetchone()["n"] == 0
        assert conn.execute("SELECT count(*) AS n FROM document_files").fetchone()["n"] == 0
        assert conn.execute("SELECT count(*) AS n FROM households").fetchone()["n"] == 1
        with pytest.raises(store.NotFound):
            store.document(conn, mine["id"])
        assert conn.execute("DELETE FROM documents WHERE id = %s", [mine["id"]]).rowcount == 0
        assert conn.execute("UPDATE documents SET title = 'x' WHERE id = %s", [mine["id"]]).rowcount == 0
        letter(conn)  # the same file in another household is no duplicate: neither may learn about the other
    with db.household(a) as conn:
        assert store.document(conn, mine["id"])["title"] == ""


def test_without_a_household_nothing_is_visible(db, admin_url):
    a, _ = household(admin_url, "a", "a")
    with db.household(a) as conn:
        letter(conn)
    with db.without_household() as conn:
        assert conn.execute("SELECT count(*) AS n FROM documents").fetchone()["n"] == 0
        with pytest.raises(errors.InsufficientPrivilege):
            conn.execute("INSERT INTO people (name) VALUES ('x')")


def test_a_row_cannot_be_written_into_another_household(db, admin_url):
    a, _ = household(admin_url, "a", "a")
    b, _ = household(admin_url, "b", "b")
    with pytest.raises(errors.InsufficientPrivilege):
        with db.household(a) as conn:
            conn.execute("INSERT INTO people (household_id, name) VALUES (%s, 'x')", [b])


def test_a_record_cannot_point_into_another_household(db, admin_url):
    a, _ = household(admin_url, "a", "a")
    b, _ = household(admin_url, "b", "b")
    with db.household(b) as conn:
        theirs = conn.execute("INSERT INTO people (name) VALUES ('x') RETURNING id").fetchone()["id"]
    with pytest.raises(errors.ForeignKeyViolation):
        with db.household(a) as conn:
            conn.execute("INSERT INTO documents (language, fingerprint, concerns) VALUES ('de', %s, %s)", ["0" * 64, theirs])


def test_jobs_of_any_household_are_claimed_in_order_and_tell_only_their_household(db, admin_url):
    a, _ = household(admin_url, "a", "a")
    b, _ = household(admin_url, "b", "b")
    with db.household(b) as conn:
        first = queue.add(conn, letter(conn)["id"], "read", "m", ["en"])
    with db.household(a) as conn:
        second = queue.add(conn, letter(conn)["id"], "read", "m", ["en"])
        assert [j["id"] for j in queue.active(conn)] == [second]
    assert queue.claim(db) == (first, b)
    assert queue.claim(db) == (second, a)
    assert queue.claim(db) is None


# --- What must not change ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("statement", [
    "UPDATE document_files SET name = 'x'",       # R3: the original stays unchanged
    "UPDATE readings SET error = 'x'",            # rule 6: what Helo read stays as it was
    "UPDATE facts SET value = 'x'",
    "DELETE FROM changes",                         # R21: corrections keep their history
    "DELETE FROM access_log",
    "INSERT INTO households (name) VALUES ('x')",  # only the admin creates households
])
def test_helo_cannot_change_what_must_stay(db, admin_url, statement):
    a, _ = household(admin_url, "a", "a")
    with pytest.raises(errors.InsufficientPrivilege):
        with db.household(a) as conn:
            conn.execute(statement)


# --- Adding and changing ---------------------------------------------------------------------------------------

def test_letters_are_numbered_per_household_and_never_twice(db, admin_url):
    a, _ = household(admin_url, "a", "a")
    b, _ = household(admin_url, "b", "b")
    with db.household(a) as conn:
        assert [letter(conn, PDF + bytes([i]))["number"] for i in range(3)] == [1, 2, 3]
        store.delete_document(conn, store.documents(conn, "m", ("", ""))[-1]["id"])
        assert letter(conn, PDF + b"x")["number"] == 4
    with db.household(b) as conn:
        assert letter(conn)["number"] == 1


def test_the_same_letter_twice_is_refused_with_its_number(db, admin_url):
    a, _ = household(admin_url, "a", "a")
    with db.household(a) as conn:
        first = letter(conn)
        with pytest.raises(store.Duplicate) as refused:
            letter(conn)
    assert (refused.value.number, refused.value.id) == (1, first["id"])


@pytest.mark.parametrize("content, more, message", [
    (b"not a letter", {}, "Only PDF"),
    (PDF, {"arrival_date": (date.today() + timedelta(days=1)).isoformat()}, "cannot be in the future"),
    (PDF, {"served_date": "31.12.2026"}, "not a valid date"),
])
def test_wrong_input_is_refused_in_plain_words(db, admin_url, content, more, message):
    a, _ = household(admin_url, "a", "a")
    with pytest.raises(store.Refused, match=message):
        with db.household(a) as conn:
            letter(conn, content, **more)


def test_changes_are_kept_with_the_value_before(db, admin_url):
    a, user = household(admin_url, "a", "a")
    with db.household(a) as conn:
        id = letter(conn, arrival_date="2026-12-10")["id"]
        assert store.change_document(conn, id, {"arrival_date": "2026-12-11", "title": ""}, user) == {"arrival_date"}
        assert store.change_document(conn, id, {"done": True}, user) == {"done"}
        rows = conn.execute("SELECT field, old_value, new_value, user_id FROM changes ORDER BY id").fetchall()
    assert rows == [{"field": "arrival_date", "old_value": "2026-12-10", "new_value": "2026-12-11", "user_id": user},
                    {"field": "done", "old_value": "false", "new_value": "true", "user_id": user}]


def test_an_answer_refers_to_a_date_helo_showed_and_keeps_its_history(db, admin_url):
    a, user = household(admin_url, "a", "a")
    with db.household(a) as conn:
        id = letter(conn)["id"]
        store.save_reading(conn, id, result(), None)
        with pytest.raises(store.Refused, match="did not show this date"):
            store.answer(conn, id, "pay:2027-02-01", "2027-02-01", user)
        store.answer(conn, id, "pay:2027-01-15", "2027-01-15", user)
        store.answer(conn, id, "pay:2027-01-15", "2027-01-14", user)
        store.answer(conn, id, "pay:2027-01-15", None, user)
        assert store.answers_by_document(conn) == {}
        history = conn.execute("SELECT old_value, new_value FROM changes WHERE field = 'answer' ORDER BY id").fetchall()
    assert [(h["old_value"], h["new_value"]) for h in history] == [(None, "2027-01-15"), ("2027-01-15", "2027-01-14"), ("2027-01-14", None)]


# --- Readings ---------------------------------------------------------------------------------------------------------

def test_the_overview_shows_the_usual_models_reading_with_answers(db, admin_url):
    a, user = household(admin_url, "a", "a")
    with db.household(a) as conn:
        id = letter(conn)["id"]
        store.save_reading(conn, id, result(reader="unsloth/Qwen"), None)
        store.save_reading(conn, id, result(reader="other", sender="Other GmbH", read_at="2026-12-18T11:00:00"), None)  # newer, other model
        store.save_reading(conn, id, result(reader="unsloth/Qwen", error="No text", read_at="2026-12-18T12:00:00"), None)  # newer, failed
        store.answer(conn, id, "pay:2027-01-15", "2027-01-16", user)
        [shown] = store.documents(conn, "unsloth/Qwen", ("14", "1"))
    assert shown["result"]["sender"] == "Muster GmbH" and shown["result"]["old"] is False
    assert shown["result"]["asks"] == "Pay the bill."
    assert shown["result"]["deadlines"] == [{"key": "pay:2027-01-15", "action": "pay", "date": date(2027, 1, 15), "certain": True,
                                             "critical": True, "answer": date(2027, 1, 16)}]


def test_dates_another_model_found_are_shown_beside(db, admin_url):
    a, _ = household(admin_url, "a", "a")
    with db.household(a) as conn:
        id = letter(conn)["id"]
        store.save_reading(conn, id, result(), None)
        store.save_reading(conn, id, result(reader="other", deadlines=[("pay", "2027-01-15", True), ("reply", "2027-01-10", False)]), None)
        shown = store.shown_reading(conn, id, "unsloth/Qwen")
        assert store.also_found(conn, id, shown) == [{"action": "reply", "date": date(2027, 1, 10)}]


def test_deleting_a_letter_removes_everything_derived_but_not_the_log(db, admin_url):
    a, user = household(admin_url, "a", "a")
    with db.household(a) as conn:
        id = letter(conn)["id"]
        reading = store.save_reading(conn, id, result(), None)
        store.save_detail(conn, reading, "en", {"sections": []})
        store.answer(conn, id, "pay:2027-01-15", "2027-01-15", user)
        queue.add(conn, id, "read", "m", ["en"])
        store.delete_document(conn, id, user)
        left = {t: conn.execute(f"SELECT count(*) AS n FROM {t}").fetchone()["n"]
                for t in ("documents", "document_files", "readings", "facts", "deadlines", "detailed_explanations", "answers", "changes", "jobs")}
        assert set(left.values()) == {0}
        assert conn.execute("SELECT action FROM access_log WHERE document_id = %s ORDER BY id DESC LIMIT 1", [id]).fetchone()["action"] == "document.delete"


def test_a_household_can_be_deleted_with_everything(db, admin_url):
    a, _ = household(admin_url, "a", "a")
    with db.household(a) as conn:
        letter(conn)
        conn.execute("DELETE FROM households")
    with psycopg.connect(admin_url) as conn:
        assert conn.execute("SELECT count(*) FROM helo.documents").fetchone()[0] == 0
        assert conn.execute("SELECT count(*) FROM helo.users").fetchone()[0] == 0


# --- The queue ------------------------------------------------------------------------------------------------------------

def test_a_letter_is_queued_once_and_a_stopped_job_comes_back(db, admin_url):
    a, _ = household(admin_url, "a", "a")
    with db.household(a) as conn:
        id = letter(conn)["id"]
        job = queue.add(conn, id, "read", "m", ["en"])
        assert queue.add(conn, id, "read", "m", ["de"]) is None
        assert queue.add(conn, id, "detail", "m", ["en"]) is not None
    assert queue.claim(db)[0] == job
    with db.household(a) as conn:
        later = queue.add(conn, id, "read", "m", ["en"])  # a date changed while it was read: it must be read again
        assert later is not None
        conn.execute("UPDATE jobs SET state = 'cancelled' WHERE id = %s", [later])
    assert queue.recover(db) == 1  # its worker stopped
    with db.household(a) as conn:
        assert queue.get(conn, job)["state"] == "waiting"
    for _ in range(2):
        queue.claim(db)
        queue.claim(db)
        queue.recover(db)
    with db.household(a) as conn:
        stopped = queue.get(conn, job)
    assert stopped["state"] == "failed" and "three times" in stopped["error"]


# --- People and who a letter concerns ---------------------------------------------------------------------------------

def test_a_letter_concerns_a_person_of_its_own_household_only(db, admin_url):
    a, user = household(admin_url, "a", "a")
    b, _ = household(admin_url, "b", "b")
    with db.household(b) as conn:
        theirs = store.add_person(conn, "Kim")["id"]
    with db.household(a) as conn:
        sam = store.add_person(conn, "Sam")["id"]
        id = letter(conn, concerns=sam)["id"]
        with pytest.raises(store.Refused, match="not part of the household"):
            store.change_document(conn, id, {"concerns": str(theirs)}, user)
        assert store.change_document(conn, id, {"concerns": None}, user) == {"concerns"}
        assert store.history(conn, id)[0] | {"at": None} == {"field": "concerns", "key": "", "old_value": str(sam), "new_value": None,
                                                              "at": None, "by": "A"}
        store.change_document(conn, id, {"concerns": str(sam)}, user)
        store.remove_person(conn, sam, user)  # their letters stay
        assert store.document(conn, id)["concerns"] is None


def test_a_new_photo_replaces_the_letter_it_was_taken_for(db, admin_url):
    a, user = household(admin_url, "a", "a")
    with db.household(a) as conn:
        poor = letter(conn)["id"]
        queue.add(conn, poor, "read", "m", ["en"])
        new = letter(conn, PDF + b"better", replaces=poor)
        assert [d["id"] for d in store.documents(conn, "m", ("", ""))] == [new["id"]]
        actions = [r["action"] for r in conn.execute("SELECT action FROM access_log ORDER BY id").fetchall()]
    assert actions[-2:] == ["document.add", "document.delete"]
