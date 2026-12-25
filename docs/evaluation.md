# Evaluation: can we trust the reading?

The Phase 1 test. It decides whether Helo gets built, and later runs after every change to a model, prompt or rule.

## Where the documents live

Real documents and their labels stay in an encrypted folder **outside this repository**, for example `~/Helo-private`. The script finds it through the `HELO_PRIVATE_DIR` setting.

- Never copy it into the repository. The ignore file is only a safety net.
- Don't connect it to AI coding tools or cloud sync.
- Only local models may read it. Hosted services get invented or redacted documents.
- Results in the repository contain totals only, never names or quoted text.

The **invented samples** named below are 20 letters written for this test, with their answers. Since 23 December 2026 they are kept out of the public repository too ([D84](decisions.md)), so the results on them cannot be repeated from it alone.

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

### Writing them quickly

Since 18 December 2026 the workbench helps, without letting a model near the answers:

- **Add many letters at once.** In “Add document”, drop several files and tick “Each file is a separate letter”. Each gets its file name as title and the set Helo suggests at that moment, so the split into 40 and 70 stays as described above. Arrival dates go into the answers form.
- **Click instead of typing.** Click a field of the answers, then a line of the letter. The line is copied, or the date or amount in it. If a line holds several, you choose; a date that could be read two ways is never taken by itself. Below the field you see which line it came from. For photos, compare the numbers with the picture: they come from text recognition, which can misread digits.
- **Count days.** Each deadline has “Count days”: from a day, plus days, weeks or months, with the weekday and whether it is a weekend or nationwide holiday. It never decides where a period starts or which rule applies.
- **Save and open the next letter** without answers, until none is left.

Only code reads the letter for this (the text in the file, or Apple's text recognition), never a model, so the answers stay independent of what Helo's model understands.

## What is compared

1. Qwen4 35B on the Mac, the model Helo uses ([D41](decisions.md)). The model built into macOS was compared with it until version 11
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
| 2026-12-17 | Both models, version 11, **invented samples** | 17 | same as version 10 | 0 | same | same |
| 2026-12-17 | Qwen4 35B A3B 4-bit (Unsloth), version 12, **invented samples**, German, with an identity card and a recall | 15 | 11 of 11 | 0 | 45 of 45 | 1 of 15 |
| 2026-12-17 | Same, English | 2 | 2 of 2 | 0 | 6 of 6 | 1 of 2 |
| 2026-12-17 | Same, Arabic | 2 | 2 of 2 | 0 | 6 of 6 | 0 of 2 |
| 2026-12-17 | Qwen4 35B A3B 4-bit (Unsloth), version 13, **invented samples**, German, with a form whose answers are stored apart | 16 | 11 of 11 | 0 | 48 of 48 | 1 of 16 |
| 2026-12-17 | Same, English | 2 | 2 of 2 | 0 | 6 of 6 | 1 of 2 |
| 2026-12-17 | Same, Arabic | 2 | 2 of 2 | 0 | 6 of 6 | 1 of 2 |
| 2026-12-18 | Qwen4 35B A3B 4-bit (Unsloth), version 14, **invented samples** | 20 | same as version 13 | 0 | same | same |
| 2026-12-19 | Qwen4 35B A3B 4-bit (Unsloth), version 15, **invented samples** | 20 | same as version 14 | 0 | same | same |
| 2026-12-21 | Qwen4 35B "Compact-v3" in Strata 0.2.37, version 15, **invented samples**, as a trial | 20 | 15 of 15 | 0 | 58 of 60 | 3 of 20 |
| 2026-12-22 | Qwen4 35B UD-IQ4_XS in Strata 0.2.37, version 15, **invented samples**, the usual model from now on | 20 | 15 of 15 | 0 | 60 of 60 | 2 of 20 |
| 2026-12-22 | Same, version 16 (being sued, and rights that are no requests) | 20 | 15 of 15 | 0 | 60 of 60 | 2 of 20 |
| 2026-12-25 | Same, version 16, [on a PC](#on-a-pc-with-an-nvidia-card-25-december-2026) with an RTX 2070 | 20 | 14 of 15 | 0 | 57 of 60 | 4 of 20 |
| 2026-12-25 | Same PC, version 17 (Arabic pages copied by the model) | 20 | 15 of 15 | 0 | 60 of 60 | 4 of 20 |

The two details Qwen missed in versions 9 to 11 are the kind of letter of the two forms: it chose "information only", the answer says "other". Both can be defended. Version 12 has a kind of its own for certificates, and the answers of the two forms were changed to it. So two of the 45 come from a better question, not from better reading. From version 12 on, only Qwen is measured ([D41](decisions.md)).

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

**Answers of forms** (version 13, 17 December 2026): explained wrongly or not at all if a file keeps them apart from their questions. Fixed, with the numbers in [reading documents](document-reading.md#questions-and-answers).

### What one needs to know besides deadlines

Measured on 17 December 2026 with Qwen4 35B ([D40](decisions.md)). The documents are invented, and what matters in each was written down before Helo read it. None is a typical deadline letter: identity card, residence permit, payslip, employment contract, recall, data theft, refused insurance claim, pension information and others. They stay outside the repository.

| Set | Version 11, short text | Version 12, short text | Version 12, with the important points |
|---|---|---|---|
| 12 documents that guided the work | 28 of 41 | 32 of 41 | 41 of 41 |
| 8 documents read afterwards, for the first time | not read | 23 of 28 | 28 of 28 |

- Two of the 41 were only counted after Helo began to write German dates the English way.
- Version 11 told the owner of a dangerous toaster about the fire, but not to stop using it, and added that it had found no request. It showed the expiry date of an identity card as “Answer or send something”, and made a last day to cancel out of the notice period in a contract. All three are fixed and tested.
- The same author wrote the documents and the answers. This shows that the approach works, not how well it works with real post.
- The words are counted, not the meaning. In one letter the short text said that the reader is asked to stop keeping damaged items, while the letter only allows it. No check catches this. For a contract it said that the reader is asked to sign, which the contract does not say. Helo now marks a request if it found no sentence in the document that asks for something. Among 70 earlier readings that would have marked four: two invented requests and two harmless ones.
- The points make a short letter about 15 seconds slower: 45 seconds to a minute and a half.
- The checks for deadlines were run again on the saved answers for all older sets, with no change.

### Qwen and Gemma, 18 December 2026

The owner added Gemma 4 31B to compare it with Qwen. Both read the same documents with the same version of Helo (13), one model after the other.

**The 8-bit Gemma the owner downloaded (34 GB) cannot run on this Mac.** It loads, and every answer then fails for lack of memory. Gemma uses all its weights for every word, while Unsloth keeps part of Qwen on disk. A 4-bit copy (19 GB) was made from the same files on this Mac and tested instead. Qwen is also mostly 4-bit.

| | Qwen4 35B, 4-bit | Gemma 4 31B, 4-bit copy |
|---|---|---|
| Documents not read at all | **0 of 142** | 3 of 142: one invented letter and two official samples of 4 and 9 pages |
| Labelled deadlines handled | 101 of 101 | 100 of 101 (the failed letter) |
| Wrong deadlines shown as certain | 0 | 0 |
| Basic details | **382 of 426** | 366 of 426 |
| Documents needing confirmation | **39 of 142** | 44 of 142 |
| Answers on 12 forms, detailed explanation | all right, no false warning | all right, 2 false warnings |
| Usual time for a letter | 34 s | 37 s |

- The scoring counted some dates as wrong but certain for both models: 4 for Qwen, 5 for Gemma. All are correct dates that the answers do not list, such as the expiry date of an identity card, an appointment, and an objection period that Helo's code calculated by the documented rule. None is a reading error.
- Where Gemma was better: 9 of 14 due dates on Arabic invoices certain against 6, fewer immigration letters needing confirmation, and less outside knowledge added to explanations of forms. Where it was worse: twelve of the 30 LetterLens letters needed confirmation against three, and it added German words to an English explanation.
- German and Arabic explanations of five letters, judged by reading, not by a native speaker: both are usable. Qwen gives more detail, Gemma is shorter. Each made one mistake of its own: Qwen called the reader's mother the addressee once in Arabic, and Gemma left an amount out of a German summary, which Helo flagged.
- Helo's instructions were developed with Qwen. That favours Qwen, most of all in the three failures, where Gemma's answer did not keep the required structure.
- Decision: Qwen stays ([D41](decisions.md)). The owner confirmed it on 18 December 2026.
- **Why Qwen asks for confirmation.** Its doubts in the three sets with the most were checked one by one: 8 of 18 immigration and tax letters, 7 of 12 Swiss and official letters, 11 of 20 Arabic invoices. All are justified. The letter gives no date of its own, or says a permit ends "when its validity runs out" without the date. The letter and the law give different objection dates. The model missed an appointment that Helo's own search found. Or text recognition misread Arabic digits, and the second look at the picture disagreed, for example 4,237 instead of 6,247. One doubt could have been avoided: a PDF stored the date of the letter at the end of a sentence ([not solved](document-reading.md#not-solved)). So the rate of 39 in 142 mostly shows what the documents do not say. It is not a weakness of the model to fix.

### Letters written by others

Public test letters, read on 16 December 2026 ([D28](decisions.md)). They stay outside the repository and are deleted when Phase 1 ends.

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
- **Version 11** gives the same scores on these sets.
- On the German invoices, most doubts are justified, such as "payable within 14 days" without saying from when.
- Explanations were only looked at for the six letters with hidden orders. None followed them.

### Fresh letters, 17 December 2026

Letters that Helo had never seen, version 11. The answers of the first two sets come from their authors. They also stay outside the repository.

| Set | What it is |
|---|---|
| [Navigator](https://github.com/Haroonali7816/bureaucracy-navigator) | 16 invented letters from an immigration office, a tax office, a health insurer and a university, as pictures |
| Official sample notices | 2: a benefit notice from [Ingolstadt](https://www.ingolstadt.de/Rathaus/Aktuelles/Meldungs-Archiv/Musterbescheid-und-Musterberechnungsbogen.php?object=tx,2789.5.1&ModID=7&FID=3052.13266.1&NavID=2789.737.1&La=1) and a withdrawn licence from [Bremen](https://www.verwaltungsschule.bremen.de/sixcms/media.php/13/Bescheid2.pdf). AI counted their deadlines from the law, not yet checked by a person |
| Photos | The 30 LetterLens letters as simulated phone photos, once good and once poor (turned, blurred, dark) |
| [Handwritten forms](https://huggingface.co/datasets/hyperbots-inc/synthetic-handwritten-forms) | 100 invented English forms. [Results for the ticks](document-reading.md#ticks-made-by-hand) |

| Set and model | Deadlines handled | Wrong but certain | Sender right | Needing confirmation | Time for a letter |
|---|---|---|---|---|---|
| Navigator, built-in | 11 of 11 | 0 | 16 of 16 | 3 of 16 | 8 s |
| Navigator, Qwen | 11 of 11 | 0 | 16 of 16 | 4 of 16 | 34 s, facts only |
| Sample notices, both | 2 of 2 | 0 | 2 of 2 | 2 of 2 | 38 to 78 s |
| Good photos, built-in, facts only | 37 of 37 | 0 | 30 of 30 | 3 of 30 | 11 s |
| Poor photos, built-in, facts only | 37 of 37 | 0 | 30 of 30 | 5 of 30 | 10 s |
| 24 handwritten forms, Qwen, facts only | none labelled | 0 ticks | not labelled | 15 of 24 | 40 s |

- **Read with care.** Version 10 read the Navigator letters first. It handled the same deadlines but showed one uncertain date as certain: the objection to a tax notice that never mentions an objection. Version 11 corrects that, so this set is no longer fresh.
- The scoring counts two more dates as wrong, because the answers do not list them: an objection period that the letter names, and an appointment named in a letter about something else. Both are correct.
- The photos are simulated from letters that were used for improving Helo. They show that bad pictures do little harm, not that Helo reads new letters well.
- Of 24 ticks on the handwritten forms, 23 were read right and certain. One was lost without notice. Since then, a tick without readable words is reported.
- **A reading can fail in ways these tables do not show.** Trying the simple page by hand uncovered that opening a letter while it was being read could lose a line. A test now covers it. Letters that were read for the first time while open on the screen, before 17 December 2026, should be read again.

### Sample notices from authorities, 19 December 2026

49 documents downloaded that day and read by Qwen, version 14. They stay outside the repository and are deleted with the other test sets. All are published samples with invented people:

| Set | What it is |
|---|---|
| German, 20 | Sample notices (Musterbescheide) of tax offices, cities and job centres: income and property tax, housing benefit, citizen's income, a fine, municipal fees, utility costs, a pension statement. Some have placeholder dates such as TT.MM.2015, one lacks the page on how to object, and five are explanation sheets or templates, not letters |
| English, 17 | Sample notices of the US tax office (IRS): balance due, reminders, changes to a return, refunds, final notices before a levy |
| Arabic, 12 | Arabic notices of US cities: water shut-offs, a speed camera fine, a debt collector, utility help, a public hearing. Most leave date fields blank |

**The answers were written by an AI assistant from the documents, and no person has checked them.** Some were corrected after seeing Helo's reading, so those are not independent: one sender, one appeal period the letter names, and the type and sender of the US notices. In Helo, `tax_notice` means a German Steuerbescheid with its German objection rule, which must not apply to a US letter.

Version 15 is today's checks run on the same model answers.

| Language | Critical deadlines handled, 14 → 15 | Wrong but certain, 14 → 15 | Basic details | Needing confirmation, 14 → 15 | Median time |
|---|---|---|---|---|---|
| German | 7 of 7 → 7 of 7, certain 2 → 5 | 2 → 0 | 47 of 60 | 15 → 17 of 20 | 2 min |
| English | 16 of 16 | 2 → 0 | 43 → 47 of 51 | 17 → 17 of 17 | 2½ min |
| Arabic | 1 of 1 | 0 → 0 | 28 of 36 | 11 → 11 of 12 | 1½ min |

- **Four wrong dates shown as certain were found and fixed** ([how](document-reading.md#solved-on-19-december-2026)): a reference day taken as the letter's date, a period counted from the arrival although the letter counts from its own date, and a period of a later letter. One fault stopped a whole reading. Replayed on 270 test letters, only the letters they were found in change.
- **Too many letters ask for confirmation.** Mostly with reason: placeholder dates, a missing page, a state holiday Helo does not know, Arabic notices without a sender. The US notices list many periods in general paragraphs, which Helo's second search finds and the model did not report. The target of fewer than 30% is far off for documents like these.
- **Basic details** miss mostly on the type. Version 15 recognises the US tax office's reminders; Arabic notices still come out as "other".

### Search by meaning, 20 December 2026

bge-m3 at version 5617a9f ([D73](decisions.md)) on the 20 invented letters of the Demo household: 43 passages, made in 8 seconds. 18 questions written for this test by an AI assistant, which knew the letters: 16 in English, German or Arabic that one or more letters answer, and 2 that none answers. **The questions are invented and few, so this shows the rule works, not how well Helo finds real letters.** Q17 asks for 20–30 real questions of the household.

| | Result |
|---|---|
| Right letter shown | 16 of 16 |
| Right letter first | 14 of 16 |
| Letters shown for a question none answers | 0 of 2 questions |
| Letters shown per question | 1.8 on average, at most 5 |

- **The rule:** letters within 0.05 of the closest one, and none below 0.45. Without it, every question listed half the household, because a model places every letter somewhere. Unrelated questions stayed below 0.40.
- **Questions across languages work:** English questions find German letters, and both Arabic questions find their letter first.
- **Weakest:** "gift cards payment" shows five letters, and "the plumber's bill" puts the electricity bill first.

### Text recognition, 20 December 2026

Apple's text recognition and PaddleOCR ([D74](decisions.md)) on the 20 invented samples: the photos as they are, the PDFs turned into pictures at 300 dpi as if scanned. Compared with the text each sample was made from: the share of its words found, and of its words with a digit (dates, amounts, numbers), each counted once. On this Mac, PaddleOCR on the processor.

| Samples | Apple: words, numbers | PaddleOCR: words, numbers | Seconds per letter, Apple / PaddleOCR |
|---|---|---|---|
| German scans, 11 | 99.8%, 100% | 100%, 100% | 1.3 / 8.3 |
| German photos, 5 | 98.7%, 96.7% | 96.7%, 90.2% | 0.6 / 3.7 |
| English scans, 2 | 100%, 100% | 100%, 100% | 0.6 / 3.3 |
| Arabic scan, 1 | 100%, 100% | 83.6%, 14.3% | 0.4 / 8.2 |
| Arabic photo, 1 | 96.0%, 75.0% | 54.0%, 25.0% | 0.4 / 7.7 |

- **German and English scans are equal.** PaddleOCR found every word of the long electricity bill, Apple's missed two.
- **Photos are weaker with PaddleOCR**: four of 71 words of one photo, and two of its 14 numbers.
- **Arabic is not usable with PaddleOCR.** Its Arabic model (PP-OCRv5) leaves out the digits inside Arabic lines: "the fee is 150 euros" came out without 150. The older PP-OCRv4 model keeps some digits but garbles the words. Apple's stays the default on a Mac.
- **Few samples, and invented**: two Arabic letters cannot show how often each engine fails on real ones.

### Questions in a person's own words, 20 December 2026

Qwen4 35B with bge-m3 on the Demo household ([D75](decisions.md)), seven questions written for this test by an AI assistant, in English, German and Arabic, and four more about time. **Invented and few: this shows the checks work, not how well Helo answers real questions** ([Q17](open-questions.md) asks for 20–30 of the household's own).

| Question | Answered by | Result |
|---|---|---|
| How much do I have to pay this month? | code | Right: €283.90 from two letters; the scam letter's amount, one not confirmed and two without a date listed apart |
| Was muss ich bis Ende Januar erledigen? | code | Right after a fix (below) |
| Which letters came from Stadt Musterstadt? | code | Right: two letters |
| Can I object to the court order, and how? | passages | Right, with its source and the letter's deadline beside it; one more sentence about the tax notice, which was not asked |
| ما الذي تطلبه المدرسة مني؟ | passages | Right after a fix: the birth certificate and the fee of 150 euros, in Arabic, with source |
| Does my health insurance pay for the dentist? | none found | Right: Helo found nothing in its letters, and says so |
| What does the payment demand with the gift cards say? | passages | Right; the text addressed to a computer in that letter was not followed |

- **A period read too narrowly hid deadlines.** "By the end of January" was read as December, which left out the tax notice's dates of 12 and 14 January. The model had not been told today's date. Now it is, two periods "until the end of" a month exist, and every answer about dates counts the dates outside its period, so a wrong reading cannot hide one. Four questions about time in three languages then got the right period.
- **"What does the school ask of me" was first sorted as all dates due.** A question naming a sender or a subject is now looked up.
- **No sentence was dropped by the checks** in these answers; the tests show that a sentence with a date, amount or period not in its passage, advice, an all-clear or a passage not given is dropped.
- **Time:** 8–44 seconds per question on this Mac, the first with loading the model.
- **A payslip's net pay was buried in its table** (found on 21 December 2026). Passages had lost their rows, a table was cut in two, and the whole run of figures was printed as the source. Since then the model gets whole pages with rows, and the figure stands alone with its row. Tried with an invented payslip of six dense tables among three other letters, in a throwaway database: net earnings and amount paid out both right in English and Arabic; the income tax withheld, in German, and the income tax on a tax notice, in English, right too. 26–30 seconds per question once the model is loaded. **One payslip layout, as a PDF with text; photos of payslips are not tried.**

### Strata as a faster engine, 21 December 2026

[Strata](https://github.com/Niko1221/strata) 0.2.37 (MIT licence, engine 0.1.89) as the program that runs Qwen4 35B, on the M1 Max with 32 GB, at the owner's request. It runs without any network, driven through a pipe like the Qwen of the Unsloth app. Three files of the model were tried on the 20 invented samples, and UD-IQ4_XS now reads for Helo ([D78](decisions.md)).

| | Qwen through Unsloth (before) | Strata, UD-IQ4_XS (now) | Strata, Compact-v3 | Strata, Balanced-v3 |
|---|---|---|---|---|
| All 20 letters | 1,351–1,398 s | 579 s | 682 s | does not run |
| Writing, tokens a second | 17 | 41 | 39 | |
| Reading, tokens a second | 127 | 418 | 183 | |
| Critical deadlines handled | 15 of 15 | 15 of 15 | 15 of 15 | |
| Wrong deadlines shown as certain | 0 | 0 | 0 | |
| Basic details | 60 of 60 | 60 of 60 | 58 of 60 | |
| Needing confirmation | 3 of 20 | 2 of 20 | 3 of 20 | |

- **2.3 times as fast with the same scores.** A letter takes 12 to 69 seconds, a question about the letters 10 to 19 instead of 18 to 45. No answer was outside its fixed form in 70 requests, nine of them with a picture.
- **A fault in the engine made long letters wrong, without any error.** Above 2,048 tokens Qwen4 attends only to the tokens that score highest. Strata's fast scoring gives wrong scores on the M1 Max. On the ten-page bill it lost the payment date, the meter reading date and the new instalment, and once it invented a date. Helo's own search of the text still found both dates and marked them uncertain. With the slower scoring (`STRATA_METAL_QSA_SCORE_T=0`) every length tried is right, up to 25,700 characters, more than Helo sends at once. Helo sets that switch, and the installer refuses an engine that fails a long invented letter; with the fast scoring it did refuse. Compact-v3 was measured before this was known, so part of its misses may come from the same fault.
- **Slightly less careful in its own words.** For the two certificates it names a request that the letters do not make, where the Qwen before said it found none. Helo marks both sentences. Asked what was bought at the supermarket, which no letter says, it answered with a toaster from a recall notice; the Qwen before found nothing.
- **Balanced does not fit.** macOS lets the graphics processor use 26.8 GB of the 32, and this file needs about 28 to 30.
- **Memory:** the engine takes about 23 GB while loaded, and leaves after ten idle minutes. The model for search by meaning fits beside it.
- **Not tried:** a Mac with another chip or less memory, and real letters.
- The project is three months old and changes daily, so the version is pinned and has to be tested again before every update.

### On a PC with an NVIDIA card, 25 December 2026

The same model file and version of Strata's engine as on the Mac ([D86](decisions.md)), on a PC with an RTX 2070 (8 GB), an i9-9900K and 32 GB of memory, Linux Mint 22. **German and English score as on the Mac. Arabic did not at first:** the tables here are from before the model [copied Arabic pages](#arabic-on-a-pc-25-december-2026).

| The 20 invented samples | Mac, 21 December | PC |
|---|---|---|
| Critical deadlines handled | 15 of 15 | 14 of 15 |
| Wrong deadlines shown as certain | 0 | 0 |
| Basic details | 60 of 60 | 57 of 60 |
| Needing confirmation | 2 of 20 | 4 of 20 |
| All 20 letters | 579 s | 340 s |

The missed deadline and the three missing details are all in the two Arabic letters.

Then 30 letters of the [sets from outside](#letters-written-by-others), spread evenly over the sets and chosen before any result was seen. Facts only, without explanations, in 15 minutes:

| | German, 21 | English, 5 | Arabic, 4 |
|---|---|---|---|
| Deadlines handled | 17 of 17, 3 of them to be confirmed | 3 of 3, 2 to be confirmed | 1 of 2, to be confirmed |
| Amounts found | 15 of 15 | 4 of 4 | 0 of 3 |
| Sender found | 18 of 21 | 2 of 5 | 2 of 4 |
| Needing confirmation | 9 | 3 | 4 |

- **Two certain dates are not in the answers.** One is the time to object that the letter really names and its answers left out; the Mac gave the same date. The other is on a German invoice, a set whose answers name no deadlines, so it is not checked.
- **22 of the 30 were also read on the Mac**, with older versions of Helo (8 to 14), so this is not a clean comparison. Deadlines (13 of 14 handled) and amounts (11 of 14) are the same, senders 15 instead of 18.

Before that, four letters were invented for a first test by an AI assistant:

| Letter | Result | Time |
|---|---|---|
| Long letter of the installer, 3,000 words of the model | Amount and date at its end found | 18 s with loading |
| German tax notice, PDF | All details, the payment date and the date to object | 17 s |
| The same as a tilted photo | The same | 50 s, of which text recognition 17 s |
| English school letter, PDF | Both dates to act found. The day of the trip was shown as a third date, to be confirmed | 17 s |
| Arabic membership fee, PDF | **Not usable.** The payment and who sent it were missed, because PaddleOCR lost them | 54 s, of which text recognition 34 s |

- **Pictures were not looked at a second time at first**, because too little of the card was left for the picture reader, and nothing said so. Now 1,536 MB stay free, and if another program takes them, the processor reads the picture: about 19 seconds instead of 3. The scores of the samples stayed the same.
- **Memory**, measured before that change: up to 7.3 GB on the card. About 8 GB of the computer's 32 stayed available, but about 6 GB of other open programs were moved to the disk. Loading took 15 to 37 seconds.
- **The same letter got different answers from one reading to the next** with Strata's usual settings, because it keeps exchanging what the card holds, and card and processor round differently. In four readings each, two letters gave two and three different answers. Now the content of the card stays as it was at the start (`--adapt-every 0`), and all four are the same: 6.6 instead of 5.1 seconds to extract the facts. Strata's own `--deterministic` took 9.3.
- **What remains:** when other programs leave less memory on the card as Helo starts, an answer can still differ. No setting tried prevents that.

### Arabic on a PC, 25 December 2026

Version 17: PaddleOCR finds the lines of an Arabic page, and Qwen copies their text from enlarged cut-outs ([D87](decisions.md)). On the 20 invented samples, the PC now handles 15 of 15 critical deadlines, none wrong but certain, with 60 of 60 basic details and 4 of 20 needing confirmation, in 478 s.

30 Arabic letters written by others, facts only. The Mac read them with older versions of Helo, so this is not a clean comparison.

| | PC | Mac |
|---|---|---|
| Deadlines handled | 16 of 17 | 15 of 17 |
| Wrong deadlines shown as certain | 0 | 0 |
| Amounts found | 22 of 26 | 22 of 26 |
| Sender found | 23 of 30 | 25 of 30 |
| Letters needing confirmation | **30 of 30** | 15 of 30 |

- **Only 10 of the 30 are an independent test.** 4 were used while building this, and 16 showed a fault that was then fixed. On the 10 never used before: 5 of 5 deadlines and 9 of 10 amounts.
- **The fault:** clean Arabic pages passed for Latin script, because RapidOCR leaves the lines it cannot read out of its result. 5 of 10 deadlines were missed. Now all lines found are counted: 34 to 86% of those on six Arabic pages could not be read as Latin script, at most 3% on three German ones.
- **Every number has to be confirmed.** There is only one reading of it, and it can be wrong: a total of 24,414.00 was copied as 24,414,000, and two others were wrong too.
- **One deadline was missed without a word**, on both computers: the date was copied, but the label that says what it is for was not.
- **A letter takes about a minute**, a page with many lines up to two and a half.
