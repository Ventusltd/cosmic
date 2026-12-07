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
WP12 (NAV-1) additions: highway:focus (one per arrival, same id as here().id; null on abort and on flying off), one
gridatlas:ready, no #p-hj pill (the jump module owns the step control; keys stay), step at a substation with unknown
connections rejects "unknown" and does not move (nearest-by-distance only as the labelled {by:'distance'} option),
gridatlas.resolver(prefix, fn), and the offline name rule (UNAVAILABLE, not UNKNOWN_TARGET). The full substation join
is served from a local GridAtlas checkout ($GRIDATLAS, default /home/claude/gridatlas) through the page's ?ga= override
for 127.0.0.1, else from a one-feature fixture.
Run: python3 -m pytest -q test_pilot_hyperjump.py   (skips without Playwright/Chromium)
"""
from __future__ import annotations

import functools, http.server, importlib.util, os, shutil, socketserver, subprocess, tempfile, threading, time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
SRC = HERE if (HERE / 'pilot.js').is_file() else Path(os.environ.get('PILOT_THEME', '/tmp/vk/hwy/wt/tools/explore/theme'))
GRIDATLAS = Path(os.environ.get('GRIDATLAS', '/home/claude/gridatlas'))
GA_REL = 'atlas/releases/202608300453-atlas-v9/data/grid_substations.geojson'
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
    ga = site / 'ga'; ga.mkdir(exist_ok=True)
    real = GRIDATLAS / GA_REL
    if real.is_file():
        shutil.copyfile(real, ga / 'grid_substations.geojson')
    else:   # one substation with no inferred link, away from the graph's nodes
        import json
        (ga / 'grid_substations.geojson').write_text(json.dumps({'type': 'FeatureCollection', 'features': [
            {'type': 'Feature', 'id': 'node/999999991', 'geometry': {'type': 'Point', 'coordinates': [-3.95, 52.35]},
             'properties': {'name': 'Fixture Unlinked', 'voltage': '33000'}}]}))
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


def _open(browser, url, reduced=False, graph=True, w=390, h=844, query='', init='', pre=None):
    ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=w < 900, is_mobile=w < 900,
                              reduced_motion='reduce' if reduced else 'no-preference')
    ctx.add_init_script("try { localStorage.setItem('p-stick-hint', '1'); } catch (e) {}" + init)
    pg = ctx.new_page(); errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') else r.abort())
    if pre:
        pre(pg)   # extra routes (B01): registered after the catch-all, so they win
    pg.goto(url + '?offline=1' + query, wait_until='load')
    pg.wait_for_function('window.PILOT && PILOT.debug && PILOT.debug().ready && PILOT.hyperjump && window.GRIDNAV', timeout=20000)
    pg.wait_for_timeout(300)
    pg.evaluate('PILOT.stop()')
    if graph == 'skip':
        pass
    elif graph:
        pg.evaluate('PILOT.graph.load().then(() => 0)')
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
    assert res['arrival']['profile'] in ('low', 'supersonic')
    assert list(res.keys())[:8] == ['id', 'name', 'kind', 'kv', 'lat', 'lon', 'neighbours', 'source']
    hops = pg.evaluate('window._hops')
    assert 1 <= len(hops) <= 15 and all(h['kind'] == 'substation' for h in hops)
    lats = [h['lat'] for h in hops]; assert lats[0] < lats[-1]   # heading north along the network
    seq = pg.evaluate('window._seq'); assert seq[-2][0] == 'start' and seq[-1] == ['arrive', seq[-2][1]]
    assert r['ms'] < 25000
    # no reader of the shared address ships yet (PILOT.fuse absent): the default writes nothing (R7 item 1)
    assert pg.evaluate("location.search").find('node=') < 0 or pg.evaluate("!!PILOT.fuse")
    pg.evaluate(f"gridatlas.navigate('{harker}', {{ instant: true, updateUrl: true }})")   # asked for: written
    assert pg.evaluate("location.search").find('node=' + harker.replace(':', '%3A')) >= 0
    assert pg.evaluate("gridatlas.here().id") == harker
    # on a node: no pill of this module's own (the jump module draws the step control); '.' steps ahead, ',' back
    assert pg.evaluate("document.querySelector('#p-hj') === null")
    nb = pg.evaluate("PILOT.graph.hops(gridatlas.here().id).map(x => x.nid)")   # B01: the substations one Next away
    pg.evaluate('PILOT._timeScale = 4')   # B01: Next is a patrol now; run it at 4x
    pg.keyboard.press('.')
    pg.wait_for_function(f"!PILOT.hyperjump.busy() && gridatlas.here() && gridatlas.here().id !== '{harker}'", timeout=30000)
    a = pg.evaluate("gridatlas.here().id"); assert a in nb
    pg.keyboard.press(',')
    pg.wait_for_function(f"!PILOT.hyperjump.busy() && gridatlas.here() && gridatlas.here().id !== '{a}'", timeout=30000)
    pg.evaluate('PILOT._timeScale = 1')
    assert pg.evaluate("gridatlas.here().id") == harker      # back the way we came
    keys = pg.evaluate("PILOT.keys().filter(k => k.owner === 'hyperjump').map(k => k.keys.join(''))")
    assert keys == ['.>', ',<'] and pg.evaluate('PILOT.keys.conflicts().length') == 0
    assert pg.evaluate("PILOT.hyperjump.controls()") is None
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
    assert pg.evaluate("document.querySelector('#p-hj') === null")
    assert not errs, errs
    ctx.close()


READY_COUNT = ";window._ready = 0; addEventListener('gridatlas:ready', function () { window._ready++; });"
FOCUS = "window._f = []; PILOT.on('highway:focus', r => window._f.push(r ? r.id : null)); 0"
GA_Q = '&ga=/ga/'
DIST_NOTE = 'nearest by distance, not a known connection'


def test_ready_focus_and_no_pill(scratch, browser):
    ctx, pg, errs = _open(browser, scratch['integrated'], init=READY_COUNT)
    pg.wait_for_function('PILOT.graph.ready', timeout=20000)
    assert pg.evaluate('window._ready') == 1 and pg.evaluate('gridatlas.ready') is True
    late = pg.evaluate("new Promise(r => { let n = 0; gridatlas.on('ready', d => { n++; setTimeout(() => r([n, d.app, d.version]), 50); }); })")
    assert late == [1, 'pilot', '1'] and pg.evaluate('window._ready') == 1
    assert pg.evaluate("document.querySelector('#p-hj') === null && document.querySelector('.p-hj-next, .p-hj-prev') === null")
    keys = pg.evaluate("PILOT.keys().filter(k => k.owner === 'hyperjump').map(k => k.keys.join(''))")
    assert keys == ['.>', ',<']
    elstree, harker = _nid(pg, 'Elstree', 400), _nid(pg, 'Harker', 400)
    pg.evaluate(FOCUS)
    rec = pg.evaluate(f"gridatlas.navigate('{elstree}', {{ instant: true }}).then(r => ({{ id: r.id }}))")
    assert pg.evaluate('window._f') == [elstree] == [rec['id']] and pg.evaluate('gridatlas.here().id') == elstree
    f = pg.evaluate('PILOT.hyperjump.focus()')
    assert f['id'] == elstree and list(f.keys()) == ['id', 'name', 'kind', 'kv', 'lat', 'lon', 'neighbours', 'source']
    # a network trip: one focus per hop, then exactly one for the arrival, the same id as here()
    pg.evaluate("window._f = []; window._hops = 0; gridatlas.on('navigate:hop', () => window._hops++); 0")
    r = pg.evaluate(f"gridatlas.navigate('{harker}', {{ speed: 'hyper', via: 'network', instant: true }}).then(r => r.id, e => e.code)")
    fs, hops = pg.evaluate('window._f'), pg.evaluate('window._hops')
    assert r == harker and fs[-1] == harker == pg.evaluate('gridatlas.here().id'), (r, fs)
    assert fs.count(harker) == 1 and len(fs) == hops + 1 and None not in fs, (fs, hops)
    # abort: focus null
    pg.evaluate("window._f = []; window._a = gridatlas.navigate({ lat: 55.86, lon: -4.25 }, { speed: 'normal' }).then(() => 'ok', e => e.code); 0")
    pg.wait_for_timeout(400)
    pg.evaluate('gridatlas.abort()')
    assert pg.evaluate('window._a') == 'ABORTED' and pg.evaluate('window._f') == [None]
    # flying off by hand after an arrival: focus null once
    pg.evaluate(f"gridatlas.navigate('{elstree}', {{ instant: true }})")
    pg.evaluate("window._f = []; PILOT.flyTo(51.0, -1.0, { instant: true, dist: 600 }); 0")
    pg.wait_for_timeout(200)
    assert pg.evaluate('window._f') == [None]
    assert not errs, errs
    ctx.close()


def test_step_unknown_at_unconnected_substation(scratch, browser):
    ctx, pg, errs = _open(browser, scratch['integrated'], query=GA_Q)
    pg.wait_for_function("PILOT.graph.ready && PILOT.graph.status.all === 'ready'", timeout=30000)
    nid = pg.evaluate("""(() => { const g = PILOT.graph;
      const n = g.nodes.filter(x => x.conn === 'unknown' && x.kind === 'substation' && x.name && x.kv === 33)
        .find(x => { const r = g.record(x.id); return r && r.neighbours === null && g.nearest(x.lat, x.lon, { graph: true }).km > 3; })
        || g.nodes.find(x => x.conn === 'unknown' && x.name);
      return n ? g.record(n.id).id : null; })()""")
    assert nid and nid.startswith('sub:'), nid
    pg.evaluate(FOCUS)
    assert pg.evaluate(f"gridatlas.navigate('{nid}', {{ instant: true }}).then(r => r.id)") == nid
    h = pg.evaluate('gridatlas.here()'); assert h['id'] == nid and h['neighbours'] is None
    assert pg.evaluate('window._f') == [nid]
    c0 = pg.evaluate('PILOT.camLL()')
    e = pg.evaluate("gridatlas.step(1).then(r => ['ok', r.id], e => [e.code, e.message])")
    assert e[0] == 'UNKNOWN_TARGET' and 'unknown' in e[1].lower(), e
    e2 = pg.evaluate("gridatlas.step(-1).then(r => ['ok', r.id], e => [e.code, e.message])")
    assert e2[0] == 'UNKNOWN_TARGET', e2
    pg.keyboard.press('.'); pg.wait_for_timeout(700)
    c1 = pg.evaluate('PILOT.camLL()')
    assert abs(c0['lat'] - c1['lat']) < 1e-9 and abs(c0['lon'] - c1['lon']) < 1e-9 and not pg.evaluate('PILOT.hyperjump.busy()')
    assert pg.evaluate('gridatlas.here().id') == nid and pg.evaluate('window._f') == [nid]
    # the explicit option: nearest by distance, and it says so
    r = pg.evaluate("gridatlas.step(1, { by: 'distance', instant: true }).then(r => r, e => ({ code: e.code }))")
    assert 'code' not in r, r
    assert r['id'] != nid and r['kind'] == 'substation' and r['arrival']['note'] == DIST_NOTE and r['arrival']['via'] == 'arc'
    # names: with the full list joined an unknown name is UNKNOWN_TARGET (looked, not there)
    assert pg.evaluate("gridatlas.navigate('Zzqx Nowhere Substation').then(() => 'ok', e => e.code)") == 'UNKNOWN_TARGET'
    # WP11 nidFor (stubbed here when it has not landed): a substation given by place arrives as its sub: record
    row = pg.evaluate(f"(() => {{ const r = PILOT.graph.record('{nid}'); return {{ lat: r.lat, lon: r.lon, name: r.name }}; }})()")
    if not pg.evaluate("typeof PILOT.graph.nidFor === 'function'"):
        pg.evaluate(f"PILOT.graph.nidFor = t => (t && Math.abs(t.lat - {row['lat']}) < 1e-7 && Math.abs(t.lon - {row['lon']}) < 1e-7) ? '{nid}' : null")
    pg.evaluate("PILOT.flyTo(51.0, -1.0, { instant: true, dist: 600 })")
    got = pg.evaluate("(row) => gridatlas.navigate(row, { instant: true }).then(r => r.id, e => e.code)", row)
    assert got == nid, got
    assert not errs, errs
    ctx.close()


def test_resolver_registry_and_offline_names(scratch, browser):
    ctx, pg, errs = _open(browser, scratch['integrated'])
    pg.wait_for_function("PILOT.graph.ready && String(PILOT.graph.status.all).indexOf('failed') === 0", timeout=30000)
    pg.evaluate("""window._calls = []; window._un = gridatlas.resolver('repd:', id => { window._calls.push(id);
      return id === 'repd:6502' ? { lat: 51.33, lon: 0.95, name: 'Cleve Hill (fixture)', kv: null } : null; }); 0""")
    r = pg.evaluate("gridatlas.navigate('repd:6502', { instant: true }).then(r => r, e => ({ code: e.code }))")
    assert r.get('id') == 'repd:6502' and r['kind'] == 'repd' and r['kv'] is None, r
    assert pg.evaluate('window._calls') == ['repd:6502'] and pg.evaluate('gridatlas.here().id') == 'repd:6502'
    assert pg.evaluate("gridatlas.navigate('repd:1').then(() => 'ok', e => e.code)") == 'UNKNOWN_TARGET'   # looked, not there
    assert pg.evaluate("gridatlas.navigate('ukpn:123').then(() => 'ok', e => e.code)") == 'UNKNOWN_TARGET'  # no resolver
    pg.evaluate("gridatlas.resolver('ukpn', () => Promise.reject(new Error('source down'))); 0")   # ; 0: Playwright calls a returned function
    assert pg.evaluate("gridatlas.navigate('ukpn:123').then(() => 'ok', e => e.code)") == 'UNAVAILABLE'      # could not look
    pg.evaluate('window._un()')
    assert pg.evaluate("gridatlas.navigate('repd:6502').then(() => 'ok', e => e.code)") == 'UNKNOWN_TARGET'
    assert pg.evaluate("(() => { try { gridatlas.resolver('pt', () => null); return 'ok'; } catch (e) { return e.name; } })()") == 'TypeError'
    assert pg.evaluate('PILOT.gridatlas.resolver === PILOT.hyperjump.resolver')
    # offline without the full substation list: a name missing from the connected graph is unknown, not absent
    e = pg.evaluate("gridatlas.navigate('Zzqx Nowhere Substation').then(() => ['ok'], e => [e.code, e.message])")
    assert e[0] == 'UNAVAILABLE' and 'unknown' in e[1].lower(), e
    assert pg.evaluate("gridatlas.navigate('Harker').then(r => r.kind, e => e.code)") in ('substation', 'AMBIGUOUS')
    # away from every node: step does not snap to the nearest node
    pg.evaluate("PILOT.flyTo(50.2, -6.9, { instant: true, dist: 600 })"); pg.wait_for_timeout(150)
    c0 = pg.evaluate('PILOT.camLL()')
    e = pg.evaluate("gridatlas.step(1).then(r => ['ok', r.id], e => [e.code, e.message])")
    assert e[0] == 'UNKNOWN_TARGET' and 'unknown' in e[1].lower(), e
    c1 = pg.evaluate('PILOT.camLL()'); assert abs(c0['lat'] - c1['lat']) < 1e-9
    assert not errs, errs
    ctx.close()


MILE_KM = 1.609344
DEG_KM = 6378.137 * 3.141592653589793 / 180


def _north(km):
    return (LONDON[0] + km / DEG_KM, LONDON[1])


def _speeds(tr):
    return [_km(tr[i][1:3], tr[i + 1][1:3]) * 1000 / max(1e-3, (tr[i + 1][0] - tr[i][0]) / 1000) for i in range(len(tr) - 1)]


def test_49_miles_is_a_low_transit(scratch, browser):
    ctx, pg, errs = _open(browser, scratch['integrated'], graph=False)
    q0 = pg.evaluate('location.search')
    a0 = pg.evaluate('PILOT.camLL().alt')
    t = _north(49 * MILE_KM)
    r = pg.evaluate(TRACE, [{'lat': t[0], 'lon': t[1], 'name': '49 miles north'}, {'speed': 'hyper'}])
    assert r['code'] is None, r['code']
    assert r['res']['arrival']['profile'] == 'low' and 77 < r['res']['arrival']['distanceKm'] < 81
    alts = [p[3] for p in r['tr']]
    assert max(alts) <= max(alts[0], alts[-1]) + 50 and max(alts) < a0 + 400, (max(alts), alts[0], alts[-1])   # no climb
    # R7: by default the address is written exactly when its reader is in the page (PILOT.fuse: pilot-fuse.js on B04's core)
    assert (pg.evaluate('location.search') != q0) == pg.evaluate('!!PILOT.fuse')
    hud = pg.evaluate("(() => { const e = document.querySelector('[data-key=hyperjump]'); return e && !e.hidden ? e.textContent : null; })()")
    assert hud and hud.startswith(r['res']['name']) and hud.endswith(' away') and 'km/h' not in hud, hud   # arrival: name and distance (a point is named by its coordinates)
    pg.evaluate("PILOT.flyTo(51.0, -1.0, { instant: true, dist: 600 })"); pg.wait_for_timeout(150)
    assert pg.evaluate("(document.querySelector('[data-key=hyperjump]') || {}).hidden !== false")   # flying off clears it
    assert not errs, errs
    ctx.close()


def test_51_miles_climbs_goes_supersonic_and_hovers(scratch, browser):
    ctx, pg, errs = _open(browser, scratch['integrated'], graph=False)
    t = _north(51 * MILE_KM)
    pg.evaluate("window._hud = []; window._hudT = setInterval(() => { const e = document.querySelector('[data-key=hyperjump]'); if (e && !e.hidden) window._hud.push(e.textContent); }, 100); 0")
    r = pg.evaluate(TRACE, [{'lat': t[0], 'lon': t[1], 'name': '51 miles north'}, {'speed': 'fast'}])
    pg.evaluate('clearInterval(window._hudT)')
    assert r['code'] is None, r['code']
    res, tr = r['res'], r['tr']
    assert res['arrival']['profile'] == 'supersonic' and 80.5 < res['arrival']['distanceKm'] < 84
    alts = [p[3] for p in tr]
    top = max(alts)
    assert top > alts[0] + 1000 and top > alts[-1] + 1000, (alts[0], top, alts[-1])   # climb, cruise high, drop
    n = len(tr)
    assert alts[n // 2] > 0.9 * top and alts[n // 10] < 0.9 * top and alts[-n // 10] < 0.9 * top   # cruise mid-flight, climb and drop at the ends
    sp = _speeds(tr)
    med = lambda xs: sorted(xs)[len(xs) // 2]
    mid = sp[int(n * 0.3):int(n * 0.7)]
    assert med(mid) > 1235 / 3.6, med(mid)                            # supersonic cruise (1,235 km/h)
    assert med(sp[-3:]) < 0.25 * med(mid)                              # slows into the arrival
    c1 = pg.evaluate('PILOT.camLL()')
    assert c1['speed'] == 0 and _km((c1['lat'], c1['lon']), t) < 1.5
    pg.wait_for_timeout(400)
    c2 = pg.evaluate('PILOT.camLL()')                                  # hovering: holds position and height
    assert abs(c2['lat'] - c1['lat']) < 1e-6 and abs(c2['alt'] - c1['alt']) < 1
    hud = pg.evaluate('window._hud')
    fl = [h for h in hud if 'km to go' in h]                           # in flight (the arrival line ends 'away')
    assert fl and all('HEIGHT' in h for h in fl) and all('km to go' in h or h.endswith(' away') for h in hud), hud[:3]
    assert any(h.startswith('MACH') or h.startswith('WARP') for h in hud), hud   # true speed: MACH n up to Mach 10, WARP beyond
    assert not errs, errs
    ctx.close()


# WP12B one clock: the option sets the six sheets pass to PILOT.flyTo today (call sites read from base/2)
SHEETS = {
    'subfind': "{ label: 'Sheet target', source: 'subfind', id: 's1', fast: 'auto', dist: 600, alt: 220 }",
    'goto': "{ label: 'Sheet target', source: 'goto' }",
    'repd': "{ alt: 300, dist: 700, label: 'Sheet target', source: 'repd', id: '6502', instant: false }",
    'ukpn': "{ alt: 140, dist: 260, label: 'Sheet target', source: 'ukpn', id: 'x1' }",
    'vicinity': "{ label: 'Sheet target', source: 'vicinity', id: 'v1' }",
    'grid': "{ alt: 300, dist: 700, label: 'Sheet target', source: 'grid' }",
}
SHEET_FILES = {'subfind': 'pilot-subfind.js', 'goto': 'pilot-goto.js', 'repd': 'pilot-repd.js', 'ukpn': 'pilot-ukpn.js',
               'vicinity': 'pilot-vicinity.js', 'grid': 'pilot-grid.js'}
BUS = """(() => { window._bus = {}; if (window._busOn) return 0; window._busOn = 1; ['navigate:start', 'navigate:arrive', 'navigate:abort', 'hyperjump:start', 'hyperjump:arrive'].forEach(n =>
  PILOT.on(n, d => { (window._bus[n] = window._bus[n] || []).push(d); })); return 0; })()"""
FLY = """async ([lat, lon, opts]) => {
  const tr = []; const off = PILOT.onFrame(() => { const c = PILOT.camLL(); tr.push([performance.now(), c.lat, c.lon, c.alt]); });
  const o = (new Function('return ' + opts))(); let code = null;
  const t0 = performance.now(); try { await PILOT.flyTo(lat, lon, o); } catch (e) { code = String(e && e.message || e); }
  off(); return { code, ms: performance.now() - t0, tr, cam: PILOT.camLL() };
}"""


def _counts(pg):
    return pg.evaluate("Object.fromEntries(Object.entries(window._bus).map(([k, v]) => [k, v.length]))")


def test_one_clock_sheets_take_the_navigate_time(scratch, browser):
    """Each sheet's PILOT.flyTo option set, about 300 km: the navigate profile and clock (tolerance 1.0 s wall time on a
    loaded machine; planned durations equal), above Mach 1, the four events once each on the PILOT bus."""
    ctx, pg, errs = _open(browser, scratch['integrated'], graph=False)
    t = _north(300)
    ref = pg.evaluate(TRACE, [{'lat': t[0], 'lon': t[1]}, {'speed': 'hyper'}])
    assert ref['code'] is None and ref['res']['arrival']['profile'] == 'supersonic'
    planned = pg.evaluate(f"PILOT.hyperjump._t.clockMs({ref['res']['arrival']['distanceKm']}, 'hyper')")
    for name, opts in SHEETS.items():
        pg.evaluate(f"PILOT.flyTo({LONDON[0]}, {LONDON[1]}, {{ instant: true, dist: 600, hdg: 0 }})"); pg.wait_for_timeout(100)
        pg.evaluate(BUS)
        r = pg.evaluate(FLY, [t[0], t[1], opts])
        assert r['code'] is None, (name, r['code'])
        assert abs(r['ms'] - ref['ms']) < 1000 and r['ms'] < 7000, (name, r['ms'], ref['ms'])
        assert max(_speeds(r['tr'])) > 1235 / 3.6, name
        alts = [x[3] for x in r['tr']]; assert max(alts) > alts[0] + 10000, (name, max(alts))   # climbs (H21: peak >= 10 km)
        c = _counts(pg)
        assert c == {'navigate:start': 1, 'navigate:arrive': 1, 'hyperjump:start': 1, 'hyperjump:arrive': 1}, (name, c)
        arr = pg.evaluate("window._bus['navigate:arrive'][0]")
        assert arr['arrival']['profile'] == 'supersonic' and arr['source'] == name and abs(arr['arrival']['durationMs'] - planned) <= 2, (name, arr['arrival'])
        assert abs(arr['lat'] - arr['record']['lat']) < 1e-9 and arr['record']['name'] == 'Sheet target'
        hud = pg.evaluate("(() => { const e = document.querySelector('[data-key=hyperjump]'); return e && !e.hidden ? e.textContent : null; })()")
        assert hud and hud.startswith('Sheet target') and hud.endswith(' away'), (name, hud)
    for f in SHEET_FILES.values():   # the seam covers them: each calls PILOT.flyTo at call time, never a captured copy
        assert 'P.flyTo(' in (SRC / f).read_text(encoding='utf-8'), f
    assert not errs, errs
    ctx.close()


def test_one_clock_short_legs_cancel_and_events(scratch, browser):
    ctx, pg, errs = _open(browser, scratch['integrated'])
    pg.wait_for_function('PILOT.graph.ready', timeout=20000)
    # 30 miles from a sheet: low, no climb
    t = _north(30 * MILE_KM)
    pg.evaluate(BUS)
    r = pg.evaluate(FLY, [t[0], t[1], SHEETS['subfind']])
    alts = [x[3] for x in r['tr']]
    assert r['code'] is None and max(alts) <= max(alts[0], alts[-1]) + 50, (max(alts), alts[0], alts[-1])
    assert pg.evaluate("window._bus['navigate:arrive'][0].arrival.profile") == 'low'
    # a short Fly here hop: the core's own clock, unchanged (no duration passed; 2.2 s + 0.6 s per km, 2.2 to 5 s)
    pg.evaluate("window._s = null; window._fh = PILOT.flyTo(PILOT.camLL().lat + 0.004, PILOT.camLL().lon, { label: 'Fly here', source: 'goto' }); 0")
    pg.wait_for_timeout(150)
    f = pg.evaluate('PILOT.debug().flight')
    assert f and f['arc'] is False and abs(f['s'] - 2.2 - 0.6 * (0.004 * DEG_KM - 0)) < 0.35, f   # stand-off shortens the leg a little
    pg.evaluate('window._fh')
    # cancel by stick (a press on the view): hover where it is, one abort, no arrive
    pg.evaluate(f"PILOT.flyTo({LONDON[0]}, {LONDON[1]}, {{ instant: true, dist: 600 }})"); pg.wait_for_timeout(100)
    pg.evaluate(BUS)
    g = _north(300)
    pg.evaluate(f"window._p = PILOT.flyTo({g[0]}, {g[1]}, {SHEETS['vicinity']}).then(() => 'arrived', () => 'cancelled'); 0")
    pg.wait_for_timeout(700)
    pg.touchscreen.tap(195, 420)
    assert pg.evaluate('window._p') == 'cancelled'
    c1 = pg.evaluate('PILOT.camLL()'); pg.wait_for_timeout(300); c2 = pg.evaluate('PILOT.camLL()')
    assert pg.evaluate('PILOT.debug().flight') is None and c1['speed'] == 0 and abs(c1['lat'] - c2['lat']) < 1e-6
    c = _counts(pg); assert c.get('navigate:abort') == 1 and 'navigate:arrive' not in c and 'hyperjump:arrive' not in c, c
    assert not pg.evaluate('PILOT.hyperjump.busy()')
    # navigate along the network: still one start and one arrive on the PILOT bus per jump
    elstree, harker = _nid(pg, 'Elstree', 400), _nid(pg, 'Harker', 400)
    pg.evaluate(f"gridatlas.navigate('{elstree}', {{ instant: true }})")
    pg.evaluate(BUS)
    pg.evaluate(f"gridatlas.navigate('{harker}', {{ via: 'network', instant: true }})")
    c = _counts(pg)
    assert c == {'navigate:start': 1, 'navigate:arrive': 1, 'hyperjump:start': 1, 'hyperjump:arrive': 1}, c
    # passed through untouched: instant, caller-set duration (zoom out / back down), SatNav legs
    pg.evaluate(BUS)
    pg.evaluate(f"PILOT.flyTo({LONDON[0]}, {LONDON[1]}, {{ instant: true }})")
    pg.evaluate(f"PILOT.flyTo({LONDON[0] + 0.01}, {LONDON[1]}, {{ duration: 0.5, fast: false, source: 'overview' }})")
    assert _counts(pg) == {}
    assert not errs, errs
    ctx.close()


def test_speed_readout_true_and_readable(scratch, browser):
    ctx, pg, errs = _open(browser, scratch['integrated'], graph=False)
    pg.evaluate("window._hud = []; window._tel = []; window._t = setInterval(() => { const e = document.querySelector('[data-key=hyperjump]');"
                " if (e && !e.hidden) window._hud.push(e.textContent); const m = PILOT.hyperjump.telemetry(); if (m) window._tel.push(m.speedMs); }, 100); 0")
    r = pg.evaluate(TRACE, [{'lat': GLASGOW[0], 'lon': GLASGOW[1]}, {'speed': 'hyper'}])
    pg.evaluate('clearInterval(window._t)')
    assert r['code'] is None
    hud, tel = pg.evaluate('window._hud'), pg.evaluate('window._tel')
    warp = [h for h in hud if h.startswith('WARP')]
    assert warp and all(' s left' in h and 'km to go' in h and 'HEIGHT' in h for h in warp), hud
    assert not any('km/h' in h and h.startswith('WARP') for h in hud)            # no 700,000 km/h on screen
    m = pg.evaluate('PILOT.hyperjump.telemetry()')
    assert max(tel) > 100000 / 3.6 and m['peakSpeedMs'] >= max(tel) * 0.99, (max(tel), m)   # the true number is kept
    assert not errs, errs
    ctx.close()


CHESTERFIELD = (53.22442, -1.38794)


def test_fly_here_from_the_country_view(scratch, browser):
    """Owner addendum 22, the sixth recording: from about 390 km he tapped Chesterfield Substation and pressed Fly here;
    the height stayed at 403,731 m for 16 s and more. Now: no climb, the height falls every frame, a hover over the target
    within the navigate clock for the straight-line distance (tolerance 1.5 s), and an honest (3D) speed."""
    ctx, pg, errs = _open(browser, scratch['integrated'], graph=False)
    pg.evaluate("PILOT.flyTo(52.75, -1.2, { instant: true, dist: 0, alt: 390000, pitch: -1.2, hdg: 336 })"); pg.wait_for_timeout(300)
    a0 = pg.evaluate('PILOT.camLL().alt'); assert a0 > 350000, a0
    pg.evaluate(BUS)
    pg.evaluate("window._tel = []; window._t = setInterval(() => { const m = PILOT.hyperjump.telemetry(); if (m && PILOT.hyperjump.busy()) window._tel.push([m.speedMs, m.heightM]); }, 100); 0")
    r = pg.evaluate(FLY, [CHESTERFIELD[0], CHESTERFIELD[1], "{ alt: 300, dist: 700, label: 'Chesterfield Substation', source: 'grid' }"])
    pg.evaluate('clearInterval(window._t)')
    assert r['code'] is None, r['code']
    arr = pg.evaluate("window._bus['navigate:arrive'][0]")
    planned = arr['arrival']['durationMs']
    assert arr['arrival']['profile'] == 'descend' and planned < 4000, arr['arrival']
    assert r['ms'] < planned + 1500, (r['ms'], planned)                   # seconds, not sixteen and more
    alts = [x[3] for x in r['tr']]
    assert max(alts) <= a0 + 1, (max(alts), a0)                           # never climbs
    n = len(alts); assert n > 10
    moving = sum(1 for i in range(n - 1) if alts[i + 1] < alts[i] - 0.5 or _km(r['tr'][i][1:3], r['tr'][i + 1][1:3]) > 0.001)
    assert moving >= 0.9 * (n - 1), (moving, n)                          # the picture moves the whole way
    c = r['cam']; assert c['agl'] < 1000 and c['speed'] == 0 and _km((c['lat'], c['lon']), CHESTERFIELD) < 1.5   # hover over the target
    tel = pg.evaluate('window._tel')
    sp = _speeds([[x[0], x[1], x[2], x[3]] for x in r['tr']])
    meas = [((_km(r['tr'][i][1:3], r['tr'][i + 1][1:3]) * 1000) ** 2 + (alts[i + 1] - alts[i]) ** 2) ** 0.5 / max(1e-3, (r['tr'][i + 1][0] - r['tr'][i][0]) / 1000) for i in range(n - 1)]
    assert tel and max(t[0] for t in tel) > 0.4 * max(meas), (max(t[0] for t in tel), max(meas))   # the readout counts the fall, not only the ground track
    assert not errs, errs
    ctx.close()


# ---------------------------------------------------------------- B01 (review R1 items 1 and 3; owner addendum 9)
LOVEDEAN = (50.91704, -1.03976)   # s194 in pilot-graph.json, a connected 400 kV substation
SEA = "PILOT.flyTo(50.2, -6.9, { instant: true, dist: 600 })"   # away from every node; a hand flight clears the trail
EVLOG = ("window._ev = []; ['navigate:start', 'navigate:hop', 'navigate:arrive', 'navigate:abort'].forEach(n => "
         "gridatlas.on(n, d => window._ev.push([n, performance.now(), d.record ? d.record.kind : null]))); 0")
SAMPLE = """(n) => { const g = PILOT.graph;
  const c = g.nodes.filter(x => x.kind === 'substation' && g.neighbours(x.id) && g.hops(x.id));
  const step = Math.max(1, Math.floor(c.length / n)); const out = [];
  for (let i = 0; i < c.length && out.length < n; i += step) out.push(g.record(c[i].id).id);
  return [c.length, out]; }"""
ROUND = """async (ids) => { const bad = []; let kinds = 0;
  for (const id of ids) {
    PILOT.flyTo(50.2, -6.9, { instant: true, dist: 600 });
    await gridatlas.navigate(id, { instant: true });
    window._ev = [];
    let a, b;
    try { a = await gridatlas.step(1); } catch (e) { bad.push([id, 'next', e.code, e.message]); continue; }
    const ev1 = window._ev.slice(); window._ev = [];
    try { b = await gridatlas.step(-1); } catch (e) { bad.push([id, 'prev', e.code, e.message]); continue; }
    const ev2 = window._ev.slice();
    const cnt = (ev, n) => ev.filter(x => x[0] === n).length;
    if (a.kind !== 'substation' || /^pt:/.test(a.id) || b.kind !== 'substation') bad.push([id, 'kind', a.id, b.id]);
    if (gridatlas.here().id !== id) bad.push([id, 'back', gridatlas.here().id]);
    if (cnt(ev1, 'navigate:arrive') !== 1 || cnt(ev1, 'navigate:hop') !== 0 || cnt(ev2, 'navigate:arrive') !== 1 || cnt(ev2, 'navigate:hop') !== 0)
      bad.push([id, 'events', ev1.map(x => x[0]), ev2.map(x => x[0])]);
    kinds++;
  }
  return { bad, done: kinds }; }"""


def test_b01_next_lands_on_substations_and_previous_returns(scratch, browser):
    ctx, pg, errs = _open(browser, scratch['integrated'], reduced=True)
    pg.wait_for_function('PILOT.graph.ready', timeout=20000)
    assert pg.evaluate('PILOT.hyperjump.trail().length') == 0
    pg.evaluate(EVLOG)
    n, ids = pg.evaluate(SAMPLE, 50)
    assert n == 1497 and len(ids) == 50
    # trail: 0 at load, 1 after one step
    pg.evaluate(SEA); pg.wait_for_timeout(50)
    pg.evaluate(f"gridatlas.navigate('{ids[0]}', {{ instant: true }}).then(() => 0)")
    assert pg.evaluate('PILOT.hyperjump.trail().length') == 0
    pg.evaluate('gridatlas.step(1).then(() => 0)')
    assert pg.evaluate('PILOT.hyperjump.trail()') == [ids[0]]
    r = pg.evaluate(ROUND, ids)
    assert r['bad'] == [] and r['done'] == 50, r['bad'][:5]
    # a degree-1 substation reached from its only neighbour: Next says the line ends and the camera stays
    xy = pg.evaluate("""(() => { const g = PILOT.graph;
      for (const x of g.nodes) { if (x.kind !== 'substation') continue; const h = g.hops(x.id);
        if (h && h.length === 1) { const y = h[0].node, back = g.hops(y.id) || [];
          if (back.some(z => z.id === x.id) && back.length > 1) return [g.record(x.id).id, g.record(y.id).id]; } }
      return null; })()""")
    assert xy, 'no degree-1 substation found'
    pg.evaluate(SEA); pg.wait_for_timeout(50)
    pg.evaluate(f"gridatlas.navigate('{xy[1]}', {{ instant: true }}).then(() => gridatlas.navigate('{xy[0]}', {{ instant: true }})).then(() => 0)")
    assert pg.evaluate('PILOT.hyperjump.trail()') == [xy[1]]
    c0 = pg.evaluate('PILOT.camLL()')
    e = pg.evaluate("gridatlas.step(1).then(r => ['ok', r.id], e => [e.code, e.message])")
    assert e == ['UNKNOWN_TARGET', 'Mapped line ends here; onward connection unknown.'], e
    c1 = pg.evaluate('PILOT.camLL()')
    assert abs(c0['lat'] - c1['lat']) < 1e-9 and abs(c0['lon'] - c1['lon']) < 1e-9
    assert pg.evaluate("gridatlas.step(-1).then(r => r.id)") == xy[1]   # Previous still goes back
    assert pg.evaluate('PILOT.hyperjump.trail().length') == 0
    # flying off by hand clears the trail
    pg.evaluate(f"gridatlas.step(1).then(() => 0)"); assert pg.evaluate('PILOT.hyperjump.trail().length') == 1
    pg.evaluate(SEA); pg.wait_for_timeout(50)
    assert pg.evaluate('PILOT.hyperjump.trail().length') == 0
    assert not errs, errs
    ctx.close()


PATROL = """async () => {
  const g = PILOT.graph, h = gridatlas.here(), hops = g.hops(h.id);
  const tr = []; const off = PILOT.onFrame(() => { const c = PILOT.camLL(); tr.push([c.lat, c.lon, c.agl, c.speed]); });
  window._ev = []; let r = null, code = null;
  try { r = await gridatlas.step(1); } catch (e) { code = e.code + ' ' + e.message; }
  off();
  const hop = r && hops.find(x => x.nid === r.id);
  return { r, code, ev: window._ev.map(x => [x[0], x[2]]), tr, through: hop ? hop.through.map(n => [n.lat, n.lon]) : null, km: hop ? hop.km : null }; }"""


def test_b01_next_is_a_low_patrol_and_a_touch_hands_back(scratch, browser):
    ctx, pg, errs = _open(browser, scratch['integrated'])
    pg.wait_for_function('PILOT.graph.ready', timeout=20000)
    # a start whose every hop has junctions to pass and stays under 40 km, so the test is about the patrol
    sid = pg.evaluate("""(() => { const g = PILOT.graph;
      const x = g.nodes.find(n => { if (n.kind !== 'substation') return false; const h = g.hops(n.id);
        return h && h.length >= 1 && h.every(z => z.through.length >= 2 && z.km > 4 && z.km < 40); });
      return x ? g.record(x.id).id : null; })()""")
    assert sid, 'no suitable start'
    pg.evaluate(f"gridatlas.navigate('{sid}', {{ instant: true }}).then(() => 0)")
    pg.evaluate(EVLOG)
    pg.evaluate('PILOT._timeScale = 3')
    r = pg.evaluate(PATROL)
    pg.evaluate('PILOT._timeScale = 1')
    assert r['code'] is None, r['code']
    assert r['r']['kind'] == 'substation' and r['r']['arrival']['via'] == 'network' and r['r']['arrival']['through'] == len(r['through'])
    assert [e[0] for e in r['ev']] == ['navigate:start', 'navigate:arrive'], r['ev']
    tr = r['tr']; mid = tr[len(tr) // 4: 3 * len(tr) // 4]
    assert mid and max(p[2] for p in mid) < 900, max(p[2] for p in mid)   # low: a patrol, not an arc over the country
    for t in r['through']:   # passes over the mapped junctions it walked through
        assert min(_km(t, (p[0], p[1])) for p in tr) < 2.0, t
    assert pg.evaluate('gridatlas.here().id') == r['r']['id']
    # a touch on the view mid-patrol aborts and leaves you hovering where you are
    pg.evaluate("window._p = gridatlas.step(-1).then(() => 'arrived', e => e.code); 0")
    pg.wait_for_timeout(900)
    pg.dispatch_event('#pv', 'pointerdown')
    assert pg.evaluate('window._p') == 'ABORTED'
    pg.wait_for_timeout(2500)
    assert pg.evaluate('PILOT.camLL().speed') < 5 and not pg.evaluate('PILOT.hyperjump.busy()')
    assert not errs, errs
    ctx.close()


def test_b01_first_next_needs_only_the_graph(scratch, browser):
    held = []
    def pre(pg):
        pg.route('**/ga/grid_substations.geojson', lambda rt: held.append(rt))   # never answered: the 1.2 MB list stays pending
        pg.route('**/pilot/graph.json', lambda rt: held.append(rt))               # answered below, on cue
    ctx, pg, errs = _open(browser, scratch['integrated'], reduced=True, graph='skip', query=GA_Q, pre=pre)
    pg.evaluate(f"PILOT.flyTo({LOVEDEAN[0]}, {LOVEDEAN[1]}, {{ instant: true, dist: 300 }})")
    pg.evaluate("window._t = {}; PILOT.on('graph:ready', () => window._t.graph = performance.now());"
                "gridatlas.on('navigate:start', () => { if (!window._t.start) window._t.start = performance.now(); });"
                "window._s = gridatlas.step(1).then(r => r.kind, e => e.code + ' ' + e.message); 0")
    pg.wait_for_timeout(1500)
    gj = [rt for rt in held if rt.request.url.endswith('/graph.json')]
    assert gj, 'graph.json was not requested (prewarm or step)'
    assert pg.evaluate('PILOT.graph.status.all') in ('off', 'loading')
    gj[0].continue_()
    pg.wait_for_function('window._t.start', timeout=10000)
    t = pg.evaluate('window._t')
    assert t['start'] - t['graph'] < 1000, t
    assert pg.evaluate('window._s') == 'substation'
    assert pg.evaluate('PILOT.graph.status.all') in ('off', 'loading')   # the full list was not needed: never joined, never waited for
    assert not errs, errs
    ctx.close()


def test_b01_failed_graph_says_so_and_retries(scratch, browser):
    def pre(pg):
        pg.route('**/pilot/graph.json', lambda rt: rt.fulfill(status=500, body='no'))
    ctx, pg, errs = _open(browser, scratch['integrated'], reduced=True, graph='skip', pre=pre)
    pg.evaluate(f"PILOT.flyTo({LOVEDEAN[0]}, {LOVEDEAN[1]}, {{ instant: true, dist: 300 }})")
    e = pg.evaluate("gridatlas.step(1).then(r => ['ok'], e => [e.code, e.message])")
    assert e[0] == 'UNAVAILABLE' and 'loading' not in e[1].lower() and 'could not be loaded' in e[1], e
    pg.unroute('**/pilot/graph.json')
    assert pg.evaluate("gridatlas.step(1).then(r => r.kind, e => e.code + ' ' + e.message)") == 'substation'
    errs[:] = [x for x in errs if 'graph' not in x.lower() and '500' not in x]
    assert not errs, errs
    ctx.close()


def test_b01_route_dry_run(scratch, browser):
    ctx, pg, errs = _open(browser, scratch['integrated'], query=GA_Q)
    pg.wait_for_function("PILOT.graph.ready && PILOT.graph.status.all === 'ready'", timeout=30000)
    a, b = _nid(pg, 'Sizewell', 400), _nid(pg, 'Pembroke', 400)
    assert a and b, (a, b)
    c0 = pg.evaluate('PILOT.camLL()')
    r = pg.evaluate(f"gridatlas.route('{b}', {{ from: '{a}' }})")
    km = pg.evaluate(f"PILOT.graph.path('{a}', '{b}').km")
    assert r['known'] is True and abs(r['km'] - km) < 0.001 and r['hops'] >= 1 and r['stops'][0]['id'] == a and r['stops'][-1]['id'] == b
    assert all(s['kind'] == 'substation' for s in r['stops']) and len(r['coords']) >= len(r['stops'])
    unk = pg.evaluate("""(() => { const g = PILOT.graph; const n = g.nodes.find(x => x.conn === 'unknown' && x.kind === 'substation'); return g.record(n.id).id; })()""")
    u = pg.evaluate(f"gridatlas.route('{unk}', {{ from: '{a}' }})")
    assert u['known'] is False and 'unknown' in u['why']
    c1 = pg.evaluate('PILOT.camLL()')
    assert abs(c0['lat'] - c1['lat']) < 1e-9 and abs(c0['lon'] - c1['lon']) < 1e-9 and not pg.evaluate('PILOT.hyperjump.busy()')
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
    assert "id = 'p-hj'" not in body and '.p-hj-next' not in body   # one step control: the jump module's
    assert 'gridatlas:ready' in body and "'highway:focus'" in body
    assert len(re.findall(r'80\.467', body)) == 1 and 'LONG_LEG_KM' in body   # one named 50 mile threshold
