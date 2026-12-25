"""Fetches and prepares Qwen4 for Strata's engine, once, on the owner's command. Reading never downloads.

    uv run python -m helo.reading.strata.install          # about 34 GB to download, 34 GB kept, 56 GB while it works
    uv run python -m helo.reading.strata.install check    # only the test at the end

It finds out by itself whether this is a Mac or a PC with an NVIDIA card (hardware.py), and fetches the engine for it.
The model is the same. Every file is pinned by its SHA-256. Strata's own tools prepare the model, in a sandbox without
network. At the end the model reads a long invented letter: an engine that reads long texts wrongly on this computer is
not switched on.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tarfile
import time
from pathlib import Path

import httpx

from ..hardware import machine
from ..process import without_network
from . import DONE, FOLDER, MODEL, StrataError, ask, missing, stop

RELEASE = "https://github.com/Niko1221/Strata/releases/download/v0.2.37"
UNSLOTH = "https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/resolve/252c8a4e6592fd0e6e9a603f0230eb55eddcbe5c/UD-IQ4_XS"
STRATA = "https://huggingface.co/strata-engine/Qwen4-35B-A3B-Strata/resolve/7075570aadec5c33168c9295521d032bc2b83c48"
VERSION = {"metal": f"{MODEL}@252c8a4e, Strata 0.1.89", "cuda": f"{MODEL}@252c8a4e, Strata 0.1.89 (CUDA)"}

ENGINE = {"metal": "strata-q4-lite-0.1.89-macos-arm64-metal.tar.gz", "cuda": "strata-q4-lite-0.1.89-linux-x86_64-cuda-cuda13.tar.gz"}
TOOLS = {"metal": "strata-control-0.1.89-macos-arm64.tar.gz", "cuda": "strata-control-0.1.89-linux-x86_64.tar.gz"}
WEIGHTS, NGRAMS = f"{MODEL}-00001-of-00002.gguf", f"{MODEL}-00002-of-00002.gguf"
DRAFT, PICTURES = "Qwen4-35B-A3B-MTP.strata", "Qwen4-35B-A3B-Vision.strata"
TOKENIZER = {
    "tokenizer.json": "acfb8b5f1aefe5b6705cb33f4bd82e0525efcd6c26658f26a15397696983262e",
    "tokenizer_config.json": "316eca8075beddb07a7b31357de252d0a208b9e550d44ec723459e46c8dafda9",
    "chat_template.jinja": "33d8fe1cbc49b3320af4afe54b00b9cb14dbf26745e2284fa601bbf46eb958e0",
}
PROGRAMS = {  # the engine, then the tools: SHA-256
    "metal": ("51f48165dcb19be5db39127cf15486bead710b99afb013a9513683189ef89c42",
              "242e9c0ccb0b416837ed44018ffc24ae2cfec4ebd1524d67932ce85bb865e2e2"),
    "cuda": ("f047c8529385eecd36a1b8707513f7ca0d3df1b1d94407f9f09bbeb07f1f8c0e",
             "f76fff2b277b762dfcae1237a57a59d3e19999c2263652c3d63dec3be849d5c4"),
}
FILES = {  # name: (address, SHA-256). The same on every computer
    WEIGHTS: (f"{UNSLOTH}/{WEIGHTS}", "9ac1d6d207656af457571f7acd06896f0af1a71c40cd14ea1c99d2c1d2bd1832"),
    NGRAMS: (f"{UNSLOTH}/{NGRAMS}", "419b93856e79a6f2338160d98d3b6b75042c57786af92c3010405b7b808dc4b4"),
    DRAFT: (f"{STRATA}/{DRAFT}", "a88c15d27b271bb379ff03755c49bea761d5c17ec55ddb0b3ef36e1a3eebcbc2"),
    PICTURES: (f"{STRATA}/{PICTURES}", "950cf1924f70cc7022d77a8608e2530441c877c4668095571392ded39f2005b0"),
} | {name: (f"{STRATA}/tokenizer/{name}", sha) for name, sha in TOKENIZER.items()}


def files(kind: str) -> dict[str, tuple[str, str]]:
    """Everything this kind of computer needs."""
    return {name: (f"{RELEASE}/{name}", sha) for name, sha in zip((ENGINE[kind], TOOLS[kind]), PROGRAMS[kind])} | FILES


# Runs in the Python that comes with Strata's tools. Paths: tools, downloads, model. The two engines want the list of the
# most used experts and the draft layer in different forms.
PREPARE = """
import subprocess, sys
from pathlib import Path
tools, downloads, model = map(Path, sys.argv[1:4])
sys.path.insert(0, str(tools))
from strata_control import qwen4_family as q
def run(tool, *a): subprocess.run([sys.executable, "-B", str(tools / tool), *map(str, a)], check=True, cwd=tools, stdout=subprocess.DEVNULL)
run(q.GGUF_SPLIT_TOOL, "--gguf", downloads / sys.argv[4], "--out", model / "model.gguf", *q.gguf_split_args("UD-IQ4_XS"))
run("tools/iq_pack.py", "--gguf", model / "model.gguf", "--out", model / "pack", "--compat-bf16")
(model / "draft/rt").mkdir(parents=True, exist_ok=True)
if sys.argv[7] == "cuda":
    q.ensure_gguf_profile(model / "profile.bin", backend="cuda")
    run(q.MAIN_TOOLS["mtp_rt"], "--strata", model / "draft" / sys.argv[5], "--out", model / "draft/rt")
else:
    q.write_uniform_profile(model / "profile.bin")
    run(q.METAL_TOOLS["mtp_to_gguf"], "--strata", model / "draft" / sys.argv[5], "--out", model / "draft" / q.METAL_MTP_GGUF)
run(q.METAL_TOOLS["vision_to_gguf"], "--strata", downloads / sys.argv[6], "--out", model / "pictures.gguf")
"""


def _sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fetch(folder: Path, name: str, address: str, wanted: str) -> None:
    """One pinned file. A download that broke off continues where it stopped."""
    path, part = folder / name, folder / f"{name}.part"
    if not path.exists():
        for attempt in range(8):
            have = part.stat().st_size if part.exists() else 0
            try:
                with httpx.stream("GET", address, follow_redirects=True, timeout=60, headers={"Range": f"bytes={have}-"} if have else {}) as r:
                    if r.status_code == 416:
                        break  # everything is there
                    r.raise_for_status()
                    with part.open("ab" if r.status_code == 206 else "wb") as f:
                        for block in r.iter_bytes(1 << 20):
                            f.write(block)
                break
            except httpx.HTTPError as e:
                if attempt == 7:
                    raise StrataError(f"{name} could not be downloaded ({type(e).__name__}). Run this again to continue.") from None
                time.sleep(5)
        part.rename(path)
    if _sha256(path) != wanted:
        path.unlink()
        raise StrataError(f"{name} is not the pinned file. It was removed; run this again.")
    print(f"  {name}: checked", flush=True)


def unpack(archive: Path, folder: Path) -> None:
    """The contents of the archive's one top folder."""
    shutil.rmtree(folder, ignore_errors=True)
    inside = folder.with_name(folder.name + ".new")
    shutil.rmtree(inside, ignore_errors=True)
    with tarfile.open(archive) as tar:
        tar.extractall(inside, filter="data")
    tops = list(inside.iterdir())
    (tops[0] if len(tops) == 1 and tops[0].is_dir() else inside).rename(folder)
    shutil.rmtree(inside, ignore_errors=True)


def install() -> None:
    if why := missing():
        raise StrataError(why)
    kind = machine().kind
    print(f"Found {machine().name}", flush=True)
    (FOLDER / DONE).unlink(missing_ok=True)
    stop()
    downloads, model, tools = FOLDER / "downloads", FOLDER / "model", FOLDER / "tools"
    downloads.mkdir(parents=True, exist_ok=True)
    print("Downloading and checking", flush=True)
    for name, (address, sha) in files(kind).items():
        fetch(downloads, name, address, sha)
    print("Preparing the model, without network", flush=True)
    unpack(downloads / ENGINE[kind], FOLDER / "engine")
    unpack(downloads / TOOLS[kind], tools)
    shutil.rmtree(model, ignore_errors=True)
    (model / "tokenizer").mkdir(parents=True)
    (model / "draft").mkdir()
    for name in TOKENIZER:
        shutil.copyfile(downloads / name, model / "tokenizer" / name)
    (downloads / DRAFT).rename(model / "draft" / DRAFT)  # the engine reads the draft layer's experts from here
    done = subprocess.run(without_network([tools / "python/bin/python3", "-B", "-c", PREPARE, tools, downloads, model,
                                           WEIGHTS, DRAFT, PICTURES, kind]), capture_output=True, text=True)
    if done.returncode:
        (model / "draft" / DRAFT).rename(downloads / DRAFT)
        raise StrataError(f"Strata's tools could not prepare the model: {done.stderr.strip()[-600:]}")
    (downloads / NGRAMS).rename(model / "words.gguf")
    print("Reading a long invented letter", flush=True)
    check()
    kept = [p for p in [*model.rglob("*"), *(FOLDER / "engine").rglob("*")] if p.is_file()]
    (FOLDER / DONE).write_text(json.dumps({"version": VERSION[kind], "kind": kind,
                                           "files": {str(p.relative_to(FOLDER)): p.stat().st_size for p in kept}}, indent=1))
    shutil.rmtree(downloads)
    shutil.rmtree(tools)
    print(f"Ready: {VERSION[kind]}", flush=True)


def long_letter() -> str:
    """Invented, about 3,000 words of the model. What matters stands at the end."""
    lines = ["Stadtwerke Beispielstadt GmbH", "Jahresabrechnung Strom 2025", "Kundin: Erika Beispiel", ""]
    lines += [f"Tag {n}: Zählerstand {41000 + 13 * n} kWh, Verbrauch {9 + n % 7},{n % 10} kWh, Arbeitspreis 34,00 ct/kWh" for n in range(1, 91)]
    return "\n".join([*lines, "", "Bitte überweisen Sie die Nachzahlung von 182,98 € bis zum 11.01.2027 auf unser Konto.", "Mit freundlichen Grüßen"])


def check() -> None:
    shape = {"type": "object", "properties": {"amount": {"type": "string"}, "pay_by": {"type": "string"}},
             "required": ["amount", "pay_by"], "additionalProperties": False}
    try:
        found = json.loads(ask(MODEL, {"instructions": "Copy from the letter the amount to pay, and the date to pay it by, as written. "
                                                       "Leave a field empty when the letter does not say it.",
                                       "prompt": long_letter(), "schema": shape, "max_tokens": 200}))
    finally:
        stop()
    if "182,98" not in found["amount"] or found["pay_by"] != "11.01.2027":
        raise StrataError(f"The engine reads long letters wrongly on this computer (it found {found}). It is not switched on.")
    print("  amount and date found at the end of the letter", flush=True)


if __name__ == "__main__":
    try:
        check() if sys.argv[1:] == ["check"] else install()
    except StrataError as e:
        sys.exit(str(e))
