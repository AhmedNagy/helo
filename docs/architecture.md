# Architecture

**Status: proposed for Phase 2.** The structure follows from accepted decisions; the specific tools are suggestions to confirm. [What exists today](#what-exists-today) is the smaller Phase 1 version.

## What shapes it

- One application runs in three places: hosted, on-site device, own machine.
- It must work on one offline machine, so no essential part may depend on a single cloud provider.
- AI models change quickly and differ by machine, so they must be replaceable.
- Mistakes have consequences, so facts, sources and corrections must be traceable.

## Overview

```mermaid
flowchart LR
  P[Phone or computer browser] --> W[Web app and API]
  W --> D[(Database)]
  W --> F[(Encrypted files)]
  D --> K[Background worker]
  K --> F
  K --> M[Model server]
  K --> R[Deadline rules]
  K --> N[Reminders]
```

| Part | Job |
|---|---|
| Web app and API | Upload, show, correct, search, ask, export |
| Worker | Runs slow jobs: reading, explaining, reminders |
| Model server | Runs the AI model, reached over HTTP |
| Deadline rules | Plain, tested code without AI |
| Database | Households, users, documents, facts, deadlines, jobs, corrections |
| File storage | Original files, encrypted |

## How a document is processed

1. **Store** the original and record a fingerprint, so duplicates are noticed.
2. **Read** the pages into text with positions.
3. **Extract** type, sender, dates, amounts and requests in a fixed structure, each with its source text.
4. **Check** by code: does the source text appear in the document, is the date valid, do the amounts parse? What fails is marked uncertain.
5. **Calculate** deadlines from the extracted facts, the arrival date and the rules.
6. **Explain** in the user's language, using the checked facts.
7. **Ask** the user about anything uncertain and every critical deadline.

Each step stores its result with the model and version used, so a document can be processed again and compared.

## Main data

| Record | Holds |
|---|---|
| Household | The boundary for all data |
| Person, User | Who documents concern, and who can log in. Not always the same |
| Document, Page | Original file, language, arrival date, processing state |
| Fact | Kind, value, confidence, page, source text, model version |
| Deadline | Date, rule used, inputs, calculation, confirmed or not |
| Correction | Old value, new value, who, when |
| Reminder | When, how, delivered or failed |
| Access log | Who opened or changed what |

Every record except the household itself carries a household identifier. The database should enforce the separation as well as the application.

## Proposed tools

| Area | Proposal | Reason |
|---|---|---|
| Language | Python for extraction, API and worker | Strongest support for document and AI work |
| Database | PostgreSQL, also used as job queue | One system to run; can enforce household separation by row |
| Interface | Web app installable on the phone; framework open | One interface for all tiers |
| Models | Any server with an OpenAI-compatible interface | Local and hosted models become a setting |
| Packaging | Containers, except the model server on a Mac | Same setup everywhere |

## What exists today

Phase 1 runs [the steps above](#how-a-document-is-processed) on one Mac, with files instead of a database.

| Folder | Holds |
|---|---|
| `helo/deadlines/` | Calendar, rules, and combining a rule with what the letter says. No AI |
| `helo/reading/` | `pages` (text with positions), `extract` (what the model is asked), `check` (does it stand in the letter?), `explain`, `models` (who may read what), `pipeline` |
| `helo/reading/mac/` | Apple's text recognition and built-in model, in Swift |
| `helo/reading/unsloth/` | Uses models installed with the Unsloth app, without copying them |
| `evaluation/` | Storage, scoring, command line, terminal output and the workbench |
| `samples/` | Invented letters, their answers, and the script that draws them |

How the rules in [AGENTS.md](../AGENTS.md) are kept:

- **The model only copies words.** Code finds those words in the letter, reads dates and amounts from them, and marks everything else uncertain.
- **Helo reads only what a person can see.** A PDF can hide text that is white, tiny or beside the page, to give orders to an AI model. `render.py` compares every word with the picture of the page, leaves out what is invisible, and reports it.
- **A date is a certain deadline only if the letter's wording says so.** The model's claim is not enough. Dates in a passage addressed to a computer are never certain.
- **Arabic digits read from a picture are never certain.** The text recognition misreads them, and Helo cannot notice ([results](evaluation.md#letters-written-by-others)).
- **Long letters are explained from all their pages.** If a letter doesn't fit into one request, the model first writes notes on each part. Code drops notes with numbers that are not in that part, and the result names the pages it covers.
- **Numbers are only money if the letter says so.** Code drops amounts with another unit, such as kWh, and tells subtotals from the sum still to pay.
- **Deadline sentences are written by code** in all three languages. The model only describes the letter.
- **Real documents go to local models only.** `check_allowed` in `models.py` is the one place that decides. Local means this computer or a numbered address in the home network. Ollama's hosted models count as outside, although their address looks local.
- **Unsloth models run without any network access.** Helo starts Unsloth's own Python in a macOS sandbox that blocks the network, and passes letters through a pipe. It needs neither Unsloth's server nor an API key. A test checks the block.
- **Files are opened in a separate process**, and their type is judged by content.
- **The terminal shows progress, not contents.** `evaluation/console.py` prints the letter's number, the step, counts and times. It never prints a title, sender, amount or date, and for a fault only its kind and place in the code.
- **Stopping is safe.** Ctrl+C ends a running model at once. An interrupted letter keeps its earlier result and is not recorded as failed.
- **The workbench answers this computer only** and refuses requests from other websites.
- **Not yet:** households (Phase 1 has one user and no database) and a log of who opened what.

## Development machines

| Machine | Use |
|---|---|
| MacBook Pro M1 Max, 32 GB | Main machine: development and mid-size models |
| PC with RTX 2070 (8 GB), 32 GB RAM | Optional: small models, long test runs, test server |

**Containers on macOS cannot use the Mac's GPU.** [Docker confirms this](https://www.docker.com/blog/docker-model-runner-vllm-metal-macos/). Run the model server directly on macOS and let the containers reach it over HTTP.

Models to try first, checked December 2026:

| Model | Size at 4-bit | Machine |
|---|---|---|
| Qwen4 35B A3B (Unsloth, MLX) | 33 GB on disk. Unsloth keeps part of it there, so it runs in 32 GB of memory | Mac, in use |
| Gemma 4 26B A4B | [14.4 GB](https://ai.google.dev/gemma/docs/core), plus working memory | Mac |
| Qwen3-VL 8B | about 6 GB | Mac, tight on the PC |
| Qwen3-VL 4B | about 3.3 GB | PC |
| Mistral OCR (EU provider) | hosted, about $4 per 1,000 pages | Invented or redacted documents only |

Check each model's licence before distributing it with Helo. The same goes for the programs that run them: Unsloth's is AGPL and stays a test tool for now ([Q16](open-questions.md)).

## Security basics

- Encrypted disks on every machine, and encrypted backups stored elsewhere
- No document content in logs or error reports
- Secrets outside the repository
- Uploaded files are untrusted: limit type and size, and process them in isolation
- The model has no tools and no network access, so instructions hidden in a letter cannot cause actions
- Updates for installed versions are signed

