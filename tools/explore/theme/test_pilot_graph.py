"""Tests for the Grid Highway network graph (HWY lane GRAPH, SPANWISE-52).

Covers build_graph.py output (schema, size cap, recorded source sha256s, honesty fields) and the pilot-graph.js loader
(PILOT.graph.nodes / neighbours / nearest / path / find / load, offline fallback) in node with a stub window.PILOT.
No browser, no network. Run only this file:
    python3 -m pytest -q test_pilot_graph.py
Paths: GRAPH_DIR (default: this file's directory) holds pilot-graph.js + pilot-graph.json; GA_RELEASE (default:
/home/claude/gridatlas/atlas/releases/202608300453-atlas-v9) is a local GridAtlas release, used only when present.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

HERE = Path(os.environ.get('GRAPH_DIR') or Path(__file__).resolve().parent)
JS = HERE / 'pilot-graph.js'
DATA = HERE / 'pilot-graph.json'
GA = Path(os.environ.get('GA_RELEASE', '/home/claude/gridatlas/atlas/releases/202608300453-atlas-v9'))
MAX_FILE_BYTES = 300_000  # theme/test_pilot_static.py photon cap


@pytest.fixture(scope='module')
def graph():
    return json.loads(DATA.read_text(encoding='utf-8'))


# ---------------------------------------------------------------- derived data
def test_data_is_small_and_declares_cache_exception(graph):
    assert DATA.stat().st_size <= MAX_FILE_BYTES
    ce = graph['cache_exception']
    assert 'derived cache' in ce['kind'] and ce['source_release'].startswith('atlas/releases/')
    assert graph['schema'] == 'gridhighway.graph.v1'
    assert re.search(r'not live', graph['caveat'], re.I) and 'unknown, never zero' in graph['caveat']
    assert 'OpenStreetMap' in graph['credit']
    assert graph['params']['radius_km'] == 6378.137


def test_source_shas_recorded_and_match_release(graph):
    sh = graph['src']['sha256']
    assert set(sh) == {'grid_substations.geojson', 'grid_400kv.geojson', 'grid_275kv.geojson', 'grid_132kv.geojson'}
    assert all(re.fullmatch(r'[0-9a-f]{64}', v) for v in sh.values())
    sums = GA / 'sha256sums.txt'
    if not sums.exists():
        pytest.skip('no local GridAtlas release')
    rel = {ln.split()[1].split('/')[-1]: ln.split()[0] for ln in sums.read_text().splitlines() if len(ln.split()) == 2}
    for f, h in sh.items():
        assert rel[f] == h, f
        assert hashlib.sha256((GA / 'data' / f).read_bytes()).hexdigest() == h, f


def test_graph_shape_and_honest_unknowns(graph):
    N, E, st = graph['nodes'], graph['edges'], graph['stats']
    assert st['substations'] == 5800
    ids = [n[0] for n in N]
    assert len(ids) == len(set(ids))
    assert all(re.fullmatch(r'[sj]\d+', i) for i in ids)
    deg = [0] * len(N)
    for a, b, kv, L, ways, ok in E:
        assert a != b and kv in (400, 275, 132) and L >= 0 and ways >= 1 and ok in (0, 1)
        deg[a] += 1
        deg[b] += 1
    assert all(deg), 'every listed node has an inferred link (others are joined as unknown by the loader)'
    # transmission coverage: most 400 / 275 kV substations sit in the graph
    cb = st['connected_by_class']
    assert cb['400']['connected'] / cb['400']['of'] > 0.9 and cb['275']['connected'] / cb['275']['of'] > 0.9
    assert st['substations_unconnected'] == 5800 - st['substations_connected'] > 0
    assert st['largest_component_nodes'] > 0.7 * len(N)
    for n in N:
        if n[0][0] == 'j':
            assert n[3] is None and n[4] is None   # junctions carry no invented voltage or name


@pytest.mark.skipif(not GA.exists(), reason='no local GridAtlas release')
def test_build_is_reproducible(tmp_path):
    out = tmp_path / 'g.json'
    subprocess.run(['python3', '-I', str(Path(__file__).resolve().parent / 'build_graph.py'), '--src', str(GA), '--out', str(out)],
                   check=True, capture_output=True, timeout=300)
    assert out.read_bytes() == DATA.read_bytes()


# ---------------------------------------------------------------- loader (node harness)
HARNESS = r"""
const fs = require('fs'), vm = require('vm');
const [js, data, subs, mode] = process.argv.slice(2);
const files = { 'graph.json': data };
const offline = mode === 'offline';
const PILOT = { mods: [], module(n, i) { this.mods.push(n); return this; }, emit(n, d) { (this.ev = this.ev || []).push(n); },
  data: { GA: 'https://gridatlas.globalgrid2050.com/', fetchJSON(url) {
    if (files[url]) return Promise.resolve(JSON.parse(fs.readFileSync(files[url], 'utf8')));
    if (/grid_substations\.geojson$/.test(url) && !offline && subs !== '-') return Promise.resolve(JSON.parse(fs.readFileSync(subs, 'utf8')));
    return Promise.reject(new Error('offline: not fetching ' + url)); } } };
const ctx = { window: { PILOT }, location: { search: '', href: 'http://localhost/pilot/' }, URL, Math, Promise, Float64Array, Int32Array, Uint8Array, console };
vm.createContext(ctx); vm.runInContext(fs.readFileSync(js, 'utf8'), ctx);
const G = PILOT.graph, R = {};
R.before = { nodes: G.nodes.length, nb: G.neighbours('s194'), path: G.path('s194', 's431') };
G.load().then(() => {
  const g = id => G.get(id);
  R.mods = PILOT.mods; R.ev = PILOT.ev; R.status = G.status; R.n = G.nodes.length;
  R.inferred = G.nodes.filter(n => n.conn === 'inferred').length;
  R.unknown = G.nodes.filter(n => n.conn === 'unknown').length;
  R.lovedean = g('s194'); R.nbLovedean = G.neighbours('s194').map(x => [x.id, x.kv, +x.km.toFixed(2)]);
  R.nbBad = G.neighbours('nope');
  const near = G.nearest(50.9171, -1.0398); R.near = [near.node.id, near.km];
  R.near3 = G.nearest(53.736, -0.992, { n: 3 }).map(x => x.node.id);
  R.nearGraph400 = G.nearest(53.736, -0.992, { graph: true, kv: 400 }).node.id;
  R.nearFar = G.nearest(60.8, -0.8) && G.nearest(60.8, -0.8).node.id;
  const p = G.path('s1817', 's5779');   // Sizewell B -> Pembroke
  R.p = p && { km: p.km, hops: p.hops, first: p.ids[0], last: p.ids[p.ids.length - 1], coords: p.coords.length, kv: p.kv };
  const p4 = G.path('s1817', 's5779', { kv: 400 });
  R.p4 = p4 && { km: p4.km, kv: Array.from(new Set(p4.kv)) };
  const pll = G.path({ lat: 52.215, lon: 1.616 }, { lat: 57.468, lon: -4.492 });
  R.pll = pll && { first: pll.ids[0], last: pll.ids[pll.ids.length - 1], km: pll.km };
  R.self = G.path('s194', 's194');
  // brute-force check of nearest
  let best = null; for (const n of G.nodes) { const d = Math.hypot(n.lat - 54.1, (n.lon + 2.3) * Math.cos(54.1 * Math.PI / 180)); if (!best || d < best[1]) best = [n.id, d]; }
  R.nearBrute = [G.nearest(54.1, -2.3).node.id, best[0]];
  const u = G.nodes.find(n => n.conn === 'unknown');
  if (u) { R.unk = { id: u.id, nb: G.neighbours(u.id), path: G.path(u.id, 's194'), why: G.why }; }
  R.find = G.find('drax', 3).map(n => n.id);
  R.why0 = (G.path('s194', 'zzz'), G.why);
  R.rec = G.record('s194'); R.recKeys = Object.keys(R.rec);
  R.byNid = G.byId(R.rec.id) && G.byId(R.rec.id).graphId;
  R.nbNids = R.rec.neighbours.every(x => G.byId(x) !== null);
  R.byName = G.byName('Lovedean Substation').map(r => r.id);
  R.nids = G.nodes.map(n => n.nid);
  R.dupNid = R.nids.length - new Set(R.nids).size;
  R.badNid = R.nids.filter(x => !/^(sub|ukpn|line|repd|pt):[A-Za-z0-9._\-~,+]{1,160}$/.test(x)).slice(0, 5);
  R.unkRec = u ? G.record(u.id).neighbours : 'none';
  process.stdout.write(JSON.stringify(R));
}, e => { process.stdout.write(JSON.stringify({ error: String(e) })); });
"""


def run_harness(tmp_path, mode='all'):
    if not shutil.which('node'):
        pytest.skip('node not installed')
    h = tmp_path / 'h.js'
    h.write_text(HARNESS)
    subs = GA / 'data' / 'grid_substations.geojson'
    r = subprocess.run(['node', str(h), str(JS), str(DATA), str(subs) if subs.exists() else '-', mode],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert 'error' not in out, out
    return out


def test_module_shell():
    js = JS.read_text()
    assert js.lstrip().startswith('/*') and re.search(r"\(function \(\) \{\s*'use strict';\s*if \(!window\.PILOT\) return;", js)
    assert "P.module('graph'" in js
    assert 'innerHTML' not in js and 'eval(' not in js and 'import(' not in js
    assert 'offline' in js and 'OpenStreetMap' in js
    assert '6371' not in js and '6378.137' in js
    if shutil.which('node'):
        assert subprocess.run(['node', '--check', str(JS)], capture_output=True).returncode == 0


def test_loader_api(tmp_path, graph):
    R = run_harness(tmp_path)
    assert R['before'] == {'nodes': 0, 'nb': None, 'path': None}
    assert R['mods'] == ['graph'] and 'graph:ready' in R['ev']
    assert R['status']['graph'] == 'ready'
    assert R['inferred'] == len(graph['nodes'])
    lv = R['lovedean']
    assert lv['name'] == 'Lovedean Substation' and lv['kv'] == 400 and lv['kind'] == 'substation' and lv['conn'] == 'inferred'
    assert R['nbLovedean'] and all(kv in (400, 275, 132) and k > 0 for _, kv, k in R['nbLovedean'])
    assert R['nbLovedean'] == sorted(R['nbLovedean'], key=lambda x: x[2])
    assert R['nbBad'] is None
    assert R['near'][0] == 's194' and R['near'][1] < 0.05
    assert len(R['near3']) == 3 and R['nearGraph400'] == 's1182'
    assert R['nearFar']
    assert R['nearBrute'][0] == R['nearBrute'][1]
    # Sizewell B -> Pembroke: straight line ~ 450 km; network route longer, not absurd
    p = R['p']
    assert p and p['first'] == 's1817' and p['last'] == 's5779' and p['coords'] == p['hops'] + 1 == len(p['kv']) + 1
    assert 450 < p['km'] < 1100
    assert R['p4'] and R['p4']['kv'] == [400] and R['p4']['km'] >= p['km'] - 1e-6
    assert R['pll'] and R['pll']['first'] == 's1817' and R['pll']['last'] == 's431' and R['pll']['km'] > 600
    assert R['self']['hops'] == 0 and R['self']['km'] == 0
    assert R['find'] and all(i in ('s1182', 's1368') for i in R['find'][:2])
    assert R['why0'].startswith('unknown node')
    # CONTRACT.md 3.2 / 3.3
    assert R['recKeys'][:8] == ['id', 'name', 'kind', 'kv', 'lat', 'lon', 'neighbours', 'source']
    assert R['rec']['id'] == 'sub:lovedean-substation-400' and R['byNid'] == 's194' and R['nbNids']
    assert R['byName'][0] == 'sub:lovedean-substation-400'
    assert R['dupNid'] == 0 and R['badNid'] == []


@pytest.mark.skipif(not GA.exists(), reason='no local GridAtlas release')
def test_loader_joins_unconnected_as_unknown(tmp_path, graph):
    R = run_harness(tmp_path)
    assert R['status']['all'] == 'ready' and R['n'] == 5800 + graph['stats']['junction_nodes']
    assert R['unknown'] == graph['stats']['substations_unconnected']
    u = R['unk']
    assert u['nb'] is None and u['path'] is None and 'unknown' in u['why']
    assert R['unkRec'] is None   # unknown, never "known to have none"
    assert R['dupNid'] == 0 and R['badNid'] == []


def test_loader_offline_stays_graph_only(tmp_path, graph):
    R = run_harness(tmp_path, 'offline')
    assert R['status']['graph'] == 'ready' and R['status']['all'].startswith('failed')
    assert R['unknown'] == 0 and R['n'] == len(graph['nodes'])
    assert R['p'] and R['p']['last'] == 's5779'


# ---------------------------------------------------------------- WP11 (NAV-3): ids for all 5,800, nidFor, coverage
# Lead decision 2: both apps use GRAPH's id rule sub:<slug(name)>-<kv>, ~N on clashes, sub:ga-N unnamed, pt:lat,lon.
# Lead decision 7: unknown voltage is never the 33 kV class.
GA_PREVIEW = Path(os.environ.get('GA_PREVIEW', '/tmp/vk/hwy/GATLAS/wt'))
GA_NAV = GA_PREVIEW / 'atlas/modules/202612061500-gridnav-navigate.js'
NID_RE = re.compile(r'^sub:(ga-\d+|[a-z0-9]+(-[a-z0-9]+)*-(400|275|132|66|33)(~\d+)?|[a-z0-9]+(-[a-z0-9]+)*(~\d+)?)$')

HARNESS_IDS = r"""
const fs = require('fs'), vm = require('vm');
const [js, data, subs, mode] = process.argv.slice(2);
const offline = mode === 'offline';
const PILOT = { module() { return this; }, emit() {},
  data: { GA: 'https://gridatlas.globalgrid2050.com/', fetchJSON(url) {
    if (url === 'graph.json') return Promise.resolve(JSON.parse(fs.readFileSync(data, 'utf8')));
    if (/grid_substations\.geojson$/.test(url) && !offline) return Promise.resolve(JSON.parse(fs.readFileSync(subs, 'utf8')));
    return Promise.reject(new Error('offline: not fetching ' + url)); } } };
const ctx = { window: { PILOT }, location: { search: '', href: 'http://localhost/pilot/' }, URL, Math, Promise, Float64Array, Int32Array, Uint8Array, console };
vm.createContext(ctx); vm.runInContext(fs.readFileSync(js, 'utf8'), ctx);
const G = PILOT.graph, R = {};
const gj = JSON.parse(fs.readFileSync(subs, 'utf8')), F = gj.features;
const row = k => ({ lat: F[k].geometry.coordinates[1], lon: F[k].geometry.coordinates[0], name: F[k].properties.name, ix: k });
R.before = { nidFor: G.nidFor(row(0)), nidForLL: G.nidFor(row(0).lat, row(0).lon, row(0).name), cov: G.coverage() };
const p = G.load({ all: false }).then(() => { R.graphOnly = { nidFor: G.nidFor(row(194)), cov: G.coverage() }; return G.load(); });
p.then(() => {
  R.cov = G.coverage(); R.caveat = G.caveat;
  R.nidForBad = [G.nidFor(null, null), G.nidFor(0, 0), G.nidFor(), G.nidFor({}), G.nidFor({ ix: 999999 })];
  R.rows = F.map((f, k) => {
    const n = G.get('s' + String(f.id).split(':').pop()), r = row(k), back = n && G.byId(n.nid);
    return [k, n ? n.id : null, n ? n.nid : null, n ? n.kv : null, back ? back.graphId : null,
            G.nidFor(r), G.nidFor(r.lat, r.lon, r.name), G.nidFor(r.lat, r.lon), n ? n.conn : null];
  });
  R.nearAll = [[53.736, -0.992], [51.5, -0.12], [57.47, -4.49], [50.9171, -1.0398]].map(([a, b]) => {
    const h = G.nearest(a, b, { all: true }); return h && h.node.kind; });
  R.nearAllN = G.nearest(51.5, -0.12, { all: true, n: 25 }).every(x => x.node.kind === 'substation');
  R.junctions = G.nodes.filter(n => n.kind === 'junction').length;
  process.stdout.write(JSON.stringify(R));
}, e => { process.stdout.write(JSON.stringify({ error: String(e), R })); });
"""


def run_ids(tmp_path, mode='all'):
    if not shutil.which('node'):
        pytest.skip('node not installed')
    subs = GA / 'data' / 'grid_substations.geojson'
    if not subs.exists():
        pytest.skip('no local GridAtlas release')
    h = tmp_path / 'ids.js'
    h.write_text(HARNESS_IDS)
    r = subprocess.run(['node', str(h), str(JS), str(DATA), str(subs), mode], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert 'error' not in out, out
    return out


def _bg():
    import importlib.util
    spec = importlib.util.spec_from_file_location('build_graph_wp11', Path(__file__).resolve().parent / 'build_graph.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture(scope='module')
def ids(tmp_path_factory):
    return run_ids(tmp_path_factory.mktemp('ids'))


def test_nidfor_and_coverage_unknown_before_join(ids):
    b = ids['before']
    assert b['nidFor'] is None and b['nidForLL'] is None
    assert b['cov'] == {'substations': None, 'connected': None, 'unconnected': None, 'all': 'off'}
    g = ids['graphOnly']   # graph.json loaded, full list not yet joined
    assert g['nidFor'] is None
    assert g['cov']['substations'] is None and g['cov']['unconnected'] is None and g['cov']['connected'] == 1497


def test_coverage_after_join_and_66kv_caveat(ids):
    assert ids['cov'] == {'substations': 5800, 'connected': 1497, 'unconnected': 4303, 'all': 'ready'}
    assert '66 kV' in ids['caveat'] and 'unknown, not absent' in ids['caveat'] and re.search(r'not live', ids['caveat'], re.I)


def test_every_substation_has_unique_id_and_round_trips(ids):
    rows = ids['rows']
    assert len(rows) == 5800
    assert all(r[1] == 's%d' % r[0] for r in rows), 'every source feature joined (graph or unknown)'
    nids = [r[2] for r in rows]
    assert len(set(nids)) == 5800, [n for n in nids if nids.count(n) > 1][:10]
    bad = [n for n in nids if not NID_RE.match(n)]
    assert bad == [], bad[:10]
    assert [r for r in rows if r[4] != r[1]] == [], 'byId(nid) -> same feature for all 5,800'
    assert sum(1 for r in rows if r[8] == 'unknown') == 4303 and sum(1 for r in rows if r[8] == 'inferred') == 1497


def test_nidfor_resolves_every_substation(ids):
    rows = ids['rows']
    by_row = [r for r in rows if r[5] != r[2]]
    assert by_row == [], by_row[:5]                       # subfind row {lat, lon, name, ix}: 5,800 of 5,800
    by_point_name = [r for r in rows if r[6] != r[2]]
    # point + name: only co-located sites with the same name stay ambiguous, and they give null, never a wrong id
    assert all(r[6] is None for r in by_point_name) and len(by_point_name) <= 6, by_point_name   # 5 in atlas-v9
    wrong = [r for r in rows if r[7] is not None and r[7] != r[2]]
    assert wrong == [], 'point only: an id or null, never another site'
    assert sum(1 for r in rows if r[7] == r[2]) > 5750
    assert ids['nidForBad'] == [None] * 5


def test_nearest_all_is_substations_only(ids):
    assert ids['junctions'] > 0
    assert ids['nearAll'] == ['substation'] * 4 and ids['nearAllN']


def test_unknown_voltage_is_never_class_33(ids, tmp_path):
    bg = _bg()
    assert bg.cls_of(None) is None and bg.cls_of(0) is None and bg.cls_of(-5) is None
    assert bg.cls_of(33000) == 33 and bg.cls_of(66000) == 66 and bg.cls_of(400000) == 400
    # every one of the 5,800: loader class == builder class, and an empty source voltage is null
    F = json.loads((GA / 'data' / 'grid_substations.geojson').read_text())['features']
    for k, n, nid, kv, *_ in ids['rows']:
        vs = bg.voltages((F[k].get('properties') or {}).get('voltage'))
        want = bg.cls_of(max(vs)) if vs else None
        assert kv == want, (k, F[k]['properties'].get('voltage'), kv, want)
        if not vs:
            assert kv is None
    # synthetic release: a connected substation with an empty voltage is stored as kv null by the builder
    rel = tmp_path / 'rel'
    (rel / 'data').mkdir(parents=True)
    pt = lambda i, lon, lat, v, name: {'type': 'Feature', 'id': 'grid_substations:%d' % i,
                                       'geometry': {'type': 'Point', 'coordinates': [lon, lat]},
                                       'properties': {'name': name, 'voltage': v}}
    fc = lambda fs: json.dumps({'type': 'FeatureCollection', 'features': fs})
    (rel / 'data' / 'grid_substations.geojson').write_text(fc([pt(0, -1.0, 52.0, '', 'Blank A'), pt(1, -1.1, 52.0, '400000', 'Full B')]))
    line = {'type': 'Feature', 'geometry': {'type': 'LineString', 'coordinates': [[-1.0, 52.0], [-1.05, 52.0], [-1.1, 52.0]]}, 'properties': {}}
    (rel / 'data' / 'grid_400kv.geojson').write_text(fc([line]))
    (rel / 'data' / 'grid_275kv.geojson').write_text(fc([]))
    (rel / 'data' / 'grid_132kv.geojson').write_text(fc([]))
    (rel / 'sha256sums.txt').write_text('')
    g = bg.build(str(rel))
    kv = {n[0]: n[3] for n in g['nodes']}
    assert kv == {'s0': None, 's1': 400}


GA_HARNESS = r"""
const fs = require('fs'), vm = require('vm'), crypto = require('crypto');
const [core, nav, graph, subs, dvjs] = process.argv.slice(2);
// GridAtlas preview: run its own network-model block verbatim (network model .. resolver hooks) on local files
const src = fs.readFileSync(nav, 'utf8');
const a = src.indexOf('// ------------------------------------------------------------------ network model');
const b = src.indexOf('// ------------------------------------------------------------------ resolver hooks');
if (a < 0 || b < a) throw new Error('preview module markers not found');
const files = { 'http://ga/tools/gridnav/pilot-graph.json': graph, 'http://ga/data/grid_substations.geojson': subs };
const W = {};
const ctx = { window: W, self: W, Math, Promise, Uint8Array, Map, Set, Array, String, JSON, TextDecoder, console, Object, setTimeout,
  crypto: { subtle: crypto.webcrypto.subtle },
  fetch: async u => { const buf = fs.readFileSync(files[u]); return { ok: true, status: 200, arrayBuffer: async () => buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.length) }; } };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(core, 'utf8'), ctx);
const body = `(function(){ 'use strict'; const W = window, G = window.GRIDNAV;
  const GRAPH_URL = 'http://ga/tools/gridnav/pilot-graph.json', SUBS_URL = 'http://ga/data/grid_substations.geojson';
  const GRAPH_SHA256 = 'c87b8b416280637c71cc72dd0b8108ef1731bc17dd53acae8fe626391c3b5be0';
  const SUBS_SOURCE = '', JUNCTION_SOURCE = '';
  const status = { errors: [] }; const note = e => status.errors.push(String(e && e.message || e));
  ${src.slice(a, b)}
  window.__ga = { loadModel, M, nodeByNid, status }; })();`;
vm.runInContext(body, ctx);
// Drone View loader on the same files
const PILOT = { module() { return this; }, emit() {}, data: { GA: 'x/', fetchJSON(url) {
  return Promise.resolve(JSON.parse(fs.readFileSync(url === 'graph.json' ? graph : subs, 'utf8'))); } } };
const dctx = { window: { PILOT }, location: { search: '', href: 'http://localhost/pilot/' }, URL, Math, Promise, Float64Array, Int32Array, Uint8Array, console };
vm.createContext(dctx); vm.runInContext(fs.readFileSync(dvjs, 'utf8'), dctx);
Promise.all([W.__ga.loadModel(), PILOT.graph.load()]).then(() => {
  const ga = {}, dv = {}, out = { mismatches: [], gaOnly: [], dvOnly: [], gaStatus: W.__ga.status };
  W.__ga.M.nodes.forEach(n => { ga[n.gid] = n.nid; });
  PILOT.graph.nodes.forEach(n => { dv[n.id] = n.nid; });
  for (const k in dv) { if (!(k in ga)) out.dvOnly.push(k); else if (ga[k] !== dv[k]) out.mismatches.push([k, dv[k], ga[k]]); }
  for (const k in ga) if (!(k in dv)) out.gaOnly.push(k);
  out.compared = Object.keys(dv).filter(k => k in ga).length;
  out.substations = Object.keys(dv).filter(k => k[0] === 's' && k in ga).length;
  // the preview resolves every Drone View substation id to the same GridAtlas feature
  out.resolveMiss = PILOT.graph.nodes.filter(n => n.kind === 'substation').filter(n => { const g = W.__ga.nodeByNid(n.nid); return !g || g.gid !== n.id; }).map(n => n.nid).slice(0, 20);
  out.clashSamples = PILOT.graph.nodes.filter(n => /~\d+$/.test(n.nid)).slice(0, 3).map(n => [n.nid, ga[n.id]]);
  out.iver = PILOT.graph.nodes.filter(n => /^iver\b/i.test(n.name || '')).map(n => [n.id, n.nid, ga[n.id]]);
  process.stdout.write(JSON.stringify(out));
}, e => { process.stdout.write(JSON.stringify({ error: String(e && e.stack || e) })); });
"""


@pytest.mark.skipif(not GA_NAV.exists(), reason='no GridAtlas preview worktree (GA_PREVIEW)')
def test_id_rule_matches_gridatlas_preview(tmp_path):
    """NAV-3 step 4: ids built by the GridAtlas preview module's own code and by pilot-graph.js, for all 5,800
    substations plus junctions, from the same atlas-v9 file. Prints the mismatch count; read only on the GridAtlas side."""
    if not shutil.which('node'):
        pytest.skip('node not installed')
    subs = GA / 'data' / 'grid_substations.geojson'
    if not subs.exists():
        pytest.skip('no local GridAtlas release')
    ga_graph = GA_PREVIEW / 'tools/gridnav/pilot-graph.json'
    assert hashlib.sha256(ga_graph.read_bytes()).hexdigest() == hashlib.sha256(DATA.read_bytes()).hexdigest(), \
        'GridAtlas preview pins a different graph.json'
    h = tmp_path / 'ga.js'
    h.write_text(GA_HARNESS)
    r = subprocess.run(['node', str(h), str(GA_PREVIEW / 'atlas/modules/gridnav-core.js'), str(GA_NAV), str(ga_graph),
                        str(subs), str(JS)], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert 'error' not in out, out
    print('id-rule comparison: compared %d nodes (%d substations); mismatches %d; only in Drone View %d; only in '
          'GridAtlas %d; resolve misses %d' % (out['compared'], out['substations'], len(out['mismatches']),
                                               len(out['dvOnly']), len(out['gaOnly']), len(out['resolveMiss'])))
    assert out['gaStatus']['errors'] == [], out['gaStatus']
    assert out['substations'] == 5800
    assert out['mismatches'] == [] and out['dvOnly'] == [] and out['gaOnly'] == [], out
    assert out['resolveMiss'] == [], out['resolveMiss']
    assert out['clashSamples'] and all(a == b for a, b in out['clashSamples'])


# ---------------------------------------------------------------- names as people type them (review R1 item 2, B02)
HARNESS_NAMES = r"""
const fs = require('fs'), vm = require('vm');
const [js, data, subs] = process.argv.slice(2);
const files = { 'graph.json': data };
const PILOT = { module() { return this; }, emit() {}, data: { GA: 'https://gridatlas.globalgrid2050.com/', fetchJSON(url) {
  if (files[url]) return Promise.resolve(JSON.parse(fs.readFileSync(files[url], 'utf8')));
  if (/grid_substations\.geojson$/.test(url)) return Promise.resolve(JSON.parse(fs.readFileSync(subs, 'utf8')));
  return Promise.reject(new Error('offline: not fetching ' + url)); } } };
const ctx = { window: { PILOT }, location: { search: '', href: 'http://localhost/pilot/' }, URL, Math, Promise, Float64Array, Int32Array, Uint8Array, console };
vm.createContext(ctx); vm.runInContext(fs.readFileSync(js, 'utf8'), ctx);
const G = PILOT.graph, R = {};
G.load().then(() => {
  const named = G.nodes.filter(n => n.kind === 'substation' && n.name);
  R.named = named.length; R.status = G.status.all;
  R.sjw = G.find('st johns wood', 3).map(n => n.name);
  R.bs = G.find('bishops stortford', 3).map(n => n.name);
  R.anyOrder = G.find('stortford bish', 3).map(n => n.name);
  R.midWord = G.find('ortford', 3).map(n => n.name);            // a query word must START a word of the name
  R.keys = ["St John's Wood substation", 'Bishop’s Stortford', 'A & B-C  Sub/Station'].map(G.typedKey);
  R.empty = [G.find('').length, G.find('   ').length, G.find("'").length];
  // every named substation: its name without punctuation finds it in the first 10
  const miss = [];
  for (const n of named) {
    const q = n.name.replace(/['’‘`]/g, '').replace(/[^A-Za-z0-9 ]+/g, ' ').replace(/\s+/g, ' ').trim();
    if (!G.find(q, 10).includes(n)) miss.push(n.name);
  }
  R.miss = miss;
  // byName: a name shared by several features returns all of them (AMBIGUOUS stays); an "X Substation" alone resolves "X"
  const cnt = {}; named.forEach(n => { cnt[n.name] = (cnt[n.name] || 0) + 1; });
  R.shared = Object.entries(cnt).filter(([k, v]) => v > 1 && /^[A-Za-z]/.test(k)).slice(0, 12).map(([k, v]) => {
    const want = named.filter(n => n.name === k).map(n => n.nid).sort(), got = G.byName(k).map(r => r.id).sort();
    return [k, v, want.every(x => got.includes(x)), got.length];
  });
  R.kemsley = G.byName('Kemsley').map(r => [r.id, r.name]);
  R.kemsleyFull = G.byName('kemsley substation').map(r => r.id);
  R.lovedean = G.byName('Lovedean').map(r => r.id);
  process.stdout.write(JSON.stringify(R));
}, e => { process.stdout.write(JSON.stringify({ error: String(e) })); });
"""


@pytest.mark.skipif(not GA.exists(), reason='no local GridAtlas release')
def test_names_match_the_way_people_type(tmp_path):
    if not shutil.which('node'):
        pytest.skip('node not installed')
    h = tmp_path / 'names.js'
    h.write_text(HARNESS_NAMES)
    r = subprocess.run(['node', str(h), str(JS), str(DATA), str(GA / 'data' / 'grid_substations.geojson')],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    R = json.loads(r.stdout)
    assert 'error' not in R, R
    assert R['status'] == 'ready'
    assert R['sjw'][0] == "St John's Wood substation", R['sjw']
    assert R['bs'][0] == "Bishop's Stortford Substation", R['bs']
    assert R['anyOrder'][0] == "Bishop's Stortford Substation", R['anyOrder']
    assert "Bishop's Stortford Substation" not in R['midWord'], R['midWord']
    assert R['keys'] == ['st johns wood substation', 'bishops stortford', 'a and b c sub station'], R['keys']
    assert R['empty'] == [0, 0, 0]
    found = R['named'] - len(R['miss'])
    print(f"\ntyped-name check: {found} of {R['named']} named substations found in the first 10 by their name without punctuation;"
          f" {len(R['miss'])} not: {sorted(set(R['miss']))[:6]}")
    # the only misses allowed are placeholder names with no words of their own (e.g. "______ 33 kV Substation"), which
    # reduce to the same few words as dozens of other sites: true ambiguity, not a matching fault
    assert all(not re.sub(r'(?i)\b(\d+\s*kv|substation)\b', '', re.sub(r'[^A-Za-z0-9 ]', ' ', m)).strip() for m in R['miss']), R['miss'][:10]
    assert found >= 4400, found
    assert R['shared'] and all(ok and n >= v for _, v, ok, n in R['shared']), R['shared']
    assert R['kemsley'] == [['sub:kemsley-substation-400', 'Kemsley Substation']], R['kemsley']
    assert R['kemsleyFull'] == ['sub:kemsley-substation-400'], R['kemsleyFull']
    assert R['lovedean'] == ['sub:lovedean-substation-400'], R['lovedean']


# ---------------------------------------------------------------- B01 (review R1 item 1): hops land on substations
HARNESS_HOPS = r"""
const fs = require('fs'), vm = require('vm');
const [js, data] = process.argv.slice(2);
const PILOT = { module() { return this; }, emit() {}, data: { GA: 'https://gridatlas.globalgrid2050.com/', fetchJSON(url) {
  if (url === 'graph.json') return Promise.resolve(JSON.parse(fs.readFileSync(data, 'utf8')));
  return Promise.reject(new Error('offline: not fetching ' + url)); } } };
const ctx = { window: { PILOT }, location: { search: '', href: 'http://localhost/pilot/' }, URL, Math, Promise, Float64Array, Int32Array, Uint8Array, console };
vm.createContext(ctx); vm.runInContext(fs.readFileSync(js, 'utf8'), ctx);
const G = PILOT.graph, R = { before: G.hops('s194') };
const raw = fs.readFileSync(data);
G.load({ all: false }).then(() => {
  const subs = G.nodes.filter(n => n.kind === 'substation' && G.neighbours(n.id));
  R.connected = subs.length; R.bad = []; R.nulls = 0; R.junctionFirst = 0; R.deg1 = 0; R.through = 0;
  for (const s of subs) {
    const h = G.hops(s.id);
    if (G.neighbours(s.id).some(x => x.node.kind === 'junction')) R.junctionFirst++;
    if (!h) { R.nulls++; continue; }
    if (h.length === 1) R.deg1++;
    for (const x of h) {
      if (x.node.kind !== 'substation' || /^pt:/.test(x.nid) || x.id === s.id || !(x.km > 0) || x.through.some(t => t.kind !== 'junction'))
        R.bad.push([s.id, x.id]);
      R.through += x.through.length;
    }
    // km is the summed edge length along through
    const x = h[0]; let k = 0, prev = s;
    for (const t of x.through.concat([x.node])) { const e = G.neighbours(prev.id).filter(n => n.id === t.id).sort((a, b) => a.km - b.km)[0]; if (!e) { R.bad.push([s.id, 'gap']); break; } k += e.km; prev = t; }
    if (Math.abs(k - x.km) > 1e-6) R.bad.push([s.id, 'km', k, x.km]);
  }
  R.unknownId = G.hops('zzz'); R.junctionStart = (() => { const j = G.nodes.find(n => n.kind === 'junction'); const h = G.hops(j.id); return h && h.every(x => x.node.kind === 'substation'); })();
  R.rec = G.record('s194').neighbours.length; R.sameFile = raw.equals(fs.readFileSync(data));
  process.stdout.write(JSON.stringify(R));
}, e => process.stdout.write(JSON.stringify({ error: String(e) })));
"""


def test_b01_hops_land_on_substations(tmp_path, graph):
    if not shutil.which('node'):
        pytest.skip('node not installed')
    h = tmp_path / 'hops.js'
    h.write_text(HARNESS_HOPS)
    r = subprocess.run(['node', str(h), str(JS), str(DATA)], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    R = json.loads(r.stdout)
    assert 'error' not in R, R
    assert R['before'] is None and R['unknownId'] is None
    assert R['connected'] == 1497 == graph['stats']['substations_connected']
    assert R['bad'] == [], R['bad'][:5]
    assert R['nulls'] == 0          # every connected substation reaches at least one other substation
    assert R['junctionFirst'] == 656 and R['through'] > 0
    assert R['junctionStart'] is True and R['rec'] >= 1 and R['sameFile']
    print(f"hops: {R['connected']} connected substations, {R['junctionFirst']} with a junction neighbour, {R['deg1']} with one hop")
