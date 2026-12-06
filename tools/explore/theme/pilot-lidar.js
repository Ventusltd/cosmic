/* Pilot LiDAR reader (optional module; TRIGPOINT-62, LiDAR proof of concept for OS square TR06).
   Streams Environment Agency 1 m DTM heights, built by .github/workflows/lidar-tr06.yml as Terrarium tiles on the
   same Web-Mercator z/x/y grid as the satellite imagery, and blends them into Pilot's ground height.
   - Reads lidar/index.json (squares, zooms, every tile's measured bytes). Asks only for tiles the index lists.
   - Keeps a 3x3 ring of blocks round the camera, plus the next 2 blocks along the heading, fetched first.
   - Picks z16 (~1.5 m), z15, z14 or none (core AWS z12) by height above ground, speed and bandwidth
     (navigator.connection: 2g/slow-2g = none, saveData = z14 max, downlink caps the speed; else measured download
     speed, else 0.5 Mbps assumed).
   - Bilinear sampling across tile edges, finest loaded zoom first; feathers into AWS over the square's edge band
     and wherever LiDAR has no data (alpha 0). LRU cache of 120 decoded blocks (~31 MB) + Cache Storage if allowed.
   - Credits: "Contains Environment Agency information (c) Environment Agency and/or database right, OGL v3".
   Activation: needs the core hook PILOT.groundSource(fn) so the drape uses the heights (requested from W01 through
   CAPSTAN-41). Without the hook it stays idle and fetches nothing unless ?lidar=1. ?lidar=0 turns it off;
   ?lidar=<url of index.json> points it elsewhere. ?offline=1: never fetches. Plain script, no libraries.
   Arrival gate (Grid Highway lane ARRIVAL, TMINUS-05): gated by default (set PILOT.lidarGated = false before ready for the old
   auto-start with the core hook), so nothing streams on load; pilot-arrival.js drives it. That module asks covers(lat, lon) (index only, a few kB), then resume() + gain 0 -> 1 after its
   5 s countdown, and suspend() on every departure (queue dropped, nothing more fetched; decoded blocks stay in memory).
   ?lidar=1 still forces the old always-on behaviour. */
(function () {
  'use strict';
  if (!window.PILOT) return;
  var P = window.PILOT, W = window, D = document;
  P.module('lidar', { version: '1', owner: 'TRIGPOINT-62' });

  var CREDIT = 'Contains Environment Agency information © Environment Agency and/or database right, OGL v3';
  var MAX_TILES = 120, CONCURRENCY = 2, DEFAULT_BPS = 62500, DEFAULT_TILE_BYTES = 100000, MAX_AGL = 3000;
  var ZOOMS = [16, 15, 14], EARTH_C = 40075016.686, CACHE_NAME = 'pilot-lidar-v1';
  var q = location.search, mFlag = /[?&]lidar=([^&#]*)/.exec(q), flag = mFlag ? decodeURIComponent(mFlag[1]) : '';
  var OFF = flag === '0' || P.offline, FORCE = flag === '1' || /^(https?:|\.|\/)/.test(flag);
  var INDEX_URL = /^(https?:|\.|\/)/.test(flag) ? flag : new URL('../../lidar/index.json', location.href).href;

  // ---------- pure helpers (exported on PILOT.lidar for tests) ----------
  function tileXY(lat, lon, z) {
    var n = Math.pow(2, z), r = lat * Math.PI / 180;
    return [(lon + 180) / 360 * n, (1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * n];
  }
  function tileMetres(lat, z) { return EARTH_C * Math.cos(lat * Math.PI / 180) / Math.pow(2, z); }
  function clamp(v, a, b) { return v < a ? a : v > b ? b : v; }

  // Terrarium RGBA (Uint8ClampedArray, 256x256x4) -> Float32Array heights, NaN where alpha is 0.
  function decode(px) {
    var n = px.length >> 2, h = new Float32Array(n);
    for (var i = 0; i < n; i++) {
      var j = i << 2;
      h[i] = px[j + 3] === 0 ? NaN : px[j] * 256 + px[j + 1] + px[j + 2] / 256 - 32768;
    }
    return h;
  }

  // Which zoom to stream: 16, 15, 14, or 0 (none: core AWS terrain only).
  // o = {agl, speed, lat, bps, queue, zooms:[..], avgBytes:{z: bytes}, conn:{effectiveType, saveData}}
  // Keep-up rule (VERDICT section 3): each block crossed needs one new row of 3 blocks, so bytes per metre of travel
  // = 3 x mean block bytes / block width; half the link is kept for latency, so need = 2 x speed x bytes per metre.
  function pickZoom(o) {
    if (!o || !(o.agl < MAX_AGL)) return 0;
    var c = o.conn || {}, et = c.effectiveType;
    if (et === 'slow-2g' || et === '2g') return 0;
    var top = o.agl < 300 ? 16 : o.agl < 800 ? 15 : o.agl < 2000 ? 14 : 0;
    if (c.saveData) top = Math.min(top, 14);
    if (o.queue > 6 && o.speed > 5 && top > 14) top--;   // moving and falling behind: step down (hovering may wait)
    var bps = o.bps > 0 ? o.bps : DEFAULT_BPS, zs = o.zooms || ZOOMS;
    for (var z = top; z >= 14; z--) {
      if (zs.indexOf(z) < 0) continue;
      var bytes = (o.avgBytes && o.avgBytes[z]) || DEFAULT_TILE_BYTES;
      var need = 2 * Math.max(0, o.speed || 0) * 3 * bytes / tileMetres(o.lat || 52, z);
      if (need <= bps) return z;
    }
    return 0;
  }

  // Keys "z/x/y" to hold at zoom z: centre, then the 2 blocks ahead along hdg, then the rest of the 3x3 ring
  // (front first). has(key) filters to tiles the index lists.
  function ringFor(lat, lon, hdg, z, has) {
    var t = tileXY(lat, lon, z), cx = Math.floor(t[0]), cy = Math.floor(t[1]);
    var a = hdg * Math.PI / 180, dx = Math.sin(a), dy = -Math.cos(a), out = [], seen = {};
    function add(x, y) { var k = z + '/' + x + '/' + y; if (!seen[k] && (!has || has(k))) { seen[k] = 1; out.push(k); } }
    add(cx, cy);
    for (var s = 1; s <= 2; s++) add(Math.floor(t[0] + dx * s), Math.floor(t[1] + dy * s));
    var ring = [];
    for (var j = -1; j <= 1; j++) for (var i = -1; i <= 1; i++) if (i || j) ring.push([i, j, -(i * dx + j * dy)]);
    ring.sort(function (p, r) { return p[2] - r[2]; });
    ring.forEach(function (p) { add(cx + p[0], cy + p[1]); });
    return out;
  }

  // ---------- state ----------
  var index = null, squares = [], cache = new Map(), queue = [], active = 0, started = false, enabled = false;
  var bwSamples = 0, bwEwma = 0, lastZ = 0, want = [], usedZ = 0, stats = { fetched: 0, bytes: 0, errors: 0, cacheHits: 0 };
  var cv = null, cg = null, swCache = null, putCount = 0;
  var gain = 1, hooked = false, idxP = null;      // ARRIVAL: blend gain (0 = AWS only, 1 = full LiDAR); one hook; one index fetch

  function sqFor(lat, lon) {
    for (var i = 0; i < squares.length; i++) {
      var b = squares[i].bbox; if (lon >= b[0] && lon <= b[2] && lat >= b[1] && lat <= b[3]) return squares[i];
    }
    return null;
  }
  function sqHas(k) { for (var i = 0; i < squares.length; i++) if (squares[i].tiles[k] != null) return squares[i]; return null; }
  function urlFor(sq, k) {
    var p = k.split('/');
    return new URL(sq.tiles_url.replace('{z}', p[0]).replace('{x}', p[1]).replace('{y}', p[2]), INDEX_URL).href;
  }
  function bps() {
    var c = navigator.connection, link = c && c.downlink > 0 ? c.downlink * 125000 : 0;
    if (bwSamples >= 2) return link ? Math.min(link, bwEwma) : bwEwma;
    return link || DEFAULT_BPS;
  }

  // global pixel (gx, gy) at zoom z: number, NaN (no data) or undefined (tile not loaded)
  function px(z, gx, gy) {
    var c = cache.get(z + '/' + Math.floor(gx / 256) + '/' + Math.floor(gy / 256));
    if (!c || !c.h) return undefined;
    return c.h[(((gy % 256) + 256) % 256) * 256 + (((gx % 256) + 256) % 256)];
  }
  function sampleZ(lat, lon, z) {
    var t = tileXY(lat, lon, z), fx = t[0] * 256 - 0.5, fy = t[1] * 256 - 0.5, x0 = Math.floor(fx), y0 = Math.floor(fy);
    var c = cache.get(z + '/' + Math.floor(t[0]) + '/' + Math.floor(t[1]));
    if (!c || !c.h) return undefined;                 // containing block not loaded: try a coarser zoom
    c.t = Date.now();
    var ax = fx - x0, ay = fy - y0, s = 0, w = 0;
    var vs = [px(z, x0, y0), px(z, x0 + 1, y0), px(z, x0, y0 + 1), px(z, x0 + 1, y0 + 1)];
    var ws = [(1 - ax) * (1 - ay), ax * (1 - ay), (1 - ax) * ay, ax * ay];
    for (var i = 0; i < 4; i++) if (vs[i] === vs[i] && vs[i] !== undefined) { s += vs[i] * ws[i]; w += ws[i]; }
    return w > 1e-6 ? { h: s / w, cover: w } : NaN;
  }
  // {h, w, z}: LiDAR height, blend weight (0..1) toward LiDAR, zoom used; or null where there is no LiDAR here.
  function height(lat, lon) {
    var sq = sqFor(lat, lon); if (!sq) return null;
    for (var i = 0; i < ZOOMS.length; i++) {
      var r = sampleZ(lat, lon, ZOOMS[i]);
      if (r === undefined) continue;
      if (r !== r) return null;                       // no data at the finest loaded zoom (sea, void)
      var b = sq.bbox, f = sq.featherDeg;
      var edge = Math.min((lon - b[0]) / f[0], (b[2] - lon) / f[0], (lat - b[1]) / f[1], (b[3] - lat) / f[1]);
      return { h: r.h, w: clamp(edge, 0, 1) * clamp(r.cover, 0, 1), z: ZOOMS[i] };
    }
    return null;
  }
  function blend(lat, lon, base) {
    if (!(gain > 0)) return null;
    var r = height(lat, lon); if (!r) return null;
    base = +base || 0; return base + gain * r.w * (r.h - base);
  }

  // ---------- loading ----------
  function decodeBlob(blob) {
    if (!cv) { cv = D.createElement('canvas'); cv.width = cv.height = 256; cg = cv.getContext('2d', { willReadFrequently: true }); }
    function fromImg(img) {
      cg.clearRect(0, 0, 256, 256); cg.drawImage(img, 0, 0, 256, 256);
      if (img.close) img.close();
      return decode(cg.getImageData(0, 0, 256, 256).data);
    }
    if (W.createImageBitmap) {
      return createImageBitmap(blob, { premultiplyAlpha: 'none', colorSpaceConversion: 'none' }).then(fromImg);
    }
    return new Promise(function (res, rej) {
      var u = URL.createObjectURL(blob), im = new Image();
      im.onload = function () { URL.revokeObjectURL(u); try { res(fromImg(im)); } catch (e) { rej(e); } };
      im.onerror = function () { URL.revokeObjectURL(u); rej(new Error('decode')); };
      im.src = u;
    });
  }
  function getBlob(url) {
    var t0 = performance.now();
    function net() {
      return fetch(url, { mode: 'cors', credentials: 'omit' }).then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        var copy = swCache ? r.clone() : null;
        return r.blob().then(function (b) {
          var dt = (performance.now() - t0) / 1000;
          if (dt > 0.02 && b.size > 4000) { var s = b.size / dt; bwEwma = bwSamples ? bwEwma * 0.7 + s * 0.3 : s; bwSamples++; }
          stats.fetched++; stats.bytes += b.size;
          if (copy) swCache.put(url, copy).then(trimCache).catch(function () {});
          return b;
        });
      });
    }
    if (!swCache) return net();
    return swCache.match(url).then(function (hit) {
      if (hit) { stats.cacheHits++; return hit.blob(); }
      return net();
    }, net);
  }
  function trimCache() {
    if (++putCount % 50 || !swCache) return;
    swCache.keys().then(function (ks) { for (var i = 0; i < ks.length - 600; i++) swCache.delete(ks[i]); }).catch(function () {});
  }
  function pump() {
    while (active < CONCURRENCY && queue.length) {
      var k = queue.shift(), sq = sqHas(k);
      if (!sq || cache.has(k)) continue;
      var ent = { h: null, t: Date.now(), loading: true }; cache.set(k, ent); active++;
      (function (k, ent) {
        getBlob(urlFor(sq, k)).then(decodeBlob).then(function (h) {
          ent.h = h; ent.loading = false; ent.t = Date.now(); P.emit('lidar:tile', { key: k });
        }).catch(function () { cache.delete(k); stats.errors++; })
          .then(function () { active--; prune(); pump(); });
      })(k, ent);
    }
  }
  function prune() {
    var keep = {}; want.forEach(function (k) { keep[k] = 1; });
    var ok = []; cache.forEach(function (v, k) { if (v.h && !keep[k]) ok.push([k, v.t]); });
    var n = 0; cache.forEach(function (v) { if (v.h) n++; });
    if (n <= MAX_TILES) return;
    ok.sort(function (a, b) { return a[1] - b[1]; });
    for (var i = 0; i < ok.length && n > MAX_TILES; i++, n--) cache.delete(ok[i][0]);
  }

  function update() {
    if (!enabled || !index) return;
    var c = P.camLL(); if (!c || !isFinite(c.lat)) return;
    var sq = null;
    for (var i = 0; i < squares.length && !sq; i++) {
      var b = squares[i].bbox, m = 0.03;          // ~2-3 km margin: start loading before entering the square
      if (c.lon >= b[0] - m && c.lon <= b[2] + m && c.lat >= b[1] - m && c.lat <= b[3] + m) sq = squares[i];
    }
    if (!sq) { want = []; queue = []; usedZ = 0; setCredit(false); return; }
    var z = pickZoom({ agl: c.agl, speed: c.speed, lat: c.lat, bps: bps(), queue: queue.length + active,
                       zooms: sq.zooms, avgBytes: sq.avgBytes, conn: navigator.connection });
    lastZ = z;
    want = z ? ringFor(c.lat, c.lon, c.hdg || 0, z, function (k) { return sq.tiles[k] != null; }) : [];
    // z15/z14 parent of the centre too, so a coarser height is ready while z16 arrives
    if (z === 16) want = want.concat(ringFor(c.lat, c.lon, c.hdg || 0, 15, function (k) { return sq.tiles[k] != null; }).slice(0, 1));
    queue = want.filter(function (k) { return !cache.has(k); });
    pump();
    var r = height(c.lat, c.lon); usedZ = r ? r.z : 0;
    setCredit(!!r || cache.size > 0);
  }
  var creditOn = false;
  function setCredit(on) { if (on !== creditOn) { creditOn = on; P.credit('lidar', on ? CREDIT : null); } }

  var idxHttp = 0;
  function loadIndex() {
    if (idxP) return idxP;
    idxP = fetch(INDEX_URL, { mode: 'cors', credentials: 'omit' }).then(function (r) {
      idxHttp = r.status;   // N3: 404 = this site publishes no survey index (pilot-arrival.js says so in plain words); 0 = no answer yet
      if (!r.ok) throw new Error('HTTP ' + r.status); return r.json();
    }).then(function (j) {
      index = j;
      squares = (j.squares || []).filter(function (s) { return s && s.bbox && s.tiles && s.tiles_url; }).map(function (s) {
        var avg = {}; Object.keys(s.stats || {}).forEach(function (z) { if (s.stats[z].bytes_mean) avg[z] = s.stats[z].bytes_mean; });
        var latc = (s.bbox[1] + s.bbox[3]) / 2, fm = 1.5 * tileMetres(latc, 16);   // feather band: 1.5 z16 blocks
        return { id: s.id, bbox: s.bbox, zooms: s.zooms || ZOOMS, tiles: s.tiles, tiles_url: s.tiles_url, avgBytes: avg,
                 attribution: s.attribution || CREDIT,
                 featherDeg: [fm / (111320 * Math.cos(latc * Math.PI / 180)), fm / 110574] };
      });
      P.emit('lidar:index', { squares: squares.map(function (s) { return s.id; }) });
    });
    idxP.catch(function () { idxP = null; index = null; });   // a later call may try again
    return idxP;
  }
  function hook() {
    if (hooked) return; hooked = true;
    try { if (W.caches && W.isSecureContext) W.caches.open(CACHE_NAME).then(function (c) { swCache = c; }, function () {}); } catch (e) {}
    if (typeof P.groundSource === 'function') P.groundSource(function (lat, lon, base) { return blend(lat, lon, base); });
    P.onFrame(function () { var t = Date.now(); if (t - (start.t || 0) > 250) { start.t = t; update(); } });
  }
  // ARRIVAL gate: true = tiles listed for this point, false = none listed, null = unknown (offline, off, or no index)
  function covers(lat, lon) {
    if (OFF) return Promise.resolve(null);
    return loadIndex().then(function () { return sqFor(+lat, +lon) ? true : false; }, function () { return null; });
  }
  function resume() {
    if (OFF) return Promise.resolve(false);
    return loadIndex().then(function () { hook(); started = true; enabled = true; update(); return true; },
                            function () { enabled = false; return false; });
  }
  function suspend() {
    enabled = false; want = []; queue = []; usedZ = 0; gain = 0; setCredit(false);
    P.emit('ground:changed', { by: 'lidar' });
  }
  function setGain(g) {
    g = clamp(+g || 0, 0, 1); if (g === gain) return gain;
    gain = g; P.emit('ground:changed', { by: 'lidar' }); return gain;
  }

  function start() {
    if (started || OFF) return started;
    started = true; enabled = true; gain = 1;
    loadIndex().then(function () { hook(); update(); })
      .catch(function () { enabled = false; index = null; });   // no index (not built yet): stay quiet, AWS as before
    return true;
  }

  P.lidar = {
    CREDIT: CREDIT, tileXY: tileXY, tileMetres: tileMetres, decode: decode, pickZoom: pickZoom, ringFor: ringFor,
    height: height, blend: blend, start: start,
    covers: covers, resume: resume, suspend: suspend, gain: function (g) { return arguments.length ? setGain(g) : gain; },
    forced: FORCE, off: OFF,
    ground: function (lat, lon) {   // with the core hook PILOT.ground already includes LiDAR
      var b = P.ground(lat, lon); if (typeof P.groundSource === 'function') return b;
      var v = blend(lat, lon, b); return v == null ? b : v;
    },
    status: function () {
      var loaded = 0; cache.forEach(function (v) { if (v.h) loaded++; });
      return { enabled: enabled, hooked: typeof P.groundSource === 'function', index: INDEX_URL, indexHttp: idxHttp, gain: gain,
               squares: squares.map(function (s) { return s.id; }), zoom: lastZ, used: usedZ, want: want.slice(),
               loaded: loaded, queued: queue.length, active: active, bps: Math.round(bps()), bwSamples: bwSamples,
               fetched: stats.fetched, bytes: stats.bytes, errors: stats.errors, cacheHits: stats.cacheHits, credit: creditOn };
    },
    _cache: cache
  };

  if (!OFF && (FORCE || typeof P.groundSource === 'function')) P.ready(function () { if (FORCE || P.lidarGated === false) start(); });   // gated by default: pilot-arrival.js resumes it
})();
