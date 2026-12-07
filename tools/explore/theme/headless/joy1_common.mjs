// Shared by the JOY-1 headless tests (owner addendum 70; lane JOY-1, school/JOY-1-COMPARE.md): the page at the owner's
// pose, where the stick's parts sit at 390 x 844, and small helpers over the page's own frame clock. Not a test itself.
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const { openPage } = await import(pathToFileURL(path.join(HERE, 'pilot-headless.mjs')).href);
const { assert } = await import(pathToFileURL(path.join(HERE, 'check.mjs')).href);
export const THEME = process.env.PILOT_THEME || path.resolve(HERE, '..');
// the owner's screenshot pose (7 Dec 09:37): heading 242, 320 m, near the Drax to Eggborough line
export const POSE = { lat: 53.72, lon: -1.06, agl: 320, hdg: 242, pitch: -0.3 };
// pilot-stick.css at 390 x 844: the disc 120 px at left 10, bottom 12; the right column (forward, accelerator, brake) and the rail
export const DISC = [10, 712, 120, 120], CX = DISC[0] + 60, CY = DISC[1] + 60;
export const FAST = [292, 760, 44, 44], FX = FAST[0] + 22, FY = FAST[1] + 22;
export const FWD = [292, 712, 44, 44], BACK = [292, 808, 44, 44], RAIL = [342, 712, 44, 120];
export const TOL = 0.01;   // the stated tolerance: 1 % of the top speed (or of the turn rate)
export const FRAME = 1000 / 60;

export function openJoy() {
  const page = openPage({ theme: THEME, reducedMotion: false, storage: { 'p-stick-hint': '1' }, url: '?offline=1' });
  page.until(() => window.PILOT && PILOT.debug && PILOT.debug().ready && PILOT.stick, { what: 'the page ready', idle: 100 });
  page.rect('#joy .p-stick-disc', DISC).rect('#knob', [CX - 22, CY - 22, 44, 44]).rect('#p-fast', FAST).rect('#p-stick-fwd', FWD)
    .rect('#p-stick-back', BACK).rect('#joy-rail', RAIL).rect('#rail-knob', [RAIL[0] + 10, RAIL[1] + 54, 24, 12]);
  page.eval(() => { window.__rec = []; PILOT.onFrame(function () { var c = PILOT.camLL(); window.__rec.push({ t: performance.now(), v: PILOT.cam.speed, hdg: c.hdg, z: PILOT.cam.z, agl: c.agl,
    strip: document.getElementById('h-spd').textContent, boost: PILOT.boost ? PILOT.boost() : null }); }); return 1; });
  const ms = () => page.eval(() => performance.now());
  const rec = (from) => page.eval(f => window.__rec.filter(r => r.t >= f), from);
  const top = (boost) => page.eval((b, a) => PILOT.law.cap(a, b, false), !!boost, POSE.agl);
  function hover() {
    page.eval(() => { PILOT.stick.release(); if (PILOT.boost) PILOT.boost(false); return 1; });
    page.pose({ ...POSE, frames: 4 });
    page.run(400);
    const s = page.eval(() => ({ v: PILOT.cam.speed, agl: PILOT.camLL().agl, strip: document.getElementById('h-spd').textContent }));
    assert.ok(s.v === 0 && Math.abs(s.agl - POSE.agl) < 1 && s.strip === 'HOVER', 'a hover at the pose first: ' + JSON.stringify(s));
  }
  return {
    page, ms, rec, hover, top,
    LIM: page.eval(() => PILOT.feel.LIMITS),
    plain: top(false), boosted: top(true),
    TURN: page.eval(() => 0.9 * 180 / Math.PI),   // the core's turn rate at full deflection, degrees a second (pilot.js frame: cam.yaw += input.yaw * dt * 0.9)
    ptr: (type, x, y, id, on) => page.pointer(type, x, y, { on, id })
  };
}
export const dh = (a, b) => (b - a + 540) % 360 - 180;
export const at = (r, t0, s) => r.reduce((b, x) => Math.abs(x.t - (t0 + s * 1000)) < Math.abs(b.t - (t0 + s * 1000)) ? x : b, r[0]);
export function stopAfter(r, t0) { const hit = r.find(x => x.t >= t0 && x.v === 0 && x.strip === 'HOVER'); return hit ? (hit.t - t0) / 1000 : null; }
export function swept(r) { let s = 0; for (let i = 1; i < r.length; i++) s += dh(r[i - 1].hdg, r[i].hdg); return s; }
