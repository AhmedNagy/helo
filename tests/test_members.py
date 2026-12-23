"""The first setup in the browser, and the sign-ins a manager looks after (D82), on a throwaway database. Passwords are invented."""

import threading

import psycopg
import pytest
from fastapi.testclient import TestClient

from database import household
from helo.app import admin, cli, members, store
from helo.app.auth import Auth, Person, hash_password
from helo.app.cache import Cache
from helo.app.server import create_app

pytestmark = pytest.mark.usefixtures("clean")
SECRET = "correct horse battery"
FIRST = {"household": "Our family", "name": "Sam", "login": "Sam", "password": SECRET, "language": "ar"}


def visit(db, tmp_path, address="127.0.0.1", **more):
    app = create_app(db, Cache(tmp_path / "data"), port=8400, hosts=("helo.local", "192.168.0.5"), work=False, readers=lambda: [], **more)
    return TestClient(app, base_url="http://helo.local:8400", headers={"X-Helo": "1"}, client=(address, 50000))


@pytest.fixture
def here(db, tmp_path):
    with visit(db, tmp_path) as c:
        yield c


@pytest.fixture
def sam(here):
    assert here.post("/api/setup", json=FIRST).status_code == 200
    return here


def person_called(client, name):
    return client.post("/api/people", json={"name": name}).json()["id"]


# --- The first setup --------------------------------------------------------------------------------------------------

def test_a_new_helo_is_set_up_in_the_browser_and_the_person_is_signed_in(here):
    assert here.get("/api/setup").json() == {"needed": True, "here": True}
    assert here.post("/api/setup", json=FIRST).json() == {"name": "Sam"}
    me = here.get("/api/me").json()
    assert me["household"] == "Our family" and me["signed_in"] is True
    assert me["user"] == {"name": "Sam", "language": "ar", "explain_in": ["ar"], "is_admin": True}
    assert [p["name"] for p in here.get("/api/people").json()] == ["Sam"]
    assert here.get("/api/setup").json()["needed"] is False


def test_setting_up_works_once_only(sam, db, tmp_path):
    with visit(db, tmp_path) as stranger:
        again = stranger.post("/api/setup", json=FIRST | {"login": "eve", "household": "Eve"})
        assert again.status_code == 409 and again.json()["code"] == "already_set_up"
        assert stranger.get("/api/me").status_code == 401


def test_only_the_computer_helo_runs_on_can_set_it_up(db, tmp_path):
    with visit(db, tmp_path, address="192.168.0.77") as phone:
        assert phone.get("/api/setup").json() == {"needed": True, "here": False}
        refused = phone.post("/api/setup", json=FIRST)
        assert refused.status_code == 403 and refused.json()["code"] == "setup_elsewhere"
        assert phone.post("/api/setup", json=FIRST, headers={"X-Forwarded-For": "127.0.0.1"}).status_code == 403
    assert members.setup_needed(db)
    with visit(db, tmp_path, address="192.168.0.5") as own_address:  # this computer, reached by its name in the network
        assert own_address.get("/api/setup").json()["here"] is True


def test_another_website_cannot_set_it_up(here, db):
    assert here.post("/api/setup", json=FIRST, headers={"X-Helo": ""}).status_code == 403
    assert here.post("/api/setup", json=FIRST, headers={"host": "evil.example:8400"}).status_code == 403
    assert members.setup_needed(db)


@pytest.mark.parametrize("change, code", [
    ({"household": " "}, "household_missing"), ({"name": ""}, "person_name"), ({"login": "Sam Smith"}, "login_letters"),
    ({"login": ""}, "login_letters"), ({"password": "short"}, "password_short"), ({"language": "fr"}, "app_language")])
def test_a_wrong_entry_is_named_and_nothing_is_created(here, db, change, code):
    refused = here.post("/api/setup", json=FIRST | change)
    assert refused.status_code == 400 and refused.json()["code"] == code
    assert members.setup_needed(db)


def test_two_setups_at_the_same_time_make_one_household(db, admin_url):
    results, start = [], threading.Barrier(2)

    def run(n):
        start.wait()
        try:
            results.append(members.first_setup(db, **FIRST | {"login": f"sam{n}"}))
        except store.Refused as e:
            results.append(e.code)
    threads = [threading.Thread(target=run, args=(n,)) for n in range(2)]
    [t.start() for t in threads], [t.join() for t in threads]
    assert sorted(r.rstrip("01") for r in results) == ["already_set_up", "sam"]
    assert len(admin.households(admin_url)) == 1


def test_the_demo_household_without_a_password_does_not_stop_the_setup(here, admin_url):
    household(admin_url, "Demo", "demo")
    assert here.get("/api/setup").json()["needed"] is True
    assert here.post("/api/setup", json=FIRST).status_code == 200
    assert [p["name"] for p in here.get("/api/people").json()] == ["Sam"]  # and it sees nothing of the other one


def test_a_sign_in_name_of_the_terminal_is_taken(here, admin_url):
    household(admin_url, "Home", "sam")
    refused = here.post("/api/setup", json=FIRST)
    assert refused.status_code == 409 and refused.json()["code"] == "login_taken" and refused.json()["params"] == {"login": "sam"}


def test_the_app_itself_still_cannot_create_a_household(db):
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.without_household() as conn:
        conn.execute("INSERT INTO households (name) VALUES ('sneaky')")
    with pytest.raises(psycopg.Error) as e, db.without_household() as conn:  # nor a first person who could sign in without a password
        conn.execute("SELECT first_household('x', 'x', 'x', 'en', 'plain')")
    assert e.value.sqlstate == "HL002"


def test_acting_without_signing_in_never_sets_up(db, tmp_path, admin_url):
    home, demo = household(admin_url, "Demo", "demo")
    app = create_app(db, Cache(tmp_path / "data"), port=8400, acting_as=Person(home, demo, "Demo", "Demo"), work=False, readers=lambda: [])
    with TestClient(app, base_url="http://localhost:8400", headers={"X-Helo": "1"}, client=("127.0.0.1", 1)) as c:
        assert c.get("/api/setup").json()["needed"] is False
        assert c.post("/api/setup", json=FIRST).status_code == 400


# --- The sign-ins of the family ---------------------------------------------------------------------------------------

def test_the_manager_lets_a_person_sign_in(sam, db, tmp_path):
    lina = person_called(sam, "Lina")
    made = sam.post("/api/sign-ins", json={"person": lina, "login": "lina", "password": SECRET + " 2", "language": "de"})
    assert made.status_code == 200
    listed = {s["login"]: s for s in sam.get("/api/sign-ins").json()}
    assert listed["sam"]["you"] and listed["sam"]["manages"]
    assert listed["lina"]["person"] == lina and not listed["lina"]["manages"] and not listed["lina"]["stopped"]
    assert "password_hash" not in listed["lina"]
    with visit(db, tmp_path, address="192.168.0.77") as phone:
        assert phone.post("/api/sign-in", json={"login": "lina", "password": SECRET + " 2"}).status_code == 200
        assert phone.get("/api/me").json()["user"] == {"name": "Lina", "language": "de", "explain_in": ["de"], "is_admin": False}


def test_only_a_manager_looks_after_sign_ins(sam, db, tmp_path):
    lina, max_ = person_called(sam, "Lina"), person_called(sam, "Max")
    sam.post("/api/sign-ins", json={"person": lina, "login": "lina", "password": SECRET, "language": "de"})
    his = next(s["id"] for s in sam.get("/api/sign-ins").json() if s["login"] == "sam")
    with visit(db, tmp_path) as c:
        c.post("/api/sign-in", json={"login": "lina", "password": SECRET})
        for answer in (c.get("/api/sign-ins"), c.post("/api/sign-ins", json={"person": max_, "login": "max", "password": SECRET, "language": "de"}),
                       c.put(f"/api/sign-ins/{his}/password", json={"password": SECRET}), c.patch(f"/api/sign-ins/{his}", json={"stopped": True})):
            assert answer.status_code == 403 and answer.json()["code"] == "managers_only"


def test_a_new_password_and_stopping_sign_the_person_out(sam, db):
    lina = person_called(sam, "Lina")
    id = sam.post("/api/sign-ins", json={"person": lina, "login": "lina", "password": SECRET, "language": "de"}).json()["id"]
    sign_in = lambda password: Auth(db).sign_in("lina", password, address="192.168.0.77", device="Phone")
    old, _ = sign_in(SECRET)
    assert sam.put(f"/api/sign-ins/{id}/password", json={"password": "short"}).status_code == 400
    assert sam.put(f"/api/sign-ins/{id}/password", json={"password": "another long one"}).status_code == 200
    assert Auth(db).person(old) is None
    new, _ = sign_in("another long one")
    assert sam.patch(f"/api/sign-ins/{id}", json={"stopped": True}).status_code == 200
    assert Auth(db).person(new) is None
    with pytest.raises(store.Refused):
        sign_in("another long one")
    assert sam.patch(f"/api/sign-ins/{id}", json={"stopped": False}).status_code == 200
    assert sign_in("another long one")[0]


def test_nobody_locks_themselves_out(sam):
    me = sam.get("/api/sign-ins").json()[0]
    assert sam.patch(f"/api/sign-ins/{me['id']}", json={"stopped": True}).json()["code"] == "own_sign_in"
    assert sam.put(f"/api/sign-ins/{me['id']}/password", json={"password": "a new long password"}).json()["code"] == "own_sign_in"
    assert sam.delete(f"/api/people/{me['person']}").json()["code"] == "person_signs_in"


def test_another_household_is_out_of_reach(sam, db, admin_url):
    other, kim = household(admin_url, "other", "kim")
    admin.set_password("kim", hash_password(SECRET), url=admin_url)
    with db.household(other) as conn:
        stranger = store.add_person(conn, "Kim")["id"]
    assert "kim" not in {s["login"] for s in sam.get("/api/sign-ins").json()}
    assert sam.put(f"/api/sign-ins/{kim}/password", json={"password": "a new long password"}).status_code == 404
    assert sam.patch(f"/api/sign-ins/{kim}", json={"stopped": True}).status_code == 404
    assert sam.post("/api/sign-ins", json={"person": str(stranger), "login": "x", "password": SECRET, "language": "de"}).status_code == 400
    assert Auth(db).sign_in("kim", SECRET, address="1", device="")[0]


def test_one_sign_in_for_each_person_and_each_name_once(sam):
    lina, max_ = person_called(sam, "Lina"), person_called(sam, "Max")
    add = lambda person, login: sam.post("/api/sign-ins", json={"person": person, "login": login, "password": SECRET, "language": "en"}).json().get("code")
    assert add(lina, "lina") is None
    assert add(lina, "lina2") == "has_sign_in"
    assert add(max_, "LINA") == "login_taken"
    assert add(None, "nobody") == "person_unknown"
    assert add(max_, "max") is None  # a refusal before it left nothing behind


def test_a_person_renamed_is_renamed_where_they_sign_in_and_can_go_once_stopped(sam):
    lina = person_called(sam, "Lina")
    id = sam.post("/api/sign-ins", json={"person": lina, "login": "lina", "password": SECRET, "language": "de"}).json()["id"]
    sam.patch(f"/api/people/{lina}", json={"name": "Lina B."})
    assert next(s for s in sam.get("/api/sign-ins").json() if s["id"] == id)["name"] == "Lina B."
    assert sam.delete(f"/api/people/{lina}").status_code == 409
    sam.patch(f"/api/sign-ins/{id}", json={"stopped": True})
    assert sam.delete(f"/api/people/{lina}").status_code == 200


# --- The commands -----------------------------------------------------------------------------------------------------

def test_the_setup_command_makes_a_household_only_when_asked(admin_url, monkeypatch, capsys):
    monkeypatch.setenv("HELO_DATABASE_ADMIN", admin_url)
    assert cli.main(["setup"]) == 0
    assert admin.households(admin_url) == []
    assert cli.main(["setup", "--household", "Our family", "--login", "sam", "--name", "Sam"]) == 0
    assert [h["name"] for h in admin.households(admin_url)] == ["Our family"]


def test_starting_helo_leaves_tables_alone_without_the_admin_address(monkeypatch):
    monkeypatch.setenv("HELO_DATABASE", "postgresql://helo_app@example.invalid/helo")
    monkeypatch.delenv("HELO_DATABASE_ADMIN", raising=False)
    monkeypatch.setattr(cli.migrations, "setup", lambda: pytest.fail("not ours to change"))
    cli._prepare()
