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

## Proposed

| No. | Proposal | Reason | Confirm by |
|---|---|---|---|
| D9 | Launch in Germany only, with the interface in all three languages | Languages are cheap to add, countries are not | Phase 2 |
| D10 | Different promises for German, English and Arabic documents | Deadlines matter most in German; Arabic reading is less reliable | Phase 1 |
| D11 | The first users are international and bilingual families | Strong need | After the interviews |
| D13 | Prove the reading with a script before building an app | Tests the biggest risk in four weeks | 4 January 2027 |
| D14 | The targets in [evaluation](evaluation.md#targets) decide whether Phase 2 starts | Agreeing beforehand prevents wishful judging | 4 January 2027 |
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

To accept a proposal, move it to the first table with the date, and note any change.
