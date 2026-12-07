/* Drone View module "fuse" (lane A5; WP22's hand-off, package 1 of design S1): Drone View and GridAtlas joined both
   ways at the same place. Nothing is copied between the repositories; numbers both sides rely on are cited where used.
   OUT (no new button): a row in GO, "Open this place in GridAtlas (2D map)", and a link on a place card. The address is
     GridAtlas's own deep-link form (gridatlas@98b5004c atlas/modules/202611222130-sld-without-layout.js :6694-6731):
     latitude, longitude (5 dp), zoom 3..18 for the same ground across a 393 px map, repd_ref only while looking at the
     linked site, else one fixed project label (never anything typed), source_app=pilot. Unknown is left out, never 0.
   IN: a link in that form, or the contract's (node, alt), lands in a hover with the place on the crosshair: the core
     (pilot.js handoffParam, B04) asks PILOT.fuse.flyOpts() for the camera. A link naming a substation with its voltage
     (node=sub:<slug>-<kv>) lands again through PILOT.flyTo as the page comes up, so N3's arrival frames it.
   BACK: no history entry, no unload listener: the phone's Back leaves at once. Both apps draw an illustrative model
     from public data; neither is live. Full statement: NAVIGATE-CONTRACT.md section 6.1.
   API: PILOT.handoff (always); PILOT.fuse = { flyOpts, link, gridatlasURL } only on a core that reads the hand-off
   address (B04, PILOT.pose): pilot-hyperjump.js writes that address once PILOT.fuse exists.
   Licence: Apache-2.0 (Ventus Ltd). */
(function () {
  'use strict';
  if (typeof window === 'undefined' || !window.PILOT) return;
  var W = window, D = W.document, P = W.PILOT;
  P.module('fuse', { version: '1', owner: 'A5' });

  // ---------------------------------------------------------------- numbers, each with its source
  var RAD = Math.PI / 180;
  var R_M = 6378137;          // Web Mercator's sphere; pilot.js uses 111320 m per degree on it
  var TILE_PX = 512;          // MapLibre: the world is 512 CSS px wide at zoom 0
  var GA_FRAME_PX = 393;      // GridAtlas frames a link's zoom for this width
  var GA_ZMIN = 3, GA_ZMAX = 18;
  var LENS = 0.62;            // pilot.js resize(): focal px = 0.62 x the longer side
  var NOSE_DOWN = 3 * RAD;    // above this the crosshair is on the sky
  var SNAP_M = 15, SNAP_K = 0.02;   // the last target is the crosshair place within 15 m or 2 % of range
  var LOOK = Math.atan2(230, 800);  // every arrival's look: 230 m up, 800 m back (pilot.js flyTo())
  var LOOK_HIGH = 1.25, TILT_FREE_M = 60000;   // up there the core tips down to 1.25 rad itself (pilot.js step())
  var RE_REPD = /^[A-Za-z0-9-]{1,40}$/;   // GridAtlas's own test of a REPD reference
  var RE_NODE = /^[a-z]{2,8}:[^\s&#]{1,100}$/;   // a contract node id: sub:<slug>-<kv>, repd:<ref>
  var ASSET_FAR_M = 8000;           // a link naming an asset lands no farther off by zoom (N3)
  var GA_HOME = 'https://gridatlas.globalgrid2050.com/';
  var GA_LABEL = 'Place from Drone View';
  var SOURCE_APP = 'pilot';   // NAVIGATE-CONTRACT.md section 4
  var TXT = { row: 'Open this place in GridAtlas (2D map)', sub: 'The 2D map of the place at your crosshair',
    card: 'Open in GridAtlas (2D map)', none: 'Place unknown just now; try again when the view has settled' };

  function fin(v) { return typeof v === 'number' && isFinite(v); }
  function num(v) { return v === null || v === undefined || v === '' ? NaN : +v; }
  function okPlace(lat, lon) {   // (0, 0): the camera before its first flight
    return fin(lat) && fin(lon) && Math.abs(lat) <= 85 && Math.abs(lon) <= 180 && !(Math.abs(lat) < 1e-6 && Math.abs(lon) < 1e-6);
  }

  // ground across a w x h screen at a point rangeM away
  function acrossM(rangeM, w, h) { return rangeM * w / (LENS * Math.max(w, h)); }
  // the map zoom showing that ground; null when unknown
  function zoomFor(rangeM, lat, w, h) {
    if (!(fin(rangeM) && rangeM > 0 && fin(lat) && Math.abs(lat) <= 85 && w > 0 && h > 0)) return { zoom: null, limit: null };
    var z = Math.log(GA_FRAME_PX * 2 * Math.PI * R_M * Math.cos(lat * RAD) / (TILE_PX * acrossM(rangeM, w, h))) / Math.LN2;
    var limit = z > GA_ZMAX ? 'closest' : z < GA_ZMIN ? 'widest' : null;
    return { zoom: Math.round(Math.min(GA_ZMAX, Math.max(GA_ZMIN, z)) * 100) / 100, limit: limit };
  }
  // coming in: the range showing the map's ground at that zoom
  function rangeForZoom(zoom, lat, w, h) {
    if (!(fin(zoom) && fin(lat) && Math.abs(lat) <= 85 && w > 0 && h > 0)) return null;
    return 2 * Math.PI * R_M * Math.cos(lat * RAD) / (TILE_PX * Math.pow(2, zoom)) * LENS * Math.max(w, h);
  }
  // { alt, dist } for the core's flyTo, which looks straight at the place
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

  var lastTarget = null;   // where the last flight was aimed
  function cam() { var c = P.camLL ? P.camLL() : null; return c && okPlace(c.lat, c.lon) && fin(c.alt) && fin(c.agl) ? c : null; }
  function groundAt(lat, lon) { var g = P.ground ? P.ground(lat, lon) : 0; return fin(g) ? g : 0; }
  function rangeTo(lat, lon) {
    var c = cam(); if (!c || !okPlace(lat, lon) || !P.dist) return null;
    var r = Math.sqrt(Math.pow(P.dist(c.lat, c.lon, lat, lon), 2) + Math.pow(c.alt - groundAt(lat, lon), 2));
    return fin(r) && r > 0 ? r : null;
  }
  // the place at the screen centre: { lat, lon, rangeM, by: crosshair | target | under }
  function aim() {
    var c = cam(); if (!c) return null;
    var under = { lat: c.lat, lon: c.lon, rangeM: c.agl > 0 ? c.agl : null, by: 'under' };
    if (!(fin(c.pitch) && c.pitch <= -NOSE_DOWN) || !fin(c.hdg) || !P.fromLatLon || !P.toLatLon) return under;
    // the nose ray met with the ground, four steps against the terrain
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

  // ---- IN. sub:thorpe-marsh-400 -> "Thorpe Marsh 400 kV"
  function subName(id) {
    var m = /^sub:(.+)-(\d{2,3})$/.exec(id); if (!m) return '';
    return m[1].split('-').map(function (w) { return w.charAt(0).toUpperCase() + w.slice(1); }).join(' ') + ' ' + m[2] + ' kV';
  }
  // what this page's address names; anything unusable is left out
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
    var zoom = num(q.zoom), alt = num(q.alt), node = RE_NODE.test(q.node || '') ? q.node : null, m = /^repd:(.+)$/.exec(node || '');
    var kv = /^sub:.+-(\d{2,3})$/.exec(node || ''), name = String(q.project || '').replace(/\s+/g, ' ').trim().slice(0, 80);
    // a REPD node's reference, or repd_ref when no node names another thing (after a jump the address keeps repd_ref)
    var repd = m ? (RE_REPD.test(m[1]) ? m[1] : null) : q.node ? null : RE_REPD.test(q.repd_ref || '') ? q.repd_ref : null;
    return { lat: lat, lon: lon, zoom: zoom >= GA_ZMIN && zoom <= GA_ZMAX ? zoom : null, alt: alt > 0 && alt <= 1000000 ? alt : null,
      repd: repd, label: repd ? (name && !m ? name + ' (REPD ' + repd + ')' : 'REPD ' + repd + ' (from the link)') : kv ? subName(node) : '',
      node: m ? null : node, kv: kv ? +kv[1] : null };
  }
  // the camera for a hand-off start (pilot.js begin(), B04): a hover, no flight, looking north as the map is drawn
  var landed = null, settles = 0;
  function flyOpts(base) {
    var o = {}, k, L = link();
    for (k in base) if (Object.prototype.hasOwnProperty.call(base, k)) o[k] = base[k];
    if (!L) return o;
    delete o._swoop; o.instant = true; o.source = 'handoff'; o.hdg = 0;
    if (L.label) o.label = L.label;
    if (L.node || L.repd) o.id = L.node || L.repd;
    var s = screenSize(), r = L.alt == null && L.zoom != null && s ? rangeForZoom(L.zoom, L.lat, s.w, s.h) : null;
    var v = lookFrom(o.id && r > ASSET_FAR_M ? null : r);
    if (L.alt != null) o.alt = L.alt;
    else if (v) { o.alt = v.alt; o.dist = v.dist; }
    landed = { lat: L.lat, lon: L.lon, repd: L.repd, opts: o };
    // a substation with its voltage: land again through PILOT.flyTo, no heading, so N3 frames it; from 2 km back, as
    // the core stands off at most half the way (pilot.js flyTo), so N3's pose is kept exactly
    if (L.kv && L.node && P.inspect && L.alt == null) { v = lookFrom(2000 / Math.cos(LOOK)); o.alt = v.alt; o.dist = v.dist; }
    if (L.kv && L.node) P.ready(function () {
      if (!landed || !P.inspect || !P.flyTo) return;
      var f = { instant: true, source: 'handoff', label: L.label, id: L.node, kv: L.kv };
      landed.opts = f; P.flyTo(L.lat, L.lon, f);
    });
    return o;
  }
  // the first landing stands on sea level; when the terrain arrives, land on it unless the visitor has moved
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
  // gridatlasURL([{ lat, lon, rangeM, w, h, alt, node, label }]): the screen centre by default; '' when no place
  function gridatlasURL(o) {
    o = o || aim() || {};
    var lat = num(o.lat), lon = num(o.lon);
    if (!okPlace(lat, lon)) return '';
    var s = o.w > 0 && o.h > 0 ? { w: +o.w, h: +o.h } : screenSize();
    var z = s ? zoomFor(num(o.rangeM), lat, s.w, s.h) : { zoom: null };
    var ref = landed && landed.repd && deg5(landed.lat) === deg5(lat) && deg5(landed.lon) === deg5(lon) ? landed.repd : null;
    var nd = RE_NODE.test(o.node || '') ? String(o.node) : null, nr = /^repd:(.+)$/.exec(nd || '');
    if (nr) { ref = RE_REPD.test(nr[1]) ? nr[1] : null; nd = null; }
    var name = typeof o.label === 'string' ? o.label.replace(/\s+/g, ' ').trim().slice(0, 80) : '';
    var alt = fin(o.alt) && o.alt > 0 && o.alt <= 1000000 ? Math.round(o.alt) : 0;   // the contract's eye distance, when given
    return home() + '?latitude=' + deg5(lat) + '&longitude=' + deg5(lon) + (z.zoom == null ? '' : '&zoom=' + z.zoom) +
      (alt ? '&alt=' + alt : '') + (nd ? '&node=' + encodeURIComponent(nd) : '') +
      (ref ? '&repd_ref=' + encodeURIComponent(ref) : '&project=' + encodeURIComponent(name || GA_LABEL)) + '&source_app=' + SOURCE_APP;
  }
  // N3's "Map": { lat, lon, alt: metres to the asset, node }; named only by a substation's name from the data
  function fuseURL(st) {
    st = st || {};
    var t = P.inspect && P.inspect.state ? (P.inspect.state() || {}).target : null;
    var named = t && t.kind === 'substation' && t.label && deg5(t.lat) === deg5(st.lat) && deg5(t.lon) === deg5(st.lon) ? String(t.label) : '';
    return gridatlasURL({ lat: st.lat, lon: st.lon, rangeM: st.alt, alt: st.alt, node: st.node, label: named });
  }

  // ---- OUT. Worked out as the link is used; same tab, so Back returns here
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
  if (P.pose && !P.fuse) P.fuse = { version: '1', flyOpts: flyOpts, link: link, gridatlasURL: fuseURL };
})();
