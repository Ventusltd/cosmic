// Satellite imagery comes back after a weak start (H1's finding, coordinator 01:0xZ, 7 December 2026): live pilot.js stopped
// asking for imagery for the rest of the visit after 8 failures with no success (`satFails >= 8 && !satOK`), so a weak
// moment at the start lost the satellite picture until a reload. Train 4c and 5 carry B06's fix (pilot.js srcOpen and
// healTiles): after 8 failures one probe every 30 s, and at once on the browser's 'online' event or a return to the tab.
// On the page's own scripts in node, phone size: every imagery tile fails, then the network comes back.
//   PAUSE    after the failures the ground stays the stylised grid (#020507, "Imagery offline: stylised grid"), no hole
//   PROBE    with no event at all, an imagery tile is asked for again within 35 s of page time
//   ONLINE   the 'online' event asks for imagery at once (within a second of page time)
// That the picture itself comes back once tiles answer is the browser's half: test_pilot_tiles.py (B06), "satellite back
// within 45 s with the imagery credit" (the harness answers no image).
// Run: node tools/explore/theme/headless/test_imagery_retry.mjs   (PILOT_THEME=<tree>/tools/explore/theme for another tree)
// Lane TF1. Apache-2.0.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const HL = process.env.PILOT_HEADLESS ? path.resolve(process.env.PILOT_HEADLESS) : HERE;
if (!fs.existsSync(path.join(HL, 'pilot-headless.mjs'))) { console.log(`headless imagery retry: skipped, no harness in ${HL}`); process.exit(0); }
const { openPage, gaData } = await import(pathToFileURL(path.join(HL, 'pilot-headless.mjs')).href);
const { suite, assert } = await import(pathToFileURL(path.join(HL, 'check.mjs')).href);
const MIRROR = process.env.GA_MIRROR || '/home/claude/gridatlas';
const t = suite('satellite imagery comes back after a weak start (TF1, H1)');

const page = openPage({ ga: gaData(), mirror: fs.existsSync(MIRROR) ? MIRROR : undefined, routes: [{ url: /arcgisonline\.com/, fail: true }] });
const asked = () => page.requests(/arcgisonline\.com/).length;
page.run(1500);
page.pose({ lat: 53.57554, lon: -1.08943, agl: 600, pitch: -0.27 });
page.run(6000);
const fails = page.requests(/arcgisonline\.com/).filter(r => r.outcome === 'fail').length;   // read from the requests, not from internals
const ground = () => { const f = page.shot().fills({ layer: 'core.ground' }).filter(c => c.op === 'fillRect' && c.box && c.box[2] - c.box[0] >= 380); return f.map(c => c.color); };
const credit = () => page.eval(() => document.getElementById('credit').textContent);
const g1 = ground(), c1 = credit();
t.ok(`PAUSE after ${fails} failures the ground is the stylised grid and the credit says so`, () => {
  assert.ok(fails >= 8, 'failures: ' + fails); assert.ok(g1.includes('#020507'), JSON.stringify(g1)); assert.match(c1, /Imagery offline: stylised grid/);
});
// PROBE: nothing happens to the network; within 35 s of page time an imagery tile is asked for again
page.run(1500); const a0 = asked();
for (let k = 0; k < 7; k++) { page.sleep(5000); page.frames(3); }
const a1 = asked();
t.ok(`PROBE with no event, imagery is asked for again within 35 s (${a1 - a0} asked)`, () => assert.ok(a1 > a0, `${a0} then ${a1}`));
// ONLINE: the event asks at once
page.run(500); const b0 = asked();
page.eval(() => window.dispatchEvent(new Event('online'))); page.frames(30);
const b1 = asked();
t.ok(`ONLINE the 'online' event asks for imagery within half a second (${b1 - b0} asked)`, () => assert.ok(b1 > b0, `${b0} then ${b1}`));
await t.done(page);
