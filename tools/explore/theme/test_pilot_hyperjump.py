"""Browser tests for HYPERJUMP (theme/pilot-hyperjump.js, Grid Highway lane HYPERJUMP, HYPERJUMP-42).

Brief /tmp/vk/hwy/BRIEF.md: high-speed node-to-node travel (arc flight, altitude scales with distance), next/previous
connected node along the network, developer API window.gridatlas.navigate(target, {speed, via}) -> Promise(node record).

Never touches a real theme folder: the base theme (the HWY-LEAD integration tree, /tmp/vk/hwy/wt/tools/explore/theme,
or $PILOT_THEME) is copied to scratch, the module dropped in, published with inject.py and served on 127.0.0.1:
  - dropin:     base core unchanged (flight time through the PILOT._timeScale fallback)
  - integrated: integrate.diff applied (core-patch.diff: flyTo honours o.duration / o.peak, PILOT.flyCaps; pilot.html tag)
Every external host is aborted and the page runs with ?offline=1. The real GRAPH lane module (pilot-graph.js +
pilot-graph.json, served locally) and the CONTRACT core (gridnav-core.js) come from the base tree.
Conformance: NAVIGATE-CONTRACT.md section 9 items 1, 3-8 (item 9's other-app half and item 10 belong to other lanes).
Run: python3 -m pytest -q test_pilot_hyperjump.py   (skips without Playwright/Chromium)
"""
from __future__ import annotations

import functools, http.server, importlib.util, os, shutil, socketserver, subprocess, tempfile, threading, time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
SRC = HERE if (HERE / 'pilot.js').is_file() else Path(os.environ.get('PILOT_THEME', '/tmp/vk/hwy/wt/tools/explore/theme'))
LANE = Path(os.environ.get('HYPERJUMP_LANE', '/tmp/vk/hwy/HYPERJUMP'))
MOD = HERE if (HERE / 'pilot-hyperjump.js').is_file() else LANE
PATCH = (MOD / 'integrate.diff') if (MOD / 'integrate.diff').is_file() else LANE / 'integrate.diff'   # core-patch.diff + the pilot.html tag


def _chromium():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return None
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return ''


CH = _chromium()
pytestmark = pytest.mark.skipif(CH is None or not (MOD / 'pilot-hyperjump.js').is_file() or not (SRC / 'pilot.js').is_file(),
                                reason='Playwright, pilot-hyperjump.js or the theme folder unavailable')

LONDON, GLASGOW = (51.5074, -0.1278), (55.8642, -4.2518)


def _scratch(root: Path, variant: str) -> Path:
    theme = root / variant / 'theme'
    shutil.copytree(SRC, theme, ignore=shutil.ignore_patterns('__pycache__', '.pytest_cache'))
    if MOD != theme:
        shutil.copyfile(MOD / 'pilot-hyperjump.js', theme / 'pilot-hyperjump.js')
    if variant == 'integrated' and 'PILOT.flyCaps' not in (theme / 'pilot.js').read_text(encoding='utf-8'):
        subprocess.run(['patch', '-p4', '-s', '-d', str(theme), '-i', str(PATCH)], check=True)
    return theme


def _publish(theme: Path) -> Path:
    spec = importlib.util.spec_from_file_location(f'inject_{theme.parent.name}', theme / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    site = theme.parent / 'site'
    vers = inj.copy_assets(site)
    inj.sync_pilot(site, vers)
    (site / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    (site / 'favicon.ico').write_bytes(b'')
    (site / 'theme' / 'play-index.json').write_text('{}')
    return site


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture(scope='module')
def scratch():
    root = Path(tempfile.mkdtemp(prefix='pilot-hyperjump-test-'))
    out, servers = {}, []
    for v in ('dropin', 'integrated'):
        site = _publish(_scratch(root, v))
        srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), functools.partial(_Quiet, directory=str(site)))
        srv.daemon_threads = True
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        servers.append(srv)
        out[v] = f'http://127.0.0.1:{srv.server_address[1]}/pilot/index.html'
    yield out
    for s in servers:
        s.shutdown()
    shutil.rmtree(root, ignore_errors=True)


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(**({'executable_path': CH} if CH else {}))
        yield b
        b.close()


def _open(browser, url, reduced=False, graph=True, w=390, h=844):
    ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=w < 900, is_mobile=w < 900,
                              reduced_motion='reduce' if reduced else 'no-preference')
    ctx.add_init_script("try { localStorage.setItem('p-stick-hint', '1'); } catch (e) {}")
    pg = ctx.new_page(); errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') else r.abort())
    pg.goto(url + '?offline=1', wait_until='load')
    pg.wait_for_function('window.PILOT && PILOT.debug && PILOT.debug().ready && PILOT.hyperjump && window.GRIDNAV', timeout=20000)
    pg.wait_for_timeout(300)
    pg.evaluate('PILOT.stop()')
    if graph:
        pg.evaluate('PILOT.graph.load()')
    else:
        pg.evaluate('PILOT.graph = null')
    pg.evaluate(f'PILOT.flyTo({LONDON[0]}, {LONDON[1]}, {{ instant: true, dist: 600, hdg: 330 }})')
    pg.wait_for_timeout(150)
    return ctx, pg, errs


# Records every frame's camera; resolves with the navigate result (or the error code) and the trace.
TRACE = """async ([target, opts]) => {
  const tr = []; const off = PILOT.onFrame(() => { const c = PILOT.camLL(); tr.push([performance.now(), c.lat, c.lon, c.alt, c.hdg]); });
  const t0 = performance.now(); let res = null, code = null;
  try { res = await window.gridatlas.navigate(target, opts); } catch (e) { code = e.code || String(e); }
  off(); return { res, code, ms: performance.now() - t0, tr, ts: PILOT._timeScale, cam: PILOT.camLL() };
}"""


def _km(a, b):
    import math
    R = 6378.137
    p1, p2 = math.radians(a[0]), math.radians(b[0]); dl = math.radians(b[1] - a[1])
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def _nid(pg, name, kv):
    return pg.evaluate("([q, kv]) => { const n = PILOT.graph.find(q, 20).filter(x => x.kv === kv)[0]; return n ? PILOT.graph.record(n.id).id : null; }", [name, kv])


def test_timing_and_height_scale_with_distance(scratch, browser):
    ctx, pg, errs = _open(browser, scratch['integrated'], graph=False)
    t = pg.evaluate("""(() => { const T = PILOT.hyperjump._t; return {
      lg: T.durMs(553, 'hyper'), k10: T.durMs(10, 'hyper'), k1: T.durMs(1, 'hyper'), fast: T.durMs(553, 'fast'),
      normal: T.durMs(553, 'normal'), red: T.durMs(553, 'hyper', true), p1: T.peakM(5), p2: T.peakM(20), p3: T.peakM(553),
      same: T.durMs(553, 'hyper') === GRIDNAV.flightDurationMs(553, 'hyper'), cap: PILOT.maxAlt || 12000 }; })()""")
    assert 2500 <= t['lg'] <= 4000 and t['same'], t        # contract numbers (hyper London to Glasgow about 2.9 s)
    assert t['k1'] < t['k10'] < t['lg'] < t['fast'] < t['normal'] and t['red'] == 0
    assert t['p1'] < t['p2'] <= t['p3'] <= t['cap']   # arc height follows PILOT.maxAlt (ZOOMOUT raises it to 1000 km)
    assert not errs, errs
    ctx.close()


@pytest.mark.parametrize('variant', ['integrated', 'dropin'])
def test_hyper_arc_london_to_glasgow(scratch, browser, variant):
    ctx, pg, errs = _open(browser, scratch[variant], graph=False)
    r = pg.evaluate(TRACE, [{'lat': GLASGOW[0], 'lon': GLASGOW[1], 'name': 'Glasgow'}, {'speed': 'hyper'}])
    assert r['code'] is None, r['code']
    res, tr = r['res'], r['tr']
    assert res['kind'] == 'point' and res['kv'] is None and res['arrival']['via'] == 'arc' and res['arrival']['speed'] == 'hyper'
    assert 520 < res['arrival']['distanceKm'] < 580 and 2500 <= res['arrival']['durationMs'] <= 4000
    assert 2000 < r['ms'] < 7000, r['ms']                 # flight about 2.9 s; slack for a loaded machine
    assert r['ts'] == 1                                   # time scale restored (dropin fallback)
    assert _km((r['cam']['lat'], r['cam']['lon']), GLASGOW) < 1.5
    alts = [p[3] for p in tr]
    assert max(alts) > 5000 and max(alts) > alts[0] + 3000 and max(alts) > alts[-1] + 3000   # climbs and dives
    mid = tr[len(tr) // 2][4]                              # heading turned to the course (~330 deg)
    assert abs((mid - 330 + 540) % 360 - 180) < 25, mid
    sp = [_km(tr[i][1:3], tr[i + 1][1:3]) / max(1e-3, (tr[i + 1][0] - tr[i][0]) / 1000) for i in range(len(tr) - 1)]
    n = len(sp); assert n > 10                             # ease in / ease out
    med = lambda xs: sorted(xs)[len(xs) // 2]              # medians: a stalled frame on a loaded machine is one spike
    top, w = sorted(sp)[int(n * 0.9)], max(3, n // 12)
    assert med(sp[:w]) < 0.4 * top and med(sp[-w:]) < 0.4 * top, (sp[:w], sp[-w:], top)
    assert not errs, errs
    ctx.close()


def test_abort_on_touch(scratch, browser):
    ctx, pg, errs = _open(browser, scratch['dropin'], graph=False)
    pg.evaluate("window._ev = []; gridatlas.on('navigate:abort', d => window._ev.push(d.reason)); 0")
    pg.evaluate(f"window._hj = gridatlas.navigate({{ lat: {GLASGOW[0]}, lon: {GLASGOW[1]} }}, {{ speed: 'normal' }}).then(r => 'arrived', e => e.code); 0")
    pg.wait_for_timeout(900)
    assert pg.evaluate('PILOT.hyperjump.busy()')
    pg.touchscreen.tap(195, 420)
    assert pg.evaluate('window._hj') == 'ABORTED'
    assert pg.evaluate('window._ev') == ['user']
    assert not pg.evaluate('PILOT.hyperjump.busy()') and pg.evaluate('PILOT._timeScale') == 1
    assert pg.evaluate('PILOT.debug().flight') is None
    c = pg.evaluate('PILOT.camLL()'); assert _km((c['lat'], c['lon']), GLASGOW) > 50   # stays where it is
    assert not errs, errs
    ctx.close()


def test_reduced_motion_is_a_cut_with_fade(scratch, browser):
    ctx, pg, errs = _open(browser, scratch['integrated'], reduced=True, graph=False)
    r = pg.evaluate(TRACE, [f'{GLASGOW[0]}, {GLASGOW[1]}', {'speed': 'hyper'}])
    assert r['code'] is None and r['ms'] < 800 and r['res']['arrival']['durationMs'] == 0, r['code']
    assert _km((r['cam']['lat'], r['cam']['lon']), GLASGOW) < 1.5
    assert pg.evaluate("!!document.getElementById('p-hj-fade')")
    assert pg.evaluate("(() => { let sync = true; const p = gridatlas.navigate({lat: 55.9, lon: -4.2}).then(() => sync); sync = false; return p; })()") is False
    pg.wait_for_timeout(500)
    assert float(pg.evaluate("getComputedStyle(document.getElementById('p-hj-fade')).opacity")) < 0.05
    assert not errs, errs
    ctx.close()


def test_network_hops_and_step(scratch, browser):
    ctx, pg, errs = _open(browser, scratch['integrated'])
    pg.wait_for_function('PILOT.graph.ready', timeout=20000)
    elstree, harker = _nid(pg, 'Elstree', 400), _nid(pg, 'Harker', 400)
    assert elstree and harker, (elstree, harker)
    pg.evaluate(f"gridatlas.navigate('{elstree}', {{ instant: true }})")
    pg.evaluate("window._hops = []; window._seq = []; gridatlas.on('navigate:hop', d => window._hops.push(d.record));"
                "gridatlas.on('navigate:start', d => window._seq.push(['start', d.seq])); gridatlas.on('navigate:arrive', d => window._seq.push(['arrive', d.seq])); 0")
    r = pg.evaluate(TRACE, [harker, {'speed': 'hyper', 'via': 'network'}])
    assert r['code'] is None, r['code']
    res = r['res']
    assert res['id'] == harker and res['kv'] == 400 and res['arrival']['via'] == 'network'
    assert list(res.keys())[:8] == ['id', 'name', 'kind', 'kv', 'lat', 'lon', 'neighbours', 'source']
    hops = pg.evaluate('window._hops')
    assert 1 <= len(hops) <= 15 and all(h['kind'] == 'substation' for h in hops)
    lats = [h['lat'] for h in hops]; assert lats[0] < lats[-1]   # heading north along the network
    seq = pg.evaluate('window._seq'); assert seq[-2][0] == 'start' and seq[-1] == ['arrive', seq[-2][1]]
    assert r['ms'] < 25000
    # no reader of the shared address ships yet (PILOT.fuse absent): the default writes nothing (R7 item 1)
    assert pg.evaluate("location.search").find('node=') < 0 or pg.evaluate("!!PILOT.fuse")
    assert pg.evaluate("gridatlas.here().id") == harker
    # on a node: the see-through buttons show; '.' steps to the neighbour ahead, ',' to the one behind
    assert pg.evaluate("!document.getElementById('p-hj').hidden")
    nb = pg.evaluate("gridatlas.here().neighbours")
    pg.keyboard.press('.')
    pg.wait_for_function(f"!PILOT.hyperjump.busy() && gridatlas.here() && gridatlas.here().id !== '{harker}'", timeout=15000)
    a = pg.evaluate("gridatlas.here().id"); assert a in nb
    pg.keyboard.press(',')
    pg.wait_for_function(f"!PILOT.hyperjump.busy() && gridatlas.here() && gridatlas.here().id !== '{a}'", timeout=15000)
    assert pg.evaluate("gridatlas.here().id") == harker      # back the way we came
    keys = pg.evaluate("PILOT.keys().filter(k => k.owner === 'hyperjump').map(k => k.keys.join(''))")
    assert keys == ['.>', ',<'] and pg.evaluate('PILOT.keys.conflicts().length') == 0
    b = pg.locator('#p-hj .p-hj-next').bounding_box(); assert b['width'] >= 44 and b['height'] >= 44
    url = pg.evaluate('gridatlas.handoff()')
    d = pg.evaluate('(u) => GRIDNAV.decodeParams(new URL(u).search)', url)
    assert url.startswith('https://gridatlas.globalgrid2050.com/') and d['node'] == harker and d['failures'] == [] and d['mode'] == 'highway'
    assert not errs, errs
    ctx.close()


def test_contract_conformance(scratch, browser):
    ctx, pg, errs = _open(browser, scratch['integrated'])
    pg.wait_for_function('PILOT.graph.ready', timeout=20000)
    assert pg.evaluate("typeof gridatlas.navigate === 'function' && PILOT.gridatlas === window.gridatlas && gridatlas.version === '1' && gridatlas.app === 'pilot' && gridatlas.core === GRIDNAV")
    pg.evaluate("window._st = 0; gridatlas.on('navigate:start', () => window._st++); window._win = 0; addEventListener('gridatlas:navigate:arrive', () => window._win++); 0")
    c0 = pg.evaluate('PILOT.camLL()')
    assert pg.evaluate("gridatlas.navigate('sub:does-not-exist').then(() => 'ok', e => e.name + ' ' + e.code)") == 'NavigateError UNKNOWN_TARGET'
    c1 = pg.evaluate('PILOT.camLL()'); assert pg.evaluate('window._st') == 0 and abs(c0['lat'] - c1['lat']) < 1e-9
    for t in ("{lat: 51.5, lon: -0.1}", "'TQ 30 80'", "'530000, 180000'"):
        k = pg.evaluate(f"gridatlas.navigate({t}, {{ speed: 'hyper' }}).then(r => r.kind, e => e.code)")
        assert k == 'point', (t, k)
    assert pg.evaluate('window._win') == 3
    assert pg.evaluate("gridatlas.navigate('SW1A 1AA').then(() => 'ok', e => e.code)") == 'UNAVAILABLE'   # offline postcode
    assert pg.evaluate("gridatlas.navigate('', {}).then(() => 'ok', e => e.code)") == 'BAD_TARGET'
    codes = pg.evaluate("""(async () => { const ab = []; gridatlas.on('navigate:abort', d => ab.push(d.reason));
      const a = gridatlas.navigate({ lat: 55.86, lon: -4.25 }).then(() => 'ok', e => e.code);
      await new Promise(r => setTimeout(r, 300)); const b = gridatlas.navigate({ lat: 53.48, lon: -2.24 }, { speed: 'hyper' }).then(() => 'ok', e => e.code);
      return [await a, await b, ab]; })()""")
    assert codes == ['ABORTED', 'ok', ['superseded']], codes
    sig = pg.evaluate("""(async () => { const c = new AbortController(); const p = gridatlas.navigate({ lat: 55.86, lon: -4.25 }, { signal: c.signal }).then(() => 'ok', e => e.code);
      await new Promise(r => setTimeout(r, 300)); c.abort(); return p; })()""")
    assert sig == 'ABORTED'
    # no graph: network falls back to the arc and says so; step reports NOT_READY
    pg.evaluate('PILOT.graph = null')
    r = pg.evaluate("gridatlas.navigate('NS 590 650', { speed: 'hyper', via: 'network' }).then(r => r.arrival)")
    assert r['via'] == 'arc' and r['note'] == 'network path unknown'
    assert pg.evaluate("gridatlas.step(1).then(() => 'ok', e => e.code)") == 'NOT_READY'
    assert pg.evaluate("document.getElementById('p-hj').hidden")
    assert not errs, errs
    ctx.close()


def test_module_shell_contract():
    """The theme's static rules for a module (test_pilot_static.py module contract), checked on this file alone."""
    import re
    js = (MOD / 'pilot-hyperjump.js').read_text(encoding='utf-8')
    body = re.sub(r'/\*.*?\*/', '', js, flags=re.S)
    assert re.match(r"\(function\s*\(\)\s*\{", body.lstrip())
    reg = re.search(r"\.module\(\s*'hyperjump'", body); guard = re.search(r'if\s*\(\s*!\s*P\s*\)\s*return', body)
    assert reg and guard and guard.start() < reg.start()
    assert 'eval(' not in body and 'document.write' not in body and 'fetch(' not in body
    assert '6371' not in js                                  # one earth model: PILOT.dist (R = 6378.137 km)
    assert not re.search(r'\b(god|holy|bless|pray|heaven|divine|sacred|miracle)\w*', js, re.I)
