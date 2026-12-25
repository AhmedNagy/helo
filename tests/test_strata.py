"""Qwen4 through Strata's engine, with small scripts in place of the engine and the model."""

import io
import json
import sys
import tarfile
import threading
from pathlib import Path

import pytest

from helo.reading import hardware, models, process, strata, unsloth
from helo.reading.hardware import Machine
from helo.reading.models import ReaderError, StrataReader, UnslothReader
from helo.reading.process import sandbox
from helo.reading.strata import install, worker

SHAPE = {"type": "object", "properties": {"n": {"type": "integer"}}, "required": ["n"]}


PC = Machine("cuda", "NVIDIA GeForce RTX 2070, 8 GB", "GPU-1")


def _installed(folder: Path, **more) -> None:
    (folder / "engine").mkdir(parents=True)
    (folder / "engine/strata").write_text("engine")
    (folder / strata.DONE).write_text(json.dumps({"version": "Qwen@1, Strata 2", "files": {"engine/strata": 6}} | more))


@pytest.fixture(autouse=True)
def usable(monkeypatch):
    """A sandbox and the Unsloth app's Python, wherever the tests run. `pretend` uses the real sandbox."""
    monkeypatch.setattr(strata, "sandbox", lambda: ["sandbox"])
    monkeypatch.setattr(unsloth, "_python", lambda: Path(sys.executable))


# --- Which model reads -----------------------------------------------------------------

def test_strata_reads_when_installed_and_the_unsloth_app_otherwise(tmp_path, monkeypatch):
    monkeypatch.setattr(strata, "FOLDER", tmp_path / "strata")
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
    if damage == "no python":
        monkeypatch.setattr(unsloth, "_python", lambda: tmp_path / "gone")
    _installed(tmp_path / "strata")
    if damage == "shorter":
        (tmp_path / "strata/engine/strata").write_text("eng")
    if damage == "gone":
        (tmp_path / "strata/engine/strata").unlink()
    assert strata.version() is None and models.usual_reader() == models.FALLBACK


def test_a_pc_reads_with_strata_or_says_how_to_install_it(tmp_path, monkeypatch):
    """The Unsloth app's copy of the model is in Apple's format, so a PC never waits for it."""
    monkeypatch.setattr(strata, "FOLDER", tmp_path / "strata")
    monkeypatch.setattr(hardware, "_found", PC)
    assert models.usual_reader() == models.DEFAULT
    none, note = models._strata()
    assert none == [] and "RTX 2070" in note and "strata.install" in note
    _installed(tmp_path / "strata", kind="cuda")
    [reader], note = models._strata()
    assert reader.id == models.DEFAULT and "RTX 2070" in note


@pytest.mark.parametrize("made_for, here", [({}, PC), ({"kind": "cuda"}, Machine("metal", "Mac"))])
def test_an_engine_copied_from_the_other_computer_is_not_used(tmp_path, monkeypatch, made_for, here):
    monkeypatch.setattr(strata, "FOLDER", tmp_path / "strata")
    monkeypatch.setattr(hardware, "_found", here)
    _installed(tmp_path / "strata", **made_for)
    assert strata.version() is None


def test_each_computer_gets_its_own_python_and_card(monkeypatch):
    monkeypatch.setattr(strata, "without_network", lambda command: ["sandbox", *map(str, command)])
    monkeypatch.setattr(unsloth, "_python", lambda: Path("/unsloth/python"))
    assert strata._command("m", "/pictures")[1] == "/unsloth/python" and strata._command("m", "/pictures")[-3:] == ["/pictures", "metal", ""]
    monkeypatch.setattr(hardware, "_found", PC)
    assert strata._command("m", "/pictures")[1] == sys.executable and strata._command("m", "/pictures")[-3:] == ["/pictures", "cuda", "GPU-1"]


def test_without_a_sandbox_nothing_is_read(tmp_path, monkeypatch):
    monkeypatch.setattr(strata, "FOLDER", tmp_path / "strata")
    _installed(tmp_path / "strata")
    monkeypatch.setattr(strata, "sandbox", lambda: None)
    assert strata.version() is None and "bubblewrap" in strata.missing()
    monkeypatch.setattr(process, "sandbox", lambda: None)
    with pytest.raises(ReaderError, match="reads nothing"):
        StrataReader("r", "r", "r", True, 1000, model="m").ask("", "a letter", SHAPE, 10)


# --- The program that runs the model -----------------------------------------------------

@pytest.fixture
def pretend(tmp_path, monkeypatch):
    """The real process handling and sandbox, with a small script in place of the worker. It gets folder, context and pictures."""
    if not sandbox():
        pytest.skip("needs a sandbox: macOS, or bubblewrap on Linux")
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
    assert reader.ask("", "", SHAPE, 10)["n"] in (1, 101)  # not permitted (macOS), no network at all (Linux)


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
kind = sys.argv[sys.argv.index("--expert-cache") + 1]
assert (kind, os.environ.get("STRATA_METAL_QSA_SCORE_T"), os.environ.get("CUDA_VISIBLE_DEVICES")) in (("64", "0", None), ("auto", None, "GPU-1"))
print("INFO model token_mask=%s", flush=True); print("READY", flush=True)
for line in sys.stdin:
    if line.startswith("GEN"):
        %s
"""


def _engine(tmp_path, does, masks=2, kind="metal", gpu=""):
    (tmp_path / "engine").mkdir()
    program = tmp_path / "engine/strata"
    program.write_text(ENGINE % (sys.executable, masks, does))
    program.chmod(0o755)
    return worker.Engine(tmp_path, 1000, kind, gpu)


class Anything:
    def __init__(self):
        self.words = []

    def took(self, word):
        self.words.append(word)

    def allowed(self, drafts):
        return "MK " + ",".join(map(str, drafts))


@pytest.mark.parametrize("computer", [{}, {"kind": "cuda", "gpu": "GPU-1"}])
def test_words_and_masks_go_back_and_forth(tmp_path, monkeypatch, computer):
    monkeypatch.delenv("CUDA_VISIBLE_DEVICES", raising=False)
    engine = _engine(tmp_path, "print('T 5', flush=True); print('MQ 7 8', flush=True); got = input(); print('T', len(got), flush=True); "
                               "print('DONE 2 1 0 0 stop 0 0', flush=True)", **computer)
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


@pytest.mark.parametrize("kind, reads", [("cuda", True), ("metal", False)])
def test_a_picture_the_full_card_refuses_is_read_by_the_processor(tmp_path, monkeypatch, kind, reads):
    monkeypatch.delenv("CUDA_VISIBLE_DEVICES", raising=False)
    engine = _engine(tmp_path, "pass", kind=kind, gpu="GPU-1" if kind == "cuda" else "")
    reader = tmp_path / "engine/strata-vision"
    reader.write_text(f"#!{sys.executable}\nimport sys\nprint('READY', flush=True); input()\n"
                      "print('ERR memory' if '--gpu' in sys.argv else 'OK 1496 34 44 9', flush=True)\n")
    reader.chmod(0o755)
    (tmp_path / "page").write_bytes(b"x")
    if reads:
        assert engine.see(str(tmp_path / "page"), tmp_path) == (tmp_path / "picture.sve", 1496)
    else:
        with pytest.raises(ValueError, match="refused"):
            engine.see(str(tmp_path / "page"), tmp_path)
    assert not (tmp_path / "picture.img").exists()
    engine.running.kill()


def test_an_engine_that_cannot_enforce_the_shape_is_not_used(tmp_path):
    with pytest.raises(RuntimeError):
        _engine(tmp_path, "pass", masks=0)


# --- Installing ------------------------------------------------------------------------------

def test_both_computers_get_the_same_model_and_their_own_engine():
    mac, pc = install.files("metal"), install.files("cuda")
    assert set(mac) & set(pc) == set(install.FILES) and install.WEIGHTS in install.FILES
    assert [n for n in mac if n not in pc] == [install.ENGINE["metal"], install.TOOLS["metal"]]
    assert all("cuda13" in n or "linux" in n for n in pc if n not in mac)
    assert all(len(sha) == 64 and address.startswith("https://") for address, sha in (mac | pc).values())
    assert install.VERSION["metal"] != install.VERSION["cuda"]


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
