/* Pilot module "budget" (Grid Highway lane PERF, GOVERNOR-47; v2 SV-5 / WP14): the phone budget for Highway mode, enforced.
   v2 (owner addenda 2 and 3): the whole network is drawn at every height, aggregated, never hidden. 400 / 275 kV are full
   strokes from the shared pool; 132 / 66 kV are ONE thin stroke (no glow) from a reserve plus what the pool has left;
   all ~5,800 substations and the DNO secondaries are aggregated points in one draw pass with no count cap (screen-binned),
   and the marker cap (caps(v).nodes) applies only to beacons, rings and labels. See caps(v).aggregate and BUDGET.md.
   One table of caps by level of detail (v.lod 0..5, ZOOMOUT thresholds: 4 = 25 km+, 5 = 150 km+) with a JUMP
   overlay while a long flight is under way and a QUALITY step chosen by a frame-time governor.

   PILOT.budget = {
     caps(v)            the caps for this frame: {lod, jump, q, seg, labels, nodes, kinds, subsMin, snapM, ukpn, repdMinMW,
                        repdMax, towers, glow, bloom, flow, dpr, thin, thinSeg, thinSnapM, thinPx, thinAlpha, aggregate};
                        same object for every call in one frame.
                        kinds = full-stroke voltages; thin = voltages drawn as one thin stroke (kinds + thin = all four
                        at every lod); nodes / subsMin = beacon, ring and label markers only;
                        aggregate = {subs, subsPx, subsBinPx, unknownCol, sec, secPx, secBinPx, secMax, glowCellPx, passes}
                        for the aggregated substation and secondary passes (CAPS.md lists every value)
     takeThin(id, want) segments for a thin 132 / 66 kV stroke: the thin reserve first, then what the shared pool has left
     take(id, want)     segments a layer may draw this frame from ONE shared pool (all line layers together); returns
                        the granted count (0 when spent). Layers draw the highest voltages first, so a spent pool drops
                        66 kV, then 132 kV, never 400 kV.
     labelCap(v)        phone/desktop label cap for this frame (core flushLabels consults it when present)
     snap(lines, m)     vertex-cluster simplification for the country-wide view: [[lat,lon,...]...] -> Float32Array of
                        unique segments [la1,lo1,la2,lo2,...] on an m-metre grid (keeps connectivity, merges parallel
                        circuits; 400+275 kV GB: 4,827 segments at 2.5 km, 2,378 at 5 km)
     snapFor(v)         the snap grid in metres for this view (0 = use the full or 450 m geometry)
     allow(kind)        lazy-load gate: 'ukpn' | 'repd' | 'graph' | '132' | '66' -> true when a load may start now
                        (after the first paint, never during a jump; v2: 132 / 66 kV at ANY height)
     held()             URLs waiting at the gate (test/readout)
     stats()            {frames, workP50, workP95, workMax, q, dpr, seg:{want, given}, labels, held, released, log}
     TIERS, JUMP, QUALITY   the numbers (BUDGET.md explains them)
   }
   Enforcement without editing every module:
   - draw wrapper: layers listed in RULES skip themselves at the levels / during jumps where they are over budget
     (e.g. UKPN points never above lod 2, tower lattices and REPD never during a jump).
   - fetch gate: PILOT.data.fetchJSON and window.fetch hold requests for the UKPN archive, the REPD registry, the
     132 / 66 kV files and the network graph while a jump flies and during the first paint, and release them 600 ms
     after arrival (in an idle callback), so no multi-MB parse lands in the middle of a hyperjump. v2: 132 / 66 kV are
     released after the first paint at any height (they are drawn at every lod), no longer held until lod 3.
   - governor: work time per frame (the core frame callback, timed to the end of its microtask checkpoint) as an EMA
     and a 2 s window; step down one quality level when the window p90 is over 28 ms, up when under 14 ms for 4 s;
     quality sets the canvas pixel ratio cap (PILOT.dprCap, read by core resize) and the effect switches.
   Honest scope: this measures the page's own work on the device it runs on; it is not a claim about any phone model.
   No globals besides window.PILOT. Licence: as the theme (Apache-2.0). */
(function () {
  'use strict';
  var W = window, P = W.PILOT;
  if (!P) return;
  if (P.budget) return;
  if (P.module) P.module('budget', { version: '2', owner: 'HWY-PERF' });

  // ------------------------------------------------------------------ the numbers (BUDGET.md)
  // seg: shared segment pool per frame (all line layers: grid, dark glow, highway catenary, route);
  // labels: [phone, desktop]; nodes: substation / beacon markers; subsMin: lowest kV class drawn as a node;
  // snapM: country-wide geometry grid (0 = mapped or 450 m coarse); repd: min MW and count; ukpn: 'points'|'cells'|false.
  // v2: kinds = full strokes, thin = one thin stroke (thinSeg reserve, then the pool's remainder); kinds + thin is all
  // four voltages at every lod (addendum 2: 132 / 66 kV first-class). thinSnapM: country-wide grid for the thin lines
  // (GB 132+66 kV: 3,027 segments at 5 km, 1,382 at 10 km; atlas-v9, counted by vertex snap).
  // ukpn: the DETAILED secondaries layer ('points' | 'cells' | false); the regional / national cloud is aggregate.sec.
  // agg: substations (all classes, unknown voltage neutral grey) and secondaries as screen-binned points, one pass each.
  //   subsPx / secPx: point size in CSS px; *BinPx: one point per screen cell of that size (0 = no binning);
  //   sec: 'dots' (2 px, close range) | 'points' (1-2 px cloud) | 'glow' (density glow cells of glowCellPx);
  //   secMax: points (or glow cells) drawn after binning, a DRAW cap, never a data count.
  var TIERS = [
    { lod: 0, name: 'street',   seg: 4000, labels: [8, 22], nodes: 600, subsMin: 33,  kinds: ['400', '275', '132', '66'], thin: [],           thinSeg: 0,    snapM: 0,    thinSnapM: 0,     ukpn: 'points', repdMinMW: 0,   repdMax: 800, towers: true,
      agg: { subsPx: 3,   subsBinPx: 0, sec: 'dots',   secPx: 2,   secBinPx: 0, secMax: 6000,  glowCellPx: 0 } },
    { lod: 1, name: 'local',    seg: 4000, labels: [6, 16], nodes: 500, subsMin: 66,  kinds: ['400', '275', '132', '66'], thin: [],           thinSeg: 0,    snapM: 0,    thinSnapM: 0,     ukpn: 'points', repdMinMW: 0,   repdMax: 800, towers: true,
      agg: { subsPx: 2.5, subsBinPx: 0, sec: 'dots',   secPx: 2,   secBinPx: 2, secMax: 8000,  glowCellPx: 0 } },
    { lod: 2, name: 'district', seg: 3500, labels: [5, 12], nodes: 400, subsMin: 132, kinds: ['400', '275', '132'],       thin: ['66'],       thinSeg: 1000, snapM: 0,    thinSnapM: 0,     ukpn: 'cells',  repdMinMW: 5,   repdMax: 600, towers: false,
      agg: { subsPx: 2,   subsBinPx: 2, sec: 'points', secPx: 1.5, secBinPx: 2, secMax: 12000, glowCellPx: 0 } },
    { lod: 3, name: 'county',   seg: 3000, labels: [4, 10], nodes: 300, subsMin: 275, kinds: ['400', '275', '132'],       thin: ['66'],       thinSeg: 1000, snapM: 0,    thinSnapM: 0,     ukpn: false,    repdMinMW: 20,  repdMax: 400, towers: false,
      agg: { subsPx: 1.5, subsBinPx: 2, sec: 'points', secPx: 1,   secBinPx: 2, secMax: 16000, glowCellPx: 0 } },
    { lod: 4, name: 'region',   seg: 2500, labels: [4, 10], nodes: 250, subsMin: 275, kinds: ['400', '275'],              thin: ['132', '66'], thinSeg: 1500, snapM: 1000, thinSnapM: 5000,  ukpn: false,    repdMinMW: 50,  repdMax: 250, towers: false,
      agg: { subsPx: 1.5, subsBinPx: 2, sec: 'points', secPx: 1,   secBinPx: 2, secMax: 20000, glowCellPx: 0 } },
    { lod: 5, name: 'national', seg: 2500, labels: [3, 8],  nodes: 150, subsMin: 400, kinds: ['400', '275'],              thin: ['132', '66'], thinSeg: 1500, snapM: 2500, thinSnapM: 10000, ukpn: false,    repdMinMW: 100, repdMax: 120, towers: false,
      agg: { subsPx: 1,   subsBinPx: 2, sec: 'glow',   secPx: 1,   secBinPx: 2, secMax: 3000,  glowCellPx: 6 } }
  ];
  var THIN = { px: 1, alpha: 0.5, glow: false };          // one thin stroke, GridAtlas colours at low alpha, never a glow
  var UNKNOWN_COL = '#8a8f98';                            // substations of unknown voltage class: neutral grey
  var NATIONAL_FAR_M = 400000, NATIONAL_FAR_SNAP = 5000;   // above 400 km the 5 km grid (2,378 segments for all GB 400+275)
  // during a jump (a flight longer than JUMP_KM): transmission only, the target label only, no UKPN / REPD / towers
  // v2: the network stays alive during a jump (addendum 2): 132 / 66 kV thin from a small reserve, substations as points,
  // secondaries as a density glow; labels, REPD, towers and the detailed UKPN layer stay off.
  var JUMP = { seg: 1500, labels: [1, 2], nodes: 80, subsMin: 400, kinds: ['400', '275'], thin: ['132', '66'], thinSeg: 600, ukpn: false, repdMax: 0, towers: false, glow: true, bloom: false, flow: false,
               agg: { subsPx: 1, subsBinPx: 3, sec: 'glow', secPx: 1, secBinPx: 3, secMax: 1500, glowCellPx: 8 } };
  var JUMP_KM = 2;
  // quality: q0 full, q1 no bloom + dpr 1.5, q2 no flow dots + dpr 1.25 + segments x0.75, q3 single pass + dpr 1 + x0.5
  // aggK scales secMax (the aggregated cloud) with quality; substation points are never capped
  var QUALITY = [
    { dpr: 2,    segK: 1,    glow: true,  bloom: true,  flow: true,  labelsK: 0,  aggK: 1 },
    { dpr: 1.5,  segK: 1,    glow: true,  bloom: false, flow: true,  labelsK: 0,  aggK: 1 },
    { dpr: 1.25, segK: 0.75, glow: true,  bloom: false, flow: false, labelsK: 0,  aggK: 0.75 },
    { dpr: 1,    segK: 0.5,  glow: false, bloom: false, flow: false, labelsK: -1, aggK: 0.5 }
  ];
  var TARGET_MS = 28, ROOMY_MS = 14, DOWN_AFTER_MS = 2000, UP_AFTER_MS = 4000, RESIZE_GAP_MS = 2000;
  // layers that skip themselves (draw wrapper): maxLod = highest lod they draw at, jump = draw during a jump
  var RULES = {
    ukpn: { maxLod: 2, jump: false }, repd: { jump: false }, places: { jump: false }, vicinity: { jump: false },
    lightning: { jump: false }, 'lightning-cells': { jump: false }, 'darkfx-flash': { jump: false }, subfind: { jump: false }
  };
  // fetch gate: [kind, pattern]
  var GATED = [
    ['ukpn', /ukpn-secondary-site-transformers\.zip/], ['repd', /repd_browser_registry_[0-9]+\.json/],
    ['132', /grid_132kv\.geojson/], ['66', /grid_66kv\.geojson/], ['graph', /(^|\/)(pilot-)?graph\.json(\?|$)/]
  ];
  var BOOT_HOLD_MS = 1500, ARRIVE_GAP_MS = 600;

  // ------------------------------------------------------------------ state
  var S = { jump: false, jumpAt: 0, arriveAt: 0, bootAt: Date.now(), ready: false, paintedAt: 0, lod: 0, thinPool: 0, thinGiven: 0, q: 0, qAt: 0, slowMs: 0, roomyMs: 0,
            frameKey: -1, caps: null, pool: 0, want: 0, given: 0, work: [], ema: 0, frames: 0, lastResize: 0,
            held: [], released: [], log: [], phone: true };
  function now() { return W.performance ? performance.now() : Date.now(); }
  function phone(v) { var w = (v && v.w) || W.innerWidth, h = (v && v.h) || W.innerHeight; return Math.min(w, h) < 600; }

  function tierOf(v) { var l = v && v.lod != null ? +v.lod : 0; return TIERS[Math.max(0, Math.min(5, l | 0))]; }
  function snapFor(v) {
    var t = tierOf(v); if (!t.snapM) return 0;
    var agl = v && v.cam ? +v.cam.agl : 0;
    return t.lod >= 5 && agl >= NATIONAL_FAR_M ? NATIONAL_FAR_SNAP : t.snapM;
  }
  function thinSnapFor(v) { return tierOf(v).thinSnapM; }
  function aggregate(t, j, q) {
    var a = j ? JUMP.agg : t.agg;
    return { subs: 'points', subsPx: a.subsPx, subsBinPx: a.subsBinPx, subsMinKv: 0, unknownCol: UNKNOWN_COL,
             sec: a.sec, secPx: a.secPx, secBinPx: a.secBinPx, secMax: Math.round(a.secMax * q.aggK), glowCellPx: a.glowCellPx, passes: 1 };
  }
  function caps(v) {
    var key = S.frames, t = tierOf(v);
    if (S.caps && S.frameKey === key && S.caps.lod === t.lod) return S.caps;
    var fresh = S.frameKey !== key;
    var q = QUALITY[S.q], j = S.jump, ph = phone(v) ? 0 : 1;
    var c = {
      lod: t.lod, tier: t.name, jump: j, q: S.q,
      seg: Math.round((j ? Math.min(JUMP.seg, t.seg) : t.seg) * q.segK),
      labels: Math.max(1, (j ? JUMP.labels[ph] : t.labels[ph]) + q.labelsK),
      nodes: j ? Math.min(JUMP.nodes, t.nodes) : t.nodes,
      subsMin: j ? Math.max(JUMP.subsMin, t.subsMin) : t.subsMin,
      kinds: j ? JUMP.kinds.filter(function (k) { return t.kinds.indexOf(k) >= 0; }) : t.kinds.slice(),
      snapM: snapFor(v), ukpn: j ? false : t.ukpn, repdMinMW: t.repdMinMW, repdMax: j ? 0 : t.repdMax, towers: !j && t.towers,
      glow: q.glow && (!j || JUMP.glow), bloom: q.bloom && !j, flow: q.flow && !j, dpr: q.dpr,
      thin: j ? ['400', '275', '132', '66'].filter(function (k) { return JUMP.kinds.indexOf(k) < 0 && (t.kinds.indexOf(k) >= 0 || t.thin.indexOf(k) >= 0); }) : t.thin.slice(),
      thinSeg: Math.round((j ? Math.min(JUMP.thinSeg, t.thinSeg || JUMP.thinSeg) : t.thinSeg) * q.segK),
      thinSnapM: thinSnapFor(v), thinPx: THIN.px, thinAlpha: THIN.alpha, thinGlow: THIN.glow,
      aggregate: aggregate(t, j, q)
    };
    // a second view in the same frame (another lod) gets its own caps; the pools are filled once per frame
    S.caps = c; S.frameKey = key; if (fresh) { S.pool = c.seg; S.thinPool = c.thinSeg; } return c;
  }
  function take(id, want) {
    want = Math.max(0, +want || 0); if (!S.caps) caps(lastView);
    var g = Math.min(want, S.pool); S.pool -= g; S.want += want; S.given += g; S.fGiven += g; return g;
  }
  function takeThin(id, want) {
    want = Math.max(0, +want || 0); if (!S.caps) caps(lastView);
    var a = Math.min(want, S.thinPool); S.thinPool -= a;
    var b = Math.min(want - a, S.pool); S.pool -= b;
    S.want += want; S.given += a + b; S.thinGiven += a + b; S.fThin += a + b; return a + b;
  }
  function labelCap(v) { return caps(v).labels; }

  // ------------------------------------------------------------------ country-wide geometry
  // lines: array of flat [lat, lon, lat, lon, ...] arrays (or [[lon, lat], ...] GeoJSON coordinates with o.geojson)
  function snap(lines, m, o) {
    o = o || {}; m = Math.max(50, +m || 2500);
    var ky = 111320, lat0 = o.lat0 != null ? o.lat0 : 54, kx = ky * Math.cos(lat0 * Math.PI / 180), seen = new Set(), out = [];
    var cell = function (la, lo) { return [Math.round(lo * kx / m), Math.round(la * ky / m)]; };
    for (var i = 0; i < lines.length; i++) {
      var L = lines[i], prev = null, n = o.geojson ? L.length : L.length / 2;
      for (var k = 0; k < n; k++) {
        var la = o.geojson ? L[k][1] : L[k * 2], lo = o.geojson ? L[k][0] : L[k * 2 + 1], c = cell(la, lo);
        if (prev && (c[0] !== prev[0] || c[1] !== prev[1])) {
          var a = prev[0] + ',' + prev[1], b = c[0] + ',' + c[1], key = a < b ? a + '|' + b : b + '|' + a;
          if (!seen.has(key)) { seen.add(key); out.push(prev[1] * m / ky, prev[0] * m / kx, c[1] * m / ky, c[0] * m / kx); }
        }
        prev = c;
      }
    }
    return new Float32Array(out);
  }

  // ------------------------------------------------------------------ jump tracking
  function startJump(info) {
    var c = P.camLL ? P.camLL() : null, dkm = 0;
    if (c && info && isFinite(info.lat) && isFinite(info.lon)) dkm = (P.dist ? P.dist(c.lat, c.lon, info.lat, info.lon) : 0) / 1000;
    if (dkm > JUMP_KM || (info && /hyper|jump|overview|navigate/.test(String(info.source || '')))) { S.jump = true; S.jumpAt = now(); S.caps = null; }
  }
  function endJump() { if (!S.jump) return; S.jump = false; S.arriveAt = now(); S.caps = null; scheduleRelease(); }

  // ------------------------------------------------------------------ fetch gate
  function kindOf(url) { url = String(url && url.url || url || ''); for (var i = 0; i < GATED.length; i++) if (GATED[i][1].test(url)) return GATED[i][0]; return null; }
  function allow(kind) {
    var t = now();
    if (S.jump) return false;
    if (t - S.arriveAt < ARRIVE_GAP_MS) return false;
    if (!S.ready || Date.now() - S.bootAt < BOOT_HOLD_MS) return false;
    if (!S.paintedAt) return false;                    // v2: after the first painted frame, at any height (132 / 66 kV too)
    return true;
  }
  function gate(kind, url, start) {
    if (!kind || allow(kind)) return start();
    return new Promise(function (res, rej) {
      S.held.push({ kind: kind, url: String(url && url.url || url), at: Date.now(), go: function () { start().then(res, rej); } });
      S.log.push(['hold', kind, Math.round(now())]); scheduleRelease();
    });
  }
  var relT = 0;
  function scheduleRelease() {
    clearTimeout(relT);
    relT = setTimeout(function () {
      var go = [], keep = [];
      S.held.forEach(function (h) { (allow(h.kind) ? go : keep).push(h); });
      S.held = keep;
      if (go.length) {
        var run = function () { go.forEach(function (h) { S.released.push({ kind: h.kind, url: h.url, waited: Date.now() - h.at }); S.log.push(['release', h.kind, Math.round(now())]); h.go(); }); };
        if (W.requestIdleCallback) W.requestIdleCallback(run, { timeout: 1000 }); else run();
      }
      if (keep.length) scheduleRelease();
    }, ARRIVE_GAP_MS + 50);
  }
  if (P.data && P.data.fetchJSON) {
    var fj = P.data.fetchJSON, ft = P.data.fetchText;
    P.data.fetchJSON = function (url, o) { var k = kindOf(url); return k ? gate(k, url, function () { return fj.call(P.data, url, o); }) : fj.call(P.data, url, o); };
    if (ft) P.data.fetchText = function (url, o) { var k = kindOf(url); return k ? gate(k, url, function () { return ft.call(P.data, url, o); }) : ft.call(P.data, url, o); };
  }
  if (W.fetch) {
    var wf = W.fetch;
    W.fetch = function (input, init) { var k = kindOf(input); return k ? gate(k, input, function () { return wf.call(W, input, init); }) : wf.call(W, input, init); };
  }

  // ------------------------------------------------------------------ draw wrapper (rules)
  function wrap(l) {
    if (!l || l._budgetWrapped || !l.draw || !RULES[l.id]) return l;
    var r = RULES[l.id], d = l.draw;
    l.draw = function (g, v, t) {
      if (S.jump && r.jump === false) return;
      if (r.maxLod != null && v && v.lod > r.maxLod) return;
      return d.call(this, g, v, t);
    };
    l._budgetWrapped = true; return l;
  }
  if (P.layers) P.layers().forEach(wrap);
  if (P.addLayer) { var al = P.addLayer; P.addLayer = function (l) { return al.call(P, wrap(l)); }; }

  // ------------------------------------------------------------------ governor (frame work time)
  var lastView = null, t0 = 0;
  function pct(a, p) { if (!a.length) return 0; var s = a.slice().sort(function (x, y) { return x - y; }); return s[Math.min(s.length - 1, Math.floor(s.length * p))]; }
  function setQ(q) {
    q = Math.max(0, Math.min(QUALITY.length - 1, q)); if (q === S.q) return;
    S.q = q; S.qAt = now(); S.caps = null; S.slowMs = S.roomyMs = 0;
    var cap = Math.min(QUALITY[q].dpr, 2);
    if (P.dprCap !== cap && now() - S.lastResize > RESIZE_GAP_MS) { P.dprCap = cap; S.lastResize = now(); try { W.dispatchEvent(new Event('resize')); } catch (e) { /* old browser */ } }
    if (P.emit) P.emit('budget:quality', { q: q, dpr: cap });
  }
  function endFrame(dt) {
    var w = now() - t0; S.ema = S.ema ? S.ema * 0.9 + w * 0.1 : w;
    S.work.push(w); if (S.work.length > 240) S.work.shift();
    var win = S.work.slice(-Math.max(10, Math.round(2 / Math.max(0.008, dt || 0.016)))), p90 = pct(win, 0.9), ms = (dt || 0.016) * 1000;
    if (p90 > TARGET_MS) { S.slowMs += ms; S.roomyMs = 0; if (S.slowMs > DOWN_AFTER_MS) setQ(S.q + 1); }
    else if (p90 < ROOMY_MS) { S.roomyMs += ms; S.slowMs = 0; if (S.roomyMs > UP_AFTER_MS) setQ(S.q - 1); }
    else { S.slowMs = Math.max(0, S.slowMs - ms); }
  }
  if (P.on) {
    P.on('frame', function (d) {
      t0 = now(); S.frames++; S.pool = 0; S.thinPool = 0; S.fGiven = 0; S.fThin = 0; S.caps = null;
      var dt = d && d.dt;
      Promise.resolve().then(function () { endFrame(dt); });   // runs after the core frame callback returns
    });
    P.on('depart', startJump);
    P.on('arrive', endJump);
    P.on('steer:cancel', endJump);
    P.on('ready', function () { S.ready = true; scheduleRelease(); });
  }
  if (P.ready) P.ready(function () { S.ready = true; scheduleRelease(); });
  // the view each frame (caps need it): a zero-cost layer at the very front, so every later layer sees fresh caps
  if (P.addLayer) P.addLayer({ id: 'budget', title: 'Phone budget (no drawing)', order: -1000, visible: true, wide: true, maxLod: 9,
    draw: function (g, v) {
      lastView = v; S.lod = v && v.lod != null ? v.lod : 0; caps(v);
      if (!S.paintedAt && S.ready) { S.paintedAt = now(); S.log.push(['paint', Math.round(S.paintedAt)]); scheduleRelease(); }
      if (S.jump && P.debug && S.frames % 15 === 0) { var dbg = P.debug(); if (!dbg.flight) endJump(); }   // a cancelled flight sends no 'arrive'
    } });
  // start at q1 on small, dense screens: dpr 1.5 is the phone default (390x844 @3x would be 1170x2532 otherwise)
  if (Math.min(W.innerWidth, W.innerHeight) < 600 && (W.devicePixelRatio || 1) > 1.5) { S.q = 1; P.dprCap = 1.5; }

  // ------------------------------------------------------------------ stats (extensible)
  var EXTRA = {
    // core stage timings in ms when the core reports them (PILOT.debug().core = {ground, sky, labels, hud, slots, total})
    core: function () { var d = P.debug ? P.debug() : null; return d && d.core ? d.core : 'not run'; }
  };
  function stats() {
    var o = { frames: S.frames, workP50: +pct(S.work, 0.5).toFixed(2), workP95: +pct(S.work, 0.95).toFixed(2), workMax: +Math.max.apply(null, S.work.concat([0])).toFixed(2),
              ema: +S.ema.toFixed(2), q: S.q, dpr: P.dprCap || null, lod: S.lod, jump: S.jump, seg: { want: S.want, given: S.given, thin: S.thinGiven },
              held: S.held.length, released: S.released.slice(), log: S.log.slice(-40) };
    Object.keys(EXTRA).forEach(function (k) { var v; try { v = EXTRA[k](); } catch (e) { v = 'not run'; } o[k] = v == null ? 'not run' : v; });
    return o;
  }
  // one plain line for testers: this page's own work on this device; no device model is claimed
  function report() {
    var s = stats(), c = s.core && typeof s.core === 'object' ? s.core : null, top = [];
    try { top = (P.debug().layers || []).filter(function (l) { return l.ms > 0; }).sort(function (a, b) { return b.ms - a.ms; }).slice(0, 3).map(function (l) { return l.id + ' ' + (+l.ms).toFixed(1); }); } catch (e) { /* no debug */ }
    return 'frame work p50 ' + s.workP50 + ' ms, p95 ' + s.workP95 + ' ms; quality q' + s.q + '; pixel ratio ' + (s.dpr || 'unknown') +
      '; ground ' + (c && c.ground != null ? (+c.ground).toFixed(1) + ' ms' : 'not timed') + '; top layers ' + (top.join(', ') || 'unknown') +
      '; screen ' + W.innerWidth + 'x' + W.innerHeight;
  }

  P.budget = {
    version: '2', TIERS: TIERS, JUMP: JUMP, QUALITY: QUALITY, RULES: RULES, THIN: THIN, UNKNOWN_COL: UNKNOWN_COL,
    caps: function (v) { return caps(v || lastView); }, take: take, takeThin: takeThin, labelCap: labelCap, snap: snap,
    snapFor: function (v) { return snapFor(v || lastView); }, thinSnapFor: function (v) { return thinSnapFor(v || lastView); },
    painted: function () { return !!S.paintedAt; },
    allow: allow, held: function () { return S.held.map(function (h) { return { kind: h.kind, url: h.url }; }); },
    jumping: function () { return S.jump; }, frameGiven: function () { return S.fGiven || 0; }, frameThin: function () { return S.fThin || 0; }, quality: function (q) { if (q != null) setQ(+q); return S.q; },
    stats: stats, report: report,
    // extension point (review R4 / B07): statsExtra(name, fn) adds stats()[name] = fn() on every call; a throwing or
    // missing source reads 'not run', never 0
    statsExtra: function (name, fn) { if (name && typeof fn === 'function') EXTRA[name] = fn; return Object.keys(EXTRA); },
    _reset: function () { S.work = []; S.want = S.given = S.thinGiven = 0; S.log = []; S.released = []; }
  };
})();
