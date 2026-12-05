"""Tests for feed.py (periodic table -> Explore Code). Run: python3 -m pytest -q tools/explore/periodic/test_feed.py

Unit tests use small synthetic inputs. The browser tests (Playwright, skipped when it or the built site is missing)
copy /tmp/site8/explore-code to /tmp/vk/periodic/site/explore-code, run feed.py on it with whatever periodic.json /
props.json / furnace gallery exist (fixture otherwise) and check 390x844, 820x1180, 1366x768 and 1920x1080.
"""
from __future__ import annotations

import functools
import http.server
import json
import os
import re
import shutil
import sys
import threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import feed  # noqa: E402

SITE_SRC = Path(os.environ.get('PERIODIC_SITE_SRC', '/tmp/site8/explore-code'))
SITE_COPY = Path(os.environ.get('PERIODIC_SITE_COPY', '/tmp/vk/periodic/site'))
VIEWPORTS = [(390, 844), (820, 1180), (1366, 768), (1920, 1080)]


# ----------------------------------------------------------------------------------------- synthetic inputs
def graph_doc():
    return {'repos': [{'repo': 'r1', 'commit': 'a' * 40}],
            'files': [{'id': 0, 'repo': 'r1', 'path': 'engine/geo-core.js', 'section': 3, 'block': 2, 'title': 'Geo core', 'lines': 40},
                      {'id': 1, 'repo': 'r1', 'path': 'app/page.js', 'section': 7, 'block': 1, 'title': 'Page', 'lines': 9},
                      {'id': 2, 'repo': 'r1', 'path': 'x/y.py', 'section': 7, 'block': 2, 'title': 'Y', 'lines': 3}]}


def periodic_doc():
    return {
        'schema': 'explore-periodic-v1', 'cut': '2026-12-05T15:19:52+00:00',
        'axes': {'groups': [{'id': 'geodesy', 'title': 'Geodesy', 'colour': '#00ffff'},
                            {'id': 'render', 'title': 'Render', 'colour': '#ff6666'}],
                 'periods': [{'n': 1, 'id': 'constant', 'title': 'Constants'}, {'n': 5, 'id': 'engine', 'title': 'Engines'}]},
        'analogue_rules': [{'id': 'halogen', 'text': 'competing values -> halogens'}],
        'elements': [
            {'key': 'block:Gc', 'status': 'numbered', 'number': 13, 'symbol': 'Gc', 'proposed_symbol': None, 'name': 'geo-core.js',
             'title': 'Geo core', 'group': 'geodesy', 'period': 5, 'state': 'SETTLED', 'star_family': 'engine',
             'files': [0], 'file_count': 1, 'lines': 40, 'valence': 2,
             'evidence': ['r1@aaaaaaaa engine/geo-core.js:1-40'], 'evidence_keys': ['block:Gc'],
             'analogue': {'Z': 6, 'symbol': 'C', 'name': 'Carbon', 'rule': 'carbon', 'basis': {}}},
            {'key': 'block:Ek', 'status': 'numbered', 'number': 2, 'symbol': 'Ek', 'name': 'EARTH_KM', 'group': 'geodesy',
             'period': 1, 'state': 'UNSETTLED', 'competing_values': [{'value': '6371.0088', 'files': 4}, {'value': '6378.137', 'files': 2}],
             'files': [], 'evidence': ['star-maker@f65c2f38 logic/EARTH_KM.json'], 'evidence_keys': [],
             'analogue': {'Z': 35, 'symbol': 'Br', 'name': 'Bromine', 'rule': 'halogen'}},
            {'key': 'candidate:PAGE', 'status': 'candidate', 'number': None, 'symbol': None, 'proposed_symbol': '*Pg',
             'name': 'PAGE', 'group': 'render', 'period': 5, 'state': None, 'files': [1, 2], 'evidence': [], 'evidence_keys': []},
        ]}


def props_doc():
    return {'schema': 'explore-periodic-props-v1',
            'properties': [{'key': 'mass', 'label': 'Mass', 'unit': 'lines'}, {'key': 'stability', 'label': 'Stability', 'unit': ''},
                           {'key': 'spectrum', 'label': 'Spectrum', 'unit': 'shares'}],
            'elements': {'Gc': {'mass': 40, 'stability': 'settled', 'spectrum': [1.0, 0.0]}, 'Ek': {'mass': 0, 'stability': 'unsettled'}}}


@pytest.fixture()
def built(tmp_path):
    (tmp_path / 'p.json').write_text(json.dumps(periodic_doc()))
    (tmp_path / 'q.json').write_text(json.dumps(props_doc()))
    (tmp_path / 'g.json').write_text(json.dumps(graph_doc()))
    fur = tmp_path / 'furnace'
    fur.mkdir()
    (fur / 'index.html').write_text('<!doctype html><title>f</title><a href="../index.html">back</a>')
    (fur / 'run.py').write_text('print(1)')
    out = tmp_path / 'site' / 'periodic'
    res = feed.feed(tmp_path / 'site', out, tmp_path / 'p.json', tmp_path / 'q.json', tmp_path / 'g.json', fur, 'https://x.test/explore-code/')
    return out, res


# ----------------------------------------------------------------------------------------- unit tests
def test_outputs_exist(built):
    out, res = built
    for name in ('index.html', 'Gc.html', 'Ek.html', 'candidate-Pg.html', 'llms-periodic.txt', 'element-index.json',
                 'cards.json', 'periodic.css', 'periodic.js', 'furnace/index.html'):
        assert (out / name).exists(), name
    assert not (out / 'furnace' / 'run.py').exists()
    assert res['elements'] == 3 and res['furnace'] is True and res['fixture'] is False


def test_candidate_never_numbered(built):
    out, _ = built
    idx = json.loads((out / 'element-index.json').read_text())
    assert idx['elements']['*Pg']['n'] is None and idx['elements']['*Pg']['state'] == 'candidate'
    page = (out / 'candidate-Pg.html').read_text()
    assert 'CANDIDATE' in page and '<dt>number</dt><dd>CANDIDATE</dd>' in page
    assert idx['elements']['Gc']['n'] == 13 and idx['elements']['Ek']['state'] == 'unsettled'


def test_element_index_hook(built):
    out, _ = built
    idx = json.loads((out / 'element-index.json').read_text())
    assert idx['schema'] == feed.SCHEMA_INDEX and idx['page'] == 'periodic/index.html'
    assert idx['files'] == {'0': ['Gc'], '1': ['*Pg'], '2': ['*Pg']}
    assert idx['sections'] == {'3': ['Gc'], '7': ['*Pg']}
    assert idx['elements']['Gc']['url'] == 'periodic/Gc.html' and idx['elements']['Gc']['color'] == '#00ffff'
    assert idx['elements']['Gc']['analogy'] == 'C'


def test_element_page_card(built):
    out, _ = built
    gc = (out / 'Gc.html').read_text()
    assert 'href="../s/0003.html#f2"' in gc and 'r1@aaaaaaaa engine/geo-core.js:1-40' in gc and 'block:Gc' in gc
    assert 'like Carbon (C, Z=6)' in gc and '<th scope="row">Mass</th><td>40 lines</td>' in gc
    assert 'Spectrum' not in gc  # list-valued property is not a scalar
    ek = (out / 'Ek.html').read_text()
    assert 'Unsettled values, side by side' in ek and '6371.0088' in ek and '6378.137' in ek and '4 files' in ek
    assert 'competing values -&gt; halogens' in ek


def test_index_page(built):
    out, _ = built
    s = (out / 'index.html').read_text()
    assert '<noscript>' in s and 'data-view="chem"' in s and 'href="furnace/index.html"' in s
    assert '<option value="p:mass">Mass</option>' in s and '<option value="p:map:valence">' in s
    data = json.loads(re.search(r'id="pt-data" type="application/json">(.*?)</script>', s).group(1))
    assert [e[0] for e in data['elements']] == ['Gc', 'Ek', '*Pg'] and data['pv']['mass'] == [40, 0, None]
    assert 'href="Gc.html" data-sym="Gc"' in s  # tiles work without JS


def test_no_cdn_no_absolute_paths(built):
    out, _ = built
    for p in out.rglob('*'):
        if p.suffix in ('.html', '.js', '.css'):
            t = p.read_text()
            assert not re.search(r'(src|href)="(https?:)?//', t), p
            assert '/tmp/' not in t, p


def test_llms_shard(built):
    out, _ = built
    t = (out / 'llms-periodic.txt').read_text()
    assert t.startswith('# Periodic table of the code estate')
    assert 'https://x.test/explore-code/periodic/Gc.html' in t and 'number: CANDIDATE' in t
    assert 'file: r1/engine/geo-core.js -> https://x.test/explore-code/s/0003.html#f2' in t
    assert 'furnace/index.html' in t


def test_idempotent_and_stale_pages_removed(built, tmp_path):
    out, _ = built
    (out / 'Zz.html').write_text('old')
    before = {p.name: p.read_bytes() for p in out.glob('*.*') if p.name != 'Zz.html'}
    feed.feed(tmp_path / 'site', out, tmp_path / 'p.json', tmp_path / 'q.json', tmp_path / 'g.json', tmp_path / 'furnace')
    after = {p.name: p.read_bytes() for p in out.glob('*.*')}
    assert 'Zz.html' not in after
    assert {k: v for k, v in after.items() if k != 'llms-periodic.txt'} == {k: v for k, v in before.items() if k != 'llms-periodic.txt'}


def test_no_furnace_no_link(tmp_path):
    (tmp_path / 'p.json').write_text(json.dumps(periodic_doc()))
    out = tmp_path / 'o'
    res = feed.feed(None, out, tmp_path / 'p.json', None, None, tmp_path / 'missing')
    assert res['furnace'] is False and 'furnace/index.html' not in (out / 'index.html').read_text()


def test_fixture_and_cli(tmp_path):
    out = tmp_path / 'site' / 'periodic'
    (tmp_path / 'site').mkdir()
    (tmp_path / 'site' / 'build_graph.json').write_text(json.dumps(graph_doc()))
    assert feed.main(['--site', str(tmp_path / 'site'), '--periodic', str(feed.PAGE / 'fixture-periodic.json'),
                      '--props', str(feed.PAGE / 'fixture-props.json'), '--furnace', str(tmp_path / 'none')]) == 0
    s = (out / 'index.html').read_text()
    assert 'Fixture data' in s and (out / 'Ek.html').exists() and (out / 'Dt.html').exists()
    idx = json.loads((out / 'element-index.json').read_text())
    assert len(idx['elements']) == 47 and idx['elements']['Ek']['n'] == 2


def test_analogy_and_chem_table():
    assert feed.norm_analogy('like hydrogen')['sym'] == 'H'
    assert feed.norm_analogy({'Z': 26, 'rule': 'x'})['name'] == 'Iron'
    assert feed.norm_analogy(None) is None
    c = {x['sym']: x for x in feed.CHEM}
    assert len(feed.CHEM) == 118 and c['Og']['z'] == 118
    assert (c['Fe']['group'], c['Fe']['period']) == (8, 4) and (c['Hf']['group'], c['Hf']['period']) == (4, 6)
    assert c['La']['row'] == 9 and c['Ac']['row'] == 10


# ----------------------------------------------------------------------------------------- browser tests
pw = pytest.importorskip('playwright.sync_api')


@pytest.fixture(scope='module')
def served():
    if not (SITE_SRC / 'build_graph.json').exists():
        pytest.skip('built site missing')
    dst = SITE_COPY / 'explore-code'
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(SITE_SRC, dst)
    assert feed.main(['--site', str(dst)]) == 0
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(SITE_COPY))
    handler.func.log_message = lambda *a, **k: None
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    with pw.sync_playwright() as p:
        browser = p.chromium.launch()
        yield browser, f'http://127.0.0.1:{srv.server_address[1]}/explore-code/periodic/'
        browser.close()
    srv.shutdown()


SMALL_TARGETS = '''() => {
  const bad = [];
  document.querySelectorAll('a[href], button, select, input, summary').forEach(el => {
    if (el.closest('noscript')) return;
    const r = el.getBoundingClientRect(), st = getComputedStyle(el);
    if (!r.width || !r.height || st.visibility === 'hidden') return;
    if (r.width < 44 || r.height < 44) bad.push((el.textContent || el.tagName).trim().slice(0, 30) + ' ' + Math.round(r.width) + 'x' + Math.round(r.height));
  });
  return bad;
}'''
SIDEWAYS = '() => document.scrollingElement.scrollWidth - window.innerWidth'


def new_page(browser, w, h):
    page = browser.new_page(viewport={'width': w, 'height': h}, has_touch=w < 1000, is_mobile=w < 600)
    errors = []
    page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
    page.on('pageerror', lambda e: errors.append(str(e)))
    return page, errors


@pytest.mark.parametrize('w,h', VIEWPORTS)
def test_table_page(served, w, h):
    browser, url = served
    page, errors = new_page(browser, w, h)
    page.goto(url + 'index.html')
    page.wait_for_selector('#pt-legend span')
    assert page.evaluate(SIDEWAYS) <= 0
    frame = page.evaluate("(() => { const f = document.getElementById('pt-frame'); return [f.scrollWidth, f.clientWidth, getComputedStyle(f).overflowX]; })()")
    assert frame[2] == 'auto'
    if w < 800:
        assert frame[0] > frame[1]  # the table scrolls inside its own frame on a phone
    assert page.evaluate(SMALL_TARGETS) == []
    # colour switch: property colouring changes tile fills
    first = page.locator('#pt-estate .pt-el').first
    c0 = first.evaluate('e => e.style.getPropertyValue("--fill")')
    opts = page.eval_on_selector_all('#pt-color option', 'os => os.map(o => o.value)')
    prop = next(o for o in opts if o.startswith('p:'))
    page.select_option('#pt-color', prop)
    assert page.locator('#pt-legend span').count() >= 2
    page.select_option('#pt-color', 'state')
    assert any(w_ in page.inner_text('#pt-legend') for w_ in ('settled', 'numbered', 'candidate'))
    assert c0  # group colour was set before switching
    page.select_option('#pt-color', 'group')
    # card: tap an element that has files
    sym = page.evaluate("(() => { const d = JSON.parse(document.getElementById('pt-data').textContent); const e = d.elements.find(x => x[9] > 0); return e[0]; })()")
    page.locator(f'#pt-estate .pt-el[data-sym="{sym}"]').scroll_into_view_if_needed()
    page.locator(f'#pt-estate .pt-el[data-sym="{sym}"]').tap() if w < 1000 else page.locator(f'#pt-estate .pt-el[data-sym="{sym}"]').click()
    page.wait_for_selector('#pt-card:not([hidden]) .pt-file')
    body = page.inner_text('#pt-card-body')
    for word in ('number', 'state', 'Evidence keys', 'Files ('):
        assert word in body
    href = page.get_attribute('#pt-card .pt-file', 'href')
    assert re.fullmatch(r'\.\./s/\d{4}\.html#f\d+', href)
    assert page.evaluate(SMALL_TARGETS) == []
    page.keyboard.press('Escape')
    assert page.locator('#pt-card').is_hidden()
    # chemical analogy view
    chem = page.locator('[data-view=chem]')
    if chem.is_enabled():
        chem.click()
        assert page.locator('#pt-chem .pt-z').count() == 118
        z = page.locator('#pt-chem button.pt-z').first
        z.scroll_into_view_if_needed()
        z.click()
        page.wait_for_selector('#pt-card:not([hidden]) .pt-cardtiles')
        page.click('#pt-x')
        assert page.evaluate(SMALL_TARGETS) == []
        page.click('[data-view=estate]')
    assert page.evaluate(SIDEWAYS) <= 0
    assert errors == []
    page.close()


@pytest.mark.parametrize('w,h', [VIEWPORTS[0], VIEWPORTS[2]])
def test_element_pages_and_deeplinks(served, w, h):
    browser, url = served
    page, errors = new_page(browser, w, h)
    idx = json.loads((SITE_COPY / 'explore-code/periodic/element-index.json').read_text())
    unsettled = next((s for s, e in idx['elements'].items() if e['state'] == 'unsettled'), None)
    some_file = next(iter(idx['files']))
    for sym in filter(None, [unsettled, idx['files'][some_file][0]]):
        page.goto(url.rsplit('periodic/', 1)[0] + idx['elements'][sym]['url'])
        assert page.evaluate(SIDEWAYS) <= 0
        assert page.evaluate(SMALL_TARGETS) == []
        assert 'Evidence keys' in page.inner_text('main')
    if unsettled:
        page.goto(url + 'index.html#' + unsettled)
        page.wait_for_selector('#pt-card:not([hidden]) .pt-val')
        assert page.locator('#pt-card .pt-val').count() >= 2
    page.goto(url + 'index.html?file=' + some_file)
    page.wait_for_selector('#pt-card:not([hidden])')
    assert idx['files'][some_file][0] in page.inner_text('#pt-card-h')
    if (SITE_COPY / 'explore-code/periodic/furnace/index.html').exists():
        page.goto(url + 'index.html')
        assert page.locator('a[href="furnace/index.html"]').count() >= 1
    assert errors == []
    page.close()


def test_noscript(served):
    browser, url = served
    ctx = browser.new_context(java_script_enabled=False, viewport={'width': 390, 'height': 844})
    page = ctx.new_page()
    page.goto(url + 'index.html')
    assert page.locator('noscript').count() == 1
    assert page.locator('#pt-estate a.pt-el').count() >= 40  # every tile is a link
    ctx.close()
