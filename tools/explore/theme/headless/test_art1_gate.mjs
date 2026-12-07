// ART-1 release gate for the pylon art (owner addendum 50): fails when the lattice or the raised conductors are missing.
//
// The owner's September simulator (energy-transition-simulator 202609282123, mod/pylons-real.js) drew full lattice
// towers with conductors strung at crossarm height. Drone View lost that twice without a test noticing (018159d9 took
// the towers out; N4's first cut drew 0 to 1 full lattice tower per view at 294 m). This file counts structures from the
// draw calls on A2's harness, on the real pinned GridAtlas release and the line-points release, at the benchmark's
// places and heights (art1_bench.py; the pictures are its browser half):
//   1. Pylons stand at 233 to 2,400 m above the ground, 35 degrees down, at Thorpe Marsh, Abham, a 132 kV trunk and a
//      275 kV line (N4's first cut drew none above 2,500 m; live ac0be44 draws none at all).
//   2. Full lattice towers (the simulator's lattice(), legs, bracing, crossarms, insulators) at every height to 1,500 m.
//   3. Raised conductors: conductors start at the tower top (the earth wire's attachment, projected by the page's own
//      camera), never at a tower's foot. Flat lines on the ground fail this.
//   4. Thinning is said in words whenever it happens (the credit line).
//   5. The accuracy rules hold in every frame: pylons stand only at mapped points (towers() against the release).
// Run: node tools/explore/theme/headless/test_art1_gate.mjs     (PILOT_THEME=<theme> for another tree)
// Data: the GridAtlas clone (gaData()), the points release read from it with git (gridatlas@e8a8017), the outline file
// from the globalgrid2050 clone (9a12d0e2). Without them the file skips (a skip fails under HEADLESS_NOSKIP=1).
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const { openPage, gaData, GA_REL } = await import(pathToFileURL(path.join(HERE, 'pilot-headless.mjs')).href);
const { suite, assert } = await import(pathToFileURL(path.join(HERE, 'check.mjs')).href);
const THEME = process.env.PILOT_THEME || path.resolve(HERE, '..');
const t = suite('ART-1 gate (lattice towers and raised conductors at the benchmark places)');

const GA = gaData();
const GA_CLONE = process.env.GA_REPO || '/home/claude/gridatlas', SIM = process.env.SIM_REPO || '/home/claude/src/globalgrid2050';
const LP_PIN = 'e8a8017981609e0ef990207596a90a1194ad032a', SIM_PIN = '9a12d0e24526a90dc1c75ac7d372c95e58d0c8ad';
function extract() {   // the two pinned files, read from the clones with git (never fetched)
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'art1-gate-'));
  try {
    for (const k of ['400', '275', '132', '66', '220'])
      fs.writeFileSync(path.join(dir, `grid_${k}kv.points.json`), execFileSync('git', ['-C', GA_CLONE, 'show', `${LP_PIN}:data/line-points/202612061900/grid_${k}kv.points.json`], { maxBuffer: 1 << 26 }));
    fs.writeFileSync(path.join(dir, 'fp.json'), execFileSync('git', ['-C', SIM, 'show', `${SIM_PIN}:energy-transition-simulator/202609282123/mod/substations-footprints.odbl.json`], { maxBuffer: 1 << 26 }));
    return dir;
  } catch (e) { return null; }
}
if (!fs.existsSync(path.join(THEME, 'pilot-pylons.js'))) {   // no pylon art at all (live ac0be44): red, never a skip
  t.ok('pilot-pylons.js is in this tree (the lattice towers and their conductors)', () => assert.fail(`no pilot-pylons.js in ${THEME}`));
}
const LP = GA ? (process.env.LINE_POINTS || extract()) : null;
if (!GA || !LP) { t.skip(!GA ? 'no GridAtlas clone (gaData())' : 'could not read the pinned points or outline file from the clones'); await t.done(); process.exit(0); }
const FP = process.env.PYLONS_FP || path.join(LP, 'fp.json');
const GA_ROOT = path.resolve(GA).slice(0, -GA_REL.replace(/\/$/, '').length);

// the benchmark's places (art1_bench.py PLACES) and what each must show at least, by height (35 degrees down).
// Measured on pkg/ART-1 (lattice towers per view): Thorpe 14, Abham 15, 132 kV 13, 275 kV 6 at 294 m; the floor is
// half of that or less, so a camera nudge does not trip it, and N4's first cut (0 or 1) and live (none) fail.
const PLACES = { thorpe: [53.5755438, -1.0894264, 240], abham: [50.4716794, -3.7303549, 20], l132: [50.4735924, -3.6448701, 46], l275: [53.5832693, -1.2828074, 212] };
const FLOOR = { 233: { towers: 15, lattice: 3 }, 294: { towers: 15, lattice: 3 }, 500: { towers: 15, lattice: 3 }, 800: { towers: 15, lattice: 2 }, 1500: { towers: 15, lattice: 1 }, 2400: { towers: 15, lattice: 0, framed: 2 } };
// Above 2,500 m (level of detail 2) the grid strokes its 450 m copy, so pylons are off and the credit line says so (rule 7).
const STEEL = new Set(['156,219,255', '0,0,0']);

const page = openPage({ theme: THEME, reducedMotion: true, mirror: GA_ROOT, storage: { 'p-grid-on': { 400: true, 275: true, 132: true, 66: true, subs: true } },
  routes: [{ url: '/data/line-points/202612061900/', dir: LP }, { url: 'substations-footprints.odbl.json', file: FP }] });
page.until(() => window.PILOT && PILOT.debug().ready && !PILOT.debug().flight, { what: 'the page ready' });
page.eval(() => { window.__v = null; PILOT.addLayer({ id: 'art1-gate-probe', order: 99, draw: function (g, v) { window.__v = v; } }); return 1; });
page.allow(/^PILOT layer art1-gate-probe/, 'the gate\'s own probe layer');
page.keepPoints();   // the recording keeps each path's points (conductor starts are read from them)

// the release's mapped points, to check every drawn pylon stands on one (rule 5)
const mapped = new Set(), key = (la, lo) => Math.fround(la).toFixed(5) + ',' + Math.fround(lo).toFixed(5);
for (const k of ['400', '275', '132', '66', '220']) for (const r of JSON.parse(fs.readFileSync(path.join(LP, `grid_${k}kv.points.json`), 'utf8')).rows) {
  if (typeof r[1] !== 'number') continue; let lo = 0, la = 0; for (let i = 1; i < r.length; i += 2) { lo += r[i]; la += r[i + 1]; mapped.add(key(la / 1e7, lo / 1e7)); mapped.add(key(Math.fround(la / 1e7), Math.fround(lo / 1e7))); }
}
for (const k of ['400', '275', '132', '66']) for (const f of JSON.parse(fs.readFileSync(path.join(GA, `grid_${k}kv.geojson`), 'utf8')).features || []) {   // the grid module's own points
  const g = f.geometry; if (!g) continue; for (const c of g.type === 'LineString' ? [g.coordinates] : g.type === 'MultiLineString' ? g.coordinates : []) for (const [lo, la] of c) mapped.add(key(la, lo));
}

const results = [];
for (const [place, [la, lo, hdg]] of Object.entries(PLACES)) {
  for (const agl of Object.keys(FLOOR).map(Number)) {
    page.eval((a) => { PILOT.flyTo(a[0], a[1], { alt: a[2], dist: a[2] / Math.tan(35 * Math.PI / 180), hdg: a[3], instant: true, source: 'test', beacon: false }); return 1; }, [la, lo, agl, hdg]);
    try { page.until(() => PILOT.pylons && PILOT.pylons.stats().frame && PILOT.pylons.stats().frame.towers > 0, { what: 'pylons', timeout: 20000 }); } catch (e) { /* counted as none below */ }
    page.run(1200);
    const shot = page.frames(1).shot();
    const geo = page.eval(() => {
      if (!PILOT.pylons) return null;
      const v = window.__v, s = PILOT.pylons.stats().frame, tops = [], feet = [], off = [];
      for (const t of PILOT.pylons.towers()) {
        if (t.lod < 0) continue;
        const sh = PILOT.pylons.shape(t.kind), q = PILOT.fromLatLon(t.lat, t.lon), gz = PILOT.ground ? PILOT.ground(t.lat, t.lon) || 0 : 0;
        const b = v.projectXYZ(q[0], q[1], gz), tp = v.projectXYZ(q[0], q[1], gz + sh.H);
        if (b && tp) { feet.push([b.x, b.y]); tops.push([tp.x, tp.y, Math.hypot(tp.x - b.x, tp.y - b.y)]); }
        off.push([t.lat, t.lon]);
      }
      const c = document.getElementById('credit');
      return { s, tops, feet, drawnAt: off, credit: c ? c.textContent : '' };
    });
    // conductor strokes: the pylons layer's strokes in a voltage colour (not the steel, not its dark edge)
    const starts = [];
    if (process.env.ART1_DEBUG) console.log(JSON.stringify(shot.select({ layer: 'pylons', op: 'strokes' }).map(c => ({ rgb: c.rgb, color: c.color, n: (c.pts || []).length, p0: (c.pts || [])[0] && (c.pts[0]).slice(0, 6), keys: Object.keys(c) }))).slice(0, 1500));
    for (const c of shot.select({ layer: 'pylons', op: 'strokes' })) {
      if (!c.rgb || STEEL.has(c.rgb.slice(0, 3).join(','))) continue;
      for (const sp of c.pts || []) if (sp.length >= 4) starts.push([sp[0], sp[1]]);
    }
    let raised = 0, onFeet = 0;
    if (geo) for (const [x, y] of starts) {
      const atTop = geo.tops.some(p => Math.hypot(p[0] - x, p[1] - y) <= 2.5), atFoot = geo.feet.some((p, i) => geo.tops[i][2] >= 6 && Math.hypot(p[0] - x, p[1] - y) <= 2.5);
      if (atTop) raised++; else if (atFoot) onFeet++;
    }
    results.push({ place, agl, s: geo && geo.s, starts: starts.length, raised, onFeet, unmapped: geo ? geo.drawnAt.filter(p => !mapped.has(key(p[0], p[1]))).map(p => key(p[0], p[1])) : [], credit: geo ? geo.credit : '' });
  }
}
const show = r => `${r.place} ${r.agl} m: ${r.s ? `${r.s.towers} pylons, ${r.s.lattice + r.s.exact} lattice, ${r.s.frame} framed, ${r.s.spans} spans; ` : 'no pylon layer; '}conductor starts ${r.starts}, at a tower top ${r.raised}, at a foot ${r.onFeet}`;
for (const r of results) {
  const f = FLOOR[r.agl], s = r.s || { towers: 0, lattice: 0, exact: 0, frame: 0, spans: 0, thinned: 0, skipped: 0, why: 'no pylon layer' };
  t.ok(`pylons stand: ${show(r)}`, () => assert.ok(s.towers >= f.towers && !s.why, `${s.towers} pylons (at least ${f.towers}); ${s.why || ''}`));
  t.ok(`full lattice towers: ${r.place} ${r.agl} m`, () => assert.ok(s.lattice + s.exact >= f.lattice && (!f.framed || s.lattice + s.exact + s.frame >= f.framed), `${s.lattice + s.exact} lattice, ${s.frame} framed`));
  t.ok(`conductors raised to the tower top, not on the ground (a foot only where another tower's top overlaps it on screen, at most 1 in 20): ${r.place} ${r.agl} m`, () => assert.ok(r.raised >= 3 && r.onFeet <= Math.max(1, r.raised * 0.05), `${r.raised} conductor starts at a tower top, ${r.onFeet} at a foot`));
  t.ok(`every pylon at a mapped point of the release: ${r.place} ${r.agl} m`, () => assert.deepEqual(r.unmapped.slice(0, 5), []));
  if ((s.thinned || 0) + (s.skipped || 0) > 0) t.ok(`thinning said in words: ${r.place} ${r.agl} m`, () => assert.ok(/thinned/i.test(r.credit), r.credit.slice(0, 200)));
}
// 6. No black picture when the frame-time governor changes the canvas pixel ratio. Setting a canvas's size clears it;
//    pilot-budget.js used to send that resize from a microtask after the frame had drawn, so the screen stayed black
//    until the next frame (browser run 1: Thorpe Marsh at 1,500 m came out black). The resize must come at the start of
//    a frame, before anything is drawn on it: here no resize may arrive while the frame's drawing is on the canvas.
{
  const order = page.eval(() => {
    window.__rz = { drawn: false, bad: 0, ok: 0 };
    const raf = window.requestAnimationFrame;
    window.requestAnimationFrame = function (cb) { return raf.call(window, function (t) { window.__rz.drawn = false; return cb(t); }); };
    PILOT.addLayer({ id: 'art1-gate-drawn', order: 100, draw: function () { window.__rz.drawn = true; } });
    window.addEventListener('resize', function () { if (window.__rz.drawn) window.__rz.bad++; else window.__rz.ok++; });
    return 1;
  });
  page.allow(/^PILOT layer art1-gate-drawn/, 'the gate\'s own probe layer');
  page.frames(3);
  for (const q of [3, 0, 2]) { page.eval((x) => { PILOT.budget.quality(x); return 1; }, q); page.frames(4); page.sleep(2100); page.frames(2); }
  const rz = page.eval(() => window.__rz);
  t.ok(`the governor's resize comes before the frame draws (${rz.ok} at a frame start, ${rz.bad} after drawing)`, () => assert.ok(rz.ok >= 1 && rz.bad === 0, JSON.stringify(rz)));
}
// 8. The words are on screen beside the pylons (TF20: the credit line holds them out of a phone's sight): at Thorpe Marsh,
//    294 m, the core's label placer draws 'Pylons: estimated positions' while the pylons stand.
{
  const [la, lo, hdg] = PLACES.thorpe;
  page.eval((a) => { PILOT.flyTo(a[0], a[1], { alt: 294, dist: 294 / Math.tan(35 * Math.PI / 180), hdg: a[2], instant: true, source: 'test', beacon: false }); return 1; }, [la, lo, hdg]);
  page.run(1500);
  const drawn = page.eval(() => PILOT.labels().drawn.map(l => l.t || l.text || String(l)));
  t.ok('beside the pylons, on screen: "Pylons: estimated positions" (the core label placer drew it)', () => assert.ok(drawn.includes('Pylons: estimated positions'), JSON.stringify(drawn)));
}
// 7. Above 2,500 m the pylons are off (the lines there are the 450 m copy: TF2's finding) and the credit line says so.
{
  const [la, lo, hdg] = PLACES.thorpe;
  page.eval((a) => { PILOT.flyTo(a[0], a[1], { alt: 3000, dist: 3000 / Math.tan(35 * Math.PI / 180), hdg: a[2], instant: true, source: 'test', beacon: false }); return 1; }, [la, lo, hdg]);
  page.run(1500);
  const r = page.eval(() => ({ s: PILOT.pylons.stats().frame, credit: document.getElementById('credit').textContent }));
  t.ok('above 2,500 m no pylon stands beside the simplified line, and the credit line says pylons are drawn below 2,500 m', () => assert.ok(r.s.towers === 0 && /Pylons are drawn below 2,500 m/.test(r.credit), JSON.stringify(r.s) + ' ' + r.credit.slice(0, 300)));
}
if (process.env.ART1_GATE_JSON) fs.writeFileSync(process.env.ART1_GATE_JSON, JSON.stringify(results, null, 1));
await t.done(page);
