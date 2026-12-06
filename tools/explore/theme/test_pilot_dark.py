"""Tests for the DARK GRID Pilot module (theme/pilot-dark.js + pilot-dark.css; DARK GRID 1 / UMBRA-63).

Static: contract shell, CSS prefix, GridAtlas band colours and dock-pill style pinned, the vendored site-world
wireframe grid() byte-identical to its source when that checkout is present, no animation in the module.
Node: the vendored grid() runs and drapes on a height function.
Browser (Playwright, skipped without Chromium): builds pilot/ as inject.py publishes it into a temp site, serves
GridAtlas grid GeoJSON from a local checkout through the grid module's ?ga= override (localhost only; every other
host is blocked), toggles DARK by button, hash and key, checks the readout, radius, wire ground, frame budget,
reduced motion, no sideways scroll at 390 px and 44 px tap targets. Screenshots: $DARK_SHOTS (default /tmp/vk/dark).
Run: python3 -m pytest -q tools/explore/theme/test_pilot_dark.py
"""
from __future__ import annotations

import functools, hashlib, http.server, importlib.util, json, os, re, shutil, socketserver, subprocess, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
JS = HERE / 'pilot-dark.js'
CSS = HERE / 'pilot-dark.css'
SHOTS = Path(os.environ.get('DARK_SHOTS', '/tmp/vk/dark'))
GA = Path(os.environ.get('GRIDATLAS_DIR', '/home/claude/gridatlas'))
GA_REL = GA / 'atlas/releases/202608300453-atlas-v9'
SITE_WORLD = Path(os.environ.get('GEOS_DIR', '/home/claude/src/graphics-engines-open-source')) / \
    'web/versions/202609262227-site-world/world/layers/ground-grid.mjs'
ORIGIN = (51.5072, -0.1276)   # central London: dense 400/275/132 kV and many substations


def js():
    return JS.read_text()


# ---------------------------------------------------------------- static
def test_module_shell():
    s = re.sub(r'/\*.*?\*/', '', js(), flags=re.S).lstrip()
    assert s.startswith('(function () {')
    assert s.index('if (!window.PILOT) return;') < s.index("P.module('dark'")
    assert 'document.write' not in s and 'eval(' not in s and not re.search(r'\bimport\s+[\w{]', s)
    assert not re.search(r'window\.\w+\s*=', s), 'no globals'


def test_no_animation_in_module():
    s = js()
    assert 'requestAnimationFrame' not in s and 'setInterval' not in s
    assert not re.search(r'Math\.sin\([^)]*now', s), 'nothing driven by time'


def test_css_prefixed_and_touch_targets():
    css = re.sub(r'/\*.*?\*/', '', CSS.read_text(), flags=re.S)
    for sel in re.findall(r'([^{}@;]+)\{', css):
        for tok in re.findall(r'[.#]([a-zA-Z][\w-]*)', sel):
            assert tok.startswith('p-dark-'), tok
    assert 'min-height: 44px' in css and 'min-width: 44px' in css


def test_dock_pill_style_matches_gridatlas():
    css = CSS.read_text()
    for frag in ('font: 600 11px/1 system-ui', 'background: #081820ed', 'color: #e4f7f7', 'border: 1px solid #367078',
                 'border-radius: 6px', 'height: 44px'):
        assert frag in css, frag
    assert '&nbsp;•' in js(), 'active dot as GridAtlas "SATNAV •"'
    dock = GA / 'atlas/modules/g204-compact-dock.js'
    if dock.is_file():
        d = dock.read_text()
        for frag in ('background:#081820ed', 'color:#e4f7f7', 'border:1px solid #367078', 'border-radius:6px',
                     'font:600 11px/1 system-ui,sans-serif', "SATNAV •"):
            assert frag in d, frag


def test_band_colours_pinned_to_gridatlas():
    s = js()
    want = {'400': ('#0054ff', '2.5'), '275': ('#ff0000', '2.0'), '220': ('#ff9900', '1.8'), '132': ('#00cc00', '1.5'), '66': ('#b200ff', '1.2')}
    for k, (c, w) in want.items():
        assert re.search(rf"'{k}': \{{ col: '{c}', w: {w} \}}", s), k
    idx = GA_REL / 'index.html'
    if idx.is_file():
        h = idx.read_text()
        for k, (c, w) in want.items():
            assert re.search(rf'id: "{k}",\s+label: "{k}kV",\s+color: "{c}", type: "line", width: {w}', h), k


def test_vendored_wireframe_is_verbatim():
    s = js()
    block = s.split('// >>> site-world ground-grid begin\n', 1)[1].split('  // <<< site-world ground-grid end', 1)[0]
    if not SITE_WORLD.is_file():
        pytest.skip('graphics-engines-open-source checkout not present')
    assert hashlib.sha256(SITE_WORLD.read_bytes()).hexdigest() == 'eff6bebb995cd463b493bef05e458ab70b34ae511c4b398b21e89fde51201b22'
    src = SITE_WORLD.read_text().split('\n')
    want = '\n'.join([src[19][len('export '):]] + [src[57][len('export '):]] + src[58:94] + [src[143]]) + '\n'
    assert block == want


def test_vendored_grid_runs_in_node():
    if not shutil.which('node'):
        pytest.skip('node not installed')
    s = js()
    block = s.split('// >>> site-world ground-grid begin\n', 1)[1].split('  // <<< site-world ground-grid end', 1)[0]
    prog = block + r'''
const p = grid(0, 0, { spacing: 100, radius: 500 }, (x, y) => x * 0.01 + 5, { origin: [0, 0, 0] });
const n = 5, segs = (2 * n + 1) * (2 * n) * 2;
if (p.length !== segs * 6) throw Error('count ' + p.length);
for (let i = 0; i < p.length; i += 3) if (Math.abs(p[i + 2] - (p[i] * 0.01 + 5)) > 1e-4) throw Error('drape');
console.log('ok', segs);
'''
    r = subprocess.run(['node', '-e', prog], capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.startswith('ok'), r.stderr


def test_js_parses():
    if not shutil.which('node'):
        pytest.skip('node not installed')
    r = subprocess.run(['node', '--check', str(JS)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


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
    tmp = Path(tempfile.mkdtemp(prefix='pilot-dark-'))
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
    handler = functools.partial(Quiet, directory=str(tmp))
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), handler)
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


def _open(browser, served, w, h, hash_='', reduced=False, grid_on=True):
    ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=w < 900, is_mobile=w < 900,
                              reduced_motion='reduce' if reduced else 'no-preference')
    ctx.route(re.compile(r'^https?://(?!127\.0\.0\.1).*'), lambda r: r.abort())
    if grid_on:
        ctx.add_init_script("try{localStorage.setItem('p-grid-on',JSON.stringify({'400':true,'275':true,'132':true,'66':true,subs:true}))}catch(e){}")
    pg = ctx.new_page(); errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'net::ERR' not in m.text and 'Failed to load resource' not in m.text else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    q = ('?ga=' + served['ga']) if served['ga'] else '?offline=1'
    pg.goto(served['url'] + q + f'#at={ORIGIN[0]},{ORIGIN[1]},600' + hash_, wait_until='load')
    pg.wait_for_function('window.PILOT && PILOT.modules().some(m => m.name === "dark")', timeout=10000)
    pg.wait_for_timeout(1500)
    return ctx, pg, errs


def _dbg(pg):
    return pg.evaluate("new Promise(r => PILOT.emit('dark:debug', {reply: r}))")


def _wait_lines(pg, ms=20000):
    if not pg.evaluate("location.search.indexOf('ga=') >= 0"):
        return
    pg.wait_for_function("new Promise(r => PILOT.emit('dark:debug', {reply: d => r(d.lines.length >= 2)}))", timeout=ms)


def _overflow_and_small(pg):
    return pg.evaluate('''() => {
      const small = [...document.querySelectorAll('.p-dark-row button')].filter(b => { const r = b.getBoundingClientRect(); return r.width && (r.width < 44 || r.height < 44); }).map(b => b.textContent);
      return { sx: document.documentElement.scrollWidth > innerWidth, small };
    }''')


def _open_view(pg):
    """Open the command layer that holds the View group: a v2 VIEW category button ([data-p-cat]), else PILOT.sheet."""
    pg.evaluate('''() => { const c = document.querySelector('[data-p-cat="view" i]');
      if (c) c.click(); else if (window.PILOT && PILOT.sheet && PILOT.sheet.open) PILOT.sheet.open(); }''')
    pg.locator('.p-dark-btn').wait_for(state='visible', timeout=3000)


@browser_only
@pytest.mark.parametrize('w,h', [(390, 844), (1366, 768)])
def test_toggle_by_button_hash_readout_and_shots(served, browser, w, h):
    SHOTS.mkdir(parents=True, exist_ok=True)
    ctx, pg, errs = _open(browser, served, w, h)
    pg.screenshot(path=str(SHOTS / f'dark-off-{w}x{h}.png'))
    btn = pg.locator('.p-dark-btn')
    assert btn.count() == 1
    if not btn.is_visible():   # DARK lives in the command layer's View group (UI2), not as a HUD pill: open it first
        _open_view(pg)
    assert btn.is_visible() and btn.inner_text().strip() == 'DARK'
    btn.click()
    assert btn.get_attribute('aria-pressed') == 'true' and '•' in btn.inner_text()
    assert 'dark=2' in pg.evaluate('location.hash')
    assert pg.evaluate("document.documentElement.classList.contains('p-dark-on')")
    _wait_lines(pg)
    pg.wait_for_timeout(1800)
    if served['ga']:
        # The readout shows nothing until the UKPN secondaries have answered as well, and since the phone budget's gate
        # (26c31b6) that answer waits until the opening flight to #at has landed plus 600 ms. Measured 2.1 s after the
        # click, so a fixed 1.8 s read too early. Wait for the readout itself; the 5 km assertion below is unchanged.
        pg.wait_for_function("new Promise(r => PILOT.emit('dark:debug', {reply: d => r(!!d.near)}))", timeout=15000)
    d = _dbg(pg)
    assert d['on'] and d['km'] == 2 and d['R'] >= 2000
    st = pg.locator('.p-dark-status').inner_text()
    assert 'DARK GRID' in st and 'Focus 2 km' in st and 'Nearest grid:' in st
    if served['ga']:
        assert d['near'] and d['near']['d'] < 5000, d['near']   # central London has grid assets within 5 km
        assert d['halos']['subs'] > 0
    o = _overflow_and_small(pg)
    assert not o['sx'] and not o['small'], o
    pg.screenshot(path=str(SHOTS / f'dark-on-{w}x{h}.png'))
    # overhead: the focus vignette reads best looking down
    pg.evaluate(f"PILOT.flyTo({ORIGIN[0]}, {ORIGIN[1]}, {{alt: 3200, dist: 0, pitch: -1.2, instant: true, beacon: false}}).catch(() => 0)")
    pg.wait_for_timeout(1500)
    pg.screenshot(path=str(SHOTS / f'dark-overhead-{w}x{h}.png'))
    pg.locator('.p-dark-chip[data-p-dark-km="5"]').click()
    assert 'dark=5' in pg.evaluate('location.hash') and _dbg(pg)['km'] == 5
    pg.locator('.p-dark-chip[data-p-dark="wire"]').click()
    pg.wait_for_timeout(900)
    assert 'darkg=wire' in pg.evaluate('location.hash') and _dbg(pg)['ground'] == 'wire'
    pg.screenshot(path=str(SHOTS / f'dark-wire-5km-{w}x{h}.png'))
    btn.click()
    assert btn.get_attribute('aria-pressed') == 'false' and 'dark=' not in pg.evaluate('location.hash')
    assert pg.locator('.p-dark-status').count() == 0 or not pg.locator('.p-dark-status').is_visible()
    assert not errs, errs
    ctx.close()


@browser_only
def test_hash_starts_dark_and_key_toggles(served, browser):
    ctx, pg, errs = _open(browser, served, 390, 844, hash_='&dark=10&darkg=wire')
    d = _dbg(pg)
    assert d['on'] and d['km'] == 10 and d['ground'] == 'wire'
    pg.keyboard.press('k')
    assert not _dbg(pg)['on']
    pg.keyboard.press('K')
    assert _dbg(pg)['on']
    assert not errs, errs
    ctx.close()


@browser_only
def test_fast_mode_widens_focus_and_events(served, browser):
    ctx, pg, errs = _open(browser, served, 390, 844, hash_='&dark=1')
    pg.evaluate("() => { window.__ds = []; PILOT.on('dark:state', s => __ds.push(s)); window.__df = 0; PILOT.on('dark:focus', f => { window.__df++; window.__lf = f; }); }")
    pg.evaluate('PILOT.setFast(3); PILOT.setSpeed(2500)')
    pg.wait_for_timeout(2500)
    d = _dbg(pg)
    assert d['R'] > 5000, d['R']     # 1 km chosen, widened with speed/height
    assert 'auto' in pg.locator('.p-dark-status').inner_text()
    ev = pg.evaluate('({n: __ds.length, last: __ds[__ds.length-1], df: __df, lf: window.__lf && Object.keys(window.__lf)})')
    assert ev['n'] >= 1 and ev['last']['on'] and ev['last']['bands']['400']['col'] == '#0054ff' and ev['last']['glowByDark']
    assert ev['df'] >= 1 and set(ev['lf']) >= {'lat', 'lon', 'radiusM', 'lines', 'subs'}
    q = pg.evaluate("new Promise(r => PILOT.emit('dark:query', {reply: (f, s) => r([!!f, s.on])}))")
    assert q == [True, True]
    pg.evaluate('PILOT.setFast(0)')
    assert not errs, errs
    ctx.close()


@browser_only
def test_reduced_motion_and_frame_budget(served, browser):
    ctx, pg, errs = _open(browser, served, 390, 844, hash_='&dark=2', reduced=True)
    _wait_lines(pg)
    pg.wait_for_timeout(2500)
    d = _dbg(pg)
    ms = d['ms']
    # headless software rendering is slower than a phone GPU; generous ceiling per DARK layer
    assert ms['grid'] < 12 and ms['mask'] < 6 and ms['ground'] < 8, ms
    st = pg.evaluate("new Promise(r => PILOT.emit('dark:query', {reply: (f, s) => r(s)}))")
    assert st['reduced'] is True
    a = pg.screenshot(); pg.wait_for_timeout(400); b = pg.screenshot()
    pg.screenshot(path=str(SHOTS / 'dark-reduced-390x844.png'))
    assert not errs, errs
    ctx.close()
