// The level of detail and its speed unit (coordinator 23:52Z, from an outside review: "lodOf takes speed in metres per
// second, not kilometres per hour; check every caller"). No browser, no harness: reads pilot.js and pilot-pylons.js.
//   node tools/explore/theme/headless/test_lod_units.mjs        Apache-2.0.
// What holds today (train 4c): the core's lodOf(agl, spd) is called once, with cam.speed, which is metres per second (the
// strip shows it times 3.6 as km/h). Its speed steps are 300 and 900 m/s (1,080 and 3,240 km/h: FAST and jumps), so a
// helicopter's 58 m/s never coarsens the picture. pilot-pylons.js has its own lodOf(shape, pixel height): no speed at all.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import assert from 'node:assert/strict';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const THEME = process.env.PILOT_THEME ? path.resolve(process.env.PILOT_THEME) : path.resolve(HERE, '..');
const src = f => fs.readFileSync(path.join(THEME, f), 'utf8');
let n = 0;
const ok = (what, fn) => { try { const r = fn(); n++; console.log(`  ok  ${what}${r != null ? ': ' + r : ''}`); } catch (e) { console.log(`  FAIL ${what}`); throw e; } };

const core = src('pilot.js');
const def = /function lodOf\(agl, spd\) \{([^\n]*)\}/.exec(core);
ok('the core defines lodOf(agl, spd)', () => assert.ok(def, 'no lodOf(agl, spd) in pilot.js'));
const lodOf = new Function('agl', 'spd', def[1]);
const calls = [...core.matchAll(/\blodOf\(([^()]*)\)/g)].map(m => m[1]).filter(a => a !== 'agl, spd');
ok('every caller in the core passes cam.speed as the speed', () => {
  assert.ok(calls.length >= 1, 'no caller'); calls.forEach(a => assert.match(a, /,\s*cam\.speed\s*$/, a)); return calls.join(' | ');
});
ok('cam.speed is metres per second: the strip shows it times 3.6 as km/h', () => assert.match(core, /cam\.speed \* 3\.6\) \+ ' km\/h'/));
ok('a helicopter (58 m/s, 210 km/h) and a fast car (40 m/s) keep the finest level low down', () => {
  assert.equal(lodOf(300, 58), 0); assert.equal(lodOf(300, 40), 0); return 'lod 0 at 300 m';
});
ok('the speed steps are 300 and 900 m/s, not km/h: 1,079 km/h (299.7 m/s) stays at 0, 1,100 km/h steps to 1, 3,300 km/h to 2', () => {
  assert.equal(lodOf(300, 1079 / 3.6), 0); assert.equal(lodOf(300, 1100 / 3.6), 1); assert.equal(lodOf(300, 3300 / 3.6), 2);
});
ok('read as km/h by mistake, 400 km/h would have coarsened the picture: it does not', () => assert.equal(lodOf(300, 400 / 3.6), 0));
const pyl = (() => { try { return src('pilot-pylons.js'); } catch (e) { return ''; } })();
if (pyl) ok('pilot-pylons.js has its own lodOf(shape, pixel height), with no speed in it', () => {
  const m = /function lodOf\((\w+), (\w+)\) \{([^\n]*)\}/.exec(pyl); assert.ok(m, 'no lodOf in pilot-pylons.js');
  assert.deepEqual([m[1], m[2]], ['sh', 'hpx']); assert.doesNotMatch(m[3], /speed|spd/); return 'lodOf(sh, hpx)';
});
console.log(`headless lod units: ${n} checks passed`);
