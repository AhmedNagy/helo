"""Command line for the Phase 1 test.

  helo-eval workbench            open the local interface
  helo-eval read                 read development documents and samples
  helo-eval score                show the scores, totals only
  helo-eval readers              list the models that can be used now

Add --network to the workbench to open it from a phone or another computer at home.
Add --demo to leave the private folder untouched. AI tools must always use it.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from helo.reading.models import ReaderError, available_readers
from helo.reading.pipeline import explanation_languages

from .console import Console
from .jobs import read
from .score import GROUPS, TARGETS, scores
from .store import Store, StoreError


def pick_reader(wanted: str | None):
    readers, _ = available_readers()
    if not readers:
        sys.exit("No model is available. Run: helo-eval readers")
    if wanted is None:
        return readers[0]
    return next((r for r in readers if r.id == wanted), None) or sys.exit(f"Unknown model. Available: {', '.join(r.id for r in readers)}")


def show(measure: dict) -> None:
    for key, (name, _, _) in TARGETS.items():
        m = measure[key]
        value = f"{m['part']}" if m["whole"] is None else f"{m['part']} of {m['whole']}" if m["whole"] else "nothing to count"
        print(f"    {name:34} {value:16} {'' if m['met'] is None else 'met' if m['met'] else 'NOT met'}")
    if measure["failed"]:
        print(f"    Could not be read: {measure['failed']}")
    if measure["could_still_miss"]:
        print(f"    With this few deadlines, the true miss rate could still be up to {measure['could_still_miss']:.0%}.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="helo-eval", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["workbench", "read", "score", "readers"])
    parser.add_argument("ids", nargs="*", help="with read: only these documents")
    parser.add_argument("--demo", action="store_true", help="use an empty temporary folder instead of the private one")
    parser.add_argument("--reader", help="model to use, see: helo-eval readers")
    parser.add_argument("--set", choices=GROUPS, help="with read: only this group")
    parser.add_argument("--explain", metavar="LANGUAGES", help="with read: languages of the explanation, such as en,de,ar. Normally only en")
    parser.add_argument("--port", type=int, default=8321)
    parser.add_argument("--network", action="store_true", help="with workbench: let other devices in the home network in, with a code")
    args = parser.parse_args()

    if args.command == "readers":
        readers, checked = available_readers()
        for r in readers:
            print(f"{r.id:32} {'on this computer or network' if r.local else 'OUTSIDE SERVICE, invented documents only'}")
        for c in checked:
            print(f"  {'found' if c['found'] else '-':6} {c['name']}: {c['note']}")
        return

    with tempfile.TemporaryDirectory(prefix="helo-demo-") as tmp:
        try:
            store = Store(Path(tmp)) if args.demo else Store.from_environment()
            if args.command == "workbench":
                from .workbench.server import serve

                serve(store, args.port, demo=args.demo, network=args.network)
            elif args.command == "read":
                from .score import group_of

                explain_in = explanation_languages(args.explain.split(",") if args.explain else None)
                reader = pick_reader(args.reader)
                chosen = [store.get(i) for i in args.ids] if args.ids else [
                    d for d in store.documents() if group_of(d) == args.set or (args.set is None and group_of(d) != "final")]
                console = Console()
                for i, d in enumerate(chosen, 1):
                    read(store, d, reader, console=console, place=f"{i} of {len(chosen)}", explain_in=explain_in)
            else:
                for group, data in scores(store.documents(), pick_reader(args.reader).id).items():
                    print(f"\n{group}: {data['scored']} scored, {data['labelled']} with answers, {data['total']} in total")
                    for language, m in data["languages"].items():
                        print(f"  {language} ({m['documents']})")
                        show(m)
        except KeyboardInterrupt:
            sys.exit("\nStopped.")
        except (StoreError, ReaderError) as e:
            sys.exit(str(e))
        except KeyError as e:
            sys.exit(f"No document is called {e.args[0]}.")


if __name__ == "__main__":
    main()
