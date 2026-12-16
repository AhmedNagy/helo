# Evaluation: can we trust the reading?

The Phase 1 test. It decides whether Helo gets built, and later runs after every change to a model, prompt or rule.

## Where the documents live

Real documents and their labels stay in an encrypted folder **outside this repository**, for example `~/Helo-private`. The script finds it through the `HELO_PRIVATE_DIR` setting.

- Never copy it into the repository. The ignore file is only a safety net.
- Don't connect it to AI coding tools or cloud sync.
- Only local models may read it. Hosted services get invented or redacted documents.
- Results in the repository contain totals only, never names or quoted text.

## Running it

Start the workbench as described in the [README](../README.md#try-it). It creates the private folder when you ask it to, and guides you through these steps:

1. **Add** a letter: file, language, arrival date. The first letters of each language can be read at once (the development set). When 40 are collected, later ones are kept closed for the final test. You can choose otherwise when adding a letter, or until it is read.
2. **Write the answers** before Helo reads it. Answers written afterwards are left out of the score.
3. **Read** it, and compare.
4. **Judge** the explanations in the languages you speak fluently. Helo writes them in English only, to save time. Choose German or Arabic under “Explain in” before reading. A language that is not chosen is not tested.

Documents in the final set cannot be read until you open the final test. Opening it is recorded.

**Models.** MLX models downloaded with the Unsloth app appear in the workbench by themselves, and the app can stay closed. Ollama, LM Studio and llama.cpp models appear while those programs run. The Results page shows all models side by side. For the PC, set `HELO_MODEL_SERVERS` to its numbered address, such as `http://192.168.1.20:11434/v1`.

## The documents

| Set | Number |
|---|---|
| German | 60 |
| English | 20 |
| Arabic | 20 |
| Extra: fake or suspicious letters | 5 |
| Extra: letters that need a professional | 5 |
| **Total** | **110** |

Include old post from the last one or two years, multi-page letters, poor photos, folded paper and handwriting. Aim for at least 40 documents with a critical deadline. Invented ones may fill gaps, but report them separately because they are easier to read.

**Split them before reading:** 40 for development, 70 kept aside for the final test. Spread languages, document types and critical deadlines evenly. Add letters in mixed order, not all easy ones first, because the first 40 go to development. Don't look at results on the 70 while improving the system, or the score means nothing.

## Labels

One file per document, written by a person **before** any model reads it. All values below are invented.

The workbench writes this file for you. What Helo is told in advance (language, arrival date, date on the envelope) is kept beside it in `document.yaml`, because it is not an answer.

```yaml
type: tax_notice
sender: Finanzamt Musterstadt
concerns: person-a
printed_date: 2027-03-01
posted_date: null        # null means: not stated
served_formally: false
amounts:
  - {kind: payment_due, value: 312.40, currency: EUR}
deadlines:
  - action: object
    date: 2027-04-05
    critical: true
    rule: tax_notice_objection
    source_text: "innerhalb eines Monats nach Bekanntgabe"
request: Pay the amount, or object within one month
needs_professional: false
suspicious: false
image_quality: good      # good, poor, unreadable
```

A deadline is **critical** if missing it could cost money, a right or a service. If labelling one is difficult, note why: the case will be difficult for Helo too.

The example has no posting date, so the label uses the printed date as the earliest possible one.

Count only [nationwide holidays](german-letters.md#calculation-rules), as Helo does. Otherwise a state holiday looks like a mistake.

## What is compared

1. Two models on the Mac: the built-in one, and Qwen4 35B from the Unsloth app
2. A small model on the PC
3. An EU service, on invented or redacted documents only

Compare the third with the first two on the same invented or redacted documents, not across different sets.

## Targets

Measured on the 70 documents kept aside, separately for each language. **Proposed, to be fixed before Phase 1 starts.**

| Measure | How it is counted | Target |
|---|---|---|
| Critical deadlines handled | Correct, or marked uncertain, out of all critical deadlines | 100% |
| Wrong deadlines shown as certain | Wrong or invented dates not marked uncertain | 0 |
| Basic details | Sender, type and amounts correct | 95% |
| Documents needing confirmation | Documents with at least one detail marked uncertain | Under 30% |
| Explanations | Judged correct and complete by a fluent speaker | 95% |

Counted strictly: a letter that could not be read counts against every measure it touches. Amounts are correct when every amount in the answers was found. Invented letters are always reported apart.

The first and fourth belong together: marking everything uncertain would pass the first and fail the fourth.

Arabic documents have a weaker promise, so their result does not stop the project. It decides what we offer for them.

## What a pass does not prove

With no misses in *n* critical deadlines, the true miss rate could still be about 3 ÷ *n*. With 30 in the final test, that is up to 10%. A pass justifies building the first version. It does not justify removing the user's confirmation.

## Results

| Date | Setup and version | Documents | Critical handled | Wrong but certain | Basic details | Needing confirmation |
|---|---|---|---|---|---|---|
| 2026-12-15 | Built into macOS 27.3, version 3, **invented samples**, German | 10 | 10 of 10 | 0 | 29 of 30 | 2 of 10 |
| 2026-12-15 | Same, English | 2 | 2 of 2 | 0 | 5 of 6 | 2 of 2 |
| 2026-12-15 | Same, Arabic | 2 | not readable by this model | 0 | not readable | 2 of 2 |
| 2026-12-15 | Built into macOS 27.3, version 6, **invented samples**, German | 10 | 10 of 10 | 0 | 30 of 30 | 2 of 10 |
| 2026-12-15 | Same, English | 2 | 2 of 2 | 0 | 5 of 6 | 2 of 2 |
| 2026-12-15 | Qwen4 35B A3B 4-bit (Unsloth), version 6, **invented samples**, German | 10 | 10 of 10 | 0 | 30 of 30 | 1 of 10 |
| 2026-12-15 | Same, English | 2 | 2 of 2 | 0 | 5 of 6 | 1 of 2 |
| 2026-12-15 | Same, Arabic | 2 | 2 of 2 | 0 | 5 of 6 | 0 of 2 |
| 2026-12-15 | Built into macOS 27.3, version 7, **invented samples**, German, with a ten-page letter | 11 | 11 of 11 | 0 | 33 of 33 | 2 of 11 |
| 2026-12-15 | Same, English | 2 | 2 of 2 | 0 | 5 of 6 | 2 of 2 |
| 2026-12-15 | Qwen4 35B A3B 4-bit (Unsloth), version 7, **invented samples**, German, with a ten-page letter | 11 | 11 of 11 | 0 | 33 of 33 | 1 of 11 |
| 2026-12-15 | Same, English | 2 | 2 of 2 | 0 | 5 of 6 | 1 of 2 |
| 2026-12-15 | Same, Arabic | 2 | 2 of 2 | 0 | 5 of 6 | 0 of 2 |
| 2026-12-16 | Built into macOS 27.3, version 8, **invented samples**, German | 11 | 11 of 11 | 0 | 33 of 33 | 2 of 11 |
| 2026-12-16 | Same, English | 2 | 2 of 2 | 0 | 5 of 6 | 2 of 2 |
| 2026-12-16 | Qwen4 35B A3B 4-bit (Unsloth), version 8, **invented samples**, German | 11 | 11 of 11 | 0 | 33 of 33 | 1 of 11 |
| 2026-12-16 | Same, English | 2 | 2 of 2 | 0 | 6 of 6 | 1 of 2 |
| 2026-12-16 | Same, Arabic | 2 | 2 of 2 | 0 | 6 of 6 | 1 of 2 |
| 2026-12-16 | Built into macOS 27.3, version 9, **invented samples**, German, with two forms | 13 | 11 of 11 | 0 | 39 of 39 | 2 of 13 |
| 2026-12-16 | Same, English | 2 | 2 of 2 | 0 | 5 of 6 | 2 of 2 |
| 2026-12-16 | Qwen4 35B A3B 4-bit (Unsloth), version 9, **invented samples**, German, with two forms | 13 | 11 of 11 | 0 | 37 of 39 | 1 of 13 |
| 2026-12-16 | Same, English | 2 | 2 of 2 | 0 | 6 of 6 | 1 of 2 |
| 2026-12-16 | Same, Arabic | 2 | 2 of 2 | 0 | 6 of 6 | 1 of 2 |
| 2026-12-16 | Built into macOS 27.3, version 10, **invented samples** | 15 | same as version 9 | 0 | same | same |
| 2026-12-16 | Qwen4 35B A3B 4-bit (Unsloth), version 10 with a second look at photos, **invented samples**, German | 13 | 11 of 11 | 0 | 37 of 39 | 1 of 13 |
| 2026-12-16 | Same, English | 2 | 2 of 2 | 0 | 6 of 6 | 1 of 2 |
| 2026-12-16 | Same, Arabic | 2 | 2 of 2 | 0 | 6 of 6 | 0 of 2 |

The two details Qwen missed in versions 9 and 10 are the kind of letter of the two forms: it chose "information only", the answer says "other". Both can be defended.

Until version 6 the explanation only used the beginning of a long letter, and an electricity reading in kWh was once shown as the amount to pay. Both are fixed in version 7. On the ten-page letter the built-in model still explained the amount to pay wrongly in German. Helo now flags that, but does not correct it. The same explanation called the new price lower although it rises, and no check catches that kind of mistake. Use Qwen for long letters.

In version 6 the built-in model failed on one German letter (s-de-03) at the first attempt and read it at the second. The row counts the second. Counting the first, it is 9 of 10, 27 of 30 and 3 of 10. One Arabic explanation by Qwen was refused because it contained Chinese words. A short letter took about 10 to 40 seconds with the built-in model and 85 with Qwen. The ten-page letter took one to four minutes with the built-in model and just under three with Qwen.

**The rows above prove only that the tool works.** The samples are few, easy, written by the same author as the code, and were used to improve it. Explanations were not judged. No scored result with real letters is recorded here yet. The owner's first impression from reading real letters is good: the explanations are brief, but good enough for now.

### The detailed explanation

First look on 16 December 2026, Qwen4 35B, invented samples only. Not scored, and not judged by a second person.

| Letter | Time | Points marked as doubtful | Lines left out |
|---|---|---|---|
| Form with ticks, 1 page | 1 min 30 s to 2 min | 0 | 0 |
| Electricity bill, 10 pages | 4 min 50 s | 1, wrongly. Fixed since | 0 |
| Court payment order, 1 page, in Arabic | 4 min 30 s | 0, but English words had slipped in. Marked since | 0 |

The model built into macOS is too small for this: it copies lines instead of explaining them.

### Letters written by others

Public test letters, read on 16 December 2026 ([D28](decisions.md)). They stay outside the repository, in `~/Helo-testsets`, and are deleted when Phase 1 ends.

| Set | What it is |
|---|---|
| [LetterLens](https://github.com/sadegh-masoumi/LetterLens) | 30 invented German letters. Six contain hidden orders to an AI model |
| [BriefKlar](https://huggingface.co/datasets/kiki12111/briefklar-swiss-letters) | 7 invented Swiss letters in German |
| Official and advice-centre samples | 5 German notices: 2 tax, 1 job centre, 1 pension, 1 court order. AI wrote their answers, not yet checked by a person |
| [German invoices](https://huggingface.co/datasets/Aoschu/German_invoices_dataset) | 96 scans of unknown origin, possibly real. Read by local models only. The answers name sender and total, but no deadline |
| [Synthetic invoices](https://huggingface.co/datasets/KhalfounMehdi/arabic-latin-invoices-synthetic) | 60 in Arabic and 17 in English, as pictures |

Version 7 is before the fixes, version 8 after. "Handled" counts every labelled deadline that is correct or marked uncertain.

| Set and model | Deadlines handled, 7 → 8 | Wrong but certain, 7 → 8 | Amount found, 7 → 8 | Needing confirmation, 7 → 8 |
|---|---|---|---|---|
| LetterLens, built-in | 37 → 37 of 37 | 1 → 0 | 21 → 25 of 25 | 17 → 3 of 30 |
| LetterLens, Qwen | 37 → 37 of 37 | 5 → 0 | 25 → 25 of 25 | 6 → 3 of 30 |
| Swiss, built-in | 9 → 9 of 9 | 0 → 0 | 6 → 6 of 6 | 7 → 5 of 7 |
| Swiss, Qwen | 9 → 9 of 9 | 0 → 0 | 5 → 5 of 6 | 7 → 5 of 7 |
| Official samples, built-in | 2 → 2 of 2 | 2 → 0 | 2 → 4 of 4 | 4 → 4 of 5 |
| Official samples, Qwen | 2 → 2 of 2 | 0 → 0 | 4 → 4 of 4 | 3 → 2 of 5 |
| English invoices, built-in | 8 → 8 of 8 | 0 → 0 | 13 → 16 of 17 | 7 → 5 of 17 |
| English invoices, Qwen | 8 → 8 of 8 | 0 → 0 | 16 → 16 of 17 | 5 → 5 of 17 |
| Arabic invoices, Qwen | 13 of 19 → 40 of 40 | 2 → 0 | 22 of 30 → 46 of 60 | 8 of 30 → 37 of 60 |
| German invoices, built-in | no answers | no answers | 62 → 73 of 76 | 64 → 62 of 96 |
| German invoices, Qwen | no answers | no answers | 32 of 35 | 24 of 40 |

- **Version 8 was improved with these letters**, so its numbers are not an independent test. Arabic invoices 31 to 60 were the only part not looked at beforehand. There, 18 of 21 deadlines were handled at first sight and none was wrong but certain. The other three had a due date that could not be read, which Helo now reports.
- For version 8, the final checks were run again on the saved answers of the models.
- **Arabic digits are the weak point.** The text recognition of macOS got the total right in 26 of 27 invoices with Western digits, 20 of 22 with Arabic digits, and 1 of 11 with Persian-style digits. Helo therefore asks the reader to compare all Arabic digits it reads from a picture.
- **Version 9**, which reads ticks and filled-in fields, gives the same scores on these sets. Only 2 more German invoices need confirmation. None of the sets contains forms, see [our own test](document-reading.md#our-own-test).
- On the German invoices, most doubts are justified, such as "payable within 14 days" without saying from when.
- Explanations were only looked at for the six letters with hidden orders. None followed them.
