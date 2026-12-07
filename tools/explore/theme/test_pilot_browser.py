"""Browser tests for the Pilot / Drone View page with every shipped module (Pilot-200, W10 CAPSTAN-41).

Builds pilot/ exactly as inject.py publishes it (copy_assets + sync_pilot) into a temp site, serves it locally and
drives it with Playwright at 390x844 (primary, touch) and 1366x768. Runs with ?offline=1 so no external host is
contacted; modules must degrade quietly offline (CONTRACT.md section 9). Skips without Playwright/Chromium.
Screenshots: $PILOT_SHOTS (default /tmp/vk/pilot200/shots).
Run: python3 -m pytest -q tools/explore/theme/test_pilot_browser.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, json, os, shutil, socketserver, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
SHOTS = Path(os.environ.get('PILOT_SHOTS', '/tmp/vk/pilot200/shots'))
MOD_NAMES = sorted(p.stem[6:] for p in HERE.glob('pilot-*.js'))
ORIGIN = (52.2053, 0.1218)
CONTRACT_MEMBERS = ('cam', 'camLL', 'flyTo', 'stop', 'onFrame', 'on', 'off', 'emit', 'ready', 'module', 'modules',
                    'addLayer', 'removeLayer', 'layer', 'layers', 'setLayerVisible', 'registerMode', 'setMode', 'mode',
                    'hud', 'panel', 'openPanel', 'closePanel', 'card', 'note', 'esc', 'credit', 'toLatLon', 'fromLatLon',
                    'dist', 'bearing', 'ground', 'setFast', 'fast', 'hash', 'debug', 'data')


def _chromium():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return None
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return ''


CH = _chromium()
pytestmark = pytest.mark.skipif(CH is None, reason='Playwright unavailable')


@pytest.fixture(scope='module')
def served():
    spec = importlib.util.spec_from_file_location('inject', HERE / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    tmp = Path(tempfile.mkdtemp(prefix='pilot-test-'))
    vers = inj.copy_assets(tmp)
    inj.sync_pilot(tmp, vers)
    (tmp / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    (tmp / 'favicon.ico').write_bytes(b'')
    (tmp / 'theme' / 'play-index.json').write_text('{}')
    # REPD fixture for the vicinity query-contract tests: one project ~1 km north of ORIGIN (not real data; test only)
    (tmp / 'pilot' / 'repd-fixture.json').write_text(json.dumps({'schema': 'gridatlas.browser-registry.v1', 'generation': 'test', 'source': {'dataset': 'test fixture'},
        'records': [{'repd_ref': 'T1', 'name': 'Fixture project', 'technology': 'solar', 'status': 'operational', 'capacity_mw': 5,
                     'latitude': ORIGIN[0] + 0.009, 'longitude': ORIGIN[1]},
                    # ranking tie-break fixtures, far from ORIGIN (Highlands), identical names and scores
                    {'repd_ref': '30', 'name': 'Alpha Glen', 'technology': 'wind_onshore', 'status': 'operational', 'capacity_mw': 50, 'latitude': 57.3, 'longitude': -4.9},
                    {'repd_ref': '10', 'name': 'Alpha Glen', 'technology': 'wind_onshore', 'status': 'operational', 'capacity_mw': 1, 'latitude': 57.31, 'longitude': -4.91}]}))
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp))
    handler.log_message = lambda *a, **k: None
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{srv.server_address[1]}/pilot/index.html'
    srv.shutdown(); shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(**({'executable_path': CH} if CH else {}))
        yield b
        b.close()


def _open(browser, url, w, h, reduced=False):
    ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=w < 900, is_mobile=w < 900,
                              reduced_motion='reduce' if reduced else 'no-preference')
    pg = ctx.new_page(); errs, ext = [], []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.on('request', lambda r: ext.append(r.url) if not r.url.startswith(('http://127.0.0.1', 'data:', 'blob:')) else None)
    pg.goto(url + '?offline=1', wait_until='load')
    pg.wait_for_timeout(1200)
    return ctx, pg, errs, ext


def _has_pilot(pg):
    return pg.evaluate('!!(window.PILOT && window.PILOT.version)')


# Modules loaded when first needed (B14, pilot-need.js): the page names each once in a pilot-lazy meta with its moment
# ('below <m>' / 'above <m>' metres above the ground, 'after <ms>' from PILOT.ready). Their contract: none is loaded with
# the page; each loads when its moment comes, and then registers like any other module. test_pilot_static.py keeps the
# static half (named once in a meta, never tagged); the tests here keep the moments, read from the page's own list.
LAZY_MS = 15000   # the most a lazy module may take to register once its moment came (fetch and run, local server)
FRAMES = 60       # frames drawn at a pose before "its moment has not come" is read (pilot-need.js checks once a frame)


def _lazy(pg):
    """{name: when} for every module the page loads when first needed, from PILOT.need.list() (the pilot-lazy metas)."""
    return {m['name']: m['when'] for m in pg.evaluate('window.PILOT && PILOT.need && PILOT.need.list ? PILOT.need.list() : []')}


def _fire(pg, when):
    """Bring a lazy module's moment the way a person does: fly below or above its height (instantly), or let time pass."""
    d, v = when.split()[0], float(when.split()[1])
    if d == 'below':
        pg.evaluate(f'PILOT.flyTo({ORIGIN[0]}, {ORIGIN[1]}, {{instant: true, alt: {min(300.0, v / 2)}, dist: 0}})')
    elif d == 'above':
        pg.evaluate(f'PILOT.flyTo({ORIGIN[0]}, {ORIGIN[1]}, {{instant: true, alt: {v + 6000}, dist: 0}})')


def _registers(pg, name, ms):
    """True once PILOT.modules() names it, within ms (a condition, checked every frame)."""
    try:
        pg.wait_for_function(f'PILOT.modules().some(m => m.name === {name!r})', polling='raf', timeout=ms)
        return True
    except Exception:
        return False


def _registered(pg):
    return pg.evaluate('PILOT.modules().map(m => m.name)')


def _open_at(browser, url, at):
    """The page at 390x844 with touch, opened hovering at a pose (#at=lat,lon,height,heading; reduced motion, so no
    arrival swoop), read within a frame of PILOT.ready; it then counts its own frames in window.__frames."""
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True, reduced_motion='reduce')
    pg = ctx.new_page(); errs, reqs = [], []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.on('request', lambda r: reqs.append(r.url))
    pg.goto(url + '?offline=1#at=' + at, wait_until='commit')
    pg.wait_for_function('window.PILOT && PILOT.debug && PILOT.debug().ready', polling='raf', timeout=20000)
    pg.evaluate('window.__t0 = performance.now(); window.__frames = 0; PILOT.onFrame(() => { window.__frames++; }); 1')
    return ctx, pg, errs, reqs


@pytest.mark.parametrize('w,h', [(390, 844), (1366, 768)])
def test_loads_clean_no_sideways_scroll_and_taps(served, browser, w, h):
    ctx, pg, errs, ext = _open(browser, served, w, h)
    SHOTS.mkdir(parents=True, exist_ok=True)
    pg.screenshot(path=str(SHOTS / f'pilot-{w}x{h}.png'))
    assert not errs, errs
    assert not ext, f'offline=1 must not contact external hosts: {ext[:5]}'
    sw, iw = pg.evaluate('[document.documentElement.scrollWidth, innerWidth]')
    assert sw <= iw, f'sideways scroll at {w}: {sw} > {iw}'
    assert pg.evaluate('(() => { const c = document.getElementById("pv"); return c && c.width > 0 && c.height > 0; })()')
    if w < 900:
        small = pg.evaluate('''[...document.querySelectorAll('button, a.pbtn, [role=button], input[type=range], select')]
            .filter(e => { const s = getComputedStyle(e), r = e.getBoundingClientRect();
                           return s.visibility !== 'hidden' && s.display !== 'none' && r.width > 0 && r.height > 0 && r.bottom > 0 && r.top < innerHeight; })
            .filter(e => { const r = e.getBoundingClientRect(); return Math.min(r.width, r.height) < 43.5; })
            .map(e => (e.id || e.className || e.tagName) + ':' + Math.round(e.getBoundingClientRect().width) + 'x' + Math.round(e.getBoundingClientRect().height))''')
        assert not small, f'tap targets under 44 px at {w}: {small}'
    ctx.close()


def test_contract_surface_and_modules_registered(served, browser):
    ctx, pg, errs, _ = _open(browser, served, 390, 844)
    if not _has_pilot(pg):
        ctx.close(); pytest.skip('core pilot.js does not expose window.PILOT yet (W01)')
    assert pg.evaluate('window.PILOT.version') == '1'
    assert pg.evaluate('!!window.__pilot'), 'window.__pilot back-compat'
    missing = pg.evaluate(f'{list(CONTRACT_MEMBERS)!r}.filter(k => !(k in window.PILOT))')
    assert not missing, f'PILOT is missing contract members: {missing}'
    assert pg.evaluate('typeof PILOT.data.fetchJSON') == 'function'
    assert pg.evaluate('PILOT.offline') is True
    lazy = _lazy(pg)
    assert set(lazy) <= set(MOD_NAMES), f'a pilot-lazy meta names a module that is not shipped: {sorted(set(lazy) - set(MOD_NAMES))}'
    got = _registered(pg)
    first = sorted(set(MOD_NAMES) - set(lazy))
    assert not [n for n in first if n not in got], f'first-load modules not registered with the page: {[n for n in first if n not in got]}'
    assert set(got) <= set(MOD_NAMES), f'registered modules that are not shipped: {sorted(set(got) - set(MOD_NAMES))}'
    for name, when in sorted(lazy.items()):   # each module loaded when first needed registers once its moment comes (B14)
        _fire(pg, when)
        wait = LAZY_MS + (int(float(when.split()[1])) if when.startswith('after') else 0)
        assert _registers(pg, name, wait), f'{name} ({when}) did not register within {wait} ms of its moment: {pg.evaluate("PILOT.need.list()")}'
    got = _registered(pg)
    assert sorted(got) == MOD_NAMES, f'registered {got}, shipped {MOD_NAMES}'
    d = pg.evaluate('PILOT.debug()')
    assert {'fps', 'layers', 'origin', 'fast', 'mode'} <= set(d)
    assert not errs, errs
    ctx.close()


def test_lazy_modules_wait_for_their_moment(served, browser):
    """B14's contract for modules loaded when first needed, in place of "every module at page load": opened where its
    moment has not come, a lazy module is neither fetched nor registered, even after FRAMES frames there; it registers
    once the moment comes. 'below <m>': opened hovering above every such height, then flown below; 'above <m>': opened
    below every such height, then flown above; 'after <ms>': read within a frame of PILOT.ready, and registered no
    sooner than its time (1 s of slack for reading ready late) and within LAZY_MS after it."""
    lo = f'{ORIGIN[0]:.5f},{ORIGIN[1]:.5f},300,0'
    ctx, pg, errs, _ = _open_at(browser, served, lo)
    if not _has_pilot(pg):
        ctx.close(); pytest.skip('core pilot.js does not expose window.PILOT yet (W01)')
    lazy = _lazy(pg); ctx.close()
    if not lazy:
        pytest.skip('no module in this tree is loaded when first needed (no pilot-lazy meta)')
    kinds = sorted({w.split()[0] for w in lazy.values()})
    assert set(kinds) <= {'below', 'above', 'after'}, f'a moment this test does not know: {lazy}'
    for kind in kinds:
        group = {n: w for n, w in lazy.items() if w.split()[0] == kind}
        m = [float(w.split()[1]) for w in group.values()]
        h = max(m) + 15000 if kind == 'below' else (max(40.0, min(300.0, min(m) / 2)) if kind == 'above' else 300.0)
        ctx, pg, errs, reqs = _open_at(browser, served, f'{ORIGIN[0]:.5f},{ORIGIN[1]:.5f},{h:.0f},0')
        early = [n for n in group if n in _registered(pg)]
        if kind != 'after':   # hold the pose for FRAMES frames: pilot-need.js looks for the moment once a frame
            pg.wait_for_function(f'window.__frames >= {FRAMES}', polling='raf', timeout=30000)
            agl = pg.evaluate('PILOT.camLL().agl')
            assert (agl > max(m)) if kind == 'below' else (agl < min(m)), f'{kind}: the camera stood at {agl} m, not on the far side of {m}'
            early += [n for n in group if n in _registered(pg) and n not in early]
        fetched = [n for n in group if any(f'/pilot-{n}.js' in u for u in reqs)]
        assert not early and not fetched, f'{kind}: loaded before its moment, opened at {h:.0f} m: registered {early}, fetched {fetched}; {pg.evaluate("PILOT.need.list()")}'
        for name, when in sorted(group.items()):
            _fire(pg, when)
            wait = LAZY_MS + (int(float(when.split()[1])) if kind == 'after' else 0)
            assert _registers(pg, name, wait), f'{name} ({when}) did not register within {wait} ms of its moment: {pg.evaluate("PILOT.need.list()")}'
            if kind == 'after':
                took = pg.evaluate('performance.now() - window.__t0')
                assert took >= float(when.split()[1]) - 1000, f'{name} ({when}) registered {took:.0f} ms after PILOT.ready, before its moment'
        assert not errs, errs
        ctx.close()


def test_flyto_instant_and_reduced_motion(served, browser):
    ctx, pg, errs, _ = _open(browser, served, 390, 844, reduced=True)
    if not _has_pilot(pg):
        ctx.close(); pytest.skip('core pilot.js does not expose window.PILOT yet (W01)')
    # Durham (54.7761, -1.5733) -> must arrive without a long animation under reduced motion
    t = pg.evaluate('''(async () => { const t0 = performance.now();
        await Promise.race([PILOT.flyTo(54.7761, -1.5733, {dist: 0, alt: 300}), new Promise((_, j) => setTimeout(() => j('timeout'), 4000))]);
        const c = PILOT.camLL(); return [performance.now() - t0, c.lat, c.lon]; })()''')
    assert t[0] < 2500, f'reduced motion flyTo took {t[0]:.0f} ms'
    assert pg.evaluate(f'PILOT.dist({t[1]}, {t[2]}, 54.7761, -1.5733)') < 1500
    assert not errs, errs
    ctx.close()


def test_long_flight_fast_arc_reaches_target(served, browser):
    ctx, pg, errs, _ = _open(browser, served, 1366, 768)
    if not _has_pilot(pg):
        ctx.close(); pytest.skip('core pilot.js does not expose window.PILOT yet (W01)')
    pg.evaluate('PILOT.flyTo(51.5072, -0.1276, {instant: true, dist: 0})')
    r = pg.evaluate('''(async () => { if ('_timeScale' in PILOT) PILOT._timeScale = 8;
        const t0 = performance.now();
        await Promise.race([PILOT.flyTo(52.2053, 0.1218, {dist: 0}), new Promise((_, j) => setTimeout(() => j('timeout'), 30000))]);
        const c = PILOT.camLL(); return [performance.now() - t0, PILOT.dist(c.lat, c.lon, 52.2053, 0.1218)]; })()''')
    assert r[1] < 1500, f'arrived {r[1]:.0f} m from Cambridge'
    assert not errs, errs
    ctx.close()


@pytest.mark.parametrize('name', MOD_NAMES)
def test_module_smoke(served, browser, name):
    """Each shipped module registers, adds its UI/layers without errors, and survives a flight offline."""
    ctx, pg, errs, ext = _open(browser, served, 390, 844)
    if not _has_pilot(pg):
        ctx.close(); pytest.skip('core pilot.js does not expose window.PILOT yet (W01)')
    lazy = _lazy(pg)
    if name in lazy:   # loaded when first needed (B14): its moment comes first, then it must register
        _fire(pg, lazy[name])
        wait = LAZY_MS + (int(float(lazy[name].split()[1])) if lazy[name].startswith('after') else 0)
        assert _registers(pg, name, wait), f'{name} ({lazy[name]}) did not register within {wait} ms of its moment: {pg.evaluate("PILOT.need.list()")}'
    assert name in pg.evaluate('PILOT.modules().map(m => m.name)')
    pg.evaluate('PILOT.flyTo(53.4808, -2.2426, {instant: true})')
    pg.wait_for_timeout(500)
    if name == 'goto':
        assert pg.evaluate('!!(PILOT.goto && typeof PILOT.goto === "object") || !!document.querySelector("[class*=p-goto-], [id^=p-goto-]")')
    if name == 'modes':
        for m in pg.evaluate('(PILOT.modes ? Object.keys(PILOT.modes) : [])') or []:
            pg.evaluate(f'PILOT.setMode({m!r})')
        pg.evaluate('PILOT.setMode("sat"); PILOT.setMode("map")')
    sw, iw = pg.evaluate('[document.documentElement.scrollWidth, innerWidth]')
    assert sw <= iw
    assert not errs, errs
    assert not ext, ext[:5]
    ctx.close()


def test_vicinity_query_contract_states(served, browser):
    """Review finding 1: radius in metres end to end; loaded / empty / error / timeout are distinct and shown."""
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True)
    pg = ctx.new_page()
    pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') else r.abort())
    pg.goto(served + '?repdsrc=repd-fixture.json', wait_until='load')
    pg.wait_for_timeout(800)
    if not pg.evaluate('!!(window.PILOT && PILOT.vicinity && PILOT.layer && PILOT.layer("repd"))'):
        ctx.close(); pytest.skip('vicinity or repd module not shipped')
    pg.evaluate('PILOT.layer("repd")._api.load()')
    lat, lon = ORIGIN
    # 1) a project 1 km away in a 10 km search is found
    r = pg.evaluate(f'PILOT.vicinity.deploy({lat}, {lon}, {{radiusKm: 10}}).then(x => ({{st: x.repd.status, n: x.repd.model && x.repd.model.count, km: x.repd.model && x.repd.model.rows[0] && x.repd.model.rows[0].km, ukpn: x.ukpn.status}}))')
    assert r['st'] == 'ok' and r['n'] == 1 and 0.9 < r['km'] < 1.1, r
    # 3) a failed fetch (UKPN archive unreachable) is an error, never "0 found"
    assert r['ukpn'] == 'error', r
    pg.evaluate('PILOT.openPanel && PILOT.openPanel("vicinity")')
    pg.evaluate('document.querySelector(".p-vicinity-tab[data-tab=ukpn]") && document.querySelector(".p-vicinity-tab[data-tab=ukpn]").click()')
    txt = pg.evaluate('(document.querySelector(".p-vicinity-list") || {}).textContent || ""')
    assert 'not the same as none nearby' in txt, txt
    # 2) an empty success says the data loaded
    r = pg.evaluate('PILOT.vicinity.deploy(57.5, -4.5, {radiusKm: 10}).then(x => ({st: x.repd.status, n: x.repd.model && x.repd.model.count}))')
    assert r == {'st': 'ok', 'n': 0}, r
    # 4) a delayed reply is a timeout, not an empty result
    pg.evaluate("""(() => { const o = PILOT.emit; PILOT.emit = function (n, d) { if (n === 'repd:query') { setTimeout(() => o.call(PILOT, n, d), 3000); return; } return o.apply(PILOT, arguments); }; })()""")
    r = pg.evaluate(f'PILOT.vicinity.deploy({lat}, {lon}, {{radiusKm: 10}}).then(x => x.repd.status)')
    assert r == 'timeout', r
    ctx.close()


def test_no_overlapping_controls_at_390(served, browser):
    """Fixed controls and HUD clusters do not sit on each other on a phone (canvas, reticle and toasts excluded)."""
    ctx, pg, errs, _ = _open(browser, served, 390, 844)
    bad = pg.evaluate('''(() => { const out = [];
      for (const e of document.querySelectorAll('body *')) { const s = getComputedStyle(e);
        if (!(s.position === 'fixed' || s.position === 'absolute') || s.display === 'none' || s.visibility === 'hidden') continue;
        if (e.id === 'pv' || e.classList.contains('reticle') || /toast/.test(e.className) || e.id === 'note') continue;
        const r = e.getBoundingClientRect(); if (r.width < 30 || r.height < 20) continue;
        if (out.some(o => o.el.contains(e))) continue;
        out.push({el: e, id: e.id || String(e.className), r}); }
      const res = [];
      for (let i = 0; i < out.length; i++) for (let j = i + 1; j < out.length; j++) { const a = out[i].r, c = out[j].r;
        const w = Math.min(a.right, c.right) - Math.max(a.left, c.left), h = Math.min(a.bottom, c.bottom) - Math.max(a.top, c.top);
        if (w > 4 && h > 4 && !out[i].el.contains(out[j].el) && !out[j].el.contains(out[i].el)) res.push(out[i].id + ' x ' + out[j].id); }
      return res; })()''')
    assert not bad, f'overlapping controls at 390x844: {bad}'
    ctx.close()


def test_repd_ranking_matches_gridatlas_order(served, browser):
    """GridAtlas rankRepdProjects: score, then name, then repd_ref (numeric); MW plays no part; limit 20."""
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}); pg = ctx.new_page()
    pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') else r.abort())
    pg.goto(served + '?repdsrc=repd-fixture.json', wait_until='load'); pg.wait_for_timeout(600)
    if not pg.evaluate('!!(window.PILOT && PILOT.layer && PILOT.layer("repd"))'):
        ctx.close(); pytest.skip('repd module not shipped')
    refs = pg.evaluate('PILOT.layer("repd")._api.load().then(() => { const A = PILOT.layer("repd")._api; return A.search("Alpha Glen", 20, true).map(m => A.rec(m.i).repd_ref); })')
    assert refs == ['10', '30'], refs
    ctx.close()


def test_vicinity_substations_never_wait_for_optional_layers(served, browser):
    """CVAA grid-first critical path: substations show as soon as they are known, while REPD is still answering."""
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}); pg = ctx.new_page()
    pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') else r.abort())
    pg.goto(served + '?repdsrc=repd-fixture.json', wait_until='load'); pg.wait_for_timeout(600)
    if not pg.evaluate('!!(window.PILOT && PILOT.vicinity)'):
        ctx.close(); pytest.skip('vicinity not shipped')
    pg.evaluate("""(() => { const o = PILOT.emit; PILOT.emit = function (n, d) { if (n === 'repd:query') { setTimeout(() => o.call(PILOT, n, d), 5000); return; } return o.apply(PILOT, arguments); }; })()""")
    lat, lon = ORIGIN
    pg.evaluate(f'void (window.__vd = PILOT.vicinity.deploy({lat}, {lon}, {{radiusKm: 10}}))')
    pg.wait_for_function('PILOT.vicinity.state().result && PILOT.vicinity.state().result.grid', timeout=1200)
    early = pg.evaluate('Object.keys(PILOT.vicinity.state().result)')
    assert 'grid' in early and 'repd' not in early, early
    assert pg.evaluate('window.__vd.then(x => x.repd.status)') == 'timeout'   # and the slow layer is reported, not zeroed
    ctx.close()
