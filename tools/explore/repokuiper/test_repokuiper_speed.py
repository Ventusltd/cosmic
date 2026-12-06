"""Tests for repokuiper-speed.js/.css (K5 light speed plugin). pytest, no network.

Static rules (plugin registration, no CDN, palette, scoped CSS, 44px taps), the pure search helpers under node, and
(skipped without Playwright/Chromium) a synthetic build with kuiper_api.py served over 127.0.0.1 at 390x844 and
1366x768: palette opens with Ctrl/Cmd+K and the phone button, finds across repositories, a same-repo jump selects the
file, a cross-repo jump lands on the other universe at that file, copy agent link, what-uses-this, no errors, no
sideways scroll.
"""
import functools
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import threading

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build as kb  # noqa: E402
import kuiper_api as ka  # noqa: E402
import test_repokuiper_api as ta  # noqa: E402

JS = os.path.join(HERE, 'repokuiper-speed.js')
CSS = os.path.join(HERE, 'repokuiper-speed.css')
PALETTE = {'#000', '#0b0e14', '#2f343d', '#fff', '#a6adbb', '#66ccff', '#00ffff'}
NODE = shutil.which('node')


def test_registers_as_plugin_and_no_network():
    js = open(JS, encoding='utf-8').read()
    assert "KUIPER.use('speed'" in js
    assert not re.search(r'<script|^\s*import\s|cdn|unpkg|jsdelivr|https?://', js, re.I | re.M)
    assert "fetch('api/lookup.json')" in js                 # the same static API agents read
    assert 'onFrame' not in js and 'addOverlay' not in js     # nothing per frame


def test_css_palette_scoped_and_tap_targets():
    css = re.sub(r'/\*.*?\*/', '', open(CSS, encoding='utf-8').read(), flags=re.S)
    for c in {c.lower() for c in re.findall(r'#[0-9a-fA-F]{3,8}\b', css)}:
        assert (c[:4] if len(c) in (4, 5) else c[:7]) in PALETTE, c
    for sel in re.findall(r'(^|})\s*([^{}@]+)\{', css):
        for part in sel[1].split(','):
            p = part.strip()
            if p:
                assert p.startswith(('#kp-speed', '.sp-', '#card:not([hidden]) ~ #kp-speed')), p
    assert 'min-height:44px' in css and 'prefers-reduced-motion' in css


@pytest.mark.skipif(not NODE, reason='node not installed')
def test_search_ranking_under_node():
    code = ("const s=require(%r);const L={paths:{a:{'x/cable.js':0,'y/z.html':1},b:{'cable.js':0,'q/runner_template.sh':1}},"
            "vedic:{CLAMP:['a:0']}};const S=s.indexLookup(L);S.L=L;"
            "console.log(JSON.stringify([s.search(S,'cable','b').map(h=>h[1][0]+'/'+h[1][2]),"
            "s.search(S,'clamp','')[0][2],s.search(S,'rnr','')[0][1][2],s.search(S,'b','')[0][1][0],s.handTaps(3)]))" % JS)
    out = json.loads(subprocess.run([NODE, '-e', code], capture_output=True, text=True, check=True).stdout)
    assert out[0][:2] == ['b/cable.js', 'a/x/cable.js']       # this repository first on a tie
    assert out[1] == 'VEDIC CLAMP' and out[2] == 'q/runner_template.sh' and out[3] == 'b' and out[4] == 4


def _serve(folder):
    class Q(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=str(folder)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


@pytest.fixture()
def site(tmp_path):
    g = ta.graph()
    out = tmp_path / 'explore-code' / 'kuiper'
    saved = kb.MODULES
    kb.MODULES = tuple(m for m in saved if m != 'api') + (() if 'speed' in saved else ('speed',))
    try:
        per = kb.build(graph=g, out=str(out), src='')
    finally:
        kb.MODULES = saved
    ka.build({'graph': g, 'per_repo': per, 'index': json.load(open(out / 'index.json')), 'out': str(out), 'slug': kb.slug})
    return tmp_path / 'explore-code'


@pytest.mark.parametrize('size', [(390, 844), (1366, 768)])
def test_browser_speed(site, size):
    sync = pytest.importorskip('playwright.sync_api')
    phone = size[0] < 760
    srv = _serve(site)
    try:
        with sync.sync_playwright() as p:
            try:
                b = p.chromium.launch()
            except Exception as e:  # noqa: BLE001
                pytest.skip(f'no chromium: {e}')
            ctx = b.new_context(viewport={'width': size[0], 'height': size[1]}, has_touch=phone, is_mobile=phone)
            ctx.add_init_script("try { localStorage.setItem('kuiper-nav-hint-v1', '1'); } catch (e) {}")
            pg = ctx.new_page()
            errs = []
            pg.on('pageerror', lambda e: errs.append(str(e)))
            pg.on('console', lambda m: m.type == 'error' and errs.append(m.text))
            base = f'http://127.0.0.1:{srv.server_port}/kuiper/'
            pg.goto(base + 'alpha.html')
            pg.wait_for_function('window.__rkSpeed && window.__rkSpeed.ready', timeout=15000)
            pg.evaluate('__rkSpeed.load()')
            if phone:
                pg.tap('#kb-sp-go')
                assert pg.evaluate("document.getElementById('kb-sp-go').getBoundingClientRect().height") >= 44
            else:
                pg.keyboard.press('Control+k')
            assert pg.evaluate("!document.getElementById('kp-speed').hidden")
            pg.keyboard.type('z.py')
            pg.wait_for_selector('#kp-speed .sp-list li')
            pg.keyboard.press('Enter')
            pg.wait_for_function("__rk.sel >= 0 && KUIPER.bodyPath(__rk.sel) === 'b/z.py'", timeout=5000)
            pg.click('#card [data-sp=copy]')
            txt = pg.evaluate('__rkSpeed.lastCopied')
            assert '/kuiper/alpha.html#file=b/z.py' in txt and 'key alpha@' in txt and 'id alpha:2' in txt
            pg.evaluate("__rkSpeed.goFile('alpha', 0, 'a/x.js')")
            pg.wait_for_function("__rk.sel === 0", timeout=5000)
            pg.click('#card [data-sp=uses]')
            pg.wait_for_function("document.querySelectorAll('#kp-speed-uses .sp-list li').length === 2", timeout=5000)
            assert pg.evaluate('document.documentElement.scrollWidth') <= size[0]
            pg.click('#kp-speed-uses li[data-sp-use="beta:1"]')                # across repositories
            pg.wait_for_function("location.pathname.endsWith('beta.html') && window.__rk && __rk.sel >= 0", timeout=10000)
            assert pg.evaluate('KUIPER.bodyPath(__rk.sel)') == 'n/o.js'
            assert len(pg.evaluate('__rkSpeed.trail')) >= 2
            pg.goto(base + 'index.html')
            pg.wait_for_function('window.__rkSpeed && window.__rkSpeed.ready', timeout=15000)
            pg.evaluate('__rkSpeed.load()')
            assert pg.evaluate("__rkSpeed.find('o.js')[0]") == ['beta', 1, 'n/o.js']
            assert pg.evaluate('document.documentElement.scrollWidth') <= size[0]
            assert not errs, errs
            b.close()
    finally:
        srv.shutdown()
