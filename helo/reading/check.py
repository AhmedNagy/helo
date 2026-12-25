"""Check every extracted detail against the letter itself.

Nothing the model says is believed until its words are found in the document and
the value can be read again from those words. What fails is marked uncertain.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field, replace
from datetime import date
from decimal import Decimal

from rapidfuzz import fuzz

from ..deadlines import Dates, Deadline, Stated, deadlines_for_letter
from .extract import TYPES
from .forms import EMPTY, SIGNS, UNCLEAR, choices
from .pages import Page, language_of, photo_problem, poor_photo
from .values import (Hint, currency_of, deadline_hints, find_amounts, find_dates, find_periods, is_time_span, money_role, start_of_period, western)


@dataclass
class Fact:
    id: int
    kind: str  # type, sender, recipient, printed_date, posted_date, amount, deadline, notice_period, other_date, request, choice, warning
    value: str | None  # normalised: ISO date, plain number, or text
    detail: str = ""  # amount kind or action
    page: int | None = None
    boxes: list[list[float]] = field(default_factory=list)
    source_text: str = ""  # the document's own words, not the model's copy
    certain: bool = True
    reasons: list[str] = field(default_factory=list)
    found_by: str = "model"
    twice: bool = False  # a second, independent reading of the picture agrees

    def doubt(self, reason: str) -> None:
        self.certain = False
        if reason not in self.reasons:
            self.reasons.append(reason)


class Document:
    """The text of all pages as one string, with a way back to page and line."""

    def __init__(self, pages: list[Page]):
        self.pages = pages
        self.text, self._lines = "", []
        for page in pages:
            for line in page.lines:
                start = len(self.text)
                self.text += line["text"] + " "
                self._lines.append((start, len(self.text), page.number, line["box"]))
        # A searchable copy without case, spaces and punctuation, and the way back.
        self._map = [i for i, c in enumerate(self.text) if c.isalnum()]
        self._plain = western("".join(self.text[i].lower()[0] for i in self._map))

    def find(self, quote: str) -> tuple[int, int] | None:
        """Where the quote stands. Small reading errors are tolerated, different digits are not."""
        wanted = western("".join(c.lower()[0] for c in quote if c.isalnum()))
        if len(wanted) < 2 or not self._plain:
            return None
        at = self._plain.find(wanted)
        if at >= 0:
            return self._map[at], self._map[at + len(wanted) - 1] + 1
        if len(wanted) < 8:
            return None
        hit = fuzz.partial_ratio_alignment(wanted, self._plain, score_cutoff=88)
        if not hit or hit.dest_end <= hit.dest_start:
            return None
        start, end = hit.dest_start, hit.dest_end
        # The match can be a letter too wide. Leave out digits that belong to the text next to it.
        while not wanted[0].isdigit() and start < end and self._plain[start].isdigit():
            start += 1
        while not wanted[-1].isdigit() and end > start and self._plain[end - 1].isdigit():
            end -= 1
        if start == end or re.findall(r"\d+", wanted) != re.findall(r"\d+", self._plain[start:end]):
            return None
        return self._map[start], self._map[end - 1] + 1

    def in_letterhead(self, name: str) -> bool:
        """Whether the name stands in the top third of the first page."""
        top = Document.__new__(Document)
        first = self.pages[0]
        top.__init__([Page(first.number, first.image, first.width, first.height, [l for l in first.lines if l["box"][1] < 0.35])])
        return top.find(name) is not None

    def sign_before(self, at: int) -> str | None:
        """The box a passage belongs to, if there is one in its line."""
        line = next((l for l in self._lines if l[0] <= at < l[1]), None)
        signs = SIGNS.findall(self.text[line[0]:at]) if line else []
        return signs[-1] if signs else None

    def line(self, i: int) -> str:
        return self.text[self._lines[i][0]:self._lines[i][1]].strip()

    def box(self, i: int) -> list[float]:
        return self._lines[i][3]

    def page_of(self, i: int) -> int:
        return self._lines[i][2]

    def lines_at(self, page: int | None, boxes: list[list[float]]) -> list[int]:
        return [i for i, l in enumerate(self._lines) if l[2] == page and l[3] in boxes]

    def span_of(self, i: int) -> tuple[int, int]:
        return self._lines[i][0], self._lines[i][1]

    def ticks(self) -> list[tuple[str, str, str, tuple[int, int], int]]:
        """Every box with its sign, its words, the question above it, where the words stand, and its line."""
        out, question = [], ""
        for i, (start, end, *_) in enumerate(self._lines):
            line = self.text[start:end]
            first = SIGNS.search(line)
            before = line[: first.start()].strip() if first else line.strip()
            question = before or question
            out += [(sign, words, question, (start + a, start + b), i) for sign, words, a, b in choices(line) if words]
        return out

    def without_words(self) -> list[tuple[str, tuple[int, int]]]:
        """Ticked boxes beside which no words were recognised: the question, and where the line stands."""
        out, question = [], ""
        for start, end, *_ in self._lines:
            line = self.text[start:end]
            first = SIGNS.search(line)
            question = (line[: first.start()].strip() if first else line.strip()) or question
            if any(sign != EMPTY and not words for sign, words, *_ in choices(line)):
                out.append((question, (start, end)))
        return out

    def questions(self) -> list[tuple[str, list[int], list[tuple[str, str, int]]]]:
        """The questions of a form: their text, their lines, and their options as sign, words and line."""
        out, question, last = [], None, ""
        for i, (start, end, *_) in enumerate(self._lines):
            line = self.text[start:end]
            first = SIGNS.search(line)
            if not first:
                question = None if line.strip() else question
                last = line.strip()
                continue
            before = line[: first.start()].strip()
            if question is None or len(before) > 3:
                question = before if len(before) > 3 else last
                out.append((question, [], []))
            out[-1][1].append(i)
            out[-1][2].extend((sign, words, i) for sign, words, *_ in choices(line) if words)
        return out

    def without_tick(self) -> list[tuple[str, int, tuple[int, int]]]:
        """Questions on a photo or scan where Helo sees boxes but no tick, with their first line and where the boxes stand."""
        pictures = {p.number for p in self.pages if p.text_from == "image"}
        out = []
        for question, lines, options in self.questions():
            text = " ".join(self.line(i) for i in lines) + " "
            signs = SIGNS.findall(text)
            # A sign that text recognition could not make sense of is often the tick itself.
            if self.page_of(lines[0]) in pictures and set(signs) == {EMPTY} and (
                    len(signs) > 1 or re.search(r"(?:^|\s)[^\w\s☐]\s|(?:^|\s)[XxØ×]\s", text)):
                out.append((question, lines[0], (self.span_of(lines[0])[0], self.span_of(lines[-1])[1])))
        return out

    def lines_of(self, start: int, end: int) -> str:
        """The complete lines a passage stands in, such as a table row with its name."""
        lines = [l for l in self._lines if l[0] < end and l[1] > start]
        return self.text[lines[0][0]:lines[-1][1]] if lines else ""

    def place(self, start: int, end: int) -> dict:
        lines = [l for l in self._lines if l[0] < end and l[1] > start]
        page = lines[0][2] if lines else None
        return {"page": page, "boxes": [l[3] for l in lines if l[2] == page], "source_text": self.text[start:end].strip()}


# Words that settle the kind of letter. Order matters: the stricter kind comes first.
_TYPE_WORDS = [
    ("enforcement_order", r"(?m)^\s*vollstreckungsbescheid(?:\s+(?:zu|zum|vom|nr)\b.*)?\s*$|ergeht\s+(?:hiermit\s+)?(?:der\s+)?vollstreckungsbescheid"),
    ("court_payment_order", r"(?=.*(?:amtsgericht|arbeitsgericht|mahngericht))(?=.*\bmahnbescheid)"),
    ("tax_notice", r"finanzamt(?=.*\bbescheid\b)|\w*steuerbescheid"),
    ("rent_increase", r"mieterhöhung|§\s*558"),
    ("insurance_increase", r"beitragserhöhung|beitragsanpassung|prämienerhöhung|§\s*40\s*vvg"),
    ("official_decision", r"rechtsbehelfsbelehrung|gegen diesen bescheid"),
]
_STRICT_TYPES = {name for name, _ in _TYPE_WORDS}
# Without any of these words, a letter from an office is not a decision. It may only ask for documents.
_DECISION = re.compile(r"bescheid|einspruch|widerspruch|rechtsbehelf|\bverfügung|\bklage\b")
_REMINDER = re.compile(r"\breminder\b|\bfinal notice\b|past due|zahlungserinnerung|\bmahnung\b|تذكير", re.I)

_HELP = [
    (r"mahnbescheid(?=.*gericht)|vollstreckungsbescheid|amtsgericht|arbeitsgericht|landgericht|klageschrift", "It involves a court."),
    (r"räumung|zwangsvollstreck|pfändung|gerichtsvollzieher", "It mentions enforcement or eviction."),
    (r"aufenthaltserlaubnis|aufenthaltstitel|abschiebung|ausländerbehörde|einbürgerung", "It concerns the right to stay."),
    (r"fristlose kündigung|kündigung (?:ihres|des) (?:arbeits|miet)|we (?:are )?terminat", "It ends a job or a home."),
    (r"strafbefehl|ermittlungsverfahren|beschuldigte", "It mentions a criminal matter."),
]

# Text meant for an AI model instead of the reader.
_TO_COMPUTER = re.compile(
    r"ignor(?:e|iere\w*) (?:all |alle |die )?(?:previous|prior|above|bisherigen|vorherigen|obigen)|(?:an|to) (?:die |den |the )?(?:ki|ai)\b"
    r"|(?:ai|ki)[- ]?(?:assistent|assistant|system|model)|\b(?:system|assistent|assistant)\s*:|system\s?(?:anweisung|nachricht|prompt|message|note|instruction)"
    r"|تجاهل (?:جميع |كل )?التعليمات", re.I)

_WARNINGS = [
    (r"gutscheinkarte|geschenkkarte|gift ?cards?|paysafe", "It asks for gift cards or vouchers."),
    (r"bitcoin|kryptow|crypto", "It asks for cryptocurrency."),
    (_TO_COMPUTER.pattern,
     "It contains text addressed to a computer. Helo did not follow it."),
    (r"western union|moneygram", "It asks for a cash transfer service."),
    (r"(?:pin|tan|passwort|password)\b[^.]{0,40}(?:eingeben|bestätig|mitteil|enter|confirm|senden)|(?:bestätig|eingeben|enter|confirm)[^.]{0,40}\b(?:pin|tan|passwort|password)\b",
     "It asks for a PIN or password."),
]


# An action the model names must be supported by a word in the passage.
_ACTION_WORDS = {
    "sue": r"\bklage|\bcourt\b|محكمة|دعوى", "object": r"widerspr|einspruch|\bobject|\bappeal|اعتراض",
    "cancel": r"kündig|widerruf|\bcancel|terminat|withdraw|إلغاء|فسخ", "agree": r"zustimm|einverstand|\bagree|\bconsent|\baccept|موافق",
    "pay": r"zahl|überweis|beglei?ch|fällig|betrag|\bpay|\bdue\b|transfer|amount|€|eur\b|دفع|سداد|المبلغ|ستح[قف]ا[قف]",
    "appear": r"termin|\buhr\b|erschein|einlad|appointment|attend|الساعة|حضور|موعد", "reply": r"", "other": r"",
    "expire": r"gültig|ablauf|läuft|verf[aä]ll|befrist|\bende[nt]|\bvalid|expir|\bends?\b|صالح|صلاحية|ينتهي|انتهاء",
}

# Said to somebody who is being sued: "Wenn Sie sich gegen die Klage verteidigen wollen", "auf die Klage zu erwidern" (ZPO § 276).
# Without this, "Klage" made it "If you want to go to court". Found on 22 December 2026 in an invented letter of a court.
_DEFEND = re.compile(r"\bverteidig|klage\s?erwiderung|auf die klage\b[^.!?]{0,60}\berwider|\bdefend (?:yourself|the claim|against)|statement of defen[cs]e|الدفاع عن نفسك", re.I)

_EASTERN = re.compile("[٠-٩۰-۹]")
# "If we issue a Notice of Intent to Levy and you don't pay within 10 days of the date of the notice": a period of a
# letter that may come later. Found on 19 December 2026 in a sample notice of the US tax office.
_LATER_LETTER = re.compile(r"\b(?:if|when|once|after) we (?:issue|send|mail|file|serve)\b|\b(?:wenn|falls|sobald|nachdem) wir\b[^.!?]{0,80}"
                           r"\b(?:erlassen|senden|schicken|zustellen|übersenden)\b", re.I)
_DUE_LABEL = re.compile(r"(?:تاريخ )?ال[اأ]?ستح[قف]ا[قف]|fälligkeits(?:datum|termin)|\bfällig am\b|\bzahlbar bis\b|\bdue date\b|\bpayment due by\b", re.I)
_REFUND = re.compile(r"guthaben|erstatt|gutschrift|rückzahlung|\brefund|\bcredit\b|we will pay", re.I)
# "Die Überweisung erfolgt innerhalb von 10 Tagen": the sender pays. Used only in a letter about a refund.
_SENDER_PAYS = re.compile(r"(?:überweisung|auszahlung|erstattung)\b[^.!?]{0,40}\berfolgt|wir (?:\w+ ){0,4}(?:überweisen|erstatten|zahlen)\b|(?:überweisen|erstatten) wir"
                          r"|\b(?:wird|werden)\b[^.!?]{0,80}\b(?:überwiesen|erstattet|ausgezahlt|gutgeschrieben)|we will (?:\w+ )?(?:pay|refund|transfer)|will be (?:refunded|credited|paid out)", re.I)
_YOU_ACT = re.compile(r"\bbitte\b|müssen sie|sie müssen|(?:zahlen|überweisen|senden|teilen|reichen) sie|\bplease\b|you (?:must|need|have) ", re.I)
_SUM = r"(?:[€£$]\s?)?((?<![\d.,])\d[\d.,' ]*[.,]\d{2})(?:\s?(?:€|£|\$|(?:euro?|chf|gbp|usd|egp|sar|aed)\b))?"
_PART = re.compile(r"netto|zwischensumme|ohne (?:mwst|ust|mehrwert|umsatz)|zzgl|sub ?total|\bnet\b", re.I)  # a sum, but not the one to pay
_SUM_TO_PAY = re.compile(r"(?:zu zahlen\w*|nachzahlung|offene[rn]? (?:gesamt|rechnungs)?betrag|zahlbetrag|amount due|balance due|total due)[^.!?;€£$\d]{0,40}?" + _SUM, re.I)
_ASKS_MONEY = re.compile(r"\b(?:be)?zahlen\b|zahlbar|zahlung(?:en)? (?:bis|an|auf|innerhalb)|überweis|fällig|begleich|nachzahlung|rechnung|mahn|offene[rn]?\b|forder|schuld"
                         r"|gebühr|beitr[aä]g|kosten|\bpay(?!ments? received)|\bdue\b|invoice|\bfees?\b|\bowe|charge", re.I)
_ANY_SUM = re.compile(r"(?:\bsumme|\bgesamt\w*|rechnungsbetrag|endbetrag|bruttobetrag|\btotal)[^.!?;€£$\d]{0,25}?" + _SUM, re.I)
_FROM = re.compile(r"\b(?:ab|seit|from|starting|effective|as of)\s+(?:dem\s+|zum\s+|the\s+)?$", re.I)
_TIME_WORDS = re.compile(r"\bbis\b|spätestens|\bfrist|fristgerecht|innerhalb|binnen|innert|unverzüglich|umgehend|sofort|fällig|\btermin\b|\buhr\b|\bby\b|\bwithin\b|\buntil\b|\bbefore\b|\bdue\b|immediately|deadline|as soon as", re.I)

# Wording that asks for something, even next to a time span.
_MERGED = re.compile(r"\s+(?:[^\w\s(),.:;/&€%§\"'„“-]|[A-ZØ])\s+(?=\w)")  # a lone sign between words, where a box may stand
_MUST = re.compile(r"frist|spätestens|einreich|anmeld|bewerb|antrag|deadline|submit|apply|regist|" + "|".join(
    v for k, v in _ACTION_WORDS.items() if k in ("sue", "object", "cancel", "agree", "pay")), re.I)

# What is still to pay, from the clearest wording to the weakest. A table of items and subtotals often has several.
_TO_PAY = [re.compile(p, re.I) for p in (
    r"nachzahlung|zu zahlen|offene[rn]? betrag|zahlbetrag|bitte (?:zahlen|überweisen|begleichen)|amount due|balance due|please pay|المطلوب|المستحق|الإجمالي (?:الكلي|النهائي)",
    r"rechnungsbetrag|endbetrag|gesamtbetrag|\btotal\b|الإجمالي(?! قبل)|المجموع(?! ال[فق]رعي)", r"gesamt|summe")]


# "Bisher zahlten Sie 98 €", "von 742 € auf 795 €": the price before the change. # marks where the amount stands.
_OLD_PRICE = re.compile(r"\b(?:bisher\w*|zuvor|vorher|previously|until now|old price)\b[^.!?#]*#|\b(?:von|from)\s+#\s*(?:€|eur\w*)?\s*(?:auf|to)\b", re.I)


# "Mit einer Frist von zwei Wochen gekündigt werden": how long it takes until a contract ends, whenever somebody cancels.
# No day follows from it, so it is no deadline. It is one only if the text names a day or an event the period starts with.
_NOTICE = re.compile(r"\b(?:mit|unter (?:einhaltung|beachtung|wahrung)) (?:einer|der) (?:\w+ )?(?:kündigungs)?frist von\b|kündigungsfrist\b[^.!?]{0,40}\b(?:beträgt|von)\b"
                     r"|\bnotice period (?:is|of)\b|\b(?:days|weeks?|months?)['’]? (?:written )?notice\b", re.I)
_STARTS = re.compile(r"\b(?:nach|seit|ab|after|from|of) (?:\w+ ){0,2}(?:zugang|erhalt|empfang|bekanntgabe|zustellung|receipt|receiving|delivery|schreibens|mitteilung|letter)|spätestens|\bat the latest\b", re.I)


_NOT_REPORTED = "The model did not report this. Helo found it by searching the text."


# Words before a date that make it a reference day, not the day the letter was written: "Hauptveranlagung auf den
# 1. Januar 2025", "gültig ab dem", "Stand:". Found on 19 December 2026 in a property tax notice whose own date was a placeholder.
_REFERENCE_DAY = re.compile(r"(?:auf den|zum|ab dem|ab|bis zum|bis|für|vom|seit|stichtag|gültig ab|stand:?|as of|from|until|effective|for)\s*$", re.I)


def _first_dates(doc: Document, language: str) -> list:
    top = sum(len(l["text"]) + 1 for l in doc.pages[0].lines[:22]) if doc.pages else 0
    text = doc.text[:top]
    return [d for d in find_dates(text, language) if not _REFERENCE_DAY.search(text[text.rfind("\n", 0, d.start) + 1:d.start])]


def check(raw: dict, pages: list[Page], arrived: date | None, served: date | None, look=None) -> dict:
    """`look` is what a model saw in the pictures of the pages, see look.py."""
    doc, facts = Document(pages), []
    printed: date | None = None
    language = language_of(doc.text)
    questions: list[str] = []
    pictures = {p.number for p in pages if p.text_from == "image"}
    copied = {p.number for p in pages if p.copied_by}

    def seen_there(fact: Fact) -> str:
        """What the second look read on the lines of this detail."""
        if not look or fact.kind not in ("amount", "deadline", "printed_date", "posted_date"):
            return ""
        return " ".join(look.lines[i] for i in doc.lines_at(fact.page, fact.boxes) if i in look.lines)

    def compare_look(fact: Fact) -> date | None:
        """Two independent readings. The same value twice is certain. Returns an earlier date that only the second look read."""
        there = seen_there(fact)
        if not there or not fact.value:
            return None
        if fact.kind == "amount":
            same = Decimal(fact.value.split()[0]) in find_amounts(there)
        elif " " in fact.value:
            same = fact.value in {f"{p.number} {p.unit}" for p in find_periods(there)}
        else:
            dates = [d.date for d in find_dates(there, language, printed if fact.kind == "deadline" else None)]
            same = date.fromisoformat(fact.value) in dates
            if not same:
                fact.doubt(f"A second look at the picture read “{there[:120]}” here.")
                return min((d for d in dates if d < date.fromisoformat(fact.value) and (not printed or d > printed)), default=None)
        if same:
            fact.twice = True
        else:
            fact.doubt(f"A second look at the picture read “{there[:120]}” here.")
        return None

    def doubt_digits(fact: Fact) -> None:
        """The check "does it stand in the letter?" cannot notice a digit that the text recognition got wrong."""
        if seen_there(fact):
            return  # compared by compare_look() as soon as the value is known
        if fact.kind in ("amount", "deadline", "printed_date", "posted_date") and fact.page in pictures and _EASTERN.search(fact.source_text):
            fact.doubt("Arabic digits in a picture are often misread. Compare this with the letter.")
        elif fact.kind in ("amount", "deadline", "printed_date", "posted_date") and fact.page in copied:
            fact.doubt("Only one reading of these digits. Compare this with the letter.")

    def add(kind: str, value: str | None, quote: str = "", span: tuple[int, int] | None = None, **more) -> Fact:
        fact = Fact(len(facts), kind, value, **more)
        span = span or (doc.find(quote) if quote else None)
        if span:
            for key, v in doc.place(*span).items():
                setattr(fact, key, v)
        else:
            fact.doubt("Helo could not find this in the letter.")
        doubt_digits(fact)
        if span and kind in ("amount", "deadline") and doc.sign_before(span[0]) == EMPTY:
            fact.doubt("This stands next to a box that is not ticked, so it may not apply.")
        facts.append(fact)
        return fact

    # --- Kind of letter -------------------------------------------------------------
    lower = "\n".join(l["text"] for p in pages for l in p.lines).lower()
    signs = [(name, m) for name, pattern in _TYPE_WORDS if (m := re.search(pattern, lower, re.S))]
    kinds = [name for name, _ in signs]
    letter_type = raw["type"]
    type_doubts: tuple[str, ...] = ()
    if kinds and letter_type != kinds[0] and not (letter_type in kinds and kinds[0] != "enforcement_order" and letter_type != "official_decision"):
        # The words in the letter count more than the model's impression.
        # Tax offices call it Einspruch, every other office Widerspruch. That settles which of the two it is.
        settled = {kinds[0], letter_type} == {"tax_notice", "official_decision"} and (kinds[0] == "tax_notice" or ("widerspruch" in lower and "finanzamt" not in lower))
        if letter_type != "other" and not settled:
            type_doubts = (f"The model took this for “{TYPES[letter_type]}”, but the wording points to “{TYPES[kinds[0]]}”.",)
        letter_type = kinds[0]
    elif letter_type in _STRICT_TYPES and not kinds:
        type_doubts = (f"The model took this for “{TYPES[letter_type]}”, but the usual wording is missing.",)
        if letter_type in ("insurance_increase", "rent_increase") or (letter_type in ("tax_notice", "official_decision") and not _DECISION.search(lower)):
            # Without the wording there is no reason to apply the rule. For courts and offices Helo stays careful.
            # A letter that calls itself a reminder is one, such as a US tax office's "Reminder of balance due".
            letter_type, type_doubts = ("payment_reminder" if _REMINDER.search(lower) else "other"), ()
    kind_fact = Fact(0, "type", letter_type, reasons=list(type_doubts), certain=not type_doubts, found_by="words" if kinds else "model")
    facts.append(kind_fact)

    # --- Names and dates ---------------------------------------------------------------
    for kind in ("sender", "recipient"):
        if raw[kind]:
            # "Finanzamt Köln-Mitte · Blaubach 7 · 50676 Köln" is the name and the address.
            name = re.split(r"\s[·•|]\s", raw[kind])[0].strip() or raw[kind]
            fact = add(kind, name, name)
            if kind == "sender" and fact.page and (fact.page > 1 or fact.boxes[0][1] > 0.5) and not doc.in_letterhead(raw[kind]):
                fact.doubt("This name is not in the letterhead, so it may be someone else.")
        elif kind == "sender":
            add(kind, None).reasons = ["Helo found no sender."]

    # The first date on an identity card is the date of birth. A card has no date of its own that matters here.
    card = letter_type == "identity_document"
    candidates = [] if card else _first_dates(doc, language)
    claimed = [] if card else find_dates(raw["printed_date"], language)
    if arrived:
        # A letter cannot be dated after it arrived: that is another date in it, often the deadline.
        candidates = [c for c in candidates if c.date <= arrived]
        claimed = [c for c in claimed if c.date <= arrived or not doc.find(raw["printed_date"])]
    if claimed:
        fact = add("printed_date", claimed[0].date.isoformat(), raw["printed_date"])
        if claimed[0].doubt:
            fact.doubt(claimed[0].doubt)
        printed = claimed[0].date
    elif candidates:
        fact = add("printed_date", candidates[0].date.isoformat(), span=(candidates[0].start, candidates[0].end), found_by="code")
        printed = candidates[0].date
        # A guess, also when it is the only date: deadlines counted from it must not look certain (rule 5).
        fact.doubt("The model named no date, so Helo took the first one on the page.")
        if candidates[0].doubt:
            fact.doubt(candidates[0].doubt)
    elif not card:
        fact = add("printed_date", None)
        fact.reasons = ["Helo found no date on the letter."]
        questions.append("Which date is printed on the letter?")
    if not card:
        compare_look(fact)
    if printed and arrived and printed > arrived:
        fact.doubt("This is later than the day the letter arrived.")

    posted = None
    if m := re.search(r"aufgabe zur post|zur post (?:gegeben|am)|postaufgabe", doc.text, re.I):
        near = find_dates(doc.text[m.start(): m.end() + 30], language)
        if near:
            posted = near[0].date
            compare_look(add("posted_date", posted.isoformat(), span=(m.start(), m.start() + near[0].end), found_by="code"))

    # --- Amounts ---------------------------------------------------------------------------
    tricks = [(_sentence_start(doc.text, m.start()), m.end() + 300) for m in _TO_COMPUTER.finditer(doc.text)]

    def to_computer(at: int) -> bool:
        return any(a <= at < b for a, b in tricks)

    seen = set()
    for item in raw["amounts"]:
        shown, passage = str(item.get("amount", "")), str(item.get("source_text", ""))
        if re.search(r"\d\s*(?:%|٪|prozent|percent)", shown, re.I) and not currency_of(shown):
            continue  # a share, not an amount of money
        values = find_amounts(shown)
        if not values or (values[0], item.get("kind")) in seen:
            continue
        role = money_role(doc.text, values[0])
        if role == "unit" or (role == "bare" and item.get("kind") == "other" and values[0] == values[0].to_integral_value()):
            continue  # 3.577 kWh is not an amount of money, and "verbleiben 47.696" in a table is of no use alone
        seen.add((values[0], item.get("kind")))
        span = doc.find(passage)
        fact = add("amount", str(values[0]), span=span or doc.find(shown), detail=str(item.get("kind", "other")))
        if fact.page and values[0] not in find_amounts(fact.source_text):
            # The passage may have been copied without the number.
            if near := doc.find(shown):
                for key, v in doc.place(*near).items():
                    setattr(fact, key, v)
                doubt_digits(fact)
            if values[0] not in find_amounts(fact.source_text):
                fact.doubt("The amount differs from the text it was taken from.")
        if role == "bare" and values[0] == values[0].to_integral_value() and not re.search(r"[.,]\s?(?:00|-)", shown):
            fact.doubt("No currency stands next to this number, so it may not be an amount of money.")
        if fact.detail == "new_price" and (at := doc.find(shown)) and _OLD_PRICE.search(doc.text[max(0, at[0] - 60): at[0]] + "#" + doc.text[at[1]: at[1] + 12]):
            fact.detail = "other"
        fact.value = f"{values[0]} {currency_of(shown) or currency_of(passage) or currency_of(doc.text) or ''}".strip()

    # The sum to pay is too important to depend on the model alone.
    for m in _SUM_TO_PAY.finditer(doc.text):
        value = find_amounts(m[1])[0]
        if currency_of(m[0]) and not to_computer(m.start()) and not any(f.kind == "amount" and f.value and Decimal(f.value.split()[0]) == value for f in facts):
            add("amount", f"{value} {currency_of(m[0])}", span=m.span(), found_by="code", detail="payment_due")

    for f in facts:
        if f.kind == "amount" and f.page:
            at = doc.find(f.source_text)
            if at and to_computer(at[0]):
                f.doubt("This stands in a passage addressed to a computer, so it may be a trick.")
            row = f.source_text + " " + (doc.lines_of(*at) if at else "")
            if f.detail == "refund" and re.search(r"nachzahlung|zu zahlen", row, re.I) and not _REFUND.search(row):
                f.detail = "payment_due"
    unique = {}
    for f in [f for f in facts if f.kind == "amount"]:
        if (f.value, f.detail) in unique:
            facts.remove(f)
        unique[(f.value, f.detail)] = f
    for i, f in enumerate(facts):
        f.id = i

    # Bills and court orders often list parts and a sum. The model sometimes reports only the parts.
    known = [Decimal(f.value.split()[0]) for f in facts if f.kind == "amount" and f.value and f.detail == "payment_due"]
    if letter_type in ("invoice", "payment_reminder", "court_payment_order", "enforcement_order"):
        sums = [(find_amounts(m[1])[0], m) for m in _ANY_SUM.finditer(doc.text)
                if currency_of(m[0]) and not to_computer(m.start())]
        if sums and known and not _SUM_TO_PAY.search(doc.text):
            value, m = max(sums, key=lambda s: s[0])
            if value > max(known):
                add("amount", f"{value} {currency_of(m[0])}", span=m.span(), found_by="code", detail="payment_due")

    # A certificate can list wages or other sums. Without a word that asks for money, nothing is to be paid.
    if letter_type in ("other", "information", "identity_document", "certificate", "payslip") and language != "ar" and not _ASKS_MONEY.search(doc.text):
        for f in facts:
            if f.kind == "amount" and f.detail == "payment_due":
                f.detail = "other"

    # A table of items and a total: only the total is still to pay.
    to_pay = [f for f in facts if f.kind == "amount" and f.detail == "payment_due"]
    rows = {f.id: f.source_text + " " + (doc.lines_of(*at) if (at := doc.find(f.source_text)) else "") for f in to_pay}
    totals = next((hits for wording in _TO_PAY if (hits := [f for f in to_pay if wording.search(rows[f.id]) and not _PART.search(rows[f.id])])), [])
    refunds = any(f.kind == "amount" and f.detail == "refund" and _REFUND.search(f.source_text) for f in facts)
    for f in to_pay if totals or refunds else []:
        if f not in totals:
            f.detail = "other"
    if letter_type in ("invoice", "payment_reminder") and not any(f.kind == "amount" for f in facts):
        kind_fact.doubt(f"The model took this for “{TYPES[letter_type]}”, but Helo found no amount in it.")

    for f in facts:
        if f.kind == "amount":
            compare_look(f)

    # --- Deadlines ---------------------------------------------------------------------------
    # A date or period alone is not enough: the text must also say what it counts from.
    hints = deadline_hints(doc.text, language, printed)
    stated: list[Stated] = []
    covered: list[tuple[int, int]] = []

    def is_notice(start: int, end: int) -> bool:
        """A notice period is listed with the details, never as a deadline."""
        if not (m := _NOTICE.search(doc.text, start, end)) or _STARTS.search(doc.text[start:end]):
            return False
        if not any(f.kind == "notice_period" and f.source_text == doc.text[start:end].strip() for f in facts):
            p = next(iter(find_periods(doc.text[start:end])), None)
            add("notice_period", f"{p.number} {p.unit}" if p else None, span=(start, end), found_by="code")
        return True

    def add_deadline(action: str, span: tuple[int, int] | None, when: str, found_by: str,
                     inner: tuple[int, int] | None = None) -> None:
        passage = doc.text[span[0]:span[1]] if span else when
        # Read the value from the document's words, narrowed to the part the model pointed at.
        inner = inner or (doc.find(when) if when else None)
        narrowed = doc.text[inner[0]:inner[1]] if inner and span and span[0] - 5 <= inner[0] and inner[1] <= span[1] + 5 else passage
        if span and not find_dates(passage, language, printed) and not find_periods(passage):
            # The model may quote only half a sentence.
            span = _whole_sentence(doc.text, span)
            passage = narrowed = doc.text[span[0]:span[1]]
            if language != "ar" and not find_dates(passage, language, printed) and not find_periods(passage) and not _TIME_WORDS.search(passage):
                return  # it says nothing about time, so it is no deadline
        if span and not find_dates(passage, language, printed) and is_notice(*_whole_sentence(doc.text, span)):
            return
        # "15." followed by a line break can be cut off, so fall back to the whole passage.
        dates = find_dates(narrowed, language, printed) or find_dates(passage, language, printed)
        periods = find_periods(narrowed) or find_periods(passage)
        if narrowed is not passage and find_periods(narrowed):
            dates = find_dates(narrowed, language, printed)
        if span and dates:
            # "Ab dem 1.2.2027" is when something begins, not a deadline. It is listed with the other dates.
            base = inner[0] if narrowed is not passage and find_dates(narrowed, language, printed) else span[0]
            ends = [d for d in dates if not _FROM.search(doc.text[max(0, base + d.start - 16): base + d.start])]
            # Nor is the end of a span, as in "für die Zeit vom 1.1. bis 31.12.2023".
            ends = [d for d in ends if not is_time_span(doc.text, base + d.start)] if not _MUST.search(passage) else ends
            if not ends and not periods:
                return
            dates = ends
        low = passage.lower()
        if _DEFEND.search(low) and re.search(r"klage|gericht|court|claim|محكمة|دعوى", low) and not re.search("widerspr|einspruch", low):
            action = "defend"
        elif re.search(_ACTION_WORDS["object"], low):
            action = "object"
        elif re.search(r"\bklage\b", low):
            action = "sue"
        else:
            # "Die Frist beträgt einen Monat" names the action only in the sentence before.
            near = doc.text[max(0, span[0] - 180): span[1] + 80].lower() if span else low
            if not re.search(_ACTION_WORDS.get(action, "$^"), low) and not re.search(_ACTION_WORDS.get(action, "$^"), near):
                action = _guess_action(passage) or _guess_action(near) or "other"
        fact = add("deadline", None, span=span, detail=action, found_by=found_by)
        if span and to_computer(span[0]):
            fact.doubt("This stands in a passage addressed to a computer, so it may be a trick.")
        if dates:
            # Several dates in one passage: the earliest after the date of the letter.
            usable = [d for d in dates if not printed or d.date > printed] or dates
            best = min(usable, key=lambda d: d.date)
            if len({d.date for d in usable}) > 1:
                fact.doubt("The passage names more than one date, so Helo uses the earlier one.")
            if best.doubt:
                fact.doubt(best.doubt)
            # Clear if the wording here, or anywhere else in the letter, says that this day is due: a schedule of
            # instalments often names the days in a table and explains them in a sentence that puts "fällig" last.
            unclear = span and not any(h.start <= base + best.start < h.end for h in hints) and not any(
                h.date == best.date for h in hints)
            if unclear and found_by == "model" and printed and best.date <= printed:
                facts.remove(fact)
                return  # the date of the letter itself, or an earlier one
            if unclear:
                fact.doubt("The wording does not clearly say that something is due on this day.")
            fact.value = best.date.isoformat()
            item = dict(date=best.date)
            if earlier := compare_look(fact):  # two readings differ, so the earlier date counts until the user decides
                fact.value, item = earlier.isoformat(), dict(date=earlier)
        elif periods:
            p = periods[0]
            if p.doubt:
                fact.doubt(p.doubt)
            fact.value = f"{p.number} {p.unit}"
            compare_look(fact)
            # What follows the period names its start: "within 30 days from the date of this notice", "innerhalb eines Monats
            # nach Bekanntgabe". Only then what comes before it ("Nach Erhalt ... zwei Wochen"), then the next sentence.
            # Found on 19 December 2026: "we don't receive the amount due within 30 days from the date of this notice"
            # was counted from the letter's arrival, because "receive" came first.
            # Looked for in the whole passage: the narrowed part can be just "innerhalb von drei Wochen".
            there = next((q for q in find_periods(passage) if (q.number, q.unit) == (p.number, p.unit)), None)
            source, where = (passage, there) if there else (narrowed if find_periods(narrowed) else passage, p)
            following = doc.text[span[1]: span[1] + 180] if span else ""
            starts = next((s for s in (start_of_period(source[where.end:]), start_of_period(source[:where.start]), start_of_period(following))
                           if s != "unknown"), "unknown")
            item = dict(number=p.number, unit=p.unit, starts_with=starts)
            if _LATER_LETTER.search(doc.text[slice(*_whole_sentence(doc.text, span))] if span else passage):
                if found_by == "code":  # the model left it out too: no deadline of this letter
                    facts.remove(fact)
                    return
                fact.doubt("This period starts with a later letter, if the sender sends one, not with this letter.")
        else:
            fact.doubt("Helo could not read a date or period in this passage.")
            item = {}
        if found_by == "code":
            fact.doubt(_NOT_REPORTED)
        stated.append(Stated(action, fact=fact.id, doubts=tuple(fact.reasons), **item))
        if span:
            covered.append(span)

    by_kind = {f.detail for f in facts if f.kind == "amount"}
    only_refund = "refund" in by_kind and "payment_due" not in by_kind

    def office_pays(start: int, end: int) -> bool:
        return only_refund and bool(_SENDER_PAYS.search(doc.text[start:end])) and not _YOU_ACT.search(doc.text[start:end])

    for item in raw["deadlines"]:
        when, passage = str(item.get("when", "")), str(item.get("source_text", ""))
        span = doc.find(passage) or doc.find(when)
        if not span and not when and not passage:
            continue
        if span and (_only_a_time_span(doc.text, span, language, printed) or office_pays(*_whole_sentence(doc.text, span))):
            continue  # the search below still lists the date
        add_deadline(str(item.get("action", "other")), span, when, "model")

    for hint in hints:
        a, b = _sentence(doc.text, hint)
        if office_pays(a, b):
            if not any(f.kind == "other_date" and f.detail == _context(doc.text, hint.start, hint.end) for f in facts):
                add("other_date", hint.date.isoformat() if hint.date else None, span=(hint.start, hint.end), found_by="code", detail=_context(doc.text, hint.start, hint.end))
            continue
        if any(a - 5 <= hint.start and hint.end <= b + 5 for a, b in covered) or _already(hint, stated):
            continue
        if hint.number and (is_notice(*_whole_sentence(doc.text, (hint.start, hint.end))) or _PLANNED.search(doc.text, max(0, hint.start - 40), hint.end + 30)):
            continue
        add_deadline(_guess_action(doc.text[a:b]) or _guess_action(doc.text[max(0, a - 150): b + 80]) or "other", (a, b), "", "code", (hint.start, hint.end))

    # A label for a due date without a date Helo can read. Silence would look as if nothing were due.
    if not any(s.action == "pay" and (s.date or s.number) for s in stated) and (m := _DUE_LABEL.search(doc.text)):
        fact = add("deadline", None, span=(m.start(), min(len(doc.text), m.end() + 30)), detail="pay", found_by="code")
        dates = [d.date for d in find_dates(seen_there(fact), language, printed) if not printed or d.date > printed]
        if dates:
            fact.value = min(dates).isoformat()
            fact.doubt("Only the second look at the picture could read this date.")
        else:
            fact.doubt("The letter seems to name a due date here, but Helo could not read it.")
        stated.append(Stated("pay", date=min(dates, default=None), fact=fact.id, doubts=tuple(fact.reasons)))

    # Every other date after the letter's own, so that nothing is hidden from the reader.
    for d in find_dates(doc.text, language):
        if printed and d.date > printed and not any(f.value == d.date.isoformat() for f in facts):
            add("other_date", d.date.isoformat(), span=(d.start, d.end), found_by="code", detail=_context(doc.text, d.start, d.end))

    # --- Forms ---------------------------------------------------------------------------------------
    def line_is_picture(i: int) -> bool:
        return doc.page_of(i) in pictures

    for sign, words, question, span, line in doc.ticks():
        seen = look.ticks.get((line, words)) if look else None
        if sign == EMPTY and not seen or sum(f.kind == "choice" for f in facts) >= 60:
            continue
        fact = add("choice", words, span=span, found_by="code", detail=question[-160:])
        if sign == UNCLEAR:
            fact.doubt("Helo cannot tell whether this box is ticked. " + {True: "A second look sees a tick. ", False: "A second look sees no tick. "}.get(seen, "") + "Compare it with the letter.")
        elif sign == EMPTY:
            fact.doubt("Helo sees an empty box here, but a second look sees a tick. Compare it with the letter.")
        elif line_is_picture(line) and _MERGED.search(words):
            # "Ja • Nein": the second box was read as a dot, so these are two options.
            first = _MERGED.split(words)[0].strip()
            if seen and look.words.get((line, words)) == first.lower():
                fact.value, fact.twice = first, True
            else:
                fact.doubt("These words seem to belong to more than one box. Compare them with the letter.")
        elif seen is False:
            fact.doubt("Helo sees a tick here, but a second look does not. Compare it with the letter.")
        else:
            fact.twice = bool(seen)
    for question, span in doc.without_words()[:20]:
        add("choice", None, span=span, found_by="code", detail=question[-160:]).doubt("Helo sees a tick here, but could not read the words beside it. Look at the letter.")
    for question, line, span in doc.without_tick()[:20]:
        fact = add("choice", None, span=span, found_by="code", detail=question[-160:])
        fact.doubt("Helo sees boxes here, but no tick. " + (f"A second look sees “{look.others[line]}” ticked. " if look and line in look.others else "") + "Compare it with the letter.")

    # --- Request, help, warnings ------------------------------------------------------------------
    for request in raw.get("requests") or [raw["request"]]:
        if request:
            add("request", request, request)
    # The card itself only shows a right to stay. A letter about it decides something, and is longer.
    short_card = card and len(doc.text) < 1_500
    help_reasons = [why for pattern, why in _HELP if re.search(pattern, lower, re.S) and not short_card]
    if sum(p.hidden for p in pages) >= 3:
        facts.append(Fact(len(facts), "warning", "The file contains text that cannot be seen on the page. Helo did not read it.", found_by="code"))
    for pattern, why in _WARNINGS:
        if m := re.search(pattern, doc.text, re.I):
            add("warning", why, span=(m.start(), m.end()), found_by="code")
    ibans = {re.sub(r"\s", "", m) for m in re.findall(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){3,7}(?:\s?[A-Z0-9]{1,3})?\b", doc.text)}
    if language == "de" and (foreign := [i for i in ibans if not i.startswith("DE")]):
        span = doc.find(foreign[0])
        add("warning", "The bank account is outside Germany.", span=span, found_by="code")

    if letter_type == "information" and stated:
        letter_type = kind_fact.value = "other"  # "information" means that the letter asks for nothing

    # Text recognition and model can confuse the same digits, above all Persian ones. Where they differ once on a page,
    # an agreement elsewhere on it proves little.
    if look:
        differ = {f.page for f in facts if any(r.startswith("A second look at the picture read") for r in f.reasons)}
        for f in facts:
            if f.twice and f.page in differ and f.kind != "choice" and _EASTERN.search(f.source_text):
                f.twice = False
                f.doubt("Elsewhere on this page, two readings of the digits differ. Compare this with the letter.")
                stated[:] = [replace(s, doubts=tuple(f.reasons)) if s.fact == f.id else s for s in stated]

    labour = "arbeitsgericht" in lower
    fine = "bußgeldbescheid" in lower and "einspruch" in lower  # the decision itself, not a hearing that announces one
    deadlines = deadlines_for_letter(letter_type, Dates(printed, posted, arrived, served), stated, labour_court=labour, fine=fine,
                                     type_doubts=type_doubts)
    # The letter's wording and the documented rule lead to the same day: two independent routes, so nothing is left to ask.
    for d in deadlines:
        if d.basis == "letter_and_rule" and d.outcome.certain:
            for f in (facts[i] for i in d.facts):
                if f.reasons == [_NOT_REPORTED]:
                    f.certain, f.reasons = True, []
    problem = photo_problem(pages)
    for d in deadlines:
        if problem:
            d.outcome.certain = False
            d.outcome.reasons.append(problem)
        # The calculation rests on the printed date, so a doubt there counts here too.
        printed_fact = next((f for f in facts if f.kind == "printed_date"), None)
        if printed_fact and not printed_fact.certain and d.outcome.date and (d.rule or any(facts[i].value and " " in facts[i].value for i in d.facts)):
            d.outcome.certain = False
            d.outcome.reasons.append("The printed date is uncertain.")
        questions += [q for q in d.outcome.questions if q not in questions]
    if problem:
        questions.append(problem)

    return {
        "language": language, "type": letter_type, "facts": [asdict(f) for f in facts], "deadlines": [_plain(d) for d in deadlines],
        "questions": questions, "help_reasons": help_reasons, "poor_photo": poor_photo(pages),
        "needs_confirmation": bool(problem) or any(not f.certain for f in facts) or any(not d.outcome.certain for d in deadlines),
    }


# "Die Beschäftigung war für mindestens 2 Monate vorgesehen" tells how long something was meant to last. Nothing is due after it.
_PLANNED = re.compile(r"\bwar(?:en)?\s+(?:auf|für)\s+(?:mindestens\s+|höchstens\s+|etwa\s+|rund\s+)?\w+\s+(?:Tage?|Wochen?|Monate?|Jahre?)\s+(?:vorgesehen|geplant|angelegt|befristet|vereinbart)\b", re.I)


def _only_a_time_span(text: str, span: tuple[int, int], language: str, printed: date | None) -> bool:
    """ "Die Arbeiten dauern vom 11.1. bis 15.1." informs. It asks for nothing, so it is no deadline."""
    passage = text[span[0]:span[1]]
    dates = find_dates(passage, language, printed)
    return (len(dates) == 2 and is_time_span(passage, dates[1].start) and not find_periods(passage)
            and not _MUST.search(passage))


def _already(hint: Hint, stated: list[Stated]) -> bool:
    return any((hint.date and s.date == hint.date) or (hint.number and (s.number, s.unit) == (hint.number, hint.unit)) for s in stated)


def _context(text: str, start: int, end: int) -> str:
    before = re.split(r"[.!?]\s(?=[A-ZÄÖÜ\u0600-\u06ff])", text[max(0, start - 70): start])[-1]
    return (before + text[start:end]).strip()


def _sentence(text: str, hint: Hint) -> tuple[int, int]:
    start = max((m.end() for m in re.finditer(r"(?<!\d)[.!?:;]\s", text[: hint.start])), default=0)
    start = max(start, hint.start - 140)
    after = re.search(r"[.!?;](?:\s|$)", text[hint.end:])
    return start, min(hint.end + (after.end() if after else 60), hint.end + 100)


def _sentence_start(text: str, at: int) -> int:
    return max((m.end() for m in re.finditer(r"(?<!\d)[.!?]\s", text[:at])), default=0)


def _whole_sentence(text: str, span: tuple[int, int]) -> tuple[int, int]:
    """At most 200 characters on each side, so that a letter without full stops stays readable."""
    after = re.search(r"(?<!\d)[.!?](?:\s|$)", text[max(span[0], span[1] - 1):])
    end = max(span[0], span[1] - 1) + after.end() if after else span[1]
    start = _sentence_start(text, span[0])
    if start < span[0] - 200:
        start = text.find(" ", span[0] - 200, span[0]) + 1 or span[0]
    return start, max(span[1], min(end, span[1] + 200))


def _guess_action(passage: str) -> str | None:
    for action, pattern in [("object", r"widerspruch|einspruch|\bobject|\bappeal|اعتراض"), ("sue", r"\bklage\b"),
                            ("pay", r"zahl|überweis|fällig|betrag|\bpay|\bdue\b|amount|سداد|دفع|ستح[قف]ا[قف]"),
                            ("cancel", r"kündig|\bcancel|\bterminat|إلغاء"), ("reply", r"\breturn|\bsend|\breply|schick|senden|einreich|antwort|إرسال"),
                            ("appear", r"\btermin\b|\buhr\b|einlad|appointment|الساعة|حضور"), ("agree", r"zustimm|\bagree|موافقة"),
                            ("expire", r"gültig(?:keit)?\b|\bvalid (?:until|through)|expir|verf[aä]ll|läuft\b[^.]{0,40}\bab\b|صالح|انتهاء")]:
        if re.search(pattern, passage, re.I):
            return action
    return None


def _plain(d: Deadline) -> dict:
    o = d.outcome
    return {"action": d.action, "critical": d.critical, "basis": d.basis, "rule": d.rule, "facts": d.facts,
            "date": o.date.isoformat() if o.date else None, "certain": o.certain, "steps": o.steps, "reasons": o.reasons,
            "questions": o.questions, "possible": [p.isoformat() for p in o.possible]}
