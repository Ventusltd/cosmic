// Where the ground height is unknown, no line says "above ground" (TF20; VR-1 lane B labels; owner: "unknown is never zero").
//
// The core's readout already says it right (pilot.js hud: "ALT ~230 m", "GROUND unknown (terrain not loaded)", and the title
// "Terrain not loaded: height above sea level, ground unknown"). Go to's "Where am I" (pilot-goto.js) did not: it printed
// PILOT.camLL().agl "above ground" whatever the terrain knew, and camLL takes an unknown ground as 0 (or as the last tile
// it had), so with no terrain it called the height above sea level a height above the ground. Found by TF20 at 00:50Z on
// 7 December 2026 (train/5-pre 42d85f6; the same line is in live 7fde555 and train/4c-pre 52c91b4).
// The harness fetches no terrain tile, so the ground is unknown until a test hands the core heights through
// PILOT.groundSource (the hook pilot-lidar.js uses); then it is known.
// Run: node tools/explore/theme/headless/test_ground_unknown_words.mjs
//      (before the harness is in the tree: PILOT_HEADLESS=/tmp/vk/build/A2/headless PILOT_THEME=<theme> node <this file>)
// Lane TF20. Apache-2.0.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const HL = process.env.PILOT_HEADLESS ? path.resolve(process.env.PILOT_HEADLESS) : HERE;
if (!fs.existsSync(path.join(HL, 'pilot-headless.mjs'))) {
  console.log(`headless ground unknown words: skipped, no harness in ${HL} (pkg/A2 brings it; or set PILOT_HEADLESS)`);
  process.exit(process.env.HEADLESS_NOSKIP === '1' ? 1 : 0);
}
const { openPage, fixtures } = await import(path.join(HL, 'pilot-headless.mjs'));
const { suite, assert } = await import(path.join(HL, 'check.mjs'));

const t = suite('no "above ground" where the ground is unknown (TF20)');
const page = openPage({ ga: fixtures() });
page.run(1500);
if (!page.eval(() => { if (PILOT.openPanel) PILOT.openPanel('goto'); return !!document.querySelector('.p-goto-here') && !!document.querySelector('.p-goto-status'); })) {
  t.skip('no Go to panel with "Where am I" in this tree: nothing was tested'); await t.done(page); process.exit(0);
}
const whereAmI = () => page.eval(() => {
  PILOT.openPanel('goto'); window.__headless.click('.p-goto-here');
  var st = document.querySelector('.p-goto-status'); return st ? st.textContent : '';
});

// Thorpe Marsh (GridAtlas atlas-v9 grid_substations.geojson; © OpenStreetMap contributors, ODbL), hovering 230 m up
page.pose({ lat: 53.5755438, lon: -1.0894264, agl: 230, pitch: -0.6, hold: true }); page.run(500);
const known0 = page.eval(() => PILOT.groundKnown(53.5755438, -1.0894264));
t.ok('the harness has no terrain here: the core says the ground is unknown', () => assert.equal(known0, false));
const hudGnd = page.eval(() => document.getElementById('h-gnd').textContent);
t.ok('and its readout says so (the control: the core already keeps the rule)', () => assert.match(hudGnd, /unknown/));
const u = whereAmI();
t.ok('"Where am I" answers', () => assert.match(u, /^You are at 53\.\d+, -1\.\d+/, u));
t.ok('ground unknown: "Where am I" does not say "above ground"', () => assert.doesNotMatch(u, /above ground/, u));
t.ok('ground unknown: it gives the height above sea level and says the ground height is unknown', () => { assert.match(u, /above sea level/, u); assert.match(u, /ground height unknown/i, u); });

// heights handed to the core, as pilot-lidar.js does: the ground is 40 m here and known
page.eval(() => { PILOT.groundSource(function () { return 40; }); return 1; });
page.pose({ lat: 53.5755438, lon: -1.0894264, agl: 230, pitch: -0.6, hold: true }); page.run(500);
const k = whereAmI(), cam = page.cam();
t.ok('ground known (40 m): the core says known', () => assert.equal(page.eval(() => PILOT.groundKnown(53.5755438, -1.0894264)), true));
t.ok('ground known: "Where am I" gives the height above the ground', () => { assert.match(k, /\b2[23]\d m above ground\./, k + ' | agl ' + cam.agl); assert.doesNotMatch(k, /unknown/, k); });
page.eval(() => { PILOT.groundSource(null); return 1; });
await t.done(page);
