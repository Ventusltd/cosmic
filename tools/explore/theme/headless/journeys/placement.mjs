// Journey TF2 (orders/VR-1.md, owner addendum 59, part A: "a near virtual-reality model of the grid superimposed on
// satellite data"): placement accuracy in the model. At five sites (Thorpe Marsh, Cleve Hill, Bicker Fen, Abham, Beauly)
// in the 10.24 km window round the substation, what Drone View draws is set against the files the page reads
// (GridAtlas atlas-v9 lines and substations; the REPD source the tree reads):
//   SUBS     each substation marker is centred on its own file point (within 1 px of the page's projection of it)
//   LINES    every vertex the grid layer strokes at 300 m and 1 km lies on a vertex of the file's own voltage (1 px)
//   PYLONS   every pylon of the window stands on a mapped point of a section of its own voltage in the file (0.5 m),
//            never on a substation's own point (where the line lands), and carries the highest voltage of the
//            sections through that point; the window's mapped points that carry none are counted by the plan's reasons
//   REPD     each pin is centred on its project's point in the source (1 px)
//   ROUTE    from 2.5 to 8 km up, where the grid draws its simplified copy, every stroked line stays within 20 m of the
//            mapped route of its voltage (sampled at a quarter, half and three quarters of each stroke); from 25 km up,
//            where the whole-network layer draws, within 1.5 px at 26 and 80 km and 3.5 px at 160 km (Thorpe Marsh
//            and Beauly)
//   ON LINE  every pylon standing on screen is within 3 px of a stroke of its own voltage's line, at 600 m, 1.5, 2.5 and
//            4 km straight down and 2.5 km looking ahead: the pylons and their conductors are on the line the screen draws
// Heights: 300 m, 1 km and 2.5 km straight down, and 600 m looking ahead at 30 degrees below the horizon.
// Frame rates: 60 a second, 20, and an uneven gap of 0 to 120 ms (a fixed sequence).
// Before and after: ROUTE is red on train/4c-pre 62f03fb (the 450 m copy: up to 154 m off; the whole-network copies with
// a vertex every 1.5 or 6 km: 7 to 10 px off at 26 km). pkg/TF2-3 makes the 25 km+ part green (pilot-zoomout.js); the
// 2.5 to 8 km part reads xfail until pkg/TF2-2's grid copy is in (it changes the segment counts K05's study pinned). ON LINE: pkg/ART-1 5525c43 (pylons to 6 km) is red on ON LINE at all five sites (39 reds: up to 25.6 px, about
// 120 m, at 2.5 km, where the grid strokes its 450 m copy); pkg/ART-1 1a87786 (pylons below level of detail 2) is green.
// Not proved here: terrain (the harness has none, so every height above ground is 0 m), pixels, the satellite tiles'
// own registration. Run: node tools/explore/theme/headless/journeys/placement.mjs (PILOT_THEME=<tree>/tools/explore/theme;
// GA_MIRROR, PN_CLONE, TF2_SITES=thorpe,cleve, TF2_RATES=60,20,uneven, TF2_OUT=<folder>)
// Lane TF2. Apache-2.0. Data: OpenStreetMap contributors (ODbL) via GridAtlas atlas-v9; REPD (DESNZ, OGL).
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const HL = [process.env.PILOT_HEADLESS, path.resolve(HERE, '..'), process.env.CI_A2_DIR, '/tmp/vk/build/A2/headless']
  .filter(Boolean).map(d => path.resolve(d)).find(d => fs.existsSync(path.join(d, 'pilot-headless.mjs')));
if (!HL) { console.log('headless placement (TF2): skipped, no harness (pkg/A2 brings it; or set PILOT_HEADLESS)'); process.exit(process.env.HEADLESS_NOSKIP === '1' ? 1 : 0); }
const { openPage } = await import(pathToFileURL(path.join(HL, 'pilot-headless.mjs')).href);
const { suite, assert } = await import(pathToFileURL(path.join(HL, 'check.mjs')).href);
const THEME = process.env.PILOT_THEME ? path.resolve(process.env.PILOT_THEME) : path.resolve(HERE, '../..');
const MIRROR = process.env.GA_MIRROR || '/home/claude/gridatlas';
const GA_DATA = path.join(MIRROR, 'atlas/releases/202608300453-atlas-v9/data');
const PN = path.join(process.env.PN_CLONE || '/home/claude/src/globalgrid2050', 'uk_renewables_pipeline/202611221850/data/v9.1');
const src = f => { try { return fs.readFileSync(path.join(THEME, f), 'utf8'); } catch (e) { return ''; } };
const has = f => fs.existsSync(path.join(THEME, f));

const KINDS = ['400', '275', '132', '66'];
const COL = { 400: '#0054ff', 275: '#ff0000', 132: '#00cc00', 66: '#b200ff' };
const R_E = 6378137, RAD = Math.PI / 180;
function dist(la1, lo1, la2, lo2) { const a = Math.sin((la2 - la1) * RAD / 2) ** 2 + Math.cos(la1 * RAD) * Math.cos(la2 * RAD) * Math.sin((lo2 - lo1) * RAD / 2) ** 2; return 2 * R_E * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a)); }
const SITES = [
  { key: 'thorpe', name: 'Thorpe Marsh Substation', lat: 53.5755438, lon: -1.0894264 },
  { key: 'cleve', name: 'Cleve Hill 400kV Substation', lat: 51.3381981, lon: 0.9404896 },
  { key: 'bicker', name: 'Bicker Fen Substation', lat: 52.9314045, lon: -0.2209349 },
  { key: 'abham', name: 'Abham Substation', lat: 50.4716794, lon: -3.7303549 },
  { key: 'beauly', name: 'Beauly Substation', lat: 57.4677293, lon: -4.4920459 }];
const SITES_ON = process.env.TF2_SITES ? process.env.TF2_SITES.split(',') : SITES.map(s => s.key);
const RATES = (process.env.TF2_RATES || '60,20,uneven').split(',');
const POSES = [
  { tag: '300 m down', agl: 300, pitch: -1.45, lines: true },
  { tag: '1 km down', agl: 1000, pitch: -1.45, lines: true },
  { tag: '2.5 km down', agl: 2500, pitch: -1.45 },
  { tag: '600 m ahead', agl: 600, pitch: -0.52, back: 1500 }];
const PX_TOL = 1.0, PYLON_M = 0.5;

const t0 = suite('placement in the model (TF2)'), REDS = [];
const t = { ...t0, ok(what, fn, opts) { try { return t0.ok(what, fn, opts); } catch (e) { REDS.push(what + ': ' + String(e.message).split('\n')[0]); return undefined; } } };
if (!fs.existsSync(path.join(GA_DATA, 'grid_400kv.geojson'))) { t.skip(`no GridAtlas clone at ${MIRROR} (set GA_MIRROR)`); await t.done(); process.exit(0); }
const BUILT = { pylons: has('pilot-pylons.js'), pipeline: has('pilot-pipeline.js'), engine: has('grid-engine.mjs'),
  gridRoute: /coarseKeep/.test(src('pilot-grid.js')) };   // the grid's copy from 2.5 km up follows the route (pkg/TF2-2's first commit)
const WAIT_GRID_ROUTE = 'not built: the grid copy from 2.5 km on its mapped route, pkg/TF2-2 (pilot-grid.js Douglas-Peucker 15 m), which waits for K05\'s model (even_harness.js) and A7\'s four views to be measured again on it';
t.note(`tree ${THEME}; pylons ${BUILT.pylons ? 'in' : 'not in'} the tree; engine facade ${BUILT.engine ? 'in' : 'not in'} the tree`);

// ---------------------------------------------------------------- the files
const SUBS = JSON.parse(fs.readFileSync(path.join(GA_DATA, 'grid_substations.geojson'), 'utf8')).features.filter(f => f.geometry && f.geometry.type === 'Point')
  .map((f, i) => ({ i, name: (f.properties || {}).name || '', lat: f.geometry.coordinates[1], lon: f.geometry.coordinates[0] }));
const VERT = {}, VKEY = new Map();   // every vertex of each voltage file; VKEY: rounded key -> highest voltage through it
for (const k of KINDS) {
  const a = []; const fc = JSON.parse(fs.readFileSync(path.join(GA_DATA, `grid_${k}kv.geojson`), 'utf8'));
  for (const f of fc.features) { const g = f && f.geometry; if (!g) continue; const parts = g.type === 'LineString' ? [g.coordinates] : g.type === 'MultiLineString' ? g.coordinates : []; for (const p of parts) for (const c of p) { a.push(c[1], c[0]); const key = c[1].toFixed(5) + ',' + c[0].toFixed(5); if (!(VKEY.get(key) >= +k)) VKEY.set(key, +k); } }
  VERT[k] = a;
}
const FILE_SEGS = {};   // [lat1, lon1, lat2, lon2] of consecutive vertices of each mapped run
for (const k of KINDS) { const out = []; for (const f of JSON.parse(fs.readFileSync(path.join(GA_DATA, `grid_${k}kv.geojson`), 'utf8')).features) { const g = f && f.geometry; if (!g) continue; for (const p of g.type === 'LineString' ? [g.coordinates] : g.type === 'MultiLineString' ? g.coordinates : []) for (let i = 1; i < p.length; i++) out.push([p[i - 1][1], p[i - 1][0], p[i][1], p[i][0]]); } FILE_SEGS[k] = out; }
// nearest file vertex of a voltage, metres (a grid of 0.01 degree cells)
const CELL = 100, VIDX = {};
for (const k of KINDS) { const m = new Map(), a = VERT[k]; for (let i = 0; i < a.length; i += 2) { const key = Math.floor(a[i] * CELL) + ':' + Math.floor(a[i + 1] * CELL); let l = m.get(key); if (!l) m.set(key, l = []); l.push(i); } VIDX[k] = m; }
function nearVertex(k, lat, lon) {
  const a = VERT[k], m = VIDX[k], ci = Math.floor(lat * CELL), cj = Math.floor(lon * CELL); let best = Infinity;
  for (let di = -1; di <= 1; di++) for (let dj = -1; dj <= 1; dj++) { const l = m.get((ci + di) + ':' + (cj + dj)); if (l) for (const i of l) { const d = dist(lat, lon, a[i], a[i + 1]); if (d < best) best = d; } }
  return best;
}
let REPD = [], REPD_SRC = '';
const PN_ROUTES = fs.existsSync(path.join(PN, 'projects')) ? [
  { url: /uk_renewables_pipeline\/202611221850\/data\/v9\.1\/projects\//, dir: path.join(PN, 'projects') },
  { url: /uk_renewables_pipeline\/202611221850\/data\/v9\.1\/build_manifest\.json/, file: path.join(PN, 'build_manifest.json') }] : [];
if (BUILT.pipeline && PN_ROUTES.length) {
  REPD_SRC = 'Pipeline News v9.1';
  for (const f of fs.readdirSync(path.join(PN, 'projects')).sort()) for (const r of JSON.parse(fs.readFileSync(path.join(PN, 'projects', f), 'utf8')).projects)
    if (r.geometry_status === 'valid' && isFinite(r.latitude) && isFinite(r.longitude)) REPD.push({ name: r.name, lat: +r.latitude, lon: +r.longitude });
} else {
  const gen = (/GEN = '(\d+)'/.exec(src('pilot-repd.js')) || [])[1];
  const f = path.join(MIRROR, 'data', `repd_browser_registry_${gen}.json`);
  REPD_SRC = 'GridAtlas register ' + gen;
  if (fs.existsSync(f)) REPD = JSON.parse(fs.readFileSync(f, 'utf8')).records.filter(r => r.latitude != null && r.longitude != null && isFinite(r.latitude) && isFinite(r.longitude)).map(r => ({ name: r.name, lat: +r.latitude, lon: +r.longitude }));
}

// ---------------------------------------------------------------- the page
const page = openPage({ theme: THEME, reducedMotion: true, mirror: MIRROR, routes: PN_ROUTES,
  storage: { 'p-grid-on': { 400: true, 275: true, 132: true, 66: true, subs: true } } });
page.keepPoints(true);
page.until(() => window.PILOT && PILOT.debug().ready, { what: 'the page' });
page.until(() => { const a = PILOT.layer('grid') && PILOT.layer('grid')._api; return a && ['400', '275', '132', '66', 'subs'].every(k => a.state[k].state === 'ready'); }, { frames: 3600, idle: 20, what: 'the five GRID files' });
page.wait(() => { PILOT.setLayerVisible('repd', true); return PILOT.layer('repd')._api.load(); }, null, { frames: 1200 });
if (page.eval(() => !!(PILOT.zoomout && PILOT.zoomout.load))) { page.eval(() => { PILOT.zoomout.load(); return true; }); page.until(() => PILOT.zoomout.state() === 'ready' || PILOT.zoomout.state() === 'failed', { frames: 1200, idle: 20, what: 'the whole-network file' }); }

let seed = 7;
const rnd = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };
function step(rate, ms) {
  if (rate === '60') return page.run(ms);
  const end = page.now + ms;
  while (page.now < end) { page.frames(1); page.sleep(rate === '20' ? 1000 / 20 - 1000 / 60 : Math.round(rnd() * 120)); }
  return page;
}
// project many points with the page's own camera; null where behind
const projAll = pts => page.eval(list => { const v = window.__headless.view; return list.map(p => { const q = v.project(p[0], p[1], null); return q ? [q.x, q.y] : null; }); }, pts);
const centre = sp => { let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity; for (let i = 0; i < sp.length; i += 2) { x0 = Math.min(x0, sp[i]); x1 = Math.max(x1, sp[i]); y0 = Math.min(y0, sp[i + 1]); y1 = Math.max(y1, sp[i + 1]); } return [(x0 + x1) / 2, (y0 + y1) / 2, x1 - x0]; };
const onScr = (p, m = 0) => p && p[0] >= -m && p[1] >= -m && p[0] <= 390 + m && p[1] <= 844 + m;
function nearestPt(list, x, y) { let b = Infinity; for (const p of list) { if (!p) continue; const d = Math.hypot(p[0] - x, p[1] - y); if (d < b) b = d; } return b; }

function look(s, P, rate) {
  const R = { site: s.key, pose: P.tag, rate };
  if (P.back) {   // stand off to the south and look north at the substation
    const lat = s.lat - P.back / 111320;
    page.pose({ lat, lon: s.lon, agl: P.agl, hdg: 0, pitch: P.pitch, hold: true, frames: 3 });
  } else page.pose({ lat: s.lat, lon: s.lon, agl: P.agl, hdg: 0, pitch: P.pitch, hold: true, frames: 3 });
  step(rate, 1150);
  const sh = page.shot();
  // SUBS: the layer's markers (rectangles of the grid-subs layer) against the file point of each drawn index
  const drawn = page.eval(() => (PILOT.layer('grid-subs')._drawn || []).map(o => [o.i, o.x, o.y, o.la, o.lo]));
  const fileP = projAll(drawn.map(d => [SUBS[d[0]] ? SUBS[d[0]].lat : 0, SUBS[d[0]] ? SUBS[d[0]].lon : 0]));
  R.subs = { n: drawn.length, off: [] };
  drawn.forEach((d, j) => { const f = SUBS[d[0]], q = fileP[j]; if (!f || !q) return; const e = Math.hypot(q[0] - d[1], q[1] - d[2]); if (e > PX_TOL || Math.abs(d[3] - f.lat) > 1e-7 || Math.abs(d[4] - f.lon) > 1e-7) R.subs.off.push(`${f.name || '(unnamed)'} ${e.toFixed(1)} px`); });
  // and the rectangles actually painted: each one centred on a drawn marker's file point
  const rects = sh.select({ layer: 'grid-subs', op: 'fill' }).flatMap(c => (c.pts || []).filter(sp => sp.length >= 8 && sp.length <= 10).map(centre));
  R.subs.rects = rects.length;
  R.subs.rectOff = rects.filter(r => nearestPt(fileP, r[0], r[1]) > PX_TOL).length;
  // LINES: every stroked vertex of the grid layer in a voltage's colour lies on a projected file vertex of that voltage
  R.lines = {};
  if (P.lines && rate === RATES[0]) for (const k of KINDS) {   // geometry does not depend on the rate: once
    const strokes = sh.select({ layer: 'grid', op: 'stroke' }).filter(c => c.color === COL[k]);
    const pts = []; strokes.forEach(c => (c.pts || []).forEach(sp => { for (let i = 0; i < sp.length; i += 2) if (onScr([sp[i], sp[i + 1]], -2)) pts.push([sp[i], sp[i + 1]]); }));
    if (!pts.length) { R.lines[k] = { n: 0, off: 0 }; continue; }
    const bb = page.eval(() => window.__headless.view.bbox), a = VERT[k], cand = [];
    for (let i = 0; i < a.length; i += 2) if (a[i] >= bb.s - 0.01 && a[i] <= bb.n + 0.01 && a[i + 1] >= bb.w - 0.02 && a[i + 1] <= bb.e + 0.02) cand.push([a[i], a[i + 1]]);
    const cp = projAll(cand).filter(p => onScr(p, 60));
    const bad = pts.filter(p => nearestPt(cp, p[0], p[1]) > PX_TOL);
    R.lines[k] = { n: pts.length, off: bad.length, worst: bad.length ? Math.max(...bad.map(p => nearestPt(cp, p[0], p[1]))).toFixed(1) : '0' };
  }
  // REPD: pins (closed arcs of the repd layer) centred on a source point
  const bb = page.eval(() => window.__headless.view.bbox);
  const rp = projAll(REPD.filter(r => r.lat >= bb.s - 0.01 && r.lat <= bb.n + 0.01 && r.lon >= bb.w - 0.02 && r.lon <= bb.e + 0.02).map(r => [r.lat, r.lon])).filter(p => onScr(p, 40));
  const pins = sh.select({ layer: 'repd' }).filter(c => c.arcs && (c.op === 'stroke' || c.op === 'fill')).flatMap(c => (c.pts || []).filter(sp => sp.length >= 12).map(centre)).filter(c => c[2] > 4);
  R.repd = { pins: pins.length, off: pins.filter(c => nearestPt(rp, c[0], c[1]) > PX_TOL).length };
  return R;
}
function pylonsAt(s) {
  // the plan of the window round the camera: each tower against the file
  page.pose({ lat: s.lat, lon: s.lon, agl: 600, hdg: 0, pitch: -1.45, hold: true, frames: 3 }); page.run(1400);
  const st = page.eval(() => PILOT.pylons ? PILOT.pylons.stats() : null), tw = page.eval(() => PILOT.pylons ? PILOT.pylons.towers() : []);
  const R = { towers: tw.length, plan: st && st.window && st.window.plan, from: st && st.window && st.window.from, offVertex: [], wrongKind: [], onSub: [] };
  const subNear = (la, lo) => SUBS.some(o => Math.abs(o.lat - la) < 0.0001 && Math.abs(o.lon - lo) < 0.0002 && dist(la, lo, o.lat, o.lon) < 3);
  for (const q of tw) {
    const d = nearVertex(String(q.kind), q.lat, q.lon);
    if (!(d <= PYLON_M)) R.offVertex.push(`${q.kind} kV at ${q.lat.toFixed(6)},${q.lon.toFixed(6)}: ${isFinite(d) ? d.toFixed(1) + ' m' : 'no vertex'} from a mapped point of its voltage`);
    const top = VKEY.get(q.lat.toFixed(5) + ',' + q.lon.toFixed(5));
    if (top && top !== +q.kind) R.wrongKind.push(`${q.lat.toFixed(5)},${q.lon.toFixed(5)}: drawn ${q.kind} kV, ${top} kV runs through it`);
    if (subNear(q.lat, q.lon)) R.onSub.push(`${q.kind} kV at ${q.lat.toFixed(5)},${q.lon.toFixed(5)}`);
  }
  // mapped points of the window in the file (all voltages, all sections: the plan keeps overhead ones only)
  const h = 5120, dLat = h / 111320, dLon = h / (111320 * Math.cos(s.lat * RAD)); let pts = 0;
  for (const k of KINDS) { const a = VERT[k]; for (let i = 0; i < a.length; i += 2) if (Math.abs(a[i] - s.lat) <= dLat && Math.abs(a[i + 1] - s.lon) <= dLon) pts++; }
  R.filePoints = pts;
  return R;
}

function segd(px, py, x1, y1, x2, y2) { const dx = x2 - x1, dy = y2 - y1, L = dx * dx + dy * dy, q = L ? Math.max(0, Math.min(1, ((px - x1) * dx + (py - y1) * dy) / L)) : 0; return Math.hypot(x1 + q * dx - px, y1 + q * dy - py); }
const ONLINE = [[600, -1.45], [1500, -1.45], [2500, -1.45], [4000, -1.45], [2500, -0.6]], ONLINE_PX = 3;
function onLine(s, agl, pitch, rate) {
  page.pose({ lat: s.lat - (pitch > -1 ? agl * 1.4 / 111320 : 0), lon: s.lon, agl, pitch, hold: true, frames: 3 }); step(rate, 1150);
  const sh = page.shot();
  const tw = page.eval(() => { const v = window.__headless.view; return PILOT.pylons.towers().filter(q => q.lod >= 0).map(q => { const p = v.project(q.lat, q.lon, null); return p ? [String(q.kind), p.x, p.y, q.lat, q.lon] : null; }).filter(p => p && p[1] > 0 && p[1] < 390 && p[2] > 0 && p[2] < 844); });
  const segs = {}; for (const k of KINDS) { segs[k] = []; for (const c of sh.select({ op: 'stroke' }).filter(c => c.color === COL[k] && /^(grid|zoom-wide)$/.test(c.layer))) for (const sp of c.pts || []) for (let i = 2; i < sp.length; i += 2) segs[k].push([sp[i - 2], sp[i - 1], sp[i], sp[i + 1]]); }
  const off = [];
  for (const [k, x, y, la, lo] of tw) { let b = Infinity; for (const g of segs[k]) { const d = segd(x, y, ...g); if (d < b) b = d; } if (b > ONLINE_PX) off.push([b, `${k} kV at ${la.toFixed(5)},${lo.toFixed(5)} ${isFinite(b) ? b.toFixed(1) + ' px' : 'no stroke'}`]); }
  off.sort((a, b) => b[0] - a[0]);
  return { n: tw.length, off: off.map(o => o[1]), lod: page.eval(() => window.__headless.view.lod) };
}

// [height, limit, unit]: metres where the grid draws its simplified copy (2.5 to 25 km), pixels from 25 km up where the
// whole-network layer draws (about one pixel at v.lod 4; v.lod 5 at 160 km, its lowest, is held to 3.5 px)
const ROUTE = [[2500, 20, 'm'], [4000, 20, 'm'], [5900, 20, 'm'], [8000, 20, 'm'], [26000, 1.5, 'px'], [80000, 1.5, 'px'], [160000, 3.5, 'px']];
function route(s, agl, rate) {
  page.pose({ lat: s.lat, lon: s.lon, agl, pitch: -1.45, hold: true, frames: 3 }); step(rate, 1150);
  const sh = page.shot(), bb = page.eval(() => { const v = window.__headless.view; return v.wide || v.bbox; }), f = page.eval(() => window.__headless.view.f || 523), mpp = agl / f, out = {};
  for (const k of KINDS) {
    const a = VERT[k], fs = [];
    // the file's segments of this voltage near the view, projected (consecutive vertices of one run only)
    const segsLL = []; for (const g of FILE_SEGS[k]) if (!(g[0] < bb.s && g[2] < bb.s || g[0] > bb.n && g[2] > bb.n || g[1] < bb.w && g[3] < bb.w || g[1] > bb.e && g[3] > bb.e)) segsLL.push(g);
    const fp = page.eval(list => { const v = window.__headless.view; return list.map(g => { const p = v.project(g[0], g[1], null), q = v.project(g[2], g[3], null); return p && q ? [p.x, p.y, q.x, q.y] : null; }).filter(Boolean); }, segsLL);
    // the file's segments in cells of CELL_PX on screen: a sample looks in its cell and the eight round it, so a distance
    // over CELL_PX reads as "at least CELL_PX" (every limit here is far under it)
    const CELL_PX = 24, cells = new Map(), key = (i, j) => i * 4096 + j;
    for (const g of fp) {
      const x0 = Math.max(-60, Math.min(g[0], g[2])), x1 = Math.min(450, Math.max(g[0], g[2])), y0 = Math.max(-60, Math.min(g[1], g[3])), y1 = Math.min(904, Math.max(g[1], g[3]));
      if (x0 > x1 || y0 > y1) continue;
      for (let i = Math.floor(x0 / CELL_PX); i <= Math.floor(x1 / CELL_PX); i++) for (let j = Math.floor(y0 / CELL_PX); j <= Math.floor(y1 / CELL_PX); j++) { const kk = key(i + 8, j + 8); let l = cells.get(kk); if (!l) cells.set(kk, l = []); l.push(g); }
    }
    let worst = 0, n = 0;
    for (const c of sh.select({ op: 'stroke' }).filter(c => c.color === COL[k] && /^(grid|zoom-wide)$/.test(c.layer))) for (const sp of c.pts || []) for (let i = 2; i < sp.length; i += 2) for (const u of [0.25, 0.5, 0.75]) {
      const x = sp[i - 2] + (sp[i] - sp[i - 2]) * u, y = sp[i - 1] + (sp[i + 1] - sp[i - 1]) * u; if (x < 0 || x > 390 || y < 0 || y > 844) continue;
      let b = CELL_PX; const ci = Math.floor(x / CELL_PX) + 8, cj = Math.floor(y / CELL_PX) + 8;
      for (let di = -1; di <= 1; di++) for (let dj = -1; dj <= 1; dj++) { const l = cells.get(key(ci + di, cj + dj)); if (l) for (const g of l) { const d = segd(x, y, g[0], g[1], g[2], g[3]); if (d < b) b = d; } }
      n++; if (b > worst) worst = b;
    }
    out[k] = { n, worstM: Math.round(worst * mpp), worstPx: +worst.toFixed(1) };
  }
  return { lod: page.eval(() => window.__headless.view.lod), lines: out };
}

// ---------------------------------------------------------------- run
const OUT = { tree: THEME, built: BUILT, repdSource: REPD_SRC, looks: [], pylons: {} };
for (const s of SITES.filter(x => SITES_ON.includes(x.key))) {
  for (const rate of RATES) for (const P of POSES) {
    let R; try { R = look(s, P, rate); } catch (e) { R = { site: s.key, pose: P.tag, rate, error: String(e.message).split('\n')[0] }; }
    OUT.looks.push(R);
    const L = `${s.key}, ${P.tag}, ${rate === 'uneven' ? 'uneven rate' : rate + ' a second'}`;
    t.ok(`${L}: the look ran`, () => assert.ok(!R.error, R.error));
    if (R.error) continue;
    t.ok(`${L}: each substation marker sits on its own file point`, () => { assert.deepEqual(R.subs.off, [], 'owner: pilot-grid.js subLayer'); assert.equal(R.subs.rectOff, 0, `${R.subs.rectOff} of ${R.subs.rects} painted squares are not on a drawn substation's file point`); return `${R.subs.n} markers, ${R.subs.rects} squares`; });
    if (P.lines) for (const k of KINDS) if (R.lines[k] && R.lines[k].n) t.ok(`${L}: every stroked ${k} kV vertex lies on a mapped point of the ${k} kV file`, () => { assert.equal(R.lines[k].off, 0, `${R.lines[k].off} of ${R.lines[k].n} off by up to ${R.lines[k].worst} px (owner: pilot-grid.js / pilot-lines3d.js strokeKind)`); return `${R.lines[k].n} vertices`; });
    t.ok(`${L}: each REPD pin sits on its project's point (${REPD_SRC})`, () => { assert.equal(R.repd.off, 0, `${R.repd.off} of ${R.repd.pins} pins off their point (owner: pilot-repd.js)`); return `${R.repd.pins} pins`; });
  }
  for (const rate of RATES) for (const [agl, lim, unit] of ROUTE) {
    if (unit === 'px' && !['thorpe', 'beauly'].includes(s.key)) continue;   // the whole-network layer: two sites (coordinator, 01:05Z)
    let Q; try { Q = route(s, agl, rate); } catch (e) { Q = { error: String(e.message).split('\n')[0] }; }
    (OUT.route = OUT.route || []).push({ site: s.key, agl, rate, ...Q });
    const val = k => unit === 'px' ? Q.lines[k].worstPx : Q.lines[k].worstM;
    t.ok(`${s.key}, ${agl / 1000} km down, ${rate === 'uneven' ? 'uneven rate' : rate + ' a second'}: every drawn line stays within ${lim} ${unit} of its mapped route`, () => {
      assert.ok(!Q.error, Q.error);
      const bad = KINDS.filter(k => Q.lines[k].n && val(k) > lim);
      assert.ok(!bad.length, `${bad.map(k => `${k} kV up to ${val(k)} ${unit} off`).join(', ')} at level of detail ${Q.lod} (owner: ${Q.lod >= 4 ? 'pilot-zoomout.js wide copies' : 'pilot-grid.js coarse copy'})`);
      return KINDS.filter(k => Q.lines[k].n).map(k => `${k} kV ${val(k)} ${unit}`).join(', ');
    }, unit === 'm' && !BUILT.gridRoute ? { unless: WAIT_GRID_ROUTE } : {});
  }
  if (BUILT.pylons) {
    let Y; try { Y = pylonsAt(s); } catch (e) { Y = { error: String(e.message).split('\n')[0] }; }
    OUT.pylons[s.key] = Y;
    t.ok(`${s.key}: pylons stand only on mapped points of their own voltage`, () => { assert.ok(!Y.error, Y.error); assert.deepEqual(Y.offVertex.slice(0, 5), [], `${Y.offVertex.length} of ${Y.towers} (owner: pilot-pylons.js plan)`); return `${Y.towers} towers; plan ${JSON.stringify(Y.plan)}`; });
    t.ok(`${s.key}: a pylon carries the highest voltage mapped through its point`, () => assert.deepEqual(Y.wrongKind.slice(0, 5), [], `${Y.wrongKind.length} (owner: pilot-pylons.js plan)`));
    t.ok(`${s.key}: no pylon on a substation's own point (the line lands there)`, () => assert.deepEqual(Y.onSub.slice(0, 5), [], `${Y.onSub.length} (owner: pilot-pylons.js isSub)`));
    for (const rate of RATES) for (const [agl, pitch] of ONLINE) {
      let O; try { O = onLine(s, agl, pitch, rate); } catch (e) { O = { error: String(e.message).split('\n')[0] }; }
      (OUT.online = OUT.online || []).push({ site: s.key, agl, pitch, rate, ...O });
      t.ok(`${s.key}, ${agl} m ${pitch < -1 ? 'down' : 'ahead'}, ${rate === 'uneven' ? 'uneven rate' : rate + ' a second'}: every standing pylon is on its own voltage's drawn line (${ONLINE_PX} px)`, () => {
        assert.ok(!O.error, O.error); assert.deepEqual(O.off.slice(0, 3), [], `${O.off.length} of ${O.n} pylons off the stroke at level of detail ${O.lod} (owner: pilot-pylons.js with pilot-grid.js's coarse copy)`); return `${O.n} pylons, level of detail ${O.lod}`; });
    }
  }
}
if (process.env.TF2_OUT) { fs.mkdirSync(process.env.TF2_OUT, { recursive: true }); fs.writeFileSync(path.join(process.env.TF2_OUT, 'placement.json'), JSON.stringify(OUT, null, 1)); }
if (process.env.HEADLESS_QUIET !== '1') {
  for (const R of OUT.looks) if (!R.error && R.rate === RATES[0]) console.log(`  ${R.site} ${R.pose}: subs ${R.subs.n} (${R.subs.rects} squares); lines ${KINDS.map(k => R.lines[k] ? k + ' ' + R.lines[k].n + (R.lines[k].off ? '/' + R.lines[k].off + ' off' : '') : '').filter(Boolean).join(', ') || '-'}; REPD pins ${R.repd.pins}${R.repd.off ? ' (' + R.repd.off + ' off)' : ''}`);
  for (const [k, Y] of Object.entries(OUT.pylons)) console.log(`  pylons ${k}: ${Y.towers} towers from ${Y.filePoints} mapped points in the window; from ${JSON.stringify(Y.from)}; plan ${JSON.stringify(Y.plan)}`);
}
const bad = page.problems();
if (bad.length) REDS.push('page problems: ' + bad.map(b => b.message).slice(0, 3).join(' | '));
if (REDS.length) { console.log(`headless placement (TF2): ${REDS.length} FAILED\n${REDS.map(r => '  red ' + r).join('\n')}`); process.exit(1); }
await t.done(page);
