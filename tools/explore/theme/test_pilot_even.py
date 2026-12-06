"""Drone View level-of-detail law (pilot-budget.js; design K05, built by lane A7): every switched-on voltage at every
height. No browser: node runs the budget file on the real GridAtlas release and the real UKPN archive
(even_harness.js beside this file), and the numbers of the design study are read again under the cut as built.

The law: a cap is charged to what is on screen, never to a data box or a disc round the camera; if it still binds, item
k is drawn when rank(k) < T, with T read from that frame's candidates, so the count never passes the cap and every
class on screen keeps one; lines share one ratio and go to coarser geometry before any gap; a drop is said in words.

Where the expected numbers come from: Neural Link, swarm of 2026-12-06, reports/K05.md and
reports/K05-work/results.txt (sections named in each test). "On screen" is K05's model of the core's own view (a
390 x 844 phone, focal length 0.62 x 844 px, 28 degrees down unless said, flat ground), not a browser run.
Three states are counted for lines: "today" (the train 3 tree: the grid module's own table of voltages by height, the
pool charged for the data box, 400 kV first), "wired" (all four voltages asked from the budget's lists, still charged
for the box: builder B11's wiring before the law) and "law".

Run: python3 -m pytest -q test_pilot_even.py
  HWY_THEME=<theme dir> (default: beside this file); HWY_GA_DIR and HWY_UKPN_ZIP as test_pilot_hwy_perf.py finds them.
  A missing GridAtlas clone skips the file; a missing UKPN archive skips the secondaries tests only.
  HWY_EVEN_BENCH=0 skips the timing and allocation run (about 10 s)."""
import json, os, re, shutil, subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
THEME = Path(os.environ.get('HWY_THEME') or HERE)
GA_DIR = Path(os.environ.get('HWY_GA_DIR', '/home/claude/gridatlas'))
UKPN_ZIP = Path(os.environ.get('HWY_UKPN_ZIP', '/home/claude/src/data-grid-gb/ukpn-secondary/ukpn-secondary-site-transformers.zip'))
REL = GA_DIR / 'atlas/releases/202608300453-atlas-v9/data'
HARNESS = HERE / 'even_harness.js'
KINDS = ['400', '275', '132', '66']

pytestmark = pytest.mark.skipif(not shutil.which('node'), reason='node not installed')


def _run(*flags):
    if not (REL / 'grid_400kv.geojson').is_file():
        pytest.skip(f'GridAtlas data not at {REL}')
    cmd = ['node'] + [f for f in flags if f.startswith('--expose')] + [str(HARNESS), str(THEME), str(REL)]
    if UKPN_ZIP.is_file():
        cmd.append(str(UKPN_ZIP))
    cmd += [f for f in flags if not f.startswith('--expose')]
    return json.loads(subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=300).stdout)


@pytest.fixture(scope='module')
def law():
    return _run()


@pytest.fixture(scope='module')
def ukpn(law):
    if not law.get('ukpn'):
        pytest.skip(f'UKPN archive not at {UKPN_ZIP}')
    return law['ukpn']


def _src():
    return (THEME / 'pilot-budget.js').read_text(encoding='utf-8')


def _node(expr):
    js = ('global.window={PILOT:{module(){},layers(){return[]},on(){},ready(){}},innerWidth:390,innerHeight:844,devicePixelRatio:3};'
          + _src() + f';process.stdout.write(JSON.stringify(({expr})(window.PILOT.budget)))')
    return json.loads(subprocess.run(['node', '-e', js], capture_output=True, text=True, check=True, timeout=30).stdout)


# ------------------------------------------------------------------ the interface (the contract with the drawing modules)
def test_every_name_the_drawing_modules_already_call_is_kept():
    """B11's wide layer and grid hunk call these today; the law adds names and renames none."""
    r = _node("""b => { const c = b.caps({ lod: 3, w: 390, h: 844, cam: { agl: 13000 } });
      return { fns: ['caps', 'take', 'takeThin', 'frameGiven', 'frameThin', 'labelCap', 'snap', 'snapFor', 'thinSnapFor', 'allow', 'jumping', 'painted', 'quality', 'stats', 'statsExtra', 'report', 'held']
                 .filter(n => typeof b[n] !== 'function'),
               fields: ['seg', 'thinSeg', 'thinPx', 'thinAlpha', 'thinGlow', 'nodes', 'kinds', 'thin', 'snapM', 'thinSnapM', 'labels', 'aggregate', 'subsMin', 'lod', 'jump', 'q']
                 .filter(n => c[n] === undefined), v: b.version, take: b.take('x', 10), thin: b.takeThin('y', 10), g: b.frameGiven(), t: b.frameThin(),
               added: ['rank', 'cut', 'cutFloor', 'pick', 'pickFloor', 'screen', 'seen', 'seenSeg', 'seenAt', 'seenLL', 'seenSegLL', 'left', 'takeEven', 'takeEvenN', 'share', 'fit', 'steady', 'thinRuns', 'even', 'words', 'evenText']
                 .filter(n => typeof b[n] !== 'function'), grids: b.GRIDS, subsMin: b.TIERS.map(t => t.subsMin).concat([b.JUMP.subsMin]) }; }""")
    assert r['fns'] == [] and r['fields'] == [] and r['v'] == '2', r
    assert r['take'] == 10 and r['thin'] == 10 and r['g'] == 10 and r['t'] == 10, 'take and takeThin grant and book as before'
    assert r['added'] == [], f'missing from PILOT.budget: {r["added"]}'
    assert r['grids'] == [1000, 1400, 2500, 3500, 5000, 7000, 10000, 14000, 20000]
    assert r['subsMin'] == [33] * 7, 'K05 H1: subsMin is 33 in every tier and in the jump overlay (no class is cut by height)'


def _body(src, name):
    m = re.search(r'\n  function ' + re.escape(name) + r'\(', src)
    assert m, f'function {name} not found in pilot-budget.js'
    i = src.index('{', m.end()); depth, j = 0, i
    while True:
        depth += {'{': 1, '}': -1}.get(src[j], 0)
        if depth == 0:
            return src[i:j + 1]
        j += 1


def test_the_cut_makes_no_array_object_or_closure():
    """The law runs every frame on a phone: its functions only read and fill arrays that already exist."""
    src = _src()
    for name in ['rank', 'walk', 'cut', 'pick', 'floors', 'cutFloor', 'pickFloor', 'ptSeen', 'segSeen', 'seen', 'seenAt', 'seenLL', 'seenSeg', 'seenSegLL',
                 'shareInto', 'share', 'fit', 'steady', 'left', 'book', 'takeEvenN']:
        body = _body(src, name)
        bad = re.findall(r'\bnew\b|=\s*\[|=\s*\{|\(\s*\{|\.slice\(|\.map\(|\.filter\(|\.concat\(|\bfunction\s*[\w$]*\s*\(|=>|\.push\(|\.split\(|\.join\(|JSON\.', body[1:])
        assert not bad, f'{name} allocates: {bad}'
    # thinRuns may grow its scratch (a few times in a session), and nothing else
    tr = _body(src, 'thinRuns')
    assert re.findall(r'\bnew\b', tr) == ['new'] and 'KEEP = new Uint8Array(Math.max(n, KEEP.length * 2))' in tr
    assert not re.findall(r'=\s*\[|=\s*\{|\.slice\(|\.map\(|\.filter\(|\.push\(|=>', tr)
    # the frame layer sets the screen test, so every later layer may ask
    assert re.search(r"id: 'budget'.*?caps\(v\); screen\(v\);", src, re.S)


# ------------------------------------------------------------------ M0, M2: the law and the cut
def test_the_law_is_the_estates_and_matches_the_parity_vector(law):
    p = law['parity']
    assert p['rank8'] == [0, 2654435769, 1013904242, 3668340011, 2027808484, 387276957, 3041712726, 1401181199]
    assert p['r5799'] == 4205202863 and p['r54557'] == 344962805
    assert p['sha5800'] == '4bd9e717be6dd0da' and p['sha54558'] == 'e8400eb4ad4c86fb', 'sha256 of ranks 0..n-1 as little-endian uint32 (K05 M0)'
    src = _src()
    assert 'Math.imul((k % 4294967296) >>> 0, G32) >>> 0' in src and 'G32 = 2654435769' in src, 'the expression of kuiper-belt index.html:251, verbatim'
    assert 'kuiper-belt@2bc002f1 index.html:251' in src, 'the key of the law is in the comment'


def test_the_cut_never_passes_its_cap_and_smaller_caps_nest(law):
    c = law['parity']['cuts']
    # K05 M2, "read": cap:drawn-cap
    assert [r[1] for r in c['5800']['rows']] == [0, -3, -2, -5, -5, -3, -1, -4, -6]
    assert [r[1] for r in c['54558']['rows']] == [-4, -8, -16, -47, -32, -8, -37, -12, -28, -15, -20]
    for n, slack in (('5800', 6), ('54558', 47)):
        for cap, d, same, mult in c[n]['rows']:
            assert -slack <= d <= 0, f'n={n} cap={cap}: drawn {cap + d}'
            assert same, 'the function form and the array form of rankAt give one threshold'
            assert mult, 'T is a multiple of 2^22'
        assert c[n]['nested'], 'each smaller cap draws a subset of the next'


def test_pick_draws_what_the_threshold_draws_by_ordinal_not_by_position(law):
    p = law['pick']
    assert p['same'] and p['sameFloor'] and p['ascending'], p
    assert p['filtered'], 'in a filtered list the rank is of the row in the pinned file, never of the place in the list'


# ------------------------------------------------------------------ the class floor (M3b) and the study's numbers (M8)
def test_every_class_on_screen_keeps_one(law):
    d = law['floorDemo']
    assert d['plainClasses'][0] == 0 and d['plainClasses'][1] == 0, 'the made-up crowd: a plain cut drops both single classes'
    assert d['classes'][0] == 1 and d['classes'][1] == 1 and d['drawn'] <= d['cap'], d
    by = {x['cap']: x for x in law['markersAll']}
    # whole network on screen, 5,800 substations: caps of the region, national and jump tiers (K05 M3b)
    assert (by[250]['drawn'], by[250]['classes']) == (245, [13, 10, 41, 12, 169])
    assert (by[150]['drawn'], by[150]['classes']) == (142, [7, 4, 25, 5, 101])
    assert (by[80]['drawn'], by[80]['classes']) == (74, [1, 3, 13, 3, 54])
    for cap, x in by.items():
        assert x['drawn'] <= cap, f'cap {cap}: {x}'
        if cap >= 5:
            assert all(n > 0 for n in x['classes']), f'cap {cap}: a class has no marker: {x}'
    assert by[6]['classes'] == [1, 1, 1, 1, 1]
    assert by[3]['classes'] == [1, 1, 1, 0, 0], 'fewer places than classes: the highest voltages keep theirs'


def test_the_studys_acceptance_numbers_hold_under_this_cut(law, ukpn):
    s = {x['cap']: x for x in law['m8subs']}
    assert law['subs']['n'] == 5800 and law['subs']['classes'] == [278, 211, 1187, 290, 3834] and law['subs']['idsAreRows']
    assert (s[100]['drawn'], s[100]['classes']) == (97, [2, 4, 16, 4, 71]), 'a cap of 100 substations holds all five classes (K05 M8)'
    assert (s[500]['drawn'], s[2000]['drawn']) == (499, 1994) and s[500]['empty'] == 0 and s[2000]['empty'] == 0
    assert [x['drawn'] for x in ukpn['m8']] == [1492, 2984, 4049, 5968, 11988, 19980]
    for x in ukpn['m8']:
        assert 0.52 <= x['rms'] <= 0.71, f'rms z over 20 km cells (1.0 is a fair random thinning): {x}'
        if x['cap'] >= 4096:
            assert x['empty'] == 0, f'an empty 20 km cell at cap {x["cap"]}'
    assert ukpn['m8nested'] and ukpn['sites'] == 54558


# ------------------------------------------------------------------ secondaries: the survey window (W3, W4, near_check)
def test_central_london_window_is_thinned_evenly_and_says_so(ukpn):
    w = {x['name']: x for x in ukpn['windows']}['central London']
    assert (w['sites'], w['km1'], w['m250']) == (4445, 100, 1369)
    assert w['nearestKm1'] == 32 and 2400 < w['nearestReach'] < 2450, "today's nearest 1,500: a 2.4 km disc, 32 of 100 km squares"
    c = {x['cap']: x for x in w['caps']}
    assert c[3000]['drawn'] == 2997 and c[3000]['km1'] == 100 and c[3000]['m250'] >= 1200, c[3000]
    assert c[3000]['words'] == '2,997 of 4,445 shown, evenly thinned'
    assert c[1500]['drawn'] == 1498 and c[1500]['km1'] == 100 and w['nested'], 'cap 1,500 is inside cap 3,000, in every occupied km square'
    assert c[6000]['drawn'] == 4445 and c[6000]['words'] == '', 'under the cap everything is drawn and nothing is said'


def test_secondaries_on_screen_are_all_drawn_where_today_draws_the_nearest_1500(ukpn):
    w = {x['name']: x for x in ukpn['windows']}
    fly = {x['agl']: x for x in w['central London']['fly']}
    # K05 W4: on screen | today
    assert [(fly[a]['onScreen'], fly[a]['today']) for a in (120, 300, 1000, 2400)] == [(408, 193), (430, 213), (510, 264), (536, 243)]
    for name in ('central London', 'Croydon'):
        for f in w[name]['fly']:
            for x in f['law']:
                assert x['drawn'] == f['onScreen'] <= x['cap'], f'{name} {f["agl"]} m: drawn equals on screen while it is under the cap'
    near = {(x['name'], x['agl']): x for x in ukpn['near']}
    assert (near[('Croydon', 1500)]['onScreen'], near[('Croydon', 1500)]['today'], near[('Croydon', 1500)]['law']) == (3345, 252, 3345)
    assert (near[('London', 1500)]['onScreen'], near[('London', 1500)]['today'], near[('London', 1500)]['law']) == (1759, 264, 1759)
    # outside every registered operator area the archive holds nothing: the law draws nothing and adds no words;
    # the layer's own readout says "unknown", never 0 (pilot-ukpn.js; hunk README)
    t = w['Thorpe Marsh']
    assert t['sites'] == 0 and all(c['drawn'] == 0 and c['words'] == '' for c in t['caps'])


# ------------------------------------------------------------------ lines: the owner's views
K05_BOX = {('52.5, -1.5', 0): [2629, 1424, 5121, 979], ('52.5, -1.5', 90): [2836, 1130, 5204, 381], ('52.5, -1.5', 180): [2599, 1050, 4728, 437],
           ('52.5, -1.5', 270): [2533, 1026, 4705, 743], ('London', 0): [3237, 923, 4253, 50], ('London', 90): [2886, 929, 4157, 50],
           ('London', 180): [3030, 929, 3732, 50], ('London', 270): [3057, 923, 4193, 79]}


def test_13_km_on_four_headings_every_switched_on_voltage_is_drawn(law):
    """K05 section 2 and wide132_check.py: at 13 km the 400 and 275 kV lines alone hold 3,559 segments or more in the
    data box against a pool of 3,000, on every heading, so 132 kV was granted none. Charged to the screen, all fit."""
    rows = law['views']['km13']
    assert len(rows) == 16
    for r in rows:
        key = (r['name'], r['hdg'])
        assert r['box'] == K05_BOX[key], f'{key}: segments in the data box'
        assert r['box'][0] + r['box'][1] >= 3559 > r['pool'], 'the cause: two voltages in the box outgrow the pool'
        on = r['onScreen']
        assert sum(on) <= r['pool'] + r['reserve'] or r['q'] == 3, f'{key}: what is on screen fits the allowance at the starting quality'
        assert sum(on) < sum(r['box']) / 3, 'the pool paid for several times the screen'
        # before: 132 kV on screen and not drawn (not asked today; asked and granted none once wired)
        assert on[2] > 0 and r['today'][2] == 0 and r['wired'][2] == 0, f'{key} q{r["q"]}: 132 kV before'
        assert not r['todayAsked'][2] and not r['todayAsked'][3]
        # now: every voltage on screen is drawn, never past the allowance, in full when it fits
        assert all(g > 0 for g, n in zip(r['law'], on) if n > 0), f'{key} q{r["q"]}: a voltage on screen got nothing: {r}'
        assert all(g <= n for g, n in zip(r['law'], on)) and sum(r['law']) <= r['pool'] + r['reserve']
        if not r['short']:
            assert r['law'] == on and r['ratio'] == 1
        else:
            assert all(abs(g - n * r['ratio']) <= 1 for g, n in zip(r['law'], on)), 'one ratio for every voltage'
            # coarser before any gap: every run of every voltage is still drawn from end to end, in fewer strokes
            for t in r['thin']:
                assert t['runsDrawn'] == t['runs'] and t['covered'] == t['on'] and t['chords'] <= t['grant'], f'{key}: {t}'
        assert r['touch'] == on and r['lawTouch'] == r['law'], 'the segment test charges the same here as "either end on screen"'
    north = {(r['name'], r['q']): r for r in rows if r['hdg'] == 0}
    # K05's own rows, looking north
    assert north[('52.5, -1.5', 1)]['onScreen'] == [496, 489, 1019, 566] and north[('London', 1)]['onScreen'] == [462, 209, 858, 4]
    assert north[('52.5, -1.5', 1)]['wired'] == [496, 0, 0, 566] and north[('52.5, -1.5', 3)]['wired'] == [261, 0, 0, 87]
    assert north[('London', 1)]['wired'] == [338, 0, 0, 4] and north[('London', 3)]['wired'] == [14, 0, 0, 4]
    assert north[('52.5, -1.5', 1)]['law'] == [496, 489, 1019, 566] and north[('52.5, -1.5', 3)]['law'] == [385, 380, 792, 440]
    assert north[('London', 1)]['law'] == [462, 209, 858, 4] and north[('London', 3)]['law'] == [462, 209, 858, 4]


def test_the_owners_recording_132_kv_at_13311_m_over_london(law):
    """Addendum 22: 132 kV on, rising over London; by 13,311 m the green lines are gone."""
    for r in law['views']['owner132']:
        assert r['onScreen'][:3] == [462, 209, 858] and r['onScreen'][3] == 0
        assert r['today'][2] == 0 and not r['todayAsked'][2], 'today 132 kV is not asked above 6 km'
        assert r['today'][1] == 0, 'today the 275 kV granted lies in the part of the box that is off screen'
        assert r['law'] == [462, 209, 858, 0], 'now: all of each voltage that is switched on; nothing for 66 kV, which is off'


def test_300_km_all_four_voltages_whole_on_a_coarser_grid(law):
    """wide132_check.py, last table: 300 km over 52.5, -1.5, pitched 1.25 rad down."""
    k = law['km300']; s = {x['q']: x for x in k['steps']}
    assert k['lod'] == 5
    for q in (1, 2, 3):
        assert s[q]['onScreen'] == [2281, 1465, 832, 165] and s[q]['touch'] == s[q]['onScreen']
        assert sum(s[q]['law']) <= s[q]['pool'] + s[q]['reserve'] and s[q]['ratio'] == 1 and all(n > 0 for n in s[q]['law'])
        assert s[q]['law'] == s[q]['lawOn'], 'the grid chosen fits the allowance: every voltage is whole'
        assert all(n > 0 for n in s[q]['noStep']) and sum(s[q]['noStep']) <= s[q]['pool'] + s[q]['reserve'], 'the frame in between: one ratio, no voltage at 0'
    # the pool charged 400 kV first (what the design warns against): 275 kV keeps 219 of 1,465, then none
    assert s[1]['wired'] == [2281, 219, 832, 165] and s[2]['wired'] == [1875, 0, 832, 165] and s[3]['wired'] == [1250, 0, 750, 0]
    assert s[1]['grids'] == [5000, 10000] and s[1]['law'] == [1130, 721, 832, 165] and sum(s[1]['law']) == 2848
    assert s[2]['grids'] == [5000, 10000] and s[2]['law'] == [1130, 721, 832, 165]
    assert s[3]['grids'] == [7000, 14000] and s[3]['law'] == [780, 497, 569, 93]
    sa = law['snapAll']   # K05 M7: snapped segments, all GB
    assert [sa['400'][m] for m in ('2500', '5000', '7000', '10000', '14000', '20000')] == [3031, 1489, 1035, 707, 487, 315]
    assert [sa['132'][m] for m in ('2500', '5000', '7000', '10000', '14000', '20000')] == [5630, 2678, 1812, 1214, 813, 512]


def test_2400_m_over_central_london_all_four_voltages(law):
    """window.py W6: charged 5,324 for a box 34 km wide; 1,192 segments are on screen."""
    q1, q3 = law['views']['london2400']
    for r in (q1, q3):
        assert sum(r['box']) == 5324 and r['onScreen'] == [414, 407, 369, 2] and r['lod'] == 1
        assert r['law'] == [414, 407, 369, 2] and r['ratio'] == 1, 'now: all of it, on mapped vertices'
    assert q1['today'] == [414, 407, 0, 0] and q3['today'] == [414, 0, 0, 0], 'before: 132 kV 0 of 369 on screen; at the lowest quality 400 kV only'


def test_thorpe_marsh_66_kv(law):
    t = {(r['agl'], r['q']): r for r in law['views']['thorpe']}
    assert sum(t[(2400, 1)]['box']) == 5804 and t[(2400, 1)]['onScreen'] == [175, 13, 124, 257]
    assert t[(2400, 1)]['today'] == [175, 13, 124, 0] and t[(2400, 3)]['today'] == [175, 13, 11, 0], 'before: 66 kV 0 of 257 on screen'
    assert t[(2400, 1)]['law'] == [175, 13, 124, 257] and t[(2400, 3)]['law'] == [175, 13, 124, 257], 'now: all 257'
    for agl, on in ((300, [46, 0, 0, 6]), (1000, [47, 0, 0, 8])):
        for q in (1, 3):
            assert t[(agl, q)]['onScreen'] == on and t[(agl, q)]['today'] == on and t[(agl, q)]['law'] == on, 'low down nothing was lost and nothing changes'


def test_k05s_21_and_28_views(law):
    v = law['views21']
    assert v['n'] == 21
    assert v['miss']['wired'] == {'1': 10, '3': 15}, 'wired but charged for the box: a switched-on voltage on screen gets nothing'
    assert v['miss']['law'] == {'1': 0, '3': 0} and v['miss']['lawTouch'] == {'1': 0, '3': 0}
    assert v['miss']['today']['1'] >= 10 and v['miss']['today']['3'] >= 15
    w = law['views28']
    assert w['n'] == 28
    assert (w['q1']['spent'], w['q1']['lost'], w['q1']['drop'], w['q1']['fit']) == (6, 6, 5, 28)
    assert (w['q3']['spent'], w['q3']['lost'], w['q3']['drop'], w['q3']['fit']) == (16, 14, 11, 28)
    assert w['q1']['lawDrop'] == 0 and w['q3']['lawDrop'] == 0 and w['q1']['lawLost'] == 0 and w['q3']['lawLost'] == 0
    assert round(w['shareMedian'] * 100) == 14 and w['shareMin'] == 0 and round(w['shareMax'] * 100) == 24, 'share of charged segments that are on screen'


def test_a_pool_forced_short_thins_along_the_line(law):
    """measure.py M6c: London and Birmingham at 12,000 m, pools of 800 and 400 against about 1,500 on screen."""
    t = {(x['name'], x['pool']): x for x in law['thin']}
    chords = lambda x: [k.get('chords', 0) for k in x['kinds']]
    assert chords(t[('London', 800)]) == [239, 109, 446, 2] and t[('London', 800)]['drawn'] == 796
    assert chords(t[('London', 400)]) == [119, 55, 223, 1] and t[('London', 400)]['drawn'] == 398
    assert chords(t[('Birmingham', 800)]) == [189, 149, 394, 66] and t[('Birmingham', 800)]['drawn'] == 798
    assert chords(t[('Birmingham', 400)]) == [94, 74, 197, 33] and t[('Birmingham', 400)]['drawn'] == 398
    for x in law['thin']:
        assert x['drawn'] <= x['pool']
        for k in x['kinds']:
            if not k['on']:
                continue
            assert 1 <= k['chords'] <= k['grant'] and k['sameLine'], f'{x["name"]} {x["pool"]}: {k}'
            assert abs(k['grant'] - k['on'] * x['ratio']) <= 1 or x['ratio'] == 1, 'each grant within one segment of the common ratio'
            if k['grant'] >= k['runs']:
                assert k['covered'] == k['on'] and k['linesDrawn'] == k['lines'], f'while places are left for every run, nothing is left out: {k}'
    b = {k['k']: k for k in t[('Birmingham', 800)]['kinds']}
    assert [b[k]['linesDrawn'] for k in KINDS] == [41, 80, 184, 29], 'every line on screen still drawn at about half the segments'


def test_below_25_km_lines_end_at_the_data_box_not_at_the_horizon(law):
    """Relay 1930, a limit the law does not remove: pilot-grid.js gathers nothing beyond its data box (54 km ahead at
    6 km, 100 km at 13 and 24 km), so pitched 28 degrees the top 70, 81 and 142 px of ground under the horizon carry no
    line. Recorded so the next package can close it: on the 5 km grid that band and the box fit one pool at 6 and 13 km."""
    h = {(r['name'], r['agl']): r for r in law['horizon']}
    assert [h[('52.5, -1.5', a)]['emptyBandPx'] for a in (6000, 13000, 24000)] == [70, 81, 142]
    assert [h[('52.5, -1.5', a)]['boxEdgeKm'] for a in (6000, 13000, 24000)] == [53.9, 100.2, 100.2]
    for r in law['horizon']:
        assert sum(r['beyond']) > 2 * sum(r['inBox']), 'most of what is on screen lies beyond the box'
        assert sum(r['beyond']) > r['pool'], 'and on the 450 m copy it would not fit the pool'
        if r['agl'] <= 13000:
            assert sum(r['inBox']) + sum(r['beyond5']) <= r['pool'], f'{r["name"]} {r["agl"]} m: the box and the far band on the 5 km grid fit one pool'
        assert all(n > 0 for n in r['beyond5'][:3])
    assert h[('52.5, -1.5', 13000)]['inBox'] == [496, 489, 1019, 566]


# ------------------------------------------------------------------ markers (M3)
def test_every_substation_class_on_screen_has_a_marker(law):
    m = law['markers']
    assert (m['views'], m['classHiddenToday'], m['classHiddenLaw'], m['overCap']) == (26, 18, 0, 0)
    r = {(x['name'], x['agl']): x for x in m['rows']}
    lon = r[('London', 12000)]
    assert lon['onScreen'] == 142 and lon['classes'] == [9, 10, 35, 2, 86] and lon['today'] == [9, 10, 0, 0, 0] and lon['law'] == [9, 10, 35, 2, 86]
    assert r[('Norwich', 4000)]['today'] == [0, 0, 0, 0, 0] and r[('Norwich', 4000)]['law'] == [0, 0, 0, 0, 12], 'before: twelve substations on screen, no marker at all'
    for x in m['rows']:
        assert sum(x['law']) == x['onScreen'] <= x['cap'], 'under the cap every substation on screen is marked'


# ------------------------------------------------------------------ takeEven, the screen test, the words
def test_takeeven_never_overspends_and_never_starves_a_kind(law):
    s = law['share']
    assert s['cases'] == 20000 and s['over'] == 0, 'grants never sum past the allowance'
    assert s['zero'] == 0, 'a kind that wants is never granted 0 while any is left'
    assert s['farBig'] == 0 and s['far'] <= 20, 'within one segment of the common ratio, but for the place a starved kind takes from the largest'
    assert s['booked'] == 0 and s['poolOver'] == 0, 'frameGiven() <= caps.seg; frameGiven() + frameThin() = granted; take and takeThin still work'
    assert s['formsDiffer'] == 0, 'takeEven (object) and takeEvenN (arrays) grant and book the same'
    assert s['tiny'] == [1, 1, 0, 0], 'two places left for four kinds: 400 and 275 kV keep theirs, whatever the key order'
    assert all(abs(g - f) <= 1 for g, f in zip(s['half']['grants'], s['half']['fair'])) and all(g > 0 for g in s['half']['grants'])
    assert law['fit'] == [1, 2, 1, 0] and law['steady'] == [1, 2, 0, 1]


def test_the_screen_test_keeps_a_span_that_crosses_the_view_at_a_hover(law):
    h = law['hover']
    assert h['ahead'] == 1 and h['behind'] == 0
    assert h['crossEnds'] == [0, 0] and h['cross'] == 1, 'both ends off screen, the span across it: "one end on screen" would drop it'
    assert h['through'] == 1 and h['wholeBehind'] == 0 and h['offLeft'] == 0
    assert law['noCamera'] == [1, 1], 'without a camera everything counts as on screen (the old charge), never as off'
    a = law['arrayForms']
    assert a['points'] > 30000 and a['seenLL'] == 0 and a['seenAt'] == 0 and a['seenSegLL'] == 0, 'the array forms answer as the number forms'
    assert a['endOnScreenButDropped'] == 0, 'the segment test only ever adds to "either end on screen"'


def test_hills_cannot_hide_a_line_the_flat_test_would_miss(law):
    """The screen test works on flat ground; the real ground is not. Every margin is widened by what 60 m of ground
    can move a point at that height: a hundred pixels at a hover, about two from 13 km."""
    for r in law['relief']:
        assert r['allowancePx'] >= r['movedPx'], f'{r["agl"]} m: 60 m of ground moves a point {r["movedPx"]} px, allowance {r["allowancePx"]} px'
        assert r['flat'] <= r['live'] <= r['steep'], 'the allowance only ever adds segments to the charge'
    by = {r['agl']: r for r in law['relief']}
    assert by[13000]['live'] - by[13000]['flat'] <= 40, 'from 13 km the charge grows by a handful of segments'
    assert by[13000]['flat'] == 2570, "K05's count at 13 km over 52.5, -1.5 (flat ground)"


def test_a_drop_is_said_in_words(law):
    assert law['words'] == ['2,997 of 4,445 shown, evenly thinned', '', 'none of 566 shown at this height, to keep the picture smooth',
                            '1,997 of 2,570 sections shown, evenly thinned', '']
    assert law['stats'] == {'ukpn': {'on': 4445, 'drawn': 2997, 'text': '2,997 of 4,445 shown, evenly thinned'}, 'grid-132': {'on': 369, 'drawn': 369, 'text': ''}}
    assert law['evenText'] == ['2,997 of 4,445 shown, evenly thinned', '', '']
    for w in law['words']:
        assert not re.search(r'\b0 of\b|^0\b', w), 'never a bare zero'


# ------------------------------------------------------------------ frame cost and allocation (this host, not a phone)
@pytest.mark.skipif(os.environ.get('HWY_EVEN_BENCH', '1') == '0', reason='HWY_EVEN_BENCH=0')
def test_the_law_costs_no_allocation_and_little_time():
    b = _run('--expose-gc', '--bench')['bench']
    print('\nlevel-of-detail law, node on this host (not a phone): ms a call, and bytes of heap a call leaves behind')
    for k, v in b.items():
        print(f'  {k}: {v["ms"] if isinstance(v, dict) else v}')

    def bytes_of(name):
        v = b[name + ' bytes/call']
        if not isinstance(v, (int, float)):
            pytest.skip(f'{name}: {v}')
        return v
    # one call covers a whole frame's work for that step; a boxed number would be 12 to 16 bytes an item
    assert bytes_of('seenSegLL over the 13 km data box') < 64, 'the on-screen charge over 10,153 segments'
    assert bytes_of('pickFloor') < 8 and bytes_of('pick') < 8 and bytes_of('thinRuns') < 8 and bytes_of('seenAt') < 8 and bytes_of('share') < 8 and bytes_of('even') < 8
    assert bytes_of('takeEvenN (array form) with the frame reset') - bytes_of('the frame reset alone') < 8, 'takeEvenN adds nothing to the frame'
    assert bytes_of('takeEven (object form) with the frame reset') - bytes_of('the frame reset alone') < 128, 'the object form: one short key list'
    # generous bounds, to catch a mistake of scale and no more (K05 measured 0.139 ms for cut and filter over 54,558 on this host)
    ms = lambda name: next(v['ms'] for k, v in b.items() if k.startswith(name) and isinstance(v, dict))
    assert ms('seenSegLL over the 13 km data box') < 5 and ms('pick over 54,558') < 5 and ms('thinRuns') < 2 and ms('pickFloor') < 2
