// SHELL-1 b (owner addendum 65): the shell alone (pilot.html, pilot.js, pilot.css, gridnav-core.js) starts, flies and
// draws the dark navigator grid with ZERO cartridges.
//   node tools/explore/theme/headless/test_shell_boot.mjs        (A2's harness beside this file)
//   before the harness is in the tree: PILOT_HEADLESS=<harness folder> [PILOT_THEME=<theme folder>] node <this file>
// The theme is copied without a single pilot-<name>.js / .css (data files stay), so the page is assembled by inject.py's
// rule with no cartridge tag at all. The browser twin is test_pilot_shell_boot.py.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
const HERE = path.dirname(fileURLToPath(import.meta.url));
const HL = process.env.PILOT_HEADLESS ? path.resolve(process.env.PILOT_HEADLESS) : HERE;
if (!fs.existsSync(path.join(HL, 'pilot-headless.mjs'))) {
  console.log(`headless shell boot: skipped, no harness in ${HL} (pkg/A2 brings it; or set PILOT_HEADLESS)`);
  process.exit(0);
}
const { openPage } = await import(pathToFileURL(path.join(HL, 'pilot-headless.mjs')).href);
const { suite, assert } = await import(pathToFileURL(path.join(HL, 'check.mjs')).href);
const SRC = process.env.PILOT_THEME ? path.resolve(process.env.PILOT_THEME) : path.resolve(HERE, '..');
const CARTRIDGE = /^pilot-[a-z0-9]+\.(js|css)$/;
const THEME = fs.mkdtempSync(path.join(os.tmpdir(), 'dv-shell-'));
for (const f of fs.readdirSync(SRC)) { const p = path.join(SRC, f); if (fs.statSync(p).isFile() && !CARTRIDGE.test(f)) fs.copyFileSync(p, path.join(THEME, f)); }

const t = suite('shell boots with nothing (SHELL-1 b)');
t.ok('no cartridge in the theme folder', () => assert.deepEqual(fs.readdirSync(THEME).filter(f => CARTRIDGE.test(f)), []));
const page = openPage({ theme: THEME, url: '?offline=1' });
page.until(() => PILOT.debug().ready, { what: 'core ready' });
t.ok('no cartridge registered', () => assert.deepEqual(page.eval(() => PILOT.modules()), []));
t.ok('no cartridge asked for', () => assert.deepEqual(page.requests(/\/pilot-[a-z0-9]+\.(js|css)/), []));
const shot = page.frames(30).shot();
const cyan = shot.strokes({ hue: ['#00ffff', 12] }).length;
t.ok('the core\'s cyan wire grid is drawn on the ground', () => { assert.ok(cyan > 20, cyan); return cyan + ' strokes'; });
const x0 = page.eval(() => [PILOT.cam.x, PILOT.cam.y]);
page.keyDown('w'); page.frames(90); page.eval(() => window.__headless.key('keyup', 'w', {}));
const x1 = page.eval(() => [PILOT.cam.x, PILOT.cam.y]);
t.ok('holding W flies the camera', () => { const d = Math.hypot(x1[0] - x0[0], x1[1] - x0[1]); assert.ok(d > 5, d); return Math.round(d) + ' m'; });
await t.done(page);
fs.rmSync(THEME, { recursive: true, force: true });
