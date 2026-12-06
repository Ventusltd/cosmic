/* Drone View build stamp and data copy line (B09; reviews R8 items 2 and 4).
   - Which build this page is: inject.py stamps <meta name="pilot-build" content="<40-hex sha>" data-built="<UTC>"> into
     the page and writes pilot/build.json with the same values. A local build says "unknown" (unknown, never zero).
     PILOT.build = { sha, short, built_utc, line(), state(), check() }.
   - MORE > About gets one line, e.g. "Build dd15421, 6 Dec 15:25 UTC". No new button.
   - Newer build live: when the page becomes visible again, and at most every 10 minutes, build.json is fetched with
     cache: 'no-store'. If its sha differs from this page's, one quiet line goes through the existing HUD alert:
     "New version available: tap to reload". It is never shown while a flight, follow, route or jump owns the camera
     (it waits for the hover), shown once per new build, and the page never reloads by itself: only a tap reloads.
     ?offline=1 never fetches: the line reads "(update check: unknown)".
   - Which copy served the grid (R8 item 4): when the GridAtlas data came from the pinned GitHub raw copy rather than the
     GridAtlas domain, the credit line says so: "Grid data: GridAtlas, GitHub copy 98b5004". Reads WP03's
     PILOT.data.status() and 'data:host' event; does nothing when they are absent.
   Licence: Apache-2.0 (as the theme). */
(function () {
  'use strict';
  var W = window, D = document, P = W.PILOT;
  if (!P) return;
  if (P.module) P.module('stamp', { version: '1', owner: 'B09' });

  var CHECK_MS = 600000, FETCH_MS = 8000, WAIT_MS = 4000;
  var UPDATE_TEXT = 'New version available: tap to reload';
  var SHA = /^[0-9a-f]{40}$/, MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

  function readMeta() {
    var m = D.querySelector('meta[name="pilot-build"]'), sha = m ? String(m.getAttribute('content') || '').toLowerCase() : '';
    var t = m ? String(m.getAttribute('data-built') || '') : '';
    return { sha: SHA.test(sha) ? sha : 'unknown', built_utc: /^\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d)?Z$/.test(t) ? t : 'unknown' };
  }
  function when(t) {
    var d = new Date(t); if (!isFinite(d.getTime())) return '';
    var p2 = function (n) { return (n < 10 ? '0' : '') + n; };
    return d.getUTCDate() + ' ' + MON[d.getUTCMonth()] + ' ' + p2(d.getUTCHours()) + ':' + p2(d.getUTCMinutes()) + ' UTC';
  }
  var page = readMeta();
  // live: null = not checked; {sha} = what build.json said; 'error' = the check failed
  var S = { live: null, checked: 0, shownFor: null, pending: null, waitT: 0, inflight: null };

  function state() {
    if (P.offline || S.live === 'error' || !S.live) return 'unknown';
    if (page.sha === 'unknown' || S.live.sha === 'unknown') return 'unknown';
    return S.live.sha === page.sha ? 'current' : 'newer';
  }
  function line() {
    var s = page.sha === 'unknown' ? 'Build unknown' : 'Build ' + page.sha.slice(0, 7) + (page.built_utc !== 'unknown' ? ', ' + when(page.built_utc) : '');
    var st = state();
    return s + (st === 'newer' ? '. ' + UPDATE_TEXT : st === 'current' ? ' (latest)' : ' (update check: unknown)');
  }

  // ---- the About line (MORE > About, before the Add to Home Screen hint); filled again after every check
  function aboutEl() {
    var el = D.querySelector('[data-p-build]');
    if (el) return el;
    var hint = D.querySelector('[data-p-a2hs]'), sec = hint ? hint.parentNode : D.querySelector('[aria-labelledby="p-sheet-h-about"]');
    if (!sec) return null;
    el = D.createElement('p'); el.className = 'p-sheet-dim p-stamp-line'; el.setAttribute('data-p-build', '');
    sec.insertBefore(el, hint || null);
    el.addEventListener('click', function () { if (state() === 'newer') reload(); });
    return el;
  }
  function render() {
    var el = aboutEl(); if (!el) return;
    el.textContent = line();
    var newer = state() === 'newer';
    el.setAttribute('role', newer ? 'button' : 'note');
    if (newer) el.setAttribute('tabindex', '0'); else el.removeAttribute('tabindex');
    el.style.cursor = newer ? 'pointer' : '';
  }

  // ---- who owns the camera: no update line during a flight, follow, SatNav route or jump
  function busy() {
    try {
      if (typeof P.busy === 'function' ? P.busy() : P.busy === true) return true;
      if (P.flying && P.flying()) return true;
      if (P.hyperjump && P.hyperjump.busy && P.hyperjump.busy()) return true;
      var n = P.nav && P.nav.state && P.nav.state(); if (n && n.following && !n.paused && !n.arrived) return true;
    } catch (e) {}
    return false;
  }
  function reload() { try { W.location.reload(); } catch (e) {} }
  function alertEl() { return D.getElementById('hud-alert'); }
  function offer() {
    clearTimeout(S.waitT); S.waitT = 0;
    if (!S.pending || S.shownFor === S.pending) { S.pending = null; return; }
    if (D.hidden || busy()) { S.waitT = setTimeout(offer, WAIT_MS); return; }   // wait for the hover
    S.shownFor = S.pending; S.pending = null;
    if (P.hudAlert) P.hudAlert(UPDATE_TEXT, 20000);
    P.emit('build:newer', { sha: S.shownFor, page: page.sha });
  }
  var al = alertEl();
  if (al) al.addEventListener('click', function () { if (al.textContent === UPDATE_TEXT) reload(); });
  P.on('arrive', function () { if (S.pending) offer(); });

  // ---- the check
  function check(force) {
    if (P.offline) { render(); return Promise.resolve(state()); }   // ?offline=1 never asks: the check stays unknown
    if (S.inflight) return S.inflight;
    if (!force && S.checked && Date.now() - S.checked < CHECK_MS) return Promise.resolve(state());
    S.checked = Date.now();
    var ctl = W.AbortController ? new AbortController() : null, tm = setTimeout(function () { if (ctl) ctl.abort(); }, FETCH_MS);
    S.inflight = fetch('build.json', { cache: 'no-store', signal: ctl ? ctl.signal : undefined }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    }).then(function (d) {
      var sha = d && typeof d.sha === 'string' ? d.sha.toLowerCase() : '';
      S.live = { sha: SHA.test(sha) ? sha : 'unknown', built_utc: d && d.built_utc || 'unknown' };
    }, function () { S.live = 'error'; }).then(function () {
      clearTimeout(tm); S.inflight = null; render();
      if (state() === 'newer' && S.shownFor !== S.live.sha) { S.pending = S.live.sha; offer(); }
      return state();
    });
    return S.inflight;
  }
  D.addEventListener('visibilitychange', function () { if (!D.hidden) check(false); });
  setInterval(function () { if (!D.hidden) check(false); }, CHECK_MS);

  // ---- which copy served the grid (R8 item 4)
  var GA_COPY = 'ga-copy';
  function copyLine(host) {
    var d = P.data || {}, raw = d.GA_RAW || '', m = /\/gridatlas\/([0-9a-f]{40})\//.exec(raw);
    if (!host || !d.GA || host === d.GA) return null;
    if (raw && host === raw) return 'Grid data: GridAtlas, GitHub copy ' + (m ? m[1].slice(0, 7) : 'unknown');
    if (d.GA_FALLBACK && host === d.GA_FALLBACK) return 'Grid data: GridAtlas, old address (GitHub Pages)';
    return null;
  }
  function servedBy() { try { return P.data && P.data.status ? P.data.status().host : null; } catch (e) { return null; } }
  function copyCredit(host) { if (P.credit) P.credit(GA_COPY, copyLine(host)); }
  P.on('data:host', function (e) { copyCredit(e && e.host); });
  if (P.data) P.data.servedBy = servedBy;

  P.build = { sha: page.sha, short: page.sha === 'unknown' ? 'unknown' : page.sha.slice(0, 7), built_utc: page.built_utc,
    line: line, state: state, check: function () { return check(true); }, text: UPDATE_TEXT, copyLine: copyLine,
    _busy: busy };
  P.ready(function () {
    render(); copyCredit(servedBy());
    setTimeout(function () { check(false); }, 3000);   // after the first screen, not competing with it
  });
})();
