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
| Insurance premium increase without better cover | Right to cancel | 1 month | Arrival | [VVG § 40](https://www.gesetze-im-internet.de/vvg_2008/__40.html) |
| Request to agree to a rent increase (Mieterhöhung) | Agree or not | End of the 2nd calendar month after arrival | Arrival | [BGB § 558b](https://www.gesetze-im-internet.de/bgb/__558b.html) |

How Helo treats open points, always towards the earlier date:

| Situation | Helo shows |
|---|---|
| Official decision, arrived before the 4th day | Counted from arrival, uncertain |
| Official decision, arrival unknown | Counted from the printed date, uncertain, and asks |
| Tax notice, arrived after the 4th day | Counted from the 4th day, uncertain |
| Court order without the date on the envelope | Counted from arrival or printed date, uncertain, and asks |
| Premium increase, or a period only the letter names, ending on a weekend | The weekend day itself, uncertain, with the next working day as the other possibility |
| Rent increase ending on a weekend | The last day of the month, not moved |
| A date the letter names | That date, never moved |
| Working days (Werktage) | Counted as calendar days, uncertain |

**The letter's own instructions come first.** Official decisions usually contain a section on how to object (**Rechtsbehelfsbelehrung**). Extract it. If it disagrees with a rule here, show the earlier date and flag the conflict.

Some decisions cannot be challenged by Widerspruch, only in court. Never assume which applies: take it from the letter, or say it is unclear.

**Still to research:** dismissal from work, fines (Bußgeldbescheid), residence decisions, benefits, health insurance, utility bills, service charge statements (Nebenkostenabrechnung), residents' parking and broadcasting fees.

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

The third example relies on the weekend rule covering this kind of notice, which is to be reviewed. Until then Helo shows **Sun 28 Feb** as uncertain and names 1 March as the other possibility, because the earlier date comes first.

## Arabic and English documents

- Arabic documents may use Hijri dates. Keep the original and show the converted date as uncertain, because calendars can differ by a day.
- They may use Arabic-Indic digits (٠١٢٣٤٥٦٧٨٩).
- One name can have several Latin spellings. Suggest matches between people, and never merge them automatically.
- English dates are ambiguous: 03/04 can be March or April. Ask when the document does not settle it.
