"""The workbench's web server. Reachable from this computer only, unless started with `--network`.

Phase 1 test tool, not the Phase 2 application: one access code instead of accounts, one user, files instead of a database.
"""

from __future__ import annotations

import socket
from datetime import date
import subprocess
import sys
from pathlib import Path

import uvicorn
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from helo.deadlines import RULES
from helo.reading.deep import VERSION as DETAIL_VERSION
from helo.reading.extract import ACTIONS, AMOUNT_KINDS, PROMPT_VERSION, TYPES
from helo.reading.important import KINDS
from helo.reading.models import ReaderError, available_readers, check_allowed, default_reader, usual_reader
from helo.reading.pages import load_pages
from helo.reading.pipeline import PIPELINE_VERSION, STEPS, explanation_languages

from ..console import Console, Silent
from ..jobs import Jobs
from ..labelling import count, pickable
from ..score import TARGETS, compare, comparison, group_of, scores
from ..store import (TARGET_COUNTS, TARGET_DEVELOPMENT, TARGET_EXTRA, TARGET_FINAL, TARGET_TOTAL, Document, Store, StoreError,
                     private_location)
from .access import OPEN, WAIT, Access, network_address

STATIC = Path(__file__).parent / "static"


def _disk_encrypted() -> bool | None:
    if sys.platform != "darwin":
        return None
    try:
        return "FileVault is On" in subprocess.run(["fdesetup", "status"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None


def _in_cloud(folder: Path) -> bool:
    return any(p in str(folder) for p in ("Mobile Documents", "CloudStorage", "Dropbox", "OneDrive", "Google Drive"))


def create_app(store: Store, port: int, demo: bool = False, console: Console | None = None,
               access: Access | None = None) -> FastAPI:
    app = FastAPI(title="Helo workbench", docs_url=None, redoc_url=None, openapi_url=None)
    say = (console or Silent()).say
    jobs = app.state.jobs = Jobs(store, console)
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"} | ({f"{access.address}:{port}"} if access else set())

    @app.middleware("http")
    async def protect(request: Request, call_next):
        # Other websites open in the same browser must not reach these documents.
        if request.headers.get("host") not in hosts:
            say("Refused a request sent to another address")
            return JSONResponse({"detail": "Unknown address."}, 403)
        if request.method not in ("GET", "HEAD") and request.headers.get("x-helo") != "1":
            say("Refused a change that did not come from the workbench")
            return JSONResponse({"detail": "Not sent by the workbench."}, 403)
        # Judged by where the connection comes from. The address a device claims to visit proves nothing.
        if access and request.client.host != "127.0.0.1" and request.url.path not in OPEN and not access.signed_in(request.cookies):
            if request.url.path == "/":
                return RedirectResponse("/sign-in", 303, {"Cache-Control": "no-store"})
            return JSONResponse({"detail": "Type the access code first."}, 401)
        response = await call_next(request)
        response.headers.update({
            "Content-Security-Policy": "default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
            "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cross-Origin-Resource-Policy": "same-origin", "Cache-Control": "no-store"})
        return response

    @app.exception_handler(StoreError)
    @app.exception_handler(ReaderError)
    async def user_error(_, error):
        say(f"Not done: {error}")
        return JSONResponse({"detail": str(error)}, 400)

    def find(id: str) -> Document:
        try:
            return store.get(id)
        except KeyError:
            raise HTTPException(404, "This document does not exist.") from None

    def reader_of(id: str | None):
        readers, _ = available_readers()
        reader = next((r for r in readers if r.id == id), None) if id else default_reader(readers)
        if not reader:
            raise StoreError("This model is not available right now. See “How it works”.")
        return reader

    def also_found(d: Document, shown: dict) -> list[dict]:
        """Dates that another model found in this letter and the shown result does not have. Two readings that differ are never settled silently."""
        dates = {x["date"] for x in shown["deadlines"]}
        told = ("arrival_date", "served_date")
        return [{"action": x["action"], "date": x["date"]} for id, other in d.newest_by_reader().items()
                if id != shown["reader"]["id"] and not other["error"] and other["pipeline"] == shown["pipeline"] and all(other.get(k) == d.meta.get(k) for k in told)
                for x in other["deadlines"] if x["date"] and x["date"] not in dates]

    def result_of(d: Document, reader: str | None) -> dict | None:
        """With "simple", the one result the simple page shows: that of the usual model, if there is one."""
        return d.shown(usual_reader()) if reader == "simple" else d.reading(reader)

    def summary(d: Document, result: dict | None) -> dict:
        label = d.label
        locked = d.meta["set"] == "final" and not store.final_opened() and not d.sample
        state = ("reading" if jobs.busy(d.id) else "locked" if locked else "answers" if not label and d.meta["set"] != "household" else "ready" if not result
                 else "failed" if result["error"] else "read")
        out = {"id": d.id, "sample": d.sample, "group": group_of(d), "state": state,
               **{k: d.meta.get(k) for k in ("title", "language", "set", "invented", "redacted", "arrival_date", "served_date", "added", "done", "confirmed")},
               "has_answers": bool(label), "late_answers": bool(label and label.get("written_after_reading"))}
        if result and not locked:
            points = next((e["important"]["points"] for e in result.get("explanations", {}).values() if "important" in e), [])
            asked = any(f["kind"] == "request" and f["page"] for f in result.get("facts", []))  # a rule in a contract is no next step
            out["result"] = {
                "type": result.get("type"), "error": result["error"], "needs_confirmation": result.get("needs_confirmation"),
                "sender": next((f["value"] for f in result.get("facts", []) if f["kind"] == "sender"), None),
                "headline": points[0]["text"] if points else None, "asks": next((p["text"] for p in points if p["kind"] == "do"), None) if asked else None,
                "warnings": sum(f["kind"] == "warning" for f in result.get("facts", [])),
                "deadlines": [{k: x[k] for k in ("action", "date", "certain", "critical")} for x in result.get("deadlines", [])]}
            if label and not result["error"]:
                c = compare(label, result)
                out["result"]["verdict"] = ("wrong" if c.wrong_certain or any(x["state"] == "missed" and x["critical"] for x in c.deadlines)
                                            else "check" if not all(c.details.values()) or any(x["state"] == "missed" for x in c.deadlines) else "right")
        return out

    # --- Overview and settings ---------------------------------------------------------

    @app.get("/api/state")
    def state(reader: str | None = None):
        readers, checked = available_readers()
        usual = default_reader(readers)
        chosen = next((r for r in readers if r.id == reader), usual)
        documents = store.documents()
        labels = {d.id: d.label for d in documents}
        real = [d for d in documents if not d.sample and d.meta["set"] != "household"]
        wanted = "simple" if reader == "simple" else chosen.id if chosen else None
        return {
            "demo": demo, "private_folder": str(store.private) if store.private and not demo else None, "private_default": str(private_location()),
            "private_ready": store.private is not None,
            "network": access.url if access else None,
            "safety": {"outside_repository": True, "disk_encrypted": _disk_encrypted(), "in_cloud": _in_cloud(store.private) if store.private else None},
            "readers": [{"id": r.id, "name": r.name, "version": r.version, "local": r.local, "languages": r.languages} for r in readers],
            "checked": checked, "reader": chosen.id if chosen else None, "default_reader": usual.id if usual else None,
            "documents": [summary(d, result_of(d, wanted)) for d in documents],
            "jobs": jobs.list(), "final_opened": store.final_opened(),
            "collection": {
                "total": len(real), "target": TARGET_TOTAL, "labelled": sum(bool(labels[d.id]) for d in real),
                "development": sum(d.meta["set"] == "development" for d in real), "development_target": TARGET_DEVELOPMENT,
                "final": sum(d.meta["set"] == "final" for d in real), "final_target": TARGET_FINAL,
                "suggested_set": {l: store.suggest_set(l) for l in TARGET_COUNTS},
                "languages": {l: {"count": sum(d.meta["language"] == l for d in real), "target": t} for l, t in TARGET_COUNTS.items()},
                "extra": {k: {"count": sum(bool(labels[d.id] and labels[d.id].get(k)) for d in real), "target": t} for k, t in TARGET_EXTRA.items()},
                "critical": sum(any(x["critical"] for x in labels[d.id]["deadlines"]) for d in real if labels[d.id]), "critical_target": 40},
            "words": {"types": TYPES, "actions": ACTIONS, "amount_kinds": AMOUNT_KINDS, "important": KINDS, "steps": STEPS},
            "targets": {k: {"name": n, "how": h, "target": t} for k, (n, h, t) in TARGETS.items()},
            "versions": {"pipeline": PIPELINE_VERSION, "prompt": PROMPT_VERSION, "detail": DETAIL_VERSION},
        }

    @app.get("/api/rules")
    def rules():
        return [vars(r) for r in RULES.values()]

    @app.get("/api/scores")
    def get_scores(reader: str | None = None):
        return scores(store.documents(), reader_of(reader).id)

    @app.get("/api/comparison")
    def get_comparison():
        return comparison(store.documents())

    @app.post("/api/private-folder")
    def create_private():
        store.create_private()
        say("Private folder created")
        return {"ok": True}

    @app.post("/api/final-test")
    def open_final():
        store.open_final()
        say("Final test opened")
        return {"ok": True}

    # --- Documents -------------------------------------------------------------------------

    @app.post("/api/documents")
    async def add(files: list[UploadFile] = File(...), language: str = Form(...), title: str = Form(""), arrival_date: str = Form(""),
                  served_date: str = Form(""), invented: bool = Form(False), set: str = Form("")):
        document = store.add([await f.read() for f in files], {
            "language": language, "title": title, "arrival_date": arrival_date or None, "served_date": served_date or None,
            "invented": invented, "set": set or None})
        say(f"{document.id}  Added, {len(files)} file{'s' if len(files) != 1 else ''}")
        return {"id": document.id}

    @app.get("/api/documents/{id}")
    def get(id: str, reader: str | None = None):
        d = find(id)
        result, label = result_of(d, reader), d.label
        out = summary(d, result)
        try:
            pages = load_pages(d.files, d.pages)
            out["pages"] = [{"number": p.number, "width": p.width, "height": p.height, "text_from": p.text_from,
                             "lines": pickable(p, d.meta["language"])} for p in pages]
        except Exception as e:  # noqa: BLE001 - the page stays usable when a file is broken
            out["pages"], out["page_error"] = [], str(e) if isinstance(e, RuntimeError) else type(e).__name__
        out["label"] = label
        if out["state"] != "locked" and result:
            out["reading"] = result | {"old": result["pipeline"] != PIPELINE_VERSION or result["prompt"] != PROMPT_VERSION}
            if reader == "simple" and not result["error"]:
                out["reading"]["also_found"] = also_found(d, result)
            if label and not result["error"]:
                out["comparison"] = vars(compare(label, result))
        return out

    @app.get("/api/count")
    def counted(start: str, number: int, unit: str):
        try:
            return count(date.fromisoformat(start), number, unit)
        except ValueError as e:
            raise StoreError(str(e) if "Count" in str(e) or "number" in str(e) else "Choose the day to count from.") from None

    @app.patch("/api/documents/{id}")
    async def change(id: str, request: Request):
        find(id)
        store.update(id, await request.json())
        say(f"{id}  Details changed")
        return {"ok": True}

    @app.delete("/api/documents/{id}")
    def delete(id: str):
        find(id)
        if jobs.busy(id):
            raise StoreError("This document is being read. Try again when it is finished.")
        store.delete(id)
        say(f"{id}  Deleted")
        return {"ok": True}

    @app.put("/api/documents/{id}/answers")
    async def answers(id: str, request: Request):
        find(id).save_label(await request.json())
        say(f"{id}  Correct answers saved")
        return {"ok": True}

    @app.post("/api/documents/{id}/judge")
    async def judge(id: str, request: Request):
        body = await request.json()
        find(id).judge(str(body.get("reading")), str(body.get("language")), body.get("good"))
        say(f"{id}  Explanation judged")
        return {"ok": True}

    @app.get("/api/documents/{id}/pages/{number}")
    def page_image(id: str, number: int):
        path = find(id).pages / f"page-{number}.jpg"
        if not path.exists():
            raise HTTPException(404, "This page does not exist.")
        return FileResponse(path, media_type="image/jpeg")

    # --- Reading -----------------------------------------------------------------------------

    @app.post("/api/read")
    async def start(request: Request):
        body = await request.json()
        reader, explain_in = reader_of(body.get("reader")), explanation_languages(body.get("explain_in"))
        chosen = [find(i) for i in body.get("ids", [])]
        for d in chosen:
            store.check_readable(d)
            check_allowed(reader, invented=d.meta["invented"], redacted=d.meta["redacted"])
        for d in chosen:
            jobs.add(d, reader, explain_in)
        return {"started": len(chosen)}

    @app.post("/api/documents/{id}/detail")
    async def detail(id: str, request: Request):
        body, d = await request.json(), find(id)
        reader, (language,) = reader_of(body.get("reader")), explanation_languages([body.get("language")])
        store.check_readable(d)
        check_allowed(reader, invented=d.meta["invented"], redacted=d.meta["redacted"])
        result = d.reading(reader.id)
        if not result or result["error"]:
            raise StoreError("Let Helo read this letter first.")
        jobs.add(d, reader, detail=language)
        return {"ok": True}

    @app.post("/api/read/stop")
    def stop():
        jobs.cancel_waiting()
        return {"ok": True}

    if access:
        @app.get("/sign-in")
        def sign_in_page():
            return FileResponse(STATIC / "sign-in.html")

        @app.post("/api/sign-in")
        async def sign_in(request: Request):
            body = await request.json()
            try:
                session = access.sign_in(str(body.get("code", "")))
            except PermissionError:
                raise HTTPException(429, f"Too many wrong codes. Wait {WAIT} seconds and try again.") from None
            if not session:
                say("Another device typed a wrong access code")
                raise HTTPException(403, "This code is not right. Look at the terminal again: the code changes at every start.")
            say("Another device signed in")
            response = JSONResponse({"ok": True})
            response.set_cookie(access.cookie, session, httponly=True, samesite="strict", max_age=30 * 86400)
            return response

    @app.get("/")
    def home():
        return FileResponse(STATIC / "index.html")

    @app.get("/letters")
    def letters():
        return FileResponse(STATIC / "letters.html")

    app.mount("/", StaticFiles(directory=STATIC))
    return app


def _listen(address: str, port: int) -> socket.socket:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind((address, port))
    except OSError:
        s.close()
        raise StoreError(f"Port {port} is already in use. Is the workbench still running? Stop it, or choose another port with --port.") from None
    return s


def serve(store: Store, port: int, demo: bool, network: bool = False) -> None:
    console = Console()
    access = None
    if network:
        if not (address := network_address()):
            raise StoreError("This computer has no address in a home network. Connect it to your Wi-Fi or cable first.")
        access = Access(address, port)
    sockets = [_listen(a, port) for a in ("127.0.0.1", *([access.address] if access else []))]
    documents = store.documents()
    samples = sum(d.sample for d in documents)
    readers, _ = available_readers()
    for name, value in [
        ("Open", f"http://localhost:{port}"),
        *([("Network", f"{access.url} for other devices in your network"), ("Code", access.code)] if access else []),
        ("Letters", f"{samples} invented" + (", demo: the private folder is not used" if demo else f", {len(documents) - samples} of yours")),
        ("Model", usual.name if (usual := default_reader(readers)) else "Helo's model is not available, see “How it works”"),
        ("Version", PIPELINE_VERSION), ("Stop", "Ctrl+C")]:
        console.say(f"{name:9}{value}", stamp=False)
    console.say()
    app = create_app(store, port, demo, console, access)
    try:
        uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False, proxy_headers=False)).run(sockets=sockets)
    except KeyboardInterrupt:
        pass
    console.now(None)
    for job in app.state.jobs.list():
        console.say(f"{job['document']}  {'Interrupted, nothing was saved' if job['state'] == 'reading' else 'Was still waiting'}. Start the reading again when you need it")
    console.say("Workbench stopped")
