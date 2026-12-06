/* Pilot module "graph" (Grid Highway lane GRAPH, SPANWISE-52): the transmission network graph behind the
   'network' route of gridatlas.navigate (via:'network') and the next/previous node "highway" hops.

   PILOT.graph = {
     nodes                 array of node records {id, nid, lat, lon, kv, name, kind:'substation'|'junction', unknownEnds,
                           conn:'inferred'|'unknown'}; empty until load() resolves. id: 's<N>' = GridAtlas
                           grid_substations:N, 'j<N>' = inferred junction. nid: gridatlas.navigate id (CONTRACT.md 3.3):
                           'sub:<GRIDNAV.slug(name)>-<kv>' ('~<N>' added where name and class clash in the release),
                           'sub:ga-<N>' when unnamed, 'pt:<lat>,<lon>' for junctions
     load(opts)            Promise<PILOT.graph>, memoised; opts.all (default true) also joins the substations that have
                           no inferred link from the streamed GridAtlas file (same URL and memo as pilot-grid.js, so
                           no second download), as conn:'unknown'
     get(id)               node record or null (id or nid)
     neighbours(id)        [{id, nid, node, kv, km, ways, voltageMatch}] sorted by km; null when the connection is
                           UNKNOWN (no link inferred: never "not connected"), for an unknown id, or before load.
                           Never [] (CONTRACT: [] would claim "known to have none")
     record(id)            CONTRACT 3.2 node record {id:nid, name, kind, kv, lat, lon, neighbours:[nid]|null, source}
     byId(nid), byName(q)  CONTRACT 3.1 resolve hooks (records; byName returns every equal name, else up to 10)
     nearest(lat, lon, o)  {node, km} (o.n > 1: array); o.graph: only nodes with inferred links; o.kv: minimum class
     hops(id)              the substations one Next away: walks through inferred junctions only and stops at the first
                           substation per branch; [{node, id, nid, km, kv (lowest), through:[junctions]}] or null (unknown)
     path(a, b, o)         shortest route by mapped line length: {ids, nodes, coords:[[lat,lon]...], km, hops, kv:[...]}
                           or null (graph.why says why). a/b: node id, node record or {lat, lon} (snapped to the
                           nearest graph node). o.kv: use only edges of at least this class (e.g. 275).
     find(q, n)            named nodes matched as typed (apostrophes dropped; each query word starts a word of the name),
                           ranked equal, equal without a trailing 'substation', prefix, then the rest; all 5,800 after the join
     nidFor(lat, lon, name) contract id of the GridAtlas substation at that point (within 1 m; name breaks ties), or
     nidFor(row)           by row.ix (GridAtlas feature index, as pilot-subfind.js rows carry); null until the full list
                           is joined (status.all 'ready'), and null when no or several substations match (never a guess)
     coverage()            {substations, connected, unconnected, all}: counts are null while unknown, never 0
     stats, caveat, credit, src, ready, why
   }
   Data: theme/pilot-graph.json (served as pilot/graph.json), DERIVED by /tmp/vk/hwy/GRAPH/build_graph.py from the
   GridAtlas atlas-v9 release (sha256 of every input recorded in its 'src' block): substations 33 kV+ as nodes, 400/275/132
   kV links inferred by snapping mapped line ends to substation points. Data © OpenStreetMap contributors (ODbL), via
   GridAtlas. An illustrative network model from public data: not live, not operational telemetry, not a connection
   study. Route coords join node points with straight segments; the drawn lines stay those of pilot-grid.js.
   Distances use PILOT.geo (R = 6378.137 km) when loaded, else the same formula here. No globals besides window.PILOT. */
(function () {
  'use strict';
  if (!window.PILOT) return;
  var P = window.PILOT;
  P.module('graph', { version: '1', owner: 'HWY-GRAPH' });

  var URL_GRAPH = 'graph.json';
  var REL = 'atlas/releases/202608300453-atlas-v9/data/', SUBS_FILE = 'grid_substations.geojson';
  var CAVEAT = 'Illustrative network model from public map data; not live; not a connection study. A missing link is unknown, never zero.';
  // graph.json (frozen, pinned by gridatlas#169) carries its own caveat; this line is always added to it
  var CAVEAT_66 = '66 kV links are not in this graph (no 66 kV line file was used): a 66 kV connection is unknown, not absent.';
  var NID_M = 1.0;   // nidFor match radius in metres (graph.json rounds points to 5 decimals, at most 0.7 m)
  var RAD = Math.PI / 180, R_KM = 6378.137, CELL = 10;   // 0.1 degree index cells

  function km(la1, lo1, la2, lo2) {
    if (P.geo && P.geo.distanceKm) return P.geo.distanceKm(lo1, la1, lo2, la2);
    var a = Math.sin((la2 - la1) * RAD / 2), b = Math.sin((lo2 - lo1) * RAD / 2);
    var h = a * a + Math.cos(la1 * RAD) * Math.cos(la2 * RAD) * b * b;
    return R_KM * 2 * Math.atan2(Math.sqrt(h), Math.sqrt(1 - h));
  }
  // same source rule as pilot-grid.js: GridAtlas release, ?ga= override only for same origin or localhost
  function gaBase() {
    var m = /[?&]ga=([^&#]+)/.exec(location.search);
    if (m) {
      try {
        var u = new URL(decodeURIComponent(m[1]), location.href);
        if (/^https?:$/.test(u.protocol) && (u.origin === location.origin || /^(localhost|127\.0\.0\.1)$/.test(u.hostname)))
          return u.href.replace(/\/?$/, '/');
      } catch (e) { /* ignore a bad override */ }
    }
    return ((P.data && P.data.GA) || 'https://gridatlas.globalgrid2050.com/') + REL;
  }
  function fetchJSON(url, o) {
    if (P.data && P.data.fetchJSON) return P.data.fetchJSON(url, o);   // honours ?offline=1 (never leaves this origin)
    return fetch(url).then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); });
  }

  var G = {
    nodes: [], ready: false, why: '', caveat: CAVEAT, credit: 'Data © OpenStreetMap contributors (ODbL), via GridAtlas atlas-v9',
    stats: null, src: null, status: { graph: 'off', all: 'off' }
  };
  var byId = {}, clash = {}, adj = [], idx = {}, ixMap = [], loadP = null, allP = null;

  function addIdx(i) { var n = G.nodes[i], k = Math.floor(n.lat * CELL) * 100000 + Math.floor(n.lon * CELL); (idx[k] = idx[k] || []).push(i); }
  function slug(s) { return String(s || '').toLowerCase().replace(/&/g, ' and ').replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 120); }   // = GRIDNAV.slug
  function nidOf(r) {
    if (r.kind === 'junction') return 'pt:' + r.lat.toFixed(5) + ',' + r.lon.toFixed(5);
    var n = r.id.slice(1), sl = slug(r.name);
    if (!sl) return 'sub:ga-' + n;
    return 'sub:' + sl + (r.kv ? '-' + r.kv : '') + (clash[n] ? '~' + n : '');
  }
  function addNode(rec) {
    var i = G.nodes.length; rec.i = i; rec.nid = nidOf(rec); rec.key = rec.name ? typedKey(rec.name) : ''; G.nodes.push(rec);
    byId[rec.id] = rec; if (!byId[rec.nid]) byId[rec.nid] = rec;
    adj[i] = adj[i] || []; addIdx(i); return rec;
  }

  function ingest(d) {
    if (!d || d.schema !== 'gridhighway.graph.v1' || !d.nodes || !d.edges) throw new Error('graph: unexpected schema');
    (d.id_clash || []).forEach(function (n) { clash[n] = 1; });
    d.nodes.forEach(function (r) {
      var j = r[0].charAt(0) === 'j';
      addNode({ id: r[0], lat: r[1], lon: r[2], kv: r[3], name: r[4] || null, unknownEnds: r[5] || 0,
                kind: j ? 'junction' : 'substation', conn: 'inferred' });
    });
    d.edges.forEach(function (e) {
      var a = G.nodes[e[0]], b = G.nodes[e[1]];
      if (!a || !b) return;
      var k = e[3] > 0 ? e[3] / 1000 : km(a.lat, a.lon, b.lat, b.lon);
      var m = { kv: e[2], km: k, ways: e[4], voltageMatch: e[5] !== 0 };
      adj[a.i].push({ to: b.i, kv: m.kv, km: m.km, ways: m.ways, voltageMatch: m.voltageMatch });
      adj[b.i].push({ to: a.i, kv: m.kv, km: m.km, ways: m.ways, voltageMatch: m.voltageMatch });
    });
    G.stats = d.stats || null; G.src = d.src || null; G.caveat = (d.caveat || CAVEAT) + ' ' + CAVEAT_66;
  }
  // = build_graph.py voltages()/cls_of(): highest mapped voltage -> class; NO mapped voltage -> null (unknown), never 33
  function clsOf(v) {
    var mx = 0; String(v == null ? '' : v).split(/[;,:]/).forEach(function (t) { var x = parseFloat(t); if (x > mx) mx = x; });
    return mx >= 350000 ? 400 : mx >= 200000 ? 275 : mx >= 100000 ? 132 : mx >= 50000 ? 66 : mx > 0 ? 33 : null;
  }
  function joinAll(gj) {
    var added = 0;
    (gj && gj.features || []).forEach(function (f, k) {
      var id = 's' + (String(f.id || '').split(':').pop() || k);
      if (byId[id]) { if (byId[id].kind === 'substation') ixMap[k] = byId[id]; return; }
      if (!f.geometry || f.geometry.type !== 'Point') return;
      var c = f.geometry.coordinates, p = f.properties || {};
      ixMap[k] = addNode({ id: id, lat: +c[1], lon: +c[0], kv: clsOf(p.voltage), name: (p.name && String(p.name).trim()) || null,
                unknownEnds: 0, kind: 'substation', conn: 'unknown' });
      added++;
    });
    return added;
  }

  G.load = function (o) {
    o = o || {};
    if (!loadP) {
      G.status.graph = 'loading';
      loadP = fetchJSON(URL_GRAPH, { cache: true, timeout: 30000 }).then(function (d) {
        ingest(d); G.ready = true; G.status.graph = 'ready';
        if (P.emit) P.emit('graph:ready', { nodes: G.nodes.length });
        return G;
      }, function (e) { G.status.graph = 'failed'; G.why = 'graph not loaded: ' + ((e && e.message) || e); loadP = null; throw e; });
    }
    if (o.all === false) return loadP;
    return loadP.then(function () {
      if (!allP) {
        G.status.all = 'loading';
        // offline (?offline=1): P.data.fetchJSON rejects cross-origin and the graph stays graph-only
        allP = fetchJSON(gaBase() + SUBS_FILE, { cache: true, timeout: 30000 }).then(function (gj) {
          var n = joinAll(gj); G.status.all = 'ready';
          if (P.emit) P.emit('graph:all', { added: n });
        }, function (e) { G.status.all = 'failed: ' + ((e && e.message) || e); allP = null; });
      }
      return allP.then(function () { return G; });
    });
  };

  G.get = function (id) { if (id && typeof id === 'object') id = id.id; return byId[id] || null; };
  G.neighbours = function (id) {
    var n = G.get(id); if (!n || !adj[n.i].length) return null;
    return adj[n.i].map(function (e) { var t = G.nodes[e.to]; return { id: t.id, nid: t.nid, node: t, kv: e.kv, km: e.km, ways: e.ways, voltageMatch: e.voltageMatch }; })
      .sort(function (a, b) { return a.km - b.km; });
  };
  G.neighbors = G.neighbours;

  G.nearest = function (lat, lon, o) {
    o = o || {}; lat = +lat; lon = +lon;
    if (!G.nodes.length || !isFinite(lat) || !isFinite(lon)) return o.n > 1 ? [] : null;
    var want = Math.max(1, o.n | 0), out = [], seen = {}, ca = Math.floor(lat * CELL), co = Math.floor(lon * CELL);
    function ok(n) { return (!o.graph || adj[n.i].length) && (!o.all || n.kind === 'substation') && (!o.kv || (n.kv || 0) >= o.kv); }
    function ring(r) {
      for (var a = ca - r; a <= ca + r; a++) for (var b = co - r; b <= co + r; b++) {
        if (Math.abs(a - ca) !== r && Math.abs(b - co) !== r) continue;
        var l = idx[a * 100000 + b]; if (!l) continue;
        for (var j = 0; j < l.length; j++) { var n = G.nodes[l[j]]; if (seen[n.i] || !ok(n)) continue; seen[n.i] = 1; out.push({ node: n, km: km(lat, lon, n.lat, n.lon) }); }
      }
    }
    // a ring r cells out is at least (r-1) cells = (r-1)*~5.5 km (lon at 60N) away; stop once that exceeds the n-th best
    for (var r = 0; r < 400; r++) {
      ring(r);
      if (out.length >= want) {
        out.sort(function (a, b) { return a.km - b.km; });
        if (out[want - 1].km < (r - 0) * 111.32 / CELL * Math.cos(Math.min(61, Math.abs(lat) + r / CELL) * RAD)) break;
      }
    }
    out.sort(function (a, b) { return a.km - b.km; });
    return o.n > 1 ? out.slice(0, want) : (out[0] || null);
  };

  function resolve(x, o) {
    if (x && typeof x === 'object' && !('id' in x) && isFinite(x.lat) && isFinite(x.lon)) {
      var hit = G.nearest(x.lat, x.lon, { graph: true, kv: o.kv }); return hit && hit.node;
    }
    return G.get(x);
  }
  // binary heap Dijkstra on mapped line length
  G.path = function (a, b, o) {
    o = o || {}; G.why = '';
    if (!G.ready) { G.why = 'graph not loaded'; return null; }
    var A = resolve(a, o), B = resolve(b, o);
    if (!A || !B) { G.why = 'unknown node ' + (!A ? a : b); return null; }
    if (A.i === B.i) return { ids: [A.id], nodes: [A], coords: [[A.lat, A.lon]], km: 0, hops: 0, kv: [] };
    var N = G.nodes.length, dist = new Float64Array(N), prev = new Int32Array(N), pkv = new Int32Array(N), done = new Uint8Array(N);
    for (var i = 0; i < N; i++) { dist[i] = Infinity; prev[i] = -1; }
    var H = [], hd = [];
    function push(v, d) { H.push(v); hd.push(d); var c = H.length - 1; while (c > 0) { var p = (c - 1) >> 1; if (hd[p] <= hd[c]) break; swap(c, p); c = p; } }
    function swap(x, y) { var t = H[x]; H[x] = H[y]; H[y] = t; t = hd[x]; hd[x] = hd[y]; hd[y] = t; }
    function pop() {
      var top = H[0], last = H.length - 1; swap(0, last); H.pop(); hd.pop();
      var c = 0; for (;;) { var l = 2 * c + 1, r = l + 1, m = c; if (l < H.length && hd[l] < hd[m]) m = l; if (r < H.length && hd[r] < hd[m]) m = r; if (m === c) break; swap(c, m); c = m; }
      return top;
    }
    dist[A.i] = 0; push(A.i, 0);
    while (H.length) {
      var u = pop(); if (done[u]) continue; done[u] = 1; if (u === B.i) break;
      var es = adj[u];
      for (var k = 0; k < es.length; k++) {
        var e = es[k]; if (o.kv && e.kv < o.kv) continue;
        var nd = dist[u] + e.km; if (nd < dist[e.to]) { dist[e.to] = nd; prev[e.to] = u; pkv[e.to] = e.kv; push(e.to, nd); }
      }
    }
    if (!isFinite(dist[B.i])) {
      G.why = (adj[A.i].length && adj[B.i].length) ? 'no inferred link between these parts of the network (unknown, not "none")'
        : 'connection unknown for ' + (adj[A.i].length ? B.id : A.id);
      return null;
    }
    var seq = [], kvs = []; for (var v = B.i; v !== -1; v = prev[v]) { seq.push(v); if (prev[v] !== -1) kvs.push(pkv[v]); }
    seq.reverse(); kvs.reverse();
    var nodes = seq.map(function (j) { return G.nodes[j]; });
    return { ids: nodes.map(function (n) { return n.id; }), nodes: nodes, coords: nodes.map(function (n) { return [n.lat, n.lon]; }),
             km: dist[B.i], hops: seq.length - 1, kv: kvs };
  };

  // ---- hops (B01, review R1 item 1): the substations one Next away. From a node, walk outward through inferred
  // junctions only (Dijkstra on mapped line length) and stop at the first substation on every branch. Returns
  // [{node, id, nid, km (summed), kv (lowest class on the way), through:[junction nodes in order]}] sorted by km, or
  // null when the onward connection is unknown (no inferred link, or every branch ends at a junction). Never [].
  // record() and neighbours() are unchanged, so the contract record and pilot-graph.json stay as they are.
  G.hops = function (id) {
    var A = G.get(id); if (!A || !adj[A.i] || !adj[A.i].length) return null;
    var dist = {}, prev = {}, minKv = {}, done = {}, H = [], out = [];
    dist[A.i] = 0; minKv[A.i] = Infinity; H.push([0, A.i]);
    while (H.length) {
      var bi = 0; for (var q = 1; q < H.length; q++) if (H[q][0] < H[bi][0]) bi = q;   // small frontier: linear pick
      var top = H.splice(bi, 1)[0], u = top[1];
      if (done[u]) continue; done[u] = 1;
      var nu = G.nodes[u];
      if (u !== A.i && nu.kind === 'substation') {   // first substation on this branch: a hop, do not walk past it
        var thr = []; for (var v = prev[u]; v != null && v !== A.i; v = prev[v]) thr.push(G.nodes[v]);
        thr.reverse();
        out.push({ node: nu, id: nu.id, nid: nu.nid, km: dist[u], kv: isFinite(minKv[u]) ? minKv[u] : null, through: thr });
        continue;
      }
      if (u !== A.i && nu.kind !== 'junction') continue;
      var es = adj[u];
      for (var k = 0; k < es.length; k++) {
        var e = es[k]; if (e.to === A.i || done[e.to]) continue;
        var nd = dist[u] + e.km;
        if (dist[e.to] == null || nd < dist[e.to]) {
          dist[e.to] = nd; prev[e.to] = u; minKv[e.to] = Math.min(minKv[u], e.kv || Infinity); H.push([nd, e.to]);
        }
      }
    }
    out.sort(function (a, b) { return a.km - b.km || (a.id < b.id ? -1 : 1); });
    return out.length ? out : null;
  };

  // Names as people type them on a phone (review R1 item 2): apostrophes dropped (St John's -> st johns), every other
  // punctuation run is a word break, and each query word must START a word of the name, in any order.
  // Rank: 0 key equal, 1 equal once a trailing "substation" is dropped (from either side), 2 key starts with the query,
  // 3 every word matched elsewhere; then connected first, higher class, shorter name (the earlier order).
  function typedKey(s) { return slug(String(s == null ? '' : s).replace(/['\u2019\u2018`]/g, '')).replace(/-/g, ' '); }
  function bare(k) { return k.replace(/(^| )substation$/, '').trim(); }
  function ranked(q) {
    var k = typedKey(q); if (!k) return [];
    var words = k.split(' '), kb = bare(k), out = [];
    G.nodes.forEach(function (x) {
      if (!x.name) return;
      var key = x.key || '', kw = key.split(' ');
      for (var i = 0; i < words.length; i++) {
        var w = words[i], hit = false;
        for (var j = 0; j < kw.length; j++) if (kw[j].indexOf(w) === 0) { hit = true; break; }
        if (!hit) return;
      }
      var r = key === k ? 0 : (kb && bare(key) === kb) ? 1 : key.indexOf(k) === 0 ? 2 : 3;
      out.push({ n: x, r: r });
    });
    out.sort(function (a, b) {
      return a.r - b.r || (adj[b.n.i].length ? 1 : 0) - (adj[a.n.i].length ? 1 : 0) || (b.n.kv || 0) - (a.n.kv || 0) || a.n.name.length - b.n.name.length || a.n.i - b.n.i;
    });
    return out;
  }
  G.typedKey = typedKey;
  G.find = function (q, n) { return ranked(q).slice(0, n || 10).map(function (h) { return h.n; }); };

  G.record = function (id) {
    var n = G.get(id); if (!n) return null;
    var nb = G.neighbours(n);
    return { id: n.nid, name: n.name, kind: n.kind === 'junction' ? 'point' : 'substation', kv: n.kv || null, lat: n.lat, lon: n.lon,
             neighbours: nb ? nb.map(function (x) { return x.nid; }) : null,
             source: n.kind === 'junction' ? 'Inferred line junction from OpenStreetMap lines via GridAtlas atlas-v9 (illustrative)'
               : 'OpenStreetMap via GridAtlas atlas-v9; links inferred (illustrative, not live)',
             graphId: n.id, unknownEnds: n.unknownEnds };
  };
  // ---- nidFor: SUBS / subfind rows (osm-sub:lat,lon) -> contract ids. Lead decision 2; WP21 and WP12 call it.
  function nameKey(s) { s = String(s == null ? '' : s).trim(); return /unnamed/i.test(s) ? '' : slug(s); }
  G.nidFor = function (lat, lon, name) {
    var row = null;
    if (lat && typeof lat === 'object') { row = lat; lat = row.lat; lon = row.lon; name = row.name; }
    if (G.status.all !== 'ready') return null;
    var hasLL = lat != null && lon != null && lat !== '' && lon !== '' && isFinite(lat) && isFinite(lon);
    lat = +lat; lon = +lon;
    var ix = row ? (row.ix != null ? row.ix : row.index) : null;
    if (ix != null && ix !== '' && isFinite(ix) && ixMap[+ix]) {
      var n = ixMap[+ix];
      if (!hasLL || km(lat, lon, n.lat, n.lon) * 1000 <= NID_M) return n.nid;
    }
    if (!hasLL) return null;
    var ca = Math.floor(lat * CELL), co = Math.floor(lon * CELL), hits = [];
    for (var a = ca - 1; a <= ca + 1; a++) for (var b = co - 1; b <= co + 1; b++) {
      var l = idx[a * 100000 + b]; if (!l) continue;
      for (var j = 0; j < l.length; j++) { var m = G.nodes[l[j]]; if (m.kind === 'substation' && km(lat, lon, m.lat, m.lon) * 1000 <= NID_M) hits.push(m); }
    }
    // several sites at one point (24 co-located pairs in atlas-v9): only a given name may choose; no name = unknown
    if (hits.length > 1) { if (name == null) return null; var want = nameKey(name); hits = hits.filter(function (m) { return nameKey(m.name) === want; }); }
    return hits.length === 1 ? hits[0].nid : null;
  };
  G.coverage = function () {
    var conn = G.ready && G.stats && isFinite(G.stats.substations_connected) ? G.stats.substations_connected : null;
    var all = String(G.status.all || 'off'), st = all.indexOf('failed') === 0 ? 'failed' : all;
    var subs = null;
    if (st === 'ready') { subs = 0; for (var i = 0; i < G.nodes.length; i++) if (G.nodes[i].kind === 'substation') subs++; }
    return { substations: subs, connected: conn, unconnected: subs != null && conn != null ? subs - conn : null, all: st };
  };
  G.byId = function (nid) { return G.ready ? G.record(nid) : null; };
  // byName: names equal under rank 0 or 1 win outright: one such hit resolves ("Kemsley" -> "Kemsley Substation"),
  // several stay AMBIGUOUS with all of them (a name shared by several sites is true ambiguity). Otherwise up to 10.
  G.byName = function (q) {
    var h = ranked(q), eq = h.filter(function (x) { return x.r <= 1; });
    return (eq.length ? eq : h.slice(0, 10)).map(function (x) { return G.record(x.n); });
  };

  P.graph = G;
})();
