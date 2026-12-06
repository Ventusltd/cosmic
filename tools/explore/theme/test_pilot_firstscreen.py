"""Drone View first screen (UI2 lane FIRSTSCREEN, FIRSTLIGHT-23; owner request 2026-12-06 11:07 Europe/London).

The first ten seconds for an infrastructure visitor:
  - plain words: the back link says "‹ Explore Code" (the phone strip keeps the ‹ glyph with the same accessible name);
    no "‹ Code", "place named in code" or "Places in the code" anywhere on the page;
  - no amber NO SAT on first load: the badge shows only after the visitor asked for satellite and it failed;
  - an optional opening: a slow circle over Thorpe Marsh substation (from the place data) with one caption line that
    fades on the first touch; standing still under reduced motion; off for deep links, once per tab session;
  - home screen: web app manifest with 192/512/maskable icons, apple-touch-icon and the iOS web-app meta, so a launch
    from the iPhone home screen runs full screen.
Builds pilot/ the way inject.py publishes it, serves it on 127.0.0.1 and aborts every other request (so satellite
tiles fail, as offline). Skips the browser part without Playwright/Chromium.
Run: python3 -m pytest -q tools/explore/theme/test_pilot_firstscreen.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, json, re, shutil, socketserver, struct, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
HTML = (HERE / 'pilot.html').read_text()
JS = (HERE / 'pilot.js').read_text()
SHEET = (HERE / 'pilot-sheet.js').read_text()
OPEN_JS = (HERE / 'pilot-opening.js').read_text()


def _chromium():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return None
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return ''


CH = _chromium()
needs_browser = pytest.mark.skipif(CH is None, reason='Playwright unavailable')
# optional parts (homescreen-optional.diff, nosat-optional.diff): their tests skip when the part is not applied
HAS_ICONS = 'rel="apple-touch-icon"' in HTML
HAS_NOSAT = 'function satFailed' in JS
needs_icons = pytest.mark.skipif(not HAS_ICONS, reason='homescreen-optional.diff not applied')
needs_nosat = pytest.mark.skipif(not HAS_NOSAT, reason='nosat-optional.diff not applied')


def _inject():
    spec = importlib.util.spec_from_file_location('inject_fs', HERE / 'inject.py')
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


def _meta(name):
    m = re.search(rf'<meta\s+name="{re.escape(name)}"\s+content="([^"]*)"', HTML)
    return m.group(1) if m else None


def _png_size(p: Path):
    b = p.read_bytes()
    assert b[:8] == b'\x89PNG\r\n\x1a\n', p
    w, h = struct.unpack('>II', b[16:24])
    return w, h, b[25]   # colour type: 2 = RGB (no alpha), 6 = RGBA


# ---------------------------------------------------------------- static: wording
def test_back_link_is_plain():
    a = re.search(r'<a id="b-back"[^>]*>([^<]*)</a>', HTML)
    assert a and a.group(1) == '‹ Explore Code', a and a.group(1)
    assert 'aria-label="Back to Explore Code"' in a.group(0)
    assert '‹ Code<' not in HTML


@pytest.mark.parametrize('src', ['HTML', 'JS', 'SHEET'])
def test_no_code_jargon_in_visible_strings(src):
    text = {'HTML': HTML, 'JS': JS, 'SHEET': SHEET}[src]
    for bad in ('named in code', 'Place in the code', 'Places in the code', 'places the code names'):
        assert bad.lower() not in text.lower(), (src, bad)


def test_title_says_what_it_is():
    t = re.search(r'<title>([^<]*)</title>', HTML).group(1)
    assert 'grid' in t.lower() and 'Drone View' in t, t


# ---------------------------------------------------------------- static: home screen
@needs_icons
def test_ios_web_app_meta_and_links():
    v = (_meta('viewport') or '').replace(' ', '')
    assert 'viewport-fit=cover' in v
    assert _meta('apple-mobile-web-app-capable') == 'yes' and _meta('mobile-web-app-capable') == 'yes'
    assert _meta('apple-mobile-web-app-status-bar-style') == 'black-translucent'   # the map runs under the status bar
    assert _meta('apple-mobile-web-app-title') and _meta('theme-color')
    assert '<link rel="manifest" href="manifest.webmanifest">' in HTML
    assert '<link rel="apple-touch-icon" href="apple-touch-icon.png">' in HTML


@needs_icons
def test_manifest_runs_full_screen_with_icons():
    m = json.loads((HERE / 'pilot.webmanifest').read_text())
    assert m['display'] in ('fullscreen', 'standalone') and 'standalone' in m.get('display_override', ['standalone'])
    assert m['start_url'].startswith('./') and m['scope'] == './' and m.get('id')
    assert m['short_name'] and len(m['short_name']) <= 12
    icons = {(i['sizes'], i.get('purpose', 'any')): i['src'] for i in m['icons']}
    assert ('192x192', 'any') in icons and ('512x512', 'any') in icons and ('512x512', 'maskable') in icons, icons
    shipped = {dst.split('/', 1)[1]: src for src, dst in _inject().PILOT_FILES}
    for (size, _), src in icons.items():
        assert src in shipped, (src, 'not shipped by inject.PILOT_FILES')
        w, h, _ct = _png_size(HERE / shipped[src])
        assert f'{w}x{h}' == size, (src, w, h)
    assert 'apple-touch-icon.png' in shipped
    w, h, ct = _png_size(HERE / shipped['apple-touch-icon.png'])
    assert (w, h) == (180, 180) and ct == 2, 'apple-touch-icon: 180 px, opaque (iOS draws transparency as black)'


def test_opening_module_is_shipped_and_tagged():
    inj = _inject()
    assert ('opening', 'js') in inj.pilot_modules(HERE) and ('opening', 'css') in inj.pilot_modules(HERE)
    assert '<script src="pilot-opening.js"></script>' in HTML and 'href="pilot-opening.css"' in HTML
    assert 'Thorpe Marsh Substation' in OPEN_JS
    places = json.loads((HERE / 'pilot-places.json').read_text())['places']
    assert any(s[2] == 'Thorpe Marsh Substation' for p in places for s in p.get('subs', [])), 'opening site is in the data'


# ---------------------------------------------------------------- browser
@pytest.fixture(scope='module')
def served():
    inj = _inject()
    tmp = Path(tempfile.mkdtemp(prefix='pilot-firstscreen-test-'))
    vers = inj.copy_assets(tmp)
    inj.sync_pilot(tmp, vers)
    (tmp / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    (tmp / 'favicon.ico').write_bytes(b'')
    (tmp / 'theme' / 'play-index.json').write_text('{}')
    for f in ('manifest.webmanifest', 'pilot-opening.js') + (('apple-touch-icon.png', 'icon-192.png', 'icon-512.png', 'icon-maskable-512.png') if HAS_ICONS else ()):
        assert (tmp / 'pilot' / f).is_file(), f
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


def _open(browser, url, w, h, q='', reduced=False, init=None):
    ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=w < 900, is_mobile=w < 900,
                              reduced_motion='reduce' if reduced else 'no-preference')
    ctx.add_init_script("localStorage.setItem('p-ticker-hidden','1'); localStorage.setItem('p-stick-hint','1'); localStorage.setItem('p-opening','1')")   # opening is off for automation unless asked
    if init:
        ctx.add_init_script(init)
    pg = ctx.new_page(); errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') else r.abort())
    pg.goto(url + q, wait_until='load')
    pg.wait_for_function('window.PILOT && PILOT.debug && PILOT.debug().ready', timeout=15000)
    pg.wait_for_timeout(600)
    return ctx, pg, errs


SAT = '''(() => { const e = document.getElementById('h-sat'), c = document.getElementById('credit').textContent;   // KEYMAP lane removed the badge
  if (!e) return {shown: false, text: '', credit: c};
  const r = e.getBoundingClientRect();
  return {shown: getComputedStyle(e).display !== 'none' && r.width > 0, text: e.textContent, credit: c}; })()'''


@needs_browser
@pytest.mark.parametrize('w,h', [(390, 844), (1366, 768)])
@pytest.mark.parametrize('q', ['?offline=1&opening=0', '?opening=0'])
def test_no_sat_badge_on_first_load(served, browser, w, h, q):
    ctx, pg, errs = _open(browser, served, w, h, q)
    try:
        s = pg.evaluate(SAT)
        assert not s['shown'], s                                  # first load: never the amber badge
        if HAS_NOSAT:
            assert 'Imagery offline' not in s['credit'], s
        if 'offline' in q and HAS_NOSAT:
            assert 'satellite imagery not loaded' in s['credit'], s   # but the credit line says what is drawn
        assert not errs, errs
    finally:
        ctx.close()


@needs_browser
def test_no_sat_badge_after_tiles_fail_unasked(served, browser):
    ctx, pg, errs = _open(browser, served, 390, 844, '?opening=0')
    try:
        pg.wait_for_timeout(2500)                                 # every satellite tile request is aborted here
        s = pg.evaluate(SAT)
        assert not s['shown'], s
        assert not errs, errs
    finally:
        ctx.close()


@needs_browser
@needs_nosat
def test_no_sat_shows_when_satellite_is_asked_for_and_fails(served, browser):
    ctx, pg, errs = _open(browser, served, 390, 844, '?offline=1&opening=0')
    try:
        assert not pg.evaluate(SAT)['shown']
        pg.click('#p-cat-view'); pg.wait_for_timeout(200)          # the visitor opens VIEW and picks MAP, then SAT
        pg.click('[data-p-mode="map"]'); pg.wait_for_timeout(150)
        assert not pg.evaluate(SAT)['shown']
        pg.click('[data-p-mode="sat"]'); pg.wait_for_timeout(250)
        s = pg.evaluate(SAT)
        assert s['shown'] and s['text'] == 'NO SAT', s
        assert 'did not load' in pg.evaluate("document.getElementById('note').textContent"), 'one plain note says why'
        pg.evaluate("PILOT.setMode('map', {user: true})"); pg.wait_for_timeout(100)
        assert not pg.evaluate(SAT)['shown'], 'leaving satellite clears the badge'
        assert not errs, errs
    finally:
        ctx.close()


CAP = '''(() => { const c = document.getElementById('p-open-cap'); if (!c) return null; const b = c.getBoundingClientRect();
  const rect = s => { const e = document.querySelector(s); if (!e) return null; const r = e.getBoundingClientRect();
    return (r.width && getComputedStyle(e).display !== 'none' && getComputedStyle(e).visibility !== 'hidden') ? [r.left, r.top, r.right, r.bottom] : null; };
  const lh = parseFloat(getComputedStyle(c).lineHeight);
  return {r: [b.left, b.top, b.right, b.bottom], text: c.textContent, lines: Math.round((c.clientHeight - 14) / lh), op: +getComputedStyle(c).opacity,
          pe: getComputedStyle(c).pointerEvents, over: c.scrollWidth > c.clientWidth + 1, w: innerWidth, h: innerHeight,
          others: {strip: rect('.hud-strip'), hx: rect('#hud-x'), stick: rect('#p-stick'), dock: rect('#p-sheet-dock'), card: rect('#card'), keys: rect('#keys')}}; })()'''
STATE = '''(() => { const s = PILOT.opening.state(), c = PILOT.cam;
  return Object.assign(s, {x: c.x, y: c.y, yaw: c.yaw, speed: c.speed, hash: location.hash, spd: document.getElementById('h-spd').textContent}); })()'''


def _hit(a, b):
    return a and b and a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


@needs_browser
@pytest.mark.parametrize('w,h', [(390, 844), (375, 667), (1366, 768)])
def test_opening_circles_the_substation_with_one_caption_line(served, browser, w, h):
    ctx, pg, errs = _open(browser, served, w, h, '?offline=1&opening=1')
    try:
        s0 = pg.evaluate(STATE)
        assert pg.evaluate("PILOT.places()[PILOT.debug && window.__pilot.idx()].name") == 'Thorpe Marsh Substation'
        assert s0['on'] and s0['name'] == 'Thorpe Marsh substation' and s0['kv'] == '400 & 275', s0
        assert 'place=' not in s0['hash'], 'a plain visit keeps a plain address'
        c = pg.evaluate(CAP)
        assert c and c['text'].startswith('Thorpe Marsh substation'), c
        assert c['lines'] == 1 and not c['over'], c                # one line, nothing cut off
        assert c['r'][0] >= 0 and c['r'][2] <= c['w'] and c['r'][1] >= 0, c
        assert c['pe'] == 'none', 'the caption never catches the first touch'
        for k, r in c['others'].items():
            assert not _hit(c['r'], r), (k, c)
        pg.wait_for_timeout(1000)
        s1 = pg.evaluate(STATE)
        assert abs(s1['theta'] - s0['theta']) > 0.02, 'gentle motion: the circle advances'
        assert ((s1['x'] - s0['x']) ** 2 + (s1['y'] - s0['y']) ** 2) ** .5 > 10
        assert 80 <= int(s1['spd'].split()[0]) <= 130, s1['spd']  # the HUD shows the real (slow) ground speed
        assert not errs, errs
    finally:
        ctx.close()


@needs_browser
def test_first_touch_hands_over_and_fades_the_caption(served, browser):
    ctx, pg, errs = _open(browser, served, 390, 844, '?offline=1&opening=1')
    try:
        assert pg.evaluate(STATE)['on']
        pg.touchscreen.tap(195, 420)                               # a tap on the map
        pg.wait_for_timeout(120)
        s = pg.evaluate(STATE)
        assert s['ended'] and not s['on'] and s['why'] == 'touch', s
        op = pg.evaluate("(() => { const c = document.getElementById('p-open-cap'); return c ? c.className : null; })()")
        assert op is None or 'p-open-out' in op, op
        pg.wait_for_timeout(900)
        assert pg.evaluate("document.getElementById('p-open-cap')") is None
        t0 = pg.evaluate(STATE)['theta']; pg.wait_for_timeout(400)
        assert pg.evaluate(STATE)['theta'] == t0, 'no circling after the hand-over'
        assert pg.evaluate("sessionStorage.getItem('p-opening-seen')") == '1'
        assert not errs, errs
    finally:
        ctx.close()


@needs_browser
def test_opening_is_still_under_reduced_motion(served, browser):
    ctx, pg, errs = _open(browser, served, 390, 844, '?offline=1&opening=1', reduced=True)
    try:
        s0 = pg.evaluate(STATE); assert s0['on'] and s0['reduced'], s0
        pg.wait_for_timeout(800)
        s1 = pg.evaluate(STATE)
        assert s1['theta'] == s0['theta'] and abs(s1['x'] - s0['x']) < 0.01 and abs(s1['y'] - s0['y']) < 0.01, (s0, s1)
        assert float(pg.evaluate("getComputedStyle(document.getElementById('p-open-cap')).transitionDuration").rstrip('s') or 0) < 0.01
        assert 'place=' not in s1['hash']
        pg.keyboard.press('Shift')
        pg.wait_for_timeout(50)
        assert pg.evaluate("document.getElementById('p-open-cap')") is None, 'gone at once, no fade'
        assert not errs, errs
    finally:
        ctx.close()


@needs_browser
@pytest.mark.parametrize('q,why', [('?offline=1#place=3', 'deep link'), ('?offline=1&opening=0', 'off'), ('?offline=1&file=1', 'deep link')])
def test_opening_stays_out_of_the_way(served, browser, q, why):
    ctx, pg, errs = _open(browser, served, 390, 844, q)
    try:
        s = pg.evaluate(STATE)
        assert not s['on'] and s['why'] == why, s
        assert pg.evaluate("document.getElementById('p-open-cap')") is None
        assert not errs, errs
    finally:
        ctx.close()


@needs_browser
def test_opening_runs_on_a_plain_visit_once_per_session(served, browser):
    ctx, pg, errs = _open(browser, served, 390, 844, '?offline=1')
    try:
        assert pg.evaluate(STATE)['on'], 'default on for a plain visit'
        pg.keyboard.press('w'); pg.wait_for_timeout(50)
        pg.reload(wait_until='load'); pg.wait_for_function('window.PILOT && PILOT.debug && PILOT.debug().ready'); pg.wait_for_timeout(300)
        s = pg.evaluate(STATE)
        assert not s['on'] and s['why'] == 'seen', s
        assert not errs, errs
    finally:
        ctx.close()


@needs_browser
def test_home_screen_launch_hides_the_add_to_home_screen_hint(served, browser):
    ctx, pg, errs = _open(browser, served, 390, 844, '?offline=1&opening=0', init="Object.defineProperty(navigator, 'standalone', {get: () => true})")
    try:
        assert pg.evaluate("document.body.classList.contains('p-standalone')")
        pg.click('#p-cat-more'); pg.wait_for_timeout(200)
        assert pg.evaluate("getComputedStyle(document.querySelector('[data-p-a2hs]')).display") == 'none'
        assert not errs, errs
    finally:
        ctx.close()


@needs_browser
def test_back_link_reads_explore_code_on_desktop_and_keeps_44px_on_phones(served, browser):
    for w, h in ((1366, 768), (390, 844)):
        ctx, pg, errs = _open(browser, served, w, h, '?offline=1&opening=0')
        try:
            b = pg.evaluate("(() => { const e = document.getElementById('b-back'), r = e.getBoundingClientRect(); return {t: e.innerText.trim(), n: e.getAttribute('aria-label'), w: r.width, h: r.height}; })()")
            assert b['n'] == 'Back to Explore Code' and min(b['w'], b['h']) >= 43.5, b
            if w >= 900:
                assert b['t'] == '‹ Explore Code', b
            assert not errs, errs
        finally:
            ctx.close()
