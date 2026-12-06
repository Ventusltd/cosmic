"""Drone View "Make available offline" (Grid Highway lane OFFLINE, HANGAR-33; owner addendum 1, 2026-12-06 14:50).

Checks:
  - static: sw.js only owns pilot-offline-* caches, leaves other cross-origin requests alone, scope is the pilot folder;
    pilot-offline.js registers only on https/localhost, never under automation without an opt-in, and respects ?offline=1;
  - automation without opt-in: no service worker is registered, the Offline panel is in MORE and GO, the button is
    disabled with the reason, and every group reads "unknown (not downloaded)";
  - opt-in round trip (?offline=1&sw=1, GridAtlas data served same-origin via ?ga=): size shown before download,
    progress, last update date; the worker controls /pilot/ only (the site's other pages stay uncontrolled); then the
    HTTP server is STOPPED and the page reloads from the cache: the app starts, places, graph and grid layers load,
    a flight between cached points arrives and terrain there reads "unknown (not downloaded)"; Remove offline data
    deletes the caches and unregisters the worker.
Builds pilot/ the way inject.py publishes it, from the theme folder (this folder when integrated, else the HWY
integration tree) with this lane's drop-ins laid over it.
Run: python3 -m pytest -q test_pilot_offline.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, json, os, re, shutil, socketserver, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
THEME = HERE if (HERE / 'pilot.html').exists() else Path(os.environ.get('PILOT_THEME', '/tmp/vk/hwy/wt/tools/explore/theme'))
DROP = ('sw.js', 'pilot-offline.js', 'pilot-offline.css')
SW = (HERE / 'sw.js').read_text() if (HERE / 'sw.js').exists() else (THEME / 'sw.js').read_text()
OFF = (HERE / 'pilot-offline.js').read_text() if (HERE / 'pilot-offline.js').exists() else (THEME / 'pilot-offline.js').read_text()
UNKNOWN = 'unknown (not downloaded)'


def _chromium():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return None
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return ''


CH = _chromium()
needs_browser = pytest.mark.skipif(CH is None, reason='Playwright unavailable')


# ---------------------------------------------------------------- static
def test_sw_owns_only_its_caches():
    assert "PREFIX = 'pilot-offline-'" in SW
    assert re.search(r"k\.indexOf\(PREFIX\) === 0", SW), 'activate deletes only its own old caches'
    assert "'pilot-lidar" not in SW
    assert 'importScripts' not in SW


def test_sw_leaves_foreign_requests_alone():
    assert "if (!same && !packCrossOrigin(u)) return;" in SW
    assert "if (req.method !== 'GET') return;" in SW
    assert 'req.url.indexOf(SCOPE) !== 0) return' in SW, 'navigations outside the pilot scope are not handled'


def test_registration_rules():
    assert "location.protocol === 'https:'" in OFF and 'isLocal()' in OFF
    assert 'navigator.webdriver && !OPT' in OFF
    assert 'TEST && !OPT' in OFF, '?offline=1 needs the opt-in'
    assert "{ scope: './' }" in OFF
    assert "P.offline" in OFF and 'PILOT.offline stays' in OFF


def test_never_zero_wording():
    assert "UNKNOWN = 'unknown (not downloaded)'" in OFF
    assert not re.search(r"['\"]0 (MB|KB|files)['\"]", OFF)


# ---------------------------------------------------------------- site
def _build(tmp: Path):
    th = tmp / '_theme'
    shutil.copytree(THEME, th, ignore=shutil.ignore_patterns('__pycache__', 'test_*'))
    for f in DROP:
        if (HERE / f).exists():
            shutil.copyfile(HERE / f, th / f)
    hj = Path('/tmp/vk/hwy/HYPERJUMP/pilot-hyperjump.js')   # until integrated: lay the lane's navigate drop-in over the tree
    if not (th / 'pilot-hyperjump.js').exists() and hj.exists():
        shutil.copyfile(hj, th / 'pilot-hyperjump.js')
    spec = importlib.util.spec_from_file_location('inject_off', th / 'inject.py')
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    if not any(s == 'sw.js' for s, _ in m.PILOT_FILES):      # inject.diff not yet applied in the base tree
        m.PILOT_FILES = tuple(m.PILOT_FILES) + (('sw.js', 'pilot/sw.js'),)
    site = tmp / 'site'
    vers = m.copy_assets(site)
    m.sync_pilot(site, vers)
    (site / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    (site / 'favicon.ico').write_bytes(b'')
    (site / 'theme' / 'play-index.json').write_text('{}')
    if not (site / 'pilot' / 'graph.json').exists():
        (site / 'pilot' / 'graph.json').write_text('{"schema":"gridhighway.graph.v1","nodes":[],"edges":[]}')
    ga = site / 'ga'; ga.mkdir()
    fc = lambda feats: json.dumps({'type': 'FeatureCollection', 'features': feats})
    line = {'type': 'Feature', 'properties': {'name': 'Test line'}, 'geometry': {'type': 'LineString', 'coordinates': [[-1.0, 53.5], [-0.9, 53.55]]}}
    for kv in ('400', '275', '132', '66'):
        (ga / f'grid_{kv}kv.geojson').write_text(fc([line]))
    (ga / 'grid_substations.geojson').write_text(fc([{'type': 'Feature', 'properties': {'name': 'Test Sub'}, 'geometry': {'type': 'Point', 'coordinates': [-1.0, 53.5]}}]))
    assert (site / 'pilot' / 'sw.js').is_file() and (site / 'pilot' / 'pilot-offline.js').is_file()
    html = (site / 'pilot' / 'index.html').read_text()
    assert 'pilot-offline.js?v=' in html and 'pilot-offline.css?v=' in html
    return site


class _Srv:
    def __init__(self, root: Path):
        class Quiet(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *a, **k):
                pass
        self.srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(root)))
        self.srv.daemon_threads = True
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f'http://127.0.0.1:{self.srv.server_address[1]}'

    def stop(self):
        self.srv.shutdown(); self.srv.server_close()


@pytest.fixture()
def site():
    tmp = Path(tempfile.mkdtemp(prefix='pilot-offline-test-'))
    s = _build(tmp)
    srv = _Srv(s)
    yield srv
    try:
        srv.stop()
    except Exception:
        pass
    shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(**({'executable_path': CH} if CH else {}))
        yield b
        b.close()


def _ctx(browser):
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True)
    ctx.add_init_script("localStorage.setItem('p-ticker-hidden','1'); localStorage.setItem('p-stick-hint','1'); localStorage.setItem('p-opening','1')")
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') else r.abort())
    return ctx


def _open(ctx, url):
    pg = ctx.new_page(); errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text and 'net::' not in m.text else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='load')
    pg.wait_for_function('window.PILOT && PILOT.debug && PILOT.debug().ready && PILOT.offlinePack', timeout=20000)
    return pg, errs


def _open_offline_panel_from_go(pg):
    pg.click('#p-cat-go')
    row = pg.locator('#p-sheet [data-p-sheet-cat="go"] [data-p-panel="offline"]')
    assert row.count() == 1, 'GO has a Make available offline row'
    row.click()
    pg.wait_for_function("PILOT.openPanelName() === 'offline'", timeout=5000)


@needs_browser
def test_no_service_worker_under_automation(browser, site):
    ctx = _ctx(browser)
    pg, errs = _open(ctx, site.base + '/pilot/index.html?offline=1&opening=0')
    pg.wait_for_timeout(800)
    assert pg.evaluate('navigator.serviceWorker.getRegistrations().then(r => r.length)') == 0
    a = pg.evaluate('PILOT.offlinePack.swAllowed()')
    assert a['ok'] is False and 'automated' in a['why']
    assert 'offline' in [p['name'] for p in pg.evaluate('PILOT.panels()')]
    pg.click('#p-cat-more')
    assert pg.locator('#p-sheet [data-p-sheet-rows="more"] [data-p-panel="offline"]').count() == 1, 'MORE > Tools lists Offline'
    pg.click('#p-cat-more')
    _open_offline_panel_from_go(pg)
    go = pg.locator('[data-p-off-go]')
    assert go.is_disabled()
    assert 'automated testing' in pg.locator('[data-p-off-msg]').inner_text()
    st = pg.evaluate('PILOT.offlinePack.status()')
    assert st['installed'] is False and all(v.startswith(UNKNOWN) for v in st['groups'].values()), st
    assert pg.evaluate("PILOT.offlinePack.covers(53.5, -1.0).terrain") == UNKNOWN
    assert not errs, errs
    ctx.close()


@needs_browser
def test_offline_round_trip(browser, site):
    ctx = _ctx(browser)
    url = site.base + '/pilot/index.html?offline=1&sw=1&opening=0&ga=/ga/'
    pg, errs = _open(ctx, url)
    assert pg.evaluate('PILOT.offlinePack.swAllowed().ok') is True
    _open_offline_panel_from_go(pg)
    pg.wait_for_function("/Size before download: about [\\d.]+ (KB|MB) in \\d+ files/.test(document.querySelector('[data-p-off-size]').textContent)", timeout=10000)
    size = pg.locator('[data-p-off-size]').inner_text()
    assert 'skipped' in size, size        # 10 km terrain tiles are cross-origin: skipped in ?offline=1 test mode
    assert pg.locator('[data-p-off-when]').inner_text() == UNKNOWN
    pg.click('[data-p-off-go]')
    pg.wait_for_function("localStorage.getItem('p-offline-meta') && document.querySelector('[data-p-off-msg]').textContent.startsWith('Saved for offline')", timeout=30000)
    st = pg.evaluate('PILOT.offlinePack.status()')
    assert st['installed'] and st['sw'] and st['bytes'] > 0, st
    assert st['updated'] and pg.locator('[data-p-off-when]').inner_text() != UNKNOWN
    for g in ('shell', 'places', 'graph', 'grid'):
        assert not st['groups'][g].startswith(UNKNOWN), (g, st['groups'][g])
    assert st['groups']['terrain'].startswith(UNKNOWN), st['groups']['terrain']
    assert pg.locator('[data-p-off-rm]').is_visible()
    reg = pg.evaluate('navigator.serviceWorker.getRegistration().then(r => ({scope: r.scope, script: r.active && r.active.scriptURL}))')
    assert reg['scope'] == site.base + '/pilot/' and reg['script'].startswith(site.base + '/pilot/sw.js'), reg
    pg.wait_for_function('!!navigator.serviceWorker.controller', timeout=5000)
    keys = pg.evaluate("caches.open('pilot-offline-core-v1').then(c => c.keys()).then(ks => ks.map(k => k.url))")
    for want in ('/pilot/index.html', '/pilot/places.json', '/pilot/graph.json', '/pilot/manifest.webmanifest', '/pilot/icon-192.png', '/ga/grid_400kv.geojson', '/ga/grid_substations.geojson'):
        assert any(k.startswith(site.base + want) for k in keys), want
    assert any(re.search(r'/pilot/pilot\.js\?v=[0-9a-f]+$', k) for k in keys)
    # the rest of the site is not controlled
    other = ctx.new_page(); other.goto(site.base + '/index.html')
    assert other.evaluate('!!navigator.serviceWorker.controller') is False
    other.close()

    # ---- the server goes away: everything below comes from the cache
    site.stop()
    ctx.set_offline(True)
    pg.reload(wait_until='load')
    pg.wait_for_function('window.PILOT && PILOT.debug && PILOT.debug().ready && PILOT.offlinePack', timeout=20000)
    assert pg.evaluate('PILOT.places().length') > 1, 'places.json from the cache'
    assert pg.evaluate("PILOT.data.fetchJSON('/ga/grid_400kv.geojson').then(g => g.features.length)") == 1
    assert pg.evaluate("fetch('graph.json').then(r => r.json()).then(g => !!g.schema)") is True
    pl = pg.evaluate('PILOT.places()[1]')
    pg.evaluate(f"PILOT.flyTo({pl['lat']}, {pl['lon']}, {{instant: true}})")
    pg.wait_for_timeout(300)
    assert UNKNOWN in pg.locator('#note').inner_text()
    assert pg.evaluate(f"PILOT.offlinePack.covers({pl['lat']}, {pl['lon']}).terrain") == UNKNOWN
    has_nav = pg.evaluate('!!(window.gridatlas && gridatlas.navigate)')
    assert has_nav or not Path('/tmp/vk/hwy/HYPERJUMP/pilot-hyperjump.js').exists(), 'navigate API loaded'
    if has_nav:   # hyperjump between cached points, offline
        p0 = pg.evaluate('PILOT.places()[0]')
        r = pg.evaluate("([a, b]) => gridatlas.navigate({lat: a, lon: b}, {speed: 'hyper'}).then(() => 'arrived', e => 'error ' + (e && e.code))", [p0['lat'], p0['lon']])
        assert r == 'arrived', r

    # ---- remove
    pg.evaluate('PILOT.offlinePack.remove()')
    assert pg.evaluate("caches.keys().then(k => k.filter(n => n.startsWith('pilot-offline-')).length)") == 0
    assert pg.evaluate('navigator.serviceWorker.getRegistrations().then(r => r.length)') == 0
    assert pg.evaluate("localStorage.getItem('p-offline-meta')") is None
    bad = [e for e in errs if 'ERR_' not in e]
    assert not bad, bad
    ctx.close()
