"""The one unencrypted page: how a phone starts trusting Helo. It offers Helo's certificate and the steps, nothing else.

Whatever else is asked for here is sent to the encrypted address. No letter, name or household is ever shown here.
"""

from __future__ import annotations

import html

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

STEPS = {
    "en": {
        "title": "Set up this phone for Helo",
        "intro": "Do this once on each phone or computer. Then Helo's pages are encrypted, and the phone can check that it is talking to your Helo.",
        "download": "Download Helo's certificate",
        "iphone": "iPhone or iPad",
        "iphone_steps": [
            "Open this page in Safari, and tap “Download Helo's certificate”. Allow the download.",
            "Open Settings. Tap “Profile Downloaded” near the top, or go to General, then VPN & Device Management. Tap the Helo profile, then Install.",
            "Go to Settings, General, About, Certificate Trust Settings. Turn on “Helo at home”.",
        ],
        "android": "Android",
        "android_steps": [
            "Tap “Download Helo's certificate”.",
            "Open Settings and search for “CA certificate”. Choose Install anyway, and pick the downloaded file.",
        ],
        "compare": "Before you trust it, compare this code with the one in the terminal on the computer that runs Helo:",
        "then": "Then open Helo:",
    },
    "de": {
        "title": "Dieses Telefon für Helo einrichten",
        "intro": "Das ist einmal auf jedem Telefon oder Computer nötig. Danach sind Helos Seiten verschlüsselt, und das Telefon kann prüfen, dass es mit Ihrem Helo spricht.",
        "download": "Helos Zertifikat laden",
        "iphone": "iPhone oder iPad",
        "iphone_steps": [
            "Öffnen Sie diese Seite in Safari und tippen Sie auf „Helos Zertifikat laden“. Erlauben Sie das Laden.",
            "Öffnen Sie die Einstellungen. Tippen Sie oben auf „Profil geladen“, oder gehen Sie zu Allgemein, dann VPN und Geräteverwaltung. Tippen Sie auf das Helo-Profil, dann auf Installieren.",
            "Gehen Sie zu Einstellungen, Allgemein, Info, Zertifikatsvertrauenseinstellungen. Schalten Sie „Helo at home“ ein.",
        ],
        "android": "Android",
        "android_steps": [
            "Tippen Sie auf „Helos Zertifikat laden“.",
            "Öffnen Sie die Einstellungen und suchen Sie nach „CA-Zertifikat“. Wählen Sie Trotzdem installieren und dann die geladene Datei.",
        ],
        "compare": "Bevor Sie ihm vertrauen, vergleichen Sie diesen Code mit dem im Terminal des Computers, auf dem Helo läuft:",
        "then": "Dann öffnen Sie Helo:",
    },
    "ar": {
        "title": "إعداد هذا الهاتف لـ Helo",
        "intro": "افعل هذا مرة واحدة على كل هاتف أو حاسوب. بعدها تصبح صفحات Helo مشفّرة، ويستطيع الهاتف التحقق من أنه يتصل بـ Helo الخاص بك.",
        "download": "نزّل شهادة Helo",
        "iphone": "iPhone أو iPad",
        "iphone_steps": [
            "افتح هذه الصفحة في Safari، واضغط «نزّل شهادة Helo». اسمح بالتنزيل.",
            "افتح الإعدادات. اضغط «تم تنزيل ملف التعريف» في الأعلى، أو اذهب إلى عام ثم إدارة VPN والجهاز. اضغط ملف Helo ثم تثبيت.",
            "اذهب إلى الإعدادات ثم عام ثم حول ثم إعدادات الثقة بالشهادات. فعّل «Helo at home».",
        ],
        "android": "Android",
        "android_steps": [
            "اضغط «نزّل شهادة Helo».",
            "افتح الإعدادات وابحث عن «شهادة CA». اختر التثبيت على أي حال، ثم الملف الذي نزّلته.",
        ],
        "compare": "قبل أن تثق بها، قارن هذا الرمز بالرمز الظاهر في الطرفية على الحاسوب الذي يشغّل Helo:",
        "then": "ثم افتح Helo:",
    },
}


def create_setup(certificate: bytes, fingerprint: str, app_urls: list[str]) -> FastAPI:
    app_url = app_urls[0]
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.update({"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'",
                                 "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store"})
        return response

    @app.get("/")
    def page(lang: str = "en"):
        w = STEPS.get(lang, STEPS["en"])
        e = html.escape
        steps = lambda items: "".join(f"<li>{e(i)}</li>" for i in items)  # noqa: E731
        choose = " · ".join(f'<a href="/?lang={k}" lang="{k}">{n}</a>' for k, n in (("de", "Deutsch"), ("en", "English"), ("ar", "العربية")))
        body = f"""<!doctype html><html lang="{lang if lang in STEPS else 'en'}" dir="{'rtl' if lang == 'ar' else 'ltr'}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="color-scheme" content="light dark"><title>{e(w['title'])}</title>
<style>body{{font:18px/1.5 -apple-system,system-ui,sans-serif;max-width:640px;margin:0 auto;padding:24px 18px}}
a.button{{display:inline-block;padding:14px 20px;border-radius:8px;background:#1b4c9c;color:#fff;text-decoration:none;font-weight:600}}
li{{margin:8px 0}} code{{font-size:1.05em;word-spacing:.3em}}</style></head><body>
<p>{choose}</p><h1>{e(w['title'])}</h1><p>{e(w['intro'])}</p>
<p><a class="button" href="/helo.crt">{e(w['download'])}</a></p>
<p>{e(w['compare'])}<br><code dir="ltr">{e(fingerprint)}</code></p>
<h2>{e(w['iphone'])}</h2><ol>{steps(w['iphone_steps'])}</ol>
<h2>{e(w['android'])}</h2><ol>{steps(w['android_steps'])}</ol>
<p>{e(w['then'])}</p><ul>{"".join(f'<li><a href="{e(u)}" dir="ltr">{e(u)}</a></li>' for u in app_urls)}</ul></body></html>"""
        return HTMLResponse(body)

    @app.get("/helo.crt")
    def download():
        return Response(certificate, media_type="application/x-x509-ca-cert", headers={"Content-Disposition": 'attachment; filename="helo.crt"'})

    @app.api_route("/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"])
    def elsewhere(rest: str):
        return RedirectResponse(app_url, 308)

    return app
