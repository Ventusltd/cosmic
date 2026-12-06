"""Browser tests for the exits (B03): theme/pilot-back.js, the core dismiss-tap rule in pilot.js, and the GO / SUBS
fixes in pilot-sheet.js. Review R2 items 2 and 3, flight test F02 items 1-3.

- The phone's Back closes a sub-panel to its category home, then the sheet, then flies back one position at a time,
  then leaves the page; the URL stays on the page while it does, and the history never grows by more than one entry.
- GO shows "Back to start" and "Back to previous position" once you have flown somewhere.
- A tap that closes the sheet does not also raise Fly here or pick, and a quick second tap does not fly.
- GO's place search failing (postcodes.io and Nominatim answer 503) falls through to substation names in the graph.
- After a SUBS search the first result's Fly there is fully inside the sheet, above the category row, and on top.

Builds pilot/ with inject.py into a temp site served on 127.0.0.1; every other host is answered 503 or aborted.
Run: /tmp/vk/build/bin/brun.sh B03 python3 -m pytest -q tools/explore/theme/test_pilot_back.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, json, os, shutil, socketserver, tempfile, threading
from pathlib import Path
from urllib.parse import urlparse

import pytest

HERE = Path(__file__).resolve().parent
SHOTS = Path(os.environ.get('PILOT_SHOTS', '/tmp/vk/build/B03/shots'))


def _chromium():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return None
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return ''


CH = _chromium()
pytestmark = pytest.mark.skipif(CH is None or not (HERE / 'pilot-back.js').is_file(), reason='Playwright or pilot-back.js unavailable')


def feat(name, voltage, lat, lon):
    return {'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [lon, lat]},
            'properties': {k: v for k, v in (('name', name), ('voltage', voltage)) if v is not None}}


# Synthetic fixture (test only) plus the two real Sellindge points of the graph, so a name search has rows to show.
SUBS = {'type': 'FeatureCollection', 'features': [
    feat('Sellindge Substation', '400000;132000', 51.10571, 0.97221),
    feat('Sellindge Converter Station', '400000', 51.10662, 0.97618),
] + [feat('Fixture Sellindge Feeder %d' % i, '33000', 51.0 + i * 0.01, 0.9) for i in range(6)]}
START = 'http://127.0.0.1'


@pytest.fixture(scope='module')
def served():
    spec = importlib.util.spec_from_file_location('inject_back', HERE / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    tmp = Path(tempfile.mkdtemp(prefix='pilot-back-test-'))
    vers = inj.copy_assets(tmp)
    inj.sync_pilot(tmp, vers)
    (tmp / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    (tmp / 'favicon.ico').write_bytes(b'')
    (tmp / 'theme' / 'play-index.json').write_text('{}')
    (tmp / 'fx').mkdir()
    (tmp / 'fx' / 'grid_substations.geojson').write_text(json.dumps(SUBS))
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp))
    handler.log_message = lambda *a, **k: None
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{srv.server_address[1]}'
    srv.shutdown(); shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(**({'executable_path': CH} if CH else {}))
        yield b
        b.close()


def _open(browser, base, w=390, h=844):
    """Hub page first, then Drone View, so a Back that leaves has somewhere to go."""
    ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=w < 900, is_mobile=w < 900, reduced_motion='reduce')
    pg = ctx.new_page(); errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))

    def router(route):
        u = route.request.url
        if u.startswith(START):
            return route.continue_()
        if urlparse(u).hostname in ('api.postcodes.io', 'nominatim.openstreetmap.org'):
            return route.fulfill(status=503, headers={'access-control-allow-origin': '*'}, body='unavailable')
        return route.abort()
    pg.route('**/*', router)
    pg.goto(base + '/index.html', wait_until='load')
    pg.goto(base + '/pilot/index.html?ga=/fx/', wait_until='load')
    pg.wait_for_function('window.PILOT && PILOT.sheet && PILOT.posHistory && document.getElementById("p-cat-go")')
    pg.wait_for_timeout(500)
    return ctx, pg, errs


def _shot(pg, name):
    SHOTS.mkdir(parents=True, exist_ok=True)
    pg.screenshot(path=str(SHOTS / f'{name}.png'))


def _ll(pg):
    return pg.evaluate('(() => { const c = PILOT.camLL(); return [c.lat, c.lon]; })()')


def _m(a, b):
    return pg_dist(a, b)


def pg_dist(a, b):
    import math
    R = 6378137.0
    p1, p2 = math.radians(a[0]), math.radians(b[0]); dp = p2 - p1; dl = math.radians(b[1] - a[1])
    x = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(x))


def _fly(pg, lat, lon):
    pg.evaluate(f'PILOT.flyTo({lat}, {lon}, {{ source: "goto", label: "test" }}).catch(() => {{}}); 0')
    pg.wait_for_timeout(300)


def _panel(pg):
    return pg.evaluate('PILOT.openPanelName()')


# ---------------------------------------------------------------- phone Back: panels first

def test_back_steps_out_of_panels_and_never_leaves_while_open(served, browser):
    ctx, pg, errs = _open(browser, served)
    ll0, h0 = _ll(pg), pg.evaluate('history.length')
    pg.locator('#p-cat-go').tap(); pg.wait_for_timeout(250)
    pg.locator('#p-sheet [data-p-panel="goto"]').tap(); pg.wait_for_timeout(250)
    assert _panel(pg) == 'goto'
    pg.go_back(); pg.wait_for_timeout(400)
    assert '/pilot/' in pg.url, pg.url
    assert _panel(pg) == 'menu', 'first Back shows the GO home view'
    pg.go_back(); pg.wait_for_timeout(400)
    assert '/pilot/' in pg.url, pg.url
    assert _panel(pg) is None, 'second Back closes the sheet'
    assert pg_dist(_ll(pg), ll0) < 5, 'camera unchanged'
    assert pg.evaluate('history.length') <= h0 + 1
    # with nothing open and nowhere flown, Back leaves as it does today
    pg.go_back(); pg.wait_for_timeout(600)
    assert pg.url.endswith('/index.html') and '/pilot/' not in pg.url, pg.url
    assert not errs, errs
    ctx.close()


def test_open_close_five_times_adds_at_most_one_entry(served, browser):
    ctx, pg, errs = _open(browser, served)
    h0 = pg.evaluate('history.length')
    for _ in range(5):
        pg.locator('#p-cat-go').tap(); pg.wait_for_timeout(200)
        pg.locator('#p-sheet button[aria-label="Close panel"]').tap(); pg.wait_for_timeout(250)
        assert _panel(pg) is None
    assert pg.evaluate('history.length') <= h0 + 1
    # a hash update while the sheet is open (a flight) does not break the next Back
    pg.locator('#p-cat-go').tap(); pg.wait_for_timeout(200)
    pg.evaluate('PILOT.hash("test", "1"); 0')
    pg.go_back(); pg.wait_for_timeout(400)
    assert '/pilot/' in pg.url and _panel(pg) is None
    assert not errs, errs
    ctx.close()


# ---------------------------------------------------------------- position history: GO rows and phone Back

def test_go_back_to_start_row(served, browser):
    ctx, pg, errs = _open(browser, served)
    start = _ll(pg)
    pg.keyboard.press('Shift')
    pg.locator('#p-cat-go').tap(); pg.wait_for_timeout(200)
    assert pg.locator('[data-p-back="start"]').is_hidden(), 'nothing to go back to yet'
    pg.locator('#p-sheet button[aria-label="Close panel"]').tap(); pg.wait_for_timeout(200)
    _fly(pg, 51.1057, 0.9722)            # Sellindge, ~88 km
    _fly(pg, 51.20, 0.60)
    assert pg_dist(_ll(pg), start) > 50000
    pg.locator('#p-cat-go').tap(); pg.wait_for_timeout(300)
    _shot(pg, 'go-back-rows')
    sb, pb = pg.locator('[data-p-back="start"]'), pg.locator('[data-p-back="prev"]')
    assert sb.is_visible() and pb.is_visible()
    assert 'km' in sb.inner_text() and 'km' in pb.inner_text(), (sb.inner_text(), pb.inner_text())
    box = sb.bounding_box(); assert box['height'] >= 43.5
    sb.tap(); pg.wait_for_timeout(500)
    assert _panel(pg) is None
    assert pg_dist(_ll(pg), start) < 30, (_ll(pg), start)
    assert not errs, errs
    ctx.close()


def test_phone_back_steps_through_positions_then_leaves(served, browser):
    ctx, pg, errs = _open(browser, served)
    start = _ll(pg)
    pg.keyboard.press('Shift')
    _fly(pg, 51.1057, 0.9722); a = _ll(pg)
    _fly(pg, 51.30, 0.20)
    pg.locator('#p-cat-go').tap(); pg.wait_for_timeout(200)     # a panel first: Back closes it before any flight
    pg.go_back(); pg.wait_for_timeout(400)
    assert _panel(pg) is None and '/pilot/' in pg.url
    assert pg_dist(_ll(pg), (51.30, 0.20)) < 2000, 'closing the sheet did not move the camera'
    pg.go_back(); pg.wait_for_timeout(600)
    assert '/pilot/' in pg.url and pg_dist(_ll(pg), a) < 30, ('back one position', _ll(pg), a)
    pg.go_back(); pg.wait_for_timeout(600)
    assert '/pilot/' in pg.url and pg_dist(_ll(pg), start) < 30, ('back to start', _ll(pg), start)
    pg.go_back(); pg.wait_for_timeout(800)
    assert '/pilot/' not in pg.url, 'nothing left: Back leaves the page'
    assert not errs, errs
    ctx.close()


def test_explore_code_link_leaves_in_one_tap(served, browser):
    ctx, pg, errs = _open(browser, served)
    pg.keyboard.press('Shift')
    _fly(pg, 51.1057, 0.9722)
    assert pg.evaluate('PILOT.posHistory._state().pushed')
    pg.locator('#b-back').tap(); pg.wait_for_timeout(800)
    assert '/pilot/' not in pg.url, pg.url
    ctx.close()


# ---------------------------------------------------------------- the dismissing tap (R2 item 3)

def test_dismiss_tap_only_dismisses(served, browser):
    ctx, pg, errs = _open(browser, served)
    pg.evaluate('window.__taps = 0; PILOT.on("tap", () => window.__taps++); PILOT.on("depart", () => window.__dep = (window.__dep || 0) + 1); 0')
    card0 = pg.evaluate('document.getElementById("card").innerText')
    pg.locator('#p-cat-go').tap(); pg.wait_for_timeout(250)
    pg.touchscreen.tap(195, 200); pg.wait_for_timeout(500)
    r = pg.evaluate('({ panel: PILOT.openPanelName(), taps: window.__taps, chip: !!document.querySelector(".p-goto-chip"), card: document.getElementById("card").innerText, mark: !!(PILOT.layer && PILOT.layer("goto-mark")) })')
    assert r['panel'] is None and r['taps'] == 0 and not r['chip'] and not r['mark'] and r['card'] == card0, r
    # double tap to dismiss: no flight
    ll0 = _ll(pg)
    pg.locator('#p-cat-go').tap(); pg.wait_for_timeout(250)
    pg.touchscreen.tap(195, 200); pg.wait_for_timeout(120); pg.touchscreen.tap(195, 200); pg.wait_for_timeout(700)
    r = pg.evaluate('({ panel: PILOT.openPanelName(), taps: window.__taps, dep: window.__dep || 0 })')
    assert r['panel'] is None and r['taps'] == 0 and r['dep'] == 0, r
    assert pg_dist(_ll(pg), ll0) < 5
    # with nothing open, a tap still reaches the map
    pg.wait_for_timeout(600)
    pg.touchscreen.tap(195, 300); pg.wait_for_timeout(400)
    assert pg.evaluate('window.__taps') == 1
    assert not errs, errs
    ctx.close()


# ---------------------------------------------------------------- GO falls through to substation names (F02 item 2)

def test_go_search_falls_through_to_substation_names(served, browser):
    ctx, pg, errs = _open(browser, served)
    pg.locator('#p-cat-go').tap(); pg.wait_for_timeout(200)
    pg.locator('#p-sheet-q').fill('Sellindge')
    pg.locator('#p-sheet-q').press('Enter')
    pg.wait_for_selector('[data-p-sheet-graph]', timeout=15000)
    _shot(pg, 'go-fallthrough')
    st = pg.locator('.p-goto-status').inner_text()
    assert 'unavailable' in st and 'Substations named' in st, st
    rows = pg.locator('[data-p-sheet-graph]')
    assert rows.count() >= 1 and 'Sellindge' in rows.first.inner_text()
    rows.first.tap(); pg.wait_for_timeout(600)
    assert _panel(pg) is None
    assert pg_dist(_ll(pg), (51.106, 0.974)) < 1500, _ll(pg)
    assert 'Sellindge' in pg.locator('#c-name').inner_text()
    assert not errs, errs
    ctx.close()


# ---------------------------------------------------------------- Fly there clear of the dock (F02 item 3)

def test_subs_result_fly_there_is_visible_above_the_dock(served, browser):
    ctx, pg, errs = _open(browser, served)
    pg.locator('#p-cat-go').tap(); pg.wait_for_timeout(200)
    pg.locator('#p-sheet-q').fill('Sellindge')
    pg.locator('#p-sheet [data-p-sheet-subs]').tap()
    pg.wait_for_selector('.p-subfind-fly', timeout=15000); pg.wait_for_timeout(400)
    _shot(pg, 'subs-fly-there')
    r = pg.evaluate('''(() => { const b = document.querySelector('.p-subfind-fly'), s = document.getElementById('p-sheet'), d = document.getElementById('p-sheet-dock');
      const rb = b.getBoundingClientRect(), rs = s.getBoundingClientRect(), rd = d.getBoundingClientRect();
      const t = document.elementFromPoint(rb.left + rb.width / 2, rb.top + rb.height / 2);
      return { b: [rb.top, rb.bottom], s: [rs.top, rs.bottom], dock: rd.top, onTop: !!t && (t === b || b.contains(t)) }; })()''')
    assert r['b'][1] <= r['s'][1] and r['b'][1] <= r['dock'] and r['onTop'], r
    pg.locator('.p-subfind-fly').first.tap(); pg.wait_for_timeout(500)
    assert pg_dist(_ll(pg), (51.106, 0.974)) < 1500
    assert not errs, errs
    ctx.close()
