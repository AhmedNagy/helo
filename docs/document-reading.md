# Reading many kinds of documents

How Helo should cope with forms, tables and layouts it has never seen. Researched on 16 December 2026. The recommendation is **proposed**, see [D33](decisions.md).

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

Limits: CheckboxQA tested models from early 2025, and newer ones may be better. OmniDocBench has English and Chinese pages, not German or Arabic ones. PaddleOCR-VL-1.8 is under the Apache 2.0 licence, but its makers state neither Mac support nor anything about ticks.

## What Helo does now

1. **Entries of fillable PDFs** and notes typed onto a PDF become part of the page. Hidden fields stay out.
2. **Ticks** are found by code in the picture of the page, so it works for PDFs, scans and photos. ☒, ☐ or ☒? (unclear) is written before the words it belongs to. In a fillable PDF, the state of the field and the picture must agree.
3. **Checks:** a ticked answer becomes a detail with its question and its place. An amount or deadline beside an empty box is never certain. If a photo shows boxes but no tick, Helo says so.

4. **Second look** (version 10): on scans and photos, a model that can see reads the dates, amounts and ticks again, straight from the picture. It is not told what Helo read.
   - The same value twice is certain. If dates differ, Helo shows the earlier one and asks.
   - If the readings differ once on a page, no Arabic digits on that page are certain, because both can make the same mistake.
   - Numbers are shown to the model as enlarged cut-outs, ticks as the whole page. The other way round, it makes far more mistakes.
   - If the model overlooks a tick, the reading by code stands. Only a different tick is a contradiction.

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

### Not solved

- Round buttons on scans and photos. In fillable PDFs they are read.
- Handwritten entries, and forms with boxes for single letters.
- Labels above or below their box.
- XFA forms, which only Adobe's programs can open.

## Which model

Helo uses Qwen4 35B ([D35](decisions.md)). Measured on the M1 Max with 32 GB on 16 December 2026: 12.5 tokens a second. Its files take 33 GB, and it read 260 to 580 MB a second from disk while writing, so memory is the likely limit. Forcing the structure of the answer costs no time.

Candidates if speed or memory becomes a problem, none tested here: Qwen3.6 35B (about 20 GB), [Gemma 4 26B](https://gemma.ai/models/gemma-4/model-card/) (about 15 GB) and [Qwen3.5 9B](https://huggingface.co/Qwen/Qwen3.5-9B) (about 6 GB, estimated). Compare them on our own letters, because no public test covers German letters explained in Arabic.

## Recommended next steps

1. **Questions for each kind of document**, such as "What is the rent?" for a lease. One general list covers every other document. The detailed explanation ([R30](requirements.md#understanding)) works without them, but they would show which expected answers are missing.
2. **Compare text recognition** on the Arabic invoices: Apple, Qwen and PaddleOCR-VL-1.8 ([Q18](open-questions.md#before-phase-2)).

Real forms decide whether this is good enough. The collection for Phase 1 should contain at least ten.
