/* Pilot module "pylons" (FLUID-5 lane N4; owner addenda 5, 16, 17, 19, 20 and 26): pylons at the mapped points of
   overhead lines, shaped by voltage class, that stand up along the line; their conductors; and the mapped fence of a
   substation; all inside the local survey window.

   What is mapped and what is drawn by class
     - A mapped point of an overhead line is usually a tower in OpenStreetMap, but the data held here does not tag it
       as one. What stands there is a tower-shaped MARKER AT A MAPPED POINT, not a surveyed tower ("tower" below). The
       owner allows the page to call it a pylon as long as it says that pylons stand at mapped points of the line
       (addendum 26): the label, the note and the line card say so.
     - WHERE a tower stands: only at a mapped point of a section that PILOT.seen calls 'seen' (the source way is tagged
       as an overhead line). pilot-lines3d.js keeps that index and hands the sections over through
       PILOT.lines3d.seenPoints(kind, box); the points release below, when it is published, gives the same sections
       their source points. Nothing else is read and nothing is guessed. Never between mapped
       points, never on a cable, never where the source is silent. A point closer than 60 m to the last tower kept on
       its section is skipped, never moved (pylons-real.js MERGE_M); an end point that sits on a substation's own
       point is where the line lands, not a tower; sections that share a point share one tower; a point inside a
       mapped substation outline carries no tower (pylons-real.js: the line ends at a gantry inside the fence).
     - WHAT it looks like: tower shape, height and conductor sag are drawn by voltage class from the owner's
       pylons-real.js tables, not surveyed. The page says so once, in the credit line and in one note. 66 kV, which
       those tables do not cover, is a plain mast with one bar, not a lattice.
     - The fence: the substation's mapped outline (OpenStreetMap, as matched to the GridAtlas points in the
       simulator's footprint file), drawn only where PILOT.seen says the substation can be seen. The equipment See
       Through draws by rule inside a fence (gantries, busbars, transformers) is assumed, not mapped: it is behind ONE
       flag, BY_RULE, off until the owner rules, and while it is off nothing by rule is drawn inside a fence.
   How it moves (the simulator's morph.js idea, per piece, as See Through's see3d.js plays it): a height scale 0 to 1
   on the cubic in-out curve. Towers start nearest first and the start travels away from the viewer at one typical
   400 kV span every 0.24 s; a span of conductors is strung once both of its towers are up. It plays whenever the
   towers come into view: on arrival after a jump, on coming down into the window, when a voltage is switched on.
   Reduced motion: everything stands at once. Nothing is drawn during a jump or above the level of detail at which
   pilot-budget.js allows towers, and every line segment drawn is taken from its shared pool (nearest first; when the
   pool is short a tower falls back to a plain mast before any tower is left out).
   The window (owner addendum 20): every seen section inside a 10 km square round the place being surveyed, not the
   country. Measured on the pinned release with these rules, for the 10 km window round each of the 5,800 substations:
   54 towers at the median, 309 at the 99th percentile, 506 at most (Thurcroft). None is dropped.
   The points release (order RELAY-1909; GridAtlas draft pull request #173, data/line-points/<stamp>/, schema
   gridatlas.line-points.v1): the mapped points of every section mapped as an overhead line, as the source has them,
   keyed by the row number of the release's line file. The release's own line files moved the end points of two
   sections in three onto substations, so the grid module can vouch for the points of one seen section in three; with
   the points release every seen section carries markers. The reader is here and it is OFF while LP_PIN is empty:
   nothing asks for those files until that release is on GridAtlas main and LP_PIN names the commit that holds it.

   API (window.PILOT.pylons): active(), stats(), byRule() (false), source(fn) (another reader of mapped points),
   marks(kind, code) (does the points release give this section pylons? for the line card), plan(sections, opts) and
   unpack(json) (pure; tests), shape(kind), rebuild(), replay(). Layer id 'pylons'. No globals besides window.PILOT.
   No library; Canvas 2D only.

   Licence: Apache-2.0 for this file, with the grants noted per item (see theme/LICENSE-MANIFEST.md). Reused from the
   owner's own code (Ventus Ltd):
   - KV, lattice(), attach(), MERGE_M and the sag rule span^2 / (8 a), the earth wire at 0.7 of it. Originally
     CERN-OHL-S-2.0 (Ventusltd/globalgrid2050@9a12d0e24526a90dc1c75ac7d372c95e58d0c8ad
     energy-transition-simulator/202609282123/mod/pylons-real.js lines 14, 19-23, 94-112, 126-129).
     Ventus Ltd additionally licenses this material under Apache-2.0 to the extent it holds the rights, effective 2026-12-05.
     Third-party material is excluded. lattice() and attach() are the text already carried in pilot.js.
   - ease(): the cubic in-out of the same simulator's mod/morph.js line 30, same commit and grant.
   - Method and numbers only, no code: the wire colour #9cdbff over imagery (mod/wire-look.js lines 3 and 17) and,
     from Ventusltd/kuiper-belt@2bc002f1e6de7c9a9543f404c2bb7bf482ca84e8 see-through/202611020012/model.js line 54
     and lines 101-115, the 0.7 s rise, the 0.24 s step, the 0.55 s stringing that starts at 0.7 of the rise, the
     1.6 s fence and its 2.4 m rails with posts every 8 m.
   Data: tower points and outlines are OpenStreetMap (ODbL). The outline file is streamed, never copied here. */
(function () {
  'use strict';
  if (!window.PILOT) return;
  var P = window.PILOT, W = window;
  if (P.pylons) return;
  P.module('pylons', { version: '1', owner: 'N4' });

  // ---- from pylons-real.js (owner): estimated geometry by voltage class; conductor colours come from the grid module
  var KV = {
    '400': { H: 50, base: 6.0, armZ: [0.62, 0.77, 0.92], arm: [10.5, 12.0, 9.0], ins: 4.5, span: 360, a: 1500 },
    '275': { H: 46, base: 5.5, armZ: [0.62, 0.77, 0.92], arm: [9.5, 11.0, 8.2], ins: 3.4, span: 340, a: 1400 },
    '132': { H: 27, base: 3.2, armZ: [0.60, 0.76, 0.92], arm: [4.6, 5.3, 4.1], ins: 1.8, span: 280, a: 1100 }
  };
  var MERGE_M = 60;
  function lattice(g) {
    var L = [], H = g.H, b = g.base, zw = g.armZ[0] * H - 2, w = b * 0.32, zt = g.armZ[2] * H + 1, wt = w * 0.8;
    var half = function (z) { return z <= zw ? b + (w - b) * z / zw : w + (wt - w) * (z - zw) / (zt - zw); };
    var lv = [0, zw * 0.3, zw * 0.58, zw * 0.8, zw].concat(g.armZ.map(function (f) { return f * H; }), [zt]);
    var sq = function (z) { var h = half(z); return [[-h, -h, z], [h, -h, z], [h, h, z], [-h, h, z]]; };
    for (var k = 0; k < lv.length; k++) {
      var A = sq(lv[k]);
      for (var i = 0; i < 4; i++) { var j = (i + 1) % 4; if (k > 0) L.push(A[i].concat(A[j])); }
      if (k + 1 < lv.length) { var B = sq(lv[k + 1]);
        for (i = 0; i < 4; i++) { j = (i + 1) % 4; L.push(A[i].concat(B[i]));
          if (lv[k] < zw) { L.push(A[i].concat(B[j])); L.push(A[j].concat(B[i])); } else L.push(A[i].concat(B[j])); } }
    }
    sq(zt).forEach(function (p) { L.push(p.concat([0, 0, H])); });
    g.armZ.forEach(function (f, k) { var z = f * H, h = half(z), a = g.arm[k];
      [-1, 1].forEach(function (s) { var tip = [0, s * a, z];
        L.push([-h, s * h, z].concat(tip), [h, s * h, z].concat(tip), [-h, s * h, z - 2.2].concat(tip), [h, s * h, z - 2.2].concat(tip), tip.concat([0, s * a, z - g.ins])); }); });
    return L;
  }
  function attach(g) { var Q = []; g.armZ.forEach(function (f, k) { [-1, 1].forEach(function (s) { Q.push([s * g.arm[k], f * g.H - g.ins]); }); }); Q.push([0, g.H]); return Q; }
  // ---- from morph.js (owner): cubic in-out
  function ease(x) { x = x < 0 ? 0 : x > 1 ? 1 : x; return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; }

  // ---- the numbers
  var WINDOW_M = 10000;      // the survey window is a square of this side (owner addendum 20)
  var RECENTRE_M = 1000;     // the window follows once the viewer is this far from its centre, so its edge stays 4 km off
  var MAX_TOWERS = 800;      // one window (measured maximum 506); past it the nearest are kept and the rest are counted
  var RISE_MS = 700, STRING_MS = 550, STRING_AT = 0.7, FENCE_MS = 1600;   // See Through's timeline (model.js:54)
  var WAVE_MPS = 360 / 0.24; // the start travels one typical 400 kV span every 0.24 s (See Through's step)
  var START_MS = 250, HIDE_MS = 300, CHECK_MS = 700;
  var PX = { min: 2.5, bar: 6, frame: 16, lattice: 70, exact: 220 };   // on-screen tower height (px) at which each form begins
  var OWN_SEG = { phone: 2600, desk: 6000 };   // this module's own ceiling inside the shared pool
  var FENCE_H = 2.4, POST_M = 8, FENCE_RANGE_M = 2500, FP_LOAD_M = 3000, FP_LOAD_AGL = 1500;
  var STEEL = '156,219,255'; // #9cdbff, the simulator's wire colour
  var KINDS = ['400', '275', '132', '66'];
  // conductor colours come from the grid module at run time; only if it gives none, GridAtlas's own (gridatlas@98b5004c5eda
  // atlas/releases/202608300453-atlas-v9/index.html lines 146-150)
  var COL = { '400': '#0054ff', '275': '#ff0000', '132': '#00cc00', '66': '#b200ff' };
  var LABEL = 'Pylons stand at the mapped points of overhead lines (OpenStreetMap; a mapped point is usually a pylon but is not tagged as one here); their shape and the conductor sag are drawn by voltage class, not surveyed';
  var FP_CREDIT = 'Substation outlines © OpenStreetMap contributors (ODbL)';
  var LP_CREDIT = 'Line points: Data © OpenStreetMap contributors (ODbL), via GridAtlas';   // only while markers stand from the points release
  var NOTE = 'Pylons stand at the mapped points of the line: usually a pylon, not tagged as one here. Shape and sag are drawn by voltage class, not surveyed.';
  // The equipment See Through draws by rule inside a fence (model.js:269-413) is assumed, not mapped. ONE flag, off
  // until the owner rules. While it is off this module draws the mapped outline and nothing inside it.
  var BY_RULE = false;
  // Mapped substation outlines, streamed from the simulator's own published file at a pinned commit (ODbL; 5,612 of
  // the 5,800 substations have one; 1.18 MB, asked for once, after an arrival beside a seen substation, never during
  // a jump and never offline). ?fp= may point at a same-origin or localhost copy (tests), as ?ga= does for the grid.
  var FP_ATLAS = '202608300453-atlas-v9';
  var FP_URL = 'https://raw.githubusercontent.com/Ventusltd/globalgrid2050/9a12d0e24526a90dc1c75ac7d372c95e58d0c8ad/energy-transition-simulator/202609282123/mod/substations-footprints.odbl.json';
  // The points release: GridAtlas data/line-points/<stamp>/grid_<kv>kv.points.json, schema gridatlas.line-points.v1.
  // One row for each section mapped as an overhead line, keyed by the row number of the release's line file:
  // [row, lon0, lat0, dlon1, dlat1, ...], whole numbers of 1e-7 degree, the first pair the position and each later
  // pair the step from the point before; [row, "unknown"] where the source has no usable geometry.
  // OFF while LP_PIN is empty: nothing asks for these files. LP_PIN is the GridAtlas commit that holds the release
  // (40 hex), set only once pull request #173 is merged. Then a file is read through the data door from GridAtlas's
  // own host and, failing that, from the copy pinned at that commit.
  // ?lp= may point at a same-origin or localhost copy (tests), as ?ga= and ?fp= do.
  // One file per voltage (gzipped: 400 kV 194 kB, 275 kV 120 kB, 132 kV 352 kB, 66 kV 77 kB), asked for once, only
  // while that voltage is switched on and loaded and the camera is low enough for a marker of that class to be
  // drawn, never during a jump and never offline. A file that is absent, unreadable or made for another line file is
  // left alone: that voltage keeps the grid module's own points and the page says nothing about it.
  var LP_RELEASE = '202612061900';
  var LP_PIN = 'e8a8017981609e0ef990207596a90a1194ad032a';
  var LP_SCHEMA = 'gridatlas.line-points.v1', LP_SCALE = 10000000, LP_RETRY_MS = 60000, LP_TRIES = 3;
  var RAD = Math.PI / 180, REDUCED = !!(P.reduced || (W.matchMedia && W.matchMedia('(prefers-reduced-motion: reduce)').matches));

  // ---- shapes: unique vertices and index pairs per class, built once on first use
  var shapes = {};
  function shape(kind) {
    kind = String(kind);
    if (shapes[kind] !== undefined) return shapes[kind];
    var g = KV[kind], V = [], idx = {}, vtx = function (a, l, z) {
      var k = Math.round(a * 1000) + ',' + Math.round(l * 1000) + ',' + Math.round(z * 1000), i = idx[k];
      if (i === undefined) { i = idx[k] = V.length / 3; V.push(a, l, z); } return i;
    };
    var sh;
    if (g) {
      var S = [], F = [], H = g.H, b = g.base, zw = g.armZ[0] * H - 2, w = b * 0.32, zt = g.armZ[2] * H + 1, wt = w * 0.8;
      lattice(g).forEach(function (s) { S.push(vtx(s[0], s[1], s[2]), vtx(s[3], s[4], s[5])); });
      // the lighter form for mid distance: the four legs, the waist, the peak and the cross-arms, no bracing
      [[-1, -1], [1, -1], [1, 1], [-1, 1]].forEach(function (c, i, all) {
        var n = all[(i + 1) % 4];
        F.push(vtx(c[0] * b, c[1] * b, 0), vtx(c[0] * w, c[1] * w, zw), vtx(c[0] * w, c[1] * w, zw), vtx(c[0] * wt, c[1] * wt, zt));
        F.push(vtx(c[0] * w, c[1] * w, zw), vtx(n[0] * w, n[1] * w, zw), vtx(c[0] * wt, c[1] * wt, zt), vtx(0, 0, H));
      });
      g.armZ.forEach(function (f, k) { var z = f * H, h = z <= zw ? b + (w - b) * z / zw : w + (wt - w) * (z - zw) / (zt - zw), a = g.arm[k];
        [-1, 1].forEach(function (s) { var tip = vtx(0, s * a, z); F.push(vtx(-h, s * h, z), tip, vtx(h, s * h, z), tip, tip, vtx(0, s * a, z - g.ins)); }); });
      sh = { kind: kind, lattice: true, H: H, a: g.a, arm: Math.max.apply(null, g.arm), bars: g.armZ.map(function (f, k) { return [f * H, g.arm[k]]; }),
             att: attach(g), w3: [2, 3, 6], w1: [6], S: new Uint16Array(S), F: new Uint16Array(F) };
    } else if (kind === '66' && P.lines3d && P.lines3d.geo) {
      // no table for this class in pylons-real.js: a plain mast and one bar at the wire height of the grid module's own class
      var q = P.lines3d.geo(66), arm = q.top * 0.12;
      var m = [vtx(0, 0, 0), vtx(0, 0, q.top), vtx(0, -arm, q.H), vtx(0, arm, q.H)];
      sh = { kind: kind, lattice: false, H: q.top, a: q.span * q.span / (8 * q.sag), arm: arm, bars: [[q.H, arm]],
             att: [[-arm, q.H], [arm, q.H]], w3: [0, 1], w1: [0], S: new Uint16Array(m), F: new Uint16Array(m) };
    } else return kind === '66' ? null : (shapes[kind] = null);   // 66 kV waits for the grid module's class table
    sh.V = new Float32Array(V); sh.n = V.length / 3;
    return (shapes[kind] = sh);
  }

  // ---- the plan: which mapped points carry a tower, and which pairs of towers carry conductors. Pure: no drawing.
  // sections: [{ id, kind, pts: [lat, lon, ...] (the section's mapped points, in order), ends: 0..3 (1 = the first
  // point, 2 = the last, was put on a substation by the release; optional) }]
  // o: { box: {s, n, w, e}, centre: [lat, lon], isSub(lat, lon), inFence(lat, lon), max, has(kind) }
  function metres(la1, lo1, la2, lo2) { var x = (lo2 - lo1) * Math.cos((la1 + la2) * 0.5 * RAD) * 111320, y = (la2 - la1) * 111320; return [x, y]; }
  function plan(sections, o) {
    o = o || {};
    var towers = [], spans = [], byKey = {}, pair = {}, has = o.has || function (k) { return !!shape(k); };
    var st = { sections: 0, points: 0, landed: 0, merged: 0, shared: 0, fenced: 0, outside: 0, dropped: 0, noShape: 0 };
    (sections || []).forEach(function (sec) {
      var kind = String(sec.kind), p = sec.pts, n = p ? p.length >> 1 : 0; if (n < 2) return;
      if (!has(kind)) { st.noShape++; return; }
      st.sections++;
      var prev = null, pla = 0, plo = 0, anchored = false, ends = sec.ends | 0;
      for (var i = 0; i < n; i++) {
        var la = p[2 * i], lo = p[2 * i + 1], end = i === 0 || i === n - 1; st.points++;
        if (end && ((i === 0 ? ends & 1 : ends & 2) || (o.isSub && o.isSub(la, lo)))) {   // the line lands here: no tower, no span
          st.landed++; prev = null; pla = la; plo = lo; anchored = true; continue;
        }
        if (anchored) { var d = metres(pla, plo, la, lo); if (Math.hypot(d[0], d[1]) < MERGE_M) { st.merged++; continue; } }
        if (o.inFence && o.inFence(la, lo)) { st.fenced++; prev = null; pla = la; plo = lo; anchored = true; continue; }
        var key = la.toFixed(5) + ',' + lo.toFixed(5), t = byKey[key];
        if (!t) { t = byKey[key] = { lat: la, lon: lo, kind: kind, key: key, dx: 0, dy: 0, out: [] }; towers.push(t); }
        else { st.shared++; if (+kind > +t.kind) t.kind = kind; }
        if (prev && prev !== t) {
          var v = metres(prev.lat, prev.lon, la, lo), len = Math.hypot(v[0], v[1]) || 1, ux = v[0] / len, uy = v[1] / len;
          [prev, t].forEach(function (q) { var sg = q.dx * ux + q.dy * uy < 0 ? -1 : 1; q.dx += sg * ux; q.dy += sg * uy; });   // one axis per tower, whatever the sense of the sections through it
          var pk = prev.key < key ? prev.key + '|' + key : key + '|' + prev.key;
          if (!pair[pk]) { pair[pk] = 1; spans.push({ a: prev, b: t, kind: kind, len: len, ux: ux, uy: uy }); }
        }
        prev = t; pla = la; plo = lo; anchored = true;
      }
    });
    var b = o.box, c = o.centre;
    towers = towers.filter(function (t) {
      var l = Math.hypot(t.dx, t.dy);
      if (l > 1e-6) { t.ux = t.dx / l; t.uy = t.dy / l; } else { t.ux = 1; t.uy = 0; }   // a lone tower faces east: no neighbour to line it up
      if (b && (t.lat < b.s || t.lat > b.n || t.lon < b.w || t.lon > b.e)) { st.outside++; t.gone = true; return false; }
      return true;
    });
    if (o.max && towers.length > o.max) {   // never silently: the count goes into the stats
      if (c) towers.forEach(function (t) { var m = metres(c[0], c[1], t.lat, t.lon); t.r = m[0] * m[0] + m[1] * m[1]; });
      towers.sort(function (x, y) { return (x.r || 0) - (y.r || 0); });
      towers.slice(o.max).forEach(function (t) { t.gone = true; }); st.dropped = towers.length - o.max; towers.length = o.max;
    }
    spans = spans.filter(function (s) { if (s.a.gone || s.b.gone) return false; s.a.out.push(s); return true; });
    st.towers = towers.length; st.spans = spans.length;
    return { towers: towers, spans: spans, stats: st };
  }

  // ---- state
  var win = null, dirty = true, lastCheck = -1e9, lastProbe = '', want = null, hiddenAt = 0, drawn = false, noted = false;
  var originVer = 0, frameNo = 0, gcur = 0, took = false, F = null, credited = false, creditedFp = false, creditedLp = false;
  var fp = { state: 'idle', at: null, start: null, n: null, trusted: false, count: 0 }, fences = {};
  var SX = new Float32Array(160), SY = new Float32Array(160);

  function sourceOK() { return !!(P.lines3d && typeof P.lines3d.seenPoints === 'function' && typeof P.seen === 'function'); }
  function gridApi() { var l = P.layer && P.layer('grid'); return l && l._api ? l._api : null; }
  function phone(v) { return Math.min(v.w, v.h) < 600; }
  function ground(lat, lon) { try { return P.ground ? P.ground(lat, lon) || 0 : 0; } catch (e) { return 0; } }
  function colour(kind) { try { return (P.lines3d && P.lines3d.colour && P.lines3d.colour(+kind)) || COL[kind]; } catch (e) { return COL[kind]; } }
  // what the GRID rows and the loaded files look like now: a rebuild is due when this changes (no polling of the data)
  function probe() {
    var a = gridApi(), s = P.lines3d && P.lines3d.active && !P.lines3d.active() ? 'a' : 'A';
    if (!a || !a.on || !a.state) return s + Math.floor(lastCheck / 5000);   // no hook: look again every 5 s
    KINDS.concat(['subs']).forEach(function (k) { s += (a.on[k] ? '1' : '0') + (a.state[k] && a.state[k].state === 'ready' ? 'r' : '-'); });
    return s + (fp.state === 'ready' ? 'F' : 'f');
  }
  function boxRound(lat, lon) { var dLat = WINDOW_M / 2 / 111320, dLon = WINDOW_M / 2 / (111320 * Math.cos(lat * RAD)); return { s: lat - dLat, n: lat + dLat, w: lon - dLon, e: lon + dLon }; }

  // ---- the points release (see LP_RELEASE): where it is, reading one file, and the sections it gives
  function lpBase() {
    var m = /[?&]lp=([^&#]+)/.exec(location.search);
    if (m) { try { var u = new URL(decodeURIComponent(m[1]), location.href);
      if (/^https?:$/.test(u.protocol) && (u.origin === location.origin || /^(localhost|127\.0\.0\.1)$/.test(u.hostname))) return { url: u.href.replace(/\/?$/, '/'), trusted: true }; } catch (e) { /* ignore a bad override */ } }
    if (!/^[0-9a-f]{40}$/.test(LP_PIN) || !P.data || !P.data.GA || /[?&]ga=/.test(location.search)) return null;   // off; or a test fixture, which the release does not fit
    var path = 'data/line-points/' + LP_RELEASE + '/';
    return { url: P.data.GA + path, pinned: 'https://raw.githubusercontent.com/Ventusltd/gridatlas/' + LP_PIN + '/' + path, trusted: false };
  }
  var LPB = lpBase(), lp = {};   // lp[kind] = { state: 'idle' | 'loading' | 'wait' | 'ready' | 'absent' | 'unfit', pk, ... }
  // One file into typed arrays: every row's points as [lat, lon, ...] in order, and each row's own extent for the cull.
  // Pure. null when the file is not this schema; a row that does not decode to places on Earth is counted, not used.
  function unpack(j) {
    var A = j && j.applies_to, rows = j && j.rows;
    if (!A || j.schema !== LP_SCHEMA || j.scale !== LP_SCALE || !Array.isArray(rows) || !(A.features > 0)) return null;
    var n = 0, tot = 0, i, r, c;
    for (i = 0; i < rows.length; i++) { r = rows[i]; if (r && r.length >= 3 && typeof r[1] === 'number') { n++; tot += (r.length - 1) >> 1; } }
    var row = new Int32Array(n), at = new Int32Array(n + 1), ll = new Float32Array(tot * 2), bb = new Float32Array(n * 4), q = 0, o = 0, bad = 0;
    for (i = 0; i < rows.length; i++) {
      r = rows[i]; if (!r || r.length < 3 || typeof r[1] !== 'number') continue;   // [row, "unknown"]: no marker from this row
      var lo = 0, la = 0, s = 90, nn = -90, w = 180, e = -180, o0 = o, ok = r[0] === (r[0] | 0) && r[0] >= 0 && r[0] < A.features && (r.length & 1) === 1;
      for (c = 1; ok && c < r.length; c += 2) {
        lo += r[c]; la += r[c + 1]; var y = la / LP_SCALE, x = lo / LP_SCALE;
        if (!(y >= -90 && y <= 90 && x >= -180 && x <= 180)) { ok = false; break; }
        ll[o * 2] = y; ll[o * 2 + 1] = x; o++;
        if (y < s) s = y; if (y > nn) nn = y; if (x < w) w = x; if (x > e) e = x;
      }
      if (!ok) { o = o0; bad++; continue; }
      row[q] = r[0]; at[q] = o0; bb[q * 4] = s; bb[q * 4 + 1] = nn; bb[q * 4 + 2] = w; bb[q * 4 + 3] = e; q++;
    }
    at[q] = o;
    return { n: q, pts: o, bad: bad, listed: rows.length, row: row, at: at, ll: ll, bb: bb, features: A.features | 0, path: String(A.path || ''), release: String(j.release || '') };
  }
  // Ask for the file of each voltage that needs it now. v: the frame's view, f: its focal length in px.
  function lpAsk(v, f, B, a) {
    if (!LPB || !a || !a.on || !a.state || P.offline || !P.data || !P.data.fetchJSON) return;
    KINDS.forEach(function (k) {
      var q = lp[k] || (lp[k] = { state: 'idle', tries: 0 });
      if (q.state === 'wait' && W.performance.now() >= q.until) q.state = 'idle';
      if (q.state !== 'idle' || !a.on[k] || !a.state[k] || a.state[k].state !== 'ready') return;
      var sh = shape(k); if (!sh || v.cam.agl > sh.H * f / PX.min) return;   // too high for a marker of this class to be drawn at all
      if (B && B.allow && !B.allow('pylons')) return;                        // the budget's gate: not in the first moments after an arrival
      var name = 'grid_' + k + 'kv.points.json', ask = function (u) { q.url = u + name; return P.data.fetchJSON(q.url, { cache: false, timeout: 30000 }); };
      q.state = 'loading'; q.tries++;
      ask(LPB.url).catch(function (e) { if (!LPB.pinned) throw e; return ask(LPB.pinned); }).then(function (j) {
        var pk = unpack(j); if (!pk) { q.state = 'unfit'; return; }
        q.pk = pk; q.state = 'ready'; dirty = true;
      }, function (e) {   // not published (404) is final; a lost connection is asked again later, a few times
        var gone = /HTTP 4\d\d/.test(String(e && e.message)) || (e && e.status >= 400 && e.status < 500) || q.tries >= LP_TRIES;
        q.state = gone ? 'absent' : 'wait'; q.until = W.performance.now() + LP_RETRY_MS * q.tries;
      });
    });
  }
  // The file is keyed by the row numbers of one line file: it is used only with that file, row for row
  function lpFits(k, a) {
    var q = lp[k], Lk = a && a.lines ? a.lines(k) : null;
    if (!q || q.state !== 'ready' || !Lk || !Lk.lines || Lk.lines.length !== q.pk.features) return false;
    if (/[?&]ga=/.test(location.search)) return !!LPB && LPB.trusted;   // a test fixture: only with a test copy of the points
    var l = P.layer && P.layer('grid'), src = l && l.src ? String(l.src(k) || '') : '';
    return !!q.pk.path && src.slice(-q.pk.path.length) === q.pk.path;
  }
  // The sections of one voltage with a point inside the box, from the points release: decode is done, this is the cull
  // and the verdict. A row gives a section only when PILOT.seen calls the release's own line of that number 'seen',
  // it is placed overhead, and both have the same number of points. Where the grid module's index also says which
  // sections are plant inside a compound (busbars, bays: its endsOf, wanted by N4's hunk), those rows are left out.
  // An end where the release's own line lands on a substation is where the line lands: no marker at that end.
  function lpVouch(code) {   // 0 pylons, 1 not seen or not an overhead line, 2 plant
    if (P.seen(code) !== 'seen' || P.lines3d.placeName(code) !== 'overhead') return 1;
    return typeof P.lines3d.endsOf === 'function' && !P.lines3d.towerOK(code) ? 2 : 0;
  }
  function lpSections(k, box, a) {
    var q = lp[k].pk, Lk = a.lines(k), ll = Lk.ll, out = [];
    var use = { rows: 0, sections: 0, notSeen: 0, plant: 0, mismatch: 0 };
    var onSub = a.endSub ? function (i) { var r = a.endSub(ll[i * 2], ll[i * 2 + 1]); return !!r && r.d < 3; } : function () { return false; };
    for (var i = 0; i < q.n; i++) {
      if (q.bb[i * 4] > box.n || q.bb[i * 4 + 1] < box.s || q.bb[i * 4 + 2] > box.e || q.bb[i * 4 + 3] < box.w) continue;
      for (var c = q.at[i] * 2, e = q.at[i + 1] * 2, hit = false; c < e && !hit; c += 2) hit = q.ll[c] >= box.s && q.ll[c] <= box.n && q.ll[c + 1] >= box.w && q.ll[c + 1] <= box.e;
      if (!hit) continue;
      use.rows++;
      var L = Lk.lines[q.row[i]];
      if (!L || L.n !== q.at[i + 1] - q.at[i]) { use.mismatch++; continue; }
      var no = lpVouch(L.pl); if (no) { if (no === 1) use.notSeen++; else use.plant++; continue; }
      use.sections++;
      out.push({ id: 'points-' + k + '-' + q.row[i], kind: k, kv: +k, name: L.name, seen: 'seen', from: 'points',
                 ends: (L.ends | 0) | (onSub(L.s) ? 1 : 0) | (onSub(L.s + L.n - 1) ? 2 : 0), pts: q.ll.subarray(q.at[i] * 2, q.at[i + 1] * 2) });
    }
    lp[k].use = use;
    return out;
  }

  // Where the sections come from: the points release where it is loaded and fits the line file; otherwise the grid
  // module. Another reader can take over with PILOT.pylons.source(fn): fn(kind, box) returns the same shape for
  // sections PILOT.seen calls seen, [{ id, kind, seen: 'seen', pts: [lat, lon, ...] in order, ends }], or null to
  // leave a voltage to the readers here. The plan, the drawing and the budget do not change.
  var provider = null;
  // The seen sections of one voltage inside the box, from the grid module's own accessor. If that accessor answers
  // nothing while the voltage is switched on and loaded (it is wired when the grid module loads, which can be before
  // pilot-lines3d.js exists), the same sections are read from the grid layer with the same verdict, towerOK.
  function sectionsOf(k, box, a) {
    if (provider) { var mine = provider(k, box); if (mine) return mine.filter(function (s) { return s && s.seen === 'seen' && s.pts; }); }
    if (a && a.on && a.on[k] && lpFits(k, a)) return lpSections(k, box, a);
    var got = P.lines3d.seenPoints(k, box) || [];
    if (got.length || !a || !a.on || !a.on[k] || !a.lines || !P.lines3d.towerOK) return got;
    var Lk = a.lines(k); if (!Lk || !Lk.lines) return got;
    var ll = Lk.ll, out = [];
    Lk.lines.forEach(function (L, li) {
      if (!P.lines3d.towerOK(L.pl)) return;
      for (var i = L.s * 2, e = (L.s + L.n) * 2, hit = false; i < e && !hit; i += 2) hit = ll[i] >= box.s && ll[i] <= box.n && ll[i + 1] >= box.w && ll[i + 1] <= box.e;
      if (hit) out.push({ id: 'grid-' + k + '-' + li, kind: k, kv: +k, seen: P.seen(L.pl), ends: L.ends | 0, pts: ll.subarray(L.s * 2, (L.s + L.n) * 2) });
    });
    return out;
  }
  function rebuild(lat, lon) {
    var box = boxRound(lat, lon), secs = [], a = gridApi();
    var from = {};
    KINDS.forEach(function (k) { try { sectionsOf(k, box, a).forEach(function (s) { if (!s.seen || s.seen === 'seen') { secs.push(s); from[k] = s.from || 'grid'; } }); } catch (e) { /* one voltage failing leaves the others */ } });
    var isSub = a && a.endSub ? function (la, lo) { var r = a.endSub(la, lo); return !!r && r.d < 3; } : null;
    var rings = windowRings(box, a), fenced = !rings ? (fp.state === 'ready' ? inFence : null) : !rings.length ? null : function (la, lo) {
      for (var i = 0; i < rings.length; i++) { var q = rings[i]; if (la >= q.s && la <= q.n && lo >= q.w && lo <= q.e && inRing(la, lo, q.r)) return true; }
      return false;
    };
    var pl = plan(secs, { box: box, centre: [lat, lon], isSub: isSub, inFence: fenced, max: MAX_TOWERS });
    var old = {}; if (win) win.towers.forEach(function (t) { old[t.key] = t; });
    pl.towers.forEach(function (t) { var q = old[t.key]; if (q && q.t0 !== undefined) t.t0 = q.t0; t.ov = -1; t.gz = 0; });
    win = { lat: lat, lon: lon, box: box, towers: pl.towers, spans: pl.spans, stats: pl.stats, sections: secs.length, from: from,
            points: KINDS.some(function (k) { return from[k] === 'points'; }) };
    dirty = false; gcur = 0;
  }
  function maybeRebuild(v, now) {
    if (!dirty && now >= lastCheck && now - lastCheck < CHECK_MS) return;
    lastCheck = now;
    var c = v.cam, at = want || (win ? [win.lat, win.lon] : [c.lat, c.lon]), pr = probe();
    if (win && !want) { var m = metres(win.lat, win.lon, c.lat, c.lon); if (Math.abs(m[0]) > RECENTRE_M || Math.abs(m[1]) > RECENTRE_M) at = [c.lat, c.lon]; }
    if (dirty || !win || pr !== lastProbe || at[0] !== win.lat || at[1] !== win.lon) { lastProbe = pr; want = null; rebuild(at[0], at[1]); }
  }

  // ---- mapped outlines (the fence)
  function fpUrl() {
    var m = /[?&]fp=([^&#]+)/.exec(location.search);
    if (m) { try { var u = new URL(decodeURIComponent(m[1]), location.href);
      if (/^https?:$/.test(u.protocol) && (u.origin === location.origin || /^(localhost|127\.0\.0\.1)$/.test(u.hostname))) return { url: u.href, trusted: true }; } catch (e) { /* ignore a bad override */ } }
    return { url: FP_URL, trusted: false };
  }
  function setFootprints(j, trusted) {
    var f = (j && j.f) || [], n = 0, tot = 0, i, k;
    for (i = 0; i < f.length; i++) { if (f[i] && f[i][2] && f[i][2].length >= 4) { tot += f[i][2].length; if (f[i][0] >= n) n = f[i][0] + 1; } }
    var at = new Float32Array(tot * 2), start = new Int32Array(n + 1).fill(-1), len = new Int32Array(n), o = 0;
    for (i = 0; i < f.length; i++) { var r = f[i] && f[i][2]; if (!r || r.length < 4) continue; start[f[i][0]] = o; len[f[i][0]] = r.length;
      for (k = 0; k < r.length; k++) { at[o * 2] = r[k][1]; at[o * 2 + 1] = r[k][0]; o++; } }
    fp = { state: 'ready', at: at, start: start, len: len, n: n, trusted: !!trusted, count: f.length, atlas: String((j && j.atlas) || '') };
    fences = {}; dirty = true;
  }
  function fpApplies() {   // the file is keyed by the release's substation number: use it only with that release
    if (fp.state !== 'ready') return false; if (fp.trusted) return true;
    var l = P.layer && P.layer('grid'), src = l && l.src ? String(l.src('subs') || '') : '';
    return fp.atlas === FP_ATLAS && src.indexOf(FP_ATLAS) >= 0 && !/[?&]ga=/.test(location.search);
  }
  function loadFootprints() {
    if (fp.state !== 'idle' || P.offline || !P.data || !P.data.fetchJSON) { if (fp.state === 'idle' && P.offline) fp.state = 'offline'; return; }
    var u = fpUrl(); fp.state = 'loading';
    P.data.fetchJSON(u.url, { timeout: 30000 }).then(function (j) { setFootprints(j, u.trusted); }, function () { fp.state = 'failed'; });
  }
  function ring(i) { if (fp.state !== 'ready' || i < 0 || i >= fp.n || fp.start[i] < 0) return null; return fp.at.subarray(fp.start[i] * 2, (fp.start[i] + fp.len[i]) * 2); }
  function inRing(la, lo, r) {   // even-odd (pylons-real.js:62-64)
    var c = false, n = r.length >> 1;
    for (var i = 0, j = n - 1; i < n; j = i++) { var yi = r[2 * i], xi = r[2 * i + 1], yj = r[2 * j], xj = r[2 * j + 1];
      if ((yi > la) !== (yj > la) && lo < (xj - xi) * (la - yi) / (yj - yi) + xi) c = !c; }
    return c;
  }
  function inFence(la, lo) {   // inside the mapped outline of a substation within 1 km (the grid module finds the nearest)
    if (!fpApplies()) return false;
    var a = gridApi(), near = a && a.endSub ? a.endSub(la, lo) : null, r = near ? ring(near.i) : null;
    return !!r && inRing(la, lo, r);
  }
  // the mapped outlines of the substations in and just round the window (null: the grid module does not list them)
  function windowRings(box, a) {
    var S = a && a.subs ? a.subs() : null; if (!S || !S.lat) return null;
    var out = [], m = 0.01; if (!fpApplies()) return out;
    for (var i = 0; i < S.n; i++) {
      var la = S.lat[i], lo = S.lon[i]; if (la < box.s - m || la > box.n + m || lo < box.w - m * 2 || lo > box.e + m * 2) continue;
      var r = ring(i); if (!r) continue;
      var q = { r: r, s: 90, n: -90, w: 180, e: -180 };
      for (var k = 0; k < r.length; k += 2) { if (r[k] < q.s) q.s = r[k]; if (r[k] > q.n) q.n = r[k]; if (r[k + 1] < q.w) q.w = r[k + 1]; if (r[k + 1] > q.e) q.e = r[k + 1]; }
      out.push(q);
    }
    return out;
  }
  function fenceFor(o, now, dist) {   // o: one entry of what the substation layer drew this frame
    var f = fences[o.i]; if (f !== undefined) return f;
    var r = fpApplies() ? ring(o.i) : null;
    if (!r || P.seen({ type: 'substation', index: o.i }) !== 'seen') return (fences[o.i] = null);   // not mapped, or not seen: a still marker, nothing rises
    var n = r.length >> 1, cum = new Float32Array(n), per = 0;
    for (var k = 1; k < n; k++) { var m = metres(r[2 * k - 2], r[2 * k - 1], r[2 * k], r[2 * k + 1]); per += Math.hypot(m[0], m[1]); cum[k] = per; }
    f = { i: o.i, r: r, n: n, cum: cum, per: per || 1, x: new Float32Array(n), y: new Float32Array(n), gz: new Float32Array(n), ov: -1,
          t0: REDUCED ? -1e12 : now + START_MS + dist / WAVE_MPS * 1000 };
    return (fences[o.i] = f);
  }

  // ---- drawing
  function newStats(why) { return { why: why || '', towers: 0, exact: 0, lattice: 0, frame: 0, bars: 0, masts: 0, spans: 0, fences: 0, segs: 0, want: 0, granted: 0, skipped: 0, rising: 0, waiting: 0, standing: 0, clipped: 0 }; }
  function say(towers, fence, points) {   // the label, once, in the credit line, only while there is something it describes
    if (points !== creditedLp) { creditedLp = points; layer.credit = points ? LP_CREDIT : ''; if (P.credit) P.credit('pylons-points', ''); }   // the core reads a layer's credit when it rebuilds the line
    if (towers !== credited && P.credit) { credited = towers; P.credit('pylons', towers ? LABEL : ''); }
    if (fence !== creditedFp && P.credit) { creditedFp = fence; P.credit('pylons-outline', fence ? FP_CREDIT : ''); }
  }
  function hide(why, now) { F = newStats(why); if (!hiddenAt) hiddenAt = now || 1; say(false, false, false); }
  function cost(sh, lod) { return lod === 0 ? 1 : lod === 1 ? 1 + sh.bars.length : lod === 2 ? sh.F.length >> 1 : sh.S.length >> 1; }
  function lodOf(sh, hpx) { return hpx >= PX.exact ? 4 : hpx >= PX.lattice ? 3 : hpx >= PX.frame ? 2 : hpx >= PX.bar ? 1 : 0; }

  function drawTower(path, t, sh, lod, s, v) {
    var bx = t._bx, by = t._by, top = v.projectXYZ(t.x, t.y, t.gz + sh.H * s);
    if (!top) { t._lod = -1; return 0; }
    var zx = (top.x - bx) / sh.H, zy = (top.y - by) / sh.H; t._zx = zx; t._zy = zy; t._lx = t._ly = 0;
    if (lod === 0) { path.moveTo(bx, by); path.lineTo(top.x, top.y); t._lod = 0; return 1; }
    var A = sh.arm, lf = v.projectXYZ(t.x - t.uy * A, t.y + t.ux * A, t.gz);
    if (!lf) { path.moveTo(bx, by); path.lineTo(top.x, top.y); t._lod = 0; return 1; }
    var lx = (lf.x - bx) / A, ly = (lf.y - by) / A; t._lx = lx; t._ly = ly;
    var al = lod >= 2 ? v.projectXYZ(t.x + t.ux * A, t.y + t.uy * A, t.gz) : null;
    if (lod === 1 || !al) {
      path.moveTo(bx, by); path.lineTo(top.x, top.y);
      for (var k = 0; k < sh.bars.length; k++) { var z = sh.bars[k][0], a = sh.bars[k][1], px = bx + z * zx, py = by + z * zy;
        path.moveTo(px - a * lx, py - a * ly); path.lineTo(px + a * lx, py + a * ly); }
      t._lod = 1; return 1 + sh.bars.length;
    }
    var V = sh.V, n = sh.n, i, q;
    if (lod === 4) {   // close enough for perspective to show across the tower: every vertex through the camera
      for (i = 0; i < n; i++) { q = v.projectXYZ(t.x + t.ux * V[3 * i] - t.uy * V[3 * i + 1], t.y + t.uy * V[3 * i] + t.ux * V[3 * i + 1], t.gz + V[3 * i + 2] * s);
        if (q) { SX[i] = q.x; SY[i] = q.y; } else SX[i] = NaN; }
    } else {
      var ux = (al.x - bx) / A, uy = (al.y - by) / A;
      for (i = 0; i < n; i++) { var av = V[3 * i], lv = V[3 * i + 1], zv = V[3 * i + 2]; SX[i] = bx + av * ux + lv * lx + zv * zx; SY[i] = by + av * uy + lv * ly + zv * zy; }
    }
    var I = lod === 2 ? sh.F : sh.S, c = 0;
    for (i = 0; i < I.length; i += 2) { var p0 = I[i], p1 = I[i + 1]; if (SX[p0] !== SX[p0] || SX[p1] !== SX[p1]) continue; path.moveTo(SX[p0], SY[p0]); path.lineTo(SX[p1], SY[p1]); c++; }
    t._lod = lod; return c;
  }
  // conductors of one span, from the tower that stood first; rev 0..1 is how much of the span is strung
  function drawSpan(path, sp, rev, left, f) {
    var a = sp.a, b = sp.b, first = (a.t0 || 0) <= (b.t0 || 0) ? a : b, far = first === a ? b : a;
    var sh = shape(sp.kind), hpx = Math.max(a._h, b._h);
    var idx = hpx >= PX.frame ? null : hpx >= PX.bar ? sh.w3 : hpx >= PX.min ? sh.w1 : false; if (idx === false) return 0;
    var nw = idx ? idx.length : sh.att.length, sag = sp.len * sp.len / (8 * sh.a);
    var zm = (Math.abs(a._zy) + Math.abs(b._zy)) * 0.5, K = sag * zm >= 1.5 ? (hpx >= PX.frame ? 6 : 3) : 1;
    if (nw * K > left) { K = 1; if (nw > left) { idx = sh.w1; nw = 1; if (left < 1) return 0; } }
    // each wire keeps to one side of the span at both ends, whichever way each tower happens to face
    var sa = first.ux * sp.ux + first.uy * sp.uy < 0 ? -1 : 1, sb = far.ux * sp.ux + far.uy * sp.uy < 0 ? -1 : 1;
    for (var w = 0; w < nw; w++) {
      var at = sh.att[idx ? idx[w] : w], l = at[0], z = at[1], drop = l ? sag : sag * 0.7;
      var x0 = first._bx + l * sa * first._lx + z * first._zx, y0 = first._by + l * sa * first._ly + z * first._zy;
      var x1 = far._bx + l * sb * far._lx + z * far._zx, y1 = far._by + l * sb * far._ly + z * far._zy;
      path.moveTo(x0, y0);
      for (var k = 1; k <= K; k++) {
        var u = rev * k / K, d = 4 * drop * u * (1 - u);
        path.lineTo(x0 + (x1 - x0) * u - d * (first._zx + (far._zx - first._zx) * u), y0 + (y1 - y0) * u - d * (first._zy + (far._zy - first._zy) * u));
      }
    }
    return nw * K;
  }
  // A span whose other tower is behind the viewer (flying along the line, the wires overhead): each wire in world
  // metres through the core's clipped line (view.line), so it runs off the screen edge instead of vanishing.
  function drawSpanClipped(g, v, sp, a, b) {
    var sh = shape(sp.kind), sag = sp.len * sp.len / (8 * sh.a), K = 6, n = 0;
    var sa = a.ux * sp.ux + a.uy * sp.uy < 0 ? -1 : 1, sb = b.ux * sp.ux + b.uy * sp.uy < 0 ? -1 : 1;
    for (var w = 0; w < sh.att.length; w++) {
      var l = sh.att[w][0], z = sh.att[w][1], drop = l ? sag : sag * 0.7;
      var x0 = a.x - a.uy * l * sa, y0 = a.y + a.ux * l * sa, z0 = a.gz + z, x1 = b.x - b.uy * l * sb, y1 = b.y + b.ux * l * sb, z1 = b.gz + z;
      var p = P.toLatLon(x0, y0), pz = z0;
      for (var k = 1; k <= K; k++) { var u = k / K, q = P.toLatLon(x0 + (x1 - x0) * u, y0 + (y1 - y0) * u), qz = z0 + (z1 - z0) * u - 4 * drop * u * (1 - u);
        v.line([p[0], p[1], pz], [q[0], q[1], qz]); p = q; pz = qz; n++; }
    }
    return n;
  }
  function drawFence(path, f, v, now, left) {
    if (f.ov !== originVer || (frameNo & 127) === 0) { for (var i = 0; i < f.n; i++) { var q = P.fromLatLon(f.r[2 * i], f.r[2 * i + 1]); f.x[i] = q[0]; f.y[i] = q[1]; f.gz[i] = ground(f.r[2 * i], f.r[2 * i + 1]); } f.ov = originVer; }
    var age = now - f.t0; if (age <= 0) return 0;
    var rev = REDUCED ? 1 : Math.min(1, age / FENCE_MS), h = FENCE_H * (REDUCED ? 1 : ease(age / RISE_MS)), c = 0, lim = rev * f.per;
    var c0 = v.projectXYZ(f.x[0], f.y[0], f.gz[0]); if (!c0) return 0;
    var hpx = FENCE_H * (v.f || 500) / c0.d, posts = hpx >= 4, both = hpx >= 0.75;
    var pb = c0, pt = v.projectXYZ(f.x[0], f.y[0], f.gz[0] + h);
    for (var k = 1; k < f.n && f.cum[k - 1] < lim && c + 3 <= left; k++) {
      var e = f.cum[k] - f.cum[k - 1], u = e > 0 ? Math.min(1, (lim - f.cum[k - 1]) / e) : 1;
      var x = f.x[k - 1] + (f.x[k] - f.x[k - 1]) * u, y = f.y[k - 1] + (f.y[k] - f.y[k - 1]) * u, z = f.gz[k - 1] + (f.gz[k] - f.gz[k - 1]) * u;
      var nb = v.projectXYZ(x, y, z), nt = v.projectXYZ(x, y, z + h);
      if (pt && nt) { path.moveTo(pt.x, pt.y); path.lineTo(nt.x, nt.y); c++; }
      if (both && pb && nb) { path.moveTo(pb.x, pb.y); path.lineTo(nb.x, nb.y); c++; }
      if (both && pb && pt) { path.moveTo(pb.x, pb.y); path.lineTo(pt.x, pt.y); c++; }   // a post at each mapped corner
      if (posts && pb && nb && pt && nt) { var np = Math.min(40, Math.floor(e * u / POST_M));
        for (var j = 1; j < np && c < left; j++) { var w = j / np; path.moveTo(pb.x + (nb.x - pb.x) * w, pb.y + (nb.y - pb.y) * w); path.lineTo(pt.x + (nt.x - pt.x) * w, pt.y + (nt.y - pt.y) * w); c++; } }
      pb = nb; pt = nt;
    }
    return c;
  }

  function draw(g, v, now) {
    frameNo++;
    if (!sourceOK()) return hide('no seen source: PILOT.seen and PILOT.lines3d.seenPoints are not loaded', now);
    var B = P.budget, caps = B && B.caps ? B.caps(v) : null;
    if (B && B.jumping && B.jumping()) return hide('jump', now);
    if (caps ? !caps.towers : (v.lod || 0) > 1) return hide('level of detail', now);
    if (P.lines3d.active && !P.lines3d.active()) return hide('grid lines in 3D switched off', now);
    if (!took && P.lines3d.markers) { P.lines3d.markers(false); took = true; }   // this module draws the towers; the grid module's plain markers stand down
    var f = v.f || Math.max(v.w, v.h) * 0.62;
    if (LPB) lpAsk(v, f, B, gridApi());
    maybeRebuild(v, now);
    var st = newStats(''), cll = P.fromLatLon(v.cam.lat, v.cam.lon), cxm = cll[0], cym = cll[1];
    if (hiddenAt) {   // back in view: stand up again, nearest first
      if ((drawn && now - hiddenAt > HIDE_MS) || !drawn) { win.towers.forEach(function (t) { t.t0 = undefined; }); Object.keys(fences).forEach(function (k) { if (fences[k]) fences[k].t0 = REDUCED ? -1e12 : now + START_MS + Math.hypot(fences[k].x[0] - cxm, fences[k].y[0] - cym) / WAVE_MPS * 1000; }); }
      hiddenAt = 0;
    }
    drawn = true;
    var T = win.towers, n = T.length, vis = [], i, t, sh;
    for (i = 0; i < Math.min(24, n); i++) { t = T[gcur = (gcur + 1) % n]; t.gz = ground(t.lat, t.lon); }   // terrain arrives late: a few heights are read again each frame
    for (i = 0; i < n; i++) {
      t = T[i]; t._f = 0;
      if (t.ov !== originVer) { var q = P.fromLatLon(t.lat, t.lon); t.x = q[0]; t.y = q[1]; t.gz = ground(t.lat, t.lon); t.ov = originVer; }
      if (t.t0 === undefined) t.t0 = REDUCED ? -1e12 : now + START_MS + Math.hypot(t.x - cxm, t.y - cym) / WAVE_MPS * 1000;
      var s = REDUCED ? 1 : ease((now - t.t0) / RISE_MS);
      if (s <= 0) { st.waiting++; continue; }
      if (s < 1) st.rising++; else st.standing++;
      var b = v.projectXYZ(t.x, t.y, t.gz); if (!b) continue;
      sh = shape(t.kind); var hpx = sh.H * f / b.d;
      var mx = hpx * (1 + 450 / sh.H);   // its own width and one long span to the side
      if (hpx < PX.min || b.x < -mx || b.x > v.w + mx || b.y < -20 || b.y > v.h + hpx * 1.2) continue;
      t._bx = b.x; t._by = b.y; t._d = b.d; t._h = hpx; t._s = s; t._off = b.x < -hpx || b.x > v.w + hpx; vis.push(t);
    }
    vis.sort(function (a, b2) { return a._d - b2._d; });
    var wantSeg = 0;
    for (i = 0; i < vis.length; i++) { sh = shape(vis[i].kind); wantSeg += cost(sh, lodOf(sh, vis[i]._h)) + (vis[i]._h >= PX.frame ? 42 : vis[i]._h >= PX.bar ? 9 : 1); }
    var own = phone(v) ? OWN_SEG.phone : OWN_SEG.desk, ask = Math.min(wantSeg + (vis.length && vis[0]._h >= PX.frame ? 126 : 0), own);   // room for the spans behind the viewer
    var left = ask && B && B.take ? B.take('pylons', ask) : ask;
    st.want = wantSeg; st.granted = left;
    var near = new Path2D(), farP = new Path2D(), wires = {}, fenceP = null, nearN = 0, farN = 0;
    for (i = 0; i < vis.length; i++) {
      t = vis[i]; sh = shape(t.kind);
      var lod = lodOf(sh, t._h), keep = vis.length - i - 1;   // every tower still to come keeps one segment for its mast
      if (t._off && lod > 1) lod = 1;                          // off the side of the screen: only what its span needs
      while (lod > 0 && cost(sh, lod) > left - keep) lod = lod === 4 ? 2 : lod - 1;
      if (left < 1) { st.skipped++; continue; }
      var isNear = t._h >= PX.frame, c = drawTower(isNear ? near : farP, t, sh, lod, t._s, v);
      if (!c) continue;
      if (isNear) nearN++; else farN++;
      left -= c; st.segs += c; st.towers++; t._f = frameNo;
      if (t._lod === 4) st.exact++; else if (t._lod === 3) st.lattice++; else if (t._lod === 2) st.frame++; else if (t._lod === 1) st.bars++; else st.masts++;
    }
    var clip = [];
    for (i = 0; i < n; i++) {   // spans with one tower in view, close, and the other behind the viewer
      t = T[i]; if (clip.length >= 3) break;
      for (var kc = 0; kc < t.out.length; kc++) {
        var sc = t.out[kc], ta = sc.a, tb = sc.b, inA = ta._f === frameNo, inB = tb._f === frameNo;
        if (inA === inB || (inA ? ta : tb)._h < PX.frame || (inA ? ta : tb)._s < 1) continue;
        var hid = inA ? tb : ta; if (v.projectXYZ(hid.x, hid.y, hid.gz + 20)) continue;          // only when it is truly behind
        if (!REDUCED && now - hid.t0 < RISE_MS * (1 + STRING_AT) + STRING_MS) continue;          // its tower is up and strung
        clip.push(sc);
      }
    }
    for (i = 0; i < vis.length && left > 0; i++) {
      t = vis[i]; if (t._f !== frameNo) continue;
      for (var k = 0; k < t.out.length && left > 0; k++) {
        var sp = t.out[k], o2 = sp.b; if (o2._f !== frameNo || t._s < 1 || o2._s < 1) continue;
        var rev = REDUCED ? 1 : Math.min(1, (now - Math.max(t.t0, o2.t0) - RISE_MS * STRING_AT) / STRING_MS); if (rev <= 0) continue;
        var cs = drawSpan(wires[sp.kind] || (wires[sp.kind] = new Path2D()), sp, rev, left, f);
        if (cs) { left -= cs; st.segs += cs; st.spans++; }
      }
    }
    // the mapped fence of each seen substation the grid module drew this frame
    var sl = P.layer && P.layer('grid-subs'), list = sl && sl.visible !== false && sl._drawn ? sl._drawn : [];
    var fl = [];
    for (i = 0; i < list.length; i++) {
      var o = list[i]; if (o.d > FENCE_RANGE_M || o.la == null) continue;
      if (fp.state === 'idle' && o.d < FP_LOAD_M && v.cam.agl < FP_LOAD_AGL && (!B || !B.allow || B.allow('pylons')) &&
          (o.seen === 1 || P.seen({ type: 'substation', index: o.i }) === 'seen')) loadFootprints();
      if (fp.state !== 'ready') continue;
      var fe = fenceFor(o, now, o.d); if (fe && now > fe.t0) fl.push(fe);
    }
    if (fl.length) {
      var askF = Math.min(fl.length * 260, 1200), leftF = B && B.take ? B.take('pylons', askF) : askF; st.granted += leftF;
      for (i = 0; i < fl.length && leftF >= 4; i++) {
        var cf = drawFence(fenceP || (fenceP = new Path2D()), fl[i], v, now, leftF);
        if (cf) { leftF -= cf; st.segs += cf; st.fences++; }
      }
    }
    say(st.towers > 0, st.fences > 0, st.towers > 0 && !!win.points);
    if (st.segs) {
      g.save(); g.lineCap = 'round'; g.lineJoin = 'round';
      Object.keys(wires).forEach(function (kd) { g.strokeStyle = colour(kd); g.globalAlpha = 0.9; g.lineWidth = 1; g.stroke(wires[kd]); });
      g.globalAlpha = 1;
      if (farN) { g.strokeStyle = 'rgba(' + STEEL + ',0.6)'; g.lineWidth = 1.25; g.stroke(farP); }
      if (nearN) {
        if (!caps || caps.q < 2) { g.strokeStyle = 'rgba(0,0,0,0.35)'; g.lineWidth = 2.5; g.stroke(near); }   // a dark edge so steel reads on pale ground
        g.strokeStyle = 'rgba(' + STEEL + ',0.9)'; g.lineWidth = 1; g.stroke(near);
      }
      if (fenceP) { g.strokeStyle = 'rgba(' + STEEL + ',0.85)'; g.lineWidth = 1.25; g.stroke(fenceP); }
      if (clip.length && v.line && P.toLatLon && g.canvas && g.canvas.id === 'pv') {   // the core's clip draws on the page's own canvas only
        for (i = 0; i < clip.length && left >= 42; i++) {
          g.beginPath(); var cc = drawSpanClipped(g, v, clip[i], clip[i].a, clip[i].b);
          g.strokeStyle = colour(clip[i].kind); g.globalAlpha = 0.9; g.lineWidth = 1; g.stroke(); g.beginPath();
          left -= cc; st.segs += cc; st.clipped++;
        }
        g.globalAlpha = 1;
      }
      g.restore();
      if (!noted && st.towers) {   // said once, where the reader will see it; the credit line carries it for as long as the layer shows
        noted = true; var seen = false; try { seen = sessionStorage.getItem('p-pylons-note') === '1'; sessionStorage.setItem('p-pylons-note', '1'); } catch (e) { /* private mode */ }
        if (!seen && P.note) P.note(NOTE, 7000);
      }
    }
    F = st;
  }

  var layer = { id: 'pylons', title: 'Pylons at the mapped points of overhead lines, and mapped substation fences (shape by voltage class, not surveyed)', order: 36,
    visible: true, group: 'grid', credit: '', draw: draw, onOrigin: function () { originVer++; } };   // credit: see say()
  if (P.on) {
    P.on('grid:ready', function () { dirty = true; });
    P.on('lines3d:state', function () { dirty = true; });
    P.on('arrive', function (d) { if (d && isFinite(d.lat) && isFinite(d.lon)) { want = [+d.lat, +d.lon]; dirty = true; } });   // the window is centred on the place he came to survey
    P.on('origin', function () { originVer++; });
    // this layer switched off: the grid module's plain markers are the stand-in again, from the next frame
    P.on('frame', function () { if (took && layer.visible === false) { took = false; if (P.lines3d && P.lines3d.markers) P.lines3d.markers(true); F = newStats('layer switched off'); say(false, false, false); } });
  }
  P.pylons = {
    active: function () { return sourceOK() && !!F && !F.why; },
    byRule: function () { return BY_RULE; },
    stats: function () {
      var a = gridApi(), pts = { on: !!LPB, release: LP_RELEASE, pin: LP_PIN, local: !!(LPB && LPB.trusted) };
      KINDS.forEach(function (k) { var q = lp[k]; pts[k] = q ? { state: q.state, tries: q.tries, rows: q.pk ? q.pk.n : 0, points: q.pk ? q.pk.pts : 0, unusable: q.pk ? q.pk.bad : 0, fits: lpFits(k, a), use: q.use || null } : { state: 'idle' }; });
      return { window: win ? { lat: win.lat, lon: win.lon, sideM: WINDOW_M, sections: win.sections, towers: win.towers.length, spans: win.spans.length, from: JSON.parse(JSON.stringify(win.from || {})), plan: JSON.parse(JSON.stringify(win.stats)) } : null,
        frame: F ? JSON.parse(JSON.stringify(F)) : null, footprints: { state: fp.state, count: fp.count, applies: fpApplies() }, points: pts, reduced: REDUCED, byRule: BY_RULE }; },
    plan: plan, unpack: unpack, shape: shape, ease: ease,
    source: function (fn) { provider = typeof fn === 'function' ? fn : null; dirty = true; return !!provider; },
    // for the line card: does the points release, in use for this voltage, give a section with this line code its pylons?
    marks: function (kind, code) { kind = String(kind); var a = gridApi(); return !!(a && a.on && a.on[kind] && lpFits(kind, a) && !lpVouch(code)); },
    rebuild: function () { dirty = true; }, replay: function () { hiddenAt = hiddenAt || 1; drawn = false; },
    towers: function () { return win ? win.towers.map(function (t) { return { lat: t.lat, lon: t.lon, kind: t.kind, t0: t.t0, lod: t._f === frameNo ? t._lod : -1 }; }) : []; },
    _setFootprints: setFootprints, NUM: { WINDOW_M: WINDOW_M, MAX_TOWERS: MAX_TOWERS, MERGE_M: MERGE_M, RISE_MS: RISE_MS, STRING_MS: STRING_MS, WAVE_MPS: WAVE_MPS, START_MS: START_MS, PX: PX }, LABEL: LABEL, NOTE: NOTE
  };
  if (P.addLayer) P.addLayer(layer);
})();
