"""Find dates, periods and amounts in text. No AI: every value can be explained."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def western(text: str) -> str:
    """Arabic-Indic digits to 0-9. Keeps the length, so positions stay valid."""
    return text.translate(_DIGITS)


_MONTHS: dict[str, int] = {}
for _number, _names in enumerate([
    "januar jan jänner january يناير", "februar feb february فبراير", "märz mär maerz mrz march mar مارس",
    "april apr أبريل ابريل", "mai may مايو", "juni jun june يونيو", "juli jul july يوليو",
    "august aug أغسطس اغسطس", "september sep sept سبتمبر", "oktober okt october oct أكتوبر اكتوبر",
    "november nov نوفمبر", "dezember dez december dec ديسمبر",
], 1):
    for _n in _names.split():
        _MONTHS[_n] = _number

_HIJRI = {n: i for i, names in enumerate([
    "محرم", "صفر", "ربيع الأول|ربيع الاول", "ربيع الآخر|ربيع الثاني", "جمادى الأولى|جمادى الاولى", "جمادى الآخرة|جمادى الثانية",
    "رجب", "شعبان", "رمضان", "شوال", "ذو القعدة|ذي القعدة", "ذو الحجة|ذي الحجة",
], 1) for n in names.split("|")}

_M = "|".join(sorted(map(re.escape, _MONTHS), key=len, reverse=True))
_H = "|".join(sorted(map(re.escape, _HIJRI), key=len, reverse=True))
_DATE = re.compile(rf"""
    (?P<iso>\b\d{{4}}-\d{{2}}-\d{{2}}\b)
  | (?<![\d.,])(?P<d1>\d{{1,2}})\s?(?P<sep>[./])\s?(?P<m1>\d{{1,2}})\s?(?P=sep)\s?(?P<y1>\d{{4}}|\d{{2}})(?![\d])
  | (?<![\d.,])(?P<hd>\d{{1,2}})\s+(?P<hm>{_H})\s+(?P<hy>1[34]\d\d)
  | (?<![\d.,])(?P<d2>\d{{1,2}})(?:\.|st|nd|rd|th)?\s*(?P<m2>{_M})\b\.?,?(?:\s*(?P<y2>\d{{4}}))?
  | \b(?P<m3>{_M})\.?\s+(?P<d3>\d{{1,2}})(?:st|nd|rd|th)?\b(?:,?\s+(?P<y3>\d{{4}}))?
  | (?<![\d.,])(?P<d4>\d{{1,2}})\.\s?(?P<m4>\d{{1,2}})\.(?!\s?\d)
""", re.VERBOSE | re.IGNORECASE)


@dataclass(frozen=True)
class FoundDate:
    start: int
    end: int
    date: date
    doubt: str | None = None


def from_hijri(year: int, month: int, day: int) -> date:
    """Tabular Islamic calendar. Official calendars can differ by a day."""
    days = day + (59 * (month - 1) + 1) // 2 + (year - 1) * 354 + (3 + 11 * year) // 30
    return date(622, 7, 18) + timedelta(days=days - 1)


def find_dates(text: str, language: str = "de", reference: date | None = None) -> list[FoundDate]:
    """Every date in the text. `reference` fills in a missing year with the next such day."""
    found = []
    for m in _DATE.finditer(western(text)):
        g, doubt = m.groupdict(), None
        try:
            if g["iso"]:
                value = date.fromisoformat(g["iso"])
            elif g["d1"]:
                day, month, year = int(g["d1"]), int(g["m1"]), int(g["y1"])
                year += 2000 if year < 100 else 0
                if 1300 < year < 1500:
                    value, doubt = from_hijri(year, month, day), "Converted from the Hijri calendar, which can differ by a day."
                else:
                    if g["sep"] == "/" and language == "en" and day != month:
                        if month > 12:
                            day, month = month, day
                        elif day <= 12:
                            other = date(year, day, month)
                            first = min(date(year, month, day), other)
                            found.append(FoundDate(m.start(), m.end(), first, "Day and month could be swapped, so Helo uses the earlier date."))
                            continue
                    value = date(year, month, day)
            elif g["hd"]:
                value = from_hijri(int(g["hy"]), _HIJRI[g["hm"]], int(g["hd"]))
                doubt = "Converted from the Hijri calendar, which can differ by a day."
            else:
                i = next(i for i in "234" if g["d" + i])
                day = int(g["d" + i])
                month = int(g["m4"]) if i == "4" else _MONTHS[g["m" + i].lower()]
                year = g.get("y" + i)
                if year:
                    value = date(int(year), month, day)
                elif reference:
                    value = date(reference.year, month, day)
                    if value < reference:
                        value = date(reference.year + 1, month, day)
                    doubt = "The letter does not state the year."
                else:
                    continue
        except (ValueError, KeyError):
            continue  # not a real date, such as 31.02.
        found.append(FoundDate(m.start(), m.end(), value, doubt))
    return found


# --- Periods ----------------------------------------------------------------------

_WORDS = {
    "ein": 1, "einem": 1, "einen": 1, "einer": 1, "eines": 1, "eine": 1, "zwei": 2, "zweier": 2, "drei": 3, "dreier": 3, "vier": 4,
    "fünf": 5, "sechs": 6, "sieben": 7, "acht": 8, "zehn": 10, "vierzehn": 14, "zwanzig": 20, "dreißig": 30,
    "one": 1, "a": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "ten": 10, "fourteen": 14, "thirty": 30,
}
_PERIOD = re.compile(
    rf"\b(?P<n>\d{{1,3}}|{'|'.join(sorted(_WORDS, key=len, reverse=True))})[\s-]+(?:\([^)]{{1,12}}\)\s*)?(?:(?:aufeinanderfolgenden?|calendar|vollen?)\s+)?"
    r"(?P<u>werktag\w*|arbeitstag\w*|kalendertag\w*|tag(?:e|en|es)?|wochen?|monat(?:e|en|s)?|working days?|business days?|days?|weeks?|months?)\b",
    re.IGNORECASE)
_SECOND_MONTH = re.compile(r"(?:ablauf|ende) des (?P<n>zweiten|dritten|2\.|3\.) (?:kalender)?monats", re.IGNORECASE)
_ARABIC_PERIOD = [
    (re.compile(r"(\d{1,3})\s*(?:يوم|أيام|ايام)"), "days"), (re.compile(r"(\d{1,2})\s*(?:أسابيع|اسابيع|أسبوع|اسبوع)"), "weeks"),
    (re.compile(r"(\d{1,2})\s*(?:أشهر|اشهر|شهر)"), "months"),
]
_ARABIC_FIXED = [("أسبوعين", 2, "weeks"), ("اسبوعين", 2, "weeks"), ("شهرين", 2, "months"), ("خلال شهر", 1, "months"),
                 ("خلال أسبوع", 1, "weeks"), ("خلال اسبوع", 1, "weeks"), ("ثلاثين يوم", 30, "days"), ("أربعة عشر يوم", 14, "days")]


@dataclass(frozen=True)
class FoundPeriod:
    start: int
    end: int
    number: int
    unit: str
    doubt: str | None = None


def find_periods(text: str) -> list[FoundPeriod]:
    plain, found = western(text), []
    for m in _SECOND_MONTH.finditer(plain):
        found.append(FoundPeriod(m.start(), m.end(), 2 if m["n"].lower() in ("zweiten", "2.") else 3, "calendar_months"))
    for m in _PERIOD.finditer(plain):
        number = int(m["n"]) if m["n"].isdigit() else _WORDS[m["n"].lower()]
        unit = m["u"].lower()
        doubt = "Counted in calendar days, because working days are not supported yet." if re.match("werktag|arbeitstag|working|business", unit) else None
        unit = "weeks" if unit.startswith(("woche", "week")) else "months" if unit.startswith("mon") else "days"
        found.append(FoundPeriod(m.start(), m.end(), number, unit, doubt))
    for pattern, unit in _ARABIC_PERIOD:
        found += [FoundPeriod(m.start(), m.end(), int(m[1]), unit) for m in pattern.finditer(plain)]
    for words, number, unit in _ARABIC_FIXED:
        if (i := plain.find(words)) >= 0:
            found.append(FoundPeriod(i, i + len(words), number, unit))
    return sorted(found, key=lambda p: p.start)


_STARTS = [
    ("service", r"zustellung|zugestellt|\bservice of\b|\bserved\b"),
    ("notification", r"bekanntgabe|bekannt ?gegeben|bekannt ?gemacht|\bnotif(?:ied|ication)"),
    ("printed", r"rechnungsdatum|datum dieses|ab datum|(?:date of|from the date of) (?:this|the) (?:letter|invoice|notice)|invoice date|تاريخ (?:هذا|هذه|الفاتورة|الخطاب)"),
    ("arrival", r"zugang|erhalt|eingang|empfang|zugegangen|receipt|receiv|استلام|تسلم|وصول"),
]


def start_of_period(text: str) -> str:
    """What the period counts from, taken from the first matching words."""
    hits = [(m.start(), name) for name, pattern in _STARTS if (m := re.search(pattern, text, re.IGNORECASE))]
    return min(hits)[1] if hits else "unknown"


# --- Amounts ------------------------------------------------------------------------

_AMOUNT = re.compile(r"(?<![\d.,])\d{1,3}(?:[.,\s '٬٫]\d{3})*(?:[.,٫](?:\d{2}|-))?(?![\d])|(?<![\d.,])\d+(?:[.,٫]\d{2})?(?![\d])")


def find_amounts(text: str) -> list[Decimal]:
    return [value for value, _ in _amounts(text)]


_MONEY_AFTER = re.compile(r"\s?(?:€|£|\$|eur(?:o|os)?\b|gbp\b|usd\b|chf\b|egp\b|sar\b|aed\b|يورو|جنيه|ريال|درهم|دولار|ر\.\s?س|ج\.\s?م|د\.\s?إ)", re.I)
_MONEY_BEFORE = re.compile(r"(?:€|£|\$|\b(?:eur|euro|gbp|usd|chf|egp|sar|aed))\s?$", re.I)
_UNIT_AFTER = re.compile(r"\s?(?:%|‰|°|[kmg]?wh\b|kw\b|ct\b|cents?\b|prozent|percent|m²|m³|m[23]\b|qm\b|cbm\b|km\b|cm\b|mm\b|kg\b|liter\b|stück\b|stk\b|personen\b|persons\b|people\b"
                         r"|tag(?:e|en)?\b|woche(?:n)?\b|monat(?:e|en)?\b|jahr(?:e|en)?\b|days?\b|weeks?\b|months?\b|years?\b|std\b|stunden?\b|hours?\b|uhr\b|punkte?\b|points?\b)", re.I)


def money_role(text: str, value: Decimal) -> str | None:
    """What a number is in this text: "money", "unit" (3.577 kWh), "bare", or None if it is not there."""
    plain, roles = western(text), set()
    for found, (start, end) in _amounts(text):
        if found == value:
            roles.add("money" if _MONEY_AFTER.match(plain, end) or _MONEY_BEFORE.search(plain[max(0, start - 6): start])
                      else "unit" if _UNIT_AFTER.match(plain, end) else "bare")
    return next((r for r in ("money", "bare", "unit") if r in roles), None)


def _amounts(text: str) -> list[tuple[Decimal, tuple[int, int]]]:
    values = []
    for m in _AMOUNT.finditer(western(text)):
        raw = re.sub(r"[\s '٬]", "", m.group()).replace("٫", ".").replace(",-", "").replace(".-", "")
        cents = re.search(r"[.,](\d{2})$", raw)
        whole = re.sub(r"[.,]", "", raw[: cents.start()] if cents else raw)
        values.append((Decimal(f"{whole}.{cents[1] if cents else '00'}"), m.span()))
    return values


def currency_of(text: str) -> str | None:
    for code, pattern in [("EUR", r"€|\beuro?\b|يورو"), ("GBP", r"£|\bgbp\b"), ("USD", r"\$|\busd\b|دولار"), ("CHF", r"\bchf\b"), ("EGP", r"\begp\b|جنيه|ج\.\s?م"),
                          ("SAR", r"\bsar\b|ريال|ر\.\s?س"), ("AED", r"\baed\b|درهم|د\.\s?إ")]:
        if re.search(pattern, text, re.IGNORECASE):
            return code
    return None


# --- Passages that look like a deadline ----------------------------------------------

_CUE = re.compile(
    r"(?:\bbis\b|spätestens|innerhalb|binnen|\bfrist|fällig|zahlbar|termin am|\bwithin\b|no later than|\bdue\b|\bby\b|\buntil\b|\bbefore\b|deadline"
    r"|خلال|قبل|أقصاه|اقصاه|حتى|موعد|ستح[قف]ا[قف]|تستحق)", re.IGNORECASE)
# "vom 1.1.2027 bis 31.12.2027" is a time span. "von 312,40 € bis 8.4.2027" is not.
_RANGE = re.compile(r"\b(?:vom|von|from|between|ab|zeitraum:?|period:?)\s+(?:dem\s+)?\d{1,2}(?![^€£$]*\beur)(?:\.\s?\d|/\d|\.?\s?[a-zä])[^€£$]{0,18}$", re.IGNORECASE)


_DATE_BEFORE = re.compile(r"\b\d{1,2}\.\s?\d{1,2}\.\s?(?:\d{4})?\s*(?:bis|-|–|until|to)\s*(?:zum\s+)?$", re.IGNORECASE)  # "01.01.2023 bis "
_APPOINTMENT = re.compile(r"\btermin\b|\buhr\b|appointment|\bo'clock\b|\b\d{1,2}(?::\d\d)?\s?[ap]m\b|einladung|laden (?:wir )?sie|موعدكم|الساعة", re.IGNORECASE)


def is_time_span(text: str, start: int) -> bool:
    """True if the date at `start` is the end of a span such as "vom 11.1. bis 15.1."."""
    before = text[max(0, start - 60):start]
    if _DATE_BEFORE.search(before):
        return True
    cues = list(_CUE.finditer(before))
    return bool(cues and _RANGE.search(before[: cues[-1].start()]))


@dataclass(frozen=True)
class Hint:
    start: int
    end: int
    date: date | None = None
    number: int | None = None
    unit: str | None = None


def deadline_hints(text: str, language: str, reference: date | None) -> list[Hint]:
    """A second, independent look for deadlines, so that one missed by the model is noticed."""
    hints = []
    spans = [(d.start, d.end, dict(date=d.date)) for d in find_dates(text, language, reference)]
    spans += [(p.start, p.end, dict(number=p.number, unit=p.unit)) for p in find_periods(text)]
    for start, end, value in spans:
        before = text[max(0, start - 60):start]
        cues = list(_CUE.finditer(before)) or (list(_CUE.finditer(text[start:end])) if "unit" in value else [])
        appointment = "date" in value and _APPOINTMENT.search(text[max(0, start - 45): end + 25])
        if not (cues or appointment) or is_time_span(text, start):
            continue
        if "date" in value and reference and value["date"] <= reference:
            continue
        hints.append(Hint(start, end, **value))
    return sorted(hints, key=lambda h: h.start)
