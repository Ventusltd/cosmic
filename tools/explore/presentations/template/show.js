/* Explore Code stories player (show-1): one shared page for every story.
   Hash routes: "" = list, "#<story>/<n>" = card n (1-based). Swipe, arrow keys, Home/End, Escape. */
(function () {
  'use strict';
  var $ = function (id) { return document.getElementById(id); };
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var INDEX = null, CACHE = {}, cur = { id: null, i: 0, story: null };
  var NS = 'http://www.w3.org/2000/svg';

  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function fmt(v) { return typeof v === 'number' ? (Math.abs(v) < 1 && v !== 0 ? v.toFixed(2) : v.toLocaleString('en-GB')) : esc(v); }
  function svg(w, h, body, label) {
    return '<svg xmlns="' + NS + '" viewBox="0 0 ' + w + ' ' + h + '" role="img" aria-label="' + esc(label) + '">' + body + '</svg>';
  }
  function wrap2(s, n) {
    var w = String(s == null ? '' : s).split(/\s+/), l = ['', ''], k = 0;
    w.forEach(function (x) { if (k < 2 && l[k] && (l[k] + ' ' + x).length > n) k++; if (k < 2) l[k] = l[k] ? l[k] + ' ' + x : x; else l[1] += ' ' + x; });
    return l.filter(Boolean).map(function (x) { return clip(x, n); });
  }
  function clip(s, n) { s = String(s == null ? '' : s); return s.length > n ? s.slice(0, n - 1) + '…' : s; }

  // ---------------------------------------------------------------- pictures (pure functions of the card's pic spec)
  var PIC = {
    bars: function (p, a, small) {
      var it = p.items || [], max = p.max || Math.max.apply(null, it.map(function (x) { return x.v; }).concat([1e-9]));
      var rh = small ? 14 : 34, w = 320, b = '';
      it.forEach(function (x, k) {
        var y = k * rh, bw = Math.max(2, (w - (small ? 0 : 60)) * x.v / max);
        if (small) { b += '<rect x="0" y="' + (y + 2) + '" width="' + Math.max(2, 96 * x.v / max) + '" height="' + (rh - 5) + '" fill="' + x.c + '"/>'; return; }
        b += '<text x="0" y="' + (y + 12) + '" fill="#cfd5df" font-size="12">' + esc(clip(x.l, 44)) + '</text>' +
             '<rect x="0" y="' + (y + 16) + '" width="' + bw + '" height="12" rx="2" fill="' + x.c + '"/>' +
             '<text x="' + (bw + 6) + '" y="' + (y + 27) + '" fill="#fff" font-size="12">' + fmt(x.v) + '</text>';
      });
      return svg(small ? 96 : w, Math.max(rh * it.length, 10), b, a);
    },
    waffle: function (p, a, small) {
      var parts = p.parts || [], tot = p.total || parts.reduce(function (s, x) { return s + x.v; }, 0) || 1, b = '', cells = [], acc = 0;
      parts.forEach(function (x) { var c = Math.round(100 * (acc + x.v) / tot) - Math.round(100 * acc / tot); acc += x.v; for (var i = 0; i < c; i++) cells.push(x.c); });
      var s = small ? 6 : 26, g = small ? 0.5 : 3, cols = small ? 16 : 10;
      cells.forEach(function (c, i) { b += '<rect x="' + (i % cols) * s + '" y="' + Math.floor(i / cols) * s + '" width="' + (s - g) + '" height="' + (s - g) + '" fill="' + c + '"/>'; });
      return svg(cols * s, Math.ceil(cells.length / cols) * s, b, a);
    },
    number: function (p, a, small) {
      if (small) return svg(96, 64, '<text x="48" y="44" text-anchor="middle" fill="' + p.c + '" font-size="30" font-weight="bold">' + fmt(p.v) + '</text>', a);
      return svg(320, 130, '<text x="160" y="70" text-anchor="middle" fill="' + p.c + '" font-size="60" font-weight="bold">' + fmt(p.v) + '</text>' +
        '<text x="160" y="98" text-anchor="middle" fill="#fff" font-size="14">' + esc(clip(p.l, 44)) + '</text>' +
        '<text x="160" y="120" text-anchor="middle" fill="#a6adbb" font-size="12">' + esc(clip(p.sub, 50)) + '</text>', a);
    },
    tiles: function (p, a, small) {
      var it = (p.items || []).slice(0, 6), cols = small ? 3 : Math.min(3, it.length), W = 100, H = 104, b = '';
      it.forEach(function (x, k) {
        var X = (k % cols) * (W + 6), Y = Math.floor(k / cols) * (H + 6);
        b += '<rect x="' + X + '" y="' + Y + '" width="' + W + '" height="' + H + '" rx="6" fill="#000" stroke="' + x.c + '" stroke-width="2"/>' +
             '<text x="' + (X + 8) + '" y="' + (Y + 18) + '" fill="#a6adbb" font-size="12">' + fmt(x.n) + '</text>' +
             '<text x="' + (X + W / 2) + '" y="' + (Y + 62) + '" text-anchor="middle" fill="' + x.c + '" font-size="34" font-weight="bold">' + esc(clip(x.s, 5)) + '</text>' +
             (small ? '' : wrap2(x.l, 15).map(function (ln, j) { return '<text x="' + (X + W / 2) + '" y="' + (Y + 84 + j * 13) + '" text-anchor="middle" fill="#fff" font-size="11">' + esc(ln) + '</text>'; }).join(''));
      });
      var rows = Math.ceil(it.length / cols) || 1;
      return svg(cols * (W + 6) - 6, rows * (H + 6) - 6, b, a);
    },
    steps: function (p, a, small) {
      var it = p.items || [], done = p.done || [], b = '', h = small ? 64 : Math.max(60, it.length * 46), gap = it.length > 1 ? (h - 30) / (it.length - 1) : 0;
      if (small) { it.forEach(function (x, k) { var X = 12 + k * (72 / Math.max(1, it.length - 1)); b += (k ? '<line x1="' + (X - 72 / Math.max(1, it.length - 1)) + '" y1="32" x2="' + X + '" y2="32" stroke="#2f343d" stroke-width="3"/>' : '') + '<circle cx="' + X + '" cy="32" r="8" fill="' + (done[k] === false ? '#2f343d' : '#00ffff') + '"/>'; }); return svg(96, 64, b, a); }
      it.forEach(function (x, k) {
        var y = 15 + k * gap;
        if (k) b += '<line x1="16" y1="' + (y - gap + 10) + '" x2="16" y2="' + (y - 10) + '" stroke="#2f343d" stroke-width="3"/>';
        b += '<circle cx="16" cy="' + y + '" r="10" fill="' + (done[k] === false ? '#2f343d' : '#00ffff') + '"/>' +
             '<text x="36" y="' + (y + 5) + '" fill="#fff" font-size="14">' + esc(clip(x, 34)) + '</text>';
      });
      return svg(320, h, b, a);
    },
    scatter: function (p, a, small) {
      var bx = p.box, W = small ? 96 : 320, H = small ? 64 : 360, mid = (bx[1] + bx[3]) / 2 * Math.PI / 180;
      var sx = (bx[2] - bx[0]) * Math.cos(mid), sy = bx[3] - bx[1], k = Math.min(W / sx, H / sy), ox = (W - sx * k) / 2, b = '';
      function P(lon, lat) { return [ox + (lon - bx[0]) * Math.cos(mid) * k, H - (lat - bx[1]) * k]; }
      (p.pts || []).forEach(function (q) { var xy = P(q[0], q[1]); b += '<circle cx="' + xy[0].toFixed(1) + '" cy="' + xy[1].toFixed(1) + '" r="' + (small ? 1.2 : 3) + '" fill="' + p.c + '" opacity=".8"/>'; });
      if (p.hi && p.hi[0] != null) { var h = P(p.hi[0], p.hi[1]); b += '<circle cx="' + h[0] + '" cy="' + h[1] + '" r="' + (small ? 3 : 8) + '" fill="none" stroke="#ffae00" stroke-width="2"/>' + (small ? '' : '<text x="' + Math.min(h[0] + 12, W - 80) + '" y="' + (h[1] + 4) + '" fill="#ffae00" font-size="13">' + esc(p.hi[2]) + '</text>'); }
      return svg(W, H, '<rect width="' + W + '" height="' + H + '" fill="#05070b"/>' + b, a);
    },
    ptable: function (p, a, small) {
      var s = small ? 5 : 17.5, b = '';
      (p.cells || []).forEach(function (c) {
        var X = (c.c - 1) * s, Y = (c.r - 1) * s;
        b += '<rect x="' + X + '" y="' + Y + '" width="' + (s - 1) + '" height="' + (s - 1) + '" fill="' + c.k + '"/>';
        if (!small) b += '<text x="' + (X + s / 2 - 0.5) + '" y="' + (Y + s * 0.66) + '" text-anchor="middle" fill="#000" font-size="7">' + esc(c.s) + '</text>';
      });
      var rows = Math.max.apply(null, (p.cells || []).map(function (c) { return c.r; }).concat([1]));
      return svg(18 * s, rows * s, b, a);
    }
  };
  function picture(p, alt, small) {
    var f = PIC[p && p.type];
    try { return f ? f(p, alt, small) : ''; } catch (e) { return ''; }
  }
  function legend(p) {
    var it = p.type === 'waffle' ? p.parts : p.type === 'ptable' ? p.legend : null;
    if (!it) return '';
    return '<ul class="legend">' + it.map(function (x) { return '<li><i style="background:' + x.c + '"></i>' + esc(x.l) + ' (' + fmt(x.v) + ')</li>'; }).join('') + '</ul>';
  }

  // ---------------------------------------------------------------- data
  function getJSON(url) {
    return fetch(url, { cache: 'no-cache' }).then(function (r) { if (!r.ok) throw new Error(url + ': HTTP ' + r.status); return r.json(); });
  }
  function story(id) {
    if (CACHE[id]) return Promise.resolve(CACHE[id]);
    var s = (INDEX.stories || []).filter(function (x) { return x.id === id; })[0];
    if (!s) return Promise.reject(new Error('no story ' + id));
    return getJSON(s.url).then(function (d) { CACHE[id] = d; return d; });
  }

  // ---------------------------------------------------------------- views
  function showList() {
    cur.id = null;
    $('player').hidden = true; $('list').hidden = false;
    $('title').textContent = 'Stories';
    $('lead').hidden = false;
    document.title = 'Stories — Explore Code';
  }
  function renderList() {
    $('list').innerHTML = (INDEX.stories || []).map(function (s) {
      return '<li><a href="#' + esc(s.id) + '/1">' + picture(s.pic, s.title, true) +
        '<span><span class="t">' + esc(s.title) + '</span><br><span class="b">' + esc(s.blurb) + '</span><br><span class="n">' + s.cards + ' cards</span></span></a></li>';
    }).join('');
  }
  function renderCard(dir) {
    var s = cur.story, c = s.cards[cur.i], N = s.cards.length, el = $('card');
    var keys = (c.keys || []).map(function (k) {
      return '<li>' + (k.href ? '<a href="' + esc(k.href) + '">' + esc(k.k) + '</a>' : esc(k.k)) + '</li>';
    }).join('');
    var htm = '<figure>' + picture(c.pic, c.alt) + legend(c.pic) + '</figure>' +
      c.say.map(function (t) { return '<p class="say">' + esc(t) + '</p>'; }).join('') +
      '<a class="btn deeper" href="' + esc(c.deeper.href) + '">Go deeper: ' + esc(c.deeper.label) + '</a>' +
      (keys ? '<details><summary>Evidence (' + c.keys.length + ' key' + (c.keys.length > 1 ? 's' : '') + ')</summary><ul>' + keys + '</ul></details>' : '');
    var swap = function () {
      el.innerHTML = htm;
      el.setAttribute('aria-label', 'Card ' + (cur.i + 1) + ' of ' + N);
      el.className = 'card';
    };
    if (dir && !reduce) { el.className = 'card ' + (dir > 0 ? 'out-l' : 'out-r'); setTimeout(swap, 160); } else swap();
    $('count').textContent = s.title + ' · ' + (cur.i + 1) + ' of ' + N;
    $('dots').innerHTML = s.cards.map(function (_, k) { return '<i' + (k === cur.i ? ' class="on"' : '') + '></i>'; }).join('');
    $('prev').disabled = cur.i === 0;
    $('next').textContent = cur.i === N - 1 ? 'All stories' : 'Next';
  }
  function route() {
    var m = location.hash.replace(/^#/, '').match(/^([\w-]+)(?:\/(\d+))?$/);
    if (!m || !INDEX) { showList(); return; }
    story(m[1]).then(function (s) {
      var i = Math.max(0, Math.min(s.cards.length - 1, (+m[2] || 1) - 1));
      var dir = cur.id === s.id ? i - cur.i : 0;
      cur.id = s.id; cur.story = s; cur.i = i;
      $('list').hidden = true; $('player').hidden = false; $('lead').hidden = true;
      $('title').textContent = s.title;
      document.title = s.title + ' — Stories — Explore Code';
      renderCard(dir);
    }).catch(function (e) { $('status').textContent = 'Could not load that story (' + e.message + ').'; showList(); });
  }
  function go(d) {
    if (!cur.story) return;
    var i = cur.i + d;
    if (i < 0) return;
    if (i >= cur.story.cards.length) { location.hash = ''; return; }
    history.replaceState(null, '', '#' + cur.id + '/' + (i + 1));
    route();
  }

  // ---------------------------------------------------------------- input
  function bind() {
    window.addEventListener('hashchange', route);
    $('prev').addEventListener('click', function () { go(-1); });
    $('next').addEventListener('click', function () { go(1); });
    document.addEventListener('keydown', function (e) {
      if (!cur.story || e.altKey || e.ctrlKey || e.metaKey) return;
      var t = e.target && e.target.tagName;
      if (t === 'INPUT' || t === 'TEXTAREA') return;
      if (e.key === 'ArrowRight') { go(1); e.preventDefault(); }
      else if (e.key === 'ArrowLeft') { go(-1); e.preventDefault(); }
      else if (e.key === 'Home') { go(-cur.i); e.preventDefault(); }
      else if (e.key === 'End') { go(cur.story.cards.length - 1 - cur.i); e.preventDefault(); }
      else if (e.key === 'Escape') { location.hash = ''; }
    });
    var x0 = null, y0 = null, card = $('card');
    card.addEventListener('pointerdown', function (e) { if (e.pointerType !== 'mouse') { x0 = e.clientX; y0 = e.clientY; } });
    card.addEventListener('pointerup', function (e) {
      if (x0 === null) return;
      var dx = e.clientX - x0, dy = e.clientY - y0; x0 = null;
      if (Math.abs(dx) > 50 && Math.abs(dx) > 1.5 * Math.abs(dy)) go(dx < 0 ? 1 : -1);
    });
    card.addEventListener('pointercancel', function () { x0 = null; });
  }

  bind();
  getJSON('stories.json').then(function (d) { INDEX = d; renderList(); route(); })
    .catch(function (e) { $('status').textContent = 'The story list could not be loaded (' + e.message + '). Open this page through a web server.'; });
})();
