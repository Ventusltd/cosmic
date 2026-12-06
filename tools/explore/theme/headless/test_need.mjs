// Headless checks for pilot-need.js (B14): a module the page names in a pilot-lazy meta is fetched when first needed,
// and once loaded it draws exactly what it draws when it is on the page from the start.
//
// On A2's headless harness (the page's own scripts in node, a fixed clock, local data only). Two pages over the same
// made-up fixture (invented lines near Cambridge, not real data): LAZY is this tree as published (pilot-pylons.js named
// in the meta, no tag); EAGER is a copy of this tree whose page tags pilot-pylons.js as train 4 did.
// The lazy path needs the harness to run a script element added after load (B14's hunk for A2,
// /tmp/vk/build/B14/HUNKS/A2-headless-late-scripts.diff); without it those checks report xfail.
// Run: node tools/explore/theme/headless/test_need.mjs   (PILOT_HEADLESS: the harness folder; PILOT_THEME: the theme)
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
// the harness: PILOT_HEADLESS, beside this file, A2's; else, until A2 takes the late-script hunk, B14's patched copy of A2's
const hasH = d => d && fs.existsSync(path.join(d, 'pilot-headless.mjs')), lateH = d => hasH(d) && fs.readFileSync(path.join(d, 'pilot-headless.mjs'), 'utf8').includes('_lateScript');
const HDIR = process.env.PILOT_HEADLESS || [HERE, '/tmp/vk/build/A2/headless', '/tmp/vk/build/B14/headless'].find(lateH) || [HERE, '/tmp/vk/build/A2/headless'].find(hasH);
if (!hasH(HDIR)) { console.log('headless need: no harness (set PILOT_HEADLESS)'); process.exit(3); }
const { openPage, lineFeature: line, subFeature: sub, fixtures } = await import(pathToFileURL(path.join(HDIR, 'pilot-headless.mjs')).href);
const { suite, assert } = await import(pathToFileURL(path.join(HDIR, 'check.mjs')).href);
const THEME = process.env.PILOT_THEME || path.resolve(HERE, '..');
const t = suite('need (modules fetched when first needed)');
const STRICT = process.env.HEADLESS_STRICT === '1';
const html = fs.readFileSync(path.join(THEME, 'pilot.html'), 'utf8');
const META = /<meta name="pilot-lazy" content="pilot-pylons\.js below (\d+)">/.exec(html);
const late = fs.readFileSync(path.join(HDIR, 'pilot-headless.mjs'), 'utf8').includes('_lateScript');

function xfail(what, why) { console.log(`  xfail ${what} (${why})`); }
if (!fs.existsSync(path.join(THEME, 'pilot-need.js')) || !fs.existsSync(path.join(THEME, 'pilot-pylons.js')) || !META) {
  xfail('pylons fetched when first needed', 'not in this tree: pilot-need.js, pilot-pylons.js (pkg/N4) and its pilot-lazy meta');
  console.log('headless need: 0 checks passed, 1 xfail');
  process.exit(STRICT ? 1 : 0);
}
const BELOW = +META[1];

// ------------------------------------------------------------------------ the fixture (as N4's test_pylons.mjs)
const LA = 52.2053, LO = 0.1218, M = 1 / 111320, KX = Math.cos(LA * Math.PI / 180);
const east = m => LO + m * M / KX, north = m => LA + m * M;
const run = x => Array.from({ length: 6 }, (_, i) => [north(i * 300), east(x)]);
const SUB = [north(1800), east(0)];
const FX = fixtures({
  'grid_400kv.geojson': [line('Fixture 400 seen', 400, run(0).concat([SUB]), { power: 'line' })],
  'grid_275kv.geojson': [line('Fixture 275 cable', 275, run(-70), { power: 'cable' })],
  'grid_132kv.geojson': [line('Fixture 132 seen', 132, run(140), { power: 'line' })],
  'grid_66kv.geojson': [line('Fixture 66 seen', 66, run(-210), { power: 'line' })],
  'grid_substations.geojson': [sub('Fixture outdoor Sub', 400, SUB[0], SUB[1], { location: 'outdoor' })]
});
const ON = { 400: true, 275: true, 132: true, 66: true, subs: true };
const LOW = { lat: north(-500), lon: LO, agl: 500, hdg: 0, pitch: -0.38, hold: true, frames: 0 };

// the eager twin: this theme with pilot-pylons.js tagged, as train 4's page had it
const EAGER = fs.mkdtempSync(path.join(os.tmpdir(), 'need-eager-'));
for (const f of fs.readdirSync(THEME)) { const p = path.join(THEME, f); if (fs.statSync(p).isFile()) fs.copyFileSync(p, path.join(EAGER, f)); }
fs.writeFileSync(path.join(EAGER, 'pilot.html'), html.replace(META[0], '').replace('<script src="pilot-lines3d.js"></script>\n', '<script src="pilot-lines3d.js"></script>\n<script src="pilot-pylons.js"></script>\n'));
process.on('exit', () => fs.rmSync(EAGER, { recursive: true, force: true }));

function open(theme, at) {
  const page = openPage({ theme, reducedMotion: true, url: '#at=' + at, ga: FX, storage: { 'p-grid-on': ON } });
  page.until(() => window.PILOT && PILOT.debug().ready && !PILOT.debug().flight, { what: 'the page ready' });
  page.until(`(function () { var s = PILOT.layer('grid')._api.state; return ['400','275','132','66','subs'].every(function (k) { return s[k].state === 'ready'; }); })()`, { what: 'grid files' });
  page.keepPoints();
  return page;
}
const state = page => page.eval(() => { var l = PILOT.need ? PILOT.need.list().filter(function (x) { return x.name === 'pylons'; })[0] : null; return { st: l ? l.state : 'none', when: l ? l.when : '', has: !!PILOT.pylons, tags: document.querySelectorAll('script[src*="pilot-pylons.js"]').length }; });
function ink(shot) {
  const out = [];
  for (const c of shot.select({ layer: 'pylons', op: 'strokes' })) out.push([c.color, (c.pts || []).map(s => Array.from(s, v => Math.round(v * 10) / 10))]);
  return out;
}
const HIGH = `${LA.toFixed(5)},${LO.toFixed(5)},20000,0`;

t.ok('the page names pilot-pylons.js once, fetched below ' + BELOW + ' m (at or above 2,500 m, where the level of detail first shows towers)', () => {
  assert.ok(BELOW >= 2500, BELOW);
  assert.ok(!html.includes('<script src="pilot-pylons.js"></script>'), 'a script tag for pilot-pylons.js is still in pilot.html');
  return META[0];
});

// EAGER: what train 4's page draws
const eager = open(EAGER, HIGH), pages = [eager];
eager.pose(LOW); eager.eval(() => { PILOT.pylons.rebuild(); return true; });
eager.run(2500);
const eagerShot = eager.frame(), eagerTowers = eager.eval(() => PILOT.pylons.towers()), eagerInk = ink(eagerShot);
const eagerArr = (() => {   // an instant flight from high, its arrival heard by the module: the survey window's centre
  const p = open(EAGER, HIGH);
  p.eval(() => { PILOT.flyTo(52.2125, 0.1218, { agl: 300, instant: true, label: 'Fixture outdoor Sub' }); return true; });
  p.run(1500);
  const w = p.eval(() => PILOT.pylons.stats().window); return w ? [w.lat, w.lon, w.towers] : null;
})();

t.ok('eager twin: towers stand at the seen sections (the reference)', () => { assert.ok(eagerTowers.length >= 12, eagerTowers.length); return eagerTowers.length + ' towers'; });

if (!late) {
  xfail('lazy path: the module stays out high, comes in on the way down and draws the same', 'this harness does not run a script added after load: apply /tmp/vk/build/B14/HUNKS/A2-headless-late-scripts.diff');
  t.ok('without that, the harness tags the module itself and need() finds it on the page', () => {
    const p = open(THEME, HIGH), s = state(p);
    assert.equal(s.st, 'present'); assert.ok(s.has); return JSON.stringify(s);
  });
} else {
  const lazy = open(THEME, HIGH);
  lazy.run(3000);
  t.ok('three seconds at 20 km: pilot-pylons.js not fetched, PILOT.pylons absent, the module waits', () => {
    const s = state(lazy); assert.deepEqual([s.st, s.has, s.tags], ['waiting', false, 0]); return JSON.stringify(s);
  });
  t.ok('the first-paint layers draw at 20 km as in the eager twin', () => {
    const a = lazy.frame().byLayer ? Object.keys(lazy.frame().byLayer()).filter(k => k !== 'pylons').sort() : [];
    const e = open(EAGER, HIGH); e.run(3000);
    const b = e.frame().byLayer ? Object.keys(e.frame().byLayer()).filter(k => k !== 'pylons').sort() : [];
    assert.deepEqual(a, b); return a.join(' ');
  });
  lazy.pose({ ...LOW, agl: 4000 });
  lazy.run(500);
  t.ok(`below ${BELOW} m (4,000 m): fetched once and loaded within half a second; above 2,500 m it draws nothing yet`, () => {
    const s = state(lazy); assert.deepEqual([s.st, s.has, s.tags], ['loaded', true, 1]);
    assert.equal(ink(lazy.frame()).length, 0, 'pylons drew above 2,500 m');
    assert.equal(lazy.eval(() => PILOT.lines3d.markers()), true, 'the plain markers stood down above 2,500 m');
    return JSON.stringify(s);
  });
  lazy.pose(LOW); lazy.eval(() => { PILOT.pylons.rebuild(); return true; });
  lazy.run(2500);
  t.ok('at 500 m: the same towers as the eager twin, and the same ink, stroke for stroke', () => {
    assert.deepEqual(lazy.eval(() => PILOT.pylons.towers()), eagerTowers);
    assert.deepEqual(ink(lazy.frame()), eagerInk);
    return eagerTowers.length + ' towers, ' + eagerInk.length + ' strokes';
  });
  t.ok('need() again: no second fetch', () => {
    lazy.eval(() => { PILOT.need('pylons'); PILOT.need('pylons'); return true; }); lazy.run(200);
    assert.equal(state(lazy).tags, 1); return 'one script element';
  });
  t.ok('the offline pack is told the file: PILOT.need.urls() names pilot-pylons.js', () => {
    const u = lazy.eval(() => PILOT.need.urls()); assert.ok(u.some(x => /^pilot-pylons\.js/.test(x)), JSON.stringify(u)); return u.join(' ');
  });
  t.ok('an arrival heard before the module loaded reaches it (the survey window is centred on the place, as in the eager twin)', () => {
    const p = open(THEME, HIGH);
    p.eval(() => { PILOT.flyTo(52.2125, 0.1218, { agl: 300, instant: true, label: 'Fixture outdoor Sub' }); return true; });
    p.run(1500);
    const w = p.eval(() => PILOT.pylons && PILOT.pylons.stats().window);
    assert.ok(eagerArr && w, 'no window'); assert.deepEqual([w.lat, w.lon, w.towers], eagerArr);
    return JSON.stringify(eagerArr);
  });
  pages.push(lazy);
}
await t.done(...pages);
