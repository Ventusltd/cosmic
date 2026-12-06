/* Drone View: HYPERJUMP (Grid Highway lane HYPERJUMP, HYPERJUMP-42). Fast node-to-node travel and the Drone View
   side of the Grid Highway navigate contract v1 (NAVIGATE-CONTRACT.md, shared core gridnav-core.js = window.GRIDNAV):

     window.gridatlas = { version:'1', app:'pilot', navigate(target, opts) -> Promise<record>, here(), step(dir, opts),
                          abort(), handoff(opts), on(name, fn), off(name, fn), core: GRIDNAV }   PILOT.gridatlas === window.gridatlas

   - Owner addendum 10: a leg over 50 miles (LONG_LEG_KM 80.467, great circle) is the core arc: climb from the hover,
     supersonic cruise (above 1,235 km/h throughout, faster for longer legs) at a height scaled to the distance, drop to a
     hover at the arrival height; at or under 50 miles a low transit with no climb. arrival.profile 'supersonic' | 'low' |
     'cut'. While a jump flies, HUD row top:hyperjump shows true speed, height above sea level and distance left.
     The URL is written only with opts.updateUrl true, or by default once PILOT.fuse (which reads it on load) exists.
   - One clock (WP12B, K08 "One clock"): this module wraps PILOT.flyTo, so every flight a user starts (the SUBS, GO,
     REPD, UKPN, vicinity and line-card sheets, Fly here, Back, the GPS fly-to, landmark stops) takes the same profile and
     clock as navigate: over 50 miles the supersonic arc at the navigate time (flight speed P.hyperjump.flySpeed, default
     'hyper'), at or under 50 miles a low transit on the core's short-hop clock (a short Fly here hop is unchanged).
     Passed through untouched: instant cuts, the first-arrival swoop, a caller-set duration (zoom out / back down), the
     SatNav route legs (source 'nav') and this module's own legs. Each wrapped flight is a jump: navigate:start /
     navigate:arrive / navigate:abort, the HUD line and highway:focus, exactly as from navigate.
   - Events on the PILOT bus too (RELAY-1820): navigate:start, navigate:hop, navigate:arrive, navigate:abort, plus
     hyperjump:start and hyperjump:arrive (same payload, with lat/lon of the target at the top), once per jump.
   - Speed readout: true speed while it means something (km/h; MACH n up to Mach 10), beyond that WARP with km to go
     and seconds left. The true numbers stay in P.hyperjump.telemetry() for the performance report.
   - Arc flight through the core flyTo (never a fork). Duration GRIDNAV.flightDurationMs(km, speed) (hyper: London to
     Glasgow about 2.9 s; fast, the contract default, about 6 s), arc peak GRIDNAV.arcPeakAltitudeM(km) up to the core
     ceiling (PILOT.maxAlt, else 12 km). The core eases the whole flight in and out and turns the heading toward the course,
     then to the arrival heading (the travel direction, so you look along the highway).
   - Abort on touch: a press on the map or stick, a flight key, a drag or the wheel stops the jump where it is (ABORTED,
     navigate:abort reason 'user'). A new navigate supersedes the old one ('superseded'); opts.signal aborts ('signal').
   - Reduced motion: an instant cut behind a short opacity fade (durationMs 0); the Promise still resolves asynchronously.
   - via:'network' hops substation to substation along PILOT.graph (Grid Highway lane GRAPH) edges; with no known path it
     flies the arc and says so (arrival.via 'arc', arrival.note 'network path unknown').
   - step(+1 / -1): to the connected node whose bearing is closest to the heading / its reverse. Keys '.' / ',' (or > / <).
     The visible previous / next control is the jump module's (pilot-jump.js); this module draws no step buttons.
     Owner rule: at a substation whose connections are unknown (neighbours null), or away from any node, step rejects
     UNKNOWN_TARGET "next connected node unknown" and the camera does not move. step(dir, {by:'distance'}) is the explicit
     option: the nearest substation by distance, labelled arrival.note 'nearest by distance, not a known connection'.
   - Events beyond the contract (Drone View additions): PILOT bus 'highway:focus' with the contract node record on every
     arrival and every network hop, null on abort and when the user flies off the node; 'gridatlas:ready' (window
     CustomEvent and gridatlas.on('ready'); a late listener is called at once) once window.gridatlas is installed.
   - gridatlas.resolver(prefix, fn): other modules register id lookups ('repd', 'ukpn', 'line'), fn(id) -> record | null |
     Promise. A rejected lookup is UNAVAILABLE (could not look); null is UNKNOWN_TARGET; an unregistered prefix is
     UNKNOWN_TARGET. 'sub:' ids go to PILOT.graph first. Offline, a name missing from the connected graph while the full
     substation list is not loaded rejects UNAVAILABLE (unknown: the site may exist), not UNKNOWN_TARGET.

   Flight time: core flyTo honours o.duration / o.peak when PILOT.flyCaps says so (core-patch.diff, 3 lines). On an older
   core the jump scales PILOT._timeScale for the flight alone and restores it on arrival or abort.
   Honesty: SCADA-style navigation over an illustrative network model from public data; not live; not a connection study.
   Unknown values stay null (unknown, never zero). Geodesy: GRIDNAV / PILOT.dist, R = 6378.137 km.
   Owner: HYPERJUMP-42. Licence: as the theme (Apache-2.0). */
(function () {
  'use strict';
  var W = window, D = document, P = W.PILOT;
  if (!P) return;
  P.module('hyperjump', { version: '1', owner: 'HYPERJUMP-42' });

  var NOTE = 'Illustrative network model from public data; not live; not a connection study.';
  var MAXSTOPS = 16, HERE_KM = 3;
  // Owner addendum 10: a leg longer than 50 miles (great circle, PILOT.dist, R = 6378.137 km) climbs from the hover,
  // cruises supersonic at a height scaled to the distance and drops back to a hover at the arrival height; a leg at or
  // under 50 miles is a low transit with no climb (addendum 9).
  var LONG_LEG_KM = 80.467;                  // 50 miles: the one threshold
  var MACH1_MS = 1235 / 3.6;                 // 1,235 km/h (sea level), m/s
  var WARP_MACH = 10;                        // above Mach 10 the HUD says WARP (km to go, seconds left); the true number stays in telemetry()
  var coreFly = P.flyTo;                     // the core flight, captured before the one-clock wrapper below
  var CRUISE_U = 0.22, EASE_D_CRUISE = 30 * CRUISE_U * CRUISE_U * (1 - CRUISE_U) * (1 - CRUISE_U);   // slowest point of the core's cruise
  var S = { busy: null, node: null, seq: 0, ts: null, focus: null };
  var RESOLVERS = {};
  var DIST_NOTE = 'nearest by distance, not a known connection';

  // ------------------------------------------------------------ the shared core (or a minimal stand-in until it loads)
  function core() { return W.GRIDNAV || null; }
  function NErr(code, msg, extra) {
    var C = core(); if (C && C.NavigateError) return C.NavigateError(code, msg, extra);
    var e = new Error(msg || code); e.name = 'NavigateError'; e.code = code;
    if (extra) Object.keys(extra).forEach(function (k) { e[k] = extra[k]; });
    return e;
  }
  function rej(e) { var p = Promise.reject(e); p.catch(function () {}); return p; }
  function km(a, b) { return P.dist(a.lat, a.lon, b.lat, b.lon) / 1000; }
  function durMs(dkm, speed, reduced) {
    var C = core(); if (C && C.flightDurationMs) return C.flightDurationMs(dkm, speed, reduced);
    if (reduced) return 0;
    var base = { hyper: 1200, fast: 2500, normal: 5000 }[speed] || 2500;
    return Math.round(Math.min(base * 3, base * (1 + Math.log(1 + Math.max(0, dkm)) / Math.LN10 / 2)));
  }
  function coreLowMs(dkm) { return Math.round(Math.min(5, Math.max(2.2, 2.2 + dkm * 0.6)) * 1000); }   // pilot.js flyTo, non-arc legs
  function clockMs(dkm, speed, reduced) {   // THE clock: over 50 miles the navigate time, at or under it the core's short-hop time
    if (reduced) return 0;
    return dkm > LONG_LEG_KM ? durMs(dkm, speed, false) : coreLowMs(dkm);
  }
  // Starting above the leg's cruise height (the whole-country view, addendum 22): no climb; the core's constant-zoom fall,
  // with the ground moving the whole way, on the clock of the straight-line distance (ground distance and height).
  function fallsFrom(c, dkm) { return !!c && isFinite(c.alt) && c.alt > Math.max(peakM(dkm), 2000); }
  function fallKm(c, dkm) { return Math.sqrt(dkm * dkm + Math.pow(c.alt / 1000, 2)); }
  function peakM(dkm) {
    var C = core(), p = C && C.arcPeakAltitudeM ? C.arcPeakAltitudeM(dkm) : Math.max(300, dkm * 350);
    return Math.min(+P.maxAlt || 12000, p);
  }
  // what the unpatched core would take (mirrors pilot.js flyTo), to scale PILOT._timeScale on an old core
  function coreSeconds(dkm, arc) { return arc ? 3 + 2.2 * Math.log(Math.max(1, dkm)) / Math.LN2 : Math.min(5, Math.max(2.2, 2.2 + dkm * 0.6)); }
  function record(r) { var C = core(); return C && C.nodeRecord ? C.nodeRecord(r) : r; }

  // ------------------------------------------------------------ graph adapter (PILOT.graph, lane GRAPH)
  function graph() { var g = P.graph; return g && typeof g === 'object' && g.byId ? g : null; }
  function allState(g) { var a = g && g.status && g.status.all; return typeof a === 'string' ? a : 'off'; }
  function loaded() {   // the graph, plus the full substation join when it is off or still loading (memoised in pilot-graph.js)
    var g = graph(); if (!g) return Promise.resolve(null);
    var a = allState(g);
    if (g.ready && (a === 'ready' || a.indexOf('failed') === 0 || !g.load)) return Promise.resolve(g);
    return Promise.resolve(g.load ? g.load() : g).then(function () { return g.ready ? g : null; }, function () { return g.ready ? g : null; });
  }
  function gRec(id) { var g = graph(); if (!g || !g.ready || id == null) return null; try { var r = g.record ? g.record(id) : g.byId(id); return r ? record(r) : null; } catch (e) { return null; } }
  function gNearest(lat, lon) { var g = graph(); if (!g || !g.ready || !g.nearest) return null; var h = g.nearest(lat, lon, { graph: true }); return h && h.node ? gRec(h.node.id) : null; }
  function gNearestAny(lat, lon, n) {   // any node (connected or not), nearest first; [{rec, km}]
    var g = graph(); if (!g || !g.ready || !g.nearest) return [];
    var h = g.nearest(lat, lon, { n: Math.max(2, n || 1) }); h = Array.isArray(h) ? h : h ? [h] : [];
    return h.filter(function (x) { return x && x.node; }).map(function (x) { return { rec: gRec(x.node.id), km: x.km, node: x.node }; }).filter(function (x) { return x.rec; });
  }
  function nidFor(t) {   // WP11 PILOT.graph.nidFor (contract id of a source substation at a place); null until it lands or before the join
    var g = graph(); if (!g || typeof g.nidFor !== 'function' || allState(g) !== 'ready') return null;
    try { return g.nidFor(t) || null; } catch (e) { return null; }
  }
  function gStops(a, b) {   // records along the shortest known route a -> b (ends included), or null
    var g = graph(); if (!g || !g.ready || !g.path) return null;
    var p = null; try { p = g.path(a, b); } catch (e) { p = null; }
    if (!p || !p.nodes || !p.nodes.length) return null;
    return { recs: p.nodes.map(function (n) { return gRec(n.id); }).filter(Boolean), km: p.km, hops: p.hops };
  }

  // ------------------------------------------------------------ resolver hooks (CONTRACT 3.1)
  function prefixOf(id) { return String(id).split(':')[0]; }
  function viaResolver(pre, id) {
    var fn = RESOLVERS[pre];
    return Promise.resolve().then(function () { return fn(id); }).then(function (r) {
      if (!r) return null;
      var o = {}; Object.keys(r).forEach(function (k) { o[k] = r[k]; });
      if (!o.id) o.id = id;   // a resolver may answer with lat/lon only; the record keeps the asked id
      return o;
    }, function (e) { throw NErr('UNAVAILABLE', 'lookup for ' + id + ' could not run (' + (e && e.message || e || 'failed') + '); unknown, not absent'); });
  }
  function hooks() {
    var h = {}, g = graph();
    h.byId = function (id) {
      var pre = prefixOf(id);
      if (pre !== 'sub') {
        if (!RESOLVERS[pre]) throw NErr('UNKNOWN_TARGET', 'no lookup for "' + pre + ':" ids in Drone View yet; ' + id + ' is unknown here');
        return viaResolver(pre, id);
      }
      if (!g) { if (RESOLVERS.sub) return viaResolver('sub', id); throw NErr('NOT_READY', 'network model not loaded; cannot look up ' + id); }
      return loaded().then(function (gg) {
        var r = gg ? gg.byId(id) : null;
        return r || (RESOLVERS.sub ? viaResolver('sub', id) : null);
      });
    };
    if (g) {
      h.byName = function (q) {
        return loaded().then(function (gg) {
          var list = gg ? gg.byName(q) : [];
          if ((!list || !list.length) && gg && allState(gg) !== 'ready')
            throw NErr('UNAVAILABLE', 'No node named "' + q + '" in the connected network model, and the full substation list is not loaded' +
              (P.offline ? ' (offline)' : '') + ': unknown, not absent.');
          return list;
        });
      };
    }
    var G = P.goto;
    if (G && G.search) {
      var look = function (q) {
        if (P.offline) throw new Error('offline');
        return G.search(q).then(function (o) {
          var r = o && o.results && o.results.filter(function (x) { return /postcode/.test(x.kind || ''); })[0];
          if (r && isFinite(r.lat)) return { lat: r.lat, lon: r.lon, name: r.label };
          if (o && o.msg && /could not be reached|unavailable|offline/i.test(o.msg)) throw new Error(o.msg);
          return null;
        });
      };
      h.postcode = look; h.outcode = look;
    }
    return h;
  }
  function resolve(target) {
    var C = core();
    if (target && typeof target === 'object' && !(C && C.isNodeId && C.isNodeId(target.id))) {
      var nid = nidFor(target);   // a substation row given by place (JUMPUI, subfind) arrives as its contract sub: record
      if (nid) target = nid;
    }
    if (C && C.resolve) return C.resolve(target, hooks());
    return Promise.resolve().then(function () {   // stand-in: coordinates only
      var la = target && +target.lat, lo = target && +(target.lon != null ? target.lon : target.lng);
      if (!isFinite(la) || !isFinite(lo)) throw NErr('NOT_READY', 'navigate core (gridnav-core.js) not loaded');
      return { id: 'pt:' + la.toFixed(5) + ',' + lo.toFixed(5), name: target.name || null, kind: 'point', kv: null, lat: la, lon: lo, neighbours: null, source: null };
    });
  }

  // ------------------------------------------------------------ events: gridatlas.on + window CustomEvent gridatlas:<name>
  var bus = {};
  function on(n, fn) { (bus[n] = bus[n] || []).push(fn); return function () { off(n, fn); }; }
  function off(n, fn) { var a = bus[n], i = a ? a.indexOf(fn) : -1; if (i >= 0) a.splice(i, 1); }
  function emit(n, d) {
    (bus[n] || []).slice().forEach(function (fn) { try { fn(d); } catch (e) { try { console.warn('gridatlas listener ' + n + ': ' + e.message); } catch (x) {} } });
    try { W.dispatchEvent(new CustomEvent('gridatlas:' + n, { detail: d })); } catch (e) {}
    if (PBUS[n] && P.emit) {   // the arrival countdown and the offline pause listen on PILOT (RELAY-1820)
      var r = d && d.record, pd = {}; Object.keys(d || {}).forEach(function (k) { pd[k] = d[k]; });
      if (r && isFinite(r.lat)) { pd.lat = r.lat; pd.lon = r.lon; pd.node = r; }
      P.emit(n, pd);
      if (PBUS[n] !== true) P.emit(PBUS[n], pd);
    }
  }
  var PBUS = { 'navigate:start': 'hyperjump:start', 'navigate:arrive': 'hyperjump:arrive', 'navigate:abort': true, 'navigate:hop': true };

  // ------------------------------------------------------------ highway:focus on the PILOT bus (Drone View addition)
  function plain(r) { var o = {}; Object.keys(r).forEach(function (k) { if (k !== 'arrival') o[k] = r[k]; }); return frozen(o); }
  function focus(r) {
    if (!r && !S.focus) return;
    S.focus = r ? plain(r) : null;
    if (P.emit) P.emit('highway:focus', S.focus);
  }

  // ------------------------------------------------------------ one leg through the core flyTo
  var fade = null;
  function cut(fn) {   // reduced motion: dim at once, cut, fade back in (opacity only; nothing moves)
    if (!fade) { fade = D.createElement('div'); fade.id = 'p-hj-fade'; fade.setAttribute('aria-hidden', 'true');
      fade.style.cssText = 'position:fixed;inset:0;background:#05080d;opacity:0;pointer-events:none;z-index:40'; D.body.appendChild(fade); }
    fade.style.transition = 'none'; fade.style.opacity = '0.9'; void fade.offsetWidth;
    var r = fn();
    W.requestAnimationFrame(function () { fade.style.transition = 'opacity .22s linear'; fade.style.opacity = '0'; });
    return r;
  }
  function restoreTime() { if (S.ts != null) { P._timeScale = S.ts; S.ts = null; } }
  function leg(rec, o, job, ms) {   // ms: flight time in milliseconds (0 = cut)
    if (job.dead) return rej(NErr('ABORTED', 'navigation aborted (' + job.dead + ')'));
    var c0 = P.camLL(), dkm = km(c0, rec), fall = fallsFrom(c0, dkm), arc = !fall && dkm > LONG_LEG_KM, instant = ms === 0;
    // supersonic through the whole cruise: the core eases position (smootherstep), slowest at the cruise ends
    if (arc && !instant) ms = Math.min(ms, Math.floor(0.8 * EASE_D_CRUISE * dkm * 1000 / MACH1_MS * 1000));
    if (fall && !instant) ms = Math.max(ms, clockMs(fallKm(c0, dkm), o.speed || 'hyper', false));
    job.profile = fall ? 'descend' : arc ? 'supersonic' : (job.profile || 'low');
    var fo = { label: rec.name || '', source: 'hyperjump', id: rec.id, dist: o.dist != null ? o.dist : (dkm < 0.3 ? 350 : 700),
      alt: o.alt != null ? +o.alt : 260, fast: arc, instant: instant };
    if (o.hdg != null) fo.hdg = +o.hdg;
    if (!instant) {
      if (P.flyCaps && P.flyCaps.duration) { fo.duration = ms / 1000; if (arc) fo.peak = peakM(dkm); }
      else { if (S.ts == null) S.ts = P._timeScale || 1; P._timeScale = Math.max(0.1, Math.min(50, coreSeconds(dkm, arc) * 1000 / ms)); }
    }
    job.km += dkm; job.ms += ms;
    if (!instant) hudOn(job, rec);
    var p = instant ? cut(function () { return coreFly(rec.lat, rec.lon, fo); }) : coreFly(rec.lat, rec.lon, fo);
    return p.then(function (info) { restoreTime(); return info; }, function () {
      restoreTime();
      if (!job.dead) stopJob(job, 'user', false);   // the core cancelled the flight: the user took control (or another flight)
      throw NErr('ABORTED', 'navigation aborted (' + job.dead + ')');
    });
  }

  // ------------------------------------------------------------ cockpit line while a jump flies: true speed, height, distance left
  var hud = { off: null, last: '', job: null };
  function hudOff() {
    if (hud.off) { try { hud.off(); } catch (e) {} hud.off = null; }
    hud.job = null; hud.last = '';
    if (P.hud) P.hud('top:hyperjump', null);
  }
  function hudOn(job, rec) {
    if (!P.hud || !P.onFrame) return;
    hud.job = job; hud.rec = rec; hud.arrived = null; hud.prev = null; hud.v3 = null;
    if (hud.off) return;
    var t0 = 0;
    hud.off = P.onFrame(function () {
      var j = hud.job; if (!j || j.dead) return;
      sample();
      var now = Date.now(); if (now - t0 < 200) return; t0 = now;
      var m = telemetry(); if (!m) return;
      var sp = m.mach > WARP_MACH ? 'WARP · ' + secs(m.secondsLeft) : m.kmh >= 1235 ? 'MACH ' + m.mach.toFixed(1) : Math.round(m.kmh) + ' km/h';
      var hm = Math.round(m.heightM), ht = hm >= 10000 ? (hm / 1000).toFixed(1) + ' km' : hm + ' m';
      var t = sp + ' · HEIGHT ' + ht + ' above sea level · ' + (m.kmLeft >= 10 ? Math.round(m.kmLeft) : m.kmLeft.toFixed(1)) + ' km to go';
      if (t !== hud.last) { hud.last = t; P.hud('top:hyperjump', '<span class="p-hj-hud" aria-live="off">' + P.esc(t) + '</span>'); }
    });
  }

  function sample() {   // true speed over the ground and in height (the core's cam.speed is horizontal only)
    var c = P.camLL(), t = performance.now(), q = hud.prev;
    if (q && t - q.t > 30) {
      var d = km(q, c) * 1000, dz = c.alt - q.alt, v = Math.sqrt(d * d + dz * dz) / ((t - q.t) / 1000);
      hud.v3 = hud.v3 == null ? v : hud.v3 * 0.5 + v * 0.5;
      hud.prev = { t: t, lat: c.lat, lon: c.lon, alt: c.alt };
    } else if (!q) hud.prev = { t: t, lat: c.lat, lon: c.lon, alt: c.alt };
  }
  function secs(x) { return x == null ? 'time left unknown' : (x < 10 ? x.toFixed(1) : Math.round(x)) + ' s left'; }
  function telemetry() {   // true numbers of the jump in flight (the HUD rounds them; the performance report reads these)
    var j = hud.job; if (!j || j.dead) return null;
    var c = P.camLL(), v = hud.v3 != null ? hud.v3 : +c.speed || 0, f = null;
    try { f = P.debug ? P.debug().flight : null; } catch (e) { f = null; }
    var out = { seq: j.seq, speedMs: v, kmh: v * 3.6, mach: v / MACH1_MS, heightM: c.alt, kmLeft: km(c, j.record || hud.rec),
      secondsLeft: f && isFinite(f.u) && isFinite(f.s) ? Math.max(0, (1 - f.u) * f.s) : null, profile: j.profile || null };
    if (!j.peakMs || v > j.peakMs) j.peakMs = v;
    out.peakSpeedMs = j.peakMs; S.lastTel = out;
    return out;
  }
  function fmtKm(k) { return k < 1 ? Math.round(k * 1000) + ' m' : k < 10 ? k.toFixed(1) + ' km' : Math.round(k) + ' km'; }
  function hudArrived(rec) {   // on arrival: the target's name and its distance from the hover; cleared when you fly off
    if (!P.hud || !rec) return;
    var c = P.camLL(), name = rec.name || 'unnamed ' + (rec.kind || 'node');
    var kv = rec.kind === 'substation' ? (rec.kv ? ' · ' + rec.kv + ' kV' : ' · kV unknown') : '';
    hud.arrived = rec.id;
    P.hud('top:hyperjump', '<span class="p-hj-hud" aria-live="polite">' + P.esc(name + kv + ' · ' + fmtKm(km(c, rec)) + ' away') + '</span>');
  }
  function hudClearArrived() { if (hud.arrived && !hud.job) { hud.arrived = null; if (P.hud) P.hud('top:hyperjump', null); } }

  // ------------------------------------------------------------ navigate (CONTRACT 2.1)
  function stopJob(job, reason, stopCam) {
    if (!job || job.dead) return false;
    job.dead = reason;
    if (S.busy === job) { S.busy = null; D.body.classList.remove('p-hj-busy'); }
    if (hud.job === job) hudOff();
    if (stopCam && P.stop) P.stop();   // the core holds the camera where it is: a hover
    restoreTime();
    if (job.started) { var c = P.camLL(); emit('navigate:abort', { seq: job.seq, record: job.record, reason: reason, at: { lat: c.lat, lon: c.lon }, source: job.source }); }
    focus(null);
    return true;
  }
  function frozen(r, arrival) {
    var o = {}; Object.keys(r).forEach(function (k) { o[k] = r[k]; });
    if (Array.isArray(o.neighbours)) o.neighbours = Object.freeze(o.neighbours.slice());
    if (arrival) o.arrival = Object.freeze(arrival);
    return Object.freeze(o);
  }
  function navigate(target, opts) {
    try {
      var o = {}; Object.keys(opts || {}).forEach(function (k) { o[k] = opts[k]; });
      o.speed = { hyper: 1, fast: 1, normal: 1 }[o.speed] ? o.speed : 'fast';
      o.via = o.via === 'network' ? 'network' : 'arc';
      o.source = o.source ? String(o.source) : 'api';
      var job = { seq: ++S.seq, dead: null, km: 0, ms: 0, source: o.source, record: null, started: false };
      if (S.busy) stopJob(S.busy, 'superseded', true);
      S.busy = job; D.body.classList.add('p-hj-busy');
      if (o.signal) {
        if (o.signal.aborted) { stopJob(job, 'signal'); return rej(NErr('ABORTED', 'signal already aborted')); }
        o.signal.addEventListener('abort', function () { stopJob(job, 'signal', true); });
      }
      var reduced = !!(P.reduced || o.instant), start = P.camLL();
      var run = resolve(target).then(function (dst) {
        if (job.dead) throw NErr('ABORTED', 'navigation aborted (' + job.dead + ')');
        if (Math.abs(dst.lat) > 85) throw NErr('OUT_OF_RANGE', 'That position is outside the map.');
        job.record = dst;
        return (o.via === 'network' ? loaded() : Promise.resolve(null)).then(function () {
          if (job.dead) throw NErr('ABORTED', 'navigation aborted (' + job.dead + ')');
          var via = 'arc', note = null, stops = null, plan = [];
          if (o.via === 'network') {
            var a = (S.node && km(start, S.node) < HERE_KM && gRec(S.node.id)) || gNearest(start.lat, start.lon);
            var onNet = dst.kind !== 'point' && !!gRec(dst.id);
            var r = a ? gStops(a.id, onNet ? dst.id : { lat: dst.lat, lon: dst.lon }) : null;
            if (r && r.recs.length) {
              via = 'network'; stops = r;
              plan = r.recs.filter(function (x, i) { return x.kind !== 'point' || i === r.recs.length - 1; });   // stop at substations
              if (plan.length > 1 && km(start, plan[0]) < 1.5) plan.shift();   // standing at the first node already
              if (plan.length > MAXSTOPS) { var pick = []; for (var i = 1; i <= MAXSTOPS; i++) pick.push(plan[Math.round(i * (plan.length - 1) / MAXSTOPS)]); plan = pick; }
              if (!onNet) plan.push(dst);   // a point off the network: the last leg leaves it
            } else note = 'network path unknown';
          }
          if (!plan.length) plan = [dst];
          var tot = 0, prev = start; plan.forEach(function (n) { tot += km(prev, n); prev = n; });
          var total = plan.length === 1 ? clockMs(tot, o.speed, reduced) : durMs(tot, o.speed, reduced), budget = plan.length > 1 ? total * 2.5 : total;
          var legsMs = [], pv = start;
          plan.forEach(function (n) {
            var d = km(pv, n); pv = n;
            legsMs.push(reduced ? 0 : plan.length === 1 ? total : Math.max(450, Math.min(durMs(d, o.speed, false), tot > 0 ? budget * d / tot : 600)));
          });
          job.started = true;
          emit('navigate:start', { seq: job.seq, target: target, record: dst, from: { lat: start.lat, lon: start.lon, alt: start.alt }, via: via, speed: o.speed,
            distanceKm: Math.round(tot * 1000) / 1000, durationMs: legsMs.reduce(function (s, x) { return s + x; }, 0), source: o.source });
          var chain = plan.reduce(function (pr, n, i) {
            return pr.then(function () {
              var last = i === plan.length - 1;
              if (!last) { emit('navigate:hop', { seq: job.seq, index: i, of: plan.length, record: n, source: o.source }); focus(n); }
              return leg(n, last ? o : { alt: 320, dist: 250 }, job, legsMs[i]).then(function () { if (!last) S.node = n; });
            });
          }, Promise.resolve());
          return chain.then(function () {
            if (job.dead) throw NErr('ABORTED', 'navigation aborted (' + job.dead + ')');
            S.node = dst;
            var arrival = { via: via, speed: o.speed, distanceKm: Math.round(job.km * 1000) / 1000, durationMs: Math.round(job.ms), at: new Date().toISOString() };
            if (note) arrival.note = note;
            if (o._note) arrival.note = o._note;
            arrival.profile = reduced ? 'cut' : job.profile || 'low';
            if (hud.job === job) hudOff();
            hudArrived(dst);
            if (stops) { arrival.hops = plan.length; arrival.pathHops = stops.hops; }
            if (o.updateUrl === true || (o.updateUrl == null && P.fuse)) writeUrl(dst);   // R7: only when something reads it on load
            if (S.busy === job) { S.busy = null; D.body.classList.remove('p-hj-busy'); }
            var out = frozen(dst, arrival);
            focus(out);
            emit('navigate:arrive', { seq: job.seq, record: out, arrival: out.arrival, source: o.source });
            return out;
          });
        });
      });
      run = run.catch(function (e) {
        if (S.busy === job) { S.busy = null; D.body.classList.remove('p-hj-busy'); }
        if (hud.job === job) hudOff();
        restoreTime();
        if (!e || e.name !== 'NavigateError') e = NErr(job.dead ? 'ABORTED' : 'UNAVAILABLE', String(e && e.message || e || 'navigate failed'));
        throw e;
      });
      run.catch(function () {});
      return run;
    } catch (e) { return rej(e && e.name === 'NavigateError' ? e : NErr('BAD_TARGET', String(e && e.message || e))); }   // never throws synchronously
  }
  function writeUrl(rec) {   // CONTRACT 4: replaceState only; keeps every other query key (offline=1, file=...)
    var C = core(); if (!C || !C.encodeParams) return;
    try {
      var c = P.camLL(), mine = { latitude: 1, longitude: 1, zoom: 1, alt: 1, node: 1 };
      var keep = location.search.replace(/^\?/, '').split('&').filter(function (kv) { return kv && !mine[decodeURIComponent(kv.split('=')[0])]; });
      var q = keep.concat([C.encodeParams({ lat: rec.lat, lon: rec.lon, alt: Math.max(1, c.alt), node: rec.id })]).join('&');
      history.replaceState(history.state, '', location.pathname + '?' + q + location.hash);
    } catch (e) {}
  }

  // ------------------------------------------------------------ here / step (CONTRACT 2.2)
  function here() {
    var c = P.camLL();
    if (!isFinite(c.lat)) return null;
    if (S.node && km(c, S.node) <= HERE_KM) return frozen(gRec(S.node.id) || S.node);
    var n = gNearestAny(c.lat, c.lon, 1)[0];   // connected or not: standing at an unconnected site is not standing at its neighbour
    if (n && km(c, n.rec) <= HERE_KM) return frozen(n.rec);
    return frozen(record({ lat: c.lat, lon: c.lon, kind: 'point' }));
  }
  function byDistance(h, dir, opts) {   // explicit option only: the nearest substation, labelled as not a known connection
    var c = P.camLL(), from = h && h.kind !== 'point' ? h : { lat: c.lat, lon: c.lon, id: null };
    var hdg = (c.hdg + (dir < 0 ? 180 : 0)) % 360;
    var cand = gNearestAny(from.lat, from.lon, 12).filter(function (x) { return x.rec.kind === 'substation' && x.rec.id !== from.id && km(from, x.rec) > 0.05; });
    if (!cand.length) throw NErr('UNKNOWN_TARGET', 'no other substation known near here');
    var ahead = cand.filter(function (x) { return Math.abs(((P.bearing(from.lat, from.lon, x.rec.lat, x.rec.lon) - hdg) % 360 + 540) % 360 - 180) <= 90; });
    var pick = (ahead.length ? ahead : cand)[0].rec;
    var o = {}; Object.keys(opts || {}).forEach(function (k) { if (k !== 'by') o[k] = opts[k]; });
    o.via = 'arc'; o.speed = o.speed || 'hyper'; o.source = o.source || 'step'; o._note = DIST_NOTE;
    return navigate(pick.id, o);
  }
  function step(dir, opts) {
    dir = +dir < 0 ? -1 : 1;
    var dist = !!(opts && opts.by === 'distance');
    return loaded().then(function (g) {
      if (!g) throw NErr('NOT_READY', 'Network still loading.');
      var h = here();
      if (dist) return byDistance(h, dir, opts);
      if (!h || h.kind === 'point' && !gRec(h.id)) throw NErr('UNKNOWN_TARGET', 'Next connected node unknown: not standing at a network node.');
      if (h.neighbours === null) throw NErr('UNKNOWN_TARGET', 'Next connected node unknown: the connections of ' + (h.name || 'this substation') + ' are unknown in this model (unknown, not "none").');
      if (!h.neighbours.length) throw NErr('UNKNOWN_TARGET', (h.name || h.id) + ' is known to have no connections in this model');
      var hdg = (P.camLL().hdg + (dir < 0 ? 180 : 0)) % 360;
      var best = h.neighbours.map(gRec).filter(Boolean).map(function (n) {
        return { n: n, off: Math.abs(((P.bearing(h.lat, h.lon, n.lat, n.lon) - hdg) % 360 + 540) % 360 - 180) };
      }).sort(function (a, b) { return a.off - b.off || (a.n.id < b.n.id ? -1 : 1); })[0];
      if (!best) throw NErr('UNKNOWN_TARGET', 'Next connected node unknown: the neighbours of ' + (h.name || h.id) + ' are not in the loaded model.');
      if (!S.node || S.node.id !== h.id) S.node = h;
      var o = {}; Object.keys(opts || {}).forEach(function (k) { o[k] = opts[k]; });
      o.via = 'network'; o.speed = o.speed || 'hyper'; o.source = o.source || 'step';
      return navigate(best.n.id, o);
    });
  }
  function stepUI(dir) { step(dir).catch(function (e) { if (e && e.code !== 'ABORTED' && P.note) P.note(e.message, 3000); }); }

  // ------------------------------------------------------------ abort on touch; flying off by hand leaves the node
  function touched() { if (S.busy) stopJob(S.busy, 'user', true); }
  D.addEventListener('pointerdown', function (e) { var t = e.target; if (t && (t.id === 'pv' || (t.closest && t.closest('#joy, #joy-rail, #p-bl')))) touched(e); }, true);
  D.addEventListener('touchstart', function (e) { if (e.target && e.target.id === 'pv') touched(e); }, { capture: true, passive: true });
  P.on('depart', function (i) { if (S.busy || (i && i.source === 'hyperjump')) return; if (S.node) S.node = null; focus(null); hudClearArrived(); });

  if (P.key) {
    P.key(['.', '>'], 'next node on the network', function () { stepUI(1); }, { caps: '. or >', el: '#p-jump-next', owner: 'hyperjump' });
    P.key([',', '<'], 'previous node on the network', function () { stepUI(-1); }, { caps: ', or <', el: '#p-jump-prev', owner: 'hyperjump' });
  }

  // ------------------------------------------------------------ one clock: every user flight through the same profile
  function passThrough(o) {
    return !o || o.instant || o._swoop || o.raw || (o.duration != null && isFinite(o.duration)) ||
      o.source === 'hyperjump' || o.source === 'nav' || o.source === 'overview' || o.source === 'overview-back';
  }
  function flyRecord(lat, lon, o) {
    var C = core(), nid = nidFor({ lat: lat, lon: lon, name: o.label || null }), g = nid && gRec(nid);
    if (g) return g;
    var r = { lat: lat, lon: lon, name: o.label ? String(o.label) : null, kind: 'point', source: o.source ? 'Drone View ' + o.source : null };
    if (C && C.isNodeId && C.isNodeId(o.id)) r.id = o.id;
    return C && C.nodeRecord ? C.nodeRecord(r) : r;
  }
  function oneClockFly(lat, lon, opts) {
    var o = opts || {};
    lat = +lat; lon = +lon;
    if (passThrough(o) || !isFinite(lat) || !isFinite(lon)) return coreFly.call(P, lat, lon, opts);
    var c = P.camLL(), dkm = km(c, { lat: lat, lon: lon }), fall = fallsFrom(c, dkm), arc = !fall && dkm > LONG_LEG_KM;
    var speed = { hyper: 1, fast: 1, normal: 1 }[o.speed] ? o.speed : P.hyperjump.flySpeed;
    var fo = {}; Object.keys(o).forEach(function (k) { fo[k] = o[k]; });
    fo.fast = arc;
    var ms = 0;
    if (fall) { ms = clockMs(fallKm(c, dkm), speed, false); fo.duration = ms / 1000; }   // from the country view: a fall, never a climb
    else if (arc) { ms = Math.min(clockMs(dkm, speed, false), Math.floor(0.8 * EASE_D_CRUISE * dkm * 1000 / MACH1_MS * 1000)); fo.duration = ms / 1000; fo.peak = peakM(dkm); }
    else ms = coreLowMs(dkm);   // short hops: the core's own clock, untouched (no duration passed)
    if (P.reduced) ms = 0;   // the core cuts under reduced motion
    var rec = null; try { rec = flyRecord(lat, lon, o); } catch (e) { rec = { id: null, name: o.label || null, kind: 'point', kv: null, lat: lat, lon: lon, neighbours: null, source: null }; }
    if (S.busy) stopJob(S.busy, 'superseded', false);   // the core cancels the old flight itself
    var job = { seq: ++S.seq, dead: null, km: dkm, ms: ms, source: String(o.source || 'flyTo'), record: rec, started: true, profile: P.reduced ? 'cut' : fall ? 'descend' : arc ? 'supersonic' : 'low' };
    S.busy = job; D.body.classList.add('p-hj-busy');
    emit('navigate:start', { seq: job.seq, target: { lat: lat, lon: lon, name: o.label || null }, record: rec, from: { lat: c.lat, lon: c.lon, alt: c.alt }, via: 'arc',
      speed: speed, distanceKm: Math.round(dkm * 1000) / 1000, durationMs: ms, source: job.source });
    hudOn(job, rec);
    var p = coreFly.call(P, lat, lon, fo);
    p.then(function () {
      if (job.dead) return;
      if (S.busy === job) { S.busy = null; D.body.classList.remove('p-hj-busy'); }
      if (hud.job === job) hudOff();
      S.node = rec;
      var arrival = { via: 'arc', speed: speed, distanceKm: Math.round(dkm * 1000) / 1000, durationMs: ms, at: new Date().toISOString(), profile: job.profile };
      hudArrived(rec);
      var out = frozen(rec, arrival);
      focus(out);
      emit('navigate:arrive', { seq: job.seq, record: out, arrival: out.arrival, source: job.source });
    }, function () { if (!job.dead) stopJob(job, 'user', false); });
    return p;
  }

  // ------------------------------------------------------------ id lookups registered by other modules
  function resolver(prefix, fn) {
    var pre = String(prefix == null ? '' : prefix).replace(/:$/, '');
    if (!/^[a-z]+$/.test(pre) || pre === 'pt') throw new TypeError('gridatlas.resolver(prefix, fn): prefix must be an id prefix such as "repd" (not "pt")');
    if (fn == null) { delete RESOLVERS[pre]; return function () {}; }
    if (typeof fn !== 'function') throw new TypeError('gridatlas.resolver(prefix, fn): fn must be a function');
    RESOLVERS[pre] = fn;
    return function () { if (RESOLVERS[pre] === fn) delete RESOLVERS[pre]; };
  }

  // ------------------------------------------------------------ API (CONTRACT 2); never overwrite a foreign gridatlas
  function handoff(o) {
    var C = core(); if (!C || !C.handoffUrl) return '';
    var c = P.camLL(), h = here();
    return C.handoffUrl('gridatlas', { lat: c.lat, lon: c.lon, alt: Math.max(1, c.alt), node: h && h.kind !== 'point' ? h.id : null, layers: 'all', mode: 'highway' }, o && o.base);
  }
  P.hyperjump = { version: '1', navigate: navigate, step: step, here: here, abort: function () { return stopJob(S.busy, 'user', true); },
    busy: function () { return !!S.busy; }, node: function () { return S.node; }, focus: function () { return S.focus; },
    controls: function () { return null; },   // shim: the step control is pilot-jump.js's; this module draws none
    resolver: resolver, note: NOTE,
    flySpeed: 'hyper', telemetry: function () { return telemetry() || S.lastTel || null; }, coreFly: coreFly,
    _t: { durMs: durMs, peakM: peakM, coreSeconds: coreSeconds, clockMs: clockMs, LONG_LEG_KM: LONG_LEG_KM } };
  P.flyTo = oneClockFly;   // the one seam: every caller of PILOT.flyTo gets the navigate profile and clock
  var GA = W.gridatlas;
  if (GA && typeof GA === 'object' && GA.version && GA.version !== '1') {
    try { console.warn('gridatlas: window.gridatlas belongs to another script (version ' + GA.version + '); Drone View navigate stays at PILOT.hyperjump'); } catch (e) {}
    return;
  }
  GA = W.gridatlas = GA && typeof GA === 'object' ? GA : {};
  GA.version = '1'; GA.app = 'pilot';
  GA.navigate = navigate; GA.here = here; GA.step = step; GA.abort = P.hyperjump.abort;
  if (!GA.handoff) GA.handoff = handoff;
  if (!GA.on) { GA.on = on; GA.off = off; }
  else { var gon = GA.on, goff = GA.off; GA.on = function (n, fn) { on(n, fn); return gon.call(GA, n, fn); }; GA.off = function (n, fn) { off(n, fn); if (goff) goff.call(GA, n, fn); }; }
  if (!GA.core && core()) GA.core = core();
  if (!GA.core) W.addEventListener('load', function () { if (!GA.core && core()) GA.core = core(); });
  GA.resolver = resolver;
  P.gridatlas = GA;
  // gridatlas:ready, once (LEAD-DECISIONS 8); gridatlas.on('ready', fn) after this point is called at once
  var readyInfo = Object.freeze({ version: GA.version, app: GA.app, at: new Date().toISOString() });
  var gaOn = GA.on;
  GA.on = function (n, fn) {
    var r = gaOn.call(GA, n, fn);
    if (n === 'ready' && typeof fn === 'function') Promise.resolve().then(function () { try { fn(readyInfo); } catch (e) {} });
    return r;
  };
  GA.ready = true;
  emit('ready', readyInfo);
  if (P.emit) P.emit('gridatlas:ready', readyInfo);
})();
