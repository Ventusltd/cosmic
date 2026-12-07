// TF15 (orders/TESTFIX-20.md: GridAtlas to 3D and back). Opened from a GridAtlas card's "3D" in the same tab, Drone View's
// top-left link reads "‹ Explore Code" ("Back to Explore Code") while a tap on it goes back to GridAtlas: pilot.js's click
// handler steps back whenever there is an entry behind and a referrer. The words must say where the tap goes.
// Fixed in pilot-back.js (B03's module reads history and the referrer already; pilot-fuse.js must not, by A5's tests).
// Checks: after a same-tab hand-off from GridAtlas, the link names GridAtlas (text, aria-label, title) and a tap still steps
// back one entry; opened with no entry behind (a new tab), from Explore Code, or with no hand-off, it stays "Explore Code".
// The page's history is seeded by an init script: one GridAtlas entry behind this one, as a same-tab link leaves it.
// Run: node tools/explore/theme/headless/test_back_gridatlas_label.mjs   (PILOT_THEME=<tree>/tools/explore/theme)
// Lane TF15. Apache-2.0.
import fs from 'node:fs';
import path from 'node:path';
import { openPage } from './pilot-headless.mjs';
import { suite, assert } from './check.mjs';

const THEME = process.env.PILOT_THEME ? path.resolve(process.env.PILOT_THEME) : path.resolve(path.dirname(new URL(import.meta.url).pathname), '..');
const t = suite('back: the top-left link says where it goes after a GridAtlas hand-off');
if (!fs.existsSync(path.join(THEME, 'pilot-back.js'))) { t.ok('pilot-back.js is in this tree', () => assert.fail('no pilot-back.js')); }

const GA_REF = 'https://gridatlas.globalgrid2050.com/';
const HANDOFF = '?latitude=53.575544&longitude=-1.089426&zoom=14.2&source_app=gridatlas';
const OFF = { 'p-grid-on': { 400: false, 275: false, 132: false, 66: false, subs: false } };
// one entry behind this one, as a same-tab link from that page leaves it
const behind = url => `history._stack.unshift({ state: null, url: ${JSON.stringify(url)} }); history._i = 1;`;

function open({ url = HANDOFF, referrer = GA_REF, prior = GA_REF + 'atlas/' } = {}) {
  const page = openPage({ theme: THEME, url, referrer, storage: OFF, init: prior ? [behind(prior)] : [] });
  page.until(() => window.PILOT && PILOT.debug().ready && !PILOT.debug().flight, { what: 'the page' });
  page.run(800);
  return page;
}
const words = page => page.eval(() => { const b = document.getElementById('b-back'); return { text: b.textContent.trim(), aria: b.getAttribute('aria-label'), title: b.getAttribute('title'), href: b.getAttribute('href'), hist: history.length }; });

const a = open();
const w = words(a);
t.ok('same-tab hand-off from GridAtlas: one entry behind (the harness seed holds)', () => assert.equal(w.hist, 2));
t.ok('the link names GridAtlas', () => assert.equal(w.text, '‹ GridAtlas'));
t.ok('and says so to a screen reader and on hover', () => { assert.equal(w.aria, 'Back to GridAtlas'); assert.equal(w.title, 'Back to GridAtlas'); });
t.ok('its address is unchanged (the core decides the tap)', () => assert.equal(w.href, '../index.html'));
a.eval(() => { window.__backs = 0; const b = history.back.bind(history); history.back = () => { window.__backs++; }; return 1; });
a.click('#b-back'); a.run(200);
t.ok('a tap still steps back one entry, to GridAtlas', () => {
  assert.equal(a.eval(() => window.__backs), 1);
  assert.deepEqual(a.navigations().filter(n => n.how === 'link'), []);
});
await t.done(a);

for (const [why, o] of [
  ['opened in a new tab from GridAtlas (no entry behind)', { prior: null }],
  ['arrived from Explore Code', { url: '', referrer: 'https://code.globalgrid2050.com/explore-code/', prior: 'https://code.globalgrid2050.com/explore-code/' }],
  ['a GridAtlas referrer but no hand-off address', { url: '' }],
  ['a hand-off address from another site', { referrer: 'https://example.org/', prior: 'https://example.org/' }],
]) {
  const p = open(o), x = words(p);
  t.ok(`${why}: the link stays "‹ Explore Code"`, () => { assert.equal(x.text, '‹ Explore Code'); assert.equal(x.aria, 'Back to Explore Code'); });
  await t.done(p);
}
