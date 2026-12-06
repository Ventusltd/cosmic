// The twin scenarios of twins.json, run in node on the harness. Their browser side is twins_browser.py.
//   node twins_headless.mjs [--out FILE] [--only id,id] [--fixtures DIR]
// --fixtures DIR writes the two fixture sets as files (DIR/cambridge, DIR/london_subs) for the browser driver and stops.
// Sites: "train" is the theme under test (PILOT_THEME, else the folder above this one); "b11" is TWIN_B11_THEME (a
// snapshot of pkg/B11 with its pilot-grid hunk applied), skipped when that folder is absent.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { execFileSync } from 'node:child_process';
import { openPage, THEME, GA_REL, GA_FILES, fixtures, subFeature } from './pilot-headless.mjs';
import { twinBlock } from './check.mjs';
import { CAMBRIDGE_FX } from './fixtures.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const SPEC = JSON.parse(fs.readFileSync(path.join(HERE, 'twins.json'), 'utf8'));
const PROBES = fs.readFileSync(path.join(HERE, 'twin_probes.js'), 'utf8');
const MIRROR = process.env.GA_MIRROR || '/home/claude/gridatlas';
const SITES = { train: THEME, b11: process.env.TWIN_B11_THEME || '/tmp/vk/build/A2/scratch/b11theme' };
const arg = k => { const i = process.argv.indexOf(k); return i > 0 ? process.argv[i + 1] : null; };

export function fixtureSets(theme = THEME) {
  const places = JSON.parse(fs.readFileSync(path.join(theme, 'pilot-places.json'), 'utf8')).places;
  return { cambridge: CAMBRIDGE_FX, london_subs: fixtures({ 'grid_substations.geojson': places[0].subs.map(s => subFeature(s[2] || '', 132, s[0], s[1])) }) };
}
export function rulesBlocks(theme) {
  const f = path.join(theme, 'test_highway_rules.py'); if (!fs.existsSync(f)) return null;
  const py = fs.readFileSync(f, 'utf8'), out = {};
  for (const k of ['PROBE', 'LAYERS', 'NAV', 'SUBS_COUNT', 'INIT']) { out[k] = twinBlock(py, k); if (!out[k]) return null; }
  return out;
}
const sha = dir => { try { return execFileSync('git', ['-C', dir, 'rev-parse', '--short', 'HEAD'], { stdio: ['ignore', 'pipe', 'ignore'] }).toString().trim(); } catch (e) { return null; } };

if (arg('--fixtures')) {
  const dir = arg('--fixtures'), sets = fixtureSets();
  for (const [name, set] of Object.entries(sets)) { fs.mkdirSync(path.join(dir, name), { recursive: true }); for (const [f, v] of Object.entries(set)) fs.writeFileSync(path.join(dir, name, f), JSON.stringify(v)); }
  console.log('fixtures written to ' + dir); process.exit(0);
}

const only = arg('--only') ? arg('--only').split(',') : null, out = { meta: { engine: 'node ' + process.version + ' (headless harness)', utc: new Date().toISOString(), sites: {} }, scenarios: {} };
for (const sc of SPEC.scenarios) {
  if (only && !only.includes(sc.id)) continue;
  const theme = SITES[sc.site], t0 = performance.now();
  if (!fs.existsSync(path.join(theme, 'pilot.js'))) { out.scenarios[sc.id] = { skipped: `no theme for site '${sc.site}' at ${theme}` }; continue; }
  out.meta.sites[sc.site] = { theme, sha: sha(theme) };
  const rules = rulesBlocks(theme) || rulesBlocks(THEME);
  const needsMirror = sc.data === 'mirror';
  if (needsMirror && !GA_FILES.every(f => fs.existsSync(path.join(MIRROR, GA_REL, f)))) { out.scenarios[sc.id] = { skipped: 'GridAtlas atlas-v9 files are not at ' + path.join(MIRROR, GA_REL) }; continue; }
  const fill = a => a === '@rules' ? rules : a === '@A' ? SPEC.A : a === '@REGIONAL' ? SPEC.REGIONAL : a;
  let page = null;
  try {
    const init = [PROBES]; if (sc.init === '@rules.INIT') init.push(rules.INIT);
    page = openPage({ theme, dpr: sc.dpr, reducedMotion: sc.reduced, storage: sc.storage, url: sc.url, init, ...(needsMirror ? { mirror: MIRROR } : { ga: fixtureSets(theme)[sc.data.slice(3)] }) });
    page.work(20);   // frames cost 20 ms: the budget's governor holds the quality it started with
    const result = page.wait(`(function (args) { return __twin[${JSON.stringify(sc.call)}].apply(null, args); })`, sc.args.map(fill), { frames: 6000 });
    const problems = await page.done();
    out.scenarios[sc.id] = { ok: true, seconds: +((performance.now() - t0) / 1000).toFixed(2), result, errors: problems.map(p => p.kind + ': ' + p.message), stubs: page.stubs() };
  } catch (e) {
    out.scenarios[sc.id] = { ok: false, seconds: +((performance.now() - t0) / 1000).toFixed(2), error: String(e && e.stack || e).slice(0, 2000) };
  }
  console.log(`${sc.id}: ${out.scenarios[sc.id].ok ? 'ran' : 'FAILED'} in ${out.scenarios[sc.id].seconds} s`);
}
const file = arg('--out') || path.join(HERE, 'twins', 'headless.json');
fs.mkdirSync(path.dirname(file), { recursive: true }); fs.writeFileSync(file, JSON.stringify(out, null, 1));
console.log('written ' + file);
