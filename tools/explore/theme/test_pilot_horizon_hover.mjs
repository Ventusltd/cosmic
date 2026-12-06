// What is drawn at a hover, in every heading and every view, with the page's own modules (lane A6; no browser).
//
// The owner's recording of 6 December 2026, 18:10: Fly here ends in a hover 178 m above ground; he turns on the spot
// and, facing west, the screen is almost empty. Read from the frames and the code:
//   - the empty part is sky, not ground: the look-round drag had reached its upper stop (0.3 rad in the core), which
//     puts the horizon 584 px down an 844 px screen (69 percent sky). Since train 3b the stick module bounds the tilt at
//     level (pilot-stick.js PITCH_UP_MAX), so the same turn now ends with half the screen ground; check 5 replays it;
//   - the ground does reach the horizon in every heading: imagery near the camera, the wire beyond; checks 1 and 2;
//   - the wire used to ask for terrain out to 14 km to do it (24 terrain tiles at this hover where the page without
//     the wire asks for 8; 28 against 23 when the page opens with the core's swoop from 1,170 m); it now asks only
//     where relief can be read from where the camera stays, or where the imagery already needs it; check 3;
//   - at rest it works nothing out again and makes no new gradient; check 4.
//
// Runs on the headless harness (tools/explore/theme/headless, lane A2): the page's scripts in node with a recording
// 2D context. It proves what is drawn, asked for and where the camera points; pixels and frame times stay with
// test_pilot_horizon.py in the browser. Without the harness in the tree it says so and passes (PILOT_HEADLESS=<dir>
// points at a copy). Run: node tools/explore/theme/test_pilot_horizon_hover.mjs
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const THEME = process.env.PILOT_THEME ? path.resolve(process.env.PILOT_THEME) : HERE;
const HL = process.env.PILOT_HEADLESS ? path.resolve(process.env.PILOT_HEADLESS) : path.join(HERE, 'headless');
if (!fs.existsSync(path.join(HL, 'pilot-headless.mjs'))) {
  console.log('headless horizon hover: skipped, no harness at ' + HL + ' (it arrives with lane A2; set PILOT_HEADLESS to use a copy)');
  process.exit(0);
}
const { openPage, gaData } = await import(pathToFileURL(path.join(HL, 'pilot-headless.mjs')).href);
const { suite, assert } = await import(pathToFileURL(path.join(HL, 'check.mjs')).href);

const t = suite('horizon at a hover');
const HOVER = { lat: 52.05979, lon: -0.47828, agl: 178 };   // 800 m short of the point he tapped, as the flight left him
const W = 390, H = 844, F = Math.max(W, H) * 0.62, HEADINGS = [0, 90, 180, 270], ARRIVAL = -0.27;
const GA = gaData();
const TILES = u => /server\.arcgisonline\.com|basemaps\.cartocdn\.com|elevation-tiles-prod/.test(u) ? 'ok' : 'fail';
const pages = [];
function open(extra = {}) {
  const page = openPage({ theme: THEME, ...(GA ? { ga: GA } : {}), images: TILES, storage: { 'p-grid-on': { 400: true, 275: true, 132: true, 66: false, subs: true } }, ...extra });
  page.until(() => window.PILOT && PILOT.debug().ready && (!PILOT.view || PILOT.view.status().started), { what: 'the page ready and its view chosen' });
  pages.push(page); return page;
}
const hover = (page, hdg, pitch = ARRIVAL, frames = 40) => page.pose({ ...HOVER, hdg, pitch, hold: true, frames });
// pieces of the wire (the horizon layer's 1 px strokes; its limb line is wider) that lie in a band of rows, by third of the width
function inBand(shot, y0, y1) {
  const thirds = [0, 0, 0];
  for (const c of shot.strokes({ layer: 'horizon' })) if (c.lw === 1) for (const sub of c.pts || []) for (let i = 0; i + 3 < sub.length; i += 2) {
    const mx = (sub[i] + sub[i + 2]) / 2, my = (sub[i + 1] + sub[i + 3]) / 2;
    if (my >= y0 && my < y1 && mx >= 0 && mx < W) thirds[Math.min(2, Math.floor(mx * 3 / W))]++;
  }
  return thirds;
}

// ---- 1 and 2: the ground carries something to the horizon, in four headings, in each view
const VIEWS = [['sat', 'Satellite'], ['highway', 'Grid Highway'], ['map', 'Map']];
for (const [view, name] of VIEWS) {
  const page = open().keepPoints(true);
  const has = page.eval(() => !!(window.PILOT.view && PILOT.view.set));
  if (!has && view !== 'sat') { t.skip(`${name}: this tree has no view module`); continue; }
  if (has) page.eval(v => { PILOT.view.set(v, { persist: false }); return true; }, view);
  for (const hdg of HEADINGS) {
    hover(page, hdg);
    const shot = page.frames(20).shot(), st = page.eval(() => PILOT.horizon.stats()), hz = shot.byLayer().horizon || { strokes: 0, on: 0, fills: 0 };
    const hy = H / 2 + Math.tan(ARRIVAL) * F;
    t.ok(`${name}, heading ${hdg}: the wire is drawn and nothing paints over it`, () => {
      assert.ok(hz.strokes >= 8 && hz.on >= 200, JSON.stringify(hz));
      assert.equal(shot.strokes({ layer: 'horizon', covered: true }).length, 0, 'a later full-canvas fill hides the wire');
      return `${hz.strokes} strokes, ${hz.on} pieces on screen`;
    });
    t.ok(`${name}, heading ${hdg}: wire in the 36 px under the horizon across the whole width, and below it to the bottom`, () => {
      assert.ok(Math.abs(st.hy - hy) < 1, `horizon row ${st.hy}, expected ${hy.toFixed(1)}`);
      const top = inBand(shot, hy + 3, hy + 36), low = inBand(shot, hy + 36, H);
      assert.ok(top.every(n => n >= 3), 'under the horizon, by third: ' + top); assert.ok(low.every(n => n >= 10), 'lower ground, by third: ' + low);
      return `under the horizon ${top}; lower ${low}`;
    });
    if (view === 'sat') t.ok(`Satellite, heading ${hdg}: imagery under the camera, a feather at its edge, and the ground not drawn twice (over the imagery the wire is faint)`, () => {
      assert.ok(shot.count({ op: 'drawImage', layer: 'core.ground' }) >= 40, 'imagery pieces: ' + shot.count({ op: 'drawImage', layer: 'core.ground' }));
      assert.ok(st.lit === true && st.feather >= 40, JSON.stringify(st));
      // well inside the imagery (a wide cover: from 30 px under the horizon down; a small window: the lower half of the
      // ground) no wire piece is drawn at full strength, and the faint wire is there
      const e = page.eval(() => { const e = PILOT.litExtent(); return { w: e.x1 - e.x0, h: e.y1 - e.y0, n: e.rects.length }; });
      const from = Math.min(e.w, e.h) > 10000 ? hy + 30 : hy + (H - hy) / 2; let strong = 0, faint = 0;
      for (const c of shot.strokes({ layer: 'horizon' })) if (c.lw === 1) for (const sub of c.pts || []) for (let i = 0; i + 3 < sub.length; i += 2) {
        const mx = (sub[i] + sub[i + 2]) / 2, my = (sub[i + 1] + sub[i + 3]) / 2;
        if (my > from && my < H && mx >= 0 && mx < W) { if (c.a >= 0.14) strong++; else faint++; }
      }
      assert.equal(strong, 0, `full-strength wire over the imagery: ${strong} pieces`); assert.ok(faint >= 10, 'faint wire pieces over the imagery: ' + faint);
      assert.equal(shot.count({ layer: 'core.ground', op: 'strokes', covered: 'any' }), 0, 'the core draws its own ground grid as well');
      return `${shot.count({ op: 'drawImage', layer: 'core.ground' })} imagery pieces in a box ${Math.round(e.w)} m wide (${e.n} tiles), ${st.feather} feather quads, ${faint} faint wire pieces over it, none strong`;
    });
    else t.ok(`${name}, heading ${hdg}: no satellite imagery reported, so the wire is full strength everywhere`, () => {
      assert.ok(st.lit === false && st.feather === 0, JSON.stringify(st));
      assert.ok(shot.strokes({ layer: 'horizon' }).some(c => c.a > 0.3), 'no full-strength major lines');
    });
  }
}

// ---- 2b: where B06's cover meets the wire (RELAY-2032: the lit extent includes a cover about 15 km square, centred on
// the camera). The seam is the cover's own outer edge: the lit box is the union of the tiles drawn, the feather's darkest
// ring starts exactly on that edge (on the ground, at the imagery's own heights). The browser test measures the step in
// brightness there (test_pilot_horizon.py, seam at 600 m).
t.ok('Satellite: the seam is the edge of the imagery cover, and the feather starts exactly there', () => {
  const page = open().keepPoints(true);
  if (page.eval(() => !!(PILOT.view && PILOT.view.set))) page.eval(() => { PILOT.view.set('sat', { persist: false }); return true; });
  hover(page, 0);
  const shot = page.frames(20).shot();
  const r = page.eval(() => {
    const e = PILOT.litExtent(), c = PILOT.cam, EDGE_IN = 2, out = [];
    let ux0 = Infinity, uy0 = Infinity, ux1 = -Infinity, uy1 = -Infinity;
    for (const q of e.rects) { ux0 = Math.min(ux0, q[0]); uy0 = Math.min(uy0, q[1]); ux1 = Math.max(ux1, q[2]); uy1 = Math.max(uy1, q[3]); }
    // the box's edge, 13 points a side as the feather samples it, at the height the feather reads (just inside the box)
    for (let s = 0; s < 4; s++) for (let i = 0; i <= 12; i++) {
      const u = i / 12, x = s === 0 ? e.x0 + (e.x1 - e.x0) * u : s === 1 ? e.x1 : s === 2 ? e.x1 + (e.x0 - e.x1) * u : e.x0,
            y = s === 0 ? e.y0 : s === 1 ? e.y0 + (e.y1 - e.y0) * u : s === 2 ? e.y1 : e.y1 + (e.y0 - e.y1) * u;
      const ll = PILOT.toLatLon(Math.min(e.x1 - EDGE_IN, Math.max(e.x0 + EDGE_IN, x)), Math.min(e.y1 - EDGE_IN, Math.max(e.y0 + EDGE_IN, y)));
      const p = PILOT.horizon.screen(x, y, +PILOT.ground(ll[0], ll[1]) || 0);
      if (p && p[0] > 0 && p[0] < innerWidth && p[1] > 0 && p[1] < innerHeight) out.push(p);
    }
    const gd = PILOT.debug().ground;
    return { box: [e.x0 - c.x, e.y0 - c.y, e.x1 - c.x, e.y1 - c.y], union: [ux0 - c.x, uy0 - c.y, ux1 - c.x, uy1 - c.y], n: e.rects.length, edge: out, cover: !!(gd && gd.levels >= 2) };
  });
  const w = r.box[2] - r.box[0], h = r.box[3] - r.box[1];
  if (r.cover) assert.ok(w > 12000 && h > 12000 && r.box[0] < 0 && r.box[2] > 0 && r.box[1] < 0 && r.box[3] > 0, 'a cover round the camera: ' + JSON.stringify(r.box));   // B06 in the tree
  assert.deepEqual(r.box.map(Math.round), r.union.map(Math.round), 'the lit box is the union of the tiles drawn');
  // the darkest feather ring (alpha 0.78) has a vertex on every on-screen point of the cover's edge
  const ring = shot.fills({ layer: 'horizon' }).filter(c => Math.abs((c.a ?? 0) - 0.78) < 0.01 || /0\.78\)/.test(String(c.colour || c.style || '')));
  const verts = ring.flatMap(c => (c.pts || []).flatMap(sub => { const v = []; for (let i = 0; i + 1 < sub.length; i += 2) v.push([sub[i], sub[i + 1]]); return v; }));
  assert.ok(ring.length >= 1 && verts.length > 0, 'no darkest feather ring recorded: ' + JSON.stringify(shot.fills({ layer: 'horizon' }).map(c => [c.colour, c.a])));
  assert.ok(r.edge.length >= 5, 'the cover edge is on screen at this hover: ' + r.edge.length + ' points');
  const off = r.edge.map(p => Math.min(...verts.map(v => Math.hypot(v[0] - p[0], v[1] - p[1]))));
  assert.ok(Math.max(...off) < 0.5, 'feather vertices off the cover edge by up to ' + Math.max(...off).toFixed(2) + ' px');
  return `${r.cover ? 'cover' : 'imagery box (no B06 cover in this tree)'} ${Math.round(w)} x ${Math.round(h)} m (${r.n} tiles), its edge at ${r.edge.length} on-screen points, each a vertex of the darkest feather ring (within ${Math.max(...off).toFixed(2)} px)`;
});

// ---- 3: terrain is asked for only where relief can be read or the imagery already needs it
function terrainAsked(url) {
  const page = open({ url }), t0 = page.now;
  for (const hdg of HEADINGS) hover(page, hdg, ARRIVAL, 60);
  const here = tile(HOVER.lat, HOVER.lon), near = new Set();
  for (const r of page.requests(/elevation-tiles-prod/)) { if (r.t < t0) continue; const m = /terrarium\/12\/(\d+)\/(\d+)/.exec(r.url); if (m && Math.abs(m[1] - here[0]) <= 8 && Math.abs(m[2] - here[1]) <= 8) near.add(m[1] + '/' + m[2]); }
  return { n: near.size, on: page.eval(() => !!(PILOT.horizon && PILOT.horizon.on())) };
}
function tile(lat, lon) { const n = 4096, r = lat * Math.PI / 180; return [Math.floor((lon + 180) / 360 * n), Math.floor((1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * n)]; }
t.ok('terrain tiles asked for round the hover, four headings: with the wire at most 4 more than without it', () => {
  const off = terrainAsked('?horizon=0'), on = terrainAsked('');
  assert.equal(off.on, false); assert.equal(on.on, true);
  assert.ok(on.n <= off.n + 4, `with the wire ${on.n}, without ${off.n}`);
  return `${on.n} with the wire, ${off.n} without (the wire before this change: 24)`;
});
// the page opened on the place, motion on: the core swoops in from 3 km back and 1,170 m up in 3.2 s, then hovers
function swoopAsked(url) {
  const page = open({ url: url + `#at=${HOVER.lat},${HOVER.lon},${HOVER.agl}`, reducedMotion: false });
  let top = 0; for (let i = 0; i < 60; i++) { page.frames(6); top = Math.max(top, page.cam().agl); }   // six seconds
  const c = page.cam();
  return { n: new Set(page.requests(/elevation-tiles-prod/).map(r => r.url)).size, top: Math.round(top), agl: Math.round(c.agl), on: page.eval(() => !!(PILOT.horizon && PILOT.horizon.on())) };
}
t.ok('an arrival that dives from over 1 km: with the wire at most 3 more terrain tiles than without it', () => {
  const off = swoopAsked('?horizon=0'), on = swoopAsked('');
  assert.ok(off.top > 1000 && on.top > 1000 && on.agl === HOVER.agl, JSON.stringify([off, on]));
  assert.equal(off.on, false); assert.equal(on.on, true);
  assert.ok(on.n <= off.n + 3, `with the wire ${on.n}, without ${off.n}`);
  return `${on.n} with the wire, ${off.n} without (the wire before this change: 28 to 29)`;
});
t.ok('the wire asks PILOT.ground for no point past its terrain zone or outside the imagery', () => {
  const page = open();
  page.eval(() => { const g = PILOT.ground, hz = PILOT.layer('horizon'), d = hz.draw; window.__far = { n: 0, max: 0, calls: 0, inside: false };
    hz.draw = function () { __far.inside = true; try { return d.apply(this, arguments); } finally { __far.inside = false; } };
    PILOT.ground = function (lat, lon) { if (__far.inside) { const c = PILOT.camLL(), km = PILOT.dist(c.lat, c.lon, lat, lon) / 1000, q = PILOT.fromLatLon(lat, lon), e = PILOT.litExtent && PILOT.litExtent();
      __far.calls++; if (km > __far.max) __far.max = km;
      if (km > PILOT.horizon.terrZone(c.agl)[1] / 1000 + 0.01 && !(e && q[0] >= e.x0 && q[0] <= e.x1 && q[1] >= e.y0 && q[1] <= e.y1)) __far.n++; }
      return g.apply(this, arguments); };
    return true; });
  for (const hdg of HEADINGS) hover(page, hdg, ARRIVAL, 60);
  const far = page.eval(() => window.__far), zone = page.eval(a => PILOT.horizon.terrZone(a), HOVER.agl);
  assert.ok(far.calls > 0, 'the wire never asked for a height: the spy missed it'); assert.equal(far.n, 0, JSON.stringify(far));
  assert.deepEqual(zone.map(Math.round), [2500, 3889]);
  return `${far.calls} lookups in 4 s, the farthest ${far.max.toFixed(1)} km away; zone at 178 m: full to ${zone[0]} m, none past ${Math.round(zone[1])} m`;
});

// ---- 4: at rest nothing is worked out again; a turn works out no terrain and no gradient
t.ok('60 frames at rest: no new gradient, the rings and paths drawn from memory, under 50 terrain lookups a frame', () => {
  const page = open();
  hover(page, 339, ARRIVAL, 90);
  page.eval(() => { const P = CanvasRenderingContext2D.prototype, f = P.createLinearGradient, g = PILOT.ground, hz = PILOT.layer('horizon'), d = hz.draw; window.__s = { grad: 0, ground: 0, inside: false, reused: 0, frames: 0, strokes: 0 };
    const st = P.stroke; P.stroke = function () { if (__s.inside) __s.strokes++; return st.apply(this, arguments); };
    P.createLinearGradient = function () { if (__s.inside) __s.grad++; return f.apply(this, arguments); };
    PILOT.ground = function () { if (__s.inside) __s.ground++; return g.apply(this, arguments); };
    hz.draw = function () { __s.inside = true; try { return d.apply(this, arguments); } finally { __s.inside = false; __s.frames++; if (PILOT.horizon.stats().reused) __s.reused++; } };
    return true; });
  page.frames(60);
  const s = page.eval(() => window.__s);
  assert.equal(s.frames, 60); assert.equal(s.grad, 0, 'gradients made in 60 steady frames');
  assert.ok(s.strokes >= 60 * 8, 'the wire must still be stroked every frame: ' + s.strokes);
  assert.ok(s.reused >= 50, `frames drawn from memory: ${s.reused} of 60`);
  assert.ok(s.ground < 60 * 50, `terrain lookups: ${s.ground} in 60 frames (before this change: about 785 a frame)`);
  return `${s.reused} of 60 frames from memory, ${s.ground} terrain lookups, ${s.strokes} strokes`;
});
t.ok('at rest with motion on (the browser default), the focal length still easing: the rings and paths are drawn from memory', () => {
  // browser run 3 (22:00Z): 0 of 61 draws from memory at rest; the core eases its focal length by 7e-5 px a frame for ever
  const page = open({ url: `#at=${HOVER.lat},${HOVER.lon},${HOVER.agl}`, reducedMotion: false });
  page.frames(400); hover(page, 339, ARRIVAL, 60);
  page.eval(() => { const hz = PILOT.layer('horizon'), d = hz.draw; window.__m = { n: 0, re: 0, f: new Set() };
    hz.draw = function (g, v) { const o = d.apply(this, arguments); __m.n++; __m.f.add(v.f); if (PILOT.horizon.stats().reused) __m.re++; return o; }; return true; });
  page.frames(60);
  const m = page.eval(() => ({ n: __m.n, re: __m.re, f: __m.f.size }));
  assert.ok(m.re >= 50, `draws from memory: ${m.re} of ${m.n} (focal lengths seen: ${m.f})`);
  return `${m.re} of ${m.n} draws from memory while the focal length took ${m.f} values`;
});
t.ok('a turn on the spot (a full circle in 12 s): the wire follows every frame, no gradient is made', () => {
  const page = open();
  hover(page, 0, ARRIVAL, 90);
  page.eval(() => { const P = CanvasRenderingContext2D.prototype, f = P.createLinearGradient; window.__g = 0; P.createLinearGradient = function () { if (PILOT.layer('horizon')._in) __g++; return f.apply(this, arguments); };
    const hz = PILOT.layer('horizon'), d = hz.draw; hz.draw = function () { hz._in = true; try { return d.apply(this, arguments); } finally { hz._in = false; } }; return true; });
  const seen = new Set(); let moved = 0, last = null;
  for (let i = 0; i < 120; i++) {
    hover(page, (i * 3) % 360, ARRIVAL, 1);
    const s = page.shot().strokes({ layer: 'horizon' }), sig = s.map(c => c.n + ':' + (c.box || []).map(v => Math.round(v)).join(',')).join('|');
    if (sig !== last) moved++; last = sig; seen.add(Math.round(page.cam().hdg));
  }
  assert.ok(moved >= 110, `the wire changed in ${moved} of 120 frames of the turn`);
  assert.equal(page.eval(() => window.__g), 0, 'gradients made during the turn');
  return `${moved} of 120 frames redrawn, headings seen ${seen.size}`;
});

// ---- 5: the turn in the recording, replayed with the finger
function swipeTurn(agl, rise) {
  const page = open({ images: () => 'fail' });
  page.pose({ lat: HOVER.lat, lon: HOVER.lon, agl, hdg: 24, pitch: -0.40, frames: 4 });
  let x = 300, y = 500;
  for (let s = 0; s < 6; s++) {   // six swipes of 80 px to the left, each rising `rise` px, as a thumb does
    page.pointer('pointerdown', x, y, { pointerId: 1, pointerType: 'touch' });
    for (let i = 1; i <= 8; i++) { page.pointer('pointermove', x - i * 10, y - i * rise / 8, { pointerId: 1, pointerType: 'touch' }); page.frames(1); }
    page.pointer('pointerup', x - 80, y - rise, { pointerId: 1, pointerType: 'touch' }); page.frames(2);
  }
  page.frames(120);
  const c = page.cam(), hy = H / 2 + Math.tan(c.pitch) * F;
  return { hdg: Math.round(c.hdg), pitch: c.pitch, sky: Math.round(100 * Math.min(H, Math.max(0, hy)) / H), speed: c.speed, agl: Math.round(c.agl) };
}
t.ok('a sideways drag at 178 m turns the view on the spot: heading 024 to about 274, speed 0, height held, tilt kept', () => {
  const r = swipeTurn(178, 0);
  assert.ok(Math.abs(r.hdg - 274) <= 3 && r.speed === 0 && r.agl === 178 && Math.abs(r.pitch + 0.40) < 1e-6, JSON.stringify(r));
  return `heading ${r.hdg}, sky ${r.sky} percent`;
});
t.ok('the same turn with the thumb drifting up (his west frame: heading 275, 69 percent sky): the view stops at the horizon', () => {
  const r = swipeTurn(178, 45);
  assert.ok(Math.abs(r.hdg - 274) <= 3 && r.speed === 0 && r.agl === 178, JSON.stringify(r)); assert.ok(r.pitch <= 1e-6 && r.sky <= 50, JSON.stringify(r));
  return `heading ${r.hdg}, tilt ${r.pitch.toFixed(2)} rad, sky ${r.sky} percent`;
}, { unless: 'the tilt is bounded at level by pilot-stick.js since train 3b (PITCH_UP_MAX); an older tree stops at 0.3 rad' });

await t.done(...pages);
