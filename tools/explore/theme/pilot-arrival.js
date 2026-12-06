/* Drone View: ARRIVAL (Grid Highway lane ARRIVAL, TMINUS-05). Two owner rules (Grid Highway brief, addenda 1 and 4):
   1. Highway is the default view (addendum 4): every grid layer over satellite ground near the camera (core 'sat' mode),
      fading into the dark wireframe out to the horizon (pilot-horizon.js feathers the lit imagery into the wire).
      Dark (pure wireframe: pilot-dark.js 'wire' over the core 'grid' ground, no imagery tiles), Satellite and Street are
      choices in VIEW (Drone View > Highway | Dark | Satellite | Street). The choice is kept in localStorage 'pilot.view';
      a link with #mode=sat (or street, map) opens that view, #view=highway forces the Highway, #view=wire the Dark one.
   2. LiDAR waits: after every arrival (navigate / hyperjump, Fly here, a place, any PILOT.flyTo) a small see-through
      "LiDAR in 5" countdown shows under the HUD. At zero pilot-lidar.js resumes and its heights fade into the ground over
      1.5 s (no fade under reduced motion). Moving away, a new jump or Skip cancels it, so nothing is fetched for a place
      you have left; Now loads at once (key L too). Where the LiDAR index lists no tiles, or it cannot be read (offline,
      not built), it says "LiDAR unknown here" and fetches nothing.
   Events listened: PILOT 'arrive' / 'depart' (core, every flight), 'hyperjump:start' / 'hyperjump:arrive' (lane
   HYPERJUMP), 'navigate:start' / 'navigate:arrive', and window 'gridatlas:navstart' / 'gridatlas:arrive' /
   'gridatlas:navigate:arrive' (shared navigate contract). Repeats for one arrival collapse into one countdown; mid-route
   hops of a network jump (body.p-hj-busy) never start one.
   Emits: 'arrival:state' {phase, left, why}; 'dark:set' and 'highway:set' {on} for the view.
   Plain script, no libraries, no external hosts. Owner: TMINUS-05. Licence: as the theme (Apache-2.0). */
(function () {
  'use strict';
  var W = window, D = document, P = W.PILOT;
  if (!P) return;
  if (!P.on) return;
  if (P.module) P.module('arrival', { version: '1', owner: 'TMINUS-05' });
  P.lidarGated = true;   // informative: pilot-lidar.js is gated by default (no streaming on load; ?lidar=1 still forces it on)

  var CFG = { seconds: 5, fadeMs: 1500, moveM: 40, climbM: 25, settleMs: 2000 };
  var VIEWS = ['sat', 'street', 'map'], KEY = 'pilot.view';
  var LABEL = { highway: 'Highway', wire: 'Dark', sat: 'Satellite', street: 'Street', map: 'Map' };
  var S = { phase: 'idle', tok: 0, t0: 0, left: 0, at: null, why: '', pend: 0, fadeT: 0, hideT: 0, cov: null,
            still: 0, view: 'highway', darkByUs: false, applying: false };

  function reduced() { return !!P.reduced; }
  function now() { return W.performance ? performance.now() : Date.now(); }
  function L() { return P.lidar || null; }
  function cam() { try { return P.camLL ? P.camLL() : null; } catch (e) { return null; } }
  function dist(a, b) { return P.dist ? P.dist(a.lat, a.lon, b.lat, b.lon) : Infinity; }

  // ------------------------------------------------------------ the pill (see-through, under the HUD)
  var pill = D.createElement('div');
  pill.id = 'p-arrival'; pill.className = 'p-arrival'; pill.hidden = true; pill.setAttribute('data-p-zone', 'top');
  pill.innerHTML = '<span class="p-arrival-t" role="status" aria-live="polite"></span>' +
    '<button type="button" class="p-arrival-b" data-p-arrival="now" aria-keyshortcuts="L" title="Load LiDAR now (L)">Now</button>' +
    '<button type="button" class="p-arrival-b" data-p-arrival="skip" title="Skip LiDAR for this place">Skip</button>';
  D.body.appendChild(pill);
  var txt = pill.querySelector('.p-arrival-t');
  pill.addEventListener('click', function (e) {
    var b = e.target && e.target.closest ? e.target.closest('button') : null; if (!b) return;
    var a = b.getAttribute('data-p-arrival');
    if (a === 'now') go('now'); else if (a === 'skip') cancel('skip', true);
  });
  function show(text, buttons, ms) {
    clearTimeout(S.hideT);
    txt.textContent = text; pill.hidden = false;
    pill.classList.toggle('p-arrival-count', !!buttons);
    Array.prototype.forEach.call(pill.querySelectorAll('button'), function (b) { b.hidden = !buttons; });
    if (ms) S.hideT = setTimeout(function () { pill.hidden = true; }, ms);
  }
  function hide() { clearTimeout(S.hideT); pill.hidden = true; }
  function state(phase, why) {
    S.phase = phase; if (why != null) S.why = why;
    pill.setAttribute('data-phase', phase);
    P.emit('arrival:state', { phase: phase, left: S.left, why: S.why, coverage: S.cov });
  }
  function unknown(extra) { S.tok++; state('unknown'); show('LiDAR unknown here' + (extra ? ' (' + extra + ')' : ''), false, 3000); }

  // ------------------------------------------------------------ arrival -> countdown -> LiDAR
  function schedule(info) {
    clearTimeout(S.pend);
    S.pend = setTimeout(function () {   // after the promise chain: a network hop departs again before this runs
      if (D.body.classList.contains('p-hj-busy')) return;
      begin(info || {});
    }, 0);
  }
  function begin(info) {
    var c = cam(); if (!c || !isFinite(c.lat)) return;
    var t = now(), lat = isFinite(+info.lat) ? +info.lat : c.lat, lon = isFinite(+info.lon) ? +info.lon : c.lon;
    if (S.at && t - S.t0 < 1500 && S.phase !== 'idle' && dist(S.at, c) < 60) return;   // same arrival, told twice
    var lid = L();
    if (lid && lid.forced) return;                                       // ?lidar=1: already streaming, nothing to wait for
    if (lid && lid.off && !P.offline) return;                            // ?lidar=0: the user turned it off
    if (fading()) stopFade();
    var tok = ++S.tok;
    S.at = { lat: c.lat, lon: c.lon, alt: c.alt, tlat: lat, tlon: lon }; S.t0 = t; S.still = 0; S.cov = null;
    if (!lid || lid.off || !lid.covers) { unknown(P.offline ? 'offline' : ''); return; }
    S.left = CFG.seconds; state('count', info.source || 'arrive');
    show('LiDAR in ' + S.left, true);
    // coverage: index only (a few kB, once). The point you look at or the point you stand on.
    Promise.all([lid.covers(lat, lon), lid.covers(c.lat, c.lon)]).then(function (r) {
      if (tok !== S.tok) return;
      S.cov = r[0] || r[1] ? true : (r[0] === null || r[1] === null) ? null : false;
      if (S.cov !== true && S.phase === 'count') unknown(S.cov === null && P.offline ? 'offline' : '');
    });
  }
  function cancel(why, user) {
    clearTimeout(S.pend);
    var was = S.phase;
    if (was === 'count' || was === 'loading') {
      S.tok++; state('idle', why);
      if (user) show('LiDAR skipped here', false, 1500); else hide();
    }
  }
  function go(why) {
    if (S.phase !== 'count') return;
    var lid = L(), tok = ++S.tok;
    if (!lid || S.cov === false) { unknown(); return; }
    state('loading', why || 'zero'); show('LiDAR loading', false);
    var check = S.cov === true ? Promise.resolve(true) : lid.covers(S.at.tlat, S.at.tlon).then(function (a) {
      return a || lid.covers(S.at.lat, S.at.lon);
    });
    check.then(function (ok) {
      if (tok !== S.tok) return null;
      if (!ok) { unknown(P.offline ? 'offline' : ''); return null; }
      S.cov = true;
      return lid.resume().then(function (on) {
        if (tok !== S.tok) return;
        if (!on) { unknown(); return; }
        fadeIn(tok);
      });
    });
  }
  function fading() { return S.phase === 'fading'; }
  function stopFade() { S.fadeT = 0; }
  function fadeIn(tok) {
    var lid = L();
    if (reduced() || !(CFG.fadeMs > 0)) { lid.gain(1); done(); return; }
    lid.gain(0); S.fadeT = now(); state('fading');
    show('LiDAR fading in', false);
    function done2() { if (tok === S.tok) done(); }
    S.fadeDone = done2;
  }
  function done() { S.fadeT = 0; state('on'); show('LiDAR on', false, 1500); }
  function suspend(why) {
    var was = S.phase;
    cancel(why, false);
    S.fadeT = 0;
    if (was === 'fading' || was === 'on' || was === 'unknown') { S.tok++; state('idle', why); hide(); }
    var lid = L();
    if (lid && !lid.forced && lid.suspend) lid.suspend();
  }

  // per frame: countdown, move check, fade, settle re-arm
  if (P.onFrame) P.onFrame(function () {
    var t = now();
    if (S.phase === 'count') {
      var c = cam();
      if (c && S.at && (dist(S.at, c) > CFG.moveM || Math.abs(c.alt - S.at.alt) > CFG.climbM)) { cancel('move', false); return; }
      var left = Math.max(0, Math.ceil(CFG.seconds - (t - S.t0) / 1000));
      if (left !== S.left) { S.left = left; if (left > 0) { show('LiDAR in ' + left, true); state('count'); } }
      if (left === 0) go('zero');
    } else if (S.phase === 'fading' && S.fadeT) {
      var u = Math.min(1, (t - S.fadeT) / CFG.fadeMs), k = u * u * (3 - 2 * u);
      L().gain(k);
      if (u >= 1 && S.fadeDone) { var f = S.fadeDone; S.fadeDone = null; f(); }
    } else if (S.phase === 'idle' && S.why === 'move' && S.cov === true) {
      // you moved off during the countdown, near LiDAR: settle for 2 s and it counts again
      var c2 = cam();
      if (c2 && (c2.speed || 0) < 0.5) { if (!S.still) S.still = t; else if (t - S.still > CFG.settleMs) { S.why = ''; begin({ source: 'settle' }); } }
      else S.still = 0;
    }
  });

  P.on('arrive', function (i) { schedule(i); });
  P.on('hyperjump:arrive', function (i) { schedule(i); });
  P.on('navigate:arrive', function (i) { schedule(i); });
  P.on('depart', function () { suspend('jump'); });
  P.on('hyperjump:start', function () { suspend('jump'); });
  P.on('navigate:start', function () { suspend('jump'); });
  ['gridatlas:arrive', 'gridatlas:navigate:arrive'].forEach(function (n) { W.addEventListener(n, function (e) { schedule(e && e.detail); }); });
  ['gridatlas:navstart', 'gridatlas:navigate:start'].forEach(function (n) { W.addEventListener(n, function () { suspend('jump'); }); });
  if (P.key) P.key('l', 'LiDAR now (during the countdown)', function () { go('now'); }, { owner: 'arrival', el: '[data-p-arrival="now"]', when: function () { return S.phase === 'count'; } });

  // ------------------------------------------------------------ Highway by default; satellite / street opt-in
  function stored() { try { return localStorage.getItem(KEY); } catch (e) { return null; } }
  function store(v) { try { localStorage.setItem(KEY, v); } catch (e) {} }
  function initial() {
    var hv = P.hash ? P.hash('view') : null, hm = P.hash ? P.hash('mode') : null, ls = stored();
    if (hv === 'highway' || hv === 'wire') return hv;
    if (VIEWS.indexOf(hm) >= 0) return hm;                  // a shared link with #mode=sat opens satellite
    if (VIEWS.indexOf(ls) >= 0 || ls === 'wire') return ls; // the person chose before
    return 'highway';
  }
  function applyView(v, persist) {
    if (v !== 'highway' && v !== 'wire' && VIEWS.indexOf(v) < 0) return S.view;
    var hw = v === 'highway' || v === 'wire';
    S.applying = true;
    try {
      if (v === 'wire') {   // pure dark Highway: core stylised ground, no imagery tiles
        if (P.registerMode && P.mode && P.mode() !== 'grid') P.setMode('grid');
        P.emit('dark:set', { on: true, ground: 'wire' }); S.darkByUs = true;
      } else {              // Highway (addendum 4): satellite near the camera, wire to the horizon; or Satellite / Street
        if (S.darkByUs) { P.emit('dark:set', { on: false }); S.darkByUs = false; }
        var m = v === 'highway' ? 'sat' : v;
        if (P.mode && P.mode() !== m) P.setMode(m);
      }
    } finally { S.applying = false; }
    S.view = v;
    D.documentElement.classList.toggle('p-highway', hw);
    if (persist) store(v);
    P.emit('highway:set', { on: hw, view: v });
    sync();
    return v;
  }
  // any other switch to satellite / street / map (the modes buttons, M key, another module) is an opt-in too
  P.on('mode', function (d) {
    if (S.applying || !d) return;
    if (VIEWS.indexOf(d.name) >= 0 && S.view !== d.name) {
      if (S.darkByUs) { S.applying = true; try { P.emit('dark:set', { on: false }); } finally { S.applying = false; } S.darkByUs = false; }
      S.view = d.name; store(d.name); D.documentElement.classList.remove('p-highway');
      P.emit('highway:set', { on: false, view: d.name }); sync();
    }
  });

  var row = null;
  function sync() {
    if (!row) return;
    Array.prototype.forEach.call(row.querySelectorAll('[data-p-view]'), function (b) {
      b.setAttribute('aria-checked', String(b.getAttribute('data-p-view') === S.view));
    });
  }
  function buildRow() {
    var sec = D.createElement('section');
    sec.className = 'p-sheet-grp p-arrival-view'; sec.setAttribute('data-p-sheet-cat', 'view'); sec.setAttribute('aria-labelledby', 'p-arrival-h');
    sec.innerHTML = '<h3 class="p-sheet-h" id="p-arrival-h">Drone View</h3>' +
      '<div class="p-arrival-views" role="radiogroup" aria-label="Drone View ground">' +
      ['highway', 'wire', 'sat', 'street'].map(function (v) {
        return '<button type="button" role="radio" aria-checked="false" class="p-arrival-v" data-p-view="' + v + '">' + LABEL[v] + '</button>';
      }).join('') + '</div>' +
      '<p class="p-sheet-dim p-arrival-dim">Highway: every grid layer over satellite near you, fading to a dark wireframe at the horizon. Dark: wireframe only, no imagery downloads. Satellite and Street: full imagery or map. LiDAR loads only after you arrive (5 s), only where tiles exist.</p>';
    var first = D.querySelector('#p-sheet [data-p-sheet-cat="view"], [data-p-sheet-cat="view"]');
    if (first && first.parentNode) first.parentNode.insertBefore(sec, first);
    else if (P.hud) { var h = P.hud('top:view', sec); if (!h) return; }
    row = sec;
    sec.addEventListener('click', function (e) {
      var b = e.target && e.target.closest ? e.target.closest('[data-p-view]') : null; if (!b) return;
      var v = b.getAttribute('data-p-view');
      applyView(v, true);
      if (P.note) P.note(LABEL[v] + ' view', 1200);
    });
    sync();
  }

  if (P.ready) P.ready(function () {
    setTimeout(function () { buildRow(); applyView(initial(), false); }, 0);   // after every module's ready (modes restore, dark)
  });

  // QA / lead hooks: numbers and names only
  P.arrival = {
    status: function () { return { phase: S.phase, left: S.left, why: S.why, coverage: S.cov, view: S.view, darkByUs: S.darkByUs }; },
    view: function (v) { return v == null ? S.view : applyView(v, true); },
    config: function (o) { Object.keys(o || {}).forEach(function (k) { if (k in CFG && isFinite(+o[k])) CFG[k] = +o[k]; }); return Object.assign({}, CFG); },
    now: function () { go('now'); }, skip: function () { cancel('skip', true); }
  };
})();
