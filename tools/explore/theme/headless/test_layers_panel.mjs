// TF15 (owner addendum 62): Drone View's "Layers and ground views" section in the GRID sheet (pilot-layers.js), the way
// GridAtlas's Grid panel lists its layers and basemaps (Neural school/GA-LAYERS.md). Checks:
//   rows       one row per layer and per ground view, in ENGINE-1's catalogue order and ids (grid-engine.mjs 0.1.2),
//              with TF20's attributes: data-p-layer / data-p-ground-view, data-p-ground, data-p-state;
//   unloaded   a switched-off file reads "off · not loaded (size)", never a count of 0 (unloaded-layer-reported-as-unloaded);
//   switch     a tap on a row switches the original module (pilot-grid.js on[k], pilot-view.js view) and the row follows
//              it through loading to on with its count; a file that fails reads "could not load", with Retry;
//   grounds    each ground row says what the ground is made of (TF20's words); slate and the navigator switch come with
//              TF1's PILOT.groundViews() and say "not in this release" until then; LiDAR follows arrival, no switch;
//   engine     with PILOT.engine (catalogue, set) the same rows read the engine and taps go to engine.set (carry-over);
//   kept       nothing existing is moved, hidden or reworded: every other sheet section, GRID's own rows and the VIEW
//              radio ([data-p-view]) are the same before and after.
// Run: node tools/explore/theme/headless/test_layers_panel.mjs   (PILOT_THEME=<tree>/tools/explore/theme)
// Lane TF15. Apache-2.0. Grid data: OpenStreetMap contributors (ODbL) via GridAtlas atlas-v9.
import fs from 'node:fs';
import path from 'node:path';
import { execSync } from 'node:child_process';
import { openPage, gaData } from './pilot-headless.mjs';
import { suite, assert } from './check.mjs';

const THEME = process.env.PILOT_THEME ? path.resolve(process.env.PILOT_THEME) : path.resolve(path.dirname(new URL(import.meta.url).pathname), '..');
const MODULE = path.join(THEME, 'pilot-layers.js');
const t = suite('layers and ground views (GRID sheet)');
t.ok('pilot-layers.js is in this tree', () => assert.ok(fs.existsSync(MODULE), 'no pilot-layers.js'));

// TF20's checks (pkg/TF20-2 headless/model_words.mjs) when that file is in the tree; else the same two rules, copied.
let checkGroundView, checkLayerRow;
try { ({ checkGroundView, checkLayerRow } = await import('./model_words.mjs')); } catch (e) {
  const GROUND = /terrain model \(not LiDAR\)|procedural|measured \((EA|Environment Agency) LiDAR|no heights|flat map/;
  const ST = { loading: /\bloading\b/i, off: /\boff\b/i, notLoaded: /\bnot loaded\b/i, failed: /could not load/i };
  checkGroundView = s => (GROUND.test(s) ? [] : ['does not say what the ground is']).concat(/\bmeasured\b/.test(s) && /LiDAR/.test(s) && !/\b(19|20)\d\d\b|survey year not stated/.test(s) ? ['LiDAR without its survey year'] : []);
  checkLayerRow = (s, st) => (st && st !== 'on' && ST[st] && !ST[st].test(s) ? [`${st} not said`] : []).concat(/(^|[^\d.,])0 (sections?|sites?|lines?|projects?|pylons?)\b/i.test(s) ? ['a count of 0'] : []);
}
const DS = { on: 'on', loading: 'loading', off: 'off', 'not-loaded': 'notLoaded', failed: 'failed' };
const OFF = { 'p-grid-on': { 400: false, 275: false, 132: false, 66: false, subs: false } };
const GA = gaData();
const ENGINE_IDS = { grounds: ['sat', 'navigator', 'highway', 'map', 'slate', 'lidar'],
  layers: ['grid:400', 'grid:275', 'grid:132', 'grid:66', 'pylons', 'grid:subs', 'repd', 'flow', 'labels', 'meshes', 'dated'] };

const tagged = () => { const h = fs.readFileSync(path.join(THEME, 'pilot.html'), 'utf8'); return h.includes('src="pilot-layers.js"') || h.includes('content="pilot-layers.js'); };
// what the page shows apart from this module: every other sheet section with its rows' words, GRID's own rows, VIEW's radio
const KEPT = () => {
  const home = document.querySelector('.p-sheet-home');
  const secs = Array.from(home ? home.querySelectorAll('[data-p-sheet-cat]') : []).filter(s => !s.hasAttribute('data-p-layers'));
  return { sections: secs.map(s => s.getAttribute('data-p-sheet-cat') + ':' + (s.getAttribute('aria-labelledby') || s.className)),
    views: Array.from(document.querySelectorAll('[data-p-view]')).map(b => b.getAttribute('data-p-view') + '=' + (b.textContent || '').trim()),
    gridRows: Array.from(document.querySelectorAll('[data-p-grid-on]')).map(b => b.getAttribute('data-p-grid-on') + '=' + (b.textContent || '').trim()) };
};
const ROWS = () => Array.from(document.querySelectorAll('[data-p-layers] [data-p-layer], [data-p-layers] [data-p-ground-view]')).map(b => ({
  layer: b.getAttribute('data-p-layer'), ground: b.getAttribute('data-p-ground-view'), kind: b.getAttribute('data-p-ground'),
  state: b.getAttribute('data-p-state'), checked: b.getAttribute('aria-checked'), disabled: b.getAttribute('aria-disabled') === 'true',
  text: (b.textContent || '').replace(/\s+/g, ' ').trim(), label: b.getAttribute('aria-label') || '' }));

function open(opts = {}) {
  const page = openPage({ theme: THEME, storage: OFF, ga: GA, ...opts });
  page.until(() => window.PILOT && PILOT.debug().ready && !PILOT.debug().flight, { what: 'the page' });
  page.run(400);
  const before = page.eval(KEPT);
  if (fs.existsSync(MODULE) && !page.eval(() => !!PILOT.layersPanel)) page.script(fs.readFileSync(MODULE, 'utf8'));   // the pilot.html hunk is WP01's
  page.eval(() => { PILOT.openPanel('menu'); return 1; }); page.run(1200);
  return { page, before };
}
const row = (rows, id) => rows.find(r => r.layer === id || r.ground === id);

if (fs.existsSync(MODULE)) {
  if (!tagged()) t.note('pilot-layers.js is not named in this tree\'s pilot.html (the hunk is for WP01): loaded by the test after the page');
  // ---------------------------------------------------------------- rows, unloaded, kept
  const { page: a, before } = open();
  let rows = a.eval(ROWS);
  t.ok('one row per layer, in the engine\'s order and ids', () => assert.deepEqual(rows.filter(r => r.layer).map(r => r.layer), ENGINE_IDS.layers));
  t.ok('one row per ground view, in the engine\'s order and ids', () => assert.deepEqual(rows.filter(r => r.ground).map(r => r.ground), ENGINE_IDS.grounds));
  t.ok('every row carries data-p-state from TF20\'s contract (on, loading, off, not-loaded, failed)', () => rows.forEach(r => assert.ok(/^(on|loading|off|not-loaded|failed)$/.test(r.state), JSON.stringify(r))));
  t.ok('a switched-off file reads off and not loaded, with its size, never 0', () => {
    for (const k of ['400', '275', '132', '66', 'subs']) {
      const r = row(rows, 'grid:' + k); assert.equal(r.state, 'off', k); assert.equal(r.checked, 'false', k);
      assert.match(r.text, /\boff · not loaded \(\d+(\.\d)? MB\)/, r.text); assert.deepEqual(checkLayerRow(r.text, 'notLoaded'), [], r.text);
    }
  });
  t.ok('no row anywhere shows a count of 0', () => rows.forEach(r => assert.ok(!/(^|[^\d.,])0 (sections?|sites?|lines?|projects?|pylons?|tiles?)\b/.test(r.text), r.text)));
  t.ok('each row says its state in words (TF20)', () => rows.filter(r => r.layer && r.state !== 'on').forEach(r => assert.deepEqual(checkLayerRow(r.text, DS[r.state]), [], r.text)));
  t.ok('each ground row says what the ground is made of (TF20)', () => rows.filter(r => r.ground).forEach(r => assert.deepEqual(checkGroundView(r.text), [], r.text)));
  t.ok('ground kinds: terrain model, procedural, flat, measured', () => assert.deepEqual(rows.filter(r => r.ground).map(r => r.ground + ':' + r.kind),
    ['sat:terrain-model', 'navigator:procedural', 'highway:procedural', 'map:flat', 'slate:procedural', 'lidar:measured']));
  // in the Satellite view the ground in force is the photographs, or, while imagery is offline (the credit line says so;
  // the harness refuses imagery), the stylised grid: exactly one of the two rows is on, never both
  const offline = a.eval(() => /Imagery offline/.test((document.getElementById('credit') || {}).textContent || ''));
  const native = a.eval(() => typeof PILOT.groundViews === 'function');   // TF1's ground entries are in this tree's core
  t.ok('at start one ground is in force: Satellite, or the navigator while imagery is offline', () => {
    assert.equal(row(rows, 'sat').checked, offline ? 'false' : 'true'); assert.equal(row(rows, 'navigator').checked, offline ? 'true' : 'false');
    if (offline) assert.match(row(rows, 'sat').text, /imagery offline: the stylised grid stands in|\boff\b/, row(rows, 'sat').text);
    assert.equal(row(rows, 'highway').checked, 'false'); assert.equal(row(rows, 'map').checked, 'false');
  });
  // TF20's LAYER_WORDS (pkg/TF20-4 f559698): a model layer's row says how its things are placed and drawn
  t.ok('the pylons row says estimated positions, procedural shape and sag (TF20)', () => assert.ok(row(rows, 'pylons').text.includes('Pylons: estimated positions (mapped points of the line); shape and sag procedural (by voltage class)'), row(rows, 'pylons').text));
  t.ok('the substations row says mapped points and outlines, procedural columns (TF20)', () => assert.ok(row(rows, 'grid:subs').text.includes('Substations: mapped points and outlines (OpenStreetMap); columns by voltage class (procedural)'), row(rows, 'grid:subs').text));
  t.ok('labels, meshes and dated views have no switch here, and say so', () => {
    assert.ok(row(rows, 'labels').disabled && /no switch of their own yet/.test(row(rows, 'labels').text));
    for (const id of ['meshes', 'dated']) assert.ok(row(rows, id).disabled && row(rows, id).state === 'not-loaded' && /not loaded · not in this release/.test(row(rows, id).text), id + ': ' + row(rows, id).text);
  });
  t.ok('flow, switched on but not drawn, says "off here" and why (coordinator\'s words)', () => {
    const r = row(rows, 'flow');
    if (a.eval(() => PILOT.darkfx && PILOT.darkfx.status().on && !PILOT.darkfx.status().active)) assert.match(r.text, /off here · its switch is on; drawn only with the dark grid \(VIEW\)/, r.text);
    else assert.ok(/^(on|off)$/.test(r.state), r.text);
  });
  t.ok('the section lives in the GRID category, after GRID\'s own section', () => assert.deepEqual(a.eval(() => {
    const s = document.querySelector('[data-p-layers]'), prev = s && s.previousElementSibling;
    return [s && s.getAttribute('data-p-sheet-cat'), prev && prev.getAttribute('aria-labelledby')];
  }), ['grid', 'p-sheet-h-layers']));
  t.ok('nothing existing moved, hidden or reworded (other sections, GRID rows, the VIEW radio)', () => assert.deepEqual(a.eval(KEPT), before));
  t.ok('rows are the sheet\'s own row and switch (no new style)', () => assert.ok(a.eval(() => Array.from(document.querySelectorAll('[data-p-layers] [data-p-layer]')).every(b => b.classList.contains('p-sheet-row') && b.classList.contains('p-sheet-sw')))));

  // ---------------------------------------------------------------- a tap switches the original
  a.click('[data-p-layer="grid:132"]'); a.run(50);
  t.ok('a tap on 132 kV switches pilot-grid.js\'s own switch', () => assert.equal(a.eval(() => PILOT.layer('grid')._api.on['132']), true));
  t.ok('and GRID\'s own row follows (one implementation)', () => assert.equal(a.eval(() => document.querySelector('[data-p-grid-on="132"]').getAttribute('aria-checked')), 'true'));
  a.until(() => PILOT.layer('grid')._api.state['132'].state === 'ready', { what: '132 kV file', idle: 200 }); a.run(1200);
  rows = a.eval(ROWS);
  t.ok('loaded: on, with its count of sections', () => { const r = row(rows, 'grid:132'); assert.equal(r.state, 'on'); assert.equal(r.checked, 'true'); assert.match(r.text, /\bon · [\d,]+ sections\b/, r.text); });
  t.ok('the pylons row now answers for a switched-on line', () => assert.ok(/^(on|not-loaded|off)$/.test(row(rows, 'pylons').state)));
  a.click('[data-p-layer="grid:132"]'); a.run(400);
  t.ok('a second tap switches it off: loaded, not drawn', () => { const r = row(a.eval(ROWS), 'grid:132'); assert.equal(r.state, 'off'); assert.match(r.text, /loaded, not drawn/); assert.equal(a.eval(() => PILOT.layer('grid')._api.on['132']), false); });
  // grounds through the VIEW control's own implementation
  a.click('[data-p-ground-view="highway"]'); a.run(600);
  rows = a.eval(ROWS);
  t.ok('a tap on Grid Highway sets pilot-view.js\'s view', () => assert.equal(a.eval(() => PILOT.view.get()), 'highway'));
  t.ok('and the ground rows follow: Grid Highway on, Satellite off', () => { assert.equal(row(rows, 'highway').checked, 'true'); assert.equal(row(rows, 'sat').checked, 'false'); });
  t.ok('the VIEW radio shows the same view', () => assert.ok(a.eval(() => { const b = document.querySelector('[data-p-view="highway"]'); return !b || b.getAttribute('aria-checked') === 'true' || b.getAttribute('aria-pressed') === 'true' || b.classList.contains('on') || b.checked === true; })));
  a.click('[data-p-ground-view="sat"]'); a.run(600);
  t.ok('and back to Satellite', () => assert.equal(a.eval(() => PILOT.view.get()), 'sat'));
  rows = a.eval(ROWS);
  if (!native) t.ok('without TF1\'s ground entries: slate is not in this release, the navigator says how it shows today', () => {
    assert.equal(row(rows, 'slate').state, 'not-loaded'); assert.ok(row(rows, 'slate').disabled); assert.match(row(rows, 'slate').text, /not in this release/);
    assert.match(row(rows, 'navigator').text, offline ? /while imagery is offline/ : /when imagery is offline/);
  });
  else t.ok('with TF1\'s ground entries in the core: slate is a switch, off by default (the stylised grid stays the default)', () => {
    assert.equal(row(rows, 'slate').state, 'off'); assert.ok(!row(rows, 'slate').disabled); assert.equal(a.eval(() => PILOT.groundStyle()), 'grid');
  });
  t.ok('LiDAR ground: no switch here; it says when it loads or that it is not here', () => { const r = row(rows, 'lidar'); assert.ok(r.disabled); assert.ok(/not in this release|loads after you arrive|survey tiles?|switched off/.test(r.text), r.text); });
  await t.done(a);

  // ---------------------------------------------------------------- one Pylons switch: PILOT.setLayerVisible('pylons'), also before it loads
  {
    const { page: q } = open({ storage: { 'p-grid-on': { 400: true, 275: false, 132: false, 66: false, subs: false } } });
    q.pose({ lat: 53.5755, lon: -1.0894, agl: 9000, pitch: -0.6 }); q.run(600);
    const loaded0 = q.eval(() => !!(PILOT.layer('pylons') && PILOT.pylons));
    let r0 = row(q.eval(ROWS), 'pylons');
    if (!loaded0) t.ok('pylons not loaded high up: the row says when they load, and its switch shows on', () => { assert.equal(r0.state, 'not-loaded'); assert.equal(r0.checked, 'true'); assert.match(r0.text, /loads when you first come below 5,000 m/); });
    const gridRow = () => q.eval(() => { const b = document.querySelector('[data-p-grid-pylons]'); return b ? b.getAttribute('aria-checked') : null; });
    const hasGridRow = gridRow() !== null;
    // one VISIBLE Pylons row (coordinator's ruling for Drone View 6, option a): while GRID's own row (ART-1) is on the page
    // the panel's row carries hidden (still in the list and still its proxy, as the checks below drive it); without that row it shows
    const proxyHidden = () => q.eval(() => { const b = document.querySelector('[data-p-layers] [data-p-layer="pylons"]'); return b ? b.hasAttribute('hidden') : null; });
    t.ok('one visible Pylons row: the panel\'s row is hidden while GRID\'s own Pylons row is on the page, shown when it is not', () => assert.equal(proxyHidden(), hasGridRow));
    q.click('[data-p-layer="pylons"]'); q.run(300); r0 = row(q.eval(ROWS), 'pylons');
    t.ok('a tap turns pylons off (kept if they have not loaded yet)', () => { assert.equal(r0.state, 'off', r0.text); assert.equal(r0.checked, 'false'); });
    if (hasGridRow) t.ok('one Pylons switch: the tap went through GRID\'s own Pylons row (ART-1), which follows and stores it', () => {
      assert.equal(gridRow(), 'false'); assert.equal(q.eval(() => localStorage.getItem('p-pylons-on')), '0'); });
    q.pose({ lat: 53.5755, lon: -1.0894, agl: 600, pitch: -0.4 });
    q.until(() => !!(PILOT.layer('pylons') && PILOT.pylons), { what: 'the pylons module below 5,000 m', idle: 300 }); q.run(800);
    t.ok('once the pylons load they stay off: the layer itself is hidden (PILOT.setLayerVisible)', () => assert.equal(q.eval(() => PILOT.layer('pylons').visible), false));
    q.click('[data-p-layer="pylons"]'); q.run(300);
    t.ok('and a tap shows them again, the same switch', () => { assert.equal(q.eval(() => PILOT.layer('pylons').visible), true); assert.equal(row(q.eval(ROWS), 'pylons').checked, 'true'); if (hasGridRow) assert.equal(gridRow(), 'true'); });
    t.ok('still one visible Pylons row after the switch was used', () => assert.equal(proxyHidden(), hasGridRow));
    await t.done(q);
  }

  // ---------------------------------------------------------------- a file that cannot load
  const { page: f } = open({ routes: [{ url: /grid_66kv/, fail: true }] });
  f.click('[data-p-layer="grid:66"]');
  f.until(() => ['failed', 'offline'].includes(PILOT.layer('grid')._api.state['66'].state), { what: '66 kV failure', idle: 200 }); f.run(1200);
  const fr = row(f.eval(ROWS), 'grid:66');
  t.ok('a file that could not load says so, never 0, and offers Retry', () => {
    assert.equal(fr.state, 'failed', JSON.stringify(fr)); assert.match(fr.text, /could not load/); assert.deepEqual(checkLayerRow(fr.text, 'failed'), [], fr.text);
    assert.equal(f.eval(() => document.querySelectorAll('[data-p-layers-retry="grid:66"]').length), 1);
  });
  f.allow(/^PILOT (grid|data)/, 'the 66 kV file is made to fail on purpose');
  await t.done(f);

  // ---------------------------------------------------------------- TF1's ground entries, when they are in the tree
  // imagery answers here (images: 'ok'), so Satellite shows photographs and the navigator is a choice, not a stand-in
  const { page: g } = open({ images: 'ok' });
  g.eval(() => {
    let imagery = true, ground = 'grid'; window.__tf1 = [];
    PILOT.groundViews = () => [
      { id: 'imagery', kind: 'toggle', group: 'Ground', label: 'Satellite imagery', get: () => imagery, set: v => { imagery = !!v; window.__tf1.push('imagery=' + imagery); } },
      { id: 'ground', kind: 'choice', group: 'Ground', label: 'Ground where there is no imagery', get: () => ground, set: v => { ground = v; window.__tf1.push('ground=' + v); } },
      { id: 'land', kind: 'toggle', group: 'Ground', label: 'Land and sea', get: () => false, set: () => {} }];
    PILOT.layersPanel.render(); return 1;
  });
  g.run(100);
  let gr = g.eval(ROWS);
  t.ok('with TF1: slate is a switch, off', () => { assert.equal(row(gr, 'slate').state, 'off'); assert.ok(!row(gr, 'slate').disabled); });
  g.click('[data-p-ground-view="slate"]'); g.run(300); gr = g.eval(ROWS);
  t.ok('a tap on slate sets TF1\'s ground choice', () => { assert.deepEqual(g.eval(() => window.__tf1), ['ground=slate']); assert.equal(row(gr, 'slate').state, 'on'); });
  g.click('[data-p-ground-view="navigator"]'); g.run(300); gr = g.eval(ROWS);
  t.ok('a tap on the navigator turns imagery off in Satellite (TF1\'s switch)', () => { assert.ok(g.eval(() => window.__tf1.includes('imagery=false'))); assert.equal(row(gr, 'navigator').state, 'on'); assert.equal(row(gr, 'sat').state, 'off'); });
  g.click('[data-p-ground-view="sat"]'); g.run(300); gr = g.eval(ROWS);
  t.ok('Satellite again turns imagery back on', () => { assert.ok(g.eval(() => window.__tf1.includes('imagery=true'))); assert.equal(row(gr, 'sat').state, 'on'); assert.equal(row(gr, 'navigator').state, 'off'); });
  await t.done(g);

  // ---------------------------------------------------------------- ENGINE-1 on the page: the same rows, read from it
  const { page: e } = open();
  e.eval(() => {
    window.__set = [];
    const st = { 'grid:132': 'on', meshes: 'not built', sat: 'off', navigator: 'on' };
    PILOT.engine = {
      catalogue: () => ({ grounds: ['sat', 'navigator', 'highway', 'map', 'slate', 'lidar'].map(id => ({ id, title: id, state: st[id] || 'off', how: '' })),
        layers: ['grid:400', 'grid:275', 'grid:132', 'grid:66', 'pylons', 'grid:subs', 'repd', 'flow', 'labels', 'meshes'].map(id => ({ id, title: id + ' (engine)', state: st[id] || 'not loaded', how: '' })) }),
      set: (id, on) => { window.__set.push(id + '=' + on); st[id] = on ? 'on' : 'off'; return st[id]; } };
    PILOT.layersPanel.render(); return 1;
  });
  e.run(100);
  let er = e.eval(ROWS);
  t.ok('with the engine: the panel reads catalogue()', () => { assert.equal(e.eval(() => PILOT.layersPanel.source()), 'engine'); assert.equal(row(er, 'grid:132').state, 'on'); assert.match(row(er, 'grid:132').text, /\(engine\)/); assert.equal(row(er, 'grid:400').state, 'not-loaded'); });
  e.click('[data-p-layer="grid:400"]'); e.run(400); er = e.eval(ROWS);
  t.ok('and a tap goes to engine.set(id, on), the row follows', () => { assert.deepEqual(e.eval(() => window.__set), ['grid:400=true']); assert.equal(row(er, 'grid:400').state, 'on'); });
  await t.done(e);
}

// ---------------------------------------------------------------- the ids match ENGINE-1's own tables
let engineSrc = null;
const inTree = path.join(THEME, 'grid-engine.mjs');
if (fs.existsSync(inTree)) engineSrc = fs.readFileSync(inTree, 'utf8');
else { try { engineSrc = execSync('git -C ' + JSON.stringify(THEME) + ' show pkg/ENGINE-1:tools/explore/theme/grid-engine.mjs', { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }); } catch (err) { engineSrc = null; } }
if (engineSrc && /export const GROUNDS/.test(engineSrc)) {
  const ids = name => (new RegExp('export const ' + name + ' = \\[([\\s\\S]*?)\\n\\];').exec(engineSrc) || [, ''])[1].match(/id: '([^']+)'/g).map(s => s.slice(5, -1));
  t.ok('the panel\'s ids are ENGINE-1\'s GROUNDS and LAYERS, in order', () => { assert.deepEqual(ids('GROUNDS'), ENGINE_IDS.grounds); assert.deepEqual(ids('LAYERS'), ENGINE_IDS.layers); });
} else t.note('grid-engine.mjs is in neither this tree nor pkg/ENGINE-1 here: the ids were checked against the copy above only');
await t.done();
