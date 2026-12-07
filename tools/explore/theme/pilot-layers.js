/* Drone View module "layers" (lane TF15; owner addendum 62: "Not withdraw additional views add them as additional layers
   and additional views learn from gridatlas layers panel"). One more section in the GRID sheet, "Layers and ground views":
   every layer and every ground view, each with its state in words, the way GridAtlas's Grid panel lists its layers and
   its Basemap group (gridatlas@1bccceba atlas/modules/202609031958-menu-bar.js :1428-1475; the engine's live states
   [WAIT]/[LOAD]/[OK]/[FAIL] in atlas/releases/202608300453-atlas-v9/ventus-corev8engine.js :621-640). The study is
   Neural school/GA-LAYERS.md.
   - Added, never swapped: no existing row, section or switch is moved, hidden, restyled or reworded. The VIEW radio,
     GRID's own rows and every module panel stay as they are; a row here forwards to the same implementation they use.
   - One visible Pylons row (coordinator's ruling for Drone View 6, option a): while GRID's own Pylons row (ART-1,
     [data-p-grid-pylons]) is on the page, this section's Pylons row stays in the list but carries `hidden`; it is still
     the proxy of that row (same switch, same stored choice), and shows again only if that row is not there.
   - Unloaded is said as unloaded (GridAtlas unloaded-layer-reported-as-unloaded): a layer whose data has not arrived
     reads "not loaded", with its size where it is known; never a count of 0. Could not load says so, with Retry.
   - The catalogue is ENGINE-1's (grid-engine.mjs 0.1.2, pkg/ENGINE-1 1db60d3): catalogue() -> { grounds, layers } with
     state 'on' | 'off' | 'not loaded' | 'not built', and set(id, on) -> state. When the engine is on the page
     (PILOT.engine with catalogue and set) the panel reads it unchanged. Until then the same ids are wired here to
     today's modules (pilot-view.js, pilot-grid.js, pilot-pylons.js, pilot-repd.js, pilot-darkfx.js, pilot-lidar.js,
     TF1's PILOT.groundViews() when it is in the tree), with two extra words the engine may add later: 'loading' and
     'failed' (note), so nothing that is happening is hidden behind 'not loaded'.
   - A model layer's row says how its things are placed and drawn (TF20's LAYER_WORDS, pkg/TF20-4 f559698): on a phone the
     credit line that says "estimated" is clipped, so this row is where it can be read.
   - Rows carry data-p-layer="<id>" or data-p-ground-view="<id>" with data-p-ground="terrain-model|procedural|measured|
     flat", and data-p-state="on|loading|off|not-loaded|failed" (TF20's contract, SW/context/honesty-and-tone.md; a slot
     not built yet is "not-loaded" and says "not in this release").
     Not data-p-view: pilot-view.js dispatches on that ("borrow the styling, never the attribute another owner dispatches
     on", gridatlas 202609030048-pipeline-news-layers.js). The words for each ground are TF20's VIEW_WORDS.
   - Reads nothing about the visitor, stores nothing of its own, fetches nothing: a row switches its original, and the
     original loads what it needs, as it does from its own panel.
   API: PILOT.layersPanel = { catalogue(), set(id, on), render(), source() }. Licence: Apache-2.0 (Ventus Ltd). */
(function () {
  'use strict';
  if (typeof window === 'undefined' || !window.PILOT) return;
  var W = window, D = W.document, P = W.PILOT;
  if (P.module) P.module('layers', { version: '1', owner: 'TF15' });

  // ---------------------------------------------------------------- the catalogue's ids (ENGINE-1 0.1.2, unchanged)
  // titles and 'says' copied from grid-engine.mjs 0.1.3 (pkg/ENGINE-1 62a04cc; TF20's words), so the rows read the same
  // whichever source answers; 'ground' is TF20's kind for data-p-ground
  var GROUNDS = [
    { id: 'sat', title: 'Satellite', ground: 'terrain-model',
      says: 'Satellite: photographs (picture date not recorded) on the terrain model (not LiDAR)' },
    { id: 'navigator', title: 'Dark view navigator (stylised grid)', ground: 'procedural',
      says: 'Dark view navigator: stylised grid on procedural ground, no imagery; the offline default' },
    { id: 'highway', title: 'Grid Highway', ground: 'procedural',
      says: 'Grid Highway: wire ground and glow by voltage, no imagery (procedural)' },
    { id: 'map', title: 'Map (CARTO dark)', ground: 'flat', says: 'Map: flat map tiles (CARTO), no heights' },
    { id: 'slate', title: 'Slate ground', ground: 'procedural',
      says: 'Slate ground: procedural surface with horizon haze, on the terrain model (not LiDAR)' },
    { id: 'lidar', title: 'LiDAR measured ground', ground: 'measured',
      says: 'LiDAR ground: measured (EA LiDAR 1 m, survey year not stated) where surveyed; terrain model (not LiDAR) elsewhere, marked' }
  ];
  var LAYERS = [
    { id: 'grid:400', title: '400 kV lines', says: '400 kV lines: mapped routes (OpenStreetMap via GridAtlas)' },
    { id: 'grid:275', title: '275 kV lines', says: '275 kV lines: mapped routes (OpenStreetMap via GridAtlas)' },
    { id: 'grid:132', title: '132 kV lines', says: '132 kV lines: mapped routes (OpenStreetMap via GridAtlas)' },
    { id: 'grid:66', title: '66 kV lines', says: '66 kV lines: mapped routes (OpenStreetMap via GridAtlas)' },
    { id: 'pylons', title: 'Pylons',
      says: 'Pylons: estimated positions (mapped points of the line); shape and sag procedural (by voltage class); drawn below 2,500 m' },
    { id: 'grid:subs', title: 'Substations',
      says: 'Substations: mapped points and outlines (OpenStreetMap); columns by voltage class (procedural)' },
    { id: 'repd', title: 'REPD projects', says: 'REPD projects: register locations (DESNZ REPD via GridAtlas); size "not stated" where unknown' },
    { id: 'flow', title: 'Flow', says: 'Flow: moving dots only on overhead sections seen from above (illustrative, not live)' },
    { id: 'labels', title: 'Labels', says: 'Labels: names from the mapped data' },
    { id: 'meshes', title: 'LiDAR substation massing', says: 'LiDAR-derived (EA LiDAR, survey year not stated), metre scale, not a survey' },   // 0.1.3 reads 'survey years from the manifest': no year until built (TF20's rule)
    { id: 'dated', title: 'Dated views of the site (5 x 5 km)',
      says: 'Dated views: each picture with its date and source, shown over the satellite inside the box, one at a time; added, never replacing' }
  ];
  // data-p-state: TF20's five (test_model_labels.mjs KEY); a slot not built yet is not loaded, and its words say why
  var STATES = { 'on': 'on', 'off': 'off', 'not loaded': 'not-loaded', 'not built': 'not-loaded', 'loading': 'loading', 'failed': 'failed' };

  function fin(v) { return typeof v === 'number' && isFinite(v); }
  function mb(v) { return fin(v) && v > 0 ? (v < 10 ? v.toFixed(1) : Math.round(v)) + ' MB' : ''; }
  function count(n, one, many) { return fin(n) && n > 0 ? n.toLocaleString('en-GB') + ' ' + (n === 1 ? one : many) : ''; }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }

  // ---------------------------------------------------------------- today's modules, wired to the engine's ids
  var GRID_MB = { '400': 1.47, '275': 1.02, '132': 2.84, '66': 0.60, subs: 1.19 };   // pilot-grid.js K table (file sizes)
  function gridApi() { var l = P.layer && P.layer('grid'); return l && l._api ? l._api : null; }
  function tf1(id) {   // TF1's ground entries (pkg/TF1-ground): { id, kind, group, label, get(), set(v) }
    var list = null; try { list = typeof P.groundViews === 'function' ? P.groundViews() : null; } catch (e) { list = null; }
    if (!list || !list.length) return null;
    for (var i = 0; i < list.length; i++) if (list[i] && list[i].id === id && typeof list[i].get === 'function') return list[i];
    return null;
  }
  function viewIs(v) { return !!(P.view && P.view.get && P.view.get() === v); }
  function imageryOffline() { var cr = D.getElementById ? D.getElementById('credit') : null; return !!(cr && /Imagery offline/.test(cr.textContent || '')); }

  function groundToday(g) {
    if (g.id === 'sat' || g.id === 'highway' || g.id === 'map') {
      if (!P.view || !P.view.get) return { state: 'not loaded', note: 'the view control has not loaded' };
      if (g.id !== 'sat') return { state: viewIs(g.id) ? 'on' : 'off' };
      // on only while the photographs show: switched off (TF1) is the navigator; offline, the stylised grid stands in
      var im = tf1('imagery');
      if (!viewIs('sat') || (im && im.get() === false)) return { state: 'off' };
      if (imageryOffline()) return { state: 'not loaded', note: 'imagery offline: the stylised grid stands in' };
      return { state: 'on' };
    }
    if (g.id === 'navigator') {
      var t = tf1('imagery');
      if (t && viewIs('sat') && t.get() === false) return { state: 'on' };
      if (viewIs('sat') && imageryOffline()) return { state: 'on', note: 'shown by itself while imagery is offline' };
      if (t) return { state: 'off' };
      return { state: 'off', note: 'shown by itself when imagery is offline; its own switch comes with the slate ground (TF1)' };
    }
    if (g.id === 'slate') {
      var s = tf1('ground');
      if (!s) return { state: 'not built', note: 'not in this release' };
      return { state: s.get() === 'slate' ? 'on' : 'off' };
    }
    if (g.id === 'lidar') {
      if (!P.lidar || typeof P.lidar.status !== 'function') return { state: 'not built', note: 'not in this release' };
      var st = null; try { st = P.lidar.status(); } catch (e) { st = null; }
      if (!st || st.enabled === false) return { state: 'off', note: 'LiDAR is switched off on this page' };
      if (st.loaded > 0) return { state: 'on', note: count(st.loaded, 'survey tile', 'survey tiles') + ' in use here' };
      if (st.errors > 0 && !st.loaded) return { state: 'failed', note: 'could not load the survey tiles here' };
      if (st.queued > 0 || st.active > 0) return { state: 'loading', note: 'loading the survey tiles here' };
      return { state: 'not loaded', note: 'loads after you arrive somewhere the survey covers, never in flight' };
    }
    return { state: 'not built' };
  }
  function layerToday(L) {
    if (L.id.indexOf('grid:') === 0) {
      var a = gridApi(), k = L.id.slice(5), size = mb(GRID_MB[k]);
      if (!a) return { state: 'not loaded', note: 'the grid module has not loaded' };
      var s = a.state && a.state[k] ? a.state[k] : { state: 'off' };
      if (s.state === 'failed') return { state: 'failed', note: 'could not load' + (a.on[k] ? '' : ' (switched off)'), retry: true };
      if (!a.on[k]) return { state: 'off', note: s.state === 'ready' ? 'loaded, not drawn' : 'not loaded' + (size ? ' (' + size + ')' : '') };
      if (s.state === 'ready') return { state: 'on', note: count(s.count, k === 'subs' ? 'site' : 'section', k === 'subs' ? 'sites' : 'sections') };
      if (s.state === 'loading') return { state: 'loading', note: 'loading' + (size ? ' ' + size : '') };
      if (s.state === 'offline') return { state: 'not loaded', note: 'offline: not loaded' };
      return { state: 'not loaded', note: 'not loaded yet' + (size ? ' (' + size + ')' : '') };
    }
    if (L.id === 'pylons') {
      var a2 = gridApi(), any = a2 && ['400', '275', '132', '66'].some(function (k) { return a2.on[k]; });
      var lp = P.layer && P.layer('pylons');
      var orow = gridRowOf('data-p-grid-pylons'), want = orow ? orow.getAttribute('aria-checked') === 'true' : layerWant !== false;
      if (!lp || !P.pylons) return !want ? { state: 'off', note: 'stays off when the pylons load (below 5,000 m)', intent: false }
        : { state: 'not loaded', note: 'loads when you first come below 5,000 m', intent: true };
      if (lp.visible === false) return { state: 'off' };
      if (!any) return { state: 'off', note: 'stand along switched-on lines only: no line is switched on' };
      var f = null; try { f = P.pylons.towers ? P.pylons.towers().length : null; } catch (e) { f = null; }
      return { state: 'on', note: count(f, 'pylon', 'pylons') ? count(f, 'pylon', 'pylons') + ' in the window' : 'none in view yet' };
    }
    if (L.id === 'repd') {
      var lr = P.layer && P.layer('repd'), ar = lr && lr._api;
      if (!lr || !ar) return { state: 'not loaded', note: 'the REPD module has not loaded' };
      var rs = ar.state ? ar.state() : 'idle';
      if (rs === 'failed') return { state: 'failed', note: 'could not load the register' };
      if (lr.visible === false) return { state: 'off', note: rs === 'ready' ? 'loaded, not drawn' : 'not loaded (about 1.7 MB)' };
      if (rs === 'loading') return { state: 'loading', note: 'loading the register (about 1.7 MB)' };
      if (rs === 'ready') return { state: 'on', note: count(ar.count ? ar.count() : null, 'project', 'projects') };
      return { state: 'not loaded', note: 'not loaded yet (about 1.7 MB)' };
    }
    if (L.id === 'flow') {
      if (!P.darkfx || !P.darkfx.status) return { state: 'not loaded', note: 'the flow module has not loaded' };
      var fs = P.darkfx.status();
      if (!fs.on) return { state: 'off' };
      if (!fs.active) return { state: 'off', word: 'off here', note: 'its switch is on; drawn only with the dark grid (VIEW)' };
      return { state: 'on', note: fs.reduced ? 'reduced motion: the dots stay still' : '' };
    }
    if (L.id === 'labels') return { state: 'on', note: 'placed without overlap; no switch of their own yet', fixed: true };
    return { state: 'not built', note: 'not in this release', fixed: true };
  }
  function setToday(id, on) {
    var g = null, L = null, i;
    for (i = 0; i < GROUNDS.length; i++) if (GROUNDS[i].id === id) g = GROUNDS[i];
    for (i = 0; i < LAYERS.length; i++) if (LAYERS[i].id === id) L = LAYERS[i];
    if (!g && !L) throw new Error('layers: no ground or layer ' + id);
    if (g) {
      if (!on) return groundToday(g).state;   // a ground is chosen, not switched off: choose another
      if ((g.id === 'sat' || g.id === 'highway' || g.id === 'map') && P.view && P.view.set) {
        if (g.id === 'sat') { var im = tf1('imagery'); if (im && im.get() === false) im.set(true); }
        if (!viewIs(g.id)) P.view.set(g.id);   // remembered, as the VIEW radio remembers it
      } else if (g.id === 'navigator') {
        var t = tf1('imagery'); if (t && P.view && P.view.set) { if (!viewIs('sat')) P.view.set('sat'); t.set(false); }
      } else if (g.id === 'slate') {
        var s = tf1('ground'); if (s) s.set('slate');
      }
      return groundToday(g).state;
    }
    if (L.id.indexOf('grid:') === 0) {
      var a = gridApi(), k = L.id.slice(5); if (!a) return 'not loaded';
      if (!!a.on[k] !== !!on) a.setOn(k, !!on);
      return layerToday(L).state;
    }
    if (L.id === 'repd') {   // the REPD panel's own switch: its listener loads the register
      var box = D.querySelector ? D.querySelector('.p-repd-tog input[type="checkbox"]') : null;
      if (box && !!box.checked !== !!on) box.click();
      else if (!box && P.layer && P.layer('repd') && P.setLayerVisible) P.setLayerVisible('repd', !!on);
      return layerToday(L).state;
    }
    if (L.id === 'flow') { if (P.darkfx && P.darkfx.set) P.darkfx.set(!!on); return layerToday(L).state; }
    if (L.id === 'pylons') {   // one Pylons switch: GRID's own row (ART-1, pilot-grid.js) when it is there, which stores the
      var orow = gridRowOf('data-p-grid-pylons');   // stores the choice and calls PILOT.setLayerVisible('pylons'); this row is its proxy
      if (orow) { if ((orow.getAttribute('aria-checked') === 'true') !== !!on) orow.click(); return layerToday(L).state; }
      if (P.layer && P.layer('pylons') && P.setLayerVisible) { layerWant = null; P.setLayerVisible('pylons', !!on); }
      else { layerWant = !!on; holdUntilLoaded(); }   // no GRID row and not loaded yet: kept for this page, applied on arrival
      return layerToday(L).state;
    }
    return layerToday(L).state;
  }
  // a module's own row in GRID, by its attribute (GridAtlas layer-control-found-by-data-layer-id); this module draws nothing
  function gridRowOf(attr) { return D.querySelector ? D.querySelector('[' + attr + ']') : null; }
  var layerWant = null, layerWait = null;   // a choice made before a lazily loaded layer exists, for this page only
  function holdUntilLoaded() {
    if (layerWait || !P.on) return;
    layerWait = P.on('frame', function () {
      if (layerWant === null) { if (layerWait) layerWait(); layerWait = null; return; }
      if (P.layer && P.layer('pylons') && P.setLayerVisible) { P.setLayerVisible('pylons', layerWant); layerWant = null; if (layerWait) layerWait(); layerWait = null; }
    }) || null;
  }
  var today = {
    catalogue: function () {
      return {
        grounds: GROUNDS.map(function (g) { var s = groundToday(g); return { id: g.id, title: g.title, says: g.says, state: s.state, note: s.note || '' }; }),
        layers: LAYERS.map(function (L) { var s = layerToday(L); return { id: L.id, title: L.title, says: L.says, state: s.state, word: s.word || '', note: s.note || '', retry: !!s.retry, fixed: !!s.fixed, intent: s.intent }; })
      };
    },
    set: setToday
  };
  function engine() { var e = P.engine; return e && typeof e.catalogue === 'function' && typeof e.set === 'function' ? e : null; }
  function source() { return engine() || today; }

  // ---------------------------------------------------------------- the rows (the sheet's own row and switch styles)
  var sec = null, rows = {};
  function stateWords(e) {
    var w = e.word || (e.state === 'not built' ? 'not loaded' : e.state === 'failed' ? 'could not load' : e.state);
    var n = e.state === 'not built' ? (e.note && e.note !== 'not in this release' ? 'not in this release; ' + e.note : 'not in this release')
      : e.note && e.note !== w && e.note.indexOf(w) !== 0 ? e.note : '';
    if (e.state === 'failed' && n.indexOf('could not load') === 0) n = n.slice('could not load'.length).replace(/^[\s:,]+/, '');
    return w + (n ? ' · ' + n : '');
  }
  function dataState(e) { return STATES[e.state] || 'not-loaded'; }
  function mount() {
    if (sec && D.contains(sec)) return sec;
    var grid = D.querySelector ? D.querySelector('.p-sheet-home section[data-p-sheet-cat="grid"]') : null;
    if (!grid || !grid.parentNode) return null;
    sec = D.createElement('section');
    sec.className = 'p-sheet-grp'; sec.setAttribute('data-p-sheet-cat', 'grid'); sec.setAttribute('data-p-layers', '1');
    sec.setAttribute('aria-labelledby', 'p-sheet-h-catalogue');
    sec.innerHTML = '<h3 class="p-sheet-h" id="p-sheet-h-catalogue">Layers and ground views</h3>' +
      '<p class="p-sheet-dim">Each layer loads only when it is switched on; one not loaded says so. Illustrative public data, not live.</p>' +
      '<div role="group" aria-label="Layers" data-p-layers-group="layers"></div>' +
      '<p class="p-sheet-dim">Ground views: what the ground is made of</p>' +
      '<div role="group" aria-label="Ground views" data-p-layers-group="grounds"></div>';
    grid.parentNode.insertBefore(sec, grid.nextSibling);
    // the sheet shows one category at a time (pilot-sheet.js showCat): a section added later follows the one showing
    var home = sec.closest ? sec.closest('.p-sheet-home') : null, cat = home ? home.getAttribute('data-cat') : null;
    if (cat && cat !== 'grid') sec.style.display = 'none';
    sec.addEventListener('click', function (ev) {
      var b = ev.target && ev.target.closest ? ev.target.closest('[data-p-layer],[data-p-ground-view],[data-p-layers-retry]') : null;
      if (!b || !sec.contains(b)) return;
      ev.preventDefault(); ev.stopPropagation();
      if (b.hasAttribute('data-p-layers-retry')) { if (P.emit) P.emit('data:retry', {}); setTimeout(render, 0); return; }
      if (b.getAttribute('aria-disabled') === 'true') return;
      var id = b.getAttribute('data-p-layer') || b.getAttribute('data-p-ground-view');
      try { source().set(id, b.getAttribute('aria-checked') !== 'true'); } catch (e) { /* the row keeps its last true state */ }
      render(); setTimeout(render, 300);
    });
    return sec;
  }
  function rowHtml(e, kind, g) {
    var on = e.state === 'on' || (e.state === 'not loaded' && e.intent === true), fixed = e.fixed || e.state === 'not built' || (kind === 'ground' && e.id === 'lidar');
    var attr = kind === 'layer' ? 'data-p-layer="' + esc(e.id) + '"' : 'data-p-ground-view="' + esc(e.id) + '" data-p-ground="' + esc(g.ground) + '"';
    var says = e.says || '', head = says && says.indexOf(e.title + ':') === 0;   // what it is made of, verbatim (TF20)
    var main = head ? says : e.title, sub = (says && !head ? says + ' · ' : '') + stateWords(e);
    return '<button type="button" class="p-sheet-row p-sheet-sw" role="switch" aria-checked="' + on + '" ' + attr +
      ' data-p-state="' + dataState(e) + '"' + (fixed ? ' aria-disabled="true"' : '') + (kind === 'layer' && e.id === 'pylons' && gridRowOf('data-p-grid-pylons') ? ' hidden' : '') + ' aria-label="' + esc(main + ', ' + (head ? '' : (says ? says + ', ' : '')) + stateWords(e)) + '">' +
      '<span class="p-sheet-row-t">' + esc(main) + ' <small>' + esc(sub) + '</small></span>' +
      '<i class="p-sheet-sw-k" aria-hidden="true"></i></button>' +
      (e.retry ? '<button type="button" class="p-sheet-row" data-p-layers-retry="' + esc(e.id) + '"><span class="p-sheet-row-t">Retry ' + esc(e.title) + '</span></button>' : '');
  }
  function byId(list, id) { for (var i = 0; i < list.length; i++) if (list[i].id === id) return list[i]; return null; }
  function render() {
    var s = mount(); if (!s) return null;
    var c = null; try { c = source().catalogue(); } catch (e) { c = null; }
    if (!c) return null;
    var L = s.querySelector('[data-p-layers-group="layers"]'), G = s.querySelector('[data-p-layers-group="grounds"]');
    var lh = (c.layers || []).map(function (e) {
      var L = byId(LAYERS, e.id) || {};
      return rowHtml({ id: e.id, title: e.title || L.title || e.id, says: e.says || L.says || '', state: e.state, word: e.word || '', note: e.note || '', retry: e.retry, fixed: e.fixed || e.id === 'labels', intent: e.intent }, 'layer');
    }).join('');
    var gh = (c.grounds || []).map(function (e) {
      var g = byId(GROUNDS, e.id) || { id: e.id, title: e.title, ground: 'procedural', says: '' };
      return rowHtml({ id: e.id, title: e.title || g.title, says: e.says || g.says, state: e.state, note: e.note || '' }, 'ground', g);
    }).join('');
    if (L.innerHTML !== lh) L.innerHTML = lh;
    if (G.innerHTML !== gh) G.innerHTML = gh;
    return c;
  }

  // ---------------------------------------------------------------- when to look again: the sheet open, once a second
  var tick = 0;
  function sheetOpen() { return !!(P.openPanelName && P.openPanelName() === 'menu'); }
  function poll() { if (!sheetOpen()) { tick = 0; return; } render(); tick = setTimeout(poll, 1000); }
  if (P.on) {
    P.on('panel', function (d) { if (d && d.name === 'menu' && d.open && !tick) { render(); tick = setTimeout(poll, 1000); } });
    P.on('view:change', function () { if (sheetOpen()) render(); });
  }
  (P.ready || function (f) { f(); })(function () { render(); });

  P.layersPanel = { version: '1', catalogue: function () { return source().catalogue(); }, set: function (id, on) { return source().set(id, on); },
    render: render, source: function () { return engine() ? 'engine' : 'today'; }, GROUNDS: GROUNDS, LAYERS: LAYERS };
})();
