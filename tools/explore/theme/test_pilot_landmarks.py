"""Tests for Grid Highway LANDMARKS (theme/pilot-landmarks.js, build_landmarks.py, pilot-landmarks.json; WP16, ARR-1).

Owner addendum 3: landmark projects are REPD records with status operational, solar over 48 MW or battery storage over
100 MW (strictly greater; unknown capacity is never a landmark), marked with a distinct beacon at every height, listed in
GO > Landmarks and jumpable with previous / next.

Never touches the real theme folder: the theme is copied to scratch, published with inject.py and served on 127.0.0.1.
Every request that is not to 127.0.0.1 is aborted. If inject.py does not yet publish pilot/landmarks.json (the
PILOT_FILES line is a hunk for the integrator), the scratch site gets the file copied in by hand, as that line would.
Run: python3 -m pytest -q test_pilot_landmarks.py   (browser tests skip without Playwright/Chromium)
"""
from __future__ import annotations

import copy, functools, hashlib, http.server, importlib.util, json, os, shutil, socketserver, subprocess, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
SRC = HERE if (HERE / 'pilot.js').is_file() else Path(os.environ.get('PILOT_THEME', '/tmp/vk/hwy/wt/tools/explore/theme'))
SEED = HERE / 'pilot-landmarks.json'
REGISTRY = Path(os.environ.get('REPD_REGISTRY', '/home/claude/gridatlas/data/repd_browser_registry_202611132345.json'))
NODE = shutil.which('node')

spec = importlib.util.spec_from_file_location('build_landmarks', HERE / 'build_landmarks.py')
BL = importlib.util.module_from_spec(spec); spec.loader.exec_module(BL)

AT_THRESHOLD = {'1768': 'Southwick Estate 48.0', '2255': 'Owls Hatch Road 48.0',
                '8434': 'Minchens Lane 100.0', '12725': 'Capenhurst Lane 100.0'}


def _r(ref, tech, mw, status='operational', lat=52.0, lon=-1.0, name=None):
    return {'repd_ref': ref, 'name': name or f'Fixture {ref}', 'technology': tech, 'capacity_mw': mw, 'status': status,
            'latitude': lat, 'longitude': lon, 'repd_operator_or_applicant': 'Fixture operator', 'county': 'Fixture'}


# edge cases for the rule, shared by Python, node and the browser
EDGE = [
    _r('90001', 'solar', 48.0001, lat=51.10), _r('90002', 'solar', 48.0, lat=51.20), _r('90003', 'bess', 100.0, lat=51.30),
    _r('90004', 'bess', 100.5, lat=51.40), _r('90005', 'solar', None, lat=51.50), _r('90006', 'solar', '', lat=51.60),
    _r('90007', 'solar', 'n/a', lat=51.70), _r('90008', 'solar', '75', lat=51.80), _r('90009', 'solar', 200, status='under construction', lat=51.90),
    _r('90010', 'wind_onshore', 300, lat=52.00), _r('90011', 'solar_roof', 49, lat=52.10), _r('90012', 'bess', 150, lat=None),
    _r('90013', 'solar', True, lat=52.30), _r('90014', 'solar', float('nan'), lat=52.40), _r('90015', 'bess', 120, status=' Operational ', lat=52.50),
]
EDGE_EXPECT = ['90001', '90004', '90008', '90011', '90015']


# ------------------------------------------------------------------ data and rule (no browser)
def test_seed_contents_and_provenance():
    doc = json.loads(SEED.read_text(encoding='utf-8'))
    assert doc['schema'] == 'pilot.landmarks.v1'
    t = doc['thresholds']
    assert (t['solar_mw_gt'], t['bess_mw_gt'], t['status'], t['strict']) == (48.0, 100.0, 'operational', True)
    assert 'addendum 3' in t['source'] and '2026-12-06' in t['source']
    assert len(doc['source_sha256']) == 64 and doc['source']['generation'] == '202611132345' and doc['source']['commit']
    assert 'October 2026 extract' in doc['extract_label']
    refs = [r['repd_ref'] for r in doc['records']]
    assert len(refs) == 30 and len(set(refs)) == 30
    assert len(BL.sites(doc['records'])) == 29
    assert {'6502', '7856', '2347'} <= set(refs)
    assert not set(AT_THRESHOLD) & set(refs), 'records at exactly the threshold must be left out'
    assert all(BL.is_landmark(r) for r in doc['records'])
    assert {r['technology'] for r in doc['records']} <= {'solar', 'solar_roof', 'bess'}
    assert refs == [r['repd_ref'] for r in BL.select(doc['records'])], 'seed must be in tour order (south to north)'
    cleve = [s for s in BL.sites(doc['records']) if s[0]['repd_ref'] in ('6502', '7856')][0]
    assert sorted(r['repd_ref'] for r in cleve) == ['6502', '7856']


def test_python_rule_edges():
    assert [r['repd_ref'] for r in BL.select(EDGE)] == EDGE_EXPECT


@pytest.mark.skipif(not REGISTRY.is_file(), reason='GridAtlas REPD registry not on this machine')
def test_seed_rebuilds_from_registry():
    assert hashlib.sha256(REGISTRY.read_bytes()).hexdigest() == json.loads(SEED.read_text())['source_sha256']
    assert BL.main(['--registry', str(REGISTRY), '--out', str(SEED), '--check']) == 0
    reg = json.loads(REGISTRY.read_text(encoding='utf-8'))
    got = {r['repd_ref'] for r in reg['records'] if r['repd_ref'] in AT_THRESHOLD}
    assert got == set(AT_THRESHOLD), 'the four threshold records exist in the registry (so the exclusion is meaningful)'


@pytest.mark.skipif(not NODE, reason='node not installed')
def test_node_selector_agrees_with_python_build():
    with tempfile.TemporaryDirectory() as td:
        fx = Path(td) / 'edge.json'
        fx.write_text(json.dumps(EDGE).replace('NaN', '"NaN-as-text"'))
        script = (
            "const R = require(process.argv[1]); const fs = require('fs');"
            "const out = {}; const seed = JSON.parse(fs.readFileSync(process.argv[2]));"
            "out.edge = R.select(JSON.parse(fs.readFileSync(process.argv[3]))).map(r => r.repd_ref);"
            "const s = R.select(seed.records); out.seed = s.map(r => r.repd_ref); out.sites = R.tourOrder(R.sites(s)).map(x => x.refs);"
            "out.fp = R.footprint(s.find(r => r.repd_ref === '6502'));"
            "if (process.argv[4] && fs.existsSync(process.argv[4])) out.reg = R.select(JSON.parse(fs.readFileSync(process.argv[4])).records).map(r => r.repd_ref);"
            "process.stdout.write(JSON.stringify(out));")
        res = subprocess.run([NODE, '-e', script, str(HERE / 'pilot-landmarks.js'), str(SEED), str(fx), str(REGISTRY)],
                             capture_output=True, text=True, timeout=120, check=True)
    out = json.loads(res.stdout)
    edge = [dict(r, capacity_mw='NaN-as-text') if r['repd_ref'] == '90014' else r for r in EDGE]
    assert out['edge'] == [r['repd_ref'] for r in BL.select(edge)] == EDGE_EXPECT
    seed = json.loads(SEED.read_text())['records']
    assert out['seed'] == [r['repd_ref'] for r in BL.select(seed)]
    assert out['sites'] == [[r['repd_ref'] for r in s] for s in BL.sites(BL.select(seed))]
    assert out['fp']['estimate'] is True and 1400 < out['fp']['radius_m'] < 1700   # 373 MW solar at 2.0 ha/MW
    if 'reg' in out:
        assert out['reg'] == [r['repd_ref'] for r in seed]


# ------------------------------------------------------------------ browser
def _chromium():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return None
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return ''


CH = _chromium()
browser_only = pytest.mark.skipif(CH is None or not (SRC / 'pilot.js').is_file(), reason='Playwright or the theme folder unavailable')


def _fixture_registry():
    seed = {r['repd_ref']: r for r in json.loads(SEED.read_text())['records']}
    recs = [copy.deepcopy(seed['6502']), copy.deepcopy(seed['2347']),
            _r('91001', 'solar', 60.0, lat=52.60, lon=-0.50, name='Fixture Solar Sixty'),
            _r('91002', 'bess', 100.0, lat=52.70, lon=-0.60, name='Fixture Battery At Threshold'),
            _r('91003', 'solar', None, lat=52.80, lon=-0.70, name='Fixture Blank Capacity'),
            _r('91004', 'solar', '', lat=52.85, lon=-0.75, name='Fixture Empty Capacity'),
            _r('91005', 'bess', 250.0, status='under construction', lat=52.90, lon=-0.80),
            _r('91006', 'solar_roof', 49.0, lat=53.00, lon=-0.90, name='Fixture Roof')]
    return {'schema': 'gridatlas.browser-registry.v1', 'generation': 'FIXTURE',
            'source': {'dataset': 'FIXTURE registry (test only)', 'publisher': 'test'}, 'records': recs}


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture(scope='module')
def site_url():
    root = Path(tempfile.mkdtemp(prefix='pilot-landmarks-test-'))
    theme = root / 'theme'
    shutil.copytree(SRC, theme, ignore=shutil.ignore_patterns('__pycache__', '.pytest_cache'))
    for f in ('pilot-landmarks.js', 'pilot-landmarks.css', 'pilot-landmarks.json'):
        shutil.copyfile(HERE / f, theme / f)
    sp = importlib.util.spec_from_file_location('inject_landmarks', theme / 'inject.py')
    inj = importlib.util.module_from_spec(sp); sp.loader.exec_module(inj)
    site = root / 'site'
    vers = inj.copy_assets(site)
    inj.sync_pilot(site, vers)
    if not (site / 'pilot' / 'landmarks.json').is_file():   # integrator hunk: ('pilot-landmarks.json', 'pilot/landmarks.json')
        shutil.copyfile(theme / 'pilot-landmarks.json', site / 'pilot' / 'landmarks.json')
    (site / 'pilot' / 'fixture-repd.json').write_text(json.dumps(_fixture_registry()))
    (site / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    (site / 'favicon.ico').write_bytes(b'')
    (site / 'theme' / 'play-index.json').write_text('{}')
    assert 'pilot-landmarks.js' in (site / 'pilot' / 'index.html').read_text()
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), functools.partial(_Quiet, directory=str(site)))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{srv.server_address[1]}/pilot/index.html'
    srv.shutdown()
    shutil.rmtree(root, ignore_errors=True)


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(**({'executable_path': CH} if CH else {}))
        yield b
        b.close()


def _open(browser, url, query='?offline=1', reduced=False):
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True,
                              reduced_motion='reduce' if reduced else 'no-preference')
    ctx.add_init_script("try { localStorage.setItem('p-stick-hint', '1'); } catch (e) {}")
    pg = ctx.new_page(); errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') else r.abort())
    pg.goto(url + query, wait_until='load')
    pg.wait_for_function('window.PILOT && PILOT.debug && PILOT.debug().ready && PILOT.landmarks', timeout=20000)
    pg.evaluate('PILOT.landmarks.ready')
    pg.wait_for_timeout(200)
    pg.evaluate('PILOT.stop && PILOT.stop()')
    return ctx, pg, errs


def _mine(errs):
    return [e for e in errs if 'landmark' in e.lower()]


@browser_only
def test_seed_in_browser_and_go_list(site_url, browser):
    ctx, pg, errs = _open(browser, site_url)
    r = pg.evaluate("""(() => { const L = PILOT.landmarks, refs = L.list().map(r => r.repd_ref);
      const cl = L.byRef('7856'); return { n: refs.length, sites: L.sites().length, src: L.source().source, refs,
      cleve: cl && cl.refs.slice().sort(), sameSite: L.byRef('6502') === null ? false : L.byRef('6502').id === cl.id,
      shot: !!L.byRef('2347'), thr: L.thresholds, sha: L.source().seed && L.source().seed.sha256,
      lats: L.sites().map(s => s.lat) }; })()""")
    assert r['n'] == 30 and r['sites'] == 29 and r['src'] == 'seed', r
    assert r['cleve'] == ['6502', '7856'] and r['sameSite'] and r['shot']
    assert not set(AT_THRESHOLD) & set(r['refs'])
    assert r['thr']['solar_mw_gt'] == 48 and r['thr']['bess_mw_gt'] == 100 and len(r['sha']) == 64
    assert r['lats'] == sorted(r['lats']), 'tour order is south to north'
    # GO > Landmarks: right after the "Go to" group, 29 rows, 44 px buttons
    pg.evaluate("PILOT.sheet ? PILOT.sheet.toggle('go') : 0"); pg.wait_for_timeout(300)
    g = pg.evaluate("""(() => { const s = document.querySelector('[data-p-lm]'); if (!s) return null;
      const prev = s.previousElementSibling; const bs = [...s.querySelectorAll('[data-p-lm="prev"],[data-p-lm="next"]')];
      return { after: prev && prev.getAttribute('aria-labelledby'), cat: s.getAttribute('data-p-sheet-cat'), rows: s.querySelectorAll('.p-lm-row').length,
        h: bs.map(b => b.getBoundingClientRect().height), keys: bs.map(b => b.getAttribute('aria-keyshortcuts')),
        src: s.querySelector('[data-p-lm-src]').textContent, rule: s.querySelector('[data-p-lm-rule]').textContent }; })()""")
    assert g and g['after'] == 'p-sheet-h-places' and g['cat'] == 'go' and g['rows'] == 29, g
    assert all(h >= 44 for h in g['h']), g['h']
    assert g['keys'] == ['{', '}'], g['keys']
    assert 'shipped with Drone View' in g['src'] and 'not live' in g['src'] and 'October 2026' in g['src']
    assert 'over 48 MW' in g['rule'] and 'over 100 MW' in g['rule'] and 'unknown capacity' in g['rule']
    assert not _mine(errs), errs
    ctx.close()


@browser_only
def test_live_registry_replaces_seed(site_url, browser):
    ctx, pg, errs = _open(browser, site_url, query='?repdsrc=fixture-repd.json')
    assert pg.evaluate('PILOT.landmarks.source().source') == 'seed'
    r = pg.evaluate("""new Promise((res, rej) => {
      PILOT.on('landmarks:source', d => res({ d, refs: PILOT.landmarks.list().map(r => r.repd_ref), src: PILOT.landmarks.source() }));
      PILOT.layer('repd')._api.load().catch(e => rej(String(e)));
      setTimeout(() => rej('no landmarks:source within 20 s'), 20000); })""")
    assert r['d']['source'] == 'live' and r['src']['source'] == 'live', r
    assert sorted(r['refs']) == ['2347', '6502', '91001', '91006'], r['refs']   # 100.0 MW, blank, empty and non-operational left out
    assert pg.evaluate("document.querySelectorAll('[data-p-lm] .p-lm-row').length") == 4
    assert 'loaded now' in pg.evaluate("document.querySelector('[data-p-lm-src]').textContent")
    assert not _mine(errs), errs
    ctx.close()


@browser_only
def test_beacon_every_height_and_budget(site_url, browser):
    ctx, pg, errs = _open(browser, site_url)
    # national height (lod 5): over the middle of England looking down
    pg.evaluate("PILOT.flyTo(52.6, -1.6, { instant: true, alt: 400000, dist: 150000, hdg: 0, pitch: -1.3 })")
    pg.wait_for_timeout(600)
    s5 = pg.evaluate("PILOT.landmarks.stats()")
    assert s5['lod'] == 5 and s5['drawn'] >= 10, s5
    assert pg.evaluate("PILOT.layer('landmarks').wide === true")
    # street height (lod 0) at Cleve Hill
    pg.evaluate("PILOT.flyTo(51.338767, 0.913885, { instant: true, alt: 300, dist: 1500, hdg: 0 })")
    pg.wait_for_timeout(500)
    s0 = pg.evaluate("PILOT.landmarks.stats()")
    assert s0['lod'] == 0 and s0['drawn'] >= 1 and s0['glow'] and s0['pulse'] and not s0['jump'], s0
    # pick the Cleve Hill beacon: card with REPD fields and the estimate wording
    card = pg.evaluate("""(() => { const L = PILOT.layer('landmarks'), c = PILOT.landmarks.card('6502');
      return { html: c.html, title: c.title }; })()""")
    assert 'Cleve Hill' in card['title'] and 'as published' in card['html'] and 'estimate' in card['html'] and '7856' in card['html']
    # during a jump: plain glyph only (no glow, no pulse, no labels)
    if pg.evaluate("!!(window.gridatlas && gridatlas.navigate && PILOT.budget)"):
        pg.evaluate("window._j = gridatlas.navigate({ lat: 55.86, lon: -4.25 }, { speed: 'normal' }).catch(e => e.code); 0")
        pg.wait_for_timeout(900)
        sj = pg.evaluate("PILOT.landmarks.stats()")
        assert sj['jump'] and not sj['glow'] and not sj['pulse'] and sj['labels'] == 0, sj
        pg.evaluate("gridatlas.abort && gridatlas.abort()")
    assert not _mine(errs), errs
    ctx.close()


@browser_only
def test_keys_step_through_sites_and_navigate(site_url, browser):
    ctx, pg, errs = _open(browser, site_url, reduced=True)
    pg.evaluate("""window._ev = []; PILOT.on('landmark:select', d => _ev.push(['select', d.site.id]));
      PILOT.on('landmark:arrive', d => _ev.push(['arrive', d.site.id, d.record && d.record.id])); 0""")
    sites = pg.evaluate("PILOT.landmarks.sites().map(s => s.id)")
    pg.keyboard.press('}')
    pg.wait_for_function("window._ev.filter(e => e[0] === 'arrive').length >= 1", timeout=10000)
    assert pg.evaluate("PILOT.landmarks.current().index") == 0
    pg.keyboard.press('}')
    pg.wait_for_function("window._ev.filter(e => e[0] === 'arrive').length >= 2", timeout=10000)
    cur = pg.evaluate("PILOT.landmarks.current()")
    assert cur['index'] == 1 and cur['site']['id'] == sites[1]
    ev = pg.evaluate('window._ev')
    assert [e[0] for e in ev] == ['select', 'arrive', 'select', 'arrive'], ev
    assert ev[3][1] == sites[1] and ev[3][2] == sites[1], ev   # navigate resolved with the repd: record
    c = pg.evaluate('PILOT.camLL()'); s = pg.evaluate(f"PILOT.landmarks.byRef('{sites[1][5:]}')")
    assert pg.evaluate(f"PILOT.dist({c['lat']}, {c['lon']}, {s['lat']}, {s['lon']})") < 5000
    pg.keyboard.press('{')
    pg.wait_for_function("window._ev.filter(e => e[0] === 'arrive').length >= 3", timeout=10000)
    assert pg.evaluate("PILOT.landmarks.current().index") == 0
    # the repd: resolver: registered with HYPERJUMP when it offers one; either way a repd id resolves to the site
    src = pg.evaluate("PILOT.landmarks.source()")
    has = pg.evaluate("!!((PILOT.gridatlas || window.gridatlas || {}).resolver)")
    assert src['resolver'] == has
    assert pg.evaluate("PILOT.landmarks._resolve('repd:7856').id") == 'repd:7856'
    assert not _mine(errs), errs
    ctx.close()
