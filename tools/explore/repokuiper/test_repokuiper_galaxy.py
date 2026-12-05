"""Tests for the K4 estate galaxy: kuiper_galaxy.py (build hook) and repokuiper-galaxy.js/.css. pytest, no network.

The Playwright part (skipped when Playwright or Chromium is missing) serves a synthetic build over 127.0.0.1 and checks
the galaxy in the browser at 390x844 and 1366x768: no page errors, arcs and tour loaded, a star opens into its own
folders and files with the SAME positions as build.py layout() (the placement law), a tour runs to the end, no
sideways scroll.
"""
import functools
import http.server
import json
import os
import re
import sys
import threading

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build as kb  # noqa: E402
import kuiper_galaxy as kg  # noqa: E402

CUT = '2026-12-05T00:00:00+00:00'
PALETTE = {'#000', '#0b0e14', '#2f343d', '#fff', '#a6adbb', '#66ccff', '#00ffff'}


def graph():
    """Five repositories: alpha<->beta linked hard, gamma linked to beta once, delta and epsilon alone."""
    files = []
    tree = {'alpha': ['a/x.js', 'a/y.js', 'a/deep/er/z.js', 'b/z.py', 'main.html'], 'beta': ['m.js', 'n/o.js', 'n/p.js'],
            'gamma': ['g.py', 'h/i.py'], 'delta': ['d.md'], 'epsilon': ['e/f.js', 'e/g.js']}
    for repo, paths in tree.items():
        for p in paths:
            files.append({'id': len(files), 'repo': repo, 'path': p, 'lines': 10 + 7 * len(files), 'role': 'logic',
                          'reachable': len(files) % 3 != 0, 'entry': p.endswith('.html'), 'signatures': ['def run(x)'],
                          'section': 1, 'title': p, 'synopsis': 'A file.', 'reached_from_entries': len(files) % 4})
    ix = {(f['repo'], f['path']): f['id'] for f in files}
    edges = [[ix['alpha', 'a/x.js'], ix['beta', 'm.js'], 'import'], [ix['alpha', 'a/y.js'], ix['beta', 'm.js'], 'import'],
             [ix['beta', 'n/o.js'], ix['alpha', 'a/x.js'], 'link'], [ix['gamma', 'g.py'], ix['beta', 'n/p.js'], 'link'],
             [ix['alpha', 'main.html'], ix['alpha', 'a/x.js'], 'script-src']]
    return {'cut': CUT, 'base': 'https://example.invalid/explore-code/', 'files': files, 'edges': edges,
            'repos': [{'repo': r, 'commit': c * 40} for r, c in zip(tree, 'abcde')],
            'roles': [{'id': 'logic', 'title': 'Logic', 'colour': '#66ccff'}],
            'sections': [{'section': 1, 'url': 's/0001.html'}]}


@pytest.fixture()
def built(tmp_path):
    g = graph()
    site = tmp_path / 'explore-code'
    out = site / 'kuiper'
    per = kb.build(graph=g, out=str(out), src='')
    gal = kg.build({'graph': g, 'per_repo': per, 'index': json.load(open(out / 'index.json')), 'out': str(out),
                    'slug': kb.slug, 'extras_dir': os.path.dirname(HERE)})['index.galaxy.json']
    return g, per, gal, site


# ------------------------------------------------------------------ the build hook

def test_communities_arcs_and_determinism(built):
    g, per, gal, _ = built
    groups = {c[0]: c[2] for c in gal['communities']}
    assert groups[kg.STANDALONE] == ['delta', 'epsilon']
    linked = [c for c in gal['communities'] if c[0] != kg.STANDALONE]
    assert sorted(r for c in linked for r in c[2]) == ['alpha', 'beta', 'gamma']
    arcs = {(a[0], a[1]): a for a in gal['arcs']}
    assert arcs['alpha', 'beta'][2:4] == [2, 1] and arcs['beta', 'gamma'][2:4] == [0, 1]
    assert arcs['alpha', 'beta'][5] == 'alpha/a/x.js -> beta/m.js'     # a real edge, named by keys
    assert ('alpha', 'alpha') not in arcs                               # inside-repo edges are not arcs
    again = kg.galaxy(graph(), per)
    assert json.dumps(again, sort_keys=True) == json.dumps(gal, sort_keys=True)


def test_tour_stops_have_keys_and_no_positions(built):
    _, per, gal, _ = built
    stops = gal['tour']
    assert 5 <= len(stops) <= 8
    for s in stops:
        assert s['text'] and s['key'] and s['title'], s
        assert not re.search(r'\b(x|y|theta|pos)\s*[:=]', json.dumps(s))
    kinds = [s['kind'] for s in stops]
    assert kinds[0] == 'galaxy' and kinds[-1] == 'end' and 'file' in kinds and 'arc' in kinds
    f = next(s for s in stops if s['kind'] == 'file')
    repo, path = f['target']
    assert repo in per and f['key'].startswith(f"{repo}@{per[repo]['commit'][:12]} {path}:1-")


def test_photon_rule_and_budget(built):
    g, _, gal, _ = built
    text = json.dumps(gal)
    assert len(text) <= 200_000
    assert 'def run' not in text and 'signatures' not in text            # no code text
    for word in ('god', 'divine', 'sacred', 'holy', 'prayer', 'worship'):
        assert not re.search(r'\b%s\b' % word, json.dumps(gal['tour']).lower())


def test_cluster_index_uses_the_law(built):
    _, _, gal, site = built
    idx = json.load(open(site / 'kuiper' / 'index.json'))
    kg.cluster_index(idx, gal)
    labels = [c[0] for c in gal['communities']]
    assert [f[0] for f in idx['folders'][1:]] == labels
    for name, parent, key in idx['folders'][1:]:
        assert parent == 0 and key == kb.ordinal('group:' + name)
    where = {r: i + 1 for i, c in enumerate(gal['communities']) for r in c[2]}
    assert all(f[1] == where[f[0]] for f in idx['files'])
    fx, files = kb.layout(idx['folders'], idx['files'], band=idx['band'])
    assert len(files) == len(idx['files']) and 'positions' not in idx and 'xy' not in json.dumps(idx)


def test_failing_input_leaves_no_galaxy(tmp_path):
    g = graph()
    per = kb.build(graph=g, out=str(tmp_path / 'k'), src='')
    g2 = dict(g, edges=[])
    gal = kg.galaxy(g2, per)
    assert gal['arcs'] == [] and [c[0] for c in gal['communities']] == [kg.STANDALONE]
    assert 5 <= len(gal['tour']) <= 8


# ------------------------------------------------------------------ the page module

def test_js_and_css_rules():
    js = open(os.path.join(HERE, 'repokuiper-galaxy.js'), encoding='utf-8').read()
    css = open(os.path.join(HERE, 'repokuiper-galaxy.css'), encoding='utf-8').read()
    assert "KUIPER.use('galaxy'" in js and 'if (!K.isIndex) return;' in js
    assert not re.search(r'<script|import\s|cdn|unpkg|jsdelivr', js, re.I)
    assert not re.search(r'fetch\(', js.split("K.addOverlay('gx-inside'")[1].split('function drawLoading')[0])  # no fetch per frame
    css = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
    for c in {c.lower() for c in re.findall(r'#[0-9a-fA-F]{3,8}\b', css)}:   # palette, optionally with alpha
        assert (c[:4] if len(c) in (4, 5) else c[:7]) in PALETTE, c
    for sel in re.findall(r'(^|})\s*([^{}@]+)\{', css):
        for part in sel[1].split(','):
            p = part.strip()
            if p and not p.startswith(('from', 'to')):
                assert p.startswith(('#kp-gx-', '.gx-')), p


# ------------------------------------------------------------------ the browser

def _serve(folder):
    class Q(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=str(folder)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


@pytest.mark.parametrize('size', [(390, 844), (1366, 768)])
def test_browser_galaxy(built, size):
    sync = pytest.importorskip('playwright.sync_api')
    g, per, gal, site = built
    out = site / 'kuiper'
    idx = json.load(open(out / 'index.json'))
    kg.cluster_index(idx, json.load(open(out / 'index.galaxy.json')))
    json.dump(idx, open(out / 'index.json', 'w'))
    srv = _serve(site)
    try:
        with sync.sync_playwright() as p:
            try:
                b = p.chromium.launch()
            except Exception as e:  # noqa: BLE001
                pytest.skip(f'no chromium: {e}')
            pg = b.new_page(viewport={'width': size[0], 'height': size[1]})
            errs = []
            pg.on('pageerror', lambda e: errs.append(str(e)))
            pg.goto(f'http://127.0.0.1:{srv.server_port}/kuiper/index.html')
            pg.wait_for_function('window.__gx && window.__gx.G', timeout=15000)
            assert pg.evaluate('__gx.arcs') == len(gal['arcs'])
            i = pg.evaluate("KUIPER.D.files.findIndex(f => f[0] === 'alpha')")
            pg.evaluate(f'__gx.enterRepo({i}, 0)')
            pg.wait_for_function(f'__gx.loaded({i}) && __gx.active === {i}', timeout=15000)
            lay = pg.evaluate(f'__gx.layout0({i})')
            d = per['alpha']
            fx, files = kb.layout(d['folders'], d['files'], band=d['band'])
            for a, b2 in zip(lay['folders'], fx):
                assert all(abs(u - v) < 1e-6 for u, v in zip(a, b2))
            for a, b2 in zip(lay['files'], files):
                assert all(abs(u - v) < 1e-6 for u, v in zip(a, b2))
            pg.wait_for_timeout(900)
            pg.evaluate('KUIPER.redraw()')
            pg.wait_for_timeout(200)
            assert pg.evaluate('__gx.drawn().files') >= 1
            pg.evaluate('__gx.startTour()')
            for _ in range(len(gal['tour']) + 1):
                pg.evaluate('__gx.step(1)')
                pg.wait_for_timeout(250)
            assert pg.evaluate('__gx.tourAt') == pg.evaluate('__gx.stops') - 1
            pg.keyboard.press('Escape')
            assert pg.evaluate('__gx.tourAt') == -1
            assert pg.evaluate('document.documentElement.scrollWidth') <= size[0]
            assert not errs, errs
            b.close()
    finally:
        srv.shutdown()
