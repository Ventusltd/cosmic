// Ground views (lane TF1; orders VR-1 and ENGINE-1, the ground). The owner, 00:51 on 7 December 2026, with a picture of the
// offline ground: "Especially I love the dark view navigator mode"; 00:53: "Not withdraw additional views add them as
// additional layers and additional views". So the stylised grid stays exactly as it is, and stays the offline ground and
// the default; the dark view navigator can be chosen with a network too (imagery off); the slate map ground with a horizon
// haze is an additional choice that never replaces the grid by itself. On the page's own scripts in node, phone size, the
// real atlas-v9 files, no imagery (the harness answers no tile, as offline):
//   PIN       the default look, pinned: the ground #020507 under the sky's #000 to #06202a, the stylised grid's colours, the
//             horizon wire's colour, feather and its near-black, the credit "Imagery offline: stylised grid"; at three sites
//             and seven heights the default frame has no slate anywhere
//   SAME      imagery off (the dark view navigator with a network) draws the same picture as the default with no imagery,
//             and slate on then off comes back to the same picture
//   OFF       the VIEW row's Dark navigator (imagery off) asks for no imagery tile and says "Imagery off: stylised grid",
//             never "offline"; the choice is kept in 'pilot.view'; links #view=nav and #view=slate start in those views
//   SLATE     the slate ground (its own test): the slate gradient at three sites, seven heights and three frame rates, never a
//             near-black screen; frame by frame through a flight and the governor's quality steps; "map ground, not a
//             photograph" in the credit; the horizon feathers imagery into the slate; land and sea from 10 km up
//   ENTRIES   PILOT.groundViews() gives the views and layers panel three clean entries that work
//   LATE      pilot-ground.js comes through B14's loader only above 9 km; LISTS: its coastline is pilot_ground.py's build
// Run: node tools/explore/theme/headless/test_ground.mjs   (PILOT_THEME=<tree>/tools/explore/theme for another tree)
// Lane TF1. Apache-2.0.
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const HL = process.env.PILOT_HEADLESS ? path.resolve(process.env.PILOT_HEADLESS) : HERE;
if (!fs.existsSync(path.join(HL, 'pilot-headless.mjs'))) { console.log(`headless ground: skipped, no harness in ${HL}`); process.exit(0); }
const { openPage, gaData } = await import(pathToFileURL(path.join(HL, 'pilot-headless.mjs')).href);
const { suite, assert } = await import(pathToFileURL(path.join(HL, 'check.mjs')).href);
const THEME = process.env.PILOT_THEME ? path.resolve(process.env.PILOT_THEME) : path.resolve(HERE, '..');
const src = f => { try { return fs.readFileSync(path.join(THEME, f), 'utf8'); } catch (e) { return ''; } };
const MIRROR = process.env.GA_MIRROR || '/home/claude/gridatlas';

const t = suite('ground views: the stylised grid kept, imagery off, the slate ground (TF1)');
const SLATE = ['#2a3b45', '#1a2830', '#101a20'], GRID = '#020507';
const SITES = [['Thorpe Marsh', 53.57554, -1.08943], ['Abham', 50.47168, -3.73035], ['Cleve Hill', 51.338767, 0.913885]];
const HEIGHTS = [650000, 120000, 25000, 6000, 2400, 600, 178];
const RATES = { 60: [1000 / 60], 20: [50], uneven: [17, 45, 28, 60, 33, 17, 50] };
const ga = gaData(), mirror = fs.existsSync(MIRROR) ? MIRROR : undefined, GRID_ON = { 400: true, 275: true, 132: true, 66: true, subs: true };
const open = (o = {}) => { const p = openPage(Object.assign({ ga, mirror, storage: { 'p-grid-on': GRID_ON } }, o)); p.run(1500); return p; };
const full = c => c.box && (c.box[2] - c.box[0]) >= 380 && (c.box[3] - c.box[1]) >= 600;
const nearBlack = c => { const m = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(c.color || ''); const rgb = c.rgb || (m ? [1, 2, 3].map(i => parseInt(m[i], 16)) : null); return rgb && Math.max(...rgb) < 20 && (c.a == null || c.a > 0.6); };
const isSlate = c => !!c && c.color === 'gradient' && (c.stops || []).join() === SLATE.join();
function ground(shot) {   // the core's ground fill this frame
  const f = shot.fills({ layer: 'core.ground' }).filter(c => c.op === 'fillRect' && c.box && c.box[2] - c.box[0] >= 380);
  return f.find(isSlate) || f.find(c => c.color === GRID) || null;
}
const slateAnywhere = shot => shot.fills({}).some(isSlate);
// what a frame draws, as a set of (layer, kind of call, colour): positions move with time and flow, the look does not
function sig(shot) {
  const s = new Set();
  for (const c of shot.fills({}).concat(shot.strokes({}))) if (!/^(headless|probe)/.test(c.layer)) s.add(`${c.layer}|${c.op}|${c.color}${c.stops ? ':' + c.stops.join('/') : ''}`);
  return [...s].sort();
}
const credit = p => p.eval(() => document.getElementById('credit').textContent);
function tickFor(p, gaps) { let i = 0; return () => { const ms = gaps[i++ % gaps.length]; if (ms > 17) p.sleep(ms - 1000 / 60); p.frames(1); }; }
const pose = (p, lat, lon, agl) => p.pose({ lat: lat - (agl < 5000 ? agl / 111000 : 0), lon, agl, pitch: agl < 5000 ? -0.27 : -1.2 });

// ---------------------------------------------------------------- PIN: the default look
{
  const js = src('pilot.js'), hz = src('pilot-horizon.js');
  t.ok('PIN the source of the default look is unchanged (ground, sky, stylised grid, wire, feather, words)', () => {
    assert.ok(js.includes("cx.fillStyle = '#020507'; cx.fillRect(0, Math.max(0, hy), Wd, Ht);"), 'the ground #020507');
    assert.ok(js.includes("sky.addColorStop(0, '#000'); sky.addColorStop(1, '#06202a');"), 'the sky #000 to #06202a');
    assert.ok(js.includes("'rgba(0,255,255,.28)'") && js.includes("'rgba(0,255,255,.09)'"), 'the stylised grid colours');
    assert.ok(js.includes("off: 'Imagery offline: stylised grid'"), 'the offline words');
    assert.ok(hz.includes("var WIRE = '156,219,255';") && hz.includes('var FEATHER = [0.16, 0.34, 0.55, 0.78];') && (hz.includes("return 'rgba(2,5,7,' + a + ')'") || hz.includes("g.fillStyle = 'rgba(2,5,7,' + FEATHER[r] + ')'")), 'the wire and its near-black feather');
  });
  const p = open(), bad = [], slate = [];
  for (const [name, lat, lon] of SITES) for (const agl of HEIGHTS) {
    pose(p, lat, lon, agl); p.frames(6);
    const sh = p.shot(), g = ground(sh);
    if (!g || g.color !== GRID) bad.push(`${name} ${agl / 1000} km: ${g ? g.color : 'no ground fill'}`);
    if (slateAnywhere(sh)) slate.push(`${name} ${agl / 1000} km`);
  }
  const tone = p.eval(() => PILOT.groundTone ? PILOT.groundTone() : null), words = credit(p);
  pose(p, SITES[0][1], SITES[0][2], 600); p.frames(6);
  const wire = p.shot().strokes({ layer: 'horizon' }).filter(c => /156, ?219, ?255/.test(c.color || '')).length;
  t.ok('PIN by default, at 3 sites and 7 heights, the ground is #020507 and no slate is drawn', () => { assert.deepEqual(bad, []); assert.deepEqual(slate, []); });
  t.ok(`PIN by default the credit says "Imagery offline: stylised grid", the wire runs to the horizon (${wire} strokes), the choice is the grid with imagery on`, () => {
    assert.match(words, /Imagery offline: stylised grid/); assert.ok(wire >= 3, 'horizon wire strokes: ' + wire);
    assert.ok(tone && tone.style === 'grid' && tone.imagery === true && tone.slate === false, JSON.stringify(tone));
  });

  // ---------------------------------------------------------------- SAME and OFF
  const poses = [[SITES[0][1], SITES[0][2], 600], [SITES[1][1], SITES[1][2], 6000], [54.6, -3.2, 650000]];
  const before = poses.map(q => { pose(p, ...q); p.frames(8); return sig(p.shot()); });
  const asked0 = p.requests(/arcgisonline/).length;
  p.eval(() => PILOT.view.set('nav')); p.frames(2);
  const off = poses.map(q => { pose(p, ...q); p.frames(8); return sig(p.shot()); });
  const asked1 = p.requests(/arcgisonline/).length, offWords = credit(p), stored = p.eval(() => [localStorage.getItem('pilot.view'), PILOT.imagery(), PILOT.groundStyle(), PILOT.mode()]);
  t.ok('SAME the Dark navigator (imagery off) draws the same picture as the default without imagery, at 600 m, 6 km and 650 km', () => {
    for (let i = 0; i < poses.length; i++) assert.deepEqual(off[i], before[i], `pose ${i}`);
  });
  t.ok(`OFF the Dark navigator asks for no imagery tile (${asked1 - asked0} asked), says "Imagery off: stylised grid", is kept in 'pilot.view'`, () => {
    assert.equal(asked1 - asked0, 0); assert.match(offWords, /Imagery off: stylised grid/); assert.doesNotMatch(offWords, /Imagery offline/);
    assert.deepEqual(stored, ['nav', false, 'grid', 'sat']);
  });
  p.eval(() => PILOT.view.set('slate')); p.frames(4); p.eval(() => PILOT.view.set('sat')); p.frames(2);
  const back = poses.map(q => { pose(p, ...q); p.frames(8); return sig(p.shot()); });
  t.ok('SAME the Slate ground, then Satellite again: the default picture comes back unchanged', () => {
    for (let i = 0; i < poses.length; i++) assert.deepEqual(back[i], before[i], `pose ${i}`);
    assert.deepEqual(p.eval(() => [PILOT.imagery(), PILOT.groundStyle(), localStorage.getItem('pilot.view')]), [true, 'grid', 'sat']);
  });

  // ---------------------------------------------------------------- ENTRIES
  const ent = p.eval(() => {
    const e = PILOT.groundViews ? PILOT.groundViews() : [];
    const r = { ids: e.map(x => x.id + ':' + x.kind), labels: e.map(x => x.label), got: e.map(x => x.get()) };
    const gEntry = e.find(x => x.id === 'ground'); gEntry.set('slate'); r.afterSet = PILOT.groundStyle(); gEntry.set('grid');
    const iEntry = e.find(x => x.id === 'imagery'); iEntry.set(false); r.afterOff = PILOT.imagery(); iEntry.set(true);
    return r;
  });
  t.ok(`ENTRIES three clean entries for the views and layers panel (${ent.ids.join(', ')})`, () => {
    assert.deepEqual(ent.ids, ['imagery:toggle', 'ground:choice', 'land:toggle']); assert.deepEqual(ent.got.slice(0, 2), [true, 'grid']);
    assert.equal(ent.afterSet, 'slate'); assert.equal(ent.afterOff, false);
  });
  // LATE (part 1): never asked for on the default ground at the hover
  const lateTag = q => q.eval(() => Array.prototype.filter.call(document.querySelectorAll('script'), s => /pilot-ground\.js/.test(s.getAttribute('src') || s.src || '')).length);
  const p2 = open(); pose(p2, SITES[0][1], SITES[0][2], 600); p2.run(2500);
  const atHover = lateTag(p2); pose(p2, 54.6, -3.2, 650000); p2.run(1500);
  try { p2.until(() => !!(window.PILOT && PILOT.groundLand), { idle: 200, max: 6000 }); } catch (e) { /* said below */ }
  t.ok('LATE pilot-ground.js is loaded by B14\'s loader above 9 km, not at the opening hover', () => {
    assert.ok(/<meta name="pilot-lazy" content="pilot-ground\.js above 9000">/.test(src('pilot.html')), 'no pilot-lazy meta');
    assert.ok(!/<script src="pilot-ground\.js/.test(src('pilot.html')), 'tagged in pilot.html');
    assert.equal(atHover, 0); assert.equal(lateTag(p2), 1);
  });
}

// ---------------------------------------------------------------- OFF from a link, and SLATE (its own test)
{
  const pn = open({ url: '#view=nav' }); pn.run(500);
  const sn = pn.eval(() => [PILOT.view.get(), PILOT.imagery(), PILOT.groundStyle()]), wn = credit(pn);
  t.ok('OFF a link #view=nav starts in the Dark navigator, and says "Imagery off: stylised grid"', () => { assert.deepEqual(sn, ['nav', false, 'grid']); assert.match(wn, /Imagery off: stylised grid/); });
  const p = open({ url: '#view=slate' }); p.run(500);
  const st = p.eval(() => [PILOT.view.get(), PILOT.imagery(), PILOT.groundStyle()]), w = credit(p);
  t.ok('OFF a link #view=slate starts on the Slate ground with imagery off, and says so', () => {
    assert.deepEqual(st, ['slate', false, 'slate']); assert.match(w, /Imagery off: map ground, not a photograph/);
  });
  p.eval(() => PILOT.imagery(true)); pose(p, SITES[0][1], SITES[0][2], 600); p.run(3000);   // tiles are asked for again, and fail here
  t.ok('SLATE the credit says "Imagery offline: map ground, not a photograph" while no imagery loads', () => assert.match(credit(p), /Imagery offline: map ground, not a photograph/));
  for (const [rate, gaps] of Object.entries(RATES)) {
    const tick = tickFor(p, gaps), bad = [], blk = [];
    for (const [name, lat, lon] of SITES) for (const agl of HEIGHTS) {
      pose(p, lat, lon, agl); for (let k = 0; k < 6; k++) tick();
      const sh = p.shot(), g = ground(sh);
      if (!isSlate(g)) bad.push(`${name} ${agl / 1000} km: ${g ? g.color : 'none'}`);
      const b = sh.fills({}).filter(c => full(c) && nearBlack(c)).map(c => c.layer + ':' + c.color); if (b.length) blk.push(`${name} ${agl / 1000} km: ${b.join(' ')}`);
    }
    const label = rate === 'uneven' ? 'uneven frames' : rate + ' a second';
    t.ok(`SLATE at ${label}: the slate ground at 3 sites and 7 heights, no near-black screen`, () => { assert.deepEqual(bad, []); assert.deepEqual(blk, []); });
  }
  // frame by frame: a flight from the whole country to a hover, resizes, then the governor's quality steps
  pose(p, 54.6, -3.2, 650000); p.frames(3);
  p.eval(() => { PILOT.flyTo(53.57554, -1.08943, { alt: 300, dist: 600, label: 'Thorpe Marsh', source: 'test' }).catch(function () {}); });
  const gaps = RATES.uneven, miss = []; let n = 0;
  for (let k = 0; k < 900; k++) {
    if (k === 15 || k === 35) p.eval(() => window.dispatchEvent(new Event('resize')));
    const ms = gaps[k % gaps.length]; if (ms > 17) p.sleep(ms - 1000 / 60); p.frames(1); n++;
    if (!isSlate(ground(p.shot()))) miss.push(k);
    if (k > 60 && !p.eval(() => !!PILOT.debug().flight)) break;
  }
  const steps = [], gov = p.eval(() => !!(PILOT.budget && PILOT.budget.quality));
  if (gov) for (const q of [3, 0, 2]) {
    p.eval((x) => { PILOT.budget.quality(x); return 1; }, q);
    for (let k = 0; k < 4; k++) { p.frames(1); if (!isSlate(ground(p.shot()))) steps.push(q + ':' + k); }
    p.sleep(2100); for (let k = 0; k < 3; k++) { p.frames(1); if (!isSlate(ground(p.shot()))) steps.push(q + ':late' + k); }
  }
  t.ok(`SLATE frame by frame through a flight (${n} frames, 2 resizes) and the governor's steps: the slate in every frame`, () => { assert.ok(n > 60); assert.deepEqual(miss.slice(0, 10), []); assert.deepEqual(steps, []); });
  // the horizon feathers lit imagery into the slate (a lit extent stubbed as the core reports one; no tiles here)
  pose(p, SITES[0][1], SITES[0][2], 800); p.frames(2);
  p.eval(() => { PILOT.imagery(true); PILOT.emit('view:compose', { imagery: 'full' }); });   // the slate ground under loaded imagery (the API's combination)
  p.eval(() => { const c = PILOT.cam; window.__lit = PILOT.litExtent; PILOT.litExtent = () => ({ x0: c.x - 3000, y0: c.y - 3000, x1: c.x + 3000, y1: c.y + 3000, rects: [[c.x - 3000, c.y - 3000, c.x + 3000, c.y + 3000]] }); });
  p.frames(4);
  const hf = p.shot().fills({ layer: 'horizon' }), hst = p.eval(() => PILOT.horizon ? PILOT.horizon.stats() : null);
  p.eval(() => { PILOT.litExtent = window.__lit; });
  t.ok('SLATE the imagery\'s edge fades into the slate, not into near-black', () => {
    assert.ok(hst && hst.lit && hst.feather > 20, JSON.stringify(hst)); assert.ok(hf.filter(isSlate).length >= 4); assert.equal(hf.filter(c => c.rgb && c.rgb.join() === '2,5,7').length, 0);
  });
  // land and sea
  const landAt = (lat, lon, agl, pitch) => {
    p.pose({ lat, lon, agl, pitch }); p.frames(4);
    try { p.until(() => !!(window.PILOT && PILOT.groundLand), { idle: 100, max: 4000 }); } catch (e) { /* said below */ }
    p.frames(2);
    const sh = p.shot(), f = sh.fills({ layer: 'core.ground' });
    return { st: p.eval(() => PILOT.groundLand ? PILOT.groundLand.stats() : null), credit: credit(p), sea: f.filter(c => c.rgb && c.rgb.join() === '10,40,70').length, land: f.filter(c => c.op === 'fill' && isSlate(c)).length, coast: sh.strokes({ layer: 'core.ground' }).length };
  };
  const hi = landAt(54.6, -3.2, 650000, -1.2), mid = landAt(53.0, -1.5, 18000, -0.6), low = landAt(53.57554, -1.08943, 600, -0.27);
  t.ok('SLATE land and sea at 650 km: sea, land and coast drawn, "Coastline: GLOBE 1 km land mask (NOAA), approximate" said', () => {
    assert.ok(hi.st && hi.st.drawn && hi.st.k === 1, JSON.stringify(hi.st)); assert.ok(hi.sea >= 1 && hi.land >= 1 && hi.coast >= 1, JSON.stringify(hi));
    assert.match(hi.credit, /Coastline: GLOBE 1 km land mask \(NOAA\), approximate/);
  });
  t.ok(`SLATE land and sea fade in at 18 km (k ${mid.st && mid.st.k}), and are neither drawn nor said at 600 m`, () => {
    assert.ok(mid.st && mid.st.drawn && mid.st.k > 0 && mid.st.k < 1, JSON.stringify(mid.st));
    assert.ok(low.st && !low.st.drawn && low.sea === 0, JSON.stringify(low)); assert.doesNotMatch(low.credit, /Coastline: GLOBE/);
  });
  const q = p.eval(() => !PILOT.groundLand ? null : [[52.48, -1.90], [53.57554, -1.08943], [53.35, -6.26], [60.29, -1.27], [54.5, 2.0], [53.8, -5.0], [50.0, -2.0], [45.0, -2.0]].map(x => PILOT.groundLand.isLand(x[0], x[1])));
  t.ok(`SLATE isLand: Birmingham, Thorpe Marsh, Dublin, Kergord land; North Sea, Irish Sea, Channel sea; Biscay unknown (${JSON.stringify(q)})`, () => assert.deepEqual(q, [true, true, true, true, false, false, false, null]));
  t.ok('LISTS pilot-ground.js carries what pilot_ground.py builds from the pinned GLOBE mask', () => {
    assert.ok(src('pilot_ground.py'), 'pilot_ground.py is missing');
    assert.match(execFileSync('python3', ['-I', path.join(THEME, 'pilot_ground.py'), '--check'], { encoding: 'utf8' }), /matches|no GLOBE mask/);
  });
  await t.done(p);
}
