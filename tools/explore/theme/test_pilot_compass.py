"""Drone View compass (theme/pilot-compass.js, HWY lane COMPASS, BEARING-29).

1. Verbatim: every vendored block equals the pinned GridAtlas blob (ES modules: only 'export ' removed and import /
   re-export lines turned into one 'const {..}' line; dock and compass ranges: no change at all); file is current.
2. Node: SatNav maths through the vendored copy (R = 6378.137 km), tape marks, bearing bug.
3. Browser (Playwright, ?offline=1, fake geolocation): nothing asks for location on load; the canvas tape draws; the GO
   sheet holds My location / Compass; denied reads 'Location unknown'; a granted fix flies there and draws the ring;
   a jump sets the target bearing.
Works in /tmp/vk/hwy/COMPASS (lane) or in tools/explore/theme (after integration). Run: python3 -m pytest -q test_pilot_compass.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, json, os, re, shutil, socketserver, subprocess, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
THEME = HERE if (HERE / 'inject.py').exists() else Path(os.environ.get('PILOT_THEME', '/tmp/vk/hwy/wt/tools/explore/theme'))
JS = HERE / 'pilot-compass.js'
CSS = HERE / 'pilot-compass.css'
BUILDER = HERE / 'pilot_compass.py'
NODE = shutil.which('node')
CLONE = Path(os.environ.get('GRIDATLAS', '/home/claude/gridatlas'))


def _pc():
    spec = importlib.util.spec_from_file_location('pc', BUILDER); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


def _block(js: str, name: str) -> list[str]:
    return js.split(f'// >>> {name} begin\n', 1)[1].split(f'\n// <<< {name} end', 1)[0].split('\n')


# ---------------------------------------------------------------- 1. verbatim
@pytest.mark.skipif(not (CLONE / '.git').exists(), reason='GridAtlas clone unavailable')
def test_vendored_blocks_are_verbatim_and_file_is_current():
    pc = _pc(); js = JS.read_text()
    assert js == pc.build(), 'pilot-compass.js is stale: run python3 pilot_compass.py'
    for path, blob in pc.MODULES:
        assert f'{path} blob {blob}' in js
        orig = pc.source(path, blob).split('\n')
        if orig[-1] == '': orig.pop()
        got = _block(js, path)
        assert len(got) == len(orig), path
        for o, g in zip(orig, got):
            if o == g: continue
            if o.startswith('export ') and g == o[len('export '):]: continue
            assert re.match(r"^(import|export)\s*\{[^}]*\}\s*from '", o) and g.startswith('const {'), (path, o, g)
    for name, (path, blob) in pc.RANGES.items():
        assert f'{path} blob {blob}' in js
        src = pc.source(path, blob).split('\n')
        for a, b in re.findall(rf'// >>> {name} (\d+)-(\d+) begin', js):
            assert _block(js, f'{name} {a}-{b}') == src[int(a) - 1:int(b)], (name, a, b)
    # the GPS and compass entry points SatNav uses are in the verbatim ranges, not re-written glue
    assert 'navigator.geolocation.watchPosition(position => {' in '\n'.join(_block(js, 'dock 419-491'))
    assert "sensor.requestPermission(true)" in '\n'.join(_block(js, 'compass 50-80'))
    assert js.count('watchPosition(') == 1 and js.count('getCurrentPosition(') == 0, 'one location watch, SatNav\'s own'


def test_manifest_rows_present():
    man = (THEME / 'LICENSE-MANIFEST.md') if (THEME / 'LICENSE-MANIFEST.md').exists() else None
    rows = (HERE / 'LICENSE-MANIFEST.rows.md')
    text = (rows.read_text() if rows.exists() else '') + (man.read_text() if man else '')
    pc = _pc()
    for path, blob in pc.MODULES + list(pc.RANGES.values()):
        assert path in text and blob in text and pc.COMMIT in text, path


# ---------------------------------------------------------------- 2. node
@pytest.mark.skipif(not NODE, reason='node not installed')
def test_satnav_maths_and_tape_in_node(tmp_path):
    shutil.copy(JS, tmp_path); shutil.copy(THEME / 'pilot-estate.js', tmp_path)
    r = subprocess.run([NODE, '-e', """
const c=require('./pilot-compass.js'), S=c.flat, now=Date.now();
const out={
 keys:Object.keys(S),
 q:[S.fixQuality(null,now),S.fixQuality({longitude:-2,latitude:51,accuracyM:5,timestampMs:now},now),
    S.fixQuality({longitude:-2,latitude:51,accuracyM:50,timestampMs:now},now),S.fixQuality({longitude:-2,latitude:51,accuracyM:5,timestampMs:now-20000},now)],
 north:c.targetGuide({lat:51.5,lon:-0.1,hdg:0},{lat:51.6,lon:-0.1},null,now),
 right:c.targetGuide({lat:51.5,lon:-0.1,hdg:0},{lat:51.5,lon:0.1},null,now),
 here:c.targetGuide({lat:51.5,lon:-0.1,hdg:0},{lat:51.5,lon:-0.1},null,now),
 fs:S.assessFieldState({tracking:true,fix:null,now,permissionDenied:true},S.fixQuality),
 tape:c.tapeMarks(350,240,60,20), off:c.tapeMarks(0,240,60,200).bug, labels:c.tapeMarks(0,240,60).labels.map(l=>l.text),
 wmm:S.createReference().resolve({reference:'magnetic',provenance:'webkit-magnetic',degrees:10,accuracyDeg:5,timestampMs:now},
   {latitude:51.5,longitude:-0.1,accuracyM:5,timestampMs:now},now)
};
console.log(JSON.stringify(out));"""], capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    o = json.loads(r.stdout)
    for k in ('fixQuality', 'assessFieldState', 'geometry', 'relativeGuidance', 'stableLabel', 'createReference', 'createHeadingFilter', 'eligibleObservation', 'createEventClock'):
        assert k in o['keys']
    assert o['q'] == ['missing', 'usable', 'poor', 'stale']
    assert o['north']['bearingDeg'] == 0 and abs(o['north']['distanceM'] - 11131.949) < 0.01   # 0.1 deg at R = 6378137 m
    assert o['north']['label'] == 'Ahead'
    assert abs(o['right']['bearingDeg'] - 89.92) < 0.01 and o['right']['label'] == 'Right'
    assert o['here']['bearingDeg'] is None and o['here']['label'] == 'Direction uncertain'          # unknown, never zero
    assert o['fs']['gpsState'] == 'denied' and o['fs']['showMeasuredFix'] is False
    assert o['tape']['bug'] == {'rel': 30, 'off': False, 'x': 180, 'side': None}
    assert o['off']['off'] is True and o['off']['side'] == 'left'
    assert o['labels'] == ['300', '330', 'N', '030', '060']
    # London 2026: WMM2025 declination is small and positive (east), so true = magnetic + about 1-2 deg
    assert o['wmm']['reference'] == 'true' and 10.5 < o['wmm']['degrees'] < 12.5


# ---------------------------------------------------------------- 3. browser
def _chromium():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return None
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return ''


CH = _chromium()


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass
FAKE_GEO = """
(() => {
  const g = window.__geo = { mode: 'deny', calls: 0, perm: 0, cb: null };
  const fake = {
    watchPosition(ok, err) { g.calls++; g.cb = ok;
      setTimeout(() => g.mode === 'deny' ? err({ code: 1, message: 'denied' })
        : ok({ timestamp: Date.now(), coords: { latitude: 51.5007, longitude: -0.1246, accuracy: 8, heading: 45, speed: 1.2 } }), 30);
      return 7; },
    clearWatch() {}, getCurrentPosition() { g.calls++; }
  };
  Object.defineProperty(Navigator.prototype, 'geolocation', { configurable: true, get() { return fake; } });
  if (window.DeviceOrientationEvent) DeviceOrientationEvent.requestPermission = async () => { g.perm++; return 'granted'; };
})();
"""


@pytest.mark.skipif(CH is None, reason='Playwright unavailable')
def test_browser_compass_gps_and_target():
    from playwright.sync_api import sync_playwright
    tmp = Path(tempfile.mkdtemp(prefix='pilot-compass-'))
    try:
        theme = tmp / 'theme-src'
        shutil.copytree(THEME, theme, ignore=shutil.ignore_patterns('__pycache__', 'test_*', '*.md'))
        for f in (JS, CSS): shutil.copy(f, theme / f.name)
        spec = importlib.util.spec_from_file_location('inject_c', theme / 'inject.py'); inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
        site = tmp / 'site'; site.mkdir()
        vers = inj.copy_assets(site); inj.sync_pilot(site, vers)
        (site / 'index.html').write_text('<!doctype html><title>hub</title>'); (site / 'theme' / 'play-index.json').write_text('{}')
        assert 'pilot-compass.js' in (site / 'pilot' / 'index.html').read_text()
        handler = functools.partial(_Quiet, directory=str(site))
        srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), handler); srv.daemon_threads = True
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = f'http://127.0.0.1:{srv.server_address[1]}/pilot/index.html?offline=1'
        with sync_playwright() as p:
            b = p.chromium.launch(**({'executable_path': CH} if CH else {}))
            ctx = b.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True, device_scale_factor=2)
            ctx.route(re.compile(r'^https?://(?!127\.0\.0\.1).*'), lambda r: r.abort())
            ctx.add_init_script(FAKE_GEO)
            pg = ctx.new_page(); errs = []
            pg.on('pageerror', lambda e: errs.append(str(e)))
            pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'net::ERR' not in m.text and 'Failed to load resource' not in m.text else None)
            pg.goto(url, wait_until='load'); pg.wait_for_function('window.PILOT && PILOT.compass', timeout=15000); pg.wait_for_timeout(800)
            s = pg.evaluate("""() => { const cv = document.getElementById('p-cmp-tape'), t = cv.getBoundingClientRect(), s = document.querySelector('.hud-strip').getBoundingClientRect();
              const d = cv.getContext('2d').getImageData(0, 0, cv.width, cv.height).data; let lit = 0; for (let i = 3; i < d.length; i += 4) if (d[i] > 0) lit++;
              const loc = document.getElementById('p-cmp-loc');
              return { calls: __geo.calls, perm: __geo.perm, lit, inStrip: t.top >= s.top - .5 && t.bottom <= s.bottom + .5, tapeVis: getComputedStyle(document.getElementById('h-tape')).visibility,
                goCat: loc.closest('[data-p-sheet-cat]') && loc.closest('[data-p-sheet-cat]').getAttribute('data-p-sheet-cat'), you: document.getElementById('p-cmp-you').textContent,
                status: PILOT.compass.status() }; }""")
            assert s['calls'] == 0 and s['perm'] == 0, 'no location or compass request on load'
            assert s['lit'] > 200 and s['inStrip'] and s['tapeVis'] == 'hidden', s
            assert s['goCat'] == 'go', s
            assert s['you'].startswith('Location unknown'), s
            # denied -> 'Location unknown'
            pg.evaluate("document.getElementById('p-cmp-loc').click()"); pg.wait_for_timeout(300)
            st = pg.evaluate('PILOT.compass.status()')
            assert st.startswith('Location unknown · Location permission denied'), st
            # granted -> fix, ring layer, flight to you
            pg.evaluate("__geo.mode = 'ok'; document.getElementById('p-cmp-loc').click()"); pg.wait_for_timeout(600)
            g = pg.evaluate("""() => ({ fix: PILOT.compass.fix(), st: PILOT.compass.status(), btn: document.getElementById('p-cmp-loc').textContent,
              stop: document.getElementById('p-cmp-stop').hidden, layer: !!PILOT.layer('compass-you') })""")
            assert g['fix'] and abs(g['fix']['latitude'] - 51.5007) < 1e-9 and g['fix']['heading'] == 45, g
            assert g['st'].startswith('GPS 51.50070, -0.12460 ±8 m'), g
            assert g['btn'] in ('Following GPS', 'Resume follow') and g['stop'] is False and g['layer'], g
            pg.wait_for_timeout(6000)
            c = pg.evaluate('PILOT.camLL()')
            assert abs(c['lat'] - 51.5007) < 0.01 and abs(c['lon'] + 0.1246) < 0.01, c
            # device compass: permission only on the tap
            pg.evaluate("document.getElementById('p-cmp-dev').click()"); pg.wait_for_timeout(200)
            assert pg.evaluate('__geo.perm') == 1
            # a jump sets the target: bearing + distance from SatNav geometry
            pg.evaluate("document.getElementById('p-cmp-stop').click(); PILOT.flyTo(51.6, -0.1246, {label: 'Test node', instant: true})"); pg.wait_for_timeout(400)
            pg.evaluate("PILOT.flyTo(51.5007, -0.1246, {instant: true, hdg: 90, dist: 0, beacon: false, source: 'test'}).catch(()=>{})"); pg.wait_for_timeout(400)
            t = pg.evaluate("""() => ({ tgt: PILOT.compass.target(), g: PILOT.compass.guide(), row: document.getElementById('p-cmp-tgt').textContent,
              st: PILOT.compass.status() })""")
            assert t['st'].startswith('Location unknown · Location stopped'), t
            assert t['tgt'] and abs(t['tgt']['lat'] - 51.5007) < 1e-6, t   # the last flight is the target
            pg.evaluate("PILOT.compass.setTarget(51.6, -0.1246, 'Test node')"); pg.wait_for_timeout(400)
            t = pg.evaluate("() => ({ g: PILOT.compass.guide(), row: document.getElementById('p-cmp-tgt').textContent })")
            assert abs(t['g']['bearingDeg']) < 0.01 or abs(t['g']['bearingDeg'] - 360) < 0.01, t
            assert t['g']['label'] == 'Left' and 'Test node · 000° true' in t['row'], t
            if os.environ.get('COMPASS_SHOT'):
                pg.evaluate("PILOT.flyTo(51.5007, -0.1246, {instant: true, hdg: 330, dist: 0, beacon: false, source: 'test'}).catch(()=>{}); PILOT.compass.setTarget(51.6, -0.05, 'Test node')"); pg.wait_for_timeout(400)
                pg.screenshot(path=os.environ['COMPASS_SHOT'], clip={'x': 0, 'y': 0, 'width': 390, 'height': 80})
            assert not errs, errs
            b.close()
        srv.shutdown()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
