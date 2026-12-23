"""The `helo` command: set up the database, run the family app, move letters over.

    helo serve              the family app on this computer, with the worker that reads letters. The first time it makes
                            the database, and the browser asks for the household and its first person
    helo user password NAME give a person a new password
    helo setup              only the database and tables, or a first household without the browser
    helo serve --network    also for phones in the home Wi-Fi, encrypted
    helo import-letters     move the letters of “My letters” from the workbench
    helo backup             an encrypted copy of everything, and helo backup --check FILE to prove it restores
    helo status             what is there and what is waiting
"""

from __future__ import annotations

import argparse
import getpass
import logging
import os
import socket
import sys
import threading
import time
from pathlib import Path

from helo.db import Database, DatabaseError, migrate as migrations

from . import admin
from .cache import Cache

PORT = 8400


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="helo", description="Helo, the family app.")
    commands = parser.add_subparsers(dest="command", required=True)

    setup = commands.add_parser("setup", help="Create the database and tables. With --household or --login also the first household; "
                                              "without them it is made in the browser.")
    setup.add_argument("--household", help="name of the first household")
    setup.add_argument("--login", help="sign-in name of its first person")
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

    people = commands.add_parser("user", help="People who sign in").add_subparsers(dest="action", required=True)
    new = people.add_parser("add", help="Add a person to a household.")
    new.add_argument("login")
    new.add_argument("--name", required=True)
    new.add_argument("--household", help="name or id, if there are several")
    new.add_argument("--language", default="en", choices=("de", "en", "ar"))
    new.add_argument("--admin", action="store_true")
    people.add_parser("password", help="Set a person's password. Signs them out everywhere.").add_argument("login")
    people.add_parser("disable", help="Stop a person from signing in.").add_argument("login")

    serve = commands.add_parser("serve", help="Run the family app.")
    serve.add_argument("--port", type=int, default=PORT)
    serve.add_argument("--network", action="store_true", help="also for phones in the home Wi-Fi, encrypted with Helo's own certificate")
    serve.add_argument("--as", dest="as_", metavar="LOGIN", help="act for this person without signing in. This computer only, for development")
    serve.add_argument("--household", help="with --as: name or id of the household")
    serve.add_argument("--no-worker", action="store_true", help="do not read letters here; run `helo worker` elsewhere")

    commands.add_parser("worker", help="Only read letters, without the app.")

    move = commands.add_parser("import-letters", help="Move the letters of “My letters” from the workbench's private folder.")
    move.add_argument("--household", help="name or id, if there are several")
    move.add_argument("--demo", action="store_true", help="the invented samples instead, into a household called Demo")

    save = commands.add_parser("backup", help="Save an encrypted copy of every household. Removes copies older than --keep-days.")
    save.add_argument("--to", type=Path, help="folder for the backups, best on another drive (default: Helo's data folder)")
    save.add_argument("--keep-days", type=int, default=30, help="delete older backups in that folder; the newest always stays")
    save.add_argument("--check", type=Path, metavar="FILE", help="instead: restore FILE into a throwaway database and compare it")

    save.add_argument("--keychain", action="store_true", help="take the passphrase from the macOS Keychain (for the nightly backup)")

    service = commands.add_parser("service", help="Run Helo in the background on this Mac, and back up every night.")
    acts = service.add_subparsers(dest="action", required=True)
    put = acts.add_parser("install", help="Start Helo with your session and after a crash; optionally back up every night.")
    put.add_argument("--network", action="store_true", help="also for phones in the home Wi-Fi")
    put.add_argument("--backup-to", type=Path, help="folder for the nightly backup, best on another drive")
    put.add_argument("--backup-at", default="03:00", help="time of the backup, such as 03:00")
    acts.add_parser("remove", help="Stop Helo running in the background, and the nightly backup.")

    back = commands.add_parser("restore", help="Restore a backup into a new database. The running one is never touched.")
    back.add_argument("file", type=Path)
    back.add_argument("--into", help="name of the new database (default: helo_restored_DATE)")

    commands.add_parser("status", help="What is there and what is waiting.")

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
    try:
        return COMMANDS[args.command](args) or 0
    except (DatabaseError, ValueError, RuntimeError) as e:
        print(f"Not done: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


def _setup(args) -> None:
    for line in migrations.setup():
        print(line)
    if (args.household or args.login) and not admin.households():
        name, login = args.household or "Home", args.login or getpass.getuser().lower()
        admin.create_household(name, login, args.name or login, args.language)
        print(f"Created the household {name}, with {login} as its first person")
        print(f"Give {login} a password: helo user password {login}")
    print("Then start the app: helo serve, or helo serve --network for phones at home")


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


def _user(args) -> None:
    import getpass as asking

    from .auth import hash_password
    from .store import Refused

    if args.action == "add":
        household = admin.find(args.household)
        admin.add_user(household["id"], args.login, args.name, args.language, args.admin)
        print(f"Added {args.name} to {household['name']}. Set a password: helo user password {args.login.lower()}")
    elif args.action == "password":
        found = admin.user(args.login)
        first = asking.getpass(f"New password for {found['name']}: ")
        if asking.getpass("Once more: ") != first:
            raise DatabaseError("The two passwords differ. Nothing was changed.")
        try:
            admin.set_password(found["login"], hash_password(first))
        except Refused as e:
            raise DatabaseError(str(e)) from None
        print(f"Done. {found['name']} can sign in as {found['login']}, and was signed out everywhere else.")
    else:
        admin.disable(args.login)
        print(f"{args.login} can no longer sign in, and was signed out everywhere.")


def _listen(address: str, port: int) -> socket.socket:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind((address, port))
    except OSError:
        s.close()
        raise DatabaseError(f"Port {port} is in use. Is Helo already running? Choose another with --port.") from None
    return s


def _prepare() -> None:
    """A new installation needs no other command: the database and tables are made, or brought up to date, before Helo starts.
    Where Helo was only given its own limited connection, somebody else looks after the tables."""
    if os.environ.get("HELO_DATABASE") and not os.environ.get("HELO_DATABASE_ADMIN"):
        return
    for line in migrations.setup():
        print(line)


def _serve(args) -> None:
    import asyncio

    import segno
    import uvicorn

    from .auth import Person
    from .server import create_app
    from .setup_page import create_setup
    from .tls import Certificates, local_name

    _prepare()
    acting = None
    if args.as_:
        if args.network:
            raise DatabaseError("--as works on this computer alone. In the home network everybody signs in.")
        found = admin.user(args.as_)
        acting = Person(found["household_id"], found["id"], found["name"], found["household_name"])
    db, cache = Database(), Cache()
    main = [_listen("127.0.0.1", args.port)]
    if not args.network:
        app = create_app(db, cache, port=args.port, acting_as=acting, work=not args.no_worker)
        who = f"as {acting.name} of {acting.household_name}, without signing in" if acting else "everybody signs in"
        print(f"Open     http://localhost:{args.port}\nWho      {who}\nOnly     this computer. For phones at home: helo serve --network\nStop     Ctrl+C\n")
        try:
            uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False, proxy_headers=False)).run(sockets=main)
        finally:
            db.close()
        return

    from evaluation.workbench.access import network_address

    if not (address := network_address()):
        raise DatabaseError("This computer has no address in a home network. Connect it to your Wi-Fi first.")
    name = local_name()
    files = Certificates(cache.root / "tls").ensure([name, "localhost"], [address, "127.0.0.1"])
    main.append(_listen(address, args.port))
    setup_sockets = [_listen("127.0.0.1", args.port + 1), _listen(address, args.port + 1)]
    app = create_app(db, cache, port=args.port, hosts=(name, address), secure=True, work=not args.no_worker)
    urls = [f"https://{name}:{args.port}", f"https://{address}:{args.port}"]
    setup = create_setup(Certificates(cache.root / "tls").ca_der(), files.fingerprint, urls)
    first = f"http://{address}:{args.port + 1}"
    print(f"Open     {urls[0]}  or  {urls[1]}")
    print(f"Phones   the first time, open {first} and follow the steps. Or scan:")
    segno.make(first, error="m").terminal(compact=True)
    print(f"Check    the phone must show this code for Helo's certificate: {files.fingerprint}")
    print("Who      everybody signs in. Set passwords with: helo user password NAME")
    print("Stop     Ctrl+C\n")

    server = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False, proxy_headers=False,
                                           ssl_certfile=str(files.certificate), ssl_keyfile=str(files.key)))
    plain = uvicorn.Server(uvicorn.Config(setup, log_level="warning", access_log=False, proxy_headers=False))

    async def both():
        beside = asyncio.create_task(plain.serve(sockets=setup_sockets))
        try:
            await server.serve(sockets=main)
        finally:
            plain.should_exit = True
            await beside

    try:
        asyncio.run(both())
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
        source = Store(None)
        if not source.documents():
            raise DatabaseError("There are no sample letters in the folder samples/. They are not part of the public repository. "
                                "Add invented letters of your own in the app instead.")
        found = [h for h in admin.households() if h["name"] == "Demo"]
        household = found[0] if found else {"id": admin.create_household("Demo", "demo", "Demo", "en")[0], "name": "Demo"}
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


def _passphrase(twice: bool, keychain: bool = False) -> str:
    import getpass as asking
    import os

    if keychain:
        from .service import keychain_passphrase

        return keychain_passphrase()
    if os.environ.get("HELO_BACKUP_PASSPHRASE"):
        return os.environ["HELO_BACKUP_PASSPHRASE"]
    first = asking.getpass("Backup passphrase: ")
    if twice and asking.getpass("Once more: ") != first:
        raise DatabaseError("The two passphrases differ.")
    return first


def _backup(args) -> None:
    from helo.db import backup as module

    if args.check:
        result = module.check(args.check, _passphrase(False))
        print(f"Restored the backup of {result['made']} into a throwaway database: {result['counts']['documents']} letters, "
              f"{result['counts']['households']} households.")
        if result["problems"]:
            raise DatabaseError("The restore differs: " + "; ".join(result["problems"]))
        print("It matches what was saved. The throwaway database is gone again.")
        return
    folder = (args.to or Cache().root / "backups").expanduser().resolve()
    repository = Path(__file__).resolve().parents[2]
    if folder == repository or repository in folder.parents:
        raise DatabaseError("Backups hold real letters: choose a folder outside the repository.")
    path = module.backup(folder, _passphrase(not args.keychain, args.keychain), keep_days=args.keep_days)
    print(f"Saved      {path}  ({path.stat().st_size // 1024} KB, encrypted)")
    print("Keep       the passphrase safe: without it, nobody can read the backup, not even you.")
    if not args.to:
        print("Advice     copy backups to another drive too, or use --to with a folder on one.")
    print(f"Check it   helo backup --check {path}")


def _service(args) -> None:
    from . import service

    if sys.platform != "darwin":
        raise DatabaseError("helo service is for macOS. On Linux, run helo serve with systemd.")
    if args.action == "remove":
        removed = service.remove()
        print("Removed: " + ", ".join(p.name for p in removed) if removed else "Helo was not installed as a service.")
        return
    try:
        hour, minute = (int(x) for x in args.backup_at.split(":"))
        assert 0 <= hour < 24 and 0 <= minute < 60
    except (ValueError, AssertionError):
        raise DatabaseError("Give the backup time as HH:MM, such as 03:00.") from None
    backup_to = args.backup_to.expanduser().resolve() if args.backup_to else None
    if backup_to:
        repository = Path(__file__).resolve().parents[2]
        if backup_to == repository or repository in backup_to.parents:
            raise DatabaseError("Backups hold real letters: choose a folder outside the repository.")
        service.store_passphrase()
    for path in service.install(Cache().root, network=args.network, backup_to=backup_to, hour=hour, minute=minute):
        print(f"Installed  {path}")
    print("Helo now starts with your session and comes back after a crash." + (f" A backup is made every night at {args.backup_at}." if backup_to else ""))
    print(f"Logs       {Cache().root / 'logs'}\nRemove     helo service remove")


def _restore(args) -> None:
    from helo.db import backup as module

    name = args.into or f"helo_restored_{time.strftime('%Y%m%d_%H%M%S')}"
    manifest = module.restore(args.file, _passphrase(False), name)
    print(f"Restored the backup of {manifest['made']} into the database {name}. The running database was not touched.")
    print(f"To use it: HELO_DATABASE=postgresql://helo_app@localhost:5432/{name} HELO_DATABASE_ADMIN=postgresql://localhost:5432/{name} helo serve")


COMMANDS = {"setup": _setup, "migrate": _migrate, "household": _household, "user": _user, "serve": _serve, "worker": _worker,
            "import-letters": _import, "status": _status, "backup": _backup, "restore": _restore, "service": _service}

if __name__ == "__main__":
    sys.exit(main())
