/* Drone View headless harness, part 2 of 4: a canvas whose 2D context RECORDS every drawing call (A2, ACCELERATE-10).

   Evaluated inside the page context after standin.js. Nothing is painted. Each stroke, fill, rectangle, text and image
   call is appended to __headless.calls with:
     op        'stroke' | 'fill' | 'fillRect' | 'strokeRect' | 'clearRect' | 'fillText' | 'strokeText' | 'drawImage' | 'clip'
     layer     the Drone View layer whose draw() was running (page.js), else 'core.ground' or 'core.top'
     canvas    'pv' for the page canvas, else 'off:<n>' for a canvas a module made for itself
     color     the style as a browser serialises it ('#rrggbb', or 'rgba(r, g, b, a)' when not opaque), or 'gradient' / 'pattern'
     rgb, a    the colour as numbers and the effective alpha (style alpha x globalAlpha)
     lw        line width in CSS pixels;  dash  true when a line dash is set;  comp  the composite operation if not source-over
     n         line segments in the path (lineTo and the sides of rect);  on  pieces with length inside the canvas rectangle
     line      the lineTo segments of open subpaths: a polyline (a power line) has them, a closed outline or an arc (a pin, a box) has none
     len       length in CSS pixels of the parts inside the canvas;  box  [x0, y0, x1, y1] of the whole path in CSS pixels
     area      for fills: polygon area in CSS px^2 (not clipped);  pts  the path points (kept when __headless.keepPoints)
     text, x, y, font   for text;   src  for images
   Coordinates are in CSS pixels of the canvas (device pixels divided by the canvas scale), with the transform that was
   current when each point was added, as a real canvas does.

   Limits, stated once: no pixels, no antialiasing, no clipping of ink, no compositing, no shadow or filter, text width
   is an estimate (monospace 0.6 em a character, other fonts 0.55 em), getImageData returns transparent black.
   CanvasRenderingContext2D is a real constructor with its methods on the prototype, so an instrument a browser test
   wraps round the prototype (stroke, fill, ...) works here unchanged. Apache-2.0. */
(function (G) {
  'use strict';
  var HL = G.__headless, def = HL.def, stub = HL.stub;
  HL.calls = []; HL.layer = null; HL.keepPoints = false; HL.canvases = 0;
  HL.charEm = { mono: 0.6, other: 0.55 };

  // ------------------------------------------------------------------ colours, serialised as Chromium does
  var NAMED = { black: '000000', white: 'ffffff', red: 'ff0000', lime: '00ff00', green: '008000', blue: '0000ff', yellow: 'ffff00', cyan: '00ffff', aqua: '00ffff', magenta: 'ff00ff',
    fuchsia: 'ff00ff', orange: 'ffa500', purple: '800080', gray: '808080', grey: '808080', silver: 'c0c0c0', maroon: '800000', olive: '808000', navy: '000080', teal: '008080',
    gold: 'ffd700', pink: 'ffc0cb', brown: 'a52a2a', crimson: 'dc143c', indigo: '4b0082', violet: 'ee82ee', khaki: 'f0e68c', coral: 'ff7f50', salmon: 'fa8072', tomato: 'ff6347',
    orangered: 'ff4500', darkorange: 'ff8c00', limegreen: '32cd32', skyblue: '87ceeb', steelblue: '4682b4', royalblue: '4169e1', dodgerblue: '1e90ff', deepskyblue: '00bfff',
    lightgray: 'd3d3d3', lightgrey: 'd3d3d3', darkgray: 'a9a9a9', darkgrey: 'a9a9a9', dimgray: '696969', dimgrey: '696969', whitesmoke: 'f5f5f5', gainsboro: 'dcdcdc' };
  var colCache = new Map();
  function clamp255(v) { return Math.max(0, Math.min(255, Math.round(v))); }
  function parseColor(s) {   // -> [r, g, b, a] or null (a browser ignores an invalid colour)
    if (typeof s !== 'string') return null;
    var hit = colCache.get(s); if (hit !== undefined) return hit;
    var t = s.trim().toLowerCase(), out = null, m;
    if ((m = /^#([0-9a-f]{3,8})$/.exec(t))) {
      var h = m[1];
      if (h.length === 3 || h.length === 4) h = h.split('').map(function (c) { return c + c; }).join('');
      if (h.length === 6 || h.length === 8) out = [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16), h.length === 8 ? parseInt(h.slice(6, 8), 16) / 255 : 1];
    } else if ((m = /^rgba?\(([^)]*)\)$/.exec(t))) {
      var p = m[1].split(/[\s,\/]+/).filter(Boolean);
      if (p.length === 3 || p.length === 4) {
        var ch = p.slice(0, 3).map(function (x) { return /%$/.test(x) ? parseFloat(x) * 2.55 : parseFloat(x); });
        var al = p.length === 4 ? (/%$/.test(p[3]) ? parseFloat(p[3]) / 100 : parseFloat(p[3])) : 1;
        if (ch.every(isFinite) && isFinite(al)) out = [clamp255(ch[0]), clamp255(ch[1]), clamp255(ch[2]), Math.max(0, Math.min(1, al))];
      }
    } else if ((m = /^hsla?\(([^)]*)\)$/.exec(t))) {
      p = m[1].split(/[\s,\/]+/).filter(Boolean);
      if (p.length >= 3) {
        var H = ((parseFloat(p[0]) % 360) + 360) % 360 / 360, S = parseFloat(p[1]) / 100, L = parseFloat(p[2]) / 100, A = p.length > 3 ? (/%$/.test(p[3]) ? parseFloat(p[3]) / 100 : parseFloat(p[3])) : 1;
        var q = L < 0.5 ? L * (1 + S) : L + S - L * S, pp = 2 * L - q;
        var f = function (x) { x = (x % 1 + 1) % 1; return x < 1 / 6 ? pp + (q - pp) * 6 * x : x < 0.5 ? q : x < 2 / 3 ? pp + (q - pp) * (2 / 3 - x) * 6 : pp; };
        if ([H, S, L, A].every(isFinite)) out = [clamp255(f(H + 1 / 3) * 255), clamp255(f(H) * 255), clamp255(f(H - 1 / 3) * 255), Math.max(0, Math.min(1, A))];
      }
    } else if (t === 'transparent') out = [0, 0, 0, 0];
    else if (NAMED[t]) out = [parseInt(NAMED[t].slice(0, 2), 16), parseInt(NAMED[t].slice(2, 4), 16), parseInt(NAMED[t].slice(4, 6), 16), 1];
    else if (/^[a-z]+$/.test(t)) stub('colour name ' + t);
    colCache.set(s, out); return out;
  }
  function hex2(v) { return (v < 16 ? '0' : '') + v.toString(16); }
  function alphaText(a) {   // CSSOM, as Blink: the alpha is an 8-bit value; two decimals when they name it, else three
    var n = Math.round(a * 255), two = Math.round(n * 100 / 255) / 100;
    if (Math.round(two * 255) === n) return String(two);
    return String(Math.round(n * 1000 / 255) / 1000);   // of the 8-bit value, not of the number written: 0.0985 reads back 0.098
  }
  function serialize(c) { return c[3] >= 1 ? '#' + hex2(c[0]) + hex2(c[1]) + hex2(c[2]) : 'rgba(' + c[0] + ', ' + c[1] + ', ' + c[2] + ', ' + alphaText(c[3]) + ')'; }
  HL.parseColor = parseColor; HL.serializeColor = serialize;

  function Gradient(kind, args) { this.kind = kind; this.args = args; this.stops = []; }
  Gradient.prototype.addColorStop = function (o, c) { var p = parseColor(c); if (!p) throw new SyntaxError("headless: addColorStop colour '" + c + "'"); this.stops.push([+o, serialize(p), p[3]]); };
  function Pattern(src, rep) { this.src = src; this.repeat = rep; }
  Pattern.prototype.setTransform = function () {};
  G.CanvasGradient = Gradient; G.CanvasPattern = Pattern;

  // ------------------------------------------------------------------ paths
  // A path is a list of subpaths; each subpath is a flat [x, y, x, y, ...] in device pixels, with counters.
  function PathData() { this.subs = []; this.cur = null; this.n = 0; this.arcs = 0; this.curves = 0; this.rects = 0; }
  var PD = PathData.prototype;
  PD.move = function (x, y) { this.cur = [x, y]; this.subs.push(this.cur); };
  PD.line = function (x, y, counted) { if (!this.cur) { this.move(x, y); return; } this.cur.push(x, y); if (counted !== false) { this.n++; this.cur.nl = (this.cur.nl || 0) + 1; } };
  PD.close = function () { var c = this.cur; if (!c || c.length < 4) return; var x = c[0], y = c[1]; c.push(x, y); c.closed = true; this.move(x, y); };
  PD.clone = function () { var p = new PathData(); p.subs = this.subs.map(function (s) { var c = s.slice(); if (s.closed) c.closed = true; if (s.nl) c.nl = s.nl; return c; }); p.cur = p.subs[p.subs.length - 1] || null; p.n = this.n; p.arcs = this.arcs; p.curves = this.curves; p.rects = this.rects; return p; };
  // path builders shared by the context (points go through the current transform) and Path2D (identity)
  function builders(proto, tf) {
    proto.moveTo = function (x, y) { if (!isFinite(x) || !isFinite(y)) return; var q = tf(this, +x, +y); this._p.move(q[0], q[1]); };
    proto.lineTo = function (x, y) { if (!isFinite(x) || !isFinite(y)) return; var q = tf(this, +x, +y); this._p.line(q[0], q[1]); };
    proto.closePath = function () { this._p.close(); };
    proto.rect = function (x, y, w, h) {
      if (![x, y, w, h].every(isFinite)) return; var P = this._p, a = tf(this, x, y), b = tf(this, x + w, y), c = tf(this, x + w, y + h), d = tf(this, x, y + h);
      P.move(a[0], a[1]); P.line(b[0], b[1]); P.line(c[0], c[1]); P.line(d[0], d[1]); P.cur.push(a[0], a[1]); P.n++; P.cur.closed = true; P.rects++; P.move(a[0], a[1]);
    };
    proto.arc = function (x, y, r, a0, a1, ccw) {
      if (![x, y, r, a0, a1].every(isFinite)) return; if (r < 0) throw new RangeError('headless: arc radius is negative');
      var d = a1 - a0, TAU = Math.PI * 2;
      if (!ccw) { if (d >= TAU) d = TAU; else d = ((d % TAU) + TAU) % TAU; } else { if (d <= -TAU) d = -TAU; else d = -((((-d) % TAU) + TAU) % TAU); }
      if (d === 0 && a1 !== a0 && Math.abs(a1 - a0) >= TAU) d = ccw ? -TAU : TAU;
      var steps = Math.max(2, Math.ceil(Math.abs(d) / (Math.PI / 8))), P = this._p;
      for (var i = 0; i <= steps; i++) { var a = a0 + d * i / steps, q = tf(this, x + Math.cos(a) * r, y + Math.sin(a) * r); if (i === 0 && !P.cur) P.move(q[0], q[1]); else P.line(q[0], q[1], false); }
      P.arcs++;
    };
    proto.ellipse = function (x, y, rx, ry, rot, a0, a1, ccw) {
      var d = a1 - a0, TAU = Math.PI * 2; if (!ccw) { if (d >= TAU) d = TAU; else d = ((d % TAU) + TAU) % TAU; } else { if (d <= -TAU) d = -TAU; else d = -((((-d) % TAU) + TAU) % TAU); }
      var steps = Math.max(2, Math.ceil(Math.abs(d) / (Math.PI / 8))), P = this._p, cr = Math.cos(rot || 0), sr = Math.sin(rot || 0);
      for (var i = 0; i <= steps; i++) { var a = a0 + d * i / steps, ex = Math.cos(a) * rx, ey = Math.sin(a) * ry, q = tf(this, x + ex * cr - ey * sr, y + ex * sr + ey * cr); if (i === 0 && !P.cur) P.move(q[0], q[1]); else P.line(q[0], q[1], false); }
      P.arcs++;
    };
    proto.arcTo = function (x1, y1, x2, y2) { var q = tf(this, x1, y1); this._p.line(q[0], q[1], false); q = tf(this, x2, y2); this._p.line(q[0], q[1], false); this._p.arcs++; };
    proto.quadraticCurveTo = function (cx, cy, x, y) {
      var P = this._p, c = P.cur; if (!c) { var m = tf(this, cx, cy); P.move(m[0], m[1]); c = P.cur; }
      var x0 = c[c.length - 2], y0 = c[c.length - 1], q1 = tf(this, cx, cy), q2 = tf(this, x, y);
      for (var i = 1; i <= 8; i++) { var t = i / 8, u = 1 - t; P.line(u * u * x0 + 2 * u * t * q1[0] + t * t * q2[0], u * u * y0 + 2 * u * t * q1[1] + t * t * q2[1], false); }
      P.curves++;
    };
    proto.bezierCurveTo = function (ax, ay, bx, by, x, y) {
      var P = this._p, c = P.cur; if (!c) { var m = tf(this, ax, ay); P.move(m[0], m[1]); c = P.cur; }
      var x0 = c[c.length - 2], y0 = c[c.length - 1], q1 = tf(this, ax, ay), q2 = tf(this, bx, by), q3 = tf(this, x, y);
      for (var i = 1; i <= 10; i++) { var t = i / 10, u = 1 - t; P.line(u * u * u * x0 + 3 * u * u * t * q1[0] + 3 * u * t * t * q2[0] + t * t * t * q3[0], u * u * u * y0 + 3 * u * u * t * q1[1] + 3 * u * t * t * q2[1] + t * t * t * q3[1], false); }
      P.curves++;
    };
    proto.roundRect = function (x, y, w, h) { this.rect(x, y, w, h); };
  }
  function Path2D(src) {
    if (typeof src === 'string') throw new Error('headless: Path2D from an SVG path string is not provided');
    this._p = src && src._p ? src._p.clone() : new PathData();
  }
  builders(Path2D.prototype, function (self, x, y) { return [x, y]; });
  Path2D.prototype.addPath = function (o) { if (!o || !o._p) return; var P = this._p; o._p.subs.forEach(function (s) { var c = s.slice(); if (s.closed) c.closed = true; if (s.nl) c.nl = s.nl; P.subs.push(c); }); P.cur = P.subs[P.subs.length - 1] || null; P.n += o._p.n; P.arcs += o._p.arcs; P.curves += o._p.curves; P.rects += o._p.rects; };
  G.Path2D = Path2D;

  // Cohen-Sutherland: the part of a segment inside [0,W]x[0,H]; returns its length (0 when outside)
  function insideLen(x0, y0, x1, y1, W, H) {
    var c0 = (x0 < 0 ? 1 : x0 > W ? 2 : 0) | (y0 < 0 ? 4 : y0 > H ? 8 : 0), c1 = (x1 < 0 ? 1 : x1 > W ? 2 : 0) | (y1 < 0 ? 4 : y1 > H ? 8 : 0);
    for (var it = 0; it < 8; it++) {
      if (!(c0 | c1)) return Math.hypot(x1 - x0, y1 - y0);
      if (c0 & c1) return -1;
      var c = c0 || c1, x, y;
      if (c & 8) { x = x0 + (x1 - x0) * (H - y0) / (y1 - y0); y = H; } else if (c & 4) { x = x0 + (x1 - x0) * (0 - y0) / (y1 - y0); y = 0; }
      else if (c & 2) { y = y0 + (y1 - y0) * (W - x0) / (x1 - x0); x = W; } else { y = y0 + (y1 - y0) * (0 - x0) / (x1 - x0); x = 0; }
      if (c === c0) { x0 = x; y0 = y; c0 = (x0 < 0 ? 1 : x0 > W ? 2 : 0) | (y0 < 0 ? 4 : y0 > H ? 8 : 0); } else { x1 = x; y1 = y; c1 = (x1 < 0 ? 1 : x1 > W ? 2 : 0) | (y1 < 0 ? 4 : y1 > H ? 8 : 0); }
    }
    return -1;
  }
  // summary of a path in CSS pixels: k = device px per CSS px; m = optional transform applied now (Path2D)
  function measure(P, k, W, H, m, wantArea) {
    var on = 0, len = 0, x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity, area = 0, pts = HL.keepPoints ? [] : null, pieces = 0, line = 0;
    var r2 = function (v) { return Math.round(v * 100) / 100; };
    for (var s = 0; s < P.subs.length; s++) {
      var a = P.subs[s], px = 0, py = 0, fx = 0, fy = 0, sub = pts ? [] : null, sh = 0;
      if (!a.closed && a.nl) line += a.nl;
      for (var i = 0; i < a.length; i += 2) {
        var x = a[i], y = a[i + 1];
        if (m) { var tx = m[0] * x + m[2] * y + m[4]; y = m[1] * x + m[3] * y + m[5]; x = tx; }
        x /= k; y /= k;
        if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
        if (i) { pieces++; var L = insideLen(px, py, x, y, W, H); if (L > 0) { on++; len += L; } sh += px * y - x * py; } else { fx = x; fy = y; }
        if (sub) sub.push(r2(x), r2(y));
        px = x; py = y;
      }
      if (wantArea && a.length >= 6) { sh += px * fy - fx * py; area += Math.abs(sh) / 2; }
      if (sub && sub.length >= 4) pts.push(sub);
    }
    // n: counted line segments (lineTo, sides of rect); line: those in OPEN subpaths (a polyline, not a closed outline);
    // pieces: every drawn piece (arcs and curves are polylines here);
    // on: pieces with some length inside the canvas rectangle (touching a corner is not enough); len: that length
    var out = { n: P.n, line: line, pieces: pieces, on: on, len: r2(len), box: x1 >= x0 ? [r2(x0), r2(y0), r2(x1), r2(y1)] : null };
    if (P.arcs) out.arcs = P.arcs; if (P.curves) out.curves = P.curves; if (P.rects) out.rects = P.rects;
    if (wantArea) out.area = r2(area);
    if (pts) out.pts = pts;
    return out;
  }

  // ------------------------------------------------------------------ the context
  var STATE = { fillStyle: '#000000', strokeStyle: '#000000', lineWidth: 1, lineCap: 'butt', lineJoin: 'miter', miterLimit: 10, lineDashOffset: 0, globalAlpha: 1,
                globalCompositeOperation: 'source-over', font: '10px sans-serif', textAlign: 'start', textBaseline: 'alphabetic', direction: 'ltr', shadowBlur: 0, shadowColor: 'rgba(0, 0, 0, 0)',
                shadowOffsetX: 0, shadowOffsetY: 0, imageSmoothingEnabled: true, imageSmoothingQuality: 'low', filter: 'none', letterSpacing: '0px', wordSpacing: '0px', fontKerning: 'auto' };
  function fresh() { var s = {}; for (var k in STATE) s[k] = STATE[k]; s._fill = [0, 0, 0, 1]; s._stroke = [0, 0, 0, 1]; s._m = [1, 0, 0, 1, 0, 0]; s._dash = []; s._clip = 0; s._px = 10; s._mono = false; return s; }
  function CanvasRenderingContext2D(canvas) {
    if (!canvas || !canvas._isCanvas) throw new TypeError('Illegal constructor');
    this.canvas = canvas; this._s = fresh(); this._stack = []; this._p = new PathData();
  }
  var CP = CanvasRenderingContext2D.prototype;
  builders(CP, function (self, x, y) { var m = self._s._m; return [m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]]; });
  Object.keys(STATE).forEach(function (k) {
    if (k === 'fillStyle' || k === 'strokeStyle' || k === 'lineWidth' || k === 'globalAlpha' || k === 'font' || k === 'shadowColor' || k === 'miterLimit' || k === 'shadowBlur') return;
    def(CP, k, function () { return this._s[k]; }, function (v) { this._s[k] = v; });
  });
  ['fill', 'stroke'].forEach(function (w) {
    def(CP, w + 'Style', function () { return this._s[w + 'Style']; }, function (v) {
      if (v instanceof Gradient || v instanceof Pattern) { this._s[w + 'Style'] = v; this._s['_' + w] = null; return; }
      var c = parseColor(v); if (!c) return;   // an invalid colour is ignored, as in a browser
      this._s[w + 'Style'] = serialize(c); this._s['_' + w] = c;
    });
  });
  def(CP, 'shadowColor', function () { return this._s.shadowColor; }, function (v) { var c = parseColor(v); if (c) this._s.shadowColor = serialize(c); });
  def(CP, 'lineWidth', function () { return this._s.lineWidth; }, function (v) { v = +v; if (isFinite(v) && v > 0) this._s.lineWidth = v; });
  def(CP, 'miterLimit', function () { return this._s.miterLimit; }, function (v) { v = +v; if (isFinite(v) && v > 0) this._s.miterLimit = v; });
  def(CP, 'shadowBlur', function () { return this._s.shadowBlur; }, function (v) { v = +v; if (isFinite(v) && v >= 0) this._s.shadowBlur = v; });
  def(CP, 'globalAlpha', function () { return this._s.globalAlpha; }, function (v) { v = +v; if (isFinite(v) && v >= 0 && v <= 1) this._s.globalAlpha = v; });
  def(CP, 'font', function () { return this._s.font; }, function (v) {
    v = String(v); var m = /(\d+(?:\.\d+)?)px/.exec(v); if (!m) return;   // a font without a px size is ignored here
    this._s.font = v; this._s._px = +m[1]; this._s._mono = /mono|courier|menlo|consolas/i.test(v);
  });
  CP.save = function () { var s = this._s, c = {}; for (var k in s) c[k] = s[k]; c._m = s._m.slice(); c._dash = s._dash.slice(); this._stack.push(c); };
  CP.restore = function () { var s = this._stack.pop(); if (s) this._s = s; };
  CP.reset = function () { this._s = fresh(); this._stack = []; this._p = new PathData(); };
  CP.beginPath = function () { this._p = new PathData(); };
  CP.setLineDash = function (a) { if (Array.isArray(a) && a.every(function (x) { return isFinite(x) && x >= 0; })) this._s._dash = a.slice(); };
  CP.getLineDash = function () { return this._s._dash.slice(); };
  CP.getContextAttributes = function () { return { alpha: true, desynchronized: false, colorSpace: 'srgb', willReadFrequently: false }; };
  // transforms
  CP.setTransform = function (a, b, c, d, e, f) { if (a && typeof a === 'object') { f = a.f; e = a.e; d = a.d; c = a.c; b = a.b; a = a.a; } if (![a, b, c, d, e, f].every(isFinite)) return; this._s._m = [+a, +b, +c, +d, +e, +f]; };
  CP.resetTransform = function () { this._s._m = [1, 0, 0, 1, 0, 0]; };
  CP.getTransform = function () { var m = this._s._m; return { a: m[0], b: m[1], c: m[2], d: m[3], e: m[4], f: m[5], is2D: true, isIdentity: m[0] === 1 && !m[1] && !m[2] && m[3] === 1 && !m[4] && !m[5] }; };
  CP.transform = function (a, b, c, d, e, f) { if (![a, b, c, d, e, f].every(isFinite)) return; var m = this._s._m; this._s._m = [m[0] * a + m[2] * b, m[1] * a + m[3] * b, m[0] * c + m[2] * d, m[1] * c + m[3] * d, m[0] * e + m[2] * f + m[4], m[1] * e + m[3] * f + m[5]]; };
  CP.translate = function (x, y) { this.transform(1, 0, 0, 1, x, y); };
  CP.scale = function (x, y) { this.transform(x, 0, 0, y, 0, 0); };
  CP.rotate = function (r) { var c = Math.cos(r), s = Math.sin(r); this.transform(c, s, -s, c, 0, 0); };
  // recording
  function rec(ctx, op, which, extra) {
    var s = ctx._s, cv = ctx.canvas, k = cv._cssScale(), m = s._m, sc = Math.sqrt(Math.abs(m[0] * m[3] - m[1] * m[2])) || 1;
    var c = which === 'stroke' ? s._stroke : which === 'fill' ? s._fill : null, style = which ? s[which + 'Style'] : null;
    var r = { i: HL.calls.length, op: op, layer: HL.layer || HL.coreName || 'core', canvas: cv._name };
    if (which) {
      if (c) { r.color = style; r.rgb = [c[0], c[1], c[2]]; r.a = Math.round(c[3] * s.globalAlpha * 1000) / 1000; }
      else { r.color = style instanceof Gradient ? 'gradient' : 'pattern'; r.rgb = null; r.a = s.globalAlpha; if (style instanceof Gradient) r.stops = style.stops.map(function (x) { return x[1]; }); }
    } else r.a = s.globalAlpha;
    if (which === 'stroke') { r.lw = Math.round(s.lineWidth * sc / k * 1000) / 1000; if (s._dash.length) r.dash = true; }
    if (s.globalCompositeOperation !== 'source-over') r.comp = s.globalCompositeOperation;
    if (s._clip) r.clip = s._clip;
    if (s.shadowBlur > 0) r.shadow = s.shadowBlur;
    for (var x in extra) r[x] = extra[x];
    HL.calls.push(r); return r;
  }
  function pathArg(ctx, a) { return a && a._p && a instanceof Path2D ? { P: a._p, m: ctx._s._m } : { P: ctx._p, m: null }; }
  CP.stroke = function (path) { var q = pathArg(this, path), cv = this.canvas; rec(this, 'stroke', 'stroke', measure(q.P, cv._cssScale(), cv._cssW(), cv._cssH(), q.m, false)); };
  CP.fill = function (path) { var q = pathArg(this, path), cv = this.canvas; rec(this, 'fill', 'fill', measure(q.P, cv._cssScale(), cv._cssW(), cv._cssH(), q.m, true)); };
  CP.clip = function (path) { var q = pathArg(this, path), cv = this.canvas; this._s._clip++; rec(this, 'clip', null, measure(q.P, cv._cssScale(), cv._cssW(), cv._cssH(), q.m, false)); };
  function rectCall(ctx, op, which, x, y, w, h) {
    if (![x, y, w, h].every(isFinite)) return;
    var P = new PathData(), m = ctx._s._m, t = function (X, Y) { return [m[0] * X + m[2] * Y + m[4], m[1] * X + m[3] * Y + m[5]]; };
    var a = t(x, y), b = t(x + w, y), c = t(x + w, y + h), d = t(x, y + h);
    P.move(a[0], a[1]); P.line(b[0], b[1]); P.line(c[0], c[1]); P.line(d[0], d[1]); P.cur.push(a[0], a[1]); P.n++; P.rects = 1;
    var cv = ctx.canvas, e = measure(P, cv._cssScale(), cv._cssW(), cv._cssH(), null, op !== 'strokeRect'), bx = e.box;
    e.full = !!bx && bx[0] <= 0.5 && bx[1] <= 0.5 && bx[2] >= cv._cssW() - 0.5 && bx[3] >= cv._cssH() - 0.5;   // covers the whole canvas
    rec(ctx, op, which, e);
  }
  CP.fillRect = function (x, y, w, h) { rectCall(this, 'fillRect', 'fill', x, y, w, h); };
  CP.strokeRect = function (x, y, w, h) { rectCall(this, 'strokeRect', 'stroke', x, y, w, h); };
  CP.clearRect = function (x, y, w, h) { rectCall(this, 'clearRect', null, x, y, w, h); };
  function textWidth(s, t) { return String(t).length * s._px * (s._mono ? HL.charEm.mono : HL.charEm.other); }
  CP.measureText = function (t) {
    var w = textWidth(this._s, t), px = this._s._px;
    return { width: w, actualBoundingBoxLeft: 0, actualBoundingBoxRight: w, actualBoundingBoxAscent: px * 0.75, actualBoundingBoxDescent: px * 0.22,
             fontBoundingBoxAscent: px * 0.93, fontBoundingBoxDescent: px * 0.24, emHeightAscent: px * 0.8, emHeightDescent: px * 0.2 };
  };
  function textCall(ctx, op, which, t, x, y) {
    if (!isFinite(x) || !isFinite(y)) return;
    var s = ctx._s, m = s._m, k = ctx.canvas._cssScale(), r2 = function (v) { return Math.round(v * 100) / 100; };
    rec(ctx, op, which, { text: String(t), x: r2((m[0] * x + m[2] * y + m[4]) / k), y: r2((m[1] * x + m[3] * y + m[5]) / k), font: s.font, align: s.textAlign, baseline: s.textBaseline, w: r2(textWidth(s, t)) });
  }
  CP.fillText = function (t, x, y) { textCall(this, 'fillText', 'fill', t, x, y); };
  CP.strokeText = function (t, x, y) { textCall(this, 'strokeText', 'stroke', t, x, y); };
  CP.drawImage = function (im) {
    var a = arguments, s = this._s, m = s._m, k = this.canvas._cssScale(), dx, dy, dw, dh;
    if (a.length >= 9) { dx = a[5]; dy = a[6]; dw = a[7]; dh = a[8]; } else { dx = a[1] || 0; dy = a[2] || 0; dw = a.length >= 5 ? a[3] : (im && im.width) || 0; dh = a.length >= 5 ? a[4] : (im && im.height) || 0; }
    var r2 = function (v) { return Math.round(v * 100) / 100; };
    rec(this, 'drawImage', null, { src: im && im._isCanvas ? 'canvas:' + im._name : String((im && (im.src || im._src)) || ''), x: r2((m[0] * dx + m[2] * dy + m[4]) / k), y: r2((m[1] * dx + m[3] * dy + m[5]) / k), w: r2(dw), h: r2(dh) });
    if (im && im._isCanvas === undefined && this.canvas !== HL.mainCanvas) this._drawn = im;   // for getImageData on a module's own scratch canvas
  };
  CP.createLinearGradient = function () { return new Gradient('linear', Array.prototype.slice.call(arguments)); };
  CP.createRadialGradient = function () { return new Gradient('radial', Array.prototype.slice.call(arguments)); };
  CP.createConicGradient = function () { return new Gradient('conic', Array.prototype.slice.call(arguments)); };
  CP.createPattern = function (im, rep) { return new Pattern(im && (im.src || im._name) || '', rep); };
  CP.createImageData = function (w, h) { if (w && typeof w === 'object') { h = w.height; w = w.width; } return { width: w, height: h, data: new Uint8ClampedArray(w * h * 4), colorSpace: 'srgb' }; };
  CP.getImageData = function (x, y, w, h) {
    stub('getImageData');
    var d = this.createImageData(w, h);
    if (HL.imageData) { try { HL.imageData(d, this._drawn || null, x, y); } catch (e) { HL.pageError('imageData', e); } }
    return d;
  };
  CP.putImageData = function () { stub('putImageData'); };
  CP.isPointInPath = function () { stub('isPointInPath'); return false; };
  CP.isPointInStroke = function () { stub('isPointInStroke'); return false; };
  CP.drawFocusIfNeeded = function () {};
  G.CanvasRenderingContext2D = CanvasRenderingContext2D;
  G.ImageData = function (w, h) { return { width: w, height: h, data: new Uint8ClampedArray(w * h * 4) }; };

  // ------------------------------------------------------------------ the canvas element
  var CV = HL.klass.canvas.prototype;
  CV._isCanvas = true;
  def(CV, 'width', function () { var v = this.getAttribute('width'); return v == null || !(+v >= 0) ? 300 : Math.floor(+v); }, function (v) { this.setAttribute('width', String(Math.max(0, Math.floor(+v) || 0))); if (this._ctx) this._ctx.reset(); });
  def(CV, 'height', function () { var v = this.getAttribute('height'); return v == null || !(+v >= 0) ? 150 : Math.floor(+v); }, function (v) { this.setAttribute('height', String(Math.max(0, Math.floor(+v) || 0))); if (this._ctx) this._ctx.reset(); });
  CV._cssW = function () { var r = HL.rectOf(this); return r[2] || this.width; };
  CV._cssH = function () { var r = HL.rectOf(this); return r[3] || this.height; };
  CV._cssScale = function () { var r = HL.rectOf(this); return r[2] > 0 && this.width > 0 ? this.width / r[2] : 1; };
  CV.getContext = function (kind) {
    if (kind !== '2d') { stub('canvas.getContext(' + kind + ')'); return null; }
    if (!this._ctx) { if (!this._name) this._name = this.getAttribute('id') === 'pv' ? 'pv' : 'off:' + (++HL.canvases); if (this._name === 'pv') HL.mainCanvas = this; this._ctx = new CanvasRenderingContext2D(this); }
    return this._ctx;
  };
  CV.toDataURL = function () { stub('canvas.toDataURL'); return 'data:,'; };
  CV.toBlob = function (cb) { stub('canvas.toBlob'); G.setTimeout(function () { cb(null); }, 0); };
  CV.transferControlToOffscreen = function () { throw new Error('headless: transferControlToOffscreen is not provided'); };
  CV.captureStream = function () { throw new Error('headless: captureStream is not provided'); };
  G.OffscreenCanvas = function (w, h) { var c = G.document.createElement('canvas'); c.width = w; c.height = h; return c; };

  // ------------------------------------------------------------------ images: answered by the host's policy, never the network
  var IM = HL.klass.img.prototype;
  def(IM, 'src', function () { return this._src || ''; }, function (v) {
    var el = this, url; try { url = new G.URL(String(v), G.location.href).href; } catch (e) { url = String(v); }
    el._src = url; el.setAttribute('src', String(v)); el._done = false; el._ok = false;
    var how = HL.imagePolicy ? HL.imagePolicy(url) : 'never';
    HL.requests.push({ url: url, kind: 'img', t: HL.clock.t, outcome: how });
    if (how === 'never') return;
    G.setTimeout(function () {
      if (el._src !== url) return;
      el._done = true; el._ok = how === 'ok';
      el.dispatchEvent(new G.Event(how === 'ok' ? 'load' : 'error'));
    }, HL.opts.latency || 0);
  });
  def(IM, 'complete', function () { return !this._src || !!this._done; });
  def(IM, 'naturalWidth', function () { return this._ok ? 256 : 0; });
  def(IM, 'naturalHeight', function () { return this._ok ? 256 : 0; });
  def(IM, 'width', function () { var v = this.getAttribute('width'); return v != null ? +v : this._ok ? 256 : 0; }, function (v) { this.setAttribute('width', v); });
  def(IM, 'height', function () { var v = this.getAttribute('height'); return v != null ? +v : this._ok ? 256 : 0; }, function (v) { this.setAttribute('height', v); });
  IM.decode = function () { var el = this; return new Promise(function (res, rej) { if (el._done) return el._ok ? res() : rej(new Error('headless: image not decoded')); el.addEventListener('load', function () { res(); }); el.addEventListener('error', function () { rej(new Error('headless: image not decoded')); }); }); };
  G.Image = function (w, h) { var im = G.document.createElement('img'); if (w != null) im.width = w; if (h != null) im.height = h; return im; };
  G.Image.prototype = IM;
  G.createImageBitmap = function () { stub('createImageBitmap'); return Promise.reject(new Error('headless: createImageBitmap is not provided')); };
})(globalThis);
