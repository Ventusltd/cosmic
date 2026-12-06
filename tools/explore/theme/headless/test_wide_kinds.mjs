// Ported from the browser: a voltage the visitor has switched on is drawn at every height (owner addendum 21, WIDE-132).
//
// Browser twin: test_pilot_wide_kinds.py::test_ink_in_the_voltage_colour_at_every_height (builder B11, pkg/B11). Owner,
// at 302,973 m with "132 kV lines" switched on: "132kV lines don't render in the majestic satelite view with altitude
// raised". The twin counts pixels whose hue is near the voltage's colour at 13 km and 300 km (132 kV) and at 4 km and
// 300 km (66 kV), switched on and off.
//
// Here the same cases (read from the twin's CASES when the file is in the tree) are asked of the recording context:
//   as the twin sets the page up (dark wire ground, dpr 3, REPD on, substations off):
//     ON   something in the voltage's hue is stroked on screen; the ink estimate is at least 40 px^2 above OFF;
//     OFF  the line layers (grid, zoom-wide) stroke nothing in that hue; whatever else has that hue is named by layer;
//   as the owner saw it (the default satellite view, which the twin does not cover):
//     ON   the layers that draw lines in that view stroke the voltage on screen; OFF they stroke none of it.
//   and switched off from the start, the 132 and 66 kV files are never asked for.
// A tree without the change (pilot-zoomout.js has no caller of takeThin) reports the failing checks as xfail, "not built
// yet", and stays green; HEADLESS_STRICT=1 makes them failures. Real atlas-v9 files from the local GridAtlas clone
// (GA_MIRROR, default /home/claude/gridatlas); skipped with a plain message when it is absent.
// What this cannot see: pixels. A hue window over real pixels also counts blends of other colours (see README.md).
// Run: node tools/explore/theme/headless/test_wide_kinds.mjs      (another tree: PILOT_THEME=<its theme folder>)
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { openPage, THEME, GA_REL, GA_FILES } from './pilot-headless.mjs';
import { suite, assert, twinBlock } from './check.mjs';
import { GRID_ALL_ON } from './fixtures.mjs';

const t = suite('wide kinds (132 and 66 kV at every height)');
const MIRROR = process.env.GA_MIRROR || '/home/claude/gridatlas';
if (!GA_FILES.every(f => fs.existsSync(path.join(MIRROR, GA_REL, f)))) {
  t.skip(`GridAtlas atlas-v9 files are not at ${path.join(MIRROR, GA_REL)}: nothing was tested`);
  await t.done(); process.exit(0);
}

// the tree as the twin runs it: pilot-grid.js with B11's hunk when the tree does not have it yet and the hunk is there
function themeWithHunk() {
  const grid = fs.readFileSync(path.join(THEME, 'pilot-grid.js'), 'utf8'), hunk = process.env.WIDE_GRID_HUNK || '/tmp/vk/build/B11/HUNKS/pilot-grid.js.diff';
  const zf = path.join(THEME, 'pilot-zoomout.js'), zoomBuilt = fs.existsSync(zf) && /takeThin\(/.test(fs.readFileSync(zf, 'utf8'));
  if (grid.includes('kindsFor(') || !zoomBuilt || !fs.existsSync(hunk)) return { theme: THEME, hunk: null };
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'headless-wide-'));
  for (const f of fs.readdirSync(THEME)) if (fs.statSync(path.join(THEME, f)).isFile() && !/^test_/.test(f)) fs.copyFileSync(path.join(THEME, f), path.join(tmp, f));
  try { execFileSync('patch', ['-s', path.join(tmp, 'pilot-grid.js'), hunk], { stdio: 'pipe' }); return { theme: tmp, hunk }; }
  catch (e) { t.note(`B11's pilot-grid hunk does not apply to this tree (${String(e.message).split('\n')[0]}): the tree is tested as it is`); return { theme: THEME, hunk: null }; }
}
const { theme, hunk } = themeWithHunk();
const zoomFile = path.join(theme, 'pilot-zoomout.js'), built = fs.existsSync(zoomFile) && /takeThin\(/.test(fs.readFileSync(zoomFile, 'utf8'));
const unless = built ? undefined : 'not built yet: WIDE-132 (pkg/B11)';
t.note(`tree ${THEME}${hunk ? ' with ' + hunk : ''}: the wide layer ${built ? 'asks the thin reserve (built)' : 'has no caller of takeThin (not built)'}`);

// cases: the twin's own list when it is in this tree, else the order's
const twinFile = path.join(THEME, 'test_pilot_wide_kinds.py'), twin = fs.existsSync(twinFile) ? fs.readFileSync(twinFile, 'utf8') : '';
let CASES = [['132', 52.5, -1.5, 13000, -1.45], ['132', 51.5072, -0.1276, 13000, -0.49], ['132', 52.5, -1.5, 300000, -1.45], ['66', 53.40, -1.25, 4000, -1.45], ['66', 52.5, -1.5, 300000, -1.45]];
const cm = /^CASES\s*=\s*\[([\s\S]*?)\]\s*$/m.exec(twin);
if (cm) {
  const got = [...cm[1].matchAll(/\(\s*'(\d+)'\s*,\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*,\s*(\d+)\s*(?:,\s*(-?[\d.]+)\s*)?\)/g)].map(m => [m[1], +m[2], +m[3], +m[4], m[5] == null ? -1.45 : +m[5]]);
  if (got.length) CASES = got;
}
const SPY = twinBlock(twin, 'SPY');
const LINE_LAYERS = ['grid', 'zoom-wide'];
const colourOf = (page, k) => page.eval(k => { const a = PILOT.layer('grid') && PILOT.layer('grid')._api; return (a && a.col && a.col(k)) || (PILOT.lines3d && PILOT.lines3d.colour(k)) || ({ 400: '#0054ff', 275: '#ff0000', 132: '#00cc00', 66: '#b200ff' })[k]; }, k);
const ready = page => page.until(() => PILOT.layer('grid') && ['400', '275', '132', '66'].every(k => PILOT.layer('grid')._api.state[k].state === 'ready'), { idle: 250, frames: 400, what: 'the four voltage files loaded' });
// switch, hold the pose, let a second pass (the modules re-read the switches at most once a second), then look
function look(page, k, on, la, lo, agl, pitch) {
  page.grid({ [k]: on }); page.pose({ lat: la, lon: lo, agl, pitch }); page.sleep(1200); return page.frames(6).shot();
}
const hueBy = (shot, col) => Object.fromEntries(Object.entries(shot.byLayer({ hue: [col, 18] })).map(([l, o]) => [l, o.on + (o.fills ? '+' + o.fills + 'f' : '')]));

// ---------------------------------------------------------------- A. the page as the twin sets it up
const dark = openPage({ theme, dpr: 3, reducedMotion: false, mirror: MIRROR, storage: { 'p-grid-on': GRID_ALL_ON, 'p-darkfx-on': '1' }, url: '#at=52.5,-1.5,13000&dark=10&darkg=wire' });
dark.work(20);   // frames cost 20 ms: the budget's governor neither steps the quality up nor down
dark.until(() => window.PILOT && PILOT.budget && PILOT.layers().length > 8, { what: 'the layers' });
dark.eval(() => { PILOT.stop && PILOT.stop(); const r = PILOT.layer('repd'); if (r) { PILOT.setLayerVisible('repd', true); r._api && r._api.load && r._api.load().catch(() => {}); } return true; });
ready(dark);
dark.grid({ subs: false });   // substation squares share the class colours: lines only, as the twin does
const table = [];
for (const [k, la, lo, agl, pitch] of CASES) {
  const col = colourOf(dark, k), where = `${k} kV at ${agl.toLocaleString('en-GB')} m over ${la}, ${lo}`, hue = { hue: [col, 18] };
  const on = look(dark, k, true, la, lo, agl, pitch), stats = dark.eval(() => (PILOT.zoomout && PILOT.zoomout.stats && PILOT.zoomout.stats().thin) || null);
  const off = look(dark, k, false, la, lo, agl, pitch);
  const spy = SPY ? dark.wait(`(${SPY})`, col) : null;
  dark.grid({ [k]: true });
  const row = { kv: k, agl, lod: on.view.lod, colour: col, on: on.onScreen(hue), inkOn: on.ink(hue), inkOff: off.ink(hue), onBy: hueBy(on, col), offBy: hueBy(off, col), zoom: stats && stats[k] ? stats[k] : null, spyOff: spy };
  table.push(row);
  const wide = agl >= 25000 || undefined;   // from 25 km the wide layer is the only one that draws lines: the part B11 builds
  t.ok(`dark view, ${where}: switched on, its hue is stroked on screen`, () => { assert.ok(row.on > 0 && row.inkOn >= 40, 'nothing in its hue from any layer (layers that drew: ' + Object.keys(on.byLayer()).join(', ') + ')'); return `${row.on} pieces by ${JSON.stringify(row.onBy)}`; }, { unless: wide && unless });
  t.ok(`dark view, ${where}: switching it on adds ink (estimate ${row.inkOn} against ${row.inkOff} px^2)`, () => assert.ok(row.inkOn - row.inkOff >= 40, 'no more ink with it on than with it off'), { unless: wide && unless });
  t.ok(`dark view, ${where}: switched off, grid and zoom-wide stroke nothing in its hue`, () => {
    const left = off.strokes({ ...hue, layer: LINE_LAYERS }).filter(c => c.on > 0); assert.deepEqual(left.map(c => c.layer + ' ' + c.color), []);
  });
  if (spy) t.ok(`dark view, ${where}: the twin's own layer counter (SPY), run here, names no line layer either`, () => assert.deepEqual(Object.keys(spy).filter(l => LINE_LAYERS.includes(l)), []));
  const others = Object.keys(row.offBy).filter(l => !LINE_LAYERS.includes(l) && row.offBy[l] !== '0');
  if (others.length) t.note(`same hue from other layers with ${k} kV off (a pixel test counts these): ${others.map(l => l + ' ' + row.offBy[l]).join(', ')}`);
  if (row.zoom && agl >= 25000) t.ok(`dark view, ${where}: the wide layer's own count equals what was stroked`, () => {
    const segs = on.segments({ ...hue, layer: 'zoom-wide' }); assert.equal(row.zoom.drawn ?? row.zoom.given, segs); return `${segs} segments`;
  });
}

// ---------------------------------------------------------------- B. the default view, as on the owner's phone
const sat = openPage({ theme, dpr: 3, reducedMotion: false, mirror: MIRROR, storage: { 'p-grid-on': GRID_ALL_ON }, url: '#at=52.5,-1.5,13000' });
sat.work(20);
sat.until(() => window.PILOT && PILOT.budget && PILOT.debug().ready, { what: 'ready' });
sat.eval(() => { PILOT.stop && PILOT.stop(); return true; });
ready(sat);
sat.grid({ subs: false });
for (const [k, la, lo, agl, pitch] of CASES) {
  const col = colourOf(sat, k), where = `${k} kV at ${agl.toLocaleString('en-GB')} m over ${la}, ${lo}`, hue = { hue: [col, 18] };
  const on = look(sat, k, true, la, lo, agl, pitch), off = look(sat, k, false, la, lo, agl, pitch);
  sat.grid({ [k]: true });
  const by = hueBy(on, col), n = on.onScreen(hue);
  table.push({ view: 'default', kv: k, agl, lod: on.view.lod, mode: on.mode, on: n, onBy: by, offBy: hueBy(off, col) });
  t.ok(`default view (${on.mode}), ${where}: switched on, it is stroked on screen`, () => { assert.ok(n > 0, 'nothing in its hue from any layer (layers that drew: ' + Object.keys(on.byLayer()).join(', ') + ')'); return `${n} pieces by ${JSON.stringify(by)}`; }, { unless });
  // a line: lineTo segments in an open path. A pin of a data layer may share the hue (RELAY-1959); it is not a voltage's line
  t.ok(`default view, ${where}: switched off, no layer strokes a line in its colour`, () => assert.deepEqual(off.lineStrokes(hue).filter(c => c.on > 0).map(c => c.layer + ' ' + c.color), []));
}

// ---------------------------------------------------------------- C. off from the start: never fetched, never drawn
const cold = openPage({ theme, dpr: 3, reducedMotion: false, mirror: MIRROR, storage: { 'p-grid-on': { ...GRID_ALL_ON, 132: false, 66: false } }, url: '#at=52.5,-1.5,13000' });
cold.until(() => PILOT.layer('grid') && ['400', '275'].every(k => PILOT.layer('grid')._api.state[k].state === 'ready'), { idle: 250, frames: 400, what: '400 and 275 kV loaded' });
for (const agl of [13000, 60000, 300000]) { cold.pose({ lat: 52.5, lon: -1.5, agl }); cold.sleep(2500); cold.frames(4); }
t.ok('132 and 66 kV switched off from the start: their files are never asked for, at 13, 60 or 300 km', () => assert.deepEqual(cold.requests(/grid_(132|66)kv/).map(r => r.url), []));
t.ok('and 400 and 275 kV were asked for once each', () => { const r = cold.requests(/grid_(400|275)kv/).filter(x => x.outcome === 'ok'); assert.equal(r.length, 2, JSON.stringify(r.map(x => x.url))); });

if (process.env.HEADLESS_JSON) fs.writeFileSync(process.env.HEADLESS_JSON, JSON.stringify({ test: 'wide_kinds', theme: THEME, hunk, built, table }, null, 1));
await t.done(dark, sat, cold);
