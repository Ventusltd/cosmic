"""Lightning parity acceptance (ChatGPT round 2 item 1; W10 CAPSTAN-41).

Pilot's lightning readout must equal the Ventus Grid Engine lightning context engine GridAtlas's lab imports
(ventus-grid-engine@69b4e88 engine/lightning-click-context.js, run here from the ORIGINAL ES modules in node) on a
pinned real flash and the pinned substation dataset: same ordered identities, unrounded distances within 1 mm. Bearings
are checked separately against an independent haversine-sphere calculation in Python. Extra cases: empty dataset,
polygon location, voltage filter, a tie, a failed load. Needs node, Playwright and the clones (skips otherwise).
Run: python3 -m pytest -q tools/explore/theme/test_pilot_lightning.py
"""
from __future__ import annotations

import functools, hashlib, http.server, importlib.util, json, math, shutil, socketserver, subprocess, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
SRC = Path('/home/claude/src')
VGE, VGE_SHA = SRC / 'ventus-grid-engine', '69b4e88c8464f0310bd67e47ec83ee8afa9e1921'
GA, GA_SHA = SRC / 'gridatlas', 'f944f8dcbc09cd09c0895f0126682ec241cd576f'
SUBS_PATH = 'atlas/releases/202608300453-atlas-v9/data/grid_substations.geojson'
LG, LG_SHA = SRC / 'lightning', '2882145e28a0412de3a5bcfa40a12d7cd894ba90'
FEED_SHA256 = '933f117a61805ee149e75adac90c7aec2605d508fba06fe5ba71443972397b66'
FLASH_ID = 'W_XX-EUMETSAT-Darmstadt,IMG+SAT,MTI1+LI-2-LFL--FD--x-x--ARC-x_C_EUMT_20261027035022_L2PF_OPE_20261027034009_20261027035009_N__O_0023_0000:6916'
FLASH_T = '2026-10-27T03:49:11.939Z'
FLASH_LL = (-5.4567, 57.456001)   # lon, lat as published
from datetime import datetime as _dt
FLASH_MS = int(_dt.fromisoformat(FLASH_T.replace('Z', '+00:00')).timestamp() * 1000)
OPTS = {'radiusKm': 20, 'minimumKv': 132, 'substationLimit': 6, 'solarLimit': 30}

have = shutil.which('node') and all((p / '.git').exists() for p in (VGE, GA, LG))
pytestmark = pytest.mark.skipif(not have, reason='node or clones unavailable')


def git_show(repo: Path, sha: str, path: str) -> bytes:
    return subprocess.run(['git', '-C', str(repo), 'show', f'{sha}:{path}'], capture_output=True, check=True).stdout


def _flash_feature():
    feed = git_show(LG, LG_SHA, 'data/uk_lightning.geojson')
    assert hashlib.sha256(feed).hexdigest() == FEED_SHA256
    f = [x for x in json.loads(feed)['features'] if x['id'] == FLASH_ID]
    assert len(f) == 1 and f[0]['properties']['time_utc'] == FLASH_T and tuple(f[0]['geometry']['coordinates'][:2]) == FLASH_LL
    return f[0]


def reference(features, flash, opts):
    """The original engine, unmodified ES modules from the clone."""
    d = Path(tempfile.mkdtemp(prefix='vge-ref-'))
    for rel in ('engine/lightning-click-context.js', 'engine/v9-geodesy.js', 'engine/v9-nearest-search.js', 'deeplink/contract.js'):
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_bytes(git_show(VGE, VGE_SHA, rel))
    (d / 'package.json').write_text('{"type": "module"}')
    (d / 'in.json').write_text(json.dumps({'features': features, 'flash': flash, 'opts': opts}))
    (d / 'run.mjs').write_text("import fs from 'node:fs';import {createLightningContextEngine} from './engine/lightning-click-context.js';"
                               "const i=JSON.parse(fs.readFileSync('in.json','utf8'));const e=createLightningContextEngine({substations:i.features});"
                               "const c=e.selectFlash(i.flash,i.opts);console.log(JSON.stringify(c.substations.map(s=>({name:s.name,id:s.source_site_id,km:s.km,kv:s.voltages_kv,loc:s.location}))));")
    r = subprocess.run(['node', 'run.mjs'], capture_output=True, text=True, cwd=d)
    assert r.returncode == 0, r.stderr
    shutil.rmtree(d, ignore_errors=True)
    return json.loads(r.stdout)


def bearing(lon1, lat1, lon2, lat2):
    p1, p2, dl = math.radians(lat1), math.radians(lat2), math.radians(lon2 - lon1)
    return (math.degrees(math.atan2(math.sin(dl) * math.cos(p2), math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl))) + 360) % 360


@pytest.fixture(scope='module')
def site():
    spec = importlib.util.spec_from_file_location('inject', HERE / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    tmp = Path(tempfile.mkdtemp(prefix='pilot-lg-'))
    inj.sync_pilot(tmp, inj.copy_assets(tmp))
    (tmp / 'index.html').write_text('x'); (tmp / 'theme' / 'play-index.json').write_text('{}')
    subs = git_show(GA, GA_SHA, SUBS_PATH)
    fx = {
        'real': subs,
        'empty': b'{"type":"FeatureCollection","features":[]}',
        'poly': json.dumps({'type': 'FeatureCollection', 'features': [
            {'type': 'Feature', 'id': 'way/1', 'properties': {'name': 'Square yard', 'voltage': '132000'},
             'geometry': {'type': 'Polygon', 'coordinates': [[[-1.01, 52.0], [-0.99, 52.0], [-0.99, 52.02], [-1.01, 52.02], [-1.01, 52.0]]]}},
            {'type': 'Feature', 'id': 'way/2', 'properties': {'name': 'Multi yard', 'voltage': '400000'},
             'geometry': {'type': 'MultiPolygon', 'coordinates': [[[[-1.2, 52.1], [-1.18, 52.1], [-1.18, 52.12], [-1.2, 52.12], [-1.2, 52.1]]]]}}]}).encode(),
        'tie': json.dumps({'type': 'FeatureCollection', 'features': [
            {'type': 'Feature', 'id': 'node/' + n, 'properties': {'name': 'Tie ' + n, 'voltage': '132000'}, 'geometry': {'type': 'Point', 'coordinates': c}}
            for n, c in (('b', [-1.0, 52.01]), ('a', [-1.0, 51.99]), ('c', [-0.98, 52.0]))]}).encode(),
    }
    for k, v in fx.items():
        (tmp / 'fx' / k).mkdir(parents=True); (tmp / 'fx' / k / 'grid_substations.geojson').write_bytes(v)
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp)); h.log_message = lambda *a, **k: None
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), h); srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{srv.server_address[1]}', fx
    srv.shutdown(); shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    exe = next(iter(sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome'))), None)
    with sync_playwright() as p:
        b = p.chromium.launch(**({'executable_path': str(exe)} if exe else {}))
        yield b
        b.close()


def pilot_readout(browser, base, fx, lon, lat, kind, info, min_kv=132):
    pg = browser.new_page(viewport={'width': 390, 'height': 844})
    pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') else r.abort())
    pg.goto(f'{base}/pilot/index.html?lgga={base}/fx/{fx}/', wait_until='load')
    pg.wait_for_function('window.PILOT && PILOT.layer && PILOT.layer("lightning") && PILOT.layer("lightning")._api')
    out = pg.evaluate('''async ([lon, lat, kind, info, kv]) => { const A = PILOT.layer('lightning')._api; A.S.minKv = kv;
        PILOT.card(A.choose(lon, lat, kind, info));
        for (let i = 0; i < 200; i++) { await new Promise(r => setTimeout(r, 50));
          if (A.S.sel && A.S.sel.lat === lat && A.S.sel.lon === lon) return {rows: A.S.sel.rows.map(a => ({name: a.name, id: a.id, km: a.km, kv: a.kv, at: a.at, bearing: a.bearing}))};
          const el = document.querySelector('.p-lightning-ro'); if (el && /UNKNOWN/.test(el.textContent)) return {failed: el.textContent}; }
        return {timeout: true}; }''', [lon, lat, kind, info, min_kv])
    pg.close()
    return out


def test_parity_with_reference_engine_on_a_real_flash(site, browser):
    base, fx = site
    flash = _flash_feature()
    feats = json.loads(fx['real'])['features']
    ref = reference(feats, flash, OPTS)
    assert len(ref) == 6
    t = FLASH_MS
    got = pilot_readout(browser, base, 'real', FLASH_LL[0], FLASH_LL[1], 'flash', {'id': FLASH_ID, 't': t})
    rows = got['rows']
    assert [(r['name'], r['id']) for r in rows] == [(r['name'] or '', r['id']) for r in ref]
    for a, b in zip(rows, ref):
        assert abs(a['km'] - b['km']) <= 1e-6, (a, b)                    # 1 mm
        assert a['kv'] == b['kv'] and a['at'] == [b['loc']['lon'], b['loc']['lat']]
        assert abs(a['bearing'] - bearing(FLASH_LL[0], FLASH_LL[1], *a['at'])) < 1e-9


def test_flash_time_pin():
    from datetime import datetime
    assert int(datetime.fromisoformat(FLASH_T.replace('Z', '+00:00')).timestamp() * 1000) == FLASH_MS


def test_empty_dataset(site, browser):
    base, _ = site
    assert pilot_readout(browser, base, 'empty', -1.0, 52.0, 'point', {'from': 'test'}) == {'rows': []}


def test_polygon_and_multipolygon_locations(site, browser):
    base, fx = site
    rows = pilot_readout(browser, base, 'poly', -1.0, 52.0, 'point', {'from': 'test'}, 0)['rows']
    assert [r['name'] for r in rows] == ['Square yard', 'Multi yard']
    # the engine's representativePoint (ring vertex mean, closing vertex included) lies inside the yard
    assert -1.01 < rows[0]['at'][0] < -0.99 and 52.0 < rows[0]['at'][1] < 52.02


def test_voltage_filter(site, browser):
    base, _ = site
    rows = pilot_readout(browser, base, 'poly', -1.0, 52.0, 'point', {'from': 'test'}, 400)['rows']
    assert [r['name'] for r in rows] == ['Multi yard'] and rows[0]['kv'] == [400]


def test_tie_order_matches_reference(site, browser):
    base, fx = site
    feats = json.loads(fx['tie'])['features']
    flash = {'type': 'Feature', 'id': 'tie-test', 'geometry': {'type': 'Point', 'coordinates': [-1.0, 52.0]},
             'properties': {'observation_kind': 'optical_lightning_flash', 'time_utc': FLASH_T}}
    ref = reference(feats, flash, OPTS)
    got = pilot_readout(browser, base, 'tie', -1.0, 52.0, 'flash', {'id': 'tie-test', 't': FLASH_MS})['rows']
    assert [r['id'] for r in got] == [r['id'] for r in ref]
    assert abs(got[0]['km'] - got[1]['km']) < 1e-9   # a real tie (1.11 km north and south)


def test_failed_load_is_unknown_not_none(site, browser):
    base, _ = site
    out = pilot_readout(browser, base, 'missing', -1.0, 52.0, 'point', {'from': 'test'})
    assert 'UNKNOWN' in out.get('failed', ''), out
