"""Grid Highway lane ARRIVAL (TMINUS-05): Highway default view (satellite near the camera, wire to the horizon; addendum 4), Dark, satellite and street choices, and the 5 s LiDAR countdown.

Builds a throwaway site from the integration theme (THEME, default /tmp/vk/hwy/wt/tools/explore/theme) with this lane's
drop-ins laid over it (tree/), serves a synthetic LiDAR fixture (flat 50 m, FIXTURE not real data) at /lidar/, and drives
Drone View at 390x844 in Playwright with every non-local request aborted.

Run:  python3 -m pytest -q /tmp/vk/hwy/ARRIVAL/test_pilot_arrival.py
Once the lead has integrated the files, point THEME at the integrated theme and set ARRIVAL_TREE= (empty) to test it as is.
"""
from __future__ import annotations

import functools, http.server, importlib.util, io, json, math, os, re, shutil, socketserver, sys, threading, time
from pathlib import Path

import pytest

LANE = Path(__file__).resolve().parent
THEME = Path(os.environ.get('THEME', str(LANE)))          # in the theme folder: test the theme as it is
TREE = os.environ.get('ARRIVAL_TREE', '')
SITE = (51.3330, 0.9130)        # fixture centre (inside the square)
FAR = (55.9500, -3.1900)        # no LiDAR listed here
LID_H = 50.0


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec); sys.modules[name] = m; spec.loader.exec_module(m); return m


def _chromium():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return None
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return ''


CH = _chromium()


# ---------------------------------------------------------------- static checks (no browser)
def _src(name):
    p = Path(TREE) / name if TREE else THEME / name
    return p.read_text(encoding='utf-8') if p.is_file() else (THEME / name).read_text(encoding='utf-8')


def test_arrival_module_shape():
    s = _src('pilot-arrival.js')
    assert re.search(r"\(function \(\) \{\s*'use strict';", s)
    assert not re.search(r'https?://', s.split('*/', 1)[1]), 'no external host'
    assert 'P.lidarGated = true' in s
    assert "'LiDAR in ' + " in s and 'LiDAR unknown here' in s
    for ev in ("'arrive'", "'depart'", "'hyperjump:arrive'", "'navigate:arrive'", "'gridatlas:arrive'", "'gridatlas:navigate:arrive'"):
        assert ev in s, ev
    assert 'P.reduced' in s
    css = _src('pilot-arrival.css')
    assert 'min-height: 44px' in css and 'backdrop-filter' in css
    assert not re.search(r'\b(animation|transition)\s*:', css), 'no motion in CSS'


def test_lidar_gate_api_and_page_tags():
    s = _src('pilot-lidar.js')
    for k in ('covers: covers', 'resume: resume', 'suspend: suspend', 'gain: function', 'P.lidarGated'):
        assert k in s, k
    assert 'gain * r.w * (r.h - base)' in s
    html = _src('pilot.html')
    assert html.count('<script src="pilot-arrival.js"></script>') == 1 and html.count('href="pilot-arrival.css"') == 1
    assert html.index('pilot-arrival.js') > html.index('pilot-opening.js')
    assert html.index('pilot-arrival.css') > html.index('pilot-legible.css')
    assert "P.on('ground:changed'" in _src('pilot-dark.js')


# ---------------------------------------------------------------- browser
def _txy(lat, lon, z):
    n = 2 ** z; r = math.radians(lat)
    return (lon + 180) / 360 * n, (1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * n


def _ll(x, y, z):
    n = 2 ** z
    return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n)))), x / n * 360 - 180


def _fixture(root: Path):
    from PIL import Image
    val = LID_H + 32768
    a = Image.new('RGBA', (256, 256), (int(val) // 256, int(val) % 256, int((val % 1) * 256), 255))
    b = io.BytesIO(); a.save(b, 'PNG'); png = b.getvalue()
    tx, ty = _txy(*SITE, 16); cx, cy = int(tx), int(ty)
    tiles = {}
    for y in range(cy - 4, cy + 5):
        for x in range(cx - 4, cx + 5):
            p = root / 'lidar' / 'fx' / '16' / str(x) / f'{y}.png'
            p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(png); tiles[f'16/{x}/{y}'] = len(png)
    n_, w_ = _ll(cx - 4, cy - 4, 16); s_, e_ = _ll(cx + 5, cy + 5, 16)
    idx = {'schema': 'cosmic.lidar-index.v1', 'generated_utc': 'fixture', 'squares': [{
        'id': 'FX', 'bbox': [w_, s_, e_, n_], 'zooms': [16], 'encoding': 'terrarium', 'format': 'png',
        'tiles_url': 'fx/{z}/{x}/{y}.png', 'tiles': tiles,
        'stats': {'16': {'count': len(tiles), 'bytes_total': len(png) * len(tiles), 'bytes_mean': len(png)}},
        'licence': 'OGL-3.0', 'source': {'source': 'FIXTURE (synthetic flat 50 m, not real data)'}}]}
    (root / 'lidar' / 'index.json').write_text(json.dumps(idx))


@pytest.fixture(scope='module')
def served(tmp_path_factory):
    if CH is None:
        pytest.skip('Playwright unavailable')
    base = tmp_path_factory.mktemp('arrival')
    src = base / 'theme-src'
    shutil.copytree(THEME, src, ignore=shutil.ignore_patterns('__pycache__', 'test_*.py', '.pytest_cache'))
    if TREE:
        for f in Path(TREE).iterdir():
            if f.is_file():
                shutil.copyfile(f, src / f.name)
    inj = _load('arrival_inject', src / 'inject.py')
    site = base / 'site'
    vers = inj.copy_assets(site); inj.sync_pilot(site, vers)
    (site / 'index.html').write_text('<!doctype html><title>hub</title>')
    (site / 'favicon.ico').write_bytes(b'')
    (site / 'theme' / 'play-index.json').write_text('{}')
    _fixture(site)
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a, **k):
            pass
    handler = functools.partial(Quiet, directory=str(site))
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), handler); srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{srv.server_address[1]}/pilot/index.html'
    srv.shutdown()


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(**({'executable_path': CH} if CH else {}))
        yield b
        b.close()


class Page:
    def __init__(self, browser, url, reduced=False, storage=None):
        self.ctx = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True,
                                       reduced_motion='reduce' if reduced else 'no-preference')
        self.ext, self.tiles, self.idx, self.errs = [], [], [], []
        self.ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') else r.abort())
        pg = self.pg = self.ctx.new_page()
        pg.on('request', self._req)
        pg.on('console', lambda m: self.errs.append(m.text) if m.type == 'error' and 'net::ERR_FAILED' not in m.text else None)
        pg.on('pageerror', lambda e: self.errs.append(str(e)))
        if storage:
            pg.add_init_script('(' + json.dumps(storage) + ').forEach(function (kv) { try { localStorage.setItem(kv[0], kv[1]); } catch (e) {} });')
        pg.goto(url, wait_until='load')
        pg.wait_for_function("!!(window.PILOT && PILOT.arrival && typeof PILOT.flyTo === 'function')", timeout=15000)
        pg.evaluate('new Promise(r => PILOT.ready(() => setTimeout(r, 400)))')
        pg.evaluate('PILOT.stop()')   # cancel the start flight: each test arrives where it wants

    def _req(self, r):
        u = r.url
        if '/lidar/fx/' in u: self.tiles.append(u)
        elif u.endswith('/lidar/index.json'): self.idx.append(u)
        elif not u.startswith('http://127.0.0.1'): self.ext.append(u)

    def ev(self, js, *a):
        return self.pg.evaluate(js, *a)

    def st(self):
        return self.ev('PILOT.arrival.status()')

    def arrive(self, ll, alt=150):
        self.ev(f'PILOT.flyTo({ll[0]}, {ll[1]}, {{instant: true, dist: 0, alt: {alt}}})')

    def wait(self, js, timeout=15.0):
        self.pg.wait_for_function(js, timeout=int(timeout * 1000))

    def pill(self):
        return self.ev("(() => { const p = document.getElementById('p-arrival'); return p && !p.hidden ? p.querySelector('.p-arrival-t').textContent : null; })()")

    def close(self):
        self.ctx.close()


def test_highway_is_default_and_satellite_is_opt_in(served, browser):
    # owner addendum 4: the default is the Highway over satellite near the camera (core 'sat'), wire to the horizon;
    # the pure dark wireframe stays one choice in VIEW; LiDAR never loads in flight or on load
    P = Page(browser, served)
    try:
        P.wait("PILOT.mode() === 'sat' && document.documentElement.classList.contains('p-highway') && PILOT.arrival.status().view === 'highway'")
        dark = P.ev("new Promise(r => PILOT.emit('dark:debug', { reply: r }))")
        assert dark['on'] is False, dark                      # no opaque dark ground over the imagery
        assert P.ev("PILOT.horizon && PILOT.horizon.on()") is True
        P.wait("PILOT.horizon.stats().drawn > 0")            # the wire is drawn on to the horizon
        assert P.tiles == [], P.tiles                         # zero LiDAR tile requests on load
        radios = P.ev("[...document.querySelectorAll('[data-p-view]')].map(b => [b.dataset.pView, b.getAttribute('aria-checked'), b.closest('[data-p-sheet-cat]') && b.closest('[data-p-sheet-cat]').dataset.pSheetCat])")
        assert radios == [['highway', 'true', 'view'], ['wire', 'false', 'view'], ['sat', 'false', 'view'], ['street', 'false', 'view']], radios
        # Dark: the pure wireframe Highway, no imagery
        P.ev("document.querySelector('[data-p-view=\"wire\"]').click()")
        P.wait("PILOT.mode() === 'grid' && document.documentElement.classList.contains('p-highway')")
        dark = P.ev("new Promise(r => PILOT.emit('dark:debug', { reply: r }))")
        assert dark['on'] is True and dark['ground'] == 'wire', dark
        assert P.ev("localStorage.getItem('pilot.view')") == 'wire'
        # Satellite: full imagery, no Highway class
        P.ev("document.querySelector('[data-p-view=\"sat\"]').click()")
        P.wait("PILOT.mode() === 'sat' && PILOT.arrival.status().view === 'sat' && !document.documentElement.classList.contains('p-highway')")
        dark = P.ev("new Promise(r => PILOT.emit('dark:debug', { reply: r }))")
        assert dark['on'] is False
        assert P.ev("localStorage.getItem('pilot.view')") == 'sat'
        assert P.ev("document.querySelector('[data-p-view=\"sat\"]').getAttribute('aria-checked')") == 'true'
        P.ev("document.querySelector('[data-p-view=\"highway\"]').click()")
        P.wait("PILOT.mode() === 'sat' && PILOT.arrival.status().view === 'highway' && document.documentElement.classList.contains('p-highway')")
        # the modes bar (or M key) choosing street is an opt-in as well
        P.ev("PILOT.setMode('street')")
        P.wait("PILOT.arrival.status().view === 'street' && !document.documentElement.classList.contains('p-highway')")
        assert P.ev("localStorage.getItem('pilot.view')") == 'street'
        assert P.tiles == [], P.tiles
        assert not P.errs, P.errs
    finally:
        P.close()
    # a returning user who chose satellite or dark keeps it; a fresh user gets the Highway
    P = Page(browser, served, storage=[['pilot.view', 'sat']])
    try:
        P.wait("PILOT.mode() === 'sat' && PILOT.arrival.status().view === 'sat'")
    finally:
        P.close()
    P = Page(browser, served, storage=[['pilot.view', 'wire']])
    try:
        P.wait("PILOT.mode() === 'grid' && PILOT.arrival.status().view === 'wire'")
    finally:
        P.close()


def test_countdown_then_lidar_fades_in(served, browser):
    P = Page(browser, served)
    try:
        assert not P.tiles, 'nothing streams on load'
        assert P.ev('PILOT.lidar.status().enabled') is False
        states = P.ev("window.__st = []; PILOT.on('arrival:state', s => __st.push([s.phase, s.left, +PILOT.lidar.gain().toFixed(3)])); 1")
        P.arrive(SITE)
        P.wait("PILOT.arrival.status().phase === 'count'", 3)
        assert P.pill() == 'LiDAR in 5'
        assert P.ev("[...document.querySelectorAll('#p-arrival button')].filter(b => !b.hidden).map(b => b.textContent)") == ['Now', 'Skip']
        time.sleep(2.2)
        assert P.pill() in ('LiDAR in 3', 'LiDAR in 2'), P.pill()
        assert not P.tiles, 'no tile before zero'
        P.wait("['fading', 'on'].includes(PILOT.arrival.status().phase)", 6)
        P.wait("PILOT.arrival.status().phase === 'on'", 6)
        st = P.ev('__st')
        phases = [s[0] for s in st]
        assert phases[:1] == ['count'] and 'loading' in phases and 'fading' in phases and phases[-1] == 'on', phases
        assert [s[1] for s in st if s[0] == 'count'][:5] == [5, 4, 3, 2, 1], st
        P.wait(f"Math.abs(PILOT.ground({SITE[0]}, {SITE[1]}) - {LID_H}) < 0.5", 15)
        assert P.tiles, 'LiDAR tiles fetched after zero'
        assert P.ev('PILOT.lidar.gain()') == 1
        assert P.pill() in ('LiDAR on', None)
        # a new jump suspends LiDAR at once (gain 0, queue empty, ground back to AWS)
        P.arrive(FAR)
        assert P.ev('PILOT.lidar.status().enabled') is False and P.ev('PILOT.lidar.gain()') == 0
        assert P.ev(f"PILOT.ground({SITE[0]}, {SITE[1]})") < 1
        P.wait("PILOT.arrival.status().phase === 'unknown'", 5)
        assert P.pill() == 'LiDAR unknown here'
        assert not P.errs, P.errs
    finally:
        P.close()


def test_mid_fade_is_partial(served, browser):
    P = Page(browser, served)
    try:
        P.ev('PILOT.arrival.config({ seconds: 1, fadeMs: 3000 })')
        P.arrive(SITE)
        P.wait("PILOT.arrival.status().phase === 'fading'", 8)
        time.sleep(1.0)
        g = P.ev('PILOT.lidar.gain()')
        assert 0 < g < 1, g
        P.wait("PILOT.arrival.status().phase === 'on'", 6)
    finally:
        P.close()


def test_cancel_on_jump_move_and_skip_wastes_nothing(served, browser):
    P = Page(browser, served)
    try:
        P.ev('PILOT.arrival.config({ seconds: 2 })')
        # new jump before zero
        P.arrive(SITE); P.wait("PILOT.arrival.status().phase === 'count'", 3)
        P.arrive((SITE[0] + 0.004, SITE[1]))
        P.wait("PILOT.arrival.status().phase === 'count'", 3)
        P.arrive((SITE[0] + 0.008, SITE[1]))
        # move away (stick, keys, FAST: any camera movement over 40 m)
        P.wait("PILOT.arrival.status().phase === 'count'", 3)
        P.ev('PILOT.cam.y += 120')
        P.wait("PILOT.arrival.status().phase === 'idle' && PILOT.arrival.status().why === 'move'", 3)
        assert P.pill() is None
        P.ev('PILOT.stop()')
        # Skip
        P.arrive(SITE); P.wait("PILOT.arrival.status().phase === 'count'", 3)
        P.ev("document.querySelector('#p-arrival [data-p-arrival=\"skip\"]').click()")
        assert P.st()['why'] == 'skip' and P.pill() == 'LiDAR skipped here'
        time.sleep(2.5)
        assert P.st()['phase'] == 'idle'
        assert not P.tiles, f'cancelled countdowns must fetch no tiles, got {P.tiles[:3]}'
        assert len(P.idx) <= 1, 'the index is read once'
        # Now loads at once
        P.ev('PILOT.arrival.config({ seconds: 30 })')
        P.arrive(SITE); P.wait("PILOT.arrival.status().phase === 'count'", 3)
        P.ev("document.querySelector('#p-arrival [data-p-arrival=\"now\"]').click()")
        P.wait("['loading', 'fading', 'on'].includes(PILOT.arrival.status().phase)", 2)
        P.wait("PILOT.arrival.status().phase === 'on'", 8)
        assert not P.errs, P.errs
    finally:
        P.close()


def test_navigate_events_and_hyperjump_hops(served, browser):
    P = Page(browser, served)
    try:
        P.ev('PILOT.arrival.config({ seconds: 30 })')
        P.arrive(FAR); P.wait("PILOT.arrival.status().phase === 'unknown'", 5)
        P.ev("PILOT.emit('depart', {})")
        # a mid-route hop of a network jump never starts a countdown
        P.ev(f"document.body.classList.add('p-hj-busy'); PILOT.emit('arrive', {{lat: {SITE[0]}, lon: {SITE[1]}}})")
        time.sleep(0.4)
        assert P.st()['phase'] == 'idle'
        P.ev("document.body.classList.remove('p-hj-busy')")
        # shared contract event from window
        P.ev(f"PILOT.flyTo({SITE[0]}, {SITE[1]}, {{instant: true, dist: 0, alt: 150}}); PILOT.emit('hyperjump:arrive', {{lat: {SITE[0]}, lon: {SITE[1]}}});"
             f"window.dispatchEvent(new CustomEvent('gridatlas:arrive', {{ detail: {{lat: {SITE[0]}, lon: {SITE[1]}}} }}))")
        P.wait("PILOT.arrival.status().phase === 'count'", 3)
        n = P.ev("(window.__n = 0, PILOT.on('arrival:state', s => { if (s.phase === 'count' && s.left === 30) __n++; }), 0)")
        P.ev(f"PILOT.emit('navigate:arrive', {{lat: {SITE[0]}, lon: {SITE[1]}}})")
        time.sleep(0.3)
        assert P.ev('__n') == 0, 'repeats for one arrival collapse into one countdown'
        P.ev("window.dispatchEvent(new CustomEvent('gridatlas:navstart', { detail: {} }))")
        assert P.st()['phase'] == 'idle' and P.st()['why'] == 'jump'
    finally:
        P.close()


def test_reduced_motion_no_fade(served, browser):
    P = Page(browser, served, reduced=True)
    try:
        assert P.ev('PILOT.reduced') is True
        P.ev("PILOT.arrival.config({ seconds: 1 }); window.__ph = []; PILOT.on('arrival:state', s => __ph.push(s.phase)); 1")
        P.arrive(SITE)
        P.wait("PILOT.arrival.status().phase === 'on'", 8)
        ph = P.ev('__ph')
        assert 'fading' not in ph and ph[-1] == 'on', ph
        assert P.ev('PILOT.lidar.gain()') == 1
    finally:
        P.close()


def test_offline_and_forced(served, browser):
    P = Page(browser, served + '?offline=1')
    try:
        P.arrive(SITE)
        P.wait("PILOT.arrival.status().phase === 'unknown'", 3)
        assert P.pill() == 'LiDAR unknown here (offline)'
        assert not P.tiles and not P.idx
    finally:
        P.close()
    P = Page(browser, served + '?lidar=1')
    try:
        P.arrive(SITE)
        time.sleep(0.5)
        assert P.st()['phase'] == 'idle' and P.pill() is None, 'forced LiDAR needs no countdown'
        assert P.ev('PILOT.lidar.status().enabled') is True
    finally:
        P.close()
