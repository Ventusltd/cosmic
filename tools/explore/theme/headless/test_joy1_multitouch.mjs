// Several fingers at once (owner addendum 70: steer with the left thumb while the right holds the accelerator; lane JOY-1).
// The left thumb steers right half way while the right holds the accelerator: it turns at half the core's rate and keeps
// accelerating on the ramp (the turn does not eat its share); the accelerator let go while the left thumb still steers: a
// hover within the release limit that keeps turning; then the turn stops. Three fingers: the disc half forward, the rail up
// and the accelerator, each followed. Red on train/dv5b-pre d027a44 (FAST held with a steering thumb flies nothing), green
// with this package. Run: node tools/explore/theme/headless/test_joy1_multitouch.mjs   (PILOT_THEME=<theme> for another tree)
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const { suite, assert } = await import(pathToFileURL(path.join(HERE, 'check.mjs')).href);
const J = await import(pathToFileURL(path.join(HERE, 'joy1_common.mjs')).href);
const { THEME, POSE, DISC, CX, CY, FAST, FX, FY, FWD, BACK, RAIL, TOL, FRAME, dh, at, stopAfter, swept } = J;
const t = suite('JOY-1: two and three fingers at once');
const { page, ms, rec, hover, top, LIM, plain, boosted, TURN, ptr } = J.openJoy();
const speeds = {};

// ---------------------------------------------------------------- 3. several fingers at once
t.ok('left thumb steers right half way while the right holds the accelerator: it turns at half the rate and keeps accelerating', () => {
  hover();
  const a = ms();
  ptr('pointerdown', CX, CY, 1, '#joy .p-stick-disc'); ptr('pointermove', CX + 25, CY, 1, '#joy .p-stick-disc');
  ptr('pointerdown', FX, FY, 2, '#p-fast');
  page.run(3000);
  const r = rec(a), last = r.filter(x => x.t > a + 1500);
  const rate = swept(last) / ((last.at(-1).t - last[0].t) / 1000);
  for (let i = 1; i < r.length; i++) assert.ok(r[i].v >= r[i - 1].v - 1e-9, 'still rising steadily while turning');
  const S = page.eval(() => PILOT.stick.ACCEL_S), u = 3 / S, want = boosted * u * u * (3 - 2 * u);
  assert.ok(Math.abs(rate / TURN - 0.5) <= TOL, `turning ${rate.toFixed(2)} deg/s`);
  assert.ok(Math.abs(r.at(-1).v - want) <= 0.08 * want, `the turn does not eat the accelerator's share: ${r.at(-1).v.toFixed(1)} against ${want.toFixed(1)} m/s`);
  // the accelerator let go, the left thumb still steering: a hover that keeps turning
  const b = ms(); ptr('pointerup', FX, FY, 2, '#p-fast'); page.run(1800);
  const r2 = rec(b), ts = stopAfter(r2, b), tail = r2.filter(x => x.t > b + 1400);
  assert.ok(ts !== null && ts <= LIM.RELEASE_MAX_S + 2 * FRAME / 1000, `a hover ${ts} s after the right thumb let go`);
  assert.ok(Math.abs(swept(tail) / ((tail.at(-1).t - tail[0].t) / 1000) / TURN - 0.5) <= TOL, 'and the left thumb still turns it');
  const c = ms(); ptr('pointerup', CX + 25, CY, 1, '#joy .p-stick-disc'); page.run(400);
  assert.ok(Math.abs(swept(rec(c + 200))) < 0.2, 'the left thumb let go: the turn stops');
  return `${rate.toFixed(1)} deg/s and ${(r.at(-1).v * 3.6).toFixed(0)} km/h at 3 s; hover ${ts.toFixed(2)} s after`;
});
t.ok('three fingers: the disc half forward, the rail up and the accelerator, each followed', () => {
  hover();
  const z0 = page.eval(() => PILOT.cam.z);
  ptr('pointerdown', CX, CY - 25, 1, '#joy .p-stick-disc');
  ptr('pointerdown', RAIL[0] + 22, RAIL[1] + 60, 3, '#joy-rail'); ptr('pointermove', RAIL[0] + 22, RAIL[1] + 10, 3, '#joy-rail');
  page.run(1500);
  // the rail climbs, so the top speed for the height grows under the disc's half (the law's own cap at that height)
  const s1 = page.eval(() => [PILOT.cam.speed, PILOT.stick.axes(), PILOT.law.cap(PILOT.camLL().agl, false)]);
  ptr('pointerdown', FX, FY, 2, '#p-fast'); page.run(2500);
  const s2 = page.eval(() => [PILOT.cam.speed, PILOT.stick.axes(), PILOT.cam.z]);
  ptr('pointerup', FX, FY, 2, '#p-fast'); ptr('pointerup', RAIL[0] + 22, RAIL[1] + 10, 3, '#joy-rail'); ptr('pointerup', CX, CY - 25, 1, '#joy .p-stick-disc');
  page.run(1800);
  assert.ok(Math.abs(s1[0] / s1[2] - Math.pow(0.5, 1.5)) <= 0.03 && s1[1].lift > 0.5 && s1[1].thr === 0.5, 'disc and rail together (the law\'s share of a half push, 35 %, of the top speed at the height it has climbed to; 3 % while the top moves): ' + JSON.stringify(s1));
  assert.ok(s2[0] > s1[0] * 1.2 && s2[1].lift > 0.5 && s2[2] > z0 + 20, 'with the accelerator: faster, still climbing: ' + JSON.stringify(s2));
  assert.equal(page.eval(() => PILOT.cam.speed), 0, 'all let go: a hover');
});

await t.done(page);
