"""Tests for props.py and experiments/exp.py (QUANTA-19).  python3 -m pytest -q test_props.py"""
import json
import os
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import props  # noqa: E402

EXP_DIR = '/tmp/vk/periodic/experiments'
PAGES = ['index', 'reactions', 'decay', 'isotopes', 'periodicity', 'barcode']


def tiny_graph():
    files = []
    for i, (repo, path, role, lines) in enumerate([
            ('a', 'lib/core.js', 'transform', 100), ('a', 'app/202601011200/page.html', 'render', 50),
            ('b', 'x/use.js', 'render', 30), ('b', 'x/use2.js', 'test', 20), ('c', 'z.py', 'ingest', 10)]):
        files.append({'id': i, 'repo': repo, 'path': path, 'role': role, 'lines': lines, 'imports': [],
                      'imports_external': [], 'defines': []})
    files[1]['imports'] = [0]
    files[2]['imports'] = [0]
    files[3]['imports'] = [2]
    files[0]['defines'] = ['f', 'g']
    files[0]['imports_external'] = ['node:fs']
    edges = [[1, 0, 'import', ''], [2, 0, 'import', ''], [3, 2, 'import', ''], [4, 0, 'comment-url', '']]
    return {'cut': 't', 'files': files, 'edges': edges, 'roles': [{'id': r} for r in ['ingest', 'transform', 'render', 'test']],
            'repos': [{'repo': r, 'commit': 'c' * 40} for r in 'abc']}


@pytest.fixture
def tctx(tmp_path):
    blobs = tmp_path / 'blobs.tsv'
    blobs.write_text('b1\ta\tapp/202601011200/page.html\nb0\ta\tapp/202601010000/page.html\nb2\ta\tapp/202512310000/page.html\n')
    return props.load_ctx(graph='tiny', g=tiny_graph(), blobs=str(blobs))


def test_mass_valence(tctx):
    assert props.mass(tctx, [0, 1]) == 150
    assert props.valence(tctx, [0]) == 1 + 2          # node:fs + f, g
    assert props.valence(tctx, [1]) == 1              # imports file 0 (outside the element)
    assert props.valence(tctx, [0, 1]) == 3           # internal import not counted


def test_electronegativity_and_reach(tctx):
    assert props.in_reach(tctx, [0]) == (2, 3)       # comment-url edge excluded
    assert props.electronegativity(tctx, [0]) == round(0.5 * 1.584962500721156 + 0.5 * 2, 4)
    assert props.electronegativity(tctx, [4]) == 0


def test_reactivity_and_spectrum(tctx):
    assert props.reactivity(tctx, [0]) == 1           # only 2->0 crosses repos (1->0 same repo, 4->0 excluded)
    assert props.spectrum(tctx, [0, 1]) == [0.0, 0.5, 0.5, 0.0]


def test_versions_half_life_stability(tctx):
    fam = props.version_family(tctx, 1)
    assert [p for _, p, _ in fam] == ['app/202512310000/page.html', 'app/202601010000/page.html', 'app/202601011200/page.html']
    assert props.half_life(tctx, [1]) == 0.75         # gaps 1.0 d and 0.5 d -> median 0.75
    assert props.isotopes(tctx, [1])['versions'] == 2
    assert props.stability(tctx, [1])[0] == 'unsettled'
    assert props.stability(tctx, [0]) == ('settled', 'no drift, no disagreeing copies, no versions')
    assert props.stability(tctx, [1], 'SETTLED')[0] == 'settled'


def test_graph_only_fallback(tctx):
    res = props.compute_all(tctx)
    assert res['membership_source'].startswith('build_graph')
    assert res['counts']['member_files'] == 5
    assert any('identity' in x for x in res['not_measured'])


def test_cli_graph_only(tmp_path):
    g = tmp_path / 'build_graph.json'
    g.write_text(json.dumps(tiny_graph()))
    out = tmp_path / 'p.json'
    subprocess.run([sys.executable, os.path.join(HERE, 'props.py'), '--graph', str(g), '--out', str(out)], check=True)
    d = json.loads(out.read_text())
    assert d['schema'] == props.SCHEMA and d['inputs']['identity'] is None and len(d['elements']) == 5


def test_stamp_time():
    assert props.stamp_time('x/202609051921/y.js').strftime('%Y%m%d%H%M') == '202609051921'
    assert props.stamp_time('x/20260905/y.js').strftime('%Y%m%d') == '20260905'
    assert props.stamp_time('x/y.js') is None


real = pytest.mark.skipif(not os.path.exists(props.DEFAULTS['graph']), reason='team machine inputs absent')


@real
def test_real_props_deterministic():
    a = props.compute_all(props.dev_ctx())
    b = props.compute_all(props.dev_ctx())
    assert props.digest(a['elements']) == props.digest(b['elements'])
    assert {p['key'] for p in a['properties']} >= {'mass', 'valence', 'electronegativity', 'isotopes', 'half_life_days',
                                                     'stability', 'reactivity', 'spectrum'}
    for e in a['elements'].values():
        assert e['stability'] in ('settled', 'unsettled')
        assert 0.7 <= e['electronegativity_pauling'] <= 4.0
        if e['members']:
            assert abs(sum(e['spectrum']) - 1) < 0.01 and e['evidence']


@real
def test_metrics_written():
    m = json.load(open(os.path.join(EXP_DIR, 'metrics.json')))
    assert set(m['experiments']) == {'reactions', 'decay', 'isotopes', 'periodicity', 'barcode'}
    for r in m['experiments'].values():
        assert r['verdict'] in ('reveals', 'marginal', 'no') and r['basis']


@real
@pytest.mark.parametrize('vp', [(390, 844), (1366, 768)])
def test_pages_playwright(vp):
    pw = pytest.importorskip('playwright.sync_api')
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={'width': vp[0], 'height': vp[1]})
        errs, net = [], []
        pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.on('request', lambda r: net.append(r.url) if not r.url.startswith(('file:', 'data:')) else None)
        for n in PAGES:
            pg.goto('file://%s/%s.html' % (EXP_DIR, n))
            pg.wait_for_timeout(250)
            assert pg.evaluate('document.documentElement.scrollWidth') <= vp[0], n
            if n != 'index':
                assert pg.evaluate("document.getElementById('cv').height") > 50, n
                box = pg.locator('#cv').bounding_box()
                pg.mouse.move(box['x'] + box['width'] / 2, box['y'] + box['height'] / 3)
        if True:
            pg.goto('file://%s/periodicity.html' % EXP_DIR)
            pg.click('#ctl button[data-k=isotopes]')
        b.close()
    assert errs == [] and net == []
