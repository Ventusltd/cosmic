"""Tests for the horizon wireframe (theme/pilot-horizon.js; Grid Highway lane HORIZON, HORIZON-47; v2 lane A6 for the
scope's WP18) and its core hooks (pilot.js PILOT.litExtent, coversGrid; pilot-dark.js WIRE ground defers to it).

Static: module shell, the shared radius 6378137 m (never 6371.0088), no animation, honest layer title.
Node, a stub PILOT: pure helpers (horizon distance, limb arc, curvature drop, ring plan from 15 m to 1000 km, ring
holes and line continuity across ring edges, imagery seam factor); and the layer drawn into a recording context at the
owner's hover of 6 December 2026 (178 m above ground): the wire under the horizon in four headings with no imagery,
a small lit box and a wide one; terrain asked for only inside the camera's zone or the imagery's box; the far wire
level with the ground under the camera; nothing worked out again at rest, no gradient made twice; 'view:compose'.
Node, the page's own modules: test_pilot_horizon_hover.mjs on the headless harness (lane A2), when the harness is in
the tree or PILOT_HEADLESS points at one: four headings in each view, terrain tiles asked for, the recording's turn.
Browser (Playwright, skipped without Chromium; every non-local host blocked or answered from a fixture): the wire
reaches the horizon where the old ground grid stopped (pixel count in the band under the horizon, on vs ?horizon=0),
curvature and limb at 14 km, the seam feather over a lit extent, agreement with the core projection, DARK WIRE
defers, frame cost; ink on the canvas toward four headings at a hover in Satellite (tiles served, and blocked), Grid
Highway and Map; and, with HORIZON_AB_BASE=<an older pilot-horizon.js>, frame times at the hover before and after
through the phone-budget harness (test_pilot_hwy_perf.py). Screenshots: $HORIZON_SHOTS (default /tmp/vk/hwy/HORIZON/shots).
Run: python3 -m pytest -q tools/explore/theme/test_pilot_horizon.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, json, math, os, re, shutil, socketserver, struct, subprocess, tempfile, threading, zlib
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
JS = HERE / 'pilot-horizon.js'
SHOTS = Path(os.environ.get('HORIZON_SHOTS', '/tmp/vk/hwy/HORIZON/shots'))
R = 6378137.0
ORIGIN = (51.5072, -0.1276)
HOVER = (52.05979, -0.47828, 178)   # where Fly here left the owner on 6 December 2026: 178 m above ground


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
    assert "P.on('view:compose'" in s, 'the Grid Highway view (pilot-view.js) says imagery off through view:compose'
    assert s.count('createLinearGradient') == 1 and 'LB.grad' in s, 'one gradient call, kept'
    assert '.sort(' not in s and '.map(function (p)' not in s, 'no per-frame sort or mapped arrays in the draw path'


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


def test_terrain_zone_follows_the_height():
    out = _node("""console.log(JSON.stringify({ z: [15, 178, 250, 600, 900, 2999, 14000].map(a => H.terrZone(a)), flat: H.FLAT_AGL,
      w: [H.terrW(0), H.terrW(20000), H.terrW(2400, H.terrZone(178)), H.terrW(4000, H.terrZone(178)), H.terrW(3000, H.terrZone(178))] }))""")
    z = out['z']
    assert z[0] == z[1] == z[2] and z[1][0] == 2500 and abs(z[1][1] - 2500 * 14 / 9) < 1e-6      # low: 2.5 km, eased out by 3.9 km
    assert z[3][0] == 6000 and z[4] == [9000, 14000] and z[5] == z[6] == [9000, 14000]             # ten times the height, at most 9 km
    assert out['flat'] == 3000
    w0, w20, near, far, mid = out['w']
    assert w0 == 1 and w20 == 0 and near == 1 and far == 0 and 0 < mid < 1


# The layer drawn at a pose with a stub PILOT and a recording context. Options (JSON): agl, hdg (degrees), pitch
# (radians), gz (constant ground, m), hills (relief amplitude, m), lit ([x0, y0, x1, y1] box of imagery in metres round the
# camera, as 3 x 3 tiles), w, h, frames, warm (frames before counting), turn (degrees a frame), drift (metres a frame),
# speed (m/s over the ground, as the core reports it), events ([[name, data], ...]).
DRAW = r"""
function draw(o) {
  const RAD = Math.PI / 180, W = o.w || 390, Hh = o.h || 844, F = Math.max(W, Hh) * 0.62, lat0 = 52.05979, lon0 = -0.47828, kx = 111320 * Math.cos(lat0 * RAD);
  const gnd = (la, lo) => { const x = (lo - lon0) * kx, y = (la - lat0) * 111320; return (o.gz || 0) + (o.hills ? o.hills * Math.sin(x / 800 + 0.7) * Math.cos(y / 1100 - 0.4) : 0); };
  let lit = null; if (o.lit) { const b = o.lit, rects = []; for (let j = 0; j < 3; j++) for (let i = 0; i < 3; i++) rects.push([b[0] + (b[2] - b[0]) * i / 3, b[1] + (b[3] - b[1]) * j / 3, b[0] + (b[2] - b[0]) * (i + 1) / 3, b[1] + (b[3] - b[1]) * (j + 1) / 3]);
    lit = { x0: b[0], y0: b[1], x1: b[2], y1: b[3], rects }; }
  const bus = {}, asked = [], R = { strokes: 0, fills: 0, grads: 0, reused: 0, frames: 0, ground: 0 };
  let layer = null, t = 5000, path = [], calls = [];
  const P = { module() {}, on(n, f) { (bus[n] = bus[n] || []).push(f); }, emit(n, d) { (bus[n] || []).forEach(f => f(d)); }, addLayer(l) { layer = l; return l; }, setLayerVisible() {}, cam: {},
    toLatLon: (x, y) => [lat0 + y / 111320, lon0 + x / kx], fromLatLon: (la, lo) => [(lo - lon0) * kx, (la - lat0) * 111320],
    ground(la, lo) { R.ground++; asked.push([(lo - lon0) * kx, (la - lat0) * 111320]); return gnd(la, lo); },
    litExtent: () => lit ? { x0: lit.x0, y0: lit.y0, x1: lit.x1, y1: lit.y1, rects: lit.rects.map(r => r.slice()) } : null };
  const ctx = { window: { PILOT: P }, location: { search: '' }, performance: { now: () => t } };
  require('vm').createContext(ctx); require('vm').runInContext(SRC, ctx);
  const g = { save() {}, restore() {}, beginPath() { path = []; }, moveTo(x, y) { path.push('M', x, y); }, lineTo(x, y) { path.push('L', x, y); }, closePath() { path.push('Z'); }, fillRect() {},
    stroke() { R.strokes++; calls.push(['stroke', g.strokeStyle, g.lineWidth, path.slice()]); }, fill() { R.fills++; calls.push(['fill', typeof g.fillStyle === 'string' ? g.fillStyle : 'gradient', 0, path.slice()]); },
    createLinearGradient() { R.grads++; return { addColorStop() {} }; } };
  (o.events || []).forEach(e => P.emit(e[0], e[1]));
  const g0 = gnd(lat0, lon0), v = { w: W, h: Hh, f: F, lod: 0, cam: { lat: lat0, lon: lon0, alt: o.agl + g0, agl: o.agl, hdg: o.hdg || 0, pitch: o.pitch == null ? -0.27 : o.pitch, speed: o.speed || 0 } };
  const warm = o.warm || 0, n = o.frames || 1;
  for (let i = 0; i < warm + n; i++) {
    if (i === warm) { R.strokes = R.fills = R.grads = R.ground = 0; asked.length = 0; }
    t += 1000 / 60; calls = [];
    if (i >= warm && o.turn) v.cam.hdg = (o.hdg || 0) + (i - warm) * o.turn;
    if (i >= warm && o.drift) v.cam.lat = lat0 + (i - warm) * o.drift / 111320;
    layer.draw(g, v, t);
    if (i >= warm) { R.frames++; if (P.horizon.stats().reused) R.reused++; }
  }
  const st = P.horizon.stats(), hy = Hh / 2 + Math.tan(v.cam.pitch) * F, band = [0, 0, 0], low = [0, 0, 0], styles = {};
  for (const c of calls) { if (c[0] !== 'stroke' || c[2] !== 1) continue; styles[c[1]] = 1; const p = c[3];
    for (let i = 0; i + 5 < p.length; i += 6) { const mx = (p[i + 1] + p[i + 4]) / 2, my = (p[i + 2] + p[i + 5]) / 2; if (mx < 0 || mx >= W) continue;
      const k = Math.min(2, Math.floor(mx * 3 / W)); if (my >= hy + 3 && my < hy + 36) band[k]++; else if (my >= hy + 36 && my < Hh) low[k]++; } }
  const tiles = new Set(), far = { n: 0, max: 0 }, zone = P.horizon.terrZone ? P.horizon.terrZone(o.agl) : [9000, 14000];
  for (const [x, y] of asked) { const d = Math.hypot(x, y); if (d > far.max) far.max = d;
    const la = lat0 + y / 111320, lo = lon0 + x / kx, r = la * RAD; tiles.add(Math.floor((lo + 180) / 360 * 4096) + '/' + Math.floor((1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * 4096));
    if (d > zone[1] + 1e-6 && !(lit && x >= lit.x0 && x <= lit.x1 && y >= lit.y0 && y <= lit.y1)) far.n++; }
  return { stat: st, hy, band, low, counts: R, tiles: tiles.size, far, styles: Object.keys(styles), calls: o.keep ? calls : undefined };
}
"""


def _draw(prog):
    if not shutil.which('node'):
        pytest.skip('node not installed')
    code = 'const SRC = ' + json.dumps(js()) + ';\n' + DRAW + '\n' + prog
    r = subprocess.run(['node', '-e', code], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout)


LIT_SMALL = [-1854, -813, 402, 1443]      # the 3 x 3 window of the live build at this hover, facing west (2.26 km square)
LIT_WIDE = [-6366, -6833, 8673, 8204]     # with a wide cover round the camera (pkg/B06: 15 km square)


def test_wire_under_the_horizon_in_four_headings_at_the_hover():
    """Owner, 6 December 2026: at a hover 178 m up the ground must carry something to the horizon in every heading."""
    out = _draw("""const res = {};
      for (const [name, lit] of [['none', null], ['small', %s], ['wide', %s]]) for (const hdg of [0, 90, 180, 270]) for (const pitch of [-0.27, 0, 0.3]) {
        const r = draw({ agl: 178, hdg, pitch, lit }); res[name + ' ' + hdg + ' ' + pitch] = { band: r.band, low: r.low, drawn: r.stat.drawn, lit: r.stat.lit, feather: r.stat.feather, limb: r.stat.limb, hy: r.hy }; }
      console.log(JSON.stringify(res))""" % (json.dumps(LIT_SMALL), json.dumps(LIT_WIDE)))
    assert len(out) == 36
    for k, r in out.items():
        assert r['limb'] is True and r['drawn'] >= 150, (k, r)
        assert min(r['band']) >= 3, f'{k}: wire in the 33 px under the horizon, by third of the width: {r["band"]}'
        if not k.endswith(' 0.3'):   # tipped up to the stop the lower ground is a strip 230 px tall
            assert min(r['low']) >= 8, f'{k}: wire below that: {r["low"]}'
        assert r['lit'] is (not k.startswith('none')) and (r['feather'] >= 20) is (not k.startswith('none')), (k, r)
    # the horizon row itself: 33 percent down the screen on arrival, half way when level, 69 percent at the look-up stop
    assert [round(100 * out[f'none 270 {p}']['hy'] / 844) for p in (-0.27, 0, 0.3)] == [33, 50, 69]


def test_terrain_is_asked_for_only_where_it_is_wanted():
    """Never a second download just to fill the view: before v2 the wire asked for heights out to 14 km at every height
    (22 terrain tiles at this hover; the imagery needs 2). Now: inside the imagery's box, and round the camera out to
    ten times its height, a zone that widens only while the camera stays."""
    out = _draw("""console.log(JSON.stringify({
      none: draw({ agl: 178, hdg: 339, gz: 30, frames: 600 }), small: draw({ agl: 178, hdg: 275, gz: 30, lit: %s, frames: 600 }),
      wide: draw({ agl: 178, hdg: 339, gz: 30, lit: %s, frames: 600 }),
      star: draw({ agl: 900, hdg: 0, pitch: -0.49, gz: 30, frames: 60 }), stay: draw({ agl: 900, hdg: 0, pitch: -0.49, gz: 30, frames: 780 }),
      dive: draw({ agl: 900, hdg: 0, pitch: -0.49, gz: 30, frames: 180, speed: 950 }),
      high: draw({ agl: 3500, hdg: 0, pitch: -0.6, gz: 30, lit: %s, frames: 60 }) }))""" % (json.dumps(LIT_SMALL), json.dumps(LIT_WIDE), json.dumps(LIT_WIDE)))
    n, s, w, star, stay, dive, high = (out[k] for k in ('none', 'small', 'wide', 'star', 'stay', 'dive', 'high'))
    for name, r in (('none', n), ('small', s), ('wide', w), ('star', star), ('stay', stay), ('dive', dive)):
        assert r['far']['n'] == 0, f'{name}: {r["far"]["n"]} heights asked for past the terrain zone and outside the imagery'
    low = 2500 * 14 / 9
    assert n['tiles'] <= 6 and s['tiles'] <= 6, (n['tiles'], s['tiles'])                 # was 22
    assert n['far']['max'] <= low + 1
    assert w['far']['max'] > 6000, 'inside the imagery the wire sits on the imagery\'s own terrain'
    # 900 m up: one second after arriving the zone has widened by under 1 km; a camera that stays gets the full 9 to 14 km
    # within 13 s; one that passes at 950 m/s never widens it (the dive of an arrival must not ask for a wide disc)
    assert star['far']['max'] <= (2500 + 800 * 1.1) * 14 / 9 + 1, star['far']
    assert 12000 < stay['far']['max'] <= 14000 + 1, stay['far']
    assert dive['far']['max'] <= low + 1 and dive['tiles'] <= 6, (dive['far'], dive['tiles'])
    for name, r in (('none', n), ('small', s), ('wide', w)):                             # ten seconds at rest
        assert r['counts']['ground'] / 10 < 3000, f'{name}: {r["counts"]["ground"] / 10:.0f} terrain lookups a second (was 47,000 with imagery)'
    assert high['counts']['ground'] == 0 and high['stat']['datum'] == 0, 'above 3 km the wire is flat at sea level, as the imagery'


def test_far_wire_is_level_with_the_ground_under_the_camera():
    """Past the terrain range the wire is drawn level with the ground under the camera (unknown, not zero): over land
    300 m up it must draw exactly as it does at sea level, not as if the far land were 300 m lower."""
    out = _draw("""const a = draw({ agl: 178, hdg: 275, pitch: 0, gz: 0, keep: true }), b = draw({ agl: 178, hdg: 275, pitch: 0, gz: 300, keep: true });
      let worst = 0, same = a.calls.length === b.calls.length;
      for (let i = 0; same && i < a.calls.length; i++) { const p = a.calls[i][3], q = b.calls[i][3]; if (p.length !== q.length || a.calls[i][1] !== b.calls[i][1]) { same = false; break; }
        for (let k = 0; k < p.length; k++) if (typeof p[k] === 'number') worst = Math.max(worst, Math.abs(p[k] - q[k])); }
      const hills = draw({ agl: 178, hdg: 275, pitch: 0, gz: 300, hills: 60, lit: %s });
      console.log(JSON.stringify({ same, worst, calls: a.calls.length, datum: [a.stat.datum, b.stat.datum, hills.stat.datum], band: hills.band, low: hills.low, far: hills.far }))""" % json.dumps(LIT_SMALL))
    assert out['same'] and out['calls'] >= 10 and out['worst'] < 1e-3, out   # the same picture, to a thousandth of a pixel
    assert out['datum'][:2] == [0, 300] and abs(out['datum'][2] - 300) < 60, out['datum']
    assert min(out['band']) >= 3 and min(out['low']) >= 8 and out['far']['n'] == 0, out   # over relief: still to the horizon, still no far lookups


def test_nothing_is_worked_out_again_while_the_camera_holds_still():
    """Lightweight: at rest the rings, the paths, the limb and its gradient are drawn from memory (PERF fix 4 and more)."""
    out = _draw("""console.log(JSON.stringify({
      rest: draw({ agl: 178, hdg: 339, gz: 30, lit: %s, warm: 30, frames: 60 }).counts,
      drift: draw({ agl: 178, hdg: 339, gz: 30, warm: 30, frames: 60, drift: 0.0005 }).counts,
      turn: draw({ agl: 178, hdg: 0, gz: 30, lit: %s, warm: 30, frames: 60, turn: 0.5 }).counts,
      moving: draw({ agl: 178, hdg: 0, gz: 30, warm: 30, frames: 60, drift: 2 }).counts }))""" % (json.dumps(LIT_SMALL), json.dumps(LIT_SMALL)))
    rest, drift, turn, moving = out['rest'], out['drift'], out['turn'], out['moving']
    assert rest['grads'] == 0 and turn['grads'] == 0 and drift['grads'] == 0, 'createLinearGradient at most once in 60 steady frames'
    assert rest['reused'] >= 50 and rest['frames'] == 60, rest            # a few frames rebuild one ring (terrain still arriving)
    assert drift['reused'] >= 50, f'a hover drifting 0.5 mm a frame is still at rest: {drift}'
    assert turn['reused'] <= 1 and moving['reused'] <= 1, 'a turn or a move must redraw the wire (the first frame has not moved yet)'
    for r in (rest, drift, turn, moving):
        assert r['strokes'] >= 60 * 8, 'the wire is stroked every frame'
    assert rest['ground'] < 60 * 50 and turn['ground'] < 60 * 50, (rest['ground'], turn['ground'])   # before: about 800 a frame


def test_view_compose_imagery_off_draws_the_full_wire():
    out = _draw("""const lit = %s;
      const sat = draw({ agl: 178, hdg: 275, lit }), off = draw({ agl: 178, hdg: 275, lit, events: [['view:compose', { imagery: 'off' }]] }),
            back = draw({ agl: 178, hdg: 275, lit, events: [['view:compose', { imagery: 'off' }], ['view:compose', { imagery: 'full' }]] }),
            dark = draw({ agl: 178, hdg: 275, lit, events: [['dark:state', { on: true, ground: 'wire' }]] });
      console.log(JSON.stringify([sat, off, back, dark].map(r => ({ lit: r.stat.lit, feather: r.stat.feather, fills: r.counts.fills, styles: r.styles.length }))))""" % json.dumps(LIT_SMALL))
    sat, off, back, dark = out
    assert sat['lit'] and sat['feather'] > 20 and sat['fills'] == 5
    assert off == dark and not off['lit'] and off['feather'] == 0 and off['fills'] == 1, (off, dark)   # Grid Highway: no feather, the limb only
    assert back == sat


def _headless_dir():
    d = os.environ.get('PILOT_HEADLESS')
    d = Path(d) if d else HERE / 'headless'
    return d if (d / 'pilot-headless.mjs').is_file() else None


def test_hover_on_the_pages_own_modules():
    """What is drawn at the hover with pilot.js and every module loaded (four headings in each view, terrain tiles asked
    for, the recording's turn on the spot), on the headless harness. Skipped until the harness is in the tree."""
    d = _headless_dir()
    if d is None:
        pytest.skip('no headless harness in this tree (tools/explore/theme/headless, lane A2); set PILOT_HEADLESS to use a copy')
    if not shutil.which('node'):
        pytest.skip('node not installed')
    env = dict(os.environ, PILOT_HEADLESS=str(d), PILOT_THEME=str(HERE), HEADLESS_QUIET='1')
    r = subprocess.run(['node', str(HERE / 'test_pilot_horizon_hover.mjs')], capture_output=True, text=True, timeout=300, env=env)
    assert r.returncode == 0, (r.stdout[-3000:], r.stderr[-3000:])
    assert re.search(r'headless horizon at a hover: \d+ checks passed', r.stdout), r.stdout[-500:]
    print(r.stdout.strip().splitlines()[-1])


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


# ---------------------------------------------------------------- browser: the hover, pixels and frame times
def _png(rgb, n=256):
    """An n x n RGB PNG from rgb(x, y) -> (r, g, b); no imaging library needed."""
    raw = bytearray()
    for y in range(n):
        raw.append(0)
        for x in range(n):
            raw.extend(rgb(x, y))

    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', n, n, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(bytes(raw), 6)) + chunk(b'IEND', b'')


@functools.lru_cache(maxsize=None)
def _fixture_tile(kind):
    if kind == 'terrain':   # Terrarium: height = R * 256 + G + B / 256 - 32768; a flat 30 m everywhere
        return _png(lambda x, y: (128, 30, 0))
    return _png(lambda x, y: (62 + 28 * ((x // 32 + y // 32) % 2), 84 + 30 * ((x // 32 + y // 32) % 2), 52 + 6 * ((x // 8) % 2)))   # fields


def _tile_route(asked, tiles=True, ga=None):
    """A route handler (one parameter: Playwright hands a second one the request) that answers terrain and, with tiles,
    imagery and map tiles from the fixtures, GridAtlas files from a local folder when ga = (pattern, folder) is given, and
    refuses everything else. asked collects the terrain and imagery addresses."""
    def route(r):
        u = r.request.url
        if TERRAIN.match(u):
            asked['terrain'].add(u)
            return r.fulfill(body=_fixture_tile('terrain'), headers=PNG_HEAD)
        if IMAGERY.match(u):
            asked['imagery'].add(u)
            return r.fulfill(body=_fixture_tile('imagery'), headers=PNG_HEAD) if tiles else r.abort()
        if ga:
            m = ga[0].match(u)
            if m and (ga[1] / m.group(1)).is_file():
                return r.fulfill(path=str(ga[1] / m.group(1)), headers={'access-control-allow-origin': '*', 'content-type': 'application/json'})
        return r.abort()
    return route


IMAGERY = re.compile(r'^https://(?:server\.arcgisonline\.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/|basemaps\.cartocdn\.com/)')
TERRAIN = re.compile(r'^https://s3\.amazonaws\.com/elevation-tiles-prod/terrarium/')
PNG_HEAD = {'access-control-allow-origin': '*', 'content-type': 'image/png'}


def _open_hover(browser, url, tiles=True):
    """The page at the owner's hover. Imagery, map and terrain tiles come from one fixture each (tiles=False: imagery and
    map tiles are refused, terrain still loads); every other outside host is refused."""
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True)
    asked = {'terrain': set(), 'imagery': set()}
    ctx.route(re.compile(r'^https?://(?!127\.0\.0\.1).*'), _tile_route(asked, tiles))
    pg = ctx.new_page(); errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url + f'#at={HOVER[0]},{HOVER[1]},{HOVER[2]}', wait_until='load')
    _arrived(pg)
    return ctx, pg, errs, asked


def _arrived(pg):
    """The page is up, the arrival flight is over and frames are being counted (window.__fc)."""
    pg.wait_for_function('window.PILOT && PILOT.cam && PILOT.debug().ready && PILOT.modules().some(m => m.name === "horizon")', timeout=30000)
    pg.evaluate('() => { if (window.__fc == null) { window.__fc = 0; PILOT.onFrame(() => { window.__fc++; }); } }')
    pg.wait_for_function('!PILOT.debug().flight && window.__fc >= 3', timeout=30000)


def _frames(pg, n):
    """Wait for n more frames to be drawn (a condition on the page's own clock, not a sleep)."""
    pg.wait_for_function(f'window.__fc >= {pg.evaluate("window.__fc") + n}', timeout=30000)


def _steady(pg, tries=30):
    """Wait until the horizon's row has stopped moving (the field of view eases back after a flight): two readings ten
    frames apart within a fifth of a pixel."""
    last = None
    for _ in range(tries):
        hy = pg.evaluate('PILOT.horizon.stats().hy')
        if last is not None and abs(hy - last) < 0.2:
            return hy
        last = hy
        _frames(pg, 10)
    return last


def _quiet(pg, asked, frames=12, tries=40):
    """Wait until no new tile has been asked for over `frames` frames: the window toward this heading is loaded."""
    last = -1
    for _ in range(tries):
        n = sum(len(v) for v in asked.values())
        if n == last:
            return n
        last = n
        _frames(pg, frames)
    return last


# hold the camera where it is, agl metres above the ground under it, at a tilt and a heading
HOLD_AGL = """(o) => { const c = PILOT.cam; if (PILOT.stop) PILOT.stop();
  const z = () => { const l = PILOT.camLL(); return (PILOT.ground(l.lat, l.lon) || 0) + o.agl; };
  window.__holdAt = { pitch: o.pitch, yaw: o.yaw, z: z };
  window.__hold2 = window.__hold2 || PILOT.onFrame(() => { const h = window.__holdAt; if (!h) return; c.z = h.z(); c.pitch = h.pitch; c.yaw = h.yaw; c.speed = 0; });
  c.z = z(); c.pitch = o.pitch; c.yaw = o.yaw; c.speed = 0; }"""

# share of canvas pixels that carry something (brighter than the bare ground #020507 and the map's own background #0e0e10):
# three thirds of the 26 rows under the horizon (from 10 px down, clear of the horizon's own glow line), then nine cells of the ground below
INK = """() => { const cv = document.getElementById('pv'), g = cv.getContext('2d'), k = cv.width / cv.clientWidth, W = cv.clientWidth, H = cv.clientHeight;
  const st = PILOT.horizon.stats(), top = Math.round(st.hy + 10), mid = Math.round(st.hy + 36);
  const d = g.getImageData(0, Math.round(top * k), cv.width, Math.round((H - top) * k)).data, w = cv.width, rows = d.length / 4 / w;
  const cell = (x0, x1, y0, y1) => { let n = 0, lit = 0, sum = 0;
    for (let y = Math.max(0, Math.round((y0 - top) * k)); y < Math.min(rows, Math.round((y1 - top) * k)); y++) for (let x = Math.round(x0 * k); x < Math.round(x1 * k); x++) {
      const i = (y * w + x) * 4, m = Math.max(d[i], d[i + 1], d[i + 2]); n++; sum += m; if (m >= 20) lit++; }
    return n ? [Math.round(1e4 * lit / n) / 1e4, Math.round(sum / n)] : [0, 0]; };
  const band = [0, 1, 2].map(c => cell(W * c / 3, W * (c + 1) / 3, top, mid)), lower = [];
  for (let b = 0; b < 3; b++) for (let c = 0; c < 3; c++) lower.push(cell(W * c / 3, W * (c + 1) / 3, mid + (H - mid) * b / 3, mid + (H - mid) * (b + 1) / 3));
  const c = PILOT.camLL();
  return { hy: st.hy, band, lower, lit: st.lit, feather: st.feather, drawn: st.drawn, datum: st.datum, mode: PILOT.mode(), view: PILOT.view ? PILOT.view.get() : null, agl: Math.round(c.agl), hdg: Math.round(c.hdg) }; }"""


# brightness down the screen under the horizon: the mean of each row over the middle third of the width
SEAM = """() => { const cv = document.getElementById('pv'), g = cv.getContext('2d'), k = cv.width / cv.clientWidth, W = cv.clientWidth, H = cv.clientHeight;
  const st = PILOT.horizon.stats(), y0 = Math.round(st.hy + 8), y1 = Math.min(H - 1, Math.round(st.hy + 200));
  const x0 = Math.round(W / 3 * k), x1 = Math.round(2 * W / 3 * k), w = x1 - x0, rows = Math.round((y1 - y0) * k), d = g.getImageData(x0, Math.round(y0 * k), w, rows).data;
  const L = []; for (let y = 0; y < rows; y++) { let s = 0; for (let x = 0; x < w; x++) { const i = (y * w + x) * 4; s += (d[i] + d[i + 1] + d[i + 2]) / 3; } L.push(Math.round(10 * s / w) / 10); }
  const e = PILOT.litExtent(), c = PILOT.camLL();
  return { hy: st.hy, k, L, lit: e ? { w: Math.round(e.x1 - e.x0), h: Math.round(e.y1 - e.y0), tiles: e.rects.length } : null, agl: Math.round(c.agl), feather: st.feather }; }"""


def _seam(profile):
    """From SEAM: the imagery's brightness, the darkest row beyond it, and the largest row-to-row step across the seam
    itself: from the last dark row above the imagery (under a quarter of its brightness) down to the first row at nine
    tenths of it, on a three-row median. A wire line out on the far ground (one or two rows, run 2 at 22:00Z: 5 to 54
    and back, 130 px under the horizon) is not the seam and is not measured."""
    L = profile['L']
    med = [sorted(L[max(0, i - 1):i + 2])[len(L[max(0, i - 1):i + 2]) // 2] for i in range(len(L))]
    img = sorted(med[-16:])[8]
    lo = len(med) - 1
    while lo > 0 and med[lo] >= 0.25 * img:
        lo -= 1
    hi = next((i for i in range(lo, len(med)) if med[i] >= 0.9 * img), len(med) - 1)
    steps = [abs(med[i + 1] - med[i]) for i in range(lo, max(lo + 1, hi))] or [0]
    at = max(range(len(steps)), key=lambda i: steps[i])
    return {'imagery': img, 'darkest': min(med), 'largest_step': round(steps[at], 1), 'step_row_under_horizon': round(8 + (lo + at) / profile['k'], 1),
            'seam_rows': [round(8 + lo / profile['k'], 1), round(8 + hi / profile['k'], 1)], 'step_share': round(steps[at] / img, 3) if img else None}


@browser_only
def test_ink_toward_four_headings_at_a_hover_in_each_view(served, browser):
    """Owner, 6 December 2026: no empty dark ground at a hover in any heading. Pixels, not counters: in Satellite (tiles
    served, and refused), Grid Highway and Map, facing north, east, south and west 178 m up, every third of the rows
    under the horizon and every one of nine cells of the ground below carries ink."""
    SHOTS.mkdir(parents=True, exist_ok=True)
    res = {}
    for tiles in (True, False):
        ctx, pg, errs, asked = _open_hover(browser, served, tiles=tiles)
        pg.evaluate("PILOT.setLayerVisible('beacon', false)")   # the arrival ring is not ground
        views = (('sat', 'Satellite'), ('highway', 'Grid Highway'), ('map', 'Map')) if tiles else (('sat', 'Satellite, tiles refused'),)
        for view, label in views:
            pg.evaluate("v => { PILOT.view.set(v, { persist: false }); }", view)
            pg.wait_for_function(f'PILOT.view.get() === "{view}"', timeout=10000)
            _frames(pg, 30)   # the 250 ms cross-fade between views is over (30 frames are half a second at the very least)
            for hdg in (0, 90, 180, 270):
                pg.evaluate(HOLD_AGL, {'agl': HOVER[2], 'pitch': -0.27, 'yaw': math.radians(hdg)})
                _frames(pg, 4); _quiet(pg, asked); _steady(pg)   # the tiles of the window toward this heading are in and drawn, the view is still
                r = pg.evaluate(INK); r['terrain_tiles'] = len(asked['terrain']); res[f'{label}, heading {hdg:03d}'] = r
                if hdg == 270:
                    pg.screenshot(path=str(SHOTS / f'hover-178m-{view}-{"tiles" if tiles else "refused"}-west-390.png'))
            if tiles and view == 'sat':   # the seam where the imagery ends and the wire carries on, 600 m up where its feather spans several rows
                pg.evaluate(HOLD_AGL, {'agl': 600, 'pitch': -0.27, 'yaw': 0})
                _frames(pg, 4); _quiet(pg, asked); _steady(pg)
                seam = pg.evaluate(SEAM); seam.update(_seam(seam))
                pg.screenshot(path=str(SHOTS / 'seam-600m-sat-north-390.png'))
        assert not errs, errs
        ctx.close()
    (SHOTS / 'hover-ink.json').write_text(json.dumps({'poses': res, 'seam': {k: v for k, v in seam.items() if k != 'L'}, 'seam_rows': seam['L']}, indent=1))
    assert len(res) == 16
    # the seam: imagery, then a darker far ground, and no hard edge between them (a bare cut would be a step of about 0.9
    # of the imagery's brightness in one row; the feather spreads it)
    assert seam['agl'] == 600 and seam['lit'] and seam['feather'] > 20, {k: v for k, v in seam.items() if k != 'L'}
    assert seam['imagery'] > 40 and seam['darkest'] < 0.45 * seam['imagery'], {k: v for k, v in seam.items() if k != 'L'}
    assert seam['step_share'] <= 0.45, {k: v for k, v in seam.items() if k != 'L'}
    for k, r in res.items():
        assert r['agl'] == HOVER[2] and 255 < r['hy'] < 300, (k, r)   # the horizon a third of the way down, as on arrival
        assert min(b[0] for b in r['band']) >= 0.03, f'{k}: under the horizon, by third: {r["band"]}'
        assert min(c[0] for c in r['lower']) >= 0.004, f'{k}: an empty cell of ground: {r["lower"]}'
        if k.startswith('Satellite, heading'):
            assert r['mode'] == 'sat' and r['lit'] is True and r['feather'] > 20, (k, r)
            assert min(c[0] for c in r['lower'][3:]) >= 0.9, f'{k}: imagery under the camera: {r["lower"]}'
        elif k.startswith('Satellite, tiles refused'):
            assert r['mode'] == 'sat' and r['lit'] is False, (k, r)     # with tiles blocked the ground is full wire, not black
            assert max(c[1] for c in r['lower']) < 60, f'{k}: bare wire is dark: {r["lower"]}'
        elif k.startswith('Grid Highway'):
            assert r['mode'] == 'grid' and r['lit'] is False, (k, r)
        else:
            assert r['mode'] == 'map' and r['lit'] is False, (k, r)
    # (how many terrain tiles the page asks for is counted on the headless harness, with the wire off beside it:
    # test_pilot_horizon_hover.mjs. Here the number is only recorded: this page opens with the core's swoop from 1,170 m.)


# counters round the horizon layer's own draw: gradients made, PILOT.ground lookups, strokes, frames drawn from memory
WORK_SPY = """() => { if (window.__hw6) return true; const P = CanvasRenderingContext2D.prototype, hz = PILOT.layer('horizon'), d = hz.draw, g = PILOT.ground;
  const S = window.__hw6 = { on: false, inside: false, frames: 0, grad: 0, ground: 0, strokes: 0, reused: 0, t0: 0, t1: 0 };
  const cg = P.createLinearGradient, st = P.stroke;
  P.createLinearGradient = function () { if (S.inside) S.grad++; return cg.apply(this, arguments); };
  P.stroke = function () { if (S.inside) S.strokes++; return st.apply(this, arguments); };
  PILOT.ground = function () { if (S.inside) S.ground++; return g.apply(this, arguments); };
  hz.draw = function () { if (!S.on) return d.apply(this, arguments); S.inside = true;
    try { return d.apply(this, arguments); } finally { S.inside = false; S.frames++; S.t1 = performance.now(); const x = PILOT.horizon.stats(); if (x.reused) S.reused++; } };
  return true; }"""
WORK_START = "() => { const S = window.__hw6; Object.assign(S, { frames: 0, grad: 0, ground: 0, strokes: 0, reused: 0, t0: performance.now(), t1: performance.now() }); S.on = true; }"
WORK_READ = "() => { const S = window.__hw6; S.on = false; return { frames: S.frames, grad: S.grad, ground: S.ground, strokes: S.strokes, reused: S.reused, page_s: Math.round(S.t1 - S.t0) / 1000 }; }"


def _work(pg, n):
    """The horizon layer's work over its next n draws (a count of draws, not a time)."""
    pg.evaluate(WORK_START)
    pg.wait_for_function(f'window.__hw6.frames >= {n}', timeout=60000)
    return pg.evaluate(WORK_READ)


@browser_only
def test_frame_time_at_the_hover_before_and_after(served, browser):
    """With HORIZON_AB_BASE=<an older pilot-horizon.js>: the same hover, old module and new, the work the horizon layer
    does there, counted, not timed (this two-core build machine runs at a load average of 13 to 29, so milliseconds are
    noise; RELAY-2032). Over 60 draws at rest and 60 draws of a turn on the spot: gradients made, PILOT.ground lookups,
    strokes, draws from memory; and the terrain tiles the page asked for. Numbers go to $HORIZON_SHOTS/hover-work.json.
    (The name is kept from when this test timed frames, so the slot's --failed finds it.)"""
    base = os.environ.get('HORIZON_AB_BASE')
    if not base or not Path(base).is_file():
        pytest.skip('set HORIZON_AB_BASE=<an older pilot-horizon.js> to compare the work at the hover')
    old = Path(base).read_text(encoding='utf-8')
    SHOTS.mkdir(parents=True, exist_ok=True)
    runs = {}
    for which in ('old', 'new'):
        ctx = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True)
        asked = {'terrain': set(), 'imagery': set()}
        ctx.route(re.compile(r'^https?://(?!127\.0\.0\.1).*'), _tile_route(asked, True))
        if which == 'old':
            ctx.route(re.compile(r'/pilot/pilot-horizon\.js'), lambda r: r.fulfill(body=old, headers={'content-type': 'text/javascript; charset=utf-8'}))
        pg = ctx.new_page(); errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto(served + f'#at={HOVER[0]},{HOVER[1]},{HOVER[2]}', wait_until='load', timeout=60000)
        _arrived(pg)
        pg.evaluate("PILOT.setLayerVisible('beacon', false)")
        pg.evaluate(HOLD_AGL, {'agl': HOVER[2], 'pitch': -0.27, 'yaw': math.radians(339)})
        _frames(pg, 4); _quiet(pg, asked); _steady(pg)   # the tiles toward this heading are in and drawn, the view is still
        pg.evaluate(WORK_SPY)
        still = _work(pg, 60)
        pg.evaluate("() => { PILOT.onFrame((dt) => { if (window.__holdAt) window.__holdAt.yaw += dt * 0.5; }); }")   # a turn on the spot, 29 degrees a second
        turn = _work(pg, 60)
        info = pg.evaluate("""() => ({ version: PILOT.modules().find(m => m.name === 'horizon').version, mode: PILOT.mode(), agl: Math.round(PILOT.camLL().agl),
          lit: PILOT.horizon.stats().lit, levels: PILOT.horizon.stats().levels, drawn: PILOT.horizon.stats().drawn })""")
        runs[which] = {**info, 'still': still, 'turn': turn, 'terrain_tiles': len(asked['terrain']), 'imagery_tiles': len(asked['imagery'])}
        print(json.dumps({which: runs[which]}))
        assert not errs, errs
        ctx.close()
    (SHOTS / 'hover-work.json').write_text(json.dumps(runs, indent=1))
    o, n = runs['old'], runs['new']
    assert o['version'] != n['version'], 'the old module was not the one served'
    assert all(r['agl'] == HOVER[2] and r['mode'] == 'sat' and r['lit'] for r in runs.values()), runs
    assert n['terrain_tiles'] <= o['terrain_tiles'], runs                       # never more terrain than the old wire asked for
    assert n['still']['grad'] == 0 and n['turn']['grad'] == 0, runs            # no gradient at rest or in a turn
    assert n['still']['ground'] <= 50 * n['still']['frames'], runs              # under 50 terrain lookups a draw at rest (the old wire: about 785)
    assert n['still']['ground'] <= o['still']['ground'], runs
    assert n['still']['strokes'] >= 8 * n['still']['frames'] and n['turn']['strokes'] >= 8 * n['turn']['frames'], runs   # still drawn every frame
    # at rest a draw comes from memory except when a draped ring is built again (each ring once every 2.5 s of page time)
    rebuilt = n['still']['frames'] - n['still']['reused']
    assert rebuilt <= n['levels'] * (n['still']['page_s'] / 2.5 + 1) + 3, runs
