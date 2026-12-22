# German letters and deadlines

What Helo needs to know about German post. For developers and reviewers.

> **Not legal advice, and not reviewed by a lawyer.** Sources were checked on 15 December 2026. Nothing here is marked *Reviewed* yet, so no rule may be shown to outside users as a confirmed deadline.

## The four dates in a letter

They are often confused, and the difference decides the deadline.

| Date | German | Where to find it |
|---|---|---|
| Printed on the letter | Datum, Bescheiddatum | Letterhead |
| Posted | Aufgabe zur Post | Rarely visible; may differ from the printed date |
| Legally deemed received | Bekanntgabe | Calculated |
| Formally served | Zustellung | Written on the envelope, usually yellow |

Ordinary letters count from actual arrival (**Zugang**), so Helo must ask. For formally served letters, [keep the envelope](https://www.caritas.de/cms/contents/caritasde/medien/dokumente/ratgeber/factsheet-dermahnbes/der_mahnbescheid.pdf): the date on it starts the deadline.

## Calculation rules

| Rule | Source |
|---|---|
| The day of the event does not count. A one-month period ends on the same day number of the next month | BGB §§ 187, [188](https://www.gesetze-im-internet.de/bgb/__188.html) |
| If that day does not exist, it ends on the last day of the month | [BGB § 188 (3)](https://www.gesetze-im-internet.de/bgb/__188.html) |
| If the end falls on a Saturday, Sunday or public holiday, it moves to the next working day | BGB § 193, [VwVfG § 31 (3)](https://www.gesetze-im-internet.de/vwvfg/__31.html) |
| A tax notice sent by post within Germany counts as received on the 4th day after posting (3rd day until the end of 2024) | [AO § 122 (2)](https://www.gesetze-im-internet.de/ao_1977/__122.html), [change in 2025](https://www.haufe.de/finance/steuern-finanzen/einspruch-gegen-steuerbescheid-fristen-beachten_190_522786.html) |

**One month is not four weeks.**

**Public holidays differ by state.** For now Helo counts only the nine that apply everywhere: Neujahr, Karfreitag, Ostermontag, 1 May, Christi Himmelfahrt, Pfingstmontag, 3 October, 25 and 26 December. Leaving out a state holiday can only make a deadline earlier. Only [3 October](https://www.gesetze-im-internet.de/einigvtr/art_2.html) is federal law; the others stand in each state's own law, for example [Bavaria's](https://www.gesetze-bayern.de/Content/Document/BayFTG-1). The list of nine comes from [a trade union overview](https://www.dgb.de/gesetzliche-feiertage-deutschland), not yet from all 16 laws.

**To be reviewed:**

- Whether the 4-day rule applies in the same way to each kind of authority, including state law.
- What happens when the 4th day is a weekend or holiday. Tax law and general administrative law appear to differ. Until this is settled, don't move that day, which gives the earlier deadline.
- The weekend rule does not apply to everything. Notice periods for ending a contract are a likely exception, so don't extend those.
- A letter that arrives later than the 4th day can start the period later. Until reviewed, use the earlier date and tell the user.

## Rules Helo applies

They live in `helo/deadlines/rules.py`. Change both together.

| Letter | Reaction | Period | Starts with | Source |
|---|---|---|---|---|
| Tax notice (Steuerbescheid) | Objection (Einspruch) | 1 month | Deemed receipt | [AO § 355](https://www.gesetze-im-internet.de/ao_1977/__355.html) |
| Official decision (Bescheid) | Objection (Widerspruch), where available | 1 month | Notification | [VwGO § 70](https://www.gesetze-im-internet.de/vwgo/__70.html) |
| Court payment order (Mahnbescheid) | Objection (Widerspruch) | 2 weeks | Service | [ZPO § 692](https://www.gesetze-im-internet.de/zpo/__692.html) |
| Enforcement order (Vollstreckungsbescheid) | Objection (Einspruch) | 2 weeks | Service | [EU e-Justice](https://e-justice.europa.eu/pdf-export/2082_de) |
| The same two orders from a **labour court** | Objection | **1 week** | Service | [ArbGG § 46a (3)](https://www.gesetze-im-internet.de/arbgg/__46a.html), [Bayernportal](https://www.bayernportal.de/dokumente/leistung/37441499635) |
| Fine notice (Bußgeldbescheid), an official decision that says so | Objection (Einspruch) | 2 weeks; an end on a weekend or holiday moves to the next working day | Service | [OWiG § 67 (1)](https://www.gesetze-im-internet.de/owig_1968/__67.html), with [§ 46 (1)](https://www.gesetze-im-internet.de/owig_1968/__46.html) and [StPO § 43](https://www.gesetze-im-internet.de/stpo/__43.html), checked 19 December 2026 |
| Insurance premium increase without better cover | Right to cancel | 1 month | Arrival | [VVG § 40](https://www.gesetze-im-internet.de/vvg_2008/__40.html) |
| Request to agree to a rent increase (Mieterhöhung) | Agree or not | End of the 2nd calendar month after arrival | Arrival | [BGB § 558b](https://www.gesetze-im-internet.de/bgb/__558b.html) |

How Helo treats open points, always towards the earlier date:

| Situation | Helo shows |
|---|---|
| Official decision, arrived before the 4th day | Counted from arrival, uncertain |
| Tax notice or official decision that does not explain how to object (Rechtsbehelfsbelehrung) | The usual one-month date, uncertain. The period may not have started, and up to one year may be possible: [AO § 356](https://www.gesetze-im-internet.de/ao_1977/__356.html), [VwGO § 58](https://www.gesetze-im-internet.de/vwgo/__58.html), [SGG § 66](https://www.gesetze-im-internet.de/sgg/__66.html), checked 17 December 2026 |
| Official decision, arrival unknown | Counted from the printed date, uncertain, and asks |
| Tax notice, arrived after the 4th day | Counted from the 4th day, uncertain |
| Court order without the date on the envelope | Counted from arrival or printed date, uncertain, and asks |
| Premium increase, or a period only the letter names, ending on a weekend | The weekend day itself, uncertain, with the next working day as the other possibility |
| Rent increase ending on a weekend | The last day of the month, not moved |
| A date the letter names | That date, never moved |
| Working days (Werktage) | Counted as calendar days, uncertain |

**The letter's own instructions come first.** Official decisions usually contain a section on how to object (**Rechtsbehelfsbelehrung**). Extract it. If it disagrees with a rule here, show the earlier date and flag the conflict.

Some decisions cannot be challenged by Widerspruch, only in court. Never assume which applies: take it from the letter, or say it is unclear.

**Being sued.** With a claim (Klage) the court asks the defendant to say within two weeks after service whether they want to defend themselves (Verteidigungsanzeige), and gives at least two more weeks for the written answer (Klageerwiderung): [ZPO § 276](https://www.gesetze-im-internet.de/zpo/__276.html), checked 22 December 2026. Helo names this “answer the court”, not “go to court”. There is no rule of Helo's own for it yet: the period is taken from the letter, and shown as uncertain where a weekend is involved.

**After a Mahnbescheid's two weeks.** An objection still counts as long as the enforcement order (Vollstreckungsbescheid) has not been issued, and a later one is treated as an Einspruch: [ZPO § 694](https://www.gesetze-im-internet.de/zpo/__694.html), checked 22 December 2026. Helo does not calculate this. It only says that a passed date does not always mean it is too late, and who can tell.

**When the office pays.** “Die Überweisung erfolgt innerhalb von 10 Werktagen” in a letter about a refund is the office's own deadline. Helo lists it with the other dates, not as something the reader must do.

**A notice period is no deadline.** “Kann mit einer Frist von zwei Wochen gekündigt werden” says how long a contract goes on after somebody cancels it ([BGB § 622](https://www.gesetze-im-internet.de/bgb/__622.html), checked 17 December 2026). Nobody has to act within two weeks of the letter. Helo lists the sentence as a notice period (Kündigungsfrist) without a date. It stays a deadline if the sentence says what the period starts with, such as “nach Zugang dieses Schreibens”, or names a last day. A day on which a contract ends is still shown.

**Valid until.** “Gültig bis”, “verfällt am” and “Date of expiry” say when a card, offer or right ends. Helo shows that date as written and does not move it. It is no period with a legal rule behind it. An identity card gets no “date of the letter”, because the first date on it is the date of birth.

## What each kind of letter normally answers

The detailed explanation looks for these answers (`helo/reading/questions.py`). The lists follow what the law says such a letter contains: [AO § 157](https://www.gesetze-im-internet.de/ao_1977/__157.html), [VwVfG §§ 37](https://www.gesetze-im-internet.de/vwvfg/__37.html) and [39](https://www.gesetze-im-internet.de/vwvfg/__39.html), [ZPO §§ 692](https://www.gesetze-im-internet.de/zpo/__692.html) and [699](https://www.gesetze-im-internet.de/zpo/__699.html), [VVG § 40](https://www.gesetze-im-internet.de/vvg_2008/__40.html), [BGB § 558a](https://www.gesetze-im-internet.de/bgb/__558a.html), [UStG § 14](https://www.gesetze-im-internet.de/ustg_1980/__14.html), for payslips [GewO § 108](https://www.gesetze-im-internet.de/gewo/__108.html) and, for the employer's certificate (Arbeitsbescheinigung), [SGB III § 312](https://www.gesetze-im-internet.de/sgb_3/__312.html). Checked 17 December 2026. A missing answer never means that Helo calls the letter invalid.

**Still to research:** renewing identity cards and residence permits in time, dismissal from work, fines (Bußgeldbescheid), residence decisions, benefits, health insurance, utility bills, service charge statements (Nebenkostenabrechnung), residents' parking and broadcasting fees.

## Contracts

Since 1 March 2022, [standard consumer contracts](https://www.beck-aktuell.de/heute-im-recht/rechtspolitik-gesetzgebung/neue-regeln-fuer-stillschweigende-vertragsverlaengerung-2022-03-02) may only renew for an indefinite time with at most one month's notice. Contracts from before that date follow the old rules, and [insurance is excluded](https://www.it-recht-kanzlei.de/information-vertragslaufzeit-kuendigungsbedingugen-dauerschuldverhaeltnisse.html). The contract's start date therefore matters.

## Worked examples

Use these as first tests. All assume nationwide public holidays only.

| Case | Calculation | Deadline |
|---|---|---|
| Tax notice posted Mon 1 Mar 2027 | Deemed received Fri 5 Mar, plus 1 month | **Mon 5 Apr 2027** |
| Official decision posted Wed 24 Feb 2027, assuming the 4-day rule applies | Deemed received Sun 28 Feb, plus 1 month is Easter Sunday 28 Mar, then Easter Monday is a holiday | **Tue 30 Mar 2027** |
| Premium increase arrived Sat 30 Jan 2027 | February has no 30th, so Sun 28 Feb, then next working day | **Mon 1 Mar 2027** |
| Mahnbescheid served Fri 5 Feb 2027 | Plus 2 weeks | **Fri 19 Feb 2027** |
| The same from a labour court | Plus 1 week | **Fri 12 Feb 2027** |
| Fine notice served Sat 6 Feb 2027 | Plus 2 weeks is Sat 20 Feb, then next working day | **Mon 22 Feb 2027** |

The third example relies on the weekend rule covering this kind of notice, which is to be reviewed. Until then Helo shows **Sun 28 Feb** as uncertain and names 1 March as the other possibility, because the earlier date comes first.

## Arabic and English documents

- Arabic documents may use Hijri dates. Keep the original and show the converted date as uncertain, because calendars can differ by a day.
- They may use Arabic-Indic digits (٠١٢٣٤٥٦٧٨٩).
- One name can have several Latin spellings. Suggest matches between people, and never merge them automatically.
- English dates are ambiguous: 03/04 can be March or April. Ask when the document does not settle it.
