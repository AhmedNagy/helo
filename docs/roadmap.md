# Roadmap

**Current phase: Phase 2, started early on 18 December 2026** ([D45](decisions.md)), before the Phase 1 final test. Labelling and the final test go on alongside ([D46](decisions.md), proposed).

Dates are estimates for part-time work. Each phase ends with a decision, and stopping is an acceptable result.

| Phase | Dates (2027) | Outcome |
|---|---|---|
| [Preparation](#preparation) | until 3 Jan | Documents, labels and testers ready |
| [1. Proof](#phase-1-proof) | 15 Dec 2026 – 31 Jan | We know whether the reading is reliable enough |
| [2. First version](#phase-2-first-version) | 18 Dec 2026 – 11 Apr | One household uses Helo for its post |
| [3. Real use](#phase-3-real-use) | 12 Apr – 23 May | Two testers rely on it |
| [4. First outsiders](#phase-4-first-outside-families) | 24 May – 4 Jul | 3–5 other families use it |

## Preparation

- [ ] Collect the 110 test documents described in [evaluation](evaluation.md#the-documents)
- [ ] Write the correct answers for each one
- [ ] Find a second tester who struggles with German letters
- [ ] Arrange five conversations with international families

Labelling 110 documents may take 15–25 hours. Start Phase 1 later rather than with poor labels.

## Phase 1: Proof

Build a tool that reads documents and is scored against the known answers. It has a local interface, the *workbench*, to manage the test documents and see how Helo behaves ([D20](decisions.md)). It is not the app: no database, no login, no reminders.

- [x] Read PDFs and photos, extract and check facts, calculate deadlines, explain
- [x] Score against answers, and keep the final test documents unread until the end
- [x] Workbench, and invented samples in three languages
- [ ] Confirm the [targets](evaluation.md#targets)
- [x] A simple page for everyday use, kept apart from the test ([D36](decisions.md)). The family app replaced it on 21 December 2026 ([D76](decisions.md))
- [x] What one needs to know besides deadlines, also from documents that are no letters ([D40](decisions.md))
- [x] A local model that reads Arabic, compared with the built-in one
- [x] The PC: not with a small model, but with the same one as the Mac, since 25 December 2026 ([D86](decisions.md))
- [ ] An EU service on invented letters only. Moved to a later stage ([D45](decisions.md))
- [ ] Improve on the 40 development documents
- [ ] Final test on the 70 others

**Also:** hold the family conversations. Ask about the last letter that caused trouble.

**Continue if** every target in [evaluation](evaluation.md#targets) is met. If some are missed, find out why and decide once whether a fix is realistic. Don't lower the targets to pass.

## Phase 2: First version

Build what [requirements](requirements.md) marks as first version, for one household on our own hardware: the Mac ([D45](decisions.md)) or the PC ([D86](decisions.md)).

Planned on 18 December 2026, in this order. Each step ends with something the household can use, and the workbench stays as the test tool.

- [x] **Foundation.** PostgreSQL with households, people, users, documents, files, readings, facts, deadlines, answers, changes, jobs and an access log. Every row carries its household, and the database refuses rows of another household ([D47](decisions.md), [D54](decisions.md), rule 9). Reading jobs live in the database. Done on 18 December 2026; the letters of “My letters” move over when the owner runs `helo import-letters`
- [x] **Login and encryption** in the home Wi-Fi: accounts per person, an encrypted connection the phones trust, no access code any more ([D50](decisions.md), R24). Done on 19 December 2026 with Helo's own certificate ([D59](decisions.md)): `helo serve --network`
- [ ] **The family app** in React with Vite ([D53](decisions.md)): add a letter by photo or PDF, several photos as one letter, arrival and envelope dates (R1–R5); the letter with its sources, brief and detailed (R6–R11, R30, R34, R35, R38); confirm and correct (R13, R21); the overview of what is next (R20, R36, R37); German, English and Arabic with right-to-left (R25); phone and screen readers (R26, R27); work in the background (R28). Since 19 December 2026: adding letters from the phone camera with the pages in order and the upload's progress, new photos for a poor one, people of the household and who a letter is for, correcting a letter's details with their history, and adding Helo to the home screen. Drawn anew on 21 December 2026, with one job for each screen ([D77](decisions.md)). Since 22 December 2026 no open letter and no recently passed date is missing from “To do” (R40, [D79](decisions.md)). A livelier and lighter look the same day ([D81](decisions.md)). Since 23 December 2026 a new Helo is set up in the browser, and the family's sign-ins are looked after in the settings ([D82](decisions.md)). Open: testing on real phones and with a screen reader
- [x] **Calendar reminders**: a subscription with an event and alarms per deadline, and a warning when a calendar stopped fetching (R15–R17, [D49](decisions.md)). Done on 19 December 2026 ([D64](decisions.md), [D65](decisions.md)); not yet tried on a real phone
- [x] **Search, export, delete, backup.** R18, R22, R23, and a tested restore (R29). Export, deleting the household, and encrypted backups with a tested restore done on 19 December 2026; search the same day
- [ ] **Questions about the letters** (R19, [Q17](open-questions.md)) and forwarding emails (R1) come last, if time allows. Emails saved as a file can be added since 19 December 2026. Since 20 December 2026, questions answered by code: how much the open letters ask for, and who writes ([D71](decisions.md)); letters added twice in different files are pointed out ([D72](decisions.md)). Search by meaning since 20 December 2026 ([D73](decisions.md)), and questions in a person's own words ([D75](decisions.md)). Open: forwarding to an address, which needs mail from outside the home (D50)

Next: try everything on real phones and with VoiceOver, and collect real questions of the household to measure the answers ([Q17](open-questions.md)).

**Continue if** the trilingual tester uses it for all new post, and no critical deadline passed without a warning.

## Phase 3: Real use

Both testers use Helo. Fix what fails and add nothing large.

Prepare for outside families: legal review, privacy documents, EU hosting, backup and restore test.

**Continue if** the second tester keeps using it without being reminded.

## Phase 4: First outside families

Move to a hosted server in the EU and invite 3–5 families.

**Must be done before the first family joins:** every item in [before outside families join](privacy-and-legal.md#before-outside-families-join).

**Then decide** how Helo goes on.

## Later, not scheduled

Letter drafting, inbox and portal connections, native apps, advanced family roles, partner accounts, the on-site device, the downloadable version, features for firms.
