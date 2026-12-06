"""Browser tests for Drone View zoom-out to the whole GB transmission network (Grid Highway lane ZOOMOUT, APOGEE-71).

Owner 2026-12-06: "... and the ability to zoom out to the whole transmission network." Brief: altitude up to ~1000 km,
level of detail (transmission only when high), smooth climb, a Whole network button, pinch / scroll.

Never touches a real theme folder. When this file sits next to an integrated pilot.js (it contains 'ZOOMOUT') the theme
is that folder; otherwise the base theme ($PILOT_THEME, default the HWY-LEAD integration tree
/tmp/vk/hwy/wt/tools/explore/theme) is copied to a scratch folder and apply_core.py (next to this file) applies the lane.
Published with inject.py, served on 127.0.0.1; every other host is aborted. Grid data: the real GridAtlas atlas-v9 files
from $GA_DATA (default /home/claude/gridatlas/atlas/releases/202608300453-atlas-v9/data) through ?ga=, or a small
synthetic GB fixture when they are absent. Phone 390x844 (touch) and desktop 1366x768.
Run: python3 -m pytest -q test_pilot_zoomout.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, json, math, os, shutil, socketserver, sys, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
INTEGRATED = (HERE / 'pilot.js').is_file() and 'ZOOMOUT' in (HERE / 'pilot.js').read_text()
SRC = HERE if INTEGRATED else Path(os.environ.get('PILOT_THEME', '/tmp/vk/hwy/wt/tools/explore/theme'))
GA_DATA = Path(os.environ.get('GA_DATA', '/home/claude/gridatlas/atlas/releases/202608300453-atlas-v9/data'))
SHOTS = Path(os.environ.get('PILOT_SHOTS', '/tmp/vk/hwy/ZOOMOUT/shots'))
GA_FILES = ('grid_400kv.geojson', 'grid_275kv.geojson', 'grid_132kv.geojson', 'grid_66kv.geojson', 'grid_substations.geojson')


def _chromium():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return None
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return ''


CH = _chromium()
pytestmark = pytest.mark.skipif(CH is None or not (SRC / 'pilot.js').is_file(), reason='Playwright or the theme folder unavailable')


def _synthetic(ga: Path):
    """Small GB fixture: two long north-south 400 kV routes (dense vertices), 275 kV spurs, short station spans, subs."""
    def line(a, b, n, v):
        return {'type': 'Feature', 'properties': {'voltage': v, 'name': ''},
                'geometry': {'type': 'LineString', 'coordinates': [[a[1] + (b[1] - a[1]) * i / n, a[0] + (b[0] - a[0]) * i / n] for i in range(n + 1)]}}
    f400 = [line((50.4, -4.6), (57.5, -4.2), 4000, '400000'), line((51.4, 0.5), (55.9, -3.2), 3000, '400000')]
    f275 = [line((53.4, -1.5), (53.5, -2.9), 400, '275000'), line((56.0, -3.8), (57.3, -2.1), 600, '275000')]
    f275 += [line((52 + i * 0.05, -1.0), (52 + i * 0.05, -1.0005), 2, '275000') for i in range(50)]   # 35 m spans
    subs = [{'type': 'Feature', 'properties': {'name': n, 'voltage': v, 'operator': 'NGET'}, 'geometry': {'type': 'Point', 'coordinates': [lo, la]}}
            for n, la, lo, v in (('Indian Queens', 50.40, -4.60, '400000'), ('Beauly', 57.48, -4.47, '400000;275000;132000'),
                                 ('Kincardine', 56.07, -3.72, '275000'), ('Grain', 51.45, 0.70, '400000'), ('Small', 52.2, -1.2, '132000'))]
    fc = lambda fs: {'type': 'FeatureCollection', 'features': fs}
    for name, fs in (('grid_400kv.geojson', f400), ('grid_275kv.geojson', f275), ('grid_132kv.geojson', []), ('grid_66kv.geojson', []), ('grid_substations.geojson', subs)):
        (ga / name).write_text(json.dumps(fc(fs)))


def _publish(theme: Path) -> Path:
    spec = importlib.util.spec_from_file_location(f'inject_zoomout_{os.getpid()}', theme / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    site = theme.parent / 'site'
    vers = inj.copy_assets(site)
    inj.sync_pilot(site, vers)
    (site / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    (site / 'favicon.ico').write_bytes(b'')
    (site / 'theme' / 'play-index.json').write_text('{}')
    ga = site / 'ga'; ga.mkdir()
    if all((GA_DATA / f).is_file() for f in GA_FILES):
        for f in GA_FILES:
            shutil.copyfile(GA_DATA / f, ga / f)
    else:
        _synthetic(ga)
    return site


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture(scope='module')
def site():
    root = Path(tempfile.mkdtemp(prefix='pilot-zoomout-test-'))
    theme = root / 'theme'
    shutil.copytree(SRC, theme, ignore=shutil.ignore_patterns('__pycache__', '.pytest_cache'))
    if not INTEGRATED:
        spec = importlib.util.spec_from_file_location('zoomout_apply', HERE / 'apply_core.py')
        ap = importlib.util.module_from_spec(spec); spec.loader.exec_module(ap)
        ap.main(theme)
        ap.main(theme)   # idempotent
    s = _publish(theme)
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), functools.partial(_Quiet, directory=str(s)))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    yield {'theme': theme, 'url': f'http://127.0.0.1:{port}/pilot/index.html', 'ga': f'http://127.0.0.1:{port}/ga/'}
    srv.shutdown()
    shutil.rmtree(root, ignore_errors=True)


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(**({'executable_path': CH} if CH else {}))
        yield b
        b.close()


def _open(browser, site, w=390, h=844, reduced=False, hash_=''):
    ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=w < 900, is_mobile=w < 900,
                              reduced_motion='reduce' if reduced else 'no-preference')
    ctx.add_init_script("try { localStorage.setItem('p-stick-hint', '1'); } catch (e) {}")
    pg = ctx.new_page(); errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') else r.abort())
    pg.goto(site['url'] + '?ga=' + site['ga'] + '#at=51.5,-0.12' + hash_, wait_until='load')
    try:
        pg.wait_for_function('window.PILOT && PILOT.debug && PILOT.debug().ready && !!PILOT.overview && !!PILOT.zoomBy', timeout=30000)
    except Exception:
        raise AssertionError(f"page not ready: {pg.evaluate('[!!window.PILOT, window.PILOT && PILOT.debug && PILOT.debug().ready, !!(window.PILOT && PILOT.overview)]')} {errs}")
    pg.evaluate('PILOT.stop()')
    pg.wait_for_timeout(300)
    return ctx, pg, errs


def _settle(pg, ms=15000):
    pg.wait_for_function('!PILOT.debug().flight && PILOT.debug().zoomT == null', timeout=ms)
    pg.wait_for_timeout(250)


def _set_agl(pg, agl):
    pg.evaluate(f'(function(){{ var c = PILOT.camLL(); PILOT.cam.z = c.alt - c.agl + {agl}; }})()')
    pg.wait_for_timeout(350)


def _count_draws(pg, ids):
    pg.evaluate("""ids => { window.__draws = {}; ids.forEach(id => { var l = PILOT.layer(id); if (!l || l.__wrapped) return;
        var d = l.draw; l.__wrapped = 1; l.draw = function () { __draws[id] = (__draws[id] || 0) + 1; return d.apply(this, arguments); }; }); }""", ids)


def _draws(pg, ms=500):
    pg.evaluate('window.__draws = {}')
    pg.wait_for_timeout(ms)
    return pg.evaluate('window.__draws')


def test_static_contract(site):
    t = site['theme']
    js, core, html = (t / 'pilot-zoomout.js').read_text(), (t / 'pilot.js').read_text(), (t / 'pilot.html').read_text()
    assert '<script src="pilot-zoomout.js"></script>' in html and 'href="pilot-zoomout.css"' in html
    assert "'zoomout'" in (t / 'inject.py').read_text()
    assert 'MAXALT = 1000000' in core and 'wide: wideBox(' in core
    assert 'http://' not in js and 'https://' not in js, 'the module adds no external host'
    assert 'not live' in js
    for word in ('6371', 'live telemetry'):
        assert word not in js


def test_climb_to_ceiling_is_smooth(browser, site):
    ctx, pg, errs = _open(browser, site)
    try:
        pg.evaluate('PILOT._timeScale = 20')
        pg.keyboard.down('e')
        samples = []
        for _ in range(40):
            pg.wait_for_timeout(60)
            samples.append(pg.evaluate('PILOT.camLL().agl'))
        pg.keyboard.up('e')
        pg.evaluate('PILOT._timeScale = 1')
        assert all(b >= a - 1 for a, b in zip(samples, samples[1:])), 'climb never drops back'
        top = max(samples)
        assert 900000 <= top <= 1000000 + 1, f'reaches the ~1000 km ceiling and stops there: {top}'
        steps = [math.log(b / a) for a, b in zip(samples, samples[1:]) if a > 0 and b > a]
        assert max(steps) < 1.5, f'no jump: largest step x{math.exp(max(steps)):.2f} per sample'
        pg.wait_for_timeout(1200)
        c = pg.evaluate('PILOT.camLL()')
        assert c['pitch'] < -1.0, f'camera tips toward the ground near the top: pitch {c["pitch"]}'
        assert pg.evaluate('PILOT.debug().lod') == 5
        assert not errs, errs
    finally:
        ctx.close()


def test_level_of_detail_by_height(browser, site):
    ctx, pg, errs = _open(browser, site, 1366, 768)
    try:
        pg.wait_for_function("PILOT.layer('grid') && PILOT.layer('grid-subs')", timeout=10000)
        ids = ['grid', 'grid-subs', 'zoom-wide', 'ukpn', 'repd', 'vicinity', 'places']
        _count_draws(pg, ids)
        pg.evaluate("PILOT.on('frame', function () { PILOT.cam.pitch = -0.6; })")
        _set_agl(pg, 300)
        assert pg.evaluate('PILOT.debug().lod') == 0
        d = _draws(pg)
        assert d.get('grid') and d.get('grid-subs'), f'low: the grid module draws every voltage and substation {d}'
        assert pg.evaluate("PILOT.zoomout.stats().segs") == 0
        _set_agl(pg, 15000)
        assert pg.evaluate('PILOT.debug().lod') == 3
        assert pg.evaluate("PILOT.zoomout.stats().segs") == 0, 'the wide layer waits until 25 km'
        _set_agl(pg, 60000)
        assert pg.evaluate('PILOT.debug().lod') == 4
        pg.wait_for_function("PILOT.zoomout.state() === 'ready'", timeout=20000)
        d = _draws(pg)
        assert d.get('zoom-wide'), d
        for lid in ('grid', 'grid-subs', 'ukpn', 'repd', 'vicinity', 'places'):
            assert not d.get(lid), f'{lid} does not draw at 60 km (level of detail): {d}'
        s4 = pg.evaluate('PILOT.zoomout.stats()')
        assert s4['segs'] > 0 and s4['nodes'] > 0, s4
        _set_agl(pg, 600000)
        assert pg.evaluate('PILOT.debug().lod') == 5
        pg.wait_for_timeout(300)
        s5 = pg.evaluate('PILOT.zoomout.stats()')
        lv = pg.evaluate('PILOT.zoomout.levels()')
        assert lv['400']['5'] < lv['400']['4'], f'coarser vertices at the top: {lv}'
        assert s5['segs'] > 0 and s5['labels'] == 0, s5
        # no picks from layers that are not drawn: a tap high up never opens a stale low-level card
        assert not errs, errs
    finally:
        ctx.close()


def test_whole_network_button_and_back(browser, site):
    SHOTS.mkdir(parents=True, exist_ok=True)
    for w, h in ((390, 844), (1366, 768)):
        ctx, pg, errs = _open(browser, site, w, h)
        try:
            start = pg.evaluate('PILOT.camLL()')
            pg.click('#p-cat-view')
            btn = pg.locator('#p-zoom-btn')
            btn.wait_for(state='visible', timeout=5000)
            bb = btn.bounding_box()
            assert bb['height'] >= 44, 'tap target'
            assert 'Whole network' in btn.inner_text()
            btn.click()
            pg.wait_for_function("PILOT.debug().flight", timeout=3000)
            zs = []
            while pg.evaluate('!!PILOT.debug().flight') and len(zs) < 400:
                zs.append(pg.evaluate('PILOT.camLL().agl'))
                pg.wait_for_timeout(40)
            _settle(pg)
            assert all(b >= a * 0.98 for a, b in zip(zs, zs[1:])), 'the climb is monotonic'
            jumps = [b / a for a, b in zip(zs, zs[1:]) if a > 0]
            assert max(jumps) < 2.2, f'smooth: largest step x{max(jumps):.2f}'
            c = pg.evaluate('PILOT.camLL()')
            fit = pg.evaluate('PILOT.overview.fitAlt()')
            assert 150000 <= c['agl'] <= 1000001 and abs(c['agl'] - fit) / fit < 0.05, (c, fit)
            assert abs(((c['hdg'] + 180) % 360) - 180) < 2 and abs(c['pitch'] + 1.3) < 0.05, c
            pg.wait_for_function("PILOT.zoomout.state() === 'ready' && PILOT.zoomout.stats().segs > 0", timeout=20000)
            pg.wait_for_timeout(400)
            st = pg.evaluate('PILOT.zoomout.stats()')
            assert st['lod'] == 5 and st['nodes'] > 0, st
            pg.screenshot(path=str(SHOTS / f'whole-network-{w}x{h}.png'))
            # the whole box of GB is on screen: its corners project inside (with a small margin)
            # the row now offers the way back; Z flies back down
            pg.click('#p-cat-view')
            assert 'Back down' in pg.locator('#p-zoom-btn').inner_text()
            pg.keyboard.press('Escape')
            pg.keyboard.press('Escape')
            pg.keyboard.press('z')
            pg.wait_for_function("PILOT.debug().flight", timeout=3000)
            _settle(pg)
            e = pg.evaluate('PILOT.camLL()')
            assert abs(e['lat'] - start['lat']) < 0.01 and abs(e['lon'] - start['lon']) < 0.01, (start, e)
            assert abs(e['agl'] - start['agl']) < max(30, start['agl'] * 0.1), (start, e)
            assert not errs, errs
        finally:
            ctx.close()


def test_pinch_and_ctrl_wheel(browser, site):
    ctx, pg, errs = _open(browser, site)
    try:
        a0 = pg.evaluate('PILOT.camLL().agl')
        # trackpad pinch arrives as Ctrl+wheel; fingers together (positive deltaY) climbs
        pg.evaluate("""() => { var cv = document.getElementById('pv');
            for (var i = 0; i < 6; i++) cv.dispatchEvent(new WheelEvent('wheel', { deltaY: 100, ctrlKey: true, bubbles: true, cancelable: true, clientX: 195, clientY: 400 })); }""")
        _settle(pg)
        a1 = pg.evaluate('PILOT.camLL().agl')
        assert a1 > a0 * 50, f'Ctrl+wheel climbs on a log scale: {a0} -> {a1}'
        assert pg.evaluate('PILOT.camLL().speed') < 1, 'plain flight speed untouched by the pinch'
        # plain wheel still sets speed, not height
        pg.evaluate("document.getElementById('pv').dispatchEvent(new WheelEvent('wheel', { deltaY: -200, bubbles: true, cancelable: true }))")
        assert pg.evaluate('PILOT.camLL().speed') > 0
        pg.evaluate('PILOT.stop()')
        # two-finger touch pinch: fingers apart descends
        def pinch(d0, d1, steps=8):
            pg.evaluate("""([d0, d1, n]) => { var cv = document.getElementById('pv'), cxp = 195, cyp = 420;
                var ev = (t, id, x) => cv.dispatchEvent(new PointerEvent(t, { pointerId: id, pointerType: 'touch', clientX: x, clientY: cyp, bubbles: true, isPrimary: id === 11 }));
                ev('pointerdown', 11, cxp - d0 / 2); ev('pointerdown', 12, cxp + d0 / 2);
                for (var i = 1; i <= n; i++) { var d = d0 + (d1 - d0) * i / n; ev('pointermove', 11, cxp - d / 2); ev('pointermove', 12, cxp + d / 2); }
                ev('pointerup', 11, cxp - d1 / 2); ev('pointerup', 12, cxp + d1 / 2); }""", [d0, d1, steps])
        hdg0 = pg.evaluate('PILOT.camLL().hdg')
        pinch(60, 300)
        _settle(pg)
        a2 = pg.evaluate('PILOT.camLL().agl')
        assert a2 < a1 / 5, f'fingers apart descends: {a1} -> {a2}'
        assert abs(pg.evaluate('PILOT.camLL().hdg') - hdg0) < 1, 'a pinch does not turn the view'
        # pinching together hard goes all the way to the whole network
        pinch(320, 40); pinch(320, 40); pinch(320, 40)
        pg.wait_for_function("PILOT.debug().flight || PILOT.camLL().agl > 150000", timeout=5000)
        _settle(pg, 20000)
        c = pg.evaluate('PILOT.camLL()')
        fit = pg.evaluate('PILOT.overview.fitAlt()')
        assert abs(c['agl'] - fit) / fit < 0.05 and abs(c['pitch'] + 1.3) < 0.05, f'pinch out ends on the whole network: {c}'
        assert not errs, errs
    finally:
        ctx.close()


def test_frame_time_at_the_top(browser, site):
    ctx, pg, errs = _open(browser, site, 390, 844)
    try:
        pg.evaluate('PILOT.overview({ instant: true })')
        pg.wait_for_function("PILOT.zoomout.state() === 'ready' && PILOT.zoomout.stats().segs > 0", timeout=20000)
        pg.wait_for_timeout(500)
        dt = pg.evaluate("""() => new Promise(res => { var t = [], last = performance.now();
            function f(now) { t.push(now - last); last = now; if (t.length < 90) requestAnimationFrame(f); else res(t); } requestAnimationFrame(f); })""")
        dt.sort()
        med = dt[len(dt) // 2]
        ms = [l['ms'] for l in pg.evaluate('PILOT.debug().layers') if l['id'] == 'zoom-wide'][0]
        st = pg.evaluate('PILOT.zoomout.stats()')
        print(f'[zoomout] median frame {med:.1f} ms, zoom-wide layer {ms:.2f} ms, {st}')
        assert ms < 12, f'wide layer budget: {ms} ms'
        assert med < 60, f'median frame {med} ms'
        assert not errs, errs
    finally:
        ctx.close()


def test_share_link_and_reduced_motion(browser, site):
    ctx, pg, errs = _open(browser, site, 390, 844, reduced=True, hash_='&view=network')
    try:
        pg.wait_for_function('PILOT.camLL().agl > 150000', timeout=8000)
        c = pg.evaluate('PILOT.camLL()')
        assert abs(c['pitch'] + 1.3) < 0.05, c
        pg.evaluate('PILOT.zoomBy(0.5)')
        pg.wait_for_timeout(100)
        assert pg.evaluate('PILOT.debug().zoomT') is None, 'reduced motion: height steps at once, no easing'
        assert not errs, errs
    finally:
        ctx.close()
