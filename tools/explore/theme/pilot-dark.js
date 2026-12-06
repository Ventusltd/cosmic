/* Pilot module "dark" (DARK GRID 1 / UMBRA-63): DARK GRID view for Drone View. Optional; builds only on the PILOT
   contract v1 (addLayer, hud, hash, on/emit, data.fetchJSON, ground, geo). It is an OVERLAY over whichever ground
   mode is on (MAP / SAT / STREET from pilot-modes.js), not a mode of its own, so those buttons keep working.
   - Ground: 'dim' = the imagery or map is desaturated and multiplied down to near black, so relief still reads
     faintly as ground; 'wire' = an opaque near-black ground with a faint terrain wireframe draped on PILOT.ground.
   - Grid: the existing layers (pilot-grid lines + substations, pilot-ukpn, pilot-repd) still draw and still own
     taps and cards. DARK adds, under them, a band-coloured line with a soft glow (weight by voltage) and point
     halos, and over everything a focus vignette: assets fade out past the focus radius (1 / 2 / 5 / 10 km), which
     follows the camera and widens with speed and height (FAST mode) so the ground never becomes a pinhole.
   - HUD: one status line, the nearest grid asset (substation, line or UKPN secondary) with distance and bearing,
     straight-line only (PILOT.geo, R_ATLAS), never a route.
   - Entry: a DARK button styled as GridAtlas's phone dock pills (SATNAV / GRID / SUBS / LAYERS); one tap toggles;
     state in the URL hash (#dark=<km>, &darkg=wire). Key K toggles too.
   - No animation of any kind here (prefers-reduced-motion is respected by construction); effects live in
     pilot-darkfx.js (DARK GRID 2 / NOCTILUCENT-27), which talks to this module only through events:
     'dark:state', 'dark:focus', 'dark:query' (see /tmp/vk/neural/outbox/UMBRA-63.md).

   Provenance (pinned, verbatim where marked):
   BANDS: Ventusltd/gridatlas@f944f8dcbc09cd09c0895f0126682ec241cd576f atlas/releases/202608300453-atlas-v9/index.html
     GRID_CONFIG lines 146-151 (file sha256 87a3aaf463843ce33ed5c151096395715cbc80f2575bcb7208f271e94d2ec467):
     colour and width per voltage band, values copied exactly. Below 66 kV GridAtlas has no line band; the UKPN
     layer colour #35e6bb (pilot-ukpn.js, "GridAtlas layer colour") is used for 33 / 11 kV secondaries.
   BUTTON: Ventusltd/gridatlas@f944f8dc atlas/modules/g204-compact-dock.js (#g203-native-dock pills: 44 px, font 600
     11px/1 system-ui, #081820ed / #e4f7f7 / 1px #367078 / radius 6px, "SATNAV •" active dot) and
     atlas/parts/202609012045-sld-sandbox-body.js mobile tray chips (aria-pressed colours).
   WIREFRAME: Ventusltd/graphics-engines-open-source@79e0bd8ee33844835e553fc84d552b6aa1521152
     web/versions/202609262227-site-world/world/layers/ground-grid.mjs (file sha256
     eff6bebb995cd463b493bef05e458ab70b34ae511c4b398b21e89fde51201b22): DETAIL (line 20), grid() (lines 58-94) and
     finite (line 144) VERBATIM, only the leading `export ` keyword removed; test_pilot_dark.py checks the bytes.
   MIT notice for the WIREFRAME block (graphics-engines-open-source LICENSE, reproduced as required):
   Copyright (c) 2026 VENTUS LTD
   Permission is hereby granted, free of charge, to any person obtaining a copy
   of this software and associated documentation files (the "Software"), to deal
   in the Software without restriction, including without limitation the rights
   to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
   copies of the Software, and to permit persons to whom the Software is
   furnished to do so, subject to the following conditions:

   The above copyright notice and this permission notice shall be included in
   all copies or substantial portions of the Software.

   THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
   IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
   FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
   AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
   LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
   OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
   THE SOFTWARE.
*/
(function () {
  'use strict';
  if (!window.PILOT) return;
  var P = window.PILOT, D = document, W = window;
  P.module('dark', { version: '1', owner: 'DARK GRID 1 / UMBRA-63' });

  // ---- S01 GridAtlas voltage bands (pinned above). w = GridAtlas line-width px.
  var BANDS = {
    '400': { col: '#0054ff', w: 2.5 }, '275': { col: '#ff0000', w: 2.0 }, '220': { col: '#ff9900', w: 1.8 },
    '132': { col: '#00cc00', w: 1.5 }, '66': { col: '#b200ff', w: 1.2 }, subs: { col: '#ffffff' }
  };
  var LOW_COL = '#35e6bb';   // < 66 kV (UKPN secondaries), see provenance
  var REPD_COL = '#ffd27a';  // generation sites: a neutral warm halo (REPD is not a voltage band)
  function bandOf(kv) {
    kv = +kv || 0;
    return kv >= 400 ? '400' : kv >= 275 ? '275' : kv >= 220 ? '220' : kv >= 132 ? '132' : kv >= 66 ? '66' : null;
  }
  function colOf(kv) { var b = bandOf(kv); return b ? BANDS[b].col : LOW_COL; }
  function wOf(kv) { var b = bandOf(kv); return b ? BANDS[b].w : 1; }
  var RADII = [1, 2, 5, 10];   // km, chosen in the UI

  // ---- S02 vendored wireframe (verbatim; see provenance)
  // >>> site-world ground-grid begin
const DETAIL = { radius: 100, step: 2 }; // near the viewer, no segment is longer than 2 m
function grid(cx, cy, { spacing, radius }, heightAt, { origin = [0, 0, 0], near = null, sample = null } = {}) {
  const h = sample || ((x, y) => finite(heightAt(x, y)));
  const n = Math.round(radius / spacing), pieces = spacing > DETAIL.step ? Math.ceil(spacing / DETAIL.step) : 1;
  const [ox, oy, oz] = origin, r2 = DETAIL.radius * DETAIL.radius;
  // How many pieces the segment from b0 to b0 + spacing along a line at offset a is cut into.
  const split = pieces > 1 && near
    ? (ax, ay, bx, by) => { const dx = (ax + bx) / 2 - near[0], dy = (ay + by) / 2 - near[1]; return dx * dx + dy * dy <= r2 ? pieces : 1; }
    : () => 1;
  let count = 0;
  for (let i = -n; i <= n; i++) {
    const a = i * spacing;
    for (let j = -n; j < n; j++) {
      const b0 = j * spacing, b1 = b0 + spacing;
      count += split(cx + a, cy + b0, cx + a, cy + b1) + split(cx + b0, cy + a, cx + b1, cy + a);
    }
  }
  const out = new Float32Array(count * 6);
  let w = 0;
  for (let i = -n; i <= n; i++) {
    const a = i * spacing;
    for (let dir = 0; dir < 2; dir++) { // 0: north-south line at x = cx + a; 1: east-west line at y = cy + a
      let px = dir ? cx - n * spacing : cx + a, py = dir ? cy + a : cy - n * spacing, pz = h(px, py, oz);
      for (let j = -n; j < n; j++) {
        const b0 = j * spacing, b1 = b0 + spacing;
        const x0 = dir ? cx + b0 : cx + a, y0 = dir ? cy + a : cy + b0, x1 = dir ? cx + b1 : cx + a, y1 = dir ? cy + a : cy + b1;
        const k = split(x0, y0, x1, y1);
        for (let p = 0; p < k; p++) {
          const qx = x0 + (x1 - x0) * (p + 1) / k, qy = y0 + (y1 - y0) * (p + 1) / k, qz = h(qx, qy, pz); // whole metres stay whole
          out[w++] = px - ox; out[w++] = py - oy; out[w++] = pz - oz;
          out[w++] = qx - ox; out[w++] = qy - oy; out[w++] = qz - oz;
          px = qx; py = qy; pz = qz;
        }
      }
    }
  }
  return out;
}
const finite = h => (Number.isFinite(h) ? h : 0);
  // <<< site-world ground-grid end

  // ---- S03 state
  var S = {
    on: false, km: 2, ground: 'dim', fx: null, mask: true, quiet: false,   // mask/quiet: set by the Grid Highway (pilot-highway.js)
    c: { lat: 0, lon: 0 }, R: 2000, lastState: null, near: null, nearT: 0, haloT: 0, focusT: 0,
    halos: { subs: [], ukpn: [], repd: [] }, gridOn: null, gridOnT: 0, msGround: 0, msGrid: 0, msMask: 0
  };
  var RAD = Math.PI / 180, M_LAT = 111320;
  function reduced() { return !!(P.reduced || (W.matchMedia && W.matchMedia('(prefers-reduced-motion: reduce)').matches)); }

  // Effective radius: the chosen focus, widened with speed (about 8 s of flight) and height so FAST stays readable.
  function effR(c) {
    var base = S.km * 1000, spd = (P.cam && P.cam.speed) || 0, agl = (c && c.agl) || 0;
    return Math.min(40000, Math.max(base, spd * 8, agl * 1.6));
  }
  // Focus centre follows the camera: the ground point it looks at, at most 0.6 R ahead (so the camera stays inside).
  function focusCentre(c, R) {
    var pitch = c.pitch || 0, ahead = pitch < -0.03 ? Math.max(0, c.agl) / Math.tan(-pitch) : R;
    ahead = Math.min(ahead, R * 0.6);
    var h = (c.hdg || 0) * RAD, lat = c.lat + Math.cos(h) * ahead / M_LAT, lon = c.lon + Math.sin(h) * ahead / (M_LAT * Math.cos(c.lat * RAD));
    return { lat: lat, lon: lon };
  }
  // Cheap local metres around the focus centre (screening visuals only; readouts use PILOT.geo).
  function dxy(lat, lon) { return [(lon - S.c.lon) * M_LAT * Math.cos(S.c.lat * RAD), (lat - S.c.lat) * M_LAT]; }
  function fade(d, R) { return d <= R ? 1 : d >= R * 1.35 ? 0 : 1 - (d - R) / (R * 0.35); }

  // ---- S04 grid line data: the grid layer's own memoised GeoJSON (no second download), only kinds it loaded
  var LINE_KINDS = ['400', '275', '220', '132', '66'];
  var ready = {}, LN = {}, CELL = 20;   // 0.05 degree cells
  P.on('grid:ready', function (d) { if (d && LINE_KINDS.indexOf(String(d.kind)) >= 0) { ready[d.kind] = 1; if (S.on) ingest(String(d.kind)); } });
  function ingest(k) {
    if (LN[k] || P.offline || !P.data || !P.data.fetchJSON) return;
    var gl = P.layer && P.layer('grid'), url = gl && typeof gl.src === 'function' ? gl.src(k) : null;
    if (!url) return;
    LN[k] = { pending: true };
    P.data.fetchJSON(url).then(function (gj) { LN[k] = pack(gj); }, function () { delete LN[k]; });
  }
  function pack(gj) {
    var ll = [], idx = new Map(), n = 0;
    function add(a, b) {
      if (!a || !b || !isFinite(a[0]) || !isFinite(b[0])) return;
      ll.push(a[1], a[0], b[1], b[0]);
      var key = Math.floor((a[1] + b[1]) / 2 * CELL) + ':' + Math.floor((a[0] + b[0]) / 2 * CELL), l = idx.get(key);
      if (!l) idx.set(key, l = []); l.push(n++);
    }
    (gj && gj.features || []).forEach(function (f) {
      var g = f && f.geometry; if (!g) return;
      var parts = g.type === 'LineString' ? [g.coordinates] : g.type === 'MultiLineString' ? g.coordinates : [];
      parts.forEach(function (c) { for (var i = 1; i < (c || []).length; i++) add(c[i - 1], c[i]); });
    });
    return { ll: new Float64Array(ll), idx: idx, n: n };
  }
  function eachSeg(k, R, fn) {   // segments of kind k whose midpoint cell lies within R (+ one cell) of the focus
    var L = LN[k]; if (!L || !L.idx) return;
    var dLat = R * 1.4 / M_LAT, dLon = R * 1.4 / (M_LAT * Math.cos(S.c.lat * RAD));
    var r0 = Math.floor((S.c.lat - dLat) * CELL), r1 = Math.floor((S.c.lat + dLat) * CELL);
    var c0 = Math.floor((S.c.lon - dLon) * CELL), c1 = Math.floor((S.c.lon + dLon) * CELL);
    if ((r1 - r0 + 1) * (c1 - c0 + 1) > 4000) return;   // far too wide (never at 40 km cap)
    for (var r = r0; r <= r1; r++) for (var c = c0; c <= c1; c++) {
      var a = L.idx.get(r + ':' + c); if (!a) continue;
      for (var i = 0; i < a.length; i++) fn(L.ll, a[i] * 4);
    }
  }
  // Respect the user's pilot-grid voltage toggles (it stores them in localStorage 'p-grid-on').
  function gridOn(k) {
    var now = Date.now();
    if (now - S.gridOnT > 1000) { S.gridOnT = now; try { S.gridOn = JSON.parse(localStorage.getItem('p-grid-on') || 'null'); } catch (e) { S.gridOn = null; } }
    if (!S.gridOn) return k === '400' || k === '275';
    return !!S.gridOn[k];
  }

  // ---- S05 layer: ground (order 1)
  var wire = { key: '', pos: null, ox: 0, oy: 0 };
  function heightAt(x, y) { var ll = P.toLatLon(x, y); return P.ground(ll[0], ll[1]); }
  function wireGrid(v, R) {
    var lod = v.lod || 0, n = lod >= 2 ? 10 : 14;                  // lines each side of the centre: phone budget
    var spacing = Math.max(25, Math.round(R * 1.3 / n / 25) * 25);
    var radius = spacing * n, cxy = P.fromLatLon(S.c.lat, S.c.lon);
    var cx = Math.round(cxy[0] / spacing) * spacing, cy = Math.round(cxy[1] / spacing) * spacing;
    var key = cx + ',' + cy + ',' + spacing + ',' + n;
    if (key !== wire.key) {
      wire.key = key; wire.ox = cx; wire.oy = cy;
      wire.pos = grid(cx, cy, { spacing: spacing, radius: radius }, heightAt, { origin: [cx, cy, 0] });
    }
    return wire;
  }
  var groundLayer = {
    id: 'dark-ground', title: 'DARK GRID ground', order: 1, visible: false,
    draw: function (g, v) {
      var t0 = performance.now();
      if (S.ground === 'none') return;   // Grid Highway over satellite: the ground is composed by pilot-horizon.js (view:compose)
      if (S.ground === 'wire') {
        g.fillStyle = '#020507'; g.fillRect(0, 0, v.w, v.h);
        var hz = P.layer && P.layer('horizon');
        if (hz && hz.visible !== false) { S.msGround = S.msGround * 0.9 + (performance.now() - t0) * 0.1; return; }   // pilot-horizon.js draws the wire to the horizon
        var wr = wireGrid(v, S.R), p = wr.pos, ox = wr.ox, oy = wr.oy;
        g.beginPath();
        for (var i = 0; i < p.length; i += 6) {
          var a = v.projectXYZ(p[i] + ox, p[i + 1] + oy, p[i + 2]), b = v.projectXYZ(p[i + 3] + ox, p[i + 4] + oy, p[i + 5]);
          if (!a || !b) continue;
          if ((a.x < 0 && b.x < 0) || (a.x > v.w && b.x > v.w) || (a.y > v.h && b.y > v.h) || (a.y < 0 && b.y < 0)) continue;
          g.moveTo(a.x, a.y); g.lineTo(b.x, b.y);
        }
        g.strokeStyle = 'rgba(156,219,255,0.20)'; g.lineWidth = 1; g.stroke();   // site-world MAJOR colour #9cdbff, quieter
      } else {
        if ((v.lod || 0) < 2) { g.globalCompositeOperation = 'saturation'; g.fillStyle = '#808080'; g.fillRect(0, 0, v.w, v.h); }
        g.globalCompositeOperation = 'multiply'; g.fillStyle = 'rgb(46,56,64)'; g.fillRect(0, 0, v.w, v.h);
        g.globalCompositeOperation = 'source-over'; g.fillStyle = 'rgba(2,6,10,0.35)'; g.fillRect(0, 0, v.w, v.h);
      }
      S.msGround = S.msGround * 0.9 + (performance.now() - t0) * 0.1;
    }
  };

  // ---- S06 layer: band-coloured glow lines (order 31), under pilot-grid's substations, above its own lines
  var SEG_CAP = [5000, 3500, 2200, 1400];
  var gridLayer = {
    id: 'dark-grid', title: 'DARK GRID voltage glow', order: 31, visible: false,
    draw: function (g, v) {
      var t0 = performance.now(), gl = P.layer && P.layer('grid');
      if (gl && gl.visible === false) return;
      var R = S.R, cap = SEG_CAP[Math.min(3, v.lod || 0)], used = 0;
      g.lineCap = 'round'; g.lineJoin = 'round';
      for (var ki = 0; ki < LINE_KINDS.length; ki++) {
        var k = LINE_KINDS[ki]; if (!LN[k] || !LN[k].idx || !gridOn(k)) continue;
        var B = [[], [], []];   // fade buckets: inside, edge, outer edge
        eachSeg(k, R, function (ll, o) {
          if (used >= cap) return;
          var m = dxy((ll[o] + ll[o + 2]) / 2, (ll[o + 1] + ll[o + 3]) / 2), d = Math.sqrt(m[0] * m[0] + m[1] * m[1]), f = fade(d, R);
          if (f <= 0) return;
          var a = v.project(ll[o], ll[o + 1], null), b = v.project(ll[o + 2], ll[o + 3], null);
          if (!a || !b) return;
          if ((a.x < -40 && b.x < -40) || (a.x > v.w + 40 && b.x > v.w + 40) || (a.y < -40 && b.y < -40) || (a.y > v.h + 40 && b.y > v.h + 40)) return;
          used++; B[f >= 0.999 ? 0 : f > 0.5 ? 1 : 2].push(a.x, a.y, b.x, b.y);
        });
        var w = BANDS[k].w * 1.2, col = BANDS[k].col, AL = [1, 0.6, 0.25];
        for (var bi = 0; bi < 3; bi++) {
          var s = B[bi]; if (!s.length) continue;
          g.beginPath(); for (var j = 0; j < s.length; j += 4) { g.moveTo(s[j], s[j + 1]); g.lineTo(s[j + 2], s[j + 3]); }
          g.strokeStyle = col;
          g.globalAlpha = 0.10 * AL[bi]; g.lineWidth = w * 6; g.stroke();     // soft glow: two wide, faint strokes
          g.globalAlpha = 0.22 * AL[bi]; g.lineWidth = w * 3; g.stroke();     // (no shadowBlur: phone budget)
          g.globalAlpha = AL[bi]; g.lineWidth = w; g.stroke();
        }
        g.globalAlpha = 1;
      }
      S.msGrid = S.msGrid * 0.9 + (performance.now() - t0) * 0.1;
    }
  };

  // ---- S07 layer: point halos for substations, UKPN secondaries and REPD sites (order 49)
  var sprites = {};
  function sprite(col) {
    if (sprites[col]) return sprites[col];
    var c = D.createElement('canvas'); c.width = c.height = 48;
    var x = c.getContext('2d'), gr = x.createRadialGradient(24, 24, 0, 24, 24, 24);
    gr.addColorStop(0, col); gr.addColorStop(0.18, col); gr.addColorStop(0.4, hexA(col, 0.35)); gr.addColorStop(1, hexA(col, 0));
    x.fillStyle = gr; x.fillRect(0, 0, 48, 48);
    return (sprites[col] = c);
  }
  function hexA(h, a) { var n = parseInt(h.slice(1), 16); return 'rgba(' + (n >> 16) + ',' + ((n >> 8) & 255) + ',' + (n & 255) + ',' + a + ')'; }
  var haloLayer = {
    id: 'dark-halo', title: 'DARK GRID asset halos', order: 49, visible: false,
    draw: function (g, v) {
      var R = S.R, lists = [['subs', 'grid-subs'], ['ukpn', 'ukpn'], ['repd', 'repd']], drawn = 0, max = (v.lod || 0) >= 2 ? 120 : 260;
      for (var li = 0; li < lists.length; li++) {
        var L = P.layer && P.layer(lists[li][1]); if (!L || L.visible === false) continue;
        var arr = S.halos[lists[li][0]];
        for (var i = 0; i < arr.length && drawn < max; i++) {
          var o = arr[i], m = dxy(o.lat, o.lon), f = fade(Math.sqrt(m[0] * m[0] + m[1] * m[1]), R); if (f <= 0) continue;
          var p = v.project(o.lat, o.lon, null); if (!p || p.x < -30 || p.y < -30 || p.x > v.w + 30 || p.y > v.h + 30) continue;
          var r = Math.max(6, Math.min(22, (o.big ? 9000 : 5000) / Math.max(200, p.d) * 3));
          g.globalAlpha = f; g.drawImage(sprite(o.col), p.x - r, p.y - r, r * 2, r * 2); drawn++;
        }
      }
      g.globalAlpha = 1;
    }
  };

  // ---- S08 layer: focus vignette (order 85): everything past the radius fades to the dark
  var RINGS = [[1.0, 0.28], [1.12, 0.28], [1.25, 0.3], [1.4, 0.45]];
  function ringPath(g, v, r, zg) {
    var cxy = P.fromLatLon(S.c.lat, S.c.lon), cam = P.cam || { yaw: 0 }, N = 40;
    for (var i = 0; i <= N; i++) {
      var t = i / N * 2 * Math.PI, x = cxy[0] + Math.sin(t) * r, y = cxy[1] + Math.cos(t) * r, p = v.projectXYZ(x, y, zg), sx, sy;
      if (p) { sx = p.x; sy = p.y; }
      else {   // behind the camera: that part of the circle encloses the ground under and behind the viewer
        var side = Math.sin(t - cam.yaw); sx = side > 0.2 ? v.w * 4 : side < -0.2 ? -v.w * 3 : v.w / 2; sy = v.h * 4;
      }
      if (i) g.lineTo(sx, sy); else g.moveTo(sx, sy);
    }
    g.closePath();
  }
  var maskLayer = {
    id: 'dark-mask', title: 'DARK GRID focus', order: 85, visible: false,
    draw: function (g, v) {
      var t0 = performance.now(), zg = P.ground(S.c.lat, S.c.lon);
      for (var i = 0; i < RINGS.length; i++) {
        g.beginPath(); g.rect(-10, -10, v.w + 20, v.h + 20); ringPath(g, v, S.R * RINGS[i][0], zg);
        g.fillStyle = 'rgba(1,3,6,' + RINGS[i][1] + ')'; g.fill('evenodd');
      }
      // the focus edge itself: one faint hairline so the radius reads without a label
      g.beginPath(); ringPath(g, v, S.R, zg); g.strokeStyle = 'rgba(120,200,220,0.22)'; g.lineWidth = 1; g.stroke();
      S.msMask = S.msMask * 0.9 + (performance.now() - t0) * 0.1;
    }
  };
  var LAYERS = [groundLayer, gridLayer, haloLayer, maskLayer];
  LAYERS.forEach(function (l) { P.addLayer(l); });

  // ---- S09 per frame: focus, halos (1/s), nearest readout (2/s), events for pilot-darkfx.js
  function ask(kind, lat, lon, n, rM, cb) {
    var done = false;
    try { P.emit(kind + ':query', { lat: lat, lon: lon, n: n, radiusM: rM, maxM: rM, reply: function (list, meta) { if (done) return; done = true; cb(Array.isArray(list) ? list : [], meta || {}); } }); }
    catch (e) { /* a module failed: leave the list as it was */ }
  }
  function visible(id) { var l = P.layer && P.layer(id); return !!(l && l.visible !== false); }
  function refreshHalos() {
    var c = S.c, rM = S.R * 1.35;
    if (visible('grid-subs')) ask('grid', c.lat, c.lon, 150, rM, function (l) { S.halos.subs = l.map(function (o) { return { lat: o.lat, lon: o.lon, col: colOf(o.kv), big: (+o.kv || 0) >= 132, name: o.name, kv: o.kv }; }); });
    else S.halos.subs = [];
    if (visible('ukpn')) ask('ukpn', c.lat, c.lon, 200, rM, function (l) { S.halos.ukpn = l.map(function (o) { return { lat: o.lat, lon: o.lon, col: colOf(o.voltage), id: o.id, kv: o.voltage }; }); });
    else S.halos.ukpn = [];
    if (visible('repd')) ask('repd', c.lat, c.lon, 100, rM, function (l) { S.halos.repd = l.map(function (o) { return { lat: o.lat, lon: o.lon, col: REPD_COL, name: o.name }; }); });
    else S.halos.repd = [];
  }
  var geo = function () { return P.geo || (P.estate && P.estate.geo) || null; };
  function nearestLine(lat, lon, R) {
    var G = geo(), best = null;
    LINE_KINDS.forEach(function (k) {
      if (!LN[k] || !LN[k].idx || !gridOn(k)) return;
      eachSeg(k, R, function (ll, o) {
        var km;
        if (G && G.distanceToSegmentKm) km = G.distanceToSegmentKm(lon, lat, ll[o + 1], ll[o], ll[o + 3], ll[o + 2]).km;
        else return;
        if (!best || km < best.km) best = { km: km, kv: +k, lat: (ll[o] + ll[o + 2]) / 2, lon: (ll[o + 1] + ll[o + 3]) / 2 };
      });
    });
    return best;
  }
  var HDG = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'];
  function fmtD(m) { if (m == null || !isFinite(m)) return 'unknown'; return m < 1000 ? Math.round(m) + ' m' : (m / 1000).toFixed(m < 10000 ? 1 : 0) + ' km'; }   // unknown, never zero
  function refreshNear() {
    var c = P.camLL ? P.camLL() : null; if (!c) return;
    var cands = [], pending = 0, G = geo();
    function dist(lat, lon) { return P.dist ? P.dist(c.lat, c.lon, lat, lon) : null; }   // no geodesy: unknown, not 0 m
    function finish() {
      if (pending > 0) return;
      var ln = nearestLine(c.lat, c.lon, S.R);
      if (ln) cands.push({ name: ln.kv + ' kV line', kind: 'line', kv: ln.kv, d: ln.km * 1000, lat: ln.lat, lon: ln.lon });
      cands = cands.filter(function (x) { return x.d != null && isFinite(x.d); });
      cands.sort(function (a, b) { return a.d - b.d; });
      S.near = cands[0] || null; renderStatus();
    }
    pending++; ask('grid', c.lat, c.lon, 1, 0, function (l) { var o = l[0]; if (o) cands.push({ name: o.name, kind: 'substation', kv: o.kv, d: o.d != null ? o.d : dist(o.lat, o.lon), lat: o.lat, lon: o.lon }); pending--; finish(); });
    if (visible('ukpn')) { pending++; ask('ukpn', c.lat, c.lon, 1, 0, function (l) { var o = l[0]; if (o) cands.push({ name: 'UKPN secondary ' + (o.id || ''), kind: 'ukpn', kv: o.voltage, d: o.m != null ? o.m : dist(o.lat, o.lon), lat: o.lat, lon: o.lon }); pending--; finish(); }); }
    if (!pending) finish();
    void G;
  }
  function focusObject() {
    var lines = [], R = S.R;
    LINE_KINDS.forEach(function (k) {
      if (!LN[k] || !LN[k].idx || !gridOn(k)) return;
      var ll = [];
      eachSeg(k, R, function (a, o) { var m = dxy((a[o] + a[o + 2]) / 2, (a[o + 1] + a[o + 3]) / 2); if (m[0] * m[0] + m[1] * m[1] <= R * R) ll.push(a[o], a[o + 1], a[o + 2], a[o + 3]); });
      if (ll.length) lines.push({ id: 'grid-' + k, kv: +k, ll: ll, col: BANDS[k].col });
    });
    var subs = S.halos.subs.filter(function (o) { var m = dxy(o.lat, o.lon); return m[0] * m[0] + m[1] * m[1] <= R * R; })
      .map(function (o, i) { return { id: 'grid-sub-' + i + '-' + o.lat.toFixed(5) + ',' + o.lon.toFixed(5), name: o.name, kv: o.kv, lat: o.lat, lon: o.lon }; });
    return { lat: S.c.lat, lon: S.c.lon, radiusM: Math.round(R), lines: lines, subs: subs };
  }
  var lastFocus = null;
  function stateObject() {
    var b = {}; Object.keys(BANDS).forEach(function (k) { b[k] = { col: BANDS[k].col, w: BANDS[k].w }; });
    return { on: S.on, lat: S.c.lat, lon: S.c.lon, radiusM: Math.round(S.R), baseM: S.km * 1000, ground: S.ground, bands: b, low: LOW_COL, glowByDark: true, reduced: reduced() };
  }
  function emitState(force) {
    var o = stateObject(), L = S.lastState;
    if (!force && L && L.on === o.on && Math.abs(L.radiusM - o.radiusM) < o.radiusM * 0.05 && P.dist(L.lat, L.lon, o.lat, o.lon) < o.radiusM * 0.1) return;
    S.lastState = o; P.emit('dark:state', o);
  }
  P.on('dark:query', function (q) { if (q && typeof q.reply === 'function') q.reply(S.on ? (lastFocus || focusObject()) : null, stateObject()); });
  P.on('darkfx:status', function (s) { var had = S.fx != null; S.fx = s || {}; if (!had) render(); });

  var stateT = 0;
  P.onFrame(function () {
    if (!S.on || !P.camLL) return;
    var c = P.camLL(), R = effR(c), f = focusCentre(c, R);
    S.R = R; S.c = f;
    var now = performance.now();
    if (now - stateT > 250) { stateT = now; emitState(false); }
    if (now - S.haloT > 1000) { S.haloT = now; refreshHalos(); }
    if (now - S.nearT > 500) { S.nearT = now; refreshNear(); }
    if (now - S.focusT > 500) { S.focusT = now; lastFocus = focusObject(); P.emit('dark:focus', lastFocus); }
  });
  P.on('origin', function () { wire.key = ''; });
  P.on('ground:changed', function () { wire.key = ''; });   // ARRIVAL (TMINUS-05): LiDAR fading in or out re-drapes the wire
  P.on('lidar:tile', function () { wire.key = ''; });

  // ---- S10 UI: the DARK pill (GridAtlas dock style) + focus radius chips + ground choice (+ Effects if present)
  var esc = P.esc || function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return '&#' + c.charCodeAt(0) + ';'; }); };
  function render() {
    var h = '<div class="p-dark-row" role="group" aria-label="DARK GRID">' +
      '<button type="button" class="p-dark-btn" data-p-dark="toggle" aria-pressed="' + S.on + '" aria-label="DARK GRID: dark ground, only grid assets glow, focus on the immediate area">' +
      '<span class="p-dark-lab">DARK</span>' + (S.on ? '<span class="p-dark-dot" aria-hidden="true">&nbsp;•</span>' : '') + '</button>';
    if (S.on) {
      h += RADII.map(function (k) {
        return '<button type="button" class="p-dark-chip" data-p-dark-km="' + k + '" aria-pressed="' + (S.km === k) + '" aria-label="Focus radius ' + k + ' km">' + k + ' km</button>';
      }).join('') +
        '<button type="button" class="p-dark-chip" data-p-dark="wire" aria-pressed="' + (S.ground === 'wire') + '" aria-label="Wireframe ground instead of darkened imagery">WIRE</button>';
      if (S.fx) h += '<button type="button" class="p-dark-chip" data-p-dark="fx" aria-pressed="' + (S.fx.on !== false) + '" aria-label="Effects">FX</button>';
    }
    h += '</div>';
    var el = P.hud('top:dark', h);
    if (el && !el.__pDark) { el.__pDark = 1; el.addEventListener('click', onClick); }
    renderStatus();
  }
  function renderStatus() {
    if (!S.on || S.quiet) { P.hud('status:dark', null); return; }
    var n = S.near, auto = S.R > S.km * 1000 + 1;
    var focus = 'Focus ' + S.km + ' km' + (auto ? ' (auto ' + fmtD(S.R) + ')' : '');
    var near = '—';
    if (n) {
      var c = P.camLL(), br = P.bearing ? P.bearing(c.lat, c.lon, n.lat, n.lon) : 0;
      near = esc(n.name) + (n.kv && n.kind !== 'line' ? ' · ' + esc(n.kv) + ' kV' : '') + ' · ' + fmtD(n.d) + ' ' + HDG[Math.round(((br % 360) + 360) % 360 / 45) % 8];
    }
    P.hud('status:dark', '<span class="p-dark-status"><b>DARK GRID</b> ' + esc(focus) + ' · <span class="p-dark-near">Nearest grid: ' + near + '</span> <span class="p-dark-cav">straight line</span></span>');
  }
  function onClick(e) {
    var b = e.target && e.target.closest ? e.target.closest('button') : null; if (!b) return;
    var a = b.getAttribute('data-p-dark'), km = b.getAttribute('data-p-dark-km');
    if (a === 'toggle') set(!S.on);
    else if (km) setRadius(+km);
    else if (a === 'wire') setGround(S.ground === 'wire' ? 'dim' : 'wire');
    else if (a === 'fx') P.emit('darkfx:set', { on: !(S.fx && S.fx.on !== false) });
  }

  // ---- S11 public behaviour (through events + hash; no globals)
  function writeHash() {
    if (!P.hash) return;
    P.hash('dark', S.on ? String(S.km) : null);
    P.hash('darkg', S.on && S.ground === 'wire' ? 'wire' : null);
  }
  function set(on) {
    on = !!on; if (on === S.on) return;
    S.on = on;
    if (on) { LINE_KINDS.forEach(function (k) { if (ready[k]) ingest(k); }); if (P.camLL) { var c = P.camLL(); S.R = effR(c); S.c = focusCentre(c, S.R); } S.haloT = S.nearT = S.focusT = 0; }
    LAYERS.forEach(function (l) { l.visible = on; });
    maskLayer.visible = on && S.mask;   // the Grid Highway turns the focus vignette off: never a tiny square
    if (P.setLayerVisible) P.setLayerVisible('dark-ground', on);   // core refreshes credits
    D.documentElement.classList.toggle('p-dark-on', on);
    if (!on) { S.near = null; lastFocus = null; }
    writeHash(); render(); emitState(true);
  }
  function setRadius(km) { if (RADII.indexOf(km) < 0) return; S.km = km; writeHash(); render(); emitState(true); }
  function setGround(gm) { S.ground = gm === 'wire' ? 'wire' : gm === 'none' ? 'none' : 'dim';   // 'none': glow only, the imagery shows (Grid Highway)
    wire.key = ''; writeHash(); render(); emitState(true); }
  P.on('dark:set', function (d) {
    if (!d) return;
    if (d.km != null) setRadius(+d.km);
    if (d.ground) setGround(d.ground);
    if (d.mask != null) { S.mask = !!d.mask; maskLayer.visible = S.on && S.mask; }
    if (d.quiet != null) { S.quiet = !!d.quiet; renderStatus(); }
    if (d.on != null) set(!!d.on);
  });
  P.key('k', 'dark grid', function () { set(!S.on); }, { owner: 'dark', el: '.p-dark-btn' });
  // test hook (QA): numbers only, no internals to mutate
  P.on('dark:debug', function (q) {
    if (q && typeof q.reply === 'function') q.reply({ on: S.on, km: S.km, R: S.R, ground: S.ground, mask: S.mask, quiet: S.quiet, c: S.c, near: S.near,
      lines: Object.keys(LN).filter(function (k) { return LN[k] && LN[k].n; }).map(function (k) { return [k, LN[k].n]; }),
      halos: { subs: S.halos.subs.length, ukpn: S.halos.ukpn.length, repd: S.halos.repd.length },
      ms: { ground: +S.msGround.toFixed(2), grid: +S.msGrid.toFixed(2), mask: +S.msMask.toFixed(2) } });
  });

  // ---- S12 start: hash wins (#dark=<km>, &darkg=wire)
  P.ready(function () {
    var h = P.hash ? P.hash('dark') : null, gm = P.hash ? P.hash('darkg') : null;
    if (gm === 'wire') S.ground = 'wire';
    if (h != null && h !== '') { var km = +h; if (RADII.indexOf(km) >= 0) S.km = km; set(true); }
    else render();
  });
})();
