"""Drone View legibility gate (UI2 lane LEGIBILITY, KERNING-23; for UI2-LEAD).

1. Map labels: one core placer (PILOT.label) for substation, UKPN, place, beacon, search and vicinity names. Placed labels
   never overlap, never sit under a visible control, stay inside the view, keep to a cap by screen class and zoom
   (8 on a phone at low level, 3 high up), keep priority order and hold their place from frame to frame.
2. Focus ring: every control reached by Tab, at rest and inside an open category sheet, shows the same two-tone ring
   (white 2 px outline with black either side), and each tone reaches 3:1 against the other.
3. Text legibility measured on rendered pixels (pilot_legibility.py) instead of composited CSS backgrounds: the self-test
   proves that the measure passes readable glass and fails unreadable glass, and the glass HUD must pass over bright and
   dark imagery.
4. Tokens and type scale: --ga-* palette and font sizes are defined once (pilot.css); every visible chrome text uses
   the scale 10 / 12 / 13 / 15 / 16 px in the monospace family, at rest and in every category sheet.

Run: python3 -m pytest -q tools/explore/theme/test_pilot_legibility.py   (skips without Playwright/Chromium)
"""
from __future__ import annotations

import functools, http.server, importlib.util, re, shutil, socketserver, sys, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pilot_legibility as LG  # noqa: E402

SCALE = {10.0, 12.0, 13.0, 15.0, 16.0}
ORIGIN = (51.5072, -0.1276)
GA_TOKENS = ('--ga-glass', '--ga-panel-bg', '--ga-text', '--ga-dim', '--ga-cyan', '--ga-focus', '--ga-halo', '--ga-ring-in', '--ga-ring-out',
             '--ga-mono', '--ga-fs-micro', '--ga-fs-chrome', '--ga-fs-read', '--ga-fs-title', '--ga-fs-input', '--ga-fs-label')


def _css(name):
    return (HERE / name).read_text(encoding='utf-8')


# ---------------------------------------------------------------- static
def test_tokens_defined_once_in_core_css():
    core = _css('pilot.css')
    for t in GA_TOKENS:
        assert re.search(re.escape(t) + r'\s*:', core), f'{t} missing from pilot.css :root'
    for f in sorted(HERE.glob('pilot-*.css')):
        defs = re.findall(r'(--ga-(?:[a-z-]+))\s*:', f.read_text(encoding='utf-8'))
        dup = [d for d in defs if d in GA_TOKENS or d.startswith(('--ga-fs-', '--ga-chip', '--ga-ring'))]
        assert not dup, f'{f.name} redefines shared tokens (keep them in pilot.css only): {sorted(set(dup))}'


def test_legible_layer_loads_last_and_core_places_labels():
    html = _css('pilot.html')
    css = re.findall(r'href="(pilot-[a-z0-9]+\.css)"', html)
    assert css and css[-1] == 'pilot-legible.css', f'pilot-legible.css must be the last module stylesheet: {css[-3:]}'
    js = _css('pilot.js')
    assert 'PILOT.label = function' in js and 'flushLabels(view, now)' in js
    for mod in ('pilot-grid.js', 'pilot-ukpn.js', 'pilot-subfind.js', 'pilot-vicinity.js'):
        assert 'P.label(' in _css(mod), f'{mod} must queue its names with the core placer'
    assert "cx.fillText(s.name" not in js and "cx.fillText(target.label" not in js, 'core labels go through PILOT.label'


def test_focus_ring_rule_is_two_tone_and_wins():
    css = _css('pilot-legible.css')
    m = re.search(r'(?m)^:focus-visible \{([^}]*)\}', css)
    assert m and 'var(--ga-ring-in) !important' in m.group(1) and 'var(--ga-ring-out) !important' in m.group(1)


# ---------------------------------------------------------------- browser
def _chromium():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return None
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return ''


CH = _chromium()
browser_only = pytest.mark.skipif(CH is None, reason='Playwright unavailable')


@pytest.fixture(scope='module')
def served():
    spec = importlib.util.spec_from_file_location('inject', HERE / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    tmp = Path(tempfile.mkdtemp(prefix='pilot-legible-'))
    vers = inj.copy_assets(tmp)
    inj.sync_pilot(tmp, vers)
    (tmp / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    (tmp / 'favicon.ico').write_bytes(b'')
    (tmp / 'theme' / 'play-index.json').write_text('{}')
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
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


def _open(browser, url, w, h, alt=600):
    ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=w < 900, is_mobile=w < 900, device_scale_factor=2 if w < 900 else 1)
    ctx.route(re.compile(r'^https?://(?!127\.0\.0\.1).*'), lambda r: r.abort())
    pg = ctx.new_page(); errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url + f'?offline=1#at={ORIGIN[0]},{ORIGIN[1]},{alt}', wait_until='load')
    pg.wait_for_function('window.PILOT && PILOT.modules && PILOT.modules().length > 0', timeout=15000)
    pg.wait_for_timeout(1200)
    pg.evaluate('PILOT.stop && PILOT.stop()')
    return ctx, pg, errs


# a test layer that queues a crowd of names: a cluster round the centre, a column under the HUD and a row on the dock
CROWD_JS = r'''
() => {
  PILOT.addLayer({ id: '__crowd', order: 99, draw: (g, v) => {
    const cx = v.w / 2, cy = v.h / 2;
    for (let i = 0; i < 40; i++) { const a = i * 2.4, r = 12 + i * 4; PILOT.label('Substation ' + i, cx + Math.cos(a) * r, cy + Math.sin(a) * r, { pri: 10, d: i, key: 'c' + i, group: 'crowd' }); }
    for (let i = 0; i < 6; i++) PILOT.label('Under HUD ' + i, 20 + i * 50, 30, { pri: 99, key: 'h' + i, group: 'hud' });
    for (let i = 0; i < 6; i++) PILOT.label('Under row ' + i, 20 + i * 50, v.h - 60, { pri: 99, key: 'r' + i, group: 'row' });
    PILOT.label('PRIORITY TARGET', cx + 30, cy - 120, { pri: 100, key: 'top', group: 'top' });
  } });
}
'''

CHECK_JS = r'''
() => {
  const s = PILOT.labels(), sel = '#hud, [data-p-zone], .p-stick, #p-sheet, #card, #credit, .p-hud-sub, .p-ticker-host, #note, .p-stick-hint';
  const vis = e => { if (e.hidden || e.closest('[hidden]')) return false; const st = getComputedStyle(e); return st.display !== 'none' && st.visibility !== 'hidden' && +st.opacity >= .05; };
  const chrome = [...document.querySelectorAll(sel)].filter(vis).map(e => e.getBoundingClientRect()).filter(r => r.width > 1 && r.height > 1);
  const hit = (a, b) => a[0] < b[2] && a[2] > b[0] && a[1] < b[3] && a[3] > b[1];
  const over = [], under = [], out = [];
  s.drawn.forEach((l, i) => {
    const b = l.box;
    s.drawn.slice(i + 1).forEach(m => { if (hit(b, m.box)) over.push(l.t + ' x ' + m.t); });
    chrome.forEach(r => { if (hit(b, [r.left, r.top, r.right, r.bottom])) under.push(l.t); });
    if (b[0] < 0 || b[1] < 0 || b[2] > innerWidth || b[3] > innerHeight) out.push(l.t);
  });
  return { n: s.drawn.length, cap: s.cap, queued: s.queued, culled: s.culled, over, under: [...new Set(under)], out, names: s.drawn.map(l => l.t) };
}
'''


@browser_only
def test_labels_declutter_avoid_chrome_and_cap_on_phone(served, browser):
    ctx, pg, errs = _open(browser, served, 390, 844)
    pg.evaluate(CROWD_JS); pg.wait_for_timeout(400)
    a = pg.evaluate(CHECK_JS)
    assert a['queued'] >= 53, a
    assert 4 <= a['cap'] <= 8 and 3 <= a['n'] <= a['cap'], f'phone: at most 8 labels (fewer as the view climbs), got {a["n"]} (cap {a["cap"]})'
    assert not a['over'], f'labels overprint each other: {a["over"]}'
    assert not a['under'], f'labels under controls: {a["under"]}'
    assert not a['out'], f'labels cut by the screen edge: {a["out"]}'
    assert 'PRIORITY TARGET' in a['names'], 'the highest-priority label must be placed'
    assert a['culled']['chrome'] >= 1 and a['culled']['cap'] + a['culled']['overlap'] >= 1, a['culled']
    b = pg.evaluate(CHECK_JS)
    pg.wait_for_timeout(300)
    c = pg.evaluate(CHECK_JS)
    assert set(b['names']) == set(c['names']), 'labels must hold their place between frames (no flicker)'
    assert not errs, errs
    ctx.close()


@browser_only
def test_labels_thin_out_when_high_and_widen_on_desktop(served, browser):
    ctx, pg, errs = _open(browser, served, 390, 844, alt=9000)
    pg.evaluate(CROWD_JS); pg.wait_for_timeout(400)
    a = pg.evaluate(CHECK_JS)
    assert a['cap'] <= 3 and a['n'] <= 3 and not a['over'] and not a['under'], a
    ctx.close()
    ctx, pg, errs2 = _open(browser, served, 1366, 768)
    pg.evaluate(CROWD_JS); pg.wait_for_timeout(400)
    d = pg.evaluate(CHECK_JS)
    assert d['cap'] >= 14 and d['n'] > 8 and not d['over'] and not d['under'] and not d['out'], d
    assert not errs and not errs2, errs + errs2
    ctx.close()


RING_JS = r'''
() => {
  const e = document.activeElement; if (!e || e === document.body) return null;
  const s = getComputedStyle(e), cols = (s.boxShadow.match(/rgba?\([^)]+\)/g) || []);
  const spread = [...s.boxShadow.matchAll(/(?:inset\s+)?(?:rgba?\([^)]+\)\s+)?0px 0px 0px ([\d.]+)px/g)].map(m => +m[1]);
  return { id: (e.id ? '#' + e.id : e.tagName.toLowerCase() + '.' + (e.className || '')).slice(0, 60), outline: s.outlineStyle, ow: parseFloat(s.outlineWidth),
           oc: s.outlineColor, shadow: cols, spread: Math.max(0, ...spread) };
}
'''


def _ring_ok(r):
    white = r['oc'] in ('rgb(255, 255, 255)', 'rgba(255, 255, 255, 1)')
    black = any(c in ('rgb(0, 0, 0)', 'rgba(0, 0, 0, 1)') for c in r['shadow'])
    return r['outline'] == 'solid' and r['ow'] >= 2 and white and black and r['spread'] >= 4   # 21:1 between the tones


@browser_only
def test_two_tone_focus_ring_at_rest_and_in_sheets(served, browser):
    ctx, pg, errs = _open(browser, served, 390, 844)
    bad, seen = [], []
    for _ in range(25):
        pg.keyboard.press('Tab'); r = pg.evaluate(RING_JS)
        if not r or (seen and r['id'] == seen[0]):
            break
        seen.append(r['id'])
        if not _ring_ok(r):
            bad.append(r)
    cats = pg.locator('[data-p-sheet-toggle]').filter(visible=True)
    for i in range(cats.count()):
        cats.nth(i).focus(); pg.keyboard.press('Enter'); pg.wait_for_timeout(200)
        for _ in range(6):
            pg.keyboard.press('Tab'); r = pg.evaluate(RING_JS)
            if r and not _ring_ok(r):
                bad.append(r)
        pg.keyboard.press('Escape'); pg.wait_for_timeout(120)
    assert len(seen) >= 4, f'Tab reaches too little: {seen}'
    assert not bad, f'controls without the two-tone ring: {bad[:6]}'
    assert not errs, errs
    ctx.close()


# fixtures for the measure's self-test: the same 12 px HUD line on 16 % glass with different halos
OLD_HALO = '0 0 2px #000, 0 0 3px #000, 0 0 8px #000c'
GA_HALO = '1px 0 0 #000,-1px 0 0 #000,0 1px 0 #000,0 -1px 0 #000,1px 1px 0 #000,-1px -1px 0 #000,1px -1px 0 #000,-1px 1px 0 #000,0 0 3px #000'
GLASS = 'background:rgba(4,10,13,.16);backdrop-filter:blur(8px) saturate(.6);'
FIX = {   # name -> (style, expected over bright, expected over dark)
    'ga-halo': (GLASS + f'color:#fff;text-shadow:{GA_HALO}', 'pass', 'pass'),
    'ga-halo-cyan': (GLASS + f'color:#00ffff;text-shadow:{GA_HALO}', 'pass', 'pass'),
    'no-halo': (GLASS + 'color:#fff', 'fail', 'pass'),
    'soft-halo': (GLASS + 'color:#fff;text-shadow:0 0 8px #0006', 'fail', 'pass'),
    'blur-halo': (GLASS + f'color:#fff;text-shadow:{OLD_HALO}', 'fail', 'pass'),    # the string check passed this
    'dim-grey': (GLASS + f'color:#5a6070;text-shadow:{GA_HALO}', 'fail', 'fail'),
    'faded': (GLASS + f'color:#fff;opacity:.4;text-shadow:{OLD_HALO}', 'fail', 'fail'),
    'plate': ('background:rgba(11,14,20,.86);color:#fff', 'pass', 'pass'),
}


@browser_only
def test_measure_passes_readable_glass_and_fails_unreadable(browser):
    html = '<!doctype html><body style="margin:0;background:#000;font:12px ui-monospace,monospace">' + ''.join(
        f'<div style="position:fixed;z-index:5;left:10px;top:{10 + i * 40}px;padding:6px 10px;border-radius:8px;{s}"><span id="f-{k}">HDG 245° ALT 230 m SPD 120</span></div>'
        for i, (k, (s, _, _)) in enumerate(FIX.items())) + '</body>'
    for dpr in (2, 1):
        ctx = browser.new_context(viewport={'width': 390, 'height': 400}, device_scale_factor=dpr)
        pg = ctx.new_page(); pg.set_content(html)
        rows = LG.measure(pg, ('bright', 'dark'))
        got = {(r['id'].split('[')[0][3:], r['backdrop']): r['status'] for r in rows}
        wrong = [f'{k}/{bd}: {got.get((k, bd))} (want {want})' for k, (_, wb, wd) in FIX.items() for bd, want in (('bright', wb), ('dark', wd))
                 if got.get((k, bd)) != want]
        assert not wrong, f'dpr {dpr}: measure disagrees with the eye: {wrong}'
        ctx.close()


@browser_only
def test_glass_hud_text_is_legible_over_bright_and_dark_imagery(served, browser):
    ctx, pg, errs = _open(browser, served, 390, 844)
    rows = LG.measure(pg, LG.BACKDROPS, scope='#hud')
    assert [r for r in rows if r['status'] in ('pass', 'fail')], f'nothing measured in the HUD: {rows}'
    bad = LG.failures(rows)
    assert not bad, f'HUD text not legible on rendered pixels: {bad}'
    assert pg.evaluate("parseFloat(getComputedStyle(document.querySelector('.hud-strip')).backgroundColor.split(',')[3]) <= .2"), 'HUD glass alpha must stay <= 20 %'
    assert not errs, errs
    ctx.close()


TYPE_JS = r'''
() => {
  const out = [];
  for (const e of document.body.querySelectorAll('*')) {
    if (e.id === 'pv' || e.closest('noscript, script, style, [aria-hidden="true"]')) continue;
    const own = [...e.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent.trim()).join('');
    if (!own) continue;
    const s = getComputedStyle(e); if (s.display === 'none' || s.visibility === 'hidden') continue;
    let hid = false; for (let n = e; n; n = n.parentElement) if (getComputedStyle(n).display === 'none') { hid = true; break; }
    const r = e.getBoundingClientRect(); if (hid || r.width < 1 || r.height < 1) continue;
    const icon = !/[A-Za-z0-9]/.test(own) && own.length <= 2;      // glyph icons (‹ ✕ ⓘ ▲) are exempt; font-size 0 = text swapped for an icon
    out.push({ id: (e.id ? '#' + e.id : e.tagName.toLowerCase() + '.' + String(e.className).split(' ')[0]) + '[' + own.slice(0, 16) + ']',
               fs: parseFloat(s.fontSize), mono: /mono|Menlo|Consolas/i.test(s.fontFamily), icon });
  }
  return out;
}
'''


@browser_only
def test_one_type_scale_and_family_for_all_chrome(served, browser):
    ctx, pg, errs = _open(browser, served, 390, 844)
    found = pg.evaluate(TYPE_JS)
    cats = pg.locator('[data-p-sheet-toggle]').filter(visible=True)
    for i in range(cats.count()):
        cats.nth(i).click(); pg.wait_for_timeout(250)
        found += pg.evaluate(TYPE_JS)
        pg.keyboard.press('Escape'); pg.wait_for_timeout(120)
    off = sorted({f"{t['id']} {t['fs']}px" for t in found if not t['icon'] and t['fs'] > 0 and t['fs'] not in SCALE})
    sans = sorted({t['id'] for t in found if not t['icon'] and not t['mono']})
    assert not off, f'text off the type scale {sorted(SCALE)}: {off[:12]}'
    assert not sans, f'chrome text not in the monospace family: {sans[:12]}'
    assert not errs, errs
    ctx.close()
