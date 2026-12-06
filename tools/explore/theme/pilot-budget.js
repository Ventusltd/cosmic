/* Pilot module "budget" (Grid Highway lane PERF, GOVERNOR-47): the phone budget for Highway mode, enforced.
   One table of caps by level of detail (v.lod 0..5, ZOOMOUT thresholds: 4 = 25 km+, 5 = 150 km+) with a JUMP
   overlay while a long flight is under way and a QUALITY step chosen by a frame-time governor.

   PILOT.budget = {
     caps(v)            the caps for this frame: {lod, jump, q, seg, labels, nodes, kinds, subsMin, snapM, ukpn, repdMinMW,
                        repdMax, towers, glow, bloom, flow, dpr}; same object for every call in one frame
     take(id, want)     segments a layer may draw this frame from ONE shared pool (all line layers together); returns
                        the granted count (0 when spent). Layers draw the highest voltages first, so a spent pool drops
                        66 kV, then 132 kV, never 400 kV.
     labelCap(v)        phone/desktop label cap for this frame (core flushLabels consults it when present)
     snap(lines, m)     vertex-cluster simplification for the country-wide view: [[lat,lon,...]...] -> Float32Array of
                        unique segments [la1,lo1,la2,lo2,...] on an m-metre grid (keeps connectivity, merges parallel
                        circuits; 400+275 kV GB: 4,827 segments at 2.5 km, 2,378 at 5 km)
     snapFor(v)         the snap grid in metres for this view (0 = use the full or 450 m geometry)
     allow(kind)        lazy-load gate: 'ukpn' | 'repd' | 'graph' | '132' | '66' -> true when a load may start now
     held()             URLs waiting at the gate (test/readout)
     stats()            {frames, workP50, workP95, workMax, q, dpr, seg:{want, given}, labels, held, released, log}
     TIERS, JUMP, QUALITY   the numbers (BUDGET.md explains them)
   }
   Enforcement without editing every module:
   - draw wrapper: layers listed in RULES skip themselves at the levels / during jumps where they are over budget
     (e.g. UKPN points never above lod 2, tower lattices and REPD never during a jump).
   - fetch gate: PILOT.data.fetchJSON and window.fetch hold requests for the UKPN archive, the REPD registry, the
     132 / 66 kV files and the network graph while a jump flies and during the first paint, and release them 600 ms
     after arrival (in an idle callback), so no multi-MB parse lands in the middle of a hyperjump. 132 / 66 kV also
     wait until the view is at lod 3 or lower (they are not drawn above it).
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
  if (P.module) P.module('budget', { version: '1', owner: 'HWY-PERF' });

  // ------------------------------------------------------------------ the numbers (BUDGET.md)
  // seg: shared segment pool per frame (all line layers: grid, dark glow, highway catenary, route);
  // labels: [phone, desktop]; nodes: substation / beacon markers; subsMin: lowest kV class drawn as a node;
  // snapM: country-wide geometry grid (0 = mapped or 450 m coarse); repd: min MW and count; ukpn: 'points'|'cells'|false.
  var TIERS = [
    { lod: 0, name: 'street',   seg: 4000, labels: [8, 22], nodes: 600, subsMin: 33,  kinds: ['400', '275', '132', '66'], snapM: 0,    ukpn: 'points', repdMinMW: 0,   repdMax: 800, towers: true },
    { lod: 1, name: 'local',    seg: 4000, labels: [6, 16], nodes: 500, subsMin: 66,  kinds: ['400', '275', '132', '66'], snapM: 0,    ukpn: 'points', repdMinMW: 0,   repdMax: 800, towers: true },
    { lod: 2, name: 'district', seg: 3500, labels: [5, 12], nodes: 400, subsMin: 132, kinds: ['400', '275', '132'],       snapM: 0,    ukpn: 'cells',  repdMinMW: 5,   repdMax: 600, towers: false },
    { lod: 3, name: 'county',   seg: 3000, labels: [4, 10], nodes: 300, subsMin: 275, kinds: ['400', '275', '132'],       snapM: 0,    ukpn: false,    repdMinMW: 20,  repdMax: 400, towers: false },
    { lod: 4, name: 'region',   seg: 2500, labels: [4, 10], nodes: 250, subsMin: 275, kinds: ['400', '275'],              snapM: 1000, ukpn: false,    repdMinMW: 50,  repdMax: 250, towers: false },
    { lod: 5, name: 'national', seg: 2500, labels: [3, 8],  nodes: 150, subsMin: 400, kinds: ['400', '275'],              snapM: 2500, ukpn: false,    repdMinMW: 100, repdMax: 120, towers: false }
  ];
  var NATIONAL_FAR_M = 400000, NATIONAL_FAR_SNAP = 5000;   // above 400 km the 5 km grid (2,378 segments for all GB 400+275)
  // during a jump (a flight longer than JUMP_KM): transmission only, the target label only, no UKPN / REPD / towers
  var JUMP = { seg: 1500, labels: [1, 2], nodes: 80, subsMin: 400, kinds: ['400', '275'], ukpn: false, repdMax: 0, towers: false, glow: true, bloom: false, flow: false };
  var JUMP_KM = 2;
  // quality: q0 full, q1 no bloom + dpr 1.5, q2 no flow dots + dpr 1.25 + segments x0.75, q3 single pass + dpr 1 + x0.5
  var QUALITY = [
    { dpr: 2,    segK: 1,    glow: true,  bloom: true,  flow: true,  labelsK: 0 },
    { dpr: 1.5,  segK: 1,    glow: true,  bloom: false, flow: true,  labelsK: 0 },
    { dpr: 1.25, segK: 0.75, glow: true,  bloom: false, flow: false, labelsK: 0 },
    { dpr: 1,    segK: 0.5,  glow: false, bloom: false, flow: false, labelsK: -1 }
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
  var S = { jump: false, jumpAt: 0, arriveAt: 0, bootAt: Date.now(), ready: false, lod: 0, q: 0, qAt: 0, slowMs: 0, roomyMs: 0,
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
  function caps(v) {
    var key = S.frames;
    if (S.caps && S.frameKey === key) return S.caps;
    var t = tierOf(v), q = QUALITY[S.q], j = S.jump, ph = phone(v) ? 0 : 1;
    var c = {
      lod: t.lod, tier: t.name, jump: j, q: S.q,
      seg: Math.round((j ? Math.min(JUMP.seg, t.seg) : t.seg) * q.segK),
      labels: Math.max(1, (j ? JUMP.labels[ph] : t.labels[ph]) + q.labelsK),
      nodes: j ? Math.min(JUMP.nodes, t.nodes) : t.nodes,
      subsMin: j ? Math.max(JUMP.subsMin, t.subsMin) : t.subsMin,
      kinds: j ? JUMP.kinds.filter(function (k) { return t.kinds.indexOf(k) >= 0; }) : t.kinds.slice(),
      snapM: snapFor(v), ukpn: j ? false : t.ukpn, repdMinMW: t.repdMinMW, repdMax: j ? 0 : t.repdMax, towers: !j && t.towers,
      glow: q.glow && (!j || JUMP.glow), bloom: q.bloom && !j, flow: q.flow && !j, dpr: q.dpr
    };
    S.caps = c; S.frameKey = key; S.pool = c.seg; return c;
  }
  function take(id, want) {
    want = Math.max(0, +want || 0); if (!S.caps) caps(lastView);
    var g = Math.min(want, S.pool); S.pool -= g; S.want += want; S.given += g; S.fGiven += g; return g;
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
    if ((kind === '132' || kind === '66') && S.lod > 3) return false;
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
      t0 = now(); S.frames++; S.pool = 0; S.fGiven = 0; S.caps = null;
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
      if (S.jump && P.debug && S.frames % 15 === 0) { var dbg = P.debug(); if (!dbg.flight) endJump(); }   // a cancelled flight sends no 'arrive'
    } });
  // start at q1 on small, dense screens: dpr 1.5 is the phone default (390x844 @3x would be 1170x2532 otherwise)
  if (Math.min(W.innerWidth, W.innerHeight) < 600 && (W.devicePixelRatio || 1) > 1.5) { S.q = 1; P.dprCap = 1.5; }

  P.budget = {
    version: '1', TIERS: TIERS, JUMP: JUMP, QUALITY: QUALITY, RULES: RULES,
    caps: function (v) { return caps(v || lastView); }, take: take, labelCap: labelCap, snap: snap, snapFor: function (v) { return snapFor(v || lastView); },
    allow: allow, held: function () { return S.held.map(function (h) { return { kind: h.kind, url: h.url }; }); },
    jumping: function () { return S.jump; }, frameGiven: function () { return S.fGiven || 0; }, quality: function (q) { if (q != null) setQ(+q); return S.q; },
    stats: function () {
      return { frames: S.frames, workP50: +pct(S.work, 0.5).toFixed(2), workP95: +pct(S.work, 0.95).toFixed(2), workMax: +Math.max.apply(null, S.work.concat([0])).toFixed(2),
               ema: +S.ema.toFixed(2), q: S.q, dpr: P.dprCap || null, lod: S.lod, jump: S.jump, seg: { want: S.want, given: S.given },
               held: S.held.length, released: S.released.slice(), log: S.log.slice(-40) };
    },
    _reset: function () { S.work = []; S.want = S.given = 0; S.log = []; S.released = []; }
  };
})();
