// node test for gridnav-core.js (CONTRACT.md v1). Run: node /tmp/vk/hwy/CONTRACT/test_gridnav_core.mjs [vendored copies...]
// Extra args: paths to vendored copies in GridAtlas / Drone View; each must be byte-identical to this directory's file.
import { createRequire } from 'node:module';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import assert from 'node:assert/strict';
import vm from 'node:vm';

const here = path.dirname(fileURLToPath(import.meta.url));
const SRC = path.join(here, 'gridnav-core.js');
const require = createRequire(import.meta.url);
const G = require(SRC);
let n = 0;
const ok = (name, fn) => { fn(); n++; };
const near = (a, b, tol, msg) => assert.ok(Math.abs(a - b) <= tol, `${msg}: ${a} vs ${b} (tol ${tol})`);

ok('radius is grid-distance-maths', () => {
  assert.equal(G.R_KM, 6378.137);
  const src = readFileSync(SRC, 'utf8').replace(/Never mix in 6371\.0088|Never 6371\.0088/g, '');
  assert.ok(!/6371/.test(src), 'no 6371 constant may appear in code');
});
ok('haversine', () => {
  // one degree of latitude on R=6378.137 km
  near(G.haversineKm({ lat: 0, lon: 0 }, { lat: 1, lon: 0 }), 6378.137 * Math.PI / 180, 1e-9, '1 deg');
  // London (51.5074,-0.1278) to Edinburgh (55.9533,-3.1883): ~534.5 km on this sphere
  const d = G.haversineKm({ lat: 51.5074, lon: -0.1278 }, { lat: 55.9533, lon: -3.1883 });
  near(d, 534.9, 1.5, 'LON-EDI');
  assert.equal(G.haversineKm({ lat: 52, lon: 1 }, { lat: 52, lon: 1 }), 0);
});
ok('bearing, interpolate, destination', () => {
  near(G.bearingDeg({ lat: 0, lon: 0 }, { lat: 1, lon: 0 }), 0, 1e-9, 'north');
  near(G.bearingDeg({ lat: 0, lon: 0 }, { lat: 0, lon: 1 }), 90, 1e-9, 'east');
  const a = { lat: 51.5, lon: -0.1 }, b = { lat: 55.9, lon: -3.2 };
  const m = G.interpolate(a, b, 0.5);
  near(G.haversineKm(a, m), G.haversineKm(m, b), 1e-6, 'midpoint equidistant');
  const e0 = G.interpolate(a, b, 0), e1 = G.interpolate(a, b, 1);
  near(e0.lat, a.lat, 1e-9, 'f=0'); near(e1.lon, b.lon, 1e-9, 'f=1');
  const dst = G.destination(a, G.bearingDeg(a, b), G.haversineKm(a, b));
  near(dst.lat, b.lat, 1e-6, 'dest lat'); near(dst.lon, b.lon, 1e-6, 'dest lon');
});
ok('flight profile', () => {
  assert.equal(G.flightDurationMs(500, 'hyper', true), 0, 'reduced motion jumps');
  assert.ok(G.flightDurationMs(500, 'hyper') < G.flightDurationMs(500, 'fast'));
  assert.ok(G.flightDurationMs(500, 'fast') < G.flightDurationMs(500, 'normal'));
  assert.ok(G.flightDurationMs(1, 'fast') < G.flightDurationMs(800, 'fast'));
  assert.ok(G.flightDurationMs(1e6, 'normal') <= 15000, 'capped at 3x base');
  assert.equal(G.arcPeakAltitudeM(0.1), 300);
  assert.equal(G.arcPeakAltitudeM(100), 35000);
  assert.equal(G.arcPeakAltitudeM(1e5), 1e6);
  near(G.arcAltitudeM(0, 500, 35000, 800), 500, 1e-9, 'arc start');
  near(G.arcAltitudeM(1, 500, 35000, 800), 800, 1e-6, 'arc end');
  near(G.arcAltitudeM(0.5, 500, 35000, 500), 35000, 1e-6, 'arc peak');
  near(G.easeInOut(0.5), 0.5, 1e-12, 'ease');
});
ok('zoom <-> altitude round trip', () => {
  for (const z of [3, 7.5, 12, 18]) near(G.altitudeToZoom(G.zoomToAltitudeM(z, 52), 52), z, 1e-9, 'z ' + z);
  assert.ok(G.zoomToAltitudeM(3, 54) > 1e6 * 0.5, 'zoom 3 is high above GB');
});
ok('OS grid', () => {
  // OS guide worked example region: TG 51409 13177 (Caister water tower, OS v3.6 annex C)
  const g = G.parseGridRef('TG 51409 13177');
  assert.deepEqual([g.e, g.n, g.digits], [651409, 313177, 10]);
  const w = G.bngToWgs84(g.e, g.n);
  near(w.lat, 52.6580, 0.001, 'lat'); near(w.lon, 1.7160, 0.0005, 'lon (WGS84; OSGB36 is 1.7179)');
  const back = G.wgs84ToBng(w.lat, w.lon);
  near(back.e, g.e, 1e-3, 'e'); near(back.n, g.n, 1e-3, 'n');
  assert.equal(G.gridRef(651409, 313177, 10), 'TG 51409 13177');
  assert.equal(G.refOf(40, 0), '', 'outside GB is empty, not zero');
  assert.throws(() => G.parseGridRef('TG 123'), /odd/);
});
ok('node ids and records', () => {
  for (const id of ['sub:iron-acton-400', 'ukpn:12345', 'line:4ZM-1', 'repd:7654', 'pt:51.50000,-0.10000']) assert.ok(G.isNodeId(id), id);
  for (const id of ['', 'iron acton', 'foo:bar', 'sub:', 'sub:has space']) assert.ok(!G.isNodeId(id), id);
  const r = G.nodeRecord({ id: 'sub:x', name: 'X', lat: 51, lon: -1 });
  assert.deepEqual(Object.keys(r), ['id', 'name', 'kind', 'kv', 'lat', 'lon', 'neighbours', 'source']);
  assert.equal(r.kind, 'substation'); assert.equal(r.kv, null, 'unknown kv is null');
  assert.equal(r.neighbours, null, 'unknown neighbours is null, not []');
  assert.equal(G.nodeRecord({ id: 'sub:x', lat: 51, lon: -1, kv: 0 }).kv, null, 'kv 0 is not a fact');
  assert.equal(G.nodeRecord({ id: 'sub:x', lat: 51, lon: -1, kv: '400' }).kv, 400);
  assert.deepEqual(G.nodeRecord({ id: 'sub:x', lat: 51, lon: -1, neighbours: [] }).neighbours, [], 'known-empty stays []');
  const p = G.nodeRecord({ lat: 51.5, lon: -0.1 });
  assert.equal(p.id, 'pt:51.50000,-0.10000'); assert.equal(p.kind, 'point');
  assert.throws(() => G.nodeRecord({ id: 'sub:x', lat: 99, lon: 0 }), e => e.code === 'BAD_TARGET');
  assert.equal(G.slug('Iron Acton 400kV & 275kV'), 'iron-acton-400kv-and-275kv');
});
ok('parseTarget order and kinds', () => {
  const k = t => G.parseTarget(t).kind;
  assert.equal(k({ id: 'sub:a', lat: 51, lon: 0 }), 'record');
  assert.equal(k({ id: 'sub:a' }), 'id');
  assert.equal(k({ lat: 51, lng: 0 }), 'latlon');
  assert.equal(k({ latitude: 51, longitude: 0 }), 'latlon');
  assert.equal(k('sub:iron-acton'), 'id');
  assert.equal(k('pt:51.5,-0.1'), 'latlon');
  assert.equal(k('51.5, -0.1'), 'latlon');
  assert.equal(k('51.5 -0.1'), 'latlon');
  assert.equal(k('530000, 180000'), 'bng-en');
  assert.equal(k('SW1A 1AA'), 'postcode');
  assert.equal(k('sw1a1aa'), 'postcode');
  assert.equal(k('TQ 30 80'), 'bng-ref');
  assert.equal(k('TQ3080'), 'bng-ref');
  const tq = G.parseTarget('TQ12');
  assert.equal(tq.kind, 'outcode'); assert.equal(tq.alt.kind, 'bng-ref');
  assert.equal(k('M1'), 'outcode');
  assert.equal(k('Iron Acton'), 'name');
  assert.equal(k('Sizewell'), 'name');
  const code = t => { try { G.parseTarget(t); return 'none'; } catch (e) { return e.code; } };
  assert.equal(code(''), 'BAD_TARGET');
  assert.equal(code(null), 'BAD_TARGET');
  assert.equal(code(42), 'BAD_TARGET');
  assert.equal(code({ lat: 95, lon: 0 }), 'OUT_OF_RANGE');
  assert.equal(code('95, 0'), 'OUT_OF_RANGE');
  assert.equal(code({ foo: 1 }), 'BAD_TARGET');
  assert.equal(code('TQ 123'), 'BAD_TARGET');
});
ok('coordRecord', () => {
  const r = G.coordRecord(G.parseTarget('TQ 30 80'));
  assert.equal(r.kind, 'point'); assert.match(r.source, /Helmert/);
  const pt = G.wgs84ToBng(r.lat, r.lon);
  near(pt.e, 530500, 0.01, 'centre of 1 km square e'); near(pt.n, 180500, 0.01, 'centre n');
});

// async resolve
const net = {
  'sub:iron-acton': { id: 'sub:iron-acton', name: 'Iron Acton', kind: 'substation', kv: 400, lat: 51.56, lon: -2.47, neighbours: ['sub:melksham'] },
  'sub:melksham': { id: 'sub:melksham', name: 'Melksham', kind: 'substation', kv: 400, lat: 51.38, lon: -2.14, neighbours: ['sub:iron-acton'] },
  'sub:walpole-a': { id: 'sub:walpole-a', name: 'Walpole', kind: 'substation', kv: 400, lat: 52.7, lon: 0.2 },
  'sub:walpole-b': { id: 'sub:walpole-b', name: 'Walpole', kind: 'substation', kv: 132, lat: 52.7, lon: 0.21 },
};
const hooks = {
  byId: id => net[id] || null,
  byName: q => Object.values(net).filter(r => r.name.toLowerCase().includes(q.toLowerCase())),
  postcode: async q => q === 'SW1A1AA' ? { lat: 51.501, lon: -0.1416, name: 'SW1A 1AA' } : null,
  outcode: async () => { throw new Error('offline'); },
};
const codeOf = p => p.then(() => 'resolved', e => e.code);
const r1 = await G.resolve('sub:iron-acton', hooks); assert.equal(r1.kv, 400); n++;
const r2 = await G.resolve('iron acton', hooks); assert.equal(r2.id, 'sub:iron-acton'); n++;
assert.equal(await codeOf(G.resolve('Walpole', hooks)), 'AMBIGUOUS'); n++;
await G.resolve('Walpole', hooks).catch(e => { assert.equal(e.candidates.length, 2); assert.equal(e.name, 'NavigateError'); }); n++;
assert.equal(await codeOf(G.resolve('sub:nowhere', hooks)), 'UNKNOWN_TARGET'); n++;
assert.equal(await codeOf(G.resolve('Atlantis', hooks)), 'UNKNOWN_TARGET'); n++;
assert.equal(await codeOf(G.resolve('sub:iron-acton', {})), 'NOT_READY'); n++;
assert.equal((await G.resolve('SW1A 1AA', hooks)).name, 'SW1A 1AA'); n++;
assert.equal(await codeOf(G.resolve('ZZ1 1ZZ', hooks)), 'UNKNOWN_TARGET'); n++;
assert.equal(await codeOf(G.resolve('M1', hooks)), 'UNAVAILABLE', 'offline is unavailable, not "not found"'); n++;
assert.equal((await G.resolve('TQ12', hooks)).kind, 'point', 'offline outcode falls back to grid square'); n++;
assert.equal(await codeOf(G.resolve('SW1A 1AA', {})), 'UNAVAILABLE'); n++;
assert.equal((await G.resolve({ lat: 52, lon: 1 })).id, 'pt:52.00000,1.00000'); n++;
assert.equal(await codeOf(G.resolve('', hooks)), 'BAD_TARGET', 'resolve rejects, never throws synchronously'); n++;

ok('URL encode/decode', () => {
  const qs = G.encodeParams({ lat: 51.5612345678, lon: -2.47, zoom: 12, node: 'sub:iron-acton', layers: 'all', mode: 'highway' });
  assert.equal(qs, 'latitude=51.561235&longitude=-2.47&zoom=12&node=sub%3Airon-acton&layers=all&mode=highway');
  const d = G.decodeParams('?' + qs);
  assert.equal(d.lat, 51.561235); assert.equal(d.zoom, 12); assert.equal(d.node, 'sub:iron-acton');
  assert.deepEqual(d.layers, G.LAYERS); assert.equal(d.mode, 'highway'); assert.deepEqual(d.failures, []);
  near(d.alt, G.zoomToAltitudeM(12, 51.561235), 1e-6, 'alt derived from zoom');
  // high camera: zoom derived from alt, alt carried exactly
  const hi = G.encodeParams({ lat: 54, lon: -2, alt: 900000 });
  assert.match(hi, /zoom=5\.22&alt=900000/);
  const dh = G.decodeParams(new URLSearchParams(hi));
  assert.equal(dh.alt, 900000); assert.equal(dh.zoom, 5.22);
  assert.match(G.encodeParams({ lat: 54, lon: -2, alt: 5e6 }), /zoom=3&alt=1000000/, 'ceiling 1000 km');
  // bad values recorded, never silently clamped or zeroed
  const bad = G.decodeParams('latitude=abc&longitude=1&zoom=40&node=evil<script>&layers=400,999&mode=fly&alt=0');
  assert.equal(bad.lat, null); assert.equal(bad.zoom, null); assert.equal(bad.node, null); assert.equal(bad.alt, null);
  assert.deepEqual(bad.layers, ['400']); assert.equal(bad.mode, null);
  assert.equal(bad.failures.length, 6);
  const empty = G.decodeParams('');
  assert.equal(empty.lat, null); assert.deepEqual(empty.failures, []);
  assert.equal(G.decodeParams({ latitude: '', longitude: '' }).lat, null, 'empty string is not 0');
  assert.deepEqual(G.decodeParams({ layers: '132,66,132' }).layers, ['132', '66']);
  assert.throws(() => G.encodeParams({ lat: null, lon: 0 }), e => e.code === 'BAD_TARGET');
});
ok('hand-off links', () => {
  const st = { lat: 51.56, lon: -2.47, zoom: 12, node: 'sub:iron-acton', layers: 'all', mode: 'highway' };
  const toPilot = G.handoffUrl('pilot', st);
  assert.ok(toPilot.startsWith('https://code.globalgrid2050.com/explore-code/pilot/?latitude=51.56&'));
  assert.match(toPilot, /source_app=gridatlas$/);
  const toGa = G.handoffUrl('gridatlas', st);
  assert.ok(toGa.startsWith('https://gridatlas.globalgrid2050.com/?latitude='));
  assert.match(toGa, /source_app=pilot$/);
  const rt = G.decodeParams(new URL(toGa).searchParams);
  assert.equal(rt.node, 'sub:iron-acton'); assert.equal(rt.lat, 51.56); assert.deepEqual(rt.failures, []);
  assert.match(G.handoffUrl('pilot', st, 'http://localhost:8000/pilot.html?x=1'), /pilot\.html\?x=1&latitude=/);
});
ok('browser global (UMD) and ES5 syntax', () => {
  const src = readFileSync(SRC, 'utf8');
  const ctx = { self: {}, Math, Promise, Error, Object, Array, String, Number, RegExp, encodeURIComponent, decodeURIComponent, isFinite };
  ctx.self = ctx; vm.createContext(ctx); vm.runInContext(src, ctx);
  assert.equal(ctx.GRIDNAV.version, G.version);
  assert.ok(!/=>|\blet\b|\bconst\b|`/.test(src.replace(/\/\*[\s\S]*?\*\/|\/\/.*$/gm, '')), 'ES5 only: no arrows, let/const or template strings');
});

// vendoring: every extra path must be byte-identical
const sha = buf => createHash('sha256').update(buf).digest('hex');
const ref = sha(readFileSync(SRC));
for (const p of process.argv.slice(2)) { assert.equal(sha(readFileSync(p)), ref, `${p} differs from canonical gridnav-core.js`); n++; }
console.log(`gridnav-core ${G.version}: ${n} checks passed; sha256 ${ref}`);
