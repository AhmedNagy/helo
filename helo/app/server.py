"""The family app's server: the API under /api, and the built interface from web/dist.

Every request but signing in needs a session (R24). Its household decides what the request can reach, through
`Database.household()`. On this computer alone, the server may act for one person without signing in (D56), for
development; in the home network it never does.
"""

from __future__ import annotations

import logging
import mimetypes
import secrets
import threading
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID

__all__ = ["Person", "create_app"]

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from starlette.background import BackgroundTask

from helo.db import Database
from helo.reading.extract import ACTIONS, PROMPT_VERSION
from helo.reading import meaning
from helo.reading.models import Reader, usual_reader
from helo.reading.pages import load_pages
from helo.reading.pipeline import PIPELINE_VERSION

from . import ask, bank, calendar, mail, members, queue, store
from .export import export
from .auth import Auth, Person, TooMany, device_name, token_hash
from .cache import Cache
from .worker import Worker, installed_readers

WEB = Path(__file__).resolve().parents[2] / "web" / "dist"
mimetypes.add_type("application/manifest+json", ".webmanifest")  # so phones offer "Add to Home Screen"
MAX_REQUEST = 220 * 1024 * 1024  # a few large files at once
log = logging.getLogger("helo.server")


@dataclass
class ModelCheck:
    """Whether Helo's usual model is installed. Looking takes a moment, so the answer is kept for a minute."""

    readers: Callable[[], list[Reader]]
    _ready: bool | None = None
    _at: float = 0.0
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def ready(self) -> bool | None:
        if time.monotonic() - self._at > 60 and self._lock.acquire(blocking=False):
            threading.Thread(target=self._look, daemon=True).start()
        return self._ready

    def _look(self) -> None:
        try:
            self._ready = any(r.id == usual_reader() for r in self.readers())
        finally:
            self._at = time.monotonic()
            self._lock.release()


LOCAL = ("127.0.0.1", "localhost")


def create_app(db: Database, cache: Cache, *, port: int, hosts: tuple[str, ...] = (), secure: bool = False,
               acting_as: Person | None = None, work: bool = True, readers: Callable[[], list[Reader]] = installed_readers,
               web: Path = WEB, embedder: meaning.Embedder | None = None, can_embed: Callable[[], bool] | None = None) -> FastAPI:
    """`hosts`: further names and addresses it answers to, such as your-mac.local. `acting_as`: this computer only."""
    if acting_as and set(hosts) - set(LOCAL):
        raise ValueError("Acting for a person without signing in is only allowed on this computer alone.")
    stop = threading.Event()
    auth = Auth(db)
    embedder = embedder or meaning.Embedder()  # one process for the worker and for search
    can_embed = can_embed or (lambda: meaning.installed())
    cookie = "__Host-helo" if secure else "helo"  # __Host-: only this exact address may set or read it

    @asynccontextmanager
    async def lifespan(_):
        # Exports left behind when Helo stopped during a download hold a household's letters: away with them.
        for leftover in (cache.root / "exports").glob("*.zip"):
            leftover.unlink(missing_ok=True)
        if work:
            threading.Thread(target=Worker(db, cache, readers, embedder, can_embed).run, args=(stop,), daemon=True, name="helo-worker").start()
        yield
        stop.set()
        embedder.close()

    app = FastAPI(title="Helo", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    allowed = {f"{h}:{port}" for h in (*LOCAL, *hosts)}
    model = ModelCheck(readers)

    @app.middleware("http")
    async def protect(request: Request, call_next):
        # Other websites open in the same browser must not reach these letters.
        if request.headers.get("host") not in allowed:
            return JSONResponse({"detail": "Unknown address."}, 403)
        if request.method not in ("GET", "HEAD") and request.headers.get("x-helo") != "1":
            return JSONResponse({"detail": "Not sent by Helo."}, 403)
        if request.method in ("POST", "PUT", "PATCH", "DELETE") and "transfer-encoding" in request.headers:
            return JSONResponse({"detail": "Send the size of the request."}, 411)  # the size limit below needs it
        try:
            size = int(request.headers.get("content-length") or 0)
        except ValueError:
            return JSONResponse({"detail": "Unknown size."}, 400)
        if size > MAX_REQUEST:
            return JSONResponse({"detail": "These files are too large together. Add them in several letters."}, 413)
        # Nobody signed in: refused before an upload is read. Whether a cookie is genuine is checked afterwards.
        if (not acting_as and request.method != "GET" and request.url.path.startswith("/api/") and request.url.path not in ("/api/sign-in", "/api/setup")
                and not request.cookies.get(cookie)):
            return JSONResponse({"detail": "Please sign in."}, 401)
        response = await call_next(request)
        response.headers.update({
            "Content-Security-Policy": "default-src 'self'; img-src 'self' blob: data:; style-src 'self'; script-src 'self'; "
                                       "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
            "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cross-Origin-Resource-Policy": "same-origin",
            "Cross-Origin-Opener-Policy": "same-origin"})
        if secure:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        if request.url.path.startswith("/api/") or not request.url.path.startswith("/assets/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(store.Refused)
    async def refused(_, error: store.Refused):
        body = {"detail": str(error), "code": error.code, "params": error.params}
        if isinstance(error, store.Duplicate):
            body["id"] = str(error.id)
        return JSONResponse(body, error.status)

    @app.exception_handler(TooMany)
    async def too_many(_, error: TooMany):
        return JSONResponse({"detail": str(error), "code": error.code, "params": {"minutes": error.wait}}, 429)

    def client(request: Request) -> str:
        return request.client.host if request.client else ""

    def who(request: Request) -> Person:
        if acting_as:
            return acting_as
        person = auth.person(request.cookies.get(cookie))
        if not person:
            raise store.Refused("Please sign in.", "sign_in", status=401)
        return person

    # --- The first setup (D82) --------------------------------------------------------------------------------------

    def at_this_computer(request: Request) -> bool:
        """Whoever comes first manages the first household, so it must be somebody at Helo's own computer."""
        return client(request) in ("127.0.0.1", "::1", *hosts)

    @app.get("/api/setup")
    def setup_state(request: Request):
        return {"needed": not acting_as and members.setup_needed(db), "here": at_this_computer(request)}

    @app.post("/api/setup")
    async def setup(request: Request):
        if acting_as:
            raise store.Refused("This computer is already signed in.", "already_signed_in")
        if not at_this_computer(request):
            raise store.Refused("Set up Helo on the computer it runs on.", "setup_elsewhere", status=403)
        body = await request.json()
        password = str(body.get("password") or "")
        login = members.first_setup(db, household=body.get("household"), name=body.get("name"), login=body.get("login"),
                                    password=password, language=body.get("language"))
        log.info("The first household was set up in the browser")
        return signed_in(request, login, password)

    # --- Signing in -------------------------------------------------------------------------------------------------

    @app.post("/api/sign-in")
    async def sign_in(request: Request):
        if acting_as:
            raise store.Refused("This computer is already signed in.", "already_signed_in")
        body = await request.json()
        return signed_in(request, str(body.get("login") or ""), str(body.get("password") or ""))

    def signed_in(request: Request, login: str, password: str) -> JSONResponse:
        token, person = auth.sign_in(login, password, address=client(request), device=device_name(request.headers.get("user-agent", "")))
        response = JSONResponse({"name": person.name})
        response.set_cookie(cookie, token, max_age=365 * 86400, path="/", secure=secure, httponly=True, samesite="strict")
        return response

    @app.post("/api/sign-out")
    def sign_out(request: Request, person: Person = Depends(who)):
        if person.session:
            auth.sign_out(person, address=client(request))
        response = JSONResponse({"ok": True})
        response.delete_cookie(cookie, path="/", secure=secure, httponly=True, samesite="strict")
        return response

    @app.get("/api/me/devices")
    def devices(person: Person = Depends(who)):
        with db.household(person.household) as conn:
            rows = conn.execute("""SELECT id, device, created_at, last_seen_at FROM sessions WHERE user_id = %s AND expires_at > now()
                                   ORDER BY last_seen_at DESC""", [person.user]).fetchall()
        return [r | {"this": r["id"] == person.session} for r in rows]

    @app.delete("/api/me/devices/{session}")
    def forget_device(session: UUID, request: Request, person: Person = Depends(who)):
        if not auth.sign_out(person, session, address=client(request)):
            raise store.NotFound("This device is not signed in.", "device_not_found")
        return {"ok": True}

    @app.put("/api/me/password")
    async def password(request: Request, person: Person = Depends(who)):
        if not person.session:
            raise store.Refused("Sign in first to change the password.", "sign_in")
        body = await request.json()
        auth.change_password(person, str(body.get("current") or ""), str(body.get("new") or ""), address=client(request))
        return {"ok": True}

    # --- Who is asking -------------------------------------------------------------------------------------------

    @app.get("/api/me")
    def me(person: Person = Depends(who)):
        with db.household(person.household) as conn:
            user = conn.execute("SELECT name, language, explain_in, is_admin FROM users WHERE id = %s", [person.user]).fetchone()
        return {"household": person.household_name, "user": user, "model_ready": model.ready(), "signed_in": person.session is not None,
                "versions": {"pipeline": PIPELINE_VERSION, "prompt": PROMPT_VERSION}, "actions": ACTIONS}

    @app.patch("/api/me")
    async def change_me(request: Request, person: Person = Depends(who)):
        body = await request.json()
        change = {}
        if "language" in body:
            if body["language"] not in store.LANGUAGES:
                raise store.Refused("Choose German, English or Arabic.", "app_language")
            change["language"] = body["language"]
        if "explain_in" in body:
            wanted = body["explain_in"]
            if not isinstance(wanted, list) or not wanted or any(l not in store.LANGUAGES for l in wanted):
                raise store.Refused("Choose at least one language for the explanation.", "explain_languages")
            change["explain_in"] = [l for l in store.LANGUAGES if l in wanted]
        with db.household(person.household) as conn:
            for k, v in change.items():
                conn.execute(f"UPDATE users SET {k} = %s WHERE id = %s", [v, person.user])  # k is language or explain_in
        return {"ok": True}

    # --- People of the household ------------------------------------------------------------------------------------

    @app.get("/api/people")
    def people(person: Person = Depends(who)):
        with db.household(person.household) as conn:
            return store.people(conn)

    @app.post("/api/people")
    async def add_person(request: Request, person: Person = Depends(who)):
        body = await request.json()
        with db.household(person.household) as conn:
            return store.add_person(conn, body.get("name"), person.user)

    @app.patch("/api/people/{id}")
    async def rename_person(id: str, request: Request, person: Person = Depends(who)):
        body = await request.json()
        with db.household(person.household) as conn:
            store.rename_person(conn, id, body.get("name"), person.user)
        return {"ok": True}

    @app.delete("/api/people/{id}")
    def remove_person(id: str, person: Person = Depends(who)):
        with db.household(person.household) as conn:
            store.remove_person(conn, id, person.user)
        return {"ok": True}

    # --- Who of them may sign in. For the people who manage the household (D82) ------------------------------------------

    @app.get("/api/sign-ins")
    def sign_ins(person: Person = Depends(who)):
        with db.household(person.household) as conn:
            admin_only(conn, person)
            return [s | {"you": s["id"] == person.user} for s in members.sign_ins(conn)]

    @app.post("/api/sign-ins")
    async def add_sign_in(request: Request, person: Person = Depends(who)):
        body = await request.json()
        with db.household(person.household) as conn:
            admin_only(conn, person)
            return members.add(conn, person.user, person=body.get("person"), login=body.get("login"), password=body.get("password"),
                               language=body.get("language"))

    @app.put("/api/sign-ins/{id}/password")
    async def new_password(id: str, request: Request, person: Person = Depends(who)):
        body = await request.json()
        with db.household(person.household) as conn:
            admin_only(conn, person)
            members.set_password(conn, person.user, id, body.get("password"))
        return {"ok": True}

    @app.patch("/api/sign-ins/{id}")
    async def change_sign_in(id: str, request: Request, person: Person = Depends(who)):
        body = await request.json()
        if not isinstance(body.get("stopped"), bool):
            raise store.Refused("This cannot be changed.", "cannot_change")
        with db.household(person.household) as conn:
            admin_only(conn, person)
            members.stop(conn, person.user, id, body["stopped"])
        return {"ok": True}

    # --- Letters ---------------------------------------------------------------------------------------------------

    @app.get("/api/documents")
    def overview(person: Person = Depends(who)):
        with db.household(person.household) as conn:
            documents = store.documents(conn, usual_reader(), (PIPELINE_VERSION, PROMPT_VERSION))
            jobs = queue.active(conn)
            calendars = store.calendars(conn, person.user)
            if can_embed():  # letters read before the model came, or by another model: their vectors are made in the background
                for d in store.without_meaning(conn, embedder.model):
                    queue.add(conn, d["id"], "meaning", embedder.model, [d["language"]])
        return {"documents": documents, "jobs": jobs, "model_ready": model.ready(), "calendars": calendars}

    @app.post("/api/documents")
    async def add(request: Request, files: list[UploadFile] = File(...), language: str = Form(...), title: str = Form(""),
                  arrival_date: str = Form(""), served_date: str = Form(""), concerns: str = Form(""), replaces: str = Form(""),
                  person: Person = Depends(who)):
        uploads = [store.Upload(await f.read(), f.filename or "") for f in files]
        if any(mail.looks_like_email(u.content, u.name) for u in uploads):  # R1: the attachments are the letter
            if len(uploads) > 1:
                raise store.Refused("Add an email on its own, without other files.", "email_alone")
            uploads, sent = mail.letter_of(uploads[0].content)
            arrival_date = arrival_date or (sent.isoformat() if sent else "")
        with db.household(person.household) as conn:
            row = store.add_document(conn, uploads, language=language, title=title, arrival_date=arrival_date or None,
                                     served_date=served_date or None, user=person.user, concerns=concerns or None, replaces=replaces or None)
            explain_in = conn.execute("SELECT explain_in FROM users WHERE id = %s", [person.user]).fetchone()["explain_in"]
            queue.add(conn, row["id"], "read", usual_reader(), explain_in, person.user)
        log.info("Letter %d: added (%s), waiting to be read", row["number"], f"{len(uploads)} file{'' if len(uploads) == 1 else 's'}")
        if replaces:
            cache.forget(person.household, UUID(replaces))
        return row

    @app.get("/api/read-again")
    def how_many_old(person: Person = Depends(who)):
        with db.household(person.household) as conn:
            return {"letters": len(store.old_readings(conn, usual_reader(), (PIPELINE_VERSION, PROMPT_VERSION)))}

    @app.post("/api/read-again")
    def read_old_again(person: Person = Depends(who)):
        """Every open letter that an older Helo read, in one go. Letters marked done stay as they are."""
        with db.household(person.household) as conn:
            explain_in = conn.execute("SELECT explain_in FROM users WHERE id = %s", [person.user]).fetchone()["explain_in"]
            queued = [queue.add(conn, id, "read", usual_reader(), explain_in, person.user)
                      for id in store.old_readings(conn, usual_reader(), (PIPELINE_VERSION, PROMPT_VERSION))]
        return {"queued": sum(q is not None for q in queued)}

    @app.get("/api/search")
    def search(q: str = "", type: str = "", start: str = "", end: str = "", person: Person = Depends(who)):
        """R18. The words searched for are never logged: they can say what a letter is about."""
        if len(q) > 200:
            raise store.Refused("Search for fewer words.", "search_long")
        with db.household(person.household) as conn:
            found = store.search(conn, q, usual_reader(), type=type or None, start=start or None, end=end or None)
        for row in found:
            row["by"] = "words"
        if len(q.split()) < 2 or type or start or end or not can_embed():
            return found  # one word is looked for as written; filters are exact, and meaning is not
        try:
            [vector] = embedder.embed([q])
        except meaning.MeaningError as e:
            log.info("Search by meaning not possible: %s", e)
            return found
        with db.household(person.household) as conn:
            near = store.search_meaning(conn, vector, embedder.model, usual_reader())
        seen = {row["id"] for row in found}
        return found + [row | {"by": "meaning"} for row in near if row["id"] not in seen]

    # --- Questions answered by code (R19, first layer) ---------------------------------------------------------------

    @app.get("/api/ask/to-pay")
    def to_pay(start: str = "", end: str = "", person_id: str = "", person: Person = Depends(who)):
        """What the open letters ask to be paid. Amounts are not logged: they say what a letter is about."""
        with db.household(person.household) as conn:
            first, last = store._day(start or None, "first", past=False), store._day(end or None, "last", past=False)
            if first and last and first > last:
                raise store.Refused("The first day comes after the last day.", "period_reversed")
            who_for = store.person_id(conn, person_id or None)
            letters = store.documents(conn, usual_reader(), (PIPELINE_VERSION, PROMPT_VERSION))
            return ask.to_pay(conn, letters, usual_reader(), start=first, end=last, person=who_for)

    @app.get("/api/questions")
    def recent_questions(person: Person = Depends(who)):
        with db.household(person.household) as conn:
            return store.questions(conn)

    @app.post("/api/questions")
    async def new_question(request: Request, person: Person = Depends(who)):
        """R19. What a person asks is not logged: it can say what their letters are about."""
        body = await request.json()
        with db.household(person.household) as conn:
            language = conn.execute("SELECT language FROM users WHERE id = %s", [person.user]).fetchone()["language"]
            row = store.add_question(conn, body.get("text") if isinstance(body, dict) else None, language, person.user)
            queue.add_question(conn, row["id"], usual_reader(), language, person.user)
        log.info("Question %s: asked, waiting for the worker", str(row["id"])[:4])
        return row

    @app.get("/api/questions/{id}")
    def one_question(id: str, person: Person = Depends(who)):
        with db.household(person.household) as conn:
            return store.question(conn, id)

    @app.delete("/api/questions/{id}")
    def forget_question(id: str, person: Person = Depends(who)):
        with db.household(person.household) as conn:
            store.delete_question(conn, id)
        return {"ok": True}

    @app.get("/api/ask/senders")
    def senders(person: Person = Depends(who)):
        with db.household(person.household) as conn:
            return ask.senders(store.documents(conn, usual_reader(), (PIPELINE_VERSION, PROMPT_VERSION)))

    @app.get("/api/documents/{id}")
    def one(id: str, request: Request, person: Person = Depends(who)):
        with db.household(person.household) as conn:
            d = store.document(conn, id)
            shown = store.shown_reading(conn, d["id"], usual_reader())
            out = d | {"pages": store.pages(conn, d["id"]), "answers": store.answers_by_document(conn, d["id"]).get(d["id"], {}),
                       "files": store.files(conn, d["id"], content=False),
                       "jobs": [j for j in queue.active(conn) if j["document_id"] == d["id"]], "reading": None,
                       "history": store.history(conn, d["id"]), "look_alikes": ask.look_alikes(conn, d["id"], usual_reader())}
            if shown:
                result = shown["result"]
                out["reading"] = result | {"id": shown["id"], "detailed": shown["detailed"],
                                           "old": (shown["pipeline"], shown["prompt"]) != (PIPELINE_VERSION, PROMPT_VERSION),
                                           "usual": shown["reader"] == usual_reader(),
                                           "also_found": [] if shown["error"] else store.also_found(conn, d["id"], shown),
                                           "bank_changed": None if shown["error"] else bank.changed(
                                               conn, d["id"], next((f["value"] for f in result.get("facts", []) if f["kind"] == "sender"), None),
                                               usual_reader())}
                for x in out["reading"].get("deadlines", []):
                    x["key"] = store.deadline_key(x)
            store.log(conn, "document.open", user=person.user, document=d["id"], client=client(request), once_in="5 minutes")
        return out

    @app.patch("/api/documents/{id}")
    async def change(id: str, request: Request, person: Person = Depends(who)):
        body = await request.json()
        with db.household(person.household) as conn:
            d = store.document(conn, id)
            changed = store.change_document(conn, d["id"], body, person.user)
            again = bool(changed & {"arrival_date", "served_date"}) and bool(conn.execute(
                "SELECT 1 FROM readings WHERE document_id = %s LIMIT 1", [d["id"]]).fetchone())
            if again:  # the deadlines count from these dates
                explain_in = conn.execute("SELECT explain_in FROM users WHERE id = %s", [person.user]).fetchone()["explain_in"]
                queue.add(conn, d["id"], "read", usual_reader(), explain_in, person.user)
        return {"changed": sorted(changed), "reading_again": again}

    @app.put("/api/documents/{id}/answers")
    async def answer(id: str, request: Request, person: Person = Depends(who)):
        body = await request.json()
        with db.household(person.household) as conn:
            store.answer(conn, id, str(body.get("key") or ""), body.get("date"), person.user)
        return {"ok": True}

    @app.post("/api/documents/{id}/read")
    async def read_again(id: str, person: Person = Depends(who)):
        with db.household(person.household) as conn:
            d = store.document(conn, id)
            explain_in = conn.execute("SELECT explain_in FROM users WHERE id = %s", [person.user]).fetchone()["explain_in"]
            queued = queue.add(conn, d["id"], "read", usual_reader(), explain_in, person.user)
        return {"queued": queued is not None}

    @app.post("/api/documents/{id}/detail")
    async def detail(id: str, request: Request, person: Person = Depends(who)):
        body = await request.json()
        language = body.get("language")
        if language not in store.LANGUAGES:
            raise store.Refused("Choose the language of the explanation.", "explain_languages")
        with db.household(person.household) as conn:
            d = store.document(conn, id)
            if not store.newest_reading(conn, d["id"], usual_reader()):
                raise store.Refused("Let Helo read this letter first.", "read_first")
            queued = queue.add(conn, d["id"], "detail", usual_reader(), [language], person.user)
        return {"queued": queued is not None}

    @app.delete("/api/documents/{id}")
    def delete(id: str, person: Person = Depends(who)):
        with db.household(person.household) as conn:
            d = store.document(conn, id)
            store.delete_document(conn, d["id"], person.user)
        cache.forget(person.household, d["id"])
        return {"ok": True}

    @app.get("/api/documents/{id}/pages/{number}")
    def page(id: str, number: int, request: Request, person: Person = Depends(who)):
        with db.household(person.household) as conn:
            d = store.document(conn, id)
            files = store.files(conn, d["id"])
        folder = cache.pages(person.household, d["id"])
        if not (folder / f"page-{number}.jpg").exists():
            # Made again from the originals, for example after a restore or when a letter was not read yet.
            load_pages(cache.originals(person.household, d["id"], files), folder)
        path = folder / f"page-{number}.jpg"
        if number < 1 or not path.exists():
            raise store.NotFound("This page does not exist.", "page_not_found")
        return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})

    @app.get("/api/documents/{id}/files/{position}")
    def original(id: str, position: int, request: Request, person: Person = Depends(who)):
        with db.household(person.household) as conn:
            d = store.document(conn, id)
            found = next((f for f in store.files(conn, d["id"]) if f["position"] == position), None)
            if not found:
                raise store.NotFound("This file does not exist.", "file_not_found")
            store.log(conn, "document.download", user=person.user, document=d["id"], client=client(request))
        types = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".png": "image/png", ".heic": "image/heic", ".tif": "image/tiff"}
        name = f"letter-{d['number']}-{position}{found['kind']}"
        return Response(bytes(found["content"]), media_type=types[found["kind"]], headers={"Content-Disposition": f'attachment; filename="{name}"'})

    # --- The whole household (R22, R23) ---------------------------------------------------------------------------------

    def admin_only(conn, person: Person) -> None:
        if not conn.execute("SELECT is_admin FROM users WHERE id = %s", [person.user]).fetchone()["is_admin"]:
            raise store.Refused("Only a person who manages the household can do this.", "managers_only", status=403)

    @app.get("/api/export")
    def export_household(request: Request, person: Person = Depends(who)):
        folder = cache.root / "exports"
        folder.mkdir(exist_ok=True, mode=0o700)
        target = folder / f"{person.household}-{secrets.token_hex(8)}.zip"
        try:
            with db.household(person.household) as conn:
                admin_only(conn, person)
                export(conn, target)
                store.log(conn, "household.export", user=person.user, client=client(request))
        except BaseException:
            target.unlink(missing_ok=True)
            raise
        target.chmod(0o600)
        name = f"helo-{time.strftime('%Y-%m-%d')}.zip"
        return FileResponse(target, media_type="application/zip", filename=name, background=BackgroundTask(target.unlink, missing_ok=True))

    @app.delete("/api/household")
    async def delete_household(request: Request, person: Person = Depends(who)):
        """Everything of the household, including every person's sign-in (R23). Needs its name typed, and the password."""
        body = await request.json()
        with db.household(person.household) as conn:
            admin_only(conn, person)
            name = conn.execute("SELECT name FROM households").fetchone()["name"]
        if str(body.get("confirm") or "").strip().casefold() != name.strip().casefold():
            raise store.Refused("Type the household's name exactly as it is shown.", "household_name")
        if person.session:
            auth.confirm(person, str(body.get("password") or ""), address=client(request))
        with db.household(person.household) as conn:
            conn.execute("DELETE FROM households")
        cache.forget_household(person.household)
        log.info("A household was deleted with everything in it")
        response = JSONResponse({"ok": True})
        response.delete_cookie(cookie, path="/", secure=secure, httponly=True, samesite="strict")
        return response

    # --- Calendar reminders (R15-R17) ---------------------------------------------------------------------------------

    def base(request: Request) -> str:
        """The address the person reached Helo at: the calendar app must reach the same one."""
        return f"{request.url.scheme}://{request.headers['host']}"

    @app.get("/api/calendars")
    def my_calendars(person: Person = Depends(who)):
        with db.household(person.household) as conn:
            return store.calendars(conn, person.user)

    @app.post("/api/calendars")
    async def add_calendar(request: Request, person: Person = Depends(who)):
        body = await request.json()
        token = secrets.token_urlsafe(32)
        with db.household(person.household) as conn:
            row = store.add_calendar(conn, person.user, body.get("name"), token_hash(token), body.get("person"))
        url = f"{base(request)}/calendar/{token}.ics"
        # Shown once. Helo keeps only the address's fingerprint, like a password.
        return {"id": row["id"], "url": url, "webcal": "webcal://" + url.split("://", 1)[1]}

    @app.delete("/api/calendars/{id}")
    def remove_calendar(id: str, person: Person = Depends(who)):
        with db.household(person.household) as conn:
            store.remove_calendar(conn, person.user, id)
        return {"ok": True}

    @app.get("/calendar/{token}.ics")
    def calendar_feed(token: str, request: Request):
        """For calendar apps, which cannot sign in: the secret address is the key. A wrong one learns nothing."""
        if len(token) > 100:
            raise HTTPException(404, "Not found.")
        with db.without_household() as conn:
            found = conn.execute("SELECT calendar, household, person FROM calendar_of(%s)", [token_hash(token)]).fetchone()
        if not found:
            raise HTTPException(404, "Not found.")
        with db.household(found["household"]) as conn:
            language = conn.execute("SELECT u.language FROM calendars c JOIN users u ON u.id = c.user_id WHERE c.id = %s",
                                    [found["calendar"]]).fetchone()["language"]
            letters = store.documents(conn, usual_reader(), (PIPELINE_VERSION, PROMPT_VERSION))
        body = calendar.ics(calendar.dues(letters, found["person"]), language, base(request))
        return Response(body, media_type="text/calendar; charset=utf-8",
                        headers={"Content-Disposition": 'inline; filename="helo.ics"', "Cache-Control": "no-store"})

    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
    def unknown(rest: str):
        raise HTTPException(404, "Unknown address.")

    # --- The interface ----------------------------------------------------------------------------------------------

    @app.get("/{rest:path}")
    def interface(rest: str):
        if not (web / "index.html").exists():
            return Response("The app is not built yet. Run `npm run build` in the web folder.", 503, media_type="text/plain")
        asset = (web / rest).resolve()
        if rest and asset.is_file() and web.resolve() in asset.parents:
            return FileResponse(asset)
        return FileResponse(web / "index.html")  # the app's own addresses, such as /letters/12

    return app
