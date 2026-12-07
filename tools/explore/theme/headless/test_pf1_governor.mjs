// PF1 gate: the phone budget's frame-time governor at 60, 20 and uneven frame rates (ENGINE-1 phone budget, orders/VR-1.md).
//
// The governor (pilot-budget.js) times the script work of each frame and steps quality down when the 90th percentile is
// over 28 ms for 2 s, and up when it is under 14 ms for 4 s; quality sets the canvas pixel ratio (q1 = 1.5 on a phone,
// q0 = 2, q2 = 1.25, q3 = 1) and the effects. Script work is not the whole frame: on a phone the raster of the canvas,
// compositing, the GPU and heat take time the script never sees. A phone that gives 20 frames a second while its script
// works 10 ms is busy elsewhere, and raising the pixel ratio from 1.5 to 2 there gives it 1.78 times the pixels to raster.
// Before PF1 the governor did exactly that, at 20 frames a second and at uneven rates alike, as at 60 (measured on
// pkg/ENGINE-1 6909ce4 and train/4c-pre: q1 -> q0, pixel ratio 2, after 4.05 s at 20 fps and 5.07 s uneven).
//
// Checks, on A2's harness at 390x844 @3x (the governor starts at q1, pixel ratio 1.5), with the page's script work
// pretended per frame (page.work) and the frame rate set by the test's own clock (20 fps: one frame every 50 ms;
// uneven: every other frame on average 50 ms late, from a fixed seed):
//   1. 60 fps, 40 ms of work: one step down after 2 s, the next 2 s later (q3, pixel ratio 1), as the governor's law says.
//   2. 20 fps, 40 ms of work: the same steps in page time (the law counts milliseconds, not frames).
//   3. 60 fps, 10 ms of work: one step up after 4 s (q0, pixel ratio 2): the phone has room, the picture gets sharper.
//   4. 20 fps, 10 ms of work: no step up in 10 s (fails before PF1).
//   5. Uneven frames, 10 ms of work: no step up in 10 s (fails before PF1).
//   6. 20 fps, 20 ms of work: no step either way (between the two thresholds).
// Run: node tools/explore/theme/headless/test_pf1_governor.mjs     (PILOT_THEME=<theme> for another tree)
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const { openPage } = await import(pathToFileURL(path.join(HERE, 'pilot-headless.mjs')).href);
const { suite, assert } = await import(pathToFileURL(path.join(HERE, 'check.mjs')).href);
const THEME = process.env.PILOT_THEME || path.resolve(HERE, '..');
const t = suite('PF1 governor at 60, 20 and uneven frame rates');

// one page per scenario, all grid layers off: the governor reads only the pretended work and the clock
function scenario(fps, work, seconds = 10) {
  const page = openPage({ theme: THEME, reducedMotion: true, dpr: 3, storage: { 'p-grid-on': { 400: false, 275: false, 132: false, 66: false, subs: false } } });
  page.until(() => window.PILOT && PILOT.debug().ready && PILOT.budget, { what: 'the page and its phone budget ready' });
  const start = page.eval(() => ({ q: PILOT.budget.stats().q, dpr: PILOT.dprCap || null }));
  page.work(work);
  let seed = 7; const rnd = () => (seed = (Math.imul(seed, 1103515245) + 12345) >>> 0) / 4294967296;
  const t0 = page.now, track = [[0, start.q, start.dpr]];
  while (page.now - t0 < seconds * 1000) {
    if (fps === 20) page.sleep(1000 / 20 - 1000 / 60);          // one frame every 50 ms
    else if (fps === 'uneven') page.sleep(rnd() < 0.5 ? 0 : 50);  // every other frame on average 50 ms late
    page.frames(1);
    const s = page.eval(() => [PILOT.budget.stats().q, PILOT.dprCap || null]);
    const last = track[track.length - 1];
    if (s[0] !== last[1]) track.push([Math.round(page.now - t0), s[0], s[1]]);
  }
  page.work(0);
  return { page, start, track };
}
const show = s => s.track.map(([ms, q, d]) => `${(ms / 1000).toFixed(2)} s q${q} dpr ${d}`).join(', ');
const pages = [];

const a = scenario(60, 40); pages.push(a.page);
t.ok('60 fps with 40 ms of work: a step down after about 2 s, the next 2 s later, to q3 at pixel ratio 1', () => {
  assert.equal(a.start.q, 1, `a phone starts at q1 (pixel ratio 1.5): ${JSON.stringify(a.start)}`);
  assert.ok(a.track.length >= 3, `expected two steps down: ${show(a)}`);
  assert.ok(a.track[1][1] === 2 && a.track[1][0] >= 1800 && a.track[1][0] <= 2600, `first step: ${show(a)}`);
  assert.ok(a.track[2][1] === 3 && a.track[2][0] - a.track[1][0] >= 1800 && a.track[2][0] - a.track[1][0] <= 2600, `second step: ${show(a)}`);
  assert.equal(a.track[a.track.length - 1][2], 1, `pixel ratio 1 at q3: ${show(a)}`);
  return show(a);
});

const b = scenario(20, 40); pages.push(b.page);
t.ok('20 fps with 40 ms of work: the same steps in page time', () => {
  assert.ok(b.track.length >= 3 && b.track[1][1] === 2 && b.track[2][1] === 3, `expected q2 then q3: ${show(b)}`);
  assert.ok(b.track[1][0] >= 1800 && b.track[1][0] <= 2700 && b.track[2][0] - b.track[1][0] >= 1800 && b.track[2][0] - b.track[1][0] <= 2700, `timing: ${show(b)}`);
  return show(b);
});

const c = scenario(60, 10); pages.push(c.page);
t.ok('60 fps with 10 ms of work: one step up after about 4 s (q0, pixel ratio 2): the phone has room', () => {
  assert.ok(c.track.length >= 2 && c.track[1][1] === 0 && c.track[1][2] === 2, `expected q0 at pixel ratio 2: ${show(c)}`);
  assert.ok(c.track[1][0] >= 3800 && c.track[1][0] <= 5000, `after about 4 s: ${show(c)}`);
  return show(c);
});

const d = scenario(20, 10); pages.push(d.page);
t.ok('20 fps with 10 ms of work: no step up in 10 s (the phone is busy where the script cannot see; a higher pixel ratio would add raster work)', () => {
  const up = d.track.filter(x => x[1] < d.start.q);
  assert.equal(up.length, 0, `quality rose at 20 frames a second: ${show(d)}`);
  return show(d);
});

const e = scenario('uneven', 10); pages.push(e.page);
t.ok('uneven frames (every other one on average 50 ms late) with 10 ms of work: no step up in 10 s', () => {
  const up = e.track.filter(x => x[1] < e.start.q);
  assert.equal(up.length, 0, `quality rose with uneven frames: ${show(e)}`);
  return show(e);
});

const f = scenario(20, 20); pages.push(f.page);
t.ok('20 fps with 20 ms of work: no step either way (between 14 and 28 ms)', () => {
  assert.equal(f.track.length, 1, `quality moved: ${show(f)}`);
  return show(f);
});

await t.done(...pages);
