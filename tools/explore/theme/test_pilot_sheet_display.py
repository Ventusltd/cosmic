"""VIEW > Display switches in the category sheet (CATEGORIES lane patch on pilot-sheet.js). Adapted from the tests for the Drone View category row (theme/pilot-categories.js + .css, UI v2 lane CATEGORIES, TRAYLINE-62).

One bottom row of at most five GridAtlas-style category buttons (VIEW | SUBS | GRID | MORE). Each opens the one core
sheet (#p-sheet) with grouped sub-commands. Only one sheet is open at a time; it closes with x, Escape or the same
button. Module buttons, panel tabs and HUD rows are MOVED into the sheets (one node each), so their handlers still work.

Builds pilot/ the way inject.py publishes it into a temp site, serves it on 127.0.0.1 with ?offline=1 and aborts every
non-local request. Runs at 390x844 and 1366x768. Skips without Playwright/Chromium or without pilot-categories.js.
Screenshots: $PILOT_SHOTS (default /tmp/vk/ui2/categories/shots-display).
Theme dir: this file's folder when it holds inject.py, else $PILOT_THEME (default the scratch copy).
Run: python3 -m pytest -q tools/explore/theme/test_pilot_categories.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, os, shutil, socketserver, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
THEME = HERE if (HERE / 'inject.py').exists() else Path(os.environ.get('PILOT_THEME', '/tmp/vk/ui2/categories/wtfix/theme'))
SHOTS = Path(os.environ.get('PILOT_SHOTS', '/tmp/vk/ui2/categories/shots-display'))
SIZES = [(390, 844), (1366, 768)]
IDS = ['390x844', '1366x768']
TAP = 43.5


def _chromium():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return None
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return ''


CH = _chromium()
READY = (THEME / 'pilot-sheet.js').is_file() and 'data-p-sheet-display' in (THEME / 'pilot-sheet.js').read_text(encoding='utf-8')
pytestmark = pytest.mark.skipif(CH is None or not READY, reason='Playwright or the VIEW > Display patch unavailable')


@pytest.fixture(scope='module')
def served():
    spec = importlib.util.spec_from_file_location('inject_categories', THEME / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    tmp = Path(tempfile.mkdtemp(prefix='pilot-categories-test-'))
    vers = inj.copy_assets(tmp)
    inj.sync_pilot(tmp, vers)
    (tmp / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    (tmp / 'favicon.ico').write_bytes(b'')
    (tmp / 'theme' / 'play-index.json').write_text('{}')
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a, **k):
            pass
    handler = functools.partial(Quiet, directory=str(tmp))
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{srv.server_address[1]}/pilot/index.html'
    srv.shutdown(); shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(**({'executable_path': CH} if CH else {}))
        yield b
        b.close()


JS = r'''window.__pc = {
  vis: e => { if (!e) return false; const s = getComputedStyle(e), r = e.getBoundingClientRect();
    return s.display !== 'none' && s.visibility !== 'hidden' && +s.opacity > 0 && r.width > 0 && r.height > 0 && !e.closest('[hidden]'); },
  box: e => e.getBoundingClientRect(),
  ctrls: root => [...(root || document).querySelectorAll('button, a[href], input, select, [role=button]')].filter(__pc.vis),
  id: e => e.id ? '#' + e.id : e.tagName.toLowerCase() + (e.className && typeof e.className === 'string' ? '.' + e.className.trim().split(/\s+/).join('.') : '') + (e.textContent ? '[' + e.textContent.trim().slice(0, 18) + ']' : ''),
  top: e => { const r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2; const t = document.elementFromPoint(x, y); return !!t && (t === e || e.contains(t)); },
  open: () => { const s = document.getElementById('p-sheet'); return !!s && !s.hidden; },
  title: () => document.getElementById('p-sheet-t').textContent,
  shown: () => [...document.querySelectorAll('#p-sheet .p-sheet-b > .p-pbody')].filter(b => !b.hidden).length,
};'''


def _open(browser, url, w, h):
    ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=w < 900, is_mobile=w < 900, reduced_motion='reduce')
    pg = ctx.new_page(); errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') else r.abort())
    pg.goto(url + '?offline=1', wait_until='load', timeout=90000)
    pg.wait_for_function('window.PILOT && PILOT.sheet && document.getElementById("p-sheet-dock")')
    pg.wait_for_timeout(1800)   # past the second boot pass (late tabs / HUD rows)
    pg.evaluate(JS)
    return ctx, pg, errs


def _shot(pg, name):
    SHOTS.mkdir(parents=True, exist_ok=True)
    pg.screenshot(path=str(SHOTS / f'{name}.png'))


def _cat(pg, c):
    pg.click(f'#pc-cat-{c}'); pg.wait_for_timeout(200)


def _cur(pg):
    return pg.evaluate('PILOT.categories.current()')



@pytest.mark.parametrize('w,h', SIZES, ids=IDS)
def test_view_display_switches_relay(served, browser, w, h):
    ctx, pg, errs = _open(browser, served, w, h)
    pg.click('#p-cat-view'); pg.wait_for_timeout(200)
    _shot(pg, f'view-display-{w}x{h}')
    st = lambda: pg.evaluate("""(() => { let t; PILOT.emit('ticker:query', { reply: x => t = x });
      const s = q => document.querySelector('[data-p-sheet-sw="' + q + '"]');
      return { hudVis: __pc.vis(s('hud')), tickVis: __pc.vis(s('ticker')), hud: s('hud').getAttribute('aria-checked'), tick: s('ticker').getAttribute('aria-checked'),
        hx: document.body.classList.contains('p-hudx'), hidden: t ? t.hidden : null,
        h: [s('hud'), s('ticker')].map(e => e.getBoundingClientRect().height),
        dup: document.querySelectorAll('#b-hudx').length }; })()""")
    a = st()
    assert a['hudVis'] and a['tickVis'] and min(a['h']) >= TAP and a['dup'] == 1, a
    assert a['hud'] == str(a['hx']).lower() and a['tick'] == str(not a['hidden']).lower(), a
    pg.click('[data-p-sheet-sw="ticker"]'); pg.wait_for_timeout(150)
    b = st(); assert b['hidden'] != a['hidden'] and b['tick'] == str(not b['hidden']).lower(), b
    pg.click('[data-p-sheet-sw="ticker"]'); pg.wait_for_timeout(150)
    hx0 = st()['hx']
    pg.click('[data-p-sheet-sw="hud"]'); pg.wait_for_timeout(200)
    assert pg.evaluate("document.body.classList.contains('p-hudx')") != hx0, 'HUD details did not change through #b-hudx'
    if w < 900 and not hx0:
        assert pg.evaluate('PILOT.openPanelName()') is None, 'phone: details on closes the sheet (never stacked)'
    pg.click('#p-cat-subs'); pg.wait_for_timeout(150)
    assert not pg.evaluate("__pc.vis(document.querySelector('[data-p-sheet-display]'))"), 'Display group only in VIEW'
    assert not errs, errs
    ctx.close()
