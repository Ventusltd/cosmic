// The harness checks itself: the page it builds, its stand-in, its recorder and its clock. No Drone View rule is tested
// here; this is what the ported tests stand on. Run: node tools/explore/theme/headless/test_selfcheck.mjs
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { openPage, pageScripts, injectRules, rootVars, THEME, FRAME_MS } from './pilot-headless.mjs';
import { suite, assert } from './check.mjs';

const t = suite('self-check');

// ---------------------------------------------------------------- the page: the same files, in the same order
t.ok("inject.py's tables were read from its source (module order and site files)", () => { const r = injectRules(); assert.ok(r.parsed, 'neither form of the module list was found in inject.py (a literal tuple; or, since B08, _pilot_module_order reading pilot.html)'); assert.ok(r.order.includes('grid') && r.files.some(f => f[1] === 'pilot/places.json')); return `${r.order.length} modules in order (from ${r.from}), ${r.files.length} site files`; });
const mine = pageScripts().scripts.map(s => s.src);
t.ok('pilot.js first, then the shared navigate core, then the modules; every file exists', () => { assert.equal(mine[0], 'pilot.js'); assert.equal(mine[1], 'gridnav-core.js'); for (const s of pageScripts().scripts) assert.ok(fs.existsSync(s.file), s.file); return mine.length + ' scripts'; });
let py = null;
try { py = JSON.parse(execFileSync('python3', ['-c', `
import importlib.util, json, re, sys
spec = importlib.util.spec_from_file_location('inject_selfcheck', sys.argv[1] + '/inject.py'); inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
html = inj.pilot_module_html(open(sys.argv[1] + '/pilot.html', encoding='utf-8').read(), inj.HERE)
print(json.dumps([s.split('?')[0] for s in re.findall(r'<script[^>]*src="([^"]+)"', html)]))`, THEME], { stdio: ['ignore', 'pipe', 'pipe'] }).toString()); } catch (e) { py = null; }
if (py) t.ok("the script order equals inject.py's own output for this tree", () => assert.deepEqual(mine, py));
else t.skip("python3 could not run inject.py here: the script order was not compared with inject.py's output");
t.ok(':root custom properties come from the page style sheets', () => { const v = rootVars(); assert.equal(v['--ga-fs-label'], '12px'); assert.match(v['--ga-mono'], /monospace/); assert.equal(v['--acc'], v['--ga-cyan']); return Object.keys(v).length + ' properties'; });

const page = openPage({ url: '?offline=1' });
t.ok('every module the page tags registered itself, with no script error', () => { const m = page.eval(() => PILOT.modules().map(x => x.name)); assert.equal(m.length, mine.length - 2); return m.length + ' modules'; });

// ---------------------------------------------------------------- the stand-in DOM
t.ok('markup in, markup out; selectors; classes; data attributes', () => assert.deepEqual(page.eval(() => {
  const d = document.createElement('div'); document.body.appendChild(d);
  d.innerHTML = '<ul class="a b"><li data-k="1" hidden>one &amp; <b>two</b><li data-k="2" class="x">three</ul><p id="hl-p">p<input type="checkbox" id="hl-c"></p>';
  const out = { html: d.innerHTML, li: d.querySelectorAll('ul > li').length, second: d.querySelector('li:not([hidden])').textContent, attr: d.querySelector('[data-k="2"].x') === d.querySelectorAll('li')[1],
    byId: document.getElementById('hl-p') === d.querySelector('p'), closest: d.querySelector('b').closest('ul.a').className, data: d.querySelector('li').dataset.k, nth: d.querySelector('li:nth-child(2)').getAttribute('data-k'),
    list: d.querySelectorAll('b, input, .nope').length, sibling: d.querySelector('ul + p') === d.querySelector('p'), contains: d.contains(d.querySelector('b')) };
  const ul = d.querySelector('ul'); ul.classList.toggle('b'); ul.classList.add('c'); out.cls = ul.className;
  d.remove(); out.gone = document.getElementById('hl-p'); return out;
}), { html: '<ul class="a b"><li data-k="1" hidden="">one &amp; <b>two</b></li><li data-k="2" class="x">three</li></ul><p id="hl-p">p<input type="checkbox" id="hl-c"></p>', li: 2, second: 'three', attr: true, byId: true,
      closest: 'a b', data: '1', nth: '2', list: 2, sibling: true, contains: true, cls: 'a c', gone: null }));
t.ok('events: capture, target, bubble; stopPropagation; a click toggles a checkbox and can be prevented', () => assert.deepEqual(page.eval(() => {
  const d = document.createElement('div'), b = document.createElement('button'), c = document.createElement('input'); c.type = 'checkbox'; d.appendChild(b); d.appendChild(c); document.body.appendChild(d);
  const log = []; window.addEventListener('hl-x', () => log.push('window'));
  d.addEventListener('hl-x', () => log.push('capture'), true); d.addEventListener('hl-x', e => { log.push('bubble'); }); b.addEventListener('hl-x', () => log.push('target'));
  b.dispatchEvent(new CustomEvent('hl-x', { bubbles: true, detail: 1 }));
  d.addEventListener('click', e => { if (e.target === b) { log.push('click'); e.stopPropagation(); } }); document.addEventListener('click', e => { if (e.target === b) log.push('leaked'); });
  b.click(); c.click(); const on = c.checked; c.addEventListener('click', e => e.preventDefault()); c.click();
  d.remove(); return { log, on, still: c.checked };
}), { log: ['capture', 'target', 'bubble', 'window', 'click'], on: true, still: true }));
t.ok('an unsupported selector throws, it does not quietly match nothing', () => assert.throws(() => page.eval(() => document.querySelector('a:nth-of-type(2)')), /selector not supported/));
t.ok('storage, location and history: the hash changes without leaving the page; a real navigation is only recorded', () => assert.deepEqual(page.eval(() => {
  localStorage.setItem('hl', '1'); const before = location.pathname; history.replaceState(null, '', location.pathname + location.search + '#at=1,2'); location.assign('https://example.org/x');
  return { v: localStorage.getItem('hl'), path: before, hash: location.hash, same: location.pathname === before };
}), { v: '1', path: '/pilot/index.html', hash: '#at=1,2', same: true }));
t.ok('the navigation was recorded, not followed', () => assert.deepEqual(page.navigations().map(n => n.url), ['https://example.org/x']));

// ---------------------------------------------------------------- the recording context
const drawn = page.eval(() => {
  const H = window.__headless, c = document.createElement('canvas'); c.width = 200; c.height = 100; const g = c.getContext('2d'), at = H.calls.length;
  g.strokeStyle = '#0054FF'; g.lineWidth = 2; g.beginPath(); g.moveTo(10, 10); g.lineTo(60, 10); g.lineTo(60, 50); g.lineTo(260, 50); g.stroke();
  g.strokeStyle = 'rgba(0,0,0,0.55)'; const kept = g.strokeStyle; g.strokeStyle = 'no such colour'; const still = g.strokeStyle;
  g.save(); g.setTransform(2, 0, 0, 2, 0, 0); g.globalAlpha = 0.5; g.fillStyle = 'rgb(1,2,3)'; g.beginPath(); g.rect(5, 5, 10, 10); g.fill(); g.restore();
  const p = new Path2D(); p.moveTo(0, 0); p.lineTo(-50, -50); g.stroke(p);
  g.font = '600 12px ui-monospace, Menlo, monospace'; const w = g.measureText('Shorts Gardens Substation').width; g.fillStyle = '#fff'; g.fillText('label', 20, 30);
  g.fillStyle = '#020507'; g.fillRect(0, 0, 200, 100);
  return { kept, still, w, alphaAfterRestore: g.globalAlpha, calls: H.calls.slice(at).map(x => ({ op: x.op, color: x.color, a: x.a, lw: x.lw, n: x.n, on: x.on, len: x.len, box: x.box, area: x.area, text: x.text, full: x.full, canvas: x.canvas.slice(0, 3) })) };
});
t.ok('colours read back as a browser writes them; an invalid colour is ignored', () => { assert.equal(drawn.kept, 'rgba(0, 0, 0, 0.55)'); assert.equal(drawn.still, 'rgba(0, 0, 0, 0.55)'); assert.equal(drawn.calls[0].color, '#0054ff'); assert.equal(drawn.calls[1].color, '#010203'); });
t.ok('alpha reads back as the 8-bit value a browser keeps: two decimals when they name it, else three (25 alphas of the browser run, 2026-12-06)', () => assert.deepEqual(page.eval(() => {
  const g = document.createElement('canvas').getContext('2d'), out = {};
  for (const a of ['0.0985', '0.043', '0.07', '0.255', '0.333333', '0.5', '0.699', '0.014', '0.999', '0.001']) { g.fillStyle = 'rgba(156,219,255,' + a + ')'; out[a] = /, ([\d.]+)\)$/.exec(g.fillStyle)[1]; }
  return out;
}), { '0.0985': '0.098', '0.043': '0.043', '0.07': '0.07', '0.255': '0.255', '0.333333': '0.333', '0.5': '0.5', '0.699': '0.698', '0.014': '0.016', '0.999': '1', '0.001': '0' }));
t.ok('a stroke of three segments: counted, clipped to the canvas, measured', () => { const s = drawn.calls[0]; assert.deepEqual([s.op, s.n, s.on, s.len, s.lw], ['stroke', 3, 3, 50 + 40 + 140, 2]); assert.deepEqual(s.box, [10, 10, 260, 50]); });
t.ok('a fill under a transform and an alpha: device coordinates, effective alpha, area; save and restore', () => { const f = drawn.calls[1]; assert.deepEqual([f.op, f.a, f.n, f.area], ['fill', 0.5, 4, 400]); assert.deepEqual(f.box, [10, 10, 30, 30]); assert.equal(drawn.alphaAfterRestore, 1); });
t.ok('a Path2D stroke off the canvas has segments but none on screen', () => { const s = drawn.calls[2]; assert.deepEqual([s.op, s.n, s.on, s.len], ['stroke', 1, 0, 0]); });
t.ok('text is recorded with its place; a monospace label is 0.6 em a character', () => { assert.equal(drawn.w, 25 * 12 * 0.6); assert.deepEqual([drawn.calls[3].op, drawn.calls[3].text], ['fillText', 'label']); });
t.ok('a fill of the whole canvas is marked as covering it', () => assert.equal(drawn.calls[4].full, true));

// ---------------------------------------------------------------- the clock
t.ok('a line stroked with a gradient is found through its stops, and a long thin filled shape counts as a line; a square pin does not (V4 review)', () => {
  page.eval(() => { const g = document.getElementById('pv').getContext('2d'), gr = g.createLinearGradient(0, 0, 200, 0); gr.addColorStop(0, '#0054ff'); gr.addColorStop(1, 'rgba(0,84,255,0.2)');
    window.__hlDraw = () => { g.strokeStyle = gr; g.lineWidth = 2; g.beginPath(); g.moveTo(10, 300); g.lineTo(200, 320); g.stroke();
      g.fillStyle = '#ff0000'; g.beginPath(); g.moveTo(10, 400); g.lineTo(210, 420); g.lineTo(210, 423); g.lineTo(10, 403); g.closePath(); g.fill();
      g.fillStyle = '#00cc00'; g.beginPath(); g.moveTo(50, 500); g.lineTo(62, 500); g.lineTo(62, 512); g.lineTo(50, 512); g.closePath(); g.fill(); };
    PILOT.addLayer({ id: 'hl-v4', title: 'self-check', order: 9998, group: 'ui', visible: true, draw: window.__hlDraw }); return true; });
  page.until(() => PILOT.debug().ready, { what: 'the places file' }); const s = page.frames(3).shot(), n = c => s.lineStrokes({ hue: [c, 18], layer: 'hl-v4' }).length;
  page.eval(() => { PILOT.removeLayer('hl-v4'); return true; });
  assert.deepEqual([n('#0054ff'), n('#ff0000'), n('#00cc00')], [1, 1, 0]);
});
t.ok('timers fire in time order, an animation frame once a frame, on a clock that only the test moves', () => {
  page.script(`window.__hlLog = []; setTimeout(() => __hlLog.push(['t30', performance.now()]), 30); setTimeout(() => __hlLog.push(['t5', performance.now()]), 5);
    requestAnimationFrame(t => __hlLog.push(['raf', t])); Promise.resolve().then(() => __hlLog.push(['micro', performance.now()]));`);
  const t0 = page.now, d0 = page.eval(() => Date.now());
  assert.deepEqual(page.eval(() => window.__hlLog.map(x => x[0])), ['micro']);
  page.frames(2);
  const log = page.eval(() => window.__hlLog);
  assert.deepEqual(log.map(x => x[0]), ['micro', 't5', 'raf', 't30']);
  assert.ok(Math.abs(log[1][1] - (t0 + 5)) < 1e-6 && Math.abs(log[2][1] - (t0 + FRAME_MS)) < 1e-6 && Math.abs(log[3][1] - (t0 + 30)) < 1e-6, JSON.stringify(log));
  const d1 = page.eval(() => Date.now()); assert.ok(Number.isInteger(d1) && Math.abs(d1 - d0 - 2 * FRAME_MS) <= 1, `${d1 - d0} ms`);
});
t.ok('sleep lets time pass with no frame drawn', () => { const f = page.eval(() => PILOT.debug().fps), n = page.frameNo; page.sleep(5000); assert.equal(page.frameNo, n); assert.equal(typeof f, 'number'); });
t.ok('a request nothing routes fails and is logged; nothing leaves this machine', () => {
  const r = page.wait(() => fetch('https://example.org/data.json').then(() => 'answered', e => 'failed: ' + e.message)); assert.equal(r, 'failed: Failed to fetch');
  assert.deepEqual(page.requests('example.org').map(x => x.outcome), ['fail']);
});
t.ok("a promise rejection nobody handles is reported as a page error, as a browser suite's pageerror", async () => {});
page.script('Promise.reject(new Error("hl: nobody handled this"))');
const bad = await page.done();
t.ok('...and done() returned it', () => { assert.deepEqual(bad.map(b => b.message), ['hl: nobody handled this']); page._rejections.length = 0; });
t.ok("a core warning is a problem unless the test names it as its own instrument's; an allowed one is still listed", () => {
  page.eval(() => { console.warn('PILOT layer hl-probe group: no group (grid | data | ground | ui)'); console.warn('PILOT layer grid draw: Error: hl'); return true; });
  assert.deepEqual(page.problems().map(b => b.message), ['PILOT layer hl-probe group: no group (grid | data | ground | ui)', 'PILOT layer grid draw: Error: hl']);
  page.allow(/^PILOT layer hl-probe group: /, 'the probe layer of this check');
  assert.deepEqual(page.problems().map(b => b.message), ['PILOT layer grid draw: Error: hl']);
  assert.deepEqual(page.allowed(), [{ why: 'the probe layer of this check', seen: ['PILOT layer hl-probe group: no group (grid | data | ground | ui)'] }]);
  page.allow('PILOT layer grid draw: Error: hl', 'made by this check'); assert.deepEqual(page.problems(), []);
});

// ---------------------------------------------------------------- the same run twice gives the same record
const run = () => { const p = openPage({ url: '?offline=1', reducedMotion: false }); p.frames(120); const s = p.shot(); return { p, json: JSON.stringify({ calls: s.calls, cam: s.cam, labels: s.labels }) }; };
const a = run(), b = run();
t.ok('two runs of 120 frames with the start flight under way give byte-identical records (fixed clock, seeded random)', () => { assert.equal(a.json, b.json); return `${JSON.parse(a.json).calls.length} calls, ${a.json.length} bytes`; });
t.ok('stubs in use are listed, so a test can see what it leaned on', () => { const s = page.stubs(); assert.ok(Object.keys(s).some(k => /ResizeObserver/.test(k)), JSON.stringify(s)); return Object.keys(s).join('; '); });

await t.done(page, a.p, b.p);
