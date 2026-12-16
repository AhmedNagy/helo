# Helo

Helo helps families understand their paperwork and act on it in time.

You photograph a letter or upload a document. Helo explains in German, English or Arabic who sent it, what they want and by when, shows you where in the document it found that, and reminds you before the deadline.

**Status (15 December 2026): [Phase 1](docs/roadmap.md#phase-1-proof) has started.** It tests whether AI reads real letters reliably enough to build on. The test tool works with invented letters. The real letters still have to be collected, so there is no answer yet.

## Try it

You need a Mac with macOS 26 or later, Apple Intelligence turned on, Apple's command line tools and [uv](https://docs.astral.sh/uv/).

```bash
uv run helo-eval workbench
```

Then open [localhost:8321](http://localhost:8321). It starts with 17 invented letters. Everything runs on your Mac: no letter is sent to an outside service. The terminal shows what Helo is doing, step by step, but never what a letter says. Stop it with Ctrl+C.

To use it from a phone or another computer at home, add `--network`. The terminal then shows the address and an access code. Do this only in a network you trust, because the connection is not encrypted.

Helo uses the language model built into macOS, and any MLX model you downloaded with the [Unsloth](https://unsloth.ai) app. Choose between them in the workbench. An Unsloth model is slower and needs about 20 GB of memory, but also reads Arabic.

## Where to start

| You want to | Read |
|---|---|
| Understand what Helo is and who it is for | [Product](docs/product.md) |
| See what happens next, and when we stop | [Roadmap](docs/roadmap.md) |
| Know what the first version must do | [Requirements](docs/requirements.md) |
| Start building | [AGENTS.md](AGENTS.md), then [Architecture](docs/architecture.md) |
| Run or review the Phase 1 test | The workbench above, and [Evaluation](docs/evaluation.md) |
| See how forms and unknown layouts are read | [Reading documents](docs/document-reading.md) |
| Work on deadlines or letter types | [German letters](docs/german-letters.md) |
| Check data protection and legal limits | [Privacy and legal](docs/privacy-and-legal.md) |
| Find out why something is the way it is | [Decisions](docs/decisions.md) |
| Challenge the plan or help answer something | [Open questions and risks](docs/open-questions.md) |

## Never put real documents in this repository

Not letters, not photos, not extracted text, not test results that quote them. Real documents live in a private folder outside the repository. See [where documents live](docs/evaluation.md#where-the-documents-live).

## Licence

Not chosen yet. Until it is, no permission to use or redistribute is given.
