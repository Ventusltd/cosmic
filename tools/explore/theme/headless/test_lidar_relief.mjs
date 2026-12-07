// LiDAR relief layer (LIDAR-1; owner addendum 62: add views and layers, never withdraw; coordinator 01:0xZ, 7 Dec).
//
// The page's own pilot.js and pilot-lidar.js in node, on a fixed clock. A synthetic LiDAR index is served at
// /lidar/index.json and decoded heights are put straight into the reader's tile cache (the harness decodes no
// images): flat marsh at 2 m with a sea wall rising to 6 m, FIXTURE, not real data. It proves:
//  - layer 'lidar-relief' exists and, once LiDAR is on inside TR06, draws the shading over the satellite picture;
//  - the shading is clear on flat ground and where there is no data, and marks the wall's two faces;
//  - it fetches nothing of its own, and draws nothing outside TR06, in another view, or with ?lidar=0;
//  - the credit line carries the label, "survey years vary (composite): not verified against today's site" when the
//    index gives no year, and the years when it does; never an invented year;
//  - a tile that fails is not asked for again within a minute.
// Pixels, blending and frame time stay with the browser and PF1. Run: node tools/explore/theme/headless/test_lidar_relief.mjs
// Apache-2.0.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const HL = process.env.PILOT_HEADLESS ? path.resolve(process.env.PILOT_HEADLESS) : HERE;
if (!fs.existsSync(path.join(HL, 'pilot-headless.mjs'))) {
  console.log(`headless LiDAR relief: skipped, no harness in ${HL}`);
  process.exit(0);
}
const { openPage } = await import(path.join(HL, 'pilot-headless.mjs'));
const { suite, assert } = await import(path.join(HL, 'check.mjs'));
const THEME = process.env.PILOT_THEME ? path.resolve(process.env.PILOT_THEME) : path.resolve(HERE, '..');

const t = suite('LiDAR relief layer over the satellite in TR06 (LIDAR-1)');
const CREDIT = 'Contains Environment Agency information © Environment Agency and/or database right, OGL v3';
const CLEVE = { lat: 51.3382, lon: 0.9405 };     // Cleve Hill 400 kV (GridAtlas point), inside TR06
const THORPE = { lat: 53.5755, lon: -1.0894 };   // far from TR06
const NO_YEAR = "Measured ground, Environment Agency LiDAR 1 m, survey years vary (composite): not verified against today's site";

function txy(lat, lon, z) {
  const n = 2 ** z, r = lat * Math.PI / 180;
  return [(lon + 180) / 360 * n, (1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * n];
}
const [CX, CY] = txy(CLEVE.lat, CLEVE.lon, 16).map(Math.floor);
function index(extra = {}) {
  const tiles = {};
  for (let j = -3; j <= 3; j++) for (let i = -3; i <= 3; i++) tiles[`16/${CX + i}/${CY + j}`] = 18000;
  return { schema: 'cosmic.lidar-index.v1', generated_utc: 'fixture', squares: [Object.assign({
    id: 'TR06', bbox: [0.867816, 51.300375, 1.016963, 51.393777], zooms: [16], encoding: 'terrarium', format: 'png',
    tiles_url: 'tr06/{z}/{x}/{y}.png', tiles, stats: { 16: { count: 49, bytes_mean: 18000 } }, licence: 'OGL-3.0',
    attribution: CREDIT, source: { source: 'FIXTURE (not real data)' } }, extra)] };
}
function open(json, query = '') {
  const page = openPage({ theme: THEME, url: query, routes: [{ url: '/lidar/index.json', json }] });
  page.until(() => PILOT.debug && PILOT.debug().ready, { idle: 250 });
  page.run(4000);                       // the opening flight to the start place ends before the test moves the camera
  return page;
}
// Decoded heights into the reader's cache for the 3x3 z16 tiles round Cleve Hill: 2 m marsh, a sea wall running
// east-west through every tile (rows 100-140, a 6 m crest at row 120), and a no-data corner in the centre tile. The two
// tiles ahead (north) are left out, so the reader asks for one of them and the harness fails it.
function fill(page) {
  return page.eval((cx, cy) => {
    const L = PILOT.lidar, n = 256;
    for (let j = -1; j <= 1; j++) for (let i = -1; i <= 1; i++) {
      const h = new Float32Array(n * n);
      for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
        const d = Math.abs(y - 120);
        h[y * n + x] = d < 20 ? 6 - 4 * d / 20 : 2;
      }
      if (!i && !j) for (let y = 0; y < 40; y++) for (let x = 0; x < 40; x++) h[y * n + x] = NaN;
      L._cache.set(`16/${cx + i}/${cy + j}`, { h, t: Date.now(), loading: false });
    }
    return L._cache.size;
  }, CX, CY);
}
const st = page => page.eval(() => PILOT.lidar.relief.stat());
const credit = page => page.eval(() => document.getElementById('credit').textContent);
const reliefDraws = shot => shot.select({ layer: 'lidar-relief', op: 'drawImage' }).length;

// ---------------------------------------------------------------- A. the layer, on inside TR06
const A = open(index());
t.ok('the LiDAR relief layer exists and is visible by default', () => {
  const l = A.eval(() => { const x = PILOT.layer('lidar-relief'); return x ? { visible: x.visible, title: x.title } : null; });
  assert.ok(l, 'no lidar-relief layer'); assert.equal(l.visible, true); return l.title;
});
A.pose({ lat: CLEVE.lat, lon: CLEVE.lon, agl: 200, hold: true });
fill(A);
const on = A.wait(() => PILOT.lidar.resume());
A.eval(() => PILOT.lidar.gain(1));     // the end of the arrival fade (pilot-arrival.js), done here without the countdown
A.frames(30);
const shotA = A.frames(2).shot(), sA = st(A);
t.ok('inside TR06 with LiDAR on: the shading is laid over the satellite picture', () => {
  assert.equal(on, true); assert.ok(sA.tiles >= 8, `tiles ${sA.tiles}`); assert.ok(sA.tris > 0); assert.ok(reliefDraws(shotA) > 0);
  return `${sA.tiles} tiles, ${sA.tris} triangles, ${reliefDraws(shotA)} image draws in the layer this frame`;
});
t.ok('the label is in the credit line, with no invented year', () => {
  const c = credit(A); assert.ok(c.includes(NO_YEAR), c); assert.ok(c.includes(CREDIT)); return NO_YEAR;
});
const shade = A.eval(() => {
  const n = 256, h = new Float32Array(n * n);
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) { const d = Math.abs(y - 120); h[y * n + x] = d < 20 ? 6 - 4 * d / 20 : 2; }
  for (let x = 0; x < 30; x++) h[5 * n + x] = NaN;
  const px = PILOT.lidar.relief.shade(h, 1.5), at = (x, y) => Array.from(px.slice((y * n + x) * 4, (y * n + x) * 4 + 4));
  return { flat: at(128, 200), north: at(128, 110), south: at(128, 130), nodata: at(10, 5) };
});
t.ok('the shading marks the wall: its north-west-lit face light, the far face dark, flat and no data clear', () => {
  assert.equal(shade.flat[3], 0); assert.equal(shade.nodata[3], 0);
  assert.ok(shade.north[3] > 0 && shade.north[0] === 255, JSON.stringify(shade.north));
  assert.ok(shade.south[3] > 0 && shade.south[0] === 0, JSON.stringify(shade.south));
  return `north face ${JSON.stringify(shade.north)}, south face ${JSON.stringify(shade.south)}`;
});
const asked = A.requests(/\/lidar\/tr06\//).length;
A.frames(240);
t.ok('the relief fetches nothing of its own, and a failed tile is not asked for again within a minute', () => {
  const now = A.requests(/\/lidar\/tr06\//).length;
  assert.ok(asked >= 1, 'the missing tile ahead was never asked for');
  assert.equal(now, asked, `${now - asked} more tile requests in 4 s: a failed tile is retried every frame`);
  return `${now} tile request(s) in all: the reader's own ring, each missing tile once`;
});
A.eval(() => PILOT.setMode('grid')); A.frames(3);
t.ok('in another view (Grid) nothing is drawn', () => { assert.equal(st(A).tris, 0); A.eval(() => PILOT.setMode('sat')); });
A.pose({ lat: THORPE.lat, lon: THORPE.lon, agl: 300, hold: true }); A.frames(40);
t.ok('outside TR06 nothing is drawn and the label goes', () => {
  assert.equal(st(A).tris, 0); assert.ok(!credit(A).includes('Measured ground'), credit(A));
});

// ---------------------------------------------------------------- B. survey years from the index
const B = open(index({ survey_years: [2022, 2019, 2020] }));
B.pose({ lat: CLEVE.lat, lon: CLEVE.lon, agl: 200, hold: true }); fill(B); B.wait(() => PILOT.lidar.resume()); B.eval(() => PILOT.lidar.gain(1)); B.frames(30);
t.ok('with survey years in the index, the label names them', () => {
  const c = credit(B); assert.ok(c.includes('Measured ground, Environment Agency LiDAR 1 m, survey 2019-2022'), c); return 'survey 2019-2022';
});

// ---------------------------------------------------------------- C. off switch
const C = open(index(), '?lidar=0');
C.pose({ lat: CLEVE.lat, lon: CLEVE.lon, agl: 200, hold: true }); fill(C); C.wait(() => PILOT.lidar.resume()); C.eval(() => PILOT.lidar.gain(1)); C.frames(30);
t.ok('?lidar=0: no relief, nothing fetched', () => { assert.equal(st(C).tris, 0); assert.equal(C.requests(/\/lidar\//).length, 0); });

await t.done(A, B, C);
