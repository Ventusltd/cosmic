// Ported from the browser: 400, 275, 132 and 66 kV each draw at street, regional and national height (owner addendum 2).
//
// Browser twin: test_highway_rules.py::test_h13_four_voltages_every_height, in the suite that costs the slot most (K02:
// 24 % of browser time; 339 s a run in the train 3 gate). The twin measures, in the page as it loads, draw operations
// in each voltage's colour inside grid-type layers at three heights: central London after gridatlas.navigate (street),
// 35 km over the Thames estuary (regional), and after VIEW > Whole network (national).
//
// Part A runs the twin's own in-page code (PROBE, LAYERS, NAV, SUBS_COUNT, read from the suite's file and run
// unchanged) on the page as it loads, where 400 and 275 kV are switched on and 132 and 66 kV are off. It holds the
// probe to what is sound: 400 and 275 kV are drawn at all three heights and a line layer is among the layers that drew
// them; the national view is 150 km or more up; the app counts at least 5,000 substations. For 132 and 66 kV the probe's
// answer is reported, not asserted: they are switched off, and the probe counts any call in a voltage's colour, so it
// has passed on substation squares (132 kV) and on the tour-place layer's amber substation boxes (66 kV) with no line
// on screen. A tree that stops drawing those boxes (WP15B) turns the browser's "66 kV draws at street height" red
// without any line having changed.
// Part B asks what the rule means and the probe cannot tell: with all four voltages switched on, is each one's LINE
// stroked at each height, and how much of it is on screen? The recorder knows the layer and the segments, so a
// substation square in a voltage's colour does not pass for a line.
// Real atlas-v9 files from the local GridAtlas clone (GA_MIRROR); skipped with a plain message when absent.
// Run: node tools/explore/theme/headless/test_h13_voltages.mjs
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { openPage, THEME, GA_REL, GA_FILES } from './pilot-headless.mjs';
import { suite, assert, twinBlock } from './check.mjs';

const t = suite('H13 (four voltages at street, regional and national height)');
const HERE = path.dirname(fileURLToPath(import.meta.url));
const MIRROR = process.env.GA_MIRROR || '/home/claude/gridatlas';
// the suite's file: the tree under test, else the tree this harness sits in (an older tree has no such file)
const rulesFile = [path.join(THEME, 'test_highway_rules.py'), path.join(HERE, '..', 'test_highway_rules.py')].find(f => fs.existsSync(f)) || '';
if (!GA_FILES.every(f => fs.existsSync(path.join(MIRROR, GA_REL, f)))) { t.skip(`GridAtlas atlas-v9 files are not at ${path.join(MIRROR, GA_REL)}: nothing was tested`); await t.done(); process.exit(0); }
if (!rulesFile) { t.skip('test_highway_rules.py is in neither tree: its probe cannot be run, nothing was tested'); await t.done(); process.exit(0); }
const py = fs.readFileSync(rulesFile, 'utf8'), rules = Object.fromEntries(['PROBE', 'LAYERS', 'NAV', 'SUBS_COUNT', 'INIT'].map(k => [k, twinBlock(py, k)]));
const SPEC = JSON.parse(fs.readFileSync(path.join(HERE, 'twins.json'), 'utf8')), KVS = ['400', '275', '132', '66'], HEIGHTS = ['street', 'regional', 'national'];
const zoomFile = path.join(THEME, 'pilot-zoomout.js'), wide = fs.existsSync(zoomFile) && /takeThin\(/.test(fs.readFileSync(zoomFile, 'utf8'));
const unless = wide ? undefined : 'not built yet: WP19 / WIDE-132 (pkg/B11)';

// ---------------------------------------------------------------- A. the twin's own probe, the page as it loads
const page = openPage({ reducedMotion: false, mirror: MIRROR, init: [fs.readFileSync(path.join(HERE, 'twin_probes.js'), 'utf8'), rules.INIT] });
// the suite's probe layer is the test's instrument, not the page's: since B08 the core says once that it has no group,
// and the browser suite does not fail on that. Every other core warning still fails this file.
page.allow(/^PILOT layer qa-probe group: no group/, "the suite's own probe layer (test_highway_rules.py INIT) has no group");
page.work(20);
const r = page.wait('(function (a) { return __twin.h13.apply(null, a); })', [rules, SPEC.A, SPEC.REGIONAL, 35000], { frames: 6000, idle: 50 });
const ops = h => Object.fromEntries(KVS.map(k => [k, Object.values((r[h].twin.kv || {})[k] || {}).reduce((a, b) => a + b, 0)]));
const LINES = /^(grid|zoom-wide|dark-grid|darkfx|lines3d)$/;
t.ok('the page as it loads: satellite view, 400 and 275 kV and substations on, 132 and 66 kV off', () => { assert.deepEqual(r.state.grid, { 66: false, 132: false, 275: true, 400: true, subs: true }); return r.state.mode; });
t.ok('gridatlas.navigate reached central London', () => { assert.equal(r.nav.err, null); assert.ok(r.street.cam.agl < 800, JSON.stringify(r.street.cam)); return `${r.nav.ms} ms of page time, hover at ${Math.round(r.street.cam.agl)} m`; });
// what the voltage had to draw at the probe's own pose: mapped points on screen, and segments that cross the screen,
// with both ends inside the box the core hands the layers (view.bbox below 25 km, view.wide from 25 km up)
const there0Memo = {};
function there0(h, k) {
  const key = h + ':' + k; if (key in there0Memo) return there0Memo[key];
  const c = r[h].cam; page.pose({ lat: c.lat, lon: c.lon, agl: c.agl, hdg: c.hdg, pitch: c.pitch, frames: 4 });
  return (there0Memo[key] = page.eval(k => {
    const v = window.__headless.view, L = PILOT.layer('grid')._api.lines(k), ll = L ? L.ll : [], ok = L ? L.ok : null, b = v.lod >= 4 ? v.wide : v.bbox; let n = 0;
    const inB = i => ll[i] >= b.s && ll[i] <= b.n && ll[i + 1] >= b.w && ll[i + 1] <= b.e;
    for (let i = 0; i < ll.length; i += 2) {
      if (!inB(i)) continue; const p = v.project(ll[i], ll[i + 1], 0);
      if (p && p.x >= 0 && p.x <= v.w && p.y >= 0 && p.y <= v.h) { n++; continue; }
      const j = i + 2; if (j >= ll.length || (ok && !ok[i / 2]) || !inB(j)) continue;
      const q = v.project(ll[j], ll[j + 1], 0); if (!p || !q) continue;
      if (Math.max(p.x, q.x) >= 0 && Math.min(p.x, q.x) <= v.w && Math.max(p.y, q.y) >= 0 && Math.min(p.y, q.y) <= v.h) n++;
    }
    return n;
  }, k));
}
for (const h of HEIGHTS) {
  const o = ops(h);
  for (const k of KVS) {
    const by = (r[h].twin.kv || {})[k] || {}, layers = Object.keys(by), line = layers.some(l => LINES.test(l));
    // The probe counts every call in the voltage's colour, on screen or off. Before the level-of-detail law (pkg/A7) the
    // grid module stroked its whole data box, so a few off-screen strokes made the probe pass where nothing of that
    // voltage was in view; with the law only what can touch the screen is stroked. So when the probe sees nothing, ask
    // what there was to draw: that voltage's mapped points and segments on screen inside the box the core hands the
    // layers. None: nothing to ask for, read as expected; the lines beyond the box under the horizon are the far band
    // (B12, the package after the law). Any: the probe's answer stands and the check fails.
    if (r.state.grid[k] && !(o[k] > 0) && there0(h, k) === 0) t.note(`as loaded, ${k} kV (switched on) at ${h} height: the probe saw no call, and none of its mapped points or segments inside the core's data box is on screen from this pose (${JSON.stringify(r[h].cam)}): nothing to draw, expected; beyond the box under the horizon is the far band (B12)`);
    else if (r.state.grid[k]) t.ok(`as loaded, ${k} kV (switched on) is drawn at ${h} height, by a line layer`, () => { assert.ok(o[k] > 0 && line, `the probe saw ${o[k]} operations by ${layers.join(', ') || 'no layer'}${o[k] > 0 ? '' : `; ${there0(h, k)} of its mapped points or segments inside the data box are on screen`}`); return `${o[k]} operations by ${layers.join(', ')}`; });
    else t.note(`as loaded, ${k} kV is switched off; the twin's probe at ${h} height: ${o[k] > 0 ? `"draws", ${o[k]} operations by ${layers.join(' and ')}${line ? '' : ': no line layer, marks that share its colour'}` : '"does not draw"'}`);
  }
}
t.ok('national height is the whole-network view (150 km or more)', () => { assert.ok(r.national.cam.agl >= 150000); return (r.national.cam.agl / 1000).toFixed(1) + ' km'; });
t.ok('the app counts at least 5,000 substations (a missing count fails; it is never taken as zero)', () => {
  const counts = Object.values(r.subs); assert.ok(counts.length > 0, 'no count could be read from the app'); assert.ok(Math.max(...counts) >= 5000, JSON.stringify(r.subs)); return JSON.stringify(r.subs);
});

// ---------------------------------------------------------------- B. the rule itself: every voltage's line, switched on, at every height
const hueOf = k => page.eval(k => (PILOT.lines3d && PILOT.lines3d.colour(k)) || ({ 400: '#0054ff', 275: '#ff0000', 132: '#00cc00', 66: '#b200ff' })[k], k);
page.grid({ 132: true, 66: true });
page.until(() => ['400', '275', '132', '66'].every(k => PILOT.layer('grid')._api.state[k].state === 'ready'), { idle: 250, frames: 400, what: 'the four voltage files' });
const poses = { street: () => page.wait(`(function (a) { return (${rules.NAV})(a); })`, [SPEC.A, { speed: 'hyper' }, 30000], { idle: 30 }),
  regional: () => page.wait(a => PILOT.flyTo(a.lat, a.lon, { alt: 35000, instant: true, pitch: -0.9 }).then(() => 1, () => 0), SPEC.REGIONAL),
  national: () => page.wait(() => PILOT.overview().then(() => 1, () => 0), { idle: 30 }) };
// what there is to draw: the voltage's mapped points that fall on screen, by the core's own projection of the grid
// module's data, inside the box the core hands the layers for that height (view.bbox below 25 km, the whole visible
// ground, view.wide, from 25 km up)
const mapped = k => page.eval(k => {
  const v = window.__headless.view, L = PILOT.layer('grid')._api.lines(k), ll = L ? L.ll : [], b = v.lod >= 4 ? v.wide : v.bbox; let box = 0, on = 0;
  for (let i = 0; i < ll.length; i += 2) if (ll[i] >= b.s && ll[i] <= b.n && ll[i + 1] >= b.w && ll[i + 1] <= b.e) { box++; const q = v.project(ll[i], ll[i + 1], 0); if (q && q.x >= 0 && q.x <= v.w && q.y >= 0 && q.y <= v.h) on++; }
  return { box, on };
}, k);
const table = {};
for (const h of HEIGHTS) {
  poses[h](); page.until(() => !PILOT.debug().flight, { idle: 30, what: 'the flight to end' }); page.sleep(1200);
  const s = page.frames(6).shot(); table[h] = {};
  for (const k of KVS) {
    const q = { hue: [hueOf(k), 18], layer: LINES }, n = s.segments(q), on = s.onScreen(q), by = Object.fromEntries(Object.entries(s.byLayer(q)).map(([l, o]) => [l, `${o.segs} (${o.on} on screen)`])), there = mapped(k);
    table[h][k] = { segments: n, onScreen: on, mappedPointsOnScreen: there.on };
    const pending = h !== 'street' && (k === '132' || k === '66'), where = `${h} height (${Math.round(s.cam.agl).toLocaleString('en-GB')} m)`;
    if (!there.on) { t.note(`all four on, ${k} kV at ${where}: none of its mapped points is on screen from this pose, so there is nothing to ask for (${n} segments stroked, ${on} on screen)`); continue; }
    t.ok(`all four on: the ${k} kV line is stroked on screen at ${where}, where ${there.on.toLocaleString('en-GB')} of its mapped points are in view`, () => { assert.ok(on > 0, 'no line layer strokes it on screen (layers that stroked: ' + Object.keys(s.byLayer({ op: 'strokes' })).join(', ') + ')'); return `${n} segments, ${on} on screen, by ${JSON.stringify(by)}`; }, { unless: pending ? unless : undefined });
  }
}
if (process.env.HEADLESS_JSON) fs.writeFileSync(process.env.HEADLESS_JSON, JSON.stringify({ test: 'h13', theme: THEME, twin: Object.fromEntries(HEIGHTS.map(h => [h, ops(h)])), lines: table }, null, 1));
for (const a of page.allowed()) t.note(`allowed, ${a.why}: "${a.seen[0]}" (one word in the suite's INIT ends it: group: 'ui')`);
await t.done(page);
