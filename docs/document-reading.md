# Reading many kinds of documents

How Helo should cope with forms, tables and layouts it has never seen. Researched on 16 and 17 December 2026. The recommendation is **proposed**, see [D33](decisions.md).

## Short answer

Don't build a template for every kind of document. There are too many, they change, and a template fails silently when they do. Read every page in the same general way, let two independent methods read it, and ask the user where they disagree. Keep a short list of questions for each *kind* of document, not a map of where things stand on the page.

## What the research says

| Finding | Source | What it means for Helo |
|---|---|---|
| AI models are weak at ticks. The best one scored 83%, people 97%. Typical mistakes: the wrong label for a box, or answering from the text instead of the tick | [CheckboxQA](https://arxiv.org/abs/2504.10419), 2025 | Code finds the ticks. The model gets them as signs in the text |
| On government forms, text that keeps the layout of the page gained 3 to 8 points for good models, and up to 18 for small ones. Adding the picture on top changed between −1 and +2 points | [VAREX](https://arxiv.org/html/2603.15118v1), March 2026 | Keep rows and columns in the text. This also helps models that cannot see |
| Showing a model solved examples did not help on one set of forms (0.58 to 0.60, against 0.65 without). Cleaning up the values by code gained 8 points | [Layout-rich documents](https://arxiv.org/abs/2502.18179), 2025 | Against templates and example letters in the prompt. For checks by code |
| Photos cost 18% on average, and scripts other than Latin 14% | [MDPBench](https://arxiv.org/abs/2603.28130), 2026 | A PDF is better than a photo. Arabic stays the hardest part |
| Small specialised models with about 1 billion parameters now lead the test for turning pages into text: PaddleOCR-VL-1.8 with 97.4, against 92.9 for Gemini 3 Pro | [OmniDocBench](https://github.com/opendatalab/OmniDocBench), 7 December 2026 | A candidate to replace Apple's text recognition ([Q15](open-questions.md#before-phase-2)), also for Arabic |
| Models find the right value but often point to the wrong place. With the positions from text recognition instead, the right place was hit in about 90% of cases instead of 70% | [Vision is not enough](https://aclanthology.org/2026.emnlp-industry.184.pdf), October 2026 | Confirms that text recognition and code say where something stands, not the model |
| What a model says about its own certainty is hardly worth more than a guess (AUROC 0.54 to 0.74). Checks from outside on the text, the layout and the plausibility reach 0.90 to 0.99 | [Calibrated confidence](https://arxiv.org/abs/2609.20110), September 2026, abstract only | Never ask the model whether it is sure. Helo's certainty comes from code |
| Limits for “accept without asking” that were tuned on one set of documents often fail on others | [Selective risk control](https://arxiv.org/abs/2608.14639), July 2026, abstract only | Letters used for improving say little. Fresh ones must decide, as [planned](evaluation.md#the-documents) |

Limits: CheckboxQA tested models from early 2025, and newer ones may be better. OmniDocBench has English and Chinese pages, not German or Arabic ones. PaddleOCR-VL-1.8 is under the Apache 2.0 licence, but its makers state neither Mac support nor anything about ticks.

## What Helo does now

1. **Entries of fillable PDFs** and notes typed onto a PDF become part of the page. Hidden fields stay out.
2. **Ticks** are found by code in the picture of the page, so it works for PDFs, scans and photos. ☒, ☐ or ☒? (unclear) is written before the words it belongs to. In a fillable PDF, the state of the field and the picture must agree.
3. **Answers beside their questions** (version 13): code joins every short answer with the question in the same row, judged by its position on the page. See [below](#questions-and-answers).
4. **Checks:** a ticked answer becomes a detail with its question and its place. An amount or deadline beside an empty box is never certain. If a photo shows boxes but no tick, Helo says so.
5. **Second look** (version 10): on scans and photos, a model that can see reads the dates, amounts and ticks again, straight from the picture. It is not told what Helo read.
   - Arabic pages that this model copied itself are left out: it would only repeat its own mistakes ([D87](decisions.md)).
   - The same value twice is certain. If dates differ, Helo shows the earlier one and asks.
   - If the readings differ once on a page, no Arabic digits on that page are certain, because both can make the same mistake.
   - Numbers are shown to the model as enlarged cut-outs, ticks as the whole page. The other way round, it makes far more mistakes.
   - If the model overlooks a tick, the reading by code stands. Only a different tick is a contradiction.

### Questions and answers

Found on 17 December 2026 with a form with many "ja" and "nein": the detailed explanation seemed to skip the "ja" and "nein" at the right edge of the page. It was worse than that. There were four causes:

| What went wrong | What Helo does now |
|---|---|
| Many programs store all printed questions in a PDF first and all answers after them. Text recognition also returns the right edge of a page separately. The model got a pile of "ja, nein, nein" and dealt them out by guessing: "She reported it to the police" where the form says *unbekannt* (unknown), with no warning | Code puts each answer back behind its question, by position (`rows.py`) |
| The model's text ended at a quotation mark. A sentence that should say *answered with "ja"* arrived as *answered with* | The model is told not to use quotation marks. A sentence that breaks off is asked for again, and marked if it still does |
| The explanation stopped after eight topics, so half of a long form was missing without a word | Up to twelve topics, and Helo goes on where the model stopped |
| Text recognition overlooked a short "ja" on a photo | Helo looks for ink beside a question without an answer and reads that spot again, enlarged. If that fails, it writes [?] |

Also covered: crosses in columns below "ja" and "nein", answers between two lines, two questions in one row, questions without a colon, and Arabic. In a PDF, an empty field below its heading is written as "–", so that the next entry doesn't slip into its place.

Afterwards code compares every sentence with the form. A sentence is marked if it says yes where the form says no, the other way round, or if it states something the form calls unknown. An answer that no sentence mentions is listed.

How many answers stand directly behind their question in the text the model gets. Nine invented forms, 17 December 2026, the same ones that guided the work:

| | Before | Now |
|---|---|---|
| PDF with answers stored apart | 1 of 54 | 54 of 54 |
| The same forms as photos | 6 of 54 | 45 of 54 |

Of the nine missing on photos, five are shown as unreadable. The other four are fields below their heading, see [not solved](#not-solved).

- With Qwen, the explanations of an invented form (PDF and photo) and of the eight other forms (each read once) gave every answer correctly. Before, the same form had four wrong answers, and the second half was missing.
- A picture of one page of the real certificate was read as well, after the rules were written. It showed one more mistake, which is fixed: a cut-out had caught part of the next line.
- 466 pages of older test documents: 30 changed. Of the seven that may be looked at, all changes were harmless. The other 23 are scanned invoices that may be real, so only their scores were compared: no change.
- Two more things came up on that page. "Planned for at least 2 months" had become an uncertain deadline, and the short text claimed that the form asks for something. The first is fixed. The second is now marked.
- The detailed explanation of a full form page takes about 2 to 5 minutes.

### Our own test

Three invented questionnaires with 20 questions and 60 boxes each:

| | PDF | Good photo | Poor photo |
|---|---|---|---|
| Code, right | 20 of 20 | 20 of 20 | 16 of 20, the other 4 marked uncertain |
| Qwen4 35B looking at the picture, right | 20 of 20 | 20 of 20 | 20 of 20 |

Qwen did much better than CheckboxQA would suggest. But the test is small, drawn by a computer and without handwriting, so it proves little about real forms. On 215 ordinary letters, Helo now writes 17 signs in total. Those on the scanned invoices were not looked at, because the invoices may be real.

### What the second look changes

Invented invoices and forms, Qwen4 35B, 16 December 2026. The rules were improved on the first 16 Arabic invoices and on the two forms.

| | Without | With |
|---|---|---|
| 60 Arabic invoices: wrong deadline shown as certain | 0 | 0 |
| Deadlines certain and correct, of 40 | 17 | 24 |
| Invoices that ask the user something | 37 | 27 |
| Due dates in Arabic digits read correctly, of 18 | 10 (text recognition) | 16 (second look alone) |
| 20 German invoices that ask something, counts only | 10 | 11 |
| Two photographed questionnaires: wrong answer shown as certain, of 40 | 0 | 0 |

It takes about 15 seconds a page for numbers and 25 more for a form. With the first version of the second look, one wrong date was shown as certain: both readings had confused the same Persian digits. The enlarged cut-outs and the rule for the page prevent that case, but not every possible one.

### Ticks made by hand

100 invented English forms, filled in with handwriting fonts, with hand-drawn ticks ([source](https://huggingface.co/datasets/hyperbots-inc/synthetic-handwritten-forms), 17 December 2026). Read by code alone, without an AI model. The first 30 forms were used for improving, the other 70 only for measuring.

| | Before, 70 forms | Now, 70 forms | Now, the 30 others |
|---|---|---|---|
| Ticks found | 50 of 75 | 73 of 75 | 34 of 34 |
| Empty boxes found | 170 of 181 | 179 of 181 | 80 of 82 |
| Ticked read as empty, or the other way round | 0 | 0 | 0 |
| Signs where there is no box | 2 | 2 | 0 |
| Handwritten entries recognised, small mistakes allowed | 601 of 624 | 601 of 624 | 267 of 278 |

The boxes had been found before, but text recognition had merged many of them with the next word, and Helo then took them for letters. Now another box of the same size in the same row or column settles it. The handwriting comes from fonts, so real handwriting will be harder.

### Solved on 18 December 2026

- **The date of the letter behind a sentence.** Helo puts a table's amounts back beside their labels, and treated a date printed far right like such an amount. In a public notice it joined the date of the letter to a sentence of the body, so Helo found no date and asked. Now a date joins only a short label of up to eight words, such as "Schulbedarf § 28 Abs.3 SGB II", never a sentence. Of 75 PDFs and 364 photo pages in the samples and test sets, only that notice reads differently. Read again by Qwen, it finds the date with no doubt. The notice still asks for confirmation, because of its deadline.

### Solved on 19 December 2026

Found with 49 public sample notices downloaded that day ([evaluation](evaluation.md#results)).

- **A reference day taken as the date of the letter.** Two property tax notices from tax offices had the letter's own date left as a placeholder (XX.XX.2022). Helo took "Hauptveranlagung auf den 1. Januar 2025" as the printed date and showed an objection deadline counted from it as certain. Now a date after words such as "auf den", "zum", "ab dem", "Stand" or "as of" is not taken as the letter's date, and a date Helo picks itself, because the model named none, is always uncertain. Run again on the saved answers of 231 test letters, 7 change: those two now ask for the date, and five mark a picked date as uncertain. No deadline that was right changed.
- **Instalments doubted one by one.** A property tax notice names its due days in a table ("Fälligkeit 15.05.25") and explains them in a sentence that puts "fällig" after the date. The model quoted the sentence, and Helo doubted every instalment. Now a date counts as clearly due when the letter says so anywhere. Replayed on 231 test letters, 3 change, and every date that became certain is right: two notices of these and a German invoice whose due date stands after "Fällig".
- **Fine notices.** A Bußgeldbescheid gives two weeks from service to object, not the month of other official decisions. Helo calculated both and showed the earlier date as uncertain. A new rule ([German letters](german-letters.md#rules-helo-applies)) now applies when an official decision calls itself a Bußgeldbescheid and mentions the Einspruch. Replayed on 233 test letters, only the fine notice changes; its date is right and now certain.
- **A period counted from the wrong day.** "If … we don't receive the amount due within 30 days from the date of this notice" was counted from the letter's arrival, because "receive" came first in the sentence, and Helo showed a date four days too late as certain. Now the words after the period decide where it starts, then those before it, then the next sentence.
- **A period of a later letter.** "If we issue a Notice of Intent to Levy and you don't pay within 10 days of the date of the notice" describes a letter that may follow. Helo no longer shows such a date as certain. Replayed on 270 test letters, these two changes alter only the two sample notices they were found in.
- **A form field beside no line.** A filled-in field far from any printed line, as narrow as one digit, made reading the whole letter fail. It now becomes a line of its own.

### Not solved

- Round buttons on scans and photos. In fillable PDFs they are read.
- Real handwriting, and forms with boxes for single letters.
- Labels above or below their box.
- Photos of forms whose entries stand *below* their headings, if a field is empty. The next entry can slip into its place. In PDFs this is solved.
- Single digits and column headings that text recognition overlooks on photos. They are shown as [?], not guessed.
- XFA forms, which only Adobe's programs can open.

## Which model

Helo uses Qwen4 35B and nothing else ([D41](decisions.md)), since 21 December 2026 through Strata's engine ([D78](decisions.md)): 41 tokens a second instead of 17 ([measured](evaluation.md#strata-as-a-faster-engine-21-december-2026)). Text recognition is a separate step and still Apple's. The rest of this paragraph is about the same model through the Unsloth app, now the fallback. Measured on the M1 Max with 32 GB on 16 December 2026: 12.5 tokens a second. Its files take 33 GB, and it read 260 to 580 MB a second from disk while writing, so memory is the likely limit. Forcing the structure of the answer costs no time.

Gemma 4 31B was compared with it on 18 December 2026 and read less reliably ([results](evaluation.md#qwen-and-gemma-18-december-2026)). Candidates if speed or memory becomes a problem, not tested here: Qwen3.6 35B (about 20 GB), [Gemma 4 26B](https://gemma.ai/models/gemma-4/model-card/) (about 15 GB) and [Qwen3.5 9B](https://huggingface.co/Qwen/Qwen3.5-9B) (about 6 GB, estimated). Compare them on our own letters, because no public test covers German letters explained in Arabic.

## Recommended next steps

1. **More question lists.** Built on 17 December 2026 for eleven kinds of letter ([list](german-letters.md#what-each-kind-of-letter-normally-answers)). Missing: service charge statements (Nebenkostenabrechnung), dismissals and benefit notices. Add a list when a real letter of that kind arrives.
2. **Compare text recognition** on the Arabic invoices: Apple, Qwen and PaddleOCR-VL-1.8 ([Q18](open-questions.md#before-phase-2)).

Real forms decide whether this is good enough. The collection for Phase 1 should contain at least ten.
