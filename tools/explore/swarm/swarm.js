// swarm.js: the swarm ledger drawn by the Kuiper universes' engine. Reads runs/index.json from
// raw.githubusercontent.com (streamed, never copied), puts it in the engine's shape (swarm-data.js), hands it to
// repokuiper.js through body[data-json] and then registers one module on window.KUIPER (CONTRACT v1) for what the
// file universes do not have: status marks, the run's card, travel in to its ring, the reader, and the bars.
// It places nothing itself: swarm-data.js gives the engine each place (hex cell by c, wafer law on cj) as d.polar,
// and the engine draws, hits, flies and labels as it does on every universe.
(() => {
'use strict';
const S = window.SwarmData;
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const RM = matchMedia('(prefers-reduced-motion: reduce)').matches;
const FOLDER = S.swarmFolder(location.search);
const URL_IX = S.indexUrl(FOLDER);
const TAU = Math.PI * 2;

const st = { hold: false, ix: null, D: null, byId: {}, drawnSig: '', readAt: null, ready: false, phase: 0, K: null, pulseOn: false };
window.__swarm = st;

const hm = (t) => { const d = t ? new Date(t) : null; return d && !isNaN(d) ? d.toISOString().slice(11, 19) + 'Z' : 'unknown'; };
const when = (t, approx) => t ? esc(t.replace('T', ' ').replace(/:\d\d(\.\d+)?Z$/, 'Z')) + (approx ? ' &sim;' : '') : 'not recorded';
const sigOf = (ix) => (ix.runs || []).map((r) => r.id + ':' + r.k + ':' + (r.cluster || '') + ':' + (Array.isArray(r.notes) ? r.notes.length : 0)
  + ':' + (r.uses || []).join('+') + ':' + (r.used_by || []).join('+')).sort().join('|');

async function groupKey(label) {
  const h = new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode('group:' + label)));
  return ((h[0] << 24) >>> 0) + (h[1] << 16) + (h[2] << 8) + h[3];
}
async function readIndex() {
  const r = await fetch(URL_IX, { cache: 'no-store' });
  if (!r.ok) throw new Error('HTTP ' + r.status);
  const ix = await r.json();
  if (!ix || !Array.isArray(ix.runs)) throw new Error('not a swarm-runs.v1 ledger');
  return ix;
}
function adopt(ix) {
  st.ix = ix; st.readAt = new Date(); st.byId = {};
  for (const r of ix.runs) st.byId[r.id] = r;
}

// ------------------------------------------------------------------ start: ledger -> engine shape -> engine
async function start() {
  let ix;
  try { ix = await readIndex(); } catch (e) {
    const el = $('err'); el.hidden = false;
    el.textContent = 'The swarm ledger did not load from ' + URL_IX + ' (' + e.message + '). Nothing is drawn rather than something invented.';
    $('bars-sum').textContent = 'ledger not read'; $('sw-sum').textContent = 'ledger not read';
    return;
  }
  if (!(window.crypto && crypto.subtle)) { const el = $('err'); el.hidden = false; el.textContent = 'This browser cannot compute the ring keys (no crypto.subtle; open the page over https).'; return; }
  adopt(ix);
  const labels = S.clusterLabels(ix), keys = {};
  for (const l of labels) keys[l] = await groupKey(l);
  st.D = S.toUniverse(ix, (l) => keys[l], FOLDER);
  st.drawnSig = sigOf(ix);
  const c = st.D.counts;
  $('sw-sum').innerHTML = `${esc(st.D.repo)} &middot; ${c.runs} runs in ${c.clusters} clusters &middot; ${c.edges} edges &middot; tap a body`;
  $('sw-law').textContent = 'Law drawn: ' + st.D.law + '. Ledger law: ' + ((ix.law && ix.law.issued_key) || 'not stated') + ' (the issued key; not drawn here).';
  bars();
  document.body.dataset.json = URL.createObjectURL(new Blob([JSON.stringify(st.D)], { type: 'application/json' }));
  const s = document.createElement('script');
  s.src = 'repokuiper.js';
  s.onload = () => window.KUIPER.use('swarm', mod);
  s.onerror = () => { const el = $('err'); el.hidden = false; el.textContent = 'repokuiper.js (the Kuiper engine) did not load.'; };
  document.body.appendChild(s);
}

// ------------------------------------------------------------------ the module
function mod(K) {
  st.K = K;
  const D = K.D, A = K.arr, NB = K.NB, idOf = (i) => D.files[i][0], ixOf = {};
  for (let i = 0; i < NB; i++) ixOf[idOf(i)] = i;
  const run = (i) => st.byId[idOf(i)] || {};
  // size: twice the engine's own size for a file, so a run reads at galaxy scale on a phone (K.setStyler, CONTRACT v1)
  K.setStyler('swarm', () => ({ scale: 2 }));
  // names on, as the galaxy shows its repositories
  const nb = document.querySelector('#tools button[data-k="l"]'); if (nb && !nb.classList.contains('on')) nb.click();

  // camera: the home ring centred in the sky above the bars
  const barsTop = () => { const b = $('bars'); return b ? b.getBoundingClientRect().top : K.H; };
  function home(ms) {
    K.closeCard(); closeReader();
    const v = K.view(), top = K.safeTop, bot = Math.max(top + 120, barsTop());
    // the cells' bounding box (hex cells reach past the root's radius), fitted between the header and the bars
    let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    for (let f = 1; f < K.NF; f++) { x0 = Math.min(x0, A.fx[f] - A.fr[f]); x1 = Math.max(x1, A.fx[f] + A.fr[f]); y0 = Math.min(y0, A.fy[f] - A.fr[f]); y1 = Math.max(y1, A.fy[f] + A.fr[f]); }
    if (x0 > x1) { x0 = y0 = -A.fr[0]; x1 = y1 = A.fr[0]; }
    const s = Math.min(v.w * 0.96 / (x1 - x0), (bot - top) * 0.96 / (y1 - y0));
    const want = (top + bot) / 2;
    K.flyTo(0, (x0 + x1) / 2, (y0 + y1) / 2 + (v.cy - want) / s, s, ms);
  }
  K.addKey('h', () => { home(); return true; });
  K.addKey('Escape', () => { closeReader(); return false; });
  home(0);

  // status marks (never colour alone): drawn over the bodies, at least 3 px so they read at any zoom
  K.addOverlay('swarm-status', { z: 'over', keep: true, draw(g) {
    const vis = K.visibleBodies(), now = performance.now(), dc = K.arr.dcol;
    if (!st.hold) st.phase = RM ? 0 : (Math.sin(now / 900) + 1) / 2;   // a slow pulse, ~5.6 s a cycle; none with reduced motion
    st.pulseOn = !RM;
    g.lineWidth = 1.4;
    for (const i of vis) {
      const r = run(i), s = r.status, x = A.bsx[i], y = A.bsy[i], R = Math.max(3, A.bsr[i]), col = dc[i];
      if (s === 'active') {
        g.globalAlpha = RM ? 0.7 : 0.35 + 0.5 * st.phase; g.strokeStyle = col;
        g.beginPath(); g.arc(x, y, R + 3 + (RM ? 1.5 : 3 * st.phase), 0, TAU); g.stroke();
      } else if (s === 'queued') {
        g.globalAlpha = 1; g.fillStyle = '#000'; g.beginPath(); g.arc(x, y, R, 0, TAU); g.fill();
        g.strokeStyle = col; g.globalAlpha = 0.9; g.beginPath(); g.arc(x, y, R, 0, TAU); g.stroke();
      } else if (s === 'blocked' || s === 'stopped' || s === 'failed') {
        const q = R + 3; g.globalAlpha = 1; g.strokeStyle = '#fff'; g.lineWidth = 2;
        g.beginPath(); g.moveTo(x - q, y - q); g.lineTo(x + q, y + q); g.moveTo(x + q, y - q); g.lineTo(x - q, y + q); g.stroke();
        g.font = '11px ui-monospace,Menlo,monospace'; g.fillStyle = '#fff'; g.fillText(s, x + q + 3, y - q);
        g.lineWidth = 1.4;
      }
    }
    g.globalAlpha = 1;
  } });
  K.onFrame(() => !RM && st.ix && st.ix.runs.some((r) => r.status === 'active'));

  // the card: replaces the engine's file card on select (CONTRACT v1 'select' event)
  K.on('select', (i, moon) => { $('card').innerHTML = card(i, moon); });
  function link(path, label, kind) {
    const u = S.rawUrl(path);
    return u ? `<a href="${esc(u.url)}" data-read="${esc(path)}" data-kind="${esc(kind)}">${esc(label)}</a>` : '';
  }
  function card(i, moon) {
    const r = run(i), ro = D.roles[D.files[i][4]] || ['other', 'Other', '#7d8a96'], notes = S.notesOf(r), rec = S.recordPath(r.key);
    let h = '<button class="x" data-close aria-label="close">&#215;</button>';
    if (moon >= 0 && notes[moon]) {
      const n = notes[moon];
      h += `<h2>${esc(r.id)} turn ${n.n}</h2><div class="m">turn ${n.n} of ${notes.length} recorded &middot; ${when(n.t)} &middot; numbered when written, never renumbered</div>`
        + `<p class="note">${esc(n.text)}</p>`;
    } else {
      h += `<h2>${esc(r.id)}: ${esc(r.title || '')}</h2>`;
    }
    const m = S.minutes(r);
    h += `<div class="m"><span class="chip" style="background:${ro[2]}"></span>${esc(ro[1])} &middot; model ${esc(r.model || 'not recorded')} <span class="st">${esc(r.status || 'unknown')}</span></div>`
      + `<div class="m">cluster ${esc(r.cluster || 'none')} &middot; started ${when(r.started, r.approx)} &middot; ended ${r.ended ? when(r.ended, r.approx) : 'no end time recorded'}`
      + ` &middot; updated ${when(r.updated)} &middot; ${m == null ? 'minutes unknown' : m + ' min recorded'} &middot; ${notes.length} turns</div>`;
    if (r.summary) h += `<p class="syn">${esc(r.summary)}</p>`;
    if (Array.isArray(r.lessons) && r.lessons.length) h += `<div class="m">lessons (${r.lessons.length}):</div><ul class="les">${r.lessons.map((l) => `<li>${esc(l)}</li>`).join('')}</ul>`;
    h += `<div class="key">${esc(rec)}<br>ordinal k = ${D.files[i][2]} (sha256(key)[:32 bits]) &middot; seq ${r.seq == null ? 'unknown' : esc(r.seq)} (issued key)`
      + `<br>placed by c ${esc(D.ordinals.c[r.cluster])} (its cluster's hex cell) and cj ${esc(D.ordinals.cj[r.id])} (its place in the cell)${D.ordinals.recorded ? '' : ', derived'}</div>`;
    const list = (arr, label) => arr.length ? `<div class="m">${label} (${arr.length}):</div><ul>${arr.slice(0, 16).map((j) => `<li><a data-sel="${j}" href="#">${esc(idOf(j))}</a></li>`).join('')}${arr.length > 16 ? '<li>&hellip;</li>' : ''}</ul>` : '';
    h += list(A.bout[i], 'uses') + list(A.bin[i], 'used by');
    const p = r.product;
    let prod = '';
    if (p && p.repo) {
      const gh = 'https://github.com/' + p.repo;
      if (p.branch) prod += `<a href="${esc(gh + '/tree/' + encodeURIComponent(p.branch).replace(/%2F/g, '/'))}" rel="noopener">branch ${esc(p.branch)}</a>`;
      if (p.head) prod += `<a href="${esc(gh + '/commit/' + p.head)}" rel="noopener">commit ${esc(String(p.head).slice(0, 7))}</a>`;
    }
    h += '<div class="links">' + link(r.order, 'order page', 'order') + link(r.report, 'report page', 'report')
      + link(r.patch, 'patch', 'patch') + prod + link(rec, 'record', 'record')
      + `<a href="#" data-travel="${i}">travel in &#8594;</a></div>`;
    if (!r.report) h += '<div class="m">no report filed yet</div>';
    return h;
  }

  // travel in: fly the camera into the run's own ring (its moons), then open the reader on its report
  function travelIn(i, read) {
    const f = A.bfo[i], sc = 2;
    const top = K.safeTop, bot = K.H * 0.48;
    const s = 46 / (A.brw[i] * sc);              // the body ~46 px across: its moons (turns) ring it at 2-4 radii
    const want = (top + bot) / 2;
    $('card').hidden = true;
    K.flyTo(f, A.bx[i] - A.fx[f], A.by[i] - A.fy[f] + ((K.H + top) / 2 - want) / s, s);
    const r = run(i);
    if (read !== false) openReader(r.report || r.order, r.report ? 'report page' : 'order page', r);
  }
  st.travelIn = (id) => travelIn(ixOf[id]);
  st.select = (id) => { K.select(ixOf[id], -1); };
  st.screenOf = (id) => { const i = ixOf[id]; return [A.bsx[i], A.bsy[i]]; };
  st.index = (id) => ixOf[id];
  st.home = home;

  document.addEventListener('click', (e) => {
    const a = e.target.closest('[data-travel],[data-read],[data-run]'); if (!a) return;
    e.preventDefault();
    if (a.dataset.travel != null) travelIn(+a.dataset.travel);
    else if (a.dataset.read != null) { const i = K.sel; openReader(a.dataset.read, a.dataset.kind + ' page', i >= 0 ? run(i) : {}); }
    else if (a.dataset.run != null && ixOf[a.dataset.run] != null) { const i = ixOf[a.dataset.run]; closeReader(); K.select(i, -1); K.centreOn(i); }
  });
  st.ready = true;
}

// ------------------------------------------------------------------ reader (text fetched from the same source)
let readSeq = 0;
async function openReader(path, label, r) {
  const u = S.rawUrl(path), my = ++readSeq;
  $('reader').hidden = false;
  $('rd-title').textContent = (r && r.id ? r.id + ' ' : '') + label;
  $('rd-text').textContent = u ? 'reading ' + u.url + ' ...' : 'nothing recorded for this link.';
  $('rd-key').innerHTML = u ? `${esc(path)} &middot; <a href="${esc(u.url)}" rel="noopener">raw</a>` : '';
  if (!u) return;
  try {
    const res = await fetch(u.url, { cache: 'no-store' });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    let t = await res.text();
    if (my !== readSeq) return;
    t = S.pick(t, u.frag);
    $('rd-text').textContent = t.length > 400000 ? t.slice(0, 400000) + '\n\n[cut at 400,000 characters: open raw for the rest]' : t;
    $('rd-text').scrollTop = 0;
  } catch (e) {
    if (my === readSeq) $('rd-text').textContent = 'Could not read ' + u.url + ' (' + e.message + ').';
  }
}
function closeReader() { readSeq++; $('reader').hidden = true; }
$('rd-x').addEventListener('click', () => { closeReader(); if (st.K && st.K.sel >= 0) $('card').hidden = false; });

// ------------------------------------------------------------------ bars: active runs, elapsed ticking each second
function bars() {
  const ix = st.ix; if (!ix) return;
  const c = S.tally(ix), act = S.activeRuns(ix), now = Date.now();
  const gen = ix.generated ? hm(ix.generated) : 'unknown';
  $('bars-sum').innerHTML = `<b>${c.active}</b> active &middot; <b>${c.finished}</b> finished &middot; <b>${c.queued}</b> queued`
    + (c.marked ? ` &middot; <b>${c.marked}</b> blocked, stopped or failed` : '') + (c.other ? ` &middot; ${c.other} other` : '')
    + ` &middot; ledger written ${esc(gen)}`;
  const el = act.map((r) => { const a = r.started ? Date.parse(r.started) : NaN; return isNaN(a) ? null : now - a; });
  const max = Math.max(1, ...el.filter((x) => x != null));
  const rows = $('bars-rows');
  const html = act.map((r, j) => {
    const e = el[j], col = (S.ROLES.find((x) => x[0] === r.role) || S.ROLES[S.ROLES.length - 1])[2];
    const txt = e == null ? 'start unknown' : (r.approx ? '&sim;' : '') + S.elapsed(e);
    return `<li><button type="button" data-run="${esc(r.id)}" title="${esc(r.title || r.id)}"><span class="id">${esc(r.id)}</span>`
      + `<span class="track"><span class="fill" style="width:${e == null ? 0 : Math.max(1, Math.round(100 * e / max))}%;background:${col}"></span></span>`
      + `<span class="el${e == null ? ' unk' : ''}" data-started="${esc(r.started || '')}" data-approx="${r.approx ? 1 : 0}">${txt}</span></button></li>`;
  }).join('');
  rows.innerHTML = html;
  if (!act.length) rows.innerHTML = '<li class="m">no run is active in this ledger</li>';
}
function tick() {
  const now = Date.now();
  for (const s of document.querySelectorAll('#bars-rows .el[data-started]')) {
    const a = Date.parse(s.dataset.started); if (isNaN(a)) continue;
    s.innerHTML = (s.dataset.approx === '1' ? '&sim;' : '') + S.elapsed(now - a);
  }
}
setInterval(tick, 1000);
$('bars-tog').addEventListener('click', (e) => {
  const b = $('bars'), closed = b.classList.toggle('closed'); e.currentTarget.setAttribute('aria-expanded', String(!closed));
});

// re-read every 60 s and on becoming visible; statuses and bars update in place, new runs or turns offer a redraw
async function reread() {
  if (!st.ix) return;
  try {
    const ix = await readIndex(); adopt(ix); bars();
    if (st.K) st.K.redraw();
    const changed = sigOf(ix) !== st.drawnSig, b = $('sw-redraw');
    b.hidden = !changed;
    if (changed) b.textContent = 'the ledger has new runs, turns or edges: redraw';
  } catch (e) { $('bars-note').textContent = 'Re-read failed at ' + hm(new Date()) + ' (' + e.message + '); showing the ledger as last read. The ledger can lag by a few minutes.'; }
}
setInterval(reread, 60000);
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') reread(); });
$('sw-redraw').addEventListener('click', () => location.reload());
st.reread = reread;

start();
})();
