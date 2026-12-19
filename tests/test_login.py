"""Signing in (R24, D50) and Helo's own certificates (D59), on a throwaway database. Passwords here are invented for the tests."""

import datetime as dt
import ssl
import socket
import threading

import psycopg
import pytest
from cryptography import x509
from fastapi.testclient import TestClient

from database import household
from helo.app import admin, auth as auth_module, store
from helo.app.auth import Auth, Limiter, Person, TooMany, hash_password
from helo.app.cache import Cache
from helo.app.server import create_app
from helo.app.setup_page import create_setup
from helo.app.tls import Certificates

pytestmark = pytest.mark.usefixtures("clean")
SECRET = "correct horse battery"  # invented for these tests


@pytest.fixture
def people(admin_url):
    home, sam = household(admin_url, "home", "sam")
    other, kim = household(admin_url, "other", "kim")
    admin.set_password("sam", hash_password(SECRET), url=admin_url)
    admin.set_password("kim", hash_password(SECRET + " too"), url=admin_url)
    return {"home": home, "sam": sam, "other": other, "kim": kim}


@pytest.fixture
def client(db, tmp_path, people):
    app = create_app(db, Cache(tmp_path / "data"), port=8400, hosts=("helo.local",), secure=True, work=False, readers=lambda: [])
    with TestClient(app, base_url="https://helo.local:8400", headers={"X-Helo": "1"}) as c:
        yield c


def sign_in(client, login="sam", password=SECRET):
    return client.post("/api/sign-in", json={"login": login, "password": password}, headers={"user-agent": "Mozilla/5.0 (iPhone) Safari/605"})


# --- Signing in ------------------------------------------------------------------------------------------------------

def test_nothing_is_reachable_without_signing_in(client):
    for path in ("/api/me", "/api/documents", "/api/me/devices"):
        assert client.get(path).status_code == 401
    assert client.get("/letters/1").status_code in (200, 503)  # the app's page itself holds no letters


def test_signing_in_gives_a_cookie_for_this_address_only(client):
    response = sign_in(client)
    assert response.status_code == 200 and response.json() == {"name": "Home"}  # the test household names its person after itself
    cookie = response.headers["set-cookie"]
    assert cookie.startswith("__Host-helo=") and "HttpOnly" in cookie and "Secure" in cookie and "SameSite=strict" in cookie
    me = client.get("/api/me").json()
    assert me["household"] == "home" and me["signed_in"] is True
    assert client.get("/api/me/devices").json()[0]["device"] == "iPhone, Safari"


def test_a_wrong_password_and_an_unknown_name_get_the_same_answer(client):
    wrong, unknown = sign_in(client, password="wrong password"), sign_in(client, login="nobody")
    assert wrong.status_code == unknown.status_code == 400
    assert wrong.json() == unknown.json() == {"detail": "The name or the password is not right.", "code": "sign_in_wrong", "params": {}}


def test_many_wrong_tries_must_wait(client):
    for _ in range(5):
        sign_in(client, password="wrong password")
    blocked = sign_in(client)  # even the right password waits
    assert blocked.status_code == 429 and "Wait" in blocked.json()["detail"]


def test_a_session_reaches_its_own_household_only(client, db, people):
    with db.household(people["other"]) as conn:
        theirs = store.add_document(conn, [store.Upload(b"%PDF-1.4 other")], language="de")["id"]
    sign_in(client)
    assert client.get(f"/api/documents/{theirs}").status_code == 404
    assert client.get("/api/documents").json()["documents"] == []


def test_signing_out_ends_the_session(client):
    sign_in(client)
    assert client.post("/api/sign-out").status_code == 200
    assert client.get("/api/me").status_code == 401


def test_another_device_can_be_signed_out(client, db, people):
    sign_in(client)
    other = auth_module.Auth(db).sign_in("sam", SECRET, address="192.168.0.9", device="Mac, Safari")
    mine = client.get("/api/me/devices").json()
    assert sorted(d["this"] for d in mine) == [False, True]
    gone = next(d for d in mine if not d["this"])
    assert client.delete(f"/api/me/devices/{gone['id']}").status_code == 200
    assert Auth(db).person(other[0]) is None
    assert client.get("/api/me").status_code == 200


def test_changing_the_password_needs_the_old_one_and_signs_out_elsewhere(client, db):
    sign_in(client)
    elsewhere, _ = Auth(db).sign_in("sam", SECRET, address="192.168.0.9", device="Mac, Safari")
    assert client.put("/api/me/password", json={"current": "wrong", "new": "a new long password"}).status_code == 400
    assert client.put("/api/me/password", json={"current": SECRET, "new": "short"}).status_code == 400
    assert client.put("/api/me/password", json={"current": SECRET, "new": "a new long password"}).status_code == 200
    assert Auth(db).person(elsewhere) is None and client.get("/api/me").status_code == 200
    assert sign_in(client, password="a new long password").status_code == 200


def test_a_disabled_person_is_signed_out(client, admin_url):
    sign_in(client)
    admin.disable("sam", url=admin_url)
    assert client.get("/api/me").status_code == 401
    assert sign_in(client).status_code == 400


def test_an_unused_session_runs_out(client, db, admin_url, people):
    token, _ = Auth(db).sign_in("sam", SECRET, address="x", device="Mac, Safari")
    with psycopg.connect(admin_url) as conn:
        conn.execute("UPDATE helo.sessions SET expires_at = now() - interval '1 second'")
    assert Auth(db).person(token) is None


def test_only_the_tokens_fingerprint_is_kept(db, admin_url, people):
    token, _ = Auth(db).sign_in("sam", SECRET, address="x", device="d")
    with psycopg.connect(admin_url) as conn:
        kept = conn.execute("SELECT token_hash FROM helo.sessions").fetchone()[0]
    assert token not in kept and len(kept) == 64


def test_without_a_household_sessions_stay_invisible(db, people):
    Auth(db).sign_in("sam", SECRET, address="x", device="d")
    with db.without_household() as conn:
        assert conn.execute("SELECT count(*) AS n FROM sessions").fetchone()["n"] == 0
        assert conn.execute("SELECT count(*) AS n FROM sign_in_lookup('nobody')").fetchone()["n"] == 0


def test_acting_without_signing_in_is_for_this_computer_alone(db, tmp_path, people):
    with pytest.raises(ValueError):
        create_app(db, Cache(tmp_path / "d"), port=8400, hosts=("192.168.0.5",), acting_as=Person(people["home"], people["sam"], "Sam", "home"))


def test_the_limiter_forgets_old_tries(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(auth_module.time, "monotonic", lambda: now[0])
    limiter = Limiter(2, 1)
    limiter.failed("x"), limiter.failed("x")
    with pytest.raises(TooMany):
        limiter.check("x")
    now[0] += 61
    limiter.check("x")


def test_short_passwords_are_refused():
    with pytest.raises(store.Refused, match="at least 10"):
        hash_password("short")


# --- Certificates -----------------------------------------------------------------------------------------------------

def test_the_authority_can_vouch_for_local_names_only(tmp_path):
    files = Certificates(tmp_path).ensure(["helo.local", "localhost"], ["192.168.0.5", "127.0.0.1"])
    ca = x509.load_pem_x509_certificate(files.ca.read_bytes())
    limits = ca.extensions.get_extension_for_class(x509.NameConstraints)
    assert limits.critical
    assert {n.value for n in limits.value.permitted_subtrees if isinstance(n, x509.DNSName)} == {"local", "localhost"}
    assert (files.key.stat().st_mode & 0o777) == 0o600
    with pytest.raises(ValueError, match="home network"):
        Certificates(tmp_path).ensure(["helo.local"], ["8.8.8.8"])


def test_a_new_address_gets_a_new_certificate_from_the_same_authority(tmp_path):
    first = Certificates(tmp_path).ensure(["helo.local"], ["192.168.0.5"])
    before = first.certificate.read_bytes()
    assert Certificates(tmp_path).ensure(["helo.local"], ["192.168.0.5"]).certificate.read_bytes() == before  # unchanged: kept
    second = Certificates(tmp_path).ensure(["helo.local"], ["192.168.0.6"])
    assert second.certificate.read_bytes() != before and second.fingerprint == first.fingerprint
    cert = x509.load_pem_x509_certificate(second.certificate.read_bytes())
    assert cert.not_valid_after_utc - dt.datetime.now(dt.UTC) < dt.timedelta(days=398)


def test_a_phone_that_trusts_the_authority_connects_by_name_and_address(tmp_path):
    files = Certificates(tmp_path).ensure(["helo.local", "localhost"], ["127.0.0.1"])
    server = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    server.load_cert_chain(files.certificate, files.key)
    listener = socket.create_server(("127.0.0.1", 0))
    port = listener.getsockname()[1]

    def answer():
        for _ in range(2):
            conn, _ = listener.accept()
            try:
                with server.wrap_socket(conn, server_side=True) as tls:
                    tls.recv(1)
            except (ssl.SSLError, OSError):
                pass

    threading.Thread(target=answer, daemon=True).start()
    phone = ssl.create_default_context(cafile=files.ca)
    for name in ("helo.local", "127.0.0.1"):
        with socket.create_connection(("127.0.0.1", port)) as raw, phone.wrap_socket(raw, server_hostname=name) as tls:
            assert tls.version() in ("TLSv1.2", "TLSv1.3")
            tls.send(b"x")
    listener.close()


def test_the_setup_page_offers_only_the_certificate(tmp_path):
    files = Certificates(tmp_path).ensure(["helo.local"], ["192.168.0.5"])
    der = Certificates(tmp_path).ca_der()
    with TestClient(create_setup(der, files.fingerprint, ["https://helo.local:8400"])) as c:
        page = c.get("/?lang=ar")
        assert page.status_code == 200 and 'dir="rtl"' in page.text and files.fingerprint in page.text
        assert c.get("/helo.crt").content == der
        moved = c.get("/api/documents", follow_redirects=False)
        assert moved.status_code == 308 and moved.headers["location"] == "https://helo.local:8400"


def test_nobody_signed_in_cannot_send_an_upload(client):
    refused = client.post("/api/documents", files=[("files", ("a.pdf", b"%PDF-1.4" + b"x" * 1000, "application/pdf"))], data={"language": "de"})
    assert refused.status_code == 401
    chunked = client.post("/api/documents", content=iter([b"x" * 10]), headers={"content-type": "multipart/form-data; boundary=x"})
    assert chunked.status_code == 411
    assert client.post("/api/sign-in", json={"login": "sam", "password": "wrong password"}).status_code == 400  # signing in still works
