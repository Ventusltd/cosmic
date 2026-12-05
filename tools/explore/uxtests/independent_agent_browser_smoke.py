#!/usr/bin/env python3
"""Chromium-only, offline artifact smoke test. Read-only.

Usage: python independent_agent_browser_smoke.py /path/to/extracted-pages-root
Requires: pip install playwright && python -m playwright install chromium

Browser navigation is blocked by the reviewing agent's sandbox; this script
uses set_content() and intercepts local CSS/JS/JSON requests with exact file
bytes from the downloaded artifact. It returns 503 to external requests.
This can check local script rendering, errors and layout, but CANNOT establish
live-origin search, external data loading, routing, WebKit or phone performance.
"""
import json
import mimetypes
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

from playwright.sync_api import sync_playwright

root = Path(sys.argv[1]).resolve()
origin = "https://agent-artifact.local/"
pages = [
    ("explore-code/index.html", 390),
    ("explore-code/more.html", 390),
    ("explore-code/s/0056.html", 390),
    ("explore-code/kuiper/index.html", 390),
    ("explore-code/pilot/index.html", 390),
    ("explore-code/index.html", 1366),
    ("explore-code/kuiper/index.html", 1366),
    ("explore-code/pilot/index.html", 1366),
]
rows = []
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    for rel, width in pages:
        pg = browser.new_page(viewport={"width": width, "height": 844 if width == 390 else 768},
                              is_mobile=width == 390, has_touch=width == 390)
        errors, missing, external = [], [], []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        def serve(route, request):
            url = urlparse(request.url)
            target = root / unquote(url.path).lstrip("/")
            if url.netloc == "agent-artifact.local" and target.is_file() and root in target.resolve().parents:
                route.fulfill(status=200, body=target.read_bytes(),
                              content_type=mimetypes.guess_type(target.name)[0] or "application/octet-stream",
                              headers={"Access-Control-Allow-Origin": "*"})
            elif url.netloc == "agent-artifact.local":
                missing.append(request.url)
                route.fulfill(status=404, body="missing local artifact")
            else:
                external.append(request.url)
                route.fulfill(status=503, body="external networks intentionally not tested",
                              headers={"Access-Control-Allow-Origin": "*"})
        pg.route("**/*", serve)
        source = (root / rel).read_text(errors="replace")
        base = origin + rel.rsplit("/", 1)[0] + "/"
        source = re.sub(r"<head(\s[^>]*)?>",
                        lambda m: m.group(0) + '<base href="' + base + '">',
                        source, count=1, flags=re.I)
        try:
            pg.set_content(source, wait_until="domcontentloaded", timeout=15000)
            pg.wait_for_timeout(600)
            details = pg.evaluate("""() => ({
                viewport: innerWidth,
                document_width: document.documentElement.scrollWidth,
                horizontal_overflow: document.documentElement.scrollWidth > innerWidth + 1,
                visible_text: document.body.innerText.slice(0, 200)
            })""")
            rows.append({"path": rel, "width": width, "title": pg.title(),
                         "metrics": details, "page_errors": errors[:10],
                         "missing_local_assets": missing[:10],
                         "external_requests_refused": len(set(external))})
        except Exception as exc:
            rows.append({"path": rel, "width": width, "exception": str(exc)[:500]})
        finally:
            pg.close()
    browser.close()
print(json.dumps({"method": "offline artifact proxy; NOT a live website test", "pages": rows}, indent=2))
