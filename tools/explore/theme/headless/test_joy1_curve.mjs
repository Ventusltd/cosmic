// Grid Explorer's joystick in Drone View (owner addendum 70: "the joystick is horrible ... the grid explorer joystick code is
// a lot better"; lane JOY-1, school/JOY-1-COMPARE.md). At the owner's pose, normal motion: pushed forward p of the travel the
// stick value is p (Grid Explorer's -joy.y: linear, no dead zone, no soft square) and the speed is the core's law of it,
// unchanged (p ^ 1.5 of the top speed for this height, which keeps the owner rule H23); turned p the turn is p of the
// core's turn rate (Grid Explorer: joy.x x rate); each within 1 % (the stated tolerance); the reading is Grid Explorer's joyAt verbatim (from the disc's centre, full 10 px
// inside the ring, a circle); the thumb lands where it touches; pulled back is the brake; it lets go on pointercancel, on a
// lost capture, on a lost window and on a hidden page (the accelerator too).
// Red on train/dv5b-pre d027a44 (a dead zone and a soft square: 10 % flies nothing, 50 % is 11 %; a floating origin), green
// with this package. Run: node tools/explore/theme/headless/test_joy1_curve.mjs   (PILOT_THEME=<theme> for another tree)
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const { suite, assert } = await import(pathToFileURL(path.join(HERE, 'check.mjs')).href);
const J = await import(pathToFileURL(path.join(HERE, 'joy1_common.mjs')).href);
const { THEME, POSE, DISC, CX, CY, FAST, FX, FY, FWD, BACK, RAIL, TOL, FRAME, dh, at, stopAfter, swept } = J;
const t = suite("JOY-1: the disc's curve is Grid Explorer's, and it lets go");
const { page, ms, rec, hover, top, LIM, plain, boosted, TURN, ptr } = J.openJoy();
const speeds = {};

// ---------------------------------------------------------------- the disc's curve is Grid Explorer's
// Grid Explorer's joyAt (walk-fps.js:318-320 at globalgrid2050@59b04279), as a reference
function geJoyAt(x, y) { const r = { left: DISC[0], top: DISC[1], width: DISC[2] }, h = r.width / 2; let jx = (x - r.left - h) / (h - 10), jy = (y - r.top - h) / (h - 10);
  const d = Math.hypot(jx, jy); if (d > 1) { jx /= d; jy /= d; } return { x: jx, y: jy }; }
for (const p of [0.1, 0.25, 0.5, 0.75, 1]) {
  t.ok(`forward ${p * 100} %: the stick value is ${p} (Grid Explorer's -joy.y: linear, no dead zone), and the speed is the core's law of it, within 1 %`, () => {
    hover();
    ptr('pointerdown', CX, CY, 1, '#joy .p-stick-disc'); ptr('pointermove', CX, CY - p * 50, 1, '#joy .p-stick-disc');
    page.run(1500);
    const s = page.eval(a => [PILOT.cam.speed, PILOT.stick.axes().thr, PILOT.stick.sent().thr, PILOT.law.target(a, PILOT.stick.sent().thr, 0, false), PILOT.law.frac(1, 0)], POSE.agl);
    ptr('pointerup', CX, CY - p * 50, 1, '#joy .p-stick-disc'); page.run(1500);
    assert.ok(Math.abs(s[1] - p) <= TOL && Math.abs(s[2] - p) <= TOL, `the stick value ${s[1]} (sent ${s[2]}) for ${p} of the travel`);
    assert.ok(Math.abs(s[0] - s[3]) <= TOL * plain && Math.abs(s[0] / plain - Math.pow(p, 1.5)) <= TOL, `${s[0].toFixed(3)} m/s = ${(100 * s[0] / plain).toFixed(2)} % of ${plain} m/s (the law: ${(100 * Math.pow(p, 1.5)).toFixed(1)} %)`);
    speeds['fwd' + p] = s[0];
    return `${s[0].toFixed(1)} m/s (${(s[0] * 3.6).toFixed(0)} km/h)`;
  });
}
for (const p of [0.25, 0.5, 1]) {
  t.ok(`turn ${p * 100} %: ${p * 100} % of the core's turn rate (Grid Explorer: joy.x x rate), within 1 %, on the spot`, () => {
    hover();
    ptr('pointerdown', CX, CY, 1, '#joy .p-stick-disc'); ptr('pointermove', CX + p * 50, CY, 1, '#joy .p-stick-disc');
    page.run(800); const a = ms(); page.run(1000);
    const r = rec(a);
    ptr('pointerup', CX + p * 50, CY, 1, '#joy .p-stick-disc'); page.run(600);
    const rate = swept(r) / ((r.at(-1).t - r[0].t) / 1000);
    assert.ok(Math.abs(rate / TURN - p) <= TOL, `${rate.toFixed(3)} deg/s = ${(100 * rate / TURN).toFixed(2)} % of ${TURN.toFixed(2)}`);
    assert.ok(r.every(x => x.v === 0 && x.strip === 'HOVER'), 'a turn on the spot stays a hover');
    speeds['turn' + p] = rate;
    return `${rate.toFixed(1)} deg/s`;
  });
}
t.ok('the reading is Grid Explorer\'s joyAt, verbatim: from the disc\'s centre, full 10 px inside the ring, a circle', () => {
  hover();
  for (const [x, y] of [[CX, CY - 25], [CX + 13, CY], [CX - 40, CY + 30], [CX + 70, CY - 70], [CX + 3, CY - 49], [DISC[0] + 2, DISC[1] + 2]]) {
    ptr('pointerdown', x, y, 1, '#joy .p-stick-disc');
    const got = page.eval(() => PILOT.stick.reading ? PILOT.stick.reading() : null), want = geJoyAt(x, y);
    ptr('pointerup', x, y, 1, '#joy .p-stick-disc');
    assert.ok(got && Math.abs(got.x - want.x) < 1e-12 && Math.abs(got.y - want.y) < 1e-12, `at ${x},${y}: ${JSON.stringify(got)} against ${JSON.stringify(want)}`);
  }
});
t.ok('the thumb lands where it touches: a touch half way up reads half forward at once, the knob under it', () => {
  hover();
  ptr('pointerdown', CX, CY - 25, 1, '#joy .p-stick-disc');
  const a = page.eval(() => [PILOT.stick.axes(), document.getElementById('knob').style.transform]);
  ptr('pointerup', CX, CY - 25, 1, '#joy .p-stick-disc');
  assert.ok(Math.abs(a[0].thr - 0.5) < 1e-9 && a[0].yaw === 0, 'no floating origin: ' + JSON.stringify(a[0]));
  assert.equal(a[1], 'translate(0px,-19px)', 'the knob: half of its 38 px travel (its rim on the ring at full)');
});
t.ok('pulled back is the brake, never a reverse (the core flies forward only)', () => {
  hover();
  ptr('pointerdown', CX, CY - 50, 1, '#joy .p-stick-disc'); page.run(1500);
  const v1 = page.eval(() => PILOT.cam.speed);   // full forward: the law's whole top speed
  ptr('pointermove', CX, CY + 25, 1, '#joy .p-stick-disc'); page.run(1200);
  const v2 = page.eval(() => [PILOT.cam.speed, PILOT.stick.axes().thr]);
  ptr('pointerup', CX, CY + 25, 1, '#joy .p-stick-disc'); page.run(300);
  assert.ok(v1 > 0.99 * plain && v2[0] === 0 && v2[1] < 0, `${v1} then ${JSON.stringify(v2)}`);
});
for (const how of ['pointercancel', 'lostpointercapture']) {
  t.ok(`the stick lets go on ${how} (a system gesture, a call): a hover within the release limit, the knob home`, () => {
    hover();
    ptr('pointerdown', CX, CY - 50, 1, '#joy .p-stick-disc'); page.run(1500);
    const a = ms();
    ptr(how, CX, CY - 50, 1, '#joy .p-stick-disc');
    const s = page.eval(() => [PILOT.stick.axes(), PILOT.stick.reading(), document.getElementById('knob').style.transform]);
    page.run(2000);
    const ts = stopAfter(rec(a), a);
    assert.ok(s[0].thr === 0 && s[0].yaw === 0 && s[1].x === 0 && s[1].y === 0 && s[2] === '', JSON.stringify(s));
    assert.ok(ts !== null && ts <= LIM.RELEASE_MAX_S + 2 * FRAME / 1000, `stopped after ${ts} s`);
  });
}
t.ok('a lost window lets the stick go, and a hidden page lets the accelerator go too (it does not fly on unseen)', () => {
  hover();
  ptr('pointerdown', CX, CY - 50, 1, '#joy .p-stick-disc'); page.run(1000);
  page.eval(() => { window.dispatchEvent(new Event('blur')); return 1; });
  assert.deepEqual(page.eval(() => PILOT.stick.axes()), { yaw: 0, thr: 0, lift: 0 });
  ptr('pointerup', CX, CY - 50, 1, '#joy .p-stick-disc'); page.run(1800);
  assert.equal(page.eval(() => PILOT.cam.speed), 0);
  ptr('pointerdown', FX, FY, 2, '#p-fast'); page.run(1500);
  page.eval(() => { window.__headless.setHidden(true); return 1; });
  const s = page.eval(() => [PILOT.boost(), PILOT.stick.accel().on, PILOT.stick.axes().thr]);
  page.sleep(5000); page.eval(() => { window.__headless.setHidden(false); return 1; });
  const a = ms(); page.run(2000);
  const ts = stopAfter(rec(a), a);
  ptr('pointerup', FX, FY, 2, '#p-fast'); page.run(100);
  assert.deepEqual(s, [false, false, 0], 'hidden: FAST, the accelerator and the throttle let go');
  assert.ok(ts !== null && ts <= LIM.RELEASE_MAX_S + 2 * FRAME / 1000, `back on screen: a hover after ${ts} s, not more speed`);
});

t.note(`at ${POSE.agl} m (top ${plain} m/s): disc forward 10/25/50/75/100 % = ` + [0.1, 0.25, 0.5, 0.75, 1].map(p => (speeds['fwd' + p] * 3.6).toFixed(0)).join('/') + ' km/h; turn 25/50/100 % = ' + [0.25, 0.5, 1].map(p => speeds['turn' + p].toFixed(1)).join('/') + ' deg/s');
await t.done(page);
