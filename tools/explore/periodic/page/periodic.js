/* Periodic table page behaviour (feed.py, LATTICE-62). Progressive enhancement: every tile is a plain link without JS. */
(function () {
  'use strict';
  var D = document, node = D.getElementById('pt-data');
  if (!node) return;
  var data = JSON.parse(node.textContent), cols = data.cols, E = [], bySym = {}, G = {};
  data.elements.forEach(function (row, j) {
    var e = { props: {} }; cols.forEach(function (c, i) { e[c] = row[i]; });
    data.props.forEach(function (p) { var v = data.pv[p.key][j]; if (v != null) e.props[p.key] = v; });
    E.push(e); bySym[e.sym] = e;
  });
  data.groups.forEach(function (g) { G[g.id] = g; });
  var estate = D.getElementById('pt-estate'), chem = D.getElementById('pt-chem'), legend = D.getElementById('pt-legend');
  var sel = D.getElementById('pt-color'), card = D.getElementById('pt-card'), body = D.getElementById('pt-card-body');
  var cards = null, cardsP = null, lastFocus = null;
  var PAL = ['#00ffff', '#ffae00', '#00ff88', '#ff6666', '#66ccff', '#ffd24a', '#86e1d1', '#aef7d1', '#ffff00'];
  var SEQ = ['#0d3b52', '#0f5f7a', '#1384a3', '#2fb3cc', '#00ffff'];
  var STATE_C = { settled: '#00ff88', unsettled: '#ffd24a', numbered: '#66ccff', candidate: '#a6adbb' };

  function h(tag, attrs, kids) {
    var n = D.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (k === 'text') n.textContent = attrs[k]; else if (k === 'style') n.style.cssText = attrs[k]; else n.setAttribute(k, attrs[k]);
    });
    (kids || []).forEach(function (c) { if (c != null) n.appendChild(typeof c === 'string' ? D.createTextNode(c) : c); });
    return n;
  }
  function numLabel(e) { return e.cand || e.n == null ? 'CANDIDATE' : String(e.n); }
  function stateLabel(e, nvals) {
    if (e.cand) return 'CANDIDATE (proposal, no number)';
    if (e.state === 'unsettled') return 'unsettled' + (nvals ? ': ' + nvals + ' values in the wild' : '');
    return data.stateText[e.state] || e.state;
  }
  function gcol(e) { return (G[e.group] && G[e.group].colour) || data.candidateColor; }
  function pad4(n) { return ('000' + n).slice(-4); }

  // ------------------------------------------------------------------ colouring
  function fmt(x) { return Math.abs(x) >= 100 ? String(Math.round(x)) : String(Math.round(x * 100) / 100); }
  function ink(hex) {
    var r = parseInt(hex.substr(1, 2), 16), g = parseInt(hex.substr(3, 2), 16), b = parseInt(hex.substr(5, 2), 16);
    return (0.299 * r + 0.587 * g + 0.114 * b) > 140 ? '#000' : '#fff';
  }
  function colorFn(mode) {
    if (mode === 'group') {
      return { of: function (e) { return [gcol(e), false]; },
        legend: data.groups.filter(function (g) { return E.some(function (e) { return e.group === g.id; }); }).map(function (g) { return [g.title, g.colour]; }) };
    }
    if (mode === 'state') {
      return { of: function (e) { return [STATE_C[e.state] || '#2f343d', true]; },
        legend: Object.keys(STATE_C).filter(function (s) { return E.some(function (e) { return e.state === s; }); }).map(function (s) { return [s, STATE_C[s]]; }) };
    }
    var key = mode.slice(2), prop = data.props.filter(function (p) { return p.key === key; })[0] || { kind: 'category' };
    var vals = E.map(function (e) { return e.props[key]; }).filter(function (v) { return v != null; });
    if (prop.kind === 'number') {
      // quantile bins, so one very large element does not flatten the rest
      var sorted = vals.slice().sort(function (x, y) { return x - y; }), cuts = [];
      for (var i = 1; i < SEQ.length; i++) { var c = sorted[Math.floor(i * sorted.length / SEQ.length)]; if (cuts.indexOf(c) < 0 && c > sorted[0]) cuts.push(c); }
      var nb = cuts.length + 1, pal = SEQ.slice(SEQ.length - nb);
      var bin = function (v) { var k = 0; while (k < cuts.length && v >= cuts[k]) k++; return k; };
      var u = prop.unit && prop.unit.length < 12 ? ' ' + prop.unit : '';
      var leg = pal.map(function (c, k) {
        var lo = k ? cuts[k - 1] : sorted[0], hi = k < cuts.length ? cuts[k] : sorted[sorted.length - 1];
        return [(k < cuts.length ? fmt(lo) + ' to <' + fmt(hi) : fmt(lo) + ' to ' + fmt(hi)) + u, c];
      });
      leg.push(['no value', '#2f343d']);
      return { of: function (e) { var v = e.props[key]; return v == null ? ['#2f343d', false] : [pal[bin(v)], true]; }, legend: leg };
    }
    var cats = []; vals.forEach(function (v) { v = String(v); if (cats.indexOf(v) < 0) cats.push(v); });
    var leg2 = cats.slice(0, 12).map(function (c, i) { return [c, PAL[i % PAL.length]]; });
    if (cats.length > 12) leg2.push(['(' + (cats.length - 12) + ' more values, colours repeat)', '#2f343d']);
    leg2.push(['no value', '#2f343d']);
    return { of: function (e) { var v = e.props[key]; return v == null ? ['#2f343d', false] : [PAL[cats.indexOf(String(v)) % PAL.length], true]; }, legend: leg2 };
  }
  function paint() {
    var mode = sel ? sel.value : 'group', cf = colorFn(mode);
    estate.querySelectorAll('.pt-el[data-sym]').forEach(function (a) {
      var e = bySym[a.getAttribute('data-sym')]; if (!e) return;
      var c = cf.of(e);
      a.style.setProperty('--c', c[0]); a.style.setProperty('--fill', c[0]);
      a.classList.toggle('pt-solid', !!c[1]);
      if (c[1]) a.style.setProperty('--ink', ink(c[0])); else a.style.removeProperty('--ink');
    });
    legend.textContent = '';
    cf.legend.forEach(function (it) { legend.appendChild(h('span', {}, [h('i', { style: '--c:' + it[1] }), it[0]])); });
  }

  // ------------------------------------------------------------------ chemical analogy view
  var chemBuilt = false, atZ = {};
  function buildChem() {
    if (chemBuilt) return; chemBuilt = true;
    E.forEach(function (e) { if (e.analogy && e.analogy[0]) (atZ[e.analogy[0]] = atZ[e.analogy[0]] || []).push(e); });
    data.chem.forEach(function (c) {
      var z = c[0], list = atZ[z] || [];
      var kids = [h('span', { class: 'pt-n', text: String(z) }), h('b', { text: c[1] }),
        h('span', { class: 'pt-cnt', text: list.length ? list.length + ' code' : '' })];
      var st = 'grid-row:' + c[3] + ';grid-column:' + c[4];
      if (list.length) {
        var dom = {}; list.forEach(function (e) { dom[e.group] = (dom[e.group] || 0) + 1; });
        var top = Object.keys(dom).sort(function (a, b) { return dom[b] - dom[a]; })[0];
        chem.appendChild(h('button', { type: 'button', class: 'pt-el pt-z', 'data-z': String(z), style: st + ';--c:' + ((G[top] && G[top].colour) || '#a6adbb'),
          'aria-label': c[2] + ' (Z=' + z + '): ' + list.length + ' code elements' }, kids));
      } else {
        chem.appendChild(h('span', { class: 'pt-el pt-z pt-empty', style: st, title: c[2] + ' (Z=' + z + '): no code element' }, kids));
      }
    });
    var none = E.filter(function (e) { return !e.analogy || !e.analogy[0]; }).length;
    var frame = D.getElementById('pt-frame');
    frame.parentNode.insertBefore(h('p', { class: 'k pt-chemnote', id: 'pt-chemnote', text: 'Chemical analogy: a playful lens from the mapper; it never replaces an element\'s number or symbol. Tap a chemical element to see which code elements are like it.' + (none ? ' ' + none + ' element(s) have no analogy in the input.' : '') }), frame);
  }
  function openChem(z) {
    var c = data.chem[z - 1], list = (atZ[z] || []).slice().sort(function (a, b) { return a.cand - b.cand || (a.n || 1e6) - (b.n || 1e6); });
    lastFocus = D.activeElement; body.textContent = '';
    body.appendChild(h('h2', { id: 'pt-card-h', style: 'font-size:18px;margin:4px 0 8px' }, [h('span', { class: 'pt-big', style: '--c:#a6adbb', text: c[1] }), c[2] + ' (Z=' + z + ')']));
    body.appendChild(h('p', { class: 'k', text: list.length + ' code element(s) are like ' + c[2] + '.' }));
    var rules = {}; list.forEach(function (e) { var r = e.analogy[3]; if (r) rules[r] = (rules[r] || 0) + 1; });
    Object.keys(rules).forEach(function (r) { body.appendChild(h('p', { class: 'k', text: 'Why: ' + (data.rules[r] || r) + ' (' + rules[r] + ')' })); });
    body.appendChild(h('div', { class: 'pt-cellg pt-cardtiles' }, list.map(function (e) {
      return h('a', { class: 'pt-el' + (e.cand ? ' pt-cand' : '') + (e.state === 'unsettled' ? ' pt-un' : ''), href: e.page, 'data-sym': e.sym,
        style: '--c:' + gcol(e), title: e.name, 'aria-label': e.sym + ' ' + e.name }, [h('span', { class: 'pt-n', text: e.cand ? '?' : String(e.n) }), h('b', { text: e.sym })]);
    })));
    showCard();
  }
  function setView(v) {
    D.querySelectorAll('[data-view]').forEach(function (b) { b.setAttribute('aria-pressed', String(b.getAttribute('data-view') === v)); });
    if (v === 'chem') buildChem();
    estate.hidden = v === 'chem'; chem.hidden = v !== 'chem';
    if (sel) sel.disabled = v === 'chem';
    legend.hidden = v === 'chem';
    var note = D.getElementById('pt-chemnote'); if (note) note.hidden = v !== 'chem';
    var hint = D.querySelector('.pt-hint'); if (hint) hint.hidden = v === 'chem';
    try { localStorage.setItem('ec-pt:view', v); } catch (e) { /* storage off */ }
  }

  // ------------------------------------------------------------------ card
  function loadCards() {
    if (!cardsP) cardsP = fetch('cards.json').then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (j) { cards = j; return j; });
    return cardsP;
  }
  function showCard() { card.hidden = false; D.body.classList.add('pt-modal'); D.getElementById('pt-x').focus(); }
  function openCard(sym, push) {
    var e = bySym[sym]; if (!e) return;
    if (card.hidden) lastFocus = D.activeElement;
    body.textContent = '';
    body.appendChild(h('h2', { id: 'pt-card-h', style: 'font-size:18px;margin:4px 0 8px' },
      [h('span', { class: 'pt-big' + (e.cand ? ' pt-cand' : ''), style: '--c:' + gcol(e), text: e.sym }), e.name]));
    var g = G[e.group] || { title: e.group }, per = data.periods.filter(function (p) { return p.n === e.period; })[0];
    var dl = h('dl', { class: 'v' }, [h('dt', { text: 'number' }), h('dd', { text: numLabel(e) }),
      h('dt', { text: 'state' }), h('dd', { class: 'pt-state', text: stateLabel(e) }),
      h('dt', { text: 'group' }), h('dd', { text: g.title }), h('dt', { text: 'period' }), h('dd', { text: per ? per.title : String(e.period) })]);
    if (e.analogy) {
      var why = data.rules[e.analogy[3]] || e.analogy[3];
      dl.appendChild(h('dt', { text: 'chemical analogy' }));
      dl.appendChild(h('dd', { text: 'like ' + e.analogy[2] + ' (' + e.analogy[1] + (e.analogy[0] ? ', Z=' + e.analogy[0] : '') + ')' + (why ? ': ' + why : '') }));
    }
    body.appendChild(dl);
    var shown = data.props.filter(function (p) { return e.props[p.key] != null; });
    var more = h('div', { class: 'pt-more' }, [h('p', { class: 'k', text: 'Loading values, evidence and files…' })]);
    body.appendChild(more);
    if (shown.length) {
      body.appendChild(h('h2', { text: 'Properties' }));
      body.appendChild(h('table', {}, [h('tbody', {}, shown.map(function (p) {
        return h('tr', {}, [h('th', { scope: 'row', text: p.label }), h('td', { text: String(e.props[p.key]) + (p.unit ? ' ' + p.unit : '') })]);
      }))]));
    }
    body.appendChild(h('p', {}, [h('a', { class: 'pt-tap', href: e.page, text: 'Open the page for ' + e.sym })]));
    showCard();
    if (push !== false) history.replaceState(null, '', location.pathname + location.search + '#' + encodeURIComponent(sym));
    loadCards().then(function (j) { fillMore(more, e, j); }, function () {
      more.textContent = ''; more.appendChild(h('p', { class: 'k' }, ['Card details could not be loaded here; ', h('a', { class: 'pt-tap', href: e.page, text: 'open the page for ' + e.sym }), '.']));
    });
  }
  function fillMore(more, e, j) {
    var c = j.elements[e.sym]; more.textContent = '';
    if (!c) return;
    if (c.values.length) {
      D.querySelector('.pt-state').textContent = stateLabel(e, c.values.length);
      more.appendChild(h('h2', { text: 'Unsettled values, side by side' }));
      more.appendChild(h('div', { class: 'pt-vals' }, c.values.map(function (v, i) {
        return h('div', { class: 'pt-val' }, [h('p', { class: 'k', text: 'form ' + (i + 1) + (v.count ? ' · ' + v.count + ' files' : '') }),
          h('p', { class: 'pt-v' }, [h('code', { text: v.value })]),
          v.evidence.length ? h('ul', { class: 'pt-ev' }, v.evidence.map(function (k) { return h('li', {}, [h('code', { text: k })]); })) : null]);
      })));
    }
    more.appendChild(h('h2', { text: 'Evidence keys' }));
    more.appendChild(c.evidence.length ? h('ul', { class: 'pt-ev' }, c.evidence.map(function (k) { return h('li', {}, [h('code', { text: k })]); }))
      : h('p', { class: 'k', text: 'No evidence key given for this element in the input.' }));
    more.appendChild(h('h2', { text: 'Files (' + c.files.length + ')' }));
    if (!c.files.length) { more.appendChild(h('p', { class: 'k', text: 'No Explore Code file is mapped to this element yet.' })); return; }
    var LIMIT = 40;
    more.appendChild(h('ul', { class: 'pt-files' }, c.files.slice(0, LIMIT).map(function (f) {
      var inner = [j.repos[f[1]] + '/' + f[2], h('span', { class: 'k', text: f[6] + ' · ' + f[5] + ' lines' })];
      return h('li', {}, [f[3] ? h('a', { class: 'pt-file', href: '../s/' + pad4(f[3]) + '.html#f' + (f[4] || 1) }, inner) : h('span', {}, inner)]);
    })));
    if (c.files.length > LIMIT) more.appendChild(h('p', {}, [h('a', { class: 'pt-tap', href: e.page, text: 'All ' + c.files.length + ' files on the page for ' + e.sym })]));
  }
  function closeCard() {
    card.hidden = true; D.body.classList.remove('pt-modal');
    if (location.hash) history.replaceState(null, '', location.pathname + location.search);
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }

  D.addEventListener('click', function (ev) {
    if (ev.metaKey || ev.ctrlKey || ev.shiftKey || !ev.target.closest) return;
    var a = ev.target.closest('a.pt-el[data-sym]');
    if (a) { ev.preventDefault(); openCard(a.getAttribute('data-sym')); return; }
    var z = ev.target.closest('button.pt-z[data-z]');
    if (z) openChem(Number(z.getAttribute('data-z')));
  });
  D.getElementById('pt-x').addEventListener('click', closeCard);
  card.addEventListener('click', function (ev) { if (ev.target === card) closeCard(); });
  D.addEventListener('keydown', function (ev) { if (ev.key === 'Escape' && !card.hidden) closeCard(); });
  if (sel) {
    try { var sv = localStorage.getItem('ec-pt:color'); if (sv && [].some.call(sel.options, function (o) { return o.value === sv; })) sel.value = sv; } catch (e) { /* off */ }
    sel.addEventListener('change', function () { paint(); try { localStorage.setItem('ec-pt:color', sel.value); } catch (e) { /* off */ } });
  }
  D.querySelectorAll('[data-view]').forEach(function (b) { b.addEventListener('click', function () { if (!b.disabled) setView(b.getAttribute('data-view')); }); });
  paint();

  // deep links: ?view=chem, #Sym, ?file=ID, ?sec=N (element badge / Periodic mode)
  var q = new URLSearchParams(location.search), target = null, cb = D.querySelector('[data-view=chem]');
  var v0 = q.get('view'); try { v0 = v0 || localStorage.getItem('ec-pt:view'); } catch (e) { /* off */ }
  if (v0 === 'chem' && cb && !cb.disabled) setView('chem');
  if (location.hash.length > 1) target = decodeURIComponent(location.hash.slice(1));
  function byFiles(test) {
    return loadCards().then(function (j) { return E.filter(function (e) { return (j.elements[e.sym] || { files: [] }).files.some(test); }); });
  }
  function mark(list) {
    list.forEach(function (e) { var t = estate.querySelector('.pt-el[data-sym="' + e.sym.replace(/"/g, '') + '"]'); if (t) t.classList.add('pt-hit'); });
    if (list[0]) { var t0 = estate.querySelector('.pt-el.pt-hit'); if (t0) t0.scrollIntoView({ block: 'nearest', inline: 'nearest' }); }
  }
  if (bySym[target]) openCard(target, false);
  else if (q.get('file')) {
    var fid = Number(q.get('file'));
    byFiles(function (f) { return f[0] === fid; }).then(function (l) { mark(l); if (l.length) openCard(l[0].sym, false); }, function () { /* no data */ });
  } else if (q.get('sec')) {
    var sec = Number(q.get('sec'));
    byFiles(function (f) { return f[3] === sec; }).then(function (l) { mark(l); if (l.length === 1) openCard(l[0].sym, false); }, function () { /* no data */ });
  }
})();
