/* Pilot horizon wireframe (HORIZON-47; v2 lane A6, the scope's WP18). A wire ground that always reaches the horizon.
   Nested square rings, spacing doubling outwards, snapped to the ground; earth curvature (R 6378.137 km), nothing past
   the limb; faint over the lit imagery (PILOT.litExtent) with a dark feather at its edge, full strength beyond and in
   the Grid Highway view. Terrain (PILOT.ground) only inside the imagery's box and round the camera (10 x height, 2.5
   to 9 km, widening only while the camera stays); beyond, level with the ground under the camera (unknown, not zero),
   flat at sea level above 3 km. Nothing worked out again while the camera holds still; no allocation per frame.
   A drawing aid. ?horizon=0 or PILOT.horizon.set(false) turns it off. No animation. */
(function () {
  'use strict';
  if (!window.PILOT) return;
  var P = window.PILOT;
  P.module('horizon', { version: '2', owner: 'HORIZON-47; A6 (WP18)' });

  var R_E = 6378137;
  var TERR_K = 10, TERR_MIN = 2500, TERR_MAX = 9000, TERR_EASE = 14 / 9;
  var ZONE_GROW = 800, ZONE_SLOW = 60;
  var EDGE_IN = 2;
  var FLAT_AGL = 3000;
  var MAX_LEVELS = 18, FAR_CAP = 3.6e6;
  var WIRE = '156,219,255';
  var FEATHER = [0.16, 0.34, 0.55, 0.78];
  var LIT_FAINT = 0.2, EDGE_BAND = 0.22, BUCKETS = 6;
  var OFF = /[?&]horizon=0(?:&|#|$)/.test(location.search);

  function horizonDist(h) { h = Math.max(0, +h || 0); return Math.sqrt(2 * R_E * h + h * h); }
  function limbArc(h) { h = Math.max(0, +h || 0); return R_E * Math.acos(R_E / (R_E + h)); }
  function curve(d) {
    var t = d / R_E, s = Math.sin(t / 2);
    return [t > 1e-9 ? Math.sin(t) / t : 1, 2 * R_E * s * s];
  }
  function smooth(a, b, x) { var t = x <= a ? 0 : x >= b ? 1 : (x - a) / (b - a); return t * t * (3 - 2 * t); }
  function fadeAt(d, far) { return 1 - smooth(far * 0.5, far, d); }
  function terrZone(agl) { var a = Math.min(TERR_MAX, Math.max(TERR_MIN, TERR_K * (+agl || 0))); return [a, a * TERR_EASE]; }
  function terrW(d, zone) { zone = zone || ZONE_MAX; return 1 - smooth(zone[0], zone[1], d); }
  var ZONE_MAX = [TERR_MAX, TERR_MAX * TERR_EASE];
  function plan(agl, alt, n) {
    agl = Math.max(2, +agl || 0); alt = Math.max(agl, +alt || 0); n = n || 8;
    var s0 = 25 * Math.pow(2, Math.max(0, Math.floor(Math.log(agl / 200) / Math.LN2))), far = Math.min(FAR_CAP, Math.max(15000, limbArc(alt) * 1.04));
    var L = [];
    for (var k = 0; k < MAX_LEVELS; k++) { var s = s0 * Math.pow(2, k); L.push({ s: s, half: n * s }); if (n * s >= far) break; }
    return { s0: s0, n: n, far: far, levels: L };
  }

  var S = { on: !OFF, cache: [], gen: 0, darkWire: false, noImagery: false, v: null,
            stat: { levels: 0, segs: 0, drawn: 0, culled: 0, far: 0, s0: 0, lit: false, feather: 0, limb: false, ms: 0, hy: 0, datum: 0, reused: false } };
  var POS = { x: NaN, y: NaN, z: NaN, far: -1, ver: 0 };
  var LITV = { x0: NaN, y0: NaN, x1: NaN, y1: NaN, n: -1, sum: NaN, ver: 0, box: 0, boxPrev: 0, boxAt: 0 };
  var DR = { lit: null, margin: 0, zone: ZONE_MAX };
  var D = { m: 0, e: 0, lat: 0, lon: 0, t: 0, flat: null, ok: false, jump: true };
  var ZN = { r: TERR_MIN, t: 0, z: [TERR_MIN, TERR_MIN * TERR_EASE] };
  P.on('origin', function () { S.cache = []; S.gen++; POS.x = NaN; LITV.n = -1; });
  P.on('dark:state', function (o) { S.darkWire = !!(o && o.on && o.ground === 'wire'); });
  P.on('view:compose', function (o) { S.noImagery = !!(o && o.imagery === 'off'); });

  function datum(v, now) {
    var c = v.cam, flat = c.agl > FLAT_AGL, g = flat ? 0 : c.alt - c.agl;
    if (!isFinite(g)) g = 0;
    D.jump = !D.ok;
    if (!D.ok || flat !== D.flat) D.e = g;
    else {
      var ds = Math.hypot((c.lat - D.lat) * 111320, (c.lon - D.lon) * 111320 * Math.cos(c.lat * Math.PI / 180)), dt = (now - D.t) / 1000;
      if (!(ds <= 5000) || !(dt >= 0 && dt <= 5)) { D.e = g; D.jump = true; }
      else D.e += (g - D.e) * (1 - Math.exp(-(ds / 2000 + dt / 3)));
    }
    D.lat = c.lat; D.lon = c.lon; D.t = now; D.flat = flat; D.ok = true;
    D.m = Math.round(D.e * 10) / 10;
    return D.m;
  }

  function zoneNow(v, now) {
    var c = v.cam, want = Math.min(TERR_MAX, Math.max(TERR_MIN, TERR_K * (+c.agl || 0))), dt = (now - ZN.t) / 1000; ZN.t = now;
    if (D.flat || D.jump) ZN.r = TERR_MIN;
    else if (!(want > ZN.r)) ZN.r = want;
    else if (!(c.speed > ZONE_SLOW) && dt > 0 && dt < 0.5) ZN.r = Math.min(want, ZN.r + ZONE_GROW * dt);
    if (ZN.z[0] !== ZN.r) ZN.z = [ZN.r, ZN.r * TERR_EASE];
    return ZN.z;
  }
  var TW = [0, 0];
  function gnd(x, y) { var ll = P.toLatLon(x, y), z = +P.ground(ll[0], ll[1]); return isFinite(z) ? z : NaN; }
  function drapeAt(x, y, camx, camy) {
    var T = 0, Wt = 0, wr = terrW(Math.hypot(x - camx, y - camy), DR.zone), L = DR.lit, h = NaN;
    if (wr > 0) { h = gnd(x, y); if (h === h) { T = wr * h; Wt = wr; } }
    if (L && wr < 1) {
      var cx = x < L.x0 ? L.x0 : x > L.x1 ? L.x1 : x, cy = y < L.y0 ? L.y0 : y > L.y1 ? L.y1 : y;
      var wl = (1 - wr) * (1 - smooth(0, DR.margin, Math.hypot(x - cx, y - cy)));
      if (wl > 0) {
        if (!(wr > 0 && cx === x && cy === y)) h = gnd(Math.min(L.x1 - EDGE_IN, Math.max(L.x0 + EDGE_IN, cx)), Math.min(L.y1 - EDGE_IN, Math.max(L.y0 + EDGE_IN, cy)));
        if (h === h) { T += wl * h; Wt += wl; }
      }
    }
    TW[0] = T; TW[1] = Wt;
  }
  function buildLevel(L, cxk, cyk, hole, camx, camy, drape) {
    var s = L.s, n = Math.round(L.half / s), out = [], wts = drape && P.ground ? [] : null, major = s * 4;
    var inHole = function (x, y) { return hole && Math.abs(x - hole[0]) < hole[2] - 1e-6 && Math.abs(y - hole[1]) < hole[2] - 1e-6; };
    for (var i = -n; i <= n; i++) {
      var a = i * s;
      for (var dir = 0; dir < 2; dir++) {
        var fx = dir ? cxk - n * s : cxk + a, fy = dir ? cyk + a : cyk - n * s, fz = 0, fw = 0;
        if (wts) { drapeAt(fx, fy, camx, camy); fz = TW[0]; fw = TW[1]; }
        var mj = ((dir ? cyk + a : cxk + a) % major + major) % major < 1e-6 ? 1 : 0;
        for (var j = -n; j < n; j++) {
          var b1 = (j + 1) * s, tx = dir ? cxk + b1 : cxk + a, ty = dir ? cyk + a : cyk + b1, tz = 0, tw = 0;
          if (wts) { drapeAt(tx, ty, camx, camy); tz = TW[0]; tw = TW[1]; }
          if (!inHole((fx + tx) / 2, (fy + ty) / 2)) { out.push(fx, fy, fz, tx, ty, tz, mj); if (wts) wts.push(fw, tw); }
          fx = tx; fy = ty; fz = tz; fw = tw;
        }
      }
    }
    var seg = new Float64Array(out);
    if (wts) seg.wt = new Float32Array(wts);
    return seg;
  }
  function levels(v, now, K, lit) {
    var c = v.cam, phone = Math.min(v.w, v.h) < 600, n = phone || (v.lod || 0) >= 2 ? 6 : 8;
    var pl = plan(c.agl, K.zd, n), hole = null, reach = DR.zone[1];
    if (lit) reach = Math.max(reach, Math.hypot(Math.max(Math.abs(lit.x0 - K.x), Math.abs(lit.x1 - K.x)), Math.max(Math.abs(lit.y0 - K.y), Math.abs(lit.y1 - K.y))) + DR.margin);
    S.stat.s0 = pl.s0; S.stat.far = Math.round(pl.far); S.stat.levels = pl.levels.length;
    for (var k = 0; k < pl.levels.length; k++) {
      var L = pl.levels[k], g = 2 * L.s, cxk = Math.round(K.x / g) * g, cyk = Math.round(K.y / g) * g;
      var drape = !D.flat && (hole ? hole[2] : 0) < reach;
      var box = now - LITV.boxAt >= k * 34 ? LITV.box : LITV.boxPrev;
      var key = L.s + ':' + cxk + ':' + cyk + ':' + n + ':' + (hole ? hole.join(',') : '') + ':' + (drape ? Math.floor((now + k * 311) / 2500) + ':' + box : 'flat');
      var e = S.cache[k];
      if (!e || e.key !== key) { S.cache[k] = { key: key, seg: buildLevel(L, cxk, cyk, hole, K.x, K.y, drape), s: L.s, rel: null, bk: null, posV: -1, litV: -1, datum: NaN }; S.gen++; }
      hole = [cxk, cyk, L.half];
    }
    if (S.cache.length !== pl.levels.length) { S.cache.length = pl.levels.length; S.gen++; }
    return pl;
  }

  var KC = { x: 0, y: 0, z: 0, zd: 0, yaw: 0, pitch: 0, r: [0, 0], fw: [0, 0, 0], up: [0, 0, 0], f: 0, w: 0, h: 0 };
  function camera(v) {
    var c = v.cam, q = P.fromLatLon(c.lat, c.lon), yaw = (c.hdg || 0) * Math.PI / 180, pitch = c.pitch || 0, K = KC;
    var sy = Math.sin(yaw), cy = Math.cos(yaw), sp = Math.sin(pitch), cp = Math.cos(pitch);
    K.x = q[0]; K.y = q[1]; K.z = c.alt; K.zd = c.alt; K.yaw = yaw; K.pitch = pitch; K.f = v.f; K.w = v.w; K.h = v.h;
    K.r[0] = cy; K.r[1] = -sy; K.fw[0] = sy * cp; K.fw[1] = cy * cp; K.fw[2] = sp; K.up[0] = -sy * sp; K.up[1] = -cy * sp; K.up[2] = cp;
    return K;
  }
  var NEAR = 2, PXY = [0, 0], F_EPS = 0.02;   // the core eases its focal length without end; under 0.02 px of change no point moves 0.02 px
  function proj(K, x, y, dz) {
    var dx = x - K.x, dy = y - K.y, d = Math.sqrt(dx * dx + dy * dy), t = d / R_E, s = Math.sin(t / 2), c0 = t > 1e-9 ? Math.sin(t) / t : 1;
    dx *= c0; dy *= c0; dz -= 2 * R_E * s * s;
    var cz = dx * K.fw[0] + dy * K.fw[1] + dz * K.fw[2]; if (cz < NEAR) return false;
    PXY[0] = K.w / 2 + (dx * K.r[0] + dy * K.r[1]) * K.f / cz; PXY[1] = K.h / 2 - (dx * K.up[0] + dy * K.up[1] + dz * K.up[2]) * K.f / cz;
    return true;
  }
  function project(K, x, y, z) { return proj(K, x, y, z - K.z) ? [PXY[0], PXY[1]] : null; }

  function litNow() {
    if (S.darkWire || S.noImagery || typeof P.litExtent !== 'function') return null;
    var e = null; try { e = P.litExtent(); } catch (x) { e = null; }
    return e && isFinite(e.x0) && e.x1 > e.x0 && e.y1 > e.y0 ? e : null;
  }
  function litK(lit, x, y) {
    if (!lit || x < lit.x0 || x > lit.x1 || y < lit.y0 || y > lit.y1) return 1;
    var r = lit.rects, inside = false;
    for (var i = 0; i < r.length; i++) if (x >= r[i][0] && x <= r[i][2] && y >= r[i][1] && y <= r[i][3]) { inside = true; break; }
    if (!inside) return 1;
    var band = EDGE_BAND * Math.min(lit.x1 - lit.x0, lit.y1 - lit.y0) / 2, e = Math.min(x - lit.x0, lit.x1 - x, y - lit.y0, lit.y1 - y);
    return LIT_FAINT + (1 - LIT_FAINT) * (1 - smooth(0, band, e));
  }
  function litVersion(lit, now) {
    var n = lit ? lit.rects.length : 0, sum = 0, x0 = lit ? lit.x0 : 0, y0 = lit ? lit.y0 : 0, x1 = lit ? lit.x1 : 0, y1 = lit ? lit.y1 : 0;
    for (var i = 0; i < n; i++) { var r = lit.rects[i]; sum += r[0] + 2 * r[1] + 3 * r[2] + 5 * r[3]; }
    var sameBox = x0 === LITV.x0 && y0 === LITV.y0 && x1 === LITV.x1 && y1 === LITV.y1 && (n > 0) === (LITV.n > 0);
    if (sameBox && n === LITV.n && sum === LITV.sum) return;
    if (!sameBox) { LITV.boxPrev = LITV.n < 0 ? LITV.box + 1 : LITV.box; LITV.box++; LITV.boxAt = now; }
    LITV.n = n; LITV.sum = sum; LITV.x0 = x0; LITV.y0 = y0; LITV.x1 = x1; LITV.y1 = y1; LITV.ver++;
  }

  function relFor(e, K, far, lit) {
    var sg = e.seg, wt = sg.wt || null, n = sg.length / 7, m = D.m;
    if (!e.rel) { e.rel = new Float64Array(n * 6); e.bk = new Int8Array(n); }
    var rel = e.rel, bk = e.bk;
    for (var q = 0, i = 0, j = 0; q < n; q++, i += 7, j += 6) {
      var dx = sg[i] - K.x, dy = sg[i + 1] - K.y, da = Math.sqrt(dx * dx + dy * dy), t = da / R_E, s = Math.sin(t / 2), c0 = t > 1e-9 ? Math.sin(t) / t : 1;
      rel[j] = dx * c0; rel[j + 1] = dy * c0; rel[j + 2] = (wt ? sg[i + 2] - m * wt[q * 2] : 0) - 2 * R_E * s * s - K.zd;
      dx = sg[i + 3] - K.x; dy = sg[i + 4] - K.y;
      var db = Math.sqrt(dx * dx + dy * dy); t = db / R_E; s = Math.sin(t / 2); c0 = t > 1e-9 ? Math.sin(t) / t : 1;
      rel[j + 3] = dx * c0; rel[j + 4] = dy * c0; rel[j + 5] = (wt ? sg[i + 5] - m * wt[q * 2 + 1] : 0) - 2 * R_E * s * s - K.zd;
      if (da > far || db > far) { bk[q] = -1; continue; }
      var f = fadeAt((da + db) / 2, far) * litK(lit, (sg[i] + sg[i + 3]) / 2, (sg[i + 1] + sg[i + 4]) / 2);
      bk[q] = f < 0.04 ? -1 : Math.min(BUCKETS - 1, Math.floor(f * BUCKETS)) + (sg[i + 6] ? BUCKETS : 0);
    }
    e.posV = POS.ver; e.litV = LITV.ver; e.datum = m;
  }
  var NB = BUCKETS * 2, PA = [], PN = new Int32Array(NB), STYLE = [];
  var FR = { posV: -1, litV: -1, gen: -1, yaw: NaN, pitch: NaN, f: NaN, w: NaN, h: NaN, drawn: 0, total: 0 };
  (function () {
    for (var b = 0; b < NB; b++) {
      var base = b >= BUCKETS ? 0.34 : 0.17, a = base * ((b % BUCKETS) + 0.5) / BUCKETS * (1 + 0.15 * (b % BUCKETS === BUCKETS - 1));
      PA.push(new Float64Array(1024)); STYLE.push('rgba(' + WIRE + ',' + a.toFixed(3) + ')');
    }
  })();
  function place(K) {
    var r0 = K.r[0], r1 = K.r[1], u0 = K.up[0], u1 = K.up[1], u2 = K.up[2], f0 = K.fw[0], f1 = K.fw[1], f2 = K.fw[2], w = K.w, h = K.h, f = K.f, hw = w / 2, hh = h / 2;
    var drawn = 0, total = 0, b;
    for (b = 0; b < NB; b++) PN[b] = 0;
    for (var k = 0; k < S.cache.length; k++) {
      var e = S.cache[k], rel = e.rel, bk = e.bk, n = bk.length; total += n;
      for (var q = 0, j = 0; q < n; q++, j += 6) {
        b = bk[q]; if (b < 0) continue;
        var ex = rel[j], ey = rel[j + 1], ez = rel[j + 2], az = ex * f0 + ey * f1 + ez * f2;
        var gx = rel[j + 3], gy = rel[j + 4], gz = rel[j + 5], bz = gx * f0 + gy * f1 + gz * f2;
        if (az < NEAR && bz < NEAR) continue;
        var ax = ex * r0 + ey * r1, ay = ex * u0 + ey * u1 + ez * u2, bx = gx * r0 + gy * r1, by = gx * u0 + gy * u1 + gz * u2, t;
        if (az < NEAR) { t = (NEAR - az) / (bz - az); ax += (bx - ax) * t; ay += (by - ay) * t; az = NEAR; }
        else if (bz < NEAR) { t = (NEAR - bz) / (az - bz); bx += (ax - bx) * t; by += (ay - by) * t; bz = NEAR; }
        var sx0 = hw + ax * f / az, sy0 = hh - ay * f / az, sx1 = hw + bx * f / bz, sy1 = hh - by * f / bz;
        if ((sx0 < 0 && sx1 < 0) || (sx0 > w && sx1 > w) || (sy0 < 0 && sy1 < 0) || (sy0 > h && sy1 > h)) continue;
        var p = PA[b], o = PN[b];
        if (o + 4 > p.length) { var bigger = new Float64Array(p.length * 2); bigger.set(p); PA[b] = p = bigger; }
        p[o] = sx0; p[o + 1] = sy0; p[o + 2] = sx1; p[o + 3] = sy1; PN[b] = o + 4; drawn++;
      }
    }
    FR.drawn = drawn; FR.total = total;
  }
  function drawWire(g, K, far, lit) {
    var same = true, b;
    for (var k = 0; k < S.cache.length; k++) { var e = S.cache[k]; if (e.posV !== POS.ver || e.litV !== LITV.ver || e.datum !== D.m) { relFor(e, K, far, lit); same = false; } }
    if (!(same && FR.posV === POS.ver && FR.litV === LITV.ver && FR.gen === S.gen && FR.yaw === K.yaw && FR.pitch === K.pitch && Math.abs(FR.f - K.f) <= F_EPS && FR.w === K.w && FR.h === K.h)) {
      place(K); same = false;
      FR.posV = POS.ver; FR.litV = LITV.ver; FR.gen = S.gen; FR.yaw = K.yaw; FR.pitch = K.pitch; FR.f = K.f; FR.w = K.w; FR.h = K.h;
    }
    g.lineWidth = 1;
    for (b = 0; b < NB; b++) {
      var n = PN[b]; if (!n) continue;
      var p = PA[b];
      g.beginPath(); for (var i = 0; i < n; i += 4) { g.moveTo(p[i], p[i + 1]); g.lineTo(p[i + 2], p[i + 3]); }
      g.strokeStyle = STYLE[b]; g.stroke();
    }
    S.stat.segs = FR.total; S.stat.drawn = FR.drawn; S.stat.culled = FR.total - FR.drawn; S.stat.reused = same;
  }

  var FN = 12, FM = FN + 1, FP = 5 * 4 * FM, FSTYLE = FEATHER.map(function (a) { return 'rgba(2,5,7,' + a + ')'; });
  var FE = { box: -1, tick: -1, flat: null, x: new Float64Array(FP), y: new Float64Array(FP), h: new Float64Array(FP), sx: new Float64Array(FP), sy: new Float64Array(FP), ok: new Uint8Array(FP) };
  function drawFeather(g, K, lit, now) {
    var i, j, s, o, flat = D.flat, tick = Math.floor((now + 977) / 2500);
    if (FE.box !== LITV.box) {
      var w = lit.x1 - lit.x0, h = lit.y1 - lit.y0, band = EDGE_BAND * Math.min(w, h) / 2;
      for (j = 0; j < 5; j++) {
        var t = band * j / FEATHER.length, x0 = lit.x0 + t, y0 = lit.y0 + t, x1 = lit.x1 - t, y1 = lit.y1 - t;
        for (s = 0; s < 4; s++) for (i = 0; i <= FN; i++) {
          var u = i / FN; o = (j * 4 + s) * FM + i;
          FE.x[o] = s === 0 ? x0 + (x1 - x0) * u : s === 1 ? x1 : s === 2 ? x1 + (x0 - x1) * u : x0;
          FE.y[o] = s === 0 ? y0 : s === 1 ? y0 + (y1 - y0) * u : s === 2 ? y1 : y1 + (y0 - y1) * u;
        }
      }
      FE.box = LITV.box; FE.tick = -1;
    }
    if (FE.tick !== tick || FE.flat !== flat) {
      for (o = 0; o < FP; o++) FE.h[o] = flat || !P.ground ? NaN : gnd(Math.min(lit.x1 - EDGE_IN, Math.max(lit.x0 + EDGE_IN, FE.x[o])), Math.min(lit.y1 - EDGE_IN, Math.max(lit.y0 + EDGE_IN, FE.y[o])));
      FE.tick = tick; FE.flat = flat;
    }
    var m = D.m, quads = 0;
    for (o = 0; o < FP; o++) {
      var hz = FE.h[o];
      if (proj(K, FE.x[o], FE.y[o], (hz === hz ? hz - m : 0) - K.zd)) { FE.sx[o] = PXY[0]; FE.sy[o] = PXY[1]; FE.ok[o] = 1; } else FE.ok[o] = 0;
    }
    // the feather blends the imagery into the ground around it: near-black on the stylised grid (the default, unchanged),
    // the core's slate gradient when the slate ground view is chosen (TF1)
    var gf = P.groundFill ? P.groundFill() : null;
    for (var r = 0; r < FEATHER.length; r++) {
      var jo = (FEATHER.length - r - 1) * 4, ji = (FEATHER.length - r) * 4;
      g.beginPath();
      for (s = 0; s < 4; s++) for (i = 0; i < FN; i++) {
        var p0 = (jo + s) * FM + i, p1 = p0 + 1, q0 = (ji + s) * FM + i, q1 = q0 + 1;
        if (!FE.ok[p0] || !FE.ok[p1] || !FE.ok[q1] || !FE.ok[q0]) continue;
        g.moveTo(FE.sx[p0], FE.sy[p0]); g.lineTo(FE.sx[p1], FE.sy[p1]); g.lineTo(FE.sx[q1], FE.sy[q1]); g.lineTo(FE.sx[q0], FE.sy[q0]); g.closePath();
        quads++;
      }
      if (gf) { g.globalAlpha = FEATHER[r]; g.fillStyle = gf; g.fill(); g.globalAlpha = 1; } else { g.fillStyle = FSTYLE[r]; g.fill(); }
    }
    S.stat.feather = quads;
  }

  var LN = 64, LB = { z: NaN, pitch: NaN, f: NaN, w: NaN, h: NaN, n: 0, x: new Float64Array(LN + 1), y: new Float64Array(LN + 1), lmin: Infinity, grad: null, g: null, top: NaN, bot: NaN };
  function limbPoints(K, v) {
    var arc = limbArc(Math.max(0, K.zd)), span = Math.min(Math.PI / 2, Math.atan(0.5 * v.w / v.f) + 0.25), n = 0, lmin = Infinity;
    for (var i = 0; i <= LN; i++) {
      var az = K.yaw - span + 2 * span * i / LN;
      if (!proj(K, K.x + Math.sin(az) * arc, K.y + Math.cos(az) * arc, -K.zd) || !(PXY[0] > -v.w && PXY[0] < 2 * v.w)) continue;
      var x = PXY[0], y = PXY[1], j = n++;
      while (j > 0 && LB.x[j - 1] > x) { LB.x[j] = LB.x[j - 1]; LB.y[j] = LB.y[j - 1]; j--; }
      LB.x[j] = x; LB.y[j] = y; if (y < lmin) lmin = y;
    }
    LB.n = n; LB.lmin = lmin; LB.z = K.zd; LB.pitch = K.pitch; LB.f = v.f; LB.w = v.w; LB.h = v.h;
  }
  function drawLimb(g, v, K) {
    var hy = v.h / 2 + Math.tan(K.pitch) * v.f, i;
    S.stat.limb = false; S.stat.hy = Math.round(hy * 10) / 10;
    if (!(LB.z === K.zd && LB.pitch === K.pitch && Math.abs(LB.f - v.f) <= F_EPS && LB.w === v.w && LB.h === v.h)) limbPoints(K, v);
    var n = LB.n, lmin = LB.lmin;
    if (n < 2 || lmin - hy < 1 || lmin < 0 || hy > v.h) return;
    var top = Math.max(0, hy), bot = Math.min(v.h, lmin + 2);
    if (!(LB.grad && LB.g === g && Math.abs(top - LB.top) < 0.5 && Math.abs(bot - LB.bot) < 0.5)) {
      LB.grad = g.createLinearGradient(0, top, 0, bot); LB.grad.addColorStop(0, '#06202a'); LB.grad.addColorStop(1, '#0b3646');
      LB.g = g; LB.top = top; LB.bot = bot;
    }
    g.beginPath(); g.moveTo(LB.x[0], top); for (i = 0; i < n; i++) g.lineTo(LB.x[i], LB.y[i]); g.lineTo(LB.x[n - 1], top); g.closePath();
    g.fillStyle = LB.grad; g.fill();
    g.beginPath(); g.moveTo(LB.x[0], LB.y[0]); for (i = 1; i < n; i++) g.lineTo(LB.x[i], LB.y[i]);
    g.strokeStyle = 'rgba(120,210,255,0.10)'; g.lineWidth = 6; g.stroke();
    g.strokeStyle = 'rgba(150,225,255,0.45)'; g.lineWidth = 1.2; g.stroke();
    S.stat.limb = true;
  }

  var layer = {
    id: 'horizon', title: 'Wireframe ground to the horizon (drawing aid; past the terrain range drawn level with the ground under the camera, unknown not zero)',
    order: 3, visible: S.on, coversGrid: true,
    draw: function (g, v, now) {
      if (!P.cam || !v || !v.f) return;
      S.v = v;
      var t0 = performance.now(), K = camera(v); now = now || t0;
      K.zd = K.z - datum(v, now); S.stat.datum = D.m;
      var eps = Math.max(0.002, 2e-4 * Math.max(1, v.cam.agl));
      if (Math.abs(K.x - POS.x) <= eps && Math.abs(K.y - POS.y) <= eps && Math.abs(K.zd - POS.z) <= eps) { K.x = POS.x; K.y = POS.y; K.zd = POS.z; }
      else { POS.x = K.x; POS.y = K.y; POS.z = K.zd; POS.ver++; }
      var lit = litNow(); S.stat.lit = !!lit; S.stat.feather = 0;
      litVersion(lit, now);
      DR.lit = lit; DR.margin = lit ? Math.min(2000, Math.max(400, 0.25 * Math.min(lit.x1 - lit.x0, lit.y1 - lit.y0) / 2)) : 0; DR.zone = zoneNow(v, now);
      var pl = levels(v, now, K, lit), far = Math.min(Math.max(limbArc(Math.max(0, K.zd)) + 1, 15000), pl.far);
      if (far !== POS.far) { POS.far = far; POS.ver++; }
      drawLimb(g, v, K);
      if (lit) drawFeather(g, K, lit, now);
      drawWire(g, K, far, lit);
      S.stat.ms = S.stat.ms * 0.9 + (performance.now() - t0) * 0.1;
    }
  };
  P.addLayer(layer);

  P.horizon = {
    R: R_E, horizonDist: horizonDist, limbArc: limbArc, curve: curve, plan: plan, fadeAt: fadeAt, terrW: terrW, litK: litK,
    buildLevel: buildLevel, terrZone: terrZone, zone: function () { return ZN.z.slice(); }, FLAT_AGL: FLAT_AGL,
    screen: function (x, y, z) { return S.v ? project(camera(S.v), x, y, z) : null; },
    stats: function () { return JSON.parse(JSON.stringify(S.stat)); },
    on: function () { return layer.visible !== false; },
    set: function (on) { S.on = !!on; if (P.setLayerVisible) P.setLayerVisible('horizon', S.on); else layer.visible = S.on; S.cache = []; S.gen++; P.emit('horizon:state', { on: S.on }); return S.on; }
  };
})();
