"""Start and stamp (B09; reviews R5 item 3, R8 items 2 and 4, R5 item 1c).

No browser:
  * every raw.githubusercontent.com URL to a named repo in the page and its scripts carries a 40-hex commit, except a short
    list of live feeds (each with its reason); the GridAtlas raw copy is pinned to a commit that holds every file Drone View
    reads from GridAtlas (checked against a local gridatlas clone when one is present);
  * inject.py writes pilot/build.json and <meta name="pilot-build"> from GITHUB_SHA / PILOT_BUILD_SHA and PILOT_BUILT_UTC,
    "unknown" for a local build, byte-identical on a re-run;
  * the start no longer depends on a bare fetch of places.json.
Browser (one run, 390 x 844, every non-local request aborted, grid layers from local fixtures through ?ga=):
  * places.json 503: the app is ready, the 400 kV layer loads, a lasting note offers Retry (and survives a shorter note);
    Retry fills the tour without restarting the flight;
  * places.json never answers: ready within 12 s;
  * build line in MORE > About; a newer build.json shows "New version available: tap to reload" once, never while the
    camera is steered, and a tap reloads; ?offline=1 reads "(update check: unknown)" and never asks;
  * the credit line names the GitHub copy only when the GitHub copy served the grid.
Run: python3 -m pytest -q -x tools/explore/theme/test_pilot_stamp.py   (or PILOT_THEME=<theme dir> from elsewhere)
"""
from __future__ import annotations

import functools, http.server, importlib.util, json, os, re, shutil, socketserver, subprocess, tempfile, threading, time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
THEME = HERE if (HERE / 'inject.py').exists() else Path(os.environ.get('PILOT_THEME', '/home/claude/cosmic/tools/explore/theme'))
GRIDATLAS = Path(os.environ.get('GRIDATLAS_CLONE', '/home/claude/gridatlas'))
MOD_RE = re.compile(r'^pilot-([a-z0-9]+)\.js$')
PAGE_FILES = [THEME / 'pilot.html', THEME / 'pilot.js', THEME / 'sw.js'] + sorted(p for p in THEME.iterdir() if MOD_RE.match(p.name))
RAW_RE = re.compile(r'https://raw\.githubusercontent\.com/([\w.-]+)/([\w.-]+)/([\w.-]+)/')
# Live feeds: read from a moving branch on purpose (each is shown with its date, never as a fixed release).
LIVE_FEEDS = {
    ('Ventusltd', 'lightning', 'main'): 'live lightning flash feed, refreshed by its own workflow; shown with its observation time',
    ('Ventusltd', 'globalgrid2050', 'pipeline-news-data'): 'live headline ticker branch; a pinned snapshot is the fallback',
}
SHA = 'a' * 40
NEW_SHA = 'b' * 40
BUILT = '2026-12-06T15:25:00Z'
UPDATE = 'New version available: tap to reload'


def _inject():
    spec = importlib.util.spec_from_file_location('inject_b09', THEME / 'inject.py')
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------- no browser
def test_raw_urls_are_pinned_to_a_commit():
    bad = []
    for p in PAGE_FILES:
        for owner, repo, ref in RAW_RE.findall(p.read_text(encoding='utf-8')):
            if re.fullmatch(r'[0-9a-f]{40}', ref) or (owner, repo, ref) in LIVE_FEEDS:
                continue
            bad.append(f'{p.name}: {owner}/{repo}@{ref}')
    assert not bad, f'pin these to a 40-hex commit (or list a live feed with its reason): {bad}'
    assert 'gridatlas/main/' not in (THEME / 'pilot.js').read_text(encoding='utf-8')


def _ga_raw_sha():
    m = re.search(r"GA_RAW = 'https://raw\.githubusercontent\.com/Ventusltd/gridatlas/([0-9a-f]{40})/'", (THEME / 'pilot.js').read_text(encoding='utf-8'))
    assert m, 'GA_RAW must be a pinned gridatlas commit'
    return m.group(1)


def test_gridatlas_pin_holds_every_file_drone_view_reads():
    sha = _ga_raw_sha()
    if not (GRIDATLAS / '.git').exists():
        pytest.skip('no local gridatlas clone (set GRIDATLAS_CLONE)')
    if subprocess.run(['git', '-C', str(GRIDATLAS), 'cat-file', '-e', sha + '^{commit}'], capture_output=True).returncode:
        pytest.skip(f'gridatlas clone does not have {sha[:12]} yet (fetch it)')
    grid = re.findall(r"file: '(grid_\w+\.geojson)'", (THEME / 'pilot-grid.js').read_text(encoding='utf-8'))
    rel = re.search(r"var REL = '(atlas/releases/[\w.-]+/data/)'", (THEME / 'pilot-grid.js').read_text(encoding='utf-8'))
    assert grid and rel, 'pilot-grid.js layout changed: update this test'
    want = [rel.group(1) + f for f in grid]
    repd = re.search(r"(data/repd_browser_registry_)['\"]?\s*\+?\s*['\"]?(\d{12})", (THEME / 'pilot-repd.js').read_text(encoding='utf-8'))
    gen = re.search(r"\bGEN\s*=\s*'(\d{12})'", (THEME / 'pilot-repd.js').read_text(encoding='utf-8'))
    if gen:
        want.append(f'data/repd_browser_registry_{gen.group(1)}.json')
    elif repd:
        want.append(f'{repd.group(1)}{repd.group(2)}.json')
    missing = [f for f in want if subprocess.run(['git', '-C', str(GRIDATLAS), 'cat-file', '-e', f'{sha}:{f}'], capture_output=True).returncode]
    assert not missing, f'gridatlas@{sha[:12]} lacks {missing}'


def test_pipelinenews_archive_is_pinned():
    js = (THEME / 'pilot-lightning.js').read_text(encoding='utf-8')
    assert re.search(r"PN_RAW = 'https://raw\.githubusercontent\.com/Ventusltd/pipelinenews/[0-9a-f]{40}/data/atlas/", js)


def test_pilot_build_reads_the_run_or_says_unknown():
    inj = _inject()
    assert inj.pilot_build({}) == {'sha': 'unknown', 'built_utc': 'unknown'}
    assert inj.pilot_build({'GITHUB_SHA': SHA.upper(), 'PILOT_BUILT_UTC': BUILT}) == {'sha': SHA, 'built_utc': BUILT}
    assert inj.pilot_build({'GITHUB_SHA': SHA, 'PILOT_BUILD_SHA': NEW_SHA})['sha'] == NEW_SHA
    assert inj.pilot_build({'GITHUB_SHA': 'dd15421', 'PILOT_BUILT_UTC': '0'}) == {'sha': 'unknown', 'built_utc': 'unknown'}, 'never a short or made-up value'


def test_sync_pilot_writes_build_json_and_stamp(tmp_path, monkeypatch):
    inj = _inject()
    site = tmp_path / 'site'; site.mkdir()
    vers = inj.copy_assets(site)
    monkeypatch.delenv('GITHUB_SHA', raising=False); monkeypatch.delenv('PILOT_BUILD_SHA', raising=False); monkeypatch.delenv('PILOT_BUILT_UTC', raising=False)
    inj.sync_pilot(site, vers)
    assert json.loads((site / 'pilot' / 'build.json').read_text()) == {'sha': 'unknown', 'built_utc': 'unknown'}
    page = (site / 'pilot' / 'index.html').read_text()
    assert page.count('<meta name="pilot-build" content="unknown" data-built="unknown">') == 1
    monkeypatch.setenv('GITHUB_SHA', SHA); monkeypatch.setenv('PILOT_BUILT_UTC', BUILT)
    inj.sync_pilot(site, vers)
    first = (site / 'pilot' / 'index.html').read_text()
    assert first.count('name="pilot-build"') == 1 and f'content="{SHA}" data-built="{BUILT}"' in first
    assert first.index('name="pilot-build"') < first.index('</head>')
    assert json.loads((site / 'pilot' / 'build.json').read_text()) == {'sha': SHA, 'built_utc': BUILT}
    inj.sync_pilot(site, vers)
    assert (site / 'pilot' / 'index.html').read_text() == first, 'idempotent'


def _tree_hashes(root: Path) -> dict[str, str]:
    import hashlib
    return {str(f.relative_to(root)): hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(root.rglob('*')) if f.is_file()}


def _mini_site(root: Path) -> Path:
    site = root / 'site'; (site / 's').mkdir(parents=True)
    (site / 'index.html').write_text('<!doctype html><html><head><meta charset="utf-8"><title>Hub</title></head><body>hub</body></html>')
    (site / 's' / '0001.html').write_text('<!doctype html><html><head><title>S</title></head><body>section</body></html>')
    return site


@pytest.mark.parametrize('env', [{}, {'PILOT_BUILD_SHA': SHA, 'PILOT_BUILT_UTC': BUILT}], ids=['local', 'ci'])
@pytest.mark.parametrize('page', ['real', 'no-charset'])
def test_inject_twice_is_byte_identical_to_once(tmp_path, monkeypatch, env, page):
    """inject.run over the same tree a second time changes no file (hash of every file) and reports 0 changed, with the
    real pilot.html and with a page that has no charset tag (the stamp must never sit beside the play tags)."""
    inj = _inject()
    for k in ('GITHUB_SHA', 'PILOT_BUILD_SHA', 'PILOT_BUILT_UTC'):
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    if page == 'no-charset':
        fake = tmp_path / 'theme'; fake.mkdir()
        for n in ('play.css', 'play.js'):
            shutil.copy(THEME / n, fake / n)
        (fake / 'pilot.html').write_text('<!doctype html><html><head><title>P</title></head><body data-pl-nohud>Pilot</body></html>')
        (fake / 'pilot.js').write_text('//p')
        (fake / 'pilot-places.json').write_text('{}')
        monkeypatch.setattr(inj, 'HERE', fake)
    site = _mini_site(tmp_path)
    inj.run(site, quiet=True)
    once = _tree_hashes(site)
    assert 'pilot/build.json' in once and 'pilot/index.html' in once
    pg = (site / 'pilot' / 'index.html').read_text()
    assert pg.count('name="pilot-build"') == 1 and 'data-ec-theme' not in pg   # no play layer on Drone View (owner addenda 38, 39)
    assert inj.run(site, quiet=True)['changed'] == 0
    assert _tree_hashes(site) == once
    inj.run(site, quiet=True)
    assert _tree_hashes(site) == once


def test_start_does_not_hang_on_places():
    js = (THEME / 'pilot.js').read_text(encoding='utf-8')
    assert "fetch('places.json')" not in js, 'places.json through fetchAny with a deadline'
    assert re.search(r"fetchAny\('places\.json', \{ timeout: 8000, cache: false \}", js)
    assert "(at ? '' : '')" not in js
    assert 'The tour places could not be loaded. The grid still works.' in js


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
pw = pytest.mark.skipif(CH is None, reason='Playwright unavailable')


def _fixture_ga(root: Path):
    d = root / 'ga'; d.mkdir()
    line = lambda kv, lat: {'type': 'Feature', 'properties': {'name': f'Fixture {kv} kV', 'voltage': str(kv * 1000)},
                            'geometry': {'type': 'LineString', 'coordinates': [[-0.20, lat], [-0.10, lat + 0.01], [0.0, lat + 0.02]]}}
    for kv, lat in ((400, 51.50), (275, 51.52), (132, 51.54), (66, 51.56)):
        (d / f'grid_{kv}kv.geojson').write_text(json.dumps({'type': 'FeatureCollection', 'features': [line(kv, lat)]}))
    subs = [{'type': 'Feature', 'properties': {'name': 'Fixture substation', 'voltage': '400000'}, 'geometry': {'type': 'Point', 'coordinates': [-0.12, 51.51]}}]
    (d / 'grid_substations.geojson').write_text(json.dumps({'type': 'FeatureCollection', 'features': subs}))


@pytest.fixture(scope='module')
def served():
    inj = _inject()
    tmp = Path(tempfile.mkdtemp(prefix='pilot-stamp-'))
    vers = inj.copy_assets(tmp)
    old = {k: os.environ.get(k) for k in ('GITHUB_SHA', 'PILOT_BUILD_SHA', 'PILOT_BUILT_UTC')}
    os.environ['PILOT_BUILD_SHA'] = SHA; os.environ['PILOT_BUILT_UTC'] = BUILT
    try:
        inj.sync_pilot(tmp, vers)
    finally:
        for k, v in old.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v
    (tmp / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    (tmp / 'favicon.ico').write_bytes(b'')
    (tmp / 'theme' / 'play-index.json').write_text('{}')
    _fixture_ga(tmp)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp))
    handler.log_message = lambda *a, **k: None
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{srv.server_address[1]}'
    yield base + '/pilot/index.html', base + '/ga/'
    srv.shutdown(); shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(**({'executable_path': CH} if CH else {}))
        yield b
        b.close()


def _ctx(browser, places=None):
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True, device_scale_factor=2)
    ctx.route(re.compile(r'^https?://(?!127\.0\.0\.1).*'), lambda r: r.abort())
    if places == 503:
        ctx.route(re.compile(r'.*/pilot/places\.json(\?.*)?$'), lambda r: r.fulfill(status=503, body='busy'))
    elif places == 'hang':
        ctx.route(re.compile(r'.*/pilot/places\.json(\?.*)?$'), lambda r: None)   # never answered
    pg = ctx.new_page(); errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    return ctx, pg, errs


def _ready(pg, ms):
    pg.wait_for_function("document.body.classList.contains('ready')", timeout=ms)


NOTE_VIS = "(() => { const n = document.getElementById('note'); return !!n && !n.hidden && n.getBoundingClientRect().height > 0; })()"


@pw
def test_places_503_still_starts_and_retry_fills_the_tour(served, browser):
    url, ga = served
    ctx, pg, errs = _ctx(browser, places=503)
    try:
        t0 = time.time()
        pg.goto(f'{url}?ga={ga}', wait_until='load')
        _ready(pg, 12000)
        assert time.time() - t0 < 12
        pg.wait_for_function("(() => { const l = PILOT.layer('grid'); return l && l._api.state['400'].state === 'ready'; })()", timeout=15000)
        pg.wait_for_function(NOTE_VIS + " && /could not be loaded/.test(document.getElementById('note').textContent)", timeout=8000)
        note = pg.locator('#note')
        assert 'The grid still works' in note.inner_text()
        assert note.locator('[data-note-act]').inner_text() == 'Retry'
        box = note.locator('[data-note-act]').bounding_box(); assert box['height'] >= 44 and box['width'] >= 44
        assert pg.evaluate('PILOT.places().length') == 0 and pg.evaluate('__pilot.place()') is None
        # a shorter note does not lose it
        pg.evaluate("PILOT.note('Short note', 400)"); pg.wait_for_timeout(900)
        assert pg.evaluate(NOTE_VIS) and 'could not be loaded' in note.inner_text()
        # still there at 15 s
        pg.wait_for_timeout(max(0, int(15000 - (time.time() - t0) * 1000)))
        assert pg.evaluate(NOTE_VIS) and note.locator('[data-note-act]').count() == 1
        pg.evaluate('window.__pilot.__mark = 1')   # begin() replaces window.__pilot: the mark survives only if the flight is not restarted
        ctx.unroute(re.compile(r'.*/pilot/places\.json(\?.*)?$'))
        note.locator('[data-note-act]').tap()
        pg.wait_for_function('PILOT.places().length > 0', timeout=10000)
        pg.wait_for_function('!(' + NOTE_VIS + ')', timeout=3000)
        assert pg.evaluate('__pilot.place() && __pilot.place().name')
        assert pg.evaluate('window.__pilot.__mark') == 1, 'Retry must not restart the flight'
        assert pg.evaluate("document.querySelectorAll('body.ready').length") == 1
        assert not errs, errs
    finally:
        ctx.close()


@pw
def test_places_hang_still_starts(served, browser):
    url, ga = served
    ctx, pg, errs = _ctx(browser, places='hang')
    try:
        pg.goto(f'{url}?ga={ga}', wait_until='load')
        _ready(pg, 12000)
        assert pg.evaluate("PILOT.layer('grid') != null")
        assert not errs, errs
    finally:
        ctx.close()


@pw
def test_build_line_update_line_and_copy_credit(served, browser):
    url, ga = served
    ctx, pg, errs = _ctx(browser)
    try:
        asks = []
        pg.on('request', lambda r: asks.append(r.url) if r.url.endswith('/pilot/build.json') else None)
        pg.goto(f'{url}?ga={ga}', wait_until='load')
        _ready(pg, 15000)
        b = pg.evaluate('({sha: PILOT.build.sha, short: PILOT.build.short, t: PILOT.build.built_utc})')
        assert b == {'sha': SHA, 'short': SHA[:7], 't': BUILT}
        pg.wait_for_timeout(3600)   # the first check runs 3 s after ready
        assert asks, 'build.json asked after the first screen'
        line = pg.evaluate("document.querySelector('[data-p-build]').textContent")
        assert line == f'Build {SHA[:7]}, 6 Dec 15:25 UTC (latest)', line
        assert pg.evaluate("!!document.querySelector('[data-p-build]').closest('[aria-labelledby=\"p-sheet-h-about\"]')")
        # a newer build is live, while the camera is steered: no line yet
        ctx.route(re.compile(r'.*/pilot/build\.json$'), lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps({'sha': NEW_SHA, 'built_utc': BUILT})))
        pg.evaluate("window.__newer = 0; PILOT.on('build:newer', () => window.__newer++); PILOT.steer(() => ({ speed: 0 }))")
        assert pg.evaluate('PILOT.flying()') is True
        assert pg.evaluate('PILOT.build.check()') == 'newer'
        pg.wait_for_timeout(1500)
        assert pg.evaluate("document.getElementById('hud-alert').textContent") != UPDATE and pg.evaluate('window.__newer') == 0
        # hovering again: the line comes once
        pg.evaluate('PILOT.stop()')
        pg.wait_for_function(f"document.getElementById('hud-alert').textContent === {UPDATE!r} && !document.getElementById('hud-alert').hidden", timeout=7000)
        assert pg.evaluate("document.querySelector('[data-p-build]').textContent").endswith(UPDATE)
        pg.evaluate('PILOT.build.check()'); pg.wait_for_timeout(500)
        assert pg.evaluate('window.__newer') == 1, 'once per new build'
        # which copy served the grid
        raw = 'https://raw.githubusercontent.com/Ventusltd/gridatlas/98b5004c5eda9f2ed915fb6fca4b9bbcaa426ca5/'
        pg.evaluate(f"PILOT.data.GA_RAW = PILOT.data.GA_RAW || {raw!r}; PILOT.emit('data:host', {{ host: PILOT.data.GA_RAW }})")
        cr = pg.evaluate("document.getElementById('credit').textContent")
        assert re.search(r'Grid data: GridAtlas, GitHub copy [0-9a-f]{7}', cr), cr
        pg.evaluate("PILOT.emit('data:host', { host: PILOT.data.GA })")
        assert 'GitHub copy' not in pg.evaluate("document.getElementById('credit').textContent")
        # a tap on the line reloads; nothing reloads by itself
        n0 = pg.evaluate('performance.timeOrigin')
        with pg.expect_navigation(timeout=10000):
            pg.locator('#hud-alert').tap()
        assert pg.evaluate('performance.timeOrigin') != n0
        assert not errs, errs
    finally:
        ctx.close()


@pw
def test_offline_never_asks_and_says_unknown(served, browser):
    url, ga = served
    ctx, pg, errs = _ctx(browser)
    try:
        asks = []
        pg.on('request', lambda r: asks.append(r.url) if 'build.json' in r.url else None)
        pg.goto(f'{url}?offline=1', wait_until='load')
        _ready(pg, 15000)
        pg.wait_for_timeout(3600)
        assert pg.evaluate("document.querySelector('[data-p-build]').textContent") == f'Build {SHA[:7]}, 6 Dec 15:25 UTC (update check: unknown)'
        assert pg.evaluate('PILOT.build.check()') == 'unknown'
        assert not asks, asks
        assert not errs, errs
    finally:
        ctx.close()
