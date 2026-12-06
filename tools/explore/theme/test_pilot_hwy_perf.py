"""Grid Highway phone budget: frame-time and budget gate, headless and CPU-throttled (Grid Highway lane PERF, GOVERNOR-47).

What it proves (390x844 @3x, touch, mobile, all grid layers on: 400/275/132/66 kV, substations, UKPN, REPD, DARK wire + effects):
  1. Static: the budget table is monotone (caps never grow as the view climbs), the jump overlay is under every tier,
     phone labels <= 8 near / <= 3 country-wide / <= 2 in a jump, the country-wide segment pool <= 2,500, and the
     budget module loads first so its fetch gate wraps every module.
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
     Set HWY_PERF_STRICT=0 to report frame times without failing on them (the structural gates always apply).

Data: real GridAtlas atlas-v9 files and the pinned UKPN archive, served from local checkouts by request routing
(HWY_GA_DIR, HWY_UKPN_ZIP); the scenario that needs a missing file is skipped, never faked. Every other host is blocked.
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
TARGETS = {'cruise': (33, 50, None), 'national': (33, 50, None), 'jump': (None, 50, 120), 'street': (None, 50, None)}
GATED = re.compile(r'ukpn-secondary-site-transformers\.zip|repd_browser_registry_\d+\.json|grid_(132|66)kv\.geojson|(^|/)(pilot-)?graph\.json')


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


def test_budget_table_is_monotone_and_jump_is_lowest():
    b = _node_eval('b => ({T: b.TIERS, J: b.JUMP, Q: b.QUALITY})')
    T, J = b['T'], b['J']
    assert [t['lod'] for t in T] == [0, 1, 2, 3, 4, 5]
    for a, c in zip(T, T[1:]):
        for k in ('seg', 'nodes', 'repdMax'):
            assert c[k] <= a[k], f'{k} grows from lod {a["lod"]} to {c["lod"]}'
        assert c['labels'][0] <= a['labels'][0] and c['subsMin'] >= a['subsMin']
        assert set(c['kinds']) <= set(a['kinds'])
    assert T[0]['labels'][0] <= 8 and T[5]['labels'][0] <= 3 and J['labels'][0] <= 2, 'phone label caps'
    assert T[5]['seg'] <= 2500 and T[4]['seg'] <= 2500, 'country-wide segment pool'
    assert T[4]['kinds'] == ['400', '275'] and T[5]['kinds'] == ['400', '275'], 'transmission only when high'
    assert not T[3]['ukpn'] and T[0]['ukpn'] == 'points', 'UKPN only at close range'
    assert all(J['seg'] <= t['seg'] and J['nodes'] <= t['nodes'] for t in T) and J['repdMax'] == 0 and not J['ukpn']
    assert [q['dpr'] for q in b['Q']] == sorted([q['dpr'] for q in b['Q']], reverse=True)


def test_snap_keeps_connectivity_and_dedupes():
    out = _node_eval('b => Array.from(b.snap([[51, 0, 51, 0.1, 51, 0.2], [51, 0.2, 51, 0.1]], 2500))')
    assert len(out) % 4 == 0 and 4 <= len(out) <= 16, out   # the reversed duplicate adds nothing


def test_budget_loads_first():
    spec = importlib.util.spec_from_file_location('inject_static', _tree() / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    assert inj.PILOT_MODULE_ORDER[0] == 'budget', 'pilot-budget.js must load right after pilot.js (its fetch gate wraps every module)'
    js = (_tree() / 'pilot.js').read_text(encoding='utf-8')
    assert 'PILOT.dprCap' in js and 'PILOT.budget.labelCap' in js
    assert "P.budget.take('grid'" in (_tree() / 'pilot-grid.js').read_text(encoding='utf-8')


# ------------------------------------------------------------------ tree + server
_TREE = None


def _tree():
    """A scratch copy of THEME with the PERF hooks applied when they are not there yet (never edits THEME)."""
    global _TREE
    if _TREE is None:
        tmp = Path(tempfile.mkdtemp(prefix='hwy-perf-tree-')) / 'theme'
        shutil.copytree(THEME, tmp, ignore=shutil.ignore_patterns('__pycache__', '.pytest_cache', 'test_*.py'))
        if not (tmp / 'pilot-budget.js').is_file() or "P.budget.take('grid'" not in (tmp / 'pilot-grid.js').read_text(encoding='utf-8'):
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
        m = re.match(r'^https://ventusltd\.github\.io/gridatlas/(.*?)(\?.*)?$', u)
        if m and (GA_DIR / m.group(1)).is_file():
            return r.fulfill(path=str(GA_DIR / m.group(1)), headers={'access-control-allow-origin': '*', 'content-type': 'application/json'})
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
         'raw_p50': round(_p(work, .5), 1), **cal}
    if pg is not None:
        d = pg.evaluate('PILOT.debug()'); r['layers_ms'] = sorted([[l['id'], l['ms']] for l in d['layers'] if l['ms'] > 0.05], key=lambda x: -x[1])[:8]
        r['budget'] = pg.evaluate('PILOT.budget.stats()'); r['budget'].pop('log', None); r['budget'].pop('released', None)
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
    pg.wait_for_timeout(3000)
    pg.evaluate(PROBE_JS)
    cal = _calibrate(ctx, pg)
    r = _report('national', cal, _measure(pg, 6), pg)
    pr = _structural(pg)
    assert pr[-1]['lod'] == 5 and pr[-1]['cap'] <= 2500, pr[-1]
    late = [u for u, _ in reqs if re.search(r'grid_(132|66)kv\.geojson', u)]
    assert not late, f'132/66 kV fetched at the country-wide view (not drawn there): {late}'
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
    pg.evaluate("__hw.work = []; __hw.on = true; PILOT.budget._reset(); window.__jt = {}")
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
    assert jt.get('jumping'), 'the budget did not see the jump start (depart event)'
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
    assert first - boot >= 1.4, 'UKPN archive requested before the first-paint hold (1.5 s)'
    pg.wait_for_timeout(1500)
    pg.evaluate(PROBE_JS)
    cal = _calibrate(ctx, pg)
    pg.evaluate("PILOT.setSpeed(60)")
    r = _report('street', cal, _measure(pg, 6), pg)
    _structural(pg)
    assert not errs, errs
    ctx.close()
    _gate_times(r, 'street')
