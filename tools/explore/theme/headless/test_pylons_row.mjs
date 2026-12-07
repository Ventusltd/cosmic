// The GRID panel's "Pylons" row (owner addendum 62: views are added, never swapped; H3 for Drone View 5, 7 December).
//
// ART-1 brought the lattice pylons and raised conductors into every view, the owner's dark navigator look included
// (TF8's sheet: changed at 10 of 20 sites). He keeps a way back to his exact 00:51 picture: a "Pylons" row in GRID, on by
// default, that hides the pylon layer through the core's own switch (PILOT.setLayerVisible('pylons', false)); the choice
// is kept ('p-pylons-on') and holds when the lazily loaded module arrives after the row was used.
// Checks: the row exists and is on; with it on, pylons draw at Thorpe Marsh 294 m; one tap: no pylon ink, no pylon words
// on screen or in the credit line, the layer reads invisible; a second tap brings them back; a page opened with the row
// off never draws a pylon. Red before the row existed (no [data-p-grid-pylons] element), green after.
// Run: node tools/explore/theme/headless/test_pylons_row.mjs
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const { openPage, gaData, GA_REL } = await import(pathToFileURL(path.join(HERE, 'pilot-headless.mjs')).href);
const { suite, assert } = await import(pathToFileURL(path.join(HERE, 'check.mjs')).href);
const THEME = process.env.PILOT_THEME || path.resolve(HERE, '..');
const t = suite('the GRID panel\'s Pylons row: a way back to the stylised grid without pylons');
const GA = gaData();
if (!GA || !fs.existsSync(path.join(THEME, 'pilot-pylons.js'))) { t.skip(!GA ? 'no GridAtlas clone (gaData())' : 'no pilot-pylons.js in this tree'); await t.done(); process.exit(0); }
const GA_ROOT = path.resolve(GA).slice(0, -GA_REL.replace(/\/$/, '').length);
const THORPE = [53.5755438, -1.0894264, 294, 240];

function open(storage) {
  const p = openPage({ theme: THEME, reducedMotion: true, mirror: GA_ROOT, storage: { 'p-grid-on': { 400: true, 275: true, 132: true, 66: true, subs: true }, ...storage } });
  p.until(() => window.PILOT && PILOT.debug().ready && !PILOT.debug().flight, { what: 'the page ready' });
  p.eval((a) => { PILOT.flyTo(a[0], a[1], { alt: a[2], dist: a[2] / Math.tan(35 * Math.PI / 180), hdg: a[3], instant: true, source: 'test', beacon: false }); return 1; }, THORPE);
  p.until(() => !!PILOT.pylons, { what: 'the pylon module loaded', timeout: 20000 });
  p.run(2500);
  return p;
}
const look = p => {
  const shot = p.frames(2).shot();
  return { segs: shot.segments({ layer: 'pylons' }), visible: p.eval(() => PILOT.layer('pylons').visible !== false),
           words: p.eval(() => PILOT.labels().drawn.map(l => l.t || l.text || String(l)).filter(x => /^Pylons/.test(x))),
           credit: p.eval(() => document.getElementById('credit').textContent),
           row: p.eval(() => { const b = document.querySelector('[data-p-grid-pylons]'); return b ? { checked: b.getAttribute('aria-checked'), text: b.textContent } : null; }) };
};

const page = open({});
let a = look(page);
t.ok('the GRID panel has a Pylons row, on by default', () => { assert.ok(a.row, 'no [data-p-grid-pylons] row in GRID'); assert.equal(a.row.checked, 'true'); assert.match(a.row.text, /^Pylons/); });
t.ok(`with the row on, pylons draw at Thorpe Marsh, 294 m (${a.segs} segments)`, () => assert.ok(a.visible && a.segs > 100, JSON.stringify(a)));
page.click('[data-p-grid-pylons]'); page.run(600);
const b = look(page);
t.ok('one tap: the layer is off, no pylon ink, no pylon words on screen or in the credit line; the row says off', () => {
  assert.equal(b.visible, false); assert.equal(b.segs, 0); assert.deepEqual(b.words, []);
  assert.ok(!/Pylons stand at|Pylons thinned|Pylons are drawn below/.test(b.credit), b.credit.slice(0, 300));
  assert.equal(b.row.checked, 'false'); assert.equal(page.eval(() => localStorage.getItem('p-pylons-on')), '0');
});
page.click('[data-p-grid-pylons]'); page.run(1500);
const c = look(page);
t.ok('a second tap brings them back', () => { assert.ok(c.visible && c.segs > 100, JSON.stringify({ visible: c.visible, segs: c.segs })); assert.equal(c.row.checked, 'true'); });
const off = open({ 'p-pylons-on': '0' });
const d = look(off);
t.ok('a page opened with the row off never draws a pylon (the module reads the choice when it loads)', () => { assert.equal(d.visible, false); assert.equal(d.segs, 0); assert.equal(d.row.checked, 'false'); });
await t.done(page, off);
