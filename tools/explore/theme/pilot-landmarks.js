/* Drone View: LANDMARKS (Grid Highway lane ARRIVALS, ARR-1, package WP16). The super checkpoints of owner addendum 3.

   Rule (named constants below; build_landmarks.py mirrors it exactly and the tests compare the two in node):
     REPD status 'operational' AND (solar or solar_roof with capacity strictly above 48 MW
                                   OR battery storage (bess) strictly above 100 MW).
     A blank, missing or non-numeric capacity is never a landmark (unknown is never assumed). A record without a usable
     latitude/longitude cannot be marked and is left out.
   Data: a 30-record seed (pilot-landmarks.json, published as pilot/landmarks.json, built by build_landmarks.py from the
   GridAtlas REPD browser registry, generation 202611132345, sha256 recorded in the file). When pilot-repd.js has loaded
   the live register (event repd:ready) the rule is run again on it and the result replaces the seed. This module never
   starts the 9 MB register download itself; the seed keeps landmarks working with REPD down or offline.
   Sites: records within 50 m are one site (Cleve Hill: solar 6502 and battery 7856). Tour order: south to north by
   latitude, then west to east, then REPD ref; fixed and the same in the seed, the live list and the GO list.

   Pure part (node runs the same rule as the browser, through module.exports): select(records), sites(records), tourOrder(sites),
   footprint(record), isLandmark(r), capacity(r), THRESHOLDS. In node: module.exports. In the page: PILOT.landmarks.rule.

   Runtime (needs window.PILOT):
   - Beacon layer 'landmarks' (wide, order 95): a gold diamond on a stalk, filled by technology colour, at every level
     of detail. Obeys PILOT.budget.caps(v): during a jump the plain glyph only (no glow, no label, no pulse); the glow
     follows caps.glow; the pulse only when not jumping and not reduced motion. pick returns a card for the site.
   - GO > Landmarks: a section injected after the sheet's "Go to" group (no edit of pilot-sheet.js): Previous and Next
     (44 px), the current stop, and a <details> list of every site in tour order. Keys { and } (the core holds [ and ]).
   - Jump: window.gridatlas.navigate('repd:<ref>', {speed:'hyper', source:'landmark'}) when a repd: resolver is
     registered (P.gridatlas.resolver, HYPERJUMP); otherwise the contract record object is passed. Plain PILOT.flyTo when
     the navigate API is absent. Emits landmark:select {site} before the jump and landmark:arrive {site, record} on
     arrival (both on the PILOT bus and as window CustomEvents 'landmark:select' / 'landmark:arrive'). Framing, the
     satellite switch and the card belong to ARR-2 (pilot-landmarkview.js).
   - API: PILOT.landmarks = {list(), sites(), byRef(ref), next(), prev(), go(ref), source(), current(), thresholds, rule,
     ready, stats()}.
   Honesty: illustrative public data, not live; footprints are estimates from capacity, never a site boundary.
   Geodesy: R = 6378.137 km. No globals besides window.PILOT. Licence: as the theme (Apache-2.0). */
(function () {
  'use strict';
  // House form (test_pilot_static.py, test_module_shell_follows_contract): one IIFE, no globals but window.PILOT, and
  // nothing done when window.PILOT is missing. Wrapper by A1 for train 4; WP16's rule and runtime below are unchanged
  // (the rule keeps its two-space indent so the change is the wrapper alone). Node gets the rule through module.exports.
  var root = typeof window !== 'undefined' ? window : null;
  var rule = factory();
  if (typeof module === 'object' && module && module.exports) module.exports = rule;
  if (!root || !root.document || !root.PILOT) return;
  runtime(root, rule);

  // ===================================================================== runtime (browser only)
  function runtime(W, R) {
    var P = W.PILOT, D = W.document;
    if (P.landmarks) return;
    P.module('landmarks', { version: '1', owner: 'WP16' });

    var SEED_URLS = ['landmarks.json', 'pilot-landmarks.json'];
    var GOLD = '#ffd34d', EDGE = 'rgba(10,8,0,.85)';
    var TECH = { solar: ['Solar', '#ffc21a'], solar_roof: ['Solar (roof)', '#ffe27a'], bess: ['Battery storage', '#b06cff'] };
    var CREDIT0 = 'Landmarks: Renewable Energy Planning Database (DESNZ), via GridAtlas. Contains public sector information licensed under the Open Government Licence v3.0';
    var NOTE = 'Illustrative public data; not live; not a connection study.';
    var RULE_TXT = 'Operational REPD projects: solar over ' + R.THRESHOLDS.solar_mw_gt + ' MW, battery storage over ' +
      R.THRESHOLDS.bess_mw_gt + ' MW. A project with unknown capacity is never a landmark.';
    var REDUCED = !!(W.matchMedia && W.matchMedia('(prefers-reduced-motion: reduce)').matches);

    var S = { recs: [], sites: [], src: 'none', seedMeta: null, label: '', cur: -1, resolver: false, err: '',
              drawn: [], stats: { frames: 0, lod: null, jump: false, glow: false, pulse: false, labels: 0, drawn: 0 } };

    function techOf(t) { return TECH[t] || ['Other', '#d0d0d0']; }
    function fmtMW(m) { return m == null ? 'capacity unknown' : (m >= 100 ? Math.round(m) : (+m.toFixed(1))) + ' MW'; }
    function siteLine(s) { return s.records.map(function (r) { return techOf(r.technology)[0] + ' ' + fmtMW(R.capacity(r)); }).join(' + '); }

    // ------------------------------------------------------------ data: seed, then the live register
    function adopt(records, src, label) {
      var curId = S.cur >= 0 && S.sites[S.cur] ? S.sites[S.cur].id : null;
      S.recs = R.select(records); S.sites = R.tourOrder(R.sites(S.recs)); S.src = src; S.label = label || '';
      S.cur = -1;
      if (curId) for (var i = 0; i < S.sites.length; i++) if (S.sites[i].id === curId || S.sites[i].refs.indexOf(curId.slice(5)) >= 0) S.cur = i;
      ui.render();
      P.emit('landmarks:source', { source: src, records: S.recs.length, sites: S.sites.length, label: S.label });
    }
    function getJSON(u) {
      return W.fetch(u, { cache: 'no-cache' }).then(function (r) { if (!r.ok) throw new Error(u + ' HTTP ' + r.status); return r.json(); });
    }
    function loadSeed(i) {
      i = i || 0;
      if (i >= SEED_URLS.length) return Promise.reject(new Error('landmark seed not found'));
      return getJSON(SEED_URLS[i]).catch(function () { return loadSeed(i + 1); });
    }
    var ready = loadSeed().then(function (doc) {
      if (!doc || doc.schema !== 'pilot.landmarks.v1' || !Array.isArray(doc.records)) throw new Error('landmark seed schema mismatch');
      S.seedMeta = { extract: doc.extract_label, sha256: doc.source_sha256, built: doc.built, source: doc.source, thresholds: doc.thresholds };
      if (S.src !== 'live') adopt(doc.records, 'seed', doc.extract_label);
      return S.src;
    }).catch(function (e) {
      S.err = String(e && e.message || e);
      if (S.src !== 'live') { S.src = 'none'; ui.render(); }
      return S.src;
    });
    function repdApi() { var l = P.layer && P.layer('repd'); return l && l._api && l._api.count ? l._api : null; }
    function fromLive() {
      var a = repdApi(); if (!a || (a.state && a.state() !== 'ready')) return false;
      var n = a.count(); if (!(n > 0)) return false;
      var all = new Array(n); for (var i = 0; i < n; i++) all[i] = a.rec(i);
      var l = P.layer('repd');
      adopt(all, 'live', (l && l.credit ? String(l.credit).split(',')[0].replace(/^REPD sites:\s*/, '') : 'REPD register') + ' (loaded now)');
      return true;
    }
    P.on('repd:ready', function () { try { fromLive(); } catch (e) { S.err = String(e && e.message || e); } });

    // ------------------------------------------------------------ beacon layer
    function caps(v) { try { return P.budget && P.budget.caps ? P.budget.caps(v) : null; } catch (e) { return null; } }
    function jumping(c) { return !!(c && c.jump) || !!(P.budget && P.budget.jumping && P.budget.jumping()); }
    function diamond(g, x, y, s) { g.beginPath(); g.moveTo(x, y - s); g.lineTo(x + s, y); g.lineTo(x, y + s); g.lineTo(x - s, y); g.closePath(); }
    function draw(g, v, now) {
      S.drawn = [];
      var st = S.stats; st.frames++; st.lod = v.lod; st.drawn = 0; st.labels = 0;
      if (!S.sites.length) return;
      var c = caps(v), jump = jumping(c), glow = !jump && (!c || c.glow !== false), pulse = !jump && !v.reduced && !REDUCED;
      st.jump = jump; st.glow = glow; st.pulse = pulse;
      var lod = v.lod || 0, stalk = lod >= 4 ? 14 : lod >= 2 ? 20 : 28, sz = lod >= 4 ? 6 : 8, max = c && c.nodes ? c.nodes : 1e9;
      var t = (now || 0) / 1000;
      g.save(); g.lineJoin = 'round';
      for (var i = 0; i < S.sites.length && S.drawn.length < max; i++) {
        var s = S.sites[i], p = v.project(s.lat, s.lon, null);
        if (!p || p.x < -40 || p.x > v.w + 40 || p.y < -60 || p.y > v.h + 40) continue;
        var on = i === S.cur, k = on ? 1.3 : 1, h = stalk * k, r = sz * k, x = p.x, y = p.y - h - r;
        // stalk and foot
        g.strokeStyle = EDGE; g.lineWidth = 3; g.beginPath(); g.moveTo(p.x, p.y); g.lineTo(x, y + r); g.stroke();
        g.strokeStyle = GOLD; g.lineWidth = 1.5; g.beginPath(); g.moveTo(p.x, p.y); g.lineTo(x, y + r); g.stroke();
        g.fillStyle = GOLD; g.beginPath(); g.arc(p.x, p.y, 2, 0, 6.2832); g.fill();
        if (glow) { g.fillStyle = 'rgba(255,211,77,.22)'; diamond(g, x, y, r + 5); g.fill(); }
        if (pulse) {
          var ph = (t * 0.8 + i * 0.137) % 1;
          g.strokeStyle = 'rgba(255,211,77,' + (0.55 * (1 - ph)).toFixed(3) + ')'; g.lineWidth = 1.5; diamond(g, x, y, r + 3 + ph * 9); g.stroke();
        }
        // body: technology fill (split left/right for a two-technology site), gold rim over a dark edge
        var techs = s.tech;
        g.fillStyle = techOf(techs[0])[1]; diamond(g, x, y, r); g.fill();
        if (techs.length > 1) {
          g.fillStyle = techOf(techs[1])[1]; g.beginPath(); g.moveTo(x, y - r); g.lineTo(x + r, y); g.lineTo(x, y + r); g.closePath(); g.fill();
        }
        g.strokeStyle = EDGE; g.lineWidth = 3.5; diamond(g, x, y, r); g.stroke();
        g.strokeStyle = GOLD; g.lineWidth = 2; diamond(g, x, y, r); g.stroke();
        if (!jump && P.label && P.label(s.name + ' · ' + siteLine(s), x, y, { pri: on ? 90 : 55, d: p.d, r: r + 2, max: 44, group: 'landmarks', key: 'lm:' + s.id, color: GOLD })) st.labels++;
        S.drawn.push({ i: i, x: x, y: y, fx: p.x, fy: p.y, r: r });
      }
      g.restore();
      st.drawn = S.drawn.length; layer._drawn = st.drawn;
    }
    function pick(sx, sy, v) {
      var best = null, bd = 1e9;
      for (var k = 0; k < S.drawn.length; k++) {
        var o = S.drawn[k], d = Math.min(Math.hypot(o.x - sx, o.y - sy), Math.hypot(o.fx - sx, o.fy - sy));
        if (d <= Math.max(22, o.r + 8) && d < bd) { bd = d; best = o; }
      }
      if (!best) return null;
      // Freeze fix (T01, train 4): a substation under the finger wins over a landmark that is only near it (a tap on
      // City Road at the whole country opened a solar farm 26.8 km away). On the landmark's own drawn diamond it keeps the tap.
      if (Math.hypot(best.x - sx, best.y - sy) > best.r + 2 && nearerSub(sx, sy, bd, v)) return null;
      var s = S.sites[best.i]; S.cur = best.i; ui.now();
      return cardOf(s);
    }
    function nearerSub(sx, sy, bd, v) {   // the substation layers the core asks after this one, each with its 22 px reach
      var lod = (v && v.lod) || 0, ids = lod >= 4 ? ['zoom-wide'] : ['grid-subs'];
      for (var j = 0; j < ids.length; j++) {
        var l = P.layer && P.layer(ids[j]), dr = l && l.visible !== false ? l._drawn : null;
        if (!dr || !dr.length) continue;
        for (var k = 0; k < dr.length; k++) {
          var d = Math.hypot(dr[k].x - sx, dr[k].y - sy);
          if (d <= 22 && d < bd) return true;
        }
      }
      return false;
    }
    function cardOf(s) {
      var E = P.esc, f = R.siteFootprint(s), rows = s.records.map(function (r) {
        return '<dl class="p-lm-card-rec">' +
          '<dt>Technology</dt><dd>' + E(r.repd_technology || techOf(r.technology)[0]) + '</dd>' +
          '<dt>Capacity</dt><dd>' + E(fmtMW(R.capacity(r))) + '</dd>' +
          '<dt>Status</dt><dd>' + E(r.status || 'unknown') + '</dd>' +
          '<dt>REPD operator or applicant (as published)</dt><dd>' + E(r.repd_operator_or_applicant || 'unknown') + '</dd>' +
          '<dt>REPD ref</dt><dd>' + E(r.repd_ref) + '</dd>' +
          '<dt>Record updated</dt><dd>' + E(r.source_record_updated || 'unknown') + '</dd></dl>';
      }).join('');
      return { title: s.name, cap: 'LANDMARK', lat: s.lat, lon: s.lon, id: s.id,
        html: rows + '<p class="p-lm-small">Footprint about ' + E(Math.round(f.radius_m)) + ' m across the centre is an estimate from capacity, not a site boundary.</p>' +
          '<p class="p-lm-small">' + E(NOTE) + '</p><p class="p-lm-small">' + E(credit()) + '</p>' +
          '<button type="button" class="p-lm-btn" data-p-lm-go="' + E(s.ref) + '">Fly to this landmark</button>' };
    }
    function credit() { return CREDIT0 + '. ' + (S.src === 'live' ? 'From the REPD register loaded now.' : 'Extract: ' + (S.label || 'unknown') + '.'); }
    var layer = { id: 'landmarks', title: 'Landmark projects (REPD)', order: 95, wide: true, credit: CREDIT0, draw: draw, pick: pick };
    layer = P.addLayer(layer) || layer;

    // ------------------------------------------------------------ navigate (resolver, select, arrive)
    function resolveRepd(id) {
      var ref = String(id == null ? '' : id).replace(/^repd:/, ''), s = byRef(ref), r = null, k;
      if (s) for (k = 0; k < s.records.length; k++) if (String(s.records[k].repd_ref) === ref) r = s.records[k];
      if (!r) { var a = repdApi(), i = a && a.byRef ? a.byRef(ref) : null; if (i != null) r = a.rec(i); }
      return r ? recordOf(r, s) : null;
    }
    function recordOf(r, s) {
      var la = s ? s.lat : +r.latitude, lo = s ? s.lon : +r.longitude;
      return { id: 'repd:' + r.repd_ref, name: String(r.name || ('REPD ' + r.repd_ref)), kind: 'repd', kv: null, lat: la, lon: lo, neighbours: null, source: 'landmark' };
    }
    function tryResolver() {
      if (S.resolver) return true;
      var GA = P.gridatlas || W.gridatlas;
      if (GA && typeof GA.resolver === 'function') {
        try { GA.resolver('repd', resolveRepd); S.resolver = true; } catch (e) { S.resolver = false; }
      }
      return S.resolver;
    }
    function emit(name, d) {
      P.emit(name, d);
      try { W.dispatchEvent(new W.CustomEvent(name, { detail: d })); } catch (e) { /* old browser */ }
    }
    function idxOf(x) {
      if (x == null) return -1;
      if (typeof x === 'number') return x >= 0 && x < S.sites.length ? x : -1;
      if (typeof x === 'object') x = x.id || x.ref;
      var ref = String(x).replace(/^repd:/, '');
      for (var i = 0; i < S.sites.length; i++) if (S.sites[i].refs.indexOf(ref) >= 0) return i;
      return -1;
    }
    function byRef(ref) { var i = idxOf(ref); return i < 0 ? null : S.sites[i]; }
    function go(x) {
      var i = idxOf(x), out;
      if (i < 0) { out = Promise.reject(new Error('not a landmark: ' + x)); out.catch(function () {}); return out; }
      var s = S.sites[i]; S.cur = i; ui.now();
      emit('landmark:select', { site: s });
      var GA = W.gridatlas && typeof W.gridatlas.navigate === 'function' ? W.gridatlas : null, p;
      if (GA) p = GA.navigate(tryResolver() ? s.id : recordOf(s.records[0], s), { speed: 'hyper', source: 'landmark' });
      else p = P.flyTo(s.lat, s.lon, { alt: 600, dist: 1500, label: s.name, source: 'landmark', id: s.id });
      out = Promise.resolve(p).then(function (rec) { emit('landmark:arrive', { site: s, record: rec || null }); return s; });
      out.catch(function () {});
      return out;
    }
    function step(d) {
      if (!S.sites.length) { P.note('Landmarks unknown here: the landmark list did not load.', 3000); return null; }
      var n = S.sites.length, i = S.cur < 0 ? (d > 0 ? 0 : n - 1) : ((S.cur + d) % n + n) % n;
      return go(i);
    }

    // ------------------------------------------------------------ GO > Landmarks (injected; the sheet keeps ownership)
    var ui = (function () {
      var sec = null, els = {};
      function make() {
        if (sec && D.contains(sec)) return sec;
        // after the Place tour, so that Go to and the Place tour stay on screen when GO opens on a phone (I1 R5, train 4)
        var anchor = D.querySelector('[aria-labelledby="p-sheet-h-places"]') || D.querySelector('[aria-labelledby="p-sheet-h-go"]');
        if (!anchor) return null;
        sec = D.createElement('section');
        sec.className = 'p-sheet-grp p-lm'; sec.setAttribute('data-p-sheet-cat', 'go'); sec.setAttribute('aria-labelledby', 'p-sheet-h-lm');
        sec.setAttribute('data-p-lm', '');
        sec.innerHTML = '<h3 class="p-sheet-h" id="p-sheet-h-lm">Landmarks</h3>' +
          '<div class="p-lm-nav"><button type="button" class="p-lm-btn" data-p-lm="prev" aria-label="Previous landmark">‹ Previous</button>' +
          '<button type="button" class="p-lm-btn" data-p-lm="next" aria-label="Next landmark">Next ›</button></div>' +
          '<p class="p-lm-now" data-p-lm-now aria-live="polite"></p>' +
          '<details class="p-lm-all"><summary class="p-lm-sum" data-p-lm-sum>All landmark sites</summary><ol class="p-lm-list" data-p-lm-list></ol></details>' +
          '<p class="p-lm-small" data-p-lm-rule></p><p class="p-lm-small" data-p-lm-src></p>';
        anchor.parentNode.insertBefore(sec, anchor.nextSibling);
        var home = sec.parentNode, cat = home && home.getAttribute && home.getAttribute('data-cat');
        if (cat && cat !== 'go') sec.style.display = 'none';
        els.now = sec.querySelector('[data-p-lm-now]'); els.list = sec.querySelector('[data-p-lm-list]');
        els.sum = sec.querySelector('[data-p-lm-sum]'); els.src = sec.querySelector('[data-p-lm-src]');
        sec.querySelector('[data-p-lm-rule]').textContent = RULE_TXT;
        sec.addEventListener('click', function (e) {
          var b = e.target && e.target.closest && e.target.closest('button'); if (!b) return;
          var a = b.getAttribute('data-p-lm'), ref = b.getAttribute('data-p-lm-ref');
          if (a === 'prev') step(-1); else if (a === 'next') step(1); else if (ref) go(ref);
        });
        render();
        return sec;
      }
      function now() {
        if (!els.now) return;
        var s = S.sites[S.cur];
        els.now.textContent = s ? (S.cur + 1) + ' of ' + S.sites.length + ': ' + s.name + ' (' + siteLine(s) + ')' : '';
        if (els.list) Array.prototype.forEach.call(els.list.querySelectorAll('button'), function (b, i) { if (i === S.cur) b.setAttribute('aria-current', 'true'); else b.removeAttribute('aria-current'); });
      }
      function render() {
        if (!sec) return;
        var E = P.esc;
        els.sum.textContent = S.sites.length ? 'All ' + S.sites.length + ' landmark sites, south to north' : 'Landmark list unknown (did not load)';
        els.list.innerHTML = S.sites.map(function (s) {
          return '<li><button type="button" class="p-lm-row" data-p-lm-ref="' + E(s.ref) + '"><span class="p-lm-dot" style="background:' + techOf(s.tech[0])[1] + '"></span>' +
            '<span class="p-lm-name">' + E(s.name) + '</span><small>' + E(siteLine(s)) + '</small></button></li>';
        }).join('');
        els.src.textContent = S.src === 'live' ? 'From the REPD register loaded now: ' + S.label + '. ' + NOTE
          : S.src === 'seed' ? 'From the REPD extract shipped with Drone View: ' + S.label + '. Replaced by the live register when it loads. ' + NOTE
          : 'Landmark list unknown: ' + (S.err || 'not loaded') + '.';
        sec.querySelectorAll('[data-p-lm="prev"],[data-p-lm="next"]').forEach(function (b) { b.disabled = !S.sites.length; });
        now();
      }
      return { make: make, render: function () { make(); render(); }, now: now };
    })();
    function mount() { ui.make(); tryResolver(); }
    mount();
    if (P.ready) P.ready(function () { setTimeout(mount, 0); });
    W.addEventListener('load', function () { setTimeout(mount, 0); });
    W.addEventListener('gridatlas:ready', tryResolver);
    if (D.addEventListener) D.addEventListener('click', function (e) {
      var b = e.target && e.target.closest && e.target.closest('[data-p-lm-go]'); if (!b) return;
      e.preventDefault(); go(b.getAttribute('data-p-lm-go'));
    });
    function bindKey(k, label, d, sel) {
      try { P.key(k, label, function () { step(d); }, { caps: k, el: sel, owner: 'landmarks' }); }
      catch (e) { try { console.warn('landmarks: key ' + k + ' not bound: ' + (e && e.message || e)); } catch (x) { /* none */ } }
    }
    if (P.key) { bindKey('{', 'previous landmark', -1, '[data-p-lm="prev"]'); bindKey('}', 'next landmark', 1, '[data-p-lm="next"]'); }

    P.landmarks = {
      version: '1', thresholds: R.THRESHOLDS, rule: R, ready: ready,
      list: function () { return S.recs.slice(); },
      sites: function () { return S.sites.slice(); },
      byRef: byRef, go: go,
      next: function () { return step(1); }, prev: function () { return step(-1); },
      current: function () { return S.cur < 0 ? null : { index: S.cur, site: S.sites[S.cur] }; },
      source: function () { return { source: S.src, label: S.label, seed: S.seedMeta, resolver: S.resolver, error: S.err || null }; },
      stats: function () { return JSON.parse(JSON.stringify(S.stats)); },
      card: function (ref) { var s = byRef(ref); return s ? cardOf(s) : null; },
      _resolve: resolveRepd
    };
  }

  function factory() {
  'use strict';
  // ===================================================================== pure part (no DOM)
  var THRESHOLDS = {
    solar_mw_gt: 48,            // solar (ground or roof): strictly above 48 MW
    bess_mw_gt: 100,            // battery storage: strictly above 100 MW
    status: 'operational',
    solar_technologies: ['solar', 'solar_roof'],
    bess_technologies: ['bess'],
    strict: true,
    blank_capacity: 'never a landmark',
    source: 'Owner addendum 3 (2026-12-06 15:08 Europe/London): landmark projects are REPD records with status operational, ' +
            'solar over 48 MW or battery storage over 100 MW; strictly greater; unknown capacity is not a landmark.',
    extract: 'Checked against REPD Q3 2026 (October 2026 extract, cleaned), DESNZ, GridAtlas registry generation 202611132345 ' +
             '(sha256 fdda9b6e4fd14cb234cdc7baaac9a6c0f45c5594179c2eaa4b58e874ac6d8f58, GridAtlas 98b5004c): 30 records, 29 sites.'
  };
  var SITE_MERGE_M = 50, R_M = 6378137, RAD = Math.PI / 180;
  var HA_PER_MW = { solar: 2.0, solar_roof: 2.0, bess: 0.025 };   // footprint estimate, never a boundary
  var NUM = /^\s*-?\d+(\.\d+)?\s*$/;

  function capacity(r) {
    var v = r ? r.capacity_mw : null;
    if (v == null || typeof v === 'boolean') return null;
    if (typeof v === 'number') return isFinite(v) ? v : null;
    if (typeof v === 'string' && NUM.test(v)) return +v;
    return null;
  }
  function coord(v) {
    if (v == null || typeof v === 'boolean' || v === '') return null;
    var f = typeof v === 'number' ? v : (typeof v === 'string' && /^\s*[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?\s*$/.test(v) ? +v : NaN);
    return isFinite(f) ? f : null;
  }
  function inList(x, a) { for (var i = 0; i < a.length; i++) if (a[i] === x) return true; return false; }
  function isLandmark(r) {
    if (!r || typeof r !== 'object' || String(r.status == null ? '' : r.status).trim().toLowerCase() !== THRESHOLDS.status) return false;
    var la = coord(r.latitude), lo = coord(r.longitude);
    if (la === null || lo === null || Math.abs(la) > 90 || Math.abs(lo) > 180) return false;
    var mw = capacity(r);
    if (mw === null) return false;
    return (inList(r.technology, THRESHOLDS.solar_technologies) && mw > THRESHOLDS.solar_mw_gt) ||
           (inList(r.technology, THRESHOLDS.bess_technologies) && mw > THRESHOLDS.bess_mw_gt);
  }
  function cmpTour(a, b) {   // south to north, then west to east, then REPD ref as text (same as build_landmarks.tour_key)
    var d = coord(a.latitude) - coord(b.latitude); if (d) return d < 0 ? -1 : 1;
    d = coord(a.longitude) - coord(b.longitude); if (d) return d < 0 ? -1 : 1;
    var x = String(a.repd_ref), y = String(b.repd_ref); return x < y ? -1 : x > y ? 1 : 0;
  }
  function select(records) {
    var out = [];
    for (var i = 0; i < (records ? records.length : 0); i++) if (isLandmark(records[i])) out.push(records[i]);
    return out.sort(cmpTour);
  }
  function distM(la1, lo1, la2, lo2) {
    var p1 = la1 * RAD, p2 = la2 * RAD, h = Math.pow(Math.sin((p2 - p1) / 2), 2) + Math.cos(p1) * Math.cos(p2) * Math.pow(Math.sin((lo2 - lo1) * RAD / 2), 2);
    return 2 * R_M * Math.asin(Math.min(1, Math.sqrt(h)));
  }
  function footprint(r) {
    var mw = capacity(r), k = HA_PER_MW[r && r.technology];
    if (mw === null || !k) return { ha: null, radius_m: null, estimate: true };
    var ha = mw * k; return { ha: ha, radius_m: Math.sqrt(ha * 10000 / Math.PI), estimate: true };
  }
  function siteFootprint(s) {
    var best = { ha: null, radius_m: 0, estimate: true };
    for (var i = 0; i < s.records.length; i++) { var f = footprint(s.records[i]); if (f.radius_m > best.radius_m) best = f; }
    return best;
  }
  // records (in tour order) -> sites; a record within 50 m of a site's first record joins it (build_landmarks.sites)
  function sites(records) {
    var groups = [], i, j;
    for (i = 0; i < records.length; i++) {
      var r = records[i], la = coord(r.latitude), lo = coord(r.longitude), hit = null;
      for (j = 0; j < groups.length && !hit; j++) {
        var f = groups[j][0];
        if (distM(coord(f.latitude), coord(f.longitude), la, lo) <= SITE_MERGE_M) hit = groups[j];
      }
      if (hit) hit.push(r); else groups.push([r]);
    }
    return groups.map(function (g) {
      var main = g[0], tech = [], refs = [];
      for (var k = 0; k < g.length; k++) {
        if ((capacity(g[k]) || 0) > (capacity(main) || 0)) main = g[k];
        if (tech.indexOf(g[k].technology) < 0) tech.push(g[k].technology);
        refs.push(String(g[k].repd_ref));
      }
      return { id: 'repd:' + main.repd_ref, ref: String(main.repd_ref), refs: refs, name: String(main.name || ('REPD ' + main.repd_ref)),
               lat: coord(main.latitude), lon: coord(main.longitude), tech: tech, records: g.slice() };
    });
  }
  function tourOrder(list) {
    return list.slice().sort(function (a, b) { return cmpTour({ latitude: a.lat, longitude: a.lon, repd_ref: a.ref }, { latitude: b.lat, longitude: b.lon, repd_ref: b.ref }); });
  }
  return { THRESHOLDS: THRESHOLDS, SITE_MERGE_M: SITE_MERGE_M, HA_PER_MW: HA_PER_MW, capacity: capacity, isLandmark: isLandmark,
           select: select, sites: sites, tourOrder: tourOrder, footprint: footprint, siteFootprint: siteFootprint, distM: distM };
  }
})();
