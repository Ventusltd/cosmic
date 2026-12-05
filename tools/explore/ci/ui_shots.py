#!/usr/bin/env python3
"""UI pass for the CI advice: screenshots + measured issues for the chess page, the release board and Pilot.

    python tools/explore/ci/ui_shots.py --chess DIR_WITH_chess/index.html --out /tmp/vk/ci/shots

Pilot is published exactly as W10's test does (theme/inject.py copy_assets + sync_pilot into a temp site) and
opened with ?offline=1, so no external host is contacted. Viewports: 390x844 (touch, mobile) and 1366x768.
Per page and viewport it writes <name>-<w>x<h>.png (first screen) and -full.png, and ui-metrics.json with:
sideways overflow, tap targets under 44 px (visible, interactive), text under 12 px, console errors, the largest
fixed overlay share of the first screen, and controls without an accessible name.
"""
import argparse
import functools
import http.server
import importlib.util
import json
import os
import shutil
import socketserver
import tempfile
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
THEME = HERE.parent / 'theme'
VIEWPORTS = [(390, 844), (1366, 768)]

PROBE = r"""() => {
  const vw = innerWidth, vh = innerHeight, out = {};
  out.overflowX = document.documentElement.scrollWidth - vw;
  const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && +s.opacity > 0.05 &&
           r.bottom > 0 && r.right > 0 && r.top < vh && r.left < vw; };
  const name = e => (e.getAttribute('aria-label') || e.title || e.innerText || e.value || e.alt || '').trim();
  const desc = e => (e.id ? '#' + e.id : e.tagName.toLowerCase() + (e.className && typeof e.className === 'string' ? '.' + e.className.trim().split(/\s+/).slice(0,2).join('.') : '')) + ' "' + name(e).slice(0, 24) + '"';
  const ctl = [...document.querySelectorAll('a[href],button,input,select,textarea,summary,[role=button],[onclick],[tabindex]:not([tabindex="-1"])')].filter(vis);
  out.controls = ctl.length;
  out.smallTargets = ctl.map(e => [e, e.getBoundingClientRect()]).filter(([e, r]) => r.width < 44 || r.height < 44)
     .map(([e, r]) => desc(e) + ' ' + Math.round(r.width) + 'x' + Math.round(r.height)).slice(0, 25);
  out.smallTargetCount = ctl.filter(e => { const r = e.getBoundingClientRect(); return r.width < 44 || r.height < 44; }).length;
  out.unnamed = ctl.filter(e => !name(e) && !e.getAttribute('aria-labelledby')).map(desc).slice(0, 15);
  const texts = [...document.querySelectorAll('body *')].filter(e => e.childNodes.length && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) && vis(e));
  const small = texts.filter(e => parseFloat(getComputedStyle(e).fontSize) < 12);
  out.smallText = small.length; out.textNodes = texts.length;
  out.smallTextSamples = small.slice(0, 8).map(e => desc(e) + ' ' + getComputedStyle(e).fontSize);
  let best = 0, bestDesc = '';
  for (const e of document.querySelectorAll('body *')) {
    const s = getComputedStyle(e); if (s.position !== 'fixed' && s.position !== 'sticky') continue; if (!vis(e)) continue;
    const r = e.getBoundingClientRect();
    const a = Math.max(0, Math.min(r.right, vw) - Math.max(r.left, 0)) * Math.max(0, Math.min(r.bottom, vh) - Math.max(r.top, 0));
    if (a / (vw * vh) > best && a / (vw * vh) < 0.98) { best = a / (vw * vh); bestDesc = desc(e); }
  }
  out.fixedOverlayShare = Math.round(best * 100) / 100; out.fixedOverlay = bestDesc;
  out.title = document.title; out.h1 = (document.querySelector('h1') || {}).innerText || '';
  out.docHeightScreens = Math.round(document.documentElement.scrollHeight / vh * 10) / 10;
  return out;
}"""


def serve(root):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    handler = functools.partial(Quiet, directory=str(root))
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, 'http://127.0.0.1:%d/' % srv.server_address[1]


def build_site(chess_dir):
    tmp = Path(tempfile.mkdtemp(prefix='ci-ui-'))
    spec = importlib.util.spec_from_file_location('inject', THEME / 'inject.py')
    inj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(inj)
    vers = inj.copy_assets(tmp)
    inj.sync_pilot(tmp, vers)
    (tmp / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    (tmp / 'favicon.ico').write_bytes(b'')
    pi = tmp / 'theme' / 'play-index.json'
    if not pi.exists():
        pi.write_text('{}')
    if chess_dir and (Path(chess_dir) / 'chess' / 'index.html').exists():
        shutil.copytree(Path(chess_dir) / 'chess', tmp / 'chess')
    if chess_dir and (Path(chess_dir) / 'release-board.html').exists():
        shutil.copy(Path(chess_dir) / 'release-board.html', tmp / 'release-board.html')
    return tmp


def chromium():
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--chess', default='/tmp/vk/ci', help='folder holding chess/index.html and release-board.html')
    ap.add_argument('--out', default='/tmp/vk/ci/shots')
    a = ap.parse_args(argv)
    from playwright.sync_api import sync_playwright
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    site = build_site(a.chess)
    srv, base = serve(site)
    pages = [('chess', 'chess/index.html'), ('release', 'release-board.html'), ('pilot', 'pilot/index.html?offline=1')]
    metrics = {}
    ch = chromium()
    with sync_playwright() as p:
        b = p.chromium.launch(**({'executable_path': ch} if ch else {}))
        for name, path in pages:
            if not (site / path.split('?')[0]).exists():
                continue
            for w, h in VIEWPORTS:
                ctx = b.new_context(viewport={'width': w, 'height': h}, has_touch=w < 900, is_mobile=w < 900)
                pg = ctx.new_page()
                errs, ext = [], []
                pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
                pg.on('pageerror', lambda e: errs.append(str(e)))
                pg.on('request', lambda r: ext.append(r.url) if not r.url.startswith(('http://127.0.0.1', 'data:', 'blob:')) else None)
                pg.goto(base + path, wait_until='load')
                pg.wait_for_timeout(1500)
                stem = '%s-%dx%d' % (name, w, h)
                pg.screenshot(path=str(out / (stem + '.png')))
                pg.screenshot(path=str(out / (stem + '-full.png')), full_page=True)
                m = pg.evaluate(PROBE)
                m['console_errors'] = errs[:10]
                m['external_requests'] = sorted(set(ext))[:10]
                metrics[stem] = m
                ctx.close()
        b.close()
    srv.shutdown()
    shutil.rmtree(site, ignore_errors=True)
    (out / 'ui-metrics.json').write_text(json.dumps(metrics, indent=1))
    for k, m in metrics.items():
        print('%-22s overflowX=%s small targets %d/%d small text %d/%d overlay %.2f errors %d' % (
            k, m['overflowX'], m['smallTargetCount'], m['controls'], m['smallText'], m['textNodes'],
            m['fixedOverlayShare'], len(m['console_errors'])))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
