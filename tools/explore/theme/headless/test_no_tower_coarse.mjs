// A7b (relay 2040; t4/B11-whole): no tower marker is ever asked for on the 450 m coarse copy, on a chord the level-of-detail
// law drew, or on an end that lands on a substation (N4's landed ends); the pylon module's data only at mapped points.
//   node tools/explore/theme/headless/test_no_tower_coarse.mjs        (harness beside this file, pkg/A2)
//   before the harness is in the tree: PILOT_HEADLESS=<harness folder> [PILOT_THEME=<theme folder>] node <this file>
//   GA_MIRROR: a GridAtlas clone holding the pinned release (default /home/claude/gridatlas). No browser.
// A spy round PILOT.lines3d.strokeKind records, per call: which copy (mapped ll or coarse cll), whether chords were
// passed, what noTower was, how many segments would ask a tower if bit 64 were left on, how many placeOf answers
// allowed a tower, and how many towers the call added to the frame (F.towers before and after).
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
const HERE = path.dirname(fileURLToPath(import.meta.url));
const HL = process.env.PILOT_HEADLESS ? path.resolve(process.env.PILOT_HEADLESS) : HERE;
if (!fs.existsSync(path.join(HL, 'pilot-headless.mjs'))) {
  console.log(`headless no-tower-on-coarse: skipped, no harness in ${HL} (pkg/A2 brings it; or set PILOT_HEADLESS)`);
  process.exit(0);
}
const { openPage } = await import(pathToFileURL(path.join(HL, 'pilot-headless.mjs')).href);
const THEME = process.env.PILOT_THEME ? path.resolve(process.env.PILOT_THEME) : path.resolve(HERE, '..'), P28 = -28 * Math.PI / 180;
const MIRROR = process.env.GA_MIRROR || '/home/claude/gridatlas';
const page = openPage({ theme: THEME, dpr: 3, mirror: MIRROR, storage: { 'p-grid-on': { 400: true, 275: true, 132: true, 66: true, subs: true }, 'p-lines3d-on': '1' } });
page.until(() => PILOT.debug().ready, { what: 'core ready' });
page.pose({ lat: 51.5074, lon: -0.1278, agl: 2400, pitch: P28 });
page.until(() => { const a = PILOT.layer('grid') && PILOT.layer('grid')._api; return a && ['400', '275', '132', '66', 'subs'].every(k => a.state[k].state === 'ready'); }, { frames: 3600, idle: 20, what: 'grid files loaded' });
// The plain tower markers this file counts are the stand-in for the pylon layer (pilot-pylons.js, N4), which stands them down
// while it is on: switch it off first, as test_pilot_lines3d.py does (coordinator's ruling 22:52Z; I3 for train 5). The layer
// is fetched on the first frame below its height (B14's pilot-lazy), so wait for it when the page names it.
const lazyPylons = page.eval(() => !!document.querySelector('meta[name="pilot-lazy"][content*="pilot-pylons"]') || !!document.querySelector('script[src*="pilot-pylons"]'));
if (lazyPylons) page.until(() => !!PILOT.layer('pylons'), { frames: 1200, idle: 10, what: 'the pylon layer fetched' });
page.eval(() => !!(PILOT.layer('pylons') && PILOT.setLayerVisible('pylons', false)));
page.eval(() => {
  const L3 = PILOT.lines3d, A = PILOT.layer('grid')._api, orig = L3.strokeKind, after = new WeakMap();
  window.__spy = { calls: [] };
  L3.strokeKind = function (g, v, kind, segs, ll, placeOf, col, onPick, now, noTower, ends) {
    const Lk = A.lines(kind), coarse = ll === Lk.cll, own = coarse ? Lk.cowner : Lk.owner;
    let raw64 = 0; for (let i = 0; i < segs.length; i++) if ((Lk.place[own[segs[i]]] & 64) && L3.towerOK(Lk.place[own[segs[i]]])) raw64++;
    let asked = 0; const pw = placeOf ? function (s) { const c = placeOf(s); if (L3.towerOK(c)) asked++; return c; } : placeOf;
    const F = orig.call(this, g, v, kind, segs, ll, pw, col, onPick, now, noTower, ends);
    const before = F && after.has(F) ? after.get(F) : 0; if (F) after.set(F, F.towers);
    window.__spy.calls.push({ kind, coarse, chords: !!ends, n: segs.length, raw64, asked, towers: F ? F.towers - before : 0,
      noTower: noTower == null ? 'none' : noTower === Lk.endv ? 'endv' : 'other' });
    return F;
  };
  return true;
});
const VIEWS = [
  { name: '300 m over central London', lat: 51.5074, lon: -0.1278, agl: 300 },
  { name: '800 m over Thorpe Marsh', lat: 53.5886, lon: -1.0906, agl: 800 },
  { name: '1,500 m over Croydon', lat: 51.3762, lon: -0.0982, agl: 1500 },
  { name: '2,400 m over central London', lat: 51.5074, lon: -0.1278, agl: 2400 },
  { name: '2,400 m over Thorpe Marsh', lat: 53.5886, lon: -1.0906, agl: 2400 },
  { name: '6 km over 52.5, -1.5', lat: 52.5, lon: -1.5, agl: 6000 },
  { name: '13 km over 52.5, -1.5', lat: 52.5, lon: -1.5, agl: 13000 }
];
let bad = 0, good = 0; const say = (ok, t) => { console.log((ok ? 'ok   ' : 'FAIL ') + t); if (!ok) bad++; else good++; };
const tot = { mapped: 0, mappedTowers: 0, coarse: 0, coarseRaw64: 0, chords: 0 };
for (const q of [0, 3]) for (const v of VIEWS) {
  page.work(20); page.eval(q => { PILOT.budget.quality(q); window.__spy.calls.length = 0; return true; }, q);
  page.pose({ lat: v.lat, lon: v.lon, agl: v.agl, hdg: 0, pitch: P28, hold: true, frames: 4 });
  page.frames(2);
  const c = page.eval(() => window.__spy.calls.slice());
  const co = c.filter(x => x.coarse), ch = c.filter(x => x.chords), mp = c.filter(x => !x.coarse && !x.chords);
  const sum = (a, f) => a.reduce((s, x) => s + x[f], 0);
  console.log(`${v.name}, quality ${q}: ${c.length} calls; mapped ${mp.length} (towers ${sum(mp, 'towers')}), coarse ${co.length} (segments that would ask a tower with bit 64 on: ${sum(co, 'raw64')}), chords ${ch.length}`);
  say(co.every(x => x.asked === 0 && x.towers === 0 && x.noTower === 'none'), '  coarse copy: no tower asked, none drawn, no noTower array (its point numbers are not the mapped ones)');
  say(ch.every(x => x.asked === 0 && x.towers === 0), '  chords: no tower asked, none drawn');
  say(mp.every(x => x.noTower === 'endv'), '  mapped copy: the landed-ends array is passed');
  tot.mapped += mp.length; tot.mappedTowers += sum(mp, 'towers'); tot.coarse += co.length; tot.coarseRaw64 += sum(co, 'raw64'); tot.chords += ch.length;
}
say(tot.coarse > 0 && tot.coarseRaw64 > 0, `not vacuous: ${tot.coarse} coarse calls whose sections carry bit 64 on ${tot.coarseRaw64} segments`);
say(tot.mappedTowers > 0, `not vacuous: ${tot.mappedTowers} towers drawn on the mapped copy`);
if (!tot.chords) console.log('note chords: no view here made the law draw chords (they arise only when a voltage is short on its coarsest copy)');
// the landed ends themselves: draw low over a site with a landed end in view and count towers on endv points
const ends = page.eval(() => {
  const A = PILOT.layer('grid')._api, L3 = PILOT.lines3d, out = {};
  for (const k of ['400', '275', '132', '66']) {
    const Lk = A.lines(k); let n = 0, ok = 0, bufOK = 0, endsN = 0, endSet = 0;
    for (const s of L3.seenPoints(k)) {
      const li = +s.id.split('-')[2], L = Lk.lines[li]; n++;
      if (L3.towerOK(L.pl) && (L.pl & 64)) ok++;
      if (s.pts.buffer === Lk.ll.buffer) bufOK++;
      if (s.ends) { endsN++; if (((s.ends & 1) ? Lk.endv[L.s] : 1) && ((s.ends & 2) ? Lk.endv[L.s + L.n - 1] : 1)) endSet++; }
    }
    let ev = 0; for (let i = 0; i < Lk.endv.length; i++) ev += Lk.endv[i];
    out[k] = { n, ok, bufOK, endsN, endSet, endv: ev };
  }
  return out;
});
for (const k of Object.keys(ends)) {
  const e = ends[k];
  console.log(`${k} kV: ${e.n} sections offered to the pylon module, ${e.endsN} with a landed end, ${e.endv} landed-end points marked`);
  say(e.n > 0 && e.ok === e.n && e.bufOK === e.n, `  ${k} kV: every section offered is a tower section (bit 64) and its points are the mapped copy's own`);
  say(e.endSet === e.endsN, `  ${k} kV: every landed end a section reports is marked in endv (no tower there)`);
}
const probs = page.problems().map(p => p.message); say(probs.length === 0, 'no page error' + (probs.length ? ' (' + probs.join(' | ') + ')' : ''));
console.log(bad ? `\n${bad} check(s) failed, ${good} passed` : `\nheadless no tower on the coarse copy: ${good} checks passed`);   // the count read back (ci.sh, CVAA D2)
process.exit(bad ? 1 : 0);
