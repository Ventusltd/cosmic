// SHELL-1 a (owner addendum 65): a throwing cartridge stops alone, with a plain line on screen; everything else runs.
//   node tools/explore/theme/headless/test_isolation.mjs        (A2's harness beside this file)
//   before the harness is in the tree: PILOT_HEADLESS=<harness folder> [PILOT_THEME=<theme folder>] node <this file>
// The theme is copied with two planted cartridges: pilot-zzdraw.js (its layer's draw throws every frame; it also has a
// frame listener) and pilot-zzcount.js (healthy: counts its own draws and frames). The harness runs the page's own
// scripts in node (no browser). A throw while a cartridge's script first runs reaches the window 'error' event only in a
// browser, so that case is in test_pilot_isolation.py.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
const HERE = path.dirname(fileURLToPath(import.meta.url));
const HL = process.env.PILOT_HEADLESS ? path.resolve(process.env.PILOT_HEADLESS) : HERE;
if (!fs.existsSync(path.join(HL, 'pilot-headless.mjs'))) {
  console.log(`headless isolation: skipped, no harness in ${HL} (pkg/A2 brings it; or set PILOT_HEADLESS)`);
  process.exit(0);
}
const { openPage } = await import(pathToFileURL(path.join(HL, 'pilot-headless.mjs')).href);
const { suite, assert } = await import(pathToFileURL(path.join(HL, 'check.mjs')).href);
const SRC = process.env.PILOT_THEME ? path.resolve(process.env.PILOT_THEME) : path.resolve(HERE, '..');
const THEME = fs.mkdtempSync(path.join(os.tmpdir(), 'dv-isolation-'));
for (const f of fs.readdirSync(SRC)) { const p = path.join(SRC, f); if (fs.statSync(p).isFile()) fs.copyFileSync(p, path.join(THEME, f)); }
fs.writeFileSync(path.join(THEME, 'pilot-zzdraw.js'), `(function () { var P = window.PILOT; P.module('zzdraw', { version: '1', owner: 'test' });
  P.addLayer({ id: 'zzdraw-layer', order: 98, draw: function () { window.__zzDrawCalls = (window.__zzDrawCalls || 0) + 1; throw new Error('planted draw fault'); } });
  P.onFrame(function () { window.__zzDrawFrames = (window.__zzDrawFrames || 0) + 1; }); })();\n`);
fs.writeFileSync(path.join(THEME, 'pilot-zzcount.js'), `(function () { var P = window.PILOT; P.module('zzcount', { version: '1', owner: 'test' });
  P.addLayer({ id: 'zzcount-layer', order: 97, draw: function () { window.__zzCountDraws = (window.__zzCountDraws || 0) + 1; } });
  P.onFrame(function () { window.__zzCountFrames = (window.__zzCountFrames || 0) + 1; }); })();\n`);
fs.writeFileSync(path.join(THEME, 'pilot-zztitle.js'), `(function () { window.PILOT.module('zztitle', { version: '1', owner: 'test', title: 'Planted title' }); })();\n`);

const t = suite('isolation boundary (SHELL-1 a)');
const page = openPage({ theme: THEME, url: '?offline=1' });
page.allow(/^PILOT cartridge zzdraw /, 'the planted draw fault: the boundary logs it once before it stops the cartridge');
page.allow(/^PILOT layer zzdraw-layer/, 'the planted draw fault, as the shell logged it before the boundary existed');
page.until(() => PILOT.debug().ready, { what: 'core ready' });
page.frames(120);
const counts = () => page.eval(() => ({ dc: window.__zzDrawCalls || 0, df: window.__zzDrawFrames || 0, cd: window.__zzCountDraws || 0, cf: window.__zzCountFrames || 0 }));
const c1 = counts();
t.ok('the shell has a cartridge list (PILOT.cartridges)', () => assert.equal(page.eval(() => typeof PILOT.cartridges), 'function'));
const carts = page.eval(() => PILOT.cartridges());
t.ok('exactly the throwing cartridge is stopped (no real cartridge is)', () =>
  assert.deepEqual(carts.filter(c => c.stopped).map(c => c.id), ['zzdraw']));
t.ok('a cartridge can name itself: PILOT.module(name, { title })', () =>
  assert.equal((carts.find(c => c.id === 'zztitle') || {}).title, 'Planted title'));
t.ok('a plain line on screen names it and says the rest is running', () => {
  const s = page.eval(() => { const n = document.getElementById('note'); return n && !n.hidden ? n.textContent : ''; });
  assert.match(s, /Zzdraw module stopped; the rest is running/); return s; });
t.ok('it was called at most 3 times before it was stopped', () => assert.ok(c1.dc >= 1 && c1.dc <= 3, JSON.stringify(c1)));
page.frames(90);
const c2 = counts();
t.ok('its layer is no longer drawn and its frame listener no longer called', () => assert.ok(c2.dc === c1.dc && c2.df === c1.df, JSON.stringify([c1, c2])));
t.ok('the healthy cartridge keeps drawing and getting frames', () => assert.ok(c2.cd > c1.cd + 60 && c2.cf > c1.cf + 60, JSON.stringify([c1, c2])));
const x0 = page.eval(() => [PILOT.cam.x, PILOT.cam.y]);
page.keyDown('w'); page.frames(90); page.eval(() => window.__headless.key('keyup', 'w', {}));
const x1 = page.eval(() => [PILOT.cam.x, PILOT.cam.y]);
t.ok('holding W still flies the camera', () => { const d = Math.hypot(x1[0] - x0[0], x1[1] - x0[1]); assert.ok(d > 5, d); return Math.round(d) + ' m'; });
const late = page.eval(() => PILOT.cartridges());   // after 300 frames the on-demand ones (pylons, walk here) have registered too
t.ok('no two cartridges share a name on screen', () => {
  const seen = {}; for (const c of late) (seen[c.title] = seen[c.title] || []).push(c.id);
  assert.deepEqual(Object.entries(seen).filter(([, ids]) => ids.length > 1), []); return late.length + ' cartridges'; });
await t.done(page);
fs.rmSync(THEME, { recursive: true, force: true });
