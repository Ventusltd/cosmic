// No-browser test of the speed path on the real page code (lane N1; owner addenda 19 and 20, relay 1812).
// Run: node tools/explore/theme/test_pilot_law_page.mjs [theme folder]
// It loads pilot.js and pilot-stick.js, exactly as shipped, into a small stand-in for the page (below: elements, events
// with capture and bubble, a clock, requestAnimationFrame, timers), then drives the owner's recordings through them:
// pointer on the disc -> the stick -> PILOT.stickInput -> the core's frame() -> the law -> the HUD strip.
// It is not a browser: no layout and no pixels. The same scenarios run in Chromium in test_pilot_law.py; this file
// exists because the one browser slot is the swarm's limit (K02), and it finds most surprises in two seconds.
// If a module starts using a page feature the stand-in lacks, add it to makePage; this test is in no gate tier.
import vm from 'node:vm';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import assert from 'node:assert/strict';

const theme = process.argv[2] || path.dirname(fileURLToPath(import.meta.url));
const kmh = v => v * 3.6;
let n = 0;

// ---------------------------------------------------------------- the stand-in page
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
      matches: () => false, querySelector: () => null, querySelectorAll: () => [],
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
    createElement: t => El(t), querySelectorAll: () => [], querySelector: () => null, getAnimations: () => [],
    addEventListener(t, fn, o) { (this._L[t] = this._L[t] || []).push({ fn, capture: o === true || !!(o && o.capture) }); }, removeEventListener() {} };
  let raf = null; const store = new Map();
  const win = { _L: {}, document, innerWidth: 390, innerHeight: 844, devicePixelRatio: 2, navigator: { webdriver: false, userAgent: 'node' },
    location: { search: opts.search || '?offline=1', hash: opts.hash || '', href: 'http://127.0.0.1/pilot/index.html' + (opts.search || '?offline=1'), pathname: '/pilot/index.html' },
    history: { length: 1, replaceState() {}, pushState() {}, back() {} },
    performance: { now: () => clock }, console,
    matchMedia: q => ({ matches: !!opts.reduced && /reduced-motion/.test(q), addEventListener() {}, addListener() {} }),
    localStorage: { getItem: k => (store.has(k) ? store.get(k) : null), setItem: (k, v) => store.set(k, String(v)), removeItem: k => store.delete(k) },
    requestAnimationFrame: cb => { raf = cb; return 1; }, cancelAnimationFrame() {},
    setTimeout: (fn, ms) => { timers.push({ at: clock + (ms || 0), fn }); return timers.length; }, clearTimeout: i => { if (timers[i - 1]) timers[i - 1].fn = null; },
    getComputedStyle: () => ({ bottom: '12px', display: 'block', visibility: 'visible', color: 'rgb(255,255,255)', font: '12px monospace', fontFamily: 'monospace', fontSize: '12px', getPropertyValue: () => '' }),
    addEventListener(t, fn, o) { (this._L[t] = this._L[t] || []).push({ fn, capture: o === true || !!(o && o.capture) }); }, removeEventListener() {},
    fetch: u => (/places\.json/.test(u) ? Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(JSON.parse(readFileSync(path.join(theme, 'pilot-places.json'), 'utf8'))) }) : Promise.reject(new Error('offline'))),
    Image: function () { return { set src(v) {} }; }, KeyboardEvent: function (t, o) { Object.assign(this, o, { type: t }); },
    Math, Date, JSON, Promise, Object, Array, String, Number, Error, TypeError, RegExp, isFinite, parseFloat, parseInt, Float32Array, Uint8ClampedArray, Set, Map, encodeURIComponent, decodeURIComponent };
  const timers = [];
  store.set('p-stick-hint', '1');
  win.window = win; win.self = win; win.globalThis = win;
  vm.createContext(win);
  const load = f => vm.runInContext(readFileSync(path.join(theme, f), 'utf8'), win, { filename: f });
  return {
    win, document, load, fire, el: id => document.getElementById(id), all,
    get now() { return clock; },
    // one frame of the page, dt seconds later; due timers run first
    frame(dt) { clock += (dt || 1 / 60) * 1000; for (const t of timers) if (t.fn && t.at <= clock) { const f = t.fn; t.fn = null; f(); } const cb = raf; raf = null; if (cb) cb(clock); },
    run(seconds, each, fps) { const n = Math.round(seconds * (fps || 60)); for (let i = 0; i < n; i++) { this.frame(1 / (fps || 60)); if (each) each(clock); } },
  };
}

// ---------------------------------------------------------------- the recordings

async function page(alt, o) {
  const pg = makePage(theme, o);
  pg.win.navigator.webdriver = true;            // as a test browser: no visual feel, so the height is exact
  pg.load('pilot.js'); pg.load('pilot-stick.js');
  await new Promise(r => setTimeout(r, 30));
  const P = pg.win.PILOT;
  pg.run(0.2);
  P.stop(); P.flyTo(51.5074, -0.1278, { alt, instant: true, beacon: false });
  pg.run(0.3);
  const joy = pg.el('joy'), disc = joy.children[0], rail = pg.el('joy-rail'), fast = pg.el('p-fast'), fwd = pg.el('p-stick-fwd');
  rail._r = { x: 300, y: 0, w: 44, h: 120 };
  const rec = [];
  P.onFrame(() => { const c = P.camLL(); rec.push({ t: pg.now, v: P.cam.speed, z: P.cam.z, lat: c.lat, lon: c.lon, hdg: c.hdg, spd: pg.el('h-spd').textContent, boost: P.boost(), fast: P.fast() }); });
  const H = {
    pg, P, rec, disc, fast,
    strip: () => pg.el('h-spd').textContent,
    push(fy, fx = 0) { pg.fire(disc, 'pointerdown', { pointerId: 1, clientX: 60, clientY: 60 }); pg.fire(disc, 'pointermove', { pointerId: 1, clientX: 60 + fx * 60, clientY: 60 + fy * 60 }); },
    slide(fy, fx = 0) { pg.fire(disc, 'pointermove', { pointerId: 1, clientX: 60 + fx * 60, clientY: 60 + fy * 60 }); },
    lift() { pg.fire(disc, 'pointerup', { pointerId: 1 }); },
    railTo(fy) { pg.fire(rail, 'pointerdown', { pointerId: 2, clientX: 322, clientY: 60 }); pg.fire(rail, 'pointermove', { pointerId: 2, clientX: 322, clientY: 60 + fy * 60 }); },
    railUp() { pg.fire(rail, 'pointerup', { pointerId: 2 }); },
    fastDown() { pg.fire(fast, 'pointerdown', { pointerId: 3 }); }, fastUp() { pg.fire(fast, 'pointerup', { pointerId: 3 }); pg.fire(fast, 'click', {}); },
    key(k, down) { pg.fire(pg.document.body, down ? 'keydown' : 'keyup', { key: k }); },
    stopAfter(t0) { const a = rec.filter(r => r.t >= t0), hit = a.find(r => r.v === 0); return hit ? (hit.t - t0) / 1000 : null; },
    note: () => { const e = pg.el('note'); return e.hidden ? '' : e.textContent; },
  };
  assert.ok(Math.abs(P.camLL().agl - alt) < 0.5 && P.cam.speed === 0, 'hover at ' + alt);
  return H;
}
const moved = (a, b) => Math.hypot((a.lat - b.lat) * 111320, (a.lon - b.lon) * 69300);
const is = (v, want) => Math.abs(v - want) <= 1e-6 * Math.max(1, Math.abs(want));
async function ok(name, fn) { try { await fn(); n++; console.log('ok   ' + name); } catch (e) { console.log('FAIL ' + name + '\n     ' + e.message.split('\n').join('\n     ')); process.exitCode = 1; } }

await ok('A: push at 233 m is 210 km/h; let go is HOVER within 1.45 s; position and height held', async () => {
  const h = await page(233); assert.equal(h.strip(), 'HOVER');
  h.push(-0.98); h.pg.run(4.2);
  const last = h.rec.at(-1); assert.ok(is(last.v, 58.25) && last.spd === '210 km/h', JSON.stringify(last));
  assert.ok(Math.max(...h.rec.map(r => r.v)) <= 58.25 * (1 + 1e-6));
  const t0 = h.pg.now; h.lift(); h.pg.run(3);
  const ts = h.stopAfter(t0); assert.ok(ts !== null && ts <= 1.45, 'stop ' + ts);
  const still = h.rec.filter(r => r.t >= t0 + ts * 1000 + 50);
  assert.ok(still.every(r => r.v === 0 && r.spd === 'HOVER'), 'stays stopped, strip HOVER: ' + JSON.stringify(still.find(r => !(r.v === 0 && r.spd === 'HOVER'))));
  assert.ok(moved(still[0], still.at(-1)) < 0.01 && Math.max(...h.rec.map(r => r.z)) - Math.min(...h.rec.map(r => r.z)) < 0.5);
  console.log(`     stop ${ts.toFixed(2)} s from 210 km/h`);
});
await ok('A: the accelerator (FAST, owner addendum 70): a tap latches nothing; held alone it flies; held with the stick 419 km/h; no level, no climb', async () => {
  const h = await page(233);
  h.fastDown(); h.fastUp(); h.pg.run(1.5);   // a tap: a press and a let go, then a hover
  assert.deepEqual([h.P.fast(), h.P.boost(), h.P.cam.speed], [0, false, 0]); assert.equal(h.strip(), 'HOVER');
  assert.equal(h.note(), '', 'no help line: a press always flies now');
  assert.deepEqual([h.fast.getAttribute('data-label'), h.fast.textContent, h.fast.getAttribute('aria-label')], [null, '', 'Accelerate (hold)'], 'a plain ring, its name kept');
  h.fastDown(); h.pg.run(1.2); const alone = h.P.cam.speed;
  assert.ok(h.P.fast() === 0 && h.P.boost() === true && alone > 1, 'held alone it flies forward (it did nothing before addendum 70): ' + alone); assert.equal(h.fast.getAttribute('aria-pressed'), 'true');
  h.fastUp(); h.pg.run(1.5);
  assert.equal(h.fast.getAttribute('aria-pressed'), 'false'); assert.equal(h.P.cam.speed, 0, 'let go: a hover');
  h.push(-0.98); h.key('f', true); h.pg.run(6);
  let r = h.rec.at(-1); assert.ok(is(r.v, 116.5) && r.spd === '419 km/h' && r.fast === 0 && r.boost === true, JSON.stringify(r));
  assert.equal(h.pg.el('h-spd').getAttribute('data-fast'), '1');
  h.key('f', false); h.pg.run(1.2); r = h.rec.at(-1); assert.ok(is(r.v, 58.25) && r.boost === false, JSON.stringify(r));
  h.lift(); h.pg.run(1.7); r = h.rec.at(-1); assert.ok(r.v === 0 && r.spd === 'HOVER', JSON.stringify(r));
  assert.ok(h.rec.every(x => x.fast === 0) && Math.max(...h.rec.map(x => x.z)) - Math.min(...h.rec.map(x => x.z)) < 0.5);
});
await ok('A: at 27,815 m a small push is small, full is 5,007 km/h, and a stop takes about a second', async () => {
  const h = await page(27815);
  // Grid Explorer's stick (owner addendum 70): a small push, 0.36 of the travel, is the stick value 0.36 (no dead zone, no
  // soft square of the stick's own), and the law makes it 0.36 ^ 1.5 of the top speed: 1,081 km/h, a twelfth of the
  // recording's 13,378 km/h (the old dead zone and soft square made it about 192 km/h)
  h.push(-0.3); h.pg.run(2.5); const small = h.rec.at(-1).v; assert.ok(is(small, h.P.law.target(27815, 0.36, 0, false)) && kmh(small) < 13378 / 12, 'small push ' + kmh(small));
  h.lift(); h.pg.run(1.7); assert.equal(h.rec.at(-1).v, 0);
  h.push(-0.98); h.pg.run(2.5); assert.ok(is(h.rec.at(-1).v, 1390.75), 'full ' + h.rec.at(-1).v);
  const t0 = h.pg.now; h.lift(); h.pg.run(2.5); const ts = h.stopAfter(t0);
  assert.ok(ts !== null && ts <= 1.45, 'stop ' + ts); assert.equal(h.rec.at(-1).spd, 'HOVER');
  console.log(`     small push ${kmh(small).toFixed(0)} km/h (recorded 13,378); stop ${ts.toFixed(2)} s from 5,007 km/h (recorded about 10 s)`);
});
await ok('B: a touch at 294 m is one steady speed', async () => {
  const h = await page(294);
  h.push(-0.6); h.pg.run(2); const v2 = h.rec.at(-1).v; h.pg.run(2); const v4 = h.rec.at(-1).v;
  // one steady speed (the recording: 228 then 470 km/h): 0.72 of the travel is the stick value 0.72 (Grid Explorer's reading,
  // owner addendum 70) and the law's 0.72 ^ 1.5 of 73.5 m/s, 162 km/h (the stick's own soft curve made it under 120 before)
  assert.ok(v2 === v4 && is(v2, h.P.law.target(294, h.P.stick.sent().thr, 0, false)) && is(h.P.stick.sent().thr, 0.72), `${v2} ${v4}`);
  h.slide(0); h.pg.run(1.7); assert.equal(h.rec.at(-1).v, 0); h.lift();
  console.log(`     ${kmh(v2).toFixed(0)} km/h at 2 s and at 4 s (recorded 228 then 470)`);
});
await ok('inching at 40 m: a small push is walking pace', async () => {
  const h = await page(40);
  // Grid Explorer's stick has no dead zone (owner addendum 70): walking pace near the ground is a quarter of the travel
  // (it was under half with the stick's own soft curve before)
  h.push(-0.2); h.pg.run(1.5); const r = h.rec.at(-1); assert.ok(r.v > 0.2 && r.v <= 1.6, 'v ' + r.v);
  assert.ok(['1 km/h', '2 km/h', '3 km/h', '4 km/h', '5 km/h', '6 km/h'].includes(r.spd), r.spd);
  const a = h.rec.at(-1); h.pg.run(2); const b = h.rec.at(-1); assert.ok(moved(a, b) > 0.3 && moved(a, b) < 4, 'moved ' + moved(a, b));
  h.lift(); h.pg.run(1.5); assert.equal(h.rec.at(-1).spd, 'HOVER');
  console.log(`     ${r.v.toFixed(2)} m/s, strip ${r.spd}`);
});
await ok("C: at 321 m he can stop, and the turns stay on the spot", async () => {
  const h = await page(321);
  h.push(-0.98); h.pg.run(5); assert.equal(h.rec.at(-1).spd, '289 km/h');
  const t0 = h.pg.now, at0 = h.rec.at(-1); h.lift(); h.pg.run(2);
  const ts = h.stopAfter(t0); assert.ok(ts !== null && ts <= 1.45, 'stop ' + ts);
  const here = h.rec.at(-1); assert.ok(here.spd === 'HOVER' && moved(at0, here) < 120, 'travel ' + moved(at0, here));
  h.push(0, -0.95); h.pg.run(4.5); h.lift(); h.pg.run(0.2);
  const turn = h.rec.filter(x => x.t > here.t);
  assert.ok(turn.every(x => x.v === 0 && x.spd === 'HOVER'), 'turn on the spot: ' + JSON.stringify(turn.find(x => !(x.v === 0 && x.spd === 'HOVER'))));
  const d = (here.hdg - turn.at(-1).hdg + 360) % 360; assert.ok(d > 150, 'turned ' + d);
  assert.ok(moved(here, turn.at(-1)) < 0.01);
  // a real thumb wobbles: hard over with a tenth of the disc forward is still a turn on the spot, and the strip does not
  // flicker (the core's turn lock; Grid Explorer's stick has no dead zone, owner addendum 70, so a quarter forward now
  // creeps at a sixteenth of the top speed where the old dead zone held it)
  const t1 = h.pg.now; h.push(-0.1, 0.95); h.pg.run(2); const fwd = h.P.stick.axes().thr; h.lift(); h.pg.run(0.2);
  const wob = h.rec.filter(x => x.t > t1 + 40);
  assert.ok(fwd > 0, 'the thumb did ask for a little forward');
  assert.ok(wob.every(x => x.v === 0 && x.spd === 'HOVER') && moved(here, wob.at(-1)) < 0.01, 'wobble: ' + JSON.stringify(wob.find(x => !(x.v === 0 && x.spd === 'HOVER'))));
  console.log(`     stop ${ts.toFixed(2)} s, ${moved(at0, here).toFixed(0)} m travelled; then turned ${d.toFixed(0)} degrees at 0 km/h`);
});
await ok('keys: W is the same law, release is a hover, S is the brake, the wheel is capped', async () => {
  const h = await page(233);
  h.key('w', true); h.pg.run(1.5); assert.ok(is(h.rec.at(-1).v, 58.25), 'W ' + h.rec.at(-1).v);
  const t0 = h.pg.now; h.key('w', false); h.pg.run(1.5); const ts = h.stopAfter(t0);
  assert.ok(ts !== null && ts <= 1.45, 'stop ' + ts); assert.equal(h.rec.at(-1).spd, 'HOVER');
  h.key('w', true); h.pg.run(0.8); h.key('s', true); h.key('w', false); h.pg.run(1.2); assert.equal(h.rec.at(-1).v, 0); h.key('s', false);
  h.pg.fire(h.pg.el('pv'), 'wheel', { deltaY: -100000 }); h.pg.run(0.3);
  assert.ok(h.P.cam.speed > 0 && h.P.cam.speed <= 58.25 * (1 + 1e-6), 'wheel ' + h.P.cam.speed); h.P.stop();
});
await ok('E: the rail alone, Fly here and a full turn keep the hover', async () => {
  const h = await page(233);
  h.railTo(-0.9); h.pg.run(2.5);
  assert.ok(h.rec.at(-1).z > 500 && h.rec.every(r => r.v === 0) && moved(h.rec[0], h.rec.at(-1)) < 0.01, 'rail ' + h.rec.at(-1).z);   // how fast the rail climbs is lane N2's; here: it climbs, straight up, at speed 0
  assert.equal(h.rec.at(-1).spd, '0 km/h'); h.railUp(); h.pg.run(0.4); assert.equal(h.rec.at(-1).spd, 'HOVER');
  let arrived = 0; h.P.on('arrive', () => arrived++);
  h.P.flyTo(51.8074, -0.1278, { alt: 178, beacon: false }); h.pg.run(20);
  assert.ok(arrived >= 1); const r = h.rec.at(-1);
  assert.ok(r.v === 0 && r.spd === 'HOVER' && Math.abs(h.P.camLL().agl - 178) < 1 && Math.max(...h.rec.map(x => x.v)) > 1000, JSON.stringify(r));
  h.push(0, 0.95); h.pg.run(7.5); h.lift(); h.pg.run(0.2);
  const turn = h.rec.filter(x => x.t > r.t); let swept = 0;
  for (let i = 1; i < turn.length; i++) swept += (turn[i].hdg - turn[i - 1].hdg + 540) % 360 - 180;
  assert.ok(swept > 330 && turn.every(x => x.v === 0) && moved(r, turn.at(-1)) < 0.01, 'swept ' + swept);
});
await ok('modules keep PILOT.setSpeed and the FAST levels; the stick takes a cruise over', async () => {
  const h = await page(12000);
  h.P.setFast(3); h.P.setSpeed(2500); h.pg.run(4);
  assert.ok(h.P.cam.speed > 1500 && h.pg.el('h-spd').getAttribute('data-fast') === '3', 'cruise ' + h.P.cam.speed);
  h.P.setFast(0); h.P.stop(); h.pg.run(0.2); assert.deepEqual([h.P.fast(), h.P.cam.speed], [0, 0]);
  h.P.setSpeed(60); h.pg.run(1.5); assert.ok(Math.abs(h.P.cam.speed - 60) < 0.5, 'cruise 60: ' + h.P.cam.speed);
  h.push(-0.98); h.pg.run(0.3); h.lift(); h.pg.run(1.8); assert.equal(h.P.cam.speed, 0);
});
await ok('reduced motion: six tenths of the top speed, FAST adds nothing', async () => {
  const h = await page(233, { reduced: true });
  h.key('f', true); h.push(-0.98); h.pg.run(1.6);
  assert.ok(is(h.P.cam.speed, 0.6 * 58.25), 'reduced ' + h.P.cam.speed); h.lift(); h.key('f', false); h.pg.run(1.5); assert.equal(h.P.cam.speed, 0);
});
console.log(`${n} scenarios passed on the stand-in page`);
