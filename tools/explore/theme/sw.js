/* Drone View offline service worker (Grid Highway lane OFFLINE, HANGAR-33). Served as explore-code/pilot/sw.js and
   registered by pilot-offline.js with scope './' (explore-code/pilot/ only), so it controls Drone View pages and no
   other page of the site.

   What it does, and nothing more:
   - It never downloads anything by itself. pilot-offline.js fills the caches named pilot-offline-* when the visitor
     presses "Make available offline", and deletes them on "Remove offline data".
   - fetch: answers from those caches when a request is in them. Requests that are not in them go to the network
     unchanged. Cross-origin requests are only looked at when they are one of the pack's own sources (GridAtlas
     release data and AWS Terrarium terrain tiles); every other cross-origin request is not touched at all.
   - Freshness: files that never change under the same URL (?v= hashed app files, GridAtlas release files, terrain and
     LiDAR tiles) come from the cache first. The page itself and unversioned files (places.json, graph.json, the
     manifest) try the network first (3.5 s) and fall back to the cache, so an online visit always sees the live site.
   - Caches it does not own (the LiDAR reader's pilot-lidar-v1, anything else) are never opened or deleted.
   Licence: Apache-2.0 (as the theme). */
'use strict';
var SW_VERSION = '1';
var PREFIX = 'pilot-offline-';
var CACHES_OWNED = [PREFIX + 'core-v1', PREFIX + 'tiles-v1'];
var NET_TIMEOUT_MS = 3500;
var SCOPE = self.registration ? self.registration.scope : '';

// cross-origin sources the pack may hold (others are never intercepted)
function packCrossOrigin(u) {
  return (/\/atlas\/releases\/[^/]+\/data\/[^/]+\.(geo)?json$/.test(u.pathname)) ||
    (u.hostname === 's3.amazonaws.com' && u.pathname.indexOf('/elevation-tiles-prod/terrarium/') === 0);
}
// served cache-first: content never changes under the same URL
function immutable(u) {
  return /[?&]v=[0-9a-f]{6,}/.test(u.search) || /\/atlas\/releases\//.test(u.pathname) ||
    /\/terrarium\/\d+\/\d+\/\d+\.png$/.test(u.pathname) || /\/lidar\/.+\/\d+\/\d+\/\d+\.(png|webp)$/.test(u.pathname) || /\.png$/.test(u.pathname);
}

self.addEventListener('install', function () { self.skipWaiting(); });
self.addEventListener('activate', function (e) {
  e.waitUntil(caches.keys().then(function (ks) {
    // only old versions of this worker's own caches; never another module's
    return Promise.all(ks.filter(function (k) { return k.indexOf(PREFIX) === 0 && CACHES_OWNED.indexOf(k) < 0; })
      .map(function (k) { return caches.delete(k); }));
  }).then(function () { return self.clients.claim(); }));
});

function lookup(req, o) {
  var opts = { ignoreVary: true, ignoreSearch: !!(o && o.ignoreSearch) };
  return caches.open(CACHES_OWNED[0]).then(function (c) { return c.match(req, opts); }).then(function (hit) {
    return hit || caches.open(CACHES_OWNED[1]).then(function (c) { return c.match(req, opts); });
  });
}
function withTimeout(p, ms) {
  return new Promise(function (res, rej) {
    var t = setTimeout(function () { rej(new Error('timeout')); }, ms);
    p.then(function (r) { clearTimeout(t); res(r); }, function (e) { clearTimeout(t); rej(e); });
  });
}
function networkFirst(req, cached) {
  return withTimeout(fetch(req), NET_TIMEOUT_MS).then(function (r) {
    return (r && (r.ok || r.type === 'opaqueredirect')) ? r : (cached || r);
  }, function (e) { if (cached) return cached; throw e; });
}

self.addEventListener('fetch', function (e) {
  var req = e.request;
  if (req.method !== 'GET') return;
  var u; try { u = new URL(req.url); } catch (x) { return; }
  var same = u.origin === self.location.origin;
  if (req.mode === 'navigate') {
    if (!SCOPE || req.url.indexOf(SCOPE) !== 0) return;   // only Drone View pages
    e.respondWith(lookup(req, { ignoreSearch: true }).then(function (hit) {
      return hit || lookup(new Request(SCOPE + 'index.html'), { ignoreSearch: true });
    }).then(function (hit) { return networkFirst(req, hit); }));
    return;
  }
  if (!same && !packCrossOrigin(u)) return;               // not the pack's: untouched
  if (!/^https?:$/.test(u.protocol)) return;
  e.respondWith(lookup(req).then(function (hit) {
    if (!hit) return fetch(req);                          // not downloaded: the network, as without this worker
    return immutable(u) ? hit : networkFirst(req, hit);
  }));
});

// the page asks which version is active (tests, status line)
self.addEventListener('message', function (e) {
  var d = e.data || {};
  if (d && d.type === 'pilot-offline:ping' && e.source) e.source.postMessage({ type: 'pilot-offline:pong', version: SW_VERSION, caches: CACHES_OWNED });
});
