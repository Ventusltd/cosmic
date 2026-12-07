// FAST becomes a plain accelerator (owner addendum 70, 7 Dec 09:37: "fast button does noting ... just a circular button
// with no [mark] and make it work like an [accelerator]"; lane JOY-1, school/JOY-1-COMPARE.md). At the owner's pose (320 m
// above ground, heading 242), normal motion, each frame on the page's own clock: held 3 s the speed rises steadily (no frame
// slower than the one before, no jolt past the ramp's own peak, past the stick's top speed at 3 s, never over the top speed
// with FAST held); let go, a hover within the release limit (flight test F01) that stays a hover, height held; a tap latches
// nothing; no visible text, the name "Accelerate (hold)"; the F key and Enter hold it; forward, brake and the rail still work.
// Red on train/dv5b-pre d027a44 (FAST held alone flies nothing), green with this package.
// Run: node tools/explore/theme/headless/test_joy1_accelerator.mjs   (PILOT_THEME=<theme> for another tree)
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const { suite, assert } = await import(pathToFileURL(path.join(HERE, 'check.mjs')).href);
const J = await import(pathToFileURL(path.join(HERE, 'joy1_common.mjs')).href);
const { THEME, POSE, DISC, CX, CY, FAST, FX, FY, FWD, BACK, RAIL, TOL, FRAME, dh, at, stopAfter, swept } = J;
const t = suite('JOY-1: the accelerator (held 3 s, let go, keys, a plain ring)');
const { page, ms, rec, hover, top, LIM, plain, boosted, TURN, ptr } = J.openJoy();
const speeds = {};

// ---------------------------------------------------------------- 1. the accelerator held 3 s, then let go
hover();
let t0 = ms();
ptr('pointerdown', FX, FY, 2, '#p-fast');
page.run(3000);
let held = rec(t0);
let t1 = ms();
ptr('pointerup', FX, FY, 2, '#p-fast');
page.run(2200);
let after = rec(t1);
t.ok('the accelerator held alone flies: forward along the heading, the speed already rising at 0.5 s', () => {
  const v05 = at(held, t0, 0.5).v;
  assert.ok(v05 > 0.5, `0.5 s into the hold: ${v05.toFixed(2)} m/s`);
  assert.ok(Math.abs(dh(held[0].hdg, held.at(-1).hdg)) < 0.01, 'along the heading: it does not turn');
  return `${v05.toFixed(1)} m/s at 0.5 s`;
});
t.ok('held 3 s the speed rises steadily: never a frame slower than the one before, faster each half second', () => {
  for (let i = 1; i < held.length; i++) assert.ok(held[i].v >= held[i - 1].v - 1e-9, `frame ${i}: ${held[i - 1].v} -> ${held[i].v}`);
  const steps = [0.5, 1, 1.5, 2, 2.5, 3].map(s => at(held, t0, s).v);
  for (let i = 1; i < steps.length; i++) assert.ok(steps[i] > steps[i - 1] + 0.5, 'half seconds: ' + steps.map(v => v.toFixed(1)).join(', '));
  speeds.accel = steps;
  return steps.map(v => (v * 3.6).toFixed(0)).join(', ') + ' km/h at 0.5 to 3 s';
});
t.ok('no jolt: the acceleration never passes the ramp\'s own peak (1.5 x top / ACCEL_S) by more than a quarter', () => {
  const S = page.eval(() => PILOT.stick.ACCEL_S), peak = 1.5 * boosted / S;
  let worst = 0;
  for (let i = 6; i < held.length; i++) worst = Math.max(worst, (held[i].v - held[i - 6].v) / ((held[i].t - held[i - 6].t) / 1000));
  assert.ok(worst <= 1.25 * peak, `${worst.toFixed(1)} m/s2 against the ramp's ${peak.toFixed(1)}`);
  return `${worst.toFixed(1)} m/s2 at most (ramp peak ${peak.toFixed(1)})`;
});
t.ok('at 3 s it is past the stick\'s own top speed for this height and under the top speed with FAST held', () => {
  const v3 = held.at(-1).v;
  assert.ok(v3 > plain && v3 <= boosted + 1e-6 && Math.max(...held.map(r => r.v)) <= boosted + 1e-6, `${v3} (plain ${plain}, with FAST ${boosted})`);
  assert.ok(held.at(-1).boost === true, 'the core\'s FAST is held while the accelerator is');
});
t.ok('let go: a hover within the release limit (flight test F01), and it stays a hover, height held', () => {
  const ts = stopAfter(after, t1);
  assert.ok(ts !== null && ts <= LIM.RELEASE_MAX_S + 2 * FRAME / 1000, `stopped after ${ts} s from ${after[0].v.toFixed(1)} m/s (limit ${LIM.RELEASE_MAX_S} s)`);
  const still = after.filter(r => r.t > t1 + ts * 1000);
  assert.ok(still.length > 20 && still.every(r => r.v === 0 && r.strip === 'HOVER'), 'stays stopped');
  const z = [...held, ...after].map(r => r.z);
  assert.ok(Math.max(...z) - Math.min(...z) < 0.5, 'height held');
  assert.ok(after.at(-1).boost === false, 'FAST let go');
  speeds.accelStop = ts;
  return `${ts.toFixed(2)} s from ${(after[0].v * 3.6).toFixed(0)} km/h`;
});
t.ok('the let-go is smooth: a short coast, then no slam (peak deceleration within the half-cosine\'s)', () => {
  const v0 = after[0].v, T = page.eval(v => PILOT.feel.COAST_S + PILOT.feel.settleSeconds(v), v0);
  const v02 = at(after, t1, 0.08).v;
  assert.ok(v02 >= 0.9 * v0, `a coast first: ${v0} -> ${v02}`);
  let worst = 0;
  for (let i = 6; i < after.length; i++) worst = Math.max(worst, (after[i - 6].v - after[i].v) / ((after[i].t - after[i - 6].t) / 1000));
  assert.ok(worst <= 1.15 * v0 * Math.PI / (2 * (T - 0.1)), `peak deceleration ${worst.toFixed(1)} m/s2`);
});

// ---------------------------------------------------------------- 4. the button, the keys, the rest of the right thumb
t.ok('the accelerator is a plain ring: no visible text, no label attribute, its name is "Accelerate (hold)"', () => {
  const b = page.eval(() => { const e = document.getElementById('p-fast'); return { text: e.textContent, label: e.getAttribute('data-label'), name: e.getAttribute('aria-label'), keys: e.getAttribute('aria-keyshortcuts'), title: e.getAttribute('title'), inBl: !!e.closest('#p-bl') }; });
  assert.deepEqual(b, { text: '', label: null, name: 'Accelerate (hold)', keys: 'F', title: null, inBl: true });
  const css = fs.readFileSync(path.join(THEME, 'pilot-stick.css'), 'utf8');
  assert.ok(!/#p-fast::after\s*\{\s*content:\s*attr/.test(css) && /#p-fast::before, #p-bl #p-fast::after \{ content: none; \}/.test(css), 'no CSS text on it either');
});
t.ok('the F key holds the accelerator (rising), let go is a hover; Enter on the focused button does the same', () => {
  hover();
  page.keyDown('f'); page.run(2000);
  const v = page.eval(() => [PILOT.cam.speed, PILOT.boost(), document.getElementById('p-fast').getAttribute('aria-pressed')]);
  const a = ms(); page.keyUp('f'); page.run(1800);
  const ts = stopAfter(rec(a), a);
  assert.ok(v[0] > 0.3 * plain && v[1] === true && v[2] === 'true', 'F held: ' + JSON.stringify(v));
  assert.ok(ts !== null && ts <= LIM.RELEASE_MAX_S + 2 * FRAME / 1000, `F let go: a hover after ${ts} s`);
  hover();
  page.eval(() => { document.getElementById('p-fast').focus(); return 1; });
  page.keyDown('Enter'); page.run(2000);
  const e = page.eval(() => PILOT.cam.speed);
  const b = ms(); page.keyUp('Enter'); page.run(1800);
  assert.ok(e > 0.3 * plain, 'Enter held: ' + e);
  assert.ok(stopAfter(rec(b), b) <= LIM.RELEASE_MAX_S + 2 * FRAME / 1000, 'Enter let go: a hover');
  page.eval(() => { document.getElementById('p-fast').blur(); return 1; });
});
t.ok('a tap on the accelerator latches nothing: a hover again within the release limit', () => {
  hover();
  const a = ms(); page.click('#p-fast'); page.run(1600);
  const s = page.eval(() => [PILOT.cam.speed, PILOT.boost(), PILOT.fast(), PILOT.stick.accel().on]);
  assert.deepEqual(s, [0, false, 0, false]);
  assert.ok(stopAfter(rec(a), a) !== null);
});
t.ok('forward, brake and the climb rail keep working', () => {
  hover();
  ptr('pointerdown', FWD[0] + 22, FWD[1] + 22, 4, '#p-stick-fwd'); page.run(1500);
  const f = page.eval(() => PILOT.cam.speed);
  ptr('pointerup', FWD[0] + 22, FWD[1] + 22, 4, '#p-stick-fwd');
  ptr('pointerdown', BACK[0] + 22, BACK[1] + 22, 5, '#p-stick-back'); page.run(1500);
  const b = page.eval(() => [PILOT.cam.speed, PILOT.stick.axes().thr]);
  ptr('pointerup', BACK[0] + 22, BACK[1] + 22, 5, '#p-stick-back');
  const z0 = page.eval(() => PILOT.cam.z);
  ptr('pointerdown', RAIL[0] + 22, RAIL[1] + 60, 3, '#joy-rail'); ptr('pointermove', RAIL[0] + 22, RAIL[1] + 10, 3, '#joy-rail'); page.run(1000);
  const z1 = page.eval(() => PILOT.cam.z);
  ptr('pointerup', RAIL[0] + 22, RAIL[1] + 10, 3, '#joy-rail'); page.run(300);
  assert.ok(Math.abs(f - plain) < 1e-6, 'forward held: the top speed for this height, ' + f);
  assert.ok(b[0] === 0 && b[1] === -1, 'brake held: a stop, ' + JSON.stringify(b));
  assert.ok(z1 > z0 + 20, `the rail climbs: ${z0} -> ${z1}`);
});

t.note(`at ${POSE.agl} m (top ${plain} m/s, with FAST ${boosted} m/s): accelerator at 0.5 to 3 s = ` + speeds.accel.map(v => (v * 3.6).toFixed(0)).join('/') + ` km/h; a hover ${speeds.accelStop.toFixed(2)} s after let go`);
await t.done(page);
