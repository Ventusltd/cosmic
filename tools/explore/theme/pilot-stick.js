/* Drone View see-through flight stick (UI2 lane STICK, GIMBAL-38; builds on DECLUTTER STICK by YOKE-27).
   Owner, 2026-12-06: "only have the see-through joysticks ... maybe even a button to go forward and back, but make these
   almost transparent and not in the way of the full screen."
   SPEC.md section 13: this file is the one owner of #joy. It builds (or adopts) #p-bl[data-p-zone=bl] > #joy (disc + #knob)
   and #p-stick-r (#joy-rail/#rail-knob, forward, FAST, back), moving the core's own #p-fast button (moved, not cloned).
   Two thumbs (UI2-LEAD: turning and climbing must work at once):
     LEFT thumb, lower left: the disc (#joy).
     - disc: push up = speed up, pull down = slow down (rate control: let go and the speed holds); left / right = turn.
       Pitch stays on drag-to-look over the map and the arrow keys.
     RIGHT thumb, lower right (#p-stick-r, still inside #p-bl so it counts in the bl zone and keeps the focus order):
     - rail (#joy-rail, a thin line): slide up = climb, down = descend; springs back to "hold height".
       Disc, rail and buttons each have their own pointer, so the left thumb steers while the right climbs or speeds up.
     - optional forward / back buttons (on by default; PILOT.stick.buttons(false) hides them, remembered):
       hold forward = speed up, hold back = slow down to a stop. The core flies forward only, so "back" never reverses.
     - FAST (#p-fast): a toggle, off <-> on (level 1). While FAST is on, holding full speed at the level's top speed
       steps to the next level (2, 3); slowing below the level under it steps back. Keys unchanged: F cycles, Shift+F off.
   Look: thin ring, faint knob, no fill. Everything brightens only while touched or focused (see pilot-stick.css).
   One-time hint (localStorage 'p-stick-hint'): PILOT.note (top of the screen, under the HUD, never over the controls) on
   the first touch or keyboard focus, never at rest.
   Reduced motion: no transitions, climb/descend capped at 60 percent, no automatic FAST level steps. No vibration.
   Drives the core's input path, never a copy of its physics:
     - PILOT.stickInput({yaw, thr, lift}) (the core hook in INTEGRATE.md): values go straight into the core's stick and
       btnState channels, so acceleration, the height-scaled climb rate, the FAST height floor, cruise and userTook()
       stay the core's.
     - fallback for a core without the hook: the keyboard channel. Analogue values become a per-frame duty cycle
       (sigma-delta) of the same W/S, A/D, E/Q key states the keyboard uses. */
(function () {
  'use strict';
  var W = window, D = document, P = W.PILOT;
  if (!P) return;
  if (!D.body || !P.onFrame) return;
  if (D.body.classList.contains('p-stick-on')) return;
  P.module('stick', { version: '2', owner: 'GIMBAL-38' });

  var MAXV = [140, 400, 1000, 2500];   // m/s top speed per FAST level (CONTRACT.md section 3)
  var DEAD = 0.18,   // about 9 px of a 120 px disc: thumb wobble while turning no longer changes the held speed
      HINT_KEY = 'p-stick-hint', FB_KEY = 'p-stick-fb';
  var MQ = W.matchMedia ? W.matchMedia('(prefers-reduced-motion: reduce)') : null;
  function reduced() { return !!P.reduced || !!(MQ && MQ.matches); }
  var axes = { yaw: 0, thr: 0, lift: 0 }, padThr = 0, btnThr = 0;

  function el(tag, attrs, text) {
    var n = D.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) { n.setAttribute(k, attrs[k]); });
    if (text != null) n.textContent = text;
    return n;
  }
  function $(id) { return D.getElementById(id); }
  function clamp(v, a, b) { return v < a ? a : v > b ? b : v; }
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
    'Disc: up to speed up, down to slow down, left and right to turn. Right-hand rail: up to climb, down to descend; forward and back buttons: hold to speed up or slow down. ' +
    'Keys: W and S speed, A and D turn, E climb, Q descend, F fast mode.');
  var joy = el('div', { id: 'joy', 'class': 'p-stick-joy', role: 'application', tabindex: '0',
    'aria-label': 'Flight stick: left and right turn, up and down speed. Climb and descend: the rail on the right, or E and Q',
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
    'aria-label': 'Forward: hold to speed up', 'aria-keyshortcuts': 'W', title: 'Hold to speed up' });
  var backB = el('button', { id: 'p-stick-back', type: 'button', 'class': 'p-stick-btn p-stick-hold', 'data-dir': '-1',
    'aria-label': 'Back: hold to slow down and stop', 'aria-keyshortcuts': 'S', title: 'Hold to slow down' });
  var fastB = $('p-fast');
  if (!fastB) {   // a core without FAST: keep the same id so CSS and keys line up
    fastB = el('button', { id: 'p-fast', type: 'button' });
    fastB.addEventListener('click', function () { if (P.setFast) P.setFast(P.fast() > 0 ? 0 : 1); });
  }
  fastB.classList.add('p-stick-btn', 'p-stick-fast');
  fastB.setAttribute('aria-keyshortcuts', 'F');
  fastB.title = 'Fast mode on or off (F steps levels, Shift+F off)';
  col.appendChild(fwdB); col.appendChild(fastB); col.appendChild(backB);
  right.appendChild(col); right.appendChild(rail);

  bl.textContent = '';
  bl.appendChild(joy); bl.appendChild(right); bl.appendChild(help);
  D.body.classList.add('p-stick-on');

  // Legacy hold buttons this replaces (INTEGRATE.md deletes them; until then hidden so the page never shows two).
  Array.prototype.forEach.call(D.querySelectorAll('[data-hold]'), function (n) { n.hidden = true; n.style.display = 'none'; n.setAttribute('aria-hidden', 'true'); });

  // ---- optional forward / back buttons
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
  P.on('sheet', function () { setTimeout(function () { base = {}; place(); }, 0); });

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
  function send(force) {
    if (mode === 'hook') {
      if (force || sent.yaw !== axes.yaw || sent.thr !== axes.thr || sent.lift !== axes.lift) {
        hook({ yaw: axes.yaw, thr: axes.thr, lift: axes.lift }); sent.yaw = axes.yaw; sent.thr = axes.thr; sent.lift = axes.lift;
      }
    } else { sd('yaw', axes.yaw); sd('thr', axes.thr); sd('lift', axes.lift); }
  }
  function mix() { axes.thr = clamp(padThr + btnThr, -1, 1); send(axes.thr === 0); }
  function take() {   // the core's userTook(): cancel a flyTo / route follow, as any flight input does
    if (mode === 'hook') { hook({ take: true }); return; }
    if (!sdKey.thr) { key('keydown', 'w'); key('keyup', 'w'); }
  }
  function releaseAll() {
    axes.yaw = axes.thr = axes.lift = 0; padThr = btnThr = 0; knob.style.transform = thumb.style.transform = '';
    Array.prototype.forEach.call(bl.querySelectorAll('.p-stick-drag'), function (n) { n.classList.remove('p-stick-drag'); });
    bl.classList.remove('p-stick-live');
    if (mode === 'hook') send(true);
    else Object.keys(sdKey).forEach(function (ax) { if (sdKey[ax]) key('keyup', sdKey[ax]); sdKey[ax] = null; sdAcc[ax] = 0; });
  }

  // FAST levels follow full speed while FAST is on (never switches FAST on or off by itself; off under reduced motion)
  var upHold = 0, nFrame = 0;
  P.onFrame(function (dt) {
    if (++nFrame % 15 === 1) place();
    if (!axes.yaw && !axes.thr && !axes.lift && mode === 'hook') { upHold = 0; return; }
    send(false);
    if (reduced() || !P.setFast) return;
    var l = P.fast ? P.fast() : 0, v = P.cam ? P.cam.speed : 0;
    if (l > 0 && l < 3 && axes.thr > 0.6 && v >= MAXV[l] * 0.97) { upHold += dt; if (upHold > 0.6) { upHold = 0; P.setFast(l + 1); } }
    else upHold = 0;
    if (l > 1 && axes.thr < -0.2 && v < MAXV[l - 1] * 0.97) P.setFast(l - 1);
  });

  // FAST: the core's button is a 0-1-2-3 cycle; here a tap is off <-> on. A capture listener on #p-bl runs before the
  // core's own click handler on the button and stops it (keys F / Shift+F still go to the core unchanged).
  function syncFast(lv) {
    var l = lv == null ? (P.fast ? P.fast() : 0) : lv;
    fastB.textContent = '';   // the visible label is CSS (attr(data-label)) with a two-tone halo; the name is aria-label
    fastB.setAttribute('data-label', l ? 'F' + l : 'FAST');
    fastB.setAttribute('aria-pressed', l ? 'true' : 'false');
    fastB.setAttribute('data-level', String(l));
    fastB.setAttribute('aria-label', l ? 'Fast mode on, level ' + l + ' of 3. Tap for off' : 'Fast mode off. Tap for on');
  }
  P.on('fast', function (d) { syncFast(d && d.level); });
  bl.addEventListener('click', function (e) {
    if (e.target !== fastB && !fastB.contains(e.target)) return;
    e.stopPropagation(); e.preventDefault();
    if (P.setFast) P.setFast(P.fast() > 0 ? 0 : 1);
    used();
  }, true);
  syncFast();

  // ---- pointer handling (each part has its own pointer)
  function grab(node, onMove, onEnd) {
    var id = null;
    function end(e) {
      if (e.pointerId !== id) return; id = null; node.classList.remove('p-stick-drag');
      if (!bl.querySelector('.p-stick-drag')) bl.classList.remove('p-stick-live');
      onEnd();
    }
    node.addEventListener('pointerdown', function (e) {
      if (id !== null || (e.button != null && e.button > 0)) return;
      id = e.pointerId; try { node.setPointerCapture(id); } catch (x) {}
      node.classList.add('p-stick-drag'); bl.classList.add('p-stick-live');
      take(); used(); onMove(e); e.preventDefault();
    });
    node.addEventListener('pointermove', function (e) { if (e.pointerId === id) { onMove(e); e.preventDefault(); } });
    ['pointerup', 'pointercancel', 'lostpointercapture'].forEach(function (ev) { node.addEventListener(ev, end); });
    node.addEventListener('contextmenu', function (e) { e.preventDefault(); });
  }
  grab(disc, function (e) {
    var r = disc.getBoundingClientRect(), R = Math.max(1, r.width / 2 - knob.offsetWidth / 4),
        dx = e.clientX - (r.left + r.width / 2), dy = e.clientY - (r.top + r.height / 2), l = Math.hypot(dx, dy);
    if (l > R) { dx *= R / l; dy *= R / l; }
    axes.yaw = curve(dx / R); padThr = curve(-dy / R); axes.thr = clamp(padThr + btnThr, -1, 1);
    knob.style.transform = 'translate(' + Math.round(dx) + 'px,' + Math.round(dy) + 'px)';
    send(false);
  }, function () {
    axes.yaw = 0; padThr = 0; knob.style.transform = '';
    axes.thr = clamp(btnThr, -1, 1);
    if (mode === 'hook') send(true); else { sd('yaw', 0); sd('thr', axes.thr); }
  });
  grab(rail, function (e) {
    var r = rail.getBoundingClientRect(), T = Math.max(1, (r.height - thumb.offsetHeight) / 2 - 4),
        dy = clamp(e.clientY - (r.top + r.height / 2), -T, T);
    axes.lift = curve(-dy / T) * (reduced() ? 0.6 : 1);
    thumb.style.transform = 'translateY(' + Math.round(dy) + 'px)';
    send(false);
  }, function () {
    axes.lift = 0; thumb.style.transform = '';
    if (mode === 'hook') send(true); else sd('lift', 0);
  });
  [fwdB, backB].forEach(function (b) {
    var dir = +b.getAttribute('data-dir');
    grab(b, function () { btnThr = dir; axes.thr = clamp(padThr + btnThr, -1, 1); send(false); },
      function () { btnThr = 0; mix(); });
    // keyboard: Enter held = hold (W / S remain the keyboard way; Space stays the core's climb key)
    b.addEventListener('keydown', function (e) {
      if (e.key !== 'Enter' || e.repeat) return;
      e.preventDefault(); take(); used(); btnThr = dir; b.classList.add('p-stick-drag'); mix();
    });
    b.addEventListener('keyup', function (e) { if (e.key === 'Enter') { btnThr = 0; b.classList.remove('p-stick-drag'); mix(); } });
    b.addEventListener('blur', function () { if (btnThr === dir) { btnThr = 0; b.classList.remove('p-stick-drag'); mix(); } });
  });
  W.addEventListener('blur', releaseAll);
  D.addEventListener('visibilitychange', function () { if (D.hidden) releaseAll(); });

  // ---- one-time hint: on first use (touch or keyboard focus), through the core's own note; never at rest
  var HINT = 'Flight stick, left thumb: up faster, down slower, sideways to turn; let go and the speed holds. ' +
    'Right thumb: slide the rail to climb or descend; FAST on or off.';
  var hinted = false;
  function used() {
    if (hinted) return; hinted = true;
    if (store(HINT_KEY) === '1') return;
    store(HINT_KEY, '1');
    if (P.note) P.note(HINT, 8000);
  }
  joy.addEventListener('focus', function () { if (joy.matches && joy.matches(':focus-visible')) used(); });

  buttons(store(FB_KEY) !== '0');
  place();
  if (P.ready) P.ready(function () { setTimeout(place, 0); });

  // ---- small API for tests and other lanes (numbers only)
  P.stick = { version: '2', mode: function () { return mode; },
    axes: function () { return { yaw: axes.yaw, thr: axes.thr, lift: axes.lift }; },
    buttons: buttons, release: releaseAll, place: place, el: bl, right: right, hint: HINT,
    get reduced() { return reduced(); } };
  if (typeof P.sheetRow === 'function') {   // a sheet lane that offers rows gets a switch for the optional buttons
    var sw = el('button', { type: 'button', 'class': 'pbtn p-stick-fbswitch', 'aria-pressed': String(buttons()) }, 'Forward and back buttons');
    sw.addEventListener('click', function () { sw.setAttribute('aria-pressed', String(buttons(!buttons()))); });
    try { P.sheetRow('view', sw); } catch (e) {}
  }
})();
