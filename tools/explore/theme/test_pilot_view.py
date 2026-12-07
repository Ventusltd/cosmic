"""Tests for the one view state of Drone View (theme/pilot-view.js; WP13 / STARVIEW SV-1, owner addenda 6, 7 and 8).

Static: contract shell, one storage key written by one module, the row Satellite | Grid Highway | Map, Map styles
CARTO only (Dark as GridAtlas, Light for comparison; no OpenStreetMap standard tiles), GridAtlas repo@sha recorded,
the help line says what downloads what, no LiDAR and no fetch.
Browser (Playwright, skipped without Chromium; every non-local host blocked): a fresh profile opens on Satellite
(core mode 'sat'); exactly one view control in VIEW; the dark wireframe Grid Highway is one tap away; Map is CARTO dark
with Light to compare, remembered and carried in the URL, credits following; a stored light or street choice does not
restore at start; PILOT.view.set('map', {persist: false}) leaves localStorage 'pilot.view' alone; key Y; URL rules;
ALWAYS DARK: in every view and Map style (CARTO tiles answered with pure white tiles) the HUD strip, the category
row, the sky and the ground beyond the tiles sample dark, and the light tiles themselves are dimmed; zero LiDAR
requests in 10 s of flight. Screenshots: $HWY_SHOTS (default /tmp/vk/build/WP13/shots).
Run: python3 -m pytest -q tools/explore/theme/test_pilot_view.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, io, os, re, shutil, socketserver, subprocess, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
JS = HERE / 'pilot-view.js'
SHOTS = Path(os.environ.get('HWY_SHOTS', '/tmp/vk/build/WP13/shots'))
GA = Path(os.environ.get('GRIDATLAS_DIR', '/home/claude/gridatlas'))
GA_REL = GA / 'atlas/releases/202608300453-atlas-v9'
ORIGIN = (51.5072, -0.1276)
DARK_MAX = 0.30      # relative luminance ceiling for chrome, sky and bare ground (GridAtlas #0b0e14 is 0.004)
DIM_MAX = 0.45       # ceiling for a pure white CARTO tile under the Light comparison dim


def _png(rgb):
    try:
        from PIL import Image
    except Exception:
        return b''
    b = io.BytesIO(); Image.new('RGB', (256, 256), rgb).save(b, 'PNG'); return b.getvalue()


WHITE_PNG, DARK_PNG = _png((255, 255, 255)), _png((38, 38, 40))   # CARTO dark_all land is about #262628


def src():
    return JS.read_text()


# ---------------------------------------------------------------- static
def test_module_shell():
    s = re.sub(r'/\*.*?\*/', '', src(), flags=re.S).lstrip()
    assert s.startswith('(function () {')
    assert s.index('if (!window.PILOT) return;') < s.index("P.module('view'")
    assert 'document.write' not in s and 'eval(' not in s and not re.search(r'\bimport\s+[\w{]', s)
    assert not re.search(r'window\.\w+\s*=', s), 'no globals'
    assert 'fetch' not in s and 'XMLHttpRequest' not in s and not re.search(r'P\.lidar|lidar[:/.]', s, re.I), 'fetches nothing, never LiDAR'


def test_js_parses():
    if not shutil.which('node'):
        pytest.skip('node not installed')
    for f in (JS, HERE / 'pilot-modes.js'):
        r = subprocess.run(['node', '--check', str(f)], capture_output=True, text=True)
        assert r.returncode == 0, (f.name, r.stderr)


def test_one_key_one_writer():
    s = src()
    assert "KEY = 'pilot.view'" in s and "OLD_KEY = 'p-highway'" in s and "DEFAULT = 'sat'" in s
    for f in HERE.glob('pilot-*.js'):
        if f.name == JS.name:
            continue
        t = re.sub(r'/\*.*?\*/', '', f.read_text(), flags=re.S)
        assert "'pilot.view'" not in t, f'{f.name} keeps its own copy of the view key'
        assert not re.search(r"localStorage\.setItem\(\s*'p-highway'", t), f'{f.name} writes the old Grid Highway key'


def test_views_styles_and_sources():
    s = src()
    assert "VIEWS = ['sat', 'highway', 'map', 'nav', 'slate'], STYLES = ['dark', 'light']" in s
    assert "LABEL = { sat: 'Satellite', highway: 'Grid Highway', map: 'Map', nav: 'Dark navigator', slate: 'Slate ground' }" in s
    assert "SUB = { sat: 'default', highway: 'dark wireframe', map: 'CARTO', nav: 'stylised grid, no imagery', slate: 'procedural, horizon haze' }" in s, 'the dark wireframe is named plainly'
    # TF1 (owner 00:51 and 00:53, 7 December 2026): the Dark navigator and the Slate ground draw no imagery; the words are TF20's
    assert "NO_IMAGERY = { nav: 1, slate: 1 }" in s and 'Dark navigator: stylised grid on procedural ground, no imagery; the offline default.' in s
    assert 'Slate ground: procedural surface with horizon haze, on the terrain model (not LiDAR).' in s
    assert "STYLE_MODE = { dark: 'map', light: 'light' }" in s, 'Map styles are CARTO only: no street style'
    modes = (HERE / 'pilot-modes.js').read_text()
    assert "url: 'https://basemaps.cartocdn.com/dark_all/{z}/{x}/{y}.png'" in modes, 'the URL GridAtlas uses (map-view.mjs)'
    assert "url: 'https://basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png'" in modes
    assert 'tile.openstreetmap.org' not in modes, 'OpenStreetMap standard tiles removed (addendum 8)'
    assert modes.count("credit: '© OpenStreetMap contributors · © CARTO'") == 2
    assert 'gridatlas@9d855697c18b00d1f5314476dc6e4814467992c8' in modes, 'repo@sha recorded'
    assert not re.search(r"bg: '#f", modes), 'bare ground beyond the tiles stays dark'
    css = (HERE / 'pilot-highway.css').read_text()
    assert 'gridatlas@9d855697c18b00d1f5314476dc6e4814467992c8' in css and '1d4be1b676666192183e772562f8cb7ee91e0c6e2ee8919f5f9d6d257f59a8b4' in css


def test_wording():
    s = src()
    help_ = re.search(r"var HELP = ((?:'[^']*'\s*\+?\s*)+);", s).group(1)
    assert 'Satellite (default)' in help_ and 'no imagery downloads' in help_ and 'CARTO' in help_ and 'never in flight' in help_
    vis = ' '.join(re.findall(r"'([^']*)'", re.sub(r'/\*.*?\*/', '', s, flags=re.S)))
    assert not re.search(r'(?<!Grid )\bHighway\b', vis), 'visible strings say "Grid Highway"'
    assert not re.search(r'\b(god|holy|divine|sacred|temple|heaven|prayer)\b', s, re.I)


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
    tmp = Path(tempfile.mkdtemp(prefix='pilot-view-'))
    vers = inj.copy_assets(tmp)
    inj.sync_pilot(tmp, vers)
    (tmp / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    (tmp / 'favicon.ico').write_bytes(b'')
    (tmp / 'theme' / 'play-index.json').write_text('{}')
    ga = tmp / 'ga'
    have_ga = (GA_REL / 'data' / 'grid_400kv.geojson').is_file()
    if have_ga:   # real GridAtlas files served locally, never copied into cosmic
        ga.mkdir()
        for f in ('grid_400kv.geojson', 'grid_275kv.geojson', 'grid_substations.geojson'):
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


def _ctx(browser, w=390, h=844, seed=None, white_tiles=False):
    ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=w < 900, is_mobile=w < 900)
    reqs = []
    ctx.on('request', lambda r: reqs.append(r.url))
    ctx.route(re.compile(r'^https?://(?!127\.0\.0\.1).*'), lambda r: r.abort())
    if white_tiles:   # CARTO answered locally (registered last, so these win): light_all as pure white tiles, the worst
        # case for the Light comparison; dark_all as a tile in CARTO dark's own ground colour
        hd = {'Content-Type': 'image/png', 'Access-Control-Allow-Origin': '*'}
        ctx.route(re.compile(r'^https://basemaps\.cartocdn\.com/light_all/.*'), lambda r: r.fulfill(status=200, body=WHITE_PNG, headers=hd))
        ctx.route(re.compile(r'^https://basemaps\.cartocdn\.com/dark_all/.*'), lambda r: r.fulfill(status=200, body=DARK_PNG, headers=hd))
    if seed:   # once per context (sessionStorage survives reloads): the profile as it was before
        js = ';'.join(f'localStorage.setItem({k!r},{v!r})' for k, v in seed.items())
        ctx.add_init_script("try{if(!sessionStorage.getItem('v-seeded')){sessionStorage.setItem('v-seeded','1');" + js + "}}catch(e){}")
    return ctx, reqs


_N = [0]


def _go(pg, served, query='', hash_=''):
    _N[0] += 1   # a new query each time: a hash-only change would not reload the page
    q = (('?ga=' + served['ga']) if served['ga'] else '?offline=1') + f'&n={_N[0]}'
    pg.goto(served['url'] + q + query + f'#at={ORIGIN[0]},{ORIGIN[1]},600' + hash_, wait_until='load')
    pg.wait_for_function('window.PILOT && PILOT.view && PILOT.view.status().started', timeout=15000)
    pg.wait_for_timeout(600)


def _page(ctx):
    pg = ctx.new_page(); errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'net::ERR' not in m.text and 'Failed to load resource' not in m.text else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    return pg, errs


def _vs(pg):
    return pg.evaluate('''() => { let d = null; PILOT.emit('dark:debug', {reply: x => d = x});
      return Object.assign(PILOT.view.status(), { hwy: PILOT.highway ? PILOT.highway.on() : null, ground: d && d.ground, darkOn: d && d.on,
        old: localStorage.getItem('p-highway'), credit: (document.getElementById('credit') || {}).textContent || '',
        hash: location.hash }); }''')


def _view_open(pg):
    if not pg.locator('[data-p-view-row]').is_visible():
        pg.locator('[data-p-cat="view"]').click()
    pg.locator('[data-p-view-row]').wait_for(state='visible', timeout=3000)


def _lum(img, box):
    """Median relative luminance (sRGB, WCAG) over a box of a PIL image."""
    x0, y0, x1, y1 = [int(round(v)) for v in box]
    px = list(img.crop((max(0, x0), max(0, y0), max(x0 + 1, x1), max(y0 + 1, y1))).convert('RGB').getdata())  # noqa (Pillow 13)

    def ch(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    ls = sorted(0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b) for r, g, b in px)
    return ls[len(ls) // 2]


@browser_only
def test_fresh_profile_satellite_one_control_and_choice_sticks(served, browser):
    SHOTS.mkdir(parents=True, exist_ok=True)
    ctx, _ = _ctx(browser)
    pg, errs = _page(ctx)
    _go(pg, served)
    st = _vs(pg)
    assert st['view'] == 'sat' and st['mode'] == 'sat' and st['imagery'] == 'full' and st['hwy'] is False, st
    assert st['stored'] is None, 'a fresh profile stores nothing until the person chooses'
    _view_open(pg)
    one = pg.evaluate("""() => { const vis = e => !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length);
      const secs = [...document.querySelectorAll('[data-p-sheet-cat="view"]')];
      const inView = sel => secs.flatMap(s => [...s.querySelectorAll(sel)]).filter(vis).length;
      return { groups: inView('[role="radiogroup"]'), radios: inView('[role="radio"]'), modeBtns: inView('[data-p-mode]'),
               old: document.querySelectorAll('[data-p-highway-toggle], .p-arrival-views').length,
               labels: [...document.querySelectorAll('[data-p-view-row] [data-p-view]')].map(b => b.textContent.trim()),
               checked: [...document.querySelectorAll('[data-p-view][aria-checked="true"]')].map(b => b.dataset.pView) }; }""")
    assert one == {'groups': 1, 'radios': 5, 'modeBtns': 0, 'old': 0,
                   'labels': ['Satellitedefault', 'Grid Highwaydark wireframe', 'MapCARTO', 'Dark navigatorstylised grid, no imagery',
                              'Slate groundprocedural, horizon haze'], 'checked': ['sat']}, one
    for b in pg.locator('[data-p-view]').all():
        assert b.bounding_box()['height'] >= 44
    assert pg.evaluate('document.documentElement.scrollWidth <= innerWidth')
    pg.screenshot(path=str(SHOTS / 'view-sheet-390x844.png'))
    # the dark wireframe Grid Highway: one tap
    pg.locator('[data-p-view="highway"]').click(); pg.wait_for_timeout(300)
    st = _vs(pg)
    assert st['view'] == 'highway' and st['mode'] == 'grid' and st['ground'] == 'wire' and st['darkOn'] and st['hwy'] is True, st
    assert st['imagery'] == 'off' and st['stored'] == 'highway' and 'view=highway' in st['hash'], st
    pg.reload(wait_until='load')
    pg.wait_for_function('window.PILOT && PILOT.view && PILOT.view.status().started', timeout=15000); pg.wait_for_timeout(600)
    assert _vs(pg)['view'] == 'highway'
    assert not errs, errs
    ctx.close()


@browser_only
def test_non_persistent_set_key_y_and_mode_from_elsewhere(served, browser):
    ctx, _ = _ctx(browser, seed={'pilot.view': 'highway'})
    pg, errs = _page(ctx)
    _go(pg, served)
    assert _vs(pg)['view'] == 'highway'
    pg.evaluate("() => { window.__ev = []; PILOT.on('view:compose', d => window.__ev.push(['compose', d.imagery])); PILOT.on('view:change', d => window.__ev.push(['change', d.view, d.persist])); }")
    pg.evaluate("PILOT.view.set('sat', {persist: false})")
    st = _vs(pg)
    assert st['view'] == 'sat' and st['mode'] == 'sat' and st['hwy'] is False and st['stored'] == 'highway', st
    assert 'view=' not in st['hash']
    ev = pg.evaluate('window.__ev')
    assert ['change', 'sat', False] in ev and ['compose', 'full'] in ev, ev
    pg.evaluate("PILOT.view.set('highway', {persist: false})")
    pg.keyboard.press('Escape'); pg.wait_for_timeout(200)
    pg.locator('#pv').focus() if pg.locator('#pv').count() else None
    seen = []
    for _ in range(3):
        pg.keyboard.press('y'); pg.wait_for_timeout(150); seen.append(_vs(pg)['view'])
    assert seen == ['map', 'nav', 'slate'], seen   # TF1: Y now also reaches the Dark navigator and the Slate ground
    pg.evaluate("PILOT.setMode('light')"); pg.wait_for_timeout(150)   # key M of pilot-modes.js
    st = _vs(pg)
    assert st['view'] == 'map' and st['style'] == 'light' and st['stored'] == 'map;map=light', st
    assert not errs, errs
    ctx.close()


@browser_only
def test_map_styles_credits_url_and_no_light_restore(served, browser):
    ctx, reqs = _ctx(browser, white_tiles=True)   # tiles answer, so the credit line names the source in use
    pg, errs = _page(ctx)
    _go(pg, served)
    _view_open(pg)
    assert not pg.locator('[data-p-view-styles]').is_visible(), 'Map styles show under Map only'
    pg.locator('[data-p-view="map"]').click(); pg.wait_for_timeout(300)
    st = _vs(pg)
    assert st['view'] == 'map' and st['style'] == 'dark' and st['mode'] == 'map' and st['imagery'] == 'full', st
    assert st['stored'] == 'map' and 'view=map' in st['hash'] and '&map=' not in st['hash'] and '#map=' not in st['hash'], st
    assert '© CARTO' in st['credit'] and 'OpenStreetMap' in st['credit'], st['credit']
    one = pg.evaluate("""() => [...document.querySelectorAll('[data-p-view-styles] [role=radio]')].map(b => [b.textContent.trim(), b.getAttribute('aria-checked')])""")
    assert one == [['Dark', 'true'], ['Light', 'false']], one
    for b in pg.locator('[data-p-view-style]').all():
        assert b.bounding_box()['height'] >= 44
    pg.wait_for_timeout(800)
    assert any('basemaps.cartocdn.com/dark_all/' in u for u in reqs), 'CARTO dark tiles asked for'
    assert not any('tile.openstreetmap.org' in u for u in reqs), 'no OpenStreetMap standard tiles'
    pg.locator('[data-p-view-style="light"]').click(); pg.wait_for_timeout(800)
    st = _vs(pg)
    assert st['view'] == 'map' and st['style'] == 'light' and st['mode'] == 'light' and st['stored'] == 'map;map=light', st
    assert 'map=light' in st['hash'] and '© CARTO' in st['credit'], st
    assert any('basemaps.cartocdn.com/light_all/' in u for u in reqs), 'CARTO light tiles asked for'
    # the app never opens on a remembered light style (addendum 7 rule 3): a plain start opens Satellite
    _go(pg, served)
    st = _vs(pg)
    assert st['view'] == 'sat' and st['mode'] == 'sat', st
    # ... unless the link says so
    _go(pg, served, hash_='&view=map&map=light')
    st = _vs(pg)
    assert st['view'] == 'map' and st['style'] == 'light' and st['mode'] == 'light', st
    assert not errs, errs
    ctx.close()


@browser_only
def test_migration_and_url_rules(served, browser):
    for seed in ({'p-highway': '0', 'pilot.mode': 'street'}, {'pilot.view': 'street'}, {'pilot.view': 'map;map=street'}):
        ctx, _ = _ctx(browser, seed=seed)
        pg, errs = _page(ctx)
        _go(pg, served)
        st = _vs(pg)
        assert st['view'] == 'sat' and st['mode'] == 'sat' and st['stored'] == 'sat' and st['old'] is None, (seed, st)
        assert not errs, errs
        ctx.close()
    for old in ('highway:dark', 'wire'):   # older Dark values: the dark wireframe Grid Highway
        ctx, _ = _ctx(browser, seed={'pilot.view': old})
        pg, errs = _page(ctx)
        _go(pg, served)
        assert _vs(pg)['view'] == 'highway' and _vs(pg)['stored'] == 'highway', old
        ctx.close()
    ctx, _ = _ctx(browser, seed={'pilot.view': 'map'})
    pg, errs2 = _page(ctx)
    _go(pg, served, hash_='&view=highway')
    assert _vs(pg)['view'] == 'highway', '#view=highway opens the Grid Highway'
    _go(pg, served, query='&hwy=0')
    st = _vs(pg)
    assert st['view'] == 'sat' and 'hwy=' not in pg.evaluate('location.search + location.hash'), st
    _go(pg, served, hash_='&mode=street')
    st = _vs(pg)
    assert st['view'] == 'sat' and 'mode=' not in st['hash'], st
    _go(pg, served, query='&mode=highway')
    assert _vs(pg)['view'] == 'highway' and 'mode=highway' not in pg.evaluate('location.search')
    assert _vs(pg)['stored'] == 'map', 'a link never overwrites the remembered choice'
    _go(pg, served)
    assert _vs(pg)['view'] == 'map' and _vs(pg)['mode'] == 'map', 'CARTO dark is remembered and restored'
    assert not errs and not errs2, errs + errs2
    ctx.close()


@browser_only
@pytest.mark.skipif(not WHITE_PNG, reason='Pillow unavailable')
@pytest.mark.parametrize('w,h', [(390, 844), (1366, 768)])
def test_always_dark_in_every_view_and_style(served, browser, w, h):
    """Owner addendum 7: chrome, sky and the ground beyond the tiles are dark in every view; light tiles are dimmed."""
    from PIL import Image
    SHOTS.mkdir(parents=True, exist_ok=True)
    ctx, _ = _ctx(browser, w, h, white_tiles=True)
    pg, errs = _page(ctx)
    _go(pg, served)
    pg.wait_for_function('!PILOT.debug().flight', timeout=15000)
    # a fixed pose with a wide sky band: 900 m up, looking 0.2 rad down; the camera holds still
    pg.evaluate("() => PILOT.flyTo(51.5072, -0.1276, {alt: 900, dist: 4000, hdg: 0, pitch: -0.2, instant: true, source: 'test'})")
    pg.wait_for_timeout(300)
    out = {}
    for v, style in (('sat', None), ('highway', None), ('map', 'dark'), ('map', 'light')):
        pg.evaluate(f"PILOT.view.set('{v}', {{persist: false{', style: ' + repr(style) if style else ''}}})")
        pg.wait_for_timeout(1500)   # tiles in, fade over
        geo = pg.evaluate("""() => { const r = e => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]; };
          const strip = document.querySelector('.hud-strip'), cats = [...document.querySelectorAll('[data-p-cat]')].filter(e => e.offsetParent);
          const c = PILOT.camLL(), H = innerHeight, W = innerWidth;
          const F = Math.max(W, H) * 0.62 * (PILOT.debug().hiK || 1);
          const hy = H / 2 + Math.tan(c.pitch) * F;
          let row = null; if (cats.length) { const a = cats.map(r); row = [Math.min(...a.map(x => x[0])), Math.min(...a.map(x => x[1])), Math.max(...a.map(x => x[2])), Math.max(...a.map(x => x[3]))]; }
          return { strip: strip ? r(strip) : null, row: row, hy: hy, W: W, H: H }; }""")
        img = Image.open(io.BytesIO(pg.screenshot())).convert('RGB')
        sx = img.width / geo['W']   # device pixels per CSS pixel
        S_ = lambda b: [x * sx for x in b]
        W, hy = geo['W'], geo['hy']
        top = geo['strip'][3] if geo['strip'] else 60
        assert hy - top > 30, ('no sky band to sample', geo)
        name = v + ('-' + style if style else '')
        res = {'hud': _lum(img, S_(geo['strip'])) if geo['strip'] else None,
               'row': _lum(img, S_(geo['row'])) if geo['row'] else None,
               'sky': _lum(img, S_([W * 0.3, top + 8, W * 0.7, hy - 12])),
               'bare': _lum(img, S_([W * 0.05, hy + 3, W * 0.25, hy + 14]))}   # far ground at the horizon: beyond any tile
        if v == 'map' and style == 'light':
            res['tiles'] = _lum(img, S_([W * 0.4, geo['H'] * 0.62, W * 0.6, geo['H'] * 0.7]))
        out[name] = res
        img.save(SHOTS / f'always-dark-{name}-{w}x{h}.png')
    bad = {n: {k: round(x, 3) for k, x in r.items() if x is not None and x > (DIM_MAX if k == 'tiles' else DARK_MAX)} for n, r in out.items()}
    bad = {n: r for n, r in bad.items() if r}
    assert not bad, (bad, out)
    assert all(r['hud'] is not None and r['row'] is not None for r in out.values()), out
    assert out['map-light']['tiles'] > 0.05, ('white test tiles not drawn: the dim check would prove nothing', out)
    assert not errs, errs
    ctx.close()


@browser_only
def test_no_lidar_in_flight(served, browser):
    ctx, reqs = _ctx(browser)
    pg, errs = _page(ctx)
    _go(pg, served)
    pg.wait_for_function('!PILOT.debug().flight', timeout=15000)
    pg.wait_for_timeout(4000)   # the opening arrival's own LiDAR coverage check (2 s settle) belongs to that arrival, not to flight
    n0 = len(reqs)
    pg.evaluate("() => { PILOT.flyTo(55.95, -3.19, {alt: 900, source: 'test'}).catch(() => {}); }")   # London to Edinburgh: a long arc
    flying = 0
    for _ in range(40):   # 10 s, sampled every 250 ms
        pg.wait_for_timeout(250)
        flying += 1 if pg.evaluate('!!PILOT.debug().flight') else 0
    assert flying >= 32, f'in flight for {flying / 4} s of the 10 s window'
    lidar = [u for u in reqs[n0:] if '/lidar/' in u or 'lidar' in u.rsplit('/', 1)[-1].lower()]
    assert lidar == [], lidar
    assert not errs, errs
    ctx.close()
