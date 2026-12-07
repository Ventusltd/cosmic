/* Pilot module "budget" (Grid Highway lane PERF, GOVERNOR-47; v2 SV-5 / WP14): the phone budget for Highway mode, enforced.
   v2 (owner addenda 2 and 3): the whole network is drawn at every height, aggregated, never hidden. 400 / 275 kV are full
   strokes from the shared pool; 132 / 66 kV are ONE thin stroke (no glow) from a reserve plus what the pool has left;
   all ~5,800 substations and the DNO secondaries are aggregated points in one draw pass with no count cap (screen-binned),
   and the marker cap (caps(v).nodes) applies only to beacons, rings and labels. See caps(v).aggregate and BUDGET.md.
   One table of caps by level of detail (v.lod 0..5, ZOOMOUT thresholds: 4 = 25 km+, 5 = 150 km+) with a JUMP
   overlay while a long flight is under way and a QUALITY step chosen by a frame-time governor.

   PILOT.budget = {
     caps(v)            the caps for this frame: {lod, jump, q, seg, labels, nodes, kinds, subsMin, snapM, ukpn, repdMinMW,
                        repdMax, towers, towerSeg (the pylons' own reserve, ART-1), glow, bloom, flow, dpr, thin, thinSeg, thinSnapM, thinPx, thinAlpha, aggregate};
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
     stats()            {frames, workP50, workP95, workMax, q, dpr, seg:{want, given}, labels, held, released, log, even}
     TIERS, JUMP, QUALITY   the numbers (BUDGET.md explains them)

     The level-of-detail law (A7, from design K05; owner addenda 21 and 23): a cap is charged to what is on screen,
     never to a data box or a disc round the camera; if it still binds, item k is drawn when rank(k) < T, with T read
     from this frame's candidates, so the count never passes the cap and every class on screen keeps one; lines
     share one ratio and go to coarser geometry before any gap; a drop is said in words. Plain functions of numbers
     and of the caller's own arrays; no array or object is made by a call.
     rank(k)            the law on an item's permanent ordinal k: (k x 2654435769) mod 2^32 (kuiper-belt@2bc002f1
                        index.html:251, Apache-2.0). k is the row in the pinned file, never an index into a filtered copy.
     pick(keys, n, cap, out)   the cut for n candidates given by their ordinals: out[0..m) = positions to draw, m <= cap
     pickFloor(keys, cls, n, cap, out)   the same with the class floor: each class among the candidates (cls[j], 0 the
                        highest voltage) keeps at least its lowest rank; the count stays <= cap
     cut(n, cap, rankAt)   the threshold itself: draw j when rankAt(j) < T. 2^32 when the candidates fit, else the
                        largest multiple of 2^22 with at most cap ranks under it. rankAt: function or array of ranks.
     cutFloor(n, cap, rankAt, classAt, floor)   T with the class floor: floor[c] = the candidate of class c to draw
                        although it is not under T, or -1
     screen(v, relief)  sets the flat-ground screen test from v.cam (lat, lon, agl, hdg, pitch), v.f, v.w, v.h; the
                        budget does it itself at the start of every frame. Hills: every margin is widened by what
                        `relief` metres of ground (60 unless given) can move a point at this height.
     seen(lat, lon, m)  1 when the point is on the screen grown by m px; seenAt(lat, lon, i, m) and seenLL(ll, i, m)
                        read item i of the caller's arrays. No v.project, no ground lookup.
     seenSeg(la1, lo1, la2, lo2, m)   0 only when the segment cannot touch the screen; seenSegLL(ll, s, m) reads
                        vertex s to s + 1 of a flat [lat, lon, ...] array
     left()             segments the pool and the thin reserve can still give this frame (one allowance)
     takeEven(id, wants, out)   wants = {kind: segments on screen}; every kind gets the same ratio of what is left
                        (floor), a kind that wants never gets 0 while any is left; out[kind], out.ratio, .want,
                        .given, .short. Books the pool and the reserve, so take and takeThin still work after it.
     takeEvenN(id, wants, n, grants)   the same on the caller's arrays (index 0 the highest voltage); returns the total
                        granted; allocates nothing (reading an object's keys costs the engine a short list a call)
     share(wants, n, allowance, grants)   the arithmetic alone, booking nothing; returns the ratio
     fit(counts, n, allowance)   the finest geometry step whose count fits (else the last); GRIDS = the ladder of
                        snap grids in metres; steady(id, ok) = frames in a row ok was true (step finer without flicker)
     thinRuns(segs, n, grant, ownerAt, out)   one voltage short on its coarsest geometry: chords [from, to] vertex
                        pairs; the first segment of each run on screen is kept, the rest by rank; returns the count
     even(id, on, drawn)   records what a layer had on screen and drew (stats().even[id]); words(on, drawn, noun)
                        and evenText(id) say it: "2,997 of 4,445 shown, evenly thinned"; '' when nothing is thinned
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
  // labels: [phone, desktop]; nodes: substation / beacon markers; subsMin: lowest kV class drawn as a node (33 at
  // every height since the level-of-detail law: markers are cut by rank with a class floor, never by class);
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
    { lod: 0, name: 'street',   seg: 4000, towerSeg: 6000, labels: [8, 22], nodes: 600, subsMin: 33,  kinds: ['400', '275', '132', '66'], thin: [],           thinSeg: 0,    snapM: 0,    thinSnapM: 0,     ukpn: 'points', repdMinMW: 0,   repdMax: 800, towers: true,
      agg: { subsPx: 3,   subsBinPx: 0, sec: 'dots',   secPx: 2,   secBinPx: 0, secMax: 6000,  glowCellPx: 0 } },
    { lod: 1, name: 'local',    seg: 4000, towerSeg: 5000, labels: [6, 16], nodes: 500, subsMin: 33,  kinds: ['400', '275', '132', '66'], thin: [],           thinSeg: 0,    snapM: 0,    thinSnapM: 0,     ukpn: 'points', repdMinMW: 0,   repdMax: 800, towers: true,
      agg: { subsPx: 2.5, subsBinPx: 0, sec: 'dots',   secPx: 2,   secBinPx: 2, secMax: 8000,  glowCellPx: 0 } },
    { lod: 2, name: 'district', seg: 3500, towerSeg: 0, labels: [5, 12], nodes: 400, subsMin: 33,  kinds: ['400', '275', '132'],       thin: ['66'],       thinSeg: 1000, snapM: 0,    thinSnapM: 0,     ukpn: 'cells',  repdMinMW: 5,   repdMax: 600, towers: false,
      agg: { subsPx: 2,   subsBinPx: 2, sec: 'points', secPx: 1.5, secBinPx: 2, secMax: 12000, glowCellPx: 0 } },
    { lod: 3, name: 'county',   seg: 3000, towerSeg: 0, labels: [4, 10], nodes: 300, subsMin: 33,  kinds: ['400', '275', '132'],       thin: ['66'],       thinSeg: 1000, snapM: 0,    thinSnapM: 0,     ukpn: false,    repdMinMW: 20,  repdMax: 400, towers: false,
      agg: { subsPx: 1.5, subsBinPx: 2, sec: 'points', secPx: 1,   secBinPx: 2, secMax: 16000, glowCellPx: 0 } },
    { lod: 4, name: 'region',   seg: 2500, towerSeg: 0, labels: [4, 10], nodes: 250, subsMin: 33,  kinds: ['400', '275'],              thin: ['132', '66'], thinSeg: 1500, snapM: 1000, thinSnapM: 5000,  ukpn: false,    repdMinMW: 50,  repdMax: 250, towers: false,
      agg: { subsPx: 1.5, subsBinPx: 2, sec: 'points', secPx: 1,   secBinPx: 2, secMax: 20000, glowCellPx: 0 } },
    { lod: 5, name: 'national', seg: 2500, towerSeg: 0, labels: [3, 8],  nodes: 150, subsMin: 33,  kinds: ['400', '275'],              thin: ['132', '66'], thinSeg: 1500, snapM: 2500, thinSnapM: 10000, ukpn: false,    repdMinMW: 100, repdMax: 120, towers: false,
      agg: { subsPx: 1,   subsBinPx: 2, sec: 'glow',   secPx: 1,   secBinPx: 2, secMax: 3000,  glowCellPx: 6 } }
  ];
  var THIN = { px: 1, alpha: 0.5, glow: false };          // one thin stroke, GridAtlas colours at low alpha, never a glow
  var UNKNOWN_COL = '#8a8f98';                            // substations of unknown voltage class: neutral grey
  var NATIONAL_FAR_M = 400000, NATIONAL_FAR_SNAP = 5000;   // above 400 km the 5 km grid (2,378 segments for all GB 400+275)
  // during a jump (a flight longer than JUMP_KM): transmission only, the target label only, no UKPN / REPD / towers
  // v2: the network stays alive during a jump (addendum 2): 132 / 66 kV thin from a small reserve, substations as points,
  // secondaries as a density glow; labels, REPD, towers and the detailed UKPN layer stay off.
  var JUMP = { seg: 1500, labels: [1, 2], nodes: 80, subsMin: 33, kinds: ['400', '275'], thin: ['132', '66'], thinSeg: 600, ukpn: false, repdMax: 0, towers: false, glow: true, bloom: false, flow: false,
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
  // PF1 (ENGINE-1 phone budget): quality rises only while the frames also come 45 a second or faster (the 90th percentile
  // of the interval between frames at or under 22 ms). Script work is not the whole frame: the canvas's raster, compositing,
  // the GPU and heat do not show in it, and a higher pixel ratio adds raster work (2 / 1.5 = 1.78 times the pixels). The
  // steps down and their timing are unchanged. headless/test_pf1_governor.mjs.
  var ROOMY_GAP_MS = 22;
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
            frameKey: -1, caps: null, pool: 0, towerPool: 0, fTower: 0, want: 0, given: 0, fGiven: 0, fThin: 0, work: [], ema: 0, frames: 0, lastResize: 0,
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

  // ------------------------------------------------------------------ the level-of-detail law (A7, design K05)
  // Nothing is stored: a rank is computed when asked. Scratch arrays are made once here. The forms that take the
  // caller's arrays and whole numbers (pick, pickFloor, seenAt, seenLL, seenSegLL, thinRuns, share, takeEven)
  // allocate nothing however the engine compiles them. A form that takes or returns a fraction (seen, seenSeg, cut,
  // cutFloor) can cost the engine one boxed number a call when it does not inline it: loops over thousands of items
  // use the array forms.
  var G32 = 2654435769, TWO32 = 4294967296, BIN = 4194304;   // floor(2^32 / golden ratio); 2^22: 1,024 bins over 2^32
  var HIST = new Uint32Array(1024);
  // kuiper-belt@2bc002f1 index.html:251 (Apache-2.0): the law on a permanent ordinal
  function rank(k) { return Math.imul((k % 4294967296) >>> 0, G32) >>> 0; }
  // the first bin (of 1,024) that would take the count of ranks past cap: T = bin x 2^22 has at most cap ranks under it
  function walk(cap) { var c = 0, b = 0; for (; b < 1024; b++) { if (c + HIST[b] > cap) break; c += HIST[b]; } return b; }
  function cut(n, cap, rankAt) {
    n = n | 0; cap = Math.floor(+cap || 0);
    if (n <= cap) return TWO32;
    HIST.fill(0); var j;
    if (typeof rankAt === 'function') for (j = 0; j < n; j++) HIST[rankAt(j) >>> 22]++;
    else for (j = 0; j < n; j++) HIST[rankAt[j] >>> 22]++;
    return walk(cap) * BIN;
  }
  // the same cut for candidates given by their permanent ordinals (keys[0..n), whole numbers): out[0..m) receives the
  // positions j of those to draw, in ascending order; returns m <= cap. No callback and no fraction crosses a call.
  function pick(keys, n, cap, out) {
    n = n | 0; cap = Math.floor(+cap || 0); var j, m = 0;
    if (n <= cap) { for (j = 0; j < n; j++) out[j] = j; return n; }
    HIST.fill(0); for (j = 0; j < n; j++) HIST[Math.imul(keys[j], G32) >>> 22]++;
    var tb = walk(cap);
    for (j = 0; j < n; j++) if ((Math.imul(keys[j], G32) >>> 22) < tb) out[m++] = j;
    return m;
  }
  // class floor: the cut is read at cap less one place for each class among the candidates; a class none of which
  // passed keeps its lowest rank. When cap is under the number of classes, the first classes (0 = highest voltage) keep theirs.
  var C_MIN = new Float64Array(16), C_IDX = new Int32Array(16), FLOOR = new Int32Array(16);
  function floors(cap, present) {   // HIST, C_MIN and C_IDX hold this frame's candidates
    var tb = walk(Math.max(0, cap - present)), room = Math.min(present, Math.max(0, cap)), T = tb * BIN, c;
    for (c = 0; c < 16; c++) {
      FLOOR[c] = -1;
      if (C_IDX[c] < 0 || room <= 0) continue;
      room--; if (C_MIN[c] >= T) FLOOR[c] = C_IDX[c];
    }
    return tb;
  }
  function cutFloor(n, cap, rankAt, classAt, floor) {
    var nf = floor ? floor.length : 0, c, j, r;
    for (c = 0; c < nf; c++) floor[c] = -1;
    n = n | 0; cap = Math.floor(+cap || 0);
    if (n <= cap) return TWO32;
    HIST.fill(0); for (c = 0; c < 16; c++) { C_MIN[c] = TWO32; C_IDX[c] = -1; }
    var fr = typeof rankAt === 'function', fc = typeof classAt === 'function', present = 0;
    for (j = 0; j < n; j++) {
      r = (fr ? rankAt(j) : rankAt[j]) >>> 0; HIST[r >>> 22]++;
      c = (fc ? classAt(j) : classAt[j]) & 15;
      if (C_IDX[c] < 0) present++;
      if (r < C_MIN[c]) { C_MIN[c] = r; C_IDX[c] = j; }
    }
    var tb = floors(cap, present);
    for (c = 0; c < nf && c < 16; c++) floor[c] = FLOOR[c];
    return tb * BIN;
  }
  // pick with the class floor: cls[j] is the class index of candidate j (0 to 15, 0 the highest voltage)
  function pickFloor(keys, cls, n, cap, out) {
    n = n | 0; cap = Math.floor(+cap || 0); var j, c, r, m = 0, present = 0;
    if (n <= cap) { for (j = 0; j < n; j++) out[j] = j; return n; }
    HIST.fill(0); for (c = 0; c < 16; c++) { C_MIN[c] = TWO32; C_IDX[c] = -1; }
    for (j = 0; j < n; j++) {
      r = Math.imul(keys[j], G32) >>> 0; HIST[r >>> 22]++;
      c = cls[j] & 15;
      if (C_IDX[c] < 0) present++;
      if (r < C_MIN[c]) { C_MIN[c] = r; C_IDX[c] = j; }
    }
    var tb = floors(cap, present);
    for (j = 0; j < n; j++) if ((Math.imul(keys[j], G32) >>> 22) < tb || FLOOR[cls[j] & 15] === j) out[m++] = j;
    return m;
  }

  // what is on screen, from the view alone: the core's own arithmetic (pilot.js setBasis, cam3, scr) on ground level
  // with the ground under the camera. SC: [set, lat, lon, metres per degree of longitude, right x, right y, up x, up y,
  // up z x height, forward x, forward y, forward z x height, focal length, half width, half height, hill allowance px]
  // The real ground is not flat: ground `relief` metres above or below the level under the camera moves a point by
  // up to about focal length x relief / (2 x height) pixels at the middle of the screen and 1.7 times that at its
  // edge, so focal length x relief / height is added to every margin (RELIEF_M metres unless the caller says; 250 px
  // at most). Low over hills that is a hundred pixels; from 13 km about two.
  var SC = new Float64Array(16), Q = new Float64Array(4), KY = 111320, NEAR = 2, RAD = Math.PI / 180, RELIEF_M = 60;
  function screen(v, relief) {
    var c = v && v.cam;
    if (!c || !(v.f > 0) || !(v.w > 0) || !(v.h > 0) || !isFinite(c.lat) || !isFinite(c.lon)) { SC[0] = 0; return false; }
    var yaw = (+c.hdg || 0) * RAD, pt = +c.pitch || 0, sy = Math.sin(yaw), cy = Math.cos(yaw), sp = Math.sin(pt), cp = Math.cos(pt), dz = -(+c.agl || 0);
    SC[1] = +c.lat; SC[2] = +c.lon; SC[3] = Math.cos(c.lat * RAD) * KY;
    SC[4] = cy; SC[5] = -sy; SC[6] = -sy * sp; SC[7] = -cy * sp; SC[8] = dz * cp;
    SC[9] = sy * cp; SC[10] = cy * cp; SC[11] = dz * sp;
    SC[12] = +v.f; SC[13] = v.w / 2; SC[14] = v.h / 2;
    SC[15] = Math.min(250, v.f * (relief == null ? RELIEF_M : Math.max(0, +relief || 0)) / Math.max(30, -dz));
    SC[0] = 1; return true;
  }
  // a point, lat = a[i] and lon = b[j]: 1 when it projects inside the screen grown by m px
  function ptSeen(a, i, b, j, m) {
    if (!SC[0]) return 1;
    var dx = (b[j] - SC[2]) * SC[3], dy = (a[i] - SC[1]) * KY, d = dx * SC[9] + dy * SC[10] + SC[11];
    if (d < NEAR) return 0;
    var x = (dx * SC[4] + dy * SC[5]) * SC[12], y = (dx * SC[6] + dy * SC[7] + SC[8]) * SC[12], ex = (SC[13] + m + SC[15]) * d, ey = (SC[14] + m + SC[15]) * d;
    return x >= -ex && x <= ex && y >= -ey && y <= ey ? 1 : 0;
  }
  // a segment, lat, lon, lat, lon at a[i..i + 3]: 0 only when it cannot touch the screen: both ends behind the camera,
  // or (after clipping at the near plane) both beyond the same edge. A span that crosses the screen with both ends
  // off it is kept.
  function segSeen(a, i, m) {
    if (!SC[0]) return 1;
    var kx = SC[3], ax = (a[i + 1] - SC[2]) * kx, ay = (a[i] - SC[1]) * KY, bx = (a[i + 3] - SC[2]) * kx, by = (a[i + 2] - SC[1]) * KY;
    var ad = ax * SC[9] + ay * SC[10] + SC[11], bd = bx * SC[9] + by * SC[10] + SC[11];
    if (ad < NEAR && bd < NEAR) return 0;
    var f = SC[12], a0 = (ax * SC[4] + ay * SC[5]) * f, a1 = (ax * SC[6] + ay * SC[7] + SC[8]) * f,
        b0 = (bx * SC[4] + by * SC[5]) * f, b1 = (bx * SC[6] + by * SC[7] + SC[8]) * f, t;
    if (ad < NEAR) { t = (NEAR - ad) / (bd - ad); a0 += (b0 - a0) * t; a1 += (b1 - a1) * t; ad = NEAR; }
    else if (bd < NEAR) { t = (NEAR - bd) / (ad - bd); b0 += (a0 - b0) * t; b1 += (a1 - b1) * t; bd = NEAR; }
    var ex = SC[13] + m + SC[15], ey = SC[14] + m + SC[15], axm = ex * ad, aym = ey * ad, bxm = ex * bd, bym = ey * bd;
    return (a0 < -axm && b0 < -bxm) || (a0 > axm && b0 > bxm) || (a1 < -aym && b1 < -bym) || (a1 > aym && b1 > bym) ? 0 : 1;
  }
  function seen(lat, lon, m) { Q[0] = lat; Q[1] = lon; return ptSeen(Q, 0, Q, 1, m); }
  function seenAt(lat, lon, i, m) { return ptSeen(lat, i, lon, i, m); }             // two arrays, item i
  function seenLL(ll, i, m) { return ptSeen(ll, i * 2, ll, i * 2 + 1, m); }           // one [lat, lon, ...] array, vertex i
  function seenSeg(la1, lo1, la2, lo2, m) { Q[0] = la1; Q[1] = lo1; Q[2] = la2; Q[3] = lo2; return segSeen(Q, 0, m); }
  function seenSegLL(ll, s, m) { return segSeen(ll, s * 2, m); }                      // vertex s to vertex s + 1

  // one ratio for every kind: floor(want x allowance / all wants); a kind that wants never gets 0 while any is left
  // (index 0 is kept first; the one place comes out of the largest grant when the floors used everything). Grants never
  // sum past the allowance. shareInto returns all the wants together (a whole number); share returns the ratio.
  function shareInto(wants, n, allowance, grants) {
    var all = 0, i, j, w, g, sum = 0;
    for (i = 0; i < n; i++) { w = Math.max(0, Math.floor(+wants[i] || 0)); all += w; }
    if (all <= allowance) { for (i = 0; i < n; i++) grants[i] = Math.max(0, Math.floor(+wants[i] || 0)); return all; }
    for (i = 0; i < n; i++) { w = Math.max(0, Math.floor(+wants[i] || 0)); g = Math.floor(w * allowance / all); grants[i] = g; sum += g; }
    var left = allowance - sum;
    for (i = 0; i < n; i++) {
      if (!(wants[i] >= 1) || grants[i] > 0) continue;
      if (left > 0) { grants[i] = 1; left--; continue; }
      var big = -1, most = 1;
      for (j = 0; j < n; j++) if (grants[j] > most) { most = grants[j]; big = j; }
      if (big >= 0) { grants[big]--; grants[i] = 1; }
    }
    return all;
  }
  function share(wants, n, allowance, grants) {
    allowance = Math.max(0, Math.floor(+allowance || 0));
    var all = shareInto(wants, n, allowance, grants);
    return all <= allowance ? 1 : allowance / all;
  }
  // coarser geometry before any gap: the first step (finest first) whose count fits, else the last
  var GRIDS = [1000, 1400, 2500, 3500, 5000, 7000, 10000, 14000, 20000];
  function fit(counts, n, allowance) { for (var i = 0; i < n; i++) if (counts[i] <= allowance) return i; return Math.max(0, n - 1); }
  var STEADY = {};
  function steady(id, ok) { var c = ok ? (STEADY[id] | 0) + 1 : 0; STEADY[id] = c; return c; }

  // one voltage whose grant is short on its coarsest geometry: thin along the line. segs[0..n) are the segment
  // starts on screen, ascending; a run is consecutive segments of one line. The first segment of each run is kept, the
  // rest when rank(start vertex) is under the cut read at grant less the runs; if the grant is under the runs, runs
  // by the rank of their first vertex, at least one. A chord runs from a kept vertex to the next kept vertex of its
  // run, else to the end of the run: a kept run is drawn from end to end, in fewer strokes.
  var KEEP = new Uint8Array(4096);
  function thinRuns(segs, n, grant, ownerAt, out) {
    n = n | 0; grant = Math.floor(+grant || 0);
    if (n <= 0 || grant <= 0) return 0;
    if (KEEP.length < n) KEEP = new Uint8Array(Math.max(n, KEEP.length * 2));   // grows a few times in a session, never each frame
    var fo = typeof ownerAt === 'function', i, j, s, o, e, r, tb, prevS = -2, prevO = -1, runs = 0, c = 0;
    for (i = 0; i < n; i++) {
      s = segs[i]; o = fo ? ownerAt(s) : ownerAt[s];
      if (s !== prevS + 1 || o !== prevO) { KEEP[i] = 1; runs++; } else KEEP[i] = 0;
      prevS = s; prevO = o;
    }
    if (grant >= n) { for (i = 0; i < n; i++) KEEP[i] = 1; }
    else if (grant > runs) {
      HIST.fill(0); for (i = 0; i < n; i++) if (!KEEP[i]) HIST[Math.imul(segs[i], G32) >>> 22]++;
      tb = walk(grant - runs);
      for (i = 0; i < n; i++) if (!KEEP[i] && (Math.imul(segs[i], G32) >>> 22) < tb) KEEP[i] = 1;
    } else if (grant < runs) {
      HIST.fill(0); for (i = 0; i < n; i++) if (KEEP[i]) HIST[Math.imul(segs[i], G32) >>> 22]++;
      tb = walk(grant); var best = -1, low = TWO32, kept = 0;
      for (i = 0; i < n; i++) {
        if (!KEEP[i]) continue;
        r = Math.imul(segs[i], G32) >>> 0; if (r < low) { low = r; best = i; }
        if ((r >>> 22) < tb) kept++; else KEEP[i] = 0;
      }
      if (!kept && best >= 0) KEEP[best] = 1;
    }
    for (i = 0; i < n; i++) {
      if (!KEEP[i]) continue;
      s = segs[i]; o = fo ? ownerAt(s) : ownerAt[s]; e = s + 1;
      for (j = i + 1; j < n && segs[j] === e && !KEEP[j] && (fo ? ownerAt(segs[j]) : ownerAt[segs[j]]) === o; j++) e++;
      out[c * 2] = s; out[c * 2 + 1] = e; c++;
    }
    return c;
  }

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
      snapM: snapFor(v), ukpn: j ? false : t.ukpn, repdMinMW: t.repdMinMW, repdMax: j ? 0 : t.repdMax, towers: !j && t.towers, towerSeg: j || !t.towers ? 0 : Math.round(t.towerSeg * q.segK),
      glow: q.glow && (!j || JUMP.glow), bloom: q.bloom && !j, flow: q.flow && !j, dpr: q.dpr,
      thin: j ? ['400', '275', '132', '66'].filter(function (k) { return JUMP.kinds.indexOf(k) < 0 && (t.kinds.indexOf(k) >= 0 || t.thin.indexOf(k) >= 0); }) : t.thin.slice(),
      thinSeg: Math.round((j ? Math.min(JUMP.thinSeg, t.thinSeg || JUMP.thinSeg) : t.thinSeg) * q.segK),
      thinSnapM: thinSnapFor(v), thinPx: THIN.px, thinAlpha: THIN.alpha, thinGlow: THIN.glow,
      aggregate: aggregate(t, j, q)
    };
    // a second view in the same frame (another lod) gets its own caps; the pools are filled once per frame
    S.caps = c; S.frameKey = key; if (fresh) { S.pool = c.seg; S.thinPool = c.thinSeg; S.towerPool = c.towerSeg; } return c;
  }
  function take(id, want) {
    want = Math.max(0, +want || 0); if (!S.caps) caps(lastView);
    // ART-1 (owner addendum 50): the pylons draw from a reserve of their own first, so the lattice is not starved by
    // the line layers; booked apart (frameTower) so frameGiven() stays at or under caps.seg.
    var r = id === 'pylons' ? Math.min(want, S.towerPool) : 0; S.towerPool -= r; S.fTower += r;
    var g = Math.min(want - r, S.pool); S.pool -= g; S.want += want; S.given += g + r; S.fGiven += g; return g + r;
  }
  function takeThin(id, want) {
    want = Math.max(0, +want || 0); if (!S.caps) caps(lastView);
    var a = Math.min(want, S.thinPool); S.thinPool -= a;
    var b = Math.min(want - a, S.pool); S.pool -= b;
    S.want += want; S.given += a + b; S.thinGiven += a + b; S.fThin += a + b; return a + b;
  }
  // the level-of-detail law for lines: what is left of the pool and of the thin reserve is one allowance, shared at
  // one ratio between every kind that wants (no voltage waits behind another). Booked so that frameGiven() stays at
  // or under caps.seg and frameGiven() + frameThin() is all that was granted: the reserve is used first, then the
  // pool, so a layer that calls take() afterwards finds the most there.
  function left() { if (!S.caps) caps(lastView); return S.pool + S.thinPool; }
  function book(all, given) {
    var fromReserve = Math.min(given, S.thinPool), fromPool = given - fromReserve;
    S.thinPool -= fromReserve; S.pool -= fromPool;
    S.want += all; S.given += given; S.thinGiven += fromReserve; S.fGiven += fromPool; S.fThin += fromReserve;
  }
  // the array form: wants[0..n) in the caller's order (index 0 the highest voltage), grants[0..n) filled in place;
  // returns the total granted (a kind is short when grants[i] < wants[i]). Nothing is allocated.
  function takeEvenN(id, wants, n, grants) {
    if (!S.caps) caps(lastView);
    var all = shareInto(wants, n, S.pool + S.thinPool, grants), given = 0, i;
    for (i = 0; i < n; i++) given += grants[i];
    book(all, given); return given;
  }
  // the object form (design K05): wants = {kind: segments on screen}; out[kind] = grant, out.ratio, .want, .given,
  // .short. Kinds are ranked by the number in their name (400 before 66), whatever the key order, for the rare frame
  // with fewer places than kinds. Reading an object's keys costs the engine a short list a call; takeEvenN costs nothing.
  var E_K = new Array(16), E_P = new Array(16), E_W = new Int32Array(16), E_G = new Int32Array(16);
  function takeEven(id, wants, out) {
    if (!S.caps) caps(lastView);
    out = out || {};
    var n = 0, k, i, j, p, w;
    for (k in wants) {
      if (n >= 16 || !Object.prototype.hasOwnProperty.call(wants, k)) continue;
      p = parseFloat(k); if (!(p === p)) p = -1 - n;                 // a kind with no number keeps its place after the numbered ones
      w = Math.max(0, Math.floor(+wants[k] || 0));
      for (i = n; i > 0 && E_P[i - 1] < p; i--) { E_K[i] = E_K[i - 1]; E_P[i] = E_P[i - 1]; E_W[i] = E_W[i - 1]; }
      E_K[i] = k; E_P[i] = p; E_W[i] = w; n++;
    }
    var allowance = S.pool + S.thinPool, all = shareInto(E_W, n, allowance, E_G), given = 0;
    for (j = 0; j < n; j++) { given += E_G[j]; out[E_K[j]] = E_G[j]; }
    book(all, given);
    out.ratio = all > allowance ? allowance / all : 1; out.want = all; out.given = given; out.short = all > allowance;
    return out;
  }
  function labelCap(v) { return caps(v).labels; }

  // ------------------------------------------------------------------ saying it (a drop is said in words)
  // even(id, on, drawn): what a layer had on screen and what it drew, for stats().even and the layer's own row.
  // One record a layer, made once; the sentence is rebuilt only when a count changes.
  var EVEN = {};
  function num(n) { return String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ','); }
  function words(on, drawn, noun) {
    on = Math.max(0, Math.round(+on || 0)); drawn = Math.max(0, Math.round(+drawn || 0));
    if (drawn >= on) return '';
    var what = noun ? ' ' + noun : '';
    if (!drawn) return 'none of ' + num(on) + what + ' shown at this height, to keep the picture smooth';
    return num(drawn) + ' of ' + num(on) + what + ' shown, evenly thinned';
  }
  function even(id, on, drawn) {
    var e = EVEN[id] || (EVEN[id] = { on: 0, drawn: 0, text: '', tOn: -1, tDrawn: -1 });
    e.on = on | 0; e.drawn = drawn | 0;
    return e.drawn < e.on ? 1 : 0;
  }
  function evenText(id) {
    var e = EVEN[id]; if (!e) return '';
    if (e.tOn !== e.on || e.tDrawn !== e.drawn) { e.text = words(e.on, e.drawn); e.tOn = e.on; e.tDrawn = e.drawn; }
    return e.text;
  }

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
    // ART-1: the resize (which clears the canvas) waits for the start of the next frame, before it draws. Sent from here,
    // after the frame had drawn, it left the screen black until the next frame (a black picture at Thorpe Marsh, 1500 m).
    if (P.dprCap !== cap && now() - S.lastResize > RESIZE_GAP_MS) { P.dprCap = cap; S.lastResize = now(); S.resizeDue = true; }
    if (P.emit) P.emit('budget:quality', { q: q, dpr: cap });
  }
  function endFrame(dt) {
    var t = now(), w = t - t0; S.ema = S.ema ? S.ema * 0.9 + w * 0.1 : w;
    S.work.push(w); if (S.work.length > 240) S.work.shift();
    // PF1: the interval since the last frame ended, beside the work (0 for the first frame, which has none yet)
    var gaps = S.gaps || (S.gaps = []); gaps.push(S.lastEnd ? t - S.lastEnd : 0); S.lastEnd = t; if (gaps.length > 240) gaps.shift();
    var n = Math.max(10, Math.round(2 / Math.max(0.008, dt || 0.016))), win = S.work.slice(-n), p90 = pct(win, 0.9), ms = (dt || 0.016) * 1000;
    var gap90 = pct(gaps.slice(-n), 0.9);
    if (p90 > TARGET_MS) { S.slowMs += ms; S.roomyMs = 0; if (S.slowMs > DOWN_AFTER_MS) setQ(S.q + 1); }
    else if (p90 < ROOMY_MS && gap90 <= ROOMY_GAP_MS) { S.roomyMs += ms; S.slowMs = 0; if (S.roomyMs > UP_AFTER_MS) setQ(S.q - 1); }
    else { S.slowMs = Math.max(0, S.slowMs - ms); if (p90 < ROOMY_MS) S.roomyMs = 0; }   // PF1: slow frames break a roomy run
  }
  if (P.on) {
    P.on('frame', function (d) {
      if (S.resizeDue) { S.resizeDue = false; S.resizes = (S.resizes || 0) + 1; try { W.dispatchEvent(new Event('resize')); } catch (e) { /* old browser */ } }
      t0 = now(); S.frames++; S.pool = 0; S.thinPool = 0; S.towerPool = 0; S.fGiven = 0; S.fThin = 0; S.fTower = 0; S.caps = null;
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
      lastView = v; S.lod = v && v.lod != null ? v.lod : 0; caps(v); screen(v);   // every later layer may ask seen() / seenSeg()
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
  // PF1: the interval between frames the governor reads, in ms over its last 240 frames ('not run' before two frames)
  EXTRA.frameGap = function () { var g = (S.gaps || []).filter(function (x) { return x > 0; }); return g.length ? { p50: +pct(g, 0.5).toFixed(1), p90: +pct(g, 0.9).toFixed(1) } : 'not run'; };
  function stats() {
    var o = { frames: S.frames, workP50: +pct(S.work, 0.5).toFixed(2), workP95: +pct(S.work, 0.95).toFixed(2), workMax: +Math.max.apply(null, S.work.concat([0])).toFixed(2),
              ema: +S.ema.toFixed(2), q: S.q, dpr: P.dprCap || null, resizes: S.resizes || 0, lod: S.lod, jump: S.jump, seg: { want: S.want, given: S.given, thin: S.thinGiven },
              held: S.held.length, released: S.released.slice(), log: S.log.slice(-40), even: {} };
    // the level-of-detail law: what each layer had on screen and drew, and the words when a cap bound ('' when not)
    Object.keys(EVEN).forEach(function (id) { o.even[id] = { on: EVEN[id].on, drawn: EVEN[id].drawn, text: evenText(id) }; });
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
    // the level-of-detail law (A7, design K05): see the head of this file
    rank: rank, cut: cut, cutFloor: cutFloor, pick: pick, pickFloor: pickFloor,
    screen: function (v, relief) { return screen(v || lastView, relief); }, seen: seen, seenSeg: seenSeg, seenAt: seenAt, seenLL: seenLL, seenSegLL: seenSegLL,
    left: left, takeEven: takeEven, takeEvenN: takeEvenN, share: share, fit: fit, GRIDS: GRIDS, steady: steady, thinRuns: thinRuns,
    even: even, words: words, evenText: evenText,
    snapFor: function (v) { return snapFor(v || lastView); }, thinSnapFor: function (v) { return thinSnapFor(v || lastView); },
    painted: function () { return !!S.paintedAt; },
    allow: allow, held: function () { return S.held.map(function (h) { return { kind: h.kind, url: h.url }; }); },
    jumping: function () { return S.jump; }, frameGiven: function () { return S.fGiven || 0; }, frameThin: function () { return S.fThin || 0; }, frameTower: function () { return S.fTower || 0; }, quality: function (q) { if (q != null) setQ(+q); return S.q; },
    stats: stats, report: report,
    // extension point (review R4 / B07): statsExtra(name, fn) adds stats()[name] = fn() on every call; a throwing or
    // missing source reads 'not run', never 0
    statsExtra: function (name, fn) { if (name && typeof fn === 'function') EXTRA[name] = fn; return Object.keys(EXTRA); },
    _reset: function () { S.work = []; S.want = S.given = S.thinGiven = 0; S.log = []; S.released = []; }
  };
})();
