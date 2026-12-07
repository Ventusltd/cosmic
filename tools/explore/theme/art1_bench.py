"""ART-1 picture benchmark (owner addendum 50): the owner's September simulator overlay against Drone View, same
places, heights and viewing angles, on a phone-sized headless Chromium (390 x 844, touch, mobile).

Versions (each is served as it was published, from git; nothing is edited):
  sept   globalgrid2050@9a12d0e2 energy-transition-simulator/202609282123/overlay.html (files identical to f0e89d29,
         the build the owner linked; source Ventusltd/energy-transition-simulator@a6b5ae6)
  oct    globalgrid2050@9a12d0e2 energy-transition-simulator/202610290235/overlay.html (differs from sept only in
         mod/addresses.js; pylons-real.js is byte-identical)
  dv31   cosmic 31af5841 Drone View (lattice towers only round a tour place, before 018159d9 removed them)
  live   cosmic ac0be44 Drone View (train 4, live since 23:00 6 Dec)
  n4     cosmic d4702e0 (train/5-pre: N4's pilot-pylons.js)
  art1   pkg/ART-1 (this tree: N4 with the cuts relaxed)
The camera: the place at the centre of the view, the camera `agl` metres above flat ground, looking down `tilt`
degrees, facing `hdg`. In the overlay: map centre = place, pitch = 90 - tilt, bearing = hdg, zoom chosen with the map's
own camera distance so the camera stands agl above the ground. In Drone View: PILOT.flyTo(place, {alt: agl,
dist: agl / tan(tilt), hdg}) (its pitch is then -tilt). Each keeps its own field of view, as the owner sees it.
Network: none. GridAtlas, the simulator's site files and MapLibre 4.7.1 are answered from local clones; imagery and
terrain tiles are refused, so both draw on a plain ground (stated on the sheet).
Run: brun.sh ART-1 python3 art1_bench.py [--only v1,v2] [--part main|angles|anim|all] [--skip-existing]
Output: /tmp/vk/build/ART-1/bench/<version>/<place>_<agl>_<tilt>.png and results.jsonl
"""
from __future__ import annotations

import argparse, functools, http.server, json, math, mimetypes, os, socketserver, subprocess, sys, threading, time
from pathlib import Path

ROOT = Path(os.environ.get('ART1_ROOT', '/tmp/vk/build/ART-1'))
OUT = Path(os.environ.get('ART1_OUT', str(ROOT / 'bench')))
SITE = ROOT / 'site'
GA_TREE = Path(os.environ.get('GA_REPO', '/home/claude/gridatlas'))
LP_DIR = ROOT / 'data' / 'lp'
GG_REPO = os.environ.get('SIM_REPO', '/home/claude/src/globalgrid2050')
MAPLIBRE = Path('/home/claude/src/kuiper-belt/see-through/202611020012/vendor')   # MapLibre GL JS 4.7.1, as the overlay asks
W, H, DPR = 390, 844, 2

PLACES = {   # name: (lat, lon, hdg, words)
    'thorpe': (53.5755438, -1.0894264, 240, 'Thorpe Marsh 400/275 kV'),
    'abham': (50.4716794, -3.7303549, 20, 'Abham 400/132 kV'),
    'l132': (50.4735924, -3.6448701, 46, '132 kV trunk E of Abham (GridAtlas 132 kV row 218)'),
    'l275': (53.5832693, -1.2828074, 212, '275 kV line W of Thorpe Marsh (GridAtlas 275 kV row 365)'),
}
HEIGHTS = [40, 100, 233, 294, 500, 800, 1500, 2500]
VERSIONS = ['sept', 'sepl', 'oct', 'dv31', 'live', 'n4', 'art1']
DV_SITE = {'dv31': 'dv-31af5841', 'live': 'dv-ac0be44', 'n4': 'dv-n4-d4702e0', 'art1': 'dv-art1'}
OVERLAY = {'sept': '202609282123', 'sepl': '202609282123', 'oct': '202610290235'}
# sepl: September with Drone View's lens (vertical field of view of Drone View at rest: 2 atan(422 / (0.62 * 844)) = 77.9 deg),
# so the two pictures share the whole camera pose, lens included. Set on the map's transform for the picture only.
DV_FOV = 2 * math.degrees(math.atan((H / 2) / (max(W, H) * 0.62)))
STEEL = 'r >= 90 && r <= 215 && g >= 170 && b >= 215 && b - r >= 35'   # the simulator's wire cyan and Drone View's #9cdbff steel


def chromium():
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return None


def serve(d: Path) -> str:
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(d))
    h.log_message = lambda *a, **k: None
    s = socketserver.ThreadingTCPServer(('127.0.0.1', 0), h); s.daemon_threads = True
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return f'http://127.0.0.1:{s.server_address[1]}'


_git_cache: dict = {}


def git_show(repo: str, ref: str, path: str):
    k = (repo, ref, path)
    if k not in _git_cache:
        r = subprocess.run(['git', '-C', repo, 'show', f'{ref}:{path}'], capture_output=True)
        _git_cache[k] = r.stdout if r.returncode == 0 else None
    return _git_cache[k]


CORS = {'access-control-allow-origin': '*'}


def body_for(url: str):
    """Answer the outside hosts from local copies; None = refuse."""
    from urllib.parse import urlsplit
    u = urlsplit(url); host, p = u.netloc, u.path
    def f(path: Path):
        return path.read_bytes() if path.is_file() else None
    if host == 'cdn.jsdelivr.net' and 'maplibre-gl@4.7.1' in p:
        return f(MAPLIBRE / Path(p).name)
    if '/data/line-points/202612061900/' in p:
        return f(LP_DIR / Path(p).name)
    if host == 'globalgrid2050.com':
        return f(SITE / 'gg' / p.lstrip('/'))
    if host in ('ventusltd.github.io', 'gridatlas.globalgrid2050.com') or (host == 'raw.githubusercontent.com' and p.startswith('/Ventusltd/gridatlas/')):
        rest = p
        if host == 'ventusltd.github.io':
            if not rest.startswith('/gridatlas/'): return None
            rest = rest[len('/gridatlas'):]
        elif host == 'raw.githubusercontent.com':
            rest = '/' + rest.split('/', 4)[4]
        return f(GA_TREE / rest.lstrip('/'))
    if host == 'raw.githubusercontent.com' and p.startswith('/Ventusltd/globalgrid2050/'):
        _, _, _, ref, path = p.split('/', 4)
        loc = SITE / 'gg' / path
        return loc.read_bytes() if loc.is_file() else git_show(GG_REPO, ref, path)
    return None


def router(route):
    url = route.request.url
    if url.startswith('http://127.0.0.1'):
        return route.continue_()
    b = body_for(url)
    if b is None:
        return route.abort()
    ct = mimetypes.guess_type(url.split('?')[0])[0] or ('application/json' if url.endswith('json') else 'application/octet-stream')
    if url.split('?')[0].endswith(('.mjs', '.js')): ct = 'text/javascript'
    return route.fulfill(status=200, body=b, headers={**CORS, 'content-type': ct})


GRID_ON = "try { localStorage.setItem('p-grid-on', JSON.stringify({'400': true, '275': true, '132': true, '66': true, subs: true})); } catch (e) {}"

OV_CAM = """(a) => { const m = window.__pf.map, t = m.transform, tilt = a.tilt * Math.PI / 180;
  if (a.fov) { t._fov = a.fov * Math.PI / 180; t._calcMatrices(); }
  const D = a.agl / Math.sin(tilt), mpp = D / t.cameraToCenterDistance, C = 2 * Math.PI * 6371008.8;
  const z = Math.log2(C * Math.cos(a.lat * Math.PI / 180) / (512 * mpp));
  m.jumpTo({ center: [a.lon, a.lat], zoom: Math.min(z, m.getMaxZoom()), pitch: 90 - a.tilt, bearing: a.hdg });
  return { zoom: m.getZoom(), wanted: z, clamped: z > m.getMaxZoom() }; }"""
OV_STATE = "(() => { const p = window.__pylonsReal; if (!p) return null; let m = 0, wl = 0, tl = 0; for (const b of p.live.values()) { m++; wl += b.nWire / 2; tl += b.nTower / 2; } return { towers: m, towerSegs: tl, wireSegs: wl, zoom: window.__pf.map.getZoom() }; })()"

DV_CAM = """(a) => { const sd = a.agl / Math.tan(a.tilt * Math.PI / 180);
  return PILOT.flyTo(a.lat, a.lon, { alt: a.agl, dist: sd, hdg: a.hdg, instant: true, source: 'test', beacon: false }).then(() => true, () => false); }"""
DV_STATE = """(() => { const o = { lod: PILOT.debug().lod, cam: PILOT.camLL(), budget: PILOT.budget && PILOT.budget.stats ? (({ q, dpr, resizes }) => ({ q, dpr, resizes }))(PILOT.budget.stats()) : null };
  if (PILOT.pylons && PILOT.pylons.stats) { const s = PILOT.pylons.stats().frame || {}; o.pylons = { towers: s.towers, exact: s.exact, lattice: s.lattice, frame: s.frame, bars: s.bars, masts: s.masts, spans: s.spans, segs: s.segs, thinned: s.thinned, why: s.why, rising: s.rising, standing: s.standing }; }
  const c = document.getElementById('credit'); o.credit = c ? c.textContent : ''; return o; })()"""


def steel_pixels(png: bytes) -> int:
    from PIL import Image
    import io
    im = Image.open(io.BytesIO(png)).convert('RGB')
    n = 0
    for r, g, b in im.getdata():
        if 90 <= r <= 215 and g >= 170 and b >= 215 and b - r >= 35:
            n += 1
    return n


class Bench:
    def __init__(self, browser, args):
        self.b, self.a, self.t0 = browser, args, time.time()
        self.res = open(OUT / 'results.jsonl', 'a')
        self.urls = {}

    def left(self):
        return self.a.budget - (time.time() - self.t0)

    def ctx(self, motion=False):
        c = self.b.new_context(viewport={'width': W, 'height': H}, device_scale_factor=DPR, is_mobile=True, has_touch=True,
                               reduced_motion='no-preference' if motion else 'reduce',
                               user_agent='Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1')
        c.route('**/*', router); c.add_init_script(GRID_ON)
        return c

    def record(self, **k):
        k['t'] = round(time.time() - self.t0, 1)
        self.res.write(json.dumps(k) + '\n'); self.res.flush()
        print('shot', k.get('v'), k.get('name'), k.get('state', {}).get('pylons') or k.get('state'), k.get('steel'), flush=True)

    def shoot(self, pg, v, name, extra=None):
        d = OUT / v; d.mkdir(parents=True, exist_ok=True)
        png = pg.screenshot(scale='css')
        (d / f'{name}.png').write_bytes(png)
        return steel_pixels(png)

    # ---------------- the overlay
    def open_overlay(self, v, motion=False, clock=False):
        c = self.ctx(motion); pg = c.new_page(); errs = []
        if clock: pg.clock.install()
        pg.on('pageerror', lambda e: errs.append(str(e)))
        la, lo = PLACES['thorpe'][:2]
        pg.goto(f'https://globalgrid2050.com/energy-transition-simulator/{OVERLAY[v]}/overlay.html?lat={la}&lon={lo}', wait_until='load', timeout=60000)
        pg.wait_for_function("window.__pf && window.__pf.map && window.__pylonsReal && Object.keys(window.__pylonsReal.lines).length >= 3", timeout=60000)
        return c, pg, errs

    def overlay_shot(self, pg, v, place, agl, tilt, tag=''):
        la, lo, hdg, _ = PLACES[place]; name = f'{place}_{agl}_{tilt}{tag}'
        if self.a.skip_existing and (OUT / v / f'{name}.png').exists(): return
        cam = pg.evaluate(OV_CAM, {'lat': la, 'lon': lo, 'agl': agl, 'tilt': tilt, 'hdg': hdg, 'fov': DV_FOV if v == 'sepl' else 0})
        try:
            pg.wait_for_function("(() => { const m = window.__pf.map; return !m.isMoving() && (window.__pylonsReal.count() > 0 || m.getZoom() < 14); })()", timeout=6000)
        except Exception:
            pass
        pg.wait_for_timeout(700)
        st = pg.evaluate(OV_STATE); px = self.shoot(pg, v, name)
        self.record(v=v, name=name, place=place, agl=agl, tilt=tilt, cam=cam, state=st, steel=px)

    # ---------------- Drone View
    def open_dv(self, v, motion=False, at=None, clock=False):
        if v not in self.urls: self.urls[v] = serve(SITE / DV_SITE[v])
        c = self.ctx(motion); pg = c.new_page(); errs = []
        if clock: pg.clock.install()
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.on('console', lambda m: errs.append(m.type + ': ' + m.text[:200]) if m.type in ('error', 'warning') and 'Failed to load resource' not in m.text else None)
        la, lo = at or PLACES['thorpe'][:2]
        pg.goto(f'{self.urls[v]}/pilot/index.html#at={la:.5f},{lo:.5f},3000', wait_until='load', timeout=60000)
        pg.wait_for_function('window.PILOT && PILOT.debug && PILOT.debug().ready && PILOT.layer("grid") && PILOT.layer("grid")._api', timeout=60000)
        pg.evaluate("Promise.all(['400','275','132','66','subs'].map(k => PILOT.layer('grid')._api.load(k))).catch(() => 0)")
        return c, pg, errs

    def dv_shot(self, pg, v, place, agl, tilt, tag=''):
        la, lo, hdg, _ = PLACES[place]; name = f'{place}_{agl}_{tilt}{tag}'
        if self.a.skip_existing and (OUT / v / f'{name}.png').exists(): return
        pg.evaluate(DV_CAM, {'lat': la, 'lon': lo, 'agl': agl, 'tilt': tilt, 'hdg': hdg})
        if v in ('n4', 'art1'):
            try:
                pg.wait_for_function("PILOT.pylons && PILOT.pylons.stats().frame && (PILOT.pylons.stats().frame.towers > 0 || /level of detail|jump/.test(PILOT.pylons.stats().frame.why))", timeout=8000)
            except Exception:
                pass
        pg.wait_for_timeout(900)
        st = pg.evaluate(DV_STATE); px = self.shoot(pg, v, name)
        self.record(v=v, name=name, place=place, agl=agl, tilt=tilt, state=st, steel=px)

    def dv31_place(self, pg):
        """31af5841 builds lattice towers only for the tour place the tour flew to: fly the tour to Thorpe Marsh first."""
        return pg.evaluate("""(async () => { const r = await fetch('places.json').then(r => r.json()); const P = r.places || r;
            const i = P.findIndex(p => /Thorpe Marsh Substation/.test(p.name)); if (i < 0) return -1;
            await PILOT.flyToPlace(i, { instant: true }); return i; })()""")

    def run_version(self, v, plan):
        if self.left() < 30: print('time guard: skipping', v, flush=True); return
        ov = v in OVERLAY
        c, pg, errs = (self.open_overlay(v) if ov else self.open_dv(v))
        if v == 'dv31': self.dv31_place(pg)
        for place, agl, tilt in plan:
            if self.left() < 15: print('time guard: stop in', v, flush=True); break
            try:
                (self.overlay_shot if ov else self.dv_shot)(pg, v, place, agl, tilt)
            except Exception as e:
                self.record(v=v, name=f'{place}_{agl}_{tilt}', error=str(e)[:300])
        if errs: self.record(v=v, name='page-errors', errors=errs[:5])
        c.close()

    # ---------------- the animation, as a sequence of pictures
    def anim(self, v, step_ms=150, n=18):
        """The rise as a sequence on a FAKE clock (Playwright's clock: timers and requestAnimationFrame), so each picture is
        exactly step_ms of page time after the one before, however slow the machine is."""
        if self.left() < 40: return
        place, agl, tilt = ('thorpe', 294, 35)
        la, lo, hdg, _ = PLACES[place]; d = OUT / v; d.mkdir(parents=True, exist_ok=True)
        if v in OVERLAY:
            c, pg, errs = self.open_overlay(v, motion=True, clock=True)
            # September's rise: Plan (the flat drawing) at z16.4, then zoom in past z17.5: the wire world morphs to 3D in 1.2 s
            pg.evaluate("(a) => { const m = window.__pf.map; m.jumpTo({ center: [a.lon, a.lat], zoom: 16.4, pitch: 0, bearing: 0 }); if (window.SIM && SIM.plan) SIM.plan.on(); }", {'lat': la, 'lon': lo})
            pg.wait_for_timeout(3000)
            pg.clock.pause_at(int(pg.evaluate("Date.now()")) + 1000)
            pg.evaluate("(a) => { window.__pf.map.easeTo({ center: [a.lon, a.lat], zoom: 17.8, duration: 300 }); }", {'lat': la, 'lon': lo})
        else:
            c, pg, errs = self.open_dv(v, motion=True, clock=True)
            if v == 'dv31': self.dv31_place(pg)
            pg.evaluate(DV_CAM, {'lat': la + 0.03, 'lon': lo, 'agl': 1200, 'tilt': 35, 'hdg': hdg})
            pg.wait_for_timeout(3000)
            pg.clock.pause_at(int(pg.evaluate("Date.now()")) + 1000)
            sd = agl / math.tan(math.radians(tilt))
            pg.evaluate(f"PILOT.flyTo({la}, {lo}, {{ alt: {agl}, dist: {sd}, hdg: {hdg}, duration: 2.5, source: 'test', beacon: false }})")
        for k in range(n):
            pg.clock.run_for(step_ms if k else 16)
            name = f'anim_{k:02d}'
            px = self.shoot(pg, v, name)
            st = pg.evaluate(OV_STATE if v in OVERLAY else DV_STATE)
            self.record(v=v, name=name, ms=k * step_ms, clock='fake', state=st, steel=px)
        if errs: self.record(v=v, name='anim-page-errors', errors=errs[:5])
        c.close()

    def identity(self):
        """ENGINE-1 facade v0: the same pose put directly and through grid-engine.mjs, on paused fake clocks; PNG bytes compared."""
        import hashlib
        eng = SITE / 'dv-art1' / 'pilot' / 'grid-engine.mjs'
        src = Path('/tmp/vk/build/wt/ENGINE-1/tools/explore/theme/grid-engine.mjs')
        eng.write_bytes(src.read_bytes())
        d = OUT / 'engine'; d.mkdir(parents=True, exist_ok=True)
        for place, agl, tilt in [('thorpe', 294, 35), ('abham', 100, 35), ('l275', 1500, 35), ('l132', 2500, 15)]:
            if self.left() < 30: break
            la, lo, hdg, _ = PLACES[place]; shots = {}
            for how in ('direct', 'engine'):
                c, pg, errs = self.open_dv('art1', clock=True)
                pg.clock.pause_at(int(pg.evaluate("Date.now()")) + 1000)
                if how == 'direct':
                    pg.evaluate(DV_CAM, {'lat': la, 'lon': lo, 'agl': agl, 'tilt': tilt, 'hdg': hdg})
                else:
                    pg.evaluate("async (a) => { const GE = await import('./grid-engine.mjs'); const e = await GE.init(window); await e.frame({ lat: a.lat, lon: a.lon, agl: a.agl, tilt: a.tilt, hdg: a.hdg, source: 'test' }); window.__eng = e; return GE.VERSION; }",
                                {'lat': la, 'lon': lo, 'agl': agl, 'tilt': tilt, 'hdg': hdg})
                for _ in range(20): pg.clock.run_for(100)
                png = pg.screenshot(scale='css'); (d / f'{place}_{agl}_{tilt}_{how}.png').write_bytes(png)
                shots[how] = (hashlib.sha256(png).hexdigest(), pg.evaluate(DV_STATE))
                c.close()
            same = shots['direct'][0] == shots['engine'][0]
            self.record(v='engine', name=f'{place}_{agl}_{tilt}', identical=same, sha_direct=shots['direct'][0], sha_engine=shots['engine'][0],
                        state=shots['engine'][1], state_direct=shots['direct'][1])


def manifest():
    """Commits and SHA-256 of what each column served (the record the order asks for)."""
    import hashlib
    h = lambda f: hashlib.sha256(Path(f).read_bytes()).hexdigest() if Path(f).is_file() else None
    m = {'sept': {'source': 'Ventusltd/globalgrid2050@9a12d0e24526a90dc1c75ac7d372c95e58d0c8ad energy-transition-simulator/202609282123 (= f0e89d29, the published build; setup Ventusltd/energy-transition-simulator@a6b5ae6)',
                  'overlay.html': h(SITE / 'gg/energy-transition-simulator/202609282123/overlay.html'), 'mod/pylons-real.js': h(SITE / 'gg/energy-transition-simulator/202609282123/mod/pylons-real.js'),
                  'mod/morph.js': h(SITE / 'gg/energy-transition-simulator/202609282123/mod/morph.js')},
         'oct': {'source': 'Ventusltd/globalgrid2050@9a12d0e24526a90dc1c75ac7d372c95e58d0c8ad energy-transition-simulator/202610290235',
                 'overlay.html': h(SITE / 'gg/energy-transition-simulator/202610290235/overlay.html'), 'mod/pylons-real.js': h(SITE / 'gg/energy-transition-simulator/202610290235/mod/pylons-real.js')},
         'maplibre-gl.js 4.7.1': h(MAPLIBRE / 'maplibre-gl.js'), 'dv_fov_deg': round(DV_FOV, 2)}
    for v, d in DV_SITE.items():
        site = SITE / d / 'pilot'
        m[v] = {'site': str(site), 'index.html': h(site / 'index.html'), 'pilot.js': h(site / 'pilot.js'),
                'pilot-pylons.js': h(next(iter(sorted(site.glob('pilot-pylons*.js'))), site / 'none')), 'pilot-budget.js': h(next(iter(sorted(site.glob('pilot-budget*.js'))), site / 'none'))}
    m['dv31']['commit'] = '31af5841da1f7dd5e717a6a8eb218587fe9ea39f'; m['live']['commit'] = 'ac0be44a666d641c92fd17a1b30fe59d5a746c8b'
    m['n4']['commit'] = subprocess.run(['git', '-C', '/home/claude/cosmic', 'rev-parse', 'd4702e0'], capture_output=True, text=True).stdout.strip()
    m['art1']['commit'] = subprocess.run(['git', '-C', str(Path(__file__).resolve().parent), 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip() + ' + working tree'
    m['gridatlas'] = {'atlas-v9 data': 'gridatlas working tree ' + subprocess.run(['git', '-C', str(GA_TREE), 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip(),
                      'line-points': 'gridatlas@e8a8017981609e0ef990207596a90a1194ad032a data/line-points/202612061900'}
    (OUT / 'manifest.json').write_text(json.dumps(m, indent=1))


def plans(part):
    main = [(p, h, 35) for p in PLACES for h in HEIGHTS]
    angles = [(p, h, a) for p in PLACES for h in (100, 294, 1500) for a in (15, 60)]
    return {'main': main, 'angles': angles, 'all': main + angles, 'none': [], 'redo': [('thorpe', 1500, 35), ('thorpe', 800, 35), ('abham', 1500, 35)]}[part]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default=','.join(VERSIONS)); ap.add_argument('--part', default='main')
    ap.add_argument('--anim', default=''); ap.add_argument('--skip-existing', action='store_true')
    ap.add_argument('--budget', type=float, default=560.0); ap.add_argument('--oct-places', default='thorpe'); ap.add_argument('--parts', default=''); ap.add_argument('--identity', action='store_true'); ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    for item in [x for x in a.only.split(',') if x and x != 'none'] + [x for x in a.anim.split(',') if x]:
        if item.partition(':')[0] not in VERSIONS: raise SystemExit(f'art1_bench: unknown version {item!r}; known: {VERSIONS}')
    if a.part not in ('main', 'angles', 'all', 'none', 'redo'): raise SystemExit(f'art1_bench: unknown part {a.part!r}')
    if a.check: print('art1_bench: arguments fine; no browser started'); return
    OUT.mkdir(parents=True, exist_ok=True); manifest()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=chromium(), args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
        bench = Bench(b, a)
        for item in [x for x in a.only.split(',') if x and x != 'none']:
            v, _, part = item.partition(':')
            if v not in VERSIONS: raise SystemExit(f'unknown version {v!r}; known: {VERSIONS}')   # version[:part] lets one run mix parts per version
            pl = plans(part or a.part)
            if v == 'oct': pl = [x for x in pl if x[0] in a.oct_places.split(',') and x[1] in (100, 294, 1500)]
            bench.run_version(v, pl)
        if a.identity:
            try: bench.identity()
            except Exception as e: bench.record(v='engine', name='identity', error=str(e)[:300])
        for v in [x for x in a.anim.split(',') if x]:
            try: bench.anim(v)
            except Exception as e: bench.record(v=v, name='anim', error=str(e)[:300])
        b.close()
    print('ART-1 bench: done in %.0f s' % (time.time() - bench.t0))


if __name__ == '__main__':
    main()
