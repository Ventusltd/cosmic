"""No-browser tests for the hand-off out of Drone View into GridAtlas (pilot-fuse.js; lane A5, the hand-off part of
scope package WP22). Arithmetic only: the module's shipped bytes run in node against a stand-in page, and every number
is checked against an independent model written here from the two apps' own lines (cited below). No Chromium, no lock.

  python3 -m pytest -q -p no:cacheprovider tools/explore/theme/test_pilot_fuse.py

What "the same place" means, and what is proved:
  place   GridAtlas centres its map on the ground at the centre of the Drone View screen (the crosshair), or on a
          card's own coordinates; coming back, Drone View looks at the centre of the map. A round trip returns the
          place within 1 m (5-decimal rounding; nothing else moves it).
  ground  the map shows, across the screen, the ground the Drone View screen shows across at that place. A round trip
          returns the ground across within 1 percent, on the same phone, when the map shows at least the ground of
          Drone View's standard arrival (832 m of range: about 620 m across a 390 x 844 phone). Closer maps come back
          at that standard arrival, and the test says so with its numbers.

The model's sources (nothing is copied between the repositories; each number is cited where it is used):
  Drone View    cosmic theme/pilot.js: resize() focal length = 0.62 x the longer side; flyTo() stops 800 m short of a
                target at 230 m unless the address gives a height; atParam() / begin() read #at=lat,lon[,height].
  GridAtlas     gridatlas@98b5004c atlas/modules/202611222130-sld-without-layout.js: latitude, longitude (:6694-6695),
                zoom 3..18 (:6719-6722) framed for a 393 px wide screen (:6730-6731), the card label project (:6701),
                the flight to the point (:6960-6961). MapLibre GL JS: the world is 512 CSS px wide at zoom 0.
  the way back  the GridAtlas preview cartridge atlas/modules/202612061920-drone-view-handoff.js (draft pull request);
                set GRIDATLAS_HANDOFF_JS to its path and the last test runs the real file as well as the model.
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
CEILING_M = 1_000_000.0              # pilot.js MAXALT
GA_FRAME_PX, GA_ZMIN, GA_ZMAX, GA_DEFAULT_ZOOM = 393, 3, 18, 12   # GridAtlas sld module :6719-6731, :6960
GA_HOME = 'https://gridatlas.globalgrid2050.com/'
GA_LABEL = 'Place from Drone View'
STANDARD_RANGE_M = math.hypot(STANDARD_HEIGHT_M, STAND_OFF_M)   # 832.4 m: the nearest a link can bring Drone View

PHONES = [(390, 844), (393, 852), (430, 932), (375, 667), (412, 915), (360, 780)]
LATS = [50.1, 51.5, 53.57554, 55.9, 57.5, 60.2]
THORPE_MARSH = (53.5755438, -1.0894264)   # Thorpe Marsh Substation, OpenStreetMap via GridAtlas atlas-v9 grid_substations.geojson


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
    return {'lat': lat, 'lon': lon, 'zoom': zoom, 'across': w * metres_per_px(zoom, lat), 'label': q.get('project')}


def ga_back(lat, lon, zoom, w, h):
    """The way back, as the GridAtlas cartridge does it: (#at address, height or None when it is left out)."""
    rng = w * metres_per_px(zoom, lat) * LENS * max(w, h) / w
    height = None if rng < STANDARD_RANGE_M else min(CEILING_M, round(math.sqrt(rng * rng - STAND_OFF_M ** 2)))
    at = f'{lat:.5f},{lon:.5f}' + ('' if height is None else f',{height}')
    return 'https://code.globalgrid2050.com/explore-code/pilot/#at=' + at, height


def dv_arrive(address):
    """Drone View's reader (atParam / begin / flyTo): the target at the crosshair, the camera 800 m short of it."""
    a = [float(x) for x in address.split('#at=')[1].split(',')]
    assert len(a) in (2, 3) and abs(a[0]) <= 85 and abs(a[1]) <= 180
    height = min(CEILING_M, max(15.0, a[2])) if len(a) > 2 else STANDARD_HEIGHT_M
    return {'lat': a[0], 'lon': a[1], 'height': height, 'range': math.hypot(height, STAND_OFF_M)}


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
let size = { w: 390, h: 844 }, cardMode = 'place', observers = [], hasGo = true;
const ids = { card, 'c-ll': cll, 'c-name': cname, 'c-x': cx, pv };
const doc = { getElementById: id => ids[id] || null, createElement: t => new El(t), createTextNode: t => new Text(t),
  querySelector: sel => (sel === 'section[aria-labelledby="p-sheet-h-go"]' && hasGo ? go : null) };
Object.defineProperty(pv, 'clientWidth', { get: () => size.w }); Object.defineProperty(pv, 'clientHeight', { get: () => size.h });
// the core's flat frame (pilot.js toLocal / toLL), its camera and a terrain that the steps can set
let lat0 = 0, lon0 = 0, kx = 111320, cam = null, terrain = { base: 0 }, readyFns = [], isReady = false;
const setOrigin = (la, lo) => { lat0 = la; lon0 = lo; kx = 111320 * Math.cos(la * RAD); };
const ground = (la, lo) => terrain.base + (terrain.slope || 0) * (la - (terrain.lat || 0)) * 111320;
const P = { module() {}, on(n, f) { (bus[n] = bus[n] || []).push(f); }, ready(f) { if (isReady) f(P); else readyFns.push(f); },
  camLL() { return cam ? Object.assign({}, cam, { agl: cam.alt - ground(cam.lat, cam.lon) }) : { lat: NaN, lon: NaN }; },
  ground, fromLatLon: (la, lo) => [(lo - lon0) * kx, (la - lat0) * 111320], toLatLon: (x, y) => [lat0 + y / 111320, lon0 + x / kx],
  dist(a, b, c, d) { const s1 = Math.sin((c - a) * RAD / 2), s2 = Math.sin((d - b) * RAD / 2), h = s1 * s1 + Math.cos(a * RAD) * Math.cos(c * RAD) * s2 * s2;
    return 6378137 * 2 * Math.atan2(Math.sqrt(h), Math.sqrt(1 - h)); },
  data: { GA: 'https://gridatlas.globalgrid2050.com/' }, cardMode: () => cardMode };
const win = { PILOT: P, document: doc, MutationObserver: function (fn) { observers.push(fn); this.observe = () => {}; } };
Object.defineProperty(win, 'innerWidth', { get: () => size.w }); Object.defineProperty(win, 'innerHeight', { get: () => size.h });
const emit = (n, d) => (bus[n] || []).forEach(f => f(d));
const dump = el => el ? { tag: el.tag, text: el.textContent, attrs: Object.assign({}, el.attrs), style: Object.assign({}, el.style), kids: el.kids.filter(k => k.nodeType === 1).map(dump) } : null;
for (const s of steps) {
  if (s.load) { if (s.load.noGo) hasGo = false; vm.runInNewContext(src, { window: win, Math, isFinite, encodeURIComponent }); continue; }
  if (s.ready) { isReady = true; readyFns.splice(0).forEach(f => f(P)); continue; }
  if (s.size) { size = s.size; continue; }
  if (s.origin) { setOrigin(s.origin[0], s.origin[1]); continue; }
  if (s.terrain) { terrain = s.terrain; continue; }
  if (s.cam) { cam = s.cam; continue; }
  if (s.arrive) { emit('arrive', s.arrive); continue; }
  if (s.panel) { emit('panel', s.panel); continue; }
  if (s.card) {   // what pilot.js showCard() writes, then the observer runs as the browser would run it
    cardMode = s.card.mode; cname.textContent = s.card.title || ''; cll.textContent = s.card.ll || ''; cx.kids = [];
    if (s.card.fly) { const b = new El('button'); b.textContent = 'Fly here'; cx.appendChild(b); }
    observers.forEach(f => f([])); continue; }
  if (s.fire) { const el = s.fire.on === 'row' ? go.kids[0] : cx.querySelector('[data-p-fuse="card"]'); if (el) el.fire(s.fire.type); continue; }
  if (s.call) { const f = P.handoff[s.call]; out.push(f.apply(null, s.args || [])); continue; }
  if (s.get === 'api') { out.push({ keys: Object.keys(P.handoff).sort(), text: P.handoff.TEXT, numbers: P.handoff.NUMBERS, label: P.handoff.GA_LABEL, home: P.handoff.GA_HOME, fuse: 'fuse' in P }); continue; }
  if (s.get === 'row') { out.push(dump(go.kids[0] || null)); continue; }
  if (s.get === 'rows') { out.push(go.kids.length); continue; }
  if (s.get === 'card') { out.push(dump(cx)); continue; }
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


# ---------------------------------------------------------------- the address: GridAtlas's own form, nothing else
def test_address_is_gridatlas_own_form_and_carries_nothing_else():
    url = url_for(*THORPE_MARSH, STANDARD_RANGE_M, 390, 844)
    u = urlsplit(url)
    assert f'{u.scheme}://{u.netloc}{u.path}' == GA_HOME and u.fragment == ''
    q = parse_qsl(u.query)
    assert [k for k, _ in q] == ['latitude', 'longitude', 'zoom', 'project']
    d = dict(q)
    assert d['latitude'] == '53.57554' and d['longitude'] == '-1.08943'          # 5 decimals, about 1 m
    assert re.fullmatch(r'\d{1,2}(\.\d{1,2})?', d['zoom']) and GA_ZMIN <= float(d['zoom']) <= GA_ZMAX
    assert d['project'] == GA_LABEL                                              # one fixed label, never anything typed
    got = ga_receive(url, 390)
    assert metres_between((got['lat'], got['lon']), THORPE_MARSH) < 1.0 and got['label'] == GA_LABEL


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
               {'call': 'gridatlasURL', 'args': [{'lat': 51.5, 'lon': -0.000001, 'rangeM': 900, 'w': 390, 'h': 844}]}])
    for url in got[:3]:
        assert 'zoom=' not in url and 'latitude=51.50000&longitude=-0.12000' in url, url
        assert ga_receive(url, 390)['zoom'] == GA_DEFAULT_ZOOM       # GridAtlas then uses its own default
    assert got[3:7] == ['', '', '', '']                              # no place, no address
    assert got[7] == {'zoom': None, 'limit': None} and got[8] == {'zoom': None, 'limit': None}
    assert 'longitude=0.00000' in got[9] and '-0.00000' not in got[9]   # no "minus zero"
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
    assert sorted(dict(parse_qsl(urlsplit(href).query))) == ['latitude', 'longitude', 'project', 'zoom']
    # and the source reads nothing that could identify the visitor or the device
    src = re.sub(r'/\*.*?\*/', '', MODULE.read_text(), flags=re.S)
    for banned in ('c-name', 'localStorage', 'sessionStorage', 'geolocation', 'navigator', 'cookie', 'referrer', 'userAgent', 'fetch(', 'XMLHttpRequest', 'sendBeacon'):
        assert banned not in src, banned


# ---------------------------------------------------------------- the same ground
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
    assert abs(got[2] - 620.4) < 0.1                                    # the standard arrival shows 620 m across a 390 x 844 phone
    assert got[3]['limit'] is None and 14.8 < got[3]['zoom'] < 15.0
    closest = GA_FRAME_PX * metres_per_px(GA_ZMAX, 51.5)
    assert 72 < closest < 74                                            # "closer than about 73 m across the map opens at 18"


# ---------------------------------------------------------------- the same place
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


# ---------------------------------------------------------------- the round trip, by arithmetic
@pytest.mark.parametrize('w,h', PHONES, ids=lambda v: str(v))
def test_round_trip_from_drone_view_returns_the_place_and_the_ground(w, h):
    tm = THORPE_MARSH
    heights = [230, 300, 520, 1250, 2860, 5880, 23700, 95000, 400000]
    steps = [{'load': {}}, {'size': {'w': w, 'h': h}}, {'origin': [53.57, -1.09]}]
    for H in heights:
        steps += [{'cam': looking_at(tm, float(H))}, {'arrive': {'lat': tm[0], 'lon': tm[1], 'source': 'url'}}, {'call': 'gridatlasURL'}]
    for H, url in zip(heights, run(steps)):
        r0 = math.hypot(H, STAND_OFF_M)
        m = ga_receive(url, w)                                      # GridAtlas opens here
        back, height = ga_back(m['lat'], m['lon'], m['zoom'], w, h)   # and its way back writes this
        dv = dv_arrive(back)                                        # where Drone View then looks, and from how far
        assert metres_between((dv['lat'], dv['lon']), tm) < 1.0, (H, back)
        assert abs(dv_across(dv['range'], w, h) / dv_across(r0, w, h) - 1) < 0.01, (H, back, dv['range'], r0)
        # the height follows from the range; near the standard arrival a 0.5 percent change of range is some metres of height
        assert abs(dv['height'] - H) <= max(20.0, 0.02 * H), (H, dv['height'])


@pytest.mark.parametrize('w,h', PHONES, ids=lambda v: str(v))
def test_round_trip_from_gridatlas_returns_the_place_and_the_zoom(w, h):
    centre = (51.33820, 0.94049)         # Cleve Hill 400kV Substation (same source as above), as a map centre
    widest = math.log2(w * metres_per_px(0, centre[0]) * LENS * max(w, h) / w / math.hypot(CEILING_M, STAND_OFF_M))   # Drone View's ceiling
    nearest = math.log2(w * metres_per_px(0, centre[0]) * LENS * max(w, h) / w / STANDARD_RANGE_M)                     # its standard arrival
    zooms = [z for z in (4.0, 5.0, 6.5, 8.0, 10.0, 12.0, 13.37, 14.0, 14.5) if widest + 0.02 < z < nearest - 0.02]
    assert len(zooms) >= 6
    steps = [{'load': {}}, {'size': {'w': w, 'h': h}}, {'origin': [51.33, 0.94]}]
    for z in zooms:
        back, height = ga_back(*centre, z, w, h)
        dv = dv_arrive(back)
        steps += [{'cam': looking_at((dv['lat'], dv['lon']), dv['height'])}, {'arrive': {'lat': dv['lat'], 'lon': dv['lon'], 'source': 'url'}}, {'call': 'gridatlasURL'}]
    for z, url in zip(zooms, run(steps)):
        m = ga_receive(url, w)
        assert metres_between((m['lat'], m['lon']), centre) < 1.0, (z, url)
        assert abs(m['zoom'] - z) < 0.02, (z, m['zoom'], url)      # 0.02 of a zoom level is 1.4 percent of scale


def test_closer_than_the_standard_arrival_comes_back_at_the_standard_arrival():
    # stated, not hidden: a link cannot bring Drone View nearer than 800 m back at 230 m, so a closer map returns wider
    w, h, centre = 390, 844, THORPE_MARSH
    for z in (15.0, 16.0, 17.0, 18.0):
        back, height = ga_back(*centre, z, w, h)
        assert height is None and back.endswith('#at=53.57554,-1.08943')     # the height is left out, not invented
        dv = dv_arrive(back)
        assert dv['height'] == STANDARD_HEIGHT_M
        url = run([{'load': {}}, {'origin': [53.57, -1.09]}, {'cam': looking_at((dv['lat'], dv['lon']), dv['height'])},
                   {'arrive': {'lat': dv['lat'], 'lon': dv['lon']}}, {'call': 'gridatlasURL'}])[0]
        m = ga_receive(url, w)
        assert metres_between((m['lat'], m['lon']), centre) < 1.0             # the place still returns
        assert abs(m['across'] - 620.4) < 5 and m['zoom'] < z                 # the ground comes back at 620 m across
    factor = 620.4 / (w * metres_per_px(18, centre[0]))
    assert 8 < factor < 10                                                    # at the map's closest zoom: about 9 times wider


# ---------------------------------------------------------------- where it lives: a row in GO and a link on the card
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
    assert api['fuse'] is False                                  # PILOT.fuse stays undefined (it would switch on the hyperjump writer)
    assert api['text'] == {'row': 'Open this place in GridAtlas (2D map)', 'sub': 'The 2D map of the place at your crosshair', 'card': 'Open in GridAtlas (2D map)'}
    assert api['numbers'] == {'lens': LENS, 'tilePx': TILE_PX, 'frameWidthPx': GA_FRAME_PX, 'zoomMin': GA_ZMIN, 'zoomMax': GA_ZMAX, 'sphereM': SPHERE_M, 'noseDownDeg': 3}
    assert rows == 1                                             # mounted once, however often the page says ready or opens the sheet
    assert row0['tag'] == 'a' and row0['attrs']['class'] == 'p-sheet-row' and row0['attrs']['data-p-fuse'] == 'go'
    assert row0['text'].startswith(api['text']['row']) and api['text']['sub'] in row0['text'] and 'target' not in row0['attrs']
    assert metres_between((float(dict(parse_qsl(urlsplit(row0['attrs']['href']).query))['latitude']), -1.08943), (tm[0], -1.08943)) < 1.0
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


# ---------------------------------------------------------------- the lines this arithmetic stands on are still there
def test_the_cited_lines_still_say_what_this_module_assumes():
    core = PILOT_JS.read_text()
    assert re.search(r'Fbase\s*=\s*Math\.max\(Wd,\s*Ht\)\s*\*\s*0\.62', core), 'pilot.js lens changed: update LENS here and in the GridAtlas cartridge'
    assert re.search(r'o\.dist\s*==\s*null\s*\?\s*800\b', core) and re.search(r'o\.alt\s*==\s*null\s*\?\s*230\b', core), \
        'pilot.js arrival changed (800 m short, 230 m up): the GridAtlas cartridge assumes it'
    assert re.search(r'function atParam\(o\)', core) and re.search(r'alt:\s*s\.at\[2\]', core), 'pilot.js no longer reads #at=lat,lon,height as a target'
    assert re.search(r'var MAXALT\s*=\s*1000000\b', core)
    assert re.search(r'x\.innerHTML = o\.html \|\| \'\'', core) and "getElementById" in core and re.search(r"\$\('c-ll'\)\.textContent = has \?", core), \
        'pilot.js showCard changed: the card link reads the coordinates it prints'
    sheet = (THEME / 'pilot-sheet.js').read_text()
    assert 'aria-labelledby="p-sheet-h-go"' in sheet, 'pilot-sheet.js: the GO section the row joins is gone'
    hj = (THEME / 'pilot-hyperjump.js').read_text()
    src = MODULE.read_text()
    assert re.search(r'o\.updateUrl\s*==\s*null\s*&&\s*P\.fuse', hj) and not re.search(r'\b(P|PILOT)\.fuse\s*=', src), \
        'PILOT.fuse switches on the hyperjump address writer; this module must not define it'
    assert not re.search(r'\b(live|real.?time|telemetry)\b', re.sub(r'neither is live', '', src, flags=re.I), re.I)


# ---------------------------------------------------------------- the real way back, when the GridAtlas file is at hand
GA_JS = os.environ.get('GRIDATLAS_HANDOFF_JS')
GA_DRIVER = r"""
const fs = require('fs'), vm = require('vm');
const win = { innerWidth: 390, innerHeight: 844, setInterval() { return 1; }, clearInterval() {} };
vm.runInNewContext(fs.readFileSync(process.argv[1], 'utf8'), { window: win, document: { getElementById() { return null; } } });
const H = win.__GRIDATLAS_MODULES__.droneViewHandoff;
process.stdout.write(JSON.stringify(JSON.parse(fs.readFileSync(0, 'utf8')).map(v => H.droneViewUrl(v))));
"""


@pytest.mark.skipif(not GA_JS or not Path(GA_JS).is_file(), reason='set GRIDATLAS_HANDOFF_JS to the GridAtlas cartridge to run both real files')
def test_round_trip_through_both_real_files():
    w, h, tm = 390, 844, THORPE_MARSH
    heights = [230, 520, 1250, 5880, 95000]
    steps = [{'load': {}}, {'origin': [53.57, -1.09]}]
    for H in heights:
        steps += [{'cam': looking_at(tm, float(H))}, {'arrive': {'lat': tm[0], 'lon': tm[1]}}, {'call': 'gridatlasURL'}]
    outs = run(steps)
    views = []
    for url in outs:
        m = ga_receive(url, w)
        views.append({'lat': m['lat'], 'lon': m['lon'], 'zoom': m['zoom'], 'widthPx': w, 'screenW': w, 'screenH': h})
    r = subprocess.run([NODE, '-e', GA_DRIVER, GA_JS], input=json.dumps(views), capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-2000:]
    for H, view, real in zip(heights, views, json.loads(r.stdout)):
        model, _ = ga_back(view['lat'], view['lon'], view['zoom'], w, h)
        assert real == model, (real, model)                       # the cartridge does what the model says
        dv = dv_arrive(real)
        assert metres_between((dv['lat'], dv['lon']), tm) < 1.0
        assert abs(dv['range'] / math.hypot(H, STAND_OFF_M) - 1) < 0.01
