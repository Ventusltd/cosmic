/* Pilot module "zoomout" (Grid Highway lane ZOOMOUT, APOGEE-71): see the whole GB transmission network from up to
   ~1000 km, with level of detail.

   The core (pilot.js, ZOOMOUT edits) lets the camera climb to PILOT.maxAlt, eases height on a log scale (PILOT.zoomBy:
   pinch, Ctrl+wheel, the - and = keys), tips the camera toward the ground high up and, from v.lod 4 (25 km above
   ground) draws only layers marked wide. This module is that wide layer:
     v.lod 4 (25-150 km): 400 and 275 kV lines simplified along their mapped route (Douglas-Peucker, 40 m: about a
                          pixel on a phone at 25 km; TF2, VR-1 placement), substations of the 275 kV class and above,
                          labels for named 400 kV substations through the core label placer;
     v.lod 5 (150 km+):   400 and 275 kV lines simplified at 1 km (about a pixel at 500 km), short spans dropped,
                          400/275 kV nodes as small dots. Until 7 December the copies kept a vertex every 1.5 and 6 km,
                          which cut bends: lines were drawn up to 520 m (7 to 10 px) beside their mapped route.
   WIDE-132 (B11, owner addendum 21): a voltage the visitor has switched on is drawn at every height. From 25 km up,
   132 and 66 kV (when switched on) are one thin stroke each in the grid module's own colour, under 275 and 400 kV,
   simplified along their mapped route (Douglas-Peucker, 40 m / 150 m / 0.5 / 1 / 2 km; never a grid staircase), from the lines the
   grid module has already parsed (no second download, no second parse). Segments come from PILOT.budget: 400 and
   275 kV are counted first with take() and never cut; 132 then 66 kV ask takeThin(), so a spent pool thins 66 kV
   first, then 132 kV, evenly over the map (segments sit in a golden-ratio hash order, so any cut is a spread, not a
   hole). When a switched-on voltage is thinned or cannot be drawn at all, its row in the Grid panel says so.
   Lower down the grid module draws (with its own caps by height), and UKPN secondaries only close to the ground. With the dark grid on, the ground stays a dark wireframe
   graticule to the horizon at every height.

   PILOT.overview()  flies up to frame the whole GB network (north up, pitched down) and resolves on arrival;
   PILOT.overview.back() returns to where the visitor was. VIEW > Whole network and the Z key toggle the two.

   Never lost (B04, review R3 item 1): the return pose is saved the moment the camera first climbs past 25 km (v.lod 3 to
   4) by any means (pinch, keys, stick, overview), and it is the pose where that climb began, not the 25 km point. It is
   never overwritten while high and is dropped once the camera is back below 25 km. While high it shows as a ring
   "You were here" on the ground (tap it to go back) and as one chip "Back down" above the command row, which exists in
   the DOM only while the camera is above 25 km. With no saved pose (a #view=network link) the chip reads "Fly down".

   Data: the GridAtlas atlas-v9 release files the grid module already uses (OpenStreetMap contributors, ODbL), through
   P.data.fetchJSON (memoised, so no second download); fetched only once the view first climbs to v.lod 4 or the
   whole network is asked for. Illustrative network model from public data; not live; not a connection study.
   Apache-2.0. No globals besides window.PILOT. */
(function () {
  'use strict';
  var P = window.PILOT, D = document, W = window;
  if (!P) return;
  if (!P.addLayer) return;
  P.module('zoomout', { version: '1', owner: 'APOGEE-71' });

  var KINDS = ['400', '275'];
  var COL = { '400': '#0054ff', '275': '#ff0000' }, GLOW = { '400': 'rgba(0,84,255,0.28)', '275': 'rgba(255,0,0,0.26)' };
  // Douglas-Peucker tolerance in metres (TF2): about one phone pixel at 25 km (v.lod 4) and at 500 km (v.lod 5: fewer
  // segments than the old 6 km spacing, so the thin lines keep their share);
  // was a vertex every step metres, which cut bends
  var LVL = { 4: { tol: 40, minLen: 300 }, 5: { tol: 1000, minLen: 1500 } };
  var GB = { s: 49.9, n: 59.0, w: -7.6, e: 1.8 };   // mainland GB, Orkney and the islands the 400/275 kV network reaches
  var HIGH = 25000;                                 // v.lod 4: above this the return pose is held and "Back down" is offered
  var rad = Math.PI / 180, R_E = 6378137;
  var esc = P.esc || function (s) { return String(s == null ? '' : s); };
  var NET = {}, NODES = null, state = 'idle', backTo = null;
  // anchor: the pose where the current climb began (follows the camera while low unless it only rises straight up)
  var anchor = null, beenHigh = false, wasLow = true, savedAt = 0, noSave = false;   // noSave: a #view=network link has no place to go back to
  function poseNow() { var c = P.camLL && P.camLL(); return c && isFinite(c.lat) ? { lat: c.lat, lon: c.lon, agl: c.agl, hdg: c.hdg, pitch: c.pitch } : null; }
  function angDiff(a, b) { return Math.abs(((a - b) % 360 + 540) % 360 - 180); }
  function trackPose() {
    var c = poseNow(); if (!c) return;
    if (c.agl < HIGH) {
      if (beenHigh) { backTo = null; beenHigh = false; anchor = null; }   // back down by any route: the saved pose has done its job
      else if (backTo && Date.now() - savedAt > 12000 && approxM(backTo.lat, backTo.lon, c.lat, c.lon) > Math.max(300, 0.1 * c.agl)) backTo = null;   // a climb asked for but never made
      if (!anchor || approxM(anchor.lat, anchor.lon, c.lat, c.lon) > Math.max(100, 0.05 * c.agl) || c.agl < anchor.agl * 1.02) anchor = c;
      else if (angDiff(anchor.hdg, c.hdg) > 1 || Math.abs(anchor.pitch - c.pitch) > 0.02) { anchor.hdg = c.hdg; anchor.pitch = c.pitch; }   // turned on the spot while climbing
      wasLow = true;
    } else {
      if (wasLow && !backTo && !noSave) { backTo = anchor || c; savedAt = Date.now(); }
      noSave = false;   // first crossing of 25 km going up: never overwritten while high
      if (backTo) beenHigh = true;
      wasLow = false;
    }
  }
  function saveNow() { var c = poseNow(); if (!backTo && c && c.agl < HIGH) { trackPose(); backTo = anchor || c; savedAt = Date.now(); } }

  function approxM(la1, lo1, la2, lo2) { var x = (lo2 - lo1) * Math.cos((la1 + la2) * 0.5 * rad) * 111320, y = (la2 - la1) * 111320; return Math.sqrt(x * x + y * y); }
  function volts(v) { var o = []; String(v == null ? '' : v).split(/[;,:]/).forEach(function (t) { var x = parseFloat(t); if (x > 0) o.push(x); }); return o; }

  // ---- pack: per level, simplified polylines (lat, lon pairs) with a bbox per line for culling
  function packLines(gj) {
    var out = {};
    [4, 5, 6].forEach(function (L) {
      var tol = LVL[L].tol, minLen = LVL[L].minLen, ll = [], st = [], bb = [];
      ((gj && gj.features) || []).forEach(function (f) {
        var g = f && f.geometry; if (!g) return;
        var parts = g.type === 'LineString' ? [g.coordinates] : g.type === 'MultiLineString' ? g.coordinates : [];
        parts.forEach(function (c) {
          if (!c || c.length < 2) return;
          var len = 0; for (var i = 1; i < c.length; i++) len += approxM(c[i - 1][1], c[i - 1][0], c[i][1], c[i][0]);
          if (len < minLen) return;
          var s0 = ll.length / 2, la = c[0][1], lo = c[0][0], s = la, n = la, w = lo, e = lo, fl = new Float64Array(c.length * 2), keep = new Uint8Array(c.length);
          for (i = 0; i < c.length; i++) { fl[i * 2] = c[i][1]; fl[i * 2 + 1] = c[i][0]; }
          simplify(fl, tol, keep); ll.push(la, lo);
          for (i = 1; i < c.length; i++) {
            var a = c[i][1], b = c[i][0];
            if (keep[i]) { ll.push(a, b); if (a < s) s = a; if (a > n) n = a; if (b < w) w = b; if (b > e) e = b; }
          }
          st.push(s0, ll.length / 2 - s0); bb.push(s, n, w, e);
        });
      });
      out[L] = { ll: new Float32Array(ll), st: new Int32Array(st), bb: new Float32Array(bb), n: st.length / 2, v: ll.length / 2 };
    });
    return out;
  }
  function packNodes(gj) {
    var lat = [], lon = [], cls = [], name = [], volt = [], op = [];
    ((gj && gj.features) || []).forEach(function (f) {
      var g = f && f.geometry; if (!g || g.type !== 'Point') return;
      var pr = f.properties || {}, vs = volts(pr.voltage), mx = vs.length ? Math.max.apply(null, vs) : 0;
      if (mx < 200000) return;   // major nodes only: 275 kV class and above (voltage not mapped: left to the grid module)
      lat.push(g.coordinates[1]); lon.push(g.coordinates[0]); cls.push(mx >= 350000 ? 400 : 275);
      name.push(pr.name || ''); volt.push(pr.voltage || ''); op.push(pr.operator || '');
    });
    return { n: lat.length, lat: lat, lon: lon, cls: cls, name: name, volt: volt, op: op };
  }

  // ---- load: the grid module's own sources (same URLs, memoised fetch)
  function src(k) { var gl = P.layer && P.layer('grid'); return gl && typeof gl.src === 'function' ? gl.src(k) : null; }
  function load() {
    if (state !== 'idle' && state !== 'failed') return;
    if (P.offline || !P.data || !P.data.fetchJSON) { state = 'offline'; return; }
    var jobs = KINDS.map(function (k) {
      var u = src(k); if (!u) return Promise.reject(new Error('no grid source'));
      return P.data.fetchJSON(u, { cache: true, timeout: 30000 }).then(function (gj) { NET[k] = packLines(gj); });
    });
    var su = src('subs');
    if (su) jobs.push(P.data.fetchJSON(su, { cache: true, timeout: 30000 }).then(function (gj) { NODES = packNodes(gj); }));
    state = 'loading';
    Promise.all(jobs.map(function (j) { return j.catch(function (e) { return e; }); })).then(function (r) {
      var bad = r.filter(function (x) { return x instanceof Error; }).length;
      state = bad === r.length ? 'failed' : 'ready';
      P.emit('zoomout:ready', { state: state, kinds: Object.keys(NET), nodes: NODES ? NODES.n : 0 });
    });
  }

  // ---- WIDE-132: 132 and 66 kV from height (thin strokes, takeThin), only when the visitor has switched them on
  var THIN_KINDS = ['132', '66'];                          // take order: 132 before 66, so a spent pool drops 66 first
  // metres; the finest (TF2) holds a line within about a phone pixel of its route at 25 km. The first pack tried is the
  // coarsest still within a pixel at this height (thinPackFor), never finer than the level's own (THIN_FROM)
  var THIN_PACK = [{ tol: 40, min: 300 }, { tol: 150, min: 600 }, { tol: 500, min: 1000 }, { tol: 1000, min: 2000 }, { tol: 2000, min: 3000 }];
  var THIN_FROM = { 4: 0, 5: 2 };                          // finest pack tried at each level; coarser ones if the pool is short
  var THIN_SAID = { 4: 2, 5: 3 };                          // a pack coarser than this is said in words (the packs each level began with before TF2)
  var TH = {};                                             // kind -> { from: source object, packs: [], busy }
  var thinState = {}, thinNoteT = 0;
  function gridApi() { var gl = P.layer && P.layer('grid'); return gl && gl._api ? gl._api : null; }
  function thinOn(k) {
    var gl = P.layer && P.layer('grid'); if (gl && gl.visible === false) return false;
    var api = gridApi(); if (api && api.on) return !!api.on[k];
    kindOn(k); return !!(onV && onV[k] === true);          // off unless switched on (the grid module's default)
  }
  // colour from the modules' own tables (pilot-grid.js K, else pilot-lines3d.js), never a literal here
  function thinCol(k) {
    var api = gridApi(); if (api && typeof api.col === 'function' && api.col(k)) return api.col(k);
    return P.lines3d && typeof P.lines3d.colour === 'function' ? P.lines3d.colour(k) : null;
  }
  // polylines as flat [lat, lon, ...] views: the grid module's packed arrays when it has them (shared, not copied)
  function polylines(src) {
    var out = [];
    if (src && src.ll && src.lines) { src.lines.forEach(function (L) { if (L.n >= 2) out.push(src.ll.subarray(L.s * 2, (L.s + L.n) * 2)); }); return out; }
    ((src && src.features) || []).forEach(function (f) {
      var g = f && f.geometry; if (!g) return;
      (g.type === 'LineString' ? [g.coordinates] : g.type === 'MultiLineString' ? g.coordinates : []).forEach(function (c) {
        if (!c || c.length < 2) return; var a = new Float32Array(c.length * 2);
        for (var i = 0; i < c.length; i++) { a[i * 2] = c[i][1]; a[i * 2 + 1] = c[i][0]; } out.push(a);
      });
    });
    return out;
  }
  // Douglas-Peucker on one line in local metres: keeps the mapped bends, drops vertices within tol of the chord
  function simplify(a, tol, keep) {
    var n = a.length / 2, kx = 111320 * Math.cos(a[0] * rad), ky = 111320, t2 = tol * tol, stack = [0, n - 1];
    keep[0] = 1; keep[n - 1] = 1;
    while (stack.length) {
      var j = stack.pop(), i = stack.pop(), x0 = a[i * 2 + 1] * kx, y0 = a[i * 2] * ky, dx = a[j * 2 + 1] * kx - x0, dy = a[j * 2] * ky - y0, l2 = dx * dx + dy * dy, md = -1, mi = -1;
      for (var m = i + 1; m < j; m++) {
        var px = a[m * 2 + 1] * kx - x0, py = a[m * 2] * ky - y0, t = l2 ? Math.max(0, Math.min(1, (px * dx + py * dy) / l2)) : 0, ex = t * dx - px, ey = t * dy - py, d = ex * ex + ey * ey;
        if (d > md) { md = d; mi = m; }
      }
      if (md > t2) { keep[mi] = 1; stack.push(i, mi, mi, j); }
    }
  }
  // one pack: unique segments [la1, lo1, la2, lo2] with a bbox each, in golden-ratio hash order (the estate's mod
  // method: key x 2654435769 mod 2^32), so drawing the first n of those in view is an even spread over the map
  function packThin(lines, P_) {
    var seg = [], keep;
    lines.forEach(function (a) {
      var n = a.length / 2, len = 0;
      for (var i = 1; i < n; i++) len += approxM(a[i * 2 - 2], a[i * 2 - 1], a[i * 2], a[i * 2 + 1]);
      if (len < P_.min) return;                          // shorter than a few pixels from this height
      keep = new Uint8Array(n); simplify(a, P_.tol, keep);
      var p = 0; for (i = 1; i < n; i++) if (keep[i]) { seg.push(a[p * 2], a[p * 2 + 1], a[i * 2], a[i * 2 + 1]); p = i; }
    });
    var ns = seg.length / 4, ord = new Array(ns);
    for (var k = 0; k < ns; k++) ord[k] = k;
    ord.sort(function (x, y) { return (Math.imul(x + 1, 2654435769) >>> 0) - (Math.imul(y + 1, 2654435769) >>> 0); });
    var out = new Float32Array(ns * 4);
    ord.forEach(function (o, k) { for (var c = 0; c < 4; c++) out[k * 4 + c] = seg[o * 4 + c]; });
    return { s: out, n: ns };
  }
  // source for one kind: the grid module's parsed lines (it loads them when switched on, its row says "loading");
  // without the grid module's test hook, the same memoised fetch (same URL: no second download)
  function thinSource(k) {
    var api = gridApi();
    if (api && api.lines) {
      var Lk = api.lines(k); if (Lk) return Lk;
      var s = api.state && api.state[k];
      if (s && s.state === 'off' && api.load) api.load(k).catch(function () { /* the row says so */ });
      return null;
    }
    var t = TH[k] || (TH[k] = { packs: [] });
    if (!t.gj && !t.asked && P.data && P.data.fetchJSON && src(k) && !P.offline) {
      t.asked = true; P.data.fetchJSON(src(k), { cache: true, timeout: 30000 }).then(function (gj) { t.gj = gj; }, function () { t.asked = false; });
    }
    return t.gj || null;
  }
  // pack off the frame: one pack per idle slice (a few ms each for 132 kV), never more than once per source
  function thinPacks(k) {
    var from = thinSource(k); if (!from) return null;
    var t = TH[k] || (TH[k] = { packs: [] });
    if (t.from !== from) { t.from = from; t.packs = []; t.lines = null; t.busy = false; }
    if (t.packs.length < THIN_PACK.length && !t.busy) {
      t.busy = true;
      var run = function () {
        if (t.from !== from) return;
        if (!t.lines) t.lines = polylines(from);
        t.packs.push(packThin(t.lines, THIN_PACK[t.packs.length]));
        if (t.packs.length === THIN_PACK.length) t.lines = null;   // views or small arrays: let them go
        t.busy = false;
      };
      if (W.requestIdleCallback) W.requestIdleCallback(run, { timeout: 500 }); else setTimeout(run, 0);
    }
    return t.packs;
  }
  function inView(pk, b) {
    var s = pk.s, n = 0;
    for (var i = 0; i < pk.n; i++) {
      var o = i * 4, a1 = s[o], b1 = s[o + 1], a2 = s[o + 2], b2 = s[o + 3];
      if (!((a1 < b.s && a2 < b.s) || (a1 > b.n && a2 > b.n) || (b1 < b.w && b2 < b.w) || (b1 > b.e && b2 > b.e))) n++;
    }
    return n;
  }
  // the row in the Grid panel says what happens to a switched-on voltage at this height (plain words; never "none")
  var THIN_WORDS = {
    thin: 'thin lines from this height',
    thinned: 'thinned from this height to keep the picture smooth: some sections left out',
    none: 'not drawn at this height to keep the picture smooth; the lines are there, go lower to see them',
    wait: 'preparing the view from height…'
  };
  function setThinState(k, st) {
    if (thinState[k] === st) return;
    thinState[k] = st;
    if (P.emit) P.emit('zoomout:thin', { kind: k, state: st || null, text: st ? THIN_WORDS[st] : '' });
    rowNotes();
  }
  // until the grid module renders these notes itself (hunk: api.rowNote), write them into its row
  function rowNotes() {
    var api = gridApi(); if (api && api.rowNote) return;
    KINDS.concat(THIN_KINDS).forEach(function (k) {
      var row = D.querySelector('[data-p-grid-on="' + k + '"]'); if (!row) return;
      var el = row.querySelector('[data-p-wide-note]'), txt = thinState[k] ? THIN_WORDS[thinState[k]] : '';
      if (!txt) { if (el) el.remove(); return; }
      if (!el) { el = D.createElement('small'); el.setAttribute('data-p-wide-note', k); el.className = 'p-wide-note'; row.appendChild(el); }
      if (el.textContent !== txt) el.textContent = txt;
    });
  }
  // ---- K05 (relay 1841): one ratio for every voltage, coarser geometry before any gap, charged to what is on screen
  LVL[6] = { tol: 3000, minLen: 3000 };                   // 400 / 275 kV one step coarser than v.lod 5 (packed with 4, 5)
  var WLV = [4, 5, 6];
  function lineOrder(N) {                                  // whole lines in golden-ratio hash order (a cut is a spread)
    if (N.ord) return N.ord;
    var o = new Array(N.n); for (var i = 0; i < N.n; i++) o[i] = i;
    o.sort(function (x, y) { return (Math.imul(x + 1, 2654435769) >>> 0) - (Math.imul(y + 1, 2654435769) >>> 0); });
    return (N.ord = o);
  }
  function wideWant(N, b) { var n = 0; for (var i = 0; i < N.n; i++) if (inBox(b, N.bb[i * 4], N.bb[i * 4 + 1], N.bb[i * 4 + 2], N.bb[i * 4 + 3])) n += N.st[i * 2 + 1] - 1; return n; }
  // grants for {kind: segments on screen}: PILOT.budget.takeEven (K05 H1, lane A7) when present; until then the same
  // rule here: one allowance (what is left of the pool and the thin reserve), one ratio, at least 1 while any is left
  var evenOut = {};
  function evenShare(id, wants, v, c) {
    var B = P.budget, ks = Object.keys(wants);
    if (!B || !c) return { grants: wants, ratio: 1 };
    if (typeof B.takeEven === 'function') {   // A7 (INTERFACE.md): takeEven(id, wants, out) fills out[kind] and out.ratio
      var r = B.takeEven(id, wants, evenOut[id] || (evenOut[id] = {})), gr = {};
      if (r) { ks.forEach(function (k) { gr[k] = +r[k] || 0; }); return { grants: gr, ratio: r.ratio }; }
    }
    var allow = Math.max(0, c.seg + c.thinSeg - B.frameGiven() - B.frameThin()), tot = 0, g = {};
    ks.forEach(function (k) { tot += wants[k]; });
    var ratio = tot <= allow ? 1 : allow / tot;
    ks.forEach(function (k) {
      var n = wants[k], x = ratio >= 1 ? n : Math.floor(n * ratio);
      if (n > 0 && x < 1 && allow > 0) x = 1;
      var a = B.take(id + '-' + k, x); if (a < x) a += B.takeThin(id + '-' + k, x - a);
      g[k] = a;
    });
    return { grants: g, ratio: ratio };
  }
  // the coarsest thin pack still within about one pixel of the route straight down from this height (metres a pixel
  // at the ground below the camera: height / focal length in pixels)
  function thinPackFor(v) {
    var mpp = v && v.cam && v.f ? Math.max(0, +v.cam.agl) / v.f : 0, i = 0;
    while (i < THIN_PACK.length - 1 && THIN_PACK[i + 1].tol <= mpp) i++;
    return i;
  }
  // the plan for this frame: which geometry each voltage uses and what it is granted
  function planWide(v, b, L, c) {
    var avail = c ? Math.max(0, c.seg + c.thinSeg - P.budget.frameGiven() - P.budget.frameThin()) : Infinity;
    var full = KINDS.filter(function (k) { return NET[k] && NET[k][L] && kindOn(k); }), thin = [];
    THIN_KINDS.forEach(function (k) {
      if (!thinOn(k)) { setThinState(k, null); delete stats.thin[k]; return; }
      var packs = thinPacks(k);
      if (!packs) { setThinState(k, null); return; }        // still loading: the grid row says "loading …"
      if (!packs.length) { setThinState(k, 'wait'); return; }
      thin.push({ k: k, packs: packs });
    });
    var w0 = WLV.indexOf(L), t0 = Math.max(THIN_FROM[L] || 0, thinPackFor(v)), wi = w0, ti = t0, wants;
    for (;;) {   // one step coarser at a time until all fit (or the coarsest): the thin lines first, then 400 / 275 kV
      wants = {};
      full.forEach(function (k) { wants[k] = wideWant(NET[k][WLV[wi]] || NET[k][L], b); });
      thin.forEach(function (j) { wants[j.k] = inView(j.packs[Math.min(ti, j.packs.length - 1)], b); });
      var tot = 0; Object.keys(wants).forEach(function (k) { tot += wants[k]; });
      var moreW = wi < WLV.length - 1 && full.some(function (k) { return NET[k][WLV[wi + 1]]; }), moreT = ti < THIN_PACK.length - 1;
      if (tot <= avail || (!moreW && !moreT)) break;
      if (moreT) ti++; else wi++;
    }
    var sh = evenShare('zoom-wide', wants, v, c);
    stats.plan = { L: L, W: WLV[wi], T: ti, wants: JSON.parse(JSON.stringify(wants)), grants: JSON.parse(JSON.stringify(sh.grants)) };   // for PILOT.zoomout.stats() (TF2: the budget at each height)
    return { L: L, W: WLV[wi], coarserW: wi > w0, T: ti, T0: Math.max(t0, THIN_SAID[L] || 0), full: full, thin: thin, wants: wants, grants: sh.grants, ratio: sh.ratio };
  }
  function drawThin(g, v, b, plan, c) {
    var px = c ? c.thinPx : 1, alpha = c ? c.thinAlpha : 0.5;
    // stroke 66 first, 132 over it, both under 275 / 400 (drawn after this)
    for (var ji = plan.thin.length - 1; ji >= 0; ji--) {
      var j = plan.thin[ji], q = Math.min(plan.T, j.packs.length - 1), pk = j.packs[q], s = pk.s, want = plan.wants[j.k], n = plan.grants[j.k] || 0, col = thinCol(j.k), drawn = 0;
      stats.thin[j.k] = { want: want, given: n, drawn: 0, pack: q };
      setThinState(j.k, want > 0 && n === 0 ? 'none' : n < want || q > plan.T0 ? 'thinned' : 'thin');
      if (!n || !col) continue;
      g.beginPath();
      for (var i = 0; i < pk.n && drawn < n; i++) {
        var o = i * 4, a1 = s[o], b1 = s[o + 1], a2 = s[o + 2], b2 = s[o + 3];
        if ((a1 < b.s && a2 < b.s) || (a1 > b.n && a2 > b.n) || (b1 < b.w && b2 < b.w) || (b1 > b.e && b2 > b.e)) continue;
        drawn++;
        var pa = proj(v, a1, b1), pb = proj(v, a2, b2); if (!pa || !pb) continue;
        g.moveTo(pa.x, pa.y); g.lineTo(pb.x, pb.y);
      }
      stats.thin[j.k].drawn = drawn;
      g.save(); g.globalAlpha = alpha; g.strokeStyle = col; g.lineWidth = px; g.stroke(); g.restore();
    }
  }
  function thinIdle() { KINDS.concat(THIN_KINDS).forEach(function (k) { setThinState(k, null); }); stats.thin = {}; }
  var thinFr = 0;   // below 25 km the grid module draws (its own caps): clear the notes; keep them on a re-rendered row
  if (P.onFrame) P.onFrame(function () {
    if (++thinFr % 20) return;
    if ((stats.lod || 0) < 4) { if (KINDS.concat(THIN_KINDS).some(function (k) { return thinState[k]; })) thinIdle(); } else rowNotes();
  });

  // ---- what the visitor has switched on (pilot-grid.js keeps its voltage toggles in localStorage 'p-grid-on')
  var onT = 0, onV = null;
  function kindOn(k) {
    var gl = P.layer && P.layer('grid'); if (gl && gl.visible === false) return false;
    var now = Date.now();
    if (now - onT > 1000) { onT = now; try { onV = JSON.parse(localStorage.getItem('p-grid-on') || 'null'); } catch (e) { onV = null; } }
    return !onV || onV[k] !== false;
  }
  function subsOn() { var sl = P.layer && P.layer('grid-subs'); return !(sl && sl.visible === false) && kindOn('subs'); }
  function wireLayer() { var a = P.layers ? P.layers() : []; for (var i = 0; i < a.length; i++) if (a[i].coversGrid && a[i].visible !== false) return true; return false; }
  function darkOn() { var dg = P.layer && P.layer('dark-ground'); return !!(dg && dg.visible !== false); }

  // ---- graticule: the dark wireframe ground to the horizon at any height (dark grid on)
  function graticule(g, v) {
    var b = v.wide; if (!b) return;
    var st = v.lod >= 5 ? 1 : 0.25, n = 0;
    var s = Math.floor(Math.max(-80, b.s) / st) * st, nn = Math.ceil(Math.min(80, b.n) / st) * st, w = Math.floor(b.w / st) * st, e = Math.ceil(b.e / st) * st;
    if ((nn - s) / st > 160 || (e - w) / st > 160) return;
    var sub = st / 4;
    g.beginPath();
    for (var la = s; la <= nn + 1e-9; la += st) { var pr = null; for (var lo = w; lo <= e + 1e-9; lo += sub) pr = seg(g, v, la, lo, pr, ++n); }
    for (lo = w; lo <= e + 1e-9; lo += st) { pr = null; for (la = s; la <= nn + 1e-9; la += sub) pr = seg(g, v, la, lo, pr, ++n); }
    g.strokeStyle = 'rgba(156,219,255,0.16)'; g.lineWidth = 1; g.stroke();
  }
  function proj(v, la, lo) { var q = P.fromLatLon(la, lo); return v.projectXYZ(q[0], q[1], 0); }
  function seg(g, v, la, lo, prev) {
    var p = proj(v, la, lo);
    if (p && prev) g.lineTo(p.x, p.y); else if (p) g.moveTo(p.x, p.y);
    return p;
  }
  function inBox(b, s, n, w, e) { return !(n < b.s || s > b.n || e < b.w || w > b.e); }

  // ---- the wide layer
  var stats = { segs: 0, nodes: 0, labels: 0, lod: 0, ms: 0, thin: {} };
  var layer = {
    id: 'zoom-wide', title: 'Whole network: 400/275 kV lines and major substations (OSM via GridAtlas)', order: 29, visible: true, wide: true,
    _drawn: [],
    draw: function (g, v, now) {
      this._drawn = []; stats.segs = 0; stats.nodes = 0; stats.labels = 0; stats.lod = v.lod || 0;
      if ((v.lod || 0) < 4) { ringAt = null; return; }
      var t0 = performance.now();
      load();
      // dark grid on: dark ground plus a graticule, unless a wire-ground layer (pilot-horizon.js, coversGrid) draws it
      if (darkOn() && !wireLayer()) { g.fillStyle = '#020507'; g.fillRect(0, 0, v.w, v.h); graticule(g, v); }
      var b = v.wide || GB, L = v.lod >= 5 ? 5 : 4, far = v.lod >= 5 ? 0.8 : 1;
      g.lineCap = 'round'; g.lineJoin = 'round';
      // phone budget (K05): every switched-on voltage on screen shares one ratio; geometry goes coarser before any gap
      var cb = P.budget && P.budget.caps ? P.budget.caps(v) : null, plan = planWide(v, b, L, cb);
      drawThin(g, v, b, plan, cb);
      for (var ki = KINDS.length - 1; ki >= 0; ki--) {   // 275 first, 400 on top
        var k = KINDS[ki], N = NET[k] && (NET[k][plan.W] || NET[k][L]); if (!N || plan.full.indexOf(k) < 0) continue;
        var gW = plan.grants[k] == null ? Infinity : plan.grants[k], cut = gW < plan.wants[k], ord = cut ? lineOrder(N) : null, used = 0;
        setThinState(k, cut ? (gW ? 'thinned' : 'none') : null);
        g.beginPath();
        for (var ii = 0; ii < N.n && used < gW; ii++) {
          var i = cut ? ord[ii] : ii, o = i * 4; if (!inBox(b, N.bb[o], N.bb[o + 1], N.bb[o + 2], N.bb[o + 3])) continue;
          var s0 = N.st[i * 2], c = N.st[i * 2 + 1], prev = null;
          used += c - 1;
          for (var j = 0; j < c; j++) {
            var p = proj(v, N.ll[(s0 + j) * 2], N.ll[(s0 + j) * 2 + 1]);
            if (p) { if (prev) { g.lineTo(p.x, p.y); stats.segs++; } else g.moveTo(p.x, p.y); }
            prev = p;
          }
        }
        var wd = (k === '400' ? 1.7 : 1.4) * far;
        g.strokeStyle = GLOW[k]; g.lineWidth = wd + 3.5; g.stroke();
        g.strokeStyle = COL[k]; g.lineWidth = wd; g.stroke();
      }
      if (NODES && subsOn()) {
        var S = NODES, dr = this._drawn, lab = [];
        for (var m = 0; m < S.n; m++) {
          if (S.lat[m] < b.s || S.lat[m] > b.n || S.lon[m] < b.w || S.lon[m] > b.e) continue;
          var q = proj(v, S.lat[m], S.lon[m]); if (!q || q.x < -8 || q.y < -8 || q.x > v.w + 8 || q.y > v.h + 8) continue;
          dr.push({ i: m, x: q.x, y: q.y, d: q.d });
          if (L === 4 && S.cls[m] >= 400 && S.name[m]) lab.push(dr[dr.length - 1]);
        }
        stats.nodes = dr.length;
        g.beginPath();
        dr.forEach(function (o) { var r = (S.cls[o.i] >= 400 ? 2.6 : 2) * far; g.rect(o.x - r, o.y - r, r * 2, r * 2); });
        g.fillStyle = '#f2f2f2'; g.fill(); g.lineWidth = 1; g.strokeStyle = 'rgba(0,0,0,0.75)'; g.stroke();
        if (P.label && lab.length) {   // the core placer declutters, avoids the chrome and caps phones
          lab.sort(function (a, c) { return a.d - c.d; });
          for (var z = 0, zc = Math.min(60, cb ? P.budget.caps(v).nodes : 60); z < lab.length && z < zc; z++) if (P.label(S.name[lab[z].i], lab[z].x, lab[z].y, { pri: 30, d: lab[z].d, r: 4, group: 'zoom-wide', key: 'zw:' + lab[z].i })) stats.labels++;
        }
      }
      drawRing(g, v, now);
      stats.ms = stats.ms * 0.9 + (performance.now() - t0) * 0.1;
    },
    pick: function (sx, sy, v) {
      if (!v || (v.lod || 0) < 4 || !NODES) return null;
      var best = null, bd = 22 * 22;
      this._drawn.forEach(function (o) { var dx = o.x - sx, dy = o.y - sy, d = dx * dx + dy * dy; if (d < bd) { bd = d; best = o; } });
      if (!best) return null;
      var S = NODES, i = best.i, kv = volts(S.volt[i]).sort(function (a, c) { return c - a; }).map(function (x) { return x / 1000; });
      return { title: S.name[i] || 'Substation (unnamed in OSM)', lat: S.lat[i], lon: S.lon[i], id: 'zoom-wide-' + i, cap: 'SUBSTATION ' + S.cls[i] + ' kV CLASS',
        html: '<div class="p-zoom-card"><p><b>' + esc(kv.length ? kv.join(' / ') + ' kV' : 'voltage not mapped') + '</b> · ' + esc(S.op[i] || 'operator not mapped') + '</p>' +
          '<p class="p-zoom-dim">Source: GridAtlas atlas-v9 grid_substations.geojson · Data © OpenStreetMap contributors (ODbL). Illustrative public-data model; not live.</p></div>' };
    }
  };
  P.addLayer(layer);

  // ---- whole network: frame GB, north up, pitched down
  var PITCH = 1.3;   // radians below the horizon at the top: almost straight down, still a little 3D
  function fitAlt() {
    var w = W.innerWidth || 390, h = W.innerHeight || 844, Fb = Math.max(w, h) * 0.62;
    var ns = (GB.n - GB.s) * 111320, mid = (GB.n + GB.s) / 2, ew = (GB.e - GB.w) * 111320 * Math.cos(mid * rad);
    var alt = 600000, maxA = P.maxAlt || 1000000;
    for (var it = 0; it < 3; it++) {   // the core widens the view near the top (hiK): iterate on it
      var hk = 1 - 0.28 * Math.max(0, Math.min(1, (alt - 100000) / 600000)), F = Fb * hk;
      alt = Math.max(ns / (2 * (h / 2) / F), ew / (2 * (w / 2) / F)) * 1.12;
      alt = Math.max(150000, Math.min(maxA, alt));
    }
    return alt;
  }
  function overview(o) {
    o = o || {};
    var c = P.camLL && P.camLL();
    if (o.save === false) { noSave = true; backTo = null; } else saveNow();
    load();
    var alt = fitAlt(), lat = (GB.n + GB.s) / 2 - 0.8, lon = (GB.e + GB.w) / 2;
    var dist = alt / Math.tan(PITCH);   // stand south of the centre so the view axis meets it (aimed a little south:
    // the tilt draws the near, southern end larger, and the bottom row of buttons covers the lowest strip)
    var ratio = Math.max(1, alt / Math.max(15, c ? c.agl : 300));
    P.note('Whole GB transmission network: 400 kV and 275 kV lines and major substations, OpenStreetMap via GridAtlas. Illustrative public-data model; not live.', 6000);
    sync(true);
    return P.flyTo(lat, lon, { alt: alt, dist: dist, hdg: 0, pitch: -PITCH, fast: false, beacon: false, label: 'Whole GB transmission network',
      source: 'overview', duration: o.duration || Math.min(7, 2.6 + 0.5 * Math.log(ratio)), instant: o.instant }).then(function (r) { sync(true); return r; });
  }
  overview.back = function (o) {
    o = o || {};
    if (!backTo) return Promise.resolve(null);
    var b = backTo, c = P.camLL && P.camLL(), ratio = Math.max(1, (c ? c.agl : 1) / Math.max(15, b.agl));
    P.emit('zoomout:back', { lat: b.lat, lon: b.lon, agl: b.agl, hdg: b.hdg });
    return P.flyTo(b.lat, b.lon, { alt: b.agl, dist: 0, hdg: b.hdg, pitch: b.pitch, fast: false, beacon: false, label: 'Back down',
      source: 'overview-back', duration: o.duration || Math.min(7, 2.6 + 0.5 * Math.log(ratio)), instant: o.instant }).then(function (r) { sync(true); return r; });
  };
  // no saved pose (#view=network link): fly down to the ground under the view centre, or WP19's star pose when it exists
  overview.down = function (o) {
    o = o || {};
    if (backTo) return overview.back(o);
    if (typeof overview.starPose === 'function') { try { var sp = overview.starPose(); if (sp && isFinite(sp.lat)) return P.flyTo(sp.lat, sp.lon, sp); } catch (e) {} }
    var c = P.camLL && P.camLL(); if (!c) return Promise.resolve(null);
    var reach = Math.min(c.agl * 3, c.agl / Math.tan(Math.max(0.2, -c.pitch))), q = P.fromLatLon(c.lat, c.lon), h = c.hdg * rad;
    var ll = P.toLatLon(q[0] + Math.sin(h) * reach, q[1] + Math.cos(h) * reach);
    return P.flyTo(ll[0], ll[1], { alt: 1500, dist: 2500, hdg: c.hdg, fast: false, beacon: false, label: 'Fly down', source: 'overview-back',
      duration: o.duration || 5, instant: o.instant }).then(function (r) { sync(true); return r; });
  };
  overview.saved = function () { return backTo ? { lat: backTo.lat, lon: backTo.lon, agl: backTo.agl, hdg: backTo.hdg, pitch: backTo.pitch } : null; };
  overview.ring = function () { return ringAt && backTo && high() ? { x: ringAt.x, y: ringAt.y, r: ringAt.r } : null; };   // tests
  overview.fitAlt = fitAlt;
  overview.box = GB;
  P.overview = overview;
  P.zoomout = { stats: function () { return JSON.parse(JSON.stringify(stats)); }, state: function () { return state; }, load: load,
                levels: function () { var o = {}; Object.keys(NET).forEach(function (k) { o[k] = { 4: NET[k][4].v, 5: NET[k][5].v }; }); return o; } };

  function high() { var c = P.camLL && P.camLL(); return !!(c && c.agl > HIGH); }
  function toggle() { if (high() && backTo) overview.back(); else overview(); }

  // ---- "You were here" ring on the ground at the saved pose (drawn by the wide layer, so only above 25 km)
  var ringAt = null;   // last drawn screen position {x, y, r}
  function drawRing(g, v, now) {
    ringAt = null;
    if (!backTo) return;
    var p = proj(v, backTo.lat, backTo.lon); if (!p || p.x < -40 || p.y < -40 || p.x > v.w + 40 || p.y > v.h + 40) return;
    var pulse = v.reduced ? 0 : (Math.sin((now || 0) / 500) + 1) * 0.5, r = 11 + pulse * 3;
    g.beginPath(); g.arc(p.x, p.y, r, 0, Math.PI * 2);
    g.lineWidth = 4; g.strokeStyle = 'rgba(0,0,0,0.7)'; g.stroke();
    g.lineWidth = 2; g.strokeStyle = '#00ffff'; g.stroke();
    g.beginPath(); g.arc(p.x, p.y, 2.5, 0, Math.PI * 2); g.fillStyle = '#00ffff'; g.fill();
    ringAt = { x: p.x, y: p.y, r: Math.max(22, r + 8) };
    if (P.label) P.label('You were here', p.x, p.y, { pri: 200, r: r + 2, color: '#00ffff', group: 'zoom-back', key: 'zoom-back', at: 'above' });
  }
  function ringHit(sx, sy) { return !!(ringAt && backTo && high() && Math.hypot(sx - ringAt.x, sy - ringAt.y) <= ringAt.r); }
  // a tap on the ring goes back down; it is taken before the core's pick (no card, no tap chip)
  (function () {
    var cv = D.getElementById('pv'); if (!cv) return;
    var dn = null;
    D.addEventListener('pointerdown', function (e) { dn = e.target === cv ? { x: e.clientX, y: e.clientY, t: Date.now(), id: e.pointerId } : null; }, true);
    D.addEventListener('pointerup', function (e) {
      var d = dn; dn = null;
      if (!d || e.target !== cv || e.pointerId !== d.id || Date.now() - d.t > 600 || Math.hypot(e.clientX - d.x, e.clientY - d.y) > 8) return;
      var r = cv.getBoundingClientRect();
      if (ringHit(e.clientX - r.left, e.clientY - r.top)) { e.stopPropagation(); overview.back(); }
    }, true);
  })();

  // ---- chip "Back down" / "Fly down": in the DOM only while above 25 km, bottom band above the command row
  var chip = null;
  function chipSync() {
    var up = high();
    if (!up) { if (chip && chip.parentNode) chip.parentNode.removeChild(chip); return; }
    if (!chip) {
      chip = D.createElement('button'); chip.type = 'button'; chip.id = 'p-zoom-back'; chip.className = 'pbtn p-zoom-back';
      chip.addEventListener('click', function (e) { e.stopPropagation(); overview.down(); });
    }
    var t = backTo ? 'Back down' : 'Fly down';
    if (chip.textContent !== t) {
      chip.textContent = t;
      chip.setAttribute('aria-label', backTo ? 'Back down: return to where you were' : 'Fly down to the ground under the view');
    }
    if (!chip.parentNode) D.body.appendChild(chip);
  }

  // ---- VIEW > Whole network (one row; it reads "Back down" while high). No new floating chrome.
  var row = null, rowT = null, rowS = null, lastHigh = null;
  function mount() {
    if (row && D.body.contains(row)) return;
    var home = D.querySelector('.p-sheet-home'); if (!home) return;
    var sec = D.createElement('section'); sec.className = 'p-sheet-grp p-zoom-grp'; sec.setAttribute('data-p-sheet-cat', 'view');
    sec.setAttribute('aria-labelledby', 'p-zoom-h');
    sec.innerHTML = '<h3 class="p-sheet-h" id="p-zoom-h">Whole network</h3>' +
      '<button type="button" class="p-sheet-row" id="p-zoom-btn" data-p-zoom><span class="p-sheet-row-t"><span data-p-zoom-t>Whole network</span>' +
      '<small data-p-zoom-s>Fly up to see the GB 400 kV and 275 kV network (Z). Pinch or Ctrl+scroll to change height.</small></span><i aria-hidden="true">↑</i></button>';
    var base = home.querySelector('[data-p-sheet-cat="view"]');
    if (base && base.nextSibling) home.insertBefore(sec, base.nextSibling); else home.appendChild(sec);
    if (home.getAttribute('data-cat') && home.getAttribute('data-cat') !== 'view') sec.style.display = 'none';
    row = sec.querySelector('[data-p-zoom]'); rowT = sec.querySelector('[data-p-zoom-t]'); rowS = sec.querySelector('[data-p-zoom-s]');
    row.addEventListener('click', function () { toggle(); if (P.sheet && P.sheet.close && W.innerWidth < 900) P.sheet.close(); });
    lastHigh = null; sync(true);
  }
  function sync(force) {
    if (!row) return;
    var h = high() && !!backTo;
    chipSync();
    if (!force && h === lastHigh) return;
    lastHigh = h;
    rowT.textContent = h ? 'Back down' : 'Whole network';
    rowS.textContent = h ? 'Return to where you were' : 'Fly up to see the GB 400 kV and 275 kV network (Z). Pinch or Ctrl+scroll to change height.';
    row.querySelector('i').textContent = h ? '↓' : '↑';
  }
  mount();
  if (P.ready) P.ready(function () { setTimeout(mount, 0); });
  W.addEventListener('load', function () { setTimeout(mount, 0); });
  var fr = 0;
  if (P.onFrame) P.onFrame(function () {
    trackPose();
    if (++fr % 20 === 0) { if (!row) mount(); sync(false); }
    if (!!(chip && chip.parentNode) !== high()) chipSync();   // the chip comes and goes with the 25 km line, frame-exact
  });
  // a climb asked for by zoom keeps the pose where it began, even before the frame loop sees the crossing
  if (P.on) P.on('zoom', function (d) { if (d && d.target >= HIGH) saveNow(); });

  // ---- keys: Z whole network / back down; - and = step the height
  if (P.key) {
    try {
      P.key('z', 'whole network / back down', toggle, { owner: 'zoomout', el: '#p-zoom-btn' });
      P.key(['-', '_'], 'zoom out (higher)', function () { if (P.zoomBy) P.zoomBy(2); }, { caps: '-', owner: 'zoomout' });
      P.key(['=', '+'], 'zoom in (lower)', function () { if (P.zoomBy) P.zoomBy(0.5); }, { caps: '=', owner: 'zoomout' });
    } catch (e) { try { console.warn('PILOT zoomout keys: ' + e.message); } catch (x) {} }
  }

  // ---- share link: #view=network opens on the whole network
  if (/[#&?]view=network\b/.test(location.hash + location.search + ' ' + (P.startURL || '')) && P.ready) P.ready(function () { setTimeout(function () { overview({ instant: true, save: false }); }, 50); });
})();
