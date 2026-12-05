/* pilot-lightning.js - W08 (FLASHOVER-31). Lightning near the grid, honestly scoped.
   Real data only: EUMETSAT MTG Lightning Imager L2-LFL optical flashes, as collected by
   Ventusltd/lightning and consumed by GridAtlas. Optical flashes are NOT confirmed ground
   strikes; unsearched time is unknown, never zero; proximity to a line is not electrical
   exposure. The estate holds no lightning fault-path, fault-record or ground-strike data.
   Lines for the distance ruler: GridAtlas atlas-v9 (Data (c) OpenStreetMap contributors). */
(function () {
  'use strict';
  if (!window.PILOT) return;
  var P = window.PILOT;
  P.module('lightning', { version: '1', owner: 'W08' });

  /* ---------- S02 sources ---------- */
  var RAW = 'https://raw.githubusercontent.com/Ventusltd/lightning/main/data/';
  var GA_REL = 'atlas/releases/202608300453-atlas-v9/data/';
  var BOX = { w: -11.0, s: 49.5, e: 3.0, n: 61.5 }, CELL = 0.1, COLS = 140, ROWS = 120;
  var OBS = 'Optical flashes seen from orbit by the MTG Lightning Imager; not confirmed ground strikes.';
  var CREDIT = 'Lightning: EUMETSAT MTG Lightning Imager L2-LFL (EO:EUM:DAT:0691), via Ventusltd/lightning - optical flashes, not confirmed ground strikes';
  var OSM_CREDIT = 'Lines for lightning distance: Data © OpenStreetMap contributors (via GridAtlas atlas-v9)';
  var NOFAULT = 'No lightning fault-path, fault-record or ground-strike data exists in the estate; this shows optical flashes only.';
  var RULES = [
    'An optical flash is not a ground strike: the satellite sees flashes of every kind, including inside clouds.',
    'Unknown is not zero: time that was never searched has no count.',
    'Proximity is not electrical exposure: a flash near a line says nothing about a current path, an attachment point or induced voltages.',
    'Exploratory data, not a lightning risk assessment (not an IEC 62305-2 ground flash density).'
  ];

  function q(name) {
    try { return new URLSearchParams(location.search).get(name); } catch (e) { return null; }
  }
  function safeBase(v) {
    if (!v) return null;
    try {
      var u = new URL(v, location.href);
      var local = u.hostname === 'localhost' || u.hostname === '127.0.0.1';
      if (!(local || u.origin === location.origin)) return null;
      return u.href.replace(/\/?$/, '/');
    } catch (e) { return null; }
  }
  var LGB = safeBase(q('lgbase')) || RAW;
  var GAB = (safeBase(q('lgga')) || ((P.data && P.data.GA) || 'https://ventusltd.github.io/gridatlas/') + GA_REL);
  var src = {
    feed: function () { return LGB + 'uk_lightning.geojson'; },
    index: function () { return LGB + 'history/index.json'; },
    grid: function (ym) { return LGB + 'history/grid/' + ym + '.json'; },
    day: function (path) { return LGB + 'history/' + path; },
    line: function (kv) { return GAB + 'grid_' + kv + 'kv.geojson'; },
    base: LGB, ga: GAB
  };

  /* ---------- helpers ---------- */
  var esc = P.esc || function (s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  };
  function pad(n) { return (n < 10 ? '0' : '') + n; }
  function T(ms) {
    var d = new Date(ms);
    return d.getUTCFullYear() + '-' + pad(d.getUTCMonth() + 1) + '-' + pad(d.getUTCDate()) + ' ' + pad(d.getUTCHours()) + ':' + pad(d.getUTCMinutes()) + ' UTC';
  }
  function HM(ms) { var d = new Date(ms); return pad(d.getUTCHours()) + ':' + pad(d.getUTCMinutes()); }
  function km(m) { return m < 1000 ? Math.round(m) + ' m' : (m / 1000).toFixed(m < 10000 ? 1 : 0) + ' km'; }
  function mb(b) { return b == null ? 'size unknown' : b < 1048576 ? Math.round(b / 1024) + ' KB' : (b / 1048576).toFixed(1) + ' MB'; }
  function fmt(n) { return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ','); }
  function inBox(lat, lon) { return lat >= BOX.s && lat <= BOX.n && lon >= BOX.w && lon <= BOX.e; }
  function fetchJSON(url) {
    if (P.data && P.data.fetchJSON) return P.data.fetchJSON(url);
    return fetch(url).then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status + ' ' + url); return r.json(); });
  }
  var MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  function monthName(ym) { return MONTHS[+ym.slice(5, 7) - 1] + ' ' + ym.slice(0, 4); }

  /* ---------- S03 flashes ---------- */
  function packFlashes(fc) {
    var out = { lat: [], lon: [], t: [], id: [], n: 0, dropped: 0, meta: (fc && fc.metadata) || {} };
    if (!fc || fc.type !== 'FeatureCollection' || !Array.isArray(fc.features)) throw new Error('not a FeatureCollection');
    fc.features.forEach(function (f) {
      var p = f && f.properties, g = f && f.geometry;
      if (!p || p.observation_kind !== 'optical_lightning_flash' || !g || g.type !== 'Point') { out.dropped++; return; }
      var lon = +g.coordinates[0], lat = +g.coordinates[1], t = Date.parse(p.time_utc);
      if (!isFinite(lat) || !isFinite(lon) || !isFinite(t) || !inBox(lat, lon)) { out.dropped++; return; }
      out.lat.push(lat); out.lon.push(lon); out.t.push(t); out.id.push(String(f.id || ''));
    });
    out.n = out.lat.length;
    var tmax = -Infinity, tmin = Infinity;
    out.t.forEach(function (t) { if (t > tmax) tmax = t; if (t < tmin) tmin = t; });
    out.tmax = tmax; out.tmin = tmin;
    return out;
  }

  /* ---------- S04 freshness ---------- */
  var STALE_MS = 3 * 3600e3;
  function freshness(meta, n, now) {
    now = now == null ? Date.now() : now;
    var pub = Date.parse(meta && meta.published_at_utc), last = Date.parse(meta && (meta.last_detection_utc || meta.latest_detection_utc));
    var r = { stale: true, ageMs: null, days: null, text: '' };
    if (isFinite(pub)) {
      r.ageMs = now - pub; r.days = Math.floor(r.ageMs / 86400e3); r.stale = r.ageMs > STALE_MS;
      var age = r.days >= 1 ? r.days + ' day' + (r.days === 1 ? '' : 's') : Math.round(r.ageMs / 3600e3) + ' h';
      r.text = (r.stale ? 'STALE: feed last published ' : 'Feed published ') + T(pub) + ' (' + age + ' ago)';
    } else r.text = 'STALE: feed publication time unknown';
    if (n > 0) r.text += isFinite(last) ? ' · newest flash ' + T(last) : '';
    else r.text += ' · no flashes recorded in the searched window (unsearched time is unknown)';
    return r;
  }

  /* ---------- S09 month density ---------- */
  function rowSha(s) { return Array.isArray(s) ? s.join(',') : (s || ''); }
  // index row digests exactly as lightning grid.py row_digests(): parts' sha256 list for split days
  function idxSha(r) { return r.path ? (r.sha256 || '') : (r.parts || []).map(function (p) { return p.sha256 || ''; }).join(','); }
  function decodeMonth(gj, index) {
    if (!gj || gj.schema !== 'uk-lightning-history-grid.v1') throw new Error('unexpected grid schema');
    var byDate = {};
    if (index && index.days) index.days.forEach(function (r) { byDate[r.date] = r; });
    var unknown = [], searched = [], okDom = {};
    (gj.days || []).forEach(function (d) {
      var dom = +d.date.slice(8, 10), ir = byDate[d.date], ok = d.count != null;
      if (ok && index && index.days) {
        ok = !!ir && ir.count === d.count && ir.coverage === d.coverage && idxSha(ir) === rowSha(d.sha256);
      }
      if (ok) { okDom[dom] = d; searched.push(d.date); } else unknown.push(d.date);
    });
    var cells = new Map(), perDay = new Map(), total = 0;
    (gj.cells || []).forEach(function (row) {
      var c = row[0], s = 0, best = 0, bestDom = 0;
      for (var i = 1; i + 1 < row.length; i += 2) {
        if (!okDom[row[i]]) continue;
        s += row[i + 1];
        if (row[i + 1] > best) { best = row[i + 1]; bestDom = row[i]; }
      }
      if (s > 0) { cells.set(c, s); perDay.set(c, bestDom); total += s; }
    });
    var max = 0; cells.forEach(function (v) { if (v > max) max = v; });
    return { month: gj.month, cells: cells, bestDom: perDay, total: total, fileTotal: gj.total, max: max, unknown: unknown, searched: searched, days: gj.days || [], byDate: byDate };
  }
  function cellOf(lat, lon) {
    var col = Math.min(COLS - 1, Math.max(0, Math.floor((lon - BOX.w) / CELL)));
    var row = Math.min(ROWS - 1, Math.max(0, Math.floor((lat - BOX.s) / CELL)));
    return row * COLS + col;
  }
  function cellBox(c) {
    var row = Math.floor(c / COLS), col = c % COLS;
    var s = BOX.s + row * CELL, w = BOX.w + col * CELL;
    return { s: s, w: w, n: s + CELL, e: w + CELL, lat: s + CELL / 2, lon: w + CELL / 2 };
  }
  function topCells(m, k) {
    var a = [];
    m.cells.forEach(function (v, c) { a.push([c, v]); });
    a.sort(function (x, y) { return y[1] - x[1] || x[0] - y[0]; });
    return a.slice(0, k || 15);
  }
  function monthsFrom(index, now) {
    var start = (index && index.cutoff_date_utc) || '2025-11-01';
    var endD = new Date(now == null ? Date.now() : now);
    if (index && index.days && index.days.length) endD = new Date(Date.parse(index.days[index.days.length - 1].date));
    var y = +start.slice(0, 4), m = +start.slice(5, 7), out = [];
    var ey = endD.getUTCFullYear(), em = endD.getUTCMonth() + 1;
    while (y < ey || (y === ey && m <= em)) { out.push(y + '-' + pad(m)); m++; if (m > 12) { m = 1; y++; } }
    return out;
  }

  /* ---------- S13 nearest mapped line ---------- */
  var R = 6371008.8, RAD = Math.PI / 180;
  function LN() { return { segs: [], buckets: new Map(), names: [], n: 0 }; }
  function bkey(la, lo) { return Math.floor(la / CELL) * 4000 + Math.floor(lo / CELL); }
  function indexLines(fc, kv, L) {
    L = L || LN();
    (fc.features || []).forEach(function (f) {
      var g = f.geometry; if (!g) return;
      var parts = g.type === 'LineString' ? [g.coordinates] : g.type === 'MultiLineString' ? g.coordinates : [];
      var name = (f.properties && f.properties.name) || 'Unnamed line (OSM)';
      var ni = L.names.push({ name: name, kv: kv, op: (f.properties && f.properties.operator) || '' }) - 1;
      parts.forEach(function (cs) {
        for (var i = 0; i + 1 < cs.length; i++) {
          var a = cs[i], b = cs[i + 1], si = L.segs.length;
          L.segs.push([a[1], a[0], b[1], b[0], ni]);
          var r0 = Math.floor(Math.min(a[1], b[1]) / CELL), r1 = Math.floor(Math.max(a[1], b[1]) / CELL);
          var c0 = Math.floor(Math.min(a[0], b[0]) / CELL), c1 = Math.floor(Math.max(a[0], b[0]) / CELL);
          for (var r = r0; r <= r1; r++) for (var c = c0; c <= c1; c++) {
            var k = r * 4000 + c, arr = L.buckets.get(k);
            if (!arr) L.buckets.set(k, arr = []);
            arr.push(si);
          }
        }
      });
    });
    L.n = L.segs.length;
    return L;
  }
  function segDist(lat, lon, s) {
    var k = Math.cos(lat * RAD) * R * RAD, m = R * RAD;
    var ax = (s[1] - lon) * k, ay = (s[0] - lat) * m, bx = (s[3] - lon) * k, by = (s[2] - lat) * m;
    var dx = bx - ax, dy = by - ay, L2 = dx * dx + dy * dy;
    var t = L2 > 0 ? Math.max(0, Math.min(1, -(ax * dx + ay * dy) / L2)) : 0;
    var fx = ax + t * dx, fy = ay + t * dy;
    return { d: Math.sqrt(fx * fx + fy * fy), lat: lat + fy / m, lon: lon + fx / k };
  }
  function nearestLine(L, lat, lon, maxR) {
    if (!L || !L.n) return null;
    maxR = maxR == null ? 2 : maxR;
    var best = null, seen = {};
    for (var ring = 0; ring <= maxR; ring++) {
      var r0 = Math.floor(lat / CELL), c0 = Math.floor(lon / CELL);
      for (var r = r0 - ring; r <= r0 + ring; r++) for (var c = c0 - ring; c <= c0 + ring; c++) {
        if (ring && r > r0 - ring && r < r0 + ring && c > c0 - ring && c < c0 + ring) continue;
        var arr = L.buckets.get(r * 4000 + c); if (!arr) continue;
        for (var i = 0; i < arr.length; i++) {
          var si = arr[i]; if (seen[si]) continue; seen[si] = 1;
          var h = segDist(lat, lon, L.segs[si]);
          if (!best || h.d < best.d) best = { d: h.d, lat: h.lat, lon: h.lon, si: si };
        }
      }
      // a hit closer than one full ring width cannot be beaten further out
      if (best && best.d < ring * CELL * 0.47 * 111000) break;
    }
    if (!best) return null;
    var nm = L.names[L.segs[best.si][4]];
    return { name: nm.name, kv: nm.kv, op: nm.op, d: best.d, lat: best.lat, lon: best.lon };
  }
  function nearestLineBrute(L, lat, lon) {
    var best = null;
    for (var i = 0; i < L.n; i++) { var h = segDist(lat, lon, L.segs[i]); if (!best || h.d < best.d) best = { d: h.d, si: i }; }
    return best ? { d: best.d, name: L.names[L.segs[best.si][4]].name } : null;
  }

  /* ---------- state ---------- */
  var S = {
    on: false, src: 'feed', prox: false, F: null, Fsrc: null, fresh: null, M: null, index: null,
    lines: null, linesState: 'idle', err: null, busy: false, near: new Map(), sel: null, tok: 0
  };
  var stats = { fetches: [] };

  /* ---------- layers (S01, S05, S10, S14) ---------- */
  var layer = {
    id: 'lightning', title: 'Lightning near the grid (optical flashes)', order: 60, visible: false,
    credit: CREDIT, _drawn: [], _labels: [],
    draw: function (g, v, now) { drawFlashes(g, v, now); },
    pick: function (sx, sy, v) { return pickFlash(sx, sy); }
  };
  var cellsLayer = {
    id: 'lightning-cells', title: 'Lightning flash density (optical, monthly)', order: 20, visible: false,
    _drawn: [],
    draw: function (g, v) { drawCells(g, v); },
    pick: function (sx, sy) { return pickCell(sx, sy); }
  };
  P.addLayer(cellsLayer);
  P.addLayer(layer);
  function setVis() {
    if (P.setLayerVisible) {
      P.setLayerVisible('lightning', S.on);
      P.setLayerVisible('lightning-cells', S.on && !!S.M && S.src !== 'feed');
    } else { layer.visible = S.on; cellsLayer.visible = S.on && !!S.M && S.src !== 'feed'; }
    if (P.credit) P.credit('lightning-osm', S.on && S.prox ? OSM_CREDIT : null);
  }

  function inB(b, lat, lon) { return !b || (lat >= b.s && lat <= b.n && lon >= b.w && lon <= b.e); }
  function zig(g, x, y, s) {
    g.moveTo(x + 0.15 * s, y - s); g.lineTo(x - 0.35 * s, y - 0.05 * s); g.lineTo(x + 0.1 * s, y - 0.05 * s);
    g.lineTo(x - 0.2 * s, y + s);
  }
  function drawFlashes(g, v) {
    var F = S.F; layer._drawn = []; layer._labels = [];
    if (!F || !F.n) return;
    var b = v.bbox, cap = 2000, span = Math.max(1, F.tmax - F.tmin), dots = v.lod >= 2;
    g.save();
    g.lineJoin = 'round'; g.lineCap = 'round';
    for (var i = 0; i < F.n && layer._drawn.length < cap; i++) {
      if (!inB(b, F.lat[i], F.lon[i])) continue;
      var p = v.project(F.lat[i], F.lon[i], null); if (!p) continue;
      if (p.x < -20 || p.y < -20 || p.x > v.w + 20 || p.y > v.h + 20) continue;
      var age = (F.tmax - F.t[i]) / span, a = 1 - 0.6 * age;
      layer._drawn.push({ i: i, x: p.x, y: p.y, d: p.d });
      if (dots) {
        g.fillStyle = 'rgba(255,225,77,' + a.toFixed(2) + ')';
        g.beginPath(); g.arc(p.x, p.y, 3, 0, 6.2832); g.fill();
        continue;
      }
      var s = Math.max(6, Math.min(16, 6000 / Math.max(1, p.d)));
      g.beginPath(); zig(g, p.x, p.y, s);
      g.strokeStyle = 'rgba(20,16,0,0.85)'; g.lineWidth = 4.5; g.stroke();
      g.strokeStyle = 'rgba(255,225,77,' + a.toFixed(2) + ')'; g.lineWidth = 2.2; g.stroke();
    }
    if (S.prox && S.lines && !dots) drawRulers(g, v);
    g.restore();
  }
  function nearFor(i) {
    var F = S.F, k = S.Fsrc + ':' + i;
    if (!S.near.has(k)) S.near.set(k, nearestLine(S.lines, F.lat[i], F.lon[i]));
    return S.near.get(k);
  }
  function drawRulers(g, v) {
    var F = S.F, list = layer._drawn.slice().sort(function (a, b) { return a.d - b.d; }).slice(0, 120);
    g.setLineDash([6, 5]); g.lineWidth = 1.6; g.font = '600 11px system-ui, sans-serif';
    var first = true;
    list.forEach(function (o) {
      var h = nearFor(o.i); if (!h || h.d > 5000) return;
      var p = v.project(h.lat, h.lon, null); if (!p) return;
      g.strokeStyle = 'rgba(0,0,0,0.6)'; g.lineWidth = 3.2;
      g.beginPath(); g.moveTo(o.x, o.y); g.lineTo(p.x, p.y); g.stroke();
      g.strokeStyle = '#7fe7ff'; g.lineWidth = 1.6; g.stroke();
      var txt = km(h.d) + (first ? ' · distance only, not a fault path' : '');
      first = false;
      var tw = g.measureText(txt).width, mx = Math.max(4, Math.min(v.w - tw - 6, (o.x + p.x) / 2)), my = Math.max(14, Math.min(v.h - 4, (o.y + p.y) / 2));
      g.fillStyle = 'rgba(0,0,0,0.65)'; g.fillRect(mx - 2, my - 12, tw + 4, 15);
      g.fillStyle = '#e8fbff'; g.fillText(txt, mx, my);
      layer._labels.push(txt);
    });
    g.setLineDash([]);
  }
  function ramp(v, max) {
    var t = Math.log(1 + v) / Math.log(1 + Math.max(1, max));
    var r = Math.round(90 + 165 * t), gg = Math.round(60 + 140 * t * t), b = Math.round(200 - 170 * t);
    return 'rgba(' + r + ',' + gg + ',' + b + ',' + (0.18 + 0.42 * t).toFixed(2) + ')';
  }
  function drawCells(g, v) {
    var M = S.M; cellsLayer._drawn = [];
    if (!M) return;
    var b = v.bbox, cap = 3000;
    g.save();
    M.cells.forEach(function (val, c) {
      if (cellsLayer._drawn.length >= cap) return;
      var cb = cellBox(c);
      if (b && (cb.n < b.s || cb.s > b.n || cb.e < b.w || cb.w > b.e)) return;
      var p1 = v.project(cb.s, cb.w, null), p2 = v.project(cb.s, cb.e, null), p3 = v.project(cb.n, cb.e, null), p4 = v.project(cb.n, cb.w, null);
      if (!p1 || !p2 || !p3 || !p4) return;
      g.fillStyle = ramp(val, M.max);
      g.beginPath(); g.moveTo(p1.x, p1.y); g.lineTo(p2.x, p2.y); g.lineTo(p3.x, p3.y); g.lineTo(p4.x, p4.y); g.closePath(); g.fill();
      cellsLayer._drawn.push({ c: c, q: [p1.x, p1.y, p2.x, p2.y, p3.x, p3.y, p4.x, p4.y] });
    });
    g.restore();
  }
  function inQuad(x, y, q) {
    var inside = false;
    for (var i = 0, j = 6; i < 8; j = i, i += 2) {
      var xi = q[i], yi = q[i + 1], xj = q[j], yj = q[j + 1];
      if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) inside = !inside;
    }
    return inside;
  }

  /* ---------- S06, S15, S16 flash card ---------- */
  function flashCard(i) {
    var F = S.F, lat = F.lat[i], lon = F.lon[i], tok = ++S.tok;
    var idTail = F.id[i].split(':').pop();
    var h = '<p class="p-lightning-obs">' + esc(OBS) + '</p>' +
      '<p><b>' + esc(T(F.t[i])) + '</b><br>' + lat.toFixed(5) + ', ' + lon.toFixed(5) +
      '<br><span class="p-lightning-dim">EUMETSAT product flash #' + esc(idTail) + (S.Fsrc && S.Fsrc !== 'feed' ? ' · archive day ' + esc(S.Fsrc) : ' · live feed') + '</span></p>';
    if (S.lines) {
      var n = nearFor(i);
      if (n) h += '<p class="p-lightning-near">Nearest mapped line: ' + esc(n.name) + ' ' + esc(n.kv) + ' kV, ' + esc(km(n.d)) +
        ' (OSM via GridAtlas). Proximity is not electrical exposure.</p>' +
        '<button type="button" class="p-lightning-btn" data-p-lightning-fly="' + n.lat.toFixed(6) + ',' + n.lon.toFixed(6) + '" data-p-lightning-label="Nearest mapped line point">Fly to line point</button>';
      else h += '<p class="p-lightning-dim">No mapped 400/275 kV line within about 10 km.</p>';
    } else h += '<p class="p-lightning-dim">Switch on "Distance to lines" in the Lightning panel to see the nearest mapped line.</p>';
    h += '<p id="p-lightning-sub-' + tok + '" class="p-lightning-dim"></p>';
    h += '<p class="p-lightning-src">Source: ' + esc(CREDIT) + '</p>';
    askGrid(lat, lon, tok);
    P.emit && P.emit('lightning:select', { kind: 'flash', lat: lat, lon: lon, t: F.t[i] });
    return { title: 'Optical lightning flash ' + HM(F.t[i]) + ' UTC', cap: 'OPTICAL LIGHTNING FLASH', html: h, lat: lat, lon: lon, id: 'lightning:' + F.id[i] };
  }
  function askGrid(lat, lon, tok) {
    if (!P.emit) return;
    var done = false, timer = setTimeout(function () { done = true; }, 500);
    try {
      P.emit('grid:query', {
        lat: lat, lon: lon, n: 1, minKv: 33, reply: function (rows) {
          if (done || !rows || !rows.length) return;
          done = true; clearTimeout(timer);
          var r = rows[0], el = document.getElementById('p-lightning-sub-' + tok);
          if (el) el.textContent = 'Nearest mapped substation: ' + (r.name || 'unnamed') + (r.kv ? ' ' + r.kv + ' kV' : '') + ', ' + km(r.d != null ? r.d : (P.dist ? P.dist(lat, lon, r.lat, r.lon) : 0)) + ' (OSM via GridAtlas).';
        }
      });
    } catch (e) { /* W05 absent or failed: card unchanged */ }
  }
  function pickFlash(sx, sy) {
    var best = null, bd = 22 * 22;
    layer._drawn.forEach(function (o) {
      var dx = o.x - sx, dy = o.y - sy, d = dx * dx + dy * dy;
      if (d <= bd) { bd = d; best = o; }
    });
    return best ? flashCard(best.i) : null;
  }

  /* ---------- S11, S17 cell card ---------- */
  function cellCard(c) {
    var M = S.M, cb = cellBox(c), v = M.cells.get(c) || 0, dom = M.bestDom.get(c);
    var date = dom ? M.month + '-' + pad(dom) : null, row = date && S.index ? M.byDate[date] : null;
    var h = '<p class="p-lightning-obs">Counts of optical flashes, not ground strikes.</p>' +
      '<p><b>' + fmt(v) + '</b> optical flashes in ' + esc(monthName(M.month)) + '<br>' +
      M.searched.length + ' searched day(s) counted · ' + M.unknown.length + ' day(s) unknown (never searched or stale), not zero</p>' +
      '<p class="p-lightning-dim">Cell ' + c + ': ' + cb.s.toFixed(1) + '–' + cb.n.toFixed(1) + '°N, ' + cb.w.toFixed(1) + '–' + cb.e.toFixed(1) +
      '°E (0.1°, about 7 x 11 km)</p>';
    if (date) {
      if (row && row.path && !row.parts) {
        h += '<button type="button" class="p-lightning-btn" data-p-lightning-day="' + esc(date) + '">Load flashes for ' + esc(date) + ' (' + esc(mb(row.bytes)) + (row.bytes > 1048576 ? ', large download' : '') + ')</button>';
      } else if (row && row.parts) h += '<p class="p-lightning-dim">Busiest day here ' + esc(date) + ' is split into hourly parts; not loadable in Pilot.</p>';
      else h += '<p class="p-lightning-dim">Busiest day here: ' + esc(date) + '.</p>';
    }
    h += '<p class="p-lightning-src">Source: ' + esc(CREDIT) + '</p>';
    P.emit && P.emit('lightning:select', { kind: 'cell', lat: cb.lat, lon: cb.lon, t: null });
    return { title: fmt(v) + ' optical flashes · ' + monthName(M.month), cap: 'LIGHTNING FLASH DENSITY (OPTICAL)', html: h, lat: cb.lat, lon: cb.lon, id: 'lightning-cell:' + M.month + ':' + c };
  }
  function pickCell(sx, sy) {
    if (!S.M) return null;
    for (var i = cellsLayer._drawn.length - 1; i >= 0; i--) if (inQuad(sx, sy, cellsLayer._drawn[i].q)) return cellCard(cellsLayer._drawn[i].c);
    return null;
  }

  /* ---------- loading ---------- */
  function note(t) { if (P.note) P.note(t, 4000); }
  function track(url) { stats.fetches.push(url); return fetchJSON(url); }
  function guard() {
    if (P.offline) { S.err = 'Lightning data not loaded: offline mode (?offline=1).'; render(); return false; }
    return true;
  }
  function loadFeed() {
    if (!guard()) return Promise.resolve();
    S.busy = true; S.err = null; render();
    var t0 = Date.now();
    return track(src.feed()).then(function (fc) {
      S.F = packFlashes(fc); S.Fsrc = 'feed'; S.fresh = freshness(S.F.meta, S.F.n);
      if (q('lgtest')) console.log('[lightning] feed', S.F.n, 'flashes,', S.F.dropped, 'dropped,', Date.now() - t0, 'ms');
    }).catch(function () { S.err = 'Lightning data not loaded (offline?).'; })
      .then(function () { S.busy = false; render(); });
  }
  function loadIndex() {
    if (S.index) return Promise.resolve(S.index);
    return track(src.index()).then(function (ix) {
      if (!ix || ix.schema !== 'uk-lightning-history-index.v2') throw new Error('index schema');
      S.index = ix; return ix;
    });
  }
  function loadMonth(ym) {
    if (!guard()) return Promise.resolve();
    S.busy = true; S.err = null; render();
    var t0 = Date.now();
    return loadIndex().catch(function () { return null; }).then(function (ix) {
      return track(src.grid(ym)).then(function (gj) {
        S.M = decodeMonth(gj, ix);
        if (q('lgtest')) console.log('[lightning] month', ym, S.M.total, 'flashes in', S.M.cells.size, 'cells,', Date.now() - t0, 'ms');
      });
    }).catch(function () { S.err = 'Lightning data not loaded (offline?).'; })
      .then(function () { S.busy = false; setVis(); render(); });
  }
  function loadDay(date) {
    if (!guard()) return Promise.resolve();
    var row = S.index && S.index.days.filter(function (r) { return r.date === date; })[0];
    if (!row || !row.path || row.parts) { note('No single archive file for ' + date + '.'); return Promise.resolve(); }
    S.busy = true; S.err = null; render();
    return track(src.day(row.path)).then(function (fc) {
      S.F = packFlashes(fc); S.Fsrc = date; S.fresh = { stale: false, text: 'Archive day ' + date + ': ' + fmt(S.F.n) + ' optical flashes (UTC day, ' + row.coverage + ' coverage)' };
      S.src = date; P.hash && P.hash('lg', date);
    }).catch(function () { S.err = 'Lightning data not loaded (offline?).'; })
      .then(function () { S.busy = false; setVis(); render(); });
  }
  function loadLines() {
    if (S.lines || S.linesState === 'loading') return Promise.resolve(S.lines);
    if (!guard()) return Promise.resolve(null);
    S.linesState = 'loading'; render();
    var L = LN();
    return Promise.all(['400', '275'].map(function (kv) {
      return track(src.line(kv)).then(function (fc) { indexLines(fc, kv, L); });
    })).then(function () { S.lines = L; S.near.clear(); S.linesState = 'ready'; })
      .catch(function () { S.linesState = 'failed'; S.err = 'Mapped lines not loaded (offline?).'; })
      .then(function () { render(); return S.lines; });
  }

  /* ---------- actions ---------- */
  function setOn(on) {
    S.on = on; setVis();
    if (on && !S.F && !S.busy) loadFeed();
    if (on && S.src !== 'feed' && !S.M) loadMonth(S.src.slice(0, 7));
    if (P.hash) P.hash('lg', on ? S.src : null);
    render();
  }
  function choose(srcName) {
    S.src = srcName; if (P.hash) P.hash('lg', S.on ? srcName : null);
    if (srcName === 'feed') {
      if (S.Fsrc !== 'feed') { S.F = null; loadFeed(); }
      setVis(); render(); return;
    }
    if (!S.on) S.on = true;
    if (!S.F) loadFeed();
    if (!S.M || S.M.month !== srcName) loadMonth(srcName); else { setVis(); render(); }
  }
  function fly(lat, lon, opts) {
    if (!P.flyTo) return;
    var p = P.flyTo(lat, lon, opts);
    if (p && p.catch) p.catch(function () {});
  }
  function flyFlash(i) {
    var F = S.F;
    fly(F.lat[i], F.lon[i], { alt: 600, dist: 0, pitch: -1.2, label: 'Optical flash ' + HM(F.t[i]) + ' UTC', source: 'lightning', id: F.id[i] });
  }
  function flyCell(c) {
    var cb = cellBox(c);
    fly(cb.lat, cb.lon, { alt: 3000, dist: 0, pitch: -1.45, label: 'Flash-dense cell (optical)', source: 'lightning' });
  }

  /* ---------- S07 panel ---------- */
  var body = null;
  function render() {
    if (!body) return;
    var h = '';
    h += '<button type="button" class="p-lightning-toggle" data-p-lightning="toggle" aria-pressed="' + S.on + '">' + (S.on ? 'Lightning ON' : 'Lightning OFF') + '</button>';
    h += '<p class="p-lightning-nofault">' + esc(NOFAULT) + '</p>';
    if (S.err) h += '<p class="p-lightning-err" role="status">' + esc(S.err) + ' <button type="button" class="p-lightning-btn" data-p-lightning="retry">Retry</button></p>';
    if (S.busy) h += '<p class="p-lightning-dim" role="status">Loading…</p>';
    if (S.on && S.fresh) h += '<p class="p-lightning-fresh' + (S.fresh.stale ? ' p-lightning-stale' : '') + '">' + esc(S.fresh.text) + '</p>';
    var months = monthsFrom(S.index);
    h += '<div class="p-lightning-chips" role="group" aria-label="Data period">' +
      '<button type="button" class="p-lightning-chip" data-p-lightning-src="feed" aria-pressed="' + (S.src === 'feed') + '">Live feed</button>' +
      months.map(function (m) {
        return '<button type="button" class="p-lightning-chip" data-p-lightning-src="' + m + '" aria-pressed="' + (S.src.slice(0, 7) === m) + '">' + MONTHS[+m.slice(5) - 1].slice(0, 3) + ' ' + m.slice(2, 4) + '</button>';
      }).join('') + '</div>';
    h += '<button type="button" class="p-lightning-toggle p-lightning-prox" data-p-lightning="prox" aria-pressed="' + S.prox + '">Distance to lines: ' + (S.prox ? 'ON' : 'OFF') +
      (S.linesState === 'loading' ? ' (loading 400/275 kV)' : '') + '</button>';
    if (S.prox) h += '<p class="p-lightning-dim">Dashed rulers join each flash in view to the nearest mapped 400/275 kV line (within 5 km). Distance only, not a fault path.</p>';
    if (S.M && S.src !== 'feed') {
      var M = S.M;
      h += '<h3 class="p-lightning-h">' + esc(monthName(M.month)) + ': ' + fmt(M.total) + ' optical flashes</h3>' +
        '<p class="p-lightning-dim">' + M.searched.length + ' day(s) searched and counted, ' + M.unknown.length + ' unknown (not zero). Darker blue to bright yellow = more flashes per 0.1° cell (log scale).</p>' +
        '<div class="p-lightning-legend" aria-hidden="true"></div>';
      h += '<h3 class="p-lightning-h">Densest cells</h3><ol class="p-lightning-list">' + topCells(M, 15).map(function (x) {
        var cb = cellBox(x[0]);
        return '<li><button type="button" class="p-lightning-row" data-p-lightning-cell="' + x[0] + '">' + fmt(x[1]) + ' flashes · ' + cb.lat.toFixed(2) + ', ' + cb.lon.toFixed(2) + '</button></li>';
      }).join('') + '</ol>';
    }
    if (S.F && S.F.n) {
      var idx = []; for (var i = 0; i < S.F.n; i++) idx.push(i);
      idx.sort(function (a, b) { return S.F.t[b] - S.F.t[a]; });
      h += '<h3 class="p-lightning-h">Flashes (' + (S.Fsrc === 'feed' ? 'live feed' : esc(S.Fsrc)) + ', newest first)</h3><ol class="p-lightning-list">' +
        idx.slice(0, 40).map(function (i) {
          return '<li><button type="button" class="p-lightning-row" data-p-lightning-flash="' + i + '">' + esc(T(S.F.t[i])) + ' · ' + S.F.lat[i].toFixed(3) + ', ' + S.F.lon[i].toFixed(3) + '</button></li>';
        }).join('') + '</ol>';
    }
    h += '<details class="p-lightning-rules"><summary>What this shows</summary><ul>' + RULES.map(function (r) { return '<li>' + esc(r) + '</li>'; }).join('') +
      '</ul><p class="p-lightning-dim">' + esc(CREDIT) + '.</p></details>';
    body.innerHTML = h;
    hud();
  }
  function hud() {
    if (!P.hud) return;
    if (!S.on) { P.hud('status:lightning', null); return; }
    var t = 'Lightning: ';
    if (S.src !== 'feed' && S.M) t += monthName(S.M.month) + ' ' + fmt(S.M.total) + ' optical flashes';
    else if (S.F) t += (S.fresh && S.fresh.stale ? 'STALE feed' + (S.fresh.days != null ? ' (' + S.fresh.days + ' d)' : '') : S.Fsrc === 'feed' ? 'live feed' : S.Fsrc) + ' · ' + S.F.n + ' optical flashes';
    else t += 'loading';
    P.hud('status:lightning', esc(t + ' (not ground strikes)'));
  }
  function onClick(e) {
    var t = e.target && e.target.closest ? e.target.closest('[data-p-lightning],[data-p-lightning-src],[data-p-lightning-flash],[data-p-lightning-cell],[data-p-lightning-fly],[data-p-lightning-day]') : null;
    if (!t) return;
    var a = t.getAttribute('data-p-lightning');
    if (a === 'toggle') setOn(!S.on);
    else if (a === 'retry') { S.err = null; if (S.src === 'feed' || !S.F) loadFeed(); if (S.src !== 'feed') loadMonth(S.src.slice(0, 7)); if (S.prox && !S.lines) { S.linesState = 'idle'; loadLines(); } }
    else if (a === 'prox') { S.prox = !S.prox; if (S.prox) { if (!S.on) setOn(true); loadLines(); } setVis(); render(); }
    else if (t.hasAttribute('data-p-lightning-src')) choose(t.getAttribute('data-p-lightning-src'));
    else if (t.hasAttribute('data-p-lightning-flash')) flyFlash(+t.getAttribute('data-p-lightning-flash'));
    else if (t.hasAttribute('data-p-lightning-cell')) flyCell(+t.getAttribute('data-p-lightning-cell'));
    else if (t.hasAttribute('data-p-lightning-day')) loadDay(t.getAttribute('data-p-lightning-day'));
    else if (t.hasAttribute('data-p-lightning-fly')) {
      var ll = t.getAttribute('data-p-lightning-fly').split(',');
      fly(+ll[0], +ll[1], { alt: 400, dist: 300, label: t.getAttribute('data-p-lightning-label') || '', source: 'lightning' });
    }
  }
  document.addEventListener('click', onClick);

  function start() {
    if (P.panel) {
      body = P.panel('lightning', '', { title: 'Lightning', icon: 'LI', open: false });
    }
    // S18: restore from #lg=
    var lg = P.hash ? P.hash('lg') : null;
    if (lg && /^(feed|\d{4}-\d{2}(-\d{2})?)$/.test(lg)) {
      S.src = lg.length === 10 ? lg.slice(0, 7) : lg; S.on = true; setVis(); loadFeed();
      if (lg !== 'feed') {
        loadMonth(lg.slice(0, 7)).then(function () { if (lg.length === 10) return loadDay(lg); });
      }
    }
    render();
  }
  if (P.ready) P.ready(start); else start();

  // Test/QA hooks (no globals: hung on the layer object)
  layer._api = {
    S: S, src: src, stats: stats, packFlashes: packFlashes, freshness: freshness, decodeMonth: decodeMonth,
    cellOf: cellOf, cellBox: cellBox, topCells: topCells, monthsFrom: monthsFrom, indexLines: indexLines,
    nearestLine: nearestLine, nearestLineBrute: nearestLineBrute, safeBase: safeBase, setOn: setOn, choose: choose,
    loadFeed: loadFeed, loadMonth: loadMonth, loadDay: loadDay, loadLines: loadLines, flashCard: flashCard, cellCard: cellCard,
    TEXT: { OBS: OBS, CREDIT: CREDIT, OSM_CREDIT: OSM_CREDIT, NOFAULT: NOFAULT, RULES: RULES }
  };
})();
