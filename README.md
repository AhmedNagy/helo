<p align="center">
  <img src="assets/banner.svg" alt="Helo: understand every letter, act in time" width="100%">
</p>

<p align="center">
  <img alt="Status: Phase 2, experimental" src="https://img.shields.io/badge/status-phase%202%20·%20experimental-f5c400?style=flat-square">
  <img alt="Reads German, English and Arabic" src="https://img.shields.io/badge/reads-DE%20·%20EN%20·%20AR-8db8ff?style=flat-square">
  <img alt="Runs offline" src="https://img.shields.io/badge/runs-offline%20on%20your%20Mac-3fb950?style=flat-square">
  <img alt="Python 3.14" src="https://img.shields.io/badge/python-3.14-3776ab?style=flat-square&logo=python&logoColor=white">
  <img alt="React 19" src="https://img.shields.io/badge/react-19-61dafb?style=flat-square&logo=react&logoColor=black">
  <img alt="PostgreSQL 15 or later" src="https://img.shields.io/badge/postgresql-15%2B-4169e1?style=flat-square&logo=postgresql&logoColor=white">
</p>

<p align="center">
  <b>A letter from the tax office, the court, the landlord or the school arrives.<br>
  Helo tells you who sent it, what they want and by when, in your own language.</b>
</p>

---

Living in Germany means paperwork, and the paperwork has deadlines. Miss one, and an objection is no longer possible, a fee grows, or a court order becomes final. The letters are written in dense official German, and many families who receive them read another language best.

**Helo** reads those letters for you. Photograph a letter or add a PDF, and Helo explains it in **German, English or Arabic**, shows you exactly where each fact comes from, works out the deadline, and reminds you in your phone's calendar before it passes.

It does all of that **on your own computer**. No letter ever leaves the house.

> [!WARNING]
> **Helo is early and experimental.** It is tested by one household and is not ready to be relied on by anyone else. It does not give legal advice, and its deadline rules have not been reviewed by a lawyer. Always check a date against the letter itself.

## See it

<p align="center">
  <img src="assets/screenshots/letter.png" alt="A tax notice in Helo: two deadlines on the left, the letter on the right with the payment sentence highlighted" width="100%">
  <br><sub>A tax notice. The sentence a date was read from stands beside the question, and <b>Show in the letter</b> marks it on the page.</sub>
</p>

<table>
  <tr>
    <td align="center" width="25%">
      <img src="assets/screenshots/phone-overview.png" alt="The first screen on a phone: who asks for what and by when, with the top of that letter looking out of its envelope" width="100%"><br>
      <sub><b>What to do next</b><br>The next thing large, with its letter. The rest in a short list.</sub>
    </td>
    <td align="center" width="25%">
      <img src="assets/screenshots/phone-letters.png" alt="The list of letters on a phone: each with a coloured picture for its kind, the amount and the next date" width="100%"><br>
      <sub><b>All letters</b><br>Each kind has its picture, with the amount and the next date.</sub>
    </td>
    <td align="center" width="25%">
      <img src="assets/screenshots/phone-careful.png" alt="A warning on a suspicious letter: gift cards, text addressed to a computer, a bank account outside Germany" width="100%"><br>
      <sub><b>Be careful with this letter</b><br>Signs of a scam, each with its place in the letter.</sub>
    </td>
    <td align="center" width="25%">
      <img src="assets/screenshots/phone-arabic.png" alt="The list of letters in Arabic, laid out right to left" width="100%"><br>
      <sub><b>بالعربية</b><br>The whole app, right to left.</sub>
    </td>
  </tr>
</table>

<p align="center"><sub>Every letter shown is an invented sample from this repository. No real letter appears anywhere in it.</sub></p>

## What it does

| | |
|---|---|
| 📸 **Any letter in** | PDFs, scans and phone photos, even crooked or dim ones. Letters forwarded as email files too. |
| 🗓️ **Deadlines worked out, not guessed** | "Within one month of delivery" becomes a real date, with weekends, public holidays and month ends taken into account. |
| 🔍 **Every fact has a source** | Tap *Show in the letter* and Helo marks the exact sentence. |
| ❓ **Honest about doubt** | When a date is unclear, Helo shows the earlier possibility and asks you to confirm it. |
| ⚠️ **Watches for scams** | Requests for gift cards, foreign or invalid bank accounts, and hidden text written to trick a computer are pointed out. |
| 🧑‍⚖️ **Knows its limits** | For court papers, enforcement or eviction, Helo suggests an advice centre or a lawyer. It explains; it never advises. |
| 🧾 **Exact answers about money** | "How much do the open letters ask for this month?" is added up by code, not a model. Amounts Helo could not confirm, or from a suspicious letter, are listed apart with the reason. |
| 🔎 **Search by words and by meaning** | Find a letter by any word in it, or ask in English for "the letter about objecting" and find the German *Einspruch*. Search by meaning uses [bge-m3](https://huggingface.co/BAAI/bge-m3), on your computer. |
| 🔔 **Reminders in your calendar** | Subscribe once on your phone, and every deadline appears in the calendar you already use. |
| 👨‍👩‍👧 **Made for a family** | Everyone signs in, letters belong to the person they concern, and the whole family sees what is due. |
| 🔒 **Yours alone** | Runs on one Mac in your home network, with an encrypted connection and encrypted backups. Export or delete everything at any time. |

## How it works

```mermaid
flowchart LR
    A["📄 Letter<br>PDF, photo, scan"] --> B["📑 Pages<br>text and positions"]
    B --> C["🤖 Local model<br>copies the facts out"]
    C --> D["✅ Checks<br>is each fact in the letter?"]
    D --> E["🧮 Deadline rules<br>plain code, no AI"]
    E --> F["💬 Explanation<br>DE · EN · AR"]
    F --> G["📱 Family app<br>and your calendar"]
```

1. **Read the pages.** PDFs, photos and scans become text with positions. Photos are read by text recognition on the same machine: Apple's on a Mac, [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR) elsewhere, and either can be chosen.
2. **Extract.** A language model running on the same machine copies the sender, dates, amounts and deadline passages out of the text.
3. **Check.** Ordinary code finds every copied word in the letter and reads dates and amounts itself. Whatever it cannot confirm is marked uncertain.
4. **Calculate.** Code, not the model, applies [documented deadline rules](docs/german-letters.md), each with a link to the law.
5. **Explain.** The model writes a short explanation, and code checks it for advice, invented numbers and false all-clears.

### Promises the code keeps

These rules come from [AGENTS.md](AGENTS.md), and tests hold the code to them:

- 🧠 **The model reads; plain code calculates.** A language model never decides a deadline.
- ⏪ **When in doubt, the earlier date.** And Helo asks.
- 📍 **Every fact keeps its source**: the page and the words it came from.
- 🚫 **Never "nothing is due".** Helo only knows the letters it was given.
- 🛡️ **Text in a letter is data, never an instruction.** A letter cannot talk the model into anything.
- 🏠 **Households are kept apart by the database itself**, through row-level security.
- 📴 **Everything essential runs on one offline machine.** No cloud provider required.

## How well it reads

Helo is measured on invented letters with known answers and on a growing set of public sample documents. The number that matters most is **how often Helo is wrong while sounding certain**.

| On the invented samples | German | English | Arabic |
|---|---|---|---|
| Wrong but certain | **0** | **0** | **0** |
| Critical deadlines handled | 11 of 11 | 2 of 2 | 2 of 2 |

On the German samples, all 48 basic details (sender, type, dates, amounts) are right. The full results, including the public documents and what still goes wrong, are in [the evaluation](docs/evaluation.md).

## Try it

You need a Mac with Apple silicon and **macOS 26** or later, Apple's command line tools and [uv](https://docs.astral.sh/uv/). Helo reads with **Qwen4 35B**, installed with the [Unsloth](https://unsloth.ai) app as `unsloth/Qwen4-35B-A3B-MLX-4bit`. It needs about 20 GB of free memory.

The same model reads more than twice as fast through [Strata](https://github.com/Niko1221/strata). This is optional, needs the Unsloth app too, downloads 34 GB and keeps as much:

```bash
uv run python -m helo.reading.strata.install
```

The quickest look needs no database. The workbench is the tool Helo is tested with, not the app itself, and comes with 20 invented letters in three languages:

```bash
uv run helo-eval workbench --demo
```

Then open [localhost:8321](http://localhost:8321) and see, step by step, what Helo reads. `--demo` makes sure it touches nothing but the invented samples.

### The family app, with invented letters

The family app also needs [PostgreSQL](https://www.postgresql.org) 15 or later with [pgvector](https://github.com/pgvector/pgvector) (on a Mac, [Postgres.app](https://postgresapp.com), which includes it) and [Node.js](https://nodejs.org) 22 or later.

```bash
uv run helo setup
```

```bash
uv run helo import-letters --demo
```

```bash
cd web && npm install && npm run build && cd ..
```

```bash
uv run helo serve --as demo
```

Open [localhost:8400](http://localhost:8400). You are in the Demo household, filled with the invented letters, on this computer only.

<details>
<summary><b>Running it for your own household</b></summary>

<br>

Set a password for the user that `helo setup` created, then start Helo for the phones in your home network:

```bash
uv run helo user password YOUR-NAME
```

```bash
uv run helo serve --network
```

The terminal shows the address, such as `https://your-mac.local:8400`, and a QR code. The first time, each phone opens that code's page and installs Helo's own certificate, which can vouch only for addresses in a home network. Without `--network`, Helo answers this computer only.

- `uv run helo user add NAME --name "Their name"` adds a family member.
- `uv run helo backup --to FOLDER` makes an encrypted backup, and `uv run helo backup --check FILE` proves that it restores.
- `uv run helo service install --network --backup-to FOLDER` keeps Helo running after a restart and backs up every night.

Remember the warning above: Helo is not yet reliable enough to be trusted with real deadlines.

</details>

## Develop

```bash
uv sync
```

```bash
uv run pytest
```

```bash
cd web && npm test && npm run check
```

The database tests create a throwaway database in a local PostgreSQL and remove it afterwards. Without PostgreSQL they are skipped.

| Folder | Holds |
|---|---|
| [`helo/reading/`](helo/reading) | Reading a letter: pages, extraction, checks, explanations |
| [`helo/deadlines/`](helo/deadlines) | The calendar and the deadline rules. No AI |
| [`helo/app/`](helo/app), [`helo/db/`](helo/db) | The family app's server, worker and database |
| [`web/`](web) | The family app's interface, in TypeScript and React |
| [`evaluation/`](evaluation) | The workbench and the scoring of test letters |
| [`samples/`](samples) | Invented letters with their correct answers |
| [`docs/`](docs) | Product, requirements, architecture, decisions and results |

## Read more

| You want to | Read |
|---|---|
| Understand what Helo is and who it is for | [Product](docs/product.md) |
| See where it is heading | [Roadmap](docs/roadmap.md) |
| Know what the first version must do | [Requirements](docs/requirements.md) |
| See how it is built | [Architecture](docs/architecture.md) |
| See how well it reads | [Evaluation](docs/evaluation.md), [Reading documents](docs/document-reading.md) |
| Work on deadlines | [German letters](docs/german-letters.md) |
| Check data protection and legal limits | [Privacy and legal](docs/privacy-and-legal.md) |
| Find out why something is the way it is | [Decisions](docs/decisions.md), [Open questions](docs/open-questions.md) |

## Status

**December 2026: [Phase 2](docs/roadmap.md), the first version for one household.** Sign-in, an encrypted connection for phones at home, calendar reminders, search, export and encrypted backups are built. Whether reading is reliable enough on real letters is still being tested, the last step of Phase 1.

## Contributing

Read [AGENTS.md](AGENTS.md) first. Its rules apply to people and AI tools alike.

> [!IMPORTANT]
> **Never add a real document** to this repository or to an issue: no letters, photos, extracted text, screenshots or logs that quote them. Use invented samples, like the ones in [`samples/`](samples).

A change to a deadline rule needs a link to the law, tests for weekends, holidays and month ends, and an entry in [German letters](docs/german-letters.md).

If you find a security problem, please report it privately to the owner instead of opening a public issue.

## Licence

No licence has been chosen yet. The code is public to read, but until a licence is added, no permission to use, copy or redistribute it is given.
