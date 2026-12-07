"""Drone View WALK HERE (lane GE1, order VR-1): the sheet row that opens Grid Explorer's first-person walk at the camera's
place and heading, with a way back to this pose.

Node, no browser: pilot-walkhere.js is loaded against a small stand-in for the core (camLL, panel, hash-free location,
module, ready, on/emit). It checks the address Grid Explorer reads (lon, lat, bearing, walk=1, back), the way back
(#at=lat,lon,height,heading with the page's other hash keys kept and #place/#view dropped), the sheet row and its note,
that an unknown camera gives no link, and that the module fetches, animates and times nothing.
Run: python3 -m pytest -q -x tools/explore/theme/test_pilot_walkhere.py
"""
from __future__ import annotations

import json, os, shutil, subprocess
from pathlib import Path
from urllib.parse import parse_qs, urlsplit, unquote

import pytest

HERE = Path(__file__).resolve().parent
THEME = HERE if (HERE / 'inject.py').exists() else Path(os.environ.get('PILOT_THEME', '/home/claude/cosmic/tools/explore/theme'))
MOD = THEME / 'pilot-walkhere.js'
NODE = shutil.which('node')

HARNESS = r'''
var fs = require('fs'), vm = require('vm');
var CAM = __CAM__, HREF = __HREF__;
function mkEl(tag) { return { tag: tag, attrs: {}, ev: {}, style: {}, className: '', textContent: '', children: [],
  setAttribute: function (k, v) { this.attrs[k] = String(v); }, getAttribute: function (k) { return k in this.attrs ? this.attrs[k] : null; },
  removeAttribute: function (k) { delete this.attrs[k]; }, appendChild: function (c) { this.children.push(c); return c; },
  addEventListener: function (n, fn) { this.ev[n] = fn; } }; }
var u = new URL(HREF);
var ctx = { console: console, URL: URL, encodeURIComponent: encodeURIComponent,
  location: { origin: u.origin, pathname: u.pathname, search: u.search, hash: u.hash, href: u.href },
  fetch: function () { throw new Error('network used'); }, XMLHttpRequest: function () { throw new Error('network used'); },
  setInterval: function () { throw new Error('timer used'); }, setTimeout: function () { throw new Error('timer used'); },
  requestAnimationFrame: function () { throw new Error('animation used'); } };
var bus = {}, panels = {}, mods = {};
var P = { camLL: function () { return CAM; },
  module: function (n, i) { mods[n] = i; return P; },
  on: function (n, fn) { (bus[n] = bus[n] || []).push(fn); }, emit: function (n, d) { (bus[n] || []).forEach(function (fn) { fn(d); }); },
  ready: function (fn) { fn(P); },
  panel: function (name, el, o) { panels[name] = { el: el, o: o }; return el; } };
ctx.window = ctx; ctx.PILOT = P; ctx.document = { createElement: mkEl };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync('__MODULE__', 'utf8'), ctx, { filename: 'pilot-walkhere.js' });
var p = panels.walkhere, box = p && p.el, link = null, note = null;
if (box) box.children.forEach(function (c) { if (c.attrs['data-p-walkhere'] === 'go') link = c; if (c.attrs['data-p-walkhere'] === 'note') note = c; });
P.emit('panel', { name: 'walkhere', open: true });
console.log(JSON.stringify({ url: P.walkHere.url(), back: P.walkHere.back(), build: P.walkHere.build, note: P.walkHere.note,
  panel: p ? { title: p.o.title, tab: p.o.tab } : null, module: mods.walkhere || null,
  link: link ? { href: link.getAttribute('href'), disabled: link.getAttribute('aria-disabled'), text: link.textContent, style: link.style.cssText } : null,
  noteText: note ? note.textContent : null }));
'''


def run(cam, href='https://code.globalgrid2050.com/explore-code/pilot/?ga=x#layers=grid&place=abham&at=1,2,3,4&view=network'):
    if not NODE:
        pytest.skip('node not installed')
    js = HARNESS.replace('__CAM__', json.dumps(cam)).replace('__HREF__', json.dumps(href)).replace('__MODULE__', str(MOD))
    out = subprocess.run([NODE, '-e', js], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])


THORPE = {'lat': 53.5755438, 'lon': -1.0894264, 'alt': 300.0, 'agl': 294.4, 'hdg': 271.6, 'pitch': -0.5, 'speed': 0}


def test_address_grid_explorer_reads():
    r = run(THORPE)
    s = urlsplit(r['url'])
    assert (s.scheme, s.netloc) == ('https', 'globalgrid2050.com')
    assert s.path == f"/energy-transition-simulator/{r['build']}/overlay.html"
    q = parse_qs(s.query)
    assert q['lon'] == ['-1.08943'] and q['lat'] == ['53.57554'], q
    assert q['bearing'] == ['272'] and q['walk'] == ['1'], q
    assert unquote(q['back'][0]) == r['back'] or q['back'][0] == r['back']


def test_way_back_is_this_pose_on_this_page():
    r = run(THORPE)
    b = urlsplit(r['back'])
    assert (b.scheme, b.netloc, b.path, b.query) == ('https', 'code.globalgrid2050.com', '/explore-code/pilot/', 'ga=x')
    keys = [kv.split('=')[0] for kv in b.fragment.split('&')]
    assert keys == ['layers', 'at'], b.fragment          # other keys kept, a flight target and the network view dropped, one pose
    assert b.fragment.endswith('at=53.57554,-1.08943,294,272')
    # Grid Explorer 202612070054 accepts only https addresses on the estate's hosts (mod/walk-here.js HOSTS)
    assert b.netloc in ('code.globalgrid2050.com', 'globalgrid2050.com', 'www.globalgrid2050.com', 'gridatlas.globalgrid2050.com', 'ventusltd.github.io')


def test_height_and_heading_clamped_like_the_core():
    r = run(dict(THORPE, agl=3.2, hdg=359.7))
    assert r['back'].endswith(',40,0'), r['back']        # pose height at least 40 m (pilot.js writePose), heading 0-359


def test_sheet_row_and_honest_note():
    r = run(THORPE)
    assert r['panel'] == {'title': 'Walk here', 'tab': False}
    assert r['module'] == {'version': '1', 'owner': 'GE1'}
    assert r['link']['href'] == r['url'] and r['link']['disabled'] is None
    assert 'min-height:44px' in r['link']['style'].replace(' ', '')     # V2-RULES 6: 44 px taps in a sheet
    if r['build'] < '202612070054':
        assert r['noteText'] and 'First person' in r['noteText'] and 'Back' in r['noteText'] and 'Known faults' in r['noteText']
    else:
        assert r['noteText'] is None and r['note'] == ''


def test_unknown_camera_gives_no_link():
    r = run({'lat': None, 'lon': None, 'alt': None, 'agl': None, 'hdg': None})
    assert r['url'] == '' and r['back'] == ''
    assert r['link']['href'] is None and r['link']['disabled'] == 'true'


def test_no_network_no_timers_no_animation_small():
    src = MOD.read_text()
    for word in ('fetch(', 'XMLHttpRequest', 'requestAnimationFrame', 'setInterval', 'setTimeout', 'innerHTML'):
        assert word not in src, word
    assert len(src.encode()) < 8000, len(src.encode())
    run(THORPE)   # the harness's fetch, timers and animation frame throw if touched
