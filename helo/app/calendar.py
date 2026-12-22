"""Deadlines as a calendar subscription (D49, R15-R17), in the iCalendar format of RFC 5545.

Each deadline of a letter that is not done becomes an all-day event with alarms, in the person's own calendar app. The
event says what is due and links to the letter. It names neither the sender nor amounts (D64): calendars are copied to
backups and other devices, which Helo does not control.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from uuid import UUID

KEEP_PAST = 30  # days a passed date stays in the calendar

ACTION = {
    "en": {"pay": "Pay", "object": "Last day to object", "sue": "Last day to go to court", "defend": "Last day to answer the court", "cancel": "Last day to cancel",
           "agree": "Say whether you agree", "reply": "Answer or send something", "appear": "Appointment", "expire": "Valid until",
           "other": "Something is due"},
    "de": {"pay": "Zahlen", "object": "Letzter Tag für Widerspruch oder Einspruch", "sue": "Letzter Tag für eine Klage",
           "defend": "Letzter Tag, um dem Gericht zu antworten",
           "cancel": "Letzter Tag zum Kündigen", "agree": "Sagen, ob Sie zustimmen", "reply": "Antworten oder etwas schicken",
           "appear": "Termin", "expire": "Gültig bis", "other": "Etwas ist fällig"},
    "ar": {"pay": "الدفع", "object": "آخر يوم للاعتراض", "sue": "آخر يوم للجوء إلى المحكمة", "defend": "آخر يوم للرد على المحكمة", "cancel": "آخر يوم للإلغاء",
           "agree": "التصريح بالموافقة أو عدمها", "reply": "الرد أو إرسال شيء", "appear": "موعد", "expire": "صالح حتى", "other": "شيء مستحق"},
}
KIND = {
    "en": {"tax_notice": "tax notice", "official_decision": "official decision", "court_payment_order": "court payment order",
           "enforcement_order": "enforcement order", "insurance_increase": "insurance", "rent_increase": "rent increase", "invoice": "bill",
           "payment_reminder": "payment reminder", "contract": "contract", "appointment": "appointment", "information": "letter",
           "identity_document": "ID card or permit", "certificate": "certificate", "payslip": "payslip", "other": "letter"},
    "de": {"tax_notice": "Steuerbescheid", "official_decision": "Bescheid", "court_payment_order": "Mahnbescheid",
           "enforcement_order": "Vollstreckungsbescheid", "insurance_increase": "Versicherung", "rent_increase": "Mieterhöhung", "invoice": "Rechnung",
           "payment_reminder": "Mahnung", "contract": "Vertrag", "appointment": "Termin", "information": "Brief",
           "identity_document": "Ausweis oder Aufenthaltstitel", "certificate": "Bescheinigung", "payslip": "Gehaltsabrechnung", "other": "Brief"},
    "ar": {"tax_notice": "إشعار ضريبي", "official_decision": "قرار رسمي", "court_payment_order": "أمر دفع من المحكمة",
           "enforcement_order": "أمر تنفيذ", "insurance_increase": "تأمين", "rent_increase": "زيادة الإيجار", "invoice": "فاتورة",
           "payment_reminder": "تذكير بالدفع", "contract": "عقد", "appointment": "موعد", "information": "رسالة",
           "identity_document": "بطاقة هوية أو تصريح", "certificate": "شهادة", "payslip": "كشف راتب", "other": "رسالة"},
}
WORDS = {
    "en": {"letter": "letter", "confirm": "please confirm the date", "careful": "Check this suspicious letter before you act", "open": "Open the letter in Helo",
           "found": "Helo found this date in the letter. You confirmed it.", "unconfirmed": "Helo found this date in the letter. Compare it with the letter and confirm it in Helo.",
           "calendar": "Helo: letters", "soon": "Due in a week", "tomorrow": "Due tomorrow", "today": "Today"},
    "de": {"letter": "Brief", "confirm": "Datum bitte bestätigen", "careful": "Diesen verdächtigen Brief prüfen, bevor Sie handeln", "open": "Den Brief in Helo öffnen",
           "found": "Helo hat dieses Datum im Brief gefunden. Sie haben es bestätigt.", "unconfirmed": "Helo hat dieses Datum im Brief gefunden. Vergleichen Sie es mit dem Brief und bestätigen Sie es in Helo.",
           "calendar": "Helo: Briefe", "soon": "In einer Woche fällig", "tomorrow": "Morgen fällig", "today": "Heute"},
    "ar": {"letter": "رسالة", "confirm": "يُرجى تأكيد التاريخ", "careful": "تحقق من هذه الرسالة المشبوهة قبل أن تتصرف", "open": "افتح الرسالة في Helo",
           "found": "وجد Helo هذا التاريخ في الرسالة. لقد أكّدته.", "unconfirmed": "وجد Helo هذا التاريخ في الرسالة. قارنه بالرسالة وأكّده في Helo.",
           "calendar": "Helo: الرسائل", "soon": "مستحق بعد أسبوع", "tomorrow": "مستحق غدًا", "today": "اليوم"},
}
# When to remind, as offsets from the start of the all-day event (midnight): 9:00 a week before, and 9:00 the day before.
ALARMS = {
    "default": [("-P6DT15H", "soon"), ("-PT15H", "tomorrow")],
    "appear": [("-PT15H", "tomorrow"), ("PT7H", "today")],
    "expire": [("-P29DT15H", "soon"), ("-P6DT15H", "soon")],
}


@dataclass(frozen=True)
class Due:
    document: UUID
    number: int
    title: str
    type: str | None
    key: str
    action: str
    date: date
    confirmed: bool
    careful: bool
    certain: bool = True  # False: Helo itself is not sure of the date


def dues(letters: list[dict], person: UUID | None = None, today: date | None = None) -> list[Due]:
    """From the overview's letters: dated deadlines of letters not done, for one person and the whole household if asked."""
    today = today or date.today()
    out = []
    for d in letters:
        r = d["result"]
        if d["done"] or not r or r["error"] or (person and d.get("concerns") not in (None, person)):
            continue
        for x in r["deadlines"]:
            when = x["answer"] or x["date"]
            if when is None or when < today - timedelta(days=KEEP_PAST):
                continue
            out.append(Due(d["id"], d["number"], d["title"], r["type"], x["key"], x["action"], when, x["answer"] is not None, r["warnings"] > 0, x["certain"]))
    return sorted(out, key=lambda x: (x.date, x.number))


def escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\\n").replace("\n", "\\n")


def fold(line: str) -> str:
    """Lines longer than 75 octets continue on the next line after a space, never inside a UTF-8 character."""
    out, part = [], b""
    for ch in line:
        encoded = ch.encode()
        if len(part) + len(encoded) > (75 if not out else 74):
            out.append(part.decode())
            part = b""
        part += encoded
    out.append(part.decode())
    return "\r\n ".join(out)


def ics(items: list[Due], language: str, link: str, now: datetime | None = None) -> str:
    """`link`: the app's address, such as https://your-mac.local:8400. Every event links to its letter."""
    w, actions, kinds = WORDS[language], ACTION[language], KIND[language]
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Helo//Letters//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
             f"X-WR-CALNAME:{escape(w['calendar'])}", "REFRESH-INTERVAL;VALUE=DURATION:PT1H", "X-PUBLISHED-TTL:PT1H"]
    for x in items:
        what = x.title or kinds.get(x.type or "other", kinds["other"])
        if x.careful:  # never "Pay" for a letter that may be a scam: the alarm must not push anybody to act on it
            summary = f"{w['careful']}: {what} ({w['letter']} {x.number})"
        else:
            summary = f"{actions.get(x.action, actions['other'])}: {what} ({w['letter']} {x.number})" + ("" if x.confirmed or x.certain else f" – {w['confirm']}")
        url = f"{link}/letters/{x.document}"
        lines += ["BEGIN:VEVENT", f"UID:{x.document}-{x.key.replace(':', '-')}@helo", f"DTSTAMP:{stamp}",
                  f"DTSTART;VALUE=DATE:{x.date:%Y%m%d}", f"DTEND;VALUE=DATE:{x.date + timedelta(days=1):%Y%m%d}",
                  f"SUMMARY:{escape(summary)}",
                  f"DESCRIPTION:{escape(w['found'] if x.confirmed else w['unconfirmed'])}\\n\\n{escape(w['open'])}: {escape(url)}",
                  f"URL:{url}", "TRANSP:TRANSPARENT", f"STATUS:{'CONFIRMED' if x.confirmed else 'TENTATIVE'}"]
        for trigger, word in ALARMS.get(x.action, ALARMS["default"]):
            lines += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{escape(w[word] + ': ' + summary)}",
                      f"TRIGGER;RELATED=START:{trigger}", "END:VALARM"]
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold(l) for l in lines) + "\r\n"
