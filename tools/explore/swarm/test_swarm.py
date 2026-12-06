"""SUN-1: the swarm as Kuipers. No browser, no network (pytest; node runs the engine).

1. Placement is the engine's own function: repokuiper.js itself (unchanged, run in node by engine_layout.cjs) lays out
   the fixture ledger, and its coordinates equal build.py layout() (the universes' reference law) and those of a Kuiper
   index universe made by kuiper_galaxy.cluster_index for the same ordinals.
2. The shape: bodies = runs, rings = the index's clusters, keys as stated (run k = sha256(key)[:32], ring k =
   sha256('group:'+label)[:32]), seq never used as k, edges from uses / used_by.
3. Static: the only external host the page reads is raw.githubusercontent.com; swarm code holds no placement law.
Fixture: a copy of the live ledger, fixtures/runs-index.json (SWARM-20261206 runs/index.json, 2026-12-06 17:39Z).
"""
import json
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


@pytest.fixture(scope='module')
def eng():
    out = subprocess.run(['node', os.path.join(HERE, 'engine_layout.cjs'), FIX], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def close(a, b, tol=1e-9):
    return all(abs(x - y) <= tol for p, q in zip(a, b) for x, y in zip(p, q))


# ------------------------------------------------------------------ 1. placement is the engine's

def test_engine_layout_is_the_universe_law(eng):
    D, L = eng['D'], eng['layout']
    fx, files = kb.layout(D['folders'], D['files'], D['band'])
    assert len(L['files']) == len(files) == len(D['files'])
    assert close(L['files'], files), 'engine positions differ from build.py layout()'
    assert close(L['folders'], [list(f) for f in fx])


def test_same_ordinals_give_a_kuiper_index_universe(eng, ix):
    """A Kuiper index universe (repositories grouped by kuiper_galaxy.cluster_index) whose bodies carry the runs'
    ordinals and whose groups are the clusters lands every body where the swarm page's engine puts it."""
    D, L = eng['D'], eng['layout']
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
    """Identity is position: add a run and a cluster, every other body keeps its coordinates exactly."""
    more = json.loads(json.dumps(ix))
    new = dict(more['runs'][1]); new.update(id='ZZ-NEW', key='x/ZZ-NEW.json', k=kb.ordinal('x/ZZ-NEW.json'), cluster='new lane', seq=9999)
    more['runs'].insert(0, new)
    more['clusters']['new lane'] = 1
    p = tmp_path / 'more.json'
    p.write_text(json.dumps(more))
    run = lambda f: json.loads(subprocess.run(['node', os.path.join(HERE, 'engine_layout.cjs'), str(f)], capture_output=True, text=True, timeout=60).stdout)
    a, b = run(FIX), run(p)
    pa = {f[0]: xy for f, xy in zip(a['D']['files'], a['layout']['files'])}
    pb = {f[0]: xy for f, xy in zip(b['D']['files'], b['layout']['files'])}
    assert len(pb) == len(pa) + 1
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


def test_no_placement_and_no_rank_in_swarm_code():
    js = read('swarm.js') + read('swarm-data.js')
    # code only: drop comments and string literals (the law is stated in words on the page and in D.law)
    code = re.sub(r"//[^\n]*", '', js)
    code = re.sub(r"'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`", "''", code)
    for law in ('0.618', '2654435769', '2.39996', 'Math.sqrt(', 'Math.cos(', 'GA =', '.sort((a, b) => a.k', 'indexOf(r)'):
        assert law not in code, law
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
