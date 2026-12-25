# Open questions and risks

What we don't know, and what could go wrong. Disagreement is welcome here. When a question is answered, record the result in [decisions](decisions.md) and remove it from this page.

## Questions

### Before Phase 1 ends

- **Q1** Who labels the documents?
- **Q2** Who is the second tester, and do they agree to their letters being used?
- **Q3** Are the [targets](evaluation.md#targets) right?

- **Q19** Are forms read reliably enough? Filled-in fields and ticks are read since version 9, and ticks made by hand since version 11, but this was only tested with invented forms. Real handwriting and round buttons on photos are open ([reading documents](document-reading.md#not-solved)).

### Before Phase 2

- **Q5** Which letters caused families real trouble?
- **Q6** Are local models good enough, or does the hosted version need a different one? First sign, from [invented letters only](evaluation.md#results): Qwen4 35B reads all three languages and explains better than the model built into macOS, and stays correct on a ten-page letter where the built-in model does not. It is several times slower and sometimes mixes other languages into Arabic. A native speaker has not judged it. On 142 invented and public test documents it read more reliably than Gemma 4 31B in a 4-bit copy ([comparison](evaluation.md#qwen-and-gemma-18-december-2026)).
- **Q18** How can Arabic digits be read reliably? A second look at the picture by Qwen reads most of them, even Persian ones ([results](document-reading.md#what-the-second-look-changes)). Open: whether that holds for real photos, and what does it in versions that cannot run a large model.
- **Q15** Which text recognition replaces Apple's outside a Mac? The hosted version and the PC need one ([D22](decisions.md)). Since 20 December 2026 PaddleOCR does, behind a switch ([D74](decisions.md)): as good as Apple's on German and English scans, weaker on photos, and not usable for Arabic yet, because its Arabic model loses most digits ([results](evaluation.md#text-recognition-20-december-2026)). Open: an Arabic engine that keeps digits, such as a newer PaddleOCR Arabic model or Tesseract for Arabic, compared the same way. Since 25 December 2026 Qwen copies Arabic pages on the PC ([D87](decisions.md)), which finds deadlines as on the Mac ([results](evaluation.md#arabic-on-a-pc-25-december-2026)). Such an engine is still wanted as a second, independent reading: without one, every Arabic number there has to be confirmed.
- **Q16** What runs the model in the versions we sell? Unsloth's app is under the AGPL licence, which can require publishing the source code of software built on it. It is used for testing only ([D25](decisions.md)). Ask a lawyer before shipping anything with it, or use another model server. Strata, which reads since 21 December 2026 ([D78](decisions.md)), is under the MIT licence and also runs on NVIDIA and AMD cards, but Helo still uses the Python of Unsloth's app for it and for search by meaning. Postponed until Helo is sold ([D58](decisions.md)).
- **Q17** How should letters be linked and questions answered? Recommended, not decided: first a household record of checked facts that code can count and add up, then search by words and meaning inside PostgreSQL, then a chat that only uses those two and links its sources ([R18 and R19](requirements.md#finding-and-asking)). No training on letters. Collect 20–30 real questions with their answers as a test. Search by meaning uses pgvector, which Postgres.app already includes (0.8.7), with one multilingual embedding model for all letters ([why](architecture.md#choosing-models-by-language)). The first layer exists since 20 December 2026 ([D71](decisions.md)). Search by meaning exists since 20 December 2026 with bge-m3 ([D73](decisions.md)); measured on invented questions about the Demo letters ([results](evaluation.md#search-by-meaning-20-december-2026)), still to be tried with real questions. Free questions exist since 20 December 2026 ([D75](decisions.md)). Still open: the 20–30 real questions of the household, to measure the answers against.
- **Q20** Helo's code writes its notes in English only: why a date is uncertain, how it was counted, and why a letter could not be read. The family app shows them marked as English beside German or Arabic words. Should code write them in all three languages, like the deadline sentences, or should the app translate fixed phrases?
- **Q21** Which models are candidates for Arabic, and which embedding model reads German, English and Arabic well enough? Each needs a comparison on the same letters, so that Helo can suggest a good one ([D58](decisions.md)).
- **Q8** How do photos get from the phone to a machine at home securely, including when away? In the first version: in the home Wi-Fi only ([D50](decisions.md)). Away from home is open.
- **Q22** Under which terms are code contributions accepted? Helo is under the AGPL ([D85](decisions.md)). Offering it under other terms later needs the agreement of everyone who contributed. Decide before the first contribution is merged.

### Before Phase 4

- **Q9** May Helo calculate a deadline for an individual letter without being a legal service?
- **Q10** Who owns a household's account when a couple separates, a child turns 18, or someone dies?
- **Q11** Could one partner use Helo to control the other, and how do we limit that?
- **Q14** What happens to families' data if the project stops?

## Risks

| Risk | Why it matters | What we do |
|---|---|---|
| A critical deadline is missed or wrong | Costs people money or rights, and ends their trust | Rules in code, user confirmation, earlier date when unsure |
| A letter is never added | Helo cannot warn about it, and silence looks like safety | State what each overview is based on |
| A fake letter is explained as if real | Helo makes a fraud look credible | Point out suspicious signs |
| A data leak | Identity papers and health data cannot be taken back | Encryption, separation, little storage, outside check |
| Post moves to online portals | Paper covers less each year | PDF and email from the start; note which portals families name |
| One developer is unavailable | Reminders and fixes stop | Calendar export, alerts, these documents |
| Scope grows too early | Nothing gets finished | Phases, and the "not in the first version" list |
| The tester is too close to the project | Their approval proves little | A second tester, then families we don't know |
