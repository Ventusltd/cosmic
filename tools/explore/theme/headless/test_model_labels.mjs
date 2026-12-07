// The model's labels say which values are measured, LiDAR-derived or procedural (VR-1 lane B; owner addendum 59; TF20 owns
// the words: school/LIDAR-1-PROCEDURAL-SPEC.md section 5, and the table in Neural context/honesty-and-tone.md).
//
// What is checked, on the page's own scripts in node (A2's harness), with the words of headless/model_words.mjs:
//   1. the checker itself: good labels pass, bad ones fail;
//   2. pylons (pilot-pylons.js): the label and note a person reads say the positions are estimated and the shape is drawn
//      by rule, and pass the checker;
//   3. the ground readout (pilot.js, "GROUND" in the flight details): unknown says unknown, never 0 m; a known height
//      says which source gave it: measured where the LiDAR survey covers the point (pilot-lidar.js through
//      PILOT.groundSource), blended over the survey's edge. xfail until WP01 applies TF20's hunk
//      /tmp/vk/build/TF20/HUNKS/pilot.js.ground-words.diff (today the readout gives "12 m AMSL" with no word);
//   6. ENGINE-1's ground and layer catalogue (GROUNDS, LAYERS): each ground says what it is made of, each model layer its
//      provenance. xfail until a ground entry carries 'says'.
//   5. the views and layers panel (owner addendum 62; TF15): each ground view's row says what its ground is, and each
//      layer row its state ("not loaded" when it is not). xfail until the panel is built.
//   4. ENGINE-1's lookups (towerHeight, siteMassing: LIDAR-1-PROCEDURAL-SPEC.md section 4), when grid-engine.mjs has
//      them: every return carries a label that passes the checker. Not built yet: xfail, named (HEADLESS_STRICT=1 fails it).
// The harness fetches no terrain or LiDAR tile, so LiDAR is stood in for: a PILOT.lidar with height() and gain(), and the
// heights handed to the core through PILOT.groundSource, the hook pilot-lidar.js uses.
// Run: node tools/explore/theme/headless/test_model_labels.mjs
//      (before the harness is in the tree: PILOT_HEADLESS=/tmp/vk/build/A2/headless PILOT_THEME=<theme> node <this file>)
// Lane TF20. Apache-2.0.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { checkLabel, checkGroundView, checkLayerRow, selfCheck, GROUND, GROUND_ATTR } from './model_words.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const HL = process.env.PILOT_HEADLESS ? path.resolve(process.env.PILOT_HEADLESS) : HERE;
if (!fs.existsSync(path.join(HL, 'pilot-headless.mjs'))) {
  console.log(`headless model labels: skipped, no harness in ${HL} (pkg/A2 brings it; or set PILOT_HEADLESS)`);
  process.exit(process.env.HEADLESS_NOSKIP === '1' ? 1 : 0);
}
const { openPage, fixtures } = await import(pathToFileURL(path.join(HL, 'pilot-headless.mjs')).href);
const { suite, assert } = await import(pathToFileURL(path.join(HL, 'check.mjs')).href);
const THEME = process.env.PILOT_THEME ? path.resolve(process.env.PILOT_THEME) : path.resolve(HERE, '..');
const src = f => { try { return fs.readFileSync(path.join(THEME, f), 'utf8'); } catch (e) { return ''; } };

const t = suite('model labels: measured, LiDAR-derived, procedural (TF20)');
const HUNK = /function groundWordLL\(/.test(src('pilot.js')) ? undefined : "needs TF20's pilot.js hunk (WP01): /tmp/vk/build/TF20/HUNKS/pilot.js.ground-words.diff";

// 1. the checker
t.ok('the checker passes the good examples and fails the bad ones', () => assert.deepEqual(selfCheck(), []));

// 2. pylons: what a person reads
const page = openPage({ ga: fixtures() });
page.run(1500);
const py = page.eval(() => window.PILOT && PILOT.pylons ? { label: PILOT.pylons.LABEL || '', note: PILOT.pylons.NOTE || '' } : null);
if (!py) t.ok('pylons: their label and note say how they are placed and drawn', () => assert.fail('no PILOT.pylons'), { unless: 'not built in this tree: pilot-pylons.js (pkg/N4)' });
else {
  t.ok('pylons: the label says the positions are estimated and passes the checker', () => { assert.match(py.label, /estimated positions?/); assert.deepEqual(checkLabel(py.label), []); });
  t.ok('pylons: shape and sag are drawn by rule ("by voltage class"), and say they are not surveyed', () => { assert.match(py.label, /by voltage class/); assert.match(py.label, /not surveyed/); });
  t.ok('pylons: the one-time note says the same and passes the checker', () => { assert.match(py.note, /estimated positions?/); assert.deepEqual(checkLabel(py.note), []); });
}

// 3. the ground readout. Thorpe Marsh (GridAtlas atlas-v9 grid_substations.geojson; © OpenStreetMap contributors, ODbL)
const LAT = 53.5755438, LON = -1.0894264;
const gnd = () => page.eval(() => document.getElementById('h-gnd').textContent);
page.pose({ lat: LAT, lon: LON, agl: 230, pitch: -0.6, hold: true }); page.run(600);
const g0 = gnd();
t.ok('ground unknown: the readout says unknown, never 0 m, and passes the checker as a ground state', () => {
  assert.match(g0, /unknown/); assert.doesNotMatch(g0, /(^|[^\d])0 m/); assert.deepEqual(checkLabel(g0, { kind: 'ground' }), []); });
// LiDAR stood in for, covering the point in full (weight 1): the heights reach the core through its hook
page.eval(() => { window.__w = 1; PILOT.lidar = PILOT.lidar || {}; PILOT.lidar.__stand = true;
  PILOT.lidar.height = function () { return { h: 12.4, w: window.__w }; }; PILOT.lidar.gain = function () { return 1; };
  PILOT.groundSource(function () { return 12.4; }); return 1; });
page.pose({ lat: LAT, lon: LON, agl: 230, pitch: -0.6, hold: true }); page.run(600);
const g1 = gnd();
t.ok('ground known: the readout gives the height', () => assert.match(g1, /\b12 m AMSL/, g1));
t.ok('ground from the LiDAR survey: the readout says measured, with the survey year or that it is not stated', () => {
  assert.match(g1, GROUND.measured, g1); assert.deepEqual(checkLabel(g1, { kind: 'ground' }), []); }, { unless: HUNK });
page.eval(() => { window.__w = 0.5; return 1; }); page.run(600);
const g2 = gnd();
t.ok("over the survey's feathered edge: the readout says blended", () => assert.match(g2, GROUND.blended, g2), { unless: HUNK });
t.ok('PILOT.groundWords(lat, lon) gives the same words to other modules (Go to, the view in words, the walk)', () =>
  assert.match(page.eval((la, lo) => PILOT.groundWords ? PILOT.groundWords(la, lo) : '', LAT, LON), GROUND.blended), { unless: HUNK });
page.eval(() => { PILOT.groundSource(null); if (PILOT.lidar && PILOT.lidar.__stand) delete PILOT.lidar; return 1; });

// 4. ENGINE-1's lookups, when they exist
const ENGINE = path.join(THEME, 'grid-engine.mjs');
const NO_LOOKUPS = 'not built yet: ENGINE-1 towerHeight and siteMassing (LIDAR-1-PROCEDURAL-SPEC.md section 4; pkg/ENGINE-1, ART-1)';
if (!fs.existsSync(ENGINE)) t.ok('ENGINE-1 lookups return a label with every value', () => assert.fail('no grid-engine.mjs in this tree'), { unless: NO_LOOKUPS });
else {
  const E = await import(pathToFileURL(ENGINE).href);
  const lookups = ['towerHeight', 'siteMassing'].filter(k => typeof E[k] === 'function');
  if (!lookups.length) t.ok('ENGINE-1 lookups return a label with every value', () => assert.fail('grid-engine.mjs has no towerHeight or siteMassing'), { unless: NO_LOOKUPS });
  for (const k of lookups) t.ok(`ENGINE-1 ${k}: an unknown id returns the procedural form with a label that passes the checker`, () => {
    const r = E[k]('tf20-no-such-id'); assert.ok(r && typeof r.label === 'string', JSON.stringify(r)); assert.deepEqual(checkLabel(r.label), []); });
}

// 6. ENGINE-1's ground and layer catalogue (facade 0.1.2, GROUNDS and LAYERS: what the panel shows): each ground carries a
// 'says' line that names its ground (VIEW_WORDS), each model layer's title a provenance word. Strict once a ground entry has
// 'says'; until then named xfails (ENGINE-1 0.1.2's titles name no ground; 'Substations' names no provenance).
let ENG = null;
if (fs.existsSync(ENGINE)) { try { ENG = await import(pathToFileURL(ENGINE).href); } catch (e) { ENG = null; } }
const CAT = ENG && Array.isArray(ENG.GROUNDS) && Array.isArray(ENG.LAYERS);
const SAYS = CAT && ENG.GROUNDS.some(g => typeof g.says === 'string');
const NO_CAT = CAT ? "not built yet: a 'says' line on each ground of ENGINE-1's catalogue (words: VIEW_WORDS in model_words.mjs; ART-1)" : 'not built yet: ENGINE-1 GROUNDS and LAYERS (facade 0.1.2, pkg/ENGINE-1)';
t.ok("ENGINE-1 catalogue: every ground says what it is made of", () => { assert.ok(CAT, 'no catalogue');
  ENG.GROUNDS.forEach(g => assert.deepEqual(checkGroundView(g.says || g.title), [], g.id + ': ' + (g.says || g.title))); }, { unless: SAYS ? undefined : NO_CAT });
t.ok("ENGINE-1 catalogue: every model layer's title says how its things are placed or drawn", () => { assert.ok(CAT, 'no catalogue');
  ENG.LAYERS.forEach(l => assert.deepEqual(checkLayerRow(l.says || l.title, 'on', l.id), [], l.id + ': ' + (l.says || l.title))); }, { unless: SAYS ? undefined : NO_CAT });

// 5. views and layers (owner addendum 62: views are added as layers, never swapped; TF15's panel, learned from GridAtlas's):
// each ground view's row says what its ground is made of; each layer row says its state, and one not loaded says so.
// The rows: a ground view's row is today's [data-p-view] (pilot-view.js: Satellite, Grid Highway, Map). TF20 asks the panel to
// add data-p-ground="terrain-model|procedural|measured|flat" to each, and data-p-layer="<layer>" with
// data-p-state="on|loading|off|not-loaded|failed|not-built" to each layer's row. Today's view rows do not name their ground: xfail,
// named, until a row carries data-p-ground; from then on every view row is checked.
page.eval(() => { PILOT.panels().forEach(function (p) { PILOT.openPanel(p.name); }); return 1; });
page.run(300);
const VL = page.eval(() => {
  var txt = function (e) { return ((e.getAttribute('aria-label') || '') + ' ' + e.textContent).replace(/\s+/g, ' ').trim(); };
  return { v: Array.prototype.map.call(document.querySelectorAll('[data-p-view]'), function (e) { return { id: e.getAttribute('data-p-view'), ground: e.getAttribute('data-p-ground'), text: txt(e) }; }),
           g: Array.prototype.map.call(document.querySelectorAll('[data-p-ground]'), function (e) { return { ground: e.getAttribute('data-p-ground'), text: txt(e) }; }),
           l: Array.prototype.map.call(document.querySelectorAll('[data-p-layer][data-p-state]'), function (e) { return { id: e.getAttribute('data-p-layer'), state: e.getAttribute('data-p-state'), text: txt(e) }; }) };
});
const NO_PANEL = 'not built yet: the views and layers panel (owner addendum 62, TF15): rows with data-p-view, and data-p-layer with data-p-state';
const KEY = { on: 'on', loading: 'loading', off: 'off', 'not-loaded': 'notLoaded', failed: 'failed', 'not-built': 'notBuilt' };
// Ground rows: every element carrying data-p-ground (TF15's panel puts it on each ground view's row; the older compact
// view buttons, [data-p-view], stay as they are: nothing withdrawn, addendum 62).
const VIEWS_BUILT = VL.g.length > 0;
t.ok('views: every ground row says what its ground is (terrain model, procedural, measured LiDAR with its year, or no heights)', () => {
  assert.ok(VL.g.length, 'no [data-p-ground] rows'); VL.g.forEach(r => assert.deepEqual(checkGroundView(r.text), [], r.ground + ': ' + r.text)); },
  { unless: VIEWS_BUILT ? undefined : 'not built yet: each ground view row names its ground, data-p-ground (owner addendum 62, TF15; words: VIEW_WORDS in model_words.mjs); today: ' + VL.v.map(r => r.id + ' "' + r.text + '"').join(', ') });
t.ok("views: each ground row's data-p-ground agrees with its words", () => {
  assert.ok(VL.g.length, 'no [data-p-ground] rows'); VL.g.forEach(r => { assert.ok(GROUND_ATTR[r.ground], 'unknown data-p-ground ' + r.ground); assert.match(r.text, GROUND_ATTR[r.ground], r.ground + ': ' + r.text); }); },
  { unless: VIEWS_BUILT ? undefined : 'not built yet: data-p-ground on the ground rows (owner addendum 62, TF15)' });
t.ok('layers: every layer row says its state (not loaded when it is not, never a count of 0); a model layer says how it is placed and drawn', () => {
  assert.ok(VL.l.length, 'no [data-p-layer][data-p-state] rows');
  VL.l.forEach(r => { assert.ok(KEY[r.state], r.id + ': unknown data-p-state ' + r.state); assert.deepEqual(checkLayerRow(r.text, KEY[r.state], r.id), [], r.id + ' (' + r.state + '): ' + r.text); }); },
  { unless: VL.l.length ? undefined : NO_PANEL });
await t.done(page);
