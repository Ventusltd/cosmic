// Headless checks for pilot-pylons.js (FLUID-5 lane N4): pylons at the mapped points of overhead lines.
//
// What the page draws, read from the recording context of A2's headless harness (the page's own scripts in node, a
// fixed clock, local data only). Browser twin: ../test_pilot_pylons.py, which keeps the look of the rise.
//   A. A made-up fixture (invented names and geometry near Cambridge, not real data):
//      markers only on sections PILOT.seen calls seen, in every frame of the rise; nearest first; reduced motion
//      draws them standing; the label and the note once; the mapped fence only where the substation is seen; the
//      reader of the points release, row by row.
//   B. The pinned GridAtlas release, when it is on this machine, with the points release of draft pull request #173
//      and the mapped outlines: off unless switched on; one file per voltage, only when that voltage is on and the
//      camera is low; decoded exactly; culled to the window; absent, lost or misfit files fall back in silence.
// Run: node tools/explore/theme/headless/test_pylons.mjs
//   PILOT_HEADLESS  folder of the harness when it is not beside this file (pkg/A2: tools/explore/theme/headless)
//   LINE_POINTS     folder of the points release (data/line-points/<stamp>); PYLONS_FP the outline file
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const HDIR = process.env.PILOT_HEADLESS || HERE;
if (!fs.existsSync(path.join(HDIR, 'pilot-headless.mjs'))) {
  console.log(`headless pylons: no harness in ${HDIR} (it is pkg/A2's tools/explore/theme/headless; set PILOT_HEADLESS)`);
  process.exit(3);
}
const { openPage, gaData, GA_REL, lineFeature: line, subFeature: sub, fixtures } = await import(pathToFileURL(path.join(HDIR, 'pilot-headless.mjs')).href);
const { suite, assert } = await import(pathToFileURL(path.join(HDIR, 'check.mjs')).href);
const THEME = process.env.PILOT_THEME || path.resolve(HERE, '..');
if (!fs.existsSync(path.join(THEME, 'pilot-pylons.js'))) {   // another tree, run by the shared runner: not built there yet
  console.log(`  xfail pylons (not built yet: pilot-pylons.js, pkg/N4): no such module in ${THEME}`);
  console.log('headless pylons: 0 checks passed, 1 xfail');
  process.exit(process.env.HEADLESS_STRICT === '1' ? 1 : 0);
}
const LP_DIR = process.env.LINE_POINTS || '';
const FP_FILE = process.env.PYLONS_FP || '';
const t = suite('pylons (at the mapped points of overhead lines)');
const ALL_ON = { 400: true, 275: true, 132: true, 66: true, subs: true };
const R = 4, NEAR = 8;   // px: ink this close to a projected point is "at" it; NEAR is the wider ring that must stay empty

// ------------------------------------------------------------------------------------------------ helpers
const stats = page => page.eval(() => PILOT.pylons.stats());
const towers = page => page.eval(() => PILOT.pylons.towers());
const byKind = list => { const o = {}; for (const x of list) o[x.kind] = (o[x.kind] || 0) + 1; return o; };
const key = (la, lo) => Math.fround(la).toFixed(5) + ',' + Math.fround(lo).toFixed(5);
/** every recorded stroke point of the pylons layer in a shot, as [x, y] pairs */
function ink(shot) {
  const out = [];
  for (const c of shot.select({ layer: 'pylons', op: 'strokes' })) for (const s of c.pts || []) for (let i = 0; i < s.length; i += 2) out.push([s[i], s[i + 1]]);
  return out;
}
// a lattice stands on four feet up to 8.5 m from its mapped point, so "at" widens with nearness (p.d is the distance)
const inkAt = (pts, p, r) => { if (!p) return false; const lim = r != null ? r : Math.max(R, 10 * 523 / p.d); return pts.some(q => Math.hypot(q[0] - p.x, q[1] - p.y) <= lim); };
/** the same strokes, colour for colour and point for point, to within tol px (the held view itself settles by 0.6 px) */
function samePaths(a, b, tol = 1) {
  if (a.length !== b.length) return false;
  for (let i = 0; i < a.length; i++) {
    if (a[i][0] !== b[i][0] || a[i][1].length !== b[i][1].length) return false;
    for (let j = 0; j < a[i][1].length; j++) { const p = a[i][1][j], q = b[i][1][j]; if (p.length !== q.length) return false; for (let k = 0; k < p.length; k++) if (Math.abs(p[k] - q[k]) > tol) return false; }
  }
  return true;
}
/** null when two recordings of the standing pylons are the same within one recording step (0.01 px), else what moved.
    Why a step at all: the core's lens is still settling at 5 s (the page's projection of a fixed point moves about
    3e-6 px a frame at frame 300), so a point on a 0.01 px rounding edge can flip by one step. A rise moves whole pixels. */
function stillMoving(A, B) {
  if (A.length !== B.length) return `still moving after 5 s (the drawing changed: ${B.length} -> ${A.length} points)`;
  for (let i = 0; i < A.length; i++) if (Math.abs(A[i][0] - B[i][0]) > 0.0101 || Math.abs(A[i][1] - B[i][1]) > 0.0101) return `still moving after 5 s: point ${i} ${JSON.stringify(B[i])} -> ${JSON.stringify(A[i])}`;
  return null;
}
function ready(page) {
  page.until(() => window.PILOT && PILOT.pylons && PILOT.debug().ready && !PILOT.debug().flight, { what: 'the page ready' });
  page.eval(() => { window.__notes = []; var n0 = PILOT.note; PILOT.note = function (text, ms) { window.__notes.push(String(text)); return n0(text, ms); }; return true; });
  return page;
}
const gridLoaded = (page, kinds) => page.until(`(function () { var s = PILOT.layer('grid')._api.state; return ${JSON.stringify(kinds)}.every(function (k) { return s[k].state === 'ready'; }); })()`, { what: 'grid files ' + kinds });
const notes = page => page.eval(() => window.__notes);
const credit = page => page.eval(() => document.getElementById('credit').textContent);

// ------------------------------------------------------------------------------------------------ A. the fixture
const LA = 52.2053, LO = 0.1218, M = 1 / 111320, KX = Math.cos(LA * Math.PI / 180);
const east = m => LO + m * M / KX, north = m => LA + m * M;
const run = x => Array.from({ length: 6 }, (_, i) => [north(i * 300), east(x)]);   // six mapped points 300 m apart, running north
const SUB = [north(1800), east(0)], HID = [north(900), east(-105)];
const A = run(0).concat([SUB]);                       // 400 kV overhead line; its last point is the substation's point
const B = run(-70), C = run(-140), D = run(70), E = run(140), F = run(-210), G = run(210);   // seven routes 70 m apart
const FX = fixtures({
  'grid_400kv.geojson': [line('Fixture 400 seen', 400, A, { power: 'line' }), line('Fixture 400 line mapped underground', 400, D, { power: 'line', location: 'underground' })],
  'grid_275kv.geojson': [line('Fixture 275 cable', 275, B, { power: 'cable' }), line('Fixture 275 cable above ground', 275, G, { power: 'cable', location: 'surface' })],
  'grid_132kv.geojson': [line('Fixture 132 untagged', 132, C), line('Fixture 132 seen', 132, E, { power: 'line' })],
  'grid_66kv.geojson': [line('Fixture 66 seen', 66, F, { power: 'line' })],
  'grid_substations.geojson': [sub('Fixture outdoor Sub', 400, SUB[0], SUB[1], { location: 'outdoor' }), sub('Fixture indoor Sub', 132, HID[0], HID[1], { location: 'indoor' })]
});
const square = (c, half) => { const a = half * M, o = half * M / KX; return [[c[1] - o, c[0] - a], [c[1] + o, c[0] - a], [c[1] + o, c[0] + a], [c[1] - o, c[0] + a], [c[1] - o, c[0] - a]]; };
const FPJ = { licence: 'test fixture', atlas: 'fixture', f: [[0, 'c', square(SUB, 60)], [1, 'c', square(HID, 30)]] };
const SEEN = { 400: A.slice(0, 6), 132: E, 66: F }, NOT = { 'cable (hidden)': B, 'not recorded': C, 'a line mapped underground (hidden)': D, 'a cable above ground (seen, but no line)': G };
const WANT = { 400: 6, 132: 6, 66: 6 }, N = 18, SPANS = 15;
// as he arrives: 500 m short of the first points, 500 m up, looking along the routes; the whole fixture is on a phone screen
const POSE = { lat: north(-500), lon: LO, agl: 500, hdg: 0, pitch: -0.38, hold: true, frames: 0 };

function fixturePage(o = {}) {
  const page = ready(openPage({ theme: THEME, reducedMotion: !!o.reduced, url: '?fp=/fx/fp.json' + (o.lp ? '&lp=' + o.lp : ''), ga: FX, storage: { 'p-grid-on': o.on || ALL_ON },
    routes: [{ url: '/fx/fp.json', json: FPJ }].concat(o.routes || []) }));
  gridLoaded(page, Object.keys(o.on || ALL_ON).filter(k => (o.on || ALL_ON)[k]));
  page.keepPoints();
  return page;
}
const proj = (page, pts) => pts.map(p => page.project(p[0], p[1]));

// A1. the rise, frame by frame, with motion
{
  const page = fixturePage();
  page.pose(POSE); page.eval(() => { PILOT.pylons.rebuild(); return true; });
  const frames = [];
  for (let i = 0; i < 330; i++) {   // 5.5 s of page time
    const shot = page.frame(), st = page.eval(() => PILOT.pylons.stats().frame);
    frames.push({ t: shot.t, pts: ink(shot), st, grid: shot.strokes({ layer: 'grid' }).map(c => [c.color, c.pts]) });
  }
  const seenP = Object.fromEntries(Object.entries(SEEN).map(([k, v]) => [k, proj(page, v)]));
  const notP = Object.fromEntries(Object.entries(NOT).map(([k, v]) => [k, proj(page, v)]));
  const last = frames[frames.length - 1];
  t.ok('the fixture is in view: every mapped point of the seven sections projects on screen', () => {
    for (const [k, ps] of Object.entries({ ...seenP, ...notP })) assert.ok(ps.every(p => p && p.inside), k + ' ' + JSON.stringify(ps.filter(p => !p || !p.inside).length));
  });
  t.ok('markers stand at every mapped point of the seen overhead sections and nowhere else in the plan', () => {
    const got = towers(page);
    assert.deepEqual(byKind(got), WANT);
    const want = new Set([].concat(...Object.values(SEEN)).map(p => key(p[0], p[1])));
    assert.deepEqual(got.map(x => x.lat.toFixed(5) + ',' + x.lon.toFixed(5)).sort(), [...want].sort());
    return JSON.stringify(byKind(got));
  });
  t.ok('standing, there is ink at each of those points', () => {
    for (const [k, ps] of Object.entries(seenP)) ps.forEach((p, i) => assert.ok(inkAt(last.pts, p), `${k} kV point ${i} has no ink within ${R} px`));
    return last.pts.length + ' recorded points';
  });
  t.ok('in every one of the 330 frames: no ink of the layer at any mapped point of a hidden, unrecorded or cable section', () => {
    let checked = 0;
    for (const f of frames) for (const [k, ps] of Object.entries(notP)) ps.forEach((p, i) => { checked++; assert.ok(!inkAt(f.pts, p, NEAR), `${k}, point ${i} at ${Math.round(p.x)},${Math.round(p.y)}: ink within ${NEAR} px at t=${Math.round(f.t)}: ${JSON.stringify(f.pts.filter(q => Math.hypot(q[0] - p.x, q[1] - p.y) <= NEAR).slice(0, 6))}`); });
    return checked + ' point-frames clear';
  });
  t.ok('those sections do not move while the markers rise: the grid layer strokes the same paths, to a pixel, in every frame', () => {
    assert.ok(frames[40].grid.length > 0, 'the grid layer drew its routes');
    for (const f of frames.slice(41)) assert.ok(samePaths(f.grid, frames[40].grid), 'grid strokes changed at t=' + Math.round(f.t));
    return frames[40].grid.length + ' strokes, identical over ' + (frames.length - 41) + ' frames';
  });
  const firstInk = ps => ps.map(p => frames.findIndex(f => inkAt(f.pts, p)));
  t.ok('they stand up nearest first: the first frame with ink at a point never comes before that of a nearer point', () => {
    const all = [];
    for (const [k, ps] of Object.entries(seenP)) firstInk(ps).forEach((fi, i) => all.push({ k, i, d: ps[i].d, fi }));
    assert.ok(all.every(x => x.fi >= 0), 'a marker never appeared');
    all.sort((a, b) => a.d - b.d);
    for (let i = 1; i < all.length; i++) assert.ok(all[i].fi >= all[i - 1].fi - 1, `${JSON.stringify(all[i])} before ${JSON.stringify(all[i - 1])}`);
    const span = (all[all.length - 1].fi - all[0].fi) / 60;
    assert.ok(span > 0.7 && span < 1.6, 'the start travels out at about 1,500 m a second: ' + span.toFixed(2) + ' s over ' + Math.round(all[all.length - 1].d - all[0].d) + ' m');
    return `first at frame ${all[0].fi}, last at ${all[all.length - 1].fi}: ${span.toFixed(2)} s over ${Math.round(all[all.length - 1].d - all[0].d)} m`;
  });
  t.ok('a marker rises over 0.7 s: frames with markers still rising are seen, then none', () => {
    const rising = frames.filter(f => f.st && f.st.rising > 0).length, waiting = frames.filter(f => f.st && f.st.waiting > 0).length;
    assert.ok(rising > 60 && waiting > 20, JSON.stringify({ rising, waiting }));
    assert.deepEqual([last.st.rising, last.st.waiting, last.st.standing], [0, 0, N]);
    return `${rising} frames with a marker rising; at the end ${N} standing`;
  });
  t.ok('conductors only between consecutive mapped points, strung after both ends stand', () => {
    assert.equal(stats(page).window.spans, SPANS);
    assert.equal(last.st.spans, SPANS);
    const firstSpan = frames.findIndex(f => f.st && f.st.spans > 0), firstStanding = frames.findIndex(f => f.st && f.st.standing >= 2);
    assert.ok(firstSpan > firstStanding && firstStanding > 0, JSON.stringify({ firstSpan, firstStanding }));
    return `first span at frame ${firstSpan}, two markers standing at frame ${firstStanding}`;
  });
  t.ok('what is drawn only grows while they rise, then holds still', () => {
    const segs = frames.map(f => f.st ? f.st.segs : 0), start = segs.findIndex(s => s > 0);
    for (let i = start + 1; i < segs.length; i++) assert.ok(segs[i] >= segs[i - 1] - 2, `segments fell from ${segs[i - 1]} to ${segs[i]} at frame ${i}`);
    // ART-1, 7 December: the same points within one recording step (0.01 px). The core's lens still settles at 5 s: the
    // page's own projection of a fixed point moves about 3e-6 px a frame at frame 300 (ratio 0.967 a frame), so a point
    // that sits on a 0.01 px rounding edge can flip by one step. N4's masts and bars never sat on one; with the full
    // lattice from 8 px two of 7,176 points did. A rise still under way moves points by whole pixels, far above this.
    const A = frames[frames.length - 1].pts, B = frames[frames.length - 30].pts;
    const moved = stillMoving(A, B); assert.equal(moved, null, moved || '');
    return `${segs[segs.length - 1]} segments standing, of ${last.st.granted} granted from the shared pool`;
  });
  // The coordinator's condition on the 0.01 px step (7 December): the same comparison must still catch a pylon that moves
  // by 1 px. Mutations of the recorded standing frame: one point 1 px down; one tower's whole outline 1 px up (the points
  // of the subpaths nearest the screen centre); one point 0.02 px off (two steps). Each must be caught.
  t.ok('the "holds still" comparison still catches a pylon moved by 1 px (and by two recording steps)', () => {
    const base = frames[frames.length - 1].pts, copy = () => base.map(p => p.slice());
    assert.ok(base.length > 20, 'a standing drawing to mutate');
    const one = copy(), k = base.length >> 1; one[k][1] += 1;
    assert.notEqual(stillMoving(one, base), null, 'one point 1 px down was not caught');
    const cx = 195, cy = 422, near = base.map((p, i) => [Math.hypot(p[0] - cx, p[1] - cy), i]).sort((a, b) => a[0] - b[0]).slice(0, 40).map(x => x[1]);
    const tower = copy(); for (const i of near) tower[i][1] -= 1;
    assert.notEqual(stillMoving(tower, base), null, 'a tower outline 1 px up was not caught');
    const two = copy(); two[k][0] += 0.02;
    assert.notEqual(stillMoving(two, base), null, 'a 0.02 px move (two recording steps) was not caught');
    assert.equal(stillMoving(copy(), base), null, 'an unchanged copy must pass');
    return 'a 1 px point, a 1 px tower outline and a 0.02 px point are all caught';
  });
  t.ok('the mapped fence rises only where the substation is seen', () => {
    const s = stats(page);
    assert.equal(s.footprints.state, 'ready'); assert.equal(last.st.fences, 1);
    const cs = c => square(c, c === SUB ? 60 : 30).slice(0, 4).map(q => page.project(q[1], q[0]));
    assert.ok(cs(SUB).filter(p => inkAt(last.pts, p, 3)).length >= 3, 'the seen substation has its fence corners drawn');
    assert.equal(cs(HID).filter(p => inkAt(last.pts, p, 8)).length, 0, 'the indoor substation has none');
    assert.equal(page.eval(() => PILOT.pylons.byRule()), false);
  });
  t.ok('the label is in the credit line once and the note was shown once', () => {
    const c = credit(page), n = notes(page).filter(x => /not surveyed/.test(x));
    assert.equal(c.split('drawn by voltage class, not surveyed').length - 1, 1, c);
    assert.ok(c.includes('Pylons stand at the mapped points of overhead lines'), c);   // "pylons", said to stand at mapped points (owner addendum 26)
    assert.equal(n.length, 1, JSON.stringify(notes(page))); assert.ok(n[0].startsWith('Pylons stand at the mapped points of the line'));
  });
  t.ok('a voltage switched off takes its markers away; the others stay', () => {
    page.grid({ 400: false }).frames(60);
    const pts = ink(page.frame());
    assert.deepEqual(byKind(towers(page)), { 132: 6, 66: 6 });
    assert.equal(seenP[400].filter(p => inkAt(pts, p)).length, 0); assert.equal(seenP[132].filter(p => inkAt(pts, p)).length, 6);
  });
  t.ok('with the 3D grid lines switched off nothing is drawn and the label goes', () => {
    page.eval(() => { PILOT.lines3d.set(false); return true; }); page.frames(3);
    const shot = page.frame();
    assert.equal(shot.count({ layer: 'pylons', op: 'ink' }), 0); assert.ok(!/not surveyed/.test(credit(page)));
    assert.equal(stats(page).frame.why, 'grid lines in 3D switched off');
  });
  await t.done(page);
}

// A2. reduced motion: standing in the first frame they are drawn
{
  const page = fixturePage({ reduced: true });
  page.pose(POSE); page.eval(() => { PILOT.pylons.rebuild(); return true; });
  let first = null;
  for (let i = 0; i < 120 && !first; i++) { const shot = page.frame(), st = page.eval(() => PILOT.pylons.stats().frame); if (st && st.towers) first = { i, st, pts: ink(shot) }; }
  t.ok('reduced motion: the first frame with markers has all of them standing, conductors strung, nothing rising', () => {
    assert.ok(first, 'no frame with markers'); assert.deepEqual([first.st.towers, first.st.standing, first.st.rising, first.st.waiting, first.st.spans], [N, N, 0, 0, SPANS]);
    assert.equal(stats(page).reduced, true);
    return 'frame ' + first.i;
  });
  t.ok('reduced motion: nothing moves in the frames after', () => {
    page.frames(90); const a = JSON.stringify(ink(page.frame())); page.frames(30); assert.equal(JSON.stringify(ink(page.frame())), a);
  });
  t.ok('this layer switched off: the grid module\'s plain markers are the stand-in again and the label goes; back on, they stand down', () => {
    const snap = () => page.eval(() => ({ plain: PILOT.lines3d.markers(), ticks: (PILOT.lines3d.stats() || {}).towers || 0, why: PILOT.pylons.stats().frame.why, label: /not surveyed/.test(document.getElementById('credit').textContent) }));
    const on = snap(); assert.deepEqual([on.plain, on.ticks, on.why, on.label], [false, 0, '', true]);
    page.eval(() => { PILOT.setLayerVisible('pylons', false); return true; }); page.frames(4);
    const off = snap(); assert.equal(page.frame().count({ layer: 'pylons', op: 'ink' }), 0);
    assert.deepEqual([off.plain, off.why, off.label], [true, 'layer switched off', false]); assert.ok(off.ticks >= 6, JSON.stringify(off));
    page.eval(() => { PILOT.setLayerVisible('pylons', true); return true; }); page.frames(4);
    const back = snap(); assert.deepEqual([back.plain, back.ticks, back.why, back.label], [false, 0, '', true]);
    return `${off.ticks} plain markers while it is off`;
  });
  await t.done(page);
}

// A3. the reader of the points release on the fixture: PILOT.seen decides row by row
{
  const enc = (row, pts) => { const out = [row]; let lo = 0, la = 0; for (const p of pts) { const x = Math.round(p[1] * 1e7), y = Math.round(p[0] * 1e7); out.push(x - lo, y - la); lo = x; la = y; } return out; };
  const doc = (kv, features, rows) => ({ schema: 'gridatlas.line-points.v1', release: 'fixture', scale: 10000000, applies_to: { path: `fixture/grid_${kv}kv.geojson`, features }, rows });
  const A2 = A.map((p, i) => i === 3 ? [p[0], east(30)] : p);   // the source has the fourth point 30 m east of where the line file has it
  const routes = [
    { url: '/fx/lp/grid_400kv.points.json', json: doc(400, 2, [enc(0, A2), enc(1, D)]) },             // row 1 is a line mapped underground: listed, hidden
    { url: '/fx/lp/grid_275kv.points.json', json: doc(275, 2, [enc(0, B), enc(1, G)]) },              // cables: a wrong file would list them
    { url: '/fx/lp/grid_132kv.points.json', json: doc(132, 2, [enc(0, C), enc(1, E.slice(0, 5))]) },  // an unrecorded row, and a row one point short
    { url: '/fx/lp/grid_66kv.points.json', text: '', status: 404 }                                    // not published for this voltage
  ];
  const page = fixturePage({ reduced: true, lp: '/fx/lp/', routes });
  page.pose(POSE); page.run(2500);
  const s = stats(page), got = towers(page), pts = ink(page.frame());
  t.ok('points reader on a fixture: one request per voltage switched on', () => {
    const r = page.requests(/points\.json/).map(x => x.url.replace(/^.*\/fx\/lp\//, '') + ' ' + x.status).sort();
    assert.deepEqual(r, ['grid_132kv.points.json 200', 'grid_275kv.points.json 200', 'grid_400kv.points.json 200', 'grid_66kv.points.json 404']);
    assert.deepEqual(['400', '275', '132', '66'].map(k => s.points[k].state), ['ready', 'ready', 'ready', 'absent']);
  });
  t.ok('markers from the file only on the row PILOT.seen calls seen; the hidden, unrecorded and cable rows give none', () => {
    assert.deepEqual(s.window.from, { 400: 'points', 66: 'grid' });
    assert.deepEqual(byKind(got), { 400: 6, 66: 6 });
    assert.deepEqual(s.points['400'].use, { rows: 2, sections: 1, notSeen: 1, plant: 0, mismatch: 0 });
    assert.deepEqual(s.points['275'].use, { rows: 2, sections: 0, notSeen: 2, plant: 0, mismatch: 0 });
    for (const [k, v] of Object.entries(NOT)) assert.equal(proj(page, v).filter(p => inkAt(pts, p, NEAR)).length, 0, k);
  });
  t.ok('the marker stands where the file has the point, not where the line file has it', () => {
    assert.ok(got.some(x => x.lat.toFixed(5) + ',' + x.lon.toFixed(5) === key(A2[3][0], A2[3][1])));
    assert.ok(inkAt(pts, page.project(A2[3][0], A2[3][1])) && !inkAt(pts, page.project(A[3][0], A[3][1]), R));
  });
  t.ok('for the line card: the module says which sections the file gives pylons (the seen 400 kV line; not the one mapped underground, nor a voltage without its file)', () => {
    const m = page.eval(() => { const A = PILOT.layer('grid')._api, P = PILOT.pylons; return [P.marks('400', A.lines('400').lines[0].pl), P.marks(400, A.lines('400').lines[1].pl), P.marks('66', A.lines('66').lines[0].pl), P.marks('275', A.lines('275').lines[1].pl)]; });
    assert.deepEqual(m, [true, false, false, false]);
  });
  t.ok('a row whose point count is not its line\'s is not used, and that section gets no marker', () => {
    assert.deepEqual(s.points['132'].use, { rows: 2, sections: 0, notSeen: 1, plant: 0, mismatch: 1 });
    assert.equal(proj(page, E).filter(p => inkAt(pts, p)).length, 0);
  });
  t.ok('a voltage whose file is not published keeps the grid module\'s own points, and nothing is said about it', () => {
    assert.equal(proj(page, F).filter(p => inkAt(pts, p)).length, 6);
    assert.deepEqual(notes(page).filter(x => !/not surveyed/.test(x)), []);
    assert.ok(!/not published|absent|missing|unavailable|could not|failed|404/i.test(credit(page)), credit(page));
    assert.equal(credit(page).split('Line points: Data © OpenStreetMap contributors (ODbL), via GridAtlas').length - 1, 1, 'the data credit, once, for the voltage that does use the file');
  });
  await t.done(page);
}

// ------------------------------------------------------------------------------------------------ B. the pinned release
const GA = gaData(), GA_ROOT = GA ? path.resolve(GA).slice(0, -GA_REL.replace(/\/$/, '').length) : null;
const haveLP = LP_DIR && ['400', '275', '132', '66'].every(k => fs.existsSync(path.join(LP_DIR, `grid_${k}kv.points.json`)));
if (!GA) t.skip('the GridAtlas release is not on this machine: the checks on real data are not run');
else {
  const subs = JSON.parse(fs.readFileSync(path.join(GA, 'grid_substations.geojson'), 'utf8')).features;
  const at = name => { const f = subs.find(x => x.properties.name === name); return { lat: f.geometry.coordinates[1], lon: f.geometry.coordinates[0] }; };
  const ABHAM = at('Abham Substation'), THORPE = at('Thorpe Marsh Substation');
  // the points release is answered from LINE_POINTS at its own path on any host (GridAtlas's, or the copy pinned at a commit)
  const real = (o = {}) => ready(openPage({ theme: THEME, reducedMotion: true, url: o.lp ? '?lp=' + o.lp : '', mirror: GA_ROOT, storage: { 'p-grid-on': o.on || { 400: true, 275: true, 132: false, 66: false, subs: true } },
    routes: (o.routes || []).concat(haveLP && !o.noRelease ? [{ url: '/data/line-points/202612061900/', dir: LP_DIR }] : [], FP_FILE ? [{ url: 'substations-footprints.odbl.json', file: FP_FILE }] : []) }));
  // as he arrives: 350 m south of the place, 220 m up, looking north at it
  const arrive = (page, c, ms = 3000) => { page.pose({ lat: c.lat - 350 * M, lon: c.lon, agl: 220, hdg: 0, pitch: -0.42, frames: 2 }); page.eval((la, lo) => { PILOT.emit('arrive', { lat: la, lon: lo }); return true; }, c.lat, c.lon); return page.run(ms); };
  const inBox = (list, c) => { const dla = 5000 * M, dlo = 5000 * M / Math.cos(c.lat * Math.PI / 180); return list.every(x => Math.abs(x.lat - c.lat) <= dla + 1e-6 && Math.abs(x.lon - c.lon) <= dlo + 1e-6); };

  // What the release alone can vouch for depends on the grid module's index. As WP15B handed it over, a section whose
  // end the release moved onto a substation gets no marker (two seen sections in three). With N4's tower-points hunk
  // (PILOT.lines3d.endsOf) the moved end is a landing and busbars and bays are known, so the release alone gives the
  // same markers as the points release. Both are stated here; the tree says which applies.
  let X = null, CARD = null;
  // B1. as released: the reader is off
  {
    const page = real({ on: ALL_ON });
    const hunk = page.eval(() => typeof PILOT.lines3d.endsOf === 'function');
    X = hunk ? { hunk: true, name: 'with the tower-points hunk', alone: { 400: 45, 132: 88 }, alone400: { 400: 45 }, use400: { rows: 9, sections: 6, notSeen: 0, plant: 3, mismatch: 0 }, thorpe: { 400: 59, 275: 16, 66: 293 } }
             : { hunk: false, name: 'as WP15B handed over', alone: { 132: 59 }, alone400: {}, use400: { rows: 9, sections: 9, notSeen: 0, plant: 0, mismatch: 0 }, thorpe: { 400: 59, 66: 97 } };
    t.note('grid index ' + X.name);
    const pinned = stats(page).points.on, pin = stats(page).points.pin;
    X.pinned = pinned; X.pin = pin;
    t.note(pinned ? 'the points release is pinned at GridAtlas ' + pin : 'no commit is pinned: the points reader is off');
    gridLoaded(page, ['400', '275', '132', '66', 'subs']); arrive(page, ABHAM, 6000);
    if (!pinned) {
      t.ok('as released the points reader is off: no request for a points file, whatever is switched on', () => {
        assert.deepEqual(page.requests(/points\.json|line-points/).map(r => r.url), []);
        const s = stats(page); assert.deepEqual([s.points.on, s.points.release, s.points.pin, s.points['400'].state], [false, '202612061900', '', 'idle']);
        assert.ok(!/Line points/.test(credit(page)), credit(page));
      });
      t.ok(hunk ? 'Abham with the release alone and the hunk: 45 pylons at 400 kV and 88 at 132 kV'
                : 'Abham with the release alone: 59 pylons, all at 132 kV, none on the 400 kV line (its sections had an end moved)', () => {
        const got = towers(page); assert.deepEqual(byKind(got), X.alone); assert.ok(Object.values(stats(page).window.from).every(v => v === 'grid')); assert.ok(inBox(got, ABHAM));
      });
    } else if (!haveLP) t.skip('the points release is pinned but not on this machine (LINE_POINTS): the released page is not checked');
    else {
      t.ok('as released the points release is read from GridAtlas: one file for each voltage switched on, each asked once', () => {
        const r = page.requests(/line-points/);
        assert.deepEqual(r.map(x => path.basename(x.url) + ' ' + x.status).sort(), ['grid_132kv.points.json 200', 'grid_275kv.points.json 200', 'grid_400kv.points.json 200', 'grid_66kv.points.json 200']);
        assert.ok(r.every(x => x.url.startsWith('https://gridatlas.globalgrid2050.com/data/line-points/202612061900/')), JSON.stringify(r.map(x => x.url)));
      });
      t.ok('Abham as released: 45 pylons at 400 kV and 88 at 132 kV, from the points release, with its data credit', () => {
        const got = towers(page); assert.deepEqual(byKind(got), { 400: 45, 132: 88 }); assert.deepEqual(stats(page).window.from, { 400: 'points', 132: 'points' }); assert.ok(inBox(got, ABHAM));
        assert.equal(credit(page).split('Line points: Data © OpenStreetMap contributors (ODbL), via GridAtlas').length - 1, 1, credit(page));
      });
    }
    await t.done(page);
  }
  if (!haveLP) t.skip('the points release is not on this machine (LINE_POINTS): its checks are not run');
  else {
    const LPR = [{ url: '/lp/', dir: LP_DIR }];
    const decoded = k => { const out = new Set(); for (const r of JSON.parse(fs.readFileSync(path.join(LP_DIR, `grid_${k}kv.points.json`), 'utf8')).rows) { if (typeof r[1] !== 'number') continue; let lo = 0, la = 0; for (let i = 1; i < r.length; i += 2) { lo += r[i]; la += r[i + 1]; out.add(key(la / 1e7, lo / 1e7)); } } return out; };
    // B2. switched on: per voltage, only when low enough
    {
      const page = real({ lp: '/lp/', routes: LPR });
      gridLoaded(page, ['400', '275', 'subs']);
      page.pose({ lat: ABHAM.lat, lon: ABHAM.lon, agl: 13000, frames: 2 }); page.run(4000);
      t.ok('from 13 km up no points file is asked for: no marker can be drawn from there', () => {
        assert.deepEqual(page.requests(/points\.json/).map(r => r.url), []); assert.notEqual(stats(page).frame.why, '');
      });
      arrive(page, ABHAM, 4000);
      t.ok('low over Abham: the files of the two voltages switched on, once each, and no other', () => {
        assert.deepEqual(page.requests(/points\.json/).map(r => path.basename(r.url) + ' ' + r.status).sort(), ['grid_275kv.points.json 200', 'grid_400kv.points.json 200']);
      });
      const s = stats(page), got = towers(page);
      t.ok('Abham, 400 kV: 45 markers from the points release; each is a decoded point of the source', () => {
        assert.deepEqual(byKind(got), { 400: 45 }); assert.deepEqual(s.window.from, { 400: 'points' });
        const src = decoded('400'); assert.ok(got.every(x => src.has(x.lat.toFixed(5) + ',' + x.lon.toFixed(5))), 'a marker that is not a point of the file');
        return `${s.points['400'].rows} rows and ${s.points['400'].points} points decoded`;
      });
      t.ok('culled to the window: 9 of the 3,691 rows reach it, every marker inside the 10 km square', () => {
        assert.deepEqual(s.points['400'].use, X.use400);
        assert.deepEqual([s.points['400'].rows, s.points['400'].points, s.points['400'].unusable, s.points['400'].fits], [3691, 33264, 0, true]);
        assert.ok(inBox(got, ABHAM)); assert.equal(s.window.plan.dropped, 0);
      });
      t.ok('for the line card: every 400 kV section in the window that carries pylons is vouched for, also where the grid module alone could not', () => {
        const r = page.eval(() => { const A = PILOT.layer('grid')._api, L3 = PILOT.lines3d, b = PILOT.pylons.stats().window, o = { vouched: 0, gridAlone: 0, card: [] };
          const dla = 5000 / 111320, dlo = dla / Math.cos(b.lat * Math.PI / 180), Lk = A.lines('400');
          Lk.lines.forEach(L => { let hit = false; for (let i = L.s; i < L.s + L.n && !hit; i++) hit = Math.abs(Lk.ll[2 * i] - b.lat) <= dla && Math.abs(Lk.ll[2 * i + 1] - b.lon) <= dlo;
            if (!hit || !PILOT.pylons.marks('400', L.pl)) return; o.vouched++; if (L3.towerOK(L.pl)) o.gridAlone++; else if (o.card.length < 1) o.card.push(L3.cardNote(400, L.pl)); });
          return o; });
        assert.equal(r.vouched, X.use400.sections); if (!X.hunk) assert.equal(r.gridAlone, 0);
        CARD = r.card[0] || null;
        return `${r.vouched} sections, ${r.gridAlone} of them also by the grid module alone`;
      });
      if (CARD) t.ok('the line card of such a section says pylons stand at the line\'s mapped points', () => {
        assert.ok(/^Overhead line \(as tagged in OpenStreetMap\)\. Pylons stand at the line's mapped points\./.test(CARD), CARD);
      }, { unless: 'needs the line card hunk for pkg/WP15 (HUNKS/WP15B-with-pylons.diff)' });
      t.ok('132 kV switched on while low: its file is asked for then, and Abham has 45 and 88 markers', () => {
        page.grid({ 132: true }); gridLoaded(page, ['132']); page.run(3000);
        assert.deepEqual(page.requests(/points\.json/).map(r => path.basename(r.url)).sort(), ['grid_132kv.points.json', 'grid_275kv.points.json', 'grid_400kv.points.json']);
        assert.deepEqual(byKind(towers(page)), { 400: 45, 132: 88 });
        return JSON.stringify(stats(page).window.plan);
      });
      t.ok('they are drawn: tower strokes at 400 kV points on screen, and nothing is said beyond the one note', () => {
        page.keepPoints(); const pts = ink(page.frame()), on = towers(page).filter(x => x.kind === '400').map(x => page.project(x.lat, x.lon)).filter(p => p && p.inside);
        assert.ok(on.length >= 3 && on.filter(p => inkAt(pts, p)).length === on.length, `${on.filter(p => inkAt(pts, p)).length} of ${on.length} on-screen 400 kV points have ink`);
        assert.deepEqual(notes(page).filter(x => !/not surveyed/.test(x)), []);
        assert.equal(credit(page).split('Line points: Data © OpenStreetMap contributors (ODbL), via GridAtlas').length - 1, 1, credit(page));
        return `${on.length} on screen`;
      });
      await t.done(page);
    }
    // B3. not published: one request for each voltage switched on, then the grid module's own points, in silence
    {
      const page = real({ lp: '/nolp/', noRelease: true, on: { 400: true, 275: true, 132: true, 66: false, subs: true }, routes: [{ url: '/nolp/', text: '', status: 404 }] });
      gridLoaded(page, ['400', '275', '132', 'subs']); arrive(page, ABHAM, 5000); page.sleep(200000); page.run(2000);
      t.ok('files absent: asked once each, never again; the release\'s own markers stand; the page reports nothing wrong and adds no note', () => {
        assert.deepEqual(page.requests(/points\.json/).map(r => path.basename(r.url) + ' ' + r.status).sort(), ['grid_132kv.points.json 404', 'grid_275kv.points.json 404', 'grid_400kv.points.json 404']);
        const s = stats(page); assert.deepEqual(['400', '275', '132'].map(k => s.points[k].state), ['absent', 'absent', 'absent']);
        assert.deepEqual(byKind(towers(page)), X.alone); assert.ok(Object.values(s.window.from).every(v => v === 'grid'));
        assert.deepEqual(notes(page).filter(x => !/not surveyed/.test(x)), []); assert.ok(!/Line points/.test(credit(page)), credit(page));
      });
      await t.done(page);
    }
    // B4. a lost connection is asked again later, three times at most
    {
      const page = real({ lp: '/lost/', noRelease: true, on: { 400: true, 275: false, 132: false, 66: false, subs: true }, routes: [{ url: '/lost/', fail: true }] });
      gridLoaded(page, ['400', 'subs']); arrive(page, ABHAM, 3000);
      t.ok('connection lost: one request, then the grid module\'s own points while it waits', () => {
        assert.equal(page.requests(/points\.json/).length, 1); assert.equal(stats(page).points['400'].state, 'wait'); assert.deepEqual(byKind(towers(page)), X.alone400);
      });
      t.ok('asked again after a minute, and a third time after two more; then left alone', () => {
        page.sleep(61000); page.run(1500); assert.equal(page.requests(/points\.json/).length, 2);
        page.sleep(121000); page.run(1500); assert.equal(page.requests(/points\.json/).length, 3); assert.equal(stats(page).points['400'].state, 'absent');
        page.sleep(600000); page.run(1500); assert.equal(page.requests(/points\.json/).length, 3);
      });
      await t.done(page);
    }
    // B5. a file made for another line file, and a file of another form, are not used
    {
      const other = JSON.parse(fs.readFileSync(path.join(LP_DIR, 'grid_275kv.points.json'), 'utf8')), same = JSON.parse(fs.readFileSync(path.join(LP_DIR, 'grid_400kv.points.json'), 'utf8'));
      const page = real({ lp: '/odd/', noRelease: true, on: { 400: true, 275: true, 132: false, 66: false, subs: true },
        routes: [{ url: '/odd/grid_400kv.points.json', json: other }, { url: '/odd/grid_275kv.points.json', json: { ...same, schema: 'gridatlas.line-tags.v1' } }] });
      gridLoaded(page, ['400', '275', 'subs']); arrive(page, ABHAM, 4000);
      t.ok('a points file keyed to another line file is read but does not fit, and one of another schema is refused: no marker from either', () => {
        const s = stats(page); assert.deepEqual([s.points['400'].state, s.points['400'].fits, s.points['275'].state], ['ready', false, 'unfit']);
        assert.deepEqual(byKind(towers(page)), X.alone400); assert.ok(Object.values(s.window.from).every(v => v === 'grid'));
      });
      await t.done(page);
    }
    // B7. pinned, and GridAtlas's own host does not have the file: the copy pinned at that commit answers
    if (X.pinned) {
      const page = real({ noRelease: true, on: { 400: true, 275: false, 132: false, 66: false, subs: true }, routes: [
        { url: new RegExp('^https://raw\\.githubusercontent\\.com/Ventusltd/gridatlas/' + X.pin + '/data/line-points/202612061900/'), dir: LP_DIR },
        { url: '/data/line-points/', text: '', status: 404 }] });
      gridLoaded(page, ['400', 'subs']); arrive(page, ABHAM, 6000);
      t.ok('pinned, and GridAtlas\'s own host without the file: the copy at the pinned commit is read, and Abham has its 45 pylons at 400 kV', () => {
        const r = page.requests(/line-points/);
        assert.ok(r.some(x => x.url.startsWith('https://gridatlas.globalgrid2050.com/') && x.status === 404), 'the host was asked first');
        assert.equal(r.filter(x => x.url.includes('/' + X.pin + '/') && x.status === 200).length, 1, JSON.stringify(r.map(x => x.url + ' ' + x.status)));
        assert.deepEqual(byKind(towers(page)), { 400: 45 });
        return r.length + ' requests in all';
      });
      await t.done(page);
    }
    // B6. Thorpe Marsh, where the owner's third recording shows shapes at the compound
    if (!FP_FILE || !fs.existsSync(FP_FILE)) t.skip('the outline file is not on this machine (PYLONS_FP): Thorpe Marsh is not run');
    else {
      const rings = JSON.parse(fs.readFileSync(FP_FILE, 'utf8')).f.filter(r => { const c = subs[r[0]].geometry.coordinates; return Math.abs(c[1] - THORPE.lat) < 0.08 && Math.abs(c[0] - THORPE.lon) < 0.12; }).map(r => r[2]);
      const inRing = (la, lo, Q) => { let c = false; for (let i = 0, j = Q.length - 1; i < Q.length; j = i++) { const xi = Q[i][0], yi = Q[i][1], xj = Q[j][0], yj = Q[j][1]; if ((yi > la) !== (yj > la) && lo < (xj - xi) * (la - yi) / (yj - yi) + xi) c = !c; } return c; };
      const inside = list => list.filter(x => rings.some(Q => inRing(x.lat, x.lon, Q))).length;
      for (const [lp, want, from] of [['', X.thorpe, 'grid'], ['/lp/', { 400: 59, 275: 15, 66: 293 }, 'points']]) {
        const page = real({ lp, on: ALL_ON, routes: LPR, noRelease: !lp });
        gridLoaded(page, ['400', '275', '132', '66', 'subs']); arrive(page, THORPE, 3000);
        page.until(() => PILOT.pylons.stats().footprints.state === 'ready', { what: 'the outlines', frames: 900 }); page.run(3000);
        t.ok(`Thorpe Marsh from the ${from === 'grid' ? 'release alone' : 'points release'}: ${JSON.stringify(want)}, and no marker inside a mapped substation outline`, () => {
          const got = towers(page), s = stats(page);
          assert.deepEqual(byKind(got), want); assert.equal(inside(got), 0); assert.ok(Object.values(s.window.from).every(v => v === from), JSON.stringify(s.window.from));
          return `${got.length} markers of ${rings.length} outlines near; ${s.window.plan.fenced} points inside an outline left out`;
        });
        await t.done(page);
      }
    }
  }
}
await t.done();   // the last line carries the count read back (ci.sh: "N checks passed"; CVAA D2), not a constant
