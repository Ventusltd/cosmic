// Ported from the owner's recordings: one place, one name. No label is drawn twice (owner addenda 19 and 22).
//
// Addendum 22, the live build at 1,091 m over London: "a crowd of labels, two of them 'Shorts Gardens Substation'".
// Addendum 19: on arrival at Abham "the name is drawn twice"; at Thorpe Marsh "four labels for the one place".
// There was no browser test for it; its browser twin is in headless/twins_browser.py (same poses, same fixture).
//
// The cause, found with this harness: two layers name the same site. The core's 'places' layer labels the substations of
// the tour place from pilot-places.json, and the grid module's 'grid-subs' layer labels the same sites from GridAtlas's
// substations file, under different keys. The core's label placer then finds room for both, one each side of the marker.
//
// The checks do not depend on layout: (1) at the owner's height no name is queued by two layers for one marker;
// (2) over a sweep of heights and headings no text is drawn twice in a frame. The fixture needs no outside data: the
// substations file is built from the London place's own list in pilot-places.json (the same sites in both sources, as on
// the live site). That list records no voltage, so the fixture gives every site the 132 kV class (a test assumption: the
// grid module labels a site of unknown voltage only below 800 m). With the local GridAtlas clone the real file is swept
// as well.
// A tree without the fix (pilot.js has no gridHas(), WP15B) reports the two checks as xfail and stays green;
// HEADLESS_STRICT=1 makes them failures. Run: node tools/explore/theme/headless/test_duplicate_label.mjs
import fs from 'node:fs';
import path from 'node:path';
import { openPage, THEME, GA_REL, GA_FILES, fixtures, subFeature } from './pilot-headless.mjs';
import { suite, assert } from './check.mjs';

const t = suite('duplicate label (one place, one name)');
const fixed = /function gridHas\(/.test(fs.readFileSync(path.join(THEME, 'pilot.js'), 'utf8'));
const unless = fixed ? undefined : 'not fixed in this tree: owner addendum 22; pkg/WP15 (WP15B) makes the places layer defer to the grid module';
t.note(`tree ${THEME}: the places layer ${fixed ? 'defers to the grid module (gridHas)' : 'does not defer to the grid module yet'}`);

const places = JSON.parse(fs.readFileSync(path.join(THEME, 'pilot-places.json'), 'utf8')).places;
assert.equal(places[0].name, 'London');
export const LONDON_SUBS = fixtures({ 'grid_substations.geojson': places[0].subs.map(s => subFeature(s[2] || '', 132, s[0], s[1])) });
const ON = { 400: false, 275: false, 132: false, 66: false, subs: true };
export const HEIGHTS = [247, 500, 800, 1091, 1600, 2400], HEADINGS = [0, 30, 60, 90, 120, 150, 180, 210, 240, 270, 300, 330];

function open(extra) {
  const page = openPage({ storage: { 'p-grid-on': ON }, ...extra });
  page.until(() => window.PILOT && PILOT.debug().ready && PILOT.places().length, { what: 'the tour places' });
  page.until(() => PILOT.layer('grid')._api.state.subs.state === 'ready', { idle: 250, frames: 400, what: 'the substations file' });
  page.eval(() => { PILOT.flyToPlace(0, { instant: true }).catch(() => 0); return true; });
  page.frames(4);
  return page;
}
// the camera stays where the tour put it; only height and heading change, as with the height rail and a turn on the spot
const at = (page, agl, hdg) => { page.eval((agl, hdg) => { const c = PILOT.camLL(); PILOT.cam.z = c.alt - c.agl + agl; if (hdg != null) PILOT.cam.yaw = hdg * Math.PI / 180; return true; }, agl, hdg); return page.frames(2); };
// every label asked for in one frame, before the placer's cap and overlap rules: [text, group, x, y]
function queued(page) {
  page.eval(() => { const H = window.__headless, o = PILOT.label; H.q = []; H.qOff = () => { PILOT.label = o; }; PILOT.label = function (t, x, y, opt) { H.q.push([String(t), (opt && opt.group) || '', Math.round(x), Math.round(y)]); return o.apply(this, arguments); }; return true; });
  page.frames(1);
  return page.eval(() => { const H = window.__headless; H.qOff(); return H.q; });
}
function sameMarkerTwice(q) {
  const out = [];
  for (let i = 0; i < q.length; i++) for (let j = i + 1; j < q.length; j++) if (q[i][0] === q[j][0] && q[i][1] !== q[j][1] && Math.hypot(q[i][2] - q[j][2], q[i][3] - q[j][3]) <= 12) out.push(`${q[i][0]}: ${q[i][1]} and ${q[j][1]}`);
  return [...new Set(out)].sort();
}
function sweep(page) {
  const hits = {}; let poses = 0, drawn = 0;
  for (const agl of HEIGHTS) for (const hdg of HEADINGS) {
    const s = at(page, agl, hdg).shot(); poses++; drawn += s.labelsDrawn.length;
    for (const [text, groups] of Object.entries(s.duplicateLabels())) (hits[text] || (hits[text] = [])).push(`${agl} m, ${hdg} deg: ${groups.join(' + ')}`);
  }
  return { poses, drawn, hits };
}

// ---------------------------------------------------------------- A. the fixture built from the place's own list
const page = open({ ga: LONDON_SUBS });
t.ok('on arrival the target beacon names the place once', () => { const s = at(page, 247, null).shot(); assert.equal(s.labelsDrawn.filter(l => l.group === 'beacon').length, 1); assert.equal(s.texts({ text: 'London' }).length, 1); });
t.ok('control: both layers name sites here (places from the tour list, grid-subs from the file), so the test is not empty', () => {
  const q = queued(at(page, 1091, null)), groups = [...new Set(q.map(x => x[1]))].sort();
  if (!fixed) assert.ok(groups.includes('places') && groups.includes('grid-subs'), JSON.stringify(groups)); else assert.ok(groups.includes('grid-subs'), JSON.stringify(groups));
  return `${q.length} labels queued by ${groups.join(', ')}`;
});
const none = (list, what) => assert.equal(list.length, 0, `${list.length} ${what}: ${list.slice(0, 4).join('; ')}`);
const flat = hits => Object.entries(hits).flatMap(([text, where]) => where.map(w => `${text} at ${w}`));
t.ok("at the owner's 1,091 m no name is queued by two layers for one marker", () => none(sameMarkerTwice(queued(at(page, 1091, null))), 'names queued twice'), { unless });
const sw = sweep(page);
t.ok(`no text is drawn twice in a frame, ${HEIGHTS.length} heights x ${HEADINGS.length} headings`, () => { none(flat(sw.hits), `frames of ${sw.poses} with a text drawn twice`); return `${sw.poses} poses, ${sw.drawn} labels drawn`; }, { unless });
t.ok('labels were drawn in the sweep (the check above looked at something)', () => assert.ok(sw.drawn > 50, String(sw.drawn)));

// ---------------------------------------------------------------- B. the real substations file, when this machine has it
const MIRROR = process.env.GA_MIRROR || '/home/claude/gridatlas';
let real = null;
if (GA_FILES.every(f => fs.existsSync(path.join(MIRROR, GA_REL, f)))) {
  real = open({ mirror: MIRROR });
  t.ok('real atlas-v9 substations: at 1,091 m no name is queued by two layers for one marker', () => none(sameMarkerTwice(queued(at(real, 1091, null))), 'names queued twice'), { unless });
  const rs = sweep(real);
  t.ok('real atlas-v9 substations: no text is drawn twice in the sweep', () => { none(flat(rs.hits), `frames of ${rs.poses} with a text drawn twice`); return `${rs.poses} poses, ${rs.drawn} labels drawn`; }, { unless });
} else t.skip(`GridAtlas atlas-v9 files are not at ${path.join(MIRROR, GA_REL)}: the real file was not swept`);

if (process.env.HEADLESS_JSON) fs.writeFileSync(process.env.HEADLESS_JSON, JSON.stringify({ test: 'duplicate_label', theme: THEME, fixed, sweep: sw }, null, 1));
await t.done(...[page, real].filter(Boolean));
