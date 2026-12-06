/* CROSSTEST minimal GridAtlas-contract harness (TWINFIX-31). Test scaffolding only; never shipped.
   Builds window.gridatlas (Grid Highway navigate contract v1, /tmp/vk/hwy/CONTRACT/CONTRACT.md) on top of the vendored
   pure core window.GRIDNAV, with the app hooks a GridAtlas page would supply:
     byId / byName  <- GridAtlas atlas-v9 grid_substations.geojson (OSM, ODbL) from GRIDNAV_CONFIG.dataBase
     postcode       <- api.postcodes.io (the parity test answers it from a fixture)
   No map: "arrival" is immediate under reduced motion, else waits GRIDNAV.flightDurationMs. Used only when the GATLAS
   preview page does not expose window.gridatlas itself. */
(function () {
  'use strict';
  var G = window.GRIDNAV, CFG = window.GRIDNAV_CONFIG || {};
  if (!G || (window.gridatlas && window.gridatlas.version === '1' && typeof window.gridatlas.navigate === 'function')) return;
  var NS = window.PILOT || null;                                    // when reused as a Drone View self-check shim
  var APP = NS ? 'pilot' : 'gridatlas';
  function dataBase() {
    var m = /[?&]ga=([^&#]+)/.exec(location.search);
    return m ? decodeURIComponent(m[1]).replace(/\/?$/, '/') : String(CFG.dataBase || '').replace(/\/?$/, '/');
  }
  function kvMax(v) { var best = null; String(v == null ? '' : v).split(/[;,:]/).forEach(function (t) { var x = parseFloat(t); if (x > 0 && (best === null || x > best)) best = x; }); return best === null ? null : Math.round(best / 1000); }
  var modelP = null;
  function model() {
    return modelP || (modelP = fetch(dataBase() + 'grid_substations.geojson').then(function (r) { if (!r.ok) throw new Error('substations ' + r.status); return r.json(); }).then(function (gj) {
      var list = [], bySlug = {};
      (gj.features || []).forEach(function (f) {
        if (!f || !f.geometry || f.geometry.type !== 'Point') return;
        var pr = f.properties || {}, c = f.geometry.coordinates, name = pr.name ? String(pr.name).trim() : '';
        if (!name) return;
        var s = G.slug(name); (bySlug[s] = bySlug[s] || []).push(list.length);
        list.push({ name: name, kind: 'substation', kv: kvMax(pr.voltage), lat: c[1], lon: c[0], neighbours: null,
                    source: 'OpenStreetMap contributors (ODbL) via GridAtlas atlas-v9', slug: s });
      });
      // CONTRACT 3.3: sub:<slug(name)>, plus -<kv> when the same site has several voltage levels
      Object.keys(bySlug).forEach(function (s) {
        var ix = bySlug[s];
        ix.forEach(function (i) { list[i].id = 'sub:' + s + (ix.length > 1 && list[i].kv ? '-' + list[i].kv : ''); });
      });
      var byId = {}; list.forEach(function (r) { if (!(r.id in byId)) byId[r.id] = r; });
      return { list: list, byId: byId };
    }));
  }
  var hooks = {
    byId: function (id) { return model().then(function (m) { return m.byId[id] || null; }); },
    byName: function (q) {
      q = String(q).toLowerCase();
      return model().then(function (m) {
        var exact = m.list.filter(function (r) { return r.name.toLowerCase() === q; });
        return exact.length ? exact : m.list.filter(function (r) { return r.name.toLowerCase().indexOf(q) >= 0; }).slice(0, 50);
      });
    },
    postcode: function (q) {
      return fetch('https://api.postcodes.io/postcodes/' + encodeURIComponent(q), { headers: { Accept: 'application/json' } }).then(function (r) {
        if (r.status === 404) return null;
        if (!r.ok) throw new Error('postcodes.io ' + r.status);
        return r.json().then(function (b) { var x = b && b.result; return x && isFinite(x.latitude) && x.latitude !== null ? { lat: x.latitude, lon: x.longitude, name: x.postcode } : null; });
      });
    }
  };
  var here = null, seq = 0, inflight = null, listeners = {};
  function emit(name, detail) {
    (listeners[name] || []).slice().forEach(function (fn) { try { fn(detail); } catch (e) { /* listener error */ } });
    try { window.dispatchEvent(new CustomEvent('gridatlas:' + name, { detail: detail })); } catch (e) { /* old engine */ }
  }
  function reduced() { try { return matchMedia('(prefers-reduced-motion: reduce)').matches; } catch (e) { return false; } }
  function navigate(target, opts) {
    opts = opts || {};
    return G.resolve(target, hooks).then(function (rec) {
      if (inflight) { inflight.abort('superseded'); }
      var my = ++seq, from = here || { lat: rec.lat, lon: rec.lon };
      var km = G.haversineKm(from, rec), speed = opts.speed || 'fast', via = opts.via === 'network' ? 'arc' : 'arc';
      var ms = G.flightDurationMs(km, speed, reduced());
      emit('navigate:start', { seq: my, target: target, record: rec, from: from, via: via, speed: speed, distanceKm: km, durationMs: ms, source: opts.source || 'api' });
      return new Promise(function (res, rej) {
        var t = setTimeout(function () {
          inflight = null; here = rec;
          var arrival = { via: via, speed: speed, distanceKm: km, durationMs: ms, at: new Date().toISOString() };
          if (opts.via === 'network') arrival.note = 'network path unknown';
          if (opts.updateUrl !== false) { try { history.replaceState(null, '', location.pathname + '?' + keepPrivate() + G.encodeParams({ lat: rec.lat, lon: rec.lon, zoom: 14, node: rec.id, layers: 'all', mode: 'highway' })); } catch (e) { /* sandboxed */ } }
          var out = Object.freeze(Object.assign({}, rec, { arrival: arrival }));
          emit('navigate:arrive', { seq: my, record: rec, arrival: arrival, source: opts.source || 'api' });
          res(out);
        }, Math.max(1, ms));
        inflight = { abort: function (reason) { clearTimeout(t); inflight = null; emit('navigate:abort', { seq: my, record: rec, reason: reason, at: here, source: opts.source || 'api' });
          rej(G.NavigateError('ABORTED', 'navigation ' + reason, { target: target })); } };
      });
    });
  }
  function keepPrivate() { var m = /[?&](ga=[^&#]+)/.exec(location.search); return m ? m[1] + '&' : ''; }
  var api = {
    version: '1', app: APP, core: G,
    navigate: navigate,
    here: function () { return here; },
    step: function () { return Promise.reject(G.NavigateError('UNKNOWN_TARGET', 'neighbours unknown in this harness model')); },
    handoff: function (opts) {
      opts = opts || {};
      var other = APP === 'pilot' ? 'gridatlas' : 'pilot';
      if (!here) return location.href;
      return G.handoffUrl(other, { lat: here.lat, lon: here.lon, zoom: 14, node: here.id, layers: 'all', mode: 'highway' }, opts.base);
    },
    on: function (n, fn) { (listeners[n] = listeners[n] || []).push(fn); },
    off: function (n, fn) { listeners[n] = (listeners[n] || []).filter(function (f) { return f !== fn; }); }
  };
  window.gridatlas = api; if (NS) NS.gridatlas = api;
  var p = G.decodeParams(location.search);
  if (p.node || p.lat !== null) {
    navigate(p.node || { lat: p.lat, lon: p.lon }, { source: 'handoff', speed: 'hyper' }).catch(function () {
      if (p.node && p.lat !== null) return navigate({ lat: p.lat, lon: p.lon }, { source: 'handoff', speed: 'hyper' });
    }).catch(function () { /* unknown: stay put */ });
  }
})();
