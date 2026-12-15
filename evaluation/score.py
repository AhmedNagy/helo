"""Scores as defined in docs/evaluation.md#targets. Gives totals only, never names or text."""

from __future__ import annotations

import re
from dataclasses import dataclass
from statistics import median

from rapidfuzz import fuzz

TARGETS = {
    "critical": ("Critical deadlines handled", "Correct, or marked uncertain", 1.0),
    "wrong_certain": ("Wrong deadlines shown as certain", "Wrong or invented dates not marked uncertain", 0),
    "details": ("Basic details", "Sender, type and amounts correct", 0.95),
    "confirm": ("Documents needing confirmation", "At least one detail marked uncertain", 0.30),
    "explanations": ("Explanations", "Judged correct and complete by a fluent speaker", 0.95),
}


def same_name(a: str, b: str) -> bool:
    a, b = (re.sub(r"[^\w]+", " ", x or "").lower().strip() for x in (a, b))
    return bool(a and b) and (a == b or fuzz.token_set_ratio(a, b) >= 92)


@dataclass
class Outcome:
    """How one result compares with the answers."""

    deadlines: list[dict]  # each labelled deadline: action, date, critical, state (correct, uncertain, missed)
    wrong_certain: list[dict]  # dates shown as certain that are not in the answers
    details: dict[str, bool]
    needs_confirmation: bool
    judged: dict[str, bool]
    failed: bool


def compare(label: dict, reading: dict) -> Outcome:
    failed = bool(reading.get("error"))
    found = reading.get("deadlines", [])
    rows = []
    for want in label["deadlines"]:
        exact = [d for d in found if d["date"] == want["date"]]
        same_action = [d for d in found if d["action"] == want["action"]]
        if any(d["certain"] for d in exact):
            state = "correct"
        elif exact or any(not d["certain"] for d in same_action):
            state = "uncertain"
        else:
            state = "missed"
        rows.append({k: want[k] for k in ("action", "date", "critical")} | {"state": state})
    dates = {d["date"] for d in label["deadlines"]}
    facts = reading.get("facts", [])
    sender = next((f["value"] for f in facts if f["kind"] == "sender"), None)
    amounts = {float(f["value"].split()[0]) for f in facts if f["kind"] == "amount" and f["value"]}
    return Outcome(
        rows, [d for d in found if d["certain"] and d["date"] not in dates],
        {"sender": same_name(sender, label["sender"]), "type": reading.get("type") == label["type"],
         "amounts": all(a["value"] in amounts for a in label["amounts"])},
        failed or bool(reading.get("needs_confirmation")), {k: v for k, v in reading.get("judged", {}).items() if v is not None}, failed)


def measure(outcomes: list[Outcome]) -> dict:
    """The five measures for one group of documents. A failed reading counts against every one it touches."""
    critical = [d for o in outcomes for d in o.deadlines if d["critical"]]
    handled = sum(d["state"] != "missed" for d in critical)
    details = [v for o in outcomes for v in o.details.values()]
    judged = [v for o in outcomes for v in o.judged.values()]
    wrong, confirm = sum(len(o.wrong_certain) for o in outcomes), sum(o.needs_confirmation for o in outcomes)

    def share(part: int, whole: int) -> dict:
        return {"part": part, "whole": whole}

    return {
        "documents": len(outcomes), "failed": sum(o.failed for o in outcomes),
        "critical": share(handled, len(critical)) | {"met": handled == len(critical) if critical else None,
                                                     "certain": sum(d["state"] == "correct" for d in critical)},
        "wrong_certain": {"part": wrong, "whole": None, "met": wrong == 0 if outcomes else None},
        "details": share(sum(details), len(details)) | {"met": sum(details) >= 0.95 * len(details) if details else None},
        "confirm": share(confirm, len(outcomes)) | {"met": confirm < 0.30 * len(outcomes) if outcomes else None},
        "explanations": share(sum(judged), len(judged)) | {"met": sum(judged) >= 0.95 * len(judged) if judged else None},
        # "Rule of three": what zero misses still cannot rule out.
        "could_still_miss": round(min(1.0, 3 / len(critical)), 2) if critical and handled == len(critical) else None,
    }


GROUPS = ("samples", "development", "final")


def group_of(document) -> str | None:
    """Invented documents are easier to read, so they are always reported apart."""
    return "samples" if document.meta["invented"] else document.meta["set"]


def scores(documents: list, reader: str) -> dict:
    """Everything for one reader, by group and language."""
    out: dict = {}
    for group in GROUPS:
        members = [d for d in documents if group_of(d) == group]
        labelled = [(d, l) for d in members if (l := d.label)]
        tainted = [d for d, l in labelled if l.get("written_after_reading")]
        pairs = [(d, l, r) for d, l in labelled if not l.get("written_after_reading") and (r := d.reading(reader))]
        out[group] = {
            "total": len(members), "labelled": len(labelled), "scored": len(pairs), "left_out": len(tainted),
            "languages": {lang: measure([compare(l, r) for d, l, r in pairs if d.meta["language"] == lang])
                          for lang in ("de", "en", "ar") if any(d.meta["language"] == lang for d, _, _ in pairs)},
            "stale": len({(r["pipeline"], r["prompt"]) for _, _, r in pairs}) > 1,
        }
    return out


def comparison(documents: list) -> dict:
    """Every model that has read something, side by side, by group and language."""
    names: dict[str, str] = {}
    out: dict = {group: {} for group in GROUPS}
    for d in documents:
        if not (label := d.label) or label.get("written_after_reading"):
            continue
        for id, reading in d.newest_by_reader().items():
            names[id] = reading["reader"]["name"]
            out[group_of(d)].setdefault(d.meta["language"], {}).setdefault(id, []).append((label, reading))
    return {group: {lang: [{"reader": id, "name": names[id], "seconds": round(median(r["seconds"] for _, r in pairs)),
                            "pipelines": sorted({r["pipeline"] for _, r in pairs}), **measure([compare(l, r) for l, r in pairs])}
                           for id, pairs in sorted(readers.items())]
                    for lang in ("de", "en", "ar") if (readers := languages.get(lang))}
            for group, languages in out.items()}
