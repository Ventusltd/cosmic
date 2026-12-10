/* Explore Code Pilot (HOTBAR-36; core flight, FAST MODE and window.PILOT contract v1: ALTIMETER-58 / Pilot-200 W01).
   Plain script, no libraries, no CDN. Canvas 2D renderer with a pinhole camera in local metres round a floating origin.

   Places come only from places.json (theme/pilot.py): coordinates written in the estate's code files, each with
   the files that mention it and their keys. Grid lines and substations round a place are OpenStreetMap (ODbL) as
   published in the GridAtlas atlas-v9 release. Nothing here invents a location: flyTo(lat, lon) only goes where a
   caller (a code place, a module with real data, a URL #at=, or the person's own tap/entry) points it.

   Module contract: window.PILOT (see /tmp/vk/pilot200/CONTRACT.md, mirrored in SESSIONS/2026-12-05-EXPLORE-CODE-20/).
   Modules (theme/pilot-<name>.js) draw through PILOT.addLayer, steer through PILOT.flyTo and talk through PILOT.on/emit.

   Licence: Apache-2.0 for this file, with the grants noted per item (see theme/LICENSE-MANIFEST.md). Reused from the owner's own code (Ventus Ltd):
   - lattice(), attach(), KV (the vertex/infill tower rules that came with them are no longer used). Originally CERN-OHL-S-2.0 (Ventusltd/globalgrid2050@9a12d0e24526a90dc1c75ac7d372c95e58d0c8ad energy-transition-simulator/202610290235/mod/pylons-real.js). Ventus Ltd additionally licenses this material under Apache-2.0 to the extent it holds the rights, effective 2026-12-05. Third-party material is excluded.
     The text came via Ventusltd/kuiper-belt@2b2d48dac5d132a2be9f127c430af5837c12e8c9 see-through/202610050356/model.js:150-167
     (Apache-2.0; the crossarm callback at lines 55-57 here equals model.js:163-165). Adapted to this renderer; tower
     shapes and sag are ESTIMATED by voltage class there and here. Owner addendum 5 (2026-12-06 15:45): no tower is drawn
     unless one is mapped; places.json carries no mapped towers, so the 'places' layer draws each line as one flat route
     in its voltage colour and the tower geometry is kept for mapped towers only. The layer obeys the GRID toggles.
   - ease() and turn() for the arrival flight. Originally CERN-OHL-S-2.0 (Ventusltd/globalgrid2050@9a12d0e24526a90dc1c75ac7d372c95e58d0c8ad solar-design-studio/202609271853-site-world/world/arrival.mjs). Ventus Ltd additionally licenses this material under Apache-2.0 to the extent it holds the rights, effective 2026-12-05. Third-party material is excluded.
   - Tile sources and credits as in globalgrid2050@9a12d0e24526a90dc1c75ac7d372c95e58d0c8ad
     energy-transition-simulator/202609282123/overlay.html lines 43-46 (Esri World Imagery; AWS Terrain Tiles).
   External hosts (page and modules) are allow-listed, each with its reason, in theme/test_pilot_static.py ALLOWED_HOSTS.
   Offline, the ground is a stylised grid. */
(function () {
  'use strict';
  var D = document, W = window;
  var REDUCED = !!(W.matchMedia && W.matchMedia('(prefers-reduced-motion: reduce)').matches);
  var SAT = 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}';
  var DEM = 'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png';
  var CREDIT = { sat: 'Imagery: Esri, Maxar, Earthstar Geographics', dem: 'Terrain: AWS Terrain Tiles (open)',
                 osm: 'Grid lines and substations © OpenStreetMap contributors, ODbL', off: 'Imagery offline: stylised grid',
                 offSlate: 'Imagery offline: map ground, not a photograph', chosenOff: 'Imagery off: stylised grid', chosenOffSlate: 'Imagery off: map ground, not a photograph' };
  var NO_NET = /[?&]offline=1/.test(location.search);
  var noop = function () {};
  // ---- from arrival.mjs (owner): smooth start/stop, shortest turn
  var ease = function (u) { return u * u * u * (u * (u * 6 - 15) + 10); };
  var turn = function (from, to) { var d = (to - from) % (2 * Math.PI); return d > Math.PI ? d - 2 * Math.PI : d < -Math.PI ? d + 2 * Math.PI : d; };

  // ---- from pylons-real.js (owner): estimated geometry by voltage class
  var KV = {
    '400': { H: 50, base: 6.0, armZ: [0.62, 0.77, 0.92], arm: [10.5, 12.0, 9.0], ins: 4.5, span: 360, a: 1500, col: '#0054ff' },
    '275': { H: 46, base: 5.5, armZ: [0.62, 0.77, 0.92], arm: [9.5, 11.0, 8.2], ins: 3.4, span: 340, a: 1400, col: '#ff0000' },
    '132': { H: 27, base: 3.2, armZ: [0.60, 0.76, 0.92], arm: [4.6, 5.3, 4.1], ins: 1.8, span: 280, a: 1100, col: '#00cc00' }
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

  // ======== window.PILOT: module contract v1 (W01-S01) ========
  var PILOT = W.PILOT = {}, bus = {}, mods = [], readyQ = [], isReady = false, warned = {};
  function warnOnce(k, e) { if (!warned[k]) { warned[k] = 1; try { console.warn('PILOT ' + k + ': ' + (e && e.message || e)); } catch (x) {} } }
  function clamp(v, a, b) { return v < a ? a : v > b ? b : v; }
  PILOT.version = '1';
  PILOT.reduced = REDUCED;
  PILOT.offline = NO_NET;
  PILOT.startURL = location.href;   // the address as opened, before the start flight writes #place= (FIRSTSCREEN opening reads it)
  PILOT.esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); };
  // ---- cartridge isolation boundary (SHELL-1 a; owner addendum 65: "make the shell bullet proof"). A cartridge is a
  // theme/pilot-<name>.js; everything else here is the shell. Work a cartridge hands the shell (its layers' draw and
  // onOrigin, its mode's ground, its frame and event listeners, its ready callbacks) runs inside a boundary, and so does
  // its own script (a throw while it first runs, or later in its own callbacks, reaches the window 'error' listener with
  // its file name). A cartridge that throws while its script first runs, or 3 times within 10 s afterwards, is switched
  // off by itself: its layers stop drawing, its listeners stop being called, and one plain line on screen names it
  // ("Pylons module stopped; the rest is running"). The shell and every other cartridge carry on. The owner of a
  // registration is the cartridge whose script is running (document.currentScript), or the cartridge whose callback the
  // shell is running; anything else is the shell's own and behaves as before. PILOT.cartridges() lists them.
  // The line names a cartridge by the title it gives itself, PILOT.module(name, { title: 'Walk here' }), else by the table
  // below, so a new cartridge never needs a shell change for its name (SHELL-1 c: cartridge changes stay routine).
  var carts = {}, running = null, CART_RE = /(?:^|\/)pilot-([a-z0-9]+)\.js(?:[?#]|$)/, CART_MAX = 3, CART_MS = 10000, cartNamed = {};
  var CART_TITLE = { arrival: 'Arrival', back: 'Back', budget: 'Load budget', compass: 'Compass', dark: 'Dark view', darkfx: 'Dark effects',
    estate: 'Estate geodesy', fuse: 'GridAtlas link', goto: 'Go to', graph: 'Grid graph', grid: 'Grid lines', ground: 'Slate ground',
    highway: 'Grid Highway', horizon: 'Horizon', hyperjump: 'Hyperjump', inspect: 'Inspection', legible: 'Legibility', lidar: 'LiDAR',
    lightning: 'Lightning', lines3d: 'Line markers', modes: 'Views', nav: 'SatNav', need: 'Module loader', offline: 'Offline', opening: 'Opening',
    pylons: 'Pylons', repd: 'Renewables', sheet: 'Command sheet', stamp: 'Build stamp', stick: 'Thumb stick', subfind: 'Substation finder',
    ticker: 'Ticker', ukpn: 'UKPN', vicinity: 'Vicinity', view: 'View', walkhere: 'Walk here', zoomout: 'Zoom out' };
  function cartOf() { if (running) return running; var s = D.currentScript, m = s && CART_RE.exec(s.getAttribute('src') || ''); return m ? m[1] : null; }
  function cartStopped(k) { return !!(k && carts[k] && carts[k].stopped); }
  function cartTitle(k) { return cartNamed[k] || CART_TITLE[k] || (k.charAt(0).toUpperCase() + k.slice(1)); }
  function within(k, fn, self, args) { var prev = running; running = k || prev; try { return fn.apply(self, args); } finally { running = prev; } }
  function cartFail(k, where, e) {
    warnOnce((k ? 'cartridge ' + k + ' ' : '') + where, e);
    if (!k) return;
    var c = carts[k] || (carts[k] = { errors: [], stopped: false, reason: '' }); if (c.stopped) return;
    var t = Date.now(); c.errors = c.errors.filter(function (x) { return t - x < CART_MS; }); c.errors.push(t);
    if (where === 'start' || c.errors.length >= CART_MAX) cartStop(k, where, e);
  }
  function cartStop(k, where, e) {
    var c = carts[k]; c.stopped = true; c.reason = where + ': ' + String(e && e.message || e).slice(0, 200);
    var names = Object.keys(carts).filter(cartStopped).map(cartTitle);
    var line = (names.length > 1 ? names.slice(0, -1).join(', ') + ' and ' + names[names.length - 1] + ' modules' : names[0] + ' module') +
      ' stopped; the rest is running';
    try { if (PILOT.note) PILOT.note(line, 0); } catch (x) { warnOnce('cartridge note', x); }
    try { D.documentElement.setAttribute('data-dv-stopped', Object.keys(carts).filter(cartStopped).join(' ')); } catch (x) {}
    PILOT.emit('cartridge:stopped', { id: k, title: cartTitle(k), where: where, message: c.reason });
  }
  PILOT.cartridges = function () {
    var seen = {}; mods.forEach(function (m) { seen[m.name] = 1; }); Object.keys(carts).forEach(function (k) { seen[k] = 1; });
    return Object.keys(seen).sort().map(function (k) { var c = carts[k] || {}; return { id: k, title: cartTitle(k), stopped: !!c.stopped, errors: (c.errors || []).length, reason: c.reason || '' }; });
  };
  W.addEventListener('error', function (ev) {   // a cartridge's own script: its first run ('start') or its own callbacks later
    var m = CART_RE.exec(String(ev && ev.filename || '')); if (m) cartFail(m[1], D.readyState === 'loading' ? 'start' : 'script', ev.error || ev.message);
  }, true);
  function listener(fn, k) { if (!k) return fn; var w = function (d) { return fn(d); }; w._fn = fn; w._cart = k; return w; }
  PILOT.on = function (n, fn) { (bus[n] = bus[n] || []).push(listener(fn, cartOf())); return function () { PILOT.off(n, fn); }; };
  PILOT.off = function (n, fn) { var a = bus[n] || []; for (var i = 0; i < a.length; i++) if (a[i] === fn || a[i]._fn === fn) { a.splice(i, 1); return; } };
  PILOT.emit = function (n, d) { (bus[n] || []).slice().forEach(function (fn) {
    var k = fn._cart; if (k && cartStopped(k)) return;
    try { if (k) within(k, fn, null, [d]); else fn(d); } catch (e) { if (k) cartFail(k, 'listener ' + n, e); else warnOnce('listener ' + n, e); } }); };
  PILOT.onFrame = function (fn) { return PILOT.on('frame', function (d) { fn(d.dt, d.now); }); };
  function runReady(fn) { var k = fn._cart; if (k && cartStopped(k)) return; try { if (k) within(k, fn, null, [PILOT]); else fn(PILOT); } catch (e) { if (k) cartFail(k, 'ready', e); else warnOnce('ready', e); } }
  PILOT.ready = function (fn) { var w = listener(fn, cartOf()); if (isReady) runReady(w); else readyQ.push(w); };
  function fireReady() { if (isReady) return; isReady = true; readyQ.splice(0).forEach(runReady); PILOT.emit('ready', {}); if (PILOT.keys) PILOT.keys.sync(); }
  PILOT.module = function (name, info) { info = info || {}; mods = mods.filter(function (m) { return m.name !== name; }); mods.push({ name: String(name), version: String(info.version || ''), owner: String(info.owner || '') });
    var t = String(info.title || '').trim().slice(0, 60), k = cartOf(); if (t) { cartNamed[String(name)] = t; if (k) cartNamed[k] = t; } return PILOT; };   // its own title (SHELL-1 a)
  PILOT.modules = function () { return mods.map(function (m) { return { name: m.name, version: m.version, owner: m.owner }; }); };

  // ---- state
  var cv = D.getElementById('pv'), cx = cv.getContext('2d');
  var $ = function (id) { return D.getElementById(id); };
  var DATA = null, P = null, idx = -1;
  var cam = { x: 0, y: -900, z: 260, yaw: 0, pitch: -0.32, speed: 0 };   // metres (local), radians, m/s
  var input = { yaw: 0, pitch: 0, thr: 0, lift: 0 };
  var flight = null, last = performance.now(), built = 0, frameNo = 0, fps = 60;
  var satFails = 0, demFails = 0, inflight = 0;
  var tiles = {}, nTiles = 0, dems = {}, satOK = false, demOK = false, satTried = false;
  var towers = [], routes = [], subs = [], target = null;   // towers: mapped towers only (none in places.json); routes: flat lines            // target: { lat, lon, label } beacon of the last flyTo
  var lat0 = 0, lon0 = 0, kx = 111320, originVer = 0;
  var FASTV = [140, 400, 1000, 2500], fast = 0, cruise = 0, settle = false, timeScale = 1;
  // ZOOMOUT (APOGEE-71): climb to ~1000 km to see the whole GB transmission network; zoomT = height above ground the
  // camera eases to (log scale: pinch, Ctrl+wheel, -/= keys); hiK widens the view a little near the top.
  var MAXALT = 1000000, zoomT = null, hiK = 1;
  var imgPause = false, demPause = false, fovK = 1, streaks = 0, view = null;
  var mode = 'sat', modes = {}, layers = [], creditReg = {}, cardMode = 'place';

  // ---- floating origin (W01-S02): local metres x east, y north round (lat0, lon0)
  function toLocal(lat, lon) { return [(lon - lon0) * kx, (lat - lat0) * 111320]; }
  function toLL(x, y) { return [lat0 + y / 111320, lon0 + x / kx]; }
  function setOrigin(lat, lon) {
    var c = toLL(cam.x, cam.y), tw = towers.map(function (t) { return toLL(t.p[0], t.p[1]); });
    lat0 = lat; lon0 = lon; kx = 111320 * Math.cos(lat0 * Math.PI / 180); originVer++;
    var q = toLocal(c[0], c[1]); cam.x = q[0]; cam.y = q[1];
    towers.forEach(function (t, i) { t.p = toLocal(tw[i][0], tw[i][1]); });
    subs.forEach(function (s) { s.p = toLocal(s.lat, s.lon); });
    layers.forEach(function (l) { if (l.onOrigin && !cartStopped(l._cart)) try { within(l._cart, l.onOrigin, l, []); } catch (e) { if (l._cart) cartFail(l._cart, 'layer ' + l.id + ' onOrigin', e); else warnOnce('layer ' + l.id + ' onOrigin', e); } });
    PILOT.emit('origin', { lat0: lat0, lon0: lon0 });
  }
  PILOT.toLatLon = function (x, y) { return toLL(x, y); };
  PILOT.fromLatLon = function (lat, lon) { return toLocal(lat, lon); };
  PILOT._setOrigin = setOrigin;

  // ---- terrain height (Terrarium, z12) or 0
  var DZ = 12;
  function tileXY(lat, lon, z) { var n = Math.pow(2, z), x = (lon + 180) / 360 * n, r = lat * Math.PI / 180;
    return [x, (1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * n]; }
  function tileLL(x, y, z) { var n = Math.pow(2, z), lon = x / n * 360 - 180, r = Math.atan(Math.sinh(Math.PI * (1 - 2 * y / n))); return [r * 180 / Math.PI, lon]; }
  // R5 item 2: a failed tile is asked again after 4 s, 15 s, 60 s (then every 60 s while it is wanted), inside the same
  // in-flight cap. Too many failures before the first success pause the source (one probe tile every 30 s), never switch it
  // off for the session; the window 'online' event and a return to the tab clear every wait (healTiles).
  var TILE_RETRY = [4000, 15000, 60000], SRC_PAUSE = 30000, satFailAt = 0, demFailAt = 0;
  function retryAt(tries) { return performance.now() + TILE_RETRY[Math.min(tries, TILE_RETRY.length) - 1]; }
  function srcOpen(ok, fails, max, failAt, busy) {   // may a source ask for one more tile now?
    if (ok || fails < max) return true;
    return !busy && performance.now() - failAt >= SRC_PAUSE;   // paused: one probe at a time, every 30 s
  }
  var demBusy = 0;
  function loadDem(tx, ty) {
    var k = tx + '/' + ty, d = dems[k];
    if (d && (d.ok || d.loading || performance.now() < d.retryAt)) return;
    if (NO_NET || demPause || !srcOpen(demOK, demFails, 3, demFailAt, demBusy)) return;
    d = dems[k] = { ok: false, loading: true, tries: d ? d.tries : 0, retryAt: 0 }; demBusy++;
    var im = new Image(); im.crossOrigin = 'anonymous';
    im.onload = function () {
      demBusy--; d.loading = false;
      try { var c = D.createElement('canvas'); c.width = c.height = 256; var g = c.getContext('2d'); g.drawImage(im, 0, 0);
        var px = g.getImageData(0, 0, 256, 256).data, h = new Float32Array(65536);
        for (var i = 0; i < 65536; i++) h[i] = px[i * 4] * 256 + px[i * 4 + 1] + px[i * 4 + 2] / 256 - 32768;
        d.ok = true; d.h = h; d.err = 0; demOK = true; credits(); tileWake(); } catch (e) { d.err = 1; d.tries = 9; d.retryAt = Infinity; }   // unreadable (CORS): do not ask again
    };
    im.onerror = function () { demBusy--; d.loading = false; d.err = 1; d.tries++; d.retryAt = retryAt(d.tries); demFails++; demFailAt = performance.now(); };
    im.src = DEM.replace('{z}', DZ).replace('{x}', tx).replace('{y}', ty);
  }
  function demAt(lat, lon) { var t = tileXY(lat, lon, DZ); loadDem(Math.floor(t[0]), Math.floor(t[1])); }
  // R5: null (unknown), never 0, where the terrain tile is failed or still loading
  function awsLL(lat, lon) {
    if (!demOK) return null;
    var t = tileXY(lat, lon, DZ), tx = Math.floor(t[0]), ty = Math.floor(t[1]);
    var d = dems[tx + '/' + ty]; if (!d || !d.ok) { loadDem(tx, ty); return null; }
    // bilinear between the four nearest pixel centres (edges clamp inside this tile), so the ground has no 1-pixel steps
    var fx = (t[0] - tx) * 256 - 0.5, fy = (t[1] - ty) * 256 - 0.5, x0 = Math.floor(fx), y0 = Math.floor(fy), ax = fx - x0, ay = fy - y0;
    var xa = x0 < 0 ? 0 : x0 > 255 ? 255 : x0, xb = x0 + 1 > 255 ? 255 : x0 + 1 < 0 ? 0 : x0 + 1,
        ya = y0 < 0 ? 0 : y0 > 255 ? 255 : y0, yb = y0 + 1 > 255 ? 255 : y0 + 1 < 0 ? 0 : y0 + 1, h = d.h;
    var top = h[ya * 256 + xa] * (1 - ax) + h[ya * 256 + xb] * ax, bot = h[yb * 256 + xa] * (1 - ax) + h[yb * 256 + xb] * ax;
    return Math.max(0, top * (1 - ay) + bot * ay);
  }
  // optional finer ground (pilot-lidar.js): fn(lat, lon, awsHeight) -> metres AMSL, or null to keep AWS
  var gsrc = null;
  PILOT.groundSource = function (fn) { gsrc = typeof fn === 'function' ? fn : null; return !!gsrc; };
  // drawing keeps the last known ground where a terrain tile is missing (not a hole to sea level); groundKnown says whether
  // the height here is known, so the HUD reads "unknown" instead of a height built on a guess
  var lastGround = 0;
  function groundLL(lat, lon) {
    var b = awsLL(lat, lon);
    if (gsrc) { try { var r = gsrc(lat, lon, b == null ? lastGround : b); if (r != null && isFinite(r)) return Math.max(-10, r); } catch (e) { warnOnce('groundSource', e); gsrc = null; } }
    if (b == null) return lastGround;
    lastGround = b; return b;
  }
  function groundKnownLL(lat, lon) {
    if (gsrc) { try { var r = gsrc(lat, lon, null); if (r != null && isFinite(r)) return true; } catch (e) { /* groundLL reports it */ } }
    return awsLL(lat, lon) != null;
  }
  function ground(x, y) { if (!demOK && !gsrc) return 0; var ll = toLL(x, y); return groundLL(ll[0], ll[1]); }
  PILOT.groundKnown = function (lat, lon) { try { return groundKnownLL(+lat, +lon); } catch (e) { return false; } };

  // ---- helpers (W01-S03)
  var RAD = Math.PI / 180;
  PILOT.dist = function (la1, lo1, la2, lo2) {
    var a = Math.sin((la2 - la1) * RAD / 2), b = Math.sin((lo2 - lo1) * RAD / 2);
    var h = a * a + Math.cos(la1 * RAD) * Math.cos(la2 * RAD) * b * b; return 6378137 * 2 * Math.atan2(Math.sqrt(h), Math.sqrt(1 - h));   // engine atan2 form, R_ATLAS; replaced by PILOT.geo when pilot-estate.js loads
  };
  PILOT.bearing = function (la1, lo1, la2, lo2) {
    var y = Math.sin((lo2 - lo1) * RAD) * Math.cos(la2 * RAD), x = Math.cos(la1 * RAD) * Math.sin(la2 * RAD) - Math.sin(la1 * RAD) * Math.cos(la2 * RAD) * Math.cos((lo2 - lo1) * RAD);
    return ((Math.atan2(y, x) / RAD) % 360 + 360) % 360;
  };
  PILOT.ground = function (lat, lon) { try { return groundLL(+lat, +lon) || 0; } catch (e) { return 0; } };
  function camLL() { var ll = toLL(cam.x, cam.y), g = ground(cam.x, cam.y);
    return { lat: ll[0], lon: ll[1], alt: cam.z, agl: cam.z - g, hdg: ((cam.yaw / RAD) % 360 + 360) % 360, pitch: cam.pitch, speed: cam.speed }; }
  PILOT.camLL = camLL;
  PILOT.cam = cam;
  function dest(lat, lon, brg, m) {   // great-circle destination
    var b = brg * RAD, d = m / 6378137, p1 = lat * RAD, p2 = Math.asin(Math.sin(p1) * Math.cos(d) + Math.cos(p1) * Math.sin(d) * Math.cos(b));
    return [p2 / RAD, lon + Math.atan2(Math.sin(b) * Math.sin(d) * Math.cos(p1), Math.cos(d) - Math.sin(p1) * Math.sin(p2)) / RAD];
  }

  // ---- imagery tiles (z10-15 by height round the camera; W01-S11 pauses loading in the FAST arc cruise)
  // B06 (R4 items 1-2, R5 item 2): one entry per requested tile { im, ok, loading, err, tries, retryAt, used, pre }.
  // Requests go centre-out (tileWindow), a jump prefetches its arrival window while the cruise pauses loading, a missing
  // tile is drawn from a coarser one already cached (lookup only), tiles the camera has left are abandoned, and a failed
  // tile is asked again later (TILE_RETRY) instead of leaving a hole for the session.
  var TILE_MAX = 12, preId = 0, pre = null, pend = [];
  function tileWake() { try { if (PILOT.pace && typeof PILOT.pace.wake === 'function') PILOT.pace.wake(); } catch (e) { /* idle pacing is optional */ } }
  function tileDone(t) { var i = pend.indexOf(t); if (i >= 0) pend.splice(i, 1); }
  // tileImg(x, y, z, force) -> the cache entry (requested now if it may be), or null when it is not cached and may not be asked
  // for yet. force: an arrival prefetch, allowed while imgPause holds the live window back (same in-flight cap).
  function tileImg(x, y, z, force) {
    var k = z + '/' + x + '/' + y, t = tiles[k];
    if (t && (t.ok || t.loading || performance.now() < t.retryAt)) return t;
    if (NO_NET || imgOff || (imgPause && !force)) return t || null;
    if (!srcOpen(satOK, satFails, 8, satFailAt, inflight)) return t || null;
    if ((!satOK && satFails < 8 && inflight >= 3) || inflight >= TILE_MAX) return t || null;   // probe gently until one tile works
    if (!t) { t = tiles[k] = { im: null, ok: false, loading: false, x: x, y: y, z: z, ov: -1, used: frameNo, tries: 0, retryAt: 0, pre: 0 }; nTiles++; }
    var im = new Image(); t.im = im; t.loading = true; t.err = false; inflight++; satTried = true; pend.push(t);
    im.crossOrigin = 'anonymous';
    im.onload = function () { if (t.im !== im) return; inflight--; t.loading = false; t.ok = true; tileDone(t); if (!satOK) { satOK = true; credits(); } tileWake(); };
    im.onerror = function () { if (t.im !== im) return; inflight--; t.loading = false; t.err = true; t.tries++; t.retryAt = retryAt(t.tries); tileDone(t);
      satFails++; satFailAt = performance.now(); credits(); };
    im.src = SAT.replace('{z}', z).replace('{y}', y).replace('{x}', x);
    return t;
  }
  function tileAbandon(t) {   // give the slot back: the camera has left this tile before it arrived
    if (!t.loading) return;
    var im = t.im; t.im = null; t.loading = false; inflight--; tileDone(t);
    if (im) { im.onload = im.onerror = null; try { im.src = ''; } catch (e) { /* ignore */ } }
  }
  function tileGeo(t) { if (t.ov !== originVer) { var a = tileLL(t.x, t.y, t.z), b = tileLL(t.x + 1, t.y + 1, t.z); t.nw = toLocal(a[0], a[1]); t.se = toLocal(b[0], b[1]); t.ov = originVer; } return t; }
  var GEO = { x: 0, y: 0, z: 0, ov: -1 };   // reused geometry for a tile that has no entry (drawn from an ancestor)
  function geoOf(x, y, z) { GEO.x = x; GEO.y = y; GEO.z = z; GEO.ov = -1; return tileGeo(GEO); }
  // ancestor fallback (lookup only, never a request): the nearest cached coarser tile, z-1 .. z-3; sets ancK to the step
  var ancK = 0;
  function tileAncestor(x, y, z) {
    for (var k = 1; k <= 3 && z - k >= 0; k++) {
      var a = tiles[(z - k) + '/' + (x >> k) + '/' + (y >> k)];
      if (a && a.ok) { a.used = frameNo; ancK = k; return a; }
    }
    return null;
  }
  // tileOrder(fx, fy, R) -> [[x, y], ...] the (2R+1)^2 window round tile coordinate (fx, fy), nearest the centre first.
  // Cached on (tile, quadrant, R) for the few windows a frame uses, so the steady state allocates nothing.
  var orderCache = {}, orderN = 0;
  function tileOrder(fx, fy, R) {
    var tx = Math.floor(fx), ty = Math.floor(fy), qx = fx - tx < 0.5 ? 0 : 1, qy = fy - ty < 0.5 ? 0 : 1, key = tx + ',' + ty + ',' + qx + qy + ',' + R;
    if (orderCache[key]) return orderCache[key];
    var cx0 = tx + 0.25 + qx * 0.5, cy0 = ty + 0.25 + qy * 0.5, out = [];
    for (var y = ty - R; y <= ty + R; y++) for (var x = tx - R; x <= tx + R; x++) out.push([x, y, (x + 0.5 - cx0) * (x + 0.5 - cx0) + (y + 0.5 - cy0) * (y + 0.5 - cy0)]);
    out.sort(function (p, q) { return p[2] - q[2] || p[1] - q[1] || p[0] - q[0]; });
    if (++orderN > 48) { orderCache = {}; orderN = 1; }
    orderCache[key] = out; return out;
  }
  // Survey window (owner addendum 20, RELAY-1806/1900): the imagery sharpens where the pilot is and covers the window round
  // him. zFine: the zoom under the view, now up to z18 low down (before B06 it stopped at z15 below 450 m: blurred at 92 m).
  // Phone, 390 px: 50 m -> z18, 100 m -> z17, 300 m -> z16, 320-636 m -> z15 (before: z15 at every height under 636 m).
  var ZFINE = 18, ZCOVER = 13;
  function zFine(agl) { agl = Math.max(1, agl); return clamp(15 - Math.round(Math.log(agl / 450) / Math.LN2), agl > 20000 ? 5 : 10, ZFINE); }   // ZOOMOUT: z5 at the top
  // tileWindow(lat, lon, agl, yaw, pitch[, z, cover]) -> { z, R, fx, fy, list }: the imagery window a camera at that pose
  // draws, nearest the window centre first. Default: the fine window round the point ahead (the z / ahead / R rule drawSat
  // always used, with zFine). cover: a 5x5 window at z centred on the camera itself (z13: about 15 km square in GB).
  function tileWindow(lat, lon, agl, yaw, pitch, zz, cover) {
    agl = Math.max(1, agl);
    var z = zz == null ? zFine(agl) : zz, la = lat, lo = lon;
    if (!cover) {
      var ahead = clamp(agl / Math.tan(Math.max(0.12, -pitch)), 300, Math.max(30000, agl * 1.5)) * 0.6;
      la = lat + Math.cos(yaw) * ahead / 111320; lo = lon + Math.sin(yaw) * ahead / (111320 * Math.cos(lat * RAD));
    }
    var t = tileXY(la, lo, z), R = cover ? 2 : Wd < 600 ? (z < 15 ? 2 : 1) : 2;
    return { z: z, R: R, fx: t[0], fy: t[1], list: tileOrder(t[0], t[1], R) };
  }
  // the levels drawn under a fine window: a camera-centred cover (z13) below 3 km whenever the fine zoom is 15 or more, and
  // a middle ring (z15 ahead) when the fine zoom is 17 or more; drawn coarse first, so the near ground is the sharpest
  function tileLevels(lat, lon, agl, yaw, pitch) {
    if (travelQuality.active) {
      var z = Math.min(zFine(agl), 13);
      return [tileWindow(lat, lon, agl, yaw, pitch, z, true)]; // camera-centred broad cover, no fine requests in transit
    }
    var f = tileWindow(lat, lon, agl, yaw, pitch), out = [f];
    if (f.z >= 17) out.push(tileWindow(lat, lon, agl, yaw, pitch, 15));
    if (f.z >= 15 && agl < 3000) out.push(tileWindow(lat, lon, agl, yaw, pitch, ZCOVER, true));
    return out;   // fine first (request order), drawn in reverse
  }
  // arrival prefetch (R4 item 1, K08 "coarse first"): nothing before the user commits to a flight; at its start the 1 to 4
  // coarser tiles (z-2 for a 3x3 window, z-3 for 5x5) that cover the arrival window, then its 9 or 25 tiles, centre-out,
  // ahead of the live window's requests.
  // The coarse ones are drawn by the ancestor fallback at arrival while the fine ones finish. A cancel drops them.
  function prefetchArrival(e) {
    if (NO_NET || imgOff || mode !== 'sat' || !Wd) { pre = null; return; }
    var w = tileWindow(e.lat, e.lon, e.agl, e.yaw, e.pitch), k = Math.min(w.z, w.R > 1 ? 3 : 2), seen = {}, list = [];
    w.list.forEach(function (q) { var key = (q[0] >> k) + '/' + (q[1] >> k); if (!seen[key] && list.length < 4) { seen[key] = 1; list.push([q[0] >> k, q[1] >> k, w.z - k]); } });
    w.list.forEach(function (q) { list.push([q[0], q[1], w.z]); });
    preId++; pre = { id: preId, z: w.z, coarse: list.length - w.list.length, list: list, i: 0 };
  }
  function preDrop() {   // a cancelled flight: give back the slots of arrival tiles still loading
    if (!pre) return;
    for (var i = pend.length - 1; i >= 0; i--) if (pend[i].pre === pre.id) tileAbandon(pend[i]);
    pre = null;
  }
  function pumpPrefetch() {
    if (!pre) return;
    var L = pre.list, now = performance.now();
    for (var n = 0; n < L.length; n++) { var t = tiles[L[n][2] + '/' + L[n][0] + '/' + L[n][1]]; if (t) { t.used = frameNo; t.pre = pre.id; } }   // never pruned or abandoned mid-flight
    while (pre.i < L.length) {
      var q = tileImg(L[pre.i][0], L[pre.i][1], L[pre.i][2], true);
      if (!q || !(q.ok || q.loading || now < q.retryAt)) break;   // no free slot: try again next frame
      q.used = frameNo; q.pre = pre.id; pre.i++;
    }
  }
  function prefetchStats() {
    if (!pre) return null;
    var ok = 0, cok = 0; pre.list.forEach(function (q, i) { var t = tiles[q[2] + '/' + q[0] + '/' + q[1]]; if (t && t.ok) { if (i < pre.coarse) cok++; else ok++; } });
    return { z: pre.z, coarse: pre.coarse, coarseOk: cok, n: pre.list.length - pre.coarse, asked: pre.i, ok: ok };
  }
  // abandon (R4 item 1.5): tiles still loading that no level of the view wants any more: finer than every level, or more
  // than one window from each level they could serve
  function tileSweep(lv) {
    for (var i = pend.length - 1; i >= 0; i--) {
      var t = pend[i], keep = pre && t.pre === pre.id;
      for (var q = 0; q < lv.length && !keep; q++) {
        var w = lv[q]; if (t.z > w.z + 1) continue;
        var sc = Math.pow(2, w.z - t.z), dx = (t.x + 0.5) * sc - w.fx, dy = (t.y + 0.5) * sc - w.fy, lim = 3 * w.R + 1.5 + sc / 2;
        keep = Math.abs(dx) <= lim && Math.abs(dy) <= lim;
      }
      if (!keep) tileAbandon(t);
    }
  }
  function pruneTiles() {   // phone (Wd < 600): at most 140 tiles cached (decoded imagery is ~260 KB a tile), drop 50
    var cap = Wd < 600 ? 140 : 360, drop = Wd < 600 ? 50 : 120;
    if (nTiles < cap) return;
    // survey windows (addendum 20): the cover tiles (z13 and coarser, 25 a window) count as 600 frames younger, so a window
    // visited again shows at once from memory while its finer tiles come back (from the browser's cache when it kept them)
    Object.keys(tiles).map(function (k) { return [k, tiles[k].used + (tiles[k].z <= ZCOVER ? 600 : 0)]; }).sort(function (a, b) { return a[1] - b[1]; }).slice(0, drop)
      .forEach(function (e) { var t = tiles[e[0]]; if (t.used === frameNo) return; tileAbandon(t); delete tiles[e[0]]; nTiles--; });
  }
  // the signal came back (online) or the tab is visible again: forget every wait and pause, ask again now
  function healTiles() {
    satFails = 0; demFails = 0; satFailAt = 0; demFailAt = 0;
    Object.keys(tiles).forEach(function (k) { var t = tiles[k]; if (t.err) { t.tries = 0; t.retryAt = 0; } });
    Object.keys(dems).forEach(function (k) { var d = dems[k]; if (d.err && d.retryAt !== Infinity) { d.tries = 0; d.retryAt = 0; } });
    credits(); tileWake();
  }
  W.addEventListener('online', healTiles);
  D.addEventListener('visibilitychange', function () { if (D.visibilityState === 'visible') healTiles(); });

  // ---- camera projection
  var Wd = 0, Ht = 0, F = 0, Fbase = 0, basis = null;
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

  // ---- view helper handed to layers each frame (W01-S13)
  function vProjectXYZ(x, y, z) { var c = cam3(x, y, z); if (c[2] < NEAR) return null; var s = scr(c); return { x: s[0], y: s[1], d: c[2] }; }
  function vProject(lat, lon, alt) { var p = toLocal(+lat, +lon); return vProjectXYZ(p[0], p[1], alt == null ? ground(p[0], p[1]) : +alt); }
  function vLine(a, b) {
    var p = toLocal(a[0], a[1]), q = toLocal(b[0], b[1]);
    line3([p[0], p[1], a[2] == null ? ground(p[0], p[1]) : a[2]], [q[0], q[1], b[2] == null ? ground(q[0], q[1]) : b[2]]);
  }
  function lodOf(agl, spd) { if (agl >= 150000) return 5; if (agl >= 25000) return 4; return Math.max(agl < 800 ? 0 : agl < 2500 ? 1 : agl < 6000 ? 2 : 3, spd > 900 ? 2 : spd > 300 ? 1 : 0); }
  function makeView() {
    var c = camLL(), R = Math.min(80000, 2500 + Math.max(0, c.agl) * 6), ah = R * 0.4;
    var ctr = toLL(cam.x + Math.sin(cam.yaw) * ah, cam.y + Math.cos(cam.yaw) * ah), dLat = R / 111320, dLon = R / (111320 * Math.cos(ctr[0] * RAD));
    return { w: Wd, h: Ht, f: F, cam: c, bbox: { s: ctr[0] - dLat, n: ctr[0] + dLat, w: ctr[1] - dLon, e: ctr[1] + dLon }, radius: R,
             lod: Math.max(lodOf(c.agl, cam.speed), travelQuality.active ? 2 : 0), reduced: REDUCED, mode: mode, project: vProject, projectXYZ: vProjectXYZ, line: vLine,
             alt: c.agl, wide: wideBox(c.agl) };
  }
  // ZOOMOUT: lat/lon box of the ground the screen can see (8 edge rays; rays above the horizon stop at a far ring)
  function wideBox(agl) {
    if (!basis) return null;
    var b = basis, h = Math.max(15, agl), far = clamp(h * 4, 20000, 1600000), s = 90, n = -90, w = 180, e = -180;
    var pts = [[0, 0], [Wd / 2, 0], [Wd, 0], [0, Ht / 2], [Wd, Ht / 2], [0, Ht], [Wd / 2, Ht], [Wd, Ht]];
    for (var i = 0; i <= pts.length; i++) {
      var x = cam.x, y = cam.y;
      if (i < pts.length) {
        var a = (pts[i][0] - Wd / 2) / F, c = (Ht / 2 - pts[i][1]) / F;
        var dx = b.r[0] * a + b.up[0] * c + b.fw[0], dy = b.r[1] * a + b.up[1] * c + b.fw[1], dz = b.up[2] * c + b.fw[2], hl = Math.hypot(dx, dy) || 1e-9;
        var t = dz < -1e-4 ? h / -dz : Infinity, reach = Math.min(far, t * hl);
        x += dx / hl * reach; y += dy / hl * reach;
      }
      var ll = toLL(x, y); if (ll[0] < s) s = ll[0]; if (ll[0] > n) n = ll[0]; if (ll[1] < w) w = ll[1]; if (ll[1] > e) e = ll[1];
    }
    return { s: s, n: n, w: w, e: e };
  }

  // ---- build the place: its real lines as flat routes, substations (origin is already at the place)
  // Owner addendum 5: no assumed or infill towers. A line's mapped vertices are not evidence of a tower (the
  // section may be underground), so nothing is drawn above the route; overhead or underground is not asserted.
  function dist(a, b) { return Math.hypot(b[0] - a[0], b[1] - a[1]); }
  function buildPlace() {
    towers = []; routes = []; subs = [];
    (P.lines || []).forEach(function (ln) {
      if (!KV[ln.kv]) return;
      var pts = []; ln.c.forEach(function (q) { var p = toLocal(q[1], q[0]); if (!pts.length || dist(pts[pts.length - 1], p) >= MERGE_M) pts.push(p); });
      if (pts.length < 2) return;
      var r = Infinity; pts.forEach(function (p) { r = Math.min(r, Math.hypot(p[0], p[1])); p.push(ground(p[0], p[1])); });
      routes.push({ kv: String(ln.kv), pts: pts, r: r });
    });
    routes.sort(function (a, b) { return a.r - b.r; });
    subs = (P.subs || []).map(function (s) { var q = toLocal(s[0], s[1]); return { p: q, name: s[2] || 'Substation (unnamed in OSM)', lat: s[0], lon: s[1] }; });
    built = performance.now();
    demAt(P.lat, P.lon);
  }

  // ---- flights (W01-S04, S06): flyTo(lat, lon, opts) -> Promise; long hops use the FAST arc
  function cancelFlight(why) { if (!flight) return; var f = flight; flight = null; imgPause = false; preDrop(); f.reject(why || 'cancelled'); }
  function placeCam(lat, lon, z, yaw, pitch) { var q = toLocal(lat, lon); cam.x = q[0]; cam.y = q[1]; cam.z = z; cam.yaw = yaw; cam.pitch = pitch; }
  function arrive(info) {
    if (info.source === 'place') setHash({ place: idx, at: null });
    else { setHash({ place: null }); writePose(true); }   // B04: the address holds where the camera is (place, height, heading)
    PILOT.emit('arrive', info);
  }
  function flyTo(lat, lon, o) {
    o = o || {}; lat = +lat; lon = +lon;
    if (!isFinite(lat) || !isFinite(lon) || Math.abs(lat) > 85 || Math.abs(lon) > 180) { var bad = Promise.reject(new Error('flyTo: bad coordinate')); bad.catch(noop); return bad; }
    cancelFlight('cancelled');
    if (steerFn) { steerFn = null; PILOT.emit('steer:cancel', { reason: 'flyTo' }); }   // one camera owner: a flight ends a follow (SatNav) instead of it steering away on arrival
    var c = camLL(), dkm = PILOT.dist(c.lat, c.lon, lat, lon) / 1000;
    var sd = o.dist == null ? 800 : Math.max(0, +o.dist || 0), agl = clamp(o.alt == null ? 230 : +o.alt || 0, 15, MAXALT);
    // Fly here (WP28, flight reports F01/F03/F04: every hop stopped halfway and tipped the view to -62 then -78 degrees):
    // a user's Fly here arrives in a hover beside the tapped point, keeping the pilot's own pitch; the point ends on the
    // crosshair (the nose). Stand-off HOVER_STANDOFF_M (never more than half the way, so never behind the start); the
    // height is what puts the point on the nose at that pitch, at least HOVER_MIN_AGL_M.
    var HOVER_STANDOFF_M = 150, HOVER_MIN_AGL_M = 40, keep = o.keepPitch != null ? !!o.keepPitch : /^(card|goto|tap)$/.test(String(o.source || ''));
    if (keep && o.pitch == null && o.alt == null && o.hdg == null && !o._swoop) {
      var kp = clamp(cam.pitch, -0.9, -0.12);
      sd = Math.min(HOVER_STANDOFF_M, Math.max(0, dkm * 500));
      agl = clamp(sd * Math.tan(-kp), HOVER_MIN_AGL_M, MAXALT);
      o = Object.assign({}, o, { pitch: sd > 0 ? -Math.atan2(agl, sd) : kp });
    }
    var hdg = o.hdg != null ? +o.hdg : (dkm > 0.05 ? PILOT.bearing(c.lat, c.lon, lat, lon) : c.hdg);
    // facing the target from here: stand off at most half the way, so "Fly here" on a near point never ends behind the camera (flying backwards, away from it)
    if (o.hdg == null && !o._swoop && dkm > 0.05) sd = Math.min(sd, dkm * 500);
    var e = sd > 0 ? dest(lat, lon, hdg + 180, sd) : [lat, lon];
    var pitch = clamp(o.pitch != null ? +o.pitch : (sd > 0 ? -Math.atan2(agl, sd) : -1.45), -1.45, 0.3);
    var end = { lat: e[0], lon: e[1], agl: agl, z: groundLL(lat, lon) + agl, yaw: hdg * RAD, pitch: pitch, tlat: lat, tlon: lon };
    var info = { lat: lat, lon: lon, source: o.source ? String(o.source) : '', id: o.id == null ? null : o.id, instant: !!(o.instant || REDUCED) };   // instant: no flight to watch (R6)
    target = o.beacon === false ? null : { lat: lat, lon: lon, label: o.label ? String(o.label) : '' };
    demAt(lat, lon);
    if (info.source !== 'place' && cardMode === 'place') showCard({ cap: 'FLYING TO', title: o.label || (lat.toFixed(5) + ', ' + lon.toFixed(5)), lat: lat, lon: lon }, true);
    PILOT.emit('depart', info);
    var p = new Promise(function (res, rej) {
      if (o.instant || REDUCED) {
        placeCam(end.lat, end.lon, end.z, end.yaw, end.pitch); cam.speed = 0; cruise = 0;
        if (Math.hypot(cam.x, cam.y) > 20000) setOrigin(lat, lon);
        arrive(info); res(info); return;
      }
      var arc = o.fast === true ? dkm > 0.5 : o.fast === false || o._swoop ? false : dkm > 5;
      flight = { from: { lat: c.lat, lon: c.lon, z: cam.z, yaw: cam.yaw, pitch: cam.pitch }, end: end, el: 0, arc: arc, info: info, resolve: res, reject: rej };
      if (o._swoop) {   // first arrival: the owner's arrival.mjs swoop, from behind and above
        var s0 = dest(end.lat, end.lon, hdg + 180 - 32, 3050); flight.from = { lat: s0[0], lon: s0[1], z: end.z + 1170, yaw: end.yaw - 0.5, pitch: -0.6 };
        placeCam(s0[0], s0[1], end.z + 1170, end.yaw - 0.5, -0.6);
      }
      flight.dyaw = turn(flight.from.yaw, end.yaw);
      if (arc) { flight.s = 3 + 2.2 * Math.log(Math.max(1, dkm)) / Math.LN2; flight.peak = Math.min(PILOT.maxAlt || 12000, 400 + dkm * 60); flight.cy = PILOT.bearing(c.lat, c.lon, end.lat, end.lon) * RAD; }
      else flight.s = o._swoop ? 3.2 : clamp(2.2 + dkm * 0.6, 2.2, 5);
      if (o.duration != null && isFinite(o.duration) && o.duration > 0) flight.s = clamp(+o.duration, 0.3, 60);   // caller-set flight time in seconds (ZOOMOUT + HYPERJUMP, one clamp)
      if (arc && o.peak != null && isFinite(o.peak)) flight.peak = clamp(+o.peak, 0, PILOT.maxAlt || 12000);   // HYPERJUMP: caller-set arc height (metres)
      zoomT = null;
      cam.speed = 0; cruise = 0;
    });
    p.catch(noop);
    return p;
  }
  function flyStep(rdt) {
    var f = flight, a = f.from, e = f.end, px = cam.x, py = cam.y;
    if (!f.pre) { f.pre = 1; prefetchArrival(e); }   // committed: the arrival tiles (coarse first) fill the slots the live window leaves free and load alone in the cruise
    f.el += rdt; var u = Math.min(1, f.el / f.s), k = ease(u);
    if (!demPause) e.z = Math.max(e.z, groundLL(e.tlat, e.tlon) + e.agl);
    var la = a.lat + (e.lat - a.lat) * k, lo = a.lon + (e.lon - a.lon) * k, z = a.z + (e.z - a.z) * k, yaw, pitch;
    if (f.arc) {   // climb - cruise - dive; the view tips down at the country racing below
      var hp = Math.min(1, Math.sin(Math.PI * u) * 1.6);
      z = z * (1 - hp) + (Math.max(a.z, e.z) + f.peak) * hp;
      yaw = u < 0.15 ? a.yaw + turn(a.yaw, f.cy) * ease(u / 0.15) : u < 0.75 ? f.cy : f.cy + turn(f.cy, e.yaw) * ease((u - 0.75) / 0.25);
      pitch = u < 0.2 ? a.pitch + (-0.75 - a.pitch) * ease(u / 0.2) : u < 0.8 ? -0.75 : -0.75 + (e.pitch + 0.75) * ease((u - 0.8) / 0.2);
      imgPause = u > 0.15 && u < 0.85;
    } else {
      yaw = a.yaw + f.dyaw * k; pitch = a.pitch + (e.pitch - a.pitch) * k;
      var z0 = Math.max(15, a.z), z1 = Math.max(15, e.z);
      if (z1 / z0 > 6 || z0 / z1 > 6) {   // ZOOMOUT: constant zoom rate, and the ground moves when the view is high
        z = Math.exp(Math.log(z0) + (Math.log(z1) - Math.log(z0)) * k);
        var kh = (z - z0) / (z1 - z0); la = a.lat + (e.lat - a.lat) * kh; lo = a.lon + (e.lon - a.lon) * kh;
      }
    }
    placeCam(la, lo, z, yaw, pitch);
    cam.speed = rdt > 0 ? Math.hypot(cam.x - px, cam.y - py) / rdt : 0;
    if (u >= 1) { flight = null; imgPause = false; pre = null; cam.speed = 0; arrive(f.info); f.resolve(f.info); }
  }
  function flyToPlace(i, instant, first) {
    if (!DATA || !DATA.places.length) { var r = Promise.reject(new Error('no places')); r.catch(noop); return r; }
    idx = ((i % DATA.places.length) + DATA.places.length) % DATA.places.length; P = DATA.places[idx];
    cancelFlight('cancelled');
    setOrigin(P.lat, P.lon); buildPlace();
    // Frame the beacon with the nearest real line behind it: stand on the far side of the coordinate.
    var near = []; routes.forEach(function (rt) { rt.pts.forEach(function (p) { near.push(p); }); });
    near.sort(function (a, b) { return Math.hypot(a[0], a[1]) - Math.hypot(b[0], b[1]); });
    var cxm = 0, cym = 0, nn = Math.min(20, near.length);
    for (var q = 0; q < nn; q++) { cxm += near[q][0]; cym += near[q][1]; }
    var dir = nn ? [cxm / nn, cym / nn] : [420, 680];
    cardMode = 'place'; renderCard(); credits();
    return PILOT.flyTo(P.lat, P.lon, { hdg: Math.atan2(dir[0], dir[1]) / RAD, dist: 800, alt: 230, pitch: -0.26, label: P.name, source: 'place', id: idx, instant: instant, _swoop: first });   // through PILOT.flyTo: the one clock (rule H38)
  }
  PILOT.flyTo = flyTo;
  PILOT.flyCaps = { duration: true, peak: true };   // flyTo honours o.duration and o.peak (HYPERJUMP)
  PILOT.flyToPlace = function (i, opts) { return flyToPlace(+i || 0, opts && opts.instant); };
  PILOT.places = function () { return DATA ? DATA.places : []; };
  PILOT.stop = function () { cancelFlight('cancelled'); if (steerFn) { steerFn = null; PILOT.emit('steer:cancel', { reason: 'stop' }); } cam.speed = 0; cruise = 0; };
  PILOT.setSpeed = function (mps) { cancelFlight('cancelled'); cruise = clamp(+mps || 0, 0, LAW.manualKmh() === null ? FASTV[fast] : LAW.cap(camLL().agl, false, REDUCED)); };
  Object.defineProperty(PILOT, '_timeScale', { get: function () { return timeScale; }, set: function (v) { timeScale = clamp(+v || 1, 0.1, 50); } });

  // ---- FAST (W01-S07..S10). Owner addendum 19: FAST is hold to boost. It never latches, and nothing flies or climbs by
  // itself: while FAST is held (the button, Enter on it, or the F key) the stick's top speed is higher (LAW.cap below);
  // let go and it is the plain law again. The levels stay as an API for modules and tests (contract section 4): a level
  // only raises what PILOT.setSpeed may ask for; it no longer starts a cruise of its own.
  var fb = D.createElement('button'), boost = false;
  fb.type = 'button'; fb.id = 'p-fast'; fb.className = 'pbtn'; fb.textContent = 'FAST'; fb.setAttribute('aria-pressed', 'false');
  fb.setAttribute('aria-label', 'FAST: select 20000 km/h; select again for 1000 km/h');
  D.body.appendChild(fb);
  function setFast(l) {
    l = clamp(Math.round(+l || 0), 0, 3); fast = l;
    if (l > 0) { cancelFlight('cancelled'); settle = false; }
    else { cruise = Math.min(cruise, 60); if (camLL().agl > 1500) settle = true; }
    fb.textContent = l ? 'FAST ' + l : 'FAST'; fb.setAttribute('aria-pressed', l || boost ? 'true' : 'false'); fb.setAttribute('data-level', l);
    PILOT.emit('fast', { level: l });
  }
  if (PILOT.event) PILOT.event('boost', { owner: 'core', kind: 'fact', payload: '{on}' });   // declared where the core keeps a list of its events (B08)
  function setBoost(on) {
    on = !!on; if (on === boost) return boost;
    boost = on; fb.setAttribute('aria-pressed', on || fast ? 'true' : 'false');
    PILOT.emit('boost', { on: on });
    return boost;
  }
  fb.addEventListener('pointerdown', function (e) { if (LAW.manualKmh() !== null || e.button > 0) return; try { fb.setPointerCapture(e.pointerId); } catch (x) {} setBoost(true); });
  ['pointerup', 'pointercancel', 'lostpointercapture', 'blur'].forEach(function (n) { fb.addEventListener(n, function () { if (LAW.manualKmh() === null) setBoost(false); }); });
  fb.addEventListener('keydown', function (e) { if (LAW.manualKmh() === null && e.key === 'Enter' && !e.repeat) setBoost(true); });
  fb.addEventListener('keyup', function (e) { if (LAW.manualKmh() === null && e.key === 'Enter') setBoost(false); });
  PILOT.toggleTravelFast = function () { return PILOT.setManualSpeedKmh(boost ? 1000 : 20000); };
  fb.addEventListener('click', function (e) { e.preventDefault(); if (LAW.manualKmh() !== null) PILOT.toggleTravelFast(); }); // manual FAST latches; AUTO stays hold-to-boost
  fb.addEventListener('contextmenu', function (e) { e.preventDefault(); });   // a long press on a phone opens no menu
  W.addEventListener('blur', function () { if (LAW.manualKmh() === null) setBoost(false); });
  PILOT.setFast = setFast;
  PILOT.fast = function () { return fast; };
  PILOT.boost = function (on) { return on == null ? boost : setBoost(on); };

  // ---- HUD + card
  var HDG = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'];
  function nearest() {
    var best = null, bd = 1e12;
    subs.forEach(function (s) { var d = Math.hypot(s.p[0] - cam.x, s.p[1] - cam.y); if (d < bd) { bd = d; best = { n: s.name, kind: 'substation (OSM)' }; } });
    if (target) { var tp = toLocal(target.lat, target.lon), dp = Math.hypot(tp[0] - cam.x, tp[1] - cam.y); if (dp < bd) { bd = dp; best = { n: target.label || 'target', kind: 'target' }; } }
    return best ? { n: best.n, kind: best.kind, d: bd } : null;
  }
  function fmtD(m) { return m < 1000 ? Math.round(m) + ' m' : (m / 1000).toFixed(1) + ' km'; }
  // B04 (review R3 item 4): one height formatter. Below 10 km whole metres; 10 to 100 km one decimal km; above that whole km.
  function fmtH(m) { m = +m; if (!isFinite(m)) return 'unknown'; var a = Math.abs(m);
    return a < 10000 ? Math.round(m) + ' m' : a < 100000 ? (m / 1000).toFixed(1) + ' km' : Math.round(m / 1000) + ' km'; }
  PILOT.fmtHeight = fmtH;
  function hud() {
    var c = view.cam, deg = c.hdg, n = nearest();
    $('h-hdg').textContent = String(Math.round(deg) % 360).padStart(3, '0') + '° ' + HDG[Math.round(deg / 45) % 8];
    var gk = (demOK || !!gsrc) && groundKnownLL(c.lat, c.lon);   // without terrain here the ground is unknown, never zero (R5: a failed or loading tile too)
    $('h-alt-t').textContent = gk ? 'AGL' : 'ALT';
    $('h-alt').textContent = gk ? fmtH(c.agl) : '~' + fmtH(cam.z);
    $('h-alt').title = gk ? 'Height above ground' : 'Terrain not loaded: height above sea level, ground unknown';
    $('h-gnd').textContent = gk ? Math.round(cam.z - c.agl) + ' m AMSL · you ' + Math.round(cam.z) + ' m AMSL' : 'unknown (terrain not loaded)';
    var actualKmh = Math.round(cam.speed * 3.6);
    $('h-spd').textContent = actualKmh + ' km/h';
    $('p-speed-actual').textContent = actualKmh + ' km/h';
    $('p-speed-meter').value = Math.min(20000, actualKmh);
    $('h-spd').setAttribute('data-fast', fast ? String(fast) : '');   // FAST shows as colour here; the level is on #p-fast
    $('h-pos').textContent = c.lat.toFixed(5) + ', ' + c.lon.toFixed(5);
    $('h-near').textContent = n ? n.n + ' · ' + fmtD(n.d) : '—';
    var tape = $('h-tape'), s = '';
    for (var k = -4; k <= 4; k++) { var d = (Math.round(deg / 10) * 10 + k * 10 + 360) % 360; s += (d % 90 === 0 ? HDG[d / 45] : String(d).padStart(3, '0')) + '  '; }
    tape.textContent = s;
    if (hovering()) $('h-spd').textContent = 'HOVER';   // release means hover, and the strip says so (addendum 19)
    else if (boost && !fast) $('h-spd').setAttribute('data-fast', '1');   // FAST held shows in the colour of a level
  }
  function credits() {
    var c = [];
    if (mode === 'sat') {
      if (imgOff) c.push(groundStyle === 'slate' ? CREDIT.chosenOffSlate : CREDIT.chosenOff);   // switched off by the person: said so, never "offline"
      else if (satOK) c.push(CREDIT.sat); else if (satTried || NO_NET) c.push(groundStyle === 'slate' ? CREDIT.offSlate : CREDIT.off);
    }
    else if (modes[mode] && modes[mode].credit) c.push(modes[mode].credit);
    if (demOK) c.push(CREDIT.dem);
    layers.forEach(function (l) { if (l.visible !== false && l.credit) c.push(String(l.credit)); });
    Object.keys(creditReg).forEach(function (k) { c.push(creditReg[k]); });
    c = c.filter(function (x, i) { return x && c.indexOf(x) === i; });
    var el = $('credit'); el.textContent = c.join(' · '); el.title = c.join('\n');
    // no SAT badge (DUPLICATES.md #3): the view control shows the view, and a failure is in this credit line ("Imagery offline: …");
    // it also flashes once under the HUD strip, the only text that shows over the map while the HUD is collapsed (GLASSHUD-17)
    var satBad = mode === 'sat' && !imgOff && !satOK && (satTried || NO_NET);
    // first screen stays calm (owner review): a failure on first load is told only by the credit line; a later SAT choice that fails flashes
    if (satBad && !satBadShown && (W.performance ? performance.now() : 1e9) > 10000) hudAlert(groundStyle === 'slate' ? 'Satellite imagery not loaded: showing the map ground' : 'Satellite imagery not loaded: showing the plain ground grid');
    satBadShown = satBad;
  }
  var satBadShown = false;
  PILOT.credit = function (id, text) { if (text == null || text === '') delete creditReg[id]; else creditReg[id] = String(text); credits(); };
    $('credit').addEventListener('click', function () { this.classList.toggle('open'); });
  function cardExtra() { var x = $('c-x'); if (!x) { x = D.createElement('div'); x.id = 'c-x'; $('card').insertBefore(x, $('c-ctx')); } return x; }
  function renderCard() {
    var cap = $('card').querySelector('.cap'); if (cap) cap.textContent = 'Place tour';
    cardExtra().textContent = '';
    if (!P) return;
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
    $('c-ctx').textContent = (P.lines || []).length + ' grid line runs and ' + (P.subs || []).length + ' substations within 6 km (OpenStreetMap, ODbL). Tower markers only at the mapped points of sections tagged as overhead lines; none assumed.';
  }
  function showCard(o, internal) {
    var el = $('card');
    if (!o) { cardMode = 'place'; renderCard(); return el; }
    cardMode = internal ? 'place' : 'ext';   // the core's own "flying to" card still yields to the code place card
    el.classList.remove('min'); if (!internal) D.body.classList.remove('p-card-off');
    var cap = el.querySelector('.cap'); if (cap) cap.textContent = o.cap || 'SELECTED';
    $('c-name').textContent = o.title || '';
    var has = o.lat != null && o.lon != null && isFinite(o.lat) && isFinite(o.lon);
    $('c-ll').textContent = has ? (+o.lat).toFixed(5) + ', ' + (+o.lon).toFixed(5) : '';
    $('c-n').textContent = ''; $('c-files').textContent = ''; $('c-ctx').textContent = '';
    var x = cardExtra(); x.innerHTML = o.html || '';
    // one Fly here on a card (T1 item 4, RELAY-1803): a card whose own html brings a Fly here control keeps that one and the
    // core adds none; the coordinates are written once, in #c-ll above
    var ownFly = false, cbs = x.querySelectorAll('button');
    for (var ci = 0; ci < cbs.length; ci++) if (/^fly here$/i.test(String(cbs[ci].textContent).trim())) ownFly = true;
    if (has && !internal && !ownFly) {
      var b = D.createElement('button'); b.type = 'button'; b.className = 'pbtn'; b.textContent = 'Fly here'; b.setAttribute('data-p-card-fly', '');
      b.addEventListener('click', function () { PILOT.flyTo(+o.lat, +o.lon, { dist: 600, label: o.title, source: 'card', id: o.id }); });   // through PILOT.flyTo: the one clock (WP12B) and the framing pose (N3)
      x.appendChild(b);
    }
    return el;
  }
  PILOT.card = function (o) { return showCard(o || null, false); };
  var noteT = 0;
  // PILOT.note(text, ms, act): ms 0 = stays until dismissed (a close button is added) and comes back after any shorter note
  // that covers it; act {label, run} adds one action button (B09: "The tour places could not be loaded... Retry").
  // PILOT.note(null) / the close button / PILOT.noteClear() remove the lasting note. Any other ms (or none) behaves as before.
  var noteKeep = null;
  function noteShow(text, ms, act) {
    var n = $('note'); n.textContent = String(text); n.hidden = false; clearTimeout(noteT);
    function btn(label, aria, fn) { var b = D.createElement('button'); b.type = 'button'; b.className = 'note-btn'; b.textContent = label; if (aria) b.setAttribute('aria-label', aria);
      b.addEventListener('click', function (e) { e.stopPropagation(); try { fn(); } catch (x) { warnOnce('note action', x); } }); n.appendChild(b); return b; }
    if (act && act.label && typeof act.run === 'function') btn(act.label, null, act.run).setAttribute('data-note-act', '');
    if (ms === 0) btn('\u00d7', 'Dismiss', function () { PILOT.noteClear(); }).setAttribute('data-note-close', '');
    else noteT = setTimeout(function () { if (noteKeep) noteShow(noteKeep.text, 0, noteKeep.act); else n.hidden = true; }, ms || 5000);
  }
  PILOT.note = function (text, ms, act) {
    if (text == null) { PILOT.noteClear(); return; }
    if (ms === 0) noteKeep = { text: String(text), act: act };
    noteShow(text, ms, act);
  };
  PILOT.noteClear = function () { noteKeep = null; clearTimeout(noteT); $('note').hidden = true; };

  // ---- HUD slots (W01-S16)
  var slots = {};
  function slotEl(name) {
    if (slots[name]) return slots[name];
    var el = D.createElement('div'); el.id = 'p-hud-' + name; el.className = 'p-hud p-hud-' + name;
    (name === 'status' ? $('hud-x') : D.body).appendChild(el);   // status lines live in the HUD details, never stacked over the map
    slots[name] = el; layoutSlots(); return el;
  }
  function layoutSlots() {
    if (!slots) return;   // early credits()/alert calls run before the slot table exists
    var hb = $('hud').getBoundingClientRect().bottom + 4, y = hb;
    if (slots.top) { slots.top.style.top = y + 'px'; y += slots.top.offsetHeight + (slots.top.offsetHeight ? 4 : 0); }
    if (slots.left) slots.left.style.top = y + 'px';
    if (slots.right) slots.right.style.top = y + 'px';
    if (slots.bottom) {
      var fl = $('p-bl'), card = $('card'), ref = fl && fl.offsetHeight ? fl : card.offsetHeight ? card : null;   // above the stick, else the card
      if (ref) slots.bottom.style.bottom = (W.innerHeight - ref.getBoundingClientRect().top + 6) + 'px';
    }
  }
  // HUD details toggle (HUD.md): collapsed strip by default on phones, expanded on wide pointer-fine screens
  function setHudX(on) {
    on = !!on; $('hud-x').hidden = !on; D.body.classList.toggle('p-hudx', on);
    var b = $('b-hudx'); b.setAttribute('aria-expanded', on ? 'true' : 'false'); b.title = (on ? 'Hide' : 'Show') + ' flight details';
    if (on) { $('hud-alert').hidden = true; clearTimeout(alertT); }
    layoutSlots();
  }
  // alerts (UI2 lane HUD, GLASSHUD-17): the only HUD text over the map while collapsed, and only for a few seconds
  var ALERT_RX = /unavailable|offline|could not|cannot|failed|error|not loaded/i, alertT = 0;
  function hudAlert(text, ms) {
    var a = $('hud-alert'); a.textContent = String(text || ''); a.hidden = !text; clearTimeout(alertT);
    alertT = setTimeout(function () { a.hidden = true; a.textContent = ''; layoutSlots(); }, ms || 6000); layoutSlots();
  }
  PILOT.hudAlert = hudAlert;
  PILOT.hudDetails = function (on) { if (on != null) setHudX(on); return D.body.classList.contains('p-hudx'); };
  function flipHudX() { setHudX(!D.body.classList.contains('p-hudx')); }
  function slotKey(slot) {
    var parts = String(slot || '').split(':'), base = parts[0], key = (parts[1] || '_').replace(/[^\w-]/g, '');
    if (!/^(top|left|right|bottom|status)$/.test(base)) { warnOnce('hud slot ' + base, 'unknown slot, using status'); base = 'status'; }
    return { base: base, key: key, id: base + ':' + key };
  }
  // hudRoute (declutter SHEET, GANGWAY-46): send one HUD row (e.g. 'top:modes') into another container, such as the
  // command sheet; the module keeps calling PILOT.hud as before. host null puts the row back in its slot.
  var hudRoutes = {};
  PILOT.hudRoute = function (slot, host) {
    var s = slotKey(slot), from = hudRoutes[s.id] || slots[s.base];
    if (host) hudRoutes[s.id] = host; else delete hudRoutes[s.id];
    var to = host || slotEl(s.base);
    if (from && from !== to) for (var i = from.children.length - 1; i >= 0; i--) if (from.children[i].getAttribute('data-key') === s.key) to.appendChild(from.children[i]);
    layoutSlots(); return to;
  };
  PILOT.hud = function (slot, html) {
    var s = slotKey(slot), base = s.base, key = s.key;
    var el = hudRoutes[s.id] || slotEl(base), sub = null;
    for (var i = 0; i < el.children.length; i++) if (el.children[i].getAttribute('data-key') === key) sub = el.children[i];
    if (!sub) { sub = D.createElement('div'); sub.className = 'p-hud-sub'; sub.setAttribute('data-key', key); el.appendChild(sub); }
    if (html == null || html === '') { sub.innerHTML = ''; sub.hidden = true; }
    else { if (typeof html === 'string') sub.innerHTML = html; else { sub.textContent = ''; sub.appendChild(html); } sub.hidden = false; }
    if (base === 'status') {   // alerts flash once under the strip (hudAlert); the line itself stays in the details
      var al = !sub.hidden && ALERT_RX.test(sub.textContent), t = sub.textContent.trim();
      if (al) { sub.setAttribute('data-alert', ''); if (sub.getAttribute('data-alerted') !== t) { sub.setAttribute('data-alerted', t); hudAlert(t); } }
      else { sub.removeAttribute('data-alert'); sub.removeAttribute('data-alerted'); }
    }
    layoutSlots(); if (PILOT.keys) PILOT.keys.sync();
    return sub;
  };

  // ---- panel dock (W01-S17): bottom sheet on phones, side sheet from 900 px
  var panels = {}, openName = null, tabsEl = null, sheet = null, sheetT = null, sheetB = null, tabDefault = true;
  function ensureDock() {
    if (sheet) return;
    tabsEl = D.createElement('div'); tabsEl.id = 'p-tabs'; tabsEl.setAttribute('role', 'toolbar'); tabsEl.setAttribute('aria-label', 'Panels'); D.body.appendChild(tabsEl);
    sheet = D.createElement('section'); sheet.id = 'p-sheet'; sheet.hidden = true; sheet.setAttribute('aria-labelledby', 'p-sheet-t');
    var hd = D.createElement('header'); sheetT = D.createElement('h2'); sheetT.id = 'p-sheet-t';
    var x = D.createElement('button'); x.type = 'button'; x.className = 'pbtn'; x.textContent = '✕'; x.setAttribute('aria-label', 'Close panel'); x.addEventListener('click', closePanel);
    hd.appendChild(sheetT); hd.appendChild(x); sheet.appendChild(hd);
    sheetB = D.createElement('div'); sheetB.className = 'p-sheet-b'; sheet.appendChild(sheetB);
    D.body.appendChild(sheet); D.body.classList.add('p-has-tabs');
  }
  function openPanel(name) {
    var p = panels[name]; if (!p) return;
    if (openName && openName !== name) PILOT.emit('panel', { name: openName, open: false });
    Object.keys(panels).forEach(function (k) { panels[k].body.hidden = k !== name; panels[k].tab.setAttribute('aria-expanded', k === name ? 'true' : 'false'); });
    sheetT.textContent = p.title; sheet.hidden = false; openName = name; D.body.classList.add('p-panel-open');
    if (W.innerWidth < 900 && D.body.classList.contains('p-hudx')) setHudX(false);   // the details panel and a sheet never stack on phones
    PILOT.emit('panel', { name: name, open: true });
  }
  function closePanel() {
    if (!openName) return; var n = openName; openName = null;
    if (panels[n]) panels[n].tab.setAttribute('aria-expanded', 'false');
    sheet.hidden = true; D.body.classList.remove('p-panel-open');
    PILOT.emit('panel', { name: n, open: false });
  }
  PILOT.panel = function (name, html, o) {
    o = o || {}; ensureDock(); name = String(name); var p = panels[name], isNew = false;
    if (!p) {
      var tab = D.createElement('button'); tab.type = 'button'; tab.className = 'pbtn'; tab.id = 'p-tab-' + name.replace(/[^\w-]/g, '');
      tab.setAttribute('aria-controls', 'p-sheet'); tab.setAttribute('aria-expanded', 'false');
      tab.addEventListener('click', function () { if (openName === name) closePanel(); else openPanel(name); });
      var body = D.createElement('div'); body.className = 'p-pbody'; body.hidden = true; sheetB.appendChild(body);
      p = panels[name] = { tab: tab, body: body, title: name, icon: '', tabbed: false }; isNew = true;
      setTab(p, o.tab != null ? o.tab !== false : tabDefault);
    } else if (o.tab != null) setTab(p, o.tab !== false);
    if (o.icon) p.icon = String(o.icon);
    if (o.title) p.title = String(o.title);
    p.tab.textContent = p.title; p.tab.title = p.title;   // plain names, no code prefixes (UI review)
    if (html != null) { if (typeof html === 'string') p.body.innerHTML = html; else { p.body.textContent = ''; p.body.appendChild(html); } }
    if (openName === name) sheetT.textContent = p.title;
    if (isNew) PILOT.emit('panel:add', { name: name, title: p.title, icon: p.icon, tab: p.tabbed });
    if (o.open) openPanel(name); else if (o.open === false && openName === name) closePanel();
    if (PILOT.keys) PILOT.keys.sync();
    return p.body;
  };
  // {tab:false} (declutter SHEET, GANGWAY-46): the panel lives only in the sheet, with no #p-tabs button; a command
  // layer lists it from PILOT.panels() / the 'panel:add' event. PILOT.panelTabs(false) makes that the default for
  // every panel, including those already registered (call it before the modules load).
  function setTab(p, on) {
    on = !!on;
    if (on && !p.tabbed) tabsEl.appendChild(p.tab);
    else if (!on && p.tab.parentNode) p.tab.parentNode.removeChild(p.tab);
    p.tabbed = on;
  }
  PILOT.panelTabs = function (on) { ensureDock(); tabDefault = on !== false; Object.keys(panels).forEach(function (k) { setTab(panels[k], tabDefault); }); return tabDefault; };
  PILOT.panels = function () { return Object.keys(panels).map(function (k) { var p = panels[k]; return { name: k, title: p.title, icon: p.icon, tab: p.tabbed, open: openName === k }; }); };
  PILOT.openPanelName = function () { return openName; };
  PILOT.openPanel = openPanel;
  PILOT.closePanel = closePanel;

  // ---- data (W01-S19): memoised, de-duplicated fetches; offline mode never leaves this origin
  // o.timeout covers the whole read. o.firstByte (optional) is a shorter deadline for the response headers only; once
  // headers arrive the timer is re-armed with o.timeout for the body, so a slow but healthy link is never cut mid-file.
  var memo = {};
  function fetchAny(url, o, kind) {
    o = o || {}; var key = kind + ' ' + url, host, same;
    try { var u = new URL(url, location.href); host = u.host; same = u.origin === location.origin; } catch (e) { host = String(url); same = false; }
    if (o.cache !== false && memo[key]) return memo[key];
    var p = new Promise(function (res, rej) {
      if (NO_NET && !same) { rej(new Error('offline: not fetching ' + host)); return; }
      var ctl = W.AbortController ? new AbortController() : null, why = null, total = o.timeout || 20000, fb = o.firstByte && o.firstByte < total ? o.firstByte : 0;
      function fail(m, stage, status) { var e = new Error(m + ' ' + host); e.stage = stage; e.host = host; if (status) e.status = status; return e; }
      function arm(ms, stage, text) { return setTimeout(function () { why = fail(text, stage); if (ctl) ctl.abort(); rej(why); }, ms); }
      var tm = fb ? arm(fb, 'firstbyte', 'no answer in ' + Math.round(fb / 1000) + ' s') : arm(total, 'timeout', 'timeout');
      fetch(url, ctl ? { signal: ctl.signal } : {}).then(function (r) {
        if (fb) { clearTimeout(tm); tm = arm(total, 'timeout', 'timeout (body)'); }
        if (!r.ok) throw fail('HTTP ' + r.status, 'http', r.status);
        return kind === 'json' ? r.json() : r.text();
      }).then(function (d) { clearTimeout(tm); res(d); }, function (e) {
        clearTimeout(tm); if (why) return rej(why);
        if (e && e.stage) return rej(e);
        rej(fail((e && e.name === 'SyntaxError' ? 'unreadable data' : (e && e.message) || 'fetch failed'), e && e.name === 'SyntaxError' ? 'parse' : 'network'));
      });
    });
    if (o.cache !== false) { memo[key] = p; p.catch(function () { if (memo[key] === p) delete memo[key]; }); }
    return p;
  }
  // GridAtlas moved to its own domain (gridatlas.globalgrid2050.com). The old address now answers with a
  // cross-origin redirect that browsers can refuse, so read from the new host and fall back to the old once.
  var GA_NEW = 'https://gridatlas.globalgrid2050.com/', GA_OLD = 'https://ventusltd.github.io/gridatlas/';
  function gaFix(url) { return String(url).indexOf(GA_OLD) === 0 ? GA_NEW + String(url).slice(GA_OLD.length) : url; }
  // Order: new host, then the same files pinned on GitHub raw (CORS open, text/plain, rate-limited per address), then
  // the old host. The raw copy is pinned to gridatlas@98b5004c, which holds atlas/releases/202608300453-atlas-v9 and
  // data/repd_browser_registry_202611132345.json byte-identical to main (releases are immutable).
  var GA_RAW = 'https://raw.githubusercontent.com/Ventusltd/gridatlas/98b5004c5eda9f2ed915fb6fca4b9bbcaa426ca5/';
  var GA_HOSTS = [GA_NEW, GA_RAW, GA_OLD];
  var GA_FIRST_BYTE = 6000, GA_SKIP_MS = 60000;
  // Session memory (this page only, never stored): a host that failed is skipped for 60 s, so later files go straight to
  // the host that works; after 60 s the earlier host is asked again, so a recovered primary comes back without a reload.
  var gaSkip = {}, gaClock = function () { return Date.now(); };
  function gaOrder() {
    var now = gaClock(), hs = GA_HOSTS.filter(function (h) { return !(gaSkip[h] > now); });
    return hs.length ? hs : GA_HOSTS.slice();
  }
  function hostName(b) { return b === GA_RAW ? 'raw.githubusercontent.com (pinned copy)' : b === GA_OLD ? 'ventusltd.github.io (old address)' : 'gridatlas.globalgrid2050.com'; }
  function fetchGA(url, o, kind) {
    var u = gaFix(url);
    if (String(u).indexOf(GA_NEW) !== 0) return fetchAny(u, o, kind);
    var rest = String(u).slice(GA_NEW.length), opt = {}, k, tried = [], hs = gaOrder();
    for (k in (o || {})) opt[k] = o[k];
    opt.firstByte = GA_FIRST_BYTE;                          // headers deadline per host; the body keeps the caller's timeout
    function via(i) {
      var base = hs[i];
      return fetchAny(base + rest, opt, kind).then(function (d) { delete gaSkip[base]; gaServed(base, base + rest); return d; }, function (e) {
        var why = (e && e.message) || 'failed';
        tried.push({ host: base, name: hostName(base), why: why, stage: e && e.stage || null });
        if (!NO_NET && !(e && e.stage === 'http' && e.status === 404) && !(e && e.stage === 'parse')) gaSkip[base] = gaClock() + GA_SKIP_MS;
        if (NO_NET) throw e;                                  // offline mode: one plain 'offline' answer, no host walk
        if (i + 1 < hs.length) return via(i + 1);
        var all = new Error('GridAtlas data unreachable: ' + tried.map(function (t) { return t.why; }).join('; '));
        all.tried = tried; all.stage = NO_NET ? 'offline' : 'all'; throw all;
      });
    }
    return via(0).catch(function (e) { gaFailed(u, e, tried); throw e; });
  }
  // DATA-1 (WP03): which host served, an honest message when every host failed, and one Retry for all layers.
  var gaSt = { state: 'idle', host: null, url: null, error: null, tried: [], failures: 0 };
  var FAIL_TEXT = 'Grid data could not be loaded (host unreachable). Lines and substations are unknown, not absent.';
  function gaServed(base, url) {
    var was = gaSt.state === 'ok' ? gaSt.host : null;
    gaSt.state = 'ok'; gaSt.host = base; gaSt.url = url; gaSt.error = null; failBox(false);
    if (was !== base) PILOT.emit('data:host', { host: base, name: hostName(base), url: url, hosts: GA_HOSTS.slice() });
  }
  function gaFailed(url, e, tried) {
    if (NO_NET) { gaSt.state = 'offline'; return; }   // offline mode never leaves this origin: not a host failure
    gaSt.failures++;
    if (gaSt.state === 'ok') return;                   // another file already came through: per-layer notes cover this one
    gaSt.state = 'failed'; gaSt.url = url; gaSt.error = (e && e.message) || 'failed'; gaSt.tried = tried.slice();
    failBox(true);
    PILOT.emit('data:fail', { url: url, error: gaSt.error, tried: tried.slice(), message: FAIL_TEXT });
  }
  // The box sits just under the HUD strip (never over it), at the top, clear of the crosshair.
  function placeBox(b) {
    var h = document.getElementById('hud'), r = h && !h.hidden ? h.getBoundingClientRect() : null;
    b.style.top = Math.max(8, Math.round(r && r.height ? r.bottom + 6 : 8)) + 'px';
  }
  function failBox(show) {
    var b = document.getElementById('p-datafail');
    if (!show) { if (b) b.hidden = true; return; }
    if (!b) {
      b = document.createElement('div'); b.id = 'p-datafail'; b.setAttribute('role', 'alert');
      b.style.cssText = 'position:fixed;left:8px;right:8px;top:8px;z-index:60;max-width:560px;margin:0 auto;' +
        'display:flex;gap:8px;align-items:center;padding:6px 8px;border-radius:8px;background:rgba(20,12,8,.92);color:#ffd9a8;' +
        'border:1px solid #c77a2a;font:600 13px/1.3 system-ui,sans-serif;pointer-events:auto';
      b.innerHTML = '<span style="flex:1;min-width:0"><span class="p-datafail-text"></span>' +
        '<small class="p-datafail-why" style="display:block;font-weight:400;font-size:11px;opacity:.85;overflow-wrap:anywhere"></small></span>' +
        '<button type="button" class="p-datafail-retry" ' +
        'style="min-width:64px;min-height:44px;border-radius:6px;border:1px solid #c77a2a;background:#2a1a0e;color:#ffd9a8;font:inherit;cursor:pointer">Retry</button>';
      b.querySelector('.p-datafail-text').textContent = FAIL_TEXT;
      b.querySelector('.p-datafail-retry').addEventListener('click', function () { PILOT.data.retry(); });
      document.body.appendChild(b);
      W.addEventListener('resize', function () { if (!b.hidden) placeBox(b); });
      var hud = document.getElementById('hud');
      if (hud && W.ResizeObserver) new ResizeObserver(function () { if (!b.hidden) placeBox(b); }).observe(hud);
    }
    b.querySelector('.p-datafail-why').textContent = gaSt.tried.map(function (t) { return t.why; }).join(' · ');
    b.hidden = false; placeBox(b);
  }
  PILOT.data = { GA: GA_NEW, GA_FALLBACK: GA_OLD, GA_RAW: GA_RAW, GA_HOSTS: GA_HOSTS, FAIL_TEXT: FAIL_TEXT,
    FIRST_BYTE_MS: GA_FIRST_BYTE, SKIP_MS: GA_SKIP_MS,
    fetchJSON: function (url, o) { return fetchGA(url, o, 'json'); },
    fetchText: function (url, o) { return fetchGA(url, o, 'text'); },
    // link targets: an old-host GridAtlas address becomes the new host (data reads keep the host order)
    gaLink: function (url) { return url ? gaFix(url) : url; },
    status: function () { return { state: gaSt.state, host: gaSt.host, name: gaSt.host ? hostName(gaSt.host) : null, url: gaSt.url, error: gaSt.error,
      tried: gaSt.tried.slice(), failures: gaSt.failures, hosts: GA_HOSTS.slice(), order: gaOrder(), offline: NO_NET }; },
    // Retry: forget the failure and the skipped hosts (failed fetches are already out of the memo), ask every layer to load again
    retry: function () { gaSt.state = 'idle'; gaSt.error = null; gaSt.tried = []; gaSkip = {}; failBox(false); PILOT.emit('data:retry', {}); },
    _clock: function (fn) { gaClock = typeof fn === 'function' ? fn : function () { return Date.now(); }; } };   // test hook

  // ---- URL hash state (keeps every module's keys)
  function hashPairs() { return location.hash.replace(/^#/, '').split('&').filter(Boolean).map(function (kv) { var i = kv.indexOf('='); return i < 0 ? [kv, ''] : [kv.slice(0, i), kv.slice(i + 1)]; }); }
  function setHash(obj) {
    var ps = hashPairs();
    Object.keys(obj).forEach(function (k) {
      var v = obj[k], i = -1; ps.forEach(function (p, j) { if (p[0] === k) i = j; });
      if (v == null || v === '') { if (i >= 0) ps.splice(i, 1); }
      else { var enc = encodeURIComponent(String(v)).replace(/%2C/gi, ','); if (i >= 0) ps[i][1] = enc; else ps.push([k, enc]); }
    });
    try { history.replaceState(history.state, '', location.pathname + location.search + (ps.length ? '#' + ps.map(function (p) { return p[0] + '=' + p[1]; }).join('&') : '')); } catch (e) {}
  }
  PILOT.hash = function (key, val) {
    if (arguments.length < 2) { var ps = hashPairs(); for (var i = 0; i < ps.length; i++) if (ps[i][0] === key) { try { return decodeURIComponent(ps[i][1]); } catch (e) { return ps[i][1]; } } return null; }
    var o = {}; o[key] = val; setHash(o); return val;
  };
  // ---- pose in the address (B04, reviews R3 item 3 and R7 item 1): #at=lat,lon,height,heading (5 decimals, whole metres
  // above ground, whole degrees), written with replaceState once the camera has been still for 1 s, when the page is hidden
  // and on pagehide; at most once a second. Above 400 km #view=network instead (pilot-zoomout.js reads it).
  // A reload or a shared link then opens where the camera was, hovering, not at the last flight target.
  var POSE_HIGH = 400000, poseT = 0, poseStill = 0, poseLast = null, poseOn = false;
  function poseStr() {
    var c = camLL(); if (!isFinite(c.lat) || !isFinite(c.lon)) return null;
    if (c.agl > POSE_HIGH) return { view: 'network', at: null };
    return { view: null, at: c.lat.toFixed(5) + ',' + c.lon.toFixed(5) + ',' + Math.round(clamp(c.agl, 40, MAXALT)) + ',' + (Math.round(c.hdg) % 360) };
  }
  function writePose(force) {
    if (!poseOn) return false;
    var now = Date.now(); if (!force && now - poseT < 1000) return false;
    var s = poseStr(); if (!s) return false;
    if (s.view === null && PILOT.hash('view') !== 'network') s.view = undefined;   // leave other view keys alone (pilot-zoomout.js reads a #view=network link from PILOT.startURL)
    var o = { at: s.at }; if (s.view !== undefined) o.view = s.view;
    if (PILOT.hash('at') === s.at && (s.view === undefined || PILOT.hash('view') === s.view)) { poseT = now; return false; }
    setHash(o); poseT = now; return true;
  }
  function poseFrame(raw) {   // called from the frame loop: 1 s without movement writes the pose
    if (!poseOn || flight) { poseStill = 0; return; }
    var k = Math.round(cam.x) + ',' + Math.round(cam.y) + ',' + Math.round(cam.z) + ',' + Math.round(cam.yaw / RAD);
    if (k !== poseLast) { poseLast = k; poseStill = 0; return; }
    poseStill += raw; if (poseStill >= 1 && poseStill - raw < 1) writePose(false);
  }
  D.addEventListener('visibilitychange', function () { if (D.hidden) writePose(true); });
  W.addEventListener('pagehide', function () { writePose(true); });
  PILOT.pose = { write: function () { return writePose(true); }, format: function () { var s = poseStr(); return s ? s.at : null; } };

  // ---- layers (W01-S12) and modes (W01-S15)
  PILOT.addLayer = function (l) {
    if (!l || !l.id) throw new Error('PILOT.addLayer needs an id');
    layers = layers.filter(function (x) { return x.id !== l.id; });
    if (l.order == null) l.order = 50; if (l.visible == null) l.visible = true; l._ms = 0; l._cart = cartOf();   // its cartridge (SHELL-1 a)
    layers.push(l); layers.sort(function (a, b) { return a.order - b.order; });
    credits(); return l;
  };
  PILOT.removeLayer = function (id) { var n = layers.length; layers = layers.filter(function (l) { return l.id !== id; }); if (n !== layers.length) credits(); };
  PILOT.layer = function (id) { for (var i = 0; i < layers.length; i++) if (layers[i].id === id) return layers[i]; return null; };
  PILOT.layers = function () { return layers.slice(); };
  PILOT.setLayerVisible = function (id, on) { var l = PILOT.layer(id); if (l) { l.visible = !!on; credits(); } return l; };
  PILOT.registerMode = function (name, m) { if (!name || !m) return; m._cart = cartOf(); modes[name] = m; if (name === mode) credits(); };
  PILOT.setMode = function (name) {
    if (!modes[name]) { warnOnce('mode ' + name, 'unknown mode (no-op)'); return mode; }
    if (name === mode) return mode;
    var old = modes[mode]; if (old && old.exit) try { old.exit(); } catch (e) { warnOnce('mode exit ' + mode, e); }
    mode = name; var m = modes[name]; if (m.enter) try { m.enter(); } catch (e) { warnOnce('mode enter ' + name, e); }
    credits(); PILOT.emit('mode', { name: name }); return mode;
  };
  PILOT.mode = function () { return mode; };

  // ---- draw
  function resize() {
    var dpr = Math.min(W.devicePixelRatio || 1, PILOT.dprCap > 0 ? Math.min(2, PILOT.dprCap) : 2);   // PERF: governor sets PILOT.dprCap
    Wd = cv.clientWidth; Ht = cv.clientHeight;
    cv.width = Math.round(Wd * dpr); cv.height = Math.round(Ht * dpr);
    cx.setTransform(dpr, 0, 0, dpr, 0, 0);
    Fbase = Math.max(Wd, Ht) * 0.62; F = Fbase * fovK;
    layoutSlots(); PILOT.emit('resize', { w: Wd, h: Ht });
  }
  // ---- ground views (TF1; owner 00:53, 7 December 2026: "Not withdraw additional views add them as additional layers and
  // additional views"). The stylised grid, the dark view navigator, is the default and the offline ground, exactly as it
  // was (#020507 under the wire). Two additional choices, each a clean on/off entry for the views and layers panel:
  //   PILOT.imagery(on)        Satellite imagery on (default) or off; off is the dark view navigator even with a network:
  //                            no tile is asked for and the ground is the offline ground, said "Imagery off: ..."
  //   PILOT.groundStyle(name)  'grid' (default) or 'slate': a dark slate that lightens into a haze at the horizon, wherever
  //                            no imagery is drawn, said "map ground, not a photograph"; never replaces the grid by itself
  // The VIEW row (pilot-view.js) sets both for its views Dark navigator and Slate ground and keeps the choice in its one key;
  // these two are runtime switches. 'ground' {imagery, style} is emitted on every change. PILOT.groundTone(): the slate palette (for modules and tests);
  // PILOT.groundFill(): this frame's slate gradient, or null on the grid ground; PILOT.underlay(id, fn): fn(g, view, fill)
  // draws on the slate ground under the imagery (pilot-ground.js: land and sea); never called on the grid ground.
  var GROUND = { haze: '#2a3b45', mid: '#1a2830', floor: '#101a20', hazeTo: 0.18, grid: '#020507' };
  var imgOff = false, groundStyle = 'grid', groundFill = null, groundY = 0, underlays = {}, underlayIds = [];
  function groundChanged() { credits(); PILOT.emit('ground', { imagery: !imgOff, style: groundStyle }); }
  PILOT.imagery = function (on) { if (on !== undefined && !!on === imgOff) { imgOff = !on; groundChanged(); } return !imgOff; };
  PILOT.groundStyle = function (name) { if ((name === 'grid' || name === 'slate') && name !== groundStyle) { groundStyle = name; groundChanged(); } return groundStyle; };
  PILOT.groundTone = function () { return { haze: GROUND.haze, mid: GROUND.mid, floor: GROUND.floor, hazeTo: GROUND.hazeTo, grid: GROUND.grid, hy: groundY, slate: groundFill !== null, style: groundStyle, imagery: !imgOff }; };
  PILOT.groundFill = function () { return groundFill; };
  PILOT.underlay = function (id, fn) { id = String(id); if (typeof fn === 'function') underlays[id] = fn; else delete underlays[id]; underlayIds = Object.keys(underlays).sort(); };
  // the entries for the views and layers panel (TF15), each a clean on/off or a choice with get() and set(v)
  PILOT.groundViews = function () {
    var L = function () { return PILOT.groundLand || null; };
    return [
      { id: 'imagery', kind: 'toggle', group: 'Ground', label: 'Satellite imagery', sub: 'off: the dark view navigator, a stylised grid with no imagery downloads',
        get: function () { return !imgOff; }, set: function (on) { return PILOT.imagery(!!on); } },
      { id: 'ground', kind: 'choice', group: 'Ground', label: 'Ground where there is no imagery', options: [
          { value: 'grid', label: 'Stylised grid (dark view navigator)', default: true }, { value: 'slate', label: 'Slate map ground with a horizon haze' }],
        get: function () { return groundStyle; }, set: function (v) { return PILOT.groundStyle(v); } },
      { id: 'land', kind: 'toggle', group: 'Ground', label: 'Land and sea', sub: 'approximate coastline on the slate ground, from 10 km up',
        get: function () { var l = L(); return l ? l.on() : true; }, set: function (on) { var l = L(); return l ? l.set(!!on) : !!on; } }];
  };
  function drawSky() {
    var hy = Ht / 2 + Math.tan(cam.pitch) * F;   // flat horizon: looking down (pitch < 0) puts it above the centre, as cam3/scr project it
    var sky = cx.createLinearGradient(0, 0, 0, Math.max(1, hy)); sky.addColorStop(0, '#000'); sky.addColorStop(1, '#06202a');
    cx.fillStyle = sky; cx.fillRect(0, 0, Wd, Math.max(0, hy));
    groundY = hy;
    if (groundStyle !== 'slate' || mode !== 'sat' || !isFinite(hy)) { groundFill = null; cx.fillStyle = '#020507'; cx.fillRect(0, Math.max(0, hy), Wd, Ht); return; }   // the default: unchanged
    var g0 = Math.max(0, hy), gr = cx.createLinearGradient(0, g0, 0, Math.max(g0 + 1, Ht));
    gr.addColorStop(0, GROUND.haze); gr.addColorStop(GROUND.hazeTo, GROUND.mid); gr.addColorStop(1, GROUND.floor);
    groundFill = gr; cx.fillStyle = gr; cx.fillRect(0, g0, Wd, Ht);
    for (var i = 0; i < underlayIds.length; i++) {
      var fn = underlays[underlayIds[i]]; if (!fn) continue;
      cx.save(); try { fn(cx, view, gr); } catch (e) { warnOnce('underlay ' + underlayIds[i], e); } cx.restore();
    }
  }
  function gridCovered() { for (var i = 0; i < layers.length; i++) if (layers[i].coversGrid && layers[i].visible !== false) return true; return false; }
  function drawGrid(g, v) {   // offline / loading / high: stylised grid in the simulator's wire look, spacing grows with height
    if (gridCovered()) return;   // a visible coversGrid layer (pilot-horizon.js) draws the wire ground to the horizon instead
    var agl = Math.max(1, v.cam.agl), step = 100 * Math.pow(10, Math.max(0, Math.floor(Math.log(agl / 250) / Math.LN10))), big = step * 10, RR = step * 30;
    var gx = Math.round(cam.x / step) * step, gy = Math.round(cam.y / step) * step;
    cx.lineWidth = 1;
    for (var k = -RR; k <= RR; k += step) {
      cx.strokeStyle = (gx + k) % big === 0 ? 'rgba(0,255,255,.28)' : 'rgba(0,255,255,.09)';
      cx.beginPath(); line3([gx + k, gy - RR, 0], [gx + k, gy + RR, 0]); cx.stroke();
      cx.strokeStyle = (gy + k) % big === 0 ? 'rgba(0,255,255,.28)' : 'rgba(0,255,255,.09)';
      cx.beginPath(); line3([gx - RR, gy + k, 0], [gx + RR, gy + k, 0]); cx.stroke();
    }
  }
  var lastMissing = 1, lit = null;   // lit: extent of the imagery drawn this frame (local metres), for PILOT.litExtent
  // PILOT.litExtent() -> { x0, y0, x1, y1, rects: [[x0, y0, x1, y1], ...] } of this frame's drawn imagery tiles, or null
  PILOT.litExtent = function () { return lit && lit.f === frameNo ? { x0: lit.x0, y0: lit.y0, x1: lit.x1, y1: lit.y1, rects: lit.rects.map(function (r) { return r.slice(); }) } : null; };
  // drawSat (B06, R4 item 2): per tile the (N+1)^2 vertex grid is projected once into reused typed arrays; tiles and quads
  // whose screen box is off the canvas are skipped (their rects still go to PILOT.litExtent); far tiles that are small on
  // screen and not foreshortened use a coarser mesh (N 1 or 2). gstat counts the last frame for PILOT.debug().ground.
  var VX = new Float32Array(64), VY = new Float32Array(64), VZ = new Float32Array(64);
  var gstat = { tiles: 0, drawn: 0, anc: 0, culled: 0, quads: 0, tris: 0, missing: 0, z: 0 };
  function projV(X, Y, Z, o) {
    var dx = X - cam.x, dy = Y - cam.y, dz = Z - cam.z, b = basis;
    var x = dx * b.r[0] + dy * b.r[1], y = dx * b.up[0] + dy * b.up[1] + dz * b.up[2], d = dx * b.fw[0] + dy * b.fw[1] + dz * b.fw[2];
    VZ[o] = d; if (d > 0) { VX[o] = Wd / 2 + x * F / d; VY[o] = Ht / 2 - y * F / d; }
  }
  function drawTriV(im, dpr, i0, i1, i2, u0, v0, u1, v1, u2, v2) {   // drawTri on vertex indices, no arrays
    var den = u0 * (v1 - v2) + u1 * (v2 - v0) + u2 * (v0 - v1); if (!den) return;
    var x0 = VX[i0], y0 = VY[i0], x1 = VX[i1], y1 = VY[i1], x2 = VX[i2], y2 = VY[i2];
    var a = (x0 * (v1 - v2) + x1 * (v2 - v0) + x2 * (v0 - v1)) / den, b = (y0 * (v1 - v2) + y1 * (v2 - v0) + y2 * (v0 - v1)) / den,
        c = (x0 * (u2 - u1) + x1 * (u0 - u2) + x2 * (u1 - u0)) / den, d = (y0 * (u2 - u1) + y1 * (u0 - u2) + y2 * (u1 - u0)) / den,
        e = (x0 * (u1 * v2 - u2 * v1) + x1 * (u2 * v0 - u0 * v2) + x2 * (u0 * v1 - u1 * v0)) / den,
        f = (y0 * (u1 * v2 - u2 * v1) + y1 * (u2 * v0 - u0 * v2) + y2 * (u0 * v1 - u1 * v0)) / den;
    cx.save(); cx.beginPath(); cx.moveTo(x0, y0); cx.lineTo(x1, y1); cx.lineTo(x2, y2); cx.closePath(); cx.clip();   // a clip is undone only by restore
    cx.setTransform(a * dpr, b * dpr, c * dpr, d * dpr, e * dpr, f * dpr); cx.drawImage(im, 0, 0); cx.restore(); gstat.tris++;
  }
  function drawLevel(w, got, fine, L, flat, NM, dpr) {   // one zoom level's tiles (requested already), returns how many were missing
    var list = w.list, z = w.z, st = gstat, missing = 0, near = NEAR * 4, mg = 2;
    for (var n = 0; n < list.length; n++) {
      var x = list[n][0], y = list[n][1], tl = got[n], im, k = 0, G;
      if (tl && tl.ok) { im = tl.im; G = tileGeo(tl); }
      else { missing++; var an = tileAncestor(x, y, z); if (!an) continue; im = an.im; k = ancK; G = geoOf(x, y, z); st.anc++; }   // R4: never bare wire where a coarser tile is cached
      var nx = G.nw[0], ny = G.nw[1], w0 = G.se[0] - nx, h0 = G.se[1] - ny;
      var rx0 = Math.min(nx, G.se[0]), ry0 = Math.min(ny, G.se[1]), rx1 = Math.max(nx, G.se[0]), ry1 = Math.max(ny, G.se[1]);
      L.rects.push([rx0, ry0, rx1, ry1]); L.x0 = Math.min(L.x0, rx0); L.y0 = Math.min(L.y0, ry0); L.x1 = Math.max(L.x1, rx1); L.y1 = Math.max(L.y1, ry1);   // before the cull (WP18 reads it)
      // corners first: cull the whole tile when its screen box is off the canvas, and pick the mesh from its size on screen
      var N = NM, behind = false, bx0 = 1e9, by0 = 1e9, bx1 = -1e9, by1 = -1e9, dmin = 1e12, dmax = 0;
      for (var c = 0; c < 4; c++) {
        var qx = c & 1, qy = c >> 1, X = nx + w0 * qx, Y = ny + h0 * qy;
        projV(X, Y, flat ? 0 : ground(X, Y), c);
        if (VZ[c] < near) { behind = true; break; }
        bx0 = Math.min(bx0, VX[c]); bx1 = Math.max(bx1, VX[c]); by0 = Math.min(by0, VY[c]); by1 = Math.max(by1, VY[c]); dmin = Math.min(dmin, VZ[c]); dmax = Math.max(dmax, VZ[c]);
      }
      if (!behind) {
        var mgy = flat ? mg : mg + (by1 - by0) * 0.25;   // relief inside the tile can rise into view above its corners
        if (bx1 < -mg || bx0 > Wd + mg || by1 < -mg || by0 > Ht + mgy) { if (fine) st.culled++; continue; }
        var span = Math.max(bx1 - bx0, by1 - by0), even = dmax / dmin < 1.3;
        if (even && span < 96) N = 1; else if (even && span < 220) N = Math.min(2, NM);
      }
      var M = N + 1, s = 256 / (1 << k), ox = (x - ((x >> k) << k)) * s, oy = (y - ((y >> k) << k)) * s;
      for (var j = 0; j <= N; j++) for (var i = 0; i <= N; i++) { var X2 = nx + w0 * i / N, Y2 = ny + h0 * j / N; projV(X2, Y2, flat ? 0 : ground(X2, Y2), j * M + i); }
      var drew = false;
      for (j = 0; j < N; j++) for (i = 0; i < N; i++) {
        var o0 = j * M + i, o1 = o0 + 1, o3 = o0 + M, o2 = o3 + 1;
        if (VZ[o0] < near || VZ[o1] < near || VZ[o2] < near || VZ[o3] < near) continue;
        if (Math.max(VX[o0], VX[o1], VX[o2], VX[o3]) < -mg || Math.min(VX[o0], VX[o1], VX[o2], VX[o3]) > Wd + mg ||
            Math.max(VY[o0], VY[o1], VY[o2], VY[o3]) < -mg || Math.min(VY[o0], VY[o1], VY[o2], VY[o3]) > Ht + mg) continue;
        var ua = ox + s * i / N, ub = ox + s * (i + 1) / N, va = oy + s * j / N, vb = oy + s * (j + 1) / N;
        drawTriV(im, dpr, o0, o1, o2, ua, va, ub, va, ub, vb); drawTriV(im, dpr, o0, o2, o3, ua, va, ub, vb, ua, vb);
        st.quads++; drew = true;
      }
      if (fine) { if (drew) st.drawn++; else st.culled++; }
    }
    return missing;
  }
  var levelGot = [[], [], []];
  function drawSat(g, v) {
    lit = null;
    if (NO_NET || imgOff || lastMissing || !satOK) drawGrid(g, v);
    if (NO_NET || imgOff) return;   // imagery switched off (the dark view navigator): exactly the offline ground, no tile asked for
    var agl = Math.max(1, v.cam.agl), L = { f: frameNo, x0: Infinity, y0: Infinity, x1: -Infinity, y1: -Infinity, rects: [] };
    var cl = toLL(cam.x, cam.y), lv = tileLevels(cl[0], cl[1], agl, cam.yaw, cam.pitch), w = lv[0];
    var flat = agl > 3000, NM = flat ? 3 : Wd < 600 ? 4 : 6, dpr = cv.width / Wd, missing = 0;
    var st = gstat; st.tiles = w.list.length; st.drawn = st.anc = st.culled = st.quads = st.tris = 0; st.z = w.z; st.levels = lv.length;
    // request where the pilot is first (fine, then middle, then cover), then paint coarse to fine. In a committed flight the
    // arrival tiles go first (K08) and the passing ring and cover are drawn only from what is cached.
    if (flight) pumpPrefetch();
    for (var q = 0; q < lv.length; q++) {
      var got = levelGot[q], li = lv[q].list, zq = lv[q].z, ask = q === 0 || !flight; got.length = li.length;
      for (var n = 0; n < li.length; n++) { var tl = got[n] = ask ? tileImg(li[n][0], li[n][1], zq) : tiles[zq + '/' + li[n][0] + '/' + li[n][1]] || null; if (tl) tl.used = frameNo; }
    }
    for (q = lv.length - 1; q >= 0; q--) { var m = drawLevel(lv[q], levelGot[q], q === 0, L, flat, NM, dpr); if (q === 0) missing = m; }
    st.missing = missing;
    lastMissing = missing; lit = L.rects.length ? L : null;
    if (!flight) pumpPrefetch();
    if (frameNo % 15 === 0) tileSweep(lv);
    pruneTiles();
  }
  modes.sat = { title: 'Satellite', ground: drawSat };
  modes.grid = { title: 'Grid', credit: CREDIT.off.replace('Imagery offline: ', 'Ground: '), ground: drawGrid };   // stays 'Ground: stylised grid'

  // Respect the GRID voltage toggles (pilot-grid.js keeps them in localStorage 'p-grid-on'; its defaults when unset).
  function gridOn(k) {
    var sv = null; try { sv = JSON.parse(localStorage.getItem('p-grid-on') || 'null'); } catch (e) { sv = null; }
    if (!sv || !(k in sv)) return k === '400' || k === '275' || k === 'subs';
    return !!sv[k];
  }
  // Owner addendum 17: where the grid module holds GridAtlas's complete file for a voltage, that is drawn, not this extract.
  function gridHas(k) { var gl = PILOT.layer('grid'), api = gl && gl._api; return !!(api && (k === 'subs' ? api.subs && api.subs() : api.lines && api.lines(k))); }
  function drawPlaces(g, v, now) {
    var high = v.lod >= 3, onK = { subs: gridOn('subs') };   // from high up the grid module draws the network
    routes.forEach(function (rt) {   // one clean route per voltage colour, at ground level; nothing above it
      if (high) return;
      if (!(rt.kv in onK)) onK[rt.kv] = gridOn(rt.kv) && !gridHas(rt.kv);
      if (!onK[rt.kv]) return;   // off in GRID, or the grid module already draws GridAtlas's complete data for this voltage
      cx.strokeStyle = KV[rt.kv].col; cx.globalAlpha = .85; cx.lineWidth = 2; cx.beginPath();
      for (var i = 1; i < rt.pts.length; i++) line3(rt.pts[i - 1], rt.pts[i]);
      cx.stroke(); cx.globalAlpha = 1;
    });
    if (!onK.subs || gridHas('subs')) return;
    subs.forEach(function (s) {
      var gz = ground(s.p[0], s.p[1]), sz = 30;
      cx.strokeStyle = '#ffae00'; cx.lineWidth = 1.5; cx.beginPath();
      var c = [[-sz, -sz], [sz, -sz], [sz, sz], [-sz, sz]];
      for (var i = 0; i < 4; i++) { var a = c[i], b = c[(i + 1) % 4]; line3([s.p[0] + a[0], s.p[1] + a[1], gz], [s.p[0] + b[0], s.p[1] + b[1], gz]); line3([s.p[0] + a[0], s.p[1] + a[1], gz], [s.p[0] + a[0], s.p[1] + a[1], gz + 8]); }
      cx.stroke();
      var l = cam3(s.p[0], s.p[1], gz + 30);
      if (l[2] > NEAR && l[2] < 4000) { var q = scr(l); PILOT.label(s.name.slice(0, 28), q[0], q[1], { pri: 30, d: l[2], color: '#ffae00', r: 2, group: 'places', key: 'pl:' + s.name }); }
    });
  }
  function pickPlaces(sx, sy, v) {
    var best = null, bd = 24;
    subs.forEach(function (s) { var p = v.projectXYZ(s.p[0], s.p[1], ground(s.p[0], s.p[1]) + 15); if (p) { var d = Math.hypot(p.x - sx, p.y - sy); if (d < bd) { bd = d; best = s; } } });
    return best ? { title: best.name, cap: 'SUBSTATION (OPENSTREETMAP)', lat: best.lat, lon: best.lon,
      html: '<p class="dim">Mapped in OpenStreetMap (ODbL), as published in the GridAtlas atlas-v9 release, within 6 km of a place on the place tour.</p>' } : null;
  }
  function drawBeacon(g, v, now) {   // beacon at the target of the last flyTo (a code place or a module's real asset)
    if (!target) return;
    var tp = toLocal(target.lat, target.lon), bz = ground(tp[0], tp[1]), hgt = Math.max(160, v.cam.agl * 0.25), b0 = cam3(tp[0], tp[1], bz), b1 = cam3(tp[0], tp[1], bz + hgt);
    var sg = seg(b0, b1); if (!sg) return;
    var ph = REDUCED ? 1 : 0.6 + 0.4 * Math.sin(now / 300);
    cx.strokeStyle = 'rgba(0,255,255,' + ph + ')'; cx.lineWidth = 3; cx.beginPath(); cx.moveTo(sg[0][0], sg[0][1]); cx.lineTo(sg[1][0], sg[1][1]); cx.stroke();
    var rr = Math.max(40, v.cam.agl * 0.06);
    cx.beginPath(); for (var k = 0; k <= 32; k++) { var a = k / 32 * Math.PI * 2, r = rr + (REDUCED ? 0 : (now / 20) % 60 * rr / 40); line3([tp[0] + Math.cos(a) * r, tp[1] + Math.sin(a) * r, bz], [tp[0] + Math.cos(a + 0.2) * r, tp[1] + Math.sin(a + 0.2) * r, bz]); }
    cx.lineWidth = 1.5; cx.stroke();
    if (b1[2] > NEAR && target.label) { var q = scr(b1); PILOT.label(target.label, q[0], q[1], { pri: 100, color: '#00ffff', r: 4, weight: 700, max: 40, group: 'beacon', key: 'beacon' }); }
  }
  PILOT.addLayer({ id: 'places', title: 'Grid round the tour places (OpenStreetMap)', order: 40, credit: CREDIT.osm, draw: drawPlaces, pick: pickPlaces });
  PILOT.addLayer({ id: 'beacon', title: 'Target beacon', order: 80, draw: drawBeacon });

  function drawStreaks() {   // FAST MODE speed streaks (W01-S09), never under reduced motion
    if (REDUCED || cam.speed < 300) return;
    var n = Math.min(70, Math.round((cam.speed - 300) / 30)), m = Math.max(Wd, Ht) * 0.5, sp = Math.min(1, cam.speed / 2500);
    cx.save(); cx.strokeStyle = 'rgba(156,219,255,' + (0.15 + 0.25 * sp) + ')'; cx.lineWidth = 1; cx.beginPath();
    for (var i = 0; i < n; i++) { var a = Math.random() * 6.2832, r0 = (0.3 + Math.random() * 0.6) * m, len = r0 * (0.08 + 0.3 * sp), ca = Math.cos(a), sa = Math.sin(a);
      cx.moveTo(Wd / 2 + ca * r0, Ht / 2 + sa * r0); cx.lineTo(Wd / 2 + ca * (r0 + len), Ht / 2 + sa * (r0 + len)); }
    cx.stroke(); cx.restore(); streaks += n;
  }
  // ---- map labels (UI2 LEGIBILITY, KERNING-23): one placer for every layer's text, so names never overprint each
  // other or run under the chrome. Layers queue with PILOT.label(); after the last layer the queue is placed by
  // priority (then distance), each label tries right/left/above/below its marker, boxes keep a gap, nothing lands
  // under a visible control, and a cap by screen class and zoom keeps a phone readable. Drawn with a dark outline halo.
  var lq = [], lstat = { queued: 0, drawn: [], culled: { cap: 0, overlap: 0, chrome: 0, edge: 0 }, cap: 0 }, lprev = {}, lavoid = [], lavoidAt = -1e9, lstyle = null;
  var LABEL_AVOID = '#hud, [data-p-zone], .p-stick, #p-sheet, #card, #credit, .p-hud-sub, .p-ticker-host, #note, #keys, .p-stick-hint, [data-p-label-avoid]';
  function labelStyle() {
    var cs = getComputedStyle(D.documentElement), v = function (k, d) { var x = cs.getPropertyValue(k).trim(); return x || d; };
    return { fs: parseFloat(v('--ga-fs-label', '12px')) || 12, fam: v('--ga-mono', 'ui-monospace, Menlo, monospace'), halo: v('--ga-label-halo', 'rgba(0,0,0,.92)') };
  }
  function labelAvoid(now) {
    if (now - lavoidAt < 250) return lavoid;
    lavoidAt = now; lavoid = [];
    var els = D.querySelectorAll(LABEL_AVOID);
    for (var i = 0; i < els.length; i++) {
      var e = els[i]; if (e.hidden || e.closest('[hidden]')) continue;
      var st = getComputedStyle(e); if (st.display === 'none' || st.visibility === 'hidden' || +st.opacity < 0.05) continue;
      var r = e.getBoundingClientRect(); if (r.width < 2 || r.height < 2) continue;
      lavoid.push([r.left - 4, r.top - 4, r.right + 4, r.bottom + 4]);
    }
    return lavoid;
  }
  function labelCap(v) {
    if (PILOT.budget && PILOT.budget.labelCap) return PILOT.budget.labelCap(v);   // PERF: one phone budget (pilot-budget.js)
    var phone = Math.min(v.w, v.h) < 600, base = phone ? 8 : v.w < 1100 ? 14 : 22, k = [1, 0.75, 0.5, 0.35][Math.min(3, v.lod || 0)];
    return Math.max(phone ? 3 : 4, Math.round(base * k));
  }
  // PILOT.label(text, x, y, {pri, d, color, r, at: 'right'|'above', key, group, weight}) -> queued (true/false)
  PILOT.label = function (t, x, y, o) {
    if (t == null || !isFinite(x) || !isFinite(y)) return false;
    o = o || {}; t = String(t).slice(0, o.max || 32); if (!t) return false;
    lq.push({ t: t, x: x, y: y, pri: +o.pri || 0, d: o.d == null ? 0 : +o.d, color: o.color || '#fff', r: o.r == null ? 6 : +o.r, at: o.at || 'right',
              key: o.key || t, group: o.group || '', weight: o.weight || 600, n: lq.length });
    return true;
  };
  PILOT.labels = function () { return JSON.parse(JSON.stringify(lstat)); };
  function flushLabels(v, now) {
    var q = lq; lq = [];
    var st = { queued: q.length, drawn: [], culled: { cap: 0, overlap: 0, chrome: 0, edge: 0 }, cap: v ? labelCap(v) : 0 };
    lstat = st; if (!q.length || !v) { lprev = {}; return; }
    if (!lstyle) lstyle = labelStyle();
    var fs = lstyle.fs, gap = (Math.min(v.w, v.h) < 600 ? 6 : 4) + 2 * Math.min(3, v.lod || 0), hh = Math.round(fs * 1.25) + 4, av = labelAvoid(now), placed = [], next = {};
    q.forEach(function (l) { if (lprev[l.key]) l.pri += 0.5; });          // hysteresis: last frame's labels hold their place
    q.sort(function (a, b) { return b.pri - a.pri || a.d - b.d || a.n - b.n; });
    cx.save(); cx.textBaseline = 'middle'; cx.lineJoin = 'round'; cx.miterLimit = 2;
    var hit = function (b, list, pad) { for (var i = 0; i < list.length; i++) { var o = list[i]; if (b[0] < o[2] + pad && b[2] + pad > o[0] && b[1] < o[3] + pad && b[3] + pad > o[1]) return true; } return false; };
    for (var i = 0; i < q.length; i++) {
      var l = q[i];
      if (st.drawn.length >= st.cap) { st.culled.cap++; continue; }
      cx.font = l.weight + ' ' + fs + 'px ' + lstyle.fam;
      var w = Math.ceil(cx.measureText(l.t).width) + 4, off = l.r + 4, sides = l.at === 'above' ? ['above', 'right', 'left', 'below'] : ['right', 'left', 'above', 'below'];
      if (lprev[l.key]) sides = [lprev[l.key]].concat(sides.filter(function (s) { return s !== lprev[l.key]; }));
      var why = 'edge', box = null, side = null;
      for (var k = 0; k < sides.length && !box; k++) {
        var s = sides[k], x0 = s === 'right' ? l.x + off : s === 'left' ? l.x - off - w : l.x - w / 2,
            y0 = s === 'above' ? l.y - off - hh : s === 'below' ? l.y + off : l.y - hh / 2, b = [x0, y0, x0 + w, y0 + hh];
        if (b[0] < 2 || b[1] < 2 || b[2] > v.w - 2 || b[3] > v.h - 2) continue;
        if (hit(b, av, 0)) { why = 'chrome'; continue; }
        if (hit(b, placed, gap)) { if (why !== 'chrome') why = 'overlap'; continue; }
        box = b; side = s;
      }
      if (!box) { st.culled[why]++; continue; }
      placed.push(box); next[l.key] = side;
      var tx = box[0] + 2, ty = (box[1] + box[3]) / 2;
      cx.strokeStyle = lstyle.halo; cx.lineWidth = 3.5; cx.shadowColor = 'rgba(0,0,0,.55)'; cx.shadowBlur = 3; cx.strokeText(l.t, tx, ty);
      cx.shadowBlur = 0; cx.fillStyle = l.color; cx.fillText(l.t, tx, ty);
      st.drawn.push({ t: l.t, group: l.group, box: box.map(Math.round), side: side });
    }
    cx.restore(); lprev = next;
  }
  W.addEventListener('resize', function () { lstyle = null; lavoidAt = -1e9; });

  // ZOOMOUT: layers that are fine at any height (wire ground layers say coversGrid: pilot-horizon.js)
  var WIDE_OK = { 'modes-fade': 1, 'goto-mark': 1, 'dark-ground': 1 };
  function drawLayers(now) {
    for (var i = 0; i < layers.length; i++) {
      var l = layers[i]; if (l.visible === false || !l.draw || cartStopped(l._cart)) continue;   // a stopped cartridge's layer is not drawn (SHELL-1 a)
      if (view.lod >= 4 && !l.wide && !l.coversGrid && !(l.maxLod >= view.lod) && !WIDE_OK[l.id]) continue;   // ZOOMOUT level of detail
      var t = performance.now(); cx.save();
      try { if (l._cart) within(l._cart, l.draw, l, [cx, view, now]); else l.draw(cx, view, now); } catch (e) { if (l._cart) cartFail(l._cart, 'layer ' + l.id, e); else warnOnce('layer ' + l.id, e); }
      cx.restore(); l._ms = l._ms * 0.9 + (performance.now() - t) * 0.1;
    }
    flushLabels(view, now);
  }

  // ======== speed law (N1; owner addenda 9, 19 and 20). Pure: test_pilot_law.mjs runs this block exactly as shipped ========
  // The thumb is the velocity (the owner's site world, views.mjs:19-34): speed = top speed at this height x curve(stick).
  // Let go and the target is zero. Built for the survey window of addendum 20 first (about 10 km on a side):
  //   stick alone     a quarter of the height per second (233 m: 58 m/s, 210 km/h, a helicopter's), never over V_MAX
  //                   (the window takes 40 s); near the ground the top speed is V_MIN, FAST or not;
  //   FAST held       twice that, and always under the FAST floor of the core (2.5 s of travel, FLOOR_V and FLOOR_K), so
  //                   no speed the stick can reach lifts the aircraft (the window never takes under 20 s);
  //   above 5 km      K_FAR of the height per second: the ground in view still takes a minute to cross, and the
  //                   whole-country view stays pannable for the cost of one Math.max;
  //   reduced motion  REDUCED_K of the plain law, no boost.
  // The stick's own dead zone and soft square are in pilot-stick.js. frac() adds the fine zone: a fifth of the travel is
  // about 3 percent of the top speed (walking pace at 180 m), half the travel about a fifth, the rim all of it. A thumb
  // pushed sideways turns on the spot (TURN_LOCK). Pulling back is the brake: the core never flies backwards.
  /*LAW:BEGIN*/
  var LAW = (function () {
    var L = { WINDOW_M: 10000, K: 0.25, V_MIN: 10, V_MAX: 250, K_FAR: 0.05, BOOST: 2, FLOOR_V: 160, FLOOR_K: 0.38, H_MIN: 15,
              CURVE: 1.5, TURN_LOCK: 0.25, TAU_UP: 0.4, TAU_DOWN: 0.25, STOP_S: 0.8, REDUCED_K: 0.6 };
    // Optional pilot-selected manual airspeed, in km/h. Auto preserves the original survey law.
    var manual = 1000; // normal full-stick speed; FAST unlocks long-distance 20000 km/h
    L.manualKmh = function () { return manual; };
    L.setManualKmh = function (v) {
      if (v === null) { manual = null; return manual; }
      if (typeof v !== 'number' || !Number.isFinite(v)) return manual;
      manual = Math.max(1000, Math.min(20000, Math.round(v / 5) * 5)); return manual;
    };
    // top speed in m/s at a height above ground in m
    L.cap = function (agl, boost, reduced) {
      if (manual !== null) return manual / 3.6; // explicit pilot speed; visual reduced-motion effects remain reduced
      var h = Math.max(L.H_MIN, +agl || 0), v = Math.max(Math.min(L.K * h, L.V_MAX), L.K_FAR * h);
      if (reduced) return Math.max(L.V_MIN, v) * L.REDUCED_K;
      if (boost) v = Math.min(L.BOOST * v, Math.max(L.FLOOR_V, L.FLOOR_K * h));
      return Math.max(L.V_MIN, v);
    };
    // share of the top speed for a stick position; thr and yaw are -1..1
    L.frac = function (thr, yaw) {
      var t = Math.abs(+thr || 0) - L.TURN_LOCK * Math.abs(+yaw || 0);
      return thr > 0 && t > 0 ? Math.pow(Math.min(1, t), L.CURVE) : 0;
    };
    L.target = function (agl, thr, yaw, boost, reduced) { return L.cap(agl, boost, reduced) * L.frac(thr, yaw); };
    // one frame towards the target. The rate never falls under top / STOP_S, so the speed lands: from any speed the
    // stick can reach, a hover in under a second at every height.
    L.slew = function (v, target, top, dt) {
      var d = target - v, tau = Math.abs(target) > Math.abs(v) ? L.TAU_UP : L.TAU_DOWN;
      var a = Math.max(Math.abs(d) / tau, top / L.STOP_S) * Math.max(0, +dt || 0);
      return Math.abs(d) <= a ? target : v + (d > 0 ? a : -a);
    };
    // the user's speed for this frame: s = { speed, cruise }, i = { thr, yaw, agl, boost, reduced, steer, dt }.
    // Returns true when it set the speed; false leaves a module's cruise (PILOT.setSpeed, a steer, the wheel) to the core.
    // A speed no stick could have reached (a flight cut short by a touch, a cruise taken over) does not outlive its
    // maker: it is cut to the FAST speed for this height at once, then eased like any other.
    L.step = function (s, i) {
      var top = L.cap(i.agl, false, i.reduced), v = Math.min(s.speed, L.cap(i.agl, true, i.reduced));
      if (i.thr) { s.cruise = 0; s.speed = L.slew(v, L.target(i.agl, i.thr, i.yaw, i.boost, i.reduced), top, i.dt); return true; }
      if (!s.cruise && !i.steer) { s.speed = L.slew(v, 0, top, i.dt); return true; }
      return false;
    };
    return L;
  })();
  /*LAW:END*/
  PILOT.law = LAW;
  // SPD selector: manual full-stick airspeed or original automatic survey speed. Changing the
  // selection is not a throttle command; release still returns to hover. Programmed flights keep their own profile.
  var speedRange = $('p-speed-range'), speedSet = $('p-speed-set'), speedAuto = $('p-speed-auto');
  function syncSpeedSelector() {
    var manual = LAW.manualKmh();
    speedAuto.setAttribute('aria-pressed', manual === null ? 'true' : 'false');
    speedSet.setAttribute('aria-pressed', manual === null ? 'false' : 'true');
    $('p-speed-selected').textContent = speedRange.value + ' km/h';
    $('p-speed-mode').textContent = manual === null ? 'AUTO · height-based' : 'MANUAL · ' + manual + ' km/h';
  }
  PILOT.setManualSpeedKmh = function (v) {
    var manual = LAW.setManualKmh(v);
    if (manual !== null) speedRange.value = String(manual);
    setBoost(manual !== null && manual > 1000);
    if (!flight && !steerFn) {
      var cap = LAW.cap(camLL().agl, true, REDUCED);
      cruise = Math.min(cruise, cap); cam.speed = Math.min(cam.speed, cap);
    }
    syncSpeedSelector(); PILOT.emit('airspeed:change', { kmh: manual }); return manual;
  };
  speedRange.addEventListener('input', function () { PILOT.setManualSpeedKmh(Number(speedRange.value)); });
  speedSet.addEventListener('click', function () { PILOT.setManualSpeedKmh(Number(speedRange.value)); });
  speedAuto.addEventListener('click', function () { PILOT.setManualSpeedKmh(null); });
  syncSpeedSelector();
  var flyS = { speed: 0, cruise: 0 }, flyI = { thr: 0, yaw: 0, agl: 0, boost: false, reduced: REDUCED, steer: false, dt: 0 };   // reused every frame: no garbage
  // a hover: no flight, no steer, no cruise, the stick asking for no speed (a thumb turning on the spot may wobble), the
  // rail at rest, no height change under way, speed 0
  function hovering() { return !flight && !steerFn && !cruise && !input.lift && zoomT == null && !settle && Math.abs(cam.speed) < 0.05 && !LAW.frac(input.thr, input.yaw); }
  PILOT.hovering = hovering;
  // Immediate local-survey stop, without moving or changing altitude. Reset input and leave normal speed armed.
  PILOT.hoverHere = function () {
    if (PILOT.stick && PILOT.stick.release) PILOT.stick.release();
    Object.keys(kd).forEach(function (k) { kd[k] = false; });
    stick.x = stick.thr = btnState.thr = btnState.lift = 0; applyKeys();
    PILOT.stop(); zoomT = null; settle = false;
    if (fast) { setFast(0); settle = false; }
    PILOT.setManualSpeedKmh(1000);
    return true;
  };

  // TRAVEL-LOD: enter at 100 km/h actual speed, keep coarse imagery through braking, and restore
  // survey quality only after three continuous seconds hovering. Scripted flyTo retains its arrival prefetch contract.
  var travelQuality = { active: false, still: null };
  function travelQualityStep(s, now, speed, hover, scripted) {
    if (scripted) { s.active = false; s.still = null; return; }
    if (Math.abs(speed) >= 100 / 3.6) { s.active = true; s.still = null; return; }
    if (!s.active) return;
    if (!hover) { s.still = null; return; }
    if (s.still === null) s.still = now;
    else if (now - s.still >= 3000) { s.active = false; s.still = null; }
  }
  PILOT.travelDetailReady = function () { return !travelQuality.active; };
  D.addEventListener('visibilitychange', function () { travelQuality.still = null; });

  // ---- frame loop
  function frame(now) {
    var raw = Math.min(0.1, Math.max(0, (now - last) / 1000)); last = now; frameNo++;
    if (raw > 0) fps = fps * 0.95 + (1 / raw) * 0.05;
    var dt = Math.min(0.05, raw) * timeScale, agl0 = cam.z - ground(cam.x, cam.y);
    demPause = agl0 > 3000 || imgPause;
    if (!demOK && frameNo % 30 === 0) { var dl = toLL(cam.x, cam.y); demAt(dl[0], dl[1]); }   // R5: no terrain yet: keep asking under the camera (retry times and pause apply)
    if (flight) flyStep(raw * timeScale);
    else {
      if (steerFn) steerStep(dt);
      cam.yaw += input.yaw * dt * 0.9;
      cam.pitch = clamp(cam.pitch + input.pitch * dt * 0.7, -1.45, 0.3);
      flyS.speed = cam.speed; flyS.cruise = cruise; flyI.thr = input.thr; flyI.yaw = input.yaw; flyI.agl = agl0; flyI.boost = boost; flyI.steer = !!steerFn; flyI.dt = dt;
      if (LAW.step(flyS, flyI)) { cam.speed = flyS.speed; cruise = flyS.cruise; }   // stick or keys: the speed law; nothing held and nothing commanded: stop and hover
      else {   // a module's cruise (PILOT.setSpeed, a steer, the wheel): capped acceleration, exponential settle, and a small linear term so it lands
        var df = cruise - cam.speed, dv = df * Math.min(1, dt * (fast || cam.speed > 150 ? 1.1 : 1.5)), amax = 600 * dt;
        if (Math.abs(dv) < 80 * dt) dv = clamp(df, -80 * dt, 80 * dt);
        cam.speed += clamp(dv, -amax * 1.5, amax); }
      cam.x += Math.sin(cam.yaw) * cam.speed * dt; cam.y += Math.cos(cam.yaw) * cam.speed * dt;
      // climb rate (FLIGHT-2 / WP28): soft near the ground for fine height work, ZOOMOUT's reach kept above 600 m
      // (continuous at 600 m: 220 m/s both sides; the agl term is not capped so the rail still reaches 1000 km)
      var CLIMB_LOW = 40, CLIMB_LOW_K = 0.3, CLIMB_KNEE = 600, CLIMB_HIGH_K = 0.6, aglc = Math.max(0, agl0);
      cam.z += input.lift * dt * (aglc < CLIMB_KNEE ? CLIMB_LOW + aglc * CLIMB_LOW_K : CLIMB_LOW + CLIMB_KNEE * CLIMB_LOW_K + (aglc - CLIMB_KNEE) * CLIMB_HIGH_K);
      if (input.lift) { settle = false; zoomT = null; }
      if (zoomT != null) {   // ZOOMOUT: ease the height above ground to zoomT on a log scale
        var za = Math.max(15, agl0), zn = Math.exp(Math.log(za) + (Math.log(zoomT) - Math.log(za)) * Math.min(1, dt * 3.2));
        cam.z += zn - za; settle = false; if (Math.abs(Math.log(zoomT / zn)) < 0.004) zoomT = null;
      }
      var g = ground(cam.x, cam.y), agl = cam.z - g;
      if (cam.speed > 160 && !steerFn && LAW.manualKmh() === null) { var floor = cam.speed * 2.5; if (agl < floor) cam.z += (g + floor - cam.z) * Math.min(1, dt * 0.8); settle = false; }   // FAST climbs so the ground stays readable
      else if (settle) { var tz = g + 400; if (cam.z > tz + 5) cam.z += (tz - cam.z) * Math.min(1, dt * 0.5); else settle = false; }
      cam.z = clamp(cam.z, g + 15, g + MAXALT);
      if (agl > 30000 && !(down && down.moved)) {   // ZOOMOUT: high up the camera tips toward the ground (still slightly 3D)
        var pm = 0.3 - 1.55 * clamp(Math.log(agl / 30000) / Math.LN10, 0, 1);
        if (cam.pitch > pm) cam.pitch += (pm - cam.pitch) * Math.min(1, dt * 1.6);
      }
    }
    if (Math.hypot(cam.x, cam.y) > Math.max(20000, agl0 * 0.05)) { var ll = toLL(cam.x, cam.y); setOrigin(ll[0], ll[1]); }   // floating origin follows the camera
    var fk = REDUCED ? 1 : 1 - 0.16 * Math.min(1, Math.sqrt(cam.speed / 2500)); fovK += (fk - fovK) * Math.min(1, raw * 2);
    hiK = 1 - 0.28 * clamp((cam.z - ground(cam.x, cam.y) - 100000) / 600000, 0, 1); F = Fbase * fovK * hiK;   // ZOOMOUT: wider near the top
    var wasTravel = travelQuality.active;
    travelQualityStep(travelQuality, now, cam.speed, hovering(), !!flight);
    if (travelQuality.active && !wasTravel) { // release fine requests, retain decoded tiles and coarse ancestors
      for (var ti = pend.length - 1; ti >= 0; ti--) if (pend[ti].z > 13) tileAbandon(pend[ti]);
    }
    setBasis(); view = makeView();
    PILOT.emit('frame', { dt: dt, now: now });
    cx.clearRect(0, 0, Wd, Ht);
    drawSky();
    var m = modes[mode] || modes.sat; if (cartStopped(m._cart)) m = modes.sat;   // a stopped cartridge's view falls back to the shell's (SHELL-1 a)
    cx.save(); try { if (m._cart) within(m._cart, m.ground, m, [cx, view, now]); else m.ground(cx, view, now); } catch (e) { if (m._cart) cartFail(m._cart, 'mode ' + mode, e); else warnOnce('mode ' + mode, e); cx.restore(); cx.save(); drawGrid(cx, view); } cx.restore();
    drawLayers(now); drawStreaks(); hud(); poseFrame(raw);
    if (frameNo % 30 === 0) layoutSlots();
  }
  function step(now) {
    try { frame(now); } catch (e) { warnOnce('frame', e); }
    if (!D.hidden) requestAnimationFrame(step); else paused = true;
  }
  var paused = false;
  D.addEventListener('visibilitychange', function () { if (!D.hidden && paused) { paused = false; last = performance.now(); requestAnimationFrame(step); } });

  // ---- steer hook (W09 request): a module flies continuously; any user input hands control back
  var steerFn = null;
  function userTook() { cancelFlight('cancelled'); if (steerFn) { steerFn = null; PILOT.emit('steer:cancel', {}); } }
  PILOT.flying = function () { return !!flight || !!steerFn; };   // a flight or a follow owns the camera (B09: no update line then)
  PILOT.steer = function (fn) { steerFn = typeof fn === 'function' ? fn : null; if (steerFn) cancelFlight('cancelled'); return !!steerFn; };
  function steerStep(dt) {
    var r; try { r = steerFn(dt); } catch (e) { warnOnce('steer', e); r = null; }
    if (!r) { steerFn = null; PILOT.emit('steer:cancel', { reason: 'ended' }); return; }
    if (r.hdg != null && isFinite(r.hdg)) { var dy = turn(cam.yaw, +r.hdg * RAD), cap = (0.5 + Math.min(1, cam.speed / 400)) * dt; cam.yaw += clamp(dy, -cap, cap); }
    if (r.speed != null && isFinite(r.speed)) cruise = clamp(+r.speed, 0, FASTV[3]);
    if (r.agl != null && isFinite(r.agl)) { var tz = ground(cam.x, cam.y) + clamp(+r.agl, 15, MAXALT); cam.z += (tz - cam.z) * Math.min(1, dt * 0.8); }
    if (r.pitch != null && isFinite(r.pitch)) cam.pitch += (clamp(+r.pitch, -1.45, 0.3) - cam.pitch) * Math.min(1, dt * 2);
  }

  // ---- controls: keyboard + pointer
  // ---- keymap (DECLUTTER KEYMAP lane): ONE registry and ONE keydown/keyup listener for every module's keys.
  // PILOT.key(keys, label, fn, o) binds 'm' or ['n', ']'] (KeyboardEvent.key names, case-insensitive; 'space' for
  // the space bar). fn(e, key) runs on keydown; with o.hold, fn(true|false, e, key) runs on keydown and keyup.
  // o.when(e) returning false skips the key. o.el: CSS selector(s) that get aria-keyshortcuts. o.caps: help text
  // for the keys (default K/L). o.help === false keeps it off the #keys line. o.owner: module name for messages.
  // fn returning false leaves the browser default. Ctrl/Meta/Alt, typing in a field, focus inside an aria-modal dialog
  // and events a nearer handler already handled (defaultPrevented) are skipped.
  // Binding a key twice throws in tests (navigator.webdriver, or PILOT.key.strict = true); otherwise the first
  // binding wins, a warning is logged and PILOT.keys.conflicts() lists it. #keys is generated from this registry.
  var keymap = [], keyOf = {}, keyHints = [], keyConflicts = [], held = {}, keyT = 0;
  var KEYNAME = { ' ': 'space', spacebar: 'space', esc: 'escape', left: 'arrowleft', right: 'arrowright', up: 'arrowup', down: 'arrowdown' };
  var KEYCAP = { space: 'Space', escape: 'Esc', shift: 'Shift', arrowup: '↑', arrowdown: '↓', arrowleft: '←', arrowright: '→' };
  var KEYARIA = { space: 'Space', escape: 'Escape', shift: 'Shift', arrowup: 'ArrowUp', arrowdown: 'ArrowDown', arrowleft: 'ArrowLeft', arrowright: 'ArrowRight' };
  function keyNorm(k) { k = String(k == null ? '' : k).toLowerCase(); return KEYNAME[k] || k; }
  function keyStrict() { return PILOT.key.strict != null ? !!PILOT.key.strict : !!(W.navigator && W.navigator.webdriver); }
  function keyCaps(b) { return b.caps || b.keys.map(function (k) { return KEYCAP[k] || k.toUpperCase(); }).join('/'); }
  function keyAria(b) { return b.keys.map(function (k) { return KEYARIA[k] || (k.length === 1 ? k.toUpperCase() : k); }).join(' '); }
  function keySync() { if (!keyT) keyT = setTimeout(keyRender, 0); }
  function keyRender() {
    keyT = 0;
    var el = $('keys'), txt = keymap.filter(function (b) { return b.help && b.label; }).map(function (b) { return keyCaps(b) + ' ' + b.label; }).concat(keyHints).join(' · ');
    if (el && el.textContent !== txt) el.textContent = txt;
    var seen = [], vals = [];
    keymap.forEach(function (b) {
      if (!b.el) return;
      var list; try { list = D.querySelectorAll(b.el); } catch (e) { warnOnce('key el ' + b.el, e); return; }
      Array.prototype.forEach.call(list, function (n) { var i = seen.indexOf(n); if (i < 0) { seen.push(n); vals.push(keyAria(b)); } else vals[i] += ' ' + keyAria(b); });
    });
    seen.forEach(function (n, i) { if (n.getAttribute('aria-keyshortcuts') !== vals[i]) n.setAttribute('aria-keyshortcuts', vals[i]); });
  }
  PILOT.key = function (keys, label, fn, o) {
    o = o || {}; keys = (Array.isArray(keys) ? keys : [keys]).map(keyNorm).filter(Boolean);
    if (!keys.length || typeof fn !== 'function') throw new TypeError('PILOT.key(keys, label, fn): keys and fn are required');
    var b = { keys: [], label: String(label || ''), fn: fn, hold: !!o.hold, when: typeof o.when === 'function' ? o.when : null,
              el: o.el || null, caps: o.caps || null, help: o.help !== false, owner: String(o.owner || '') };
    var clash = keys.filter(function (k, i) { return keyOf[k] || keys.indexOf(k) !== i; });
    if (clash.length) {
      var had = keyOf[clash[0]] || b, msg = 'PILOT.key: "' + clash[0] + '" is already bound to "' + had.label + '"' + (had.owner ? ' (' + had.owner + ')' : '') +
        '; cannot also bind it to "' + b.label + '"' + (b.owner ? ' (' + b.owner + ')' : '');
      keyConflicts.push(msg);
      if (keyStrict()) throw new Error(msg);
      warnOnce('key ' + clash[0], msg);
    }
    keys.forEach(function (k, i) { if (!keyOf[k] && keys.indexOf(k) === i) { keyOf[k] = b; b.keys.push(k); } });
    if (b.keys.length) { keymap.push(b); keySync(); }
    return b;
  };
  PILOT.key.strict = null;
  PILOT.keyHint = function (text) { keyHints.push(String(text)); keySync(); };
  PILOT.keys = function () { return keymap.map(function (b) { return { keys: b.keys.slice(), label: b.label, owner: b.owner, hold: b.hold, help: b.help, caps: keyCaps(b), aria: keyAria(b), el: b.el }; }); };
  PILOT.keys.conflicts = function () { return keyConflicts.slice(); };
  PILOT.keys.sync = keySync;
  function typingIn(t) { return !!t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName || '') || !!(t.closest && t.closest('[aria-modal="true"]'))); }   // fields and open modal dialogs keep their keys
  function keyRelease(k, e) { var b = held[k]; if (!b) return; delete held[k]; try { b.fn(false, e, k); } catch (x) { warnOnce('key ' + k, x); } }
  D.addEventListener('keydown', function (e) {
    if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || typingIn(e.target)) return;
    var k = keyNorm(e.key), b = keyOf[k], r; if (!b) return;
    try { if (b.when && !b.when(e)) return; } catch (x) { warnOnce('key ' + k, x); return; }
    if (b.hold) { if (held[k]) { e.preventDefault(); return; } held[k] = b; }
    try { r = b.hold ? b.fn(true, e, k) : b.fn(e, k); } catch (x) { warnOnce('key ' + k, x); }
    if (r !== false) e.preventDefault();
  });
  D.addEventListener('keyup', function (e) { keyRelease(keyNorm(e.key), e); });
  PILOT.on('panel', keySync); PILOT.on('panel:add', keySync);   // command-layer rows are drawn on open: label them again
  W.addEventListener('blur', function () { Object.keys(held).forEach(function (k) { keyRelease(k, null); }); });

  // core keys (registered first, so they lead the #keys line)
  var kd = {};
  function applyKeys() {
    input.yaw = (kd.d || kd.arrowright ? 1 : 0) - (kd.a || kd.arrowleft ? 1 : 0) + stick.x;
    input.pitch = (kd.arrowup ? 1 : 0) - (kd.arrowdown ? 1 : 0);
    input.thr = (kd.w ? 1 : 0) - (kd.s ? 1 : 0) + btnState.thr + stick.thr;
    input.lift = (kd.e || kd.space ? 1 : 0) - (kd.q || kd.shift ? 1 : 0) + btnState.lift;
  }
  function holdKey(on, e, k) { kd[k] = on; if (on && k !== 'shift') userTook(); applyKeys(); }
  PILOT.key(['w', 's'], 'throttle', holdKey, { hold: true, owner: 'core' });
  PILOT.key(['a', 'd', 'arrowleft', 'arrowright'], 'turn', holdKey, { hold: true, caps: 'A/D or ←/→', owner: 'core' });
  PILOT.key(['arrowup', 'arrowdown'], 'pitch', holdKey, { hold: true, owner: 'core' });
  PILOT.key(['e', 'space'], 'climb', holdKey, { hold: true, owner: 'core' });
  PILOT.key(['q', 'shift'], 'descend', holdKey, { hold: true, owner: 'core' });
  PILOT.keyHint('drag to look'); PILOT.keyHint('wheel speed');
  PILOT.key(['n', ']'], 'next place', function () { D.body.classList.remove('p-card-off'); flyToPlace(idx + 1); }, { caps: 'N or ]', el: '#b-next', owner: 'core' });
  PILOT.key(['p', '['], 'previous place', function () { D.body.classList.remove('p-card-off'); flyToPlace(idx - 1); }, { caps: 'P or [', el: '#b-prev', owner: 'core' });
  PILOT.key('f', 'fast (select in manual; hold in AUTO)', function (on) { if (LAW.manualKmh() === null) setBoost(on); else if (on) PILOT.setManualSpeedKmh(boost ? 1000 : 20000); }, { hold: true, el: '#p-fast', owner: 'core' });
  PILOT.key('h', 'card', function () { PILOT.tour.card(); }, { el: '#b-card', owner: 'core' });
  PILOT.key('i', 'flight details', function () { flipHudX(); }, { el: '#b-hudx', owner: 'core' });
  // Esc is one binding; steps that belong to a module (the command sheet going back to its home view, say) join it
  // through PILOT.back(fn): the newest handler runs first, and returning true means "handled, stop here".
  var backQ = [];
  PILOT.back = function (fn) { if (typeof fn === 'function') backQ.push(fn); return function () { var i = backQ.indexOf(fn); if (i >= 0) backQ.splice(i, 1); }; };
  function goBack(e) {
    for (var i = backQ.length - 1; i >= 0; i--) { try { if (backQ[i](e) === true) return; } catch (x) { warnOnce('back', x); } }
    if (D.body.classList.contains('p-hudx') && W.innerWidth < 900) { setHudX(false); return; }
    if (openName) { closePanel(); return; }
    if (cardMode === 'ext') { showCard(null); return; }
    D.body.classList.add('p-card-off');   // UI v2: Esc only closes; it never leaves the page (the ‹ link does)
  }
  PILOT.key('escape', 'back', goBack, { owner: 'core' });
  PILOT.goBack = function () { goBack(null); };   // B03 pilot-back.js: the phone's Back runs the same one-step chain as Esc
  PILOT.cardMode = function () { return cardMode; };   // 'ext' while a module's card (substation, Go to) is up
  PILOT.keyHint('tap or click the ground to inspect');

  // tap (W01-S14): a short press without movement picks a layer item, else reports the ground point
  function groundHit(sx, sy) {
    if (!basis) return null;
    var b = basis, a = (sx - Wd / 2) / F, c = (Ht / 2 - sy) / F;
    var d = [b.r[0] * a + b.up[0] * c + b.fw[0], b.r[1] * a + b.up[1] * c + b.fw[1], b.up[2] * c + b.fw[2]];
    if (d[2] >= -1e-4) return null;
    var gz = ground(cam.x, cam.y), t = (gz - cam.z) / d[2]; if (t <= 0 || t > 4000000) return null;
    gz = ground(cam.x + d[0] * t, cam.y + d[1] * t); t = Math.max(0, (gz - cam.z) / d[2]);
    return toLL(cam.x + d[0] * t, cam.y + d[1] * t);
  }
  function tapAt(sx, sy) {
    if (!view) return;
    for (var i = layers.length - 1; i >= 0; i--) {
      var l = layers[i], r = null; if (l.visible === false || !l.pick) continue;
      if (view.lod >= 4 && !l.wide && !(l.maxLod >= view.lod)) continue;   // ZOOMOUT: no picks from layers not drawn
      try { r = l.pick(sx, sy, view); } catch (e) { warnOnce('layer ' + l.id + ' pick', e); }
      if (r) { showCard({ title: r.title, html: r.html, lat: r.lat, lon: r.lon, cap: r.cap || String(l.title || l.id).toUpperCase(), id: r.id }); PILOT.emit('pick', { layer: l.id, item: r }); return; }
    }
    var hit = groundHit(sx, sy); if (hit) PILOT.emit('tap', { lat: hit[0], lon: hit[1], sx: sx, sy: sy });
  }
  PILOT._tap = tapAt;
  var down = null;
  // B03 (R2 item 3): a tap that closes the sheet or the phone flight details only closes; it never also picks or raises
  // Fly here. Read at pointerdown, so the answer does not depend on which pointerup listener runs first. The quick second
  // tap of a double-tap dismiss is swallowed too (450 ms = pilot-goto's double-tap window), so it cannot start a flight.
  var dismissT = -1e9;
  function dismissing() { return !!openName || (W.innerWidth < 900 && D.body.classList.contains('p-hudx')); }
  cv.addEventListener('pointerdown', function (e) { down = { x: e.clientX, y: e.clientY, lx: e.clientX, ly: e.clientY, t: performance.now(), id: e.pointerId, moved: false, dismiss: dismissing() || performance.now() - dismissT < 450 }; try { cv.setPointerCapture(e.pointerId); } catch (x) {} });
  cv.addEventListener('pointermove', function (e) {
    if (!down || e.pointerId !== down.id) return;
    if (!down.moved && Math.hypot(e.clientX - down.x, e.clientY - down.y) > 8) { down.moved = true; userTook(); }
    if (down.moved) { cam.yaw += (e.clientX - down.lx) * 0.004; cam.pitch = clamp(cam.pitch - (e.clientY - down.ly) * 0.003, -1.45, 0.3); }
    down.lx = e.clientX; down.ly = e.clientY;
  });
  cv.addEventListener('pointerup', function (e) {
    if (down && e.pointerId === down.id && !down.moved && performance.now() - down.t < 600) {
      if (down.dismiss) dismissT = performance.now(); else { var r = cv.getBoundingClientRect(); tapAt(e.clientX - r.left, e.clientY - r.top); }
    }
    down = null;
  });
  cv.addEventListener('pointercancel', function () { down = null; });
  cv.addEventListener('wheel', function (e) {
    if (e.ctrlKey || e.metaKey) { zoomBy(Math.exp(clamp(e.deltaY, -120, 120) * 0.012)); e.preventDefault(); return; }   // ZOOMOUT: pinch / Ctrl+wheel = height
    var vm = fast && LAW.manualKmh() === null ? FASTV[fast] : LAW.cap(cam.z - ground(cam.x, cam.y), false, REDUCED);   // the same top speed as the stick
    cam.speed = cruise = clamp(cam.speed - e.deltaY * 0.05 * Math.max(1, vm / 140), 0, vm); userTook(); e.preventDefault(); }, { passive: false });
  // ---- ZOOMOUT (APOGEE-71): height zoom. zoomBy(f) multiplies the target height above ground (f > 1 climbs);
  // pushing past ~400 km asks for the whole network (PILOT.overview, from pilot-zoomout.js) once per gesture.
  var zoomOver = 0;
  function zoomBy(f) {
    if (!(f > 0) || !isFinite(f)) return null;
    if (f >= 1 && flight && flight.info && flight.info.source === 'overview') return null;   // already on the way up
    if (flight) cancelFlight('cancelled'); if (steerFn) { steerFn = null; PILOT.emit('steer:cancel', {}); }
    var a = zoomT != null ? zoomT : Math.max(15, cam.z - ground(cam.x, cam.y));
    zoomT = clamp(a * f, 40, MAXALT); cruise = Math.min(cruise, Math.max(FASTV[fast], zoomT * 0.5));
    if (REDUCED) { cam.z = ground(cam.x, cam.y) + zoomT; zoomT = null; }
    var t = zoomT != null ? zoomT : cam.z - ground(cam.x, cam.y);
    if (f > 1 && t > 400000 && typeof PILOT.overview === 'function' && performance.now() - zoomOver > 1500) { zoomOver = performance.now(); PILOT.overview(); }
    PILOT.emit('zoom', { target: t });
    return t;
  }
  PILOT.zoomBy = zoomBy;
  PILOT.maxAlt = MAXALT;
  // two-finger pinch on the view: fingers together = climb, apart = descend; a one-finger drag still looks round
  var pinch = { ids: {}, d: 0 };
  function pinchDist() { var k = Object.keys(pinch.ids); if (k.length < 2) return 0; var a = pinch.ids[k[0]], b = pinch.ids[k[1]]; return Math.hypot(a[0] - b[0], a[1] - b[1]); }
  cv.addEventListener('pointerdown', function (e) { if (e.pointerType === 'mouse') return; pinch.ids[e.pointerId] = [e.clientX, e.clientY]; if (Object.keys(pinch.ids).length === 2) { pinch.d = pinchDist(); down = null; } });
  cv.addEventListener('pointermove', function (e) {
    if (!pinch.ids[e.pointerId]) return; pinch.ids[e.pointerId] = [e.clientX, e.clientY];
    if (Object.keys(pinch.ids).length < 2 || !pinch.d) return;
    var d = pinchDist(); if (d > 4 && Math.abs(d - pinch.d) > 2) { zoomBy(Math.pow(pinch.d / d, 1.6)); pinch.d = d; }
  });
  ['pointerup', 'pointercancel'].forEach(function (n) { cv.addEventListener(n, function (e) { delete pinch.ids[e.pointerId]; if (Object.keys(pinch.ids).length < 2) pinch.d = 0; }); });
  cv.style.touchAction = 'none';

  // ---- touch flight: theme/pilot-stick.js owns #joy (SPEC.md section 13) and feeds these channels through PILOT.stickInput
  var stick = { x: 0, thr: 0 }, btnState = { thr: 0, lift: 0 };
  PILOT.stickInput = function (o) {   // {yaw, thr, lift} in -1..1, analogue like the keys; take: true = the user took control
    o = o || {}; var v = function (x) { return clamp(+x || 0, -1, 1); };
    if ('yaw' in o) stick.x = v(o.yaw); if ('thr' in o) stick.thr = v(o.thr); if ('lift' in o) btnState.lift = v(o.lift);
    if (o.take || stick.x || stick.thr || btnState.lift) userTook();
    applyKeys();
  };
  if ($('b-next')) $('b-next').addEventListener('click', function () { flyToPlace(idx + 1); });   // place buttons live in the command sheet / card bar
  if ($('b-prev')) $('b-prev').addEventListener('click', function () { flyToPlace(idx - 1); });
  if ($('b-card')) $('b-card').addEventListener('click', function () { $('card').classList.toggle('min'); });
  if (W.innerWidth < 600) $('card').classList.add('min');   // phones: the card starts collapsed so the view is clear (UI review)
  // Drone View UI v2 (UI2-LEAD): the place card is hidden until the visitor starts the "Place tour", arrives on a
  // #place= / ?file= / #sec= link, or a module opens a card. It closes with its own ✕.
  if (!/[#&?](place|sec|file)=/.test(location.hash + location.search)) D.body.classList.add('p-card-off');
  (function () {
    var x = D.createElement('button'); x.type = 'button'; x.id = 'c-close'; x.className = 'pbtn'; x.textContent = '✕';
    x.setAttribute('aria-label', 'Close card'); $('card').insertBefore(x, $('card').firstChild);
    x.addEventListener('click', function () { D.body.classList.add('p-card-off'); });
  })();
  function cardOn() { D.body.classList.remove('p-card-off'); }
  PILOT.tour = {   // UI v2: start, next, prev, card (PILOT.places() stays the list)
    start: function () { cardOn(); $('card').classList.remove('min'); flyToPlace(idx); },
    next: function () { cardOn(); flyToPlace(idx + 1); }, prev: function () { cardOn(); flyToPlace(idx - 1); },
    card: function () { if (D.body.classList.contains('p-card-off')) { cardOn(); $('card').classList.remove('min'); } else $('card').classList.toggle('min'); },
    count: function () { return DATA && DATA.places ? DATA.places.length : 0; }
  };

  function backURL() { return D.referrer && /\/s\/\d+\.html/.test(D.referrer) ? D.referrer : '../index.html'; }
  $('b-back').addEventListener('click', function (e) { if (history.length > 1 && D.referrer) { e.preventDefault(); history.back(); } });

  // ---- debug / tests (W01-S20)
  PILOT.debug = function () {
    return { fps: Math.round(fps), layers: layers.map(function (l) { return { id: l.id, ms: Math.round((l._ms || 0) * 1000) / 1000, visible: l.visible !== false }; }),
             origin: [lat0, lon0], fast: fast, mode: mode, streaks: streaks, tiles: nTiles, imgPause: imgPause, demPause: demPause,
             flight: flight ? { arc: flight.arc, u: Math.min(1, flight.el / flight.s), s: flight.s } : null, ready: isReady,
             lod: view ? view.lod : null, zoomT: zoomT, hiK: hiK, ground: groundDebug() };
  };
  // B06: the satellite ground's last frame and cache, for tests and the budget (counts, never timings)
  function groundDebug() {
    var ok = 0, loading = 0, failed = 0;
    Object.keys(tiles).forEach(function (k) { var t = tiles[k]; if (t.ok) ok++; else if (t.loading) loading++; else if (t.err) failed++; });
    return { tiles: gstat.tiles, drawn: gstat.drawn, ancestor: gstat.anc, culled: gstat.culled, quads: gstat.quads, drawImage: gstat.tris, missing: gstat.missing, z: gstat.z, levels: gstat.levels || 1,
             cache: { n: nTiles, ok: ok, loading: loading, failed: failed, cap: Wd < 600 ? 140 : 360 }, inflight: inflight,
             sat: { ok: satOK, fails: satFails, paused: !satOK && satFails >= 8 }, dem: { ok: demOK, fails: demFails, paused: !demOK && demFails >= 3 },
             travel: { active: travelQuality.active, hoverSince: travelQuality.still, thresholdKmh: 100, settleMs: 3000 }, arrival: prefetchStats() };
  }
  PILOT.tiles = {   // read-only helpers (tests, budget): the window a pose draws, the state of one tile, heal now
    window: function (lat, lon, agl, yaw, pitch) { var w = tileWindow(+lat, +lon, +agl, +yaw || 0, pitch == null ? cam.pitch : +pitch); return { z: w.z, R: w.R, list: w.list.map(function (q) { return [q[0], q[1]]; }) }; },
    state: function (z, x, y) { var t = tiles[z + '/' + x + '/' + y]; return !t ? 'none' : t.ok ? 'ok' : t.loading ? 'loading' : t.err ? 'failed' : 'none'; },
    zoom: function (agl) { return zFine(+agl); },   // the fine imagery zoom at a height above ground
    arrival: function () { return pre ? pre.list.map(function (q) { return q[2] + '/' + q[0] + '/' + q[1]; }) : []; },   // this flight's prefetch, coarse first
    heal: function () { healTiles(); }
  };

  // ---- start: #at=lat,lon[,alt] or the place for ?file=ID, #sec=N&block=B, #place=I
  function params() { var o = {}; (location.search.slice(1) + '&' + location.hash.slice(1)).split('&').forEach(function (kv) { var p = kv.split('='); if (p[0]) { try { o[p[0]] = decodeURIComponent(p[1] || ''); } catch (e) { o[p[0]] = p[1] || ''; } } }); return o; }
  // #at=lat,lon[,height[,heading]]: height (metres above ground) clamped to 40 m .. maxAlt; a missing or non-finite height or
  // heading falls back to the default (never 0). With a heading it is a pose: the camera is put back there, hovering.
  function atParam(o) {
    if (o.at == null) return null; var a = String(o.at).split(','), la = Number(a[0]), lo = Number(a[1]);
    if (a.length < 2 || !isFinite(la) || !isFinite(lo) || a[0] === '' || a[1] === '' || Math.abs(la) > 85 || Math.abs(lo) > 180) return null;
    var r = [la, lo], h = a.length > 2 && a[2] !== '' ? Number(a[2]) : NaN, d = a.length > 3 && a[3] !== '' ? Number(a[3]) : NaN;
    if (isFinite(h)) { r[2] = clamp(h, 40, MAXALT); if (isFinite(d)) r[3] = ((d % 360) + 360) % 360; }
    return r;
  }
  // GridAtlas hand-off (PILOTFUSE reader, R7 item 1): ?latitude=&longitude= with zoom/alt/node/layers/source_app or mode=highway is
  // a view centre, not a SatNav destination (pilot-nav.js skips it). A bare ?latitude=&longitude= stays a SatNav link.
  function handoffParam(o) {
    if (o.latitude == null || o.longitude == null || o.latitude === '' || o.longitude === '') return null;
    if (!['zoom', 'alt', 'node', 'layers', 'source_app'].some(function (k) { return o[k] != null; }) && o.mode !== 'highway') return null;
    var la = +o.latitude, lo = +o.longitude;
    return isFinite(la) && isFinite(lo) && Math.abs(la) <= 85 && Math.abs(lo) <= 180 ? [la, lo] : null;
  }
  function startAt(o) {   // #at wins (where the camera went since), unless it is still the hand-off place
    var at = atParam(o), ho = handoffParam(o);
    if (ho && (!at || (at[0].toFixed(5) === ho[0].toFixed(5) && at[1].toFixed(5) === ho[1].toFixed(5) && at.length < 4))) return { at: ho, handoff: true };
    return at ? { at: at } : null;
  }
  function pick() {
    var o = params(), pl = DATA.places, match = function (fn) { for (var i = 0; i < pl.length; i++) if (pl[i].files.some(fn)) return i; return -1; };
    var st = startAt(o); if (st) return st;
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
  function begin(s) {
    if (s.handoff && !PILOT.fuse && D.readyState === 'loading') { D.addEventListener('DOMContentLoaded', function () { begin(s); }, { once: true }); return; }
    if (s.note) PILOT.note(s.note, 7000);
    poseOn = true;
    if (s.at && s.at.length >= 4) {   // a pose: back where the camera was, hovering (no swoop, no beacon)
      setOrigin(s.at[0], s.at[1]);
      flyTo(s.at[0], s.at[1], { alt: s.at[2], hdg: s.at[3], dist: 0, pitch: s.at[2] > 30000 ? -1.2 : cam.pitch, instant: true, beacon: false, source: 'url' });
    } else if (s.at) {
      var fo = { alt: s.at[2], source: 'url', _swoop: true };
      if (s.handoff && PILOT.fuse && PILOT.fuse.flyOpts) { try { fo = PILOT.fuse.flyOpts(fo); } catch (e) { warnOnce('fuse', e); } }
      setOrigin(s.at[0], s.at[1]); flyTo(s.at[0], s.at[1], fo);
    }
    else flyToPlace(s.i, false, true);
    D.body.classList.add('ready');
    W.__pilot = { cam: cam, flyTo: function (i, instant) { return flyToPlace(i, instant); }, idx: function () { return idx; }, place: function () { return P; }, sat: function () { return satOK; }, towers: function () { return towers.length; } };
    last = performance.now(); requestAnimationFrame(step);
    fireReady();
  }
  $('b-hudx').addEventListener('click', flipHudX);
  // UI v2: on phones a short tap on the map folds the flight details away again (GridAtlas close rule)
  (function () { var cv = $('pv'), t0 = 0, x0 = 0, y0 = 0;
    cv.addEventListener('pointerdown', function (e) { t0 = Date.now(); x0 = e.clientX; y0 = e.clientY; });
    cv.addEventListener('pointerup', function (e) {
      if (W.innerWidth < 900 && D.body.classList.contains('p-hudx') && Date.now() - t0 < 350 && Math.abs(e.clientX - x0) < 8 && Math.abs(e.clientY - y0) < 8) setHudX(false);
    });
  })();
  setHudX(false);   // UI v2 (QA V1/V2): every screen starts with the slim strip only; tap it, or I, for the details
  resize(); W.addEventListener('resize', resize);
  if (W.visualViewport) W.visualViewport.addEventListener('resize', resize);   // iOS toolbars and standalone launch change 100dvh without a window resize
  credits();
  // B09 (review R5 item 3): the app always starts. places.json is only the place tour: grid data, GO, SUBS and find do not need
  // it. It is fetched with an 8 s deadline. If that fails the flight begins at once, at the address pose or at the place a
  // normal start picks first (London), and it is asked once more 1.5 s later; if that fails too, a note that stays offers
  // Retry, which fills the tour without restarting the flight.
  var PLACES_START = [51.5072, -0.1276];
  function placesOnce() {
    return fetchAny('places.json', { timeout: 8000, cache: false }, 'json').then(function (d) { if (!d || !d.places || !d.places.length) throw new Error('no places'); return d; });
  }
  function nearestPlace() {
    var c = camLL(), best = 0, bd = Infinity;
    DATA.places.forEach(function (p, i) { var dy = p.lat - c.lat, dx = (p.lon - c.lon) * Math.cos(c.lat * RAD), d = dx * dx + dy * dy; if (d < bd) { bd = d; best = i; } });
    return best;
  }
  function placesLate(d) {   // the tour arrived after the flight began: the tour continues from the nearest place
    DATA = d; idx = nearestPlace(); P = DATA.places[idx];
    PILOT.noteClear(); PILOT.emit('places', { count: DATA.places.length });
  }
  function placesFailed(e) {
    warnOnce('places', e);
    PILOT.note('The tour places could not be loaded. The grid still works.', 0, { label: 'Retry', run: function () {
      PILOT.note('Loading the tour places\u2026', 8000);
      placesOnce().then(placesLate, placesFailed);
    } });
  }
  placesOnce().then(function (d) {
    DATA = d; begin(pick());
  }, function (e) {
    var o = params(), at = atParam(o);
    var st = typeof startAt === 'function' ? startAt(o) : at ? { at: at } : null;   // B04's startAt (pose, GridAtlas hand-off) when present
    if (!isReady) begin(st || { at: PLACES_START });
    warnOnce('places (first try)', e);
    new Promise(function (r) { setTimeout(r, 1500); }).then(placesOnce).then(placesLate, placesFailed);
  });
})();
