"""Browser test for Drone View's half of the join with GridAtlas (pilot-fuse.js; lane A5: the hand-off part of WP22,
package 1 of the design S1). One browser, 390x844, touch, reduced motion. The arithmetic is in test_pilot_fuse.py and
needs no browser; this file proves only what arithmetic and the headless harness cannot: layout, real taps, a real
navigation and the browser's Back.

test_way_out_row_card_link_and_back
- At rest nothing of this module is on screen, and the address bar is untouched.
- GO shows one row, "Open this place in GridAtlas (2D map)", at least 44 px tall; its address names the place the
  camera is looking at (the #at= target) and the zoom the arithmetic gives.
- A tap on the ground, then Fly here, raises the place card; the link "Open in GridAtlas (2D map)" sits beside the
  card's Fly here and carries the card's coordinates and nothing of its title.
- Tapping the row leaves for the GridAtlas address in the same tab, and the browser's Back returns to Drone View.

test_lands_by_a_gridatlas_form_link_and_back_returns_to_the_map   (needs B04's reader in pilot.js: train 4)
- From a map page, a GridAtlas-form link for REPD 6502 (as Pipeline News writes its MAP links) opens Drone View in a
  hover, with no flight, the site within 24 px of the crosshair, no sheet open and no route drawn (S1's test).
- The way out then names the same place within 1 m, the same zoom and the same REPD reference (the round trip).
- One press of the browser's Back is on the map page again, at the address it was left at.

Builds pilot/ with inject.py into a temp site served on 127.0.0.1; every other host is aborted, except the GridAtlas
address itself, which gets a stand-in page: this machine cannot reach the live site, so nothing here measures it.
Run: /tmp/vk/build/bin/brun.sh A5 python3 -m pytest -q -x -p no:cacheprovider tools/explore/theme/test_pilot_fuse_page.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, json, math, os, shutil, socketserver, tempfile, threading
from pathlib import Path
from urllib.parse import urlsplit, parse_qsl

import pytest

HERE = Path(__file__).resolve().parent
SHOTS = Path(os.environ.get('PILOT_SHOTS', '/tmp/vk/build/A5/shots'))
GA = 'https://gridatlas.globalgrid2050.com/'
TM = (53.57554, -1.08943)       # Thorpe Marsh Substation, OpenStreetMap via GridAtlas atlas-v9, to 5 decimals
CLEVE_HILL = (51.338767, 0.913885)   # REPD 6502, Cleve Hill Solar Project: gridatlas data/repd_browser_registry_202611132345.json
REPD_QUERY = 'repd_ref=6502&latitude=51.338767&longitude=0.913885&zoom=13&technology=solar&project=Cleve%20Hill%20Solar%20Project'
W, H = 390, 844
HAS_READER = 'function handoffParam' in (HERE / 'pilot.js').read_text()


def _chromium():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return None
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return ''


CH = _chromium()
pytestmark = pytest.mark.skipif(CH is None or not (HERE / 'pilot-fuse.js').is_file(), reason='Playwright or pilot-fuse.js unavailable')


@pytest.fixture(scope='module')
def served():
    spec = importlib.util.spec_from_file_location('inject_fuse', HERE / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    tmp = Path(tempfile.mkdtemp(prefix='pilot-fuse-test-'))
    vers = inj.copy_assets(tmp)
    inj.sync_pilot(tmp, vers)
    (tmp / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    (tmp / 'favicon.ico').write_bytes(b'')
    (tmp / 'theme' / 'play-index.json').write_text('{}')
    (tmp / 'fx').mkdir()
    (tmp / 'fx' / 'grid_substations.geojson').write_text(json.dumps({'type': 'FeatureCollection', 'features': []}))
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


def _shot(pg, name):
    SHOTS.mkdir(parents=True, exist_ok=True)
    pg.screenshot(path=str(SHOTS / f'{name}.png'))


def _measured(name, value):
    """What the browser measured, kept beside the screenshots for the lane's READY file."""
    SHOTS.mkdir(parents=True, exist_ok=True)
    f = SHOTS / 'measured.json'
    d = json.loads(f.read_text()) if f.is_file() else {}
    d[name] = value
    f.write_text(json.dumps(d, indent=1, sort_keys=True))


def _params(href):
    u = urlsplit(href)
    return f'{u.scheme}://{u.netloc}{u.path}', dict(parse_qsl(u.query)), [k for k, _ in parse_qsl(u.query)], u.fragment


def _expected_zoom(range_m, lat):
    across = range_m * W / (0.62 * max(W, H))
    return math.log2(393 * 2 * math.pi * 6378137 * math.cos(math.radians(lat)) / (512 * across))


def _metres(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    s = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6378137 * math.asin(math.sqrt(s))


def _page(browser, map_page=None):
    """A phone page. Local files pass; a GridAtlas document address gets a stand-in page; everything else is aborted."""
    ctx = browser.new_context(viewport={'width': W, 'height': H}, has_touch=True, is_mobile=True, device_scale_factor=1, reduced_motion='reduce')
    pg = ctx.new_page(); errs = []; left_for = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))

    def router(route):
        u = route.request.url
        if u.startswith('http://127.0.0.1'):
            return route.continue_()
        if u.startswith(GA) and route.request.resource_type == 'document':
            left_for.append(u)
            return route.fulfill(status=200, content_type='text/html', body=map_page or '<!doctype html><title>GridAtlas stand-in</title><p>stand-in for GridAtlas</p>')
        return route.abort()
    pg.route('**/*', router)
    return ctx, pg, errs, left_for


FRAMES = "(n) => new Promise(r => { const s = () => (--n > 0 ? requestAnimationFrame(s) : r(true)); requestAnimationFrame(s); })"
STILL = """(sel) => new Promise(r => { let last = '', same = 0, n = 0;
  const s = () => { const e = document.querySelector(sel), b = e ? e.getBoundingClientRect() : null;
    const k = b ? [b.top, b.left, b.width, b.height].map(Math.round).join() : 'none';
    same = k === last ? same + 1 : 0; last = k; if (same >= 3 || ++n > 240) r(same >= 3); else requestAnimationFrame(s); };
  requestAnimationFrame(s); })"""
HOVER = "() => window.PILOT && PILOT.camLL && PILOT.camLL().speed === 0 && !PILOT.debug().flight"


def _frames(pg, n=2):
    """Wait until the page has drawn n more frames (a condition on its own frame loop, not a time)."""
    return pg.evaluate(FRAMES, n)


def _still(pg, sel):
    """Wait until an element's box has stopped moving (the same for three frames running): a sheet or card has finished opening or scrolling."""
    return pg.evaluate(STILL, sel)


def _until(pg, js, timeout_ms=5000, arg=None):
    """Wait on a page condition, at most timeout_ms; a timeout is not raised: the assertion after it says what was found."""
    try:
        pg.wait_for_function(js, arg=arg, timeout=timeout_ms, polling=50)
        return True
    except Exception:
        return False


BOX = "(e) => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return { w: r.width, h: r.height, top: r.top, bottom: r.bottom, left: r.left, right: r.right, shown: r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' }; }"


def test_way_out_row_card_link_and_back(browser, served):
    ctx, pg, errs, left_for = _page(browser)
    start = f'{served}/pilot/index.html?ga=/fx/#at={TM[0]:.5f},{TM[1]:.5f},230'
    pg.goto(start, wait_until='load')
    pg.wait_for_function('window.PILOT && PILOT.handoff && PILOT.sheet && document.getElementById("p-cat-go") && document.body.classList.contains("ready")')
    pg.wait_for_function(f'Math.abs(PILOT.camLL().lat - {TM[0]}) < 0.02 && Math.abs(PILOT.camLL().alt - 230) < 5')
    _until(pg, HOVER, 10000); _frames(pg, 3)   # arrived and hovering

    # ---- at rest: nothing of this module on screen; the address bar is as the page wrote it
    rest = pg.evaluate("() => Array.from(document.querySelectorAll('[data-p-fuse]')).map(" + BOX + ")")
    assert all(not b['shown'] for b in rest), rest
    assert pg.evaluate("!!PILOT.fuse") == HAS_READER              # the writer's switch only where the core reads the address
    assert pg.evaluate("location.search") == '?ga=/fx/'
    assert pg.evaluate("document.querySelectorAll('#p-sheet-dock .p-sheet-cat').length") == 5
    cam = pg.evaluate("PILOT.camLL()")
    aim = pg.evaluate("PILOT.handoff.aim()")
    # The place at the crosshair is the place the camera was sent to. It is named by that flight's target when this
    # module was in the page before the first arrival, and by where the nose ray meets the ground otherwise (in a
    # browser a page's scripts can arrive after its first flight). Either way it is the same place within a metre.
    assert aim['by'] in ('target', 'crosshair') and _metres((aim['lat'], aim['lon']), TM) < 1.0, aim
    assert abs(aim['rangeM'] - math.hypot(cam['agl'], 800)) < 5, (aim, cam)
    _measured('place_at_rest', {'by': aim['by'], 'metres_from_the_target': _metres((aim['lat'], aim['lon']), TM), 'range_m': aim['rangeM']})

    # ---- GO: one row, 44 px, in the sheet, naming the place the camera looks at
    pg.locator('#p-cat-go').tap()
    _until(pg, "() => !!document.querySelector('#p-sheet [data-p-fuse=go]')", 5000); _still(pg, '#p-sheet')   # the sheet is open and still
    row = pg.locator('#p-sheet [data-p-fuse="go"]')
    assert row.count() == 1
    first = row.evaluate(BOX)
    sheet = pg.locator('#p-sheet').evaluate(BOX)
    in_sheet = lambda b: b['top'] >= sheet['top'] - 1 and b['bottom'] <= sheet['bottom'] + 1 and b['left'] >= sheet['left'] - 1 and b['right'] <= sheet['right'] + 1
    row.scroll_into_view_if_needed(); _still(pg, '#p-sheet [data-p-fuse="go"]')
    box = row.evaluate(BOX)
    _measured('go_row', {'box': box, 'sheet': sheet, 'seen_without_scrolling': in_sheet(first)})
    assert box['shown'] and box['h'] >= 44 and in_sheet(box), (box, sheet)
    assert sheet['top'] >= 0 and sheet['bottom'] <= H and box['top'] >= 0 and box['bottom'] <= H, (box, sheet)
    assert row.inner_text().split('\n')[0].strip() == 'Open this place in GridAtlas (2D map)'
    assert 'The 2D map of the place at your crosshair' in row.inner_text()
    assert row.evaluate("e => e.tagName + '|' + (e.getAttribute('target') || '') + '|' + getComputedStyle(e).textDecorationLine") == 'A||none'
    href = row.get_attribute('href')
    base, q, order, frag = _params(href)
    assert base == GA and frag == '' and order == ['latitude', 'longitude', 'zoom', 'project', 'source_app'] and q['source_app'] == 'pilot', href
    assert q['latitude'] == f'{TM[0]:.5f}' and q['longitude'] == f'{TM[1]:.5f}' and q['project'] == 'Place from Drone View'
    assert abs(float(q['zoom']) - _expected_zoom(aim['rangeM'], TM[0])) < 0.011, (q['zoom'], aim)
    assert href == pg.evaluate("PILOT.handoff.gridatlasURL()")
    _shot(pg, 'go-row-390')

    # ---- the place card: tap the ground, Fly here on the chip, then the card with the link beside its own Fly here
    pg.locator('#p-cat-go').tap()          # close the sheet
    _until(pg, "() => !(PILOT.openPanelName && PILOT.openPanelName())", 5000); _still(pg, '#p-sheet')
    assert pg.evaluate("PILOT.openPanelName && PILOT.openPanelName()") in (None, '')
    pg.touchscreen.tap(W // 2, int(H * 0.62))
    pg.wait_for_selector('.p-goto-chip .p-goto-fly', state='visible', timeout=10000)
    chip = pg.locator('.p-goto-chip .p-goto-fly')
    assert chip.count() == 1, 'the tap chip did not appear'
    chip.tap()
    pg.wait_for_selector('#card [data-p-fuse="card"]', state='visible', timeout=10000); _still(pg, '#card')
    link = pg.locator('#card [data-p-fuse="card"]')
    assert link.count() == 1
    lb = link.evaluate(BOX)
    card = pg.locator('#card').evaluate(BOX)
    in_card = lambda b: b['top'] >= card['top'] - 1 and b['bottom'] <= card['bottom'] + 1
    seen_first = in_card(lb)                                         # the card scrolls on a phone: is the link on its first screen?
    link.scroll_into_view_if_needed(); _still(pg, '#card [data-p-fuse="card"]')
    lb = link.evaluate(BOX)
    assert lb['shown'] and lb['h'] >= 44 and lb['w'] >= 44 and lb['left'] >= 0 and lb['right'] <= W and in_card(lb), (lb, card)
    assert link.inner_text().strip() == 'Open in GridAtlas (2D map)'
    assert pg.evaluate("() => Array.from(document.querySelectorAll('#c-x > *')).slice(-2).map(e => e.tagName + ':' + e.textContent.trim())") == ['BUTTON:Fly here', 'A:Open in GridAtlas (2D map)']
    fly = pg.locator('#c-x > button.pbtn').last.evaluate(BOX)
    _measured('card_link', {'box': lb, 'fly_here': fly, 'card': card, 'seen_without_scrolling': seen_first})
    assert abs(lb['top'] - fly['top']) < 2 or lb['top'] >= fly['bottom'] - 1, (lb, fly)       # beside Fly here, or on the next line: never over it
    printed = pg.evaluate("document.getElementById('c-ll').textContent").split(',')
    _, cq, corder, _ = _params(link.get_attribute('href'))
    assert corder == ['latitude', 'longitude', 'zoom', 'project', 'source_app']
    assert cq['latitude'] == printed[0].strip() and cq['longitude'] == printed[1].strip()      # the card's own coordinates
    assert pg.evaluate("document.querySelector('#card .cap').textContent") == 'GO TO'
    _shot(pg, 'card-link-390')

    # ---- nothing of a card's title reaches the address; a card with no place, and the tour's own card, get no link
    private = '12 Example Road, SW1A 1AA (my house)'
    pg.evaluate("(t) => { PILOT.card({ cap: 'GO TO', title: t, lat: 51.5, lon: -0.12, html: '<p>Location only</p>' }); }", private)
    _frames(pg, 2)   # pilot-fuse.js dresses the card from a MutationObserver: within the same task as the card
    link = pg.locator('#card [data-p-fuse="card"]')
    assert link.count() == 1
    link.dispatch_event('pointerdown')
    h2 = link.get_attribute('href')
    assert 'latitude=51.50000&longitude=-0.12000' in h2 and not any(w in h2 for w in ('Example', 'SW1A', 'house', 'Road'))
    pg.evaluate("() => { PILOT.card({ cap: 'MARKET', title: 'GB system sell price', html: '<p>no place</p>' }); }"); _frames(pg, 2)
    assert pg.locator('#card [data-p-fuse="card"]').count() == 0
    pg.evaluate("() => { PILOT.card({ cap: 'GO TO', title: 'x', lat: 51.5, lon: -0.12 }); PILOT.card(null); }"); _frames(pg, 2)
    assert pg.locator('#card [data-p-fuse="card"]').count() == 0 and pg.evaluate("PILOT.cardMode()") == 'place'
    if pg.evaluate("!document.body.classList.contains('p-card-off')"):       # the card closes by its own cross, as a visitor closes it
        pg.locator('#c-close').tap(); _until(pg, "() => document.body.classList.contains('p-card-off')", 5000)
    assert pg.evaluate("document.body.classList.contains('p-card-off')")

    # ---- the way out and the way home: tap the row, land on the GridAtlas address, Back returns to Drone View
    pg.evaluate(f"PILOT.flyTo({TM[0]}, {TM[1]}, {{ alt: 1250, instant: true, source: 'test' }})")
    _until(pg, "() => Math.abs(PILOT.camLL().agl - 1250) < 5", 5000); _frames(pg, 2)
    pg.locator('#p-cat-go').tap()
    _until(pg, "() => !!document.querySelector('#p-sheet [data-p-fuse=go]')", 5000); _still(pg, '#p-sheet')
    row = pg.locator('#p-sheet [data-p-fuse="go"]')
    want = pg.evaluate("PILOT.handoff.gridatlasURL()")
    high = pg.evaluate("PILOT.camLL()")
    rng = math.hypot(high['agl'], _metres((high['lat'], high['lon']), TM))                 # straight line from the camera to the place
    assert abs(high['agl'] - 1250) < 5 and 1250 < rng < 1600, (high, rng)
    assert abs(float(_params(want)[1]['zoom']) - _expected_zoom(rng, TM[0])) < 0.011, (want, rng)
    row.tap()
    pg.wait_for_url(GA + '?**', timeout=15000)
    assert pg.url == want and left_for == [want], (pg.url, want, left_for)
    assert pg.title() == 'GridAtlas stand-in'
    pg.go_back(wait_until='load')
    pg.wait_for_function('window.PILOT && PILOT.handoff && document.body.classList.contains("ready")', timeout=20000)
    _until(pg, HOVER, 10000); _frames(pg, 3)   # back, arrived and hovering
    back = pg.evaluate("PILOT.camLL()")
    assert _metres((back['lat'], back['lon']), TM) < 2000, back      # Drone View again, at the same place
    assert not errs, errs
    ctx.close()


@pytest.mark.skipif(not HAS_READER, reason="needs B04's reader in pilot.js (train 4): without it Drone View reads latitude and longitude as a route destination")
def test_lands_by_a_gridatlas_form_link_and_back_returns_to_the_map(browser, served):
    link = f'{served}/pilot/index.html?ga=/fx/&{REPD_QUERY}'
    map_url = GA + 'atlas/?' + REPD_QUERY
    map_page = ('<!doctype html><title>GridAtlas stand-in</title><p>the map, on a project card</p>'
                f'<a id="go" href="{link}" style="display:block;min-height:44px">Open in Drone View (3D)</a>')
    ctx, pg, errs, left_for = _page(browser, map_page)
    pg.goto(map_url, wait_until='load')
    entries = pg.evaluate('history.length')
    pg.locator('#go').tap()
    pg.wait_for_function('window.PILOT && PILOT.handoff && PILOT.handoff.landed() && document.body.classList.contains("ready")', timeout=30000)
    # a probe layer reads where the linked point is on the screen, from the core's own projection, every frame
    pg.evaluate("([la, lo]) => { PILOT.addLayer({ id: 't-fuse-probe', title: 'probe', order: 999, visible: true, draw: function (g, v) { var p = v.project(la, lo, null); window.__site = p ? { x: p.x, y: p.y, w: v.w, h: v.h } : null; } }); }", list(CLEVE_HILL))
    pg.wait_for_function('window.__site !== undefined'); pg.wait_for_timeout(1200)   # fixed-wait: 1.2 s after the landing no flight has started: the hover holds (the check below)
    site, cam, dbg = pg.evaluate('window.__site'), pg.evaluate('PILOT.camLL()'), pg.evaluate('PILOT.debug()')
    assert pg.evaluate('!!(PILOT.fuse && PILOT.fuse.flyOpts)')
    assert cam['speed'] == 0 and dbg['flight'] is None                                    # a hover, and no flight on the way
    assert site and abs(site['w'] / site['h'] - W / H) < 0.01, site
    off = math.hypot(site['x'] - site['w'] / 2, site['y'] - site['h'] / 2) * W / site['w']   # in CSS px, whatever the canvas scale
    _measured('landed_repd_6502', {'site': site, 'offset_css_px': off, 'cam': cam})
    assert off <= 24, (site, off)                                                         # S1's test: within 24 px of the crosshair
    assert pg.evaluate("PILOT.openPanelName && PILOT.openPanelName()") in (None, '')      # no sheet: it is not read as a route
    assert pg.evaluate("PILOT.handoff.landed()") == {'lat': CLEVE_HILL[0], 'lon': CLEVE_HILL[1], 'repd': '6502'}
    want = 2 * math.pi * 6378137 * math.cos(math.radians(CLEVE_HILL[0])) / (512 * 2 ** 13) * 0.62 * H
    aim = pg.evaluate('PILOT.handoff.aim()')
    assert aim['by'] == 'target' and abs(aim['rangeM'] / want - 1) < 0.01, (aim, want)    # from where the map's ground fills the screen
    _shot(pg, 'landed-repd-6502-390')
    # the round trip: the way out names the same place, zoom and reference
    out = pg.evaluate('PILOT.handoff.gridatlasURL()')
    base, q, order, _ = _params(out)
    assert base == GA and order == ['latitude', 'longitude', 'zoom', 'repd_ref', 'source_app'] and q['repd_ref'] == '6502' and q['source_app'] == 'pilot'
    assert _metres((float(q['latitude']), float(q['longitude'])), CLEVE_HILL) < 1.0
    assert abs(float(q['zoom']) + math.log2(W / 393) - 13) < 0.02
    assert pg.evaluate('history.length') == entries + 1                                   # one entry for this page, none added by it
    # one press of Back is the map again, at the address it was left at
    pg.go_back()
    pg.wait_for_url(map_url, timeout=15000)
    assert pg.url == map_url and pg.title() == 'GridAtlas stand-in', pg.url
    _measured('back_to_the_map', {'url': pg.url, 'history_entries': pg.evaluate('history.length')})
    assert not errs, errs
    ctx.close()
