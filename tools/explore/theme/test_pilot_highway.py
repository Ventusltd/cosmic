"""Tests for the Grid Highway look (theme/pilot-highway.js + pilot-highway.css; HWY DARKSCADA / PYLON-52, folded by WP13 / SV-1).

The view state (Grid Highway | Satellite | Street, storage, URL, key Y) is pilot-view.js and has its own test,
test_pilot_view.py. This file checks the look the view engages.
Static: contract shell, GridAtlas voltage colours pinned (and equal to pilot-dark.js), unknown voltage neutral grey,
honesty wording, no second national layer and no own horizon layer, no switch / key / storage of its own, inject
order and page tags, the pilot-dark mask / quiet / ground 'none' hooks.
Browser (Playwright, skipped without Chromium): builds pilot/ as inject.py publishes it, serves GridAtlas grid GeoJSON
from a local checkout through the grid module's ?ga= override (every other host blocked), then checks the Grid
Highway view (#view=highway: core mode 'grid', no imagery, all grid layers on, DARK wire ground, no vignette), the not-live line, the
SCADA readout (ID, NAME, kV, LINKS, DIST; unknown never zero), beacons, the layers hwy-national and hwy-horizon
absent, the star pose (900 m, -28 degrees) and the user's layers put back on leaving. Screenshots: $HWY_SHOTS
(default /tmp/vk/build/WP13/shots).
Run: python3 -m pytest -q tools/explore/theme/test_pilot_highway.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, math, os, re, shutil, socketserver, subprocess, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
JS = HERE / 'pilot-highway.js'
CSS = HERE / 'pilot-highway.css'
SHOTS = Path(os.environ.get('HWY_SHOTS', '/tmp/vk/build/WP13/shots'))
GA = Path(os.environ.get('GRIDATLAS_DIR', '/home/claude/gridatlas'))
GA_REL = GA / 'atlas/releases/202608300453-atlas-v9'
ORIGIN = (51.5072, -0.1276)
TAG = 'Illustrative network model from public data · not live'
GA_COLS = {'400': '#0054ff', '275': '#ff0000', '220': '#ff9900', '132': '#00cc00', '66': '#b200ff'}


def js():
    return JS.read_text()


# ---------------------------------------------------------------- static
def test_module_shell():
    s = re.sub(r'/\*.*?\*/', '', js(), flags=re.S).lstrip()
    assert s.startswith('(function () {')
    assert s.index('if (!window.PILOT) return;') < s.index("P.module('highway'")
    assert 'document.write' not in s and 'eval(' not in s and not re.search(r'\bimport\s+[\w{]', s)
    assert not re.search(r'window\.\w+\s*=', s), 'no globals'
    assert 'fetch' not in s, 'owns no data: every layer comes from its own module'


def test_js_parses():
    if not shutil.which('node'):
        pytest.skip('node not installed')
    for f in (JS, HERE / 'pilot-view.js', HERE / 'pilot-dark.js', HERE / 'pilot-sheet.js', HERE / 'pilot-arrival.js'):
        r = subprocess.run(['node', '--check', str(f)], capture_output=True, text=True)
        assert r.returncode == 0, (f.name, r.stderr)


def test_palette_is_gridatlas_and_matches_dark():
    s = js()
    for k, c in GA_COLS.items():
        assert f"'{k}': '{c}'" in s, k
    dark = (HERE / 'pilot-dark.js').read_text()
    for k, c in GA_COLS.items():
        assert re.search(rf"'{k}': \{{ col: '{c}'", dark), f'pilot-dark disagrees on {k}'
    assert "UKPN_COL = '#ff00ff'" in s
    idx = GA_REL / 'index.html'
    if idx.is_file():
        h = idx.read_text()
        for k, c in GA_COLS.items():
            assert re.search(rf'id: "{k}",\s+label: "{k}kV",\s+color: "{c}", type: "line"', h), k
        assert re.search(r'id: "11kv",\s+label: "11kV \(UKPN\)", color: "#ff00ff"', h)
    css = CSS.read_text()
    for frag in ('#00ffff', '#66ccff', "'Courier New'", '#0b0e14'):
        assert frag in css, frag


def test_honesty_wording():
    s = js()
    assert f"TAG = '{TAG}'" in s
    assert 'not a connection study' in s and 'unknown, never zero' in s and 'not operational telemetry' in s
    low = re.sub(r'/\*.*?\*/', '', s, flags=re.S).lower()
    for bad in ('real-time', 'realtime', 'live data', 'live feed', 'telemetry feed', 'power flow:', ' mw '):
        assert bad not in low, bad
    # the status slot flashes text matching core ALERT_RX: the readout must not trip it
    rx = re.compile(r'unavailable|offline|could not|cannot|failed|error|not loaded', re.I)
    assert not rx.search(TAG) and not rx.search(re.search(r"NOTE = '([^']*)'", s).group(1))
    assert not re.search(r'\b(god|holy|divine|sacred|temple|heaven|prayer)\b', s + CSS.read_text(), re.I)


def test_one_look_no_second_national_no_own_horizon():
    s = re.sub(r'/\*.*?\*/', '', js(), flags=re.S)
    assert "'hwy-national'" not in s and "'hwy-horizon'" not in s, 'ZOOMOUT zoom-wide and pilot-horizon.js own those'
    assert "id: 'hwy-beacons'" in s
    assert 'data-p-highway-toggle' not in s, 'the one view control is pilot-view.js'
    assert 'localStorage' not in s and "P.key(" not in s and "P.hud('top:highway'" not in s
    assert "UNKNOWN_COL = '#8a8f98'" in s and "(c ? SUB_COL : UNKNOWN_COL)" in s, 'unknown voltage draws neutral grey'
    assert 'if (!cnt) return null;' in s, 'no mapped line end found reads unknown, never zero'
    assert re.search(r"STAR = \{ agl: 900, pitchDeg: -28, cruise: 'FAST 1' \}", s)
    assert "P.emit('star:pose'" in s


def test_inject_order_and_page_tags():
    inj = (HERE / 'inject.py').read_text()
    assert "'dark', 'darkfx', 'highway', 'view'," in inj
    page = (HERE / 'pilot.html').read_text()
    for t in ('<script src="pilot-highway.js"></script>', '<script src="pilot-view.js"></script>', 'href="pilot-highway.css"'):
        assert page.count(t) == 1, t
    assert page.index('pilot-darkfx.js') < page.index('pilot-highway.js') < page.index('pilot-view.js')


def test_dark_hooks_for_highway():
    d = (HERE / 'pilot-dark.js').read_text()
    assert 'if (d.mask != null)' in d and 'if (d.quiet != null)' in d
    assert 'maskLayer.visible = on && S.mask' in d and 'if (!S.on || S.quiet)' in d
    assert "gm === 'none' ? 'none'" in d and "if (S.ground === 'none') return;" in d, 'glow over imagery, no dark ground'


def test_css_prefixed():
    css = re.sub(r'/\*.*?\*/', '', CSS.read_text(), flags=re.S)
    core = {'hud', 'hud-x', 'pv', 'ro', 'rt', 'h-tape'}
    for sel in re.findall(r'([^{}@;]+)\{', css):
        for tok in re.findall(r'[.#]([a-zA-Z][\w-]*)', sel):
            assert tok.startswith('p-') or tok in core, tok


# ---------------------------------------------------------------- browser
def _chromium():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return None
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return ''


CH = _chromium()
browser_only = pytest.mark.skipif(CH is None, reason='Playwright unavailable')


@pytest.fixture(scope='module')
def served():
    spec = importlib.util.spec_from_file_location('inject', HERE / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    tmp = Path(tempfile.mkdtemp(prefix='pilot-hwy-'))
    vers = inj.copy_assets(tmp)
    inj.sync_pilot(tmp, vers)
    (tmp / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    (tmp / 'favicon.ico').write_bytes(b'')
    (tmp / 'theme' / 'play-index.json').write_text('{}')
    ga = tmp / 'ga'
    have_ga = (GA_REL / 'data' / 'grid_400kv.geojson').is_file()
    if have_ga:   # real GridAtlas files served locally, never copied into cosmic
        ga.mkdir()
        for f in ('grid_400kv.geojson', 'grid_275kv.geojson', 'grid_132kv.geojson', 'grid_66kv.geojson', 'grid_substations.geojson'):
            if (GA_REL / 'data' / f).is_file():
                shutil.copyfile(GA_REL / 'data' / f, ga / f)

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a, **k):
            pass
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(tmp)))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{srv.server_address[1]}'
    yield {'url': base + '/pilot/index.html', 'ga': base + '/ga/' if have_ga else None}
    srv.shutdown(); shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(**({'executable_path': CH} if CH else {}))
        yield b
        b.close()


USER_GRID = "{'400':true,'275':true,'132':false,'66':false,subs:true}"


def _open(browser, served, w, h, query='', hash_=''):
    ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=w < 900, is_mobile=w < 900)
    ctx.route(re.compile(r'^https?://(?!127\.0\.0\.1).*'), lambda r: r.abort())
    ctx.add_init_script("try{if(!sessionStorage.getItem('hwy-seeded')){sessionStorage.setItem('hwy-seeded','1');"
                        f"localStorage.setItem('p-grid-on',JSON.stringify({USER_GRID}))}}}}catch(e){{}}")
    pg = ctx.new_page(); errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'net::ERR' not in m.text and 'Failed to load resource' not in m.text else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    q = ('?ga=' + served['ga']) if served['ga'] else '?offline=1'
    pg.goto(served['url'] + q + query + f'#at={ORIGIN[0]},{ORIGIN[1]},600' + hash_, wait_until='load')
    pg.wait_for_function('window.PILOT && PILOT.highway && PILOT.view && PILOT.view.status().started', timeout=15000)
    pg.wait_for_timeout(1200)
    return ctx, pg, errs


def _st(pg):
    return pg.evaluate('''() => { const g = PILOT.layer('grid'), on = g && g._api ? Object.assign({}, g._api.on) : null;
      let d = null; PILOT.emit('dark:debug', {reply: x => d = x});
      return { hwy: PILOT.highway.state(), cls: document.documentElement.classList.contains('p-highway-on'), grid: on,
               ukpn: PILOT.layer('ukpn') ? PILOT.layer('ukpn').visible !== false : null,
               repd: PILOT.layer('repd') ? PILOT.layer('repd').visible !== false : null,
               dark: d && { on: d.on, km: d.km, ground: d.ground, mask: d.mask, quiet: d.quiet },
               mask: PILOT.layer('dark-mask').visible, hash: location.hash, search: location.search,
               view: PILOT.view ? PILOT.view.get() : null, mode: PILOT.mode(),
               layers: Object.fromEntries(['hwy-national', 'hwy-horizon', 'hwy-beacons'].map(id => [id, PILOT.layer(id) ? PILOT.layer(id).visible !== false : null])) }; }''')


def _readout(pg):
    pg.evaluate('PILOT.hudDetails(true)')
    pg.wait_for_function("document.querySelector('.p-highway-dl [data-p-highway=\"dist\"]')", timeout=5000)
    return pg.evaluate('''() => Object.fromEntries([...document.querySelectorAll('.p-highway-dl dd')].map(d => [d.dataset.pHighway, d.textContent.trim()]))''')


@browser_only
@pytest.mark.parametrize('w,h', [(390, 844), (1366, 768)])
def test_default_look_layers_dark_tag_readout(served, browser, w, h):
    SHOTS.mkdir(parents=True, exist_ok=True)
    ctx, pg, errs = _open(browser, served, w, h, hash_='&view=highway')
    st = _st(pg)
    assert st['hwy']['on'] and st['cls'] and st['view'] == 'highway' and st['mode'] == 'grid', st
    assert st['grid'] and all(st['grid'][k] for k in ('400', '275', '132', '66', 'subs')), st['grid']
    assert st['ukpn'] is True and st['repd'] is True
    assert st['dark'] == {'on': True, 'km': 10, 'ground': 'wire', 'mask': False, 'quiet': True}, st['dark']
    assert st['mask'] is False, 'no focus vignette in the Grid Highway'
    assert st['layers']['hwy-national'] is None and st['layers']['hwy-horizon'] is None, st['layers']
    assert st['layers']['hwy-beacons'] is True
    tag = pg.locator('.p-highway-tag')
    assert tag.is_visible() and tag.inner_text().strip() == TAG
    tb, hb = tag.bounding_box(), pg.locator('.hud-strip').bounding_box()
    assert tb['y'] >= hb['y'] + hb['height'] - 2 and tb['y'] < 140, 'right under the HUD strip'
    assert pg.evaluate("(() => { const t = document.querySelector('.p-highway-tag'); return t.scrollWidth <= t.clientWidth + 1; })()"), 'tag never cut'
    assert pg.evaluate('document.documentElement.scrollWidth <= innerWidth')
    pg.wait_for_timeout(1500)
    pg.screenshot(path=str(SHOTS / f'highway-view-{w}x{h}.png'))
    r = _readout(pg)
    assert set(r) == {'id', 'name', 'kv', 'links', 'dist'}
    for k, v in r.items():
        assert v, k
        assert not re.fullmatch(r'0( m| km)?|0 kV.*|0|none found.*', v), f'{k} reads zero: {v}'
    assert 'straight line' in r['dist']
    note = pg.locator('.p-highway-note').inner_text()
    assert TAG in note and 'not a connection study' in note
    if served['ga']:
        pg.wait_for_function('PILOT.highway.state().subs > 0', timeout=20000)
        r = _readout(pg)
        assert r['id'] != 'unknown' and ('kV' in r['kv'] or r['kv'] == 'unknown')
        assert not re.search(r'\b(750|400000|11000|NaN) kV', r['kv']), r['kv']
        pg.wait_for_timeout(800)
        assert pg.evaluate('PILOT.highway.state().beacons') > 0
    assert not errs, errs
    ctx.close()


@browser_only
def test_focus_event_readout(served, browser):
    ctx, pg, errs = _open(browser, served, 1366, 768, hash_='&view=highway')
    assert _st(pg)['hwy']['on']
    pg.wait_for_function('!PILOT.debug().flight', timeout=15000)   # opening swoop over: the camera holds still
    pg.evaluate("PILOT.emit('highway:focus', {id: 'TEST-NODE-1', name: 'Test node <b>x</b>', kv: 275, lat: 51.52, lon: -0.10, connections: 3})")
    pg.wait_for_timeout(500)
    r = _readout(pg)
    assert r['id'] == 'TEST-NODE-1' and r['name'] == 'Test node <b>x</b>', 'names escaped, shown as text'
    assert r['kv'] == '275 kV class' and r['links'].startswith('3 ') and 'network model' in r['links']
    m = re.match(r'([\d.]+) (m|km)', r['dist']); assert m, r['dist']
    want = pg.evaluate('(() => { const c = PILOT.camLL(); return PILOT.dist(c.lat, c.lon, 51.52, -0.10); })()')
    got = float(m.group(1)) * (1000 if m.group(2) == 'km' else 1)
    assert abs(got - want) <= max(15, want * 0.01)
    assert pg.evaluate("document.querySelector('.p-highway-scada').textContent.includes('selected node')")
    # a node with nothing known reads unknown, never zero
    pg.evaluate("PILOT.highway.focus({lat: 51.53, lon: -0.11, kind: 'REPD site'})")
    pg.wait_for_timeout(400)
    r = _readout(pg)
    assert r['name'] == 'unknown REPD site' and r['kv'] == 'unknown' and r['links'] == 'unknown'
    # an OSM voltage string with junk in it never prints NaN
    pg.evaluate("PILOT.highway.focus({lat: 51.53, lon: -0.11, name: 'V', voltage: '400000;x;132000', kind: 'substation'})")
    pg.wait_for_timeout(400)
    assert _readout(pg)['kv'] == '400 / 132 kV'
    assert not errs, errs
    ctx.close()


@browser_only
def test_star_pose_and_leaving_restores_layers(served, browser):
    ctx, pg, errs = _open(browser, served, 390, 844, hash_='&view=highway')
    pg.wait_for_function('!PILOT.debug().flight', timeout=15000)
    pg.evaluate("() => { window.__star = []; PILOT.on('star:pose', d => window.__star.push(d)); }")
    c = pg.evaluate('PILOT.highway.star().then(() => PILOT.camLL())')
    assert abs(c['agl'] - 900) <= 20, c
    assert abs(c['pitch'] * 180 / math.pi + 28) <= 1, c
    ev = pg.evaluate('window.__star')
    assert len(ev) == 1 and abs(ev[0]['agl'] - 900) <= 20 and abs(ev[0]['pitchDeg'] + 28) <= 1, ev
    # with a target (HYPERJUMP / ZOOMOUT land in it): the camera looks at the target from the star pose
    c = pg.evaluate("PILOT.highway.star({lat: 51.52, lon: -0.09, name: 'T'}).then(() => PILOT.camLL())")
    assert abs(c['agl'] - 900) <= 20 and abs(c['pitch'] * 180 / math.pi + 28) <= 1, c
    d = pg.evaluate('(() => { const c = PILOT.camLL(); return PILOT.dist(c.lat, c.lon, 51.52, -0.09); })()')
    assert abs(d - 900 / math.tan(math.radians(28))) < 60, d
    # leaving the Grid Highway puts the user's own layer choices back
    pg.evaluate("PILOT.view.set('map', {persist: false})")
    pg.wait_for_timeout(300)
    st = _st(pg)
    assert not st['hwy']['on'] and not st['cls'] and st['mode'] == 'map' and st['view'] == 'map'
    assert st['grid'] == {'400': True, '275': True, '132': False, '66': False, 'subs': True}, st['grid']
    assert st['dark']['mask'] is True and st['dark']['quiet'] is False
    assert not pg.locator('.p-highway-tag').is_visible()
    pg.evaluate("PILOT.emit('highway:set', {on: true})")   # older callers: routed to the view
    pg.wait_for_timeout(300)
    st = _st(pg)
    assert st['hwy']['on'] and st['view'] == 'highway' and st['mode'] == 'grid'
    assert not errs, errs
    ctx.close()
