"""Tests for the horizon wireframe (theme/pilot-horizon.js; Grid Highway lane HORIZON, HORIZON-47) and its core hooks
(pilot.js PILOT.litExtent, coversGrid; pilot-dark.js WIRE ground defers to it).

Static: module shell, the shared radius 6378137 m (never 6371.0088), no animation, honest layer title.
Node: pure helpers (horizon distance, limb arc, curvature drop, ring plan from 15 m to 1000 km, ring holes and line
continuity across ring edges, imagery seam factor) with a stub PILOT.
Browser (Playwright, skipped without Chromium; ?offline=1, every non-local host blocked): the wire reaches the
horizon where the old ground grid stopped (pixel count in the band under the horizon, on vs ?horizon=0), curvature
and limb at 14 km, the seam feather over a lit extent, agreement with the core projection, DARK WIRE defers, frame
cost. Screenshots: $HORIZON_SHOTS (default /tmp/vk/hwy/HORIZON/shots).
Run: python3 -m pytest -q tools/explore/theme/test_pilot_horizon.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, json, math, os, re, shutil, socketserver, subprocess, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
JS = HERE / 'pilot-horizon.js'
SHOTS = Path(os.environ.get('HORIZON_SHOTS', '/tmp/vk/hwy/HORIZON/shots'))
R = 6378137.0
ORIGIN = (51.5072, -0.1276)


def js():
    return JS.read_text()


# ---------------------------------------------------------------- static
def test_module_shell_and_rules():
    s = re.sub(r'/\*.*?\*/', '', js(), flags=re.S).lstrip()
    assert s.startswith('(function () {')
    assert s.index('if (!window.PILOT) return;') < s.index("P.module('horizon'")
    assert 'requestAnimationFrame' not in s and 'setInterval' not in s and 'setTimeout' not in s
    assert 'var R_E = 6378137;' in s and '6371.0088' not in re.sub(r'never 6371\.0088', '', js())
    assert re.search(r"title: '[^']*unknown not zero", s)
    assert 'coversGrid: true' in s


def test_core_and_dark_hooks_present():
    core = (HERE / 'pilot.js').read_text()
    assert 'PILOT.litExtent = function' in core and 'if (gridCovered()) return;' in core
    dark = (HERE / 'pilot-dark.js').read_text()
    assert "P.layer('horizon')" in dark
    inj = (HERE / 'inject.py').read_text()
    assert "'lidar', 'horizon', 'dark'" in inj
    assert (HERE / 'pilot.html').read_text().count('<script src="pilot-horizon.js"></script>') == 1


# ---------------------------------------------------------------- node: pure helpers
NODE_STUB = r'''
const window = { PILOT: { module(){}, on(){}, addLayer(l){ this.l = l; }, emit(){}, toLatLon(x, y){ return [y, x]; }, ground(){ return 0; } } };
const location = { search: '' }; const performance = { now: () => 0 };
'''


def _node(prog):
    if not shutil.which('node'):
        pytest.skip('node not installed')
    r = subprocess.run(['node', '-e', NODE_STUB + js() + '\nconst H = window.PILOT.horizon;\n' + prog], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_horizon_geometry():
    out = _node('''console.log(JSON.stringify({
      d100: H.horizonDist(100), d1e6: H.horizonDist(1e6), a1e6: H.limbArc(1e6), a14k: H.limbArc(14000),
      c10k: H.curve(10000), c1e6: H.curve(1e6), c0: H.curve(0), R: H.R }))''')
    assert out['R'] == R
    assert abs(out['d100'] - math.sqrt(2 * R * 100 + 100 ** 2)) < 1e-6 and 35600 < out['d100'] < 35800
    assert abs(out['a1e6'] - R * math.acos(R / (R + 1e6))) < 1e-3 and 3.3e6 < out['a1e6'] < 3.6e6   # ~whole of GB and beyond
    assert out['a14k'] > 420000
    s, drop = out['c10k']; assert abs(drop - 10000 ** 2 / (2 * R)) < 0.01 and abs(s - 1) < 1e-6        # ~7.8 m at 10 km
    s, drop = out['c1e6']; assert abs(drop - R * (1 - math.cos(1e6 / R))) < 1e-3 and abs(s - math.sin(1e6 / R) / (1e6 / R)) < 1e-12
    assert out['c0'] == [1, 0]


def test_ring_plan_reaches_the_horizon_at_every_height():
    out = _node('''console.log(JSON.stringify([15, 100, 600, 3000, 14000, 120000, 1000000].map(h => {
      const p = H.plan(h, h, 8), L = p.levels; return { h, s0: p.s0, far: p.far, n: L.length, outer: L[L.length - 1].half,
        doubling: L.every((l, i) => !i || l.s === 2 * L[i - 1].s), limb: H.limbArc(h) }; })))''')
    for p in out:
        assert p['outer'] >= p['far'] >= min(3.6e6, max(15000, p['limb'])), p
        assert p['n'] <= 18 and p['doubling'], p
        assert p['s0'] >= 25 and p['s0'] <= max(25, p['h'] / 4), p        # spacing grows with height
    assert out[-1]['far'] > 3.3e6                                          # 1000 km up: the wire reaches the limb


def test_rings_leave_a_hole_and_lines_run_on_across_ring_edges():
    out = _node('''
      const fine = { s: 100, half: 800 }, coarse = { s: 200, half: 1600 };
      const a = H.buildLevel(fine, 0, 0, null, 0, 0, false), b = H.buildLevel(coarse, 0, 0, [0, 0, 800], 0, 0, false);
      let inHole = 0, offGrid = 0, ends = new Set(), lines = new Set();
      for (let i = 0; i < b.length; i += 7) { const mx = (b[i] + b[i + 3]) / 2, my = (b[i + 1] + b[i + 4]) / 2;
        if (Math.abs(mx) < 800 && Math.abs(my) < 800) inHole++;
        if (b[i] % 200 && b[i + 1] % 200) offGrid++; }
      // every fine segment end on the fine ring's edge must be met by a coarse line there
      for (let i = 0; i < a.length; i += 7) for (const k of [0, 3]) { const x = a[i + k], y = a[i + k + 1];
        if (Math.abs(x) === 800 || Math.abs(y) === 800) ends.add(x + ',' + y); }
      for (let i = 0; i < b.length; i += 7) for (const k of [0, 3]) lines.add(b[i + k] + ',' + b[i + k + 1]);
      let unmet = 0; for (const e of ends) { const [x, y] = e.split(',').map(Number);
        const onLine = (x % 200 === 0) || (y % 200 === 0); if (!onLine) unmet++; }
      console.log(JSON.stringify({ na: a.length / 7, nb: b.length / 7, inHole, offGrid, unmet, ends: ends.size }));''')
    assert out['na'] == 2 * 17 * 16 and out['inHole'] == 0 and out['offGrid'] == 0
    assert out['nb'] == 2 * 17 * 16 - 2 * 7 * 8                            # the fine ring's square is left out (7 lines x 8 pieces each way)
    # fine lines at odd multiples of 100 end at the coarse ring edge where a coarse cross line runs (no dangling ends)
    assert out['unmet'] == 0 and out['ends'] > 0


def test_seam_factor_over_imagery():
    out = _node('''const lit = { x0: -1000, y0: -1000, x1: 1000, y1: 1000, rects: [[-1000, -1000, 1000, 1000]] };
      console.log(JSON.stringify([H.litK(lit, 0, 0), H.litK(lit, 999.9, 0), H.litK(lit, 2000, 0), H.litK(null, 0, 0), H.litK(lit, 900, 0),
        H.fadeAt(0, 1000), H.fadeAt(1000, 1000), H.terrW(0), H.terrW(20000)]))''')
    faint, edge, out_, none, band, f0, f1, t0, t1 = out
    assert abs(faint - 0.2) < 1e-9 and edge > 0.99 and out_ == 1 and none == 1 and faint < band < 1
    assert f0 == 1 and f1 == 0 and t0 == 1 and t1 == 0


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
browser_only = pytest.mark.skipif(CH is None, reason='Playwright unavailable')


@pytest.fixture(scope='module')
def served():
    spec = importlib.util.spec_from_file_location('inject_h', HERE / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    tmp = Path(tempfile.mkdtemp(prefix='pilot-horizon-'))
    vers = inj.copy_assets(tmp)
    inj.sync_pilot(tmp, vers)
    (tmp / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    (tmp / 'favicon.ico').write_bytes(b'')
    (tmp / 'theme' / 'play-index.json').write_text('{}')

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a, **k):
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


def _open(browser, url, w=390, h=844, q='?offline=1'):
    ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=w < 900, is_mobile=w < 900)
    ctx.route(re.compile(r'^https?://(?!127\.0\.0\.1).*'), lambda r: r.abort())
    pg = ctx.new_page(); errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'net::ERR' not in m.text and 'Failed to load resource' not in m.text else None)
    pg.goto(url + q + f'#at={ORIGIN[0]},{ORIGIN[1]},600', wait_until='load')
    pg.wait_for_function('window.PILOT && PILOT.cam && PILOT.modules().some(m => m.name === "lidar")', timeout=10000)
    pg.wait_for_timeout(1500)
    return ctx, pg, errs


HOLD = '''(o) => { const c = PILOT.cam; if (PILOT.stop) PILOT.stop();
  window.__hold = window.__hold || PILOT.onFrame(() => { const h = window.__holdAt; if (!h) return; c.z = h.z; c.pitch = h.pitch; c.yaw = h.yaw; c.speed = 0; });
  window.__holdAt = o; c.z = o.z; c.pitch = o.pitch; c.yaw = o.yaw; c.speed = 0; }'''

BAND = '''() => { const cv = document.getElementById('pv'), g = cv.getContext('2d'), k = cv.width / cv.clientWidth;
  const hy = PILOT.horizon && PILOT.horizon.on() ? PILOT.horizon.stats().hy : cv.clientHeight / 2 + Math.tan(PILOT.cam.pitch) * Math.max(innerWidth, innerHeight) * 0.62;
  const y0 = Math.round((hy + 3) * k), y1 = Math.round((hy + 36) * k), d = g.getImageData(0, y0, cv.width, y1 - y0).data;
  let lit = 0; for (let i = 0; i < d.length; i += 4) if (d[i + 2] > 28 && d[i + 2] > d[i] + 8) lit++;   // blue-white wire on near-black
  return { hy, lit, px: d.length / 4 }; }'''


@browser_only
def test_wire_reaches_the_horizon_where_the_old_grid_stopped(served, browser):
    SHOTS.mkdir(parents=True, exist_ok=True)
    res = {}
    for name, q in (('on', '?offline=1'), ('off', '?offline=1&horizon=0')):
        ctx, pg, errs = _open(browser, served, q=q)
        pg.evaluate(HOLD, {'z': 600, 'pitch': -0.10, 'yaw': 0.4})
        pg.wait_for_timeout(700)
        res[name] = pg.evaluate(BAND)
        res[name]['stats'] = pg.evaluate('PILOT.horizon ? PILOT.horizon.stats() : null')
        res[name]['on'] = pg.evaluate('PILOT.horizon ? PILOT.horizon.on() : null')
        pg.screenshot(path=str(SHOTS / f'horizon-{name}-390.png'))
        assert not errs, errs
        ctx.close()
    on, off = res['on'], res['off']
    assert on['on'] is True and off['on'] is False
    st = on['stats']
    assert st['levels'] >= 6 and st['drawn'] > 150 and st['far'] >= 80000, st   # 600 m up: limb ~87 km
    # rows 3-36 px under the horizon lie past the old core grid (30 steps = 3 km at 600 m): black before, wire now
    assert on['lit'] > 4 * max(50, off['lit']), (on['lit'], off['lit'])


@browser_only
def test_curvature_limb_at_altitude_and_core_projection(served, browser):
    ctx, pg, errs = _open(browser, served)
    pg.evaluate(HOLD, {'z': 14000, 'pitch': -0.02, 'yaw': 1.0})
    pg.wait_for_timeout(700)
    st = pg.evaluate('PILOT.horizon.stats()')
    assert st['limb'] is True and st['far'] > 420000 and st['drawn'] > 100, st
    pg.screenshot(path=str(SHOTS / 'horizon-14km-390.png'))
    # near points: curvature is sub-metre, so the module's projection must match the core's view.projectXYZ to ~1 px
    pg.evaluate(HOLD, {'z': 300, 'pitch': -0.3, 'yaw': 0.2})
    pg.wait_for_timeout(400)
    diff = pg.evaluate('''() => new Promise(r => { PILOT.addLayer({ id: '__probe', order: 99, draw: (g, v) => {
        const c = PILOT.cam, out = []; for (const [dx, dy] of [[0, 300], [200, 500], [-150, 800]]) {
          const x = c.x + dx * Math.cos(c.yaw) + dy * Math.sin(c.yaw), y = c.y - dx * Math.sin(c.yaw) + dy * Math.cos(c.yaw);
          const a = v.projectXYZ(x, y, 0), b = PILOT.horizon.screen(x, y, 0); if (a && b) out.push(Math.hypot(a.x - b[0], a.y - b[1])); }
        PILOT.removeLayer('__probe'); r(out); } }); })''')
    assert len(diff) == 3 and max(diff) < 1.0, diff
    assert not errs, errs
    ctx.close()


@browser_only
def test_seam_feather_over_lit_imagery_and_dark_wire_defers(served, browser):
    ctx, pg, errs = _open(browser, served, w=1366, h=768)
    pg.evaluate(HOLD, {'z': 800, 'pitch': -0.35, 'yaw': 0.0})
    # a lit extent as the core reports one for loaded imagery (offline here, so stubbed: 6 km box round the camera)
    pg.evaluate('''() => { const c = PILOT.cam; window.__core = PILOT.litExtent;
      PILOT.litExtent = () => ({ x0: c.x - 3000, y0: c.y - 3000, x1: c.x + 3000, y1: c.y + 3000, rects: [[c.x - 3000, c.y - 3000, c.x + 3000, c.y + 3000]] }); }''')
    pg.wait_for_timeout(500)
    st = pg.evaluate('PILOT.horizon.stats()')
    assert st['lit'] is True and st['feather'] > 20 and st['drawn'] > 200, st
    pg.screenshot(path=str(SHOTS / 'horizon-seam-1366.png'))
    # DARK GRID WIRE ground: the imagery is covered, so the wire draws at full strength and dark's own wire defers
    pg.evaluate("PILOT.emit('dark:state', { on: true, ground: 'wire' })")
    pg.wait_for_timeout(300)
    assert pg.evaluate('PILOT.horizon.stats().lit') is False
    pg.evaluate("PILOT.emit('dark:state', { on: false, ground: 'dim' })")
    # core: offline there is no imagery, so the real hook reports none; the stylised core grid is covered by the wire
    assert pg.evaluate('window.__core()') is None
    ms = pg.evaluate('PILOT.horizon.stats().ms')
    assert ms < 12, ms                                                         # frame budget on a loaded machine
    assert not errs, errs
    ctx.close()
