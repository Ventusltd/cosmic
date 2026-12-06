"""Browser tests for "never lost" in Drone View (package B04; reviews R3 items 1, 3, 4 and R7 item 1).

  1. Back down: the return pose is where the climb began, saved when the camera first passes 25 km going up; while high a
     chip "Back down" sits in the bottom band (outside the central 60 percent) and a "You were here" ring marks the place;
     one tap returns within 50 m, 10 percent of the height and 2 degrees of the heading. Below 25 km the chip is not in
     the DOM. A second visit returns to the second place, not the first.
  2. Pose in the address: #at=lat,lon,height,heading is written once the camera is still and read on load, so a reload
     puts the camera back where it was. The old two-number form still loads; a bad height falls back to the default.
     A hyperjump/hand-off address (?latitude&longitude&zoom&alt&node) never opens a SatNav route on reload; a true
     SatNav link still does.
  3. Height reads in km once high, and the HUD strip never overflows at 360 and 390 px.

Builds pilot/ the way inject.py publishes it into a temp site, serves it on 127.0.0.1 with ?offline=1 and aborts every
other host. Theme dir: $PILOT_THEME when set (a scratch tree with the B04 hunks applied), else this file's folder.
Run: python3 -m pytest -q -x test_pilot_pose.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, math, os, shutil, socketserver, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
THEME = Path(os.environ['PILOT_THEME']) if os.environ.get('PILOT_THEME') else HERE


def _chromium():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return None
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return ''


CH = _chromium()
pytestmark = pytest.mark.skipif(CH is None or not (THEME / 'pilot-zoomout.js').is_file(), reason='Playwright or pilot-zoomout.js unavailable')

SUB_A = (51.4447, 0.7090)    # Grain (OSM substation), Kent
SUB_B = (53.3840, -1.2310)   # a second place, South Yorkshire


@pytest.fixture(scope='module')
def served():
    spec = importlib.util.spec_from_file_location('inject_pose', THEME / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    tmp = Path(tempfile.mkdtemp(prefix='pilot-pose-test-'))
    vers = inj.copy_assets(tmp)
    inj.sync_pilot(tmp, vers)
    (tmp / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    (tmp / 'favicon.ico').write_bytes(b'')
    (tmp / 'theme' / 'play-index.json').write_text('{}')

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(tmp)))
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


def _ctx(browser, w=390, h=844):
    ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=True, is_mobile=True, device_scale_factor=1)
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') else r.abort())
    return ctx


def _page(ctx, url):
    pg = ctx.new_page(); errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url)
    _ready(pg)
    return pg, errs


def _ready(pg):
    pg.wait_for_function('window.PILOT && PILOT.debug && PILOT.debug().ready && !PILOT.debug().flight', timeout=30000)
    pg.wait_for_timeout(300)


def _settle(pg, timeout=30000):
    pg.wait_for_function('!PILOT.debug().flight && PILOT.debug().zoomT === null', timeout=timeout)
    pg.wait_for_timeout(150)


def _cam(pg):
    return pg.evaluate('(() => { const c = PILOT.camLL(); return { lat: c.lat, lon: c.lon, agl: c.agl, hdg: c.hdg }; })()')


def _m(a, b):
    x = (b['lon'] - a['lon']) * math.cos(math.radians((a['lat'] + b['lat']) / 2)) * 111320
    y = (b['lat'] - a['lat']) * 111320
    return math.hypot(x, y)


def _ang(a, b):
    return abs((a - b + 540) % 360 - 180)


def _put(pg, lat, lon, alt, hdg):
    pg.evaluate(f'PILOT.flyTo({lat}, {lon}, {{ alt: {alt}, dist: 0, hdg: {hdg}, pitch: -0.3, instant: true, beacon: false, source: "test" }})')
    pg.wait_for_timeout(400)


def _climb_past_400km(pg):
    for _ in range(14):
        pg.evaluate('PILOT.zoomBy(3)')
        _settle(pg)
        if _cam(pg)['agl'] > 400000:
            return
    raise AssertionError('never climbed above 400 km')


def _chip(pg):
    return pg.evaluate('''(() => { const e = document.getElementById('p-zoom-back'); if (!e) return null;
      const r = e.getBoundingClientRect(), s = getComputedStyle(e);
      return { t: e.textContent, l: r.left, t0: r.top, r: r.right, b: r.bottom, h: r.height, vis: s.visibility !== 'hidden' && s.display !== 'none' }; })()''')


def _back_and_check(pg, start):
    c = _chip(pg)
    assert c and c['vis'] and c['t'] == 'Back down', c
    W, H = 390, 844
    inside = c['l'] < 0.8 * W and c['r'] > 0.2 * W and c['t0'] < 0.8 * H and c['b'] > 0.2 * H
    assert not inside, f'chip {c} must sit outside the central 60 percent'
    assert c['h'] >= 44
    pg.click('#p-zoom-back')
    pg.wait_for_function('PILOT.camLL().agl < 25000', timeout=30000)
    _settle(pg)
    end = _cam(pg)
    assert _m(start, end) < 50, (start, end)
    assert abs(end['agl'] - start['agl']) <= 0.1 * start['agl'], (start, end)
    assert _ang(end['hdg'], start['hdg']) <= 2, (start, end)
    assert pg.evaluate("document.getElementById('p-zoom-back')") is None, 'below 25 km the chip is not in the DOM'


def test_back_down_returns_to_where_the_climb_began(served, browser):
    ctx = _ctx(browser)
    try:
        pg, errs = _page(ctx, served + '?offline=1')
        assert pg.evaluate("document.getElementById('p-zoom-back')") is None
        _put(pg, SUB_A[0], SUB_A[1], 300, 37)
        start = _cam(pg)
        _climb_past_400km(pg)
        _settle(pg)
        ring = pg.evaluate('PILOT.overview.ring()')
        assert ring, 'the "You were here" ring is drawn while high'
        drawn = [l['t'] for l in pg.evaluate('PILOT.labels()')['drawn']]
        assert 'You were here' in drawn, drawn
        _back_and_check(pg, start)

        # a second place: the return goes there, not to the first
        _put(pg, SUB_B[0], SUB_B[1], 500, 200)
        start2 = _cam(pg)
        _climb_past_400km(pg)
        _settle(pg)
        _back_and_check(pg, start2)

        # the ring itself is a way back: tap it
        _put(pg, SUB_A[0], SUB_A[1], 800, 120)
        start3 = _cam(pg)
        pg.evaluate('PILOT.overview()')
        _settle(pg)
        ring = pg.evaluate('PILOT.overview.ring()')
        assert ring, 'ring after the Whole network flight'
        pg.evaluate("window.__back = 0; window.__pick = 0; PILOT.on('zoomout:back', () => { window.__back++; }); PILOT.on('pick', () => { window.__pick++; }); PILOT.on('tap', () => { window.__pick++; })")
        pg.mouse.click(ring['x'], ring['y'])
        pg.wait_for_timeout(200)
        assert pg.evaluate('[window.__back, window.__pick]') == [1, 0], 'a tap on the ring goes back down and reaches no other layer'
        pg.wait_for_function('PILOT.camLL().agl < 25000', timeout=30000)
        _settle(pg)
        assert _m(start3, _cam(pg)) < 50
        assert not errs, errs
    finally:
        ctx.close()


def test_network_link_offers_fly_down(served, browser):
    ctx = _ctx(browser)
    try:
        pg, errs = _page(ctx, served + '?offline=1#view=network')
        pg.wait_for_function('PILOT.camLL().agl > 100000', timeout=30000)
        _settle(pg)
        c = _chip(pg)
        assert c and c['t'] == 'Fly down', c
        pg.click('#p-zoom-back')
        pg.wait_for_function('PILOT.camLL().agl < 25000', timeout=30000)
        assert not errs, errs
    finally:
        ctx.close()


def test_reload_puts_the_camera_back(served, browser):
    ctx = _ctx(browser)
    try:
        pg, errs = _page(ctx, served + '?offline=1')
        _put(pg, SUB_A[0], SUB_A[1], 300, 0)
        pg.evaluate('PILOT.stickInput({ thr: 1 })'); pg.wait_for_timeout(3000)
        pg.evaluate('PILOT.stickInput({ thr: 0 }); PILOT.stop()')
        a = _cam(pg)['agl']
        pg.evaluate(f'PILOT.zoomBy({2000 / a})'); _settle(pg)
        pg.evaluate('PILOT.cam.yaw = 90 * Math.PI / 180; PILOT.stop()')
        pg.wait_for_timeout(1600)
        before = _cam(pg)
        h = pg.evaluate("PILOT.hash('at')")
        parts = h.split(',')
        assert len(parts) == 4, h
        assert parts[0] == f"{before['lat']:.5f}" and parts[3] in ('90', '89', '91'), (h, before)
        pg.reload(); _ready(pg)
        after = _cam(pg)
        assert _m(before, after) < 100, (before, after)
        assert abs(after['agl'] - before['agl']) <= 0.1 * before['agl'], (before, after)
        assert _ang(after['hdg'], before['hdg']) <= 5, (before, after)
        assert not errs, errs
    finally:
        ctx.close()


def test_old_and_bad_at_forms_still_load(served, browser):
    ctx = _ctx(browser)
    try:
        pg, errs = _page(ctx, served + '?offline=1#at=51.5,-0.1')
        c = _cam(pg)
        assert _m({'lat': 51.5, 'lon': -0.1}, c) < 1500 and 100 < c['agl'] < 400, c
        pg.close()
        pg, errs2 = _page(ctx, served + '?offline=1#at=51.5,-0.1,abc')
        c = _cam(pg)
        assert 100 < c['agl'] < 400, f'bad height falls back to the default 230 m: {c}'
        pg.close()
        pg, errs3 = _page(ctx, served + '?offline=1#at=51.5,-0.1,5,abc')
        assert _cam(pg)['agl'] >= 39, 'height is clamped to 40 m at least'
        assert not (errs + errs2 + errs3), errs + errs2 + errs3
    finally:
        ctx.close()


def test_hyperjump_address_reload_opens_no_satnav_route(served, browser):
    ctx = _ctx(browser)
    try:
        hj = '?offline=1&latitude=53.38400&longitude=-1.23100&zoom=14&alt=500&node=sub%3Atest-400'
        pg, errs = _page(ctx, served + hj + '#at=53.37900,-1.23100,500,0')
        c = _cam(pg)
        assert _m({'lat': 53.379, 'lon': -1.231}, c) < 50, c
        assert pg.evaluate('PILOT.nav ? PILOT.nav.link() : null') is None, 'no SatNav destination from a jump address'
        assert pg.evaluate('PILOT.openPanelName()') != 'nav'
        assert 'SatNav link not used' not in pg.inner_text('body')
        pg.close()
        # without #at the hand-off place itself is the start
        pg, errs2 = _page(ctx, served + hj)
        assert _m({'lat': 53.384, 'lon': -1.231}, _cam(pg)) < 1500
        assert pg.evaluate('PILOT.nav ? PILOT.nav.link() : null') is None
        pg.close()
        # a true SatNav link still opens its route
        pg, errs3 = _page(ctx, served + '?offline=1&latitude=53.38400&longitude=-1.23100&mode=compass')
        assert pg.evaluate('PILOT.nav ? PILOT.nav.link() : null'), 'a SatNav link keeps its destination'
        assert not (errs + errs2 + errs3), errs + errs2 + errs3
    finally:
        ctx.close()


@pytest.mark.parametrize('w', [360, 390])
def test_height_in_km_when_high_and_strip_fits(served, browser, w):
    ctx = _ctx(browser, w, 844)
    try:
        pg, errs = _page(ctx, served + '?offline=1')
        assert pg.evaluate('[PILOT.fmtHeight(612000), PILOT.fmtHeight(12300), PILOT.fmtHeight(300), PILOT.fmtHeight(9999.4)]') == \
            ['612 km', '12.3 km', '300 m', '9999 m']
        for alt, want in ((612000, '612 km'), (12300, '12.3 km'), (300, '300 m')):
            _put(pg, SUB_A[0], SUB_A[1], alt, 0)
            pg.wait_for_timeout(250)
            t = pg.inner_text('#h-alt').strip()
            assert t.lstrip('~') == want, (alt, t)   # offline the ground is unknown: "~" marks height above sea level
            fit = pg.evaluate('''[...document.querySelectorAll('.hud-strip, .hud-ro')].map(e => [e.scrollWidth, e.clientWidth])''')
            assert all(s <= c for s, c in fit), (alt, fit)
        assert not errs, errs
    finally:
        ctx.close()
