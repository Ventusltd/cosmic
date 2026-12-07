"""No-browser tests for Drone View's half of the join with GridAtlas (pilot-fuse.js; lane A5: the hand-off part of scope
package WP22, package 1 of the design S1, "land by link, Back to the map"). The module's shipped bytes run in node on a
stand-in page, and every number is checked against an independent model written here from the two apps' own lines.
The last tests run the real core as well, on the headless harness, when it and B04's reader are in reach.

  python3 -m pytest -q -p no:cacheprovider tools/explore/theme/test_pilot_fuse.py

What "the same place" means, and what is proved:
  place   the map's centre and the screen's centre are the same ground. Out: the ground at the crosshair, or a card's
          own coordinates. In: the camera looks straight at the linked point, so the point is on the crosshair
          (S1's test: a GridAtlas-form link for REPD 6502 ends in a hover within 24 px of the site).
          A round trip returns the place within 1 m (rounding to 5 and 6 decimals; nothing else moves it).
  ground  the ground across the screen at that place is the ground across the map, on the same phone. A round trip
          returns the map's zoom within 0.02 of a level (1.4 percent of scale) from zoom 5 to 18.
  back    the module adds no history entry and no unload listener (the browser test shows Back leaving at once).

The model's sources (nothing is copied between the repositories; each number is cited where it is used):
  Drone View    cosmic theme/pilot.js: resize() focal length = 0.62 x the longer side; flyTo() puts the camera `dist`
                short of a target at `alt` above its ground and looks straight at it (800 m and 230 m when not given;
                alt at least 15 m, at most 1,000 km); step() tips the camera down by itself above 30 km.
  GridAtlas     gridatlas@98b5004c atlas/modules/202611222130-sld-without-layout.js: latitude, longitude (:6694-6695),
                zoom 3..18 (:6719-6722) framed for a 393 px wide screen (:6730-6731), the card label project (:6701),
                repd_ref (:6696), the flight to the point (:6960-6961). MapLibre GL JS: the world is 512 CSS px wide
                at zoom 0.
  its 3D link   the navigate contract's handoffUrl('pilot', { lat, lon, zoom, node }) (theme/gridnav-core.js): six
                decimals, zoom to two, source_app=gridatlas. The GridAtlas preview cartridge
                atlas/modules/202612061920-drone-view-handoff.js writes it; set GRIDATLAS_HANDOFF_JS to that file and
                one test runs the real file as well as the model.
"""
from __future__ import annotations

import json, math, os, re, shutil, subprocess
from pathlib import Path
from urllib.parse import urlsplit, parse_qsl

import pytest

HERE = Path(__file__).resolve().parent
THEME = Path(os.environ.get('PILOT_THEME', HERE))
MODULE = THEME / 'pilot-fuse.js'
PILOT_JS = THEME / 'pilot.js'
NODE = shutil.which('node')
pytestmark = pytest.mark.skipif(not NODE or not MODULE.is_file(), reason='node or pilot-fuse.js unavailable')

# ---------------------------------------------------------------- the independent model
SPHERE_M = 6378137.0                 # Web Mercator's sphere; pilot.js local metres are 111320 per degree on the same one
TILE_PX = 512                        # MapLibre GL JS world width at zoom 0, CSS px
LENS = 0.62                          # pilot.js resize(): Fbase = Math.max(Wd, Ht) * 0.62
STAND_OFF_M, STANDARD_HEIGHT_M = 800.0, 230.0   # pilot.js flyTo(): o.dist == null ? 800, o.alt == null ? 230
LOW_M, CEILING_M = 15.0, 1_000_000.0            # pilot.js flyTo(): clamp(alt, 15, MAXALT)
LOOK = math.atan2(STANDARD_HEIGHT_M, STAND_OFF_M)   # the angle every arrival looks down at
LOOK_HIGH, TILT_FREE_M = 1.25, 60000.0              # pilot.js step(): above 30 km the camera tips down, to 1.25 rad at most
GA_FRAME_PX, GA_ZMIN, GA_ZMAX, GA_DEFAULT_ZOOM = 393, 3, 18, 12   # GridAtlas sld module :6719-6731, :6960
GA_HOME = 'https://gridatlas.globalgrid2050.com/'
DV_HOME = 'https://code.globalgrid2050.com/explore-code/pilot/'
GA_LABEL = 'Place from Drone View'
STANDARD_RANGE_M = math.hypot(STANDARD_HEIGHT_M, STAND_OFF_M)   # 832.4 m: where every ordinary arrival stops

PHONES = [(390, 844), (393, 852), (430, 932), (375, 667), (412, 915), (360, 780)]
LATS = [50.1, 51.5, 53.57554, 55.9, 57.5, 60.2]
THORPE_MARSH = (53.5755438, -1.0894264)   # Thorpe Marsh Substation, OpenStreetMap via GridAtlas atlas-v9 grid_substations.geojson
CLEVE_HILL = (51.338767, 0.913885)        # REPD 6502, Cleve Hill Solar Project: gridatlas data/repd_browser_registry_202611132345.json
# a GridAtlas-form link for REPD 6502, as Pipeline News writes its MAP links, pointed at Drone View
REPD_LINK = DV_HOME + '?repd_ref=6502&latitude=51.338767&longitude=0.913885&zoom=13&technology=solar&project=Cleve%20Hill%20Solar%20Project'


def metres_per_px(zoom, lat):
    return 2 * math.pi * SPHERE_M * math.cos(math.radians(lat)) / (TILE_PX * 2 ** zoom)


def dv_across(range_m, w, h):
    """Drone View: metres of ground across the screen at a point range_m from the camera, at the screen centre."""
    return range_m * w / (LENS * max(w, h))


def ga_receive(url, w):
    """GridAtlas's own reader of a deep link, as written at the lines cited above: where the map ends up."""
    u = urlsplit(url)
    q = dict(parse_qsl(u.query, keep_blank_values=True))
    lat, lon = float(q['latitude']), float(q['longitude'])
    assert abs(lat) <= 90 and abs(lon) <= 180 and not (abs(lat) < 1e-9 and abs(lon) < 1e-9)
    raw = q.get('zoom')
    usable = raw is not None and GA_ZMIN <= float(raw) <= GA_ZMAX
    zoom = min(GA_ZMAX, max(GA_ZMIN, float(raw) + math.log2(max(w, 320) / GA_FRAME_PX))) if usable else GA_DEFAULT_ZOOM
    return {'lat': lat, 'lon': lon, 'zoom': zoom, 'across': w * metres_per_px(zoom, lat), 'label': q.get('project'), 'repd_ref': q.get('repd_ref')}


def js_number(v, places):
    """A number as JavaScript prints Math.round(v * 10^places) / 10^places (the contract's rounding)."""
    r = math.floor(v * 10 ** places + 0.5) / 10 ** places
    return str(int(r)) if r == int(r) else repr(r)


def ga_3d_link(lat, lon, zoom, node=None):
    """GridAtlas's "3D" link: the navigate contract's handoffUrl('pilot', {lat, lon, zoom, node}), byte for byte."""
    q = f'latitude={js_number(lat, 6)}&longitude={js_number(lon, 6)}&zoom={js_number(min(GA_ZMAX, max(GA_ZMIN, zoom)), 2)}'
    return DV_HOME + '?' + q + (f'&node={node.replace(":", "%3A")}' if node else '') + '&source_app=gridatlas'


def dv_land(link, w, h):
    """Drone View's landing by link, modelled: the reader's camera, then the core's own flyTo arithmetic."""
    q = dict(parse_qsl(urlsplit(link).query))
    lat, lon, zoom = float(q['latitude']), float(q['longitude']), float(q['zoom'])
    rng = metres_per_px(zoom, lat) * LENS * max(w, h)
    look = LOOK_HIGH if rng * math.sin(LOOK) > TILT_FREE_M else LOOK
    alt = min(CEILING_M, max(LOW_M, rng * math.sin(look)))
    dist = rng * math.cos(look)
    return {'lat': lat, 'lon': lon, 'alt': alt, 'dist': dist, 'range': math.hypot(alt, dist), 'look': look}


def metres_between(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    s = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * SPHERE_M * math.asin(math.sqrt(s))


# ---------------------------------------------------------------- the shipped module, run in node on a stand-in page
DRIVER = r"""
const fs = require('fs'), vm = require('vm');
const src = fs.readFileSync(process.argv[1], 'utf8'), steps = JSON.parse(fs.readFileSync(0, 'utf8'));
const RAD = Math.PI / 180, bus = {}, out = [];
// a small stand-in DOM: just what the module touches
function El(tag) { this.tag = tag; this.kids = []; this.attrs = {}; this.style = {}; this.listeners = {}; this.parentNode = null; this._text = ''; this.nodeType = 1; }
El.prototype = {
  appendChild(k) { k.parentNode = this; this.kids.push(k); return k; },
  removeChild(k) { this.kids = this.kids.filter(x => x !== k); k.parentNode = null; return k; },
  setAttribute(k, v) { this.attrs[k] = String(v); }, getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; },
  removeAttribute(k) { delete this.attrs[k]; },
  addEventListener(t, f) { (this.listeners[t] = this.listeners[t] || []).push(f); },
  fire(t) { (this.listeners[t] || []).forEach(f => f({ type: t })); },
  get previousSibling() { const p = this.parentNode, i = p ? p.kids.indexOf(this) : -1; return i > 0 ? p.kids[i - 1] : null; },
  get textContent() { return this._text + this.kids.map(k => k.textContent).join(''); },
  set textContent(v) { this._text = String(v); this.kids = []; },
  get href() { return this.attrs.href; }, set href(v) { this.attrs.href = String(v); },
  get title() { return this.attrs.title; }, set title(v) { this.attrs.title = String(v); },
  get className() { return this.attrs.class || ''; }, set className(v) { this.attrs.class = String(v); },
  querySelector(sel) { const m = /^\[([\w-]+)="([^"]*)"\]$/.exec(sel); if (!m) throw new Error('stand-in querySelector: ' + sel);
    const walk = n => { for (const k of n.kids) { if (k.attrs && k.attrs[m[1]] === m[2]) return k; const r = k.kids ? walk(k) : null; if (r) return r; } return null; }; return walk(this); }
};
function Text(v) { this._text = String(v); this.nodeType = 3; this.kids = []; this.parentNode = null; }
Object.defineProperty(Text.prototype, 'textContent', { get() { return this._text; } });
Object.defineProperty(Text.prototype, 'previousSibling', { get() { const p = this.parentNode, i = p ? p.kids.indexOf(this) : -1; return i > 0 ? p.kids[i - 1] : null; } });
const go = new El('section'), card = new El('section'), cll = new El('p'), cname = new El('h1'), cx = new El('div'), pv = new El('canvas');
card.appendChild(cname); card.appendChild(cll); card.appendChild(cx);
let size = { w: 390, h: 844 }, cardMode = 'place', observers = [], hasGo = true, listened = [];
const ids = { card, 'c-ll': cll, 'c-name': cname, 'c-x': cx, pv };
const doc = { getElementById: id => ids[id] || null, createElement: t => new El(t), createTextNode: t => new Text(t),
  querySelector: sel => (sel === 'section[aria-labelledby="p-sheet-h-go"]' && hasGo ? go : null) };
Object.defineProperty(pv, 'clientWidth', { get: () => size.w }); Object.defineProperty(pv, 'clientHeight', { get: () => size.h });
// the core's flat frame (pilot.js toLocal / toLL), its camera, a terrain the steps can set, and its instant flyTo
let lat0 = 0, lon0 = 0, kx = 111320, cam = null, terrain = { base: 0 }, readyFns = [], isReady = false, flights = [];
const setOrigin = (la, lo) => { lat0 = la; lon0 = lo; kx = 111320 * Math.cos(la * RAD); };
const ground = (la, lo) => terrain.base + (terrain.slope || 0) * (la - (terrain.lat || 0)) * 111320;
const emit = (n, d) => (bus[n] || []).slice().forEach(f => f(d));
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const P = { module() {}, on(n, f) { (bus[n] = bus[n] || []).push(f); return () => { bus[n] = (bus[n] || []).filter(x => x !== f); }; },
  ready(f) { if (isReady) f(P); else readyFns.push(f); },
  camLL() { return cam ? Object.assign({}, cam, { agl: cam.alt - ground(cam.lat, cam.lon) }) : { lat: NaN, lon: NaN }; },
  ground, fromLatLon: (la, lo) => [(lo - lon0) * kx, (la - lat0) * 111320], toLatLon: (x, y) => [lat0 + y / 111320, lon0 + x / kx],
  dist(a, b, c, d) { const s1 = Math.sin((c - a) * RAD / 2), s2 = Math.sin((d - b) * RAD / 2), h = s1 * s1 + Math.cos(a * RAD) * Math.cos(c * RAD) * s2 * s2;
    return 6378137 * 2 * Math.atan2(Math.sqrt(h), Math.sqrt(1 - h)); },
  // pilot.js flyTo(), the instant branch: `dist` short of the target along the heading, `alt` above the target's ground, looking at it
  flyTo(lat, lon, o) { o = o || {}; flights.push({ lat, lon, o: Object.assign({}, o) });
    const sd = o.dist == null ? 800 : Math.max(0, +o.dist || 0), agl = clamp(o.alt == null ? 230 : +o.alt || 0, 15, 1000000), hdg = o.hdg != null ? +o.hdg : 0;
    cam = { lat: lat - sd * Math.cos(hdg * RAD) / 111320, lon: lon - sd * Math.sin(hdg * RAD) / (111320 * Math.cos(lat * RAD)),
      alt: ground(lat, lon) + agl, hdg, pitch: clamp(o.pitch != null ? +o.pitch : (sd > 0 ? -Math.atan2(agl, sd) : -1.45), -1.45, 0.3) };
    emit('arrive', { lat, lon, source: o.source ? String(o.source) : '', id: null }); },
  data: { GA: 'https://gridatlas.globalgrid2050.com/' }, cardMode: () => cardMode };
const win = { PILOT: P, document: doc, location: { href: 'http://127.0.0.1/pilot/index.html' }, MutationObserver: function (fn) { observers.push(fn); this.observe = () => {}; },
  addEventListener(t) { listened.push(t); } };
Object.defineProperty(win, 'innerWidth', { get: () => size.w }); Object.defineProperty(win, 'innerHeight', { get: () => size.h });
const dump = el => el ? { tag: el.tag, text: el.textContent, attrs: Object.assign({}, el.attrs), style: Object.assign({}, el.style), kids: el.kids.filter(k => k.nodeType === 1).map(dump) } : null;
for (const s of steps) {
  if (s.load) { if (s.load.noGo) hasGo = false; if (s.load.reader) P.pose = { write() {}, format() {} };
    if (s.load.inspect) P.inspect = { state: () => ({ target: s.load.inspect.target || null }) }; if (s.load.url) P.startURL = s.load.url;
    vm.runInNewContext(src, { window: win, Math, isFinite, encodeURIComponent, decodeURIComponent, Object, String }); continue; }
  if (s.ready) { isReady = true; readyFns.splice(0).forEach(f => f(P)); continue; }
  if (s.size) { size = s.size; continue; }
  if (s.origin) { setOrigin(s.origin[0], s.origin[1]); continue; }
  if (s.terrain) { terrain = s.terrain; continue; }
  if (s.cam) { cam = s.cam; continue; }
  if (s.arrive) { emit('arrive', s.arrive); continue; }
  if (s.panel) { emit('panel', s.panel); continue; }
  if (s.frames) { for (let i = 0; i < s.frames; i++) emit('frame', { dt: 1 / 60, now: i }); continue; }
  if (s.land) {   // what pilot.js begin() does for a hand-off start (B04): ask the module for the camera, then fly there
    P.startURL = s.land; const L = P.handoff.link(); setOrigin(L.lat, L.lon);
    const o = P.handoff.flyOpts({ alt: undefined, source: 'url', _swoop: true }); P.flyTo(L.lat, L.lon, o); out.push({ opts: o, cam: P.camLL() }); continue; }
  if (s.card) {   // what pilot.js showCard() writes, then the observer runs as the browser would run it
    cardMode = s.card.mode; cname.textContent = s.card.title || ''; cll.textContent = s.card.ll || ''; cx.kids = [];
    if (s.card.fly) { const b = new El('button'); b.textContent = 'Fly here'; cx.appendChild(b); }
    observers.forEach(f => f([])); continue; }
  if (s.fire) { const el = s.fire.on === 'row' ? go.kids[0] : cx.querySelector('[data-p-fuse="card"]'); if (el) el.fire(s.fire.type); continue; }
  if (s.call) { const f = P.handoff[s.call]; out.push(f.apply(null, s.args || [])); continue; }
  if (s.get === 'api') { out.push({ keys: Object.keys(P.handoff).sort(), text: P.handoff.TEXT, numbers: P.handoff.NUMBERS, label: P.handoff.GA_LABEL, home: P.handoff.GA_HOME,
    fuse: P.fuse ? Object.keys(P.fuse).sort() : null, fuseURL: P.fuse && P.fuse.gridatlasURL ? P.fuse.gridatlasURL(s.st || {}) : null, sameFlyOpts: !!P.fuse && P.fuse.flyOpts === P.handoff.flyOpts, listened }); continue; }
  if (s.get === 'row') { out.push(dump(go.kids[0] || null)); continue; }
  if (s.get === 'rows') { out.push(go.kids.length); continue; }
  if (s.get === 'card') { out.push(dump(cx)); continue; }
  if (s.get === 'cam') { out.push(P.camLL()); continue; }
  if (s.get === 'flights') { out.push(flights.map(f => f)); continue; }
  if (s.get === 'frameListeners') { out.push((bus.frame || []).length); continue; }
}
process.stdout.write(JSON.stringify(out, (k, v) => (typeof v === 'number' && !isFinite(v) ? null : v)));
"""


def run(steps):
    r = subprocess.run([NODE, '-e', DRIVER, str(MODULE)], input=json.dumps(steps), capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout)


def url_for(lat, lon, range_m, w, h):
    return run([{'load': {}}, {'call': 'gridatlasURL', 'args': [{'lat': lat, 'lon': lon, 'rangeM': range_m, 'w': w, 'h': h}]}])[0]


def looking_at(target, height, heading=0.0, stand_off=STAND_OFF_M):
    """The pose Drone View stops in after a flight to a target: stand_off short of it, looking straight at it."""
    lat = target[0] - stand_off * math.cos(math.radians(heading)) / 111320
    lon = target[1] - stand_off * math.sin(math.radians(heading)) / (111320 * math.cos(math.radians(target[0])))
    return {'lat': lat, 'lon': lon, 'alt': height, 'hdg': heading, 'pitch': -math.atan2(height, stand_off)}


# ================================================================ OUT: the address into GridAtlas
def test_address_is_gridatlas_own_form_and_carries_nothing_else():
    url = url_for(*THORPE_MARSH, STANDARD_RANGE_M, 390, 844)
    u = urlsplit(url)
    assert f'{u.scheme}://{u.netloc}{u.path}' == GA_HOME and u.fragment == ''
    q = parse_qsl(u.query)
    assert [k for k, _ in q] == ['latitude', 'longitude', 'zoom', 'project', 'source_app']
    d = dict(q)
    assert d['latitude'] == '53.57554' and d['longitude'] == '-1.08943'          # 5 decimals, about 1 m
    assert re.fullmatch(r'\d{1,2}(\.\d{1,2})?', d['zoom']) and GA_ZMIN <= float(d['zoom']) <= GA_ZMAX
    assert d['project'] == GA_LABEL                                              # one fixed label, never anything typed
    assert d['source_app'] == 'pilot' and url.endswith('&source_app=pilot')      # the contract's hand-off mark, last (NAVIGATE-CONTRACT.md section 4)
    got = ga_receive(url, 390)
    assert metres_between((got['lat'], got['lon']), THORPE_MARSH) < 1.0 and got['label'] == GA_LABEL and got['repd_ref'] is None


def test_unknown_is_left_out_never_written_as_zero():
    place = {'lat': 51.5, 'lon': -0.12}
    got = run([{'load': {}},
               {'call': 'gridatlasURL', 'args': [dict(place, w=390, h=844)]},                    # range unknown
               {'call': 'gridatlasURL', 'args': [dict(place, rangeM=None, w=390, h=844)]},
               {'call': 'gridatlasURL', 'args': [dict(place, rangeM=0, w=390, h=844)]},          # a zero range is not a range
               {'call': 'gridatlasURL', 'args': [{'lat': None, 'lon': -0.12, 'rangeM': 500, 'w': 390, 'h': 844}]},
               {'call': 'gridatlasURL', 'args': [{'lat': 0, 'lon': 0, 'rangeM': 500, 'w': 390, 'h': 844}]},     # before the first flight
               {'call': 'gridatlasURL', 'args': [{'lat': 86, 'lon': 1, 'rangeM': 500, 'w': 390, 'h': 844}]},
               {'call': 'gridatlasURL', 'args': []},                                             # no camera at all
               {'call': 'zoomFor', 'args': [None, 51.5, 390, 844]},
               {'call': 'zoomFor', 'args': [500, 51.5, 0, 0]},
               {'call': 'gridatlasURL', 'args': [{'lat': 51.5, 'lon': -0.000001, 'rangeM': 900, 'w': 390, 'h': 844}]},
               {'call': 'rangeForZoom', 'args': [None, 51.5, 390, 844]}, {'call': 'lookFrom', 'args': [None]}, {'call': 'lookFrom', 'args': [0]}])
    for url in got[:3]:
        assert url == GA_HOME + '?latitude=51.50000&longitude=-0.12000&project=Place%20from%20Drone%20View&source_app=pilot', url   # no zoom: unknown
        assert ga_receive(url, 390)['zoom'] == GA_DEFAULT_ZOOM       # GridAtlas then uses its own default
    assert got[3:7] == ['', '', '', '']                              # no place, no address
    assert got[7] == {'zoom': None, 'limit': None} and got[8] == {'zoom': None, 'limit': None}
    assert 'longitude=0.00000' in got[9] and '-0.00000' not in got[9]   # no "minus zero"
    assert got[10:13] == [None, None, None]
    assert all('=0&' not in u and not u.endswith('=0') and 'NaN' not in u and 'null' not in u and 'undefined' not in u for u in got if isinstance(u, str))


def test_no_personal_data_can_reach_the_address():
    # the visitor's own words (a search text, a postcode) sit in the card title; only the card's coordinates are read
    private = '12 Example Road, SW1A 1AA (my house)'
    steps = [{'load': {}}, {'origin': [51.5, -0.12]}, {'cam': {'lat': 51.4928, 'lon': -0.12, 'alt': 230, 'hdg': 0, 'pitch': -0.28}}, {'ready': 1},
             {'card': {'mode': 'ext', 'title': private, 'll': '51.50000, -0.12000', 'fly': True}}, {'fire': {'on': 'card', 'type': 'pointerdown'}}, {'get': 'card'}]
    link = [k for k in run(steps)[0]['kids'] if k['tag'] == 'a'][0]
    href = link['attrs']['href']
    assert 'latitude=51.50000&longitude=-0.12000' in href
    for word in ('Example', 'SW1A', 'house', 'Road'):
        assert word not in href
    assert sorted(dict(parse_qsl(urlsplit(href).query))) == ['latitude', 'longitude', 'project', 'source_app', 'zoom']
    # a name that came in on a link is not echoed either: only the public register reference is
    land = [{'load': {'reader': True}}, {'land': REPD_LINK.replace('Cleve%20Hill%20Solar%20Project', 'Someone%27s%20private%20note')}, {'call': 'gridatlasURL'}]
    out = run(land)[1]
    assert 'private' not in out and 'Someone' not in out and 'technology' not in out
    # and the source reads nothing that could identify the visitor or the device
    src = re.sub(r'/\*.*?\*/', '', MODULE.read_text(), flags=re.S)
    for banned in ('c-name', 'localStorage', 'sessionStorage', 'geolocation', 'navigator', 'cookie', 'referrer', 'userAgent', 'fetch(', 'XMLHttpRequest', 'sendBeacon'):
        assert banned not in src, banned


@pytest.mark.parametrize('w,h', PHONES, ids=lambda v: str(v))
def test_map_shows_the_ground_the_screen_shows(w, h):
    worst, n = 0.0, 0
    ranges = [100, 127, 318, 643, STANDARD_RANGE_M, 1094, 3470, 12000, 41000, 90000, 495000]
    cases = [(lat, r) for lat in LATS for r in ranges]
    urls = run([{'load': {}}] + [{'call': 'gridatlasURL', 'args': [{'lat': lat, 'lon': -1.5, 'rangeM': r, 'w': w, 'h': h}]} for lat, r in cases])
    for (lat, r), url in zip(cases, urls):
        want = dv_across(r, w, h)
        raw = float(dict(parse_qsl(urlsplit(url).query))['zoom'])
        m = ga_receive(url, w)
        closest = raw >= GA_ZMAX or m['zoom'] >= GA_ZMAX      # the link's limit, or this screen's after framing
        widest = raw <= GA_ZMIN or m['zoom'] <= GA_ZMIN
        if not closest and not widest:              # inside GridAtlas's range: the same ground
            worst = max(worst, abs(m['across'] / want - 1))
            assert abs(m['across'] / want - 1) < 0.004, (lat, r, m['across'], want)   # the rounding of the zoom, nothing else
            n += 1
        elif closest:                               # at the map's closest it shows more ground than the screen did, never less
            assert m['across'] >= want * 0.996, (lat, r, m, want)
        else:
            assert m['across'] <= want * 1.004, (lat, r, m, want)
    assert n >= len(cases) - 2 * len(LATS) and worst > 0     # the comparison ran for all but the two shortest ranges


def test_limits_are_the_stated_ones():
    got = run([{'load': {}},
               {'call': 'zoomFor', 'args': [40, 51.5, 390, 844]},        # the lowest hover, nose well down
               {'call': 'zoomFor', 'args': [5_000_000, 51.5, 390, 844]},
               {'call': 'acrossM', 'args': [STANDARD_RANGE_M, 390, 844]},
               {'call': 'zoomFor', 'args': [STANDARD_RANGE_M, 51.5, 390, 844]}])
    assert got[0] == {'zoom': 18, 'limit': 'closest'} and got[1] == {'zoom': 3, 'limit': 'widest'}
    assert abs(got[2] - 620.4) < 0.1                                    # an ordinary arrival shows 620 m across a 390 x 844 phone
    assert got[3]['limit'] is None and 14.8 < got[3]['zoom'] < 15.0
    closest = GA_FRAME_PX * metres_per_px(GA_ZMAX, 51.5)
    assert 72 < closest < 74                                            # "closer than about 73 m across the map opens at 18"


# ================================================================ the place at the centre of the screen
def test_crosshair_place_on_flat_ground_and_under_the_aircraft_when_the_nose_is_up():
    tm = THORPE_MARSH
    pose = looking_at(tm, 230.0)
    east = looking_at(tm, 1250.0, heading=90.0)
    got = run([{'load': {}}, {'origin': [53.57, -1.09]},
               {'cam': pose}, {'call': 'aim'},
               {'cam': east}, {'call': 'aim'},
               {'cam': dict(pose, pitch=-0.32, alt=300)}, {'call': 'aim'},      # a free hover: 300 m up, nose 18 degrees down
               {'cam': dict(pose, pitch=-0.03)}, {'call': 'aim'},               # nose on the horizon
               {'cam': dict(pose, pitch=0.2)}, {'call': 'aim'}])                # nose on the sky
    a, b, c, d, e = got
    assert a['by'] == 'crosshair' and metres_between((a['lat'], a['lon']), tm) < 0.05 and abs(a['rangeM'] - STANDARD_RANGE_M) < 0.05
    assert b['by'] == 'crosshair' and metres_between((b['lat'], b['lon']), tm) < 1.5 and abs(b['rangeM'] - math.hypot(1250, 800)) < 0.5
    ahead = 300 / math.tan(0.32)
    assert c['by'] == 'crosshair' and abs(metres_between((c['lat'], c['lon']), (pose['lat'], pose['lon'])) - ahead) < 1.0
    assert abs(c['rangeM'] - 300 / math.sin(0.32)) < 0.5
    for under in (d, e):
        assert under['by'] == 'under' and under['lat'] == pose['lat'] and under['lon'] == pose['lon'] and under['rangeM'] == 230


def test_crosshair_place_over_sloping_ground_and_the_last_flight_target():
    # ground rising 1 in 20 northwards: the camera stands 800 m short of the target, 230 m above the target's ground
    tm = THORPE_MARSH
    terrain = {'base': 40.0, 'slope': 0.05, 'lat': tm[0] - 800 / 111320}
    pose = looking_at(tm, 230.0)
    pose['alt'] = 40.0 + 0.05 * 800 + 230.0          # the target's ground (80 m) plus 230 m
    base = [{'load': {}}, {'origin': [53.57, -1.09]}, {'terrain': terrain}, {'cam': pose}]
    free, snapped, moved = run(base + [{'call': 'aim'}, {'arrive': {'lat': tm[0], 'lon': tm[1], 'source': 'url'}}, {'call': 'aim'},
                                       {'cam': dict(pose, hdg=40.0)}, {'call': 'aim'}])
    assert free['by'] == 'crosshair' and metres_between((free['lat'], free['lon']), tm) < 2.0      # four steps against the terrain
    assert snapped['by'] == 'target' and snapped['lat'] == tm[0] and snapped['lon'] == tm[1]         # exactly the flight's own target
    assert abs(snapped['rangeM'] - STANDARD_RANGE_M) < 0.5
    assert moved['by'] == 'crosshair' and metres_between((moved['lat'], moved['lon']), tm) > 400     # looked away: no longer that target


# ================================================================ IN: land by link
def test_link_reads_gridatlas_own_fields_and_leaves_out_what_it_cannot_use():
    cases = [REPD_LINK,
             ga_3d_link(*CLEVE_HILL, 13.37, node='repd:6502'),
             DV_HOME + '?latitude=51.338767&longitude=0.913885&zoom=19',                 # GridAtlas refuses 19: no zoom
             DV_HOME + '?latitude=51.338767&longitude=0.913885&zoom=&alt=-5&repd_ref=65%2002',
             DV_HOME + '?latitude=51.338767&longitude=0.913885&alt=1500&zoom=11.5&node=sub%3Airon-acton-400',
             DV_HOME + '?latitude=&longitude=0.913885&zoom=12', DV_HOME + '?longitude=0.913885&zoom=12', DV_HOME + '?latitude=91&longitude=0.9&zoom=12',
             DV_HOME + '#at=51.3,0.9,230', DV_HOME + '?latitude=0&longitude=0&zoom=12',
             DV_HOME + '?latitude=51.338767&longitude=0.913885&zoom=13&latitude=10&repd_ref=6502#zoom=5',
             # the page's own address after a jump away from a linked project: pilot-hyperjump.js writeUrl replaces the place and the node, and keeps the rest
             DV_HOME + '?repd_ref=6502&technology=solar&project=Cleve%20Hill%20Solar%20Project&latitude=53.575544&longitude=-1.089426&zoom=14.2&alt=640&node=sub%3Athorpe-marsh-400',
             DV_HOME + '?repd_ref=6502&latitude=51.4&longitude=0.9&zoom=14.2&alt=640&node=pt%3A51.40000%2C0.90000',
             DV_HOME + '?repd_ref=7856&latitude=51.338767&longitude=0.913885&zoom=13&node=repd%3A6502',
             DV_HOME + '?repd_ref=6502&latitude=51.338767&longitude=0.913885&zoom=13&node=']
    got = run([{'load': {}}] + [{'call': 'link', 'args': [c]} for c in cases])
    assert got[0] == {'lat': 51.338767, 'lon': 0.913885, 'zoom': 13, 'alt': None, 'repd': '6502', 'label': 'Cleve Hill Solar Project (REPD 6502)', 'node': None, 'kv': None}
    assert got[1] == {'lat': 51.338767, 'lon': 0.913885, 'zoom': 13.37, 'alt': None, 'repd': '6502', 'label': 'REPD 6502 (from the link)', 'node': None, 'kv': None}
    assert got[2] == {'lat': 51.338767, 'lon': 0.913885, 'zoom': None, 'alt': None, 'repd': None, 'label': '', 'node': None, 'kv': None}
    assert got[3] == {'lat': 51.338767, 'lon': 0.913885, 'zoom': None, 'alt': None, 'repd': None, 'label': '', 'node': None, 'kv': None}     # an empty zoom is not zoom 0
    # another kind of node: no reference claimed; a substation node names itself and its voltage (for N3's framing)
    assert got[4] == {'lat': 51.338767, 'lon': 0.913885, 'zoom': 11.5, 'alt': 1500, 'repd': None, 'label': 'Iron Acton 400 kV', 'node': 'sub:iron-acton-400', 'kv': 400}
    assert got[5:10] == [None, None, None, None, None]                                                             # no usable place: no hand-off
    assert got[10]['lat'] == 51.338767 and got[10]['zoom'] == 13 and got[10]['repd'] == '6502'                    # the first value wins; the fragment is not read
    # a reference (and a project name) left beside another node is not claimed there: the node names itself
    assert got[11] == {'lat': 53.575544, 'lon': -1.089426, 'zoom': 14.2, 'alt': 640, 'repd': None, 'label': 'Thorpe Marsh 400 kV', 'node': 'sub:thorpe-marsh-400', 'kv': 400}
    assert got[12]['repd'] is None and got[12]['label'] == '' and got[12]['kv'] is None                            # nor beside a bare point
    assert got[13]['repd'] == '6502'                                                                               # the node is the contract's field: it wins
    assert got[14]['repd'] == '6502'                                                                               # an empty node names nothing


@pytest.mark.parametrize('w,h', PHONES, ids=lambda v: str(v))
def test_landing_looks_straight_at_the_place_from_where_the_map_ground_fills_the_screen(w, h):
    zooms = [18, 17, 16.25, 15, 14, 13, 12, 10.4, 9, 8, 7, 6, 5]
    steps = [{'load': {'reader': True}}, {'size': {'w': w, 'h': h}}]
    for z in zooms:
        steps.append({'land': ga_3d_link(*CLEVE_HILL, z)})
    for z, got in zip(zooms, run(steps)):
        o, cam, model = got['opts'], got['cam'], dv_land(ga_3d_link(*CLEVE_HILL, z), w, h)
        assert o['instant'] is True and o['source'] == 'handoff' and o['hdg'] == 0 and '_swoop' not in o and 'pitch' not in o
        assert abs(o['alt'] / model['alt'] - 1) < 1e-9 and abs(o['dist'] / model['dist'] - 1) < 1e-9, (z, o, model)
        # the camera the core then makes: due south of the place, looking north, straight at it
        assert abs(cam['lon'] - CLEVE_HILL[1]) < 1e-9 and cam['lat'] < CLEVE_HILL[0] and cam['hdg'] == 0
        assert abs(metres_between((cam['lat'], cam['lon']), CLEVE_HILL) / o['dist'] - 1) < 0.002
        assert abs(-cam['pitch'] - math.atan2(cam['agl'], o['dist'])) < 1e-9          # the place is on the crosshair
        assert abs(-cam['pitch'] - model['look']) < 1e-6
        rng = math.hypot(cam['agl'], o['dist'])
        assert abs(dv_across(rng, w, h) / (w * metres_per_px(z, CLEVE_HILL[0])) - 1) < 1e-6, z   # the map's ground across the screen
        # and the core leaves that look alone: its own tip-down limit at this height is not above it (pilot.js step())
        if cam['agl'] > 30000:
            assert cam['pitch'] <= 0.3 - 1.55 * min(1.0, math.log10(cam['agl'] / 30000)) + 1e-9, (z, cam)


def test_landing_by_a_height_drone_view_wrote_itself_and_by_nothing_at_all():
    got = run([{'load': {'reader': True}},
               {'land': DV_HOME + '?latitude=51.338767&longitude=0.913885&zoom=15.1&alt=1500&node=sub%3Ax&source_app=pilot'},
               {'land': DV_HOME + '?latitude=51.338767&longitude=0.913885&node=sub%3Ax'}])
    by_alt, bare = got
    assert by_alt['opts']['alt'] == 1500 and 'dist' not in by_alt['opts'] and by_alt['opts']['instant'] is True      # the height wins over the zoom
    assert abs(by_alt['cam']['agl'] - 1500) < 1e-6 and abs(metres_between((by_alt['cam']['lat'], by_alt['cam']['lon']), CLEVE_HILL) - 800) < 2
    assert bare['opts'].get('alt') is None and 'dist' not in bare['opts']                                             # nothing given: the ordinary arrival
    assert abs(bare['cam']['agl'] - 230) < 1e-6


def test_landing_stands_on_the_terrain_when_it_arrives_unless_the_visitor_has_moved():
    link = ga_3d_link(*CLEVE_HILL, 14.0)
    base = [{'load': {'reader': True}}, {'land': link}, {'frames': 30}, {'get': 'flights'}]
    arrives = [{'terrain': {'base': 180.0}}, {'frames': 5}, {'get': 'flights'}, {'get': 'cam'}, {'frames': 2000}, {'get': 'frameListeners'}]
    _, f1, f2, cam, listeners = run(base + arrives)
    assert len(f1) == 1 and len(f2) == 2 and f2[1]['o'] == f2[0]['o'] and (f2[1]['lat'], f2[1]['lon']) == CLEVE_HILL
    model = dv_land(link, 390, 844)
    assert abs(cam['alt'] - (180.0 + model['alt'])) < 1e-6 and abs(cam['agl'] - model['alt']) < 1e-6     # on the ground that arrived
    assert listeners == 0                                                                                   # and it stops watching
    # the visitor turned the view before the terrain arrived: the camera is theirs, nothing lands again
    moved = base + [{'cam': dict(looking_at(CLEVE_HILL, 300.0), hdg=25.0)}, {'frames': 1}, {'terrain': {'base': 180.0}}, {'frames': 5}, {'get': 'flights'}, {'get': 'frameListeners'}]
    _, _, f3, l3 = run(moved)
    assert len(f3) == 1 and l3 == 0
    # no terrain ever arrives: it gives up after 20 seconds of frames
    _, _, f4, l4 = run(base + [{'frames': 1300}, {'get': 'flights'}, {'get': 'frameListeners'}])
    assert len(f4) == 1 and l4 == 0


def test_repd_reference_goes_back_out_only_while_looking_at_the_linked_place():
    steps = [{'load': {'reader': True}}, {'land': REPD_LINK}, {'call': 'gridatlasURL'}, {'call': 'landed'},
             {'cam': looking_at((51.36, 0.95), 300.0)}, {'arrive': {'lat': 51.36, 'lon': 0.95, 'source': 'card'}}, {'call': 'gridatlasURL'},
             {'call': 'gridatlasURL', 'args': [{'lat': 51.33877, 'lon': 0.91388, 'rangeM': 900, 'w': 390, 'h': 844}]}]   # as a card prints that place
    _, still, landed, away, card = run(steps)
    q = parse_qsl(urlsplit(still).query)
    assert [k for k, _ in q] == ['latitude', 'longitude', 'zoom', 'repd_ref', 'source_app'] and dict(q)['repd_ref'] == '6502' and dict(q)['source_app'] == 'pilot'
    assert re.fullmatch(r'51\.3387[67]', dict(q)['latitude']) and re.fullmatch(r'0\.9138[89]', dict(q)['longitude']) and 'project' not in dict(q)
    assert landed == {'lat': 51.338767, 'lon': 0.913885, 'repd': '6502'}
    assert 'repd_ref' not in away and 'project=' in away                     # flown somewhere else: the reference is not claimed there
    assert 'repd_ref=6502' in card                                           # a card at the linked place: the same reference
    m = ga_receive(still, 390)
    assert metres_between((m['lat'], m['lon']), CLEVE_HILL) < 1.0 and m['repd_ref'] == '6502'
    # with no reference on the link there is none to send
    _, plain = run([{'load': {'reader': True}}, {'land': ga_3d_link(*CLEVE_HILL, 13.0)}, {'call': 'gridatlasURL'}])
    assert 'repd_ref' not in plain and 'project=' in plain


# ================================================================ the round trip, by arithmetic
@pytest.mark.parametrize('w,h', PHONES, ids=lambda v: str(v))
def test_round_trip_from_gridatlas_returns_the_place_and_the_zoom(w, h):
    zooms = [18.0, 17.3, 16.0, 15.0, 14.0, 13.37, 12.0, 10.0, 8.0, 6.5, 5.0]
    steps = [{'load': {'reader': True}}, {'size': {'w': w, 'h': h}}]
    for z in zooms:
        steps += [{'land': ga_3d_link(*CLEVE_HILL, z, node='repd:6502')}, {'call': 'gridatlasURL'}]
        steps += [{'land': ga_3d_link(*CLEVE_HILL, z)}, {'call': 'gridatlasURL'}]
    got = run(steps)
    exact = 0
    for i, z in enumerate(zooms):
        url, bare = got[4 * i + 1], got[4 * i + 3]
        m = ga_receive(url, w)                                   # GridAtlas opens here on the way back
        assert metres_between((m['lat'], m['lon']), CLEVE_HILL) < 1.0, (z, url)       # S1: a round trip within 1 m
        assert m['repd_ref'] == '6502'
        # a link that names an asset lands no farther off than 8 km by its zoom (N3, TO-A5.md 2.4): from a map zoomed out
        # further the visitor arrives in the ordinary hover beside the site, and the map comes back at that hover's ground
        if metres_per_px(z, CLEVE_HILL[0]) * LENS * max(w, h) > 8000:
            assert abs(m['across'] / dv_across(STANDARD_RANGE_M, w, h) - 1) < 0.02, (z, url)
            m = ga_receive(bare, w)                              # a bare place keeps the map's zoom at every zoom
            assert metres_between((m['lat'], m['lon']), CLEVE_HILL) < 1.0 and m['repd_ref'] is None
        if z + math.log2(GA_FRAME_PX / w) <= GA_ZMAX:
            assert abs(m['zoom'] - z) < 0.02, (z, m['zoom'], url)    # 0.02 of a zoom level is 1.4 percent of scale
            exact += 1
        else:
            # stated, not hidden: GridAtlas takes 18 at most on a link and then frames it for the screen, so on a phone
            # narrower than 393 px a map at its very closest comes back up to log2(393 / width) of a level wider
            assert 0 <= z - m['zoom'] <= math.log2(GA_FRAME_PX / w) + 0.011, (z, m['zoom'], w)
    assert exact >= len(zooms) - 1


@pytest.mark.parametrize('w,h', PHONES, ids=lambda v: str(v))
def test_round_trip_from_drone_view_returns_the_place_and_the_ground(w, h):
    tm = THORPE_MARSH
    poses = [(40, 150), (60, 300), (120, 500), (230, 800), (230, 600), (520, 800), (1250, 800), (2860, 800), (5880, 800), (23700, 800), (95000, 800)]   # height, metres short
    steps = [{'load': {'reader': True}}, {'size': {'w': w, 'h': h}}, {'origin': [53.57, -1.09]}]
    for H, back in poses:
        steps += [{'cam': looking_at(tm, float(H), stand_off=float(back))}, {'arrive': {'lat': tm[0], 'lon': tm[1], 'source': 'card'}}, {'call': 'gridatlasURL'}]
    outs = run(steps)
    steps = [{'load': {'reader': True}}, {'size': {'w': w, 'h': h}}]
    for url in outs:
        m = ga_receive(url, w)                                   # GridAtlas opens here
        steps.append({'land': ga_3d_link(m['lat'], m['lon'], m['zoom'])})   # and its 3D link comes back
    exact = 0
    for (H, back), url, got in zip(poses, outs, run(steps)):
        cam, r0 = got['cam'], math.hypot(H, back)
        m = ga_receive(url, w)
        target = (cam['lat'] + got['opts']['dist'] / 111320, cam['lon'])
        assert metres_between(target, tm) < 1.0, (H, back, target)          # the place, always
        if GA_ZMIN < m['zoom'] < GA_ZMAX and float(dict(parse_qsl(urlsplit(url).query))['zoom']) < GA_ZMAX:   # inside the map's range: the same ground
            assert abs(math.hypot(cam['agl'], got['opts']['dist']) / r0 - 1) < 0.01, (H, back, cam, r0)
            exact += 1
    assert exact >= len(poses) - 1


# ================================================================ where it lives: a row in GO and a link on the card
def test_row_in_the_go_sheet_and_link_on_the_place_card_only():
    tm = THORPE_MARSH
    steps = [{'load': {}}, {'get': 'api'}, {'origin': [53.57, -1.09]}, {'cam': looking_at(tm, 230.0)}, {'ready': 1}, {'ready': 1},
             {'panel': {'name': 'menu', 'open': True}}, {'get': 'rows'}, {'get': 'row'},
             {'arrive': {'lat': tm[0], 'lon': tm[1], 'source': 'card'}}, {'get': 'row'},
             {'cam': looking_at((51.3382, 0.94049), 2860.0)}, {'fire': {'on': 'row', 'type': 'pointerdown'}}, {'get': 'row'},
             {'card': {'mode': 'ext', 'title': 'Tapped point', 'll': '51.33820, 0.94049', 'fly': True}}, {'get': 'card'},
             {'card': {'mode': 'ext', 'title': 'Tapped point', 'll': '51.33820, 0.94049', 'fly': True}}, {'get': 'card'},
             {'card': {'mode': 'ext', 'title': 'GB system sell price', 'll': '', 'fly': False}}, {'get': 'card'},
             {'card': {'mode': 'place', 'title': 'London', 'll': '51.50000, -0.12000 · place 1 of 12', 'fly': False}}, {'get': 'card'}]
    api, rows, row0, row1, row2, card1, card2, card3, card4 = run(steps)
    assert api['text'] == {'row': 'Open this place in GridAtlas (2D map)', 'sub': 'The 2D map of the place at your crosshair', 'card': 'Open in GridAtlas (2D map)'}
    assert {k: api['numbers'][k] for k in ('lens', 'tilePx', 'frameWidthPx', 'zoomMin', 'zoomMax', 'sphereM', 'noseDownDeg', 'lookHighRad', 'tiltFreeM')} == \
        {'lens': LENS, 'tilePx': TILE_PX, 'frameWidthPx': GA_FRAME_PX, 'zoomMin': GA_ZMIN, 'zoomMax': GA_ZMAX, 'sphereM': SPHERE_M, 'noseDownDeg': 3, 'lookHighRad': LOOK_HIGH, 'tiltFreeM': TILT_FREE_M}
    assert abs(api['numbers']['lookRad'] - LOOK) < 1e-12
    assert rows == 1                                             # mounted once, however often the page says ready or opens the sheet
    assert row0['tag'] == 'a' and row0['attrs']['class'] == 'p-sheet-row' and row0['attrs']['data-p-fuse'] == 'go'
    assert row0['text'].startswith(api['text']['row']) and api['text']['sub'] in row0['text'] and 'target' not in row0['attrs']
    assert abs(float(dict(parse_qsl(urlsplit(row0['attrs']['href']).query))['latitude']) - tm[0]) < 1e-5
    assert 'latitude=53.57554&longitude=-1.08943' in row1['attrs']['href']        # after the arrival: the flight's own target
    assert 'latitude=51.33820&longitude=0.94049' in row2['attrs']['href']         # worked out again when it is about to be used
    link = [k for k in card1['kids'] if k['tag'] == 'a']
    assert len(link) == 1 and link[0]['text'] == api['text']['card'] and link[0]['attrs']['class'] == 'pbtn'
    assert 'latitude=51.33820&longitude=0.94049' in link[0]['attrs']['href'] and 'target' not in link[0]['attrs']
    assert [k['tag'] for k in card1['kids']] == ['button', 'a']                   # beside Fly here, after it
    assert len([k for k in card2['kids'] if k['tag'] == 'a']) == 1                # the same card again: still one link
    assert not [k for k in card3['kids'] if k['tag'] == 'a']                      # a card with no coordinates: no link
    assert not [k for k in card4['kids'] if k['tag'] == 'a']                      # the place tour's own card: left alone


def test_no_go_section_means_no_row_and_no_error():
    rows, url = run([{'load': {'noGo': True}}, {'ready': 1}, {'panel': {'name': 'menu', 'open': True}}, {'get': 'rows'},
                     {'call': 'gridatlasURL', 'args': [{'lat': 51.5, 'lon': -0.12, 'rangeM': 900, 'w': 390, 'h': 844}]}])
    assert rows == 0 and url.startswith(GA_HOME)


def test_pilot_fuse_exists_only_where_the_core_reads_the_address_and_back_is_left_alone():
    without, with_reader = run([{'load': {}}, {'get': 'api'}])[0], run([{'load': {'reader': True}}, {'get': 'api'}])[0]
    assert without['fuse'] is None                               # no reader in the core: the hyperjump writer stays off
    assert with_reader['fuse'] == ['flyOpts', 'gridatlasURL', 'link', 'version'] and with_reader['sameFlyOpts'] is True
    assert without['listened'] == [] and with_reader['listened'] == []     # no window listener at all: nothing can hold the page on Back
    src = re.sub(r'/\*.*?\*/', '', MODULE.read_text(), flags=re.S)
    for banned in ('unload', 'pushState', 'replaceState', 'history.', 'location.assign', 'location.replace', 'window.open', 'target='):
        assert banned not in src, banned


def test_a_substation_link_lands_again_through_pilot_flyto_so_the_arrival_frames_it():
    """N3 (TO-A5.md): a link that names an asset lands through PILOT.flyTo, source handoff, with its name, id and voltage
    and no heading or pitch (either makes the arrival leave the pose alone). A REPD or bare link is not flown twice."""
    sub = DV_HOME + '?latitude=53.575544&longitude=-1.089426&zoom=9&node=sub%3Athorpe-marsh-400&source_app=gridatlas'
    got = run([{'load': {'reader': True, 'inspect': {}}}, {'land': sub}, {'get': 'flights'}, {'ready': True}, {'get': 'flights'}])
    first, before, after = got
    assert len(before) == 1 and len(after) == 2
    o = after[1]['o']
    assert (after[1]['lat'], after[1]['lon']) == (53.575544, -1.089426)
    assert o == {'instant': True, 'source': 'handoff', 'label': 'Thorpe Marsh 400 kV', 'id': 'sub:thorpe-marsh-400', 'kv': 400}
    # the first landing names the asset too, and a map left at zoom 9 does not put it 100 km off: 2 km back, so the core,
    # which stands off at most half the way, keeps N3's framing pose exactly (or the ordinary arrival, without N3)
    assert first['opts']['id'] == 'sub:thorpe-marsh-400' and abs(first['opts']['dist'] - 2000) < 1e-6
    alone = run([{'load': {'reader': True}}, {'land': sub}])[0]['opts']
    assert 'alt' not in alone and 'dist' not in alone
    # no arrival module in the page, a REPD link, a bare place: one landing only
    for steps in ([{'load': {'reader': True}}, {'land': sub}], [{'load': {'reader': True, 'inspect': {}}}, {'land': REPD_LINK}],
                  [{'load': {'reader': True, 'inspect': {}}}, {'land': ga_3d_link(*THORPE_MARSH, 15)}]):
        assert len(run(steps + [{'ready': True}, {'get': 'flights'}])[-1]) == 1, steps[1]
    # a REPD link names its reference for the arrival, and keeps the map's zoom (the site's extent is not known here)
    r = run([{'load': {'reader': True}}, {'land': REPD_LINK}])[0]['opts']
    assert r['id'] == '6502' and r['label'] == 'Cleve Hill Solar Project (REPD 6502)' and r['alt'] > 0 and r['dist'] > 0


def test_n3_map_link_is_this_module_address_with_the_node_and_a_substation_name():
    tm = {'lat': THORPE_MARSH[0], 'lon': THORPE_MARSH[1], 'alt': 600.0, 'node': 'sub:thorpe-marsh-400'}
    target = {'kind': 'substation', 'label': 'Thorpe Marsh Substation', 'lat': THORPE_MARSH[0], 'lon': THORPE_MARSH[1]}
    named = run([{'load': {'reader': True, 'inspect': {'target': target}}}, {'get': 'api', 'st': tm}])[0]['fuseURL']
    q = parse_qsl(urlsplit(named).query)
    assert [k for k, _ in q] == ['latitude', 'longitude', 'zoom', 'alt', 'node', 'project', 'source_app'], q
    d = dict(q)
    assert d['alt'] == '600' and d['node'] == 'sub:thorpe-marsh-400' and d['project'] == 'Thorpe Marsh Substation' and d['source_app'] == 'pilot'
    m = ga_receive(named, 390)
    assert metres_between((m['lat'], m['lon']), THORPE_MARSH) < 1.0
    assert abs(m['across'] / dv_across(600.0, 390, 844) - 1) < 0.02                      # the same ground as the hover
    # a typed or unnamed place: the fixed label; a REPD node goes out as GridAtlas's repd_ref
    typed = dict(target, kind='point', label='what somebody typed')
    plain = run([{'load': {'reader': True, 'inspect': {'target': typed}}}, {'get': 'api', 'st': tm}])[0]['fuseURL']
    assert dict(parse_qsl(urlsplit(plain).query))['project'] == GA_LABEL and 'typed' not in plain
    repd = run([{'load': {'reader': True}}, {'get': 'api', 'st': dict(lat=CLEVE_HILL[0], lon=CLEVE_HILL[1], alt=900.0, node='repd:6502')}])[0]['fuseURL']
    rq = dict(parse_qsl(urlsplit(repd).query))
    assert rq['repd_ref'] == '6502' and 'node' not in rq and 'project' not in rq
    # nothing usable: no address (N3 then falls back to its own encoder)
    assert run([{'load': {'reader': True}}, {'get': 'api', 'st': {'lat': None, 'lon': 1}}])[0]['fuseURL'] == ''


# ================================================================ the lines this arithmetic stands on are still there
def test_the_cited_lines_still_say_what_this_module_assumes():
    core = PILOT_JS.read_text()
    assert re.search(r'Fbase\s*=\s*Math\.max\(Wd,\s*Ht\)\s*\*\s*0\.62', core), 'pilot.js lens changed: update LENS here and in the GridAtlas cartridge'
    assert re.search(r'o\.dist\s*==\s*null\s*\?\s*800\b', core) and re.search(r'o\.alt\s*==\s*null\s*\?\s*230\b', core), 'pilot.js arrival changed (800 m short, 230 m up)'
    assert re.search(r'clamp\(o\.alt == null \? 230 : \+o\.alt \|\| 0, 15, MAXALT\)', core) and re.search(r'var MAXALT\s*=\s*1000000\b', core)
    assert re.search(r'sd > 0 \? -Math\.atan2\(agl, sd\)', core), 'pilot.js flyTo no longer looks straight at its target'
    assert re.search(r'if \(o\.instant \|\| REDUCED\)', core), 'pilot.js flyTo lost its instant branch: a landing would fly'
    assert re.search(r'var pm = 0\.3 - 1\.55 \* clamp\(Math\.log\(agl / 30000\) / Math\.LN10, 0, 1\)', core), 'pilot.js tip-down above 30 km changed: check LOOK_HIGH and TILT_FREE_M'
    assert re.search(r'x\.innerHTML = o\.html \|\| \'\'', core) and re.search(r"\$\('c-ll'\)\.textContent = has \?", core), 'pilot.js showCard changed: the card link reads the coordinates it prints'
    assert 'aria-labelledby="p-sheet-h-go"' in (THEME / 'pilot-sheet.js').read_text(), 'pilot-sheet.js: the GO section the row joins is gone'
    hj = (THEME / 'pilot-hyperjump.js').read_text()
    src = MODULE.read_text()
    assert re.search(r'o\.updateUrl\s*==\s*null\s*&&\s*P\.fuse', hj), 'pilot-hyperjump.js no longer keys its address writer on PILOT.fuse'
    assert re.findall(r'\bP\.fuse\s*=[^=]', src) == ['P.fuse = '] and re.search(r'if \(P\.pose && !P\.fuse\) P\.fuse = ', src), 'PILOT.fuse must be set in one place, only where the core has B04\'s reader'
    if 'function handoffParam' in core:      # B04's reader is in this tree: it must still call the hook this module answers
        assert re.search(r'PILOT\.fuse && PILOT\.fuse\.flyOpts\)\s*\{\s*try\s*\{\s*fo = PILOT\.fuse\.flyOpts\(fo\)', core) and 'PILOT.pose = ' in core
    assert not re.search(r'\b(live|real.?time|telemetry)\b', re.sub(r'neither is live', '', src, flags=re.I), re.I)


# ================================================================ the real way back, when the GridAtlas file is at hand
GA_JS = os.environ.get('GRIDATLAS_HANDOFF_JS')
GA_DRIVER = r"""
const fs = require('fs'), vm = require('vm');
const win = { innerWidth: 390, innerHeight: 844, location: { search: '' }, setInterval() { return 1; }, clearInterval() {} };
vm.runInNewContext(fs.readFileSync(process.argv[1], 'utf8'), { window: win, document: { getElementById() { return null; } } });
const H = win.__GRIDATLAS_MODULES__.droneViewHandoff;
process.stdout.write(JSON.stringify(JSON.parse(fs.readFileSync(0, 'utf8')).map(v => H.droneViewUrl(v))));
"""


@pytest.mark.skipif(not GA_JS or not Path(GA_JS).is_file(), reason='set GRIDATLAS_HANDOFF_JS to the GridAtlas cartridge to run both real files')
def test_round_trip_through_both_real_files():
    w, h = 390, 844
    zooms = [17.3, 15.0, 13.37, 10.0, 6.5]
    views = [{'lat': CLEVE_HILL[0], 'lon': CLEVE_HILL[1], 'zoom': z, 'node': 'repd:6502'} for z in zooms]
    r = subprocess.run([NODE, '-e', GA_DRIVER, GA_JS], input=json.dumps(views), capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-2000:]
    links = json.loads(r.stdout)
    steps = [{'load': {'reader': True}}]
    for z, real in zip(zooms, links):
        assert real == ga_3d_link(*CLEVE_HILL, z, node='repd:6502'), (real, z)     # the cartridge writes what the model says
        steps += [{'land': real}, {'call': 'gridatlasURL'}]
    got = run(steps)
    for i, z in enumerate(zooms):
        m = ga_receive(got[2 * i + 1], w)
        assert metres_between((m['lat'], m['lon']), CLEVE_HILL) < 1.0 and abs(m['zoom'] - z) < 0.02 and m['repd_ref'] == '6502'


# ================================================================ the real core, on the headless harness (no browser)
def _harness():
    for p in (THEME / 'headless' / 'pilot-headless.mjs', Path(os.environ.get('PILOT_HEADLESS', '/tmp/vk/build/A2/headless')) / 'pilot-headless.mjs'):
        if p.is_file():
            return p
    return None


HARNESS = _harness()
HAS_READER = PILOT_JS.is_file() and 'function handoffParam' in PILOT_JS.read_text()
LAND_MJS = r"""
import { openPage } from %(harness)s;
const out = {};
const page = openPage({ url: %(url)s, width: 390, height: 844 });
page.until(() => window.PILOT && PILOT.debug().ready && PILOT.handoff && PILOT.handoff.landed(), { frames: 600, what: 'landed by link' });
page.frames(90);                                            // a second and a half later it must still be there
out.cam = page.cam(); out.fuse = page.eval(() => !!(PILOT.fuse && PILOT.fuse.flyOpts)); out.landed = page.eval(() => PILOT.handoff.landed());
out.site = page.project(%(lat)s, %(lon)s);                  // where the linked point is on the screen
out.aim = page.eval(() => PILOT.handoff.aim()); out.url = page.eval(() => PILOT.handoff.gridatlasURL());
out.search = page.eval(() => location.search); out.panel = page.eval(() => PILOT.openPanelName ? PILOT.openPanelName() : null);
out.debug = page.debug(); out.navigations = page.navigations();
out.problems = (await page.done()).map(p => p.message);
console.log(JSON.stringify(out));
"""


@pytest.mark.skipif(not HARNESS or not HAS_READER, reason='needs the headless harness (A2) and B04\'s reader in pilot.js (train 4)')
@pytest.mark.parametrize('name,url,zoom', [('pipeline-news-form', REPD_LINK, 13.0), ('contract-form', ga_3d_link(*CLEVE_HILL, 15.2, node='repd:6502'), 15.2)])
def test_real_core_lands_by_link_in_a_hover_within_24_px(tmp_path, name, url, zoom):
    script = tmp_path / 'land.mjs'
    script.write_text(LAND_MJS % {'harness': json.dumps(str(HARNESS)), 'url': json.dumps('?' + url.split('?', 1)[1]), 'lat': CLEVE_HILL[0], 'lon': CLEVE_HILL[1]})
    r = subprocess.run([NODE, str(script)], capture_output=True, text=True, timeout=180, env=dict(os.environ, PILOT_THEME=str(THEME)))
    assert r.returncode == 0, (r.stdout[-1500:], r.stderr[-2500:])
    o = json.loads(r.stdout.strip().splitlines()[-1])
    assert o['fuse'] is True and o['landed'] == {'lat': CLEVE_HILL[0], 'lon': CLEVE_HILL[1], 'repd': '6502'}
    assert o['cam']['speed'] == 0 and o['debug']['flight'] is None                         # a hover; no flight
    assert o['site'] and math.hypot(o['site']['x'] - 195, o['site']['y'] - 422) <= 24, o['site']   # S1's test: within 24 px of the crosshair
    assert o['aim']['by'] == 'target' and abs(o['aim']['lat'] - CLEVE_HILL[0]) < 1e-9
    want = metres_per_px(zoom, CLEVE_HILL[0]) * LENS * 844
    assert abs(o['aim']['rangeM'] / want - 1) < 0.01, (o['aim'], want)                     # from where the map's ground fills the screen
    m = ga_receive(o['url'], 390)
    assert metres_between((m['lat'], m['lon']), CLEVE_HILL) < 1.0 and abs(m['zoom'] - zoom) < 0.02 and m['repd_ref'] == '6502'   # the round trip
    assert o['panel'] in (None, '') and o['navigations'] == []                             # no SatNav route opened, nothing navigated
    assert not o['problems'], o['problems']


SUB_MJS = r"""
import { openPage } from %(harness)s;
const page = openPage({ url: %(url)s, width: 390, height: 844 });
page.until(() => window.PILOT && PILOT.debug().ready && PILOT.handoff && PILOT.handoff.landed(), { frames: 600, what: 'landed by link' });
page.frames(60);
const out = { cam: page.cam(), site: page.project(53.575544, -1.089426), st: page.eval(() => PILOT.inspect ? PILOT.inspect.state() : null),
  map: page.eval(() => PILOT.inspect ? PILOT.inspect.mapLink() : null), flight: page.debug().flight, problems: (await page.done()).map(p => p.message) };
console.log(JSON.stringify(out));
"""


@pytest.mark.skipif(not HARNESS or not HAS_READER or not (THEME / 'pilot-inspect.js').is_file(), reason='needs the harness, B04\'s reader and N3\'s arrival (train 4)')
def test_real_core_frames_a_substation_named_by_link_and_its_map_link_comes_back(tmp_path):
    """N3's TO-A5.md: a GridAtlas link that names a substation lands through PILOT.flyTo, framed by its voltage class,
    from a map left at zoom 9; its "Map" is this module's address, with the node and the substation's name."""
    url = '?latitude=53.575544&longitude=-1.089426&zoom=9&node=sub%3Athorpe-marsh-400&source_app=gridatlas'
    script = tmp_path / 'sub.mjs'
    script.write_text(SUB_MJS % {'harness': json.dumps(str(HARNESS)), 'url': json.dumps(url)})
    r = subprocess.run([NODE, str(script)], capture_output=True, text=True, timeout=180, env=dict(os.environ, PILOT_THEME=str(THEME)))
    assert r.returncode == 0, (r.stdout[-1500:], r.stderr[-2500:])
    o = json.loads(r.stdout.strip().splitlines()[-1])
    t = o['st']['target']
    assert o['st']['on'] and t['framed'] and t['source'] == 'handoff' and t['kv'] == 400 and t['label'] == 'Thorpe Marsh 400 kV', o['st']
    pose = o['st']['plan']['pose']
    assert abs(o['st']['distance'] - pose['dist']) < 1 and abs(o['cam']['agl'] - pose['alt']) < 1, (o['st'], o['cam'])   # N3's pose, exactly
    assert o['cam']['speed'] == 0 and o['flight'] is None and o['cam']['agl'] < 2000                                     # a hover, not 100 km up
    assert math.hypot(o['site']['x'] - 195, o['site']['y'] - 422) <= 24, o['site']
    d = dict(parse_qsl(urlsplit(o['map']).query))
    assert d['node'] == 'sub:thorpe-marsh-400' and d['project'] == 'Thorpe Marsh 400 kV' and d['source_app'] == 'pilot'
    m = ga_receive(o['map'], 390)
    assert metres_between((m['lat'], m['lon']), THORPE_MARSH) < 1.0
    assert not o['problems'], o['problems']
