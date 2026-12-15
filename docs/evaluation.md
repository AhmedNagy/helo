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
4. **Judge** the explanations in the languages you speak fluently.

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

Until version 6 the explanation only used the beginning of a long letter, and an electricity reading in kWh was once shown as the amount to pay. Both are fixed in version 7. On the ten-page letter the built-in model still explained the amount to pay wrongly in German. Helo now flags that, but does not correct it. The same explanation called the new price lower although it rises, and no check catches that kind of mistake. Use Qwen for long letters.

In version 6 the built-in model failed on one German letter (s-de-03) at the first attempt and read it at the second. The row counts the second. Counting the first, it is 9 of 10, 27 of 30 and 3 of 10. One Arabic explanation by Qwen was refused because it contained Chinese words. A short letter took about 10 to 40 seconds with the built-in model and 85 with Qwen. The ten-page letter took one to four minutes with the built-in model and just under three with Qwen.

**These rows prove only that the tool works.** The samples are few, easy, written by the same author as the code, and were used to improve it. Explanations were not judged. No scored result with real letters is recorded here yet.
