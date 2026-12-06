"""Tests for the Drone View 3D grid lines module, theme/pilot-lines3d.js (Grid Highway lane LINES3D, CATENARY-58).

Static checks (module shell, honesty wording, pilot-grid.js hooks, inject order) and Playwright checks at 390x844
and 1366x768. The grid lines and substations are a SYNTHETIC TEST FIXTURE (made-up names and coordinates round
Cambridge, not real data) served through the grid layer's ?ga= localhost override; every external host is aborted.

Covers: conductor height and catenary sag by class (the projected altitudes stay between attachment height and
attachment minus sag), cables only from explicit tags and drawn at ground level, unknown placement drawn raised and
labelled "not recorded", depth bands, the per-frame point budget on a phone (no sag when over budget, never nothing),
sag skipped where it would be under 1 px, beacon heights by class and the beacon cap, the off switch, and a frame
cost bound. Screenshots: $LINES3D_SHOTS (default /tmp/vk/hwy/LINES3D/shots).
Run: python3 -m pytest -q tools/explore/theme/test_pilot_lines3d.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, json, os, re, shutil, socketserver, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
JS = HERE / 'pilot-lines3d.js'
GRID = HERE / 'pilot-grid.js'
SHOTS = Path(os.environ.get('LINES3D_SHOTS', '/tmp/vk/hwy/LINES3D/shots'))
ORIGIN = (52.2053, 0.1218)


def _code(p=JS):
    return re.sub(r'/\*.*?\*/', '', p.read_text(encoding='utf-8'), flags=re.S)


# ---------------------------------------------------------------- static
def test_module_shell_and_no_data_fetch():
    js = _code().lstrip()
    assert js.startswith('(function () {')
    assert js.index('if (!window.PILOT) return;') < js.index("P.module('lines3d'")
    assert not re.search(r'\bfetch\(|fetchJSON|XMLHttpRequest|eval\(|document\.write', js), 'draws only what pilot-grid.js holds'
    assert 'shadowBlur' not in js and 'filter =' not in js, 'no blur or filters (slow on phones)'
    assert re.search(r"id: 'lines3d-beacons'[^}]*?order: 52\b", js, re.S)


def test_honesty_wording():
    s = JS.read_text(encoding='utf-8')
    for t in ('not surveyed', 'not recorded in this release', 'not capacity or load', 'illustrative', 'IMPLIED'):
        assert t in s, t
    assert 'a name is never used as evidence' in s
    assert not re.search(r'\blive\b|\breal-time\b|telemetry', _code(), re.I)


def test_grid_hooks_and_inject_order():
    g = _code(GRID)
    assert 'P.lines3d.placement(pr)' in g and 'L3.strokeKind(' in g and 'cardNote(' in g
    assert 'c: S.cls[s], la: S.lat[s], lo: S.lon[s]' in g
    assert 'coarseOwner' not in g, 'coarse owner is precomputed (cowner)'
    spec = importlib.util.spec_from_file_location('inject', HERE / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    o = list(inj.PILOT_MODULE_ORDER)
    assert o.index('grid') < o.index('lines3d') < o.index('darkfx')
    assert (HERE / 'pilot.html').read_text().count('<script src="pilot-lines3d.js"></script>') == 1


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
needs_browser = pytest.mark.skipif(CH is None, reason='Playwright unavailable')


def line(name, kv, coords, **tags):
    pr = {'name': name, 'voltage': str(kv * 1000)}; pr.update(tags)
    return {'type': 'Feature', 'geometry': {'type': 'LineString', 'coordinates': [[lo, la] for la, lo in coords]}, 'properties': pr}


def sub(name, kv, la, lo):
    return {'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [lo, la]}, 'properties': {'name': name, 'voltage': str(kv * 1000)}}


LA, LO = ORIGIN
# Synthetic fixture (test only): invented names and geometry.
FX = {
    'grid_400kv.geojson': [line('Fixture 400 East', 400, [(LA - 0.02, LO + 0.004), (LA, LO + 0.004), (LA + 0.02, LO + 0.004)])],
    'grid_275kv.geojson': [line('Fixture 275 cable', 275, [(LA - 0.02, LO - 0.004), (LA + 0.02, LO - 0.004)], location='underground')],
    'grid_132kv.geojson': [line('Fixture 132 overhead', 132, [(LA + 0.002, LO - 0.03), (LA + 0.002, LO + 0.03)], power='line')],
    'grid_66kv.geojson': [line('Fixture 66 cable', 66, [(LA - 0.004, LO - 0.02), (LA - 0.004, LO + 0.02)], power='cable')],
    'grid_substations.geojson': [sub('Fixture 400 Sub', 400, LA + 0.006, LO + 0.004), sub('Fixture 132 Sub', 132, LA + 0.002, LO + 0.01),
                                 sub('Fixture 33 Sub', 33, LA - 0.004, LO)],
}


@pytest.fixture(scope='module')
def served():
    spec = importlib.util.spec_from_file_location('inject', HERE / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    tmp = Path(tempfile.mkdtemp(prefix='pilot-lines3d-test-'))
    vers = inj.copy_assets(tmp)
    inj.sync_pilot(tmp, vers)
    (tmp / 'index.html').write_text('<!doctype html><title>Explore Code</title>')
    (tmp / 'favicon.ico').write_bytes(b'')
    (tmp / 'theme' / 'play-index.json').write_text('{}')
    (tmp / 'fx').mkdir()
    for n, fs in FX.items():
        (tmp / 'fx' / n).write_text(json.dumps({'type': 'FeatureCollection', 'features': fs}))
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp))
    handler.log_message = lambda *a, **k: None
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{srv.server_address[1]}/pilot/index.html'
    srv.shutdown(); shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture(scope='module')
def browser():
    if CH is None:
        pytest.skip('Playwright unavailable')
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(**({'executable_path': CH} if CH else {}))
        yield b
        b.close()


def _open(browser, url, w=390, h=844):
    ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=w < 900, is_mobile=w < 900, reduced_motion='reduce')
    pg = ctx.new_page(); errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') else r.abort())
    pg.add_init_script("try { localStorage.setItem('p-grid-on', JSON.stringify({'400': true, '275': true, '132': true, '66': true, subs: true})); } catch (e) {}")
    pg.goto(url + '?ga=/fx/', wait_until='load')
    pg.wait_for_function('window.PILOT && PILOT.lines3d && PILOT.layer("grid") && PILOT.layer("grid")._api', timeout=15000)
    pg.evaluate("Promise.all(['400','275','132','66','subs'].map(k => PILOT.layer('grid')._api.load(k)))")
    return ctx, pg, errs


def _frames(pg, n=6):
    pg.evaluate(f"new Promise(r => {{ let k = {n}; const f = () => (--k > 0 ? requestAnimationFrame(f) : r()); requestAnimationFrame(f); }})")


# A fake view that records the altitude asked for each projected point: tests the geometry without a camera.
FAKE = r"""
(args) => {
  const L3 = PILOT.lines3d, rec = [], N = args.n || 1, dist = args.dist, w = args.w, h = args.h;
  const v = { w, h, f: Math.max(w, h) * 0.62, cam: { agl: 300 }, lod: 0,
    project: (la, lo, alt) => { rec.push(alt); return { x: w / 2 + (lo - 0.1) * 2e4, y: h / 2 - (la - 52) * 2e4 - alt, d: dist }; },
    line: () => {} };
  const ll = new Float32Array(N * 4), segs = [];
  for (let i = 0; i < N; i++) { ll.set([52 + i * 1e-7, 0.1, 52 + i * 1e-7 + args.dlat, 0.1], i * 4); segs.push(i * 2); }
  const c = new OffscreenCanvas(w, h).getContext('2d'), picks = [];
  const t0 = performance.now();
  const F = L3.strokeKind(c, v, args.kv, segs, ll, () => args.place, '#4080ff', (a, b, c2, d, s) => picks.push(s), 'fake' + Math.random());
  const G = L3.geo(args.kv), cond = rec.filter(a => a !== 0 && a !== G.top), towers = rec.length - cond.length;   // tower ticks ask ground and top
  const use = cond.length ? cond : rec;
  return { ms: performance.now() - t0, min: Math.min(...use), max: Math.max(...use), n: cond.length, towerPts: towers, towers: F.towers, picks: picks.length,
           pts: F.pts, budget: F.budget, sagged: F.sagged, cable: F.cable, raised: F.raised, geo: L3.geo(args.kv) };
}
"""


@needs_browser
def test_catenary_heights_and_sag(served, browser):
    ctx, pg, errs = _open(browser, served)
    try:
        for kv in (400, 275, 132, 66):
            r = pg.evaluate(FAKE, {'kv': str(kv), 'place': 1, 'dist': 400, 'w': 390, 'h': 844, 'dlat': 0.009})  # ~1 km: 3 spans
            G = r['geo']
            assert abs(r['max'] - G['H']) < 1e-6, (kv, r)            # ground is 0 offline: attachment height at towers
            assert G['H'] - G['sag'] - 0.01 <= r['min'] < G['H'] - 0.5 * G['sag'], (kv, r)   # dips by about the sag
            assert r['sagged'] == 1 and r['picks'] == 1 and r['raised'] == 1 and r['towers'] >= 2   # implied towers when near
        g4, g1 = pg.evaluate("[PILOT.lines3d.geo(400), PILOT.lines3d.geo(132)]")
        assert g4['H'] > g1['H'] > 0 and 8 < g4['sag'] < 14
        # far away the sag would be under a pixel: straight chord, no sub-points
        r = pg.evaluate(FAKE, {'kv': '400', 'place': 1, 'dist': 60000, 'w': 390, 'h': 844, 'dlat': 0.009})
        assert r['sagged'] == 0 and r['n'] == 2 and r['towers'] == 0 and r['min'] == r['max'] == r['geo']['H']
        assert not errs, errs
    finally:
        ctx.close()


@needs_browser
def test_cables_at_ground_and_placement_tags(served, browser):
    ctx, pg, errs = _open(browser, served)
    try:
        r = pg.evaluate(FAKE, {'kv': '275', 'place': 2, 'dist': 400, 'w': 390, 'h': 844, 'dlat': 0.009})
        assert r['max'] == 0 and r['min'] == 0 and r['cable'] == 1 and r['raised'] == 0
        pl = pg.evaluate("""[{power: 'cable'}, {location: 'underground'}, {location: 'underwater'}, {power: 'line'}, {location: 'overhead'},
                             {}, {name: 'Big cable tunnel'}, {voltage: '400000'}].map(p => PILOT.lines3d.placement(p))""")
        assert pl == [2, 2, 2, 1, 1, 0, 0, 0]
        # unknown drawn raised by default, at ground when asked
        r = pg.evaluate(FAKE, {'kv': '132', 'place': 0, 'dist': 400, 'w': 390, 'h': 844, 'dlat': 0.009})
        assert r['raised'] == 1
        pg.evaluate("PILOT.lines3d.unknownRaised(false)")
        r = pg.evaluate(FAKE, {'kv': '132', 'place': 0, 'dist': 400, 'w': 390, 'h': 844, 'dlat': 0.009})
        assert r['cable'] == 1 and r['max'] == 0
        pg.evaluate("PILOT.lines3d.unknownRaised(true)")
        # packed placement and card wording from the fixture
        notes = pg.evaluate("""(() => { const a = PILOT.layer('grid')._api, out = {};
            for (const k of ['400', '275', '132', '66']) { const c = a.lineCard(k, 0); const m = /data-p-lines3d-note="1">([^<]*)</.exec(c.html); out[k] = [a.lines(k).place[0], m && m[1]]; }
            return out; })()""")
        assert notes['400'][0] == 0 and 'not recorded in this release' in notes['400'][1] and 'not surveyed' in notes['400'][1]
        assert notes['275'][0] == 2 and 'dashed at ground level' in notes['275'][1] and 'm at implied towers' not in notes['275'][1]
        assert notes['132'][0] == 1 and 'Overhead line (as tagged' in notes['132'][1] and '19 m at implied towers' in notes['132'][1]
        assert notes['66'][0] == 2
        assert not errs, errs
    finally:
        ctx.close()


@needs_browser
def test_phone_budget_and_cost(served, browser):
    ctx, pg, errs = _open(browser, served)
    try:
        # 3,000 near segments of ~1 km each on a phone: sag sub-points stop at the budget, every segment still drawn
        r = pg.evaluate(FAKE, {'kv': '400', 'place': 1, 'dist': 300, 'w': 390, 'h': 844, 'dlat': 0.009, 'n': 3000})
        assert r['budget'] == 2400 and r['pts'] <= r['budget'] and r['raised'] == 3000 and r['picks'] == 3000
        assert 0 < r['sagged'] < 3000
        assert r['ms'] < 60, r['ms']   # loose: the machine is shared; typical is a few ms
        r = pg.evaluate(FAKE, {'kv': '400', 'place': 1, 'dist': 300, 'w': 1366, 'h': 768, 'dlat': 0.009, 'n': 3000})
        assert r['budget'] == 7000 and r['pts'] <= 7000
        assert pg.evaluate("[0, 1199, 1200, 4999, 5000, 19999, 20000, 1e6].map(PILOT.lines3d.band)") == [0, 0, 1, 1, 2, 2, 3, 3]
        assert not errs, errs
    finally:
        ctx.close()


@needs_browser
@pytest.mark.parametrize('w,h', [(390, 844), (1366, 768)])
def test_live_frame_beacons_and_off_switch(served, browser, w, h):
    ctx, pg, errs = _open(browser, served, w, h)
    try:
        pg.evaluate(f"PILOT.flyTo({LA}, {LO}, {{alt: 260, dist: 1400, hdg: 0, pitch: -0.25, instant: true, beacon: false}}).catch(() => 0)")
        _frames(pg, 10)
        s = pg.evaluate("PILOT.lines3d.stats()")
        assert s and s['raised'] >= 1 and s['cable'] >= 1 and s['pts'] <= s['budget'], s
        assert 1 <= s['beacons'] <= (120 if w < 600 else 360), s
        b4, b1, b0 = pg.evaluate("[PILOT.lines3d.beacon(400), PILOT.lines3d.beacon(132), PILOT.lines3d.beacon(33)]")
        assert b4['h'] > b1['h'] > b0['h'] and b4['w'] > b1['w'] > b0['w']
        assert pg.evaluate("PILOT.layer('grid')._nseg") >= 2   # chords recorded for taps
        SHOTS.mkdir(parents=True, exist_ok=True)
        pg.screenshot(path=str(SHOTS / f'lines3d-{w}x{h}.png'))
        pg.evaluate("PILOT.emit('lines3d:set', {on: false})")
        _frames(pg, 4)
        assert pg.evaluate("PILOT.lines3d.on()") is False and pg.evaluate("PILOT.layer('lines3d-beacons').visible") is False
        assert pg.evaluate("PILOT.layer('lines3d-beacons')._n") == 0
        assert pg.evaluate("PILOT.layer('grid')._nseg") >= 2   # ground lines still draw
        pg.screenshot(path=str(SHOTS / f'lines3d-off-{w}x{h}.png'))
        pg.evaluate("PILOT.lines3d.set(true)")
        assert not errs, errs
    finally:
        ctx.close()
