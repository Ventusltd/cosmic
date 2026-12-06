// Ported from the browser: with every GRID layer off, nothing of the grid is drawn over London (owner addendum 5).
//
// Browser twin: test_pilot_lines3d.py::test_places_layer_obeys_grid_toggles_over_london (WP15, as WP15B left it), and
// T2's repro test_repro_places_ignores_grid_toggles.py. Owner's phone, 15:45: with every GRID layer switched off a blue
// 400 kV line stayed on screen over central London. It was the core 'places' layer, which ignored the switches.
//
// Same steps as the twin: 390 x 844, reduced motion, the tour place London reached by PILOT.flyToPlace(0, { instant:
// true }), then stroke() and fill() calls counted inside the grid-type layers over eight frames. Here the count comes
// from the recording context; the twin's own in-page counter (COUNT in the Python file) is run as well and must give
// the same numbers.
//   1. every switch off, the lines3d fixture served through ?ga=: nothing of the grid is drawn;
//   2. control, as the twin has it since WP15B: 400 kV on and no GridAtlas file reachable, so the tour place's own
//      extract is all there is, and the places layer strokes its 400 kV route;
//   3. since WP15B (owner addendum 17): 400 kV on and the grid module holding the complete 400 kV file, the places layer
//      leaves the drawing to it. A tree without that change (pilot.js has no gridHas()) reports this one as xfail;
//   4. T2's repro: the panel's rows clicked off one by one, then the places layer must stop.
// "Nothing of the grid" is the coordinator's ruling in RELAY-1959: the grid's own layers make no call and no layer
// strokes a line in a voltage's colour; a filled pin of a data layer is not grid ink.
// Run: node tools/explore/theme/headless/test_stray_line.mjs
import fs from 'node:fs';
import path from 'node:path';
import { openPage, THEME } from './pilot-headless.mjs';
import { suite, assert, twinBlock } from './check.mjs';
import { CAMBRIDGE_FX, GRID_ALL_OFF } from './fixtures.mjs';

const t = suite('stray line (GRID off over London)');
const LAYERS = ['places', 'grid', 'grid-subs', 'lines3d-beacons'];
const twinFile = path.join(THEME, 'test_pilot_lines3d.py');
const COUNT = fs.existsSync(twinFile) ? twinBlock(fs.readFileSync(twinFile, 'utf8'), 'COUNT') : null;
const defers = /function gridHas\(/.test(fs.readFileSync(path.join(THEME, 'pilot.js'), 'utf8'));
// the grid's own layers, as the owner-rules suite lists them (LINE_LAYERS in test_highway_rules.py)
const GRID_LAYERS = /^(places|grid|grid-subs|lines3d[-\w]*|darkfx|darkfx-nodes|dark-grid|dark-halo|zoom-wide)$|highway|tower|pylon|catenar/i;
const KV = { 400: '#0054ff', 275: '#ff0000', 132: '#00cc00', 66: '#b200ff' };

// fixture: the lines3d suite's files through ?ga= (true), or no GridAtlas file reachable at all (false)
function london(on, fixture = true) {
  const page = openPage({ storage: { 'p-grid-on': on }, ...(fixture ? { ga: CAMBRIDGE_FX } : {}) });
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
t.ok("the grid's own layers make no drawing call of any kind, on any canvas", () => {
  const hit = off.frame().select({ layer: GRID_LAYERS, op: 'ink', canvas: 'any', covered: 'any', minAlpha: 0 });
  assert.equal(hit.length, 0, 'drawn by ' + [...new Set(hit.map(x => x.layer + ' ' + x.op + ' ' + (x.color || '')))].slice(0, 6).join(', '));
});
t.ok("no layer strokes a line in a voltage's colour", () => {
  const s = off.frame();
  for (const [k, c] of Object.entries(KV)) { const hit = s.lineStrokes({ hue: [c, 18], canvas: 'any', covered: 'any' }); assert.equal(hit.length, 0, `a ${k} kV-coloured line stroked by ${[...new Set(hit.map(x => x.layer + ' ' + x.color))].join(', ')}`); }
});
t.ok('the page made no request for a grid file', () => assert.deepEqual(off.requests(/grid_.*\.geojson/).map(r => r.url), []));

// 2. control (the twin since WP15B): 400 kV on, no GridAtlas file reachable; the places layer strokes its own 400 kV route
const on = london({ ...GRID_ALL_OFF, 400: true }, false);
t.ok('control, 400 kV on, no GridAtlas file reachable: no assumed towers', () => assert.equal(on.eval(() => __pilot.towers()), 0));
const ctl = t.ok('control: the places layer strokes its 400 kV route', () => {
  const g = inkOver8(on, ['places']); assert.ok(g.places >= 1, JSON.stringify(g)); return g;
});
if (COUNT) t.ok("the twin's own counter agrees on the control", () => assert.deepEqual(on.wait(`(${COUNT})`, ['places']), ctl));
t.ok('and it is the 400 kV colour, on screen', () => {
  const s = on.frame(); assert.ok(s.onScreen({ layer: 'places', colour: '#0054ff' }) > 0, JSON.stringify(s.byColour({ layer: 'places' })));
  return `${s.strokes({ layer: 'places', colour: '#0054ff' }).length} strokes, ${s.onScreen({ layer: 'places', colour: '#0054ff' })} segments on screen`;
});
t.ok('the 400 kV file was asked for and no host answered (so the extract is all there is)', () => {
  const r = on.requests(/grid_400kv\.geojson/); assert.ok(r.length >= 1 && r.every(x => x.outcome !== 'ok'), JSON.stringify(r.map(x => x.outcome))); return `${r.length} requests, all failed`;
});

// 3. since WP15B: with the complete 400 kV file in the grid module, the places layer leaves the drawing to it
const both = london({ ...GRID_ALL_OFF, 400: true });
both.until(() => PILOT.layer('grid')._api.state['400'].state === 'ready', { idle: 100, frames: 300, what: 'the fixture 400 kV file' });
both.frames(4);
t.ok('400 kV on and the grid module holds the complete file: the places layer draws no 400 kV route of its own', () => assert.deepEqual(inkOver8(both, ['places']), { places: 0 }),
  { unless: defers ? undefined : 'not built yet: WP15B (owner addendum 17: the places layer defers to the grid module)' });

// 4. T2's repro, by the real switches: the panel's rows are clicked off one by one, then the places layer must stop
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

await t.done(off, on, both, sw);
