// PF1 gate: ENGINE-1's phone budget at 390x844, measured (orders/VR-1.md, ENGINE-1.md rule 4, GRIDATLAS-WAY rule 11).
//
// One descent per place, 35 degrees down at the picture bench's headings (art1_bench.py), from 25 km to 40 m:
// Thorpe Marsh, Cleve Hill and Abham, at 25,000, 2,500, 1,500, 500, 294, 233, 100 and 40 m, on the real pinned GridAtlas
// release, the line-points release gridatlas@e8a8017 and the outline file globalgrid2050@9a12d0e2 (as ART-1's gate).
//   1. Pool use (ART-1's binding numbers): in every frame, segments granted from the shared pool <= caps.seg, and from the
//      pylons' own reserve <= caps.towerSeg (a tree without the reserve reports xfail: it is pkg/ART-1's).
//   2. Level of detail by height at 390x844: tier 4 at 25 km, 2 at 2.5 km, 1 at 1.5 km, 0 at 500 m and below; nothing
//      of the pylons is stroked at tier 2 and above.
//   3. Lazily loaded: a page opened at 25 km has not fetched the pylons' module, the line points or the outlines; below
//      5 km it fetches them. The data fetched on the way down (what 25 km had not asked for) stays <= LAZY_DATA_MAX raw
//      bytes, and the lazily loaded code (pilot-pylons.js) <= LAZY_CODE_MAX bytes.
//   4. Memory: the JS heap the page retains after a full collection stays <= HEAP_MAX at every height of the first place
//      (measured from the harness alone, before any page), and the part the pylons add (40 m less 2.5 km, the same page)
//      <= PYLONS_HEAP_MAX at every place. The canvas backing store is the browser's and not in it.
//   5. Pylons script time at Thorpe Marsh 294 m (ART-1's binding number): by a fixed method, 15 samples of 3 frames on
//      this machine's clock, the least disturbed sample (the minimum: load only ever adds time) <= 4 ms a frame. The
//      spread (p50, p90) is reported. Script time into the harness's recording canvas, never a phone's time.
//   6. Segments stroked per frame by all layers <= STROKES_MAX at every pose at full quality (q0 or q1). The 2D canvas's
//      ceiling measured in Chromium (PF1 browser runs 1 and 2, software raster, scaled to the reference phone): 8,000 short
//      segments take 21.8 to 25.0 ms at pixel ratio 1.5 in three measurements, so about 9,000 fill a 28 ms frame before
//      the ground is drawn. The limit sits at that ceiling: the frame's strokes do not grow without a new measurement
//      (a real phone, or a GPU renderer) and a ruling.
//   7. At the governor's lowest step (q3, pixel ratio 1, segments x0.5, the pylons' dark edge off) the frame's strokes stay
//      <= STROKES_MAX_Q3 at every pose: the step the governor relies on on a slow phone reaches the strokes.
//   8. The satellite ground's drawImage calls per frame <= GROUND_IMAGES_MAX at every pose (imagery answered, as a phone
//      gets it). The harness's count equals Chromium's at all 24 poses of PF1's browser run 1 (e.g. Thorpe Marsh 118, 214,
//      164, 198, 178, 236, 264, 332 from 25 km to 40 m); a 256 px tile drawn tilted costs about 1.2 ms on a software canvas
//      at pixel ratio 1.5. Live 05bac4e (before B06's tile windows) makes up to 640 at 2.5 km and fails this check.
// The limits, measured by PF1 on 7 December 2026 (pkg/ENGINE-1 6909ce4; out/ in /tmp/vk/build/PF1):
//   lazily fetched data 2,873,643 bytes (line points 1,692,914, outlines 1,180,729; gzip 1,124,660); pilot-pylons.js
//   50,341; heap peak 55.9 MB, pylons 8.5 MB; pylons script time at 294 m min 0.4 to 2.0 ms on a loaded 2-core host;
//   strokes per frame at most 8,374 at full quality (Thorpe 1,500 m; train/4c-pre at most 2,864) and 5,850 at q3;
//   the ground's drawImage calls at most 354 a frame (Abham 40 m; 4c-pre and ENGINE-1 alike).
//   Each limit is that measurement plus a margin; raising one needs a measurement and a ruling, never a quiet edit.
// Run: node tools/explore/theme/headless/test_pf1_phone_budget.mjs     (PILOT_THEME=<theme> for another tree)
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import v8 from 'node:v8';
import vm from 'node:vm';
import { execFileSync } from 'node:child_process';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const { openPage, gaData, GA_REL } = await import(pathToFileURL(path.join(HERE, 'pilot-headless.mjs')).href);
const { suite, assert } = await import(pathToFileURL(path.join(HERE, 'check.mjs')).href);
const THEME = process.env.PILOT_THEME || path.resolve(HERE, '..');
const t = suite('PF1 phone budget (pool, level of detail, lazy bytes, memory, pylons script time) at 390x844');

const LAZY_DATA_MAX = 3_200_000, LAZY_CODE_MAX = 80_000, HEAP_MAX = 64 * 1048576, PYLONS_HEAP_MAX = 12 * 1048576, PYLONS_MS_MAX = 4;
const STROKES_MAX = 9_000, STROKES_MAX_Q3 = 6_300, GROUND_IMAGES_MAX = 380;
const PLACES = { thorpe: [53.5755438, -1.0894264, 240], cleve: [51.3330, 0.9130, 90], abham: [50.4716794, -3.7303549, 20] };
const HEIGHTS = [25000, 2500, 1500, 500, 294, 233, 100, 40], TILT = 35;
const TIER = h => h >= 25000 ? 4 : h >= 2500 ? 2 : h >= 1500 ? 1 : 0;

v8.setFlagsFromString('--expose-gc');
const gc = vm.runInNewContext('gc');
const heap = () => { gc(); gc(); return process.memoryUsage().heapUsed; };
const MB = b => (b / 1048576).toFixed(1) + ' MB';

const GA = gaData();
const GA_CLONE = process.env.GA_REPO || '/home/claude/gridatlas', SIM = process.env.SIM_REPO || '/home/claude/src/globalgrid2050';
const LP_PIN = 'e8a8017981609e0ef990207596a90a1194ad032a', SIM_PIN = '9a12d0e24526a90dc1c75ac7d372c95e58d0c8ad';
function extract() {   // the two pinned files, read from the clones with git (never fetched)
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'pf1-budget-'));
  try {
    for (const k of ['400', '275', '132', '66', '220'])
      fs.writeFileSync(path.join(dir, `grid_${k}kv.points.json`), execFileSync('git', ['-C', GA_CLONE, 'show', `${LP_PIN}:data/line-points/202612061900/grid_${k}kv.points.json`], { maxBuffer: 1 << 26 }));
    fs.writeFileSync(path.join(dir, 'fp.json'), execFileSync('git', ['-C', SIM, 'show', `${SIM_PIN}:energy-transition-simulator/202609282123/mod/substations-footprints.odbl.json`], { maxBuffer: 1 << 26 }));
    return dir;
  } catch (e) { return null; }
}
const LP = GA ? extract() : null;
if (LP) process.on('exit', () => { try { fs.rmSync(LP, { recursive: true, force: true }); } catch (e) { /* already gone */ } });   // also when a check fails
if (!GA || !LP) { t.skip(!GA ? 'no GridAtlas clone (gaData())' : 'could not read the pinned points or outline file from the clones'); await t.done(); process.exit(0); }
const FP = path.join(LP, 'fp.json');
const GA_ROOT = path.resolve(GA).slice(0, -GA_REL.replace(/\/$/, '').length);
const hasPylons = fs.existsSync(path.join(THEME, 'pilot-pylons.js'));
const lazyMeta = /<meta name="pilot-lazy" content="pilot-pylons\.js/.test(fs.readFileSync(path.join(THEME, 'pilot.html'), 'utf8'));

// the bytes a fetch brought, from the files the routes serve (line points, outlines, GridAtlas mirror)
function fileOf(url) {
  const u = url.split('?')[0];
  let m = /\/data\/line-points\/202612061900\/(.+)$/.exec(u); if (m) return path.join(LP, m[1]);
  if (/substations-footprints/.test(u)) return FP;
  for (const h of ['https://gridatlas.globalgrid2050.com/', 'https://ventusltd.github.io/gridatlas/']) if (u.startsWith(h)) return path.join(GA_ROOT, u.slice(h.length));
  m = /^https:\/\/raw\.githubusercontent\.com\/Ventusltd\/gridatlas\/[^/]+\/(.+)$/.exec(u); if (m) return path.join(GA_ROOT, m[1]);
  return null;
}
const bytesOf = reqs => reqs.filter(r => r.outcome === 'ok' && (!r.status || r.status === 200)).map(r => fileOf(r.url)).filter(f => f && fs.existsSync(f))
  .reduce((o, f) => (o.raw += fs.statSync(f).size, o.files.push(path.basename(f)), o), { raw: 0, files: [] });

const rows = [], probs = [];
let pylonsMs = null; const heap0 = heap();   // the harness alone: the first place's heap is measured from here
for (const [site, [la, lo, hdg]] of Object.entries(PLACES)) {
  const page = openPage({ theme: THEME, url: `#at=${la},${lo},25000,${hdg}`, reducedMotion: true, dpr: 3, images: 'ok', mirror: GA_ROOT,   // a phone: 390x844 @3x (the governor starts at q1), imagery answered
    storage: { 'p-grid-on': { 400: true, 275: true, 132: true, 66: true, subs: true } },
    routes: [{ url: '/data/line-points/202612061900/', dir: LP }, { url: 'substations-footprints.odbl.json', file: FP }] });
  page.until(() => window.PILOT && PILOT.debug().ready && !PILOT.debug().flight, { what: 'the page ready', frames: 3000 });
  page.run(3000);   // the gated 132 / 66 kV files arrive after the first paint
  const atTop = { need: page.eval(() => PILOT.need && PILOT.need.list ? PILOT.need.list().filter(m => m.name === 'pylons').map(m => m.state)[0] || 'not listed' : 'no PILOT.need'), reqs: page.requests().length };
  const lazyTop = page.requests().filter(r => /line-points|substations-footprints/.test(r.url)).map(r => r.url);
  // a probe layer last in the order: what the budget granted in this frame, read after every layer has drawn
  page.eval(() => {
    window.__pf1 = [];
    PILOT.addLayer({ id: 'pf1-probe', group: 'tools', title: 'PF1 probe (no drawing)', order: 1e6, visible: true, wide: true, maxLod: 9, draw: function () {
      var B = PILOT.budget, c = B.caps();
      window.__pf1.push({ given: B.frameGiven(), seg: c.seg, tower: B.frameTower ? B.frameTower() : null, towerSeg: c.towerSeg == null ? null : c.towerSeg, lod: c.lod });
      if (window.__pf1.length > 12) window.__pf1.shift();
    } });
    return 1;
  });
  page.allow(/^PILOT layer pf1-probe/, 'the PF1 probe layer, which draws nothing');
  for (const h of HEIGHTS) {
    page.eval((a) => { PILOT.flyTo(a[0], a[1], { alt: a[3], dist: a[3] / Math.tan(a[4] * Math.PI / 180), hdg: a[2], instant: true, source: 'test', beacon: false }); return 1; }, [la, lo, hdg, h, TILT]);
    page.run(h < 5000 ? 3000 : 1500);
    const shot = page.frames(6).shot(), by = shot.byLayer();
    const pr = page.eval(() => window.__pf1.slice(-6));
    const st = page.eval(() => ({ lod: PILOT.debug().lod, need: PILOT.need && PILOT.need.list ? (PILOT.need.list().filter(m => m.name === 'pylons')[0] || {}).state : null }));
    const q1 = page.eval(() => PILOT.budget.stats().q);
    page.eval(() => { PILOT.budget.quality(3); return 1; }); page.run(300);
    const s3 = page.frames(2).shot(), q3 = { segs: s3.segments(), q: page.eval(() => PILOT.budget.stats().q) };
    page.eval((q) => { PILOT.budget.quality(q); return 1; }, q1); page.run(300);
    rows.push({ site, h, lod: st.lod, need: st.need, pr, q1, q3, pylonsSegs: (by.pylons || {}).segs || 0, segs: shot.segments(), images: shot.select({ op: 'drawImage' }).length, heapAbs: heap(), heap: site === 'thorpe' ? heap() - heap0 : null });
    if (site === 'thorpe' && h === 294 && hasPylons) {   // ART-1's (c), by the fixed method
      const H = () => Number(process.hrtime.bigint()) / 1e6; page.g.__pf1hr = H;
      page.eval(() => { var l = PILOT.layer('pylons'); if (!l || l.__pf1t) return 0; var d = l.draw; window.__pf1ms = 0; l.draw = function () { var s = __pf1hr(); try { return d.apply(this, arguments); } finally { window.__pf1ms += __pf1hr() - s; } }; l.__pf1t = true; return 1; });
      const s = []; for (let k = 0; k < 15; k++) { page.eval(() => { window.__pf1ms = 0; return 1; }); page.frames(3); s.push(page.eval(() => window.__pf1ms) / 3); }
      s.sort((x, y) => x - y); pylonsMs = { min: s[0], p50: s[7], p90: s[13] };
    }
  }
  const down = page.requests().slice(atTop.reqs), lazy = bytesOf(down.filter(r => /line-points|substations-footprints/.test(r.url)));
  rows.push({ site, atTop, lazyTop, lazy, allDown: bytesOf(down) });
  probs.push(...page.problems().map(p => `${site}: ${p.message}`));
}
const poses = rows.filter(r => r.h != null), tops = rows.filter(r => r.atTop);
const pp = r => `${r.site} ${r.h} m`;

t.ok('pool use in every frame at 24 poses: granted from the shared pool <= caps.seg', () => {
  const bad = poses.flatMap(r => r.pr.filter(f => !(f.given <= f.seg)).map(f => `${pp(r)}: ${f.given} > ${f.seg}`));
  assert.deepEqual(bad, []);
  return 'largest ' + Math.max(...poses.flatMap(r => r.pr.map(f => f.given)));
});
t.ok('pool use in every frame at 24 poses: granted from the pylons\' reserve <= caps.towerSeg', () => {
  assert.ok(poses.every(r => r.pr.every(f => f.tower != null && f.towerSeg != null)), 'this tree has no tower reserve (frameTower, caps.towerSeg)');
  const bad = poses.flatMap(r => r.pr.filter(f => !(f.tower <= f.towerSeg)).map(f => `${pp(r)}: ${f.tower} > ${f.towerSeg}`));
  assert.deepEqual(bad, []);
  return 'largest ' + Math.max(...poses.flatMap(r => r.pr.map(f => f.tower))) + ' (reserve 6,000 / 5,000 / 0 by tier)';
}, { unless: hasPylons && /towerSeg/.test(fs.readFileSync(path.join(THEME, 'pilot-budget.js'), 'utf8')) ? undefined : 'no tower reserve in this tree: pkg/ART-1 brings it' });
t.ok('level of detail by height at 390x844: tier 4 at 25 km, 2 at 2.5 km, 1 at 1.5 km, 0 at 500 m and below', () => {
  const bad = poses.filter(r => r.lod !== TIER(r.h)).map(r => `${pp(r)}: tier ${r.lod}, expected ${TIER(r.h)}`);
  assert.deepEqual(bad, []);
});
t.ok('nothing of the pylons is stroked at tier 2 and above (2.5 km, 25 km)', () => {
  const bad = poses.filter(r => r.lod >= 2 && r.pylonsSegs > 0).map(r => `${pp(r)}: ${r.pylonsSegs} segments`);
  assert.deepEqual(bad, []);
});
if (hasPylons) {
  t.ok('pylons stand at every place at 1,500 m and below (the art the budget protects is there)', () => {
    const bad = poses.filter(r => r.h <= 1500 && !(r.pylonsSegs > 0)).map(pp);
    assert.deepEqual(bad, []);
  });
}
t.ok('lazily loaded: a page opened at 25 km has not fetched the pylons\' module, the line points or the outlines', () => {
  assert.ok(lazyMeta, 'pilot-pylons.js is in the first load: pilot.html names no <meta name="pilot-lazy" content="pilot-pylons.js ...">');
  const bad = tops.filter(r => r.atTop.need !== 'waiting' || r.lazyTop.length).map(r => `${r.site}: pylons ${r.atTop.need}, fetched ${r.lazyTop.join(' ')}`);
  assert.deepEqual(bad, []);
  return 'pilot-pylons.js waiting at 25 km at all three places';
}, { unless: hasPylons ? undefined : 'no pylons in this tree (live before 4c): nothing to load lazily yet' });
t.ok(`lazily loaded data on the way down <= ${LAZY_DATA_MAX.toLocaleString('en-GB')} bytes at each place; pilot-pylons.js <= ${LAZY_CODE_MAX.toLocaleString('en-GB')} bytes`, () => {
  const bad = tops.filter(r => r.lazy.raw > LAZY_DATA_MAX).map(r => `${r.site}: ${r.lazy.raw} bytes (${r.lazy.files.join(', ')})`);
  const code = hasPylons ? fs.statSync(path.join(THEME, 'pilot-pylons.js')).size : 0;
  if (code > LAZY_CODE_MAX) bad.push(`pilot-pylons.js ${code} bytes`);
  assert.deepEqual(bad, []);
  return tops.map(r => `${r.site} ${r.lazy.raw.toLocaleString('en-GB')}`).join(', ') + `; code ${code.toLocaleString('en-GB')}`;
});
const pyHeap = s => { const a = poses.find(r => r.site === s && r.h === 2500), b = poses.find(r => r.site === s && r.h === 40); return a && b ? b.heapAbs - a.heapAbs : null; };
t.ok(`retained JS heap <= ${MB(HEAP_MAX)} at every height (Thorpe Marsh); the pylons' part (40 m less 2.5 km) <= ${MB(PYLONS_HEAP_MAX)} at every place`, () => {
  const bad = poses.filter(r => r.heap != null && r.heap > HEAP_MAX).map(r => `${pp(r)}: ${MB(r.heap)}`);
  for (const s of Object.keys(PLACES)) { const d = pyHeap(s); if (d == null || d > PYLONS_HEAP_MAX) bad.push(`${s}: pylons ${d == null ? 'not measured' : MB(d)}`); }
  assert.deepEqual(bad, []);
  return 'peak ' + MB(Math.max(...poses.filter(r => r.heap != null).map(r => r.heap))) + '; pylons ' + Object.keys(PLACES).map(s => s + ' ' + MB(pyHeap(s))).join(', ');
});
if (hasPylons) {
  t.ok(`pylons script time at Thorpe Marsh 294 m: the least disturbed of 15 samples <= ${PYLONS_MS_MAX} ms a frame (spread reported)`, () => {
    assert.ok(pylonsMs, 'not measured');
    assert.ok(pylonsMs.min <= PYLONS_MS_MAX, `min ${pylonsMs.min.toFixed(2)} ms (p50 ${pylonsMs.p50.toFixed(2)}, p90 ${pylonsMs.p90.toFixed(2)}; load ${os.loadavg()[0].toFixed(1)})`);
    return `min ${pylonsMs.min.toFixed(2)} ms, p50 ${pylonsMs.p50.toFixed(2)}, p90 ${pylonsMs.p90.toFixed(2)} (load ${os.loadavg()[0].toFixed(1)} on ${os.cpus().length} cores)`;
  });
}
t.ok(`segments stroked per frame by all layers <= ${STROKES_MAX.toLocaleString('en-GB')} at every pose at full quality (q0 or q1: segments x1)`, () => {
  const bad = poses.filter(r => !(r.segs <= STROKES_MAX)).map(r => `${pp(r)}: ${r.segs} (q${r.q1})`);
  assert.deepEqual(bad, []);
  const m = poses.reduce((a, r) => r.segs > a.segs ? r : a, poses[0]);
  return `largest ${m.segs.toLocaleString('en-GB')} at ${pp(m)} (q${m.q1})`;
});
t.ok(`at the governor's lowest step (q3) the frame's strokes stay <= ${STROKES_MAX_Q3.toLocaleString('en-GB')} at every pose`, () => {
  const bad = poses.filter(r => r.q3.q !== 3 || r.q3.segs > STROKES_MAX_Q3).map(r => `${pp(r)}: q${r.q3.q} ${r.q3.segs} (full quality ${r.segs})`);
  assert.deepEqual(bad, []);
  const ps = poses.filter(r => r.pylonsSegs > 0).map(r => r.q3.segs / r.segs);
  return `largest ${Math.max(...poses.map(r => r.q3.segs)).toLocaleString('en-GB')}; q3 against full quality where the pylons draw ${ps.length ? Math.min(...ps).toFixed(2) + ' to ' + Math.max(...ps).toFixed(2) : '-'}`;
});
t.ok(`the satellite ground's drawImage calls per frame <= ${GROUND_IMAGES_MAX} at every pose`, () => {
  const bad = poses.filter(r => !(r.images <= GROUND_IMAGES_MAX)).map(r => `${pp(r)}: ${r.images}`);
  assert.deepEqual(bad, []);
  const m = poses.reduce((a, r) => r.images > a.images ? r : a, poses[0]);
  assert.ok(poses.some(r => r.images > 0), 'no drawImage call at any pose: the imagery did not draw');
  return `largest ${m.images} at ${pp(m)}`;
});
t.ok('the pages reported no problems', () => assert.deepEqual(probs, []));
for (const r of poses) t.note(`${pp(r)}: tier ${r.lod}, ${r.segs} segments stroked at q${r.q1} (pylons ${r.pylonsSegs}), ${r.q3.segs} at q3, ${r.images} drawImage, granted ${r.pr.length ? r.pr[r.pr.length - 1].given + '/' + r.pr[r.pr.length - 1].seg : '-'} tower ${r.pr.length ? r.pr[r.pr.length - 1].tower + '/' + r.pr[r.pr.length - 1].towerSeg : '-'}, heap ${r.heap != null ? MB(r.heap) : '-'}`);
await t.done();
