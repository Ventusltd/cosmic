/* Pilot command sheet (declutter lane SHEET, GANGWAY-46). One LAYERS button opens one sheet that holds every command
   group: search (Go to merged in), View (MAP / SAT / STREET, RELIEF, DARK and its chips), Find substations (with the
   UKPN secondaries layer switch and site list inside it), Grid, Vicinity, REPD sites, Lightning, Places (previous,
   card, next), any other panel a module registers, and Credits. Only one panel is open at a time: the sheet is the
   core #p-sheet, and this file registers its home view as the panel 'menu'.

   Pattern from GridAtlas (Ventusltd/gridatlas, Apache-2.0): the bottom-right LAYERS toggle (#gridatlas-dash-toggle in
   atlas/modules/202611222130-sld-without-layout.js and 202611222343-vicinity-controls-rescue.js) and the menu panel
   rows and group headings (atlas/modules/202609031958-menu-bar.js .gm-panel / .gm-layer-group), adapted and modified.
   Controls are MOVED, never cloned (GridAtlas move()): the modules' own buttons and listeners keep working.

   Needs core pilot.js with the SHEET core patch (PILOT.panelTabs, PILOT.panels, PILOT.hudRoute, PILOT.openPanelName,
   panel option {tab:false}). Without it the file does nothing and the old tab row stays (fail soft).
   Load it right after pilot.js, before the modules, so no tab is ever drawn; it also works when loaded last.
   Apache-2.0. */
(function () {
  'use strict';
  var D = document, W = window, P = W.PILOT;
  if (!P) return;
  if (!P.panel || !P.panelTabs || !P.hudRoute || !P.panels) {
    try { console.warn('PILOT sheet: core without panelTabs/hudRoute; keeping the tab row'); } catch (e) {}
    return;
  }
  if (P.module) P.module('sheet', { version: '1', owner: 'GANGWAY-46' });
  var esc = P.esc;
  var MENU = 'menu', MENU_TITLE = 'MENU';
  var CATS = [['go', 'GO', 'Search, places and SatNav'], ['view', 'VIEW', 'Grid Highway, base map and dark grid'], ['subs', 'SUBS', 'Find substations and UKPN secondaries'],
    ['grid', 'GRID', 'Grid lines, REPD sites, vicinity and lightning'], ['more', 'MORE', 'News, credits and about']];
  var cat = 'go';
  // groups of the home view, in order. Panels not named here and not hidden go under "More".
  var LAYER_ROWS = [['grid', 'Grid'], ['repd', 'REPD sites'], ['lightning', 'Lightning']];   // Vicinity lives under SUBS (owner rule)
  // GRID on/off switches relayed to the module's own control (GridAtlas proxy rule: original.click(), never a copy)
  // state comes from the drawn layer itself (true state), the module's control only as a fallback
  function layerOn(id, o, dom) { var l = P.layer && P.layer(id); return l ? l.visible !== false : dom(o); }
  var RELAY = { repd: ['.p-repd-tog input[type=checkbox]', function (o) { return layerOn('repd', o, function (x) { return !!x.checked; }); }, 'REPD sites on map'],
    lightning: ['[data-p-lightning="toggle"]', function (o) { return layerOn('lightning', o, function (x) { return x.getAttribute('aria-pressed') === 'true'; }); }, 'Lightning archive on map'] };
  var OWNED = { menu: 1, goto: 1, nav: 1, keys: 1, ukpn: 1, credits: 1, subfind: 1, grid: 1, vicinity: 1, repd: 1, lightning: 1 };
  var FIND_HINT = 'Postcode, town or name · nearest list · kV · radius · UKPN secondaries';

  P.panelTabs(false);                 // every panel, now and later, lives only in the sheet
  D.body.classList.add('p-sheet-on');

  // ------------------------------------------------------------ home view (the 'menu' panel)
  var home = D.createElement('div'); home.className = 'p-sheet-home';
  // Drone View UI v2 (UI2-LEAD): the home view is split into five categories, one bottom-row button each
  // (GridAtlas mobile: SATNAV | GRID | SUBS | LAYERS). A category button opens the one sheet showing only its groups.
  home.innerHTML =
    '<form class="p-sheet-search p-sheet-grp" data-p-sheet-cat="go" data-p-zone="search" role="search" autocomplete="off" data-p-sheet-search>' +
      '<label class="p-sheet-sr" for="p-sheet-q">Go to a place, postcode, coordinate or grid reference, or find substations near it</label>' +
      '<div class="p-sheet-search-row"><input id="p-sheet-q" class="p-sheet-q" type="search" enterkeyhint="go" spellcheck="false" autocapitalize="off" ' +
        'placeholder="Place, postcode, grid ref or substation">' +
      '<button type="submit" class="p-sheet-btn p-sheet-go" aria-label="Go: fly to this place">GO</button>' +
      '<button type="button" class="p-sheet-btn p-sheet-subs" data-p-sheet-subs aria-label="Find substations near this place, or near the view if empty">SUBS</button></div>' +
      '<div class="p-sheet-goto-host" data-p-sheet-host="goto"></div>' +
    '</form>' +
    '<section class="p-sheet-grp" data-p-sheet-cat="go" aria-labelledby="p-sheet-h-go"><h3 class="p-sheet-h" id="p-sheet-h-go">Go to</h3>' +
      '<button type="button" class="p-sheet-row" data-p-panel="goto"><span class="p-sheet-row-t">Recent and where am I<small>Search history, coordinates and OS grid reference of the view</small></span><i aria-hidden="true">›</i></button>' +
      '<button type="button" class="p-sheet-row" data-p-panel="nav"><span class="p-sheet-row-t">SatNav<small>Straight-line air route to a destination (not by road) and fly it</small></span><i aria-hidden="true">›</i></button></section>' +
    '<section class="p-sheet-grp" data-p-sheet-cat="go" aria-labelledby="p-sheet-h-places"><h3 class="p-sheet-h" id="p-sheet-h-places">Place tour</h3>' +
      '<button type="button" class="p-sheet-row" data-p-places><span class="p-sheet-row-t">Fly between places<small>Real places this site\'s code is about, each with links to its source files</small></span><i aria-hidden="true">›</i></button>' +
      '<p class="p-sheet-place" data-p-sheet-place aria-live="polite"></p><div class="p-sheet-trio" data-p-sheet-host="places"></div></section>' +
    '<section class="p-sheet-grp" data-p-sheet-cat="view" aria-labelledby="p-sheet-h-view"><h3 class="p-sheet-h" id="p-sheet-h-view">Base map</h3>' +
      '<div class="p-sheet-host" data-p-sheet-host="modes"></div></section>' +
    '<section class="p-sheet-grp" data-p-sheet-cat="view" aria-labelledby="p-sheet-h-dark"><h3 class="p-sheet-h" id="p-sheet-h-dark">Dark grid</h3>' +
      '<div class="p-sheet-host" data-p-sheet-host="dark"></div></section>' +
    // CATEGORIES lane (TRAYLINE-62): VIEW > Display, two switches relayed to their originals (HUD #b-hudx, ticker events)
    '<section class="p-sheet-grp" data-p-sheet-cat="view" aria-labelledby="p-sheet-h-display" data-p-sheet-display><h3 class="p-sheet-h" id="p-sheet-h-display">Display</h3>' +
      '<button type="button" class="p-sheet-row p-sheet-sw" role="switch" aria-checked="false" data-p-sheet-sw="hud"><span class="p-sheet-row-t">Flight details<small>Nearest asset and position under the compass (I)</small></span><i class="p-sheet-sw-k" aria-hidden="true"></i></button>' +
      '<button type="button" class="p-sheet-row p-sheet-sw" role="switch" aria-checked="false" data-p-sheet-sw="ticker"><span class="p-sheet-row-t">News ticker strip<small>Thin headline strip on the bottom edge</small></span><i class="p-sheet-sw-k" aria-hidden="true"></i></button></section>' +
    '<section class="p-sheet-grp" data-p-sheet-cat="subs" aria-labelledby="p-sheet-h-find"><h3 class="p-sheet-h" id="p-sheet-h-find">Substations</h3>' +
      '<button type="button" class="p-sheet-row" data-p-panel="subfind"><span class="p-sheet-row-t">Find substations<small>' + esc(FIND_HINT) + '</small></span><i aria-hidden="true">›</i></button>' +
      '<button type="button" class="p-sheet-row" data-p-panel="ukpn"><span class="p-sheet-row-t">UKPN secondaries<small>Site list, networks and the map layer</small></span><i aria-hidden="true">›</i></button>' +
      '<button type="button" class="p-sheet-row" data-p-panel="vicinity"><span class="p-sheet-row-t">Vicinity<small>Nearest real assets around the view centre</small></span><i aria-hidden="true">›</i></button></section>' +
    '<section class="p-sheet-grp" data-p-sheet-cat="grid" aria-labelledby="p-sheet-h-layers"><h3 class="p-sheet-h" id="p-sheet-h-layers">Grid layers</h3><div data-p-sheet-rows="layers"></div></section>' +
    '<section class="p-sheet-grp" data-p-sheet-cat="more" aria-labelledby="p-sheet-h-more" data-p-sheet-more hidden><h3 class="p-sheet-h" id="p-sheet-h-more">Tools</h3><div data-p-sheet-rows="more"></div></section>' +
    '<section class="p-sheet-grp" data-p-sheet-cat="more" aria-labelledby="p-sheet-h-about"><h3 class="p-sheet-h" id="p-sheet-h-about">About</h3>' +
      '<button type="button" class="p-sheet-row" data-p-panel="keys"><span class="p-sheet-row-t">Keyboard help<small>Every key the Drone View answers to</small></span><i aria-hidden="true">›</i></button>' +
      '<button type="button" class="p-sheet-row" data-p-panel="credits"><span class="p-sheet-row-t">Credits<small>Map, imagery, terrain and data sources</small></span><i aria-hidden="true">›</i></button>' +
      '<p class="p-sheet-dim" data-p-a2hs>Full screen on iPhone: Share, then Add to Home Screen.</p></section>';
  var hostOf = function (k) { return home.querySelector('[data-p-sheet-host="' + k + '"]'); };

  P.panel(MENU, home, { title: MENU_TITLE, tab: false });
  var sheet = D.getElementById('p-sheet'), head = sheet.querySelector('header'), title = D.getElementById('p-sheet-t');
  sheet.setAttribute('role', 'region');
  title.setAttribute('tabindex', '-1');

  // HUD rows that become sheet content (View) or disappear because the sheet now does their job
  P.hudRoute('top:modes', hostOf('modes'));     // MAP · SAT · STREET · RELIEF (+ © hidden: Credits row instead)
  P.hudRoute('top:dark', hostOf('dark'));       // DARK + 1/2/5/10 km · WIRE · FX

  // ------------------------------------------------------------ the category row (Drone View UI v2)
  var dock = D.createElement('nav'); dock.id = 'p-sheet-dock'; dock.setAttribute('data-p-zone', 'br'); dock.setAttribute('aria-label', 'Commands');
  var btns = {};
  CATS.forEach(function (c) {
    var b = D.createElement('button'); b.type = 'button'; b.className = 'p-sheet-cat'; b.id = 'p-cat-' + c[0];
    b.setAttribute('data-p-cat', c[0]); b.setAttribute('data-p-sheet-toggle', ''); b.setAttribute('aria-controls', 'p-sheet');
    b.setAttribute('aria-expanded', 'false'); b.setAttribute('aria-label', c[1] + ': ' + c[2]); b.textContent = c[1];
    btns[c[0]] = b; dock.appendChild(b);
  });
  var tog = btns.go;
  D.body.appendChild(dock);
  var back = D.createElement('button'); back.type = 'button'; back.className = 'pbtn p-sheet-back'; back.hidden = true;
  back.textContent = '‹'; back.setAttribute('aria-label', 'Back');
  head.insertBefore(back, head.firstChild);

  function catOf(name) {
    if (name === 'subfind' || name === 'ukpn' || name === 'vicinity') return 'subs';
    if (name === 'goto' || name === 'nav' || name === 'walkhere') return 'go';   // Walk here (GE1): Grid Explorer's walk at this place
    if (name === 'credits' || name === 'ticker' || name === 'keys') return 'more';
    if (name === MENU) return cat;
    var lay = LAYER_ROWS.some(function (r) { return r[0] === name; });
    return lay ? 'grid' : 'more';
  }
  function showCat(c) {
    cat = c;
    Array.prototype.forEach.call(home.querySelectorAll('[data-p-sheet-cat]'), function (g) {
      var on = g.getAttribute('data-p-sheet-cat') === c && !((g.hasAttribute('data-p-sheet-more') || g.hasAttribute('data-p-sheet-display')) && g.__empty);
      g.style.display = on ? '' : 'none';
    });
    var t = CATS.filter(function (x) { return x[0] === c; })[0];
    home.setAttribute('data-cat', c);
    return t ? t[1] : MENU_TITLE;
  }
  function current() { return P.openPanelName(); }
  function reflect() {
    var n = current(), open = !!n, oc = open ? catOf(n) : null;
    CATS.forEach(function (c) { btns[c[0]].setAttribute('aria-expanded', String(oc === c[0])); });
    if (n === MENU) { var tt = CATS.filter(function (x) { return x[0] === cat; })[0]; if (tt) title.textContent = tt[1]; }
    back.hidden = !open || n === MENU;
    back.setAttribute('aria-label', 'Back to ' + (CATS.filter(function (x) { return x[0] === (oc || cat); })[0] || ['', MENU_TITLE])[1]);
    D.body.classList.toggle('p-sheet-open', open);
    Array.prototype.forEach.call(home.querySelectorAll('[data-p-panel]'), function (b) { b.setAttribute('aria-expanded', String(b.getAttribute('data-p-panel') === n)); });
    measure();
  }
  function measure() {
    var h = sheet.hidden ? 0 : Math.round(sheet.getBoundingClientRect().height);
    D.documentElement.style.setProperty('--p-sheet-sheet-h', h + 'px');
  }
  if (W.ResizeObserver) new ResizeObserver(measure).observe(sheet);
  W.addEventListener('resize', measure);

  var opener = null;
  function openHome(focus, c) { if (c) cat = c; showCat(cat); renderRows(); placeName(); P.openPanel(MENU); reflect(); if (focus) focusTitle(); }
  function focusTitle() { try { title.focus({ preventScroll: true }); } catch (e) { title.focus(); } }
  function close() { P.closePanel(); }
  CATS.forEach(function (c) {
    btns[c[0]].addEventListener('click', function () {
      opener = btns[c[0]]; tog = btns[c[0]];
      var n = current();
      if (n && catOf(n) === c[0]) close();
      else if (c[0] === 'subs' && has('subfind')) openSubs();
      else openHome(true, c[0]);
    });
  });
  // SUBS opens straight on the nearest substations to the view, filters below (review R2 item 1, flight report F03):
  // one tap to the list, a second on a row to fly. The field is not focused, so the phone keyboard stays down. The
  // SUBS home rows (UKPN site list, Vicinity) stay one step back, behind the sheet's Back.
  function openSubs() {
    cat = 'subs'; cameFromMenu = false;
    if (P.subfind && P.subfind.near) P.emit('subfind:near', {}); else P.openPanel('subfind');
    reflect(); focusTitle();
  }
  back.addEventListener('click', function () { var n = current(); openHome(true, n ? catOf(n) : cat); });

  P.on('panel', function (d) {
    if (d && !d.open && current() === null) {      // a real close (a switch emits close while openName is the old panel)
      var a = D.activeElement;
      // focus goes back to the category button that owns the closed panel (a panel opened by key or by another module too)
      var rt = (d.name && btns[catOf(d.name)]) || tog;
      if (!a || a === D.body || sheet.contains(a)) { try { rt.focus({ preventScroll: true }); } catch (e) { rt.focus(); } }
    }
    if (d && d.open && d.name === 'subfind') findExtras();
    if (d && d.open && d.name === MENU) { adoptPlaces(); renderRows(); placeName(); }
    reflect();
  });
  P.on('panel:add', function () { renderRows(); });   // ASSEMBLER (SPLICE-73): rows exist at rest, so every panel has a trigger in the DOM

  // Escape: from a panel opened in the sheet, step back to the home view; from home, close (focus returns to LAYERS).
  // Esc is the core keymap's one binding (UI2 KEYMAP): the sheet joins it through PILOT.back, not a document listener.
  function escBack(e) {
    var n = current(); if (!n) return false;
    var t = e && e.target, inSheet = !!t && sheet.contains(t);
    if (n !== MENU && cameFromMenu) { openHome(true, catOf(n)); return true; }
    if (n === MENU || inSheet || (t && dock.contains(t))) { close(); return true; }
    return false;
  }
  if (P.back) P.back(escBack);
  // fields inside the sheet keep their keys (the keymap skips typing): Esc in one is caught here, before the field
  sheet.addEventListener('keydown', function (e) {
    if (e.key !== 'Escape' || e.ctrlKey || e.metaKey || e.altKey || !/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) return;
    e.preventDefault(); e.stopPropagation();
    if (!escBack(e)) close();
  }, true);
  // GridAtlas close rules: ×, Escape, the same category button, or a short tap on the map (not a drag to look)
  (function () {
    var cv = D.getElementById('pv'), t0 = 0, x0 = 0, y0 = 0; if (!cv) return;
    cv.addEventListener('pointerdown', function (e) { t0 = Date.now(); x0 = e.clientX; y0 = e.clientY; });
    cv.addEventListener('pointerup', function (e) {
      if (current() && Date.now() - t0 < 350 && Math.abs(e.clientX - x0) < 8 && Math.abs(e.clientY - y0) < 8) close();
    });
  })();

  // ------------------------------------------------------------ rows (built from what is actually registered)
  var cameFromMenu = false;
  function has(name) { return P.panels().some(function (p) { return p.name === name; }); }
  function titleOf(name, dflt) { var t = dflt; P.panels().forEach(function (p) { if (p.name === name && p.title && p.title !== name) t = p.title; }); return t; }
  function row(name, label) {
    return '<button type="button" class="p-sheet-row" data-p-panel="' + esc(name) + '"><span class="p-sheet-row-t">' + esc(label) + '</span><i aria-hidden="true">›</i></button>';
  }
  function renderRows() {
    var lay = home.querySelector('[data-p-sheet-rows="layers"]'), more = home.querySelector('[data-p-sheet-rows="more"]');
    var h = LAYER_ROWS.filter(function (r) { return has(r[0]); }).map(function (r) {
      var x = row(r[0], titleOf(r[0], r[1])), q = RELAY[r[0]];
      if (q) x += '<button type="button" class="p-sheet-row p-sheet-sw" role="switch" aria-checked="false" data-p-sheet-relay="' + esc(r[0]) + '"><span class="p-sheet-row-t">' + esc(q[2]) + '</span><i class="p-sheet-sw-k" aria-hidden="true"></i></button>';
      return x; }).join('');
    lay.innerHTML = h || '<p class="p-sheet-dim">No layer modules loaded.</p>';
    var m = P.panels().filter(function (p) { return !OWNED[p.name]; });
    more.innerHTML = m.map(function (p) { return row(p.name, p.title || p.name); }).join('');
    var ms = home.querySelector('[data-p-sheet-more]'); ms.hidden = !m.length; ms.__empty = !m.length;
    ['ukpn', 'vicinity', 'goto', 'nav'].forEach(function (k) { var u = home.querySelector('[data-p-panel="' + k + '"]'); if (u) u.hidden = !has(k); });
    syncRelays();
    showCat(cat);
    var f = home.querySelector('[data-p-panel="subfind"]'); if (f) f.hidden = !has('subfind');
    reflect();
  }
  function relayEl(name) { var q = RELAY[name], b = has(name) ? P.panel(name) : null; return q && b && b.querySelector ? b.querySelector(q[0]) : null; }
  function syncRelays() {
    Array.prototype.forEach.call(home.querySelectorAll('[data-p-sheet-relay]'), function (b) {
      var n = b.getAttribute('data-p-sheet-relay'), o = relayEl(n);
      b.hidden = !o; if (o) b.setAttribute('aria-checked', String(RELAY[n][1](o)));
    });
  }
  home.addEventListener('click', function (e) {
    var b = e.target.closest ? e.target.closest('[data-p-sheet-relay]') : null; if (!b) return;
    var o = relayEl(b.getAttribute('data-p-sheet-relay')); if (o) { o.click(); setTimeout(syncRelays, 0); setTimeout(syncRelays, 300); }
  });
  // Keyboard help: one read-only list built from the core key registry (PILOT.keys), in MORE
  if (P.keys && !has('keys')) {
    var kb = D.createElement('div'); kb.className = 'p-sheet-keys';
    P.panel('keys', kb, { title: 'Keyboard help', tab: false });
    P.on('panel', function (d) {
      if (!d || !d.open || d.name !== 'keys') return;
      var seen = {};
      kb.innerHTML = '<dl class="p-sheet-kl">' + P.keys().filter(function (k) { var id = k.caps + '|' + k.label; if (seen[id] || !k.label) return false; seen[id] = 1; return true; })
        .map(function (k) { return '<div><dt>' + esc(k.caps || k.keys.join(' ')) + '</dt><dd>' + esc(k.label) + '</dd></div>'; }).join('') + '</dl>';
    });
  }
  function openFrom(name) {
    if (name === 'credits') {             // modes builds its credits panel on demand behind its © button
      var cr = D.querySelector('[data-p-credits]');
      if (cr) cr.click(); else if (has('credits')) P.openPanel('credits'); else { var c = D.getElementById('credit'); if (c) c.classList.toggle('open'); }
    } else if (name === 'ukpn') {
      if (!has('ukpn')) return;
      P.openPanel('ukpn');                // pilot-ukpn loads and lists on its own 'panel' open event
    } else if (has(name)) P.openPanel(name);
    cameFromMenu = true; focusTitle();
  }
  // one delegated listener for every [data-p-panel] row in the sheet (home and the Find substations extras)
  sheet.addEventListener('click', function (e) {
    var b = e.target.closest ? e.target.closest('[data-p-panel]') : null;
    if (b && sheet.contains(b)) { e.preventDefault(); opener = b; openFrom(b.getAttribute('data-p-panel')); }
  });
  P.on('panel', function (d) { if (d && d.open && d.name === MENU) cameFromMenu = false; });
  // a panel opened from outside the sheet (keys B / U / G, a map tap) closes back to the map, not to home
  ['keydown', 'pointerdown'].forEach(function (t) {
    D.addEventListener(t, function (e) { if (!sheet.contains(e.target) && !dock.contains(e.target)) cameFromMenu = false; }, true);
  });

  // ------------------------------------------------------------ search: Go to merged in, SUBS = find substations
  var form = home.querySelector('[data-p-sheet-search]'), q = home.querySelector('#p-sheet-q');
  q.addEventListener('keydown', function (e) { if (e.key !== 'Escape') e.stopPropagation(); });   // typing never flies
  form.addEventListener('submit', function (e) {
    e.preventDefault();
    var t = q.value.trim(); if (!t) { q.focus(); return; }
    var gq = D.getElementById('p-goto-q'), gf = gq && gq.form;
    if (gq && gf && has('goto')) {
      gq.value = t; cameFromMenu = true; P.openPanel('goto');
      if (gf.requestSubmit) gf.requestSubmit(); else gf.dispatchEvent(new Event('submit', { cancelable: true }));
      watchGoto(t);
    } else findSubs(t);
  });
  // B03 (flight test F02): when the place search ends with nothing (postcodes.io and OpenStreetMap down, or no place of
  // that name), GO does not dead-end: it tries substation names in the Grid Highway graph and lists them under the
  // message in the same panel. One tap on a row flies there.
  var gotoSeq = 0;
  function watchGoto(t) {
    var body = has('goto') ? P.panel('goto') : null, my = ++gotoSeq;
    var st = body && body.querySelector('.p-goto-status'), list = body && body.querySelector('.p-goto-results');
    if (!st || !list || !W.MutationObserver) return;
    var mo = new MutationObserver(check), t0 = Date.now();
    mo.observe(st, { childList: true, characterData: true, subtree: true });
    setTimeout(check, 0);
    function check() {
      if (my !== gotoSeq || Date.now() - t0 > 60000) { mo.disconnect(); return; }
      var m = st.textContent || '';
      if (!m || /^Searching/.test(m)) return;
      mo.disconnect();
      if (/^Flying to/.test(m) || list.children.length) return;
      graphNames(t, st, list, my);
    }
  }
  function graphNames(t, st, list, my) {
    var G = P.graph, base = st.textContent;
    if (!G || !G.find) return;
    st.textContent = base + ' Looking for a substation of that name…';
    (G.ready ? Promise.resolve(G) : G.load({ all: false })).then(function () {
      if (my !== gotoSeq) return;
      var hits = G.find(t, 6), bare = t.replace(/\b(sub ?stations?|s\/s|grid supply point|gsp)\b/gi, ' ').replace(/\s+/g, ' ').trim();
      if (!hits.length && bare && bare !== t) hits = G.find(bare, 6);
      hits = hits.filter(function (n) { return n.name && n.kind !== 'junction'; });
      if (!hits.length) { st.textContent = base + ' No substation of that name in the grid network either.'; return; }
      st.textContent = base + ' Substations named “' + t + '”: ' + hits.length + '.';
      var c = P.camLL && P.camLL();
      hits.forEach(function (n) {
        var li = D.createElement('li'), b = D.createElement('button'); b.type = 'button'; b.className = 'p-goto-res'; b.setAttribute('data-p-sheet-graph', n.nid || n.id);
        var d = c && P.dist ? P.dist(c.lat, c.lon, n.lat, n.lon) : null;
        b.innerHTML = '<b>' + esc(n.name) + '</b><span>' + esc(n.kv ? n.kv + ' kV' : 'kV unknown') + (d != null ? ' · ' + esc(d < 1000 ? Math.round(d) + ' m' : (d / 1000).toFixed(1) + ' km') + ' straight line' : '') + '</span>' +
          '<small>Substation · Grid Highway network (OpenStreetMap via GridAtlas)</small>';
        b.addEventListener('click', function () {
          close();
          P.card({ title: n.name, cap: 'SUBSTATION (OSM VIA GRIDATLAS)', lat: n.lat, lon: n.lon, html: '<p>' + esc(n.kv ? n.kv + ' kV' : 'kV unknown') + ' · found by name in the Grid Highway network</p>' });
          var pr = P.flyTo(n.lat, n.lon, { label: n.name, source: 'goto', id: n.nid || n.id, dist: 600, alt: 220 }); if (pr && pr.catch) pr.catch(function () {});
        });
        li.appendChild(b); list.appendChild(li);
      });
    }, function () { if (my === gotoSeq) st.textContent = base + ' Substation names could not be loaded either.'; });
  }
  home.querySelector('[data-p-sheet-subs]').addEventListener('click', function () { findSubs(q.value.trim()); });
  // B03 (flight test F02): after an explicit search the first result's Fly there is scrolled clear of the sheet's lower
  // edge (it sat under the category row), and on a touch screen the field lets go so the keyboard drops.
  var revealNext = false;
  sheet.addEventListener('submit', function (e) { if (e.target && e.target.closest && e.target.closest('.p-subfind, [class*=subfind]')) revealNext = true; }, true);
  P.on('subfind:search', function () { revealNext = true; });
  P.on('subfind:results', function (d) {
    if (!revealNext || !d || !d.rows) return;
    setTimeout(function () {
      var fb = sheet.querySelector('.p-subfind-fly, .p-subfind-row'); if (!fb) return;
      revealNext = false;
      var a = D.activeElement;
      if (a && sheet.contains(a) && /^(INPUT|TEXTAREA)$/.test(a.tagName) && W.matchMedia && W.matchMedia('(pointer: coarse)').matches) a.blur();
      reveal(fb.closest('.p-subfind-row') || fb, fb);
    }, 0);
  });
  function reveal(rowEl, btn) {
    if (sheet.hidden) return;
    var sr = sheet.getBoundingClientRect(), hh = head ? head.getBoundingClientRect().height : 0, rr = rowEl.getBoundingClientRect(), br = btn.getBoundingClientRect();
    var top = sr.top + hh + 4, bot = sr.bottom - 6;
    if (br.bottom <= bot && rr.top >= top) return;
    var delta = rr.top - top;                         // the row's top just under the sticky header
    if (br.bottom - delta > bot) delta = br.bottom - bot;   // a tall row: Fly there wins over the row's first line
    sheet.scrollTop += delta;
  }
  function findSubs(t) {
    if (!has('subfind')) { if (P.note) P.note('Find substations is not loaded here.', 4000); return; }
    cameFromMenu = true;
    // empty box: the nearest list round the view, never the view's raw coordinates typed into the search (F03)
    if (!t) { if (P.subfind && P.subfind.near) P.emit('subfind:near', { force: true }); else P.emit('subfind:open', {}); return; }
    P.emit('subfind:search', { q: t });
  }


  // ------------------------------------------------------------ Find substations: UKPN layer switch + list inside it
  function ukpnLayer() { return P.layer ? P.layer('ukpn') : null; }
  function findExtras() {
    var body = has('subfind') ? P.panel('subfind') : null; if (!body) return;
    var x = body.querySelector('.p-sheet-find-x');
    if (!x) {
      x = D.createElement('div'); x.className = 'p-sheet-find-x'; x.setAttribute('role', 'group'); x.setAttribute('aria-label', 'UKPN secondaries and nearest');
      x.innerHTML = '<button type="button" class="p-sheet-btn p-sheet-chip" data-p-sheet-near>Nearest to view</button>' +
        '<button type="button" class="p-sheet-btn p-sheet-chip" data-p-sheet-ukpn aria-pressed="false">UKPN secondaries on map</button>' +
        '<button type="button" class="p-sheet-btn p-sheet-chip" data-p-panel="ukpn">UKPN site list ›</button>' +
        '<button type="button" class="p-sheet-btn p-sheet-chip" data-p-panel="vicinity">Vicinity ›</button>';
      // below the results and filters when subfind offers the slot (F03: list first), else at the top as before
      var slot = body.querySelector('.p-subfind-extras');
      if (slot) slot.appendChild(x); else body.insertBefore(x, body.firstChild);
      x.querySelector('[data-p-sheet-near]').addEventListener('click', function () { findSubs(''); });
      x.querySelector('[data-p-sheet-ukpn]').addEventListener('click', function () {
        var l = ukpnLayer(); if (!l) return;
        var on = l.visible === false;
        // the ukpn panel's own "On map" switch keeps its state and loads data; fall back to the core call
        var own = D.querySelector('.p-ukpn-acts [aria-pressed]');
        if (own) own.click(); else P.setLayerVisible('ukpn', on);
        syncUkpn();
      });
    }
    var hasU = !!ukpnLayer();
    x.querySelector('[data-p-sheet-ukpn]').hidden = !hasU;
    x.querySelector('[data-p-panel="ukpn"]').hidden = !has('ukpn');
    x.querySelector('[data-p-panel="vicinity"]').hidden = !has('vicinity');
    syncUkpn();
  }
  function syncUkpn() {
    var b = sheet.querySelector('[data-p-sheet-ukpn]'), l = ukpnLayer(); if (!b || !l) return;
    var on = l.visible !== false;
    b.setAttribute('aria-pressed', String(on));
    b.textContent = 'UKPN secondaries: ' + (on ? 'on' : 'off');
  }

  // ------------------------------------------------------------ Places: the core's own prev / card / next buttons
  function placeName() {
    var n = D.getElementById('c-name'), el = home.querySelector('[data-p-sheet-place]');
    var cap = D.querySelector('#card .cap');
    el.textContent = n && n.textContent && (!cap || /place/i.test(cap.textContent)) ? n.textContent : '';
    el.hidden = !el.textContent;
  }
  function adoptPlaces() {
    var h = hostOf('places'); if (h.__built || !P.tour) return; h.__built = 1;
    // key hints come from the core keymap as aria-keyshortcuts (PILOT.key el '#b-prev' / '#b-card' / '#b-next'), not letters in the label
    [['prev', '‹ Previous', 'Previous place'], ['card', 'Card', 'Show or fold the place card'], ['next', 'Next ›', 'Next place']].forEach(function (r) {
      var b = D.createElement('button'); b.type = 'button'; b.className = 'pbtn'; b.id = 'b-' + r[0]; b.textContent = r[1]; b.setAttribute('aria-label', r[2]);
      b.addEventListener('click', function () { P.tour[r[0]](); if (r[0] === 'card') close(); setTimeout(placeName, 60); });
      h.appendChild(b);
    });
    if (P.keys && P.keys.sync) P.keys.sync();
  }
  home.querySelector('[data-p-places]').addEventListener('click', function () { if (P.tour) { P.tour.start(); close(); setTimeout(placeName, 60); } });
  P.on('arrive', placeName);

  // ------------------------------------------------------------ VIEW > Display (CATEGORIES lane): relays, no second implementation
  var swHud = home.querySelector('[data-p-sheet-sw="hud"]'), swTick = home.querySelector('[data-p-sheet-sw="ticker"]');
  function tickerState() { var st = null; P.emit('ticker:query', { reply: function (x) { st = x; } }); return st; }
  function syncDisplay() {
    var hx = D.getElementById('b-hudx'), ts = tickerState();
    swHud.hidden = !hx; swHud.setAttribute('aria-checked', String(D.body.classList.contains('p-hudx')));
    swTick.hidden = !ts; if (ts) swTick.setAttribute('aria-checked', String(!ts.hidden));
    home.querySelector('[data-p-sheet-display]').__empty = swHud.hidden && swTick.hidden;
  }
  swHud.addEventListener('click', function () {
    var hx = D.getElementById('b-hudx'); if (!hx) return;
    var turningOn = !D.body.classList.contains('p-hudx');
    if (turningOn && W.innerWidth < 900) close();   // on phones the details strip and a sheet never stack (core rule)
    hx.click(); syncDisplay();
  });
  swTick.addEventListener('click', function () { var ts = tickerState(); if (ts) { P.emit('ticker:show', { hidden: !ts.hidden }); syncDisplay(); } });
  P.on('panel', function (d) { if (d && d.open && d.name === MENU) syncDisplay(); });

  // ------------------------------------------------------------ boot
  function boot() { if (dock.nextElementSibling) D.body.appendChild(dock);   // the row is last in focus order: bar, stick, row
    adoptPlaces(); renderRows(); placeName(); syncDisplay(); reflect(); }
  boot();
  if (P.ready) P.ready(function () { setTimeout(boot, 0); });
  W.addEventListener('load', function () { setTimeout(boot, 0); });   // after every module's own ready handler

  P.sheet = {
    el: sheet, button: tog,
    open: function (name) { if (name && name !== MENU && !btns[name]) { cameFromMenu = false; openFrom(name); } else openHome(true, btns[name] ? name : cat); },
    cats: CATS.map(function (c) { return c[0]; }), row: dock,
    close: close,
    toggle: function (c) { (btns[c] || tog).click(); },
    isOpen: function () { return !!current(); },
    // a top-bar lane may host the search elsewhere (GridAtlas keeps it on the map); the sheet keeps everything else
    mountSearch: function (el) { if (el) { el.appendChild(form); el.setAttribute('data-p-zone', 'search'); } return form; }
  };
})();
