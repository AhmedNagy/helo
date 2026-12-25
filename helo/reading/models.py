"""Replaceable model readers, and the one place that decides which may see a document.

A reader turns a prompt and a JSON schema into JSON. It has no tools, so text in
a letter cannot make it act.
"""

from __future__ import annotations

import ipaddress
import json
import os
import re
from pathlib import Path
from dataclasses import dataclass
from functools import lru_cache
from urllib.parse import urlsplit

import httpx

from . import mac, strata, unsloth
from .hardware import machine


class ReaderError(RuntimeError):
    """Safe to show and store: never quotes the document."""


class NotAllowed(ReaderError):
    pass


@dataclass(frozen=True)
class Reader:
    id: str
    name: str
    version: str
    local: bool
    max_chars: int  # how much text fits in one request
    languages: tuple[str, ...] = ("de", "en", "ar")  # what it can read and write

    sees: bool = False  # can read pictures

    def prepare(self) -> None:
        """Load the model, if that takes a while. Asking also works without it."""

    def ask(self, instructions: str, prompt: str, schema: dict, max_tokens: int) -> dict:
        raise NotImplementedError

    def look(self, instructions: str, prompt: str, picture: Path, schema: dict, max_tokens: int) -> dict:
        """The same, with the picture of a page."""
        raise ReaderError("This model cannot read pictures.")


class AppleReader(Reader):
    """The language model built into macOS. Runs on this Mac only."""

    def ask(self, instructions, prompt, schema, max_tokens):
        try:
            return mac.run("generate", stdin={"instructions": instructions, "prompt": prompt, "schema": schema, "max_tokens": max_tokens})
        except mac.MacError as e:
            raise ReaderError(str(e)) from None
        except json.JSONDecodeError:
            raise ReaderError("The model's answer was cut off.") from None


@dataclass(frozen=True)
class ProcessReader(Reader):
    """A model Helo runs itself on this computer, in a program of its own without network access."""

    model: str = ""
    engine = None  # the module that runs it, with prepare(), ask() and its error
    error = RuntimeError

    def prepare(self):
        try:
            self.engine.prepare(self.model)
        except self.error as e:
            raise ReaderError(str(e)) from None

    def ask(self, instructions, prompt, schema, max_tokens, **more):
        try:
            return _json(self.engine.ask(self.model, {"instructions": instructions + fields(schema), "prompt": prompt,
                                                      "schema": strict(schema), "max_tokens": max_tokens * 3} | more))
        except self.error as e:
            raise ReaderError(str(e)) from None

    def look(self, instructions, prompt, picture, schema, max_tokens):
        return self.ask(instructions, prompt, schema, max_tokens, picture=str(picture))


class UnslothReader(ProcessReader):
    """A model installed with the Unsloth app."""

    engine, error = unsloth, unsloth.UnslothError


class StrataReader(ProcessReader):
    """Qwen4 through Strata's engine, installed with helo/reading/strata/install.py."""

    engine, error = strata, strata.StrataError


@dataclass(frozen=True)
class ServerReader(Reader):
    """Any server with an OpenAI-compatible interface."""

    url: str = ""

    def ask(self, instructions, prompt, schema, max_tokens):
        body = {
            "model": self.version, "temperature": 0, "max_tokens": max_tokens * 3,  # room for models that think first
            "messages": [{"role": "system", "content": instructions + fields(schema)}, {"role": "user", "content": prompt}],
            "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": strict(schema)}},
        }
        key = None if self.local else os.environ.get("HELO_MODEL_API_KEY")
        try:
            # trust_env=False: a proxy setting must not route a letter elsewhere.
            with httpx.Client(trust_env=False, timeout=600, follow_redirects=False) as http:
                answer = http.post(f"{self.url}/chat/completions", json=body, headers={"Authorization": f"Bearer {key}"} if key else {})
            answer.raise_for_status()
            text = answer.json()["choices"][0]["message"]["content"]
        except httpx.HTTPStatusError as e:
            raise ReaderError(f"The model server answered with error {e.response.status_code}.") from None
        except httpx.HTTPError:
            raise ReaderError("The model server could not be reached.") from None
        except (KeyError, IndexError, TypeError, ValueError):
            raise ReaderError("The model server sent an unexpected answer.") from None
        return _json(text)


def _json(text: str | None) -> dict:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    try:
        return json.loads(text[text.index("{"): text.rindex("}") + 1])
    except ValueError:
        raise ReaderError("The model did not answer in the required structure.") from None


def fields(schema: dict) -> str:
    """What each field means. Most servers force the shape of the answer, but never show the model its descriptions."""
    def rows(part: dict, indent: str) -> list[str]:
        out = []
        for name, field in part["properties"].items():
            inner = field.get("items", field)
            labels = inner.get("labels", {})
            choices = f". One of: {'; '.join(f'{c} = {labels.get(c, c)}' for c in inner['enum'])}" if "enum" in inner else ""
            out.append(f"{indent}- {name}{' (list)' if 'items' in field else ''}: {field.get('description', '')}{choices}".rstrip())
            if "properties" in inner:
                out += rows(inner, indent + "  ")
        return out
    return "\n\nAnswer in JSON with these fields:\n" + "\n".join(rows(schema, ""))


def strict(schema: dict) -> dict:
    """JSON schema as strict servers want it: no extra properties anywhere."""
    out = {k: v for k, v in schema.items() if k != "labels"}  # labels are for fields() only
    if out.get("type") == "object":
        out["properties"] = {k: strict(v) for k, v in out["properties"].items()}
        out["additionalProperties"] = False
    if "items" in out:
        out["items"] = strict(out["items"])
    return out


# --- Who may read what ---------------------------------------------------------------

def is_local(url: str) -> bool:
    """True for this computer or a numbered address in the home network. Names are not trusted."""
    host = urlsplit(url).hostname or ""
    if host == "localhost":
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address.is_loopback or address.is_private


def _runs_elsewhere(model: str) -> bool:
    """Ollama offers hosted models through the local address, marked with 'cloud'."""
    return bool(re.search(r"[:\-]cloud\b", model))


def check_allowed(reader: Reader, *, invented: bool, redacted: bool) -> None:
    """Real documents go to local models only. Every read passes through here."""
    if not reader.local and not (invented or redacted):
        raise NotAllowed("This is a real document, and this model runs on an outside service. Only local models may read it.")


# --- Finding readers -------------------------------------------------------------------

# The owner's choice (D40, D78). Every letter is read by this model, unless somebody picks another one in the workbench.
DEFAULT = f"strata/{strata.MODEL}"
FALLBACK = "unsloth/Qwen4-35B-A3B-MLX-4bit"  # the same model through the Unsloth app: as good, half as fast. On a Mac only


def usual_reader() -> str:
    """Strata's when it is installed, else on a Mac the same model through Unsloth. HELO_READER names another one."""
    return os.environ.get("HELO_READER") or (FALLBACK if machine().kind == "metal" and not strata.version() else DEFAULT)


def default_reader(readers: list[Reader]) -> Reader | None:
    """None if it is missing: Helo then says so, instead of quietly using a weaker model."""
    return next((r for r in readers if r.id == usual_reader()), None)


KNOWN_SERVERS = {"http://localhost:11434/v1": "Ollama", "http://localhost:1234/v1": "LM Studio", "http://localhost:8080/v1": "llama.cpp or MLX"}


def servers() -> dict[str, str]:
    extra = [u.strip().rstrip("/") for u in os.environ.get("HELO_MODEL_SERVERS", "").split(",") if u.strip()]
    return KNOWN_SERVERS | {u: urlsplit(u).hostname or u for u in extra}


@lru_cache
def _apple() -> tuple[AppleReader | None, str]:
    if not mac.supported():
        return None, "Needs macOS with Apple's command line tools."
    try:
        status = mac.run("status")
    except mac.MacError as e:
        return None, str(e)
    if not status["available"]:
        return None, f"Not available: {status['reason']}"
    languages = tuple(l for l in ("de", "en", "ar") if l in status["languages"])
    # About 3 characters per token. Instructions, schema and answer need the rest.
    return AppleReader("apple", "Built into this Mac", f"macOS {mac.version()}", True, int(status["context"] * 0.55), languages), ""


def _unsloth() -> tuple[list[Reader], str]:
    if not unsloth.installed():
        return [], "Not installed"
    found = unsloth.models()
    return [UnslothReader(f"unsloth/{m.id.split('/')[-1]}", f"{m.id.split('/')[-1]} (Unsloth)", m.version, True, 24_000, sees=m.sees, model=m.id)
            for m in found], ", ".join(m.id.split("/")[-1] for m in found) or "No usable model downloaded"


def _strata() -> tuple[list[Reader], str]:
    if not (version := strata.version()):
        return [], strata.missing() or f"Not installed for {machine().name}: uv run python -m helo.reading.strata.install"
    return [StrataReader(DEFAULT, "Qwen4 35B (Strata)", version, True, 24_000, sees=True, model=strata.MODEL)], f"{version} on {machine().name}"


def available_readers() -> tuple[list[Reader], list[dict]]:
    """Readers that can be used now, and a note on each place that was checked."""
    readers: list[Reader] = []
    checked = []
    apple, why = _apple()
    if apple:
        readers.append(apple)
    checked.append({"name": "Model built into this Mac", "found": bool(apple), "note": why or "German and English"})
    for name, look in (("Strata", _strata), ("Unsloth app", _unsloth)):
        installed, note = look()
        readers += installed
        checked.append({"name": name, "found": bool(installed), "note": note})
    with httpx.Client(trust_env=False, timeout=1.5) as http:
        for url, name in servers().items():
            try:
                models = [m["id"] for m in http.get(f"{url}/models").raise_for_status().json()["data"]]
            except (httpx.HTTPError, KeyError, TypeError, ValueError):
                checked.append({"name": f"{name} ({url})", "found": False, "note": "Not running"})
                continue
            models = [m for m in models if "embed" not in m.lower()]
            for m in models:
                local = is_local(url) and not _runs_elsewhere(m)
                readers.append(ServerReader(f"{name.split()[0].lower()}/{m}", f"{m} ({name})", m, local, 24_000, url=url))
            checked.append({"name": f"{name} ({url})", "found": True, "note": ", ".join(models) or "No model installed"})
    return readers, checked
