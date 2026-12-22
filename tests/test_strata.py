"""Qwen4 through Strata's engine, with small scripts in place of the engine and the model."""

import io
import json
import sys
import tarfile
import threading
from pathlib import Path

import pytest

from helo.reading import models, strata, unsloth
from helo.reading.models import ReaderError, StrataReader, UnslothReader
from helo.reading.strata import install, worker

SHAPE = {"type": "object", "properties": {"n": {"type": "integer"}}, "required": ["n"]}


def _installed(folder: Path) -> None:
    (folder / "engine").mkdir(parents=True)
    (folder / "engine/strata").write_text("engine")
    (folder / strata.DONE).write_text(json.dumps({"version": "Qwen@1, Strata 2", "files": {"engine/strata": 6}}))


# --- Which model reads -----------------------------------------------------------------

def test_strata_reads_when_installed_and_the_unsloth_app_otherwise(tmp_path, monkeypatch):
    monkeypatch.setattr(strata, "FOLDER", tmp_path / "strata")
    monkeypatch.setattr(unsloth, "installed", lambda: True)
    assert models.usual_reader() == models.FALLBACK
    assert models._strata()[0] == []
    _installed(tmp_path / "strata")
    assert models.usual_reader() == models.DEFAULT == "strata/Qwen4-35B-A3B-UD-IQ4_XS"
    [reader] = models._strata()[0]
    assert (reader.id, reader.version, reader.local, reader.sees) == (models.DEFAULT, "Qwen@1, Strata 2", True, True)
    monkeypatch.setenv("HELO_READER", "apple")
    assert models.usual_reader() == "apple"


@pytest.mark.parametrize("damage", ["shorter", "gone", "no python"])
def test_a_damaged_installation_is_not_used(tmp_path, monkeypatch, damage):
    monkeypatch.setattr(strata, "FOLDER", tmp_path / "strata")
    monkeypatch.setattr(unsloth, "installed", lambda: damage != "no python")
    _installed(tmp_path / "strata")
    if damage == "shorter":
        (tmp_path / "strata/engine/strata").write_text("eng")
    if damage == "gone":
        (tmp_path / "strata/engine/strata").unlink()
    assert strata.version() is None and models.usual_reader() == models.FALLBACK


# --- The program that runs the model -----------------------------------------------------

@pytest.fixture
def pretend(tmp_path, monkeypatch):
    """The real process handling and sandbox, with a small script in place of the worker. It gets folder, context and pictures."""
    if not unsloth.shutil.which("sandbox-exec"):
        pytest.skip("needs the macOS sandbox")
    monkeypatch.setattr(unsloth, "_python", lambda: Path(sys.executable))

    def use(module, answer):
        script = tmp_path / f"{module.__name__}.py"
        script.write_text("import json, os, sys, socket\nprint(json.dumps({'ready': True}), flush=True)\n"
                          "for line in sys.stdin:\n    request = json.loads(line)\n    " + answer + "\n")
        monkeypatch.setattr(module, "WORKER", script)
        return (StrataReader if module is strata else UnslothReader)("r", "r", "r", True, 1000, model="m")

    strata.stop(), unsloth.stop()
    yield use
    strata.stop(), unsloth.stop()


def test_only_one_model_is_in_memory(pretend):
    """Two of them do not fit into 32 GB."""
    answer = "print(json.dumps({'text': json.dumps({'n': 1})}), flush=True)"
    first, second = pretend(strata, answer), pretend(unsloth, answer)
    assert first.ask("", "", SHAPE, 10) == {"n": 1}
    running = strata._process._running
    assert second.ask("", "", SHAPE, 10) == {"n": 1}
    assert running.poll() is not None and strata._process._running is None and unsloth._process._running.poll() is None
    assert first.ask("", "", SHAPE, 10) == {"n": 1}
    assert unsloth._process._running is None


def test_strata_has_no_network(pretend):
    reader = pretend(strata, "s = socket.socket(); r = s.connect_ex(('1.1.1.1', 443)); print(json.dumps({'text': json.dumps({'n': r})}), flush=True)")
    assert reader.ask("", "", SHAPE, 10)["n"] == 1  # not permitted


def test_a_failed_engine_is_unloaded_and_starts_afresh(pretend):
    reader = pretend(strata, "print(json.dumps({'error': 'It stopped.', 'stopped': True} if request['prompt'] else {'text': json.dumps({'n': 2})}), flush=True)")
    with pytest.raises(ReaderError, match="It stopped."):
        reader.ask("", "a letter", SHAPE, 10)
    assert strata._process._running is None
    assert reader.ask("", "", SHAPE, 10) == {"n": 2}


def test_the_folder_for_pictures_goes_with_the_model(pretend):
    reader = pretend(strata, "open(os.path.join(sys.argv[3], 'page'), 'w').write('x'); print(json.dumps({'text': json.dumps({'n': 1})}), flush=True)")
    reader.ask("", "", SHAPE, 10)
    folder = Path(strata._process._folder.name)
    assert (folder / "page").exists() and folder.stat().st_mode & 0o077 == 0
    strata.stop()
    assert not folder.exists()


# --- Talking to the engine -----------------------------------------------------------------

ENGINE = """#!%s
import os, sys
assert os.environ["STRATA_METAL_QSA_SCORE_T"] == "0"
print("INFO model token_mask=%s", flush=True); print("READY", flush=True)
for line in sys.stdin:
    if line.startswith("GEN"):
        %s
"""


def _engine(tmp_path, does, masks=2):
    (tmp_path / "engine").mkdir()
    program = tmp_path / "engine/strata"
    program.write_text(ENGINE % (sys.executable, masks, does))
    program.chmod(0o755)
    return worker.Engine(tmp_path, 1000)


class Anything:
    def __init__(self):
        self.words = []

    def took(self, word):
        self.words.append(word)

    def allowed(self, drafts):
        return "MK " + ",".join(map(str, drafts))


def test_words_and_masks_go_back_and_forth(tmp_path):
    engine = _engine(tmp_path, "print('T 5', flush=True); print('MQ 7 8', flush=True); got = input(); print('T', len(got), flush=True); "
                               "print('DONE 2 1 0 0 stop 0 0', flush=True)")
    guide = Anything()
    assert engine.generate([1, 2], 10, guide, None) == [5, len("MK 7,8")] == guide.words
    engine.running.kill()


@pytest.mark.parametrize("says, error", [("ERR Insufficient Memory", worker.TooBig), ("ERR something", ValueError),
                                         ("DONE 0 1 0 0 nonfinite 0 0", ValueError)])
def test_a_refusal_is_never_an_answer(tmp_path, says, error):
    engine = _engine(tmp_path, f"print({says!r}, flush=True)")
    with pytest.raises(error):
        engine.generate([1], 10, Anything(), None)
    engine.running.kill()


def test_an_engine_that_cannot_enforce_the_shape_is_not_used(tmp_path):
    with pytest.raises(RuntimeError):
        _engine(tmp_path, "pass", masks=0)


# --- Installing ------------------------------------------------------------------------------

def test_a_file_that_is_not_the_pinned_one_is_removed(tmp_path):
    (tmp_path / "a").write_text("other")
    with pytest.raises(strata.StrataError, match="not the pinned file"):
        install.fetch(tmp_path, "a", "http://localhost:1/a", "0" * 64)
    assert not (tmp_path / "a").exists()


def test_a_download_continues_where_it_stopped(tmp_path):
    from hashlib import sha256
    from http.server import BaseHTTPRequestHandler, HTTPServer

    whole, asked = b"0123456789", []

    class Files(BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append(self.headers.get("Range"))
            self.send_response(206), self.send_header("Content-Length", "6"), self.end_headers()
            self.wfile.write(whole[4:])

        def log_message(self, *_): pass

    server = HTTPServer(("127.0.0.1", 0), Files)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    (tmp_path / "a.part").write_bytes(whole[:4])
    install.fetch(tmp_path, "a", f"http://127.0.0.1:{server.server_port}/a", sha256(whole).hexdigest())
    server.shutdown()
    assert (tmp_path / "a").read_bytes() == whole and asked == ["bytes=4-"]


def test_an_archive_cannot_write_outside_its_folder(tmp_path):
    with tarfile.open(tmp_path / "bad.tar.gz", "w:gz") as tar:
        info = tarfile.TarInfo("../outside")
        info.size = 1
        tar.addfile(info, io.BytesIO(b"x"))
    with pytest.raises(tarfile.TarError):
        install.unpack(tmp_path / "bad.tar.gz", tmp_path / "in")
    assert not (tmp_path / "outside").exists()


def test_what_matters_stands_at_the_end_of_the_long_letter():
    text = install.long_letter()
    assert len(text) > 6000 and text.index("11.01.2027") > len(text) - 120 and text.count("182,98") == 1
