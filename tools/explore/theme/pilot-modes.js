/* Pilot MAP (CARTO dark, light) / SATELLITE ground modes, terrain relief and attribution (Pilot-200 W03, BASEMAP-46).
   Plain script, no libraries, no CDN. Builds only on the window.PILOT contract v1 (registerMode, setMode, hud,
   panel, credit, hash, ground, on/emit). Nothing is stored on disk; the tile cache is memory-bounded.

   Ground sources (exactly as the estate's GridAtlas gives them; no other hosts):
   - MAP (dark, the Map default): CARTO dark_all raster, credit "© OpenStreetMap contributors · © CARTO", exactly as
     GridAtlas draws it (Ventusltd/gridatlas@9d855697c18b00d1f5314476dc6e4814467992c8
     atlas/labs/lightning-grid/map-view.mjs lines 28-31, source 'carto-dark'; file sha256
     dbfa03f92f15db02496f25c57ebb3bd2a2f3db568ccc980f4522880608393d5e).
   - LIGHT (Map, light, a comparison only; owner addenda 6 to 8): CARTO light_all raster on the same host, path
     pattern and credit as the dark style, drawn dimmed by pilot-view.js under the always-dark chrome; the bare ground
     beyond the tiles stays dark. GridAtlas itself uses no lighter CARTO style (checked at gridatlas@98b5004c: only
     dark_all and the dark-matter GL style): this URL follows CARTO's own naming beside dark_all, not GridAtlas.
   - The OpenStreetMap standard tiles (STREET) were removed (owner addendum 8: CARTO colours, as GridAtlas).
   - SAT: the core's built-in 'sat' ground (Esri World Imagery + AWS Terrain Tiles) with the core's credits.
   Terrain: the map mesh sits on PILOT.ground() (core's AWS Terrain Tiles); relief shading is computed from it. */
(function () {
  'use strict';
  if (!window.PILOT) return;
  var PILOT = window.PILOT, D = document;

  // ---- S01: sources
  var SRC = {
    map: { title: 'Map, dark', label: 'MAP', url: 'https://basemaps.cartocdn.com/dark_all/{z}/{x}/{y}.png',
           credit: '© OpenStreetMap contributors · © CARTO', maxIn: 4, zmax: 18, bg: '#0e0e10',
           ref: 'gridatlas atlas/labs/lightning-grid/map-view.mjs (carto-dark)',
           links: [['OpenStreetMap copyright', 'https://www.openstreetmap.org/copyright'], ['CARTO attributions', 'https://carto.com/attributions']] },
    light: { title: 'Map, light', label: 'LIGHT', url: 'https://basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png',
           credit: '© OpenStreetMap contributors · © CARTO', maxIn: 4, zmax: 18, bg: '#0b0e14',   // bare ground stays dark: GridAtlas map background (ventusv8.css .map-container)
           ref: 'CARTO light_all beside gridatlas carto-dark (atlas/labs/lightning-grid/map-view.mjs); not in GridAtlas',
           links: [['OpenStreetMap copyright', 'https://www.openstreetmap.org/copyright'], ['CARTO attributions', 'https://carto.com/attributions']] }
  };
  var SAT_INFO = { label: 'SAT', title: 'Satellite', credit: 'Imagery: Esri, Maxar, Earthstar Geographics',
                   ref: 'core pilot.js built-in (globalgrid2050 energy-transition-simulator overlay.html)',
                   links: [['Esri World Imagery', 'https://www.arcgis.com/home/item.html?id=10df2279f9684e4a9f6a7f08febac2a9']] };
  var TERRAIN = { credit: 'Terrain: AWS Terrain Tiles (open)', link: ['AWS Terrain Tiles (Registry of Open Data)', 'https://registry.opendata.aws/terrain-tiles/'] };
  var ORDER = ['map', 'sat', 'light'];   // light last: key M meets it after the views it had before
  var DEFAULT = 'sat';

  // ---- S02: slippy tile maths
  function tileXY(lat, lon, z) {
    var n = Math.pow(2, z), r = lat * Math.PI / 180;
    return [(lon + 180) / 360 * n, (1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * n];
  }
  function tileLL(x, y, z) {
    var n = Math.pow(2, z), lon = x / n * 360 - 180, r = Math.atan(Math.sinh(Math.PI * (1 - 2 * y / n)));
    return [r * 180 / Math.PI, lon];
  }

  // ---- S03: memory-bounded tile cache (per source), few requests in flight
  var CAP = 160, cache = {}, size = 0, tick = 0, held = false;
  var stats = { requested: 0, loaded: 0, failed: 0, evicted: 0 };
  function st(s) { return s.st || (s.st = { inflight: 0, ok: 0, fails: 0, dead: false, noted: false }); }
  function evict() {
    while (size > CAP) {
      var oldK = null, oldU = Infinity;
      for (var k in cache) { var t = cache[k]; if (!t.loading && t.used < oldU) { oldU = t.used; oldK = k; } }
      if (oldK === null) return;
      var o = cache[oldK]; if (o.im) { o.im.onload = o.im.onerror = null; o.im.src = ''; }
      delete cache[oldK]; size--; stats.evicted++;
    }
  }
  // Returns the cached tile ({ok, im}) or starts a request when allowed; null when nothing is available yet.
  function getTile(name, z, x, y, mayLoad) {
    var n = Math.pow(2, z); if (y < 0 || y >= n) return null;
    x = ((x % n) + n) % n;
    var s = SRC[name], k = name + '/' + z + '/' + x + '/' + y, t = cache[k];
    if (t) { t.used = ++tick; return t; }
    var S = st(s);
    if (!mayLoad || PILOT.offline || S.dead || held || S.inflight >= s.maxIn) return null;
    t = cache[k] = { ok: false, loading: true, used: ++tick, im: new Image() };
    size++; S.inflight++; stats.requested++;
    t.im.crossOrigin = 'anonymous';
    t.im.onload = function () { t.loading = false; t.ok = true; S.inflight--; S.ok++; stats.loaded++; changed(); };
    t.im.onerror = function () {
      t.loading = false; t.err = true; S.inflight--; S.fails++; stats.failed++;
      if (!S.ok && S.fails >= 8) { S.dead = true; changed(); }   // S09
      setTimeout(function () { if (cache[k] === t) { delete cache[k]; size--; } }, 15000);   // retry later
    };
    t.im.src = s.url.replace('{z}', z).replace('{x}', x).replace('{y}', y);
    evict();
    return t;
  }

  // ---- S07: zoom from height above ground and pitch; S18: one level coarser when fast/high
  var fastLevel = 0, flying = false;
  function zoomFor(agl, pitch, zmax) {
    var down = Math.max(0.35, Math.sin(-(pitch == null ? -1.45 : pitch)));
    var eff = Math.max(100, (agl || 0) / down);
    var z = Math.round(16 - Math.log(eff / 100) / Math.LN2);
    if (fastLevel >= 2 || (flying && agl > 3000)) z -= 1;
    return Math.max(agl > 20000 ? 4 : 9, Math.min(zmax || 18, z));   // ZOOMOUT: z4 at the top
  }

  // ---- S04: draw an image region onto a projected ground mesh (affine triangles)
  function affine(g, im, s0, s1, s2, u0, u1, u2) {
    var den = u0[0] * (u1[1] - u2[1]) + u1[0] * (u2[1] - u0[1]) + u2[0] * (u0[1] - u1[1]); if (!den) return;
    var a = (s0.x * (u1[1] - u2[1]) + s1.x * (u2[1] - u0[1]) + s2.x * (u0[1] - u1[1])) / den,
        b = (s0.y * (u1[1] - u2[1]) + s1.y * (u2[1] - u0[1]) + s2.y * (u0[1] - u1[1])) / den,
        c = (s0.x * (u2[0] - u1[0]) + s1.x * (u0[0] - u2[0]) + s2.x * (u1[0] - u0[0])) / den,
        d = (s0.y * (u2[0] - u1[0]) + s1.y * (u0[0] - u2[0]) + s2.y * (u1[0] - u0[0])) / den,
        e = (s0.x * (u1[0] * u2[1] - u2[0] * u1[1]) + s1.x * (u2[0] * u0[1] - u0[0] * u2[1]) + s2.x * (u0[0] * u1[1] - u1[0] * u0[1])) / den,
        f = (s0.y * (u1[0] * u2[1] - u2[0] * u1[1]) + s1.y * (u2[0] * u0[1] - u0[0] * u2[1]) + s2.y * (u0[0] * u1[1] - u1[0] * u0[1])) / den;
    var mx = (s0.x + s1.x + s2.x) / 3, my = (s0.y + s1.y + s2.y) / 3, gr = function (p) {   // grow the clip ~0.6 px: no hairline seams
      var dx = p.x - mx, dy = p.y - my, l = Math.hypot(dx, dy) || 1; return [p.x + dx / l * 0.6, p.y + dy / l * 0.6]; };
    var q0 = gr(s0), q1 = gr(s1), q2 = gr(s2);
    g.save(); g.beginPath(); g.moveTo(q0[0], q0[1]); g.lineTo(q1[0], q1[1]); g.lineTo(q2[0], q2[1]); g.closePath(); g.clip();
    g.transform(a, b, c, d, e, f); g.drawImage(im, 0, 0); g.restore();
  }
  var drawn = 0, shadeOn = true, demSeen = false;
  // Mesh for tile (z,x,y): N x N cells; image region [ux, uy, us] in image px (parent fallback uses a sub-square).
  function drawTile(g, v, z, x, y, im, ux, uy, us, N, shade) {
    var P = [], i, j, ok = 0;
    for (j = 0; j <= N; j++) for (i = 0; i <= N; i++) {
      var ll = tileLL(x + i / N, y + j / N, z), p = v.project(ll[0], ll[1], null);
      P.push(p); if (p) ok++;
    }
    if (!ok) return 0;
    var cells = 0, sh = shade ? shadeFor(z, x, y, N) : null;
    for (j = 0; j < N; j++) for (i = 0; i < N; i++) {
      var a = P[j * (N + 1) + i], b = P[j * (N + 1) + i + 1], c = P[(j + 1) * (N + 1) + i + 1], d = P[(j + 1) * (N + 1) + i];
      if (!a || !b || !c || !d || a.d < 8 || b.d < 8 || c.d < 8 || d.d < 8) continue;   // too near the lens: skip, as core does
      var x0 = ux + us * i / N, x1 = ux + us * (i + 1) / N, y0 = uy + us * j / N, y1 = uy + us * (j + 1) / N;
      if (im) { affine(g, im, a, b, c, [x0, y0], [x1, y0], [x1, y1]); affine(g, im, a, c, d, [x0, y0], [x1, y1], [x0, y1]); }
      if (sh) { var al = sh[j * N + i]; if (al) {   // S16 relief: negative = shadow, positive = lit
        g.fillStyle = al < 0 ? 'rgba(0,0,0,' + (-al).toFixed(3) + ')' : 'rgba(255,255,255,' + al.toFixed(3) + ')';
        g.beginPath(); g.moveTo(a.x, a.y); g.lineTo(b.x, b.y); g.lineTo(c.x, c.y); g.lineTo(d.x, d.y); g.closePath(); g.fill(); } }
      cells++;
    }
    return cells;
  }

  // ---- S16: hillshade from PILOT.ground (sun from the north-west, 45 degrees up), cached per tile
  var shades = {}, shadeN = 0;
  function hillshade(dzdx, dzdy) {   // dz per metre east / north; returns -0.35..0.18 overlay alpha
    var slope = Math.atan(Math.hypot(dzdx, dzdy)); if (slope < 0.01) return 0;
    var aspect = Math.atan2(dzdx, dzdy) + Math.PI;   // downhill direction, radians from north clockwise
    var zen = Math.PI / 4, az = 315 * Math.PI / 180;
    var hs = Math.cos(zen) * Math.cos(slope) + Math.sin(zen) * Math.sin(slope) * Math.cos(az - aspect);
    var flat = Math.cos(zen), dlt = hs - flat;
    return dlt < 0 ? Math.max(-0.35, dlt * 0.9) : Math.min(0.18, dlt * 0.5);
  }
  function shadeFor(z, x, y, N) {
    var k = z + '/' + x + '/' + y + '/' + N, s = shades[k], now = Date.now();
    if (s && (s.real || now - s.t < 2000)) return s.a;
    var H = [], i, j, any = false;
    for (j = 0; j <= N; j++) for (i = 0; i <= N; i++) { var ll = tileLL(x + i / N, y + j / N, z), h = +PILOT.ground(ll[0], ll[1]) || 0; if (h) any = true; H.push(h); }
    var A = new Array(N * N), l0 = tileLL(x, y, z), l1 = tileLL(x + 1, y + 1, z);
    var cw = (l1[1] - l0[1]) / N * 111320 * Math.cos(l0[0] * Math.PI / 180), ch = (l0[0] - l1[0]) / N * 111320;
    for (j = 0; j < N; j++) for (i = 0; i < N; i++) {
      var h00 = H[j * (N + 1) + i], h10 = H[j * (N + 1) + i + 1], h01 = H[(j + 1) * (N + 1) + i], h11 = H[(j + 1) * (N + 1) + i + 1];
      var dzdx = ((h10 + h11) - (h00 + h01)) / 2 / cw, dzdy = ((h00 + h10) - (h01 + h11)) / 2 / ch;   // row j grows southwards
      A[j * N + i] = any ? hillshade(dzdx, dzdy) : 0;
    }
    if (any && !demSeen) { demSeen = true; changed(); }
    if (!s) { shadeN++; if (shadeN > 400) { shades = {}; shadeN = 1; } }
    shades[k] = { a: A, real: any, t: now };
    return A;
  }

  // ---- S09/S10: stylised ground grid when tiles are unavailable or the page is offline
  function drawGrid(g, v, light) {
    var c = v.cam, m = 200, R = 3000, k;
    var dLat = m / 111320, dLon = m / (111320 * Math.cos(c.lat * Math.PI / 180));
    var lat0 = Math.round(c.lat / dLat) * dLat, lon0 = Math.round(c.lon / dLon) * dLon, n = R / m;
    g.save(); g.lineWidth = 1; g.strokeStyle = light ? 'rgba(60,60,60,.25)' : 'rgba(0,255,255,.14)'; g.beginPath();
    for (k = -n; k <= n; k++) {
      v.line([lat0 + k * dLat, lon0 - n * dLon, 0], [lat0 + k * dLat, lon0 + n * dLon, 0]);
      v.line([lat0 - n * dLat, lon0 + k * dLon, 0], [lat0 + n * dLat, lon0 + k * dLon, 0]);
    }
    g.stroke(); g.restore();
  }

  // ---- ground renderer for one raster source (S04, S07, S08)
  function makeGround(name) {
    var s = SRC[name];
    return function (g, v) {
      g.save();
      g.fillStyle = s.bg; g.fillRect(0, 0, v.w, v.h);
      var S = st(s);
      if (PILOT.offline || S.dead) { drawGrid(g, v, false); g.restore(); drawn = 0; return; }
      var c = v.cam, phone = v.w < 600, z = zoomFor(c.agl, c.pitch, s.zmax), N = phone ? 4 : 6, R = phone ? 1 : 2;
      // look point: where the view axis meets the ground (bounded), so the sharp block sits where the eye is
      var down = Math.max(0.12, Math.sin(-c.pitch)), reach = Math.min(c.agl > 20000 ? c.agl * 1.5 : 4000, Math.max(0, c.agl) / down * 0.8);
      var hr = c.hdg * Math.PI / 180, lat = c.lat + Math.cos(hr) * reach / 111320, lon = c.lon + Math.sin(hr) * reach / (111320 * Math.cos(c.lat * Math.PI / 180));
      var cnt = 0;
      var t = tileXY(lat, lon, z), tx = Math.floor(t[0]), ty = Math.floor(t[1]);
      var list = [];
      for (var y = ty - R; y <= ty + R; y++) for (var x = tx - R; x <= tx + R; x++) list.push([x, y, Math.hypot(x + 0.5 - t[0], y + 0.5 - t[1])]);
      list.sort(function (p, q) { return p[2] - q[2]; });   // nearest first, so requests start where the eye is
      list.forEach(function (q) { getTile(name, z, q[0], q[1], true); });   // request the sharp block before the backdrop
      // backdrop: a coarse 3x3 block three levels up so the far field and the horizon are never empty
      var zb = Math.max(3, z - 3), tb = tileXY(lat, lon, zb), bx = Math.floor(tb[0]), by = Math.floor(tb[1]);
      for (var yy = by - 1; yy <= by + 1; yy++) for (var xx = bx - 1; xx <= bx + 1; xx++) {
        var tb2 = getTile(name, zb, xx, yy, true); if (tb2 && tb2.ok) drawTile(g, v, zb, xx, yy, tb2.im, 0, 0, 256, 2, false);
      }
      list.forEach(function (q) {
        var x = q[0], y = q[1], tl = getTile(name, z, x, y, false);
        if (tl && tl.ok) { drawTile(g, v, z, x, y, tl.im, 0, 0, 256, N, shadeOn); cnt++; return; }
        for (var up = 1; up <= 2; up++) {   // S08: a loaded parent's quarter while this tile loads
          var f = Math.pow(2, up), px = Math.floor(x / f), py = Math.floor(y / f), pt = getTile(name, z - up, px, py, false);
          if (pt && pt.ok) { var us = 256 / f; drawTile(g, v, z, x, y, pt.im, (x - px * f) * us, (y - py * f) * us, us, N, shadeOn); cnt++; return; }
        }
        if (shadeOn && demSeen) drawTile(g, v, z, x, y, null, 0, 0, 256, N, true);
      });
      drawn = cnt; lastZ = z;
      g.restore();
    };
  }
  var lastZ = 0;

  // ---- S05/S06: register the modes (credits are written by this module's own footer line, S14)
  Object.keys(SRC).forEach(function (name) {
    var s = SRC[name];
    s.mode = { title: s.title, credit: s.credit, ground: makeGround(name),
      enter: function () { changed(); }, exit: function () {} };
    PILOT.registerMode(name, s.mode);
  });

  // ---- S14: footer credit follows the mode; SAT keeps the core's own credits. The text lives on the registered
  // mode object (core lists the active mode's credit first in the footer); offline/failed states rewrite it.
  var cur = null;
  function creditText(m) {
    m = m || (PILOT.mode ? PILOT.mode() : cur);
    if (!SRC[m]) return null;
    var s = SRC[m], S = st(s), parts = [];
    if (PILOT.offline) parts.push('Offline: stylised grid (no map tiles fetched)');
    else if (S.dead) parts.push('Map tiles unavailable: stylised grid');
    else parts.push(s.credit);
    return parts.join(' · ');
  }
  var lastCredit, lastTerrain;
  function changed() {
    var t = creditText(), dirty = false;
    Object.keys(SRC).forEach(function (n) { var c = creditText(n); if (SRC[n].mode.credit !== c) { SRC[n].mode.credit = c; dirty = true; } });
    if (dirty || t !== lastCredit) { lastCredit = t; PILOT.credit('modes', null); }   // null: no extra line, just refresh the footer
    // terrain line kept separate and worded exactly as the core's, so the footer shows it once (core de-duplicates)
    var tt = demSeen && t ? TERRAIN.credit : null;
    if (tt !== lastTerrain) { lastTerrain = tt; PILOT.credit('modes-terrain', tt); }
    var m = PILOT.mode ? PILOT.mode() : cur, s = SRC[m];
    if (s && st(s).dead && !st(s).noted) { st(s).noted = true; PILOT.note(s.title + ' tiles could not load here, so the ground is a stylised grid. SAT may still work.', 7000); }
    syncUI(); panelBody(); emitStatus();
  }

  // ---- S11: MAP · SAT · LIGHT switch + S17 RELIEF toggle, in the top HUD row
  var ui = null;
  function buildUI() {
    var html = '<div class="p-modes-bar" role="group" aria-label="Ground view">' + ORDER.map(function (n) {
      var lab = n === 'sat' ? SAT_INFO.label : SRC[n].label, tit = n === 'sat' ? SAT_INFO.title : SRC[n].title;
      return '<button type="button" class="p-modes-btn" data-p-mode="' + n + '" aria-pressed="false" title="' + PILOT.esc(tit) + ' view">' + lab + '</button>';
    }).join('') + '<button type="button" class="p-modes-btn p-modes-relief" data-p-relief="1" aria-pressed="true" title="Terrain relief shading on the map">RELIEF</button>' +
      '</div>';   // no © button here (DUPLICATES.md #6): Credits is one panel in the command layer, plus the #credit line
    ui = PILOT.hud('top:modes', html);
    if (!ui) return;
    ui.addEventListener('click', function (e) {
      var b = e.target.closest ? e.target.closest('button') : null; if (!b) return;
      if (b.hasAttribute('data-p-mode')) choose(b.getAttribute('data-p-mode'));
      else if (b.hasAttribute('data-p-relief')) setRelief(!shadeOn);
    });
    syncUI();
  }
  function syncUI() {
    if (!ui) return;
    var m = PILOT.mode ? PILOT.mode() : cur;
    Array.prototype.forEach.call(ui.querySelectorAll('[data-p-mode]'), function (b) { b.setAttribute('aria-pressed', String(b.getAttribute('data-p-mode') === m)); });
    var r = ui.querySelector('[data-p-relief]');
    if (r) { r.setAttribute('aria-pressed', String(shadeOn)); r.hidden = !SRC[m]; }
  }
  function choose(name, quiet) {
    if (ORDER.indexOf(name) < 0) return;
    if ((PILOT.mode && PILOT.mode()) !== name) PILOT.setMode(name);
    cur = name;
    if (!quiet) PILOT.note((name === 'sat' ? SAT_INFO.title : SRC[name].title) + ' view', 1200);
    changed();
  }
  function setRelief(on) {
    shadeOn = !!on;
    if (PILOT.hash) PILOT.hash('relief', shadeOn ? null : '0');
    try { localStorage.setItem('pilot.relief', shadeOn ? '1' : '0'); } catch (e) {}
    changed();
  }

  // ---- S12: M cycles the views (core keymap)
  PILOT.key('m', 'cycle views', function () {
    var m = PILOT.mode ? PILOT.mode() : cur, i = ORDER.indexOf(m);
    choose(ORDER[(i + 1) % ORDER.length]);
  }, { owner: 'modes', el: '.p-modes-bar' });

  // ---- S15: credits panel, every source with its link and where in the estate it came from
  var panelEl = null;
  function panelBody(force) {
    if (!panelEl && !force) return;
    var m = PILOT.mode ? PILOT.mode() : cur;
    var rows = [];
    var info = m === 'sat' ? SAT_INFO : SRC[m];
    if (info) rows.push({ h: 'Ground: ' + info.title, t: info.credit, links: info.links, ref: info.ref });
    rows.push({ h: 'Terrain', t: TERRAIN.credit + (m === 'sat' || demSeen ? ' (in use)' : ' (not loaded)'), links: [TERRAIN.link], ref: 'core pilot.js DEM (Terrarium z12)' });
    var foot = D.getElementById('credit');
    var html = '<div class="p-modes-credits">' + rows.map(function (r) {
      return '<section><h3>' + PILOT.esc(r.h) + '</h3><p>' + PILOT.esc(r.t) + '</p><p class="p-modes-ref">Source in the estate: ' + PILOT.esc(r.ref) + '</p><ul>' +
        r.links.map(function (l) { return '<li><a href="' + PILOT.esc(l[1]) + '" target="_blank" rel="noopener noreferrer">' + PILOT.esc(l[0]) + '</a></li>'; }).join('') + '</ul></section>';
    }).join('') + (foot && foot.textContent ? '<section><h3>All credits on screen now</h3><p>' + PILOT.esc(foot.textContent) + '</p></section>' : '') + '</div>';
    panelEl = PILOT.panel('credits', html, { title: 'Credits', icon: '©' }) || panelEl;   // no open:false: a refresh must not close it
  }

  // ---- S19: short crossfade between views (none under reduced motion) + status line
  var fade = null;
  PILOT.addLayer({ id: 'modes-fade', title: 'View change fade', order: 1, visible: true,
    draw: function (g, v, now) {
      if (!fade) return;
      var a = 1 - (now - fade.t) / 250; if (a <= 0) { fade = null; return; }
      g.save(); g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = a; g.drawImage(fade.c, 0, 0); g.restore();
    } });
  var prevMode = null;
  PILOT.on('mode', function (d) {
    var name = d && d.name;
    if (prevMode && name !== prevMode && !PILOT.reduced) {
      var src = D.getElementById('pv');
      if (src && src.width) { try { var c = D.createElement('canvas'); c.width = src.width; c.height = src.height; c.getContext('2d').drawImage(src, 0, 0); fade = { c: c, t: performance.now() }; } catch (e) { fade = null; } }
    }
    prevMode = name; cur = name;
    if (ORDER.indexOf(name) >= 0) {   // remember the view whoever switched it (button, M key or another module)
      try { localStorage.setItem('pilot.mode', name); } catch (e) {}
      if (PILOT.hash) PILOT.hash('mode', name === DEFAULT ? null : name);
    }
    changed();
  });
  var lastStatus = '', statusT = 0;
  function statusText() {
    var m = PILOT.mode ? PILOT.mode() : cur, s = SRC[m]; if (!s) return '';
    var S = st(s);
    if (PILOT.offline) return s.label + ' offline';
    if (S.dead) return s.label + ' unavailable';
    // normal "MAP z14 · 3 loading" text is gone (DUPLICATES.md: the view control already shows the view); the line
    // speaks only when tiles are held, and keeps the STREET screening limit beside the view (review finding 3)
    return [held ? s.label + ' tiles paused' : '', ''].filter(Boolean).join(' · ');
  }
  PILOT.onFrame(function (dt, now) {
    if (now - statusT < 250) return; statusT = now;
    var t = statusText();
    if (t !== lastStatus) { lastStatus = t; PILOT.hud('status:modes', t ? PILOT.esc(t) : null); }
    // S18: hold new requests while a fast arc is in the air or the camera is very high
    var c = PILOT.camLL ? PILOT.camLL() : null;
    held = flying && (fastLevel >= 2 || (c && c.agl > 3000));
  });
  PILOT.on('fast', function (d) { fastLevel = (d && d.level) || 0; });
  PILOT.on('depart', function () { flying = true; });
  PILOT.on('arrive', function () { flying = false; held = false; });

  // ---- S20: status/debug for QA (W10) and other modules
  function status() {
    var o = { mode: PILOT.mode ? PILOT.mode() : cur, z: lastZ, drawn: drawn, cache: size, cap: CAP, relief: shadeOn, dem: demSeen, held: held,
              requested: stats.requested, loaded: stats.loaded, failed: stats.failed, evicted: stats.evicted, sources: {} };
    Object.keys(SRC).forEach(function (n) { var S = st(SRC[n]); o.sources[n] = { inflight: S.inflight, ok: S.ok, fails: S.fails, dead: S.dead }; });
    return o;
  }
  var emitT = 0;
  function emitStatus() { var n = Date.now(); if (n - emitT < 200) return; emitT = n; PILOT.emit('modes:status', status()); }
  PILOT.on('modes:query', function (fn) { if (typeof fn === 'function') fn(status(), TEST); });
  var TEST = { tileXY: tileXY, tileLL: tileLL, zoomFor: zoomFor, hillshade: hillshade, getTile: getTile, cache: function () { return size; },
               setFast: function (l, fl) { fastLevel = l; flying = !!fl; }, stats: stats, SRC: SRC, creditText: creditText };
  PILOT.module('modes', { version: '1', owner: 'W03', status: status, _test: TEST });

  // ---- S13: restore the chosen view (hash wins over the last choice; default SAT)
  function restore() {
    var h = PILOT.hash ? PILOT.hash('mode') : null, ls = null, rl = PILOT.hash ? PILOT.hash('relief') : null;
    try { ls = localStorage.getItem('pilot.mode'); if (rl == null && localStorage.getItem('pilot.relief') === '0') rl = '0'; } catch (e) {}
    if (rl === '0') shadeOn = false;
    var want = ORDER.indexOf(h) >= 0 ? h : ORDER.indexOf(ls) >= 0 && ls !== 'light' ? ls : DEFAULT;   // never opens on the light comparison (owner addendum 7)
    buildUI();
    choose(want, true);
    panelBody(true);   // the Credits panel exists from the start, so the command layer can list it (no tab: panelTabs decides)
  }
  if (PILOT.on) PILOT.on('panel', function (d) { if (d && d.open && d.name === 'credits') panelBody(true); });   // fresh on every open
  if (PILOT.ready) PILOT.ready(restore); else restore();
})();
