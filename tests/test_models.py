"""The connection to model servers, against a small pretend server on this computer."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from helo.reading import models
from helo.reading import unsloth
from helo.reading.extract import SCHEMA, Material, _chunks, explain, material
from helo.reading.models import Reader, ReaderError, ServerReader, UnslothReader
from helo.reading.pages import Page
from helo.reading.process import sandbox


@pytest.fixture
def server(monkeypatch):
    seen = {"reply": '<think>hm {</think>```json\n{"ok": true}\n```', "status": 200}

    class Handler(BaseHTTPRequestHandler):
        def _send(self, data):
            self.send_response(seen["status"])
            self.end_headers()
            self.wfile.write(json.dumps(data).encode())

        def do_GET(self):
            self._send({"data": [{"id": "gemma"}, {"id": "nomic-embed-text"}, {"id": "big:cloud"}]})

        def do_POST(self):
            seen["headers"] = dict(self.headers)
            seen["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self._send({"choices": [{"message": {"content": seen["reply"]}}]})

        def log_message(self, *_):
            pass

    http = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    seen["url"] = f"http://127.0.0.1:{http.server_port}/v1"
    monkeypatch.setattr(models, "KNOWN_SERVERS", {seen["url"]: "Ollama"})
    monkeypatch.setattr(models, "_apple", lambda: (None, "not here"))
    monkeypatch.setattr(models, "_unsloth", lambda: ([], "not here"))
    yield seen
    http.shutdown()


def reader(server, **more):
    return ServerReader(**{"id": "x", "name": "x", "version": "gemma", "local": True, "max_chars": 1000, "url": server["url"], **more})


def test_answer_is_taken_out_of_thinking_and_code_fences(server):
    assert reader(server).ask("i", "p", SCHEMA, 100) == {"ok": True}
    sent = server["body"]
    assert sent["temperature"] == 0 and sent["response_format"]["json_schema"]["schema"]["additionalProperties"] is False
    assert "tools" not in sent
    # Servers force the shape but do not show the model what a field means.
    assert "company, office or court named at the very top" in sent["messages"][0]["content"]


def test_key_is_never_sent_to_a_local_server(server, monkeypatch):
    monkeypatch.setenv("HELO_MODEL_API_KEY", "secret")
    reader(server).ask("i", "p", SCHEMA, 100)
    assert "Authorization" not in server["headers"]
    reader(server, local=False).ask("i", "p", SCHEMA, 100)
    assert server["headers"]["Authorization"] == "Bearer secret"


def test_errors_do_not_quote_the_letter(server):
    server["reply"] = "Frau Beispiel schuldet"
    with pytest.raises(ReaderError) as e:
        reader(server).ask("i", "p", SCHEMA, 100)
    assert "Beispiel" not in str(e.value)
    server["status"] = 500
    with pytest.raises(ReaderError, match="500"):
        reader(server).ask("i", "p", SCHEMA, 100)


def test_models_are_found_and_hosted_ones_are_not_local(server):
    readers, _ = models.available_readers()
    assert {r.version: r.local for r in readers} == {"gemma": True, "big:cloud": False}


def test_long_letters_are_split_without_losing_text():
    pages = [Page(n, "", 1, 1, [{"text": f"Seite {n} Zeile {i} " + "x" * 40, "confidence": 1, "box": [0, 0, 1, 1]} for i in range(30)]) for n in (1, 2)]
    parts = _chunks(pages, 900)
    assert len(parts) > 2 and all(len(p) <= 960 for p in parts)
    assert "".join(parts).split() == "\n".join(p.text for p in pages).split()


# --- Models installed with the Unsloth app -------------------------------------------

def _download(hub, name, *, shards=("a", "b"), missing=(), config=None):
    folder = hub / f"models--{name.replace('/', '--')}"
    snapshot = folder / "snapshots" / "0123456789abcdef"
    snapshot.mkdir(parents=True)
    (folder / "refs").mkdir()
    (folder / "refs/main").write_text("0123456789abcdef")
    (snapshot / "config.json").write_text(json.dumps(config if config is not None else {"quantization": {"bits": 4}}))
    (snapshot / "model.safetensors.index.json").write_text(json.dumps({"weight_map": {s: s for s in shards}}))
    for s in set(shards) - set(missing):
        (snapshot / s).write_text("x")


def test_only_complete_mlx_language_models_are_offered(tmp_path, monkeypatch):
    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path))
    _download(tmp_path, "unsloth/Good-4bit")
    _download(tmp_path, "unsloth/Half-loaded", missing=("b",))
    _download(tmp_path, "unsloth/Not-mlx", config={})
    _download(tmp_path, "unsloth/Embedding-small")
    (tmp_path / "models--unsloth--Broken").mkdir()
    assert [(m.id, m.version) for m in unsloth.models()] == [("unsloth/Good-4bit", "unsloth/Good-4bit@01234567")]


@pytest.fixture
def pretend_unsloth(tmp_path, monkeypatch):
    """Runs the real process handling and sandbox, with a small script in place of the model."""
    import sys

    if not sandbox():
        pytest.skip("needs a sandbox: macOS, or bubblewrap on Linux")

    def use(answer):
        worker = tmp_path / "worker.py"
        worker.write_text("import json, sys, socket\nprint(json.dumps({'ready': True}), flush=True)\n"
                          "for line in sys.stdin:\n    request = json.loads(line)\n    " + answer + "\n")
        monkeypatch.setattr(unsloth, "WORKER", worker)
        monkeypatch.setattr(unsloth, "_python", lambda: unsloth.Path(sys.executable))
        return UnslothReader("u", "u", "u", True, 1000, model="m")

    unsloth.stop()
    yield use
    unsloth.stop()


def test_unsloth_answers_and_stays_loaded(pretend_unsloth):
    reader = pretend_unsloth("print(json.dumps({'text': json.dumps({'n': len(request['prompt'])})}), flush=True)")
    assert reader.ask("i", "für", SCHEMA, 100) == {"n": 3}
    first = unsloth._process._running.pid
    assert reader.ask("i", "four", SCHEMA, 100) == {"n": 4}
    assert unsloth._process._running.pid == first


def test_unsloth_has_no_network(pretend_unsloth, server):
    port = server["url"].split(":")[2].split("/")[0]
    reader = pretend_unsloth(
        f"""
    try:
        socket.create_connection(("127.0.0.1", {port}), 2); reached = True
    except OSError:
        reached = False
    print(json.dumps({{'text': json.dumps({{'reached': reached}})}}), flush=True)""".lstrip("\n ").replace("\n    ", "\n    "))
    assert reader.ask("i", "p", SCHEMA, 100) == {"reached": False}


def test_a_model_too_big_for_the_computer_is_named_and_unloaded(pretend_unsloth):
    """Unsloth loads such a model, then sends its failure as the answer (seen with a dense 31B model in 8 bits on 32 GB)."""
    reader = pretend_unsloth("print(json.dumps({'text': 'Error: [METAL] Command buffer execution failed: Insufficient Memory'}), flush=True)")
    with pytest.raises(ReaderError, match="more memory than this computer has"):
        reader.ask("i", "p", SCHEMA, 100)
    assert unsloth._process._running is None


def test_other_failures_sent_as_answer_are_not_shown(pretend_unsloth):
    reader = pretend_unsloth("print(json.dumps({'text': 'Error: something about ' + request['prompt']}), flush=True)")
    with pytest.raises(ReaderError) as e:
        reader.ask("i", "Frau Beispiel", SCHEMA, 100)
    assert str(e.value) == "Unsloth could not answer."


def test_unsloth_crash_is_reported_without_the_letter(pretend_unsloth):
    reader = pretend_unsloth("raise SystemExit(request['prompt'])")
    with pytest.raises(ReaderError) as e:
        reader.ask("i", "Frau Beispiel", SCHEMA, 100)
    assert "Beispiel" not in str(e.value)
    assert unsloth._process._running is None


# --- Explanations ---------------------------------------------------------------------

def test_explanation_in_the_wrong_language_is_asked_again_then_refused():
    class Fake(Reader):
        def ask(self, instructions, prompt, schema, max_tokens):
            asked.append(prompt)
            return answers.pop(0)

    page = Material("Rechnung")
    english = {"summary": "This is an invoice from the office and it is for you.", "request": "تطلب الرسالة دفع المبلغ."}
    arabic = {"summary": "هذه فاتورة من المكتب.", "request": "تطلب الرسالة دفع المبلغ."}
    fake, asked, answers = Fake("f", "f", "1", True, 1000), [], [english, arabic]
    assert explain(fake, "ar", "", page) == arabic and len(asked) == 2
    mixed = {**arabic, "summary": "هذه فاتورة من 分区 المكتب."}
    answers = [mixed, arabic]
    assert explain(fake, "ar", "", page) == arabic
    answers = [english, english]
    with pytest.raises(ReaderError, match="Arabic"):
        explain(fake, "ar", "", page)


# --- Long letters ----------------------------------------------------------------------

def _pages(*texts):
    return [Page(n, "", 1, 1, [{"text": line, "confidence": 1, "box": [0, 0, 1, 1]} for line in t.split("\n")]) for n, t in enumerate(texts, 1)]


class Notes(Reader):
    """Gives the prepared notes, one list per part. None means the model fails on that part."""

    def ask(self, instructions, prompt, schema, max_tokens):
        points = self.prepared.pop(0)
        if points is None:
            raise ReaderError("no")
        return {"points": points}


def notes_reader(*prepared, max_chars=200):
    reader = Notes("n", "n", "1", True, max_chars)
    object.__setattr__(reader, "prepared", list(prepared))
    return reader


FILL = "Allgemeine Erläuterung ohne Bedeutung für den Leser. " * 3


def test_a_short_letter_is_explained_from_its_own_text():
    m = material(notes_reader(), _pages("Kurzer Brief", "Seite zwei"))
    assert (m.parts, m.long, m.pages, m.left_out) == (1, False, [1, 2], []) and "Seite zwei" in m.text


def test_the_last_page_of_a_long_letter_reaches_the_explanation():
    pages = _pages(FILL, FILL, FILL + "\nBitte überweisen Sie 182,98 €.")
    parts = len(_chunks(pages, 200))
    m = material(notes_reader(*[["Allgemeines. " * 8]] * (parts - 1), ["Nebensache.", "Bitte überweisen Sie 182,98 €."]), pages)
    assert "182,98" in m.text and len(m.text) <= 220  # requests come first when there is little room


def test_notes_with_invented_numbers_are_thrown_away():
    pages = _pages(FILL, FILL + "\nDer Betrag ist 20,00 €.")
    n = len(_chunks(pages, 200))
    m = material(notes_reader(*[["Es geht um Strom."]] * (n - 1), ["Der Betrag ist 99,00 €.", "Zahlbar bis 01.02.2027.", "Der Betrag ist 20,00 €."]), pages)
    assert "20,00" in m.text and "99,00" not in m.text and "2027" not in m.text


def test_pages_the_model_could_not_note_are_named():
    pages = _pages(FILL, FILL, FILL)
    assert len(_chunks(pages, 200)) == 3
    m = material(notes_reader(["Erstens."], None, ["Drittens."]), pages)
    assert (m.pages, m.left_out) == ([1, 3], [2])
    with pytest.raises(ReaderError, match="too long"):
        material(notes_reader(None, None, None), pages)


def test_repeated_sentences_are_removed():
    from helo.reading.extract import _once

    assert _once("Zahlen Sie 5,00 € am 3. Mai. Danke. Zahlen Sie 5,00 € am 3. Mai.") == "Zahlen Sie 5,00 € am 3. Mai. Danke."


def test_a_temporary_macos_error_is_tried_once_more(monkeypatch):
    from types import SimpleNamespace

    from helo.reading import mac

    answers = [SimpleNamespace(returncode=1, stderr="Something failed inside macOS (X). Try again.", stdout=""), SimpleNamespace(returncode=0, stderr="", stdout="{}")]
    monkeypatch.setattr(mac, "_binary", lambda: "helper")
    monkeypatch.setattr(mac.time, "sleep", lambda _: None)
    monkeypatch.setattr(mac.subprocess, "run", lambda *a, **k: answers.pop(0))
    assert mac.run("ocr") == {} and answers == []
    answers[:] = [SimpleNamespace(returncode=1, stderr="The page is too long for this model.", stdout="")] * 2
    with pytest.raises(mac.MacError):
        mac.run("generate")
    assert len(answers) == 1  # a lasting problem is not repeated
