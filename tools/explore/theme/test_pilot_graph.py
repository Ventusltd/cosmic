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
  data: { GA: 'https://ventusltd.github.io/gridatlas/', fetchJSON(url) {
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
