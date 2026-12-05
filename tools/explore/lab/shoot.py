"""Render lab.html in headless Chromium (Playwright), fail on console errors, screenshot every view.

    python3 tools/explore/lab/shoot.py [--root /tmp] [--out /tmp/lab-out/shots]
Serves --root over http on a free local port; the page is at /lab-out/lab.html.
"""
import argparse
import functools
import http.server
import json
import os
import sys
import threading

VIEWS = ['wafer', 'communities', 'importance', 'semantic', 'drift', 'links']


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='/tmp')
    ap.add_argument('--out', default='/tmp/lab-out/shots')
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass
    handler = functools.partial(Quiet, directory=a.root)
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = 'http://127.0.0.1:%d/lab-out/lab.html' % srv.server_address[1]
    from playwright.sync_api import sync_playwright
    errors, result = [], {}
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={'width': 1500, 'height': 900})
        pg.on('console', lambda m: errors.append('console %s: %s' % (m.type, m.text)) if m.type == 'error' else None)
        pg.on('pageerror', lambda e: errors.append('pageerror: %s' % e))
        pg.on('requestfailed', lambda r: errors.append('requestfailed: %s' % r.url))
        for v in VIEWS:
            pg.goto(url + '#view=' + v)
            pg.wait_for_selector('html[data-ready="1"]', timeout=30000)
            pg.wait_for_timeout(400)
            on = pg.eval_on_selector('#views button.on', 'b => b.dataset.v')
            lit = pg.evaluate('''() => { const c = document.getElementById('cv'), x = c.getContext('2d');
                const d = x.getImageData(0, 0, c.width, c.height).data; let n = 0;
                for (let i = 0; i < d.length; i += 16) if (d[i] + d[i+1] + d[i+2] > 60) n++; return n; }''')
            pg.mouse.move(750, 450)
            shot = os.path.join(a.out, '%s.png' % v)
            pg.screenshot(path=shot)
            result[v] = {'active_button': on, 'lit_pixels_sampled': lit, 'shot': shot}
        b.close()
    srv.shutdown()
    ok = not errors and all(r['active_button'] == v and r['lit_pixels_sampled'] > 500 for v, r in result.items())
    print(json.dumps({'url': url, 'ok': ok, 'errors': errors, 'views': result}, indent=1))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
