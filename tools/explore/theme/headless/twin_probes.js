/* Drone View headless harness: the twin probes (A2, ACCELERATE-10).

   One set of measurements, written once, run in two places: in Chromium by twins_browser.py (the one browser run that
   shows the ported tests agree with the browser) and in node by twins_headless.mjs on the harness. Each scenario is an
   async function of the page that waits on animation frames and timers only, so the browser drives it with
   page.evaluate and the harness with page.wait. What comes back is plain data; twins_compare.mjs puts the two side by side.

   The recorder here is the browser suites' own method (wrap the 2D context prototype and each layer's draw), kept
   small: per layer and per colour, how many stroke, fill and text calls and how many lineTo segments, over exactly n
   frames. In node the same wrappers sit on the harness's context, so the two results are like for like.
   Test instrument only: never loaded by the page. Apache-2.0. */
(function (G) {
  'use strict';
  var T = G.__twin = {};
  var raf = function () { return new Promise(function (r) { G.requestAnimationFrame(function () { r(); }); }); };
  T.frames = async function (n) { for (var i = 0; i < n; i++) await raf(); };
  T.sleep = function (ms) { return new Promise(function (r) { G.setTimeout(r, ms); }); };
  T.until = async function (fn, ms, what) {
    var t0 = G.performance.now();
    while (!fn()) { if (G.performance.now() - t0 > (ms || 30000)) throw new Error('twin: timed out waiting for ' + (what || String(fn))); await T.sleep(50); }
  };
  var ev = function (src) { return (0, G.eval)('(' + src + ')'); };
  var r6 = function (x) { return Math.round(x * 1e6) / 1e6; };
  var copy = function (x) { return JSON.parse(JSON.stringify(x)); };
  T.cam = function () { var c = G.PILOT.camLL(); return { lat: r6(c.lat), lon: r6(c.lon), alt: r6(c.alt), agl: r6(c.agl), hdg: r6(c.hdg), pitch: r6(c.pitch), speed: r6(c.speed) }; };

  // ---- colours: '#rrggbb' or 'rgba(r, g, b, a)' -> [r, g, b]; hue as the browser ink test computes it
  T.rgb = function (c) {
    if (typeof c !== 'string') return null;
    var m = /^#([0-9a-f]{6})/i.exec(c); if (m) return [0, 2, 4].map(function (i) { return parseInt(m[1].slice(i, i + 2), 16); });
    m = /^rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)/i.exec(c); return m ? [Math.round(+m[1]), Math.round(+m[2]), Math.round(+m[3])] : null;
  };
  T.hsv = function (v) {
    var r = v[0] / 255, g = v[1] / 255, b = v[2] / 255, mx = Math.max(r, g, b), mn = Math.min(r, g, b), d = mx - mn; if (!d) return [0, 0, mx];
    var h = mx === r ? ((g - b) / d) % 6 : mx === g ? (b - r) / d + 2 : (r - g) / d + 4; h *= 60; if (h < 0) h += 360; return [h, d / mx, mx];
  };
  T.nearHue = function (style, col) {
    var a = T.rgb(style), b = T.rgb(col); if (!a || !b) return false;
    var x = T.hsv(a), y = T.hsv(b), dh = Math.min(Math.abs(x[0] - y[0]), 360 - Math.abs(x[0] - y[0]));
    return dh < 18 && x[1] > 0.45 && x[2] > 0.18;
  };

  // ---- the recorder: exactly n frames; { frames, by: { layer: { colour: { stroke, fill, fillRect, strokeRect, text, segs } } }, texts }
  T.record = async function (n) {
    var P = G.PILOT, C = G.CanvasRenderingContext2D.prototype, PP = G.Path2D && G.Path2D.prototype, cur = null, keep = [], main = G.document.getElementById('pv');
    var out = { frames: 0, by: {}, texts: [] }, names = ['stroke', 'fill', 'fillRect', 'strokeRect', 'fillText', 'strokeText', 'beginPath', 'lineTo', 'rect'], orig = {};
    names.forEach(function (k) { orig[k] = C[k]; });
    P.layers().forEach(function (l) { if (typeof l.draw !== 'function') return; var d = l.draw; keep.push([l, d]); l.draw = function () { var prev = cur; cur = String(l.id); try { return d.apply(this, arguments); } finally { cur = prev; } }; });
    function add(ctx, op, style, segs) {
      if (ctx.canvas !== main) return;
      var id = cur || 'core', key = typeof style === 'string' ? style : 'gradient', L = out.by[id] || (out.by[id] = {});
      var o = L[key] || (L[key] = { stroke: 0, fill: 0, fillRect: 0, strokeRect: 0, text: 0, segs: 0 }); o[op]++; if (segs) o.segs += segs;
    }
    C.beginPath = function () { this.__tn = 0; return orig.beginPath.apply(this, arguments); };
    C.lineTo = function () { this.__tn = (this.__tn || 0) + 1; return orig.lineTo.apply(this, arguments); };
    C.rect = function () { this.__tn = (this.__tn || 0) + 4; return orig.rect.apply(this, arguments); };
    C.stroke = function (p) { add(this, 'stroke', this.strokeStyle, p && typeof p === 'object' ? p.__tn || 0 : this.__tn || 0); return orig.stroke.apply(this, arguments); };
    C.fill = function () { add(this, 'fill', this.fillStyle, 0); return orig.fill.apply(this, arguments); };
    C.fillRect = function () { add(this, 'fillRect', this.fillStyle, 0); return orig.fillRect.apply(this, arguments); };
    C.strokeRect = function () { add(this, 'strokeRect', this.strokeStyle, 4); return orig.strokeRect.apply(this, arguments); };
    C.fillText = function (t, x, y) { add(this, 'text', this.fillStyle, 0); if (this.canvas === main) out.texts.push([cur || 'core', String(t), Math.round(x), Math.round(y)]); return orig.fillText.apply(this, arguments); };
    var pl = PP && PP.lineTo, pr = PP && PP.rect;
    if (PP) { PP.lineTo = function () { this.__tn = (this.__tn || 0) + 1; return pl.apply(this, arguments); }; PP.rect = function () { this.__tn = (this.__tn || 0) + 4; return pr.apply(this, arguments); }; }
    try { for (var i = 0; i < n; i++) { await raf(); out.frames++; } }
    finally {
      names.forEach(function (k) { C[k] = orig[k]; }); if (PP) { PP.lineTo = pl; PP.rect = pr; }
      keep.forEach(function (x) { x[0].draw = x[1]; });
    }
    return out;
  };
  // stroke() and fill() calls per layer: what the lines3d suite's COUNT measures
  T.strokeFill = function (rec, ids) {
    var o = {}; ids.forEach(function (id) { var n = 0, L = rec.by[id] || {}; Object.keys(L).forEach(function (c) { n += L[c].stroke + L[c].fill; }); o[id] = n; }); return o;
  };
  // per layer, calls and segments in colours near a voltage's hue
  T.hueBy = function (rec, col) {
    var o = {};
    Object.keys(rec.by).forEach(function (id) { var L = rec.by[id], s = { stroke: 0, fill: 0, segs: 0 }, hit = false;
      Object.keys(L).forEach(function (c) { if (!T.nearHue(c, col)) return; hit = true; s.stroke += L[c].stroke + L[c].strokeRect; s.fill += L[c].fill + L[c].fillRect; s.segs += L[c].segs; });
      if (hit) o[id] = s; });
    return o;
  };
  // pixels of the page canvas near a hue: the ink test of test_pilot_wide_kinds.py (INK), unchanged. A browser can; the harness reads none.
  T.inkPixels = function (col) {
    var c = G.document.getElementById('pv'), g = c.getContext('2d'), d = g.getImageData(0, 0, c.width, c.height).data, H0 = T.hsv(T.rgb(col))[0], n = 0;
    for (var i = 0; i < d.length; i += 4) { var x = T.hsv([d[i], d[i + 1], d[i + 2]]), dh = Math.min(Math.abs(x[0] - H0), 360 - Math.abs(x[0] - H0)); if (dh < 18 && x[1] > 0.45 && x[2] > 0.18) n++; }
    return n;
  };

  // ---- labels: what the core's placer would keep clear of, and the label font
  var LABEL_AVOID = '#hud, [data-p-zone], .p-stick, #p-sheet, #card, #credit, .p-hud-sub, .p-ticker-host, #note, #keys, .p-stick-hint, [data-p-label-avoid]';
  T.avoid = function () {
    var els = G.document.querySelectorAll(LABEL_AVOID), all = [], rects = [];
    for (var i = 0; i < els.length; i++) {
      var e = els[i], name = e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + (e.className && typeof e.className === 'string' ? '.' + e.className.trim().split(/\s+/).join('.') : '');
      all.push(name);
      if (e.hidden || e.closest('[hidden]')) continue;
      var st = G.getComputedStyle(e); if (st.display === 'none' || st.visibility === 'hidden' || +st.opacity < 0.05) continue;
      var r = e.getBoundingClientRect(); if (r.width < 2 || r.height < 2) continue;
      rects.push([i, name, Math.round(r.left * 100) / 100, Math.round(r.top * 100) / 100, Math.round(r.width * 100) / 100, Math.round(r.height * 100) / 100]);
    }
    return { all: all, rects: rects };
  };
  T.labelFont = function () {
    var cs = G.getComputedStyle(G.document.documentElement), fs = parseFloat(cs.getPropertyValue('--ga-fs-label')) || 12, fam = cs.getPropertyValue('--ga-mono').trim() || 'ui-monospace, Menlo, monospace';
    var g = G.document.createElement('canvas').getContext('2d'); g.font = '600 ' + fs + 'px ' + fam;
    var out = { fs: fs, family: fam, em: Math.round(g.measureText('MMMMMMMMMMMMMMMMMMMM').width / 20 / fs * 1e5) / 1e5, sample: g.measureText('Shorts Gardens Substation').width };
    g.font = '600 12px system-ui, sans-serif'; out.sansSample = Math.round(g.measureText('Shorts Gardens Substation').width * 100) / 100; out.sansEm = Math.round(out.sansSample / 25 / 12 * 1e5) / 1e5;
    return out;
  };
  // the document the scripts built: every id in order, and how many elements the body holds
  T.dom = function () {
    var ids = [], els = G.document.querySelectorAll('[id]'); for (var i = 0; i < els.length; i++) ids.push(els[i].tagName.toLowerCase() + '#' + els[i].id);
    return { ids: ids, body: G.document.body.querySelectorAll('*').length, panels: G.PILOT && G.PILOT.panels ? G.PILOT.panels().map(function (x) { return x.name; }) : null,
             layers: G.PILOT && G.PILOT.layers ? G.PILOT.layers().map(function (l) { return l.id + (l.visible === false ? ' (off)' : ''); }) : null,
             modules: G.PILOT && G.PILOT.modules ? G.PILOT.modules().map(function (m) { return m.name; }) : null, keys: G.PILOT && G.PILOT.keys ? G.PILOT.keys().length : null };
  };
  T.serial = function () {   // how this engine writes colours back: the recorder keys on these strings
    var g = G.document.createElement('canvas').getContext('2d'), out = {};
    ['#0054FF', 'rgba(0,0,0,0.55)', 'rgba(0,84,255,0.28)', 'rgb(1,2,3)', 'rgba(0,255,255,1)', 'rgba(51, 230, 102, 0.95)', 'rgba(156,219,255,0.16)', 'rgba(0,0,0,.92)', 'rgba(10,20,30,0.333333)', 'red', 'rgba(0,255,255,.09)'].forEach(function (c) { g.strokeStyle = '#000000'; g.strokeStyle = c; out[c] = g.strokeStyle; });
    return out;
  };

  // ================================================================ scenarios
  // 1. the stray line: test_pilot_lines3d.py::test_places_layer_obeys_grid_toggles_over_london (the page's GRID switches come from storage)
  T.strayLine = async function () {
    await T.until(function () { return G.PILOT && G.PILOT.layer('places') && G.__pilot && G.PILOT.places().length; }, 20000, 'the tour places');
    G.PILOT.flyToPlace(0, { instant: true }).catch(function () {});
    await T.frames(6);
    var ids = ['places', 'grid', 'grid-subs', 'lines3d-beacons'], rec = await T.record(8);
    return { place: G.PILOT.places()[0].name, towers: G.__pilot.towers(), cam: T.cam(), lod: G.PILOT.debug().lod, on: copy(G.PILOT.layer('grid')._api.on), frames: rec.frames, count: T.strokeFill(rec, ids),
             by: ids.reduce(function (o, id) { if (rec.by[id]) o[id] = rec.by[id]; return o; }, {}), all: rec.by, texts: rec.texts.slice(0, 40), labels: G.PILOT.labels(), dom: T.dom() };
  };

  // 2. the duplicate label (owner addendum 22): queued and drawn labels over London, at 1,091 m and over a sweep
  T.dupLabel = async function (heights, headings) {
    var P = G.PILOT;
    await T.until(function () { return G.PILOT && G.PILOT.debug().ready && G.PILOT.places().length; }, 20000, 'ready'); P = G.PILOT;
    await T.until(function () { return P.layer('grid')._api.state.subs.state === 'ready'; }, 30000, 'the substations file');
    P.flyToPlace(0, { instant: true }).catch(function () {});
    await T.frames(4);
    var pose = function (agl, hdg) { var c = P.camLL(); P.cam.z = c.alt - c.agl + agl; if (hdg != null) P.cam.yaw = hdg * Math.PI / 180; };
    pose(1091, null); await T.frames(2);
    var q = [], o = P.label; P.label = function (t, x, y, opt) { q.push([String(t), (opt && opt.group) || '', Math.round(x), Math.round(y)]); return o.apply(this, arguments); };
    await T.frames(1); P.label = o;
    var L0 = P.labels(), one = { cam: T.cam(), lod: P.debug().lod, queued: q, cap: L0.cap, culled: L0.culled, drawn: L0.drawn.map(function (l) { return [l.t, l.group, l.side, l.box]; }), avoid: T.avoid() };
    var hits = {}, poses = 0, drawn = 0, rows = [];
    for (var a = 0; a < heights.length; a++) for (var h = 0; h < headings.length; h++) {
      pose(heights[a], headings[h]); await T.frames(2);
      var L = P.labels(), by = {}; poses++; drawn += L.drawn.length;
      L.drawn.forEach(function (l) { (by[l.t] = by[l.t] || []).push(l.group); });
      Object.keys(by).forEach(function (k) { if (by[k].length > 1) (hits[k] = hits[k] || []).push(heights[a] + ' m, ' + headings[h] + ' deg: ' + by[k].join(' + ')); });
      rows.push([heights[a], headings[h], L.queued, L.drawn.length, L.cap, L.culled.cap, L.culled.overlap, L.culled.chrome, L.culled.edge, L.drawn.map(function (l) { return l.t + '|' + l.group + '|' + l.side; }).join(';')]);
    }
    return { at1091: one, sweep: { poses: poses, drawn: drawn, hits: hits, rows: rows }, font: T.labelFont(), view: [G.innerWidth, G.innerHeight, G.devicePixelRatio] };
  };

  // 3. H13 of test_highway_rules.py: per-voltage draw operations at street, regional and national height, default composition.
  //    src = { PROBE, LAYERS, NAV, SUBS_COUNT }: the suite's own in-page code, passed in as text and run unchanged.
  T.h13 = async function (src, A, REG, REG_ALT) {
    await T.until(function () { return G.PILOT && G.PILOT.modules && G.PILOT.modules().length >= 3; }, 20000, 'the modules');
    var P = G.PILOT, out = {};
    await T.sleep(4000);
    out.state = { mode: P.mode(), grid: copy(P.layer('grid')._api.on), view: P.view && P.view.get ? P.view.get() : null };
    out.probe = ev(src.PROBE)();
    var slim = function (s) { return { cam: s.cam && { alt: r6(s.cam.alt), lat: r6(s.cam.lat), lon: r6(s.cam.lon), hdg: r6(s.cam.hdg), pitch: r6(s.cam.pitch) }, dframes: s.dframes, mode: s.mode, kv: s.kv, kvHook: s.kvHook,
      ops: s.layers.filter(function (l) { return l.ops; }).reduce(function (o, l) { o[l.id] = l.ops; return o; }, {}) }; };
    var look = async function () { await T.sleep(2500); var snap = slim(await ev(src.LAYERS)(1500)); var rec = await T.record(4); return { twin: snap, cam: T.cam(), lod: P.debug().lod, rec: rec.by }; };
    var nav = await ev(src.NAV)([A, { speed: 'hyper' }, 30000]);
    out.nav = { err: nav.err || null, ms: nav.ms == null ? null : Math.round(nav.ms), arrival: nav.rec && nav.rec.arrival ? nav.rec.arrival : null };
    await T.until(function () { return !P.debug().flight; }, 30000, 'the flight to A to end');
    out.street = await look();
    await P.flyTo(REG.lat, REG.lon, { alt: REG_ALT, instant: true, pitch: -0.9 }).then(function () { return 1; }, function () { return 0; });
    out.regional = await look();
    await P.flyTo(A.lat, A.lon, { alt: 4000, dist: 9000, pitch: -0.32, instant: true }).then(function () { return 1; }, function () { return 0; });   // the suite's mid-air stop
    await T.sleep(500);
    await P.overview().then(function () { return 1; }, function () { return 0; });     // VIEW > Whole network runs this
    await T.until(function () { return !P.debug().flight; }, 30000, 'the climb to end');
    out.national = await look();
    out.subs = ev(src.SUBS_COUNT)();
    out.gridSubs = P.layer('grid')._api.state.subs.count;
    return out;
  };

  // 4. H17 of test_highway_rules.py: every GRID switch off, then nothing of the grid draws at central London or the tour place
  T.h17 = async function (src, A) {
    await T.until(function () { return G.PILOT && G.PILOT.modules && G.PILOT.modules().length >= 3; }, 20000, 'the modules');
    var P = G.PILOT, out = { turned: [], spots: {} };
    await T.sleep(4000);
    ev(src.PROBE)();
    var rows = function () { return G.document.querySelectorAll('[data-p-grid-on][aria-checked="true"]'); };
    out.before = copy(P.layer('grid')._api.on); out.total = G.document.querySelectorAll('[data-p-grid-on]').length;
    for (var i = 0; i < 12 && rows().length; i++) { var b = rows()[0]; out.turned.push(b.getAttribute('data-p-grid-on')); b.click(); await T.sleep(100); }
    out.left = rows().length; out.after = copy(P.layer('grid')._api.on);
    out.visible = ['grid', 'grid-subs', 'places'].map(function (id) { var l = P.layer(id); return [id, l ? l.visible !== false : null]; });
    var w = G.__pilot, p = w && w.place && w.place(), tp = p ? { lat: p.lat, lon: p.lon, towers: w.towers ? w.towers() : null, name: p.name || null } : null;
    out.tour_place = tp;
    var spots = [['central London street', A], ['tour place', tp]];
    for (i = 0; i < spots.length; i++) {
      if (!spots[i][1]) continue;
      await P.flyTo(spots[i][1].lat, spots[i][1].lon, { alt: 230, instant: true }).then(function () { return 1; }, function () { return 0; });
      await T.until(function () { return !P.debug().flight; }, 20000, 'still'); await T.sleep(2500);
      var snap = await ev(src.LAYERS)(1500), rec = await T.record(4), kv = {};
      Object.keys(snap.kv || {}).forEach(function (k) { var n = 0; Object.keys(snap.kv[k]).forEach(function (l) { n += snap.kv[k][l]; }); if (n) kv[k] = n; });
      var mine = {}; ['places', 'grid', 'grid-subs', 'lines3d-beacons', 'zoom-wide', 'dark-grid', 'darkfx'].forEach(function (id) { if (rec.by[id]) mine[id] = rec.by[id]; });
      out.spots[spots[i][0]] = { cam: T.cam(), lod: P.debug().lod, dframes: snap.dframes, places_ops: snap.layers.filter(function (l) { return l.id === 'places'; }).reduce(function (n, l) { return n + l.ops; }, 0),
        kv_coloured_ops: kv, ops: snap.layers.filter(function (l) { return l.ops; }).reduce(function (o, l) { o[l.id] = l.ops; return o; }, {}), rec: mine };
    }
    return out;
  };

  // 5. B11's ink test (test_pilot_wide_kinds.py): each case switched on, then off; pixels (browser only), calls by layer, the wide layer's own count
  T.wideKinds = async function (cases, quality) {
    await T.until(function () { return G.PILOT && G.PILOT.budget && G.PILOT.layers().length > 8; }, 30000, 'the layers');
    var P = G.PILOT, api = P.layer('grid')._api, out = [];
    if (P.stop) P.stop();
    var r = P.layer('repd'); if (r) { P.setLayerVisible('repd', true); if (r._api && r._api.load) r._api.load().catch(function () {}); }
    await T.until(function () { return ['400', '275', '132', '66'].every(function (k) { return api.state[k].state === 'ready'; }); }, 90000, 'the four voltage files');
    api.setOn('subs', false);
    var col = function (k) { return (api.col && api.col(k)) || (P.lines3d && P.lines3d.colour(k)); };
    var look = async function (c) {
      await T.sleep(1500);
      if (quality != null && P.budget.quality) { P.budget.quality(quality); await T.frames(3); }
      var px = T.inkPixels(c), rec = await T.record(1), z = P.zoomout && P.zoomout.stats ? P.zoomout.stats() : null;
      return { px: px, hue: T.hueBy(rec, c), q: P.budget.stats().q, thin: z && z.thin ? z.thin : null, segs: z ? z.segs : null };
    };
    for (var i = 0; i < cases.length; i++) {
      var k = cases[i][0], c = col(k);
      api.setOn(k, true);
      if (P.stop) P.stop();
      await P.flyTo(cases[i][1], cases[i][2], { instant: true, alt: cases[i][3], dist: 0, pitch: cases[i][4] == null ? -1.45 : cases[i][4], hdg: 0, beacon: false, label: 'wide test', source: 'test' });
      var on = await look(c);
      api.setOn(k, false);
      var off = await look(c);
      api.setOn(k, true);
      out.push({ kv: k, lat: cases[i][1], lon: cases[i][2], agl: cases[i][3], pitch: cases[i][4], colour: c, lod: P.debug().lod, cam: T.cam(), on: on, off: off });
    }
    return out;
  };
})(typeof globalThis !== 'undefined' ? globalThis : window);
