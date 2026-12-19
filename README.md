# Helo

Helo helps families understand their paperwork and act on it in time.

You photograph a letter or upload a document. Helo explains in German, English or Arabic who sent it, what they want and by when, and what else you need to know, shows you where in the document it found that, and reminds you before the deadline.

**Status (18 December 2026): [Phase 2](docs/roadmap.md#phase-2-first-version) has started**, the first version for one household. Its foundation is built: a PostgreSQL database that keeps households apart, a queue that survives restarts, and the family app in React, with sign-in and an encrypted connection for phones at home. The proof of Phase 1 is not finished: Helo reads invented and public test letters well, but the test with the owner's real letters is still to come and runs alongside.

## Try it

You need a Mac with macOS 26 or later, Apple Intelligence turned on, Apple's command line tools and [uv](https://docs.astral.sh/uv/).

```bash
uv run helo-eval workbench
```

Then open [localhost:8321](http://localhost:8321). It starts with 20 invented letters and documents. Everything runs on your Mac: no letter is sent to an outside service. The terminal shows what Helo is doing, step by step, but never what a letter says. Stop it with Ctrl+C.

For everyday use, open the simple page “My letters” at [localhost:8321/letters.html](http://localhost:8321/letters.html): add a photo or PDF, and see what it is about, what you need to know, and by when to act.

To use it from a phone or another computer at home, add `--network`. The terminal then shows the address and an access code, and the phone opens the simple page. Do this only in a network you trust, because the connection is not encrypted.

Helo reads every letter with one model, **Qwen4 35B** ([D41](docs/decisions.md)). Download it once with the [Unsloth](https://unsloth.ai) app, as `unsloth/Qwen4-35B-A3B-MLX-4bit`. It needs about 20 GB of free memory, and the app can stay closed. A short letter takes about a minute. If the model is missing, Helo says so and does not quietly use another one. To compare models, choose one in the workbench, or set `HELO_READER` to the name that `uv run helo-eval readers` shows.

## The family app

The first version for households. It needs [Postgres.app](https://postgresapp.com) running, and [Node.js](https://nodejs.org) 22 or later to build the interface.

```bash
uv run helo setup
```

Once: creates the database, its tables and a household called Home. Give yourself a password, then build the interface:

```bash
uv run helo user password YOUR-NAME
```


```bash
cd web && npm install && npm run build && cd ..
```

```bash
uv run helo serve --network
```

It reads letters in the background with the same model as the workbench. The terminal shows the address, such as `https://my-mac.local:8400`, and a QR code. The first time, each phone opens the QR code's plain page and installs Helo's certificate, once; the page shows how on iPhone and Android. Without `--network`, Helo answers this computer only, at [localhost:8400](http://localhost:8400).

Add the rest of the family with `uv run helo user add NAME --name "Their name"`, then give each a password. Each person can get reminders in their phone's calendar from the settings.

Make an encrypted backup of everything, ideally onto another drive, and check that it restores:

```bash
uv run helo backup --to /Volumes/YourDrive/Helo-backups
```

```bash
uv run helo backup --check /Volumes/YourDrive/Helo-backups/helo-DATE.helobackup
```

Keep the passphrase safe: without it, nobody can read a backup.

To keep Helo running after the Mac restarts, and make that backup every night at 3:00, install it as a background service once. The Keychain asks for the backup passphrase:

```bash
uv run helo service install --network --backup-to /Volumes/YourDrive/Helo-backups
```

`uv run helo service remove` undoes it.

To bring over the letters of “My letters” from the workbench, run `uv run helo import-letters`. Nothing in the workbench changes. To try the app with the invented samples instead, run `uv run helo import-letters --demo` and `uv run helo serve --as demo`, which opens the Demo household on this computer without signing in.

## Where to start

| You want to | Read |
|---|---|
| Understand what Helo is and who it is for | [Product](docs/product.md) |
| See what happens next, and when we stop | [Roadmap](docs/roadmap.md) |
| Know what the first version must do | [Requirements](docs/requirements.md) |
| Start building | [AGENTS.md](AGENTS.md), then [Architecture](docs/architecture.md) |
| Run or review the Phase 1 test | The workbench above, and [Evaluation](docs/evaluation.md) |
| See how forms and unknown layouts are read | [Reading documents](docs/document-reading.md) |
| Work on deadlines or letter types | [German letters](docs/german-letters.md) |
| Check data protection and legal limits | [Privacy and legal](docs/privacy-and-legal.md) |
| Find out why something is the way it is | [Decisions](docs/decisions.md) |
| Challenge the plan or help answer something | [Open questions and risks](docs/open-questions.md) |

## Never put real documents in this repository

Not letters, not photos, not extracted text, not test results that quote them. Real documents live in a private folder outside the repository. See [where documents live](docs/evaluation.md#where-the-documents-live).

## Licence

Not chosen yet. Until it is, no permission to use or redistribute is given.
