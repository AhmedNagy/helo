"""A one-page letter as a PDF, for tests that need a real file. Everything in it is made up."""

TEXT = ["Finanzamt Musterstadt", "Frau Erika Beispiel, Beispielweg 1, 99999 Musterstadt", "Musterstadt, 08.12.2026",
        "Bescheid 2025, Steuernummer 99/123/45678", "Bitte zahlen Sie den Betrag von 312,40 Euro bis zum 14.01.2027."]


def _pdf(lines: list[str]) -> bytes:
    body = "\n".join(f"BT /F1 11 Tf 70 {760 - 24 * i} Td ({line}) Tj ET" for i, line in enumerate(lines))
    objects = ["<</Type/Catalog/Pages 2 0 R>>", "<</Type/Pages/Kids[3 0 R]/Count 1>>",
               "<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R/Resources<</Font<</F1<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>>>>>>>",
               f"<</Length {len(body)}>>stream\n{body}\nendstream"]
    out, places = "%PDF-1.4\n", []
    for i, content in enumerate(objects, 1):
        places.append(len(out))
        out += f"{i} 0 obj{content}endobj\n"
    table = "".join(f"{place:010d} 00000 n \n" for place in places)
    return (out + f"xref\n0 5\n0000000000 65535 f \n{table}trailer<</Size 5/Root 1 0 R>>\nstartxref\n{len(out)}\n%%EOF").encode("latin-1")


PDF = _pdf(TEXT)
