"""SUN-1: the swarm as Kuipers. No browser, no network (pytest; node runs the engine).

1. Placement. The engine is the universes' repokuiper.js (run in node by engine_layout.cjs). Given the swarm's places
   (d.polar: clusters in hex cells by c, runs by the wafer law on cj; coordinator's decision on K01) it draws exactly
   the K01 law, coded independently here; the hex cell is the Wafer view's own function; no two cells overlap and no
   two runs in a cell are closer than a 44 px tap on a 390 px phone; an arrival moves nothing. Without d.polar the
   engine still gives build.py layout() and a Kuiper index universe's coordinates for the same ordinals (k).
2. The shape: bodies = runs, rings = the index's clusters, keys as stated (run k = sha256(key)[:32], ring k =
   sha256('group:'+label)[:32]), seq never used as k, edges from uses / used_by.
3. Static: the only external host the page reads is raw.githubusercontent.com; swarm code holds no placement law.
Fixture: a copy of the live ledger, fixtures/runs-index.json (SWARM-20261206 runs/index.json, 2026-12-06 17:39Z).
"""
import json
import math
import os
import re
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
EXPLORE = os.path.dirname(HERE)
RK = os.path.join(EXPLORE, 'repokuiper')
sys.path.insert(0, RK)
import build as kb  # noqa: E402
import kuiper_galaxy as kg  # noqa: E402

FIX = os.path.join(HERE, 'fixtures', 'runs-index.json')
PAGE_FILES = ['index.html', 'swarm.js', 'swarm-data.js', 'swarm.css']


@pytest.fixture(scope='module')
def ix():
    with open(FIX, encoding='utf-8') as fh:
        return json.load(fh)


def engine(path, *flags):
    out = subprocess.run(['node', os.path.join(HERE, 'engine_layout.cjs'), str(path)] + list(flags), capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


@pytest.fixture(scope='module')
def eng():
    return engine(FIX)


@pytest.fixture(scope='module')
def eng_k():
    return engine(FIX, '--no-polar')


# the K01 law, coded here from reports/K01-work/k01_measure.py (hex_cell, wafer_die) and visual/app.js:171-187
G32, R0 = 2654435769, 1000.0
RING = 0.24 * R0
PITCH = RING / 0.49


def hex_cell(i):
    if i == 0:
        return 0.0, 0.0
    ring = 1
    while 1 + 3 * ring * (ring + 1) <= i:
        ring += 1
    j = i - (1 + 3 * ring * (ring - 1))
    side, off = divmod(j, ring)
    dirs = [(1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1)]
    q, r = dirs[4][0] * ring, dirs[4][1] * ring
    for s in range(side):
        q, r = q + dirs[s][0] * ring, r + dirs[s][1] * ring
    q, r = q + dirs[side][0] * off, r + dirs[side][1] * off
    return q + r / 2.0, r * math.sqrt(3) / 2


def cap_of(n):
    c = 1
    while c < n:
        c *= 2
    return c


def k01_places(ix):
    """{cluster: (x, y)}, {run id: (x, y)} at t = 0 by the decided law, from the ledger's c and cj."""
    runs = ix['runs']
    cell = {}
    for r in runs:
        cell.setdefault(r['cluster'], r['c'])
    n = {}
    for r in runs:
        n[r['cluster']] = max(n.get(r['cluster'], 0), r['cj'] + 1)
    cen = {l: (hex_cell(c)[0] * PITCH, hex_cell(c)[1] * PITCH) for l, c in cell.items()}
    pos = {}
    for r in runs:
        cx, cy = cen[r['cluster']]
        rad = RING * 0.94 * math.sqrt((r['cj'] + 0.5) / cap_of(n[r['cluster']]))
        th = 2 * math.pi * ((r['cj'] * G32) % 4294967296) / 4294967296.0
        pos[r['id']] = (cx + rad * math.cos(th), cy + rad * math.sin(th))
    return cen, pos


def close(a, b, tol=1e-9):
    return all(abs(x - y) <= tol for p, q in zip(a, b) for x, y in zip(p, q))


# ------------------------------------------------------------------ 1. placement is the engine's

def test_engine_draws_the_decided_law(eng, ix):
    D, L = eng['D'], eng['layout']
    cen, pos = k01_places(ix)
    for f, xy in zip(D['folders'][1:], L['folders'][1:]):
        assert abs(xy[0] - cen[f[0]][0]) < 1e-6 and abs(xy[1] - cen[f[0]][1]) < 1e-6, f[0]
        assert abs(xy[2] - RING) < 1e-9
    for f, xy in zip(D['files'], L['files']):
        assert math.hypot(xy[0] - pos[f[0]][0], xy[1] - pos[f[0]][1]) < 1e-6, f[0]
    assert D['ordinals']['recorded'] is True


def test_hex_cell_is_the_wafer_views_own():
    with open(os.path.join(EXPLORE, 'visual', 'app.js'), encoding='utf-8') as fh:
        app = fh.read()
    m = re.search(r"  function hexCell\(i\) \{\n.*?\n  \}\n", app, re.S)
    assert m, 'hexCell not found in visual/app.js'
    body = m.group(0).strip()
    mine = read('swarm-data.js')
    assert '\n'.join(l.strip() for l in body.splitlines()[1:]) in '\n'.join(l.strip() for l in mine.splitlines()), 'port differs'
    out = subprocess.run(['node', '-e', body + '; const S = require(process.argv[1]); let bad = 0;'
                          'for (let i = 0; i < 400; i++) { const a = hexCell(i), b = S.hexCell(i); if (a[0] !== b[0] || a[1] !== b[1]) bad++; }'
                          'console.log(bad)', os.path.join(HERE, 'swarm-data.js')], capture_output=True, text=True, timeout=30)
    assert out.stdout.strip() == '0', out.stderr


def test_no_overlap_and_a_tap_apart_on_a_phone(eng):
    """K01 section 2: a ring fitted to a 390 px phone has a 180 px radius; a tap is 44 px."""
    D, L = eng['D'], eng['layout']
    F = L['folders'][1:]
    near = min(math.hypot(a[0] - b[0], a[1] - b[1]) for i, a in enumerate(F) for b in F[i + 1:])
    assert near >= 2 * RING, near
    px = 180.0 / RING
    by = {}
    for f, xy in zip(D['files'], L['files']):
        by.setdefault(f[1], []).append(xy)
    worst = min(math.hypot(a[0] - b[0], a[1] - b[1]) * px for ps in by.values() for i, a in enumerate(ps) for b in ps[i + 1:])
    assert worst >= 44, worst


def test_engine_law_without_polar_is_the_universe_law(eng_k):
    D, L = eng_k['D'], eng_k['layout']
    fx, files = kb.layout(D['folders'], D['files'], D['band'])
    assert len(L['files']) == len(files) == len(D['files'])
    assert close(L['files'], files), 'engine positions differ from build.py layout()'
    assert close(L['folders'], [list(f) for f in fx])


def test_same_ordinals_give_a_kuiper_index_universe(eng_k, ix):
    """A Kuiper index universe (repositories grouped by kuiper_galaxy.cluster_index) whose bodies carry the runs'
    ordinals and whose groups are the clusters lands every body where the engine puts it by its own law (k)."""
    D, L = eng_k['D'], eng_k['layout']
    labels = [f[0] for f in D['folders'][1:]]
    idx = {'files': [[r[0], 0, r[2], r[3], 0, 1, '', r[0], '', '', 0, [], '', '', '', ''] for r in D['files']]}
    gal = {'communities': [[l, '', [f[0] for f in D['files'] if D['folders'][f[1]][0] == l]] for l in labels]}
    kg.cluster_index(idx, gal)
    assert idx['folders'] == D['folders']
    assert idx['band'] == D['band']
    _, files = kb.layout(idx['folders'], idx['files'], idx['band'])
    assert close(L['files'], files)


def test_engine_file_is_the_estate_engine_unchanged(eng):
    import hashlib
    with open(os.path.join(RK, 'repokuiper.js'), 'rb') as fh:
        assert hashlib.sha256(fh.read()).hexdigest() == eng['engine_sha256']
    assert not os.path.exists(os.path.join(HERE, 'repokuiper.js')), 'no fork of the engine in swarm/'


def test_an_arrival_moves_no_body(ix, tmp_path):
    """Identity is position: a new run (next cj in a cluster below its capacity) and a new cluster (next c) leave
    every other body exactly where it was. (Passing a power of two zooms that one cell evenly: K01 section 2.)"""
    more = json.loads(json.dumps(ix))
    count = {}
    for r in more['runs']:
        count[r['cluster']] = count.get(r['cluster'], 0) + 1
    lane = next(l for l, n in count.items() if n < cap_of(n))
    c_of = {r['cluster']: r['c'] for r in more['runs']}
    a = dict(more['runs'][1]); a.update(id='ZZ-A', key='x/ZZ-A.json', k=kb.ordinal('x/ZZ-A.json'), cluster=lane, c=c_of[lane], cj=count[lane], seq=9998)
    b = dict(more['runs'][1]); b.update(id='ZZ-B', key='x/ZZ-B.json', k=kb.ordinal('x/ZZ-B.json'), cluster='new lane', c=max(c_of.values()) + 1, cj=0, seq=9999)
    more['runs'] += [a, b]
    more['clusters']['new lane'] = 1
    p = tmp_path / 'more.json'
    p.write_text(json.dumps(more))
    x, y = engine(FIX), engine(p)
    pa = {f[0]: xy for f, xy in zip(x['D']['files'], x['layout']['files'])}
    pb = {f[0]: xy for f, xy in zip(y['D']['files'], y['layout']['files'])}
    assert len(pb) == len(pa) + 2
    assert all(pa[k] == pb[k] for k in pa)


# ------------------------------------------------------------------ 2. the shape

def test_bodies_rings_keys_and_edges(eng, ix):
    D = eng['D']
    assert [f[0] for f in D['files']] == [r['id'] for r in ix['runs']]
    assert [f[0] for f in D['folders'][1:]] == list(ix['clusters'])
    for f in D['folders'][1:]:
        assert f[1] == 0 and f[2] == kb.ordinal('group:' + f[0])
    seqs = {r['id']: r['seq'] for r in ix['runs']}
    for f, r in zip(D['files'], ix['runs']):
        assert f[2] == r['k'] == kb.ordinal(r['key'])          # the universes' key, from the ledger
        assert D['folders'][f[1]][0] == r['cluster']
        assert [m for m in f[11]] == ['turn %d' % n['n'] for n in sorted(r.get('notes') or [], key=lambda n: n['n'])]
    assert any(f[2] != seqs[f[0]] for f in D['files'])
    ids = [r['id'] for r in ix['runs']]
    want = set()
    for r in ix['runs']:
        want |= {(ids.index(r['id']), ids.index(u)) for u in r['uses'] if u in ids and u != r['id']}
        want |= {(ids.index(u), ids.index(r['id'])) for u in r['used_by'] if u in ids and u != r['id']}
    assert {(a, b) for a, b, _ in D['edges']} == want and want


def test_counts_and_honesty_helpers():
    out = subprocess.run(['node', '-e', """
const S=require(process.argv[1]); const ix=require(process.argv[2]);
const c=S.tally(ix); const a=S.activeRuns(ix).length;
const r={started:'2026-12-06T10:00:00Z',ended:null,updated:null};
console.log(JSON.stringify({c,a,m:S.minutes(r),el:S.elapsed(3723000),
  sw:[S.swarmFolder('?swarm=../x'),S.swarmFolder('?swarm=SESSIONS/A/B'),S.swarmFolder('?swarm=https://evil.example/x')],
  raw:S.rawUrl('A/PACKAGES.json#WP01'),bad:S.rawUrl('https://evil.example/x'),
  pick:S.pick(JSON.stringify({packages:[{id:'WP01',prompt:'do it'}]}),'WP01').slice(0,5)}));
""", os.path.join(HERE, 'swarm-data.js'), FIX], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    d = json.loads(out.stdout)
    with open(FIX, encoding='utf-8') as fh:
        runs = json.load(fh)['runs']
    assert d['c']['active'] == d['a'] == sum(r['status'] == 'active' for r in runs)
    assert d['c']['queued'] == sum(r['status'] == 'queued' for r in runs)
    assert d['m'] is None                                        # no end and no update: unknown, never zero
    assert d['el'] == '1:02:03'
    assert d['sw'] == ['SESSIONS/2026-12-05-EXPLORE-CODE-20/SWARM-20261206', 'SESSIONS/A/B',
                       'SESSIONS/2026-12-05-EXPLORE-CODE-20/SWARM-20261206']
    assert d['raw'] == {'url': 'https://raw.githubusercontent.com/Ventusltd/neural-link-between-agents/main/A/PACKAGES.json', 'frag': 'WP01'}
    assert d['bad'] is None and d['pick'] == 'do it'


# ------------------------------------------------------------------ 3. static

def read(name):
    with open(os.path.join(HERE, name), encoding='utf-8') as fh:
        return fh.read()


def test_only_external_host_is_raw_githubusercontent():
    """Everything the page loads or fetches is same-folder or raw.githubusercontent.com. github.com appears only as
    a link the reader may follow (a product branch or commit), never as something the page reads."""
    js = read('swarm.js') + read('swarm-data.js')
    css = read('swarm.css')
    page = read('index.html')
    hosts = set(re.findall(r'https?://([A-Za-z0-9.-]+)', js + css + page))
    assert hosts <= {'raw.githubusercontent.com', 'github.com'}, hosts
    # loads: script/link/img src or href in the page, url() in css, import, and every fetch() argument
    for m in re.finditer(r'<(?:script|link|img|iframe)[^>]+(?:src|href)="([^"]+)"', page):
        assert '://' not in m.group(1), m.group(0)
    assert 'url(' not in css and 'import ' not in js and '@import' not in css
    fetches = re.findall(r'fetch\(([^,)]+)', js)
    assert fetches and set(f.strip() for f in fetches) <= {'URL_IX', 'u.url'}, fetches
    assert re.search(r"RAW = 'https://raw\.githubusercontent\.com/", read('swarm-data.js'))
    assert "'https://github.com/' + p.repo" in js and 'github.com' not in read('swarm-data.js')
    assert 'cdn' not in (js + page).lower()


def test_placement_only_in_the_law_and_never_by_rank():
    """swarm.js places nothing; swarm-data.js places only from issued ordinals (c, cj), in hexCell and waferPolar."""
    strip = lambda js: re.sub(r"'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`", "''", re.sub(r"//[^\n]*", '', js))
    code = strip(read('swarm.js'))
    for law in ('0.618', '2654435769', 'PHI32', '2.39996', 'Math.sqrt(', 'Math.cos(', 'hexCell', 'waferPolar'):
        assert law not in code, law
    data = strip(read('swarm-data.js'))
    assert data.count('Math.sqrt(') == 2           # hexCell's sqrt(3) and the wafer radius
    assert 'Math.imul(cj, PHI32)' in data and 'hexCell(ord.c[f[0]])' in data and 'waferPolar(ord.cj[r.id]' in data
    assert 'indexOf(r' not in data and 'findIndex' not in data
    assert 'repokuiper.js' in read('swarm.js') and 'KUIPER.use(' in read('swarm.js')


def test_registered_like_the_kuiper_pages():
    sys.path.insert(0, EXPLORE)
    import extras
    ex = next(e for e in extras.EXTRAS if e['slug'] == 'swarm')
    copy = ex['steps'][0]['copy']
    assert {'repokuiper/repokuiper.js', 'repokuiper/repokuiper.css'} <= set(copy)
    assert {'swarm/' + f for f in PAGE_FILES} <= set(copy)
    assert 'swarm' in extras.SVG
    page = read('index.html')
    assert 'href="../kuiper/index.html"' in page and 'href="../more.html"' in page


def test_phone_rules_in_css_and_wording():
    css, page = read('swarm.css'), read('index.html')
    assert 'min-height:44px' in css and 'color-scheme:dark' in css and 'overflow-x:hidden' in css
    assert 'can lag by a few minutes' in page and 'never zero' in page and 'not assumed finished' in page
    for w in ('lorem', 'TODO'):
        assert w not in page
