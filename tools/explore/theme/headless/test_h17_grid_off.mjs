// Ported from the browser: GRID off means no power line, tower or dot anywhere (owner addendum 5).
//
// Browser twin: test_highway_rules.py::test_h17_grid_off_no_lines_towers_only_mapped, in the suite that costs the slot
// most (K02). The twin opens the GRID sheet, switches every voltage and the substations off, then counts draw
// operations by layer and by voltage colour at central London street level and at the tour place.
//
// Here the same steps: the page as it loads, every GRID row switched off by its own switch, the two places reached by
// the core's instant flight at 230 m, and the suite's own PROBE and LAYERS run unchanged. Then the recorder goes
// further than a count of operations can, on every canvas the page draws to:
//   - the grid's own layers (the suite's LINE_LAYERS list) make no drawing call at all;
//   - no layer whatever strokes a LINE in a voltage's colour (a line is a stroke with lineTo segments in an open path);
//   - nothing is asked of the network for a grid file after the switches go off.
// What "GRID off" does not forbid (coordinator's ruling, RELAY-1959): a filled pin of a data layer. A battery pin of
// REPD or the landmarks may share a hue with a voltage; it is not grid ink, and is listed in a note, not failed.
// Real atlas-v9 files from the local GridAtlas clone (GA_MIRROR); skipped with a plain message when absent.
// Run: node tools/explore/theme/headless/test_h17_grid_off.mjs
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { openPage, THEME, GA_REL, GA_FILES } from './pilot-headless.mjs';
import { suite, assert, twinBlock } from './check.mjs';

const t = suite('H17 (GRID off: no line, tower or dot anywhere)');
const HERE = path.dirname(fileURLToPath(import.meta.url));
const MIRROR = process.env.GA_MIRROR || '/home/claude/gridatlas';
// the suite's file: the tree under test, else the tree this harness sits in (an older tree has no such file)
const rulesFile = [path.join(THEME, 'test_highway_rules.py'), path.join(HERE, '..', 'test_highway_rules.py')].find(f => fs.existsSync(f)) || '';
if (!GA_FILES.every(f => fs.existsSync(path.join(MIRROR, GA_REL, f)))) { t.skip(`GridAtlas atlas-v9 files are not at ${path.join(MIRROR, GA_REL)}: nothing was tested`); await t.done(); process.exit(0); }
if (!rulesFile) { t.skip('test_highway_rules.py is in neither tree: its probe cannot be run, nothing was tested'); await t.done(); process.exit(0); }
const py = fs.readFileSync(rulesFile, 'utf8'), rules = Object.fromEntries(['PROBE', 'LAYERS', 'NAV', 'SUBS_COUNT', 'INIT'].map(k => [k, twinBlock(py, k)]));
const SPEC = JSON.parse(fs.readFileSync(path.join(HERE, 'twins.json'), 'utf8'));
const KV_COLOURS = { 400: '#0054ff', 275: '#ff0000', 132: '#00cc00', 66: '#b200ff' };

const page = openPage({ reducedMotion: false, mirror: MIRROR, init: [fs.readFileSync(path.join(HERE, 'twin_probes.js'), 'utf8'), rules.INIT] });
// the suite's probe layer is the test's instrument, not the page's: since B08 the core says once that it has no group,
// and the browser suite does not fail on that. Every other core warning still fails this file.
page.allow(/^PILOT layer qa-probe group: no group/, "the suite's own probe layer (test_highway_rules.py INIT) has no group");
page.work(20);
const r = page.wait('(function (a) { return __twin.h17.apply(null, a); })', [rules, SPEC.A], { frames: 6000, idle: 50 });
t.ok('before: 400 and 275 kV and substations are on, as the page loads', () => assert.deepEqual(r.before, { 66: false, 132: false, 275: true, 400: true, subs: true }));
t.ok('every GRID row switched off by its own switch', () => { assert.ok(r.total >= 5 && r.left === 0 && r.turned.length >= 3, JSON.stringify(r)); assert.deepEqual(r.after, { 66: false, 132: false, 275: false, 400: false, subs: false }); return 'switched off: ' + r.turned.join(', '); });
t.ok('the grid line and substation layers are off', () => { const v = Object.fromEntries(r.visible); assert.equal(v.grid, false); assert.equal(v['grid-subs'], false); });
t.ok('measured at central London and at the tour place', () => { assert.deepEqual(Object.keys(r.spots), ['central London street', 'tour place']); return `${r.tour_place.name}, ${r.tour_place.lat}, ${r.tour_place.lon}`; });
t.ok('no tower stands where none is mapped (__pilot.towers() is 0)', () => assert.equal(r.tour_place.towers, 0));
for (const [name, s] of Object.entries(r.spots)) {
  t.ok(`${name}: the core's places layer draws no line, tower or dot (twin's count)`, () => assert.equal(s.places_ops, 0));
  t.ok(`${name}: no draw operation in any voltage colour, any grid layer (twin's count)`, () => assert.deepEqual(s.kv_coloured_ops, {}));
  t.ok(`${name}: the grid-type layers make no call at all in four frames`, () => assert.deepEqual(s.rec, {}));
}
// beyond the twin: every canvas, the grid's own layers by name, and line strokes by hue from any layer
const LINE_LAYERS = new RegExp((/^LINE_LAYERS\s*=\s*r'([^']+)'/m.exec(py) || [])[1] || '^(places|grid|grid-subs|lines3d[-\\w]*|darkfx|darkfx-nodes|dark-grid|dark-halo|zoom-wide)$|highway|tower|pylon|catenar', 'i');
for (const [name, p] of [['central London street', SPEC.A], ['tour place', r.tour_place]]) {
  page.wait(p => PILOT.flyTo(p.lat, p.lon, { alt: 230, instant: true }).then(() => 1, () => 0), { lat: p.lat, lon: p.lon });
  const s = page.frames(6).shot();
  t.ok(`${name}: the grid's own layers make no drawing call, on any canvas`, () => {
    const hit = s.select({ layer: LINE_LAYERS, op: 'ink', canvas: 'any', covered: 'any', minAlpha: 0 });
    assert.equal(hit.length, 0, `drawn by ${[...new Set(hit.map(x => x.layer + ' ' + x.op + ' ' + (x.color || '')))].slice(0, 6).join(', ')}`);
    return 'layers that drew: ' + Object.keys(s.byLayer()).join(', ');
  });
  t.ok(`${name}: no layer strokes a line in a voltage's colour`, () => {
    for (const [k, c] of Object.entries(KV_COLOURS)) { const hit = s.lineStrokes({ hue: [c, 18], canvas: 'any', covered: 'any' }); assert.equal(hit.length, 0, `a ${k} kV-coloured line stroked by ${[...new Set(hit.map(x => x.layer + ' ' + x.color + ' (' + x.line + ' segments)'))].join(', ')}`); }
  });
  const pins = [];
  for (const [k, c] of Object.entries(KV_COLOURS)) for (const x of s.select({ hue: [c, 18], op: 'ink', canvas: 'any', covered: 'any' })) if (!(x.line > 0) && !LINE_LAYERS.test(x.layer)) pins.push(`${x.layer} ${x.op} ${x.color} (near ${k} kV)`);
  if (pins.length) t.note(`${name}: marks of data layers that share a voltage's hue, not grid ink: ${[...new Set(pins)].join(', ')}`);
}
const t0 = page.now; page.sleep(3000); page.frames(4);
t.ok('with everything off no grid file is asked for again', () => assert.deepEqual(page.requests(/grid_.*\.geojson/).filter(q => q.t > t0).map(q => q.url), []));
if (process.env.HEADLESS_JSON) fs.writeFileSync(process.env.HEADLESS_JSON, JSON.stringify({ test: 'h17', theme: THEME, result: r }, null, 1));
for (const a of page.allowed()) t.note(`allowed, ${a.why}: "${a.seen[0]}" (one word in the suite's INIT ends it: group: 'ui')`);
await t.done(page);
