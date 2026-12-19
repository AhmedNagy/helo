"""Encrypted backups, restore and the restore check (R29, R23). Passphrases here are invented for the tests."""

import io
import os
import time
from pathlib import Path

import psycopg
import pytest

from database import household
from helo.app import store
from helo.db import Database, DatabaseError, backup as module
from helo.db.backup import WrongPassphrase, seal, unseal

PASSPHRASE = "an invented passphrase"
PDF = (Path(__file__).parent.parent / "samples" / "s-de-01" / "original.pdf").read_bytes()


def sealed(data: bytes, passphrase: str = PASSPHRASE) -> bytes:
    out = io.BytesIO()
    seal(io.BytesIO(data), out, passphrase, log2n=14)  # quick for tests; real backups use 2^17
    return out.getvalue()


def opened(data: bytes, passphrase: str = PASSPHRASE) -> bytes:
    out = io.BytesIO()
    unseal(io.BytesIO(data), out, passphrase)
    return out.getvalue()


# --- Sealing -------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("size", [0, 1, module.PIECE, module.PIECE + 1, 3 * module.PIECE - 7])
def test_any_size_comes_back_unchanged(size):
    data = os.urandom(size)
    blob = sealed(data)
    assert opened(blob) == data and data[:64] not in blob[64:] if size >= 64 else opened(blob) == data


def test_a_wrong_passphrase_is_refused():
    with pytest.raises(WrongPassphrase):
        opened(sealed(b"letters"), "another invented phrase")


def test_a_cut_off_backup_is_refused_never_restored_in_part():
    blob = sealed(os.urandom(2 * module.PIECE + 10))
    first_piece_end = len(module.MAGIC) + 1 + 16 + 7 + 4 + module.PIECE + 16
    for cut in (blob[:first_piece_end], blob[:-1], blob[:len(blob) // 2]):
        with pytest.raises(DatabaseError):
            opened(cut)


def test_a_changed_backup_is_refused():
    blob = bytearray(sealed(os.urandom(module.PIECE + 100)))
    blob[-50] ^= 1
    with pytest.raises(DatabaseError, match="changed"):
        opened(bytes(blob))
    with pytest.raises(DatabaseError, match="after its end"):
        opened(sealed(b"x") + b"more")


def test_a_short_passphrase_is_refused():
    with pytest.raises(DatabaseError, match="12 characters"):
        sealed(b"x", "short")


def test_old_backups_are_removed_but_never_the_newest(tmp_path):
    for i, age in enumerate((40, 35, 1)):
        p = tmp_path / f"helo-2026-01-0{i + 1}-000000{module.SUFFIX}"
        p.write_bytes(b"x")
        os.utime(p, (time.time() - age * 86400,) * 2)
    removed = module.prune(tmp_path, 30)
    assert sorted(p.name[:15] for p in removed) == ["helo-2026-01-01", "helo-2026-01-02"]
    lonely = tmp_path / "alone"
    lonely.mkdir()
    (lonely / f"helo-old{module.SUFFIX}").write_bytes(b"x")
    os.utime(lonely / f"helo-old{module.SUFFIX}", (time.time() - 400 * 86400,) * 2)
    assert module.prune(lonely, 30) == []  # the only backup stays, however old


# --- With the database ----------------------------------------------------------------------------------------------------------

@pytest.fixture
def tools():
    try:
        module.tool("pg_dump"), module.tool("pg_restore")
    except DatabaseError:
        pytest.skip("pg_dump and pg_restore are not installed")


@pytest.fixture
def quick(monkeypatch):
    real = module.seal
    monkeypatch.setattr(module, "seal", lambda s, t, p, log2n=17: real(s, t, p, 14))


def test_a_backup_restores_with_everything_and_keeps_households_apart(db, admin_url, clean, tools, quick, tmp_path):
    a, user = household(admin_url, "a", "a")
    with db.household(a) as conn:
        id = store.add_document(conn, [store.Upload(PDF)], language="de", user=user)["id"]
    path = module.backup(tmp_path / "backups", PASSPHRASE, admin_url)
    assert (path.stat().st_mode & 0o777) == 0o600 and PDF[:200] not in path.read_bytes()
    result = module.check(path, PASSPHRASE, admin_url)
    assert result["problems"] == [] and result["counts"]["documents"] == 1 and result["counts"]["document_files"] == 1
    name = "helo_restored_test"
    try:
        module.restore(path, PASSPHRASE, name, admin_url)
        url = admin_url.rsplit("/", 1)[0] + "/" + name
        restored = Database(url.replace("postgresql://", "postgresql://helo_app@", 1))
        try:
            with restored.household(a) as conn:
                assert bytes(store.files(conn, id)[0]["content"]) == PDF
            with restored.without_household() as conn:
                assert conn.execute("SELECT count(*) AS n FROM documents").fetchone()["n"] == 0
        finally:
            restored.close()
        with pytest.raises(DatabaseError, match="exists already"):
            module.restore(path, PASSPHRASE, name, admin_url)
    finally:
        module.drop(name, admin_url)
    with psycopg.connect(admin_url.rsplit("/", 1)[0] + "/postgres") as conn:
        assert not conn.execute("SELECT 1 FROM pg_database WHERE datname LIKE 'helo_check_%%'").fetchone()
