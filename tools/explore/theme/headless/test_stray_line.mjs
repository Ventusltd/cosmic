// Ported from the browser: with every GRID layer off, nothing of the grid is drawn over London (owner addendum 5).
//
// Browser twin: test_pilot_lines3d.py::test_places_layer_obeys_grid_toggles_over_london (WP15), and T2's repro
// test_repro_places_ignores_grid_toggles.py. Owner's phone, 15:45: with every GRID layer switched off a blue 400 kV
// line stayed on screen over central London. It was the core 'places' layer, which ignored the switches.
//
// Same steps as the twin: 390 x 844, reduced motion, the lines3d fixture through ?ga=, the tour place London reached by
// PILOT.flyToPlace(0, { instant: true }), then stroke() and fill() calls counted inside the grid-type layers over
// eight frames. Here the count comes from the recording context; the twin's own in-page counter (COUNT in the Python
// file) is run as well and must give the same numbers. Run: node tools/explore/theme/headless/test_stray_line.mjs
import fs from 'node:fs';
import path from 'node:path';
import { openPage, THEME } from './pilot-headless.mjs';
import { suite, assert, twinBlock } from './check.mjs';
import { CAMBRIDGE_FX, GRID_ALL_OFF } from './fixtures.mjs';

const t = suite('stray line (GRID off over London)');
const LAYERS = ['places', 'grid', 'grid-subs', 'lines3d-beacons'];
const twinFile = path.join(THEME, 'test_pilot_lines3d.py');
const COUNT = fs.existsSync(twinFile) ? twinBlock(fs.readFileSync(twinFile, 'utf8'), 'COUNT') : null;

function london(on) {
  const page = openPage({ storage: { 'p-grid-on': on }, ga: CAMBRIDGE_FX });
  page.until(() => window.PILOT && PILOT.layer('places') && window.__pilot && PILOT.places().length, { what: 'the tour places' });
  assert.equal(page.eval(() => PILOT.places()[0].name), 'London');
  page.eval(() => { PILOT.flyToPlace(0, { instant: true }).catch(() => 0); return true; });
  page.frames(6);
  return page;
}
// stroke() and fill() calls inside each layer over the next eight frames: what the twin's COUNT measures
function inkOver8(page, ids) {
  const out = Object.fromEntries(ids.map(id => [id, 0]));
  for (let i = 0; i < 8; i++) for (const c of page.frame().select({ layer: ids, covered: 'any' })) if (c.op === 'stroke' || c.op === 'fill') out[c.layer]++;
  return out;
}

// 1. every switch off: no line, tower or marker call from any grid-type layer
const off = london(GRID_ALL_OFF);
t.ok('no assumed towers, ever (__pilot.towers() is 0)', () => assert.equal(off.eval(() => __pilot.towers()), 0));
const got = t.ok('all GRID layers off: zero stroke and fill calls in places, grid, grid-subs, lines3d-beacons over 8 frames', () => {
  const g = inkOver8(off, LAYERS); assert.deepEqual(g, { places: 0, grid: 0, 'grid-subs': 0, 'lines3d-beacons': 0 }); return g;
});
if (COUNT) t.ok("the twin's own counter, run here, agrees", () => assert.deepEqual(off.wait(`(${COUNT})`, LAYERS), got));
else t.skip('test_pilot_lines3d.py has no COUNT block in this tree: the twin counter is not run');
t.ok('nothing in a voltage colour from any layer at all', () => {
  const s = off.frame(), kv = ['#0054ff', '#ff0000', '#00cc00', '#b200ff'];
  for (const c of kv) assert.equal(s.count({ colour: c, op: 'ink' }), 0, `${c} drawn by ${JSON.stringify(s.byLayer({ colour: c }))}`);
});
t.ok('the page made no request for a grid file', () => assert.deepEqual(off.requests(/grid_.*\.geojson/).map(r => r.url), []));

// 2. control: 400 kV on, and the counter sees the places route again
const on = london({ ...GRID_ALL_OFF, 400: true });
t.ok('control, 400 kV on: no assumed towers', () => assert.equal(on.eval(() => __pilot.towers()), 0));
const ctl = t.ok('control, 400 kV on: the places layer strokes its 400 kV route', () => {
  const g = inkOver8(on, ['places']); assert.ok(g.places >= 1, JSON.stringify(g)); return g;
});
if (COUNT) t.ok("the twin's own counter agrees on the control", () => assert.deepEqual(on.wait(`(${COUNT})`, ['places']), ctl));
t.ok('and it is the 400 kV colour, on screen', () => {
  const s = on.frame(); assert.ok(s.onScreen({ layer: 'places', colour: '#0054ff' }) > 0, JSON.stringify(s.byColour({ layer: 'places' })));
  return `${s.strokes({ layer: 'places', colour: '#0054ff' }).length} strokes, ${s.onScreen({ layer: 'places', colour: '#0054ff' })} segments on screen`;
});

// 3. T2's repro, by the real switches: the panel's rows are clicked off one by one, then the places layer must stop
const sw = openPage({ url: '?offline=1' });
sw.until(() => PILOT.debug().ready && !PILOT.debug().flight, { what: 'ready' });
sw.frames(6);
const before = t.ok('defaults on (400, 275, substations): the places layer draws', () => { const g = inkOver8(sw, ['places']); assert.ok(g.places > 0, JSON.stringify(g)); return g.places + ' calls in 8 frames'; });
const rows = t.ok('every GRID row switched off by clicking it', () => {
  const r = sw.eval(() => {
    let n = 0;
    for (let i = 0; i < 12; i++) { const b = document.querySelector('[data-p-grid-on][aria-checked="true"]'); if (!b) break; window.__headless.click(b); n++; }
    return { clicked: n, left: document.querySelectorAll('[data-p-grid-on][aria-checked="true"]').length, total: document.querySelectorAll('[data-p-grid-on]').length };
  });
  assert.ok(r.total >= 5 && r.left === 0 && r.clicked >= 1, JSON.stringify(r)); return JSON.stringify(r);
});
sw.frames(2);
t.ok('after the switches: zero calls from the places layer', () => assert.deepEqual(inkOver8(sw, ['places']), { places: 0 }));
t.ok('and the grid and substation layers are not visible', () => assert.deepEqual(sw.eval(() => ['grid', 'grid-subs'].map(i => PILOT.layer(i).visible !== false)), [false, false]));

await t.done(off, on, sw);
