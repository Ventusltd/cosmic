// REPD projects whose capacity is not stated read "not stated" on the card, the list and the map, never "0 MW" (TF20; owner:
// unknown is never zero; VR-1 part A puts REPD projects in the model).
//
// GridAtlas's registry 202611132345 (the one Drone View loads) gives capacity_mw 0.0 for 1,126 of its 11,329 projects whose
// capacity the register leaves blank; train 4c and live read that 0 as a number: "Capacity 0 MW" on the card, "0 MW" on the
// map's label and in the list. D5's fix (a211910, in train 5 only) reads 0 and blanks as not stated. This package carries
// D5's commit onto train/4c-pre unchanged; this file checks it end to end on the page's own scripts in node (A2's harness):
// a fixture registry with four solar farms near Lincoln, 1.5 km apart: capacity 0.0, blank, missing, and 50 MW.
// Run: node tools/explore/theme/headless/test_repd_zero_not_stated.mjs
//      (before the harness is in the tree: PILOT_HEADLESS=/tmp/vk/build/A2/headless PILOT_THEME=<theme> node <this file>)
// Lane TF20. Apache-2.0.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const HL = [process.env.PILOT_HEADLESS, HERE, '/tmp/vk/build/A2/headless'].filter(Boolean).find(d => fs.existsSync(path.join(d, 'pilot-headless.mjs')));
if (!HL) { console.log('headless REPD zero not stated: skipped, no harness (pkg/A2 brings it; or set PILOT_HEADLESS)'); process.exit(process.env.HEADLESS_NOSKIP === '1' ? 1 : 0); }
if (!process.env.PILOT_THEME) process.env.PILOT_THEME = path.resolve(HERE, '..');
const THEME = process.env.PILOT_THEME;
const { openPage } = await import(pathToFileURL(path.join(HL, 'pilot-headless.mjs')).href);
const { suite, assert } = await import(pathToFileURL(path.join(HL, 'check.mjs')).href);

const t = suite('REPD: capacity not stated reads not stated, never 0 MW (TF20)');
const src = fs.readFileSync(path.join(THEME, 'pilot-repd.js'), 'utf8');
const GEN = (/var GEN = '(\d+)'/.exec(src) || [])[1], SCHEMA = (/SCHEMA = '([^']+)'/.exec(src) || [])[1];
const at = (k) => [53.23, -0.54 + k * 0.022];
const rec = (k, mw) => ({ repd_ref: 9100 + k, name: 'TF20 test farm ' + k, technology: 'solar', status: 'operational', latitude: at(k)[0], longitude: at(k)[1], ...(mw === undefined ? {} : { capacity_mw: mw }) });
const REG = { schema: SCHEMA, generation: GEN, source: { dataset: 'TF20 fixture', publisher: 'test' }, records: [rec(0, 0.0), rec(1, ''), rec(2, undefined), rec(3, 50)] };
const page = openPage({ routes: [{ url: 'repd_browser_registry_', json: REG }] });
page.until(() => PILOT.camLL && PILOT.layer('repd'), { idle: 50 });
const n = page.wait(() => { PILOT.setLayerVisible('repd', true); return PILOT.layer('repd')._api.load(); }, null, { frames: 600 });
t.ok('the fixture registry loads: four farms', () => assert.equal(n, 4));
const card = ref => page.eval(r => { var a = PILOT.layer('repd')._api, c = a.cardOf(a.byRef(r)); var d = document.createElement('div'); d.innerHTML = c.html; return d.textContent.replace(/\s+/g, ' '); }, ref);
const ZERO = /(^|[^\d.])0(\.0+)? ?MW/;
for (const [k, what] of [[0, 'capacity 0.0'], [1, 'capacity blank'], [2, 'capacity missing']]) {
  const c = card(9100 + k);
  t.ok(`card, ${what}: "Capacity not stated", never "0 MW"`, () => { assert.doesNotMatch(c, ZERO, c.slice(0, 300)); assert.match(c, /Capacity ?not stated/, c.slice(0, 300)); });
}
const c50 = card(9103);
t.ok('card, 50 MW: the stated capacity is kept', () => assert.match(c50, /Capacity ?50 MW/, c50.slice(0, 300)));
t.ok('the brief other modules read gives null for not stated, never 0', () => {
  const b = page.eval(() => { var a = PILOT.layer('repd')._api; return [9100, 9101, 9102, 9103].map(function (r) { return a.brief({ i: a.byRef(r), d: 0 }).mw; }); });
  assert.deepEqual(b, [null, null, null, 50]); });
// the map, high: projects whose capacity is not stated are not hidden as if they were small (R3's rule in train 5; STATUS.md
// "never hidden as small"). From 9,000 m only sites of a minimum stated size are drawn; not stated stays drawn.
page.pose({ lat: 53.23, lon: -0.507, agl: 9000, pitch: -1.45, hold: true });
page.frames(6);
const high = page.eval(() => PILOT.layer('repd')._drawn);
t.ok('from 9,000 m the three farms whose capacity is not stated are still drawn, with the 50 MW one', () => assert.equal(high, 4, high + ' drawn'));
// the map, low: labels are drawn at the lowest level of detail within 4 km (the label adds " · <MW>" only when stated).
// 600 m straight down over the farm whose register says 0.0
page.pose({ lat: at(0)[0], lon: at(0)[1], agl: 600, pitch: -1.45, hold: true });
const labels = page.frames(6).shot().texts().map(x => String(x.text)).filter(s => /TF20 test farm/.test(s));
t.ok('the map labels the farm at 600 m', () => assert.ok(labels.some(s => /TF20 test farm 0/.test(s)), JSON.stringify(labels)));
t.ok('no map label says "0 MW"', () => assert.ok(!labels.some(s => ZERO.test(s)), JSON.stringify(labels)));
await t.done(page);
