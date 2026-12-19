"""R1: a letter that arrived by email, added as the saved email file (.eml).

The attachments are the letter: every PDF or photo in the email, also inside a forwarded email, in their order and
unchanged (R3). Small pictures placed in the email's text, such as logos and signatures, are left out. The email's own
text is not read yet. Nothing in the email is opened, run or followed: it is taken apart as data only (rule 8).
"""

from __future__ import annotations

from datetime import date
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import parsedate_to_datetime

from helo.reading.pages import file_kind

from .store import MAX_FILES, Refused, Upload

INLINE_PICTURE = 50 * 1024  # a picture in the text smaller than this is decoration, not a page of a letter


def looks_like_email(content: bytes, name: str = "") -> bool:
    if name.lower().endswith(".eml"):
        return True
    head = content[:2048].lower()
    return file_kind(content[:16]) is None and b"mime-version:" in head and (b"\nfrom:" in head or head.startswith(b"from:"))


def letter_of(content: bytes) -> tuple[list[Upload], date | None]:
    """The files that make the letter, and the day the email was sent."""
    message = BytesParser(policy=policy.default).parsebytes(content)
    if not isinstance(message, EmailMessage) or not message.keys():
        raise Refused("This file is not an email that Helo can open.", "email_unreadable")
    found: list[Upload] = []
    for part in message.walk():
        if part.is_multipart():
            continue
        payload = part.get_payload(decode=True)
        if not payload or file_kind(payload[:16]) is None:
            continue
        inline = part.get_content_disposition() == "inline" or (part.get_content_disposition() is None and not part.get_filename())
        if inline and part.get_content_maintype() == "image" and len(payload) < INLINE_PICTURE:
            continue
        found.append(Upload(payload, part.get_filename() or ""))
    if not found:
        raise Refused("This email has no letter attached as a PDF or a photo. Helo cannot read the text of an email yet.", "email_no_letter")
    if len(found) > MAX_FILES:
        raise Refused(f"This email has more than {MAX_FILES} attachments. Save the letter on its own and add that.", "email_too_many", most=MAX_FILES)
    try:
        sent = parsedate_to_datetime(str(message["date"])).date() if message["date"] else None
    except (TypeError, ValueError):
        sent = None
    return found, sent if sent and sent <= date.today() else None
