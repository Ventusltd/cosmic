/* Explore Code Pilot (HOTBAR-36): fly over the real places the estate's code names.
   Plain script, no libraries, no CDN. Canvas 2D renderer with a pinhole camera in local metres.

   Places come only from places.json (theme/pilot.py): coordinates written in the estate's code files, each with
   the files that mention it and their keys. Grid lines and substations round a place are OpenStreetMap (ODbL) as
   published in the GridAtlas atlas-v9 release. Nothing here invents a location.

   Reused from the owner's own code (Ventusltd/globalgrid2050, MIT):
   - lattice(), attach(), KV and the vertex/infill tower rules: globalgrid2050@9a12d0e24526a90dc1c75ac7d372c95e58d0c8ad
     energy-transition-simulator/202610290235/mod/pylons-real.js (copied, adapted to this renderer; tower shapes and
     sag are ESTIMATED by voltage class there and here; towers are ASSUMED at mapped line vertices).
   - ease() and turn() for the arrival flight: globalgrid2050@9a12d0e24526a90dc1c75ac7d372c95e58d0c8ad
     solar-design-studio/202609271853-site-world/world/arrival.mjs.
   - Tile sources and credits as in globalgrid2050@9a12d0e24526a90dc1c75ac7d372c95e58d0c8ad
     energy-transition-simulator/202609282123/overlay.html lines 43-46 (Esri World Imagery; AWS Terrain Tiles).
   External hosts (pilot page only) are listed in HOSTS.md. Offline, the ground is a stylised grid. */
(function () {
  'use strict';
  var D = document, W = window;
  var REDUCED = W.matchMedia && W.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var SAT = 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}';
  var DEM = 'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png';
  var CREDIT = { sat: 'Imagery: Esri, Maxar, Earthstar Geographics', dem: 'Terrain: AWS Terrain Tiles (open)',
                 osm: 'Grid lines and substations © OpenStreetMap contributors, ODbL', off: 'Imagery offline: stylised grid' };
  var NO_NET = /[?&]offline=1/.test(location.search);

  // ---- from arrival.mjs (owner): smooth start/stop, shortest turn
  var ease = function (u) { return u * u * u * (u * (u * 6 - 15) + 10); };
  var turn = function (from, to) { var d = (to - from) % (2 * Math.PI); return d > Math.PI ? d - 2 * Math.PI : d < -Math.PI ? d + 2 * Math.PI : d; };

  // ---- from pylons-real.js (owner): estimated geometry by voltage class
  var KV = {
    '400': { H: 50, base: 6.0, armZ: [0.62, 0.77, 0.92], arm: [10.5, 12.0, 9.0], ins: 4.5, span: 360, a: 1500, col: '#4080ff' },
    '275': { H: 46, base: 5.5, armZ: [0.62, 0.77, 0.92], arm: [9.5, 11.0, 8.2], ins: 3.4, span: 340, a: 1400, col: '#ff4d4d' },
    '132': { H: 27, base: 3.2, armZ: [0.60, 0.76, 0.92], arm: [4.6, 5.3, 4.1], ins: 1.8, span: 280, a: 1100, col: '#33e666' }
  };
  var MERGE_M = 60, SEG = 10;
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
  function attach(g) { var P = []; g.armZ.forEach(function (f, k) { [-1, 1].forEach(function (s) { P.push([s * g.arm[k], f * g.H - g.ins]); }); }); P.push([0, g.H]); return P; }
  Object.keys(KV).forEach(function (k) { KV[k].lat = lattice(KV[k]); KV[k].att = attach(KV[k]); });

  // ---- state
  var cv = D.getElementById('pv'), cx = cv.getContext('2d');
  var $ = function (id) { return D.getElementById(id); };
  var DATA = null, P = null, idx = 0;
  var cam = { x: 0, y: -900, z: 260, yaw: 0, pitch: -0.32, speed: 0 };   // metres, radians, m/s
  var input = { yaw: 0, pitch: 0, thr: 0, lift: 0 };
  var flight = null, t0 = performance.now(), last = t0, built = 0;
  var satFails = 0, demFails = 0, inflight = 0;
  var tiles = {}, dems = {}, satOK = false, demOK = false, satTried = false;
  var towers = [], subs = [], beacon = null;
  var lat0 = 0, lon0 = 0, kx = 1;

  function toLocal(lat, lon) { return [(lon - lon0) * kx, (lat - lat0) * 111320]; }
  function toLL(x, y) { return [lat0 + y / 111320, lon0 + x / kx]; }

  // ---- terrain height (Terrarium, z12) or 0
  var DZ = 12;
  function tileXY(lat, lon, z) { var n = Math.pow(2, z), x = (lon + 180) / 360 * n, r = lat * Math.PI / 180;
    return [x, (1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * n]; }
  function tileLL(x, y, z) { var n = Math.pow(2, z), lon = x / n * 360 - 180, r = Math.atan(Math.sinh(Math.PI * (1 - 2 * y / n))); return [r * 180 / Math.PI, lon]; }
  function loadDem(tx, ty) {
    var k = tx + '/' + ty; if (dems[k] || NO_NET || (demFails >= 3 && !demOK)) return;
    dems[k] = { ok: false };
    var im = new Image(); im.crossOrigin = 'anonymous';
    im.onload = function () {
      try { var c = D.createElement('canvas'); c.width = c.height = 256; var g = c.getContext('2d'); g.drawImage(im, 0, 0);
        var d = g.getImageData(0, 0, 256, 256).data, h = new Float32Array(65536);
        for (var i = 0; i < 65536; i++) h[i] = d[i * 4] * 256 + d[i * 4 + 1] + d[i * 4 + 2] / 256 - 32768;
        dems[k] = { ok: true, h: h }; demOK = true; credits(); } catch (e) { dems[k] = { ok: false, err: 1 }; }
    };
    im.onerror = function () { dems[k] = { ok: false, err: 1 }; demFails++; };
    im.src = DEM.replace('{z}', DZ).replace('{x}', tx).replace('{y}', ty);
  }
  function ground(x, y) {
    if (!demOK) return 0;
    var ll = toLL(x, y), t = tileXY(ll[0], ll[1], DZ), tx = Math.floor(t[0]), ty = Math.floor(t[1]);
    var d = dems[tx + '/' + ty]; if (!d || !d.ok) { loadDem(tx, ty); return 0; }
    var px = Math.min(255, Math.max(0, Math.floor((t[0] - tx) * 256))), py = Math.min(255, Math.max(0, Math.floor((t[1] - ty) * 256)));
    return Math.max(0, d.h[py * 256 + px]);
  }

  // ---- imagery tiles (z15 round the camera)
  var SZ = 15;
  function tileImg(x, y) {
    var k = x + '/' + y; if (tiles[k]) return tiles[k];
    if (!NO_NET && !satOK && satFails < 8 && inflight >= 3) return { ok: false };   // probe gently until one tile works
    var t = tiles[k] = { im: new Image(), ok: false };
    if (NO_NET || (satFails >= 8 && !satOK)) return t;
    inflight++;
    satTried = true;
    t.im.crossOrigin = 'anonymous';
    t.im.onload = function () { inflight--; t.ok = true; if (!satOK) { satOK = true; credits(); } };
    t.im.onerror = function () { inflight--; t.err = true; satFails++; credits(); };
    t.im.src = SAT.replace('{z}', SZ).replace('{y}', y).replace('{x}', x);
    var ll = tileLL(x, y, SZ), ll2 = tileLL(x + 1, y + 1, SZ);
    t.nw = toLocal(ll[0], ll[1]); t.se = toLocal(ll2[0], ll2[1]);
    return t;
  }

  // ---- camera projection
  var Wd = 0, Ht = 0, F = 0, basis = null;
  function setBasis() {
    var sy = Math.sin(cam.yaw), cy = Math.cos(cam.yaw), sp = Math.sin(cam.pitch), cp = Math.cos(cam.pitch);
    var f = [sy, cy, 0], r = [cy, -sy, 0];
    basis = { r: r, fw: [f[0] * cp, f[1] * cp, sp], up: [-f[0] * sp, -f[1] * sp, cp] };
  }
  function cam3(x, y, z) {
    var dx = x - cam.x, dy = y - cam.y, dz = z - cam.z, b = basis;
    return [dx * b.r[0] + dy * b.r[1], dx * b.up[0] + dy * b.up[1] + dz * b.up[2], dx * b.fw[0] + dy * b.fw[1] + dz * b.fw[2]];
  }
  var NEAR = 2;
  function scr(c) { return [Wd / 2 + c[0] * F / c[2], Ht / 2 - c[1] * F / c[2]]; }
  function seg(a, b) {   // a, b camera coords; clip at near plane; returns screen pair or null
    if (a[2] < NEAR && b[2] < NEAR) return null;
    if (a[2] < NEAR) { var t = (NEAR - a[2]) / (b[2] - a[2]); a = [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, NEAR]; }
    else if (b[2] < NEAR) { t = (NEAR - b[2]) / (a[2] - b[2]); b = [b[0] + (a[0] - b[0]) * t, b[1] + (a[1] - b[1]) * t, NEAR]; }
    return [scr(a), scr(b)];
  }
  function line3(p, q) { var s = seg(cam3(p[0], p[1], p[2]), cam3(q[0], q[1], q[2])); if (!s) return; cx.moveTo(s[0][0], s[0][1]); cx.lineTo(s[1][0], s[1][1]); }

  // ---- build the place: towers along its real lines, substations, beacon
  function dist(a, b) { return Math.hypot(b[0] - a[0], b[1] - a[1]); }
  function buildPlace() {
    lat0 = P.lat; lon0 = P.lon; kx = 111320 * Math.cos(lat0 * Math.PI / 180);
    tiles = {}; towers = []; subs = [];
    (P.lines || []).forEach(function (ln) {
      var g = KV[ln.kv]; if (!g) return;
      var pts = ln.c.map(function (q) { return toLocal(q[1], q[0]); });
      var Pk = []; pts.forEach(function (p) { if (!Pk.length || dist(Pk[Pk.length - 1].p, p) >= MERGE_M) Pk.push({ p: p, est: false }); });
      var T = [];
      for (var i = 0; i < Pk.length; i++) {
        T.push(Pk[i]);
        if (i + 1 < Pk.length) { var d = dist(Pk[i].p, Pk[i + 1].p), n = Math.round(d / g.span) - 1;
          for (var k = 1; k <= n; k++) { var t = k / (n + 1), a = Pk[i].p, b = Pk[i + 1].p; T.push({ p: [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t], est: true }); } }
      }
      T.forEach(function (tw, i) {
        var dir = [0, 0];
        [i - 1, i + 1].forEach(function (j) { var o = T[j]; if (!o) return; var s = j < i ? 1 : -1, dx = (tw.p[0] - o.p[0]) * s, dy = (tw.p[1] - o.p[1]) * s, l = Math.hypot(dx, dy) || 1; dir[0] += dx / l; dir[1] += dy / l; });
        var l = Math.hypot(dir[0], dir[1]) || 1; tw.u = [dir[0] / l, dir[1] / l]; tw.kv = ln.kv; tw.next = T[i + 1] || null;
        tw.r = Math.hypot(tw.p[0], tw.p[1]);
        towers.push(tw);
      });
    });
    towers.sort(function (a, b) { return a.r - b.r; });
    towers = towers.slice(0, 220);
    towers.forEach(function (t) { t.gz = ground(t.p[0], t.p[1]); });
    subs = (P.subs || []).map(function (s) { var q = toLocal(s[0], s[1]); return { p: q, name: s[2] || 'Substation (unnamed in OSM)', lat: s[0], lon: s[1] }; });
    beacon = [0, 0];
    built = performance.now();
    var tt = tileXY(lat0, lon0, DZ); loadDem(Math.floor(tt[0]), Math.floor(tt[1]));
  }

  // ---- fly to a place (arrival from the owner's arrival.mjs)
  function flyTo(i, instant) {
    idx = (i + DATA.places.length) % DATA.places.length; P = DATA.places[idx];
    var prev = flight || null;
    buildPlace();
    // Frame the beacon with the nearest real line behind it: stand on the far side of the coordinate.
    var cxm = 0, cym = 0, nn = Math.min(20, towers.length);
    for (var q = 0; q < nn; q++) { cxm += towers[q].p[0]; cym += towers[q].p[1]; }
    var dir = nn ? [cxm / nn, cym / nn] : [420, 680], dl = Math.hypot(dir[0], dir[1]) || 1;
    var end = { x: -dir[0] / dl * 800, y: -dir[1] / dl * 800, z: 230, yaw: Math.atan2(dir[0], dir[1]), pitch: -0.26 };
    if (instant || REDUCED) { cam.x = end.x; cam.y = end.y; cam.z = end.z; cam.yaw = end.yaw; cam.pitch = end.pitch; cam.speed = 0; cruise = 0; flight = null; }
    else { var from = { x: end.x - 1600, y: end.y - 2600, z: 1400, yaw: cam.yaw, pitch: -0.6 };
      flight = { from: from, end: end, t: performance.now(), s: 3.2, dyaw: turn(from.yaw, end.yaw) }; cam.speed = 0; cruise = 0; }
    renderCard(); try { history.replaceState(null, '', '#place=' + idx); } catch (e) {}
  }

  // ---- HUD + card
  var HDG = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'];
  function nearest() {
    var best = null, bd = 1e12;
    subs.forEach(function (s) { var d = Math.hypot(s.p[0] - cam.x, s.p[1] - cam.y); if (d < bd) { bd = d; best = { n: s.name, kind: 'substation (OSM)' }; } });
    towers.forEach(function (t) { var d = Math.hypot(t.p[0] - cam.x, t.p[1] - cam.y); if (d < bd) { bd = d; best = { n: t.kv + ' kV line ' + (t.est ? 'span (estimated tower)' : 'vertex'), kind: 'pylon' }; } });
    var dp = Math.hypot(cam.x, cam.y); if (dp < bd) { bd = dp; best = { n: P.name, kind: 'place in code' }; }
    return best ? { n: best.n, kind: best.kind, d: bd } : null;
  }
  function fmtD(m) { return m < 1000 ? Math.round(m) + ' m' : (m / 1000).toFixed(1) + ' km'; }
  function hud() {
    var deg = ((cam.yaw * 180 / Math.PI) % 360 + 360) % 360, g = ground(cam.x, cam.y), n = nearest();
    $('h-hdg').textContent = String(Math.round(deg)).padStart(3, '0') + '° ' + HDG[Math.round(deg / 45) % 8];
    $('h-alt').textContent = Math.round(cam.z - g) + ' m AGL' + (demOK ? ' · ' + Math.round(cam.z) + ' m AMSL' : '');
    $('h-spd').textContent = Math.round(cam.speed * 3.6) + ' km/h';
    var ll = toLL(cam.x, cam.y);
    $('h-pos').textContent = ll[0].toFixed(5) + ', ' + ll[1].toFixed(5);
    $('h-near').textContent = n ? n.n + ' · ' + fmtD(n.d) : '—';
    // heading tape
    var tape = $('h-tape'), s = '';
    for (var k = -4; k <= 4; k++) { var d = (Math.round(deg / 10) * 10 + k * 10 + 360) % 360; s += (d % 90 === 0 ? HDG[d / 45] : String(d).padStart(3, '0')) + '  '; }
    tape.textContent = s;
  }
  function credits() {
    var c = [];
    if (satOK) c.push(CREDIT.sat); else if (satTried || NO_NET) c.push(CREDIT.off);
    if (demOK) c.push(CREDIT.dem);
    c.push(CREDIT.osm);
    $('credit').textContent = c.join(' · ');
    $('h-sat').textContent = satOK ? 'SAT' : 'GRID';
    $('h-sat').className = satOK ? 'ok' : 'off';
  }
  function renderCard() {
    $('c-name').textContent = P.name;
    $('c-ll').textContent = P.lat.toFixed(5) + ', ' + P.lon.toFixed(5) + ' · place ' + (idx + 1) + ' of ' + DATA.places.length;
    $('c-n').textContent = P.n_files + ' file' + (P.n_files === 1 ? '' : 's') + ' name this coordinate' + (P.other_names && P.other_names.length ? ' (also: ' + P.other_names.join(', ') + ')' : '');
    var ul = $('c-files'); ul.textContent = '';
    P.files.forEach(function (f) {
      var li = D.createElement('li');
      var a = D.createElement('a'); a.href = '../' + f.url; a.textContent = f.title + ' :' + f.line;
      var k = D.createElement('code'); k.textContent = f.key;
      li.appendChild(a); li.appendChild(k); ul.appendChild(li);
    });
    $('c-ctx').textContent = (P.lines || []).length + ' grid line runs and ' + (P.subs || []).length + ' substations within 6 km (OpenStreetMap, ODbL). Towers: assumed at mapped vertices, infill and shape estimated.';
  }

  // ---- draw
  function resize() {
    var dpr = Math.min(W.devicePixelRatio || 1, 2);
    Wd = cv.clientWidth; Ht = cv.clientHeight;
    cv.width = Math.round(Wd * dpr); cv.height = Math.round(Ht * dpr);
    cx.setTransform(dpr, 0, 0, dpr, 0, 0);
    F = Math.max(Wd, Ht) * 0.62;
  }
  function drawTri(im, s0, s1, s2, u0, u1, u2) {   // affine-map image triangle (u) onto screen triangle (s)
    var den = u0[0] * (u1[1] - u2[1]) + u1[0] * (u2[1] - u0[1]) + u2[0] * (u0[1] - u1[1]); if (!den) return;
    var a = (s0[0] * (u1[1] - u2[1]) + s1[0] * (u2[1] - u0[1]) + s2[0] * (u0[1] - u1[1])) / den,
        b = (s0[1] * (u1[1] - u2[1]) + s1[1] * (u2[1] - u0[1]) + s2[1] * (u0[1] - u1[1])) / den,
        c = (s0[0] * (u2[0] - u1[0]) + s1[0] * (u0[0] - u2[0]) + s2[0] * (u1[0] - u0[0])) / den,
        d = (s0[1] * (u2[0] - u1[0]) + s1[1] * (u0[0] - u2[0]) + s2[1] * (u1[0] - u0[0])) / den,
        e = (s0[0] * (u1[0] * u2[1] - u2[0] * u1[1]) + s1[0] * (u2[0] * u0[1] - u0[0] * u2[1]) + s2[0] * (u0[0] * u1[1] - u1[0] * u0[1])) / den,
        f = (s0[1] * (u1[0] * u2[1] - u2[0] * u1[1]) + s1[1] * (u2[0] * u0[1] - u0[0] * u2[1]) + s2[1] * (u0[0] * u1[1] - u1[0] * u0[1])) / den;
    cx.save(); cx.beginPath(); cx.moveTo(s0[0], s0[1]); cx.lineTo(s1[0], s1[1]); cx.lineTo(s2[0], s2[1]); cx.closePath(); cx.clip();
    var dpr = cv.width / Wd; cx.setTransform(a * dpr, b * dpr, c * dpr, d * dpr, e * dpr, f * dpr); cx.drawImage(im, 0, 0); cx.restore();
  }
  function drawGround() {
    // horizon sky
    var hy = Ht / 2 - Math.tan(cam.pitch) * F;
    var sky = cx.createLinearGradient(0, 0, 0, Math.max(1, hy)); sky.addColorStop(0, '#000'); sky.addColorStop(1, '#06202a');
    cx.fillStyle = sky; cx.fillRect(0, 0, Wd, Math.max(0, hy));
    cx.fillStyle = '#020507'; cx.fillRect(0, Math.max(0, hy), Wd, Ht);
    // imagery
    var drew = 0;
    if (!NO_NET) {
      var ll = toLL(cam.x + Math.sin(cam.yaw) * 500, cam.y + Math.cos(cam.yaw) * 500), t = tileXY(ll[0], ll[1], SZ), tx = Math.floor(t[0]), ty = Math.floor(t[1]);
      var R = Wd < 600 ? 1 : 2, N = Wd < 600 ? 4 : 6;
      for (var y = ty - R; y <= ty + R; y++) for (var x = tx - R; x <= tx + R; x++) {
        var tl = tileImg(x, y); if (!tl.ok) continue;
        var w = tl.se[0] - tl.nw[0], h = tl.se[1] - tl.nw[1];
        for (var j = 0; j < N; j++) for (var i = 0; i < N; i++) {
          var c = [], u = [], ok = true;
          [[i, j], [i + 1, j], [i + 1, j + 1], [i, j + 1]].forEach(function (q) {
            var X = tl.nw[0] + w * q[0] / N, Y = tl.nw[1] + h * q[1] / N, cc = cam3(X, Y, ground(X, Y));
            if (cc[2] < NEAR * 4) ok = false; c.push(scr(cc)); u.push([256 * q[0] / N, 256 * q[1] / N]);
          });
          if (!ok) continue;
          drawTri(tl.im, c[0], c[1], c[2], u[0], u[1], u[2]); drawTri(tl.im, c[0], c[2], c[3], u[0], u[2], u[3]); drew++;
        }
      }
    }
    if (!drew) {   // offline / loading: stylised grid in the simulator's wire look
      var step = 100, gx = Math.round(cam.x / step) * step, gy = Math.round(cam.y / step) * step, RR = 3000;
      cx.lineWidth = 1;
      for (var k = -RR; k <= RR; k += step) {
        cx.strokeStyle = (gx + k) % 1000 === 0 ? 'rgba(0,255,255,.28)' : 'rgba(0,255,255,.09)';
        cx.beginPath(); line3([gx + k, gy - RR, 0], [gx + k, gy + RR, 0]); cx.stroke();
        cx.strokeStyle = (gy + k) % 1000 === 0 ? 'rgba(0,255,255,.28)' : 'rgba(0,255,255,.09)';
        cx.beginPath(); line3([gx - RR, gy + k, 0], [gx + RR, gy + k, 0]); cx.stroke();
      }
    }
  }
  function drawAssets(now) {
    var grow = REDUCED ? 1 : Math.min(1, (now - built) / 2200);   // pylons rise in order of distance: the build-up
    var pulse = REDUCED ? 0 : (now / 1000) % 1;
    towers.forEach(function (t, n) {
      var share = Math.min(1, Math.max(0, grow * 1.4 - n / towers.length * 0.4)); if (share <= 0) return;
      var d = Math.hypot(t.p[0] - cam.x, t.p[1] - cam.y); if (d > 7000) return;
      var g = KV[t.kv], u = t.u, v = [-u[1], u[0]], o = t.p, gz = t.gz || 0;
      var X = function (a, l, z) { return [o[0] + u[0] * a + v[0] * l, o[1] + u[1] * a + v[1] * l, z * share + gz]; };
      cx.strokeStyle = d < 2500 ? 'rgba(210,220,230,.85)' : 'rgba(210,220,230,.45)'; cx.lineWidth = 1;
      cx.beginPath();
      if (d < 2200) g.lat.forEach(function (s) { line3(X(s[0], s[1], s[2]), X(s[3], s[4], s[5])); });
      else { line3(X(0, 0, 0), X(0, 0, g.H)); line3(X(0, -g.arm[1], g.armZ[1] * g.H), X(0, g.arm[1], g.armZ[1] * g.H)); }
      cx.stroke();
      if (t.next && share >= 1) {
        var nx = t.next, nv = [-nx.u[1], nx.u[0]], span = dist(o, nx.p), sag = span * span / (8 * g.a);
        cx.strokeStyle = g.col; cx.globalAlpha = .8; cx.beginPath();
        g.att.forEach(function (at) {
          var A = X(0, at[0], at[1]), B = [nx.p[0] + nv[0] * at[0], nx.p[1] + nv[1] * at[0], at[1] + (nx.gz || 0)], prev = A;
          for (var k = 1; k <= SEG; k++) { var s = k / SEG, p = [A[0] + (B[0] - A[0]) * s, A[1] + (B[1] - A[1]) * s, A[2] + (B[2] - A[2]) * s - 4 * sag * s * (1 - s) * (at[0] ? 1 : 0.7)]; line3(prev, p); prev = p; }
        });
        cx.stroke(); cx.globalAlpha = 1;
        if (!REDUCED && d < 4000) {   // energy pulse travelling along the line
          var s = pulse, at = g.att[2], A = X(0, at[0], at[1]), B = [nx.p[0] + nv[0] * at[0], nx.p[1] + nv[1] * at[0], at[1] + (nx.gz || 0)];
          var c3 = cam3(A[0] + (B[0] - A[0]) * s, A[1] + (B[1] - A[1]) * s, A[2] + (B[2] - A[2]) * s - 4 * sag * s * (1 - s));
          if (c3[2] > NEAR) { var q = scr(c3); cx.fillStyle = '#fff'; cx.shadowColor = g.col; cx.shadowBlur = 8; cx.beginPath(); cx.arc(q[0], q[1], Math.max(1.5, 160 / c3[2]), 0, 7); cx.fill(); cx.shadowBlur = 0; }
        }
      }
    });
    subs.forEach(function (s) {
      var gz = ground(s.p[0], s.p[1]), sz = 30;
      cx.strokeStyle = '#ffae00'; cx.lineWidth = 1.5; cx.beginPath();
      var c = [[-sz, -sz], [sz, -sz], [sz, sz], [-sz, sz]];
      for (var i = 0; i < 4; i++) { var a = c[i], b = c[(i + 1) % 4]; line3([s.p[0] + a[0], s.p[1] + a[1], gz], [s.p[0] + b[0], s.p[1] + b[1], gz]); line3([s.p[0] + a[0], s.p[1] + a[1], gz], [s.p[0] + a[0], s.p[1] + a[1], gz + 8]); }
      cx.stroke();
      var l = cam3(s.p[0], s.p[1], gz + 30);
      if (l[2] > NEAR && l[2] < 4000) { var q = scr(l); cx.fillStyle = '#ffae00'; cx.font = '11px ui-monospace,monospace'; cx.fillText(s.name.slice(0, 28), q[0] + 4, q[1]); }
    });
    // beacon at the coordinate the code names
    var bz = ground(0, 0), b0 = cam3(0, 0, bz), b1 = cam3(0, 0, bz + 160);
    var sg = seg(b0, b1);
    if (sg) {
      var ph = REDUCED ? 1 : 0.6 + 0.4 * Math.sin(now / 300);
      cx.strokeStyle = 'rgba(0,255,255,' + ph + ')'; cx.lineWidth = 3; cx.beginPath(); cx.moveTo(sg[0][0], sg[0][1]); cx.lineTo(sg[1][0], sg[1][1]); cx.stroke();
      cx.beginPath(); for (var k = 0; k <= 32; k++) { var a = k / 32 * Math.PI * 2, r = 40 + (REDUCED ? 0 : (now / 20) % 60); line3([Math.cos(a) * r, Math.sin(a) * r, bz], [Math.cos(a + 0.2) * r, Math.sin(a + 0.2) * r, bz]); }
      cx.lineWidth = 1.5; cx.stroke();
      if (b1[2] > NEAR) { var q = scr(b1); cx.fillStyle = '#00ffff'; cx.font = 'bold 12px ui-monospace,monospace'; cx.fillText(P.name.slice(0, 40), q[0] + 6, q[1]); }
    }
  }
  function step(now) {
    var dt = Math.min(0.05, (now - last) / 1000); last = now;
    if (flight) {
      var u = Math.min(1, (now - flight.t) / 1000 / flight.s), k = ease(u), f = flight.from, e = flight.end;
      cam.x = f.x + (e.x - f.x) * k; cam.y = f.y + (e.y - f.y) * k; cam.z = f.z + (e.z - f.z) * k;
      cam.yaw = f.yaw + flight.dyaw * k; cam.pitch = f.pitch + (e.pitch - f.pitch) * k;
      if (u >= 1) flight = null;
    } else {
      cam.yaw += input.yaw * dt * 0.9;
      cam.pitch = Math.max(-1.45, Math.min(0.3, cam.pitch + input.pitch * dt * 0.7));
      if (input.thr) { cam.speed = Math.max(0, Math.min(140, cam.speed + input.thr * dt * 30)); cruise = cam.speed; }
      else cam.speed += (cruise - cam.speed) * Math.min(1, dt * 1.5);   // touch throttle holds a cruise speed
      cam.x += Math.sin(cam.yaw) * cam.speed * dt; cam.y += Math.cos(cam.yaw) * cam.speed * dt;
      cam.z += input.lift * dt * 80;
      var g = ground(cam.x, cam.y); cam.z = Math.max(g + 15, Math.min(6000, cam.z));
    }
    setBasis();
    cx.clearRect(0, 0, Wd, Ht);
    drawGround(); drawAssets(now); hud();
    if (!D.hidden) requestAnimationFrame(step); else paused = true;
  }
  var paused = false;
  D.addEventListener('visibilitychange', function () { if (!D.hidden && paused) { paused = false; last = performance.now(); requestAnimationFrame(step); } });

  // ---- controls: keyboard + mouse
  var keys = {};
  function applyKeys() {
    input.yaw = (keys.d || keys.arrowright ? 1 : 0) - (keys.a || keys.arrowleft ? 1 : 0) + stick.x;
    input.pitch = (keys.arrowup ? 1 : 0) - (keys.arrowdown ? 1 : 0) - stick.y * 0.6;
    input.thr = (keys.w ? 1 : 0) - (keys.s ? 1 : 0) + btnState.thr;
    input.lift = (keys.e || keys[' '] ? 1 : 0) - (keys.q || keys.shift ? 1 : 0) + btnState.lift;
  }
  D.addEventListener('keydown', function (e) {
    if (e.target && /INPUT|TEXTAREA|SELECT/.test(e.target.tagName)) return;
    var k = e.key.toLowerCase();
    if (k === 'n' || k === ']') { flyTo(idx + 1); e.preventDefault(); return; }
    if (k === 'p' || k === '[') { flyTo(idx - 1); e.preventDefault(); return; }
    if (k === 'h') { $('card').classList.toggle('min'); return; }
    if (k === 'escape') { location.href = backURL(); return; }
    if (['w', 'a', 's', 'd', 'q', 'e', ' ', 'shift', 'arrowup', 'arrowdown', 'arrowleft', 'arrowright'].indexOf(k) >= 0) { keys[k] = true; flight = null; applyKeys(); e.preventDefault(); }
  });
  D.addEventListener('keyup', function (e) { keys[e.key.toLowerCase()] = false; applyKeys(); });
  W.addEventListener('blur', function () { keys = {}; applyKeys(); });
  var drag = null;
  cv.addEventListener('pointerdown', function (e) { if (e.pointerType === 'mouse') { drag = [e.clientX, e.clientY]; cv.setPointerCapture(e.pointerId); flight = null; } });
  cv.addEventListener('pointermove', function (e) { if (!drag) return; cam.yaw += (e.clientX - drag[0]) * 0.004; cam.pitch = Math.max(-1.45, Math.min(0.3, cam.pitch - (e.clientY - drag[1]) * 0.003)); drag = [e.clientX, e.clientY]; });
  cv.addEventListener('pointerup', function () { drag = null; });
  cv.addEventListener('wheel', function (e) { cam.speed = cruise = Math.max(0, Math.min(140, cam.speed - e.deltaY * 0.05)); flight = null; e.preventDefault(); }, { passive: false });

  // ---- touch: virtual stick (pattern from overlay.html #joy/#knob) and hold buttons
  var stick = { x: 0, y: 0 }, btnState = { thr: 0, lift: 0 }, cruise = 0;
  var joy = $('joy'), knob = $('knob'), jid = null;
  function joyMove(e) {
    var r = joy.getBoundingClientRect(), dx = e.clientX - (r.left + r.width / 2), dy = e.clientY - (r.top + r.height / 2), R = r.width / 2, l = Math.hypot(dx, dy);
    if (l > R) { dx *= R / l; dy *= R / l; }
    stick.x = dx / R; stick.y = dy / R; knob.style.transform = 'translate(' + dx + 'px,' + dy + 'px)'; applyKeys();
  }
  joy.addEventListener('pointerdown', function (e) { jid = e.pointerId; joy.setPointerCapture(jid); flight = null; joyMove(e); e.preventDefault(); });
  joy.addEventListener('pointermove', function (e) { if (e.pointerId === jid) joyMove(e); });
  ['pointerup', 'pointercancel'].forEach(function (ev) { joy.addEventListener(ev, function () { jid = null; stick.x = stick.y = 0; knob.style.transform = ''; applyKeys(); }); });
  Array.prototype.forEach.call(D.querySelectorAll('[data-hold]'), function (b) {
    var p = b.getAttribute('data-hold').split(':'), on = function (e) { if (p[0] === 'thr') { cruise = Math.max(0, Math.min(140, cruise + (+p[1]) * 15)); flight = null; e.preventDefault(); return; } btnState[p[0]] = +p[1]; flight = null; applyKeys(); e.preventDefault(); }, off = function () { btnState[p[0]] = 0; applyKeys(); };
    b.addEventListener('pointerdown', on); b.addEventListener('pointerup', off); b.addEventListener('pointerleave', off); b.addEventListener('pointercancel', off);
  });
  $('b-next').addEventListener('click', function () { flyTo(idx + 1); });
  $('b-prev').addEventListener('click', function () { flyTo(idx - 1); });
  $('b-card').addEventListener('click', function () { $('card').classList.toggle('min'); });

  function backURL() { return D.referrer && /\/s\/\d+\.html/.test(D.referrer) ? D.referrer : '../index.html'; }
  $('b-back').addEventListener('click', function (e) { if (history.length > 1 && D.referrer) { e.preventDefault(); history.back(); } });

  // ---- start: pick the place for ?file=ID, #sec=N&block=B, or #place=I
  function params() { var o = {}; (location.search.slice(1) + '&' + location.hash.slice(1)).split('&').forEach(function (kv) { var p = kv.split('='); if (p[0]) o[p[0]] = decodeURIComponent(p[1] || ''); }); return o; }
  function pick() {
    var o = params(), pl = DATA.places, match = function (fn) { for (var i = 0; i < pl.length; i++) if (pl[i].files.some(fn)) return i; return -1; };
    if (o.place != null && +o.place >= 0 && +o.place < pl.length) return { i: +o.place };
    if (o.file != null) { var i = match(function (f) { return f.id === +o.file; }); if (i >= 0) return { i: i }; i = -1; }
    if (o.sec != null) {
      var j = match(function (f) { return f.section === +o.sec && (o.block == null || f.block === +o.block); });
      if (j < 0) j = match(function (f) { return f.section === +o.sec; });
      if (j >= 0) return { i: j };
      return { i: 0, note: 'Section ' + o.sec + ' names no coordinate in its files, so Pilot starts at the most-named place in the estate.' };
    }
    if (o.file != null) return { i: 0, note: 'File ' + o.file + ' names no coordinate, so Pilot starts at the most-named place in the estate.' };
    return { i: 0 };
  }
  resize(); W.addEventListener('resize', resize);
  credits();
  fetch('places.json').then(function (r) { if (!r.ok) throw new Error('places.json ' + r.status); return r.json(); }).then(function (d) {
    DATA = d;
    if (!d.places || !d.places.length) throw new Error('no places');
    var s = pick(); if (s.note) { $('note').textContent = s.note; $('note').hidden = false; setTimeout(function () { $('note').hidden = true; }, 7000); }
    flyTo(s.i, false);
    D.body.classList.add('ready');
    W.__pilot = { cam: cam, flyTo: flyTo, idx: function () { return idx; }, place: function () { return P; }, sat: function () { return satOK; }, towers: function () { return towers.length; } };
    requestAnimationFrame(step);
  }).catch(function (e) { $('note').textContent = 'Pilot could not load its places (' + e.message + ').'; $('note').hidden = false; });
})();
