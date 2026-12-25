"""Text recognition behind one switch: Apple's or PaddleOCR, the same lines either way, and never a download by itself."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from helo.reading import pages, recognition
from helo.reading.recognition import Paddle, RecognitionError, convert


@pytest.fixture(autouse=True)
def fresh_choice(monkeypatch):
    recognition.engine.cache_clear()
    monkeypatch.delenv("HELO_TEXT_RECOGNITION", raising=False)
    yield
    recognition.engine.cache_clear()


def output(*lines):
    """What RapidOCR returns: corners in pixels, texts, scores, and the words of each line."""
    return SimpleNamespace(boxes=[l[0] for l in lines], txts=[l[1] for l in lines], scores=[l[2] for l in lines],
                           word_results=[l[3] for l in lines])


def test_paddleocr_lines_have_helos_shape_boxes_from_the_top_left_and_words():
    tilted = [[100, 200], [900, 220], [900, 260], [100, 240]]  # falls 20 px over 800 px
    found = output(
        (tilted, "Bitte zahlen Sie 312,40 €", 0.97, [("Bitte", 0.99, [[100, 200], [180, 200], [180, 240], [100, 240]])]),
        ([[100, 50], [400, 50], [400, 90], [100, 90]], "Finanzamt Musterstadt", 0.99, []),
        ([[0, 0], [10, 0], [10, 5], [0, 5]], "  ", 0.9, []),
    )
    lines = convert(found, (1000, 2000))
    assert [l["text"] for l in lines] == ["Finanzamt Musterstadt", "Bitte zahlen Sie 312,40 €"]  # top to bottom, empty dropped
    first, second = lines
    assert first["box"] == [0.1, 0.025, 0.3, 0.02] and first["slope"] == 0 and first["words"] == []
    assert second["box"] == pytest.approx([0.1, 0.1, 0.8, 0.03]) and second["confidence"] == 0.97
    assert second["slope"] == pytest.approx((20 / 2000) / 0.8)  # as Apple's: fall per page width
    assert second["words"] == [{"text": "Bitte", "box": pytest.approx([0.1, 0.1, 0.08, 0.02])}]


def test_boxes_reaching_past_the_page_are_kept_inside_it():
    [line] = convert(output(([[-5, -5], [1100, -5], [1100, 30], [-5, 30]], "Kopf", 0.9, [])), (1000, 1000))
    assert line["box"] == [0.0, 0.0, 1.0, 0.03]


def test_nothing_found_is_no_lines():
    assert convert(None, (10, 10)) == [] and convert(SimpleNamespace(boxes=None, txts=None, scores=None), (10, 10)) == []


def lines_of(*texts, confidence=0.95):
    return [{"text": t, "confidence": confidence, "box": [0, 0, 1, 0.1], "slope": 0, "words": []} for t in texts]


def test_a_latin_page_is_read_once(monkeypatch):
    calls = []
    def read(script, image):
        calls.append(script)
        return lines_of("Mahnbescheid", "Geschäftsnummer 26-1234567"), 2
    engine = Paddle()
    monkeypatch.setattr(engine, "_read", read)
    assert [l["text"] for l in engine.lines(Path("page.png"))] == ["Mahnbescheid", "Geschäftsnummer 26-1234567"]
    assert calls == ["latin"]


def test_a_page_whose_lines_the_latin_model_cannot_write_is_read_as_arabic(monkeypatch):
    def read(script, image):
        if script == "latin":
            return lines_of("Invented sample 1/1"), 9  # nine lines found, eight came back empty
        return lines_of("مدرسة النور النموذجية", "يرجى إرسال الوثيقة"), 9
    engine = Paddle()
    monkeypatch.setattr(engine, "_read", read)
    assert [l["text"] for l in engine.lines(Path("page.png"))] == ["مدرسة النور النموذجية", "يرجى إرسال الوثيقة"]


def test_a_poor_latin_photo_stays_latin_when_arabic_finds_no_arabic(monkeypatch):
    def read(script, image):
        return (lines_of("Rechnung", "Betrag", confidence=0.4), 4) if script == "latin" else (lines_of("Rechnung"), 4)
    engine = Paddle()
    monkeypatch.setattr(engine, "_read", read)
    assert [l["text"] for l in engine.lines(Path("page.png"))] == ["Rechnung", "Betrag"]


def test_missing_models_are_an_error_and_never_a_download(tmp_path, monkeypatch):
    engine = Paddle(tmp_path)
    ok, why = engine.available()
    assert not ok and "install" in why
    with pytest.raises(RecognitionError, match="missing"):
        engine._engine("latin")
    assert list(tmp_path.iterdir()) == []  # nothing was fetched


def test_the_engine_is_chosen_by_setting_and_an_unknown_one_is_refused(monkeypatch):
    monkeypatch.setenv("HELO_TEXT_RECOGNITION", "PaddleOCR")
    assert recognition.engine().id == "paddleocr"
    recognition.engine.cache_clear()
    monkeypatch.setenv("HELO_TEXT_RECOGNITION", "apple")
    assert recognition.engine().id == "apple"
    recognition.engine.cache_clear()
    monkeypatch.setenv("HELO_TEXT_RECOGNITION", "tesseract")
    with pytest.raises(RecognitionError, match="Unknown text recognition 'tesseract'"):
        recognition.engine()


def test_without_a_setting_a_mac_uses_apples_and_other_computers_paddleocr(monkeypatch):
    monkeypatch.setattr(recognition.mac, "supported", lambda: True)
    assert recognition.engine().id == "apple"
    recognition.engine.cache_clear()
    monkeypatch.setattr(recognition.mac, "supported", lambda: False)
    assert recognition.engine().id == "paddleocr"


def test_pages_read_by_one_engine_are_never_taken_for_anothers(monkeypatch):
    monkeypatch.setenv("HELO_TEXT_RECOGNITION", "apple")
    assert pages.index_name() == pages.INDEX  # the name pages always had, so nothing is read again
    recognition.engine.cache_clear()
    monkeypatch.setenv("HELO_TEXT_RECOGNITION", "paddleocr")
    assert pages.index_name() == pages.INDEX.replace(".json", "-paddleocr-2.json")


def test_every_engine_names_its_version_for_the_reading():
    assert recognition.Paddle().version() == recognition.PADDLE_VERSION
    assert recognition.Apple().version().startswith("apple-vision@macOS-")
    assert all(len(v) == 64 for v in recognition.PADDLE_FILES.values())  # every model pinned


def test_lines_that_could_not_be_read_are_counted_too():
    """RapidOCR leaves them out of its result. Uncounted, a clean Arabic page passed for a Latin one."""
    from rapidocr import RapidOCR

    assert callable(RapidOCR.detect_and_crop)  # an update that renames it must not go unnoticed

    class Library:
        def detect_and_crop(self, lines):
            if not lines:
                raise ValueError
            return ["cut"] * lines, "boxes"

    engine = recognition._counting(Library())
    assert engine.detect_and_crop(12) == (["cut"] * 12, "boxes") and engine.found == 12
    with pytest.raises(ValueError):
        engine.detect_and_crop(0)
    assert engine.found == 0
