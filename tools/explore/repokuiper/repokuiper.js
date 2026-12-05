// repokuiper.js: one repository as a Kuiper universe. Vanilla canvas, no dependencies.
// POSITIONS ARE COMPUTED FROM THE ORDINAL, NEVER STORED. Each body's ordinal k is the first 32 bits
// of sha256(path); u = k/2^32 and theta = frac(k * golden ratio) * 2pi. A folder sits in its parent's
// annulus, a file in its folder's core. The same law is implemented in build.py (layout()), and the
// Playwright check compares the two. Motion is a time offset on theta, nothing more.
(() => {
'use strict';
const PHI = 0.6180339887498949, TAU = Math.PI * 2, R0 = 1000;
const CI = 0.44, CS = 0.40, CR = 0.24, W0 = 0.05, GA = 2.399963229728653;
const $ = (id) => document.getElementById(id);
const cv = $('sky'), g = cv.getContext('2d');
const IDX = document.body.dataset.index === '1';
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = (n) => n.toLocaleString('en-GB');

let D = null, NF = 0, NB = 0;
let fpar, fdepth, fth, fdr, fom, fx, fy, fr, fpath, fkids, fnfiles;   // folders
let bfo, bth, bdr, bom, bx, by, brw, bcol, breach, bentry, bout, bin;  // bodies
let fsub, fcol;                                                         // level of detail per folder
// Frame budget (large repositories, e.g. ~2,400 files): a folder whose ring is smaller than lodPx on screen is drawn
// as one dot. lodPx grows while frames take longer than BUDGET_MS and shrinks back when frames are quick.
const LOD_MIN = 7, LOD_MAX = 48, BUDGET_MS = 24;  // ~40 frames a second
let lodPx = LOD_MIN, emaMs = 0, lastSig = '';
let W = 0, H = 0, DPR = 1, safeTop = 0;
const cam = { x: 0, y: 0, s: 1 };
let follow = 0, focus = 0, home = 0;
let t = 0, paused = matchMedia('(prefers-reduced-motion: reduce)').matches, last = performance.now();
let showEdges = false, showNames = IDX, xray = false, sel = -1, selMoon = -1, tween = null;
const drawMs = [], dtMs = [];

// ------------------------------------------------------------------ the law
const key2u = (k) => k / 4294967296;
const key2th = (k) => ((k * PHI) % 1) * TAU;
const omega = (rel) => W0 / Math.sqrt(0.15 + rel);

function prepare(d) {
  D = d; NF = d.folders.length; NB = d.files.length;
  const [FI, FS] = d.band || [0.04, 0.34];
  fpar = new Int32Array(NF); fdepth = new Int32Array(NF); fth = new Float64Array(NF); fdr = new Float64Array(NF);
  fom = new Float64Array(NF); fx = new Float64Array(NF); fy = new Float64Array(NF); fr = new Float64Array(NF);
  fpath = []; fkids = []; fnfiles = new Int32Array(NF);
  for (let i = 0; i < NF; i++) {
    const [name, p, k] = d.folders[i];
    fpar[i] = p; fkids.push([]);
    if (p < 0) { fr[i] = R0; fpath.push(''); continue; }
    fdepth[i] = fdepth[p] + 1; fr[i] = fr[p] * CR;
    fth[i] = key2th(k); fdr[i] = CI + CS * Math.sqrt(key2u(k)); fom[i] = omega(fdr[i]);
    fpath.push(fpath[p] ? fpath[p] + '/' + name : name); fkids[p].push(i);
  }
  bfo = new Int32Array(NB); bth = new Float64Array(NB); bdr = new Float64Array(NB); bom = new Float64Array(NB);
  bx = new Float64Array(NB); by = new Float64Array(NB); brw = new Float64Array(NB);
  bcol = []; breach = new Uint8Array(NB); bentry = new Uint8Array(NB); bout = []; bin = [];
  for (let i = 0; i < NB; i++) {
    const f = d.files[i];
    bfo[i] = f[1]; fnfiles[f[1]]++;
    bth[i] = key2th(f[2]); bdr[i] = FI + FS * Math.sqrt(key2u(f[2])); bom[i] = omega(bdr[i]);
    const sq = Math.sqrt(Math.max(1, f[3]));
    brw[i] = IDX ? R0 * 0.006 * Math.min(7, Math.max(0.6, sq / 20)) : fr[f[1]] * 0.018 * Math.min(4, Math.max(0.45, sq / 8));
    bcol.push((d.roles[f[4]] || ['', '', '#4c5a65'])[2]);
    breach[i] = f[5] & 1; bentry[i] = (f[5] & 2) ? 1 : 0; bout.push([]); bin.push([]);
  }
  for (const [a, b] of d.edges) { bout[a].push(b); bin[b].push(a); }
  // level of detail: each folder's file count (its whole subtree) and most common body colour, so a folder too
  // small on screen is drawn as one dot instead of its files
  fsub = new Int32Array(NF); fcol = new Array(NF).fill('#a6adbb');
  const tally = []; for (let i = 0; i < NF; i++) tally.push({});
  for (let i = 0; i < NB; i++) { let f = bfo[i]; while (f >= 0) { fsub[f]++; tally[f][bcol[i]] = (tally[f][bcol[i]] || 0) + 1; f = fpar[f]; } }
  for (let i = 0; i < NF; i++) { let best = 0; for (const c in tally[i]) if (tally[i][c] > best) { best = tally[i][c]; fcol[i] = c; } }
  home = 0;
  while (fnfiles[home] === 0 && fkids[home].length === 1) home = fkids[home][0];
}

function place(time) {
  for (let i = 1; i < NF; i++) {
    const p = fpar[i], a = fth[i] + fom[i] * time, d = fr[p] * fdr[i];
    fx[i] = fx[p] + d * Math.cos(a); fy[i] = fy[p] + d * Math.sin(a);
  }
  for (let i = 0; i < NB; i++) {
    const f = bfo[i], a = bth[i] + bom[i] * time, d = fr[f] * bdr[i];
    bx[i] = fx[f] + d * Math.cos(a); by[i] = fy[f] + d * Math.sin(a);
  }
}
const bodyPath = (i) => (fpath[bfo[i]] ? fpath[bfo[i]] + '/' : '') + D.files[i][0];

// ------------------------------------------------------------------ camera
function view() {                        // the safe rectangle: below the header, above a phone card
  const card = $('card');
  const narrow = W < 760;
  const bottom = (!card.hidden && narrow) ? H - card.offsetHeight : H;
  const right = (!card.hidden && !narrow) ? W - card.offsetWidth - 24 : W;
  return { cx: right / 2, cy: (safeTop + bottom) / 2, w: right, h: Math.max(80, bottom - safeTop) };
}
const camX = () => fx[follow] + cam.x, camY = () => fy[follow] + cam.y;
function toScreen(wx, wy, v) { return [(wx - camX()) * cam.s + v.cx, (wy - camY()) * cam.s + v.cy]; }
function toWorld(sx, sy, v) { return [(sx - v.cx) / cam.s + camX(), (sy - v.cy) / cam.s + camY()]; }
function refollow(i) { cam.x += fx[follow] - fx[i]; cam.y += fy[follow] - fy[i]; follow = i; }
function fitScale(i) { const v = view(); return Math.min(v.w, v.h) * 0.46 / fr[i]; }
function flyTo(folder, ox, oy, s, ms) {
  refollow(folder);
  tween = { t0: performance.now(), ms: ms == null ? 650 : ms, x0: cam.x, y0: cam.y, l0: Math.log(cam.s), x1: ox, y1: oy, l1: Math.log(s) };
}
function travel(i) { focus = i; flyTo(i, 0, 0, fitScale(i)); crumb(); }
function pullBack() {
  travel(focus > 0 ? fpar[focus] : 0);
}
function stepTween(now) {
  if (!tween) return;
  let k = Math.min(1, (now - tween.t0) / tween.ms); const e = k < 0.5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
  cam.x = tween.x0 + (tween.x1 - tween.x0) * e; cam.y = tween.y0 + (tween.y1 - tween.y0) * e;
  cam.s = Math.exp(tween.l0 + (tween.l1 - tween.l0) * e);
  if (k >= 1) tween = null;
}

// ------------------------------------------------------------------ drawing
const STARS = (() => { let s = 2463534242; const r = () => ((s ^= s << 13, s ^= s >>> 17, s ^= s << 5) >>> 0) / 4294967296; const a = []; for (let i = 0; i < 260; i++) a.push([r(), r(), r(), r()]); return a; })();

function moonsOf(i, sx, sy, r) {
  const sigs = D.files[i][11] || [], out = [];
  for (let j = 0; j < sigs.length; j++) {
    const ring = r * (1.9 + 0.75 * (j % 4)) + 4;
    const a = j * GA + t * (0.6 / (1 + (j % 4)));
    out.push([sx + ring * Math.cos(a), sy + ring * Math.sin(a), Math.max(1.4, r * 0.12)]);
  }
  return out;
}

function draw() {
  const v = view();
  g.globalCompositeOperation = 'source-over'; g.globalAlpha = 1;
  g.fillStyle = '#000'; g.fillRect(0, 0, W, H);
  // stars: fixed by a seeded generator, drifting with the camera for depth
  const ox = camX() * cam.s * 0.004, oy = camY() * cam.s * 0.004;
  g.fillStyle = '#fff';
  for (const [a, b, c, d] of STARS) {
    const x = ((a * W - ox * (0.3 + c)) % W + W) % W, y = ((b * H - oy * (0.3 + c)) % H + H) % H;
    g.globalAlpha = 0.15 + 0.35 * c * (0.7 + 0.3 * Math.sin(t * 0.7 + d * 40));
    g.fillRect(x, y, c > 0.85 ? 1.5 : 1, c > 0.85 ? 1.5 : 1);
  }
  // orbits: every folder is a ring around its own centre
  g.lineWidth = 1;
  let labels = 0;
  for (let i = 0; i < NF; i++) {
    const R = fr[i] * cam.s; if (R < 3) continue;
    const [sx, sy] = toScreen(fx[i], fy[i], v);
    if (sx + R < 0 || sx - R > W || sy + R < 0 || sy - R > H) continue;
    if (R > 6 * Math.max(W, H) && i !== focus) continue;
    const isF = i === focus;
    g.globalAlpha = isF ? 0.55 : Math.min(0.3, 0.08 + R / 1500);
    g.strokeStyle = isF ? '#00ffff' : '#a6adbb';
    g.beginPath(); g.arc(sx, sy, R, 0, TAU); g.stroke();
    if (i > 0 && R > (showNames ? 26 : 60) && labels < 120) {
      labels++;
      g.globalAlpha = isF ? 0.95 : 0.7; g.fillStyle = isF ? '#00ffff' : '#a6adbb';
      g.font = '11px ui-monospace,Menlo,monospace'; g.textAlign = 'center';
      g.fillText(D.folders[i][0] + '/', sx, Math.max(safeTop + 12, sy - R - 4));
    }
  }
  g.textAlign = 'left';
  // edges, on demand, plus the selected body's own edges always: one path per style, culled to the screen
  const onScr = (x, y) => x > -40 && x < W + 40 && y > -40 && y < H + 40;
  const arcs = (pairs, col, alpha, w, cull) => {  // small paths (48 curves): one huge path rasterises slower
    g.globalAlpha = alpha; g.strokeStyle = col; g.lineWidth = w;
    let n = 0; g.beginPath();
    for (const [a, b] of pairs) {
      if (cull && collapsed(bfo[a]) && collapsed(bfo[b])) continue;  // both ends inside folders drawn as dots
      const [x1, y1] = toScreen(bx[a], by[a], v), [x2, y2] = toScreen(bx[b], by[b], v);
      if (cull && !onScr(x1, y1) && !onScr(x2, y2)) continue;
      g.moveTo(x1, y1); g.quadraticCurveTo((x1 + x2) / 2 - (y2 - y1) * 0.18, (y1 + y2) / 2 + (x2 - x1) * 0.18, x2, y2);
      if (++n % 48 === 0) { g.stroke(); g.beginPath(); }
    }
    g.stroke();
  };
  if (showEdges) arcs(D.edges, '#66ccff', 0.14, 1, true);
  if (sel >= 0) { arcs(bout[sel].map((b) => [sel, b]), '#66ccff', 0.85, 1.4, false); arcs(bin[sel].map((a) => [a, sel]), '#00ffff', 0.85, 1.4, false); }
  g.lineWidth = 1;
  // bodies: a folder smaller than lodPx on screen is one dot (level of detail); the rest are batched by colour
  if (xray) g.globalCompositeOperation = 'lighter';
  const fsmall = new Uint8Array(NF);
  for (let i = 0; i < NF; i++) {
    const p = fpar[i];
    if ((p >= 0 && fsmall[p]) || fr[i] * cam.s >= lodPx || i === focus) { if (p >= 0 && fsmall[p]) fsmall[i] = 2; continue; }
    fsmall[i] = 1;  // drawn as one dot (2 = inside a folder already drawn as a dot)
    if (!fsub[i]) continue;
    const [sx, sy] = toScreen(fx[i], fy[i], v);
    if (sx < -20 || sx > W + 20 || sy < -20 || sy > H + 20) continue;
    g.globalAlpha = xray ? 0.5 : 0.75; g.fillStyle = fcol[i];
    const r = Math.max(1.2, Math.min(fr[i] * cam.s * 0.5, 1 + Math.sqrt(fsub[i]) * 0.6));
    g.beginPath(); g.arc(sx, sy, r, 0, TAU); g.fill();
  }
  let names = 0; const big = [], buckets = {}, rings = [], labels2 = [];
  for (let i = 0; i < NB; i++) {
    if (fsmall[bfo[i]] && sel !== i) continue;
    const [sx, sy] = toScreen(bx[i], by[i], v);
    const r = Math.max(0.9, brw[i] * cam.s);
    if (sx < -r - 60 || sx > W + r + 60 || sy < -r - 60 || sy > H + r + 60) continue;
    const k = bcol[i] + (xray ? 'x' : breach[i] ? '1' : '0');
    (buckets[k] || (buckets[k] = [])).push(sx, sy, r);
    if (bentry[i] && r > 2.5) rings.push(sx, sy, r);
    if (r > 9 && !IDX) big.push([i, sx, sy, r]);
    if (((showNames && r > 2.5) || r > 13) && names++ < 260) labels2.push(i, sx, sy, r);
  }
  for (const k in buckets) {
    const a = buckets[k], m = k.slice(-1);
    g.globalAlpha = m === 'x' ? 0.5 : m === '1' ? 1 : 0.3; g.fillStyle = k.slice(0, -1); g.beginPath();
    for (let j = 0; j < a.length; j += 3) {
      const sx = a[j], sy = a[j + 1], r = a[j + 2];
      if (r < 1.6) g.rect(sx - r, sy - r, 2 * r, 2 * r); else { g.moveTo(sx + r, sy); g.arc(sx, sy, r, 0, TAU); }
    }
    g.fill();
  }
  if (rings.length) {
    g.globalAlpha = 0.6; g.strokeStyle = '#00ffff'; g.beginPath();
    for (let j = 0; j < rings.length; j += 3) { g.moveTo(rings[j] + rings[j + 2] + 2.5, rings[j + 1]); g.arc(rings[j], rings[j + 1], rings[j + 2] + 2.5, 0, TAU); }
    g.stroke();
  }
  g.font = '11px ui-monospace,Menlo,monospace'; g.fillStyle = '#fff';
  // Labels never overlap: biggest bodies (and the selected one) first; a label that would collide with one already
  // drawn is left out until the user zooms in and the bodies spread apart.
  const order = [];
  for (let j = 0; j < labels2.length; j += 4) order.push(j);
  order.sort((a, b) => (labels2[b] === sel) - (labels2[a] === sel) || labels2[b + 3] - labels2[a + 3]);
  const placed = [];
  for (const j of order) {
    const i = labels2[j], text = D.files[i][0], x = labels2[j + 1] + labels2[j + 3] + 4, y = labels2[j + 2] + 4;
    const w = g.measureText(text).width, box = [x - 2, y - 11, x + w + 2, y + 3];
    if (placed.some((p) => box[0] < p[2] && box[2] > p[0] && box[1] < p[3] && box[3] > p[1])) continue;
    placed.push(box); g.globalAlpha = breach[i] ? 0.9 : 0.55; g.fillText(text, x, y);
  }
  g.globalCompositeOperation = 'source-over';
  // moons: the functions of any body big enough to hold them
  for (const [i, sx, sy, r] of big.slice(0, 40)) {
    const ms = moonsOf(i, sx, sy, r);
    g.fillStyle = bcol[i];
    for (let j = 0; j < ms.length; j++) {
      g.globalAlpha = (sel === i && selMoon === j) ? 1 : 0.75;
      g.beginPath(); g.arc(ms[j][0], ms[j][1], ms[j][2], 0, TAU); g.fill();
      if (r > 34 && j < 40) { g.globalAlpha = 0.7; g.fillStyle = '#a6adbb'; g.font = '10px ui-monospace,Menlo,monospace'; g.fillText(D.files[i][11][j].split('(')[0], ms[j][0] + 4, ms[j][1] + 3); g.fillStyle = bcol[i]; }
    }
  }
  if (sel >= 0) {
    const [sx, sy] = toScreen(bx[sel], by[sel], v), r = Math.max(0.9, brw[sel] * cam.s);
    g.globalAlpha = 1; g.strokeStyle = '#fff'; g.lineWidth = 1.5; g.beginPath(); g.arc(sx, sy, r + 5, 0, TAU); g.stroke(); g.lineWidth = 1;
  }
  g.globalAlpha = 1;
}

function frame(now) {
  const dt = Math.min(100, now - last); last = now;
  if (!paused) t += dt / 1000;
  stepTween(now);
  // nothing moves while paused: skip the frame unless the camera, the selection or a toggle changed
  const sig = [t, cam.x, cam.y, cam.s, follow, focus, sel, selMoon, showEdges, showNames, xray, W, H, safeTop].join();
  if (sig !== lastSig || tween) {
    lastSig = sig;
    const t0 = performance.now();
    place(t); draw();
    const ms = performance.now() - t0;
    drawMs.push(ms); dtMs.push(dt);
    if (drawMs.length > 600) { drawMs.shift(); dtMs.shift(); }
    // frame budget: the frame interval includes the GPU/raster time the draw call itself does not show
    const cost = Math.max(ms, dt);
    emaMs = emaMs ? emaMs * 0.9 + cost * 0.1 : cost;
    if (emaMs > BUDGET_MS && lodPx < LOD_MAX) lodPx = Math.min(LOD_MAX, lodPx * 1.15);
    else if (emaMs < BUDGET_MS * 0.6 && lodPx > LOD_MIN) lodPx = Math.max(LOD_MIN, lodPx / 1.05);
  }
  requestAnimationFrame(frame);
}

// ------------------------------------------------------------------ hit testing and cards
// a folder drawn as one dot (level of detail): its files are not drawn, so they cannot be tapped
const collapsed = (f) => f !== focus && fr[f] * cam.s < lodPx;
function hit(sx, sy) {
  const v = view();
  let best = -1, bd = 1e9, moon = -1;
  for (let i = 0; i < NB; i++) {
    if (collapsed(bfo[i]) && i !== sel) continue;
    const [x, y] = toScreen(bx[i], by[i], v), r = Math.max(0.9, brw[i] * cam.s);
    if (r > 9 && !IDX) {
      const ms = moonsOf(i, x, y, r);
      for (let j = 0; j < ms.length; j++) { const dm = Math.hypot(ms[j][0] - sx, ms[j][1] - sy); if (dm < Math.max(8, ms[j][2] + 4) && dm < bd) { bd = dm; best = i; moon = j; } }
    }
    const d = Math.hypot(x - sx, y - sy);
    if (d < Math.max(r + 6, 16) && d - r < bd) { bd = Math.max(0, d - r); best = i; moon = -1; }
  }
  return [best, moon];
}
function folderAt(sx, sy) {
  const v = view(); let best = -1, bdep = -1, bd = 1e9;
  for (let i = 1; i < NF; i++) {
    const R = fr[i] * cam.s, dot = collapsed(i) && fsub[i] > 0 && !(fpar[i] >= 0 && collapsed(fpar[i]));
    if (R < 14 && !dot) continue;
    const [x, y] = toScreen(fx[i], fy[i], v), d = Math.hypot(x - sx, y - sy);
    if (d <= Math.max(R, dot ? 16 : 0) && (fdepth[i] > bdep || (fdepth[i] === bdep && d < bd))) { best = i; bdep = fdepth[i]; bd = d; }
  }
  return best;
}
function tap(sx, sy) {
  const [i, m] = hit(sx, sy);
  if (i >= 0) { select(i, m); return; }
  const f = folderAt(sx, sy);
  if (f >= 0 && f !== focus) { closeCard(); travel(f); return; }
  closeCard();
}
function role(i) { return D.roles[D.files[i][4]] || ['other', 'Other', '#4c5a65']; }
function select(i, moon) {
  sel = i; selMoon = moon == null ? -1 : moon;
  const f = D.files[i], c = $('card'), base = D.base, ro = role(i);
  let h = '<button class="x" data-close>&#215;</button>';
  if (IDX) {
    h += `<h2>${esc(f[0])}</h2><div class="m"><span class="chip" style="background:${ro[2]}"></span>mostly ${esc(ro[1])}</div>`
      + `<p class="syn">${esc(f[8])}</p><div class="key">${esc(f[0])}@${esc(f[15].slice(0, 12))} &middot; ordinal k = ${f[2]}</div>`
      + `<div class="links"><a href="${esc(f[14])}"><b>open its Kuiper &#8594;</b></a><a href="${esc(base + f[6])}">repository page</a>`
      + `<a href="${esc(D.gh + '/' + f[0] + '/tree/' + f[15])}" rel="noopener">GitHub</a></div>`;
  } else {
    const p = bodyPath(i), lines = f[3], commit = D.commit;
    const ghf = `${D.gh}/blob/${commit}/${p.split('/').map(encodeURIComponent).join('/')}`;
    const fl = [f[12], fmt(lines) + ' lines', (f[5] & 1) ? 'reachable' : 'unreached', (f[5] & 2) ? 'entry point' : '', (f[5] & 4) ? 'pure' : '',
      f[10] ? 'reached from ' + fmt(f[10]) + ' entries' : '', f[13] && f[13] !== 'unknown' && !f[13].startsWith('unreached') ? f[13].replace(/_/g, ' ') : ''].filter(Boolean).join(' &middot; ');
    if (moon >= 0) {
      h += `<h2>${esc(f[11][moon])}</h2><div class="m">function ${moon + 1} of ${f[11].length} in <b>${esc(f[0])}</b> (from the signatures)</div>`;
    } else {
      h += `<h2>${esc(f[7])}</h2>`;
    }
    h += `<div class="m"><span class="chip" style="background:${ro[2]}"></span>${esc(ro[1])}</div>`
      + `<p class="syn">${esc(f[8])}</p>`
      + `<div class="key">${esc(D.repo)}@${commit.slice(0, 12)} ${esc(p)}:1-${lines}<br>blob ${f[9] ? esc(f[9]) : '<span class="m">not read: no clone holds this commit</span>'}<br>ordinal k = ${f[2]} (sha256(path)[:32 bits])</div>`
      + `<div class="m">${fl}${f[11].length ? ' &middot; ' + f[11].length + ' functions' : ''}</div>`;
    const list = (arr, label) => arr.length ? `<div class="m">${label} (${arr.length}):</div><ul>${arr.slice(0, 12).map((j) => `<li><a data-sel="${j}" href="#">${esc(bodyPath(j))}</a></li>`).join('')}${arr.length > 12 ? '<li>&hellip;</li>' : ''}</ul>` : '';
    h += list(bout[i], 'uses') + list(bin[i], 'used by');
    h += `<div class="links">${f[6] ? `<a href="${esc(base + f[6])}">section page</a>` : ''}<a href="${esc(ghf + '#L1-L' + lines)}" rel="noopener">GitHub</a>`
      + `<a href="${esc(base + D.repo_page)}">repository page</a><a href="#" data-go="${bfo[i]}">travel in &#8594;</a></div>`;
  }
  c.innerHTML = h; c.hidden = false;
}
function closeCard() { sel = -1; selMoon = -1; $('card').hidden = true; }
function centreOn(i) {
  const f = bfo[i];
  focus = f; crumb();
  place(t);
  const s = Math.max(fitScale(f), 30 / Math.max(1e-9, brw[i]) / 4);
  flyTo(f, bx[i] - fx[f], by[i] - fy[f], Math.min(s, fitScale(f) * 6));
}

// ------------------------------------------------------------------ chrome
function crumb() {
  const parts = []; let i = focus; while (i >= 0) { parts.unshift(i); i = fpar[i]; }
  $('crumb').innerHTML = parts.map((j) => `<a data-go="${j}">${esc(j === 0 ? (D.repo || 'all repositories') : D.folders[j][0])}</a>`).join(' / ')
    + ` <span style="color:#a6adbb">&middot; ${fmt(countUnder(focus))} bodies here</span>`;
}
function countUnder(i) { let n = fnfiles[i]; for (const k of fkids[i]) n += countUnder(k); return n; }
function setOn(k, on) { const b = document.querySelector(`#tools button[data-k="${k}"]`); if (b) b.classList.toggle('on', on); }
function key(k, ev) {
  switch (k) {
    case 'Backspace': if (ev) ev.preventDefault(); closeCard(); pullBack(); break;
    case 'Escape': closeCard(); $('find').hidden = true; $('help').hidden = true; break;
    case 'h': closeCard(); focus = home; travel(home); break;
    case 'e': showEdges = !showEdges; setOn('e', showEdges); break;
    case 'l': showNames = !showNames; setOn('l', showNames); break;
    case 'x': xray = !xray; setOn('x', xray); break;
    case 'p': paused = !paused; setOn('p', paused); break;
    case 'f': { const f = $('find'); f.hidden = !f.hidden; setOn('f', !f.hidden); if (!f.hidden) { fill(''); $('q').value = ''; $('q').focus(); } break; }
    case '?': $('help').hidden = !$('help').hidden; break;
    case '+': case '=': zoomAt(W / 2, H / 2, 1.4); break;
    case '-': zoomAt(W / 2, H / 2, 1 / 1.4); break;
    default: return false;
  }
  return true;
}
function fill(q) {
  q = q.toLowerCase(); const out = [];
  for (let i = 0; i < NB && out.length < 300; i++) {
    const p = IDX ? D.files[i][0] : bodyPath(i);
    if (!q || p.toLowerCase().includes(q) || D.files[i][7].toLowerCase().includes(q)) out.push(`<li data-sel="${i}">${esc(p)} <span>${fmt(D.files[i][3])}</span></li>`);
  }
  $('list').innerHTML = out.join('') || '<li><span>nothing matches</span></li>';
}
function zoomAt(sx, sy, f) {
  tween = null; const v = view();
  const [wx, wy] = toWorld(sx, sy, v);
  cam.s = Math.min(1e7, Math.max(1e-4, cam.s * f));
  const [wx2, wy2] = toWorld(sx, sy, v); cam.x += wx - wx2; cam.y += wy - wy2;
}
function resize() {
  DPR = Math.min(2, window.devicePixelRatio || 1);
  W = window.innerWidth; H = window.innerHeight;
  cv.width = Math.round(W * DPR); cv.height = Math.round(H * DPR);
  g.setTransform(DPR, 0, 0, DPR, 0, 0);
  safeTop = $('hud').offsetHeight;
  for (const id of ['find', 'help']) $(id).style.top = (safeTop + 4) + 'px';
}

// ------------------------------------------------------------------ input: touch first
const pts = new Map(); let drag = null, pinch = null;
cv.addEventListener('pointerdown', (e) => {
  cv.setPointerCapture(e.pointerId); pts.set(e.pointerId, [e.clientX, e.clientY]);
  if (pts.size === 1) drag = { x: e.clientX, y: e.clientY, cx: cam.x, cy: cam.y, t: performance.now(), moved: false };
  else if (pts.size === 2) {
    const [a, b] = [...pts.values()]; drag = null; tween = null;
    pinch = { d: Math.hypot(a[0] - b[0], a[1] - b[1]), s: cam.s, mx: (a[0] + b[0]) / 2, my: (a[1] + b[1]) / 2 };
  }
});
cv.addEventListener('pointermove', (e) => {
  if (!pts.has(e.pointerId)) return;
  pts.set(e.pointerId, [e.clientX, e.clientY]);
  if (pinch && pts.size >= 2) {
    const [a, b] = [...pts.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]);
    const mx = (a[0] + b[0]) / 2, my = (a[1] + b[1]) / 2;
    zoomAt(pinch.mx, pinch.my, pinch.s * d / Math.max(1, pinch.d) / cam.s);
    cam.x -= (mx - pinch.mx) / cam.s; cam.y -= (my - pinch.my) / cam.s; pinch.mx = mx; pinch.my = my;
  } else if (drag) {
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if (!drag.moved && Math.hypot(dx, dy) > 7) { drag.moved = true; tween = null; drag.cx = cam.x - 0; drag.cy = cam.y; drag.x = e.clientX; drag.y = e.clientY; return; }
    if (drag.moved) { cam.x = drag.cx - dx / cam.s; cam.y = drag.cy - dy / cam.s; }
  }
});
const up = (e) => {
  if (!pts.has(e.pointerId)) return;
  pts.delete(e.pointerId);
  if (drag && !drag.moved && e.type === 'pointerup' && performance.now() - drag.t < 600) tap(e.clientX, e.clientY);
  if (pts.size < 2) pinch = null;
  if (pts.size === 1) { const [p] = [...pts.values()]; drag = { x: p[0], y: p[1], cx: cam.x, cy: cam.y, t: 0, moved: true }; } else if (pts.size === 0) drag = null;
};
cv.addEventListener('pointerup', up); cv.addEventListener('pointercancel', up);
cv.addEventListener('wheel', (e) => { e.preventDefault(); zoomAt(e.clientX, e.clientY, Math.exp(-e.deltaY * (e.deltaMode ? 0.05 : 0.0015))); }, { passive: false });
window.addEventListener('keydown', (e) => {
  if (e.target && e.target.id === 'q') { if (e.key === 'Escape') key('Escape'); return; }
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  key(e.key, e);
});
document.addEventListener('click', (e) => {
  const el = e.target.closest('[data-k],[data-close],[data-sel],[data-go]'); if (!el) return;
  if (el.dataset.k) { key(el.dataset.k); return; }
  e.preventDefault();
  if (el.hasAttribute('data-close')) closeCard();
  else if (el.dataset.sel != null) { const i = +el.dataset.sel; $('find').hidden = true; setOn('f', false); select(i, -1); centreOn(i); }
  else if (el.dataset.go != null) { travel(+el.dataset.go); }
});
$('q').addEventListener('input', (e) => fill(e.target.value));
window.addEventListener('resize', resize);

// ------------------------------------------------------------------ self-test surface (read by the Playwright check)
const pct = (a, p) => { const s = [...a].sort((x, y) => x - y); return s.length ? s[Math.min(s.length - 1, Math.floor(p * s.length))] : 0; };
window.__rk = {
  ready: false,
  layout0() { place(0); const r = { folders: [], files: [] }; for (let i = 0; i < NF; i++) r.folders.push([fx[i], fy[i], fr[i]]); for (let i = 0; i < NB; i++) r.files.push([bx[i], by[i]]); place(t); return r; },
  screenOf(i) { place(t); return toScreen(bx[i], by[i], view()); },
  visible() { const v = view(), out = []; place(t); for (let i = 0; i < NB; i++) { if (collapsed(bfo[i])) continue; const [x, y] = toScreen(bx[i], by[i], v); if (x > 10 && x < W - 10 && y > safeTop + 10 && y < H - 10) out.push([i, brw[i] * cam.s]); } return out; },
  lod() { return { px: lodPx, ema: emaMs }; },
  stats() { return { frames: drawMs.length, draw_mean: drawMs.reduce((a, b) => a + b, 0) / Math.max(1, drawMs.length), draw_p95: pct(drawMs, 0.95), dt_mean: dtMs.reduce((a, b) => a + b, 0) / Math.max(1, dtMs.length), dt_p95: pct(dtMs, 0.95) }; },
  bench(n) { const a = []; for (let k = 0; k < n; k++) { const t0 = performance.now(); t += 1 / 60; place(t); draw(); a.push(performance.now() - t0); } return { frames: n, mean: a.reduce((x, y) => x + y, 0) / n, p50: pct(a, 0.5), p95: pct(a, 0.95) }; },
  pause(on) { paused = on; setOn('p', paused); },
  select, travel, get sel() { return sel; }, get focus() { return focus; }, get N() { return NB; },
};

const src = document.body.dataset.json;
fetch(src).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); }).then((d) => {
  prepare(d); resize(); place(0);
  focus = home; follow = home; cam.s = fitScale(home); crumb();
  setOn('l', showNames); setOn('p', paused);
  requestAnimationFrame((n) => { last = n; frame(n); });
  window.__rk.ready = true;
}).catch((e) => {
  const el = $('err'); el.hidden = false;
  el.textContent = src + ' did not load (' + e.message + '). The universe will not invent its bodies. Serve this folder over http; file:// blocks fetch.';
});
})();
