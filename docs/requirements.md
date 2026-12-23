# Requirements for the first version

What Phase 2 must deliver. Phase 1 needs none of this except the extraction described in [evaluation](evaluation.md).

Refer to requirements by their number in commits and tests. Don't reuse numbers; mark dropped ones as dropped.

## Adding documents

- **R1** The user can photograph a document on a phone, upload a PDF or image, or forward an email with attachments. In the family app since 19 December 2026, an email saved as a file (.eml) can be added: its attachments become the letter ([D69](decisions.md)).
- **R2** Several photos can be combined into one document, in order. In the family app the pages can be moved before sending (since 19 December 2026).
- **R3** The original file is kept unchanged. In the family app the database gives Helo no right to change it (since 18 December 2026).
- **R4** If an image is too poor to read, Helo says so and asks for a new one. In the family app it names the page and offers to take new photos, which then replace the poor ones ([D61](decisions.md), since 19 December 2026).
- **R5** Helo asks when the letter arrived, and for the envelope if it was formally served.

Email forwarding needs a reachable mail address. It may start as "upload the email file" while Helo runs at home.

## Understanding

- **R6** Helo shows the sender, the type of document, what it asks for, amounts, dates, and who in the household it concerns. In the family app a letter can be marked as being for one person, and the overview can show one person's letters ([D62](decisions.md), since 19 December 2026).
- **R34** It says what the reader really needs to know, also when there is no deadline: what to do or stop doing, dangers, money, changes, what is granted or refused, conditions, and until when something is valid. Each point can be shown in the document. The list is never presented as complete. Owner's request of 17 December 2026, in the workbench and on the simple page since the same day.
- **R35** It also accepts documents that are no letters, such as identity cards, permits, certificates and payslips. If a document is valid until a date, Helo shows that date as such, not as something to do.
- **R7** It explains this in the user's chosen language, keeping important German terms beside the translation.
- **R8** Every date, amount and request links to the place in the document it came from.
- **R9** Uncertain details are marked as uncertain, not presented as fact.
- **R10** Suspicious signs are pointed out, such as an unknown sender or bank details that differ from earlier letters. Helo does not declare a letter genuine or fake. In the family app since 19 December 2026, code compares the IBANs in a letter with those in the same sender's other letters, and points out an account they never named ([D68](decisions.md)).
- **R11** Court papers, evictions, residence decisions and similar letters show a "get help from a person" message.
- **R30** The user can choose between a brief and a deep explanation. The deep one goes through the whole document: what is happening, each question of a form with its answer, all payments, periods and people. What could not be read is listed, so that nothing is left out silently. Owner's request of 16 December 2026, for long forms. In the workbench since the same day.
- **R38** Every answer in a form is explained together with its question. A wrong or swapped answer is worse than a missing one, so an answer Helo cannot read or assign is shown as such. Owner's request of 17 December 2026.
- **R39** A letter added twice in different files, such as once as a PDF and once as a photo, is pointed out, so one deadline does not appear twice. Helo deletes nothing itself. In the family app since 20 December 2026 ([D72](decisions.md)).
- **R31** The detailed explanation shows what such a letter normally answers, and which of these answers Helo did not find. A missing answer is described as "not found by Helo", never as a mistake in the letter. In the workbench since 17 December 2026.

## Deadlines and reminders

- **R12** Deadlines are calculated by code using [documented rules](german-letters.md), and the calculation is shown.
- **R13** The user confirms every critical deadline. Until then it is shown as unconfirmed, but reminders are still sent. Since 22 December 2026 the yellow sign stands only on dates Helo is not certain about; other unconfirmed dates say so in quiet words ([D79](decisions.md)).
- **R14** If two dates are possible, the earlier one is used and the reason is shown.
- **R15** Reminders come well before the deadline and again shortly before it, until the user marks it done. In the first version they are alarms in the family's calendar ([D49](decisions.md)); a deadline marked done leaves the calendar. In the family app since 19 December 2026: a week before and the day before at 9:00, for appointments the day before and on the day, for end dates a month and a week before.
- **R16** Deadlines can be added to the family's own calendar, so that they survive a Helo failure. Each person subscribes their calendar app to a secret address from the settings ([D65](decisions.md)).
- **R36** Dates more than four months away stay reachable but do not stand among the next things to do. A card that is valid for years must not bury next month's bill.
- **R17** If a reminder cannot be sent, someone is alerted. It must not fail silently. With calendar reminders: Helo shows when each calendar last fetched its dates, and warns on its overview if that was more than two days ago. Done in the family app on 19 December 2026.

## Finding and asking

- **R18** The user can search documents by text, sender, type and date. In the family app since 19 December 2026: every word must stand in a page, the letter's name or its sender, also as part of a word, in all three languages; filters for kind and date. Since 20 December 2026, a search of two words or more also shows letters close in meaning, in any of the three languages, with the passage that matched ([D73](decisions.md)).
- **R19** The user can ask questions about their documents. Answers cite the documents used, or say that nothing was found. In the family app since 20 December 2026, the first questions are answered by code without a model ([D71](decisions.md)): how much the open letters ask for, in all or this or next month, for everybody or one person, with each amount's letter, page and words; and who writes to the household, with their letters. Since 20 December 2026 also in a person's own words ([D75](decisions.md)): every sentence of an answer names the passages of the letters it rests on, money and dates due are answered by code, and an answer with nothing found says what Helo found in the letters it has.
- **R37** If a letter asks for something without naming a date, it still stands among the next things to do. Every other document shows its most important point in the list of letters.
- **R20** Overviews say what they are based on, for example "based on the 12 letters Helo has read", and never that nothing is due. They count only letters Helo has read, and say how many are missing.
- **R40** No open letter is left out of the overview silently. Letters that are not read, could not be read, or are suspicious and name no date are listed to be looked at in person. A date that passed in the last 60 days stays in sight until the letter is marked done. If the letters cannot be loaded, Helo says so and offers to try again. In the family app since 22 December 2026 ([D79](decisions.md)).

## Control

- **R21** The user can correct any detail. Corrections are stored with the original value. In the family app every change is kept with the value before it, and that history cannot be changed (since 18 December 2026).
- **R22** The user can export everything: original files plus data in an open format. In the family app since 19 December 2026: one ZIP file with the originals unchanged and the data as JSON, for the person who manages the household ([D66](decisions.md)).
- **R23** The user can delete a document or the whole household, including derived data. Backups expire within a stated time. In the family app the household is deleted by the person who manages it, after typing its name and their password. Backups are deleted after 30 days unless chosen otherwise ([D67](decisions.md)).
- **R24** Access requires a login. Data of one household is never visible to another. In the family app since 19 December 2026: each person signs in with a password, and sees and signs out their devices in the settings ([D60](decisions.md)). Since 23 December 2026 the first person is set up in the browser, on Helo's own computer only, and whoever manages the household decides in the settings who else can sign in ([D82](decisions.md)).

## Quality

- **R32** An average person can add a letter and find what matters and the next date without explanation: one task for each screen, the action and date first, then what else one needs to know, everyday words, large buttons. No model names, scores or test words. Owner's request of 17 December 2026. Choosing a model ([D58](decisions.md)) happens in the settings only, where models are named. Since 21 December 2026 each screen of the family app has one job, and what can wait is folded behind a line that says how much it holds ([D77](decisions.md)).
- **R33** A question whose answer changes a date has no answer chosen beforehand. A wrong “today” as arrival date would make a deadline too late.
- **R25** The interface works in German, English and Arabic, including right-to-left layout. Since 19 December 2026 also the messages when something is refused, such as a wrong password or a file that is too large: the server sends a code, and a test checks that each has words in all three languages.
- **R26** It is usable on a phone browser. The family app can be added to the home screen like an app, and shows how far an upload has got.
- **R27** Text has sufficient contrast and works with screen readers. Checked on 19 December 2026 on the overview, a letter, adding a letter and the settings, in light and dark: every text meets WCAG AA contrast, every control has a name, every picture a description. Checked again on 21 December 2026 after the interface was drawn anew, on eight screens, with everything unfolded, in light and dark and down to a width of 320 pixels: contrast, names, sizes to tap, and no scrolling sideways. Not yet tried with VoiceOver.
- **R28** Processing happens in the background. The user can leave and come back. In the family app the queue is in the database, so waiting letters survive a restart (since 18 December 2026).
- **R29** Backup and restore has been tested, not only configured. Since 19 December 2026: `helo backup --check FILE` restores a backup into a throwaway database and compares it with what was saved; a test does the same on every run.

## Not in the first version

Native apps, letter drafting, sending anything on the user's behalf, inbox connections, bank or portal links, payments and billing, detailed family roles, anything for firms, device management, installers.
