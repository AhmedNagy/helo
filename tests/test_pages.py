"""Pages are prepared once and completely, even when two parts of Helo ask for them at the same moment."""

import threading
import time

import pytest

from helo.reading import pages as module
from helo.reading.pages import Page, UnreadableFile, load_pages


def test_two_requests_at_once_prepare_the_pages_once(tmp_path, monkeypatch):
    """Both used to write the same picture. Text recognition could see half of it and lose a deadline without a word."""
    begun = []

    def slow(files, folder):
        begun.append(folder)
        (folder / "page-1.jpg").write_bytes(b"half")
        time.sleep(0.15)
        (folder / "page-1.jpg").write_bytes(b"half and half")
        return [Page(1, "page-1.jpg", 10, 10, [{"text": "Termin: 15.09.2026", "confidence": 1.0, "box": [0, 0, 1, 1]}])]

    monkeypatch.setattr(module, "_read_pages", slow)
    out = []
    threads = [threading.Thread(target=lambda: out.append(load_pages([], tmp_path / "x"))) for _ in range(4)]
    [t.start() for t in threads]
    time.sleep(0.05)
    assert not (tmp_path / "x" / "page-1.jpg").exists()  # nobody sees an unfinished picture
    [t.join() for t in threads]
    assert len(begun) == 1 and len(out) == 4 and all(p[0].text == "Termin: 15.09.2026" for p in out)
    assert (tmp_path / "x" / "page-1.jpg").read_bytes() == b"half and half"
    assert not [f for f in (tmp_path / "x").iterdir() if f.is_dir()]


def test_a_failure_leaves_nothing_that_looks_complete(tmp_path, monkeypatch):
    def broken(files, folder):
        (folder / "page-1.jpg").write_bytes(b"x")
        raise UnreadableFile("broken")

    monkeypatch.setattr(module, "_read_pages", broken)
    for _ in range(2):  # and the next request may try again
        with pytest.raises(UnreadableFile):
            load_pages([], tmp_path / "x")
    assert not list((tmp_path / "x").glob("page*"))
