"""Explanations. The model describes the letter; every deadline sentence is written here, by code."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal

from .extract import ACTIONS, AMOUNT_KINDS, TYPES
from .values import find_amounts, find_dates, find_periods, money_role

_MONTHS = {
    "de": "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split(),
    "en": "January February March April May June July August September October November December".split(),
    "ar": "يناير فبراير مارس أبريل مايو يونيو يوليو أغسطس سبتمبر أكتوبر نوفمبر ديسمبر".split(),
}
_DAYS = {
    "de": "Montag Dienstag Mittwoch Donnerstag Freitag Samstag Sonntag".split(),
    "en": "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split(),
    "ar": "الاثنين الثلاثاء الأربعاء الخميس الجمعة السبت الأحد".split(),
}

# Neutral wording: the last day to do something, never that it should be done.
_LAST_DAY = {
    "object": ("Letzter Tag für einen Widerspruch oder Einspruch", "Last day to object (Widerspruch, Einspruch)", "آخر يوم لتقديم اعتراض (Widerspruch, Einspruch)"),
    "sue": ("Letzter Tag für eine Klage", "Last day to go to court (Klage)", "آخر يوم لرفع دعوى أمام المحكمة (Klage)"),
    "defend": ("Letzter Tag, um dem Gericht zur Klage zu antworten", "Last day to answer the court about the claim (Verteidigung gegen die Klage)", "آخر يوم للرد على المحكمة بشأن الدعوى (Verteidigung gegen die Klage)"),
    "pay": ("Laut Brief zu zahlen bis", "The letter asks for payment by", "تطلب الرسالة الدفع حتى"),
    "cancel": ("Letzter Tag für eine Kündigung", "Last day to cancel (Kündigung)", "آخر يوم للإلغاء (Kündigung)"),
    "agree": ("Letzter Tag, um zuzustimmen oder nicht", "Last day to agree or not (Zustimmung)", "آخر يوم للموافقة أو عدمها (Zustimmung)"),
    "reply": ("Laut Brief zu antworten bis", "The letter asks for a reply by", "تطلب الرسالة الرد حتى"),
    "appear": ("Termin", "Appointment (Termin)", "الموعد (Termin)"),
    "expire": ("Gültig bis, oder endet am", "Valid until, or ends on", "صالح حتى، أو ينتهي في"),
    "other": ("Datum im Brief", "Date in the letter", "تاريخ مذكور في الرسالة"),
}
_UNSURE = (" Nicht sicher, bitte prüfen.", " Not certain, please check.", " غير مؤكد، يرجى التحقق.")
_NO_DATE = ("{}: Das Datum ist unklar. Bitte im Brief nachsehen.", "{}: the date is unclear. Please look in the letter.", "{}: التاريخ غير واضح. يرجى مراجعة الرسالة.")
_NONE = ("Helo hat in diesem Brief keine Frist gefunden. Das heißt nicht, dass nichts zu tun ist.",
         "Helo found no deadline in this letter. That does not mean that nothing is due.",
         "لم يجد Helo أي موعد نهائي في هذه الرسالة. هذا لا يعني أنه لا يوجد شيء مطلوب.")
NO_REQUEST = ("Helo hat keine klare Aufforderung in diesem Brief gefunden. Bitte selbst nachsehen.",
              "Helo found no clear request in this letter. Please check it yourself.",
              "لم يجد Helo طلباً واضحاً في هذه الرسالة. يرجى التحقق بنفسك.")
# Models like to end with a request, such as "to sign the contract", although the document has none.
UNBACKED = "Helo found no sentence in the document that asks for this."
# "You can cancel within three months" became "The letter asks you to cancel": a decision that is the reader's own (rule 10).
# Found on 22 December 2026 in an invented letter about a new price.
ONLY_ALLOWED = "It says that the letter asks for this, but the letter only allows it."
_UNREVIEWED = ("Nach einer Regel berechnet, die noch nicht anwaltlich geprüft ist.",
               "Calculated with a rule that no lawyer has reviewed yet.",
               "حُسب وفق قاعدة لم يراجعها محامٍ بعد.")
ORDER = ("de", "en", "ar")


def long_date(day: date, language: str) -> str:
    weekday, month = _DAYS[language][day.weekday()], _MONTHS[language][day.month - 1]
    return {"de": f"{weekday}, {day.day}. {month} {day.year}", "en": f"{weekday} {day.day} {month} {day.year}",
            "ar": f"{weekday} {day.day} {month} {day.year}"}[language]


def deadline_sentences(deadlines: list[dict], language: str) -> list[str]:
    i = ORDER.index(language)
    if not deadlines:
        return [_NONE[i]]
    out = []
    for d in deadlines:
        label = _LAST_DAY[d["action"]][i]
        if not d["date"]:
            out.append(_NO_DATE[i].format(label))
            continue
        text = f"{label}: {long_date(date.fromisoformat(d['date']), language)}."
        if not d["certain"]:
            text += _UNSURE[i]
        out.append(text)
    if any(d["rule"] for d in deadlines):
        out.append(_UNREVIEWED[i])
    return out


_AMOUNT_ORDER = ["payment_due", "refund", "new_price", "other"]


def facts_for_model(checked: dict, long: bool = False) -> str:
    """Only details that passed the checks, in a form a small model can use."""
    sure = checked["facts"][0]["certain"] and checked["type"] != "other"
    rows = [f"- Kind of letter: {TYPES[checked['type']]}"] if sure else []
    certain = [f for f in checked["facts"] if f["certain"] and f["value"]]
    rows += [f"- {f['kind'].capitalize()}: {f['value']}" for f in certain if f["kind"] in ("sender", "recipient")]
    # A long letter can name dozens of amounts. The ones that matter to the reader come first.
    amounts = sorted((f for f in certain if f["kind"] == "amount"), key=lambda f: _AMOUNT_ORDER.index(f["detail"]) if f["detail"] in _AMOUNT_ORDER else 9)
    if long:  # subtotals without their names only invite the model to recite them
        amounts = [f for f in amounts if f["detail"] in _AMOUNT_ORDER[:3]]
    rows += [f"- {AMOUNT_KINDS.get(f['detail'], 'Amount')}: {f['value']}" for f in amounts[:10]]
    rows += [f"- Ticked in the form: {f['detail']} {f['value']}".replace("  ", " ") for f in certain if f["kind"] == "choice"][:15]
    rows += [f"- Possible action: {ACTIONS[d['action']]}" for d in checked["deadlines"] if d["action"] != "other"]
    return "\n".join(rows)


_ADVICE = re.compile(r"\byou should\b|\bwe recommend\b|\bit is (?:best|advisable)\b|\bsie sollten\b|\bsollten sie\b(?! fragen)|empfehlen|ratsam|ننصح|يُنصح|ينبغي عليك", re.I)
_NOTHING_DUE = re.compile(r"nothing is due|no action|asks? (?:you )?(?:for|to do) nothing|(?:don't|do not) (?:need|have) to (?:do|react)|nichts (?:zu )?(?:tun|unternehmen)"
                          r"|kein(?:en)? handlungsbedarf|um nichts|keine (?:aktion|handlung)|müssen nicht(?:s)? (?:reagieren|tun)|لا يلزم|ليس عليك", re.I)
_ASKS_NOTHING = re.compile(_NOTHING_DUE.pattern + r"|\basks? nothing\b|(?:does|do|did) not (?:ask|request|require|contain|make)\b|\bno (?:\w+ )?(?:request|response|reply)\b|nothing (?:to do|is (?:asked|required))"
                           r"|bittet (?:um|zu) nichts|keine (?:\w+ )?(?:bitte|aufforderung)|لا تطلب|لا يوجد طلب", re.I)
# "It is purely informational" asks for nothing either, and sounds like an all-clear.
_ASKS_SOMETHING = {
    "en": re.compile(r"\b(?:ask|request|want|order|requir|demand|invit|remind|urge|need|must|has to|have to|please|can|may|could|expect|tell|warn|offer|advis|recommend|instruct)", re.I),
    "de": re.compile(r"bitte|forder|verlang|möcht|will\b|soll|muss|müss|kann|könn|darf|dürf|erinner|lädt|einlad|warn|rät|empf", re.I),
    "ar": re.compile(r"طلب|يرج|يجب|ينبغ|يمكن|تدعو|يدعو|تذك|يذك|تحذ|يحذ|نرجو|عليك"),
}
_MONEY = re.compile(r"[\d٠-٩][\d٠-٩.,٫٬]*\s?(?:€|euro?\b|eur\b|يورو)|(?:€|£|\$)\s?\d[\d.,]*", re.I)


_ASKS_FOR_A_RIGHT = {
    "en": re.compile(r"\b(?:ask|request|want|requir|tell|invit)\w*(?:\s+[\w’'-]+){0,4}?\s+to\s+(?:cancel|terminate|object|appeal|sue|withdraw from|go to court)\b", re.I),
    "de": re.compile(r"\b(?:bittet|fordert|verlangt)\b(?:(?!\soder\s)[^.!?]){0,80}?(?:\bzu (?:kündigen|widersprechen|widerrufen|klagen)\b|\b(?:widerspruch|einspruch|klage) (?:einzulegen|zu erheben))", re.I),
    "ar": re.compile(r"تطلب(?:\s+[^\s.]+){0,4}?\s+(?:بإلغاء|إلغاء|فسخ|إنهاء|الاعتراض|تقديم اعتراض|رفع دعوى)"),
}
# "Bitte kündigen Sie den Dauerauftrag" does ask for it.
_REALLY_ASKS = re.compile(r"\bbitte\s+(?:(?!können|kann)\w+\s+){0,8}?(?:kündig|widerruf|widerspr)|(?:kündigen|widerrufen) sie bitte"
                          r"|\bplease\s+(?:(?!can|may)\w+\s+){0,4}?(?:cancel|terminate|withdraw)|يرجى\s+(?:\S+\s+){0,3}?إلغاء", re.I)


def asks_for_a_right(text: str, letter: str, language: str) -> bool:
    """Whether a text says that the letter asks the reader to cancel, object or sue, which letters allow but hardly ever ask."""
    return bool(_ASKS_FOR_A_RIGHT[language].search(text)) and not _REALLY_ASKS.search(letter)


def request_or_gap(request: str, language: str) -> str:
    """Without the sentences that say that nothing is asked. A model must not conclude that, because a family would rely on it."""
    kept = [s for s in re.split(r"(?<=[.!?؟])(?<!\d\.)\s+", request.strip()) if s and not _ASKS_NOTHING.search(s)]
    return " ".join(kept) if _ASKS_SOMETHING[language].search(" ".join(kept)) else NO_REQUEST[ORDER.index(language)]


def problems(answer: dict, letter: str, language: str, facts: list[dict] = ()) -> list[str]:
    """Reasons not to trust an explanation as written. `facts` are the checked details."""
    text, found = " ".join(answer.values()), []
    if not answer.get("summary"):
        return ["The explanation is empty."]
    if any(money_role(letter, a) not in ("money", "bare") for m in _MONEY.finditer(text) for a in find_amounts(m.group())):
        found.append("It names an amount that is not in the letter.")
    due = [f["value"] for f in facts if f["kind"] == "amount" and f["detail"] == "payment_due" and f["certain"]]
    if due and not {Decimal(v.split()[0]) for v in due} & set(find_amounts(text)):
        found.append(f"It does not name the amount to pay: {' or '.join(due)}.")
    dates = {d.date for lang in ("de", "en") for d in find_dates(letter, lang)}
    if any(d.date not in dates for d in find_dates(text, language)):
        found.append("It names a date that is not in the letter.")
    if {(p.number, p.unit) for p in find_periods(text)} - {(p.number, p.unit) for p in find_periods(letter)}:
        found.append("It names a period that is not in the letter.")
    if asks_for_a_right(text, letter, language):
        found.append(ONLY_ALLOWED)
    if _ADVICE.search(text):
        found.append("It may contain advice. Helo explains, it does not advise.")
    if _NOTHING_DUE.search(text):
        found.append("It may say that nothing has to be done. Helo cannot know that.")
    return found
