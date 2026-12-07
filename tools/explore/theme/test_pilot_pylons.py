"""Tests for the Drone View pylon module, theme/pilot-pylons.js (FLUID-5 lane N4; owner addenda 5, 16, 17, 19 and 20).

The owner asked why pylons do not animate as in his simulator overlay and in See Through. On the live build
(cosmic 1b975ca) lattice towers were drawn only by the tour-place layer for the one tour place last visited and only
within 7 km of the camera, so an arrival at Abham Substation at 294 m (his recording B, 32 s) showed none and nothing
rose. This module stands lattice towers up at the mapped points of sections PILOT.seen calls 'seen', nearest first,
with conductors between consecutive mapped points, inside a 10 km survey window.

Three kinds of check:
  - static (no browser): the module shell, the wording, the one flag, the pinned outline file, the points reader off;
  - Node (no browser): the plan (which points carry a tower) on made-up sections and, when the gridatlas and
    globalgrid2050 clones are present, on the pinned release round Abham and Thorpe Marsh against an independent count;
    the reader of the points release against an independent decode of its files; the cause on the live build;
  - headless (no browser; A2's harness, the page's own scripts in node with a recording 2D context and a fixed
    clock): headless/test_pylons.mjs, run from here when the harness is found;
  - Playwright at 390x844 on a SYNTHETIC FIXTURE (made-up names and coordinates near Cambridge, not real data) served
    through the grid layer's ?ga= localhost override, with the outlines through ?fp=; every external host is aborted.
Screenshots: $PYLONS_SHOTS (default /tmp/vk/build/N4/shots).
Run: python3 -m pytest -q tools/explore/theme/test_pilot_pylons.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, json, math, os, re, shutil, socketserver, struct, subprocess, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
JS = HERE / 'pilot-pylons.js'
SHOTS = Path(os.environ.get('PYLONS_SHOTS', '/tmp/vk/build/N4/shots'))
GG = os.environ.get('GG_REPO', '/home/claude/globalgrid2050')
GA = os.environ.get('GA_REPO', '/home/claude/gridatlas')
SIM = os.environ.get('SIM_REPO', '/home/claude/src/globalgrid2050')
COSMIC = os.environ.get('COSMIC_REPO', str(HERE.parents[2]))
GG_SHA = 'bec6cdd6af5aa0fa7a8c7abaf3a1f57dfbe851bc'          # the tagged v7 grid files (as pilot_lines3d_place.py pins)
GA_SHA = '98b5004c5eda9f2ed915fb6fca4b9bbcaa426ca5'          # the atlas-v9 release Drone View streams
SIM_SHA = '9a12d0e24526a90dc1c75ac7d372c95e58d0c8ad'         # the simulator (pylons-real.js, the outline file)
LIVE = '1b975ca'                                              # cosmic base/2: the build in the owner's recordings
HAVE_DATA = (Path(GG) / '.git').exists() and (Path(GA) / '.git').exists()
NODE = shutil.which('node')


def _code():
    return re.sub(r'/\*.*?\*/', '', JS.read_text(encoding='utf-8'), flags=re.S)


def _git(repo, *a):
    return subprocess.run(['git', '-C', repo, *a], check=True, capture_output=True, text=True).stdout


# ---------------------------------------------------------------- static
def test_module_shell_and_sources():
    js = _code().lstrip()
    assert js.startswith('(function () {')
    assert js.index('if (!window.PILOT) return;') < js.index("P.module('pylons'")
    # the only data it reads: the seen sections the grid module hands over, and the one answer to "can this be seen?"
    assert 'P.lines3d.seenPoints(k, box)' in js and "P.seen({ type: 'substation', index: o.i })" in js
    assert not re.search(r'\bfetch\(|XMLHttpRequest|eval\(|document\.write|setLineDash|shadowBlur|filter\s*=', js)
    assert js.count('fetchJSON(') == 2 and js.count('P.offline') >= 3, 'two streamed files (outlines, points), through the data door, never offline'
    assert not re.search(r'\blive\b|real-time|telemetry', js, re.I)
    assert not re.search(r"getElementById|createElement\(|innerHTML|addEventListener", js), 'no new control, no DOM of its own'


def test_no_tower_is_ever_placed_between_points():
    """The plan only ever copies an input point: there is no interpolation and no span rule in the file."""
    js = _code()
    body = js[js.index('function plan('):js.index('// ---- state')]
    assert 'la = p[2 * i], lo = p[2 * i + 1]' in body and body.count('byKey[key] = {') == 1
    assert 'lat: la, lon: lo' in body, 'a tower takes the mapped point itself'
    assert not re.search(r'\.span\b', body), 'the typical span is never used to place a tower'
    assert not re.search(r'infill|est\s*:', js)


def test_one_flag_for_rule_drawn_equipment_and_it_is_off():
    s = JS.read_text(encoding='utf-8')
    assert _code().count('var BY_RULE = false;') == 1 and 'BY_RULE = true' not in s
    assert not re.search(r'gantry\(|busbar\(|transformer\(|truss\(|column\(', _code()), 'nothing by rule is drawn inside a fence'
    assert 'off until the owner rules' in s


def test_label_wording_and_honesty():
    s = JS.read_text(encoding='utf-8')
    assert "drawn by voltage class, not surveyed'" in s
    # a mapped point is usually a tower but is not tagged as one in the data. The owner allows "pylons" as long as the
    # page says they stand at mapped points of the line (addendum 26, RELAY-1948)
    label = re.search(r"var LABEL = '([^']+)'", s).group(1); note = re.search(r"var NOTE = '([^']+)'", s).group(1)
    title = re.search(r"id: 'pylons', title: '([^']+)'", s).group(1)
    claim = (r'estimated towers?|infill|implied towers?|(towers?|pylons?)\W{0,3}(are\s+|were\s+)?assumed|assumed (towers?|pylons?)|drawn raised'
             r'|(towers?|pylons?)\b[^.;]{0,60}\bshape\s+(is\s+|are\s+)?estimated|\b(tower |pylon )?shapes? and sag (are\s+)?estimated')
    for text in (label, note, title):
        assert text.startswith('Pylons ') and re.search(r'\bat the mapped points of (overhead lines|the line)\b', text), text
        assert not re.search(claim, text, re.I), 'no claim of a pylon that is not mapped'
    assert label.startswith('Pylons stand at the mapped points of overhead lines') and note.startswith('Pylons stand at the mapped points of the line')
    assert 'not tagged as one' in label and 'not tagged as one' in note and 'OpenStreetMap' in label
    assert 'drawn by voltage class, not surveyed' in label and 'drawn by voltage class, not surveyed' in note
    assert len(note) < 150, 'one short note for a phone'
    assert 'Substation outlines © OpenStreetMap contributors (ODbL)' in s
    code = _code()
    assert code.count('P.note(NOTE') == 1 and "P.credit('pylons', towers ? LABEL : '')" in code, 'said once: one note, one credit entry'
    assert 'p-pylons-note' in code, 'the note is shown once in a session'


def test_budget_jump_and_reduced_motion_hooks():
    js = _code()
    assert "B.take('pylons', ask)" in js and 'B.jumping()' in js and '!caps.towers' in js
    assert 'prefers-reduced-motion: reduce' in js and js.count('REDUCED ?') >= 5
    assert "P.lines3d.markers(false)" in js, 'the grid module\'s plain markers stand down for the towers'
    assert "if (took && layer.visible === false) { took = false; if (P.lines3d && P.lines3d.markers) P.lines3d.markers(true);" in js, 'and are handed back when this layer is switched off'


def test_outline_file_is_pinned_and_streamed():
    s = JS.read_text(encoding='utf-8')
    m = re.search(r"https://raw\.githubusercontent\.com/Ventusltd/globalgrid2050/([0-9a-f]{40})/energy-transition-simulator/202609282123/mod/substations-footprints\.odbl\.json", s)
    assert m and m.group(1) == SIM_SHA, 'pinned to a commit, never a branch'
    assert JS.stat().st_size < 60_000, 'light: no data in the module'
    if (Path(SIM) / '.git').exists():
        j = json.loads(_git(SIM, 'show', f'{SIM_SHA}:energy-transition-simulator/202609282123/mod/substations-footprints.odbl.json'))
        assert j['atlas'] == '202608300453-atlas-v9' and j['licence'] == 'ODbL-1.0' and len(j['f']) == 5612
        assert "var FP_ATLAS = '202608300453-atlas-v9';" in s


def _pin():
    return re.search(r"var LP_PIN = '([^']*)';", _code()).group(1)


def test_points_reader_is_off_until_the_release_is_pinned():
    """Order RELAY-1909: nothing may read the points release in a release until pull request 173 is merged. The one
    switch is LP_PIN: empty (off, nothing asks) or the full GridAtlas commit that holds the release."""
    js = _code()
    pin = _pin()
    assert pin == '' or re.fullmatch(r'[0-9a-f]{40}', pin), 'empty (off) or a full commit, never a branch or a short sha'
    assert js.count("var LP_RELEASE = '202612061900';") == 1 and js.count("var LP_PIN = ") == 1
    assert "if (!/^[0-9a-f]{40}$/.test(LP_PIN) || !P.data || !P.data.GA || /[?&]ga=/.test(location.search)) return null;" in js, 'no pin, no address'
    assert js.count("'data/line-points/'") == 1 and "url: P.data.GA + path, pinned: 'https://raw.githubusercontent.com/Ventusltd/gridatlas/' + LP_PIN + '/' + path" in js
    assert 'if (LPB) lpAsk(v, f, B, gridApi());' in js, 'no address, no ask'
    assert "layer.credit = points ? LP_CREDIT : ''" in js and "credit: '', draw: draw" in js, 'the data credit shows only while pylons stand from that release'
    assert "var LP_CREDIT = 'Line points: Data © OpenStreetMap contributors (ODbL), via GridAtlas';" in js
    assert "u.origin === location.origin || /^(localhost|127\\.0\\.0\\.1)$/.test(u.hostname)" in js, '?lp= only same origin or localhost (tests)'
    ask = js[js.index('function lpAsk('):js.index('function lpFits(')]
    # per voltage, only when that voltage is on and loaded, low enough for a pylon of that class, the budget allows
    for need in ("!a.on[k]", "a.state[k].state !== 'ready'", 'v.cam.agl > sh.H * f / PX.min', "B.allow('pylons')", 'P.offline', "'grid_' + k + 'kv.points.json'", 'cache: false'):
        assert need in ask, need
    assert ask.count('fetchJSON(') == 1 and 'P.note' not in ask and 'console' not in ask, 'a missing file is not announced'
    sec = js[js.index('function lpVouch('):js.index('var provider = null;')]
    assert "P.seen(code) !== 'seen' || P.lines3d.placeName(code) !== 'overhead'" in sec, 'PILOT.seen decides, row by row'
    assert 'L.n !== q.at[i + 1] - q.at[i]' in sec, 'a row is used only for the line with the same number of points'
    fits = js[js.index('function lpFits('):js.index('function lpVouch(')]
    assert 'Lk.lines.length !== q.pk.features' in fits and 'src.slice(-q.pk.path.length) === q.pk.path' in fits
    if pin and subprocess.run(['git', '-C', GA, 'rev-parse', '--git-dir'], capture_output=True).returncode == 0:   # the pinned commit holds the release, file for file as its manifest says
        import hashlib
        show = lambda p: subprocess.run(['git', '-C', GA, 'show', f'{pin}:{p}'], capture_output=True)
        man = show('data/line-points/202612061900/manifest.json')
        if man.returncode != 0:
            pytest.skip('the pinned commit is not in the local GridAtlas clone')
        for f in json.loads(man.stdout)['files']:
            got = show('data/line-points/202612061900/' + f['path'])
            assert got.returncode == 0 and hashlib.sha256(got.stdout).hexdigest() == f['sha256'], f['path']
        for f in json.loads(man.stdout)['files']:   # and each file names the line file it is keyed to, which that commit holds unchanged
            if '220kv' in f['path']:
                continue
            doc = json.loads(show('data/line-points/202612061900/' + f['path']).stdout)
            assert _git(GA, 'rev-parse', f"{pin}:{doc['applies_to']['path']}").strip() == doc['applies_to']['git_blob'], f['path']


def test_licence_header_and_owner_tables():
    s = JS.read_text(encoding='utf-8')
    assert 'Ventus Ltd additionally licenses this material under Apache-2.0 to the extent it holds the rights, effective 2026-12-05' in re.sub(r'\s+', ' ', s)
    assert f'Ventusltd/globalgrid2050@{SIM_SHA}' in s and 'mod/pylons-real.js' in s and 'Ventusltd/kuiper-belt@2bc002f1e6de7c9a9543f404c2bb7bf482ca84e8' in s
    if not (Path(SIM) / '.git').exists():
        pytest.skip('simulator clone not present')
    src = _git(SIM, 'show', f'{SIM_SHA}:energy-transition-simulator/202609282123/mod/pylons-real.js')
    for kv in ('400', '275', '132'):   # the class tables are the owner's, value for value
        a = re.search(rf"'{kv}': \{{ (H: [^}}]*?a: \d+)", src).group(1)
        b = re.search(rf"'{kv}': \{{ (H: [^}}]*?a: \d+)", s).group(1)
        assert a == b, kv
    assert 'const MIN_Z = 14, MAX_TOWERS = 260, MERGE_M = 60, SEG = 12;' in src and 'var MERGE_M = 60;' in s


# ---------------------------------------------------------------- Node: the plan
HARNESS = r"""
const fs = require('fs'), vm = require('vm');
const inp = JSON.parse(fs.readFileSync(0, 'utf8'));
const P = { module() { return P; }, on() {}, addLayer(l) { P._layer = l; },
            lines3d: { geo: () => ({ H: 12, top: 16, span: 180, sag: 180 * 180 / (8 * 800), w: 1.5 }) } };
const win = { PILOT: P, matchMedia: null }; win.window = win;
const ctx = vm.createContext({ window: win, location: { search: '' }, console });
vm.runInContext(fs.readFileSync(inp.js, 'utf8'), ctx, { filename: 'pilot-pylons.js' });
const Y = P.pylons, out = {};
for (const [name, c] of Object.entries(inp.cases)) {
  const isSub = c.subs ? (la, lo) => c.subs.some(s => Math.abs(s[0] - la) < 2e-5 && Math.abs(s[1] - lo) < 2e-5) : null;
  const inFence = c.fence ? (la, lo) => la >= c.fence[0] && la <= c.fence[1] && lo >= c.fence[2] && lo <= c.fence[3] : null;
  const r = Y.plan(c.sections.map(s => ({ id: s.id, kind: s.kind, ends: s.ends || 0, pts: new Float32Array(s.pts) })),
                   { box: c.box || null, centre: c.centre || null, isSub, inFence, max: c.max || 0 });
  const by = {}; r.towers.forEach(t => { by[t.kind] = (by[t.kind] || 0) + 1; });
  out[name] = { stats: r.stats, by, towers: c.list ? r.towers.map(t => [t.lat, t.lon, t.kind, t.ux, t.uy]) : undefined,
                spans: c.list ? r.spans.map(s => [s.a.key, s.b.key, s.len, s.kind]) : undefined };
}
out.shapes = {}; for (const k of ['400', '275', '132', '66', '33']) { const s = Y.shape(k); out.shapes[k] = s && { lattice: s.lattice, H: s.H, a: s.a, verts: s.n, S: s.S.length / 2, F: s.F.length / 2, att: s.att, maxZ: Math.max(...Array.from(s.V).filter((_, i) => i % 3 === 2)) }; }
out.meta = { byRule: Y.byRule(), layer: P._layer && { id: P._layer.id, order: P._layer.order }, num: Y.NUM, ease: [0, 0.25, 0.5, 0.75, 1].map(Y.ease) };
const sha = (a, bytes) => require('crypto').createHash('sha256').update(Buffer.from(a.buffer, a.byteOffset, bytes)).digest('hex');
out.points = {};
for (const [name, c] of Object.entries(inp.points || {})) {
  const pk = Y.unpack(c.path ? JSON.parse(fs.readFileSync(c.path, 'utf8')) : c.json);
  out.points[name] = pk && { n: pk.n, pts: pk.pts, bad: pk.bad, listed: pk.listed, features: pk.features, path: pk.path, release: pk.release,
    ll: sha(pk.ll, pk.pts * 8), rows: sha(pk.row, pk.n * 4), at: sha(pk.at, (pk.n + 1) * 4), bb: sha(pk.bb, pk.n * 16), first: Array.from(pk.ll.slice(0, 4)) };
}
out.reader = Y.stats().points;
process.stdout.write(JSON.stringify(out));
"""


def _plan(cases, points=None):
    if not NODE:
        pytest.skip('node not installed')
    r = subprocess.run([NODE, '-e', HARNESS], input=json.dumps({'js': str(JS), 'cases': cases, 'points': points or {}}), capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout)


M = 1 / 111320.0   # one metre of latitude, in degrees


def _line(la0, lo0, steps_m, dlon=0.0):
    pts = []
    for d in steps_m:
        pts += [la0 + d * M, lo0 + dlon * d * M]
    return pts


def test_plan_rules():
    la, lo = 52.0, 0.1
    straight = _line(la, lo, [0, 300, 320, 600, 900, 920, 1200, 1500])        # two points 20 m after a kept one
    even = _line(la, lo, [0, 300, 600, 900, 1200, 1500])
    out = _plan({
        'plain': {'sections': [{'id': 'a', 'kind': '400', 'pts': straight}], 'list': True},
        'landed': {'sections': [{'id': 'a', 'kind': '400', 'pts': straight, 'ends': 3}]},
        'landed_by_substation_point': {'sections': [{'id': 'a', 'kind': '400', 'pts': straight}], 'subs': [[la, lo]]},
        'near_landing': {'sections': [{'id': 'a', 'kind': '400', 'pts': _line(la, lo, [0, 40, 300, 600]), 'ends': 1}]},
        'shared': {'sections': [{'id': 'a', 'kind': '132', 'pts': even},
                                {'id': 'b', 'kind': '400', 'pts': [la + 1500 * M, lo, la + 1500 * M, lo + 0.004]},
                                {'id': 'c', 'kind': '132', 'pts': list(reversed_pairs(even))}], 'list': True},
        'fenced': {'sections': [{'id': 'a', 'kind': '400', 'pts': straight}], 'fence': [la + 550 * M, la + 950 * M, 0, 1]},
        'box': {'sections': [{'id': 'a', 'kind': '400', 'pts': straight}], 'box': {'s': la + 250 * M, 'n': la + 1000 * M, 'w': 0, 'e': 1}, 'centre': [la, lo]},
        'cap': {'sections': [{'id': 'a', 'kind': '400', 'pts': straight}], 'max': 3, 'centre': [la, lo]},
        'no_table': {'sections': [{'id': 'a', 'kind': '33', 'pts': straight}, {'id': 'b', 'kind': '220', 'pts': straight}]},
        'mast': {'sections': [{'id': 'a', 'kind': '66', 'pts': straight}]},
        'one_point': {'sections': [{'id': 'a', 'kind': '400', 'pts': [la, lo]}]},
    })
    p = out['plain']
    assert p['stats']['towers'] == 6 and p['stats']['merged'] == 2 and p['stats']['spans'] == 5
    given = {(round(straight[i], 5), round(straight[i + 1], 5)) for i in range(0, len(straight), 2)}
    assert all((round(t[0], 5), round(t[1], 5)) in given for t in p['towers']), 'every tower is one of the mapped points'
    assert all(abs(s[2] - 300) < 1 for s in p['spans']), 'conductors only between consecutive kept points'
    assert all(abs(t[3]) < 0.01 and abs(abs(t[4]) - 1) < 0.01 for t in p['towers']), 'towers face along their line'
    assert out['landed']['stats']['towers'] == 4 and out['landed']['stats']['landed'] == 2 and out['landed']['stats']['spans'] == 3
    assert out['landed_by_substation_point']['stats']['landed'] == 1 and out['landed_by_substation_point']['stats']['towers'] == 5
    assert out['near_landing']['stats'] == {**out['near_landing']['stats'], 'towers': 2, 'merged': 1, 'landed': 1}, 'a point 40 m from the landing is not a tower'
    sh = out['shared']   # the same route mapped twice (once reversed) and a 400 kV section sharing its last point
    assert sh['stats']['towers'] == 7 and sh['by'] == {'132': 5, '400': 2} and sh['stats']['spans'] == 6, sh
    assert sh['stats']['shared'] == 7, 'a point that two sections share carries one tower, of the higher class'
    f = out['fenced']
    assert f['stats']['fenced'] == 2 and f['stats']['towers'] == 4 and f['stats']['spans'] == 2, 'no tower inside a mapped outline, and no span across it'
    assert out['box']['stats']['towers'] == 3 and out['box']['stats']['outside'] == 3 and out['box']['stats']['spans'] == 2
    assert out['cap']['stats']['towers'] == 3 and out['cap']['stats']['dropped'] == 3, 'a cap is counted, never silent'
    assert out['no_table']['stats']['towers'] == 0 and out['no_table']['stats']['noShape'] == 2
    assert out['mast']['by'] == {'66': 6}
    assert out['one_point']['stats']['towers'] == 0


def reversed_pairs(pts):
    for i in range(len(pts) - 2, -1, -2):
        yield pts[i]
        yield pts[i + 1]


def test_shapes_by_class_and_numbers():
    out = _plan({})
    s = out['shapes']
    assert s['33'] is None
    for kv, H, a in (('400', 50, 1500), ('275', 46, 1400), ('132', 27, 1100)):
        assert s[kv]['lattice'] and s[kv]['H'] == H and s[kv]['a'] == a and s[kv]['S'] == 146 and s[kv]['F'] == 34
        assert len(s[kv]['att']) == 7 and s[kv]['att'][6] == [0, H] and abs(s[kv]['maxZ'] - H) < 1e-6
    assert s['66']['lattice'] is False and s['66']['H'] == 16 and s['66']['S'] == 2, '66 kV is a plain mast and one bar'
    m = out['meta']
    assert m['byRule'] is False and m['layer'] == {'id': 'pylons', 'order': 36}
    assert m['num']['WINDOW_M'] == 10000 and m['num']['MERGE_M'] == 60 and m['num']['RISE_MS'] == 700 and m['num']['STRING_MS'] == 550
    assert m['num']['WAVE_MPS'] == 1500 and m['ease'] == [0, 0.0625, 0.5, 0.9375, 1]
    # sag of a 360 m span at 400 kV by the owner's rule span^2 / (8 a)
    assert abs(360 * 360 / (8 * s['400']['a']) - 10.8) < 1e-9


# ---------------------------------------------------------------- the reader of the points release (order RELAY-1909)
LP_DIR = Path(os.environ.get('LINE_POINTS', '/tmp/vk/build/WP39/ga/data/line-points/202612061900'))


def _decode(doc):
    """The release's stated decoding, written again in Python: running sums of whole numbers of 1e-7 degree."""
    rows, at, ll, bb = [], [0], [], []
    for r in doc['rows']:
        if len(r) < 3 or not isinstance(r[1], int):
            continue
        lo = la = 0
        s, n, w, e = 90.0, -90.0, 180.0, -180.0
        for i in range(1, len(r), 2):
            lo += r[i]; la += r[i + 1]
            y, x = _f32(la / 10000000), _f32(lo / 10000000)
            ll += [y, x]; s, n, w, e = min(s, y), max(n, y), min(w, x), max(e, x)
        rows.append(r[0]); at.append(len(ll) // 2); bb += [s, n, w, e]
    return rows, at, ll, bb


def _sha(fmt, vals):
    import hashlib
    return hashlib.sha256(struct.pack('<%d%s' % (len(vals), fmt), *vals)).hexdigest()


def test_points_reader_rejects_what_is_not_the_release_form():
    ok = {'schema': 'gridatlas.line-points.v1', 'scale': 10000000, 'release': 'made-up', 'applies_to': {'path': 'x/grid_400kv.geojson', 'features': 6},
          'rows': [[0, 1000000, 520000000, 10000, 20000, -5000, 30000],      # three points
                   [1, 'unknown'],                                            # the source has no usable geometry: no marker
                   [2, 1000000, 520000000, 10000],                            # a pair cut short
                   [9, 1000000, 520000000, 10000, 20000],                     # a row number the line file does not have
                   [3, 1000000, 950000000, 10000, 20000],                     # not a place on Earth
                   [4, 1500000, 521000000, 0, 10000]]}
    out = _plan({}, {'ok': {'json': ok}, 'schema': {'json': {**ok, 'schema': 'gridatlas.line-tags.v1'}}, 'scale': {'json': {**ok, 'scale': 1000000}},
                     'no_rows': {'json': {**ok, 'rows': None}}, 'no_target': {'json': {k: v for k, v in ok.items() if k != 'applies_to'}}})
    p = out['points']
    assert p['schema'] is None and p['scale'] is None and p['no_rows'] is None and p['no_target'] is None
    assert (p['ok']['n'], p['ok']['pts'], p['ok']['bad'], p['ok']['listed'], p['ok']['features']) == (2, 5, 3, 6, 6), p['ok']
    assert p['ok']['first'] == [_f32(52.0), _f32(0.1), _f32(52.002), _f32(0.101)], 'lat then lon, the second point is the first plus its step'
    # here there is no data door at all (a bare stub), so the reader has no address whatever the pin
    assert out['reader'] == {'on': False, 'release': '202612061900', 'pin': _pin(), 'local': False, **{k: {'state': 'idle'} for k in ('400', '275', '132', '66')}}


@pytest.mark.skipif(not LP_DIR.exists(), reason='the points release (GridAtlas draft pull request #173) is not on this machine')
def test_points_reader_decodes_the_release_files_exactly():
    """Every point of every row of the four files, against the release's stated decoding done again in Python."""
    docs = {k: json.loads((LP_DIR / f'grid_{k}kv.points.json').read_text()) for k in ('400', '275', '132', '66')}
    out = _plan({}, {k: {'path': str(LP_DIR / f'grid_{k}kv.points.json')} for k in docs})['points']
    total = 0
    for k, doc in docs.items():
        rows, at, ll, bb = _decode(doc)
        got = out[k]
        assert (got['n'], got['pts'], got['bad'], got['listed']) == (len(rows), len(ll) // 2, 0, len(doc['rows'])), (k, got)
        assert got['n'] == doc['counts']['overhead_rows'] and got['pts'] == doc['counts']['points'] and got['features'] == doc['applies_to']['features']
        assert got['path'] == f'atlas/releases/202608300453-atlas-v9/data/grid_{k}kv.geojson' and got['release'] == '202612061900'
        assert got['ll'] == _sha('f', ll) and got['rows'] == _sha('i', rows) and got['at'] == _sha('i', at) and got['bb'] == _sha('f', bb), k
        total += got['pts']
    assert total == 127328 and sum(out[k]['n'] for k in out) == 11800, 'the four voltages Drone View draws (220 kV, 52 rows, is not one of them)'
    assert out['400']['first'][:2] == [_f32(52.5666932), _f32(-1.2700992)]


# ---------------------------------------------------------------- the cause, on the live build's own files
def test_live_build_could_not_show_towers_at_abham():
    """Recording B, 32 s: arrival at Abham Substation at 294 m, nothing rises. From cosmic 1b975ca itself."""
    try:
        pj = _git(COSMIC, 'show', f'{LIVE}:tools/explore/theme/pilot.js')
        places = json.loads(_git(COSMIC, 'show', f'{LIVE}:tools/explore/theme/pilot-places.json'))['places']
        l3 = _git(COSMIC, 'show', f'{LIVE}:tools/explore/theme/pilot-lines3d.js')
    except Exception:
        pytest.skip('the live commit is not in this clone')
    # 1. the only lattice towers: the tour-place layer, built for ONE tour place, drawn within 7 km of the camera
    assert pj.count('buildPlace()') == 2 and 'setOrigin(P.lat, P.lon); buildPlace();' in pj, 'built only when the tour flies to a place'
    assert 'towers = towers.slice(0, 220);' in pj and "far = v.lod >= 3 ? 0 : 7000" in pj and 'if (d > far) return;' in pj
    assert 'var grow = REDUCED ? 1 : Math.min(1, (now - built) / 2200);' in pj and pj.count('built = performance.now();') == 1
    abham = (50.4716794, -3.7303549)
    d = sorted((_hav(abham, (p['lat'], p['lon'])), p['name']) for p in places)
    assert len(places) == 125 and 118000 < d[0][0] < 120000, d[0]   # 118.9 km to the nearest tour place: no tower within 7 km
    # 2. what he saw instead: the 3D lines module droops EVERY mapped segment by the full class sag and marks
    #    'implied towers' as 1 px ticks at 35% opacity
    assert 'var z = g1 + (g2 - g1) * u + G.H - 4 * G.sag * w * (1 - w);' in l3 and "g.strokeStyle = 'rgba(205,215,228,0.35)'; g.lineWidth = 1; g.stroke(towers);" in l3
    assert '400: { H: 34, top: 50, span: 360, a: 1500, w: 2.6 }' in l3   # sag 360^2 / (8 x 1500) = 10.8 m on any segment


def _hav(a, b):
    p = math.pi / 180
    x = math.sin((b[0] - a[0]) * p / 2) ** 2 + math.cos(a[0] * p) * math.cos(b[0] * p) * math.sin((b[1] - a[1]) * p / 2) ** 2
    return 2 * 6378137.0 * math.asin(math.sqrt(x))


# ---------------------------------------------------------------- the pinned release round Abham and Thorpe Marsh
UNDER = ('underground', 'underwater', 'subsea', 'submarine', 'tunnel')


def _feats(repo, sha, path):
    return json.loads(_git(repo, 'show', f'{sha}:{path}'))['features']


@functools.lru_cache(maxsize=1)
def _release():
    subs = _feats(GA, GA_SHA, 'atlas/releases/202608300453-atlas-v9/data/grid_substations.geojson')
    pts = [(f['geometry']['coordinates'][1], f['geometry']['coordinates'][0], f['properties'].get('name') or '') for f in subs]
    on_sub = {(round(lo, 7), round(la, 7)) for la, lo, _ in pts}
    secs, facts = [], {}
    for k in ('400', '275', '132', '66'):
        v7 = _feats(GG, GG_SHA, f'repd_grid_atlasv7/data/grid_{k}kv.geojson')
        v9 = _feats(GA, GA_SHA, f'atlas/releases/202608300453-atlas-v9/data/grid_{k}kv.geojson')
        c = {'seen_lines': 0, 'plant': 0, 'all_on_nodes': 0, 'only_moved_ends': 0, 'interior_off': 0, 'moved_ends': 0, 'moved_ends_on_a_substation': 0}
        for fi, (a, b) in enumerate(zip(v7, v9)):
            pr = a['properties'] or {}
            loc, tun = str(pr.get('location') or '').lower(), str(pr.get('tunnel') or '').lower()
            if not (pr.get('power') == 'line' and loc not in UNDER and tun in ('', 'no')):
                continue
            c['seen_lines'] += 1
            ca, cb = a['geometry']['coordinates'], b['geometry']['coordinates']
            ends, inner = 0, len(ca) == len(cb)
            if inner:
                for i, (x, y) in enumerate(zip(cb, ca)):
                    if max(abs(x[0] - y[0]), abs(x[1] - y[1])) <= 1.01e-5:
                        continue
                    if i in (0, len(cb) - 1):
                        ends |= 1 if i == 0 else 2
                        c['moved_ends'] += 1
                        c['moved_ends_on_a_substation'] += (round(x[0], 7), round(x[1], 7)) in on_sub
                    else:
                        inner = False
            c['all_on_nodes' if inner and not ends else 'only_moved_ends' if inner else 'interior_off'] += 1
            plant = bool(str(pr.get('line') or '').strip())
            c['plant'] += plant
            if inner and not plant:
                secs.append({'id': f'{k}-{fi}', 'kind': k, 'ends': ends, 'pts': [q for xy in cb for q in (xy[1], xy[0])]})
        facts[k] = c
    return pts, secs, facts


def _expect(sections, box, sub_pts):
    """The stated rule, written again in Python: towers by class and the number of spans inside the box."""
    on_sub = {(round(p[0], 5), round(p[1], 5)) for p in sub_pts}
    tw, pairs = {}, set()
    for s in sections:
        p = s['pts']; n = len(p) // 2; prev = anchor = None
        for i in range(n):
            la, lo = p[2 * i], p[2 * i + 1]; key = (round(la, 5), round(lo, 5))
            if i in (0, n - 1) and ((s['ends'] & (1 if i == 0 else 2)) or key in on_sub):
                prev, anchor = None, (la, lo); continue
            if anchor and _flat(anchor, (la, lo)) < 60:
                continue
            tw[key] = max(tw.get(key, 0), int(s['kind']))
            if prev and prev != key:
                pairs.add(tuple(sorted((prev, key))))
            prev, anchor = key, (la, lo)
    inside = {k for k in tw if box['s'] <= k[0] <= box['n'] and box['w'] <= k[1] <= box['e']}
    by = {}
    for k in inside:
        by[str(tw[k])] = by.get(str(tw[k]), 0) + 1
    return by, sum(1 for a, b in pairs if a in inside and b in inside)


def _flat(a, b):
    x = (b[1] - a[1]) * math.cos((a[0] + b[0]) * 0.5 * math.pi / 180) * 111320
    return math.hypot(x, (b[0] - a[0]) * 111320)


def _f32(x):
    return struct.unpack('f', struct.pack('f', x))[0]


def _window(la, lo, half=5000.0):
    dla, dlo = half / 111320.0, half / (111320.0 * math.cos(la * math.pi / 180))
    return {'s': la - dla, 'n': la + dla, 'w': lo - dlo, 'e': lo + dlo}


@pytest.mark.skipif(not HAVE_DATA, reason='gridatlas / globalgrid2050 clones not present')
def test_release_facts_behind_the_tower_rule():
    """Measured on the pinned files: a seen line's points are the source way's own nodes, except an END the release
    moved onto a substation's point; and many seen 'lines' are plant inside a compound (line=busbar / bay)."""
    _, _, facts = _release()
    for k, c in facts.items():
        assert c['interior_off'] == 0, (k, c)                                   # no interior vertex is off its node
        assert c['moved_ends'] == c['moved_ends_on_a_substation'] > 0, (k, c)   # every moved end sits on a substation point
    assert facts['400'] == {**facts['400'], 'seen_lines': 3690, 'all_on_nodes': 1312, 'only_moved_ends': 2378}
    assert facts['400']['plant'] > 2500 and facts['275']['plant'] > 1500, 'most seen 400 and 275 kV sections are busbars and bays'


ABHAM, THORPE = {'400': 45, '132': 88}, {'400': 59, '275': 16, '66': 295}


@pytest.mark.skipif(not HAVE_DATA, reason='gridatlas / globalgrid2050 clones not present')
def test_towers_in_the_survey_window_on_the_pinned_release():
    """Every seen section inside a 10 km window is built (owner addendum 20). Abham: 45 towers at 400 kV and 88 at
    132 kV; Thorpe Marsh 59, 16 and 295 (400, 275, 66 kV); none between points, none at a landing."""
    subs, secs, _ = _release()
    sub_pts = [[la, lo] for la, lo, _ in subs]
    cases = {}
    for name in ('Abham Substation', 'Thorpe Marsh Substation', 'Thurcroft Substation'):
        la, lo = next((a, b) for a, b, n in subs if n == name)
        box = _window(la, lo)
        m = 0.02   # only sections with a point near the window go to Node (the grid module's box test does the same)
        near = [s for s in secs if any(box['s'] - m <= s['pts'][i] <= box['n'] + m and box['w'] - m <= s['pts'][i + 1] <= box['e'] + m for i in range(0, len(s['pts']), 2))]
        cases[name] = {'sections': near, 'box': box, 'centre': [la, lo], 'max': 800, 'list': True,
                       'subs': [p for p in sub_pts if abs(p[0] - la) < 0.2 and abs(p[1] - lo) < 0.3]}
    out = _plan(cases)
    for name, c in cases.items():   # the module's plan against the rule written again in Python
        by, spans = _expect(c['sections'], c['box'], c['subs'])
        assert out[name]['by'] == by and out[name]['stats']['spans'] == spans, (name, out[name]['by'], by, out[name]['stats']['spans'], spans)
        print(name, out[name]['by'], 'spans', spans)
    assert out['Abham Substation']['by'] == ABHAM, out['Abham Substation']['by']
    assert out['Thorpe Marsh Substation']['by'] == THORPE, out['Thorpe Marsh Substation']['by']
    assert 500 <= out['Thurcroft Substation']['stats']['towers'] <= 800 and out['Thurcroft Substation']['stats']['dropped'] == 0, 'the densest window in the country fits whole'
    on_sub = {(_f32(p[0]), _f32(p[1])) for p in sub_pts}
    for name in cases:
        r = out[name]
        given = set()
        for s in cases[name]['sections']:
            given |= {(_f32(s['pts'][i]), _f32(s['pts'][i + 1])) for i in range(0, len(s['pts']), 2)}
        ts = {(t[0], t[1]) for t in r['towers']}   # the grid module holds points as 32-bit floats: compare like with like
        assert ts <= given, f'{name}: a tower that is not a mapped point'
        assert not (ts & on_sub), f'{name}: a tower on a substation point'
        assert all(s[2] >= 59.9 for s in r['spans']), f'{name}: a span shorter than the 60 m merge'
    SHOTS.mkdir(parents=True, exist_ok=True)
    (SHOTS / 'window-counts.json').write_text(json.dumps({k: {'by': out[k]['by'], 'stats': out[k]['stats']} for k in cases}, indent=1))


# ---------------------------------------------------------------- headless: what the page draws (order RELAY-1916)
HEADLESS = HERE / 'headless' / 'test_pylons.mjs'


def _harness():
    """A2's headless harness: beside the test once pkg/A2 is merged, else where PILOT_HEADLESS or the build says."""
    for d in (os.environ.get('PILOT_HEADLESS'), str(HERE / 'headless'), '/tmp/vk/build/A2/headless'):
        if d and (Path(d) / 'pilot-headless.mjs').exists():
            return d
    return None


def _outline_file():
    f = Path(SIM) / 'energy-transition-simulator/202609282123/mod/substations-footprints.odbl.json'
    if f.exists() and (Path(SIM) / '.git').exists():
        try:   # only the pinned text
            if _git(SIM, 'rev-parse', f'{SIM_SHA}:energy-transition-simulator/202609282123/mod/substations-footprints.odbl.json').strip() == _git(SIM, 'hash-object', str(f)).strip():
                return str(f)
        except Exception:
            pass
    return None


def test_headless_what_is_drawn():
    """The page's own scripts in node with a recording 2D context and a fixed clock (A2's harness): markers only on
    seen sections in every frame of the rise, nearest first, standing at once under reduced motion; and the points
    reader on the pinned release (Abham 45 + 88 where the release alone gives 59, none at 400 kV)."""
    d = _harness()
    if not NODE or not d:
        pytest.skip('the headless harness (pkg/A2, tools/explore/theme/headless) is not on this machine')
    env = dict(os.environ, PILOT_HEADLESS=d, PILOT_THEME=str(HERE), LINE_POINTS=str(LP_DIR) if LP_DIR.exists() else '', PYLONS_FP=_outline_file() or '')
    r = subprocess.run([NODE, str(HEADLESS)], capture_output=True, text=True, timeout=400, env=env)
    print(r.stdout[-7000:])
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    assert re.search(r'^headless pylons \(at the mapped points of overhead lines\): \d+ checks passed', r.stdout.strip().splitlines()[-1]), r.stdout[-500:]   # the count, read back
    assert '  FAIL ' not in r.stdout
    xfail = re.findall(r'^  xfail (.*)$', r.stdout, re.M)   # only the line card, which is WP15B's file (HUNKS/WP15B-with-pylons.diff)
    assert all('needs the line card hunk for pkg/WP15' in x for x in xfail), xfail
    if HAVE_DATA and LP_DIR.exists() and env['PYLONS_FP']:
        assert '  skip ' not in r.stdout, 'with the data on this machine every check runs'
        assert len(re.findall(r'^  ok  ', r.stdout, re.M)) + len(xfail) >= 38


# ---------------------------------------------------------------- browser
def _chromium():
    if os.environ.get('PYLONS_NO_BROWSER'):   # static and Node checks only (no browser slot needed)
        return None
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return None
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return ''


CH = _chromium()
needs_browser = pytest.mark.skipif(CH is None, reason='Playwright unavailable')

LA, LO = 52.2053, 0.1218
SUB = (LA + 0.0200, LO)                      # the made-up substation the test arrives at
KX = math.cos(LA * math.pi / 180)


def feat_line(name, kv, coords, **tags):
    pr = {'name': name, 'voltage': str(kv * 1000)}
    pr.update(tags)
    return {'type': 'Feature', 'geometry': {'type': 'LineString', 'coordinates': [[lo, la] for la, lo in coords]}, 'properties': pr}


def feat_sub(name, kv, la, lo, **tags):
    pr = {'name': name, 'voltage': str(kv * 1000)}
    pr.update(tags)
    return {'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [lo, la]}, 'properties': pr}


def square(la, lo, half_m):
    dla, dlo = half_m * M, half_m * M / KX
    return [[lo - dlo, la - dla], [lo + dlo, la - dla], [lo + dlo, la + dla], [lo - dlo, la + dla], [lo - dlo, la - dla]]


# Synthetic fixture (test only): invented names and geometry.
#  400 kV overhead, north from the substation: its first point IS the substation's point (a landing), the next is
#      78 m on (inside the outline), then nine points 356 m apart with one extra point 22 m after the first of them.
N400 = [SUB, (SUB[0] + 0.0007, LO)] + [(SUB[0] + 0.0032 * i, LO) for i in range(1, 10)]
N400.insert(3, (SUB[0] + 0.0034, LO))
E132 = [(SUB[0] + 0.0010 + 0.0016 * i, LO + 0.0030 + 0.0030 * i) for i in range(6)]                # overhead, to the north-east
W66 = [(SUB[0] + 0.0012 + 0.0012 * i, LO - 0.0030 - 0.0028 * i) for i in range(5)]                 # overhead, to the north-west
FX = {
    'grid_400kv.geojson': [feat_line('Fixture 400 north', 400, N400, power='line')],
    'grid_275kv.geojson': [feat_line('Fixture 275 cable', 275, [(SUB[0], LO - 0.0005), (SUB[0] + 0.004, LO - 0.012), (SUB[0] + 0.008, LO - 0.02)], power='cable')],
    'grid_132kv.geojson': [feat_line('Fixture 132 east', 132, E132, power='line'),
                           feat_line('Fixture 132 untagged', 132, [(SUB[0] - 0.002, LO + 0.004), (SUB[0] + 0.002, LO + 0.012), (SUB[0] + 0.006, LO + 0.02)])],
    'grid_66kv.geojson': [feat_line('Fixture 66 west', 66, W66, power='line')],
    'grid_substations.geojson': [feat_sub('Fixture outdoor Sub', 400, SUB[0], SUB[1], location='outdoor'),
                                 feat_sub('Fixture indoor Sub', 132, SUB[0] + 0.003, LO + 0.010, location='indoor'),
                                 feat_sub('Fixture silent Sub', 66, SUB[0] + 0.004, LO - 0.010)],
}
FP = {'licence': 'test fixture', 'atlas': 'fixture', 'f': [[0, 'c', square(SUB[0], SUB[1], 100)], [1, 'c', square(SUB[0] + 0.003, LO + 0.010, 40)],
                                                             [2, 'c', square(SUB[0] + 0.004, LO - 0.010, 30)]]}
TOWERS = {'400': 9, '132': 6, '66': 5}      # 400: landing, fenced point and the 22 m point carry none


@pytest.fixture(scope='module')
def served():
    spec = importlib.util.spec_from_file_location('inject', HERE / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    tmp = Path(tempfile.mkdtemp(prefix='pilot-pylons-test-'))
    vers = inj.copy_assets(tmp)
    inj.sync_pilot(tmp, vers)
    (tmp / 'index.html').write_text('<!doctype html><title>Explore Code</title>')
    (tmp / 'favicon.ico').write_bytes(b'')
    (tmp / 'theme' / 'play-index.json').write_text('{}')
    (tmp / 'fx').mkdir()
    for n, fs in FX.items():
        (tmp / 'fx' / n).write_text(json.dumps({'type': 'FeatureCollection', 'features': fs}))
    (tmp / 'fx' / 'fp.json').write_text(json.dumps(FP))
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


START = (SUB[0] - 0.030, LO)   # 3.3 km south of the substation: the flight to it is a jump (over 2 km)


def _open(browser, url, motion=True, fp=True, w=390, h=844):
    ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=True, is_mobile=True,
                              reduced_motion='no-preference' if motion else 'reduce')
    pg = ctx.new_page(); errs = []
    pg.on('console', lambda m: errs.append(m.text) if (m.type == 'error' and 'Failed to load resource' not in m.text) or
          (m.type == 'warning' and 'pylons' in m.text) else None)   # the core reports a layer that throws as a warning
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') else r.abort())
    pg.add_init_script("try { localStorage.setItem('p-grid-on', JSON.stringify({'400': true, '275': true, '132': true, '66': true, subs: true})); } catch (e) {}")
    pg.goto(url + '?ga=/fx/' + ('&fp=/fx/fp.json' if fp else '') + f'#at={START[0]:.5f},{START[1]:.5f},300', wait_until='load')
    pg.wait_for_function('window.PILOT && PILOT.pylons && PILOT.lines3d && PILOT.lines3d.seenPoints && PILOT.layer("grid") && PILOT.layer("grid")._api', timeout=20000)
    pg.evaluate("(() => { window.__notes = []; const n0 = PILOT.note; PILOT.note = (t, ms) => { __notes.push(String(t)); return n0(t, ms); }; })()")
    pg.evaluate("Promise.all(['400','275','132','66','subs'].map(k => PILOT.layer('grid')._api.load(k)))")
    pg.wait_for_function('PILOT.debug().ready && !PILOT.debug().flight', timeout=20000)
    return ctx, pg, errs


FLY = """([la, lo, alt, dist, dur]) => { window.__why = []; window.__segs = []; let k = 0;
  // the frame event comes before that frame is drawn, so each sample is the frame before: skip the first of the flight
  const off = PILOT.on('frame', () => { const s = PILOT.pylons.stats().frame; if (PILOT.debug().flight && s && k++ > 0) { __why.push(s.why); __segs.push(s.segs); } });
  return PILOT.flyTo(la, lo, { alt: alt, dist: dist, duration: dur, source: 'test', label: 'Fixture outdoor Sub' }).then(() => { off(); return { why: [...new Set(__why)], segs: Math.max(0, ...__segs), n: __why.length, cam: PILOT.camLL() }; }); }"""
STATS = "(() => { const s = PILOT.pylons.stats(); return s; })()"
TOWERS_JS = """(() => { const c = PILOT.camLL(); return PILOT.pylons.towers().map(t => ({ kind: t.kind, t0: t.t0, lod: t.lod, d: PILOT.dist(c.lat, c.lon, t.lat, t.lon) })); })()"""
# drive the layer by hand on a clock of our own (the core no longer calls it while it is switched off)
CLOCK = """async (steps) => {
  const L = PILOT.layer('pylons'); let v = null;
  PILOT.addLayer({ id: 'n4probe', order: 37, draw: (g, vv) => { v = vv; } });
  const raf = () => new Promise(r => requestAnimationFrame(() => r()));
  await raf(); await raf();
  PILOT.setLayerVisible('pylons', false); PILOT.pylons.replay();
  const c = new OffscreenCanvas(v.w, v.h).getContext('2d'), out = [], T0 = performance.now();
  for (const dt of steps) { await raf(); L.draw(c, v, T0 + dt); const s = PILOT.pylons.stats().frame;
    out.push({ dt, waiting: s.waiting, rising: s.rising, standing: s.standing, towers: s.towers, spans: s.spans, segs: s.segs, granted: s.granted, why: s.why,
               t0: PILOT.pylons.towers().map(t => t.t0 - T0) }); }
  PILOT.setLayerVisible('pylons', true); PILOT.removeLayer('n4probe');
  return out; }"""


FRAMES = "(n) => new Promise(r => { const s = () => (--n > 0 ? requestAnimationFrame(s) : r(true)); requestAnimationFrame(s); })"


def _frames(pg, n=3):
    """Wait until the page has drawn n more frames (the layer rebuilds on the first frame after it is marked dirty)."""
    return pg.evaluate(FRAMES, n)


def _until(pg, js, timeout_ms=5000, polling=50):
    """Wait on a page condition, at most timeout_ms. A timeout is not raised: the ck() after it records what was found."""
    try:
        pg.wait_for_function(js, timeout=timeout_ms, polling=polling)
        return True
    except Exception:
        return False


# One browser slot, three runs for the whole package: every scenario runs to its end whatever it finds, a failed check
# is recorded instead of raised, and the last test reports them all. Run the file whole.
PROBLEMS: list = []
DIAG: dict = {}
N = sum(TOWERS.values())


def ck(cond, msg):
    if not cond:
        PROBLEMS.append(str(msg)[:900])
    return bool(cond)


def scenario(fn):
    @functools.wraps(fn)
    def run(served, browser):
        try:
            fn(served, browser)
        except Exception as e:   # a timeout or a page error: recorded, the other scenarios still run
            PROBLEMS.append(f'{fn.__name__}: {type(e).__name__}: {str(e)[:700]}')
    return needs_browser(run)


def _outlines_settled(pg):
    """The outline file is asked for 0.6 s after an arrival; wait until it has come (or failed), then for the rebuild."""
    try:
        pg.wait_for_function("['ready', 'failed', 'offline'].includes(PILOT.pylons.stats().footprints.state)", timeout=8000)
    except Exception:
        pass
    _frames(pg, 3)   # the outline marks the window dirty (setFootprints); the next frame rebuilds it


def _layer_ms(pg):
    return pg.evaluate("(PILOT.debug().layers.find(l => l.id === 'pylons') || {}).ms")


@scenario
def test_arrival_at_294_m_towers_stand_up_nearest_first(served, browser):
    """Recording B, 32 s: he arrives at a substation at 294 m, speed 0, and nothing rises. Here the towers of every
    seen section in the window stand up, nearest first, and none is drawn while the jump flies."""
    T = 'arrival'
    ctx, pg, errs = _open(browser, served)
    try:
        r = pg.evaluate(FLY, [SUB[0], SUB[1], 294, 900, 1.2])
        ck(r['n'] > 3 and r['why'] == ['jump'] and r['segs'] == 0, f'{T}: nothing is drawn during a jump: {r}')
        cam = r['cam']
        # with N3's arrival in the tree the camera takes N3's pose for a 400 kV site (506 m back, 316 m up), not the asked 294 m
        want = 316 if (HERE / 'pilot-inspect.js').exists() else 294
        ck(abs(cam['agl'] - want) < 3 and cam['speed'] == 0, f'{T}: the arrival is {want} m at 0 km/h: {cam}')
        first = pg.evaluate(STATS)
        DIAG['arrival_first'] = first
        ck(first['window'] and first['window']['towers'] in (N, N + 1), f'{T}: every seen section in the window is built ({N} towers, {N + 1} until the outline arrives): {first["window"]}')
        ck(first['window']['plan']['landed'] == 1 and first['window']['plan']['merged'] >= 1, f'{T}: landing and merge: {first["window"]["plan"]}')
        ck(abs(first['window']['lat'] - SUB[0]) < 1e-6 and first['window']['sideM'] == 10000, f'{T}: the window is centred on the place he came to: {first["window"]}')
        ck(first['frame']['standing'] == 0, f'{T}: on arrival nothing stands yet: {first["frame"]}')
        # the look of the rise, which only a browser shows: four pictures while the markers stand up (evidence, not a gate)
        try:
            t_arr, rise = pg.evaluate('performance.now()'), []
            SHOTS.mkdir(parents=True, exist_ok=True)
            for i, at in enumerate((900, 1500, 2200, 3000)):
                wait = at - (pg.evaluate('performance.now()') - t_arr)
                if wait > 0:
                    pg.wait_for_timeout(wait)   # fixed-wait: pictures of the rise at set moments after the arrival (evidence, not a gate)
                f0 = pg.evaluate(STATS)['frame']
                pg.screenshot(path=str(SHOTS / f'rise-{i + 1}-390x844.png'))
                rise.append({'asked_ms': at, 'taken_ms': round(pg.evaluate('performance.now()') - t_arr), 'before': {k: f0[k] for k in ('waiting', 'rising', 'standing', 'spans', 'segs')}})
            DIAG['rise_shots'] = rise
        except Exception as e:
            DIAG['rise_shots'] = f'not taken: {type(e).__name__}: {str(e)[:200]}'
        # the pictures take seconds: what was rising while they were taken counts as seen
        seen_rising, s = isinstance(DIAG['rise_shots'], list) and any(r['before']['rising'] > 0 for r in DIAG['rise_shots']), None
        try:
            pg.wait_for_function("['ready', 'failed'].includes(PILOT.pylons.stats().footprints.state)", timeout=8000)
        except Exception:
            ck(False, f'{T}: the outline file was never asked for: {pg.evaluate(STATS)["footprints"]}')
        # polled in the page every 120 ms for up to 8.4 s (as the loop of 70 reads did); a poll that sees a tower rising is kept
        pg.evaluate('window.__seenRising = false')
        _until(pg, """() => { const s = PILOT.pylons.stats().frame; if (!s) return false; if (s.rising > 0) window.__seenRising = true;
            return s.standing === %d && s.rising === 0 && s.spans > 0; }""" % N, 8400, polling=120)
        seen_rising = seen_rising or bool(pg.evaluate('window.__seenRising'))
        s = pg.evaluate(STATS)['frame']
        DIAG['arrival_standing'] = s
        DIAG['arrival_layer_ms'] = _layer_ms(pg)
        ck(seen_rising and s['waiting'] == 0 and s['rising'] == 0 and s['standing'] == N, f'{T}: all towers rose and stand: rising seen {seen_rising}, {s}')
        ck(s['towers'] >= 10 and s['spans'] >= 8 and 0 < s['segs'] <= s['granted'], f'{T}: towers and conductors in view, inside the pool: {s}')
        ck(DIAG['arrival_layer_ms'] is not None and DIAG['arrival_layer_ms'] < 6, f'{T}: the layer costs {DIAG["arrival_layer_ms"]} ms a frame')
        ts = sorted(pg.evaluate(TOWERS_JS), key=lambda t: t['d'])
        DIAG['arrival_t0'] = [[t['kind'], round(t['d']), round(t['t0'])] for t in ts]
        ck(len(ts) == N and all(a['t0'] <= b['t0'] + 2 for a, b in zip(ts, ts[1:])), f'{T}: nearest first: {DIAG["arrival_t0"]}')
        ck(len(ts) > 1 and 0.2 < (ts[-1]['t0'] - ts[0]['t0']) / 1000 < 4, f'{T}: the start travels outward in a few seconds')
        # the plain markers of the grid module stand down, so a tower is never drawn twice
        ck(pg.evaluate('PILOT.lines3d.markers()') is False and pg.evaluate('(PILOT.lines3d.stats() || {}).towers || 0') == 0, f'{T}: the grid module\'s markers stand down')
        credit = pg.evaluate("document.getElementById('credit').textContent")
        ck(credit.count('drawn by voltage class, not surveyed') == 1, f'{T}: the label is in the credit line once: {credit}')
        SHOTS.mkdir(parents=True, exist_ok=True)
        pg.screenshot(path=str(SHOTS / 'arrival-294m-390x844.png'))
        # the same on a clock of our own: who is up when
        steps = pg.evaluate(CLOCK, [0, 300, 700, 1100, 1500, 2000, 2600, 3200, 4000, 6000])
        DIAG['clock'] = [{k: v for k, v in x.items() if k != 't0'} for x in steps]
        ck(steps[0]['standing'] == 0 and steps[0]['towers'] == 0 and steps[0]['spans'] == 0, f'{T}: clock step 0: {DIAG["clock"][0]}')
        t0 = sorted(steps[-1]['t0'])
        ck(len(t0) == N and 250 <= t0[0] and t0[-1] < 5000, f'{T}: start times: {[round(x) for x in t0]}')
        up = [x['standing'] for x in steps]
        ck(up == sorted(up) and up[-1] == N, f'{T}: standing only grows: {up}')
        e = 0.05   # ms: a tower exactly on a boundary may count either way
        for x in steps:   # at each instant: standing are exactly those whose rise has ended, and wires wait for towers
            lo, hi = sum(1 for t in x['t0'] if x['dt'] >= t + 700 + e), sum(1 for t in x['t0'] if x['dt'] >= t + 700 - e)
            ck(lo <= x['standing'] <= hi, f'{T}: at {x["dt"]} ms standing {x["standing"]}, expected {lo}..{hi}')
            lo, hi = sum(1 for t in x['t0'] if t + e < x['dt'] < t + 700 - e), sum(1 for t in x['t0'] if t - e < x['dt'] < t + 700 + e)
            ck(lo <= x['rising'] <= hi, f'{T}: at {x["dt"]} ms rising {x["rising"]}, expected {lo}..{hi}')
            ck(x['segs'] <= x['granted'], f'{T}: at {x["dt"]} ms {x["segs"]} segments of {x["granted"]} granted')
        wired = [x for x in steps if x['spans'] > 0]
        ck(wired and wired[0]['standing'] >= 2 and steps[-1]['spans'] >= 8, f'{T}: wires wait for two standing towers: {DIAG["clock"]}')
        pg.wait_for_function(f"PILOT.pylons.stats().frame.standing === {N}", timeout=10000)   # back on the page's own clock
        # closer in, a tower is a lattice
        pg.evaluate(f"PILOT.flyTo({N400[4][0]}, {N400[4][1]}, {{ alt: 45, dist: 110, duration: 4, source: 'test' }})")   # 1.5 km in 4 s (peak about 700 m/s): a hop, not a jump, and below the speed that hides towers
        pg.wait_for_timeout(900)   # fixed-wait: inside a rise (a tower starts 250 ms or more after an arrival and takes 700 ms), so standing == N here proves nothing rose again after the hop
        near = pg.evaluate(STATS)['frame']
        DIAG['near'] = near
        DIAG['near_layer_ms'] = _layer_ms(pg)
        ck(near['why'] == '' and near['lattice'] + near['exact'] >= 1 and near['standing'] == N, f'{T}: close in, a lattice, and nothing rises again after a short hop: {near}')
        pg.screenshot(path=str(SHOTS / 'lattice-near-390x844.png'))
        # flying on past it: the wires to the tower now behind the viewer are still drawn
        pg.evaluate(f"PILOT.flyTo({N400[4][0] + 0.0012}, {N400[4][1]}, {{ alt: 45, dist: 0, hdg: 0, pitch: -0.1, duration: 1, source: 'test' }})")
        _until(pg, "(PILOT.pylons.stats().frame || {}).clipped >= 1", 5000)
        past = pg.evaluate(STATS)['frame']
        DIAG['past'] = past
        ck(past['clipped'] >= 1, f'{T}: between two towers the span behind is drawn through the core\'s clip: {past}')
        pg.screenshot(path=str(SHOTS / 'between-towers-390x844.png'))
        notes = [t for t in pg.evaluate('window.__notes') if 'not surveyed' in t]
        ck(len(notes) == 1 and 'drawn by voltage class' in notes[0], f'{T}: the note is shown once, however often the towers rise: {notes}')
        ck(not errs, f'{T}: page errors: {errs}')
    finally:
        ctx.close()


@scenario
def test_reduced_motion_towers_already_stand(served, browser):
    T = 'reduced motion'
    ctx, pg, errs = _open(browser, served, motion=False)
    try:
        pg.evaluate(FLY, [SUB[0], SUB[1], 294, 900, 1.2])     # reduced motion: the core places the camera at once
        _outlines_settled(pg)
        s = pg.evaluate(STATS)
        DIAG['reduced'] = s['frame']
        ck(s['reduced'] is True and s['frame']['rising'] == 0 and s['frame']['waiting'] == 0, f'{T}: nothing rises: {s["frame"]}')
        ck(s['frame']['standing'] == N and s['frame']['spans'] >= 8, f'{T}: all stand, strung: {s["frame"]}')
        steps = pg.evaluate(CLOCK, [0, 50])
        ck(steps[0]['standing'] == N and steps[0]['rising'] == 0 and steps[0]['spans'] >= 8, f'{T}: standing in the first frame: {[{k: v for k, v in x.items() if k != "t0"} for x in steps]}')
        ck(not errs, f'{T}: page errors: {errs}')
    finally:
        ctx.close()


@scenario
def test_only_seen_sections_and_the_grid_switches(served, browser):
    T = 'seen and switches'
    ctx, pg, errs = _open(browser, served, motion=False)
    try:
        pg.evaluate(FLY, [SUB[0], SUB[1], 294, 900, 1.2])
        _outlines_settled(pg)
        by = pg.evaluate("(() => { const o = {}; PILOT.pylons.towers().forEach(t => { o[t.kind] = (o[t.kind] || 0) + 1; }); return o; })()")
        ck(by == TOWERS, f'{T}: the cable (275 kV) and the untagged section carry none: {by}')
        seen = pg.evaluate("['400','275','132','66'].map(k => PILOT.layer('grid')._api.lines(k).lines.map(L => PILOT.seen(L.pl)))")
        ck(seen == [['seen'], ['hidden'], ['seen', 'not recorded'], ['seen']], f'{T}: PILOT.seen: {seen}')
        DIAG['accessor'] = pg.evaluate("['400','275','132','66'].map(k => PILOT.lines3d.seenPoints(k).length)")   # WP15B's accessor, as wired on this page
        ck(DIAG['accessor'] == [1, 0, 1, 1], f'{T}: the grid module hands over the seen sections: {DIAG["accessor"]}')
        # another reader of mapped points (a published side file) can take a voltage over; what it does not call seen is ignored
        side = [SUB[0] + 0.010, LO + 0.004]
        pg.evaluate("""([la, lo]) => PILOT.pylons.source((k, box) => k !== '400' ? null : [
            { id: 'side-1', kind: '400', seen: 'seen', pts: new Float32Array([la, lo, la + 0.003, lo, la + 0.006, lo]) },
            { id: 'side-2', kind: '400', seen: 'hidden', pts: new Float32Array([la, lo + 0.01, la + 0.003, lo + 0.01]) },
            { id: 'side-3', kind: '400', pts: new Float32Array([la, lo + 0.02, la + 0.003, lo + 0.02]) }])""", side)
        pg.wait_for_function(f"PILOT.pylons.stats().window.towers === {3 + TOWERS['132'] + TOWERS['66']}", timeout=5000)
        pg.evaluate("PILOT.pylons.source(null)")
        pg.wait_for_function(f"PILOT.pylons.stats().window.towers === {N}", timeout=5000)
        pg.evaluate("PILOT.layer('grid')._api.setOn('400', false)")
        pg.wait_for_function("PILOT.pylons.towers().every(t => t.kind !== '400')", timeout=5000)
        ck(pg.evaluate(STATS)['window']['towers'] == TOWERS['132'] + TOWERS['66'], f'{T}: 400 kV off: {pg.evaluate(STATS)["window"]}')
        pg.evaluate("['275','132','66','subs'].forEach(k => PILOT.layer('grid')._api.setOn(k, false))")
        pg.wait_for_function("PILOT.pylons.stats().window.towers === 0 && PILOT.pylons.stats().frame.segs === 0", timeout=5000)
        credit = pg.evaluate("document.getElementById('credit').textContent")
        ck('not surveyed' not in credit, f'{T}: no towers, no label: {credit}')
        pg.evaluate("['400','132','66','subs'].forEach(k => PILOT.layer('grid')._api.setOn(k, true))")
        pg.wait_for_function(f"PILOT.pylons.stats().window.towers === {N}", timeout=8000)
        # above the level of detail at which the budget allows towers: none
        pg.evaluate("PILOT.flyTo(%f, %f, { alt: 4000, dist: 0, duration: 0.5, source: 'test' })" % SUB)
        _until(pg, "(PILOT.pylons.stats().frame || {}).why === 'level of detail'", 5000)
        hi = pg.evaluate(STATS)['frame']
        ck(hi['why'] == 'level of detail' and hi['segs'] == 0, f'{T}: at 4 km nothing is drawn: {hi}')
        ck(not errs, f'{T}: page errors: {errs}')
    finally:
        ctx.close()


@scenario
def test_pool_short_towers_fall_back_to_masts_before_any_is_left_out(served, browser):
    T = 'short pool'
    ctx, pg, errs = _open(browser, served, motion=False, fp=False)
    try:
        pg.evaluate(FLY, [SUB[0], SUB[1], 294, 900, 1.2])
        _until(pg, "(f => !!f && f.towers > 0 && f.rising === 0 && f.waiting === 0)(PILOT.pylons.stats().frame)", 5000)
        _frames(pg, 3)
        full = pg.evaluate(STATS)['frame']
        cap = full['towers'] + 2
        ck(full['towers'] >= 10 and full['masts'] < full['towers'] and full['segs'] > cap * 3, f'{T}: the full frame: {full}')
        r = pg.evaluate("""async (cap) => { const B = PILOT.budget, take = B.take; B.take = (id, n) => id === 'pylons' ? Math.min(n, cap) : take(id, n);
            await new Promise(q => requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(() => q())))); const s = PILOT.pylons.stats().frame; B.take = take; return s; }""", cap)
        DIAG['short'] = {'full': full, 'short': r, 'cap': cap}
        ck(r['towers'] == full['towers'] and r['skipped'] == 0, f'{T}: every tower in view keeps at least its mast: {r}')
        ck(r['segs'] <= cap and r['masts'] + r['bars'] == r['towers'] and r['masts'] > full['masts'] and r['spans'] <= 2, f'{T}: masts first, wires last: {r}')
        ck(not errs, f'{T}: page errors: {errs}')
    finally:
        ctx.close()


@scenario
def test_fence_only_where_the_substation_is_seen(served, browser):
    T = 'fence'
    ctx, pg, errs = _open(browser, served, motion=False)
    try:
        pg.evaluate(FLY, [SUB[0], SUB[1], 294, 900, 1.2])
        try:
            pg.wait_for_function("PILOT.pylons.stats().footprints.state === 'ready' && PILOT.pylons.stats().frame.fences > 0", timeout=8000)
        except Exception:
            pass
        s = pg.evaluate(STATS)
        DIAG['fence'] = s
        ck(s['footprints'] == {'state': 'ready', 'count': 3, 'applies': True}, f'{T}: outlines loaded: {s["footprints"]}')
        ck(s['frame']['fences'] == 1, f'{T}: the outdoor substation only (the indoor and the silent one get a still marker): {s["frame"]}')
        sv = pg.evaluate("[0, 1, 2].map(i => PILOT.seen({ type: 'substation', index: i }))")
        ck(sv == ['seen', 'hidden', 'not recorded'], f'{T}: PILOT.seen for the three substations: {sv}')
        ck(s['window']['plan']['fenced'] == 1 and s['window']['towers'] == N, f'{T}: the point inside the outline carries no tower: {s["window"]}')
        ck(s['byRule'] is False and pg.evaluate('PILOT.pylons.byRule()') is False, f'{T}: rule-drawn equipment is off')
        credit = pg.evaluate("document.getElementById('credit').textContent")
        ck('Substation outlines © OpenStreetMap contributors (ODbL)' in credit, f'{T}: outline credit: {credit}')
        pg.evaluate("PILOT.flyTo(%f, %f, { alt: 60, dist: 220, duration: 0.3, source: 'test' })" % SUB)
        _until(pg, "(PILOT.pylons.stats().frame || {}).fences > 0", 5000)
        DIAG['fence_near'] = pg.evaluate(STATS)['frame']
        SHOTS.mkdir(parents=True, exist_ok=True)
        pg.screenshot(path=str(SHOTS / 'fence-390x844.png'))
        ck(not errs, f'{T}: page errors: {errs}')
    finally:
        ctx.close()
    # without the outline file the towers still stand, and the point 78 m from the landing is then a tower (no outline to exclude it)
    ctx, pg, errs = _open(browser, served, motion=False, fp=False)
    try:
        pg.evaluate(FLY, [SUB[0], SUB[1], 294, 900, 1.2])
        _until(pg, "(w => !!w && w.towers > 0)(PILOT.pylons.stats().window)", 5000)
        _frames(pg, 3)
        s = pg.evaluate(STATS)
        ck(s['footprints']['applies'] is False and s['frame']['fences'] == 0 and s['window']['plan']['fenced'] == 0, f'{T}: no outline file: {s["footprints"]} {s["frame"]}')
        ck(s['window']['towers'] == N + 1, f'{T}: no outline file: {s["window"]}')
        ck(not errs, f'{T}: page errors without outlines: {errs}')
    finally:
        ctx.close()


@needs_browser
def test_every_browser_check_passed():
    """The scenarios above record what they find; this is where it counts."""
    SHOTS.mkdir(parents=True, exist_ok=True)
    (SHOTS / 'browser-diag.json').write_text(json.dumps({'problems': PROBLEMS, 'diag': DIAG}, indent=1, default=str))
    assert not PROBLEMS, '\n' + '\n'.join(f'{i + 1}. {p}' for i, p in enumerate(PROBLEMS))
