/* Explore Code page layer (theme/play.js). Vanilla, no dependencies, no external hosts.
   Added after build by theme/inject.py as one deferred script. With JS off the pages read exactly as built.
   Draws a plain navigation bar (home link, the mode slot that ide.js fills, a random-file jump on key r, and
   "Fly there" where a section names a coordinate system), links each section's live tool, folds the build notes
   and adds a role strip to the topic cards. Every fact shown comes from the page itself or theme/play-index.json,
   a digest of build_graph.json.
   No progress is kept and nothing counts visits: owner addenda 38 and 39 (6 December 2026) keep the product
   professional and neutral, with no badges, streaks, scores, rewards or prompts to return. Entries an earlier
   version left in localStorage under "ec-play:*" are removed on load.
   Contract with theme/ide.js (HOTBAR-36): the bar holds <div class="pl-modes" data-pl-slot="modes">; when the bar
   is ready, <html data-pl-hud="ready"> is set and document fires "pl:hud-ready" with detail {slot, hud}. */
(function () {
  'use strict';
  if (window.ExplorePlay) return;
  var doc = document, html = doc.documentElement;
  var me = doc.currentScript || doc.querySelector('script[data-ec-theme="play"]');
  var root = ((me && me.src) || '').replace(/theme\/play\.js(\?.*)?$/, '');
  var here = location.href.split('#')[0].split('?')[0];
  var rel = root && here.indexOf(root) === 0 ? here.slice(root.length) : '';
  if (rel === '') rel = 'index.html';
  var isApp = !!doc.querySelector('main#stage, canvas#cv, [data-pl-nohud]');

  /* ---------- remove what an earlier version stored; never throws ---------- */
  try {
    Object.keys(localStorage).forEach(function (k) { if (k.indexOf('ec-play:') === 0) localStorage.removeItem(k); });
  } catch (e) { /* private mode or no storage */ }

  function el(tag, attrs, kids) {
    var n = doc.createElement(tag);
    if (attrs) for (var k in attrs) {
      if (k === 'text') n.textContent = attrs[k];
      else if (k === 'cls') n.className = attrs[k];
      else if (k.slice(0, 2) === 'on') n.addEventListener(k.slice(2), attrs[k]);
      else n.setAttribute(k, attrs[k]);
    }
    (kids || []).forEach(function (c) { if (c != null) n.appendChild(typeof c === 'string' ? doc.createTextNode(c) : c); });
    return n;
  }
  function pad4(n) { return ('000' + n).slice(-4); }
  var T = '︎'; // text presentation for the symbol glyphs

  /* ---------- the build digest ---------- */
  var idxPromise = null;
  function index() {
    if (!idxPromise) {
      idxPromise = (root && window.fetch ? fetch(root + 'theme/play-index.json', { credentials: 'same-origin' })
        .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
        .then(prep) : Promise.reject(new Error('no index')));
      idxPromise.catch(function () { /* handled by callers */ });
    }
    return idxPromise;
  }
  function prep(d) {
    d.secUrl = {};
    d.sections.forEach(function (s) { d.secUrl[s[0]] = s[1]; });
    d.bySec = {};
    d.files.forEach(function (f) { (d.bySec[f[1]] = d.bySec[f[1]] || []).push(f); });
    return d;
  }
  // file row: [id, section, block, pattern, crs, published, role, lang, title, repo]
  function fileHref(d, f) { return root + (d.secUrl[f[1]] || ('s/' + pad4(f[1]) + '.html')) + '#f' + f[2]; }

  var api = window.ExplorePlay = { root: root, rel: rel, index: index, hud: null, slot: null };
  if (isApp) return;   // the visualiser and Drone View have their own bars and keys

  /* ---------- status line: plain facts only (a failed fetch), read out politely ---------- */
  var noteEl = null, noteT = 0;
  function note(text) {
    if (!noteEl) { noteEl = el('div', { cls: 'pl-note-line', role: 'status', 'aria-live': 'polite' }); doc.body.appendChild(noteEl); }
    noteEl.textContent = text;
    noteEl.classList.add('show');
    clearTimeout(noteT);
    noteT = setTimeout(function () { noteEl.classList.remove('show'); }, 4000);
  }

  /* ---------- navigation bar ---------- */
  var hud, slot, randomEl;
  function buildHud() {
    hud = el('div', { id: 'pl-hud', cls: 'pl-hud', role: 'navigation', 'aria-label': 'Explore Code' });
    hud.appendChild(el('a', { cls: 'pl-brand', href: root + 'index.html', 'aria-label': 'Explore Code home' }, [el('i', { 'aria-hidden': 'true' }), 'EXPLORE CODE']));
    slot = el('div', { cls: 'pl-modes', 'data-pl-slot': 'modes', role: 'group', 'aria-label': 'Mode' });
    hud.appendChild(slot);
    randomEl = el('button', { cls: 'pl-btn', type: 'button', id: 'pl-random', 'aria-label': 'Random file (key r)', title: 'Random file (r)', onclick: randomJump },
      [el('span', { cls: 'pl-ico', 'aria-hidden': 'true', text: '⇢' + T }), el('span', { cls: 'pl-label', text: 'Random file' }), el('kbd', { cls: 'pl-label', text: 'r' })]);
    hud.appendChild(randomEl);
    doc.body.insertBefore(hud, doc.body.firstChild);
    api.hud = hud; api.slot = slot;
    html.setAttribute('data-pl-hud', 'ready');
    try { doc.dispatchEvent(new CustomEvent('pl:hud-ready', { detail: { slot: slot, hud: hud } })); } catch (e) { /* old browser */ }
  }
  doc.addEventListener('keydown', function (e) {
    if (hud && hud.contains(doc.activeElement) && (e.key === 'ArrowRight' || e.key === 'ArrowLeft')) {
      var items = [].slice.call(hud.querySelectorAll('a,button')), i = items.indexOf(doc.activeElement);
      if (i >= 0) { e.preventDefault(); items[(i + (e.key === 'ArrowRight' ? 1 : items.length - 1)) % items.length].focus(); }
      return;
    }
    if (e.key === 'r' && !e.ctrlKey && !e.metaKey && !e.altKey && !e.shiftKey && !typing(e.target)) { e.preventDefault(); randomJump(); }
  });
  function typing(t) { return t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)); }

  /* ---------- random file ---------- */
  function randomJump() {
    index().then(function (d) {
      var f = d.files[Math.floor(Math.random() * d.files.length)];
      location.href = fileHref(d, f);
    }, function () { note('Random file needs the build digest (theme/play-index.json), which did not load here.'); });
  }

  /* ---------- page enhancements (DOM moves and additions only; built text stays) ---------- */
  function aboutFold() {
    var header = doc.querySelector('body > header');
    if (!header) return;
    var ks = [].slice.call(header.querySelectorAll(':scope > p.k'));
    var first = ks.filter(function (p) { return /^Cut \d{4}-/.test(p.textContent.trim()); })[0];
    if (!first) return;
    var det = el('details', { cls: 'pl-about' }, [el('summary', { text: 'About this build' })]);
    first.parentNode.insertBefore(det, first);
    var n = first;
    while (n && n.matches && n.matches('p.k')) { var nx = n.nextElementSibling; det.appendChild(n); n = nx; }
  }
  function cards(d) {
    if (!/^(index\.html)?$/.test(rel)) return;
    [].slice.call(doc.querySelectorAll('main > h2')).forEach(function (h) {
      var t = h.textContent.trim(), ul = h.nextElementSibling;
      while (ul && ul.tagName !== 'UL' && ul.tagName !== 'H2') ul = ul.nextElementSibling;
      if (!ul || ul.tagName !== 'UL') return;
      if (t !== 'Start with a topic' && t !== 'Core production engines') return;
      ul.classList.add('pl-cards');
      if (!d) return;
      [].slice.call(ul.children).forEach(function (li) {
        var a = li.querySelector('a'); if (!a) return;
        var m = /^topics\/([^.]+)\.html$/.exec(a.getAttribute('href') || '');
        if (!m) return;
        var tp = d.topics.filter(function (x) { return x[0] === m[1]; })[0];
        if (!tp) return;
        var tot = tp[3].reduce(function (a2, b) { return a2 + b; }, 0);
        if (!tot) return;
        var strip = el('span', { cls: 'pl-strip', 'aria-hidden': 'true' });
        tp[3].forEach(function (c, i) {
          if (!c) return;
          var r = d.roles[i];
          strip.appendChild(el('i', { style: 'width:' + (100 * c / tot).toFixed(2) + '%;background:' + r[2], title: r[1] + ': ' + c + ' files' }));
        });
        li.appendChild(strip);
      });
    });
  }
  function hostPath(u) { try { var x = new URL(u); return x.host + (x.pathname.length > 1 ? x.pathname : ''); } catch (e) { return u; } }
  function sectionPage(d, num) {
    var files = d.bySec[num] || [];
    var main = doc.querySelector('main');
    if (!main) return;
    // live tool link: the first published page among this section's files
    var live = files.filter(function (f) { return f[5] >= 0; })[0];
    if (live) {
      var u = d.urls[live[5]];
      main.insertBefore(el('a', { cls: 'pl-live', href: u, target: '_blank', rel: 'noopener' },
        [el('span', { 'aria-hidden': 'true', text: '▶' + T }), 'Open the live tool', el('small', { text: hostPath(u) })]), main.firstChild);
    }
    var crs = files.filter(function (f) { return f[4]; })[0];
    if (crs) {
      hud.appendChild(el('a', { cls: 'pl-btn pl-fly', 'data-pl-fly': '', 'data-file': String(crs[0]), href: root + 'pilot/?file=' + crs[0],
        title: 'A file here names a coordinate system (build data contracts)', 'aria-label': 'Fly there' },
        [el('span', { cls: 'pl-ico', 'aria-hidden': 'true', text: '✈' + T }), el('span', { cls: 'pl-label', text: 'Fly there' })]));
    }
    files.forEach(function (f) {
      var sec = doc.getElementById('f' + f[2]);
      if (!sec) return;
      var chips = [];
      if (f[5] >= 0) chips.push(el('a', { cls: 'pl-chip live', href: d.urls[f[5]], target: '_blank', rel: 'noopener' }, ['▶' + T + ' Open live']));
      if (f[4]) chips.push(el('a', { cls: 'pl-chip fly', href: root + 'pilot/?file=' + f[0], 'data-pl-fly': '', 'data-file': String(f[0]) }, ['✈' + T + ' Fly there']));
      if (chips.length) {
        var h2 = sec.querySelector('h2');
        var box = el('div', { cls: 'pl-chips' }, chips);
        if (h2 && h2.nextSibling) sec.insertBefore(box, h2.nextSibling); else sec.appendChild(box);
      }
    });
  }

  /* ---------- start ---------- */
  function start() {
    buildHud();
    aboutFold();
    var m = /^s\/(\d+)\.html$/.exec(rel);
    index().then(function (d) {
      cards(d);
      if (m) sectionPage(d, parseInt(m[1], 10));
    }, function () { cards(null); });
  }
  if (doc.readyState === 'loading') doc.addEventListener('DOMContentLoaded', start); else start();
})();
