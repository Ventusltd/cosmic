// Helper of test_highway_rules.py (lane A8): the owner's rules measured on the page's own code, without a browser.
//
//   node tools/explore/theme/_rules_page.mjs <theme folder> <scenario>[,<scenario>...]
//   prints one line of JSON: { "<scenario>": { ...numbers... } | { "error": "..." } }
//
// It loads pilot.js and the modules a scenario names, exactly as shipped, into a small stand-in for the page (elements,
// events with capture and bubble, a clock, requestAnimationFrame, timers) and drives the owner's recordings through them:
// a thumb on the disc, the height rail, FAST, a card's Fly here button. The numbers come back to the Python rules, which
// judge them. Nothing here judges, and nothing here needs Playwright or a network.
//
// What it is not: a browser. No layout, no pixels, no real touch, no data files (the page runs with ?offline=1), no
// frame timing. A rule about what is drawn, how it looks, or how long a real phone takes still needs a browser.
//
// The stand-in page is lane N1's (test_pilot_law_page.mjs on pkg/N1, 6df4dad), copied and extended here because that
// file is not in every tree the rules run on. When lane A2's headless harness (tools/explore/theme/headless/) lands,
// load the page through it and delete makePage below.
// The name starts with an underscore so no test runner collects it.
import vm from 'node:vm';
import { readFileSync, existsSync } from 'node:fs';
import path from 'node:path';

const theme = process.argv[2];
const wanted = String(process.argv[3] || '').split(',').filter(Boolean);
const LONDON = [51.5074, -0.1278];                 // where the owner's recordings start (Place tour: London)
const CHESTERFIELD = [53.22442, -1.38794];         // the card in the owner's sixth recording (addendum 22)
const BEDFORDSHIRE = [52.1360, -0.4670];           // "about 45 km over Bedfordshire" in the fifth recording (addendum 20)
const sleep = ms => new Promise(r => setTimeout(r, ms));

// ---------------------------------------------------------------- the stand-in page (after lane N1)
function makePage(theme, opts = {}) {
  const html = readFileSync(path.join(theme, 'pilot.html'), 'utf8');
  const all = [];
  let clock = 1000;
  const grad = { addColorStop() {} };
  const ctx2d = new Proxy({ measureText: () => ({ width: 10 }), getImageData: () => ({ data: new Uint8ClampedArray(4) }),
    createLinearGradient: () => grad, createRadialGradient: () => grad, createPattern: () => grad }, {
    get: (t, k) => (k in t ? t[k] : (t[k] = function () {})), set: (t, k, v) => { t[k] = v; return true; } });
  function El(tag, id) {
    const L = {}, A = {}, cls = new Set();
    const style = new Proxy({ setProperty(a, b) { this['--' + a] = b; }, getPropertyValue(a) { return this['--' + a] || ''; } }, {
      get: (t, k) => (k in t ? t[k] : ''), set: (t, k, v) => { t[k] = v; return true; } });
    const el = {
      tagName: String(tag || 'div').toUpperCase(), style, hidden: false, textContent: '', innerHTML: '', children: [], parentNode: null,
      offsetWidth: 44, offsetHeight: 44, clientWidth: 390, clientHeight: 844, scrollWidth: 0, width: 390, height: 844, title: '', type: '', className: '',
      _r: { x: 0, y: 0, w: 120, h: 120 }, _L: L, _A: A,
      classList: { add: (...a) => a.forEach(x => cls.add(x)), remove: (...a) => a.forEach(x => cls.delete(x)), contains: x => cls.has(x),
        toggle: (x, f) => { const on = f === undefined ? !cls.has(x) : !!f; if (on) cls.add(x); else cls.delete(x); return on; } },
      setAttribute(k, v) { A[k] = String(v); if (k === 'id') el.id = String(v); }, getAttribute: k => (k in A ? A[k] : null), removeAttribute(k) { delete A[k]; }, hasAttribute: k => k in A,
      addEventListener(t, fn, o) { (L[t] = L[t] || []).push({ fn, capture: o === true || !!(o && o.capture) }); }, removeEventListener() {},
      appendChild(c) { if (c.parentNode) c.parentNode.removeChild(c); el.children.push(c); c.parentNode = el; return c; },
      insertBefore(c, ref) { if (c.parentNode) c.parentNode.removeChild(c); const i = el.children.indexOf(ref); if (i < 0) el.children.push(c); else el.children.splice(i, 0, c); c.parentNode = el; return c; },
      removeChild(c) { el.children = el.children.filter(x => x !== c); c.parentNode = null; return c; },
      contains: c => { for (let n = c; n; n = n.parentNode) if (n === el) return true; return false; },
      closest(sel) { for (let n = el; n; n = n.parentNode) if (n.id && sel.split(',').some(s => s.trim() === '#' + n.id)) return n; return null; },
      // a part asked for inside an element's own markup (the stand-in parses no innerHTML) is a detached blank element,
      // so a module that styles its own panel still loads; the document itself still answers null
      matches: () => false, querySelector: () => El('div'), querySelectorAll: () => [],
      getBoundingClientRect: () => ({ left: el._r.x, top: el._r.y, right: el._r.x + el._r.w, bottom: el._r.y + el._r.h, width: el._r.w, height: el._r.h, x: el._r.x, y: el._r.y }),
      getClientRects: () => [1], setPointerCapture() {}, releasePointerCapture() {}, focus() {}, blur() {}, getContext: () => ctx2d,
      get firstChild() { return el.children[0] || null; }, get nextSibling() { const p = el.parentNode; if (!p) return null; return p.children[p.children.indexOf(el) + 1] || null; },
      get offsetParent() { return el.parentNode; },
    };
    if (id) el.id = id;
    all.push(el);
    return el;
  }
  // an event goes to the capture listeners from the root down, then to the target's own, then bubbles (as the page does)
  function fire(target, type, e) {
    e = Object.assign({ type, target, defaultPrevented: false, _stop: false, button: 0, pointerId: 1, pointerType: 'touch', clientX: 0, clientY: 0, isTrusted: true,
      preventDefault() { this.defaultPrevented = true; }, stopPropagation() { this._stop = true; } }, e || {});
    const chain = []; for (let n = target; n; n = n.parentNode) chain.push(n);
    chain.push(document, win);
    for (const n of chain.slice().reverse()) { if (e._stop) break; for (const l of (n._L[type] || []).slice()) if (l.capture && n !== target) l.fn(e); }
    for (const n of chain) { if (e._stop) break; for (const l of (n._L[type] || []).slice()) if (!l.capture || n === target) l.fn(e); }
    return e;
  }
  const body = El('body'), docEl = El('html');
  const ids = [...html.matchAll(/\bid="([\w-]+)"/g)].map(m => m[1]);
  ids.forEach(id => body.appendChild(El(id === 'pv' ? 'canvas' : 'div', id)));
  const document = { _L: {}, body, documentElement: docEl, hidden: false, referrer: '',
    getElementById: id => all.find(e => e.id === id && (e.parentNode || e === body)) || null,
    createElement: t => El(t), createTextNode: t => ({ textContent: String(t), parentNode: null }), querySelectorAll: () => [], querySelector: () => null, getAnimations: () => [],
    addEventListener(t, fn, o) { (this._L[t] = this._L[t] || []).push({ fn, capture: o === true || !!(o && o.capture) }); }, removeEventListener() {} };
  let raf = null; const store = new Map();
  const timers = [];
  const win = { _L: {}, document, innerWidth: 390, innerHeight: 844, devicePixelRatio: 2, navigator: { webdriver: false, userAgent: 'node' },
    location: { search: opts.search || '?offline=1', hash: opts.hash || '', href: 'http://127.0.0.1/pilot/index.html' + (opts.search || '?offline=1'), pathname: '/pilot/index.html', origin: 'http://127.0.0.1' },
    history: { length: 1, replaceState() {}, pushState() {}, back() {} },
    performance: { now: () => clock }, console,
    matchMedia: q => ({ matches: !!opts.reduced && /reduced-motion/.test(q), addEventListener() {}, addListener() {} }),
    localStorage: { getItem: k => (store.has(k) ? store.get(k) : null), setItem: (k, v) => store.set(k, String(v)), removeItem: k => store.delete(k) },
    requestAnimationFrame: cb => { raf = cb; return 1; }, cancelAnimationFrame() {},
    setTimeout: (fn, ms) => { timers.push({ at: clock + (ms || 0), fn }); return timers.length; }, clearTimeout: i => { if (timers[i - 1]) timers[i - 1].fn = null; },
    setInterval: () => 0, clearInterval() {},
    getComputedStyle: () => ({ bottom: '12px', display: 'block', visibility: 'visible', color: 'rgb(255,255,255)', font: '12px monospace', fontFamily: 'monospace', fontSize: '12px', getPropertyValue: () => '' }),
    addEventListener(t, fn, o) { (this._L[t] = this._L[t] || []).push({ fn, capture: o === true || !!(o && o.capture) }); }, removeEventListener() {},
    fetch: u => (/places\.json/.test(u) ? Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(JSON.parse(readFileSync(path.join(theme, 'pilot-places.json'), 'utf8'))) }) : Promise.reject(new Error('offline'))),
    Image: function () { return { set src(v) {} }; }, KeyboardEvent: function (t, o) { Object.assign(this, o, { type: t }); },
    Math, Date, JSON, Promise, Object, Array, String, Number, Boolean, Error, TypeError, RegExp, isFinite, isNaN, parseFloat, parseInt, Float32Array, Float64Array, Int32Array, Uint8Array,
    Uint32Array, Uint8ClampedArray, Set, Map, WeakMap, Symbol, encodeURIComponent, decodeURIComponent, URL };
  store.set('p-stick-hint', '1');
  for (const [k, v] of Object.entries(opts.store || {})) store.set(k, v);
  win.window = win; win.self = win; win.globalThis = win;
  vm.createContext(win);
  const load = f => vm.runInContext(readFileSync(path.join(theme, f), 'utf8'), win, { filename: f });
  return {
    win, document, load, fire, el: id => document.getElementById(id), all,
    get now() { return clock; },
    // one frame of the page, dt seconds later; due timers run first
    frame(dt) { clock += (dt || 1 / 60) * 1000; for (const t of timers) if (t.fn && t.at <= clock) { const f = t.fn; t.fn = null; f(); } const cb = raf; raf = null; if (cb) cb(clock); },
    run(seconds, each, fps) { const n = Math.round(seconds * (fps || 60)); for (let i = 0; i < n; i++) { this.frame(1 / (fps || 60)); if (each && each(clock) === false) return false; } return true; },
  };
}

// ---------------------------------------------------------------- one page per scenario
const R = 6378137, RAD = Math.PI / 180;
function metres(a, b) {                              // shared haversine (R = 6378.137 km)
  const p1 = a.lat * RAD, p2 = b.lat * RAD, h = Math.sin((p2 - p1) / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin((b.lon - a.lon) * RAD / 2) ** 2;
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(h)));
}
const r1 = (v, n = 1) => (v == null || !isFinite(v) ? null : +(+v).toFixed(n));

async function open(mods, alt, o = {}) {
  const pg = makePage(theme, o);
  pg.win.navigator.webdriver = true;                 // as a test browser: no visual feel, so heights are exact
  const loaded = [], missing = [], broke = [];
  for (const f of ['pilot.js', ...mods]) {
    if (!existsSync(path.join(theme, f))) { missing.push(f); continue; }
    try { pg.load(f); loaded.push(f); } catch (e) { broke.push(f + ': ' + String((e && e.message) || e).slice(0, 160)); }
  }
  await sleep(30);
  const P = pg.win.PILOT;
  if (!P || !P.flyTo || !P.camLL) throw new Error('the page core did not start in the stand-in page (' + (broke.join('; ') || 'no PILOT') + ')');
  pg.run(0.2);
  P.stop();
  const at = o.at || LONDON;
  const pose = { alt, instant: true, beacon: false }; if (o.down) { pose.dist = 0; pose.pitch = -1.45; }
  P.flyTo(at[0], at[1], pose);
  pg.run(0.3);
  const rec = [];
  P.onFrame(() => { const c = P.camLL(); rec.push({ t: pg.now, v: +P.cam.speed || 0, z: P.cam.z, agl: c.agl, lat: c.lat, lon: c.lon, hdg: c.hdg }); });
  const joy = pg.el('joy');
  const disc = pg.all.find(e => /p-stick-disc/.test(e.getAttribute('class') || '')) || (joy && joy.children[0]) || null;
  const rail = pg.el('joy-rail'), fast = pg.el('p-fast');
  if (rail) rail._r = { x: 300, y: 0, w: 44, h: 120 };
  const H = {
    pg, P, rec, loaded, missing, broke, stick: !!(disc && rail),
    start: (() => { const c = P.camLL(); return { lat: c.lat, lon: c.lon, agl: c.agl, z: P.cam.z, v: +P.cam.speed || 0 }; })(),
    push(fy, fx = 0) { pg.fire(disc, 'pointerdown', { pointerId: 1, clientX: 60, clientY: 60 }); pg.fire(disc, 'pointermove', { pointerId: 1, clientX: 60 + fx * 60, clientY: 60 + fy * 60 }); },
    lift() { pg.fire(disc, 'pointerup', { pointerId: 1 }); },
    railTo(fy) { pg.fire(rail, 'pointerdown', { pointerId: 2, clientX: 322, clientY: 60 }); pg.fire(rail, 'pointermove', { pointerId: 2, clientX: 322, clientY: 60 + fy * 60 }); },
    railUp() { pg.fire(rail, 'pointerup', { pointerId: 2 }); },
    fastTap() { pg.fire(fast, 'pointerdown', { pointerId: 3 }); pg.fire(fast, 'pointerup', { pointerId: 3 }); pg.fire(fast, 'click', {}); },
    fastState() { return { level: P.fast ? P.fast() : null, boost: typeof P.boost === 'function' ? !!P.boost() : null }; },
    // seconds from t0 until the speed is at rest and stays there for the rest of the record
    stopAfter(t0) { const a = rec.filter(r => r.t >= t0); let i = a.length; while (i > 0 && a[i - 1].v <= 0.05) i--; return i >= a.length ? null : i === 0 ? 0 : (a[i].t - t0) / 1000; },
    span(t0, t1 = Infinity) { const a = rec.filter(r => r.t >= t0 && r.t <= t1); if (!a.length) return null;
      const zs = a.map(r => r.z), vs = a.map(r => r.v); return { n: a.length, zMin: Math.min(...zs), zMax: Math.max(...zs), vMax: Math.max(...vs), moved: metres(a[0], a[a.length - 1]), first: a[0], last: a[a.length - 1] }; },
    button(text) { return pg.all.filter(e => e.tagName === 'BUTTON' && e.textContent === text && e.parentNode).pop() || null; },
  };
  return H;
}
const need = (h, what) => { if (!h.stick) throw new Error('the stick did not build in the stand-in page (' + (h.broke.join('; ') || h.missing.join(', ') || what) + ')'); };

// ---------------------------------------------------------------- scenarios (numbers only)
const S = {};

// Owner, 17:56 "Can't stop" (third recording): push to 504 km/h at about 300 m, let go: the strip still reads 504 km/h.
S.release = async () => {
  const out = {};
  for (const [name, alt, secs] of [['low', 321, 6], ['high', 27815, 6]]) {
    const h = await open(['pilot-stick.js'], alt); need(h);
    h.push(-0.98); h.pg.run(secs);
    const top = h.rec.at(-1), t0 = h.pg.now; h.lift(); h.pg.run(5);
    const stop = h.stopAfter(t0), a = h.span(t0), at1 = h.rec.find(r => r.t >= t0 + 1500), whole = h.span(0);
    out[name] = { alt_m: alt, pushed_s: secs, top_kmh: r1(top.v * 3.6, 0), stop_s: r1(stop, 2), speed_kmh_1p5s_after: r1(at1 ? at1.v * 3.6 : null, 0),
      speed_kmh_5s_after: r1(h.rec.at(-1).v * 3.6, 0), travel_after_release_m: r1(a.moved, 0), height_change_m: r1(whole.zMax - whole.zMin, 1) };
  }
  // the same with FAST switched on by a tap, as in the first recording
  const h = await open(['pilot-stick.js'], 233); need(h);
  h.push(-0.98); h.pg.run(1); h.fastTap(); h.pg.run(5);
  const top = h.rec.at(-1), t0 = h.pg.now; h.lift(); h.pg.run(5);
  const stop = h.stopAfter(t0), at1 = h.rec.find(r => r.t >= t0 + 1500);
  out.fast_on = { alt_m: 233, top_kmh: r1(top.v * 3.6, 0), fast: h.fastState(), stop_s: r1(stop, 2), speed_kmh_1p5s_after: r1(at1 ? at1.v * 3.6 : null, 0), speed_kmh_5s_after: r1(h.rec.at(-1).v * 3.6, 0) };
  out.modules = { loaded: h.loaded, missing: h.missing, broke: h.broke };
  return out;
};

// Owner, 17:48 (first recording): with FAST the aircraft climbs by itself, 233 m to 51 km; FAST latches.
S.fast = async () => {
  const out = {};
  let h = await open(['pilot-stick.js'], 233); need(h);
  h.fastTap(); h.pg.run(4);                          // a tap on FAST and nothing else
  let s = h.span(0);
  out.tap_only = { fast: h.fastState(), speed_kmh_after_4s: r1(h.rec.at(-1).v * 3.6, 0), height_gain_m: r1(s.zMax - h.start.z, 1), moved_m: r1(s.moved, 0) };
  h = await open(['pilot-stick.js'], 233); need(h);
  h.push(-0.98); h.pg.run(1); h.fastTap(); h.pg.run(12);   // the stick held forward with FAST, and no touch on the rail
  s = h.span(0);
  out.stick_and_fast = { fast: h.fastState(), speed_kmh_after_12s: r1(h.rec.at(-1).v * 3.6, 0), height_gain_m: r1(s.zMax - h.start.z, 1), height_after_12s_m: r1(h.rec.at(-1).agl, 0) };
  out.modules = { loaded: h.loaded, missing: h.missing, broke: h.broke };
  return out;
};

// Owner, 17:51 (second recording): a touch of the stick at 294 m gives 228 then 470 km/h; he cannot inch.
S.inch = async () => {
  const out = {};
  for (const [name, alt, fy] of [['small_push_100m', 100, -0.3], ['touch_294m', 294, -0.6]]) {
    const h = await open(['pilot-stick.js'], alt); need(h);
    h.push(fy); h.pg.run(2); const v2 = h.rec.at(-1).v; h.pg.run(2); const v4 = h.rec.at(-1).v; h.lift();
    out[name] = { alt_m: alt, deflection: -fy, kmh_at_2s: r1(v2 * 3.6, 1), kmh_at_4s: r1(v4 * 3.6, 1) };
  }
  return out;
};

// RELAY-1812 (1), fifth recording: the rail alone, hover to the whole country and back, speed 0 throughout.
S.rail = async () => {
  const h = await open(['pilot-stick.js'], 233); need(h);
  const WHOLE = 450000, BACK = 300, LIMIT = 60;
  let t0 = h.pg.now; h.railTo(-0.95);
  h.pg.run(LIMIT, () => h.P.camLL().agl < WHOLE);
  const up = (h.pg.now - t0) / 1000, top = h.P.camLL().agl; h.railUp(); h.pg.run(0.5);
  const s1 = h.span(0);
  const t1 = h.pg.now; h.railTo(0.95);
  h.pg.run(LIMIT, () => h.P.camLL().agl > BACK);
  const down = (h.pg.now - t1) / 1000, low = h.P.camLL().agl; h.railUp(); h.pg.run(1.5);
  const s2 = h.span(t1), end = h.rec.at(-1);
  return { from_m: 233, whole_country_m: WHOLE, back_m: BACK, limit_s: LIMIT,
    up: { seconds: r1(up, 1), reached_m: r1(top, 0), max_speed_kmh: r1(s1.vMax * 3.6, 1), moved_m: r1(s1.moved, 1) },
    down: { seconds: r1(down, 1), reached_m: r1(low, 0), max_speed_kmh: r1(s2.vMax * 3.6, 1), moved_m: r1(s2.moved, 1) },
    end: { speed_kmh: r1(end.v * 3.6, 1), height_m: r1(end.agl, 0), height_change_last_second_m: r1(Math.abs(end.z - h.rec.find(r => r.t >= end.t - 1000).z), 2) },
    modules: { loaded: h.loaded, missing: h.missing, broke: h.broke } };
};

// RELAY-1812 (3), fifth recording: in a hover he turns on the spot through a full circle.
S.turn = async () => {
  const h = await open(['pilot-stick.js'], 178); need(h);
  const t0 = h.pg.now; let swept = 0, prev = h.P.camLL().hdg;
  h.push(0, 0.95);
  h.pg.run(20, () => { const c = h.P.camLL().hdg; swept += (c - prev + 540) % 360 - 180; prev = c; return Math.abs(swept) < 365; });
  const secs = (h.pg.now - t0) / 1000; h.lift(); h.pg.run(0.5);
  const s = h.span(t0);
  return { height_m: 178, swept_deg: r1(Math.abs(swept), 0), seconds: r1(secs, 1), max_speed_kmh: r1(s.vMax * 3.6, 1), moved_m: r1(s.moved, 2), height_change_m: r1(s.zMax - s.zMin, 2),
    modules: { loaded: h.loaded, missing: h.missing, broke: h.broke } };
};

// One flight, measured frame by frame, started by `go` (a card's Fly here button, or PILOT.flyTo).
async function flight(h, target, go, limit) {
  const P = h.P, t0 = h.pg.now, from = { ...h.start }; let arrived = null, cancelled = null;
  P.on('arrive', () => { if (arrived == null) arrived = (h.pg.now - t0) / 1000; });
  const how = go();
  if (how && typeof how.then === 'function') how.then(() => {}, e => { cancelled = String((e && e.message) || e); });
  h.pg.run(limit, () => arrived == null);
  await sleep(5);
  const tA = h.pg.now; h.pg.run(2);                    // two seconds after the arrival: is it a hover?
  const a = h.rec.filter(r => r.t > t0 && r.t <= tA), after = h.span(tA), end = h.rec.at(-1);
  // the picture: over each half second, how far the camera moved (along the ground and in height) as a share of its height
  const flow = [];
  for (let w0 = t0; w0 + 500 <= tA; w0 += 500) {
    const w = a.filter(r => r.t > w0 && r.t <= w0 + 500); if (w.length < 2) continue;
    const f = w[0], l = w[w.length - 1]; flow.push((metres(f, l) + Math.abs(l.z - f.z)) / Math.max(1, (f.z + l.z) / 2));
  }
  const still = flow.filter(x => x < 0.02).length * 0.5;
  const held = a.filter(r => r.z >= from.z * 0.97).length / 60;   // seconds spent at (or above) the starting height
  return { from_height_m: r1(from.z, 0), leg_km: r1(metres(from, { lat: target[0], lon: target[1] }) / 1000, 1), limit_s: limit,
    arrived: arrived != null, seconds: r1(arrived, 2), cancelled, peak_height_m: r1(Math.max(from.z, ...a.map(r => r.z)), 0),
    climbed_above_start_m: r1(Math.max(0, Math.max(...a.map(r => r.z), from.z) - from.z), 0),
    seconds_at_starting_height: r1(held, 1), seconds_picture_still: r1(still, 1), least_flow_per_half_second: r1(flow.length ? Math.min(...flow) : null, 4),
    top_speed_kmh: r1(Math.max(0, ...a.map(r => r.v)) * 3.6, 0),
    end: { speed_kmh: r1(end.v * 3.6, 1), height_m: r1(end.agl, 0), km_from_target: r1(metres(end, { lat: target[0], lon: target[1] }) / 1000, 2),
           moved_in_2s_m: r1(after ? after.moved : null, 2), height_change_in_2s_m: r1(after ? after.zMax - after.zMin : null, 2) } };
}

// Owner, 18:16 (sixth recording, addendum 22): at 390,720 m over London he taps Chesterfield Substation and presses
// Fly here: sixteen seconds and more at 403,731 m, the picture barely changing, no arrival before the recording ends.
S.flyhere_high = async () => {
  const mods = ['gridnav-core.js', 'pilot-hyperjump.js'], out = {};
  let h = await open(mods, 390720, { down: true });
  h.P.card({ cap: 'SUBSTATION 275 KV CLASS', title: 'Chesterfield Substation', lat: CHESTERFIELD[0], lon: CHESTERFIELD[1] });
  const b = h.button('Fly here');
  out.card_button = b ? await flight(h, CHESTERFIELD, () => { h.pg.fire(b, 'click', {}); }, 30) : { error: 'no Fly here button on the card in the stand-in page' };
  h = await open(mods, 390720, { down: true });
  out.module_route = await flight(h, CHESTERFIELD, () => h.P.flyTo(CHESTERFIELD[0], CHESTERFIELD[1], { dist: 600, label: 'Chesterfield Substation', source: 'card' }), 30);
  out.modules = { loaded: h.loaded, missing: h.missing, broke: h.broke };
  return out;
};

// RELAY-1812 (2), fifth recording: from about 45 km he taps the ground, presses Fly here, and ends in a hover on the point.
S.flyhere_low = async () => {
  const mods = ['gridnav-core.js', 'pilot-hyperjump.js'];
  const tap = [BEDFORDSHIRE[0] + 0.03, BEDFORDSHIRE[1] + 0.05];
  const h = await open(mods, 45000, { at: BEDFORDSHIRE, down: true });
  h.P.card({ title: 'Tapped point', lat: tap[0], lon: tap[1] });
  const b = h.button('Fly here');
  const out = b ? await flight(h, tap, () => { h.pg.fire(b, 'click', {}); }, 30) : { error: 'no Fly here button on the card in the stand-in page' };
  out.modules = { loaded: h.loaded, missing: h.missing, broke: h.broke };
  return out;
};

// Owner addendum 10: a long flight is "cancellable at any moment by touching the stick, which leaves you hovering
// where you are". One second into a flight of about 250 km the thumb touches the disc and lets go.
S.cancel = async () => {
  const DRAX = [53.7360, -0.9960];
  const h = await open(['gridnav-core.js', 'pilot-hyperjump.js', 'pilot-stick.js'], 233); need(h);
  let arrived = false; h.P.on('arrive', () => { arrived = true; });
  const p = h.P.flyTo(DRAX[0], DRAX[1], { dist: 600, label: 'Drax', source: 'card' }); if (p && p.catch) p.catch(() => {});
  h.pg.run(1);
  const mid = h.rec.at(-1), t0 = h.pg.now;
  h.push(0, 0); h.pg.run(0.1); h.lift(); h.pg.run(6);
  const stop = h.stopAfter(t0), end = h.rec.at(-1), at1 = h.rec.find(r => r.t >= t0 + 1500), tail = h.span(h.pg.now - 2000);
  return { leg_km: r1(metres(h.start, { lat: DRAX[0], lon: DRAX[1] }) / 1000, 0), touched_after_s: 1, speed_kmh_at_touch: r1(mid.v * 3.6, 0), height_at_touch_m: r1(mid.agl, 0),
    arrived_anyway: arrived, stop_s: r1(stop, 2), speed_kmh_1p5s_after: r1(at1 ? at1.v * 3.6 : null, 0), speed_kmh_6s_after: r1(end.v * 3.6, 0),
    km_from_target_at_end: r1(metres(end, { lat: DRAX[0], lon: DRAX[1] }) / 1000, 0), moved_in_last_2s_m: r1(tail ? tail.moved : null, 1), height_change_in_last_2s_m: r1(tail ? tail.zMax - tail.zMin : null, 1),
    modules: { loaded: h.loaded, missing: h.missing, broke: h.broke } };
};

// Owner addendum 11: every effect of the flight feel "scales down or off under prefers-reduced-motion".
S.reduced = async () => {
  const h = await open(['pilot-stick.js'], 321, { reduced: true }); need(h);
  const feel = () => (h.P.feel && h.P.feel.state ? h.P.feel.state() : null);
  let worst = { roll: 0, nose: 0, heave: 0, rush: 0, drift: 0 };
  const watch = () => { const f = feel(); if (f) for (const k of Object.keys(worst)) worst[k] = Math.max(worst[k], Math.abs(+f[k] || 0)); };
  h.push(-0.98, 0.6); h.pg.run(4, watch);
  const t0 = h.pg.now; h.lift(); h.pg.run(4, watch);
  return { has_feel: !!feel(), worst_effect: feel() ? worst : null, transform: feel() ? feel().transform || '' : null, stop_s: r1(h.stopAfter(t0), 2), speed_kmh_4s_after: r1(h.rec.at(-1).v * 3.6, 0),
    modules: { loaded: h.loaded, missing: h.missing, broke: h.broke } };
};

// Owner addendum 21: what the phone budget allows at each of the six heights (pure: PILOT.budget.caps).
S.budget = async () => {
  const h = await open(['pilot-budget.js'], 233);
  const B = h.P.budget; if (!B || !B.caps) return { error: 'no PILOT.budget.caps in this tree', modules: { loaded: h.loaded, missing: h.missing, broke: h.broke } };
  const levels = {};
  for (let lod = 0; lod <= 5; lod++) { const c = B.caps({ lod, w: 390, h: 844, cam: { agl: [300, 1500, 4000, 13000, 100000, 300000][lod] } });
    levels[lod] = { tier: c.tier, kinds: c.kinds, thin: c.thin || [], seg: c.seg, thinSeg: c.thinSeg, ukpn: c.ukpn, sec: c.aggregate && c.aggregate.sec, subs: c.aggregate && c.aggregate.subs }; h.pg.frame(); }
  return { levels, has: { takeThin: typeof B.takeThin === 'function', takeEven: typeof B.takeEven === 'function' }, modules: { loaded: h.loaded, missing: h.missing, broke: h.broke } };
};

// Owner addenda 5, 16, 17: one function answers "can this be seen?" (seen, hidden, not recorded).
S.seen = async () => {
  const h = await open(['pilot-budget.js', 'pilot-lines3d.js'], 233);
  const f = h.P.seen, L = h.P.lines3d || {};
  const out = { has_seen: typeof f === 'function', has_classify: typeof L.classify === 'function', modules: { loaded: h.loaded, missing: h.missing, broke: h.broke } };
  if (typeof f !== 'function') return out;
  const ask = props => { try { return f({ type: 'section', kind: '400', props }); } catch (e) { return 'threw ' + e.message; } };
  const sub = props => { try { return f({ type: 'substation', props }); } catch (e) { return 'threw ' + e.message; } };
  out.sections = { overhead_line: ask({ power: 'line' }), cable: ask({ power: 'cable' }), line_tagged_underground: ask({ power: 'line', location: 'underground' }),
    line_in_tunnel: ask({ power: 'line', tunnel: 'yes' }), no_tags: ask({}), nothing: (() => { try { return f(null); } catch (e) { return 'threw ' + e.message; } })() };
  out.substations = { outdoor: sub({ location: 'outdoor' }), indoor: sub({ location: 'indoor' }), underground: sub({ location: 'underground' }), building: sub({ building: 'yes' }), no_tags: sub({}) };
  return out;
};

// Owner addenda 7 and 8: the app never opens on a light view; a remembered light or street choice is not restored.
S.view_start = async () => {
  const mods = ['pilot-budget.js', 'pilot-modes.js', 'pilot-dark.js', 'pilot-highway.js', 'pilot-view.js'], out = { cases: {} };
  const cases = { nothing_stored: {}, light_style: { 'pilot.view': 'map;map=light' }, street: { 'pilot.view': 'street' }, map_street: { 'pilot.view': 'map;map=street' },
    old_street_mode: { 'p-highway': '0', 'pilot.mode': 'street' }, dark_map: { 'pilot.view': 'map' }, highway: { 'pilot.view': 'highway' } };
  for (const [name, store] of Object.entries(cases)) {
    try {
      const h = await open(mods, 233, { store }); h.pg.run(1.5);
      const V = h.P.view;
      out.cases[name] = V && V.status ? (({ view, style, mode }) => ({ view, style, mode }))(V.status()) : { error: 'no PILOT.view in this tree' };
      out.modules = { loaded: h.loaded, missing: h.missing, broke: h.broke };
    } catch (e) { out.cases[name] = { error: String(e.message || e).slice(0, 200) }; }
  }
  return out;
};

// Owner addendum 10: over 50 miles a flight is supersonic and "takes only seconds". The place tour's Next is a flight
// he starts too: from the first tour place to the first one more than 50 miles away.
S.tour = async () => {
  const h = await open(['gridnav-core.js', 'pilot-hyperjump.js'], 233);
  const P = h.P, places = typeof P.places === 'function' ? P.places() : [];
  if (!places.length || typeof P.flyToPlace !== 'function') return { error: 'no place tour in the stand-in page' };
  P.flyToPlace(0, { instant: true }); h.pg.run(0.3);
  const from = P.camLL(); let i = -1;
  for (let k = 1; k < places.length && i < 0; k++) { const d = metres({ lat: places[0].lat, lon: places[0].lon }, places[k]) / 1000; if (d > 81 && d < 400) i = k; }
  if (i < 0) return { error: 'no tour place between 81 and 400 km from the first one' };
  const t0 = h.pg.now; let arrived = null; P.on('arrive', () => { if (arrived == null) arrived = (h.pg.now - t0) / 1000; });
  P.flyToPlace(i); h.pg.run(40, () => arrived == null); await sleep(5); h.pg.run(1);
  const a = h.rec.filter(r => r.t > t0), end = h.rec.at(-1);
  return { from: places[0].name, to: places[i].name, leg_km: r1(metres({ lat: places[0].lat, lon: places[0].lon }, places[i]) / 1000, 0), arrived: arrived != null, seconds: r1(arrived, 2),
    top_speed_kmh: r1(Math.max(0, ...a.map(r => r.v)) * 3.6, 0), end: { speed_kmh: r1(end.v * 3.6, 1), height_m: r1(end.agl, 0) }, modules: { loaded: h.loaded, missing: h.missing, broke: h.broke } };
};

// Owner, 17:51 (second recording): he taps Abham Substation in a sheet; the flight starts and the sheet stays open over the
// lower part of the screen for the whole flight. Here: a sheet is open over the lower half, a row in it is tapped, and
// the row's handler starts a flight, as a sheet's own "Fly there" does. Is the sheet still open one second later?
S.sheet = async () => {
  const h = await open(['pilot-budget.js', 'pilot-sheet.js', 'gridnav-core.js', 'pilot-hyperjump.js', 'pilot-inspect.js'], 233);
  const P = h.P, pg = h.pg;
  const out = { modules: { loaded: h.loaded, missing: h.missing.filter(f => f !== 'pilot-inspect.js'), broke: h.broke } };
  if (typeof P.panel !== 'function' || typeof P.openPanel !== 'function' || typeof P.openPanelName !== 'function') return { ...out, error: 'the core has no panel API in the stand-in page' };
  const body = P.panel('rules-probe', '', { title: 'Probe' });
  P.openPanel('rules-probe'); pg.run(0.3);
  out.open_before = P.openPanelName();
  const sheet = pg.el('p-sheet') || (body && body.parentNode) || null;
  for (let n = body; n; n = n.parentNode) if (n !== pg.document.body) n._r = { x: 0, y: 304, w: 390, h: 430 };   // as in the recording: 36 to 87 percent of the height
  if (sheet) sheet._r = { x: 0, y: 304, w: 390, h: 430 };
  const row = pg.document.createElement('button'); row.textContent = 'Abham Substation'; row._r = { x: 12, y: 420, w: 366, h: 48 };
  (body || sheet || pg.document.body).appendChild(row);
  row.addEventListener('click', () => { const p = P.flyTo(50.4696, -3.7200, { dist: 600, label: 'Abham Substation', source: 'subfind' }); if (p && p.catch) p.catch(() => {}); });
  pg.fire(row, 'pointerdown', { pointerId: 7, clientX: 195, clientY: 444 }); pg.fire(row, 'pointerup', { pointerId: 7, clientX: 195, clientY: 444 }); pg.fire(row, 'click', { clientX: 195, clientY: 444 });
  pg.run(1);
  out.flying = !!(P.debug && P.debug().flight) || h.rec.at(-1).v > 1;
  out.open_one_second_into_the_flight = P.openPanelName();
  return out;
};

// ---------------------------------------------------------------- run
const result = {};
for (const name of wanted) {
  if (!S[name]) { result[name] = { error: 'no such scenario' }; continue; }
  try { result[name] = await S[name](); } catch (e) { result[name] = { error: String((e && e.message) || e).slice(0, 300) }; }
}
console.log(JSON.stringify(result));
