// A7 (relay 1935): the lines diff on top of B11's pilot-grid hunk, checked on A2's headless harness. No browser.
//   node test_lines_four_views.mjs [THEMES_DIR]      (default /tmp/vk/build/A7/themes, made by /tmp/vk/build/A7/mkthemes.sh)
// Three trees: before (train 3, base/3), b11alone (base/3 + pkg/B11's wide layer + B11's hunk + A7's diff: the budget has
// no law) and after (the same on pkg/A7's budget, with A7's other hunks). Four views, a 390 x 844 phone pitched 28
// degrees looking north, all four voltages switched on, at the starting quality:
//   budget absent:  no voltage has fewer strokes on screen than train 3 draws
//   budget present: the design study's numbers (K05 results.txt), stroke for stroke, and every voltage on screen is drawn
//   Re-pinned for the route copy (TF2, coordinator's ruling after 03:17Z on 7 December): from 2,500 m up pilot-grid.js draws the
//   copy that holds each line within 15 m of its mapped route (function coarseKeep: Douglas-Peucker, no chord over 1.5 km) in
//   place of every vertex 450 m on, which cut bends up to 154 m off the route. A tree with that copy is held to the route
//   copy's counts below, measured on pkg/TF2-4; a tree with the 450 m copy is still held to K05's numbers, unchanged. The
//   companion that proves the extra strokes are on the route is headless/journeys/placement.mjs (ROUTE: within 20 m of the
//   mapped route at 2.5 to 8 km). The two 2,400 m views use mapped vertices, so both counts are the same there.
// The after tree may be one of three things, and the test says which it found:
//   wired   its pilot-grid.js calls the law (B11's hunk and A7's diff are in): the checks above
//   alone   the law is in its budget and no module calls it yet (pkg/A7 by itself): it must draw exactly what train 3
//           draws, stroke for stroke; the budget-present checks are printed as "wait" lines, not failures
//   none    no law in its budget: it is held to "no voltage below train 3" like the b11alone tree
// Exit 0 when every check that applies passes.
import fs from 'node:fs';
import { openPage } from '/tmp/vk/build/A2/headless/pilot-headless.mjs';
const ROOT = process.argv[2] || '/tmp/vk/build/A7/themes', P28 = -28 * Math.PI / 180, KINDS = ['400', '275', '132', '66'];
const VIEWS = [
  { name: '13 km over 52.5, -1.5', lat: 52.5, lon: -1.5, agl: 13000, k05: [496, 489, 1019, 566], route: [497, 683, 1179, 775] },
  { name: '13 km over London', lat: 51.5074, lon: -0.1278, agl: 13000, k05: [462, 209, 858, 4], route: [487, 265, 812, 4] },
  { name: '2,400 m over central London', lat: 51.5074, lon: -0.1278, agl: 2400, k05: [414, 407, 369, 2], route: [414, 407, 369, 2] },
  { name: '2,400 m over Thorpe Marsh', lat: 53.5886, lon: -1.0906, agl: 2400, k05: [175, 13, 124, 257], route: [175, 13, 124, 257] }
];
function run(tree) {
  const page = openPage({ theme: ROOT + '/' + tree + '/tools/explore/theme', dpr: 3, mirror: '/home/claude/gridatlas', storage: { 'p-grid-on': { 400: true, 275: true, 132: true, 66: true, subs: true }, 'p-lines3d-on': '1' } });
  page.until(() => PILOT.debug().ready, { what: 'core ready' });
  page.pose({ lat: 52.5, lon: -1.5, agl: 3000, pitch: P28 });
  page.until(() => { const a = PILOT.layer('grid') && PILOT.layer('grid')._api; return a && ['400', '275', '132', '66', 'subs'].every(k => a.state[k].state === 'ready'); }, { frames: 3600, idle: 20, what: 'grid files loaded' });
  const col = k => page.eval(k => { const a = PILOT.layer('grid')._api; return (a.col && a.col(k)) || ({ 400: '#0054ff', 275: '#ff0000', 132: '#00cc00', 66: '#b200ff' })[k]; }, k);
  const cols = KINDS.map(col), rows = [];
  for (const v of VIEWS) {
    page.work(20); page.eval(() => { PILOT.budget.quality(1); return true; });
    page.pose({ lat: v.lat, lon: v.lon, agl: v.agl, hdg: 0, pitch: P28, hold: true, frames: 4 });
    const shot = page.frames(2).shot();
    rows.push({ segs: cols.map(c => shot.segments({ layer: 'grid', colour: c })), on: cols.map(c => shot.onScreen({ layer: 'grid', colour: c })), law: page.eval(() => !!(PILOT.budget.seenSegLL && PILOT.budget.takeEvenN)) });
  }
  return { rows, problems: page.problems().map(p => p.message) };
}
const R = { before: run('before'), b11alone: run('b11alone'), after: run('after') };
let bad = 0; const say = (ok, text) => { console.log((ok ? 'ok   ' : 'FAIL ') + text); if (!ok) bad++; };
const f = a => a.join('/');
const read = (t, file) => { try { return fs.readFileSync(ROOT + '/' + t + '/tools/explore/theme/' + file, 'utf8'); } catch (e) { return ''; } };
const MODE = !R.after.rows[0].law ? 'none' : /seenSegLL\(/.test(read('after', 'pilot-grid.js')) ? 'wired' : 'alone';
const ROUTE_COPY = /function coarseKeep\(/.test(read('after', 'pilot-grid.js'));   // the route copy (TF2): its own counts; else K05's
console.log('after tree copy: ' + (ROUTE_COPY ? 'route copy (within 15 m of the mapped route; counts re-pinned by ruling, companion headless/journeys/placement.mjs)' : '450 m copy (K05\'s numbers)'));
console.log('after tree: ' + { wired: 'wired (its grid module calls the law)', alone: 'alone (the law is in the budget, no module calls it yet)', none: 'none (no law in its budget)' }[MODE]);
for (const t of Object.keys(R)) say(R[t].problems.length === 0, t + ': no page error' + (R[t].problems.length ? ' (' + R[t].problems.join(' | ') + ')' : ''));
say(!R.before.rows[0].law && !R.b11alone.rows[0].law, 'the reference trees (train 3, and B11 with the diff) have no law in their budget');
VIEWS.forEach((v, i) => {
  const b = R.before.rows[i], w = R.b11alone.rows[i], a = R.after.rows[i];
  console.log(`\n${v.name} (segments stroked by the grid layer, 400/275/132/66 kV; on screen in brackets)`);
  console.log(`  train 3            ${f(b.segs)}   (${f(b.on)})`);
  console.log(`  B11 + diff, no law ${f(w.segs)}   (${f(w.on)})`);
  console.log(`  with the law       ${f(a.segs)}   (${f(a.on)})`);
  say(KINDS.every((k, j) => w.on[j] >= b.on[j]), 'budget absent: no voltage has fewer strokes on screen than train 3');
  say(KINDS.every((k, j) => w.segs[j] >= b.segs[j]), 'budget absent: no voltage has fewer strokes in all than train 3');
  if (MODE === 'wired') {
    const want = ROUTE_COPY ? v.route : v.k05;
    say(f(a.segs) === f(want), ROUTE_COPY ? `budget present: the route copy's numbers ${f(want)} (K05's on the 450 m copy: ${f(v.k05)})` : `budget present: K05's numbers ${f(want)}`);
    say(KINDS.every((k, j) => a.on[j] >= b.on[j]), 'budget present: no voltage has fewer strokes on screen than train 3');
    // K05 counts a 50 px margin round the screen; a voltage with a handful of segments may lie wholly in that margin
    say(KINDS.every((k, j) => (ROUTE_COPY ? v.route : v.k05)[j] < 20 || a.on[j] > 0), 'budget present: every voltage with 20 segments or more in view has strokes on the screen itself');
  } else if (MODE === 'alone') {
    say(f(a.segs) === f(b.segs) && f(a.on) === f(b.on), 'the law alone changes nothing drawn: stroke for stroke as train 3');
    console.log(`wait budget present: K05's numbers ${f(v.k05)} (when B11's hunk and A7's diff are in pilot-grid.js)`);
  } else say(KINDS.every((k, j) => a.on[j] >= b.on[j] && a.segs[j] >= b.segs[j]), 'no law in the after tree: no voltage below train 3');
});
console.log(bad ? `\n${bad} check(s) failed` : '\nall checks passed');
process.exit(bad ? 1 : 0);
