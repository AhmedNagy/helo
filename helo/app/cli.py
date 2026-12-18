"""The `helo` command: set up the database, run the family app, move letters over.

    helo setup              once: database, tables and the first household
    helo serve              the family app on this computer, with the worker that reads letters
    helo import-letters     move the letters of “My letters” from the workbench
    helo status             what is there and what is waiting
"""

from __future__ import annotations

import argparse
import getpass
import logging
import socket
import sys
import threading

from helo.db import Database, DatabaseError, migrate as migrations

from . import admin
from .cache import Cache

PORT = 8400


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="helo", description="Helo, the family app.")
    commands = parser.add_subparsers(dest="command", required=True)

    setup = commands.add_parser("setup", help="Create the database and tables, and a first household if there is none.")
    setup.add_argument("--household", default="Home", help="name of the first household")
    setup.add_argument("--login", default=getpass.getuser().lower(), help="sign-in name of its first person")
    setup.add_argument("--name", default=None, help="name of its first person")
    setup.add_argument("--language", default="en", choices=("de", "en", "ar"))

    commands.add_parser("migrate", help="Bring the tables up to date.")

    household = commands.add_parser("household", help="Households").add_subparsers(dest="action", required=True)
    add = household.add_parser("add", help="Create a household with its first person.")
    add.add_argument("name")
    add.add_argument("--login", required=True)
    add.add_argument("--person", required=True, help="name of the first person")
    add.add_argument("--language", default="en", choices=("de", "en", "ar"))
    household.add_parser("list")

    serve = commands.add_parser("serve", help="Run the family app on this computer.")
    serve.add_argument("--port", type=int, default=PORT)
    serve.add_argument("--household", help="name or id, if there are several")
    serve.add_argument("--no-worker", action="store_true", help="do not read letters here; run `helo worker` elsewhere")

    commands.add_parser("worker", help="Only read letters, without the app.")

    move = commands.add_parser("import-letters", help="Move the letters of “My letters” from the workbench's private folder.")
    move.add_argument("--household", help="name or id, if there are several")
    move.add_argument("--demo", action="store_true", help="the invented samples instead, into a household called Demo")

    commands.add_parser("status", help="What is there and what is waiting.")

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
    try:
        return COMMANDS[args.command](args) or 0
    except (DatabaseError, ValueError) as e:
        print(f"Not done: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


def _setup(args) -> None:
    for line in migrations.setup():
        print(line)
    if not admin.households():
        household, _ = admin.create_household(args.household, args.login, args.name or args.login, args.language)
        print(f"Created the household {args.household}, with {args.login} as its first person")
    print("Ready. Start the app with: helo serve")


def _migrate(_) -> None:
    for line in migrations.migrate() or ["Nothing to do: the tables are up to date"]:
        print(line)


def _household(args) -> None:
    if args.action == "add":
        admin.create_household(args.name, args.login, args.person, args.language)
        print(f"Created the household {args.name}")
    else:
        for h in admin.households():
            print(f"{h['name']:24} {h['documents']:4} letters  {h['users']} people  {h['waiting']} waiting  {h['id']}")


def _serve(args) -> None:
    import uvicorn

    from .server import Person, create_app

    household = admin.find(args.household)
    user = admin.first_user(household["id"])
    db, cache = Database(), Cache()
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        listener.bind(("127.0.0.1", args.port))  # this computer only, until the login step
    except OSError:
        raise DatabaseError(f"Port {args.port} is in use. Is Helo already running? Choose another with --port.") from None
    app = create_app(db, cache, Person(household["id"], user["id"], user["name"], household["name"]), port=args.port, work=not args.no_worker)
    print(f"Open     http://localhost:{args.port}\nFor      {household['name']}, as {user['name']}\nStop     Ctrl+C\n")
    try:
        uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False, proxy_headers=False)).run(sockets=[listener])
    finally:
        db.close()


def _worker(_) -> None:
    from .worker import Worker

    db, stop = Database(), threading.Event()
    print("Reading letters for every household. Stop with Ctrl+C")
    try:
        Worker(db, Cache()).run(stop)
    finally:
        stop.set()
        db.close()


def _import(args) -> None:
    from evaluation.store import Store

    from .importer import import_letters

    if args.demo:
        found = [h for h in admin.households() if h["name"] == "Demo"]
        household = found[0] if found else {"id": admin.create_household("Demo", "demo", "Demo", "en")[0], "name": "Demo"}
        source = Store(None)
    else:
        household = admin.find(args.household)
        source = Store.from_environment()
        if not source.private:
            raise DatabaseError("There is no private folder with letters on this computer.")
    user = admin.first_user(household["id"])
    db = Database()
    try:
        counts = import_letters(db, Cache(), household["id"], user["id"], source, samples=args.demo)
    finally:
        db.close()
    print(f"{counts['added']} letters added to {household['name']}, {counts['readings']} readings, {counts['skipped']} already there. "
          "Nothing in the workbench was changed.")


def _status(_) -> None:
    applied = migrations.applied()
    wanted = migrations.migrations()
    print(f"Tables   {len(applied)} of {len(wanted)} migrations applied" + ("" if len(applied) == len(wanted) else ". Run: helo migrate"))
    Database().close()  # checks the app's own role
    print(f"Data     {Cache().root}")
    _household(argparse.Namespace(action="list"))


COMMANDS = {"setup": _setup, "migrate": _migrate, "household": _household, "serve": _serve, "worker": _worker,
            "import-letters": _import, "status": _status}

if __name__ == "__main__":
    sys.exit(main())
