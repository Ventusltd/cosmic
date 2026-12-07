// Arrival and inspection (N3, FLUID-5): the owner's recordings B, C, E and F replayed on the page's own scripts in node.
//
// Recording B (addendum 19): GRID, Find, a tap on "Abham Substation". The sheet stayed over the view for 21 s of the 23 s
// flight; the arrival was a hover 955 m away (the 277.5 m mapped outline 152 px wide, 39 % of a 390 px screen); the name
// was drawn twice; a chip read "LiDAR unknown here"; a touch of the stick gave 228 km/h in under three seconds.
// Recording C: Thorpe Marsh carried four labels for one place and its card two "Fly here" buttons.
// Recording E (RELAY-1812): tap, card, Fly here, the hover on arrival and a turn on the spot work and must keep working.
// Recording F (addendum 22): Fly here on Chesterfield Substation from 390 km never arrived.
//
// This is the "what is drawn, where is the camera" half of test_pilot_inspect.py's browser journeys, on A2's headless
// harness (RELAY-1916): the same real atlas-v9 rows, the page's own pilot.js and modules, a fixed 60 Hz clock. Layout,
// CSS (the folded card, the 44 px chip) and real touch stay in the browser journeys.
// Run: node tools/explore/theme/headless/test_arrival_inspect.mjs
//      (before the harness is in the tree: PILOT_HEADLESS=<harness folder> PILOT_THEME=<theme folder> node <this file>)
// Pointed at a tree without pilot-inspect.js (the build the recordings were made on: cosmic 1b975ca) the same journeys
// are replayed and the recordings' own numbers are asserted instead: the sheet open for the whole flight, 152 px, two
// labels, two "Fly here", "LiDAR unknown here", 252 km/h after two seconds of throttle, 403,7xx m held until the
// fifteenth second. That is the proof that this instrument sees what the owner filmed.
// A tree without one of N3's hunks reports the checks that need it as xfail and names the hunk; HEADLESS_STRICT=1 makes
// them failures. Apache-2.0.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const HL = process.env.PILOT_HEADLESS ? path.resolve(process.env.PILOT_HEADLESS) : HERE;
if (!fs.existsSync(path.join(HL, 'pilot-headless.mjs'))) {
  console.log(`headless arrival and inspection: skipped, no harness in ${HL} (pkg/A2 brings it; or set PILOT_HEADLESS)`);
  process.exit(0);
}
const { openPage, fixtures, subFeature } = await import(path.join(HL, 'pilot-headless.mjs'));
const { suite, assert } = await import(path.join(HL, 'check.mjs'));
const THEME = process.env.PILOT_THEME ? path.resolve(process.env.PILOT_THEME) : path.resolve(HERE, '..');
const src = f => { try { return fs.readFileSync(path.join(THEME, f), 'utf8'); } catch (e) { return ''; } };

// Real rows of GridAtlas atlas-v9 grid_substations.geojson (© OpenStreetMap contributors, ODbL): [row, name, voltage, lat, lon]
const ROWS = [
  [277, 'Abham Substation', '400000;132000', 50.4716794, -3.7303549],
  [1269, 'Totnes BSP Substation', '132000;33000', 50.4439304, -3.727532],
  [51, 'Bidwell 33kv Solar Park', '33000', 50.4407176, -3.7292589],
  [2470, 'Buckfastleigh Substation', '33000;11000', 50.4804538, -3.7688371],
  [530, 'Thorpe Marsh Substation', '400000', 53.5755438, -1.0894264],
  [3138, 'Thorpe Marsh 275', '275000', 53.5754679, -1.0965654],
  [3446, 'Thorpe Marsh', '66000', 53.5792113, -1.0870602],
  [3459, null, '400000', 53.5786048, -1.0888715],
  [3458, null, '275000', 53.5787355, -1.0857428],
  [1973, 'Trumfleet Generation', '66000', 53.5855016, -1.0791454],
  [1486, 'Kirk Sandall', '66000', 53.5585476, -1.0758338],
  [577, 'Chesterfield Substation', '275000;132000;33000', 53.2244206, -1.3879397]];
const ABHAM = ROWS[0], THORPE = ROWS[4], THORPE275 = ROWS[5], CHESTERFIELD = ROWS[11];
const ABHAM_OUTLINE_M = 277.5;   // the mapped outline's diameter (kuiper-belt@2bc002f1 see-through data, ODbL)
const FX = fixtures({ 'grid_substations.geojson': ROWS.map(r => { const f = subFeature(r[1] || '', 0, r[3], r[4], { voltage: r[2] }); if (!r[1]) delete f.properties.name; return f; }) });

const HUNK = {
  card: /data-p-card-fly/.test(src('pilot.js')) ? undefined : "needs N3's card hunk in pilot.js (WP01): /tmp/vk/build/N3/HUNKS/card.*.diff",
  grid: /Fly there/.test(src('pilot-grid.js')) ? undefined : "needs N3's grid card hunk in pilot-grid.js (WP15B): /tmp/vk/build/N3/HUNKS/grid.*.diff",
  arrival: /Detailed ground \(1 m LiDAR survey\)/.test(src('pilot-arrival.js')) ? undefined : "needs N3's arrival chip hunk in pilot-arrival.js (WP20): /tmp/vk/build/N3/HUNKS/arrival.*.diff",
  lidar: /indexHttp/.test(src('pilot-lidar.js')) && /indexHttp/.test(src('pilot-arrival.js')) ? undefined : "needs N3's hunks in pilot-lidar.js and pilot-arrival.js (WP20): /tmp/vk/build/N3/HUNKS/lidar.*.diff, arrival.*.diff"
};
const FIXED = /P\.module\('inspect'/.test(src('pilot-inspect.js'));
const t = suite(FIXED ? 'arrival and inspection (recordings B, C, E, F)' : 'the recordings B, C and F as filmed (a tree without pilot-inspect.js)');
t.note(`tree ${THEME}; ${FIXED ? 'hunks missing: ' + (Object.entries(HUNK).filter(([, v]) => v).map(([k]) => k).join(', ') || 'none') : 'no inspect module: asserting what the recordings show'}`);

// ---------------------------------------------------------------- the page and the owner's hands
function open(extra = {}) {
  const page = openPage({ theme: THEME, reducedMotion: false, storage: { 'p-grid-on': { 400: true, 275: true, 132: true, 66: true, subs: true } }, ga: FX, ...extra });
  page.until(() => window.PILOT && PILOT.debug().ready, { what: 'the page' });
  if (FIXED) page.until(() => !!PILOT.inspect, { what: 'the inspect module' });
  page.until(() => PILOT.layer('grid')._api.state.subs.state === 'ready', { idle: 250, frames: 400, what: 'the substations file' });
  page.eval(() => {
    window.__n3 = { ev: [] };
    ['depart', 'arrive', 'tap', 'pick'].forEach(k => PILOT.on(k, d => { let c = null; try { c = JSON.parse(JSON.stringify(d === undefined ? null : d)); } catch (e) { c = null; } window.__n3.ev.push({ k, t: performance.now(), d: c }); }));
    return true;
  });
  return page;
}
const events = (page, ...kinds) => page.eval(() => window.__n3.ev).filter(e => kinds.includes(e.k));
const sheetBox = page => [0, Math.round(page.opts.height * 0.36), page.opts.width, Math.round(page.opts.height * 0.64)];   // recording B: the sheet over 36 % to 87 % and more of the height
/** GRID, Grid, Find, the row: the owner's own path in recordings B and C. Returns the page time of the tap. */
function findAndFly(page, text, typed) {
  page.click('#p-cat-grid'); page.frames(2);
  page.click('.p-sheet-row[data-p-panel="grid"]'); page.frames(2);
  page.click('[data-p-grid-tab="find"]'); page.frames(2);
  if (typed) { page.type('#p-grid-q', typed); page.run(400); }   // the list is redrawn 120 ms after the last key
  const jump = page.eval(text => { const b = [...document.querySelectorAll('.p-grid-jump')].find(x => x.textContent.indexOf(text) >= 0); return b ? b.getAttribute('data-p-grid-jump') : null; }, text);
  assert.ok(jump, `Find lists no row for ${text}`);
  page.rect('#p-sheet', sheetBox(page));   // layout is not computed here: say where the open sheet is
  const at = page.now;
  page.click(`[data-p-grid-jump="${jump}"]`);
  return at;
}
/** Frames until the flight is over (at most maxS seconds of page time). Returns { s, top: highest height above ground, v: top speed }. */
function flight(page, at, maxS = 90) {
  let top = 0, v = 0;
  for (let i = 0; i < maxS * 60; i++) {
    page.frames(1);
    if (i % 6 === 0) { const c = page.eval(() => [PILOT.camLL().agl, PILOT.cam.speed]); top = Math.max(top, c[0]); v = Math.max(v, c[1]); }
    if (!page.eval(() => !!PILOT.debug().flight) && events(page, 'arrive').some(e => e.t > at)) return { s: (page.now - at) / 1000, top, v };
  }
  throw new Error(`no arrival in ${maxS} s of page time. ${page.state()}`);
}
const settle = page => page.run(2500);   // the field of view eases back to its resting width in about two seconds
const state = page => page.eval(() => PILOT.inspect.state());
const focal = page => page.shot().view.f;
function drag(page, x0, y0, x1, y1, steps = 12) {
  page.pointer('pointerdown', x0, y0);
  for (let i = 1; i <= steps; i++) { page.pointer('pointermove', x0 + (x1 - x0) * i / steps, y0 + (y1 - y0) * i / steps); page.frames(1); }
  page.pointer('pointerup', x1, y1); page.frames(2);
}
const turn = (a, b) => ((b - a + 540) % 360) - 180;
const deg = r => r * 180 / Math.PI;
const near = (got, want, tol, what) => assert.ok(Math.abs(got - want) <= tol, `${what}: ${got} is not within ${tol} of ${want}`);
const named = (shot, rx) => shot.labelsDrawn.filter(l => rx.test(l.t));
const flyButtons = page => page.eval(() => {
  const c = document.getElementById('card'), b = [...c.querySelectorAll('button')].filter(x => /^fly here$/i.test(x.textContent.trim()));
  return { title: (document.getElementById('c-name') || {}).textContent || '', all: b.length, shown: b.filter(x => x.style.display !== 'none' && !x.hidden).length, there: [...c.querySelectorAll('button')].filter(x => /^fly there$/i.test(x.textContent.trim())).length };
});


// ================================================================ the recordings as filmed (only on a tree without the module)
if (!FIXED) {
  const kmh = page => page.eval(() => PILOT.cam.speed) * 3.6;
  // B
  const B = open(), atB = findAndFly(B, 'Abham Substation');
  let open60 = 0, n = 0;
  for (; n < 5400; n++) { B.frames(1); if (B.eval(() => PILOT.openPanelName() === 'grid' && !document.getElementById('p-sheet').hidden)) open60++; if (!B.eval(() => !!PILOT.debug().flight) && events(B, 'arrive').length) break; }
  const sB = (B.now - atB) / 1000;
  t.ok('B as filmed: the sheet stays over the view for the whole flight (the owner closed it by hand after 21 s)', () => { assert.ok(sB > 15, `flight ${sB}`); assert.ok(open60 / 60 > sB - 0.2, `open ${open60 / 60} s of ${sB} s`); return `open for ${(open60 / 60).toFixed(1)} s of a ${sB.toFixed(1)} s flight`; });
  B.eval(() => { PILOT.closePanel(); return true; }); settle(B);
  const shot = B.shot(), tp = B.project(ABHAM[3], ABHAM[4]), cam = B.cam();
  t.ok('B as filmed: a hover 955 m away, the 277.5 m outline 152 px of 390 (39 %)', () => {
    near(cam.agl, 320, 2, 'height'); near(tp.d, 955, 3, 'slant distance'); const px = ABHAM_OUTLINE_M * shot.view.f / tp.d; near(px, 152, 2, 'outline px'); return `${px.toFixed(0)} px`;
  });
  t.ok('B as filmed: the name is drawn twice', () => { const l = named(shot, /abham/i).map(x => x.group).sort(); assert.deepEqual(l, ['beacon', 'grid-subs']); return l.join(' + '); });
  t.ok('B as filmed: a chip reads "LiDAR unknown here"', () => assert.equal(B.eval(() => /LiDAR unknown here/.test(document.body.textContent)), true));
  drag(B, 150, 660, 150, 380, 14);
  t.ok('B as filmed: a drag only turns the head; upwards it lifts the view above level and the asset slides to the bottom edge', () => {
    const c = B.cam(), p = B.project(ABHAM[3], ABHAM[4]); near(deg(c.pitch), 17.2, 0.5, 'the highest look'); assert.ok(!p || p.y > 0.9 * B.opts.height, JSON.stringify(p)); near(B.eval(() => PILOT.dist(PILOT.camLL().lat, PILOT.camLL().lon, 50.4716794, -3.7303549)), 900, 2, 'the camera has not moved');
    return `looking ${deg(c.pitch).toFixed(0)} degrees above level, the asset at y ${p ? Math.round(p.y) : 'off screen'} of ${B.opts.height}`;
  });
  B.keyDown('w'); B.run(2000); const v2 = kmh(B); B.run(2000); const v4 = kmh(B); B.keyUp('w');
  t.ok('B as filmed: the stick gives 252 km/h in two seconds and 504 km/h in four (recording: 228, then 470)', () => { near(v2, 252, 4, 'km/h at 2 s'); near(v4, 504, 4, 'km/h at 4 s'); return `${v2.toFixed(0)} and ${v4.toFixed(0)} km/h`; });
  // C
  const C = open({ width: 440, height: 800 }), atC = findAndFly(C, 'Thorpe Marsh Substation', 'Thorpe');
  flight(C, atC); C.eval(() => { PILOT.closePanel(); return true; }); settle(C);
  const lc = named(C.shot(), /thorpe marsh/i), camC = C.cam();
  t.ok('C as filmed: heading 345, four labels for the one place', () => { near(camC.hdg, 345, 1, 'heading'); assert.equal(lc.length, 4, JSON.stringify(lc.map(x => [x.t, x.group]))); return lc.map(x => `${x.t} (${x.group})`).join('; '); });
  const pC = C.project(THORPE[3], THORPE[4]); C.eval(p => { PILOT._tap(p.x, p.y); return true; }, pC); C.frames(2);
  t.ok('C as filmed: the card has two "Fly here" buttons', () => { const b = flyButtons(C); assert.equal(b.all, 2, JSON.stringify(b)); return JSON.stringify(b); });
  // F: 390,131 m up, 220 km from the substation (the distance at which the arc's peak is the recording's 13,600 m)
  const Fp = open();
  Fp.eval((la, lo) => { PILOT.flyTo(la, lo, { alt: 390131, dist: 0, hdg: 0, pitch: -1.3, instant: true, beacon: false, source: 'overview' }).catch(() => 0); return true; }, CHESTERFIELD[3] - 220 / 111.195, CHESTERFIELD[4]); Fp.frames(6);
  const pF = Fp.project(CHESTERFIELD[3], CHESTERFIELD[4]); Fp.eval(p => { PILOT._tap(p.x, p.y); return true; }, pF); Fp.frames(2);
  Fp.eval(() => { [...document.getElementById('card').querySelectorAll('button')].filter(x => /^fly here$/i.test(x.textContent.trim())).pop().setAttribute('data-n3-fly', '1'); return true; });
  const atF = Fp.now; Fp.click('[data-n3-fly]');
  Fp.run(5000); const h5 = Fp.cam().agl; Fp.run(10000); const h15 = Fp.cam().agl;
  const rest = flight(Fp, atF, 60);
  t.ok('F as filmed: 403,7xx m from the fifth second to the fifteenth, then the arrival at 20 s that the recording ends before', () => {
    near(h5, 403731, 60, 'height at 5 s'); near(h15, 403731, 60, 'height at 15 s'); near(rest.s, 20.1, 0.3, 'flight seconds');
    return `${Math.round(h5)} m at 5 s, ${Math.round(h15)} m at 15 s, arrival at ${rest.s.toFixed(1)} s with the card ${Fp.eval(() => !document.getElementById('card').hidden) ? 'still' : 'not'} over the view`;
  });
  await t.done(B, C, Fp);
  process.exit(0);
}

// ================================================================ B. GRID, Find, Abham Substation
const B = open();
t.ok('nothing is inspected before a flight is asked for (the opening tour is left alone)', () => { const s = state(B); assert.equal(s.on, false); assert.equal(s.target, null); });
const startB = B.cam();
const atB = findAndFly(B, 'Abham Substation');
B.frames(2);
t.ok('B: the sheet that started the flight has folded away two frames after the tap (recording: over the view for 21 s of 23 s)', () => {
  assert.equal(B.eval(() => PILOT.openPanelName()), null); assert.equal(B.eval(() => document.getElementById('p-sheet').hidden), true);
  assert.ok(B.eval(() => !!PILOT.debug().flight), 'the flight is under way'); assert.equal(state(B).stats.folds, 1);
});
const fB = flight(B, atB);
settle(B);
const camB = B.cam(), stB = state(B), shotB = B.shot(), F = shotB.view.f, tpB = B.project(ABHAM[3], ABHAM[4]);
t.ok('B: the flight ends in a hover beside the asset, at the pose that frames a 400 kV site', () => {
  assert.equal(stB.on, true); assert.equal(stB.target.label, 'Abham Substation'); assert.equal(stB.target.kv, 400);
  assert.equal(B.eval(() => PILOT.cam.speed), 0, 'a hover');
  near(camB.agl, 316, 2, 'height above ground'); near(stB.distance, 506, 2, 'ground distance to the asset'); near(tpB.d, 597, 3, 'slant distance');
  near(deg(camB.pitch), -32, 0.5, 'looking down by');
  return `${fB.s.toFixed(1)} s from ${Math.round(startB.agl)} m over London; ${Math.round(camB.agl)} m up, ${Math.round(stB.distance)} m off, looking down ${(-deg(camB.pitch)).toFixed(0)} degrees`;
});
t.ok('B: the asset is in the middle of the screen and its mapped outline is 62 % of the width (recording: 152 px, 39 %)', () => {
  near(tpB.x, B.opts.width / 2, 3, 'x'); near(tpB.y, B.opts.height / 2, 3, 'y');
  const px = ABHAM_OUTLINE_M * F / tpB.d, old = ABHAM_OUTLINE_M * F / Math.hypot(900, 320);   // pilot-grid.js hoverFor: 320 m up, 900 m off for 275 kV and above
  near(px, 243, 4, 'outline width in px'); near(old, 152, 3, "the recording's pose in this view");
  return `${px.toFixed(0)} px of ${B.opts.width} against ${old.toFixed(0)} px at the old stand-off`;
});
t.ok('B: one label for the place (recording: the name drawn twice, by the target ring and by the grid layer)', () => {
  const l = named(shotB, /abham/i); assert.equal(l.length, 1, JSON.stringify(l.map(x => [x.t, x.group]))); assert.deepEqual(shotB.duplicateLabels(), {});
  return `${l[0].t} (${l[0].group})`;
});
t.ok('B: nothing reads "LiDAR unknown"; the status line says what is not known in plain words', () => {
  assert.equal(B.eval(() => /LiDAR unknown/i.test(document.body.textContent)), false);
  const line = B.eval(() => { const e = document.querySelector('.p-hud-sub[data-key="lidar"]'); return e ? e.textContent : ''; });
  assert.match(line, /^Detailed ground \(1 m LiDAR survey\): /); return line;
}, { unless: HUNK.arrival });
t.ok('B: "Map" goes back to this place in GridAtlas with a link the shared grammar reads', () => {
  const a = B.eval(() => { const a = document.querySelector('.p-inspect-map'); if (!a) return null; const u = new URL(a.getAttribute('href')), d = GRIDNAV.decodeParams(u.search); return { href: a.getAttribute('href'), text: a.textContent, host: u.origin + u.pathname, base: GRIDNAV.APPS.gridatlas, failures: d.failures, lat: d.lat, lon: d.lon, alt: d.alt, project: u.searchParams.get('project'), from: u.searchParams.get('source_app'), zoom: +u.searchParams.get('zoom'), fuse: !!(PILOT.fuse && PILOT.fuse.gridatlasURL) }; });
  assert.ok(a, 'the chip'); assert.match(a.text, /Map/); assert.equal(a.host, a.base); assert.deepEqual(a.failures, []);
  near(a.lat, ABHAM[3], 1e-5, 'latitude'); near(a.lon, ABHAM[4], 1e-5, 'longitude'); assert.equal(a.project, 'Abham Substation'); assert.equal(a.from, 'pilot'); near(a.zoom, a.fuse ? 15.43 : 15.9, 0.3, 'zoom (the hand-off module frames the same ground for this lens: NAVIGATE-CONTRACT.md 6.1)'); near(a.alt, 597, 3, 'the eye distance in metres');
  return a.href;
});
drag(B, 120, 480, 240, 480);   // to the right: 110 px after the 8 px that tell a drag from a tap
const camB2 = B.cam(), tpB2 = B.project(ABHAM[3], ABHAM[4]), stB2 = state(B);
t.ok('B: a drag orbits the asset as See Through does (0.35 degrees a pixel, the asset stays under the crosshair)', () => {
  near(turn(camB.hdg, camB2.hdg), -38.5, 0.6, 'heading change for 110 px'); near(stB2.distance, stB.distance, 1.5, 'distance to the asset'); near(camB2.agl, camB.agl, 1, 'height');
  near(tpB2.x, tpB.x, 2, 'x'); near(tpB2.y, tpB.y, 2, 'y'); assert.equal(stB2.stats.orbits, 1); assert.equal(events(B, 'tap', 'pick').length, 0, 'a drag is not a tap');
  return `heading ${camB.hdg.toFixed(1)} to ${camB2.hdg.toFixed(1)}, still ${Math.round(stB2.distance)} m off`;
});
drag(B, 150, 380, 150, 660, 14);   // down: towards the horizon
const camB3 = B.cam(), tpB3 = B.project(ABHAM[3], ABHAM[4]);
drag(B, 250, 520, 250, 380, 10);   // up again: 126 px after the threshold
const camB4 = B.cam();
t.ok('B: tilting stops 8 degrees below the horizon with the asset still in the middle (recording E: an empty sky), and comes back at 0.25 degrees a pixel', () => {
  near(deg(camB3.pitch), -8, 0.1, 'lowest tilt'); assert.ok(camB3.agl >= 20, `height ${camB3.agl}`); near(tpB3.x, tpB.x, 2, 'x'); near(tpB3.y, tpB.y, 2, 'y'); near(tpB3.d, tpB.d, 3, 'slant distance');
  near(deg(camB4.pitch) - deg(camB3.pitch), -31.5, 0.6, 'tilt for 126 px');
  return `${Math.round(camB3.agl)} m up at the lowest tilt, ${Math.round(camB4.agl)} m after`;
});
B.keyDown('w'); B.run(2000);
const vB = B.eval(() => [PILOT.cam.speed, PILOT.inspect.cap()]);
B.keyUp('w');
t.ok('B: full throttle beside the asset is an inspection speed (recording: 228 km/h within three seconds, 470 km/h within six)', () => {
  assert.equal(vB[1], 12); assert.ok(vB[0] > 0 && vB[0] <= 12.001, `speed ${vB[0]}`); return `${(vB[0] * 3.6).toFixed(1)} km/h after two seconds of full throttle`;
});

// ---------------------------------------------------------------- detailed ground: three facts, three sentences (INDEX point 31)
// The live site publishes no survey index (its publishing workflow has no step for it), so there every arrival is the first case.
const LIDAR = 'http://127.0.0.1:8000/lidar/index.json';
function groundLine(routes) {
  const page = open(routes ? { routes } : {});
  page.eval((la, lo) => { PILOT.flyTo(la, lo, { instant: true, label: 'Abham Substation', source: 'grid' }).catch(() => 0); return true; }, ABHAM[3], ABHAM[4]);
  page.run(1500);
  const out = page.eval(() => { const e = document.querySelector('#hud-x [data-key="lidar"]'), p = document.getElementById('p-arrival'); return { line: e ? e.textContent : null, pill: p ? !p.hidden : false, http: PILOT.lidar && PILOT.lidar.status ? PILOT.lidar.status().indexHttp : undefined, shout: /LiDAR unknown/i.test(document.body.textContent) }; });
  out.asked = page.requests(/lidar\/index\.json/).map(r => r.status || r.outcome); out.page = page;
  return out;
}
const g404 = groundLine(null), gNone = groundLine([{ url: LIDAR, json: { squares: [] } }]), gFail = groundLine([{ url: LIDAR, fail: true }]);
t.ok('ground: the site has no survey index (HTTP 404, the live site today): nothing over the view, and the details say it is not published on this site', () => {
  assert.deepEqual(g404.asked, [404]); assert.equal(g404.pill, false); assert.equal(g404.shout, false); assert.equal(g404.line, 'Detailed ground (1 m LiDAR survey): not published on this site'); return g404.line;
}, { unless: HUNK.arrival || HUNK.lidar });
t.ok('ground: the index answers and lists nothing here: none published for this place', () => {
  assert.equal(gNone.pill, false); assert.equal(gNone.line, 'Detailed ground (1 m LiDAR survey): none published for this place'); return gNone.line;
}, { unless: HUNK.arrival });
t.ok('ground: no answer at all: not known, never "none"', () => {
  assert.equal(gFail.pill, false); assert.match(gFail.line, /^Detailed ground \(1 m LiDAR survey\): not known for this place/); assert.doesNotMatch(gFail.line, /none|not published/); return gFail.line;
}, { unless: HUNK.arrival });

// ================================================================ C. Thorpe Marsh: one place, one label, one way to fly
const C = open({ width: 440, height: 800 });   // the owner's screen in the third recording
const atC = findAndFly(C, 'Thorpe Marsh Substation', 'Thorpe');
flight(C, atC); settle(C);
const shotC = C.shot(), stC = state(C);
t.ok('C: on arrival one label carries the name (recording: four for the one place)', () => {
  assert.equal(stC.on, true); assert.equal(stC.target.label, 'Thorpe Marsh Substation');
  const l = named(shotC, /thorpe marsh/i); assert.equal(l.length, 1, JSON.stringify(l.map(x => [x.t, x.group]))); return `${l[0].t} (${l[0].group}); ${stC.stats.dropped} same-site labels dropped`;
});
const pC = C.project(THORPE[3], THORPE[4]);
C.eval(p => { PILOT._tap(p.x, p.y); return true; }, pC); C.frames(2);
const cardC = flyButtons(C);
t.ok('C: the card of the place you are at offers no flight to it (recording: two "Fly here" buttons)', () => {
  assert.match(cardC.title, /Thorpe Marsh Substation/); assert.equal(cardC.shown, 0, JSON.stringify(cardC)); return JSON.stringify(cardC);
}, { unless: HUNK.card || HUNK.grid });
const otherC = [THORPE275, ROWS[6], ROWS[7], ROWS[8]].map(r => ({ r, p: C.project(r[3], r[4]) })).find(o => o.p && o.p.inside && o.p.y > 90 && o.p.y < 700);
t.ok('C: the card of another site of the same place offers exactly one', () => {
  assert.ok(otherC, 'another substation on screen');
  C.eval(p => { PILOT._tap(p.x, p.y); return true; }, otherC.p); C.frames(2);
  const other = flyButtons(C); assert.doesNotMatch(other.title, /^Thorpe Marsh Substation$/); assert.equal(other.all, 1, JSON.stringify(other)); assert.equal(other.shown, 1); return JSON.stringify(other);
}, { unless: HUNK.card || HUNK.grid });

// ================================================================ E. tap, Fly here, hover, a turn on the spot (must keep working)
const E = open();
E.pose({ lat: 53.5755, lon: -1.07, agl: 900, hdg: 270, pitch: -0.6 }); E.frames(4);
E.tap(195, 560); E.frames(3);
const tapE = events(E, 'tap', 'pick').pop();
const selE = E.eval(() => document.querySelector('.p-goto-chip .p-goto-fly') ? '.p-goto-chip .p-goto-fly' : (document.querySelector('#card [data-p-card-fly]') ? '#card [data-p-card-fly]' : null));
t.ok('E: a tap on the ground offers Fly here', () => { assert.ok(tapE, 'the core reports the tap'); assert.ok(selE, 'a Fly here button'); return `${tapE.k} at ${JSON.stringify(tapE.k === 'tap' ? [tapE.d.lat, tapE.d.lon].map(x => +x.toFixed(5)) : tapE.d.item && tapE.d.item.name)} through ${selE}`; });
const wantE = tapE.k === 'tap' ? tapE.d : tapE.d.item;
const atE = E.now; E.click(selE);
const fE = flight(E, atE); settle(E);
const camE = E.cam(), tpE = E.project(wantE.lat, wantE.lon), stE = state(E);
t.ok('E: Fly here ends in a hover that looks at the tapped point', () => {
  assert.equal(E.eval(() => PILOT.cam.speed), 0); near(tpE.x, 195, 4, 'x'); near(tpE.y, 422, 4, 'y'); assert.equal(stE.on, true, 'hovering beside it');
  assert.equal(stE.plan.pose, null, "bare ground keeps the core's own arrival pose");
  return `${fE.s.toFixed(1)} s; ${Math.round(camE.agl)} m up, ${Math.round(stE.distance)} m off (the core's own pose for a point with no asset)`;
});
let swept = 0, last = camE.hdg, moved = 0;
E.keyDown('d');
for (let i = 0; i < 1500 && Math.abs(swept) < 360; i++) { E.frames(1); const c = E.cam(); swept += turn(last, c.hdg); last = c.hdg; }
E.keyUp('d'); E.frames(3);
const camE2 = E.cam();
moved = Math.hypot((camE2.lat - camE.lat) * 111320, (camE2.lon - camE.lon) * 111320 * Math.cos(camE.lat * Math.PI / 180));
t.ok('E: a full turn on the spot', () => { assert.ok(Math.abs(swept) >= 360, `turned ${swept}`); assert.ok(moved < 2, `moved ${moved} m`); near(camE2.agl, camE.agl, 1, 'height'); return `360 degrees, moved ${moved.toFixed(2)} m`; });

// ================================================================ F. Fly here on Chesterfield Substation from the whole country
const Fp = open();
// the recording's start: 390,131 m up and 220 km from the substation (the distance at which pilot.js's arc peak is the 13,600 m seen)
Fp.eval((la, lo) => { PILOT.flyTo(la, lo, { alt: 390131, dist: 0, hdg: 0, pitch: -1.3, instant: true, beacon: false, source: 'overview' }).catch(() => 0); return true; }, CHESTERFIELD[3] - 220 / 111.195, CHESTERFIELD[4]);
Fp.frames(6);
const highF = Fp.cam(), pF = Fp.project(CHESTERFIELD[3], CHESTERFIELD[4]);
t.ok('F: from 390 km the substation is on screen to tap', () => { near(highF.agl, 390131, 5, 'height'); assert.ok(pF && pF.inside, JSON.stringify(pF)); return `${Math.round(highF.agl)} m up, 220 km away`; });
Fp.eval(p => { PILOT._tap(p.x, p.y); return true; }, pF); Fp.frames(2);
const cardF = flyButtons(Fp);
const selF = Fp.eval(() => { const c = document.getElementById('card'), b = [...c.querySelectorAll('button')].find(x => /^fly here$/i.test(x.textContent.trim()) && x.style.display !== 'none'); if (!b) return null; b.setAttribute('data-n3-fly', '1'); return '[data-n3-fly]'; });
t.ok('F: its card offers one Fly here', () => { assert.match(cardF.title, /Chesterfield Substation/); assert.ok(selF, 'a Fly here button'); assert.equal(cardF.shown, 1, JSON.stringify(cardF)); return JSON.stringify(cardF); }, { unless: HUNK.card || HUNK.grid });
const atF = Fp.now; Fp.click(selF);
const fF = flight(Fp, atF, 120); settle(Fp);
const camF = Fp.cam(), stF = state(Fp), tpF = Fp.project(CHESTERFIELD[3], CHESTERFIELD[4]), shotF = Fp.shot();
t.ok('F: the flight from the whole-country view arrives, framed for a 275 kV site (recording: 403,731 m sixteen seconds later, no arrival)', () => {
  assert.equal(stF.on, true); assert.equal(stF.target.kv, 275); assert.equal(Fp.eval(() => PILOT.cam.speed), 0);
  near(camF.agl, 236, 2, 'height above ground'); near(stF.distance, 378, 2, 'ground distance'); near(tpF.x, 195, 3, 'x'); near(tpF.y, 422, 3, 'y');
  assert.equal(named(shotF, /chesterfield/i).length, 1, 'one label');
  return `${fF.s.toFixed(1)} s, highest ${Math.round(fF.top)} m (it began at ${Math.round(highF.agl)} m); ${Math.round(camF.agl)} m up, ${Math.round(stF.distance)} m off`;
});
t.ok('F: the flight does not climb above where it began', () => { assert.ok(fF.top <= highF.agl * 1.005, `highest ${Math.round(fF.top)} m against a start of ${Math.round(highF.agl)} m`); return `${Math.round(fF.top)} m`; },
  { unless: /oneClockFly/.test(src('pilot-hyperjump.js')) ? undefined : 'the flight itself is WP12B (pkg/WP12: one clock, a flight that starts high descends); this tree has the arc of pilot.js that adds its peak to the higher end' });

await t.done(B, C, E, Fp, g404.page, gNone.page, gFail.page);
