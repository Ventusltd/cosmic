"""Rendered-pixel text legibility for the Drone View chrome (UI2 lane LEGIBILITY, KERNING-23; for UI2-LEAD).

Why: the declutter gate's old contrast check composited only CSS *background* layers over a flat backdrop, so a
near-transparent glass HUD (10-20 % alpha) always failed over bright imagery, even when a tight dark halo made the
text perfectly readable, and a halo it guessed from the text-shadow string could pass text that is not readable.
This module measures what is actually painted.

How (per backdrop):
  1. The flight canvas is hidden and a deterministic, seeded imagery texture is put under all chrome (bright:
     cloud/concrete/sunlit fields; dark: woodland/night; mixed: urban patchwork of both). Backdrop-filter blur and
     saturate on the glass act on it for real.
  2. Four screenshots: as drawn (A1), every text fill forced to pure red (R), then pure green (G), as drawn again (A2).
     -webkit-text-fill-color changes only glyph fill, not text-shadow, borders or backgrounds, so per pixel
     coverage = ((R.r - G.r) + (G.g - R.g)) / 510 is exactly how much glyph ink covers it. Pixels that differ between A1
     and A2 (live readouts, carets) are excluded.
  3. For each text-bearing element, inside the client rects of its own text nodes: the glyph core is coverage >=
     60 % of the element's peak; the local backdrop ring is the glyph-free pixels 0.5-2.5 CSS px from any glyph
     (where a halo, plate or bare glass actually sits). Text luminance is the median of the core in A1; backdrop
     luminance is the 85th percentile of the ring in the direction of the text (the brightest 15 % behind light text
     are forgiven, as WCAG forgives isolated texture). The ratio uses WCAG 2.x relative luminance and must reach 4.5:1
     (3:1 for large text: 24 px, or 18.66 px bold).

The analysis runs in a blank page of the same browser (canvas getImageData), so it needs Playwright only: no numpy,
no Pillow. Canvas map labels are not DOM text and are covered by test_pilot_legibility.py's label tests instead.
"""
from __future__ import annotations

import base64

BACKDROPS = ('bright', 'dark')            # the gate default: imagery can be cloud-bright or night-dark
ALL_BACKDROPS = ('bright', 'dark', 'mixed')
RING_IN, RING_OUT = 0.5, 2.5              # CSS px from the glyph edge: where the local backdrop is read
CORE = 0.6                                # glyph core: coverage >= CORE x the element's peak coverage
PCT = 0.85                                # backdrop percentile taken in the direction of the text
MIN_CORE = 6                              # fewer core pixels than this (device px) = not measurable

INSTALL_JS = r'''
async ([kind, seed]) => {
  const old = document.getElementById('__lg-bd'); if (old) old.remove();
  const W = innerWidth, H = innerHeight, dpr = devicePixelRatio || 1;
  const c = document.createElement('canvas'); c.width = Math.ceil(W * dpr); c.height = Math.ceil(H * dpr);
  const g = c.getContext('2d'); g.scale(dpr, dpr);
  let s = seed >>> 0; const rnd = () => { s = (s + 0x6D2B79F5) >>> 0; let t = s; t = Math.imul(t ^ t >>> 15, t | 1); t ^= t + Math.imul(t ^ t >>> 7, t | 61); return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  const px = (x, y, w, h, r, gg, b) => { g.fillStyle = `rgb(${r|0},${gg|0},${b|0})`; g.fillRect(x, y, w, h); };
  const clamp = v => Math.max(0, Math.min(255, v));
  if (kind === 'bright') {            // cloud, concrete, sunlit stubble: 200-255 with fine grain and a few lanes
    px(0, 0, W, H, 236, 234, 226);
    for (let i = 0; i < W * H / 9; i++) { const v = 236 + (rnd() - 0.5) * 44; px(rnd() * W, rnd() * H, 2, 2, clamp(v), clamp(v - 2), clamp(v - 10)); }
    for (let i = 0; i < 14; i++) { const v = 196 + rnd() * 30; px(0, rnd() * H, W, 2 + rnd() * 4, v, v, v - 6); px(rnd() * W, 0, 2 + rnd() * 3, H, v, v, v - 6); }
  } else if (kind === 'dark') {       // woodland, water, night: 5-45 with sparse lights
    px(0, 0, W, H, 22, 30, 26);
    for (let i = 0; i < W * H / 9; i++) { const v = 22 + (rnd() - 0.5) * 30; px(rnd() * W, rnd() * H, 2, 2, clamp(v - 4), clamp(v + 4), clamp(v)); }
    for (let i = 0; i < 40; i++) px(rnd() * W, rnd() * H, 2, 2, 150, 140, 110);
  } else {                            // mixed urban patchwork: roofs, roads, parks, shadows at 6-48 px
    px(0, 0, W, H, 120, 120, 112);
    for (let i = 0; i < W * H / 260; i++) {
      const k = rnd(), w = 6 + rnd() * 42, h = 6 + rnd() * 42, x = rnd() * W, y = rnd() * H;
      if (k < 0.42) { const v = 205 + rnd() * 50; px(x, y, w, h, v, v, v - 8); }
      else if (k < 0.8) { const v = 12 + rnd() * 40; px(x, y, w, h, v, v + 3, v); }
      else px(x, y, w, h, 70 + rnd() * 40, 110 + rnd() * 40, 60 + rnd() * 30);
    }
  }
  const url = c.toDataURL('image/png');
  const d = document.createElement('div'); d.id = '__lg-bd'; d.setAttribute('aria-hidden', 'true');
  d.style.cssText = 'position:fixed;inset:0;z-index:0;pointer-events:none;background:#000 url(' + url + ') 0 0/' + W + 'px ' + H + 'px no-repeat';
  document.body.insertBefore(d, document.body.firstChild);
  let st = document.getElementById('__lg-st');
  if (!st) { st = document.createElement('style'); st.id = '__lg-st'; document.head.appendChild(st); }
  st.textContent = '#pv{visibility:hidden!important}*,*::before,*::after{animation-play-state:paused!important;transition:none!important;caret-color:transparent!important}';
  if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
  await new Promise(r => { const im = new Image(); im.onload = r; im.onerror = r; im.src = url; });
  await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  return [W, H, dpr];
}
'''

FILL_JS = r'''
async (col) => {
  let f = document.getElementById('__lg-fill');
  if (!col) { if (f) f.remove(); }
  else { if (!f) { f = document.createElement('style'); f.id = '__lg-fill'; document.head.appendChild(f); }
         f.textContent = '*,*::before,*::after,*::placeholder{-webkit-text-fill-color:' + col + '!important}'; }
  await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
}
'''

RESTORE_JS = r'''
() => { for (const id of ['__lg-bd', '__lg-st', '__lg-fill']) { const e = document.getElementById(id); if (e) e.remove(); } }
'''

# text-bearing elements with the client rects of their own text nodes (CSS px, clipped to scrollers and the viewport)
ITEMS_JS = r'''
(scope) => {
  const root = scope ? document.querySelector(scope) : document.body; if (!root) return [];
  const vis = e => {
    if (!e.isConnected || e.closest('[aria-hidden="true"], [inert], [data-p-decor], noscript, script, style, #__lg-bd')) return false;
    for (let n = e; n && n.nodeType === 1; n = n.parentElement) { const s = getComputedStyle(n); if (s.display === 'none' || +s.opacity < 0.05) return false; }
    const b = e.getBoundingClientRect(); if (b.width <= 2 || b.height <= 2) return false;   // visually hidden (screen-reader-only) text
    return getComputedStyle(e).visibility !== 'hidden';
  };
  const clip = e => {
    const r = e.getBoundingClientRect(); let L = 0, T = 0, R = innerWidth, B = innerHeight;
    for (let n = e.parentElement; n && n !== document.body; n = n.parentElement) {
      const s = getComputedStyle(n);
      if (s.overflowX !== 'visible' || s.overflowY !== 'visible') { const q = n.getBoundingClientRect(); L = Math.max(L, q.left); T = Math.max(T, q.top); R = Math.min(R, q.right); B = Math.min(B, q.bottom); }
    }
    return [L, T, R, B];
  };
  const name = e => (e.id ? '#' + e.id : e.tagName.toLowerCase() + (typeof e.className === 'string' && e.className.trim() ? '.' + e.className.trim().split(/\s+/).join('.') : '')) +
    '[' + (e.textContent || e.value || '').replace(/\s+/g, ' ').trim().slice(0, 24) + ']';
  const out = [];
  const els = [root, ...root.querySelectorAll('*')];
  for (const e of els) {
    if (e.id === 'pv' || !vis(e)) continue;
    const s = getComputedStyle(e), fs = parseFloat(s.fontSize), fw = parseInt(s.fontWeight, 10) || 400;
    const [L, T, R, B] = clip(e), rects = [];
    const add = r => { const l = Math.max(r.left, L), t = Math.max(r.top, T), rr = Math.min(r.right, R), b = Math.min(r.bottom, B); if (rr - l >= 2 && b - t >= 2) rects.push([l, t, rr, b]); };
    for (const n of e.childNodes) {
      if (n.nodeType !== 3 || !n.textContent.trim()) continue;
      const rg = document.createRange(); rg.selectNodeContents(n); for (const r of rg.getClientRects()) add(r);
    }
    if (!rects.length && e.tagName === 'INPUT' && e.value && !/^(checkbox|radio|range|hidden|color)$/.test(e.type)) add(e.getBoundingClientRect());
    if (!rects.length) continue;
    out.push({ id: name(e), rects, fs, need: (fs >= 24 || (fs >= 18.66 && fw >= 700)) ? 3 : 4.5 });
  }
  return out;
}
'''

ANALYSE_JS = r'''
async ([shots, items, k]) => {
  const load = async b64 => { const bm = await createImageBitmap(await (await fetch('data:image/png;base64,' + b64)).blob());
    const c = new OffscreenCanvas(bm.width, bm.height), g = c.getContext('2d'); g.drawImage(bm, 0, 0); return g.getImageData(0, 0, bm.width, bm.height); };
  const [A1, R, G, A2] = await Promise.all(shots.map(load));
  const Wd = A1.width, Hd = A1.height, s = Wd / k.cssW, a = A1.data, r = R.data, gg = G.data, a2 = A2.data;
  const lin = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
  const LUT = new Float64Array(256); for (let i = 0; i < 256; i++) LUT[i] = lin(i);
  const lum = i => 0.2126 * LUT[a[i]] + 0.7152 * LUT[a[i + 1]] + 0.0722 * LUT[a[i + 2]];
  const cov = i => Math.max(0, Math.min(1, ((r[i] - gg[i]) + (gg[i + 1] - r[i + 1])) / 510));
  const unstable = i => Math.abs(a[i] - a2[i]) + Math.abs(a[i + 1] - a2[i + 1]) + Math.abs(a[i + 2] - a2[i + 2]) > 24;
  const dIn = Math.max(1, Math.round(k.ringIn * s)), dOut = Math.max(dIn + 1, Math.round(k.ringOut * s)), pad = dOut + 2;
  const dilate = (m, w, h, d) => {       // Chebyshev dilation by d: separable running max
    const t = new Uint8Array(w * h), o = new Uint8Array(w * h);
    for (let y = 0; y < h; y++) { let last = -1e9; for (let x = 0; x < w; x++) { if (m[y * w + x]) last = x; t[y * w + x] = x - last <= d ? 1 : 0; }
      last = 1e9; for (let x = w - 1; x >= 0; x--) { if (m[y * w + x]) last = x; if (last - x <= d) t[y * w + x] = 1; } }
    for (let x = 0; x < w; x++) { let last = -1e9; for (let y = 0; y < h; y++) { if (t[y * w + x]) last = y; o[y * w + x] = y - last <= d ? 1 : 0; }
      last = 1e9; for (let y = h - 1; y >= 0; y--) { if (t[y * w + x]) last = y; if (last - y <= d) o[y * w + x] = 1; } }
    return o;
  };
  const out = [];
  for (const it of items) {
    let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    for (const q of it.rects) { x0 = Math.min(x0, q[0]); y0 = Math.min(y0, q[1]); x1 = Math.max(x1, q[2]); y1 = Math.max(y1, q[3]); }
    const X0 = Math.max(0, Math.floor(x0 * s) - pad), Y0 = Math.max(0, Math.floor(y0 * s) - pad), X1 = Math.min(Wd, Math.ceil(x1 * s) + pad), Y1 = Math.min(Hd, Math.ceil(y1 * s) + pad);
    const w = X1 - X0, h = Y1 - Y0; if (w <= 0 || h <= 0) { out.push({ id: it.id, status: 'offscreen' }); continue; }
    const inR = new Uint8Array(w * h);
    for (const q of it.rects) for (let y = Math.max(Y0, Math.floor(q[1] * s)); y < Math.min(Y1, Math.ceil(q[3] * s)); y++) for (let x = Math.max(X0, Math.floor(q[0] * s)); x < Math.min(X1, Math.ceil(q[2] * s)); x++) inR[(y - Y0) * w + (x - X0)] = 1;
    const C = new Float32Array(w * h), U = new Uint8Array(w * h); let peak = 0;
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const j = y * w + x, i = ((Y0 + y) * Wd + X0 + x) * 4; C[j] = cov(i); U[j] = unstable(i) ? 1 : 0; if (inR[j] && !U[j] && C[j] > peak) peak = C[j]; }
    if (peak < 0.25) { out.push({ id: it.id, status: 'unmeasured', peak: +peak.toFixed(2) }); continue; }
    const ink = new Uint8Array(w * h), anyInk = new Uint8Array(w * h), core = [];
    for (let j = 0; j < w * h; j++) { if (C[j] >= 0.04) anyInk[j] = 1; if (inR[j] && C[j] >= 0.3) ink[j] = 1;
      if (inR[j] && !U[j] && C[j] >= Math.max(0.2, k.core * peak)) { const y = (j / w) | 0, x = j - y * w; core.push(lum(((Y0 + y) * Wd + X0 + x) * 4)); } }
    if (core.length < k.minCore) { out.push({ id: it.id, status: 'unmeasured', core: core.length }); continue; }
    // Chebyshev distance (device px) of each glyph-free pixel from the ink, up to dOut
    const dist = new Uint8Array(w * h).fill(255); let cur = ink;
    for (let d = 1; d <= dOut; d++) { const nx = dilate(cur, w, h, 1); for (let j = 0; j < w * h; j++) if (nx[j] && !cur[j]) dist[j] = d; cur = nx; }
    // the local backdrop is the best band, at least one CSS px wide, that hugs the glyphs within dOut: a halo, an
    // outline or a plate all qualify; bare glass over bright imagery does not
    const bw = Math.max(1, Math.round(s)), Lt0 = core.sort((p, q) => p - q)[core.length >> 1];
    let best = null, nRing = 0;
    for (let d = dIn; d + bw - 1 <= dOut; d++) {
      const band = [];
      for (let j = 0; j < w * h; j++) if (dist[j] >= d && dist[j] <= d + bw - 1 && !anyInk[j] && !U[j]) { const y = (j / w) | 0, x = j - y * w; band.push(lum(((Y0 + y) * Wd + X0 + x) * 4)); }
      if (band.length < k.minCore) continue;
      band.sort((p, q) => p - q); nRing = Math.max(nRing, band.length);
      const med = band[band.length >> 1], light = Lt0 >= med;
      const Lb = light ? band[Math.min(band.length - 1, Math.floor(band.length * k.pct))] : band[Math.floor(band.length * (1 - k.pct))];
      const rr = (Math.max(Lt0, Lb) + 0.05) / (Math.min(Lt0, Lb) + 0.05);
      if (!best || rr > best.ratio) best = { ratio: rr, Lb, d };
    }
    if (!best) { out.push({ id: it.id, status: 'unmeasured', ring: nRing }); continue; }
    const Lt = Lt0, Lb = best.Lb, ratio = best.ratio, ring = { length: nRing };
    out.push({ id: it.id, status: ratio >= it.need ? 'pass' : 'fail', ratio: +ratio.toFixed(2), need: it.need, fs: it.fs,
               text: +Lt.toFixed(3), back: +Lb.toFixed(3), band: +(best.d / s).toFixed(1), core: core.length, ring: ring.length });
  }
  return out;
}
'''


def _b64(png: bytes) -> str:
    return base64.b64encode(png).decode('ascii')


def _analyser(pg):
    """A blank page in the same browser context, reused for the pixel analysis."""
    ap = getattr(pg, '_lg_analyser', None)
    if ap is None or ap.is_closed():
        ap = pg.context.new_page()
        ap.goto('about:blank')
        pg._lg_analyser = ap
    return ap


def measure(pg, backdrops=BACKDROPS, scope=None, seed=20261206, shots=None, keep=False):
    """Legibility of every visible text element (or those under `scope`) over each backdrop.

    Returns [{backdrop, id, status: pass|fail|unmeasured|offscreen, ratio, need, ...}]. `shots`: optional dict that
    receives {backdrop: A1 png bytes}. The page is restored afterwards unless keep=True."""
    res = []
    try:
        for n, kind in enumerate(backdrops):
            css_w, _, _ = pg.evaluate(INSTALL_JS, [kind, seed + n])
            a1 = pg.screenshot()
            pg.evaluate(FILL_JS, '#ff0000'); r = pg.screenshot()
            pg.evaluate(FILL_JS, '#00ff00'); g = pg.screenshot()
            pg.evaluate(FILL_JS, None); a2 = pg.screenshot()
            items = pg.evaluate(ITEMS_JS, scope)
            if shots is not None:
                shots[kind] = a1
            k = {'cssW': css_w, 'ringIn': RING_IN, 'ringOut': RING_OUT, 'core': CORE, 'pct': PCT, 'minCore': MIN_CORE}
            for row in _analyser(pg).evaluate(ANALYSE_JS, [[_b64(a1), _b64(r), _b64(g), _b64(a2)], items, k]):
                row['backdrop'] = kind
                res.append(row)
    finally:
        if not keep:
            pg.evaluate(RESTORE_JS)
    return res


def failures(rows):
    """Readable failure lines, one per element (worst backdrop)."""
    worst = {}
    for r in rows:
        if r['status'] != 'fail':
            continue
        if r['id'] not in worst or r['ratio'] < worst[r['id']]['ratio']:
            worst[r['id']] = r
    return [f"{r['id']} {r['ratio']}:1 over {r['backdrop']} imagery (needs {r['need']}; text L {r['text']}, backdrop L {r['back']})"
            for r in sorted(worst.values(), key=lambda r: r['ratio'])]


def unmeasured(rows):
    return sorted({r['id'] for r in rows if r['status'] == 'unmeasured'})
