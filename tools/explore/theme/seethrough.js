/* seethrough.js: the See Through mode for Explore Code (PERISCOPE-64).
 * Opens the owner's live See Through app (https://ventusltd.github.io/kuiper-belt/see-through/) by its own deep links:
 *   a file that names a substation  ->  #sub=<name>&view=3d     (the name exactly as See Through holds it)
 *   a repository page               ->  #repo=<repos.tsv name>&view=kuiper
 * in a full-screen overlay with a close button, plus an "Open in new tab" link (the fallback when the frame struggles).
 * Data: <root>seethrough/index.json, written by theme/seethrough_index.py from See Through's own grid-data.js names
 * and each file's source line. Nothing is guessed: no index entry, no button.
 * Hooks (agreed through the Neural Link outbox): a button in HOTBAR-36's .ide-modes and .ide-head on section pages,
 * a button in ARCADE-36's [data-pl-slot=modes] HUD slot on repo pages, else a floating button of its own.
 * Every node added carries data-st; the page's own text and structure are never changed. */
(function () {
  'use strict';
  if (window.ExploreSeeThrough) return;
  var D = document;
  var me = D.currentScript || D.querySelector('script[src*="theme/seethrough.js"]');
  var src = me ? me.getAttribute('src') : '../theme/seethrough.js';
  var ROOT = src.replace(/theme\/seethrough\.js(?:\?.*)?$/, '');
  var API = window.ExploreSeeThrough = { root: ROOT, index: null, open: openSub, openRepo: openRepo, close: close };

  function el(tag, attrs, kids) {
    var e = D.createElement(tag);
    e.setAttribute('data-st', '');
    if (attrs) Object.keys(attrs).forEach(function (k) {
      var v = attrs[k];
      if (v == null) return;
      if (k === 'text') e.textContent = v;
      else if (k === 'on') Object.keys(v).forEach(function (ev) { e.addEventListener(ev, v[ev]); });
      else e.setAttribute(k, v);
    });
    (kids || []).forEach(function (c) { if (c != null) e.appendChild(typeof c === 'string' ? D.createTextNode(c) : c); });
    return e;
  }
  function ring() { var r = el('span', { class: 'st-ring', 'aria-hidden': 'true' }); return r; }
  function hashFor(fields) {
    return '#' + Object.keys(fields).map(function (k) { return k + '=' + encodeURIComponent(fields[k]); }).join('&');
  }

  var IDX = null, lastFocus = null, overlay = null, timer = 0;

  // ---------------------------------------------------------------- overlay
  function close() {
    if (!overlay) return;
    clearTimeout(timer);
    overlay.remove(); overlay = null;
    D.documentElement.classList.remove('st-open');
    D.removeEventListener('keydown', onKey, true);
    Array.prototype.forEach.call(D.querySelectorAll('.st-mode'), function (b) { b.setAttribute('aria-pressed', 'false'); });
    if (lastFocus && lastFocus.focus) try { lastFocus.focus(); } catch (e) {}
  }
  function onKey(e) {
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(); }
    else if (e.key === 'Tab' && overlay) {            // keep focus inside the dialog
      var f = overlay.querySelectorAll('button, a[href], iframe');
      if (!f.length) return;
      var first = f[0], last = f[f.length - 1];
      if (e.shiftKey && D.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && D.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  }
  function shell(nameText, whereNode, tabUrl) {
    close();
    lastFocus = D.activeElement;
    overlay = el('div', { class: 'st-overlay', role: 'dialog', 'aria-modal': 'true', 'aria-label': 'See Through: ' + nameText });
    var x = el('button', { type: 'button', class: 'st-x', title: 'Close See Through (Esc)', 'aria-label': 'Close See Through', on: { click: close } }, ['Close']);
    var hud = el('div', { class: 'st-hud' }, [
      ring(),
      el('div', { class: 'st-title' }, [el('span', { class: 'st-name', text: nameText }), whereNode]),
      tabUrl ? el('a', { class: 'st-tab', href: tabUrl, target: '_blank', rel: 'noopener', title: 'Open See Through in a new tab' }, ['New tab']) : null,
      x
    ]);
    overlay.appendChild(hud);
    D.body.appendChild(overlay);
    D.documentElement.classList.add('st-open');
    D.addEventListener('keydown', onKey, true);
    Array.prototype.forEach.call(D.querySelectorAll('.st-mode'), function (b) { b.setAttribute('aria-pressed', 'true'); });
    x.focus();
    return overlay;
  }
  function frame(url, label) {
    var note = el('div', { class: 'st-note', role: 'status' }, [el('p', { text: 'Opening See Through…' })]);
    var ifr = el('iframe', { src: url, title: label, allow: 'fullscreen; accelerometer; gyroscope', referrerpolicy: 'no-referrer-when-downgrade' });
    var box = el('div', { class: 'st-frame' }, [ifr, note]);
    ifr.addEventListener('load', function () { clearTimeout(timer); note.hidden = true; });
    timer = setTimeout(function () {             // the frame struggles: offer the new tab instead
      note.textContent = '';
      note.appendChild(el('p', { text: 'See Through is slow to open here. It needs the internet for its map, imagery and terrain.' }));
      note.appendChild(el('a', { class: 'st-btn', href: url, target: '_blank', rel: 'noopener' }, ['Open in a new tab']));
      note.hidden = false;
    }, 15000);
    overlay.appendChild(box);
  }
  function smallScreen() { return Math.min(window.innerWidth, window.innerHeight) < 360; }

  function openSub(m, fileKey) {
    if (!IDX || !m) return;
    var name = m[0], line = m[1];
    var url = IDX.base + hashFor({ sub: name, view: '3d' });
    if (smallScreen()) { window.open(url, '_blank', 'noopener'); return; }
    var where = line ? fileKey + ':' + line : fileKey + ' (build graph)';
    var twins = IDX.twins && IDX.twins[name];
    var w = el('span', { class: 'st-where' }, ['mentioned in ', el('code', { text: where }),
      twins ? ' · See Through holds ' + twins + ' sites with this name and opens the first' : null]);
    w.title = m[3] || '';
    shell(name, w, url);
    frame(url, 'See Through: ' + name);
  }
  function openRepo(repo) {
    if (!IDX) return;
    var tsv = IDX.repos && IDX.repos[repo];
    if (!tsv) return;
    var url = IDX.base + hashFor({ repo: tsv, view: 'kuiper' });
    if (smallScreen()) { window.open(url, '_blank', 'noopener'); return; }
    shell(tsv + ' stars', el('span', { class: 'st-where' }, ['the stars of repository ', el('code', { text: tsv }), ' on the Kuiper']), url);
    frame(url, 'See Through: stars of ' + tsv);
  }
  // several substations: a chooser first, each with the line it comes from
  function choose(groups, title) {
    var total = groups.reduce(function (a, g) { return a + g.m.length; }, 0);
    if (total === 1) { openSub(groups[0].m[0], groups[0].k); return; }
    shell(title, el('span', { class: 'st-where', text: total + ' substations named in this code · choose one' }), null);
    var list = el('div', { class: 'st-list' });
    groups.forEach(function (g) {
      list.appendChild(el('h3', { text: g.k + (g.n > g.m.length ? ' · ' + g.m.length + ' of ' + g.n + ' names shown' : '') }));
      var ul = el('ul');
      g.m.forEach(function (m) {
        ul.appendChild(el('li', null, [el('button', { type: 'button', class: 'st-pick', on: { click: function () { openSub(m, g.k); } } }, [
          el('b', { text: m[0] }),
          el('span', { text: 'mentioned in ' + g.k + (m[1] ? ':' + m[1] : ' (build graph)') + ' · ' + m[2] + ' match' }),
          el('code', { text: m[3] })
        ])]));
      });
      list.appendChild(ul);
    });
    overlay.appendChild(list);
  }

  // ---------------------------------------------------------------- page hooks
  function modeButton(label, title, onClick) {
    // ARCADE-36's HUD slot first (HOTBAR-36 moves its modes there and hides .ide-modes), else the IDE rail's group
    var slot = D.querySelector('[data-pl-slot="modes"]') || D.querySelector('.ide-modes');
    if (D.querySelector('.st-mode, .st-fab')) return;
    if (slot) {
      var cls = slot.classList.contains('ide-modes') ? 'ide-mode st-mode' : 'pl-mode st-mode';
      slot.appendChild(el('button', { type: 'button', class: cls, 'data-mode': 'seethrough', 'data-st-mode': '', 'aria-pressed': 'false', title: title, on: { click: onClick } }, [ring(), label]));
    } else {
      D.body.appendChild(el('button', { type: 'button', class: 'st-fab st-mode', 'data-st-mode': '', 'aria-pressed': 'false', title: title, on: { click: onClick } }, [ring(), label]));
    }
  }
  function fileButton(sec, rec) {
    if (sec.querySelector('[data-st-file]')) return;
    var first = rec.m[0][0];
    var label = 'See Through · ' + first;
    var go = function () { choose([rec], 'Substations in ' + rec.k.split('/').pop()); };
    var head = sec.querySelector('.ide-head');
    if (head) {
      head.appendChild(el('button', { type: 'button', class: 'ide-btn st-btn', 'data-st-file': '', title: 'Open ' + first + ' in See Through', on: { click: go } }, [rec.m.length > 1 ? 'See Through (' + rec.n + ')' : 'See Through']));
      return;
    }
    var row = el('div', { class: 'st-row', 'data-st-file': '' }, [
      el('button', { type: 'button', class: 'st-btn', title: 'Open in See Through, mentioned at ' + rec.k + (rec.m[0][1] ? ':' + rec.m[0][1] : ''), on: { click: go } }, [ring(), label]),
      rec.n > 1 ? el('span', { class: 'st-more', text: '+' + (rec.n - 1) + ' more named in this file' }) : null
    ]);
    var h2 = sec.querySelector(':scope > h2');
    if (h2 && h2.nextSibling) sec.insertBefore(row, h2.nextSibling); else sec.appendChild(row);
  }

  function sectionPage(sec) {
    var ids = IDX.sections[String(sec)];
    if (!ids || !ids.length) return;
    var groups = [];
    ids.forEach(function (id) {
      var rec = IDX.files[String(id)];
      if (!rec) return;
      rec.id = id;
      var s = D.getElementById('f' + rec.b);
      if (s) fileButton(s, rec);
      groups.push(rec);
    });
    if (!groups.length) return;
    modeButton('See Through', 'See Through: fly to the substations this section names', function () { choose(groups, 'Section ' + sec + ' substations'); });
  }
  function repoPage(repo) {
    if (!IDX.repos || !IDX.repos[repo]) return;
    modeButton('See Through', 'See Through: light this repository\'s stars on the Kuiper', function () { openRepo(repo); });
  }
  function attach() {
    var path = location.pathname;
    var ms = /\/s\/(\d+)\.html$/.exec(path), mr = /\/repos\/([^\/]+)\.html$/.exec(path);
    if (ms) sectionPage(+ms[1]);
    else if (mr) repoPage(decodeURIComponent(mr[1]));
  }
  function whenChromeReady(fn) {
    // Wait briefly for the IDE rail (HOTBAR-36) or HUD slot (ARCADE-36); go alone if neither comes.
    var hud = D.querySelector('script[src*="theme/play.js"]'), ide = D.querySelector('script[src*="theme/ide.js"]');
    var want = hud ? '[data-pl-slot="modes"]' : '.ide-modes';
    var expect = hud || ide;
    if (D.querySelector(want) || !expect) { fn(); return; }
    var done = false, mo;
    function go() { if (done) return; done = true; if (mo) mo.disconnect(); fn(); }
    D.addEventListener('ide:ready', go); D.addEventListener('pl:hud-ready', go);
    if (window.MutationObserver) { mo = new MutationObserver(function () { if (D.querySelector(want)) go(); }); mo.observe(D.body, { childList: true, subtree: true }); }
    setTimeout(go, 2500);
  }

  function start() {
    fetch(ROOT + 'seethrough/index.json').then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).then(function (j) {
      IDX = API.index = j;
      whenChromeReady(attach);
    }).catch(function () { /* no index: no See Through buttons, the page is unchanged */ });
  }
  if (D.readyState === 'loading') D.addEventListener('DOMContentLoaded', start); else start();
})();
