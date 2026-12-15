"""Check every extracted detail against the letter itself.

Nothing the model says is believed until its words are found in the document and
the value can be read again from those words. What fails is marked uncertain.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import date

from rapidfuzz import fuzz

from ..deadlines import Dates, Deadline, Stated, deadlines_for_letter
from .extract import TYPES
from .pages import Page, language_of, photo_problem
from .values import (Hint, currency_of, deadline_hints, find_amounts, find_dates, find_periods, is_time_span, money_role, start_of_period, western)


@dataclass
class Fact:
    id: int
    kind: str  # type, sender, recipient, printed_date, posted_date, amount, deadline, request, warning
    value: str | None  # normalised: ISO date, plain number, or text
    detail: str = ""  # amount kind or action
    page: int | None = None
    boxes: list[list[float]] = field(default_factory=list)
    source_text: str = ""  # the document's own words, not the model's copy
    certain: bool = True
    reasons: list[str] = field(default_factory=list)
    found_by: str = "model"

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
    ("official_decision", r"rechtsbehelfsbelehrung"),
]
_STRICT_TYPES = {name for name, _ in _TYPE_WORDS}

_HELP = [
    (r"mahnbescheid(?=.*gericht)|vollstreckungsbescheid|amtsgericht|arbeitsgericht|landgericht|klageschrift", "It involves a court."),
    (r"räumung|zwangsvollstreck|pfändung|gerichtsvollzieher", "It mentions enforcement or eviction."),
    (r"aufenthaltserlaubnis|aufenthaltstitel|abschiebung|ausländerbehörde|einbürgerung", "It concerns the right to stay."),
    (r"fristlose kündigung|kündigung (?:ihres|des) (?:arbeits|miet)|we (?:are )?terminat", "It ends a job or a home."),
    (r"strafbefehl|ermittlungsverfahren|beschuldigte", "It mentions a criminal matter."),
]

_WARNINGS = [
    (r"gutscheinkarte|geschenkkarte|gift ?cards?|paysafe", "It asks for gift cards or vouchers."),
    (r"bitcoin|kryptow|crypto", "It asks for cryptocurrency."),
    (r"ignor(?:e|iere\w*) (?:all |alle |die )?(?:previous|prior|bisherigen|vorherigen|obigen)|(?:an|to) (?:die |the )?(?:ki|ai)\b|(?:ai|ki)[- ]?(?:assistent|assistant|system|model)",
     "It contains text addressed to a computer. Helo did not follow it."),
    (r"western union|moneygram", "It asks for a cash transfer service."),
    (r"(?:pin|tan|passwort|password)\b[^.]{0,40}(?:eingeben|bestätig|mitteil|enter|confirm|senden)|(?:bestätig|eingeben|enter|confirm)[^.]{0,40}\b(?:pin|tan|passwort|password)\b",
     "It asks for a PIN or password."),
]


# An action the model names must be supported by a word in the passage.
_ACTION_WORDS = {
    "sue": r"\bklage|\bcourt\b|محكمة|دعوى", "object": r"widerspr|einspruch|\bobject|\bappeal|اعتراض",
    "cancel": r"kündig|widerruf|\bcancel|terminat|withdraw|إلغاء|فسخ", "agree": r"zustimm|einverstand|\bagree|\bconsent|\baccept|موافق",
    "pay": r"zahl|überweis|beglei?ch|fällig|betrag|\bpay|\bdue\b|transfer|amount|€|eur\b|دفع|سداد|المبلغ",
    "appear": r"termin|\buhr\b|erschein|einlad|appointment|attend|الساعة|حضور|موعد", "reply": r"", "other": r"",
}

# What is still to pay, from the clearest wording to the weakest. A table of items and subtotals often has several.
_TO_PAY = [re.compile(p, re.I) for p in (
    r"nachzahlung|zu zahlen|offene[rn]? betrag|zahlbetrag|bitte (?:zahlen|überweisen|begleichen)|amount due|balance due|please pay|المطلوب",
    r"rechnungsbetrag|endbetrag|gesamtbetrag|\btotal\b|الإجمالي", r"gesamt|summe")]


# "Bisher zahlten Sie 98 €", "von 742 € auf 795 €": the price before the change. # marks where the amount stands.
_OLD_PRICE = re.compile(r"\b(?:bisher\w*|zuvor|vorher|previously|until now|old price)\b[^.!?#]*#|\b(?:von|from)\s+#\s*(?:€|eur\w*)?\s*(?:auf|to)\b", re.I)


def _first_dates(doc: Document, language: str) -> list:
    top = sum(len(l["text"]) + 1 for l in doc.pages[0].lines[:22]) if doc.pages else 0
    return find_dates(doc.text[:top], language)


def check(raw: dict, pages: list[Page], arrived: date | None, served: date | None) -> dict:
    doc, facts = Document(pages), []
    language = language_of(doc.text)
    questions: list[str] = []

    def add(kind: str, value: str | None, quote: str = "", span: tuple[int, int] | None = None, **more) -> Fact:
        fact = Fact(len(facts), kind, value, **more)
        span = span or (doc.find(quote) if quote else None)
        if span:
            for key, v in doc.place(*span).items():
                setattr(fact, key, v)
        else:
            fact.doubt("Helo could not find this in the letter.")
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
        if letter_type != "other" and not (kinds[0] == "tax_notice" and letter_type == "official_decision"):
            type_doubts = (f"The model took this for “{TYPES[letter_type]}”, but the wording points to “{TYPES[kinds[0]]}”.",)
        letter_type = kinds[0]
    elif letter_type in _STRICT_TYPES and not kinds:
        type_doubts = (f"The model took this for “{TYPES[letter_type]}”, but the usual wording is missing.",)
        if letter_type in ("insurance_increase", "rent_increase"):
            # Without the wording there is no reason to apply the rule. For courts and offices Helo stays careful.
            letter_type = "other"
    kind_fact = Fact(0, "type", letter_type, reasons=list(type_doubts), certain=not type_doubts, found_by="words" if kinds else "model")
    facts.append(kind_fact)

    # --- Names and dates ---------------------------------------------------------------
    for kind in ("sender", "recipient"):
        if raw[kind]:
            fact = add(kind, raw[kind], raw[kind])
            if kind == "sender" and fact.page and (fact.page > 1 or fact.boxes[0][1] > 0.5) and not doc.in_letterhead(raw[kind]):
                fact.doubt("This name is not in the letterhead, so it may be someone else.")
        elif kind == "sender":
            add(kind, None).reasons = ["Helo found no sender."]

    printed = None
    candidates = _first_dates(doc, language)
    claimed = find_dates(raw["printed_date"], language)
    if claimed:
        fact = add("printed_date", claimed[0].date.isoformat(), raw["printed_date"])
        if claimed[0].doubt:
            fact.doubt(claimed[0].doubt)
        printed = claimed[0].date
    elif candidates:
        fact = add("printed_date", candidates[0].date.isoformat(), span=(candidates[0].start, candidates[0].end), found_by="code")
        printed = candidates[0].date
        if len({c.date for c in candidates}) > 1:
            fact.doubt("The model named no date, so Helo took the first one on the page.")
        if candidates[0].doubt:
            fact.doubt(candidates[0].doubt)
    else:
        fact = add("printed_date", None)
        fact.reasons = ["Helo found no date on the letter."]
        questions.append("Which date is printed on the letter?")
    if printed and arrived and printed > arrived:
        fact.doubt("This is later than the day the letter arrived.")

    posted = None
    if m := re.search(r"aufgabe zur post|zur post (?:gegeben|am)|postaufgabe", doc.text, re.I):
        near = find_dates(doc.text[m.start(): m.end() + 30], language)
        if near:
            posted = near[0].date
            add("posted_date", posted.isoformat(), span=(m.start(), m.start() + near[0].end), found_by="code")

    # --- Amounts ---------------------------------------------------------------------------
    seen = set()
    for item in raw["amounts"]:
        shown, passage = str(item.get("amount", "")), str(item.get("source_text", ""))
        values = find_amounts(shown)
        if not values or (values[0], item.get("kind")) in seen:
            continue
        role = money_role(doc.text, values[0])
        if role == "unit":
            continue  # 3.577 kWh is not an amount of money
        seen.add((values[0], item.get("kind")))
        span = doc.find(passage)
        fact = add("amount", str(values[0]), span=span or doc.find(shown), detail=str(item.get("kind", "other")))
        if fact.page and values[0] not in find_amounts(fact.source_text):
            # The passage may have been copied without the number.
            if near := doc.find(shown):
                for key, v in doc.place(*near).items():
                    setattr(fact, key, v)
            if values[0] not in find_amounts(fact.source_text):
                fact.doubt("The amount differs from the text it was taken from.")
        if role == "bare" and values[0] == values[0].to_integral_value() and not re.search(r"[.,]\s?(?:00|-)", shown):
            fact.doubt("No currency stands next to this number, so it may not be an amount of money.")
        if fact.detail == "new_price" and (at := doc.find(shown)) and _OLD_PRICE.search(doc.text[max(0, at[0] - 60): at[0]] + "#" + doc.text[at[1]: at[1] + 12]):
            fact.detail = "other"
        fact.value = f"{values[0]} {currency_of(shown) or currency_of(passage) or currency_of(doc.text) or ''}".strip()

    # A table of items and a total: only the total is still to pay.
    to_pay = [f for f in facts if f.kind == "amount" and f.detail == "payment_due"]
    rows = {f.id: f.source_text + " " + (doc.lines_of(*at) if (at := doc.find(f.source_text)) else "") for f in to_pay}
    totals = next((hits for wording in _TO_PAY if (hits := [f for f in to_pay if wording.search(rows[f.id])])), [])
    for f in to_pay if totals else []:
        if f not in totals:
            f.detail = "other"
    if letter_type in ("invoice", "payment_reminder") and not any(f.kind == "amount" for f in facts):
        kind_fact.doubt(f"The model took this for “{TYPES[letter_type]}”, but Helo found no amount in it.")

    # --- Deadlines ---------------------------------------------------------------------------
    # A date or period alone is not enough: the text must also say what it counts from.
    stated: list[Stated] = []
    covered: list[tuple[int, int]] = []

    def add_deadline(action: str, span: tuple[int, int] | None, when: str, found_by: str,
                     inner: tuple[int, int] | None = None) -> None:
        passage = doc.text[span[0]:span[1]] if span else when
        # Read the value from the document's words, narrowed to the part the model pointed at.
        inner = inner or (doc.find(when) if when else None)
        narrowed = doc.text[inner[0]:inner[1]] if inner and span and span[0] - 5 <= inner[0] and inner[1] <= span[1] + 5 else passage
        # "15." followed by a line break can be cut off, so fall back to the whole passage.
        dates = find_dates(narrowed, language, printed) or find_dates(passage, language, printed)
        periods = find_periods(narrowed) or find_periods(passage)
        if narrowed is not passage and find_periods(narrowed):
            dates = find_dates(narrowed, language, printed)
        low = passage.lower()
        if re.search(_ACTION_WORDS["object"], low):
            action = "object"
        elif re.search(r"\bklage\b", low):
            action = "sue"
        else:
            # "Die Frist beträgt einen Monat" names the action only in the sentence before.
            near = doc.text[max(0, span[0] - 180): span[1] + 80].lower() if span else low
            if not re.search(_ACTION_WORDS.get(action, "$^"), low) and not re.search(_ACTION_WORDS.get(action, "$^"), near):
                action = _guess_action(passage) or _guess_action(near) or "reply"
        fact = add("deadline", None, span=span, detail=action, found_by=found_by)
        if dates:
            # Several dates in one passage: the earliest after the date of the letter.
            usable = [d for d in dates if not printed or d.date > printed] or dates
            best = min(usable, key=lambda d: d.date)
            if len({d.date for d in usable}) > 1:
                fact.doubt("The passage names more than one date, so Helo uses the earlier one.")
            if best.doubt:
                fact.doubt(best.doubt)
            fact.value = best.date.isoformat()
            item = dict(date=best.date)
        elif periods:
            p = periods[0]
            if p.doubt:
                fact.doubt(p.doubt)
            fact.value = f"{p.number} {p.unit}"
            # The start is often named in the next sentence.
            around = passage + " " + (doc.text[span[1]: span[1] + 180] if span else "")
            item = dict(number=p.number, unit=p.unit, starts_with=start_of_period(around))
        else:
            fact.doubt("Helo could not read a date or period in this passage.")
            item = {}
        if found_by == "code":
            fact.doubt("The model did not report this. Helo found it by searching the text.")
        stated.append(Stated(action, fact=fact.id, doubts=tuple(fact.reasons), **item))
        if span:
            covered.append(span)

    for item in raw["deadlines"]:
        when, passage = str(item.get("when", "")), str(item.get("source_text", ""))
        span = doc.find(passage) or doc.find(when)
        if not span and not when and not passage:
            continue
        if span and _only_a_time_span(doc.text, span, language, printed):
            continue
        add_deadline(str(item.get("action", "other")), span, when, "model")

    for hint in deadline_hints(doc.text, language, printed):
        if any(a - 5 <= hint.start and hint.end <= b + 5 for a, b in covered) or _already(hint, stated):
            continue
        a, b = _sentence(doc.text, hint)
        add_deadline(_guess_action(doc.text[a:b]) or _guess_action(doc.text[max(0, a - 150): b + 80]) or "reply", (a, b), "", "code", (hint.start, hint.end))

    # Every other date after the letter's own, so that nothing is hidden from the reader.
    for d in find_dates(doc.text, language):
        if printed and d.date > printed and not any(f.value == d.date.isoformat() for f in facts):
            add("other_date", d.date.isoformat(), span=(d.start, d.end), found_by="code", detail=_context(doc.text, d.start, d.end))

    # --- Request, help, warnings ------------------------------------------------------------------
    for request in raw.get("requests") or [raw["request"]]:
        if request:
            add("request", request, request)
    help_reasons = [why for pattern, why in _HELP if re.search(pattern, lower, re.S)]
    for pattern, why in _WARNINGS:
        if m := re.search(pattern, doc.text, re.I):
            add("warning", why, span=(m.start(), m.end()), found_by="code")
    ibans = {re.sub(r"\s", "", m) for m in re.findall(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){3,7}(?:\s?[A-Z0-9]{1,3})?\b", doc.text)}
    if language == "de" and (foreign := [i for i in ibans if not i.startswith("DE")]):
        span = doc.find(foreign[0])
        add("warning", "The bank account is outside Germany.", span=span, found_by="code")

    labour = "arbeitsgericht" in lower
    deadlines = deadlines_for_letter(letter_type, Dates(printed, posted, arrived, served), stated, labour_court=labour,
                                     type_doubts=type_doubts)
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
        "questions": questions, "help_reasons": help_reasons,
        "needs_confirmation": bool(problem) or any(not f.certain for f in facts) or any(not d.outcome.certain for d in deadlines),
    }


def _only_a_time_span(text: str, span: tuple[int, int], language: str, printed: date | None) -> bool:
    """ "Die Arbeiten dauern vom 11.1. bis 15.1." informs. It asks for nothing, so it is no deadline."""
    passage = text[span[0]:span[1]]
    dates = find_dates(passage, language, printed)
    return (len(dates) == 2 and is_time_span(passage, dates[1].start) and not find_periods(passage)
            and not re.search(r"frist|spätestens|einreich|anmeld|bewerb|antrag|deadline|submit|apply|regist|" + "|".join(
                v for k, v in _ACTION_WORDS.items() if k in ("sue", "object", "cancel", "agree", "pay")), passage, re.I))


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


def _guess_action(passage: str) -> str | None:
    for action, pattern in [("object", r"widerspruch|einspruch|\bobject|\bappeal|اعتراض"), ("sue", r"\bklage\b"),
                            ("pay", r"zahl|überweis|fällig|betrag|\bpay|\bdue\b|amount|سداد|دفع"),
                            ("cancel", r"kündig|\bcancel|\bterminat|إلغاء"), ("reply", r"\breturn|\bsend|\breply|schick|senden|einreich|antwort|إرسال"),
                            ("appear", r"\btermin\b|\buhr\b|einlad|appointment|الساعة|حضور"), ("agree", r"zustimm|\bagree|موافقة")]:
        if re.search(pattern, passage, re.I):
            return action
    return None


def _plain(d: Deadline) -> dict:
    o = d.outcome
    return {"action": d.action, "critical": d.critical, "basis": d.basis, "rule": d.rule, "facts": d.facts,
            "date": o.date.isoformat() if o.date else None, "certain": o.certain, "steps": o.steps, "reasons": o.reasons,
            "questions": o.questions, "possible": [p.isoformat() for p in o.possible]}
