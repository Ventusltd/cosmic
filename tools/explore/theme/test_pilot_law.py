"""Browser tests for the Drone View speed law on the real page (lane N1; owner addenda 19 and 20, relay 1812).

The law itself is tested without a browser in test_pilot_law.mjs (it runs the block of pilot.js as shipped). Here the
whole page is driven the way the owner drove it in his recordings of the live build (cosmic 1b975ca), at the heights he
was at, and the numbers on the HUD strip are read back:
  A 17:48  233 m: 504 km/h within seconds of a push; FAST stepped F1 to F3 and the aircraft climbed by itself;
           27,815 m: about ten seconds to stop, and a small push gave 13,378 km/h.
  B 17:51  294 m: a touch gave 228 then 470 km/h.
  C 17:56  "Can't stop": 321 m, 504 km/h still held 8.5 s after he let go, through two turns.
  E 18:08  the path that works and must stay: the rail alone with the speed at 0; Fly here ends in a hover; a turn on
           the spot.
The page is a scratch copy of this theme folder, published with inject.py and served locally, with ?offline=1 and every
external host aborted, so the ground is level and the height above ground is exactly the height asked for.
Run (one browser at a time): /tmp/vk/build/bin/brun.sh N1 python3 -m pytest -q -x tools/explore/theme/test_pilot_law.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, shutil, socketserver, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
DISC, RAIL, FAST = '#joy .p-stick-disc', '#joy-rail', '#p-fast'
LONDON = (51.5074, -0.1278)


def _chromium():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return None
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return ''


CH = _chromium()
pytestmark = pytest.mark.skipif(CH is None, reason='Playwright unavailable')


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture(scope='module')
def url():
    root = Path(tempfile.mkdtemp(prefix='pilot-law-test-'))
    theme = root / 'theme'
    shutil.copytree(HERE, theme, ignore=shutil.ignore_patterns('__pycache__', '.pytest_cache'))
    spec = importlib.util.spec_from_file_location('inject_law', theme / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    site = root / 'site'
    inj.sync_pilot(site, inj.copy_assets(site))
    (site / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    (site / 'favicon.ico').write_bytes(b'')
    (site / 'theme' / 'play-index.json').write_text('{}')
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), functools.partial(_Quiet, directory=str(site)))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{srv.server_address[1]}/pilot/index.html'
    srv.shutdown()
    shutil.rmtree(root, ignore_errors=True)


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(**({'executable_path': CH} if CH else {}))
        yield b
        b.close()


# every frame: time, speed, height, position, heading, what the strip says, the stick's forward value
REC_JS = '''() => { window.__rec = []; if (window.__recOff) window.__recOff();
  window.__recOff = PILOT.onFrame(() => { const c = PILOT.camLL();
    __rec.push({t: performance.now(), v: PILOT.cam.speed, z: PILOT.cam.z, lat: c.lat, lon: c.lon, hdg: c.hdg,
                spd: document.getElementById('h-spd').textContent, thr: PILOT.stick.axes().thr, boost: PILOT.boost(), fast: PILOT.fast()}); }); }'''


def _open(browser, url, height, w=390, h=844, reduced=False):
    """A phone at a hover at `height` metres above level ground over London, speed 0, recording every frame."""
    ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=w < 900, is_mobile=w < 900,
                              reduced_motion='reduce' if reduced else 'no-preference')
    ctx.add_init_script("try { localStorage.setItem('p-stick-hint', '1'); } catch (e) {}")
    pg = ctx.new_page(); errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') else r.abort())
    pg.goto(url + '?offline=1', wait_until='load')
    pg.wait_for_function('window.PILOT && PILOT.debug && PILOT.debug().ready && PILOT.stick && PILOT.law', timeout=15000)
    pg.evaluate(f"PILOT.stop(); void PILOT.flyTo({LONDON[0]}, {LONDON[1]}, {{ alt: {height}, instant: true, beacon: false }})")
    pg.wait_for_timeout(300)
    assert abs(pg.evaluate('PILOT.camLL().agl') - height) < 0.5 and pg.evaluate('PILOT.cam.speed') == 0
    pg.evaluate(REC_JS)
    return ctx, pg, errs


def _rec(pg):
    return pg.evaluate('window.__rec.slice()')


def _centre(pg, sel):
    b = pg.locator(sel).bounding_box()
    return b['x'] + b['width'] / 2, b['y'] + b['height'] / 2, b


def _push(pg, fy, fx=0.0):
    """Left thumb down on the disc and slid to (fx, fy) x its half size (fy < 0 is forward). Stays down."""
    cx, cy, b = _centre(pg, DISC)
    pg.mouse.move(cx, cy); pg.mouse.down()
    pg.mouse.move(cx + fx * b['width'] / 2, cy + fy * b['height'] / 2, steps=4)


def _kmh(v):
    return v * 3.6


def _strip(pg):
    return pg.evaluate("document.getElementById('h-spd').textContent")


def _is(v, want):
    return abs(v - want) <= 1e-6 * max(1.0, abs(want))


def _stop_seconds(rec, t0):
    """Seconds from t0 (ms) to the first frame at exactly 0 m/s, and the speed at t0."""
    after = [r for r in rec if r['t'] >= t0]
    hit = next((r for r in after if r['v'] == 0), None)
    return ((hit['t'] - t0) / 1000 if hit else None), after[0]['v'], after


def _moved_m(a, b):
    return (((a['lat'] - b['lat']) * 111320) ** 2 + ((a['lon'] - b['lon']) * 69300) ** 2) ** 0.5


# ---------------------------------------------------------------- recording A: a push at 233 m; FAST; no climb
def test_a_push_at_233_m_is_210_kmh_not_504_and_letting_go_is_a_hover(browser, url):
    ctx, pg, errs = _open(browser, url, 233)
    try:
        assert _strip(pg) == 'HOVER', 'at rest the strip says so'
        top = pg.evaluate('PILOT.law.cap(233, false)')
        assert abs(top - 58.25) < 1e-9
        _push(pg, -0.98)
        pg.wait_for_timeout(4200)                              # the recording: 65, 369, 504 km/h on frames 2.44 s apart
        held = _rec(pg)
        assert max(r['v'] for r in held) <= top * (1 + 1e-6), 'never over the top speed for 233 m, however long it is held'
        assert _is(held[-1]['v'], top) and held[-1]['spd'] == '210 km/h', held[-1]
        t95 = next(r['t'] for r in held if r['v'] >= 0.95 * top) - next(r['t'] for r in held if r['thr'] > 0)
        assert t95 < 1500, f'at the top speed {t95:.0f} ms after the push'
        t0 = pg.evaluate('performance.now()'); pg.mouse.up()
        pg.wait_for_timeout(3000)
        ts, v0, after = _stop_seconds(_rec(pg), t0)
        assert ts is not None and ts <= 1.3 + 0.15, f'let go: stopped after {ts} s from {_kmh(v0):.0f} km/h'
        still = [r for r in after if r['t'] >= t0 + ts * 1000 + 50]
        assert all(r['v'] == 0 and r['spd'] == 'HOVER' for r in still), 'it stays stopped and the strip reads HOVER'
        assert _moved_m(still[0], still[-1]) < 0.01 and abs(still[0]['z'] - still[-1]['z']) < 0.2, 'position and height held'
        assert max(r['z'] for r in _rec(pg)) - min(r['z'] for r in _rec(pg)) < 0.5, 'the height never moved'
        assert not errs, errs
    finally:
        ctx.close()


def test_a_fast_is_held_at_233_m_no_levels_no_climb_no_latch(browser, url):
    ctx, pg, errs = _open(browser, url, 233)
    try:
        plain, fast = pg.evaluate('[PILOT.law.cap(233, false), PILOT.law.cap(233, true)]')
        assert abs(fast - 116.5) < 1e-9
        # a tap on FAST, as he tapped it: nothing is switched on; a hover again (owner addendum 70: FAST is the accelerator)
        pg.click(FAST); pg.wait_for_timeout(1500)
        assert pg.evaluate('[PILOT.fast(), PILOT.boost(), PILOT.cam.speed]') == [0, False, 0]
        assert _strip(pg) == 'HOVER' and pg.get_attribute(FAST, 'data-label') is None and pg.get_attribute(FAST, 'aria-label') == 'Accelerate (hold)'
        # the accelerator held alone flies forward (it flew nothing before addendum 70); let go, a hover
        fx, fy, _ = _centre(pg, FAST)
        pg.mouse.move(fx, fy); pg.mouse.down(); pg.wait_for_timeout(1200)
        held = pg.evaluate('[PILOT.fast(), PILOT.boost(), PILOT.cam.speed]')
        assert held[:2] == [0, True] and held[2] > 1, held
        pg.mouse.up(); pg.wait_for_timeout(1500)
        assert pg.evaluate('PILOT.cam.speed') == 0
        # the stick with FAST held (the F key, so the mouse keeps the disc): 419 km/h at the very most, for as long as it is held
        _push(pg, -0.98); pg.keyboard.down('f')
        pg.wait_for_timeout(6000)                              # the recording climbed from 233 m to 4,098 m in this time
        r = _rec(pg)[-1]
        assert _is(r['v'], fast) and r['spd'] == '419 km/h' and r['fast'] == 0 and r['boost'] is True, r
        assert pg.get_attribute('#h-spd', 'data-fast') == '1' and pg.get_attribute(FAST, 'aria-pressed') == 'true'
        pg.keyboard.up('f'); pg.wait_for_timeout(1200)
        r = _rec(pg)[-1]
        assert _is(r['v'], plain) and r['boost'] is False, 'FAST let go: the plain top speed, nothing latched'
        pg.mouse.up(); pg.wait_for_timeout(1700)
        rec = _rec(pg)
        assert rec[-1]['v'] == 0 and rec[-1]['spd'] == 'HOVER'
        assert max(x['v'] for x in rec) <= fast * (1 + 1e-6) and all(x['fast'] == 0 for x in rec), 'no level was ever set'
        assert max(x['z'] for x in rec) - min(x['z'] for x in rec) < 0.5, 'the aircraft never climbed by itself'
        assert not errs, errs
    finally:
        ctx.close()


def test_a_high_up_a_small_push_is_small_and_a_stop_takes_a_second(browser, url):
    ctx, pg, errs = _open(browser, url, 27815)
    try:
        top = pg.evaluate('PILOT.law.cap(27815, false)')
        _push(pg, -0.3)                                        # a small push: the recording read 13,378 km/h
        pg.wait_for_timeout(2500)
        small = _rec(pg)[-1]
        # Grid Explorer's stick (owner addendum 70): 0.36 of the travel is the stick value 0.36 and the law's 0.36 ^ 1.5 of the
        # top speed, 1,081 km/h, a twelfth of the recording (the stick's own dead zone and soft square made it 192 km/h before)
        assert abs(small['v'] / top - 0.36 ** 1.5) <= 0.01 and _kmh(small['v']) < 13378 / 12, f"a small push at 27,815 m gives {_kmh(small['v']):.0f} km/h"
        pg.mouse.up(); pg.wait_for_timeout(1700)
        assert _rec(pg)[-1]['v'] == 0
        _push(pg, -0.98); pg.wait_for_timeout(2500)
        full = _rec(pg)[-1]
        assert _is(full['v'], top) and abs(_kmh(top) - 5006.7) < 0.1, full
        t0 = pg.evaluate('performance.now()'); pg.mouse.up()
        pg.wait_for_timeout(2500)
        ts, v0, after = _stop_seconds(_rec(pg), t0)
        assert ts is not None and ts <= 1.3 + 0.15, f'stopped after {ts} s from {_kmh(v0):.0f} km/h (the recording: about ten seconds)'
        assert after[-1]['spd'] == 'HOVER' and abs(after[-1]['z'] - after[0]['z']) < 0.5
        assert not errs, errs
    finally:
        ctx.close()


# ---------------------------------------------------------------- recording B: a touch at 294 m
def test_b_a_touch_at_294_m_is_one_steady_speed(browser, url):
    ctx, pg, errs = _open(browser, url, 294)
    try:
        _push(pg, -0.6)
        pg.wait_for_timeout(2000); v2 = _rec(pg)[-1]['v']      # the recording: 228 km/h
        pg.wait_for_timeout(2000); v4 = _rec(pg)[-1]['v']      # the recording: 470 km/h
        thr = pg.evaluate('PILOT.stick.sent().thr')
        want = pg.evaluate(f'PILOT.law.target(294, {thr}, 0, false)')
        # one steady speed: 0.72 of the travel is the stick value 0.72 (Grid Explorer's reading, owner addendum 70) and the
        # law's 0.72 ^ 1.5 of the top speed, 162 km/h (the stick's own soft curve made this under 120 km/h before)
        assert v2 == v4 and _is(v2, want) and abs(thr - 0.72) <= 0.01, (v2, v4, want, thr)
        pg.mouse.move(*_centre(pg, DISC)[:2])                  # the thumb back to the middle without lifting: a hover
        pg.wait_for_timeout(1700)
        assert _rec(pg)[-1]['v'] == 0
        pg.mouse.up()
        assert not errs, errs
    finally:
        ctx.close()


def test_inching_near_the_ground_at_walking_pace(browser, url):
    ctx, pg, errs = _open(browser, url, 40)
    try:
        _push(pg, -0.2)                                        # a quarter of the travel: Grid Explorer's stick has no dead zone (owner addendum 70)
        pg.wait_for_timeout(1500)
        r = _rec(pg)[-1]
        assert 0.2 < r['v'] <= 1.6, f"near the ground a part push is walking pace or slower: {r['v']:.2f} m/s"
        assert r['spd'] in ('1 km/h', '2 km/h', '3 km/h', '4 km/h', '5 km/h', '6 km/h'), r['spd']
        a = _rec(pg)[-1]; pg.wait_for_timeout(2000); b = _rec(pg)[-1]
        assert 0.3 < _moved_m(a, b) < 4, f'two seconds of it moves {_moved_m(a, b):.2f} m'
        pg.mouse.up(); pg.wait_for_timeout(1500)
        assert _rec(pg)[-1]['spd'] == 'HOVER'
        assert not errs, errs
    finally:
        ctx.close()


# ---------------------------------------------------------------- recording C: "Can't stop"
def test_c_at_321_m_he_can_stop_and_the_turns_stay_on_the_spot(browser, url):
    ctx, pg, errs = _open(browser, url, 321)
    try:
        _push(pg, -0.98); pg.wait_for_timeout(5000)            # 41.5 s to 46.5 s of the recording: 18 to 504 km/h
        r = _rec(pg)[-1]
        assert r['spd'] == '289 km/h', r
        t0 = pg.evaluate('performance.now()'); pg.mouse.up()   # 48.5 s: he lets go
        pg.wait_for_timeout(2000)
        ts, v0, after = _stop_seconds(_rec(pg), t0)
        assert ts is not None and ts <= 1.3 + 0.15, f'stopped {ts} s after letting go'
        here = _rec(pg)[-1]
        assert here['spd'] == 'HOVER' and _moved_m(after[0], here) < 120, f'{_moved_m(after[0], here):.0f} m travelled while stopping'
        _push(pg, 0.0, -0.95); pg.wait_for_timeout(4500)       # 52 s to 57 s: the thumb hard left, two turns' worth
        pg.mouse.up(); pg.wait_for_timeout(200)
        turn = [x for x in _rec(pg) if x['t'] > here['t']]
        assert all(x['v'] == 0 and x['spd'] == 'HOVER' for x in turn), 'a turn on the spot stays on the spot'
        d = (here['hdg'] - turn[-1]['hdg'] + 360) % 360
        assert d > 150, f'turned {d:.0f} degrees'
        assert _moved_m(here, turn[-1]) < 0.01 and abs(here['z'] - turn[-1]['z']) < 0.2
        # a real thumb wobbles: hard over with a tenth of the disc forward is still a turn on the spot, and the strip does not
        # flicker (the core's turn lock; Grid Explorer's stick has no dead zone, owner addendum 70: a quarter forward creeps now)
        t1 = pg.evaluate('performance.now()')
        _push(pg, -0.1, 0.95); pg.wait_for_timeout(2000)
        fwd = pg.evaluate('PILOT.stick.axes().thr')
        pg.mouse.up(); pg.wait_for_timeout(200)
        wob = [x for x in _rec(pg) if x['t'] > t1 + 60]
        assert fwd > 0, 'the thumb did ask for a little forward'
        assert all(x['v'] == 0 and x['spd'] == 'HOVER' for x in wob) and _moved_m(here, wob[-1]) < 0.01, 'a wobble while turning stays a hover'
        assert not errs, errs
    finally:
        ctx.close()


def test_keys_follow_the_same_law(browser, url):
    ctx, pg, errs = _open(browser, url, 233, w=1366, h=768)
    try:
        pg.keyboard.down('w'); pg.wait_for_timeout(1500)
        assert _is(_rec(pg)[-1]['v'], 58.25)
        t0 = pg.evaluate('performance.now()'); pg.keyboard.up('w')
        pg.wait_for_timeout(1500)
        ts, v0, after = _stop_seconds(_rec(pg), t0)
        assert ts is not None and ts <= 1.3 + 0.15, f'W released: stopped after {ts} s'
        assert after[-1]['spd'] == 'HOVER'
        pg.keyboard.down('w'); pg.wait_for_timeout(800); pg.keyboard.down('s'); pg.keyboard.up('w'); pg.wait_for_timeout(1200)
        assert _rec(pg)[-1]['v'] == 0, 'S is the brake; it never flies backwards'
        pg.keyboard.up('s')
        # the wheel sets a speed no higher than the stick can
        pg.evaluate("document.getElementById('pv').dispatchEvent(new WheelEvent('wheel', { deltaY: -100000, bubbles: true, cancelable: true }))")
        pg.wait_for_timeout(300)
        assert 0 < pg.evaluate('PILOT.cam.speed') <= 58.25 * (1 + 1e-6)
        pg.evaluate('PILOT.stop()')
        assert not errs, errs
    finally:
        ctx.close()


# ---------------------------------------------------------------- recording E: the path that works stays
def test_e_rail_alone_fly_here_and_a_turn_keep_the_hover(browser, url):
    ctx, pg, errs = _open(browser, url, 233)
    try:
        cx, cy, b = _centre(pg, RAIL)
        pg.mouse.move(cx, cy); pg.mouse.down(); pg.mouse.move(cx, cy - b['height'] * 0.45, steps=4)
        pg.wait_for_timeout(2500)
        up = _rec(pg)
        assert up[-1]['z'] > 500 and all(r['v'] == 0 for r in up), 'the rail alone climbs with the speed at 0'   # how fast is lane N2's
        assert _moved_m(up[0], up[-1]) < 0.01, 'straight up'
        assert up[-1]['spd'] == '0 km/h', 'climbing is not a hover: the strip shows the speed'
        pg.mouse.up(); pg.wait_for_timeout(400)
        assert _rec(pg)[-1]['spd'] == 'HOVER'
        # tap, card, Fly here: the flight shows its real speed and ends in a hover at the place
        pg.evaluate(f"window.__arr = 0; PILOT.on('arrive', () => window.__arr++); void PILOT.flyTo({LONDON[0] + 0.3}, {LONDON[1]}, {{ alt: 178, beacon: false }})")
        pg.wait_for_function('window.__arr >= 1', timeout=30000)
        pg.wait_for_timeout(500)
        r = _rec(pg)[-1]
        assert r['v'] == 0 and r['spd'] == 'HOVER' and abs(pg.evaluate('PILOT.camLL().agl') - 178) < 1, r
        assert max(x['v'] for x in _rec(pg)) > 1000, 'the flight itself was fast, and the strip showed it'
        h0 = r['hdg']
        _push(pg, 0.0, 0.95); pg.wait_for_timeout(7500); pg.mouse.up(); pg.wait_for_timeout(200)
        turn = [x for x in _rec(pg) if x['t'] > r['t']]
        swept = sum((b2['hdg'] - a2['hdg'] + 540) % 360 - 180 for a2, b2 in zip(turn, turn[1:]))
        assert swept > 330, f'a full turn on the spot ({swept:.0f} degrees from {h0:.0f})'
        assert all(x['v'] == 0 for x in turn) and _moved_m(r, turn[-1]) < 0.01
        assert not errs, errs
    finally:
        ctx.close()


def test_modules_keep_their_speed_api(browser, url):
    """PILOT.setSpeed and the FAST levels stay as the contract has them (other suites rely on them): a commanded cruise is
    flown by the core, not stopped by the law; the stick takes it over; PILOT.stop is a hover."""
    ctx, pg, errs = _open(browser, url, 12000)
    try:
        pg.evaluate('PILOT.setFast(3); PILOT.setSpeed(2500)')
        pg.wait_for_timeout(4000)
        assert pg.evaluate('PILOT.cam.speed') > 1500 and pg.get_attribute('#h-spd', 'data-fast') == '3'
        pg.evaluate('PILOT.setFast(0); PILOT.stop()'); pg.wait_for_timeout(200)
        assert pg.evaluate('[PILOT.fast(), PILOT.cam.speed]') == [0, 0]
        pg.evaluate('PILOT.setSpeed(60)'); pg.wait_for_timeout(1500)
        assert abs(pg.evaluate('PILOT.cam.speed') - 60) < 0.5, 'a commanded cruise holds'
        _push(pg, -0.98); pg.wait_for_timeout(300); pg.mouse.up(); pg.wait_for_timeout(1800)
        assert pg.evaluate('PILOT.cam.speed') == 0, 'the stick took it over, and letting go is a hover'
        assert not errs, errs
    finally:
        ctx.close()
