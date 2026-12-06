// Put the browser's results beside the harness's, scenario by scenario: twins/browser.json against twins/headless.json.
//   node twins_compare.mjs [--browser FILE] [--headless FILE] [--md FILE]
// "Must match" lines are things both engines compute from the same code and the same data with no layout, no pixels and
// no clock in them: camera pose, switches, which layer made how many calls and segments in which colour, labels queued,
// the modules' own counts. A mismatch there fails (exit 1). "Told apart" lines are where the two are expected to
// differ and why (layout, pixels, frame rate); they are printed, never hidden. With the browser's chrome rectangles and
// font metric replayed into the harness, the label placer's output is compared too.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { openPage, rgbOf } from './pilot-headless.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url)), arg = k => { const i = process.argv.indexOf(k); return i > 0 ? process.argv[i + 1] : null; };
const B = JSON.parse(fs.readFileSync(arg('--browser') || path.join(HERE, 'twins', 'browser.json'), 'utf8'));
const H = JSON.parse(fs.readFileSync(arg('--headless') || path.join(HERE, 'twins', 'headless.json'), 'utf8'));
const SPEC = JSON.parse(fs.readFileSync(path.join(HERE, 'twins.json'), 'utf8'));
const lines = [], rows = []; let must = 0, bad = 0, told = 0;
const say = s => { lines.push(s); console.log(s); };
const J = x => JSON.stringify(x);
function eq(a, b, tol = 1e-6) {
  if (typeof a === 'number' && typeof b === 'number') return Math.abs(a - b) <= tol * Math.max(1, Math.abs(a), Math.abs(b));
  if (a === null || b === null || typeof a !== 'object' || typeof b !== 'object') return a === b;
  if (Array.isArray(a) !== Array.isArray(b)) return false;
  const ka = Object.keys(a), kb = Object.keys(b); if (ka.length !== kb.length) return false;
  return ka.every(k => k in b && eq(a[k], b[k], tol));
}
function match(id, what, b, h, show) {
  must++; const ok = eq(b, h);
  if (!ok) bad++;
  say(`  ${ok ? 'match   ' : 'MISMATCH'} ${what}: ${ok ? (show ? show(b) : J(b)).slice(0, 160) : 'browser ' + J(b).slice(0, 400) + ' | headless ' + J(h).slice(0, 400)}`);
  rows.push([id, what, ok ? 'match' : 'MISMATCH', ok ? (show ? show(b) : J(b)).slice(0, 90) : 'browser ' + J(b).slice(0, 60) + ' / headless ' + J(h).slice(0, 60)]);
  return ok;
}
function apart(id, what, b, h, why) { told++; say(`  told apart ${what}: browser ${J(b).slice(0, 200)} | headless ${J(h).slice(0, 200)} (${why})`); rows.push([id, what, 'told apart', `browser ${J(b).slice(0, 50)}, headless ${J(h).slice(0, 50)}: ${why}`]); }
// colour keys: each engine's own serialisation, brought to one form
const normKey = c => { if (c === 'gradient') return c; try { const m = /rgba\([^)]*,\s*([\d.]+)\)$/.exec(c); return rgbOf(c).join(',') + '/' + (m ? Math.round(+m[1] * 1000) / 1000 : 1); } catch (e) { return c; } };
const normBy = by => { const o = {}; for (const [l, cs] of Object.entries(by || {})) { o[l] = {}; for (const [c, v] of Object.entries(cs)) { const k = normKey(c), t = o[l][k] || (o[l][k] = { stroke: 0, fill: 0, fillRect: 0, strokeRect: 0, text: 0, segs: 0 }); for (const f of Object.keys(t)) t[f] += v[f] || 0; } } return o; };
const totals = cs => Object.values(cs || {}).reduce((t, v) => { t.stroke += v.stroke + (v.strokeRect || 0); t.fill += v.fill + (v.fillRect || 0); t.segs += v.segs; return t; }, { stroke: 0, fill: 0, segs: 0 });
const pick = (by, ids) => Object.fromEntries(ids.filter(l => by[l]).map(l => [l, by[l]]));
const STEADY = ['grid', 'zoom-wide', 'places', 'grid-subs'];   // layers with no clock in what they draw

say(`# Browser against harness\n`);
say(`Browser: ${B.meta.engine}, run ${B.meta.utc}, ${B.meta.seconds ?? '?'} s in the slot. Harness: ${H.meta.engine}, run ${H.meta.utc}.`);
for (const [k, v] of Object.entries(B.meta.sites || {})) say(`Site ${k}: ${v.theme} @ ${v.sha || 'no commit (a snapshot)'}; harness: ${(H.meta.sites[k] || {}).theme} @ ${(H.meta.sites[k] || {}).sha || 'no commit (a snapshot)'}.`);
const cal = B.meta.calibration;
if (cal) {
  say(`\n## The engines themselves`);
  const p = openPage({ url: '?offline=1', init: [fs.readFileSync(path.join(HERE, 'twin_probes.js'), 'utf8')] });
  const mine = p.eval('({ serial: __twin.serial(), font: __twin.labelFont() })');
  match('engine', 'colours read back from the 2D context (11 samples)', cal.serial, mine.serial, () => Object.values(cal.serial).slice(0, 4).join(' ; '));
  match('engine', 'label font size and family from the style sheets', [cal.font.fs, cal.font.family], [mine.font.fs, mine.font.family]);
  if (eq(cal.font.em, mine.font.em, 1e-3)) match('engine', 'monospace label advance, em per character', cal.font.em, mine.font.em);
  else apart('engine', 'monospace label advance, em per character', cal.font.em, mine.font.em, 'the harness assumes 0.6; the browser measures its installed font');
  apart('engine', 'a proportional font, em per character (system-ui, 12 px)', cal.font.sansEm, mine.font.sansEm, 'an estimate here; nothing in the ported tests rests on it');
}
for (const sc of SPEC.scenarios) {
  const b = B.scenarios[sc.id], h = H.scenarios[sc.id];
  say(`\n## ${sc.id}: ${sc.twin}`);
  if (!b || !h || b.skipped || h.skipped || !b.ok || !h.ok) { say(`  not compared: browser ${b ? (b.skipped || b.error || 'ok') : 'absent'}; headless ${h ? (h.skipped || h.error || 'ok') : 'absent'}`); rows.push([sc.id, 'scenario', 'not compared', (b && (b.skipped || b.error)) || (h && (h.skipped || h.error)) || 'absent']); if (b && b.ok === false) bad++; continue; }
  say(`  seconds: browser ${b.seconds} (inside the slot, after the wait for it), headless ${h.seconds}`);
  match(sc.id, 'page errors', b.errors, h.errors.filter(e => !/^swallowed/.test(e)));
  const rb = b.result, rh = h.result;
  if (sc.call === 'strayLine') {
    match(sc.id, 'place, towers, switches', [rb.place, rb.towers, rb.on], [rh.place, rh.towers, rh.on]);
    match(sc.id, 'camera', rb.cam, rh.cam);
    match(sc.id, 'stroke and fill calls in 8 frames, the four grid-type layers (the suite\'s COUNT)', rb.count, rh.count);
    match(sc.id, 'the same by colour, with segments', normBy(rb.by), normBy(rh.by));
    const tb = Object.fromEntries(Object.entries(normBy(rb.all)).map(([l, cs]) => [l, totals(cs)])), th = Object.fromEntries(Object.entries(normBy(rh.all)).map(([l, cs]) => [l, totals(cs)]));
    match(sc.id, 'every layer that drew: calls and segments in 8 frames', pick(tb, Object.keys(tb).filter(l => l !== 'core')), pick(th, Object.keys(th).filter(l => l !== 'core')));
    if (eq(tb.core, th.core)) match(sc.id, 'the core\'s own calls (sky, ground, labels)', tb.core, th.core); else apart(sc.id, 'the core\'s own calls (sky, ground, labels)', tb.core, th.core, 'labels: the browser keeps them clear of the controls');
    match(sc.id, 'labels queued and the cap', [rb.labels.queued, rb.labels.cap], [rh.labels.queued, rh.labels.cap]);
    match(sc.id, 'modules in load order; key bindings', [rb.dom.modules, rb.dom.keys], [rh.dom.modules, rh.dom.keys], x => `${x[0].length} modules, ${x[1]} keys`);
    const sorted = x => [...x].sort();
    match(sc.id, 'the same layers (each on or off), the same panels, the same elements with an id', [sorted(rb.dom.layers), sorted(rb.dom.panels), sorted(rb.dom.ids)], [sorted(rh.dom.layers), sorted(rh.dom.panels), sorted(rh.dom.ids)], x => `${x[0].length} layers, ${x[1].length} panels, ${x[2].length} ids`);
    // order of registration: what the browser's own runs do not hold constant is not asked of the harness
    const other = B.scenarios[sc.id === 'stray_off' ? 'stray_400' : 'stray_off'], od = other && other.ok && other.result.dom, bare = l => l.map(x => x.replace(/ \(off\)$/, ''));
    const wobble = od ? ['panels', 'ids', 'layers'].filter(k => !eq(bare(rb.dom[k]), bare(od[k]))) : [];
    const order = ['layers', 'panels', 'ids'].filter(k => !eq(rb.dom[k], rh.dom[k]));
    const firstDiff = (x, y) => { const i = x.findIndex((v, k) => v !== y[k]); return x.slice(Math.max(0, i), i + 3); };
    if (!order.length) match(sc.id, 'their order (layers and panels as registered, ids in document order)', [rb.dom.layers, rb.dom.panels, rb.dom.ids], [rh.dom.layers, rh.dom.panels, rh.dom.ids], () => 'identical');
    else apart(sc.id, `the order of ${order.join(', ')}`, Object.fromEntries(order.map(k => [k, firstDiff(rb.dom[k], rh.dom[k])])), Object.fromEntries(order.map(k => [k, firstDiff(rh.dom[k], rb.dom[k])])),
      'registration order: in a browser an answer can arrive between two scripts, here every script runs before any answer' + (wobble.length ? `; the browser's own two runs differ from each other in the order of ${wobble.join(' and ')}` : ''));
    if (rb.dom.body === rh.dom.body) match(sc.id, 'elements in the body', rb.dom.body, rh.dom.body);
    else apart(sc.id, 'elements in the body', rb.dom.body, rh.dom.body, 'time-keyed interface state at the instant of measurement' + (od && od.body !== rb.dom.body ? `; the browser's own two runs counted ${rb.dom.body} and ${od.body}` : ''));
  } else if (sc.call === 'dupLabel') {
    const a = rb.at1091, c = rh.at1091;
    match(sc.id, 'camera at 1,091 m', a.cam, c.cam);
    match(sc.id, 'labels queued at 1,091 m: text, layer, screen point', a.queued, c.queued, x => `${x.length} labels; twice: ${[...new Set(x.filter((q, i) => x.some((r, j) => j !== i && r[0] === q[0] && r[1] !== q[1])).map(q => q[0]))].join(', ')}`);
    match(sc.id, 'the label cap at 1,091 m', a.cap, c.cap);
    const byId = l => l.filter(n => n.includes('#')).map(n => n.split('.')[0]), loose = l => [...new Set(l.filter(n => !n.includes('#')))].sort();
    match(sc.id, 'the controls labels keep clear of (the core\'s selector list): the same elements by id, the same kinds without one', [byId(a.avoid.all), loose(a.avoid.all)], [byId(c.avoid.all), loose(c.avoid.all)], x => `${x[0].join(' ')}; ${x[1].join(' ')}`);
    if (eq(a.avoid.all, c.avoid.all)) match(sc.id, 'the same with every class and every status line', a.avoid.all, c.avoid.all, x => x.length + ' elements');
    else { const st = l => ({ statusLines: l.filter(n => n === 'div.p-hud-sub').length, classes: l.filter(n => n.includes('#') && n.includes('.')) });
      apart(sc.id, 'status lines and state classes at the instant of measurement', st(a.avoid.all), st(c.avoid.all), 'time-keyed interface state: a status line appears when its module first reports, the arrival pill follows an answer from the network'); }
    match(sc.id, 'sweep: labels queued and cap at each of 72 poses', rb.sweep.rows.map(r => [r[0], r[1], r[2], r[4]]), rh.sweep.rows.map(r => [r[0], r[1], r[2], r[4]]), x => x.length + ' poses');
    const sameDrawn = rb.sweep.rows.filter((r, i) => r[9] === rh.sweep.rows[i][9]).length;
    if (sameDrawn === rb.sweep.rows.length) match(sc.id, 'sweep: the labels drawn at each pose, with layer and side', rb.sweep.rows.map(r => r[9]), rh.sweep.rows.map(r => r[9]), x => x.length + ' poses');
    else apart(sc.id, 'sweep: the labels drawn at each pose', { same: sameDrawn, of: rb.sweep.rows.length, drawn: rb.sweep.drawn, twice: Object.keys(rb.sweep.hits) }, { drawn: rh.sweep.drawn, twice: Object.keys(rh.sweep.hits) }, `no layout here: the browser kept labels off ${a.avoid.rects.length} control rectangles`);
    match(sc.id, 'both see a name drawn twice in the sweep (the defect), or both see none', Object.keys(rb.sweep.hits).length > 0, Object.keys(rh.sweep.hits).length > 0);
    // replay: the browser's control rectangles and font metric declared in the harness; then the placer's output is compared
    const named = a.avoid.rects.every(r => /#[\w-]+/.test(r[1]) && c.avoid.all.filter(n => n.split('.')[0] === r[1].split('.')[0]).length === 1);
    if (a.avoid.rects.length && !named) say('  no replay: a visible control of the browser has no id here to place its rectangle by');
    if (a.avoid.rects.length && named) {
      const theme = (H.meta.sites[sc.site] || {}).theme, probes = fs.readFileSync(path.join(HERE, 'twin_probes.js'), 'utf8');
      const places = JSON.parse(fs.readFileSync(path.join(theme, 'pilot-places.json'), 'utf8')).places;
      const fx = Object.fromEntries(['grid_400kv.geojson', 'grid_275kv.geojson', 'grid_132kv.geojson', 'grid_66kv.geojson', 'grid_substations.geojson'].map(f => [f, { type: 'FeatureCollection', features: [] }]));
      fx['grid_substations.geojson'].features = places[0].subs.map(s => ({ type: 'Feature', geometry: { type: 'Point', coordinates: [s[1], s[0]] }, properties: { name: s[2] || '', voltage: '132000' } }));
      const p = openPage({ theme, dpr: sc.dpr, reducedMotion: sc.reduced, storage: sc.storage, url: sc.url, init: [probes], ga: fx });
      p.eval((rects, em) => { const H = window.__headless; H.charEm.mono = em; H.replay = rects; return true; }, a.avoid.rects, rb.font.em);
      // the elements exist only once the modules have run: place the rectangles when the scenario starts waiting
      p.until(() => window.PILOT && PILOT.debug().ready, { what: 'ready' });
      const placed = p.eval(() => { const H = window.__headless; let n = 0; H.replay.forEach(r => { const e = document.getElementById(/#([\w-]+)/.exec(r[1])[1]); if (e) { e._rect = [r[2], r[3], r[4], r[5]]; n++; } }); return n; });
      if (placed !== a.avoid.rects.length) say(`  replay: only ${placed} of ${a.avoid.rects.length} rectangles could be placed`);
      const rr = p.wait('(function (a) { return __twin.dupLabel.apply(null, a); })', sc.args, { frames: 6000 });
      const again = rb.sweep.rows.filter((r, i) => r[9] === rr.sweep.rows[i][9]).length;
      const culled = rb.sweep.rows.filter((r, i) => eq(r.slice(5, 9), rr.sweep.rows[i].slice(5, 9))).length;
      say(`  replay with the browser's ${a.avoid.rects.length} control rectangles and its font metric (${rb.font.em} em): labels drawn identical at ${again} of ${rb.sweep.rows.length} poses; cull counts identical at ${culled}`);
      if (again === rb.sweep.rows.length) match(sc.id, 'replay: with the browser\'s control rectangles declared, the labels drawn at each pose', rb.sweep.rows.map(r => r[9]), rr.sweep.rows.map(r => r[9]), x => x.length + ' poses');
      else { const i = rb.sweep.rows.findIndex((r, k) => r[9] !== rr.sweep.rows[k][9]); apart(sc.id, 'replay: labels drawn with the browser\'s rectangles declared', { same: again, of: rb.sweep.rows.length, first: rb.sweep.rows[i] }, { first: rr.sweep.rows[i] }, 'text width and controls that move during the sweep are not reproduced'); }
      match(sc.id, 'replay: the 1,091 m frame, labels drawn with box and side', a.drawn, rr.at1091.drawn, x => x.map(l => l[0] + ' ' + l[2]).join('; '));
    }
  } else if (sc.call === 'h13') {
    match(sc.id, 'the page as it loads: view and switches', rb.state, rh.state);
    match(sc.id, 'the flight to central London: route, distance, profile', [rb.nav.err, rb.nav.arrival && [rb.nav.arrival.via, rb.nav.arrival.distanceKm, rb.nav.arrival.profile]], [rh.nav.err, rh.nav.arrival && [rh.nav.arrival.via, rh.nav.arrival.distanceKm, rh.nav.arrival.profile]]);
    for (const hgt of ['street', 'regional', 'national']) {
      const x = rb[hgt], y = rh[hgt];
      match(sc.id, `${hgt}: camera and level of detail`, [x.cam, x.lod], [y.cam, y.lod], v => `${Math.round(v[0].agl).toLocaleString('en-GB')} m, level ${v[1]}`);
      const verdict = r => Object.fromEntries(['400', '275', '132', '66'].map(k => [k, Object.keys((r.twin.kv || {})[k] || {}).sort()]));
      match(sc.id, `${hgt}: the suite's probe, layers that drew in each voltage's colour`, verdict(x), verdict(y));
      const nb = normBy(x.rec), nh = normBy(y.rec);
      match(sc.id, `${hgt}: calls and segments by colour in 4 frames, layers with no clock in them`, pick(nb, STEADY), pick(nh, STEADY), v => Object.entries(v).map(([l, cs]) => `${l} ${totals(cs).segs} segs`).join(', '));
      const rest = Object.keys({ ...nb, ...nh }).filter(l => !STEADY.includes(l) && l !== 'core');
      const tb = Object.fromEntries(rest.map(l => [l, totals(nb[l])])), th = Object.fromEntries(rest.map(l => [l, totals(nh[l])]));
      if (eq(tb, th)) match(sc.id, `${hgt}: the other layers, calls and segments`, tb, th, v => Object.keys(v).join(', ')); else apart(sc.id, `${hgt}: the other layers`, tb, th, 'animated or time-keyed layers');
      if (x.twin.dframes === y.twin.dframes) match(sc.id, `${hgt}: frames the suite's 1.5 s window held`, x.twin.dframes, y.twin.dframes);
      else apart(sc.id, `${hgt}: frames the suite's 1.5 s window held`, x.twin.dframes, y.twin.dframes, 'frame rate under load is the browser\'s; counts per window are not comparable, counts per frame are');
    }
    match(sc.id, 'substations counted by the app', [rb.subs, rb.gridSubs], [rh.subs, rh.gridSubs]);
  } else if (sc.call === 'h17') {
    match(sc.id, 'switches before, rows switched off, switches after', [rb.before, rb.turned, rb.left, rb.after], [rh.before, rh.turned, rh.left, rh.after]);
    match(sc.id, 'layers visible; tour place and towers', [rb.visible, rb.tour_place], [rh.visible, rh.tour_place]);
    for (const k of Object.keys(rb.spots)) {
      const x = rb.spots[k], y = rh.spots[k] || {};
      match(sc.id, `${k}: camera`, x.cam, y.cam);
      match(sc.id, `${k}: places operations, voltage-coloured operations, grid-type calls`, [x.places_ops, x.kv_coloured_ops, x.rec], [y.places_ops, y.kv_coloured_ops, y.rec]);
      match(sc.id, `${k}: layers the suite's probe saw drawing`, Object.keys(x.ops).sort(), Object.keys(y.ops || {}).sort());
    }
  } else if (sc.call === 'wideKinds') {
    rb.forEach((x, i) => {
      const y = rh[i], where = `${x.kv} kV at ${x.agl.toLocaleString('en-GB')} m`;
      match(sc.id, `${where}: camera, level, colour`, [x.cam, x.lod, x.colour], [y.cam, y.lod, y.colour], v => `level ${v[1]}, ${v[2]}`);
      const lines = r => pick(r, ['grid', 'zoom-wide']);
      match(sc.id, `${where}: ON, the line layers' calls and segments in its hue`, lines(x.on.hue), lines(y.on.hue));
      match(sc.id, `${where}: OFF, the line layers' calls in its hue`, lines(x.off.hue), lines(y.off.hue));
      match(sc.id, `${where}: the wide layer's own thin counts`, x.on.thin, y.on.thin);
      const others = r => Object.fromEntries(Object.entries(r).filter(([l]) => l !== 'grid' && l !== 'zoom-wide'));
      if (eq(others(x.on.hue), others(y.on.hue)) && eq(others(x.off.hue), others(y.off.hue))) match(sc.id, `${where}: other layers in its hue, on and off`, [others(x.on.hue), others(x.off.hue)], [others(y.on.hue), others(y.off.hue)]);
      else apart(sc.id, `${where}: other layers in its hue (on | off)`, [others(x.on.hue), others(x.off.hue)], [others(y.on.hue), others(y.off.hue)], 'pilot-dark and darkfx change what they draw with time and quality');
      const drew = r => Object.values(lines(r.on.hue)).reduce((n, v) => n + v.segs, 0) + Object.values(others(r.on.hue)).reduce((n, v) => n + v.segs, 0) > 0;
      match(sc.id, `${where}: verdict, pixels added by switching it on (browser) against segments stroked in its hue (harness)`, x.on.px - x.off.px >= 40, drew(y), () => `browser ${x.on.px} px on, ${x.off.px} px off`);
      const noCall = Object.keys(x.off.hue).length === 0;
      if (x.off.px > 0) apart(sc.id, `${where}: OFF, pixels in its hue`, x.off.px, y.off.px, noCall ? 'no call in that hue from any layer in either engine: these pixels are blends of other colours, which only a browser shows' : 'other layers share the hue: ' + Object.keys(x.off.hue).join(', ') + '; the harness reads no pixels');
    });
  }
}
say(`\n${must} must-match comparisons, ${bad} mismatched; ${told} told apart with the reason.`);
if (arg('--md')) fs.writeFileSync(arg('--md'), lines.join('\n') + '\n\n| scenario | what | result | value |\n|---|---|---|---|\n' + rows.map(r => '| ' + r.map(x => String(x).replace(/\|/g, '/')).join(' | ') + ' |').join('\n') + '\n');
process.exit(bad ? 1 : 0);
