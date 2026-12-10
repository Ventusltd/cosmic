"""Drone View satellite ground (B06: review R4 items 1 and 2, review R5 item 2).

1. Node: the pure tile helpers lifted from pilot.js (centre-out window order, retry times, pause and probe).
2. Browser, 390x844, imagery and terrain served by a local fixture through an in-page image hook (300 ms a tile):
   - the first imagery request after a cold load is the tile holding the window centre (or, in the opening flight, the
     arrival's first coarse tile);
   - London to Glasgow: during the cruise pause the only requests are the arrival window and its 1-4 coarser tiles, asked
     for first (K08 coarse first); at the arrive event the coarse tiles and the tile under the crosshair are loaded and the
     arrival window is at least 80 percent loaded; a cancelled flight drops the arrival tiles still loading;
   - fine zoom blocked, parent cached: the centre is drawn from the parent (imagery, not wire);
   - star pose (900 m, pitch -0.32): at most 400 drawImage calls a frame for the ground, nothing drawn off screen;
   - after London - Glasgow - London the phone tile cache holds at most 140 tiles.
3. Browser, heal: imagery and terrain fail for the first 10 s, then work, with no reload: wire ground and the
   "Imagery offline" credit meanwhile (never black), satellite back within 45 s with the imagery credit; a tile that
   failed once is drawn after its retry; a failed terrain tile reads "unknown" with no digit, and heals on 'online'.
4. Browser, compare: the new drawSat against the base drawSat (PILOT_OLD_REF, default the newest base/<n> tag) at street, star and 5 km
   poses with every layer hidden: no more dark (seam or empty) pixels than before anywhere; mean difference under 2 percent
   at star and 5 km (same zoom as before; at 300 m the ground is sharper and wider by design); drawImage counts printed.
Survey window (owner addendum 20): z18 at 50 m, z17 at 100 m, z16 at 300 m on a phone (was z15 at all three), with a z15
ring and a camera-centred z13 cover (about 15 km); a second visit shows imagery at once and asks for no cover tile.
Run: python3 -m pytest -q -x test_pilot_tiles.py (browser parts only through /tmp/vk/build/bin/brun.sh on the build host).
"""
from __future__ import annotations

import base64, functools, http.server, importlib.util, io, json, math, os, re, shutil, socketserver, subprocess, tempfile, threading, time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
THEME = HERE if (HERE / 'inject.py').exists() else Path(os.environ.get('PILOT_THEME', '/tmp/vk/hwy/wt/tools/explore/theme'))
CORE = THEME / 'pilot.js'
NODE = shutil.which('node')
def _newest_base() -> str:
    try:
        tags = subprocess.run(['git', '-C', str(THEME), 'tag', '-l', 'base/*', '--sort=-v:refname'], capture_output=True, text=True, check=True).stdout.split()
        return tags[0] if tags else 'base/1'
    except Exception:
        return 'base/1'


OLD_REF = os.environ.get('PILOT_OLD_REF') or _newest_base()


def _fn(src: str, name: str) -> str:
    """Source of a top-level function in pilot.js, cut where its braces balance (none of these hold braces in strings)."""
    i = src.index('\n  function ' + name + '('); j = src.index('{', i); depth = 0
    for k in range(j, len(src)):
        depth += {'{': 1, '}': -1}.get(src[k], 0)
        if depth == 0:
            return src[i:k + 1] + '\n'
    raise AssertionError(name)


# ---------------------------------------------------------------- 1. node
@pytest.mark.skipif(not NODE, reason='node unavailable')
def test_tile_helpers_in_node(tmp_path):
    src = CORE.read_text()
    assert 'TILE_RETRY = [4000, 15000, 60000]' in src and 'SRC_PAUSE = 30000' in src
    assert "W.addEventListener('online', healTiles)" in src
    assert re.search(r"var cap = Wd < 600 \? 140 : 360, drop = Wd < 600 \? 50 : 120", src)
    js = ('var nowT = 0; var performance = { now: function () { return nowT; } };\n'
          'var TILE_RETRY = [4000, 15000, 60000], SRC_PAUSE = 30000;\n'
          'var orderCache = {}, orderN = 0, ZFINE = 18;\n' + _fn(src, 'clamp')
          + _fn(src, 'retryAt') + _fn(src, 'srcOpen') + _fn(src, 'tileOrder') + _fn(src, 'zFine') +
          '''
var out = {};
var L = tileOrder(10.3, 20.7, 2); out.n = L.length; out.first = L[0].slice(0, 2); out.again = tileOrder(10.31, 20.69, 2) === L;
var d = L.map(function (q) { return Math.hypot(q[0] + 0.5 - 10.25, q[1] + 0.5 - 20.75); });
out.sorted = d.every(function (v, i) { return i === 0 || v >= d[i - 1] - 1e-9; });
out.R1 = tileOrder(5.9, 5.1, 1).map(function (q) { return q[0] + '/' + q[1]; });
nowT = 1000; out.retry = [retryAt(1) - 1000, retryAt(2) - 1000, retryAt(3) - 1000, retryAt(7) - 1000];
nowT = 50000;
out.open = [srcOpen(true, 99, 8, 0, 5), srcOpen(false, 3, 8, 0, 0), srcOpen(false, 8, 8, 40000, 0), srcOpen(false, 8, 8, 10000, 0), srcOpen(false, 8, 8, 10000, 1)];
out.zoom = [15, 30, 50, 92, 100, 300, 500, 900, 5000].map(zFine);
out.before = [15, 30, 50, 92, 100, 300, 500, 900, 5000].map(function (a) { return clamp(15 - Math.round(Math.log(Math.max(1, a / 450)) / Math.LN2), 10, 15); });
console.log(JSON.stringify(out));
''')
    f = tmp_path / 't.js'; f.write_text(js)
    o = json.loads(subprocess.run([NODE, str(f)], capture_output=True, text=True, check=True).stdout)
    assert o['n'] == 25 and o['first'] == [10, 20] and o['again'] is True and o['sorted'] is True, o
    assert o['R1'][0] == '5/5' and len(o['R1']) == 9, o
    assert o['retry'] == [4000, 15000, 60000, 60000], o
    # ok or under the threshold: open; paused: closed until 30 s after the last failure, then one probe at a time
    assert o['open'] == [True, True, False, True, False], o
    # survey window (addendum 20, RELAY-1900): the zoom a phone gets low down, before -> after
    assert o['before'] == [15, 15, 15, 15, 15, 15, 15, 14, 12], o
    assert o['zoom'] == [18, 18, 18, 17, 17, 16, 15, 14, 12], o
    # terrain read (RELAY-1745 / GIFTS lift 1): unknown (null), never 0, for a missing tile; bilinear inside a tile
    js2 = ('var DZ = 12, demOK = true, asked = 0, dems = {};\n'
           'function loadDem() { asked++; }\n' + _fn(src, 'tileXY') + _fn(src, 'awsLL') + '''
var h = new Float32Array(65536); for (var j = 0; j < 256; j++) for (var i = 0; i < 256; i++) h[j * 256 + i] = 100 + i * 2;
var t = tileXY(51.5, -0.12, 12), tx = Math.floor(t[0]), ty = Math.floor(t[1]); dems[tx + '/' + ty] = { ok: true, h: h };
function at(px, py) { var n = Math.pow(2, 12), x = (tx + px / 256), y = (ty + py / 256), lon = x / n * 360 - 180, r = Math.atan(Math.sinh(Math.PI * (1 - 2 * y / n)));
  return awsLL(r * 180 / Math.PI, lon); }
var o = { a: at(10.5, 40.5), b: at(11, 40.5), c: at(11.5, 40.5), missing: at(-30, 40) };
demOK = false; o.none = awsLL(51.5, -0.12); o.asked = asked;
console.log(JSON.stringify(o));
''')
    f2 = tmp_path / 't2.js'; f2.write_text(js2)
    o2 = json.loads(subprocess.run([NODE, str(f2)], capture_output=True, text=True, check=True).stdout)
    assert abs(o2['a'] - 120) < 0.05 and abs(o2['b'] - 121) < 0.05 and abs(o2['c'] - 122) < 0.05, o2   # between pixel centres
    assert o2['missing'] is None and o2['none'] is None and o2['asked'] >= 1, o2


# ---------------------------------------------------------------- 2-4. browser
def _chromium():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return None
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return ''


CH = _chromium()
_PNG: dict = {}
MEASURE = Path(os.environ.get('PILOT_TILES_MEASURE', Path(tempfile.gettempdir()) / 'pilot-tiles-measure.json'))


def _note(key, val):
    """Print and keep the measured numbers (pytest hides stdout of passing tests): PILOT_TILES_MEASURE, default /tmp."""
    print(key, val)
    try:
        d = json.loads(MEASURE.read_text()) if MEASURE.exists() else {}
        d[key] = val; MEASURE.write_text(json.dumps(d, indent=1, default=str))
    except Exception:
        pass


def _png(key: str) -> bytes:
    """Fixture imagery: bright, never dark (min channel >= 60), a gentle gradient, 32 px lines, a hue per tile."""
    if key in _PNG:
        return _PNG[key]
    from PIL import Image, ImageDraw
    if key == 'dem':
        im = Image.new('RGB', (256, 256), (128, 50, 0))   # Terrarium: 32768 + 50 - 32768 = 50 m everywhere
    else:
        z, x, y = (int(v) for v in key.split('/'))
        if 'base' not in _PNG:
            b = Image.new('RGB', (256, 256)); px = b.load()
            for j in range(256):
                for i in range(256):
                    px[i, j] = (130 + i * 100 // 255, 90 + j * 100 // 255, 0)
            d = ImageDraw.Draw(b)
            for k in range(0, 256, 32):
                d.line([(k, 0), (k, 255)], fill=(200, 200, 0)); d.line([(0, k), (255, k)], fill=(200, 200, 0))
            _PNG['base'] = b
        r, g, _ = _PNG['base'].split()
        im = Image.merge('RGB', (r, g, Image.new('L', (256, 256), 60 + (z * 37 + x * 13 + y * 7) % 140)))
    buf = io.BytesIO(); im.save(buf, 'PNG'); _PNG[key] = buf.getvalue()
    return _PNG[key]


class _Site(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        m = re.match(r'^/tiles/(sat/(\d+/\d+/\d+)|dem)\.png', self.path)
        if not m:
            if self.path.startswith('/__nope'):
                self.send_error(503); return
            return super().do_GET()
        body = _png(m.group(2) or 'dem')
        self.send_response(200); self.send_header('Content-Type', 'image/png'); self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store'); self.end_headers(); self.wfile.write(body)


# In-page hook on HTMLImageElement.src: imagery (Esri) and terrain (AWS) URLs are logged and served from the local fixture
# after T.delay ms, or sent to a 503 when blocked. Nothing else is touched.
HOOK = r"""
(() => {
  const desc = Object.getOwnPropertyDescriptor(HTMLImageElement.prototype, 'src');
  const q = new URLSearchParams(location.search), fail = +(q.get('tilefail') || 0);
  const T = window.__tiles = { log: [], delay: +(q.get('tiledelay') || 0), block: [], failOnceAll: false, seen: {}, pending: 0, loaded: 0,
    satFailUntil: fail ? Date.now() + fail : 0, demFailUntil: fail ? Date.now() + fail : 0, first: null };
  Object.defineProperty(HTMLImageElement.prototype, 'src', { configurable: true, enumerable: true,
    get() { return desc.get.call(this); },
    set(v) {
      v = String(v);
      const m = /arcgisonline\.com\/.*\/tile\/(\d+)\/(\d+)\/(\d+)/.exec(v), d = /terrarium\/(\d+)\/(\d+)\/(\d+)\.png/.exec(v);
      if (!m && !d) return desc.set.call(this, v);
      const kind = m ? 'sat' : 'dem', key = m ? m[1] + '/' + m[3] + '/' + m[2] : d[1] + '/' + d[2] + '/' + d[3], id = kind + ':' + key;
      let pause = null, u = null;
      try { const g = window.PILOT && PILOT.debug && PILOT.debug(); pause = g ? g.imgPause : null; u = g && g.flight ? g.flight.u : null; } catch (e) {}
      if (kind === 'sat' && !T.first && window.PILOT && PILOT.tiles && PILOT.camLL) {
        const c = PILOT.camLL(), w = PILOT.tiles.window(c.lat, c.lon, c.agl, c.hdg * Math.PI / 180, c.pitch);
        T.first = { key, centre: w.z + '/' + w.list[0][0] + '/' + w.list[0][1], arrival: PILOT.tiles.arrival ? PILOT.tiles.arrival()[0] || null : null };
      }
      const once = T.failOnceAll && !T.seen[id]; T.seen[id] = (T.seen[id] || 0) + 1;
      const bad = once || (kind === 'sat' ? T.satFailUntil : T.demFailUntil) > Date.now() || T.block.some(b => new RegExp(b).test(id));
      T.log.push({ id, t: performance.now(), pause, u, bad });
      const url = bad ? '/__nope.png' : kind === 'sat' ? '/tiles/sat/' + key + '.png' : '/tiles/dem.png';
      T.pending++; const im = this, done = () => { T.pending--; im.removeEventListener('load', ok); im.removeEventListener('error', done); };
      const ok = () => { T.loaded++; done(); };
      im.addEventListener('load', ok); im.addEventListener('error', done);
      setTimeout(() => desc.set.call(im, url), T.delay);
    } });
  // drawImage spy: calls per frame (layers hidden, the ground is the only drawImage user)
  const di = CanvasRenderingContext2D.prototype.drawImage; window.__di = 0;
  CanvasRenderingContext2D.prototype.drawImage = function () { window.__di++; return di.apply(this, arguments); };
})();
"""


def _site(tmp: Path, name: str, core_js: str | None = None) -> tuple[str, socketserver.ThreadingTCPServer]:
    theme = tmp / (name + '-theme')
    shutil.copytree(THEME, theme, ignore=shutil.ignore_patterns('__pycache__', 'test_*', '*.md'))
    if core_js is not None:
        (theme / 'pilot.js').write_text(core_js)
    spec = importlib.util.spec_from_file_location('inject_' + name, theme / 'inject.py'); inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    site = tmp / name; site.mkdir()
    vers = inj.copy_assets(site); inj.sync_pilot(site, vers)
    (site / 'index.html').write_text('<!doctype html><title>hub</title>'); (site / 'theme' / 'play-index.json').write_text('{}')
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), functools.partial(_Site, directory=str(site))); srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f'http://127.0.0.1:{srv.server_address[1]}/pilot/index.html', srv


def _ctx(p):
    b = p.chromium.launch(**({'executable_path': CH} if CH else {}))
    ctx = b.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True, device_scale_factor=2)
    ctx.route(re.compile(r'^https?://(?!127\.0\.0\.1).*'), lambda r: r.abort())
    ctx.add_init_script(HOOK)
    return b, ctx


def _open(ctx, url, errs):
    pg = ctx.new_page()
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='load'); pg.wait_for_function('window.__pilot && window.PILOT && PILOT.layers', timeout=20000)   # base core has no PILOT.tiles
    pg.evaluate("PILOT.setMode('sat')")
    return pg


FRAMES = "(n) => new Promise(r => { const s = () => (--n > 0 ? requestAnimationFrame(s) : r(true)); requestAnimationFrame(s); })"


def _frames(pg, n=2):
    """Wait until the page has drawn n more frames (a condition on the page's own frame loop, not a time)."""
    return pg.evaluate(FRAMES, n)


def _until(pg, js, timeout_ms, polling=100, arg=None):
    """Wait on a page condition, at most timeout_ms; True when it held. A timeout is not raised: the check after it says what was found."""
    try:
        pg.wait_for_function(js, arg=arg, timeout=timeout_ms, polling=polling)
        return True
    except Exception:
        return False


def _settle(pg, quiet_ms=1200, timeout=25.0):
    """Wait until no imagery request has been pending for quiet_ms (and two more frames have drawn).
    The quiet time is the condition (nothing pending for that long), measured in the page and polled every 150 ms, as before."""
    ok = _until(pg, """(q) => { const now = performance.now();
        if (__tiles.pending) { window.__calm = 0; return false; }
        window.__calm = window.__calm || now; return now - window.__calm >= q; }""", int(timeout * 1000), polling=150, arg=quiet_ms)
    pg.evaluate('window.__calm = 0')
    if ok:
        _frames(pg, 2)
    return ok


def _fly_and_wait(pg, lat, lon, opts, timeout_ms=30000):
    """Start a flight without blocking on it, then wait until its promise has settled (arrived or cancelled)."""
    pg.evaluate("""([la, lo, o]) => { window.__flown = false;
        Promise.resolve(PILOT.flyTo(la, lo, o)).then(() => { window.__flown = true; }, () => { window.__flown = true; }); }""", [lat, lon, opts])
    return _until(pg, 'window.__flown === true', timeout_ms, polling=100)


HIDE = "PILOT.layers().forEach(l => PILOT.setLayerVisible(l.id, false))"
CROSS = """() => { const c = PILOT.camLL(), w = PILOT.tiles.window(c.lat, c.lon, c.agl, c.hdg * Math.PI / 180, c.pitch);
  const dd = c.agl / Math.tan(Math.max(0.05, -c.pitch)), h = c.hdg * Math.PI / 180;
  const la = c.lat + Math.cos(h) * dd / 111320, lo = c.lon + Math.sin(h) * dd / (111320 * Math.cos(c.lat * Math.PI / 180));
  const n = Math.pow(2, w.z), r = la * Math.PI / 180, x = Math.floor((lo + 180) / 360 * n), y = Math.floor((1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * n);
  const keys = w.list.map(q => w.z + '/' + q[0] + '/' + q[1]), k = Math.min(w.z, w.R > 1 ? 3 : 2);
  const coarse = [...new Set(w.list.map(q => (w.z - k) + '/' + (q[0] >> k) + '/' + (q[1] >> k)))].slice(0, 4);
  return { cross: w.z + '/' + x + '/' + y, crossState: PILOT.tiles.state(w.z, x, y), keys, coarse,
           coarseOk: coarse.filter(c => { const p = c.split('/').map(Number); return PILOT.tiles.state(p[0], p[1], p[2]) === 'ok'; }).length,
           ok: w.list.filter(q => PILOT.tiles.state(w.z, q[0], q[1]) === 'ok').length }; }"""
PIX = """() => { const cv = document.getElementById('pv'), g = cv.getContext('2d'), W = cv.width, H = cv.height;
  const d = g.getImageData(Math.round(W / 2 - 20), Math.round(H * 0.62 - 20), 40, 40).data; let r = 0, gg = 0, n = 0;
  for (let i = 0; i < d.length; i += 4) { r += d[i]; gg += d[i + 1]; n++; } return { r: r / n, g: gg / n }; }"""


@pytest.mark.skipif(CH is None, reason='Playwright unavailable')
def test_browser_arrival_prefetch_fallback_cull_cache():
    from playwright.sync_api import sync_playwright
    tmp = Path(tempfile.mkdtemp(prefix='pilot-tiles-'))
    try:
        url, srv = _site(tmp, 'site')
        errs: list = []
        with sync_playwright() as p:
            b, ctx = _ctx(p)
            pg = _open(ctx, url + '?tiledelay=300#mode=sat', errs)
            # cold load: the first imagery request is the tile holding the window centre
            pg.wait_for_function('__tiles.first', timeout=15000)
            first = pg.evaluate('__tiles.first')
            _note('first', first)
            assert first['key'] in (first['centre'], first['arrival']), first   # in the opening flight the arrival's coarse tile leads (K08)
            # London -> Glasgow (arc): arrival window during the cruise pause, loaded at the arrive event
            pg.evaluate("PILOT.flyTo(51.5072, -0.1276, { instant: true, alt: 230, hdg: 0, beacon: false })"); _settle(pg)
            pg.evaluate("""() => { __tiles.log = []; window.__arr = null;
              PILOT.on('arrive', () => { if (!window.__arr) window.__arr = (""" + CROSS + """)(); });
              PILOT.flyTo(55.8642, -4.2518, { alt: 230, hdg: 0, duration: 8, beacon: false }); }""")
            pg.wait_for_function('window.__arr', timeout=40000)
            arr = pg.evaluate('window.__arr'); log = pg.evaluate('__tiles.log')
            paused = sorted({e['id'][4:] for e in log if e['id'].startswith('sat:') and e['pause']})
            _note('arrival', ({'cross': arr['cross'], 'state': arr['crossState'], 'ok': arr['ok'], 'n': len(arr['keys']), 'paused_requests': len(paused)}))
            # since K08 the arrival tiles are asked for from the start of the flight, so the cruise may ask for none at all
            assert len(paused) <= 29 and set(paused) <= set(arr['keys']) | set(arr['coarse']), (paused, arr['keys'], arr['coarse'])
            # K08 coarse first: the 1-4 coarser tiles are asked for before the arrival window, and are loaded at arrive
            pos = {}
            for i, e in enumerate(log):
                pos.setdefault(e['id'][4:], i) if e['id'].startswith('sat:') else None
            cpos = [pos[c] for c in arr['coarse'] if c in pos]; fpos = [pos[k] for k in arr['keys'] if k in pos]
            assert 1 <= len(arr['coarse']) <= 4 and len(cpos) == len(arr['coarse']) and fpos and max(cpos) < min(fpos), (arr['coarse'], cpos, fpos)
            assert arr['coarseOk'] == len(arr['coarse']), arr
            assert arr['crossState'] == 'ok', arr
            assert arr['ok'] >= 0.8 * len(arr['keys']), arr
            # a cancel drops the arrival tiles still loading (K08); nothing is asked for before the flight starts
            pg.evaluate("__tiles.delay = 4000")
            n0 = pg.evaluate('__tiles.log.length')
            pg.evaluate("void PILOT.flyTo(55.9533, -3.1883, { alt: 230, hdg: 0, duration: 8, beacon: false })")
            # wait for the condition, not a time (a loaded host may take several frames to start the flight): at least one
            # arrival tile loading (each takes 4 s here), up to 6 s; then cancel
            STATES = '(ks) => ks.map(k => { const p = k.split("/").map(Number); return PILOT.tiles.state(p[0], p[1], p[2]); })'
            t2 = time.time()
            try:
                pg.wait_for_function("() => PILOT.tiles.arrival().some(k => { const p = k.split('/').map(Number); return PILOT.tiles.state(p[0], p[1], p[2]) === 'loading'; })", timeout=6000, polling=50)
            except Exception:
                pass
            waited = round(time.time() - t2, 2)
            keys = pg.evaluate('PILOT.tiles.arrival()')
            st = pg.evaluate(STATES, keys)
            pg.evaluate('PILOT.stop()')
            _until(pg, """(ks) => PILOT.tiles.arrival().length === 0 && ks.every(k => { const p = k.split('/').map(Number);
                return PILOT.tiles.state(p[0], p[1], p[2]) !== 'loading'; })""", 1000, polling=50, arg=keys)
            st2 = pg.evaluate('(ks) => ks.map(k => { const p = k.split("/").map(Number); return PILOT.tiles.state(p[0], p[1], p[2]); })', keys)
            _note('cancel', {'waited_s': waited, 'keys': len(keys), 'before': st.count('loading'), 'after': st2.count('loading'), 'arrival_after': pg.evaluate('PILOT.tiles.arrival().length')})
            assert keys and st.count('loading') > 0, (keys, st)
            assert st2.count('loading') == 0 and pg.evaluate('PILOT.tiles.arrival().length') == 0, st2
            pg.evaluate("__tiles.delay = 300")
            # ancestor fallback: z14 cached at 900 m, z16 blocked at 230 m over the same point
            pg.evaluate(HIDE)
            pg.evaluate("PILOT.flyTo(53.4808, -2.2426, { instant: true, alt: 900, hdg: 0, beacon: false })"); assert _settle(pg)
            assert pg.evaluate('PILOT.debug().ground.z') == 14
            pg.evaluate("__tiles.block.push('^sat:16/'); PILOT.flyTo(53.4808, -2.2426, { instant: true, alt: 230, hdg: 0, beacon: false })")
            _until(pg, "() => { const g = PILOT.debug().ground; return g.z === 16 && g.ancestor > 0 && g.drawn > 0; }", 8000)
            _frames(pg, 2)
            gd = pg.evaluate('PILOT.debug().ground'); px = pg.evaluate(PIX)
            _note('ancestor', (gd, px))
            assert gd['z'] == 16 and gd['ancestor'] > 0 and gd['drawn'] > 0, gd
            assert px['r'] > 100 and px['g'] > 60, px   # fixture imagery (r >= 130), not the wire ground (r ~ 0-10)
            pg.evaluate("__tiles.block = []")
            # star pose, all tiles loaded: the ground's drawImage calls and the cull
            pg.evaluate("PILOT.flyTo(51.5072, -0.1276, { instant: true, alt: 900, hdg: 30, pitch: -0.32, dist: 2500, beacon: false })"); assert _settle(pg)
            gd = pg.evaluate('PILOT.debug().ground')
            spy = pg.evaluate("() => new Promise(r => { const a = window.__di; let f = 0; const s = () => { if (++f < 31) requestAnimationFrame(s); else r((window.__di - a) / 30); }; requestAnimationFrame(s); })")
            _note('star', (gd, 'drawImage/frame (spy)', spy))
            assert gd['missing'] == 0 and gd['drawImage'] <= 400 and spy <= 400, (gd, spy)
            assert gd['culled'] > 0 and gd['drawn'] + gd['culled'] == gd['tiles'], gd
            # survey window low down (addendum 20): z18 where the pilot is, z15 ring, z13 cover; a second visit asks for nothing
            pg.evaluate("PILOT.flyTo(53.4808, -2.2426, { instant: true, alt: 50, hdg: 30, beacon: false })"); assert _settle(pg)
            low = pg.evaluate('PILOT.debug().ground')
            spy = pg.evaluate("() => new Promise(r => { const a = window.__di; let f = 0; const s = () => { if (++f < 31) requestAnimationFrame(s); else r((window.__di - a) / 30); }; requestAnimationFrame(s); })")
            px = pg.evaluate(PIX)
            _note('low50', (low, 'drawImage/frame (spy)', spy, px))
            assert low['z'] == 18 and low['levels'] == 3 and low['missing'] == 0, low
            assert px['r'] > 100, px
            pg.evaluate("PILOT.flyTo(53.75, -2.2426, { instant: true, alt: 50, hdg: 30, beacon: false })"); assert _settle(pg)
            n0 = pg.evaluate('__tiles.log.length')
            pg.evaluate("PILOT.flyTo(53.4808, -2.2426, { instant: true, alt: 50, hdg: 30, beacon: false })"); pg.wait_for_timeout(150)   # fixed-wait: under the 300 ms a fixture tile takes, so what is drawn now can only come from memory
            px2 = pg.evaluate(PIX)   # 150 ms after landing back: under the 300 ms a fixture tile takes, so this is memory
            _settle(pg)   # every request the second visit makes is in the log before it is read
            again = [e['id'] for e in pg.evaluate('__tiles.log')[n0:] if e['id'].startswith('sat:')]
            back = pg.evaluate('PILOT.debug().ground')
            _note('second_visit', {'px_150ms': px2, 'requests': again, 'missing': back['missing'], 'cache': back['cache']})
            assert px2['r'] > 100, px2
            assert not [i for i in again if i.startswith('sat:13/')], again   # the window's cover is still in memory
            # phone cache after London - Glasgow - London
            _fly_and_wait(pg, 55.8642, -4.2518, {'alt': 230, 'hdg': 0, 'duration': 6, 'beacon': False}); _settle(pg)
            _fly_and_wait(pg, 51.5072, -0.1276, {'alt': 230, 'hdg': 0, 'duration': 6, 'beacon': False}); _settle(pg)
            dbg = pg.evaluate('PILOT.debug()')
            _note('cache', (dbg['tiles'], dbg['ground']['cache']))
            assert dbg['tiles'] <= 140 and dbg['ground']['cache']['cap'] == 140, dbg['ground']
            assert not errs, errs
            b.close()
        srv.shutdown()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@pytest.mark.skipif(CH is None, reason='Playwright unavailable')
def test_browser_tiles_heal():
    from playwright.sync_api import sync_playwright
    tmp = Path(tempfile.mkdtemp(prefix='pilot-heal-'))
    try:
        url, srv = _site(tmp, 'site')
        errs: list = []
        with sync_playwright() as p:
            b, ctx = _ctx(p)
            t0 = time.time()
            pg = _open(ctx, url + '?tilefail=10000#mode=sat', errs)
            # the page's own sign of the outage, while the 10 s outage lasts (it never reaches 9.5 s from the start here)
            _until(pg, "() => !__pilot.sat() && /Imagery offline/.test(document.getElementById('credit').textContent)", max(1, int((9.5 - (time.time() - t0)) * 1000)), polling=200)
            _frames(pg, 2)
            early = pg.evaluate("""() => { const cv = document.getElementById('pv'), d = cv.getContext('2d').getImageData(0, cv.height >> 1, cv.width, cv.height >> 1).data;
              let lit = 0; for (let i = 0; i < d.length; i += 4) if (d[i + 1] > 30 || d[i + 2] > 30) lit++;
              return { credit: document.getElementById('credit').textContent, lit, sat: __pilot.sat(), g: PILOT.debug().ground }; }""")
            _note('early', (early))
            assert early['sat'] is False and 'Imagery offline' in early['credit'], early
            assert early['lit'] > 500, early   # wire ground, never black
            # imagery comes back within 45 s of the load, no reload
            ok = _until(pg, '__pilot.sat()', max(1, int((45 - (time.time() - t0)) * 1000)), polling=500)
            took = time.time() - t0
            _until(pg, "() => /Imagery: Esri/.test(document.getElementById('credit').textContent)", 5000)
            credit = pg.evaluate("document.getElementById('credit').textContent")
            _note('healed after', (round(took, 1), 's', credit))
            assert ok and 'Imagery: Esri' in credit and 'Imagery offline' not in credit, (took, credit)
            # every new tile fails once: drawn after its retry (4 s), within 20 s
            pg.evaluate("__tiles.failOnceAll = true; PILOT.flyTo(51.4545, -2.5879, { instant: true, alt: 230, hdg: 0, beacon: false })")
            _until(pg, "() => Math.abs(PILOT.camLL().lat - 51.4545) < 0.01", 5000)
            _frames(pg, 2)
            keys = pg.evaluate("(" + CROSS + ")().keys")
            t1 = time.time()
            done = _until(pg, "() => { const g = PILOT.debug().ground; return g.missing === 0 && g.drawn > 0; }", 20000, polling=500)
            gd = pg.evaluate('PILOT.debug().ground')
            seen = pg.evaluate('__tiles.seen')
            _note('retry', (round(time.time() - t1, 1), 's', gd))
            assert done, gd
            assert seen.get('sat:' + keys[0], 0) >= 2, (keys[0], {k: v for k, v in seen.items() if k.startswith('sat:15')})
            pg.evaluate('__tiles.failOnceAll = false')
            # terrain: a failed tile reads "unknown", no digit; 'online' heals it
            pg.evaluate("__tiles.block.push('^dem:'); PILOT.flyTo(57.4778, -4.2247, { instant: true, alt: 230, hdg: 0, beacon: false })")
            _until(pg, "() => Math.abs(PILOT.camLL().lat - 57.4778) < 0.01 && document.getElementById('h-alt-t').textContent === 'ALT'", 8000)
            _frames(pg, 2)
            h = pg.evaluate("() => ({ t: document.getElementById('h-alt-t').textContent, gnd: document.getElementById('h-gnd').textContent, known: PILOT.groundKnown(PILOT.camLL().lat, PILOT.camLL().lon) })")
            _note('terrain blocked', (h))
            assert h['t'] == 'ALT' and 'unknown' in h['gnd'] and not re.search(r'\d', h['gnd']) and h['known'] is False, h
            pg.evaluate("__tiles.block = []; window.dispatchEvent(new Event('online'))")
            pg.wait_for_function("document.getElementById('h-alt-t').textContent === 'AGL'", timeout=8000)
            assert not errs, errs
            b.close()
        srv.shutdown()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _old_core():
    try:
        return subprocess.run(['git', '-C', str(THEME), 'show', OLD_REF + ':tools/explore/theme/pilot.js'], capture_output=True, text=True, check=True).stdout
    except Exception:
        return None


@pytest.mark.skipif(CH is None, reason='Playwright unavailable')
def test_browser_ground_matches_base():
    old = _old_core()
    if not old or 'function tileWindow' in old:
        pytest.skip('no base pilot.js before B06 at ' + OLD_REF)
    from playwright.sync_api import sync_playwright
    from PIL import Image, ImageChops, ImageStat
    tmp = Path(tempfile.mkdtemp(prefix='pilot-cmp-'))
    POSES = {'street': '{ instant: true, alt: 300, hdg: 30, pitch: -0.3, dist: 900, beacon: false }',
             'star': '{ instant: true, alt: 900, hdg: 30, pitch: -0.32, dist: 2500, beacon: false }',
             '5km': '{ instant: true, alt: 5000, hdg: 30, pitch: -0.6, dist: 7000, beacon: false }'}
    try:
        u_new, s1 = _site(tmp, 'new'); u_old, s2 = _site(tmp, 'old', old)
        errs: list = []
        with sync_playwright() as p:
            b, ctx = _ctx(p)
            pages = {'new': _open(ctx, u_new + '#mode=sat', errs), 'old': _open(ctx, u_old + '#mode=sat', errs)}
            # one pixel ratio in both pages (RELAY-1902): the governor (pilot-budget.js) changes PILOT.dprCap when it steps,
            # and the core sizes the canvas from it on resize (pilot.js resize), so two pages can hold 1.5 and 2. Pin the cap at
            # 2 (the context's devicePixelRatio) so later steps cannot move it, and resize once.
            PIN = """() => { Object.defineProperty(PILOT, 'dprCap', { configurable: true, get() { return 2; }, set(v) {} });
              window.dispatchEvent(new Event('resize')); const c = document.getElementById('pv'); return [c.width, c.height]; }"""
            for pg in pages.values():
                pg.evaluate(HIDE); pg.evaluate("PILOT.stop()")
            sizes = {k: pg.evaluate(PIN) for k, pg in pages.items()}
            assert sizes['new'] == sizes['old'] == [780, 1688], sizes
            res = {}
            for name, pose in POSES.items():
                shots, calls = {}, {}
                for k, pg in pages.items():
                    pg.evaluate(HIDE)
                    pg.evaluate('PILOT.flyTo(51.5072, -0.1276, ' + pose + ')'); assert _settle(pg), (k, name)
                    # the same camera height in both: an instant flight set it from the ground known at that moment, which
                    # the base read as 0 for a terrain tile still loading and the new core as the last known ground (50 m here)
                    alt = float(re.search(r'alt: (\d+)', pose).group(1))
                    pg.evaluate('(z) => { PILOT.cam.z = z; }', 50 + alt); _settle(pg)
                    calls[k] = pg.evaluate("() => new Promise(r => { const a = window.__di; let f = 0; const s = () => { if (++f < 21) requestAnimationFrame(s); else r((window.__di - a) / 20); }; requestAnimationFrame(s); })")
                    data = pg.evaluate("document.getElementById('pv').toDataURL('image/png')")   # the canvas alone, no HUD over it
                    shots[k] = Image.open(io.BytesIO(base64.b64decode(data.split(',', 1)[1]))).convert('RGB')
                dump = os.environ.get('PILOT_TILES_DUMP')   # diagnosis: keep both canvases and the new ground's counts
                if dump:
                    Path(dump).mkdir(parents=True, exist_ok=True)
                    for k, im in shots.items():
                        im.save(Path(dump) / f'{name}-{k}.png')
                    (Path(dump) / f'{name}-ground.json').write_text(json.dumps({'new': pages['new'].evaluate('PILOT.debug().ground'),
                        'cam_new': pages['new'].evaluate('PILOT.camLL()'), 'cam_old': pages['old'].evaluate('PILOT.camLL()')}, default=str))
                assert shots['new'].size == shots['old'].size == (780, 1688), (name, shots['new'].size, shots['old'].size)   # compare at one size
                diff = ImageStat.Stat(ImageChops.difference(shots['new'], shots['old'])).mean
                mad = sum(diff) / 3 / 255
                dark = {k: sum(1 for px in (im.get_flattened_data() if hasattr(im, 'get_flattened_data') else im.getdata()) if max(px) < 24) for k, im in shots.items()}
                res[name] = {'mad_pct': round(mad * 100, 3), 'dark': dark, 'drawImage': calls}
            _note('compare', (json.dumps(res)))
            _note('compare_sizes', sizes)
            for name, r in res.items():
                assert r['dark']['new'] <= r['dark']['old'] + 0.001 * 780 * 1688, (name, r)   # no seams the old ground did not have
                if name != 'street':   # at 300 m the new ground is sharper (z16) and wider (z13 cover) by design
                    assert r['mad_pct'] < 2.0, (name, r)
            assert res['star']['drawImage']['new'] <= 400, res
            assert not errs, errs
            b.close()
        s1.shutdown(); s2.shutdown()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# TRAVEL-LOD: exercise the actual shipped state machine, including interrupted hover.
@pytest.mark.skipif(not NODE, reason='node unavailable')
def test_travel_quality_gate(tmp_path):
    js = _fn(CORE.read_text(), 'travelQualityStep') + """
const assert = require('node:assert/strict');
const s = {active:false,still:null};
const step = (t,v,h,f=false) => travelQualityStep(s,t,v,h,f);
step(0,0,true); assert.equal(s.active,false);
step(100,100/3.6,false); assert.equal(s.active,true);
step(200,277.777,false); assert.equal(s.active,true);
step(300,1,false); assert.equal(s.still,null);
step(400,0,true); step(3399,0,true); assert.equal(s.active,true);
step(3400,0,true); assert.equal(s.active,false);
step(3500,30,false); step(3600,0,true); step(5000,1,false);
step(5100,0,true); step(8099,0,true); assert.equal(s.active,true);
step(8100,0,true); assert.equal(s.active,false);
step(8200,30,false); step(8300,30,false,true); assert.equal(s.active,false);
"""
    f = tmp_path / 'travel.js'; f.write_text(js)
    subprocess.run([NODE, str(f)], check=True)


@pytest.mark.skipif(CH is None, reason='Playwright unavailable')
def test_browser_travel_quality_hover():
    from playwright.sync_api import sync_playwright
    tmp = Path(tempfile.mkdtemp(prefix='pilot-travel-'))
    try:
        url, srv = _site(tmp, 'site')
        errs = []
        with sync_playwright() as p:
            b, ctx = _ctx(p)
            pg = _open(ctx, url + '?tiledelay=300#mode=sat', errs)
            pg.evaluate("PILOT.flyTo(51.5072,-0.1276,{instant:true,alt:230,hdg:0,beacon:false})")
            _settle(pg)
            pg.wait_for_function("PILOT.debug().ground.z > 13")
            pg.evaluate("PILOT.setManualSpeedKmh(1000); PILOT.setSpeed(1000/3.6)")
            pg.wait_for_function("PILOT.debug().ground.travel.active && PILOT.debug().ground.z <= 13")
            pg.evaluate("__tiles.log=[]")
            pg.wait_for_function("PILOT.camLL().speed > 270")
            pg.evaluate("PILOT.stop()")
            pg.wait_for_function("PILOT.debug().ground.travel.hoverSince !== null")
            pg.wait_for_timeout(1800)
            assert pg.evaluate("PILOT.debug().ground.travel.active && PILOT.debug().ground.z <= 13")
            assert pg.evaluate("__tiles.log.filter(e=>e.id.startsWith('sat:')).every(e=>Number(e.id.split(':')[1].split('/')[0])<=13)")
            pg.wait_for_function("!PILOT.debug().ground.travel.active && PILOT.debug().ground.z > 13", timeout=6000)
            assert not errs, errs
            ctx.close(); b.close()
    finally:
        if 'srv' in locals(): srv.shutdown(); srv.server_close()
        shutil.rmtree(tmp, ignore_errors=True)
