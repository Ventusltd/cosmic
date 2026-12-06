// What one view costs, exactly: for a camera pose, per voltage, what is mapped in view, what the line layers asked the
// phone budget for, what they were granted, what was stroked and how much of that is on screen. K05 modelled this by
// arithmetic (a 390 x 844 phone, north, 28 degrees down); here the core's own view and the modules' own code give it.
//   node view_cost.mjs --lat 52.5 --lon -1.5 --agl 13000 [--pitch -0.4887] [--hdg 0] [--on 400,275,132,66] [--dpr 3] [--dark] [--q 1] [--json]
// Real atlas-v9 files from the local GridAtlas clone (GA_MIRROR). Another tree: PILOT_THEME=<its theme folder>.
import fs from 'node:fs';
import path from 'node:path';
import { openPage, THEME, GA_REL, GA_FILES } from './pilot-headless.mjs';

const arg = (k, d) => { const i = process.argv.indexOf('--' + k); return i > 0 ? process.argv[i + 1] : d; }, flag = k => process.argv.includes('--' + k);
const MIRROR = process.env.GA_MIRROR || '/home/claude/gridatlas';
if (!GA_FILES.every(f => fs.existsSync(path.join(MIRROR, GA_REL, f)))) { console.log(`GridAtlas atlas-v9 files are not at ${path.join(MIRROR, GA_REL)}: nothing measured`); process.exit(0); }
const lat = +arg('lat', 52.5), lon = +arg('lon', -1.5), agl = +arg('agl', 13000), pitch = +arg('pitch', -0.4887), hdg = +arg('hdg', 0), dpr = +arg('dpr', 3), q = arg('q', null);
const on = Object.fromEntries(['400', '275', '132', '66'].map(k => [k, arg('on', '400,275,132,66').split(',').includes(k)])); on.subs = !flag('nosubs');
const KV = ['400', '275', '132', '66'], LINES = /^(grid|zoom-wide|dark-grid|darkfx|lines3d)$/;

export function measure(o) {
  const page = openPage({ dpr: o.dpr, reducedMotion: true, mirror: MIRROR, storage: { 'p-grid-on': o.on, ...(o.dark ? { 'p-darkfx-on': '1' } : {}) }, url: o.dark ? '#dark=10&darkg=wire' : '' });
  page.work(20);
  page.until(() => window.PILOT && PILOT.layer('grid') && Object.keys(PILOT.layer('grid')._api.on).every(k => !PILOT.layer('grid')._api.on[k] || PILOT.layer('grid')._api.state[k].state === 'ready'), { idle: 250, frames: 600, what: 'the switched-on files' });
  if (o.q != null) page.eval(q => PILOT.budget.quality(q), +o.q);
  page.pose({ lat: o.lat, lon: o.lon, agl: o.agl, hdg: o.hdg, pitch: o.pitch, hold: true }); page.sleep(1200); page.frames(4);
  // one frame with the budget's two taps watched
  page.script(`(function () { var b = PILOT.budget, H = window.__headless; H.takes = []; if (!b || b.__hlSpy) return; b.__hlSpy = 1;
    ['take', 'takeThin', 'takeEven'].forEach(function (n) { var f = b[n]; if (typeof f !== 'function') return; b[n] = function (id, want) { var g = f.apply(b, arguments); H.takes.push([n, String(id), typeof want === 'number' ? want : want, typeof g === 'number' ? g : g]); return g; }; }); })();`);
  page.eval(() => { window.__headless.takes.length = 0; return true; });
  const s = page.frames(1).shot();
  const data = page.eval(() => {
    const H = window.__headless, v = H.view, api = PILOT.layer('grid')._api, b = v.lod >= 4 ? v.wide : v.bbox, out = {};
    for (const k of ['400', '275', '132', '66']) { const L = api.lines(k); if (!L) { out[k] = null; continue; } const ll = L.ll; let box = 0, scr = 0;
      for (let i = 0; i < ll.length; i += 2) if (ll[i] >= b.s && ll[i] <= b.n && ll[i + 1] >= b.w && ll[i + 1] <= b.e) { box++; const p = v.project(ll[i], ll[i + 1], 0); if (p && p.x >= 0 && p.x <= v.w && p.y >= 0 && p.y <= v.h) scr++; }
      out[k] = { points: ll.length / 2, inBox: box, onScreen: scr }; }
    const c = PILOT.budget.caps(v);
    return { mapped: out, takes: H.takes, caps: { lod: c.lod, seg: c.seg, thinSeg: c.thinSeg, kinds: c.kinds, thin: c.thin, q: c.q }, colours: Object.fromEntries(['400', '275', '132', '66'].map(k => [k, (api.col && api.col(k)) || (PILOT.lines3d && PILOT.lines3d.colour(k))])) };
  });
  const rows = KV.map(k => {
    const hue = { hue: [data.colours[k], 18], layer: LINES }, by = Object.fromEntries(Object.entries(s.byLayer(hue)).map(([l, x]) => [l, [x.segs, x.on]]));
    return { kv: k, on: !!o.on[k], mapped: data.mapped[k], stroked: s.segments(hue), onScreen: s.onScreen(hue), by };
  });
  const asked = data.takes.reduce((a, t) => a + (typeof t[2] === 'number' ? t[2] : 0), 0), given = data.takes.reduce((a, t) => a + (typeof t[3] === 'number' ? t[3] : 0), 0);
  return { pose: { lat: o.lat, lon: o.lon, agl: o.agl, hdg: o.hdg, pitch: o.pitch }, view: { lod: s.view.lod, mode: s.mode, canvas: s.canvas }, caps: data.caps, takes: data.takes, asked, given, rows, theme: THEME };
}

if (import.meta.url === 'file://' + process.argv[1]) {
  const r = measure({ lat, lon, agl, pitch, hdg, dpr, on, dark: flag('dark'), q });
  if (flag('json')) { console.log(JSON.stringify(r, null, 1)); process.exit(0); }
  console.log(`${r.pose.agl.toLocaleString('en-GB')} m over ${r.pose.lat}, ${r.pose.lon}, heading ${r.pose.hdg}, pitch ${r.pose.pitch} rad; level ${r.view.lod}, ${r.view.mode} view, quality q${r.caps.q}; tree ${r.theme}`);
  console.log(`budget this frame: pool ${r.caps.seg} segments, thin reserve ${r.caps.thinSeg}; full strokes ${r.caps.kinds.join(', ')}; thin ${r.caps.thin.join(', ') || 'none'}`);
  console.log(`asked of the budget ${r.asked.toLocaleString('en-GB')} segments, granted ${r.given.toLocaleString('en-GB')}: ${r.takes.map(t => `${t[1]} ${t[2]}->${t[3]}`).join('; ') || 'no layer asked'}`);
  console.log('kV    on   mapped points: in the layers\' box / on screen    stroked segments / on screen   by layer [stroked, on screen]');
  for (const x of r.rows) console.log(`${x.kv.padEnd(5)} ${x.on ? 'yes' : 'no '}  ${x.mapped ? String(x.mapped.inBox).padStart(7) + ' / ' + String(x.mapped.onScreen).padEnd(7) : '   not loaded    '}                        ${String(x.stroked).padStart(6)} / ${String(x.onScreen).padEnd(6)}             ${JSON.stringify(x.by)}`);
}
