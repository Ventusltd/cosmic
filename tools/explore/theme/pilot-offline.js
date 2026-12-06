/* Drone View: Make available offline (Grid Highway lane OFFLINE, HANGAR-33; owner addendum 1, 2026-12-06 14:50).
   One panel, "Offline" (a row in MORE > Tools and a row in GO), downloads what Drone View needs to fly between points
   with no connection, into Cache Storage, served by the scoped service worker sw.js (explore-code/pilot/ only):
     - app shell: this page, every script and stylesheet it loaded (exact ?v= URLs), the manifest and its icons;
     - places.json (place tour and place labels), the node graph (graph.json, when the build ships one);
     - grid layers from the GridAtlas release Drone View reads (400/275/132/66 kV lines, substations 33 kV+; substation
       names are also the labels data);
     - optionally a chosen region's terrain (AWS Terrarium z12, the tiles the core uses) and LiDAR tiles where the
       LiDAR index lists them (exact byte sizes from the index).
   Size is shown before download (measured where the server says, estimated otherwise, and labelled so), then progress,
   the last update date, and "Remove offline data" (deletes this module's caches and unregisters its worker).
   Honest status: a group or place that is not downloaded reads "unknown (not downloaded)", never zero.

   Service worker rules: registers only on https or localhost, never under automation (navigator.webdriver) unless a
   test opts in (?sw=1, or localStorage p-offline-sw = 1), never with ?sw=0, and in ?offline=1 test mode only with that
   opt-in; ?offline=1 downloads same-origin files only (the test mode never leaves this origin). It is registered only
   after the visitor asks for an offline copy (and again on later visits while that copy exists).

   API (tests, other modules): PILOT.offlinePack = { status(), plan(o), download(o), cancel(), remove(), covers(lat,lon),
   add({group, url, bytes}), swAllowed() }. (PILOT.offline stays the core's ?offline=1 flag.)
   Licence: Apache-2.0 (as the theme). */
(function () {
  'use strict';
  var W = window, D = document, P = W.PILOT;
  if (!P) return;
  if (P.module) P.module('offline', { version: '1', owner: 'HANGAR-33' });
  var esc = P.esc || function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return '&#' + c.charCodeAt(0) + ';'; }); };

  var CORE = 'pilot-offline-core-v1', TILES = 'pilot-offline-tiles-v1', META = 'p-offline-meta';
  var UNKNOWN = 'unknown (not downloaded)';
  var GA_REL = 'atlas/releases/202608300453-atlas-v9/data/';      // the release pilot-grid.js reads
  var GRID = [['400', 'grid_400kv.geojson', '400 kV lines', 1.47], ['275', 'grid_275kv.geojson', '275 kV lines', 1.02],
    ['132', 'grid_132kv.geojson', '132 kV lines', 2.84], ['66', 'grid_66kv.geojson', '66 kV lines', 0.60],
    ['subs', 'grid_substations.geojson', 'Substations 33 kV+ (and their name labels)', 1.19]];   // MB: pilot-grid.js K estimates
  var DEM = 'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png', DZ = 12, DEM_EST = 90000;
  var RADII = [0, 10, 25, 50], MAX_TILES = 400, CONC = 4;
  var GROUPS = [['shell', 'App (page, scripts, styles, icons)'], ['places', 'Places and place labels'], ['graph', 'Node graph (highway)'],
    ['grid', 'Grid layers and substation labels'], ['terrain', 'Terrain (wireframe height) in region'], ['lidar', 'LiDAR tiles in region'], ['extra', 'Other module data']];
  var q = location.search, OPT = /[?&]sw=1(&|$)/.test(q), NOSW = /[?&]sw=0(&|$)/.test(q);
  try { if (localStorage.getItem('p-offline-sw') === '1') OPT = true; } catch (e) { /* private mode */ }
  var TEST = !!P.offline;                                          // core ?offline=1
  var extras = [];
  var job = null;                                                   // { ctl, done, total, bytes }

  // ------------------------------------------------------------ helpers
  function isLocal() { return /^(localhost|127\.0\.0\.1|\[::1\])$/.test(location.hostname); }
  function swAllowed() {
    if (!('serviceWorker' in navigator)) return { ok: false, why: 'this browser has no service workers' };
    if (!(location.protocol === 'https:' || (location.protocol === 'http:' && isLocal()))) return { ok: false, why: 'needs https' };
    if (NOSW) return { ok: false, why: 'turned off (?sw=0)' };
    if (navigator.webdriver && !OPT) return { ok: false, why: 'off under automated testing' };
    if (TEST && !OPT) return { ok: false, why: 'off in offline test mode (?offline=1)' };
    if (!W.caches) return { ok: false, why: 'this browser has no Cache Storage' };
    return { ok: true, why: '' };
  }
  function meta() { try { return JSON.parse(localStorage.getItem(META) || 'null'); } catch (e) { return null; } }
  function saveMeta(m) { try { if (m) localStorage.setItem(META, JSON.stringify(m)); else localStorage.removeItem(META); } catch (e) { /* ignore */ } }
  function abs(u) { try { return new URL(u, location.href).href; } catch (e) { return null; } }
  function sameOrigin(u) { try { return new URL(u).origin === location.origin; } catch (e) { return false; } }
  function mb(b) { return b == null ? 'size unknown' : b >= 1e6 ? (b / 1e6).toFixed(1) + ' MB' : Math.max(1, Math.round(b / 1e3)) + ' KB'; }
  function when(iso) { try { var d = new Date(iso); return isNaN(d) ? UNKNOWN : d.toLocaleString(undefined, { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }); } catch (e) { return String(iso); } }
  function gaBase() {   // same rule as pilot-grid.js base(): ?ga= only for same origin or localhost
    var m = /[?&]ga=([^&#]+)/.exec(location.search);
    if (m) {
      try { var u = new URL(decodeURIComponent(m[1]), location.href);
        if (/^https?:$/.test(u.protocol) && (u.origin === location.origin || isLocal() || /^(localhost|127\.0\.0\.1)$/.test(u.hostname))) return u.href.replace(/\/?$/, '/');
      } catch (e) { /* ignore */ }
    }
    return ((P.data && P.data.GA) || 'https://ventusltd.github.io/gridatlas/') + GA_REL;
  }
  function lidarIndexURL() {
    var m = /[?&]lidar=([^&#]*)/.exec(location.search), f = m ? decodeURIComponent(m[1]) : '';
    if (f === '0') return null;
    return /^(https?:|\.|\/)/.test(f) ? abs(f) : abs('../../lidar/index.json');
  }
  function tileXY(lat, lon, z) { var n = Math.pow(2, z), r = lat * Math.PI / 180;
    return [(lon + 180) / 360 * n, (1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * n]; }
  function tilesAround(lat, lon, km, z) {   // tiles whose square overlaps the box of +-km round lat, lon (R = 6378.137 km)
    if (!(km > 0)) return [];
    var dLat = km / 6378.137 * 180 / Math.PI, dLon = dLat / Math.max(0.01, Math.cos(lat * Math.PI / 180));
    var a = tileXY(lat + dLat, lon - dLon, z), b = tileXY(lat - dLat, lon + dLon, z), out = [];
    for (var x = Math.floor(a[0]); x <= Math.floor(b[0]); x++) for (var y = Math.floor(a[1]); y <= Math.floor(b[1]); y++) out.push(z + '/' + x + '/' + y);
    return out;
  }
  function here() { try { var c = P.camLL(); return c && isFinite(c.lat) ? c : null; } catch (e) { return null; } }

  // ------------------------------------------------------------ what to download (plan)
  function shellURLs() {
    var out = [abs('index.html'), abs('places.json')], seen = {};
    Array.prototype.forEach.call(D.querySelectorAll('script[src], link[rel~="stylesheet"][href], link[rel="manifest"][href], link[rel~="icon"][href], link[rel="apple-touch-icon"][href]'), function (el) {
      var u = abs(el.getAttribute('src') || el.getAttribute('href')); if (u && sameOrigin(u)) out.push(u);
    });
    if (P.need && P.need.urls) P.need.urls().forEach(function (u) { out.push(abs(u)); });   // B14: modules fetched when first needed
    out.push(abs('sw.js'));
    return out.filter(function (u) { if (!u || seen[u]) return false; seen[u] = 1; return true; });
  }
  function manifestIcons() {
    var l = D.querySelector('link[rel="manifest"][href]'); if (!l) return Promise.resolve([]);
    var mu = abs(l.getAttribute('href'));
    return fetch(mu, { credentials: 'same-origin' }).then(function (r) { return r.ok ? r.json() : {}; }).then(function (j) {
      return (j.icons || []).map(function (i) { return abs(new URL(i.src, mu).href); }).filter(sameOrigin);
    }).catch(function () { return []; });
  }
  function graphURLs() {
    var g = P.graph, u = g && typeof g.url === 'string' && /\.json(\?|$)/.test(g.url) ? g.url : null;   // (graph.src describes its sources, not a URL)
    return u ? [abs(u)] : [abs('graph.json'), abs('pilot-graph.json')];   // whichever the build ships; a 404 is skipped
  }
  // o = {lat, lon, km, lidar}. Resolves {items:[{group,url,bytes,est,optional,skip}], bytes, estimated, region}
  function plan(o) {
    o = o || {};
    var c = here() || {}, lat = o.lat != null ? +o.lat : c.lat, lon = o.lon != null ? +o.lon : c.lon, km = +o.km || 0;
    var items = [];
    function add(group, url, est, extra) { if (!url) return; var it = { group: group, url: url, bytes: null, est: est == null ? null : est }; for (var k in extra || {}) it[k] = extra[k]; items.push(it); }
    return manifestIcons().then(function (icons) {
      var seen = {};
      shellURLs().concat(icons).forEach(function (u) {
        if (seen[u]) return; seen[u] = 1;
        add(/\/places\.json$/.test(u) ? 'places' : 'shell', u, null);
      });
      graphURLs().forEach(function (u) { add('graph', u, null, { optional: true }); });
      var gb = gaBase();
      GRID.forEach(function (g) { add('grid', gb + g[1], Math.round(g[3] * 1e6), { label: g[2] }); });
      extras.forEach(function (x) { add(x.group || 'extra', abs(x.url), x.bytes == null ? null : +x.bytes, { optional: true }); });
      var region = null;
      if (km > 0 && isFinite(lat) && isFinite(lon)) {
        region = { lat: +lat.toFixed(5), lon: +lon.toFixed(5), km: km };
        tilesAround(lat, lon, km, DZ).slice(0, MAX_TILES).forEach(function (k) {
          var p = k.split('/'); add('terrain', DEM.replace('{z}', p[0]).replace('{x}', p[1]).replace('{y}', p[2]), DEM_EST, { tile: k });
        });
      }
      if (!region || !o.lidar) return region;
      var iu = lidarIndexURL(); if (!iu || (TEST && !sameOrigin(iu))) return region;
      return fetch(iu, { mode: 'cors', credentials: 'omit' }).then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
        if (!j) return region;
        add('lidar', iu, null);
        (j.squares || []).forEach(function (s) {
          if (!s || !s.tiles || !s.tiles_url) return;
          (s.zooms || [16, 15, 14]).forEach(function (z) {
            tilesAround(lat, lon, km, z).forEach(function (k) {
              if (s.tiles[k] == null) return;
              var p = k.split('/');
              add('lidar', new URL(s.tiles_url.replace('{z}', p[0]).replace('{x}', p[1]).replace('{y}', p[2]), iu).href, +s.tiles[k] || null, { tile: k, exact: true });
            });
          });
        });
        return region;
      }).catch(function () { return region; });
    }).then(function (region) {
      items.forEach(function (it) { if (TEST && !sameOrigin(it.url)) it.skip = 'not fetched in offline test mode (?offline=1)'; });
      return sizeUp(items).then(function () {
        var b = 0, est = false, unk = 0;
        items.forEach(function (it) { if (it.skip) return; var v = it.bytes != null ? it.bytes : it.est; if (v == null) unk++; else b += v; if (it.bytes == null && it.est != null) est = true; if (it.exact && it.bytes == null) it.bytes = it.est; });
        return { items: items, bytes: b, estimated: est, unknown: unk, region: region };
      });
    });
  }
  // HEAD same-origin files for their size (cheap); others keep their published estimate
  function sizeUp(items) {
    var todo = items.filter(function (it) { return !it.skip && it.est == null && sameOrigin(it.url); });
    return Promise.all(todo.map(function (it) {
      return fetch(it.url, { method: 'HEAD', credentials: 'same-origin', cache: 'no-cache' }).then(function (r) {
        if (!r.ok) { if (it.optional) it.skip = 'not published by this build'; return; }
        var n = +r.headers.get('content-length'); if (n > 0) it.bytes = n;
      }).catch(function () { /* size stays unknown */ });
    }));
  }

  // ------------------------------------------------------------ service worker
  function register() {
    var a = swAllowed(); if (!a.ok) return Promise.resolve(null);
    return navigator.serviceWorker.register(abs('sw.js'), { scope: './' }).then(function (reg) {
      return navigator.serviceWorker.ready.then(function () { return reg; });
    }).catch(function (e) { setMsg('Service worker could not start (' + (e && e.message || e) + ').'); return null; });
  }
  function ownRegistration() {
    if (!('serviceWorker' in navigator)) return Promise.resolve(null);
    return navigator.serviceWorker.getRegistration(abs('./')).then(function (r) {
      var s = r && (r.active || r.waiting || r.installing);
      return r && s && /\/sw\.js(\?|$)/.test(s.scriptURL) && r.scope === abs('./') ? r : null;
    }).catch(function () { return null; });
  }

  // ------------------------------------------------------------ download / remove
  function download(o) {
    o = o || {};
    if (job) return Promise.reject(new Error('download already running'));
    var a = swAllowed(); if (!a.ok) return Promise.reject(new Error('Offline copy unavailable: ' + a.why));
    var ctl = W.AbortController ? new AbortController() : null;
    job = { ctl: ctl, done: 0, total: 0, bytes: 0, fail: 0 };
    render();
    try { if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(function () {}); } catch (e) { /* ignore */ }
    var m = { v: 1, groups: {}, tiles: [], region: null, bytes: 0, files: 0, shell: [] };
    GROUPS.forEach(function (g) { m.groups[g[0]] = { ok: 0, fail: 0, skip: 0, bytes: 0, n: 0 }; });
    var p = (o.plan ? Promise.resolve(o.plan) : plan(o)).then(function (pl) {
      m.region = pl.region;
      var list = pl.items.filter(function (it) { if (it.skip) { (m.groups[it.group] || m.groups.extra).skip++; return false; } return true; });
      list.forEach(function (it) { (m.groups[it.group] || m.groups.extra).n++; });
      job.total = list.length; render();
      return Promise.all([caches.open(CORE), caches.open(TILES)]).then(function (cs) {
        if (pl.region || o.km === 0) return cs[1].keys().then(function (ks) { return Promise.all(ks.map(function (k) { return cs[1].delete(k); })); }).then(function () { return cs; });
        return cs;
      }).then(function (cs) {
        var i = 0;
        function one(it) {
          var cache = it.group === 'terrain' || it.group === 'lidar' ? cs[1] : cs[0], g = m.groups[it.group] || m.groups.extra;
          var url = it.url;
          return fetch(url, sameOrigin(url) ? { credentials: 'same-origin', cache: 'no-cache', signal: ctl && ctl.signal } : { mode: 'cors', credentials: 'omit', signal: ctl && ctl.signal })
            .then(function (r) {
              if (!r.ok || r.type === 'opaque') throw new Error('HTTP ' + r.status);
              return r.clone().blob().then(function (b) {
                return cache.put(url, r).then(function () {
                  g.ok++; g.bytes += b.size; job.bytes += b.size; m.bytes += b.size; m.files++;
                  if (it.tile && it.group === 'terrain') m.tiles.push(it.tile);
                  if (it.group === 'shell') m.shell.push(url);
                });
              });
            }).catch(function (e) {
              if (ctl && ctl.signal.aborted) throw e;
              if (it.optional && /HTTP 404/.test(e && e.message)) { g.n--; g.skip++; return; }
              g.fail++; job.fail++;
            }).then(function () { job.done++; renderProgress(); });
        }
        function worker() { if (ctl && ctl.signal.aborted) return Promise.reject(new Error('cancelled')); var it = list[i++]; return it ? one(it).then(worker) : Promise.resolve(); }
        var ws = []; for (var k = 0; k < CONC; k++) ws.push(worker());
        return Promise.all(ws);
      });
    }).then(function () {
      if (!m.groups.shell.ok) throw new Error('the app files could not be saved');
      m.updated = new Date().toISOString(); saveMeta(m);
      return register().then(function (reg) {
        job = null; render();
        setMsg('Saved for offline: ' + mb(m.bytes) + ' in ' + m.files + ' files' + (sumFail(m) ? ', ' + sumFail(m) + ' could not be fetched (they stay unknown offline)' : '') + '.');
        P.emit('offline:ready', { bytes: m.bytes, files: m.files, sw: !!reg });
        return status();
      });
    }, function (e) {
      var was = job; job = null;
      var cancelled = ctl && ctl.signal.aborted;
      setMsg(cancelled ? 'Download cancelled. Anything already saved is kept until you remove it or download again.' : 'Offline download failed: ' + (e && e.message || e) + '.');
      render(); if (was && !cancelled) throw e;
      return status();
    });
    return p;
  }
  function sumFail(m) { var n = 0; Object.keys(m.groups).forEach(function (k) { n += m.groups[k].fail; }); return n; }
  function cancel() { if (job && job.ctl) job.ctl.abort(); }
  function remove() {
    cancel();
    return Promise.all([caches.delete(CORE), caches.delete(TILES)]).catch(function () {}).then(function () {
      return ownRegistration().then(function (r) { return r ? r.unregister() : false; });
    }).then(function () {
      saveMeta(null); render(); setMsg('Offline data removed. Drone View now needs a connection again.');
      P.emit('offline:removed', {}); return status();
    });
  }

  // ------------------------------------------------------------ status
  function covers(lat, lon) {
    var m = meta(); if (!m || !m.tiles || !m.tiles.length) return { terrain: UNKNOWN, cached: false };
    var t = tileXY(+lat, +lon, DZ), k = DZ + '/' + Math.floor(t[0]) + '/' + Math.floor(t[1]);
    return m.tiles.indexOf(k) >= 0 ? { terrain: 'downloaded', cached: true } : { terrain: UNKNOWN, cached: false };
  }
  function groupText(m, k) {
    var g = m && m.groups && m.groups[k];
    if (!g || (!g.ok && !g.fail)) return g && g.skip && !g.ok ? UNKNOWN + (TEST ? ' (test mode: same-origin only)' : '') : UNKNOWN;
    return mb(g.bytes) + ', ' + g.ok + ' file' + (g.ok === 1 ? '' : 's') + (g.fail ? '; ' + g.fail + ' ' + UNKNOWN : '');
  }
  function status() {
    var m = meta();
    return ownRegistration().then(function (reg) {
      var gs = {}; GROUPS.forEach(function (g) { gs[g[0]] = groupText(m, g[0]); });
      return { installed: !!m, updated: m ? m.updated : null, bytes: m ? m.bytes : null, files: m ? m.files : null, region: m ? m.region : null,
        groups: gs, sw: !!reg, controlled: !!(navigator.serviceWorker && navigator.serviceWorker.controller), online: navigator.onLine !== false,
        allowed: swAllowed(), busy: !!job };
    });
  }

  // ------------------------------------------------------------ panel
  var body = D.createElement('div'); body.className = 'p-off';
  body.innerHTML =
    '<p class="p-off-lead">Save Drone View on this device so you can fly, navigate and hyperjump between downloaded points with no connection.</p>' +
    '<dl class="p-off-st"><div><dt>Offline copy</dt><dd data-p-off-state>' + UNKNOWN + '</dd></div><div><dt>Last update</dt><dd data-p-off-when>' + UNKNOWN + '</dd></div></dl>' +
    '<fieldset class="p-off-reg"><legend>Terrain region round the view</legend><div class="p-off-radii" role="radiogroup" aria-label="Terrain region radius">' +
      RADII.map(function (r, i) { return '<label><input type="radio" name="p-off-km" value="' + r + '"' + (i === 1 ? ' checked' : '') + '> ' + (r ? r + ' km' : 'None') + '</label>'; }).join('') + '</div>' +
      '<label class="p-off-lidar"><input type="checkbox" data-p-off-lidar> Also LiDAR tiles in this region (where surveyed)</label></fieldset>' +
    '<p class="p-off-size" data-p-off-size aria-live="polite">Size: working it out…</p>' +
    '<div class="p-off-acts"><button type="button" class="p-off-btn p-off-go" data-p-off-go>Make available offline</button>' +
      '<button type="button" class="p-off-btn" data-p-off-cancel hidden>Cancel</button></div>' +
    '<progress class="p-off-prog" data-p-off-prog max="1" value="0" hidden></progress>' +
    '<p class="p-off-msg" data-p-off-msg role="status"></p>' +
    '<ul class="p-off-groups" data-p-off-groups></ul>' +
    '<button type="button" class="p-off-btn p-off-rm" data-p-off-rm hidden>Remove offline data</button>' +
    '<p class="p-off-dim">Works offline: the app, places, node graph, grid layers and labels, and terrain in the saved region. Needs a connection: satellite and street imagery, postcode and town search, news. ' +
      'Anything not downloaded shows as ' + UNKNOWN + ', never zero. Illustrative network model from public data; not live.</p>';
  P.panel('offline', body, { title: 'Offline', tab: false });
  var $ = function (s) { return body.querySelector(s); };
  var lastPlan = null, planSeq = 0;
  function setMsg(t) { $('[data-p-off-msg]').textContent = t || ''; }
  function opts() { var r = body.querySelector('input[name="p-off-km"]:checked'); return { km: r ? +r.value : 0, lidar: $('[data-p-off-lidar]').checked }; }
  function refreshSize() {
    var seq = ++planSeq, o = opts(); $('[data-p-off-size]').textContent = 'Size: working it out…';
    plan(o).then(function (pl) {
      if (seq !== planSeq) return; pl.optsKey = JSON.stringify(o); lastPlan = pl;
      var n = pl.items.filter(function (it) { return !it.skip; }).length, sk = pl.items.length - n;
      var free = '';
      var line = 'Size before download: about ' + mb(pl.bytes) + ' in ' + n + ' files' + (pl.estimated ? ' (partly estimated)' : '') +
        (pl.unknown ? '; ' + pl.unknown + ' file size' + (pl.unknown === 1 ? '' : 's') + ' unknown' : '') + (sk ? '; ' + sk + ' skipped' : '') + '.';
      $('[data-p-off-size]').textContent = line;
      if (navigator.storage && navigator.storage.estimate) navigator.storage.estimate().then(function (e) {
        if (seq !== planSeq || !e || !(e.quota > 0)) return; free = ' Space for this site: about ' + mb(e.quota - (e.usage || 0)) + ' free.';
        $('[data-p-off-size]').textContent = line + free;
      }).catch(function () {});
    }).catch(function (e) { if (seq === planSeq) $('[data-p-off-size]').textContent = 'Size: unknown (' + (e && e.message || e) + ').'; });
  }
  function renderProgress() {
    var pr = $('[data-p-off-prog]');
    if (!job) { pr.hidden = true; return; }
    pr.hidden = false; pr.max = Math.max(1, job.total); pr.value = job.done;
    setMsg('Downloading ' + job.done + ' of ' + (job.total || '…') + ' files, ' + mb(job.bytes) + (job.fail ? ', ' + job.fail + ' failed' : '') + '…');
  }
  function render() {
    var m = meta(), a = swAllowed(), go = $('[data-p-off-go]');
    $('[data-p-off-state]').textContent = m ? 'Saved: ' + mb(m.bytes) + ', ' + m.files + ' files' + (m.region ? ', terrain ' + m.region.km + ' km round ' + m.region.lat.toFixed(3) + ', ' + m.region.lon.toFixed(3) : ', no terrain region') : 'Not downloaded';
    $('[data-p-off-when]').textContent = m && m.updated ? when(m.updated) : UNKNOWN;
    go.textContent = m ? 'Update offline copy' : 'Make available offline';
    go.disabled = !!job || !a.ok; go.title = a.ok ? '' : 'Offline copy unavailable: ' + a.why;
    if (!a.ok && !job) setMsg('Offline copy unavailable here: ' + a.why + '.');
    $('[data-p-off-cancel]').hidden = !job; $('[data-p-off-rm]').hidden = !m || !!job;
    $('[data-p-off-groups]').innerHTML = GROUPS.map(function (g) {
      return '<li data-p-off-group="' + g[0] + '"><span>' + esc(g[1]) + '</span> <b>' + esc(groupText(m, g[0])) + '</b></li>'; }).join('');
    renderProgress();
  }
  body.addEventListener('change', function (e) { if (e.target.name === 'p-off-km' || e.target.hasAttribute('data-p-off-lidar')) refreshSize(); });
  body.addEventListener('click', function (e) {
    var t = e.target.closest ? e.target.closest('button') : null; if (!t) return;
    if (t.hasAttribute('data-p-off-go')) { var o = opts(); o.plan = lastPlan && lastPlan.optsKey === JSON.stringify(opts()) ? lastPlan : null; download(o).catch(function () {}); }
    else if (t.hasAttribute('data-p-off-cancel')) cancel();
    else if (t.hasAttribute('data-p-off-rm')) remove();
  });
  P.on('panel', function (d) { if (d && d.open && d.name === 'offline') { render(); refreshSize(); } });

  // a row in GO as well (MORE > Tools lists the panel on its own, built by pilot-sheet.js from PILOT.panels())
  // (works in any load order: inject.py tags untagged modules before pilot-sheet.js, so retry once the sheet exists)
  function goRow() {
    var h = D.getElementById('p-sheet-h-go'), sec = h && h.parentNode;
    if (!sec || sec.querySelector('[data-p-panel="offline"]')) return;
    var b = D.createElement('button'); b.type = 'button'; b.className = 'p-sheet-row'; b.setAttribute('data-p-panel', 'offline');
    b.innerHTML = '<span class="p-sheet-row-t">Make available offline<small>Save the app, grid, places and a terrain region to fly with no connection</small></span><i aria-hidden="true">›</i>';
    sec.appendChild(b);
  }
  goRow(); P.on('panel:add', goRow); if (P.ready) P.ready(goRow); setTimeout(goRow, 0);

  // ------------------------------------------------------------ offline behaviour
  function onArrive(info) {
    if (navigator.onLine !== false || !info) return;
    var lat = info.lat != null ? info.lat : info.node && info.node.lat, lon = info.lon != null ? info.lon : info.node && info.node.lon;
    if (lat == null || lon == null) return;
    var c = covers(lat, lon);
    if (!c.cached) P.note('Offline: terrain here is ' + UNKNOWN + '.', 5000);
  }
  P.on('arrive', onArrive);
  P.on('hyperjump:arrive', onArrive);
  W.addEventListener('offline', function () {
    var m = meta();
    P.note(m ? 'Offline: flying on the copy saved ' + when(m.updated) + '. Anything not downloaded is ' + UNKNOWN + '.' : 'Offline and nothing downloaded: data not loaded yet is ' + UNKNOWN + '.', 7000);
  });

  // later visits: keep the worker registered while a copy exists, and refresh changed app files (small) when online
  (function revisit() {
    var m = meta(); if (!m || !swAllowed().ok) return;
    register().then(function () {
      if (navigator.onLine === false || (navigator.connection && navigator.connection.saveData)) return;
      var now = shellURLs().filter(function (u) { return !/\/places\.json$/.test(u); }), had = {};
      (m.shell || []).forEach(function (u) { had[u] = 1; });
      var miss = now.filter(function (u) { return !had[u]; });
      if (!miss.length) return;
      return caches.open(CORE).then(function (c) {
        return Promise.all(miss.map(function (u) {
          return fetch(u, { credentials: 'same-origin', cache: 'no-cache' }).then(function (r) {
            if (!r.ok) return; return r.clone().blob().then(function (b) { return c.put(u, r).then(function () { m.shell.push(u); m.bytes += b.size; }); });
          }).catch(function () {});
        })).then(function () { m.shellUpdated = new Date().toISOString(); saveMeta(m); });
      });
    });
  })();

  P.offlinePack = { status: status, plan: plan, download: download, cancel: cancel, remove: remove, covers: covers, swAllowed: swAllowed,
    add: function (x) { if (x && x.url) extras.push({ group: x.group, url: x.url, bytes: x.bytes }); },
    tilesAround: tilesAround, UNKNOWN: UNKNOWN, caches: [CORE, TILES] };
  render();
})();
