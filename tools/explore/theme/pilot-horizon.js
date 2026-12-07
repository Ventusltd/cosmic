/* Pilot horizon wireframe (optional module; Grid Highway lane HORIZON, HORIZON-47).
   A wireframe ground that always reaches the horizon, so the view is never a small lit square in the dark:
   - Nested square rings ("clipmap" levels): spacing doubles ring by ring outwards, so lines stay readable from
     15 m to ~1000 km up and the far ground costs no more than the near ground. Every line of a coarse ring lies on
     a line of the finer ring inside it, so lines run on across ring edges without a step. Lines are fixed to the
     ground (snapped), so they never swim while flying.
   - Earth curvature: each point drops by R(1 - cos(d/R)) and draws in by sin(d/R)/(d/R) at arc distance d from the
     camera (R = 6378.137 km, the shared grid-distance-maths radius); nothing past the geometric horizon is drawn.
     High up, the true horizon (the limb) sits below the flat-earth horizon line the core sky uses: the band between
     them is painted as sky and the limb gets a faint glow line.
   - Fades with distance to the horizon, so the far grid does not pile up into a bright band.
   - Seam: drapes on PILOT.ground (AWS terrain, and LiDAR where pilot-lidar.js blends it in) within ~10 km, easing
     to sea level beyond, the same heights the imagery uses. Over the lit imagery (core hook PILOT.litExtent) the
     wire is faint; towards the imagery's edge a dark feather fades the imagery out into the wire ground, which
     carries on at full strength beyond. Inside DARK GRID's WIRE ground the whole wire draws at full strength.
   Honest labels: a drawing aid. Heights beyond the terrain range are drawn at sea level (unknown, not zero).
   ?horizon=0 turns it off; PILOT.horizon.set(false) too. Pure helpers on PILOT.horizon for tests. No animation. */
(function () {
  'use strict';
  if (!window.PILOT) return;
  var P = window.PILOT, W = window;
  P.module('horizon', { version: '1', owner: 'HORIZON-47' });

  var R_E = 6378137;                      // metres; grid-distance-maths R_ATLAS (never 6371.0088)
  var TERR_IN = 9000, TERR_OUT = 14000;   // terrain drape full inside, eased to sea level by (metres from camera)
  var MAX_LEVELS = 18, FAR_CAP = 3.6e6;
  var WIRE = '156,219,255';               // site-world MAJOR #9cdbff, as DARK GRID's wire ground
  var FEATHER = [0.16, 0.34, 0.55, 0.78]; // dark over the imagery's outer band, inner ring to outer ring
  var LIT_FAINT = 0.2, EDGE_BAND = 0.22, BUCKETS = 6;
  var OFF = /[?&]horizon=0(?:&|#|$)/.test(location.search);

  // ---------- pure helpers (exported for tests) ----------
  function horizonDist(h) { h = Math.max(0, +h || 0); return Math.sqrt(2 * R_E * h + h * h); }   // line of sight to the limb
  function limbArc(h) { h = Math.max(0, +h || 0); return R_E * Math.acos(R_E / (R_E + h)); }      // arc distance to the limb
  function curve(d) {   // arc distance d -> [horizontal scale, drop]
    var t = d / R_E, s = Math.sin(t / 2);
    return [t > 1e-9 ? Math.sin(t) / t : 1, 2 * R_E * s * s];
  }
  function smooth(a, b, x) { var t = x <= a ? 0 : x >= b ? 1 : (x - a) / (b - a); return t * t * (3 - 2 * t); }
  function fadeAt(d, far) { return 1 - smooth(far * 0.5, far, d); }   // alpha factor with distance
  function terrW(d) { return 1 - smooth(TERR_IN, TERR_OUT, d); }
  // level plan: s0 grows with height (power of two from 25 m); n lines each side per ring; rings double until the far edge
  function plan(agl, alt, n) {
    agl = Math.max(2, +agl || 0); alt = Math.max(agl, +alt || 0); n = n || 8;
    var s0 = 25 * Math.pow(2, Math.max(0, Math.floor(Math.log(agl / 200) / Math.LN2))), far = Math.min(FAR_CAP, Math.max(15000, limbArc(alt) * 1.04));
    var L = [];
    for (var k = 0; k < MAX_LEVELS; k++) { var s = s0 * Math.pow(2, k); L.push({ s: s, half: n * s }); if (n * s >= far) break; }
    return { s0: s0, n: n, far: far, levels: L };
  }

  // ---------- state ----------
  var S = { on: !OFF, cache: [], darkWire: false, stat: { levels: 0, segs: 0, drawn: 0, culled: 0, far: 0, s0: 0, lit: false, feather: 0, limb: false, ms: 0 } };
  P.on('origin', function () { S.cache = []; });
  P.on('dark:state', function (o) { S.darkWire = !!(o && o.on && o.ground === 'wire'); });

  function height(x, y, cx0, cy0) {   // terrain drape near the camera, eased to sea level further out
    var w = terrW(Math.hypot(x - cx0, y - cy0)); if (w <= 0 || !P.ground) return 0;
    var ll = P.toLatLon(x, y), z = +P.ground(ll[0], ll[1]);
    return isFinite(z) ? z * w : 0;
  }
  // one ring: lines every s inside [-half, half] round its snapped centre, minus the finer ring's square (hole)
  function buildLevel(L, cxk, cyk, hole, camx, camy, drape) {
    var s = L.s, n = Math.round(L.half / s), out = [], major = s * 4;
    var inHole = function (x, y) { return hole && Math.abs(x - hole[0]) < hole[2] - 1e-6 && Math.abs(y - hole[1]) < hole[2] - 1e-6; };
    var hz = function (x, y) { return drape ? height(x, y, camx, camy) : 0; };
    for (var i = -n; i <= n; i++) {
      var a = i * s;
      for (var dir = 0; dir < 2; dir++) {
        var fx = dir ? cxk - n * s : cxk + a, fy = dir ? cyk + a : cyk - n * s, fz = hz(fx, fy);
        var mj = ((dir ? cyk + a : cxk + a) % major + major) % major < 1e-6 ? 1 : 0;
        for (var j = -n; j < n; j++) {
          var b1 = (j + 1) * s, tx = dir ? cxk + b1 : cxk + a, ty = dir ? cyk + a : cyk + b1, tz = hz(tx, ty);
          if (!inHole((fx + tx) / 2, (fy + ty) / 2)) out.push(fx, fy, fz, tx, ty, tz, mj);
          fx = tx; fy = ty; fz = tz;
        }
      }
    }
    return new Float64Array(out);
  }
  function levels(v, now, cam) {
    var c = v.cam, phone = Math.min(v.w, v.h) < 600, n = phone || (v.lod || 0) >= 2 ? 6 : 8;
    var pl = plan(c.agl, cam.z, n), hole = null, refresh = Math.floor(now / 2500);
    S.stat.s0 = pl.s0; S.stat.far = Math.round(pl.far); S.stat.levels = pl.levels.length;
    var res = [];
    for (var k = 0; k < pl.levels.length; k++) {
      var L = pl.levels[k], g = 2 * L.s, cxk = Math.round(cam.x / g) * g, cyk = Math.round(cam.y / g) * g;
      var drape = (hole ? hole[2] : 0) < TERR_OUT && c.agl < 9000;   // only rings that reach into the terrain zone
      var key = L.s + ':' + cxk + ':' + cyk + ':' + n + ':' + (hole ? hole.join(',') : '') + ':' + (drape ? refresh : 'flat');
      var e = S.cache[k];
      if (!e || e.key !== key) S.cache[k] = e = { key: key, seg: buildLevel(L, cxk, cyk, hole, cam.x, cam.y, drape), s: L.s };
      res.push(e);
      hole = [cxk, cyk, L.half];
    }
    S.cache.length = pl.levels.length;
    return { list: res, plan: pl };
  }

  // camera transform (same basis and screen mapping as the core; checked against v.projectXYZ in the test)
  // Built from the frame's view (v.cam), not PILOT.cam, so it matches the core even if a module moves the camera mid-frame.
  function camera(v) {
    var c = v.cam, q = P.fromLatLon(c.lat, c.lon), yaw = (c.hdg || 0) * Math.PI / 180, pitch = c.pitch || 0;
    var sy = Math.sin(yaw), cy = Math.cos(yaw), sp = Math.sin(pitch), cp = Math.cos(pitch);
    return { x: q[0], y: q[1], z: c.alt, yaw: yaw, pitch: pitch, r: [cy, -sy], fw: [sy * cp, cy * cp, sp], up: [-sy * sp, -cy * sp, cp], f: v.f, w: v.w, h: v.h };
  }
  function toCam(K, x, y, z, out) {   // world point -> camera coords with curvature applied; returns arc distance
    var dx = x - K.x, dy = y - K.y, d = Math.sqrt(dx * dx + dy * dy), cv = curve(d);
    dx *= cv[0]; dy *= cv[0]; var dz = z - cv[1] - K.z;
    out[0] = dx * K.r[0] + dy * K.r[1];
    out[1] = dx * K.up[0] + dy * K.up[1] + dz * K.up[2];
    out[2] = dx * K.fw[0] + dy * K.fw[1] + dz * K.fw[2];
    return d;
  }
  var NEAR = 2, A = [0, 0, 0], B = [0, 0, 0];
  function segTo(K, path) {   // clip A-B at the near plane, add to path; false when behind or off screen
    var a = A, b = B;
    if (a[2] < NEAR && b[2] < NEAR) return false;
    var ax = a[0], ay = a[1], az = a[2], bx = b[0], by = b[1], bz = b[2], t;
    if (az < NEAR) { t = (NEAR - az) / (bz - az); ax += (bx - ax) * t; ay += (by - ay) * t; az = NEAR; }
    else if (bz < NEAR) { t = (NEAR - bz) / (az - bz); bx += (ax - bx) * t; by += (ay - by) * t; bz = NEAR; }
    var sx0 = K.w / 2 + ax * K.f / az, sy0 = K.h / 2 - ay * K.f / az, sx1 = K.w / 2 + bx * K.f / bz, sy1 = K.h / 2 - by * K.f / bz;
    if ((sx0 < 0 && sx1 < 0) || (sx0 > K.w && sx1 > K.w) || (sy0 < 0 && sy1 < 0) || (sy0 > K.h && sy1 > K.h)) return false;
    path.push(sx0, sy0, sx1, sy1); return true;
  }
  function project(K, x, y, z) { var c = [0, 0, 0]; toCam(K, x, y, z, c); if (c[2] < NEAR) return null; return [K.w / 2 + c[0] * K.f / c[2], K.h / 2 - c[1] * K.f / c[2]]; }

  // lit imagery: core hook PILOT.litExtent() -> { x0, y0, x1, y1, rects: [[x0, y0, x1, y1], ...] } local metres, or null
  function litNow() {
    if (S.darkWire || typeof P.litExtent !== 'function') return null;
    var e = null; try { e = P.litExtent(); } catch (x) { e = null; }
    return e && isFinite(e.x0) && e.x1 > e.x0 && e.y1 > e.y0 ? e : null;
  }
  function litK(lit, x, y) {   // wire strength factor: faint over imagery, rising over its outer band, full outside
    if (!lit) return 1;
    var r = lit.rects, inside = false;
    for (var i = 0; i < r.length; i++) if (x >= r[i][0] && x <= r[i][2] && y >= r[i][1] && y <= r[i][3]) { inside = true; break; }
    if (!inside) return 1;
    var band = EDGE_BAND * Math.min(lit.x1 - lit.x0, lit.y1 - lit.y0) / 2, e = Math.min(x - lit.x0, lit.x1 - x, y - lit.y0, lit.y1 - y);
    return LIT_FAINT + (1 - LIT_FAINT) * (1 - smooth(0, band, e));
  }

  function drawWire(g, v, K, lv, lit, far) {
    var paths = [], i, b;
    for (b = 0; b < BUCKETS * 2; b++) paths.push([]);
    var drawn = 0, culled = 0, total = 0;
    for (var k = 0; k < lv.list.length; k++) {
      var sg = lv.list[k].seg;
      for (i = 0; i < sg.length; i += 7) {
        total++;
        var da = toCam(K, sg[i], sg[i + 1], sg[i + 2], A), db = toCam(K, sg[i + 3], sg[i + 4], sg[i + 5], B);
        if (da > far || db > far) { culled++; continue; }   // past the limb: hidden by the earth
        var mx = (sg[i] + sg[i + 3]) / 2, my = (sg[i + 1] + sg[i + 4]) / 2;
        var f = fadeAt((da + db) / 2, far) * litK(lit, mx, my); if (f < 0.04) { culled++; continue; }
        var bk = Math.min(BUCKETS - 1, Math.floor(f * BUCKETS)) + (sg[i + 6] ? BUCKETS : 0);
        if (segTo(K, paths[bk])) drawn++; else culled++;
      }
    }
    g.lineWidth = 1;
    for (b = 0; b < paths.length; b++) {
      var p = paths[b]; if (!p.length) continue;
      var base = b >= BUCKETS ? 0.34 : 0.17, a = base * ((b % BUCKETS) + 0.5) / BUCKETS * (1 + 0.15 * (b % BUCKETS === BUCKETS - 1));
      g.beginPath(); for (i = 0; i < p.length; i += 4) { g.moveTo(p[i], p[i + 1]); g.lineTo(p[i + 2], p[i + 3]); }
      g.strokeStyle = 'rgba(' + WIRE + ',' + a.toFixed(3) + ')'; g.stroke();
    }
    S.stat.segs = total; S.stat.drawn = drawn; S.stat.culled = culled;
  }

  // feather: dark rings over the imagery's outer band, on the ground plane, so the imagery fades into the wire ground
  function drawFeather(g, v, K, lit) {
    var w = lit.x1 - lit.x0, h = lit.y1 - lit.y0, band = EDGE_BAND * Math.min(w, h) / 2, N = 12, quads = 0;
    var agl = v.cam.agl, zf = function (x, y) { return agl > 3000 ? 0 : height(x, y, K.x, K.y); };   // as the imagery: flat above 3 km
    // the feather blends the imagery into the ground around it: near-black on the stylised grid (the default, unchanged),
    // the core's slate gradient when the slate ground view is chosen (TF1's hunk, ported onto train 4b's horizon by I3)
    var gf = P.groundFill ? P.groundFill() : null;
    for (var r = 0; r < FEATHER.length; r++) {
      var t0 = band * (FEATHER.length - r) / FEATHER.length, t1 = band * (FEATHER.length - r - 1) / FEATHER.length;   // insets from the edge
      var o = [lit.x0 + t1, lit.y0 + t1, lit.x1 - t1, lit.y1 - t1], q = [lit.x0 + t0, lit.y0 + t0, lit.x1 - t0, lit.y1 - t0];
      g.beginPath();
      // four sides; each side split into N quads between the outer (o) and inner (q) rectangles
      var sides = [[o[0], o[1], o[2], o[1], q[0], q[1], q[2], q[1]], [o[2], o[1], o[2], o[3], q[2], q[1], q[2], q[3]],
                   [o[2], o[3], o[0], o[3], q[2], q[3], q[0], q[3]], [o[0], o[3], o[0], o[1], q[0], q[3], q[0], q[1]]];
      for (var s = 0; s < 4; s++) {
        var e = sides[s];
        for (var i = 0; i < N; i++) {
          var u0 = i / N, u1 = (i + 1) / N;
          var P0 = [e[0] + (e[2] - e[0]) * u0, e[1] + (e[3] - e[1]) * u0], P1 = [e[0] + (e[2] - e[0]) * u1, e[1] + (e[3] - e[1]) * u1];
          var Q1 = [e[4] + (e[6] - e[4]) * u1, e[5] + (e[7] - e[5]) * u1], Q0 = [e[4] + (e[6] - e[4]) * u0, e[5] + (e[7] - e[5]) * u0];
          var pts = [P0, P1, Q1, Q0].map(function (p) { return project(K, p[0], p[1], zf(p[0], p[1])); });
          if (!pts[0] || !pts[1] || !pts[2] || !pts[3]) continue;
          g.moveTo(pts[0][0], pts[0][1]); g.lineTo(pts[1][0], pts[1][1]); g.lineTo(pts[2][0], pts[2][1]); g.lineTo(pts[3][0], pts[3][1]); g.closePath();
          quads++;
        }
      }
      if (gf) { g.globalAlpha = FEATHER[r]; g.fillStyle = gf; g.fill(); g.globalAlpha = 1; } else { g.fillStyle = 'rgba(2,5,7,' + FEATHER[r] + ')'; g.fill(); }
    }
    S.stat.feather = quads;
  }

  // limb: above ~1 px of dip, paint the band between the flat horizon line and the true horizon as sky; glow line
  function drawLimb(g, v, K) {
    var alt = Math.max(0, K.z), arc = limbArc(alt), pts = [], N = 64;
    var hy = v.h / 2 + Math.tan(K.pitch) * v.f, span = Math.min(Math.PI / 2, Math.atan(0.5 * v.w / v.f) + 0.25);   // just past the view's sides
    for (var i = 0; i <= N; i++) {
      var az = K.yaw - span + 2 * span * i / N, p = project(K, K.x + Math.sin(az) * arc, K.y + Math.cos(az) * arc, 0);
      if (p && p[0] > -v.w && p[0] < 2 * v.w) pts.push(p);
    }
    S.stat.limb = false; S.stat.hy = Math.round(hy * 10) / 10;
    if (pts.length < 2) return;
    var lmin = Infinity; pts.forEach(function (p) { lmin = Math.min(lmin, p[1]); });
    if (lmin - hy < 1 || lmin < 0 || hy > v.h) return;
    pts.sort(function (a, b) { return a[0] - b[0]; });
    var top = Math.max(0, hy), gr = g.createLinearGradient(0, top, 0, Math.min(v.h, lmin + 2));
    gr.addColorStop(0, '#06202a'); gr.addColorStop(1, '#0b3646');
    g.beginPath(); g.moveTo(pts[0][0], top); pts.forEach(function (p) { g.lineTo(p[0], p[1]); }); g.lineTo(pts[pts.length - 1][0], top); g.closePath();
    g.fillStyle = gr; g.fill();
    g.beginPath(); pts.forEach(function (p, j) { if (j) g.lineTo(p[0], p[1]); else g.moveTo(p[0], p[1]); });
    g.strokeStyle = 'rgba(120,210,255,0.10)'; g.lineWidth = 6; g.stroke();
    g.strokeStyle = 'rgba(150,225,255,0.45)'; g.lineWidth = 1.2; g.stroke();
    S.stat.limb = true;
  }

  var layer = {
    id: 'horizon', title: 'Wireframe ground to the horizon (drawing aid; heights past the terrain range drawn at sea level, unknown not zero)',
    order: 3, visible: S.on, coversGrid: true,
    draw: function (g, v, now) {
      if (!P.cam || !v || !v.f) return;
      S.v = v;
      var t0 = performance.now(), K = camera(v), lv = levels(v, now || t0, K), far = limbArc(Math.max(0, K.z)) * 1.0 + 1;
      far = Math.max(far, 15000);
      var lit = litNow(); S.stat.lit = !!lit; S.stat.feather = 0;
      drawLimb(g, v, K);
      if (lit) drawFeather(g, v, K, lit);
      drawWire(g, v, K, lv, lit, Math.min(far, lv.plan.far));
      S.stat.ms = S.stat.ms * 0.9 + (performance.now() - t0) * 0.1;
    }
  };
  P.addLayer(layer);

  P.horizon = {
    R: R_E, horizonDist: horizonDist, limbArc: limbArc, curve: curve, plan: plan, fadeAt: fadeAt, terrW: terrW, litK: litK,
    buildLevel: buildLevel,
    screen: function (x, y, z) { return S.v ? project(camera(S.v), x, y, z) : null; },   // with curvature; tests compare with the core
    stats: function () { return JSON.parse(JSON.stringify(S.stat)); },
    on: function () { return layer.visible !== false; },
    set: function (on) { S.on = !!on; if (P.setLayerVisible) P.setLayerVisible('horizon', S.on); else layer.visible = S.on; S.cache = []; P.emit('horizon:state', { on: S.on }); return S.on; }
  };
})();
