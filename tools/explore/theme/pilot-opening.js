/* Drone View opening (UI2 lane FIRSTSCREEN, FIRSTLIGHT-23). The first ten seconds for an infrastructure visitor.
   On a plain visit (no #at / #place / ?file / #sec / route / search link), the view opens low over a substation people in
   the industry know, Thorpe Marsh (400 kV and 275 kV), and circles it slowly, with one glass caption line:
     "Thorpe Marsh substation · 400 & 275 kV · touch to fly"
   The first touch, click, key or wheel anywhere hands the controls over: the circling stops (the camera glides to a halt
   on the core's own speed easing) and the caption fades. Under prefers-reduced-motion nothing moves: the view is framed on
   the substation, standing still, and the caption goes away on the first touch with no fade.
   Honest by construction: the substation, its name and its voltage classes come from the place data (pilot-places.json,
   OpenStreetMap via the GridAtlas release); if the place is missing, the opening does nothing and the core start stands.
   Optional: ?opening=0 turns it off, ?opening=1 forces it (tests); otherwise it runs once per tab session.
   Contract: PILOT.places / flyToPlace / fromLatLon / ground / cam / onFrame / on('depart') / hash. No core changes needed. */
(function () {
  'use strict';
  var W = window, D = document, P = W.PILOT;
  if (!P) return;
  if (!P.ready || !P.onFrame || !D.body) return;
  if (P.module) P.module('opening', { version: '1', owner: 'FIRSTLIGHT-23' });

  // home-screen launches: the "Add to Home Screen" hint in MORE is not needed once the page runs as a web app
  var standalone = !!(W.navigator && W.navigator.standalone) ||
    !!(W.matchMedia && (W.matchMedia('(display-mode: standalone)').matches || W.matchMedia('(display-mode: fullscreen)').matches));
  if (standalone) D.body.classList.add('p-standalone');

  var PREFER = ['Thorpe Marsh Substation', 'Didcot Substation', 'Richborough 400kV Substation'];   // first one found wins
  var R = 650, AGL = 240, V = 30, PITCH = -0.30;    // orbit radius m, height above ground m, speed m/s (about 108 km/h), view tilt
  var KEY = 'p-opening-seen';
  var REDUCED = !!P.reduced || !!(W.matchMedia && W.matchMedia('(prefers-reduced-motion: reduce)').matches);
  var u = String(P.startURL || location.href), q = ('&' + u.replace(/^[^?#]*/, '')).replace(/[?#]/g, '&');   // as opened, not as the start flight rewrote it
  // automated browsers (navigator.webdriver) get the plain start unless a test asks for the opening with ?opening=1 (UI2-LEAD:
  // the other suites measure speed, layout and pixels from a standing start)
  var auto = false; try { auto = !!W.navigator.webdriver && W.localStorage.getItem('p-opening') !== '1'; } catch (e) {}
  var force = /&opening=1(&|$)/.test(q), off = /&opening=0(&|$)/.test(q);
  var deep = /&(at|place|file|sec|nav|subfind|lgp|q)=/.test(q);
  var seen = false; try { seen = W.sessionStorage.getItem(KEY) === '1'; } catch (e) {}
  var st = { on: false, ended: false, cap: null, theta: 0, c: null, name: '', kv: '', why: off ? 'off' : deep ? 'deep link' : seen && !force ? 'seen' : auto && !force ? 'automation' : '' };

  function pickSite() {
    var pl = P.places ? P.places() : [];
    for (var k = 0; k < PREFER.length; k++) {
      var order = pl.map(function (_, i) { return i; }).sort(function (a, b) {   // the place named after the substation first
        return (pl[b].name === PREFER[k]) - (pl[a].name === PREFER[k]) || a - b; });
      for (var n = 0; n < order.length; n++) { var i = order[n];
        var subs = pl[i].subs || [];
        for (var j = 0; j < subs.length; j++) if (subs[j][2] === PREFER[k]) return { i: i, sub: subs[j], place: pl[i] };
      }
    }
    return null;
  }
  function kvOf(place) {
    var s = {}; (place.lines || []).forEach(function (l) { if (+l.kv >= 132) s[l.kv] = 1; });
    return Object.keys(s).map(Number).sort(function (a, b) { return b - a; }).slice(0, 2).join(' & ');
  }
  function plainName(n) { return String(n).replace(/\s*\d+\s*kV\b/i, '').replace(/\s+substation$/i, '') + ' substation'; }

  function caption() {
    var p = D.createElement('p'); p.id = 'p-open-cap'; p.className = 'p-open-cap'; p.setAttribute('role', 'status');
    var how = W.matchMedia && W.matchMedia('(pointer: coarse)').matches ? 'touch to fly' : 'click to fly';
    var full = st.name + (st.kv ? ' · ' + st.kv + ' kV' : '') + ' · ' + how;
    p.textContent = full; D.body.appendChild(p);
    if (p.scrollWidth > p.clientWidth + 1) p.textContent = st.name + ' · ' + how;   // keep it to one line on narrow phones
    st.cap = p; place(); return p;
  }
  function place() {   // just under the HUD (and its details panel when that is open on wide screens)
    if (!st.cap) return;
    var hud = D.getElementById('hud'), b = hud ? hud.getBoundingClientRect().bottom : 50;
    st.cap.style.top = Math.round(b + 10) + 'px';
  }

  function pose(theta) {   // camera on the circle, looking at the substation
    var c = P.fromLatLon(st.c[0], st.c[1]), x = c[0] + R * Math.sin(theta), y = c[1] + R * Math.cos(theta);
    return { x: x, y: y, yaw: theta + Math.PI };
  }
  function groundAt(x, y) { var ll = P.toLatLon(x, y); return P.ground(ll[0], ll[1]); }
  function apply(theta, dt) {
    var o = pose(theta), cam = P.cam, tz = groundAt(o.x, o.y) + AGL;
    cam.x = o.x; cam.y = o.y; cam.yaw = o.yaw; cam.pitch = PITCH;
    cam.z = dt ? cam.z + (tz - cam.z) * Math.min(1, dt * 1.5) : tz;   // follow the terrain gently as it loads
  }

  function end(why) {
    if (st.ended) return; st.ended = true; st.on = false; st.why = why || 'touch';
    try { W.sessionStorage.setItem(KEY, '1'); } catch (e) {}
    ['pointerdown', 'keydown', 'wheel', 'touchstart'].forEach(function (t) { W.removeEventListener(t, onTouch, true); });
    var p = st.cap; if (!p) return;
    if (REDUCED) { p.remove(); st.cap = null; return; }
    p.classList.add('p-open-out'); setTimeout(function () { if (p.parentNode) p.remove(); }, 700);
    st.cap = null;
  }
  function onTouch() { end('touch'); }

  P.ready(function () {
    if (st.why) return;
    var s = pickSite(); if (!s) { st.why = 'no site'; return; }
    st.c = [s.sub[0], s.sub[1]]; st.name = plainName(s.sub[2]); st.kv = kvOf(s.place);
    P.flyToPlace(s.i, { instant: true });
    if (P.hash) P.hash('place', null);   // a plain visit keeps a plain address (deep links never reach here)
    var c = P.fromLatLon(st.c[0], st.c[1]);
    st.theta = Math.atan2(P.cam.x - c[0], P.cam.y - c[1]);   // start on the side the core framed, so the lines sit behind it
    apply(st.theta, 0); P.cam.speed = 0;
    st.on = true; caption();
    ['pointerdown', 'keydown', 'wheel', 'touchstart'].forEach(function (t) { W.addEventListener(t, onTouch, { capture: true, passive: true }); });
    P.on('depart', function () { end('flight'); });          // a search, tour or route takes the view
    W.addEventListener('resize', place);
    if (W.ResizeObserver && D.getElementById('hud')) new W.ResizeObserver(place).observe(D.getElementById('hud'));
  });
  P.onFrame(function (dt) {
    if (!st.on) return;
    if (REDUCED) { apply(st.theta, 0); P.cam.speed = 0; return; }   // standing still, framed on the substation
    st.theta -= (V / R) * dt;                                        // slow circle, about two minutes a turn
    apply(st.theta, dt); P.cam.speed = V;                            // the HUD shows the real ground speed
  });

  P.opening = { state: function () { return { on: st.on, ended: st.ended, why: st.why, name: st.name, kv: st.kv, reduced: REDUCED, theta: st.theta, standalone: standalone }; },
                stop: function () { end('api'); } };
})();
