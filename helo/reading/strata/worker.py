"""Runs in a program of its own. Starts Strata's engine with the model in one folder and answers requests.

Reads one JSON request per line from stdin and writes one JSON answer per line, like unsloth/worker.py. The engine and
the picture reader are its children, so they are in the same sandbox and have no network either. Never prints any part of
a letter: errors are reported by type only, and what the engine prints is thrown away.

Strata's own server only checks the shape of an answer afterwards. Here the shape is enforced word by word: before every
step the engine asks (MQ) which words may come next.
"""

import base64
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

END, PADDING = 248046, 248044  # <|im_end|>, <|endoftext|>
WIDTH = 248320 // 8  # bytes of one mask. The engine wants its whole vocabulary, also the words no text uses
ROWS = 8  # the most words the engine checks in one step
PICTURE_WORDS = 1536  # the most words a picture may take
TOO_BIG = "This model needs more memory than this computer has. Choose a smaller model."

# The engine's own settings for each kind of computer (hardware.py), beside those that are the same everywhere.
OPTIONS = {
    "metal": ["--expert-cache", "64", "--mmap-experts", "--prefill", "auto", "--spec", "2"],
    # What Strata itself chooses for this file on an NVIDIA card. The card holds the experts used most, as many as fit
    # ("auto"), and the processor computes the others from the computer's memory. So a card of 8 GB is enough.
    # 1536 MiB stay free, of which the picture reader takes about 1,000: with 512 every picture was refused.
    # What the card holds is not exchanged while it reads (adapt-every 0): card and processor round differently, and the
    # same letter got different answers from one reading to the next. A quarter slower (docs/evaluation.md).
    "cuda": ["--expert-cache", "auto", "--adapt-every", "0", "--vram-reserve-mib", "1536", "--prefill", "4096", "--spec", "3", "--spec-min-p", "0.5"],
}
SETTINGS = {"cuda": {}, "metal": {
    # What Strata itself sets on a Mac, when the model fits in memory.
    "STRATA_METAL_STREAM": "0", "STRATA_HC_Q8": "0", "STRATA_PREFILL_CPU_SHARE": "0",
    # Above 2,048 words Qwen4 attends only to the words that score highest. The fast scoring of engine 0.1.89 gives wrong
    # scores on an M1 Max: it lost the payment date at the end of a ten-page bill, and once invented one (21 December 2026,
    # docs/evaluation.md). 0 chooses the older scoring, which is right. install.py checks this with a long invented letter.
    "STRATA_METAL_QSA_SCORE_T": "0",
}}


class TooBig(Exception):
    pass


class Engine:
    def __init__(self, folder: Path, context: int, kind: str, gpu: str = ""):
        model = folder / "model"
        self.env = os.environ | SETTINGS[kind] | ({"CUDA_VISIBLE_DEVICES": gpu} if gpu else {})  # the picture reader uses the same card
        self.folder, self.weights, self.kind = folder, model / "model.gguf", kind
        self.running = subprocess.Popen(
            [folder / "engine/strata", "--serve", "--pack", model / "pack", "--native", self.weights, "--native-dense-gguf", self.weights,
             "--ple-gguf", model / "words.gguf", "--expert-profile", model / "profile.bin", *OPTIONS[kind],
             "--max-context", str(context), "--vision", "--mtp", model / "draft/rt"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1,
            env=self.env, cwd=folder / "engine")
        for line in self.running.stdout:
            if line.startswith("INFO ") and "token_mask=2" not in line:
                break  # without masks an answer could have any shape
            if line.startswith("READY"):
                return
        self.running.kill()
        raise RuntimeError("the engine did not start")

    def _send(self, line: str) -> None:
        self.running.stdin.write(line + "\n")
        self.running.stdin.flush()

    def generate(self, words: list[int], most: int, guide: "Guide", picture: Path | None) -> list[int]:
        self._send(f"{f'GENI {most} mask=1 {picture}' if picture else f'GEN {most} mask=1'} {','.join(map(str, words))}")
        out = []
        for line in self.running.stdout:
            if line.startswith("T "):
                out.append(int(line[2:]))
                guide.took(out[-1])
            elif line.startswith("MQ"):
                self._send(guide.allowed([int(x) for x in line.split()[1:]]))
            elif line.startswith("DONE"):
                if line.split()[5] == "nonfinite":  # what the engine reports when its numbers broke
                    raise ValueError("nonfinite")
                return out
            elif line.startswith("ERR"):
                raise TooBig if "memory" in line.lower() else ValueError("refused")
        raise RuntimeError("the engine stopped")

    def see(self, picture: str, folder: Path) -> tuple[Path, int]:
        """The picture as the engine reads it, and how many words long it is. On the graphics processor; if that has no room left,
        because another program took it, on an NVIDIA computer's processor: about 17 seconds instead of one, but not lost."""
        name, seen = folder / "picture.img", folder / "picture.sve"
        name.write_bytes(Path(picture).read_bytes())
        try:
            for where in (["--gpu"], []) if self.kind == "cuda" else (["--gpu"],):
                if size := self._see(name, seen, where):
                    return seen, size
            raise ValueError("picture refused")
        finally:
            name.unlink(missing_ok=True)

    def _see(self, name: Path, seen: Path, where: list[str]) -> int | None:
        """The picture reader ends after each picture: it needs memory too. None if it refused or stopped."""
        reader = subprocess.Popen(
            [self.folder / "engine/strata-vision", "--mmproj", self.folder / "model/pictures.gguf", "--model", self.weights, *where,
             "--max-tokens", str(PICTURE_WORDS)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1, cwd=name.parent, env=self.env)
        try:
            for line in reader.stdout:
                if line.startswith("READY"):
                    reader.stdin.write(f"ENC {name.name} {seen.name}\n")
                    reader.stdin.flush()
                elif line.startswith("OK"):
                    return int(line.split()[1])
                elif line.startswith("ERR"):
                    return None
            return None
        finally:
            reader.kill()
            reader.wait()


class Guide:
    """Which words may come next, so that the answer has the shape Helo asked for."""

    def __init__(self, vocabulary, schema: dict):
        import llguidance

        self.matcher = llguidance.LLMatcher(vocabulary, llguidance.LLMatcher.grammar_from_json_schema(json.dumps(schema)))
        if self.matcher.is_error():
            raise ValueError("shape refused")

    def took(self, word: int) -> None:
        if not self.matcher.is_stopped() and word not in (END, PADDING):
            self.matcher.consume_token(word)
        if self.matcher.is_error():
            raise ValueError("outside the shape")

    def _mask(self) -> bytes:
        if self.matcher.is_stopped():  # complete: only the end may follow
            bits = bytearray(WIDTH)
            for word in (END, PADDING):
                bits[word >> 3] |= 1 << (word & 7)
            return bytes(bits)
        return self.matcher.compute_bitmask().ljust(WIDTH, b"\0")

    def allowed(self, drafts: list[int]) -> str:
        """The answer to MQ: one mask for the next word, and one after each drafted word that is allowed."""
        rows, used = [self._mask()], 0
        for word in drafts[:ROWS - 1]:
            if self.matcher.is_stopped() or word in (END, PADDING) or not rows[-1][word >> 3] >> (word & 7) & 1:
                break
            self.matcher.consume_token(word)
            used += 1
            if self.matcher.is_stopped():
                break  # the engine asks again for the end
            rows.append(self._mask())
        if used:
            self.matcher.rollback(used)
        text = [base64.b64encode(r).decode() for r in rows]
        return f"MK {text[0]}" if len(text) == 1 else f"MKN {len(text)} {' '.join(text)}"


class Words:
    """Text to the model's words and back."""

    def __init__(self, folder: Path):
        import llguidance.hf
        from transformers import PreTrainedTokenizerFast

        self.tokenizer = PreTrainedTokenizerFast(tokenizer_file=str(folder / "tokenizer.json"), eos_token="<|im_end|>")
        self.vocabulary = llguidance.hf.from_tokenizer(self.tokenizer, eos_token=END)
        self.mark = {m: self.tokenizer.convert_tokens_to_ids(m)
                     for m in ("<|im_start|>", "<|im_end|>", "<think>", "</think>", "<|vision_start|>", "<|image_pad|>", "<|vision_end|>")}

    def plain(self, text: str) -> list[int]:
        """Text from outside: a letter that spells out one of the model's marks gets ordinary words, never the mark (rule 8)."""
        return self.tokenizer.encode(text, add_special_tokens=False, split_special_tokens=True)

    def prompt(self, instructions: str, text: str, picture_words: int = 0) -> list[int]:
        """Qwen4's own chat format, without thinking (chat_template.jinja in its files)."""
        start, end, line = self.mark["<|im_start|>"], self.mark["<|im_end|>"], self.plain("\n")
        seen = [self.mark["<|vision_start|>"], *[self.mark["<|image_pad|>"]] * picture_words, self.mark["<|vision_end|>"]] if picture_words else []
        return [start, *self.plain("system\nReasoning effort is set to off."), end, *line,
                start, *self.plain(f"system\n{instructions}"), end, *line,
                *([start, *self.plain("user\n"), *seen, *self.plain(text)] if seen else [start, *self.plain(f"user\n{text}")]), end, *line,
                start, *self.plain("assistant\n"), self.mark["<think>"], self.mark["</think>"]]

    def text(self, words: list[int]) -> str:
        return self.tokenizer.decode([w for w in words if w not in (END, PADDING)])


def main() -> None:
    folder, context, pictures, kind, gpu = Path(sys.argv[1]), int(sys.argv[2]), Path(sys.argv[3]), sys.argv[4], sys.argv[5]
    answers = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)  # anything libraries print goes to stderr, which Helo throws away

    def send(message: dict) -> None:
        answers.write(json.dumps(message) + "\n")
        answers.flush()

    try:
        words = Words(folder / "model/tokenizer")
        engine = Engine(folder, context, kind, gpu)
    except BaseException as e:
        send({"error": f"Strata could not load the model ({type(e).__name__}).", "stopped": True})
        return
    send({"ready": True})
    for line in sys.stdin:
        request, seen = json.loads(line), None
        try:
            size = 0
            if request.get("picture"):
                seen, size = engine.see(request["picture"], pictures)
            prompt = words.prompt(request["instructions"], request["prompt"], size)
            if len(prompt) + request["max_tokens"] > context:
                send({"error": "This part of the letter is too long for the model."})
                continue
            send({"text": words.text(engine.generate(prompt, request["max_tokens"], Guide(words.vocabulary, request["schema"]), seen))})
        except TooBig:
            send({"error": TOO_BIG, "stopped": True})
        except (RuntimeError, OSError) as e:
            send({"error": f"Strata stopped unexpectedly ({type(e).__name__}).", "stopped": True})
        except Exception as e:
            # The engine may still be writing the refused answer, so the next question starts with a fresh one.
            send({"error": f"Strata could not answer ({type(e).__name__}).", "stopped": True})
        finally:
            if seen:
                seen.unlink(missing_ok=True)
    # Helo has closed the pipe, or crashed: leave neither the model in memory nor a picture on the disk.
    shutil.rmtree(pictures, ignore_errors=True)
    engine.running.stdin.close()
    engine.running.wait(5)


if __name__ == "__main__":
    main()
