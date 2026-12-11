/* Pilot module "view" (WP13 / STARVIEW SV-1, owner addenda 6, 7 and 8): the ONE view state of Drone View.
   Views, one radio row in VIEW: Satellite | Grid Highway | Map | Dark navigator | Slate ground.
   - 'sat' Satellite, THE DEFAULT, exactly as the owner's preferred screenshot (addendum 8): core satellite imagery near
     the camera, dark sky, the dark wire ground out to the horizon (pilot-horizon.js), dark chrome. Not restyled here.
   - 'highway' Grid Highway, the dark wireframe view, one tap away (addendum 7 rule 5): pilot-dark's opaque wire ground
     over the core's stylised ground (core mode 'grid', no imagery downloaded), every grid layer on, glow by voltage,
     node beacons and SCADA-style readouts (pilot-highway.js engages the look).
   - 'map' Map: the locally toned satellite basemap (addendum 8). One row of Map styles under it: Dark (satellite
     dark_all, the GridAtlas basemap, default) and Light (light monochrome imagery, a comparison only, drawn dimmed by this
     module's 'view-dim' layer; GridAtlas itself uses no lighter satellite style, see pilot-modes.js). The OpenStreetMap
     standard tiles are gone; the credit line follows the source in use (pilot-modes.js).
   - 'nav' Dark navigator (TF1; owner 00:51 and 00:53, 7 December 2026: "Especially I love the dark view navigator mode";
     "add them as additional layers and additional views"): the Satellite view with its imagery switched off, so the
     stylised grid on procedural ground, exactly the look shown offline, even with a network (PILOT.imagery(false): no
     imagery tile is asked for; the credit says "Imagery off: stylised grid").
   - 'slate' Slate ground (TF1): imagery off on the procedural slate surface with a horizon haze (PILOT.groundStyle
     ('slate')), land and sea from 10 km up (pilot-ground.js). Words for both from TF20 (VIEW_WORDS, pkg/TF20-2).
   - Always dark (addendum 7 rule 2): the chrome, sky and bare ground beyond the tiles stay dark in every view and
     style; colours follow GridAtlas (pilot-highway.css records the palette and repo@sha).
   - One storage key, 'pilot.view': 'sat' | 'highway' | 'map' | 'map;map=light'. At start a remembered light style is
     NOT restored and an old street choice ('street', 'map;map=street', or 'p-highway'='0' with pilot.mode 'street')
     is rewritten to Satellite: the app opens on Satellite (addendum 7 rule 3, addendum 8) unless the link says
     otherwise. Old values 'highway:dark', 'highway;ground=wire' and stage 2's 'wire' read as 'highway'; the old key 'p-highway' is removed.
   - Start: URL first (#view=highway, ?mode=highway, #mode=highway or hwy=1: Grid Highway; #view= / ?view= sat | map,
     #mode= / ?mode= sat | map | light: that view; #map=dark|light: the Map style; hwy=0 or a street word: Satellite),
     then the stored choice (never light, never street), else Satellite.
   - The URL carries the remembered choice: #view=highway|map and #map=light (defaults left out).
   - PILOT.view.set(v, {persist: false}) changes the view for now and leaves the stored choice and the URL alone
     (landmark arrivals frame in Satellite without changing what the person chose). Any other set is remembered.
   - A base view chosen elsewhere (key M, another module calling PILOT.setMode) becomes the view and is remembered.
   Key Y cycles the views. "Back to star view" sits in the same section (PILOT.highway.star()).
   Events out: 'view:change' {view, style, imagery, persist}; 'view:compose' {imagery: 'full' | 'off'} (Satellite and
   Map 'full', Grid Highway 'off'). Event in: 'view:set' {view, persist, style}.
   Handle: PILOT.view = { get(), set(v, opts), style(s?, opts), compose(), views, styles, status() }. No window globals.
   Never loads LiDAR; never fetches anything itself. Licence: as the theme (Apache-2.0). */
(function () {
  'use strict';
  if (!window.PILOT) return;
  var P = window.PILOT, D = document;
  if (!P.on || !P.emit) return;
  P.module('view', { version: '2', owner: 'WP13 (SV-1)' });

  var KEY = 'pilot.view', OLD_KEY = 'p-highway', DEFAULT = 'sat';
  var VIEWS = ['sat', 'highway', 'map', 'nav', 'slate'], STYLES = ['dark', 'light'];
  var LABEL = { sat: 'Satellite', highway: 'Grid Highway', map: 'Map', nav: 'Dark navigator', slate: 'Slate ground' };
  var SUB = { sat: 'default', highway: 'dark wireframe', map: 'Monochrome', nav: 'stylised grid, no imagery', slate: 'procedural, horizon haze' };
  var NO_IMAGERY = { nav: 1, slate: 1 };   // TF1: views drawn over the Satellite mode with its imagery switched off
  var STYLE_LABEL = { dark: 'Dark', light: 'Light' };
  var STYLE_MODE = { dark: 'map', light: 'light' };   // pilot-modes.js source names
  var HELP = 'Satellite (default): imagery near the camera, dark wireframe out to the horizon. ' +
    'Grid Highway: dark wireframe with every grid layer, no imagery downloads. ' +
    'Map: dark monochrome satellite imagery; Light is a dimmed comparison. ' +
    'Dark navigator: stylised grid on procedural ground, no imagery; the offline default. ' +
    'Slate ground: procedural surface with horizon haze, on the terrain model (not LiDAR). LiDAR loads only after you arrive, never in flight.';
  var S = { view: null, style: 'dark', applying: false, started: false, pending: null };

  // ------------------------------------------------------------ storage (one key) and older values
  function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* private mode */ } }
  function lsDel(k) { try { localStorage.removeItem(k); } catch (e) { /* private mode */ } }
  function enc(v, style) { return v + (v === 'map' && style && style !== 'dark' ? ';map=' + style : ''); }
  function fromName(n) {   // a view or mode name as this module, older code and links wrote it
    if (n === 'highway' || n === 'sat' || n === 'map' || n === 'nav' || n === 'slate') return { view: n };
    if (n === 'light') return { view: 'map', style: 'light' };
    if (n === 'street') return { view: DEFAULT, street: true };   // the OpenStreetMap tiles are gone: the default view
    return null;
  }
  function parse(str) {
    if (!str) return null;
    if (str === 'highway:dark' || str === 'wire') return { view: 'highway' };   // the stage 2 Dark value means the dark wireframe
    var parts = String(str).split(';'), o = fromName(parts[0]);
    if (!o) return null;
    parts.slice(1).forEach(function (kv) {
      var x = kv.split('=');
      if (x[0] === 'map' && x[1] === 'street') o = { view: DEFAULT, street: true };
      else if (x[0] === 'map' && STYLES.indexOf(x[1]) >= 0 && o.view === 'map') o.style = x[1];
    });
    return o;
  }
  function stored() {   // what the start may restore: never a light style, never the old street tiles
    var raw = lsGet(KEY), got = parse(raw), old = lsGet(OLD_KEY);
    if (!got && old != null) got = old === '0' ? (fromName(lsGet('pilot.mode')) || { view: DEFAULT }) : { view: 'highway' };
    if (old != null) lsDel(OLD_KEY);
    if (!got) return null;
    if (got.street) { lsSet(KEY, DEFAULT); return { view: DEFAULT }; }   // a street choice migrates to the default view
    if (got.style === 'light') return { view: DEFAULT };                 // a light style is never restored at start
    var e = enc(got.view, got.style); if (e !== raw) lsSet(KEY, e);       // rewrite older values once
    return got;
  }

  // ------------------------------------------------------------ URL rules
  // The link as it was loaded, read before any module's ready writes its own words into the hash (pilot-modes.js
  // writes #mode= when it restores its last source): only what the person's link said decides the start.
  var URL0 = { search: location.search, hash: location.hash };
  function hash0(k) {
    var m = new RegExp('[#&]' + k + '=([^&]*)').exec(URL0.hash); if (!m) return null;
    try { return decodeURIComponent(m[1]); } catch (e) { return m[1]; }
  }
  function q(re) { return re.test(URL0.search + URL0.hash); }
  function urlView() {
    var hv = hash0('view'), hm = hash0('mode'), hs = hash0('map'), o = null;
    if (hv === 'highway' || q(/[?&#]mode=highway(?:[&#]|$)/) || q(/[?&#]hwy=1(?:[&#]|$)/)) o = { view: 'highway' };
    else {
      var sv = /[?&]view=(sat|map|nav|slate|street)(?:[&#]|$)/.exec(URL0.search), sm = /[?&]mode=(sat|map|light|street)(?:[&#]|$)/.exec(URL0.search);
      o = fromName(hv) || fromName(hm) || (sv && fromName(sv[1])) || (sm && fromName(sm[1])) || (q(/[?&#]hwy=0(?:[&#]|$)/) ? { view: DEFAULT } : null);
    }
    if (STYLES.indexOf(hs) >= 0) { o = o || { view: 'map' }; if (o.view === 'map' && !o.style) o.style = hs; }
    return o;
  }
  function stripUrl() {   // one-shot words are not kept in the address bar: the view itself is
    if (P.hash) {
      var hm = P.hash('mode');
      if (hm === 'highway' || hm === 'street') P.hash('mode', null);
      if (P.hash('hwy') != null) P.hash('hwy', null);
      if (P.hash('view') === 'street') P.hash('view', null);
    }
    var rx = /([?&])(?:mode=highway|mode=street|view=street|hwy=[01])(&|$)/g;
    if (rx.test(location.search)) {
      var s = location.search.replace(rx, function (m0, a, b) { return b ? a : ''; }).replace(/[?&]$/, '');
      try { history.replaceState(null, '', location.pathname + s + location.hash); } catch (e) { /* sandboxed */ }
    }
  }
  function writeUrl() {
    if (!P.hash) return;
    P.hash('view', S.view === DEFAULT ? null : S.view);
    P.hash('map', S.view === 'map' && S.style !== 'dark' ? S.style : null);
  }

  // ------------------------------------------------------------ the light comparison is drawn dimmed (addendum 7 rule 4)
  // One multiply pass over the ground (order 2: above the tiles, under the horizon wire and every grid layer), so a
  // light basemap reads at about a third of its brightness under the dark chrome. No per-tile filter.
  var dim = { id: 'view-dim', title: 'Map light comparison, dimmed', order: 2, visible: false,
    draw: function (g, v) {
      g.save(); g.globalCompositeOperation = 'multiply'; g.fillStyle = 'rgb(84,92,100)'; g.fillRect(0, 0, v.w, v.h);
      g.globalCompositeOperation = 'source-over'; g.fillStyle = 'rgba(2,6,10,0.28)'; g.fillRect(0, 0, v.w, v.h); g.restore();
    } };
  if (P.addLayer) P.addLayer(dim);

  // ------------------------------------------------------------ apply
  function imagery() { return S.view === 'highway' || NO_IMAGERY[S.view] ? 'off' : 'full'; }
  function wantMode() { return S.view === 'highway' ? 'grid' : S.view === 'map' ? STYLE_MODE[S.style] : 'sat'; }
  function apply(v, o) {
    o = o || {};
    var n = fromName(v); if (!n) return S.view;
    var persist = o.persist !== false;
    var style = n.view === 'map' ? (STYLES.indexOf(o.style) >= 0 ? o.style : n.style || S.style) : S.style;
    S.view = n.view; S.style = style;
    S.applying = true;
    try {
      if (P.highway && P.highway.engage) {
        if (S.view === 'highway') P.highway.engage(true, { ground: 'wire' });
        else P.highway.engage(false);
      }
      if (P.setMode && P.mode && P.mode() !== wantMode()) P.setMode(wantMode());
      if (P.imagery) P.imagery(!NO_IMAGERY[S.view]);                              // TF1: Dark navigator and Slate ground draw no imagery
      if (P.groundStyle) P.groundStyle(S.view === 'slate' ? 'slate' : 'grid');   // the stylised grid everywhere else, as before
      if (P.hash && P.hash('mode')) P.hash('mode', null);   // the view words carry the choice; no second copy in #mode
    } finally { S.applying = false; }
    var light = S.view === 'map' && style === 'light';
    dim.visible = light;
    D.documentElement.classList.toggle('p-view-highway', S.view === 'highway');
    D.documentElement.classList.toggle('p-view-map', S.view === 'map');
    D.documentElement.classList.toggle('p-view-light', light);
    if (persist) { lsSet(KEY, enc(S.view, style)); writeUrl(); }
    sync();
    P.emit('view:compose', { imagery: imagery() });
    P.emit('view:change', { view: S.view, style: S.view === 'map' ? style : null, imagery: imagery(), persist: persist });
    return S.view;
  }
  function set(v, o) {
    if (!S.started) { S.pending = [v, o]; return v; }   // before start: applied right after the first view
    return apply(v, o);
  }
  function setStyle(st, o) {
    if (st == null) return S.style; o = o || {};
    if (STYLES.indexOf(st) < 0) return S.style;
    apply('map', { style: st, persist: o.persist }); return S.style;
  }
  // a base view chosen elsewhere (key M, a module calling setMode) is the person's choice too
  var STYLE_OF = { map: 'dark', light: 'light' };
  P.on('mode', function (d) {
    if (S.applying || !S.started || !d || d.name === wantMode()) return;
    var n = d.name;
    if (n === 'sat') apply('sat');
    else if (STYLE_OF[n]) apply('map', { style: STYLE_OF[n] });
    else if (n === 'grid') apply('highway');
  });
  P.on('view:set', function (d) { if (d && d.view) set(d.view, { persist: d.persist, style: d.style }); });

  // ------------------------------------------------------------ VIEW: one radio row; Map styles under Map; star view
  var row = null;
  function radios(sel, attr, cur) {
    Array.prototype.forEach.call(row.querySelectorAll(sel), function (b) {
      var on = b.getAttribute(attr) === cur; b.setAttribute('aria-checked', String(on)); b.tabIndex = on ? 0 : -1;
    });
  }
  function sync() {
    if (!row) return;
    radios('[data-p-view]', 'data-p-view', S.view);
    radios('[data-p-view-style]', 'data-p-view-style', S.style);
    var ms = row.querySelector('[data-p-view-styles]');
    if (ms) ms.hidden = S.view !== 'map';
  }
  function build() {
    if (row) return;
    var sec = D.createElement('section');
    sec.className = 'p-sheet-grp p-view'; sec.setAttribute('data-p-sheet-cat', 'view'); sec.setAttribute('aria-labelledby', 'p-view-h');
    sec.innerHTML = '<h3 class="p-sheet-h" id="p-view-h">Drone View</h3>' +
      '<div class="p-view-row" role="radiogroup" aria-label="Drone View ground" data-p-view-row aria-keyshortcuts="Y">' + VIEWS.map(function (v) {
        return '<button type="button" role="radio" aria-checked="false" class="p-view-r" data-p-view="' + v + '">' + LABEL[v] +
          '<small>' + SUB[v] + '</small></button>';
      }).join('') + '</div>' +
      '<div class="p-view-row p-view-styles" role="radiogroup" aria-label="Map style" data-p-view-styles>' + STYLES.map(function (s) {
        return '<button type="button" role="radio" aria-checked="false" class="p-view-r" data-p-view-style="' + s + '">' + STYLE_LABEL[s] + '</button>';
      }).join('') + '</div>' +
      '<button type="button" class="p-sheet-row p-view-star" data-p-view-star>' +
        '<span class="p-sheet-row-t">Back to star view<small>900 m up, looking 28 degrees down</small></span><i aria-hidden="true">›</i></button>' +
      '<p class="p-sheet-dim p-view-help">' + HELP + '</p>';
    var first = D.querySelector('#p-sheet [data-p-sheet-cat="view"], [data-p-sheet-cat="view"]');
    if (first && first.parentNode) first.parentNode.insertBefore(sec, first);
    else if (P.hud) { var h = P.hud('top:view', sec); if (!h) return; }
    row = sec;
    sec.addEventListener('click', function (e) {
      var t = e.target && e.target.closest ? e.target : null; if (!t) return;
      var b = t.closest('[data-p-view]');
      if (b) { var v = b.getAttribute('data-p-view'); apply(v); if (P.note) P.note(LABEL[v] + ' view', 1200); return; }
      var st = t.closest('[data-p-view-style]');
      if (st) { setStyle(st.getAttribute('data-p-view-style')); if (P.note) P.note('Map: ' + STYLE_LABEL[S.style], 1200); return; }
      if (t.closest('[data-p-view-star]') && P.highway && P.highway.star) P.highway.star().catch(function () {});
    });
    sec.addEventListener('keydown', function (e) {   // arrow keys move within a radio row (WAI-ARIA radio group)
      var d = e.key === 'ArrowRight' || e.key === 'ArrowDown' ? 1 : e.key === 'ArrowLeft' || e.key === 'ArrowUp' ? -1 : 0; if (!d) return;
      var t = e.target && e.target.closest ? e.target : null; if (!t) return;
      var b = t.closest('[data-p-view]'), st = t.closest('[data-p-view-style]'), list, attr, cur;
      if (b) { list = VIEWS; attr = 'data-p-view'; cur = b.getAttribute(attr); }
      else if (st) { list = STYLES; attr = 'data-p-view-style'; cur = st.getAttribute(attr); }
      else return;
      e.preventDefault();
      var nx = list[(list.indexOf(cur) + d + list.length) % list.length];
      if (b) apply(nx); else setStyle(nx);
      var nb = row.querySelector('[' + attr + '="' + nx + '"]'); if (nb) nb.focus();
    });
    D.documentElement.classList.add('p-view-ready');   // pilot-highway.css hides the second view control (modes MAP · SAT · LIGHT)
    sync();
  }

  try {
    P.key('y', 'cycle the views (Satellite, Grid Highway, Map, Dark navigator, Slate ground)', function () {
      var v = VIEWS[(VIEWS.indexOf(S.view) + 1) % VIEWS.length]; apply(v); if (P.note) P.note(LABEL[v] + ' view', 1200);
    }, { owner: 'view', el: '[data-p-view-row]' });
  } catch (e) { /* key taken: the row still works */ }

  function start() {
    if (S.started) return;
    var u = urlView(), st = stored(), o = u || st || { view: DEFAULT };
    S.started = true;
    stripUrl();
    build();
    apply(o.view, { style: o.style || 'dark', persist: false });
    if (S.pending) { var p = S.pending; S.pending = null; apply(p[0], p[1]); }
  }
  if (P.ready) P.ready(function () { setTimeout(start, 0); });   // after every module's ready (modes restore, dark)

  P.view = {
    get: function () { return S.view; },
    set: set,
    style: setStyle,
    compose: imagery,
    views: VIEWS.slice(),
    styles: STYLES.slice(),
    status: function () { return { view: S.view, style: S.style, imagery: imagery(), stored: lsGet(KEY), mode: P.mode ? P.mode() : null, started: S.started }; }
  };
})();
