/* gridnav-core.js v1.0.0: shared, pure core of the window.gridatlas.navigate contract (CONTRACT.md v1).
   Vendored VERBATIM by GridAtlas (2D) and Drone View / Pilot (3D). Do not edit one copy: change this file,
   bump GRIDNAV.version, re-run test_gridnav_core.mjs, and copy it to both apps. The test checks the sha256
   recorded in each app's copy matches (see CONTRACT.md "Vendoring").
   No DOM, no network, no map library: targets are parsed here; ids, names and postcodes are looked up by the
   app through the resolver hooks passed to resolve(). ES5, UMD (window.GRIDNAV, or module.exports in node).
   Geodesy: spherical Earth R = 6378.137 km, matching Ventusltd/grid-distance-maths. Never 6371.0088.
   OS National Grid maths (invert3, apply, toCart, fromCart, meridional, tmForward, tmInverse, bngToWgs84,
   wgs84ToBng, parseGridRef, gridRef) copied from cosmic tools/explore/theme/pilot-goto.js, itself an ES5 rewrite
   of bng.mjs:45-212 (Ventusltd/globalgrid2050@9a12d0e solar-design-studio/202609271853-site-world/world/bng.mjs),
   Apache-2.0 by grant of Ventus Ltd effective 2026-12-05. Method: OS "A guide to coordinate systems in Great
   Britain" v3.6, Annexes B and C. Helmert is about 3.5 m from OSTN15; say so wherever a grid ref is shown.
   Licence: Apache-2.0. */
(function (root, factory) {
  'use strict';
  var core = factory();
  if (typeof module === 'object' && module.exports) module.exports = core;
  else root.GRIDNAV = core;
}(typeof self !== 'undefined' ? self : this, function () {
  'use strict';
  var VERSION = '1.0.0';
  var R_KM = 6378.137;                       // grid-distance-maths. Never mix in 6371.0088.
  var RAD = Math.PI / 180;

  // ------------------------------------------------------------------ errors ("unknown, never zero")
  var CODES = ['BAD_TARGET', 'UNKNOWN_TARGET', 'AMBIGUOUS', 'OUT_OF_RANGE', 'UNAVAILABLE', 'ABORTED', 'NOT_READY'];
  function NavigateError(code, message, extra) {
    var e = new Error(message || code);
    e.name = 'NavigateError';
    e.code = CODES.indexOf(code) >= 0 ? code : 'BAD_TARGET';
    if (extra) for (var k in extra) if (Object.prototype.hasOwnProperty.call(extra, k)) e[k] = extra[k];
    return e;
  }

  // ------------------------------------------------------------------ geodesy (sphere, R = 6378.137 km)
  function finite(v) { return typeof v === 'number' && isFinite(v); }
  function validLatLon(lat, lon) { return finite(lat) && finite(lon) && Math.abs(lat) <= 90 && Math.abs(lon) <= 180; }
  function haversineKm(a, b) {
    var p1 = a.lat * RAD, p2 = b.lat * RAD, dp = p2 - p1, dl = (b.lon - a.lon) * RAD;
    var h = Math.sin(dp / 2) * Math.sin(dp / 2) + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) * Math.sin(dl / 2);
    return 2 * R_KM * Math.asin(Math.min(1, Math.sqrt(h)));
  }
  function bearingDeg(a, b) {
    var p1 = a.lat * RAD, p2 = b.lat * RAD, dl = (b.lon - a.lon) * RAD;
    var y = Math.sin(dl) * Math.cos(p2), x = Math.cos(p1) * Math.sin(p2) - Math.sin(p1) * Math.cos(p2) * Math.cos(dl);
    return (Math.atan2(y, x) / RAD + 360) % 360;
  }
  // Great-circle point at fraction f in [0,1] from a to b.
  function interpolate(a, b, f) {
    var p1 = a.lat * RAD, l1 = a.lon * RAD, p2 = b.lat * RAD, l2 = b.lon * RAD;
    var d = haversineKm(a, b) / R_KM;
    if (d < 1e-12) return { lat: a.lat, lon: a.lon };
    var A = Math.sin((1 - f) * d) / Math.sin(d), B = Math.sin(f * d) / Math.sin(d);
    var x = A * Math.cos(p1) * Math.cos(l1) + B * Math.cos(p2) * Math.cos(l2);
    var y = A * Math.cos(p1) * Math.sin(l1) + B * Math.cos(p2) * Math.sin(l2);
    var z = A * Math.sin(p1) + B * Math.sin(p2);
    return { lat: Math.atan2(z, Math.sqrt(x * x + y * y)) / RAD, lon: Math.atan2(y, x) / RAD };
  }
  function destination(a, bearing, km) {
    var d = km / R_KM, t = bearing * RAD, p1 = a.lat * RAD, l1 = a.lon * RAD;
    var p2 = Math.asin(Math.sin(p1) * Math.cos(d) + Math.cos(p1) * Math.sin(d) * Math.cos(t));
    var l2 = l1 + Math.atan2(Math.sin(t) * Math.sin(d) * Math.cos(p1), Math.cos(d) - Math.sin(p1) * Math.sin(p2));
    return { lat: p2 / RAD, lon: ((l2 / RAD + 540) % 360) - 180 };
  }

  // ------------------------------------------------------------------ flight profile (both apps use these numbers)
  var SPEEDS = { hyper: 1200, fast: 2500, normal: 5000 };     // base duration ms
  var ALT_MIN_M = 300, ALT_MAX_M = 1000000;                  // highway ceiling ~1000 km (whole GB network)
  function flightDurationMs(distKm, speed, reducedMotion) {
    if (reducedMotion) return 0;
    var base = SPEEDS[speed] || SPEEDS.fast;
    if (!(distKm > 0)) return Math.round(base / 3);
    return Math.round(Math.min(base * 3, base * (1 + Math.log(1 + distKm) / Math.LN10 / 2)));
  }
  // Peak arc altitude (metres) scales with distance, 0.35 x ground distance, clamped to [300 m, 1000 km].
  function arcPeakAltitudeM(distKm, startAltM, endAltM) {
    var peak = Math.min(ALT_MAX_M, Math.max(ALT_MIN_M, distKm * 1000 * 0.35));
    return Math.max(peak, startAltM || 0, endAltM || 0);
  }
  // Altitude along the arc at fraction f: smooth sine hump between start, peak and end altitudes.
  function arcAltitudeM(f, startAltM, peakAltM, endAltM) {
    var base = startAltM + (endAltM - startAltM) * f, top = startAltM + (endAltM - startAltM) * 0.5;
    return base + Math.max(0, peakAltM - top) * Math.sin(Math.PI * f);
  }
  function easeInOut(t) { return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; }

  // GridAtlas zoom <-> Drone View camera altitude: the same ground height on screen.
  // 512 px tiles (MapLibre), vertical field of view 60 deg, reference viewport height 844 px (390x844 phone).
  var Z_MIN = 3, Z_MAX = 18, FOV = 60, VIEW_H = 844;
  function metresPerPixel(zoom, lat) { return 2 * Math.PI * R_KM * 1000 * Math.cos(lat * RAD) / (512 * Math.pow(2, zoom)); }
  function zoomToAltitudeM(zoom, lat) { return metresPerPixel(zoom, lat) * (VIEW_H / 2) / Math.tan(FOV / 2 * RAD); }
  function altitudeToZoom(altM, lat) {
    var mpp = altM * Math.tan(FOV / 2 * RAD) / (VIEW_H / 2);
    return Math.log(2 * Math.PI * R_KM * 1000 * Math.cos(lat * RAD) / (512 * mpp)) / Math.LN2;
  }

  // ------------------------------------------------------------------ OS National Grid (pure maths, from pilot-goto.js)
  var AIRY_A = 6377563.396, AIRY_B = 6356256.909, WGS_A = 6378137.0, WGS_B = 6356752.3141, F0 = 0.9996012717;
  var SEC = RAD / 3600, LAT0 = 49 * RAD, LON0 = -2 * RAD, E0 = 400000, N0 = -100000;
  var AIRY_E2 = 1 - (AIRY_B * AIRY_B) / (AIRY_A * AIRY_A), WGS_E2 = 1 - (WGS_B * WGS_B) / (WGS_A * WGS_A);
  var NN = (AIRY_A - AIRY_B) / (AIRY_A + AIRY_B);
  var T = [446.448, -125.157, 542.060], RX = 0.1502 * SEC, RY = 0.2470 * SEC, RZ = 0.8421 * SEC, S = 1 - 20.4894e-6;
  var M = [[S, -RZ, RY], [RZ, S, -RX], [-RY, RX, S]];
  function invert3(m) {
    var a = m[0][0], b = m[0][1], c = m[0][2], d = m[1][0], e = m[1][1], f = m[1][2], g = m[2][0], h = m[2][1], i = m[2][2];
    var A = e * i - f * h, B = -(d * i - f * g), C = d * h - e * g, det = a * A + b * B + c * C;
    return [[A / det, -(b * i - c * h) / det, (b * f - c * e) / det], [B / det, (a * i - c * g) / det, -(a * f - c * d) / det],
      [C / det, -(a * h - b * g) / det, (a * e - b * d) / det]];
  }
  var MI = invert3(M);
  function apply(m, v) { return [m[0][0] * v[0] + m[0][1] * v[1] + m[0][2] * v[2], m[1][0] * v[0] + m[1][1] * v[1] + m[1][2] * v[2], m[2][0] * v[0] + m[2][1] * v[1] + m[2][2] * v[2]]; }
  function toCart(lat, lon, h, a, e2) { var s = Math.sin(lat), c = Math.cos(lat), nu = a / Math.sqrt(1 - e2 * s * s);
    return [(nu + h) * c * Math.cos(lon), (nu + h) * c * Math.sin(lon), (nu * (1 - e2) + h) * s]; }
  function fromCart(x, y, z, a, e2) {
    var p = Math.hypot(x, y), lat = Math.atan2(z, p * (1 - e2)), nu, k;
    for (k = 0; k < 12; k++) { nu = a / Math.sqrt(1 - e2 * Math.pow(Math.sin(lat), 2)); var nx = Math.atan2(z + e2 * nu * Math.sin(lat), p), done = Math.abs(nx - lat) < 1e-12; lat = nx; if (done) break; }
    nu = a / Math.sqrt(1 - e2 * Math.pow(Math.sin(lat), 2));
    var h = Math.abs(Math.cos(lat)) > 1e-9 ? p / Math.cos(lat) - nu : Math.abs(z) - nu * (1 - e2);
    return { lat: lat, lon: Math.atan2(y, x), h: h };
  }
  function meridional(lat) {
    var n = NN, dl = lat - LAT0, sl = lat + LAT0;
    return AIRY_B * F0 * ((1 + n + 1.25 * n * n + 1.25 * n * n * n) * dl - (3 * n + 3 * n * n + 21 / 8 * n * n * n) * Math.sin(dl) * Math.cos(sl)
      + (15 / 8 * n * n + 15 / 8 * n * n * n) * Math.sin(2 * dl) * Math.cos(2 * sl) - 35 / 24 * n * n * n * Math.sin(3 * dl) * Math.cos(3 * sl));
  }
  function tmForward(lat, lon) {
    var s = Math.sin(lat), c = Math.cos(lat), t = Math.tan(lat), t2 = t * t;
    var nu = AIRY_A * F0 / Math.sqrt(1 - AIRY_E2 * s * s), rho = AIRY_A * F0 * (1 - AIRY_E2) / Math.pow(1 - AIRY_E2 * s * s, 1.5), eta2 = nu / rho - 1;
    var I = meridional(lat) + N0, II = nu / 2 * s * c, III = nu / 24 * s * Math.pow(c, 3) * (5 - t2 + 9 * eta2), IIIA = nu / 720 * s * Math.pow(c, 5) * (61 - 58 * t2 + t2 * t2);
    var IV = nu * c, V = nu / 6 * Math.pow(c, 3) * (nu / rho - t2), VI = nu / 120 * Math.pow(c, 5) * (5 - 18 * t2 + t2 * t2 + 14 * eta2 - 58 * t2 * eta2), dl = lon - LON0;
    return { e: E0 + IV * dl + V * Math.pow(dl, 3) + VI * Math.pow(dl, 5), n: I + II * dl * dl + III * Math.pow(dl, 4) + IIIA * Math.pow(dl, 6) };
  }
  function tmInverse(E, N) {
    var lat = LAT0, m = 0, k;
    for (k = 0; k < 100 && Math.abs(N - N0 - m) >= 0.00001; k++) { lat += (N - N0 - m) / (AIRY_A * F0); m = meridional(lat); }
    var s = Math.sin(lat), c = Math.cos(lat), t = Math.tan(lat), t2 = t * t;
    var nu = AIRY_A * F0 / Math.sqrt(1 - AIRY_E2 * s * s), rho = AIRY_A * F0 * (1 - AIRY_E2) / Math.pow(1 - AIRY_E2 * s * s, 1.5), eta2 = nu / rho - 1, de = E - E0;
    var VII = t / (2 * rho * nu), VIII = t / (24 * rho * Math.pow(nu, 3)) * (5 + 3 * t2 + eta2 - 9 * t2 * eta2), IX = t / (720 * rho * Math.pow(nu, 5)) * (61 + 90 * t2 + 45 * t2 * t2);
    var X = 1 / (c * nu), XI = 1 / (c * 6 * Math.pow(nu, 3)) * (nu / rho + 2 * t2), XII = 1 / (c * 120 * Math.pow(nu, 5)) * (5 + 28 * t2 + 24 * t2 * t2);
    var XIIA = 1 / (c * 5040 * Math.pow(nu, 7)) * (61 + 662 * t2 + 1320 * t2 * t2 + 720 * t2 * t2 * t2);
    return { lat: lat - VII * de * de + VIII * Math.pow(de, 4) - IX * Math.pow(de, 6), lon: LON0 + X * de - XI * Math.pow(de, 3) + XII * Math.pow(de, 5) - XIIA * Math.pow(de, 7) };
  }
  function bngToWgs84(e, n) {
    var g = tmInverse(e, n), p = apply(M, toCart(g.lat, g.lon, 0, AIRY_A, AIRY_E2));
    var w = fromCart(p[0] + T[0], p[1] + T[1], p[2] + T[2], WGS_A, WGS_E2);
    return { lat: w.lat / RAD, lon: w.lon / RAD };
  }
  function wgs84ToBng(lat, lon) {
    var la = lat * RAD, lo = lon * RAD, h = 0, g = null, k;
    for (k = 0; k < 4; k++) { var w = toCart(la, lo, h, WGS_A, WGS_E2), p = apply(MI, [w[0] - T[0], w[1] - T[1], w[2] - T[2]]);
      g = fromCart(p[0], p[1], p[2], AIRY_A, AIRY_E2); if (Math.abs(g.h) < 1e-6) break; h -= g.h; }
    var r0 = tmForward(g.lat, g.lon), r = r0;
    for (k = 0; k < 3; k++) { var back = tmInverse(r.e, r.n), b = tmForward(back.lat, back.lon); r = { e: r.e + (r0.e - b.e), n: r.n + (r0.n - b.n) }; }
    return { e: r.e, n: r.n };
  }
  var LETTERS = 'ABCDEFGHJKLMNOPQRSTUVWXYZ';
  function parseGridRef(ref) {
    var s = String(ref == null ? '' : ref).toUpperCase().replace(/[\s,]+/g, ' ').trim();
    var m = /^([A-HJ-Z])([A-HJ-Z])\s*(\d*)\s*(\d*)$/.exec(s);
    if (!m) throw new Error('not a grid reference: ' + ref);
    var l1 = LETTERS.indexOf(m[1]), l2 = LETTERS.indexOf(m[2]);
    var e100 = ((l1 - 2) % 5) * 5 + (l2 % 5), n100 = (19 - Math.floor(l1 / 5) * 5) - Math.floor(l2 / 5);
    var de = m[3], dn = m[4];
    if (!dn) { if (de.length % 2) throw new Error('odd number of digits: ' + ref); dn = de.slice(de.length / 2); de = de.slice(0, de.length / 2); }
    if (de.length !== dn.length || de.length > 5) throw new Error('unbalanced digits: ' + ref);
    if (e100 < 0 || e100 > 6 || n100 < 0 || n100 > 12) throw new Error('square outside the grid: ' + ref);
    var pad = function (d) { return d ? Number((d + '00000').slice(0, 5)) : 0; };
    return { e: e100 * 100000 + pad(de), n: n100 * 100000 + pad(dn), digits: de.length * 2 };
  }
  function gridRef(e, n, digits) {
    if (digits == null) digits = 10;
    if (!(e >= 0 && e < 700000 && n >= 0 && n < 1300000)) throw new Error('outside the grid: ' + e + ', ' + n);
    var e100 = Math.floor(e / 100000), n100 = Math.floor(n / 100000);
    var l1 = (19 - n100) - ((19 - n100) % 5) + Math.floor((e100 + 10) / 5), l2 = ((19 - n100) * 5) % 25 + (e100 % 5);
    var sq = LETTERS[l1] + LETTERS[l2];
    if (!digits) return sq;
    var k = digits / 2, div = Math.pow(10, 5 - k), fmt = function (v) { var t = String(Math.floor((v % 100000) / div)); while (t.length < k) t = '0' + t; return t; };
    return sq + ' ' + fmt(e) + ' ' + fmt(n);
  }
  function refOf(lat, lon, digits) {
    if (!(lat > 49 && lat < 61.5 && lon > -9.5 && lon < 2.5)) return '';
    try { var t = wgs84ToBng(lat, lon); return gridRef(t.e, t.n, digits == null ? 10 : digits); } catch (e) { return ''; }
  }

  // ------------------------------------------------------------------ node ids and records
  var KINDS = ['substation', 'secondary', 'line', 'repd', 'point'];
  var ID_PREFIX = { sub: 'substation', ukpn: 'secondary', line: 'line', repd: 'repd', pt: 'point' };
  var RE_ID = /^(sub|ukpn|line|repd|pt):[A-Za-z0-9._\-~,+]{1,160}$/;
  function isNodeId(s) { return typeof s === 'string' && RE_ID.test(s); }
  function pointId(lat, lon) { return 'pt:' + lat.toFixed(5) + ',' + lon.toFixed(5); }
  function slug(s) { return String(s || '').toLowerCase().replace(/&/g, ' and ').replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 120); }
  function numOrNull(v) { return v === null || v === undefined || v === '' ? null : (finite(+v) ? +v : null); }
  // Normalise any app record into the contract schema. Missing facts become null ("unknown"), never 0 or [].
  function nodeRecord(r) {
    if (!r || typeof r !== 'object') throw NavigateError('BAD_TARGET', 'node record must be an object');
    var lat = numOrNull(r.lat), lon = numOrNull(r.lon);
    if (!validLatLon(lat, lon)) throw NavigateError('BAD_TARGET', 'node record needs a valid lat/lon');
    var id = isNodeId(r.id) ? r.id : pointId(lat, lon);
    var kind = KINDS.indexOf(r.kind) >= 0 ? r.kind : ID_PREFIX[id.split(':')[0]];
    var kv = numOrNull(r.kv);
    if (kv !== null && kv <= 0) kv = null;                       // a zero or negative voltage is not a fact
    var nb = Array.isArray(r.neighbours) ? r.neighbours.filter(isNodeId) : null;
    var name = r.name == null || String(r.name).trim() === '' ? null : String(r.name).trim();
    var out = { id: id, name: name, kind: kind, kv: kv, lat: lat, lon: lon, neighbours: nb, source: r.source ? String(r.source) : null };
    if (kind === 'point' && !name) out.name = lat.toFixed(5) + ', ' + lon.toFixed(5);
    return out;
  }

  // ------------------------------------------------------------------ target parsing (pure, synchronous)
  var FULL_POSTCODE = /^[A-Z]{1,2}[0-9][A-Z0-9]?[0-9][A-Z]{2}$/, OUTCODE = /^[A-Z]{1,2}[0-9][A-Z0-9]?$/;
  var NUM = '([-+]?\\d+(?:\\.\\d+)?)';
  var RE_DEC = new RegExp('^' + NUM + '\\s*[,;\\s]\\s*' + NUM + '$');
  var RE_EN = /^(\d{6}(?:\.\d+)?)\s*[,;\s]\s*(\d{6,7}(?:\.\d+)?)$/;
  var RE_REF = /^[A-HJ-Z]{2}\s*\d+(\s*\d+)?$/i;
  function compact(s) { return String(s || '').toUpperCase().replace(/[^A-Z0-9]/g, ''); }
  // Returns one of:
  //  {kind:'record', record}            object with id and lat/lon
  //  {kind:'id', id}                    namespaced node id (sub:/ukpn:/line:/repd:/pt:)
  //  {kind:'latlon', lat, lon}          {lat,lon} object or "lat, lon" text (pt: ids also land here)
  //  {kind:'bng-en', e, n} / {kind:'bng-ref', e, n, digits}
  //  {kind:'postcode', q} / {kind:'outcode', q, alt?}
  //  {kind:'name', q}
  // Throws NavigateError BAD_TARGET / OUT_OF_RANGE on malformed input.
  function parseTarget(target) {
    if (target && typeof target === 'object') {
      var la = numOrNull(target.lat !== undefined ? target.lat : target.latitude);
      var lo = numOrNull(target.lon !== undefined ? target.lon : (target.lng !== undefined ? target.lng : target.longitude));
      if (isNodeId(target.id) && validLatLon(la, lo)) return { kind: 'record', record: nodeRecord({ id: target.id, name: target.name, kind: target.kind, kv: target.kv, lat: la, lon: lo, neighbours: target.neighbours, source: target.source }) };
      if (isNodeId(target.id)) return { kind: 'id', id: target.id };
      if (la === null || lo === null) throw NavigateError('BAD_TARGET', 'object target needs {lat, lon} or a node id');
      if (!validLatLon(la, lo)) throw NavigateError('OUT_OF_RANGE', 'latitude must be within +-90 and longitude within +-180');
      return { kind: 'latlon', lat: la, lon: lo };
    }
    if (typeof target !== 'string') throw NavigateError('BAD_TARGET', 'target must be a string or an object');
    var s = target.trim().replace(/\s+/g, ' ');
    if (s.length < 2) throw NavigateError('BAD_TARGET', 'target is empty');
    if (isNodeId(s)) {
      if (s.indexOf('pt:') === 0) { var pm = RE_DEC.exec(s.slice(3)); if (pm) return parseTarget({ lat: +pm[1], lon: +pm[2] }); throw NavigateError('BAD_TARGET', 'pt: id needs lat,lon'); }
      return { kind: 'id', id: s };
    }
    var m = RE_EN.exec(s);
    if (m) {
      var e = +m[1], n = +m[2];
      if (!(e >= 0 && e < 700000 && n >= 0 && n < 1300000)) throw NavigateError('OUT_OF_RANGE', 'easting/northing outside the British National Grid');
      return { kind: 'bng-en', e: e, n: n };
    }
    m = RE_DEC.exec(s);
    if (m) {
      if (!validLatLon(+m[1], +m[2])) throw NavigateError('OUT_OF_RANGE', 'latitude must be within +-90 and longitude within +-180');
      return { kind: 'latlon', lat: +m[1], lon: +m[2] };
    }
    var c = compact(s);
    if (FULL_POSTCODE.test(c) && /^[A-Z0-9 ]+$/i.test(s)) return { kind: 'postcode', q: c };
    var gref = null;
    if (RE_REF.test(s)) {
      try { gref = parseGridRef(s); } catch (err) { throw NavigateError('BAD_TARGET', 'not a valid OS grid reference (' + err.message.replace(/:.*/, '') + ')'); }
    }
    if (OUTCODE.test(c) && /\d/.test(c) && /^[A-Z0-9]+$/i.test(s)) return gref ? { kind: 'outcode', q: c, alt: { kind: 'bng-ref', e: gref.e, n: gref.n, digits: gref.digits } } : { kind: 'outcode', q: c };
    if (gref) return { kind: 'bng-ref', e: gref.e, n: gref.n, digits: gref.digits };
    return { kind: 'name', q: s };
  }
  // Coordinate-only kinds to a point record (no lookup). Grid refs land at the centre of their square.
  function coordRecord(p) {
    if (p.kind === 'latlon') return nodeRecord({ lat: p.lat, lon: p.lon, kind: 'point', source: 'typed coordinate (WGS84)' });
    if (p.kind === 'bng-en' || p.kind === 'bng-ref') {
      var half = p.kind === 'bng-ref' && p.digits < 10 ? Math.pow(10, 5 - p.digits / 2) / 2 : 0;
      var w = bngToWgs84(p.e + half, p.n + half);
      var r = nodeRecord({ lat: w.lat, lon: w.lon, kind: 'point', source: 'OS grid via Helmert (about 3.5 m from OSTN15)',
        name: p.kind === 'bng-ref' ? gridRef(p.e, p.n, p.digits) : 'E ' + Math.round(p.e) + ' N ' + Math.round(p.n) });
      return r;
    }
    return null;
  }

  // ------------------------------------------------------------------ resolution (async, fixed order, app hooks)
  // hooks (all optional, each returns a value or a Promise):
  //   byId(id)          -> record | null                (loaded network model)
  //   byName(q)         -> record[]                     (case-insensitive; exact matches first)
  //   postcode(q)       -> {lat, lon, name} | null      (postcodes.io; throw/reject when offline)
  //   outcode(q)        -> {lat, lon, name} | null
  // Order: record > id > coordinate (lat,lon / pt:) > BNG easting,northing > full postcode > OS grid ref >
  //        outcode (then its grid-ref reading) > node name. First hit wins; nothing is guessed.
  function resolve(target, hooks) {
    hooks = hooks || {};
    var P = typeof Promise !== 'undefined' ? Promise : null;
    return P.resolve().then(function () {
      var p = parseTarget(target);
      if (p.kind === 'record') return p.record;
      var cr = coordRecord(p);
      if (cr) return cr;
      if (p.kind === 'id') {
        if (!hooks.byId) throw NavigateError('NOT_READY', 'network model not loaded; cannot look up ' + p.id, { target: target });
        return P.resolve(hooks.byId(p.id)).then(function (r) {
          if (!r) throw NavigateError('UNKNOWN_TARGET', 'no node with id ' + p.id + ' in the loaded model', { target: target });
          return nodeRecord(r);
        });
      }
      if (p.kind === 'postcode' || p.kind === 'outcode') {
        var hook = hooks[p.kind];
        if (!hook) {
          if (p.alt) return coordRecord(p.alt);
          throw NavigateError('UNAVAILABLE', 'postcode lookup not available in this app', { target: target });
        }
        return P.resolve().then(function () { return hook(p.q); }).then(function (g) {
          if (g && validLatLon(+g.lat, +g.lon)) return nodeRecord({ lat: +g.lat, lon: +g.lon, kind: 'point', name: g.name || p.q, source: 'postcodes.io (location only)' });
          if (p.alt) return coordRecord(p.alt);
          throw NavigateError('UNKNOWN_TARGET', 'postcode ' + p.q + ' not found', { target: target });
        }, function (err) {
          if (p.alt) return coordRecord(p.alt);
          throw NavigateError('UNAVAILABLE', 'postcode lookup failed (' + (err && err.message || 'offline') + '); unknown, not absent', { target: target });
        });
      }
      // name
      if (!hooks.byName) throw NavigateError('NOT_READY', 'network model not loaded; cannot search names', { target: target });
      return P.resolve(hooks.byName(p.q)).then(function (list) {
        list = (list || []).filter(Boolean);
        if (!list.length) throw NavigateError('UNKNOWN_TARGET', 'no node named "' + p.q + '" in the loaded model', { target: target });
        var q = p.q.toLowerCase(), exact = list.filter(function (r) { return String(r.name || '').toLowerCase() === q; });
        var pick = exact.length ? exact : list;
        if (pick.length > 1) throw NavigateError('AMBIGUOUS', pick.length + ' nodes match "' + p.q + '"', { target: target, candidates: pick.slice(0, 10).map(nodeRecord) });
        return nodeRecord(pick[0]);
      });
    });
  }

  // ------------------------------------------------------------------ shared URL params
  var LAYERS = ['400', '275', '132', '66', 'subs', 'ukpn', 'repd'];
  var APPS = {
    gridatlas: 'https://gridatlas.globalgrid2050.com/',
    pilot: 'https://code.globalgrid2050.com/explore-code/pilot/'
  };
  function round(v, d) { var k = Math.pow(10, d); return Math.round(v * k) / k; }
  // state: {lat, lon, zoom?, alt?, node?, layers?: string[] | 'all', mode?: 'highway'}
  // Returns a query string WITHOUT the leading '?'. zoom is clamped to GridAtlas's accepted 3..18;
  // when the caller knows the camera height (Drone View) alt= (metres) is written too, so the exact height
  // survives the round trip; GridAtlas ignores alt and uses zoom.
  function encodeParams(state, extra) {
    if (!state || !validLatLon(state.lat, state.lon)) throw NavigateError('BAD_TARGET', 'encodeParams needs a valid lat/lon');
    var q = [];
    var put = function (k, v) { q.push(encodeURIComponent(k) + '=' + encodeURIComponent(v)); };
    put('latitude', round(state.lat, 6)); put('longitude', round(state.lon, 6));
    var z = finite(state.zoom) ? state.zoom : (finite(state.alt) ? altitudeToZoom(state.alt, state.lat) : null);
    if (z !== null) put('zoom', round(Math.min(Z_MAX, Math.max(Z_MIN, z)), 2));
    if (finite(state.alt) && state.alt > 0) put('alt', Math.round(Math.min(ALT_MAX_M, state.alt)));
    if (isNodeId(state.node)) put('node', state.node);
    if (state.layers === 'all') put('layers', 'all');
    else if (Array.isArray(state.layers)) { var ls = state.layers.filter(function (l) { return LAYERS.indexOf(String(l)) >= 0; }); if (ls.length) put('layers', ls.join(',')); }
    if (state.mode === 'highway') put('mode', 'highway');
    if (extra) for (var k in extra) if (Object.prototype.hasOwnProperty.call(extra, k) && extra[k] != null) put(k, extra[k]);
    return q.join('&');
  }
  // Accepts a search string ('?a=b'), a URLSearchParams-like object with get(), or a plain object.
  // Never throws: unusable values are dropped and listed in .failures (recorded, not silently clamped).
  function decodeParams(input) {
    var get;
    if (input && typeof input.get === 'function') get = function (k) { return input.get(k); };
    else if (input && typeof input === 'object') get = function (k) { return input[k] == null ? null : String(input[k]); };
    else {
      var map = {};
      String(input || '').replace(/^[?#]/, '').split('&').forEach(function (kv) {
        if (!kv) return; var i = kv.indexOf('='), k = i < 0 ? kv : kv.slice(0, i), v = i < 0 ? '' : kv.slice(i + 1);
        try { k = decodeURIComponent(k.replace(/\+/g, ' ')); v = decodeURIComponent(v.replace(/\+/g, ' ')); } catch (e) { return; }
        if (!(k in map)) map[k] = v;
      });
      get = function (k) { return k in map ? map[k] : null; };
    }
    var out = { lat: null, lon: null, zoom: null, alt: null, node: null, layers: null, mode: null, failures: [] };
    var la = get('latitude'), lo = get('longitude');
    if (la !== null || lo !== null) {
      var a = la === null || la === '' ? NaN : Number(la), b = lo === null || lo === '' ? NaN : Number(lo);
      if (validLatLon(a, b)) { out.lat = a; out.lon = b; } else out.failures.push('unusable latitude/longitude "' + la + '","' + lo + '"');
    }
    var z = get('zoom');
    if (z !== null) { var zn = z === '' ? NaN : Number(z); if (finite(zn) && zn >= Z_MIN && zn <= Z_MAX) out.zoom = zn; else out.failures.push('unusable zoom "' + z + '"'); }
    var al = get('alt');
    if (al !== null) { var an = al === '' ? NaN : Number(al); if (finite(an) && an > 0 && an <= ALT_MAX_M) out.alt = an; else out.failures.push('unusable alt "' + al + '"'); }
    var nd = get('node');
    if (nd !== null) { if (isNodeId(nd)) out.node = nd; else out.failures.push('unusable node "' + nd + '"'); }
    var ly = get('layers');
    if (ly !== null) {
      if (ly === 'all') out.layers = LAYERS.slice();
      else { var parts = ly.split(','), ok = [], bad = [];
        parts.forEach(function (p) { p = p.trim(); if (LAYERS.indexOf(p) >= 0) { if (ok.indexOf(p) < 0) ok.push(p); } else if (p) bad.push(p); });
        out.layers = ok; if (bad.length) out.failures.push('unknown layers "' + bad.join(',') + '"'); }
    }
    var md = get('mode');
    if (md !== null) { if (md === 'highway') out.mode = 'highway'; else out.failures.push('unknown mode "' + md + '"'); }
    if (out.zoom === null && out.alt !== null && out.lat !== null) out.zoom = Math.min(Z_MAX, Math.max(Z_MIN, altitudeToZoom(out.alt, out.lat)));
    if (out.alt === null && out.zoom !== null && out.lat !== null) out.alt = zoomToAltitudeM(out.zoom, out.lat);
    return out;
  }
  // Hand-off link to the other app at the same place. app: 'gridatlas' | 'pilot'.
  function handoffUrl(app, state, base) {
    var b = base || APPS[app];
    if (!b) throw NavigateError('BAD_TARGET', 'unknown app ' + app);
    return b + (b.indexOf('?') >= 0 ? '&' : '?') + encodeParams(state, { source_app: app === 'pilot' ? 'gridatlas' : 'pilot' });
  }

  return {
    version: VERSION, R_KM: R_KM, CODES: CODES.slice(), KINDS: KINDS.slice(), LAYERS: LAYERS.slice(), APPS: APPS, SPEEDS: SPEEDS,
    ALT_MIN_M: ALT_MIN_M, ALT_MAX_M: ALT_MAX_M, Z_MIN: Z_MIN, Z_MAX: Z_MAX,
    NavigateError: NavigateError,
    haversineKm: haversineKm, bearingDeg: bearingDeg, interpolate: interpolate, destination: destination,
    flightDurationMs: flightDurationMs, arcPeakAltitudeM: arcPeakAltitudeM, arcAltitudeM: arcAltitudeM, easeInOut: easeInOut,
    zoomToAltitudeM: zoomToAltitudeM, altitudeToZoom: altitudeToZoom,
    bngToWgs84: bngToWgs84, wgs84ToBng: wgs84ToBng, parseGridRef: parseGridRef, gridRef: gridRef, refOf: refOf,
    isNodeId: isNodeId, pointId: pointId, slug: slug, nodeRecord: nodeRecord,
    parseTarget: parseTarget, coordRecord: coordRecord, resolve: resolve,
    encodeParams: encodeParams, decodeParams: decodeParams, handoffUrl: handoffUrl
  };
}));
