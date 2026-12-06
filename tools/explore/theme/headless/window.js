/* Drone View headless harness, part 3 of 4: the window (A2, ACCELERATE-10).

   Evaluated inside the page context after standin.js and canvas2d.js: window and its events, location and history,
   storage, navigator, matchMedia, getComputedStyle, fetch (answered by the host from local files; anything not routed
   fails as an aborted request does in the browser suites), observers and the small remainder modules feature-test.
   Stubs count their use in __headless.stubs. Apache-2.0. */
(function (G) {
  'use strict';
  var HL = G.__headless, O = HL.opts, def = HL.def, stub = HL.stub, clock = HL.clock, host = HL.host, doc = G.document, winET = HL.winET;
  var Event = G.Event, EventTarget = HL.EventTarget;

  // ------------------------------------------------------------------ window identity and events
  G.window = G; G.self = G; G.top = G; G.parent = G; G.frames = G; G.frameElement = null; G.opener = null; G.closed = false; G.name = '';
  G.addEventListener = function (t, f, o) { winET.addEventListener(t, f, o); };
  G.removeEventListener = function (t, f, o) { winET.removeEventListener(t, f, o); };
  G.dispatchEvent = function (ev) { return winET.dispatchEvent(ev); };
  G.innerWidth = O.width; G.innerHeight = O.height; G.outerWidth = O.width; G.outerHeight = O.height; G.devicePixelRatio = O.dpr;
  G.scrollX = G.scrollY = G.pageXOffset = G.pageYOffset = 0; G.screenX = G.screenY = G.screenLeft = G.screenTop = 0;
  G.isSecureContext = true; G.origin = O.origin; G.crossOriginIsolated = false;
  G.screen = { width: O.width, height: O.height, availWidth: O.width, availHeight: O.height, colorDepth: 24, pixelDepth: 24,
               orientation: Object.assign(new EventTarget(), { type: O.width > O.height ? 'landscape-primary' : 'portrait-primary', angle: 0, lock: function () { return Promise.reject(new Error('headless: no orientation lock')); }, unlock: function () {} }) };
  G.visualViewport = Object.assign(new EventTarget(), { width: O.width, height: O.height, scale: 1, offsetLeft: 0, offsetTop: 0, pageLeft: 0, pageTop: 0 });
  G.scrollTo = G.scroll = G.scrollBy = G.focus = G.blur = G.print = G.stop = function () {};
  G.alert = function (m) { HL.dialogs.push({ kind: 'alert', text: String(m), t: clock.t }); };
  G.confirm = function (m) { HL.dialogs.push({ kind: 'confirm', text: String(m), t: clock.t }); return !!O.confirm; };
  G.prompt = function (m) { HL.dialogs.push({ kind: 'prompt', text: String(m), t: clock.t }); return null; };
  G.open = function (u, target) { HL.navigations.push({ how: 'window.open', url: String(u == null ? '' : u), target: target || '', t: clock.t }); return null; };
  G.close = function () {};
  G.postMessage = function (data) { G.setTimeout(function () { var e = new G.MessageEvent('message', { data: data, origin: O.origin, source: G }); winET.dispatchEvent(e); }, 0); };
  G.getSelection = function () { return { rangeCount: 0, isCollapsed: true, toString: function () { return ''; }, removeAllRanges: function () {}, addRange: function () {}, anchorNode: null, focusNode: null }; };
  G.structuredClone = function (v) { return v === undefined ? undefined : JSON.parse(JSON.stringify(v)); };
  G.atob = function (s) { return host.atob(String(s)); }; G.btoa = function (s) { return host.btoa(String(s)); };
  G.reportError = function (e) { HL.pageError('reportError', e); };
  function DOMException(message, name) { var e = new Error(message); Object.setPrototypeOf(e, DOMException.prototype); e.name = name || 'Error'; return e; }
  DOMException.prototype = Object.create(Error.prototype); DOMException.prototype.constructor = DOMException;
  G.DOMException = DOMException;
  G.CSS = { supports: function () { return false; }, escape: function (s) { return String(s).replace(/[^\w-]/g, function (c) { return '\\' + c; }); } };

  HL.imagePolicy = function (u) { return host.image(u); };

  // ------------------------------------------------------------------ location and history (no navigation: it is recorded)
  var HostURL = G.URL, cur = new HostURL(O.url);
  var loc = {};
  function sameDoc(a, b) { return a.origin === b.origin && a.pathname === b.pathname && a.search === b.search; }
  function hashEvents(oldURL) {
    var newURL = cur.href;
    G.setTimeout(function () { winET.dispatchEvent(new G.HashChangeEvent('hashchange', { oldURL: oldURL, newURL: newURL })); }, 0);
  }
  function navigate(v, how) {
    var next; try { next = new HostURL(String(v), cur.href); } catch (e) { throw new DOMException("headless: bad URL '" + v + "'", 'SyntaxError'); }
    if (sameDoc(next, cur)) {
      if (next.hash === cur.hash && how !== 'hash') { HL.navigations.push({ how: how + ' (same address: a reload)', url: next.href, t: clock.t }); return; }
      var old = cur.href; cur = next;
      if (how !== 'replace') { hist._stack.length = hist._i + 1; hist._stack.push({ state: null, url: cur.href }); hist._i++; } else hist._stack[hist._i].url = cur.href;
      if (old !== cur.href) hashEvents(old);
      return;
    }
    HL.navigations.push({ how: how, url: next.href, t: clock.t });   // a real page would unload here; this one carries on
  }
  ['href', 'protocol', 'host', 'hostname', 'port', 'pathname', 'search', 'hash', 'origin'].forEach(function (k) {
    Object.defineProperty(loc, k, { enumerable: true, get: function () { return cur[k]; }, set: function (v) {
      if (k === 'href') return navigate(v, 'location');
      if (k === 'hash') { v = String(v); return navigate(v.charAt(0) === '#' ? v : '#' + v, 'hash'); }
      if (k === 'origin') return;
      var n = new HostURL(cur.href); n[k] = v; navigate(n.href, 'location.' + k);
    } });
  });
  loc.assign = function (u) { navigate(u, 'assign'); }; loc.replace = function (u) { navigate(u, 'replace'); };
  loc.reload = function () { HL.navigations.push({ how: 'reload', url: cur.href, t: clock.t }); };
  loc.toString = function () { return cur.href; };
  loc.ancestorOrigins = [];
  Object.defineProperty(G, 'location', { enumerable: true, configurable: false, get: function () { return loc; }, set: function (v) { navigate(v, 'location'); } });
  var hist = { _stack: [{ state: null, url: cur.href }], _i: 0, scrollRestoration: 'auto' };
  Object.defineProperty(hist, 'state', { get: function () { return hist._stack[hist._i].state; } });
  Object.defineProperty(hist, 'length', { get: function () { return hist._stack.length; } });
  function setURL(u) { var n = new HostURL(String(u), cur.href); if (n.origin !== cur.origin) throw new DOMException('headless: history state on another origin', 'SecurityError'); cur = n; }
  hist.replaceState = function (state, title, url) { if (url != null) setURL(url); hist._stack[hist._i] = { state: state === undefined ? null : state, url: cur.href }; };
  hist.pushState = function (state, title, url) { if (url != null) setURL(url); hist._stack.length = hist._i + 1; hist._stack.push({ state: state === undefined ? null : state, url: cur.href }); hist._i++; };
  hist.go = function (d) {
    d = d | 0; var j = hist._i + d;
    if (!d) return loc.reload();
    if (j < 0 || j >= hist._stack.length) { HL.navigations.push({ how: 'history.go(' + d + ') leaves the page', url: cur.href, t: clock.t }); return; }
    G.setTimeout(function () {
      var old = cur.href; hist._i = j; cur = new HostURL(hist._stack[j].url);
      winET.dispatchEvent(new G.PopStateEvent('popstate', { state: hist._stack[j].state }));
      if (old !== cur.href && old.split('#')[0] === cur.href.split('#')[0]) winET.dispatchEvent(new G.HashChangeEvent('hashchange', { oldURL: old, newURL: cur.href }));
    }, 0);
  };
  hist.back = function () { hist.go(-1); }; hist.forward = function () { hist.go(1); };
  G.history = hist;

  // ------------------------------------------------------------------ storage
  function Storage(seed) { Object.defineProperty(this, '_m', { value: new Map(Object.keys(seed || {}).map(function (k) { return [k, String(seed[k])]; })), enumerable: false }); }
  Storage.prototype.getItem = function (k) { var v = this._m.get(String(k)); return v === undefined ? null : v; };
  Storage.prototype.setItem = function (k, v) { this._m.set(String(k), String(v)); };
  Storage.prototype.removeItem = function (k) { this._m.delete(String(k)); };
  Storage.prototype.clear = function () { this._m.clear(); };
  Storage.prototype.key = function (i) { return Array.from(this._m.keys())[i] || null; };
  def(Storage.prototype, 'length', function () { return this._m.size; });
  G.Storage = Storage; G.localStorage = new Storage(O.storage); G.sessionStorage = new Storage(O.session);
  HL.storageDump = function () { var o = {}; G.localStorage._m.forEach(function (v, k) { o[k] = v; }); return o; };

  // ------------------------------------------------------------------ navigator
  HL.geo = [];
  var geoErr = function (cb) { G.setTimeout(function () { if (cb) cb({ code: 1, message: 'headless: location is not granted', PERMISSION_DENIED: 1, POSITION_UNAVAILABLE: 2, TIMEOUT: 3 }); }, 0); };
  G.navigator = {
    userAgent: O.mobile ? 'Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36 DroneViewHeadless/1'
                        : 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 DroneViewHeadless/1',
    platform: O.mobile ? 'Linux armv81' : 'Linux x86_64', vendor: 'Google Inc.', language: 'en-US', languages: ['en-US', 'en'], onLine: O.online !== false, cookieEnabled: true,
    webdriver: O.webdriver !== false, maxTouchPoints: O.touch ? 5 : 0, hardwareConcurrency: 2, deviceMemory: 4, standalone: false, doNotTrack: null,
    geolocation: { getCurrentPosition: function (ok, err) { HL.geo.push({ call: 'getCurrentPosition', t: clock.t }); geoErr(err); },
                   watchPosition: function (ok, err) { HL.geo.push({ call: 'watchPosition', t: clock.t }); geoErr(err); return HL.geo.length; }, clearWatch: function () {} },
    permissions: { query: function () { return Promise.resolve(Object.assign(new EventTarget(), { state: 'prompt' })); } },
    clipboard: { writeText: function (t) { HL.clipboard = String(t); return Promise.resolve(); }, readText: function () { return Promise.resolve(HL.clipboard || ''); } },
    storage: { estimate: function () { return Promise.resolve({ usage: 0, quota: 1073741824 }); }, persist: function () { return Promise.resolve(false); }, persisted: function () { return Promise.resolve(false); } },
    vibrate: function () { return false; }, sendBeacon: function () { stub('navigator.sendBeacon'); return false; },
    getBattery: function () { return Promise.reject(new Error('headless: no battery')); }
    // no serviceWorker, connection, share, mediaDevices, wakeLock: a module that needs one says so, as on a browser without it
  };

  // ------------------------------------------------------------------ media queries
  function mediaFeature(f) {
    var m = /^\(\s*([a-z-]+)\s*(?::\s*([^)]+?))?\s*\)$/.exec(f); if (!m) { stub('media query ' + f); return false; }
    var k = m[1], v = m[2], px = function (s) { var x = /^(-?[\d.]+)(px|em|rem)?$/.exec(String(s).trim()); return x ? +x[1] * (x[2] === 'em' || x[2] === 'rem' ? 16 : 1) : NaN; };
    var w = G.innerWidth, h = G.innerHeight;
    switch (k) {
      case 'prefers-reduced-motion': return v === undefined ? !!O.reducedMotion : (v === 'reduce') === !!O.reducedMotion;
      case 'prefers-color-scheme': return v === (O.colorScheme || 'light');
      case 'prefers-contrast': return v === 'no-preference'; case 'forced-colors': return v === 'none'; case 'prefers-reduced-transparency': return v === 'no-preference';
      case 'width': return w === px(v); case 'min-width': return w >= px(v); case 'max-width': return w <= px(v);
      case 'height': return h === px(v); case 'min-height': return h >= px(v); case 'max-height': return h <= px(v);
      case 'orientation': return v === (w > h ? 'landscape' : 'portrait');
      case 'pointer': case 'any-pointer': return v === undefined ? true : v === (O.touch ? 'coarse' : 'fine');
      case 'hover': case 'any-hover': return v === undefined ? !O.touch : v === (O.touch ? 'none' : 'hover');
      case 'display-mode': return v === (O.standalone ? 'standalone' : 'browser');
      case 'min-resolution': case 'resolution': case 'max-resolution': case '-webkit-min-device-pixel-ratio': case '-webkit-device-pixel-ratio': case '-webkit-max-device-pixel-ratio':
        var d = /dpi$/.test(v) ? parseFloat(v) / 96 : parseFloat(v); return k.indexOf('min') >= 0 ? G.devicePixelRatio >= d : k.indexOf('max') >= 0 ? G.devicePixelRatio <= d : G.devicePixelRatio === d;
      default: stub('media feature ' + k); return false;
    }
  }
  function mediaMatch(q) {
    return String(q).toLowerCase().split(',').some(function (part) {
      part = part.trim(); var neg = false; if (/^not\s/.test(part)) { neg = true; part = part.replace(/^not\s+/, ''); }
      part = part.replace(/^only\s+/, '');
      var ok = part.split(/\s+and\s+/).every(function (t) { t = t.trim(); if (t === 'all' || t === 'screen' || t === '') return true; if (t === 'print' || t === 'speech') return false; return mediaFeature(t); });
      return neg ? !ok : ok;
    });
  }
  G.matchMedia = function (q) {
    var mql = new EventTarget(); mql.media = String(q); mql.matches = mediaMatch(q); mql.onchange = null;
    mql.addListener = function (f) { this.addEventListener('change', f); }; mql.removeListener = function (f) { this.removeEventListener('change', f); };
    return mql;
  };
  HL.mediaMatch = mediaMatch;

  // ------------------------------------------------------------------ computed style: inline styles, :root variables, hidden. No cascade.
  HL.rootVars = O.rootVars || {};
  var DISPLAY = { span: 'inline', a: 'inline', b: 'inline', i: 'inline', small: 'inline', code: 'inline', em: 'inline', strong: 'inline', label: 'inline', button: 'inline-block', input: 'inline-block',
                  select: 'inline-block', textarea: 'inline-block', img: 'inline', canvas: 'inline', script: 'none', style: 'none', head: 'none', link: 'none', meta: 'none', title: 'none', li: 'list-item' };
  function computed(el, k) {
    var s = el._style, kk = k.replace(/-([a-z])/g, function (m, c) { return c.toUpperCase(); }), r;
    if (k.indexOf('--') === 0) {
      for (var n = el; n && n.nodeType === 1; n = n.parentNode) if (n._style && n._style._custom[k] != null) return n._style._custom[k];
      return HL.rootVars && HL.rootVars[k] != null ? HL.rootVars[k] : '';
    }
    if (k === 'display') return !HL.shown(el) && (el.hasAttribute('hidden') || (s && s.display === 'none')) ? 'none' : (s && s.display) || DISPLAY[el.localName] || 'block';
    if (s && s[kk] != null && s[kk] !== '') return String(s[kk]);
    switch (k) {
      case 'visibility': return 'visible'; case 'opacity': return '1'; case 'position': return 'static'; case 'pointer-events': return 'auto';
      case 'width': r = HL.rectOf(el); return r[2] + 'px'; case 'height': r = HL.rectOf(el); return r[3] + 'px';
      case 'top': case 'left': case 'right': case 'bottom': return 'auto';
      case 'font-size': return '12px'; case 'font-family': return (HL.rootVars && HL.rootVars['--ga-mono']) || 'monospace'; case 'font-weight': return '400'; case 'line-height': return 'normal';
      case 'color': return 'rgb(255, 255, 255)'; case 'background-color': return 'rgba(0, 0, 0, 0)'; case 'z-index': return 'auto'; case 'transform': return 'none';
      case 'overflow': case 'overflow-x': case 'overflow-y': return 'visible'; case 'animation-name': return 'none'; case 'transition-duration': return '0s';
      default: stub('computed style ' + k); return '';
    }
  }
  G.getComputedStyle = function (el) {
    if (!el || el.nodeType !== 1) throw new TypeError('headless: getComputedStyle needs an element');
    return new Proxy({}, { get: function (t, p) {
      if (p === 'getPropertyValue') return function (k) { return computed(el, String(k)); };
      if (p === 'getPropertyPriority') return function () { return ''; };
      if (p === 'length') return 0; if (p === 'cssText') return '';
      if (typeof p !== 'string') return undefined;
      return computed(el, p === 'cssFloat' ? 'float' : p.replace(/[A-Z]/g, function (c) { return '-' + c.toLowerCase(); }));
    } });
  };

  // ------------------------------------------------------------------ observers
  var observers = [];
  function MutationObserver(cb) { this._cb = cb; this._t = []; this._q = []; this._due = false; }
  MutationObserver.prototype.observe = function (target, o) { o = o || {}; this._t.push({ n: target, sub: !!o.subtree, kids: !!o.childList, attrs: !!o.attributes || !!o.attributeFilter, text: !!o.characterData }); if (observers.indexOf(this) < 0) observers.push(this); };
  MutationObserver.prototype.disconnect = function () { this._t = []; this._q = []; var i = observers.indexOf(this); if (i >= 0) observers.splice(i, 1); };
  MutationObserver.prototype.takeRecords = function () { var q = this._q; this._q = []; return q; };
  HL.mutated = function (node, type, name) {
    if (!observers.length) return;
    for (var i = 0; i < observers.length; i++) {
      var ob = observers[i];
      for (var j = 0; j < ob._t.length; j++) {
        var t = ob._t[j];
        if (!(type === 'childList' ? t.kids : type === 'attributes' ? t.attrs : t.text)) continue;
        if (!(t.n === node || (t.sub && t.n.contains(node)))) continue;
        ob._q.push({ type: type, target: node, attributeName: name || null, addedNodes: [], removedNodes: [], oldValue: null });
        if (!ob._due) { ob._due = true; (function (o2) { Promise.resolve().then(function () { o2._due = false; var q = o2.takeRecords(); if (q.length) HL.guard('MutationObserver', o2._cb, o2, [q, o2]); }); })(ob); }
        break;
      }
    }
  };
  G.MutationObserver = MutationObserver;
  function quietObserver(name) {
    var C = function (cb) { this._cb = cb; this._els = []; };
    C.prototype.observe = function (el) { stub(name + '.observe (never fires here: no layout)'); this._els.push(el); };
    C.prototype.unobserve = function (el) { var i = this._els.indexOf(el); if (i >= 0) this._els.splice(i, 1); };
    C.prototype.disconnect = function () { this._els = []; };
    C.prototype.takeRecords = function () { return []; };
    G[name] = C;
  }
  quietObserver('ResizeObserver'); quietObserver('IntersectionObserver'); quietObserver('PerformanceObserver');

  // ------------------------------------------------------------------ fetch: the host answers from local files; the rest fails
  function AbortSignal() { EventTarget.call(this); this.aborted = false; this.reason = undefined; this.onabort = null; }
  AbortSignal.prototype = Object.create(EventTarget.prototype); AbortSignal.prototype.constructor = AbortSignal;
  AbortSignal.prototype.throwIfAborted = function () { if (this.aborted) throw this.reason; };
  AbortSignal.timeout = function (ms) { var c = new AbortController(); G.setTimeout(function () { c.abort(new DOMException('The operation timed out.', 'TimeoutError')); }, ms); return c.signal; };
  AbortSignal.abort = function (r) { var c = new AbortController(); c.abort(r); return c.signal; };
  function AbortController() { this.signal = new AbortSignal(); }
  AbortController.prototype.abort = function (reason) {
    var s = this.signal; if (s.aborted) return;
    s.aborted = true; s.reason = reason === undefined ? new DOMException('The operation was aborted.', 'AbortError') : reason; s.dispatchEvent(new Event('abort'));
  };
  G.AbortController = AbortController; G.AbortSignal = AbortSignal;
  function Headers(init) { this._m = new Map(); var self = this; if (init) (init instanceof Headers ? Array.from(init._m) : Array.isArray(init) ? init : Object.keys(init).map(function (k) { return [k, init[k]]; })).forEach(function (p) { self._m.set(String(p[0]).toLowerCase(), String(p[1])); }); }
  Headers.prototype.get = function (k) { var v = this._m.get(String(k).toLowerCase()); return v === undefined ? null : v; };
  Headers.prototype.has = function (k) { return this._m.has(String(k).toLowerCase()); };
  Headers.prototype.set = function (k, v) { this._m.set(String(k).toLowerCase(), String(v)); };
  Headers.prototype.append = Headers.prototype.set;
  Headers.prototype.delete = function (k) { this._m.delete(String(k).toLowerCase()); };
  Headers.prototype.forEach = function (fn) { this._m.forEach(function (v, k) { fn(v, k); }); };
  Headers.prototype.entries = function () { return this._m.entries(); };
  G.Headers = Headers;
  function bytesOf(latin1) { var u = new Uint8Array(latin1.length); for (var i = 0; i < latin1.length; i++) u[i] = latin1.charCodeAt(i) & 255; return u; }
  function Response(body, init) {
    init = init || {};
    this.status = init.status == null ? 200 : init.status; this.statusText = init.statusText || ''; this.ok = this.status >= 200 && this.status < 300;
    this.headers = new Headers(init.headers); this.url = init.url || ''; this.redirected = false; this.type = 'basic'; this.bodyUsed = false; this.body = null;
    this._body = body;   // string, Uint8Array, or a function returning { text } / { binary } from the host
  }
  Response.prototype._read = function (binary) {
    if (this.bodyUsed) return Promise.reject(new TypeError('headless: body already read')); this.bodyUsed = true;
    var b = this._body;
    try {
      if (typeof b === 'function') b = b(binary);
      if (binary) return Promise.resolve(b == null ? new Uint8Array(0) : typeof b === 'string' ? bytesOf(host.utf8(b)) : b);
      return Promise.resolve(b == null ? '' : typeof b === 'string' ? b : host.fromBytes(Array.prototype.map.call(b, function (x) { return String.fromCharCode(x); }).join('')));
    } catch (e) { return Promise.reject(e); }
  };
  Response.prototype.text = function () { return this._read(false); };
  Response.prototype.json = function () { return this._read(false).then(function (t) { return JSON.parse(t); }); };
  Response.prototype.arrayBuffer = function () { return this._read(true).then(function (u) { return u.buffer; }); };
  Response.prototype.blob = function () { var ty = this.headers.get('content-type') || ''; return this._read(true).then(function (u) { return new Blob([u], { type: ty }); }); };
  Response.prototype.clone = function () { return new Response(this._body, { status: this.status, statusText: this.statusText, headers: this.headers, url: this.url }); };
  G.Response = Response;
  function Blob(parts, o) { this._parts = parts || []; this.type = (o && o.type) || ''; var n = 0; this._parts.forEach(function (p) { n += typeof p === 'string' ? p.length : p.byteLength != null ? p.byteLength : p.size || 0; }); this.size = n; }
  Blob.prototype.text = function () { return Promise.resolve(this._parts.map(function (p) { return typeof p === 'string' ? p : ''; }).join('')); };
  Blob.prototype.arrayBuffer = function () { stub('Blob.arrayBuffer'); var p = this._parts[0]; return Promise.resolve(p && p.buffer ? p.buffer : new ArrayBuffer(0)); };
  Blob.prototype.slice = function () { stub('Blob.slice'); return new Blob([], { type: this.type }); };
  Blob.prototype.stream = function () { throw new Error('headless: Blob.stream is not provided'); };
  G.Blob = Blob; G.File = function (parts, name, o) { Blob.call(this, parts, o); this.name = String(name); this.lastModified = clock.epoch; }; G.File.prototype = Object.create(Blob.prototype);
  var objURLs = 0;
  function PageURL(u, b) { return b === undefined ? new HostURL(u) : new HostURL(u, b); }
  PageURL.prototype = HostURL.prototype;
  PageURL.createObjectURL = function () { stub('URL.createObjectURL'); return 'blob:' + O.origin + '/headless-' + (++objURLs); };
  PageURL.revokeObjectURL = function () {};
  PageURL.canParse = function (u, b) { try { PageURL(u, b); return true; } catch (e) { return false; } };
  G.URL = PageURL;
  G.fetch = function (input, init) {
    var raw = typeof input === 'string' ? input : input && input.url ? input.url : String(input), abs;
    try { abs = new HostURL(raw, cur.href).href; } catch (e) { return Promise.reject(new TypeError("Failed to parse URL from " + raw)); }
    var sig = init && init.signal, meta = JSON.parse(host.fetch(abs, String((init && init.method) || 'GET')));
    var entry = { url: abs, kind: 'fetch', t: clock.t, outcome: meta.how, status: meta.status || 0 };
    HL.requests.push(entry);
    return new Promise(function (res, rej) {
      var done = false, abortErr = function () { return sig.reason !== undefined ? sig.reason : new DOMException('The operation was aborted.', 'AbortError'); };
      if (sig && sig.aborted) { entry.outcome = 'aborted'; return rej(abortErr()); }
      if (sig) sig.addEventListener('abort', function () { if (!done) { done = true; entry.outcome = 'aborted'; rej(abortErr()); } });
      if (meta.how === 'never') return;
      G.setTimeout(function () {
        if (done) return; done = true;
        if (meta.how !== 'ok') return rej(new TypeError('Failed to fetch'));
        res(new Response(function (binary) { return binary ? bytesOf(host.body(meta.key, true)) : host.body(meta.key, false); },
                         { status: meta.status, statusText: meta.status === 200 ? 'OK' : '', headers: { 'content-type': meta.type || '' }, url: abs }));
      }, meta.latency != null ? meta.latency : (O.latency || 0));
    });
  };
  G.XMLHttpRequest = function () { throw new Error('headless: XMLHttpRequest is not provided (use fetch)'); };
  function TextDecoderP(enc) { this.encoding = String(enc || 'utf-8').toLowerCase(); }
  TextDecoderP.prototype.decode = function (u) { if (u == null) return ''; var a = u.buffer ? new Uint8Array(u.buffer, u.byteOffset || 0, u.byteLength) : new Uint8Array(u), s = ''; for (var i = 0; i < a.length; i += 8192) s += String.fromCharCode.apply(null, a.subarray(i, i + 8192)); return host.fromBytes(s); };
  function TextEncoderP() { this.encoding = 'utf-8'; }
  TextEncoderP.prototype.encode = function (s) { return bytesOf(host.utf8(String(s == null ? '' : s))); };
  G.TextDecoder = TextDecoderP; G.TextEncoder = TextEncoderP;
  G.crypto = { getRandomValues: function (a) { for (var i = 0; i < a.length; i++) a[i] = Math.floor(Math.random() * 4294967296); return a; },
               randomUUID: function () { var h = function (n) { var s = ''; for (var i = 0; i < n; i++) s += Math.floor(Math.random() * 16).toString(16); return s; }; return h(8) + '-' + h(4) + '-4' + h(3) + '-a' + h(3) + '-' + h(12); } };
  // not provided on purpose (a module that needs one takes its own "not available" path): Worker, DecompressionStream,
  // caches, indexedDB, navigator.serviceWorker, WebSocket, EventSource, BroadcastChannel, Notification, speechSynthesis.

  // ------------------------------------------------------------------ page lifecycle helpers for the host
  HL.buildDocument = function (html) {   // html: the page source up to (not including) its first script
    var m = /<html\b([^>]*)>/i.exec(html), root = doc.createElement('html');
    doc.appendChild(root);
    var headM = /<head\b[^>]*>([\s\S]*?)<\/head>/i.exec(html), bodyM = /<body\b([^>]*)>([\s\S]*)$/i.exec(html);
    var tmp = doc.createElement('div');
    if (m) { HL.parseInto(tmp, '<i' + m[1] + '></i>'); tmp.firstChild._attrs.forEach(function (v, k) { root.setAttribute(k, v); }); }
    var head = doc.createElement('head'), body = doc.createElement('body'); root.appendChild(head); root.appendChild(body);
    if (headM) HL.parseInto(head, headM[1]);
    var t = head.querySelector('title'); if (t) doc.title = t.textContent;
    if (bodyM) { tmp.textContent = ''; HL.parseInto(tmp, '<i' + bodyM[1] + '></i>'); tmp.firstChild._attrs.forEach(function (v, k) { body.setAttribute(k, v); }); HL.parseInto(body, bodyM[2].replace(/<\/body>[\s\S]*$/i, '')); }
  };
  HL.addScript = function (src, between) {   // the parser reaches the next script tag: text before it, then the element
    if (between) HL.parseInto(doc.body, between);
    var s = doc.createElement('script'); s.setAttribute('src', src); doc.body.appendChild(s); doc.currentScript = s; return true;
  };
  // A script element a page script adds once the page has loaded (B14: pilot-need.js) runs as a browser runs it: after
  // the page's latency, with document.currentScript set to it, then 'load', or 'error' when the site does not serve it.
  HL.adopted = function (n) {
    if (!HL.live || n.localName !== 'script' || n._late) return;
    var src = n.getAttribute('src'); if (!src) return; n._late = 1;
    G.setTimeout(function () {
      var prev = doc.currentScript, ok = false; doc.currentScript = n;
      try { ok = host.script(String(new URL(src, O.url))); } finally { doc.currentScript = prev; }
      n.dispatchEvent(new Event(ok ? 'load' : 'error'));
    }, +O.latency || 0);
  };
  HL.loaded = function () {
    HL.live = true;
    doc.currentScript = null; doc.readyState = 'interactive'; doc.dispatchEvent(new Event('readystatechange')); doc.dispatchEvent(new Event('DOMContentLoaded', { bubbles: true }));
    doc.readyState = 'complete'; doc.dispatchEvent(new Event('readystatechange')); winET.dispatchEvent(new Event('load')); winET.dispatchEvent(new Event('pageshow'));
  };
  HL.resize = function (w, h, dpr) {
    G.innerWidth = G.outerWidth = w; G.innerHeight = G.outerHeight = h; if (dpr) G.devicePixelRatio = dpr;
    G.screen.width = G.screen.availWidth = w; G.screen.height = G.screen.availHeight = h; G.visualViewport.width = w; G.visualViewport.height = h;
    winET.dispatchEvent(new Event('resize')); G.visualViewport.dispatchEvent(new Event('resize'));
  };
  HL.setHidden = function (on) { HL.hidden = !!on; doc.dispatchEvent(new Event('visibilitychange', { bubbles: true })); };
  // input, as a person's: trusted events on the element the test names (there is no hit-testing without layout)
  function trusted(ev) { Object.defineProperty(ev, 'isTrusted', { value: true, enumerable: true }); return ev; }
  HL.pointer = function (sel, type, x, y, o) {
    o = o || {}; var el = typeof sel === 'string' ? doc.querySelector(sel) : sel; if (!el) throw new Error("headless: no element matches '" + sel + "'");
    var init = { bubbles: true, cancelable: true, composed: true, view: G, clientX: x, clientY: y, pageX: x, pageY: y, screenX: x, screenY: y, pointerId: o.id == null ? 1 : o.id,
                 pointerType: o.pointerType || (O.touch ? 'touch' : 'mouse'), isPrimary: o.primary !== false, button: o.button || 0, buttons: /up|cancel|leave|out/.test(type) ? 0 : 1,
                 pressure: /up|cancel/.test(type) ? 0 : 0.5, shiftKey: !!o.shift, ctrlKey: !!o.ctrl, altKey: !!o.alt, metaKey: !!o.meta };
    return el.dispatchEvent(trusted(new G.PointerEvent(type, init)));
  };
  HL.click = function (sel) {
    var el = typeof sel === 'string' ? doc.querySelector(sel) : sel; if (!el) throw new Error("headless: no element matches '" + sel + "'");
    var r = HL.rectOf(el), x = r[0] + r[2] / 2, y = r[1] + r[3] / 2;
    HL.pointer(el, 'pointerdown', x, y); el.dispatchEvent(trusted(new G.MouseEvent('mousedown', { bubbles: true, cancelable: true, view: G, clientX: x, clientY: y, buttons: 1 })));
    if (el.focus) el.focus();
    HL.pointer(el, 'pointerup', x, y); el.dispatchEvent(trusted(new G.MouseEvent('mouseup', { bubbles: true, cancelable: true, view: G, clientX: x, clientY: y })));
    return HL.activate(el, trusted(new G.MouseEvent('click', { bubbles: true, cancelable: true, composed: true, view: G, detail: 1, clientX: x, clientY: y })));
  };
  HL.key = function (type, key, o) {
    o = o || {}; var t = doc.activeElement || doc.body;
    return t.dispatchEvent(trusted(new G.KeyboardEvent(type, { bubbles: true, cancelable: true, composed: true, view: G, key: key, code: o.code || '', shiftKey: !!o.shift, ctrlKey: !!o.ctrl, altKey: !!o.alt, metaKey: !!o.meta, repeat: !!o.repeat })));
  };
  HL.wheel = function (sel, x, y, dy, o) {
    o = o || {}; var el = doc.querySelector(sel); if (!el) throw new Error("headless: no element matches '" + sel + "'");
    return el.dispatchEvent(trusted(new G.WheelEvent('wheel', { bubbles: true, cancelable: true, view: G, clientX: x, clientY: y, deltaY: dy, ctrlKey: !!o.ctrl, metaKey: !!o.meta, shiftKey: !!o.shift })));
  };
  HL.type = function (sel, text) {
    var el = doc.querySelector(sel); if (!el) throw new Error("headless: no element matches '" + sel + "'");
    if (el.focus) el.focus(); el.value = String(text);
    el.dispatchEvent(trusted(new G.InputEvent('input', { bubbles: true, data: String(text), inputType: 'insertText' })));
    el.dispatchEvent(trusted(new Event('change', { bubbles: true })));
  };
})(globalThis);
