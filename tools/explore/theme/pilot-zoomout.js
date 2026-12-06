/* Pilot module "zoomout" (Grid Highway lane ZOOMOUT, APOGEE-71): see the whole GB transmission network from up to
   ~1000 km, with level of detail.

   The core (pilot.js, ZOOMOUT edits) lets the camera climb to PILOT.maxAlt, eases height on a log scale (PILOT.zoomBy:
   pinch, Ctrl+wheel, the - and = keys), tips the camera toward the ground high up and, from v.lod 4 (25 km above
   ground) draws only layers marked wide. This module is that wide layer:
     v.lod 4 (25-150 km): 400 and 275 kV lines simplified to ~1.5 km vertex spacing, substations of the 275 kV class
                          and above, labels for named 400 kV substations through the core label placer;
     v.lod 5 (150 km+):   400 and 275 kV lines at ~6 km spacing, short spans dropped, 400/275 kV nodes as small dots.
   Lower down the grid module draws as before: 132 kV joins below 6 km, 66 kV and every substation below 2.5 km, and
   UKPN secondaries only close to the ground (pilot-ukpn.js). With the dark grid on, the ground stays a dark wireframe
   graticule to the horizon at every height.

   PILOT.overview()  flies up to frame the whole GB network (north up, pitched down) and resolves on arrival;
   PILOT.overview.back() returns to where the visitor was. VIEW > Whole network and the Z key toggle the two.

   Never lost (B04, review R3 item 1): the return pose is saved the moment the camera first climbs past 25 km (v.lod 3 to
   4) by any means (pinch, keys, stick, overview), and it is the pose where that climb began, not the 25 km point. It is
   never overwritten while high and is dropped once the camera is back below 25 km. While high it shows as a ring
   "You were here" on the ground (tap it to go back) and as one chip "Back down" above the command row, which exists in
   the DOM only while the camera is above 25 km. With no saved pose (a #view=network link) the chip reads "Fly down".

   Data: the GridAtlas atlas-v9 release files the grid module already uses (OpenStreetMap contributors, ODbL), through
   P.data.fetchJSON (memoised, so no second download); fetched only once the view first climbs to v.lod 4 or the
   whole network is asked for. Illustrative network model from public data; not live; not a connection study.
   Apache-2.0. No globals besides window.PILOT. */
(function () {
  'use strict';
  var P = window.PILOT, D = document, W = window;
  if (!P) return;
  if (!P.addLayer) return;
  P.module('zoomout', { version: '1', owner: 'APOGEE-71' });

  var KINDS = ['400', '275'];
  var COL = { '400': '#0054ff', '275': '#ff0000' }, GLOW = { '400': 'rgba(0,84,255,0.28)', '275': 'rgba(255,0,0,0.26)' };
  var LVL = { 4: { step: 1500, minLen: 300 }, 5: { step: 6000, minLen: 1500 } };
  var GB = { s: 49.9, n: 59.0, w: -7.6, e: 1.8 };   // mainland GB, Orkney and the islands the 400/275 kV network reaches
  var HIGH = 25000;                                 // v.lod 4: above this the return pose is held and "Back down" is offered
  var rad = Math.PI / 180, R_E = 6378137;
  var esc = P.esc || function (s) { return String(s == null ? '' : s); };
  var NET = {}, NODES = null, state = 'idle', backTo = null;
  // anchor: the pose where the current climb began (follows the camera while low unless it only rises straight up)
  var anchor = null, beenHigh = false, wasLow = true, savedAt = 0, noSave = false;   // noSave: a #view=network link has no place to go back to
  function poseNow() { var c = P.camLL && P.camLL(); return c && isFinite(c.lat) ? { lat: c.lat, lon: c.lon, agl: c.agl, hdg: c.hdg, pitch: c.pitch } : null; }
  function angDiff(a, b) { return Math.abs(((a - b) % 360 + 540) % 360 - 180); }
  function trackPose() {
    var c = poseNow(); if (!c) return;
    if (c.agl < HIGH) {
      if (beenHigh) { backTo = null; beenHigh = false; anchor = null; }   // back down by any route: the saved pose has done its job
      else if (backTo && Date.now() - savedAt > 12000 && approxM(backTo.lat, backTo.lon, c.lat, c.lon) > Math.max(300, 0.1 * c.agl)) backTo = null;   // a climb asked for but never made
      if (!anchor || approxM(anchor.lat, anchor.lon, c.lat, c.lon) > Math.max(100, 0.05 * c.agl) || c.agl < anchor.agl * 1.02) anchor = c;
      else if (angDiff(anchor.hdg, c.hdg) > 1 || Math.abs(anchor.pitch - c.pitch) > 0.02) { anchor.hdg = c.hdg; anchor.pitch = c.pitch; }   // turned on the spot while climbing
      wasLow = true;
    } else {
      if (wasLow && !backTo && !noSave) { backTo = anchor || c; savedAt = Date.now(); }
      noSave = false;   // first crossing of 25 km going up: never overwritten while high
      if (backTo) beenHigh = true;
      wasLow = false;
    }
  }
  function saveNow() { var c = poseNow(); if (!backTo && c && c.agl < HIGH) { trackPose(); backTo = anchor || c; savedAt = Date.now(); } }

  function approxM(la1, lo1, la2, lo2) { var x = (lo2 - lo1) * Math.cos((la1 + la2) * 0.5 * rad) * 111320, y = (la2 - la1) * 111320; return Math.sqrt(x * x + y * y); }
  function volts(v) { var o = []; String(v == null ? '' : v).split(/[;,:]/).forEach(function (t) { var x = parseFloat(t); if (x > 0) o.push(x); }); return o; }

  // ---- pack: per level, simplified polylines (lat, lon pairs) with a bbox per line for culling
  function packLines(gj) {
    var out = {};
    [4, 5].forEach(function (L) {
      var step = LVL[L].step, minLen = LVL[L].minLen, ll = [], st = [], bb = [];
      ((gj && gj.features) || []).forEach(function (f) {
        var g = f && f.geometry; if (!g) return;
        var parts = g.type === 'LineString' ? [g.coordinates] : g.type === 'MultiLineString' ? g.coordinates : [];
        parts.forEach(function (c) {
          if (!c || c.length < 2) return;
          var len = 0; for (var i = 1; i < c.length; i++) len += approxM(c[i - 1][1], c[i - 1][0], c[i][1], c[i][0]);
          if (len < minLen) return;
          var s0 = ll.length / 2, la = c[0][1], lo = c[0][0], s = la, n = la, w = lo, e = lo; ll.push(la, lo);
          for (i = 1; i < c.length; i++) {
            var a = c[i][1], b = c[i][0];
            if (i === c.length - 1 || approxM(la, lo, a, b) >= step) { ll.push(a, b); la = a; lo = b; if (a < s) s = a; if (a > n) n = a; if (b < w) w = b; if (b > e) e = b; }
          }
          st.push(s0, ll.length / 2 - s0); bb.push(s, n, w, e);
        });
      });
      out[L] = { ll: new Float32Array(ll), st: new Int32Array(st), bb: new Float32Array(bb), n: st.length / 2, v: ll.length / 2 };
    });
    return out;
  }
  function packNodes(gj) {
    var lat = [], lon = [], cls = [], name = [], volt = [], op = [];
    ((gj && gj.features) || []).forEach(function (f) {
      var g = f && f.geometry; if (!g || g.type !== 'Point') return;
      var pr = f.properties || {}, vs = volts(pr.voltage), mx = vs.length ? Math.max.apply(null, vs) : 0;
      if (mx < 200000) return;   // major nodes only: 275 kV class and above (voltage not mapped: left to the grid module)
      lat.push(g.coordinates[1]); lon.push(g.coordinates[0]); cls.push(mx >= 350000 ? 400 : 275);
      name.push(pr.name || ''); volt.push(pr.voltage || ''); op.push(pr.operator || '');
    });
    return { n: lat.length, lat: lat, lon: lon, cls: cls, name: name, volt: volt, op: op };
  }

  // ---- load: the grid module's own sources (same URLs, memoised fetch)
  function src(k) { var gl = P.layer && P.layer('grid'); return gl && typeof gl.src === 'function' ? gl.src(k) : null; }
  function load() {
    if (state !== 'idle' && state !== 'failed') return;
    if (P.offline || !P.data || !P.data.fetchJSON) { state = 'offline'; return; }
    var jobs = KINDS.map(function (k) {
      var u = src(k); if (!u) return Promise.reject(new Error('no grid source'));
      return P.data.fetchJSON(u, { cache: true, timeout: 30000 }).then(function (gj) { NET[k] = packLines(gj); });
    });
    var su = src('subs');
    if (su) jobs.push(P.data.fetchJSON(su, { cache: true, timeout: 30000 }).then(function (gj) { NODES = packNodes(gj); }));
    state = 'loading';
    Promise.all(jobs.map(function (j) { return j.catch(function (e) { return e; }); })).then(function (r) {
      var bad = r.filter(function (x) { return x instanceof Error; }).length;
      state = bad === r.length ? 'failed' : 'ready';
      P.emit('zoomout:ready', { state: state, kinds: Object.keys(NET), nodes: NODES ? NODES.n : 0 });
    });
  }

  // ---- what the visitor has switched on (pilot-grid.js keeps its voltage toggles in localStorage 'p-grid-on')
  var onT = 0, onV = null;
  function kindOn(k) {
    var gl = P.layer && P.layer('grid'); if (gl && gl.visible === false) return false;
    var now = Date.now();
    if (now - onT > 1000) { onT = now; try { onV = JSON.parse(localStorage.getItem('p-grid-on') || 'null'); } catch (e) { onV = null; } }
    return !onV || onV[k] !== false;
  }
  function subsOn() { var sl = P.layer && P.layer('grid-subs'); return !(sl && sl.visible === false) && kindOn('subs'); }
  function wireLayer() { var a = P.layers ? P.layers() : []; for (var i = 0; i < a.length; i++) if (a[i].coversGrid && a[i].visible !== false) return true; return false; }
  function darkOn() { var dg = P.layer && P.layer('dark-ground'); return !!(dg && dg.visible !== false); }

  // ---- graticule: the dark wireframe ground to the horizon at any height (dark grid on)
  function graticule(g, v) {
    var b = v.wide; if (!b) return;
    var st = v.lod >= 5 ? 1 : 0.25, n = 0;
    var s = Math.floor(Math.max(-80, b.s) / st) * st, nn = Math.ceil(Math.min(80, b.n) / st) * st, w = Math.floor(b.w / st) * st, e = Math.ceil(b.e / st) * st;
    if ((nn - s) / st > 160 || (e - w) / st > 160) return;
    var sub = st / 4;
    g.beginPath();
    for (var la = s; la <= nn + 1e-9; la += st) { var pr = null; for (var lo = w; lo <= e + 1e-9; lo += sub) pr = seg(g, v, la, lo, pr, ++n); }
    for (lo = w; lo <= e + 1e-9; lo += st) { pr = null; for (la = s; la <= nn + 1e-9; la += sub) pr = seg(g, v, la, lo, pr, ++n); }
    g.strokeStyle = 'rgba(156,219,255,0.16)'; g.lineWidth = 1; g.stroke();
  }
  function proj(v, la, lo) { var q = P.fromLatLon(la, lo); return v.projectXYZ(q[0], q[1], 0); }
  function seg(g, v, la, lo, prev) {
    var p = proj(v, la, lo);
    if (p && prev) g.lineTo(p.x, p.y); else if (p) g.moveTo(p.x, p.y);
    return p;
  }
  function inBox(b, s, n, w, e) { return !(n < b.s || s > b.n || e < b.w || w > b.e); }

  // ---- the wide layer
  var stats = { segs: 0, nodes: 0, labels: 0, lod: 0, ms: 0 };
  var layer = {
    id: 'zoom-wide', title: 'Whole network: 400/275 kV lines and major substations (OSM via GridAtlas)', order: 29, visible: true, wide: true,
    _drawn: [],
    draw: function (g, v, now) {
      this._drawn = []; stats.segs = 0; stats.nodes = 0; stats.labels = 0; stats.lod = v.lod || 0;
      if ((v.lod || 0) < 4) { ringAt = null; return; }
      var t0 = performance.now();
      load();
      // dark grid on: dark ground plus a graticule, unless a wire-ground layer (pilot-horizon.js, coversGrid) draws it
      if (darkOn() && !wireLayer()) { g.fillStyle = '#020507'; g.fillRect(0, 0, v.w, v.h); graticule(g, v); }
      var b = v.wide || GB, L = v.lod >= 5 ? 5 : 4, far = v.lod >= 5 ? 0.8 : 1;
      g.lineCap = 'round'; g.lineJoin = 'round';
      for (var ki = KINDS.length - 1; ki >= 0; ki--) {   // 275 first, 400 on top
        var k = KINDS[ki], N = NET[k] && NET[k][L]; if (!N || !kindOn(k)) continue;
        g.beginPath();
        for (var i = 0; i < N.n; i++) {
          var o = i * 4; if (!inBox(b, N.bb[o], N.bb[o + 1], N.bb[o + 2], N.bb[o + 3])) continue;
          var s0 = N.st[i * 2], c = N.st[i * 2 + 1], prev = null;
          for (var j = 0; j < c; j++) {
            var p = proj(v, N.ll[(s0 + j) * 2], N.ll[(s0 + j) * 2 + 1]);
            if (p) { if (prev) { g.lineTo(p.x, p.y); stats.segs++; } else g.moveTo(p.x, p.y); }
            prev = p;
          }
        }
        var wd = (k === '400' ? 1.7 : 1.4) * far;
        g.strokeStyle = GLOW[k]; g.lineWidth = wd + 3.5; g.stroke();
        g.strokeStyle = COL[k]; g.lineWidth = wd; g.stroke();
      }
      if (NODES && subsOn()) {
        var S = NODES, dr = this._drawn, lab = [];
        for (var m = 0; m < S.n; m++) {
          if (S.lat[m] < b.s || S.lat[m] > b.n || S.lon[m] < b.w || S.lon[m] > b.e) continue;
          var q = proj(v, S.lat[m], S.lon[m]); if (!q || q.x < -8 || q.y < -8 || q.x > v.w + 8 || q.y > v.h + 8) continue;
          dr.push({ i: m, x: q.x, y: q.y, d: q.d });
          if (L === 4 && S.cls[m] >= 400 && S.name[m]) lab.push(dr[dr.length - 1]);
        }
        stats.nodes = dr.length;
        g.beginPath();
        dr.forEach(function (o) { var r = (S.cls[o.i] >= 400 ? 2.6 : 2) * far; g.rect(o.x - r, o.y - r, r * 2, r * 2); });
        g.fillStyle = '#f2f2f2'; g.fill(); g.lineWidth = 1; g.strokeStyle = 'rgba(0,0,0,0.75)'; g.stroke();
        if (P.label && lab.length) {   // the core placer declutters, avoids the chrome and caps phones
          lab.sort(function (a, c) { return a.d - c.d; });
          for (var z = 0; z < lab.length && z < 60; z++) if (P.label(S.name[lab[z].i], lab[z].x, lab[z].y, { pri: 30, d: lab[z].d, r: 4, group: 'zoom-wide', key: 'zw:' + lab[z].i })) stats.labels++;
        }
      }
      drawRing(g, v, now);
      stats.ms = stats.ms * 0.9 + (performance.now() - t0) * 0.1;
    },
    pick: function (sx, sy, v) {
      if (!v || (v.lod || 0) < 4 || !NODES) return null;
      var best = null, bd = 22 * 22;
      this._drawn.forEach(function (o) { var dx = o.x - sx, dy = o.y - sy, d = dx * dx + dy * dy; if (d < bd) { bd = d; best = o; } });
      if (!best) return null;
      var S = NODES, i = best.i, kv = volts(S.volt[i]).sort(function (a, c) { return c - a; }).map(function (x) { return x / 1000; });
      return { title: S.name[i] || 'Substation (unnamed in OSM)', lat: S.lat[i], lon: S.lon[i], id: 'zoom-wide-' + i, cap: 'SUBSTATION ' + S.cls[i] + ' kV CLASS',
        html: '<div class="p-zoom-card"><p><b>' + esc(kv.length ? kv.join(' / ') + ' kV' : 'voltage not mapped') + '</b> · ' + esc(S.op[i] || 'operator not mapped') + '</p>' +
          '<p class="p-zoom-dim">Source: GridAtlas atlas-v9 grid_substations.geojson · Data © OpenStreetMap contributors (ODbL). Illustrative public-data model; not live.</p></div>' };
    }
  };
  P.addLayer(layer);

  // ---- whole network: frame GB, north up, pitched down
  var PITCH = 1.3;   // radians below the horizon at the top: almost straight down, still a little 3D
  function fitAlt() {
    var w = W.innerWidth || 390, h = W.innerHeight || 844, Fb = Math.max(w, h) * 0.62;
    var ns = (GB.n - GB.s) * 111320, mid = (GB.n + GB.s) / 2, ew = (GB.e - GB.w) * 111320 * Math.cos(mid * rad);
    var alt = 600000, maxA = P.maxAlt || 1000000;
    for (var it = 0; it < 3; it++) {   // the core widens the view near the top (hiK): iterate on it
      var hk = 1 - 0.28 * Math.max(0, Math.min(1, (alt - 100000) / 600000)), F = Fb * hk;
      alt = Math.max(ns / (2 * (h / 2) / F), ew / (2 * (w / 2) / F)) * 1.12;
      alt = Math.max(150000, Math.min(maxA, alt));
    }
    return alt;
  }
  function overview(o) {
    o = o || {};
    var c = P.camLL && P.camLL();
    if (o.save === false) { noSave = true; backTo = null; } else saveNow();
    load();
    var alt = fitAlt(), lat = (GB.n + GB.s) / 2 - 0.8, lon = (GB.e + GB.w) / 2;
    var dist = alt / Math.tan(PITCH);   // stand south of the centre so the view axis meets it (aimed a little south:
    // the tilt draws the near, southern end larger, and the bottom row of buttons covers the lowest strip)
    var ratio = Math.max(1, alt / Math.max(15, c ? c.agl : 300));
    P.note('Whole GB transmission network: 400 kV and 275 kV lines and major substations, OpenStreetMap via GridAtlas. Illustrative public-data model; not live.', 6000);
    sync(true);
    return P.flyTo(lat, lon, { alt: alt, dist: dist, hdg: 0, pitch: -PITCH, fast: false, beacon: false, label: 'Whole GB transmission network',
      source: 'overview', duration: o.duration || Math.min(7, 2.6 + 0.5 * Math.log(ratio)), instant: o.instant }).then(function (r) { sync(true); return r; });
  }
  overview.back = function (o) {
    o = o || {};
    if (!backTo) return Promise.resolve(null);
    var b = backTo, c = P.camLL && P.camLL(), ratio = Math.max(1, (c ? c.agl : 1) / Math.max(15, b.agl));
    P.emit('zoomout:back', { lat: b.lat, lon: b.lon, agl: b.agl, hdg: b.hdg });
    return P.flyTo(b.lat, b.lon, { alt: b.agl, dist: 0, hdg: b.hdg, pitch: b.pitch, fast: false, beacon: false, label: 'Back down',
      source: 'overview-back', duration: o.duration || Math.min(7, 2.6 + 0.5 * Math.log(ratio)), instant: o.instant }).then(function (r) { sync(true); return r; });
  };
  // no saved pose (#view=network link): fly down to the ground under the view centre, or WP19's star pose when it exists
  overview.down = function (o) {
    o = o || {};
    if (backTo) return overview.back(o);
    if (typeof overview.starPose === 'function') { try { var sp = overview.starPose(); if (sp && isFinite(sp.lat)) return P.flyTo(sp.lat, sp.lon, sp); } catch (e) {} }
    var c = P.camLL && P.camLL(); if (!c) return Promise.resolve(null);
    var reach = Math.min(c.agl * 3, c.agl / Math.tan(Math.max(0.2, -c.pitch))), q = P.fromLatLon(c.lat, c.lon), h = c.hdg * rad;
    var ll = P.toLatLon(q[0] + Math.sin(h) * reach, q[1] + Math.cos(h) * reach);
    return P.flyTo(ll[0], ll[1], { alt: 1500, dist: 2500, hdg: c.hdg, fast: false, beacon: false, label: 'Fly down', source: 'overview-back',
      duration: o.duration || 5, instant: o.instant }).then(function (r) { sync(true); return r; });
  };
  overview.saved = function () { return backTo ? { lat: backTo.lat, lon: backTo.lon, agl: backTo.agl, hdg: backTo.hdg, pitch: backTo.pitch } : null; };
  overview.ring = function () { return ringAt && backTo && high() ? { x: ringAt.x, y: ringAt.y, r: ringAt.r } : null; };   // tests
  overview.fitAlt = fitAlt;
  overview.box = GB;
  P.overview = overview;
  P.zoomout = { stats: function () { return JSON.parse(JSON.stringify(stats)); }, state: function () { return state; }, load: load,
                levels: function () { var o = {}; Object.keys(NET).forEach(function (k) { o[k] = { 4: NET[k][4].v, 5: NET[k][5].v }; }); return o; } };

  function high() { var c = P.camLL && P.camLL(); return !!(c && c.agl > HIGH); }
  function toggle() { if (high() && backTo) overview.back(); else overview(); }

  // ---- "You were here" ring on the ground at the saved pose (drawn by the wide layer, so only above 25 km)
  var ringAt = null;   // last drawn screen position {x, y, r}
  function drawRing(g, v, now) {
    ringAt = null;
    if (!backTo) return;
    var p = proj(v, backTo.lat, backTo.lon); if (!p || p.x < -40 || p.y < -40 || p.x > v.w + 40 || p.y > v.h + 40) return;
    var pulse = v.reduced ? 0 : (Math.sin((now || 0) / 500) + 1) * 0.5, r = 11 + pulse * 3;
    g.beginPath(); g.arc(p.x, p.y, r, 0, Math.PI * 2);
    g.lineWidth = 4; g.strokeStyle = 'rgba(0,0,0,0.7)'; g.stroke();
    g.lineWidth = 2; g.strokeStyle = '#00ffff'; g.stroke();
    g.beginPath(); g.arc(p.x, p.y, 2.5, 0, Math.PI * 2); g.fillStyle = '#00ffff'; g.fill();
    ringAt = { x: p.x, y: p.y, r: Math.max(22, r + 8) };
    if (P.label) P.label('You were here', p.x, p.y, { pri: 200, r: r + 2, color: '#00ffff', group: 'zoom-back', key: 'zoom-back', at: 'above' });
  }
  function ringHit(sx, sy) { return !!(ringAt && backTo && high() && Math.hypot(sx - ringAt.x, sy - ringAt.y) <= ringAt.r); }
  // a tap on the ring goes back down; it is taken before the core's pick (no card, no tap chip)
  (function () {
    var cv = D.getElementById('pv'); if (!cv) return;
    var dn = null;
    D.addEventListener('pointerdown', function (e) { dn = e.target === cv ? { x: e.clientX, y: e.clientY, t: Date.now(), id: e.pointerId } : null; }, true);
    D.addEventListener('pointerup', function (e) {
      var d = dn; dn = null;
      if (!d || e.target !== cv || e.pointerId !== d.id || Date.now() - d.t > 600 || Math.hypot(e.clientX - d.x, e.clientY - d.y) > 8) return;
      var r = cv.getBoundingClientRect();
      if (ringHit(e.clientX - r.left, e.clientY - r.top)) { e.stopPropagation(); overview.back(); }
    }, true);
  })();

  // ---- chip "Back down" / "Fly down": in the DOM only while above 25 km, bottom band above the command row
  var chip = null;
  function chipSync() {
    var up = high();
    if (!up) { if (chip && chip.parentNode) chip.parentNode.removeChild(chip); return; }
    if (!chip) {
      chip = D.createElement('button'); chip.type = 'button'; chip.id = 'p-zoom-back'; chip.className = 'pbtn p-zoom-back';
      chip.addEventListener('click', function (e) { e.stopPropagation(); overview.down(); });
    }
    var t = backTo ? 'Back down' : 'Fly down';
    if (chip.textContent !== t) {
      chip.textContent = t;
      chip.setAttribute('aria-label', backTo ? 'Back down: return to where you were (Z)' : 'Fly down to the ground under the view');
    }
    if (!chip.parentNode) D.body.appendChild(chip);
  }

  // ---- VIEW > Whole network (one row; it reads "Back down" while high). No new floating chrome.
  var row = null, rowT = null, rowS = null, lastHigh = null;
  function mount() {
    if (row && D.body.contains(row)) return;
    var home = D.querySelector('.p-sheet-home'); if (!home) return;
    var sec = D.createElement('section'); sec.className = 'p-sheet-grp p-zoom-grp'; sec.setAttribute('data-p-sheet-cat', 'view');
    sec.setAttribute('aria-labelledby', 'p-zoom-h');
    sec.innerHTML = '<h3 class="p-sheet-h" id="p-zoom-h">Whole network</h3>' +
      '<button type="button" class="p-sheet-row" id="p-zoom-btn" data-p-zoom><span class="p-sheet-row-t"><span data-p-zoom-t>Whole network</span>' +
      '<small data-p-zoom-s>Fly up to see the GB 400 kV and 275 kV network (Z). Pinch or Ctrl+scroll to change height.</small></span><i aria-hidden="true">↑</i></button>';
    var base = home.querySelector('[data-p-sheet-cat="view"]');
    if (base && base.nextSibling) home.insertBefore(sec, base.nextSibling); else home.appendChild(sec);
    if (home.getAttribute('data-cat') && home.getAttribute('data-cat') !== 'view') sec.style.display = 'none';
    row = sec.querySelector('[data-p-zoom]'); rowT = sec.querySelector('[data-p-zoom-t]'); rowS = sec.querySelector('[data-p-zoom-s]');
    row.addEventListener('click', function () { toggle(); if (P.sheet && P.sheet.close && W.innerWidth < 900) P.sheet.close(); });
    lastHigh = null; sync(true);
  }
  function sync(force) {
    if (!row) return;
    var h = high() && !!backTo;
    chipSync();
    if (!force && h === lastHigh) return;
    lastHigh = h;
    rowT.textContent = h ? 'Back down' : 'Whole network';
    rowS.textContent = h ? 'Return to where you were (Z)' : 'Fly up to see the GB 400 kV and 275 kV network (Z). Pinch or Ctrl+scroll to change height.';
    row.querySelector('i').textContent = h ? '↓' : '↑';
  }
  mount();
  if (P.ready) P.ready(function () { setTimeout(mount, 0); });
  W.addEventListener('load', function () { setTimeout(mount, 0); });
  var fr = 0;
  if (P.onFrame) P.onFrame(function () {
    trackPose();
    if (++fr % 20 === 0) { if (!row) mount(); sync(false); }
    if (!!(chip && chip.parentNode) !== high()) chipSync();   // the chip comes and goes with the 25 km line, frame-exact
  });
  // a climb asked for by zoom keeps the pose where it began, even before the frame loop sees the crossing
  if (P.on) P.on('zoom', function (d) { if (d && d.target >= HIGH) saveNow(); });

  // ---- keys: Z whole network / back down; - and = step the height
  if (P.key) {
    try {
      P.key('z', 'whole network / back down', toggle, { owner: 'zoomout', el: '#p-zoom-btn' });
      P.key(['-', '_'], 'zoom out (higher)', function () { if (P.zoomBy) P.zoomBy(2); }, { caps: '-', owner: 'zoomout' });
      P.key(['=', '+'], 'zoom in (lower)', function () { if (P.zoomBy) P.zoomBy(0.5); }, { caps: '=', owner: 'zoomout' });
    } catch (e) { try { console.warn('PILOT zoomout keys: ' + e.message); } catch (x) {} }
  }

  // ---- share link: #view=network opens on the whole network
  if (/[#&?]view=network\b/.test(location.hash + location.search + ' ' + (P.startURL || '')) && P.ready) P.ready(function () { setTimeout(function () { overview({ instant: true, save: false }); }, 50); });
})();
