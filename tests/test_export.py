"""Exporting a household (R22) and deleting it (R23). Passwords here are invented for the tests."""

import io
import json
import zipfile
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from database import household
from helo.app import admin, store
from helo.app.auth import hash_password
from helo.app.cache import Cache
from helo.app.server import create_app

PDF = (Path(__file__).parent.parent / "samples" / "s-de-01" / "original.pdf").read_bytes()
SECRET = "an invented long password"
pytestmark = pytest.mark.usefixtures("clean")


@pytest.fixture
def home(admin_url):
    id, owner = household(admin_url, "home", "owner")
    admin.set_password("owner", hash_password(SECRET), url=admin_url)
    admin.add_user(id, "child", "Child", url=admin_url)
    admin.set_password("child", hash_password(SECRET), url=admin_url)
    return id


@pytest.fixture
def cache(tmp_path):
    return Cache(tmp_path / "data")


def signed_in(db, cache, login):
    app = create_app(db, cache, port=8400, work=False, readers=lambda: [])
    c = TestClient(app, base_url="http://localhost:8400", headers={"X-Helo": "1"})
    assert c.post("/api/sign-in", json={"login": login, "password": SECRET}).status_code == 200
    return c


def add(c, content=PDF):
    return c.post("/api/documents", files=[("files", ("brief.pdf", content, "application/pdf"))], data={"language": "de"}).json()["id"]


def test_the_export_holds_the_originals_and_the_data_but_no_secrets(db, cache, home, admin_url):
    c = signed_in(db, cache, "owner")
    id = add(c)
    c.post("/api/people", json={"name": "Sam"})
    c.post("/api/calendars", json={"name": "Phone"})
    other, _ = household(admin_url, "other", "other")
    with db.household(other) as conn:
        store.add_document(conn, [store.Upload(PDF + b"theirs")], language="de")
    response = c.get("/api/export")
    assert response.status_code == 200 and response.headers["content-type"] == "application/zip"
    z = zipfile.ZipFile(io.BytesIO(response.content))
    assert sorted(z.namelist()) == ["README.txt", "calendars.json", "files/letter-0001-1.pdf", "letters.json", "people.json", "questions.json"]
    assert z.read("files/letter-0001-1.pdf") == PDF  # unchanged (R3)
    letters = json.loads(z.read("letters.json"))
    assert [l["id"] for l in letters] == [id] and letters[0]["files"][0]["name"] == "brief.pdf"
    everything = b"".join(z.read(n) for n in z.namelist() if n.endswith(".json"))
    assert b"password" not in everything and b"token" not in everything and b"$argon2" not in everything
    assert not list((cache.root / "exports").iterdir())  # the temporary file is gone


def test_only_a_person_who_manages_the_household_can_export_or_delete(db, cache, home):
    child = signed_in(db, cache, "child")
    assert child.get("/api/export").status_code == 403
    assert child.request("DELETE", "/api/household", json={"confirm": "home", "password": SECRET}).status_code == 403


def test_deleting_needs_the_name_and_the_password_and_takes_everything(db, cache, home, admin_url):
    owner = signed_in(db, cache, "owner")
    id = add(owner)
    owner.get(f"/api/documents/{id}/pages/1")  # pictures in the cache
    other, _ = household(admin_url, "other", "other")
    with db.household(other) as conn:
        theirs = store.add_document(conn, [store.Upload(PDF)], language="de")["id"]
    assert owner.request("DELETE", "/api/household", json={"confirm": "house", "password": SECRET}).status_code == 400
    assert owner.request("DELETE", "/api/household", json={"confirm": "Home", "password": "wrong"}).status_code == 400
    assert owner.request("DELETE", "/api/household", json={"confirm": " HOME ", "password": SECRET}).status_code == 200
    assert owner.get("/api/me").status_code == 401
    assert not (cache.root / "documents" / str(home)).exists()
    with psycopg.connect(admin_url) as conn:
        left = conn.execute("SELECT count(*) FROM helo.users WHERE household_id = %s", [home]).fetchone()[0]
        assert left == 0 and conn.execute("SELECT count(*) FROM helo.documents").fetchone()[0] == 1
    with db.household(other) as conn:
        assert store.document(conn, theirs)["number"] == 1


def test_exports_left_behind_are_removed_when_helo_starts(db, cache, home):
    (cache.root / "exports").mkdir(exist_ok=True)
    (cache.root / "exports" / "left.zip").write_bytes(b"letters")
    with TestClient(create_app(db, cache, port=8400, work=False, readers=lambda: []), base_url="http://localhost:8400"):
        pass
    assert not (cache.root / "exports" / "left.zip").exists()
