"""Ticked boxes and filled-in fields. Every form is drawn here and invented."""

import random
from datetime import date

import pytest
from PIL import Image, ImageDraw, ImageFilter

from helo.reading.check import check
from helo.reading.explain import facts_for_model
from helo.reading.extract import FORM_NOTE, INSTRUCTIONS, SCHEMA, _form
from helo.reading.forms import EMPTY, TICKED, UNCLEAR, choices, find_boxes, put_back
from helo.reading.pages import Page
from helo.reading.render import render

W, H = 1556, 2200


def sheet(*boxes, mark="cross", width=2):
    """An empty page with boxes at (x, y, side, ticked)."""
    image = Image.new("RGB", (W, H), "white")
    pen = ImageDraw.Draw(image)
    for x, y, side, ticked in boxes:
        pen.rectangle((x, y, x + side, y + side), outline="black", width=width)
        if ticked and mark == "cross":
            pen.line((x + 4, y + 4, x + side - 4, y + side - 4), fill="black", width=3)
            pen.line((x + side - 4, y + 4, x + 4, y + side - 4), fill="black", width=3)
        elif ticked:  # a tick by hand that leaves the box
            pen.line((x + 4, y + side // 2, x + side // 2, y + side - 4, x + side + 14, y - 12), fill=(20, 30, 140), width=4, joint="curve")
    return image


def signs(image):
    return [b["sign"] for b in sorted(find_boxes(image), key=lambda b: (round(b["box"][1], 2), b["box"][0]))]


ROWS = [(200, 300, 24, True), (200, 400, 24, False), (200, 500, 34, True), (200, 600, 34, False), (200, 700, 44, True), (200, 800, 44, False)]
WANTED = [TICKED, EMPTY] * 3


@pytest.mark.parametrize("mark", ["cross", "by hand"])
def test_boxes_of_all_usual_sizes(mark):
    assert signs(sheet(*ROWS, mark=mark)) == WANTED


def test_boxes_on_a_photo():
    """Turned a little, unevenly lit, slightly blurred and grainy."""
    image = sheet(*ROWS).rotate(1.5, fillcolor="white", resample=Image.BICUBIC).filter(ImageFilter.GaussianBlur(0.8))
    light = Image.linear_gradient("L").resize(image.size).point(lambda v: 130 + v * 125 // 255)
    image = Image.composite(image, Image.new("RGB", image.size, "black"), light)
    image = Image.blend(image, Image.effect_noise(image.size, 14).convert("RGB"), 0.05)
    assert signs(image) == WANTED


def test_what_is_no_choice():
    characters = sheet(*[(200 + i * 34, 300, 30, False) for i in range(8)])  # one box per letter, side by side
    assert signs(characters) == []
    image = sheet()
    pen, rng = ImageDraw.Draw(image), random.Random(1)
    for i in range(29):  # a QR code has three square frames
        for j in range(29):
            if rng.random() < 0.5:
                pen.rectangle((900 + i * 6, 300 + j * 6, 905 + i * 6, 305 + j * 6), fill="black")
    for x, y in ((900, 300), (900 + 22 * 6, 300), (900, 300 + 22 * 6)):
        pen.rectangle((x - 6, y - 6, x + 47, y + 47), fill="white")
        pen.rectangle((x, y, x + 41, y + 41), outline="black", width=6)
        pen.rectangle((x + 12, y + 12, x + 29, y + 29), fill="black")
    pen.rectangle((0, 1000, 700, 1200), fill=(20, 60, 120))  # a coloured area
    assert signs(image) == []


def test_a_blackened_box_is_unclear():
    image = sheet((200, 300, 30, False))
    ImageDraw.Draw(image).rectangle((202, 302, 228, 328), fill="black")
    assert signs(image) == [UNCLEAR]


def words(text, y, x=0.2, step=0.1):
    parts = [{"text": t, "box": [x + i * step, y, 0.06, 0.012]} for i, t in enumerate(text.split())]
    return {"text": text, "confidence": 1.0, "words": parts, "box": [x, y, len(parts) * step, 0.012]}


def sign(kind, x, y):
    return {"sign": kind, "box": [x, y, 0.018, 0.012]}


def test_signs_stand_before_their_words():
    right = put_back([words("Reparatur? Ja Nein", 0.1)], [sign(TICKED, 0.275, 0.1), sign(EMPTY, 0.375, 0.1)], [])
    left = put_back([words("Reparatur? Ja Nein", 0.1)], [sign(TICKED, 0.37, 0.1), sign(EMPTY, 0.47, 0.1)], [])
    assert right[0]["text"] == left[0]["text"] == "Reparatur? ☒ Ja ☐ Nein"


def test_an_ordinary_line_stays_as_it_was():
    line = words("Sehr geehrte Frau Beispiel", 0.1) | {"text": "Sehr  geehrte Frau Beispiel"}
    assert put_back([line], [sign(TICKED, 0.2, 0.5)], [])[0]["text"] == "Sehr  geehrte Frau Beispiel"


def test_a_number_in_a_box_is_a_value_not_a_tick():
    line = words("Steuerklasse 1", 0.1)
    assert put_back([line], [sign(TICKED, 0.32, 0.1) | {"box": [0.31, 0.098, 0.05, 0.016]}], [])[0]["text"] == "Steuerklasse 1"


def test_choices_keep_question_answer_and_place():
    line = "Reparatur? ☒ Ja ☐ Nein ☒? Teilweise"
    assert [(s, t) for s, t, *_ in choices(line)] == [(TICKED, "Ja"), (EMPTY, "Nein"), (UNCLEAR, "Teilweise")]
    assert all(line[a:b] == t for _, t, a, b in choices(line))


# --- A fillable PDF --------------------------------------------------------------------------------

def fillable() -> bytes:
    """A text field, a field without a drawing, a ticked and an empty box, a typed note and a hidden field."""
    def stream(head, body):
        return f"<<{head}/Length {len(body)}>>stream\n{body}\nendstream"

    rows = [(760, "Schadensmeldung Muster, Beispiel GmbH, Musterstadt"), (730, "Reparatur in Euro:"), (700, "Sturz"),
            (670, "Zusammenstoss mit einem Auto"), (640, "Antwort bis:"), (610, "Notiz:"), (580, "Dieses Formular ist erfunden und dient nur dem Test.")]
    fonts = "/Resources<</Font<</F 5 0 R>>>>"
    look, field = "/Type/XObject/Subtype/Form/BBox", "/Type/Annot/Subtype/Widget/F 4/P 3 0 R"
    frame = "0.5 0.5 13 13 re S"
    objects = [
        "<</Type/Catalog/Pages 2 0 R/AcroForm<</Fields[6 0 R 8 0 R 11 0 R 12 0 R 15 0 R]/DR<</Font<</F 5 0 R>>>>>>>>", "<</Type/Pages/Kids[3 0 R]/Count 1>>",
        f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R{fonts}/Annots[6 0 R 8 0 R 11 0 R 12 0 R 13 0 R 15 0 R]>>",
        stream("", "\n".join(f"BT /F 11 Tf 70 {y} Td ({t}) Tj ET" for y, t in rows)), "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
        f"<<{field}/FT/Tx/T(a)/V(1.860,00)/DA(/F 11 Tf 0 g)/Rect[250 725 350 742]/AP<</N 7 0 R>>>>",
        stream(f"{look}[0 0 100 17]{fonts}", "BT /F 11 Tf 0 g 2 5 Td (1.860,00) Tj ET"),
        f"<<{field}/FT/Btn/T(b)/V/Yes/AS/Yes/Rect[250 697 264 711]/AP<</N<</Yes 9 0 R/Off 10 0 R>>>>>>",
        stream(f"{look}[0 0 14 14]", frame + " 2 2 m 12 12 l S 2 12 m 12 2 l S"), stream(f"{look}[0 0 14 14]", frame),
        f"<<{field}/FT/Btn/T(c)/V/Off/AS/Off/Rect[250 667 264 681]/AP<</N<</Yes 9 0 R/Off 10 0 R>>>>>>",
        f"<<{field}/FT/Tx/T(d)/V(31.12.2026)/DA(/F 11 Tf 0 g)/Rect[250 635 350 652]>>",
        "<</Type/Annot/Subtype/FreeText/F 4/Contents(per Einschreiben)/DA(/F 11 Tf 0 g)/Rect[250 605 370 622]/AP<</N 14 0 R>>>>",
        stream(f"{look}[0 0 120 17]{fonts}", "BT /F 11 Tf 0 g 2 5 Td (per Einschreiben) Tj ET"),
        "<</Type/Annot/Subtype/Widget/F 2/P 3 0 R/FT/Tx/T(e)/V(verborgen)/DA(/F 11 Tf 0 g)/Rect[70 500 270 520]>>"]
    out, places = "%PDF-1.7\n", []
    for i, o in enumerate(objects, 1):
        places.append(len(out))
        out += f"{i} 0 obj{o}endobj\n"
    start = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n" + "".join(f"{p:010d} 00000 n \n" for p in places)
    return (out + f"trailer<</Size {len(objects) + 1}/Root 1 0 R>>\nstartxref\n{start}\n%%EOF").encode("latin-1")


def test_the_entries_of_a_fillable_pdf_are_read(tmp_path):
    (tmp_path / "form.pdf").write_bytes(fillable())
    p = render(tmp_path / "form.pdf", tmp_path, 1)[0]
    text = [l["text"] for l in put_back(p["lines"], p["signs"], p["filled"], False)]
    assert "Reparatur in Euro: 1.860,00" in text and "Antwort bis: 31.12.2026" in text and "Notiz: per Einschreiben" in text
    assert "☒ Sturz" in text and "☐ Zusammenstoss mit einem Auto" in text
    assert "verborgen" not in " ".join(text) and p["text_from"] == "file"


# --- What the checks make of it --------------------------------------------------------------------

FORM = """Beispiel Handel GmbH
Musterstadt, 03.12.2026
Wie entstand der Schaden am Rad?
☐ Zusammenstoß mit einem Auto
☒ Sturz vom 17.09.2026
Wurde eine Reparatur bezahlt? ☒ Ja ☐ Nein
☐ Ich widerspreche bis zum 31.01.2027
☒? Ich bitte um Rückruf"""


def checked():
    lines = [{"text": t, "confidence": 1.0, "box": [0.1, i / 50, 0.8, 0.02]} for i, t in enumerate(FORM.split("\n"))]
    raw = {"type": "other", "sender": "Beispiel Handel GmbH", "recipient": "", "printed_date": "03.12.2026", "amounts": [], "request": "",
           "deadlines": [{"action": "object", "when": "bis zum 31.01.2027", "source_text": "Ich widerspreche bis zum 31.01.2027"}]}
    return check(raw, [Page(1, "page-1.jpg", 100, 100, lines, "file")], date(2026, 12, 7), None)


def test_ticked_answers_become_facts_with_their_question():
    out = checked()
    found = {(f["detail"], f["value"]): f["certain"] for f in out["facts"] if f["kind"] == "choice"}
    assert found == {("Wie entstand der Schaden am Rad?", "Sturz vom 17.09.2026"): True, ("Wurde eine Reparatur bezahlt?", "Ja"): True,
                     ("Wurde eine Reparatur bezahlt?", "Ich bitte um Rückruf"): False}
    told = facts_for_model(out)
    assert "Wurde eine Reparatur bezahlt? Ja" in told and "Rückruf" not in told and "mit einem Auto" not in told
    assert out["needs_confirmation"]


def test_a_date_next_to_an_empty_box_is_never_certain():
    assert [(d["date"], d["certain"]) for d in checked()["deadlines"]] == [("2027-01-31", False)]


def test_the_model_hears_about_boxes_only_when_there_are_some():
    assert _form(FORM) == FORM_NOTE and _form("Sehr geehrte Frau Beispiel") == "" and "☒" not in INSTRUCTIONS + str(SCHEMA)


def test_wages_on_a_certificate_are_not_to_be_paid():
    def details(text):
        lines = [{"text": t, "confidence": 1.0, "box": [0.1, i / 50, 0.8, 0.02]} for i, t in enumerate(text.split("\n"))]
        raw = {"type": "other", "sender": "Beispiel Handel GmbH", "recipient": "", "printed_date": "03.12.2026", "deadlines": [], "request": "",
               "amounts": [{"kind": "payment_due", "amount": "1.860,00 €", "source_text": "1.860,00 €"}]}
        return [f["detail"] for f in check(raw, [Page(1, "p", 100, 100, lines, "file")], date(2026, 12, 7), None)["facts"] if f["kind"] == "amount"]

    start = "Beispiel Handel GmbH\nMusterstadt, 03.12.2026\n"
    assert details(start + "Wurde eine Reparatur bezahlt? ☒ Ja\nWert der Reparatur: 1.860,00 €") == ["other"]
    assert details(start + "Bitte überweisen Sie 1.860,00 €") == ["payment_due"]


def test_thick_letters_are_no_boxes():
    """A grey word printed sideways along the edge, as on sample documents."""
    image = sheet()
    pen = ImageDraw.Draw(image)
    for i in range(6):
        pen.rounded_rectangle((40, 300 + i * 60, 84, 344 + i * 60), radius=16, outline=(185, 185, 185), width=11)
    assert signs(image) == []


def test_boxes_on_a_photo_without_any_tick_are_reported():
    def open_questions(text, text_from):
        lines = [{"text": t, "confidence": 1.0, "box": [0.1, i / 50, 0.8, 0.02]} for i, t in enumerate(text.split("\n"))]
        raw = {"type": "other", "sender": "Beispiel GmbH", "recipient": "", "printed_date": "03.12.2026", "deadlines": [], "request": "", "amounts": []}
        facts = check(raw, [Page(1, "p", 100, 100, lines, text_from)], date(2026, 12, 7), None)["facts"]
        return [f["detail"] for f in facts if f["kind"] == "choice" and f["value"] is None]

    form = "Beispiel GmbH\n03.12.2026\n1. Gab es Zeugen? X Ja ☐ Nein\n2. Gab es eine Prämie? ☒ Ja ☐ Nein\n3. Wie entstand es?\n☐ Zusammenstoß\n☐ Sturz\nMit freundlichen Grüßen"
    assert open_questions(form, "image") == ["1. Gab es Zeugen? X Ja", "3. Wie entstand es?"]
    assert open_questions(form, "file") == []  # there the boxes are drawn exactly, so an empty one is empty


# --- Boxes that text recognition merged with the word beside them (found with hand-drawn ticks) ----------------

def _word(text, x, w, y=0.5, h=0.016):
    return {"text": text, "box": [x, y, w, h]}


def _line(*words):
    from helo.reading.forms import _union
    return {"text": " ".join(w["text"] for w in words), "confidence": 1.0, "box": _union([w["box"] for w in words]), "words": list(words)}


def _sign(sign, x, y=0.5015, w=0.018, h=0.013, corners=True):
    return {"sign": sign, "box": [x, y, w, h], "corners": corners}


def test_a_box_merged_with_its_word_is_kept_beside_another_box():
    from helo.reading.forms import put_back
    line = _line(_word("Corporation", 0.23, 0.1), _word("Partnership", 0.398, 0.12))
    out = put_back([line], [_sign("☐", 0.2), _sign("☒", 0.4)], [])
    assert out[0]["text"] == "☐ Corporation ☒ Partnership"


def test_a_letter_in_a_heading_is_no_box():
    from helo.reading.forms import put_back
    heading, row = _line(_word("ONBOARDING", 0.25, 0.21, 0.1, 0.02)), _line(_word("Yes", 0.23, 0.04), _word("No", 0.33, 0.03))
    signs = [_sign("☒", 0.257, 0.103), _sign("☐", 0.2), _sign("☒", 0.3)]
    assert [l["text"] for l in put_back([heading, row], signs, [])] == ["ONBOARDING", "☐ Yes ☒ No"]
    beside = [_sign("☒", 0.235, corners=False), _sign("☐", 0.2)]  # a round letter in the row of a box
    assert put_back([_line(_word("Other", 0.23, 0.06))], beside, [])[0]["text"] == "☐ Other"


def test_an_empty_box_read_as_a_letter_is_still_a_box():
    from helo.reading.forms import put_back
    line = _line(_word("U", 0.2, 0.018), _word("LLC", 0.23, 0.04))
    assert put_back([line], [_sign("☐", 0.2)], [])[0]["text"] == "☐ LLC"
    assert put_back([line], [_sign("☒", 0.2)], [])[0]["text"] == "U LLC"  # a field with a letter in it


def test_signs_without_words_do_not_move_to_the_question():
    from helo.reading.forms import put_back
    line = _line(_word("Really?", 0.05, 0.1))
    assert put_back([line], [_sign("☐", 0.2), _sign("☒", 0.3)], [])[0]["text"] == "Really? ☐ ☒"


def test_letters_do_not_vouch_for_each_other():
    """The "B" of a residence permit let the "D" of the next word pass as a box."""
    from helo.reading.forms import put_back
    line = _line(_word("Bewilligung", 0.1, 0.1), _word("B", 0.22, 0.018), _word("Damit", 0.25, 0.06))
    for recognised in (True, False):
        assert put_back([line], [_sign("☒", 0.22), _sign("☒", 0.251)], [], recognised)[0]["text"] == "Bewilligung B Damit"


def test_a_filled_field_beside_no_line_becomes_a_line_of_its_own():
    # Found on 19 December 2026 with a public sample notice from a PDF: a filled-in field far from any printed line
    # became a line without text, and reading the whole letter failed with KeyError.
    above, below = words("Bescheid über Leistungen", 0.1), words("Mit freundlichen Grüßen", 0.6)
    lone = {"text": "3", "box": [0.6, 0.35, 0.004, 0.012]}  # one digit: narrower than half its height
    for recognised in (True, False):
        out = put_back([above, below], [], [lone], recognised=recognised)
        assert [l["text"] for l in out] == ["Bescheid über Leistungen", "3", "Mit freundlichen Grüßen"]
