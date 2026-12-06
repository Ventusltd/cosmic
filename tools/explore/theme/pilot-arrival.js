/* Drone View: ARRIVAL (Grid Highway lane ARRIVAL, TMINUS-05). Two owner rules (Grid Highway brief, addenda 1 and 4):
   1. The view (Satellite | Grid Highway | Map) is pilot-view.js (PILOT.view, one key 'pilot.view'); this module
      only waits for arrivals. P.arrival.view() reads or sets it through PILOT.view for older callers.
   2. LiDAR waits: after every arrival (navigate / hyperjump, Fly here, a place, any PILOT.flyTo) a small see-through
      "LiDAR in 5" countdown shows under the HUD. At zero pilot-lidar.js resumes and its heights fade into the ground over
      1.5 s (no fade under reduced motion). Moving away, a new jump or Skip cancels it, so nothing is fetched for a place
      you have left; Now loads at once (key L too). Where the LiDAR index lists no tiles, or it cannot be read (offline,
      not built), nothing is shown over the view and nothing is fetched; the flight details say so in plain words.
   Events listened: PILOT 'arrive' / 'depart' (core, every flight), 'hyperjump:start' / 'hyperjump:arrive' (lane
   HYPERJUMP), 'navigate:start' / 'navigate:arrive', and window 'gridatlas:navstart' / 'gridatlas:arrive' /
   'gridatlas:navigate:arrive' (shared navigate contract). Repeats for one arrival collapse into one countdown; mid-route
   hops of a network jump (body.p-hj-busy) never start one.
   Emits: 'arrival:state' {phase, left, why}.
   Plain script, no libraries, no external hosts. Owner: TMINUS-05. Licence: as the theme (Apache-2.0). */
(function () {
  'use strict';
  var W = window, D = document, P = W.PILOT;
  if (!P) return;
  if (!P.on) return;
  if (P.module) P.module('arrival', { version: '1', owner: 'TMINUS-05' });
  P.lidarGated = true;   // informative: pilot-lidar.js is gated by default (no streaming on load; ?lidar=1 still forces it on)

  var CFG = { seconds: 5, fadeMs: 1500, moveM: 40, climbM: 25, settleMs: 2000 };
  var S = { phase: 'idle', tok: 0, t0: 0, left: 0, at: null, why: '', pend: 0, fadeT: 0, hideT: 0, cov: null,
            still: 0 };

  function reduced() { return !!P.reduced; }
  function now() { return W.performance ? performance.now() : Date.now(); }
  function L() { return P.lidar || null; }
  function cam() { try { return P.camLL ? P.camLL() : null; } catch (e) { return null; } }
  function dist(a, b) { return P.dist ? P.dist(a.lat, a.lon, b.lat, b.lon) : Infinity; }

  // ------------------------------------------------------------ the pill (see-through, under the HUD)
  var pill = D.createElement('div');
  pill.id = 'p-arrival'; pill.className = 'p-arrival'; pill.hidden = true; pill.setAttribute('data-p-zone', 'top');
  pill.innerHTML = '<span class="p-arrival-t" role="status" aria-live="polite"></span>' +
    '<button type="button" class="p-arrival-b" data-p-arrival="now" title="Load LiDAR now">Now</button>' +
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
  // N3 (FLUID-5, owner addendum 19): a chip that said only that LiDAR was unknown came up on every arrival and told a newcomer nothing.
  // Where there is no detailed ground survey to load, nothing is shown over the view. The fact stays, in plain words, as
  // one line in the flight details (tap the HUD strip): not known is still said as not known, never as none.
  // Three different facts, each said as what it is: the index lists nothing here (none published for this place); the site
  // itself answered that it has no index at all (HTTP 404, the live site until its publishing workflow gains that step: not
  // published on this site); no answer (not known).
  var WORDS = { none: 'Detailed ground (1 m LiDAR survey): none published for this place', unknown: 'Detailed ground (1 m LiDAR survey): not known for this place',
                site: 'Detailed ground (1 m LiDAR survey): not published on this site' };
  function line(text) { if (P.hud) P.hud('status:lidar', text || null); }
  function unknown(extra) {
    S.tok++; state('unknown'); hide();
    var lid = L(), st = null; try { st = lid && lid.status ? lid.status() : null; } catch (e) { st = null; }
    line(S.cov === false ? WORDS.none : S.cov === null && st && st.indexHttp === 404 ? WORDS.site
      : WORDS.unknown + (extra ? ' (' + (extra === 'offline' ? 'no connection' : extra) + ')' : ''));
  }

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
    S.left = CFG.seconds; state('count', info.source || 'arrive'); line(null);
    // the countdown is shown once the index says there is a survey here: no chip that comes up and goes where there is none
    // coverage: index only (a few kB, once). The point you look at or the point you stand on.
    Promise.all([lid.covers(lat, lon), lid.covers(c.lat, c.lon)]).then(function (r) {
      if (tok !== S.tok) return;
      S.cov = r[0] || r[1] ? true : (r[0] === null || r[1] === null) ? null : false;
      if (S.phase !== 'count') return;
      if (S.cov !== true) unknown(S.cov === null && P.offline ? 'offline' : '');
      else if (S.left > 0) show('LiDAR in ' + S.left, true);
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
    line(null);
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
      if (left !== S.left) { S.left = left; if (left > 0) { if (S.cov === true) show('LiDAR in ' + left, true); state('count'); } }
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

  // QA / lead hooks: numbers and names only
  P.arrival = {
    status: function () { return { phase: S.phase, left: S.left, why: S.why, coverage: S.cov, view: P.view ? P.view.get() : null }; },
    view: function (v) { return !P.view ? null : v == null ? P.view.get() : P.view.set(v); },   // the view is pilot-view.js
    config: function (o) { Object.keys(o || {}).forEach(function (k) { if (k in CFG && isFinite(+o[k])) CFG[k] = +o[k]; }); return Object.assign({}, CFG); },
    now: function () { go('now'); }, skip: function () { cancel('skip', true); }
  };
})();
