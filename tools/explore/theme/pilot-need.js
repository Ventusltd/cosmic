/* Pilot module "need" (B14, INDEX 52: the first-load limit stays): load a module when it is first needed, not before
   the first picture.

   The page names such a module in its head, once, with the moment it is first needed:
       <meta name="pilot-lazy" content="pilot-pylons.js below 5000">
   (inject.py adds data-js="pilot-pylons.js?v=<hash>" and, when the module has a style sheet, data-css="...", so the
   phone fetches the same versioned file the offline pack keeps.) Moments:
       below <m>   the first frame with the camera less than <m> metres above the ground
       above <m>   the first frame with the camera more than <m> metres above the ground
       after <ms>  the first frame <ms> milliseconds after PILOT.ready (code no first picture needs)
   A module that is already on the page (a plain script tag, as A2's harness and older pages have it) is never fetched
   twice: need() finds its tag and answers at once.

   This file loads right after pilot-budget.js, before every other module (inject.py's order).
   Identical once loaded: the module's own code runs unchanged, after the core and every first-paint module, exactly
   as a late script tag would. The core's 'arrive' event is the one thing a late module could have missed: the last
   one is handed once to the 'arrive' listeners the module registers while its own script runs (document.currentScript
   tells them apart), as if it had been there when the camera arrived. Nothing else is replayed.

   API (PILOT.need):
       PILOT.need(name)      fetch it now if not yet asked; a promise of true (loaded) or false (failed or offline)
       PILOT.need.list()     [{ name, js, css, when, state }]   state: waiting, loading, loaded, present, failed
       PILOT.need.urls()     the files of every listed module (for the offline pack: it keeps them too)
   With ?offline=1 the module is still fetched: it is the page's own file, not data (the offline pack keeps it).
   A failed fetch is asked again at the next moment it is needed, at most 3 times, 5 s apart. No button, no text on
   screen, no library. Licence: Apache-2.0 (as the theme). */
(function () {
  'use strict';
  var W = window, D = document, P = W.PILOT;
  if (!P) return;
  P.module('need', { version: '1', owner: 'B14' });

  var TRIES = 3, RETRY_MS = 5000, STICKY = ['arrive'];
  var mods = {}, order = [], last = {}, watching = null, readyAt = -1;
  function clock() { return W.performance ? W.performance.now() : Date.now(); }
  if (P.ready) P.ready(function () { readyAt = clock(); });

  // the last payload of each sticky event, from the start (this module loads before any flight)
  STICKY.forEach(function (n) { P.on(n, function (d) { last[n] = { d: d }; }); });
  // listeners a lazy module registers while its own script runs
  var on0 = P.on;
  P.on = function (n, fn) {
    var off = on0.apply(P, arguments);
    var cs = D.currentScript;
    if (cs && STICKY.indexOf(n) >= 0) order.forEach(function (k) { var e = mods[k]; if (e.el === cs && e.got) e.got.push([n, fn]); });
    return off;
  };

  function base(u) { return String(u || '').split('?')[0].split('#')[0].replace(/^.*\//, ''); }
  function onPage(js) {
    var s = D.querySelectorAll('script[src]');
    for (var i = 0; i < s.length; i++) if (s[i] !== (mods[js] && mods[js].el) && base(s[i].getAttribute('src')) === js) return true;
    return false;
  }
  function parse(meta) {
    var c = String(meta.getAttribute('content') || '').trim().split(/\s+/), js = c[0] || '';
    var m = /^pilot-([a-z0-9]+)\.js$/.exec(js); if (!m) return null;
    var when = null;
    if ((c[1] === 'below' || c[1] === 'above' || c[1] === 'after') && isFinite(+c[2]) && +c[2] > 0) when = { dir: c[1], m: +c[2] };
    return { name: m[1], file: js, js: meta.getAttribute('data-js') || js, css: meta.getAttribute('data-css') || '', when: when,
             sri: meta.getAttribute('data-integrity') || '', csri: meta.getAttribute('data-css-integrity') || '',   // GV1's seal: checked by the browser
             state: onPage(js) ? 'present' : 'waiting', tries: 0, next: 0, el: null, p: null };
  }
  Array.prototype.forEach.call(D.querySelectorAll('meta[name="pilot-lazy"]'), function (meta) {
    var e = parse(meta); if (!e || mods[e.name]) return;
    mods[e.name] = e; order.push(e.name);
  });

  function settle(e, ok) {
    e.state = ok ? 'loaded' : 'failed';
    var got = e.got || []; e.got = null;
    if (ok) got.forEach(function (x) { if (last[x[0]]) { try { x[1](last[x[0]].d); } catch (err) { try { console.warn('PILOT need ' + e.name + ': ' + (err && err.message || err)); } catch (y) {} } } });
    if (!ok) { e.next = (W.performance ? W.performance.now() : Date.now()) + RETRY_MS; try { console.warn('PILOT need: ' + e.file + ' did not load'); } catch (y) {} }
    P.emit('need', { name: e.name, state: e.state });
    var r = e.res; e.res = null; e.p = null;
    if (r) r(ok);
  }
  function load(e) {
    if (e.state === 'present' || e.state === 'loaded') return Promise.resolve(true);
    if (e.p) return e.p;
    if (onPage(e.file)) { e.state = 'present'; return Promise.resolve(true); }
    e.tries++; e.state = 'loading';
    e.p = new Promise(function (res) { e.res = res; });
    if (e.css) {
      var l = D.createElement('link'); l.setAttribute('rel', 'stylesheet'); if (e.csri) l.setAttribute('integrity', e.csri); l.setAttribute('href', e.css); D.head.appendChild(l);
    }
    var s = e.el = D.createElement('script');
    if (e.sri) s.setAttribute('integrity', e.sri);   // a sealed generation (GV1): the browser refuses a changed file, as for every tagged script
    s.setAttribute('src', e.js);
    e.got = [];
    s.addEventListener('load', function () { settle(e, true); });
    s.addEventListener('error', function () { if (s.parentNode) s.parentNode.removeChild(s); e.el = null; settle(e, false); });
    D.body.appendChild(s);
    return e.p;
  }

  function need(name) {
    var e = mods[String(name)];
    if (!e) return Promise.resolve(!!(P[name] || (P.modules && P.modules().some(function (m) { return m.name === name; }))));
    return load(e);
  }
  need.list = function () { return order.map(function (n) { var e = mods[n]; return { name: n, js: e.js, css: e.css, when: e.when ? e.when.dir + ' ' + e.when.m : 'asked', state: e.state }; }); };
  need.urls = function () { var out = []; order.forEach(function (n) { out.push(mods[n].js); if (mods[n].css) out.push(mods[n].css); }); return out; };
  P.need = need;

  // the moments: checked once a frame while any module waits for one
  function due(e, agl, now) {
    if (!e.when || e.p || e.state === 'present' || e.state === 'loaded') return false;
    if (e.state === 'failed' && (e.tries >= TRIES || now < e.next)) return false;
    if (e.when.dir === 'after') return readyAt >= 0 && now - readyAt >= e.when.m;
    return e.when.dir === 'below' ? agl < e.when.m : agl > e.when.m;
  }
  function tick() {
    var c = P.camLL ? P.camLL() : null, agl = c && isFinite(c.agl) ? c.agl : NaN, now = W.performance ? W.performance.now() : Date.now(), left = 0;
    order.forEach(function (n) {
      var e = mods[n];
      if ((isFinite(agl) || (e.when && e.when.dir === 'after')) && due(e, agl, now)) load(e);
      if (e.when && e.state !== 'present' && e.state !== 'loaded' && !(e.state === 'failed' && e.tries >= TRIES)) left++;
    });
    if (!left && watching) { watching(); watching = null; }
  }
  if (order.some(function (n) { return mods[n].when && mods[n].state === 'waiting'; })) watching = P.onFrame(tick);
})();
