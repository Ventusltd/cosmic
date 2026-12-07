"""Cartridge isolation boundary (SHELL-1 a; owner addendum 65: "make the shell bullet proof").

A cartridge is a theme/pilot-<name>.js; pilot.js, pilot.css, gridnav-core.js and the page are the shell. The real page,
as inject.py writes it, gets three planted cartridges:
  * pilot-zzstart.js registers a layer, then throws while its script first runs;
  * pilot-zzdraw.js has a layer whose draw throws on every frame, and a frame listener;
  * pilot-zzcount.js is healthy: it counts its own draws and frames.
Then, in a phone-size headless Chromium (390x844, touch, every non-local request aborted, ?offline=1):
  * one plain line on screen names both broken cartridges and says the rest is running;
  * PILOT.cartridges() marks exactly those two as stopped: no real cartridge is stopped (no false stop);
  * a stopped cartridge's layer is no longer drawn and its listeners are no longer called;
  * the healthy cartridge keeps drawing and receiving frames, and holding W still flies the camera.
Run: /tmp/vk/build/bin/brun.sh <ID> python3 -m pytest -q tools/explore/theme/test_pilot_isolation.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, os, re, shutil, socketserver, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
THEME = HERE if (HERE / 'inject.py').exists() else Path(os.environ.get('PILOT_THEME', '/home/claude/cosmic/tools/explore/theme'))
LINE = 'stopped; the rest is running'
PLANTED = {
    'pilot-zzstart.js': """(function () { var P = window.PILOT; P.module('zzstart', { version: '1', owner: 'test' });
  P.addLayer({ id: 'zzstart-layer', order: 99, draw: function () { window.__zzStartDraws = (window.__zzStartDraws || 0) + 1; } });
  throw new Error('planted start fault'); })();
""",
    'pilot-zzdraw.js': """(function () { var P = window.PILOT; P.module('zzdraw', { version: '1', owner: 'test' });
  P.addLayer({ id: 'zzdraw-layer', order: 98, draw: function () { window.__zzDrawCalls = (window.__zzDrawCalls || 0) + 1; throw new Error('planted draw fault'); } });
  P.onFrame(function () { window.__zzDrawFrames = (window.__zzDrawFrames || 0) + 1; }); })();
""",
    'pilot-zzcount.js': """(function () { var P = window.PILOT; P.module('zzcount', { version: '1', owner: 'test' });
  P.addLayer({ id: 'zzcount-layer', order: 97, draw: function () { window.__zzCountDraws = (window.__zzCountDraws || 0) + 1; } });
  P.onFrame(function () { window.__zzCountFrames = (window.__zzCountFrames || 0) + 1; }); })();
""",
}


def _inject():
    spec = importlib.util.spec_from_file_location('inject_isolation', THEME / 'inject.py')
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


def _chromium():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return None
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return ''


CH = _chromium()
pw = pytest.mark.skipif(CH is None, reason='Playwright unavailable')


def planted_page(page: str) -> str:
    """The real page with the start-fault cartridge first among the cartridges and the other two last."""
    mark = '<!--pilot-module-js-->'
    assert page.count(mark) == 1 and page.count('</body>') == 1
    page = page.replace(mark, mark + '<script src="pilot-zzstart.js"></script>', 1)
    return page.replace('</body>', '<script src="pilot-zzdraw.js"></script><script src="pilot-zzcount.js"></script></body>', 1)


def test_planted_page_keeps_every_real_cartridge(tmp_path):
    inj = _inject()
    site = tmp_path / 'site'; site.mkdir()
    inj.sync_pilot(site, inj.copy_assets(site))
    page = (site / 'pilot' / 'index.html').read_text(encoding='utf-8')
    real = re.findall(r'src="(pilot-[a-z0-9]+\.js)', page)
    assert real and re.findall(r'src="(pilot-[a-z0-9]+\.js)', planted_page(page)) == ['pilot-zzstart.js'] + real + ['pilot-zzdraw.js', 'pilot-zzcount.js']


@pytest.fixture(scope='module')
def served():
    inj = _inject()
    tmp = Path(tempfile.mkdtemp(prefix='pilot-isolation-'))
    site = tmp / 'site'; site.mkdir()
    inj.sync_pilot(site, inj.copy_assets(site))
    pg = site / 'pilot' / 'index.html'
    pg.write_text(planted_page(pg.read_text(encoding='utf-8')), encoding='utf-8')
    for name, body in PLANTED.items():
        (site / 'pilot' / name).write_text(body, encoding='utf-8')
    (site / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(site))
    handler.log_message = lambda *a, **k: None
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{srv.server_address[1]}/pilot/index.html'
    srv.shutdown(); shutil.rmtree(tmp, ignore_errors=True)


COUNTS = '({ sd: window.__zzStartDraws || 0, dc: window.__zzDrawCalls || 0, df: window.__zzDrawFrames || 0, cd: window.__zzCountDraws || 0, cf: window.__zzCountFrames || 0 })'


@pw
def test_a_throwing_cartridge_stops_alone_and_everything_else_runs(served):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(**({'executable_path': CH} if CH else {}))
        ctx = b.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True, device_scale_factor=2)
        ctx.route(re.compile(r'^https?://(?!127\.0\.0\.1).*'), lambda r: r.abort())
        pg = ctx.new_page(); errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto(served + '?offline=1')
        pg.wait_for_function("document.body.classList.contains('ready')", timeout=30000)
        try:   # both planted cartridges stopped and the healthy one 60 frames on (bounded by the old 2.5 s; the assertions say what is missing)
            pg.wait_for_function("window.PILOT.cartridges && window.PILOT.cartridges().filter(c => c.stopped).length >= 2 && (window.__zzCountFrames || 0) >= 60", timeout=2500)
        except Exception:
            pass
        has_api = pg.evaluate('typeof window.PILOT.cartridges === "function"')
        carts = pg.evaluate('window.PILOT.cartridges ? window.PILOT.cartridges() : []')
        note = pg.evaluate("(() => { const n = document.getElementById('note'); return n && !n.hidden ? n.textContent : ''; })()")
        c1 = pg.evaluate(COUNTS)
        x0 = pg.evaluate('[PILOT.cam.x, PILOT.cam.y]')
        pg.keyboard.down('w'); pg.wait_for_timeout(1500); pg.keyboard.up('w')   # fixed-wait: W is held for 1.5 s; the hold is the input, as a person's
        x1 = pg.evaluate('[PILOT.cam.x, PILOT.cam.y]')
        c2 = pg.evaluate(COUNTS)
        b.close()
    assert has_api, 'PILOT.cartridges() is missing: there is no isolation boundary'
    stopped = {c['id']: c['reason'] for c in carts if c['stopped']}
    assert set(stopped) == {'zzstart', 'zzdraw'}, f'stopped: {stopped}'
    assert LINE in note and 'Zzstart' in note and 'Zzdraw' in note, f'the line on screen reads: {note!r}'
    assert c2['sd'] == c1['sd'] == 0, f'the start-fault cartridge\'s layer was drawn: {c1} {c2}'
    assert c2['dc'] == c1['dc'] and c1['dc'] <= 3, f'the draw-fault layer is still being drawn: {c1} {c2}'
    assert c2['df'] == c1['df'], f'the stopped cartridge still gets frames: {c1} {c2}'
    assert c2['cd'] > c1['cd'] and c2['cf'] > c1['cf'], f'the healthy cartridge stopped running: {c1} {c2}'
    moved = ((x1[0] - x0[0]) ** 2 + (x1[1] - x0[1]) ** 2) ** 0.5
    assert moved > 5, f'holding W moved the camera only {moved:.1f} m'
    assert [e for e in errs if 'planted start fault' not in e] == [], errs
