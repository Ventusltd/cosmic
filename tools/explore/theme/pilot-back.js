/* Pilot module "back" (B03, review R2 item 2 and flight test F02): a way back.

   1. Position history. The pose before every flight you start (GO, SUBS, Fly here, Next, a card's Fly here) is kept,
      in this tab only, with the place you began the session as its first entry. GO shows two rows at the top of its
      "Go to" group: "Back to previous position" and "Back to start", each with where it is and how far. Nothing new
      on the flight screen.
   2. The phone's Back (Android back gesture, iOS edge swipe, browser Back). One history entry of ours sits on top
      while there is something to step back from; never at load, only after you have touched or typed. Back then:
      a sub-panel goes to its category home (as the sheet's ‹), a sheet closes, the phone flight details fold, a
      module's card folds (core PILOT.goBack, the same chain as Esc); with nothing open it flies back one position;
      when nothing is left, Back leaves the page as before. Closing the sheet another way gives our entry back.
      "‹ Explore Code" still leaves in one tap.

   PILOT.posHistory = { list(), back(), start(), canBack(), prev(), first() }   (list() entries: {lat, lon, agl, hdg, pitch, label})
   Needs core PILOT.flyTo, PILOT.on, PILOT.camLL. Uses PILOT.goBack and PILOT.cardMode when the core has them (B03
   core hunk), else steps back through the sheet's own ‹ and close. Distances: PILOT.dist (shared haversine).
   Apache-2.0. */
(function () {
  'use strict';
  var D = document, W = window, P = W.PILOT;
  if (!P) return;
  if (!P.on || !P.flyTo || !P.camLL) return;
  if (P.module) P.module('back', { version: '1', owner: 'B03' });
  var NEAR_M = 300;          // a position closer than this to where you are is not a step back
  var MAX = 12;              // entries kept (the start is never dropped)
  var hist = [], armed = false, isReady = false, acted = false, pushed = false, ignorePop = 0, backDest = null, liveHref = location.href;
  function noop() {}
  function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }
  function dist(a, b) { return P.dist ? P.dist(a.lat, a.lon, b.lat, b.lon) : 6378137 * Math.acos(Math.min(1, Math.sin(a.lat * Math.PI / 180) * Math.sin(b.lat * Math.PI / 180) + Math.cos(a.lat * Math.PI / 180) * Math.cos(b.lat * Math.PI / 180) * Math.cos((b.lon - a.lon) * Math.PI / 180))); }
  function here() {
    var c = P.camLL(); if (!c || !isFinite(c.lat) || !isFinite(c.lon)) return null;
    return { lat: c.lat, lon: c.lon, agl: isFinite(c.agl) ? c.agl : 230, hdg: isFinite(c.hdg) ? c.hdg : 0, pitch: isFinite(c.pitch) ? c.pitch : -0.3 };
  }
  function ref() { return backDest || here(); }   // during a flight back, judge from where it is going
  function nearName(e) {
    var G = P.graph; if (!G || !G.ready || !G.nearest) return '';
    try { var r = G.nearest(e.lat, e.lon); return r && r.node && r.node.name && r.km < 3 ? r.node.name : ''; } catch (x) { return ''; }
  }
  function label(e) { if (!e.label) e.label = nearName(e); return e.label; }

  // ---------------------------------------------------------------- position history
  function arm(p) { if (armed || !p) return; armed = true; p.label = ''; hist = [p]; changed(); }
  function push(p) {
    if (!p) return;
    if (!armed) { arm(p); return; }
    var top = hist[hist.length - 1];
    if (top && dist(top, p) < NEAR_M) return;
    p.label = ''; label(p); hist.push(p);
    if (hist.length > MAX) hist.splice(1, 1);
    changed();
  }
  function prevIdx() {   // newest entry (not the start) far enough from here
    var r = ref(); if (!r) return -1;
    for (var i = hist.length - 1; i >= 1; i--) if (dist(r, hist[i]) >= NEAR_M) return i;
    return -1;
  }
  function startFar() { var r = ref(); return hist.length && r && dist(r, hist[0]) >= NEAR_M; }
  function canBack() { return prevIdx() >= 0 || startFar(); }
  function fly(e, lab) {
    backDest = e;
    var pr;
    try { pr = P.flyTo(e.lat, e.lon, { dist: 0, alt: clamp(e.agl, 15, 12000), hdg: e.hdg, pitch: clamp(e.pitch, -1.45, 0.3), label: lab, source: 'back' }); }
    catch (x) { backDest = null; return false; }
    Promise.resolve(pr).then(function () { backDest = null; changed(); }, function () { backDest = null; changed(); });
    changed();
    return true;
  }
  function back() {
    var i = prevIdx();
    if (i >= 0) { var e = hist[i]; hist.length = i; return fly(e, label(e) ? 'Back near ' + e.label : 'Previous position'); }
    if (startFar()) return toStart();
    return false;
  }
  function toStart() { if (!hist.length) return false; var s = hist[0]; hist.length = 1; return fly(s, 'Back to start'); }

  P.on('depart', function (d) {
    if (d && d.source === 'back') return;
    if (!isReady) return;                 // the load flight (place, deep link) is not a step
    push(here());                         // depart fires before the camera moves: this is the pose you left
  });
  P.on('arrive', function () { liveHref = location.href; if (isReady && !armed) arm(here()); changed(); });
  (P.ready || function (f) { f(); })(function () {
    isReady = true;
    setTimeout(function () { if (!armed) arm(here()); }, 6000);   // no arrival seen: wherever the view settled
  });

  // ---------------------------------------------------------------- GO rows (inside the sheet, never on the flight screen)
  var rows = null;
  function fmtKm(m) { return m < 1000 ? Math.round(m) + ' m' : m < 10000 ? (m / 1000).toFixed(1) + ' km' : Math.round(m / 1000) + ' km'; }
  var PTS = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'];
  function where(e) {
    var r = here(), s = label(e) ? 'near ' + e.label : e.lat.toFixed(4) + ', ' + e.lon.toFixed(4);
    if (r && P.bearing) s += ' · ' + fmtKm(dist(r, e)) + ' ' + PTS[Math.round(((P.bearing(r.lat, r.lon, e.lat, e.lon) % 360) + 360) % 360 / 45) % 8];
    else if (r) s += ' · ' + fmtKm(dist(r, e));
    return s;
  }
  function buildRows() {
    if (rows && D.contains(rows)) return rows;
    var sec = D.querySelector('.p-sheet-home section[data-p-sheet-cat="go"]'); if (!sec) return null;
    rows = D.createElement('div'); rows.className = 'p-back-rows';
    rows.innerHTML =
      '<button type="button" class="p-sheet-row" data-p-back="prev" hidden><span class="p-sheet-row-t">Back to previous position<small></small></span><i aria-hidden="true">‹</i></button>' +
      '<button type="button" class="p-sheet-row" data-p-back="start" hidden><span class="p-sheet-row-t">Back to start<small></small></span><i aria-hidden="true">‹</i></button>';
    var h = sec.querySelector('h3'); sec.insertBefore(rows, h ? h.nextSibling : sec.firstChild);
    rows.addEventListener('click', function (e) {
      var b = e.target.closest ? e.target.closest('[data-p-back]') : null; if (!b) return;
      e.preventDefault(); e.stopPropagation();
      if (P.closePanel) P.closePanel();
      if (b.getAttribute('data-p-back') === 'start') toStart(); else back();
    });
    return rows;
  }
  function renderRows() {
    var el = buildRows(); if (!el) return;
    var pb = el.querySelector('[data-p-back="prev"]'), sb = el.querySelector('[data-p-back="start"]');
    var i = prevIdx(), sf = startFar() && !backDest;
    pb.hidden = i < 0 || !!backDest; if (!pb.hidden) { pb.querySelector('small').textContent = where(hist[i]); pb.setAttribute('aria-label', 'Back to previous position, ' + where(hist[i])); }
    sb.hidden = !sf; if (sf) { sb.querySelector('small').textContent = 'Where this flight began · ' + where(hist[0]); sb.setAttribute('aria-label', 'Back to start, ' + where(hist[0])); }
  }
  function changed() { if (P.openPanelName && P.openPanelName()) renderRows(); ensure(); }

  // ---------------------------------------------------------------- the phone's Back
  function phone() { return W.innerWidth < 900; }
  function cardUp() { return P.cardMode ? P.cardMode() === 'ext' : false; }
  function uiOpen() { return !!(P.openPanelName && P.openPanelName()) || (phone() && D.body.classList.contains('p-hudx')) || cardUp(); }
  function reasons() { return uiOpen() || canBack(); }
  function ensure() {
    if (pushed || !isReady || !acted || !reasons()) return;
    try { liveHref = location.href; history.pushState({ pilotBack: 1 }, '', location.href); pushed = true; } catch (e) {}
  }
  function release() {
    if (!pushed || reasons()) return;
    pushed = false; ignorePop++;
    try { history.back(); } catch (e) { ignorePop--; }
  }
  function closeOne() {
    var bk = D.querySelector('#p-sheet .p-sheet-back');
    if (bk && !bk.hidden && P.openPanelName && P.openPanelName()) { bk.click(); return; }   // sub-panel: to its category home
    if (P.goBack) { P.goBack(); return; }
    if (P.openPanelName && P.openPanelName()) { P.closePanel(); return; }
    var hx = D.getElementById('b-hudx'); if (hx && D.body.classList.contains('p-hudx')) hx.click();
  }
  W.addEventListener('popstate', function () {
    if (ignorePop > 0) { ignorePop--; return; }
    if (!pushed) return;                  // not ours: let the page go
    pushed = false;
    try { history.replaceState(history.state, '', liveHref); } catch (e) {}   // the hash moved on while our entry was on top
    if (uiOpen()) closeOne(); else if (!back()) { try { history.back(); } catch (e) {} return; }   // nothing left: leave, as before
    setTimeout(ensure, 0);
  });
  ['pointerdown', 'keydown'].forEach(function (t) { D.addEventListener(t, function () { acted = true; }, true); });
  P.on('panel', function (d) {
    liveHref = location.href;
    if (d && d.open && d.name === 'menu') renderRows();
    setTimeout(function () { ensure(); release(); }, 0);   // a switch emits close then open: judge the settled state
  });
  P.on('pick', function () { setTimeout(ensure, 0); });
  D.addEventListener('click', function (e) {
    var t = e.target;
    if (t && t.closest && t.closest('#b-hudx, #card')) setTimeout(function () { ensure(); release(); }, 0);
    // "‹ Explore Code" leaves in one tap: step over our entry too
    var bb = t && t.closest ? t.closest('#b-back') : null;
    if (bb && pushed) {
      e.preventDefault(); e.stopImmediatePropagation();
      pushed = false;
      if (history.length > 2 && D.referrer) history.go(-2); else location.href = bb.href;
    }
  }, true);

  // TF15: opened from a GridAtlas card's "3D" in the same tab, a tap on "‹ Explore Code" steps back (pilot.js's click rule:
  // an entry behind and a referrer), which is GridAtlas. The words say where the tap goes; its address and the tap are
  // unchanged. Judged once at ready, before any entry of ours exists. A new tab, Explore Code or another site: unchanged.
  var GA_ORIGINS = /^https:\/\/(gridatlas\.globalgrid2050\.com|ventusltd\.github\.io\/gridatlas)(\/|$)/;
  function labelBackLink() {
    var bb = D.getElementById('b-back'), start = String(P.startURL || location.href);
    if (!bb || !/[?&]source_app=gridatlas(&|#|$)/.test(start) || !(history.length > 1) || !GA_ORIGINS.test(String(D.referrer || ''))) return;
    bb.textContent = '‹ GridAtlas'; bb.setAttribute('aria-label', 'Back to GridAtlas'); bb.setAttribute('title', 'Back to GridAtlas');
  }
  (P.ready || function (f) { f(); })(labelBackLink);

  P.posHistory = {
    list: function () { return hist.map(function (e) { return { lat: e.lat, lon: e.lon, agl: e.agl, hdg: e.hdg, pitch: e.pitch, label: e.label || '' }; }); },
    back: back, start: toStart, canBack: canBack,
    prev: function () { var i = prevIdx(); return i >= 0 ? hist[i] : null; },
    first: function () { return hist[0] || null; },
    _state: function () { return { pushed: pushed, armed: armed, acted: acted, ignorePop: ignorePop }; }
  };
})();
