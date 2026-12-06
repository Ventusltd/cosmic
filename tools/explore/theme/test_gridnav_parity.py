"""Cross-app parity test for the Grid Highway developer API: window.gridatlas.navigate(target, opts).

Lane CROSSTEST (TWINFIX-31), Grid Highway brief 2026-12-06. Test only: no repo edits, no commits.

What it checks (the SAME contract in GridAtlas 2D and Drone View 3D, so the two apps "fuse"):
  1. Both apps expose window.gridatlas.navigate(target, opts) -> Promise resolved on arrival with a node record;
     Drone View also exposes the alias PILOT.gridatlas.navigate (app namespace `node` = PILOT).
  2. The same target resolves to the same node in both apps (same id and kind when both report them) and to
     coordinates within 1 m, measured with the shared geodesy (haversine, R = 6378.137 km, grid-distance-maths;
     6371.0088 is never used). Targets: substation by name, node id, postcode, OS grid reference, {lat,lon} and
     a "lat, lon" string.
  3. Hand-off URLs round-trip both ways: Drone View -> GridAtlas -> Drone View and GridAtlas -> Drone View ->
     GridAtlas land on the same node within 1 m.
  4. Errors are "unknown" consistently: an unknown postcode, an unknown name, a malformed grid reference and an
     out-of-range coordinate give the same outcome shape in both apps (both reject, or both resolve with an
     unknown record) and the word "unknown" appears in it (never zero, never a silent fallback position).

Implementations under test (first that exists wins; override with env):
  Drone View  HWY_PILOT_THEME  default /tmp/vk/hwy/wt/tools/explore/theme, then /home/claude/cosmic/tools/explore/theme.
              Built exactly as published (inject.copy_assets + sync_pilot) into a temp site.
  GridAtlas   HWY_GA_ROOT      default /tmp/vk/hwy/GATLAS/wt (the GATLAS lane preview branch), served at /ga/.
              HWY_GA_PATH      page inside it, default atlas/ (the live route). If that page never exposes
                               window.gridatlas.navigate, or HWY_GA_MODE=harness, a minimal harness page loads
                               gridnav-core.js (HWY_GRIDNAV_CORE, else the newest gridnav-core*.js found in the
                               GridAtlas tree, then in the Drone View theme) with window.GRIDNAV_CONFIG set.

Network: nothing external is contacted. api.postcodes.io is answered from a fixture (same answer to both apps), any
https://ventusltd.github.io/gridatlas/ request is served from HWY_GA_ROOT (so both apps read the SAME substation
file), and other hosts are aborted (tiles, terrain, Nominatim) except CDN script hosts listed in HWY_PASS_HOSTS
(default unpkg.com, cdn.jsdelivr.net, cdnjs.cloudflare.com) so a full GridAtlas shell can still boot.

Missing API -> the test SKIPS with the reason (lanes not merged yet). HWY_STRICT=1 turns those skips into failures.
Run (only this file; the machine is loaded):
  python3 -m pytest -q /tmp/vk/hwy/CROSSTEST/test_gridnav_parity.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, json, math, mimetypes, os, re, shutil, socketserver, tempfile, threading
from pathlib import Path
from urllib.parse import urlsplit, parse_qsl, urlencode, unquote

import pytest

# ---------------------------------------------------------------- configuration
EARTH_RADIUS_KM = 6378.137          # shared geodesy (Ventusltd/grid-distance-maths); never 6371.0088
TOL_M = 1.0
STRICT = os.environ.get('HWY_STRICT') == '1'
ARRIVE_MS = int(os.environ.get('HWY_ARRIVE_MS', '45000'))
READY_MS = int(os.environ.get('HWY_READY_MS', '30000'))
OPTS = {'speed': 'hyper', 'via': 'arc'}
GA_DATA_REL = 'atlas/releases/202608300453-atlas-v9/data/'   # immutable release both apps read substations from
PASS_HOSTS = set(filter(None, os.environ.get('HWY_PASS_HOSTS', 'unpkg.com,cdn.jsdelivr.net,cdnjs.cloudflare.com').split(',')))
DROP_PARAMS = {'ga', 'offline', 'debug'}   # harness/app-private params never part of a hand-off


def _first_dir(*cands):
    for c in cands:
        if c and Path(c).is_dir():
            return Path(c)
    return None


PILOT_THEME = _first_dir(os.environ.get('HWY_PILOT_THEME'),
                         *(p for p in ('/tmp/vk/hwy/wt/tools/explore/theme', '/home/claude/cosmic/tools/explore/theme')
                           if (Path(p) / 'pilot.html').is_file()))
GA_ROOT = _first_dir(os.environ.get('HWY_GA_ROOT'), '/tmp/vk/hwy/GATLAS/wt', '/home/claude/gridatlas')
GA_PATH = os.environ.get('HWY_GA_PATH', 'atlas/').lstrip('/')
GA_MODE = os.environ.get('HWY_GA_MODE', 'auto')   # auto | app | harness


def _find_core():
    env = os.environ.get('HWY_GRIDNAV_CORE')
    if env:
        return Path(env) if Path(env).is_file() else None
    hits = []
    for root in filter(None, (GA_ROOT, PILOT_THEME, Path('/tmp/vk/hwy/CONTRACT'))):
        for p in root.rglob('gridnav-core*.js'):
            if 'node_modules' not in p.parts and '.git' not in p.parts:
                hits.append(p)
        if hits:
            break
    return hits[0] if hits else None   # first tree in order: GridAtlas copy, Drone View copy, CONTRACT canonical


GRIDNAV_CORE = _find_core()
HARNESS_JS = Path(__file__).resolve().parent / 'gridnav-harness.js'

# Fixture answers for postcodes.io (identical for both apps; real published centroids, test use only).
PC_FIXTURE = {'SW1A1AA': {'postcode': 'SW1A 1AA', 'latitude': 51.501009, 'longitude': -0.141588,
                          'admin_district': 'Westminster', 'region': 'London', 'outcode': 'SW1A'},
              'LU56JN': {'postcode': 'LU5 6JN', 'latitude': 51.931717, 'longitude': -0.498392,
                         'admin_district': 'Central Bedfordshire', 'region': 'East of England', 'outcode': 'LU5'}}
PC_DOWN = {'EC1A1BB'}   # postcodes.io answers 503 for these: lookup UNAVAILABLE ("unknown, not absent"), never UNKNOWN_TARGET

# Substation reference positions from the GridAtlas atlas-v9 grid_substations.geojson (OSM, ODbL).
SUNDON = (51.9339669, -0.5013688)
COTTAM = (53.3007473, -0.7813746)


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


def _missing(msg):
    if STRICT:
        pytest.fail(msg)
    pytest.skip(msg)


# ---------------------------------------------------------------- shared geodesy (mirror of grid-distance-maths)
def dist_m(lat1, lon1, lat2, lon2):
    """Haversine in the estate's atan2 form, R = 6378.137 km, metres."""
    d = math.pi / 180
    dlat, dlon = (lat2 - lat1) * d, (lon2 - lon1) * d
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1 * d) * math.cos(lat2 * d) * math.sin(dlon / 2) ** 2
    return EARTH_RADIUS_KM * 1000 * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def test_geodesy_radius_is_shared():
    # 1 degree of latitude on R = 6378.137 km; 6371.0088 would give 111195.08 m.
    assert abs(dist_m(52, 0, 53, 0) - 111319.49) < 0.01


# ---------------------------------------------------------------- local site: Drone View build + GridAtlas tree + harness
HARNESS = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>gridnav-core harness</title>
<script>window.GRIDNAV_CONFIG = %(cfg)s;</script>
<script src="%(core)s"></script>
<script src="gridnav-harness.js"></script></head><body><main><h1>gridnav-core harness (GridAtlas contract)</h1></main></body></html>
"""


class _Handler(http.server.SimpleHTTPRequestHandler):
    roots: dict = {}

    def translate_path(self, path):
        p = unquote(urlsplit(path).path)
        for prefix, root in self.roots.items():
            if p == prefix.rstrip('/') or p.startswith(prefix):
                rel = p[len(prefix):].lstrip('/')
                full = (Path(root) / rel).resolve()
                if Path(root).resolve() in full.parents or full == Path(root).resolve():
                    return str(full)
        return str(Path(self.roots['/']) / '__nope__')

    def log_message(self, *a, **k):
        pass


@pytest.fixture(scope='module')
def site():
    if PILOT_THEME is None:
        _missing('no Drone View theme tree found (HWY_PILOT_THEME)')
    tmp = Path(tempfile.mkdtemp(prefix='gridnav-parity-'))
    spec = importlib.util.spec_from_file_location('inject_hwy', PILOT_THEME / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    pil = tmp / 'pilot-site'
    vers = inj.copy_assets(pil)
    inj.sync_pilot(pil, vers)
    (pil / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    (pil / 'theme' / 'play-index.json').write_text('{}')
    hz = tmp / 'harness'; hz.mkdir()
    if GRIDNAV_CORE:
        shutil.copy(GRIDNAV_CORE, hz / 'gridnav-core.js')
        shutil.copy(HARNESS_JS, hz / 'gridnav-harness.js')
    roots = {'/pilot-site/': str(pil), '/harness/': str(hz), '/': str(tmp)}
    if GA_ROOT:
        roots = {'/ga/': str(GA_ROOT), **roots}
    handler = type('H', (_Handler,), {'roots': roots})
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    origin = f'http://127.0.0.1:{srv.server_address[1]}'
    data = f'{origin}/ga/{GA_DATA_REL}' if GA_ROOT else ''
    cfg = {'app': 'gridatlas-harness', 'dataBase': data, 'gaBase': f'{origin}/ga/', 'radiusKm': EARTH_RADIUS_KM}
    (hz / 'index.html').write_text(HARNESS % {'cfg': json.dumps(cfg), 'core': 'gridnav-core.js'})
    yield {'origin': origin, 'data': data,
           'pilot': f'{origin}/pilot-site/pilot/index.html' + (f'?ga={data}' if data else ''),
           'ga_app': f'{origin}/ga/{GA_PATH}' if GA_ROOT else None,
           'harness': f'{origin}/harness/index.html' if GRIDNAV_CORE else None}
    srv.shutdown(); shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(**({'executable_path': CH} if CH else {}))
        yield b
        b.close()


def _route(site):
    ga_prefix = 'https://ventusltd.github.io/gridatlas/'

    def handle(route):
        url = route.request.url
        u = urlsplit(url)
        if u.hostname in ('127.0.0.1', 'localhost'):
            return route.continue_()
        if url.startswith(ga_prefix) and GA_ROOT:
            f = (GA_ROOT / unquote(u.path[len('/gridatlas/'):])).resolve()
            if GA_ROOT.resolve() in f.parents and f.is_file():
                return route.fulfill(status=200, body=f.read_bytes(), headers={
                    'content-type': mimetypes.guess_type(str(f))[0] or 'application/octet-stream',
                    'access-control-allow-origin': '*'})
            return route.fulfill(status=404, body='not found', headers={'access-control-allow-origin': '*'})
        if u.hostname == 'api.postcodes.io':
            m = re.match(r'^/postcodes/([^/?]+)', u.path)
            hdr = {'content-type': 'application/json', 'access-control-allow-origin': '*'}
            if m:
                key = re.sub(r'[^A-Z0-9]', '', unquote(m.group(1)).upper())
                if key in PC_DOWN:
                    return route.fulfill(status=503, headers=hdr, body=json.dumps({'status': 503, 'error': 'Service unavailable'}))
                if key in PC_FIXTURE:
                    return route.fulfill(status=200, headers=hdr, body=json.dumps({'status': 200, 'result': PC_FIXTURE[key]}))
                return route.fulfill(status=404, headers=hdr, body=json.dumps({'status': 404, 'error': 'Invalid postcode'}))
            return route.fulfill(status=404, headers=hdr, body=json.dumps({'status': 404, 'error': 'Resource not found'}))
        if u.hostname in PASS_HOSTS:
            return route.continue_()
        return route.abort()
    return handle


# ---------------------------------------------------------------- page drivers
READY_JS = "() => !!(window.gridatlas && typeof window.gridatlas.navigate === 'function')"

NAV_JS = r"""async ([target, opts, ms]) => {
  const pick = (r) => {
    if (r == null || typeof r !== 'object') return { raw: r === undefined ? 'undefined' : r };
    const o = {}; const c = r.coords || r.position || r.ll || {};
    o.id = r.id ?? r.node_id ?? r.nodeId ?? null;
    o.name = r.name ?? r.label ?? null;
    o.kind = r.kind ?? r.type ?? null;
    o.status = r.status ?? null;
    o.kv = r.kv ?? null;
    o.arrival = r.arrival ? { via: r.arrival.via ?? null, speed: r.arrival.speed ?? null, durationMs: r.arrival.durationMs ?? null } : null;
    o.lat = r.lat ?? r.latitude ?? c.lat ?? (Array.isArray(r.coordinates) ? r.coordinates[1] : null);
    o.lon = r.lon ?? r.lng ?? r.longitude ?? c.lon ?? c.lng ?? (Array.isArray(r.coordinates) ? r.coordinates[0] : null);
    o.error = r.error ? String(r.error.message || r.error) : null;
    try { o.json = JSON.stringify(r, (k, v) => (typeof v === 'number' || typeof v === 'string' || typeof v === 'boolean' || v === null || typeof v === 'object') ? v : undefined).slice(0, 600); } catch (e) { o.json = String(r); }
    return o;
  };
  const timer = new Promise((_, rej) => setTimeout(() => rej(Object.assign(new Error('TIMEOUT: no arrival'), { code: 'TIMEOUT' })), ms));
  try {
    const r = await Promise.race([window.gridatlas.navigate(target, opts), timer]);
    return { ok: true, node: pick(r), href: location.href };
  } catch (e) {
    return { ok: false, code: String((e && (e.code || e.status || e.name)) || ''), name: String((e && e.name) || ''),
             message: String((e && e.message) || e), node: e && e.node ? pick(e.node) : null,
             candidates: e && Array.isArray(e.candidates) ? e.candidates.map((c) => String(c && c.id)).sort() : null, href: location.href };
  }
}"""

CURRENT_JS = r"""async () => {
  const g = window.gridatlas; if (!g) return null;
  let r = null;
  for (const k of ['here', 'current', 'node', 'where']) {
    const v = g[k];
    try { r = typeof v === 'function' ? await v.call(g) : v; } catch (e) { r = null; }
    if (r && typeof r === 'object') break; else r = null;
  }
  if (!r) return null;
  const c = r.coords || r.position || {};
  return { id: r.id ?? r.node_id ?? null, kind: r.kind ?? r.type ?? null, name: r.name ?? r.label ?? null,
           lat: r.lat ?? r.latitude ?? c.lat ?? null, lon: r.lon ?? r.lng ?? r.longitude ?? c.lon ?? c.lng ?? null };
}"""

HANDOFF_JS = r"""async ([to, base]) => {
  const g = window.gridatlas; if (!g) return null;
  if (typeof g.handoff === 'function') { try { const u = await g.handoff({ base: base, app: to }); if (typeof u === 'string' && u) return { via: 'handoff', url: u }; } catch (e) { /* fall through */ } }
  for (const k of ['handoffURL', 'handoffUrl', 'url', 'link']) {
    if (typeof g[k] === 'function') { try { const u = await g[k].call(g, to); if (typeof u === 'string' && u) return { via: k, url: u }; } catch (e) { /* next */ } }
  }
  return { via: 'location', url: location.href };
}"""


class App:
    def __init__(self, name, ctx, page, base):
        self.name, self.ctx, self.page, self.base = name, ctx, page, base

    def nav(self, target, opts=None):
        return self.page.evaluate(NAV_JS, [target, opts or OPTS, ARRIVE_MS])

    def current(self):
        return self.page.evaluate(CURRENT_JS)

    def handoff(self, to, base=None):
        return self.page.evaluate(HANDOFF_JS, [to, base])


def _open(browser, site, name, url, wait_ms=READY_MS):
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True,
                              reduced_motion='reduce')
    ctx.route('**/*', _route(site))
    pg = ctx.new_page()
    pg.errors = []
    pg.on('pageerror', lambda e: pg.errors.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded')
    try:
        pg.wait_for_function(READY_JS, timeout=wait_ms)
        return App(name, ctx, pg, url.split('?')[0].split('#')[0]), None
    except Exception as e:  # noqa: BLE001
        why = f'{name}: window.gridatlas.navigate not exposed at {url} within {wait_ms} ms ({type(e).__name__}); page errors: {pg.errors[:3]}'
        ctx.close()
        return None, why


def _open_pilot(browser, site, extra=''):
    url = site['pilot'] + extra
    app, why = _open(browser, site, 'Drone View', url)
    if not app:
        _missing(why)
    return app


def _open_ga(browser, site, extra=''):
    tried = []
    if GA_MODE in ('auto', 'app') and site['ga_app']:
        app, why = _open(browser, site, 'GridAtlas', site['ga_app'] + extra, READY_MS if GA_MODE == 'app' else min(READY_MS, 20000))
        if app:
            return app
        tried.append(why)
    if GA_MODE in ('auto', 'harness'):
        if site['harness']:
            app, why = _open(browser, site, 'GridAtlas (gridnav-core harness)', site['harness'] + extra)
            if app:
                return app
            tried.append(why)
        else:
            tried.append('no gridnav-core*.js found (HWY_GRIDNAV_CORE) for the harness')
    _missing('GridAtlas side unavailable: ' + ' | '.join(tried))


@pytest.fixture(scope='module')
def apps(browser, site):
    p = _open_pilot(browser, site)
    g = _open_ga(browser, site)
    yield p, g
    for a in (p, g):
        a.ctx.close()


# ---------------------------------------------------------------- helpers
def _ll(node):
    lat, lon = node.get('lat'), node.get('lon')
    if not (isinstance(lat, (int, float)) and isinstance(lon, (int, float))):
        return None
    return float(lat), float(lon)


def _assert_same(a, b, what, ref=None, ref_tol_m=None):
    assert a['ok'], f'Drone View {what}: rejected {a.get("code")} {a.get("message")}'
    assert b['ok'], f'GridAtlas {what}: rejected {b.get("code")} {b.get("message")}'
    na, nb = a['node'], b['node']
    la, lb = _ll(na), _ll(nb)
    assert la, f'Drone View {what}: node has no lat/lon: {na}'
    assert lb, f'GridAtlas {what}: node has no lat/lon: {nb}'
    d = dist_m(*la, *lb)
    assert d <= TOL_M, f'{what}: apps disagree by {d:.3f} m (> {TOL_M} m at R={EARTH_RADIUS_KM} km): DV {la} vs GA {lb}'
    if na.get('id') is not None and nb.get('id') is not None:
        assert str(na['id']) == str(nb['id']), f'{what}: different node id DV {na["id"]!r} vs GA {nb["id"]!r}'
    if na.get('kv') != nb.get('kv'):
        raise AssertionError(f'{what}: different kV DV {na.get("kv")!r} vs GA {nb.get("kv")!r} (null = unknown, never 0)')
    if na.get('kind') and nb.get('kind'):
        assert str(na['kind']).lower() == str(nb['kind']).lower(), f'{what}: different kind DV {na["kind"]!r} vs GA {nb["kind"]!r}'
    if ref is not None:
        dr = dist_m(*la, *ref)
        assert dr <= ref_tol_m, f'{what}: resolved {dr:.1f} m from the reference position {ref} (> {ref_tol_m} m)'
    return na, nb, d


# ---------------------------------------------------------------- contract surface
def test_contract_surface(apps):
    p, g = apps
    for a in (p, g):
        t = a.page.evaluate("() => ({ nav: typeof window.gridatlas.navigate, thenable: (() => { try { const r = window.gridatlas.navigate({lat: 52.2053, lon: 0.1218}, {speed: 'hyper'}); const ok = !!(r && typeof r.then === 'function'); if (ok) r.catch(() => {}); return ok; } catch (e) { return 'throws: ' + e.message; } })() })")
        assert t['nav'] == 'function', f'{a.name}: gridatlas.navigate is {t["nav"]}'
        assert t['thenable'] is True, f'{a.name}: navigate() must return a Promise, got {t["thenable"]}'
    alias = p.page.evaluate("() => !!(window.PILOT && window.PILOT.gridatlas && window.PILOT.gridatlas.navigate === window.gridatlas.navigate)")
    assert alias, 'Drone View: PILOT.gridatlas.navigate must be the same function as window.gridatlas.navigate (node.gridatlas.navigate alias)'
    # let the settle-probe flight above finish before parity cases run
    for a in (p, g):
        a.nav({'lat': 52.2053, 'lon': 0.1218})


# ---------------------------------------------------------------- parity on the same targets
PARITY = [
    # (label, target, reference position or None, tolerance to the reference in m)
    ('substation by name', 'Sundon Substation', SUNDON, 5.0),
    ('substation by name, lower case', 'cottam substation', COTTAM, 5.0),
    ('postcode', 'LU5 6JN', (51.931717, -0.498392), 1.0),
    ('postcode, compact lower case', 'sw1a1aa', (51.501009, -0.141588), 1.0),
    ('OS grid reference, 10 figure', 'TL 03130 27222', SUNDON, 5.0),
    ('OS grid reference, compact 8 figure', 'SU51543036', None, None),
    ('BNG easting, northing', '503130, 227222', SUNDON, 5.0),
    ('lat/lon object', {'lat': 52.2053, 'lon': 0.1218}, (52.2053, 0.1218), 1.0),
    ('lat, lon string', '53.3007, -0.7814', (53.3007, -0.7814), 1.0),
]


@pytest.mark.parametrize('label,target,ref,tol', PARITY, ids=[c[0] for c in PARITY])
def test_same_node_same_place(apps, label, target, ref, tol):
    p, g = apps
    a, b = p.nav(target), g.nav(target)
    _assert_same(a, b, f'{label} {target!r}', ref, tol)


def test_node_id_cross_resolves(apps):
    """The id one app reports for a node navigates the other app to the same node."""
    p, g = apps
    a = p.nav('Sundon Substation')
    assert a['ok'] and a['node'].get('id') is not None, f'Drone View: Sundon has no node id: {a}'
    b = g.nav(a['node']['id'])
    _assert_same(a, b, f'node id {a["node"]["id"]!r} (DV -> GA)')
    c = g.nav('Cottam Substation')
    assert c['ok'] and c['node'].get('id') is not None, f'GridAtlas: Cottam has no node id: {c}'
    d = p.nav(c['node']['id'])
    _assert_same(d, c, f'node id {c["node"]["id"]!r} (GA -> DV)')


def test_arrival_matches_current(apps):
    """The Promise resolves on arrival: the app's current node equals the resolved record."""
    p, g = apps
    for a in (p, g):
        r = a.nav('Walpole Substation')
        assert r['ok'], f'{a.name}: Walpole rejected {r}'
        cur = a.current()
        if cur is None:
            _missing(f'{a.name}: no gridatlas.current / here / node getter to confirm arrival')
        assert _ll(cur) and dist_m(*_ll(cur), *_ll(r['node'])) <= TOL_M, f'{a.name}: current {cur} != arrival {r["node"]}'


# ---------------------------------------------------------------- errors are "unknown", consistently
# (label, target, contract code (CONTRACT.md section 7), must the text say "unknown")
ERRORS = [
    ('unknown postcode', 'ZZ99 9ZZ', 'UNKNOWN_TARGET', True),
    ('unknown name', 'Qwxyzzy Nonexistent Substation', 'UNKNOWN_TARGET', True),
    ('unknown node id', 'sub:does-not-exist', 'UNKNOWN_TARGET', True),
    ('postcode provider down', 'EC1A 1BB', 'UNAVAILABLE', True),          # "unknown, not absent"; never UNKNOWN_TARGET
    ('malformed grid reference', 'TL 123', 'BAD_TARGET', False),
    ('out-of-range coordinate', {'lat': 999, 'lon': 0}, 'OUT_OF_RANGE', False),
    ('ambiguous name', 'Iver Substation', 'AMBIGUOUS', False),            # two OSM sites share the name
]


@pytest.mark.parametrize('label,target,code,says_unknown', ERRORS, ids=[c[0] for c in ERRORS])
def test_errors_unknown_consistently(apps, label, target, code, says_unknown):
    p, g = apps
    res = {}
    for a in (p, g):
        a.nav({'lat': 52.2053, 'lon': 0.1218})          # known spot, so "errors never move the camera" is checkable
        before = a.current()
        r = a.nav(target)
        after = a.current()
        assert 'TIMEOUT' not in str(r.get('code')), f'{a.name} {label}: navigate never settled'
        assert not r['ok'], f'{a.name} {label} {target!r}: resolved {r["node"]} instead of rejecting (every failure is a rejection; never a fallback position)'
        if before and after and _ll(before) and _ll(after):
            assert dist_m(*_ll(before), *_ll(after)) <= TOL_M, f'{a.name} {label}: an error moved the camera {before} -> {after}'
        res[a.name] = r
    ra, rb = res[p.name], res[g.name]
    assert ra['code'] == rb['code'], f'{label} {target!r}: Drone View {ra["code"]} ({ra["message"]}) vs GridAtlas {rb["code"]} ({rb["message"]})'
    assert ra['code'] == code, f'{label} {target!r}: both apps reject {ra["code"]}, contract says {code}'
    for r, n in ((ra, p.name), (rb, g.name)):
        assert r['name'] == 'NavigateError', f'{n} {label}: rejection is {r["name"]!r}, not NavigateError'
        if says_unknown:
            assert re.search('unknown', f'{r["code"]} {r["message"]}', re.I), f'{n} {label}: rejection does not say "unknown": {r["code"]} {r["message"]!r}'
        assert not re.search(r'(^|[^.\d])0(\.0+)?\s*(kv|mw|km|m)\b', r['message'], re.I), f'{n} {label}: zero reported as a fact: {r["message"]!r}'
    if code == 'AMBIGUOUS':
        assert ra['candidates'] and ra['candidates'] == rb['candidates'], f'{label}: candidate ids differ DV {ra["candidates"]} vs GA {rb["candidates"]}'


# ---------------------------------------------------------------- hand-off URLs round-trip both ways
def _params(url):
    u = urlsplit(url)
    q = [(k, v) for k, v in parse_qsl(u.query, keep_blank_values=True) if k not in DROP_PARAMS]
    h = [(k, v) for k, v in parse_qsl(u.fragment, keep_blank_values=True) if k not in DROP_PARAMS]
    return q, h


def _target_url(base_with_query, url):
    """Carry the shared params of `url` onto the other app's base (keeping its harness-only ?ga=)."""
    q, h = _params(url)
    b = urlsplit(base_with_query)
    keep = [(k, v) for k, v in parse_qsl(b.query, keep_blank_values=True) if k in DROP_PARAMS]
    qs = urlencode(keep + q, safe=':/,')
    return f'{b.scheme}://{b.netloc}{b.path}' + (f'?{qs}' if qs else '') + (f'#{urlencode(h, safe=":/,")}' if h else '')


def _open_by_url(browser, site, name, url):
    app, why = _open(browser, site, name, url)
    if not app:
        pytest.fail(f'hand-off: {why}')
    deadline_ms, cur = ARRIVE_MS, None
    step = 500
    while deadline_ms > 0:
        cur = app.current()
        if cur and _ll(cur):
            break
        app.page.wait_for_timeout(step); deadline_ms -= step
    return app, cur


@pytest.mark.parametrize('direction', ['DV->GA->DV', 'GA->DV->GA'])
def test_handoff_round_trip(browser, site, apps, direction):
    p, g = apps
    first, second = (p, g) if direction.startswith('DV') else (g, p)
    other_base = {p.name: site['pilot'], g.name: g.base}
    r = first.nav('Sundon Substation')
    assert r['ok'], f'{first.name}: Sundon rejected {r}'
    h1 = first.handoff('pilot' if second is p else 'gridatlas', other_base[second.name])
    assert h1 and h1['url'], f'{first.name}: no hand-off URL'
    q, h = _params(h1['url'])
    assert q or h, f'{first.name}: hand-off URL carries no place ({h1["via"]}: {h1["url"]})'
    url2 = h1['url'] if (h1['via'] != 'location' and urlsplit(h1['url']).path == urlsplit(other_base[second.name]).path) else _target_url(other_base[second.name], h1['url'])
    b, cur_b = _open_by_url(browser, site, second.name + ' (hand-off)', url2)
    try:
        assert cur_b and _ll(cur_b), f'{second.name}: opened {url2} but never reported a current node'
        d = dist_m(*_ll(r['node']), *_ll(cur_b))
        assert d <= TOL_M, f'{direction} leg 1: {second.name} landed {d:.3f} m from {first.name} ({url2})'
        if r['node'].get('id') is not None and cur_b.get('id') is not None:
            assert str(r['node']['id']) == str(cur_b['id']), f'{direction} leg 1: node id {r["node"]["id"]!r} -> {cur_b["id"]!r}'
        h2 = b.handoff('pilot' if first is p else 'gridatlas', other_base[first.name])
        url3 = h2['url'] if (h2['via'] != 'location' and urlsplit(h2['url']).path == urlsplit(other_base[first.name]).path) else _target_url(other_base[first.name], h2['url'])
    finally:
        b.ctx.close()
    c, cur_c = _open_by_url(browser, site, first.name + ' (hand-back)', url3)
    try:
        assert cur_c and _ll(cur_c), f'{first.name}: opened {url3} but never reported a current node'
        d = dist_m(*_ll(r['node']), *_ll(cur_c))
        assert d <= TOL_M, f'{direction} leg 2: round trip drifted {d:.3f} m ({url3})'
        if r['node'].get('id') is not None and cur_c.get('id') is not None:
            assert str(r['node']['id']) == str(cur_c['id']), f'{direction} leg 2: node id {r["node"]["id"]!r} -> {cur_c["id"]!r}'
    finally:
        c.ctx.close()


# ---------------------------------------------------------------- real motion: a hyper flight arrives in both apps
def test_hyper_flight_arrives(browser, site, apps):
    """Without reduced motion: Sundon -> Cottam (~160 km) at speed 'hyper' resolves on arrival in both apps, the
    durations agree (one flight profile, GRIDNAV.flightDurationMs, capped at 3 x 1.2 s) and the arrival points agree."""
    p, g = apps
    out = {}
    for a in (p, g):
        a.page.emulate_media(reduced_motion='no-preference')
        try:
            a.nav('Sundon Substation')
            r = a.nav('Cottam Substation', {'speed': 'hyper', 'via': 'arc'})
        finally:
            a.page.emulate_media(reduced_motion='reduce')
        assert r['ok'], f'{a.name}: hyper flight rejected {r}'
        arr = r['node'].get('arrival') or {}
        assert arr.get('speed') in (None, 'hyper'), f'{a.name}: arrival.speed {arr.get("speed")!r}'
        if arr.get('durationMs') is not None:
            assert 0 < arr['durationMs'] <= 3600, f'{a.name}: hyper flight took {arr["durationMs"]} ms (base 1.2 s, cap 3.6 s)'
        out[a.name] = r
    _assert_same(out[p.name], out[g.name], 'hyper flight Sundon -> Cottam', COTTAM, 5.0)
    da, db = ((out[n]['node'].get('arrival') or {}).get('durationMs') for n in (p.name, g.name))
    if da is not None and db is not None:
        assert abs(da - db) <= 50, f'hyper flight: durations differ DV {da} ms vs GA {db} ms (one flight profile in gridnav-core.js)'
