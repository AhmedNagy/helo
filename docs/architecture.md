# Architecture

**Status: being built in Phase 2.** The structure follows from accepted decisions. [The family app today](#the-family-app-today) describes what is built of it so far; [what exists today](#what-exists-today) describes the Phase 1 workbench, which stays the test tool.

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
| Database | PostgreSQL, also used as job queue. **Decided** ([D47](decisions.md)). Plain SQL and psycopg, no ORM ([D51](decisions.md)) | One system to run; can enforce household separation by row |
| Interface | Web app installable on the phone, in TypeScript with React and Vite. **Decided** ([D53](decisions.md)) | One interface for all tiers; React Native later for native apps |
| Models | Any server with an OpenAI-compatible interface, chosen by task and language ([D57](decisions.md)) | Local and hosted models become a setting |
| Packaging | Containers, except the model server on a Mac. On a PC, only the database runs in one so far (`compose.yaml`) | Same setup everywhere |

## The family app today

Built from 18 December 2026 in [Phase 2](roadmap.md#phase-2-first-version). It runs beside the workbench and shares its reading pipeline. Everybody signs in; phones in the home Wi-Fi reach it encrypted with Helo's own certificate ([how](#signing-in-and-encryption)).

```mermaid
flowchart TB
  B["Browser on this computer or a phone at home<br/>the React app, web/"]
  SP["Setup page, plain, port 8401<br/>only Helo's certificate"]

  subgraph mac["One Mac or PC, works offline"]
    S["App server<br/>helo serve, port 8400<br/>helo/app/server.py"]
    W["Worker<br/>one letter at a time<br/>helo/app/worker.py"]
    P["Reading pipeline<br/>helo/reading, unchanged"]
    C[("Cache on disk<br/>page pictures, copies of originals<br/>~/Library/Application Support/Helo")]
    subgraph pg["PostgreSQL: Postgres.app on a Mac, compose.yaml on a PC"]
      T[("Households, letters, original files,<br/>readings, facts, deadlines,<br/>answers, changes, jobs, access log")]
    end
  end

  B -->|"HTTPS, signed in,<br/>/api with the X-Helo header"| S
  B -.->|"once per phone"| SP
  S -->|"as helo_app, one household<br/>per transaction"| T
  W -->|"claim_job(), then that<br/>household only"| T
  W --> P
  S & W <--> C
  T -.->|"NOTIFY: a new job"| W

  classDef code fill:#dbeafe,stroke:#1d4ed8,color:#0f172a
  classDef apart fill:#f1f5f9,stroke:#64748b,color:#0f172a
  class S,W,P,B code
  class C,T,SP apart
```

| Part | Where | Job |
|---|---|---|
| Database | `helo/db/`, `helo/db/migrations/0001_foundation.sql` | Tables, household separation, the two functions that look across households, migrations |
| Data access | `helo/app/store.py`, `queue.py` | Adding, changing and deleting letters, answers, readings, the queue. Every function takes a connection that belongs to one household |
| Worker | `helo/app/worker.py` | Takes the oldest waiting job, runs the same `read_document` as the workbench, keeps the result. Only one runs, decided by a lock in PostgreSQL ([D55](decisions.md)) |
| Server | `helo/app/server.py` | The API under `/api`, and the built app from `web/dist` |
| Cache | `helo/app/cache.py` | Copies of originals and page pictures on disk, for the programs that need files. Made again from the database when missing ([D52](decisions.md)) |
| Emails | `helo/app/mail.py` | An email saved as a file: its PDF and photo attachments become the letter ([D69](decisions.md)) |
| Moving letters | `helo/app/importer.py` | Copies the letters of “My letters” from the private folder, with readings and confirmed dates. Changes nothing there |
| Interface | `web/` | React screens: sign-in, what to do next, all letters with search, adding a letter with the camera, one letter with its pages, questions, and settings. The first two can show one person's letters. Words in German, English and Arabic, right to left for Arabic. A web app manifest lets phones add it to the home screen; nothing is kept on the phone ([D63](decisions.md)) |
| Signing in | `helo/app/auth.py`, `migrations/0002_login.sql` | Passwords, sessions, limits on wrong tries ([D60](decisions.md)) |
| First setup and family | `helo/app/members.py`, `migrations/0008_first_setup.sql` | The first household in the browser, and who else can sign in ([D82](decisions.md)) |
| Certificates | `helo/app/tls.py`, `setup_page.py` | Helo's own certificate authority and the page phones install it from ([D59](decisions.md)) |
| Command | `helo/app/cli.py` | `helo setup`, `serve`, `worker`, `import-letters`, `household`, `user`, `status` |

### Questions in a person's own words

`helo/app/questions.py` ([D75](decisions.md)), the third layer of [Q17](open-questions.md). `POST /api/questions` stores the question in `questions` (`0007_questions.sql`) and queues a `question` job, a job without a letter. The worker:

1. asks the model to sort the question into `PLAN_SCHEMA`: `to_pay`, `due`, `from_sender` or `find`, a period, a sender, a kind of letter and words to look for. A sender counts only when it clearly matches one of the household's; anything outside the form becomes `find`;
2. answers `to_pay`, `due` and `from_sender` with code: `ask.to_pay`, `calendar.dues`, `ask.senders`;
3. for `find`, takes up to four whole pages with their rows: those with the passages closest in meaning (`store.passages_near`), then those where any of the words stands (`store.search`). Letters of the kind the question names come first; the others follow only if those hold no answer. The model gives the figures or names asked for as values, and at most four sentences, each with its pages. `_value` finds each value in a row of its page, with the words that name it in that row or at most two above, and keeps those rows; dates are refused, they come from code. `explain.problems` checks each sentence against its own pages. What fails is dropped and counted, and pages the answer does not rest on are left out;
4. stores the answer with its sources and, beside it, the deadlines of the letters it used, as code read them.

The app asks every three seconds while a question waits. It shows the values first, then the sentences, then only the rows they rest on; the whole page is folded. Questions and answers are part of the export, go with the household, and are never logged.

**On the console**, `helo serve` and `helo worker` print each step of a reading and of a question as it happens: what kind of question it is, how many letters and passages were searched, which letters and pages are read, what the model gave, why something was left out, and how long each took. Letters appear by number, questions by the start of their id. No word of a letter, a question or an answer is printed, so the console and the log files of the service can be shown to somebody else.

### Text recognition

`helo/reading/recognition.py` ([D74](decisions.md)) puts every engine behind one interface: a picture of a page in, lines out, each with text, confidence, a box from the top left, its slope and its words. The rest of the reading never knows which engine read the page. Two engines exist:

- **Apple's** (`apple`), through the Swift helper, on a Mac. The default there.
- **PaddleOCR** (`paddleocr`), PaddleOCR's models through ONNX Runtime with RapidOCR, on any computer. German and English with PP-OCRv6, one model for Latin script; Arabic with PP-OCRv5's Arabic model, which leaves out digits ([measured](evaluation.md#text-recognition-20-december-2026)). So the model that can see copies the text of those lines (`arabic.py`, [D87](decisions.md)), and no number copied that way is certain. A page is read as Latin script first; when a quarter of the lines found cannot be read or are doubtful, it is read as Arabic too. The five model files are in `models/paddleocr`, pinned by SHA-256, fetched once by `uv run python -m helo.reading.recognition install`. Reading never downloads.

`HELO_TEXT_RECOGNITION` chooses the engine. Each reading records the engine's version in `text_recognition`, and each engine keeps its own page cache (`pages.index_name`), so pages read by one are never taken for another's. A new engine is one class and one line in `ENGINES`.

### The look of the app

`web/src/styles.css` holds one design system for every screen, drawn anew on 21 December 2026 ([D77](decisions.md)). The picture behind it is a letter in its envelope:

- **The field on top** of every screen (`Band`) is the pale blue inside of an envelope. It says what the screen is about and holds its one task. Below it, white cards lie on a light table.
- **The next thing is large.** The first screen says who asks for what and by when, with the top of that very letter looking out of its envelope (`Peek`), so that people recognise the paper in their hand. It names an amount only if code confirmed it, and never one from a suspicious letter. The next five dates follow in a list.
- **The letter's own words stand beside the question.** Under "Is this date right?" a person sees the sentence the date comes from, on white paper under a marker pen. Tapping it shows the place in the letter (rule 6).
- **Yellow is a marker pen and means one thing: this needs a person.** It marks that sentence, dates nobody has checked, and notices that need attention. It is never a surface. Each mark also has a sign and words, so colour is never the only one.
- **The eye finds things by picture and colour before it reads.** Every kind of letter belongs to one of six groups, each with its own picture and colour on every screen (`family` in `logic.ts`, `Tile`): money, offices and courts, contracts, appointments, papers such as an ID card, and everything else. A suspicious letter looks like a warning, whatever it says it is. In the list of letters, grouped by month of arrival, the amount and the next date stand as chips; a date nobody has checked carries the yellow sign.
- **Sums and dates stand out in Helo's own texts** (`standsOut`). This only makes them stronger to the eye. Nothing is read from it, and no character changes.
- **Each person of the household has a colour**, the same on every screen, always with the name.
- **What can wait is folded, and says what it holds**: "6 more dates", "2 dates already passed". On a letter, the first three points stand open, and everything asked or dangerous always does. Warnings are never folded.
- **Navigation** stands at the bottom of a phone, in reach of the thumb, and on top of a wide screen: To do, Letters, Add, Ask, always with icon and word. "Back" leads to where the person came from.

How the screens behave was checked on 21 December 2026 against the rules of [UI UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill), read as a reference and not installed. A change to the interface keeps these:

- What Helo says about a letter is never cut off. Only passages found by searching are, because the letter shows them in full.
- "Back" returns to the same place in the list. Photos already taken stay while the person looks at another screen, in that tab only, until they are sent or the person signs out.
- What is wrong with a field is said right below it. Other errors stay until they are closed. Only confirmations go away by themselves.
- Marking a letter as done can be undone at once. Deleting cannot, so it asks first.
- A text or answer written by the model says that an AI wrote it and that it can be wrong.
- Each screen has one main button. On a letter with an unchecked date, that is the answer about the date, not "I am done".
- A password can be shown while typing. Loading shows the shape of what is coming, and only if it takes a moment. All movement stops for people who ask their device for less.

Different from those rules on purpose: a wide screen has its navigation on top instead of at the side, because there are only four places, and the button that deletes the household stays off until its name is typed.

The typeface is Readex Pro (SIL Open Font License), made for easy reading and with a matching Arabic. It comes from the package `@fontsource-variable/readex-pro` and is built into the app, so nothing is loaded from outside (rule 11). Text is 18 pixels by default, the smallest 14. Everything mirrors for Arabic through start and end instead of left and right, chevrons included; a name in another script keeps to the side the list reads from, and German legal terms inside Arabic text are isolated so they keep their order. Colours meet WCAG AA in light and dark (R27); a new colour pair needs the same check.

### How households are kept apart

Rule 9 is kept by the database, so that a bug in Helo cannot show one family's letters to another ([D54](decisions.md)).

- **Two roles.** `helo_owner` owns the tables and cannot log in. Helo connects as `helo_app`, which is no superuser and may not bypass row security. Helo refuses to start with a role that could.
- **One household per transaction.** `Database.household(id)` opens a transaction and names the household in it. Every table has a policy that shows and accepts only rows of that household. Without a household, a connection sees nothing.
- **Links stay inside.** A letter's files, readings, answers and jobs point to it with the household repeated in the key, so no record can point into another household.
- **Looking across households.** Only seven functions do. `setup_needed()` says whether nobody can sign in yet, and `first_household()` makes the first household while that is so. `claim_job()` returns the number and household of the next job and nothing else, and `recover_jobs()` puts back jobs whose worker stopped. For signing in, `sign_in_lookup()` returns the one person with a given sign-in name, and `session_of()` the person a session belongs to. For calendars, `calendar_of()` returns the calendar a secret address belongs to.
- **What must not change, cannot.** Helo has no right to change original files or readings (R3, rule 6), or to change or delete the history of changes and the access log (R21).
- **Same letter in two households** is no duplicate. Neither household may learn that the other has it.

Tests in `tests/test_database.py` try each of these against a real PostgreSQL.

### Signing in and encryption

- **Passwords** are kept as Argon2id hashes, at least 10 characters. A wrong name and a wrong password get the same answer and take the same time. Five wrong tries for a name, or twenty from one device, wait 15 minutes ([D60](decisions.md)).
- **Sessions.** Signing in sets a random token in a cookie that scripts cannot read, that is sent only over the encrypted connection, and only to this exact address (`__Host-helo`, `SameSite=Strict`). The database keeps only the token's SHA-256. A device stays signed in for 90 days after its last use and a year at most. Each person sees their devices in the settings and can sign any of them out. A new password signs out every other device.
- **Encryption** ([D59](decisions.md)). `helo serve --network` makes, once, a certificate authority in the data folder (`tls/`, key readable by this user only). It may only vouch for names ending in `.local`, for `localhost` and for private addresses, and says so in a critical part of the certificate. With it Helo signs a certificate for this computer's Bonjour name, such as `your-mac.local`, and its address in the home network, and makes a new one when the address changes or a month is left.
- **The setup page** on the next port (8401) is the only unencrypted one. It offers the authority's certificate, its fingerprint to compare with the terminal, and the steps for iPhone and Android in three languages. Everything else asked there is sent to the encrypted address.
- **On this computer alone**, `helo serve --as NAME` acts for one person without signing in, for development ([D56](decisions.md)). With `--network` it is refused.
- **The first setup** (`GET` and `POST /api/setup`) is the only change besides signing in that needs no session. The server takes it only from its own addresses, never from a header, and the database function locks the table, so two setups at once make one household. Behind a container or proxy every visitor would look the same: Helo then needs another proof, such as a code shown in the terminal.
- **Signing in, out, wrong tries, password changes, opening and downloading a letter** are written to the access log.

### Calendar reminders

- **Each calendar app fetches a secret address**, `/calendar/<token>.ics`, because it cannot sign in ([D65](decisions.md)). The address is made in the settings and shown once; the database keeps only its SHA-256 (`0004_calendars.sql`). `calendar_of()` is the fifth function that looks across households: it returns the calendar, its household and person, and records the fetch.
- **The file** (`helo/app/calendar.py`) follows RFC 5545: one all-day event per dated deadline of a letter not marked done, with the confirmed date where there is one. An unconfirmed date is marked tentative and says so in its description; only a date Helo doubts asks for confirmation in its title ([D79](decisions.md)). Past dates stay 30 days. The event names neither sender nor amount ([D64](decisions.md)).
- **Alarms** (R15): a week before and the day before at 9:00. Appointments the day before and on the day, end dates a month and a week before.
- **When a calendar stops fetching** (R17), for example because the phone was away from home, the overview says so after two days.
- Calendar apps fetch about every hour while they can reach Helo, which is in the home Wi-Fi only (D50). Away from home, the dates already fetched stay in the calendar and their alarms still ring.

### Export, deletion and backups

- **Export** (R22, `helo/app/export.py`): one ZIP file with a README, `letters.json`, `people.json`, `calendars.json` and the original files unchanged. Made in the household's own transaction, so nothing of another household can enter it. Only for people who manage the household; no password hashes and no secret addresses ([D66](decisions.md)).
- **Deleting the household** (R23): `DELETE FROM households` in its own transaction, and every record goes with it through the foreign keys. Then its cache folder. Only for people who manage it, after typing its name and the password.
- **Running by itself** (`helo/app/service.py`, [D70](decisions.md)): `helo service install` writes two launchd agents. One runs `helo serve` with the user's session and restarts it after a crash; the other runs `helo backup --keychain` every night, taking the passphrase from the Keychain. Logs go to the data folder and hold no letter content.
- **Backups** (R29, `helo/db/backup.py`, [D67](decisions.md)): `helo backup` runs pg_dump over the whole database and seals it with a passphrase. A small manifest inside records what was saved. `helo backup --check FILE` restores it into a throwaway database, compares every table's rows and the migrations, checks that a connection without a household still sees nothing, and removes the database again. `helo restore FILE` restores into a new database. The passphrase comes from `HELO_BACKUP_PASSPHRASE` or is asked for; without it a backup cannot be read.

### Search

`store.search` (R18) finds letters in which every word stands, in a page's text, the letter's name or the sender Helo read, case aside and also inside a word, so "rechnung" finds "Stromrechnung". Trigram indexes (`pg_trgm`, `0005_search.sql`) keep it quick and work for Arabic as for German. Signs such as `%` count as text. Filters: the kind of letter and a span of arrival dates. Each result carries about 160 characters around the first word found, as plain text with its page. The words searched for are never logged.

**By meaning** ([D73](decisions.md), `helo/reading/meaning.py`, `0006_meaning.sql`): each page's text is cut into passages of about 700 characters that end after a sentence and overlap by one sentence; a passage keeps its page and where it starts. bge-m3 turns each into a vector of 1,024 numbers in Unsloth's Python, in the sandbox without network, and the vectors go into `passages` with the model and version that made them. The worker makes them after each reading (a `meaning` job, which the app does not show as work on the letter), and the overview queues them for letters that have none for the current model, so a new model fills in by itself. A search of two words or more turns the words into a vector too, finds the closest passage of each letter of the household by cosine similarity, exactly and without an approximate index, and lists the letters within 0.05 of the closest one, none below 0.45, after the letters with the words ([measured](evaluation.md#search-by-meaning-20-december-2026)). The model's files are in `models/bge-m3` with a `REVISION` file naming the pinned version, kept out of git; a copy of another version is not used, and Helo looks nowhere else ([D73](decisions.md)). The server and the worker share one model process, which ends after ten idle minutes.

### Questions answered by code

`helo/app/ask.py` (R19, [D71](decisions.md)) answers fixed questions from the facts of the reading a person sees, with no model. `GET /api/ask/to-pay` lists the amounts the open letters ask for (`facts.kind = 'amount'`, `detail = 'payment_due'`) with their page and words, the earliest payment date (a person's answer first), and a total per currency of the amounts it can vouch for. Every other amount carries why it was left out: `unsure`, `several`, `careful`, `no_date` or `unread`. `GET /api/ask/senders` groups the letters by sender. The app shows both at `/ask`. `ask.look_alikes` compares a letter's whole text with the household's other letters by trigram similarity, and the letter's page lists those at 0.8 or more with the same printed date ([D72](decisions.md)).

### Lessons from paperless-ngx

[Paperless-ngx](https://docs.paperless-ngx.com) is a mature open-source archive for documents, with local AI since version 3 (July 2026). Helo does not copy it, but takes these lessons, checked on 20 December 2026:

- **Vectors record their model.** Paperless-ngx must rebuild its whole AI index when the embedding model changes. Helo stores the model with each vector, rebuilds as a background job, and uses word search until it is done.
- **One store.** Its search index lives in files beside the database and can break apart from it. Helo keeps text, facts and vectors in PostgreSQL: one transaction, one backup, one row security.
- **Duplicates by content, not only by file** ([D72](decisions.md)).
- **Backups while running.** Its documentation asks to stop it for a backup. `helo backup` uses pg_dump, which takes a consistent snapshot while Helo runs.
- **Stored secrets stay with their server.** A flaw in its mail settings (CVE-2026-71244) let a request send a saved mail password to another server. When Helo fetches mail, a saved password will only ever go to the server it was saved for.
- **Suggestions wait for a person.** Paperless-ngx can apply AI suggestions by itself. Helo never acts on what a model read without showing it, and never on deadlines (rules 4 and 5).

### Choosing models by language

[D57](decisions.md) lets Helo use a different model for each task and language. Not built yet; these are the limits it has to respect:

- **The language is known before a model is needed.** The person names it when adding a letter, and code detects it after the pages are read. Letters in two languages, such as a German notice with an Arabic translation, go to the model for the language of the binding text, German.
- **Only one large model fits in memory.** Loading another takes about a minute. The worker should take the letters for the model already loaded first, and switch only when none are left.
- **Every reading keeps the model that made it**, as now, so results stay comparable and a letter can be read again when a better model arrives.
- **A switch needs proof.** The comparison in the workbench already scores German, English and Arabic apart. A model takes over a language only when it scores better there, on the same letters.
- **Search by meaning needs one shared space.** Vectors from different embedding models cannot be compared. A family will ask in English or Arabic about German letters, so one multilingual embedding model must cover every letter. A model that is better for one language can be added as a second index for that language, and the results of both merged. Each vector records the model that made it; changing the model means computing the vectors again, which runs locally.
- **Rule 4 and rule 11 hold for every model.** Whatever model reads, code calculates deadlines, and each model must run offline.

### Main tables

| Table | Holds |
|---|---|
| `households`, `people`, `users` | Who. A person can have letters without signing in. Login comes in the next step |
| `documents`, `document_files` | A letter, numbered within its household, and its original files in order, unchanged |
| `readings`, `facts`, `deadlines` | Each reading in full, with its facts and deadlines also as rows for lists and the calendar |
| `detailed_explanations`, `pages` | Written on request; page text for search |
| `answers`, `changes` | Dates a person confirmed or corrected, and every change with the value before it, including who a letter is for (`0003_concerns.sql`) |
| `jobs` | Waiting and running work. Survives a restart; a job that stopped Helo three times fails |
| `calendars` | Calendar subscriptions: the fingerprint of their secret address, and when they last fetched |
| `access_log` | Who opened, downloaded, changed or deleted which letter, and when. Never what it says |

### Not yet

- **Passkeys and adding people in the app**: people are added and get passwords with `helo user` on the computer for now.
- **Helo's notes in German and Arabic**: the app's own words are in three languages, but reasons, counting steps and error messages written by the reading code are in English ([Q20](open-questions.md)).

## What exists today

Phase 1 runs [the steps above](#how-a-document-is-processed) on one Mac, with files instead of a database.

| Folder | Holds |
|---|---|
| `helo/deadlines/` | Calendar, rules, and combining a rule with what the letter says. No AI |
| `helo/reading/` | `pages` (text with positions), `rows` (answers back to their questions), `forms` (ticks and filled-in fields), `look` (second reading of the picture), `extract` (what the model is asked), `check` (does it stand in the letter?), `explain`, `important` (what one needs to know besides deadlines), `deep` (the detailed explanation), `questions` (what such a letter normally answers), `models` (who may read what), `pipeline` |
| `helo/reading/recognition.py` | Text recognition behind one switch: Apple's or PaddleOCR |
| `helo/reading/arabic.py` | Arabic pages found by PaddleOCR, copied by the model that can see |
| `helo/reading/mac/` | Apple's text recognition and built-in model, in Swift |
| `helo/reading/hardware.py` | Which graphics processor this computer has: Apple's or an NVIDIA card, or what is missing |
| `helo/reading/process.py` | A model in a program of its own, and the sandbox without network. Only one is loaded at a time |
| `helo/reading/strata/` | Qwen4 through Strata's engine, and its installer |
| `helo/reading/unsloth/` | Uses models installed with the Unsloth app, without copying them |
| `evaluation/` | Storage, scoring, command line, terminal output and the workbench |
| `samples/` | Invented letters, their answers, and the script that draws them. Not in the public repository ([D84](decisions.md)) |

### The parts on one Mac

Colours: blue is ordinary code, orange is the AI model, grey is a separate helper process, red is what real letters never reach.

```mermaid
flowchart TB
  B1["Browser on the Mac"]
  B2["Phone or laptop in the home network<br/>types an access code"]

  subgraph mac["One Mac, works offline"]
    CLI["Command line<br/>helo-eval read, score"]
    S["Workbench server<br/>the test tool"]
    J["Job queue<br/>one letter at a time"]
    P["Reading pipeline<br/>helo/reading"]
    ST[("Store<br/>samples/ and .helo-work/<br/>private folder ~/Helo-private")]
    O["File opener render.py<br/>separate process"]
    V["Apple text recognition<br/>separate process, photos"]
    R["Deadline rules and calendar<br/>helo/deadlines, no AI"]
    U["Qwen in Strata's engine<br/>or the Unsloth app's<br/>separate process<br/>sandbox without network"]
  end

  X["Hosted models<br/>invented or redacted<br/>documents only"]

  B1 --> S
  B2 -->|"only with --network"| S
  S --> J --> P
  CLI --> P
  S <--> ST
  P --> ST
  P --> O & V & R
  P <-->|"text through a pipe"| U
  P -.-x|"check_allowed refuses real letters"| X

  classDef code fill:#dbeafe,stroke:#1d4ed8,color:#0f172a
  classDef model fill:#ffedd5,stroke:#c2410c,color:#0f172a
  classDef apart fill:#f1f5f9,stroke:#64748b,color:#0f172a
  classDef never fill:#fee2e2,stroke:#b91c1c,color:#0f172a,stroke-dasharray:4 3
  class S,J,P,R,CLI code
  class U model
  class O,V apart
  class X never
```

- The server, the queue and the pipeline run in one Python program. Files are opened, photos recognised and the model run in separate processes, so a broken file or a crash cannot take Helo down, and the model has no network.
- The command line runs the same pipeline without the server.
- Only one model fits in memory, so the queue reads one letter at a time.

### Reading one letter

`read_document` in `pipeline.py` runs these five steps. Each is shown in the workbench with its time and a short note.

```mermaid
flowchart LR
  F["Uploaded file<br/>PDF, photo or scan"]

  subgraph s1["1 · Read the pages"]
    direction TB
    A1["Open it in a separate process<br/>render.py"] --> A2["Keep only text a person can see,<br/>report hidden text"]
    A2 --> A3{"Text in<br/>the file?"}
    A3 -->|"no, a picture"| A4["Text recognition<br/>Apple's or PaddleOCR"]
    A3 -->|"yes"| A5
    A4 --> A5["Answers back beside their questions<br/>rows.py, forms.py"]
  end

  subgraph s2["2 · Extract facts"]
    direction TB
    B1["The model copies words:<br/>type, sender, dates, amounts,<br/>deadline passages, requests<br/>extract.py"]
  end

  subgraph s3["3 · Check facts"]
    direction TB
    C1["Find each copied word in the letter,<br/>read dates and amounts by code<br/>check.py"]
    C1 --> C2["Search for deadline passages<br/>the model missed"]
    C2 --> C3["Pictures only: the model reads<br/>digits and ticks again<br/>look.py"]
    C3 --> C4{"Both readings<br/>agree?"}
    C4 -->|"yes"| C6["Certain"]
    C4 -->|"no"| C5["Uncertain"]
  end

  subgraph s4["4 · Calculate deadlines"]
    direction TB
    D1["Rule + arrival date + calendar:<br/>weekends, holidays, month ends<br/>helo/deadlines"]
    D1 --> D2["Uncertain: the earlier date,<br/>and the user is asked"]
  end

  subgraph s5["5 · Explain"]
    direction TB
    E1["The model writes a summary<br/>and what is asked<br/>explain.py"]
    E1 --> E2["Code checks it: numbers stand<br/>in the letter, no advice,<br/>no all-clear"]
    E2 --> E4["Important points: the model<br/>names lines, code checks them<br/>important.py"]
    E3["Deadline sentences<br/>written by code"]
  end

  SV[("Reading saved with<br/>model and pipeline version")]
  G["On request: detailed explanation<br/>and usual questions<br/>deep.py, questions.py"]

  F --> s1 --> s2 --> s3 --> s4 --> s5 --> SV -.-> G

  classDef code fill:#dbeafe,stroke:#1d4ed8,color:#0f172a
  classDef model fill:#ffedd5,stroke:#c2410c,color:#0f172a
  classDef apart fill:#f1f5f9,stroke:#64748b,color:#0f172a
  class A2,A3,A5,C1,C2,C4,C5,C6,D1,D2,E2,E3 code
  class B1,C3,E1,E4,G model
  class A1,A4 apart
```

The model only copies words, names lines or writes prose. Every date, amount, tick and deadline that Helo shows as certain comes from code. The [rules below](#how-the-rules-in-agentsmd-are-kept) say how each step keeps that promise.

### From upload to answer

What happens in the workbench. [The family app](#the-family-app-today) has the same steps, with its queue in the database.

```mermaid
sequenceDiagram
  actor U as Person
  participant W as Browser
  participant S as Workbench server
  participant Q as Job queue
  participant P as Pipeline
  participant M as Qwen in its sandbox
  participant F as Store

  U->>W: Add a letter
  W->>S: POST /api/documents
  S->>F: Save the files and details
  U->>W: Explain this letter
  W->>S: POST /api/read
  S->>S: check_allowed: real letters only to local models
  S->>Q: Queue it
  par Reading in the background
    Q->>P: read_document
    P->>M: Text of the letter, through a pipe, several times
    M-->>P: Answers in a fixed structure
    P->>F: Save the reading
  and The browser asks every 1.5 seconds
    W->>S: GET /api/state
    S-->>W: Step and progress
  end
  W->>S: GET /api/documents/{id}
  S-->>W: Explanation, deadlines, what to check
  W-->>U: Shows it beside the pages
  U->>W: Confirm or change a date
  W->>S: PATCH /api/documents/{id}
  S->>F: Stored beside Helo's reading, which stays as it was
```

### How the rules in [AGENTS.md](../AGENTS.md) are kept

- **The model only copies words.** Code finds those words in the letter, reads dates and amounts from them, and marks everything else uncertain.
- **Helo reads only what a person can see.** A PDF can hide text that is white, tiny or beside the page, to give orders to an AI model. `render.py` compares every word with the picture of the page, leaves out what is invisible, and reports it.
- **Ticks and entries of forms are read by code**, not judged by the model. An amount or deadline beside an empty box is never certain ([how](document-reading.md#what-helo-does-now)).
- **Code decides which answer belongs to which question**, by the position on the page, before the model sees the text. Something written that cannot be read becomes [?], and an answer without a question is never assigned ([how](document-reading.md#questions-and-answers)).
- **A date is a certain deadline only if the letter's wording says so.** The model's claim is not enough. Dates in a passage addressed to a computer are never certain.
- **Arabic digits read from a picture are certain only if two independent readings agree** on them, and nowhere on that page disagree ([results](document-reading.md#what-the-second-look-changes)). With a model that cannot see, they are never certain.
- **Long letters are explained from all their pages.** If a letter doesn't fit into one request, the model first writes notes on each part. Code drops notes with numbers that are not in that part, and the result names the pages it covers.
- **A changed bank account is pointed out by code** (`helo/app/bank.py`, R10). It finds valid IBANs in the letter's text and compares them with the same sender's other letters in the household. Helo never calls a letter fake.
- **Numbers are only money if the letter says so.** Code drops amounts with another unit, such as kWh, and tells subtotals from the sum still to pay.
- **Deadline sentences are written by code** in every language. The model only describes the letter.
- **The important points are chosen by the model and checked by code.** It names the lines each point rests on. A point without a place in the document, with advice, or with an all-clear is refused. One with a number that does not stand there is marked. Each part of a long letter gets a say, and pages that could not be searched are named.
- **The model may not conclude that nothing is asked.** Code removes such sentences. If nothing is left, it writes that Helo found no clear request and that the reader should look. The other way round, a request is marked if no sentence in the document asks for anything.
- **English texts use English dates and numbers.** Code turns 01.08.2031 into 1 August 2031, because English readers could take it for 8 January.
- **The detailed explanation is checked point by point.** The model names the lines each point rests on. Code marks a point if its numbers or dates do not stand there, if it rests on an empty box, if it contradicts the answer in the form, or if the sentence breaks off. It drops advice. If the model stops before the end, Helo goes on from there. Then it lists every line with an amount, date, tick or answer that no point mentions. It is written on request and kept with the reading.
- **Usual questions only get pointers.** For each kind of letter, code holds a list of questions, such as "What is the rent?". The model answers with numbers of explained points, or of lines in the letter, and never with text. So it cannot add a claim. Code refuses an answer without the amount, date or subject the question needs. No question asks for a deadline.
- **Explanations are in English unless other languages are chosen**, in the workbench under “Explain in” or with `helo-eval read --explain en,de,ar`. Each language is a separate request to the model.
- **One usual model.** `DEFAULT` in `models.py` names it: Qwen4 35B through Strata ([D78](decisions.md)). Where Strata is not installed, on a Mac `FALLBACK` reads, the same model through the Unsloth app; on a PC Helo says how to install it. `HELO_READER` overrides both on one computer. After a change of model, letters keep the reading they have, and the family app offers to read them again; a detailed explanation needs that first. If it is missing, Helo reports that instead of using a weaker one.
- **Real documents go to local models only.** `check_allowed` in `models.py` is the one place that decides. Local means this computer or a numbered address in the home network. Ollama's hosted models count as outside, although their address looks local.
- **Strata's engine is driven directly, not through its server.** The server only checks the form of an answer afterwards. The engine asks before every step which words are allowed, and `strata/worker.py` answers with masks made from the form (llguidance). The engine and the program that turns a picture into words are children of the worker, in the same sandbox without network. The worker needs two libraries, a tokenizer and llguidance: on a Mac it runs in the Unsloth app's Python, which has them, on a PC in Helo's own.
- **The computer is recognised, not configured** (`hardware.py`, [D86](decisions.md)). It answers `metal` for a Mac with Apple silicon and `cuda` for a Linux PC with an NVIDIA card that the pinned engine supports; otherwise it says what is missing: no driver, too old, too little memory. Of several cards, the one with the most memory reads, unless `CUDA_VISIBLE_DEVICES` names one. The installer, the worker's settings (`OPTIONS` in `strata/worker.py`) and the usual model follow from the answer. The model file is the same on both. An installation remembers which computer it was made for, so a folder copied from the other one is not used.
- **On an NVIDIA card the model is split.** The card holds the parts used most, as many as fit, and the processor computes the rest from the computer's memory. So a card of 8 GB reads with a model of 20 GB, slower than one that holds it all. What the card holds stays the same while it reads, so that a letter gets the same answers again ([measured](evaluation.md#on-a-pc-with-an-nvidia-card-25-december-2026)). Search by meaning stays off the card, because the reading model fills it.
- **The sandbox without network** is macOS's own on a Mac and bubblewrap on Linux: a network of its own with nothing in it, not even this computer's other programs, and `/run` hidden, where programs such as Docker listen. Helo tries it once before it relies on it. Where it does not work, no model is offered.
- **A letter cannot write the model's own marks.** The chat format has marks such as `<|im_end|>`. With Strata, text from a letter is turned into ordinary words even if it spells out such a mark (rule 8).
- **Strata's faster scoring is switched off** (`STRATA_METAL_QSA_SCORE_T=0`). Above 2,048 words the model attends only to the words that score highest, and the fast scoring gave wrong scores on the M1 Max ([what happened](evaluation.md#strata-as-a-faster-engine-21-december-2026)). `uv run python -m helo.reading.strata.install check` repeats the test on any computer. This setting is the Mac's only.
- **Unsloth models run without any network access.** Helo starts Unsloth's own Python in the sandbox that blocks the network, and passes letters through a pipe. It needs neither Unsloth's server nor an API key. A test checks the block. A model that loads but has too little memory to answer is reported as such and unloaded.
- **A letter's pages are prepared once, completely, by one task at a time** (`load_pages`). Opening a letter and reading it can start together. Before 17 December 2026 both wrote the same picture, and text recognition could see half of it: a line with an appointment went missing without any warning.
- **The workbench is no place for everyday letters.** Until 21 December 2026 it also had a simple page, “My letters”. The family app replaced it ([D76](decisions.md)). Letters once added there are still in the private folder as the set `household`, are never scored, and move to the family app with `helo import-letters`.
- **Files are opened in a separate process**, and their type is judged by content.
- **The terminal shows progress, not contents.** `evaluation/console.py` prints the letter's number, the step, counts and times. It never prints a title, sender, amount or date, and for a fault only its kind and place in the code.
- **Stopping is safe.** Ctrl+C ends a running model at once. An interrupted letter keeps its earlier result and is not recorded as failed.
- **The workbench answers this computer only**, unless it is started with `--network`. Then it also listens on the computer's home network address, and every other device must type an access code that is new at each start (`evaluation/workbench/access.py`). Five wrong codes in a minute block further tries. The connection is not encrypted, so this is for a trusted home network, not for guest or public Wi-Fi. Requests from other websites are always refused.
- **Writing the correct answers uses code only** (`evaluation/labelling.py`). The workbench offers the lines of the page, with the dates and amounts code finds in them, and plain counting of days. A model never sees a letter before its answers are written, so they stay independent ([how](evaluation.md#writing-them-quickly)).
- **Not in the workbench:** households and a log of who opened what. They exist in [the family app](#the-family-app-today).

## Development machines

| Machine | Use |
|---|---|
| MacBook Pro M1 Max, 32 GB | Main machine: development and mid-size models |
| PC with RTX 2070 (8 GB), 32 GB RAM, Linux Mint 22 | Runs Helo with the same model since 25 December 2026 ([D86](decisions.md)) |

**Containers on macOS cannot use the Mac's GPU.** [Docker confirms this](https://www.docker.com/blog/docker-model-runner-vllm-metal-macos/). Run the model server directly on macOS and let the containers reach it over HTTP.

Models to try first, checked December 2026:

| Model | Size at 4-bit | Machine |
|---|---|---|
| Qwen4 35B A3B (UD-IQ4_XS, Strata) | 34 GB on disk, of which 20 GB must fit into the memory of the graphics processor; about 3.7 GB of that stay free | Mac, in use |
| Qwen4 35B A3B (Unsloth, MLX) | 33 GB on disk. Unsloth keeps part of it there, so it runs in 32 GB of memory | Mac, fallback |
| Gemma 4 26B A4B | [14.4 GB](https://ai.google.dev/gemma/docs/core), plus working memory | Mac |
| Gemma 4 31B | 8-bit: 34 GB, does not run in 32 GB. A 4-bit copy (19 GB) runs, and was [compared](evaluation.md#qwen-and-gemma-18-december-2026) on 18 December 2026 | Mac, not chosen |
| Qwen3-VL 8B | about 6 GB | Mac, tight on the PC |
| Qwen3-VL 4B | about 3.3 GB | PC |
| Mistral OCR (EU provider) | hosted, about $4 per 1,000 pages | Invented or redacted documents only |

Helo ships no model: each household installs and chooses its own ([D58](decisions.md)), so licences are not checked for now. The program that runs a model is a separate question if Helo ever ships one: Strata's is MIT, Unsloth's is AGPL ([Q16](open-questions.md)).

## Security basics

- Encrypted disks on every machine, and encrypted backups stored elsewhere
- No document content in logs or error reports
- Secrets outside the repository
- Uploaded files are untrusted: limit type and size, and process them in isolation
- The model has no tools and no network access, so instructions hidden in a letter cannot cause actions
- Updates for installed versions are signed

