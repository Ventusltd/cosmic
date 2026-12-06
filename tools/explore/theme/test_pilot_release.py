"""Drone View release rules that need no browser (B10: review R8 items 1 and 3, R7 item 4). Part of the pilot gate.

Runs in the `pilot-gate` CI job before every build (tools/explore/live/pilot_gate.sh): standard library plus pytest, no
Playwright, no network, about a second. One test per rule; where a rule is already a test elsewhere this file points at
it instead of copying it:

  R18 (owner addendum 5)  no user-visible string claims a tower that is not mapped ("implied / estimated / infill /
                          assumed tower", "drawn raised"). Strings already shipped on base/1 are listed in KNOWN_R18 with
                          the package that removes them: they xfail; any NEW such string fails the gate.
  R18b                    a line card with no placement tag says "overhead or underground: not recorded"
                          (xfail until WP15 builds it).
  R19, R20                GRID off draws no line or tower; a tower is drawn only where mapped. These need the page
                          drawing: test_highway_rules.py H17 and H18 (WP10, browser, gate tier B). Not repeated here.
  R21 (addenda 6 to 8)    the view is "Map", CARTO dark by default, every CARTO style carries the CARTO credit, CARTO
                          is an allowed host and in live_urls.json, and OpenStreetMap standard tiles are no longer a
                          Map style (xfail until WP13 lands).
  R22 (R8 item 1)         the deploy waits for the pilot gate: explore-code.yml has a `pilot-gate` job that `build`
                          needs and that runs tools/explore/live/pilot_gate.sh; the Pages artifact is kept 7 days.
                          xfail until the workflow hunk (B10, for WP01 or the owner) is committed.
  R23 (R8 item 1)         every test the gate runs is a no-browser test (whole file, or browser tests that skip
                          themselves without Playwright).
  R24 (R7 item 4)         shared pins: one changed byte in a pinned copy fails the check naming the file
                          (tools/explore/live/check_pins.py --self-test). The pins themselves are checked by the gate
                          step `check_pins.py --local`; the 40-hex rule for raw URLs is B09's
                          test_pilot_stamp.py::test_raw_urls_are_pinned_to_a_commit.

Set RELEASE_STRICT=1 to turn every xfail into a failure (use it once the named packages have landed).
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
LIVE = ROOT / 'tools' / 'explore' / 'live'
WORKFLOW = ROOT / '.github' / 'workflows' / 'explore-code.yml'
STRICT = os.environ.get('RELEASE_STRICT') == '1'


def pending(why: str):
    """A rule whose fix belongs to a package not in this tree yet: xfail naming it (fail under RELEASE_STRICT=1)."""
    if STRICT:
        pytest.fail('RELEASE_STRICT: ' + why)
    pytest.xfail(why)


# ---------------------------------------------------------------- JS strings, comments removed
def js_strings(src: str):
    """(line, literal) for every JS string or template literal outside comments: the text a user can be shown."""
    out, i, n, line = [], 0, len(src), 1
    while i < n:
        c = src[i]
        if src.startswith('/*', i):
            j = src.find('*/', i + 2); j = n if j < 0 else j + 2
            line += src.count('\n', i, j); i = j; continue
        if src.startswith('//', i):
            j = src.find('\n', i); i = n if j < 0 else j; continue
        if c in '\'"`':
            j, start = i + 1, line
            while j < n and src[j] != c:
                if src[j] == '\\':
                    j += 1
                elif src[j] == '\n':
                    if c != '`':
                        break
                    line += 1
                j += 1
            closed = j < n and src[j] == c
            out.append((start, src[i:j + 1] if closed else src[i:j])); i = j + 1 if closed else j; continue
        if c == '\n':
            line += 1
        i += 1
    return out


# WP10's TOWER_INFER (test_highway_rules.py), widened to "Towers: assumed"
TOWER_CLAIM = re.compile(r'estimated tower|infill|implied tower|towers?\W{0,2}\s*(?:are\s+)?assumed|drawn raised', re.I)

# shipped on base/1 (1c84d43); each entry: (file, phrase in lower case) -> package that removes it. Count = occurrences.
KNOWN_R18 = {
    ('pilot.js', 'estimated tower'): ('WP01', 1),                 # card 'span (estimated tower)', core places layer
    ('pilot.js', 'towers: assumed'): ('WP01', 1),                 # places credit 'Towers: assumed at mapped vertices'
    ('pilot.js', 'infill'): ('WP01', 1),                          # same credit string, 'infill'
    ('pilot-lines3d.js', 'drawn raised'): ('WP15', 1),            # card '...; drawn raised.'
    ('pilot-lines3d.js', 'implied tower'): ('WP15', 1),           # card '... m at implied towers every ~N m'
}


def tower_claims():
    hits = {}
    for f in sorted(HERE.glob('pilot*.js')):
        for line, s in js_strings(f.read_text(encoding='utf-8', errors='replace')):
            for m in TOWER_CLAIM.finditer(s):
                key = (f.name, re.sub(r'\s+', ' ', m.group(0).lower()))
                hits.setdefault(key, []).append(f'{f.name}:{line}: {s[:100]}')
    html = (HERE / 'pilot.html').read_text(encoding='utf-8', errors='replace')
    text = re.sub(r'<script\b.*?</script>|<style\b.*?</style>|<!--.*?-->', ' ', html, flags=re.S | re.I)
    for m in TOWER_CLAIM.finditer(text):
        hits.setdefault(('pilot.html', m.group(0).lower()), []).append('pilot.html: ' + m.group(0))
    return hits


def test_r18_no_unmapped_tower_claim_in_visible_strings():
    hits = tower_claims()
    new = {k: v for k, v in hits.items() if k not in KNOWN_R18 or len(v) > KNOWN_R18[k][1]}
    assert not new, ('owner addendum 5: no user-visible tower claim where no tower is mapped. New strings: '
                     + json.dumps({f'{k[0]} "{k[1]}"': v for k, v in new.items()}, indent=1))
    if hits:
        owners = sorted({KNOWN_R18[k][0] for k in hits})
        pending(f'not built yet: {"+".join(owners)} remove ' + '; '.join(v[0] for v in hits.values()))


def test_r18b_line_card_says_not_recorded():
    said = [f.name for f in sorted(HERE.glob('pilot*.js'))
            if 'overhead or underground: not recorded' in f.read_text(encoding='utf-8', errors='replace').lower()]
    if not said:
        pending('not built yet: WP15 (a line card without a placement tag says "overhead or underground: not recorded")')


# ---------------------------------------------------------------- R21 Map is CARTO (addenda 6 to 8)
def modes_sources():
    js = (HERE / 'pilot-modes.js').read_text(encoding='utf-8')
    m = re.search(r'var SRC = \{(.*?)\n  \};', js, re.S)
    assert m, 'pilot-modes.js: the SRC table of ground sources was not found'
    body = m.group(1)
    src = {}
    for e in re.finditer(r"(?m)^    (\w+): \{(.*?)\}(?=,?\s*$|,\s*\n    \w+: \{)", body, re.S):
        d = dict(re.findall(r"(\w+): '([^']*)'", e.group(2)))
        src[e.group(1)] = d
    return js, src


def test_r21_map_is_carto_dark_with_credit():
    js, src = modes_sources()
    assert 'map' in src, f'pilot-modes.js has no map source: {sorted(src)}'
    mp = src['map']
    assert re.match(r'Map\b', mp.get('title', '')), f'the view is called "Map" (addendum 6), not {mp.get("title")!r}'
    assert mp.get('url') == 'https://basemaps.cartocdn.com/dark_all/{z}/{x}/{y}.png', f'Map default is CARTO dark_all: {mp.get("url")}'
    carto = {k: v for k, v in src.items() if 'basemaps.cartocdn.com' in v.get('url', '')}
    uncredited = {k: v.get('credit') for k, v in carto.items() if 'CARTO' not in v.get('credit', '') or 'OpenStreetMap' not in v.get('credit', '')}
    assert not uncredited, f'every CARTO style names CARTO and OpenStreetMap in its credit line: {uncredited}'
    assert re.search(r"var DEFAULT = 'sat'", js), 'the app opens on satellite (addenda 4, 7, 8), Map is a choice'


def test_r21_carto_host_allowed_and_listed():
    spec = importlib.util.spec_from_file_location('_tps', HERE / 'test_pilot_static.py')
    tps = importlib.util.module_from_spec(spec); spec.loader.exec_module(tps)
    assert 'basemaps.cartocdn.com' in tps.ALLOWED_HOSTS, 'basemaps.cartocdn.com in test_pilot_static.ALLOWED_HOSTS'
    lu = LIVE / 'live_urls.json'
    if not lu.is_file():
        pending('not built yet: WP06 (tools/explore/live/live_urls.json, the one list of requests, lists the CARTO host)')
    assert 'basemaps.cartocdn.com' in lu.read_text(encoding='utf-8'), 'live_urls.json lists basemaps.cartocdn.com (WP06)'


def test_r21_no_openstreetmap_standard_map_style():
    _, src = modes_sources()
    osm = sorted(k for k, v in src.items() if 'tile.openstreetmap.org' in v.get('url', ''))
    if osm:
        pending(f'not built yet: WP13 removes the OpenStreetMap standard Map style (addendum 8): {osm}')


# ---------------------------------------------------------------- R22 / R23 the gate itself (R8 item 1)
def test_r22_deploy_waits_for_the_pilot_gate():
    wf = WORKFLOW.read_text(encoding='utf-8')
    jobs = wf.split('\njobs:', 1)[-1]
    has_gate = re.search(r'(?m)^  pilot-gate:\s*$', jobs)
    if not has_gate:
        pending('not committed yet: B10 HUNKS/explore-code.yml.diff (WP01 or the owner): pilot-gate job before build')
    gate = re.split(r'(?m)^  (?=[\w-]+:\s*$)', jobs)
    blocks = {b.split(':', 1)[0]: b for b in gate if b.strip()}
    assert 'tools/explore/live/pilot_gate.sh' in blocks.get('pilot-gate', ''), 'pilot-gate runs tools/explore/live/pilot_gate.sh'
    assert re.search(r'(?m)^    needs:\s*\[?\s*pilot-gate\b', blocks.get('build', '')), 'build: needs: pilot-gate'
    assert re.search(r'(?m)^    needs:\s*build\b', blocks.get('deploy', '')), 'deploy: needs: build'
    assert re.search(r'retention-days:\s*7\b', blocks.get('build', '')), 'upload-pages-artifact keeps the site 7 days (withdrawal route)'
    assert 'playwright' not in blocks.get('pilot-gate', '').lower(), 'no browser in the pilot gate'


def gate_lists():
    sh = (LIVE / 'pilot_gate.sh').read_text(encoding='utf-8')
    req = re.search(r'(?m)^REQUIRED_TESTS="([^"]*)"', sh).group(1).split()
    opt = re.search(r'(?m)^OPTIONAL_TESTS="([^"]*)"', sh).group(1).split()
    return req, opt


def test_r23_gate_runs_only_no_browser_tests():
    req, opt = gate_lists()
    assert 'test_pilot_static.py' in req and 'test_pilot_release.py' in req
    assert os.access(LIVE / 'pilot_gate.sh', os.X_OK), 'pilot_gate.sh is executable'
    missing = [t for t in req if not (HERE / t).is_file()]
    assert not missing, f'required gate tests missing: {missing}'
    browser = []
    for t in req + opt:
        f = HERE / t
        if not f.is_file():
            continue
        s = f.read_text(encoding='utf-8')
        top = re.search(r'(?m)^(?:from playwright|import playwright)', s)   # an unguarded top-level import needs a browser
        if top:
            browser.append(t)
        elif re.search(r'(?m)^\s+(?:from|import)\s+playwright', s) and not re.search(r'skipif\([^)]*(?:Playwright|playwright|CH is None|sync_playwright is None)', s):
            browser.append(t + ' (uses Playwright without a skip when it is absent)')
    assert not browser, f'the pilot gate has no browser: {browser}'


# ---------------------------------------------------------------- R24 shared pins (R7 item 4)
def test_r24_shared_pins_catch_one_changed_byte(capsys):
    spec = importlib.util.spec_from_file_location('_check_pins', LIVE / 'check_pins.py')
    cp = importlib.util.module_from_spec(spec); spec.loader.exec_module(cp)
    assert cp.self_test() == 0, capsys.readouterr().out
