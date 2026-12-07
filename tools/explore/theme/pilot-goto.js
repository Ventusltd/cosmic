/* Pilot module "goto" (W02 / WAYPOINT-27): fly to anywhere.
   Tap-to-fly, overview map picker, address/postcode/place search, lat/lon and OS grid reference entry.
   Builds only against window.PILOT (CONTRACT.md v1).
   Sources reused:
   Licence: Apache-2.0 for this file, with the grants noted per item (see theme/LICENSE-MANIFEST.md).
   - OS National Grid maths, all 11 functions (invert3, apply, toCart, fromCart, meridional, tmForward, tmInverse,
     bngToWgs84, wgs84ToBng, parseGridRef, gridRef) = bng.mjs:45-212, Modular Star families 144670-144680.
     Originally CERN-OHL-S-2.0 (Ventusltd/globalgrid2050@9a12d0e24526a90dc1c75ac7d372c95e58d0c8ad solar-design-studio/202609271853-site-world/world/bng.mjs). Ventus Ltd additionally licenses this material under Apache-2.0 to the extent it holds the rights, effective 2026-12-05. Third-party material is excluded.
     ES5 rewrite; parity with bng.mjs is checked by theme/test_pilot_bng.py (max 1.2e-10 m, 0 grid-reference
     differences over a GB lattice). Method: Transverse Mercator on Airy 1830 + 7-parameter Helmert OSGB36<->WGS84,
     after Ordnance Survey, "A guide to coordinate systems in Great Britain" v3.6, Annexes B and C (a published method,
     not third-party code). Helmert is about 3.5 m from the definitive OSTN15, and every grid-ref readout here says so.
   - Geocoder lanes from Ventusltd/gridatlas@f944f8dcbc09cd09c0895f0126682ec241cd576f atlas/cartridges/202611180026-place-global-search-v9-5.js (Apache-2.0): postcodes.io
     (postcode, outcode, places) first, then Nominatim / OpenStreetMap; results are "Location only".
   Photon rule: nothing bundled; each search is one live request; recent targets stay in this browser only. */
(function () {
  'use strict';
  if (!window.PILOT) return;
  var P = window.PILOT, D = document, W = window;
  P.module('goto', { version: '1', owner: 'W02' });

  // ---------------------------------------------------------------- OS National Grid (pure maths)
  var AIRY_A = 6377563.396, AIRY_B = 6356256.909, WGS_A = 6378137.0, WGS_B = 6356752.3141, F0 = 0.9996012717;
  var RAD = Math.PI / 180, SEC = RAD / 3600, LAT0 = 49 * RAD, LON0 = -2 * RAD, E0 = 400000, N0 = -100000;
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
  // Grid ref of a WGS84 point, or '' outside the National Grid (the grid covers GB; Helmert drifts far from it).
  function refOf(lat, lon, digits) {
    if (!(lat > 49 && lat < 61.5 && lon > -9.5 && lon < 2.5)) return '';
    try { var t = wgs84ToBng(lat, lon); return gridRef(t.e, t.n, digits == null ? 10 : digits); } catch (e) { return ''; }
  }

  // ---------------------------------------------------------------- query classifier + coordinate resolver
  var FULL_POSTCODE = /^[A-Z]{1,2}[0-9][A-Z0-9]?[0-9][A-Z]{2}$/, OUTCODE = /^[A-Z]{1,2}[0-9][A-Z0-9]?$/;   // as GridAtlas
  var NUM = '([-+]?\\d+(?:\\.\\d+)?)';
  var RE_DEC = new RegExp('^' + NUM + '\\s*[,;\\s]\\s*' + NUM + '$');
  var RE_DMS = /^(\d+(?:\.\d+)?)\s*[°d\s]\s*(?:(\d+(?:\.\d+)?)\s*['′m\s]\s*)?(?:(\d+(?:\.\d+)?)\s*(?:["″]|''|s)?\s*)?([NS])[\s,;]*(\d+(?:\.\d+)?)\s*[°d\s]\s*(?:(\d+(?:\.\d+)?)\s*['′m\s]\s*)?(?:(\d+(?:\.\d+)?)\s*(?:["″]|''|s)?\s*)?([EW])$/i;
  var RE_EN = /^(\d{6}(?:\.\d+)?)\s*[,;\s]\s*(\d{6,7}(?:\.\d+)?)$/;
  var RE_REF = /^[A-HJ-Z]{2}\s*(\d+\s*\d*)?$/i;
  function compact(s) { return String(s || '').toUpperCase().replace(/[^A-Z0-9]/g, ''); }
  function classify(text) {
    var s = String(text == null ? '' : text).trim().replace(/\s+/g, ' ');
    if (s.length < 2) return { kind: 'empty' };
    var m = RE_EN.exec(s);
    if (m) return { kind: 'bng-en', e: +m[1], n: +m[2] };
    m = RE_DEC.exec(s);
    if (m) { var la = +m[1], lo = +m[2];
      if (Math.abs(la) <= 90 && Math.abs(lo) <= 180) return { kind: 'latlon', lat: la, lon: lo };
      return { kind: 'bad', why: 'Latitude must be within ±90 and longitude within ±180.' }; }
    m = RE_DMS.exec(s);
    if (m) { var dms = function (d, mi, se, h) { var v = +d + (+mi || 0) / 60 + (+se || 0) / 3600; return /[SW]/i.test(h) ? -v : v; };
      var a = dms(m[1], m[2], m[3], m[4]), b = dms(m[5], m[6], m[7], m[8]);
      if (Math.abs(a) <= 90 && Math.abs(b) <= 180) return { kind: 'latlon', lat: a, lon: b };
      return { kind: 'bad', why: 'Latitude must be within ±90 and longitude within ±180.' }; }
    var c = compact(s);
    if (FULL_POSTCODE.test(c)) return { kind: 'postcode', q: c };
    var isOut = OUTCODE.test(c) && /\d/.test(c), gref = null, gerr = '';
    if (RE_REF.test(s) && /\d/.test(s)) { try { gref = parseGridRef(s); } catch (e) { gerr = e.message.replace(/:.*/, ''); } }
    // "TQ12" is both Torquay's outcode and a 10 km grid square: search the outcode and offer the square too.
    if (isOut) return gref ? { kind: 'outcode', q: c, alt: { kind: 'bng-ref', e: gref.e, n: gref.n, digits: gref.digits } } : { kind: 'outcode', q: c };
    if (gref) return { kind: 'bng-ref', e: gref.e, n: gref.n, digits: gref.digits };
    if (gerr) return { kind: 'bad', why: 'Not a valid OS grid reference (' + gerr + ').' };
    return { kind: 'place', q: s };
  }
  var HELMERT = 'OS grid via Helmert (about 3.5 m from OSTN15)';
  function resolveCoord(k) {
    if (k.kind === 'latlon') return { lat: k.lat, lon: k.lon, label: k.lat.toFixed(5) + ', ' + k.lon.toFixed(5), sublabel: 'Latitude, longitude (WGS84)', provider: 'typed coordinate' };
    if (k.kind === 'bng-ref' || k.kind === 'bng-en') {
      if (!(k.e >= 0 && k.e < 700000 && k.n >= 0 && k.n < 1300000)) return { error: 'That easting/northing is outside the British National Grid.' };
      var half = k.kind === 'bng-ref' && k.digits < 10 ? Math.pow(10, 5 - k.digits / 2) / 2 : 0;   // centre of the square, not its corner
      var w = bngToWgs84(k.e + half, k.n + half);
      return { lat: w.lat, lon: w.lon, label: k.kind === 'bng-ref' ? gridRef(k.e, k.n, k.digits) : 'E ' + Math.round(k.e) + ' N ' + Math.round(k.n),
        sublabel: HELMERT, provider: 'typed OS grid reference', gr: k.kind === 'bng-ref' ? gridRef(k.e, k.n, k.digits).replace(/ /g, '') : '' };
    }
    return null;
  }

  // ---------------------------------------------------------------- geocoder lanes (GridAtlas providers)
  var PC = 'https://api.postcodes.io', NOM = 'https://nominatim.openstreetmap.org/search';
  function getJSON(url) {
    if (P.data && P.data.fetchJSON) return P.data.fetchJSON(url, { cache: true, timeout: 15000 });
    return fetch(url, { cache: 'default', headers: { Accept: 'application/json' } }).then(function (r) { if (!r.ok) { var e = new Error(new URL(url).host + ' ' + r.status); e.status = r.status; throw e; } return r.json(); });
  }
  function pcGet(path) {
    return getJSON(PC + path).then(function (b) { return b && b.result != null ? b.result : null; }, function (e) { if (e && (e.status === 404 || / 404\b/.test(e.message))) return null; throw e; });
  }
  function join() { return Array.prototype.filter.call(arguments, Boolean).join(' · '); }
  function arr(v) { return Array.isArray(v) ? v.join(', ') : v; }
  function ukLane(k) {
    if (k.kind === 'postcode') return pcGet('/postcodes/' + encodeURIComponent(k.q)).then(function (r) {
      return r && isFinite(r.latitude) && isFinite(r.longitude) && r.latitude !== null ? [{ kind: 'postcode', provider: 'postcodes.io', label: r.postcode, sublabel: join(r.admin_district, r.admin_county, r.region), lat: r.latitude, lon: r.longitude, pc: compact(r.postcode) }] : []; });
    if (k.kind === 'outcode') return pcGet('/outcodes/' + encodeURIComponent(k.q)).then(function (r) {
      return r && r.latitude != null && isFinite(r.latitude) ? [{ kind: 'postcode_district', provider: 'postcodes.io', label: r.outcode, sublabel: join(arr(r.admin_district), arr(r.region)), lat: r.latitude, lon: r.longitude, pc: r.outcode }] : []; });
    return pcGet('/places?q=' + encodeURIComponent(k.q) + '&limit=8').then(function (list) {
      return (Array.isArray(list) ? list : []).filter(function (p) { return isFinite(p.latitude) && isFinite(p.longitude) && p.latitude !== null; })
        .map(function (p) { return { kind: 'place', provider: 'postcodes.io', label: p.name_1, sublabel: join(p.local_type, p.county_unitary, p.region), lat: p.latitude, lon: p.longitude }; }); });
  }
  // Nominatim usage policy: at most one request a second, only on an explicit search (never per keystroke).
  var nomLast = 0, nomQ = Promise.resolve();
  function nomLane(q) {
    var run = function () {
      var wait = Math.max(0, nomLast + 1100 - Date.now());
      return new Promise(function (res) { setTimeout(res, wait); }).then(function () {
        nomLast = Date.now();
        var u = new URL(NOM); u.searchParams.set('format', 'jsonv2'); u.searchParams.set('limit', '8'); u.searchParams.set('addressdetails', '1');
        u.searchParams.set('accept-language', 'en'); u.searchParams.set('q', q);
        return getJSON(u.toString());
      }).then(function (body) {
        return (Array.isArray(body) ? body : []).map(function (r) {
          var lat = Number(r.lat), lon = Number(r.lon), disp = String(r.display_name || '').trim(), a = r.address || {};
          return { kind: 'global_place', provider: 'Nominatim / OpenStreetMap', label: String(r.name || a.city || a.town || a.village || disp.split(',')[0] || q).trim(), sublabel: disp || q, lat: lat, lon: lon };
        }).filter(function (r) { return isFinite(r.lat) && isFinite(r.lon); });
      });
    };
    var p = nomQ.then(run, run); nomQ = p.catch(function () {}); return p;
  }
  function dedupe(uk, gl) { return gl.filter(function (g) { return !uk.some(function (u) { return String(g.label).trim().toLowerCase() === String(u.label).trim().toLowerCase() && Math.abs(g.lat - u.lat) < 0.03 && Math.abs(g.lon - u.lon) < 0.03; }); }); }
  function search(text) {
    var k = classify(text);
    if (k.kind === 'empty') return Promise.resolve({ results: [], msg: 'Type a place, postcode, lat,lon or grid reference.' });
    if (k.kind === 'bad') return Promise.resolve({ results: [], msg: k.why });
    var c = resolveCoord(k);
    if (c) return Promise.resolve(c.error ? { results: [], msg: c.error } : { results: [c], direct: true });
    if (P.offline) return Promise.resolve({ results: [], msg: 'Offline: address search needs postcodes.io / OpenStreetMap. Coordinates and grid references still work.' });
    var uk = [];
    return ukLane(k).catch(function (e) { return { err: e }; }).then(function (r) {
      var errs = [];
      if (r && r.err) errs.push('postcodes.io unavailable'); else uk = r || [];
      var alt = k.alt ? resolveCoord(k.alt) : null; if (alt && alt.error) alt = null;
      if (k.kind === 'postcode' || k.kind === 'outcode') {
        var out = uk.concat(alt ? [alt] : []);
        return out.length ? { results: out, msg: errs.length ? 'postcodes.io could not be reached.' : '' } : { results: [], msg: errs.length ? 'postcodes.io could not be reached.' : 'No such postcode on postcodes.io.' };
      }
      return nomLane(k.q).then(function (gl) { return { results: uk.concat(dedupe(uk, gl)).slice(0, 10) }; },
        function () { errs.push('OpenStreetMap search unavailable'); return { results: uk, msg: errs.join('; ') }; })
        .then(function (o) { if (!o.results.length && !o.msg) o.msg = 'No postcode, address or place match.'; else if (errs.length && !o.msg) o.msg = errs.join('; '); return o; });
    });
  }

  // expose pure helpers for tests and other modules (through PILOT only)
  P.goto = { classify: classify, resolveCoord: resolveCoord, parseGridRef: parseGridRef, gridRef: gridRef, bngToWgs84: bngToWgs84, wgs84ToBng: wgs84ToBng, refOf: refOf, search: search, _tm: { tmForward: tmForward, tmInverse: tmInverse } };

  // ---------------------------------------------------------------- UI helpers
  function el(tag, attrs, text) {
    var e = D.createElement(tag);
    if (attrs) Object.keys(attrs).forEach(function (k) { if (k === 'class') e.className = attrs[k]; else e.setAttribute(k, attrs[k]); });
    if (text != null) e.textContent = text;
    return e;
  }
  var REDUCED = !!P.reduced || (W.matchMedia && W.matchMedia('(prefers-reduced-motion: reduce)').matches);
  function fmtLL(lat, lon) { return lat.toFixed(5) + ', ' + lon.toFixed(5); }

  // ---------------------------------------------------------------- recent targets (this browser only)
  var RKEY = 'pilot-goto-recent';
  function recent() { try { var a = JSON.parse(localStorage.getItem(RKEY) || '[]'); return Array.isArray(a) ? a.filter(function (r) { return r && isFinite(r.lat) && isFinite(r.lon); }).slice(0, 8) : []; } catch (e) { return []; } }
  function remember(r) {
    try { var a = recent().filter(function (x) { return !(Math.abs(x.lat - r.lat) < 1e-5 && Math.abs(x.lon - r.lon) < 1e-5); });
      a.unshift({ label: String(r.label || '').slice(0, 80), sublabel: String(r.sublabel || '').slice(0, 120), provider: String(r.provider || '').slice(0, 40), lat: +r.lat, lon: +r.lon });
      localStorage.setItem(RKEY, JSON.stringify(a.slice(0, 8))); } catch (e) {}
  }

  // ---------------------------------------------------------------- go (the one way this module flies)
  var arrivalLine = null;
  function go(r) {
    if (!r || !isFinite(r.lat) || !isFinite(r.lon)) return Promise.resolve(null);
    remember(r);
    if (r.gr) P.hash('gr', r.gr); else P.hash('gr', null);
    if (r.pc) P.hash('pc', r.pc); else P.hash('pc', null);
    var gr = refOf(r.lat, r.lon, 10);
    var html = '<p class="p-goto-ll">' + P.esc(fmtLL(r.lat, r.lon)) + (gr ? ' · ' + P.esc(gr) + ' <span class="p-goto-dim">(' + P.esc(HELMERT) + ')</span>' : '') + '</p>'
      + (r.sublabel ? '<p>' + P.esc(r.sublabel) + '</p>' : '')
      + '<p class="p-goto-dim">Location only · ' + P.esc(r.provider || 'typed coordinate') + ' · no asset identity claimed</p>';
    arrivalLine = { title: String(r.label || fmtLL(r.lat, r.lon)), html: html, lat: r.lat, lon: r.lon, cap: 'GO TO' };
    var tag = String(r.label || '').slice(0, 40);
    var pr = P.flyTo(r.lat, r.lon, { label: tag || undefined, source: 'goto' });
    P.card(arrivalLine);
    lastTarget = { lat: r.lat, lon: r.lon };
    return Promise.resolve(pr).then(function (x) { return x; }, function () { return null; });
  }
  var lastTarget = null;

  // ---------------------------------------------------------------- search panel
  var ui = {};
  function buildPanel() {
    var body = P.panel('goto', '', { title: 'Go to', open: false });
    if (!body) return;
    body.textContent = '';
    var form = el('form', { class: 'p-goto-form', role: 'search', 'aria-label': 'Fly to a place, postcode, coordinate or grid reference' });
    var lab = el('label', { class: 'p-goto-lab', for: 'p-goto-q' }, 'Place, address, postcode, lat,lon or OS grid ref');
    var row = el('div', { class: 'p-goto-row' });
    var q = el('input', { id: 'p-goto-q', class: 'p-goto-q', type: 'search', autocomplete: 'off', autocapitalize: 'off', spellcheck: 'false', enterkeyhint: 'go', placeholder: 'e.g. SW1A 1AA · TQ 30080 80390 · 51.5, -0.12' });
    var b = el('button', { type: 'submit', class: 'pbtn p-goto-go' }, 'Go');
    row.appendChild(q); row.appendChild(b);
    var st = el('p', { class: 'p-goto-status', role: 'status', 'aria-live': 'polite' });
    var list = el('ol', { class: 'p-goto-results', 'aria-label': 'Results' });
    var rh = el('div', { class: 'p-goto-recent' });
    var tools = el('div', { class: 'p-goto-row' });
    var mapb = el('button', { type: 'button', class: 'pbtn p-goto-mapbtn' }, 'Pick on map');
    var here = el('button', { type: 'button', class: 'pbtn p-goto-here' }, 'Where am I');
    tools.appendChild(mapb); tools.appendChild(here);
    form.appendChild(lab); form.appendChild(row); form.appendChild(tools); form.appendChild(st); form.appendChild(list); form.appendChild(rh);
    body.appendChild(form);
    var foot = el('p', { class: 'p-goto-dim p-goto-foot' }, 'Search: postcodes.io, then Nominatim / OpenStreetMap, as in GridAtlas. Grid references: ' + HELMERT + '. Location only; no asset identity claimed.');
    body.appendChild(foot);
    ui = { body: body, form: form, q: q, st: st, list: list, rh: rh };
    form.addEventListener('submit', function (e) { e.preventDefault(); run(q.value); });
    mapb.addEventListener('click', function () { if (P.closePanel) P.closePanel(); openOverview(); });   // the picker takes the screen: the sheet steps aside
    here.addEventListener('click', function () {
      var c = P.camLL(), gr = refOf(c.lat, c.lon, 10), fh = function (m) { return P.fmtHeight ? P.fmtHeight(m) : Math.round(m) + ' m'; };   // B04: km once high (R3 item 4)
      // the ground is unknown where the terrain has no height here: then camLL's agl is built on a guess (0 or the last tile),
      // so say the height above sea level and that the ground is unknown, as the core's readout does (TF20; unknown is never zero)
      var gk = typeof P.groundKnown !== 'function' || P.groundKnown(c.lat, c.lon);
      st.textContent = 'You are at ' + fmtLL(c.lat, c.lon) + (gr ? ' · ' + gr : '') + ' · ' +
        (gk ? fh(c.agl) + ' above ground.' : 'about ' + fh(c.alt) + ' above sea level; ground height unknown (terrain not loaded here).');
    });
    renderRecent();
  }
  function resultButton(r, i, onPick) {
    var li = el('li'), btn = el('button', { type: 'button', class: 'p-goto-res' });
    btn.appendChild(el('b', null, r.label || fmtLL(r.lat, r.lon)));
    if (r.sublabel) btn.appendChild(el('span', null, r.sublabel));
    btn.appendChild(el('small', null, (r.provider || '') + ' · ' + fmtLL(r.lat, r.lon)));
    btn.addEventListener('click', function () { onPick(r); });
    li.appendChild(btn); return li;
  }
  function renderRecent() {
    if (!ui.rh) return;
    ui.rh.textContent = '';
    var a = recent(); if (!a.length) return;
    var h = el('p', { class: 'p-goto-cap' }, 'RECENT (kept in this browser only)');
    var clr = el('button', { type: 'button', class: 'pbtn p-goto-clear' }, 'Clear');
    clr.addEventListener('click', function () { try { localStorage.removeItem(RKEY); } catch (e) {} renderRecent(); });
    var top = el('div', { class: 'p-goto-row' }); top.appendChild(h); top.appendChild(clr);
    var ol = el('ol', { class: 'p-goto-results' });
    a.forEach(function (r, i) { ol.appendChild(resultButton(r, i, pick)); });
    ui.rh.appendChild(top); ui.rh.appendChild(ol);
  }
  function pick(r) { P.closePanel(); go(r).then(function () { renderRecent(); }); renderRecent(); }
  var seq = 0;
  function run(text) {
    var my = ++seq;
    ui.st.textContent = 'Searching…'; ui.list.textContent = '';
    return search(text).then(function (o) {
      if (my !== seq) return o;
      ui.list.textContent = '';
      if (o.direct && o.results.length) { ui.st.textContent = 'Flying to ' + o.results[0].label + '.'; pick(o.results[0]); return o; }
      o.results.forEach(function (r, i) { ui.list.appendChild(resultButton(r, i, pick)); });
      ui.st.textContent = (o.results.length ? o.results.length + ' result' + (o.results.length > 1 ? 's' : '') + '. ' : '') + (o.msg || '');
      if (o.results.length === 1 && (o.results[0].kind === 'postcode')) pick(o.results[0]);
      return o;
    }, function (e) { if (my === seq) ui.st.textContent = 'Search failed (' + (e && e.message || e) + ').'; });
  }
  function openSearch() { P.openPanel('goto'); setTimeout(function () { if (ui.q) { ui.q.focus(); ui.q.select(); } }, 30); }

  // ---------------------------------------------------------------- tap-to-fly
  var chip = null, chipTimer = 0, tapAt = null;
  function hideChip() { clearTimeout(chipTimer); P.hud('bottom:goto', null); chip = null; P.removeLayer('goto-mark'); }
  function onTap(t) {
    if (!t || !isFinite(t.lat) || !isFinite(t.lon)) return;
    var now = Date.now();
    if (tapAt && now - tapAt.t < 450 && Math.hypot(t.sx - tapAt.sx, t.sy - tapAt.sy) < 30) { tapAt = null; hideChip(); go({ lat: tapAt0.lat, lon: tapAt0.lon, label: 'Tapped point', provider: 'tap on the ground' }); return; }
    tapAt = { t: now, sx: t.sx, sy: t.sy }; tapAt0 = { lat: t.lat, lon: t.lon };
    var gr = refOf(t.lat, t.lon, 8), d = P.camLL ? P.dist(P.camLL().lat, P.camLL().lon, t.lat, t.lon) : 0;
    var slot = P.hud('bottom:goto', '<div class="p-goto-chip"><span class="p-goto-chipt">' + P.esc(fmtLL(t.lat, t.lon)) + (gr ? '<br>' + P.esc(gr) : '') + ' · ' + P.esc(d < 1000 ? Math.round(d) + ' m' : (d / 1000).toFixed(1) + ' km') + '</span>'
      + '<button type="button" class="pbtn p-goto-fly">Fly here</button><button type="button" class="pbtn p-goto-x" aria-label="Dismiss">×</button></div>');
    if (!slot) return;
    var fb = slot.querySelector('.p-goto-fly'), xb = slot.querySelector('.p-goto-x');
    var target = { lat: t.lat, lon: t.lon, label: 'Tapped point', provider: 'tap on the ground' };
    if (fb) fb.addEventListener('click', function () { hideChip(); go(target); });
    if (xb) xb.addEventListener('click', hideChip);
    mark(t.lat, t.lon);
    clearTimeout(chipTimer); chipTimer = setTimeout(hideChip, 6000);
  }
  var tapAt0 = null;
  function mark(lat, lon) {
    var t0 = performance.now();
    P.removeLayer('goto-mark');
    P.addLayer({ id: 'goto-mark', title: 'Tapped point', order: 90, visible: true, draw: function (g, v, now) {
      var p = v.project(lat, lon, null); if (!p) return;
      var u = REDUCED ? 0.5 : ((now - t0) % 1200) / 1200;
      g.save(); g.strokeStyle = '#00ffff'; g.lineWidth = 2; g.globalAlpha = 1 - u * 0.8;
      g.beginPath(); g.arc(p.x, p.y, 6 + u * 22, 0, Math.PI * 2); g.stroke();
      g.globalAlpha = 1; g.fillStyle = '#00ffff'; g.beginPath(); g.arc(p.x, p.y, 3, 0, Math.PI * 2); g.fill(); g.restore();
    } });
  }

  // ---------------------------------------------------------------- overview map picker (OSM raster tiles)
  var OSM = 'https://tile.openstreetmap.org/', ov = null;
  function lon2x(lon, z) { return (lon + 180) / 360 * 256 * Math.pow(2, z); }
  function lat2y(lat, z) { var r = lat * RAD; return (1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * 256 * Math.pow(2, z); }
  function x2lon(x, z) { return x / (256 * Math.pow(2, z)) * 360 - 180; }
  function y2lat(y, z) { var n = Math.PI - 2 * Math.PI * y / (256 * Math.pow(2, z)); return Math.atan(Math.sinh(n)) / RAD; }
  P.goto.tileMaths = { lon2x: lon2x, lat2y: lat2y, x2lon: x2lon, y2lat: y2lat };
  function openOverview() {
    if (ov) { ov.root.hidden = false; centreOnCam(); draw(); ov.root.focus(); return; }
    var root = el('div', { class: 'p-goto-ov', role: 'dialog', 'aria-modal': 'true', 'aria-label': 'Overview map: tap a point to fly there', tabindex: '-1' });
    var tiles = el('div', { class: 'p-goto-tiles' });
    var cross = el('div', { class: 'p-goto-cross', 'aria-hidden': 'true' });
    var me = el('div', { class: 'p-goto-me', 'aria-hidden': 'true', title: 'You' });
    var pin = el('div', { class: 'p-goto-pin', 'aria-hidden': 'true' }); pin.hidden = true;
    var bar = el('div', { class: 'p-goto-ovbar' });
    var close = el('button', { type: 'button', class: 'pbtn p-goto-ovclose', 'aria-label': 'Close overview map' }, '× Close');
    var zin = el('button', { type: 'button', class: 'pbtn', 'aria-label': 'Zoom in' }, '+');
    var zout = el('button', { type: 'button', class: 'pbtn', 'aria-label': 'Zoom out' }, '−');
    bar.appendChild(close); bar.appendChild(zout); bar.appendChild(zin);
    var info = el('div', { class: 'p-goto-ovinfo' });
    var txt = el('p', { class: 'p-goto-ovtxt', 'aria-live': 'polite' }, 'Tap the map to choose a point, or drag to pan.');
    var fly = el('button', { type: 'button', class: 'pbtn p-goto-ovfly' }, 'Fly here'); fly.disabled = true;
    info.appendChild(txt); info.appendChild(fly);
    var attr = el('p', { class: 'p-goto-attr' });
    attr.appendChild(D.createTextNode('© ')); var al = el('a', { href: 'https://www.openstreetmap.org/copyright', target: '_blank', rel: 'noopener' }, 'OpenStreetMap contributors'); attr.appendChild(al);
    root.appendChild(tiles); root.appendChild(me); root.appendChild(pin); root.appendChild(cross); root.appendChild(bar); root.appendChild(info); root.appendChild(attr);
    D.body.appendChild(root);
    ov = { root: root, tiles: tiles, me: me, pin: pin, txt: txt, fly: fly, z: 7, cx: 0, cy: 0, sel: null, imgs: {}, opener: D.activeElement };
    centreOnCam();
    close.addEventListener('click', closeOverview);
    zin.addEventListener('click', function () { zoomBy(1); });
    zout.addEventListener('click', function () { zoomBy(-1); });
    fly.addEventListener('click', function () { if (!ov.sel) return; var s = ov.sel; closeOverview(); go({ lat: s.lat, lon: s.lon, label: 'Picked on map', provider: 'overview map pick' }); });
    // pointer: drag pans, a still tap picks, two fingers zoom
    var pts = {}, startD = 0, startZ = 0, moved = false, down = null;
    tiles.addEventListener('pointerdown', function (e) { pts[e.pointerId] = [e.clientX, e.clientY]; tiles.setPointerCapture(e.pointerId); var k = Object.keys(pts);
      if (k.length === 1) { down = [e.clientX, e.clientY]; moved = false; } else if (k.length === 2) { startD = Math.hypot(pts[k[0]][0] - pts[k[1]][0], pts[k[0]][1] - pts[k[1]][1]); startZ = ov.z; moved = true; } e.preventDefault(); });
    tiles.addEventListener('pointermove', function (e) { if (!pts[e.pointerId]) return; var prev = pts[e.pointerId]; pts[e.pointerId] = [e.clientX, e.clientY]; var k = Object.keys(pts);
      if (k.length === 1) { if (down && Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 6) moved = true; if (moved) { ov.cx -= e.clientX - prev[0]; ov.cy -= e.clientY - prev[1]; draw(); } }
      else if (k.length === 2 && startD) { var d = Math.hypot(pts[k[0]][0] - pts[k[1]][0], pts[k[0]][1] - pts[k[1]][1]); var nz = Math.round(startZ + Math.log2(d / startD)); if (nz !== ov.z) setZoom(nz); } });
    var up = function (e) { var was = pts[e.pointerId]; delete pts[e.pointerId]; if (!Object.keys(pts).length) { startD = 0; if (!moved && was) selectAt(e.clientX, e.clientY); down = null; } };
    tiles.addEventListener('pointerup', up); tiles.addEventListener('pointercancel', function (e) { delete pts[e.pointerId]; });
    tiles.addEventListener('wheel', function (e) { e.preventDefault(); zoomBy(e.deltaY < 0 ? 1 : -1); }, { passive: false });
    root.addEventListener('keydown', function (e) {
      var k = e.key, step = 80;
      if (k === 'Escape') { e.preventDefault(); closeOverview(); return; }
      if (e.target && e.target.tagName === 'BUTTON' && (k === 'Enter' || k === ' ')) return;
      if (k === 'ArrowLeft') ov.cx -= step; else if (k === 'ArrowRight') ov.cx += step; else if (k === 'ArrowUp') ov.cy -= step; else if (k === 'ArrowDown') ov.cy += step;
      else if (k === '+' || k === '=') { zoomBy(1); e.preventDefault(); return; } else if (k === '-') { zoomBy(-1); e.preventDefault(); return; }
      else if (k === 'Enter') { var r = root.getBoundingClientRect(); selectAt(r.left + r.width / 2, r.top + r.height / 2); if (ov.sel) fly.click(); e.preventDefault(); return; }
      else if (k === 'Tab') { trap(e, root); return; } else return;
      e.preventDefault(); draw();
    });
    W.addEventListener('resize', function () { if (ov && !ov.root.hidden) draw(); });
    draw(); root.focus();
  }
  function trap(e, root) {
    var f = Array.prototype.filter.call(root.querySelectorAll('button:not([disabled]), a[href], [tabindex="-1"]'), function (x) { return x.offsetParent !== null || x === root; });
    if (!f.length) return; var first = f[0], last = f[f.length - 1];
    if (e.shiftKey && D.activeElement === first) { e.preventDefault(); last.focus(); } else if (!e.shiftKey && D.activeElement === last) { e.preventDefault(); first.focus(); }
  }
  function centreOnCam() { var c = P.camLL(); ov.z = c.alt > 4000 ? 8 : 11; ov.cx = lon2x(c.lon, ov.z); ov.cy = lat2y(c.lat, ov.z); }
  function setZoom(nz, ax, ay) {
    nz = Math.max(5, Math.min(17, nz)); if (nz === ov.z) return;
    var f = Math.pow(2, nz - ov.z); ov.cx *= f; ov.cy *= f; ov.z = nz; draw();
  }
  function zoomBy(d) { setZoom(ov.z + d); }
  function screenToLL(sx, sy) { var r = ov.root.getBoundingClientRect(); var x = ov.cx + (sx - r.left - r.width / 2), y = ov.cy + (sy - r.top - r.height / 2); return { lat: y2lat(y, ov.z), lon: x2lon(x, ov.z) }; }
  function llToScreen(lat, lon) { var r = ov.root.getBoundingClientRect(); return [lon2x(lon, ov.z) - ov.cx + r.width / 2, lat2y(lat, ov.z) - ov.cy + r.height / 2]; }
  function selectAt(sx, sy) {
    var ll = screenToLL(sx, sy); if (!(Math.abs(ll.lat) < 85)) return;
    ov.sel = ll; var gr = refOf(ll.lat, ll.lon, 8), c = P.camLL(), d = P.dist(c.lat, c.lon, ll.lat, ll.lon);
    ov.txt.textContent = fmtLL(ll.lat, ll.lon) + (gr ? ' · ' + gr : '') + ' · ' + (d < 1000 ? Math.round(d) + ' m' : (d / 1000).toFixed(1) + ' km') + ' away';
    ov.fly.disabled = false; draw();
  }
  function draw() {
    if (!ov) return;
    var r = ov.root.getBoundingClientRect(), w = r.width, h = r.height, z = ov.z, n = Math.pow(2, z);
    var x0 = Math.floor((ov.cx - w / 2) / 256), x1 = Math.floor((ov.cx + w / 2) / 256), y0 = Math.max(0, Math.floor((ov.cy - h / 2) / 256)), y1 = Math.min(n - 1, Math.floor((ov.cy + h / 2) / 256));
    var want = {};
    for (var ty = y0; ty <= y1; ty++) for (var tx = x0; tx <= x1; tx++) {
      var wx = ((tx % n) + n) % n, key = z + '/' + tx + '/' + ty; want[key] = 1;
      var im = ov.imgs[key];
      if (!im) { im = el('img', { class: 'p-goto-tile', alt: '', draggable: 'false', decoding: 'async' }); im.src = OSM + z + '/' + wx + '/' + ty + '.png'; ov.tiles.appendChild(im); ov.imgs[key] = im; }
      im.style.transform = 'translate(' + Math.round(tx * 256 - ov.cx + w / 2) + 'px,' + Math.round(ty * 256 - ov.cy + h / 2) + 'px)';
    }
    Object.keys(ov.imgs).forEach(function (k) { if (!want[k]) { ov.imgs[k].remove(); delete ov.imgs[k]; } });
    var c = P.camLL(), m = llToScreen(c.lat, c.lon); ov.me.style.transform = 'translate(' + Math.round(m[0]) + 'px,' + Math.round(m[1]) + 'px) rotate(' + Math.round(c.hdg || 0) + 'deg)';
    if (ov.sel) { var s = llToScreen(ov.sel.lat, ov.sel.lon); ov.pin.hidden = false; ov.pin.style.transform = 'translate(' + Math.round(s[0]) + 'px,' + Math.round(s[1]) + 'px)'; } else ov.pin.hidden = true;
  }
  function closeOverview() { if (!ov) return; ov.root.hidden = true; ov.sel = null; ov.fly.disabled = true; ov.txt.textContent = 'Tap the map to choose a point, or drag to pan.'; try { (ov.opener && ov.opener.focus) ? ov.opener.focus() : 0; } catch (e) {} }
  P.goto.openOverview = openOverview; P.goto.closeOverview = closeOverview; P.goto.go = go;

  // ---------------------------------------------------------------- live grid-ref HUD
  var hudT = 0, hudLast = '';
  function hudTick(dt, now) {
    now = now || performance.now(); if (now - hudT < 250) return; hudT = now;
    var c = P.camLL(); if (!c) return;
    var gr = refOf(c.lat, c.lon, 8), s = gr ? 'OS ' + gr : 'OS —';
    if (s !== hudLast) { hudLast = s; P.hud('status:goto', '<span class="p-goto-os" title="OS grid reference, ' + P.esc(HELMERT) + '">' + P.esc(s) + '</span>'); }
  }

  // ---------------------------------------------------------------- deep links
  function params() { var o = {}; (location.search.slice(1) + '&' + location.hash.slice(1)).split('&').forEach(function (kv) { var p = kv.split('='); if (p[0]) { try { o[p[0]] = decodeURIComponent((p[1] || '').replace(/\+/g, ' ')); } catch (e) {} } }); return o; }
  function deepLink() {
    var o = params(), t = o.ll || o.gr || o.pc || o.goto || o.q;
    if (!t) return;
    search(t).then(function (res) {
      var r = res.results && res.results[0];
      if (r) go(r); else if (res.msg) P.note('Go to "' + t + '": ' + res.msg, 6000);
    });
  }

  // ---------------------------------------------------------------- wire up
  P.ready(function () {
    // one entry point per feature (UI2 KEYMAP, DUPLICATES.md #1-#2): no HUD "Go to" / "Map" pills. Go to is its own
    // panel (listed by the command layer), and "Pick on map" (.p-goto-mapbtn) inside it opens the overview picker.
    buildPanel();
    P.on('tap', onTap);
    P.onFrame(hudTick);
    P.credit('goto', 'Go to search: postcodes.io (contains OS data © Crown copyright and database right; Royal Mail data © Royal Mail copyright and database right; ONS data, OGL v3) · Nominatim / OpenStreetMap (as GridAtlas) · overview map © OpenStreetMap contributors');
    // keys through the core keymap (M belongs to modes: cycle views); the overview picker moved from M to O
    var ovShut = function () { return !(ov && !ov.root.hidden); };
    P.key('g', 'go to', openSearch, { owner: 'goto', when: ovShut, el: '[data-p-panel="goto"], #p-tab-goto' });
    P.key('o', 'overview map', openOverview, { owner: 'goto', when: ovShut, el: '.p-goto-mapbtn' });
    deepLink();
  });
})();
