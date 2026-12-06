#!/usr/bin/env node
/* even_harness.js: Drone View's level-of-detail law (pilot-budget.js: rank, cut, cutFloor, screen, seen, seenSeg,
   takeEven, share, fit, thinRuns, even, words) run in node on the real files. No browser, no network, writes nothing.

   Usage: node [--expose-gc] even_harness.js THEME_DIR GA_DATA_DIR [UKPN_ZIP] [--bench]
     THEME_DIR    the folder that holds pilot-budget.js
     GA_DATA_DIR  gridatlas atlas/releases/202608300453-atlas-v9/data (the files Drone View loads)
     UKPN_ZIP     data-grid-gb ukpn-secondary/ukpn-secondary-site-transformers.zip (the archive Drone View loads)
   Prints one JSON object; test_pilot_even.py asserts on it.

   It re-runs design K05's numbers (Neural Link, swarm 2026-12-06, reports/K05.md and reports/K05-work/results.txt)
   under the cut as built. The camera is K05's model of the core's own view (a 390 x 844 phone, focal length
   0.62 x 844 px, 28 degrees down unless said, flat ground), now asked through PILOT.budget.screen / seen / seenSeg.
   "On screen" is that model, not a browser run. Geometry is packed as pilot-grid.js packs it (mapped vertices and the
   450 m copy, 0.1 degree cells), in double precision as K05 counted it.
   Three states are counted for lines:
     today   the train 3 tree as it stands: the grid module's own table of voltages by height, the pool charged for
             the data box, 400 kV first
     wired   the same with all four voltages asked from the budget's kinds and thin lists (builder B11's wiring before
             the law; K05 calls it the stop-gap): still charged for the box, 400 kV first
     law     this file's subject: charged for what is on screen, one ratio, coarser geometry before any gap */
'use strict';
const fs = require('fs'), path = require('path'), zlib = require('zlib'), crypto = require('crypto');
const args = process.argv.slice(2).filter(a => !a.startsWith('--')), BENCH = process.argv.includes('--bench');
const [THEME, REL, ZIP] = args;
if (!THEME || !REL) { console.error('usage: node even_harness.js THEME_DIR GA_DATA_DIR [UKPN_ZIP] [--bench]'); process.exit(2); }

// ---------------------------------------------------------------- the budget in a stub page (as test_pilot_hwy_perf.py)
const H = { layers: [], on: {} };
H.emit = (n, d) => (H.on[n] || []).forEach(f => f(d));
H.frame = v => { H.emit('frame', { dt: 0.016 }); H.layers.forEach(l => l.draw && l.draw({}, v, 0)); };
global.window = { PILOT: { module() {}, layers() { return H.layers; }, addLayer(l) { H.layers.push(l); return l; },
  on(n, f) { (H.on[n] = H.on[n] || []).push(f); }, ready() {}, emit() {} }, innerWidth: 390, innerHeight: 844, devicePixelRatio: 3 };
require(path.resolve(THEME, 'pilot-budget.js'));
const B = window.PILOT.budget;

const RAD = Math.PI / 180, SW = 390, SH = 844, FOCAL = 0.62 * Math.max(SW, SH), KINDS = ['400', '275', '132', '66'], CLASSES = [400, 275, 132, 66, 33];
const approxM = (la1, lo1, la2, lo2) => Math.hypot((lo2 - lo1) * Math.cos((la1 + la2) * 0.5 * RAD) * 111320, (la2 - la1) * 111320);
const lodOf = agl => agl >= 150000 ? 5 : agl >= 25000 ? 4 : agl < 800 ? 0 : agl < 2500 ? 1 : agl < 6000 ? 2 : 3;
const sum = a => a.reduce((x, y) => x + y, 0);

// ---------------------------------------------------------------- the view (K05 measure.py View; pilot.js makeView)
// hdg in degrees (0, 90, 180, 270 use exact offsets as K05's four headings), pitch in radians, fk scales the focal length
function view(lat, lon, agl, o) {
  o = o || {};
  const hdg = o.hdg || 0, R = Math.min(80000, 2500 + Math.max(0, agl) * 6);
  const dy = hdg % 90 === 0 ? [1, 0, -1, 0][(hdg / 90) % 4] : Math.cos(hdg * RAD), dx = hdg % 90 === 0 ? [0, 1, 0, -1][(hdg / 90) % 4] : Math.sin(hdg * RAD);
  const clat = lat + dy * R * 0.4 / 111320, clon = lon + dx * R * 0.4 / (111320 * Math.cos(lat * RAD));
  const dlat = R / 111320, dlon = R / (111320 * Math.cos(clat * RAD)), dla = 0.9, dlo = 0.9 / Math.max(0.2, Math.cos(lat * RAD));
  return { w: SW, h: SH, f: FOCAL * (o.fk || 1), lod: lodOf(agl), radius: R,
    cam: { lat, lon, agl, hdg, pitch: o.pitch == null ? -28 * RAD : o.pitch },
    box: [Math.max(clat - dlat, lat - dla), Math.min(clat + dlat, lat + dla), Math.max(clon - dlon, lon - dlo), Math.min(clon + dlon, lon + dlo)] };
}
const inBox = (v, la, lo) => v.box[0] <= la && la <= v.box[1] && v.box[2] <= lo && lo <= v.box[3];

// ---------------------------------------------------------------- lines, packed as pilot-grid.js packLines
function loadLines(kind) {
  const feats = JSON.parse(fs.readFileSync(path.join(REL, 'grid_' + kind + 'kv.geojson'), 'utf8')).features;
  const lat = [], lon = [], lines = [], clat = [], clon = [], clines = [], parts = [];
  for (const f of feats) {
    const g = f.geometry; if (!g) continue;
    for (const c of g.type === 'LineString' ? [g.coordinates] : g.type === 'MultiLineString' ? g.coordinates : []) {
      if (!c || c.length < 2) continue;
      const s = lat.length; for (const p of c) { lat.push(p[1]); lon.push(p[0]); } lines.push([s, c.length]); parts.push(c);
      const cs = clat.length; let la = c[0][1], lo = c[0][0]; clat.push(la); clon.push(lo);
      for (let i = 1; i < c.length; i++) { const a = c[i][1], b = c[i][0]; if (i === c.length - 1 || approxM(la, lo, a, b) >= 450) { clat.push(a); clon.push(b); la = a; lo = b; } }
      clines.push([cs, clat.length - cs]);
    }
  }
  const pack = (la, lo, ln) => {
    const owner = new Int32Array(la.length), idx = new Map(), key = (a, o) => Math.floor(a * 10) * 100000 + Math.floor(o * 10) + 50000;
    const add = (k, i) => { const a = idx.get(k); if (a) a.push(i); else idx.set(k, [i]); };
    ln.forEach(([s, n], li) => {
      for (let i = s; i < s + n; i++) owner[i] = li;
      for (let i = s; i < s + n - 1; i++) { const k1 = key(la[i], lo[i]), k2 = key(la[i + 1], lo[i + 1]); add(k1, i); if (k2 !== k1) add(k2, i); }
    });
    return { lat: Float64Array.from(la), lon: Float64Array.from(lo), lines: ln, owner, idx, stamp: new Uint32Array(la.length), segs: la.length - ln.length };
  };
  return { fine: pack(lat, lon, lines), coarse: pack(clat, clon, clines), parts, nlines: lines.length };
}
let stampNo = 0;
// cellsOf(box): south to north, west to east; each segment once, in first-seen order (the order today's cut keeps)
function segsIn(G, box) {
  const out = []; stampNo++;
  for (let a = Math.floor(box[0] * 10); a <= Math.floor(box[1] * 10); a++) for (let o = Math.floor(box[2] * 10); o <= Math.floor(box[3] * 10); o++) {
    const arr = G.idx.get(a * 100000 + o + 50000); if (!arr) continue;
    for (const s of arr) if (G.stamp[s] !== stampNo) { G.stamp[s] = stampNo; out.push(s); }
  }
  return out;
}

const L = {}; for (const k of KINDS) L[k] = loadLines(k);
const geom = (k, lod) => lod >= 2 ? L[k].coarse : L[k].fine;

// K05's count ("either end on screen", 50 px) and the count the modules charge and draw by (seenSeg: cannot be ruled out)
const either = (G, s) => B.seen(G.lat[s], G.lon[s], 50) || B.seen(G.lat[s + 1], G.lon[s + 1], 50);
const touch = (G, s) => B.seenSeg(G.lat[s], G.lon[s], G.lat[s + 1], G.lon[s + 1], 50);

// one frame of the budget at this view and quality step; returns the caps
function frame(v, q) { B.quality(q); H.frame(v); B.screen(v, 0); return B.caps(v); }   // K05's model: flat ground, no hill allowance

// the three states for one view; `on` = voltages the visitor has switched on
function lineStates(v, q, on) {
  on = on || KINDS;
  const lod = v.lod, c = frame(v, q), want = {}, seen = {}, scr = {}, tch = {};
  for (const k of KINDS) {
    const G = geom(k, lod); want[k] = on.includes(k) ? segsIn(G, v.box) : [];
    seen[k] = new Set(); scr[k] = []; tch[k] = [];
    for (const s of want[k]) { if (either(G, s)) { seen[k].add(s); scr[k].push(s); } if (touch(G, s)) tch[k].push(s); }
  }
  const shown = (k, g) => { let n = 0; for (let i = 0; i < g; i++) if (seen[k].has(want[k][i])) n++; return n; };
  // today: pilot-grid.js as in the train 3 tree (lodKinds, SEG_CAP, P.budget.take per kind, 400 kV first)
  const lodKinds = lod >= 3 ? ['400', '275'] : lod === 2 ? ['400', '275', '132'] : KINDS, SEG_CAP = [14000, 10000, 7000, 5000][Math.min(3, lod)];
  let left = c.seg, total = 0; const today = {}, todayAsked = {};
  for (const k of KINDS) {
    todayAsked[k] = lodKinds.includes(k) && on.includes(k);
    let g = 0;
    if (todayAsked[k] && total < SEG_CAP) { g = want[k].length; if (total + g > SEG_CAP) g = Math.max(0, SEG_CAP - total); g = Math.min(g, left); left -= g; total += g; }
    today[k] = shown(k, g);
  }
  // wired: all four from the budget's kinds and thin lists, charged for the box, 400 kV first (66 kV has the reserve from lod 2)
  left = c.seg; const wired = {};
  for (const k of KINDS) {
    const w = want[k].length; let g;
    if (k === '66' && lod >= 2) { const a = Math.min(w, c.thinSeg); g = a + Math.min(w - a, left); left -= g - a; } else { g = Math.min(w, left); left -= g; }
    wired[k] = shown(k, g);
  }
  // law: charged for what is on screen, one ratio (K05's count, so its numbers can be read beside these)
  frame(v, q);
  const wants = {}; for (const k of KINDS) if (on.includes(k)) wants[k] = scr[k].length;
  const g = B.takeEven('grid', wants, {});
  // and with the count the modules draw by (a span crossing the screen with both ends off it is kept)
  frame(v, q);
  const wants2 = {}; for (const k of KINDS) if (on.includes(k)) wants2[k] = tch[k].length;
  const g2 = B.takeEven('grid', wants2, {});
  const row = a => KINDS.map(k => a[k] || 0);
  return { lod, q, pool: c.seg, reserve: c.thinSeg, box: KINDS.map(k => want[k].length), onScreen: KINDS.map(k => scr[k].length),
    today: row(today), todayAsked: KINDS.map(k => todayAsked[k]), wired: row(wired), law: row(g), ratio: g.ratio, short: g.short,
    touch: KINDS.map(k => tch[k].length), lawTouch: row(g2), ratioTouch: g2.ratio, scr, tch };
}
// when the law's grant is short on the 450 m copy: what thinRuns leaves of each voltage (chords, runs kept, segments spanned)
const CHORD = new Int32Array(16384);
function thinDetail(r) {
  return KINDS.map((k, i) => {
    const G = geom(k, r.lod), segs = Int32Array.from(r.scr[k]).sort(), n = segs.length, grant = r.law[i];
    if (!n) return { k, on: 0, grant: 0, chords: 0, runs: 0, runsDrawn: 0, covered: 0, maxSkip: 0 };
    let runs = 0, ps = -2, po = -1; const runOf = new Map();
    for (const s of segs) { if (s !== ps + 1 || G.owner[s] !== po) runs++; runOf.set(s, runs); ps = s; po = G.owner[s]; }
    if (grant >= n) return { k, on: n, grant, chords: n, runs, runsDrawn: runs, covered: n, maxSkip: 0 };
    const c = B.thinRuns(segs, n, grant, G.owner, CHORD), drawnRuns = new Set(); let covered = 0, maxSkip = 0;
    for (let j = 0; j < c; j++) { drawnRuns.add(runOf.get(CHORD[j * 2])); covered += CHORD[j * 2 + 1] - CHORD[j * 2]; maxSkip = Math.max(maxSkip, CHORD[j * 2 + 1] - CHORD[j * 2] - 1); }
    return { k, on: n, grant, chords: c, runs, runsDrawn: drawnRuns.size, covered, maxSkip };
  });
}
const slim = r => { const o = Object.assign({}, r); if (r.short && r.lod >= 2) o.thin = thinDetail(r); delete o.scr; delete o.tch; return o; };

const out = { node: process.version };

// ---------------------------------------------------------------- M0 the law, M2 the cut (K05 results.txt)
{
  const sha = n => { const a = new Uint32Array(n); for (let i = 0; i < n; i++) a[i] = B.rank(i); return crypto.createHash('sha256').update(Buffer.from(a.buffer)).digest('hex').slice(0, 16); };
  out.parity = { rank8: Array.from({ length: 8 }, (_, i) => B.rank(i)), r5799: B.rank(5799), r54557: B.rank(54557), sha5800: sha(5800), sha54558: sha(54558), cuts: {} };
  for (const [n, caps] of [[5800, [80, 100, 150, 250, 300, 400, 500, 600, 2000]], [54558, [750, 1500, 3000, 4096, 6000, 8000, 10000, 12000, 15000, 16000, 20000]]]) {
    const r = new Uint32Array(n); for (let i = 0; i < n; i++) r[i] = B.rank(i);
    let prev = null, nested = true; const rows = [];
    for (const cap of caps) {
      const T = B.cut(n, cap, r), Tf = B.cut(n, cap, j => r[j]); let d = 0; const set = new Set();
      for (let i = 0; i < n; i++) if (r[i] < T) { d++; set.add(i); }
      if (prev) for (const i of prev) if (!set.has(i)) nested = false;
      prev = set; rows.push([cap, d - cap, T === Tf, T % 4194304 === 0]);
    }
    out.parity.cuts[n] = { rows, nested };
  }
}

// ---------------------------------------------------------------- line counts (M6 header)
out.lines = {}; for (const k of KINDS) out.lines[k] = { lines: L[k].nlines, vertices: L[k].fine.lat.length, segs: L[k].fine.segs, coarse: L[k].coarse.segs };

// ---------------------------------------------------------------- the owner's views (K05 section 2; wide132_check.py; window.py W6)
const P525 = [52.5, -1.5], LONDON = [51.5074, -0.1278], THORPE = [53.5886, -1.0906];
out.views = {};
// 13 km over 52.5, -1.5 and over London, on four headings, at the starting quality and at the lowest
out.views.km13 = [];
for (const [name, p] of [['52.5, -1.5', P525], ['London', LONDON]]) for (const hdg of [0, 90, 180, 270]) for (const q of [1, 3])
  out.views.km13.push(Object.assign({ name, hdg }, slim(lineStates(view(p[0], p[1], 13000, { hdg }), q))));
// 2,400 m over central London with all four voltages on; Thorpe Marsh (66 kV) at 300, 1,000 and 2,400 m
out.views.london2400 = [1, 3].map(q => slim(lineStates(view(LONDON[0], LONDON[1], 2400), q)));
out.views.thorpe = [];
for (const agl of [300, 1000, 2400]) for (const q of [1, 3]) out.views.thorpe.push(Object.assign({ agl }, slim(lineStates(view(THORPE[0], THORPE[1], agl), q))));
// 132 kV switched on and the default pair (the owner's switch state in addendum 22): 13 km over London, looking north
out.views.owner132 = [1, 3].map(q => slim(lineStates(view(LONDON[0], LONDON[1], 13311), q, ['400', '275', '132'])));

// K05's 21 views (wide132_check.py first table) and 28 views (measure.py M6): how often a switched-on voltage on screen gets nothing
{
  const P7 = [['52.5, -1.5', 52.5, -1.5], ['London', 51.5074, -0.1278], ['Manchester', 53.4808, -2.2426], ['Glasgow', 55.8642, -4.2518], ['Cardiff', 51.4816, -3.1791], ['Norwich', 52.6309, 1.2974], ['Inverness', 57.4778, -4.2247]];
  const miss = { today: { 1: 0, 3: 0 }, wired: { 1: 0, 3: 0 }, law: { 1: 0, 3: 0 }, lawTouch: { 1: 0, 3: 0 } }, rows = [];
  for (const [name, la, lo] of P7) for (const agl of [4000, 13000, 24000]) for (const q of [1, 3]) {
    const r = lineStates(view(la, lo, agl), q);
    for (const st of ['today', 'wired', 'law']) if (KINDS.some((k, i) => r.onScreen[i] > 0 && r[st][i] === 0)) miss[st][q]++;
    if (KINDS.some((k, i) => r.touch[i] > 0 && r.lawTouch[i] === 0)) miss.lawTouch[q]++;
    rows.push(Object.assign({ name, agl }, slim(r)));
  }
  out.views21 = { n: P7.length * 3, miss, rows };
  const P28 = [['London', 51.5074, -0.1278], ['Birmingham', 52.4862, -1.8904], ['Manchester', 53.4808, -2.2426], ['Glasgow', 55.8642, -4.2518], ['Norwich', 52.6309, 1.2974], ['Cardiff', 51.4816, -3.1791], ['Inverness', 57.4778, -4.2247]];
  const st = { 1: { spent: 0, lost: 0, drop: 0, fit: 0, lawDrop: 0, lawLost: 0 }, 3: { spent: 0, lost: 0, drop: 0, fit: 0, lawDrop: 0, lawLost: 0 } }, share = []; let nv = 0;
  for (const [name, la, lo] of P28) for (const agl of [300, 1500, 4000, 12000]) {
    let counted = false;
    for (const q of [1, 3]) {
      const r = lineStates(view(la, lo, agl), q), W = sum(r.box), S = sum(r.onScreen);
      if (!W) continue;
      if (!counted) { nv++; share.push(S / W); counted = true; }
      const s = st[q];
      s.spent += W > r.pool + r.reserve; s.lost += sum(r.wired) < S; s.drop += KINDS.some((k, i) => r.onScreen[i] > 0 && r.wired[i] === 0); s.fit += S <= r.pool + r.reserve;
      s.lawDrop += KINDS.some((k, i) => r.onScreen[i] > 0 && r.law[i] === 0); s.lawLost += sum(r.law) < S;
    }
  }
  share.sort((a, b) => a - b);
  out.views28 = { n: nv, q1: st[1], q3: st[3], shareMedian: share[Math.min(share.length - 1, Math.floor(share.length * 0.5))], shareMin: share[0], shareMax: share[share.length - 1] };
}

// ---------------------------------------------------------------- M6c a pool forced short: one ratio, thinned along the line
// London and Birmingham at 12,000 m: pools of everything on screen, 800 and 400. Chords from thinRuns.
out.thin = [];
{
  const chord = new Int32Array(8192);
  for (const [name, la, lo] of [['London', 51.5074, -0.1278], ['Birmingham', 52.4862, -1.8904]]) {
    const v = view(la, lo, 12000), r = lineStates(v, 1), S = sum(r.onScreen);
    for (const pool of [S, 800, 400]) {
      const wants = KINDS.map(k => r.scr[k].length), grants = new Int32Array(4), ratio = B.share(wants, 4, pool, grants), kinds = [];
      let drawn = 0;
      KINDS.forEach((k, i) => {
        const G = L[k].coarse, segs = Int32Array.from(r.scr[k]).sort(), n = segs.length;
        if (!n) { kinds.push({ k, on: 0 }); return; }
        const lineSet = new Set(); let runs = 0, ps = -2, po = -1;
        for (const s of segs) { lineSet.add(G.owner[s]); if (s !== ps + 1 || G.owner[s] !== po) runs++; ps = s; po = G.owner[s]; }
        const c = grants[i] >= n ? n : B.thinRuns(segs, n, grants[i], G.owner, chord), kept = new Set();
        let covered = 0, maxSkip = 0, whole = true;
        if (grants[i] >= n) { for (const s of segs) kept.add(G.owner[s]); covered = n; }
        else for (let j = 0; j < c; j++) { kept.add(G.owner[chord[j * 2]]); covered += chord[j * 2 + 1] - chord[j * 2]; maxSkip = Math.max(maxSkip, chord[j * 2 + 1] - chord[j * 2] - 1); if (G.owner[chord[j * 2]] !== G.owner[chord[j * 2 + 1]]) whole = false; }
        drawn += c;
        kinds.push({ k, on: n, grant: grants[i], chords: c, lines: lineSet.size, runs, linesDrawn: kept.size, covered, maxSkip, sameLine: whole });
      });
      out.thin.push({ name, pool, onScreen: S, ratio, drawn, kinds });
    }
  }
}

// ---------------------------------------------------------------- 300 km over 52.5, -1.5 (wide132_check.py last table)
// camera as the core sets it there: pitched 1.25 rad down, focal length x (1 - 0.28 x (300 km - 100 km) / 600 km)
{
  const v = view(52.5, -1.5, 300000, { pitch: -1.25, fk: 1 - 0.28 * (300000 - 100000) / 600000 });
  const SN = {}; for (const k of KINDS) { SN[k] = {}; for (const m of [2500, 5000, 7000, 10000, 14000, 20000]) SN[k][m] = B.snap(L[k].parts, m, { geojson: true }); }
  out.snapAll = {}; for (const k of KINDS) { out.snapAll[k] = {}; for (const m of [2500, 5000, 7000, 10000, 14000, 20000]) out.snapAll[k][m] = SN[k][m].length / 4; }
  const count = (a, f) => { let n = 0; for (let i = 0; i < a.length; i += 4) if (f(a, i)) n++; return n; };
  const eitherS = (a, i) => B.seen(a[i], a[i + 1], 50) || B.seen(a[i + 2], a[i + 3], 50), touchS = (a, i) => B.seenSeg(a[i], a[i + 1], a[i + 2], a[i + 3], 50);
  // the ladder at this height: the budget's own grids first (2.5 km, 10 km), then coarser, thin strokes two steps coarser
  const RUNGS = [[2500, 10000], [5000, 10000], [7000, 14000], [10000, 20000], [20000, 20000]];
  out.km300 = { lod: v.lod, rungs: RUNGS, steps: [] };
  for (const [q, label] of [[1, 'starting quality'], [2, 'second step'], [3, 'lowest quality']]) {
    const c = frame(v, q), on = RUNGS.map(([mf, mt]) => [count(SN['400'][mf], eitherS), count(SN['275'][mf], eitherS), count(SN['132'][mt], eitherS), count(SN['66'][mt], eitherS)]);
    const onT = RUNGS.map(([mf, mt]) => [count(SN['400'][mf], touchS), count(SN['275'][mf], touchS), count(SN['132'][mt], touchS), count(SN['66'][mt], touchS)]);
    // wired, with the pool charged 400 kV first (what K05 warns against): 400 and 275 by take, 132 and 66 by takeThin
    frame(v, q); const w0 = on[0], wired = [B.take('zoom-wide', w0[0]), B.take('zoom-wide', w0[1]), B.takeThin('zoom-thin-132', w0[2]), B.takeThin('zoom-thin-66', w0[3])];
    // law: the finest rung on which all four fit, then one takeEven
    frame(v, q); const rung = B.fit(on.map(sum), RUNGS.length, B.left()), g = B.takeEven('zoom-wide', { '400': on[rung][0], '275': on[rung][1], '132': on[rung][2], '66': on[rung][3] }, {});
    frame(v, q); const rungT = B.fit(onT.map(sum), RUNGS.length, B.left()), gT = B.takeEven('zoom-wide', { '400': onT[rungT][0], '275': onT[rungT][1], '132': onT[rungT][2], '66': onT[rungT][3] }, {});
    // and what one ratio gives if the geometry is NOT stepped (the frame in between)
    frame(v, q); const g0 = B.takeEven('zoom-wide', { '400': w0[0], '275': w0[1], '132': w0[2], '66': w0[3] }, {});
    out.km300.steps.push({ q, label, pool: c.seg, reserve: c.thinSeg, onScreen: on[0], wired, rung, grids: RUNGS[rung], law: KINDS.map(k => g[k]), lawOn: on[rung], ratio: g.ratio,
      noStep: KINDS.map(k => g0[k]), noStepRatio: g0.ratio, touch: onT[0], rungTouch: rungT, lawTouch: KINDS.map(k => gT[k]), lawTouchOn: onT[rungT] });
  }
}

// ---------------------------------------------------------------- the data box and the horizon (relay 1930)
// Below 25 km the grid module gathers nothing beyond its data box (pilot-grid.js clampBox: about 100 km round the
// camera). Pitched 28 degrees the horizon is on screen, so lines stop short of it. Counted here: the screen row where
// the box ends against the row of the horizon, and what lies on screen beyond the box as far as the earth's own
// horizon (sqrt(2 x 6,371 km x height)), on the 450 m copy and on two of the ladder's grids.
{
  const SNF = {}; for (const k of KINDS) { SNF[k] = {}; for (const m of [2500, 5000]) SNF[k][m] = B.snap(L[k].parts, m, { geojson: true }); }
  out.horizon = [];
  for (const [name, la, lo] of [['52.5, -1.5', 52.5, -1.5], ['London', 51.5074, -0.1278]]) for (const agl of [6000, 13000, 24000]) {
    const v = view(la, lo, agl), c = frame(v, 1), edgeM = (v.box[1] - la) * 111320, farM = Math.sqrt(2 * 6371000 * agl);
    const row = d => Math.round(SH / 2 - v.f * Math.tan(-v.cam.pitch - Math.atan2(agl, d)));
    const inBox = [], beyond = [], grid25 = [], grid5 = [];
    for (const k of KINDS) {
      const G = L[k].coarse, box = segsIn(G, v.box); let nb = 0, ny = 0;
      for (const s of box) if (touch(G, s)) nb++;
      for (let s = 0; s < G.lat.length - 1; s++) if (G.owner[s] === G.owner[s + 1] && G.stamp[s] !== stampNo && touch(G, s) && approxM(la, lo, G.lat[s], G.lon[s]) <= farM) ny++;
      inBox.push(nb); beyond.push(ny);
      for (const [m, arr] of [[2500, grid25], [5000, grid5]]) {
        const a = SNF[k][m]; let n = 0;
        for (let i = 0; i < a.length; i += 4) if (!inBox2(v, a[i], a[i + 1]) && !inBox2(v, a[i + 2], a[i + 3]) && B.seenSeg(a[i], a[i + 1], a[i + 2], a[i + 3], 50) && approxM(la, lo, a[i], a[i + 1]) <= farM) n++;
        arr.push(n);
      }
    }
    out.horizon.push({ name, agl, pool: c.seg + c.thinSeg, boxEdgeKm: +(edgeM / 1000).toFixed(1), earthHorizonKm: Math.round(farM / 1000), horizonRow: row(1e12), boxEdgeRow: row(edgeM),
      emptyBandPx: row(edgeM) - row(1e12), inBox, beyond, beyond25: grid25, beyond5: grid5 });
  }
  function inBox2(v, a, o) { return v.box[0] <= a && a <= v.box[1] && v.box[2] <= o && o <= v.box[3]; }
}

// ---------------------------------------------------------------- substations: markers (M3, M3b), the class floor, M8
{
  const feats = JSON.parse(fs.readFileSync(path.join(REL, 'grid_substations.geojson'), 'utf8')).features.filter(f => f.geometry && f.geometry.type === 'Point');
  const clsOf = v => { let mx = 0; for (const t of String(v || '').replace(/[,:]/g, ';').split(';')) { const x = Number(t.trim()); if (t.trim() && x === x) mx = Math.max(mx, x); } return mx >= 350000 ? 400 : mx >= 200000 ? 275 : mx >= 100000 ? 132 : mx >= 50000 ? 66 : 33; };
  const N = feats.length, lat = new Float64Array(N), lon = new Float64Array(N), cls = new Int32Array(N), cix = new Int32Array(N);
  feats.forEach((f, i) => { lat[i] = f.geometry.coordinates[1]; lon[i] = f.geometry.coordinates[0]; cls[i] = clsOf((f.properties || {}).voltage); cix[i] = CLASSES.indexOf(cls[i]); });
  const byClass = idx => CLASSES.map(c => idx.filter(i => cls[i] === c).length);
  out.subs = { n: N, classes: byClass(Array.from({ length: N }, (_, i) => i)), idsAreRows: feats.every((f, i) => f.id === 'grid_substations:' + i) };
  const floor = new Int32Array(5);
  // the law for markers: rank under the cut read from the candidates, with the class floor
  const evenPoints = (cand, cap) => {
    const T = B.cutFloor(cand.length, cap, j => B.rank(cand[j]), j => cix[cand[j]], floor), keep = [];
    let floors = 0;
    cand.forEach((i, j) => { if (B.rank(i) < T) keep.push(i); else if (floor[cix[i]] === j) { keep.push(i); floors++; } });
    return { keep, floors };
  };
  const PLACES = [['London', 51.5074, -0.1278], ['Birmingham', 52.4862, -1.8904], ['Manchester', 53.4808, -2.2426], ['Glasgow', 55.8642, -4.2518], ['Norwich', 52.6309, 1.2974], ['Cardiff', 51.4816, -3.1791], ['Inverness', 57.4778, -4.2247]];
  const NODES = [600, 500, 400, 300, 250, 150], SUBMIN = [33, 66, 132, 275];   // SUBMIN: pilot-grid.js subMinCls in the train 3 tree
  let nv = 0, hidToday = 0, hidLaw = 0, over = 0; const rows = [];
  for (const [name, la, lo] of PLACES) for (const agl of [300, 1500, 4000, 12000]) {
    const v = view(la, lo, agl); frame(v, 1);
    const cand = []; for (let i = 0; i < N; i++) if (inBox(v, lat[i], lon[i]) && B.seen(lat[i], lon[i], 20)) cand.push(i);
    if (!cand.length) continue;
    const cap = NODES[v.lod], today = cand.filter(i => cls[i] >= SUBMIN[v.lod]).slice(0, cap), ev = evenPoints(cand, cap);   // today's sort is by class then distance; under the cap the set is the same
    const inview = byClass(cand), tc = byClass(today), ec = byClass(ev.keep);
    const ht = CLASSES.filter((c, k) => inview[k] && !tc[k]), he = CLASSES.filter((c, k) => inview[k] && !ec[k]);
    nv++; hidToday += ht.length > 0; hidLaw += he.length > 0; over += ev.keep.length > cap;
    rows.push({ name, agl, lod: v.lod, onScreen: cand.length, classes: inview, cap, today: tc, law: ec, noMarkerToday: ht, noMarkerLaw: he, floors: ev.floors });
  }
  out.markers = { views: nv, classHiddenToday: hidToday, classHiddenLaw: hidLaw, overCap: over, rows };
  // whole network on screen: caps of the region, national and jump tiers, and a cap under the number of classes
  const all = Array.from({ length: N }, (_, i) => i);
  out.markersAll = [250, 150, 80, 100, 500, 2000, 6, 3].map(cap => { const e = evenPoints(all, cap); return { cap, drawn: e.keep.length, classes: byClass(e.keep), floors: e.floors }; });
  // pick and pickFloor (the forms the modules call: ordinals in, positions out) choose exactly what cut and cutFloor choose
  {
    const keys = Int32Array.from(all), cl8 = Uint8Array.from(cix), o1 = new Int32Array(N); let same = true, sameFloor = true, asc = true;
    for (const cap of [3, 6, 80, 100, 150, 250, 500, 2000, 5799, 5800, 9000]) {
      const m = B.pick(keys, N, cap, o1), T = B.cut(N, cap, j => B.rank(j)), want = all.filter(i => B.rank(i) < T);
      if (m !== want.length || want.some((i, j) => o1[j] !== i) || m > cap) same = false;
      const mf = B.pickFloor(keys, cl8, N, cap, o1), e = evenPoints(all, cap).keep.slice().sort((x, y) => x - y);
      if (mf !== e.length || e.some((i, j) => o1[j] !== i) || mf > cap) sameFloor = false;
      for (let j = 1; j < mf; j++) if (o1[j] <= o1[j - 1]) asc = false;
    }
    // a filtered list: the ordinals are the rows, not the positions in the list
    const odd = all.filter(i => i % 3 === 1), ko = Int32Array.from(odd), m2 = B.pick(ko, odd.length, 200, o1), T2 = B.cut(odd.length, 200, j => B.rank(odd[j]));
    const rows = Array.from(o1.subarray(0, m2)).map(j => odd[j]);
    out.pick = { same, sameFloor, ascending: asc, filtered: m2 <= 200 && rows.every(i => B.rank(i) < T2) && rows.length === odd.filter(i => B.rank(i) < T2).length };
  }
  // a made-up crowd in which one class would vanish under a plain cut: 400 of one class and two single others
  {
    const cand = Array.from({ length: 400 }, (_, i) => i), cl = cand.map(i => i === 7 ? 0 : i === 300 ? 3 : 4), fl = new Int32Array(5);
    const T = B.cutFloor(400, 20, j => B.rank(cand[j]), j => cl[j], fl), keep = cand.filter((i, j) => B.rank(i) < T || fl[cl[j]] === j);
    const plainT = B.cut(400, 20, j => B.rank(cand[j])), plain = cand.filter(i => B.rank(i) < plainT);
    out.floorDemo = { cap: 20, drawn: keep.length, classes: [0, 3, 4].map(c => keep.filter(i => cl[i] === c).length), plainDrawn: plain.length, plainClasses: [0, 3, 4].map(c => plain.filter(i => cl[i] === c).length), floor: Array.from(fl) };
  }
  // M8: the Kuiper study's evenness measure (its measure.py cell() and evenness()), re-read under this cut
  out.cell = (la, lo, km) => Math.floor(lo * Math.cos(52.5 * RAD) * 111.32 / km) + ',' + Math.floor(la * 110.57 / km);
  out.evenness = (pla, plo, n, chosen, fineKm, coarseKm, minFull) => {
    const p = chosen.length / n, fullF = new Set(), selF = new Set(), fullC = new Map(), selC = new Map();
    for (let i = 0; i < n; i++) { fullF.add(out.cell(pla[i], plo[i], fineKm)); const c = out.cell(pla[i], plo[i], coarseKm); fullC.set(c, (fullC.get(c) || 0) + 1); }
    for (const i of chosen) { selF.add(out.cell(pla[i], plo[i], fineKm)); const c = out.cell(pla[i], plo[i], coarseKm); selC.set(c, (selC.get(c) || 0) + 1); }
    let zz = 0, nz = 0, empty = 0;
    for (const [c, f] of fullC) if (f >= minFull) { const z = ((selC.get(c) || 0) - p * f) / Math.sqrt(p * (1 - p) * f); zz += z * z; nz++; if (!selC.get(c)) empty++; }
    return { covered: selF.size / fullF.size, rms: nz ? Math.sqrt(zz / nz) : null, empty, cells: nz };
  };
  const rk = new Uint32Array(N); for (let i = 0; i < N; i++) rk[i] = B.rank(i);
  out.m8subs = [100, 500, 2000].map(cap => { const T = B.cut(N, cap, rk), ch = all.filter(i => rk[i] < T); return Object.assign({ cap, drawn: ch.length, classes: byClass(ch) }, out.evenness(lat, lon, N, ch, 25, 100, 20)); });
  out.subsData = { lat, lon, cls, N };
}

// ---------------------------------------------------------------- secondaries (window.py W3 and W4, near_check.py, M5, M8)
if (ZIP && fs.existsSync(ZIP)) {
  const buf = fs.readFileSync(ZIP), dv = new DataView(buf.buffer, buf.byteOffset, buf.byteLength);
  const start = 30 + dv.getUint16(26, true) + dv.getUint16(28, true), raw = zlib.inflateRawSync(buf.subarray(start, start + dv.getUint32(18, true)));
  const feats = JSON.parse(raw.toString('utf8')).features, sites = new Map();
  for (const f of feats) {   // as pilot-ukpn.js normalize(): one site a functional location, placed sites in site id order
    const id = f.properties.secondarysitefunctionallocation; let s = sites.get(id); if (!s) { s = { id, c: null }; sites.set(id, s); }
    if (f.geometry && f.geometry.type === 'Point') s.c = f.geometry.coordinates;
  }
  const placed = Array.from(sites.values()).filter(s => s.c).sort((a, b) => a.id < b.id ? -1 : a.id > b.id ? 1 : 0), U = placed.length;
  const ula = new Float64Array(U), ulo = new Float64Array(U), urk = new Uint32Array(U);
  placed.forEach((s, i) => { ulo[i] = s.c[0]; ula[i] = s.c[1]; urk[i] = B.rank(i); });
  out.ukpn = { sites: U, rows: feats.length };
  const allU = Array.from({ length: U }, (_, i) => i);
  // M8 and M5: whole footprint under caps
  let prev = null, nested = true;
  out.ukpn.m8 = [1500, 3000, 4096, 6000, 12000, 20000].map(cap => {
    const T = B.cut(U, cap, urk), ch = allU.filter(i => urk[i] < T), set = new Set(ch);
    if (prev) for (const i of prev) if (!set.has(i)) nested = false; prev = set;
    return Object.assign({ cap, drawn: ch.length }, out.evenness(ula, ulo, U, ch, 5, 20, 20));
  });
  out.ukpn.m8nested = nested;
  // W3: a 10 km square on central London, the whole window on screen at once
  const win = (la0, lo0, half) => { const dla = half * 1000 / 111320, dlo = half * 1000 / (111320 * Math.cos(la0 * RAD)); return { la0, lo0, dla, dlo,
    has: (la, lo) => Math.abs(la - la0) <= dla && Math.abs(lo - lo0) <= dlo,
    cell: (la, lo, k) => Math.min(k - 1, Math.floor((la - la0 + dla) / (2 * dla) * k)) + ',' + Math.min(k - 1, Math.floor((lo - lo0 + dlo) / (2 * dlo) * k)) }; };
  out.ukpn.windows = [];
  for (const [name, la0, lo0] of [['central London', 51.5074, -0.1278], ['Croydon', 51.3762, -0.0982], ['Thorpe Marsh', 53.5886, -1.0906]]) {
    const w = win(la0, lo0, 5), sec = allU.filter(i => w.has(ula[i], ulo[i]));
    const occ1 = new Set(sec.map(i => w.cell(ula[i], ulo[i], 10))), occ4 = new Set(sec.map(i => w.cell(ula[i], ulo[i], 40)));
    const d = new Map(sec.map(i => [i, approxM(la0, lo0, ula[i], ulo[i])])), near = sec.slice().sort((a, b) => d.get(a) - d.get(b)).slice(0, 1500);
    const row = { name, sites: sec.length, km1: occ1.size, m250: occ4.size, nearestReach: near.length ? Math.max(...near.map(i => d.get(i))) : 0,
      nearestKm1: new Set(near.map(i => w.cell(ula[i], ulo[i], 10))).size, caps: [] };
    let pv = null, nest = true;
    for (const cap of [1500, 3000, 4000, 6000, 8000]) {
      const T = B.cut(sec.length, cap, j => urk[sec[j]]), ev = sec.filter(i => urk[i] < T), set = new Set(ev);
      if (pv) for (const i of pv) if (!set.has(i)) nest = false; pv = set;
      row.caps.push({ cap, drawn: ev.length, km1: new Set(ev.map(i => w.cell(ula[i], ulo[i], 10))).size, m250: new Set(ev.map(i => w.cell(ula[i], ulo[i], 40))).size,
        words: B.words(sec.length, ev.length) });
    }
    row.nested = nest; out.ukpn.windows.push(row);
    // W4: flying inside the window, looking north from its centre: on screen, today's nearest 1,500, the law
    row.fly = [];
    for (const agl of [120, 300, 1000, 2400]) {
      const v = view(la0, lo0, agl); frame(v, 1);
      const scr = sec.filter(i => B.seen(ula[i], ulo[i], 10)), r = Math.max(500, Math.min(v.radius, 25000));
      const nearSet = new Set(sec.filter(i => d.get(i) <= r).sort((a, b) => d.get(a) - d.get(b)).slice(0, 1500)), shown = scr.filter(i => nearSet.has(i));
      const law = [1, 3].map(q => { const c = frame(v, q), cap = c.aggregate.secMax, T = B.cut(scr.length, cap, j => urk[scr[j]]); return { q, cap, drawn: scr.filter(i => urk[i] < T).length }; });
      row.fly.push({ agl, lod: v.lod, onScreen: scr.length, today: shown.length, todayReach: shown.length ? Math.max(...shown.map(i => d.get(i))) : 0, law });
    }
  }
  // near_check.py: the same from four places without the window limit (data box and screen)
  out.ukpn.near = [];
  for (const [name, la0, lo0] of [['London', 51.5074, -0.1278], ['Croydon', 51.3762, -0.0982], ['Norwich', 52.6309, 1.2974], ['Brighton', 50.8225, -0.1372]]) for (const agl of [300, 1500]) {
    const v = view(la0, lo0, agl), c = frame(v, 1), r = Math.max(500, Math.min(v.radius, 25000)), dist = i => approxM(la0, lo0, ula[i], ulo[i]);
    const within = allU.filter(i => dist(i) <= r).sort((a, b) => dist(a) - dist(b)), nearSet = new Set(within.slice(0, 1500));
    const scr = allU.filter(i => inBox(v, ula[i], ulo[i]) && B.seen(ula[i], ulo[i], 10)), shown = scr.filter(i => nearSet.has(i));
    const T = B.cut(scr.length, c.aggregate.secMax, j => urk[scr[j]]);
    out.ukpn.near.push({ name, agl, lod: v.lod, within: within.length, onScreen: scr.length, today: shown.length, cap: c.aggregate.secMax, law: scr.filter(i => urk[i] < T).length });
  }
  out.ukpnData = { ula, ulo, urk, U };
} else out.ukpn = null;

// ---------------------------------------------------------------- takeEven and share: properties on many made-up frames
{
  let seed = 20261206; const rnd = () => (seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296;
  let cases = 0, over = 0, zero = 0, far = 0, farBig = 0, booked = 0, poolOver = 0; const g = new Int32Array(8);
  for (let t = 0; t < 20000; t++) {
    const n = 1 + Math.floor(rnd() * 4), w = Array.from({ length: n }, () => rnd() < 0.15 ? 0 : Math.floor(Math.pow(rnd(), 3) * 3000) + (rnd() < 0.3 ? 1 : 0));
    const A = Math.floor(rnd() * 4500), ratio = B.share(w, n, A, g), W = sum(w), G = sum(Array.from(g.subarray(0, n))), m = w.filter(x => x > 0).length;
    cases++;
    if (G > A || G > W) over++;
    if (A >= m && w.some((x, i) => x > 0 && g[i] === 0)) zero++;
    if (W > A) for (let i = 0; i < n; i++) { const fair = w[i] * A / W, dv = Math.abs(g[i] - fair); if (fair >= 1 && dv > 1 && g[i] !== Math.max(...g.subarray(0, n))) far++; if (dv > n) farBig++; }
  }
  // booking: frameGiven() <= caps.seg, frameGiven() + frameThin() = granted, take and takeThin still work after it
  for (let t = 0; t < 2000; t++) {
    const lod = Math.floor(rnd() * 6), v = { lod, w: 390, h: 844, cam: { agl: 1000 } }, q = 1 + Math.floor(rnd() * 3), c = frame(v, q);
    const pre = rnd() < 0.3 ? B.take('x', Math.floor(rnd() * 2000)) : 0, wants = { '400': Math.floor(rnd() * 3000), '275': Math.floor(rnd() * 2000), '132': Math.floor(rnd() * 3000), '66': Math.floor(rnd() * 800) };
    const o = B.takeEven('grid', wants, {}), after = B.take('y', 50) + B.takeThin('z', 50);
    if (B.frameGiven() > c.seg) poolOver++;
    if (B.frameGiven() + B.frameThin() !== pre + o.given + after || o.given > c.seg + c.thinSeg - pre || B.left() < 0) booked++;
  }
  // the array form grants what the object form grants and books the same
  let formsDiffer = 0;
  for (let t = 0; t < 2000; t++) {
    const lod = Math.floor(rnd() * 6), v = { lod, w: 390, h: 844, cam: { agl: 1000 } }, q = 1 + Math.floor(rnd() * 3), w = [Math.floor(rnd() * 3000), Math.floor(rnd() * 2000), Math.floor(rnd() * 3000), Math.floor(rnd() * 800)];
    frame(v, q); const o = B.takeEven('grid', { '66': w[3], '132': w[2], '400': w[0], '275': w[1] }, {}), a1 = [B.frameGiven(), B.frameThin(), B.left()];
    frame(v, q); const gg = new Int32Array(4), tot = B.takeEvenN('grid', w, 4, gg), a2 = [B.frameGiven(), B.frameThin(), B.left()];
    if (tot !== o.given || KINDS.some((k, i) => o[k] !== gg[i]) || a1.join() !== a2.join()) formsDiffer++;
  }
  // fewer places than kinds: the highest voltages keep theirs, whatever the key order
  frame({ lod: 3, w: 390, h: 844, cam: { agl: 13000 } }, 1); B.take('x', 3000); B.takeThin('x', 998);
  const tiny = B.takeEven('grid', { '66': 500, '132': 900, '275': 400, '400': 450 }, {});
  out.share = { cases, over, zero, far, farBig, booked, poolOver, formsDiffer, tiny: KINDS.map(k => tiny[k]), tinyLeft: B.left(),
    half: (() => { const w = [457, 211, 851, 5], gg = new Int32Array(4), r = B.share(w, 4, Math.floor(sum(w) / 2), gg); return { ratio: r, grants: Array.from(gg), fair: w.map(x => x * r) }; })() };
  out.fit = [B.fit([4743, 2848, 1939, 1300], 4, 4000), B.fit([4743, 2848, 1939, 1300], 4, 2000), B.fit([4743, 2848], 2, 100), B.fit([10], 1, 100)];
  out.steady = [B.steady('t', true), B.steady('t', true), B.steady('t', false), B.steady('t', true)];
  out.words = [B.words(4445, 2997), B.words(4445, 4445), B.words(566, 0), B.words(2570, 1997, 'sections'), B.words(0, 0)];
  B.even('ukpn', 4445, 2997); B.even('grid-132', 369, 369);
  out.stats = B.stats().even; out.evenText = [B.evenText('ukpn'), B.evenText('grid-132'), B.evenText('nobody')];
  // the screen test with no camera says "on screen" (today's behaviour: the box is charged), and comes back with one
  B.screen({}); out.noCamera = [B.seen(0, 0, 0), B.seenSeg(0, 0, 1, 1, 0)];
  // hills: the live default widens every margin by what 60 m of ground can move a point at that height
  out.relief = [];
  for (const [la, lo, agl] of [[52.5, -1.5, 13000], [51.5074, -0.1278, 2400], [53.5886, -1.0906, 300], [51.5074, -0.1278, 120]]) {
    const v = view(la, lo, agl), cnt = () => sum(KINDS.map(k => { const G = geom(k, v.lod); return segsIn(G, v.box).filter(s => touch(G, s)).length; }));
    H.frame(v); B.screen(v, 0); const flat = cnt(); H.frame(v); const live = cnt(); B.screen(v, 300); const steep = cnt();
    // a point on ground 60 m higher than the level under the camera, at the distance where that matters most (as far as the camera is high)
    const d = agl, lat2 = la + d / 111320, sp = Math.sin(v.cam.pitch), cp = Math.cos(v.cam.pitch), y = (d * -sp + (-agl) * cp), z = d * cp + (-agl) * sp, y2 = (d * -sp + (-agl + 60) * cp), z2 = d * cp + (-agl + 60) * sp;
    out.relief.push({ agl, flat, live, steep, allowancePx: +(Math.min(250, v.f * 60 / Math.max(30, agl))).toFixed(1), movedPx: +Math.abs(y * v.f / z - y2 * v.f / z2).toFixed(1) });
  }
  B.screen(view(52.5, -1.5, 13000), 0);
  {
    const v = view(52.5, -1.5, 13000); B.screen(v, 0); const G = L['132'].coarse, n = G.lat.length, ll = new Float64Array(n * 2); let pt = 0, sg = 0, at = 0, cnt = 0;
    for (let i = 0; i < n; i++) { ll[i * 2] = G.lat[i]; ll[i * 2 + 1] = G.lon[i]; }
    for (let i = 0; i < n - 1; i++) {
      const a = B.seen(G.lat[i], G.lon[i], 50);
      if (a !== B.seenLL(ll, i, 50)) pt++; if (a !== B.seenAt(G.lat, G.lon, i, 50)) at++;
      if (B.seenSeg(G.lat[i], G.lon[i], G.lat[i + 1], G.lon[i + 1], 50) !== B.seenSegLL(ll, i, 50)) sg++;
      // anything with an end on screen is kept by the segment test (it only ever adds)
      if ((a || B.seen(G.lat[i + 1], G.lon[i + 1], 50)) && !B.seenSegLL(ll, i, 50)) cnt++;
    }
    out.arrayForms = { points: n, seenLL: pt, seenAt: at, seenSegLL: sg, endOnScreenButDropped: cnt };
  }
  B.screen(view(51.5, -0.1, 300), 0); out.hover = {
    ahead: B.seen(51.5 + 600 / 111320, -0.1, 0), behind: B.seen(51.5 - 600 / 111320, -0.1, 0),
    // a span 300 m ahead whose two ends are both off screen, left and right: one end on screen says no, seenSeg says yes
    crossEnds: [B.seen(51.5 + 300 / 111320, -0.1 - 0.01, 50), B.seen(51.5 + 300 / 111320, -0.1 + 0.01, 50)],
    cross: B.seenSeg(51.5 + 300 / 111320, -0.1 - 0.01, 51.5 + 300 / 111320, -0.1 + 0.01, 50),
    // a span from behind the camera to far ahead: kept; a span wholly behind: not
    through: B.seenSeg(51.5 - 500 / 111320, -0.1, 51.5 + 2000 / 111320, -0.1, 50), wholeBehind: B.seenSeg(51.5 - 500 / 111320, -0.1, 51.5 - 900 / 111320, -0.1, 50),
    offLeft: B.seenSeg(51.5 + 300 / 111320, -0.1 - 0.02, 51.5 + 900 / 111320, -0.1 - 0.03, 50) };
}

// ---------------------------------------------------------------- frame cost and allocation of the law (this host, not a phone)
if (BENCH) {
  const v8 = require('v8'), gc = global.gc || (() => {}), bench = {};
  const time = (name, reps, fn) => { for (let i = 0; i < Math.min(reps, 50); i++) fn(i); const t0 = process.hrtime.bigint(); let x = 0; for (let i = 0; i < reps; i++) x += fn(i); const ms = Number(process.hrtime.bigint() - t0) / 1e6 / reps; bench[name] = { ms: +ms.toFixed(5), reps, check: x }; };
  // bytes of heap a call leaves behind, counted while no collection runs (0 = nothing allocated); what the
  // measuring itself leaves (an empty run) is taken off
  const heapRun = (reps, fn) => {
    gc(); const prof = new v8.GCProfiler(); prof.start(); const h0 = process.memoryUsage().heapUsed; let x = 0;
    for (let i = 0; i < reps; i++) x += fn(i);
    const h1 = process.memoryUsage().heapUsed, st = prof.stop();
    return st.statistics.length ? null : h1 - h0;
  };
  let idle = Infinity; for (let tr = 0; tr < 5; tr++) { const d = heapRun(0, () => 0); if (d != null) idle = Math.min(idle, d); }
  if (idle === Infinity) idle = 0;
  const alloc = (name, reps, fn) => {
    for (let i = 0; i < Math.min(3000, reps * 3); i++) fn(i);
    let best = Infinity;
    for (let tr = 0; tr < 3; tr++) { const d = heapRun(reps, fn); if (d != null) best = Math.min(best, Math.max(0, d - idle) / reps); }
    bench[name + ' bytes/call'] = best === Infinity ? 'not measured (a collection ran each time)' : +best.toFixed(2);
  };
  const v13 = view(52.5, -1.5, 13000), CO = {}; for (const k of KINDS) CO[k] = L[k].coarse;
  frame(v13, 1);
  const boxSegs = {}; for (const k of KINDS) boxSegs[k] = Int32Array.from(segsIn(CO[k], v13.box));
  const nBox = sum(KINDS.map(k => boxSegs[k].length)), keepBuf = {}; for (const k of KINDS) keepBuf[k] = new Int32Array(boxSegs[k].length);
  // 1. the on-screen charge at 13 km over 52.5, -1.5: every segment in the data box, all four voltages, on the
  //    module's own layout (one Float32Array [lat, lon, ...] a voltage)
  const LL = {}; for (const k of KINDS) { const G = CO[k], a = new Float32Array(G.lat.length * 2); for (let i = 0; i < G.lat.length; i++) { a[i * 2] = G.lat[i]; a[i * 2 + 1] = G.lon[i]; } LL[k] = a; }
  const chargeLL = () => { let n = 0; for (let q = 0; q < 4; q++) { const k = KINDS[q], a = boxSegs[k], ll = LL[k], kb = keepBuf[k]; let m = 0; for (let i = 0; i < a.length; i++) { const s = a[i]; if (B.seenSegLL(ll, s, 50)) kb[m++] = s; } n += m; } return n; };
  time('seenSegLL over the 13 km data box (' + nBox + ' segments)', 200, chargeLL); alloc('seenSegLL over the 13 km data box', 200, chargeLL);
  const chargeNum = () => { let n = 0; for (let q = 0; q < 4; q++) { const k = KINDS[q], a = boxSegs[k], ll = LL[k]; for (let i = 0; i < a.length; i++) { const s = a[i]; n += B.seenSeg(ll[s * 2], ll[s * 2 + 1], ll[s * 2 + 2], ll[s * 2 + 3], 50); } } return n; };
  time('seenSeg (number form) over the same', 100, chargeNum); alloc('seenSeg (number form) over the same', 100, chargeNum);
  // 2. takeEven for four voltages: the frame reset (the governor's own promise) is measured alone and taken off
  const wants = { '400': 496, '275': 489, '132': 1019, '66': 566 }, grants = {}; B.takeEven('grid', wants, grants);
  const te = () => { H.emit('frame', { dt: 0.016 }); B.caps(v13); return B.takeEven('grid', wants, grants).given; };
  const reset = () => { H.emit('frame', { dt: 0.016 }); B.caps(v13); return 1; };
  time('takeEven, four voltages (with the frame reset)', 50000, te); time('the frame reset alone', 50000, reset);
  alloc('takeEven (object form) with the frame reset', 1500, te); alloc('the frame reset alone', 1500, reset);
  const wN = Int32Array.from([496, 489, 1019, 566]), gN = new Int32Array(4);
  const teN = () => { H.emit('frame', { dt: 0.016 }); B.caps(v13); return B.takeEvenN('grid', wN, 4, gN); };
  time('takeEvenN, four voltages (with the frame reset)', 50000, teN); alloc('takeEvenN (array form) with the frame reset', 1500, teN);
  const w4 = Int32Array.from([496, 489, 1019, 566]), g4 = new Int32Array(4); let sk = 0;
  const sh = () => { B.share(w4, 4, 1500 + (sk++ & 1023), g4); return g4[2]; };
  time('share, four voltages', 500000, sh); alloc('share', 100000, sh);
  // 3. thinRuns: 132 kV on screen at 13 km, grant at 0.78 of it
  frame(v13, 1); const s132 = Int32Array.from(segsIn(CO['132'], v13.box).filter(s => either(CO['132'], s))).sort(), chordBuf = new Int32Array(s132.length * 2), own = CO['132'].owner;
  const tr = () => B.thinRuns(s132, s132.length, Math.floor(s132.length * 0.778), own, chordBuf);
  time('thinRuns over ' + s132.length + ' segments of 132 kV', 5000, tr); alloc('thinRuns', 3000, tr);
  // 4. substations: on screen and the cut with the class floor (the forms the marker hunk calls), and the threshold forms
  const S = out.subsData, keys = new Int32Array(S.N), cidx = new Uint8Array(S.N), crk = new Uint32Array(S.N), fl = new Int32Array(5), pos = new Int32Array(S.N);
  for (let i = 0; i < S.N; i++) { keys[i] = i; cidx[i] = CLASSES.indexOf(S.cls[i]); crk[i] = B.rank(i); }
  const pf = () => B.pickFloor(keys, cidx, S.N, 250, pos); time('pickFloor over 5,800 substations', 5000, pf); alloc('pickFloor', 3000, pf);
  const cf = () => { const T = B.cutFloor(S.N, 250, crk, cidx, fl); let n = 0; for (let i = 0; i < S.N; i++) if (crk[i] < T || fl[cidx[i]] === i) n++; return n; };
  time('cutFloor (threshold form) and filter over 5,800 substations', 5000, cf); alloc('cutFloor (threshold form)', 3000, cf);
  B.screen(v13);
  const subScreen = () => { let n = 0; for (let i = 0; i < S.N; i++) n += B.seenAt(S.lat, S.lon, i, 20); return n; };
  time('seenAt over 5,800 substations', 5000, subScreen); alloc('seenAt', 3000, subScreen);
  // 5. every UKPN site: the cut (K05 parity.mjs measured 0.139 ms for cut and filter on this host) and the screen test
  if (out.ukpnData) {
    const D = out.ukpnData, uk = new Int32Array(D.U), up = new Int32Array(D.U); for (let i = 0; i < D.U; i++) uk[i] = i; let kk = 0;
    const pk = () => B.pick(uk, D.U, 10000 + (kk++ % 400), up); time('pick over 54,558 secondaries', 600, pk); alloc('pick', 300, pk);
    const cu = () => { const T = B.cut(D.U, 10000 + (kk++ % 400), D.urk); let n = 0; for (let i = 0; i < D.U; i++) if (D.urk[i] < T) n++; return n; };
    time('cut (threshold form) and filter over 54,558 secondaries', 600, cu); alloc('cut (threshold form)', 300, cu);
    B.screen(view(51.5074, -0.1278, 2400));
    const us = () => { let n = 0; for (let i = 0; i < D.U; i++) n += B.seenAt(D.ula, D.ulo, i, 10); return n; };
    time('seenAt over 54,558 secondaries', 300, us); alloc('seenAt over 54,558 secondaries', 150, us);
  }
  // 6. rank and the sentence
  const rk = i => B.rank(i); time('rank', 500000, rk);
  const ev = i => B.even('ukpn', 4445, 2997 + (i & 1)); time('even', 500000, ev); alloc('even', 100000, ev);
  out.bench = bench;
}

delete out.subsData; delete out.ukpnData; delete out.cell; delete out.evenness;
process.stdout.write(JSON.stringify(out));
