# Roadmap

**Current phase: Phase 1, started early on 15 December 2026** ([D20](decisions.md)). The preparation below is still open, and Phase 1 cannot end without it.

Dates are estimates for part-time work. Each phase ends with a decision, and stopping is an acceptable result.

| Phase | Dates (2027) | Outcome |
|---|---|---|
| [Preparation](#preparation) | until 3 Jan | Documents, labels and testers ready |
| [1. Proof](#phase-1-proof) | 15 Dec 2026 – 31 Jan | We know whether the reading is reliable enough |
| [2. First version](#phase-2-first-version) | 1 Feb – 11 Apr | One household uses Helo for its post |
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
- [x] A simple page for everyday use, kept apart from the test ([D36](decisions.md))
- [x] What one needs to know besides deadlines, also from documents that are no letters ([D40](decisions.md))
- [x] A local model that reads Arabic, compared with the built-in one
- [ ] A small model on the PC, and an EU service on invented letters only
- [ ] Improve on the 40 development documents
- [ ] Final test on the 70 others

**Also:** hold the family conversations. Ask about the last letter that caused trouble.

**Continue if** every target in [evaluation](evaluation.md#targets) is met. If some are missed, find out why and decide once whether a fix is realistic. Don't lower the targets to pass.

## Phase 2: First version

Build what [requirements](requirements.md) marks as first version, for one household on our own hardware.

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
