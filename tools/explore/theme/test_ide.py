"""Tests for the Explore Code IDE layer and Pilot page (HOTBAR-36).

Static tests always run. Browser tests run when Playwright and a Chromium build are available and the
published site copy exists (EXPLORE_SITE, default /tmp/site8/explore-code); otherwise they are skipped.
Run: python3 -m pytest -q tools/explore/theme/test_ide.py
"""
from __future__ import annotations

import functools, http.server, json, os, re, shutil, socketserver, subprocess, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
IDE_JS, IDE_CSS = HERE / 'ide.js', HERE / 'ide.css'
PILOT_JS, PILOT_HTML, PILOT_CSS = HERE / 'pilot.js', HERE / 'pilot.html', HERE / 'pilot.css'
PLACES = HERE / 'pilot-places.json'
SITE = Path(os.environ.get('EXPLORE_SITE', '/tmp/site8/explore-code'))
HOSTS_MD = Path(os.environ.get('PILOT_HOSTS', '/tmp/vk/bonusB/pilot/HOSTS.md'))
SRC = Path('/home/claude/src')
KEY_RE = re.compile(r'^(\S+)@([0-9a-f]{40}) (.+):(\d+)-(\d+) ([0-9a-f]{40}|-)$')


# ---------------------------------------------------------------- static: IDE layer
def test_ide_files_exist_and_parse():
    assert IDE_JS.exists() and IDE_CSS.exists()
    if shutil.which('node'):
        r = subprocess.run(['node', '-e', 'new Function(require("fs").readFileSync(process.argv[1],"utf8"))', str(IDE_JS)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr


def test_ide_has_no_external_hosts_or_cdn():
    for p in (IDE_JS, IDE_CSS):
        s = p.read_text()
        assert not re.search(r'https?://', s), f'{p.name} must not reference any host'
        assert '@import' not in s


def test_ide_never_rewrites_page_text():
    s = IDE_JS.read_text()
    assert 'innerHTML' not in s and 'outerHTML' not in s and 'document.write' not in s and 'insertAdjacentHTML' not in s
    # textContent is only assigned on elements the layer created (facts, top bar, toast, lists, gutter)
    for m in re.finditer(r'(\w+)\.textContent\s*=', s):
        assert m.group(1) in {'n', 'facts', 'top', 'gut', 'box', 'ul', 'toastEl', 'mapPanel', 'btn', 'tape'}, m.group(0)


def test_ide_css_is_scoped_to_body_ide():
    css = re.sub(r'/\*.*?\*/', '', IDE_CSS.read_text(), flags=re.S)
    css = re.sub(r'@keyframes[^{]+\{(?:[^{}]*\{[^{}]*\})*\s*\}', '', css)
    for sel in re.findall(r'([^{}@;]+)\{', css):
        sel = sel.strip()
        if not sel or sel.startswith(('from', 'to', '0%', 'media')) or re.match(r'^\d', sel):
            continue
        for part in sel.split(','):
            assert part.strip().startswith('body.ide'), f'unscoped selector: {part.strip()}'


def test_ide_palette_and_motion():
    css = IDE_CSS.read_text().lower()
    for c in ('#000', '#0b0e14', '#2f343d', '#fff', '#a6adbb', '#66ccff', '#00ffff'):
        assert c in css
    assert 'prefers-reduced-motion' in css
    assert 'prefers-reduced-motion' in IDE_JS.read_text()


def test_ide_keys_and_features_present():
    s = IDE_JS.read_text()
    for k in ("case 'j'", "case 'k'", "case ']'", "case '['", "case 'u'", "case 'U'", "case '/'", "case 'v'", "case '?'"):
        assert k in s, k
    assert "e.key === 'k' || e.key === 'K'" in s  # Ctrl/Cmd+K palette
    for word in ('Copy key', 'Copy lines', 'Show in map', "'../visual/'", '#file=', 'history.pushState', 'ec-ide:', 'pl:hud-ready', 'data-pl-slot=modes'):
        assert word in s, word
    for m in ('read', 'map', 'pilot', 'clarity'):
        assert f"'{m}'" in s


def test_phone_bar_targets_44px():
    css = IDE_CSS.read_text()
    assert re.search(r'\.ide-bb \{[^}]*min-height: 44px', css)


# ---------------------------------------------------------------- static: Pilot
def test_pilot_page_local_only_except_listed_hosts():
    html = PILOT_HTML.read_text()
    assert not re.search(r'<(script|link)[^>]+(src|href)="https?://', html), 'no external scripts/styles'
    hosts = set(re.findall(r'https://([a-z0-9.-]+)/', PILOT_JS.read_text()))
    # imagery + terrain, plus GridAtlas published data (PILOT.data.GA, Pilot-200 CONTRACT.md section 9)
    assert {'server.arcgisonline.com', 's3.amazonaws.com'} <= hosts <= {'server.arcgisonline.com', 's3.amazonaws.com', 'ventusltd.github.io', 'gridatlas.globalgrid2050.com', 'raw.githubusercontent.com'}
    if HOSTS_MD.exists():
        md = HOSTS_MD.read_text()
        for h in hosts & {'server.arcgisonline.com', 's3.amazonaws.com'}:   # newer hosts: test_pilot_static.ALLOWED_HOSTS
            assert h in md, f'{h} missing from HOSTS.md'
    js = PILOT_JS.read_text()
    assert 'Esri, Maxar, Earthstar Geographics' in js and 'OpenStreetMap' in js and 'offline' in js


def test_pilot_provenance_header():
    js = PILOT_JS.read_text()
    assert 'globalgrid2050@9a12d0e24526a90dc1c75ac7d372c95e58d0c8ad energy-transition-simulator/202610290235/mod/pylons-real.js' in js.replace('\n     ', ' ')
    assert 'solar-design-studio/202609271853-site-world/world/arrival.mjs' in js


def test_scan_text_rules():
    import importlib.util
    spec = importlib.util.spec_from_file_location('pilot', HERE / 'pilot.py'); mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    got = list(mod.scan_text("const s = { name: 'West Burton', lat: 53.3616, lon: -0.8092 };\nfoo(1.234, 2.345)\nconst p = [-1.2589, 51.7528];"))
    assert (53.3616, -0.8092, 1, 'West Burton') in got
    assert (51.7528, -1.2589, 3, None) in got
    assert all(r[2] != 2 for r in got), 'pairs outside GB/IE bounds are not places'


@pytest.mark.skipif(not PLACES.exists(), reason='pilot-places.json not built')
def test_places_are_real_coordinates_with_keys():
    d = json.loads(PLACES.read_text())
    assert d['schema'] == 'explore-pilot-places-v1' and d['places']
    for p in d['places']:
        assert 49.8 <= p['lat'] <= 60.95 and -10.7 <= p['lon'] <= 1.9
        assert p['files'], p['name']
        for f in p['files']:
            m = KEY_RE.match(f['key']); assert m, f['key']
            assert int(m.group(4)) == f['line'] and f['url'].startswith('s/')
    # spot-check: the coordinate is written on the keyed line in the clone at that commit
    checked = 0
    for p in d['places'][:15]:
        f = p['files'][0]; m = KEY_RE.match(f['key'])
        clone = SRC / m.group(1)
        if not clone.is_dir():
            continue
        text = subprocess.run(['git', '-C', str(clone), 'show', f'{m.group(2)}:{m.group(3)}'], capture_output=True, text=True, errors='replace').stdout
        line = text.split('\n')[f['line'] - 1]
        nums = [float(x) for x in re.findall(r'-?\d{1,3}\.\d{3,}', line)]
        assert any(abs(n - p['lat']) < 0.002 for n in nums) and any(abs(n - p['lon']) < 0.002 for n in nums), (p['name'], line[:200])
        checked += 1
    assert checked or not SRC.exists()


# ---------------------------------------------------------------- browser
def _chromium():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return None
    for c in ('/opt/pw-browsers/chromium-1243/chrome-linux64/chrome',):
        if Path(c).exists():
            return c
    return ''


CH = _chromium()
needs_browser = pytest.mark.skipif(CH is None or not (SITE / 's' / '0001.html').exists(), reason='Playwright or site copy unavailable')


@pytest.fixture(scope='module')
def served():
    tmp = Path(tempfile.mkdtemp(prefix='ide-test-'))
    (tmp / 's').mkdir(); (tmp / 'raw' / 's').mkdir(parents=True); (tmp / 'theme').mkdir()
    shutil.copy(SITE / 'explore.css', tmp / 'explore.css'); shutil.copy(SITE / 'index.html', tmp / 'index.html')
    (tmp / 'favicon.ico').write_bytes(b'')
    for n in ('0001', '0500'):
        h = (SITE / 's' / f'{n}.html').read_text()
        (tmp / 'raw' / 's' / f'{n}.html').write_text(h.replace('href="../', 'href="../../'))
        (tmp / 's' / f'{n}.html').write_text(h.replace('</head>', '<link rel="stylesheet" href="../theme/ide.css"><script defer src="../theme/ide.js"></script></head>', 1))
    for f in ('ide.css', 'ide.js'):
        shutil.copy(HERE / f, tmp / 'theme' / f)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp))
    handler.log_message = lambda *a, **k: None
    srv = socketserver.TCPServer(('127.0.0.1', 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{srv.server_address[1]}'
    srv.shutdown(); shutil.rmtree(tmp, ignore_errors=True)


@needs_browser
def test_browser_layout_keys_and_js_off(served):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(**({'executable_path': CH} if CH else {}))
        for w, h in ((390, 844), (820, 1180), (1366, 768), (1920, 1080)):
            ctx = b.new_context(viewport={'width': w, 'height': h}, has_touch=w < 900)
            pg = ctx.new_page(); errs = []
            pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
            pg.on('pageerror', lambda e: errs.append(str(e)))
            pg.goto(served + '/s/0001.html', wait_until='networkidle')
            assert pg.evaluate('document.body.classList.contains("ide")')
            sw, iw = pg.evaluate('[document.documentElement.scrollWidth, innerWidth]')
            assert sw <= iw, f'horizontal scroll at {w}: {sw} > {iw}'
            if w < 1200:
                hs = pg.evaluate('[...document.querySelectorAll("#ide-bar .ide-bb")].map(e => e.getBoundingClientRect().height)')
                assert hs and min(hs) >= 44
            else:
                assert pg.locator('#ide-rail').is_visible() and pg.locator('#ide-facts').is_visible()
            assert not errs, errs
            ctx.close()
        ctx = b.new_context(viewport={'width': 1920, 'height': 1080}); pg = ctx.new_page()
        pg.goto(served + '/s/0001.html', wait_until='networkidle')
        pg.keyboard.press('j'); assert pg.evaluate('window.__exploreIDE.cur()') == 1 and pg.evaluate('location.hash') == '#f2'
        pg.keyboard.press('k'); assert pg.evaluate('window.__exploreIDE.cur()') == 0
        pg.go_back(); pg.wait_for_timeout(200); assert pg.evaluate('location.hash') == '#f2'
        pg.keyboard.press('?'); assert pg.locator('#ide-ov').count() == 1; pg.keyboard.press('Escape')
        pg.keyboard.press('Control+k'); assert pg.locator('.ide-pal').count() == 1; pg.keyboard.press('Escape')
        pg.keyboard.press('4'); assert pg.evaluate('document.body.classList.contains("ide-clarity")'); pg.keyboard.press('1')
        with pg.expect_navigation():
            pg.keyboard.press(']')
        assert pg.url.endswith('/s/0002.html')
        ctx.close()
        off = b.new_context(java_script_enabled=False); pg = off.new_page()
        for n in ('0001', '0500'):
            pg.goto(f'{served}/s/{n}.html'); a = pg.evaluate('document.body.innerText')
            pg.goto(f'{served}/raw/s/{n}.html'); r = pg.evaluate('document.body.innerText')
            assert a == r, f'JS-off innerText changed on {n}'
        off.close(); b.close()
