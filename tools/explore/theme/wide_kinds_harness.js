/* No-browser harness for test_pilot_wide_kinds.py (WIDE-132, B11): runs pilot-budget.js, pilot-grid.js and
   pilot-zoomout.js in node with a small PILOT stub and a recording 2D context, and reports, per level of detail and
   per voltage, how many segments were stroked in that voltage's colour. It never draws pixels; the browser test asserts
   on real ink. Usage: node wide_kinds_harness.js <theme dir> <grid js> <ga data dir> <scenario json>
   scenario: { on: {400:true,...}, levels: [{lod, agl, lat, lon}], quality: 0..3, repeat: n }
   Apache-2.0. */
'use strict';
const fs = require('fs'), path = require('path');
const [THEME, GRID_JS, GA, SCEN] = process.argv.slice(2);
const sc = JSON.parse(SCEN);
const H = { layers: [], on: {}, frames: [], ready: [] };
const store = { 'p-grid-on': JSON.stringify(sc.on || {}) };
global.localStorage = { getItem: k => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); } };
global.performance = { now: () => Number(process.hrtime.bigint()) / 1e6 };
const rad = Math.PI / 180, R = 6378137, LAT0 = 54, LON0 = -2;
const P = {
  module() {}, esc: s => String(s), note() {}, hud() {}, key() {}, label() { return false },
  addLayer(l) { H.layers.push(l); H.layers.sort((a, b) => (a.order || 0) - (b.order || 0)); return l; },
  layers() { return H.layers; }, layer(id) { return H.layers.find(l => l.id === id) || null; },
  setLayerVisible(id, v) { const l = P.layer(id); if (l) l.visible = !!v; },
  on(n, f) { (H.on[n] = H.on[n] || []).push(f); }, emit(n, d) { (H.on[n] || []).forEach(f => f(d)); },
  onFrame(f) { H.frames.push(f); }, ready(f) { H.ready.push(f); },
  panel() { return null; }, dist(a, b, c, d) { const x = (d - b) * Math.cos((a + c) / 2 * rad) * 111320, y = (c - a) * 111320; return Math.hypot(x, y); },
  fromLatLon(la, lo) { return [(lo - LON0) * rad * R * Math.cos(LAT0 * rad), (la - LAT0) * rad * R]; },
  data: { GA: 'https://gridatlas.example/', fetchJSON(url) { H.fetched = (H.fetched || []).concat([path.basename(url)]); const f = path.join(GA, path.basename(url)); return fs.existsSync(f) ? Promise.resolve(JSON.parse(fs.readFileSync(f, 'utf8'))) : Promise.reject(new Error('no file')); } }
};
global.window = { PILOT: P, innerWidth: 390, innerHeight: 844, devicePixelRatio: 3, addEventListener() {}, requestIdleCallback: null };
global.document = { getElementById: () => null, querySelector: () => null, querySelectorAll: () => [], body: { contains: () => false }, addEventListener() {}, createElement: () => ({ setAttribute() {}, appendChild() {} }) };
global.location = { search: '', hash: '', href: 'http://127.0.0.1/pilot/index.html' };
global.window.location = global.location;
function load(f) { new Function('window', 'document', 'location', fs.readFileSync(f, 'utf8'))(global.window, global.document, global.location); }
load(path.join(THEME, 'pilot-budget.js'));
load(GRID_JS);
try { const n0 = H.layers.slice(); load(path.join(THEME, 'pilot-lines3d.js')); if (P.lines3d) P.lines3d.active = () => false; H.layers = H.layers.filter(l => n0.includes(l)); /* colour table only: its own layers and strokes use Path2D */ } catch (e) { process.stderr.write('lines3d not loaded: ' + e.message + '\n'); }
load(path.join(THEME, 'pilot-zoomout.js'));
// a top-down camera: F px per (distance), centred on lat/lon
function view(o) {
  const w = 390, h = 844, F = 450, k = F / o.agl, cx = (o.lon - LON0) * rad * R * Math.cos(LAT0 * rad), cy = (o.lat - LAT0) * rad * R;
  const halfW = w / 2 / k, halfH = h / 2 / k, dLat = halfH / 111320, dLon = halfW / (111320 * Math.cos(o.lat * rad));
  const xyz = (x, y) => ({ x: w / 2 + (x - cx) * k, y: h / 2 - (y - cy) * k, d: o.agl });
  const box = { s: o.lat - dLat, n: o.lat + dLat, w: o.lon - dLon, e: o.lon + dLon };
  // o.wideKm: the screen's ground box as the core's wideBox gives it for a pitched camera (half-size in km), with the
  // core's data box (makeView: R = min(80 km, 2.5 km + 6 x height)) so the pool is charged as in the real page
  let wide = box, bbox = box;
  if (o.wideKm) {
    const hw = o.wideKm * 1000, R = Math.min(80000, 2500 + o.agl * 6);
    wide = { s: o.lat - hw / 111320, n: o.lat + hw / 111320, w: o.lon - hw / (111320 * Math.cos(o.lat * rad)), e: o.lon + hw / (111320 * Math.cos(o.lat * rad)) };
    bbox = { s: o.lat - R / 111320, n: o.lat + R / 111320, w: o.lon - R / (111320 * Math.cos(o.lat * rad)), e: o.lon + R / (111320 * Math.cos(o.lat * rad)) };
  }
  return { w, h, f: F, lod: o.lod, cam: { lat: o.lat, lon: o.lon, agl: o.agl, alt: o.agl, hdg: 0, pitch: -Math.PI / 2 + 1e-3 }, bbox, wide, radius: halfH, mode: 'sat',
           project: (la, lo) => { const q = P.fromLatLon(la, lo); return xyz(q[0], q[1]); }, projectXYZ: (x, y) => xyz(x, y), line() {} };
}
// recording context: one record per stroke() with the colour, alpha, width and the number of lineTo since beginPath
function ctx() {
  const rec = []; let n = 0; const st = [];
  const g = { strokeStyle: '#000', fillStyle: '#000', lineWidth: 1, globalAlpha: 1, lineCap: '', lineJoin: '', font: '', textBaseline: '',
    beginPath() { n = 0; }, moveTo() {}, lineTo() { n++; }, rect() {}, arc() {}, closePath() {}, fill() {}, fillRect() {}, fillText() {},
    measureText: t => ({ width: String(t).length * 6 }), setLineDash() {},
    stroke() { rec.push({ col: String(g.strokeStyle).toLowerCase(), a: g.globalAlpha, w: g.lineWidth, n }); },
    save() { st.push([g.strokeStyle, g.globalAlpha, g.lineWidth]); }, restore() { const s = st.pop(); if (s) [g.strokeStyle, g.globalAlpha, g.lineWidth] = s; } };
  return { g, rec };
}
function frame(v, g) { P.emit('frame', { dt: 0.016 }); H.layers.forEach(l => { if (l.visible === false || !l.draw) return; if (v.lod >= 4 && !l.wide && !l.coversGrid && !(l.maxLod >= v.lod)) return; l.draw(g, v, 0); }); H.frames.forEach(f => f()); }
const tick = () => new Promise(r => setTimeout(r, 0));
(async () => {
  H.ready.forEach(f => f());
  P.emit('ready');
  const grid = P.layer('grid'), api = grid && grid._api;
  const colOf = k => (api && api.col ? api.col(k) : null) || ({ 400: '#4080ff', 275: '#ff4d4d', 132: '#33e666', 66: '#ffab2e' })[k];
  // paint frames (the budget's fetch gate releases 132 / 66 kV after the first painted frame) until every switched-on
  // layer is loaded, or 15 s
  const v0 = view(sc.levels[0]), t0 = Date.now();
  const loaded = () => !api || ['400', '275', '132', '66', 'subs'].every(k => !sc.on[k] || ['ready', 'failed'].includes(api.state[k].state));
  while (!loaded() && Date.now() - t0 < 15000) { frame(v0, ctx().g); await new Promise(r => setTimeout(r, 50)); }
  if (sc.quality != null && P.budget.quality) P.budget.quality(sc.quality);
  const out = { levels: [], fetched: [], gridHasCaps: false, notes: {} };
  P.on('zoomout:thin', d => { out.notes[d.kind] = d.text; });
  // first painted frame, then let the packs and the zoomout loads finish
  for (const L of sc.levels) {
    const v = view(L);
    for (let i = 0; i < 40; i++) { const c = ctx(); frame(v, c.g); await tick(); }
    const ms = []; let rec = [];
    for (let i = 0; i < (sc.repeat || 5); i++) { const c = ctx(); const t = performance.now(); frame(v, c.g); ms.push(performance.now() - t); rec = c.rec; await tick(); }
    const by = {};
    for (const k of ['400', '275', '132', '66']) {
      const col = String(colOf(k)).toLowerCase();
      const hits = rec.filter(r => r.col === col);
      by[k] = { strokes: hits.length, segs: hits.reduce((a, r) => a + r.n, 0), thin: hits.some(r => r.w <= 1.01 && r.a < 1) };
    }
    ms.sort((a, b) => a - b);
    const gl = P.layer('grid');
    out.levels.push({ lod: L.lod, agl: L.agl, kv: by, gridDrawn: gl ? gl._drawnSegs : null, caps: (({ kinds, thin, seg, thinSeg }) => ({ kinds, thin, seg, thinSeg }))(P.budget.caps(v)),
                      zoom: P.zoomout ? P.zoomout.stats().thin : null, msMedian: +ms[ms.length >> 1].toFixed(2), notes: JSON.parse(JSON.stringify(out.notes)) });
  }
  out.fetched = H.fetched || [];
  process.stdout.write(JSON.stringify(out));
})().catch(e => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
