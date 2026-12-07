"""Drone View INSPECT (FLUID-5 lane N3): arrival and inspection, hover beside the asset and look at it.

The numbers are the owner's recordings of the live build (cosmic base/2 = 1b975ca) on 6 December 2026:
  B (17:51) GRID, Find, Abham Substation: the sheet covered 36 to 87 percent of the screen height for about 21 s of a 23 s
    flight; arrival 294 m above ground (320 m over the target, 900 m back), the 277 m compound about a third of the width;
    the name drawn twice; the chip "LiDAR unknown here"; a touch of the stick gave 228 then 470 km/h.
  C (17:56) Thorpe Marsh Substation: four labels for the one place.
  E (18:08) tap, card, Fly here: a hover with speed 0 at the tapped point and a turn on the spot (must keep working).
  F (18:16) Fly here on Chesterfield Substation from 390 km: no arrival in the 16 s recorded.

1. Node, no browser: pilot-inspect.js is loaded against a small stand-in for the core (the same end-pose rule as pilot.js
   flyTo and the same projection), the real gridnav-core.js and the real rows of the public substations file for those
   places. It checks the pose, the fold, the inspection speed, the orbit through the module's own pointer listeners, the
   labels, the card rule and the link to GridAtlas.
2. Browser, 390x844 touch: the same journeys on the built page with a local fixture of the grid files (?ga=), every other
   host aborted. Only through /tmp/vk/build/bin/brun.sh on the build host.
Run: python3 -m pytest -q -x tools/explore/theme/test_pilot_inspect.py
"""
from __future__ import annotations

import functools, http.server, importlib.util, json, os, shutil, socketserver, subprocess, tempfile, threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
THEME = HERE if (HERE / 'inject.py').exists() else Path(os.environ.get('PILOT_THEME', '/home/claude/cosmic/tools/explore/theme'))
MOD = THEME / 'pilot-inspect.js'
NODE = shutil.which('node')

# (feature index in atlas-v9 grid_substations.geojson, name, voltage tag, operator, lat, lon): OpenStreetMap contributors (ODbL), via GridAtlas
ROWS = [
    (277, 'Abham Substation', '400000;132000', None, 50.4716794, -3.7303549),
    (1269, 'Totnes BSP Substation', '132000;33000', 'National Grid Electricity Distribution Plc', 50.4439304, -3.727532),
    (51, 'Bidwell 33kv Solar Park', '33000', 'National Grid Electricity Distribution Plc', 50.4407176, -3.7292589),
    (2470, 'Buckfastleigh Substation', '33000;11000', 'National Grid Electricity Distribution', 50.4804538, -3.7688371),
    (530, 'Thorpe Marsh Substation', '400000', 'National Grid', 53.5755438, -1.0894264),
    (3138, 'Thorpe Marsh 275', '275000', 'National Grid', 53.5754679, -1.0965654),
    (3446, 'Thorpe Marsh', '66000', None, 53.5792113, -1.0870602),
    (3459, None, '400000', None, 53.5786048, -1.0888715),
    (3458, None, '275000', None, 53.5787355, -1.0857428),
    (1973, 'Trumfleet Generation', '66000', None, 53.5855016, -1.0791454),
    (1486, 'Kirk Sandall', '66000', 'YEDL', 53.5585476, -1.0758338),
    (577, 'Chesterfield Substation', '275000;132000;33000', 'National Grid', 53.2244206, -1.3879397),
]
ABHAM, THORPE, CHESTERFIELD = ROWS[0], ROWS[4], ROWS[11]
ABHAM_OUTLINE_M, THORPE_OUTLINE_M = 277.5, 235.0   # mapped outline diameters (kuiper-belt@2bc002f1 see-through data, ODbL)

HARNESS = r'''
var fs = require('fs'), vm = require('vm');
var RAD = Math.PI / 180, ROWS = __ROWS__;
function clamp(v, a, b) { return v < a ? a : v > b ? b : v; }
// ---- a stand-in for the page
var handlers = {}, listeners = {};
var canvas = { clientWidth: 390, clientHeight: 844, style: {}, addEventListener: function (n, fn) { (handlers[n] = handlers[n] || []).push(fn); } };
var sheetRow = { id: 'a row in the sheet' }, mapPoint = { id: 'pv' }, docEv = {};
var sheet = { hidden: true, contains: function (t) { return t === sheetRow; }, getBoundingClientRect: function () { return { left: 6, right: 384, top: 304, bottom: 734, width: 378, height: 430 }; } };
var bodyCls = { 'p-card-off': 1 }, cardButtons = [];
var cardX = { querySelectorAll: function () { return cardButtons; } };
function mkEl(tag) { var e = { tag: tag, attrs: {}, ev: {}, style: {}, className: '', textContent: '',
  setAttribute: function (k, v) { this.attrs[k] = String(v); }, getAttribute: function (k) { return this.attrs[k]; },
  addEventListener: function (n, fn) { this.ev[n] = fn; } }; return e; }
global.document = { referrer: '', activeElement: null, addEventListener: function (n, fn) { docEv[n] = fn; }, getElementById: function (id) { return id === 'pv' ? canvas : id === 'p-sheet' ? sheet : id === 'c-x' ? cardX : null; },
  createElement: mkEl,
  body: { classList: { contains: function (k) { return !!bodyCls[k]; }, add: function (k) { bodyCls[k] = 1; }, remove: function (k) { delete bodyCls[k]; } } } };
global.window = { innerWidth: 390, innerHeight: 844, addEventListener: function (n, fn) { listeners[n] = fn; }, document: global.document };
global.window.GRIDNAV = require('__GRIDNAV__');
global.setTimeout = function (fn) { fn(); return 0; };   // the one deferred step (the link after an arrival) runs at once here
// ---- a stand-in for the core (pilot.js): floating origin, pinhole camera, flyTo's end pose, the events
var bus = {}, layers = [], labels = [], hud = {}, readyQ = [], calls = [], openName = null, closed = 0;
var lat0 = 51.5, lon0 = -0.12, kx = 111320 * Math.cos(lat0 * RAD);
var cam = { x: 0, y: 0, z: 233, yaw: 0, pitch: -0.32, speed: 0 }, Wd = 390, Ht = 844, F = Math.max(Wd, Ht) * 0.62;
function dest(lat, lon, brg, m) { var b = brg * RAD, d = m / 6378137, p1 = lat * RAD, p2 = Math.asin(Math.sin(p1) * Math.cos(d) + Math.cos(p1) * Math.sin(d) * Math.cos(b));
  return [p2 / RAD, lon + Math.atan2(Math.sin(b) * Math.sin(d) * Math.cos(p1), Math.cos(d) - Math.sin(p1) * Math.sin(p2)) / RAD]; }
function setOrigin(lat, lon) { var c = P.toLatLon(cam.x, cam.y); lat0 = lat; lon0 = lon; kx = 111320 * Math.cos(lat0 * RAD); var q = P.fromLatLon(c[0], c[1]); cam.x = q[0]; cam.y = q[1]; }
function project(lat, lon, alt) {
  var p = P.fromLatLon(lat, lon), sy = Math.sin(cam.yaw), cy = Math.cos(cam.yaw), sp = Math.sin(cam.pitch), cp = Math.cos(cam.pitch);
  var dx = p[0] - cam.x, dy = p[1] - cam.y, dz = (alt == null ? 0 : alt) - cam.z;
  var x = dx * cy + dy * -sy, y = dx * -sy * sp + dy * -cy * sp + dz * cp, d = dx * sy * cp + dy * cy * cp + dz * sp;
  return d < 2 ? null : { x: Wd / 2 + x * F / d, y: Ht / 2 - y * F / d, d: d };
}
var SB = { n: ROWS.length, lat: new Float64Array(ROWS.length), lon: new Float64Array(ROWS.length), cls: new Uint16Array(ROWS.length), named: new Uint8Array(ROWS.length), name: [] };
ROWS.forEach(function (r, i) { var mx = Math.max.apply(null, String(r[2]).split(';').map(Number));
  SB.lat[i] = r[4]; SB.lon[i] = r[5]; SB.cls[i] = mx >= 350000 ? 400 : mx >= 200000 ? 275 : mx >= 100000 ? 132 : mx >= 50000 ? 66 : 33; SB.named[i] = r[1] ? 1 : 0; SB.name.push(r[1] || 'Substation (unnamed in OSM)'); });
var gridLayer = { _api: { subs: function () { return SB; } } };
var P = global.window.PILOT = {
  cam: cam,
  module: function () { return P; },
  on: function (n, fn) { (bus[n] = bus[n] || []).push(fn); }, emit: function (n, d) { (bus[n] || []).slice().forEach(function (fn) { fn(d); }); },
  ready: function (fn) { readyQ.push(fn); },
  fromLatLon: function (lat, lon) { return [(lon - lon0) * kx, (lat - lat0) * 111320]; },
  toLatLon: function (x, y) { return [lat0 + y / 111320, lon0 + x / kx]; },
  ground: function () { return 0; },
  dist: function (la1, lo1, la2, lo2) { var a = Math.sin((la2 - la1) * RAD / 2), b = Math.sin((lo2 - lo1) * RAD / 2), h = a * a + Math.cos(la1 * RAD) * Math.cos(la2 * RAD) * b * b;
    return 6378137 * 2 * Math.atan2(Math.sqrt(h), Math.sqrt(1 - h)); },
  bearing: function (la1, lo1, la2, lo2) { var y = Math.sin((lo2 - lo1) * RAD) * Math.cos(la2 * RAD), x = Math.cos(la1 * RAD) * Math.sin(la2 * RAD) - Math.sin(la1 * RAD) * Math.cos(la2 * RAD) * Math.cos((lo2 - lo1) * RAD);
    return ((Math.atan2(y, x) / RAD) % 360 + 360) % 360; },
  camLL: function () { var ll = P.toLatLon(cam.x, cam.y); return { lat: ll[0], lon: ll[1], alt: cam.z, agl: cam.z, hdg: ((cam.yaw / RAD) % 360 + 360) % 360, pitch: cam.pitch, speed: cam.speed }; },
  flyTo: function (lat, lon, o) {   // the end pose exactly as pilot.js flyTo computes it; the flight itself is a cut
    o = o || {}; calls.push({ lat: lat, lon: lon, o: JSON.parse(JSON.stringify(o)) });
    var c = P.camLL(), dkm = P.dist(c.lat, c.lon, lat, lon) / 1000;
    var sd = o.dist == null ? 800 : Math.max(0, +o.dist || 0), agl = clamp(o.alt == null ? 230 : +o.alt || 0, 15, 1000000);
    var hdg = o.hdg != null ? +o.hdg : (dkm > 0.05 ? P.bearing(c.lat, c.lon, lat, lon) : c.hdg);
    if (o.hdg == null && !o._swoop && dkm > 0.05) sd = Math.min(sd, dkm * 500);
    var e = sd > 0 ? dest(lat, lon, hdg + 180, sd) : [lat, lon];
    var pitch = clamp(o.pitch != null ? +o.pitch : (sd > 0 ? -Math.atan2(agl, sd) : -1.45), -1.45, 0.3);
    var info = { lat: lat, lon: lon, source: o.source ? String(o.source) : '', id: o.id == null ? null : o.id };
    P.emit('depart', info);
    setOrigin(lat, lon);
    var q = P.fromLatLon(e[0], e[1]); cam.x = q[0]; cam.y = q[1]; cam.z = agl; cam.yaw = hdg * RAD; cam.pitch = pitch; cam.speed = 0;
    P.emit('arrive', info);
    return Promise.resolve(info);
  },
  label: function (t, x, y, o) { labels.push({ t: String(t), x: x, y: y, o: o || {} }); return true; },
  addLayer: function (l) { layers.push(l); layers.sort(function (a, b) { return a.order - b.order; }); return l; },
  layer: function (id) { return id === 'grid' ? gridLayer : null; },
  hud: function (slot, el) { hud[slot] = el; },
  steer: function (fn) { return typeof fn === 'function'; },
  openPanelName: function () { return openName; }, closePanel: function () { openName = null; sheet.hidden = true; closed++; }
};
var coreFly = P.flyTo;
vm.runInThisContext(fs.readFileSync('__MODULE__', 'utf8'), { filename: 'pilot-inspect.js' });
var I = P.inspect, T = I._t, out = {};
function view() { return { w: Wd, h: Ht, f: F, project: project }; }
function frame() { P.emit('frame', { dt: 0.016, now: 0 }); var v = view(); layers.forEach(function (l) { l.draw(null, v, 0); }); return v; }
function fire(n, e) { (handlers[n] || []).forEach(function (fn) { fn(e); }); }
function openSheet(name) { openName = name; sheet.hidden = false; }
function touchAt(target) { docEv.pointerdown({ target: target }); }   // the finger goes down on a row of the sheet, or on the map
function row(name) { return ROWS.filter(function (r) { return r[1] === name; })[0]; }
function london() { lat0 = 51.5072; lon0 = -0.1276; kx = 111320 * Math.cos(lat0 * RAD); cam.x = 0; cam.y = 0; cam.z = 233; cam.yaw = 0; cam.pitch = -0.32; cam.speed = 0; }
function widthPx(lat, lon, diam) {   // on-screen width of a ground span of diam metres through the target, across the line of sight
  var kx2 = 111320 * Math.cos(lat * RAD), ex = Math.cos(cam.yaw) * diam / 2, ey = -Math.sin(cam.yaw) * diam / 2;
  var a = project(lat + ey / 111320, lon + ex / kx2, 0), b = project(lat - ey / 111320, lon - ex / kx2, 0); return Math.hypot(a.x - b.x, a.y - b.y); }
function slant(lat, lon) { var c = P.camLL(); return Math.hypot(P.dist(c.lat, c.lon, lat, lon), cam.z); }
function gridLabels(v) {   // what pilot-grid.js queues: named substations in view, nearest first, then the core's beacon label
  var near = []; for (var i = 0; i < SB.n; i++) { if (!SB.named[i]) continue; var p = v.project(SB.lat[i], SB.lon[i], null); if (p && p.x > -20 && p.y > -20 && p.x < Wd + 20 && p.y < Ht + 20 && p.d < (SB.cls[i] >= 275 ? 6000 : 3000)) near.push({ i: i, p: p }); }
  near.sort(function (a, b) { return a.p.d - b.p.d; });
  near.forEach(function (o) { P.label(SB.name[o.i], o.p.x, o.p.y, { pri: 40 + SB.cls[o.i] / 100, d: o.p.d, r: 6, group: 'grid-subs', key: 'gs:' + o.i }); });
}
function beaconLabel(v, lat, lon, text) { var q = v.project(lat, lon, 160); if (q) P.label(text, q.x, q.y, { pri: 100, color: '#00ffff', r: 4, weight: 700, max: 40, group: 'beacon', key: 'beacon' }); }

// ---- 0. before the app is ready: the opening flight folds nothing and starts no inspection
openSheet('menu'); touchAt(sheetRow); coreFly.call(P, 51.5072, -0.1276, { hdg: 20, dist: 800, alt: 230, pitch: -0.26, label: 'London', source: 'place', id: 0 });
out.opening = { closed: closed, on: I.state().on, chip: !!hud['left:inspect'] };
openName = null; sheet.hidden = true;
readyQ.forEach(function (fn) { fn(P); });

// ---- 1. recording B: GRID, Find, Abham Substation (pilot-grid.js fly(): class 400 -> alt 320, dist 900, source 'grid')
var A = row('Abham Substation');
// the pose of the recording, for comparison
coreFly.call(P, A[4], A[5], { alt: 320, dist: 900, label: A[1], source: 'grid' });
out.before = { slant: slant(A[4], A[5]), widthPx: widthPx(A[4], A[5], __ABHAM_M__), agl: cam.z };
cam.x = 0; cam.y = 0; cam.z = 92; cam.yaw = 93 * RAD; cam.pitch = -0.2; lat0 = 51.37; lon0 = 1.13; kx = 111320 * Math.cos(lat0 * RAD);   // 92 m, heading 093, as the take begins
// a flight nobody started from the sheet (a key, a script, another module) leaves an open sheet alone; so does the tour's Next
calls.length = 0; closed = 0; openSheet('grid'); touchAt(mapPoint);
P.flyTo(A[4], A[5], { alt: 320, dist: 900, label: A[1], source: 'api' });
out.notFromSheet = { closed: closed, open: openName };
touchAt(sheetRow); coreFly.call(P, 51.5072, -0.1276, { hdg: 20, dist: 800, alt: 230, pitch: -0.26, label: 'London', source: 'place', id: 0 });
out.tourNext = { closed: closed, open: openName };
cam.x = 0; cam.y = 0; cam.z = 92; cam.yaw = 93 * RAD; cam.pitch = -0.2; lat0 = 51.37; lon0 = 1.13; kx = 111320 * Math.cos(lat0 * RAD);
calls.length = 0; closed = 0; openSheet('grid'); touchAt(sheetRow);                    // the tap on the Find row
P.flyTo(A[4], A[5], { alt: 320, dist: 900, label: A[1], source: 'grid' });
var v = frame(), tp = project(A[4], A[5], 0), st = I.state();
out.abham = { closed: closed, sheetOpen: openName, passed: calls[0].o, slant: slant(A[4], A[5]), agl: cam.z, pitchDeg: cam.pitch / RAD, target: [tp.x, tp.y],
  widthPx: widthPx(A[4], A[5], __ABHAM_M__), on: st.on, kind: st.target.kind, kv: st.target.kv, diam: st.target.diam, zone: st.target.zone, cap: st.cap, chip: hud['left:inspect'] ? hud['left:inspect'].attrs.href : null,
  chipText: hud['left:inspect'] ? hud['left:inspect'].textContent : null, link: I.mapLink() };
out.abham.decoded = global.window.GRIDNAV.decodeParams(out.abham.link.split('?')[1]);
// labels at the arrival
labels.length = 0; gridLabels(v); beaconLabel(v, A[4], A[5], A[1]);
out.abham.labels = labels.map(function (l) { return { t: l.t, color: l.o.color || '#fff', group: l.o.group, pri: l.o.pri }; });

// ---- 2. the inspection speed: 504 km/h on the stick at the arrival (recording B: 228 then 470 km/h within 5 s)
cam.speed = 140; frame(); out.speed = { atArrival: cam.speed, capKmh: I.cap() * 3.6 };
var keep = { x: cam.x, y: cam.y };
function atDist(d) { var q = P.fromLatLon(A[4], A[5]); cam.x = q[0]; cam.y = q[1] - d; cam.speed = 140; frame(); return { speed: cam.speed, cap: I.cap(), on: I.state().on }; }
var ri = st.target.zone;
out.speed.inside = atDist(ri * 0.5); out.speed.edge = atDist(ri); out.speed.mid = atDist(ri * 1.5); out.speed.out = atDist(ri * 2.05);
out.speed.lawLimit = (function () { P.law = {}; atDist(ri * 0.5); var l = P.law.limit; delete P.law; return l; })();

// ---- 3. orbit: a drag while hovering (See Through: 0.35 deg a pixel of bearing, 0.25 deg a pixel of tilt, distance held)
// a hop from nearby first: the stand-off is cut to half the way, the height makes it up, the frame is the same
calls.length = 0; P.flyTo(A[4], A[5], { alt: 320, dist: 900, label: A[1], source: 'grid' });
out.nearHop = { passed: calls[0].o, slant: slant(A[4], A[5]), widthPx: widthPx(A[4], A[5], __ABHAM_M__), pitchDeg: cam.pitch / RAD };
london(); P.flyTo(A[4], A[5], { alt: 320, dist: 900, label: A[1], source: 'grid' }); frame();
var y0 = cam.yaw, p0 = cam.pitch, s0 = slant(A[4], A[5]);
fire('pointerdown', { pointerId: 1, pointerType: 'touch', button: 0, clientX: 195, clientY: 600 });
fire('pointermove', { pointerId: 1, clientX: 199, clientY: 600 });
out.orbit = { beforeThreshold: [cam.yaw - y0, cam.pitch - p0] };
fire('pointermove', { pointerId: 1, clientX: 205, clientY: 600 });   // past 8 px: the orbit begins here, from zero
cam.yaw += 0.04; cam.pitch -= 0.03;                                    // what the core's own look does in the same event, before this module's listener
fire('pointermove', { pointerId: 1, clientX: 305, clientY: 600 });   // 100 px to the right
var t1 = project(A[4], A[5], 0);
out.orbit.right = { dYawDeg: (cam.yaw - y0) / RAD, dPitchDeg: (cam.pitch - p0) / RAD, target: [t1.x, t1.y], slant: slant(A[4], A[5]), orbiting: I.state().orbiting };
fire('pointermove', { pointerId: 1, clientX: 305, clientY: 660 });   // 60 px down: the camera goes down, the view flattens
var t2 = project(A[4], A[5], 0);
out.orbit.down = { pitchDeg: cam.pitch / RAD, target: [t2.x, t2.y], slant: slant(A[4], A[5]), agl: cam.z };
fire('pointermove', { pointerId: 1, clientX: 305, clientY: 1400 });  // far past the limit: never above 8 degrees down
out.orbit.floor = { pitchDeg: cam.pitch / RAD, horizonY: Ht / 2 + Math.tan(cam.pitch) * F, agl: cam.z };
fire('pointermove', { pointerId: 1, clientX: 305, clientY: -2000 }); // and never past 83 degrees down
out.orbit.top = { pitchDeg: cam.pitch / RAD };
fire('pointerup', { pointerId: 1 });
var pose = [cam.x, cam.y, cam.z, cam.yaw, cam.pitch];
fire('pointerdown', { pointerId: 2, pointerType: 'touch', button: 0, clientX: 100, clientY: 500 });
fire('pointerdown', { pointerId: 3, pointerType: 'touch', button: 0, clientX: 300, clientY: 500 });   // a second finger: the pinch is the core's
fire('pointermove', { pointerId: 2, clientX: 160, clientY: 500 });
out.orbit.twoFingers = [cam.x, cam.y, cam.z, cam.yaw, cam.pitch].every(function (x, i) { return x === pose[i]; });
fire('pointerup', { pointerId: 2 }); fire('pointerup', { pointerId: 3 });
cam.speed = 30; fire('pointerdown', { pointerId: 4, pointerType: 'touch', button: 0, clientX: 195, clientY: 600 });
fire('pointermove', { pointerId: 4, clientX: 295, clientY: 600 }); fire('pointerup', { pointerId: 4 });
out.orbit.whileMoving = [cam.x, cam.y, cam.z, cam.yaw, cam.pitch].every(function (x, i) { return x === pose[i]; });
cam.speed = 0;
out.orbit.api = I.orbit(-100, 0); out.orbit.apiYawDeg = (cam.yaw - pose[3]) / RAD;
out.orbit.count = I.state().stats.orbits;

// ---- 4. recording C: Thorpe Marsh Substation, four labels for the one place
var TM = row('Thorpe Marsh Substation');
openSheet('grid'); closed = 0; london(); touchAt(sheetRow);
P.flyTo(TM[4], TM[5], { alt: 320, dist: 900, label: TM[1], source: 'grid' });
v = frame(); labels.length = 0; gridLabels(v); beaconLabel(v, TM[4], TM[5], TM[1]);
out.thorpe = { closed: closed, labels: labels.map(function (l) { return { t: l.t, color: l.o.color || '#fff', group: l.o.group }; }) };
// the recording's own view (320 m up, 900 m back), with this module's label rule and without it
Wd = 440; Ht = 800; F = Math.max(Wd, Ht) * 0.62;   // the owner's phone in Safari: about 440 x 800 CSS pixels of page
london(); P.flyTo(TM[4], TM[5], { alt: 320, dist: 900, label: TM[1], source: 'grid', frame: false });
out.thorpe.recordingHdg = Math.round(P.camLL().hdg);
v = frame(); labels.length = 0; gridLabels(v); beaconLabel(v, TM[4], TM[5], TM[1]);
out.thorpe.atRecordingPose = labels.map(function (l) { return l.t; });
(function () { var raw = []; var keepLabel = P.label; P.label = function (t) { raw.push(String(t)); return true; };
  var near = []; for (var i = 0; i < SB.n; i++) { if (!SB.named[i]) continue; var p = v.project(SB.lat[i], SB.lon[i], null); if (p && p.x > -20 && p.y > -20 && p.x < Wd + 20 && p.y < Ht + 20 && p.d < (SB.cls[i] >= 275 ? 6000 : 3000)) near.push(SB.name[i]); }
  out.thorpe.withoutRule = near.concat([TM[1]]); P.label = keepLabel; })();
Wd = 390; Ht = 844; F = Math.max(Wd, Ht) * 0.62;

// ---- 5. the card that starts a flight folds; the card of the asset being inspected offers no flight to it
delete bodyCls['p-card-off'];
P.flyTo(TM[4], TM[5], { dist: 600, label: TM[1], source: 'card', id: 'grid-sub-530' });
out.card = { folded: !!bodyCls['p-card-off'] };
cardButtons = [mkEl('button'), mkEl('button')];
P.emit('pick', { layer: 'grid-subs', item: { lat: TM[4], lon: TM[5], title: TM[1] } });
out.card.hereHidden = cardButtons.map(function (b) { return b.style.display; });
cardButtons = [mkEl('button')];
P.emit('pick', { layer: 'grid-subs', item: { lat: row('Kirk Sandall')[4], lon: row('Kirk Sandall')[5], title: 'Kirk Sandall' } });
out.card.otherHidden = cardButtons.map(function (b) { return b.style.display || ''; });

// ---- 6. recording E: tap, card, Fly here to a bare point: untouched pose, a hover, no speed cap
calls.length = 0;
P.flyTo(52.0665, -0.48247, { dist: 600, label: 'Tapped point', source: 'card' });
frame(); st = I.state();
out.point = { passed: calls[0].o, on: st.on, kind: st.target.kind, diam: st.target.diam, cap: st.cap, speed: cam.speed, link: I.mapLink() };
cam.speed = 60; frame(); out.point.speedKept = cam.speed; cam.speed = 0;

// ---- 7. recording F: Fly here on Chesterfield Substation from 390 km
var C = row('Chesterfield Substation');
london(); cam.z = 390720; cam.pitch = -1.2; calls.length = 0;
P.flyTo(C[4], C[5], { dist: 600, label: C[1], source: 'card', id: 'grid-sub-577' });
v = frame(); st = I.state(); tp = project(C[4], C[5], 0);
out.chesterfield = { passed: calls[0].o, agl: cam.z, on: st.on, kv: st.target.kv, target: [tp.x, tp.y], cap: st.cap };

// ---- 8. what is left alone
function passes(o) { london(); calls.length = 0; P.flyTo(A[4], A[5], o); return calls[0].o; }
out.alone = {
  heading: passes({ alt: 320, dist: 600, hdg: 40, label: 'a line', source: 'grid' }),
  pitch: passes({ alt: 230, dist: 800, pitch: -0.26, source: 'place' }),
  patrolHop: passes({ alt: 320, dist: 250, source: 'hyperjump', label: A[1] }),
  navigateDefault: passes({ alt: 260, dist: 700, source: 'hyperjump', label: A[1] }),
  noBeacon: passes({ alt: 500, dist: 0, hdg: 10, pitch: -1.2, beacon: false, source: 'overview-back' })
};
out.alone.noBeaconOn = I.state().on;
// a module takes the camera for a route (PILOT.steer): the inspection ends and the cap is lifted
(function () { var steered = 0; P.steer = (function (inner) { return inner; })(P.steer);
  london(); P.flyTo(A[4], A[5], { alt: 320, dist: 900, label: A[1], source: 'grid' }); frame();
  var before = { on: I.state().on, cap: I.cap() };
  P.steer(function () { return { speed: 100 }; }); cam.speed = 100; frame();
  out.steer = { before: before, on: I.state().on, cap: I.cap() === Infinity ? 'none' : I.cap(), speed: cam.speed, chip: !!hud['left:inspect'] }; cam.speed = 0; })();
P.flyTo(A[4], A[5], { alt: 400000, dist: 300000, hdg: 0, pitch: -1.2, fast: false, beacon: false, source: 'overview' }); out.alone.overviewOn = I.state().on;
I.size(function (lat, lon, k) { return k.kind === 'substation' ? 277.5 : null; });
out.provider = passes({ alt: 320, dist: 900, label: A[1], source: 'grid' });
I.size(null);
// a link that lands before the substations file is loaded: the caller says what stands there (a hand-off with a node id)
(function () { var keepSubs = gridLayer._api.subs; gridLayer._api.subs = function () { return null; };
  out.cold = { bare: passes({ source: 'handoff', label: A[1], _swoop: true }), kv: passes({ source: 'handoff', label: A[1], kv: 400, _swoop: true }), kvOn: I.state().target.kind,
               metres: passes({ source: 'repd', label: 'A solar farm', id: '1234', alt: 300, dist: 700, frame: 900 }) };
  gridLayer._api.subs = keepSubs; })();
P.fuse = { gridatlasURL: function (s) { return 'fuse:' + s.lat.toFixed(4) + ',' + s.lon.toFixed(4) + ',' + (s.node || ''); } };
london(); P.flyTo(A[4], A[5], { alt: 320, dist: 900, label: A[1], source: 'grid' }); out.fuseLink = I.mapLink(); delete P.fuse;

// ---- 9. the pure parts
out.pure = {
  pose390: [400, 275, 132, 66, 33].map(function (k) { var p = T.framePose(T.CFG.SIZE[k], 390, 844, 523.28); return [k, Math.round(p.alt), Math.round(p.dist), Math.round(p.slant)]; }),
  pose1280: (function () { var p = T.framePose(356, 1280, 800, 793.6); return [Math.round(p.alt), Math.round(p.dist), Math.round(p.slant)]; })(),
  tiny: (function () { var p = T.framePose(17, 390, 844, 523.28); return [Math.round(p.alt), Math.round(p.dist), Math.round(p.slant)]; })(),
  caps: [[100, 534, 356], [534, 534, 356], [801, 534, 356], [1068, 534, 356], [50, 150, 59], [50, 150, 20], [50, 150, null]].map(function (a) { var c = T.speedCap(a[0], a[1], a[2]); return c === Infinity ? 'none' : Math.round(c * 100) / 100; }),
  stems: ['Thorpe Marsh Substation', 'Thorpe Marsh 275', 'Thorpe Marsh', 'Totnes BSP Substation', 'Totnes Substation', 'Abham Substation', 'Bidwell 33kv Solar Park', 'Substation 132kV'].map(T.stem),
  step: (function () { var s = T.orbitStep({ yaw: 1, pitch: -0.5 }, 100, 40); return [(s.yaw - 1) / RAD, (s.pitch + 0.5) / RAD]; })(),
  query: T.mapQuery({ lat: 53.5755438, lon: -1.0894264, alt: 500, node: 'sub:thorpe-marsh-400' }, { name: 'Thorpe Marsh Substation' }),
  queryRepd: T.mapQuery({ lat: 53.58, lon: -1.08, alt: 800 }, { name: 'Thorpe Marsh Power Station - Battery', repd: '12453' }),
  queryPoint: T.mapQuery({ lat: 52.0665, lon: -0.48247, alt: 640 }, {})
};
out.stats = I.state().stats;
console.log(JSON.stringify(out));
'''


def _run_node(tmp_path: Path) -> dict:
    js = (HARNESS.replace('__ROWS__', json.dumps(ROWS)).replace('__GRIDNAV__', str(THEME / 'gridnav-core.js'))
          .replace('__MODULE__', str(MOD)).replace('__ABHAM_M__', str(ABHAM_OUTLINE_M)))
    f = tmp_path / 'inspect_harness.js'; f.write_text(js)
    r = subprocess.run([NODE, str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-3000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


@pytest.fixture(scope='module')
def sim(tmp_path_factory):
    if not NODE:
        pytest.skip('node unavailable')
    return _run_node(tmp_path_factory.mktemp('inspect'))


# ---------------------------------------------------------------- 1. node
def test_module_is_in_the_house_form():
    js = MOD.read_text()
    assert js.lstrip().startswith('/*') and "P.module('inspect'" in js and 'if (!P) return;' in js
    assert 'https://gridatlas.globalgrid2050.com/' in js           # the one host named, already allow-listed
    assert 'requestAnimationFrame' not in js and 'setInterval' not in js and 'fetch(' not in js   # no clock of its own, no network
    assert (THEME / 'pilot-inspect.css').read_text().count('transition') == 0 and 'animation' not in (THEME / 'pilot-inspect.css').read_text().replace('no motion', '')


def test_the_sheet_that_starts_a_flight_folds_away(sim):
    assert sim['opening'] == {'closed': 0, 'on': False, 'chip': False}     # the opening flight: nothing folds, nothing begins
    assert sim['notFromSheet'] == {'closed': 0, 'open': 'grid'}            # a flight that the sheet did not start leaves it open
    assert sim['tourNext'] == {'closed': 0, 'open': 'grid'}                # the place tour steps through its list inside the sheet
    a = sim['abham']
    assert a['closed'] == 1 and a['sheetOpen'] is None                      # recording B: open for about 21 s of a 23 s flight
    assert sim['thorpe']['closed'] == 1
    assert sim['card']['folded'] is True                                    # recording F: the card stayed over the flight it started


def test_arrival_frames_the_asset(sim):
    b, a = sim['before'], sim['abham']
    # the recording's pose: 320 m over the target and 900 m back; the 277.5 m outline is 152 px of 390 (39 percent)
    assert abs(b['slant'] - 955.2) < 1 and abs(b['widthPx'] - 152) < 2 and b['agl'] == 320
    # now: a class 400 site (356 m, the 75th centile) seen 32 degrees down; the same outline is 243 px (62 percent)
    assert a['passed']['alt'] == 316 and a['passed']['dist'] == 506 and a['passed']['source'] == 'grid' and a['passed']['label'] == 'Abham Substation'
    assert abs(a['slant'] - 597) < 2 and a['agl'] == 316 and abs(a['pitchDeg'] + 32) < 0.2
    assert abs(a['target'][0] - 195) < 1 and abs(a['target'][1] - 422) < 1          # the asset on the crosshair
    assert 235 < a['widthPx'] < 250 and a['widthPx'] / b['widthPx'] > 1.55
    assert a['on'] is True and a['kind'] == 'substation' and a['kv'] == 400 and a['diam'] == 356 and a['zone'] == 534
    p = sim['pure']
    assert p['pose390'] == [[400, 316, 506, 597], [275, 236, 378, 446], [132, 122, 195, 230], [66, 77, 124, 146], [33, 52, 84, 99]]
    assert p['pose1280'] == [198, 317, 374]          # a wide screen is bound by its height: half of it at most
    assert p['tiny'] == [40, 57, 70]                 # never nearer than 70 m nor lower than 40 m
    # a module that knows the mapped outline (277.5 m for Abham) gives the exact frame
    assert sim['provider']['alt'] == 247 and sim['provider']['dist'] == 395
    # a hop from 267 m away: the core cuts the stand-off to half the way; the height makes it up, so the frame is the same
    n = sim['nearHop']
    assert n['passed']['dist'] == 506 and n['passed']['alt'] > 560 and abs(n['slant'] - 597) < 3 and abs(n['widthPx'] - a['widthPx']) < 3 and n['pitchDeg'] < -70


def test_inspection_speed_near_the_asset(sim):
    s = sim['speed']
    # recording B: a touch of the stick at the arrival read 228 then 470 km/h; the core's top speed without FAST is 504 km/h
    assert s['atArrival'] == 12 and abs(s['capKmh'] - 43.2) < 0.01
    assert s['inside']['speed'] == 12 and s['edge']['speed'] == 12
    assert abs(s['mid']['cap'] - 29) < 0.01 and s['mid']['speed'] == s['mid']['cap'] and s['mid']['on'] is True
    assert s['out']['cap'] is None and s['out']['speed'] == 140 and s['out']['on'] is False     # beyond twice the zone: no cap (JSON null = Infinity), the inspection is over
    assert s['lawLimit'] == 12                                                                  # the speed law reads the same number
    assert sim['pure']['caps'] == [12, 12, 29, 'none', 5.9, 3, 'none']


def test_a_drag_orbits_the_asset_as_see_through_does(sim):
    o = sim['orbit']
    assert o['beforeThreshold'] == [0, 0]
    r = o['right']
    assert abs(r['dYawDeg'] + 35) < 1e-6 and abs(r['dPitchDeg']) < 1e-6 and r['orbiting'] is True      # 100 px: 35 degrees, the core's own look replaced
    assert abs(r['target'][0] - 195) < 0.5 and abs(r['target'][1] - 422) < 0.5 and abs(r['slant'] - 597) < 2
    d = o['down']
    assert abs(d['pitchDeg'] + 17) < 0.2 and abs(d['target'][0] - 195) < 0.5 and abs(d['target'][1] - 422) < 0.5 and abs(d['slant'] - 597) < 2
    assert abs(o['floor']['pitchDeg'] + 8) < 1e-6 and o['floor']['horizonY'] < 422 - 70 and o['floor']['agl'] > 80   # the ground always fills the lower screen
    assert abs(o['top']['pitchDeg'] + 83.08) < 0.05
    assert o['twoFingers'] is True and o['whileMoving'] is True
    assert o['api'] is True and abs(o['apiYawDeg'] - 35) < 1e-6 and o['count'] == 2
    assert [round(x, 6) for x in sim['pure']['step']] == [-35.0, 10.0]


def test_one_place_one_label(sim):
    a = sim['abham']['labels']
    named = [l for l in a if l['t'] == 'Abham Substation']
    assert len(named) == 1 and named[0]['color'] == '#00ffff' and named[0]['group'] == 'grid-subs' and named[0]['pri'] == 100   # recording B: twice
    t = sim['thorpe']
    assert t['recordingHdg'] == 345                                                                                                    # the recording's own heading
    assert sorted(x for x in t['withoutRule'] if 'Thorpe' in x) == ['Thorpe Marsh', 'Thorpe Marsh 275', 'Thorpe Marsh Substation', 'Thorpe Marsh Substation']   # recording C: four
    for got in (t['labels'], [{'t': x} for x in t['atRecordingPose']]):
        tm = [l['t'] for l in got if 'thorpe marsh' in l['t'].lower()]
        assert tm == ['Thorpe Marsh Substation'], got
    assert t['labels'][[l['t'] for l in t['labels']].index('Thorpe Marsh Substation')]['color'] == '#00ffff'
    assert sim['pure']['stems'] == ['thorpe marsh', 'thorpe marsh', 'thorpe marsh', 'totnes', 'totnes', 'abham', 'bidwell solar park', '']
    assert sim['stats']['merged'] >= 3 and sim['stats']['dropped'] >= 3


def test_the_card_of_the_asset_you_are_at_offers_no_flight_to_it(sim):
    assert sim['card']['hereHidden'] == ['none', 'none'] and sim['card']['otherHidden'] == ['']


def test_back_to_the_map_is_the_contract_link(sim):
    a = sim['abham']
    assert a['chipText'] == '‹ Map' and a['chip'] == a['link']
    assert a['link'] == ('https://gridatlas.globalgrid2050.com/?latitude=50.471679&longitude=-3.730355&zoom=15.9&alt=597'
                         '&project=Abham%20Substation&source_app=pilot'), a['link']
    d = a['decoded']
    assert d['failures'] == [] and d['lat'] == 50.471679 and d['lon'] == -3.730355 and d['zoom'] == 15.9 and d['alt'] == 597
    p = sim['pure']
    assert p['query'] == 'latitude=53.575544&longitude=-1.089426&zoom=16.05&alt=500&node=sub%3Athorpe-marsh-400&project=Thorpe%20Marsh%20Substation&source_app=pilot'
    assert p['queryRepd'].endswith('&repd_ref=12453&project=Thorpe%20Marsh%20Power%20Station%20-%20Battery&source_app=pilot')
    assert p['queryPoint'].endswith('&project=Place%20from%20Drone%20View&source_app=pilot')
    assert sim['fuseLink'].startswith('fuse:50.4717,-3.7304')            # one URL builder once the hand-off module is loaded


def test_what_already_works_is_left_alone(sim):
    pt = sim['point']       # recording E: tap, card, Fly here: the caller's own pose, a hover, no cap on a bare point
    assert pt['passed'] == {'dist': 600, 'label': 'Tapped point', 'source': 'card'} and pt['on'] is True and pt['kind'] == 'point'
    assert pt['diam'] is None and pt['cap'] is None and pt['speed'] == 0 and pt['speedKept'] == 60
    al = sim['alone']
    assert al['heading'] == {'alt': 320, 'dist': 600, 'hdg': 40, 'label': 'a line', 'source': 'grid'}
    assert al['pitch'] == {'alt': 230, 'dist': 800, 'pitch': -0.26, 'source': 'place'}
    assert al['patrolHop']['alt'] == 320 and al['patrolHop']['dist'] == 250
    assert al['navigateDefault']['alt'] == 316 and al['navigateDefault']['dist'] == 506
    assert al['noBeacon']['alt'] == 500 and al['noBeacon']['dist'] == 0 and al['noBeaconOn'] is False and al['overviewOn'] is False
    assert sim['steer'] == {'before': {'on': True, 'cap': 12}, 'on': False, 'cap': 'none', 'speed': 100, 'chip': False}, sim['steer']
    co = sim['cold']        # before the substations file is in: a bare link keeps the core's pose; one that names the class is framed
    assert 'alt' not in co['bare'] and 'dist' not in co['bare']
    assert co['kv']['alt'] == 316 and co['kv']['dist'] == 506 and co['kvOn'] == 'substation'
    assert co['metres']['alt'] == 800 and co['metres']['dist'] == 1280


def test_fly_here_from_the_whole_country_view_arrives_framed(sim):
    c = sim['chesterfield']     # recording F: 390,720 m up; the flight is the core's (WP12B: one clock); the arrival is this module's
    assert c['passed']['alt'] == 236 and c['passed']['dist'] == 378 and c['passed']['source'] == 'card' and c['passed']['id'] == 'grid-sub-577'
    assert c['agl'] == 236 and c['on'] is True and c['kv'] == 275 and abs(c['target'][0] - 195) < 1 and abs(c['target'][1] - 422) < 1
    assert abs(c['cap'] - 12) < 1e-9


# ---------------------------------------------------------------- 1b. the recordings on the page's own scripts in node (A2's headless harness)
HEADLESS = HERE / 'headless' / 'test_arrival_inspect.mjs'


def _harness():
    env = os.environ.get('PILOT_HEADLESS')
    for d in ([Path(env)] if env else []) + [HERE / 'headless']:
        if (d / 'pilot-headless.mjs').exists():
            return d
    return None


@pytest.mark.skipif(NODE is None, reason='node unavailable')
def test_the_recordings_replayed_on_the_real_core_without_a_browser():
    """Recordings B, C, E and F on pilot.js and every module, 60 frames a second, no browser and no slot (about 20 s)."""
    h = _harness()
    if h is None:
        pytest.skip('the headless harness (pkg/A2: headless/pilot-headless.mjs) is not in this tree; set PILOT_HEADLESS to its folder')
    if (HERE / 'headless' / 'test_headless.py').exists() and not os.environ.get('PILOT_HEADLESS'):
        pytest.skip("run by headless/test_headless.py, the harness's own runner (one case per headless/test_*.mjs)")
    env = dict(os.environ, PILOT_HEADLESS=str(h), PILOT_THEME=str(THEME), HEADLESS_QUIET='1')
    r = subprocess.run([NODE, str(HEADLESS)], capture_output=True, text=True, timeout=600, env=env)
    assert r.returncode == 0, (r.stdout + r.stderr)[-3000:]
    last = r.stdout.strip().splitlines()[-1]
    assert 'arrival and inspection' in last and 'checks passed' in last, r.stdout[-2000:]


# ---------------------------------------------------------------- 2. browser (390x844, touch; only through brun.sh)
def _chromium():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return None
    for c in sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome')):
        return str(c)
    return ''


CH = _chromium()
needs_browser = pytest.mark.skipif(CH is None, reason='Playwright unavailable')


def _feature(i, name, volt, op, lat, lon):
    pr = {'voltage': volt}
    if name:
        pr['name'] = name
    if op:
        pr['operator'] = op
    return {'type': 'Feature', 'id': f'grid_substations:{i}', 'properties': pr, 'geometry': {'type': 'Point', 'coordinates': [lon, lat]}}


def _line(name, kv, pts):
    return {'type': 'Feature', 'properties': {'name': name, 'voltage': str(kv * 1000)}, 'geometry': {'type': 'LineString', 'coordinates': [[lo, la] for la, lo in pts]}}


FX = {
    'grid_substations.geojson': [_feature(*r) for r in ROWS],
    'grid_400kv.geojson': [_line('Fixture 400 kV route A', 400, [(ABHAM[4] + 0.02, ABHAM[5] + 0.03), (ABHAM[4], ABHAM[5]), (ABHAM[4] - 0.02, ABHAM[5] + 0.02)]),
                           _line('Fixture 400 kV route T', 400, [(THORPE[4] - 0.03, THORPE[5] + 0.01), (THORPE[4], THORPE[5]), (THORPE[4] + 0.03, THORPE[5] - 0.02)])],
    'grid_275kv.geojson': [], 'grid_132kv.geojson': [], 'grid_66kv.geojson': [],
}


@pytest.fixture(scope='module')
def served():
    spec = importlib.util.spec_from_file_location('inject_inspect', THEME / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    tmp = Path(tempfile.mkdtemp(prefix='pilot-inspect-test-'))
    vers = inj.copy_assets(tmp)
    inj.sync_pilot(tmp, vers)
    (tmp / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    (tmp / 'favicon.ico').write_bytes(b'')
    (tmp / 'theme' / 'play-index.json').write_text('{}')
    (tmp / 'fx').mkdir()
    for n, fs in FX.items():
        (tmp / 'fx' / n).write_text(json.dumps({'type': 'FeatureCollection', 'features': fs}))

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(tmp)))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{srv.server_address[1]}/pilot/index.html?ga=/fx/'
    srv.shutdown(); shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(**({'executable_path': CH} if CH else {}))
        yield b
        b.close()


INSTR = r'''(() => {
  const P = window.PILOT, T = window.__n3 = { ev: [], proj: [], pts: [] };
  ['depart', 'arrive', 'tap', 'pick', 'inspect:state'].forEach(n => P.on(n, d => T.ev.push({ k: n, t: performance.now(), d: d ? JSON.parse(JSON.stringify(d)) : null })));
  P.addLayer({ id: 'n3-test', order: 99, wide: true, draw(g, v) { T.w = v.w; T.h = v.h; T.proj = T.pts.map(p => v.project(p[0], p[1], null)); } });
})()'''


class Page:
    def __init__(self, browser, url, w=390, h=844):
        self.ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=True, is_mobile=True, device_scale_factor=1)
        self.ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') else r.abort())
        self.pg = self.ctx.new_page(); self.errs = []
        self.pg.on('pageerror', lambda e: self.errs.append(str(e)))
        self.pg.goto(url)
        self.pg.wait_for_function('window.PILOT && PILOT.debug && PILOT.debug().ready && !PILOT.debug().flight && PILOT.inspect', timeout=40000)
        self.pg.evaluate("PILOT.layer('grid')._api.load('subs')")
        self.pg.wait_for_function("!!PILOT.layer('grid')._api.subs()", timeout=20000)
        self.pg.evaluate(INSTR)
        self.pg.wait_for_timeout(300)
        self.cdp = self.ctx.new_cdp_session(self.pg)

    def ev(self, js, arg=None):
        return self.pg.evaluate(js, arg) if arg is not None else self.pg.evaluate(js)

    def frames(self, n=4):
        self.pg.evaluate(f"new Promise(r => {{ let k = {n}; const f = () => (--k > 0 ? requestAnimationFrame(f) : r()); requestAnimationFrame(f); }})")

    def tap(self, x, y):
        self.pg.touchscreen.tap(x, y)

    def centre(self, sel):
        return self.ev("s => { const r = document.querySelector(s).getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }", sel)

    def drag(self, x0, y0, x1, y1, steps=12):   # one finger, real touch events
        pt = lambda x, y: [{'x': x, 'y': y, 'id': 1, 'radiusX': 8, 'radiusY': 8, 'force': 0.5}]
        self.cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': pt(x0, y0)})
        for i in range(1, steps + 1):
            self.cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': pt(x0 + (x1 - x0) * i / steps, y0 + (y1 - y0) * i / steps)})
            self.pg.wait_for_timeout(16)
        self.cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
        self.frames(3)

    def project(self, pts):
        self.ev("p => { window.__n3.pts = p; }", pts); self.frames(3)
        return self.ev("window.__n3.proj")

    def mid(self):
        return self.ev("[window.__n3.w / 2, window.__n3.h / 2]")

    def on_crosshair(self, p, tol=24):
        m = self.mid()
        return bool(p) and abs(p['x'] - m[0]) < tol and abs(p['y'] - m[1]) < tol

    def hold_key(self, key, ms):
        self.pg.keyboard.down(key); self.pg.wait_for_timeout(ms)

    def cam(self):
        return self.ev("(() => { const c = PILOT.camLL(); return { lat: c.lat, lon: c.lon, agl: c.agl, hdg: c.hdg, pitch: PILOT.cam.pitch, speed: PILOT.cam.speed }; })()")

    def find_and_fly(self, text, typed=None):
        """GRID, Grid, Find, the row: the owner's own path in recordings B and C."""
        self.tap(*self.centre('#p-cat-grid'))
        self.pg.wait_for_selector('.p-sheet-row[data-p-panel="grid"]', state='visible', timeout=5000)
        self.tap(*self.centre('.p-sheet-row[data-p-panel="grid"]'))
        self.pg.wait_for_selector('[data-p-grid-tab="find"]', state='visible', timeout=5000)
        self.tap(*self.centre('[data-p-grid-tab="find"]'))
        if typed:
            self.pg.fill('#p-grid-q', typed)
            self.pg.wait_for_timeout(450)   # the list is redrawn 120 ms after the last key
        row = self.pg.locator('.p-grid-jump', has_text=text).first
        row.wait_for(state='visible', timeout=8000)
        b = row.bounding_box()
        self.ev("() => { PILOT._timeScale = 10; window.__n3.t0 = performance.now(); }")
        self.tap(b['x'] + b['width'] / 2, b['y'] + b['height'] / 2)

    def arrived(self, timeout=40000):
        self.pg.wait_for_function("!PILOT.debug().flight && window.__n3.ev.some(e => e.k === 'arrive')", timeout=timeout)
        self.ev("() => { PILOT._timeScale = 1; }"); self.frames(4)

    def close(self):
        self.ctx.close()


def _hdg_delta(a, b):
    return (b - a + 540) % 360 - 180


CARD_JS = """(() => { const c = document.getElementById('card'); const b = [...c.querySelectorAll('button')].filter(x => /^fly here$/i.test(x.textContent.trim()));
  return { title: document.getElementById('c-name').textContent, n: b.length, shown: b.filter(x => x.offsetParent !== null).length, core: c.querySelectorAll('[data-p-card-fly]').length,
           coords: (c.innerText.match(/53\\.57554/g) || []).length, off: document.body.classList.contains('p-card-off') }; })()"""


def _journey_b(P, m):
    """Recording B: GRID, Find, Abham Substation; then look round it and touch the stick."""
    P.find_and_fly('Abham Substation')
    P.pg.wait_for_function("window.__n3.ev.some(e => e.k === 'depart')", timeout=5000)
    P.frames(2)
    m['sheet'] = [P.ev("PILOT.openPanelName()"), P.ev("document.getElementById('p-sheet').hidden")]
    P.arrived()
    m['flight_s'] = P.ev("(window.__n3.ev.filter(e => e.k === 'arrive').pop().t - window.__n3.t0) / 1000") * 10
    m['cam'] = P.cam(); m['st'] = P.ev("PILOT.inspect.state()")
    m['tp'] = P.project([[ABHAM[4], ABHAM[5]]])[0]; m['mid'] = P.mid()
    m['drawn'] = P.ev("PILOT.labels().drawn")
    m['text'] = 'LiDAR unknown' in P.ev("document.body.innerText"); m['pill_hidden'] = P.ev("document.getElementById('p-arrival').hidden")
    m['chip'] = P.ev("(() => { const a = document.querySelector('.p-inspect-map'); if (!a) return null; const r = a.getBoundingClientRect(); return [a.getAttribute('href'), r.width, r.height, a.textContent]; })()")
    m['decode'] = P.ev("(() => { const a = document.querySelector('.p-inspect-map'); return a ? GRIDNAV.decodeParams(new URL(a.href).search).failures : null; })()")
    P.drag(120, 480, 240, 480, steps=12)                    # right: 110 px after the 8 px threshold
    m['cam2'] = P.cam(); m['tp2'] = P.project([[ABHAM[4], ABHAM[5]]])[0]; m['st2'] = P.ev("PILOT.inspect.state()")
    m['taps'] = [e['k'] for e in P.ev("window.__n3.ev") if e['k'] in ('tap', 'pick')]
    P.drag(150, 380, 150, 660, steps=14)                    # down: towards the horizon, never past 8 degrees
    m['cam3'] = P.cam(); m['tp3'] = P.project([[ABHAM[4], ABHAM[5]]])[0]
    P.drag(250, 520, 250, 380, steps=10)                    # up again: 126 px after the threshold, 31.5 degrees
    m['cam4'] = P.cam()
    P.hold_key('w', 2000)                                   # full throttle, as the forward stick
    m['v'] = P.ev("PILOT.cam.speed"); m['cap'] = P.ev("PILOT.inspect.cap()")
    P.pg.keyboard.up('w'); P.ev("() => { PILOT.stop(); }")


def _journey_c(P, m):
    """Recording C: Thorpe Marsh Substation; then the cards."""
    P.find_and_fly('Thorpe Marsh Substation', typed='Thorpe')
    P.arrived()
    m['sheet'] = P.ev("PILOT.openPanelName()")
    m['drawn'] = P.ev("PILOT.labels().drawn")
    pts = P.project([[THORPE[4], THORPE[5]], [ROWS[6][4], ROWS[6][5]]]); m['pts'] = pts
    P.ev("p => PILOT._tap(p.x, p.y)", pts[0]); P.frames(2)
    m['card'] = P.ev(CARD_JS)
    if pts[1]:
        P.ev("p => PILOT._tap(p.x, p.y)", pts[1]); P.frames(2)
        m['other'] = P.ev(CARD_JS)


def _journey_e(P, m):
    """Recording E: tap the ground, Fly here, hover, turn on the spot."""
    P.tap(195, 540)
    P.pg.wait_for_selector('.p-goto-chip .p-goto-fly, #card [data-p-card-fly]', state='visible', timeout=5000)
    evs = [e for e in P.ev("window.__n3.ev") if e['k'] in ('tap', 'pick')]      # bare ground, or a marker that happened to be under the finger
    m['tapped'] = evs[-1]['d'] if evs[-1]['k'] == 'tap' else evs[-1]['d']['item']
    sel = '.p-goto-chip .p-goto-fly' if P.ev("!!document.querySelector('.p-goto-chip .p-goto-fly')") else '#card [data-p-card-fly]'
    m['via'] = sel
    P.ev("() => { PILOT._timeScale = 10; }")
    P.tap(*P.centre(sel))
    P.arrived()
    m['cam'] = P.cam(); m['st'] = P.ev("PILOT.inspect.state()")
    m['arr'] = [e for e in P.ev("window.__n3.ev") if e['k'] == 'arrive'][-1]['d']
    P.hold_key('d', 1200); P.pg.keyboard.up('d')
    P.frames(3)
    m['cam2'] = P.cam()


def _journey_f(P, m):
    """Recording F: Fly here on Chesterfield Substation from 390 km."""
    P.ev("() => PILOT.flyTo(52.9, -1.1, { alt: 390720, dist: 0, hdg: 336, pitch: -1.3, instant: true, beacon: false, source: 'overview' })")
    P.frames(4)
    m['high'] = P.cam()['agl']
    P.ev("""() => { PILOT.card({ cap: 'SUBSTATION 275 KV CLASS', title: 'Chesterfield Substation', lat: 53.2244206, lon: -1.3879397, id: 'grid-sub-577',
             html: '<div class="p-grid-card"><p><b>275 / 132 / 33 kV</b> · National Grid</p></div>' }); window.__n3.ev.length = 0; PILOT._timeScale = 10; window.__n3.t0 = performance.now(); }""")
    P.tap(*P.centre('#card [data-p-card-fly]'))
    P.pg.wait_for_function("window.__n3.ev.some(e => e.k === 'depart')", timeout=5000)
    m['card_off'] = P.ev("document.body.classList.contains('p-card-off')")
    P.arrived(60000)
    m['flight_s'] = P.ev("(window.__n3.ev.filter(e => e.k === 'arrive').pop().t - window.__n3.t0) / 1000") * 10
    m['cam'] = P.cam(); m['st'] = P.ev("PILOT.inspect.state()")
    m['tp'] = P.project([[CHESTERFIELD[4], CHESTERFIELD[5]]])[0]; m['mid'] = P.mid()


@pytest.fixture(scope='module')
def journeys(served, browser):
    """All four journeys in one browser session; what each measured is kept even when a step fails, and written to $N3_DUMP."""
    out = {}
    for name, fn in (('b', _journey_b), ('c', _journey_c), ('e', _journey_e), ('f', _journey_f)):
        m = {}; P = None
        try:
            P = Page(browser, served); fn(P, m)
        except Exception as e:   # noqa: BLE001 - reported by the test that reads this journey
            m['error'] = repr(e)[:1500]
        finally:
            if P is not None:
                m['errs'] = list(P.errs); P.close()
        out[name] = m
    dump = os.environ.get('N3_DUMP')
    if dump:
        Path(dump).write_text(json.dumps(out, indent=1, default=str))
    return out


def _near(p, mid, tol=24):
    return bool(p) and abs(p['x'] - mid[0]) < tol and abs(p['y'] - mid[1]) < tol


@needs_browser
def test_browser_recording_b_find_abham(journeys):
    m = journeys['b']
    assert 'error' not in m, m
    # the sheet folds as the flight starts (recording B: it covered 36 to 87 percent of the height for about 21 s)
    assert m['sheet'] == [None, True], m['sheet']
    c, st = m['cam'], m['st']
    assert c['speed'] == 0 and st['on'] is True and st['target']['kind'] == 'substation' and st['target']['kv'] == 400, (c, st)
    assert abs(c['agl'] - 316) < 2 and abs(st['distance'] - 506) < 3, (c, st)          # was 320 m over the target and 900 m back
    assert _near(m['tp'], m['mid']), (m['tp'], m['mid'])                                # the asset under the crosshair
    # one label, not two; no chip a newcomer cannot read; the way back to the map
    assert [d['group'] for d in m['drawn'] if d['t'] == 'Abham Substation'] == ['grid-subs'], m['drawn']
    assert m['text'] is False and m['pill_hidden'] is True
    href = m['chip']
    # one URL builder: pilot-fuse.js (A5) when it is in the page, which names the same ground for this lens (zoom 15.43;
    # NAVIGATE-CONTRACT.md 6.1), else the contract's encoder here
    assert href and (href[0].startswith('https://gridatlas.globalgrid2050.com/?latitude=50.471679&longitude=-3.730355&zoom=15.9&alt=597')
                     or href[0].startswith('https://gridatlas.globalgrid2050.com/?latitude=50.47168&longitude=-3.73035&zoom=15.4')) and href[0].endswith('&project=Abham%20Substation&source_app=pilot'), href
    assert href[1] >= 44 and href[2] >= 44 and href[3] == '‹ Map' and m['decode'] == [], (href, m['decode'])
    # a drag orbits the asset: 0.35 degrees a pixel, the asset stays under the crosshair, the distance is held
    c2, st2 = m['cam2'], m['st2']
    d = _hdg_delta(c['hdg'], c2['hdg'])
    assert -42.5 < d < -36, (d, c, c2)
    assert abs(c2['pitch'] - c['pitch']) < 1e-6 and _near(m['tp2'], m['mid']), (c2, m['tp2'])
    assert abs(st2['distance'] - st['distance']) < 6 and abs(c2['agl'] - c['agl']) < 3 and st2['stats']['orbits'] == 1, st2
    assert m['taps'] == [], m['taps']                                                    # a drag is not a tap
    c3 = m['cam3']
    assert abs(c3['pitch'] + 0.1396) < 0.002 and _near(m['tp3'], m['mid']) and c3['agl'] > 60, (c3, m['tp3'])
    assert abs(m['cam4']['pitch'] - (-0.1396 - 126 * 0.25 * 3.141592653589793 / 180)) < 0.02, m['cam4']
    # the stick near the asset: recording B read 228 then 470 km/h; now the inspection speed
    assert m['cap'] == 12 and 6 < m['v'] <= 14, (m['v'], m['cap'])                       # 43 km/h, a frame's acceleration at most above it
    assert not m['errs'], m['errs']
    print(f"N3 recording B: flight clock {m['flight_s']:.1f} s; arrival {c['agl']:.0f} m up, {st['distance']:.0f} m back; stick 2 s: {m['v'] * 3.6:.0f} km/h")


@needs_browser
def test_browser_recording_c_thorpe_marsh_one_label_one_fly_here(journeys):
    m = journeys['c']
    assert 'error' not in m, m
    assert m['sheet'] is None
    assert [d['t'] for d in m['drawn'] if 'thorpe marsh' in d['t'].lower()] == ['Thorpe Marsh Substation'], m['drawn']      # recording C: four
    # its card: one Fly here in all, hidden because this is the asset being inspected; the coordinates once
    assert m['card'] == {'title': 'Thorpe Marsh Substation', 'n': 1, 'shown': 0, 'core': 0, 'coords': 1, 'off': False}, m['card']
    # the card of another substation: one Fly here, the module's own
    assert m.get('other') and {k: m['other'][k] for k in ('title', 'n', 'shown', 'core')} == {'title': 'Thorpe Marsh', 'n': 1, 'shown': 1, 'core': 0}, m.get('other')
    assert not m['errs'], m['errs']


@needs_browser
def test_browser_recording_e_tap_fly_here_hover_and_turn_still_work(journeys):
    m = journeys['e']
    assert 'error' not in m, m
    c, st, arr, t = m['cam'], m['st'], m['arr'], m['tapped']
    assert abs(arr['lat'] - t['lat']) < 1e-6 and abs(arr['lon'] - t['lon']) < 1e-6                         # at the tapped point
    assert c['speed'] == 0 and st['on'] is True and st['target']['kind'] == 'point' and st['cap'] in (None, float('inf')), (c, st)   # a hover; no cap on a bare point
    # a turn on the spot: the heading goes round, the aircraft stays where it is
    c2 = m['cam2']
    assert abs(_hdg_delta(c['hdg'], c2['hdg'])) > 25 and abs(c2['lat'] - c['lat']) < 2e-5 and abs(c2['lon'] - c['lon']) < 3e-5 and abs(c2['agl'] - c['agl']) < 1, (c, c2)
    assert not m['errs'], m['errs']


@needs_browser
def test_browser_recording_f_fly_here_from_390_km_arrives_framed(journeys):
    m = journeys['f']
    assert 'error' not in m, m
    assert m['high'] > 380000 and m['card_off'] is True                                  # the card that started the flight folds (it stayed up for 16 s)
    c, st = m['cam'], m['st']
    assert abs(c['agl'] - 236) < 3 and c['speed'] == 0 and st['on'] is True and st['target']['kv'] == 275, (c, st)
    assert abs(st['distance'] - 378) < 4 and _near(m['tp'], m['mid']), (st, m['tp'])
    assert not m['errs'], m['errs']
    print(f"N3 recording F: Fly here from 390 km arrived after {m['flight_s']:.1f} s of flight clock")
