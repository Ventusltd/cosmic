// engine_layout.cjs <runs-index.json> [--no-polar]: run the Kuiper universes' own engine (repokuiper/repokuiper.js, unchanged) in
// node on a swarm ledger put in the engine's shape by swarm-data.js, and print {D, layout} as JSON, where layout is the
// engine's own window.__rk.layout0() (positions at t = 0). test_swarm.py compares it with build.py layout() and with a
// Kuiper index universe built by kuiper_galaxy.cluster_index for the same ordinals. No network, no browser.
'use strict';
const fs = require('fs'), path = require('path'), vm = require('vm'), crypto = require('crypto');
const HERE = __dirname;
const S = require(path.join(HERE, 'swarm-data.js'));
const ix = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const groupKey = (l) => parseInt(crypto.createHash('sha256').update('group:' + l, 'utf8').digest('hex').slice(0, 8), 16);
const D = S.toUniverse(ix, groupKey, ix.swarm);
if (process.argv.includes('--no-polar')) delete D.polar;   // the engine's own ring law, as on every universe

// a do-nothing DOM: every element and the 2D context answer any call; the engine only lays out (no frame runs)
const any = () => new Proxy(function () {}, {
  get: (t, k) => (k === 'offsetHeight' || k === 'offsetWidth' ? 0 : k === 'hidden' ? true : k === Symbol.toPrimitive ? () => 0 : any()),
  set: () => true, apply: () => any(),
});
const els = {};
const doc = {
  getElementById: (id) => els[id] || (els[id] = any()),
  querySelector: () => null, querySelectorAll: () => [], addEventListener() {}, createElement: () => any(),
  body: { dataset: { json: 'swarm.json', index: '0' }, appendChild() {} },
};
let done = null;
const win = {
  document: doc, innerWidth: 390, innerHeight: 844, devicePixelRatio: 1,
  matchMedia: () => ({ matches: false }), addEventListener() {}, requestAnimationFrame() {},
  performance: { now: () => 0 }, console,
  fetch: () => Promise.resolve({ ok: true, json: () => Promise.resolve(JSON.parse(JSON.stringify(D))) }),
};
win.window = win;
const ctx = vm.createContext(Object.assign(win, { Math, Map, Set, Int32Array, Float64Array, Float32Array, Uint8Array, Array, JSON,
  Promise, String, Number, Object, setTimeout, clearTimeout, TextEncoder }));
const src = fs.readFileSync(path.join(HERE, '..', 'repokuiper', 'repokuiper.js'), 'utf8');
vm.runInContext(src, ctx, { filename: 'repokuiper.js' });
(function wait(n) {
  if (win.__rk && win.__rk.ready) {
    process.stdout.write(JSON.stringify({ D, layout: win.__rk.layout0(), engine_sha256: crypto.createHash('sha256').update(src).digest('hex') }));
    return;
  }
  if (n > 200) { console.error('engine did not become ready'); process.exit(1); }
  setTimeout(() => wait(n + 1), 5);
})(0);
