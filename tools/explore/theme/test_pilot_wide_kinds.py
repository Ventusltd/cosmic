"""WIDE-132 (builder B11, owner addendum 21): a voltage the visitor has switched on is drawn at every height.

Owner, 2026-12-06 18:14, on the live build at 302,973 m with "132 kV lines" switched on: "132kV lines don't render in the
majestic satelite view with altitude raised". Rule: a layer the visitor has switched on is drawn at every height; thinned
and dimmed from high up, never dropped without words. The bar is GridAtlas (every voltage at every zoom, journey G1).

No browser (node and source):
  - PILOT.budget.caps(v): kinds + thin holds all four voltages at each of the six levels (and in a jump);
  - pilot-zoomout.js takes its thin kinds, width and alpha from the caps and segments from takeThin; no voltage colour
    literal for 132 / 66 kV (colours come from the modules' own tables); takeThin has at least one caller;
  - pilot-grid.js (the theme's, or the theme's with /tmp/vk/build/B11/HUNKS/pilot-grid.js.diff applied in a scratch
    copy) takes full and thin kinds from the caps and its small print no longer says only the higher voltages draw;
  - the three modules in node with the real GridAtlas atlas-v9 files: 132 kV stroked at levels 3, 4 and 5, 66 kV at 4
    and 5, thin from 25 km up; switched off, neither is stroked nor fetched; a spent pool drops 66 kV before 132 kV and
    never cuts 400 kV, and the row says so.
Browser (one run, 390x844, dark wire ground so ink is countable): ink in the voltage's own colour on the canvas at 13 km
and 300 km over 52.5, -1.5 (and at 13 km over London, pitched 28 degrees, K05's case) for 132 kV, at 4 km and 300 km for 66 kV (the 4 km view over
53.40, -1.25: there is no 66 kV line within 26 km of 52.5, -1.5 in atlas-v9, so a 4 km view there is empty in
GridAtlas too); none with the voltage off (substation squares, which share the class colours, are switched off). Then frame
work before (train 3 tree at 3d3f4f9, unchanged) and after (this tree) at 12, 60 and 300 km with all four voltages on,
with WP14's harness (test_pilot_hwy_perf.py: calibration, phone-equivalent scale); reported, never gated
(WIDE_PERF_STRICT=1 gates on WP14's national targets).
Run: python3 -m pytest -q -x tools/explore/theme/test_pilot_wide_kinds.py
"""
from __future__ import annotations

import colorsys, functools, http.server, importlib.util, json, os, re, shutil, socketserver, subprocess, sys, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
GA_DATA = Path(os.environ.get('GA_DATA', '/home/claude/gridatlas/atlas/releases/202608300453-atlas-v9/data'))
HUNK = Path(os.environ.get('WIDE_GRID_HUNK', '/tmp/vk/build/B11/HUNKS/pilot-grid.js.diff'))
BEFORE_SHA = os.environ.get('WIDE_BEFORE_SHA', '3d3f4f9')   # the train 3 tree this branch is rebased on
COSMIC = Path(os.environ.get('WIDE_COSMIC', '/home/claude/cosmic'))
STRICT = os.environ.get('WIDE_PERF_STRICT', '0') == '1'
KV = ('400', '275', '132', '66')
need_node = pytest.mark.skipif(not shutil.which('node'), reason='node not installed')
need_ga = pytest.mark.skipif(not (GA_DATA / 'grid_132kv.geojson').is_file(), reason=f'GridAtlas data not at {GA_DATA}')


def _src(name):
    return (HERE / name).read_text(encoding='utf-8')


_GRID = None


def _grid_js() -> Path:
    """The theme's pilot-grid.js when it already takes its kinds from the caps; else a scratch copy with the hunk."""
    global _GRID
    if _GRID is None:
        own = HERE / 'pilot-grid.js'
        if 'kindsFor(' in own.read_text(encoding='utf-8') or not HUNK.is_file():
            _GRID = own
        else:
            tmp = Path(tempfile.mkdtemp(prefix='wide-grid-'))
            shutil.copyfile(own, tmp / 'pilot-grid.js')
            subprocess.run(['patch', '-s', str(tmp / 'pilot-grid.js'), str(HUNK)], check=True, capture_output=True)
            _GRID = tmp / 'pilot-grid.js'
    return _GRID


def _node_budget(expr):
    js = ('global.window={PILOT:{module(){},layers(){return[]},on(){},ready(){}},innerWidth:390,innerHeight:844,devicePixelRatio:3};'
          + _src('pilot-budget.js') + f';process.stdout.write(JSON.stringify(({expr})(window.PILOT.budget)))')
    return json.loads(subprocess.run(['node', '-e', js], capture_output=True, text=True, check=True, timeout=30).stdout)


def _harness(scen):
    r = subprocess.run(['nice', 'node', str(HERE / 'wide_kinds_harness.js'), str(HERE), str(_grid_js()), str(GA_DATA), json.dumps(scen)],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout)


# ------------------------------------------------------------------ no browser
@need_node
def test_caps_hold_every_voltage_at_every_level():
    c = _node_budget("b => [0, 1, 2, 3, 4, 5].map(l => b.caps({ lod: l, w: 390, h: 844, cam: { agl: [300, 1500, 4000, 13000, 60000, 300000][l] } }))")
    for x in c:
        assert sorted(x['kinds'] + x['thin']) == sorted(KV), f"lod {x['lod']}: {x['kinds']} + {x['thin']}"
        assert x['thinPx'] <= 1.5 and x['thinAlpha'] < 1, x


def test_zoomout_takes_kinds_and_segments_from_the_budget():
    js = _src('pilot-zoomout.js')
    assert "evenShare('zoom-wide'" in js and 'B.takeEven' in js and 'B.takeThin(' in js and 'B.take(' in js, 'zoom-wide shares one allowance (pool + thin reserve)'
    assert 'one ratio' in js and 'coarser' in js and 'LVL[6]' in js, 'K05: one ratio for every voltage, coarser geometry before any gap'
    assert 'c.thinPx' in js and 'c.thinAlpha' in js and 'caps(v)' in js, 'thin width and alpha from PILOT.budget.caps(v)'
    for lit in ('#33e666', '#ffab2e', '#b200ff', '#00cc00'):
        assert lit not in js.lower(), f'colour literal {lit} in pilot-zoomout.js: take it from the modules\' tables'
    assert 'api.col(k)' in js and 'P.lines3d.colour' in js
    assert 'not live' in js and 'http://' not in js and 'https://' not in js


def test_takethin_has_a_caller():
    callers = [p.name for p in HERE.glob('pilot*.js') if p.name != 'pilot-budget.js' and 'takeThin(' in p.read_text(encoding='utf-8')]
    assert 'pilot-zoomout.js' in callers, callers


def test_grid_takes_kinds_from_caps_and_says_so():
    g = _grid_js().read_text(encoding='utf-8')
    assert 'P.budget.caps(v)' in g and 'kindsFor(v)' in g, 'pilot-grid.js: kinds and thin kinds from PILOT.budget.caps(v)'
    # B11's own share (evenShare) or A7's diff on top of it (relay 1935: takeEvenN with the law, the data box without it)
    assert ("evenShare('grid', wants" in g and 'B.takeEven' in g and 'B.takeThin(id' in g) or ("B.takeEvenN('grid'" in g and 'B.takeThin' in g), 'pilot-grid.js: one ratio for every voltage (takeEven, else take + takeThin)'
    assert ('v.wide' in g and 'B.seenSeg' in g) or 'B.seenSegLL(ll, s, 50)' in g, 'pilot-grid.js: the pool is charged to what is on screen (A7 seenSeg, else the screen box; K05 H3)'
    assert 'lodKinds(' in g, "today's table stays as the fallback without the budget"
    assert 'far away only the higher voltages draw' not in g
    assert 'drawn at every height' in g
    assert "P.on('zoomout:thin'" in g and 'rowNote: true' in g


SCEN_ALL = {'on': {'400': True, '275': True, '132': True, '66': True, 'subs': True},
            'levels': [{'lod': 2, 'agl': 4000, 'lat': 53.40, 'lon': -1.25}, {'lod': 3, 'agl': 13000, 'lat': 52.5, 'lon': -1.5},
                       {'lod': 3, 'agl': 13000, 'lat': 52.5, 'lon': -1.5, 'wideKm': 30}, {'lod': 3, 'agl': 13000, 'lat': 51.5072, 'lon': -0.1276, 'wideKm': 30},
                       {'lod': 4, 'agl': 60000, 'lat': 52.5, 'lon': -1.5}, {'lod': 5, 'agl': 300000, 'lat': 52.5, 'lon': -1.5},
                       {'lod': 5, 'agl': 600000, 'lat': 54.5, 'lon': -2.5}]}


@need_node
@need_ga
def test_node_every_switched_on_voltage_is_stroked_at_every_level():
    r = _harness(SCEN_ALL)
    by = {(L['lod'], L['agl']): L for L in r['levels']}
    print(json.dumps([{k: L[k] for k in ('lod', 'agl', 'kv', 'zoom', 'msMedian')} for L in r['levels']]))
    assert by[(2, 4000)]['kv']['66']['segs'] > 0, '66 kV at 4 km'
    for L in r['levels']:
        if L['lod'] == 3:   # K05: 400 and 275 kV alone overfill the pool in the data box; charged to the screen, 132 kV draws
            assert L['kv']['132']['segs'] > 0 and L['kv']['400']['segs'] > 0 and L['kv']['275']['segs'] > 0, f'every voltage between 6 and 25 km: {L["kv"]}'
    for key in ((4, 60000), (5, 300000), (5, 600000)):
        L = by[key]
        for k in KV:
            assert L['kv'][k]['segs'] > 0, f'{k} kV not stroked at {key[1]} m: {L["kv"]}'
        assert L['kv']['132']['thin'] and L['kv']['66']['thin'], f'132 / 66 kV thin from 25 km up: {L["kv"]}'
        assert L['notes'].get('132'), f'the 132 kV row says what happens at {key[1]} m'
    assert 'grid_132kv.geojson' in r['fetched'] and r['fetched'].count('grid_132kv.geojson') == 1, f'132 kV downloaded once: {r["fetched"]}'


@need_node
@need_ga
def test_node_switched_off_is_neither_drawn_nor_fetched():
    sc = dict(SCEN_ALL, on={'400': True, '275': True, '132': False, '66': False, 'subs': True})
    r = _harness(sc)
    for L in r['levels']:
        assert L['kv']['132']['segs'] == 0 and L['kv']['66']['segs'] == 0, L
        assert not L['notes'].get('132') and not L['notes'].get('66'), L['notes']
    assert not any(re.search(r'grid_(132|66)kv', f) for f in r['fetched']), r['fetched']


@need_node
@need_ga
def test_node_spent_pool_keeps_every_voltage_and_says_so():
    # K05 (relay 1841): no voltage waits behind another; coarser geometry first, then one ratio for all
    for q in (0, 1, 2, 3):
        L = _harness(dict(SCEN_ALL, levels=[{'lod': 5, 'agl': 600000, 'lat': 54.5, 'lon': -2.5}], quality=q))['levels'][0]
        print(json.dumps({'q': q, 'kv': L['kv'], 'zoom': L['zoom'], 'notes': L['notes']}))
        for k in KV:
            assert L['kv'][k]['segs'] > 0, f'q{q}: {k} kV not drawn at 600 km: {L["kv"]}'
        z = L['zoom']
        for k in ('132', '66'):
            if z[k]['given'] < z[k]['want'] or z[k]['pack'] > 1:
                assert L['notes'][k] and 'left out' in L['notes'][k], (q, L['notes'])
        r132, r66 = z['132']['given'] / max(1, z['132']['want']), z['66']['given'] / max(1, z['66']['want'])
        assert abs(r132 - r66) < 0.02, f'q{q}: one ratio for every voltage: {z}'


# ------------------------------------------------------------------ browser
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


def _perf_mod():
    spec = importlib.util.spec_from_file_location('wide_perf_harness', HERE / 'test_pilot_hwy_perf.py')
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def _site(theme: Path):
    spec = importlib.util.spec_from_file_location(f'inject_wide_{abs(hash(str(theme)))}', theme / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    site = Path(tempfile.mkdtemp(prefix='wide-site-'))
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
    return srv, site, f'http://127.0.0.1:{srv.server_address[1]}/pilot/index.html'


def _after_tree() -> Path:
    tmp = Path(tempfile.mkdtemp(prefix='wide-after-')) / 'theme'
    shutil.copytree(HERE, tmp, ignore=shutil.ignore_patterns('__pycache__', '.pytest_cache', 'test_*.py', 'perf-results.jsonl'))
    shutil.copyfile(_grid_js(), tmp / 'pilot-grid.js')
    return tmp


def _before_tree() -> Path | None:
    out = Path(tempfile.mkdtemp(prefix='wide-before-'))
    a = subprocess.run(['git', '-C', str(COSMIC), 'archive', BEFORE_SHA, 'tools/explore/theme'], capture_output=True)
    if a.returncode:
        return None
    subprocess.run(['tar', '-x', '-C', str(out)], input=a.stdout, check=True)
    return out / 'tools' / 'explore' / 'theme'


@pytest.fixture(scope='module')
def sites():
    made = {}
    for name, tree in (('after', _after_tree()), ('before', _before_tree())):
        if tree is not None:
            made[name] = _site(tree)
    yield {k: v[2] for k, v in made.items()}
    for srv, site, _ in made.values():
        srv.shutdown(); shutil.rmtree(site, ignore_errors=True)


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(**({'executable_path': CH} if CH else {}))
        yield b
        b.close()


POSE = "([la, lo, agl, pitch]) => { PILOT.stop && PILOT.stop(); return PILOT.flyTo(la, lo, { instant: true, alt: agl, dist: 0, pitch: pitch == null ? -1.45 : pitch, hdg: 0, beacon: false, label: 'wide test', source: 'test' }).then(() => PILOT.camLL()); }"
# pixels whose hue is within 18 degrees of the voltage colour's hue, saturated and not dark (thin strokes are 50 % alpha)
INK = r"""(col) => {
  const c = document.getElementById('pv'), g = c.getContext('2d'), d = g.getImageData(0, 0, c.width, c.height).data;
  const hex = col.replace('#', ''), r0 = parseInt(hex.slice(0, 2), 16) / 255, g0 = parseInt(hex.slice(2, 4), 16) / 255, b0 = parseInt(hex.slice(4, 6), 16) / 255;
  const hue = (r, g, b) => { const mx = Math.max(r, g, b), mn = Math.min(r, g, b), dl = mx - mn; if (!dl) return [0, 0, mx];
    let h = mx === r ? ((g - b) / dl) % 6 : mx === g ? (b - r) / dl + 2 : (r - g) / dl + 4; h *= 60; if (h < 0) h += 360; return [h, dl / mx, mx]; };
  const H0 = hue(r0, g0, b0)[0]; let n = 0;
  for (let i = 0; i < d.length; i += 4) { const [h, s, v] = hue(d[i] / 255, d[i + 1] / 255, d[i + 2] / 255); const dh = Math.min(Math.abs(h - H0), 360 - Math.abs(h - H0)); if (dh < 18 && s > 0.45 && v > 0.18) n++; }
  return n;
}"""
# which layers stroke or fill in a colour of the voltage's hue (one frame), so an off-state residue is named, not guessed
SPY = r"""(col) => new Promise(done => {
  const P = window.PILOT, proto = CanvasRenderingContext2D.prototype, hex = col.replace('#', '');
  const hueOf = (r, g, b) => { const mx = Math.max(r, g, b), mn = Math.min(r, g, b), dl = mx - mn; if (!dl || mx < 40) return -1;
    let h = mx === r ? ((g - b) / dl) % 6 : mx === g ? (b - r) / dl + 2 : (r - g) / dl + 4; h *= 60; return h < 0 ? h + 360 : h; };
  const parse = c => { if (typeof c !== 'string') return -1; let m = /^#([0-9a-f]{6})/i.exec(c); if (m) return hueOf(...[0, 2, 4].map(i => parseInt(m[1].slice(i, i + 2), 16)));
    m = /^rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)/i.exec(c); return m ? hueOf(+m[1], +m[2], +m[3]) : -1; };
  const H0 = hueOf(...[0, 2, 4].map(i => parseInt(hex.slice(i, i + 2), 16))), hit = {}, near = c => { const h = parse(c); return h >= 0 && Math.min(Math.abs(h - H0), 360 - Math.abs(h - H0)) < 18; };
  let cur = null; const keep = [];
  P.layers().forEach(l => { if (!l.draw) return; const d = l.draw; keep.push([l, d]); l.draw = function () { cur = l.id; try { return d.apply(this, arguments); } finally { cur = null; } }; });
  const st = proto.stroke, fi = proto.fill;
  proto.stroke = function () { if (near(this.strokeStyle)) hit[cur || 'core'] = (hit[cur || 'core'] || 0) + 1; return st.apply(this, arguments); };
  proto.fill = function () { if (near(this.fillStyle)) hit[cur || 'core'] = (hit[cur || 'core'] || 0) + 1; return fi.apply(this, arguments); };
  setTimeout(() => { proto.stroke = st; proto.fill = fi; keep.forEach(([l, d]) => { l.draw = d; }); done(hit); }, 600);
})"""
COL = "k => { const a = PILOT.layer('grid') && PILOT.layer('grid')._api; return (a && a.col && a.col(k)) || (PILOT.lines3d && PILOT.lines3d.colour(k)); }"
SET = "([k, on]) => { const a = PILOT.layer('grid')._api; a.setOn(k, on); return a.state[k].state; }"
# (kV, lat, lon, height, pitch): straight down, and the 28-degree view K05 measured at 13 km over London
CASES = [('132', 52.5, -1.5, 13000, -1.45), ('132', 51.5072, -0.1276, 13000, -0.49), ('132', 52.5, -1.5, 300000, -1.45),
         ('66', 53.40, -1.25, 4000, -1.45), ('66', 52.5, -1.5, 300000, -1.45)]


@browser_only
@need_ga
def test_ink_in_the_voltage_colour_at_every_height(sites, browser):
    pm = _perf_mod()
    ctx, pg, errs, reqs = pm._open(browser, sites['after'], (52.5, -1.5, 13000))
    out = []
    try:
        pg.wait_for_function("PILOT.layer('grid') && PILOT.layer('grid')._api.state['132'].state === 'ready' && PILOT.layer('grid')._api.state['66'].state === 'ready'", timeout=90000)
        pg.evaluate(SET, ['subs', False])   # substation squares share the class colours; lines only
        pg.evaluate("() => PILOT.setLayerVisible && PILOT.setLayerVisible('repd', false)")   # REPD's violet sits in 66 kV's hue window (A2, relay 1917)
        for k, la, lo, agl, pitch in CASES:
            col = pg.evaluate(COL, k)
            pg.evaluate(SET, [k, True]); pg.evaluate(POSE, [la, lo, agl, pitch]); pg.wait_for_timeout(1500)
            on_n, notes = pg.evaluate(INK, col), pg.evaluate("PILOT.zoomout.stats().thin")
            row = pg.evaluate("k => { const e = document.querySelector('[data-p-wide-note=\"' + k + '\"]'); return e ? e.textContent : null; }", k)
            pg.evaluate(SET, [k, False]); pg.wait_for_timeout(1500)
            off_n, off_by = pg.evaluate(INK, col), pg.evaluate(SPY, col)
            pg.evaluate(SET, [k, True])
            lod = pg.evaluate('PILOT.debug().lod')
            out.append({'kv': k, 'lat': la, 'lon': lo, 'agl': agl, 'pitch': pitch, 'lod': lod, 'col': col, 'ink_on': on_n, 'ink_off': off_n, 'off_by_layer': off_by, 'zoom': notes, 'row': row})
        print(json.dumps(out))
        (Path(tempfile.gettempdir()) / 'wide-ink.json').write_text(json.dumps(out))
        for o in out:
            assert o['ink_on'] >= 40, f'no {o["kv"]} kV ink at {o["agl"]} m with it switched on: {o}'
            assert o['ink_on'] - o['ink_off'] >= 40, f'switching {o["kv"]} kV on adds no ink at {o["agl"]} m: {o}'
            lines = {k: n for k, n in (o['off_by_layer'] or {}).items() if k in ('grid', 'zoom-wide')}
            assert not lines, f'{o["kv"]} kV lines still stroked with it off: {o}'
        assert not errs, errs
    finally:
        ctx.close()


HEIGHTS = (('lod3', 12000), ('lod4', 60000), ('lod5', 300000))


@browser_only
@need_ga
def test_frame_work_before_and_after(sites, browser):
    pm = _perf_mod()
    res = {}
    for name in ('before', 'after'):
        if name not in sites:
            continue
        ctx, pg, errs, reqs = pm._open(browser, sites[name], (52.5, -1.5, 12000))
        try:
            pg.wait_for_function("PILOT.layer('grid') && ['400', '275', '132', '66'].every(k => PILOT.layer('grid')._api.state[k].state === 'ready')", timeout=90000)
            cal = pm._calibrate(ctx, pg)
            for tag, agl in HEIGHTS:
                pg.evaluate(POSE, [52.5, -1.5, agl]); pg.wait_for_timeout(2500)
                w = pm._measure(pg, 5)
                eq = sorted(x * cal['scale'] for x in w)
                p = lambda q: round(eq[min(len(eq) - 1, int(len(eq) * q))], 1) if eq else None
                res[f'{name}:{tag}'] = {'frames': len(w), 'p50': p(.5), 'p95': p(.95), 'lod': pg.evaluate('PILOT.debug().lod'),
                                        'thin': pg.evaluate("PILOT.zoomout.stats().thin"), 'load1': pm._load(), 'scale': round(cal['scale'], 2), 'rate': cal['rate']}
            assert not errs, errs
        finally:
            ctx.close()
    print(json.dumps(res))
    (Path(tempfile.gettempdir()) / 'wide-perf.json').write_text(json.dumps(res))
    for tag, _ in HEIGHTS:
        a = res.get(f'after:{tag}')
        assert a and a['frames'] >= 5, res
        if STRICT:
            assert a['p50'] <= 33 and a['p95'] <= 50, f'{tag}: {a}'
