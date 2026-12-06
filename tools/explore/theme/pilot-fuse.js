/* Drone View module "fuse" (lane A5; the hand-off part of scope package WP22, which is package 1 of the design S1:
   land by link, Back to the map). Drone View's half of the join with GridAtlas, both ways at the same place.
   Nothing is copied between the two repositories; every number that both sides rely on is cited where it is used.

   OUT, to GridAtlas (no new button, nothing at rest):
     1. GO sheet, section "Go to": one row, "Open this place in GridAtlas (2D map)".
     2. The place card (a tapped point, a substation, a search result), beside "Fly here": "Open in GridAtlas (2D map)".
     Why there: GO is where travel lives, and the card is the one surface that already names a place and its coordinates.
   IN, from GridAtlas: an address in GridAtlas's own form lands here in a hover, with no flight, the place on the
     crosshair. The core reads the place (pilot.js handoffParam, B04) and asks PILOT.fuse.flyOpts() for the camera.
   BACK: this module adds no history entry and no unload listener, so the phone's Back leaves for the map at once and
     the browser can hand the map back as it was.

   The same place. The map's centre and this screen's centre are the same ground: going out, the ground at the
   crosshair, or the card's own coordinates (under the aircraft when the nose is less than 3 degrees below the horizon,
   where the crosshair is on the sky); coming in, the camera looks straight at the linked point.
   The same ground. The ground across the screen at that place is the ground across the map: range x screen width /
   focal length, focal length = 0.62 x the longer side (pilot.js resize()).

   The address, both ways, is GridAtlas's own deep-link form (gridatlas@98b5004c
   atlas/modules/202611222130-sld-without-layout.js; the navigate contract's section 4 uses the same names):
     latitude, longitude  out: 5 decimals, about 1 m (GridAtlas reads them at :6694-6695 and flies there at :6960-6961).
     zoom                 3 to 18 (:6719-6722). Out: two decimals, and GridAtlas frames it for a 393 px wide screen
                          (:6730-6731), so it names a width of ground. In: the map's own zoom, so on the same screen
                          the ground across is the same. Left out when the range is unknown: GridAtlas then opens at 12.
     repd_ref             the public REPD reference, only when it came in on the link and the visitor is still looking
                          at that place. Never looked up, never guessed. In: node=repd:<reference>, or repd_ref when
                          the link names no other node.
     project              out only: one fixed label for the card GridAtlas raises at a point with no reference (:6701);
                          without it that card is titled "Deep-linked project". Never anything the visitor typed.
     source_app           out: pilot, last, as the navigate contract's section 4 writes a hand-off link, so the map can
                          tell where the visitor came from (production GridAtlas does not read it today). In: the
                          core takes it as one of the signs of a hand-off (pilot.js handoffParam).
     alt                  in only: a camera height that Drone View itself wrote (contract section 4). It wins over zoom.
   Nothing else is sent: no heading, layers or mode (production GridAtlas reads none of them) and nothing about the
   visitor or the device. An unknown value is left out, never written as zero.

   Limits. GridAtlas takes zoom 3 to 18: closer than about 73 m of ground across (at 51.5 N) the map opens at 18.
   Above 100 km Drone View widens its own lens by up to 28 percent (pilot.js hiK), so up there the map shows that much
   less across. Both apps draw an illustrative model from public data; neither is live.

   API: PILOT.handoff (always). PILOT.fuse = { flyOpts, link } only on a core that reads the hand-off address (B04: the
   core that has PILOT.pose). pilot-hyperjump.js treats PILOT.fuse as "the reader of the shared address exists" and from
   then on writes that address after every jump, so it must not exist a moment before the reader does.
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
  var LOOK = Math.atan2(230, 800);  // a landing looks down at the angle of every other arrival: 230 m up, 800 m back (pilot.js flyTo())
  var LOOK_HIGH = 1.25;             // above TILT_FREE_M the core tips the camera down by itself, to 1.25 rad at most (pilot.js step());
  var TILT_FREE_M = 60000;          // a landing up there starts at that angle, so the place stays on the crosshair
  var RE_REPD = /^[A-Za-z0-9-]{1,40}$/;   // GridAtlas's own test of a REPD reference
  var GA_HOME = 'https://gridatlas.globalgrid2050.com/';
  var GA_LABEL = 'Place from Drone View';
  var SOURCE_APP = 'pilot';   // the navigate contract's name for Drone View in a hand-off link (NAVIGATE-CONTRACT.md section 4)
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
  // coming in: the range at which this screen shows, across, the ground a map of the same width shows at that zoom
  function rangeForZoom(zoom, lat, w, h) {
    if (!(fin(zoom) && fin(lat) && Math.abs(lat) <= 85 && w > 0 && h > 0)) return null;
    return 2 * Math.PI * R_M * Math.cos(lat * RAD) / (TILE_PX * Math.pow(2, zoom)) * LENS * Math.max(w, h);
  }
  // where the camera stands to see a place from that range: { alt, dist } for the core's flyTo, which then looks straight at it
  function lookFrom(rangeM) {
    if (!(fin(rangeM) && rangeM > 0)) return null;
    var a = rangeM * Math.sin(LOOK) > TILT_FREE_M ? LOOK_HIGH : LOOK;
    return { alt: rangeM * Math.sin(a), dist: rangeM * Math.cos(a) };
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

  // ---------------------------------------------------------------- the way in: land by link
  // What the address this page was opened with names. Anything unusable is left out, never guessed.
  function link(href) {
    var q = {}, s = String(href == null ? (P.startURL || W.location.href) : href), i = s.indexOf('?');
    if (i < 0) return null;
    s = s.slice(i + 1).split('#')[0];
    s.split('&').forEach(function (kv) {
      var j = kv.indexOf('='), k = j < 0 ? kv : kv.slice(0, j), v = j < 0 ? '' : kv.slice(j + 1);
      try { k = decodeURIComponent(k.replace(/\+/g, ' ')); v = decodeURIComponent(v.replace(/\+/g, ' ')); } catch (e) { return; }
      if (k && !(k in q)) q[k] = v;
    });
    var lat = num(q.latitude), lon = num(q.longitude);
    if (!okPlace(lat, lon)) return null;
    var zoom = num(q.zoom), alt = num(q.alt), m = /^repd:(.+)$/.exec(q.node || '');
    // The reference is the node's when the node is a REPD one, and repd_ref's only when no node names another thing: after
    // a jump the page's own address keeps repd_ref beside a new place and a new node (pilot-hyperjump.js writeUrl).
    var repd = m ? (RE_REPD.test(m[1]) ? m[1] : null) : q.node ? null : RE_REPD.test(q.repd_ref || '') ? q.repd_ref : null;
    return { lat: lat, lon: lon, zoom: zoom >= GA_ZMIN && zoom <= GA_ZMAX ? zoom : null, alt: alt > 0 && alt <= 1000000 ? alt : null,
      repd: repd, label: repd ? 'REPD ' + repd + ' (from the link)' : '' };
  }
  // The camera for a hand-off start; the core calls this with its own start options (pilot.js begin(), B04) and flies
  // to the linked point with what it gets back. No flight: the page opens in the hover, looking north as the map is drawn.
  var landed = null, settles = 0;
  function flyOpts(base) {
    var o = {}, k, L = link();
    for (k in base) if (Object.prototype.hasOwnProperty.call(base, k)) o[k] = base[k];
    if (!L) return o;
    delete o._swoop; o.instant = true; o.source = 'handoff'; o.hdg = 0;
    if (L.label) o.label = L.label;
    var s = screenSize(), v = L.alt == null && L.zoom != null && s ? lookFrom(rangeForZoom(L.zoom, L.lat, s.w, s.h)) : null;
    if (L.alt != null) o.alt = L.alt;                 // a height Drone View wrote itself: the usual look, from that height
    else if (v) { o.alt = v.alt; o.dist = v.dist; }   // a map's zoom: the same ground across the screen
    landed = { lat: L.lat, lon: L.lon, repd: L.repd, opts: o };
    return o;
  }
  // A link lands before the terrain file has arrived, so the first landing stands on sea level. When the ground at the
  // place becomes known, land once more on it, unless the visitor has moved in the meantime.
  function standOnTerrain() {
    var L = landed, c0 = cam(); if (!L || !c0 || !P.flyTo || settles >= 2) return;
    var g0 = groundAt(L.lat, L.lon), n = 0;
    var off = P.on('frame', function () {
      var c = cam();
      if (++n > 1200 || !c || Math.abs(c.lat - c0.lat) > 2e-5 || Math.abs(c.lon - c0.lon) > 2e-5 || Math.abs(c.hdg - c0.hdg) > 1 || Math.abs(c.pitch - c0.pitch) > 0.02) { off(); return; }
      if (Math.abs(groundAt(L.lat, L.lon) - g0) < 2) return;
      off(); settles++; P.flyTo(L.lat, L.lon, L.opts);
    });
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
    // the reference that came in on the link goes back out only while the visitor is still looking at that same place
    var ref = landed && landed.repd && deg5(landed.lat) === deg5(lat) && deg5(landed.lon) === deg5(lon) ? landed.repd : null;
    return home() + '?latitude=' + deg5(lat) + '&longitude=' + deg5(lon) + (z.zoom == null ? '' : '&zoom=' + z.zoom) +
      (ref ? '&repd_ref=' + encodeURIComponent(ref) : '&project=' + encodeURIComponent(GA_LABEL)) + '&source_app=' + SOURCE_APP;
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
    if (info && info.source === 'handoff') standOnTerrain();
    if (rowSet) rowSet();
  });
  P.on('panel', function (d) { if (d && d.open && mountRow() && rowSet) rowSet(); });
  P.ready(function () {
    mountRow();
    var card = D.getElementById ? D.getElementById('card') : null;
    if (card && W.MutationObserver) { new W.MutationObserver(dressCard).observe(card, { childList: true, subtree: true, characterData: true }); dressCard(); }
  });

  P.handoff = { version: '1', gridatlasURL: gridatlasURL, zoomFor: zoomFor, acrossM: acrossM, aim: aim, rangeTo: rangeTo, cardPlace: cardPlace,
    link: link, flyOpts: flyOpts, rangeForZoom: rangeForZoom, lookFrom: lookFrom, landed: function () { return landed ? { lat: landed.lat, lon: landed.lon, repd: landed.repd } : null; },
    GA_HOME: GA_HOME, GA_LABEL: GA_LABEL, SOURCE_APP: SOURCE_APP, TEXT: { row: TXT.row, sub: TXT.sub, card: TXT.card },
    NUMBERS: { lens: LENS, tilePx: TILE_PX, frameWidthPx: GA_FRAME_PX, zoomMin: GA_ZMIN, zoomMax: GA_ZMAX, sphereM: R_M, noseDownDeg: 3,
      lookRad: LOOK, lookHighRad: LOOK_HIGH, tiltFreeM: TILT_FREE_M } };
  // The switch for the hyperjump address writer: only where the core reads that address on load (B04).
  if (P.pose && !P.fuse) P.fuse = { version: '1', flyOpts: flyOpts, link: link };
})();
