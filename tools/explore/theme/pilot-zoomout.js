/* Pilot module "zoomout" (Grid Highway lane ZOOMOUT, APOGEE-71): see the whole GB transmission network from up to
   ~1000 km, with level of detail.

   The core (pilot.js, ZOOMOUT edits) lets the camera climb to PILOT.maxAlt, eases height on a log scale (PILOT.zoomBy:
   pinch, Ctrl+wheel, the - and = keys), tips the camera toward the ground high up and, from v.lod 4 (25 km above
   ground) draws only layers marked wide. This module is that wide layer:
     v.lod 4 (25-150 km): 400 and 275 kV lines simplified to ~1.5 km vertex spacing, substations of the 275 kV class
                          and above, labels for named 400 kV substations through the core label placer;
     v.lod 5 (150 km+):   400 and 275 kV lines at ~6 km spacing, short spans dropped, 400/275 kV nodes as small dots.
   WIDE-132 (B11, owner addendum 21): a voltage the visitor has switched on is drawn at every height. From 25 km up,
   132 and 66 kV (when switched on) are one thin stroke each in the grid module's own colour, under 275 and 400 kV,
   simplified along their mapped route (Douglas-Peucker, 0.5 / 1 / 2 km; never a grid staircase), from the lines the
   grid module has already parsed (no second download, no second parse). Segments come from PILOT.budget: 400 and
   275 kV are counted first with take() and never cut; 132 then 66 kV ask takeThin(), so a spent pool thins 66 kV
   first, then 132 kV, evenly over the map (segments sit in a golden-ratio hash order, so any cut is a spread, not a
   hole). When a switched-on voltage is thinned or cannot be drawn at all, its row in the Grid panel says so.
   Lower down the grid module draws (with its own caps by height), and UKPN secondaries only close to the ground. With the dark grid on, the ground stays a dark wireframe
   graticule to the horizon at every height.

   PILOT.overview()  flies up to frame the whole GB network (north up, pitched down) and resolves on arrival;
   PILOT.overview.back() returns to where the visitor was. VIEW > Whole network and the Z key toggle the two.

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
  var LVL = { 4: { step: 1500, minLen: 300 }, 5: { step: 6000, minLen: 1500 } };
  var GB = { s: 49.9, n: 59.0, w: -7.6, e: 1.8 };   // mainland GB, Orkney and the islands the 400/275 kV network reaches
  var HIGH = 100000;                                // above this the VIEW button offers "Back down"
  var rad = Math.PI / 180, R_E = 6378137;
  var esc = P.esc || function (s) { return String(s == null ? '' : s); };
  var NET = {}, NODES = null, state = 'idle', backTo = null;

  function approxM(la1, lo1, la2, lo2) { var x = (lo2 - lo1) * Math.cos((la1 + la2) * 0.5 * rad) * 111320, y = (la2 - la1) * 111320; return Math.sqrt(x * x + y * y); }
  function volts(v) { var o = []; String(v == null ? '' : v).split(/[;,:]/).forEach(function (t) { var x = parseFloat(t); if (x > 0) o.push(x); }); return o; }

  // ---- pack: per level, simplified polylines (lat, lon pairs) with a bbox per line for culling
  function packLines(gj) {
    var out = {};
    [4, 5].forEach(function (L) {
      var step = LVL[L].step, minLen = LVL[L].minLen, ll = [], st = [], bb = [];
      ((gj && gj.features) || []).forEach(function (f) {
        var g = f && f.geometry; if (!g) return;
        var parts = g.type === 'LineString' ? [g.coordinates] : g.type === 'MultiLineString' ? g.coordinates : [];
        parts.forEach(function (c) {
          if (!c || c.length < 2) return;
          var len = 0; for (var i = 1; i < c.length; i++) len += approxM(c[i - 1][1], c[i - 1][0], c[i][1], c[i][0]);
          if (len < minLen) return;
          var s0 = ll.length / 2, la = c[0][1], lo = c[0][0], s = la, n = la, w = lo, e = lo; ll.push(la, lo);
          for (i = 1; i < c.length; i++) {
            var a = c[i][1], b = c[i][0];
            if (i === c.length - 1 || approxM(la, lo, a, b) >= step) { ll.push(a, b); la = a; lo = b; if (a < s) s = a; if (a > n) n = a; if (b < w) w = b; if (b > e) e = b; }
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
  var THIN_PACK = [{ tol: 500, min: 1000 }, { tol: 1000, min: 2000 }, { tol: 2000, min: 3000 }];   // metres
  var THIN_FROM = { 4: 0, 5: 1 };                          // finest pack tried at each level; coarser ones if the pool is short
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
    THIN_KINDS.forEach(function (k) {
      var row = D.querySelector('[data-p-grid-on="' + k + '"]'); if (!row) return;
      var el = row.querySelector('[data-p-wide-note]'), txt = thinState[k] ? THIN_WORDS[thinState[k]] : '';
      if (!txt) { if (el) el.remove(); return; }
      if (!el) { el = D.createElement('small'); el.setAttribute('data-p-wide-note', k); el.className = 'p-wide-note'; row.appendChild(el); }
      if (el.textContent !== txt) el.textContent = txt;
    });
  }
  function drawThin(g, v, b, L, c) {
    var avail = c ? Math.max(0, c.seg + c.thinSeg - P.budget.frameGiven() - P.budget.frameThin()) : Infinity;
    var job = [];
    THIN_KINDS.forEach(function (k) {
      if (!thinOn(k)) { setThinState(k, null); delete stats.thin[k]; return; }
      var packs = thinPacks(k);
      if (!packs) { setThinState(k, null); return; }        // still loading: the grid row says "loading …"
      if (!packs.length) { setThinState(k, 'wait'); return; }
      job.push({ k: k, packs: packs });
    });
    if (!job.length) return;
    // the finest pack that fits what is left of the pool, coarser ones before cutting
    var p0 = THIN_FROM[L] || 0, p = p0, want;
    for (;;) {
      want = job.map(function (j) { var q = Math.min(p, j.packs.length - 1); return { q: q, n: inView(j.packs[q], b) }; });
      var tot = want.reduce(function (a, w) { return a + w.n; }, 0);
      if (tot <= avail || p >= THIN_PACK.length - 1) break;
      p++;
    }
    var px = c ? c.thinPx : 1, alpha = c ? c.thinAlpha : 0.5;
    // pool: 132 first then 66; stroke: 66 first, 132 over it, both under 275 / 400 (drawn after this)
    var grant = job.map(function (j, i) { return P.budget ? P.budget.takeThin('zoom-thin-' + j.k, want[i].n) : want[i].n; });
    for (var ji = job.length - 1; ji >= 0; ji--) {
      var j = job[ji], pk = j.packs[want[ji].q], s = pk.s, n = grant[ji], col = thinCol(j.k), drawn = 0;
      stats.thin[j.k] = { want: want[ji].n, given: n, drawn: 0, pack: want[ji].q };
      setThinState(j.k, want[ji].n > 0 && n === 0 ? 'none' : n < want[ji].n || want[ji].q > p0 ? 'thinned' : 'thin');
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
  function thinIdle() { THIN_KINDS.forEach(function (k) { setThinState(k, null); }); stats.thin = {}; }
  var thinFr = 0;   // below 25 km the grid module draws (its own caps): clear the notes; keep them on a re-rendered row
  if (P.onFrame) P.onFrame(function () {
    if (++thinFr % 20) return;
    if ((stats.lod || 0) < 4) { if (THIN_KINDS.some(function (k) { return thinState[k]; })) thinIdle(); } else rowNotes();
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
    draw: function (g, v) {
      this._drawn = []; stats.segs = 0; stats.nodes = 0; stats.labels = 0; stats.lod = v.lod || 0;
      if ((v.lod || 0) < 4) return;
      var t0 = performance.now();
      load();
      // dark grid on: dark ground plus a graticule, unless a wire-ground layer (pilot-horizon.js, coversGrid) draws it
      if (darkOn() && !wireLayer()) { g.fillStyle = '#020507'; g.fillRect(0, 0, v.w, v.h); graticule(g, v); }
      var b = v.wide || GB, L = v.lod >= 5 ? 5 : 4, far = v.lod >= 5 ? 0.8 : 1;
      g.lineCap = 'round'; g.lineJoin = 'round';
      // phone budget: 400 and 275 kV counted from the shared pool first (never cut), then thin 132 and 66 kV
      var cb = P.budget && P.budget.caps ? P.budget.caps(v) : null, wantW = 0;
      for (var wk = 0; wk < KINDS.length; wk++) {
        var NW = NET[KINDS[wk]] && NET[KINDS[wk]][L]; if (!NW || !kindOn(KINDS[wk])) continue;
        for (var wi = 0; wi < NW.n; wi++) if (inBox(b, NW.bb[wi * 4], NW.bb[wi * 4 + 1], NW.bb[wi * 4 + 2], NW.bb[wi * 4 + 3])) wantW += NW.st[wi * 2 + 1] - 1;
      }
      if (cb) P.budget.take('zoom-wide', wantW);
      drawThin(g, v, b, L, cb);
      for (var ki = KINDS.length - 1; ki >= 0; ki--) {   // 275 first, 400 on top
        var k = KINDS[ki], N = NET[k] && NET[k][L]; if (!N || !kindOn(k)) continue;
        g.beginPath();
        for (var i = 0; i < N.n; i++) {
          var o = i * 4; if (!inBox(b, N.bb[o], N.bb[o + 1], N.bb[o + 2], N.bb[o + 3])) continue;
          var s0 = N.st[i * 2], c = N.st[i * 2 + 1], prev = null;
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
    if (c && c.agl < HIGH) backTo = { lat: c.lat, lon: c.lon, agl: c.agl, hdg: c.hdg, pitch: c.pitch };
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
    return P.flyTo(b.lat, b.lon, { alt: b.agl, dist: 0, hdg: b.hdg, pitch: b.pitch, fast: false, beacon: false, label: 'Back down',
      source: 'overview-back', duration: o.duration || Math.min(7, 2.6 + 0.5 * Math.log(ratio)), instant: o.instant }).then(function (r) { sync(true); return r; });
  };
  overview.fitAlt = fitAlt;
  overview.box = GB;
  P.overview = overview;
  P.zoomout = { stats: function () { return JSON.parse(JSON.stringify(stats)); }, state: function () { return state; }, load: load,
                levels: function () { var o = {}; Object.keys(NET).forEach(function (k) { o[k] = { 4: NET[k][4].v, 5: NET[k][5].v }; }); return o; } };

  function high() { var c = P.camLL && P.camLL(); return !!(c && c.agl > HIGH); }
  function toggle() { if (high() && backTo) overview.back(); else overview(); }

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
    if (!force && h === lastHigh) return;
    lastHigh = h;
    rowT.textContent = h ? 'Back down' : 'Whole network';
    rowS.textContent = h ? 'Return to where you were (Z)' : 'Fly up to see the GB 400 kV and 275 kV network (Z). Pinch or Ctrl+scroll to change height.';
    row.querySelector('i').textContent = h ? '↓' : '↑';
  }
  mount();
  if (P.ready) P.ready(function () { setTimeout(mount, 0); });
  W.addEventListener('load', function () { setTimeout(mount, 0); });
  var fr = 0;
  if (P.onFrame) P.onFrame(function () { if (++fr % 20 === 0) { if (!row) mount(); sync(false); } });

  // ---- keys: Z whole network / back down; - and = step the height
  if (P.key) {
    try {
      P.key('z', 'whole network / back down', toggle, { owner: 'zoomout', el: '#p-zoom-btn' });
      P.key(['-', '_'], 'zoom out (higher)', function () { if (P.zoomBy) P.zoomBy(2); }, { caps: '-', owner: 'zoomout' });
      P.key(['=', '+'], 'zoom in (lower)', function () { if (P.zoomBy) P.zoomBy(0.5); }, { caps: '=', owner: 'zoomout' });
    } catch (e) { try { console.warn('PILOT zoomout keys: ' + e.message); } catch (x) {} }
  }

  // ---- share link: #view=network opens on the whole network
  if (/[#&?]view=network\b/.test(location.hash + location.search) && P.ready) P.ready(function () { setTimeout(function () { overview({ instant: true }); }, 50); });
})();
