/* Explore Code play layer (theme/play.js). Vanilla, no dependencies, no external hosts.
   Added after build by theme/inject.py as one deferred script. With JS off the pages read exactly as built.
   Draws the shared cockpit HUD (look from the Energy Transition Simulator overlay: mod/menu-style.js and
   mod/menu-bar.js), a code of the day, a random-file jump (r), a pattern hunt, badges and a streak.
   Every fact shown comes from the page itself or theme/play-index.json, a digest of build_graph.json.
   Progress lives in localStorage under "ec-play:*" (wrapped in try/catch). Sound is off by default.
   Contract with theme/ide.js (HOTBAR-36): the HUD holds <div class="pl-modes" data-pl-slot="modes">; when the HUD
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

  /* ---------- storage, never throws ---------- */
  var P = 'ec-play:';
  function get(k, d) { try { var v = localStorage.getItem(P + k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } }
  function set(k, v) { try { localStorage.setItem(P + k, JSON.stringify(v)); } catch (e) { /* private mode or full */ } }

  function today() { return new Date().toISOString().slice(0, 10); }           // UTC date
  function dayBefore(d) { var t = new Date(d + 'T00:00:00Z'); t.setUTCDate(t.getUTCDate() - 1); return t.toISOString().slice(0, 10); }
  function fnv(s) { var h = 2166136261; for (var i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return h >>> 0; }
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
    d.secUrl = {}; d.secTitle = {}; d.secTopic = {};
    d.sections.forEach(function (s) { d.secUrl[s[0]] = s[1]; d.secTitle[s[0]] = s[3]; d.secTopic[s[0]] = s[2]; });
    d.byId = {}; d.bySec = {};
    d.files.forEach(function (f) { d.byId[f[0]] = f; (d.bySec[f[1]] = d.bySec[f[1]] || []).push(f); });
    d.byPat = {};
    d.files.forEach(function (f) { if (f[3] >= 0) (d.byPat[f[3]] = d.byPat[f[3]] || []).push(f); });
    return d;
  }
  // file row: [id, section, block, pattern, crs, published, role, lang, title, repo]
  function fileHref(d, f) { return root + (d.secUrl[f[1]] || ('s/' + pad4(f[1]) + '.html')) + '#f' + f[2]; }

  /* ---------- progress ---------- */
  var st = {
    visited: get('visited', {}), days: get('days', []), badges: get('badges', {}), randoms: get('randoms', 0),
    hunt: get('hunt', null), cotd: get('cotd', ''), sound: get('sound', false), langs: get('langs', {})
  };
  function save() {
    set('visited', st.visited); set('days', st.days.slice(-120)); set('badges', st.badges); set('randoms', st.randoms);
    set('hunt', st.hunt); set('cotd', st.cotd); set('sound', st.sound); set('langs', st.langs);
  }
  function streak() {
    var have = {}; st.days.forEach(function (d) { have[d] = 1; });
    var d = today(), n = 0;
    while (have[d]) { n++; d = dayBefore(d); }
    return n;
  }
  function count(prefix) { var n = 0; for (var k in st.visited) if (k.indexOf(prefix) === 0) n++; return n; }

  var BADGES = [
    ['first', '◉', 'First contact', 'Open your first page'],
    ['ten', '◈', 'Surveyor', 'Visit 10 different pages'],
    ['fifty', '✦', 'Field engineer', 'Visit 50 different pages'],
    ['topics', '⌖', 'Cartographer', 'Visit all 9 topic pages'],
    ['journeys', '⇆', 'Route planner', 'Walk all 4 journeys'],
    ['daily', '☀' + T, 'Code of the day', 'Open the code of the day'],
    ['dice', '⚄' + T, 'Dice roller', 'Take 5 random jumps'],
    ['hunt', '⌘', 'Pattern hunter', 'Finish a pattern hunt'],
    ['live', '⚡' + T, 'Live wire', 'Open a live tool'],
    ['fly', '✈' + T, 'Pilot', 'Use Fly there'],
    ['polyglot', '≣', 'Polyglot', 'Read files in 5 languages'],
    ['streak3', '③', '3-day streak', 'Explore on 3 days in a row'],
    ['streak7', '⑦', '7-day streak', 'Explore on 7 days in a row']
  ];
  function award(id, quiet) {
    if (st.badges[id]) return false;
    st.badges[id] = today(); save();
    var b = BADGES.filter(function (x) { return x[0] === id; })[0];
    if (b && !quiet) { toast('Badge earned: <b>' + b[1] + ' ' + b[2] + '</b>'); chime(); }
    refreshHud();
    return true;
  }
  function checkBadges() {
    var n = Object.keys(st.visited).length;
    if (n >= 1) award('first');
    if (n >= 10) award('ten');
    if (n >= 50) award('fifty');
    if (count('topics/') >= 9) award('topics');
    if (count('journeys/') >= 4) award('journeys');
    if (st.randoms >= 5) award('dice');
    if (Object.keys(st.langs).length >= 5) award('polyglot');
    var s = streak();
    if (s >= 3) award('streak3');
    if (s >= 7) award('streak7');
  }

  /* ---------- sound (off unless switched on) ---------- */
  var actx = null;
  function chime(up) {
    if (!st.sound) return;
    try {
      actx = actx || new (window.AudioContext || window.webkitAudioContext)();
      var t = actx.currentTime;
      [0, 0.09].forEach(function (dt, i) {
        var o = actx.createOscillator(), g = actx.createGain();
        o.type = 'triangle'; o.frequency.value = (up === false ? [440, 330] : [660, 990])[i];
        g.gain.setValueAtTime(0.0001, t + dt); g.gain.exponentialRampToValueAtTime(0.08, t + dt + 0.02);
        g.gain.exponentialRampToValueAtTime(0.0001, t + dt + 0.18);
        o.connect(g); g.connect(actx.destination); o.start(t + dt); o.stop(t + dt + 0.2);
      });
    } catch (e) { /* no audio */ }
  }

  /* ---------- the note (simulator #sim-note) ---------- */
  var toastEl = null, toastQ = [], toastBusy = false;
  function toast(htmlText) { toastQ.push(htmlText); if (!toastBusy) nextToast(); }
  function nextToast() {
    var m = toastQ.shift();
    if (!m) { toastBusy = false; return; }
    toastBusy = true;
    if (!toastEl) { toastEl = el('div', { cls: 'pl-toast', role: 'status', 'aria-live': 'polite' }); doc.body.appendChild(toastEl); }
    toastEl.innerHTML = m;
    requestAnimationFrame(function () { toastEl.classList.add('show'); });
    setTimeout(function () { toastEl.classList.remove('show'); setTimeout(nextToast, 300); }, 3200);
  }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }

  /* ---------- record this visit ---------- */
  st.visited[rel] = 1;
  if (st.days.indexOf(today()) < 0) st.days.push(today());
  save();

  var api = window.ExplorePlay = { root: root, rel: rel, index: index, hud: null, slot: null, toast: toast, award: award };
  if (isApp) { checkBadges(); return; }   // the visualiser has its own bar and keys; only progress is recorded

  /* ---------- HUD ---------- */
  var hud, slot, panels = {}, titles = {}, cnt = {}, whereEl, flyEl;
  function title(id, icon, label, aria, withCount) {
    var b = el('button', { cls: 'pl-title', type: 'button', 'aria-expanded': 'false', 'aria-controls': 'pl-p-' + id, 'aria-label': aria },
      [el('span', { cls: 'pl-ico', 'aria-hidden': 'true', text: icon }), el('span', { cls: 'pl-label', text: label })]);
    if (withCount) { cnt[id] = el('span', { cls: 'pl-count', 'aria-hidden': 'true', text: '–' }); b.appendChild(cnt[id]); }
    b.addEventListener('click', function (e) { e.stopPropagation(); toggle(id); });
    titles[id] = b;
    var p = el('div', { cls: 'pl-panel', id: 'pl-p-' + id, role: 'dialog', 'aria-label': aria, hidden: '' });
    p.addEventListener('click', function (e) { e.stopPropagation(); });
    panels[id] = p;
    return b;
  }
  function buildHud() {
    hud = el('div', { id: 'pl-hud', cls: 'pl-hud', role: 'region', 'aria-label': 'Explore cockpit' });
    hud.appendChild(el('a', { cls: 'pl-brand', href: root + 'index.html', 'aria-label': 'Explore Code home' }, [el('i', { 'aria-hidden': 'true' }), 'EXPLORE']));
    slot = el('div', { cls: 'pl-modes', 'data-pl-slot': 'modes', role: 'group', 'aria-label': 'Mode' });
    hud.appendChild(slot);
    hud.appendChild(title('today', '☀' + T, 'Today', 'Code of the day'));
    hud.appendChild(title('hunt', '⌘', 'Hunt', 'Pattern hunt', true));
    hud.appendChild(title('badges', '★', 'Badges', 'Badges and streak', true));
    hud.appendChild(el('button', { cls: 'pl-btn', type: 'button', id: 'pl-random', 'aria-label': 'Random file (key r)', title: 'Random file (r)', onclick: randomJump },
      [el('span', { cls: 'pl-ico', 'aria-hidden': 'true', text: '⚄' + T }), el('span', { cls: 'pl-label', text: 'Random' }), el('kbd', { cls: 'pl-label', text: 'r' })]));
    whereEl = el('span', { cls: 'pl-where', 'aria-live': 'off' });
    hud.appendChild(whereEl);
    doc.body.insertBefore(hud, doc.body.firstChild);
    for (var k in panels) doc.body.appendChild(panels[k]);
    api.hud = hud; api.slot = slot;
    html.setAttribute('data-pl-hud', 'ready');
    try { doc.dispatchEvent(new CustomEvent('pl:hud-ready', { detail: { slot: slot, hud: hud } })); } catch (e) { /* old browser */ }
    refreshHud();
  }
  function refreshHud() {
    if (!hud) return;
    var n = Object.keys(st.visited).length, s = streak(), b = Object.keys(st.badges).length;
    whereEl.innerHTML = '<b>' + n + '</b>&nbsp;pages · streak&nbsp;<b>' + s + '</b>d';
    cnt.badges.textContent = b + '/' + BADGES.length;
    if (st.hunt) {
      cnt.hunt.textContent = st.hunt.found.length + '/' + st.hunt.n;
      cnt.hunt.classList.toggle('done', st.hunt.found.length >= st.hunt.n);
      titles.hunt.setAttribute('aria-label', 'Pattern hunt, ' + st.hunt.found.length + ' of ' + st.hunt.n + ' found');
    }
    titles.badges.setAttribute('aria-label', 'Badges and streak, ' + b + ' of ' + BADGES.length + ' badges');
  }
  var open = null;
  function toggle(id, force) {
    var willOpen = force != null ? force : open !== id;
    if (open && panels[open]) { panels[open].hidden = true; titles[open].setAttribute('aria-expanded', 'false'); }
    open = null;
    if (!willOpen) return;
    open = id;
    var p = panels[id];
    RENDER[id](p);
    p.hidden = false;
    titles[id].setAttribute('aria-expanded', 'true');
    if (innerWidth > 600) {
      var r = titles[id].getBoundingClientRect(), w = p.offsetWidth;
      p.style.left = Math.max(8, Math.min(r.left, innerWidth - w - 8)) + 'px';
      p.style.top = (hud.getBoundingClientRect().bottom + 4) + 'px';
    } else { p.style.left = ''; p.style.top = (hud.getBoundingClientRect().bottom + 4) + 'px'; }
  }
  doc.addEventListener('click', function () { if (open) toggle(open, false); });
  doc.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && open) { var t = titles[open]; toggle(open, false); t.focus(); return; }
    if (hud && hud.contains(doc.activeElement) && (e.key === 'ArrowRight' || e.key === 'ArrowLeft')) {
      var items = [].slice.call(hud.querySelectorAll('a,button')), i = items.indexOf(doc.activeElement);
      if (i >= 0) { e.preventDefault(); items[(i + (e.key === 'ArrowRight' ? 1 : items.length - 1)) % items.length].focus(); }
      return;
    }
    if (e.key === 'r' && !e.ctrlKey && !e.metaKey && !e.altKey && !e.shiftKey && !typing(e.target)) { e.preventDefault(); randomJump(); }
  });
  function typing(t) { return t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)); }
  function loading(p) { p.textContent = ''; p.appendChild(el('p', { cls: 'pl-note', text: 'Loading the build digest…' })); }
  function failed(p) { p.textContent = ''; p.appendChild(el('p', { cls: 'pl-note', text: 'The build digest (theme/play-index.json) could not be loaded here, so this panel is empty. The pages themselves are complete.' })); }

  /* ---------- random jump ---------- */
  function randomJump() {
    index().then(function (d) {
      var f = d.files[Math.floor(Math.random() * d.files.length)];
      st.randoms++; save(); checkBadges();
      location.href = fileHref(d, f);
    }, function () { toast('The random jump needs the build digest, which did not load.'); });
  }

  /* ---------- code of the day ---------- */
  function cotd(d) { return d.files[fnv('explore-code-of-the-day:' + today()) % d.files.length]; }
  function roleChip(d, f) {
    var r = d.roles[f[6]];
    if (!r) return null;
    var c = el('span', { cls: 'badge r-' + r[0], text: r[0] });
    return c;
  }
  var RENDER = {
    today: function (p) {
      loading(p);
      index().then(function (d) {
        var f = cotd(d), t = d.topics[d.secTopic[f[1]]];
        p.textContent = '';
        p.appendChild(el('h2', { text: 'Code of the day · ' + today() + ' UTC' }));
        p.appendChild(el('p', { cls: 'pl-big', text: f[8] || ('File ' + f[0]) }));
        p.appendChild(el('p', null, [roleChip(d, f), ' ' + (f[9] || '') + ' · ' + (d.langs[f[7]] || '') + ' · section ' + f[1] + (t ? ' · ' + t[1] : '')]));
        p.appendChild(el('div', { cls: 'pl-row' }, [
          el('a', { cls: 'pl-act', href: fileHref(d, f), onclick: function () { st.cotd = today(); save(); award('daily', true); } }, ['▶' + T + ' Open the code of the day']),
          el('button', { type: 'button', onclick: function () { toggle('today', false); randomJump(); } }, ['⚄' + T + ' Random file'])
        ]));
        p.appendChild(el('p', { cls: 'pl-note', text: 'The same file for everyone today; it changes at midnight UTC. Press r on any page for a random file.' }));
      }, function () { failed(p); });
    },
    hunt: function (p) {
      loading(p);
      index().then(function (d) {
        ensureHunt(d);
        var h = st.hunt, files = d.byPat[h.pi] || [], found = {};
        h.found.forEach(function (id) { found[id] = 1; });
        p.textContent = '';
        p.appendChild(el('h2', { text: 'Pattern hunt' }));
        p.appendChild(el('p', { cls: 'pl-big' }, ['Find all ' + h.n + ' files sharing the pattern ', el('code', { text: d.patterns[h.pi] })]));
        var m = el('div', { cls: 'pl-meter' }, [el('i', { style: 'width:' + Math.round(100 * h.found.length / h.n) + '%' })]);
        p.appendChild(m);
        p.appendChild(el('p', { cls: 'pl-note', text: h.found.length + ' of ' + h.n + ' found. A file counts as found when you scroll to it on its section page.' }));
        var ul = el('ul');
        files.forEach(function (f) {
          if (found[f[0]]) ul.appendChild(el('li', null, [el('a', { href: fileHref(d, f) }, [el('span', { cls: 'pl-ok', text: '✓' }), f[8] + ' (' + f[9] + ')'])]));
        });
        var left = files.filter(function (f) { return !found[f[0]]; });
        if (left.length) {
          var repos = {};
          left.forEach(function (f) { repos[f[9]] = (repos[f[9]] || 0) + 1; });
          ul.appendChild(el('li', null, [el('span', { cls: 'pl-todo', text: '○ ' + left.length + ' still hidden, in: ' + Object.keys(repos).map(function (r) { return r + ' (' + repos[r] + ')'; }).join(', ') })]));
        } else {
          ul.appendChild(el('li', null, [el('span', { cls: 'pl-ok', text: '★ Hunt complete' })]));
        }
        p.appendChild(ul);
        var hint = el('div', { cls: 'pl-row' });
        var hb = el('button', { type: 'button', 'aria-expanded': 'false', onclick: function () {
          hb.setAttribute('aria-expanded', 'true');
          var s = left[0] || files[0];
          hb.replaceWith(el('a', { cls: 'pl-act', href: root + (d.secUrl[s[1]] || '') }, ['Clue: section ' + s[1] + ' →']));
        } }, ['Show a clue']);
        hint.appendChild(hb);
        hint.appendChild(el('button', { type: 'button', onclick: function () { newHunt(d, true); RENDER.hunt(p); } }, ['↻ New hunt']));
        p.appendChild(hint);
      }, function () { failed(p); });
    },
    badges: function (p) {
      p.textContent = '';
      p.appendChild(el('h2', { text: 'Badges' }));
      var g = el('div', { cls: 'pl-badges' });
      BADGES.forEach(function (b) {
        var got = !!st.badges[b[0]];
        g.appendChild(el('div', { cls: 'pl-badge' + (got ? ' got' : ''), title: b[3] + (got ? ' (earned ' + st.badges[b[0]] + ')' : '') },
          [el('b', { 'aria-hidden': 'true', text: b[1] }), b[2], el('br'), el('span', { cls: 'pl-note', text: got ? 'earned' : b[3] })]));
      });
      p.appendChild(g);
      p.appendChild(el('div', { cls: 'pl-gm-sep' }));
      p.appendChild(el('p', { cls: 'pl-note', text: Object.keys(st.visited).length + ' pages visited · topics ' + count('topics/') + '/9 · journeys ' + count('journeys/') + '/4 · streak ' + streak() + ' day(s) · ' + st.randoms + ' random jumps' }));
      var snd = el('button', { type: 'button', 'aria-pressed': String(!!st.sound), onclick: function () {
        st.sound = !st.sound; save(); snd.setAttribute('aria-pressed', String(st.sound)); snd.lastChild.textContent = st.sound ? ' Sound on' : ' Sound off'; chime();
      } }, [el('span', { 'aria-hidden': 'true', text: '♪' }), st.sound ? ' Sound on' : ' Sound off']);
      var reset = el('button', { type: 'button', onclick: function () {
        if (!window.confirm('Clear your Explore Code progress on this device?')) return;
        try { Object.keys(localStorage).forEach(function (k) { if (k.indexOf(P) === 0) localStorage.removeItem(k); }); } catch (e) { /* ignore */ }
        st = { visited: {}, days: [], badges: {}, randoms: 0, hunt: null, cotd: '', sound: false, langs: {} }; save(); refreshHud(); RENDER.badges(p);
      } }, ['Reset progress']);
      p.appendChild(el('div', { cls: 'pl-row' }, [snd, reset]));
      p.appendChild(el('p', { cls: 'pl-note', text: 'Progress stays in this browser only (localStorage). Nothing is sent anywhere.' }));
    }
  };

  /* ---------- pattern hunt ---------- */
  function newHunt(d, random) {
    if (!d.hunts.length) return;
    var k = random ? Math.floor(Math.random() * d.hunts.length) : fnv('explore-hunt:' + today()) % d.hunts.length;
    var pi = d.hunts[k];
    st.hunt = { pi: pi, name: d.patterns[pi], n: (d.byPat[pi] || []).length, found: [], since: today() };
    save(); refreshHud();
  }
  function ensureHunt(d) {
    var h = st.hunt;
    if (!h || d.patterns[h.pi] !== h.name || (d.byPat[h.pi] || []).length !== h.n) newHunt(d, false);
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
      [].slice.call(ul.children).forEach(function (li) {
        var a = li.querySelector('a'); if (!a) return;
        var href = a.getAttribute('href') || '';
        if (st.visited[href]) li.appendChild(el('span', { cls: 'pl-visited', text: '✓ visited' }));
        var m = /^topics\/([^.]+)\.html$/.exec(href);
        if (!m || !d) return;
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
    if (d.byId && files.length) {
      var f0 = cotd(d);
      if (f0[1] === num) { st.cotd = today(); save(); award('daily'); }
    }
    files.forEach(function (f) { if (d.langs[f[7]]) st.langs[d.langs[f[7]]] = 1; });
    save();
    // big live button: the first published page among this section's files
    var live = files.filter(function (f) { return f[5] >= 0; })[0];
    if (live) {
      var u = d.urls[live[5]];
      main.insertBefore(el('a', { cls: 'pl-live', href: u, target: '_blank', rel: 'noopener', onclick: function () { award('live'); } },
        [el('span', { 'aria-hidden': 'true', text: '▶' + T }), 'Open the live tool', el('small', { text: hostPath(u) })]), main.firstChild);
    }
    var crs = files.filter(function (f) { return f[4]; })[0];
    if (crs) {
      flyEl = el('a', { cls: 'pl-btn pl-fly', 'data-pl-fly': '', 'data-file': String(crs[0]), href: root + 'pilot/?file=' + crs[0],
        title: 'A file here names a coordinate system (build data contracts)', 'aria-label': 'Fly there', onclick: function () { award('fly'); } },
        [el('span', { cls: 'pl-ico', 'aria-hidden': 'true', text: '✈' + T }), el('span', { cls: 'pl-label', text: 'Fly there' })]);
      hud.insertBefore(flyEl, whereEl);
    }
    var h = st.hunt, targets = [];
    files.forEach(function (f) {
      var sec = doc.getElementById('f' + f[2]);
      if (!sec) return;
      var chips = [];
      if (f[5] >= 0) chips.push(el('a', { cls: 'pl-chip live', href: d.urls[f[5]], target: '_blank', rel: 'noopener', onclick: function () { award('live'); } }, ['▶' + T + ' Open live']));
      if (f[4]) chips.push(el('a', { cls: 'pl-chip fly', href: root + 'pilot/?file=' + f[0], 'data-pl-fly': '', 'data-file': String(f[0]), onclick: function () { award('fly'); } }, ['✈' + T + ' Fly there']));
      if (h && f[3] === h.pi) {
        var got = h.found.indexOf(f[0]) >= 0;
        var c = el('span', { cls: 'pl-chip hunt', text: (got ? '✓ Collected: ' : '⌘ Hunt target: ') + d.patterns[f[3]] });
        chips.push(c);
        sec.classList.add('pl-target');
        if (!got) targets.push([sec, f, c]);
      }
      if (chips.length) {
        var h2 = sec.querySelector('h2');
        var box = el('div', { cls: 'pl-chips' }, chips);
        if (h2 && h2.nextSibling) sec.insertBefore(box, h2.nextSibling); else sec.appendChild(box);
      }
    });
    if (targets.length) watchTargets(d, targets);
  }
  function collect(d, sec, f, chip) {
    var h = st.hunt;
    if (!h || h.found.indexOf(f[0]) >= 0) return;
    h.found.push(f[0]); save();
    chip.textContent = '✓ Collected: ' + d.patterns[f[3]];
    sec.classList.remove('pl-flash'); void sec.offsetWidth; sec.classList.add('pl-flash');
    refreshHud();
    if (h.found.length >= h.n) { toast('Hunt complete: all <b>' + h.n + '</b> files with <b>' + esc(h.name) + '</b>'); award('hunt'); }
    else { toast('Found <b>' + h.found.length + ' of ' + h.n + '</b> · pattern <b>' + esc(h.name) + '</b>'); chime(); }
  }
  function watchTargets(d, targets) {
    if (!('IntersectionObserver' in window)) { targets.forEach(function (t) { collect(d, t[0], t[1], t[2]); }); return; }
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) {
        if (!e.isIntersecting) return;
        io.unobserve(e.target);
        var t = targets.filter(function (x) { return x[0] === e.target; })[0];
        if (t) collect(d, t[0], t[1], t[2]);
      });
    }, { threshold: 0, rootMargin: '-25% 0px -25% 0px' });
    targets.forEach(function (t) { io.observe(t[0]); });
  }

  /* ---------- start ---------- */
  function start() {
    buildHud();
    aboutFold();
    checkBadges();
    var m = /^s\/(\d+)\.html$/.exec(rel);
    index().then(function (d) {
      ensureHunt(d); refreshHud();
      cards(d);
      if (m) sectionPage(d, parseInt(m[1], 10));
    }, function () { cards(null); });
  }
  if (doc.readyState === 'loading') doc.addEventListener('DOMContentLoaded', start); else start();
})();
