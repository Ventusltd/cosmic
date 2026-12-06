/* Drone View: HYPERJUMP (Grid Highway lane HYPERJUMP, HYPERJUMP-42). Fast node-to-node travel and the Drone View
   side of the Grid Highway navigate contract v1 (NAVIGATE-CONTRACT.md, shared core gridnav-core.js = window.GRIDNAV):

     window.gridatlas = { version:'1', app:'pilot', navigate(target, opts) -> Promise<record>, here(), step(dir, opts),
                          abort(), handoff(opts), on(name, fn), off(name, fn), core: GRIDNAV }   PILOT.gridatlas === window.gridatlas

   - Arc flight through the core PILOT.flyTo (never a fork). Duration GRIDNAV.flightDurationMs(km, speed) (hyper: London to
     Glasgow about 2.9 s; fast, the contract default, about 6 s), arc peak GRIDNAV.arcPeakAltitudeM(km) up to the core
     ceiling (PILOT.maxAlt, else 12 km). The core eases the whole flight in and out and turns the heading toward the course,
     then to the arrival heading (the travel direction, so you look along the highway).
   - Abort on touch: a press on the map or stick, a flight key, a drag or the wheel stops the jump where it is (ABORTED,
     navigate:abort reason 'user'). A new navigate supersedes the old one ('superseded'); opts.signal aborts ('signal').
   - Reduced motion: an instant cut behind a short opacity fade (durationMs 0); the Promise still resolves asynchronously.
   - via:'network' hops substation to substation along PILOT.graph (Grid Highway lane GRAPH) edges; with no known path it
     flies the arc and says so (arrival.via 'arc', arrival.note 'network path unknown').
   - step(+1 / -1): to the connected node whose bearing is closest to the heading / its reverse. Keys '.' / ',' (or > / <);
     two see-through buttons appear only while you stand on a network node.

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
  var S = { busy: null, node: null, seq: 0, ts: null };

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
  function peakM(dkm) {
    var C = core(), p = C && C.arcPeakAltitudeM ? C.arcPeakAltitudeM(dkm) : Math.max(300, dkm * 350);
    return Math.min(+P.maxAlt || 12000, p);
  }
  // what the unpatched core would take (mirrors pilot.js flyTo), to scale PILOT._timeScale on an old core
  function coreSeconds(dkm, arc) { return arc ? 3 + 2.2 * Math.log(Math.max(1, dkm)) / Math.LN2 : Math.min(5, Math.max(2.2, 2.2 + dkm * 0.6)); }
  function record(r) { var C = core(); return C && C.nodeRecord ? C.nodeRecord(r) : r; }

  // ------------------------------------------------------------ graph adapter (PILOT.graph, lane GRAPH)
  function graph() { var g = P.graph; return g && typeof g === 'object' && g.byId ? g : null; }
  function loaded() {
    var g = graph(); if (!g) return Promise.resolve(null);
    if (g.ready) return Promise.resolve(g);
    return Promise.resolve(g.load ? g.load() : g).then(function () { return g.ready ? g : null; }, function () { return null; });
  }
  function gRec(id) { var g = graph(); if (!g || !g.ready || id == null) return null; try { var r = g.record ? g.record(id) : g.byId(id); return r ? record(r) : null; } catch (e) { return null; } }
  function gNearest(lat, lon) { var g = graph(); if (!g || !g.ready || !g.nearest) return null; var h = g.nearest(lat, lon, { graph: true }); return h && h.node ? gRec(h.node.id) : null; }
  function gStops(a, b) {   // records along the shortest known route a -> b (ends included), or null
    var g = graph(); if (!g || !g.ready || !g.path) return null;
    var p = null; try { p = g.path(a, b); } catch (e) { p = null; }
    if (!p || !p.nodes || !p.nodes.length) return null;
    return { recs: p.nodes.map(function (n) { return gRec(n.id); }).filter(Boolean), km: p.km, hops: p.hops };
  }

  // ------------------------------------------------------------ resolver hooks (CONTRACT 3.1)
  function hooks() {
    var h = {}, g = graph();
    if (g) {
      h.byId = function (id) { return loaded().then(function (gg) { return gg ? gg.byId(id) : null; }); };
      h.byName = function (q) { return loaded().then(function (gg) { return gg ? gg.byName(q) : []; }); };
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
    var dkm = km(P.camLL(), rec), arc = dkm > 0.5, instant = ms === 0;
    var fo = { label: rec.name || '', source: 'hyperjump', id: rec.id, dist: o.dist != null ? o.dist : (dkm < 0.3 ? 350 : 700),
      alt: o.alt != null ? +o.alt : 260, fast: arc, instant: instant };
    if (o.hdg != null) fo.hdg = +o.hdg;
    if (!instant) {
      if (P.flyCaps && P.flyCaps.duration) { fo.duration = ms / 1000; if (arc) fo.peak = peakM(dkm); }
      else { if (S.ts == null) S.ts = P._timeScale || 1; P._timeScale = Math.max(0.1, Math.min(50, coreSeconds(dkm, arc) * 1000 / ms)); }
    }
    job.km += dkm; job.ms += ms;
    var p = instant ? cut(function () { return P.flyTo(rec.lat, rec.lon, fo); }) : P.flyTo(rec.lat, rec.lon, fo);
    return p.then(function (info) { restoreTime(); return info; }, function () {
      restoreTime();
      if (!job.dead) stopJob(job, 'user', false);   // the core cancelled the flight: the user took control (or another flight)
      throw NErr('ABORTED', 'navigation aborted (' + job.dead + ')');
    });
  }

  // ------------------------------------------------------------ navigate (CONTRACT 2.1)
  function stopJob(job, reason, stopCam) {
    if (!job || job.dead) return false;
    job.dead = reason;
    if (S.busy === job) { S.busy = null; D.body.classList.remove('p-hj-busy'); }
    if (stopCam && P.stop) P.stop();
    restoreTime();
    if (job.started) { var c = P.camLL(); emit('navigate:abort', { seq: job.seq, record: job.record, reason: reason, at: { lat: c.lat, lon: c.lon }, source: job.source }); }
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
          var total = durMs(tot, o.speed, reduced), budget = plan.length > 1 ? total * 2.5 : total;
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
              if (!last) emit('navigate:hop', { seq: job.seq, index: i, of: plan.length, record: n, source: o.source });
              return leg(n, last ? o : { alt: 320, dist: 250 }, job, legsMs[i]).then(function () { if (!last) S.node = n; });
            });
          }, Promise.resolve());
          return chain.then(function () {
            if (job.dead) throw NErr('ABORTED', 'navigation aborted (' + job.dead + ')');
            S.node = dst;
            var arrival = { via: via, speed: o.speed, distanceKm: Math.round(job.km * 1000) / 1000, durationMs: Math.round(job.ms), at: new Date().toISOString() };
            if (note) arrival.note = note;
            if (stops) { arrival.hops = plan.length; arrival.pathHops = stops.hops; }
            // the shared address is written only once a reader ships (PILOT.fuse); until then a reload would open a SatNav route
            if (o.updateUrl === true || (o.updateUrl !== false && P.fuse)) writeUrl(dst);
            if (S.busy === job) { S.busy = null; D.body.classList.remove('p-hj-busy'); }
            syncUI();
            var out = frozen(dst, arrival);
            emit('navigate:arrive', { seq: job.seq, record: out, arrival: out.arrival, source: o.source });
            return out;
          });
        });
      });
      run = run.catch(function (e) {
        if (S.busy === job) { S.busy = null; D.body.classList.remove('p-hj-busy'); }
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
    var n = gNearest(c.lat, c.lon);
    if (n && km(c, n) <= HERE_KM) return frozen(n);
    return frozen(record({ lat: c.lat, lon: c.lon, kind: 'point' }));
  }
  function step(dir, opts) {
    dir = +dir < 0 ? -1 : 1;
    return loaded().then(function (g) {
      if (!g) throw NErr('NOT_READY', 'Network still loading.');
      var h = here();
      if (!h || !gRec(h.id)) { var c0 = P.camLL(); h = gNearest(c0.lat, c0.lon); }
      if (!h) throw NErr('UNKNOWN_TARGET', 'no network node near here');
      if (h.neighbours === null) throw NErr('UNKNOWN_TARGET', 'connections of ' + (h.name || h.id) + ' are unknown (not "none")');
      if (!h.neighbours.length) throw NErr('UNKNOWN_TARGET', (h.name || h.id) + ' is known to have no connections in this model');
      var hdg = (P.camLL().hdg + (dir < 0 ? 180 : 0)) % 360;
      var best = h.neighbours.map(gRec).filter(Boolean).map(function (n) {
        return { n: n, off: Math.abs(((P.bearing(h.lat, h.lon, n.lat, n.lon) - hdg) % 360 + 540) % 360 - 180) };
      }).sort(function (a, b) { return a.off - b.off || (a.n.id < b.n.id ? -1 : 1); })[0];
      if (!best) throw NErr('UNKNOWN_TARGET', 'neighbours of ' + (h.name || h.id) + ' are not in the loaded model');
      if (!S.node || S.node.id !== h.id) S.node = h;
      var o = {}; Object.keys(opts || {}).forEach(function (k) { o[k] = opts[k]; });
      o.via = 'network'; o.speed = o.speed || 'hyper'; o.source = o.source || 'step';
      return navigate(best.n.id, o);
    });
  }
  function stepUI(dir) { step(dir).catch(function (e) { if (e && e.code !== 'ABORTED' && P.note) P.note(e.message, 3000); }); }

  // ------------------------------------------------------------ see-through buttons (only on a network node)
  var ui = D.createElement('div'); ui.id = 'p-hj'; ui.setAttribute('role', 'group'); ui.setAttribute('aria-label', 'Grid Highway: connected nodes'); ui.hidden = true;
  ui.innerHTML = '<button type="button" class="pbtn p-hj-prev" aria-label="Previous node: the connected node behind you">‹</button>' +
    '<span class="p-hj-name" aria-live="polite"></span>' +
    '<button type="button" class="pbtn p-hj-next" aria-label="Next node: the connected node ahead">›</button>';
  ui.style.cssText = 'position:fixed;left:50%;transform:translateX(-50%);bottom:calc(env(safe-area-inset-bottom,0px) + 112px);align-items:center;gap:6px;z-index:30;' +
    'background:rgba(8,12,18,.14);-webkit-backdrop-filter:blur(3px);backdrop-filter:blur(3px);border:1px solid rgba(160,220,255,.22);border-radius:22px;padding:0 2px;font:600 12px/1 system-ui,sans-serif;color:#dff3ff;text-shadow:0 1px 2px #000';
  Array.prototype.forEach.call(ui.querySelectorAll('button'), function (b) { b.style.cssText = 'min-width:44px;min-height:44px;background:transparent;border:0;color:inherit;font-size:22px;cursor:pointer'; });
  D.body.appendChild(ui);
  var nameEl = ui.querySelector('.p-hj-name');
  nameEl.style.cssText = 'max-width:44vw;overflow:hidden;text-overflow:ellipsis;white-space:nowrap';
  ui.querySelector('.p-hj-next').addEventListener('click', function (e) { e.stopPropagation(); stepUI(1); });
  ui.querySelector('.p-hj-prev').addEventListener('click', function (e) { e.stopPropagation(); stepUI(-1); });
  function syncUI() {
    var r = S.node && gRec(S.node.id), on = !!(r && r.neighbours && r.neighbours.length);
    ui.hidden = !on; ui.style.display = on ? 'flex' : 'none'; D.body.classList.toggle('p-hj-on', on);
    nameEl.textContent = on ? (r.name || 'unnamed node') + (r.kv ? ' · ' + r.kv + ' kV' : ' · kV unknown') : '';
  }
  syncUI();

  // ------------------------------------------------------------ abort on touch; flying off by hand leaves the node
  function touched(e) { if (S.busy && !(e.target.closest && e.target.closest('#p-hj'))) stopJob(S.busy, 'user', true); }
  D.addEventListener('pointerdown', function (e) { var t = e.target; if (t && (t.id === 'pv' || (t.closest && t.closest('#joy, #joy-rail, #p-bl')))) touched(e); }, true);
  D.addEventListener('touchstart', function (e) { if (e.target && e.target.id === 'pv') touched(e); }, { capture: true, passive: true });
  P.on('depart', function (i) { if (S.busy || (i && i.source === 'hyperjump')) return; if (S.node) { S.node = null; syncUI(); } });

  if (P.key) {
    P.key(['.', '>'], 'next node on the network', function () { stepUI(1); }, { caps: '. or >', el: '#p-hj .p-hj-next', owner: 'hyperjump' });
    P.key([',', '<'], 'previous node on the network', function () { stepUI(-1); }, { caps: ', or <', el: '#p-hj .p-hj-prev', owner: 'hyperjump' });
  }

  // ------------------------------------------------------------ API (CONTRACT 2); never overwrite a foreign gridatlas
  function handoff(o) {
    var C = core(); if (!C || !C.handoffUrl) return '';
    var c = P.camLL(), h = here();
    return C.handoffUrl('gridatlas', { lat: c.lat, lon: c.lon, alt: Math.max(1, c.alt), node: h && h.kind !== 'point' ? h.id : null, layers: 'all', mode: 'highway' }, o && o.base);
  }
  P.hyperjump = { version: '1', navigate: navigate, step: step, here: here, abort: function () { return stopJob(S.busy, 'user', true); },
    busy: function () { return !!S.busy; }, node: function () { return S.node; }, controls: ui, note: NOTE,
    _t: { durMs: durMs, peakM: peakM, coreSeconds: coreSeconds } };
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
  P.gridatlas = GA;
})();
