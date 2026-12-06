// Drone View headless harness (A2, ACCELERATE-10): Drone View's own scripts run in node, their drawing recorded.
//
//   import { openPage } from './pilot-headless.mjs';
//   const page = openPage({ storage: { 'p-grid-on': { 400: true, 275: true, 132: true, 66: false, subs: true } }, ga: FIXTURES });
//   page.until(() => PILOT.debug().ready);                  // frames run on a fixed clock, 60 a second
//   page.pose({ lat: 52.5, lon: -1.5, agl: 13000, pitch: -1.45 });
//   const shot = page.frames(3).shot();                      // the record of the last frame
//   shot.segments({ colour: '#00cc00' })                     // line segments stroked in that colour
//
// It loads pilot.html's scripts in the page's order (inject.py's rule for modules found on disk), inside a fresh vm
// context with the stand-in from standin.js, canvas2d.js and window.js. Data comes from local files only: a request
// nothing routes fails, as an aborted request does in the browser suites. No dependency. README.md says what a test
// here can prove and what stays in the browser. Apache-2.0.
import vm from 'node:vm';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
if (!process.env.HEADLESS_TZ) process.env.TZ = 'UTC'; else process.env.TZ = process.env.HEADLESS_TZ;   // dates print the same on every machine

export const THEME = process.env.PILOT_THEME ? path.resolve(process.env.PILOT_THEME) : path.resolve(HERE, '..');
export const FRAME_MS = 1000 / 60;
export const ORIGIN = 'http://127.0.0.1:8000';
export const EPOCH = Date.UTC(2026, 11, 6, 12, 0, 0);
export const GA_REL = 'atlas/releases/202608300453-atlas-v9/data/';
export const GA_HOSTS = { new: 'https://gridatlas.globalgrid2050.com/', raw: 'https://raw.githubusercontent.com/Ventusltd/gridatlas/', old: 'https://ventusltd.github.io/gridatlas/' };
export const GA_FILES = ['grid_400kv.geojson', 'grid_275kv.geojson', 'grid_132kv.geojson', 'grid_66kv.geojson', 'grid_substations.geojson'];
/** The local GridAtlas release folder the browser suites use, or null when this machine has none. */
export function gaData() {
  const d = process.env.GA_DATA || '/home/claude/gridatlas/' + GA_REL;
  return GA_FILES.every(f => fs.existsSync(path.join(d, f))) ? d : null;
}

// ---------------------------------------------------------------------------------------------- files
const fileCache = new Map();
function readFile(p, binary) {
  const st = fs.statSync(p), key = p + (binary ? '|b' : '|t'), hit = fileCache.get(key);
  if (hit && hit.m === st.mtimeMs && hit.s === st.size) return hit.v;
  const v = binary ? fs.readFileSync(p) : fs.readFileSync(p, 'utf8');
  fileCache.set(key, { m: st.mtimeMs, s: st.size, v });
  return v;
}
const exists = p => { try { return fs.statSync(p).isFile(); } catch (e) { return false; } };
const scriptCache = new Map();
function compiled(file, src) {
  const st = src == null ? fs.statSync(file) : null, key = file, hit = scriptCache.get(key);
  if (hit && (src != null ? hit.src === src : hit.m === st.mtimeMs && hit.s === st.size)) return hit.script;
  const text = src != null ? src : fs.readFileSync(file, 'utf8');
  const script = new vm.Script(text, { filename: file });
  scriptCache.set(key, { script, src: src != null ? src : null, m: st && st.mtimeMs, s: st && st.size });
  return script;
}

// ---------------------------------------------------------------------------------------------- the page as inject.py publishes it
const CSS_MARK = '<!--pilot-module-css-->', JS_MARK = '<!--pilot-module-js-->';
const DEFAULT_ORDER = ['budget', 'sheet', 'estate', 'goto', 'modes', 'ukpn', 'grid', 'graph', 'lines3d', 'repd', 'vicinity', 'lightning', 'nav', 'lidar', 'horizon', 'dark', 'darkfx', 'highway', 'view', 'ticker', 'subfind', 'stick', 'opening', 'zoomout', 'hyperjump', 'legible'];
const DEFAULT_FILES = [['pilot.css', 'pilot/pilot.css'], ['pilot.js', 'pilot/pilot.js'], ['pilot-places.json', 'pilot/places.json'], ['pilot-graph.json', 'pilot/graph.json'],
  ['gridnav-core.js', 'pilot/gridnav-core.js'], ['sw.js', 'pilot/sw.js'], ['pilot.webmanifest', 'pilot/manifest.webmanifest']];
/** inject.py's own tables, read from its source so the two cannot drift; the defaults above only when it is unreadable. */
export function injectRules(theme = THEME) {
  let order = DEFAULT_ORDER, files = DEFAULT_FILES, parsed = false, from = 'the harness defaults';
  const f = path.join(theme, 'inject.py');
  if (exists(f)) {
    const py = readFile(f);
    const m = /PILOT_MODULE_ORDER\s*=\s*\(([^)]*)\)/.exec(py);
    const a = py.indexOf('PILOT_FILES = ('), b = py.indexOf('PILOT_PAGE = ');
    // two forms of inject.py: the literal tuple (to train 3), and since B08 the one module list read from pilot.html's tags
    let ord = null;
    if (m) { ord = [...m[1].matchAll(/'([a-z0-9]+)'/g)].map(x => x[1]); from = "inject.py's tuple"; }
    else if (/^def _pilot_module_order\b/m.test(py)) { ord = orderFromPage(theme); from = "pilot.html's tags, as inject.py reads them"; }
    if (ord && ord.length && a >= 0 && b > a) {
      order = ord;
      files = [...py.slice(a, b).matchAll(/\('([^']+)',\s*'([^']+)'\)/g)].map(x => [x[1], x[2]]);
      parsed = true;
    } else from = 'the harness defaults';
  }
  return { order, files, parsed, from };
}
/** inject.py's _pilot_module_order (B08): the script tags of pilot.html in load order, each CSS-only module placed
    right after the module whose style sheet precedes it. */
function orderFromPage(theme) {
  const f = path.join(theme, 'pilot.html'); if (!exists(f)) return null;
  const txt = readFile(f);
  const js = [...txt.matchAll(/<script src="pilot-([a-z0-9]+)\.js"><\/script>/g)].map(x => x[1]);
  const css = [...txt.matchAll(/<link rel="stylesheet" href="pilot-([a-z0-9]+)\.css">/g)].map(x => x[1]);
  const order = [...new Set(js)];
  css.forEach((c, i) => {
    if (order.includes(c)) return;
    const prev = css.slice(0, i).filter(x => order.includes(x));
    order.splice(prev.length ? order.indexOf(prev[prev.length - 1]) + 1 : 0, 0, c);
  });
  return order;
}
function modulesOnDisk(theme, order) {
  const found = new Map();
  for (const name of fs.readdirSync(theme)) {
    const m = /^pilot-([a-z0-9]+)\.(js|css)$/.exec(name);
    if (m && exists(path.join(theme, name))) { if (!found.has(m[1])) found.set(m[1], new Set()); found.get(m[1]).add(m[2]); }
  }
  const rank = n => { const i = order.indexOf(n); return i < 0 ? order.length : i; };
  const names = [...found.keys()].sort((x, y) => rank(x) - rank(y) || (x < y ? -1 : x > y ? 1 : 0));
  const out = [];
  for (const n of names) for (const e of ['css', 'js']) if (found.get(n).has(e)) out.push([n, e]);
  return out;
}
/** pilot.html as the published page has it (inject.py pilot_module_html, without the ?v= cache keys). */
export function assemblePage(theme = THEME) {
  const rules = injectRules(theme), mods = modulesOnDisk(theme, rules.order);
  let page = readFile(path.join(theme, 'pilot.html'));
  const lazy = new Set([...page.matchAll(/<meta name="pilot-lazy" content="pilot-([a-z0-9]+)\.js/g)].map(x => x[1]));   // B14: fetched when first needed
  const have = new Set(mods.filter(([n]) => !lazy.has(n)).map(([n, e]) => n + '.' + e)), tagged = new Set();
  page = page.replace(/<link rel="stylesheet" href="pilot-([a-z0-9]+)\.css">|<script src="pilot-([a-z0-9]+)\.js"><\/script>\n?/g, (m, c, j) => {
    const key = c ? c + '.css' : j + '.js';
    if (!have.has(key)) return '';
    tagged.add(key); return m;
  });
  const css = mods.filter(([n, e]) => e === 'css' && have.has(n + '.css') && !tagged.has(n + '.css')).map(([n]) => `<link rel="stylesheet" href="pilot-${n}.css">`).join('');
  const js = mods.filter(([n, e]) => e === 'js' && have.has(n + '.js') && !tagged.has(n + '.js')).map(([n]) => `<script src="pilot-${n}.js"></script>`).join('');
  if (css) page = page.replace(CSS_MARK, CSS_MARK + css);
  if (js) page = page.replace(JS_MARK, JS_MARK + js);
  return page;
}
/** The scripts the page loads, in order: [{ src, file, between }] plus the markup before the first one. */
export function pageScripts(theme = THEME) {
  const html = assemblePage(theme), rx = /<script\b([^>]*)>([\s\S]*?)<\/script>/gi, scripts = [];
  let m, first = -1, prev = 0;
  while ((m = rx.exec(html))) {
    if (first < 0) first = m.index;
    const s = /\bsrc="([^"]+)"/.exec(m[1]);
    scripts.push({ src: s ? s[1] : null, inline: s ? null : m[2], file: s ? path.join(theme, s[1].split('?')[0]) : null, between: scripts.length ? html.slice(prev, m.index) : '' });
    prev = m.index + m[0].length;
  }
  const head = first < 0 ? html : html.slice(0, first);
  const sheets = [...html.matchAll(/<link rel="stylesheet" href="([^"]+)">/g)].map(x => x[1].split('?')[0]);
  return { html, head, scripts, sheets };
}
/** :root custom properties from the page's style sheets, top level only (no media queries, no cascade). */
export function rootVars(theme = THEME, sheets = pageScripts(theme).sheets) {
  const vars = {};
  for (const s of sheets) {
    const f = path.join(theme, s); if (!exists(f)) continue;
    const css = readFile(f).replace(/\/\*[\s\S]*?\*\//g, '');
    let depth = 0, selStart = 0, sel = '', blockStart = 0;
    for (let i = 0; i < css.length; i++) {
      const c = css[i];
      if (c === '{') { if (depth === 0) { sel = css.slice(selStart, i).trim(); blockStart = i + 1; } depth++; }
      else if (c === '}') {
        depth--;
        if (depth === 0) {
          if (sel.split(',').some(x => x.trim() === ':root' || x.trim() === 'html')) {
            for (const d of css.slice(blockStart, i).split(';')) { const k = d.indexOf(':'); if (k > 0 && d.slice(0, k).trim().startsWith('--')) vars[d.slice(0, k).trim()] = d.slice(k + 1).trim(); }
          }
          selStart = i + 1;
        }
      }
    }
  }
  const resolve = (v, n) => n > 6 ? v : v.replace(/var\(\s*(--[\w-]+)\s*(?:,\s*([^()]*(?:\([^()]*\)[^()]*)*))?\)/g, (m, k, fb) => vars[k] != null ? resolve(vars[k], n + 1) : (fb != null ? fb.trim() : ''));
  for (const k of Object.keys(vars)) vars[k] = resolve(vars[k], 0);
  return vars;
}

// ---------------------------------------------------------------------------------------------- colours (host side)
export function rgbOf(c) {
  if (Array.isArray(c)) return c.slice(0, 3);
  const s = String(c).trim().toLowerCase();
  let m = /^#([0-9a-f]{3,8})$/.exec(s);
  if (m) { let h = m[1]; if (h.length <= 4) h = [...h].map(x => x + x).join(''); return [0, 2, 4].map(i => parseInt(h.slice(i, i + 2), 16)); }
  m = /^rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)/.exec(s);
  if (m) return [Math.round(+m[1]), Math.round(+m[2]), Math.round(+m[3])];
  throw new Error(`headless: colour '${c}' is not #hex or rgb()`);
}
export function hsvOf(rgb) {
  const r = rgb[0] / 255, g = rgb[1] / 255, b = rgb[2] / 255, mx = Math.max(r, g, b), mn = Math.min(r, g, b), d = mx - mn;
  if (!d) return [0, 0, mx];
  let h = mx === r ? ((g - b) / d) % 6 : mx === g ? (b - r) / d + 2 : (r - g) / d + 4; h *= 60; if (h < 0) h += 360;
  return [h, d / mx, mx];
}
const sameRgb = (a, b) => !!a && a[0] === b[0] && a[1] === b[1] && a[2] === b[2];

// ---------------------------------------------------------------------------------------------- one frame's record
const STROKES = new Set(['stroke', 'strokeRect']), FILLS = new Set(['fill', 'fillRect']), TEXTS = new Set(['fillText', 'strokeText']);
const INK = new Set(['stroke', 'strokeRect', 'fill', 'fillRect', 'fillText', 'strokeText', 'drawImage']);
export class Shot {
  constructor(data) {
    Object.assign(this, data);
    // covered: drawn on the page canvas before a later call painted or cleared the whole canvas opaquely
    let cover = -1;
    for (let i = this.calls.length - 1; i >= 0; i--) {
      const c = this.calls[i];
      if (c.canvas !== 'pv') continue;
      if (cover >= 0) c.covered = true;
      else if (c.full && !c.clip && (c.op === 'clearRect' || (c.op === 'fillRect' && !c.comp && c.a >= 0.999 && (c.rgb ? /^#/.test(c.color) : (c.stops || []).every(s => /^#/.test(s)) && (c.stops || []).length > 0)))) cover = i;
    }
  }
  /** Calls matching q: { op, layer, colour, hue: [colour, degrees], near: [colour, distance], text, canvas, covered, minAlpha }.
      op takes a name, 'strokes', 'fills', 'texts' or 'ink' (anything that puts marks down). canvas defaults to the page
      canvas ('pv'; 'any' for all). covered defaults to false: calls painted over later are left out ('any' keeps them). */
  select(q = {}) {
    const want = q.colour ?? q.color, rgb = want != null ? rgbOf(want) : null, hue = q.hue ? [hsvOf(rgbOf(q.hue[0]))[0], q.hue[1] ?? 18] : null;
    const near = q.near ? [rgbOf(q.near[0]), q.near[1] ?? 70] : null, canvas = q.canvas ?? 'pv', covered = q.covered ?? false, minA = q.minAlpha ?? 0.02;
    const layer = q.layer, isRx = layer instanceof RegExp, text = q.text, txRx = text instanceof RegExp;
    return this.calls.filter(c => {
      if (canvas !== 'any' && c.canvas !== canvas) return false;
      if (covered !== 'any' && !!c.covered !== covered) return false;
      if (q.op) { const o = q.op; if (o === 'strokes' ? !STROKES.has(c.op) : o === 'fills' ? !FILLS.has(c.op) : o === 'texts' ? !TEXTS.has(c.op) : o === 'ink' ? !INK.has(c.op) : c.op !== o) return false; }
      if (layer != null && (isRx ? !layer.test(c.layer) : Array.isArray(layer) ? !layer.includes(c.layer) : c.layer !== layer)) return false;
      // V4 review: a gradient has no single colour; it matches when any of its stops does (a line stroked with a
      // gradient in a voltage's colour is still that voltage's line)
      const cols = c.rgb ? [c.rgb] : (c.stops || []).map(x => { try { return rgbOf(x).slice(0, 3); } catch (e) { return null; } }).filter(Boolean);
      if ((rgb || hue || near) && !cols.length) return false;
      if (rgb && !cols.some(x => sameRgb(x, rgb))) return false;
      if (hue && !cols.some(x => { const [h, s, v] = hsvOf(x), d = Math.min(Math.abs(h - hue[0]), 360 - Math.abs(h - hue[0])); return d < hue[1] && s > 0.45 && v > 0.18; })) return false;
      if (near && !cols.some(x => Math.hypot(x[0] - near[0][0], x[1] - near[0][1], x[2] - near[0][2]) < near[1])) return false;
      if ((rgb || hue || near || q.op === 'ink') && c.a != null && c.a < minA) return false;
      if (text != null && (c.text == null || (txRx ? !text.test(c.text) : c.text !== text))) return false;
      return true;
    });
  }
  count(q) { return this.select(q).length; }
  strokes(q = {}) { return this.select({ ...q, op: 'strokes' }); }
  fills(q = {}) { return this.select({ ...q, op: 'fills' }); }
  /** Strokes that draw a line: at least one lineTo segment in an open subpath. A closed outline, a box or an arc round a
      pin is not one. This is what "a line in a voltage's colour" means in a check. */
  lineStrokes(q = {}) { return this.strokes(q).filter(c => (c.line || 0) > 0).concat(this.ribbons(q)); }
  /** V4 review: a line drawn as a filled ribbon (a long thin polygon of lineTo sides): its outline is about twice its
      length (perimeter / box diagonal <= 2.3, a square pin is 2.83) and it spans 40 px or more. */
  ribbons(q = {}) { return this.fills(q).filter(c => { if (!c.box || !((c.n || 0) >= 3) || !(c.len > 0)) return false; const dg = Math.hypot(c.box[2] - c.box[0], c.box[3] - c.box[1]); return dg >= 40 && c.len / dg <= 2.3; }); }
  texts(q = {}) { return this.select({ ...q, op: q.op || 'fillText' }); }
  /** Line segments stroked (lineTo count and rectangle sides), all paths together. */
  segments(q = {}) { return this.strokes(q).reduce((n, c) => n + (c.n || 0), 0); }
  /** Stroked pieces that cross the canvas rectangle (what can show; arcs count by their pieces). */
  onScreen(q = {}) { return this.strokes(q).reduce((n, c) => n + (c.on || 0), 0); }
  /** An estimate of marked area in CSS px^2: stroke length inside the canvas times width, plus fill areas. Overlaps count twice,
      alpha is ignored: use it to compare "none" with "some", or one height with another, never as a pixel count. */
  ink(q = {}) { return Math.round(this.select({ ...q, op: q.op || 'ink' }).reduce((n, c) => n + (STROKES.has(c.op) ? (c.len || 0) * (c.lw || 1) : FILLS.has(c.op) ? (c.area || 0) : 0), 0)); }
  drew(layer) { return this.select({ layer, op: 'ink' }).length > 0; }
  /** { layer: { calls, strokes, fills, texts, images, segs, on } } for the page canvas. */
  byLayer(q = {}) {
    const out = {};
    for (const c of this.select({ ...q, op: q.op || 'ink' })) {
      const o = out[c.layer] || (out[c.layer] = { calls: 0, strokes: 0, fills: 0, texts: 0, images: 0, segs: 0, on: 0 });
      o.calls++; if (STROKES.has(c.op)) { o.strokes++; o.segs += c.n || 0; o.on += c.on || 0; } else if (FILLS.has(c.op)) o.fills++; else if (TEXTS.has(c.op)) o.texts++; else o.images++;
    }
    return out;
  }
  /** { colour: { strokes, fills, segs, on } }, colours as a browser serialises them. */
  byColour(q = {}) {
    const out = {};
    for (const c of this.select({ ...q, op: q.op || 'ink' })) {
      if (!c.color) continue;
      const o = out[c.color] || (out[c.color] = { strokes: 0, fills: 0, texts: 0, segs: 0, on: 0 });
      if (STROKES.has(c.op)) { o.strokes++; o.segs += c.n || 0; o.on += c.on || 0; } else if (FILLS.has(c.op)) o.fills++; else if (TEXTS.has(c.op)) o.texts++;
    }
    return out;
  }
  /** Labels the core's placer drew this frame (PILOT.labels().drawn): [{ t, group, box, side }]. */
  get labelsDrawn() { return (this.labels && this.labels.drawn) || []; }
  /** Label texts drawn more than once in this frame: { text: [groups] }. */
  duplicateLabels() {
    const by = {};
    for (const l of this.labelsDrawn) (by[l.t] || (by[l.t] = [])).push(l.group);
    return Object.fromEntries(Object.entries(by).filter(([, g]) => g.length > 1));
  }
}

// ---------------------------------------------------------------------------------------------- pages
let active = null;
const orphanRejections = [];
function onRejection(reason) {
  const rec = { kind: 'unhandled rejection', message: String(reason && reason.message || reason), stack: String(reason && reason.stack || reason) };
  (active ? active._rejections : orphanRejections).push(rec);
}
let hooked = false;
const S = {};
for (const [k, src] of Object.entries({ timer: '__headless.nextTimer(__headless.until)', begin: '__headless.beginFrame(__headless.arg)', raf: '__headless.nextRaf()',
  idle0: '__headless.beginIdle()', idle: '__headless.nextIdle()', setTime: '__headless.setTime(__headless.arg)', shot: '__headless.shot()', loaded: '__headless.loaded()' })) S[k] = new vm.Script(src, { filename: 'headless:' + k });
const STANDIN = ['standin.js', 'canvas2d.js', 'window.js', 'page.js'];

export class Page {
  constructor(opts = {}) {
    if (!hooked) { process.on('unhandledRejection', onRejection); hooked = true; }
    const o = this.opts = { width: 390, height: 844, dpr: 1, mobile: true, reducedMotion: true, webdriver: true, images: 'fail', latency: 40, seed: 1, epoch: EPOCH, url: '', storage: {}, ...opts };
    if (o.touch == null) o.touch = !!o.mobile;
    this.theme = path.resolve(o.theme || THEME);
    if (!exists(path.join(this.theme, 'pilot.js'))) throw new Error(`headless: no pilot.js in ${this.theme} (set PILOT_THEME or pass { theme })`);
    this.site = pageScripts(this.theme);
    this.rules = injectRules(this.theme);
    this.siteFiles = new Map(this.rules.files.map(([src, dst]) => ['/' + dst, src]));
    // address: the published page, with the ?ga= override the browser suites use when fixtures are given
    let rest = o.url || '', hash = '';
    const hi = rest.indexOf('#'); if (hi >= 0) { hash = rest.slice(hi); rest = rest.slice(0, hi); }
    if (o.ga != null && !o.mirror && !/[?&]ga=/.test(rest)) rest += (rest.includes('?') ? '&' : '?') + 'ga=/ga/';
    this.url = ORIGIN + '/pilot/index.html' + rest + hash;
    this._bodies = new Map(); this._rejections = []; this._scriptErrors = []; this._allowed = []; this.base = 0; this.k = 0; this.frameNo = 0; this.wall = { load: 0, frames: 0 };
    const storage = {}, session = {};
    for (const [k, v] of Object.entries(o.storage || {})) storage[k] = typeof v === 'string' ? v : JSON.stringify(v);
    for (const [k, v] of Object.entries(o.session || {})) session[k] = typeof v === 'string' ? v : JSON.stringify(v);
    const pageOpts = { width: o.width, height: o.height, dpr: o.dpr, mobile: !!o.mobile, touch: !!o.touch, reducedMotion: !!o.reducedMotion, webdriver: o.webdriver !== false, standalone: !!o.standalone,
      colorScheme: o.colorScheme || 'light', online: o.online !== false, latency: o.latency, seed: o.seed, epoch: o.epoch, url: this.url, origin: ORIGIN, referrer: o.referrer || '',
      storage, session, echo: !!o.echo, confirm: !!o.confirm, rootVars: rootVars(this.theme, this.site.sheets) };
    const t0 = performance.now();
    const ctxOpts = { microtaskMode: 'afterEvaluate', name: 'drone-view-headless' };
    const g = this.g = vm.constants && vm.constants.DONT_CONTEXTIFY ? vm.createContext(vm.constants.DONT_CONTEXTIFY, ctxOpts) : vm.createContext({}, ctxOpts);
    g.URL = URL; g.URLSearchParams = URLSearchParams;
    g.__host = {
      opts: JSON.stringify(pageOpts),
      log: (level, text) => { process.stderr.write(`[page ${level}] ${text}\n`); },
      fetch: (url, method) => JSON.stringify(this._route(url, method)),
      body: (key, binary) => this._body(key, binary),
      image: url => typeof o.images === 'function' ? o.images(url) : o.images,
      script: url => this._lateScript(url),
      utf8: s => Buffer.from(s, 'utf8').toString('latin1'), fromBytes: s => Buffer.from(s, 'latin1').toString('utf8'),
      atob: s => Buffer.from(s, 'base64').toString('latin1'), btoa: s => Buffer.from(s, 'latin1').toString('base64')
    };
    active = this;
    for (const f of STANDIN) compiled(path.join(HERE, f)).runInContext(g);
    this.hl = g.__headless;
    this._run('__headless.buildDocument(' + JSON.stringify(this.site.head) + ')');
    for (const src of [].concat(o.init || [])) this.script(src);   // as a browser test's init script: before any page script
    for (const s of this.site.scripts) {
      this._run('__headless.addScript(' + JSON.stringify(s.src || '') + ', ' + JSON.stringify(s.between) + ')');
      try {
        if (s.inline != null) vm.runInContext(s.inline, g, { filename: 'pilot.html (inline script)' });
        else if (!exists(s.file)) throw new Error('no such file: ' + s.file);
        else compiled(s.file).runInContext(g);
      } catch (e) { this._scriptErrors.push({ kind: 'script ' + (s.src || 'inline'), message: String(e && e.message || e), stack: String(e && e.stack || e) }); }
    }
    S.loaded.runInContext(g);
    this.wall.load = performance.now() - t0;
    if (!o.allowErrors && this._scriptErrors.length) throw new Error('headless: a page script failed to load:\n' + this._scriptErrors.map(e => `  ${e.kind}: ${e.stack}`).join('\n'));
  }

  // a script a page script added after load (B14): a module file of the published site, run in the page; false if not served
  _lateScript(url) {
    const u = new URL(url), m = u.origin === ORIGIN && /^\/pilot\/(pilot-[a-z0-9]+\.js)$/.exec(u.pathname), f = m && path.join(this.theme, m[1]);
    if (!f || !exists(f) || this.opts.lateScripts === false) return false;
    try { compiled(f).runInContext(this.g); } catch (e) { this._scriptErrors.push({ kind: 'script ' + url, message: String(e && e.message || e), stack: String(e && e.stack || e) }); }
    return true;
  }

  // ---- requests: custom routes, then the published site, then the GridAtlas fixtures or mirror; nothing else is answered
  _route(url, method) {
    const o = this.opts, u = new URL(url), bare = u.origin + u.pathname;
    const ok = (read, type, status = 200, latency) => { const key = 'b' + this._bodies.size; this._bodies.set(key, read); return { how: 'ok', status, type, key, latency }; };
    const fileOr404 = (f, type) => exists(f) ? ok(() => f, type) : ok(() => '', 'text/plain', 404);
    const typeOf = f => /\.(geo)?json$|\.webmanifest$/.test(f) ? 'application/json' : /\.js$/.test(f) ? 'text/javascript' : /\.css$/.test(f) ? 'text/css' : /\.html$/.test(f) ? 'text/html' : 'application/octet-stream';
    for (const r of o.routes || []) {
      const hit = typeof r.url === 'string' ? url.includes(r.url) : r.url instanceof RegExp ? r.url.test(url) : typeof r.url === 'function' ? r.url(url) : false;
      if (!hit) continue;
      if (r.never) return { how: 'never' };
      if (r.fail) return { how: 'fail', latency: r.latency };
      if (r.file) return fileOr404(r.file, r.type || typeOf(r.file));
      if (r.dir) { const f = path.join(r.dir, path.basename(u.pathname)); return fileOr404(f, r.type || typeOf(f)); }
      if ('json' in r) return ok(() => ({ text: JSON.stringify(r.json) }), 'application/json', r.status || 200, r.latency);
      return ok(() => ({ text: String(r.text ?? '') }), r.type || 'text/plain', r.status || 200, r.latency);
    }
    if (u.origin === ORIGIN) {
      const p = u.pathname;
      if (p.startsWith('/ga/') && o.ga != null) return this._ga(p.slice(4), ok, fileOr404);
      if (p === '/pilot/' || p === '/pilot/index.html') return ok(() => ({ text: this.site.html }), 'text/html');
      if (this.siteFiles.has(p)) { const f = path.join(this.theme, this.siteFiles.get(p)); return fileOr404(f, typeOf(p)); }
      const m = /^\/pilot\/(pilot-[a-z0-9]+\.(?:js|css))$/.exec(p);
      if (m) return fileOr404(path.join(this.theme, m[1]), typeOf(p));
      if (p === '/theme/play-index.json') return ok(() => ({ text: '{}' }), 'application/json');
      if (p === '/index.html' || p === '/') return ok(() => ({ text: '<!doctype html><title>Explore Code</title>' }), 'text/html');
      return ok(() => ({ text: '' }), 'text/plain', 404);
    }
    if (o.mirror) {
      const mir = typeof o.mirror === 'string' ? { root: o.mirror } : o.mirror, hosts = mir.hosts || ['new', 'raw', 'old'];
      for (const name of hosts) {
        const h = GA_HOSTS[name]; if (!url.startsWith(h)) continue;
        let rest = bare.slice(h.length); if (name === 'raw') rest = rest.replace(/^[^/]+\//, '');   // the ref after /gridatlas/
        if (o.ga != null && rest.startsWith(GA_REL)) return this._ga(rest.slice(GA_REL.length), ok, fileOr404);
        if (mir.root) return fileOr404(path.join(mir.root, rest), typeOf(rest));
        return ok(() => ({ text: '' }), 'text/plain', 404);
      }
    }
    return { how: 'fail' };
  }
  _ga(name, ok, fileOr404) {
    const ga = this.opts.ga;
    if (typeof ga === 'string') return fileOr404(path.join(ga, name), 'application/json');
    if (!(name in ga)) return ok(() => ({ text: '' }), 'text/plain', 404);
    const v = ga[name];
    if (typeof v === 'string' && !v.trimStart().startsWith('{')) return fileOr404(v, 'application/json');   // a path
    return ok(() => ({ text: typeof v === 'string' ? v : JSON.stringify(Array.isArray(v) ? { type: 'FeatureCollection', features: v } : v) }), 'application/json');
  }
  _body(key, binary) {
    const got = this._bodies.get(key)();
    if (typeof got === 'string') { if (got === '') return ''; return binary ? readFile(got, true).toString('latin1') : readFile(got, false); }   // a path
    return binary ? Buffer.from(got.text, 'utf8').toString('latin1') : got.text;
  }

  // ---- running page code. Every call goes through an evaluation so the page's promise jobs run before the next step.
  _run(src) {
    active = this;
    try { return vm.runInContext(src, this.g, { filename: 'headless:eval' }); }
    catch (e) { const err = new Error(String(e && e.message || e)); err.stack = 'in the page: ' + String(e && e.stack || e); throw err; }
  }
  /** Run script text in the page (statements, as a script tag or an init script would). Returns nothing. */
  script(src) { this._run(String(src)); return this; }
  _src(fn) { return typeof fn === 'function' ? '(' + fn.toString() + ')' : '(function () { return (' + String(fn) + '\n); })'; }
  /** Evaluate in the page and return a copy (through JSON). fn: a function (its source is sent; it cannot see test
      variables, so pass them as args) or an expression string. A promise is refused: use wait(). */
  eval(fn, ...args) {
    const out = this._run('__headless.call(' + this._src(fn) + ', ' + JSON.stringify(JSON.stringify(args)) + ')');
    if (out === '__promise__') throw new Error('headless: eval() got a promise; use page.wait(fn) to run frames until it settles');
    return JSON.parse(out);
  }
  /** Evaluate something that returns a promise, then run frames until it settles (at most `frames`, default 1,800).
      A last argument { frames, idle } sets the limit and, with idle, lets that many ms pass between frames with nothing
      drawn, so a scenario that mostly waits costs little. */
  wait(fn, ...args) {
    let frames = 1800, idle = 0;
    const last = args.length ? args[args.length - 1] : null;
    if (last && typeof last === 'object' && !Array.isArray(last) && ('frames' in last || 'idle' in last) && Object.keys(last).every(k => k === 'frames' || k === 'idle')) { args.pop(); if (last.frames) frames = last.frames; idle = last.idle || 0; }
    const out = this._run('__headless.call(' + this._src(fn) + ', ' + JSON.stringify(JSON.stringify(args)) + ', true)');
    if (out !== '__promise__') return JSON.parse(out);
    for (let i = 0; i <= frames; i++) {
      const w = JSON.parse(this._run('JSON.stringify({ done: __headless.waiting.done, error: __headless.waiting.error, stack: __headless.waiting.stack, json: __headless.waiting.json })'));
      if (w.done) { if (w.error != null) { const e = new Error('in the page: ' + w.error); e.stack = 'in the page: ' + (w.stack || w.error); throw e; } return JSON.parse(w.json); }
      if (idle > 0) this.sleep(idle);
      this._frame();
    }
    throw new Error(`headless: the promise did not settle in ${frames} frames (${(this.now / 1000).toFixed(1)} s of page time). ${this.state()}`);
  }
  /** Run frames until cond (function or expression, evaluated in the page) is truthy. Returns the frames it took.
      idle: ms of page time to let pass between frames with nothing drawn (waiting for a load is then cheap). */
  until(cond, { frames = 1800, what = '', idle = 0 } = {}) {
    const src = '!!' + this._src(cond) + '()';
    for (let i = 0; i <= frames; i++) { if (this._run(src)) return i; if (idle > 0) this.sleep(idle); this._frame(); }
    throw new Error(`headless: not true after ${frames} frames (${(this.now / 1000).toFixed(1)} s of page time): ${what || String(cond)}. ${this.state()}`);
  }
  state() {
    let dbg = ''; try { dbg = this._run('window.PILOT && PILOT.debug ? JSON.stringify(PILOT.debug()) : "no PILOT"'); } catch (e) { dbg = 'debug threw: ' + e.message; }
    const p = this.problems();
    return `Page time ${(this.now / 1000).toFixed(2)} s, frame ${this.frameNo}; debug ${dbg}` + (p.length ? `; problems: ${p.map(x => x.message).join(' | ')}` : '');
  }

  // ---- the clock: 60 frames a second, each frame = timers due, animation callbacks, idle callbacks
  get now() { return this.base + this.k * FRAME_MS; }
  _tasks(target) {
    this.hl.until = target; active = this;
    let n = 0; while (S.timer.runInContext(this.g)) if (++n > 200000) throw new Error('headless: more than 200,000 timer callbacks in one step: a timer is re-arming itself without end');
  }
  _frame() {
    const t0 = performance.now(), g = this.g, target = this.base + (this.k + 1) * FRAME_MS;
    this._tasks(target);
    this.k++; this.hl.arg = target; S.begin.runInContext(g);
    while (S.raf.runInContext(g)) { /* one animation callback per evaluation */ }
    S.idle0.runInContext(g); while (S.idle.runInContext(g)) { /* idle callbacks */ }
    this.frameNo++; this.wall.frames += performance.now() - t0;
  }
  /** Run n frames (16.67 ms of page time each). Returns the page, so .shot() can follow. */
  frames(n = 1) { for (let i = 0; i < n; i++) this._frame(); return this; }
  /** Run frames for ms of page time. */
  run(ms) { return this.frames(Math.max(1, Math.round(ms / FRAME_MS))); }
  /** Let ms of page time pass with no frame drawn (a stalled tab): timers fire in order, nothing is painted. Cheap. */
  sleep(ms) { const target = this.now + ms; this._tasks(target); this.hl.arg = target; S.setTime.runInContext(this.g); this.base = target; this.k = 0; return this; }
  /** The record of the last frame drawn: every drawing call with its layer, style and geometry summary. */
  shot() { active = this; return new Shot(JSON.parse(S.shot.runInContext(this.g))); }
  /** One frame and its record. */
  frame() { return this.frames(1).shot(); }
  /** Pretend each frame costs ms of work (the phone budget's governor reads it); 0 = instant frames. */
  work(ms) { this.hl.work = +ms || 0; return this; }
  /** Keep path points in the records ({ pts } on each call), for geometry assertions. Off by default. */
  keepPoints(on = true) { this.hl.keepPoints = !!on; return this; }

  // ---- camera and switches
  /** Put the camera at a point: straight over (lat, lon) at agl metres above ground, heading hdg degrees, pitch radians
      (-1.45 is almost straight down, the core's limit; 0 is level). Uses the core's own instant flight, then runs
      `frames` frames (default 2) so the view is rebuilt. hold: true pins the pose every frame against the core's own
      easing (the tip-down above 30 km, speed, zoom). */
  pose({ lat, lon, agl = 230, hdg = 0, pitch = -1.45, hold = false, frames = 2 } = {}) {
    this.eval((lat, lon, agl, hdg, pitch, hold) => {
      var H = window.__headless;
      if (PILOT.stop) PILOT.stop();
      PILOT.flyTo(lat, lon, { instant: true, alt: agl, dist: 0, hdg: hdg, pitch: pitch, beacon: false, label: 'headless pose', source: 'test' }).catch(function () {});
      if (H.poseOff) { H.poseOff(); H.poseOff = null; }
      if (hold) {
        var c = PILOT.cam, z = c.z, yaw = c.yaw, p = c.pitch, ll = [lat, lon];
        H.poseOff = PILOT.on('frame', function () { var q = PILOT.fromLatLon(ll[0], ll[1]); c.x = q[0]; c.y = q[1]; c.z = z; c.yaw = yaw; c.pitch = p; c.speed = 0; });
      }
      return true;
    }, +lat, +lon, +agl, +hdg, +pitch, !!hold);
    return this.frames(frames);
  }
  /** Switch GRID voltages and substations as the panel's rows do: { 400: true, 132: false, subs: true }. */
  grid(on) { this.eval(on => { var a = PILOT.layer('grid') && PILOT.layer('grid')._api; if (!a) throw new Error('the grid module is not loaded'); Object.keys(on).forEach(function (k) { if (a.on[k] !== !!on[k]) a.setOn(k, !!on[k]); }); return a.on; }, on); return this; }
  cam() { return this.eval(() => PILOT.camLL()); }
  debug() { return this.eval(() => PILOT.debug()); }
  /** Screen position of a ground point in the last frame's view, or null when behind the camera. */
  project(lat, lon, alt = null) { return this.eval((la, lo, al) => { var v = window.__headless.view; if (!v) return null; var p = v.project(la, lo, al); return p ? { x: p.x, y: p.y, d: p.d, inside: p.x >= 0 && p.x <= v.w && p.y >= 0 && p.y <= v.h } : null; }, lat, lon, alt); }

  // ---- input, as a person's (trusted events on the element named; there is no hit-testing without layout)
  click(sel) { this.eval(sel => window.__headless.click(sel), sel); return this; }
  pointer(type, x, y, o = {}) { this.eval((sel, type, x, y, o) => window.__headless.pointer(sel, type, x, y, o), o.on || '#pv', type, x, y, o); return this; }
  /** A short press on the view at (x, y) in CSS pixels: what a tap on the map is. */
  tap(x, y) { this.pointer('pointerdown', x, y); this.sleep(60); this.pointer('pointerup', x, y); return this; }
  key(key, o = {}) { this.eval((k, o) => { window.__headless.key('keydown', k, o); window.__headless.key('keyup', k, o); return true; }, key, o); return this; }
  keyDown(key, o = {}) { this.eval((k, o) => window.__headless.key('keydown', k, o), key, o); return this; }
  keyUp(key, o = {}) { this.eval((k, o) => window.__headless.key('keyup', k, o), key, o); return this; }
  wheel(x, y, dy, o = {}) { this.eval((x, y, dy, o) => window.__headless.wheel('#pv', x, y, dy, o), x, y, dy, o); return this; }
  type(sel, text) { this.eval((s, t) => { window.__headless.type(s, t); return true; }, sel, text); return this; }
  /** Declare where an element is, [x, y, width, height] in CSS pixels: layout is not computed here. */
  rect(sel, box) { this.eval((s, b) => { window.__headless.rects.push({ sel: s, box: b }); return true; }, sel, box); return this; }
  resize(width, height, dpr) { this.eval((w, h, d) => { window.__headless.resize(w, h, d); return true; }, width, height, dpr || null); return this; }

  // ---- what went wrong, what was asked for
  /** Uncaught errors, console.error lines and promise rejections nobody handled: what a Playwright suite collects as
      page errors. Rejections reach node a tick late, so `await page.done()` before the last check. */
  errors() {
    const c = JSON.parse(this._run('JSON.stringify({ e: __headless.errors, c: __headless.console.filter(function (x) { return x.level === "error"; }) })'));
    return [...this._scriptErrors, ...c.e.map(e => ({ kind: e.kind, message: e.message, stack: e.stack })), ...c.c.map(x => ({ kind: 'console.error', message: x.text, stack: x.text })), ...this._rejections];
  }
  /** console.warn lines. The core reports an exception it swallowed (a layer's draw, a listener) as "PILOT <where>: <message>". */
  warnings() { return JSON.parse(this._run('JSON.stringify(__headless.console.filter(function (x) { return x.level === "warn"; }).map(function (x) { return x.text; }))')); }
  /** errors() plus what the core reported as "PILOT ..." among the warnings (an exception it swallowed; since B08 a
      layer with no group, an event nobody declared). A clean run has none. */
  problems() { return [...this.errors(), ...this.warnings().filter(w => /^PILOT /.test(w) && !this._allowed.some(a => a.rx.test(w))).map(w => ({ kind: 'swallowed by the core', message: w, stack: w }))]; }
  /** A core warning the test's own instrument causes (say a probe layer it adds), so problems() leaves it out. Name it
      exactly and say why; allowed() lists the ones that were seen, so a test can report them. Never use it for the page's own. */
  allow(rx, why) { this._allowed.push({ rx: rx instanceof RegExp ? rx : new RegExp(String(rx).replace(/[.*+?^${}()|[\]\\]/g, '\\$&')), why: why || '' }); return this; }
  allowed() { const w = this.warnings(); return this._allowed.map(a => ({ why: a.why, seen: w.filter(x => a.rx.test(x)) })).filter(a => a.seen.length); }
  console() { return JSON.parse(this._run('JSON.stringify(__headless.console)')); }
  /** Every request the page made: [{ url, kind: 'fetch' | 'img', t, outcome: 'ok' | 'fail' | 'never' | 'aborted', status }]. */
  requests(filter) { const r = JSON.parse(this._run('JSON.stringify(__headless.requests)')); return filter ? r.filter(x => filter instanceof RegExp ? filter.test(x.url) : x.url.includes(filter)) : r; }
  /** Stand-in features the page used that are only stubs here: { name: times }. Read it before trusting a result. */
  stubs() { return JSON.parse(this._run('JSON.stringify(__headless.stubs)')); }
  navigations() { return JSON.parse(this._run('JSON.stringify(__headless.navigations)')); }
  storage() { return JSON.parse(this._run('JSON.stringify(__headless.storageDump())')); }
  /** Let node deliver promise rejections nobody handled, then return problems(). Call it last, with await. */
  async done() { active = this; await new Promise(r => setImmediate(r)); await new Promise(r => setImmediate(r)); return this.problems(); }
}
export function openPage(opts) { return new Page(opts); }

/** A GeoJSON line feature for fixtures: coords are [lat, lon] pairs; kv in kV. */
export function lineFeature(name, kv, coords, tags = {}) {
  return { type: 'Feature', geometry: { type: 'LineString', coordinates: coords.map(([la, lo]) => [lo, la]) }, properties: { name, voltage: String(kv * 1000), ...tags } };
}
/** A GeoJSON substation point for fixtures; kv 0 or null = voltage not mapped. */
export function subFeature(name, kv, lat, lon, tags = {}) {
  return { type: 'Feature', geometry: { type: 'Point', coordinates: [lon, lat] }, properties: { name, voltage: kv ? String(kv * 1000) : '', ...tags } };
}
/** Fixture set with every GridAtlas file present (missing ones empty), as the browser suites build theirs. */
export function fixtures(parts = {}) {
  const out = {};
  for (const f of GA_FILES) out[f] = { type: 'FeatureCollection', features: parts[f] || [] };
  return out;
}
