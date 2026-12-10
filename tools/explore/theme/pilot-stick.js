/* Drone View see-through flight stick and first-person flight feel (UI2 lane STICK, GIMBAL-38; builds on DECLUTTER STICK by
   YOKE-27; flight feel WP28, owner addenda 9 and 11, 2026-12-06).
   Owner, 2026-12-06: "only have the see-through joysticks ... maybe even a button to go forward and back, but make these
   almost transparent and not in the way of the full screen." Addendum 9: "we want to feel like we are in a helicopter doing
   grid work": hover is the resting state; release the stick and you hold position and height. Addendum 11: "make me feel
   like I am the drone": the camera IS the aircraft; momentum, bank, pitch on acceleration and braking, ground rush, a gentle
   hover drift; subtle, bounded, off under prefers-reduced-motion and scaled by the phone frame budget; no new buttons.
   SPEC.md section 13: this file is the one owner of #joy. It builds (or adopts) #p-bl[data-p-zone=bl] > #joy (disc + #knob)
   and #p-stick-r (#joy-rail/#rail-knob, forward, FAST, brake), moving the core's own #p-fast button (moved, not cloned).
   Two thumbs (UI2-LEAD: turning and climbing must work at once):
     LEFT thumb, lower left: the disc (#joy). Floating origin: the touch-down point is the centre, so the first touch never
     jumps (FEEL finding 2); deflection is the drag from there.
     - disc: the thumb is the velocity (the core's speed law, PILOT.law, lane N1): push up = fly forward, further = faster,
       up to the top speed for this height; pull down = stop; left / right = turn. Let go = coast briefly and settle into
       a hover (RELEASE below). Pitch stays on drag-to-look over the map and the arrow keys, bounded at level (PITCH_UP_MAX).
     RIGHT thumb, lower right (#p-stick-r, still inside #p-bl so it counts in the bl zone and keeps the focus order):
     - rail (#joy-rail, a thin line): slide up = climb, down = descend; springs back to "hold height".
       Disc, rail and buttons each have their own pointer, so the left thumb steers while the right climbs or speeds up.
     - optional forward / brake buttons (on by default; PILOT.stick.buttons(false) hides them, remembered). Their glyphs are
       a navigation arrowhead (forward) and a stop square (brake), never the rail's thin climb chevrons (flight test F01).
       The core flies forward only, so "brake" never reverses.
     - FAST (#p-fast): hold to boost (owner addendum 19; lane N1). While it is held the stick's top speed is higher; let
       it go and the speed is the plain law again. It never latches, has no levels on the stick and flies nothing by itself:
       the core owns the hold (pointer, Enter, the F key) and says so with its 'boost' event. A FAST press that moved
       nothing (no forward input while it was held) gets one line of help. A core without PILOT.boost keeps the old tap.
   RELEASE = HOVER (addendum 9; flight tester F01: 77 m/s still held 2.5 s after release, FAST off left 216 km/h). Base
     rule from the owner's site world (globalgrid2050 solar-design-studio/202609262041-site-world views.mjs:21-26, study
     reports/GIFTS.md): the thumb is the velocity; let go and it stops and holds height. Momentum is only a short settle on
     top, never a drift: when forward input ends (disc, buttons, or the W / S keys), FAST held or not, the speed holds for
     COAST_S, then eases to zero on a half-cosine (no jerk at either end) over settleSeconds(v) = clamp(SETTLE_BASE_S +
     v / SETTLE_MPS, SETTLE_MIN_S, SETTLE_MAX_S). Worst case at rest by COAST_S + SETTLE_MAX_S = 1.3 s; from 77 m/s 1.03 s,
     about 45 m of travel.
     Reverse at a hover (proposed by the study) is NOT taken: brake still never reverses. The core's speed is forward-only
     (pilot.js clamps it at 0, and the HUD, FAST floor and budget read it as such); a reverse is a core change WP01 would
     have to make and test, and on the same disc axis it would turn "slow to a stop" into "back away" with no cue. Offered
     as a follow-up, with Shift as the precise key. Height is not touched
     (rail at rest = hold height). Under reduced motion: no coast, 0.5 to 1.0 s. A flight, a steer module (route, GPS
     follow, long leg), PILOT.stop / setSpeed from another module, FAST on, the wheel or any new forward input cancels it.
     The first touch after the opening ("touch to fly") settles the same way and shows a cue: the stick lights up and the
     note says you are hovering (flight test F01 item 2).
   FEEL (the view moves, nothing is added): measured from the camera's real motion each frame (so flights and the long-leg
     launch and drop of addendum 10 are felt too), applied as a CSS transform of the flight canvas #pv only, so the HUD and
     the crosshair (the nose) stay still:
       bank       roll = ROLL_MAX_DEG * tanh(turn rate * min(1, speed / 40 m/s) / 0.6); a turn on the spot does not bank
       pitch      nose dips on acceleration, lifts on braking: PITCH_MAX_DEG * tanh(-accel / 60 m/s2)
       heave      the launch and drop: HEAVE_MAX_PX * tanh(vertical accel / 30 m/s2)
       ground rush  an edge shade (see-through radial gradient, never over the chrome) with the angular ground rate
                  speed / height: opacity VIG_MAX * clamp((w - 0.25) / 1.75, 0, 1)
       hover drift  DRIFT_M vertical bob at rest, plus the landing-dip settle when a hover is reached (dipAt below)
     Bounds: roll <= 3 deg, pitch <= 2 deg, heave <= 6 px, edge shade <= 0.30, drift <= 3 cm, dip <= 6 cm. Each is low-pass
     filtered. Gain k: 0 under prefers-reduced-motion; phone budget quality (pilot-budget.js) q0-1 full, q2 half, q3 off.
     At rest the canvas transform is exactly none. Automated browsers (navigator.webdriver) get no visual feel unless a test
     asks for it with localStorage p-feel=1, as pilot-opening.js does: the other suites measure pixels and positions.
     Taps on the view while it is banked land a few pixels off at the edges; at a hover the view is level, so picks are exact.
   Vendored: dipAt() and its constants OMEGA, DIP_PER_MS, DIP_MAX_M, verbatim from jump.mjs lines 17 and 25-30 (the landing
     dip, "felt, not shown", WALK study technique 4); only the export keyword is dropped, SETTLE_S is not taken. Originally CERN-OHL-S-2.0
     (Ventusltd/globalgrid2050@9a12d0e24526a90dc1c75ac7d372c95e58d0c8ad solar-design-studio/202609271853-site-world/world/jump.mjs).
     Ventus Ltd additionally licenses this material under Apache-2.0 to the extent it holds the rights, effective 2026-12-05.
     Third-party material is excluded. descend() (nav-flight.mjs:149-178) is a whole arrival flight and belongs to the
     core's flyStep and the long-leg profile (WP12); it is not vendored here.
   Land and walk is NOT built. The four blockers named in /tmp/vk/walk/WALK-STUDY.md stay untouched, all in pilot.js: the
     15 m floor, the 2 m near plane, the 30 m/s2 minimum stick acceleration, and the 100 m minimum grid step.
   Look: thin ring, faint knob, no fill. Everything brightens only while touched or focused (see pilot-stick.css).
   One-time hint (localStorage 'p-stick-hint'): PILOT.note (top of the screen, under the HUD, never over the controls) on
   the first touch or keyboard focus, never at rest.
   Reduced motion: no transitions, climb/descend capped at 60 percent, no feel; the core's law caps the speed at six tenths
   and gives FAST nothing. No vibration.
   Drives the core's input path, never a copy of its physics:
     - PILOT.stickInput({yaw, thr, lift}) (the core hook in INTEGRATE.md): values go straight into the core's stick and
       btnState channels, so the speed law, the height-scaled climb rate and userTook() stay the
       core's. Momentum: the values sent ease in to the stick's position (TAU_IN); turning eases out (TAU_OUT); the rail
       stops at once on release (hold height), and the throttle's ease out is the settle.
     - the settle writes the speed through PILOT.setSpeed and PILOT.cam.speed; the feel nudges PILOT.cam.z by centimetres
       (removed again next frame) and bounds PILOT.cam.pitch. Nothing else of the core is touched.
     - fallback for a core without the hook: the keyboard channel. Analogue values become a per-frame duty cycle
       (sigma-delta) of the same W/S, A/D, E/Q key states the keyboard uses. */
(function () {
  'use strict';
  var W = window, D = document, P = W.PILOT;
  if (!P) return;
  if (!D.body || !P.onFrame) return;
  if (D.body.classList.contains('p-stick-on')) return;
  P.module('stick', { version: '3', owner: 'GIMBAL-38 + WP28' });

  var MAXV = [140, 400, 1000, 2500];   // m/s top speed per FAST level (CONTRACT.md section 3)
  var DEAD = 0.18,   // about 9 px of a 120 px disc: thumb wobble while turning never becomes forward speed
      HINT_KEY = 'p-stick-hint', FB_KEY = 'p-stick-fb';
  // momentum: time constants (s) for the values sent to the core to follow the stick
  var TAU_IN = { yaw: 0.18, thr: 0.2, lift: 0.12 }, TAU_OUT = 0.07;
  // release = hover (addendum 9)
  var COAST_S = 0.1, SETTLE_BASE_S = 0.6, SETTLE_MPS = 233, SETTLE_MIN_S = 0.6, SETTLE_MAX_S = 1.2;
  // feel bounds (addendum 11)
  var LIMITS = { ROLL_MAX_DEG: 3, PITCH_MAX_DEG: 2, HEAVE_MAX_PX: 6, VIG_MAX: 0.3, DRIFT_M: 0.03, DIP_MAX_M: 0.06,
                 PITCH_UP_MAX: 0, RELEASE_MAX_S: COAST_S + SETTLE_MAX_S };
  var MQ = W.matchMedia ? W.matchMedia('(prefers-reduced-motion: reduce)') : null;
  function reduced() { return !!P.reduced || !!(MQ && MQ.matches); }
  var axes = { yaw: 0, thr: 0, lift: 0 }, out = { yaw: 0, thr: 0, lift: 0 }, padThr = 0, btnThr = 0;

  // ---- from jump.mjs (owner), verbatim: the landing dip, critically damped (deepest at 22 ms, within 7 % by 120 ms)
  const OMEGA = 45, DIP_PER_MS = 1.43, DIP_MAX_M = 0.06;
  // The eye's landing dip d(t) (m, negative = down) at t s after touchdown with impact speed vi (m/s).
  function dipAt(t, vi) {
    if (!(t >= 0)) return 0;
    const v0 = Math.min(DIP_PER_MS * Math.abs(vi), DIP_MAX_M * OMEGA * Math.E);
    return -v0 * t * Math.exp(-OMEGA * t);
  }

  function el(tag, attrs, text) {
    var n = D.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) { n.setAttribute(k, attrs[k]); });
    if (text != null) n.textContent = text;
    return n;
  }
  function $(id) { return D.getElementById(id); }
  function clamp(v, a, b) { return v < a ? a : v > b ? b : v; }
  function tanh(x) { var e = Math.exp(2 * clamp(x, -20, 20)); return (e - 1) / (e + 1); }
  function lp(dt, tau) { return tau > 0 ? 1 - Math.exp(-Math.max(0, dt) / tau) : 1; }   // low-pass step
  function curve(v) {   // dead zone, then a soft square for fine control near the middle
    var a = Math.abs(v); if (a < DEAD) return 0;
    a = (a - DEAD) / (1 - DEAD); a = a * (0.35 + 0.65 * a);
    return v < 0 ? -a : a;
  }
  function store(k, v) { try { if (v == null) return W.localStorage.getItem(k); W.localStorage.setItem(k, v); } catch (e) {} return null; }

  // ---- DOM: adopt #p-bl if the page has it, always a fresh #joy (drops any legacy listeners on an old one)
  var bl = $('p-bl');
  if (!bl) {
    bl = el('div', { id: 'p-bl' });
    var before = $('p-br') || $('keys') || $('credit');
    if (before && before.parentNode === D.body) D.body.insertBefore(bl, before); else D.body.appendChild(bl);
  }
  bl.setAttribute('data-p-zone', 'bl');
  bl.setAttribute('role', 'group');
  bl.setAttribute('aria-label', 'Flight controls');
  bl.classList.add('p-stick');
  var old = $('joy');
  if (old) old.parentNode.removeChild(old);
  var oldKnob = $('knob'); if (oldKnob) oldKnob.parentNode.removeChild(oldKnob);

  var help = el('p', { id: 'p-stick-help', hidden: '' },
    'Disc: push up to fly forward, further is faster; pull down to stop; left and right to turn; let go to hover. Right-hand rail: up to climb, down to descend. ' +
    'Arrow button: hold to fly forward; square button: hold to brake to a hover. FAST: hold while you fly to go faster. ' +
    'Keys: W forward, S brake, A and D turn, E climb, Q descend, hold F for fast.');
  var joy = el('div', { id: 'joy', 'class': 'p-stick-joy', role: 'application', tabindex: '0',
    'aria-label': 'Flight stick: left and right turn, up to fly forward, let go to hover. Climb and descend: the rail on the right, or E and Q',
    'aria-describedby': 'p-stick-help', 'aria-keyshortcuts': 'W S A D E Q' });
  var disc = el('div', { 'class': 'p-stick-disc', 'data-p-decor': '' });
  var knob = el('div', { id: 'knob', 'class': 'p-stick-knob', 'aria-hidden': 'true' });
  disc.appendChild(knob);
  // the rail is not aria-hidden (the gate must see it), and has no role: touch only; keys E / Q do the same
  var rail = el('div', { id: 'joy-rail', 'class': 'p-stick-rail', 'data-p-decor': '' });
  rail.appendChild(el('span', { 'class': 'p-stick-chev p-stick-chev-up' }));
  var thumb = el('i', { id: 'rail-knob', 'class': 'p-stick-thumb' });
  rail.appendChild(thumb);
  rail.appendChild(el('span', { 'class': 'p-stick-chev p-stick-chev-dn' }));
  joy.appendChild(disc);
  var right = el('div', { id: 'p-stick-r', 'class': 'p-stick-r' });

  var col = el('div', { 'class': 'p-stick-col' });
  var fwdB = el('button', { id: 'p-stick-fwd', type: 'button', 'class': 'p-stick-btn p-stick-hold', 'data-dir': '1',
    'aria-label': 'Forward: hold to fly forward', 'aria-keyshortcuts': 'W', title: 'Hold to fly forward' });
  var backB = el('button', { id: 'p-stick-back', type: 'button', 'class': 'p-stick-btn p-stick-hold', 'data-dir': '-1',
    'aria-label': 'Brake: hold to slow down to a hover', 'aria-keyshortcuts': 'S', title: 'Hold to brake to a hover' });
  var fastB = $('p-fast');
  if (!fastB) {   // a core without FAST: keep the same id so CSS and keys line up
    fastB = el('button', { id: 'p-fast', type: 'button' });
    fastB.addEventListener('click', function () { if (P.setFast) P.setFast(P.fast() > 0 ? 0 : 1); });
  }
  fastB.classList.add('p-stick-btn', 'p-stick-fast');
  fastB.setAttribute('aria-keyshortcuts', 'F');
  var holdFast = typeof P.boost === 'function';   // the core's FAST is hold to boost (lane N1); an older core keeps the tap
  fastB.title = holdFast ? 'Hold while you fly to go faster' : 'Fast mode on or off';
  col.appendChild(fwdB); col.appendChild(fastB); col.appendChild(backB);
  right.appendChild(col); right.appendChild(rail);

  bl.textContent = '';
  bl.appendChild(joy); bl.appendChild(right); bl.appendChild(help);
  D.body.classList.add('p-stick-on');

  // Legacy hold buttons this replaces (INTEGRATE.md deletes them; until then hidden so the page never shows two).
  Array.prototype.forEach.call(D.querySelectorAll('[data-hold]'), function (n) { n.hidden = true; n.style.display = 'none'; n.setAttribute('aria-hidden', 'true'); });

  // ---- optional forward / brake buttons
  function buttons(on) {
    if (on == null) return !fwdB.hidden;
    fwdB.hidden = backB.hidden = !on;
    bl.classList.toggle('p-stick-nofb', !on);
    store(FB_KEY, on ? '1' : '0');
    if (!on) { btnThr = 0; mix(); }
    P.emit('stick:buttons', { on: !!on });
    place();
    return !!on;
  }

  // ---- placement: sit 8 px above whatever is docked at the bottom under the control (category row, ticker, credit,
  // card bar, old pad), so the module fits any layout lane; re-checked every 15 frames and on resize (a few rects).
  // Not .p-hud-bottom: the core already places that slot above the stick (layoutSlots), and both chasing each other
  // made the tap chip and the stick jump about 200 px every half second on phones, so "Fly here" moved under the finger.
  var DOCKS = '[data-p-dock], #p-sheet-dock, #p-cats, #p-catbar, #p-bottom, #p-tabs, #p-ticker-edge, #credit, #card, #pad, #keys, [data-p-zone="br"]';
  var base = {};
  function lift(node, key) {
    var H = W.innerHeight;
    if (base[key] == null || !node.style.bottom) { node.style.bottom = ''; base[key] = parseFloat(getComputedStyle(node).bottom) || 0; }
    var a = node.getBoundingClientRect(); if (!a.width) return;
    var top = H - base[key];
    Array.prototype.forEach.call(D.querySelectorAll(DOCKS), function (n) {
      if (n.hidden || bl.contains(n) || n.contains(bl)) return;
      var r = n.getBoundingClientRect();
      if (r.height > 0 && r.width > 0 && r.top > H * 0.5 && r.top < H && r.left < a.right && r.right > a.left) top = Math.min(top, r.top - 8);
    });
    var b = Math.max(0, Math.round(H - top)) + 'px';
    if (node.style.bottom !== b) node.style.bottom = b;
  }
  function place() {
    lift(bl, 'l'); lift(right, 'r');
    var t = Math.round(Math.min(bl.getBoundingClientRect().top, right.getBoundingClientRect().top || 1e9)) + 'px';   // for layout lanes: where the stick starts (card max-height)
    if (D.documentElement.style.getPropertyValue('--p-stick-top') !== t) D.documentElement.style.setProperty('--p-stick-top', t);
  }
  W.addEventListener('resize', function () { base = {}; bl.style.bottom = right.style.bottom = ''; place(); });
  P.on('panel', function () { setTimeout(function () { base = {}; place(); }, 0); });   // the core emits 'panel' when a sheet opens or closes (nothing sends 'sheet')

  // ---- drive the core
  var hook = typeof P.stickInput === 'function' ? P.stickInput : typeof P.input === 'function' ? P.input : null;   // SPEC 13 name, then the v1 name
  var mode = hook ? 'hook' : 'keys';
  function key(type, k) {
    try { D.dispatchEvent(new KeyboardEvent(type, { key: k, bubbles: true, cancelable: true })); } catch (e) {}
  }
  var sdAcc = { yaw: 0, thr: 0, lift: 0 }, sdKey = { yaw: null, thr: null, lift: null };
  var KEYS = { yaw: ['a', 'd'], thr: ['s', 'w'], lift: ['q', 'e'] };
  function sd(ax, v) {   // sigma-delta: on for |v| of the frames, so the core's +/-1 key rate averages to v
    var want = null;
    if (v) { sdAcc[ax] += Math.abs(v); if (sdAcc[ax] >= 1 - 1e-9) { sdAcc[ax] -= 1; want = KEYS[ax][v > 0 ? 1 : 0]; } }
    else sdAcc[ax] = 0;
    if (sdKey[ax] !== want) { if (sdKey[ax]) key('keyup', sdKey[ax]); if (want) key('keydown', want); sdKey[ax] = want; }
  }
  var sent = { yaw: 0, thr: 0, lift: 0 };
  function send(force) {   // sends the eased values (out), never the raw stick
    if (mode === 'hook') {
      if (force || sent.yaw !== out.yaw || sent.thr !== out.thr || sent.lift !== out.lift) {
        hook({ yaw: out.yaw, thr: out.thr, lift: out.lift }); sent.yaw = out.yaw; sent.thr = out.thr; sent.lift = out.lift;
      }
    } else { sd('yaw', out.yaw); sd('thr', out.thr); sd('lift', out.lift); }
  }
  function ease(dt) {   // momentum: the sent values glide to the stick, quicker on the way back to centre
    ['yaw', 'thr', 'lift'].forEach(function (ax) {
      var t = axes[ax], o = out[ax], d = t - o;
      if (Math.abs(d) < 0.004 || (ax !== 'yaw' && !t)) { out[ax] = t; return; }   // the settle is the throttle's ease out; the rail holds height at once (the climb rate grows with height)
      var tau = Math.abs(t) > Math.abs(o) || t * o < 0 ? TAU_IN[ax] : TAU_OUT;
      out[ax] = o + d * lp(dt, tau);
    });
  }
  function zeroOut() { out.yaw = out.thr = out.lift = 0; send(true); }
  function mix() { axes.thr = clamp(padThr + btnThr, -1, 1); }
  function take() {   // the core's userTook(): cancel a flyTo / route follow, as any flight input does
    if (mode === 'hook') { hook({ take: true }); return; }
    if (!sdKey.thr) { key('keydown', 'w'); key('keyup', 'w'); }
  }
  function releaseAll() {
    axes.yaw = axes.thr = axes.lift = 0; padThr = btnThr = 0; knob.style.transform = thumb.style.transform = '';
    Array.prototype.forEach.call(bl.querySelectorAll('.p-stick-drag'), function (n) { n.classList.remove('p-stick-drag'); });
    bl.classList.remove('p-stick-live');
    out.yaw = out.thr = out.lift = 0;
    if (mode === 'hook') send(true);
    else Object.keys(sdKey).forEach(function (ax) { if (sdKey[ax]) key('keyup', sdKey[ax]); sdKey[ax] = null; sdAcc[ax] = 0; });
  }

  // ---- release = hover (addendum 9)
  var cam = P.cam || { speed: 0, z: 0, pitch: 0, yaw: 0 };
  var st = { on: false, t: 0, v0: 0, coast: 0, T: 0, last: null };   // the settle
  var mine = false;   // true while this module calls the core's speed API itself
  function settleSeconds(v) {
    if (reduced()) return clamp(0.5 + 0.5 * v / MAXV[0], 0.5, 1.0);
    return clamp(SETTLE_BASE_S + v / SETTLE_MPS, SETTLE_MIN_S, SETTLE_MAX_S);
  }
  function setSpeed(v) { mine = true; try { if (P.setSpeed) P.setSpeed(v); } finally { mine = false; } cam.speed = v; }
  var steering = false;   // a steer module (route, GPS follow, long leg) holds the camera
  function busy() { return steering || !!(P.debug && P.debug().flight); }
  function settleStart(why) {
    var v = +cam.speed || 0;
    if (busy()) return false;   // a flight or steer owns the speed (FAST on or off: let go = hover; owner 17:56 "Can't stop")
    if (v < 0.05) { if (v) setSpeed(0); return false; }
    st.on = true; st.t = 0; st.v0 = v; st.coast = reduced() ? 0 : COAST_S; st.T = settleSeconds(v); st.why = why || 'release';
    st.last = null;
    return true;
  }
  function settleCancel(why) { if (st.on) { st.on = false; st.last = { why: why, t: st.t, v: +cam.speed || 0 }; } }
  function settleStep(dt) {
    if (!st.on) return;
    st.t += dt;
    var u = st.t <= st.coast ? 0 : Math.min(1, (st.t - st.coast) / st.T);
    var v = st.v0 * 0.5 * (1 + Math.cos(Math.PI * u));
    if (u >= 1) {
      setSpeed(0); st.on = false; st.last = { why: 'hover', t: st.t, v: 0 };
      dip.t = 0; dip.vi = Math.min(st.v0, 40) / 10;   // a soft settle into the hover, felt, not shown
      P.emit('stick:hover', { seconds: st.t, from: st.v0 });
      return;
    }
    setSpeed(v);
  }
  // other ways the speed is taken: a flight, a steer module, stop / setSpeed by another module, FAST on, the wheel
  P.on('depart', function () { settleCancel('flight'); zeroOut(); });
  ['steer', 'stop', 'setSpeed'].forEach(function (name) {
    var f = P[name]; if (typeof f !== 'function') return;
    P[name] = function () {
      if (!mine) settleCancel(name);
      if (name === 'steer') { steering = typeof arguments[0] === 'function'; if (steering) zeroOut(); }
      if (name === 'stop') steering = false;
      return f.apply(P, arguments);
    };
  });
  P.on('steer:cancel', function () { steering = false; });
  var cv = $('pv');
  if (cv) cv.addEventListener('wheel', function (e) { if (!e.ctrlKey && !e.metaKey) settleCancel('wheel'); }, { passive: true });
  // keyboard throttle: trusted W / S presses and releases follow the same rule
  var kb = { w: false, s: false };
  function kbKey(e, on) {
    if (!e.isTrusted || e.ctrlKey || e.metaKey || e.altKey) return;
    var k = String(e.key || '').toLowerCase(); if (k !== 'w' && k !== 's') return;
    if (kb[k] === on) return; kb[k] = on;
  }
  // observe only, on window in the bubble phase after the core keymap's own document listener (test_pilot_keymap.py: one
  // document key listener, in the core; no capture-phase key listeners)
  W.addEventListener('keydown', function (e) { kbKey(e, true); });
  W.addEventListener('keyup', function (e) { kbKey(e, false); });
  function thrHeld() { return axes.thr !== 0 || kb.w || kb.s; }

  var nFrame = 0, held = false;

  // ---- feel (addendum 11): measured motion -> canvas transform, edge shade, hover drift
  var auto = false; try { auto = !!W.navigator.webdriver && W.localStorage.getItem('p-feel') !== '1'; } catch (e) {}
  var vig = null;
  if (cv && cv.parentNode) {
    vig = el('div', { id: 'p-feel-rush', 'class': 'p-feel-rush', 'aria-hidden': 'true', 'data-p-decor': '' });
    vig.hidden = true;
    cv.parentNode.insertBefore(vig, cv.nextSibling);
  }
  var fx = { roll: 0, nose: 0, heave: 0, rush: 0, drift: 0, k: 0, q: 0, hs: 0, vs: 0, yr: 0, acc: 0, az: 0, transform: '' };
  var mo = { lat: null, lon: null, z: 0, yaw: 0, hs: 0, vs: 0, yr: 0, acc: 0, az: 0, rest: 0, phase: 0 };
  var dip = { t: -1, vi: 0 }, nudged = 0;
  function gain() {
    if (reduced() || auto || !cv) return 0;
    var q = P.budget && typeof P.budget.quality === 'function' ? +P.budget.quality() || 0 : 0;
    fx.q = q;
    return q >= 3 ? 0 : q === 2 ? 0.5 : 1;
  }
  function turnRad(a, b) { var d = (b - a) % (2 * Math.PI); return d > Math.PI ? d - 2 * Math.PI : d < -Math.PI ? d + 2 * Math.PI : d; }
  function measure(dt) {
    var c = P.camLL ? P.camLL() : null; if (!c || !(dt > 0)) return null;
    if (mo.lat == null) { mo.lat = c.lat; mo.lon = c.lon; mo.z = cam.z; mo.yaw = cam.yaw; return c; }
    var dN = (c.lat - mo.lat) * 111320, dE = (c.lon - mo.lon) * 111320 * Math.cos(c.lat * Math.PI / 180);
    var hs = Math.hypot(dN, dE) / dt, vs = (cam.z - nudged - mo.z) / dt, yr = turnRad(mo.yaw, cam.yaw) / dt;
    mo.lat = c.lat; mo.lon = c.lon; mo.z = cam.z - nudged; mo.yaw = cam.yaw;
    if (!isFinite(hs) || hs > 2e5 || Math.abs(vs) > 2e5 || Math.abs(yr) > 30) {   // a jump (instant flight, teleport): start again
      mo.hs = mo.vs = mo.yr = mo.acc = mo.az = 0; return c;
    }
    var a = lp(dt, 0.12), hs0 = mo.hs, vs0 = mo.vs;
    mo.hs += (hs - mo.hs) * a; mo.vs += (vs - mo.vs) * a; mo.yr += (yr - mo.yr) * a;
    var b = lp(dt, 0.25);
    mo.acc += ((mo.hs - hs0) / dt - mo.acc) * b; mo.az += ((mo.vs - vs0) / dt - mo.az) * b;
    return c;
  }
  function feelStep(dt, c) {
    var k = gain(); fx.k = k;
    var F = Math.max(W.innerWidth, W.innerHeight) * 0.62;   // the core's focal length in CSS px (pilot.js Fbase)
    var bank = k * LIMITS.ROLL_MAX_DEG * tanh(mo.yr * Math.min(1, mo.hs / 40) / 0.6);
    var nose = -k * LIMITS.PITCH_MAX_DEG * tanh(mo.acc / 60);   // + = nose up (braking)
    var heave = k * LIMITS.HEAVE_MAX_PX * tanh(mo.az / 30);
    var agl = c ? Math.max(15, +c.agl || 15) : 1e9, w = mo.hs / agl;
    var rush = k * LIMITS.VIG_MAX * clamp((w - 0.25) / 1.75, 0, 1);
    var a = lp(dt, 0.3);
    fx.roll += (bank - fx.roll) * a; fx.nose += (nose - fx.nose) * a; fx.heave += (heave - fx.heave) * lp(dt, 0.15); fx.rush += (rush - fx.rush) * a;
    if (!k) fx.roll = fx.nose = fx.heave = fx.rush = 0;
    fx.hs = mo.hs; fx.vs = mo.vs; fx.yr = mo.yr; fx.acc = mo.acc; fx.az = mo.az;
    // the canvas: rolled about its centre, shifted for pitch and heave, scaled just enough to keep the corners covered
    var ty = F * Math.tan(fx.nose * Math.PI / 180) + fx.heave, r = fx.roll;
    var tf = '';
    if (Math.abs(r) >= 0.01 || Math.abs(ty) >= 0.15) {
      var th = Math.abs(r) * Math.PI / 180, Wd = W.innerWidth || 1, Ht = W.innerHeight || 1;
      var s = Math.cos(th) + Math.max(Wd / Ht, Ht / Wd) * Math.sin(th) + 2 * Math.abs(ty) / Ht;
      tf = 'translateY(' + ty.toFixed(2) + 'px) rotate(' + (-r).toFixed(3) + 'deg) scale(' + s.toFixed(4) + ')';
    }
    if (cv && fx.transform !== tf) { cv.style.transform = tf; fx.transform = tf; }
    if (vig) { var op = fx.rush < 0.004 ? 0 : fx.rush; vig.hidden = !op; vig.style.opacity = op ? op.toFixed(3) : ''; }
    // hover drift and the dip: centimetres on the camera height, removed again next frame (net zero)
    var rest = !st.on && !held && mo.hs < 0.3 && Math.abs(mo.vs) < 0.3 && !axes.yaw && !axes.lift;
    mo.rest = rest ? Math.min(1, mo.rest + dt / 1.5) : Math.max(0, mo.rest - dt / 0.3);
    mo.phase += dt;
    var drift = k * mo.rest * LIMITS.DRIFT_M * (0.6 * Math.sin(2 * Math.PI * mo.phase / 3.7) + 0.4 * Math.sin(2 * Math.PI * mo.phase / 5.9));
    if (dip.t >= 0) { dip.t += dt; drift += k ? dipAt(dip.t, dip.vi) : 0; if (dip.t > 0.4) dip.t = -1; }
    fx.drift = drift;
    if (drift !== nudged) { cam.z += drift - nudged; nudged = drift; }
  }

  // ---- pitch bound: drag-to-look and the arrow keys stop at level, never tilting into empty sky (flight test F01 item 3)
  function boundPitch() { if (cam.pitch > LIMITS.PITCH_UP_MAX) cam.pitch = LIMITS.PITCH_UP_MAX; }
  if (cv) cv.addEventListener('pointermove', boundPitch);   // registered after the core's own look handler, so it runs after it

  P.onFrame(function (dt) {
    if (++nFrame % 15 === 1) place();
    boundPitch();
    var h = thrHeld();
    if (h) settleCancel('input');
    else if (held) settleStart('release');
    held = h;
    ease(dt); send(false);
    if (boostOn && (axes.thr > 0 || cam.speed > 0.5)) boostFlew = true;   // stick, button or the W key
    settleStep(dt);
    var c = measure(dt);
    feelStep(dt, c);
  });

  // FAST is hold to boost (owner addendum 19): the core holds it (pointer, Enter, the F key) and emits 'boost'. Here:
  // the label, the pressed look, and one line of help for a press that moved nothing. A tap switches nothing on. The
  // levels are an API of the core for modules and tests; if one is set the label shows it (F1 to F3).
  var boostOn = false, boostFlew = false;
  var FAST_HELP = 'FAST is held, not switched on: push the stick forward and hold FAST to go faster.';
  function syncFast(lv) {
    var l = lv == null ? (P.fast ? P.fast() : 0) : lv, on = l > 0 || boostOn;
    fastB.textContent = '';   // the visible label is CSS (attr(data-label)) with a two-tone halo; the name is aria-label
    fastB.setAttribute('data-label', l ? 'F' + l : 'FAST');
    fastB.setAttribute('aria-pressed', on ? 'true' : 'false');
    fastB.setAttribute('data-level', String(l));
    var manual = P.law && P.law.manualKmh && P.law.manualKmh() !== null;
    backB.setAttribute('data-hover', manual ? 'true' : 'false');
    backB.setAttribute('aria-label', manual ? 'HOVER: stop and return to 1000 km/h local flight' : 'Brake: hold to slow down to a hover');
    backB.title = manual ? 'Hover here and return to normal speed' : 'Hold to brake to a hover';
    fastB.title = manual ? 'Select FAST: 20000 km/h; select again for 1000 km/h' : 'Hold while you fly to go faster';
    fastB.setAttribute('aria-label', manual ? fastB.title : !holdFast ? (l ? 'Fast mode on, level ' + l + ' of 3. Tap for off' : 'Fast mode off. Tap for on')
      : 'Fast: hold while you fly to go faster, let go for normal speed');
  }
  P.on('fast', function (d) {
    var l = d && d.level; syncFast(l);
    if (l > 0) settleCancel('fast'); else if (!thrHeld()) settleStart('fast off');
  });
  P.on('boost', function (d) {
    boostOn = !!(d && d.on);
    if (boostOn) { boostFlew = axes.thr > 0 || cam.speed > 0.5; used(); }
    else if (!(P.law && P.law.manualKmh && P.law.manualKmh() !== null) && !boostFlew && !busy() && P.note) P.note(FAST_HELP, 4500);
    syncFast();
  });
  bl.addEventListener('click', function (e) {   // capture: runs before any click handler on the button itself
    if (e.target !== fastB && !fastB.contains(e.target)) return;
    e.stopPropagation(); e.preventDefault();
    if (P.toggleTravelFast && P.law && P.law.manualKmh() !== null) P.toggleTravelFast();
    else if (!holdFast && P.setFast) P.setFast(P.fast() > 0 ? 0 : 1);
    used();
  }, true);
  P.on('airspeed:change', function () { syncFast(); });
  syncFast();

  // ---- pointer handling (each part has its own pointer); floating origin: the touch-down point is the centre
  function grab(node, onMove, onEnd) {
    var id = null, o = null;
    function end(e) {
      if (e.pointerId !== id) return; id = null; o = null; node.classList.remove('p-stick-drag');
      if (!bl.querySelector('.p-stick-drag')) bl.classList.remove('p-stick-live');
      onEnd();
    }
    node.addEventListener('pointerdown', function (e) {
      if (id !== null || (e.button != null && e.button > 0)) return;
      id = e.pointerId; o = { x: e.clientX, y: e.clientY }; try { node.setPointerCapture(id); } catch (x) {}
      node.classList.add('p-stick-drag'); bl.classList.add('p-stick-live');
      take(); used(); onMove(e, o); e.preventDefault();
    });
    node.addEventListener('pointermove', function (e) { if (e.pointerId === id) { onMove(e, o); e.preventDefault(); } });
    ['pointerup', 'pointercancel', 'lostpointercapture'].forEach(function (ev) { node.addEventListener(ev, end); });
    node.addEventListener('contextmenu', function (e) { e.preventDefault(); });
  }
  grab(disc, function (e, o) {
    var r = disc.getBoundingClientRect(), R = Math.max(1, r.width / 2 - knob.offsetWidth / 4),
        dx = e.clientX - o.x, dy = e.clientY - o.y, l = Math.hypot(dx, dy);
    if (l > R) { dx *= R / l; dy *= R / l; }
    axes.yaw = curve(dx / R); padThr = curve(-dy / R); mix();
    // the knob sits under the thumb: the touch-down offset plus the deflection, kept inside the ring
    var kx = o.x - (r.left + r.width / 2) + dx, ky = o.y - (r.top + r.height / 2) + dy, kl = Math.hypot(kx, ky);
    if (kl > R) { kx *= R / kl; ky *= R / kl; }
    knob.style.transform = 'translate(' + Math.round(kx) + 'px,' + Math.round(ky) + 'px)';
  }, function () {
    axes.yaw = 0; padThr = 0; knob.style.transform = ''; mix();
  });
  grab(rail, function (e, o) {
    var r = rail.getBoundingClientRect(), T = Math.max(1, (r.height - thumb.offsetHeight) / 2 - 4),
        dy = clamp(e.clientY - o.y, -T, T);
    axes.lift = curve(-dy / T) * (reduced() ? 0.6 : 1);
    var ky = clamp(o.y - (r.top + r.height / 2) + dy, -T, T);
    thumb.style.transform = 'translateY(' + Math.round(ky) + 'px)';
  }, function () {
    axes.lift = 0; thumb.style.transform = '';
  });
  [fwdB, backB].forEach(function (b) {
    var dir = +b.getAttribute('data-dir');
    grab(b, function () {
      if (dir < 0 && P.hoverHere && P.law && P.law.manualKmh() !== null) { settleCancel('hover'); P.hoverHere(); return; }
      btnThr = dir; mix();
    },
      function () { btnThr = 0; mix(); });
    // keyboard: Enter held = hold (W / S remain the keyboard way; Space stays the core's climb key)
    b.addEventListener('keydown', function (e) {
      if (e.key !== 'Enter' || e.repeat) return;
      e.preventDefault(); take(); used();
      if (dir < 0 && P.hoverHere && P.law && P.law.manualKmh() !== null) { settleCancel('hover'); P.hoverHere(); return; }
      btnThr = dir; b.classList.add('p-stick-drag'); mix();
    });
    b.addEventListener('keyup', function (e) { if (e.key === 'Enter') { btnThr = 0; b.classList.remove('p-stick-drag'); mix(); } });
    b.addEventListener('blur', function () { if (btnThr === dir) { btnThr = 0; b.classList.remove('p-stick-drag'); mix(); } });
  });
  W.addEventListener('blur', releaseAll);
  D.addEventListener('visibilitychange', function () { if (D.hidden) releaseAll(); });

  // ---- one-time hint: on first use (touch or keyboard focus), through the core's own note; never at rest
  var HINT = 'Flight stick, left thumb: push up to fly, further is faster; sideways to turn; let go and you hover. ' +
    'Right thumb: slide the rail to climb or descend; hold FAST to go faster.';
  var hinted = false;
  function used() {
    if (hinted) return false; hinted = true;
    if (store(HINT_KEY) === '1') return false;
    store(HINT_KEY, '1');
    if (P.note) P.note(HINT, 8000);
    return true;
  }
  joy.addEventListener('focus', function () { if (joy.matches && joy.matches(':focus-visible')) used(); });

  // ---- the hand-over from the opening ("touch to fly"): settle into a hover and say so (flight test F01 item 2)
  var cueT = 0;
  function cue() {
    bl.classList.add('p-stick-cue'); clearTimeout(cueT);
    cueT = setTimeout(function () { bl.classList.remove('p-stick-cue'); }, 2600);
  }
  function onFirst(e) {
    var op = P.opening && P.opening.state ? P.opening.state() : null;
    if (!op || !op.on) return;
    var onStick = !!(e.target && e.target.closest && e.target.closest('#p-bl'));
    setTimeout(function () {   // after pilot-opening.js has ended the circling
      var s = P.opening.state(); if (!s.ended || s.why === 'flight') return;
      if (!thrHeld()) settleStart('opening');
      if (onStick) return;
      cue();
      if (!used() && P.note) P.note('Hovering. Left thumb: fly and turn. Right thumb: climb.', 4000);
    }, 0);
  }
  ['pointerdown', 'keydown', 'wheel'].forEach(function (t) { W.addEventListener(t, onFirst, { capture: true, passive: true }); });

  buttons(store(FB_KEY) !== '0');
  place();
  if (P.ready) P.ready(function () { setTimeout(place, 0); });

  // ---- small API for tests and other lanes (numbers only)
  P.stick = { version: '3', mode: function () { return mode; },
    axes: function () { return { yaw: axes.yaw, thr: axes.thr, lift: axes.lift }; },
    sent: function () { return { yaw: out.yaw, thr: out.thr, lift: out.lift }; },
    buttons: buttons, release: releaseAll, place: place, el: bl, right: right, hint: HINT,
    get reduced() { return reduced(); } };
  P.feel = { version: '1', LIMITS: LIMITS, COAST_S: COAST_S, settleSeconds: settleSeconds, dipAt: dipAt,
    state: function () {
      return { roll: fx.roll, nose: fx.nose, heave: fx.heave, rush: fx.rush, drift: fx.drift, k: fx.k, q: fx.q,
               hs: fx.hs, vs: fx.vs, yr: fx.yr, acc: fx.acc, az: fx.az, transform: fx.transform, auto: auto, reduced: reduced(),
               settling: st.on, settleT: st.t, settleS: st.on ? st.coast + st.T : 0, last: st.last };
    } };
  if (typeof P.sheetRow === 'function') {   // a sheet lane that offers rows gets a switch for the optional buttons
    var sw = el('button', { type: 'button', 'class': 'pbtn p-stick-fbswitch', 'aria-pressed': String(buttons()) }, 'Forward and brake buttons');
    sw.addEventListener('click', function () { sw.setAttribute('aria-pressed', String(buttons(!buttons()))); });
    try { P.sheetRow('view', sw); } catch (e) {}
  }
})();
