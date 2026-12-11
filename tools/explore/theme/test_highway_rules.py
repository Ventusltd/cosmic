"""Drone View: the owner's rules, kept true. H0 to H21 are browser rules (WP10, QA-1: the brief and addenda 1 to 10);
H22 onward are no-browser rules (lane A8: the owner's rulings from addendum 10 to addendum 24 and the coordinator's
recorded relays). The register RULES near the end of this file is the list: for each rule one plain sentence, what it
protects, who builds it, and whether it takes the browser slot. `python3 test_highway_rules.py rules` prints it.

Two kinds of rule.
  browser      H0 to H21 below. One scenario per size through Playwright; about five minutes of the one browser slot.
               In the build they run only through /tmp/vk/build/bin/brun.sh.
  no browser   H22 onward. The page's own code (pilot.js and its modules, as shipped) is run in node by the helper
               _rules_page.mjs, which drives the owner's recordings through it (a thumb on the stick, the rail, FAST,
               a card's Fly here), or the code is read as text. About ten seconds, no Playwright, no network. Run them
               by name, one by one:   python3 -m pytest -q $(python3 tools/explore/theme/test_highway_rules.py nobrowser)
               With RULES_NO_BROWSER=1 (or PILOT_GATE=1) the browser rules skip themselves, so nothing can start a browser.

Two kinds of failure, and the output says which.
  EXPECTED     the check fails and the package that builds it has not landed in this tree. It names the package.
               pytest reports xfail; a train gate is not turned red by it. This is by design: the rule is waiting.
  BROKEN       the check fails although its package is in the tree, or it is a standing rule. pytest reports failed.
  QA_STRICT=1 (the release gate to testers) fails both. Which packages have landed is read from the tree: MARKS and
  WAITING, beside verdict() below. A rule the helper could not measure is never a pass: it fails as NOT MEASURED.

The browser rules, as WP10 wrote them:

Source: /tmp/vk/hwy/BRIEF.md (owner request 2026-12-06 14:45 Europe/London and addenda 1 to 4, all binding), the v2 UI
rules in /tmp/vk/ui2/BRIEF.md, HWY-LEAD decisions (/tmp/vk/hwy/LEAD-DECISIONS.md) and /tmp/vk/scope/MASTER-SCOPE.md
(WP10). Helpers (CENSUS, bottom_row, is_flight ...) come from _v2rules.py, a frozen copy of the UI v2 owner-rule test.

  H0  (addendum 4; addenda 6 to 8) default view on a fresh profile: Highway grid lines and beacons over SATELLITE
      ground near the camera, fading into the dark wireframe out to the horizon; VIEW holds Satellite (default),
      Grid Highway (the dark wireframe) and Map (monochrome satellite); there is no Street choice (the OpenStreetMap light tiles
      were removed by the owner's order).
  H1  the pure-dark Highway choice in VIEW: canvas dark (mean / median luminance), grid lines, substations, UKPN
      secondaries and REPD layers on, a voltage-glow layer; lines, substations and UKPN draw at street level.
  H2  wireframe to the horizon, no hard edge, at street, mid-air and national height.
  H3  zoom out to the whole GB network by an owner route (VIEW/GO command or climbing): GB on screen, 400/275 kV draw
      AND 132/66 kV still draw (simplified or aggregated, never hidden); only UKPN secondaries drop out (at most an
      aggregate glow, never individual points).
  H4  jump node A to B fast: arc flight, altitude scales with distance, next/previous node along the network.
  H5  window.gridatlas.navigate contract (targets, speeds, alias, honest rejection).
  H6  hand-off Drone View <-> GridAtlas at the same place (lead decision 6: "Open in GridAtlas (2D)", lat/lon/zoom).
  H7  honesty: "illustrative network model from public data; not live; not a connection study" reachable within one
      tap of the rest screen; no visible live claim at any height; static wording scan of the theme (no live or
      telemetry claim, no religious terms, no owner first name when OWNER_FIRST_NAME is set).
  H8  v2 UI unchanged: bottom row and rest controls match the pre-Highway baseline; Highway in VIEW, jump in GO.
  H9  (addendum 1) LiDAR after arrival: 5 s countdown, cancels on move, can be skipped (synthetic fixture square).
  H10 (addendum 1) a compass that turns with the heading, vendored from GridAtlas SatNav (gridatlas@sha).
  H11 (addendum 1) GPS: no geolocation call or prompt on load; a control flies to the device (granted, desktop size)
      or says "location unknown" (refused, phone size); code vendored from SatNav with gridatlas@sha.
  H12 (addendum 1) "Make available offline": size first, progress, remove, service worker; navigate offline.
  H13 (addendum 2) 400, 275, 132 and 66 kV each draw at street, regional and national height (per-voltage draw
      operations); the national substation count read from the app is >= 5,000 (a missing count FAILS, it is never
      taken as zero); unknown-voltage items never fall into the 33 kV class (lead decision 7, static check).
  H14 (addendum 3) at regional height over London/Essex/Kent the UKPN secondaries draw as a dense cloud of small
      points (not cards); outside the UKPN area the secondaries readout says "unknown"; no "0 <thing>" is shown for
      an unknown anywhere ("unknown, never zero").
  H15 (addendum 3) landmarks: GO lists Landmarks; every listed landmark is REPD operational, solar > 48 MW or battery
      > 100 MW, with a known capacity; arriving at Cleve Hill (repd 6502) switches to satellite, an ordinary arrival
      does not; next/previous landmark works; the REPD credit is visible.
  H16 (addendum 4) LiDAR NEVER loads during flight or navigation: zero LiDAR tile requests inside any flight or jump
      window of the whole run (resource timing, in-page clock).

Verdicts. Each rule is a list of checks; every check names the package (WP id, MASTER-SCOPE.md) that builds or owns it
and says whether that package has landed in the tree. A rule PASSES when every check passes; it is BROKEN (failed) when
a check fails whose package is in the tree; it is EXPECTED (xfail, "waiting for WPnn ...") when only checks of packages
that have not landed fail. So the suite shows progress train by train. QA_STRICT=1 turns every expected failure into a
failure (use it for the release gate).

Data. The sandbox proxy blocks the GridAtlas hosts, so GridAtlas data is served from a LOCAL MIRROR (GA_MIRROR, default
/home/claude/gridatlas) for gridatlas.globalgrid2050.com, raw.githubusercontent.com/Ventusltd/gridatlas and
ventusltd.github.io/gridatlas. Results carry "data": "local mirror": a local green run is evidence for the code, never
for the live hosts (QA.md section 2). Satellite, street and terrain tiles are not mirrored (requests are still logged).
PILOT_URL=<deployed page> tests a deployed page instead (no mirror).

Environment:
  COSMIC=<tree>        run against another cosmic tree (default: the tree this file sits in, else /home/claude/cosmic);
                       e.g. COSMIC=/tmp/vk/hwy/wt for the integration tree.
  QA_SIZES=390x844,1366x768   sizes (default 390x844, the acceptance size). 1366x768 adds the granted-GPS case.
  QA_STRICT=1          expected -> fail.   QA_OFFLINE=1  adds ?offline=1.
  RULES_NO_BROWSER=1   the browser rules skip themselves (also PILOT_GATE=1): a run that must not start a browser.
  QA_OUT, QA_SHOTS     results JSON and screenshots.  QA_RUNMD=<file>  appends a pass table (markdown) to <file>.
  BASELINE=<dir>       rest census for H8 (default ./baseline, then /tmp/vk/hwy/QA/baseline, then the copy embedded
                       below, made at 3d674be by `python3 test_highway_rules.py baseline <outdir>`).
  GATLAS_WT=<dir>      GridAtlas preview tree for H6.   OWNER_FIRST_NAME  name the wording scan must not find.

Run:  python3 -m pytest -q -rxf tools/explore/theme/test_highway_rules.py     (all rules; takes the browser slot)
      (browser runs in the build go through /tmp/vk/build/bin/brun.sh, one at a time)
      python3 -m pytest -q -rxf $(python3 tools/explore/theme/test_highway_rules.py nobrowser)     (no browser)
"""
import functools, http.server, importlib.util, io, json, math, os, re, shutil, socketserver, subprocess, sys, tempfile, threading, time
from pathlib import Path

import pytest

try:
    from playwright.sync_api import sync_playwright
except Exception:   # pragma: no cover
    sync_playwright = None
try:
    from PIL import Image, ImageFilter
except Exception:   # pragma: no cover
    Image = None

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location('_v2rules', HERE / '_v2rules.py')
V2 = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(V2)

# Browser rules (H0 to H21) need Playwright and PIL and take the one browser slot. The no-browser rules (H22 onward) need
# neither and must run where there is no browser (the pilot gate, a laptop, CI). So there is no module-wide skip: the
# browser rules skip themselves in the `sc` fixture. RULES_NO_BROWSER=1, or PILOT_GATE=1 as pilot_gate.sh sets it, makes
# them skip even where Playwright is installed, so a run that is meant to use no browser cannot start one.
NO_BROWSER = os.environ.get('RULES_NO_BROWSER') == '1' or os.environ.get('PILOT_GATE') == '1'
BROWSER_MISSING = sync_playwright is None or Image is None
# Every test that takes the `sc` fixture carries this mark (it rides on the fixture's params), so a browser rule is
# skipped before any fixture of its runs.
browser_rule = pytest.mark.skipif(sync_playwright is None or Image is None or NO_BROWSER,
                                  reason='browser rule: Playwright or PIL is missing, or this run must not start a browser (RULES_NO_BROWSER=1, PILOT_GATE=1)')

if os.environ.get('COSMIC') or not (HERE / 'inject.py').exists():
    COSMIC = Path(os.environ.get('COSMIC', '/home/claude/cosmic')); THEME = COSMIC / 'tools/explore/theme'
else:
    THEME = HERE; COSMIC = HERE.parents[2]
LIVE = os.environ.get('PILOT_URL')
OFFLINE = os.environ.get('QA_OFFLINE') == '1'
STRICT = os.environ.get('QA_STRICT') == '1'
QA_DIR = Path('/tmp/vk/hwy/QA')
BASELINE = Path(os.environ['BASELINE']) if os.environ.get('BASELINE') else next(
    (d for d in (HERE / 'baseline', QA_DIR / 'baseline') if (d / '390x844.json').exists()), None)
GATLAS_WT = Path(os.environ.get('GATLAS_WT', '/tmp/vk/hwy/GATLAS/wt'))
SHOTS = Path(os.environ.get('QA_SHOTS', str(Path(tempfile.gettempdir()) / 'highway-rules-shots')))
OUT = Path(os.environ.get('QA_OUT', str(Path(tempfile.gettempdir()) / 'highway_results.json')))
RUNMD = os.environ.get('QA_RUNMD')
SIZES = [tuple(int(x) for x in s.split('x')) for s in os.environ.get('QA_SIZES', '390x844').split(',') if s.strip()]
IDS = [f'{w}x{h}' for w, h in SIZES]
SETTLE = 6000 if (LIVE or not OFFLINE) else 2500
HYPER_MAX_S = float(os.environ.get('HYPER_MAX_S', '8'))
R_KM = 6378.137                                     # shared geodesy (grid-distance-maths)
RESULTS = {}
NB = 'no browser'                                     # the 'size' no-browser verdicts are filed under

A = {'lat': 51.5079, 'lon': -0.0990}                # central London (UKPN area; 400, 275, 132 and 66 kV all within ~5 km)
B = {'lat': 53.7360, 'lon': -0.9960}                # Drax, ~260 km north, outside the UKPN area
HOP = {'lat': 51.5450, 'lon': -0.0300}              # ~6 km from A
REGIONAL = {'lat': 51.42, 'lon': 0.45}              # Thames estuary: London, Essex and Kent in one regional view
REGIONAL_ALT = 35000                                # m, "regional height" (core lod 4)
GRIDREF = ('TQ 30000 80000', 51.5040, -0.1186)
POSTCODE = ('SW1A 1AA', 51.5010, -0.1416)
CLEVE_HILL = ('6502', 51.338767, 0.913885)          # REPD ref, lat, lon (LANDMARK/STATUS.md, REPD Q3 2026 extract)
GB_POINTS = {"Land's End": (50.066, -5.714), 'Thurso': (58.594, -3.527), 'Kent (North Foreland)': (51.375, 1.446),
             'Anglesey': (53.30, -4.55), 'Lowestoft': (52.48, 1.75)}
LANDMARK_RULE = {'status': 'operational', 'solar_mw_gt': 48, 'battery_mw_gt': 100}   # owner addendum 3, 2026-12-06 15:08
SUBS_MIN = 5000                                     # owner addendum 2: all ~5,800 substations nationwide
HWY = re.compile(r'highway', re.I)
MAP_CHOICE = re.compile(r'^\s*map\b', re.I)          # the VIEW choice named "Map" (owner addendum 6: Street is renamed Map)
STREET_CHOICE = re.compile(r'^\s*street\b|\bstreet (view|map|tiles?)\b|openstreetmap standard', re.I)   # a Street view choice (gone: addendum 8)
IMAGERY = re.compile(r'arcgisonline\.com|World_Imagery', re.I)
KVS = ('400', '275', '132', '66')
# rest census at 3d674be (pre-Highway), used when no BASELINE dir is found (both sizes gave the same set)
BASELINE_EMBEDDED = {'sha': '3d674be', 'cats': ['GO: Search, places and SatNav', 'VIEW: Base map and dark grid',
                     'SUBS: Find substations and UKPN secondaries', 'GRID: Grid lines, REPD sites, vicinity and lightning',
                     'MORE: News, credits and about'],
                     'buttons': ['cat:GO', 'cat:GRID', 'cat:MORE', 'cat:SUBS', 'cat:VIEW', 'hud:#b-back', 'hud:#b-hudx']}
# Patterns this file matches controls and words by (lanes that rename a control should keep a match here):
#   VIEW sheet: /highway/, /satellite|\bsat\b/, /^map\b/ (no /street/ choice), pure dark /dark|night|wire/;  GO: /landmark/, /node|jump/;
#   national: /whole (gb|network|grid)|national|zoom out|overview/;  honesty: /not live/, /illustrative|public data/,
#   /not a connection study/;  LiDAR skip: /skip|cancel|now/;  GPS: /my location|you are here|locate me|gps/;
#   offline: /make available offline/.  Package ids: /tmp/vk/scope/PACKAGES.json.


def km(a_lat, a_lon, b_lat, b_lon):
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(b_lon - a_lon) / 2) ** 2
    return 2 * R_KM * math.asin(min(1, math.sqrt(h)))


def latlon_of(rec):
    """lat/lon from a node record (flat or nested)"""
    if not isinstance(rec, dict): return None
    for la, lo in (('lat', 'lon'), ('lat', 'lng'), ('latitude', 'longitude')):
        if isinstance(rec.get(la), (int, float)) and isinstance(rec.get(lo), (int, float)): return rec[la], rec[lo]
    for k in ('ll', 'coords', 'coordinates', 'position', 'at', 'node', 'target', 'place'):
        v = rec.get(k)
        if isinstance(v, dict):
            r = latlon_of(v)
            if r: return r
        if isinstance(v, (list, tuple)) and len(v) == 2 and all(isinstance(x, (int, float)) for x in v):
            a, b = v
            return (a, b) if 49 < a < 61 else (b, a)
    return None


# ---------------------------------------------------------------- JS snippets
STATE = r"""
() => {
  const P = window.PILOT || {}, g = window.gridatlas || {};
  const hw = P.highway || g.highway || null;
  const vals = [];
  if (hw && typeof hw === 'object') for (const k of ['on', 'active', 'enabled', 'visible']) if (typeof hw[k] === 'boolean') vals.push(hw[k]);
  if (hw && typeof hw.isOn === 'function') try { vals.push(!!hw.isOn()); } catch (e) {}
  if (typeof hw === 'function' && hw.length === 0) { /* setter-style; do not call */ }
  const cls = (document.documentElement.className + ' ' + document.body.className);
  const sw = [...document.querySelectorAll('[aria-pressed],[aria-checked],input[type=checkbox]')].filter(e =>
      /highway/i.test((e.getAttribute('aria-label') || '') + ' ' + (e.textContent || '') + ' ' + (e.title || '') + ' ' + (e.id || '')));
  const swOn = sw.some(e => e.getAttribute('aria-pressed') === 'true' || e.getAttribute('aria-checked') === 'true' || e.checked);
  const mode = P.mode ? P.mode() : null;
  return { api: vals.length ? vals.some(Boolean) : null, cls: /highway/i.test(cls), switchOn: sw.length ? swOn : null,
           mode, hash: location.hash, on: (vals.length ? vals.some(Boolean) : false) || /highway/i.test(cls) || swOn || /highway/i.test(mode || '') };
}
"""

# per-voltage draw operations: the colour in use at each stroke/fill call inside a layer, matched to the voltage
# palettes in the theme (GridAtlas / pilot-grid / lines3d / darkfx / zoomout palette; pilot-dark.js 'dark-*' layers use
# GridAtlas atlas bands where orange is 220 kV and purple is 66 kV). An app hook PILOT.kvDrawn() -> {400: n, ...} for
# the last frame is read too when a package adds one.
PROBE = r"""
() => {
  if (window.__qa) return true;
  const P = window.PILOT; if (!P || !P.addLayer) return false;
  const Q = window.__qa = { counts: {}, meth: {}, kv: {}, cur: null, view: null, frames: 0, errors: [] };
  const PAL = [['400', [64, 128, 255]], ['400', [0, 84, 255]], ['275', [255, 77, 77]], ['275', [255, 0, 0]],
               ['132', [51, 230, 102]], ['132', [0, 204, 0]], ['66', [255, 171, 46]]];
  const PAL_DARK = [['400', [0, 84, 255]], ['275', [255, 0, 0]], ['220', [255, 153, 0]], ['132', [0, 204, 0]], ['66', [178, 0, 255]],
                    ['400', [64, 128, 255]], ['275', [255, 77, 77]], ['132', [51, 230, 102]]];
  const GRIDISH = /grid|line|kv|volt|lines3d|zoom|dark|highway|beacon|glow|network|aggreg|wide|transmission|^places$|tower|pylon/i;
  const NOTGRID = /repd|ukpn|secondar|lightning|landmark|subfind|compass|goto|qa-probe|budget|modes|horizon|sky|flash|mask/i;
  const cache = new Map();
  const rgb = c => { if (typeof c !== 'string') return null; let m = /^#([0-9a-f]{3,8})$/i.exec(c.trim());
    if (m) { let h = m[1]; if (h.length <= 4) h = h.split('').map(x => x + x).join(''); return [0, 2, 4].map(i => parseInt(h.slice(i, i + 2), 16)); }
    m = /^rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)/i.exec(c); return m ? [+m[1], +m[2], +m[3]] : null; };
  const kvOf = (c, dark) => { const key = (dark ? 'd' : 'g') + c; if (cache.has(key)) return cache.get(key);
    const v = rgb(c); let best = null, bd = 70;
    if (v) for (const [k, p] of (dark ? PAL_DARK : PAL)) { const d = Math.hypot(v[0] - p[0], v[1] - p[1], v[2] - p[2]); if (d < bd) { bd = d; best = k; } }
    cache.set(key, best); return best; };
  Q.kvOf = kvOf;
  P.addLayer({ id: 'qa-probe', title: 'qa probe', order: 9999, visible: true, draw(g, v) {
    Q.view = { w: v.w, h: v.h, f: v.f, cam: v.cam, lod: v.lod, mode: v.mode }; Q.project = v.project; Q.frames++; } });
  const wrap = () => P.layers().forEach(l => {
    if (l.__qaw === l.draw || !l.draw || l.id === 'qa-probe') return;
    const d = l.draw; l.draw = function () { const prev = Q.cur; Q.cur = l.id; try { return d.apply(this, arguments); } finally { Q.cur = prev; } };
    l.__qaw = l.draw; });
  wrap(); setInterval(wrap, 400);
  const C = CanvasRenderingContext2D.prototype;
  for (const m of ['stroke', 'fill', 'fillText', 'drawImage', 'fillRect', 'strokeRect', 'arc']) {
    const o = C[m]; C[m] = function () {
      const id = Q.cur;
      if (id) { if (m !== 'arc') Q.counts[id] = (Q.counts[id] || 0) + 1;
        const mm = Q.meth[id] || (Q.meth[id] = {}); mm[m] = (mm[m] || 0) + 1;
        if (m !== 'arc' && m !== 'drawImage' && GRIDISH.test(id) && !NOTGRID.test(id)) {
          const k = kvOf(/stroke/i.test(m) ? this.strokeStyle : this.fillStyle, /^dark-/.test(id));
          if (k) { const kk = Q.kv[k] || (Q.kv[k] = {}); kk[id] = (kk[id] || 0) + 1; } } }
      return o.apply(this, arguments); }; }
  return true;
}
"""

LAYERS = r"""
async (ms) => {
  const Q = window.__qa; Q.counts = {}; Q.meth = {}; Q.kv = {}; const f0 = Q.frames; await new Promise(r => setTimeout(r, ms));
  const L = (window.PILOT.layers ? PILOT.layers() : []).filter(l => l.id !== 'qa-probe')
     .map(l => ({ id: l.id, title: String(l.title || ''), visible: l.visible !== false, ops: Q.counts[l.id] || 0, meth: Q.meth[l.id] || {} }));
  let hook = null; try { if (typeof PILOT.kvDrawn === 'function') hook = PILOT.kvDrawn(); } catch (e) { hook = 'threw ' + e; }
  return { layers: L, frames: Q.frames, dframes: Q.frames - f0, view: Q.view, cam: PILOT.camLL(), kv: JSON.parse(JSON.stringify(Q.kv)), kvHook: hook,
           mode: PILOT.mode ? PILOT.mode() : null };
}
"""

# flat-ground horizon row from two far projections (y(d) ~ hy + k/d) plus the curvature dip
HORIZON = r"""
() => {
  const Q = window.__qa, v = Q && Q.view; if (!v || !Q.project) return null;
  const c = PILOT.camLL(), R = 6378137, RAD = Math.PI / 180;
  const ahead = d => { const b = c.hdg * RAD, dd = d / R, p1 = c.lat * RAD;
    const p2 = Math.asin(Math.sin(p1) * Math.cos(dd) + Math.cos(p1) * Math.sin(dd) * Math.cos(b));
    return [p2 / RAD, c.lon + Math.atan2(Math.sin(b) * Math.sin(dd) * Math.cos(p1), Math.cos(dd) - Math.sin(p1) * Math.sin(p2)) / RAD]; };
  const y = d => { const p = ahead(d), s = Q.project(p[0], p[1], 0); return s ? s.y : null; };
  const d1 = 60000, d2 = 240000, y1 = y(d1), y2 = y(d2);
  let hy = null; if (y1 != null && y2 != null) hy = (y2 * d2 - y1 * d1) / (d2 - d1);
  if (hy == null) hy = v.h / 2 - Math.tan(c.pitch) * v.f;
  const dip = Math.acos(R / (R + Math.max(0, c.alt)));
  return { hy, dipPx: Math.tan(dip) * v.f, w: v.w, h: v.h, f: v.f, pitch: c.pitch, alt: c.alt, agl: c.agl };
}
"""

GBFIT = r"""
(pts) => { const Q = window.__qa; if (!Q || !Q.project) return null; const v = Q.view;
  const out = {}; for (const [k, [la, lo]] of Object.entries(pts)) { const s = Q.project(la, lo, 0);
    out[k] = s ? { x: Math.round(s.x), y: Math.round(s.y), inside: s.x >= 0 && s.x <= v.w && s.y >= 0 && s.y <= v.h } : null; }
  return out; }
"""

NAV = r"""
async ([t, o, tmo]) => {
  const g = window.gridatlas; if (!g || typeof g.navigate !== 'function') return { err: 'no window.gridatlas.navigate' };
  const t0 = performance.now(); let maxAlt = -1e9, maxV = 0, prev = null; const pos = new Set();
  const hav = (a, b) => { const R = 6378137, r = Math.PI / 180, p1 = a.lat * r, p2 = b.lat * r, h = Math.sin((p2 - p1) / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin((b.lon - a.lon) * r / 2) ** 2; return 2 * R * Math.asin(Math.min(1, Math.sqrt(h))); };
  const iv = setInterval(() => { const c = PILOT.camLL(), t = performance.now(); maxAlt = Math.max(maxAlt, c.alt); pos.add(c.lat.toFixed(3) + ',' + c.lon.toFixed(3));
    if (prev && t - prev.t > 40) { const d = hav(prev, c), dz = c.alt - prev.alt; maxV = Math.max(maxV, Math.sqrt(d * d + dz * dz) / ((t - prev.t) / 1000)); }
    prev = { lat: c.lat, lon: c.lon, alt: c.alt, t }; }, 80);
  let p; try { p = g.navigate(t, o); } catch (e) { clearInterval(iv); return { err: 'threw: ' + e, threw: true }; }
  const isP = !!(p && typeof p.then === 'function');
  let r, err = null, code = null, cands = null;
  try { r = await Promise.race([p, new Promise((_, rej) => setTimeout(() => rej(new Error('qa-timeout')), tmo))]); }
  catch (e) { err = String((e && e.message) || e); code = (e && e.code) || null;
    if (e && Array.isArray(e.candidates)) cands = e.candidates.slice(0, 10).map(c => ({ id: c.id, name: c.name, kind: c.kind, kv: c.kv })); }
  clearInterval(iv);
  const seen = new WeakSet();
  let rec = null; try { rec = JSON.parse(JSON.stringify(r === undefined ? null : r, (k, v) => {
      if (typeof v === 'function') return undefined;
      if (v && typeof v === 'object') { if (seen.has(v)) return undefined; seen.add(v); if (Array.isArray(v) && v.length > 12) return v.slice(0, 12); }
      return v; })); } catch (e) { rec = String(r); }
  const t1 = performance.now(); (window.__qaFlights = window.__qaFlights || []).push([t0, t1]);
  return { ms: Math.round(t1 - t0), t0, t1, isPromise: isP, rec, err, code, candidates: cands, cam: PILOT.camLL(), maxAlt, maxV: Math.round(maxV), distinct: pos.size };
}
"""

STEP = NAV.replace("g.navigate(t, o)", "g.step(t, o)").replace("typeof g.navigate !== 'function'", "typeof g.step !== 'function'").replace("no window.gridatlas.navigate", "no window.gridatlas.step")

LABEL = r"""
() => { const vw = innerWidth, vh = innerHeight;
  const shown = el => { const r = el.getBoundingClientRect(); if (r.width < 2 || r.height < 2) return false;
    for (let e = el; e; e = e.parentElement) { const c = getComputedStyle(e);
      if (c.display === 'none' || c.visibility === 'hidden' || +c.opacity < 0.3 || e.hidden) return false; }
    return r.right > 0 && r.bottom > 0 && r.left < vw && r.top < vh; };
  const hits = []; const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n; while ((n = w.nextNode())) { const t = n.textContent.replace(/\s+/g, ' ').trim(); if (!t) continue;
    const el = n.parentElement; if (!el || !shown(el)) continue;
    if (/not live|illustrative|public data|connection study|scada|telemetry|real.?time/i.test(t)) {
      const r = el.getBoundingClientRect(); hits.push({ t: t.slice(0, 160), x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height),
        fs: parseFloat(getComputedStyle(el).fontSize), sel: el.id ? '#' + el.id : el.tagName.toLowerCase() + '.' + String(el.className || '').split(' ')[0] }); } }
  // also the closest container text (label may be split over spans)
  const block = hits.map(h => h.t).join(' | ');
  return { hits, block }; }
"""

LINKS = r"""
() => { const out = [];
  for (const a of document.querySelectorAll('a[href]')) { const h = a.href; if (!/gridatlas/i.test(h)) continue;
    out.push({ href: h, text: (a.textContent || a.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim().slice(0, 60) }); }
  const g = window.gridatlas || {}, extra = {};
  for (const k of ['url', 'link', 'handoff', 'handoffURL', 'toGridAtlas', 'gridatlasURL', 'gridAtlasURL', 'shareURL', 'href']) {
    if (typeof g[k] === 'function') { try { const v = g[k](); if (typeof v === 'string') extra[k] = v; else if (v && typeof v.href === 'string') extra[k] = v.href; } catch (e) { extra[k] = 'threw ' + e; } }
    else if (typeof g[k] === 'string') extra[k] = g[k]; }
  return { anchors: out, api: extra, keys: Object.keys(g) }; }
"""


def params_latlon(url):
    """lat/lon carried by a URL (query or hash): lat/lon, latitude/longitude, lng, ll|at|center|c=lat,lon, map=z/lat/lon"""
    from urllib.parse import urlsplit, parse_qsl
    u = urlsplit(url)
    pairs = dict(parse_qsl(u.query)); pairs.update(dict(parse_qsl(u.fragment.lstrip('/'))))
    f = lambda k: float(pairs[k]) if k in pairs and re.fullmatch(r'[-+]?\d+(\.\d+)?', pairs[k].strip()) else None
    for la, lo in (('lat', 'lon'), ('lat', 'lng'), ('latitude', 'longitude'), ('y', 'x')):
        if f(la) is not None and f(lo) is not None: return f(la), f(lo), pairs
    for k in ('ll', 'at', 'center', 'c', 'pos', 'node_at'):
        if k in pairs:
            m = re.findall(r'[-+]?\d+(?:\.\d+)?', pairs[k])
            if len(m) >= 2:
                a, b = float(m[0]), float(m[1])
                return ((a, b) if 49 < a < 61 else (b, a)) + (pairs,)
    m = re.search(r'map=\d+(?:\.\d+)?/([-+]?\d+\.\d+)/([-+]?\d+\.\d+)', u.fragment + '&' + u.query)
    if m: return float(m.group(1)), float(m.group(2)), pairs
    return None, None, pairs


# ---------------------------------------------------------------- pixel analysis
def canvas_png(pg):
    """screenshot of the 3D canvas alone (all chrome made invisible for the shot)"""
    pg.add_style_tag(content='*{visibility:hidden !important} canvas, canvas *{visibility:visible !important}', )
    pg.wait_for_timeout(250)
    png = pg.screenshot()
    pg.evaluate("() => { for (const s of [...document.querySelectorAll('style')]) if (s.textContent.startsWith('*{visibility:hidden !important}')) s.remove(); }")
    return png


def luminance_stats(png):
    im = Image.open(io.BytesIO(png)).convert('L')
    h = im.histogram(); n = sum(h)
    mean = sum(i * c for i, c in enumerate(h)) / n
    acc, med, p90 = 0, None, None
    for i, c in enumerate(h):
        acc += c
        if med is None and acc >= n / 2: med = i
        if p90 is None and acc >= n * 0.9: p90 = i
    return {'mean': round(mean, 1), 'median': med, 'p90': p90}


def wire_cells(png, hz, cols=3, bands=6):
    """edge density per cell of the ground region (below the horizon band); rows that are >55 % edge
    (the horizon line itself, fog boundary) are dropped so a single horizontal edge cannot pass a cell"""
    im = Image.open(io.BytesIO(png)).convert('L')
    W, H = im.size; s = W / hz['w']
    ed = im.filter(ImageFilter.FIND_EDGES).point(lambda v: 255 if v > 18 else 0)
    px = ed.load()
    top_flat = max(0, hz['hy']) * s
    top = min(H - 10, max(0, hz['hy'] + hz['dipPx']) * s + 6 * s)     # just below the true horizon
    if top >= H * 0.92:
        return {'note': 'horizon below the view', 'cells': [], 'ok': None}
    rows = []
    for y in range(int(top), H, max(1, int(s))):
        row = [1 if px[x, y] else 0 for x in range(0, W, max(1, int(s)))]
        rows.append((y, row))
    keep = [(y, r) for y, r in rows if sum(r) / len(r) <= 0.55]
    gh = H - top; bh = gh / bands
    cells = []
    for bi in range(bands):
        y0, y1 = top + bi * bh, top + (bi + 1) * bh
        br = [r for y, r in keep if y0 <= y < y1]
        for ci in range(cols):
            if not br: cells.append({'band': bi, 'col': ci, 'frac': None}); continue
            n = len(br[0]); a, b = int(ci * n / cols), int((ci + 1) * n / cols)
            tot = sum(sum(r[a:b]) for r in br); cnt = len(br) * (b - a)
            cells.append({'band': bi, 'col': ci, 'frac': round(tot / max(1, cnt), 4)})
    # topmost row (closest to the horizon) with detail in each column third
    reach = []
    for ci in range(cols):
        ys = [y for y, r in keep if sum(r[int(ci * len(r) / cols):int((ci + 1) * len(r) / cols)]) >= 2]
        reach.append(round((min(ys) - top) / s, 1) if ys else None)
    empty = [c for c in cells if c['frac'] is not None and c['frac'] < 0.002]
    near_gap = [r for r in reach if r is None or r > max(24, 0.10 * gh / s)]
    return {'top_px': round(top / s), 'flat_horizon_px': round(top_flat / s), 'ground_h_px': round(gh / s),
            'cells': cells, 'empty_cells': [(c['band'], c['col']) for c in empty],
            'gap_to_horizon_px_by_column': reach, 'ok': not empty and not near_gap}


# ---------------------------------------------------------------- build + browser
def _serve():
    if LIVE:
        yield LIVE; return
    spec = importlib.util.spec_from_file_location('inject', THEME / 'inject.py')
    inj = importlib.util.module_from_spec(spec); spec.loader.exec_module(inj)
    tmp = Path(tempfile.mkdtemp(prefix='hwy-qa-'))
    vers = inj.copy_assets(tmp); inj.sync_pilot(tmp, vers)
    (tmp / 'index.html').write_text('<!doctype html><title>Explore Code</title><p>hub</p>')
    (tmp / 'favicon.ico').write_bytes(b'')
    (tmp / 'theme' / 'play-index.json').write_text('{}')
    lidar_fixture(tmp)

    class H(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a): pass
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), functools.partial(H, directory=str(tmp)))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{srv.server_address[1]}/pilot/index.html' + ('?offline=1' if OFFLINE else '')
    srv.shutdown(); shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture(scope='session')
def base_url():
    yield from _serve()


def launch(p):
    ch = sorted(Path('/opt/pw-browsers').glob('chromium-*/chrome-linux64/chrome'))
    kw = {'executable_path': str(ch[0])} if ch else {}
    if not OFFLINE and os.environ.get('HTTPS_PROXY'):
        kw['proxy'] = {'server': os.environ['HTTPS_PROXY'], 'bypass': '127.0.0.1,localhost'}
    return p.chromium.launch(**kw)


@pytest.fixture(scope='session')
def browser():
    with sync_playwright() as p:
        b = launch(p)
        yield b
        b.close()


@pytest.fixture(scope='session', autouse=True)
def _write_results():
    yield
    finish_run()


GA_MIRROR = Path(os.environ.get('GA_MIRROR', '/home/claude/gridatlas'))   # local GridAtlas checkout: the sandbox proxy blocks ventusltd.github.io
MIME = {'.geojson': 'application/geo+json', '.json': 'application/json', '.js': 'text/javascript', '.mjs': 'text/javascript', '.html': 'text/html', '.png': 'image/png', '.csv': 'text/csv'}


MIRROR_HOSTS = {'https://gridatlas.globalgrid2050.com/**': '/',            # GA_NEW (pilot.js PILOT.data.GA)
                'https://raw.githubusercontent.com/Ventusltd/gridatlas/**': None,   # GA_RAW fallback (/<ref>/<path>)
                'https://ventusltd.github.io/gridatlas/**': '/gridatlas/'}   # GA_OLD


def mirror_route(route):
    from urllib.parse import urlsplit, unquote
    u = urlsplit(route.request.url); path = unquote(u.path)
    if u.netloc == 'raw.githubusercontent.com':
        rel = path.split('/', 4)[4] if path.count('/') >= 4 else ''          # /Ventusltd/gridatlas/<ref>/<rel>
    elif u.netloc == 'ventusltd.github.io':
        rel = path.split('/gridatlas/', 1)[-1]
    else:
        rel = path.lstrip('/')
    f = (GA_MIRROR / rel).resolve()
    if rel.endswith('/') or not rel: f = f / 'index.html'
    if str(f).startswith(str(GA_MIRROR.resolve())) and f.is_file():
        route.fulfill(status=200, body=f.read_bytes(), headers={'content-type': MIME.get(f.suffix, 'application/octet-stream'), 'access-control-allow-origin': '*'})
    else:
        route.fulfill(status=404, body='not in local mirror', headers={'access-control-allow-origin': '*'})


def new_view(browser, url, w, h):
    v = V2.View(browser, url, w, h)
    v.errors = []
    if not LIVE and GA_MIRROR.exists():
        for pat in MIRROR_HOSTS: v.ctx.route(pat, mirror_route)
    return v


def open_page(v, url=None):
    if v.pg: v.pg.close()
    v.pg = v.ctx.new_page()
    v.pg.on('pageerror', lambda e: v.errors.append(str(e)[:200]))
    v.pg.goto(url or v.url, wait_until='load')
    try:
        v.pg.wait_for_function("window.PILOT && PILOT.modules && PILOT.modules().length >= 3", timeout=SETTLE * 3)
    except Exception:
        pass
    v.pg.wait_for_timeout(SETTLE // 2)
    return v.census()


def rest_census(v):
    """rest census twice 4 s apart (drops transient toasts)"""
    v.pg.wait_for_timeout(4000)
    return v.census()


def btn_key(c):
    """a stable name for a control: HUD tap targets by element (their text is live numbers), others by name without digits"""
    if c['inHud']: return 'hud:' + c['sel']
    m = re.match(r'^\s*([A-Z]{2,5})\s*:', c['name'] or c['text'] or '')
    if m: return 'cat:' + m.group(1)
    return re.sub(r'\d+', '', V2.norm(c['name'] or c['text']))


def btn_names(census, vw):
    return sorted({btn_key(c) for c in census['controls']
                   if V2.is_buttonlike(c) and not V2.is_flight(c, vw) and not c['inTicker'] and not c['inCredit']
                   and not c['inSheet'] and not (c['href'] and c['inCredit'])} - {''})


def find_cat(census, rx, desktop):
    cats, _ = V2.bottom_row(census['controls'], census['vw'], census['vh'], desktop)
    return next((c for c in cats if re.search(rx, c['name'] or c['text'], re.I)), None), cats


def open_sheet(v, census, rx, desktop):
    cat, cats = find_cat(census, rx, desktop)
    if not cat: return None, [], cats
    after = v.click(cat['qa'], 800)
    rest_q = {c['qa'] for c in census['controls']}
    return cat, [x for x in after['controls'] if x['qa'] not in rest_q], cats


def close_sheets(v):
    v.pg.keyboard.press('Escape'); v.pg.wait_for_timeout(400)
    c = v.census()
    if c['sheets']:
        cl = next((x for x in c['controls'] if V2.is_close(x)), None)
        if cl: c = v.click(cl['qa'], 400)
    return c


def highway_on(v, desktop):
    """turn Highway on the way the owner would (VIEW sheet toggle); fall back to URL / API and say so"""
    rest = v.census()
    cat, new, _ = open_sheet(v, rest, r'^view\b', desktop)
    sw = next((x for x in new if HWY.search(V2.label(x))), None)
    info = {'view_category': bool(cat), 'view_items': [V2.label(x)[:40] for x in new][:30], 'toggle': sw and V2.label(sw)}
    if sw:
        v.click(sw['qa'], 900)
        close_sheets(v)
        st = v.pg.evaluate(STATE)
        if st['on']:
            info.update(method='VIEW toggle', state=st); return info
    else:
        close_sheets(v)
    for js in ("() => { const h = (window.PILOT && PILOT.highway) || (window.gridatlas && gridatlas.highway); if (!h) return 0;"
               " if (typeof h === 'function') { h(true); return 1; } for (const k of ['on','enable','start','set','toggle']) if (typeof h[k] === 'function') { h[k](true); return 2; } return 0; }",
               "() => { try { return PILOT.setMode('highway') === 'highway' ? 3 : 0; } catch (e) { return 0; } }"):
        try:
            if v.pg.evaluate(js):
                v.pg.wait_for_timeout(800)
                st = v.pg.evaluate(STATE)
                if st['on']:
                    info.update(method='JS API fallback', state=st); return info
        except Exception:
            pass
    info.update(method=None, state=v.pg.evaluate(STATE))
    return info


def layer_check(snap):
    vis = [l for l in snap['layers'] if l['visible']]
    def has(rx, rx_not=None):
        return [l['id'] for l in vis if re.search(rx, l['id'] + ' ' + l['title'], re.I) and not (rx_not and re.search(rx_not, l['id'] + ' ' + l['title'], re.I))]
    return {'lines': has(r'^(grid|dark-grid|highway[-\w]*)\b.*(line|kv|voltage|glow)|lines? .*kv|kv .*lines?|transmission'),
            'substations': has(r'substation|grid-subs|node', r'ukpn|secondar|find substations'),
            'ukpn': has(r'ukpn|secondar'), 'repd': has(r'\brepd\b|renewable'),
            'glow': has(r'glow|voltage')}


def ops_of(snap, rx, rx_not=None):
    return sum(l['ops'] for l in snap['layers'] if l['visible'] and re.search(rx, l['id'] + ' ' + l['title'], re.I)
               and not (rx_not and re.search(rx_not, l['id'] + ' ' + l['title'], re.I)))


def shot(v, name):
    SHOTS.mkdir(parents=True, exist_ok=True)
    try:
        v.pg.screenshot(path=str(SHOTS / f'{v.w}x{v.h}-{name}.png'))
    except Exception:
        pass


def wait_still(pg, tries=20):
    for _ in range(tries):
        a = pg.evaluate("() => PILOT.camLL()"); pg.wait_for_timeout(300); b = pg.evaluate("() => PILOT.camLL()")
        if abs(a['alt'] - b['alt']) < 2 and km(a['lat'], a['lon'], b['lat'], b['lon']) < 0.01: return b
    return b


def height_view(v, name):
    """state at the current height: canvas shot, darkness, wireframe cells, layers, label, UI shot"""
    pg = v.pg
    wait_still(pg); pg.wait_for_timeout(2500 if not OFFLINE else 800)
    snap = pg.evaluate(LAYERS, 1500)
    hz = pg.evaluate(HORIZON)
    png = canvas_png(pg)
    SHOTS.mkdir(parents=True, exist_ok=True)
    (SHOTS / f'{v.w}x{v.h}-{name}-canvas.png').write_bytes(png)
    shot(v, name)
    return {'cam': snap['cam'], 'lod': snap['view'] and snap['view']['lod'], 'layers': snap['layers'], 'frames': snap.get('dframes'),
            'kv': snap.get('kv') or {}, 'kvHook': snap.get('kvHook'), 'mode': snap.get('mode'), 'zero_texts': pg.evaluate(VTEXT, ZERO_RX),
            'lum': luminance_stats(png), 'wire': wire_cells(png, hz) if hz else {'ok': None, 'note': 'no view'},
            'horizon': hz, 'label': pg.evaluate(LABEL), 'gb': pg.evaluate(GBFIT, GB_POINTS)}


def zoom_national(v, desktop):
    """the owner's 'zoom out to the whole transmission network': a VIEW/GO command, else climb (E key / rail)"""
    pg = v.pg; how = None
    rx = r'whole (gb|network|grid)|national|zoom out|all of gb|transmission network|overview|\bgb\b'
    for cat_rx in (r'^view\b', r'^go\b'):
        c0 = close_sheets(v)
        cat, new, _ = open_sheet(v, c0, cat_rx, desktop)
        cmd = next((x for x in new if re.search(rx, V2.label(x), re.I) and V2.is_buttonlike(x) and not x['href']), None)
        if cmd:
            v.click(cmd['qa'], 600); close_sheets(v); how = f'{cat and (cat["name"] or cat["text"])} > {V2.label(cmd)[:40]}'
            break
        close_sheets(v)
    if not how:
        pg.mouse.click(v.w / 2, v.h / 3)
        pg.keyboard.down('e'); pg.wait_for_timeout(12000); pg.keyboard.up('e'); how = 'hold E 12 s (no national command found)'
        if pg.evaluate("() => PILOT.camLL().alt") < 100000 and pg.evaluate("() => !!(window.gridatlas && gridatlas.navigate)"):
            pg.evaluate("() => { const c = PILOT.camLL(); return gridatlas.navigate({ lat: 54.2, lon: -2.5 }, { alt: 900000, speed: 'hyper' }).then(() => 1, () => 0); }")
            how += '; then API navigate alt 900 km (shots only, not an owner route)'
    peak = 0
    for _ in range(40):
        c = pg.evaluate("() => PILOT.camLL()"); peak = max(peak, c['alt']); pg.wait_for_timeout(500)
        c2 = pg.evaluate("() => PILOT.camLL()")
        if abs(c2['alt'] - c['alt']) < 50 and c2['alt'] > 50000: break
    return how, peak


# ---------------------------------------------------------------- addendum 1 helpers
LSITE = (51.3330, 0.9130)        # synthetic LiDAR fixture square (FIXTURE, flat 50 m, not real data), as lane ARRIVAL
LSITE_B = (51.3400, 0.9230)      # ~1 km away, same square
GPS_AT = (52.2053, 0.1218)       # mocked device position (Cambridge)


def _txy(lat, lon, z):
    n = 2 ** z; r = math.radians(lat)
    return (lon + 180) / 360 * n, (1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * n


def _ll(x, y, z):
    n = 2 ** z
    return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n)))), x / n * 360 - 180


def lidar_fixture(root):
    val = 50 + 32768
    a = Image.new('RGBA', (256, 256), (int(val) // 256, int(val) % 256, 0, 255))
    b = io.BytesIO(); a.save(b, 'PNG'); png = b.getvalue()
    tx, ty = _txy(*LSITE, 16); cx, cy = int(tx), int(ty)
    tiles = {}
    for y in range(cy - 6, cy + 7):
        for x in range(cx - 6, cx + 7):
            f = root / 'lidar' / 'fx' / '16' / str(x) / f'{y}.png'
            f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(png); tiles[f'16/{x}/{y}'] = len(png)
    n_, w_ = _ll(cx - 6, cy - 6, 16); s_, e_ = _ll(cx + 7, cy + 7, 16)
    idx = {'schema': 'cosmic.lidar-index.v1', 'generated_utc': 'fixture', 'squares': [{
        'id': 'FX', 'bbox': [w_, s_, e_, n_], 'zooms': [16], 'encoding': 'terrarium', 'format': 'png',
        'tiles_url': 'fx/{z}/{x}/{y}.png', 'tiles': tiles,
        'stats': {'16': {'count': len(tiles), 'bytes_total': len(png) * len(tiles), 'bytes_mean': len(png)}},
        'licence': 'OGL-3.0', 'source': {'source': 'FIXTURE (synthetic flat 50 m, not real data)'}}]}
    (root / 'lidar' / 'index.json').write_text(json.dumps(idx))


GEO_SPY = r"""
(() => { window.__geo = { calls: 0, first: null, perm: 0 };
  const G = navigator.geolocation;
  if (G) for (const m of ['getCurrentPosition', 'watchPosition']) { const o = G[m].bind(G);
    G[m] = function () { __geo.calls++; if (__geo.first == null) __geo.first = Math.round(performance.now()); return o.apply(null, arguments); }; }
  if (navigator.permissions && navigator.permissions.query) { const q = navigator.permissions.query.bind(navigator.permissions);
    navigator.permissions.query = function (d) { if (d && d.name === 'geolocation') __geo.perm++; return q(d); }; }
})();
"""

VTEXT = r"""
(rx) => { const re = new RegExp(rx, 'i'), vw = innerWidth, vh = innerHeight, out = [];
  const shown = el => { const r = el.getBoundingClientRect(); if (r.width < 2 || r.height < 2) return false;
    for (let e = el; e; e = e.parentElement) { const c = getComputedStyle(e); if (c.display === 'none' || c.visibility === 'hidden' || +c.opacity < 0.2 || e.hidden) return false; }
    return r.right > 0 && r.bottom > 0 && r.left < vw && r.top < vh; };
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); let n;
  while ((n = w.nextNode())) { const t = n.textContent.replace(/\s+/g, ' ').trim(); if (t && re.test(t) && n.parentElement && shown(n.parentElement)) out.push(t.slice(0, 120)); }
  for (const e of document.querySelectorAll('[aria-label]')) { const t = e.getAttribute('aria-label'); if (re.test(t) && shown(e)) out.push('[aria] ' + t.slice(0, 100)); }
  return [...new Set(out)]; }
"""

WATCH = r"""
async (ms) => { const out = [], t0 = performance.now(), re = /lidar/i;
  const shown = el => { const r = el.getBoundingClientRect(); if (r.width < 2 || r.height < 2) return false;
    for (let e = el; e; e = e.parentElement) { const c = getComputedStyle(e); if (c.display === 'none' || c.visibility === 'hidden' || +c.opacity < 0.2 || e.hidden) return false; } return true; };
  while (performance.now() - t0 < ms) {
    const txt = []; const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); let n;
    while ((n = w.nextNode())) { const t = n.textContent.replace(/\s+/g, ' ').trim(); if (t && re.test(t) && n.parentElement && shown(n.parentElement)) txt.push(t.slice(0, 80)); }
    out.push({ t: Math.round(performance.now() - t0), txt: [...new Set(txt)].slice(0, 4) });
    await new Promise(r => setTimeout(r, 200)); }
  return out; }
"""

SKIP = r"""
() => { const shown = el => { const r = el.getBoundingClientRect(); if (r.width < 2 || r.height < 2) return false;
    for (let e = el; e; e = e.parentElement) { const c = getComputedStyle(e); if (c.display === 'none' || c.visibility === 'hidden' || +c.opacity < 0.2 || e.hidden) return false; } return true; };
  const bs = [...document.querySelectorAll('button,[role=button],a[href]')].filter(shown).filter(b => {
    const l = ((b.getAttribute('aria-label') || '') + ' ' + b.textContent).replace(/\s+/g, ' ');
    let ctx = ''; for (let e = b; e && e !== document.body && ctx.length < 400; e = e.parentElement) ctx = e.textContent;
    return /skip|cancel|load now|now|not now|stop/i.test(l) && /lidar/i.test(l + ' ' + ctx); });
  const names = bs.map(b => ((b.getAttribute('aria-label') || b.textContent) || '').replace(/\s+/g, ' ').trim().slice(0, 40));
  return names; }
"""

CD = re.compile(r'lidar\D{0,20}?([1-5])\b|([1-5])\s*(s|…|\.\.\.)\D{0,20}lidar', re.I)


def countdown_digits(watch):
    seq = []
    for smp in watch:
        for t in smp['txt']:
            m = CD.search(t)
            if m: seq.append((smp['t'], int(m.group(1) or m.group(2)))); break
    return seq


def lidar_tiles(v, t0, t1):
    return [u for t, u in v.reqs if t0 <= t <= t1 and '/lidar/' in u and not u.endswith('index.json')]


def lidar_probe(v, nav):
    """owner addendum: 5 s countdown after arrival before LiDAR loads; moving on cancels it; skip/cancel exists"""
    pg, out = v.pg, {}
    T = lambda: round(time.time() - v._t0, 2)
    r1 = nav({'lat': LSITE[0], 'lon': LSITE[1]}); a1 = T()
    w1 = pg.evaluate(WATCH, 2400)
    out['arrive1'] = {'err': r1.get('err'), 'countdown': countdown_digits(w1), 'texts': sorted({t for s_ in w1 for t in s_['txt']})[:6]}
    out['skip_controls'] = pg.evaluate(SKIP)
    r2 = nav(A); a2 = T()                         # move on before the countdown ends
    pg.wait_for_timeout(6000)
    out['moved_on'] = {'err': r2.get('err'), 'tiles_for_site_after_leaving': len(lidar_tiles(v, a1, T()))}
    r3 = nav({'lat': LSITE_B[0], 'lon': LSITE_B[1]}); a3 = T()
    w3 = pg.evaluate(WATCH, 1200)
    sk = pg.evaluate(SKIP)
    clicked = None
    if sk:
        clicked = pg.evaluate("""(name) => { const b = [...document.querySelectorAll('button,[role=button],a[href]')].find(b => ((b.getAttribute('aria-label') || b.textContent) || '').replace(/\\s+/g, ' ').trim().startsWith(name)); if (b) { b.click(); return true; } return false; }""", sk[0])
    ks = T()
    w4 = pg.evaluate(WATCH, 2000)
    out['skip'] = {'controls': sk, 'clicked': clicked, 'before': countdown_digits(w3), 'after_skip': countdown_digits(w4)[-3:],
                   'tiles_within_3s_of_skip': len(lidar_tiles(v, ks, ks + 3))}
    r5 = nav({'lat': LSITE[0], 'lon': LSITE[1]}); a5 = T()
    w5 = pg.evaluate(WATCH, 9000)
    out['full'] = {'countdown': countdown_digits(w5), 'tiles_before_4.5s': len(lidar_tiles(v, a5, a5 + 4.5)),
                   'tiles_4.5_to_9s': len(lidar_tiles(v, a5 + 4.5, a5 + 9.5)), 'texts_end': w5[-1]['txt'] if w5 else []}
    out['tiles_total'] = len(lidar_tiles(v, 0, 1e9))
    return out


def find_control(v, rx, cats=(r'^go\b', r'^more\b', r'^view\b')):
    desk = v.w >= 900
    for cat_rx in cats:
        c0 = close_sheets(v); cat, new, _ = open_sheet(v, c0, cat_rx, desk)
        hit = next((x for x in new if re.search(rx, V2.label(x), re.I) and not x['href']), None)
        if hit: return hit, (cat['name'] or cat['text']) if cat else cat_rx
    close_sheets(v)
    return None, None


def gps_probe(v, desk):
    pg, out = v.pg, {}
    out['calls_before_tap'] = pg.evaluate("() => window.__geo && __geo.calls")
    if desk:
        v.ctx.grant_permissions(['geolocation']); v.ctx.set_geolocation({'latitude': GPS_AT[0], 'longitude': GPS_AT[1], 'accuracy': 20})
    ctl, where = find_control(v, r'my location|you are here|locate me|\bgps\b|fly to me|current location|my position')
    out['control'] = ctl and f'{where} > {V2.label(ctl)[:50]}'
    if not ctl: return out
    v.click(ctl['qa'], 600)
    if desk:
        c = None
        for _ in range(40):
            c = pg.evaluate("() => PILOT.camLL()")
            if km(c['lat'], c['lon'], *GPS_AT) < 5: break
            pg.wait_for_timeout(400)
        wait_still(pg)
        c = pg.evaluate("() => PILOT.camLL()")
        out['granted'] = {'cam_km_from_device': round(km(c['lat'], c['lon'], *GPS_AT), 2),
                          'you_are_here': pg.evaluate(VTEXT, r'you are here|your location|accuracy|±\s*\d+\s*m'),
                          'follow': pg.evaluate(VTEXT, r'follow') + [V2.label(x) for x in v.census()['controls'] if re.search(r'follow', V2.label(x), re.I)]}
        if not out['granted']['follow']:
            f, w_ = find_control(v, r'follow')
            out['granted']['follow'] = [f'{w_} > {V2.label(f)}'] if f else []
        close_sheets(v)
        v.ctx.clear_permissions()
    else:
        pg.wait_for_timeout(2500)
        out['denied'] = {'texts': pg.evaluate(VTEXT, r'location unknown|location (is )?unavailable|permission|denied')}
        close_sheets(v)
    out['calls_after_tap'] = pg.evaluate("() => window.__geo && __geo.calls")
    return out


COMPASS = r"""
() => { const vw = innerWidth, vh = innerHeight;
  const shown = el => { const r = el.getBoundingClientRect(); if (r.width < 8 || r.height < 8) return false;
    for (let e = el; e; e = e.parentElement) { const c = getComputedStyle(e); if (c.display === 'none' || c.visibility === 'hidden' || +c.opacity < 0.2 || e.hidden) return false; }
    return r.right > 0 && r.bottom > 0 && r.left < vw && r.top < vh; };
  const els = [...document.querySelectorAll('[aria-label*="compass" i],[class*="compass" i],[id*="compass" i],[data-compass]')].filter(shown)
     .filter((e, i, a) => !a.some(o => o !== e && o.contains(e)));
  const sig = e => [e, ...e.querySelectorAll('*')].slice(0, 80).map(x => getComputedStyle(x).transform + '|' + (x.getAttribute && (x.getAttribute('transform') || '')) + '|' + (x.children.length ? '' : x.textContent.trim())).join(';');
  return els.map(e => { const r = e.getBoundingClientRect(); return { sel: e.id ? '#' + e.id : e.tagName.toLowerCase() + '.' + String(e.className && e.className.baseVal !== undefined ? e.className.baseVal : e.className).split(' ')[0],
    label: e.getAttribute('aria-label') || '', x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height), sig: sig(e) }; }); }
"""


def theme_provenance():
    """addendum: SatNav compass/orientation and GPS code vendored verbatim from GridAtlas with repo@sha"""
    js = {f.name: f.read_text(errors='ignore') for f in THEME.glob('*.js')}
    sha = re.compile(r'gridatlas@[0-9a-f]{7,40}', re.I)
    comp = [n for n, t in js.items() if re.search(r'unified-satnav-dock|satnav[-\w]*(compass|orientation|camera)', t, re.I) and sha.search(t)]
    gps = [n for n, t in js.items() if 'watchPosition' in t]
    gps_prov = [n for n in gps if re.search(r'satnav', js[n], re.I) and sha.search(js[n])]
    on_load = [n for n in gps if re.search(r"^(?!.*(click|tap|addEventListener|function)).*navigator\.geolocation\.(watchPosition|getCurrentPosition)", js[n], re.M)]
    return {'compass_vendored_in': comp, 'watchPosition_in': gps, 'gps_vendored_with_sha_in': gps_prov,
            'compass_shas': sorted({m for n in comp for m in sha.findall(js[n])})[:4], 'gps_shas': sorted({m for n in gps_prov for m in sha.findall(js[n])})[:4]}


def compass_probe(v):
    pg = v.pg
    before = pg.evaluate(COMPASS)
    pg.evaluate("() => { PILOT.stop && PILOT.stop(); PILOT.cam.yaw += 1.2; }"); pg.wait_for_timeout(700)
    after = pg.evaluate(COMPASS)
    pg.evaluate("() => { PILOT.cam.yaw -= 1.2; }")
    turned = [b['sel'] for b in before for a in after if a['sel'] == b['sel'] and a['sig'] != b['sig']]
    return {'elements': [{k: b[k] for k in ('sel', 'label', 'x', 'y', 'w', 'h')} for b in before], 'turns_with_heading': turned, 'static': theme_provenance()}


def offline_probe(v, nav, url, desk):
    """'Make available offline': size before download, progress, remove, service worker + Cache Storage, and
    navigate/hyperjump between cached points with the network off (also a reload with the network off)"""
    pg, out = v.pg, {}
    nav(A); wait_still(pg)
    ctl, where = find_control(v, r'make available offline|available offline|offline copy|save for offline|download for offline', (r'^more\b', r'^go\b'))
    out['entry'] = ctl and f'{where} > {V2.label(ctl)[:60]}'
    if not ctl: return out
    after = v.click(ctl['qa'], 1500)
    out['size_text'] = pg.evaluate(VTEXT, r'\b\d+(\.\d+)?\s*(KB|MB|GB)\b|size[: ]+unknown|unknown \(not downloaded\)')[:6]
    out['panel_controls'] = [V2.label(x)[:50] for x in after['controls'] if x['inSheet'] or re.search(r'offline|download|remove|region|km', V2.label(x), re.I)][:20]
    go = next((x for x in after['controls'] if re.search(r'^(make available offline|download|save)', (x['name'] or x['text']).strip(), re.I) and x['qa'] != ctl['qa']), None) \
        or next((x for x in after['controls'] if re.search(r'make available offline', V2.label(x), re.I)), None)
    out['go_button'] = go and V2.label(go)[:50]
    prog = []
    if go:
        v.click(go['qa'], 500)
        for i in range(30):            # up to ~60 s
            t = pg.evaluate(VTEXT, r'\d+\s*%|\d+\s*(of|/)\s*\d+|saved for offline|downloading|could not|failed|error')
            t = [x for x in t if not x.startswith('[aria]') and not re.search(r'news|headline|feed status', x, re.I)]
            if t and (not prog or prog[-1] != t[:2]): prog.append(t[:2])
            if any(re.search(r'saved for offline', x, re.I) for x in t): break
            pg.wait_for_timeout(2000)
    out['progress_seen'] = prog[:12]
    out['saved'] = any(re.search(r'saved for offline', x, re.I) for p_ in prog for x in p_)
    out['remove_control'] = [V2.label(x)[:40] for x in v.census()['controls'] if re.search(r'remove|delete offline|clear offline', V2.label(x), re.I)]
    out['sw'] = pg.evaluate("async () => { const r = navigator.serviceWorker ? await navigator.serviceWorker.getRegistrations() : []; return { regs: r.map(x => x.scope), controller: !!(navigator.serviceWorker && navigator.serviceWorker.controller) }; }")
    out['caches'] = pg.evaluate("async () => { if (!window.caches) return null; const ks = await caches.keys(); const o = {}; for (const k of ks) o[k] = (await (await caches.open(k)).keys()).length; return o; }")
    close_sheets(v)
    if out['saved']:
        v.ctx.set_offline(True)
        try:
            out['offline_hop'] = {k: x for k, x in nav(HOP).items() if k in ('ms', 'err', 'code')}
            out['offline_back'] = {k: x for k, x in nav(A).items() if k in ('ms', 'err', 'code')}
            pg2 = v.ctx.new_page(); e2 = []
            pg2.on('pageerror', lambda e: e2.append(str(e)[:160]))
            try:
                pg2.goto(url, wait_until='load', timeout=30000)
                pg2.wait_for_function("window.PILOT && window.gridatlas && gridatlas.navigate", timeout=30000)
                pg2.wait_for_timeout(3000)
                r = pg2.evaluate(NAV, [HOP, {'speed': 'hyper'}, 30000])
                out['offline_reload'] = {'loaded': True, 'nav_err': r.get('err'), 'ms': r.get('ms'), 'errors': e2[:4]}
            except Exception as e:
                out['offline_reload'] = {'loaded': False, 'why': str(e)[:200]}
            pg2.close()
        finally:
            v.ctx.set_offline(False)
    return out



# ---------------------------------------------------------------- addenda 2 to 4 probes
ZERO_RX = r'(^|[^\d.,])0\s+(UKPN\s+)?(secondar\w*|substations?|lines?|REPD sites?|sites?|landmarks?)\b'

INIT = r"""
(() => {
  window.__qaRes = []; window.__qaFlights = []; window.__qaSubs = null;
  try { new PerformanceObserver(l => { for (const e of l.getEntries()) __qaRes.push([e.startTime, e.name]); }).observe({ type: 'resource', buffered: true }); } catch (e) {}
  const t = setInterval(() => { const P = window.PILOT; if (!P || !P.on) return; clearInterval(t);
    try { P.on('grid:ready', d => { if (d && d.kind === 'subs' && typeof d.count === 'number') window.__qaSubs = d.count; }); } catch (e) {} }, 20);
})();
"""

SUBS_COUNT = r"""
() => { const P = window.PILOT || {}, out = {};
  try { if (P.graph && Array.isArray(P.graph.nodes) && P.graph.nodes.length) out['PILOT.graph.nodes (substations)'] = P.graph.nodes.filter(n => n && n.kind === 'substation').length; } catch (e) {}
  try { if (P.subfind && typeof P.subfind.all === 'function') { const a = P.subfind.all(); const n = Array.isArray(a) ? a.length : (a && typeof a.length === 'number' ? a.length : null); if (n != null) out['PILOT.subfind.all()'] = n; } } catch (e) {}
  try { if (P.zoomout && P.zoomout.stats) { const s = P.zoomout.stats() || {}; for (const k of ['substations', 'subs', 'nSubs', 'subsAll', 'subsTotal']) if (typeof s[k] === 'number') out['PILOT.zoomout.stats().' + k] = s[k]; } } catch (e) {}
  if (typeof window.__qaSubs === 'number') out["grid:ready {kind:'subs'}"] = window.__qaSubs;
  return out; }
"""

VIEWSIG = r"""
() => { const P = window.PILOT || {}; let view = null, src = null;
  try { if (P.view && typeof P.view.get === 'function') { view = P.view.get(); src = 'PILOT.view.get()'; } } catch (e) {}
  try { if (view == null && P.arrival && P.arrival.status) { view = P.arrival.status().view; src = 'PILOT.arrival.status().view'; } } catch (e) {}
  if (view && typeof view === 'object') view = view.name || view.view || JSON.stringify(view).slice(0, 60);
  return { mode: P.mode ? P.mode() : null, view, src, highwayClass: /highway/i.test(document.documentElement.className + ' ' + document.body.className) }; }
"""

LANDMARKS = r"""
() => { const L = window.PILOT && PILOT.landmarks; if (!L) return null;
  const call = (f, ...a) => { try { return typeof L[f] === 'function' ? L[f](...a) : undefined; } catch (e) { return 'threw ' + e; } };
  const slim = r => r && typeof r === 'object' ? ({ ref: r.repd_ref != null ? r.repd_ref : (r.ref != null ? r.ref : r.id), name: r.name,
      technology: r.technology || r.tech || null, mw: r.capacity_mw != null ? r.capacity_mw : (r.mw != null ? r.mw : (r.capacity != null ? r.capacity : null)),
      status: r.status || null }) : r;
  const list = call('list'), sites = call('sites');
  return { list: Array.isArray(list) ? list.map(slim) : list, nSites: Array.isArray(sites) ? sites.length : null,
           thresholds: L.thresholds || null, source: call('source'), keys: Object.keys(L) }; }
"""

# run any expression that returns a Promise (a landmark jump), timed as a flight (H16)
FLY = r"""
async ([expr, tmo]) => { const t0 = performance.now(); let r, err = null;
  try { const p = (new Function('return (' + expr + ')'))();
        r = await Promise.race([Promise.resolve(p), new Promise((_, rej) => setTimeout(() => rej(new Error('qa-timeout')), tmo))]); }
  catch (e) { err = String((e && e.message) || e); }
  const t1 = performance.now(); (window.__qaFlights = window.__qaFlights || []).push([t0, t1]);
  let rec = null; try { rec = JSON.parse(JSON.stringify(r === undefined ? null : r, (k, v) => typeof v === 'function' ? undefined : v)); } catch (e) { rec = String(r); }
  if (rec && typeof rec === 'object') rec = Object.fromEntries(Object.entries(rec).slice(0, 14));
  return { ms: Math.round(t1 - t0), err, rec, cam: PILOT.camLL() }; }
"""

HONESTY = re.compile(r'not live', re.I), re.compile(r'illustrative|public data', re.I), re.compile(r'not a connection study', re.I)
LIVE_CLAIM = re.compile(r'\b(live|real[- ]?time)\s+(data|telemetry|flows?|power ?flows?|grid (status|state)|scada|network (status|state)|operational|status)\b'
                        r'|\boperational telemetry\b|\bscada (data|feed|telemetry|system)\b', re.I)
NEGATION = re.compile(r'\b(not|no|never|without|isn.t|nor)\b[^.;:!?]{0,24}$', re.I)
RELIGIOUS = re.compile(r'\b(god|gods|goddess|holy|divine|sacred|temple|church|prayer|pray|blessed|heaven|hell|deity|worship|scripture)\b', re.I)


def live_claims(texts):
    """visible strings that claim live data (a claim preceded by not/no/never within the clause is honest)"""
    out = []
    for t in texts:
        for m in LIVE_CLAIM.finditer(t):
            if not NEGATION.search(t[:m.start()]): out.append(t[:140]); break
    return out


def honesty_ok(block):
    return all(rx.search(block) for rx in HONESTY)


def js_strings(js):
    """string literals of a script, comments removed (what the page can show)"""
    js = re.sub(r'/\*.*?\*/', '', js, flags=re.S)
    js = re.sub(r'(?m)(^|[^:\'"\\])//[^\n]*', r'\1', js)
    return [m.group(2) for m in re.finditer(r'''(['"`])((?:\\.|(?!\1).){2,}?)\1''', js)]


def wording_scan():
    """static scan of the visible strings in the theme: live/telemetry claims, religious terms, owner first name"""
    files = sorted(THEME.glob('pilot*.js')) + sorted(THEME.glob('gridnav*.js')) + sorted(THEME.glob('compass*.js')) + [THEME / 'pilot.html']
    owner = os.environ.get('OWNER_FIRST_NAME', '').strip()
    own_rx = re.compile(r'\b' + re.escape(owner) + r'\b', re.I) if owner else None
    hits = []
    for f in files:
        if not f.exists(): continue
        txt = f.read_text(errors='ignore')
        strings = js_strings(txt) if f.suffix == '.js' else [re.sub(r'<[^>]+>', ' ', re.sub(r'<!--.*?-->|<script.*?</script>|<style.*?</style>', ' ', txt, flags=re.S))]
        for s in strings:
            for c in live_claims([s]): hits.append({'file': f.name, 'kind': 'live claim', 'text': c[:120]})
            m = RELIGIOUS.search(s)
            if m: hits.append({'file': f.name, 'kind': 'religious term', 'text': m.group(0)})
            if own_rx and own_rx.search(s): hits.append({'file': f.name, 'kind': 'owner first name', 'text': '(set by OWNER_FIRST_NAME)'})
    return {'files': len(files), 'hits': hits[:30], 'n': len(hits)}


def unknown_kv_class_static():
    """lead decision 7: unknown voltage gets a neutral style, never the 33 kV class. Flags class functions that turn a
    missing kV into 0 and then fall through to 33 (e.g. `kv = +kv || 0; ... : 33`)."""
    bad = []
    for f in sorted(THEME.glob('pilot*.js')):
        js = re.sub(r'/\*.*?\*/', '', f.read_text(errors='ignore'), flags=re.S)
        for m in re.finditer(r'function\s+(\w+)\s*\(\s*kv\s*\)\s*\{([^{}]{0,400})\}', js):
            body = m.group(2)
            if re.search(r'\+\s*kv\s*\|\|\s*0', body) and re.search(r':\s*33\s*;?\s*$', body.strip().rstrip(';').strip() + ';') or \
               (re.search(r'\+\s*kv\s*\|\|\s*0', body) and re.search(r':\s*33\b', body) and not re.search(r'unknown|null|isNaN|!kv', body)):
                bad.append(f'{f.name}: {m.group(1)}(kv)')
    return sorted(set(bad))


def honesty_one_tap(v, desk):
    """the full honesty line visible at rest, or after ONE tap on a rest control (info, credit, MORE ...)"""
    pg = v.pg; close_sheets(v)
    L = pg.evaluate(LABEL)
    if honesty_ok(L['block']): return {'where': 'visible at rest', 'text': L['block'][:240]}
    rest = v.census(); tried = []
    cands = [c for c in rest['controls'] if V2.is_buttonlike(c) and not c['href'] and not V2.is_flight(c, rest['vw'])]
    rx = re.compile(r'not live|illustrative|honest|about|info|\bi\b|ⓘ|credit|source|data|more', re.I)
    cands.sort(key=lambda c: (not rx.search(V2.label(c)), not re.search(r'not live|illustrative|about|info|ⓘ', V2.label(c), re.I)))
    for c in cands[:7]:
        try:
            v.click(c['qa'], 900)
        except Exception:
            continue
        L = pg.evaluate(LABEL); txt = ' | '.join(pg.evaluate(VTEXT, r'not live|illustrative|public data|connection study'))
        tried.append(V2.label(c)[:40])
        if honesty_ok(L['block'] + ' | ' + txt):
            close_sheets(v); return {'where': f'one tap: {V2.label(c)[:40]}', 'text': (L['block'] + ' | ' + txt)[:240], 'tried': tried}
        close_sheets(v)
    return {'where': None, 'tried': tried, 'rest_text': L['block'][:200]}


def lidar_in_flight(pg):
    """LiDAR tile requests (resource timing) whose start falls inside any recorded flight/jump window"""
    d = pg.evaluate("() => ({ res: (window.__qaRes || []).filter(r => /\\/lidar\\//.test(r[1]) && !/index\\.json/.test(r[1])), fl: window.__qaFlights || [] })")
    inside = [u for t, u in d['res'] if any(a - 50 <= t <= b for a, b in d['fl'])]
    return {'flights': len(d['fl']), 'flight_s': round(sum(b - a for a, b in d['fl']) / 1000, 1), 'lidar_tiles_total': len(d['res']),
            'lidar_tiles_in_flight': len(inside), 'examples': inside[:5]}


def place(v, p, alt=230, pitch=None, dist=None):
    o = {'alt': alt, 'instant': True}
    if pitch is not None: o['pitch'] = pitch
    if dist is not None: o['dist'] = dist
    return v.pg.evaluate("([p, o]) => PILOT.flyTo(p.lat, p.lon, o).then(() => 1, () => 0)", [p, o])


def view_controls(v, desk):
    c0 = close_sheets(v); _, new, _ = open_sheet(v, c0, r'^view\b', desk)
    return new


def choose_pure_dark(v, desk):
    """the pure-dark Highway choice in VIEW (addendum 4): a dark/night/wire control, else the plain Highway radio"""
    new = view_controls(v, desk)
    pick = next((x for x in new if re.search(r'dark|night|wire', V2.label(x), re.I) and not re.search(r'sat|street|lightning|focus|halo', V2.label(x), re.I)), None) \
        or next((x for x in new if re.fullmatch(r'\s*(grid\s+)?highway\s*', V2.label(x), re.I)), None) \
        or next((x for x in new if HWY.search(V2.label(x)) and not re.search(r'sat|street', V2.label(x), re.I)), None)
    info = {'view_items': [V2.label(x)[:40] for x in new][:30], 'choice': pick and V2.label(pick)[:40]}
    if pick:
        v.click(pick['qa'], 1200)
    close_sheets(v)
    info['after'] = v.pg.evaluate(VIEWSIG)
    return info


def landmark_probe(v, nav, desk):
    pg, out = v.pg, {}
    out['api'] = pg.evaluate(LANDMARKS)
    nav(HOP); wait_still(pg); pg.wait_for_timeout(2500); out['sig_before'] = pg.evaluate(VIEWSIG)
    nav(A); wait_still(pg); pg.wait_for_timeout(2500); out['sig_ordinary'] = pg.evaluate(VIEWSIG)
    api = out['api'] or {}
    ref = CLEVE_HILL[0]
    exprs = []
    if 'go' in api.get('keys', []): exprs.append(f"PILOT.landmarks.go('{ref}')")
    exprs.append(f"window.gridatlas.navigate('repd:{ref}', {{ speed: 'hyper', source: 'landmark' }})")
    for e in exprs:
        r = pg.evaluate(FLY, [e, 30000]); out.setdefault('jump', []).append({'expr': e, 'err': r['err'], 'ms': r['ms']})
        if not r['err']: break
    wait_still(pg); pg.wait_for_timeout(3000)
    c = pg.evaluate("() => PILOT.camLL()")
    out['cam_km_from_cleve_hill'] = round(km(c['lat'], c['lon'], CLEVE_HILL[1], CLEVE_HILL[2]), 2)
    out['sig_landmark'] = pg.evaluate(VIEWSIG)
    out['repd_credit'] = pg.evaluate(VTEXT, r'\bREPD\b')[:4]
    shot(v, 'landmark-cleve-hill')
    if api:
        a = pg.evaluate("() => { try { const s = PILOT.landmarks.next(); return s && typeof s.then === 'function' ? 'promise' : JSON.stringify(s || null).slice(0, 160); } catch (e) { return 'threw ' + e; } }")
        pg.wait_for_timeout(1500); wait_still(pg)
        c2 = pg.evaluate("() => PILOT.camLL()")
        out['next'] = {'returned': a, 'moved_km': round(km(c['lat'], c['lon'], c2['lat'], c2['lon']), 2)}
        b = pg.evaluate("() => { try { const s = PILOT.landmarks.prev(); return s && typeof s.then === 'function' ? 'promise' : JSON.stringify(s || null).slice(0, 160); } catch (e) { return 'threw ' + e; } }")
        out['prev'] = {'returned': b}
    nx = [V2.label(x)[:40] for x in v.census()['controls'] if re.search(r'(next|prev).*landmark|landmark.*(next|prev)', V2.label(x), re.I)]
    c0 = close_sheets(v); _, gon, _ = open_sheet(v, c0, r'^go\b', desk)
    out['go_landmark_items'] = [V2.label(x)[:40] for x in gon if re.search(r'landmark', V2.label(x), re.I)][:8]
    out['go_nextprev'] = nx + [V2.label(x)[:40] for x in gon if re.search(r'next|prev', V2.label(x), re.I) and re.search(r'landmark', V2.label(x), re.I)]
    close_sheets(v)
    nav(A); wait_still(pg)
    return out


def secondaries_outside(v, desk):
    """at Drax (outside UKPN): what the SUBS sheet and the screen say about secondaries"""
    pg = v.pg
    rest = pg.evaluate(VTEXT, r'secondar')
    c0 = close_sheets(v); _, new, _ = open_sheet(v, c0, r'^subs\b', desk)
    sheet = pg.evaluate(VTEXT, r'secondar')
    zero = pg.evaluate(VTEXT, ZERO_RX)
    close_sheets(v)
    api = pg.evaluate("() => { const U = window.PILOT && PILOT.ukpn; if (!U) return null; const o = {}; for (const k of ['count', 'loaded', 'covers', 'inArea']) if (typeof U[k] === 'function') { try { o[k] = k === 'covers' || k === 'inArea' ? U[k](53.736, -0.996) : U[k](); } catch (e) { o[k] = 'threw'; } } return o; }")
    return {'rest': rest[:6], 'subs_sheet': sheet[:8], 'zero_texts': zero[:6], 'ukpn_api': api}


GRID_OFF = r"""
() => { const shown = el => { const r = el.getBoundingClientRect(); if (r.width < 2 || r.height < 2) return false;
    for (let e = el; e; e = e.parentElement) { const c = getComputedStyle(e); if (c.display === 'none' || c.visibility === 'hidden' || e.hidden) return false; } return true; };
  const lab = e => ((e.getAttribute('aria-label') || '') + ' ' + e.textContent).replace(/\s+/g, ' ').trim();
  const on = [...document.querySelectorAll('[role=switch][aria-checked=true],[aria-pressed=true],input[type=checkbox]:checked,[role=checkbox][aria-checked=true]')]
    .filter(e => /\bkv\b|substation|grid lines?|power lines?|pylon|tower/i.test(lab(e)) && !/repd|lightning|ukpn|secondar|vicinity|find|satellite|street|highway/i.test(lab(e)));
  if (on[0]) on[0].click(); return on.slice(0, 1).map(e => lab(e).slice(0, 50)); }   // one per round: mirrored switches (sheet chip + module row) flip each other
"""
GRID_LEFT_ON = r"""
() => [...document.querySelectorAll('[role=switch][aria-checked=true],[aria-pressed=true],input[type=checkbox]:checked')]
   .map(e => ((e.getAttribute('aria-label') || '') + ' ' + e.textContent).replace(/\s+/g, ' ').trim()).filter(t => /\bkv\b|substation|grid lines?/i.test(t) && !/repd|ukpn|secondar|lightning/i.test(t)).map(t => t.slice(0, 50))
"""
LINE_LAYERS = r'^(places|grid|grid-subs|lines3d[-\w]*|darkfx|darkfx-nodes|dark-grid|dark-halo|zoom-wide)$|highway|tower|pylon|catenar'
# Owner addendum 5: "no implied or infill towers", no "drawn raised". The caption this rule was written against read
# "Towers: assumed at mapped vertices, infill and shape estimated." Any of its three claims is caught on its own: towers
# assumed (with or without a colon), infill, tower shape or sag estimated. Taking out one word does not pass it.
TOWER_INFER = re.compile(r'estimated towers?|infill|implied towers?|towers?\W{0,3}(are\s+|were\s+)?assumed|assumed towers?|drawn raised'
                         r'|towers?\b[^.;]{0,60}\bshape\s+(is\s+|are\s+)?estimated|\b(tower )?shapes? and sag (are\s+)?estimated', re.I)
NOT_RECORDED = 'overhead or underground: not recorded'


def tower_inference_static():
    """addendum 5: no tower drawn or claimed where none is mapped. Scans the visible strings (string literals, comments
    removed) and the drawing code of the theme for implied / estimated / infill / assumed towers and "drawn raised";
    reports file:line against the original file. Also whether any card says "overhead or underground: not recorded"."""
    hits, said = [], []
    for f in sorted(THEME.glob('pilot*.js')) + [THEME / 'pilot.html']:
        if not f.exists(): continue
        raw = f.read_text(errors='ignore')
        code = re.sub(r'/\*.*?\*/', lambda m: re.sub(r'[^\n]', ' ', m.group(0)), raw, flags=re.S)
        code = re.sub(r'(?m)(^|[^:\'"\\])//[^\n]*', r'\1', code)
        for m in TOWER_INFER.finditer(code):
            hits.append(f'{f.name}:{code.count(chr(10), 0, m.start()) + 1}: {m.group(0)}')
        if NOT_RECORDED in raw.lower(): said.append(f.name)
    return {'hits': hits[:30], 'not_recorded_in': said}


def grid_all_off(v, desk):
    """addendum 5: the owner's route, GRID sheet -> every voltage and substation switch off; then nothing grid draws,
    at central London street level and at the tour place where the core 'places' layer builds its towers"""
    pg, out = v.pg, {}
    c0 = close_sheets(v); cat, new, _ = open_sheet(v, c0, r'^grid\b', desk)
    out['grid_category'] = bool(cat); turned = []
    for _ in range(12):
        t = pg.evaluate(GRID_OFF); turned += t
        if not t: break
        pg.wait_for_timeout(400)
    out['switched_off'] = turned; out['left_on'] = pg.evaluate(GRID_LEFT_ON)
    close_sheets(v)
    tp = pg.evaluate("() => { const w = window.__pilot; try { const p = w && w.place && w.place(); return p ? { lat: p.lat, lon: p.lon, towers: w.towers ? w.towers() : null, name: p.name || p.title || null } : null; } catch (e) { return null; } }")
    out['tour_place'] = tp
    for name, p in (('central London street', A), ('tour place', tp)):
        if not p: continue
        place(v, {'lat': p['lat'], 'lon': p['lon']}, alt=230)
        wait_still(pg); pg.wait_for_timeout(2500)
        snap = pg.evaluate(LAYERS, 1500)
        lines = {l['id']: l['ops'] for l in snap['layers'] if l['ops'] and re.search(LINE_LAYERS, l['id'], re.I)}
        kv = {k: sum(d.values()) for k, d in (snap.get('kv') or {}).items() if sum(d.values())}
        out[name] = {'line_layer_ops': lines, 'kv_coloured_ops': kv, 'places_ops': sum(l['ops'] for l in snap['layers'] if l['id'] == 'places')}
        shot(v, 'grid-all-off-' + name.replace(' ', '-'))
    return out


VIEW_LOOK = r"""
() => { const lum = c => { const m = /rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)(?:[,\s/]+([\d.]+))?/.exec(c || ''); if (!m) return null;
    const a = m[4] == null ? 1 : +m[4]; return { l: (0.2126 * m[1] + 0.7152 * m[2] + 0.0722 * m[3]) / 255, a }; };
  const shown = el => { const r = el.getBoundingClientRect(); if (r.width < 8 || r.height < 8) return false;
    for (let e = el; e; e = e.parentElement) { const c = getComputedStyle(e); if (c.display === 'none' || c.visibility === 'hidden' || e.hidden) return false; } return true; };
  const out = { light_text: [], light_surfaces: [] };
  for (const e of document.querySelectorAll('button,[role=button],[role=tab],[role=switch],[role=radio],#hud,[data-p-zone],.p-sheet,[role=dialog]')) { if (!shown(e)) continue;
    const c = getComputedStyle(e), t = lum(c.color), b = lum(c.backgroundColor), name = (e.getAttribute('aria-label') || e.textContent || e.id || '').replace(/\s+/g, ' ').trim().slice(0, 30);
    if (b && b.a >= 0.35 && b.l > 0.55) out.light_surfaces.push(name + ' bg ' + c.backgroundColor);
    if (t && t.l < 0.35 && (e.textContent || '').trim()) out.light_text.push(name + ' text ' + c.color); }
  out.light_surfaces = out.light_surfaces.slice(0, 8); out.light_text = out.light_text.slice(0, 8);
  out.body_bg = getComputedStyle(document.body).backgroundColor; out.mode = window.PILOT && PILOT.mode ? PILOT.mode() : null; return out; }
"""
OSM_TILES = re.compile(r'tile\.openstreetmap\.org', re.I)
CARTO = re.compile(r'cartocdn\.com|(?:^|[./])carto\.com', re.I)
ESRI_IMAGERY = re.compile(r'server\.arcgisonline\.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/', re.I)
FIFTY_MILES_KM = 80.467                             # owner addendum 10: one named constant
MACH1_MS = 1235 / 3.6                               # 343 m/s
SHORT_LEG_SPEED_CAP_MS = None                       # RELAY-1841: no speed cap at or under 50 miles (coordinator's working rule; the
                                                    # owner may overrule: set this to a speed in m/s, for example MACH1_MS)


def band_lum(png, y0f, y1f):
    im = Image.open(io.BytesIO(png)).convert('L'); W, H = im.size
    y0, y1 = int(max(0, min(1, y0f)) * H), int(max(0, min(1, y1f)) * H)
    if y1 - y0 < 2: return None
    c = im.crop((0, y0, W, y1)); h = c.histogram(); n = sum(h)
    return round(sum(i * x for i, x in enumerate(h)) / n, 1)


def views_dark_probe(v, desk):
    """addenda 7, 8: every VIEW choice keeps the chrome, the sky and the bare ground beyond the tiles dark; no OSM street
    tiles are offered; Map uses locally toned Esri imagery with its credit line (11 December owner order)"""
    pg, out = v.pg, {'views': {}}
    place(v, A, alt=230)
    new = view_controls(v, desk)
    names = [V2.label(x) for x in new if re.search(r'^(highway|satellite|sat|street|map|dark|light|carto|voyager|positron)\b|map view|satellite view|street view|map style', V2.label(x), re.I)
             and not re.search(r'focus|radius|wire|effects|ticker|whole|flight', V2.label(x), re.I)]
    out['choices'] = names[:12]
    close_sheets(v)
    req0 = len(v.reqs)
    for nm in names[:8]:
        new = view_controls(v, desk)
        x = next((c for c in new if V2.label(c) == nm), None)
        if not x: close_sheets(v); continue
        view_req0 = len(v.reqs)
        v.click(x['qa'], 1500); close_sheets(v); pg.wait_for_timeout(2500)
        hz = pg.evaluate(HORIZON) if pg.evaluate("() => !!window.__qa") else None
        png = canvas_png(pg); full = pg.screenshot()
        hy = (hz['hy'] + max(0, hz['dipPx'])) / hz['h'] if hz else None
        look = pg.evaluate(VIEW_LOOK)
        r = {'mode': look['mode'], 'sky': band_lum(png, 0.0, (hy - 0.02) if hy and hy > 0.05 else 0.06),
             'beyond_tiles': band_lum(png, hy + 0.005, hy + 0.05) if hy and 0 < hy < 0.9 else None,
             'bottom_row': band_lum(full, 0.92, 1.0), 'light_surfaces': look['light_surfaces'], 'light_text': look['light_text'],
             'credit': pg.evaluate(VTEXT, r'carto|openstreetmap|esri|imagery|©')[:4]}
        r['esri_requests'] = sum(bool(ESRI_IMAGERY.search(u)) for _, u in v.reqs[view_req0:])
        r['dark'] = (r['sky'] is None or r['sky'] <= 70) and (r['beyond_tiles'] is None or r['beyond_tiles'] <= 90) and r['bottom_row'] <= 120 and not r['light_surfaces'] and not r['light_text']
        out['views'][nm[:30]] = r
        shot(v, 'view-' + re.sub(r'\W+', '-', nm[:20]).strip('-').lower())
    reqs = [u for _, u in v.reqs[req0:]]
    out['osm_tile_requests'] = len([u for u in reqs if OSM_TILES.search(u)])
    out['carto_requests'] = len([u for u in reqs if CARTO.search(u)])
    out['carto_styles'] = sorted({m.group(1) for u in reqs for m in [re.search(r'cartocdn\.com/([\w_]+)/', u)] if m})
    out['street_offered'] = [n for n in names if re.search(r'street', n, re.I)]
    # back to the default view for anything after
    new = view_controls(v, desk); x = next((c for c in new if re.search(r'^\s*(satellite|sat)\b', V2.label(c), re.I)), None)
    if x: v.click(x['qa'], 800)
    close_sheets(v)
    return out


SCEN = {}


def scenario(browser, url, w, h):
    key = (w, h)
    if key in SCEN: return SCEN[key]
    desk = w >= 900
    v = new_view(browser, url, w, h); out = {'errors': v.errors}
    v.ctx.add_init_script(GEO_SPY); v.ctx.add_init_script(INIT)
    v.reqs = []; t_start = time.time(); v._t0 = t_start
    v.ctx.on('request', lambda r: v.reqs.append((round(time.time() - t_start, 2), r.url)))
    open_page(v); rest0 = rest_census(v); out['rest_default'] = rest0
    out['default_state'] = v.pg.evaluate(STATE)
    out['default_sig'] = v.pg.evaluate(VIEWSIG)
    out['geo_calls_on_load'] = v.pg.evaluate("() => window.__geo ? __geo.calls : null")
    out['geo_perm_queries_on_load'] = v.pg.evaluate("() => window.__geo ? __geo.perm : null")
    shot(v, 'rest-default')
    _, go_new, cats = open_sheet(v, rest0, r'^go\b', desk)
    out['cats_default'] = [c['name'] or c['text'] for c in cats]
    out['go_items'] = [V2.label(x)[:50] for x in go_new][:40]
    out['go_jump'] = [V2.label(x)[:50] for x in go_new if re.search(r'node|jump|highway|substation|postcode|grid ref', V2.label(x), re.I)
                      or x['tag'] in ('input', 'textarea')]
    close_sheets(v)
    out['view_items_default'] = [V2.label(x)[:50] for x in view_controls(v, desk)][:40]
    close_sheets(v)
    c0 = v.census(); _, more_new, _ = open_sheet(v, c0, r'^more\b', desk)
    out['more_items'] = [V2.label(x)[:50] for x in more_new][:40]
    close_sheets(v)
    out['honesty_tap'] = honesty_one_tap(v, desk)
    # addendum 4: the default composition is measured as loaded; nothing is switched on before the street view
    out['enable'] = {'method': 'default (as loaded)', 'state': out['default_state']}
    out['rest_on'] = rest0
    out['cats_on'] = out['cats_default']
    v.pg.evaluate(PROBE)
    api = v.pg.evaluate("() => ({ g: typeof (window.gridatlas && gridatlas.navigate), p: typeof (window.PILOT && PILOT.gridatlas && PILOT.gridatlas.navigate),"
                        " n: typeof (window.node && node.gridatlas && node.gridatlas.navigate), same: !!(window.gridatlas && window.PILOT && PILOT.gridatlas && PILOT.gridatlas.navigate === gridatlas.navigate),"
                        " keys: window.gridatlas ? Object.keys(gridatlas) : [] })")
    out['api'] = api
    has_nav = api['g'] == 'function'
    nav = (lambda t, o=None, tmo=30000: v.pg.evaluate(NAV, [t, o or {'speed': 'hyper'}, tmo])) if has_nav else \
          (lambda t, o=None, tmo=30000: (place(v, t) if isinstance(t, dict) else None, {'err': 'no window.gridatlas.navigate'})[1])
    # street level, London, default composition
    out['navA'] = nav(A)
    out['street'] = height_view(v, 'street')
    out['imagery_requests_by_street'] = len([u for _, u in v.reqs if IMAGERY.search(u)])
    out['compass'] = compass_probe(v)
    out['gps'] = gps_probe(v, desk)
    if has_nav:
        out['lidar'] = lidar_probe(v, nav)
    out['hop'] = nav(HOP) if has_nav else None
    out['navB'] = nav(B) if has_nav else None
    if has_nav:
        wait_still(v.pg)
        out['outside_ukpn'] = secondaries_outside(v, desk)
        out['links_at_B'] = v.pg.evaluate(LINKS)
        out['cam_at_B'] = v.pg.evaluate("() => PILOT.camLL()")
        out['navB_back'] = nav(A, {'speed': 'fast'})
        out['nav_name'] = nm = nav('Drax')
        if nm.get('code') == 'AMBIGUOUS' and nm.get('candidates'):
            out['nav_name_pick'] = nm = nav(nm['candidates'][0]['id'])
        rid = nm.get('rec', {}).get('id') if isinstance(nm.get('rec'), dict) else None
        out['nav_id'] = nav(rid) if rid else {'err': 'name lookup gave no record id'}
        out['step_next'] = v.pg.evaluate(STEP, [1, {'speed': 'hyper'}, 20000])
        out['step_prev'] = v.pg.evaluate(STEP, [-1, {'speed': 'hyper'}, 20000])
        out['nav_gridref'] = nav(GRIDREF[0])
        out['nav_postcode'] = nav(POSTCODE[0]) if not OFFLINE else {'err': 'offline: skipped'}
        out['nav_bad'] = nav('zzqq-no-such-node-999', {'speed': 'hyper'}, 12000)
        out['nav_opts'] = {s: nav(A if i % 2 else HOP, {'speed': s, 'via': via}) for i, (s, via) in enumerate((('fast', 'arc'), ('normal', 'arc'), ('hyper', 'network')))}
        out['nextprev_api'] = v.pg.evaluate("() => { const g = window.gridatlas || {}, P = window.PILOT || {}; return ['step','next','prev','previous','nextNode','prevNode','neighbours','neighbors','along']"
                                            ".filter(k => typeof g[k] === 'function' || (P.gridatlas && typeof P.gridatlas[k] === 'function') || (P.highway && typeof P.highway[k] === 'function')); }")
        out['landmarks'] = landmark_probe(v, nav, desk)
        out['offline'] = offline_probe(v, nav, url, desk)
    else:
        out['links_at_B'] = v.pg.evaluate(LINKS); out['cam_at_B'] = None
    # regional height over the Thames estuary (London, Essex, Kent)
    place(v, REGIONAL, alt=REGIONAL_ALT, pitch=-0.9)
    out['regional'] = height_view(v, 'regional')
    # mid-air
    v.pg.evaluate("([p]) => PILOT.flyTo(p.lat, p.lon, { alt: 4000, dist: 9000, pitch: -0.32, instant: true }).then(() => 1, () => 0)", [A])
    out['mid'] = height_view(v, 'midair')
    t0 = v.pg.evaluate("() => performance.now()")
    how, peak = zoom_national(v, desk)
    v.pg.evaluate("([a]) => { (window.__qaFlights = window.__qaFlights || []).push([a, performance.now()]); }", [t0])
    out['national_how'], out['national_peak_alt'] = how, peak
    out['national'] = height_view(v, 'national')
    out['subs_count'] = v.pg.evaluate(SUBS_COUNT)
    nx = []
    for cat_rx in (r'^go\b', r'^view\b'):
        c0 = close_sheets(v); _, new, _ = open_sheet(v, c0, cat_rx, desk)
        nx += [V2.label(x)[:40] for x in new if re.search(r'next|prev', V2.label(x), re.I) and re.search(r'node|substation|highway|›|‹|→|←|along', V2.label(x), re.I)]
        if cat_rx == r'^view\b':
            out['view_items_on'] = [V2.label(x)[:40] for x in new][:40]
    close_sheets(v)
    out['nextprev_ui'] = nx
    out['lidar_flight'] = lidar_in_flight(v.pg)
    # the pure-dark Highway choice (H1), measured last so it does not change the default composition above
    out['dark_choice'] = choose_pure_dark(v, desk)
    place(v, A, alt=230)
    out['street_dark'] = height_view(v, 'street-pure-dark')
    v.pg.evaluate("([p]) => PILOT.flyTo(p.lat, p.lon, { alt: 4000, dist: 9000, pitch: -0.32, instant: true }).then(() => 1, () => 0)", [A])
    out['mid_dark'] = height_view(v, 'midair-pure-dark')
    # reverse hand-off: open Drone View with the GridAtlas link's parameters
    cands = []
    for a in (out['links_at_B'] or {}).get('anchors', []) + [{'href': x, 'text': k} for k, x in ((out['links_at_B'] or {}).get('api') or {}).items() if isinstance(x, str) and x.startswith('http')]:
        la, lo, pr = params_latlon(a['href'])
        if la is not None:
            cands.append({**a, 'lat': la, 'lon': lo, 'km_to_B': round(km(la, lo, B['lat'], B['lon']), 2), 'params': pr})
    cands.sort(key=lambda c: c['km_to_B'])
    out['handoff_candidates'] = cands[:6]
    if cands and cands[0]['km_to_B'] <= 3:
        from urllib.parse import urlsplit
        u = urlsplit(cands[0]['href'])
        base = url.split('#')[0]
        q = u.query + (('&' if u.query else '') + u.fragment.lstrip('#/') if u.fragment and '=' in u.fragment else '')
        back = base + ('&' if '?' in base else '?') + q
        pg2 = v.ctx.new_page(); errs2 = []
        pg2.on('pageerror', lambda e: errs2.append(str(e)[:200]))
        pg2.goto(back, wait_until='load')
        try:
            pg2.wait_for_function("window.PILOT && PILOT.camLL", timeout=SETTLE * 3)
        except Exception:
            pass
        pg2.wait_for_timeout(SETTLE)
        c = None
        for _ in range(30):
            c = pg2.evaluate("() => PILOT.camLL()"); pg2.wait_for_timeout(400)
            c2 = pg2.evaluate("() => PILOT.camLL()")
            if km(c['lat'], c['lon'], c2['lat'], c2['lon']) < 0.01 and abs(c['alt'] - c2['alt']) < 2: break
        out['reverse'] = {'url': back, 'cam': c, 'km_to_link_place': round(km(c['lat'], c['lon'], cands[0]['lat'], cands[0]['lon']), 2),
                          'highway_state': pg2.evaluate(STATE), 'errors': errs2}
        pg2.close()
    out['imagery_requests_total'] = len([u for _, u in v.reqs if IMAGERY.search(u)])
    out['views_dark'] = views_dark_probe(v, desk)
    out['grid_off'] = grid_all_off(v, desk)        # last: it switches the GRID layers off (stored by the page)
    v.ctx.close()
    SCEN[key] = out
    return out


@pytest.fixture(params=[pytest.param(s, marks=browser_rule) for s in SIZES], ids=IDS)
def sc(request):
    if NO_BROWSER or BROWSER_MISSING: pytest.skip('browser rule: no browser in this run')    # second guard, should the mark ever be lost
    browser, base_url = request.getfixturevalue('browser'), request.getfixturevalue('base_url')   # only now: no browser starts for a skipped rule
    w, h = request.param
    s = scenario(browser, base_url, w, h)
    s['_size'] = f'{w}x{h}'; s['_w'] = w
    return s


# ---------------------------------------------------------------- verdicts
# EXPECTED against BROKEN. A check that fails while the package that builds it has not landed is an EXPECTED failure:
# it names the package, pytest reports it as xfail, and it does not turn a train gate red. A check that fails once its
# package is in the tree is a BROKEN rule: pytest reports it as failed. QA_STRICT=1 (the release gate to testers) fails
# both. The two tables below are the register of expected failures; keep them current.
#   MARKS    a package has landed when its own mark is in the tree: a file, and a pattern only that package adds. Read
#            from the tree itself, so it works in any checkout.
#   WAITING  packages with no mark known that have not landed. One of these has landed once a commit in the tree's
#            history names it, as a train commit does ("Drone View views (WP13, owner addenda 6-8): ...").
# A package in neither table counts as landed, so a failure there is BROKEN: the safe side.
MARKS = {
    'WP13': ('pilot-view.js', r'.'),                      # views, always dark, CARTO only (addenda 6 to 8)
    'WP14': ('pilot-budget.js', r'takeThin'),             # phone budget v2: thin strokes reserved at every height
    'WP28': ('pilot-stick.js', r'settleStart\('),         # release means hover
    'N1': ('pilot.js', r'/\*LAW:BEGIN\*/'),               # the speed law; FAST is held, never latched
    'WP12B': ('pilot-hyperjump.js', r'\bP\.flyTo\s*=\s*\w'),   # one clock: every flight through the one profile
    'B11': ('pilot-zoomout.js', r'THIN_KINDS'),           # 132 and 66 kV from height
    'A7': ('pilot-budget.js', r'takeEven'),               # the level-of-detail law
    'WP15B': ('pilot-lines3d.js', r'\bP\.seen\s*='),      # PILOT.seen; tower markers only where seen
    'N4': ('pilot-pylons.js', r'.'),                      # pylons that rise
    'B01': ('pilot-hyperjump.js', r'ESTIMATE_NOTE'),      # Next and Previous on substations; its hops say "straight-line estimate, not a route"
    'WP22': ('pilot-fuse.js', r'.'), 'A5': ('pilot-fuse.js', r'.'),   # hand-off both ways with GridAtlas
    'A9': ('test_gridnav_parity.py', r'(?im)^def test_(?:\w*_)?g1(?:_\w*)?\('),   # journey G1 side by side
    'WP30': ('../../../docs/testers/GO-NO-GO.md', r'.'),  # the go or no-go checklist
}
WAITING = {'WP26', 'WP27', 'WP36',                        # honesty line one tap away; SatNav provenance; offline pack
           'N2', 'N3', 'N5', 'A4', 'A6', 'A10',           # height; arrival; labels and the hand; map hand; ground to the horizon; synthesis
           'D3'}                                          # the Go to overview map on CARTO dark (RELAY-1939)
_HIST = None


def _history():
    """commit subjects of the tree under test (None when there is no usable history: not a git tree, or a shallow one)"""
    global _HIST
    if _HIST is None:
        try:
            shallow = subprocess.run(['git', '-C', str(THEME), 'rev-parse', '--is-shallow-repository'], capture_output=True, text=True, timeout=10).stdout.strip()
            r = subprocess.run(['git', '-C', str(THEME), 'log', '--format=%s', '-n', '800'], capture_output=True, text=True, timeout=20)
            _HIST = r.stdout.splitlines() if r.returncode == 0 and shallow != 'true' and len(r.stdout.splitlines()) >= 20 else False
        except Exception:
            _HIST = False
    return _HIST or None


def landed(pid):
    """has this package landed in the tree under test?"""
    if pid in MARKS:
        f, rx = MARKS[pid]; f = THEME / f
        return f.exists() and re.search(rx, f.read_text(errors='ignore')) is not None
    if pid in WAITING:
        h = _history()
        return bool(h) and any(re.search(r'(?<![\w@])(?<!for )' + re.escape(pid) + r'(?![\w-])', x) for x in h)
    return True


def waiting(pkg):
    """the packages a check's label names that have not landed, e.g. 'B11+WP15B' -> ['WP15B']"""
    return [x for x in re.findall(r'[A-Z]{1,3}-?[0-9]{1,2}B?', str(pkg)) if not landed(x)]


def chk(name, ok, pkg, built=None, **detail):
    """one check of a rule: pkg = the package that builds or owns it. built: True = its feature is in the tree (a failure
    is a broken rule), False = not yet (a failure is expected); left out, it is read from MARKS and WAITING."""
    wait = waiting(pkg) if built is None else []
    b = (not wait) if built is None else bool(built)
    return {'check': name, 'ok': bool(ok), 'pkg': pkg, 'built': b, **({'waiting_for': wait} if wait else {}), **detail}


def verdict(rule, size, checks, detail=None):
    bad = [c for c in checks if not c['ok']]
    broken = [c for c in bad if c['built']]
    pending = [c for c in bad if not c['built']]
    status = 'pass' if not bad else 'fail' if (broken or STRICT) else 'xfail'
    pk = sorted({w for c in pending for w in (c.get('waiting_for') or [c['pkg']])})
    blind = bool(broken) and all(c['check'].startswith('NOT MEASURED') for c in broken)     # the test could not measure: its own fault, never a pass
    RESULTS.setdefault(rule, {})[size] = {'status': status, 'pass': status == 'pass', 'class': 'pass' if not bad else 'not measured' if blind else 'broken' if broken else 'expected',
                                          'checks': checks, 'detail': detail, 'pending_packages': pk, 'waiting_for': pk,
                                          'kind': 'no browser' if size == NB else 'browser',
                                          'data': 'the tree\'s own code (no browser, no data files)' if size == NB else 'live page' if LIVE else 'local mirror'}
    if status == 'pass': return
    names = lambda cs: '; '.join(f"{c['check']} ({c['pkg']})" for c in cs)
    exp = f'EXPECTED, not a broken rule: waiting for {", ".join(pk)} :: {names(pending)}' if pending else ''
    if status == 'xfail':
        pytest.xfail(exp[:1100])
    if broken:
        msg = (f'{rule} @ {size}: {names(broken)}' if blind else f'BROKEN: {rule} @ {size}: {names(broken)}') + (f' | also {exp}' if exp else '')
    else:
        msg = f'{exp} | failed here only because this is a strict run (QA_STRICT=1): {rule} @ {size}'
    pytest.fail(msg[:1800] + ' :: ' + json.dumps({'checks': checks, 'detail': detail}, default=str)[:2400], pytrace=False)


def tree_sha():
    try:
        return subprocess.run(['git', '-C', str(THEME), 'rev-parse', '--short', 'HEAD'], capture_output=True, text=True, timeout=10).stdout.strip() or None
    except Exception:
        return None


def finish_run():
    RESULTS['_meta'] = {'tree': str(COSMIC), 'sha': tree_sha(), 'dirty': None, 'sizes': IDS, 'strict': STRICT,
                        'data': 'live page ' + LIVE if LIVE else f'local mirror ({GA_MIRROR}) for the GridAtlas hosts; other hosts blocked by the sandbox proxy',
                        'utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
    try:
        RESULTS['_meta']['dirty'] = bool(subprocess.run(['git', '-C', str(THEME), 'status', '--porcelain', '--', '.'], capture_output=True, text=True, timeout=10).stdout.strip())
    except Exception:
        pass
    try:
        OUT.parent.mkdir(parents=True, exist_ok=True); OUT.write_text(json.dumps(RESULTS, indent=1, default=str))
    except Exception:
        pass
    if RUNMD:
        m = RESULTS['_meta']
        lines = [f"\n## Run {m['utc']} on {m['tree']} @ {m['sha']}{' (uncommitted changes)' if m['dirty'] else ''}",
                 f"Data: {m['data']}. Strict: {m['strict']}. expected = the package named has not landed; broken = it has, and the rule fails.\n",
                 '| rule | ' + ' | '.join(IDS + [NB]) + ' | failing checks (package) |', '|---|' + '---|' * (len(IDS) + 1) + '---|']
        for rule in sorted((k for k in RESULTS if not k.startswith('_')), key=lambda r: int(re.match(r'H(\d+)', r).group(1))):
            per = RESULTS[rule]
            fails = sorted({f"{c['check']} ({c['pkg']}{'' if c['built'] else ', not built'})" for s in per.values() for c in s['checks'] if not c['ok']})
            lines.append(f"| {rule} | " + ' | '.join(per.get(i, {}).get('class', '-') for i in IDS + [NB]) + ' | ' + ('; '.join(fails) or '-').replace('|', '/') + ' |')
        n = {}
        for rule, per in RESULTS.items():
            if rule.startswith('_'): continue
            for s in per.values(): n[s['class']] = n.get(s['class'], 0) + 1
        lines.append('\nTotals: ' + ', '.join(f'{k} {v}' for k, v in sorted(n.items())) + '\n')
        with open(RUNMD, 'a') as f: f.write('\n'.join(lines) + '\n')


def kv_ops(snap, kv):
    """draw operations of one voltage class at one height (colour-matched), or the app hook's number"""
    hook = snap.get('kvHook')
    if isinstance(hook, dict) and isinstance(hook.get(kv, hook.get(int(kv)) if kv.isdigit() else None), (int, float)):
        return int(hook.get(kv, hook.get(int(kv))))
    return sum((snap.get('kv') or {}).get(kv, {}).values())


def lines_ops(snap):
    """grid line draw operations: every voltage-coloured operation (any grid layer), else the line layers by id"""
    return sum(kv_ops(snap, kv) for kv in KVS) or ops_of({'layers': snap['layers']}, r'^(grid|dark-grid|lines3d|zoom-wide)$|highway.*line|kv lines?|transmission', r'ukpn|secondar|beacon')


def beacon_ops(snap):
    return ops_of({'layers': snap['layers']}, r'beacon|grid-subs|darkfx-nodes|substation', r'ukpn|secondar|find substations')


# ---------------------------------------------------------------- H0 default composition (addendum 4)
def test_h0_default_satellite_near_wire_far(sc):
    s = sc['street']; sig = sc['default_sig']; items = sc['view_items_default']
    sat_default = sig.get('mode') == 'sat'           # imagery requests are reported, not counted (other modules ask for tiles too)
    horizon_ops = ops_of({'layers': s['layers']}, r'^horizon$|wire', r'lidar')
    street = [x for x in items if STREET_CHOICE.search(x)]
    checks = [
        chk('Highway grid lines draw at load', lines_ops(s) > 0, 'WP13', ops=lines_ops(s)),
        chk('substation beacons draw at load', beacon_ops(s) > 0, 'WP13', ops=beacon_ops(s)),
        chk('satellite ground near the camera on a fresh profile', sat_default, 'WP09+WP18', built=sat_default,
            core_mode=sig.get('mode'), view=sig.get('view'), imagery_requests=sc['imagery_requests_by_street']),
        chk('dark wireframe beyond the satellite tiles out to the horizon', horizon_ops > 0 and s['wire'].get('ok') in (True, None), 'WP18', built=sat_default,
            horizon_ops=horizon_ops, wire_ok=s['wire'].get('ok')),
        # Owner addenda 6 to 8 (15:49, 16:03, 16:05): "Street" is renamed "Map", Map is CARTO, the OpenStreetMap light
        # tiles are removed from the choices, Satellite is the default and the dark wireframe Highway is one tap away
        # in VIEW, named plainly. So VIEW holds Satellite | Grid Highway | Map and no Street (WP13, 985c783).
        chk('VIEW offers Satellite, Grid Highway (dark wireframe) and Map', any(re.search(r'satellite|\bsat\b', x, re.I) for x in items)
            and any(HWY.search(x) or re.search(r'dark\s+wire', x, re.I) for x in items) and any(MAP_CHOICE.search(x) for x in items), 'WP13', view_items=items),
        chk('VIEW offers no Street choice (OpenStreetMap light tiles removed: owner addendum 8)', not street, 'WP13', street_items=street),
    ]
    verdict('H0 default: Highway over satellite near the camera, dark wire to the horizon', sc['_size'], checks, {'default_sig': sig, 'state': sc['default_state']})


# ---------------------------------------------------------------- H1 pure-dark Highway choice
def test_h1_pure_dark_all_layers(sc):
    dc = sc['dark_choice']; s = sc['street_dark']; m = sc['mid_dark']
    lc = layer_check({'layers': s['layers']})
    dark = all(x['lum']['mean'] <= 60 and x['lum']['median'] <= 40 for x in (s, m))
    draws = {'lines': lines_ops(s), 'substations': beacon_ops(s), 'ukpn': ops_of({'layers': s['layers']}, r'ukpn|secondar'),
             'repd_layer_visible': bool(lc['repd'])}
    checks = [chk('a pure-dark Highway choice exists in VIEW', bool(dc.get('choice')), 'WP13', built=bool(dc.get('choice')), choice=dc.get('choice')),
              chk('pure-dark: no satellite ground', (dc['after'] or {}).get('mode') != 'sat', 'WP13', built=bool(dc.get('choice')), after=dc['after']),
              chk('canvas dark (mean <= 60, median <= 40 of 255) at street and mid-air', dark, 'WP13', built=bool(dc.get('choice')),
                  street=s['lum'], midair=m['lum']),
              chk('lines, substations, UKPN, REPD and glow layers on', all(bool(x) for x in lc.values()), 'WP13', groups=lc),
              chk('lines, substations and UKPN draw at street level', draws['lines'] > 0 and draws['substations'] > 0 and (OFFLINE or draws['ukpn'] > 0), 'WP13', draws=draws)]
    verdict('H1 pure-dark Highway in VIEW, all grid layers on', sc['_size'], checks, {'view_items': dc.get('view_items')})


# ---------------------------------------------------------------- H2 wireframe to the horizon
def test_h2_wireframe_horizon(sc):
    res = {k: sc[k]['wire'] for k in ('street', 'mid', 'national')}
    alts = {k: round(sc[k]['cam']['alt']) for k in ('street', 'mid', 'national')}
    checks = [chk(f'wire reaches the horizon at {k} ({alts[k]} m)', r.get('ok') in (True, None), 'WP18',
                  **{('wire_' + kk): r.get(kk) for kk in ('ok', 'empty_cells', 'gap_to_horizon_px_by_column', 'note')}) for k, r in res.items()]
    checks.append(chk('measured at one height at least', any(r.get('ok') is not None for r in res.values()), 'WP18'))
    verdict('H2 wireframe reaches the horizon (no hard edge, never disappears)', sc['_size'], checks,
            {'rule': 'every cell of 6 bands x 3 columns below the horizon has >= 0.2% edge pixels; detail within max(24 px, 10%) of the horizon'})


# ---------------------------------------------------------------- H3 whole network
def test_h3_zoom_out_whole_network(sc):
    n = sc['national']; gb = n['gb'] or {}
    inside = {k: bool(v and v['inside']) for k, v in gb.items()}
    alt = n['cam']['alt']; fr = max(1, n.get('frames') or 1)
    uk = ops_of({'layers': n['layers']}, r'ukpn|secondar')
    k132, k66 = kv_ops(n, '132'), kv_ops(n, '66')
    checks = [chk('national height (>= 150 km) by an owner route', alt >= 150000 and 'not an owner route' not in (sc['national_how'] or ''), 'WP19',
                  how=sc['national_how'], alt_km=round(alt / 1000, 1)),
              chk('all of GB on screen', all(inside.values()) and bool(inside), 'WP19', gb=inside),
              chk('400 and 275 kV draw', kv_ops(n, '400') > 0 and kv_ops(n, '275') > 0, 'WP19', kv400=kv_ops(n, '400'), kv275=kv_ops(n, '275')),
              chk('132 kV still draws (aggregated, not hidden)', k132 > 0, 'WP19', built=(k132 > 0 or k66 > 0), ops=k132),
              chk('66 kV still draws (aggregated, not hidden)', k66 > 0, 'WP19', built=(k132 > 0 or k66 > 0), ops=k66),
              chk('UKPN secondaries drop out (at most an aggregate glow)', uk / fr <= 300, 'WP23', ops_per_frame=round(uk / fr, 1))]
    verdict('H3 zoom out to the whole GB network; 132/66 kV still drawn', sc['_size'], checks, {'lod': n['lod'], 'kv_by_layer': n['kv']})


# ---------------------------------------------------------------- H4 fast A -> B
def test_h4_fast_jump(sc):
    b, hop = sc.get('navB') or {}, sc.get('hop') or {}
    if not b or (b.get('err') and 'no window.gridatlas' in b['err']):
        verdict('H4 jump node A to B fast (arc, next/previous)', sc['_size'], [chk('window.gridatlas.navigate exists', False, 'WP12')], {'navB': b}); return
    cam = b.get('cam') or {}
    dist_cam = km(cam.get('lat', 0), cam.get('lon', 0), B['lat'], B['lon']) if cam else None
    start_end = max((sc['navA'] or {}).get('cam', {}).get('alt', 0), cam.get('alt', 0))
    stp = [sc.get('step_next') or {}, sc.get('step_prev') or {}]
    step_ok = any(isinstance(x.get('rec'), dict) and latlon_of(x['rec']) and not x.get('err') for x in stp)
    checks = [chk(f'hyper A->B ({round(km(A["lat"], A["lon"], B["lat"], B["lon"]))} km) within {HYPER_MAX_S:g} s and arrives within 5 km', not b.get('err') and b.get('ms', 1e9) <= HYPER_MAX_S * 1000 and dist_cam is not None and dist_cam <= 5,
                  'WP12', s=b.get('ms') and round(b['ms'] / 1000, 2), err=b.get('err'), km_off=dist_cam and round(dist_cam, 2)),
              chk('arc flight (peak well above both ends, >= 5 positions)', b.get('maxAlt', 0) > start_end + 1000 and b.get('distinct', 0) >= 5, 'WP12',
                  peak=round(b.get('maxAlt', 0))),
              chk('altitude scales with distance', b.get('maxAlt', 0) > (hop.get('maxAlt', 0) or 0) * 1.5, 'WP12', peak_hop=round(hop.get('maxAlt', 0) or 0)),
              chk('next/previous node along the network', step_ok and (bool(sc.get('nextprev_api')) or bool(sc.get('nextprev_ui'))), 'WP12',
                  api=sc.get('nextprev_api'), ui=sc.get('nextprev_ui'), steps=[{k: x.get(k) for k in ('ms', 'err', 'code')} for x in stp])]
    verdict('H4 jump node A to B fast (arc, next/previous)', sc['_size'], checks)


# ---------------------------------------------------------------- H5 navigate API contract
def test_h5_navigate_api(sc):
    api = sc['api']
    if api['g'] != 'function':
        verdict('H5 gridatlas.navigate API contract', sc['_size'], [chk('window.gridatlas.navigate exists', False, 'WP12')], {'api': api}); return
    def tgt(r, la=None, lo=None, tol=5):
        if not isinstance(r, dict): return False, {'why': 'not run'}
        ll = latlon_of(r.get('rec')); cam = r.get('cam') or {}
        near = None
        if la is not None:
            near = round(min(km(ll[0], ll[1], la, lo) if ll else 1e9, km(cam['lat'], cam['lon'], la, lo) if cam else 1e9), 2)
        ok = r.get('isPromise') and not r.get('err') and isinstance(r.get('rec'), dict) and bool(ll) and (near is None or near <= tol)
        return bool(ok), {'ms': r.get('ms'), 'err': r.get('err'), 'km_off': near}
    checks = []
    for name, r, la, lo, tol in (('coords {lat,lon}', sc['navA'], A['lat'], A['lon'], 5), ('node name "Drax"', sc.get('nav_name_pick') or sc['nav_name'], B['lat'], B['lon'], 8),
                                 ('node id from the name record', sc['nav_id'], B['lat'], B['lon'], 8), ('OS grid ref', sc['nav_gridref'], GRIDREF[1], GRIDREF[2], 5)):
        ok, d = tgt(r, la, lo, tol); checks.append(chk(f'target {name}', ok, 'WP12', **d))
    if not OFFLINE:
        ok, d = tgt(sc['nav_postcode'], POSTCODE[1], POSTCODE[2])
        if not ok and (sc['nav_postcode'] or {}).get('code') == 'UNAVAILABLE':
            ok, d = True, {'note': 'postcodes.io blocked by the sandbox proxy; rejected UNAVAILABLE (honest, contract 7)'}
        checks.append(chk('target postcode', ok, 'WP12', **d))
    for k, r in sc['nav_opts'].items():
        ok, d = tgt(r); checks.append(chk(f'opts speed={k}', ok, 'WP12', **d))
    bad = sc['nav_bad']
    bad_ok = bad.get('isPromise') and bad.get('err') not in (None, 'qa-timeout') or (bad.get('rec') in (None, {}) and bad.get('err') != 'qa-timeout' and not bad.get('threw'))
    checks += [chk('nonsense target rejects (no hang)', bad_ok, 'WP12', err=bad.get('err')),
               chk('app alias PILOT.gridatlas / node.gridatlas', api['p'] == 'function' or api['n'] == 'function', 'WP12', p=api['p'], n=api['n']),
               chk('no page errors', not sc['errors'], 'WP12', errors=sc['errors'][:6])]
    verdict('H5 gridatlas.navigate API contract', sc['_size'], checks, {'keys': api['keys']})


# ---------------------------------------------------------------- H6 Drone View <-> GridAtlas hand-off
def gatlas_static():
    """the GridAtlas preview tree: navigate contract + a link back to Drone View (changed files only)"""
    if not GATLAS_WT.exists(): return {'tree': None}
    try:
        files = subprocess.run(['git', '-C', str(GATLAS_WT), 'diff', '--name-only', 'HEAD'], capture_output=True, text=True, timeout=30).stdout.split()
        files += subprocess.run(['git', '-C', str(GATLAS_WT), 'ls-files', '--others', '--exclude-standard'], capture_output=True, text=True, timeout=30).stdout.split()
        base = subprocess.run(['git', '-C', str(GATLAS_WT), 'merge-base', 'HEAD', 'origin/main'], capture_output=True, text=True, timeout=30).stdout.strip()
        if base:
            files += subprocess.run(['git', '-C', str(GATLAS_WT), 'diff', '--name-only', base, 'HEAD'], capture_output=True, text=True, timeout=30).stdout.split()
    except Exception as e:
        return {'tree': str(GATLAS_WT), 'error': str(e)}
    files = sorted({f for f in files if re.search(r'\.(m?js|html)$', f)})
    nav, back = [], []
    for f in files:
        try:
            t = (GATLAS_WT / f).read_text(errors='ignore')
        except Exception:
            continue
        if re.search(r'gridatlas\s*\.\s*navigate\s*=|navigate\s*[:=]\s*(async\s*)?function|navigate\s*\(\s*target', t): nav.append(f)
        if re.search(r'explore-code/pilot|/pilot/', t): back.append(f)
    return {'tree': str(GATLAS_WT), 'changed_files': files[:30], 'navigate_defined_in': nav, 'links_to_drone_view_in': back}


def test_h6_handoff(sc):
    c = sc.get('handoff_candidates') or []
    rev = sc.get('reverse') or {}
    ga = gatlas_static()
    links = sc.get('links_at_B') or {'anchors': [], 'api': {}}
    has_link = bool(links['anchors']) or bool(links['api'])
    fwd_ok = bool(c) and c[0]['km_to_B'] <= 3
    rev_ok = bool(rev) and rev.get('km_to_link_place', 1e9) <= 3 and not rev.get('errors')
    checks = [chk('Drone View offers a GridAtlas link at the current place', fwd_ok, 'WP22', built=has_link, best=c[:2]),
              chk('Drone View opened with the same parameters lands at the same place', rev_ok, 'WP22 (A5)', reverse=rev, forward_link=fwd_ok),
              chk('GridAtlas preview implements navigate and links back', bool(ga.get('navigate_defined_in')) and bool(ga.get('links_to_drone_view_in')), 'WP29',
                  built=bool(ga.get('tree')), tree=ga)]
    verdict('H6 Drone View <-> GridAtlas hand-off at the same place', sc['_size'], checks, {'api_links': links['api']})


# ---------------------------------------------------------------- H7 honesty + wording
def test_h7_honesty_and_wording(sc):
    tap = sc['honesty_tap']
    per = {}
    for k in ('street', 'regional', 'mid', 'national'):
        L = sc[k]['label']
        per[k] = {'live_claims': live_claims([h['t'] for h in L['hits']]), 'not_live_visible': bool(HONESTY[0].search(L['block']))}
    ws = wording_scan()
    checks = [chk('"illustrative ... public data; not live; not a connection study" within one tap of rest', bool(tap.get('where')), 'WP26', where=tap.get('where'), tried=tap.get('tried')),
              chk('no visible live claim at any height', not any(p['live_claims'] for p in per.values()), 'WP26', built=True, per_height=per),
              chk('static wording scan of the theme (live claims, religious terms, owner first name)', ws['n'] == 0, 'WP26', built=True, scan=ws)]
    verdict('H7 honesty line within one tap; no banned wording', sc['_size'], checks)


# ---------------------------------------------------------------- H8 v2 UI unchanged
def test_h8_v2_ui_unchanged(sc):
    size = sc['_size']; f = BASELINE / f'{size}.json' if BASELINE else None
    base = json.loads(f.read_text()) if f and f.exists() else BASELINE_EMBEDDED
    vw = sc['_w']
    d = btn_names(sc['rest_default'], vw)
    b = base['buttons']
    new_d = sorted(n for n in set(d) - set(b) if not re.fullmatch(r'\d+', n))
    short = lambda L: [re.split(r'\s*:', x, maxsplit=1)[0].strip().upper() for x in L]
    in_view = any(HWY.search(x) for x in sc['view_items_default'])
    checks = [chk('no new permanent buttons at rest', not new_d, 'WP17', new=new_d, removed=sorted(set(b) - set(d))),
              chk('bottom row GO | VIEW | SUBS | GRID | MORE unchanged', short(sc['cats_default']) == short(base['cats']) and len(sc['cats_default']) <= 5, 'WP17', now=sc['cats_default']),
              chk('Highway is a choice inside VIEW', in_view, 'WP13', view_items=sc['view_items_default']),
              chk('jump to node inside GO', bool(sc['go_jump']), 'WP21', go=sc['go_jump'])]
    verdict('H8 v2 UI unchanged (no new permanent buttons; Highway in VIEW, jump in GO)', size, checks, {'baseline': base.get('sha')})


# ---------------------------------------------------------------- H9 LiDAR countdown (addenda 1, 4)
def test_h9_lidar_countdown(sc):
    L = sc.get('lidar')
    if not L:
        verdict('H9 LiDAR after arrival: 5 s countdown, cancels on move, can be skipped', sc['_size'], [chk('navigate exists to arrive', False, 'WP12')]); return
    cd1 = [d for _, d in L['arrive1']['countdown']]
    full = [d for _, d in L['full']['countdown']]
    checks = [chk('countdown shows after arrival (5 ... 1)', bool(cd1) and max(cd1) >= 4 and len(set(full)) >= 3 and full == sorted(full, reverse=True), 'WP20', first=cd1, full=full),
              chk('no LiDAR tile before the countdown ends', L['full']['tiles_before_4.5s'] == 0, 'WP20', n=L['full']['tiles_before_4.5s']),
              chk('LiDAR loads after the countdown', L['full']['tiles_4.5_to_9s'] > 0, 'WP20', n=L['full']['tiles_4.5_to_9s']),
              chk('moving on cancels (nothing fetched for the left site)', L['moved_on']['tiles_for_site_after_leaving'] == 0, 'WP20', n=L['moved_on']['tiles_for_site_after_leaving']),
              chk('skip/cancel control works', bool(L['skip']['controls']) and L['skip']['clicked'] and not L['skip']['after_skip'], 'WP20', skip=L['skip'])]
    verdict('H9 LiDAR after arrival: 5 s countdown, cancels on move, can be skipped', sc['_size'], checks,
            {'fixture': 'synthetic flat 50 m LiDAR square at %s served at /lidar/ (not real data)' % (LSITE,)})


# ---------------------------------------------------------------- H10 compass (addendum 1)
def test_h10_compass_from_satnav(sc):
    c = sc['compass']; st = c['static']
    checks = [chk('a compass is on screen', bool(c['elements']), 'WP27', built=bool(c['elements']), elements=c['elements'][:3]),
              chk('it turns with the heading', bool(c['turns_with_heading']), 'WP27', built=bool(c['elements'])),
              chk('vendored from GridAtlas SatNav with gridatlas@sha', bool(st['compass_vendored_in']), 'WP27', files=st['compass_vendored_in'], shas=st['compass_shas'])]
    verdict('H10 clear compass, vendored from GridAtlas SatNav (repo@sha)', sc['_size'], checks)


# ---------------------------------------------------------------- H11 GPS (addendum 1)
def test_h11_gps(sc):
    g = sc['gps']; st = sc['compass']['static']
    no_load = sc['geo_calls_on_load'] in (0, None) and g.get('calls_before_tap') in (0, None)
    checks = [chk('no geolocation call or prompt on load', no_load, 'WP27', built=True, calls_on_load=sc['geo_calls_on_load'], before_tap=g.get('calls_before_tap'),
                  permission_queries_on_load=sc.get('geo_perm_queries_on_load'))]
    if sc['_w'] >= 900:
        gr = g.get('granted') or {}
        checks.append(chk('granted: flies to the device and offers follow', bool(g.get('control')) and gr.get('cam_km_from_device', 1e9) <= 5 and bool(gr.get('follow')), 'WP27',
                          built=bool(g.get('control')), control=g.get('control'), granted=gr))
    else:
        checks.append(chk('refused: says "location unknown"', bool(g.get('control')) and any(re.search(r'location unknown', t, re.I) for t in (g.get('denied') or {}).get('texts', [])), 'WP27',
                          built=bool(g.get('control')), control=g.get('control'), denied=g.get('denied')))
    checks.append(chk('GPS code vendored from SatNav with gridatlas@sha', bool(st['gps_vendored_with_sha_in']), 'WP27', files=st['gps_vendored_with_sha_in'], shas=st['gps_shas']))
    verdict('H11 GPS: permission only on tap, never on load; "location unknown" if refused', sc['_size'], checks)


# ---------------------------------------------------------------- H12 offline (addendum 1)
def test_h12_offline(sc):
    o = sc.get('offline') or {}
    built = bool(o.get('entry'))
    off_nav = not (o.get('offline_hop') or {'err': 'not run'}).get('err') and not (o.get('offline_back') or {'err': 'not run'}).get('err')
    reload_ok = (o.get('offline_reload') or {}).get('loaded') and not (o.get('offline_reload') or {}).get('nav_err')
    checks = [chk('"Make available offline" in MORE or GO', built, 'WP36', built=built, entry=o.get('entry')),
              chk('size shown before download', bool(o.get('size_text')), 'WP36', built=built, size=o.get('size_text')),
              chk('progress, saved, remove option', bool(o.get('progress_seen')) and o.get('saved') and bool(o.get('remove_control')), 'WP36',
                  progress=o.get('progress_seen'), saved=o.get('saved'), remove=o.get('remove_control'), entry_present=built),
              chk('service worker + Cache Storage', bool((o.get('sw') or {}).get('regs')) and bool(o.get('caches')), 'WP36', sw=o.get('sw'), entry_present=built),
              chk('navigate offline between cached points, and reload offline', off_nav and reload_ok, 'WP36', built=built and bool(o.get('saved')),
                  hop=o.get('offline_hop'), reload=o.get('offline_reload'))]
    verdict('H12 Make available offline; navigate offline', sc['_size'], checks)


# ---------------------------------------------------------------- H13 all four voltages at every height (addendum 2)
def test_h13_four_voltages_every_height(sc):
    hs = {'street': sc['street'], 'regional': sc['regional'], 'national': sc['national']}
    table = {h: {kv: kv_ops(s, kv) for kv in KVS} for h, s in hs.items()}
    high_low = any(table[h][kv] > 0 for h in ('regional', 'national') for kv in ('132', '66'))
    checks = []
    for h in hs:
        for kv in KVS:
            pending = h != 'street' and kv in ('132', '66')
            checks.append(chk(f'{kv} kV draws at {h} height', table[h][kv] > 0, 'WP19' if pending else 'WP15', built=(high_low if pending else True)))
    cnt = sc.get('subs_count') or {}
    best = max(cnt.values()) if cnt else None
    checks.append(chk(f'national substation count read from the app >= {SUBS_MIN:,} (missing = fail, never 0)', best is not None and best >= SUBS_MIN, 'WP11', counts=cnt))
    bad = unknown_kv_class_static()
    checks.append(chk('unknown voltage never drawn as the 33 kV class (lead decision 7)', not bad, 'WP15', built=False if bad else True, flagged=bad))
    verdict('H13 400/275/132/66 kV draw at street, regional and national height; all substations', sc['_size'], checks,
            {'kv_ops': table, 'alt_m': {h: round(s['cam']['alt']) for h, s in hs.items()}, 'lod': {h: s['lod'] for h, s in hs.items()}})


# ---------------------------------------------------------------- H14 UKPN regional cloud; unknown never zero (addendum 3)
def test_h14_ukpn_cloud_unknown_never_zero(sc):
    r = sc['regional']; fr = max(1, r.get('frames') or 1)
    ul = [l for l in r['layers'] if l['visible'] and re.search(r'ukpn|secondar|cloud', l['id'] + ' ' + l['title'], re.I)]
    ops = sum(l['ops'] for l in ul); txt = sum((l['meth'] or {}).get('fillText', 0) + (l['meth'] or {}).get('strokeRect', 0) for l in ul)
    pts = sum((l['meth'] or {}).get(m, 0) for l in ul for m in ('fill', 'fillRect', 'arc', 'drawImage'))
    built = ops > 0
    out = sc.get('outside_ukpn') or {}
    readout = (out.get('rest') or []) + (out.get('subs_sheet') or [])
    zero = {k: sc[k].get('zero_texts') for k in ('street', 'regional', 'mid', 'national') if sc[k].get('zero_texts')}
    if out.get('zero_texts'): zero['outside_ukpn_subs_sheet'] = out['zero_texts']
    checks = [chk('UKPN secondaries draw at regional height over London/Essex/Kent', built, 'WP23', built=built, ops=ops, layers=[l['id'] for l in ul]),
              chk('as a dense cloud of small points (>= 200 points per frame, few labels)', pts / fr >= 200 and txt / fr <= 20, 'WP23', built=built,
                  points_per_frame=round(pts / fr, 1), labels_per_frame=round(txt / fr, 1)),
              chk('outside the UKPN area the secondaries readout says "unknown"', any(re.search(r'unknown', t, re.I) for t in readout), 'WP23',
                  built=any(re.search(r'unknown', t, re.I) for t in readout) or bool(out.get('zero_texts')), readout=readout[:6]),
              chk('no "0 <thing>" shown for an unknown, at any height or outside UKPN', not zero, 'WP26', built=True, zero_texts=zero)]
    verdict('H14 UKPN secondaries cloud at regional height; unknown, never zero', sc['_size'], checks, {'ukpn_api_at_drax': out.get('ukpn_api')})


# ---------------------------------------------------------------- H15 landmarks (addendum 3)
def test_h15_landmarks(sc):
    L = sc.get('landmarks') or {}
    api = L.get('api')
    built = bool(api) or bool(L.get('go_landmark_items')) or any(re.search(r'landmark', x, re.I) for x in sc['go_items'])
    rows = api.get('list') if isinstance(api, dict) and isinstance(api.get('list'), list) else []
    def good(r):
        if not isinstance(r, dict): return False
        mw, tech = r.get('mw'), str(r.get('technology') or '').lower()
        if not isinstance(mw, (int, float)) or not re.search(LANDMARK_RULE['status'], str(r.get('status') or ''), re.I): return False
        return (mw > LANDMARK_RULE['solar_mw_gt'] and 'solar' in tech) or (mw > LANDMARK_RULE['battery_mw_gt'] and re.search(r'bess|battery|storage', tech) is not None)
    wrong = [r for r in rows if not good(r)]
    sl, so = L.get('sig_landmark') or {}, L.get('sig_ordinary') or {}
    sb = L.get('sig_before') or {}
    arrived = isinstance(L.get('cam_km_from_cleve_hill'), (int, float)) and L['cam_km_from_cleve_hill'] <= 12
    sat_now = sl.get('mode') == 'sat' and (sl.get('view') is None or re.search(r'sat', str(sl.get('view')), re.I) is not None)
    nxt = L.get('next') or {}
    checks = [chk('GO lists Landmarks', bool(L.get('go_landmark_items')) or any(re.search(r'landmark', x, re.I) for x in sc['go_items']), 'WP16', built=built,
                  go=L.get('go_landmark_items')),
              chk('every listed landmark: REPD operational, solar > 48 MW or battery > 100 MW, capacity known', bool(rows) and not wrong, 'WP16', built=built,
                  n=len(rows), wrong=wrong[:5], thresholds=(api or {}).get('thresholds') if isinstance(api, dict) else None),
              chk('Cleve Hill (repd 6502) is a landmark and the jump arrives there', arrived and any(str(r.get('ref')) == CLEVE_HILL[0] for r in rows if isinstance(r, dict)), 'WP16',
                  built=built, km=L.get('cam_km_from_cleve_hill'), jump=L.get('jump')),
              chk('arriving at a landmark switches to satellite', arrived and sat_now, 'WP32', built=built and arrived, sig=sl),
              chk('an ordinary arrival does not switch the view', so.get('mode') == sb.get('mode') and so.get('view') == sb.get('view'), 'WP32', before=sb, after=so),
              chk('next/previous landmark works', (nxt.get('moved_km') or 0) > 1 or bool(L.get('go_nextprev')), 'WP16', built=built, next=nxt, ui=L.get('go_nextprev')),
              chk('REPD credit visible at the landmark', bool(L.get('repd_credit')), 'WP32', built=built and arrived, texts=L.get('repd_credit'))]
    verdict('H15 landmarks: listed, REPD rule, satellite on arrival, next/previous, credit', sc['_size'], checks, {'source': (api or {}).get('source') if isinstance(api, dict) else None})


# ---------------------------------------------------------------- H16 no LiDAR during flight (addendum 4)
def test_h16_no_lidar_in_flight(sc):
    lf = sc.get('lidar_flight') or {}
    checks = [chk('flights and jumps were measured', lf.get('flights', 0) >= 5, 'WP12', flights=lf.get('flights'), seconds=lf.get('flight_s')),
              chk('zero LiDAR tile requests during any flight or jump', lf.get('lidar_tiles_in_flight', 1) == 0, 'WP20',
                  in_flight=lf.get('lidar_tiles_in_flight'), total=lf.get('lidar_tiles_total'), examples=lf.get('examples'))]
    verdict('H16 LiDAR never loads during flight or navigation', sc['_size'], checks)


# ---------------------------------------------------------------- H17 GRID off means no line; towers only where mapped (addendum 5)
def test_h17_grid_off_no_lines_towers_only_mapped(sc):
    g = sc.get('grid_off') or {}
    spots = {k: g[k] for k in ('central London street', 'tour place') if isinstance(g.get(k), dict)}
    drawn = {k: {'layers': x['line_layer_ops'], 'kv': x['kv_coloured_ops']} for k, x in spots.items() if x['line_layer_ops'] or x['kv_coloured_ops']}
    places = {k: x['places_ops'] for k, x in spots.items()}
    grid_left = {k: {l: n for l, n in x['line_layer_ops'].items() if re.match(r'^(grid|grid-subs)$', l)} for k, x in spots.items()}
    checks = [chk('GRID sheet switches turn the grid line and substation layers off', g.get('grid_category') and bool(g.get('switched_off')) and not any(grid_left.values()), 'WP15',
                  switched_off=sorted(set(g.get('switched_off') or [])), still_pressed=g.get('left_on'), grid_layers_still_drawing=grid_left),
              chk('measured at central London and at the tour place', len(spots) == 2, 'WP15', tour_place=g.get('tour_place')),
              chk("all GRID layers off: the core 'places' layer draws no line, tower or dot", not any(places.values()), 'WP15', places_ops=places),
              chk('all GRID layers off: no power line or tower drawn anywhere (any layer, any voltage colour)', not drawn, 'WP15', drawn=drawn)]
    verdict('H17 GRID off: no power line or tower anywhere; towers only where mapped', sc['_size'], checks)


# ---------------------------------------------------------------- H18 towers only where mapped, in drawing and in words (addendum 5)
def test_h18_no_tower_where_none_mapped(sc):
    st = tower_inference_static()
    # RELAY-1906: the fix is the whole sentence at pilot.js:436, and WP15B's hunk for pilot.js replaces it. So this check
    # waits for WP15B: expected until WP15B is in the tree, broken if WP15B lands and the sentence is still there.
    checks = [chk('no implied / estimated / infill / assumed tower and no "drawn raised" in visible strings or drawing code', not st['hits'], 'WP15B (its hunk for pilot.js)', hits=st['hits']),
              chk('a line card without a placement tag says "overhead or underground: not recorded"', bool(st['not_recorded_in']), 'WP15',
                  built=bool(st['not_recorded_in']), files=st['not_recorded_in'])]
    verdict('H18 no tower drawn or claimed in wording where none is mapped', sc['_size'], checks)


# ---------------------------------------------------------------- H19 dark chrome in every view; no OSM street (addenda 7, 8)
# One test per rule: WP17's guard test_pilot_v2_guard.py already measures this rule as G9 (no OpenStreetMap "Street" in
# VIEW) and G10 (chrome, sky and ground always dark after every VIEW choice; no light start). H19 points at them and does
# not measure again; the per-view numbers this run saw are kept in the results as information only.
GUARD = 'test_pilot_v2_guard.py'


def test_h19_dark_in_every_view_no_osm(sc):
    g = THEME / GUARD
    txt = g.read_text(errors='ignore') if g.exists() else ''
    has = {k: bool(re.search(rf'def test_{k}_', txt)) for k in ('g9', 'g10')}
    vd = sc.get('views_dark') or {}
    checks = [chk(f'{GUARD} G9 (no OpenStreetMap Street choice) is in the theme', has['g9'], 'WP17', built=has['g9']),
              chk(f'{GUARD} G10 (chrome always dark, no light start) is in the theme', has['g10'], 'WP17', built=has['g10'])]
    verdict('H19 chrome, sky and off-tile ground dark in every view; no OSM street tiles (measured by WP17 guard G9, G10)', sc['_size'], checks,
            {'run_with': f'python3 -m pytest -q tools/explore/theme/{GUARD} -k "g9 or g10"',
             'information_only': {'street_choices': vd.get('street_offered'), 'osm_tile_requests': vd.get('osm_tile_requests'),
                                  'per_view': {k: {kk: r[kk] for kk in ('mode', 'sky', 'beyond_tiles', 'bottom_row')} for k, r in (vd.get('views') or {}).items()}}})


# ---------------------------------------------------------------- H20 Map is independently toned satellite imagery (11 December owner order)
def test_h20_map_is_carto_with_credit(sc):
    # Preserve the established test identity in the rule catalogue and historical receipts.
    vd = sc.get('views_dark') or {}
    maps = {k: r for k, r in (vd.get('views') or {}).items() if re.search(r'\bmap\b', k, re.I) and r.get('mode') == 'map'}
    src = (THEME / 'pilot-modes.js').read_text(errors='ignore')
    configured = bool(ESRI_IMAGERY.search(src)) and "credit: CREDIT" in src and "Imagery: Esri" in src
    credited = {k: r['credit'] for k, r in maps.items() if any(re.search(r'esri', t, re.I) for t in r['credit'])
                or (configured and any(re.search(r'tiles unavailable', t, re.I) for t in r['credit']))}
    checks = [chk('VIEW has a choice named "Map"', any(re.search(r'\bmap\b', n, re.I) for n in vd.get('choices') or []), 'WP13', choices=vd.get('choices')),
              chk('Map defaults to dark mode and requests Esri imagery', bool(maps) and all(r['esri_requests'] > 0 for r in maps.values()), 'WP13',
                  map_requests={k: r['esri_requests'] for k, r in maps.items()}),
              chk('Map credit names Esri, including configured credit when imagery is blocked', configured and bool(maps) and len(credited) == len(maps), 'WP13',
                  map_views=list(maps), credits={k: r['credit'] for k, r in maps.items()}),
              chk('No CARTO or OSM standard tile requests in VIEW', not vd.get('carto_requests') and not vd.get('osm_tile_requests') and not CARTO.search(src), 'WP13',
                  carto_requests=vd.get('carto_requests'), osm_tile_requests=vd.get('osm_tile_requests'))]
    verdict('H20 locally toned Esri Map, dark by default, with attribution', sc['_size'], checks)


# ---------------------------------------------------------------- H21 over 50 miles: climb and supersonic; under: low (addendum 10)
def fifty_mile_constant():
    pat = re.compile(r'80\.46\d?|50\s*\*\s*1\.609|\b50\s*(mi|miles)\b|FIFTY_MILES|MILES_?50', re.I)
    return sorted({f.name for f in THEME.glob('pilot*.js') if pat.search(re.sub(r'/\*.*?\*/', '', f.read_text(errors='ignore'), flags=re.S))})


def test_h21_long_leg_supersonic_short_leg_low(sc):
    b, hop = sc.get('navB') or {}, sc.get('hop') or {}
    built = bool(fifty_mile_constant())
    d_long, d_hop = km(A['lat'], A['lon'], B['lat'], B['lon']), km(A['lat'], A['lon'], HOP['lat'], HOP['lon'])
    if not b or b.get('err'):
        verdict('H21 over 50 miles: climb and exceed Mach 1; under 50 miles stay low', sc['_size'], [chk('a long jump ran', False, 'WP12', built=built, err=b.get('err'))]); return
    checks = [chk(f'long leg ({d_long:.0f} km > {FIFTY_MILES_KM} km) climbs (peak >= 10 km)', b.get('maxAlt', 0) >= 10000, 'WP12', built=built, peak_m=round(b.get('maxAlt', 0))),
              chk('long leg exceeds Mach 1 (343 m/s)', (b.get('maxV') or 0) > MACH1_MS, 'WP12', built=built, max_speed_ms=b.get('maxV')),
              # Coordinator's ruling, RELAY-1841 (INDEX.md point 17): the owner asked for supersonic speed over 50 miles and
              # for no cap under it, so the short leg is checked for height only. A working rule the owner may overrule
              # with a cap: set SHORT_LEG_SPEED_CAP_MS (one line).
              chk(f'short leg ({d_hop:.1f} km) stays low (peak <= 1,500 m)' + ('' if SHORT_LEG_SPEED_CAP_MS is None else f' and under {SHORT_LEG_SPEED_CAP_MS:.0f} m/s'),
                  (hop.get('maxAlt') or 1e9) <= 1500 and (SHORT_LEG_SPEED_CAP_MS is None or (hop.get('maxV') or 0) <= SHORT_LEG_SPEED_CAP_MS), 'WP12', built=built,
                  peak_m=round(hop.get('maxAlt') or 0), max_speed_ms=hop.get('maxV'),
                  speed_rule='no speed cap at or under 50 miles: coordinator\'s working rule (RELAY-1841), which the owner may overrule'),
              chk('the 50 mile threshold is one named constant in the theme', built, 'WP12', built=built, files=fifty_mile_constant())]
    verdict('H21 over 50 miles: climb and exceed Mach 1; under 50 miles stay low', sc['_size'], checks)


# ================================================================ the owner's rulings since addendum 10 (lane A8)
# H22 onward: one rule per ruling, newest and strongest complaints first. Each is a plain sentence, the addendum or
# relay it protects and the package that builds it (RULES below), and checks that need no browser: numbers from the
# page's own code run in node by _rules_page.mjs (the owner's recordings driven through pilot.js and the modules as
# shipped), or the code read as text. What a rule cannot see without a browser (pixels, real touch, a phone's frame
# time, the data files) is said in its result and stays with the browser test named there.
NODE = shutil.which('node')
PAGE_HELPER = HERE / '_rules_page.mjs'
_PAGE = {}
RELEASE_MAX_S = 1.5        # "about a second" after letting go (the owner: "Can't stop"). WP28 states 1.3 s; lane N1 tests 1.45 s.
STILL_MAX_S = 1.0          # the most a flight may sit at its starting height, or show a still picture
RAIL_MAX_S = 25            # the rail, hover to whole country: "about fifteen seconds" in the fifth recording (12 s measured in node)
ME = 'A8 (the rules test)'


def page(*names):
    """numbers from the page's own code run in node, no browser: one run of _rules_page.mjs per scenario, kept"""
    want = [n for n in names if n not in _PAGE]
    if want:
        out, err = {}, ''
        if not NODE: err = 'node is not installed'
        elif not PAGE_HELPER.exists(): err = f'{PAGE_HELPER.name} is missing beside the rules test'
        else:
            try:
                r = subprocess.run([NODE, str(PAGE_HELPER), str(THEME), ','.join(want)], capture_output=True, text=True, timeout=240)
                last = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ''
                out = json.loads(last) if last.startswith('{') else {}
                err = (r.stderr or '').strip()[-300:]
            except Exception as e:
                err = str(e)[:300]
        for n in want: _PAGE[n] = out.get(n) or {'error': 'no result from the helper' + (': ' + err if err else '')}
    return _PAGE[names[0]] if len(names) == 1 else [_PAGE[n] for n in names]


def unmeasured(rule, *results):
    """a rule the helper could not measure is never a pass: it fails as the rules test's own fault, and says so"""
    errs = [r['error'] for r in results if isinstance(r, dict) and r.get('error')]
    if not errs: return False
    verdict(rule, NB, [chk('NOT MEASURED: the page\'s own code could not be run in node (a fault of the rules test or its helper, not of the product)', False, ME, built=True, errors=errs)])
    return True


def src(name):
    f = THEME / name
    return f.read_text(errors='ignore') if f.exists() else ''


def code_of(name):
    """a script with its comments blanked (line numbers kept)"""
    raw = src(name)
    code = re.sub(r'/\*.*?\*/', lambda m: re.sub(r'[^\n]', ' ', m.group(0)), raw, flags=re.S)
    return re.sub(r'(?m)(^|[^:\'"\\])//[^\n]*', r'\1', code)


def where(name, rx, flags=0, code=True):
    """file:line of every match of rx in a theme file"""
    t = code_of(name) if code else src(name)
    return [f'{name}:{t.count(chr(10), 0, m.start()) + 1}' for m in re.finditer(rx, t, flags)]


def modules():
    return sorted(f.name for f in THEME.glob('pilot*.js'))


def visible_strings(name):
    return js_strings(src(name)) if name.endswith('.js') else [re.sub(r'<[^>]+>', ' ', re.sub(r'<!--.*?-->|<script.*?</script>|<style.*?</style>', ' ', src(name), flags=re.S))]


def slim(d, *keys):
    return {k: d.get(k) for k in keys} if isinstance(d, dict) else d


# ---------------------------------------------------------------- H22 release means hover (addenda 9 and 19)
def test_h22_release_means_hover():
    rule = 'H22 let go and it stops: release means hover'
    r = page('release')
    if unmeasured(rule, r): return
    low, high, fast = r['low'], r['high'], r['fast_on']
    rest = lambda x: x.get('stop_s') is not None and x['stop_s'] <= RELEASE_MAX_S
    checks = [
        chk(f'pushed to {low["top_kmh"]} km/h at 321 m, then let go: at rest within {RELEASE_MAX_S} s and it stays at rest (his recording: 504 km/h held after letting go)',
            rest(low), 'WP28', **slim(low, 'top_kmh', 'stop_s', 'speed_kmh_1p5s_after', 'speed_kmh_5s_after', 'travel_after_release_m')),
        chk(f'the same at 27,815 m, let go at {high["top_kmh"]} km/h: at rest within {RELEASE_MAX_S} s (his recording: about ten seconds)',
            rest(high), 'WP28', **slim(high, 'top_kmh', 'stop_s', 'speed_kmh_1p5s_after', 'speed_kmh_5s_after')),
        chk(f'the same with FAST switched on: no speed is kept once he lets go', rest(fast), 'WP28', **slim(fast, 'top_kmh', 'fast', 'stop_s', 'speed_kmh_1p5s_after', 'speed_kmh_5s_after')),
        chk('pushing and letting go at 321 m never changes the height', low.get('height_change_m', 1e9) <= 1, 'WP28', built=True, height_change_m=low.get('height_change_m')),
    ]
    verdict(rule, NB, checks, {'bar': f'{RELEASE_MAX_S} s for "about a second" (coordinator\'s reading in RELAY-1831; the owner may set another number)',
                               'not seen without a browser': 'a real thumb and a phone\'s frame time: test_pilot_stick.py', 'modules': r.get('modules')})


# ---------------------------------------------------------------- H23 nothing flies or climbs by itself; he can inch (addenda 19, 20)
def test_h23_fast_never_flies_by_itself_and_he_can_inch():
    rule = 'H23 nothing flies or climbs by itself, and a small push is a small speed'
    f, i, r = page('fast', 'inch', 'release')
    if unmeasured(rule, f, i, r): return
    tap, both, s100, t294 = f['tap_only'], f['stick_and_fast'], i['small_push_100m'], i['touch_294m']
    steady = lambda x: (x.get('kmh_at_2s') or 0) > 0 and abs(x['kmh_at_4s'] - x['kmh_at_2s']) <= max(0.5, 0.05 * x['kmh_at_2s'])
    checks = [
        chk('a tap on FAST with nothing held: four seconds later the speed is 0 and the height has not changed (his recording: FAST flew off and climbed by itself)',
            tap['speed_kmh_after_4s'] <= 1 and abs(tap['height_gain_m']) <= 1, 'N1', **tap),
        chk('the stick held forward with FAST for 12 s and no touch on the rail: the height does not change (his recording: 233 m to 51 km)',
            abs(both['height_gain_m']) <= 5, 'N1', **both),
        chk('the stick held forward at 27,815 m: the height does not change', r['high'].get('height_change_m', 1e9) <= 5, 'N1', height_change_m=r['high'].get('height_change_m')),
        chk('a part push held at 294 m is one steady speed (his recording: 228 then 470 km/h from one touch)', steady(t294), 'N1', **t294),
        chk('a small push at 100 m moves, steadily, at under 20 km/h (he can inch)', steady(s100) and s100['kmh_at_4s'] <= 20, 'N1', **s100),
    ]
    verdict(rule, NB, checks, {'basis': 'the owner\'s recordings in addendum 19 ("ability to hover", "the controls are not really fluid") and the direction in addendum 20 '
                                        '(helicopter speeds, inching, hovering); the numbers are the coordinator\'s order FLUID-5 (N1, N2), which the owner may overrule',
                               'modules': f.get('modules')})


# ---------------------------------------------------------------- H24 Fly here from the whole-country view (addendum 22)
def test_h24_fly_here_from_the_whole_country_view_arrives_with_the_picture_moving():
    rule = 'H24 Fly here from the whole-country view arrives in seconds, the picture moving the whole way'
    r = page('flyhere_high')
    if unmeasured(rule, r): return
    card, mod = r['card_button'], r['module_route']
    if unmeasured(rule, card, mod): return
    soon = lambda x: bool(x.get('arrived')) and x['seconds'] <= HYPER_MAX_S
    moving = lambda x: bool(x.get('arrived')) and x['seconds_picture_still'] <= STILL_MAX_S and x['seconds_at_starting_height'] <= STILL_MAX_S
    def hover(x):
        e = x.get('end') or {}
        return bool(x.get('arrived')) and e.get('speed_kmh') == 0 and (e.get('height_m') or 1e9) <= 1000 and (e.get('km_from_target') if e.get('km_from_target') is not None else 1e9) <= 1.0 \
            and (e.get('moved_in_2s_m') or 0) <= 1 and (e.get('height_change_in_2s_m') or 0) <= 1
    num = lambda x: slim(x, 'seconds', 'peak_height_m', 'seconds_at_starting_height', 'seconds_picture_still', 'top_speed_kmh', 'end', 'cancelled')
    checks = [
        chk(f'a flight a sheet starts (PILOT.flyTo), from 390,720 m over London to Chesterfield Substation, {mod.get("leg_km")} km: arrives within {HYPER_MAX_S:g} s', soon(mod), 'WP12B', **num(mod)),
        chk(f'it never sits at its starting height and the picture is never still for more than {STILL_MAX_S:g} s (his recording: 16 s and more at 403,731 m)', moving(mod), 'WP12B', **num(mod)),
        chk(f'the card\'s own Fly here button, the one he pressed, takes the same flight: arrives within {HYPER_MAX_S:g} s with the picture moving', soon(card) and moving(card), 'WP12B', **num(card),
            note='needs the one-line change in pilot.js that WP12B filed as a hunk (/tmp/vk/build/WP12/HUNKS/pilot.js.diff): the button must call PILOT.flyTo'),
        chk('it ends in a hover over the place: speed 0, under 1,000 m, within 1 km of it, still two seconds later', hover(card), 'WP12B', built=True, end=card.get('end'), arrived=card.get('arrived')),
    ]
    verdict(rule, NB, checks, {'bar': f'{HYPER_MAX_S:g} s for "only seconds" (owner addendum 10: "even the longest GB leg takes only seconds"; the same bar as H4)',
                               'picture': 'over each half second the camera must move, along the ground and in height together, at least 2 percent of its own height',
                               'not seen without a browser': 'what is drawn on the way: test_pilot_hyperjump.py', 'modules': r.get('modules')})


# ---------------------------------------------------------------- H25 the three behaviours of RELAY-1812 (addendum 20, fifth recording)
def test_h25_rail_fly_here_and_turning_on_the_spot_keep_working():
    rule = 'H25 the path that works: the rail alone, tap then Fly here, and a full turn on the spot'
    rail, turn, low = page('rail', 'turn', 'flyhere_low')
    if unmeasured(rule, rail, turn, low): return
    keep = 'regression for N1, N2, N3, WP28, A4'          # these pass today: a failure is a broken rule, whoever is in the tree
    up, down, end, e = rail['up'], rail['down'], rail['end'], low.get('end') or {}
    way = lambda x, reach: reach and x['seconds'] <= RAIL_MAX_S and x['max_speed_kmh'] <= 0.1 and x['moved_m'] <= 1
    checks = [
        chk(f'the rail alone climbs from a hover at 233 m to the whole country (450 km): speed 0 throughout, straight up, within {RAIL_MAX_S} s', way(up, up['reached_m'] >= rail['whole_country_m']), keep, built=True, **up),
        chk(f'the rail alone comes back down to under 300 m the same way', way(down, down['reached_m'] <= rail['back_m']), keep, built=True, **down),
        chk('and he is left in a hover: speed 0, height steady', end['speed_kmh'] <= 0.1 and end['height_change_last_second_m'] <= 1, keep, built=True, **end),
        chk('tap, card, Fly here from 45 km ends in a hover on the tapped point: speed 0, within 1 km of it, still two seconds later',
            bool(low.get('arrived')) and e.get('speed_kmh') == 0 and (e.get('km_from_target') if e.get('km_from_target') is not None else 1e9) <= 1.0 and (e.get('moved_in_2s_m') or 0) <= 1, keep, built=True,
            seconds=low.get('seconds'), end=e),
        chk('in a hover at 178 m a full circle on the spot: speed 0, position and height held', turn['swept_deg'] >= 360 and turn['max_speed_kmh'] <= 0.1 and turn['moved_m'] <= 1 and turn['height_change_m'] <= 1,
            keep, built=True, **slim(turn, 'swept_deg', 'seconds', 'max_speed_kmh', 'moved_m', 'height_change_m')),
    ]
    verdict(rule, NB, checks, {'bar': f'{RAIL_MAX_S} s each way for "about fifteen seconds" (RELAY-1812)',
                               'not seen without a browser': 'the tap itself and the chip: test_pilot_flyhere.py; the rail under a real thumb: test_pilot_stick.py', 'modules': rail.get('modules')})


# ---------------------------------------------------------------- H26 a switched-on layer is drawn at every height (addendum 21)
SMALL_PRINT = 'far away only the higher voltages draw'      # the sentence in the owner's screenshot of 18:14
THIN_WORDS = re.compile(r'thinn|simplif|left out|not drawn|cannot (be )?draw|too many to draw|fewer (sections|lines)', re.I)   # words for "this voltage is cut here"; any of them will do


def test_h26_a_switched_on_layer_is_drawn_at_every_height():
    rule = 'H26 a layer he has switched on is drawn at every height, thinned if need be, never dropped without words'
    b = page('budget')
    if unmeasured(rule, b): return
    lv = b['levels']
    short = {k: sorted(set(KVS) - set(v['kinds']) - set(v['thin'])) for k, v in lv.items() if set(KVS) - set(v['kinds']) - set(v['thin'])}
    nodraw = {k: slim(v, 'subs', 'sec') for k, v in lv.items() if not v.get('subs') or not v.get('sec')}
    grid = code_of('pilot-grid.js'); zoom = code_of('pilot-zoomout.js')
    askers = sorted({f for f in modules() if f != 'pilot-budget.js' and re.search(r'\.take(Thin|Even)\s*\(', code_of(f))})
    said = [f for f in modules() if SMALL_PRINT in src(f)]
    words = [f for f in ('pilot-grid.js', 'pilot-zoomout.js', 'pilot-budget.js') if any(THIN_WORDS.search(x) for x in visible_strings(f))]
    checks = [
        chk('the phone budget allows all four voltages at each of its six heights, in full or as a thin stroke', len(lv) == 6 and not short, 'WP14', missing_by_level=short,
            levels={k: {'kinds': v['kinds'], 'thin': v['thin']} for k, v in lv.items()}),
        chk('substations and the secondaries have a drawing at each of the six heights (points or a cloud)', not nodraw, 'WP14', none_at=nodraw),
        chk('the whole-country layer draws 132 and 66 kV, not 400 and 275 kV alone', "'132'" in zoom and "'66'" in zoom, 'B11',
            kinds=re.findall(r"\w*KINDS\s*=\s*\[[^\]]*\]", zoom)[:3]),
        chk('the grid layer takes its voltages from the budget (full and thin), not from its own height table', bool(re.search(r'\.kinds\b', grid)) and bool(re.search(r'\.thin\b', grid)), 'B11',
            note='this is B11\'s hunk for pilot-grid.js (/tmp/vk/build/B11/HUNKS/pilot-grid.js.diff): with B11 in the tree and the hunk left out, 132 kV still stops at 6 km',
            height_table=where('pilot-grid.js', r'function lodKinds')),
        chk('some drawing module asks the budget for the thin strokes it reserves', bool(askers), 'B11', askers=askers),
        chk(f'no panel says "{SMALL_PRINT}"', not said, 'B11', files=said, lines=[w for f in said for w in where(f, re.escape(SMALL_PRINT), code=False)]),
        chk('a voltage that is thinned or cannot be drawn at a height says so in words', bool(words), 'B11', files=words),
    ]
    verdict(rule, NB, checks, {'not seen without a browser': 'the ink itself at 13 km and 300 km: test_pilot_wide_kinds.py (B11), and H13 in this file', 'modules': b.get('modules')})


# ---------------------------------------------------------------- H27 always dark, never a light start (addenda 7 and 8)
def _lum(hexcol):
    h = hexcol.lstrip('#'); h = ''.join(x * 2 for x in h) if len(h) in (3, 4) else h
    return (0.2126 * int(h[0:2], 16) + 0.7152 * int(h[2:4], 16) + 0.0722 * int(h[4:6], 16)) / 255


def light_surfaces_css():
    """near-white surfaces in the theme's stylesheets. Not counted: an accent colour (a selected state, INDEX.md decision 2),
    and a glyph, which is a pseudo-element or a box declared under 24 px each way (a knob, an arrowhead): not a surface."""
    out = []
    for f in sorted(THEME.glob('pilot*.css')):
        css = re.sub(r'/\*.*?\*/', lambda m: re.sub(r'[^\n]', ' ', m.group(0)), f.read_text(errors='ignore'), flags=re.S)
        for m in re.finditer(r'([^{}]+)\{([^{}]*)\}', css):
            wh = [float(x) for x in re.findall(r'(?<![-\w])(?:width|height)\s*:\s*([\d.]+)px', m.group(2))]
            if re.search(r'::?(before|after)\b', m.group(1)) or (len(wh) >= 2 and max(wh) < 24): continue
            for d in re.finditer(r'(?<![-\w])background(?:-color)?\s*:\s*([^;]+)', m.group(2)):
                for c in re.finditer(r'#[0-9a-fA-F]{3,8}\b', d.group(1)):
                    h = c.group(0).lstrip('#'); h = ''.join(x * 2 for x in h) if len(h) in (3, 4) else h
                    rgb = [int(h[i:i + 2], 16) for i in (0, 2, 4)]; a = int(h[6:8], 16) / 255 if len(h) == 8 else 1
                    if a >= 0.35 and _lum(h[:6]) > 0.6 and max(rgb) - min(rgb) < 40:
                        out.append(f'{f.name}:{css.count(chr(10), 0, m.start(2)) + 1} {m.group(1).strip()[-40:]} {c.group(0)}')
    return out


def test_h27_always_dark_and_never_a_light_start():
    rule = 'H27 the app is always dark, never opens on a light view, and no screen draws OpenStreetMap standard tiles'
    v = page('view_start')
    if unmeasured(rule, v): return
    cases = v['cases']; mode_src = code_of('pilot-modes.js')
    never = {k: cases.get(k) for k in ('nothing_stored', 'light_style', 'street', 'map_street', 'old_street_mode')}
    # a fresh visit and an old Street choice open on Satellite (addendum 8); a remembered light style must not come back
    # as light (addendum 7): today it opens on Satellite, and a dark view would satisfy the owner's words as well
    wrong = {k: c for k, c in never.items() if not c or c.get('style') == 'light' or c.get('mode') == 'light' or (k != 'light_style' and c.get('view') != 'sat')
             or c.get('view') not in ('sat', 'map', 'highway')}
    has_light = bool(re.search(r'light_all|\blight\s*:', mode_src))
    bgs = re.findall(r"\bbg\s*:\s*'(#[0-9a-fA-F]{3,8})'", mode_src)
    osm = [w for f in ('pilot-modes.js', 'pilot-view.js') for w in where(f, r'tile\.openstreetmap\.org')]
    osm_else = [w for f in modules() if f not in ('pilot-modes.js', 'pilot-view.js') for w in where(f, r'tile\.openstreetmap\.org')]
    white = light_surfaces_css()
    checks = [
        chk('a fresh visit, a remembered light Map and a remembered Street choice all open on Satellite, never on a light view', not wrong, 'WP13', wrong=wrong, cases=never),
        chk('a remembered dark Map or Grid Highway is still restored (only light and Street are refused)',
            (cases.get('dark_map') or {}).get('view') == 'map' and (cases.get('dark_map') or {}).get('style') == 'dark' and (cases.get('highway') or {}).get('view') == 'highway', 'WP13',
            dark_map=cases.get('dark_map'), highway=cases.get('highway')),
        chk('the bare ground beyond the tiles is dark under every Map style', bool(bgs) and all(_lum(c) <= 0.12 for c in bgs), 'WP13', ground_colours=bgs),
        chk('while a light Map style is offered for comparison, it is drawn dimmed under the dark controls', not has_light or bool(re.search(r"id\s*:\s*'view-dim'", code_of('pilot-view.js'))), 'WP13',
            light_style_offered=has_light, note='Light is one constant to delete if the owner does not want it (INDEX.md point 13); with no light style this check has nothing to hold'),
        chk('the view modules name no OpenStreetMap standard tile address', not osm, 'WP13', lines=osm),
        # Coordinator's ruling, RELAY-1939 point 3: the Go to overview map (GO's map button, the O key) is covered by the
        # owner's words in addenda 6 to 8 ("If in doubt re colour scheme use Gridatlas", "I prefer carto to OSM colours").
        # It is to use the Map view's CARTO dark tiles and credit, with dark chrome and a dark attribution bar (D3).
        chk('no other screen draws OpenStreetMap standard tiles: the Go to overview map is CARTO dark, as the Map view is', not osm_else, 'D3', lines=osm_else),
        chk('no stylesheet gives any surface a near-white background (the overview map\'s attribution bar is dark too)', not white, 'D3', surfaces=white),
    ]
    verdict(rule, NB, checks, {'not seen without a browser': 'the colours on screen in every view: test_pilot_v2_guard.py G10 and test_pilot_view.py (H19 points at them)',
                               'ruling': 'the two checks that name D3 are the coordinator\'s ruling in RELAY-1939, from the owner\'s words in addenda 6 to 8; '
                                         'an accent colour on a pressed control is a selected state, not a light surface (INDEX.md decision 2)',
                               'modules': v.get('modules')})


# ---------------------------------------------------------------- H28 towers only where the source says overhead; cables still, never animated (addenda 5, 16, 17)
ASKS_SEEN = re.compile(r'\b(?:P|PILOT)\.seen\s*\(|\bseenPoints\s*\(|\bseenOf\s*\(|\btowerOK\s*\(')   # a call, not a variable that happens to be named seen


def test_h28_towers_only_on_sections_mapped_overhead_and_cables_never_animated():
    rule = 'H28 towers stand only on sections mapped as overhead; a cable is a still marker; one function answers "can this be seen?"'
    s = page('seen')
    if unmeasured(rule, s): return
    sec, sub = s.get('sections') or {}, s.get('substations') or {}
    definers = sorted({f for f in modules() if re.search(r'\b(P|PILOT)\.seen\s*=(?!=)', code_of(f))})   # an assignment, not a comparison (A8b's form; pilot-pylons.js asks typeof P.seen === 'function')
    drawers = sorted({f for f in modules() if f != 'pilot.js' and (f == 'pilot-pylons.js' or re.search(r'(?i)function\s+\w*(tower|pylon)\w*\s*\(', code_of(f)))})
    blind = [f for f in drawers if not ASKS_SEEN.search(code_of(f))]
    risers = sorted({f for f in modules() if re.search(r'(?i)\brise\w*\s*[=(:]|RISE_MS', code_of(f))})
    blind_rise = [f for f in risers if not ASKS_SEEN.search(code_of(f))]
    checks = [
        chk('PILOT.seen exists and one module defines it', bool(s.get('has_seen')) and len(definers) == 1, 'WP15B', defined_in=definers),
        chk('a section tagged as an overhead line is "seen"; a cable is "hidden"; a line tagged underground or in a tunnel is "hidden"',
            sec.get('overhead_line') == 'seen' and sec.get('cable') == 'hidden' and sec.get('line_tagged_underground') == 'hidden' and sec.get('line_in_tunnel') == 'hidden', 'WP15B', answers=sec),
        chk('where the source is silent the answer is "not recorded", never a guess', sec.get('no_tags') == 'not recorded' and sec.get('nothing') == 'not recorded' and sub.get('no_tags') == 'not recorded', 'WP15B',
            section=sec.get('no_tags'), substation=sub.get('no_tags')),
        chk('a substation tagged outdoor is "seen"; indoor, underground or a building is "hidden"',
            sub.get('outdoor') == 'seen' and all(sub.get(k) == 'hidden' for k in ('indoor', 'underground', 'building')), 'WP15B', answers=sub),
        chk('every module that draws towers or pylons asks that function', bool(drawers) and not blind, 'WP15B', drawers=drawers, not_asking=blind),
        chk('every module that makes something rise asks that function first', not blind_rise, 'WP15B', rising_in=risers, not_asking=blind_rise),
    ]
    verdict(rule, NB, checks, {'working rule': 'deciding "seen" from the source tags is the coordinator\'s working rule (addenda 16 and 17; INDEX.md point 6), which the owner may overrule',
                               'not seen without a browser': 'that a cable is still drawn and nothing on it moves: test_pilot_lines3d.py (test_seen_api, test_tower_rise_only_with_motion_and_only_when_seen); '
                                                             'the wording is H18', 'modules': s.get('modules')})


# ---------------------------------------------------------------- H29 an identifier is never a label (RELAY-1812; addenda 20, 22)
ID_LABEL = re.compile(r'\.label\(\s*DATA\.ids\[|(?:\bvar\s+)?(\w+)\s*=\s*DATA\.ids\[[^\]]*\]\s*,[^;]{0,200};[^}]{0,400}fillText\(\s*\1\b', re.S)


def test_h29_an_identifier_is_never_used_as_a_label():
    rule = 'H29 names where there are names, nothing where there are not: an identifier is never drawn as a label'
    hits = where('pilot-ukpn.js', ID_LABEL.pattern, re.S)
    checks = [chk('the secondaries layer never draws a site\'s identifier (EPN-S..., LPN-S...) as its label; the identifier belongs on the card', not hits, 'N5', lines=hits)]
    verdict(rule, NB, checks, {'seen in': 'the owner\'s recordings A, E and F', 'not seen without a browser': 'the labels on screen over London'})


# ---------------------------------------------------------------- H30 touching the stick cancels a flight into a hover (addendum 10)
def test_h30_touching_the_stick_cancels_a_flight_into_a_hover():
    rule = 'H30 a long flight is cancelled at any moment by touching the stick, which leaves him hovering where he is'
    c = page('cancel')
    if unmeasured(rule, c): return
    checks = [
        chk(f'a touch on the stick one second into a {c["leg_km"]} km flight ends the flight (no arrival at the far end)', not c['arrived_anyway'] and c['km_from_target_at_end'] > 10, 'WP12', built=True,
            **slim(c, 'arrived_anyway', 'km_from_target_at_end')),
        chk(f'and leaves a hover: at rest within {RELEASE_MAX_S} s, then position and height held', c.get('stop_s') is not None and c['stop_s'] <= RELEASE_MAX_S and c['moved_in_last_2s_m'] <= 1 and c['height_change_in_last_2s_m'] <= 1,
            'WP12B', **slim(c, 'speed_kmh_at_touch', 'height_at_touch_m', 'stop_s', 'speed_kmh_1p5s_after', 'speed_kmh_6s_after')),
    ]
    verdict(rule, NB, checks, {'modules': c.get('modules')})


# ---------------------------------------------------------------- H31 the feel is off under reduced motion (addendum 11)
def test_h31_first_person_feel_is_off_under_reduced_motion():
    rule = 'H31 the first-person feel scales down or off under reduced motion, and letting go still stops'
    r = page('reduced')
    if unmeasured(rule, r): return
    w = r.get('worst_effect') or {}
    checks = [
        chk('the flight feel is built (bank, nose, heave, ground rush, hover drift)', bool(r.get('has_feel')), 'WP28'),
        chk('under reduced motion every effect is zero through a hard turn and a stop', bool(r.get('has_feel')) and all(abs(x) < 1e-9 for x in w.values()) and not r.get('transform'), 'WP28', worst=w, transform=r.get('transform')),
        chk(f'under reduced motion letting go still stops within {RELEASE_MAX_S} s', r.get('stop_s') is not None and r['stop_s'] <= RELEASE_MAX_S, 'WP28', stop_s=r.get('stop_s'), speed_kmh_4s_after=r.get('speed_kmh_4s_after')),
    ]
    verdict(rule, NB, checks, {'not seen without a browser': 'the size of each effect with motion on, and the phone frame budget: test_pilot_stick.py', 'modules': r.get('modules')})


# ---------------------------------------------------------------- H32 joined both ways with GridAtlas (addendum 20)
def test_h32_the_way_out_to_gridatlas_and_the_way_back():
    rule = 'H32 Drone View and GridAtlas are joined both ways at the same place'
    fuse = code_of('pilot-fuse.js')
    checks = [
        chk('the hand-off module is in the tree', bool(fuse), 'WP22 (A5)'),
        chk('it reads the place a GridAtlas link carries (latitude and longitude), so the way back lands there', bool(re.search(r'latitude', fuse)) and bool(re.search(r'longitude', fuse)), 'WP22 (A5)',
            note='H6 measures the round trip in a browser; today Drone View opened with GridAtlas\'s own parameters stays over London'),
        chk('it writes the address GridAtlas reads (source_app says where the link came from)', bool(re.search(r'source_app', fuse)), 'WP22 (A5)'),
    ]
    verdict(rule, NB, checks, {'not seen without a browser': 'the round trip itself: H6 in this file and test_gridnav_parity.py::test_handoff_round_trip'})


# ---------------------------------------------------------------- H33 an estimate says it is an estimate (addendum 18)
ESTIMATE_WORDS = 'straight-line estimate, not a route'


def test_h33_a_straight_line_estimate_says_it_is_an_estimate():
    rule = 'H33 where no route is mapped, a straight line between two assets is labelled "straight-line estimate, not a route"'
    drawers = sorted({f for f in modules() if re.search(r'(?i)estimate', ' '.join(visible_strings(f))) and re.search(r'(?i)straight', ' '.join(visible_strings(f)))})
    said = sorted({f for f in modules() if any(ESTIMATE_WORDS in x.lower() for x in visible_strings(f))})
    checks = [chk(f'a module that draws such a line carries the words "{ESTIMATE_WORDS}"', bool(said), 'B01, A10', says_it=said, speaks_of_straight_estimates=drawers,
                  note='B01 (READY, not merged) says it for the hops of Next and Previous. No package draws estimates between other assets yet: the design lanes K04, K06, K07 and K09 '
                       'decide which pairs get one, and A10 turns that into packages')]
    verdict(rule, NB, checks, {'not seen without a browser': 'that the line carries no towers and nothing on it moves'})


# ---------------------------------------------------------------- H34 the same test in GridAtlas (addendum 23)
G1_TEST = r'(?im)^def (test_(?:\w*_)?g1(?:_\w*)?)\('      # "g1" as a word of the name: not the guard test's G10


def g1_tests():
    """tests of journey G1 in the cross-app test files (the parity test, or a file named for the journey)"""
    files = [f for f in THEME.glob('test_*.py') if re.search(r'parity|journey|_g1', f.name)]
    return sorted({f'{f.name}::{m}' for f in files for m in re.findall(G1_TEST, f.read_text(errors='ignore'))})


def test_h34_the_same_journey_is_tested_in_gridatlas_side_by_side():
    rule = 'H34 when in doubt, the same test in GridAtlas: journey G1 is tested side by side'
    found = g1_tests()
    checks = [chk('an automated test runs journey G1 in both apps (every voltage and substation over the whole country, satellite, down to one site, nothing disappears, the seconds)', bool(found), 'A9', tests=found)]
    verdict(rule, NB, checks, {'bar': 'GridAtlas\'s result: about seventeen seconds, nothing disappears (owner addendum 23)'})


# ---------------------------------------------------------------- H35 what the product never says (addendum 14, coordinator's working rules)
NEVER_SAID = [('ranks an asset by the harm its loss would cause', re.compile(r'\b(most |highly )?(critical|vulnerable|sensitive) (asset|substation|node|site|circuit)s?\b|\bsingle points? of failure\b|\bweak(est)? points?\b|\b(sabotage|attack surface)\b', re.I)),
              ('names an organisation as at fault', re.compile(r'\b(incompeten\w+|monopol\w+|negligen\w+|at fault|to blame|mismanag\w+)\b', re.I)),
              ('gives protection, access or operational detail', re.compile(r'\b(access code|key ?code|cctv|security (guard|camera|fence|patrol)s?|protection (setting|relay)s?|switching (schedule|programme))\b', re.I))]


def test_h35_no_ranking_by_harm_no_blame_no_operational_detail():
    rule = 'H35 the product shows measured facts and their sources: it ranks nothing by harm, blames no one, shows no protection or access detail'
    hits = []
    for f in modules() + ['pilot.html']:
        for x in visible_strings(f):
            for what, rx in NEVER_SAID:
                m = rx.search(x)
                if m and not NEGATION.search(x[:m.start()]): hits.append({'file': f, 'kind': what, 'text': x[max(0, m.start() - 40):m.end() + 40]})
    checks = [chk('no visible string in the theme does any of the three', not hits, 'every package (wording)', built=True, hits=hits[:20], n=len(hits))]
    verdict(rule, NB, checks, {'working rule': 'these are the coordinator\'s readings of addendum 14 (points 3 and 4), which the owner may change'})


# ---------------------------------------------------------------- H36 the arrival says something a newcomer understands (addendum 19; RELAY-1812)
def test_h36_a_flight_is_not_hidden_and_the_arrival_is_not_cryptic():
    rule = 'H36 a sheet folds away when the flight it started begins, and the arrival chip says something a newcomer understands or stays silent'
    sh = page('sheet')
    if unmeasured(rule, sh): return
    chip = [w for f in modules() for w in where(f, r"'LiDAR unknown here'")]
    checks = [
        chk('a row tapped in a sheet that covers the lower half starts a flight: one second into it the sheet has folded away (his recording: it stayed open for the whole flight)',
            sh.get('open_before') == 'rules-probe' and bool(sh.get('flying')) and sh.get('open_one_second_into_the_flight') is None, 'N3',
            **slim(sh, 'open_before', 'flying', 'open_one_second_into_the_flight')),
        chk('no chip reads "LiDAR unknown here"', not chip, 'N3', lines=chip),
    ]
    verdict(rule, NB, checks, {'seen in': 'the owner\'s recordings B, C and E',
                               'not seen without a browser': 'how much of the screen a real sheet covers, and each sheet\'s own rows: test_pilot_inspect.py (N3) and test_pilot_v2_guard.py G8',
                               'modules': sh.get('modules')})


# ---------------------------------------------------------------- H37 the go or no-go checklist names real tests (WP30)
CHECKLIST = '../../../docs/testers/GO-NO-GO.md'


def checklist_names(text):
    """every test the checklist names: (row, file, function or None, the branch it says the test is on or None)"""
    out = []
    for line in text.splitlines():
        cells = [c.strip() for c in line.split('|')]
        if len(cells) < 5 or not re.fullmatch(r'[ABC]\d+', cells[1] or ''): continue
        row = cells[1]
        for cell in cells[2:]:
            last = None
            for m in re.finditer(r'`([^`]+)`([^`]*)', cell):
                name, tail = m.group(1), m.group(2)
                f, _, fn = name.partition('::')
                if not f and fn and last: f = last                       # `::test_x` after `file.py::test_y`
                if not re.fullmatch(r'[\w.-]+\.(py|mjs|sh)', f or ''): continue
                last = f
                on = re.search(r'\(([^)]*)\)', tail); on = on.group(1) if on else ''
                pkg = re.search(r'pkg/([\w-]+)', on); planned = re.search(r'planned \((\w+)\)', tail)
                out.append((row, f, fn or None, pkg.group(1) if pkg else planned.group(1) if planned else None))
    return out


def find_test(f, fn):
    """is this test in the tree? (theme folder, then tools/explore/live)"""
    for d in (THEME, THEME.parent / 'live', Path('/tmp/vk/build/bin')):
        p = d / f
        if p.exists():
            return True if not fn else bool(re.search(rf'(?m)^(async\s+)?def {re.escape(fn)}\(', p.read_text(errors='ignore')))
    return False


def test_h37_the_go_no_go_checklist_names_real_tests():
    rule = 'H37 every automated test the go or no-go checklist names is in the tree'
    doc = THEME / CHECKLIST
    if not doc.exists():
        verdict(rule, NB, [chk('the checklist is in the tree (docs/testers/GO-NO-GO.md)', False, 'WP30')]); return
    names = checklist_names(doc.read_text(errors='ignore'))
    missing = [(row, f, fn, pkg) for row, f, fn, pkg in names if not find_test(f, fn)]
    here = [m for m in missing if not m[3]]                               # the checklist says it is in the tree, and it is not
    checks = [chk('the checklist names at least 25 tests', len(names) >= 25, 'WP30', n=len(names)),
              chk('every test it says is in the tree is there, by file and by function name', not here, 'WP30', built=True, not_found=[f'{r}: {f}' + (f'::{fn}' if fn else '') for r, f, fn, _ in here])]
    for pkg in sorted({m[3] for m in missing if m[3]}):
        mine = [f'{r}: {f}' + (f'::{fn}' if fn else '') for r, f, fn, p in missing if p == pkg]
        checks.append(chk(f'the tests it says are on pkg/{pkg} have landed', False, pkg, built=False, waiting_for_tests=mine))
    verdict(rule, NB, checks, {'named': len(names), 'not in the tree': len(missing)})


# ---------------------------------------------------------------- H38 every long flight he starts takes only seconds (addendum 10)
def test_h38_the_place_tour_takes_the_same_fast_flight():
    rule = 'H38 every flight he starts over 50 miles takes only seconds: the place tour\'s Next as well'
    t = page('tour')
    if unmeasured(rule, t): return
    checks = [chk(f'Next place in the tour, {t.get("leg_km")} km away (over 50 miles): arrives within {HYPER_MAX_S:g} s', bool(t.get('arrived')) and t['seconds'] <= HYPER_MAX_S, 'WP12B',
                  **slim(t, 'from', 'to', 'leg_km', 'seconds', 'top_speed_kmh'),
                  note='the place tour (N and P, the card bar, PILOT.tour) calls the core flight at pilot.js flyToPlace, not PILOT.flyTo, so the one clock does not reach it'),
              chk('and ends in a hover', bool(t.get('arrived')) and (t.get('end') or {}).get('speed_kmh') == 0, 'WP12B', built=True, end=t.get('end'))]
    verdict(rule, NB, checks, {'basis': 'owner addendum 10 ("supersonic speeds to navigate long distances ... more than 50 miles away", "even the longest GB leg takes only seconds"); '
                                        'order WP12B: "one clock and one profile for every flight the user starts". Whether the place tour is such a flight is the coordinator\'s to confirm',
                               'modules': t.get('modules')})


# ---------------------------------------------------------------- the register of rules
# kind: 'browser' takes the one browser slot (run through brun.sh); 'no browser' needs node and nothing else.
RULES = [
    ('H0', 'test_h0_default_satellite_near_wire_far', 'browser', 'It opens on satellite near the camera with the dark wire to the horizon; VIEW holds Satellite, Grid Highway and Map, no Street.', 'addenda 4, 6, 7, 8', 'WP13, WP09'),
    ('H1', 'test_h1_pure_dark_all_layers', 'browser', 'The dark wireframe Grid Highway is one tap away in VIEW with every grid layer on.', 'brief; addendum 7', 'WP13'),
    ('H2', 'test_h2_wireframe_horizon', 'browser', 'The wire ground reaches the horizon at every height, with no hard edge.', 'brief', 'WP18'),
    ('H3', 'test_h3_zoom_out_whole_network', 'browser', 'Zooming out shows the whole GB network; 132 and 66 kV are still drawn.', 'brief; addendum 2', 'WP19, B11'),
    ('H4', 'test_h4_fast_jump', 'browser', 'A jump from node to node is fast, an arc whose height grows with distance, with next and previous.', 'brief', 'WP12'),
    ('H5', 'test_h5_navigate_api', 'browser', 'window.gridatlas.navigate keeps its contract and rejects honestly.', 'brief', 'WP12'),
    ('H6', 'test_h6_handoff', 'browser', 'Drone View and GridAtlas hand off to each other at the same place.', 'brief; addendum 20', 'WP22 (A5), WP29'),
    ('H7', 'test_h7_honesty_and_wording', 'browser', 'The honesty line is one tap away; no live claim, no religious term, no owner first name.', 'brief', 'WP26'),
    ('H8', 'test_h8_v2_ui_unchanged', 'browser', 'No new permanent buttons; the bottom row is unchanged.', 'brief', 'WP17'),
    ('H9', 'test_h9_lidar_countdown', 'browser', 'LiDAR loads only after arrival, after a five second countdown that moving cancels and a tap skips.', 'addenda 1, 4', 'WP20'),
    ('H10', 'test_h10_compass_from_satnav', 'browser', 'A clear compass turns with the heading, vendored from GridAtlas SatNav with its commit.', 'addendum 1', 'WP27'),
    ('H11', 'test_h11_gps', 'browser', 'Location is asked for only on a tap, never on load; refused, it says "location unknown".', 'addendum 1', 'WP27'),
    ('H12', 'test_h12_offline', 'browser', 'Make available offline: size first, progress, remove; then it flies offline.', 'addendum 1', 'WP36'),
    ('H13', 'test_h13_four_voltages_every_height', 'browser', '400, 275, 132 and 66 kV each draw at street, regional and national height; all substations are there.', 'addenda 2, 21', 'WP15, B11, WP11'),
    ('H14', 'test_h14_ukpn_cloud_unknown_never_zero', 'browser', 'The UKPN secondaries are a cloud at regional height; unknown is never shown as zero.', 'addendum 3', 'WP23, WP26'),
    ('H15', 'test_h15_landmarks', 'browser', 'Landmarks are listed by the REPD rule and arrive on satellite with their credit.', 'addendum 3', 'WP16, WP32'),
    ('H16', 'test_h16_no_lidar_in_flight', 'browser', 'LiDAR never loads during a flight.', 'addendum 4', 'WP20'),
    ('H17', 'test_h17_grid_off_no_lines_towers_only_mapped', 'browser', 'With every GRID row off no line and no tower is left on screen.', 'addendum 5', 'WP15'),
    ('H18', 'test_h18_no_tower_where_none_mapped', 'browser', 'No tower is drawn or claimed in words where none is mapped; silence reads "overhead or underground: not recorded".', 'addendum 5', 'WP15, WP15B'),
    ('H19', 'test_h19_dark_in_every_view_no_osm', 'browser', 'Chrome, sky and bare ground are dark in every view (measured by the guard test G9 and G10).', 'addenda 7, 8', 'WP17, WP13'),
    ('H20', 'test_h20_map_is_carto_with_credit', 'browser', 'Map uses locally toned Esri imagery, dark by default, with its credit; no CARTO or OpenStreetMap standard tiles.', 'addenda 6, 8', 'WP13'),
    ('H21', 'test_h21_long_leg_supersonic_short_leg_low', 'browser', 'Over 50 miles a flight climbs and passes Mach 1; at or under 50 miles it stays low.', 'addendum 10; RELAY-1841', 'WP12'),
    ('H22', 'test_h22_release_means_hover', 'no browser', 'Let go and it stops: within about a second, at any height, with FAST on or off, and it holds position and height.', 'addenda 9, 19 ("Can\'t stop")', 'WP28'),
    ('H23', 'test_h23_fast_never_flies_by_itself_and_he_can_inch', 'no browser', 'Nothing flies or climbs by itself, and a small push is a small, steady speed.', 'addenda 19, 20', 'N1, N2'),
    ('H24', 'test_h24_fly_here_from_the_whole_country_view_arrives_with_the_picture_moving', 'no browser', 'Fly here from the whole-country view arrives in seconds with the picture moving the whole way.', 'addenda 22, 10', 'WP12B'),
    ('H25', 'test_h25_rail_fly_here_and_turning_on_the_spot_keep_working', 'no browser', 'The rail alone goes from a hover to the whole country and back at speed 0; tap, card, Fly here ends in a hover on the point; a full turn on the spot.', 'RELAY-1812; addendum 20', 'regression for N1, N2, N3, WP28, A4'),
    ('H26', 'test_h26_a_switched_on_layer_is_drawn_at_every_height', 'no browser', 'A layer he has switched on is drawn at every height: thinned if need be, never dropped without words.', 'addendum 21', 'B11, A7'),
    ('H27', 'test_h27_always_dark_and_never_a_light_start', 'no browser', 'The app is always dark and never opens on a light view; no screen draws OpenStreetMap standard tiles.', 'addenda 6, 7, 8; RELAY-1939', 'WP13; D3 for the Go to overview map'),
    ('H28', 'test_h28_towers_only_on_sections_mapped_overhead_and_cables_never_animated', 'no browser', 'Towers stand only on sections mapped as overhead; a cable is a still marker; one function answers "can this be seen?".', 'addenda 5, 16, 17', 'WP15B, N4'),
    ('H29', 'test_h29_an_identifier_is_never_used_as_a_label', 'no browser', 'Names where there are names, nothing where there are not: an identifier is never a label.', 'RELAY-1812; addenda 20, 22', 'N5'),
    ('H30', 'test_h30_touching_the_stick_cancels_a_flight_into_a_hover', 'no browser', 'Touching the stick cancels a flight at any moment and leaves a hover.', 'addendum 10', 'WP12B'),
    ('H31', 'test_h31_first_person_feel_is_off_under_reduced_motion', 'no browser', 'The first-person feel scales down or off under reduced motion.', 'addendum 11', 'WP28'),
    ('H32', 'test_h32_the_way_out_to_gridatlas_and_the_way_back', 'no browser', 'Drone View and GridAtlas are joined both ways at the same place.', 'addendum 20', 'WP22 (A5)'),
    ('H33', 'test_h33_a_straight_line_estimate_says_it_is_an_estimate', 'no browser', 'Where no route is mapped, a straight line between assets says "straight-line estimate, not a route".', 'addendum 18', 'B01 for Next hops; A10 for the rest (no build package yet)'),
    ('H34', 'test_h34_the_same_journey_is_tested_in_gridatlas_side_by_side', 'no browser', 'When in doubt, the same test in GridAtlas: journey G1 is tested side by side.', 'addendum 23', 'A9'),
    ('H35', 'test_h35_no_ranking_by_harm_no_blame_no_operational_detail', 'no browser', 'The product ranks nothing by harm, blames no one and shows no protection or access detail.', 'addendum 14 (coordinator\'s working rules)', 'every package'),
    ('H36', 'test_h36_a_flight_is_not_hidden_and_the_arrival_is_not_cryptic', 'no browser', 'A sheet folds away when its flight begins; the arrival chip says something a newcomer understands or stays silent.', 'addendum 19; RELAY-1812', 'N3'),
    ('H37', 'test_h37_the_go_no_go_checklist_names_real_tests', 'no browser', 'Every automated test the go or no-go checklist names is in the tree.', 'WP30\'s checklist', 'WP30'),
    ('H38', 'test_h38_the_place_tour_takes_the_same_fast_flight', 'no browser', 'Every flight he starts over 50 miles takes only seconds: the place tour\'s Next as well.', 'addendum 10', 'WP12B'),
]
# Rulings with no rule here, and why (so nobody reads the gap as an oversight).
NO_RULE = [
    ('addenda 12, 13, 15', 'Neural first, the Kuiper, clusters of Kuipers: about the swarm and its ledger, not about Drone View. Kept by ops/bin/neural.py and orders/SUN-1.md.'),
    ('addendum 14, the purpose', '"Compress time": the measure is seconds from a question to its answer on a phone. No automated rule; H24 and H34 hold two of its clocks.'),
    ('addendum 19, the name drawn twice or four times', 'Needs the real modules and data drawing together: lane A2 ports it to its headless harness. Checklist row B12 stays by hand until then.'),
    ('addendum 19, pylons that rise; RELAY-1812, lit ground to the horizon', 'What is drawn and how it looks: browser tests of N4 (pilot-pylons.js) and of B06 and A6 (test_pilot_tiles.py). H28 holds the rule for where a tower may stand.'),
    ('addendum 20, the 10 km survey window', 'A design direction (orders/SURVEY-WINDOW.md, lane S1): no rule until the owner has seen the design.'),
    ('addendum 22 point 3 and A4, pinch and drag from high', 'Lane A4 is building pilot-maphand.js with its own tests; a rule follows when it is READY.'),
    ('addendum 24', '"Approved" and ten more lanes: about the swarm, not the product.'),
]


def rules_table():
    lines = ['| Rule | Kind | The rule | Protects | Built by | Test |', '|---|---|---|---|---|---|']
    for rid, fn, kind, sentence, protects, pkg in RULES:
        lines.append(f'| {rid} | {kind} | {sentence} | {protects} | {pkg} | `{fn}` |')
    lines += ['', 'Rulings with no rule here:', ''] + [f'- {a}: {b}' for a, b in NO_RULE]
    return '\n'.join(lines)


def test_register_matches_the_file():
    """every rule in the register is a test in this file, every rule test is in the register, and the kind is true"""
    me = Path(__file__).read_text()
    defs = set(re.findall(r'(?m)^def (test_h\d+\w*)\(', me))
    assert {r[1] for r in RULES} == defs, sorted({r[1] for r in RULES} ^ defs)
    for rid, fn, kind, *_ in RULES:
        takes_browser = bool(re.search(rf'(?m)^def {fn}\(sc\)', me))
        assert takes_browser == (kind == 'browser'), (rid, kind)
        assert fn.startswith('test_' + rid.lower() + '_'), (rid, fn)


# ---------------------------------------------------------------- baseline maker
def make_baseline(outdir):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    gen = _serve()
    url = next(gen)
    with sync_playwright() as p:
        b = launch(p)
        for w, h in SIZES:
            v = new_view(b, url, w, h); open_page(v); r = rest_census(v)
            cats = [c['name'] or c['text'] for c in V2.bottom_row(r['controls'], r['vw'], r['vh'], w >= 900)[0]]
            (out / f'{w}x{h}.json').write_text(json.dumps({'sha': os.environ.get('BASE_SHA', ''), 'cats': cats, 'buttons': btn_names(r, w),
                                                           'controls': [V2.label(c)[:50] for c in r['controls']]}, indent=1))
            v.pg.screenshot(path=str(out / f'{w}x{h}-rest.png'))
            print(w, h, cats, len(r['controls']))
            v.ctx.close()
        b.close()
    try: next(gen)
    except StopIteration: pass


if __name__ == '__main__' and len(sys.argv) > 2 and sys.argv[1] == 'baseline':
    make_baseline(sys.argv[2])
elif __name__ == '__main__' and len(sys.argv) > 1 and sys.argv[1] == 'rules':        # the register, as a table
    print(rules_table())
elif __name__ == '__main__' and len(sys.argv) > 1 and sys.argv[1] == 'nobrowser':    # the no-browser rules, named one by one
    rel = os.path.relpath(Path(__file__).resolve())
    print(' '.join(f'{rel}::{fn}' for _, fn, kind, *_ in RULES if kind == 'no browser') + f' {rel}::test_register_matches_the_file')
