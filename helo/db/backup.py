"""Encrypted backups of the whole database, a restore, and a check that a backup really restores (R29).

A backup holds every household, so it is encrypted with a passphrase before it is written (architecture: security
basics). The format: a header, then the data in pieces of 1 MiB, each sealed with AES-256-GCM. A piece's number and
whether it is the last are part of its seal, so a reordered, altered or cut-off file is refused, never restored in part.

The key comes from the passphrase through scrypt. Without the passphrase a backup cannot be read: there is no way back.
"""

from __future__ import annotations

import json
import os
import shutil
import struct
import subprocess
import tempfile
import time
import uuid
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import BinaryIO

import psycopg
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from psycopg import sql

from . import APP, OWNER, DatabaseError, admin_url
from .migrate import _connect, _database_of, _with_database, ensure_roles

MAGIC = b"HELO-BACKUP-1\n"
PIECE = 1024 * 1024
SUFFIX = ".helobackup"
TABLES = ["households", "people", "users", "documents", "document_files", "readings", "detailed_explanations", "facts", "deadlines",
          "pages", "answers", "changes", "jobs", "access_log", "sessions", "calendars"]
POSTGRES_APP = Path("/Applications/Postgres.app/Contents/Versions/latest/bin")


class WrongPassphrase(DatabaseError):
    pass


def tool(name: str) -> str:
    found = shutil.which(name) or (str(POSTGRES_APP / name) if (POSTGRES_APP / name).exists() else None)
    if not found:
        raise DatabaseError(f"{name} was not found. It comes with PostgreSQL: on a Mac with Postgres.app, on Ubuntu or Mint with `sudo apt install postgresql-client-16`.")
    return found


# --- Sealing ------------------------------------------------------------------------------------------------------------------

def _key(passphrase: str, salt: bytes, log2n: int) -> AESGCM:
    if len(passphrase) < 12:
        raise DatabaseError("A backup passphrase needs at least 12 characters. Keep it somewhere safe: without it, the backup cannot be read.")
    return AESGCM(Scrypt(salt=salt, length=32, n=2 ** log2n, r=8, p=1).derive(passphrase.encode()))


def _nonce(prefix: bytes, number: int, last: bool) -> bytes:
    return prefix + struct.pack(">I", number) + (b"\x01" if last else b"\x00")


def seal(source: BinaryIO, target: BinaryIO, passphrase: str, log2n: int = 17) -> None:
    salt, prefix = os.urandom(16), os.urandom(7)
    aead = _key(passphrase, salt, log2n)
    target.write(MAGIC + bytes([log2n]) + salt + prefix)
    number, piece = 0, source.read(PIECE)
    while True:
        following = source.read(PIECE)
        last = not following
        sealed = aead.encrypt(_nonce(prefix, number, last), piece, MAGIC)
        target.write(struct.pack(">I", len(sealed)) + sealed)
        if last:
            return
        number, piece = number + 1, following


def unseal(source: BinaryIO, target: BinaryIO, passphrase: str) -> None:
    if source.read(len(MAGIC)) != MAGIC:
        raise DatabaseError("This is not a Helo backup.")
    log2n, salt, prefix = source.read(1)[0], source.read(16), source.read(7)
    if not 14 <= log2n <= 22:
        raise DatabaseError("This backup is damaged.")
    aead, number = _key(passphrase, salt, log2n), 0
    while True:
        size = source.read(4)
        if len(size) < 4:
            raise DatabaseError("This backup is cut off. It cannot be restored.")
        sealed = source.read(struct.unpack(">I", size)[0])
        for last in (False, True):
            try:
                target.write(aead.decrypt(_nonce(prefix, number, last), sealed, MAGIC))
                break
            except InvalidTag:
                continue
        else:
            raise WrongPassphrase("The passphrase is wrong, or the backup was changed.") if number == 0 else DatabaseError("This backup was changed.")
        if last:
            if source.read(1):
                raise DatabaseError("This backup has data after its end. It cannot be restored.")
            return
        number += 1


# --- Backup ---------------------------------------------------------------------------------------------------------------------

def counts(url: str) -> dict[str, int]:
    with _connect(url) as conn:
        return {t: conn.execute(sql.SQL("SELECT count(*) FROM helo.{}").format(sql.Identifier(t))).fetchone()[0] for t in TABLES}


def backup(folder: Path, passphrase: str, url: str | None = None, keep_days: int | None = 30) -> Path:
    """Writes one encrypted file into `folder`. Removes Helo backups there older than `keep_days` (R23)."""
    url = url or admin_url()
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    target = folder / f"helo-{datetime.now():%Y-%m-%d-%H%M%S}{SUFFIX}"
    manifest = {"made": datetime.now().isoformat(timespec="seconds"), "database": _database_of(url), "counts": counts(url),
                "migrations": _migrations(url)}
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        dump = Path(tmp) / "dump"
        done = subprocess.run([tool("pg_dump"), "--format=custom", "--file", str(dump), "--dbname", url], capture_output=True, text=True, timeout=3600)
        if done.returncode:
            raise DatabaseError(f"pg_dump failed: {done.stderr.strip()[-300:]}")
        head = json.dumps(manifest).encode()
        with dump.open("rb") as body, (Path(tmp) / "sealed").open("wb") as out:
            seal(_Joined(struct.pack(">I", len(head)) + head, body), out, passphrase)
        os.chmod(Path(tmp) / "sealed", 0o600)
        (Path(tmp) / "sealed").replace(target)
    if keep_days is not None:
        prune(folder, keep_days, keep=target)
    return target


def prune(folder: Path, days: int, keep: Path | None = None) -> list[Path]:
    """Backups older than `days` are deleted. The newest one always stays."""
    found = sorted(folder.glob(f"helo-*{SUFFIX}"), key=lambda p: p.stat().st_mtime)
    old = [p for p in found[:-1] if p != keep and p.stat().st_mtime < time.time() - days * 86400]
    for p in old:
        p.unlink()
    return old


class _Joined:
    """The manifest, then the dump, read as one stream."""

    def __init__(self, head: bytes, body: BinaryIO):
        self.head, self.body = head, body

    def read(self, n: int) -> bytes:
        part, self.head = self.head[:n], self.head[n:]
        return part + self.body.read(n - len(part)) if len(part) < n else part


def _migrations(url: str) -> dict[str, str]:
    with _connect(url) as conn:
        return {str(v): c for v, c in conn.execute("SELECT version, checksum FROM helo.migrations ORDER BY version")}


# --- Restore and check -------------------------------------------------------------------------------------------------------------

def _opened(path: Path, passphrase: str, tmp: Path) -> tuple[dict, Path]:
    plain = tmp / "plain"
    with path.open("rb") as source, plain.open("wb") as target:
        unseal(source, target, passphrase)
    dump = tmp / "dump"
    with plain.open("rb") as source, dump.open("wb") as target:
        manifest = json.loads(source.read(struct.unpack(">I", source.read(4))[0]))
        shutil.copyfileobj(source, target)
    plain.unlink()
    return manifest, dump


def restore(path: Path, passphrase: str, database: str, url: str | None = None) -> dict:
    """Into a new database, never over an existing one. Returns the backup's manifest."""
    url = url or admin_url()
    target = _with_database(url, database)
    _database_of(target)
    with tempfile.TemporaryDirectory() as tmp:
        manifest, dump = _opened(path, passphrase, Path(tmp))
        with _connect(_with_database(url, "postgres")) as conn:
            ensure_roles(conn)
            if conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", [database]).fetchone():
                raise DatabaseError(f"The database {database} exists already. Restore into a new name.")
            conn.execute(sql.SQL("CREATE DATABASE {} OWNER {} ENCODING 'UTF8' TEMPLATE template0").format(sql.Identifier(database), sql.Identifier(OWNER)))
        with _connect(target) as conn:
            conn.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(database)))
            conn.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(sql.Identifier(database), sql.Identifier(APP)))
            conn.execute("REVOKE ALL ON SCHEMA public FROM PUBLIC")
        done = subprocess.run([tool("pg_restore"), "--exit-on-error", "--dbname", target, str(dump)], capture_output=True, text=True, timeout=3600)
        if done.returncode:
            drop(database, url)
            raise DatabaseError(f"pg_restore failed: {done.stderr.strip()[-300:]}")
    return manifest


def drop(database: str, url: str | None = None) -> None:
    with _connect(_with_database(url or admin_url(), "postgres")) as conn:
        conn.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(database)))


def check(path: Path, passphrase: str, url: str | None = None) -> dict:
    """Restores into a throwaway database and compares it with what the backup says it holds. R29: tested, not only made."""
    url = url or admin_url()
    name = f"helo_check_{uuid.uuid4().hex[:10]}"
    try:
        manifest = restore(path, passphrase, name, url)
        restored = _with_database(url, name)
        found, migrations = counts(restored), _migrations(restored)
        problems = [f"{t}: {manifest['counts'].get(t)} saved, {n} restored" for t, n in found.items() if manifest["counts"].get(t) != n]
        if migrations != manifest["migrations"]:
            problems.append("The tables' versions differ from the saved ones")
        app = _with_database(url, name).replace("postgresql://", f"postgresql://{APP}@", 1) if "@" not in url.split("//", 1)[1] else None
        if app:  # the restored database keeps households apart as well
            with psycopg.connect(app, autocommit=True, connect_timeout=10) as conn:
                conn.execute("SET search_path = helo")
                if conn.execute("SELECT count(*) FROM documents").fetchone()[0]:
                    problems.append("Without a household, rows are visible: the separation was not restored")
        return {"made": manifest["made"], "counts": found, "problems": problems}
    finally:
        drop(name, url)


def iter_backups(folder: Path) -> Iterator[Path]:
    return iter(sorted(folder.glob(f"helo-*{SUFFIX}")))
