"""واجهة ويب بسيطة (مكتبة بايثون القياسية فقط)."""
import html
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer

import aggregator
import fetcher

PAGE = """<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>نظام الخبراء المتعدد</title>
<style>body{{font-family:system-ui,Tahoma,sans-serif;max-width:760px;margin:2rem auto;padding:0 1rem;background:#f6f7f9;color:#222}}
form{{display:flex;gap:.5rem}}input{{flex:1;padding:.7rem;font-size:1rem;border:1px solid #bbb;border-radius:8px}}
button{{padding:.7rem 1.2rem;font-size:1rem;border:0;border-radius:8px;background:#1f6feb;color:#fff}}
.card{{background:#fff;border-radius:10px;padding:1rem;margin-top:1rem;box-shadow:0 1px 3px #0002}}
.tag{{display:inline-block;background:#e3efff;border-radius:99px;padding:.1rem .7rem;margin-inline-end:.4rem;font-size:.9rem}}
.no{{background:#ffe3e3}}pre{{white-space:pre-wrap;font-family:inherit;margin:.3rem 0}}small{{color:#666;overflow-wrap:anywhere}}body{{overflow-wrap:anywhere}}</style>
<h1>نظام الخبراء المتعدد</h1>
<form><input name="q" value="{q}" placeholder="اكتب سؤالك بالعربية أو الإنجليزية، مثل: كم عدد سكان مصر في 2020"><button>اسأل</button></form>
<small>الوضع: {mode}</small>{body}</html>"""


def render(q):
    if not q:
        return PAGE.format(q="", mode=fetcher.MODE, body="")
    r = aggregator.ask(q)
    tags = "".join(f'<span class="tag">{html.escape(n)}</span>' for n in r.routed_to) or '<span class="tag no">لا أحد</span>'
    contrib = "".join(f'<span class="tag">{html.escape(n)}</span>' for n in r.contributors) or '<span class="tag no">لا أحد</span>'
    detail = "".join(
        f"<p><b>{html.escape(a.specialist)}</b> ({'موثق' if a.grounded else 'غير موثق'}): {html.escape(a.text[:400])}"
        + (f'<br><small>{html.escape(urllib.parse.unquote(a.source))}</small>' if a.source else "") + "</p>" for a in r.answers)
    body = (f'<div class="card"><b>الإجابة النهائية</b><pre>{html.escape(r.final)}</pre>'
            f'<p>المتخصصون الذين ساهموا: {contrib}</p></div>'
            f'<div class="card"><b>قرار الموجّه</b><p>{tags} <small>{html.escape(r.route_reason)}</small></p>{detail}</div>')
    return PAGE.format(q=html.escape(q, quote=True), mode=fetcher.MODE, body=body)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("q", [""])[0].strip()
        data = render(q).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


def serve(port=8000):
    print(f"http://localhost:{port}  (Ctrl+C للإيقاف)")
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()
