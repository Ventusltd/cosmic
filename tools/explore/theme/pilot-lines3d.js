/* Pilot module "lines3d" (Grid Highway lane LINES3D, CATENARY-58): the grid in three dimensions.
     - overhead lines drawn at a typical conductor height for their voltage, with an approximate catenary sag
       (parabola) between towers. Towers are IMPLIED: every mapped vertex plus one per typical span along a long
       mapped segment. Heights, spans and sags are ILLUSTRATIVE class values, not surveyed tower positions.
     - underground or subsea cables (only where the data says so) drawn dashed at ground level.
       The GridAtlas atlas-v9 line files carry no line/cable tag, so placement there is "not recorded": such
       sections are drawn raised by default (most GB 275/400 kV is overhead) and the card says it is not recorded.
     - line widths scaled by depth (near thick, far thin) in a few bands, so a frame stays a few strokes per voltage.
     - substation beacons: vertical light columns, height and width by voltage class (not capacity, not load).
   Cheap on phones: a per-frame budget of projected points (phone 2,400, desktop 7,000), sag drawn only where it
   would be at least ~1 px on screen, implied tower ticks only when near, a beacon cap (phone 120, desktop 360).
   Over budget everything degrades to straight raised chords, never to nothing.
   API (window.PILOT.lines3d): on(), set(on), active(), placement(props), geo(kv), altAt(kv, lat, lon, place),
   strokeKind(...) (used by pilot-grid.js), cardNote(kv, place), stats(). Events: in 'lines3d:set' {on};
   out 'lines3d:state' {on}. No globals besides window.PILOT. */
(function () {
  'use strict';
  if (!window.PILOT) return;
  var P = window.PILOT, D = document;
  P.module('lines3d', { version: '1', owner: 'LINES3D' });

  // Illustrative class geometry. H = conductor attachment height above ground (m) at a tower, from the owner's
  // pylons-real.js tower shapes in pilot.js (middle cross-arm height minus insulator: 400 kV 0.77 x 50 - 4.5 = 34 m,
  // 275 kV 0.77 x 46 - 3.4 = 32 m, 132 kV 0.76 x 27 - 1.8 = 19 m); 66 kV and 33 kV are typical small lattice / pole
  // values. span = typical tower spacing (m); a = catenary parameter (m), sag at mid-span = span^2 / (8 a).
  var GEO = {
    400: { H: 34, top: 50, span: 360, a: 1500, w: 2.6 },
    275: { H: 32, top: 46, span: 340, a: 1400, w: 2.3 },
    132: { H: 19, top: 27, span: 280, a: 1100, w: 1.8 },
    66: { H: 12, top: 16, span: 180, a: 800, w: 1.5 },
    33: { H: 9, top: 11, span: 120, a: 600, w: 1.3 }
  };
  Object.keys(GEO).forEach(function (k) { var g = GEO[k]; g.sag = g.span * g.span / (8 * g.a); });
  var COL = { 400: '#4080ff', 275: '#ff4d4d', 132: '#33e666', 66: '#ffab2e', 33: '#d9d9d9' };
  // beacon column height (m) and core width (px) by class; scaled with height above ground so it stays visible
  var BEACON = { 400: { h: 260, w: 4.2 }, 275: { h: 200, w: 3.6 }, 132: { h: 130, w: 2.8 }, 66: { h: 80, w: 2.2 }, 33: { h: 45, w: 1.6 } };
  // depth bands for line width: [max distance m, width factor]
  var BANDS = [[1200, 1.6], [5000, 1.0], [20000, 0.7], [Infinity, 0.5]];
  var PT_BUDGET = { phone: 2400, desk: 7000 }, BEACON_CAP = { phone: 120, desk: 360 }, TOWER_CAP = { phone: 80, desk: 240 };
  var PLACE = { unknown: 0, overhead: 1, cable: 2 }, PLACE_NAME = ['unknown', 'overhead', 'cable'];
  var rad = Math.PI / 180;

  var st = { on: true, unknownRaised: true, stats: null };
  try { if (localStorage.getItem('p-lines3d-on') === '0') st.on = false; } catch (e) { /* private mode */ }

  function cls(kv) { kv = +kv || 0; if (kv > 1000) kv /= 1000; return kv >= 350 ? 400 : kv >= 200 ? 275 : kv >= 100 ? 132 : kv >= 50 ? 66 : 33; }
  function geo(kv) { return GEO[cls(kv)]; }
  function phone(v) { return Math.min(v.w, v.h) < 600; }
  function band(d) { for (var i = 0; i < BANDS.length; i++) if (d < BANDS[i][0]) return i; return BANDS.length - 1; }
  function approxM(la1, lo1, la2, lo2) { var x = (lo2 - lo1) * Math.cos((la1 + la2) * 0.5 * rad) * 111320, y = (la2 - la1) * 111320; return Math.sqrt(x * x + y * y); }
  function gnd(lat, lon) { try { return P.ground ? P.ground(lat, lon) || 0 : 0; } catch (e) { return 0; } }

  // OSM-style tags -> 0 unknown, 1 overhead, 2 cable. Only explicit tags count; a name is never used as evidence.
  function placement(pr) {
    pr = pr || {};
    var pw = String(pr.power || '').toLowerCase(), loc = String(pr.location || '').toLowerCase(), c = String(pr.cable || pr.line || '').toLowerCase();
    if (pw === 'cable' || /^(underground|underwater|subsea|submarine)$/.test(loc) || c === 'cable' || c === 'underground') return PLACE.cable;
    if (pw === 'line' || pw === 'minor_line' || loc === 'overhead' || loc === 'overground' || c === 'overhead') return PLACE.overhead;
    return PLACE.unknown;
  }
  function raised(place) { return place === PLACE.overhead || (place === PLACE.unknown && st.unknownRaised); }
  // absolute altitude of the mean conductor (attachment minus two thirds of the sag) at a point; ground for cables
  function altAt(kv, lat, lon, place) {
    var g = gnd(lat, lon); if (!st.on || !raised(place == null ? PLACE.unknown : place)) return g;
    var G = geo(kv); return g + G.H - G.sag * 2 / 3;
  }

  // ---- the line stroke used by pilot-grid.js for one voltage, one frame.
  // segs: segment start indices into ll (Float32Array [lat, lon, ...]); placeOf(s) -> 0/1/2; col: colour;
  // onPick(x1, y1, x2, y2, s): screen chord of every drawn segment (for taps); budget: shared frame state.
  function newFrame(v) {
    var ph = phone(v);
    return { pts: 0, budget: ph ? PT_BUDGET.phone : PT_BUDGET.desk, towers: 0, towerCap: ph ? TOWER_CAP.phone : TOWER_CAP.desk,
             segs: 0, cable: 0, raised: 0, clipped: 0, sagged: 0, beacons: 0, phone: ph };
  }
  var fr = null, frStamp = -1;
  function frame(v, now) { if (!fr || frStamp !== now) { fr = newFrame(v); frStamp = now; st.stats = fr; } return fr; }

  function strokeKind(g, v, kind, segs, ll, placeOf, col, onPick, now) {
    var F = frame(v, now), kv = cls(kind), G = GEO[kv], f = v.f || Math.max(v.w, v.h) * 0.62;
    var paths = BANDS.map(function () { return new Path2D(); }), cab = BANDS.map(function () { return new Path2D(); }), towers = new Path2D();
    var clipped = [], used = [0, 0, 0, 0], ucab = [0, 0, 0, 0];
    for (var i = 0; i < segs.length; i++) {
      var s = segs[i], la1 = ll[s * 2], lo1 = ll[s * 2 + 1], la2 = ll[s * 2 + 2], lo2 = ll[s * 2 + 3];
      var pl = placeOf ? placeOf(s) : PLACE.unknown, up = raised(pl);
      var g1 = gnd(la1, lo1), g2 = gnd(la2, lo2), h = up ? G.H : 0;
      var A = v.project(la1, lo1, g1 + h), B = v.project(la2, lo2, g2 + h);
      if (!A || !B) { if (A || B) clipped.push([la1, lo1, g1 + h, la2, lo2, g2 + h, up]); continue; }
      if ((A.x < -50 && B.x < -50) || (A.y < -50 && B.y < -50) || (A.x > v.w + 50 && B.x > v.w + 50) || (A.y > v.h + 50 && B.y > v.h + 50)) continue;
      var d = Math.min(A.d, B.d), bi = band(d);
      F.segs++;
      if (!up) {   // cable (or unknown drawn at ground when asked): straight, dashed, at ground level
        cab[bi].moveTo(A.x, A.y); cab[bi].lineTo(B.x, B.y); ucab[bi]++; F.cable++;
        if (onPick) onPick(A.x, A.y, B.x, B.y, s);
        continue;
      }
      F.raised++;
      var P0 = paths[bi]; used[bi]++;
      var len = approxM(la1, lo1, la2, lo2), n = Math.max(1, Math.round(len / G.span));
      var sagPx = G.sag * f / Math.max(1, d);           // how big the sag would be on screen
      var k = sagPx < 0.8 ? 0 : sagPx < 3 ? 2 : sagPx < 10 ? 4 : 8;
      if (n * k > 96) k = Math.max(0, Math.floor(96 / n));
      if (k && F.pts + n * k > F.budget) k = 0;         // over budget: straight chord at conductor height
      P0.moveTo(A.x, A.y);
      if (!k) P0.lineTo(B.x, B.y);
      else {
        F.sagged++;
        var last = A;
        for (var t = 0; t < n; t++) {                     // span t between implied towers t and t+1
          for (var j = 1; j <= k; j++) {
            var u = (t + j / k) / n, w = j / k, la = la1 + (la2 - la1) * u, lo = lo1 + (lo2 - lo1) * u;
            var z = g1 + (g2 - g1) * u + G.H - 4 * G.sag * w * (1 - w);
            var q = j === k && t === n - 1 ? B : v.project(la, lo, z); F.pts++;
            if (!q) { last = null; continue; }
            if (last) P0.lineTo(q.x, q.y); else P0.moveTo(q.x, q.y);
            last = q;
          }
        }
      }
      // implied tower ticks (faint verticals) only when a tower would stand at least ~8 px tall
      if (F.towers < F.towerCap && G.top * f / Math.max(1, d) > 8) {
        for (var m = 0; m <= n && F.towers < F.towerCap; m++) {
          var um = m / n, lam = la1 + (la2 - la1) * um, lom = lo1 + (lo2 - lo1) * um, gm = g1 + (g2 - g1) * um;
          var b0 = v.project(lam, lom, gm), b1 = v.project(lam, lom, gm + G.top);
          if (b0 && b1) { towers.moveTo(b0.x, b0.y); towers.lineTo(b1.x, b1.y); F.towers++; }
        }
      }
      if (onPick) onPick(A.x, A.y, B.x, B.y, s);
    }
    g.save(); g.lineCap = 'round'; g.lineJoin = 'round';
    if (F.towers) { g.strokeStyle = 'rgba(205,215,228,0.35)'; g.lineWidth = 1; g.stroke(towers); }
    for (var b = 0; b < BANDS.length; b++) {
      var wd = G.w * BANDS[b][1];
      if (used[b]) {
        g.strokeStyle = 'rgba(0,0,0,0.55)'; g.lineWidth = wd + 2; g.stroke(paths[b]);
        g.strokeStyle = col; g.lineWidth = wd; g.stroke(paths[b]);
      }
      if (ucab[b]) {
        g.setLineDash([Math.max(3, 7 * BANDS[b][1]), Math.max(3, 5 * BANDS[b][1])]);
        g.strokeStyle = 'rgba(0,0,0,0.5)'; g.lineWidth = wd + 1.6; g.stroke(cab[b]);
        g.strokeStyle = col; g.lineWidth = Math.max(1, wd * 0.85); g.stroke(cab[b]);
        g.setLineDash([]);
      }
    }
    if (clipped.length && v.line) {   // segments crossing the near plane: the core clips them (nearest band)
      F.clipped += clipped.length;
      [true, false].forEach(function (upGroup) {
        var any = false; g.beginPath();
        clipped.forEach(function (c) { if (c[6] === upGroup) { v.line([c[0], c[1], c[2]], [c[3], c[4], c[5]]); any = true; } });
        if (!any) return;
        if (!upGroup) g.setLineDash([11, 8]);   // cables stay dashed right up to the camera
        g.strokeStyle = col; g.lineWidth = G.w * BANDS[0][1]; g.stroke(); g.setLineDash([]);
      });
    }
    g.restore();
    return F;
  }

  // ---- beacons: vertical light columns at drawn substations (reads what the grid substation layer drew this frame)
  var beaconLayer = { id: 'lines3d-beacons', title: 'Substation beacons (column height = voltage class, not capacity or load)', order: 52, visible: true,
    _n: 0,
    draw: function (g, v, now) {
      this._n = 0;
      if (!st.on) return;
      var sl = P.layer && P.layer('grid-subs'); if (!sl || !sl.visible || !sl._drawn || !sl._drawn.length) return;
      var F = frame(v, now), cap = F.phone ? BEACON_CAP.phone : BEACON_CAP.desk;
      var list = sl._drawn.filter(function (o) { return o.c && o.la != null; });
      if (list.length > cap) { list.sort(function (a, b) { return b.c - a.c || a.d - b.d; }); list = list.slice(0, cap); }
      var agl = Math.max(1, (v.cam && v.cam.agl) || 1), grow = Math.min(60, Math.max(1, agl / 1200));
      var paths = {};   // class + near/far -> [halo, core, tip]
      for (var i = 0; i < list.length; i++) {
        var o = list[i], B = BEACON[cls(o.c)], gz = gnd(o.la, o.lo), H = B.h * grow;
        var mid = v.project(o.la, o.lo, gz + H * 0.55), top = v.project(o.la, o.lo, gz + H);
        if (!mid || !top) continue;
        var key = cls(o.c) + (o.d > 15000 ? 'f' : 'n'), p = paths[key] || (paths[key] = [new Path2D(), new Path2D(), new Path2D()]);
        p[0].moveTo(o.x, o.y); p[0].lineTo(top.x, top.y);       // soft halo, full height
        p[1].moveTo(o.x, o.y); p[1].lineTo(mid.x, mid.y);       // bright lower core
        p[2].moveTo(mid.x, mid.y); p[2].lineTo(top.x, top.y);   // fading upper core
        this._n++;
      }
      F.beacons = this._n;
      if (!this._n) return;
      g.save(); g.globalCompositeOperation = 'lighter'; g.lineCap = 'round';
      Object.keys(paths).forEach(function (key) {
        var c = +key.slice(0, -1), far = key.slice(-1) === 'f', w = BEACON[c].w * (far ? 0.6 : 1), p = paths[key];
        g.strokeStyle = rgba(COL[c], 0.16); g.lineWidth = w * 3.2; g.stroke(p[0]);
        g.strokeStyle = rgba(COL[c], 0.85); g.lineWidth = w; g.stroke(p[1]);
        g.strokeStyle = rgba(COL[c], 0.4); g.lineWidth = w * 0.8; g.stroke(p[2]);
      });
      g.restore();
    } };
  function rgba(hex, a) { var n = parseInt(hex.slice(1), 16); return 'rgba(' + (n >> 16 & 255) + ',' + (n >> 8 & 255) + ',' + (n & 255) + ',' + a + ')'; }

  function cardNote(kv, place) {
    var G = geo(kv), c = cls(kv);
    var where = place === PLACE.cable ? 'Underground or subsea cable (as tagged in the source): drawn dashed at ground level.' :
      place === PLACE.overhead ? 'Overhead line (as tagged in the source).' :
      'Overhead or cable: not recorded in this release' + (st.unknownRaised ? '; drawn raised.' : '; drawn at ground.');
    var h = place === PLACE.cable || (place !== PLACE.overhead && !st.unknownRaised) ? '' :
      ' Height (' + G.H + ' m at implied towers every ~' + G.span + ' m, sag ~' + Math.round(G.sag) + ' m) is an illustrative ' + c + ' kV class value, not surveyed.';
    return where + h;
  }

  function set(on) {
    st.on = !!on;
    try { localStorage.setItem('p-lines3d-on', st.on ? '1' : '0'); } catch (e) { /* ignore */ }
    if (P.setLayerVisible) P.setLayerVisible('lines3d-beacons', st.on);
    if (!st.on) beaconLayer._n = 0;
    P.emit('lines3d:state', { on: st.on });
    return st.on;
  }
  P.on('lines3d:set', function (d) { set(!(d && d.on === false)); });

  P.lines3d = {
    on: function () { return st.on; }, set: set, active: function () { return st.on; },
    unknownRaised: function (x) { if (x != null) st.unknownRaised = !!x; return st.unknownRaised; },
    placement: placement, PLACE: PLACE, placeName: function (p) { return PLACE_NAME[p] || 'unknown'; },
    geo: function (kv) { var g = geo(kv); return { H: g.H, top: g.top, span: g.span, sag: g.sag, w: g.w }; },
    altAt: altAt, strokeKind: strokeKind, cardNote: cardNote, band: band,
    beacon: function (kv) { var b = BEACON[cls(kv)]; return { h: b.h, w: b.w }; },
    stats: function () { return st.stats ? JSON.parse(JSON.stringify(st.stats)) : null; }
  };
  if (P.addLayer) { P.addLayer(beaconLayer); P.setLayerVisible && P.setLayerVisible('lines3d-beacons', st.on); }
})();
