"""Text recognition: a picture of a page in, its lines out, each with its text, confidence and place (rule 6).

Helo does not depend on one engine. Every engine gives the same lines, so the rest of the reading never knows which one
read the page:

    {"text": "...", "confidence": 0.0-1.0, "box": [x, y, w, h], "slope": float, "words": [{"text": "...", "box": [...]}]}

Boxes are fractions of the page, measured from its top left. `slope` is how far a line falls per page width, so that
a tilted photo can be straightened. Arabic text is in reading order.

Engines:
- "paddleocr": PaddleOCR's models through ONNX Runtime (RapidOCR), on any computer. Models in models/paddleocr.
- "apple": Apple's text recognition, on a Mac only.

Which one reads is chosen by HELO_TEXT_RECOGNITION, else default(): Apple's on a Mac, PaddleOCR elsewhere. A new engine is one more class with
`id`, `version`, `available()` and `lines()`, and one line in ENGINES. Every reading records the engine's version, and
pages read by one engine are never reused for another (pages.index_name).
"""

from __future__ import annotations

import hashlib
import os
import platform
import threading
from functools import lru_cache
from pathlib import Path
from typing import Protocol

from . import mac

MODELS = Path(__file__).resolve().parents[2] / "models"  # beside the code, never committed (.gitignore)
ARABIC_SHARE = 0.3  # a page is read as Arabic when this share of its letters is Arabic script, as with Apple's


def default() -> str:
    """Apple's on a Mac, PaddleOCR elsewhere. Measured on the invented samples on 20 December 2026 (docs/evaluation.md):
    on a Mac Apple's reads photos and Arabic better, and five times faster. PaddleOCR's Arabic model loses digits."""
    return "apple" if mac.supported() else "paddleocr"


class RecognitionError(RuntimeError):
    """Safe to show and store: never quotes a letter."""


class Engine(Protocol):
    id: str

    def version(self) -> str: ...
    def available(self) -> tuple[bool, str]: ...
    def lines(self, image: Path) -> list[dict]: ...


def arabic_share(text: str) -> float:
    letters = [c for c in text if c.isalpha()]
    return sum("\u0600" <= c <= "\u06ff" for c in letters) / len(letters) if letters else 0.0


# --- Apple ------------------------------------------------------------------------------------------------------------

class Apple:
    id = "apple"

    def version(self) -> str:
        return f"apple-vision@macOS-{platform.mac_ver()[0] or 'unknown'}"

    def available(self) -> tuple[bool, str]:
        return (True, "") if mac.supported() else (False, "Apple's text recognition needs a Mac with Apple's command line tools.")

    def lines(self, image: Path) -> list[dict]:
        return mac.run("ocr", str(image))["lines"]


# --- PaddleOCR --------------------------------------------------------------------------------------------------------

# The models, pinned by their SHA-256 as RapidOCR publishes them. German and English: PP-OCRv6, one model for Latin
# script. Arabic: PP-OCRv5's Arabic model, with PP-OCRv5's detector. Changing one changes what Helo reads: the version
# below changes with it, and pages are read again.
PADDLE_FILES = {
    "PP-OCRv6_det_medium.onnx": "92078b7355007ccfffcd4c8cd441a3afd4538904d06881b29a155e1e679907c2",
    "PP-OCRv6_rec_medium.onnx": "eef444829dbbe18d7fea59a3f6eb75647518d2b3a9568d27c92e42940204894b",
    "ch_PP-OCRv5_det_server.onnx": "0f8846b1d4bba223a2a2f9d9b44022fbc22cc019051a602b41a7fda9667e4cad",
    "arabic_PP-OCRv5_rec_mobile.onnx": "c1192e632d0baa9146ae5b756a0e635e3dc63c1733737ebfd1629e87144e9295",
    "ch_ppocr_mobile_v2.0_cls_mobile.onnx": "e47acedf663230f8863ff1ab0e64dd2d82b838fceb5957146dab185a89d6215c",
}
PADDLE_VERSION = "paddleocr@v6-medium+v5-arabic"
KEEP = 0.3  # lines below this confidence are not returned, as with Apple's, whose weakest lines Helo already weighs
DOUBT = 0.6  # a line read as Latin script below this is likely another script
OTHER_SCRIPT = 0.25  # this share of the lines found on a page empty or doubtful: read it as Arabic too


class Paddle:
    id = "paddleocr"

    def __init__(self, folder: Path | None = None):
        self.folder = folder or Path(os.environ.get("HELO_MODELS") or MODELS) / "paddleocr"
        self._engines: dict[str, object] = {}
        self._lock = threading.Lock()

    def version(self) -> str:
        return PADDLE_VERSION

    def available(self) -> tuple[bool, str]:
        try:
            import rapidocr  # noqa: F401
        except ImportError:
            return False, "PaddleOCR is not installed: run uv sync."
        missing = [name for name in PADDLE_FILES if not (self.folder / name).exists()]
        if missing:
            return False, "PaddleOCR's models are missing: run uv run python -m helo.reading.recognition install."
        return True, ""

    def _engine(self, script: str):
        """RapidOCR for Latin or Arabic script, made once. It never downloads: missing models are an error."""
        from rapidocr import LangDet, LangRec, ModelType, OCRVersion, RapidOCR

        if script not in self._engines:
            ok, why = self.available()
            if not ok:
                raise RecognitionError(why)
            common = {"Global.model_root_dir": str(self.folder), "Global.log_level": "error", "Global.return_word_box": True,
                      "Global.text_score": KEEP}
            if script == "latin":
                params = {"Det.ocr_version": OCRVersion.PPOCRV6, "Det.model_type": ModelType.MEDIUM, "Det.lang_type": LangDet.EN,
                          "Rec.ocr_version": OCRVersion.PPOCRV6, "Rec.model_type": ModelType.MEDIUM, "Rec.lang_type": LangRec.EN}
            else:
                params = {"Det.ocr_version": OCRVersion.PPOCRV5, "Det.model_type": ModelType.SERVER, "Det.lang_type": LangDet.MULTI,
                          "Rec.ocr_version": OCRVersion.PPOCRV5, "Rec.model_type": ModelType.MOBILE, "Rec.lang_type": LangRec.ARABIC}
            self._engines[script] = _counting(RapidOCR(params=common | params))
        return self._engines[script]

    def _read(self, script: str, image: Path) -> tuple[list[dict], int]:
        """The lines read, and how many lines the detector found: lines in a script the model cannot write come back empty."""
        from PIL import Image

        with Image.open(image) as picture:
            size = picture.size
        try:
            output = self._engine(script)(str(image), return_word_box=True)
        except RecognitionError:
            raise
        except Exception as e:  # noqa: BLE001 - the kind only: a message could quote the page
            raise RecognitionError(f"PaddleOCR could not read the page ({type(e).__name__}).") from None
        return convert(output, size), self._engine(script).found

    def lines(self, image: Path) -> list[dict]:
        """Latin script first. The Latin model cannot write Arabic letters: on an Arabic page most lines it finds come back
        empty or doubtful. Then the page is read as Arabic too, and kept as Arabic if that finds Arabic script."""
        with self._lock:  # one page at a time: the models are shared
            latin, found = self._read("latin", image)
            doubtful = found - sum(l["confidence"] >= DOUBT for l in latin)
            if found and doubtful / found < OTHER_SCRIPT:
                return latin
            arabic, _ = self._read("arabic", image)
            return arabic if arabic_share(" ".join(l["text"] for l in arabic)) > ARABIC_SHARE else latin


def _counting(engine):
    """Makes RapidOCR say how many lines it found on the last page, as `found`. Its result leaves out the lines it could not
    read, so a clean Arabic page looked like a short Latin one, and its deadline was missed (25 December 2026)."""
    detect, engine.found = engine.detect_and_crop, 0

    def counted(*args, **more):
        engine.found = 0  # nothing found is an error in there
        cut, result = detect(*args, **more)
        engine.found = len(cut)
        return cut, result

    engine.detect_and_crop = counted
    return engine


def _box(points, width: int, height: int) -> list[float]:
    xs, ys = [float(p[0]) for p in points], [float(p[1]) for p in points]
    x1, y1, x2, y2 = max(min(xs), 0), max(min(ys), 0), min(max(xs), width), min(max(ys), height)
    return [x1 / width, y1 / height, max(x2 - x1, 0) / width, max(y2 - y1, 0) / height]


def convert(output, size: tuple[int, int]) -> list[dict]:
    """RapidOCR's result as Helo's lines. Its boxes are four corners in pixels: top left, top right, bottom right,
    bottom left. Lines come top to bottom."""
    width, height = size
    if output is None or getattr(output, "boxes", None) is None or output.txts is None:
        return []
    words_of = getattr(output, "word_results", None) or [()] * len(output.txts)
    lines = []
    for corners, text, score, words in zip(output.boxes, output.txts, output.scores, words_of):
        text = str(text).strip()
        if not text:
            continue
        (lx, ly), (rx, ry) = corners[0], corners[1]
        run = (float(rx) - float(lx)) / width
        lines.append({
            "text": text, "confidence": round(float(score), 4), "box": _box(corners, width, height),
            "slope": ((float(ry) - float(ly)) / height) / run if run > 0.05 else 0.0,
            "words": [{"text": str(w[0]), "box": _box(w[2], width, height)} for w in (words or ()) if len(w) >= 3 and str(w[0]).strip()],
        })
    lines.sort(key=lambda l: (round(l["box"][1], 3), l["box"][0]))
    return lines


def install(folder: Path | None = None) -> list[str]:
    """Downloads PaddleOCR's models into models/paddleocr, once, on the owner's command. RapidOCR checks each file's
    SHA-256 against its own list. Reading never downloads."""
    from rapidocr import RapidOCR  # noqa: F401

    engine = Paddle(folder)
    engine.folder.mkdir(parents=True, exist_ok=True)
    engine.available = lambda: (True, "")  # type: ignore[method-assign]  # let RapidOCR fetch what is missing
    for script in ("latin", "arabic"):
        engine._engine(script)  # loading makes RapidOCR fetch the files it needs
    line = engine.folder / "line.png"
    from PIL import Image, ImageDraw, ImageFont

    # The recognisers are only fetched once there is a line to read. An empty picture has none, and left one out on Linux.
    picture = Image.new("RGB", (640, 160), "white")
    ImageDraw.Draw(picture).text((40, 50), "Helo 12.01.2027", fill="black", font=ImageFont.load_default(48))
    picture.save(line)
    try:
        for script in ("latin", "arabic"):
            engine._engine(script)(str(line))
    finally:
        line.unlink(missing_ok=True)
    out = []
    for name, wanted in PADDLE_FILES.items():
        path = engine.folder / name
        if not path.exists():
            raise RecognitionError(f"{name} was not downloaded.")
        if _sha256(path) != wanted:
            path.unlink()
            raise RecognitionError(f"{name} is not the pinned file. It was removed; run install again.")
        out.append(f"{name}: checked")
    return out


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for part in iter(lambda: f.read(1 << 20), b""):
            digest.update(part)
    return digest.hexdigest()


# --- Choosing ---------------------------------------------------------------------------------------------------------

ENGINES = {"paddleocr": Paddle, "apple": Apple}


@lru_cache
def engine(name: str | None = None) -> Engine:
    """The engine that reads pages: HELO_TEXT_RECOGNITION, else the default. An unknown name is an error, not a guess."""
    name = (name or os.environ.get("HELO_TEXT_RECOGNITION") or default()).strip().lower()
    if name not in ENGINES:
        raise RecognitionError(f"Unknown text recognition {name!r}. Choose one of: {', '.join(ENGINES)}.")
    return ENGINES[name]()


if __name__ == "__main__":
    import sys

    if sys.argv[1:] != ["install"]:
        sys.exit("Usage: python -m helo.reading.recognition install")
    for line in install():
        print(line)
