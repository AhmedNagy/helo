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
| `helo/reading/` | `pages` (text with positions), `rows` (answers back to their questions), `forms` (ticks and filled-in fields), `look` (second reading of the picture), `extract` (what the model is asked), `check` (does it stand in the letter?), `explain`, `important` (what one needs to know besides deadlines), `deep` (the detailed explanation), `questions` (what such a letter normally answers), `models` (who may read what), `pipeline` |
| `helo/reading/mac/` | Apple's text recognition and built-in model, in Swift |
| `helo/reading/unsloth/` | Uses models installed with the Unsloth app, without copying them |
| `evaluation/` | Storage, scoring, command line, terminal output and the workbench |
| `samples/` | Invented letters, their answers, and the script that draws them |

How the rules in [AGENTS.md](../AGENTS.md) are kept:

- **The model only copies words.** Code finds those words in the letter, reads dates and amounts from them, and marks everything else uncertain.
- **Helo reads only what a person can see.** A PDF can hide text that is white, tiny or beside the page, to give orders to an AI model. `render.py` compares every word with the picture of the page, leaves out what is invisible, and reports it.
- **Ticks and entries of forms are read by code**, not judged by the model. An amount or deadline beside an empty box is never certain ([how](document-reading.md#what-helo-does-now)).
- **Code decides which answer belongs to which question**, by the position on the page, before the model sees the text. Something written that cannot be read becomes [?], and an answer without a question is never assigned ([how](document-reading.md#questions-and-answers)).
- **A date is a certain deadline only if the letter's wording says so.** The model's claim is not enough. Dates in a passage addressed to a computer are never certain.
- **Arabic digits read from a picture are certain only if two independent readings agree** on them, and nowhere on that page disagree ([results](document-reading.md#what-the-second-look-changes)). With a model that cannot see, they are never certain.
- **Long letters are explained from all their pages.** If a letter doesn't fit into one request, the model first writes notes on each part. Code drops notes with numbers that are not in that part, and the result names the pages it covers.
- **Numbers are only money if the letter says so.** Code drops amounts with another unit, such as kWh, and tells subtotals from the sum still to pay.
- **Deadline sentences are written by code** in every language. The model only describes the letter.
- **The important points are chosen by the model and checked by code.** It names the lines each point rests on. A point without a place in the document, with advice, or with an all-clear is refused. One with a number that does not stand there is marked. Each part of a long letter gets a say, and pages that could not be searched are named.
- **The model may not conclude that nothing is asked.** Code removes such sentences. If nothing is left, it writes that Helo found no clear request and that the reader should look. The other way round, a request is marked if no sentence in the document asks for anything.
- **English texts use English dates and numbers.** Code turns 01.08.2031 into 1 August 2031, because English readers could take it for 8 January.
- **The detailed explanation is checked point by point.** The model names the lines each point rests on. Code marks a point if its numbers or dates do not stand there, if it rests on an empty box, if it contradicts the answer in the form, or if the sentence breaks off. It drops advice. If the model stops before the end, Helo goes on from there. Then it lists every line with an amount, date, tick or answer that no point mentions. It is written on request and kept with the reading.
- **Usual questions only get pointers.** For each kind of letter, code holds a list of questions, such as "What is the rent?". The model answers with numbers of explained points, or of lines in the letter, and never with text. So it cannot add a claim. Code refuses an answer without the amount, date or subject the question needs. No question asks for a deadline.
- **Explanations are in English unless other languages are chosen**, in the workbench under “Explain in” or with `helo-eval read --explain en,de,ar`. Each language is a separate request to the model.
- **One usual model.** `DEFAULT` in `models.py` names it, and changing Helo to another model means changing that line. `HELO_READER` overrides it on one computer. If it is missing, Helo reports that instead of using a weaker one.
- **Real documents go to local models only.** `check_allowed` in `models.py` is the one place that decides. Local means this computer or a numbered address in the home network. Ollama's hosted models count as outside, although their address looks local.
- **Unsloth models run without any network access.** Helo starts Unsloth's own Python in a macOS sandbox that blocks the network, and passes letters through a pipe. It needs neither Unsloth's server nor an API key. A test checks the block. A model that loads but has too little memory to answer is reported as such and unloaded.
- **A letter's pages are prepared once, completely, by one task at a time** (`load_pages`). Opening a letter and reading it can start together. Before 17 December 2026 both wrote the same picture, and text recognition could see half of it: a line with an appointment went missing without any warning.
- **Two interfaces, one server.** `/` is the test workbench. `/letters.html` is the simple page (`letters.js`, `letters.css`). It shows the newest result of Helo's usual model and reads with that one only. Its letters belong to the set `household`, which is never scored. Dates the user confirms or changes are stored beside Helo's reading, which stays as it was.
- **Files are opened in a separate process**, and their type is judged by content.
- **The terminal shows progress, not contents.** `evaluation/console.py` prints the letter's number, the step, counts and times. It never prints a title, sender, amount or date, and for a fault only its kind and place in the code.
- **Stopping is safe.** Ctrl+C ends a running model at once. An interrupted letter keeps its earlier result and is not recorded as failed.
- **The workbench answers this computer only**, unless it is started with `--network`. Then it also listens on the computer's home network address, and every other device must type an access code that is new at each start (`evaluation/workbench/access.py`). Five wrong codes in a minute block further tries. The connection is not encrypted, so this is for a trusted home network, not for guest or public Wi-Fi. Requests from other websites are always refused.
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
| Gemma 4 31B | 8-bit: 34 GB, does not run in 32 GB. A 4-bit copy (19 GB) runs, and was [compared](evaluation.md#qwen-and-gemma-18-december-2026) on 18 December 2026 | Mac, not chosen |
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

