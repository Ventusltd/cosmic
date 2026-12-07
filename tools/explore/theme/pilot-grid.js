/* Pilot module W05 "grid" (CONDUCTOR-466): 400, 275, 132 and 66 kV lines and the 5,800 substations at 33 kV and
   above, drawn as layers, tappable, with a find / jump list and a nearest list.

   Data is real and streamed, never copied into cosmic (photon rule). Source: the GridAtlas atlas-v9 release,
   OpenStreetMap (ODbL) as GridAtlas publishes it, under PILOT.data.GA + REL:
     grid_400kv.geojson  4,106 lines   grid_275kv.geojson 2,935 lines   grid_132kv.geojson 6,227 lines
     grid_66kv.geojson   1,171 lines   grid_substations.geojson 5,800 points (name, operator, voltage)
   Each file is fetched only when its layer is switched on, after the page has painted.
   Lines are drawn along their mapped vertices; nothing here invents a location. With pilot-lines3d.js (LINES3D) on,
   each line is one clean route per voltage colour with depth-scaled width; overhead or underground is not drawn as a
   claim (owner addendum 5): tower markers only where a section has its own overhead tag, the rest is card data.
   Built against /tmp/vk/pilot200/CONTRACT.md v1 (window.PILOT). No globals besides window.PILOT. */
(function () {
  'use strict';
  if (!window.PILOT) return;
  var P = window.PILOT, D = document, W = window;
  P.module('grid', { version: '1', owner: 'W05' });

  var REL = 'atlas/releases/202608300453-atlas-v9/data/';
  var CREDIT = 'Grid lines and substations: Data © OpenStreetMap contributors (ODbL), via GridAtlas atlas-v9';
  var OSM_LINK = '<a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap contributors</a>';
  // colours: 400/275/132 as pilot.js KV (from the owner's pylons-real.js); 66 kV and substations added here
  var K = {
    '400': { file: 'grid_400kv.geojson', col: '#0054ff', n: 4106, mb: 1.47, title: '400 kV lines', line: true },
    '275': { file: 'grid_275kv.geojson', col: '#ff0000', n: 2935, mb: 1.02, title: '275 kV lines', line: true },
    '132': { file: 'grid_132kv.geojson', col: '#00cc00', n: 6227, mb: 2.84, title: '132 kV lines', line: true },
    '66': { file: 'grid_66kv.geojson', col: '#b200ff', n: 1171, mb: 0.60, title: '66 kV lines', line: true },
    subs: { file: 'grid_substations.geojson', col: '#f2f2f2', n: 5800, mb: 1.19, title: 'Substations 33 kV+', line: false }
  };
  var ORDER = ['400', '275', '132', '66', 'subs'];
  var CLS = [400, 275, 132, 66, 33];
  var CLS_COL = { 400: '#0054ff', 275: '#ff0000', 132: '#00cc00', 66: '#b200ff', 33: '#d9d9d9' };
  var UNK_COL = '#6f7782';  // LINES3D (lead decision 7): voltage not mapped draws neutral grey, never the 33 kV class
  var CELL = 10;            // index cells of 0.1 degree
  // the copy drawn from 2,500 m up (TF2, VR-1 placement): the mapped vertices that keep the line within COARSE_TOL_M
  // of its mapped route (Douglas-Peucker), with no chord longer than COARSE_MAX_M. It had been every vertex 450 m on
  // from the last kept one, which cut bends: drawn up to 135 m (28 px at 2,500 m) beside the route the imagery shows.
  var COARSE_TOL_M = 15, COARSE_MAX_M = 1500;
  var SEG_CAP = [14000, 10000, 7000, 5000];   // segments per frame by v.lod
  var esc = P.esc || function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return '&#' + c.charCodeAt(0) + ';'; }); };
  var rad = Math.PI / 180;

  // ---- S02 sources: GridAtlas release, ?ga= override only for same origin or localhost (offline tests)
  function base() {
    var m = /[?&]ga=([^&#]+)/.exec(location.search);
    if (m) {
      try {
        var u = new URL(decodeURIComponent(m[1]), location.href);
        if (/^https?:$/.test(u.protocol) && (u.origin === location.origin || /^(localhost|127\.0\.0\.1)$/.test(u.hostname)))
          return u.href.replace(/\/?$/, '/');
      } catch (e) { /* ignore a bad override */ }
    }
    return ((P.data && P.data.GA) || 'https://gridatlas.globalgrid2050.com/') + REL;
  }
  function src(kind) { return K[kind] ? base() + K[kind].file : null; }

  // ---- state
  var st = {}; ORDER.forEach(function (k) { st[k] = { state: 'off', count: 0, p: null, err: '' }; });
  var on = { '400': true, '275': true, '132': false, '66': false, subs: true };
  try { var sv = JSON.parse(localStorage.getItem('p-grid-on') || 'null'); if (sv) ORDER.forEach(function (k) { if (k in sv) on[k] = !!sv[k]; }); } catch (e) { /* private mode */ }
  function save() { try { localStorage.setItem('p-grid-on', JSON.stringify(on)); } catch (e) { /* ignore */ } }

  // packed data
  var LN = {};     // kind -> { lines: [{name, op, v, s, n}], ll: Float32Array [lat,lon,...], fine: index, coarse: {ll, seg, idx} }
  var SB = null;   // { n, lat, lon, cls, name, op, volt, named, idx }

  function ckey(la, lo) { return Math.floor(la * CELL) * 100000 + Math.floor(lo * CELL) + 50000; }
  function addCell(idx, key, i) { var a = idx.get(key); if (a) a.push(i); else idx.set(key, [i]); }
  function cellsOf(b, fn) {
    var s = Math.floor(b.s * CELL), n = Math.floor(b.n * CELL), w = Math.floor(b.w * CELL), e = Math.floor(b.e * CELL);
    for (var a = s; a <= n; a++) for (var o = w; o <= e; o++) fn(a * 100000 + o + 50000);
  }
  function voltages(v) {
    var out = [];
    String(v == null ? '' : v).split(/[;,:]/).forEach(function (t) { var x = parseFloat(t); if (x > 0) out.push(x); });
    return out;
  }
  function clsOf(mx) { return mx >= 350000 ? 400 : mx >= 200000 ? 275 : mx >= 100000 ? 132 : mx >= 50000 ? 66 : 33; }
  function kvText(v) {
    var vs = voltages(v).sort(function (a, b) { return b - a; }), seen = {};
    var t = vs.map(function (x) { var k = x >= 1000 ? +(x / 1000).toFixed(1) : x / 1000; return k; })
      .filter(function (k) { if (seen[k]) return false; seen[k] = 1; return true; });
    return t.length ? t.join(' / ') + ' kV' : 'voltage not stated';
  }
  function approxM(la1, lo1, la2, lo2) { var x = (lo2 - lo1) * Math.cos((la1 + la2) * 0.5 * rad) * 111320, y = (la2 - la1) * 111320; return Math.sqrt(x * x + y * y); }
  // the vertices of one mapped run (c: [[lon, lat], ...]) kept in the coarse copy, in order: first and last always, and
  // between them the farthest vertex from the chord while it is more than COARSE_TOL_M off, or the middle one while the
  // chord is longer than COARSE_MAX_M (local flat metres; a stack, no recursion)
  function coarseKeep(c) {
    var n = c.length, keep = new Uint8Array(n), st = [0, n - 1], kx = Math.cos(c[0][1] * rad) * 111320, ky = 111320;
    keep[0] = keep[n - 1] = 1;
    while (st.length) {
      var b = st.pop(), a = st.pop(); if (b - a < 2) continue;
      var bx = (c[b][0] - c[a][0]) * kx, by = (c[b][1] - c[a][1]) * ky, L2 = bx * bx + by * by, best = -1, bi = -1;
      for (var i = a + 1; i < b; i++) {
        var px = (c[i][0] - c[a][0]) * kx, py = (c[i][1] - c[a][1]) * ky, t = L2 > 0 ? Math.max(0, Math.min(1, (px * bx + py * by) / L2)) : 0;
        var dx = px - t * bx, dy = py - t * by, d = dx * dx + dy * dy; if (d > best) { best = d; bi = i; }
      }
      if (best <= COARSE_TOL_M * COARSE_TOL_M) { if (L2 <= COARSE_MAX_M * COARSE_MAX_M) continue; bi = (a + b) >> 1; }
      keep[bi] = 1; st.push(a, bi, bi, b);
    }
    return keep;
  }

  // ---- S04 pack lines (fine index on every segment, coarse copy within COARSE_TOL_M of the mapped route)
  function packLines(kind, gj) {
    var fs = (gj && gj.features) || [], lines = [], tot = 0;
    fs.forEach(function (f) { var g = f.geometry; if (!g) return; if (g.type === 'LineString') tot += g.coordinates.length; else if (g.type === 'MultiLineString') g.coordinates.forEach(function (c) { tot += c.length; }); });
    var ll = new Float32Array(tot * 2), at = 0;
    var cll = [], cseg = [];
    var fine = new Map(), coarse = new Map();
    var release = base().indexOf(REL) >= 0 && !/[?&]ga=/.test(location.search);   // LINES3D: PLACE-INDEX fits the release files only
    fs.forEach(function (f, fi) {
      var g = f.geometry, pr = f.properties || {}; if (!g) return;
      var parts = g.type === 'LineString' ? [g.coordinates] : g.type === 'MultiLineString' ? g.coordinates : [];
      parts.forEach(function (c) {
        if (!c || c.length < 2) return;
        var L = { name: pr.name || '', op: pr.operator || '', v: pr.voltage || '', kind: kind, s: at, n: c.length, cs: cll.length / 2, cn: 0,
                  pl: P.lines3d ? P.lines3d.classify(kind, pr, fi, fs.length, release) : 0,   // LINES3D: place | source << 2 | seen << 4 | nodes 64 (PILOT.seen)
                  ends: P.lines3d && P.lines3d.endsOf ? P.lines3d.endsOf(kind, fi, fs.length, release) : 0 };   // 1 / 2: the first / last point lands on a substation
        var li = lines.length; lines.push(L);
        for (var i = 0; i < c.length; i++) {
          ll[at * 2] = c[i][1]; ll[at * 2 + 1] = c[i][0];
          if (i) { var a = at - 1, k1 = ckey(ll[a * 2], ll[a * 2 + 1]), k2 = ckey(ll[at * 2], ll[at * 2 + 1]); addCell(fine, k1, a); if (k2 !== k1) addCell(fine, k2, a); }
          at++;
        }
        // coarse: the mapped vertices that keep the drawn line within COARSE_TOL_M of the route (coarseKeep)
        var kept = coarseKeep(c), lastLa = c[0][1], lastLo = c[0][0]; cll.push(lastLa, lastLo); L.cn = 1;
        for (i = 1; i < c.length; i++) {
          var la = c[i][1], lo = c[i][0];
          if (kept[i]) {
            var ci = cll.length / 2; cll.push(la, lo); L.cn++;
            var k3 = ckey(lastLa, lastLo), k4 = ckey(la, lo); addCell(coarse, k3, ci - 1); if (k4 !== k3) addCell(coarse, k4, ci - 1);
            cseg[ci - 1] = 1; lastLa = la; lastLo = lo;
          }
        }
        cseg[cll.length / 2 - 1] = 0;   // a line's last vertex does not start a segment
      });
    });
    // segment start index -> is it a real segment (not the join between two lines)?
    var segOK = new Uint8Array(at); lines.forEach(function (L) { for (var i = L.s; i < L.s + L.n - 1; i++) segOK[i] = 1; });
    var cOK = new Uint8Array(cll.length / 2); cseg.forEach(function (x, i) { if (x) cOK[i] = 1; });
    var owner = new Int32Array(at); lines.forEach(function (L, li) { for (var i = L.s; i < L.s + L.n; i++) owner[i] = li; });
    var cowner = new Int32Array(cll.length / 2); lines.forEach(function (L, li) { for (var i = L.cs; i < L.cs + L.cn; i++) cowner[i] = li; });
    var place = new Uint8Array(lines.length); lines.forEach(function (L, li) { place[li] = L.pl; });
    var endv = new Uint8Array(at); lines.forEach(function (L) { if (L.ends & 1) endv[L.s] = 1; if (L.ends & 2) endv[L.s + L.n - 1] = 1; });   // landed ends: no tower marker
    LN[kind] = { lines: lines, ll: ll, ok: segOK, owner: owner, cowner: cowner, place: place, endv: endv, fine: fine,
                 cll: new Float32Array(cll), cok: cOK, coarse: coarse, stamp: new Uint32Array(at), cstamp: new Uint32Array(cll.length / 2) };
    attachLines();
    return lines.length;
  }

  // ---- S05 pack substations
  function packSubs(gj) {
    var subsRelease = base().indexOf(REL) >= 0 && !/[?&]ga=/.test(location.search);
    var fs = ((gj && gj.features) || []).filter(function (f) { return f.geometry && f.geometry.type === 'Point'; }), n = fs.length;
    var S = { n: n, lat: new Float64Array(n), lon: new Float64Array(n), cls: new Uint16Array(n), unk: new Uint8Array(n), seen: new Uint8Array(n), name: [], op: [], volt: [], named: new Uint8Array(n), idx: new Map() };
    fs.forEach(function (f, i) {
      var c = f.geometry.coordinates, pr = f.properties || {}, vs = voltages(pr.voltage);
      S.lat[i] = c[1]; S.lon[i] = c[0];
      S.cls[i] = vs.length ? clsOf(Math.max.apply(null, vs)) : 33;   // no voltage: ranked with the lowest class for level of detail only
      S.unk[i] = vs.length ? 0 : 1;                                  // ...but drawn, carded and reported as "voltage unknown"
      S.seen[i] = P.lines3d ? P.lines3d.subCode(i, n, subsRelease, pr) : 0;   // PILOT.seen: 0 not recorded, 1 seen, 2 hidden
      S.named[i] = pr.name ? 1 : 0;
      S.name.push(pr.name || 'Substation (unnamed in OSM)'); S.op.push(pr.operator || ''); S.volt.push(pr.voltage || '');
      addCell(S.idx, ckey(c[1], c[0]), i);
    });
    S.lname = S.name.map(function (s, i) { return S.named[i] ? s.toLowerCase() : ''; });
    S.lop = S.op.map(function (s) { return s.toLowerCase(); });
    SB = S;
    if (P.lines3d && P.lines3d.attachSubs) P.lines3d.attachSubs({ code: function (i) { return SB && i < SB.n ? SB.seen[i] : 0; },
      near: function (la, lo) { var r = endSub(la, lo); return r && r.d <= 100 ? r.i : -1; } });
    return n;
  }

  // ---- S03 lazy loader
  // A failed file is not asked for again at once (T1: it was re-requested ~3 times a second, which can shut the pinned
  // fallback host by its rate limit): wait 2, 4, 8 ... up to 60 s between automatic attempts. A Retry (the panel or
  // the core data:retry) or the browser coming back online asks at once.
  function backoffMs(n) { return Math.min(60000, 1000 * Math.pow(2, Math.max(1, n))); }
  function load(kind, retry) {
    var s = st[kind];
    if (s.p && !retry) return s.p;
    if (!retry && s.state === 'failed' && Date.now() < (s.until || 0)) return s.fp;
    if (P.offline) { s.state = 'offline'; renderToggles(); return Promise.reject(new Error('offline')); }
    s.state = 'loading'; s.err = ''; renderToggles();
    // retry bypasses the in-page memo only; no cache-busting query, so a saved offline pack (sw.js, exact URL) still answers
    var url = src(kind);
    var t0 = performance.now();
    s.p = P.data.fetchJSON(url, { cache: !retry, timeout: 30000 }).then(function (gj) {
      s.count = kind === 'subs' ? packSubs(gj) : packLines(kind, gj);
      s.state = 'ready'; s.ms = Math.round(performance.now() - t0); s.fails = 0; s.until = 0; s.fp = null;
      renderToggles(); refreshFind(); P.emit('grid:ready', { kind: kind, count: s.count });
      if (TEST) console.log('[grid] ' + kind + ' ' + s.count + ' features in ' + s.ms + ' ms');
      return s.count;
    }, function (e) {
      s.state = 'failed'; s.err = (e && e.message) || 'failed'; s.p = null;
      s.fails = (s.fails || 0) + 1; s.until = Date.now() + backoffMs(s.fails);
      s.fp = Promise.reject(e); s.fp.catch(function () {}); renderToggles();
      P.note('Could not load ' + K[kind].title + ' (offline?). Try again from the Grid panel.', 5000);
      throw e;
    });
    return s.p;
  }
  var TEST = /[?&]gridtest=1/.test(location.search);

  // ---- S06 / S08 line layer
  var frame = 0;
  function lodKinds(lod) {   // fallback without the phone budget: which line voltages draw at each v.lod (0 near/low ... 3 high/fast)
    return lod >= 3 ? ['400', '275'] : lod === 2 ? ['400', '275', '132'] : ['400', '275', '132', '66'];
  }
  // WIDE-132 (owner addendum 21): full and thin voltages from the phone budget (PILOT.budget.caps(v): kinds + thin is all
  // four at every height), so a switched-on voltage is never dropped by height; today's table only without the budget
  function kindsFor(v) {
    var c = P.budget && P.budget.caps ? P.budget.caps(v) : null;
    if (c && c.kinds) return { full: c.kinds.slice(), thin: (c.thin || []).slice(), px: c.thinPx || 1, alpha: c.thinAlpha || 0.5 };
    return { full: lodKinds(v.lod || 0), thin: [], px: 1, alpha: 0.5 };
  }
  // Level of detail for lines (owner addenda 21 and 23; design K05; relays 1841 and 1935). With the law in
  // PILOT.budget (lane A7: seenSegLL, takeEvenN, thinRuns) the pool is charged to what is on screen, every switched-on
  // voltage shares one ratio, and a short grant goes to the route copy and then to whole runs in fewer strokes before
  // any gap. Without the law the pool is charged for the data box as before, 400 kV first, and the voltages the old
  // table never asked for at this height take what is left: nothing that was drawn before is lost.
  var EV_ID = { '400': 'grid-400', '275': 'grid-275', '132': 'grid-132', '66': 'grid-66' };
  var EV_W = new Int32Array(8), EV_G = new Int32Array(8), CH = new Int32Array(4096);   // scratch, made once
  function numUp(x, y) { return x - y; }
  var gridNote = {}, noteT = 0, notePend = false;
  function setGridNote(k, t) {   // the row says when a switched-on voltage is thinned here (re-rendered at most once a second)
    if ((gridNote[k] || '') === t) return; gridNote[k] = t;
    if (notePend) return; notePend = true;
    setTimeout(function () { notePend = false; renderToggles(); }, Math.max(0, 1000 - (Date.now() - noteT))); noteT = Date.now();
  }
  // the classes train 3 marked at each height: with the law every substation on screen has a marker, and this table
  // only says which of them carry a light column (ruling, relay 2040); without the law it is the marker rule as before
  function subMinCls(lod) { return lod >= 3 ? 275 : lod === 2 ? 132 : lod === 1 ? 66 : 33; }
  function clampBox(v) {
    var b = v.bbox, c = v.cam; if (!b || !c) return null;
    var R = 0.9, dla = R, dlo = R / Math.max(0.2, Math.cos(c.lat * rad));   // never more than ~100 km round the camera
    return { s: Math.max(b.s, c.lat - dla), n: Math.min(b.n, c.lat + dla), w: Math.max(b.w, c.lon - dlo), e: Math.min(b.e, c.lon + dlo) };
  }
  var lineLayer = {
    id: 'grid', title: 'Grid lines 400/275/132/66 kV (OSM via GridAtlas)', order: 30, visible: true, credit: CREDIT,
    src: src, _segs: new Float32Array(SEG_CAP[0] * 4), _segLine: [], _nseg: 0, _drawnSegs: 0,
    draw: function (g, v, now) {
      frame++; this._nseg = 0; this._segLine.length = 0; this._drawnSegs = 0;
      var b = clampBox(v); if (!b) return;
      var lod = v.lod || 0, cap = SEG_CAP[Math.min(3, lod)], useCoarse = lod >= 2, self = this, total = 0;
      var kf = kindsFor(v), isThin = {};
      kf.thin.forEach(function (k) { isThin[k] = 1; });
      var kinds = kf.full.concat(kf.thin).filter(function (k) { return on[k] && LN[k]; });
      g.save(); g.lineCap = 'round'; g.lineJoin = 'round';
      var B = P.budget, law = !!(B && typeof B.seenSegLL === 'function' && typeof B.takeEvenN === 'function' && typeof B.thinRuns === 'function' && B.screen(v));
      // every segment of the data box once; with the law only those that can touch the screen (the budget's flat-ground
      // test: no projection and no ground lookup; it keeps a span that crosses the screen with both ends off it)
      var gather = function (k, coarse) {
        var Lk = LN[k], idx = coarse ? Lk.coarse : Lk.fine, ok = coarse ? Lk.cok : Lk.ok, stp = coarse ? Lk.cstamp : Lk.stamp, ll = coarse ? Lk.cll : Lk.ll, segs = [];
        cellsOf(b, function (key) {
          var a = idx.get(key); if (!a) return;
          for (var i = 0; i < a.length; i++) {
            var s = a[i]; if (stp[s] === frame || !ok[s]) continue; stp[s] = frame;
            if (law && !B.seenSegLL(ll, s, 50)) continue;
            segs.push(s);
          }
        });
        return segs;
      };
      var jobs = [], wants = {}, grants = {}, drawn = {}, step = useCoarse ? 'route copy (15 m)' : 'mapped';
      if (law) {
        var all = function (coarse) {
          var t = 0; jobs = kinds.map(function (k) { var sg = gather(k, coarse); t += sg.length; return { k: k, segs: sg, coarse: coarse, thin: !!isThin[k], ends: null }; });
          return t;
        };
        var tot = all(useCoarse);
        if (!useCoarse) {
          // mapped vertices do not fit: every voltage goes to the route copy together, and comes back only when the
          // mapped vertices have fitted with a tenth to spare for 30 frames, so the picture does not flicker
          var calm = B.steady ? B.steady('grid-mapped', tot <= B.left() * 0.9) : 30;
          if (tot > B.left() || (self._coarse && calm < 30)) { self._coarse = true; step = 'route copy (15 m)'; tot = all(true); } else self._coarse = false;
        } else self._coarse = false;
        for (var q = 0; q < jobs.length; q++) EV_W[q] = jobs[q].segs.length;
        B.takeEvenN('grid', EV_W, jobs.length, EV_G);   // one ratio for every voltage; a voltage that wants never gets 0 while any is left
        jobs.forEach(function (jb, q) {
          var want = jb.segs.length, gk = EV_G[q], n = want, note = '';
          wants[jb.k] = want; grants[jb.k] = gk;
          if (gk < want) {
            // still short on the route copy: whole runs in fewer strokes, never single segments with gaps between them
            var own = LN[jb.k].cowner, runs = 0, ps = -2, po = -1, i, s;
            if (!jb.coarse) { jb.coarse = true; jb.segs = gather(jb.k, true); want = jb.segs.length; }
            jb.segs.sort(numUp);
            for (i = 0; i < want; i++) { s = jb.segs[i]; if (s !== ps + 1 || own[s] !== po) runs++; ps = s; po = own[s]; }
            if (CH.length < gk * 2) CH = new Int32Array(gk * 4);
            n = gk >= want ? want : B.thinRuns(jb.segs, want, gk, own, CH);
            if (gk < want) {
              var st = new Array(n), en = new Array(n);
              for (i = 0; i < n; i++) { st[i] = CH[i * 2]; en[i] = CH[i * 2 + 1]; }
              jb.segs = st; jb.ends = en;
              note = !gk ? B.words(want, 0) + '; the lines are there' : gk >= runs ? 'drawn with fewer points here, to keep the picture smooth' : B.words(runs, n, 'stretches of line');
            }
          }
          drawn[jb.k] = n; if (B.even) B.even(EV_ID[jb.k] || 'grid-' + jb.k, want, n);
          setGridNote(jb.k, note);
        });
      } else {
        // as before the law: charged for the data box, 400 kV first, each list cut where the pool ends; then the
        // voltages the old table did not draw at this height take what is left (thin ones from the thin reserve)
        var old = lodKinds(lod);
        kinds.filter(function (k) { return old.indexOf(k) >= 0; }).concat(kinds.filter(function (k) { return old.indexOf(k) < 0; })).forEach(function (k) {
          var sg = gather(k, useCoarse), want = sg.length;
          if (old.indexOf(k) >= 0) {
            if (total >= cap) sg.length = 0;
            else { if (total + sg.length > cap) sg.length = Math.max(0, cap - total); if (B) sg.length = B.take('grid', sg.length); }
            total += sg.length;
          } else sg.length = !B ? 0 : isThin[k] && B.takeThin ? B.takeThin('grid-thin-' + k, sg.length) : B.take('grid', sg.length);
          jobs.push({ k: k, segs: sg, coarse: useCoarse, thin: !!isThin[k], ends: null });
          wants[k] = want; grants[k] = sg.length; drawn[k] = sg.length;
          // the box is charged, so a short grant may or may not show: say only what is certain
          setGridNote(k, sg.length >= want ? '' : sg.length ? 'some may be left out here to keep the picture smooth' : 'not drawn here to keep the picture smooth; the lines are there');
        });
      }
      self._even = { wants: wants, grants: grants, drawn: drawn, law: law, step: step };   // on screen (with the law; else in the box), granted, stroked
      jobs.sort(function (a, c) { return (c.thin ? 1 : 0) - (a.thin ? 1 : 0); });   // thin strokes first, under the full ones
      jobs.forEach(function (jb) {
        var k = jb.k, segs = jb.segs, Lk = LN[k], ll = jb.coarse ? Lk.cll : Lk.ll;
        if (!segs.length) return;
        var pts = [];
        // LINES3D: clean ground routes with widths by depth and tower markers only on own-tagged overhead sections;
        // chords come back for taps. Without the module the lines are drawn flat below.
        var L3 = !jb.thin && P.lines3d && P.lines3d.active() ? P.lines3d : null;
        if (L3) {
          // WP15B: the points of the route copy are not the source way's own nodes, so no tower marker is ever asked
          // for on it (bit 64 cleared), however this voltage came to that copy: by height, or by the law when the
          // mapped vertices do not fit. Lk.endv (N4): landed ends of the mapped copy, no marker there. jb.ends: the far end
          // of each stroke when the law drew a run in fewer strokes.
          var own = jb.coarse ? Lk.cowner : Lk.owner, plc = Lk.place;
          L3.strokeKind(g, v, k, segs, ll, jb.coarse ? function (s) { return plc[own[s]] & ~64; } : function (s) { return plc[own[s]]; }, K[k].col, function (x1, y1, x2, y2, s) { pts.push(x1, y1, x2, y2, s); }, now, jb.coarse ? null : Lk.endv, jb.ends);   // coarse points are not source nodes: no tower markers
        } else {
        // dark casing for contrast on imagery, then the voltage colour
        g.beginPath();
        for (var i = 0; i < segs.length; i++) {
          var s = segs[i], e = jb.ends ? jb.ends[i] : s + 1, a = v.project(ll[s * 2], ll[s * 2 + 1], null), c = v.project(ll[e * 2], ll[e * 2 + 1], null);
          if (a && c) {
            if ((a.x < -50 && c.x < -50) || (a.y < -50 && c.y < -50) || (a.x > v.w + 50 && c.x > v.w + 50) || (a.y > v.h + 50 && c.y > v.h + 50)) continue;
            g.moveTo(a.x, a.y); g.lineTo(c.x, c.y); pts.push(a.x, a.y, c.x, c.y, s);
          } else if (v.line) v.line([ll[s * 2], ll[s * 2 + 1], null], [ll[e * 2], ll[e * 2 + 1], null]);
        }
        if (jb.thin) {   // one thin stroke, the voltage colour at low alpha, no casing (PILOT.budget thinPx / thinAlpha)
          g.globalAlpha = kf.alpha; g.strokeStyle = K[k].col; g.lineWidth = kf.px; g.stroke(); g.globalAlpha = 1;
        } else {
        var wd = k === '400' ? 2.6 : k === '275' ? 2.3 : k === '132' ? 1.8 : 1.5;
        g.strokeStyle = 'rgba(0,0,0,0.55)'; g.lineWidth = wd + 2.2; g.stroke();
        g.strokeStyle = K[k].col; g.lineWidth = wd; g.stroke();
        }
        }
        self._drawnSegs += pts.length / 5;
        for (var j = 0; j < pts.length; j += 5) {
          if (self._nseg >= self._segs.length / 4) break;
          var n = self._nseg++; self._segs[n * 4] = pts[j]; self._segs[n * 4 + 1] = pts[j + 1]; self._segs[n * 4 + 2] = pts[j + 2]; self._segs[n * 4 + 3] = pts[j + 3];
          self._segLine[n] = jb.coarse ? Lk.cowner[pts[j + 4]] : Lk.owner[pts[j + 4]];
          self._segKind = self._segKind || []; self._segKind[n] = k;
        }
      });
      g.restore();
    },
    pick: function (sx, sy) {
      var best = -1, bd = 22 * 22;
      for (var n = 0; n < this._nseg; n++) {
        var x1 = this._segs[n * 4], y1 = this._segs[n * 4 + 1], x2 = this._segs[n * 4 + 2], y2 = this._segs[n * 4 + 3];
        var dx = x2 - x1, dy = y2 - y1, l2 = dx * dx + dy * dy, t = l2 ? Math.max(0, Math.min(1, ((sx - x1) * dx + (sy - y1) * dy) / l2)) : 0;
        var ex = x1 + t * dx - sx, ey = y1 + t * dy - sy, d = ex * ex + ey * ey;
        if (d < bd) { bd = d; best = n; }
      }
      if (best < 0) return null;
      return lineCard(this._segKind[best], this._segLine[best]);
    }
  };

  // ---- S07 substation layer
  // Level of detail (owner addenda 21 and 23; design K05, built by A7; ruling of relay 2040). With the law in
  // PILOT.budget every substation on screen has a marker, whatever its voltage class, as on GridAtlas's map.
  //   - The markers train 3 drew at this height (the class-by-height table, subMinCls) are found and kept exactly as
  //     before, and they alone carry a light column (o.col, read by pilot-lines3d.js): the columns in any view are
  //     today's, while the markers grow.
  //   - The other substations on screen take what is left of the marker cap. Only when they outnumber it are they
  //     thinned, by the estate's rank with one kept for each class (PILOT.budget.pickFloor), never by class and
  //     distance, and the row says so in words.
  // Without the law the table applies to every marker, as before.
  var MK = { key: new Int32Array(1024), cls: new Uint8Array(1024), out: new Int32Array(1024) };   // scratch, made once
  function clsIx(c) { return c >= 400 ? 0 : c >= 275 ? 1 : c >= 132 ? 2 : c >= 66 ? 3 : 4; }
  function byClassThenNear(a, c) { return c.c - a.c || a.d - c.d; }   // train 3's order over the cap: highest class, then nearest
  var subLayer = {
    id: 'grid-subs', title: 'Substations 33 kV and above (OSM via GridAtlas)', order: 50, visible: true, credit: CREDIT,
    _drawn: [], _even: { on: 0, drawn: 0, old: 0, law: false },
    draw: function (g, v) {
      var ev = this._even; this._drawn = []; ev.on = ev.drawn = ev.old = 0;
      if (!on.subs || !SB) return;
      var b = clampBox(v); if (!b) return;
      var lod = v.lod || 0, B = P.budget && typeof P.budget.pickFloor === 'function' && typeof P.budget.seenAt === 'function' && typeof P.budget.screen === 'function' ? P.budget : null;
      var minOld = subMinCls(lod), minC = B ? 0 : minOld, far = !!(B && lod >= 1 && B.screen(v)), dr = this._drawn, S = SB, occ = [], nOld = 0;
      ev.law = !!B;
      g.save();
      cellsOf(b, function (key) {
        var a = S.idx.get(key); if (!a) return;
        for (var i = 0; i < a.length; i++) {
          var s = a[i], was = S.cls[s] >= minOld; if (S.cls[s] < minC) continue;
          // a marker train 3 did not draw here, well off screen by the view alone: not projected (no ground lookup).
          // Train 3's own are projected as before, so that set is exactly what it was.
          if (far && !was && !B.seenAt(S.lat, S.lon, s, 80)) continue;
          var p = v.project(S.lat[s], S.lon[s], null); if (!p || p.x < -20 || p.y < -20 || p.x > v.w + 20 || p.y > v.h + 20) continue;
          dr.push({ i: s, x: p.x, y: p.y, d: p.d, c: S.cls[s], u: S.unk[s], seen: S.seen[s], la: S.lat[s], lo: S.lon[s], col: was ? 1 : 0 });   // c/u/la/lo: LINES3D beacons (u = voltage unknown); col: carries a light column
          if (was) nOld++;
        }
      });
      var nMax = P.budget ? P.budget.caps(v).nodes : 3000, nOn = dr.length, note = '';   // PERF: node markers by level of detail
      if (nOn > nMax) {
        if (!B) { dr.sort(byClassThenNear); dr.length = nMax; }
        else {
          var keep = [], rest = [], j, m;
          for (j = 0; j < nOn; j++) (dr[j].col ? keep : rest).push(dr[j]);
          if (keep.length > nMax) { keep.sort(byClassThenNear); keep.length = nMax; }   // train 3's own cut
          var room = nMax - keep.length, nRest = rest.length;
          if (room > 0) {
            if (MK.key.length < nRest) { MK.key = new Int32Array(nRest * 2); MK.cls = new Uint8Array(nRest * 2); MK.out = new Int32Array(nRest * 2); }
            for (j = 0; j < nRest; j++) { MK.key[j] = rest[j].i; MK.cls[j] = rest[j].u ? 5 : clsIx(rest[j].c); }   // the rank is of the row in the pinned file; voltage unknown is a class of its own
            m = B.pickFloor(MK.key, MK.cls, nRest, room, MK.out);
            for (j = 0; j < m; j++) keep.push(rest[MK.out[j]]);
          }
          // a drop is said in words: thinned by rank, or (as on train 3) the highest voltages and the nearest when those alone pass the cap
          note = room > 0 ? B.words(nOn, keep.length) : keep.length + ' of ' + nOn + ' shown: the highest voltages, nearest first';
          dr = this._drawn = keep;
        }
      }
      ev.on = nOn; ev.drawn = dr.length; ev.old = Math.min(nOld, nMax);
      if (B) { if (B.even) B.even('grid-subs', nOn, dr.length); setGridNote('subs', note); }
      // one path a class (voltage unknown first, 400 kV last and on top): two paints a class, not two a marker, now
      // that every class on screen is marked
      g.lineWidth = 1.5; g.strokeStyle = 'rgba(0,0,0,0.8)';
      for (var gi = 5; gi >= 0; gi--) {
        var any = false;
        for (var di = 0; di < dr.length; di++) {
          var o = dr[di], c = S.cls[o.i], u = S.unk[o.i]; if ((u ? 5 : clsIx(c)) !== gi) continue;
          var r = u ? 3 : c >= 400 ? 6 : c >= 275 ? 5.5 : c >= 132 ? 4.5 : c >= 66 ? 3.8 : 3;
          if (o.d > 20000) r *= 0.7;
          if (!any) { g.beginPath(); any = true; }
          g.rect(o.x - r, o.y - r, r * 2, r * 2);
        }
        if (any) { g.fillStyle = gi === 5 ? UNK_COL : CLS_COL[CLS[gi]]; g.fill(); g.stroke(); }
      }
      // labels: named, near, no overlap (nearest first)
      var near = dr.filter(function (o) { return S.named[o.i] && o.d < (S.cls[o.i] >= 275 ? 6000 : 3000); }).sort(function (a, c) { return a.d - c.d; });
      g.font = '600 12px system-ui, sans-serif'; g.textBaseline = 'middle';
      var labelled = 0;
      if (P.label) {   // UI2 LEGIBILITY: the core placer declutters across layers, avoids the chrome and caps phones
        near.forEach(function (o) { var c = S.cls[o.i]; if (P.label(S.name[o.i], o.x, o.y, { pri: 40 + c / 100, d: o.d, r: 6, group: 'grid-subs', key: 'gs:' + o.i })) o.label = S.name[o.i]; });
        near = [];
      }
      for (var j = 0; j < near.length && labelled < 24; j++) {
        var o = near[j], t = S.name[o.i], w = g.measureText(t).width + 8, x = o.x + 9, y = o.y - 8, hit = false;
        for (var q = 0; q < occ.length; q++) { var R = occ[q]; if (x < R[2] && x + w > R[0] && y - 9 < R[3] && y + 9 > R[1]) { hit = true; break; } }
        if (hit) continue;
        occ.push([x, y - 9, x + w, y + 9]); o.label = t; labelled++;
        g.fillStyle = 'rgba(0,0,0,0.62)'; g.fillRect(x, y - 9, w, 18);
        g.fillStyle = '#fff'; g.fillText(t, x + 4, y);
      }
      g.restore();
    },
    pick: function (sx, sy) {
      var best = null, bd = 22 * 22;
      this._drawn.forEach(function (o) { var dx = o.x - sx, dy = o.y - sy, d = dx * dx + dy * dy; if (d < bd) { bd = d; best = o; } });
      return best ? subCard(best.i) : null;
    }
  };

  // ---- S10 / S11 / S16 cards and fly-to
  function hoverFor(c) { return c >= 275 ? { alt: 320, dist: 900 } : c >= 132 ? { alt: 240, dist: 700 } : { alt: 160, dist: 450 }; }
  function flyBtn(lat, lon, label, c, extra, text) {   // text: 'Fly there' for a named place in a list; the card's own button says Fly here
    return '<button type="button" class="p-grid-btn" data-p-grid-fly="' + lat.toFixed(6) + ',' + lon.toFixed(6) + ',' + c + (extra || '') + '" data-p-grid-label="' + esc(label) + '">' + (text || 'Fly here') + '</button>';
  }
  // the owner's two honesty labels, "illustrative public data, not live" and "not a connection study", on the card seen at
  // every height below the whole country (the whole-country card, pilot-zoomout.js, says the first) (TF20)
  function srcLine(kind) { return '<p class="p-grid-src">Source: GridAtlas atlas-v9 ' + esc(K[kind].file) + ' · Data © ' + OSM_LINK + ' (ODbL). Illustrative public-data model; not live; not a connection study.</p>'; }
  function subCard(i) {
    var S = SB, c = S.cls[i], u = S.unk[i];
    P.emit('grid:select', { name: S.name[i], kv: u ? null : c, lat: S.lat[i], lon: S.lon[i] });
    return {
      title: S.name[i], lat: S.lat[i], lon: S.lon[i], id: 'grid-sub-' + i, cap: u ? 'SUBSTATION · VOLTAGE UNKNOWN' : 'SUBSTATION ' + c + ' kV CLASS',
      html: '<div class="p-grid-card"><p><b>' + esc(kvText(S.volt[i])) + '</b>' + (S.op[i] ? ' · ' + esc(S.op[i]) : ' · operator not mapped') + '</p>' +
        '<p class="p-grid-dim" data-p-seen="' + ['not recorded', 'seen', 'hidden'][S.seen[i] & 3] + '">Seen from above: ' + ['not recorded', 'seen', 'hidden'][S.seen[i] & 3] +
        ' (from OpenStreetMap tags and the mapped lines that arrive, not from imagery).</p>' +
        flyBtn(S.lat[i], S.lon[i], S.name[i], c) + srcLine('subs') + '</div>'
    };
  }
  function endSub(la, lo) {
    if (!SB) return null; var best = -1, bd = 1000;
    for (var a = -1; a <= 1; a++) for (var o = -1; o <= 1; o++) {
      var ar = SB.idx.get(ckey(la + a / CELL, lo + o / CELL)); if (!ar) continue;
      ar.forEach(function (s) { var d = P.dist(la, lo, SB.lat[s], SB.lon[s]); if (d < bd) { bd = d; best = s; } });
    }
    return best < 0 ? null : { i: best, d: bd };
  }
  function lineMid(L, ll) { var m = L.s + (L.n >> 1), m2 = Math.min(L.s + L.n - 1, m + 1), m1 = m2 === m ? m - 1 : m; return { lat: ll[m * 2], lon: ll[m * 2 + 1], a: m1, b: m2 }; }
  function lineCard(kind, li) {
    var Lk = LN[kind]; if (!Lk) return null; var L = Lk.lines[li], ll = Lk.ll, kvc = +kind;
    var mid = lineMid(L, ll), hdg = bearing(ll[mid.a * 2], ll[mid.a * 2 + 1], ll[mid.b * 2], ll[mid.b * 2 + 1]);
    var ends = [[ll[L.s * 2], ll[L.s * 2 + 1]], [ll[(L.s + L.n - 1) * 2], ll[(L.s + L.n - 1) * 2 + 1]]];
    var endsHtml = ends.map(function (e, k) {
      var r = endSub(e[0], e[1]), tag = k ? 'End B' : 'End A';
      if (!r) return '<li>' + tag + ': no mapped substation within 1 km of this end' + (SB ? '' : ' (substations layer not loaded)') + '</li>';
      return '<li>' + tag + ': ' + esc(SB.name[r.i]) + ' (' + fmtD(r.d) + ') ' + flyBtn(SB.lat[r.i], SB.lon[r.i], SB.name[r.i], SB.cls[r.i], '', 'Fly there') + '</li>';
    }).join('');
    var len = 0; for (var i = L.s; i < L.s + L.n - 1; i++) len += P.dist(ll[i * 2], ll[i * 2 + 1], ll[i * 2 + 2], ll[i * 2 + 3]);
    P.emit('grid:select', { name: L.name, kv: kvc, lat: mid.lat, lon: mid.lon });
    return {
      title: L.name || (kind + ' kV line (unnamed in OSM)'), lat: mid.lat, lon: mid.lon, id: 'grid-' + kind + '-' + li, cap: kind + ' kV LINE',
      html: '<div class="p-grid-card"><p><b>' + esc(kvText(L.v)) + '</b>' + (L.op ? ' · ' + esc(L.op) : ' · operator not mapped') + '</p>' +
        '<p class="p-grid-dim">This mapped section: ' + fmtD(len) + ', ' + L.n + ' vertices</p>' +
        (P.lines3d && P.lines3d.active() ? '<p class="p-grid-dim" data-p-lines3d-note="1">' + esc(P.lines3d.cardNote(kvc, L.pl || 0)) + '</p>' : '') +
        flyBtn(mid.lat, mid.lon, L.name || kind + ' kV line', kvc, ',' + Math.round(hdg)) +
        '<ul class="p-grid-ends">' + endsHtml + '</ul>' + srcLine(kind) + '</div>'
    };
  }
  function bearing(la1, lo1, la2, lo2) {
    if (P.bearing) return P.bearing(la1, lo1, la2, lo2);
    var y = Math.sin((lo2 - lo1) * rad) * Math.cos(la2 * rad), x = Math.cos(la1 * rad) * Math.sin(la2 * rad) - Math.sin(la1 * rad) * Math.cos(la2 * rad) * Math.cos((lo2 - lo1) * rad);
    return (Math.atan2(y, x) / rad + 360) % 360;
  }
  function fmtD(m) { if (m == null || !isFinite(m)) return 'unknown'; return m < 1000 ? Math.round(m) + ' m' : (m / 1000).toFixed(m < 10000 ? 1 : 0) + ' km'; }
  function fly(lat, lon, c, label, hdg) {
    var h = hoverFor(c), o = { alt: h.alt, dist: h.dist, label: label, source: 'grid' };
    if (hdg != null && !isNaN(hdg)) { o.hdg = hdg; o.dist = 600; }
    var p = P.flyTo(lat, lon, o); if (p && p.catch) p.catch(function () { /* cancelled by the pilot */ });
    return p;
  }
  D.addEventListener('click', function (e) {
    var b = e.target && e.target.closest && e.target.closest('[data-p-grid-fly]'); if (!b) return;
    var a = b.getAttribute('data-p-grid-fly').split(',').map(Number);
    e.preventDefault(); fly(a[0], a[1], a[2], b.getAttribute('data-p-grid-label') || '', a.length > 3 ? a[3] : null);
  });

  // ---- S09 panel: layers / find. No "Nearest" pane (DUPLICATES.md #4): Find substations (subfind) owns the nearest
  // list, from the same substations file. Find stays: it alone searches named circuits (lines).
  var body = null, tab = 'layers';
  function panelHtml() {
    return '<div class="p-grid">' +
      '<div class="p-grid-tabs" role="tablist">' +
      ['layers:Layers', 'find:Find'].map(function (t) { var p = t.split(':'); return '<button type="button" role="tab" class="p-grid-tab" data-p-grid-tab="' + p[0] + '" aria-selected="' + (p[0] === tab) + '">' + p[1] + '</button>'; }).join('') +
      '</div>' +
      '<div class="p-grid-pane" data-p-grid-pane="layers"><ul class="p-grid-tog"></ul>' +
      '<p class="p-grid-src">Lines and substations: GridAtlas atlas-v9 release, Data © ' + OSM_LINK + ' (ODbL). Each layer loads only when switched on. Lines are drawn along mapped vertices. A voltage you switch on is drawn at every height: from high up 132 and 66 kV are thin and simplified, and if some are left out to keep the picture smooth, their row says so. Pylons stand on the overhead lines below 2,500 m above the ground; higher up, and when flying fast, the lines are simplified and pylons are not drawn.</p></div>' +
      '<div class="p-grid-pane" data-p-grid-pane="find" hidden>' +
      '<div class="p-grid-kind" role="radiogroup" aria-label="Find what"><button type="button" class="p-grid-chip" data-p-grid-what="subs" aria-pressed="true">Substations</button><button type="button" class="p-grid-chip" data-p-grid-what="lines" aria-pressed="false">Lines</button></div>' +
      '<label class="p-grid-lbl" for="p-grid-q">Name or operator</label><input id="p-grid-q" class="p-grid-q" type="search" autocomplete="off" placeholder="e.g. Enderby, Drax, UK Power Networks">' +
      '<div class="p-grid-chips" aria-label="Voltage class">' + CLS.map(function (c) { return '<button type="button" class="p-grid-chip" data-p-grid-cls="' + c + '" aria-pressed="false"><i style="background:' + CLS_COL[c] + '"></i>' + c + '</button>'; }).join('') + '</div>' +
      '<p class="p-grid-dim p-grid-fstat" role="status"></p><ol class="p-grid-list p-grid-fres"></ol></div>' +
      '</div>';
  }
  function q(sel) { return body ? body.querySelector(sel) : null; }
  function renderToggles() {
    var ul = q('.p-grid-tog'); if (!ul) return;
    ul.innerHTML = ORDER.map(function (k) {
      var s = st[k], m = K[k], nn = rowNote[k] || gridNote[k] || '', nt = on[k] && nn ? '<small data-p-wide-note="' + k + '" class="p-wide-note">' + esc(nn) + '</small>' : '';
      var txt = s.state === 'ready' ? s.count.toLocaleString() + (k === 'subs' ? ' sites' : ' sections') :
        s.state === 'loading' ? 'loading ' + m.mb.toFixed(1) + ' MB…' : s.state === 'failed' ? 'could not load' : s.state === 'offline' ? 'offline: not loaded' :
        m.n.toLocaleString() + ' · ' + m.mb.toFixed(1) + ' MB';
      return '<li><button type="button" class="p-grid-row" role="switch" aria-checked="' + !!on[k] + '" data-p-grid-on="' + k + '">' +
        '<i class="p-grid-sw' + (k === 'subs' ? ' p-grid-sq' : '') + '" style="background:' + m.col + '"></i><span>' + esc(m.title) + '</span><small>' + esc(txt) + '</small>' + nt + '</button>' +
        (s.state === 'failed' ? '<button type="button" class="p-grid-btn p-grid-retry" data-p-grid-retry="' + k + '">Retry</button>' : '') + '</li>';
    }).join('') + pylonsRow();
  }
  // "Pylons" (owner addendum 62; H3): on by default; off hides the pylon layer through the core's own switch
  // (PILOT.setLayerVisible), so the stylised grid of the owner's 00:51 picture comes back exactly. One storage key,
  // 'p-pylons-on', which pilot-pylons.js reads when it loads (it loads lazily, below 5,000 m).
  function pylonsOn() { try { return W.localStorage.getItem('p-pylons-on') !== '0'; } catch (e) { return true; } }
  function pylonsRow() {
    var v = pylonsOn();
    return '<li><button type="button" class="p-grid-row" role="switch" aria-checked="' + v + '" data-p-grid-pylons="1">' +
      '<i class="p-grid-sw" style="background:#9cdbff"></i><span>Pylons</span><small>' + (v ? 'estimated positions at mapped points; below 2,500 m' : 'off') + '</small></button></li>';
  }
  function setPylons(v) {
    try { W.localStorage.setItem('p-pylons-on', v ? '1' : '0'); } catch (e) { /* private mode: for this visit only */ }
    if (P.setLayerVisible) P.setLayerVisible('pylons', v);   // null while the module has not loaded: it reads the key when it does
    renderToggles();
  }
  function setOn(k, val) {
    on[k] = val; save();
    if (val) load(k).catch(function () { /* note shown */ });
    var anyLine = ['400', '275', '132', '66'].some(function (x) { return on[x]; });
    if (P.setLayerVisible) { P.setLayerVisible('grid', anyLine); P.setLayerVisible('grid-subs', !!on.subs); }
    renderToggles(); legend();
  }
  // WIDE-132: what the wide layer (pilot-zoomout.js) does with a switched-on voltage from high up, in its row
  var rowNote = {};
  if (P.on) P.on('zoomout:thin', function (d) { if (!d || !K[d.kind]) return; var t = d.text || ''; if ((rowNote[d.kind] || '') === t) return; rowNote[d.kind] = t; gridNote[d.kind] = ''; renderToggles(); });
  var what = 'subs', clsOn = {};
  function bindPanel() {
    body.addEventListener('click', function (e) {
      var t = e.target.closest ? e.target.closest('button') : null; if (!t) return;
      if (t.hasAttribute('data-p-grid-tab')) {
        tab = t.getAttribute('data-p-grid-tab');
        Array.prototype.forEach.call(body.querySelectorAll('[data-p-grid-tab]'), function (b) { b.setAttribute('aria-selected', String(b === t)); });
        Array.prototype.forEach.call(body.querySelectorAll('[data-p-grid-pane]'), function (p) { p.hidden = p.getAttribute('data-p-grid-pane') !== tab; });
        if (tab !== 'layers') load('subs').catch(function () {});
        if (tab === 'find') refreshFind();
      } else if (t.hasAttribute('data-p-grid-on')) { var k = t.getAttribute('data-p-grid-on'); setOn(k, !on[k]); }
      else if (t.hasAttribute('data-p-grid-pylons')) { setPylons(!pylonsOn()); }
      else if (t.hasAttribute('data-p-grid-retry')) { var r = t.getAttribute('data-p-grid-retry'); load(r, true).catch(function () {}); }
      else if (t.hasAttribute('data-p-grid-cls')) { var c = t.getAttribute('data-p-grid-cls'); clsOn[c] = !clsOn[c]; t.setAttribute('aria-pressed', String(!!clsOn[c])); if (what === 'lines' && clsOn[c] && K[c]) load(c).catch(function () {}); refreshFind(); }
      else if (t.hasAttribute('data-p-grid-what')) {
        what = t.getAttribute('data-p-grid-what');
        Array.prototype.forEach.call(body.querySelectorAll('[data-p-grid-what]'), function (b) { b.setAttribute('aria-pressed', String(b === t)); });
        refreshFind();
      } else if (t.hasAttribute('data-p-grid-jump')) {
        var a = t.getAttribute('data-p-grid-jump').split(':');
        if (a[0] === 's') { var i = +a[1]; fly(SB.lat[i], SB.lon[i], SB.cls[i], SB.name[i]); P.emit('grid:select', { name: SB.name[i], kv: SB.cls[i], lat: SB.lat[i], lon: SB.lon[i] }); }
        else jumpLine(a[1], +a[2]);
      }
    });
    var inp = q('#p-grid-q'), tm = 0;
    inp.addEventListener('focus', function () { load('subs').catch(function () {}); });
    inp.addEventListener('input', function () { clearTimeout(tm); tm = setTimeout(refreshFind, 120); });
  }

  // ---- S12 / S13 / S14 find
  function rank(name, op, ql) {
    if (!ql) return 5;
    if (name.indexOf(ql) === 0) return 0;
    var i = name.indexOf(ql); if (i > 0) return /[\s\-(/]/.test(name.charAt(i - 1)) ? 1 : 2;
    return op.indexOf(ql) >= 0 ? 3 : -1;
  }
  function findSubs(ql, cls, max) {
    if (!SB) return []; var out = [], S = SB, anyC = cls.length > 0;
    for (var i = 0; i < S.n; i++) {
      if (anyC && cls.indexOf(S.cls[i]) < 0) continue;
      if (!S.named[i] && ql) continue;
      var r = rank(S.lname[i], S.lop[i], ql); if (r < 0) continue;
      out.push({ i: i, r: r });
    }
    out.sort(function (a, b) { return a.r - b.r || S.cls[b.i] - S.cls[a.i] || S.named[b.i] - S.named[a.i] || (S.name[a.i] < S.name[b.i] ? -1 : 1); });
    return { total: out.length, rows: out.slice(0, max || 30) };
  }
  var circuits = {};   // kind -> [{name, lname, lop, li (longest section), n}]
  function circuitsOf(k) {
    if (circuits[k] || !LN[k]) return circuits[k] || [];
    var m = {}, Lk = LN[k];
    Lk.lines.forEach(function (L, li) {
      if (!L.name) return; var key = L.name.toLowerCase();
      var c = m[key]; if (!c) c = m[key] = { name: L.name, lname: key, lop: (L.op || '').toLowerCase(), li: li, n: 0, kind: k };
      c.n++; if (L.n > Lk.lines[c.li].n) c.li = li;
    });
    return (circuits[k] = Object.keys(m).map(function (x) { return m[x]; }));
  }
  function findLines(ql, cls, max) {
    var kinds = ['400', '275', '132', '66'].filter(function (k) { return !cls.length || cls.indexOf(+k) >= 0; }), out = [];
    kinds.forEach(function (k) { circuitsOf(k).forEach(function (c) { var r = rank(c.lname, c.lop, ql); if (r >= 0) out.push({ c: c, r: r }); }); });
    out.sort(function (a, b) { return a.r - b.r || +b.c.kind - +a.c.kind || (a.c.name < b.c.name ? -1 : 1); });
    return { total: out.length, rows: out.slice(0, max || 30), kinds: kinds };
  }
  function jumpLine(k, li) {
    var Lk = LN[k]; if (!Lk) return; var L = Lk.lines[li], ll = Lk.ll, mid = lineMid(L, ll);
    var hdg = bearing(ll[mid.a * 2], ll[mid.a * 2 + 1], ll[mid.b * 2], ll[mid.b * 2 + 1]);
    P.emit('grid:select', { name: L.name, kv: +k, lat: mid.lat, lon: mid.lon });
    return fly(mid.lat, mid.lon, +k, L.name, hdg);
  }
  function refreshFind() {
    var ol = q('.p-grid-fres'), stt = q('.p-grid-fstat'); if (!ol || tab !== 'find') return;
    var ql = (q('#p-grid-q').value || '').trim().toLowerCase(), cls = CLS.filter(function (c) { return clsOn[c]; });
    var html = '', msg = '';
    if (what === 'subs') {
      if (!SB) { msg = st.subs.state === 'failed' ? 'Substations could not load.' : P.offline ? 'Offline: substations not loaded.' : 'Loading 5,800 substations…'; }
      else {
        var r = findSubs(ql, cls, 30);
        msg = r.total.toLocaleString() + ' match' + (r.total === 1 ? '' : 'es') + (r.total > 30 ? ', showing 30' : '');
        html = r.rows.map(function (o) { var i = o.i; return '<li><button type="button" class="p-grid-jump" data-p-grid-jump="s:' + i + '"><i class="p-grid-sw p-grid-sq" style="background:' + (SB.unk[i] ? UNK_COL : CLS_COL[SB.cls[i]]) + '"></i><span>' + esc(SB.name[i]) + '</span><small>' + esc(kvText(SB.volt[i])) + (SB.op[i] ? ' · ' + esc(SB.op[i]) : '') + '</small></button></li>'; }).join('');
      }
    } else {
      var f = findLines(ql, cls, 30), missing = f.kinds.filter(function (k) { return !LN[k]; });
      msg = f.total.toLocaleString() + ' named circuit' + (f.total === 1 ? '' : 's') + (f.total > 30 ? ', showing 30' : '') +
        (missing.length ? '. Not loaded yet: ' + missing.map(function (k) { return k + ' kV'; }).join(', ') + ' (tap its chip or switch it on in Layers).' : '');
      html = f.rows.map(function (o) { var c = o.c; return '<li><button type="button" class="p-grid-jump" data-p-grid-jump="l:' + c.kind + ':' + c.li + '"><i class="p-grid-sw" style="background:' + K[c.kind].col + '"></i><span>' + esc(c.name) + '</span><small>' + c.kind + ' kV · ' + c.n + ' mapped section' + (c.n === 1 ? '' : 's') + '</small></button></li>'; }).join('');
    }
    stt.textContent = msg; ol.innerHTML = html;
  }

  // ---- S15 nearest
  function nearest(lat, lon, n, minKv) {
    if (!SB) return []; var S = SB, cand = [], kx = Math.cos(lat * rad);
    for (var i = 0; i < S.n; i++) { if (minKv && S.cls[i] < minKv) continue; var dx = (S.lon[i] - lon) * kx, dy = S.lat[i] - lat; cand.push([dx * dx + dy * dy, i]); }
    cand.sort(function (a, b) { return a[0] - b[0]; });
    return cand.slice(0, n || 10).map(function (c) {
      var i = c[1], d = P.dist(lat, lon, S.lat[i], S.lon[i]);
      return { i: i, name: S.name[i], operator: S.op[i], kv: S.unk[i] ? null : S.cls[i], voltage: S.volt[i], lat: S.lat[i], lon: S.lon[i], d: d, brg: bearing(lat, lon, S.lat[i], S.lon[i]) };
    }).sort(function (a, b) { return a.d - b.d; });
  }
  // ---- S17 HUD: legend only (the nearest asset is core #h-near's one read-out, DUPLICATES.md)
  var lastHud = 0;
  function legend() {
    return ORDER.filter(function (k) { return on[k]; }).map(function (k) { return '<i class="p-grid-sw' + (k === 'subs' ? ' p-grid-sq' : '') + '" style="background:' + K[k].col + '" title="' + esc(K[k].title) + '"></i>' + (k === 'subs' ? 'sub' : k); }).join(' ');
  }
  function hudTick() {
    var now = performance.now(); if (now - lastHud < 500 || !P.camLL) return; lastHud = now;
    var lg = legend();
    P.hud('status:grid', lg ? '<span class="p-grid-hud"><span class="p-grid-leg">' + lg + '</span></span>' : '');
  }

  // ---- events for other modules (W07 vicinity, W09 nav): no extra globals
  P.on('grid:query', function (d) {
    if (!d || typeof d.reply !== 'function') return;
    // query contract v2: optional radius in metres (d.radiusM / d.maxM); failures reply with meta.state 'error'
    var n = d.n || 10, rM = +d.radiusM || +d.maxM || 0;
    load('subs').then(function () {
      var got = nearest(d.lat, d.lon, n, d.minKv || 0);
      var list = got.filter(function (o) { return !rM || o.d <= rM; });
      d.reply(list.map(function (o) { return { name: o.name, operator: o.operator, kv: o.kv, voltage: o.voltage, lat: o.lat, lon: o.lon, d: o.d }; }), { loaded: true, state: 'ok', capped: got.length >= n && list.length === got.length, radiusM: rM });
    }, function (e) { d.reply([], { loaded: false, state: 'error', error: String(e && e.message || e) }); });
  });

  // ---- seen sections for the pylon module (N4, pilot-pylons.js): for each section PILOT.seen calls 'seen' whose drawn
  // points are the source way's own nodes, its voltage and its mapped points. Points, not towers: a vertex is a line point.
  function seenPoints(kind, box) {
    var Lk = LN[kind], out = []; if (!Lk || !P.lines3d) return out;
    Lk.lines.forEach(function (L, li) {
      if (!P.lines3d.towerOK(L.pl)) return;
      if (box) { var hit = false, ll = Lk.ll; for (var i = L.s * 2, e = (L.s + L.n) * 2; i < e && !hit; i += 2) hit = ll[i] >= box.s && ll[i] <= box.n && ll[i + 1] >= box.w && ll[i + 1] <= box.e; if (!hit) return; }
      out.push({ id: 'grid-' + kind + '-' + li, kind: kind, kv: +kind, name: L.name, seen: 'seen', ends: L.ends | 0, pts: Lk.ll.subarray(L.s * 2, (L.s + L.n) * 2) });   // the view is made only for a section in the box
    });
    return out;
  }
  // pilot-lines3d.js loads after this module, so attach once data is packed (packLines calls this)
  function attachLines() { if (P.lines3d && P.lines3d.attachLines) P.lines3d.attachLines({ seenPoints: seenPoints, on: function (k) { return !!on[k]; } }); }

  // ---- wire up
  P.addLayer(lineLayer); P.addLayer(subLayer);
  body = P.panel('grid', panelHtml(), { title: 'Grid', icon: 'kV' });
  if (body) { bindPanel(); renderToggles(); }
  P.onFrame(hudTick);
  function start() {
    if (P.setLayerVisible) { P.setLayerVisible('grid', ['400', '275', '132', '66'].some(function (x) { return on[x]; })); P.setLayerVisible('grid-subs', !!on.subs); }
    if (P.offline) { ORDER.forEach(function (k) { if (on[k]) st[k].state = 'offline'; }); renderToggles(); return; }
    var go = function () { ORDER.forEach(function (k) { if (on[k]) load(k).catch(function () {}); }); };
    if (W.requestIdleCallback) W.requestIdleCallback(go, { timeout: 2500 }); else setTimeout(go, 1200);
  }
  if (P.ready) P.ready(start); else start();
  // DATA-1: the core 'all hosts failed' message has one Retry; it reloads every switched-on layer that failed
  function retryFailed() { if (P.offline) return; ORDER.forEach(function (k) { if (on[k] && st[k].state === 'failed') load(k, true).catch(function () {}); }); }
  if (P.on) P.on('data:retry', retryFailed);
  W.addEventListener('online', retryFailed);   // the network came back: ask once, at once
  // test hooks (on the layer objects, not globals)
  lineLayer._api = { src: src, load: load, nearest: nearest, findSubs: findSubs, findLines: findLines, jumpLine: jumpLine, setOn: setOn, state: st, on: on,
                     subs: function () { return SB; }, lines: function (k) { return LN[k]; }, col: function (k) { return K[k] ? K[k].col : null; }, rowNote: true, endSub: endSub, lineCard: lineCard, subCard: subCard, kvText: kvText };
})();
