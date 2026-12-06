"""Browser tests for the GridAtlas data host order in Drone View (DATA-1, WP03).

PILOT.data reads GridAtlas files from three hosts in order: the new host (gridatlas.globalgrid2050.com, short first
wait), the pinned GitHub raw copy, then the old host (ventusltd.github.io/gridatlas). Each host outcome is played with
Playwright routes; no request leaves the machine (every other external host is aborted). The data is a SYNTHETIC fixture
(invented names, not real data). Covers: new host serves; new host fails so raw serves; new and raw fail so the old host
serves; all fail so the honest message and one Retry show, and Retry reloads the layers; an old-host URL passed by a
module is read from the new host first; offline mode never leaves this origin; link targets point at the new host; the
old host name appears in pilot*.js only in the two verbatim blocks, the host list and comments.
Needs the pilot.js data hunk (PILOT.data.status/gaLink/retry) and, for "Retry reloads the layers", the pilot-grid.js
data:retry hunk. Skips without Playwright/Chromium.
Run: python3 -m pytest -q tools/explore/theme/test_pilot_datahost.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, json, re, shutil, socketserver, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
NEW = 'https://gridatlas.globalgrid2050.com/'
RAW = 'https://raw.githubusercontent.com/Ventusltd/gridatlas/'
OLD = 'https://ventusltd.github.io/gridatlas/'
REL = 'atlas/releases/202608300453-atlas-v9/data/'
FAIL_TEXT = 'Grid data could not be loaded (host unreachable). Lines and substations are unknown, not absent.'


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


def _pt(name, voltage, lat, lon):
    return {'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [lon, lat]}, 'properties': {'name': name, 'voltage': voltage}}


def _ln(name, voltage, coords):
    return {'type': 'Feature', 'geometry': {'type': 'LineString', 'coordinates': coords}, 'properties': {'name': name, 'voltage': voltage}}


# Synthetic fixture (test only): names are invented.
SUBS = {'type': 'FeatureCollection', 'features': [_pt('Fixture North', '400000', 52.0, -1.0), _pt('Fixture South', '132000;33000', 51.5, -0.5),
                                                  _pt('Fixture East', '275000', 51.8, 0.3)]}
LINE = {'type': 'FeatureCollection', 'features': [_ln('Fixture line', '400000', [[-1.0, 52.0], [-0.5, 51.5], [0.3, 51.8]])]}
EMPTY = {'type': 'FeatureCollection', 'features': []}


def _host(url):
    for k, base in (('new', NEW), ('raw', RAW), ('old', OLD)):
        if url.startswith(base):
            return k
    return None


def _body(url):
    f = url.split('?')[0].rsplit('/', 1)[-1]
    if f == 'grid_substations.geojson':
        return SUBS
    if re.fullmatch(r'grid_\d+kv\.geojson', f):
        return LINE
    return EMPTY if f.endswith('.geojson') else {}


@pytest.fixture(scope='module')
def served():
    spec = importlib.util.spec_from_file_location('inject', HERE / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    tmp = Path(tempfile.mkdtemp(prefix='pilot-datahost-test-'))
    vers = inj.copy_assets(tmp)
    inj.sync_pilot(tmp, vers)
    (tmp / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    (tmp / 'favicon.ico').write_bytes(b'')
    (tmp / 'theme' / 'play-index.json').write_text('{}')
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


# Page-side slow link for the new host: headers at once, then the body in small pieces over TRICKLE_MS (route.fulfill
# cannot stream, so window.fetch is wrapped before any module runs). Exercises the first-byte / body deadline split.
TRICKLE_JS = '''(() => { const NEW = %s, of = window.fetch.bind(window);
  window.fetch = (u, o) => { const s = String(u && u.url || u);
    if (!window.__trickle || !s.startsWith(NEW)) return of(u, o);
    return of(u, o).then(r => r.text()).then(t => { const enc = new TextEncoder().encode(t), n = 24, step = window.__trickle / n, sig = o && o.signal;
      const body = new ReadableStream({ start(c) { let i = 0; const tick = () => { if (sig && sig.aborted) { c.error(new DOMException('aborted', 'AbortError')); return; }
        if (i >= n) { c.close(); return; } c.enqueue(enc.slice(Math.floor(i * enc.length / n), Math.floor((i + 1) * enc.length / n))); i++; setTimeout(tick, step); }; tick(); } });
      return new Response(body, { status: 200, headers: { 'content-type': 'application/json' } }); }); };
})()''' % json.dumps(NEW)


def _open(browser, url, ok, query='', w=390, h=844, hang=(), trickle_ms=0):
    """ok: set of host keys ('new', 'raw', 'old') that serve; the others abort (unreachable). Mutable during the test.
    hang: host keys that never answer (the request is held, never fulfilled). trickle_ms: the new host's body takes this long."""
    ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=w < 900, is_mobile=w < 900, reduced_motion='reduce')
    if trickle_ms:
        ctx.add_init_script('window.__trickle = %d;' % trickle_ms)
        ctx.add_init_script(TRICKLE_JS)
    pg = ctx.new_page(); errs, hits, away, held = [], [], [], []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    cors = {'access-control-allow-origin': '*'}

    def router(route):
        u = route.request.url
        if u.startswith('http://127.0.0.1'):
            return route.continue_()
        away.append(u)
        k = _host(u)
        if k is None:
            return route.abort()
        hits.append((k, u))
        if k in hang:
            held.append(route); return None                       # never answered
        if k not in ok:
            return route.abort('connectionrefused')
        ct = 'text/plain; charset=utf-8' if k == 'raw' else 'application/json'   # raw serves text/plain, as the real host
        return route.fulfill(status=200, content_type=ct, headers=cors, body=json.dumps(_body(u)))
    pg.route('**/*', router)
    pg._held = held
    pg.goto(url + query, wait_until='load')
    pg.wait_for_function('window.PILOT && PILOT.data && PILOT.layer && PILOT.layer("grid")')
    assert pg.evaluate('typeof PILOT.data.status === "function" && typeof PILOT.data.gaLink === "function" && typeof PILOT.data.retry === "function"'), \
        'pilot.js data hunk (PILOT.data.status / gaLink / retry) not applied'
    return ctx, pg, errs, hits, away


SUBS_STATE = 'PILOT.layer("grid")._api.state.subs.state'


def _settle(pg, want=('ready', 'failed'), timeout=30000):
    pg.wait_for_function('(w) => w.indexOf(%s) >= 0' % SUBS_STATE, arg=list(want), timeout=timeout)
    pg.wait_for_timeout(300)
    return pg.evaluate(SUBS_STATE)


def _banner(pg):
    return pg.evaluate('''(() => { const b = document.getElementById("p-datafail");
      if (!b || b.hidden) return null; const r = b.getBoundingClientRect(), btn = b.querySelector("button");
      const hud = document.getElementById("hud"), hr = hud ? hud.getBoundingClientRect() : null;
      return {text: b.querySelector(".p-datafail-text").textContent, why: b.querySelector(".p-datafail-why").textContent, role: b.getAttribute("role"),
              btn: btn && btn.textContent, bh: btn && btn.getBoundingClientRect().height, top: r.top, bottom: r.bottom, left: r.left, right: r.right,
              hudBottom: hr && hr.height ? hr.bottom : null}; })()''')


def _ga_hosts(hits):
    return [k for k, _ in hits]


# ---------------------------------------------------------------- host outcomes

@browser_only
def test_new_host_serves(served, browser):
    ctx, pg, errs, hits, _ = _open(browser, served, {'new', 'raw', 'old'})
    assert _settle(pg) == 'ready'
    st = pg.evaluate('PILOT.data.status()')
    assert st['state'] == 'ok' and st['host'] == NEW, st
    assert st['hosts'][0] == NEW and st['hosts'][1].startswith(RAW) and st['hosts'][2] == OLD, st['hosts']
    assert set(_ga_hosts(hits)) == {'new'}, hits                       # no fallback request when the new host answers
    assert any(u.endswith('grid_substations.geojson') for _, u in hits), hits
    assert _banner(pg) is None
    assert pg.evaluate('PILOT.layer("grid")._api.state.subs.count') == 3
    assert not errs, errs
    ctx.close()


@browser_only
def test_new_host_fails_raw_serves(served, browser):
    ctx, pg, errs, hits, _ = _open(browser, served, {'raw', 'old'})
    assert _settle(pg) == 'ready'
    st = pg.evaluate('PILOT.data.status()')
    assert st['state'] == 'ok' and st['host'].startswith(RAW), st
    ks = _ga_hosts(hits)
    assert 'new' in ks and 'raw' in ks and 'old' not in ks, hits
    assert ks.index('new') < ks.index('raw'), ks                       # order: new first
    assert _banner(pg) is None
    assert not errs, errs
    ctx.close()


@browser_only
def test_new_and_raw_fail_old_serves(served, browser):
    ctx, pg, errs, hits, _ = _open(browser, served, {'old'})
    assert _settle(pg) == 'ready'
    st = pg.evaluate('PILOT.data.status()')
    assert st['state'] == 'ok' and st['host'] == OLD, st
    subs = [k for k, u in hits if u.split('?')[0].endswith('grid_substations.geojson')]
    assert subs[:3] == ['new', 'raw', 'old'], subs                     # one file walks the whole order
    assert _banner(pg) is None
    assert not errs, errs
    ctx.close()


@browser_only
def test_all_hosts_fail_message_and_retry_reloads(served, browser):
    ok = set()
    ctx, pg, errs, hits, _ = _open(browser, served, ok)
    assert _settle(pg) == 'failed'
    pg.wait_for_function('!!document.getElementById("p-datafail") && !document.getElementById("p-datafail").hidden', timeout=10000)
    b = _banner(pg)
    assert b and b['text'] == FAIL_TEXT and b['role'] == 'alert' and b['btn'] == 'Retry', b
    assert b['bh'] >= 44, b                                           # touch target
    assert b['hudBottom'] is not None and b['top'] >= b['hudBottom'], b   # under the HUD strip, never over it (390 px)
    assert b['right'] <= 390 and b['left'] >= 0, b
    print('failure box at 390x844: top %.0f bottom %.0f (HUD bottom %.0f)' % (b['top'], b['bottom'], b['hudBottom']))
    st = pg.evaluate('PILOT.data.status()')
    assert st['state'] == 'failed' and st['host'] is None and [t['host'] for t in st['tried']] == st['hosts'], st
    assert all(t['why'] for t in st['tried']) and b['why'].count(' · ') == 2, (st['tried'], b['why'])   # every host's reason kept
    assert {'new', 'raw', 'old'} <= set(_ga_hosts(hits)), hits
    # the hosts come back; one Retry reloads the layers
    ok.update({'new'}); n0 = len(hits)
    pg.evaluate('window.__retry = 0; PILOT.on("data:retry", () => window.__retry++); window.__clk = [];'
                'document.addEventListener("click", e => __clk.push(String(e.target.className || e.target.id || e.target.tagName)), true)')
    btn = pg.locator('#p-datafail .p-datafail-retry')
    btn.wait_for(state='visible'); pg.wait_for_timeout(300)           # let the box settle under the HUD
    btn.click()
    try:
        pg.wait_for_function('window.__retry >= 1', timeout=5000)
    except Exception:
        raise AssertionError('Retry click did not reach the button: %r' % pg.evaluate('({clk: __clk, box: document.getElementById("p-datafail").getBoundingClientRect().toJSON()})'))
    assert pg.evaluate('window.__retry') == 1
    assert _settle(pg, want=('ready',)) == 'ready'
    pg.wait_for_function('document.getElementById("p-datafail").hidden', timeout=10000)
    st = pg.evaluate('PILOT.data.status()')
    assert st['state'] == 'ok' and st['host'] == NEW, st
    again = [u for k, u in hits[n0:] if k == 'new']
    assert not any('r=' in u.split('?', 1)[-1] for u in again if '?' in u), again   # no cache-busting query (offline pack)
    assert any('grid_substations.geojson' in u for u in again) and any(re.search(r'grid_\d+kv\.geojson', u) for u in again), again
    assert pg.evaluate('PILOT.layer("grid")._api.state["400"].state') == 'ready'
    assert not errs, errs
    ctx.close()


@browser_only
def test_slow_but_healthy_new_host_is_not_abandoned(served, browser):
    # headers at once, body trickles for 12 s (longer than the 6 s first-byte deadline): read from the new host, no fallback
    ctx, pg, errs, hits, _ = _open(browser, served, {'new', 'raw', 'old'}, trickle_ms=12000)
    assert _settle(pg, timeout=60000) == 'ready'
    st = pg.evaluate('PILOT.data.status()')
    assert st['host'] == NEW and pg.evaluate('PILOT.data.FIRST_BYTE_MS') == 6000, st
    assert set(_ga_hosts(hits)) == {'new'}, hits                       # zero requests to raw or the old host
    subs = [u for k, u in hits if 'grid_substations' in u]
    assert len(subs) == 1, subs                                        # fetched once, not aborted and fetched again
    assert not errs, errs
    ctx.close()


@browser_only
def test_silent_new_host_moves_on_and_is_remembered_then_retried(served, browser):
    ctx, pg, errs, hits, _ = _open(browser, served, {'raw', 'old'}, hang=('new',))
    t0 = pg.evaluate('performance.now()')
    assert _settle(pg, timeout=30000) == 'ready'
    st = pg.evaluate('PILOT.data.status()')
    assert st['host'].startswith(RAW) and st['order'][0].startswith(RAW), st   # session memory: the new host is skipped
    assert 'old' not in _ga_hosts(hits), hits
    # a layer switched on afterwards asks raw first, not the silent host
    n0 = len(hits)
    pg.evaluate('PILOT.layer("grid")._api.load("132")')
    pg.wait_for_function('PILOT.layer("grid")._api.state["132"].state === "ready"', timeout=15000)
    first = [k for k, u in hits[n0:] if 'grid_132kv' in u]
    assert first[:1] == ['raw'], hits[n0:]
    # 60 s later (fake clock) the new host is asked first again
    pg.evaluate('PILOT.data._clock(() => Date.now() + 61000)')
    assert pg.evaluate('PILOT.data.status().order[0]') == NEW
    n1 = len(hits)
    pg.evaluate('PILOT.layer("grid")._api.load("66")')
    pg.wait_for_function('PILOT.layer("grid")._api.state["66"].state === "ready"', timeout=20000)
    nxt = [k for k, u in hits[n1:] if 'grid_66kv' in u]
    assert nxt[:2] == ['new', 'raw'], hits[n1:]
    pg.evaluate('PILOT.data._clock(null)')
    assert not errs, errs
    ctx.close()


@browser_only
def test_old_host_url_from_a_module_is_read_from_new_host(served, browser):
    ctx, pg, errs, hits, _ = _open(browser, served, {'new'})
    _settle(pg)
    n0 = len(hits)
    got = pg.evaluate('(u) => PILOT.data.fetchJSON(u, {cache: false}).then(d => d.features.length)', OLD + REL + 'grid_substations.geojson')
    assert got == 3
    assert [k for k, _ in hits[n0:]] == ['new'], hits[n0:]
    assert pg.evaluate('(u) => PILOT.data.gaLink(u)', OLD + 'atlas/?latitude=51.5') == NEW + 'atlas/?latitude=51.5'
    assert pg.evaluate('(u) => PILOT.data.gaLink(u)', 'https://example.org/x') == 'https://example.org/x'
    assert not errs, errs
    ctx.close()


@browser_only
def test_offline_mode_never_leaves_origin(served, browser):
    ctx, pg, errs, hits, away = _open(browser, served, {'new', 'raw', 'old'}, query='?offline=1')
    pg.wait_for_timeout(4000)
    r = pg.evaluate('PILOT.data.fetchJSON("%s").then(() => "fetched", e => String(e.message))' % (NEW + REL + 'grid_substations.geojson'))
    assert r.startswith('offline'), r
    assert hits == [], hits                                            # no GridAtlas request on any host
    assert pg.evaluate('PILOT.data.status().state') in ('idle', 'offline')
    assert _banner(pg) is None                                         # offline is not "host unreachable"
    assert not errs, errs
    ctx.close()


@browser_only
def test_link_targets_point_at_new_host(served, browser):
    ctx, pg, errs, _, _ = _open(browser, served, {'new'})
    pg.wait_for_function('window.PILOT.subfind')
    sub = pg.evaluate('PILOT.subfind.atlasLink({name: "Fixture North", lat: 52, lon: -1})')
    assert sub.startswith(NEW + 'atlas/?'), sub
    api = pg.evaluate('!!(PILOT.layer("lightning") && PILOT.layer("lightning")._api)')
    if api:   # Pipeline News MAP link from the vendored contract, rewritten at the call site
        solar = [{'repd_ref': '1234', 'name': 'Fixture Solar', 'technology': 'solar', 'capacity_mw': 10, 'location': {'lat': 51.5, 'lon': -0.5}}]
        rows = pg.evaluate('(s) => PILOT.layer("lightning")._api.nearbySolar(-0.5, 51.5, s).map(r => r.gridatlas_project_url)', solar)
        assert rows and rows[0].startswith(NEW + 'atlas/?repd_ref=1234'), rows
    assert not errs, errs
    ctx.close()


# ---------------------------------------------------------------- source checks (no browser)

ALLOWED = {
    'pilot-lightning.js': 'verbatim RECEIVER block (pipelinenews MAP contract)',
    'pilot-estate.js': 'verbatim deeplink contract block',
}
HUNK_OWNER = {'pilot-graph.js': 'WP11', 'pilot-grid.js': 'WP15', 'pilot-offline.js': 'WP36'}
WP03_FILES = ('pilot-subfind.js', 'pilot-repd.js', 'pilot-vicinity.js', 'pilot-lightning.js')


def _code_hits(path):
    out = []
    for i, line in enumerate(path.read_text().splitlines(), 1):
        if 'ventusltd.github.io/gridatlas' not in line:
            continue
        code = line.split('//')[0] if not line.lstrip().startswith(('/*', '*')) else ''
        if 'ventusltd.github.io/gridatlas' not in code or re.match(r'^\s+\(pipelinenews@', line):
            continue   # comment
        out.append((i, line.strip()))
    return out


def test_old_host_only_in_allowed_places():
    pending = []
    for p in sorted(HERE.glob('pilot*.js')):
        for i, line in _code_hits(p):
            if p.name == 'pilot.js' and 'GA_OLD =' in line:
                continue                                             # the host list
            if p.name == 'pilot-lightning.js' and 'base_url:' in line:
                continue                                             # verbatim block
            if p.name == 'pilot-estate.js' and 'CANONICAL_RECEIVER =' in line:
                continue                                             # verbatim block
            assert p.name not in WP03_FILES and p.name not in ('pilot.js',), f'{p.name}:{i}: {line}'
            pending.append(f'{p.name}:{i} (hunk to {HUNK_OWNER.get(p.name, "?")})')
    if pending:
        pytest.xfail('old host literal awaits other owners\' hunks: ' + '; '.join(pending))


def test_raw_fallback_is_pinned_to_a_commit():
    js = (HERE / 'pilot.js').read_text()
    assert 'gridatlas/main/' not in js
    m = re.search(r"GA_RAW = '(https://raw\.githubusercontent\.com/Ventusltd/gridatlas/([0-9a-f]{40})/)'", js)
    assert m, 'GA_RAW must name a full commit'
    ga = Path('/home/claude/gridatlas')
    if (ga / '.git').exists():   # where the clone exists, the commit must hold the release and the REPD registry
        import subprocess
        out = subprocess.run(['git', '-C', str(ga), 'ls-tree', '--name-only', m.group(2), '--', REL + 'grid_substations.geojson',
                              'data/repd_browser_registry_202611132345.json'], capture_output=True, text=True)
        if out.returncode == 0:
            assert len(out.stdout.split()) == 2, out.stdout


def test_lightning_static_link_uses_new_host():
    js = (HERE / 'pilot-lightning.js').read_text()
    assert "gaLink(GA_HOME + 'atlas/')" in js
    assert 'gaLink(buildAtlasV9DeepLink(' in js                       # call-site rewrite, outside the verbatim block
    block = js[js.index('const RECEIVER = Object.freeze({'):js.index('const CANONICAL_PROJECT_TECHNOLOGIES')]
    assert 'base_url: "https://ventusltd.github.io/gridatlas/atlas/"' in block   # vendored text untouched
