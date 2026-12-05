#!/usr/bin/env python3
"""Headless Chromium check of the repokuiper pages at four screen sizes.

Serves the output folder over http, opens each page, and records: console errors, frame timing
(draw cost and frame interval over a frame loop), JS layout vs build.py layout parity, a screenshot,
and on the phone a tapped body's card. Prints one JSON report; exit 1 on any failure.

    python3 verify_playwright.py [--out /tmp/vk/3/kuiper] [--shots /tmp/vk/3/shots] repo ...
"""
import argparse
import functools
import http.server
import json
import os
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build  # noqa: E402

from playwright.sync_api import sync_playwright  # noqa: E402

ALL_SIZES = [("phone", 390, 844, True), ("tablet", 820, 1180, True), ("laptop", 1366, 768, False), ("desktop", 1920, 1080, False)]
SIZES = [s for s in ALL_SIZES if s[0] in ("phone", "laptop")] if os.environ.get("RK_ALL_SIZES") != "1" else ALL_SIZES


def serve(folder):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    h = functools.partial(Quiet, directory=folder)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=build.DEFAULT_OUT)
    ap.add_argument("--shots", default="/tmp/vk/3/shots")
    ap.add_argument("repos", nargs="*", default=["index", "gridatlas", "satnav", "ventus-grid-engine", "law", "globalgrid2050"])
    a = ap.parse_args(argv)
    os.makedirs(a.shots, exist_ok=True)
    srv = serve(a.out)
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    report, ok = [], True
    with sync_playwright() as p:
        br = p.chromium.launch()
        for name, w, h, touch in SIZES:
            ctx = br.new_context(viewport={"width": w, "height": h}, device_scale_factor=2 if touch else 1,
                                 has_touch=touch, is_mobile=touch)
            ctx.add_init_script("try { localStorage.setItem('kuiper-nav-hint-v1', '1'); } catch (e) {}")  # returning visitor
            for repo in a.repos:
                page = ctx.new_page()
                errors = []
                # a 404 for a sibling site section (../seethrough/, ../pilot/: present on the live site, optional links)
                # is not an error of this page; a 404 for a Kuiper file beside the page is
                page.on("console", lambda m, e=errors: m.type == "error" and not m.text.startswith("Failed to load resource") and e.append(m.text))
                page.on("response", lambda r, e=errors: r.status >= 400 and "/" not in r.url.split("/", 3)[3] and e.append(f"{r.status} {r.url}"))
                page.on("pageerror", lambda x, e=errors: e.append(str(x)))
                page.goto(url + build.slug(repo) + ".html")
                page.wait_for_function("window.__rk && window.__rk.ready", timeout=15000)
                page.wait_for_timeout(1500)  # a frame loop of ~90 frames
                stats = page.evaluate("__rk.stats()")
                bench = page.evaluate("__rk.bench(120)")
                rec = {"size": name, "repo": repo, "errors": errors, "raf_dt_mean": round(stats["dt_mean"], 1),
                       "draw_ms_mean": round(bench["mean"], 2), "draw_ms_p50": round(bench["p50"], 2), "draw_ms_p95": round(bench["p95"], 2),
                       "sideways": page.evaluate("document.documentElement.scrollWidth > innerWidth + 1"),
                       "kuiper_api": page.evaluate("!!(window.KUIPER && KUIPER.ready && KUIPER.version === 1)"),
                       "modules": page.evaluate("[...document.scripts].map(s => s.getAttribute('src')).filter(s => s && s.startsWith('repokuiper-'))"),
                       "lod": page.evaluate("__rk.lod()")}
                if repo != "index":
                    d = json.load(open(os.path.join(a.out, build.slug(repo) + ".json")))
                    fx, files = build.layout(d["folders"], d["files"], d["band"])
                    js = page.evaluate("__rk.layout0()")
                    rec["layout_max_diff"] = max([abs(x - y) for p1, p2 in zip(files, js["files"]) for x, y in zip(p1, p2)] or [0])
                page.screenshot(path=os.path.join(a.shots, f"{build.slug(repo)}-{name}.png"))
                if name == "phone" or repo == "gridatlas":
                    page.evaluate("__rk.pause(true)")
                    vis = page.evaluate("__rk.visible()")
                    if vis:
                        i = max(vis, key=lambda v: v[1])[0]
                        x, y = page.evaluate(f"__rk.screenOf({i})")
                        if touch:
                            page.touchscreen.tap(x, y)
                        else:
                            page.mouse.click(x, y)
                        page.wait_for_timeout(300)
                        rec["tapped"] = i
                        rec["card_open"] = page.evaluate("!document.getElementById('card').hidden && __rk.sel >= 0")
                        page.screenshot(path=os.path.join(a.shots, f"{build.slug(repo)}-{name}-card.png"))
                    else:
                        rec["card_open"] = False
                fail = bool(errors) or rec["sideways"] or not rec["kuiper_api"] or rec["draw_ms_p50"] > 16 or rec.get("layout_max_diff", 0) > 1e-9 or rec.get("card_open") is False
                rec["PASS"] = not fail
                ok &= not fail
                report.append(rec)
                page.close()
            ctx.close()
        br.close()
    srv.shutdown()
    for r in report:
        print(json.dumps(r))
    print("ALL PASS" if ok else "FAILURES")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
