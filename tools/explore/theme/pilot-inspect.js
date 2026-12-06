/* Drone View: INSPECT (FLUID-5 lane N3; owner addenda 9, 19 and 20). Arrival and inspection: hover beside the asset and
   look at it. What the owner's recordings of 6 December 2026 showed, and what this module does about each:

   1. "A sheet hides the flight it started" (recording B: GRID, Find, Abham Substation; the sheet covered 36 to 87 percent of
      the screen height for about 21 s of a 23 s flight). When a flight departs, the sheet it was started from folds away
      if it covers the crosshair or more than a quarter of the view; a card whose own Fly here started the flight folds too.
   2. "Nothing rises, the asset is small" (same take: arrival 320 m up and 900 m back, the 277 m compound about a third
      of the width). A flight to a mapped substation ends in a hover that frames it: the mapped outline's diameter spans
      at most 80 percent of the view's width and half its height, seen 32 degrees down. The diameter is the 75th centile
      for the voltage class (CFG.SIZE), measured over the 5,612 OpenStreetMap outlines that match the 5,800 points of the
      GridAtlas atlas-v9 release; a module that knows the real outline registers it with PILOT.inspect.size(fn), and a
      caller may say what it flies to (flyTo options kv: highest voltage in kV; frame: a diameter in metres, or false to
      keep its own pose). This is a camera pose, not a drawing: nothing is asserted about the site.
   3. "As See Through does": while hovering after an arrival, a drag on the view orbits the ground under the crosshair
      (on arrival that is the asset): 0.35 degrees of bearing a pixel, 0.25 degrees of tilt a pixel, the camera going the
      way the finger goes, the distance held (See Through see3d.js:323-324, kuiper-belt@2bc002f1). The tilt stays between
      8 and 83 degrees down, so the view never tips into an empty sky. A drag while moving, or with the nose on ground
      outside the inspection zone, is still the core's free look. A second finger hands over to the core's pinch.
   4. "A touch of the stick gives 228 then 470 km/h" (recording B, at the arrival). Near the asset of the last arrival the
      speed is capped so that the asset takes ten seconds to cross (3 to 12 m/s inside 1.5 diameters), easing to no cap
      at twice that distance. The cap is published as PILOT.inspect.cap() and written to PILOT.law.limit for the speed
      law (N1); on a core without the law the speed is clamped here.
   5. "The name is drawn twice", "four labels for the one place" (recordings B and C). One place, one label: the layer's
      own label of the flight target is drawn in the target colour at the asset and the beacon's copy is dropped; other
      records of the same site (the same name stem within 800 m) keep their markers and lose their repeated names.
   6. "Back to the map" (owner addendum 20: GridAtlas is the central navigation system). While inspecting, one see-through
      link under the HUD strip, "Map", opens the same place in GridAtlas in the same tab, so the phone's Back returns.
      The link is the navigate contract's hand-off (NAVIGATE-CONTRACT.md sections 4 and 6, GRIDNAV.encodeParams):
        https://gridatlas.globalgrid2050.com/?latitude=..&longitude=..&zoom=..&alt=..[&node=..][&repd_ref=..]&project=..&source_app=pilot
      zoom is the GridAtlas zoom that shows the same ground as the camera's distance to the asset.

   Events: listens 'depart', 'arrive', 'frame', 'pick'; emits 'inspect:state' { on, target, why }.
   API: PILOT.inspect = { state(), cap(), mapLink(), size(fn), config(o), leave(), _t: pure functions for tests }.
   Nothing here moves the camera by itself: the pose is the end of a flight somebody asked for, and the orbit is the
   finger. No animation, so nothing to switch off under reduced motion. No network. No new permanent control.
   Plain script, no libraries. Owner: N3. Licence: as the theme (Apache-2.0). */
(function () {
  'use strict';
  var W = window, D = document, P = W.PILOT;
  if (!P) return;
  if (!P.on || !P.flyTo || P.inspect) return;
  if (P.module) P.module('inspect', { version: '1', owner: 'N3' });

  var RAD = Math.PI / 180;
  var CFG = {
    SIZE: { 400: 356, 275: 266, 132: 137, 66: 87, 33: 59 },   // mapped outline diameter by class, metres (75th centile; medians 250/165/103/66/46)
    POINT_M: 60,            // a target with no known extent: its inspection zone is that of a 60 m site
    FILL_W: 0.8, FILL_H: 0.5, LOOK: 32 * RAD, SLANT_MIN: 70, ALT_MIN: 40,
    SNAP_M: 60,             // a flight target within 60 m of a mapped substation is that substation
    ZONE_K: 1.5, ZONE_MIN: 150, CROSS_S: 10, V_MIN: 3, V_MAX: 12, V_OUT: 80,
    ORBIT_DEG_PX: 0.35, TILT_DEG_PX: 0.25, PITCH_LO: -1.45, PITCH_HI: -8 * RAD,
    DRAG_PX: 8, HOVER_MPS: 2, R_MAX: 6000, CLEAR_M: 20, STAND_M: 20,
    ORBIT_AGL: 20000,       // above this the drag is not an orbit (from 25 km the wide view has its own hand, pilot-maphand.js)
    SAME_PX: 28, SITE_M: 800, COL: '#00ffff',
    FOLD_AREA: 0.25, FOLD_MS: 20000
  };
  var S = { t: null, on: false, plan: null, orbit: null, vf: null, lt: null, cap: Infinity, d: null, ready: false, asked: false, ptrs: {}, nptr: 0,
            stats: { folds: 0, cardFolds: 0, framed: 0, orbits: 0, merged: 0, dropped: 0 } };
  var FL = { p: null, named: false };
  function clamp(v, a, b) { return v < a ? a : v > b ? b : v; }
  function own(o, k) { return Object.prototype.hasOwnProperty.call(o, k); }
  function copy(o) { var q = {}, k; for (k in o) if (own(o, k)) q[k] = o[k]; return q; }

  // ------------------------------------------------------------ pure parts (PILOT.inspect._t, run in node by the test)
  // framePose(diameter m, view width px, view height px, focal length px) -> { slant, alt, dist, pitch }
  function framePose(diam, w, h, f) {
    var d = Math.max(10, +diam || 0), vw = w > 0 ? +w : 390, vh = h > 0 ? +h : 844, F = f > 0 ? +f : Math.max(vw, vh) * 0.62;
    var slant = Math.max(CFG.SLANT_MIN, d * F / (CFG.FILL_W * vw), d * Math.sin(CFG.LOOK) * F / (CFG.FILL_H * vh));
    var alt = Math.max(CFG.ALT_MIN, slant * Math.sin(CFG.LOOK)), dist = Math.sqrt(Math.max(1, slant * slant - alt * alt));
    return { slant: slant, alt: alt, dist: dist, pitch: -Math.atan2(alt, dist) };
  }
  // zoneOf(diameter) -> inspection zone radius round the asset, metres
  function zoneOf(diam) { return Math.max(CFG.ZONE_MIN, CFG.ZONE_K * (diam > 0 ? diam : CFG.POINT_M)); }
  // speedCap(distance from the asset m, zone radius m, diameter m) -> m/s, Infinity beyond twice the zone
  function speedCap(d, ri, diam) {
    if (!(diam > 0) || !(ri > 0) || !(d >= 0)) return Infinity;
    var vi = clamp(diam / CFG.CROSS_S, CFG.V_MIN, CFG.V_MAX);
    if (d <= ri) return vi;
    if (d >= 2 * ri) return Infinity;
    var u = (d - ri) / ri; return vi + u * u * (CFG.V_OUT - vi);
  }
  // orbitStep(state {yaw, pitch}, dx px, dy px) -> { yaw, pitch }: See Through's signs and gains
  function orbitStep(o, dx, dy) {
    return { yaw: o.yaw - dx * CFG.ORBIT_DEG_PX * RAD, pitch: clamp(o.pitch + dy * CFG.TILT_DEG_PX * RAD, CFG.PITCH_LO, CFG.PITCH_HI) };
  }
  // orbitPose(pivot [x, y, z], distance, yaw, pitch) -> camera [x, y, z] looking at the pivot along (yaw, pitch)
  function orbitPose(pv, R, yaw, pitch) {
    var cp = Math.cos(pitch);
    return [pv[0] - R * Math.sin(yaw) * cp, pv[1] - R * Math.cos(yaw) * cp, pv[2] - R * Math.sin(pitch)];
  }
  var STOP = { substation: 1, substations: 1, sub: 1, station: 1, grid: 1, gsp: 1, bsp: 1, primary: 1, supply: 1, point: 1, bulk: 1,
               switching: 1, compound: 1, kv: 1, the: 1 };
  var stems = {}, nstems = 0;
  function norm(s) { return String(s == null ? '' : s).toLowerCase().replace(/\s+/g, ' ').replace(/^ | $/g, ''); }
  // stem(name) -> the place a name belongs to: "Thorpe Marsh Substation", "Thorpe Marsh 275" and "Thorpe Marsh" all give "thorpe marsh"
  function stem(s) {
    var k = String(s == null ? '' : s), c = stems[k]; if (c != null) return c;
    var out = k.toLowerCase().replace(/[^a-z0-9]+/g, ' ').split(' ').filter(function (x) { return x && !STOP[x] && !/^\d+(kv)?$/.test(x); }).join(' ');
    if (nstems > 4000) { stems = {}; nstems = 0; }
    stems[k] = out; nstems++; return out;
  }
  // mapQuery(state {lat, lon, alt, node}, {name, repd}) -> the hand-off query string, by the shared core's own encoder
  function mapQuery(st, x) {
    var G = W.GRIDNAV; if (!G || !G.encodeParams) return '';
    var extra = {}; x = x || {};
    if (x.repd && /^[A-Za-z0-9-]{1,40}$/.test(String(x.repd))) extra.repd_ref = String(x.repd);
    extra.project = String(x.name || 'Place from Drone View').slice(0, 120);
    extra.source_app = 'pilot';
    try { return G.encodeParams(st, extra); } catch (e) { return ''; }
  }

  // ------------------------------------------------------------ what stands at a flight target
  var sizeFn = null;
  function subsData() {
    try { var l = P.layer && P.layer('grid'), a = l && l._api, B = a && a.subs ? a.subs() : null; return B && B.n > 0 && B.lat && B.lon ? B : null; }
    catch (e) { return null; }
  }
  function nearSub(lat, lon, maxM) {
    var B = subsData(); if (!B) return null;
    var kx = Math.cos(lat * RAD) * 111320, best = -1, bd = maxM * maxM;
    for (var i = 0; i < B.n; i++) {
      var dy = (B.lat[i] - lat) * 111320; if (dy > maxM || dy < -maxM) continue;
      var dx = (B.lon[i] - lon) * kx, d = dx * dx + dy * dy; if (d <= bd) { bd = d; best = i; }
    }
    if (best < 0) return null;
    var unk = !!(B.unk && B.unk[best]);
    return { i: best, lat: B.lat[best], lon: B.lon[best], kv: unk || !B.cls ? null : B.cls[best],
             name: B.named && !B.named[best] ? '' : String((B.name && B.name[best]) || ''), d: Math.sqrt(bd) };
  }
  function classOf(kv) { return kv >= 350 ? 400 : kv >= 200 ? 275 : kv >= 100 ? 132 : kv >= 50 ? 66 : 33; }
  // assetFor(lat, lon, flight options) -> { kind, kv, diam, name, index }; diam null = extent unknown (never a guess of zero)
  function assetFor(lat, lon, o) {
    o = o || {};
    var a = { kind: 'point', kv: null, diam: null, name: o.label ? String(o.label) : '', index: -1 };
    var s = nearSub(lat, lon, CFG.SNAP_M);
    if (s) { a.kind = 'substation'; a.kv = s.kv; a.index = s.i; a.diam = CFG.SIZE[s.kv] || CFG.SIZE[33]; if (!a.name) a.name = s.name; }
    // a caller that knows what stands there says so (a link that lands before the substations file is in: a hand-off with a
    // node id): o.kv is the highest voltage in kV, o.frame a diameter in metres
    else if (+o.kv > 0) { a.kind = 'substation'; a.kv = classOf(+o.kv); a.diam = CFG.SIZE[a.kv]; }
    if (typeof o.frame === 'number' && o.frame > 0 && isFinite(o.frame)) { a.diam = o.frame; a.sized = true; if (a.kind === 'point') a.kind = 'asset'; }
    if (sizeFn) {
      try { var m = +sizeFn(lat, lon, { kind: a.kind, kv: a.kv, index: a.index, id: o.id == null ? null : o.id });
        if (m > 0 && isFinite(m)) { a.diam = m; a.sized = true; if (a.kind === 'point') a.kind = 'asset'; } } catch (e) { /* a provider that throws is ignored */ }
    }
    return a;
  }
  function viewSize() {
    var cv = D.getElementById ? D.getElementById('pv') : null, v = S.vf;
    var w = (v && v.w) || (cv && cv.clientWidth) || W.innerWidth || 390, h = (v && v.h) || (cv && cv.clientHeight) || W.innerHeight || 844;
    return { w: w, h: h, f: Math.max(w, h) * 0.62 };   // the core's focal length at rest (pilot.js resize: Fbase)
  }

  // ------------------------------------------------------------ the flight seam: arrive at a pose that frames the asset
  var SKIP = { place: 1, nav: 1, overview: 1, 'overview-back': 1, inspect: 1, gps: 1 };
  function poseFor(o, a, lat, lon) {
    if (!a || !(a.diam > 0)) return null;
    if (o.raw || o.frame === false || o.beacon === false || o.pitch != null || o.hdg != null || o.dist === 0 || SKIP[String(o.source || '')]) return null;
    // a navigate leg: only its own default arrival view is replaced (the contract lets the app pick the view for the node kind)
    if (o.source === 'hyperjump' && !(+o.alt === 260 && (+o.dist === 700 || +o.dist === 350))) return null;
    var v = viewSize(), p = framePose(a.diam, v.w, v.h, v.f), q = copy(o), alt = p.alt;
    // a hop from nearby: the core stands off at most half the way (it never flies backwards), so the height makes up the
    // distance and the asset still fills the same share of the view, seen from steeper
    if (isFinite(lat) && isFinite(lon)) {
      var c = P.camLL(), near = P.dist(c.lat, c.lon, lat, lon) / 2;
      if (near > 25 && near < p.dist) alt = Math.max(CFG.ALT_MIN, Math.sqrt(p.slant * p.slant - near * near));
    }
    q.dist = Math.round(p.dist); q.alt = Math.round(alt);
    return q;
  }
  var fly0 = P.flyTo;
  function inspectFly(lat, lon, opts) {
    var o = opts || {}, la = +lat, lo = +lon, q = null, a = null;
    if (isFinite(la) && isFinite(lo)) {
      try { a = assetFor(la, lo, o); q = poseFor(o, a, la, lo); } catch (e) { q = null; }
      S.plan = { lat: la, lon: lo, label: o.label ? String(o.label) : '', source: String(o.source || ''), id: o.id == null ? null : o.id,
                 asset: a, beacon: o.beacon !== false, pose: q ? { dist: q.dist, alt: q.alt } : null };
      if (q) S.stats.framed++;
    }
    return fly0.call(P, lat, lon, q || opts);
  }
  P.flyTo = inspectFly;

  // ------------------------------------------------------------ depart: the sheet (and the card) that started the flight fold away
  function sheetCovers() {
    var el = D.getElementById('p-sheet'); if (!el || el.hidden || !el.getBoundingClientRect) return false;
    var r = el.getBoundingClientRect(), w = W.innerWidth || 1, h = W.innerHeight || 1;
    if (r.width < 2 || r.height < 2) return false;
    return (r.left <= w / 2 && r.right >= w / 2 && r.top <= h / 2 && r.bottom >= h / 2) || r.width * r.height > CFG.FOLD_AREA * w * h;
  }
  // "the sheet that starts a flight": the last touch or click was inside the sheet (a row, a button, GO in its search field;
  // a lookup may take seconds before the flight departs), or the keyboard focus is still in it. A flight started by a key,
  // by another module or by a script while a sheet happens to be open leaves it alone. The place tour's Previous and Next
  // step through a list inside the sheet and keep it (test_pilot_sheet.py expects the place name to update there).
  var touch = { t: -1e9, inSheet: false };
  function clock() { return W.performance && performance.now ? performance.now() : Date.now(); }
  if (D.addEventListener) D.addEventListener('pointerdown', function (e) {
    var el = D.getElementById('p-sheet'); touch.t = clock(); touch.inSheet = !!(el && el.contains && e && e.target && el.contains(e.target));
  }, true);
  function fromSheet() {
    var el = D.getElementById('p-sheet'), a = D.activeElement;
    return (touch.inSheet && clock() - touch.t < CFG.FOLD_MS) || !!(el && el.contains && a && a !== D.body && el.contains(a));
  }
  function foldSheet(src) {
    try {
      if (src === 'place' || !P.openPanelName || !P.openPanelName() || !P.closePanel || !fromSheet() || !sheetCovers()) return false;
      P.closePanel(); S.stats.folds++; return true;
    } catch (e) { return false; }
  }
  var CARD_SRC = { card: 1, grid: 1 };
  function foldCard(src) {
    if (!CARD_SRC[src] || !D.body || D.body.classList.contains('p-card-off')) return false;
    D.body.classList.add('p-card-off'); S.stats.cardFolds++; return true;
  }
  function samePoint(a, b) { return !!a && !!b && Math.abs(a.lat - b.lat) < 1e-6 && Math.abs(a.lon - b.lon) < 1e-6; }
  function groundAt(lat, lon) { try { return +P.ground(lat, lon) || 0; } catch (e) { return 0; } }

  P.on('depart', function (info) {
    var pl = S.plan && samePoint(S.plan, info) ? S.plan : null;
    leave('depart'); S.t = null; S.cap = Infinity; setLimit(Infinity);
    // the label target of this flight: its beacon and the layer's own label must not both name the place
    var name = pl ? pl.label || (pl.asset && pl.asset.name) || '' : '';
    S.lt = info && isFinite(info.lat) && (!pl || pl.beacon) && name ? { lat: +info.lat, lon: +info.lon, norm: norm(name), stem: stem(name), gz: 0 } : null;
    var src = String((info && info.source) || '');
    // the default opening (the first tour place, before the app is ready) is not an arrival anybody asked for; a link is
    S.asked = S.ready || src === 'url' || src === 'handoff';
    if (!S.ready) return;   // nothing can be open yet
    // R6 (I1, coordinator's ruling 21:58Z): fold only for a flight the person sees; an instant placement (a scripted jump,
    // reduced motion) has no flight to watch, so the sheet and the card stay where they are
    if (info && info.instant) return;
    foldSheet(src); foldCard(src);
  });

  // ------------------------------------------------------------ arrive: the inspection begins
  var NO_INSPECT = { nav: 1, overview: 1, 'overview-back': 1 };
  P.on('arrive', function (info) {
    if (!info || !isFinite(info.lat) || !isFinite(info.lon)) return;
    var src = String(info.source || ''), pl = S.plan && samePoint(S.plan, info) ? S.plan : null;
    if (!S.asked || NO_INSPECT[src] || (pl && !pl.beacon)) return;
    var c = P.camLL(), d0 = P.dist(c.lat, c.lon, +info.lat, +info.lon);
    if (!(d0 >= CFG.STAND_M)) return;   // straight above the point (a pose put back, a look straight down): not a hover beside anything
    var a = pl && pl.asset ? pl.asset : assetFor(+info.lat, +info.lon, { id: info.id });
    var t = { lat: +info.lat, lon: +info.lon, label: (pl && pl.label) || a.name || '', source: src, id: info.id == null ? null : info.id,
              kind: a.kind, kv: a.kv, diam: a.diam, framed: !!(pl && pl.pose) };
    t.ri = zoneOf(t.diam); t.out = Math.max(2 * t.ri, 1.6 * d0);
    S.t = t; S.on = true; S.d = d0;
    if (t.label && !S.lt) S.lt = { lat: t.lat, lon: t.lon, norm: norm(t.label), stem: stem(t.label), gz: 0 };
    // the link is shown once the arrival has stood for a tick: a stop on the way of a network jump departs again before
    // this runs, so nothing comes up and goes at each hop
    setTimeout(function () { if (S.on && S.t === t) chip(true); }, 0);
    P.emit('inspect:state', { on: true, target: publicTarget(), why: 'arrive' });
  });
  // a module that takes the camera to fly a route (PILOT.steer: SatNav, a patrol) ends the inspection and lifts the cap:
  // the inspection speed is for the pilot's own hand, not for a route that happens to start beside the asset
  if (typeof P.steer === 'function') {
    var steer0 = P.steer;
    P.steer = function (fn) {
      if (typeof fn === 'function' && S.t) { leave('steer'); S.t = null; setLimit(Infinity); }
      return steer0.apply(P, arguments);
    };
  }
  function leave(why) {
    S.orbit = null;
    if (!S.on) return;
    S.on = false; chip(false);
    P.emit('inspect:state', { on: false, target: publicTarget(), why: why || '' });
  }
  function publicTarget() {
    var t = S.t; if (!t) return null;
    return { lat: t.lat, lon: t.lon, label: t.label, kind: t.kind, kv: t.kv, diam: t.diam, zone: t.ri, source: t.source, id: t.id, framed: t.framed };
  }

  // ------------------------------------------------------------ inspection speed near the asset (N1's law reads PILOT.law.limit)
  function setLimit(cap) {
    S.cap = cap;
    if (P.law && typeof P.law === 'object') P.law.limit = cap;
    var cam = P.cam;
    if (cap < Infinity && cam && cam.speed > cap) cam.speed = cap;   // a core without the law: hold the speed at the cap
  }
  P.on('frame', function () {
    FL.p = null; FL.named = false;
    var t = S.t; if (!t) return;
    var c = P.camLL(), d = P.dist(c.lat, c.lon, t.lat, t.lon);
    S.d = d;
    if (S.on && d > t.out) leave('away');
    setLimit(t.diam > 0 ? speedCap(d, t.ri, t.diam) : Infinity);
    if (S.on && chipEl && ++chipTick % 30 === 0) chipHref();
  });

  // ------------------------------------------------------------ orbit: a drag while hovering turns the camera round what the nose is on
  function camHere() { var c = P.camLL(); return { lat: c.lat, lon: c.lon, agl: c.agl, z: P.cam.z, yaw: P.cam.yaw, pitch: P.cam.pitch }; }
  function beginOrbit(ob) {
    var c0 = ob.pose, t = S.t; if (!t || !(c0.agl <= CFG.ORBIT_AGL)) return false;
    var sp = Math.sin(c0.pitch), cp = Math.cos(c0.pitch), gz = groundAt(t.lat, t.lon);
    if (sp > -0.05) return false;                                   // looking level or up: nothing under the nose
    var R = (c0.z - gz) / -sp; if (!(R > 5) || R > CFG.R_MAX) return false;
    var q = P.fromLatLon(c0.lat, c0.lon), ll = P.toLatLon(q[0] + Math.sin(c0.yaw) * cp * R, q[1] + Math.cos(c0.yaw) * cp * R);
    if (P.dist(ll[0], ll[1], t.lat, t.lon) > t.out) return false;     // the nose is on other ground: the core's free look stands
    ob.piv = { lat: ll[0], lon: ll[1], z: gz }; ob.R = R; ob.yaw = c0.yaw; ob.pitch = clamp(c0.pitch, CFG.PITCH_LO, CFG.PITCH_HI);
    ob.on = true; S.stats.orbits++;
    return true;
  }
  function applyOrbit(ob, st) {
    var cam = P.cam, pv = P.fromLatLon(ob.piv.lat, ob.piv.lon), pivot = [pv[0], pv[1], ob.piv.z];
    var q = orbitPose(pivot, ob.R, st.yaw, st.pitch), ll = P.toLatLon(q[0], q[1]), pitch = st.pitch;
    if (q[2] < groundAt(ll[0], ll[1]) + CFG.CLEAR_M) { pitch = ob.pitch; q = orbitPose(pivot, ob.R, st.yaw, pitch); }   // would dip into the hillside: turn only
    ob.yaw = st.yaw; ob.pitch = pitch;
    cam.x = q[0]; cam.y = q[1]; cam.z = q[2]; cam.yaw = st.yaw; cam.pitch = pitch;
  }
  // PILOT.inspect.orbit(dx, dy): the same step a drag makes, for keys, tests and other modules; false when nothing to orbit
  function orbitBy(dx, dy) {
    if (!S.on || !S.t) return false;
    var ob = { pose: camHere(), on: false };
    if (!beginOrbit(ob)) return false;
    applyOrbit(ob, orbitStep(ob, +dx || 0, +dy || 0));
    return true;
  }
  var cv = D.getElementById ? D.getElementById('pv') : null;
  if (cv && cv.addEventListener) {
    // registered after the core's own listeners on the same canvas, so each move first runs the core's look and is then
    // replaced, in the same event, by the orbit pose: the two never add up
    cv.addEventListener('pointerdown', function (e) {
      if (!S.ptrs[e.pointerId]) { S.ptrs[e.pointerId] = 1; S.nptr++; }
      if (S.nptr > 1) { S.orbit = null; return; }                    // two fingers: the pinch is the core's
      if (e.pointerType === 'mouse' && e.button !== 0) return;
      if (!S.on || !S.t || !(Math.abs(P.cam.speed) < CFG.HOVER_MPS)) return;
      S.orbit = { id: e.pointerId, x0: e.clientX, y0: e.clientY, lx: e.clientX, ly: e.clientY, on: false, pose: camHere() };
    });
    cv.addEventListener('pointermove', function (e) {
      var ob = S.orbit; if (!ob || e.pointerId !== ob.id) return;
      if (!ob.on) {
        if (Math.hypot(e.clientX - ob.x0, e.clientY - ob.y0) <= CFG.DRAG_PX) return;
        if (!S.on || !beginOrbit(ob)) { S.orbit = null; return; }
        ob.lx = e.clientX; ob.ly = e.clientY;
      }
      var st = orbitStep(ob, e.clientX - ob.lx, e.clientY - ob.ly);
      ob.lx = e.clientX; ob.ly = e.clientY;
      applyOrbit(ob, st);
    });
    var up = function (e) { if (S.ptrs[e.pointerId]) { delete S.ptrs[e.pointerId]; S.nptr = Math.max(0, S.nptr - 1); } if (S.orbit && S.orbit.id === e.pointerId) S.orbit = null; };
    cv.addEventListener('pointerup', up); cv.addEventListener('pointercancel', up);
  }
  W.addEventListener('blur', function () { S.ptrs = {}; S.nptr = 0; S.orbit = null; });

  // ------------------------------------------------------------ one place, one label
  // the target's screen place each frame, before any other layer queues a label
  if (P.addLayer) P.addLayer({ id: 'inspect', title: 'Inspection (no drawing)', order: 1, wide: true, draw: function (g, v) {
    S.vf = { w: v.w, h: v.h, f: v.f };
    var lt = S.lt; FL.p = null; FL.named = false;
    if (!lt) return;
    lt.gz = groundAt(lt.lat, lt.lon);
    FL.p = v.project(lt.lat, lt.lon, null);
  } });
  function groundDist(x, y, lt) {   // metres on the ground between the target and the point a pixel shows
    var v = S.vf, cam = P.cam; if (!v || !(v.f > 0)) return null;
    var sy = Math.sin(cam.yaw), cy = Math.cos(cam.yaw), sp = Math.sin(cam.pitch), cp = Math.cos(cam.pitch);
    var a = (x - v.w / 2) / v.f, c = (v.h / 2 - y) / v.f;
    var dx = cy * a - sy * sp * c + sy * cp, dy = -sy * a - cy * sp * c + cy * cp, dz = cp * c + sp;
    if (dz >= -1e-4) return null;
    var t = (lt.gz - cam.z) / dz; if (!(t > 0)) return null;
    var q = P.fromLatLon(lt.lat, lt.lon);
    return Math.hypot(cam.x + dx * t - q[0], cam.y + dy * t - q[1]);
  }
  // one answer per label text per target: the placer asks about every label on every frame
  var memo = Object.create(null), memoFor = null, memoN = 0;
  function sameName(text, lt) {
    if (memoFor !== lt) { memo = Object.create(null); memoFor = lt; memoN = 0; }
    var v = memo[text];
    if (v === undefined) { var st = stem(text); v = norm(text) === lt.norm || (!!st && st === lt.stem); if (memoN < 4000) { memo[text] = v; memoN++; } }
    return v;
  }
  // relabel -> null (leave the label as it is) | false (drop it) | options to draw it with
  function relabel(t, x, y, o) {
    var lt = S.lt; if (!lt || !FL.p || !lt.norm) return null;
    if (o && o.group === 'beacon') return FL.named ? false : null;
    if (!sameName(String(t == null ? '' : t), lt)) return null;
    if (Math.hypot(x - FL.p.x, y - FL.p.y) <= CFG.SAME_PX) {
      if (FL.named) { S.stats.dropped++; return false; }
      FL.named = true; S.stats.merged++;
      var q = copy(o || {}); q.pri = 100; q.color = CFG.COL; q.weight = 700; q.max = Math.max(+q.max || 0, 40);
      return q;
    }
    var gd = groundDist(x, y, lt);
    if (gd != null && gd <= CFG.SITE_M) { S.stats.dropped++; return false; }
    return null;
  }
  if (typeof P.label === 'function') {
    var label0 = P.label;
    P.label = function (t, x, y, o) {
      var r = null; try { r = relabel(t, x, y, o); } catch (e) { r = null; }
      if (r === false) return false;
      return label0.call(P, t, x, y, r || o);
    };
  }

  // ------------------------------------------------------------ back to the map (GridAtlas, the same place)
  function gaBase() { var G = W.GRIDNAV, b = (G && G.APPS && G.APPS.gridatlas) || ''; return /^https:\/\/[a-z0-9.-]+\//.test(b) ? b.replace(/\/?$/, '/') : 'https://gridatlas.globalgrid2050.com/'; }   // the contract's own address of the other app
  function nodeId(t) {
    var G = W.GRIDNAV, ok = function (s) { return !!s && !!G && !!G.isNodeId && G.isNodeId(s); };
    if (ok(t.id)) return String(t.id);
    try { var g = P.graph, id = g && typeof g.nidFor === 'function' && t.kind === 'substation' ? g.nidFor(t.lat, t.lon, t.label || null) : null; return ok(id) ? String(id) : null; }
    catch (e) { return null; }
  }
  function mapLink() {
    var t = S.t; if (!t) return '';
    var c = P.camLL(), R = Math.max(30, Math.hypot(P.dist(c.lat, c.lon, t.lat, t.lon), Math.max(0, P.cam.z - groundAt(t.lat, t.lon))));
    var st = { lat: t.lat, lon: t.lon, alt: R }, id = nodeId(t); if (id) st.node = id;
    // one URL builder: the hand-off module's when it is loaded (pilot-fuse.js, PILOT.fuse.gridatlasURL), else the contract's encoder here
    if (P.fuse && typeof P.fuse.gridatlasURL === 'function') { try { var u = P.fuse.gridatlasURL(st); if (u) return String(u); } catch (e) { /* fall through */ } }
    var q = mapQuery(st, { name: t.label, repd: t.source === 'repd' ? t.id : null });
    return q ? gaBase() + '?' + q : '';
  }
  var chipEl = null, chipTick = 0;
  function chipHref() { if (!chipEl) return; var u = mapLink(); if (u) chipEl.setAttribute('href', u); }
  function chip(on) {
    if (!P.hud || !D.createElement) return;
    if (!on) { chipEl = null; P.hud('left:inspect', null); return; }
    var u = mapLink(); if (!u) { chipEl = null; P.hud('left:inspect', null); return; }   // no shared core: no link, so no control
    var a = D.createElement('a'); a.className = 'p-inspect-map'; a.textContent = '‹ Map';
    a.setAttribute('href', u); a.setAttribute('aria-label', 'Back to the map: this place in GridAtlas'); a.title = 'Back to the map: this place in GridAtlas';
    ['pointerdown', 'focus', 'mouseenter'].forEach(function (n) { a.addEventListener(n, chipHref); });
    chipEl = a; P.hud('left:inspect', a);
  }

  // ------------------------------------------------------------ the card of the asset you are hovering at offers no flight to it
  // (the buttons of that one card are hidden; the next card is drawn afresh by the core, so nothing leaks to it)
  P.on('pick', function (d) {
    var it = d && d.item, t = S.t, x = D.getElementById('c-x');
    if (!S.on || !t || !it || !x || !x.querySelectorAll || !isFinite(it.lat) || !isFinite(it.lon)) return;
    if (!(P.dist(+it.lat, +it.lon, t.lat, t.lon) <= CFG.SNAP_M)) return;
    var bs = x.querySelectorAll('[data-p-card-fly], [data-p-grid-fly], [data-p-repd-act="fly"]');
    for (var i = 0; i < bs.length; i++) { bs[i].style.display = 'none'; bs[i].setAttribute('data-p-inspect-here', ''); }
  });

  if (P.ready) P.ready(function () { S.ready = true; }); else S.ready = true;

  P.inspect = {
    state: function () { return { on: S.on, target: publicTarget(), distance: S.d, cap: S.cap, orbiting: !!(S.orbit && S.orbit.on), stats: copy(S.stats),
                                  plan: S.plan ? { lat: S.plan.lat, lon: S.plan.lon, source: S.plan.source, pose: S.plan.pose, kind: S.plan.asset ? S.plan.asset.kind : null } : null }; },
    cap: function () { return S.cap; },
    mapLink: mapLink,
    orbit: orbitBy,
    size: function (fn) { sizeFn = typeof fn === 'function' ? fn : null; return !!sizeFn; },
    config: function (o) { Object.keys(o || {}).forEach(function (k) { if (own(CFG, k) && typeof CFG[k] === 'number' && isFinite(+o[k])) CFG[k] = +o[k]; }); return copy(CFG); },
    leave: function () { leave('api'); },
    _t: { framePose: framePose, zoneOf: zoneOf, speedCap: speedCap, orbitStep: orbitStep, orbitPose: orbitPose, stem: stem, norm: norm,
          mapQuery: mapQuery, relabel: relabel, assetFor: assetFor, poseFor: poseFor, CFG: CFG, S: S, FL: FL }
  };
})();
