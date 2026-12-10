// No-browser test of the Drone View speed law (lane N1; owner addenda 19 and 20). Run: node tools/explore/theme/test_pilot_law.mjs
// It runs the law block of pilot.js exactly as shipped (the text between LAW:BEGIN and LAW:END) and the stick's own curve
// from pilot-stick.js, against the numbers in the owner's recordings of the live build (cosmic 1b975ca, 6 December 2026):
//   A 17:48  233 m: 504 km/h within seconds of a push; FAST steps F1, F2, F3 and the aircraft climbs by itself to 51,107 m
//            at 74,587 km/h; stick released, 31,601 km/h held; about ten seconds to stop from 26,636 km/h; a small push at
//            27,815 m gives 13,378 km/h.
//   B 17:51  a touch at 294 m gives 228 then 470 km/h, held after release.
//   C 17:56  "Can't stop": 321 m, 18 to 504 km/h in 5 s, released at 48.5 s, 504 km/h still at 57 s.
//   E 18:08  the path that works, kept: 233 m to 654,680 m on the rail with the speed at 0; Fly here ends in a hover; a
//            full turn on the spot.
// OLD below is the live build's arithmetic (pilot.js at 1b975ca, lines 901 to 920): the test first shows that it gives the
// recorded numbers, then that the law does not.
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import assert from 'node:assert/strict';

const here = path.dirname(fileURLToPath(import.meta.url));
const core = readFileSync(path.join(here, 'pilot.js'), 'utf8');
const stickSrc = readFileSync(path.join(here, 'pilot-stick.js'), 'utf8');
const block = core.split('/*LAW:BEGIN*/')[1].split('/*LAW:END*/')[0];
assert.ok(block && core.split('/*LAW:BEGIN*/').length === 2, 'one law block in pilot.js');
const LAW = new Function(block + '\nreturn LAW;')();
assert.equal(LAW.manualKmh(), 1000, 'fresh flight defaults to 1000 km/h');
assert.ok(Math.abs(LAW.cap(153,false)*3.6-1000)<1e-8);
LAW.setManualKmh(null); // inherited scenarios explicitly exercise original AUTO law
// the stick's dead zone and soft square, as shipped
const DEAD = +/var DEAD = ([0-9.]+)/.exec(stickSrc)[1];
const curve = new Function('DEAD', /function curve\(v\) \{[\s\S]*?\n {2}\}/.exec(stickSrc)[0] + '\nreturn curve;')(DEAD);
const push = d => curve(d);                       // d: thumb travel as a share of the disc radius, 0..1

let n = 0;
const ok = (name, fn) => { try { fn(); } catch (e) { e.message = name + ': ' + e.message; throw e; } n++; };
const kmh = v => v * 3.6, clamp = (v, a, b) => v < a ? a : v > b ? b : v;
const near = (a, b, tol, msg) => assert.ok(Math.abs(a - b) <= tol, `${msg}: ${a} vs ${b} (tol ${tol})`);

// ---------------------------------------------------------------- the live build (1b975ca), for the recorded numbers
const FASTV = [140, 400, 1000, 2500];
function oldFrame(s, i, dt) {
  let vmax = FASTV[s.fast]; if (s.agl > 5000) vmax = Math.max(vmax, s.agl * 0.5);
  if (i.thr) { s.speed = clamp(s.speed + i.thr * dt * Math.max(30, vmax * 0.25), 0, vmax); s.cruise = s.speed; }
  else { const df = s.cruise - s.speed; let dv = df * Math.min(1, dt * (s.fast || s.speed > 150 ? 1.1 : 1.5)); const amax = 600 * dt;
    if (Math.abs(dv) < 80 * dt) dv = clamp(df, -80 * dt, 80 * dt); s.speed += clamp(dv, -amax * 1.5, amax); }
  s.x += s.speed * dt; s.agl += (i.lift || 0) * dt * (80 + Math.max(0, s.agl) * 0.6);
  if (s.speed > 160) { const floor = s.speed * 2.5; if (s.agl < floor) s.agl += (floor - s.agl) * Math.min(1, dt * 0.8); }
  s.agl = Math.max(15, s.agl);
}
function oldRun(s, seconds, input, each) {
  const dt = 1 / 60;
  for (let k = 0; k < Math.round(seconds * 60); k++) { const i = input(k * dt, s); oldFrame(s, i, dt); if (each) each((k + 1) * dt, s); }
  return s;
}
const oldState = (agl, o) => Object.assign({ speed: 0, cruise: 0, fast: 0, agl, x: 0 }, o);

// ---------------------------------------------------------------- the law, stepped as frame() steps it
// The FAST floor of the core (1b975ca line 918) is kept in the loop as it stands today, so "never climbs by itself"
// is tested against the core as it is, whoever removes that line later.
function run(s, seconds, input, each, fps) {
  const dt = 1 / (fps || 60);
  for (let k = 0; k < Math.round(seconds * (fps || 60)); k++) {
    const i = Object.assign({ thr: 0, yaw: 0, boost: false, reduced: false, steer: false, lift: 0 }, input ? input(k * dt, s) : null, { agl: s.agl, dt });
    if (!LAW.step(s, i)) {   // a module's cruise: the core's old easing
      const df = s.cruise - s.speed; let dv = df * Math.min(1, dt * (s.speed > 150 ? 1.1 : 1.5)); const amax = 600 * dt;
      if (Math.abs(dv) < 80 * dt) dv = clamp(df, -80 * dt, 80 * dt); s.speed += clamp(dv, -amax * 1.5, amax);
    }
    s.x += s.speed * dt; s.agl += i.lift * dt * (80 + Math.max(0, s.agl) * 0.6);
    if (s.speed > 160) { const floor = s.speed * 2.5; if (s.agl < floor) { s.agl += (floor - s.agl) * Math.min(1, dt * 0.8); s.lifted = true; } }
    s.agl = Math.max(15, s.agl);
    if (each) each((k + 1) * dt, s);
  }
  return s;
}
const state = (agl, o) => Object.assign({ speed: 0, cruise: 0, agl, x: 0, lifted: false }, o);
function stopTime(s, fps) {   // seconds from now, nothing held, to a speed of exactly 0
  let t = null; run(s, 4, null, (tt, q) => { if (t === null && q.speed === 0) t = tt; }, fps); return t;
}

// ================================================================ 1. the recordings, on the live build's arithmetic
ok('A, live build: 504 km/h four seconds after a push at 233 m, and it stays after the release', () => {
  const s = oldRun(oldState(233), 4.1, () => ({ thr: 1 }));
  near(kmh(s.speed), 504, 0.5, 'top speed at 233 m');
  oldRun(s, 10, () => ({ thr: 0 }));
  near(kmh(s.speed), 504, 0.5, 'ten seconds after letting go');
});
ok('A, live build: FAST and a held stick climb by themselves past 51 km and 74,587 km/h', () => {
  // The loop: top speed = half the height per second (line 902), height floor = 2.5 s of travel (line 918). With the
  // stick at 0.8, as the knob sits in the frames, speed and height grow together by 1.63 times every 2.44 s, height
  // twice the speed: the recording reads 6,985 m at 12,531 km/h, 11,333 m at 20,338, 18,447 m at 33,105 (frames 2.44 s apart).
  const s = oldState(233, { fast: 3, cruise: 2500 }), at = {};
  oldRun(s, 45, () => ({ thr: 0.8 }), (t, q) => { for (const h of [6985, 18447, 51107]) if (!at[h] && q.agl >= h) at[h] = { t, v: q.speed }; });
  assert.ok(at[51107] && at[51107].t < 45, 'reaches 51,107 m by itself');
  near(kmh(at[6985].v), 12531, 1300, 'speed passing 6,985 m'); near(kmh(at[18447].v), 33105, 3400, 'speed passing 18,447 m');
  near(at[18447].t - at[6985].t, 4.88, 0.6, 'seconds from 6,985 m to 18,447 m (two frames of the recording)');
  near(18447 / at[18447].v, 2.0, 0.1, 'height over speed while it grows (recorded 2.0)');
  assert.ok(kmh(at[51107].v) > 74587, `speed passing 51,107 m: ${kmh(at[51107].v).toFixed(0)} km/h`);
  // once the stick is eased the speed is held and the height settles on the floor: recorded 51,107 m at 20,719 m/s = 2.47
  const top = oldState(42677, { fast: 3, speed: 20719, cruise: 20719 }); oldRun(top, 5, () => ({ thr: 0 }));
  near(top.agl / top.speed, 2.47, 0.06, 'height over speed at the top');
});
ok('A, live build: ten seconds to stop from 26,636 km/h; a one second push at 27,815 m gives over 12,000 km/h', () => {
  const s = oldState(27815, { speed: 26636 / 3.6, cruise: 60, fast: 0 }); let t = null;
  oldRun(s, 20, () => ({ thr: 0 }), (tt, q) => { if (t === null && q.speed < 61) t = tt; });
  assert.ok(t > 8 && t < 12, `stop takes ${t} s`);
  const p = oldRun(oldState(27815), 1, () => ({ thr: 1 }));
  assert.ok(kmh(p.speed) > 12000 && kmh(p.speed) < 13378, `${kmh(p.speed).toFixed(0)} km/h after one second`);
});
ok('B and C, live build: a touch at 294 m is 228 then 470 km/h; 504 km/h at 321 m is held for good', () => {
  const s = oldState(294); oldRun(s, 1.81, () => ({ thr: 1 })); near(kmh(s.speed), 228, 2, 'after 1.8 s');
  oldRun(s, 1.92, () => ({ thr: 1 })); near(kmh(s.speed), 470, 2, 'after 3.7 s');
  const c = oldRun(oldState(321), 5, () => ({ thr: 1 })); oldRun(c, 8.5, () => ({ thr: 0 }));
  near(kmh(c.speed), 504, 0.5, "C: 8.5 s after letting go (the owner's 48.5 s to 57 s)");
});

// ================================================================ 2. the law: top speed by height
ok('top speed: a quarter of the height per second, 10 m/s near the ground, 250 m/s at most in the window', () => {
  const want = [[15, 10, 10], [40, 10, 20], [92, 23, 46], [178, 44.5, 89], [233, 58.25, 116.5], [294, 73.5, 147], [321, 80.25, 160],
                [500, 125, 190], [1000, 250, 380], [2000, 250, 500], [5000, 250, 500], [27815, 1390.75, 2781.5], [654680, 32734, 65468]];
  for (const [h, plain, fast] of want) { near(LAW.cap(h, false), plain, 1e-6, `plain at ${h} m`); near(LAW.cap(h, true), fast, 1e-6, `FAST at ${h} m`); }
  let last = [0, 0];
  for (let h = 0; h < 1.2e6; h = h < 100 ? h + 1 : h * 1.01) {
    const p = LAW.cap(h, false), f = LAW.cap(h, true);
    assert.ok(p >= last[0] && f >= last[1] && f >= p && f <= 2 * p + 1e-9, `rises with height, FAST between one and two times, at ${h} m`);
    last = [p, f];
  }
  assert.equal(LAW.cap(NaN, false), 10); assert.equal(LAW.cap(-50, true), 10);   // unknown or absurd height: the slowest, never a crash
});
ok('the window: 10 km never takes under 40 s, or 20 s with FAST held, at any survey height', () => {
  for (let h = 15; h <= 5000; h += 5) {
    assert.ok(LAW.WINDOW_M / LAW.cap(h, false) >= 40 - 1e-9, `plain at ${h} m`);
    assert.ok(LAW.WINDOW_M / LAW.cap(h, true) >= 20 - 1e-9, `FAST at ${h} m`);
  }
  // a brisk transit in tens of seconds exists: FAST from 300 m, or the plain stick from 1,000 m
  assert.ok(LAW.WINDOW_M / LAW.cap(300, true) < 70 && LAW.WINDOW_M / LAW.cap(1000, false) <= 40);
});
ok('never a blink: the ground between the aircraft and the crosshair takes seconds to cross at every height', () => {
  const PITCH = 0.32;   // the core's resting view (pilot.js: cam.pitch -0.32)
  for (let h = 15; h < 1.2e6; h *= 1.05) {
    const ahead = h / Math.tan(PITCH);
    assert.ok(ahead / LAW.cap(h, false) >= 4.5, `plain at ${h.toFixed(0)} m: ${(ahead / LAW.cap(h, false)).toFixed(1)} s`);
    assert.ok(ahead / LAW.cap(h, true) >= 4.5, `FAST at ${h.toFixed(0)} m: ${(ahead / LAW.cap(h, true)).toFixed(1)} s`);
  }
});

// ================================================================ 3. the stick is the velocity
ok('speed follows the thumb: it rises with the travel, and a held thumb gives one steady speed', () => {
  let last = -1;
  for (let d = 0; d <= 1.0001; d += 0.01) { const f = LAW.frac(push(d), 0); assert.ok(f >= last && f >= 0 && f <= 1, `at ${d}`); last = f; }
  assert.equal(LAW.frac(push(DEAD - 0.01), 0), 0); assert.equal(LAW.frac(push(1), 0), 1);
  near(LAW.frac(push(DEAD + 0.2 * (1 - DEAD)), 0), 0.03, 0.005, 'a fifth of the travel');
  near(LAW.frac(push(DEAD + 0.5 * (1 - DEAD)), 0), 0.196, 0.005, 'half the travel');
  const s = state(294), thr = push(0.6);
  run(s, 2, () => ({ thr })); const v2 = s.speed; run(s, 2, () => ({ thr }));
  assert.equal(s.speed, v2); near(s.speed, LAW.cap(294) * LAW.frac(thr, 0), 1e-9, 'B: a touch at 294 m is one speed, not 228 then 470 km/h');
});
ok('inching: near the ground a wide band of the stick is walking pace or slower', () => {
  for (const h of [15, 40]) {
    let band = 0;
    for (let d = 0; d <= 1; d += 0.005) { const v = LAW.target(h, push(d), 0, false); if (v > 0 && v <= 1.5) band += 0.005; }
    assert.ok(band >= 0.3, `${(band * 100).toFixed(0)} percent of the disc radius is 1.5 m/s or slower at ${h} m`);
  }
  // walking pace (1.4 m/s) is on the stick at every height the window uses, in its lower half
  for (const h of [15, 40, 92, 178, 233, 321]) {
    let d = 0; while (LAW.target(h, push(d), 0, false) < 1.4) d += 0.001;
    assert.ok(d > DEAD + 0.05 && d < 0.6, `walking pace at ${h} m sits at ${(d * 100).toFixed(0)} percent of the radius`);
  }
});
ok('A: a push at 233 m is 210 km/h at the very most, reached in under a second, and no faster however long it is held', () => {
  const s = state(233); let t95 = null;
  run(s, 10, () => ({ thr: 1 }), (t, q) => { if (t95 === null && q.speed >= 0.95 * 58.25) t95 = t; assert.ok(q.speed <= 58.25 + 1e-9); });
  near(kmh(s.speed), 209.7, 0.1, 'full stick at 233 m'); assert.ok(t95 < 1, `95 percent after ${t95} s`);
  assert.ok(!s.lifted && s.agl === 233, 'height untouched');
});
ok('A: a small push at 27,815 m is not 13,378 km/h', () => {
  for (const d of [0.25, 0.3, 0.4, 0.5]) {
    const s = run(state(27815), 3, () => ({ thr: push(d) }));
    assert.ok(kmh(s.speed) < 700, `${(d * 100)} percent of the radius gives ${kmh(s.speed).toFixed(0)} km/h`);
  }
  near(kmh(run(state(27815), 3, () => ({ thr: push(0.3) })).speed), 83, 3, 'a light push');
});

// ================================================================ 4. release means hover, within about a second, at any height
ok('C: at 321 m, full stick is 289 km/h; let go and it is a hover in under a second, and it stays', () => {
  const s = run(state(321), 5, () => ({ thr: 1 })); near(kmh(s.speed), 288.9, 0.1, 'full stick at 321 m');
  const x0 = s.x, t = stopTime(s);
  assert.ok(t !== null && t <= 0.8, `stop takes ${t} s`); assert.ok(s.x - x0 < 30, `${(s.x - x0).toFixed(1)} m travelled while stopping`);
  const x1 = s.x; run(s, 10, () => ({ yaw: 1 }));   // two turns on the spot, as he made at 52 to 57 s
  assert.equal(s.speed, 0); assert.equal(s.x, x1); assert.equal(s.agl, 321);
});
ok('a stop takes under a second from the top speed at every height, FAST held or not, at 60 and at 20 frames a second', () => {
  for (let h = 15; h < 1.2e6; h *= 1.3) for (const b of [false, true]) for (const fps of [60, 20]) {
    const t = stopTime(state(h, { speed: LAW.cap(h, b) }), fps);
    assert.ok(t !== null && t <= 1.0, `${h.toFixed(0)} m, FAST ${b}, ${fps} fps: ${t} s`);
  }
});
ok('A: the speeds he could not stop from now stop in under a second (and the stick can no longer reach them)', () => {
  near(stopTime(state(27815, { speed: 26636 / 3.6 })), 0.72, 0.06, 'from 26,636 km/h at 27,815 m (recorded: about ten seconds)');
  near(stopTime(state(31081, { speed: 31601 / 3.6 })), 0.72, 0.06, 'from 31,601 km/h at 31,081 m (recorded: held)');
  near(stopTime(state(321, { speed: 140 })), 0.6, 0.1, 'from 504 km/h at 321 m (recorded: held)');
});
ok('a flight cut short by a touch: its speed does not outlive it, and nothing climbs', () => {
  // the long-leg arc at 40,534 km/h and 7,309 m, touched (addendum 10: "leaves you hovering where you are").
  // Live build: 14.4 s and 70.6 km further on, lifted to 22,167 m by the FAST floor.
  const s = state(7309, { speed: 40534 / 3.6 }); let t = null;
  run(s, 3, null, (tt, q) => { if (t === null && q.speed === 0) t = tt; });
  assert.ok(t !== null && t <= 1.0, `stopped after ${t} s`); assert.ok(s.x < 600, `${s.x.toFixed(0)} m further on`);
  assert.ok(!s.lifted && s.agl === 7309, 'the height did not move');
  // the same touch with the thumb already forward: straight to the law's speed for that thumb, never above the FAST speed
  const f = state(7309, { speed: 40534 / 3.6 }); run(f, 2, () => ({ thr: 1 }), (tt, q) => assert.ok(q.speed <= LAW.cap(7309, true) + 1e-9));
  near(f.speed, LAW.cap(7309, false), 1e-9, 'full stick after the touch'); assert.ok(!f.lifted);
});
ok('pulling back is the brake and never flies backwards', () => {
  const s = run(state(233), 2, () => ({ thr: 1 })); run(s, 1, () => ({ thr: -1 }), (t, q) => assert.ok(q.speed >= 0));
  assert.equal(s.speed, 0); assert.equal(LAW.frac(-1, 0), 0);
});

// ================================================================ 5. FAST is hold to boost: no latch, no climb
ok('A: FAST held with the stick at 233 m is 419 km/h at most; let FAST go and it is the plain law; nothing climbs', () => {
  const s = state(233);
  run(s, 30, () => ({ thr: 1, boost: true }), (t, q) => assert.ok(q.speed <= 116.5 + 1e-9 && q.agl === 233));
  near(kmh(s.speed), 419.4, 0.1, 'FAST held, full stick');
  run(s, 1, () => ({ thr: 1 })); near(kmh(s.speed), 209.7, 0.1, 'one second after FAST is let go');
  run(s, 1); assert.equal(s.speed, 0); assert.ok(!s.lifted);
});
ok('FAST alone does nothing: no stick, no speed, at any height', () => {
  for (const h of [15, 233, 5000, 51107, 654680]) { const s = run(state(h), 5, () => ({ boost: true })); assert.equal(s.speed, 0); assert.equal(s.x, 0); assert.equal(s.agl, h); }
});
ok('no speed the stick or FAST can reach wakes the FAST floor of the core: the aircraft never climbs by itself', () => {
  for (let h = 15; h < 1.2e6; h *= 1.07) for (const b of [false, true]) {
    const v = LAW.cap(h, b);
    assert.ok(v <= 160 || v * 2.5 <= h, `${h.toFixed(0)} m, FAST ${b}: ${v.toFixed(0)} m/s would lift to ${(v * 2.5).toFixed(0)} m`);
    const s = run(state(h), 6, () => ({ thr: 1, boost: b }));
    assert.ok(!s.lifted && s.agl === h, `held for six seconds at ${h.toFixed(0)} m`);
  }
  // the recording's own inputs: 40 seconds of stick with FAST from 233 m. Live build: 51 km and 74,587 km/h.
  const s = run(state(233), 40, () => ({ thr: 0.8, boost: true }));
  assert.equal(s.agl, 233); assert.ok(kmh(s.speed) < 420);
});

// ================================================================ 6. the path that works (recording E) is kept
ok('E: the rail alone, from a hover at 233 m to the whole country and back, speed 0 throughout', () => {
  const s = state(233); let top = 0;
  run(s, 15, () => ({ lift: 1 }), (t, q) => { assert.equal(q.speed, 0); assert.equal(q.x, 0); top = q.agl; });
  assert.ok(top > 654680, `the rail reaches ${top.toFixed(0)} m in fifteen seconds`);
  run(s, 15, () => ({ lift: -1 }), (t, q) => { assert.equal(q.speed, 0); assert.equal(q.x, 0); });
  assert.ok(s.agl < 300);
});
ok('E: a flight ends in a hover and stays in it; a turn on the spot stays on the spot', () => {
  const s = state(178, { speed: 0, cruise: 0 });   // as flyStep leaves it on arrival
  run(s, 20, t => ({ yaw: t < 10 ? 1 : -1 }), (t, q) => { assert.equal(q.speed, 0); assert.equal(q.x, 0); assert.equal(q.agl, 178); });
  // a thumb pushed to the side with a wobble: the disc is round, so at 95 percent sideways the most it can also be forward is 31 percent
  for (let up = 0; up <= 0.31; up += 0.01) assert.equal(LAW.frac(push(up), push(0.95)), 0, `sideways with ${up} forward`);
  assert.ok(LAW.frac(push(0.7), push(0.7)) > 0.15, 'a diagonal still flies and turns');
});

// ================================================================ 7. modules, reduced motion, numerics
ok("a module's cruise is left to the core; the stick takes it over; a steer is never stopped by the law", () => {
  const s = state(233, { speed: 60, cruise: 60 });
  assert.equal(LAW.step(s, { thr: 0, yaw: 0, agl: 233, boost: false, steer: false, dt: 1 / 60 }), false); assert.equal(s.speed, 60);
  assert.equal(LAW.step(s, { thr: 0.5, yaw: 0, agl: 233, boost: false, steer: false, dt: 1 / 60 }), true); assert.equal(s.cruise, 0);
  const f = state(233, { speed: 30, cruise: 0 });
  assert.equal(LAW.step(f, { thr: 0, yaw: 0, agl: 233, boost: false, steer: true, dt: 1 / 60 }), false); assert.equal(f.speed, 30);
});
ok('reduced motion: six tenths of the plain law, FAST adds nothing', () => {
  for (const h of [15, 233, 1000, 27815]) { near(LAW.cap(h, false, true), 0.6 * LAW.cap(h, false), 1e-9, `at ${h}`); assert.equal(LAW.cap(h, true, true), LAW.cap(h, false, true)); }
});
ok('the step never overshoots and always lands, whatever the frame time', () => {
  for (const dt of [1 / 240, 1 / 120, 1 / 60, 1 / 30, 0.05, 0.4, 2]) for (const [v, target] of [[0, 58], [58, 0], [7399, 0], [0, 32734], [100, 20], [20, 100]]) {
    let x = v, steps = 0;
    while (x !== target && steps < 100000) { const y = LAW.slew(x, target, 58, dt); assert.ok((target - y) * (target - x) >= 0 && Math.abs(target - y) < Math.abs(target - x), `dt ${dt}: ${x} -> ${y}`); x = y; steps++; }
    assert.equal(x, target, `dt ${dt}: lands on ${target}`);
  }
  assert.equal(LAW.slew(5, 0, 58, 0), 5); assert.equal(LAW.slew(5, 0, 58, NaN), 5);
});
ok('the core is wired to the law: no throttle that holds its speed, no FAST cycle, no cruise started by a level', () => {
  const code = core.replace(/\/\*[\s\S]*?\*\/|\/\/.*$/gm, '');
  assert.ok(/LAW\.step\(flyS, flyI\)\) \{ cam\.speed = flyS\.speed; cruise = flyS\.cruise; \}/.test(code), 'frame() takes the speed from LAW.step');
  assert.ok(!/cruise = cam\.speed/.test(code), 'the stick no longer sets a cruise');
  assert.ok(!/setFast\(\(fast \+ 1\) % 4\)/.test(code) && !/cruise = FASTV\[l\]/.test(code), 'FAST no longer cycles levels or starts a cruise');
  assert.ok(/PILOT\.key\('f', 'fast \(hold\)'.*hold: true/.test(code) && /PILOT\.boost = /.test(code), 'F and the button hold');
  assert.ok(!/=>|\blet\b|\bconst\b|`/.test(block.replace(/\/\/.*$/gm, '')), 'the law block is ES5 like the rest of the core');
});

if (process.argv.includes('--table')) {
  console.log('height m | plain km/h | FAST km/h | window s (plain, FAST) | 20 % stick km/h | 50 % stick km/h');
  for (const h of [15, 40, 92, 178, 233, 294, 321, 500, 1000, 2000, 5000, 27815, 51107, 654680]) {
    const p = LAW.cap(h, false), f = LAW.cap(h, true), d = t => LAW.target(h, push(DEAD + t * (1 - DEAD)), 0, false);
    console.log([h, kmh(p).toFixed(0), kmh(f).toFixed(0), (LAW.WINDOW_M / p).toFixed(0) + ', ' + (LAW.WINDOW_M / f).toFixed(0), kmh(d(0.2)).toFixed(1), kmh(d(0.5)).toFixed(1)].join(' | '));
  }
}
console.log(`pilot speed law: ${n} checks passed`);

// Owner 10 December: selectable 1000–20000 km/h manual mode, no throttle on selection.
{
  assert.equal(LAW.manualKmh(), null);
  const original = LAW.cap(153, false);
  assert.equal(LAW.setManualKmh(1000), 1000);
  near(kmh(LAW.cap(153, false)), 1000, 1e-9, 'manual at low altitude');
  near(kmh(LAW.cap(50000, true)), 1000, 1e-9, 'manual ceiling even with FAST');
  near(kmh(LAW.cap(153, true, true)), 1000, 1e-9, 'explicit speed independent of reduced visuals');
  assert.equal(LAW.setManualKmh(22000), 20000);
  near(kmh(LAW.cap(153,true)),20000,1e-9,'upper ceiling at low altitude');
  assert.equal(LAW.setManualKmh(-20), 1000);
  assert.equal(LAW.setManualKmh(NaN), 1000);
  assert.equal(LAW.setManualKmh(20000), 20000);
  let q = state(153);
  LAW.step(q, {thr:0,yaw:0,agl:153,boost:false,reduced:false,steer:false,dt:1/60});
  assert.equal(q.speed, 0);
  for(let k=0;k<180;k++) LAW.step(q,{thr:1,yaw:0,agl:153,boost:false,reduced:false,steer:false,dt:1/60});
  near(kmh(q.speed),20000,1e-9,'full stick reaches selected airspeed');
  for(let k=0;k<60;k++) LAW.step(q,{thr:0,yaw:0,agl:153,boost:false,reduced:false,steer:false,dt:1/60});
  assert.equal(q.speed,0,'release returns to hover');
  assert.equal(LAW.setManualKmh(null),null);
  assert.equal(LAW.cap(153,false),original);
  console.log('Manual airspeed: ceiling, reduced motion, full stick, hover and AUTO restore PASS');
}
