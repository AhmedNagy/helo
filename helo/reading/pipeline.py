"""Read one document from start to finish. Each step records what it did and how long it took."""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path

from .arabic import copy_pages, needs_copy
from .check import check
from .deep import written
from .explain import NO_REQUEST, ORDER, UNBACKED, deadline_sentences, facts_for_model, problems, request_or_gap
from .extract import LANGUAGES, PROMPT_VERSION, explain, extract, material, only_allows
from .important import important_points
from .mac import MacError
from .recognition import RecognitionError, engine as text_engine
from .look import second_look
from .models import Reader, ReaderError, check_allowed
from .pages import UnreadableFile, language_of, load_pages

PIPELINE_VERSION = "17"  # raise when checks or rules change, so old results are recognised

STEPS = ["Read the pages", "Extract facts", "Check facts", "Calculate deadlines", "Explain"]
LOAD_MODEL = "Load the model"
EXPLAIN_IN = ("en",)  # every further language costs the model another answer


def explanation_languages(wanted) -> tuple[str, ...]:
    """The chosen languages in a fixed order. English if nothing was chosen."""
    if wanted is None:
        return EXPLAIN_IN
    if not isinstance(wanted, (list, tuple)) or not wanted or any(w not in ORDER for w in wanted):
        raise ReaderError(f"Choose at least one language for the explanation: {', '.join(ORDER)}.")
    return tuple(l for l in ORDER if l in wanted)


ASKING = ("pay", "reply", "appear", "agree")  # deadlines by which the letter wants something. Objecting or cancelling is possible, not asked.


def _count(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def read_document(files: list[Path], page_folder: Path, reader: Reader, *, arrived: date | None, served: date | None,
                  invented: bool, redacted: bool, explain_in: tuple[str, ...] = EXPLAIN_IN,
                  progress: Callable[[str], None] = lambda _: None,
                  finished: Callable[[int, dict], None] = lambda *_: None) -> dict:
    """`progress` hears what starts, `finished` gets the number and record of each step. Neither is told what the letter says."""
    check_allowed(reader, invented=invented, redacted=redacted)
    result: dict = {
        "reader": {"id": reader.id, "name": reader.name, "version": reader.version, "local": reader.local},
        "pipeline": PIPELINE_VERSION, "prompt": PROMPT_VERSION, "read_at": datetime.now().isoformat(timespec="seconds"),
        "arrival_date": arrived.isoformat() if arrived else None, "served_date": served.isoformat() if served else None,
        "steps": [], "error": None,
    }
    begun = time.monotonic()

    def done(note: str, ok: bool = True) -> None:
        nonlocal begun
        now = time.monotonic()
        result["steps"].append({"name": STEPS[len(result["steps"])], "seconds": round(now - begun, 1), "note": note, "ok": ok})
        finished(len(result["steps"]), result["steps"][-1])
        begun = now

    try:
        progress(STEPS[0])
        pages = load_pages(files, page_folder)
        if needs_copy(pages, reader):
            progress(LOAD_MODEL)
            before = time.monotonic()
            reader.prepare()
            begun += time.monotonic() - before  # loading is not part of the reading time
            pages = copy_pages(reader, pages, page_folder, lambda part: progress(f"{STEPS[0]}: {part}"))
        text = "\n".join(p.text for p in pages)
        language = language_of(text)
        source = "text in the file" if all(p.text_from == "file" for p in pages) else "text recognition"
        # Which engine read the pictures: two engines read differently, so a reading names its own (rule 6)
        result["text_recognition"] = None if source == "text in the file" else text_engine().version()
        if copied := next((p.copied_by for p in pages if p.copied_by), ""):
            result["text_recognition"] += f", Arabic copied by {copied}"
        done(f"{_count(len(pages), 'page')}, {source}, {LANGUAGES.get(language, 'unknown language')}")

        if language in LANGUAGES and language not in reader.languages:
            raise ReaderError(f"This model cannot read {LANGUAGES[language]}. Choose another model.")
        if not text.strip():
            raise ReaderError("No text could be read. A new photo may help.")

        progress(LOAD_MODEL)
        reader.prepare()
        begun = time.monotonic()  # loading happens once for many letters, so it is not part of the reading time
        progress(STEPS[1])
        raw = extract(reader, pages, lambda part: progress(f"{STEPS[1]}: {part.lower()}"))
        done(f"{_count(len(raw['amounts']), 'amount')} and {_count(len(raw['deadlines']), 'deadline passage')} reported by the model")

        progress(STEPS[2])
        checked = check(raw, pages, arrived, served)
        look = second_look(reader, pages, page_folder, checked, lambda part: progress(f"{STEPS[2]}: {part}"))
        if look:
            checked = check(raw, pages, arrived, served, look)
        result["second_look"] = {"pages": look.pages, "failed": look.failed} if look else None
        result.update(checked)
        doubtful = sum(not f["certain"] for f in checked["facts"])
        extra = sum(f["found_by"] == "code" and f["kind"] == "deadline" for f in checked["facts"])
        done(f"{len(checked['facts']) - doubtful} of {len(checked['facts'])} details confirmed in the letter"
             + (f", {_count(extra, 'deadline passage')} the model missed" if extra else "")
             + (f", {sum(f['twice'] for f in checked['facts'])} read twice with the same result" if look and look.pages else "")
             + (f", no second look at {_count(len(look.failed), 'page')}" if look and look.failed else ""))
        unsure = sum(not d["certain"] for d in checked["deadlines"])
        done(f"{len(checked['deadlines'])} found" + (f", {unsure} uncertain" if unsure else ""))

        result["explanations"] = {}
        letter = material(reader, pages, lambda part: progress(f"{STEPS[4]}: {part[0].lower() + part[1:]}"))
        result["explained"] = {"parts": letter.parts, "pages": letter.pages, "left_out": letter.left_out}
        facts = facts_for_model(checked, letter.long)
        for target in explain_in:
            entry: dict = {"deadlines": deadline_sentences(checked["deadlines"], target)}
            if target not in reader.languages:
                entry["missing"] = f"This model cannot write {LANGUAGES[target]}."
            else:
                progress(f"{STEPS[4]} in {LANGUAGES[target]}")
                try:
                    entry.update(explain(reader, target, facts, letter))
                    entry["summary"], entry["request"] = written(entry["summary"], target), request_or_gap(written(entry["request"], target), target)
                    entry["problems"] = problems({k: entry[k] for k in ("summary", "request")}, text, target, checked["facts"])
                    asked = any(f["kind"] == "request" and f["page"] and not only_allows(f["source_text"]) for f in checked["facts"]) or any(d["action"] in ASKING or (d["action"] == "other" and d["certain"]) for d in checked["deadlines"])
                    if not asked and entry["request"] not in NO_REQUEST:
                        entry["problems"].append(UNBACKED)
                except ReaderError as e:
                    entry["missing"] = str(e)
                progress(f"{STEPS[4]}: the important points")
                entry["important"] = important_points(reader, pages, target, checked["deadlines"], lambda part: progress(f"{STEPS[4]}: the important points, {part}"))
            result["explanations"][target] = entry
        done_in = [LANGUAGES[t] for t in explain_in if "missing" not in result["explanations"][t]]
        missing = [LANGUAGES[t] for t in explain_in if "missing" in result["explanations"][t]]
        how = f", from notes on {letter.parts} parts" if letter.parts > 1 else ""
        done(", ".join(done_in + [f"{m} missing" for m in missing]) + how, ok=not missing)
    except (ReaderError, MacError, RecognitionError, UnreadableFile) as e:
        result["error"] = str(e)
        done(str(e), ok=False)
    result["seconds"] = round(sum(s["seconds"] for s in result["steps"]), 1)
    return result
