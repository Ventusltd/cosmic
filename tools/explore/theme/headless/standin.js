/* Drone View headless harness, part 1 of 4: the page stand-in (A2, ACCELERATE-10).

   This file is evaluated INSIDE a fresh node vm context by pilot-headless.mjs, before any Drone View script. It gives
   pilot.js and the pilot-*.js modules the few browser things they call: a small DOM (elements, attributes, classes,
   inline style, innerHTML, selectors, events that bubble), storage, location and history, timers and animation frames
   on a FIXED clock, fetch and Image answered by the host from local files only, and a canvas whose 2D context records
   every drawing call instead of painting it (canvas2d.js, part 2). window.js, part 3, is the window itself; page.js, part 4, names the layer behind each call.

   What it is not: a browser. There is no layout (rectangles are what the test declares, else zero), no CSS cascade
   (only :root custom properties are read from the page's style sheets), no pixels, no compositing, no real touch and
   no real time. headless/README.md lists the limits; anything a module calls that is only a stub is counted in
   __headless.stubs so a test can see what its scenario leaned on.

   Hand-written, no dependency. Apache-2.0 (as the theme). No globals besides the browser names it stands in for and
   __headless (the host's handle). */
(function (G) {
  'use strict';
  var host = G.__host, O = JSON.parse(host.opts);
  delete G.__host;
  var HL = { host: host, stubs: {}, errors: [], console: [], requests: [], navigations: [], dialogs: [], rects: [], opts: O };
  Object.defineProperty(G, '__headless', { value: HL, enumerable: false, configurable: false, writable: false });
  function stub(name) { HL.stubs[name] = (HL.stubs[name] || 0) + 1; }
  function pageError(kind, e) {
    var msg = e && e.stack ? String(e.stack) : String(e && e.message || e);
    HL.errors.push({ kind: kind, message: String(e && e.message || e), stack: msg, t: clock.t });
  }

  // ------------------------------------------------------------------ fixed clock, seeded random
  var clock = HL.clock = { t: 0, epoch: O.epoch, extra: 0, frame: 0 };
  var RealDate = Date;
  function FakeDate() {
    if (!new.target) return new FakeDate().toString();
    var a = Array.prototype.slice.call(arguments);
    return a.length ? Reflect.construct(RealDate, a, new.target) : Reflect.construct(RealDate, [FakeDate.now()], new.target);
  }
  FakeDate.prototype = RealDate.prototype;
  FakeDate.now = function () { return Math.floor(clock.epoch + clock.t + clock.extra); };   // whole milliseconds, as a real clock gives
  FakeDate.parse = RealDate.parse; FakeDate.UTC = RealDate.UTC;
  G.Date = FakeDate;
  var seed = (O.seed >>> 0) || 1;
  Math.random = function () {   // mulberry32: the same numbers on every run
    seed = (seed + 0x6D2B79F5) >>> 0; var t = seed;
    t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };

  // ------------------------------------------------------------------ console
  function fmt(a) {
    return Array.prototype.map.call(a, function (x) {
      if (typeof x === 'string') return x;
      if (x && x.stack && x.message) return String(x.stack);
      try { return JSON.stringify(x); } catch (e) { return String(x); }
    }).join(' ');
  }
  var con = {};
  ['log', 'info', 'debug', 'warn', 'error', 'trace'].forEach(function (lv) {
    con[lv] = function () { var text = fmt(arguments); HL.console.push({ level: lv, text: text, t: clock.t }); if (O.echo) host.log(lv, text); };
  });
  con.assert = function (c) { if (!c) con.error.apply(null, ['Assertion failed'].concat(Array.prototype.slice.call(arguments, 1))); };
  con.group = con.groupCollapsed = con.groupEnd = con.table = con.time = con.timeEnd = con.count = con.dir = function () {};
  G.console = con;

  // ------------------------------------------------------------------ tasks: timers, animation frames, idle callbacks
  var timers = [], tseq = 0, rafQ = [], idleQ = [], rafSeq = 0, depth = 0;
  function addTimer(fn, ms, args, every) {
    if (typeof fn !== 'function') throw new TypeError('headless: setTimeout needs a function');
    ms = +ms; if (!(ms > 0)) ms = 0;
    var lvl = depth + 1; if (lvl > 5 && ms < 4) ms = 4;   // nested timers are clamped to 4 ms, as in a browser
    var id = ++tseq; timers.push({ id: id, at: clock.t + ms, fn: fn, args: args, every: every ? Math.max(1, ms) : 0, lvl: lvl }); return id;
  }
  G.setTimeout = function (fn, ms) { return addTimer(fn, ms, Array.prototype.slice.call(arguments, 2), false); };
  G.setInterval = function (fn, ms) { return addTimer(fn, ms, Array.prototype.slice.call(arguments, 2), true); };
  G.clearTimeout = G.clearInterval = function (id) { for (var i = 0; i < timers.length; i++) if (timers[i].id === id) { timers.splice(i, 1); return; } };
  G.requestAnimationFrame = function (fn) { var id = ++rafSeq; rafQ.push({ id: id, fn: fn }); return id; };
  G.cancelAnimationFrame = function (id) { for (var i = 0; i < rafQ.length; i++) if (rafQ[i].id === id) { rafQ.splice(i, 1); return; } };
  G.requestIdleCallback = function (fn) { var id = ++rafSeq; idleQ.push({ id: id, fn: fn }); return id; };
  G.cancelIdleCallback = function (id) { for (var i = 0; i < idleQ.length; i++) if (idleQ[i].id === id) { idleQ.splice(i, 1); return; } };
  G.queueMicrotask = function (fn) { Promise.resolve().then(fn); };
  function guard(kind, fn, self, args) { try { return fn.apply(self, args || []); } catch (e) { pageError(kind, e); } }
  // The host runs ONE callback per evaluation, so the context's microtasks drain after each (as after a browser task).
  HL.nextTimer = function (until) {   // run the earliest timer due at or before `until`; false when none
    var best = -1;
    for (var i = 0; i < timers.length; i++) if (timers[i].at <= until && (best < 0 || timers[i].at < timers[best].at || (timers[i].at === timers[best].at && timers[i].id < timers[best].id))) best = i;
    if (best < 0) return false;
    var t = timers[best], due = t.at;
    if (t.every) t.at += t.every; else timers.splice(best, 1);
    if (due > clock.t) clock.t = due;
    clock.extra = 0;
    depth = t.lvl; try { guard('timer', t.fn, G, t.args); } finally { depth = 0; }
    return true;
  };
  var rafRun = [], idleRun = [];
  HL.beginFrame = function (t) { clock.t = t; clock.extra = 0; clock.frame++; if (HL.onFrame) HL.onFrame(); rafRun = rafQ; rafQ = []; return rafRun.length; };
  HL.nextRaf = function () { var r = rafRun.shift(); if (!r) return false; guard('frame', r.fn, G, [clock.t]); clock.extra = HL.work || 0; return true; };
  HL.beginIdle = function () { clock.extra = 0; idleRun = idleQ; idleQ = []; return idleRun.length; };
  HL.nextIdle = function () {
    var r = idleRun.shift(); if (!r) return false;
    guard('idle', r.fn, G, [{ didTimeout: false, timeRemaining: function () { return 50; } }]); return true;
  };
  HL.setTime = function (t) { if (t > clock.t) clock.t = t; clock.extra = 0; };
  HL.pending = function () { return { timers: timers.length, raf: rafQ.length, idle: idleQ.length, next: timers.reduce(function (m, x) { return Math.min(m, x.at); }, Infinity) }; };

  var perf = { timeOrigin: O.epoch, now: function () { return clock.t + clock.extra; }, mark: function () {}, measure: function () {}, clearMarks: function () {},
    getEntriesByType: function (ty) { return ty === 'resource' ? HL.requests.map(function (r) { return { name: r.url, entryType: 'resource', startTime: r.t, initiatorType: r.kind, duration: 0 }; }) : []; },
    getEntriesByName: function () { return []; }, getEntries: function () { return perf.getEntriesByType('resource'); } };
  G.performance = perf;

  // ------------------------------------------------------------------ events
  function Event(type, init) {
    init = init || {};
    this.type = String(type); this.bubbles = !!init.bubbles; this.cancelable = !!init.cancelable; this.composed = !!init.composed;
    this.defaultPrevented = false; this.target = null; this.currentTarget = null; this.eventPhase = 0; this.timeStamp = clock.t;
    this.isTrusted = false; this._stop = false; this._stopNow = false; this._path = []; this._passive = false;
  }
  Event.prototype.preventDefault = function () { if (this.cancelable && !this._passive) this.defaultPrevented = true; };
  Event.prototype.stopPropagation = function () { this._stop = true; };
  Event.prototype.stopImmediatePropagation = function () { this._stop = true; this._stopNow = true; };
  Event.prototype.composedPath = function () { return this._path.slice(); };
  Object.defineProperty(Event.prototype, 'srcElement', { get: function () { return this.target; } });
  Object.defineProperty(Event.prototype, 'returnValue', { get: function () { return !this.defaultPrevented; }, set: function (v) { if (v === false) this.preventDefault(); } });
  function sub(name, parent, fields) {
    var C = function (type, init) {
      parent.call(this, type, init); init = init || {};
      for (var k in fields) this[k] = k in init ? init[k] : fields[k];
    };
    C.prototype = Object.create(parent.prototype); C.prototype.constructor = C;
    Object.defineProperty(C, 'name', { value: name }); G[name] = C; return C;
  }
  G.Event = Event;
  var CustomEvent = sub('CustomEvent', Event, { detail: null });
  var UIEvent = sub('UIEvent', Event, { detail: 0, view: null });
  var MOUSE = { clientX: 0, clientY: 0, pageX: 0, pageY: 0, screenX: 0, screenY: 0, offsetX: 0, offsetY: 0, movementX: 0, movementY: 0, button: 0, buttons: 0,
                ctrlKey: false, shiftKey: false, altKey: false, metaKey: false, relatedTarget: null };
  var MouseEvent = sub('MouseEvent', UIEvent, MOUSE);
  var PointerEvent = sub('PointerEvent', MouseEvent, { pointerId: 0, pointerType: 'mouse', isPrimary: true, width: 1, height: 1, pressure: 0, tiltX: 0, tiltY: 0 });
  var WheelEvent = sub('WheelEvent', MouseEvent, { deltaX: 0, deltaY: 0, deltaZ: 0, deltaMode: 0 });
  var KeyboardEvent = sub('KeyboardEvent', UIEvent, { key: '', code: '', location: 0, repeat: false, isComposing: false, ctrlKey: false, shiftKey: false, altKey: false, metaKey: false });
  KeyboardEvent.prototype.getModifierState = function (k) { return !!this[{ Shift: 'shiftKey', Control: 'ctrlKey', Alt: 'altKey', Meta: 'metaKey' }[k]]; };
  sub('FocusEvent', UIEvent, { relatedTarget: null });
  sub('InputEvent', UIEvent, { data: null, inputType: '' });
  sub('TouchEvent', UIEvent, { touches: [], targetTouches: [], changedTouches: [], ctrlKey: false, shiftKey: false, altKey: false, metaKey: false });
  sub('HashChangeEvent', Event, { oldURL: '', newURL: '' });
  sub('PopStateEvent', Event, { state: null });
  sub('MessageEvent', Event, { data: null, origin: '', source: null });
  sub('ErrorEvent', Event, { message: '', filename: '', lineno: 0, colno: 0, error: null });
  sub('ProgressEvent', Event, { lengthComputable: false, loaded: 0, total: 0 });
  sub('DeviceOrientationEvent', Event, { alpha: null, beta: null, gamma: null, absolute: false });

  function EventTarget() { this._ls = null; }
  EventTarget.prototype.addEventListener = function (type, fn, o) {
    if (!fn) return;
    var cap = o === true || !!(o && o.capture), ls = this._ls || (this._ls = {}), a = ls[type] || (ls[type] = []);
    for (var i = 0; i < a.length; i++) if (a[i].fn === fn && a[i].cap === cap) return;
    var rec = { fn: fn, cap: cap, once: !!(o && o.once), passive: !!(o && o.passive) }; a.push(rec);
    if (o && o.signal && o.signal.addEventListener) { var self = this; o.signal.addEventListener('abort', function () { self.removeEventListener(type, fn, cap); }); }
  };
  EventTarget.prototype.removeEventListener = function (type, fn, o) {
    var cap = o === true || !!(o && o.capture), a = this._ls && this._ls[type]; if (!a) return;
    for (var i = 0; i < a.length; i++) if (a[i].fn === fn && a[i].cap === cap) { a.splice(i, 1); return; }
  };
  var winET = null;   // the window's listeners live on a private target, so the page gets no extra global
  function fire(node, ev, phase) {
    var a = node._ls && node._ls[ev.type], self = node === winET ? G : node; ev.currentTarget = self; ev.eventPhase = phase;
    if (a) {
      a = a.slice();
      for (var i = 0; i < a.length && !ev._stopNow; i++) {
        var l = a[i];
        if (phase === 1 && !l.cap) continue; if (phase === 3 && l.cap) continue;
        if (l.once) node.removeEventListener(ev.type, l.fn, l.cap);
        ev._passive = l.passive;
        try { if (typeof l.fn === 'function') l.fn.call(self, ev); else if (l.fn && typeof l.fn.handleEvent === 'function') l.fn.handleEvent(ev); } catch (e) { pageError('listener ' + ev.type, e); }
        ev._passive = false;
      }
    }
    if (phase !== 1 && !ev._stopNow) { var h = self['on' + ev.type]; if (typeof h === 'function') { try { if (h.call(self, ev) === false) ev.preventDefault(); } catch (e) { pageError('on' + ev.type, e); } } }
  }
  EventTarget.prototype.dispatchEvent = function (ev) {
    if (!ev || typeof ev.type !== 'string') throw new TypeError('headless: dispatchEvent needs an Event');
    ev.target = this === winET ? G : this; ev._stop = false; ev._stopNow = false;
    var path = [this], n = this;
    while (n && n.parentNode) { n = n.parentNode; path.push(n); }
    if (path[path.length - 1] === doc) path.push(winET);
    ev._path = path.map(function (x) { return x === winET ? G : x; });
    for (var i = path.length - 1; i > 0 && !ev._stop; i--) fire(path[i], ev, 1);
    if (!ev._stop) fire(this, ev, 2);
    if (ev.bubbles) for (i = 1; i < path.length && !ev._stop; i++) fire(path[i], ev, 3);
    ev.currentTarget = null; ev.eventPhase = 0;
    return !ev.defaultPrevented;
  };
  G.EventTarget = EventTarget;
  winET = HL.winET = new EventTarget();

  // ------------------------------------------------------------------ selectors (a subset; an unknown form throws)
  var selCache = new Map();
  function selErr(sel, why) { var e = new Error("headless: selector not supported: '" + sel + "' (" + why + ')'); e.name = 'SyntaxError'; return e; }
  function parseSel(sel) {
    var hit = selCache.get(sel); if (hit) return hit;
    var s = String(sel), i = 0, list = [], cur = [], comp = null, comb = null;
    function ident() {
      var st = i;
      while (i < s.length) { var c = s[i]; if (c === '\\') { i += 2; continue; } if (/[\w\- -￿]/.test(c)) i++; else break; }
      if (i === st) throw selErr(sel, 'name expected at ' + st);
      return s.slice(st, i).replace(/\\(.)/g, '$1');
    }
    function need() { if (!comp) { comp = { tag: null, id: null, cls: [], attrs: [], ps: [] }; cur.push({ comb: cur.length ? (comb || ' ') : null, c: comp }); comb = null; } return comp; }
    function endCompound() { comp = null; }
    function balanced() {   // after '(' ; returns the inside
      var depth = 1, st = i, q = null;
      for (; i < s.length; i++) {
        var c = s[i];
        if (q) { if (c === '\\') i++; else if (c === q) q = null; continue; }
        if (c === '"' || c === "'") q = c; else if (c === '(') depth++; else if (c === ')' && --depth === 0) { var inner = s.slice(st, i); i++; return inner; }
      }
      throw selErr(sel, 'unclosed (');
    }
    while (i < s.length) {
      var c = s[i];
      if (/\s/.test(c)) { i++; if (comp) { endCompound(); } continue; }
      if (c === ',') { if (!cur.length) throw selErr(sel, 'empty selector'); list.push(cur); cur = []; comp = null; comb = null; i++; continue; }
      if (c === '>' || c === '+' || c === '~') { endCompound(); comb = c; i++; continue; }
      if (c === '*') { need(); i++; continue; }
      if (c === '#') { i++; need().id = ident(); continue; }
      if (c === '.') { i++; need().cls.push(ident()); continue; }
      if (c === '[') {
        i++; while (/\s/.test(s[i])) i++;
        var name = ident().toLowerCase(), op = null, val = null, ci = false; while (/\s/.test(s[i])) i++;
        if (s[i] !== ']') {
          var m = /^([~|^$*]?=)/.exec(s.slice(i, i + 2)); if (!m) throw selErr(sel, 'attribute operator');
          op = m[1]; i += op.length; while (/\s/.test(s[i])) i++;
          if (s[i] === '"' || s[i] === "'") { var q = s[i], st = ++i; while (i < s.length && s[i] !== q) { if (s[i] === '\\') i++; i++; } val = s.slice(st, i).replace(/\\(.)/g, '$1'); i++; }
          else { st = i; while (i < s.length && !/[\s\]]/.test(s[i])) i++; val = s.slice(st, i); }
          while (/\s/.test(s[i])) i++;
          if (s[i] === 'i' || s[i] === 'I') { ci = true; i++; while (/\s/.test(s[i])) i++; }
        }
        if (s[i] !== ']') throw selErr(sel, '] expected');
        i++; need().attrs.push({ n: name, op: op, v: ci && val != null ? val.toLowerCase() : val, ci: ci }); continue;
      }
      if (c === ':') {
        i++; var pe = false; if (s[i] === ':') { pe = true; i++; }
        var pn = ident().toLowerCase(), arg = null; if (s[i] === '(') { i++; arg = balanced(); }
        if (pe) { need().ps.push({ n: '::', a: pn }); continue; }
        if (pn === 'not' || pn === 'is' || pn === 'where' || pn === 'has') arg = pn === 'has' ? arg.trim() : parseSel(arg);
        else if (pn === 'nth-child' || pn === 'nth-last-child') arg = nth(arg, sel);
        need().ps.push({ n: pn, a: arg }); continue;
      }
      if (/[a-zA-Z_\\]/.test(c)) { need().tag = ident().toLowerCase(); continue; }
      throw selErr(sel, "unexpected '" + c + "' at " + i);
    }
    if (!cur.length) throw selErr(sel, 'empty selector');
    list.push(cur); selCache.set(sel, list); return list;
  }
  function nth(arg, sel) {
    arg = String(arg).trim().toLowerCase();
    if (arg === 'odd') return [2, 1]; if (arg === 'even') return [2, 0];
    var m = /^([+-]?\d*)n\s*([+-]\s*\d+)?$/.exec(arg);
    if (m) return [m[1] === '' || m[1] === '+' ? 1 : m[1] === '-' ? -1 : +m[1], m[2] ? +m[2].replace(/\s/g, '') : 0];
    if (/^[+-]?\d+$/.test(arg)) return [0, +arg];
    throw selErr(sel, 'nth-child(' + arg + ')');
  }
  function elIndex(el, fromEnd) { var p = el.parentNode, n = 0; if (!p) return 1; var k = p._kids; if (fromEnd) { for (var i = k.length - 1; i >= 0; i--) if (k[i].nodeType === 1) { n++; if (k[i] === el) return n; } } else for (i = 0; i < k.length; i++) if (k[i].nodeType === 1) { n++; if (k[i] === el) return n; } return n; }
  function matchCompound(el, c, scope) {
    if (c.tag && el.localName !== c.tag) return false;
    if (c.id != null && el.getAttribute('id') !== c.id) return false;
    var i;
    if (c.cls.length) { var cl = ' ' + (el.getAttribute('class') || '').replace(/\s+/g, ' ') + ' '; for (i = 0; i < c.cls.length; i++) if (cl.indexOf(' ' + c.cls[i] + ' ') < 0) return false; }
    for (i = 0; i < c.attrs.length; i++) {
      var a = c.attrs[i], v = el.getAttribute(a.n); if (v == null) return false;
      if (a.op == null) continue; if (a.ci) v = v.toLowerCase();
      var w = a.v;
      if (a.op === '=') { if (v !== w) return false; }
      else if (a.op === '^=') { if (!w || v.indexOf(w) !== 0) return false; }
      else if (a.op === '$=') { if (!w || v.slice(-w.length) !== w) return false; }
      else if (a.op === '*=') { if (!w || v.indexOf(w) < 0) return false; }
      else if (a.op === '~=') { if (!w || (' ' + v.replace(/\s+/g, ' ') + ' ').indexOf(' ' + w + ' ') < 0) return false; }
      else if (a.op === '|=') { if (v !== w && v.indexOf(w + '-') !== 0) return false; }
    }
    for (i = 0; i < c.ps.length; i++) {
      var p = c.ps[i], n = p.n, ok;
      if (n === '::') return false;
      if (n === 'not') ok = !matchList(el, p.a, scope);
      else if (n === 'is' || n === 'where') ok = matchList(el, p.a, scope);
      else if (n === 'has') { var rel = /^[>+~]/.test(p.a) ? ':scope ' + p.a : ':scope ' + p.a; ok = queryAll(el, rel, el).length > 0; }
      else if (n === 'first-child') ok = elIndex(el) === 1;
      else if (n === 'last-child') ok = elIndex(el, true) === 1;
      else if (n === 'only-child') ok = elIndex(el) === 1 && elIndex(el, true) === 1;
      else if (n === 'nth-child' || n === 'nth-last-child') { var ix = elIndex(el, n === 'nth-last-child'), A = p.a[0], B = p.a[1]; ok = A === 0 ? ix === B : (ix - B) / A >= 0 && (ix - B) % A === 0; }
      else if (n === 'checked') ok = !!el.checked || (el.localName === 'option' && !!el.selected);
      else if (n === 'disabled') ok = el.hasAttribute('disabled');
      else if (n === 'enabled') ok = /^(button|input|select|textarea)$/.test(el.localName) && !el.hasAttribute('disabled');
      else if (n === 'focus' || n === 'focus-visible') ok = doc.activeElement === el;
      else if (n === 'focus-within') ok = !!doc.activeElement && el.contains(doc.activeElement);
      else if (n === 'hover' || n === 'active' || n === 'target' || n === 'visited') ok = false;
      else if (n === 'empty') ok = el._kids.length === 0;
      else if (n === 'root') ok = el === doc.documentElement;
      else if (n === 'scope') ok = el === scope;
      else if (n === 'link' || n === 'any-link') ok = el.localName === 'a' && el.hasAttribute('href');
      else throw selErr(':' + n, 'pseudo-class');
      if (!ok) return false;
    }
    return true;
  }
  function matchComplex(el, parts, k, scope) {
    if (!matchCompound(el, parts[k].c, scope)) return false;
    if (k === 0) return true;
    var comb = parts[k].comb, n;
    if (comb === '>') { n = el.parentNode; return !!n && n.nodeType === 1 && matchComplex(n, parts, k - 1, scope); }
    if (comb === ' ') { for (n = el.parentNode; n && n.nodeType === 1; n = n.parentNode) if (matchComplex(n, parts, k - 1, scope)) return true; return false; }
    if (comb === '+') { n = el.previousElementSibling; return !!n && matchComplex(n, parts, k - 1, scope); }
    for (n = el.previousElementSibling; n; n = n.previousElementSibling) if (matchComplex(n, parts, k - 1, scope)) return true;   // '~'
    return false;
  }
  function matchList(el, list, scope) { for (var i = 0; i < list.length; i++) if (matchComplex(el, list[i], list[i].length - 1, scope)) return true; return false; }
  function walk(root, fn) {   // elements under root, document order; fn returning true stops
    var k = root._kids;
    for (var i = 0; i < k.length; i++) { var n = k[i]; if (n.nodeType !== 1) continue; if (fn(n) === true) return true; if (walk(n, fn)) return true; }
    return false;
  }
  function queryAll(root, sel, scope) { var list = parseSel(sel), out = []; walk(root, function (n) { if (matchList(n, list, scope || root)) out.push(n); }); return out; }
  function queryOne(root, sel) { var list = parseSel(sel), hit = null; walk(root, function (n) { if (matchList(n, list, root)) { hit = n; return true; } }); return hit; }
  function nodeList(a) { a.item = function (i) { return this[i] || null; }; return a; }

  // ------------------------------------------------------------------ nodes
  var ENT = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ', middot: '·', hellip: '…', ndash: '–', mdash: '—', times: '×', deg: '°',
              copy: '©', rarr: '→', larr: '←', uarr: '↑', darr: '↓', lsaquo: '‹', rsaquo: '›', laquo: '«', raquo: '»', bull: '•', check: '✓', minus: '−', plusmn: '±', thinsp: ' ', ensp: ' ', emsp: ' ' };
  function decode(s) {
    return s.indexOf('&') < 0 ? s : s.replace(/&(#x[0-9a-f]+|#\d+|[a-z][a-z0-9]*);/gi, function (m, e) {
      if (e[0] === '#') { var c = e[1] === 'x' || e[1] === 'X' ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10); return isFinite(c) ? String.fromCodePoint(c) : m; }
      return Object.prototype.hasOwnProperty.call(ENT, e) ? ENT[e] : m;
    });
  }
  function escText(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/ /g, '&nbsp;'); }
  function escAttr(s) { return String(s).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/ /g, '&nbsp;'); }

  function Node() { EventTarget.call(this); this.parentNode = null; this._kids = []; }
  Node.prototype = Object.create(EventTarget.prototype); Node.prototype.constructor = Node;
  Node.ELEMENT_NODE = 1; Node.TEXT_NODE = 3; Node.COMMENT_NODE = 8; Node.DOCUMENT_NODE = 9; Node.DOCUMENT_FRAGMENT_NODE = 11;
  Node.DOCUMENT_POSITION_DISCONNECTED = 1; Node.DOCUMENT_POSITION_PRECEDING = 2; Node.DOCUMENT_POSITION_FOLLOWING = 4; Node.DOCUMENT_POSITION_CONTAINS = 8; Node.DOCUMENT_POSITION_CONTAINED_BY = 16;
  var NP = Node.prototype;
  function def(proto, name, get, set) { Object.defineProperty(proto, name, { get: get, set: set, enumerable: true, configurable: true }); }
  function idDirty() { if (doc) doc._ids = null; }
  function detach(n) { var p = n.parentNode; if (!p) return; var i = p._kids.indexOf(n); if (i >= 0) p._kids.splice(i, 1); n.parentNode = null; if (n.nodeType === 1) idDirty(); if (HL.mutated) HL.mutated(p, 'childList'); }
  function adopt(parent, n, before) {
    if (n === parent || (n.nodeType === 1 && n.contains(parent))) throw new Error('headless: a node cannot be inserted into itself');
    if (n.nodeType === 11) { n._kids.slice().forEach(function (k) { adopt(parent, k, before); }); return n; }
    detach(n);
    var i = before ? parent._kids.indexOf(before) : -1;
    if (before && i < 0) throw new Error('headless: insertBefore reference is not a child');
    if (i < 0) parent._kids.push(n); else parent._kids.splice(i, 0, n);
    n.parentNode = parent; if (n.nodeType === 1) idDirty();
    if (HL.mutated) HL.mutated(parent, 'childList');
    if (HL.adopted && n.nodeType === 1) HL.adopted(n);
    return n;
  }
  NP.appendChild = function (n) { return adopt(this, n, null); };
  NP.insertBefore = function (n, ref) { return adopt(this, n, ref || null); };
  NP.removeChild = function (n) { if (n.parentNode !== this) throw new Error('headless: removeChild of a node that is not a child'); detach(n); return n; };
  NP.replaceChild = function (n, old) { adopt(this, n, old); detach(old); return old; };
  NP.remove = function () { detach(this); };
  NP.contains = function (o) { for (var n = o; n; n = n.parentNode) if (n === this) return true; return false; };
  NP.hasChildNodes = function () { return this._kids.length > 0; };
  NP.getRootNode = function () { var n = this; while (n.parentNode) n = n.parentNode; return n; };
  NP.compareDocumentPosition = function (o) {
    if (o === this) return 0;
    if (this.contains(o)) return 20; if (o.contains(this)) return 10;
    var order = []; (function w(n) { order.push(n); n._kids.forEach(w); })(this.getRootNode());
    var a = order.indexOf(this), b = order.indexOf(o); if (b < 0) return 1;
    return a < b ? 4 : 2;
  };
  NP.cloneNode = function (deep) {
    var c;
    if (this.nodeType === 3) return new Text(this.data);
    if (this.nodeType === 8) return new Comment(this.data);
    if (this.nodeType === 11) c = new Fragment();
    else { c = doc.createElement(this.localName); this._attrs.forEach(function (v, k) { c.setAttribute(k, v); }); if ('_value' in this) c._value = this._value; if ('_checked' in this) c._checked = this._checked; }
    if (deep) this._kids.forEach(function (k) { c.appendChild(k.cloneNode(true)); });
    return c;
  };
  def(NP, 'childNodes', function () { return nodeList(this._kids.slice()); });
  def(NP, 'firstChild', function () { return this._kids[0] || null; });
  def(NP, 'lastChild', function () { return this._kids[this._kids.length - 1] || null; });
  def(NP, 'nextSibling', function () { var p = this.parentNode; if (!p) return null; return p._kids[p._kids.indexOf(this) + 1] || null; });
  def(NP, 'previousSibling', function () { var p = this.parentNode; if (!p) return null; return p._kids[p._kids.indexOf(this) - 1] || null; });
  def(NP, 'parentElement', function () { var p = this.parentNode; return p && p.nodeType === 1 ? p : null; });
  def(NP, 'ownerDocument', function () { return this === doc ? null : doc; });
  def(NP, 'isConnected', function () { return this.getRootNode() === doc; });
  def(NP, 'nodeValue', function () { return this.nodeType === 3 || this.nodeType === 8 ? this.data : null; }, function (v) { if (this.nodeType === 3 || this.nodeType === 8) this.data = String(v); });
  def(NP, 'textContent', function () {
    if (this.nodeType === 3 || this.nodeType === 8) return this.data;
    var s = ''; (function w(n) { for (var i = 0; i < n._kids.length; i++) { var k = n._kids[i]; if (k.nodeType === 3) s += k.data; else if (k.nodeType === 1) w(k); } })(this); return s;
  }, function (v) {
    if (this.nodeType === 3 || this.nodeType === 8) { this.data = String(v); if (HL.mutated) HL.mutated(this, 'characterData'); return; }
    var had = this._kids.some(function (k) { return k.nodeType === 1; });
    this._kids.forEach(function (k) { k.parentNode = null; }); this._kids = []; if (had) idDirty();
    v = v == null ? '' : String(v); if (v !== '') { var t = new Text(v); t.parentNode = this; this._kids.push(t); }
    if (HL.mutated) HL.mutated(this, 'childList');
  });
  function Text(d) { Node.call(this); this.data = String(d); }
  Text.prototype = Object.create(NP); Text.prototype.constructor = Text; Text.prototype.nodeType = 3; Text.prototype.nodeName = '#text';
  def(Text.prototype, 'length', function () { return this.data.length; });
  def(Text.prototype, 'wholeText', function () { return this.data; });
  function Comment(d) { Node.call(this); this.data = String(d); }
  Comment.prototype = Object.create(NP); Comment.prototype.constructor = Comment; Comment.prototype.nodeType = 8; Comment.prototype.nodeName = '#comment';
  function Fragment() { Node.call(this); }
  Fragment.prototype = Object.create(NP); Fragment.prototype.constructor = Fragment; Fragment.prototype.nodeType = 11; Fragment.prototype.nodeName = '#document-fragment';

  // ---- inline style
  function camel(k) { return k.replace(/-([a-z])/g, function (m, c) { return c.toUpperCase(); }); }
  function kebab(k) { return k.replace(/[A-Z]/g, function (c) { return '-' + c.toLowerCase(); }); }
  function Style(el) { Object.defineProperty(this, '_el', { value: el, enumerable: false }); Object.defineProperty(this, '_custom', { value: {}, enumerable: false, writable: true }); }
  Style.prototype.setProperty = function (k, v) { k = String(k); if (v == null || v === '') return this.removeProperty(k); if (k.indexOf('--') === 0) this._custom[k] = String(v); else this[camel(k)] = String(v); };
  Style.prototype.getPropertyValue = function (k) { k = String(k); if (k.indexOf('--') === 0) return this._custom[k] || ''; var v = this[camel(k)]; return v == null ? '' : String(v); };
  Style.prototype.removeProperty = function (k) { k = String(k); var old = this.getPropertyValue(k); if (k.indexOf('--') === 0) delete this._custom[k]; else delete this[camel(k)]; return old; };
  def(Style.prototype, 'cssText', function () {
    var out = [], self = this;
    Object.keys(this).forEach(function (k) { if (self[k] != null && self[k] !== '') out.push(kebab(k) + ': ' + self[k] + ';'); });
    Object.keys(this._custom).forEach(function (k) { out.push(k + ': ' + self._custom[k] + ';'); });
    return out.join(' ');
  }, function (text) {
    var self = this; Object.keys(this).forEach(function (k) { delete self[k]; }); this._custom = {};
    String(text || '').split(';').forEach(function (d) { var i = d.indexOf(':'); if (i < 0) return; var k = d.slice(0, i).trim(), v = d.slice(i + 1).trim(); if (k && v) self.setProperty(k, v.replace(/\s*!important$/, '')); });
  });
  def(Style.prototype, 'length', function () { return Object.keys(this).length + Object.keys(this._custom).length; });

  // ---- elements
  var VOID = { area: 1, base: 1, br: 1, col: 1, embed: 1, hr: 1, img: 1, input: 1, link: 1, meta: 1, param: 1, source: 1, track: 1, wbr: 1 };
  var RAW = { script: 1, style: 1, textarea: 1, title: 1 };
  function Element(tag) { Node.call(this); this.localName = String(tag).toLowerCase(); this._attrs = new Map(); this._style = null; this._cl = null; }
  Element.prototype = Object.create(NP); Element.prototype.constructor = Element; Element.prototype.nodeType = 1;
  var EP = Element.prototype;
  def(EP, 'tagName', function () { return this.localName.toUpperCase(); });
  def(EP, 'nodeName', function () { return this.localName.toUpperCase(); });
  EP.getAttribute = function (k) { k = String(k).toLowerCase(); if (k === 'style' && this._style) return this._style.cssText; var v = this._attrs.get(k); return v === undefined ? null : v; };
  EP.setAttribute = function (k, v) {
    k = String(k).toLowerCase(); v = String(v);
    if (k === 'style') { this.style.cssText = v; return; }
    if (k === 'id' && this._attrs.get('id') !== v) idDirty();
    this._attrs.set(k, v);
    if (k === 'value' && !this._dirtyValue && '_value' in this) this._value = v;
    if (k === 'checked' && '_checked' in this) this._checked = true;
    if (HL.mutated) HL.mutated(this, 'attributes', k);
  };
  EP.removeAttribute = function (k) { k = String(k).toLowerCase(); if (k === 'style') { this._style = null; return; } if (k === 'id') idDirty(); this._attrs.delete(k); if (HL.mutated) HL.mutated(this, 'attributes', k); };
  EP.hasAttribute = function (k) { k = String(k).toLowerCase(); return k === 'style' ? !!(this._style && this._style.cssText) : this._attrs.has(k); };
  EP.toggleAttribute = function (k, force) { var on = force === undefined ? !this.hasAttribute(k) : !!force; if (on) this.setAttribute(k, ''); else this.removeAttribute(k); return on; };
  EP.getAttributeNames = function () { return Array.from(this._attrs.keys()); };
  def(EP, 'attributes', function () { var a = []; this._attrs.forEach(function (v, k) { a.push({ name: k, value: v }); }); return a; });
  def(EP, 'style', function () { return this._style || (this._style = new Style(this)); }, function (v) { this.style.cssText = v; });
  def(EP, 'classList', function () {
    if (this._cl) return this._cl;
    var el = this, get = function () { return (el.getAttribute('class') || '').split(/\s+/).filter(Boolean); }, put = function (a) { el.setAttribute('class', a.join(' ')); };
    var cl = { add: function () { var a = get(); for (var i = 0; i < arguments.length; i++) if (a.indexOf(String(arguments[i])) < 0) a.push(String(arguments[i])); put(a); },
      remove: function () { var a = get(), r = Array.prototype.map.call(arguments, String); put(a.filter(function (x) { return r.indexOf(x) < 0; })); },
      contains: function (c) { return get().indexOf(String(c)) >= 0; },
      toggle: function (c, force) { var on = force === undefined ? !cl.contains(c) : !!force; if (on) cl.add(c); else cl.remove(c); return on; },
      replace: function (a, b) { if (!cl.contains(a)) return false; cl.remove(a); cl.add(b); return true; },
      item: function (i) { return get()[i] || null; }, forEach: function (fn) { get().forEach(fn); }, toString: function () { return get().join(' '); } };
    Object.defineProperty(cl, 'length', { get: function () { return get().length; } });
    Object.defineProperty(cl, 'value', { get: function () { return get().join(' '); }, set: function (v) { el.setAttribute('class', String(v)); } });
    return (this._cl = cl);
  });
  def(EP, 'dataset', function () {
    var el = this;
    return new Proxy({}, {
      get: function (t, k) { if (typeof k !== 'string') return undefined; var v = el.getAttribute('data-' + kebab(k)); return v == null ? undefined : v; },
      set: function (t, k, v) { el.setAttribute('data-' + kebab(String(k)), v); return true; },
      has: function (t, k) { return typeof k === 'string' && el.hasAttribute('data-' + kebab(k)); },
      deleteProperty: function (t, k) { el.removeAttribute('data-' + kebab(String(k))); return true; },
      ownKeys: function () { return el.getAttributeNames().filter(function (n) { return n.indexOf('data-') === 0; }).map(function (n) { return camel(n.slice(5)); }); },
      getOwnPropertyDescriptor: function (t, k) { var v = el.getAttribute('data-' + kebab(String(k))); return v == null ? undefined : { value: v, enumerable: true, configurable: true, writable: true }; }
    });
  });
  // reflected attributes
  function reflect(prop, attr, kind, dflt) {
    def(EP, prop, function () {
      var v = this.getAttribute(attr);
      if (kind === 'bool') return v != null;
      if (kind === 'num') return v == null || isNaN(+v) ? dflt : +v;
      return v == null ? (dflt || '') : v;
    }, function (v) {
      if (kind === 'bool') { if (v) this.setAttribute(attr, ''); else this.removeAttribute(attr); }
      else this.setAttribute(attr, v);
    });
  }
  [['id', 'id'], ['className', 'class'], ['title', 'title'], ['lang', 'lang'], ['dir', 'dir'], ['name', 'name'], ['placeholder', 'placeholder'], ['alt', 'alt'], ['rel', 'rel'],
   ['target', 'target'], ['download', 'download'], ['htmlFor', 'for'], ['role', 'role'], ['media', 'media'], ['content', 'content'], ['crossOrigin', 'crossorigin'],
   ['autocomplete', 'autocomplete'], ['inputMode', 'inputmode'], ['enterKeyHint', 'enterkeyhint'], ['accessKey', 'accesskey'], ['min', 'min'], ['max', 'max'], ['step', 'step'],
   ['loading', 'loading'], ['decoding', 'decoding'], ['slot', 'slot'], ['ariaLabel', 'aria-label'], ['ariaHidden', 'aria-hidden'], ['ariaExpanded', 'aria-expanded'], ['ariaPressed', 'aria-pressed'],
   ['ariaChecked', 'aria-checked'], ['ariaSelected', 'aria-selected'], ['ariaLive', 'aria-live'], ['ariaModal', 'aria-modal']].forEach(function (p) { reflect(p[0], p[1], 'str'); });
  [['hidden', 'hidden'], ['disabled', 'disabled'], ['readOnly', 'readonly'], ['required', 'required'], ['multiple', 'multiple'], ['autofocus', 'autofocus'], ['open', 'open'],
   ['inert', 'inert'], ['defer', 'defer'], ['async', 'async'], ['draggable', 'draggable'], ['noValidate', 'novalidate'], ['defaultChecked', 'checked']].forEach(function (p) { reflect(p[0], p[1], 'bool'); });
  reflect('tabIndex', 'tabindex', 'num', -1); reflect('maxLength', 'maxlength', 'num', -1); reflect('colSpan', 'colspan', 'num', 1); reflect('rowSpan', 'rowspan', 'num', 1); reflect('size', 'size', 'num', 0);
  def(EP, 'type', function () { var v = this.getAttribute('type'); if (v != null) return v; return this.localName === 'button' ? 'submit' : this.localName === 'input' ? 'text' : ''; }, function (v) { this.setAttribute('type', v); });
  function absURL(v) { if (v == null || v === '') return ''; try { return new G.URL(v, G.location.href).href; } catch (e) { return String(v); } }
  def(EP, 'href', function () { return absURL(this.getAttribute('href')); }, function (v) { this.setAttribute('href', v); });
  def(EP, 'value', function () {
    if (this.localName === 'select') { var o = this.selectedOptions[0]; return o ? o.value : ''; }
    if (this.localName === 'option') { var a = this.getAttribute('value'); return a != null ? a : this.textContent; }
    if (this.localName === 'textarea' && !this._dirtyValue) return this.textContent;
    if ('_value' in this) return this._value; var v = this.getAttribute('value'); return v == null ? '' : v;
  }, function (v) {
    v = v == null ? '' : String(v);
    if (this.localName === 'select') { var os = this.options, hit = false; for (var i = 0; i < os.length; i++) { os[i]._selected = !hit && os[i].value === v; if (os[i]._selected) hit = true; } return; }
    this._value = v; this._dirtyValue = true;
  });
  def(EP, 'defaultValue', function () { var v = this.getAttribute('value'); return v == null ? '' : v; }, function (v) { this.setAttribute('value', v); });
  def(EP, 'checked', function () { return '_checked' in this ? this._checked : this.hasAttribute('checked'); }, function (v) { this._checked = !!v; });
  def(EP, 'selected', function () { return '_selected' in this ? this._selected : this.hasAttribute('selected'); }, function (v) { this._selected = !!v; });
  def(EP, 'options', function () { return nodeList(queryAll(this, 'option')); });
  def(EP, 'selectedOptions', function () { var os = this.options, sel = os.filter(function (o) { return o.selected; }); return nodeList(sel.length || this.multiple ? sel : os.slice(0, 1)); });
  def(EP, 'selectedIndex', function () { var os = this.options; for (var i = 0; i < os.length; i++) if (os[i].selected) return i; return os.length ? 0 : -1; }, function (ix) { var os = this.options; for (var i = 0; i < os.length; i++) os[i]._selected = i === +ix; });
  def(EP, 'form', function () { return this.closest('form'); });
  def(EP, 'labels', function () { var id = this.getAttribute('id'), out = id ? queryAll(doc, 'label[for="' + id.replace(/"/g, '\\"') + '"]') : []; var p = this.closest('label'); if (p && out.indexOf(p) < 0) out.push(p); return nodeList(out); });
  def(EP, 'files', function () { return this._files || []; }, function (v) { this._files = v; });
  def(EP, 'isContentEditable', function () { for (var n = this; n && n.nodeType === 1; n = n.parentNode) { var v = n.getAttribute('contenteditable'); if (v != null) return v !== 'false'; } return false; });
  def(EP, 'children', function () { return nodeList(this._kids.filter(function (k) { return k.nodeType === 1; })); });
  def(EP, 'childElementCount', function () { return this._kids.filter(function (k) { return k.nodeType === 1; }).length; });
  def(EP, 'firstElementChild', function () { for (var i = 0; i < this._kids.length; i++) if (this._kids[i].nodeType === 1) return this._kids[i]; return null; });
  def(EP, 'lastElementChild', function () { for (var i = this._kids.length - 1; i >= 0; i--) if (this._kids[i].nodeType === 1) return this._kids[i]; return null; });
  function sib(el, d) { var p = el.parentNode; if (!p) return null; for (var i = p._kids.indexOf(el) + d; i >= 0 && i < p._kids.length; i += d) if (p._kids[i].nodeType === 1) return p._kids[i]; return null; }
  def(EP, 'nextElementSibling', function () { return sib(this, 1); });
  def(EP, 'previousElementSibling', function () { return sib(this, -1); });
  function toNodes(args) { var f = new Fragment(); Array.prototype.forEach.call(args, function (a) { f.appendChild(a && a.nodeType ? a : new Text(String(a))); }); return f; }
  EP.append = function () { this.appendChild(toNodes(arguments)); };
  EP.prepend = function () { this.insertBefore(toNodes(arguments), this._kids[0] || null); };
  EP.before = function () { if (this.parentNode) this.parentNode.insertBefore(toNodes(arguments), this); };
  EP.after = function () { if (this.parentNode) this.parentNode.insertBefore(toNodes(arguments), this.nextSibling); };
  EP.replaceWith = function () { var p = this.parentNode; if (!p) return; p.insertBefore(toNodes(arguments), this); detach(this); };
  EP.replaceChildren = function () { this.textContent = ''; this.appendChild(toNodes(arguments)); };
  EP.querySelector = function (s) { return queryOne(this, s); };
  EP.querySelectorAll = function (s) { return nodeList(queryAll(this, s)); };
  EP.matches = function (s) { return matchList(this, parseSel(s), this); };
  EP.closest = function (s) { var list = parseSel(s); for (var n = this; n && n.nodeType === 1; n = n.parentNode) if (matchList(n, list, this)) return n; return null; };
  EP.getElementsByTagName = function (t) { return nodeList(queryAll(this, t)); };
  EP.getElementsByClassName = function (c) { return nodeList(queryAll(this, String(c).trim().split(/\s+/).map(function (x) { return '.' + x; }).join(''))); };
  EP.insertAdjacentElement = function (pos, el) {
    pos = String(pos).toLowerCase();
    if (pos === 'beforebegin') { if (this.parentNode) this.parentNode.insertBefore(el, this); }
    else if (pos === 'afterbegin') this.insertBefore(el, this._kids[0] || null);
    else if (pos === 'beforeend') this.appendChild(el);
    else if (pos === 'afterend') { if (this.parentNode) this.parentNode.insertBefore(el, this.nextSibling); }
    else throw new Error('headless: insertAdjacent position ' + pos);
    return el;
  };
  EP.insertAdjacentHTML = function (pos, html) { var f = new Fragment(); parseInto(f, String(html)); this.insertAdjacentElement(pos, f); };
  EP.insertAdjacentText = function (pos, t) { this.insertAdjacentElement(pos, new Text(String(t))); };
  def(EP, 'innerHTML', function () { return this._kids.map(serialize).join(''); }, function (html) { this.textContent = ''; parseInto(this, html == null ? '' : String(html)); if (HL.mutated) HL.mutated(this, 'childList'); });
  def(EP, 'outerHTML', function () { return serialize(this); });
  def(EP, 'innerText', function () { return this.textContent; }, function (v) { this.textContent = v; });
  function serialize(n) {
    if (n.nodeType === 3) return n.parentNode && RAW[n.parentNode.localName] ? n.data : escText(n.data);
    if (n.nodeType === 8) return '<!--' + n.data + '-->';
    var s = '<' + n.localName; n._attrs.forEach(function (v, k) { s += ' ' + k + '="' + escAttr(v) + '"'; });
    if (n._style && n._style.cssText) s += ' style="' + escAttr(n._style.cssText) + '"';
    s += '>'; if (VOID[n.localName]) return s;
    return s + n._kids.map(serialize).join('') + '</' + n.localName + '>';
  }
  // ---- layout stand-in: rectangles are declared by the test (page.rect), else zero; hidden things have none
  function shown(el) { for (var n = el; n && n.nodeType === 1; n = n.parentNode) { if (n.hasAttribute('hidden') || (n._style && n._style.display === 'none')) return false; } return el.isConnected; }
  function rectOf(el) {
    if (!shown(el)) return [0, 0, 0, 0];
    if (el._rect) return el._rect;
    for (var i = HL.rects.length - 1; i >= 0; i--) { var r = HL.rects[i]; if (el.matches(r.sel)) return r.box; }
    if (el === doc.documentElement || el === doc.body || el.getAttribute('id') === 'pv') return [0, 0, G.innerWidth, G.innerHeight];
    return [0, 0, 0, 0];
  }
  EP.getBoundingClientRect = function () { var r = rectOf(this); return { x: r[0], y: r[1], left: r[0], top: r[1], width: r[2], height: r[3], right: r[0] + r[2], bottom: r[1] + r[3], toJSON: function () { return { x: r[0], y: r[1], width: r[2], height: r[3] }; } }; };
  EP.getClientRects = function () { var r = this.getBoundingClientRect(); return r.width || r.height ? [r] : []; };
  ['offsetWidth', 'clientWidth', 'scrollWidth'].forEach(function (p) { def(EP, p, function () { return rectOf(this)[2]; }); });
  ['offsetHeight', 'clientHeight', 'scrollHeight'].forEach(function (p) { def(EP, p, function () { return rectOf(this)[3]; }); });
  def(EP, 'offsetLeft', function () { return rectOf(this)[0]; }); def(EP, 'offsetTop', function () { return rectOf(this)[1]; });
  def(EP, 'offsetParent', function () { return shown(this) && this.parentNode && this.parentNode.nodeType === 1 ? this.parentNode : null; });
  ['scrollTop', 'scrollLeft'].forEach(function (p) { def(EP, p, function () { return this['_' + p] || 0; }, function (v) { this['_' + p] = +v || 0; }); });
  EP.scrollIntoView = EP.scrollTo = EP.scrollBy = EP.scroll = function () {};
  EP.setPointerCapture = EP.releasePointerCapture = function () {}; EP.hasPointerCapture = function () { return false; };
  EP.select = EP.setSelectionRange = function () {};
  EP.animate = function () { stub('Element.animate'); return { cancel: function () {}, finish: function () {}, play: function () {}, pause: function () {}, finished: Promise.resolve(), onfinish: null, addEventListener: function () {} }; };
  EP.getAnimations = function () { return []; };
  EP.requestFullscreen = function () { stub('requestFullscreen'); return Promise.reject(new Error('headless: no fullscreen')); };
  EP.attachShadow = function () { throw new Error('headless: shadow DOM is not provided'); };
  EP.checkVisibility = function () { return shown(this); };
  EP.showModal = EP.show = function () { this.setAttribute('open', ''); };
  EP.close = function () { if (this.hasAttribute('open')) { this.removeAttribute('open'); this.dispatchEvent(new Event('close')); } };
  var FOCUSABLE = /^(a|button|input|select|textarea|summary)$/;
  EP.focus = function () {
    if (!this.isConnected || this.hasAttribute('disabled')) return;
    if (!(FOCUSABLE.test(this.localName) || this.hasAttribute('tabindex') || this.isContentEditable)) return;
    var old = doc._active; if (old === this) return;
    if (old && old !== doc.body) { old.dispatchEvent(new G.FocusEvent('blur', { relatedTarget: this })); old.dispatchEvent(new G.FocusEvent('focusout', { bubbles: true, relatedTarget: this })); }
    doc._active = this;
    this.dispatchEvent(new G.FocusEvent('focus', { relatedTarget: old || null })); this.dispatchEvent(new G.FocusEvent('focusin', { bubbles: true, relatedTarget: old || null }));
  };
  EP.blur = function () {
    if (doc._active !== this) return; doc._active = null;
    this.dispatchEvent(new G.FocusEvent('blur', {})); this.dispatchEvent(new G.FocusEvent('focusout', { bubbles: true }));
  };
  // click(): the event, then the few default actions the page relies on (checkbox, label, details, in-page link)
  HL.activate = function (el, ev) {
    var box = el.localName === 'input' && /^(checkbox|radio)$/.test(el.type), was;
    if (el.hasAttribute('disabled')) return true;
    if (box) { was = el.checked; el.checked = el.type === 'radio' ? true : !was; }
    var ok = el.dispatchEvent(ev);
    if (box) { if (!ok) el.checked = was; else { el.dispatchEvent(new Event('input', { bubbles: true })); el.dispatchEvent(new Event('change', { bubbles: true })); } return ok; }
    if (!ok) return ok;
    var a = el.closest('a[href]'), lab = el.closest('label'), sm = el.closest('summary');
    if (a) { var raw = a.getAttribute('href'); if (raw.charAt(0) === '#') G.location.hash = raw; else HL.navigations.push({ how: 'link', url: a.href, target: a.getAttribute('target') || '', t: clock.t }); }
    else if (lab && lab !== el) { var c = lab.htmlFor ? doc.getElementById(lab.htmlFor) : lab.querySelector('input,select,textarea,button'); if (c && c !== el && !el.closest('input,select,textarea,button')) c.click(); }
    else if (sm && sm.parentNode && sm.parentNode.localName === 'details') { sm.parentNode.toggleAttribute('open'); sm.parentNode.dispatchEvent(new Event('toggle')); }
    return ok;
  };
  EP.click = function () { HL.activate(this, new MouseEvent('click', { bubbles: true, cancelable: true, composed: true, view: G, detail: 1 })); };

  // ---- HTML parser (enough for pilot.html and the modules' innerHTML strings)
  var CLOSES = { li: ['li'], dt: ['dt', 'dd'], dd: ['dt', 'dd'], option: ['option'], tr: ['tr', 'td', 'th'], td: ['td', 'th'], th: ['td', 'th'], p: ['p'] };
  var BLOCK = /^(address|article|aside|blockquote|details|div|dl|fieldset|figure|footer|form|h[1-6]|header|hr|main|menu|nav|ol|p|pre|section|table|ul)$/;
  function parseInto(parent, html) {
    var i = 0, stack = [parent], n = html.length;
    function top() { return stack[stack.length - 1]; }
    function text(t) { if (t === '') return; var p = top(), last = p._kids[p._kids.length - 1]; t = RAW[p.localName] ? t : decode(t); if (last && last.nodeType === 3) last.data += t; else { var x = new Text(t); x.parentNode = p; p._kids.push(x); } }
    while (i < n) {
      var lt = html.indexOf('<', i);
      if (lt < 0) { text(html.slice(i)); break; }
      if (lt > i) text(html.slice(i, lt));
      if (html.startsWith('<!--', lt)) { var e = html.indexOf('-->', lt + 4), c = new Comment(html.slice(lt + 4, e < 0 ? n : e)); c.parentNode = top(); top()._kids.push(c); i = e < 0 ? n : e + 3; continue; }
      var nx = html.charAt(lt + 1);
      if (nx === '!' || nx === '?') { e = html.indexOf('>', lt); i = e < 0 ? n : e + 1; continue; }
      if (nx === '/') {
        e = html.indexOf('>', lt); if (e < 0) { i = n; break; }
        var name = html.slice(lt + 2, e).trim().toLowerCase();
        for (var k = stack.length - 1; k > 0; k--) if (stack[k].localName === name) { stack.length = k; break; }
        i = e + 1; continue;
      }
      var m = /^<([a-zA-Z][^\s/>]*)/.exec(html.substr(lt, 80));
      if (!m) { text('<'); i = lt + 1; continue; }
      var tag = m[1].toLowerCase(), el = doc ? doc.createElement(tag) : new Element(tag), j = lt + m[0].length, selfClose = false;
      for (;;) {   // attributes
        while (j < n && /\s/.test(html.charAt(j))) j++;
        var ch = html.charAt(j);
        if (j >= n) break;
        if (ch === '>') { j++; break; }
        if (ch === '/') { selfClose = true; j++; continue; }
        var st = j; while (j < n && !/[\s=>/]/.test(html.charAt(j))) j++;
        var an = html.slice(st, j), av = '';
        while (j < n && /\s/.test(html.charAt(j))) j++;
        if (html.charAt(j) === '=') {
          j++; while (j < n && /\s/.test(html.charAt(j))) j++;
          var q = html.charAt(j);
          if (q === '"' || q === "'") { var en = html.indexOf(q, j + 1); if (en < 0) en = n; av = html.slice(j + 1, en); j = en + 1; }
          else { st = j; while (j < n && !/[\s>]/.test(html.charAt(j))) j++; av = html.slice(st, j); }
        }
        if (an) el.setAttribute(an, decode(av));
      }
      var cl = CLOSES[tag];
      if (cl) for (k = stack.length - 1; k > 0; k--) { if (cl.indexOf(stack[k].localName) >= 0) { stack.length = k; break; } if (/^(ul|ol|dl|select|table|tbody|thead|tfoot|tr|div|section)$/.test(stack[k].localName)) break; }
      else if (BLOCK.test(tag) && top().localName === 'p' && stack.length > 1) stack.length--;
      el.parentNode = top(); top()._kids.push(el); idDirty();
      i = j;
      if (VOID[tag] || selfClose) continue;
      if (RAW[tag]) { var close = html.toLowerCase().indexOf('</' + tag, i), endAt = close < 0 ? n : close; if (endAt > i) { var x = new Text(tag === 'script' || tag === 'style' ? html.slice(i, endAt) : decode(html.slice(i, endAt))); x.parentNode = el; el._kids.push(x); } e = close < 0 ? -1 : html.indexOf('>', close); i = e < 0 ? n : e + 1; continue; }
      stack.push(el);
    }
  }
  HL.parseInto = parseInto;

  // ------------------------------------------------------------------ document
  var doc = null;
  function Document() { Node.call(this); this._ids = null; this._active = null; this.readyState = 'loading'; this.referrer = O.referrer || ''; this.cookie = ''; this.currentScript = null; this.fullscreenElement = null; this.title = ''; }
  Document.prototype = Object.create(NP); Document.prototype.constructor = Document; Document.prototype.nodeType = 9; Document.prototype.nodeName = '#document';
  var DP = Document.prototype;
  var TAGS = { canvas: 'HTMLCanvasElement', input: 'HTMLInputElement', button: 'HTMLButtonElement', a: 'HTMLAnchorElement', img: 'HTMLImageElement', select: 'HTMLSelectElement',
               textarea: 'HTMLTextAreaElement', dialog: 'HTMLDialogElement', details: 'HTMLDetailsElement', script: 'HTMLScriptElement', link: 'HTMLLinkElement', div: 'HTMLDivElement',
               span: 'HTMLSpanElement', label: 'HTMLLabelElement', form: 'HTMLFormElement', option: 'HTMLOptionElement', video: 'HTMLVideoElement', iframe: 'HTMLIFrameElement' };
  function HTMLElement(tag) { Element.call(this, tag); }
  HTMLElement.prototype = Object.create(EP); HTMLElement.prototype.constructor = HTMLElement;
  var KLASS = {};
  Object.keys(TAGS).forEach(function (t) { var C = function (tag) { HTMLElement.call(this, tag || t); }; C.prototype = Object.create(HTMLElement.prototype); C.prototype.constructor = C; Object.defineProperty(C, 'name', { value: TAGS[t] }); KLASS[t] = C; G[TAGS[t]] = C; });
  HL.klass = KLASS;
  DP.createElement = function (tag) { tag = String(tag).toLowerCase(); var C = KLASS[tag], el = C ? new C(tag) : new HTMLElement(tag); if (HL.onCreate) HL.onCreate(el); return el; };
  DP.createElementNS = function (ns, tag) { return this.createElement(String(tag).replace(/^.*:/, '')); };
  DP.createTextNode = function (t) { return new Text(t); };
  DP.createComment = function (t) { return new Comment(t); };
  DP.createDocumentFragment = function () { return new Fragment(); };
  DP.createEvent = function () { var e = new Event(''); e.initEvent = function (t, b, c) { this.type = t; this.bubbles = !!b; this.cancelable = !!c; }; e.initCustomEvent = function (t, b, c, d) { this.initEvent(t, b, c); this.detail = d; }; return e; };
  DP.getElementById = function (id) {
    if (!this._ids) { var m = this._ids = new Map(); walk(this, function (n) { var v = n._attrs.get('id'); if (v != null && !m.has(v)) m.set(v, n); }); }
    return this._ids.get(String(id)) || null;
  };
  DP.querySelector = EP.querySelector; DP.querySelectorAll = EP.querySelectorAll; DP.getElementsByTagName = EP.getElementsByTagName; DP.getElementsByClassName = EP.getElementsByClassName;
  DP.getElementsByName = function (nm) { return nodeList(queryAll(this, '[name="' + String(nm).replace(/"/g, '\\"') + '"]')); };
  DP.elementFromPoint = function (x, y) {   // the last declared rectangle (or the canvas) under the point; no stacking order
    var hit = null; walk(this, function (n) { if (n === doc.documentElement || n === doc.body) return; var r = rectOf(n); if (r[2] > 0 && r[3] > 0 && x >= r[0] && x < r[0] + r[2] && y >= r[1] && y < r[1] + r[3]) hit = n; });
    return hit || this.body;
  };
  DP.elementsFromPoint = function (x, y) { var e = this.elementFromPoint(x, y), out = []; for (; e && e.nodeType === 1; e = e.parentNode) out.push(e); return out; };
  DP.hasFocus = function () { return true; };
  DP.exitFullscreen = function () { return Promise.resolve(); };
  DP.getSelection = function () { return G.getSelection(); };
  DP.execCommand = function () { stub('document.execCommand'); return false; };
  DP.write = function () { throw new Error('headless: document.write is not provided'); };
  def(DP, 'documentElement', function () { return this.firstElementChild; });
  def(DP, 'firstElementChild', EP.__lookupGetter__('firstElementChild'));
  def(DP, 'children', EP.__lookupGetter__('children'));
  def(DP, 'head', function () { return queryOne(this, 'head'); });
  def(DP, 'body', function () { return queryOne(this, 'body'); });
  def(DP, 'activeElement', function () { return this._active && this._active.isConnected ? this._active : this.body; });
  def(DP, 'hidden', function () { return !!HL.hidden; });
  def(DP, 'visibilityState', function () { return HL.hidden ? 'hidden' : 'visible'; });
  def(DP, 'defaultView', function () { return G; });
  def(DP, 'location', function () { return G.location; }, function (v) { G.location.href = v; });
  def(DP, 'scrollingElement', function () { return this.documentElement; });
  def(DP, 'styleSheets', function () { return []; });
  def(DP, 'fonts', function () { return { ready: Promise.resolve(), check: function () { return true; }, load: function () { return Promise.resolve([]); }, addEventListener: function () {} }; });
  def(DP, 'URL', function () { return G.location.href; });
  def(DP, 'baseURI', function () { return G.location.href; });
  def(DP, 'compatMode', function () { return 'CSS1Compat'; });
  def(DP, 'characterSet', function () { return 'UTF-8'; });
  doc = new Document();
  G.document = doc;
  G.Node = Node; G.Element = Element; G.HTMLElement = HTMLElement; G.Text = Text; G.Comment = Comment; G.DocumentFragment = Fragment; G.Document = Document; G.HTMLDocument = Document;
  G.NodeList = Array; G.HTMLCollection = Array; G.DOMTokenList = Object; G.CSSStyleDeclaration = Style;
  HL.Element = Element; HL.Text = Text; HL.def = def; HL.stub = stub; HL.pageError = pageError; HL.guard = guard; HL.rectOf = rectOf; HL.shown = shown;
  HL.EventTarget = EventTarget; HL.Event = Event; HL.queryAll = queryAll;
})(globalThis);
