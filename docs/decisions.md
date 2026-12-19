# Decisions

What was decided, by whom, and why. Add new entries at the end of the right table. Don't delete old ones: mark them **Replaced by D…**.

- **Accepted**: stated by the project owner.
- **Proposed**: recommended during planning, not confirmed by the owner.

## Accepted

| No. | Date | Decision | Reason |
|---|---|---|---|
| D1 | 2026-12-15 | Helo is a product, not a personal tool. It is tested in one household first | Start small, prove it works, then grow |
| D2 | 2026-12-15 | Families first. Firms and other organisations later | Building for everyone at once would be hard to test and trust |
| D3 | 2026-12-15 | It is made in Germany and handles documents in German, English and Arabic | The markets the owner is aiming for |
| D4 | 2026-12-15 | Three ways to run it: own machine, hosted for many households or organisations, and an on-site device | Different customers need different levels of control |
| D5 | 2026-12-15 | Keeping documents on site is one option of three, not the centre of the brand | Owner's answer to a direct question |
| D7 | 2026-12-15 | Development starts on personal hardware: a MacBook Pro M1 Max and a PC with an RTX 2070 | Already available |
| D8 | 2026-12-15 | The name is Helo | Owner's choice |
| D20 | 2026-12-15 | Phase 1 starts now and gets a local interface to manage documents and see how Helo behaves | Owner's request. Changes D13: the test is still about reading, but no longer a script only |
| D25 | 2026-12-15 | Use the models already installed with the Unsloth app instead of downloading others | Owner's request: no duplicate models |
| D29 | 2026-12-16 | The workbench can be opened from other devices in the home network, when started with `--network` | Owner's request |
| D31 | 2026-12-16 | While testing, explanations are in English only. German and Arabic can be chosen | Owner's request: saves time. The product keeps all three languages |
| D34 | 2026-12-16 | Two explanations: brief with every reading, detailed on request | Owner's request: forms and long letters hold more than a summary shows. On request, because it takes minutes |
| D35 | 2026-12-16 | Helo stays with Qwen4 35B for now | Owner's choice: the results are good. Faster and smaller candidates are listed in [models](document-reading.md#which-model) |
| D36 | 2026-12-17 | A simple page, “My letters”, beside the test workbench: add a letter, see what to do and by when, confirm the dates | Owner's request: usable for average people, not complex. It has no accounts, reminders or database. Those stay in Phase 2 |
| D40 | 2026-12-17 | Helo is not only about deadlines. It tells people everything they really need to know from a document. Deadlines are one part of that | Owner's clarification after testing letters and an identity card |
| D41 | 2026-12-17 | Qwen4 35B is the only model Helo uses until further notice, and the default everywhere. Other models can still be chosen in the workbench to compare them | Owner's choice. May change after more testing. Sharpens D35 and replaces the first look by the built-in model. Confirmed on 18 December 2026 after a [comparison with Gemma 4 31B](evaluation.md#qwen-and-gemma-18-december-2026) |
| D45 | 2026-12-18 | Phase 2 starts now, before the Phase 1 final test. Development and testing stay on the MacBook; other computers, small models and outside services come at a later stage | Owner's decision: the results so far are good. Replaces D14 for the start of Phase 2 |
| D47 | 2026-12-18 | PostgreSQL holds households, documents, facts, deadlines, corrections and jobs, also on the Mac | Owner's answer. The database itself keeps households apart, and the hosted version can use the same. Confirms that part of D19 |
| D48 | 2026-12-18 | The family app is built with an interface framework and a build step: React with Vite (D53) | Owner's answer: many screens, and native apps later. The workbench stays plain HTML and JavaScript (D21) |
| D49 | 2026-12-18 | Reminders in the first version come through a calendar subscription only: each deadline is an event with alarms in the family's own calendar app | Owner's answer. Works offline, and the dates survive a Helo failure (R16). Email, notifications and push wait |
| D50 | 2026-12-18 | In the first version, phones reach Helo in the home Wi-Fi only, with a login and an encrypted connection | Owner's answer. Access from outside the home waits ([Q8](open-questions.md)) |
| D53 | 2026-12-18 | The family app is written in TypeScript with React, and built with Vite | Owner's answer, with the wish that Helo becomes a mature system, not a side project. React Native can carry the knowledge over to native apps later. Answers Q7 |
| D51 | 2026-12-19 | Tables change only through numbered SQL files, each applied once and never edited afterwards (`helo/db/migrations`). Helo reaches PostgreSQL with psycopg and plain SQL, without an ORM | Owner's choice, after weighing an ORM (SQLAlchemy). The household separation is written in SQL anyway. Every query stays visible and reviewable, and there is one layer less to understand. Revisit if queries grow much in the later steps |
| D57 | 2026-12-19 | Helo chooses its models by task and by the language of the document: one for reading, one for search by meaning, possibly another for Arabic. A model replaces Qwen for a language only after the workbench comparison shows it reads that language better | Owner's direction, for flexibility. Sharpens D41: until such a comparison, Qwen still reads everything. [How it fits](architecture.md#choosing-models-by-language) |
| D58 | 2026-12-19 | Helo ships no model. Each household chooses its models from the ones installed on its own computer; Qwen4 35B is the suggestion. Licences of models and model programs are not checked until Helo is sold | Owner's choice: people pick the model they like, and whoever installs a model accepts its licence. Rule 2 still holds: a model on an outside service never reads a real letter, whatever is chosen |
| D59 | 2026-12-19 | Phones reach Helo encrypted with Helo's own certificate authority, made on the computer that runs it. Each phone installs it once from a plain setup page | Owner's choice: works offline, with no domain and nothing outside (rule 11). The authority may only vouch for local names and private addresses, so a stolen key could not impersonate any website |

## Proposed

| No. | Proposal | Reason | Confirm by |
|---|---|---|---|
| D9 | Launch in Germany only, with the interface in all three languages | Languages are cheap to add, countries are not | Phase 2 |
| D10 | Different promises for German, English and Arabic documents | Deadlines matter most in German; Arabic reading is less reliable | Phase 1 |
| D11 | The first users are international and bilingual families | Strong need | After the interviews |
| D13 | Prove the reading with a script before building an app | Tests the biggest risk in four weeks | 4 January 2027 |
| D14 | The targets in [evaluation](evaluation.md#targets) decide whether Phase 2 starts. **Replaced by D45** for the start of Phase 2; see D46 | Agreeing beforehand prevents wishful judging | 4 January 2027 |
| D15 | AI extracts, ordinary code calculates deadlines | Calculations must be testable and explainable | Phase 1 |
| D16 | Real documents are read only by local models during testing | Protects the test households | 4 January 2027 |
| D17 | Helo explains but does not advise or act | Legal limits and trust | Phase 2 |
| D18 | No essential dependency on one cloud provider | Required for all three ways to run it | Phase 2 |
| D19 | Python, PostgreSQL, a web interface and replaceable model servers | See [architecture](architecture.md#proposed-tools) | Phase 2 |
| D21 | The workbench is plain HTML and JavaScript without a framework | Nothing to install or build, and Q7 stays open for the real app | Phase 2 |
| D22 | On the Mac, use Apple's text recognition, and its built-in model as a first reader. The second half is **replaced by D41** | Already there, works offline, reads German and English. Both can be replaced | End of Phase 1 |
| D23 | Code searches every letter for deadlines a second time, independent of the model | A missed deadline is the worst mistake, and it happened in the first run | Phase 2 |
| D24 | Until state holidays are supported, count only the nine nationwide ones | Can make a deadline earlier, never later | Phase 2 |
| D26 | A letter too long for a model is explained from notes on each part, and the result names the pages covered | Cutting it off hid what the last pages asked for | End of Phase 1 |
| D27 | Helo ignores text that nobody can see on the page, and warns about it | A hidden sentence moved a deadline in a test letter, and Helo showed that date as certain | Phase 2 |
| D28 | Test letters from the internet stay outside the repository. Sets that may contain real people's data are treated like real letters | Protects the people in them, and one of the sets states no licence | End of Phase 1 |
| D30 | Other devices need an access code that changes at every start. Without encryption for now | Real letters would otherwise be open to everyone in the Wi-Fi. Accounts and encryption belong to the family app | Phase 2 |
| D32 | Code finds ticks and filled-in fields and writes them into the text. The model does not judge them | AI models are unreliable at ticks, and a tick can change the meaning of a form ([research](document-reading.md)) | End of Phase 1 |
| D33 | No template for each document. Two independent readings of scans and photos, and a question where they differ | Templates break silently when a form changes ([research](document-reading.md)) | End of Phase 1 |
| D37 | Letters added on the simple page are read at once and never count in the Phase 1 test | Seeing a result first makes the answers worthless for the test, and the test should not keep a family waiting | End of Phase 1 |
| D38 | A question whose answer Helo cannot find is shown as “not found by Helo”. The model may only point to places in the letter, never write the answer | A wrong “all answered” hides a gap. Pointers cannot invent anything | End of Phase 1 |
| D39 | A tax notice (Steuerbescheid) that does not explain how to object gets an uncertain deadline, like other official decisions | The one-month period only starts with that explanation ([AO § 356](https://www.gesetze-im-internet.de/ao_1977/__356.html)). The date shown stays the earliest possible one | Legal review |
| D42 | The model picks the important points, and names the lines each one rests on. Code checks them, and the list is never called complete | Code cannot judge what matters, but it can check that a point stands in the document | End of Phase 1 |
| D43 | A notice period in a contract (Kündigungsfrist) is no deadline, unless the text says with which day or event it starts | It only says how long a contract goes on after somebody cancels. Helo had turned it into a last day to cancel that does not exist | Legal review |
| D44 | Code joins answers with their questions by position. The model never decides which answer belongs to which question | Given loose answers, the model guessed, sounded certain and was wrong ([test](document-reading.md#questions-and-answers)) | End of Phase 1 |
| D46 | Labelling and the final test of Phase 1 go on during Phase 2. Until every [target](evaluation.md#targets) is met, Helo is used only by the test household, beside its own way of handling post | Phase 2 started without proof that the reading is reliable enough. A family must not depend on an untested reader | Phase 3 |
| D52 | The original files are stored in PostgreSQL. Page pictures and copies for the reading programs are a cache on disk, made again when missing | One backup, one export and one deletion cover everything (R22, R23, R29), and the household separation covers the files too. Enough for a household's few thousand pages; a hosted version may move them to file storage | Phase 4 |
| D54 | The database keeps households apart itself: Helo connects as a role that cannot bypass row security, names the household in every transaction, links between records repeat the household, and only two narrow functions look across households | Rule 9 must hold even when the application has a bug ([how](architecture.md#how-households-are-kept-apart)) | Before outside families join |
| D55 | One worker reads letters for every household, one at a time. A lock in PostgreSQL makes sure only one runs | Only one model fits in memory. A hosted version with more machines can take more | Phase 4 |
| D56 | Everybody signs in. Only for development, and only while Helo answers this computer alone, `helo serve --as NAME` acts for one person without signing in | A developer can try the app without a password; in the home network the option is refused (R24) | Phase 3 |
| D60 | A password for each person, at least 10 characters, kept as an Argon2id hash. A device stays signed in for 90 days after its last use and a year at most. Five wrong passwords for a name, or twenty from one device, wait 15 minutes. A new password signs out every other device | Simple for a family, and a guessed password needs many weeks. Passkeys can follow once Helo has a stable address | Phase 3 |
| D61 | New photos of a letter Helo could not read well replace it: the old photos, what Helo read from them and the dates confirmed for them are deleted when the new ones are added | Two copies of one letter would show its dates twice. The person is told before adding the photos | Phase 3 |
| D62 | A letter is for one person of the household or for all of them. Filtered for one person, the overview also shows the letters for all, and people need no sign-in of their own | A letter to the household concerns everybody in it. Children and older relatives get letters without using Helo | Phase 3 |
| D63 | Helo can be added to the home screen, but keeps nothing on the phone: no offline copy of letters or pages | A lost phone must not carry a family's letters. Without a connection to Helo at home, the phone shows nothing | Phase 4 |
| D64 | A calendar event says what is due, the kind of letter or its name, and its number, and links to the letter in Helo. Never the sender or an amount. An unconfirmed date says so. For a suspicious letter it says to check the letter before acting, never "Pay" | Calendars are copied to backups and other devices that Helo does not control. An alarm must not push anybody to pay a scam | Phase 3 |
| D65 | Each calendar gets its own secret address, shown once, and Helo keeps only its fingerprint. It can show one person's letters, and stops working when removed or when its person can no longer sign in | Calendar apps cannot sign in. A lost address can be removed without changing anything else | Phase 4 |
| D66 | Exporting and deleting the whole household is for the people who manage it. The export leaves out password hashes and the fingerprints of sessions and calendar addresses. Deleting needs the household's name typed and the person's password | A child should not delete the family's letters. Secrets in an export would help only somebody who finds it | Phase 3 |
| D67 | `helo backup` saves every household with pg_dump, encrypted with a passphrase (scrypt, AES-256-GCM in sealed pieces of 1 MiB). Backups older than 30 days are deleted, never the newest. A restore goes into a new database, never over the running one | A backup holds every letter, so it must be useless without the passphrase. A cut-off or changed backup must be refused, not restored in part. A restore must not destroy what still works | Before outside families join |
| D68 | Code, not the model, finds IBANs in the text Helo read, checks their check digits, and compares them with the same sender's other letters in the household. If this letter names only accounts the others never named, Helo says so and advises asking the sender through a known number. It never calls the letter fake | A changed account is a common sign of a forged letter, and a model could invent or miss an account. A real sender can change banks too, so Helo only points it out | Phase 3 |
