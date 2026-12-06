"""Regression tests for Drone View "Fly here" (HWY lane FLYHERE, WAYPOINT-61).

Owner report 2026-12-06: tapping or clicking a point (overview "Pick on map", or the tap chip on the 3D view) and
choosing "Fly here" is glitchy. Three root causes, each pinned here:
  1. Phones: the stick (pilot-stick.js lift(), DOCKS had .p-hud-bottom) and the core (layoutSlots puts the bottom HUD
     slot above #p-bl) chased each other, so the tap chip and the stick jumped about 200 px every half second. The
     finger aimed at "Fly here" landed on the map instead: no flight, a new tap chip somewhere else, and a quick second
     tap there fired the double-tap path to the wrong point.
  2. flyTo's default 800 m stand-off was applied along the camera->target bearing even when the target was nearer
     than that, so "Fly here" on a near point flew BACKWARDS and ended further from it than it started.
  3. flyTo did not end a PILOT.steer follow (SatNav): after arrival the follow steered the camera away again.

Builds pilot/ the way inject.py publishes it into a temp site, serves it on 127.0.0.1 with ?offline=1 and aborts
every non-local request. Theme dir: this file's folder when it holds inject.py, else $PILOT_THEME (default: the
HWY integration tree, else the cosmic checkout).
Run: python3 -m pytest -q test_pilot_flyhere.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, os, shutil, socketserver, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
_DEF = next((p for p in (Path('/tmp/vk/hwy/wt/tools/explore/theme'), Path('/home/claude/cosmic/tools/explore/theme')) if (p / 'inject.py').exists()), None)
THEME = HERE if (HERE / 'inject.py').exists() else Path(os.environ.get('PILOT_THEME', str(_DEF)))


def _chromium():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return None
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return ''


CH = _chromium()
READY = (THEME / 'pilot-goto.js').is_file() and (THEME / 'pilot-stick.js').is_file()
pytestmark = pytest.mark.skipif(CH is None or not READY, reason='Playwright, pilot-goto.js or pilot-stick.js unavailable')


@pytest.fixture(scope='module')
def served():
    spec = importlib.util.spec_from_file_location('inject_flyhere', THEME / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    tmp = Path(tempfile.mkdtemp(prefix='pilot-flyhere-test-'))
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
    yield f'http://127.0.0.1:{srv.server_address[1]}/pilot/index.html?offline=1'
    srv.shutdown(); shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(**({'executable_path': CH} if CH else {}))
        yield b
        b.close()


INSTR = r'''(() => {
  const P = window.PILOT, T = window.__fh = { ev: [] };
  const of = P.flyTo; P.flyTo = function (lat, lon, o) { T.ev.push({ k: 'flyTo', lat: +lat, lon: +lon, src: o && o.source }); return of.apply(this, arguments); };
  ['tap', 'steer:cancel', 'arrive'].forEach(n => P.on(n, d => T.ev.push({ k: n, d: d ? JSON.parse(JSON.stringify(d)) : null })));
})()'''


def _open(browser, served, w, h, touch):
    ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=touch, is_mobile=touch, device_scale_factor=1)
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') else r.abort())
    pg = ctx.new_page(); errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(served)
    pg.wait_for_function('window.PILOT && PILOT.debug && PILOT.debug().ready && !PILOT.debug().flight', timeout=30000)
    pg.wait_for_timeout(300)
    pg.evaluate(INSTR)
    return ctx, pg, errs


def _tap(pg, touch, x, y):
    if touch:
        pg.touchscreen.tap(x, y)
    else:
        pg.mouse.click(x, y)


def _centre(pg, sel):
    return pg.evaluate('s => { const r = document.querySelector(s).getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }', sel)


def _ev(pg, k):
    return pg.evaluate('k => __fh.ev.filter(e => e.k === k)', k)


def test_phone_tap_chip_holds_still_and_fly_here_flies_to_the_tapped_point(served, browser):
    ctx, pg, errs = _open(browser, served, 390, 844, True)
    try:
        _tap(pg, True, 195, 523)
        pg.wait_for_selector('.p-goto-chip .p-goto-fly', state='visible')
        tapped = _ev(pg, 'tap')[-1]['d']
        # the chip and the stick must stay put while the chip is up (it lives 6 s); sample over > 2 layout periods
        pos = []
        for _ in range(16):
            pos.append(pg.evaluate('''[document.querySelector('.p-goto-chip .p-goto-fly').getBoundingClientRect().top,
                                      document.getElementById('p-bl').getBoundingClientRect().top]'''))
            pg.wait_for_timeout(80)
        chip_span = max(p[0] for p in pos) - min(p[0] for p in pos)
        stick_span = max(p[1] for p in pos) - min(p[1] for p in pos)
        assert chip_span < 2 and stick_span < 2, ('chip / stick jump', pos)
        # the finger on "Fly here" starts exactly one flight, to the tapped point, and makes no new map tap
        x, y = _centre(pg, '.p-goto-chip .p-goto-fly')
        _tap(pg, True, x, y)
        pg.wait_for_timeout(150)
        flies, taps = _ev(pg, 'flyTo'), _ev(pg, 'tap')
        assert len(taps) == 1, ('Fly here fell through to the map', taps)
        assert len(flies) == 1, flies
        assert abs(flies[0]['lat'] - tapped['lat']) < 1e-9 and abs(flies[0]['lon'] - tapped['lon']) < 1e-9, (flies, tapped)
        assert not pg.evaluate("!!(document.querySelector('.p-goto-chip') && document.querySelector('.p-goto-chip').offsetParent)"), 'chip stayed open'
        assert not errs, errs
    finally:
        ctx.close()


@pytest.mark.parametrize('w,h,touch', [(1366, 768, False), (390, 844, True)], ids=['1366x768-mouse', '390x844-touch'])
def test_fly_here_on_a_near_point_moves_toward_it_never_backwards(served, browser, w, h, touch):
    ctx, pg, errs = _open(browser, served, w, h, touch)
    try:
        pg.evaluate('PILOT._timeScale = 4')
        c0 = pg.evaluate('PILOT.camLL()')
        _tap(pg, touch, w / 2, h * 0.62)            # ground a few hundred metres ahead (inside the old 800 m stand-off)
        pg.wait_for_selector('.p-goto-chip .p-goto-fly', state='visible')
        t = _ev(pg, 'tap')[-1]['d']
        d0 = pg.evaluate('a => PILOT.dist(a[0], a[1], a[2], a[3])', [c0['lat'], c0['lon'], t['lat'], t['lon']])
        assert d0 < 800, ('test needs a near point', d0)
        x, y = _centre(pg, '.p-goto-chip .p-goto-fly')
        _tap(pg, touch, x, y)
        pg.wait_for_function('!PILOT.debug().flight', timeout=20000)
        c1 = pg.evaluate('PILOT.camLL()')
        d1 = pg.evaluate('a => PILOT.dist(a[0], a[1], a[2], a[3])', [c1['lat'], c1['lon'], t['lat'], t['lon']])
        back = pg.evaluate('a => PILOT.dist(a[0], a[1], a[2], a[3])', [c0['lat'], c0['lon'], c1['lat'], c1['lon']])
        assert d1 < d0 * 0.75, ('ended further from the point than it started', d0, d1)
        assert back <= d0 + 1, (back, d0)            # it moved toward the point, not past it or away
        assert len(_ev(pg, 'flyTo')) == 1 and len(_ev(pg, 'arrive')) == 1
        assert not errs, errs
    finally:
        ctx.close()


def test_fly_here_ends_a_satnav_follow_instead_of_being_steered_away_on_arrival(served, browser):
    ctx, pg, errs = _open(browser, served, 1366, 768, False)
    try:
        r = pg.evaluate('''(async () => {
          PILOT._timeScale = 4;
          PILOT.steer(() => ({ hdg: 200, speed: 300, agl: 400 }));      // what SatNav follow (pilot-nav.js) hands the core
          await new Promise(r => setTimeout(r, 400));
          const c = PILOT.camLL();
          await PILOT.goto.go({ lat: c.lat + 0.03, lon: c.lon, label: 'Picked on map', provider: 'overview map pick' });
          const a = PILOT.camLL(); await new Promise(r => setTimeout(r, 1500)); const b = PILOT.camLL();
          return { drift: PILOT.dist(a.lat, a.lon, b.lat, b.lon), dh: Math.abs(((b.hdg - a.hdg + 540) % 360) - 180) }; })()''')
        assert r['drift'] < 5 and r['dh'] < 1, ('the follow steered the camera away after Fly here', r)
        assert any(e['d'] and e['d'].get('reason') == 'flyTo' for e in _ev(pg, 'steer:cancel')), _ev(pg, 'steer:cancel')
        assert not errs, errs
    finally:
        ctx.close()


@pytest.mark.parametrize('w,h,touch', [(390, 844, True), (1366, 768, False)], ids=['390x844-touch', '1366x768-mouse'])
def test_pick_on_map_fly_here_after_the_sheet_closes(served, browser, w, h, touch):
    ctx, pg, errs = _open(browser, served, w, h, touch)
    try:
        pg.evaluate('PILOT._timeScale = 4')
        _tap(pg, touch, *_centre(pg, '#p-cat-go')); pg.wait_for_timeout(250)
        _tap(pg, touch, *_centre(pg, '#p-sheet [data-p-panel="goto"]')); pg.wait_for_timeout(250)
        _tap(pg, touch, *_centre(pg, '.p-goto-mapbtn')); pg.wait_for_timeout(250)
        assert pg.evaluate('PILOT.openPanelName()') is None, 'the sheet must close before the picker'
        assert pg.evaluate("!document.querySelector('.p-goto-ov').hidden")
        _tap(pg, touch, w / 2 + 60, h * 0.4); pg.wait_for_timeout(150)
        txt = pg.evaluate("document.querySelector('.p-goto-ovtxt').textContent")
        sel = [float(v) for v in txt.split(' · ')[0].split(',')]
        _tap(pg, touch, *_centre(pg, '.p-goto-ovfly')); pg.wait_for_timeout(150)
        st = pg.evaluate('''(() => { const a = document.activeElement; return { ov: !document.querySelector('.p-goto-ov').hidden,
            focus: !!a && a !== document.body && !!a.offsetParent }; })()''')
        assert not st['ov'], 'overview stayed open'
        assert st['focus'], 'focus lost to the page after the picker closed'
        pg.wait_for_function('!PILOT.debug().flight', timeout=30000)
        flies = _ev(pg, 'flyTo')
        assert len(flies) == 1 and abs(flies[0]['lat'] - sel[0]) < 1e-4 and abs(flies[0]['lon'] - sel[1]) < 1e-4, (flies, sel)
        assert len(_ev(pg, 'tap')) == 0, 'the picker tap reached the 3D view'
        assert not errs, errs
    finally:
        ctx.close()
