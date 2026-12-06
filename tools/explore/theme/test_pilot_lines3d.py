"""Tests for the Drone View grid lines module, theme/pilot-lines3d.js (Grid Highway lane LINES3D, CATENARY-58), v2 under
owner addendum 5 (2026-12-06 15:45), and the core 'places' layer in pilot.js that draws grid round the tour places.

Static checks (module shell, honesty wording, pilot-grid.js hooks, inject order) and Playwright checks at 390x844
and 1366x768. The grid lines and substations are a SYNTHETIC TEST FIXTURE (made-up names and coordinates round
Cambridge, not real data) served through the grid layer's ?ga= localhost override; every external host is aborted.

Addendum 5: overhead versus underground is NOT asserted visually. Every line is one clean route per voltage colour at
ground level (no raised lines, no dashes, no sag, no implied or infill towers); tower markers only on sections with their
own explicit overhead tag, at mapped points; cards say "Overhead or underground: not recorded" where untagged. The
v7 cable index (PLACE-INDEX, OSM power=line / power=cable lifted from Ventusltd/globalgrid2050 repd_grid_atlasv7/data)
stays as card data only; when the globalgrid2050 and gridatlas clones are present ($GG_REPO, $GA_REPO) it is rebuilt
and compared. Substations with no voltage tag draw neutral grey, never the 33 kV class (lead decision 7). With every
GRID layer off, the places layer over London draws nothing (owner's phone recording).
Screenshots: $LINES3D_SHOTS (default /tmp/vk/build/WP15/shots).
Run: python3 -m pytest -q tools/explore/theme/test_pilot_lines3d.py
"""
from __future__ import annotations

import functools, html, http.server, importlib.util, json, math, os, re, shutil, socketserver, subprocess, sys, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
JS = HERE / 'pilot-lines3d.js'
GRID = HERE / 'pilot-grid.js'
SHOTS = Path(os.environ.get('LINES3D_SHOTS', '/tmp/vk/build/WP15/shots'))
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
    for t in ('Overhead or underground: not recorded.', 'not capacity or load', 'Overhead line (as tagged in OpenStreetMap). ',
              "Pylons stand at the line\\'s mapped points.", 'Drawn as its route; nothing is animated.', '© OpenStreetMap contributors (ODbL)',
              "repo: 'Ventusltd/globalgrid2050', sha: 'bec6cdd6af5aa0fa7a8c7abaf3a1f57dfbe851bc'", "path: 'repd_grid_atlasv7/data/grid_{kv}kv.geojson'",
              'power=cable (cable) / power=line (overhead), as queried by repd_grid_atlasv7/scripts/fetch_grid_datav6.py'):
        assert t in s, t
    assert 'A name is never used as evidence' in s
    code = _code()
    assert not re.search(r'\blive\b|\breal-time\b|telemetry', code, re.I)
    # addendum 5: no visual overhead/underground claim
    assert 'setLineDash' not in code, 'no dashes (and no per-frame setLineDash)'
    assert 'drawn raised' not in s and 'drawn dashed' not in s and 'implied towers' not in s.lower().replace('no implied or infill towers', '')


GG = os.environ.get('GG_REPO', '/home/claude/globalgrid2050')
GA = os.environ.get('GA_REPO', '/home/claude/gridatlas')
HAVE_REPOS = (Path(GG) / '.git').exists() and (Path(GA) / '.git').exists()
GG_SHA = 'bec6cdd6af5aa0fa7a8c7abaf3a1f57dfbe851bc'
CABLES = {'66': 414, '132': 1445, '275': 365, '400': 415}


@pytest.mark.skipif(not HAVE_REPOS, reason='globalgrid2050 / gridatlas clones not present')
def test_place_index_matches_sources():
    import subprocess
    r = subprocess.run([sys.executable, '-I', str(HERE / 'pilot_lines3d_place.py'), '--gg', GG, '--ga', GA, '--ref', GG_SHA, '--check'],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr


def test_grid_hooks_and_inject_order():
    g = _code(GRID)
    assert 'P.lines3d.classify(kind, pr, fi, fs.length, release)' in g and 'L3.strokeKind(' in g and 'cardNote(' in g
    assert 'c: S.cls[s], u: S.unk[s], seen: S.seen[s], la: S.lat[s], lo: S.lon[s]' in g
    # the release flag tests the PATH (REL), never a host name, so the index still applies when the data comes from the
    # new GridAtlas host, the pinned raw.githubusercontent copy or the old host (pilot.js fetchGA keeps the path)
    assert "var release = base().indexOf(REL) >= 0 && !/[?&]ga=/.test(location.search);" in g
    rel_line = next(x for x in g.splitlines() if 'var release =' in x)
    assert 'github.io' not in rel_line and 'globalgrid2050' not in rel_line and 'raw.' not in rel_line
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
    return {'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [lo, la]}, 'properties': {'name': name, 'voltage': str(kv * 1000) if kv else ''}}


LA, LO = ORIGIN
# Synthetic fixture (test only): invented names and geometry.
FX = {
    'grid_400kv.geojson': [line('Fixture 400 East', 400, [(LA - 0.02, LO + 0.004), (LA, LO + 0.004), (LA + 0.02, LO + 0.004)])],
    'grid_275kv.geojson': [line('Fixture 275 cable', 275, [(LA - 0.02, LO - 0.004), (LA + 0.02, LO - 0.004)], location='underground')],
    'grid_132kv.geojson': [line('Fixture 132 overhead', 132, [(LA + 0.002, LO - 0.03), (LA + 0.002, LO + 0.03)], power='line')],
    'grid_66kv.geojson': [line('Fixture 66 cable', 66, [(LA - 0.004, LO - 0.02), (LA - 0.004, LO + 0.02)], power='cable')],
    'grid_substations.geojson': [sub('Fixture 400 Sub', 400, LA + 0.006, LO + 0.004), sub('Fixture 132 Sub', 132, LA + 0.002, LO + 0.01),
                                 sub('Fixture 33 Sub', 33, LA - 0.004, LO), sub('Fixture voltage-unknown Sub', 0, LA - 0.001, LO + 0.002)],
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


REL_PATH = 'atlas/releases/202608300453-atlas-v9/data/'
GA_PIN = '98b5004c5eda9f2ed915fb6fca4b9bbcaa426ca5'   # gridatlas commit the PLACE-INDEX was built from (release files are immutable)
REL_HOSTS = {'new': 'https://gridatlas.globalgrid2050.com/', 'raw': 'https://raw.githubusercontent.com/Ventusltd/gridatlas/98b5004c5eda9f2ed915fb6fca4b9bbcaa426ca5/',
             'old': 'https://ventusltd.github.io/gridatlas/'}


def _open(browser, url, w=390, h=844, release=False, serve=('new', 'raw', 'old'), hits=None):
    """release=True: no ?ga=, and the release URLs are answered from the local gridatlas clone at GA_PIN (still offline),
    on the hosts named in `serve` only (the others are aborted, as when a host fails); `hits` collects the host names used."""
    ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=w < 900, is_mobile=w < 900, reduced_motion='reduce')
    pg = ctx.new_page(); errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))

    def router(r):
        u = r.request.url
        if u.startswith('http://127.0.0.1'):
            return r.continue_()
        for name, host in REL_HOSTS.items():
            if release and name in serve and u.split('?')[0].startswith(host + REL_PATH):
                rel = u.split('?')[0][len(host):]
                got = subprocess.run(['git', '-C', GA, 'show', f'{GA_PIN}:{rel}'], capture_output=True)
                if got.returncode == 0:
                    if hits is not None:
                        hits.append(name)
                    return r.fulfill(status=200, content_type='application/json', headers={'access-control-allow-origin': '*'}, body=got.stdout)
        return r.abort()
    pg.route('**/*', router)
    pg.add_init_script("try { localStorage.setItem('p-grid-on', JSON.stringify({'400': true, '275': true, '132': true, '66': true, subs: true})); } catch (e) {}")
    pg.goto(url + ('' if release else '?ga=/fx/'), wait_until='load')
    pg.wait_for_function('window.PILOT && PILOT.lines3d && PILOT.layer("grid") && PILOT.layer("grid")._api', timeout=15000)
    _plain_markers(pg)
    pg.evaluate("Promise.all(['400','275','132','66','subs'].map(k => PILOT.layer('grid')._api.load(k)))")
    return ctx, pg, errs


def _plain_markers(pg):
    """The plain markers this file tests are the stand-in for the pylon layer (pilot-pylons.js, N4), which stands them
    down while it draws. With that layer switched off they are drawn again, so they are tested with it off."""
    pg.evaluate("!!(PILOT.layer('pylons') && PILOT.setLayerVisible('pylons', false))")


def _frames(pg, n=6):
    pg.evaluate(f"new Promise(r => {{ let k = {n}; const f = () => (--k > 0 ? requestAnimationFrame(f) : r()); requestAnimationFrame(f); }})")


# A fake view that records the altitude asked for each projected point: tests the geometry without a camera.
FAKE = r"""
(args) => {
  const L3 = PILOT.lines3d, rec = [], N = args.n || 1, dist = args.dist, w = args.w, h = args.h;
  const v = { w, h, f: Math.max(w, h) * 0.62, cam: { agl: 300 }, lod: 0,
    project: (la, lo, alt) => { rec.push(alt); return { x: w / 2 + (lo - 0.1) * 2e4, y: h / 2 - (la - 52) * 2e4 - alt, d: dist }; },
    line: () => {} };
  let ll, segs = [];
  if (args.chain) {   // one polyline of N segments through N + 1 mapped points
    ll = new Float32Array((N + 1) * 2); for (let i = 0; i <= N; i++) ll.set([52 + i * args.dlat, 0.1 + i * 1e-4], i * 2);
    for (let i = 0; i < N; i++) segs.push(i);
  } else {
    ll = new Float32Array(N * 4);
    for (let i = 0; i < N; i++) { ll.set([52 + i * 1e-7, 0.1, 52 + i * 1e-7 + args.dlat, 0.1], i * 4); segs.push(i * 2); }
  }
  const c = new OffscreenCanvas(w, h).getContext('2d'), picks = []; let dash = 0;
  c.setLineDash = () => { dash++; };
  const t0 = performance.now();
  const F = L3.strokeKind(c, v, args.kv, segs, ll, () => args.code, '#4080ff', (a, b, c2, d, s) => picks.push(s), 'fake' + Math.random());
  const G = L3.geo(args.kv);
  return { ms: performance.now() - t0, alts: [...new Set(rec)], n: rec.length, towers: F.towers, segs: F.segs, picks: picks.length,
           dash, raised: F.raised, cable: F.cable, sagged: F.sagged, rising: F.rising, top: G.top, seen: PILOT.seen(args.code) };
}
"""
TAG, IDX = 1, 2   # source codes (code = place | source << 2 | seen << 4 | 64 when the points are the source's own nodes)
SEEN, HIDDEN, NODES = 1 << 4, 2 << 4, 64
LINE_TAGGED = 1 | TAG << 2 | SEEN | NODES            # own power=line tag: 'seen', markers at its points
CABLE_TAGGED = 2 | TAG << 2 | HIDDEN | NODES         # own power=cable tag: 'hidden'
CABLE_ABOVE = 2 | TAG << 2 | SEEN | NODES            # cable tagged above ground: 'seen', still no towers
IDX_CABLE = 2 | IDX << 2 | HIDDEN | NODES
IDX_LINE_OFF_NODES = 1 | IDX << 2 | SEEN             # tagged line, but the drawn points are not the source's nodes


@needs_browser
def test_one_clean_route_no_visual_claim(served, browser):
    """Every section draws its route the same way (a cable included); towers only on a 'seen' line at its own points."""
    ctx, pg, errs = _open(browser, served)
    try:
        for kv in (400, 275, 132, 66):
            for code in (0, IDX_CABLE, IDX_LINE_OFF_NODES, CABLE_TAGGED, CABLE_ABOVE, 1 | IDX << 2, 2 | IDX << 2):
                r = pg.evaluate(FAKE, {'kv': str(kv), 'code': code, 'dist': 400, 'w': 390, 'h': 844, 'dlat': 0.009})
                assert r['alts'] == [0] and r['n'] == 2, (kv, code, r)       # two ground points, no sag sub-points
                assert r['towers'] == 0 and r['dash'] == 0 and r['segs'] == 1 and r['picks'] == 1, (kv, code, r)
                assert r['raised'] == 0 and r['cable'] == 0 and r['sagged'] == 0 and r['rising'] == 0
        # own explicit overhead tag: markers at the two mapped points only (no infill on a ~1 km section)
        r = pg.evaluate(FAKE, {'kv': '400', 'code': LINE_TAGGED, 'dist': 400, 'w': 390, 'h': 844, 'dlat': 0.009})
        assert r['towers'] == 2 and sorted(r['alts']) == [0, r['top']] and r['seen'] == 'seen', r
        # a tagged line of 5 segments draws exactly its 6 mapped points, none between them
        r = pg.evaluate(FAKE, {'kv': '400', 'code': LINE_TAGGED, 'dist': 400, 'w': 390, 'h': 844, 'dlat': 0.002, 'n': 5, 'chain': True})
        assert r['towers'] == 6 and r['segs'] == 5, r
        r = pg.evaluate(FAKE, {'kv': '400', 'code': IDX_CABLE, 'dist': 400, 'w': 390, 'h': 844, 'dlat': 0.002, 'n': 5, 'chain': True})
        assert r['towers'] == 0 and r['segs'] == 5 and r['seen'] == 'hidden', r   # the cable still draws its whole route
        # far away a marker would be under 8 px: none
        r = pg.evaluate(FAKE, {'kv': '400', 'code': LINE_TAGGED, 'dist': 60000, 'w': 390, 'h': 844, 'dlat': 0.009})
        assert r['towers'] == 0 and r['alts'] == [0]
        assert pg.evaluate("PILOT.lines3d.altAt(400, 52.2, 0.12)") == 0   # lines are never lifted (ground is 0 offline)
        assert pg.evaluate("PILOT.lines3d.unknownRaised(true)") is False
        assert not errs, errs
    finally:
        ctx.close()


@needs_browser
def test_placement_tags_and_card_wording(served, browser):
    ctx, pg, errs = _open(browser, served)
    try:
        pl = pg.evaluate("""[{power: 'cable'}, {location: 'underground'}, {location: 'underwater'}, {power: 'line'}, {location: 'overhead'},
                             {}, {name: 'Big cable tunnel'}, {voltage: '400000'}, {power: 'line', location: 'underground'},
                             {power: 'cable', location: 'overground'}].map(p => PILOT.lines3d.placement(p))""")
        assert pl == [2, 2, 2, 1, 1, 0, 0, 0, 1, 2]   # the power tag decides, as in the v7 rule
        notes = pg.evaluate("""(() => { const a = PILOT.layer('grid')._api, out = {};
            for (const k of ['400', '275', '132', '66']) { const c = a.lineCard(k, 0); const m = /data-p-lines3d-note="1">([^<]*)</.exec(c.html); out[k] = [a.lines(k).place[0], m && m[1]]; }
            return out; })()""")
        # fixture via ?ga=: never the release, so PLACE-INDEX is not applied; own tags only (place | source << 2)
        assert notes['400'][0] == 0 and notes['400'][1] == 'Overhead or underground: not recorded.'
        assert notes['275'][0] == CABLE_TAGGED and notes['275'][1].startswith('Underground or subsea cable (as tagged in OpenStreetMap). Drawn as its route; nothing is animated.')
        assert notes['132'][0] == LINE_TAGGED and html.unescape(notes['132'][1]).startswith("Overhead line (as tagged in OpenStreetMap). Pylons stand at the line's mapped points.")
        assert notes['66'][0] == CABLE_TAGGED and 'tagged in this file' in notes['66'][1]
        assert not errs, errs
    finally:
        ctx.close()


@needs_browser
def test_phone_cost_and_tower_cap(served, browser):
    ctx, pg, errs = _open(browser, served)
    try:
        r = pg.evaluate(FAKE, {'kv': '400', 'code': 0, 'dist': 300, 'w': 390, 'h': 844, 'dlat': 0.009, 'n': 3000})
        assert r['segs'] == 3000 and r['picks'] == 3000 and r['n'] == 6000 and r['towers'] == 0
        assert r['ms'] < 60, r['ms']   # loose: the machine is shared; typical is a few ms
        r = pg.evaluate(FAKE, {'kv': '400', 'code': LINE_TAGGED, 'dist': 300, 'w': 390, 'h': 844, 'dlat': 0.009, 'n': 3000})
        assert r['towers'] == 80 and r['segs'] == 3000, r          # phone tower-marker cap
        r = pg.evaluate(FAKE, {'kv': '400', 'code': LINE_TAGGED, 'dist': 300, 'w': 1366, 'h': 768, 'dlat': 0.009, 'n': 3000})
        assert r['towers'] == 240, r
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
        assert s and s['segs'] >= 3 and s['raised'] == 0 and s['cable'] == 0, s
        assert s['towers'] >= 1, s   # the fixture's own power=line section (132 kV) gets markers at its mapped points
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


@needs_browser
def test_place_index_classify_and_card_source(served, browser):
    ctx, pg, errs = _open(browser, served)
    try:
        info = pg.evaluate("Object.fromEntries(['66', '132', '275', '400'].map(k => [k, PILOT.lines3d.indexInfo(k)]))")
        for k, n in CABLES.items():
            assert info[k]['ok'] and info[k]['cables'] == n, (k, info[k])
        assert [info[k]['n'] for k in ('66', '132', '275', '400')] == [1171, 6227, 2935, 4106]
        r = pg.evaluate("""(() => { const L = PILOT.lines3d, n = 6227, out = { cab: [], ohl: [] };
            for (let i = 0; i < n && (out.cab.length < 5 || out.ohl.length < 5); i++) {
              const c = L.classify('132', { voltage: '132000' }, i, n, true);
              if ((c & 3) === 2 && out.cab.length < 5) out.cab.push(i); if ((c & 3) === 1 && out.ohl.length < 5) out.ohl.push(i); }
            const i = out.cab[0];
            out.code = L.classify('132', {}, i, n, true);
            out.notRelease = L.classify('132', {}, i, n, false);
            out.wrongN = L.classify('132', {}, i, n - 1, true);
            out.tagWins = L.classify('132', { power: 'line' }, i, n, true);
            out.note = L.cardNote(132, out.code);
            out.noteOhl = L.cardNote(400, L.classify('400', {}, 0, 4106, true));
            out.noteNone = L.cardNote(400, 0);
            return out; })()""")
        assert r['code'] & 15 == 2 | 2 << 2 and r['code'] & 48 == HIDDEN and r['notRelease'] == 0 and r['wrongN'] == 0 and r['tagWins'] == LINE_TAGGED
        assert r['note'] == ('Underground or subsea cable (as tagged in OpenStreetMap). Drawn as its route; nothing is animated. Source: OpenStreetMap '
                             'power=cable, from GridAtlas v7 repd_grid_atlasv7/data/grid_132kv.geojson (Ventusltd/globalgrid2050@bec6cdd), © OpenStreetMap contributors (ODbL).')
        assert r['noteOhl'].startswith('Overhead line (as tagged in OpenStreetMap). ') and 'power=line, from GridAtlas v7 repd_grid_atlasv7/data/grid_400kv.geojson' in r['noteOhl']
        assert r['noteNone'] == 'Overhead or underground: not recorded.'
        if HAVE_REPOS:   # the sampled feature numbers really are power=cable / power=line in the v7 file
            feats = json.loads(subprocess.run(['git', '-C', GG, 'show', f'{GG_SHA}:repd_grid_atlasv7/data/grid_132kv.geojson'],
                                              capture_output=True, check=True).stdout)['features']
            assert all(feats[i]['properties']['power'] == 'cable' for i in r['cab'])
            assert all(feats[i]['properties']['power'] == 'line' for i in r['ohl'])
        assert not errs, errs
    finally:
        ctx.close()


@needs_browser
@pytest.mark.skipif(not HAVE_REPOS, reason='gridatlas clone not present')
def test_release_files_get_cables_from_index(served, browser):
    """The real atlas-v9 files (served offline from the gridatlas clone): every section gets overhead or cable.
    The new GridAtlas host is made to fail, so the files come from the pinned raw.githubusercontent fallback: the index
    must still apply (it is keyed on the release path, not on a host name)."""
    hits = []
    ctx, pg, errs = _open(browser, served, release=True, serve=('raw',), hits=hits)
    try:
        assert hits and set(hits) == {'raw'}, hits
        got = pg.evaluate("""Object.fromEntries(['66', '132', '275', '400'].map(k => { const L = PILOT.layer('grid')._api.lines(k), c = [0, 0, 0];
            L.place.forEach(x => { c[x & 3]++; if (((x >> 2) & 3) !== 2) c[0] += 1000000; }); return [k, c]; }))""")
        for k, n in CABLES.items():
            assert got[k][2] == n and got[k][0] == 0, (k, got[k])   # cables as indexed, none unknown, all from PLACE-INDEX
        # PILOT.seen over the release (order WP15B): counts match SEEN-INDEX as generated (see seen-report.json)
        cnt = pg.evaluate("""(() => { const A = PILOT.layer('grid')._api, L3 = PILOT.lines3d, o = {};
            for (const k of ['66', '132', '275', '400']) { const c = { seen: 0, hidden: 0, nr: 0, towers: 0 };
              A.lines(k).lines.forEach(l => { const s = PILOT.seen(l.pl); c[s === 'seen' ? 'seen' : s === 'hidden' ? 'hidden' : 'nr']++; if (L3.towerOK(l.pl)) c.towers++; }); o[k] = c; }
            const S = A.subs(), sc = [0, 0, 0]; for (let i = 0; i < S.n; i++) sc[S.seen[i]]++; o.subs = sc; o.idx = L3.seenCounts(); return o; })()""")
        assert cnt['subs'] == [3356, 1591, 853], cnt['subs']          # not recorded, seen, hidden of the 5,800
        for k, (seen, hidden, mk) in {'66': (755, 416, 508), '132': (4772, 1455, 3419), '275': (2571, 364, 966), '400': (3749, 357, 1102)}.items():   # mk: seen lines that are not plant (no line=* tag), points on their nodes bar landed ends
            assert (cnt[k]['seen'], cnt[k]['hidden'], cnt[k]['nr'], cnt[k]['towers']) == (seen, hidden, 0, mk), (k, cnt[k])
        sv = pg.evaluate("""[PILOT.seen({type: 'substation', index: 2425}), PILOT.seen({type: 'substation', lat: 51.5304051, lon: -0.0958493}),
            PILOT.seen({type: 'substation', index: 2445})]""")
        assert sv == ['hidden', 'hidden', 'hidden'], sv               # City Road (only cables arrive), Leicester Square (tagged)
        # the tunnel circuits over central London: zero tower markers
        pg.evaluate("PILOT.flyTo(51.5304, -0.0958, {alt: 300, dist: 1500, pitch: -0.3, instant: true, beacon: false}).catch(() => 0)")
        _frames(pg, 10)
        s = pg.evaluate("PILOT.lines3d.stats()")
        assert s and s['segs'] >= 1 and s['towers'] == 0 and s['raised'] == 0, s
        SHOTS.mkdir(parents=True, exist_ok=True)
        pg.screenshot(path=str(SHOTS / 'lines3d-release-london-390x844.png'))
        # a section tagged as an overhead line, whose points are the source's own: markers at its points
        at = pg.evaluate("""(() => { const A = PILOT.layer('grid')._api, Lk = A.lines('400');
            const l = Lk.lines.filter(x => PILOT.lines3d.towerOK(x.pl) && x.n >= 8).sort((a, b) => b.n - a.n)[0], m = l.s + (l.n >> 1);
            return [Lk.ll[m * 2], Lk.ll[m * 2 + 1], Lk.ll[m * 2 + 2], Lk.ll[m * 2 + 3], l.name]; })()""")
        hdg = math.degrees(math.atan2((at[3] - at[1]) * math.cos(math.radians(at[0])), at[2] - at[0])) + 60
        pg.evaluate(f"PILOT.flyTo({at[0]}, {at[1]}, {{alt: 160, dist: 700, hdg: {hdg}, pitch: -0.22, instant: true, beacon: false}}).catch(() => 0)")
        _frames(pg, 10)
        s = pg.evaluate("PILOT.lines3d.stats()")
        assert s['towers'] >= 2 and s['rising'] == 0, (at, s)        # reduced motion: no rise animation
        sp = pg.evaluate("(() => { const a = PILOT.lines3d.seenPoints('400'); return [a.length, a[0].kv, a[0].seen, a[0].pts.length % 2, PILOT.seen({type: 'section', code: PILOT.layer('grid')._api.lines('400').lines[+a[0].id.split('-')[2]].pl})]; })()")
        assert sp == [1102, 400, 'seen', 0, 'seen'], sp              # the data the pylon module (N4) reads
        en = pg.evaluate("(() => { const c = [0, 0, 0, 0]; PILOT.lines3d.seenPoints('400').forEach(s => c[s.ends]++); return c; })()")
        assert sum(en) == 1102 and en[1] + en[2] + en[3] == 585, en   # 585 of the 1,102 land on a substation at one end or both
        pg.screenshot(path=str(SHOTS / 'lines3d-release-390x844.png'))
        errs = [e for e in errs if 'gridatlas.globalgrid2050.com' not in e]   # the new host was failed on purpose
        assert not errs, errs
    finally:
        ctx.close()


@needs_browser
def test_unknown_voltage_is_neutral_not_33kv(served, browser):
    """Lead decision 7: a substation with no voltage tag draws neutral grey, its card and query reply say unknown,
    and its beacon is the neutral style, never the 33 kV class."""
    ctx, pg, errs = _open(browser, served)
    try:
        assert pg.evaluate("PILOT.lines3d.colour('u')") != pg.evaluate("PILOT.lines3d.colour(33)")
        assert pg.evaluate("PILOT.lines3d.colour(null)") == pg.evaluate("PILOT.lines3d.colour('u')")
        pg.evaluate(f"PILOT.flyTo({LA}, {LO}, {{alt: 260, dist: 1400, hdg: 0, pitch: -0.25, instant: true, beacon: false}}).catch(() => 0)")
        _frames(pg, 10)
        d = pg.evaluate("PILOT.layer('grid-subs')._drawn.map(o => ({ u: o.u, c: o.c, i: o.i }))")
        assert any(o['u'] == 1 for o in d), d
        card = pg.evaluate("""(() => { const l = PILOT.layer('grid-subs'), o = l._drawn.find(x => x.u === 1); return l.pick(o.x, o.y); })()""")
        assert card['title'] == 'Fixture voltage-unknown Sub', card
        assert card['cap'] == 'SUBSTATION · VOLTAGE UNKNOWN' and '33' not in card['cap'] and 'voltage not stated' in card['html']
        rep = pg.evaluate(f"""new Promise(r => PILOT.emit('grid:query', {{ lat: {LA - 0.001}, lon: {LO + 0.002}, n: 1, reply: (l) => r(l) }}))""")
        assert rep[0]['name'] == 'Fixture voltage-unknown Sub' and rep[0]['kv'] is None, rep
        g = _code(GRID)
        # A7's law batches markers by class: the unknown group (5) is filled with UNK_COL, never a voltage class colour (train 4b)
        assert "g.fillStyle = gi === 5 ? UNK_COL : CLS_COL[CLS[gi]]" in g and "(u ? 5 : clsIx(c))" in g and "var UNK_COL = '#6f7782'" in g
        assert not errs, errs
    finally:
        ctx.close()


# Counts canvas stroke()/fill() calls made inside the grid-type layers' draw functions (places, grid, grid-subs,
# lines3d-beacons) over the next frames.
COUNT = r"""
(ids) => new Promise(res => {
  const C = CanvasRenderingContext2D.prototype, out = {}, os = C.stroke, of = C.fill; let cur = null;
  ids.forEach(id => { out[id] = 0; const l = PILOT.layer(id); if (!l || !l.draw || l._wrapped) return; const d = l.draw;
    l.draw = function () { cur = id; try { return d.apply(this, arguments); } finally { cur = null; } }; l._wrapped = 1; });
  C.stroke = function () { if (cur) out[cur]++; return os.apply(this, arguments); };
  C.fill = function () { if (cur) out[cur]++; return of.apply(this, arguments); };
  let k = 8; const f = () => { if (--k > 0) return requestAnimationFrame(f); C.stroke = os; C.fill = of; res(out); }; requestAnimationFrame(f);
})
"""
LAYERS = ['places', 'grid', 'grid-subs', 'lines3d-beacons']


def _london(browser, url, on, fixture=True):
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True, reduced_motion='reduce')
    pg = ctx.new_page(); errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') else r.abort())
    pg.add_init_script(f"try {{ localStorage.setItem('p-grid-on', JSON.stringify({json.dumps(on)})); }} catch (e) {{}}")
    pg.goto(url + ('?ga=/fx/' if fixture else ''), wait_until='load')
    pg.wait_for_function('window.PILOT && PILOT.layer("places") && window.__pilot && PILOT.places().length', timeout=15000)
    name = pg.evaluate("PILOT.places()[0].name")
    assert name == 'London', name
    pg.evaluate("PILOT.flyToPlace(0, {instant: true}).catch(() => 0)")
    _frames(pg, 6)
    return ctx, pg, errs


@needs_browser
def test_places_layer_obeys_grid_toggles_over_london(served, browser):
    """Owner's phone, 15:45: with every GRID layer off a blue 400 kV line with pylon ticks stayed over central London
    (the core places layer). All off must leave zero line, tower or marker strokes; 400 on draws the route again."""
    off = {'400': False, '275': False, '132': False, '66': False, 'subs': False}
    ctx, pg, errs = _london(browser, served, off)
    try:
        assert pg.evaluate("__pilot.towers()") == 0   # no assumed towers, ever
        got = pg.evaluate(COUNT, LAYERS)
        assert all(v == 0 for v in got.values()), got
        SHOTS.mkdir(parents=True, exist_ok=True)
        pg.screenshot(path=str(SHOTS / 'places-london-grid-off-390x844.png'))
        assert not errs, errs
    finally:
        ctx.close()
    ctx, pg, errs = _london(browser, served, dict(off, **{'400': True}), fixture=False)
    try:   # control: with 400 kV on and no GridAtlas file reachable, the counter sees the places extract's route
        assert pg.evaluate("__pilot.towers()") == 0
        got = pg.evaluate(COUNT, ['places'])
        assert got['places'] >= 1, got
        assert not errs, errs
    finally:
        ctx.close()


def test_places_layer_has_no_assumed_towers_static():
    js = (HERE / 'pilot.js').read_text(encoding='utf-8')
    assert 'estimated tower' not in js and 'est: true' not in js
    assert 'Towers: assumed' not in js and 'Tower markers only at the mapped points of sections tagged as overhead lines; none assumed.' in js
    assert "function gridOn(k)" in js and "localStorage.getItem('p-grid-on')" in js


@needs_browser
def test_seen_api(served, browser):
    """PILOT.seen: 'hidden' for a cable and for a substation fed only by cables (release index), 'seen' for a tagged line
    and a substation it reaches or tagged outdoor, 'not recorded' where the source is silent."""
    ctx, pg, errs = _open(browser, served)
    try:
        r = pg.evaluate("""[PILOT.seen === PILOT.lines3d.seen,
            PILOT.seen({type: 'section', kind: '132', props: {power: 'cable'}}),
            PILOT.seen({type: 'section', kind: '132', props: {power: 'line'}}),
            PILOT.seen({type: 'section', kind: '132', props: {power: 'line', location: 'underground'}}),
            PILOT.seen({type: 'section', kind: '400', props: {power: 'cable', location: 'overground'}}),
            PILOT.seen({type: 'section', kind: '132', props: {}}),
            PILOT.seen({type: 'substation', props: {location: 'outdoor'}}),
            PILOT.seen({type: 'substation', props: {building: 'yes'}}),
            PILOT.seen({type: 'substation', props: {location: 'indoor'}}),
            PILOT.seen({type: 'substation', lat: 10, lon: 10}),
            PILOT.seen(null), PILOT.seen('x'),
            PILOT.lines3d.subCode(2425, 5800, true, {}), PILOT.lines3d.subCode(2425, 5800, false, {}), PILOT.lines3d.subCode(2425, 5799, true, {})]""")
        assert r == [True, 'hidden', 'seen', 'hidden', 'seen', 'not recorded', 'seen', 'hidden', 'hidden', 'not recorded',
                     'not recorded', 'not recorded', 2, 0, 0], r
        # the fixture's substations carry no tags and are not the release file: all 'not recorded', on cards too
        st = pg.evaluate("""(() => { const S = PILOT.layer('grid')._api.subs(); return Array.from(S.seen); })()""")
        assert st and all(x == 0 for x in st), st
        card = pg.evaluate("PILOT.layer('grid')._api.subCard(0).html")
        assert 'data-p-seen="not recorded"' in card and 'not from imagery' in card
        if HAVE_REPOS:   # a substation an overhead line reaches comes out 'seen' (the generator's own answer)
            spec = importlib.util.spec_from_file_location('place', HERE / 'pilot_lines3d_place.py')
            m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
            blk = m.build_seen(GG, GA, GG_SHA)[0]
            import base64
            b = base64.b64decode(re.search(r"SEEN_SUB = \{[^}]*b: '([^']+)'", blk).group(1))
            seen_i = next(i for i in range(5800) if (b[i >> 2] >> ((i & 3) * 2)) & 3 == 1)
            assert pg.evaluate(f"PILOT.lines3d.subCode({seen_i}, 5800, true, {{}})") == 1
        assert not errs, errs
    finally:
        ctx.close()


@needs_browser
def test_tower_rise_only_with_motion_and_only_when_seen(served, browser):
    """Without reduced motion the markers of a 'seen' line stand up over ~1.2 s, then stay; nothing else animates."""
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True, reduced_motion='no-preference')
    pg = ctx.new_page(); errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') else r.abort())
    pg.add_init_script("try { localStorage.setItem('p-grid-on', JSON.stringify({'400': true, '275': true, '132': true, '66': true, subs: true})); } catch (e) {}")
    try:
        pg.goto(served + '?ga=/fx/', wait_until='load')
        pg.wait_for_function('window.PILOT && PILOT.lines3d && PILOT.layer("grid") && PILOT.layer("grid")._api', timeout=15000)
        _plain_markers(pg)
        pg.evaluate("Promise.all(['400','275','132','66','subs'].map(k => PILOT.layer('grid')._api.load(k)))")
        pg.evaluate(f"PILOT.flyTo({LA}, {LO}, {{alt: 260, dist: 1400, hdg: 0, pitch: -0.25, instant: true, beacon: false}}).catch(() => 0)")
        _frames(pg, 3)
        s0 = pg.evaluate("PILOT.lines3d.stats()")
        assert s0['towers'] >= 1 and s0['rising'] >= 1, s0      # the fixture's own power=line section (132 kV) stands up
        pg.wait_for_timeout(1600); _frames(pg, 3)
        s1 = pg.evaluate("PILOT.lines3d.stats()")
        assert s1['towers'] >= 1 and s1['rising'] == 0, s1      # standing, still
        # the hidden or untagged fixture sections (400 untagged, 275 and 66 cables) never get a marker
        codes = pg.evaluate("['400', '275', '66'].map(k => PILOT.layer('grid')._api.lines(k).place[0])")
        assert all(not pg.evaluate(f"PILOT.lines3d.towerOK({c})") for c in codes), codes
        assert not errs, errs
    finally:
        ctx.close()


@needs_browser
def test_failed_grid_file_backs_off(served, browser):
    """T1: a failed grid file is not asked for again at once; Retry (data:retry) or coming back online asks at once."""
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, reduced_motion='reduce')
    pg = ctx.new_page(); hits = []

    def router(r):
        u = r.request.url
        if 'grid_400kv' in u:
            hits.append(u); return r.fulfill(status=503, body='busy')
        return r.continue_() if u.startswith('http://127.0.0.1') else r.abort()
    pg.route('**/*', router)
    pg.add_init_script("try { localStorage.setItem('p-grid-on', JSON.stringify({'400': true, '275': false, '132': false, '66': false, subs: false})); } catch (e) {}")
    try:
        pg.goto(served + '?ga=/fx/', wait_until='load')
        pg.wait_for_function('window.PILOT && PILOT.layer("grid") && PILOT.layer("grid")._api', timeout=15000)
        pg.evaluate("PILOT.layer('grid')._api.load('400').catch(() => 0)")
        pg.wait_for_function("PILOT.layer('grid')._api.state['400'].state === 'failed'", timeout=15000)
        n0 = len(hits)
        # a module asking ten times a second for 1.5 s (as the dark view's query poll did) gets no new request
        pg.evaluate("new Promise(r => { let k = 15; const t = setInterval(() => { PILOT.layer('grid')._api.load('400').catch(() => 0); if (!--k) { clearInterval(t); r(); } }, 100); })")
        assert len(hits) == n0, (n0, hits)
        st = pg.evaluate("(() => { const s = PILOT.layer('grid')._api.state['400']; return [s.fails, s.until - Date.now()]; })()")
        assert st[0] >= 1 and 0 < st[1] <= 60000, st
        pg.evaluate("PILOT.emit('data:retry', {})")
        pg.wait_for_function(f"PILOT.layer('grid')._api.state['400'].state === 'failed' && PILOT.layer('grid')._api.state['400'].fails >= {st[0] + 1}", timeout=15000)
        assert len(hits) > n0
        n1 = len(hits)
        pg.evaluate("window.dispatchEvent(new Event('online'))")
        pg.wait_for_function(f"PILOT.layer('grid')._api.state['400'].fails >= {st[0] + 2}", timeout=15000)
        assert len(hits) > n1
        bo = pg.evaluate("(() => { const s = PILOT.layer('grid')._api.state['400']; return s.until - Date.now(); })()")
        assert bo > st[1], (bo, st)                                   # the wait grows: 2, 4, 8 ... 60 s
    finally:
        ctx.close()
