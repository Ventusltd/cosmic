// Every card that states facts about the grid says it is an illustrative public-data model, not live and not a connection
// study (TF20, honesty sweep; the owner's two honesty labels; GRIDATLAS-WAY.md rule 12).
//
// Found by TF20's sweep at 00:20Z on 7 December 2026 (live 7fde555, train/4c-pre 52c91b4, train/5-pre 42d85f6): the
// substation card a tap opens from the whole-country view (pilot-zoomout.js) ends "Illustrative public-data model; not
// live.", but the card for the same substation from any lower height (pilot-grid.js, the card a person sees at Thorpe
// Marsh, Cleve Hill and Abham) and the card of every line said only "Source: ... (ODbL)". So the same fact read
// differently by height, and the card seen most often carried no "not live" at all.
// The REPD, UKPN, find-by-name and Nearest cards and the core's OSM card carry none either: a generic line on every data
// card belongs in the core's card (pilot.js, WP01's hot file), offered as /tmp/vk/build/TF20/HUNKS/pilot.js.diff and
// checked below as xfail until it is in.
//
// Real substations from GridAtlas atlas-v9 grid_substations.geojson (© OpenStreetMap contributors, ODbL), as fixtures,
// with a short fixture line beside each. A tap on the substation and a tap on the line, straight down from 500 m.
// Run: node tools/explore/theme/headless/test_card_not_live.mjs
//      (before the harness is in the tree: PILOT_HEADLESS=/tmp/vk/build/A2/headless PILOT_THEME=<theme> node <this file>)
// Lane TF20. Apache-2.0.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const HL = process.env.PILOT_HEADLESS ? path.resolve(process.env.PILOT_HEADLESS) : HERE;
if (!fs.existsSync(path.join(HL, 'pilot-headless.mjs'))) {
  console.log(`headless card not live: skipped, no harness in ${HL} (pkg/A2 brings it; or set PILOT_HEADLESS)`);
  process.exit(process.env.HEADLESS_NOSKIP === '1' ? 1 : 0);
}
const { openPage, fixtures, subFeature, lineFeature } = await import(path.join(HL, 'pilot-headless.mjs'));
const { suite, assert } = await import(path.join(HL, 'check.mjs'));
const THEME = process.env.PILOT_THEME ? path.resolve(process.env.PILOT_THEME) : path.resolve(HERE, '..');
const src = f => { try { return fs.readFileSync(path.join(THEME, f), 'utf8'); } catch (e) { return ''; } };

const NOT_LIVE = /illustrative public-data model; not live/i;
const t = suite('cards say illustrative public data, not live (TF20)');
const CORE_HUNK = /p-card-honest/.test(src('pilot.js')) ? undefined : "needs TF20's pilot.js hunk (WP01): /tmp/vk/build/TF20/HUNKS/pilot.js.diff";

const SITES = [
  { key: 'Thorpe Marsh', name: 'Thorpe Marsh Substation', kv: 400, lat: 53.5755438, lon: -1.0894264, op: 'National Grid' },
  { key: 'Cleve Hill', name: 'Cleve Hill 400kV Substation', kv: 400, lat: 51.3381981, lon: 0.9404896, op: 'National Grid' },
  { key: 'Abham', name: 'Abham Substation', kv: 400, lat: 50.4716794, lon: -3.7303549, volt: '400000;132000' }];
const subs = SITES.map(s => subFeature(s.name, s.kv, s.lat, s.lon, { ...(s.op ? { operator: s.op } : {}), ...(s.volt ? { voltage: s.volt } : {}) }));
// a fixture line about 240 m east of each site, running north to south (2.4 km): clear of the substation's own tap target
const line = s => [[s.lat + 0.011, s.lon + 0.0035], [s.lat, s.lon + 0.0035], [s.lat - 0.011, s.lon + 0.0035]];
const FX = fixtures({ 'grid_substations.geojson': subs, 'grid_400kv.geojson': SITES.map(s => lineFeature(s.key + ' fixture line', 400, line(s))) });

const page = openPage({ ga: FX, storage: { 'p-grid-on': { 400: true, 275: false, 132: false, 66: false, subs: true } } });
page.until(() => { const a = PILOT.layer('grid') && PILOT.layer('grid')._api; return a && a.state['400'].state === 'ready' && a.state.subs.state === 'ready'; }, { idle: 250, what: 'grid files loaded' });
const card = () => page.eval(() => { var c = document.getElementById('card'); return { cap: (c.querySelector('.cap') || {}).textContent || '', text: c.textContent.replace(/\s+/g, ' ') }; });
function tapAt(lat, lon) {
  const p = page.project(lat, lon);
  if (!p || !p.inside) throw new Error(`not on the screen: ${lat}, ${lon} -> ${JSON.stringify(p)}`);
  page.tap(p.x, p.y); page.run(600); return card();
}

for (const s of SITES) {
  page.pose({ lat: s.lat, lon: s.lon + 0.00175, agl: 500, pitch: -1.45, hold: true }); page.run(1500);
  const sc = tapAt(s.lat, s.lon);
  t.ok(`${s.key}: a tap on the substation opens its card`, () => { assert.match(sc.cap, /SUBSTATION/); assert.ok(sc.text.includes(s.name), sc.text.slice(0, 200)); });
  t.ok(`${s.key}: the substation card says "Illustrative public-data model; not live."`, () => assert.match(sc.text, NOT_LIVE, sc.text.slice(0, 400)));
  t.ok(`${s.key}: and still names its source`, () => assert.match(sc.text, /Source: GridAtlas atlas-v9 grid_substations\.geojson/));
  t.ok(`${s.key}: the substation card says it is not a connection study (the owner's second honesty label)`, () => assert.match(sc.text, /not a connection study/, sc.text.slice(0, 400)));
  const lc = tapAt(s.lat - 0.0008, s.lon + 0.0035);
  t.ok(`${s.key}: a tap on the line opens the line card`, () => assert.match(lc.cap, /kV LINE/, lc.cap + ' | ' + lc.text.slice(0, 160)));
  t.ok(`${s.key}: the line card says "Illustrative public-data model; not live."`, () => assert.match(lc.text, NOT_LIVE, lc.text.slice(0, 400)));
  t.ok(`${s.key}: the line card says it is not a connection study`, () => assert.match(lc.text, /not a connection study/, lc.text.slice(0, 400)));
}
page.eval(() => { PILOT.card(null); return 1; });

// the core's card: any module's data card gets the line once, and a card that already says it is not given it twice
const generic = page.eval(() => { PILOT.card({ title: 'Test site', cap: 'TEST', lat: 52, lon: -1, html: '<p>400 kV · operator not mapped</p>' }); return document.getElementById('card').textContent.replace(/\s+/g, ' '); });
t.ok('core card: a data card from any module says it is not live and not a connection study (REPD, UKPN, find, Nearest)', () => { assert.match(generic, NOT_LIVE, generic.slice(0, 300)); assert.match(generic, /not a connection study/, generic.slice(0, 300)); }, { unless: CORE_HUNK });
const twice = page.eval(() => { PILOT.card({ title: 'Test site', cap: 'TEST', lat: 52, lon: -1, html: '<p>Illustrative public-data model; not live.</p>' }); return document.getElementById('card').textContent; });
t.ok('core card: a card that already says it is not given the line twice', () => assert.equal((twice.match(/not live/gi) || []).length, 1, twice.slice(0, 300)));
const flying = page.eval(() => { PILOT.card({ title: 'Somewhere', cap: 'GO TO', lat: 52, lon: -1 }); return document.getElementById('card').textContent; });
t.ok('core card: a card with no data (a place being flown to) gets no line', () => assert.doesNotMatch(flying, NOT_LIVE));
await t.done(page);
