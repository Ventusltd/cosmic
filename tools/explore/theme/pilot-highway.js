/* Pilot module "highway" (HWY lane DARKSCADA / PYLON-52, folded by WP13 / SV-1): the Grid Highway look of Drone View.
   The view itself (Satellite | Grid Highway | Map, key Y, the one storage key 'pilot.view' and the URL rules) belongs
   to pilot-view.js; this module only engages and releases the look when that module asks (PILOT.highway.engage).
   Satellite is the default view (owner addendum 8); the Grid Highway is the dark wireframe view, one tap away. It builds on other modules through the PILOT contract v1 and their own
   controls; it owns no data and fetches nothing. It never loads LiDAR (that waits for arrival: pilot-arrival.js).
   - Layers on: 400 / 275 / 132 / 66 kV lines and substations (pilot-grid, via its own setOn), UKPN secondaries
     (pilot-ukpn), REPD sites (pilot-repd, via its own switch). The user's previous choices are remembered and put
     back when the Grid Highway is left.
   - Ground: pilot-dark's opaque 'wire' ground over the core's stylised ground (core mode 'grid'), so no imagery is
     downloaded; pilot-horizon.js carries the wire to the horizon. engage(true, {ground: 'none'}) keeps the glow over
     imagery instead (no view uses it today). Glow: pilot-dark (focus 10 km, focus vignette OFF so you are never in a
     tiny square) and pilot-darkfx are reused through their events ('dark:set'); nothing redrawn.
   - National view: ZOOMOUT's 'zoom-wide' layer is the one national layer (this module draws none).
   - Palette: GridAtlas line colours by voltage (pinned below), GridAtlas SCADA readout style (black, #00ffff,
     Courier New). Node beacons: a light column on each substation, height and colour by voltage class; unknown
     voltage is drawn neutral grey and reads "unknown"; the focused node gets a tall cyan column and a ring.
   - Star pose: STAR = {agl 900 m, pitch -28 degrees}, the core field of view kept (horizon 12 to 25 percent from the
     top). PILOT.highway.star(target?) flies there (HYPERJUMP and ZOOMOUT may call it with a target); applied once on
     load when no deep link sets a pose and the Grid Highway is the view (the default Satellite opening is left as the
     owner approved it); "Back to star view" in VIEW (pilot-view.js). Emits 'star:pose'.
   - Readouts (in the existing HUD details, #hud-x status slot): ID, NAME, kV, LINKS, DIST of the focused node.
     The focus is the node a navigate call / tap / pick chose, else the nearest substation (labelled "nearest").
     LINKS = PILOT.graph neighbours when that module is loaded, else mapped line ends that snap to the substation
     (OSM geometry; network adjacency only). DIST = straight line from the camera (PILOT.dist, R_ATLAS 6378.137 km).
     Anything missing reads "unknown", never zero.
   - HONESTY: "SCADA" here is SCADA-style navigation and readouts, NOT operational telemetry. A permanent line under
     the HUD strip says "Illustrative network model from public data · not live"; the details add "not a connection
     study". No flows, loads, ratings or states are shown or implied.
   Events: in  'highway:set' {on} (routed to pilot-view.js), 'highway:focus' node|null (navigate lanes: emit on
               arrival), 'pick', 'grid:select', 'ukpn:select', 'dark:state';
           out 'highway:state' {on, focus, ground}, 'star:pose' {lat, lon, agl, pitchDeg, target}.
   Handle: PILOT.highway = { on(), set(on), engage(on, {ground}), focus(node), star(target, opts), STAR, state() }.
   Provenance: line colours Ventusltd/gridatlas atlas/releases/202608300453-atlas-v9/index.html lines 144-150
     (sha256 87a3aaf463843ce33ed5c151096395715cbc80f2575bcb7208f271e94d2ec467), the same values pilot-dark.js pins;
     readout style atlas/releases/202608300453-atlas-v9/ventusv8.css lines 1, 9, 12-19, 22
     (sha256 1d4be1b676666192183e772562f8cb7ee91e0c6e2ee8919f5f9d6d257f59a8b4). Values only, no code copied. */
(function () {
  'use strict';
  if (!window.PILOT) return;
  var P = window.PILOT, D = document, W = window;
  P.module('highway', { version: '2', owner: 'HWY DARKSCADA / PYLON-52, folded by WP13 (SV-1)' });

  // ---- S01 GridAtlas palette (pinned above)
  var KV = { '400': '#0054ff', '275': '#ff0000', '220': '#ff9900', '132': '#00cc00', '66': '#b200ff' };
  var UKPN_COL = '#ff00ff', SUB_COL = '#ffffff', UNKNOWN_COL = '#8a8f98', CYAN = '#00ffff';   // unknown voltage: neutral grey, never a class colour
  var TAG = 'Illustrative network model from public data · not live';
  var NOTE = 'SCADA-style readouts, not operational telemetry · not a connection study · unknown, never zero';
  function clsOf(kv) { kv = +kv || 0; if (kv > 1000) kv /= 1000; return kv >= 400 ? 400 : kv >= 275 ? 275 : kv >= 220 ? 220 : kv >= 132 ? 132 : kv >= 66 ? 66 : kv > 0 ? 33 : 0; }
  function colOf(kv) { var c = clsOf(kv); return KV[String(c)] || (c ? SUB_COL : UNKNOWN_COL); }
  var esc = P.esc || function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return '&#' + c.charCodeAt(0) + ';'; }); };
  function reduced() { return !!(P.reduced || (W.matchMedia && W.matchMedia('(prefers-reduced-motion: reduce)').matches)); }

  // ---- S02 state (the view, its storage key and the URL rules live in pilot-view.js)
  var S = { on: false, ground: 'none', prev: null, focus: null, auto: null, subs: [], subsT: 0, autoT: 0, hudT: 0, hudHtml: '', dark: null, links: {} };
  // Star pose (STARVIEW SV-1, owner default 2026-12-06): 900 m above ground, pitch -28 degrees, core field of view kept.
  // cruise is the preset's named speed for callers; star() itself never starts the camera moving.
  var STAR = { agl: 900, pitchDeg: -28, cruise: 'FAST 1' };

  function gridApi() { var l = P.layer && P.layer('grid'); return l && l._api ? l._api : null; }
  function layerVis(id) { var l = P.layer && P.layer(id); return l ? l.visible !== false : null; }
  function darkInfo(cb) { var got = null; try { P.emit('dark:debug', { reply: function (d) { got = d; } }); } catch (e) { /* none */ } cb(got); }

  // ---- S03 switch all grid layers on (each module's own control), remember and restore the user's choices
  var GRID_KINDS = ['400', '275', '132', '66', 'subs'];
  function allLayersOn() {
    var api = gridApi(), prev = { grid: null, ukpn: layerVis('ukpn'), repd: layerVis('repd'), dark: null };
    if (api && api.on && api.setOn) {
      prev.grid = {}; GRID_KINDS.forEach(function (k) { prev.grid[k] = !!api.on[k]; });
      GRID_KINDS.forEach(function (k) { if (!api.on[k]) api.setOn(k, true); });
    }
    if (prev.ukpn === false) setUkpn(true);
    if (prev.repd === false) setRepd(true);
    darkInfo(function (d) { prev.dark = d ? { on: !!d.on, km: d.km, ground: d.ground } : null; });
    P.emit('dark:set', { mask: false, quiet: true, ground: S.ground, km: 10, on: true });
    return prev;
  }
  function restore(prev) {
    if (!prev) return;
    var api = gridApi();
    if (api && api.setOn && prev.grid) GRID_KINDS.forEach(function (k) { if (!!api.on[k] !== prev.grid[k]) api.setOn(k, prev.grid[k]); });
    if (prev.ukpn === false) setUkpn(false);
    if (prev.repd === false) setRepd(false);
    var d = prev.dark || { on: false, km: 2, ground: 'dim' };
    P.emit('dark:set', { mask: true, quiet: false, km: d.km, ground: d.ground, on: d.on });
  }
  function setUkpn(on) {
    if (P.setLayerVisible) P.setLayerVisible('ukpn', on);
    var own = D.querySelector('.p-ukpn-acts [aria-pressed]'); if (own) own.setAttribute('aria-pressed', on ? 'true' : 'false');
  }
  function setRepd(on) {
    var cb = D.querySelector('.p-repd-tog input[type=checkbox]');
    if (cb) { if (cb.checked !== on) cb.click(); } else if (P.setLayerVisible) P.setLayerVisible('repd', on);
  }

  // ---- S04 node focus: navigate / tap / pick, else the nearest substation
  function normNode(n, how) {
    if (!n || !isFinite(+n.lat) || !isFinite(+n.lon)) return null;
    return { id: n.id != null ? String(n.id) : null, name: n.name || n.title || null, kv: n.kv != null ? n.kv : n.voltage_kv,
      voltage: n.voltage || null, lat: +n.lat, lon: +n.lon, kind: n.kind || n.type || null, how: how || 'selected',
      connections: n.connections != null ? n.connections : n.degree != null ? n.degree : n.neighbours || n.neighbors || null };
  }
  function setFocus(n, how) {
    S.focus = normNode(n, how);
    if (S.focus && !S.focus.id) S.focus.id = idFor(S.focus);
    S.hudT = 0; emitState();
  }
  function idFor(n) {   // a stable display id: the grid layer's own index when the point is one of its substations
    var G = P.graph;   // pilot-graph.js ids (gridatlas.navigate nid) first, so both apps name the node the same way
    if (G && typeof G.nearest === 'function') {
      try { var r = G.nearest(n.lat, n.lon); if (r && r.node && r.km != null && r.km < 0.03) return String(r.node.nid || r.node.id); } catch (e0) { /* fall through */ }
    }
    var api = gridApi(), sb = api && api.subs && api.subs(), e = sb && api.endSub ? api.endSub(n.lat, n.lon) : null;
    if (e && e.d < 30) return 'grid-sub-' + e.i;
    return 'pt:' + n.lat.toFixed(5) + ',' + n.lon.toFixed(5);
  }
  P.on('highway:focus', function (n) { setFocus(n, 'selected'); });
  P.on('pick', function (d) {
    var it = d && d.item; if (!it || !S.on) return;
    var kind = /^grid-sub-/.test(it.id) ? 'substation' : /^repd:/.test(it.id) ? 'REPD site' : /^grid-\d+-/.test(it.id) ? 'line' : d.layer === 'ukpn' ? 'UKPN secondary' : null;
    if (!kind) return;
    var kvm = /^(\d+) kV/.exec(it.cap || '') || /(\d+) kV/.exec(it.cap || '');
    setFocus({ id: it.id, name: it.title, lat: it.lat, lon: it.lon, kind: kind, kv: kvm ? +kvm[1] : null }, 'selected');
  });
  P.on('grid:select', function (d) { if (S.on && d && (!S.focus || S.focus.name !== d.name)) setFocus({ name: d.name, kv: d.kv, lat: d.lat, lon: d.lon, kind: 'substation' }, 'selected'); });
  P.on('ukpn:select', function (d) { if (S.on && d) setFocus({ id: 'ukpn:' + d.id, name: 'UKPN secondary ' + (d.id || ''), kv: d.voltage, lat: d.lat, lon: d.lon, kind: 'UKPN secondary' }, 'selected'); });
  P.on('dark:state', function (d) { S.dark = d || null; });

  function refreshAuto(c) {
    var done = false;
    try {
      P.emit('grid:query', { lat: c.lat, lon: c.lon, n: 1, reply: function (l) {
        if (done) return; done = true; var o = l && l[0];
        S.auto = o ? normNode({ name: o.name, kv: o.kv, voltage: o.voltage, lat: o.lat, lon: o.lon, kind: 'substation' }, 'nearest') : null;
        if (S.auto) S.auto.id = idFor(S.auto);
      } });
    } catch (e) { /* grid module missing: no auto focus */ }
  }
  function refreshSubs(c) {
    var rM = Math.max(3000, Math.min(60000, (c.agl || 0) * 8)), done = false;
    try {
      P.emit('grid:query', { lat: c.lat, lon: c.lon, n: 140, radiusM: rM, reply: function (l) {
        if (done) return; done = true; S.subs = (l || []).map(function (o) { return { lat: o.lat, lon: o.lon, kv: o.kv, name: o.name }; });
      } });
    } catch (e) { S.subs = []; }
  }

  // ---- S05 LINKS: graph module first, else mapped line ends snapping to the substation (pilot-grid geometry)
  function linksOf(n) {
    if (!n) return null;
    var c = n.connections;
    if (typeof c === 'number' && isFinite(c)) return { n: c, src: 'network model' };
    if (Array.isArray(c)) return { n: c.length, src: 'network model' };
    var G = P.graph;
    if (G && typeof G.neighbours === 'function' && n.id) {
      try {
        var nb = G.neighbours(n.id); if (Array.isArray(nb) && nb.length) return { n: nb.length, src: 'network model' };
        if (G.get && G.get(n.id)) return { n: null, src: 'no link inferred in the network model' };   // unknown, never "none"
      } catch (e) { /* fall through */ }
    }
    if (n.kind && n.kind !== 'substation') return null;
    var key = n.id + '|' + loadedKinds().join(',');
    if (S.links[key] !== undefined) return S.links[key];
    return (S.links[key] = lineEnds(n));
  }
  function loadedKinds() { var api = gridApi(); return api && api.lines ? ['400', '275', '132', '66'].filter(function (k) { var L = api.lines(k); return L && L.lines; }) : []; }
  function lineEnds(n) {
    var api = gridApi(), kinds = loadedKinds(); if (!api || !api.endSub || !kinds.length) return null;
    var me = api.endSub(n.lat, n.lon); if (!me || me.d > 60) return null;
    var cnt = 0, box = 0.03;
    kinds.forEach(function (k) {
      var Lk = api.lines(k), ll = Lk.ll;
      Lk.lines.forEach(function (L) {
        var a = L.s * 2, b = (L.s + L.n - 1) * 2, hit = false;
        [a, b].forEach(function (i) {
          if (hit || Math.abs(ll[i] - n.lat) > box || Math.abs(ll[i + 1] - n.lon) > box * 1.7) return;
          var e = api.endSub(ll[i], ll[i + 1]); if (e && e.i === me.i) hit = true;
        });
        if (hit) cnt++;
      });
    });
    // HONESTY: none found is unknown, never zero; with only some classes loaded the count is a lower bound
    if (!cnt) return null;
    var all = kinds.length === 4;
    return { n: (all ? '' : 'at least ') + cnt, src: 'mapped line ends (' + kinds.join('/') + ' kV loaded)' };
  }

  // ---- S06 readouts (HUD details) + the permanent honesty line under the HUD strip
  var HDG = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'];
  function fmtD(m) { if (m == null || !isFinite(m)) return 'unknown'; return m < 1000 ? Math.round(m) + ' m' : (m / 1000).toFixed(m < 10000 ? 2 : m < 100000 ? 1 : 0) + ' km'; }
  function kvText(n) {
    if (n.voltage) {
      var vs = String(n.voltage).split(/[;,]/).map(function (x) { return parseFloat(x) / 1000; })   // OSM voltage is in volts
        .filter(function (x) { return x > 0; });
      if (vs.length) return vs.sort(function (a, b) { return b - a; }).map(function (x) { return Math.round(x * 100) / 100; }).join(' / ') + ' kV';
    }
    var c = clsOf(n.kv); return c ? c + ' kV class' : 'unknown';
  }
  function readout() {
    var n = S.focus || S.auto, c = P.camLL ? P.camLL() : null;
    var rows, head = 'GRID HIGHWAY · FOCUS ' + (n ? (n.how === 'nearest' ? 'nearest node' : 'selected node') : 'none');
    if (n) {
      var d = c && P.dist ? P.dist(c.lat, c.lon, n.lat, n.lon) : null, br = c && P.bearing ? P.bearing(c.lat, c.lon, n.lat, n.lon) : null;
      var lk = linksOf(n), sw = colOf(n.kv);
      rows = [['ID', esc(n.id || 'unknown')], ['NAME', esc(n.name || 'unknown') + (n.kind && n.kind !== 'substation' ? ' <small>' + esc(n.kind) + '</small>' : '')],
        ['kV', '<i class="p-highway-sw" style="background:' + sw + '"></i>' + esc(kvText(n))],
        ['LINKS', lk ? (lk.n == null ? 'unknown' : lk.n ? esc(lk.n) : 'none found') + ' <small>' + esc(lk.src) + '</small>' : 'unknown'],
        ['DIST', esc(fmtD(d)) + (d != null && br != null && d > 1 ? ' ' + HDG[Math.round(((br % 360) + 360) % 360 / 45) % 8] : '') + ' <small>straight line</small>']];
    } else rows = [['ID', 'unknown'], ['NAME', 'unknown'], ['kV', 'unknown'], ['LINKS', 'unknown'], ['DIST', 'unknown']];
    return '<div class="p-highway-scada" role="group" aria-label="Grid Highway readout"><p class="p-highway-h">' + esc(head) + '</p>' +
      '<dl class="p-highway-dl">' + rows.map(function (r) { return '<div><dt>' + r[0] + '</dt><dd data-p-highway="' + r[0].toLowerCase() + '">' + r[1] + '</dd></div>'; }).join('') + '</dl>' +
      '<p class="p-highway-note">' + esc(TAG) + ' · ' + esc(NOTE) + '</p></div>';
  }
  function renderHud(force) {
    if (!S.on) { P.hud('status:highway', null); S.hudHtml = ''; return; }
    var h = readout(); if (!force && h === S.hudHtml) return;
    S.hudHtml = h; P.hud('status:highway', h);
  }
  var tag = null;
  function renderTag() {
    var hud = D.getElementById('hud'); if (!hud) return;
    if (!tag) { tag = D.createElement('p'); tag.className = 'p-highway-tag'; tag.setAttribute('role', 'note'); tag.textContent = TAG; }
    if (S.on && tag.parentNode !== hud) { var x = D.getElementById('hud-alert'); hud.insertBefore(tag, x || null); }
    tag.hidden = !S.on;
  }

  // ---- S08 layer: node beacons (52). The national layer is ZOOMOUT's 'zoom-wide'; the horizon wire is pilot-horizon.js.
  var sprites = {};
  function sprite(col) {
    if (sprites[col]) return sprites[col];
    var c = D.createElement('canvas'); c.width = c.height = 32;
    var x = c.getContext('2d'), gr = x.createRadialGradient(16, 16, 0, 16, 16, 16);
    gr.addColorStop(0, '#ffffff'); gr.addColorStop(0.2, col); gr.addColorStop(1, 'rgba(0,0,0,0)');
    x.fillStyle = gr; x.fillRect(0, 0, 32, 32); return (sprites[col] = c);
  }
  var KV_H = { 400: 1, 275: 0.8, 220: 0.7, 132: 0.6, 66: 0.45, 33: 0.32, 0: 0.32 };
  var beacons = {
    id: 'hwy-beacons', title: 'Grid Highway node beacons', order: 52, visible: false,
    draw: function (g, v, now) {
      var c = v.cam, agl = Math.max(0, c.agl || 0), base = Math.max(40, Math.min(5000, agl * 0.14)), drawn = 0, max = (v.lod || 0) >= 2 ? 90 : 140;
      var ph = reduced() ? 1 : 0.75 + 0.25 * Math.sin((now || 0) / 420);
      g.lineCap = 'round';
      for (var i = 0; i < S.subs.length && drawn < max; i++) {
        var o = S.subs[i], cl = clsOf(o.kv), col = colOf(o.kv), z = P.ground(o.lat, o.lon), h = base * (KV_H[cl] || 0.32);
        var a = v.project(o.lat, o.lon, z), t = v.project(o.lat, o.lon, z + h);
        if (!a || !t || (a.x < -20 && t.x < -20) || (a.x > v.w + 20 && t.x > v.w + 20) || (t.y > v.h + 20) || (a.y < -20)) continue;
        g.strokeStyle = col; g.globalAlpha = 0.18; g.lineWidth = 5; g.beginPath(); g.moveTo(a.x, a.y); g.lineTo(t.x, t.y); g.stroke();
        g.globalAlpha = 0.9; g.lineWidth = 1.4; g.stroke();
        var r = cl >= 275 ? 7 : cl >= 132 ? 5.5 : 4.5; g.globalAlpha = ph; g.drawImage(sprite(col), t.x - r, t.y - r, r * 2, r * 2);
        drawn++;
      }
      g.globalAlpha = 1; beacons._drawn = drawn;
      var n = S.focus || S.auto; if (!n) return;
      var z0 = P.ground(n.lat, n.lon), hh = Math.max(120, base * 2.2), p0 = v.project(n.lat, n.lon, z0), p1 = v.project(n.lat, n.lon, z0 + hh);
      if (!p0 || !p1) return;
      g.strokeStyle = CYAN; g.globalAlpha = 0.22 * ph; g.lineWidth = 9; g.beginPath(); g.moveTo(p0.x, p0.y); g.lineTo(p1.x, p1.y); g.stroke();
      g.globalAlpha = 1; g.lineWidth = 2; g.stroke();
      var rr = Math.max(30, hh * 0.25), xy = P.fromLatLon(n.lat, n.lon); g.beginPath();
      for (var k = 0; k <= 36; k++) { var an = k / 36 * Math.PI * 2, q = v.projectXYZ(xy[0] + Math.cos(an) * rr, xy[1] + Math.sin(an) * rr, z0); if (!q) { g.beginPath(); continue; } if (k) g.lineTo(q.x, q.y); else g.moveTo(q.x, q.y); }
      g.globalAlpha = 0.7; g.lineWidth = 1.5; g.stroke(); g.globalAlpha = 1;
      if (P.label && n.name) P.label(n.name, p1.x, p1.y, { pri: 95, color: CYAN, r: 4, weight: 700, max: 36, group: 'highway', key: 'highway-focus' });
    }
  };
  var LAYERS = [beacons];
  LAYERS.forEach(function (l) { P.addLayer(l); });

  P.onFrame(function () {
    if (!S.on || !P.camLL) return;
    var c = P.camLL(), now = performance.now();
    if (now - S.subsT > 1000) { S.subsT = now; refreshSubs(c); }
    if (now - S.autoT > 600) { S.autoT = now; refreshAuto(c); }
    if (now - S.hudT > 250) { S.hudT = now; renderHud(false); }
  });

  // ---- S09 engage / release (asked by pilot-view.js; no storage, no URL here)
  function emitState() { P.emit('highway:state', { on: S.on, ground: S.ground, focus: S.focus || S.auto || null }); }
  function engage(on, o) {
    on = !!on; o = o || {};
    var g = o.ground === 'wire' ? 'wire' : o.ground === 'none' ? 'none' : S.ground;
    if (on === S.on) {
      if (on && g !== S.ground) { S.ground = g; P.emit('dark:set', { ground: g }); emitState(); }
      return S.on;
    }
    S.on = on; S.ground = g;
    if (on) { S.prev = allLayersOn(); S.subsT = S.autoT = S.hudT = 0; }
    else { restore(S.prev); S.prev = null; S.focus = null; S.auto = null; S.subs = []; }
    LAYERS.forEach(function (l) { l.visible = on; });
    D.documentElement.classList.toggle('p-highway-on', on);
    renderTag(); renderHud(true); emitState();
    return S.on;
  }
  function viewSet(on) {   // a request from outside: the view module decides (and remembers the choice)
    if (P.view && P.view.set) { P.view.set(on ? 'highway' : 'sat'); return S.on; }
    return engage(on);
  }
  P.on('highway:set', function (d) { if (d && 'on' in d) viewSet(!!d.on); });

  // ---- S10 star pose
  function ahead(lat, lon, hdg, m) {   // a point m metres ahead on the local plane (short distances only)
    var xy = P.fromLatLon(lat, lon), r = hdg * Math.PI / 180, ll = P.toLatLon(xy[0] + Math.sin(r) * m, xy[1] + Math.cos(r) * m);
    return { lat: ll[0], lon: ll[1] };
  }
  function star(target, o) {
    o = o || {};
    var c = P.camLL ? P.camLL() : null;
    if (!c || !P.flyTo) { var no = Promise.reject(new Error('star: camera unknown')); no.catch(function () {}); return no; }
    var pitch = STAR.pitchDeg * Math.PI / 180, sd = STAR.agl / Math.tan(-pitch), t = null, hdg;
    if (target && isFinite(+target.lat) && isFinite(+target.lon)) {
      t = { lat: +target.lat, lon: +target.lon };
      var dm = P.dist(c.lat, c.lon, t.lat, t.lon);
      hdg = o.hdg != null ? +o.hdg : dm > 50 && P.bearing ? P.bearing(c.lat, c.lon, t.lat, t.lon) : c.hdg;
    } else {
      hdg = o.hdg != null ? +o.hdg : c.hdg;
      t = ahead(c.lat, c.lon, hdg, sd);   // keep the camera where it is: look at the point the star pose sees
    }
    var fo = { alt: STAR.agl, pitch: pitch, dist: sd, hdg: hdg, source: o.source || 'star', beacon: !!target,
               label: target && (target.name || target.label) ? String(target.name || target.label) : '' };
    if (o.instant) fo.instant = true;
    if (o.duration != null) fo.duration = o.duration;
    return P.flyTo(t.lat, t.lon, fo).then(function (info) {
      var e = P.camLL();
      P.emit('star:pose', { lat: e.lat, lon: e.lon, agl: Math.round(e.agl), pitchDeg: Math.round(e.pitch * 1800 / Math.PI) / 10,
                            target: target ? { lat: t.lat, lon: t.lon } : null });
      return info;
    });
  }
  // applied once on load when no deep link sets a pose: after the opening arrival at the first place
  var DEEP = /[?&#](?:at|place|file|sec)=/.test(location.search + location.hash);
  var starDone = DEEP;
  P.on('arrive', function (info) {
    if (starDone || !info || info.source !== 'place') return;
    starDone = true;
    if (!S.on) return;   // only when the Grid Highway is the view at start
    setTimeout(function () { star({ lat: info.lat, lon: info.lon }, { source: 'star' }).catch(function () {}); }, 0);
  });

  P.highway = {
    on: function () { return S.on; }, set: viewSet, engage: engage,
    focus: function (n) { setFocus(n, 'selected'); return S.focus; },
    star: star, STAR: STAR,
    state: function () { return { on: S.on, ground: S.ground, focus: S.focus || S.auto || null, subs: S.subs.length, beacons: beacons._drawn || 0, tag: TAG, palette: KV, star: STAR }; }
  };
})();
