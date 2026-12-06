"""Grid Highway phone budget: frame-time and budget gate, headless and CPU-throttled (Grid Highway lane PERF, GOVERNOR-47;
v2 SV-5 / WP14 for owner addenda 2 and 3: the whole network at every height, aggregated, never hidden).

What it proves (390x844 @3x, touch, mobile, all grid layers on: 400/275/132/66 kV, substations, UKPN, REPD, DARK wire + effects):
  1. Static: the budget table is monotone (caps never grow as the view climbs), the jump overlay is under every tier,
     phone labels <= 8 near / <= 3 country-wide / <= 2 in a jump, the country-wide segment pool <= 2,500, and the
     budget module loads first so its fetch gate wraps every module.
     v2: full strokes + thin strokes = all four voltages at every lod (132 / 66 kV one thin stroke at lod 4-5, 132 kV
     kept at lod 3), caps(v).aggregate for all substations and secondaries, and the fetch gate releases 132 / 66 kV after
     the first paint at any height. Cross-lane fixes (spy / static): 2 zoom-wide takes from the pool (WP19), 3 LINES3D
     takes from the pool and no setLineDash in the per-band loop (WP15), 4 horizon gradient cached (WP18), 7 offline
     prefetch pauses while budget.jumping() (WP36). A fix not folded yet is an expected failure (xfail), named.
  2. Structural (machine independent): per frame, segments granted <= the pool, labels drawn <= the cap, substation
     markers <= caps().nodes; during a hyperjump NO request starts for the UKPN archive, the REPD registry, the 132/66 kV
     files or the graph, and gated loads start only after arrival.
  3. Frame time, phone-equivalent: Chromium's CPU throttle is set from an in-page benchmark so this host runs at the
     reference phone speed (REF_PHONE_BENCH_MS, the Lighthouse "4x slower than a desktop" convention); when the host is
     already slower than that, the rate is 1 and times are scaled down by the measured ratio. Work per frame is the rAF
     callback time with a 1 px canvas read-back at the end (so rasterisation is counted). Targets (BUDGET.md):
        cruise, all layers, lod 3 (12 km) ........ p50 <= 33 ms, p95 <= 50 ms
        whole network (600 km, needs ZOOMOUT) .... p50 <= 33 ms, p95 <= 50 ms
        hyperjump London -> Glasgow .............. p95 <= 50 ms, max <= 120 ms
        street with UKPN (300 m) ................. p95 <= 50 ms
        star-pose cruise (900 m, pitch -28 deg,
          dimmed satellite near, wire beyond) ..... p50 <= 33 ms, p95 <= 50 ms
     Set HWY_PERF_STRICT=0 to report frame times without failing on them (the structural gates always apply).

Data: real GridAtlas atlas-v9 files and the pinned UKPN archive, served from local checkouts by request routing
(HWY_GA_DIR, HWY_UKPN_ZIP; all three GridAtlas hosts the core tries); the scenario that needs a missing file is skipped,
never faked. Satellite tiles get one fixed local 256 px JPEG (so decode and draw cost is counted, not the network).
Every other host is blocked. Numbers from a loaded host are noise: report them with the load average, never as a pass.
Run: python3 -m pytest -q test_pilot_hwy_perf.py   (HWY_THEME=<theme dir>, default: next to this file, else the lead tree)
"""
from __future__ import annotations

import functools, http.server, importlib.util, json, os, re, shutil, socketserver, subprocess, sys, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
LEAD = Path('/tmp/vk/hwy/wt/tools/explore/theme')
THEME = Path(os.environ.get('HWY_THEME') or (HERE if (HERE / 'pilot.html').is_file() else LEAD))
PERF_DIR = HERE if (HERE / 'apply_perf.py').is_file() else Path('/tmp/vk/hwy/PERF')
GA_DIR = Path(os.environ.get('HWY_GA_DIR', '/home/claude/gridatlas'))
UKPN_ZIP = Path(os.environ.get('HWY_UKPN_ZIP', '/home/claude/src/data-grid-gb/ukpn-secondary/ukpn-secondary-site-transformers.zip'))
STRICT = os.environ.get('HWY_PERF_STRICT', '1') != '0'
REF_PHONE_BENCH_MS = float(os.environ.get('HWY_REF_PHONE_BENCH_MS', '160'))   # BENCH_JS on a reference mid-range phone (assumed: 4x a ~40 ms desktop)
LONDON, GLASGOW = (51.5072, -0.1276), (55.8642, -4.2518)
REL = 'atlas/releases/202608300453-atlas-v9/data/'
TARGETS = {'cruise': (33, 50, None), 'national': (33, 50, None), 'jump': (None, 50, 120), 'street': (None, 50, None), 'star': (33, 50, None)}
STAR = {'agl': 900, 'pitchDeg': -28}   # the star pose (STAR-VIEW.md; PILOT.highway.star() once SV-1 is folded)
GA_HOSTS = re.compile(r'^https://(?:ventusltd\.github\.io/gridatlas|gridatlas\.globalgrid2050\.com|raw\.githubusercontent\.com/Ventusltd/gridatlas/main)/(.*?)(\?.*)?$')
SAT_TILE = re.compile(r'^https://server\.arcgisonline\.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/')
GATED = re.compile(r'ukpn-secondary-site-transformers\.zip|repd_browser_registry_\d+\.json|grid_(132|66)kv\.geojson|(^|/)(pilot-)?graph\.json')
GRID_TAKES = r"\.take(EvenN|Even)?\('grid'"         # pilot-grid.js takes its line segments from the budget (P.budget or a local alias)
ZOOM_TAKES = r"(take(EvenN|Even)?|evenShare)\('zoom-wide'"   # so does the wide layer: take, the law's takeEven / takeEvenN, or B11's evenShare wrapper round it (relay 1930)


# ------------------------------------------------------------------ static
def _budget_src():
    p = THEME / 'pilot-budget.js'
    return (p if p.is_file() else PERF_DIR / 'pilot-budget.js').read_text(encoding='utf-8')


def _node_eval(expr):
    if not shutil.which('node'):
        pytest.skip('node not installed')
    js = ('global.window={PILOT:{module(){},layers(){return[]},on(){},ready(){}},innerWidth:390,innerHeight:844,devicePixelRatio:3};'
          + _budget_src() + f';process.stdout.write(JSON.stringify(({expr})(window.PILOT.budget)))')
    return json.loads(subprocess.run(['node', '-e', js], capture_output=True, text=True, check=True, timeout=30).stdout)


def _node_async(body):
    """Run the budget in node with a PILOT stub that keeps layers and event handlers; body is an async function
    (b, H) => result, where H = {layers, emit(name, d), frame(v)} drives it like the core would."""
    if not shutil.which('node'):
        pytest.skip('node not installed')
    js = ('const H={layers:[],on:{},readies:[]};'
          'H.emit=(n,d)=>(H.on[n]||[]).forEach(f=>f(d));'
          'H.frame=v=>{H.emit("frame",{dt:0.016});H.layers.forEach(l=>l.draw&&l.draw({},v,0));};'
          'global.window={PILOT:{module(){},layers(){return H.layers},addLayer(l){H.layers.push(l);return l},'
          'on(n,f){(H.on[n]=H.on[n]||[]).push(f)},ready(f){H.readies.push(f)},emit(){}},'
          'innerWidth:390,innerHeight:844,devicePixelRatio:3,performance:{now:()=>Date.now()}};'
          'global.performance=window.performance;window.requestIdleCallback=null;window.fetch=null;'
          + _budget_src() + f';Promise.resolve(({body})(window.PILOT.budget,H)).then(r=>process.stdout.write(JSON.stringify(r)));')
    return json.loads(subprocess.run(['node', '-e', js], capture_output=True, text=True, check=True, timeout=60).stdout)



def test_budget_table_is_monotone_and_jump_is_lowest():
    b = _node_eval('b => ({T: b.TIERS, J: b.JUMP, Q: b.QUALITY, v: b.version})')
    T, J = b['T'], b['J']
    assert b['v'] == '2', 'budget v2 (owner addenda 2 and 3)'
    assert [t['lod'] for t in T] == [0, 1, 2, 3, 4, 5]
    for a, c in zip(T, T[1:]):
        for k in ('seg', 'nodes', 'repdMax'):
            assert c[k] <= a[k], f'{k} grows from lod {a["lod"]} to {c["lod"]}'
        assert c['labels'][0] <= a['labels'][0] and c['subsMin'] >= a['subsMin']
        assert set(c['kinds']) <= set(a['kinds'])
    assert T[0]['labels'][0] <= 8 and T[5]['labels'][0] <= 3 and J['labels'][0] <= 2, 'phone label caps'
    assert T[5]['seg'] <= 2500 and T[4]['seg'] <= 2500, 'country-wide segment pool'
    assert T[4]['kinds'] == ['400', '275'] and T[5]['kinds'] == ['400', '275'], 'full strokes: transmission only when high'
    assert not T[3]['ukpn'] and T[0]['ukpn'] == 'points', 'the DETAILED UKPN layer only at close range (the cloud is aggregate.sec)'
    assert all(J['seg'] <= t['seg'] and J['nodes'] <= t['nodes'] for t in T) and J['repdMax'] == 0 and not J['ukpn']
    assert [q['dpr'] for q in b['Q']] == sorted([q['dpr'] for q in b['Q']], reverse=True)


def test_v2_whole_network_at_every_height():
    """Addenda 2 and 3: 132 and 66 kV and all substations at every height, aggregated, never hidden."""
    T = _node_eval('b => b.TIERS')
    for t in T:
        assert sorted(t['kinds'] + t['thin']) == ['132', '275', '400', '66'], f'lod {t["lod"]}: a voltage is hidden'
        assert not set(t['kinds']) & set(t['thin'])
        if t['thin']:
            assert t['thinSeg'] > 0, f'lod {t["lod"]}: thin lines have no reserve'
    assert T[3]['kinds'] == ['400', '275', '132'], 'lod 3 keeps 132 kV'
    assert T[4]['thin'] == ['132', '66'] and T[5]['thin'] == ['132', '66'], '132 and 66 kV one thin stroke at lod 4-5'
    assert T[5]['thinSnapM'] >= T[4]['thinSnapM'] > 0
    # GB 132+66 kV at the lod 5 grid (10 km, atlas-v9 vertex snap: 1,215 + 167) fits the thin reserve
    assert T[5]['thinSnapM'] == 10000 and T[5]['thinSeg'] >= 1382


def test_v2_caps_aggregate_and_thin():
    c = _node_eval("b => [0, 1, 2, 3, 4, 5].map(l => b.caps({ lod: l, w: 390, h: 844, cam: { agl: l >= 5 ? 600000 : 1000 } }))")
    for x in c:
        a = x['aggregate']
        assert a['subs'] == 'points' and a['subsMinKv'] == 0 and a['passes'] == 1, x
        assert a['unknownCol'].startswith('#'), 'unknown voltage is drawn neutral grey'
        assert a['sec'] in ('dots', 'points', 'glow') and a['secMax'] > 0 and a['subsPx'] >= 1
        assert x['thinPx'] <= 1.5 and not x['thinGlow'] and 0 < x['thinAlpha'] <= 0.6
    assert [x['aggregate']['sec'] for x in c] == ['dots', 'dots', 'points', 'points', 'points', 'glow']
    assert c[0]['aggregate']['secPx'] == 2, 'below 300 m secondaries are 2 px dots'
    assert all(1 <= x['aggregate']['secPx'] <= 2 for x in c[2:5]), 'regional cloud of 1 to 2 px points'
    assert c[4]['thin'] == ['132', '66'] and c[4]['thinSeg'] > 0 and c[5]['thinSnapM'] == 10000


def test_v2_thin_takes_reserve_then_pool():
    r = _node_async("""async (b, H) => {
      H.frame({ lod: 5, w: 390, h: 844, cam: { agl: 600000 } });
      const c = b.caps(), main = b.take('zoom-wide', 2400), thin = b.takeThin('zoom-thin', 99999);
      return { seg: c.seg, thinSeg: c.thinSeg, main, thin, after: b.take('x', 10) };
    }""")
    assert r['main'] == min(2400, r['seg']) and r['thin'] == r['thinSeg'] + (r['seg'] - r['main']) and r['after'] == 0, r


def test_v2_fetch_gate_releases_132_66_after_first_paint_at_any_height():
    r = _node_async("""async (b, H) => {
      const lod5 = { lod: 5, w: 390, h: 844, cam: { agl: 600000 } }, out = {};
      out.beforeReady = [b.allow('132'), b.allow('66')];
      H.readies.forEach(f => f()); H.emit('ready');
      await new Promise(r => setTimeout(r, 1600));       // past the 1.5 s boot hold
      out.beforePaint = [b.allow('132'), b.allow('66'), b.painted()];
      H.frame(lod5);
      out.afterPaintLod5 = [b.allow('132'), b.allow('66'), b.painted()];
      b.quality(0); H.emit('depart', { source: 'hyperjump', lat: 55.86, lon: -4.25 });
      out.jump = [b.jumping(), b.allow('132')];
      H.frame(lod5); out.jumpCaps = b.caps(lod5);
      return out;
    }""")
    assert r['beforeReady'] == [False, False]
    assert r['beforePaint'] == [False, False, False], 'held until the first painted frame'
    assert r['afterPaintLod5'] == [True, True, True], '132 / 66 kV released at the country-wide view (v2)'
    assert r['jump'] == [True, False], 'never during a jump'
    j = r['jumpCaps']
    assert j['jump'] and j['thin'] == ['132', '66'] and j['thinSeg'] > 0 and j['aggregate']['sec'] == 'glow', j


def test_snap_keeps_connectivity_and_dedupes():
    out = _node_eval('b => Array.from(b.snap([[51, 0, 51, 0.1, 51, 0.2], [51, 0.2, 51, 0.1]], 2500))')
    assert len(out) % 4 == 0 and 4 <= len(out) <= 16, out   # the reversed duplicate adds nothing


def test_budget_loads_first():
    spec = importlib.util.spec_from_file_location('inject_static', _tree() / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    assert inj.PILOT_MODULE_ORDER[0] == 'budget', 'pilot-budget.js must load right after pilot.js (its fetch gate wraps every module)'
    js = (_tree() / 'pilot.js').read_text(encoding='utf-8')
    assert 'PILOT.dprCap' in js and 'PILOT.budget.labelCap' in js
    # the grid module asks the budget for its segments: take, or (level-of-detail law, A7) takeEven / takeEvenN
    assert re.search(GRID_TAKES, (_tree() / 'pilot-grid.js').read_text(encoding='utf-8'))


# ------------------------------------------------------------------ cross-lane fixes (REVIEW.md items 2, 3, 4, 7)
def _src(name):
    p = THEME / name
    return p.read_text(encoding='utf-8') if p.is_file() else ''


def _loop_bodies(src, header_re):
    """Bodies of the for-loops whose header matches header_re (brace matched)."""
    out = []
    for m in re.finditer(header_re, src):
        i = src.find('{', m.end())
        if i < 0:
            continue
        depth, j = 0, i
        while j < len(src):
            depth += {'{': 1, '}': -1}.get(src[j], 0)
            if depth == 0:
                break
            j += 1
        out.append(src[i:j + 1])
    return out


def test_fix2_zoom_wide_takes_from_the_pool():
    src = _src('pilot-zoomout.js')
    if not src:
        pytest.skip('pilot-zoomout.js not in this theme')
    if not re.search(ZOOM_TAKES, src):
        pytest.xfail("PERF fix 2 not folded yet: pilot-zoomout.js (WP19 / SV-3) has no P.budget.take('zoom-wide', ...) nor takeEven")
    assert 'caps(v).nodes' in src or 'caps(v).aggregate' in src, 'zoom-wide node markers by caps(v)'


TAKE_L3 = "take('lines3d'"


def test_fix3_lines3d_pool_and_no_per_band_dash():
    src = _src('pilot-lines3d.js')
    if not src:
        pytest.skip('pilot-lines3d.js not in this theme')
    bad = [b for b in _loop_bodies(src, r'for \(var \w+ = 0; \w+ < BANDS\.length') if 'setLineDash' in b]
    if bad or TAKE_L3 not in src:
        pytest.xfail('PERF fix 3 not folded yet (hunk /tmp/vk/build/WP14/HUNKS/WP15-pilot-lines3d-fix3.diff for WP15): '
                     f'setLineDash inside a per-band loop: {len(bad)}; takes from the shared pool: {TAKE_L3 in src}')
    assert 'jumping' in src and '.towers' in src, 'no catenary or towers when caps(v).towers is false or during a jump'


def test_fix7_offline_prefetch_pauses_during_a_jump():
    src = _src('pilot-offline.js')
    if not src:
        pytest.skip('pilot-offline.js not in this theme')
    if not (re.search(r'budget', src) and re.search(r'\.jumping\(', src)):
        pytest.xfail('PERF fix 7 not folded yet (hunk /tmp/vk/build/WP14/HUNKS/WP36-pilot-offline-fix7.diff for WP36): '
                     'pilot-offline.js never asks PILOT.budget.jumping()')
    assert re.search(r'\.painted\(', src), 'offline prefetch also waits for the first paint'


# ------------------------------------------------------------------ tree + server
_TREE = None


def _tree():
    """A scratch copy of THEME with the PERF hooks applied when they are not there yet (never edits THEME)."""
    global _TREE
    if _TREE is None:
        tmp = Path(tempfile.mkdtemp(prefix='hwy-perf-tree-')) / 'theme'
        shutil.copytree(THEME, tmp, ignore=shutil.ignore_patterns('__pycache__', '.pytest_cache', 'test_*.py'))
        if not (tmp / 'pilot-budget.js').is_file() or not re.search(GRID_TAKES, (tmp / 'pilot-grid.js').read_text(encoding='utf-8')):
            subprocess.run([sys.executable, str(PERF_DIR / 'apply_perf.py'), str(tmp)], check=True)
        _TREE = tmp
    return _TREE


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
need_ga = pytest.mark.skipif(not (GA_DIR / REL / 'grid_400kv.geojson').is_file(), reason=f'GridAtlas data not at {GA_DIR}')


@pytest.fixture(scope='module')
def served():
    tree = _tree()
    spec = importlib.util.spec_from_file_location('inject_hwy', tree / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    site = Path(tempfile.mkdtemp(prefix='hwy-perf-site-'))
    vers = inj.copy_assets(site); inj.sync_pilot(site, vers)
    (site / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    (site / 'favicon.ico').write_bytes(b'')
    (site / 'theme').mkdir(exist_ok=True); (site / 'theme' / 'play-index.json').write_text('{}')

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(site)))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{srv.server_address[1]}/pilot/index.html'
    srv.shutdown(); shutil.rmtree(site, ignore_errors=True)


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(**({'executable_path': CH} if CH else {}))
        yield b
        b.close()


INIT = r"""
(() => {
  localStorage.setItem('p-grid-on', JSON.stringify({ '400': true, '275': true, '132': true, '66': true, subs: true }));
  localStorage.setItem('p-darkfx-on', '1');
  const raf = window.requestAnimationFrame.bind(window);
  window.__hw = { work: [], on: false, flush: true };
  window.requestAnimationFrame = cb => raf(t => {
    const s = performance.now(); cb(t);
    if (__hw.on) {
      if (__hw.flush) { const c = document.getElementById('pv'); try { c && c.getContext('2d').getImageData(0, 0, 1, 1); } catch (e) {} }
      __hw.work.push(performance.now() - s);
    }
  });
})();
"""
BENCH_JS = r"""() => {
  const c = document.createElement('canvas'); c.width = 780; c.height = 1688; const g = c.getContext('2d');
  const t = performance.now(); let s = 0;
  for (let k = 0; k < 4; k++) {
    g.clearRect(0, 0, 780, 1688); g.beginPath();
    for (let i = 0; i < 6000; i++) { const a = i * 0.618, r = (i % 700) + 20; s += Math.sqrt(r) * Math.sin(a); g.moveTo(390 + Math.cos(a) * r, 844 + Math.sin(a) * r); g.lineTo(390 + Math.cos(a + .05) * (r + 9), 844 + Math.sin(a + .05) * (r + 9)); }
    g.strokeStyle = '#4080ff'; g.lineWidth = 2; g.stroke(); g.getImageData(0, 0, 1, 1);
  }
  return performance.now() - t + (s > 1e99 ? 1 : 0);
}"""
# per-frame structural probe: a last layer that records the budget's pool and the label/node counts each frame
PROBE_JS = r"""() => {
  window.__probe = [];
  PILOT.addLayer({ id: '__probe', order: 1e6, wide: true, maxLod: 9, draw: (g, v) => {
    const b = PILOT.budget, c = b ? b.caps(v) : null, gs = PILOT.layer('grid-subs');
    __probe.push({ lod: v.lod, jump: c && c.jump, cap: c && c.seg, given: b ? b.frameGiven() : 0, nodes: gs && gs._drawn ? gs._drawn.length : 0, nodeCap: c && c.nodes, labelCap: c && c.labels });
  } });
}"""


def _p(a, q):
    a = sorted(a)
    return a[min(len(a) - 1, int(len(a) * q))] if a else 0


def _open(browser, url, at, extra=''):
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True, device_scale_factor=3)
    ctx.add_init_script(INIT)
    reqs = []

    def route(r):
        u = r.request.url
        m = GA_HOSTS.match(u)
        if m and (GA_DIR / m.group(1)).is_file():
            return r.fulfill(path=str(GA_DIR / m.group(1)), headers={'access-control-allow-origin': '*', 'content-type': 'application/json'})
        if SAT_TILE.match(u) and _tile_jpeg():
            return r.fulfill(body=_tile_jpeg(), headers={'access-control-allow-origin': '*', 'content-type': 'image/jpeg'})
        if 'ukpn-secondary-site-transformers.zip' in u and UKPN_ZIP.is_file():
            return r.fulfill(path=str(UKPN_ZIP), headers={'access-control-allow-origin': '*', 'content-type': 'application/zip'})
        return r.abort()
    ctx.route(re.compile(r'^https?://(?!127\.0\.0\.1).*'), route)
    ctx.on('request', lambda q: reqs.append((q.url, __import__('time').time())))
    pg = ctx.new_page(); errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url + f'#at={at[0]},{at[1]},{at[2]}&dark=10&darkg=wire{extra}', wait_until='load')
    pg.wait_for_function('window.PILOT && PILOT.budget && PILOT.layers().length > 8', timeout=30000)
    pg.evaluate("() => { PILOT.stop && PILOT.stop(); const r = PILOT.layer('repd'); if (r) { PILOT.setLayerVisible('repd', true); r._api && r._api.load && r._api.load().catch(() => {}); } }")
    return ctx, pg, errs, reqs


_JPEG = None


def _tile_jpeg():
    """One fixed 256 px JPEG with texture (about the size of a real imagery tile), made once; None without Pillow."""
    global _JPEG
    if _JPEG is None:
        try:
            import io, random
            from PIL import Image
            rnd = random.Random(7); im = Image.new('RGB', (256, 256))
            im.putdata([(60 + rnd.randrange(60), 70 + rnd.randrange(60), 50 + rnd.randrange(40)) for _ in range(256 * 256)])
            b = io.BytesIO(); im.save(b, 'JPEG', quality=80); _JPEG = b.getvalue()
        except Exception:
            _JPEG = b''
    return _JPEG or None


def _load():
    try:
        return round(os.getloadavg()[0], 2)
    except OSError:
        return None


TAKE_SPY = r"""() => {
  const b = PILOT.budget; window.__takes = {};
  const wrap = name => { const f = b[name]; if (!f) return; b[name] = function (id, want) { const g = f.call(b, id, want); const t = __takes[id] || (__takes[id] = { calls: 0, want: 0, given: 0 }); t.calls++; t.want += +want || 0; t.given += g; return g; }; };
  wrap('take'); wrap('takeThin');
  // the level-of-detail law (A7): takeEven(id, {kind: n}, out) and takeEvenN(id, wants, n, grants) share the same pool
  const sum = (o, n) => { let t = 0; if (n == null) { for (const k in o) if (!['ratio', 'want', 'given', 'short'].includes(k)) t += +o[k] || 0; } else for (let i = 0; i < n; i++) t += +o[i] || 0; return t; };
  const note = (id, want, given) => { const t = __takes[id] || (__takes[id] = { calls: 0, want: 0, given: 0 }); t.calls++; t.want += want; t.given += given; };
  if (b.takeEven) { const f = b.takeEven; b.takeEven = function (id, wants, out) { const o = f.call(b, id, wants, out); note(id, sum(wants), o.given); return o; }; }
  if (b.takeEvenN) { const f = b.takeEvenN; b.takeEvenN = function (id, wants, n, grants) { const g = f.call(b, id, wants, n, grants); note(id, sum(wants, n), g); return g; }; }
}"""
GRAD_SPY = r"""() => {
  const l = PILOT.layer('horizon'); window.__grad = { frames: 0, calls: 0, on: false };
  const proto = CanvasRenderingContext2D.prototype, cg = proto.createLinearGradient;
  proto.createLinearGradient = function () { if (__grad.on) __grad.calls++; return cg.apply(this, arguments); };
  if (l && l.draw) { const d = l.draw; l.draw = function () { __grad.on = true; __grad.frames++; try { return d.apply(this, arguments); } finally { __grad.on = false; } }; }
  return !!l;
}"""
RESULTS = {}


def _calibrate(ctx, pg):
    cdp = ctx.new_cdp_session(pg)
    host = min(pg.evaluate(BENCH_JS) for _ in range(3))
    rate = REF_PHONE_BENCH_MS / host
    rate = min(8.0, rate) if rate >= 1.5 else 1.0   # throttling a near-phone host is non-linear: scale instead
    cdp.send('Emulation.setCPUThrottlingRate', {'rate': rate})
    thr = min(pg.evaluate(BENCH_JS) for _ in range(2))
    return {'host_ms': round(host, 1), 'rate': round(rate, 2), 'throttled_ms': round(thr, 1), 'scale': REF_PHONE_BENCH_MS / thr}


def _measure(pg, seconds):
    pg.evaluate("__hw.work = []; __hw.on = true; PILOT.budget && PILOT.budget._reset()")
    pg.wait_for_timeout(int(seconds * 1000))
    pg.evaluate("__hw.on = false")
    return pg.evaluate("__hw.work.slice()")


def _report(name, cal, work, pg=None):
    eq = [w * cal['scale'] for w in work]
    r = {'scenario': name, 'frames': len(work), 'p50': round(_p(eq, .5), 1), 'p95': round(_p(eq, .95), 1), 'max': round(max(eq or [0]), 1),
         'raw_p50': round(_p(work, .5), 1), 'raw_p95': round(_p(work, .95), 1), 'load1': _load(), 'cpus': os.cpu_count(),
         'strict': STRICT, **cal}
    if pg is not None:
        d = pg.evaluate('PILOT.debug()'); r['layers_ms'] = sorted([[l['id'], l['ms']] for l in d['layers'] if l['ms'] > 0.05], key=lambda x: -x[1])[:8]
        r['budget'] = pg.evaluate('PILOT.budget.stats()'); r['budget'].pop('log', None); r['budget'].pop('released', None)
        r['takes'] = pg.evaluate('window.__takes || null')
    RESULTS[name] = r
    out = HERE / 'perf-results.jsonl'
    try:
        with out.open('a') as f:
            f.write(json.dumps(r) + '\n')
    except OSError:
        pass
    print(json.dumps(r))
    return r


def _gate_times(r, name):
    p50, p95, mx = TARGETS[name]
    bad = []
    if p50 is not None and r['p50'] > p50: bad.append(f'p50 {r["p50"]} > {p50} ms')
    if p95 is not None and r['p95'] > p95: bad.append(f'p95 {r["p95"]} > {p95} ms')
    if mx is not None and r['max'] > mx: bad.append(f'max {r["max"]} > {mx} ms')
    assert r['frames'] >= 5, f'{name}: too few frames measured ({r})'
    if bad and STRICT:
        pytest.fail(f'{name} phone-equivalent frame time over budget: {", ".join(bad)} ({r})')


def _structural(pg):
    pr = pg.evaluate('__probe.slice(-400)')
    lab = pg.evaluate('PILOT.labels()')
    assert pr, 'probe layer never drew'
    for f in pr:
        assert f['given'] <= f['cap'], f'segments over the shared pool: {f}'
        assert f['nodes'] <= f['nodeCap'], f'substation markers over cap: {f}'
    assert len(lab['drawn']) <= lab['cap'] <= max(f['labelCap'] for f in pr), f'labels over cap: {len(lab["drawn"])} / {lab["cap"]}'
    return pr


@browser_only
@need_ga
def test_cruise_all_layers_lod3(served, browser):
    ctx, pg, errs, reqs = _open(browser, served, (LONDON[0], LONDON[1], 12000))
    pg.wait_for_function("PILOT.layer('grid') && PILOT.debug().layers.find(l => l.id === 'grid').ms > 0", timeout=60000)
    pg.wait_for_timeout(2500)
    pg.evaluate(PROBE_JS)
    cal = _calibrate(ctx, pg)
    pg.evaluate("PILOT.setSpeed(400)")
    r = _report('cruise', cal, _measure(pg, 6), pg)
    pr = _structural(pg)
    assert max(f['lod'] for f in pr) >= 3
    assert not errs, errs
    ctx.close()
    _gate_times(r, 'cruise')


@browser_only
@need_ga
def test_whole_network_view(served, browser):
    ctx, pg, errs, reqs = _open(browser, served, (53.5, -2.0, 600000))
    if (pg.evaluate('PILOT.maxAlt || 0') or 0) < 600000:
        ctx.close(); pytest.skip('core has no ZOOMOUT ceiling yet (PILOT.maxAlt < 600 km)')
    pg.evaluate(TAKE_SPY)
    # v2: 132 / 66 kV are released after the first paint at ANY height (addendum 2), never before it
    pg.wait_for_function('PILOT.budget.painted()', timeout=30000)
    # 132 / 66 kV either wait at the gate and are released, or are first asked for after the paint (no hold needed)
    for _ in range(120):
        st = pg.evaluate("(() => { const r = PILOT.budget.stats().released; return ['132', '66'].map(k => r.some(x => x.kind === k)); })()")
        asked = [any(f'grid_{k}kv' in u for u, t in reqs) for k in ('132', '66')]
        if all(a or b for a, b in zip(st, asked)):
            break
        pg.wait_for_timeout(250)
    else:
        raise AssertionError(f'132/66 kV never requested at national height: released {st}, requested {asked}')
    log = pg.evaluate('PILOT.budget.stats().log')
    paint = [e[1] for e in log if e[0] == 'paint']
    rel = [e[2] for e in log if e[0] == 'release' and e[1] in ('132', '66')]
    assert not paint or not rel or min(rel) >= paint[0], f'132/66 kV released before the first paint: {log}'
    pg.wait_for_timeout(1500)
    pg.evaluate(PROBE_JS)
    cal = _calibrate(ctx, pg)
    r = _report('national', cal, _measure(pg, 6), pg)
    pr = _structural(pg)
    assert pr[-1]['lod'] == 5 and pr[-1]['cap'] <= 2500, pr[-1]
    got = [u for u, _ in reqs if re.search(r'grid_(132|66)kv\.geojson', u)]
    assert any('132' in u for u in got) and any('66kv' in u for u in got), f'132/66 kV never requested at 600 km: {got}'
    c = pg.evaluate('PILOT.budget.caps()')
    assert c['thin'] == ['132', '66'] and c['thinSeg'] > 0 and c['aggregate']['sec'] == 'glow', c
    tk = r.get('takes') or {}
    if re.search(ZOOM_TAKES, _src('pilot-zoomout.js')):   # PERF fix 2 folded: spy it
        assert tk.get('zoom-wide', {}).get('calls'), f'zoom-wide never took from the pool: {tk}'
    assert not errs, errs
    ctx.close()
    _gate_times(r, 'national')


@browser_only
@need_ga
def test_hyperjump_london_glasgow(served, browser):
    ctx, pg, errs, reqs = _open(browser, served, (LONDON[0], LONDON[1], 3000))
    pg.wait_for_timeout(3500)
    pg.evaluate(PROBE_JS)
    cal = _calibrate(ctx, pg)
    pg.evaluate("__hw.work = []; __hw.on = true; PILOT.budget._reset(); window.__jt = {}; __jt.ev = []; ['depart', 'arrive', 'steer:cancel'].forEach(n => PILOT.on(n, d => { __jt.ev.push([n, d && d.source, PILOT.budget.jumping(), Math.round(performance.now())]); setTimeout(() => { __jt.jumping = __jt.jumping || PILOT.budget.jumping(); }, 0); }))")
    t0 = __import__('time').time()
    pg.evaluate(f"""() => {{
      const nav = window.gridatlas && gridatlas.navigate, t = {{ lat: {GLASGOW[0]}, lon: {GLASGOW[1]} }};
      __jt.api = nav ? 'gridatlas.navigate' : 'PILOT.flyTo';
      // navigate resolves its target first, so the core 'depart' fires a tick later: read the budget on that event
      PILOT.on('depart', () => {{ if (PILOT.budget.jumping()) __jt.jumping = true; }});
      const p = nav ? nav(t, {{ speed: 'hyper', via: 'arc' }}) : PILOT.flyTo(t.lat, t.lon, {{ fast: true, label: 'Glasgow', source: 'hyperjump' }});
      p.then(() => {{ __jt.done = performance.now(); }}, e => {{ __jt.err = String(e && e.message || e); }});
      if (PILOT.budget.jumping()) __jt.jumping = true;
    }}""")
    pg.wait_for_function('__jt.done || __jt.err', timeout=180000, polling=250)
    t1 = __import__('time').time()
    pg.evaluate("__hw.on = false")
    jt = pg.evaluate('__jt')
    assert not jt.get('err'), jt
    assert jt.get('jumping'), f'the budget did not see the jump start (depart event): {jt}'
    r = _report('jump', cal, pg.evaluate('__hw.work.slice()'), pg)
    pr = _structural(pg)
    during = [f for f in pr if f['jump']]
    assert during and all(f['cap'] <= 1500 and f['labelCap'] <= 2 for f in during), 'jump overlay not applied'
    started = [u for u, t in reqs if t0 < t < t1 and GATED.search(u)]
    assert not started, f'gated loads started during the jump: {started}'
    assert not errs, errs
    ctx.close()
    _gate_times(r, 'jump')


@browser_only
@need_ga
def test_street_with_ukpn(served, browser):
    if not UKPN_ZIP.is_file():
        pytest.skip(f'UKPN archive not at {UKPN_ZIP}')
    ctx, pg, errs, reqs = _open(browser, served, (LONDON[0], LONDON[1], 300))
    pg.wait_for_function("(() => { const l = PILOT.debug().layers.find(l => l.id === 'ukpn'); return l && l.ms > 0; })()", timeout=90000)
    for _ in range(120):   # the layer can report draw time before the gated archive request starts
        if any('ukpn-secondary' in u for u, t in reqs):
            break
        pg.wait_for_timeout(250)
    first = min(t for u, t in reqs if 'ukpn-secondary' in u)
    boot = min(t for u, t in reqs if u.endswith('pilot/index.html') or '/pilot/index.html' in u)
    early = round(first - boot, 2) if first - boot < 1.4 else None
    pg.wait_for_timeout(1500)
    pg.evaluate(PROBE_JS)
    cal = _calibrate(ctx, pg)
    pg.evaluate("PILOT.setSpeed(60)")
    r = _report('street', cal, _measure(pg, 6), pg)
    _structural(pg)
    assert not errs, errs
    ctx.close()
    _gate_times(r, 'street')
    if early is not None:
        msg = f'UKPN archive requested {early} s after load, inside the first-paint hold (1.5 s)'
        if 'gateOpen' not in _src('pilot-ukpn.js'):   # the Worker fetch bypasses window.fetch: the gate must sit in load()
            pytest.xfail(msg + ': load-gate hunk not folded yet (/tmp/vk/build/WP14/HUNKS/WP23-pilot-ukpn-load-gate.diff for WP23)')
        pytest.fail(msg)


@browser_only
@need_ga
def test_star_pose_cruise(served, browser):
    """Star pose (900 m above ground, pitch -28 degrees) cruising over London with the Highway composition: dimmed
    satellite near the camera, wire to the horizon, all grid layers on. Uses PILOT.highway.star() once SV-1 is folded."""
    ctx, pg, errs, reqs = _open(browser, served, (LONDON[0], LONDON[1], STAR['agl']), extra='&darkg=dim&mode=sat')
    pose = pg.evaluate(f"""() => {{
      if (window.PILOT.highway && PILOT.highway.star) {{ PILOT.highway.star(); return 'PILOT.highway.star'; }}
      const p = {STAR['pitchDeg']} * Math.PI / 180, d = {STAR['agl']} / Math.tan(-p);
      PILOT.flyTo({LONDON[0]}, {LONDON[1]}, {{ instant: true, alt: {STAR['agl']}, dist: d, pitch: p, hdg: 0, beacon: false, label: 'star' }});
      return 'PILOT.flyTo(instant)';
    }}""")
    pg.wait_for_function("PILOT.layer('grid') && PILOT.debug().layers.find(l => l.id === 'grid').ms > 0", timeout=60000)
    pg.wait_for_timeout(2500)
    cam = pg.evaluate('PILOT.camLL()')
    assert abs(cam['agl'] - STAR['agl']) < 60 and abs(cam['pitch'] * 180 / 3.141592653589793 - STAR['pitchDeg']) < 2, (pose, cam)
    pg.evaluate(TAKE_SPY); pg.evaluate(PROBE_JS); has_h = pg.evaluate(GRAD_SPY)
    cal = _calibrate(ctx, pg)
    pg.evaluate("PILOT.setSpeed(250)")
    r = _report('star', cal, _measure(pg, 6), pg)
    r['pose'] = pose
    gr = pg.evaluate('window.__grad'); RESULTS['horizon_grad'] = {'layer': has_h, **gr}
    tiles = [u for u, _ in reqs if SAT_TILE.match(u)]
    r['sat_tiles'] = len(tiles)
    _structural(pg)
    assert not errs, errs
    ctx.close()
    _gate_times(r, 'star')


def test_fix4_horizon_gradient_cached():
    """PERF fix 4 (WP18 / SV-2): createLinearGradient at most once in 60 steady frames (spied in the star scenario)."""
    g = RESULTS.get('horizon_grad')
    if not g:
        pytest.skip('star-pose scenario did not run in this session')
    if not g.get('layer') or g['frames'] < 30:
        pytest.skip(f'horizon layer not seen drawing: {g}')
    per60 = g['calls'] * 60.0 / g['frames']
    if per60 > 1:
        pytest.xfail(f'PERF fix 4 not folded yet: horizon makes {per60:.0f} gradients per 60 frames ({g}); WP18 / SV-2 owns pilot-horizon.js')


def test_stats_are_extensible_and_honest():
    """Review R4: stats() carries core stage timings when the core reports them and takes extra sources; a missing or
    failing source reads 'not run', never 0; report() is one plain line with no device model claimed."""
    r = _node_eval("b => { b.statsExtra('boom', () => { throw new Error('x'); }); b.statsExtra('n', () => 3); const s = b.stats(); return { core: s.core, boom: s.boom, n: s.n, rep: b.report() }; }")
    assert r['core'] == 'not run' and r['boom'] == 'not run' and r['n'] == 3, r
    assert 'ground not timed' in r['rep'] and 'screen 390x844' in r['rep'] and 'iPhone' not in r['rep'], r['rep']
