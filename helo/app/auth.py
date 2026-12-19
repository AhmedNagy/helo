"""Signing in (R24, D50): a password for each person, and a session for each device.

Passwords are kept as Argon2id hashes. A session is a random token in a cookie; the database keeps only its SHA-256, so
a copy of the database cannot be used to sign in. Wrong passwords are limited per sign-in name and per device address.
"""

from __future__ import annotations

import hashlib
import secrets
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from uuid import UUID

import psycopg
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from helo.db import Database

from . import store

MIN_PASSWORD = 10
SESSION_DAYS = 90  # after the last use. A session ends after a year in any case (0002_login.sql)
_hasher = PasswordHasher()  # Argon2id with the library's recommended settings
_DUMMY = _hasher.hash(secrets.token_urlsafe(16))  # a wrong name takes as long as a wrong password


@dataclass(frozen=True)
class Person:
    """Who is asking."""

    household: UUID
    user: UUID
    name: str
    household_name: str
    session: UUID | None = None  # None when this computer acts for one person without signing in (D56)


class TooMany(Exception):
    code = "too_many_tries"

    def __init__(self, wait: int):
        super().__init__(f"Too many wrong tries. Wait {wait} minutes and try again.")
        self.wait = wait


class Limiter:
    """At most `most` wrong tries in `minutes` for each key. Kept in memory: one server runs at a time."""

    def __init__(self, most: int, minutes: int):
        self.most, self.window = most, minutes * 60
        self._tries: defaultdict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        with self._lock:
            tries = self._tries[key]
            now = time.monotonic()
            while tries and tries[0] < now - self.window:
                tries.popleft()
            if len(tries) >= self.most:
                raise TooMany(max(1, round((tries[0] + self.window - now) / 60)))

    def failed(self, key: str) -> None:
        with self._lock:
            self._tries[key].append(time.monotonic())

    def forget(self, key: str) -> None:
        with self._lock:
            self._tries.pop(key, None)


def hash_password(password: str) -> str:
    if len(password) < MIN_PASSWORD:
        raise store.Refused(f"A password needs at least {MIN_PASSWORD} characters. A short sentence is easy to remember.", "password_short", least=MIN_PASSWORD)
    if len(password) > 200:
        raise store.Refused("This password is too long.", "password_long")
    return _hasher.hash(password)


def _matches(stored: str, password: str) -> bool:
    try:
        return _hasher.verify(stored, password)
    except (VerificationError, InvalidHashError):
        return False


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Auth:
    def __init__(self, db: Database):
        self.db = db
        self.by_name = Limiter(5, 15)       # a family member who mistypes a few times is not locked out for long
        self.by_address = Limiter(20, 15)   # one device trying many names

    def sign_in(self, login: str, password: str, *, address: str, device: str) -> tuple[str, Person]:
        """A new session token, or Refused. The message never says whether the name exists."""
        login = (login or "").strip().lower()[:254]
        self.by_name.check(login)
        self.by_address.check(address)
        with self.db.without_household() as conn:
            found = conn.execute("SELECT user_id, household, password_hash FROM sign_in_lookup(%s)", [login]).fetchone()
        if not _matches(found["password_hash"] if found else _DUMMY, password or "") or not found:
            self.by_name.failed(login)
            self.by_address.failed(address)
            if found:
                with self.db.household(found["household"]) as conn:
                    store.log(conn, "user.signin.failed", user=found["user_id"], client=address)
            raise store.Refused("The name or the password is not right.", "sign_in_wrong")
        self.by_name.forget(login)
        token = secrets.token_urlsafe(32)
        with self.db.household(found["household"]) as conn:
            if _hasher.check_needs_rehash(found["password_hash"]):
                conn.execute("UPDATE users SET password_hash = %s WHERE id = %s", [_hasher.hash(password), found["user_id"]])
            conn.execute("DELETE FROM sessions WHERE user_id = %s AND expires_at < now()", [found["user_id"]])
            session = conn.execute(
                """INSERT INTO sessions (user_id, token_hash, device, expires_at) VALUES (%s, %s, %s, now() + %s * interval '1 day')
                   RETURNING id""", [found["user_id"], token_hash(token), device[:120], SESSION_DAYS]).fetchone()["id"]
            store.log(conn, "user.signin", user=found["user_id"], client=address)
            person = self._person(conn, found["household"], found["user_id"], session)
        return token, person

    def person(self, token: str | None) -> Person | None:
        if not token or len(token) > 100:
            return None
        try:
            with self.db.without_household() as conn:
                found = conn.execute("SELECT session, user_id, household FROM session_of(%s)", [token_hash(token)]).fetchone()
        except psycopg.Error:
            return None
        if not found:
            return None
        with self.db.household(found["household"]) as conn:
            return self._person(conn, found["household"], found["user_id"], found["session"])

    @staticmethod
    def _person(conn: psycopg.Connection, household: UUID, user: UUID, session: UUID | None) -> Person:
        row = conn.execute("SELECT u.name, h.name AS household_name FROM users u JOIN households h ON h.id = u.household_id WHERE u.id = %s",
                           [user]).fetchone()
        return Person(household, user, row["name"], row["household_name"], session)

    def sign_out(self, person: Person, session: UUID | None = None, *, address: str = "") -> bool:
        """This device, or another one of the same person."""
        with self.db.household(person.household) as conn:
            gone = conn.execute("DELETE FROM sessions WHERE id = %s AND user_id = %s", [session or person.session, person.user]).rowcount
            store.log(conn, "user.signout", user=person.user, client=address)
        return bool(gone)

    def confirm(self, person: Person, password: str, *, address: str = "") -> None:
        """For steps that cannot be undone: the person types their password again. Wrong tries count like signing in."""
        self.by_address.check(address)
        with self.db.household(person.household) as conn:
            stored = conn.execute("SELECT password_hash FROM users WHERE id = %s", [person.user]).fetchone()["password_hash"]
        if not stored or not _matches(stored, password or ""):
            self.by_address.failed(address)
            raise store.Refused("The password is not right.", "password_wrong")

    def change_password(self, person: Person, current: str, new: str, *, address: str = "") -> None:
        """Needs the current password. Every other device is signed out."""
        with self.db.household(person.household) as conn:
            stored = conn.execute("SELECT password_hash FROM users WHERE id = %s", [person.user]).fetchone()["password_hash"]
        if not stored or not _matches(stored, current or ""):
            self.by_address.failed(address)
            raise store.Refused("The current password is not right.", "password_current_wrong")
        hashed = hash_password(new or "")
        with self.db.household(person.household) as conn:
            conn.execute("UPDATE users SET password_hash = %s WHERE id = %s", [hashed, person.user])
            conn.execute("DELETE FROM sessions WHERE user_id = %s AND id IS DISTINCT FROM %s", [person.user, person.session])
            store.log(conn, "user.password", user=person.user, client=address)


def device_name(user_agent: str) -> str:
    """Enough to recognise one's own phone in a list. Nothing more is kept."""
    ua = user_agent or ""
    system = next((name for key, name in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Macintosh", "Mac"),
                                          ("Windows", "Windows"), ("Linux", "Linux")) if key in ua), "Device")
    browser = next((name for key, name in (("Edg/", "Edge"), ("Firefox/", "Firefox"), ("Chrome/", "Chrome"), ("CriOS/", "Chrome"),
                                           ("Safari/", "Safari")) if key in ua), "browser")
    return f"{system}, {browser}"
