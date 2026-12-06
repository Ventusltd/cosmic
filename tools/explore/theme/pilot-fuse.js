/* Drone View module "fuse" (lane A5; execution scope package WP22, the hand-off part only).
   The way out of Drone View into GridAtlas at the same place. The way back is GridAtlas's own (a preview cartridge in
   the gridatlas repository). Nothing is copied between the two repositories; each app is addressed in its own form.

   Where it lives (no new button, nothing at rest):
     1. GO sheet, section "Go to": one row, "Open this place in GridAtlas (2D map)".
     2. The place card (a tapped point, a substation, a search result), beside "Fly here": "Open in GridAtlas (2D map)".
   Why there: GO is where travel lives, and the card is the one surface that already names a place and its coordinates.

   The same place. GridAtlas centres its map on the ground at the centre of this screen (the crosshair); from a card, on
   the card's own coordinates. When the nose is less than 3 degrees below the horizon there is no ground at the crosshair,
   and the place is the ground under the aircraft.
   The same ground. The link's zoom is the one at which GridAtlas shows, across the screen, the ground this screen shows
   across at that place: range x screen width / focal length, focal length = 0.62 x the longer side (pilot.js resize()).

   The address is GridAtlas's own deep-link form (gridatlas@98b5004c atlas/modules/202611222130-sld-without-layout.js):
     latitude, longitude  5 decimals, about 1 m (read at :6694-6695; the map flies there at :6960-6961).
     zoom                 3 to 18, two decimals (:6719-6722). GridAtlas frames it for a 393 px wide screen (:6730-6731),
                          so it names a width of ground, not a device. Left out when the range is unknown: GridAtlas
                          then opens at its own default, 12.
     project              one fixed label for the card GridAtlas raises at the point (:6701); without it that card is
                          titled "Deep-linked project". Never a name, a search text or anything the visitor typed.
   Nothing else is sent: no heading, layers, node or mode (production GridAtlas reads none of them) and nothing about
   the visitor or the device. An unknown value is left out, never written as zero.

   Limits. GridAtlas takes zoom 3 to 18: closer than about 73 m of ground across (at 51.5 N) the map opens at 18.
   Above 100 km Drone View widens its own lens by up to 28 percent (pilot.js hiK), so up there the map shows that much
   less across. Both apps draw an illustrative model from public data; neither is live.

   PILOT.fuse is deliberately not defined. pilot-hyperjump.js treats it as "the reader of the shared address exists" and
   then writes that address after every jump; this module is not that reader. Its API is PILOT.handoff.
   Licence: Apache-2.0 (Ventus Ltd). */
(function () {
  'use strict';
  if (typeof window === 'undefined' || !window.PILOT) return;
  var W = window, D = W.document, P = W.PILOT;
  P.module('fuse', { version: '1', owner: 'A5' });

  // ---------------------------------------------------------------- numbers, each with its source
  var RAD = Math.PI / 180;
  var R_M = 6378137;          // the sphere of the Web Mercator map and of pilot.js's local metres (111320 m per degree)
  var TILE_PX = 512;          // MapLibre GL JS draws the world 512 CSS px wide at zoom 0 (GridAtlas loads maplibre-gl 3.6.2)
  var GA_FRAME_PX = 393;      // GridAtlas frames a link's zoom for a screen this wide
  var GA_ZMIN = 3, GA_ZMAX = 18;
  var LENS = 0.62;            // pilot.js resize(): focal length in px = 0.62 x the longer side of the canvas
  var NOSE_DOWN = 3 * RAD;    // less than this below the horizon: the crosshair is on the sky or the far distance
  var SNAP_M = 15, SNAP_K = 0.02;   // the last flight's target counts as the crosshair place within 15 m or 2 percent of range
  var GA_HOME = 'https://gridatlas.globalgrid2050.com/';
  var GA_LABEL = 'Place from Drone View';
  var TXT = { row: 'Open this place in GridAtlas (2D map)', sub: 'The 2D map of the place at your crosshair',
    card: 'Open in GridAtlas (2D map)', none: 'Place unknown just now; try again when the view has settled' };

  function fin(v) { return typeof v === 'number' && isFinite(v); }
  function num(v) { return v === null || v === undefined || v === '' ? NaN : +v; }   // +null is 0: a missing value stays missing
  function okPlace(lat, lon) {   // (0, 0) is where the camera sits before its first flight and a point GridAtlas refuses
    return fin(lat) && fin(lon) && Math.abs(lat) <= 85 && Math.abs(lon) <= 180 && !(Math.abs(lat) < 1e-6 && Math.abs(lon) < 1e-6);
  }

  // ---------------------------------------------------------------- the same ground (pure arithmetic)
  // metres of ground across the screen at a point rangeM from the camera, at the centre of a w x h canvas
  function acrossM(rangeM, w, h) { return rangeM * w / (LENS * Math.max(w, h)); }
  // the GridAtlas link zoom that shows that ground across the same screen; { zoom: null } when anything is unknown
  function zoomFor(rangeM, lat, w, h) {
    if (!(fin(rangeM) && rangeM > 0 && fin(lat) && Math.abs(lat) <= 85 && w > 0 && h > 0)) return { zoom: null, limit: null };
    var z = Math.log(GA_FRAME_PX * 2 * Math.PI * R_M * Math.cos(lat * RAD) / (TILE_PX * acrossM(rangeM, w, h))) / Math.LN2;
    var limit = z > GA_ZMAX ? 'closest' : z < GA_ZMIN ? 'widest' : null;
    return { zoom: Math.round(Math.min(GA_ZMAX, Math.max(GA_ZMIN, z)) * 100) / 100, limit: limit };
  }
  function screenSize() {
    var c = D && D.getElementById ? D.getElementById('pv') : null;
    var w = (c && c.clientWidth) || W.innerWidth, h = (c && c.clientHeight) || W.innerHeight;
    return w > 0 && h > 0 ? { w: w, h: h } : null;
  }

  // ---------------------------------------------------------------- the same place
  var lastTarget = null;   // where the last flight was aimed: the camera stops looking straight at it
  function cam() { var c = P.camLL ? P.camLL() : null; return c && okPlace(c.lat, c.lon) && fin(c.alt) && fin(c.agl) ? c : null; }
  function groundAt(lat, lon) { var g = P.ground ? P.ground(lat, lon) : 0; return fin(g) ? g : 0; }
  // straight-line distance from the camera to a place on the ground (metres), or null
  function rangeTo(lat, lon) {
    var c = cam(); if (!c || !okPlace(lat, lon) || !P.dist) return null;
    var r = Math.sqrt(Math.pow(P.dist(c.lat, c.lon, lat, lon), 2) + Math.pow(c.alt - groundAt(lat, lon), 2));
    return fin(r) && r > 0 ? r : null;
  }
  // the place at the centre of the screen now: { lat, lon, rangeM, by: 'crosshair' | 'target' | 'under' }, or null
  function aim() {
    var c = cam(); if (!c) return null;
    var under = { lat: c.lat, lon: c.lon, rangeM: c.agl > 0 ? c.agl : null, by: 'under' };
    if (!(fin(c.pitch) && c.pitch <= -NOSE_DOWN) || !fin(c.hdg) || !P.fromLatLon || !P.toLatLon) return under;
    // the nose ray met with the ground, in the core's own flat frame, stepped four times against the terrain model
    var q = P.fromLatLon(c.lat, c.lon), sy = Math.sin(c.hdg * RAD), cy = Math.cos(c.hdg * RAD), t = Math.tan(-c.pitch);
    var d = Math.max(0, c.agl) / t, ll = [c.lat, c.lon], g = c.alt - c.agl;
    for (var i = 0; i < 4; i++) {
      ll = P.toLatLon(q[0] + sy * d, q[1] + cy * d); g = groundAt(ll[0], ll[1]);
      var d2 = Math.max(0, c.alt - g) / t; if (Math.abs(d2 - d) < 0.5) { d = d2; break; } d = d2;
    }
    ll = P.toLatLon(q[0] + sy * d, q[1] + cy * d);
    if (!okPlace(ll[0], ll[1])) return under;
    var r = Math.sqrt(d * d + Math.pow(c.alt - g, 2));
    if (lastTarget && P.dist && P.dist(ll[0], ll[1], lastTarget.lat, lastTarget.lon) <= Math.max(SNAP_M, SNAP_K * r)) {
      var rt = rangeTo(lastTarget.lat, lastTarget.lon);
      if (rt) return { lat: lastTarget.lat, lon: lastTarget.lon, rangeM: rt, by: 'target' };
    }
    return { lat: ll[0], lon: ll[1], rangeM: r > 0 ? r : null, by: 'crosshair' };
  }

  // ---------------------------------------------------------------- the address
  function home() { var b = P.data && P.data.GA; return typeof b === 'string' && /^https:\/\/[a-z0-9.-]+\/$/.test(b) ? b : GA_HOME; }
  function deg5(v) { var s = (+v).toFixed(5); return /^-0\.0+$/.test(s) ? s.slice(1) : s; }
  // gridatlasURL()                             the place at the centre of the screen
  // gridatlasURL({ lat, lon, rangeM, w, h })   a given place; rangeM, w and h are optional (unknown is left out)
  // Returns '' when there is no place to name.
  function gridatlasURL(o) {
    o = o || aim() || {};
    var lat = num(o.lat), lon = num(o.lon);
    if (!okPlace(lat, lon)) return '';
    var s = o.w > 0 && o.h > 0 ? { w: +o.w, h: +o.h } : screenSize();
    var z = s ? zoomFor(num(o.rangeM), lat, s.w, s.h) : { zoom: null };
    return home() + '?latitude=' + deg5(lat) + '&longitude=' + deg5(lon) + (z.zoom == null ? '' : '&zoom=' + z.zoom) +
      '&project=' + encodeURIComponent(GA_LABEL);
  }

  // ---------------------------------------------------------------- the two places it lives
  // The address is worked out when the link is about to be used, so it is never stale; it opens in this tab, so the
  // browser's Back returns here.
  function arm(a, make) {
    var set = function () {
      var u = make();
      if (u) { a.href = u; a.removeAttribute('aria-disabled'); a.removeAttribute('title'); }
      else { a.removeAttribute('href'); a.setAttribute('aria-disabled', 'true'); a.title = TXT.none; }
    };
    ['pointerdown', 'touchstart', 'mouseenter', 'focus', 'keydown', 'contextmenu', 'click'].forEach(function (t) { a.addEventListener(t, set); });
    set(); return set;
  }
  var row = null, rowSet = null;
  function mountRow() {
    if (row && row.parentNode) return true;
    var sec = D.querySelector ? D.querySelector('section[aria-labelledby="p-sheet-h-go"]') : null;
    if (!sec) return false;
    row = D.createElement('a'); row.className = 'p-sheet-row'; row.setAttribute('data-p-fuse', 'go'); row.style.textDecoration = 'none';
    var t = D.createElement('span'); t.className = 'p-sheet-row-t'; t.textContent = TXT.row;
    var s = D.createElement('small'); s.textContent = TXT.sub; t.appendChild(s);
    var i = D.createElement('i'); i.setAttribute('aria-hidden', 'true'); i.textContent = '↗';
    row.appendChild(t); row.appendChild(i); sec.appendChild(row);
    rowSet = arm(row, function () { return gridatlasURL(); });
    return true;
  }
  function cardPlace() {   // the coordinates the card prints (pilot.js showCard: 5 decimals)
    var e = D.getElementById ? D.getElementById('c-ll') : null, m = e && /^\s*(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?)/.exec(e.textContent || '');
    return m && okPlace(+m[1], +m[2]) ? { lat: +m[1], lon: +m[2] } : null;
  }
  function dressCard() {   // only a module's card (a place somebody chose); the place tour's own card is left alone
    var x = D.getElementById ? D.getElementById('c-x') : null; if (!x) return;
    var old = x.querySelector('[data-p-fuse="card"]'), on = P.cardMode && P.cardMode() === 'ext' && !!cardPlace();
    if (!on) { if (old) { if (old.previousSibling && old.previousSibling.nodeType === 3) x.removeChild(old.previousSibling); x.removeChild(old); } return; }
    if (old) return;
    var a = D.createElement('a'); a.className = 'pbtn'; a.setAttribute('data-p-fuse', 'card'); a.textContent = TXT.card;
    x.appendChild(D.createTextNode(' ')); x.appendChild(a);
    arm(a, function () { var p = cardPlace(); return p ? gridatlasURL({ lat: p.lat, lon: p.lon, rangeM: rangeTo(p.lat, p.lon) }) : ''; });
  }

  P.on('arrive', function (info) {
    lastTarget = info && okPlace(num(info.lat), num(info.lon)) ? { lat: +info.lat, lon: +info.lon } : null;
    if (rowSet) rowSet();
  });
  P.on('panel', function (d) { if (d && d.open && mountRow() && rowSet) rowSet(); });
  P.ready(function () {
    mountRow();
    var card = D.getElementById ? D.getElementById('card') : null;
    if (card && W.MutationObserver) { new W.MutationObserver(dressCard).observe(card, { childList: true, subtree: true, characterData: true }); dressCard(); }
  });

  P.handoff = { version: '1', gridatlasURL: gridatlasURL, zoomFor: zoomFor, acrossM: acrossM, aim: aim, rangeTo: rangeTo, cardPlace: cardPlace,
    GA_HOME: GA_HOME, GA_LABEL: GA_LABEL, TEXT: { row: TXT.row, sub: TXT.sub, card: TXT.card },
    NUMBERS: { lens: LENS, tilePx: TILE_PX, frameWidthPx: GA_FRAME_PX, zoomMin: GA_ZMIN, zoomMax: GA_ZMAX, sphereM: R_M, noseDownDeg: 3 } };
})();
