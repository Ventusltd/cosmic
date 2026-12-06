// Ported from the browser: 400, 275, 132 and 66 kV each draw at street, regional and national height (owner addendum 2).
//
// Browser twin: test_highway_rules.py::test_h13_four_voltages_every_height, in the suite that costs the slot most (K02:
// 24 % of browser time; 339 s a run in the train 3 gate). The twin measures, in the page as it loads, draw operations
// in each voltage's colour inside grid-type layers at three heights: central London after gridatlas.navigate (street),
// 35 km over the Thames estuary (regional), and after VIEW > Whole network (national).
//
// Part A runs the twin's own in-page code (PROBE, LAYERS, NAV, SUBS_COUNT, read from the suite's file in this tree and
// run unchanged) and holds it to the twin's verdicts: all four at street height, 400 and 275 kV above, 132 and 66 kV
// above "not built yet" (xfail), at least 5,000 substations counted by the app.
// Part B asks what the rule means and the twin cannot tell: with all four voltages switched on, is each one's LINE
// stroked at each height, and how much of it is on screen? The recorder knows the layer and the segments, so a
// substation square in a voltage's colour does not pass for a line. Part A's notes say when that is all the twin saw.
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
const wide = /takeThin\(/.test(fs.readFileSync(path.join(THEME, 'pilot-zoomout.js'), 'utf8'));
const unless = wide ? undefined : 'not built yet: WP19 / WIDE-132 (pkg/B11)';

// ---------------------------------------------------------------- A. the twin's own probe, the page as it loads
const page = openPage({ reducedMotion: false, mirror: MIRROR, init: [fs.readFileSync(path.join(HERE, 'twin_probes.js'), 'utf8'), rules.INIT] });
page.work(20);
const r = page.wait('(function (a) { return __twin.h13.apply(null, a); })', [rules, SPEC.A, SPEC.REGIONAL, 35000], { frames: 6000, idle: 50 });
const ops = h => Object.fromEntries(KVS.map(k => [k, Object.values((r[h].twin.kv || {})[k] || {}).reduce((a, b) => a + b, 0)]));
const LINES = /^(grid|zoom-wide|dark-grid|darkfx|lines3d)$/;
t.ok('the page as it loads: satellite view, 400 and 275 kV and substations on, 132 and 66 kV off', () => { assert.deepEqual(r.state.grid, { 66: false, 132: false, 275: true, 400: true, subs: true }); return r.state.mode; });
t.ok('gridatlas.navigate reached central London', () => { assert.equal(r.nav.err, null); assert.ok(r.street.cam.agl < 800, JSON.stringify(r.street.cam)); return `${r.nav.ms} ms of page time, hover at ${Math.round(r.street.cam.agl)} m`; });
for (const h of HEIGHTS) {
  const o = ops(h);
  for (const k of KVS) {
    const pending = h !== 'street' && (k === '132' || k === '66'), by = (r[h].twin.kv || {})[k] || {};
    t.ok(`twin's probe: ${k} kV draws at ${h} height`, () => { assert.ok(o[k] > 0, 'no draw operation in its colour (the probe saw: ' + Object.entries(o).filter(x => x[1]).map(x => x[0] + ' kV').join(', ') + ')'); return `${o[k]} operations by ${Object.keys(by).join(', ')}`; }, { unless: pending ? unless : undefined });
    if (o[k] > 0 && !Object.keys(by).some(l => LINES.test(l))) t.note(`${k} kV at ${h} height passes the twin on ${Object.keys(by).join(' and ')} alone: no line layer drew in that colour (it is switched ${r.state.grid[k] ? 'on' : 'off'})`);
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
const table = {};
for (const h of HEIGHTS) {
  poses[h](); page.until(() => !PILOT.debug().flight, { idle: 30, what: 'the flight to end' }); page.sleep(1200);
  const s = page.frames(6).shot(); table[h] = {};
  for (const k of KVS) {
    const q = { hue: [hueOf(k), 18], layer: LINES }, n = s.segments(q), on = s.onScreen(q), by = Object.fromEntries(Object.entries(s.byLayer(q)).map(([l, o]) => [l, `${o.segs} (${o.on} on screen)`]));
    table[h][k] = { segments: n, onScreen: on };
    const pending = h !== 'street' && (k === '132' || k === '66');
    t.ok(`all four on: the ${k} kV line is stroked at ${h} height (${Math.round(s.cam.agl).toLocaleString('en-GB')} m)`, () => { assert.ok(n > 0, 'no line layer strokes it (layers that stroked: ' + Object.keys(s.byLayer({ op: 'strokes' })).join(', ') + ')'); return `${n} segments, ${on} on screen, by ${JSON.stringify(by)}`; }, { unless: pending ? unless : undefined });
    if (n > 0 && on === 0) t.note(`${k} kV at ${h} height is stroked but none of its ${n} segments crosses the screen from this pose: a count of draw operations calls that drawn`);
  }
}
if (process.env.HEADLESS_JSON) fs.writeFileSync(process.env.HEADLESS_JSON, JSON.stringify({ test: 'h13', theme: THEME, twin: Object.fromEntries(HEIGHTS.map(h => [h, ops(h)])), lines: table }, null, 1));
await t.done(page);
