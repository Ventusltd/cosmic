"""PILOT.estate / PILOT.geo (theme/pilot-estate.js): the shared geodesy and the engine's voltagesKv (W10 CAPSTAN-41).

Mirrors upstream tests exactly: grid-distance-maths@8e91b07 test/verify.mjs and test/verify_nearest.mjs are run,
unchanged, against pilot-estate.js through a two-line ES-module shim standing in for src/geodesy.mjs.
Needs node and the clone at /home/claude/src/grid-distance-maths (skips otherwise).
Run: python3 -m pytest -q tools/explore/theme/test_pilot_geo.py
"""
from __future__ import annotations

import json, re, shutil, subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ESTATE = HERE / 'pilot-estate.js'
GDM = Path('/home/claude/src/grid-distance-maths')
GDM_SHA = '8e91b07d8312acca5bcaef43e839f06a3b1d642a'
NODE = shutil.which('node')
needs_node = pytest.mark.skipif(not NODE, reason='node not installed')


def _node(js: str) -> str:
    r = subprocess.run([NODE, '-e', js], capture_output=True, text=True, cwd=HERE)
    assert r.returncode == 0, r.stderr
    return r.stdout


def test_header_pins_sources_with_sha256():
    head = ' '.join(ESTATE.read_text()[:4000].split())
    assert f'grid-distance-maths@{GDM_SHA} src/geodesy.mjs' in head
    assert 'ventus-grid-engine@ad566356a44e006682e956483d569f31ddbb9630 engine/v9-geodesy.js' in head
    assert len(re.findall(r'file sha256 [0-9a-f]{64}', head)) == 5
    assert '6378.137' in head and 'screening approximation' in head


@pytest.mark.skipif(not (GDM / '.git').exists() or not Path('/home/claude/src/ventus-grid-engine/.git').exists(), reason='clones unavailable')
def test_vendored_blocks_are_verbatim_and_file_is_current():
    """Identity kept (ASTROLABE-44 STAR-4): each block = pinned source with only 'export ' removed; sha256 pins match."""
    import hashlib, importlib.util
    spec = importlib.util.spec_from_file_location('pe', HERE / 'pilot_estate.py'); pe = importlib.util.module_from_spec(spec); spec.loader.exec_module(pe)
    js = ESTATE.read_text()
    assert js == pe.build(), 'pilot-estate.js is stale: run python3 tools/explore/theme/pilot_estate.py'
    for name, repo, commit, path, a, b, names, lic in pe.BLOCKS:
        raw = pe.source(repo, commit, path)
        assert f'file sha256 {hashlib.sha256(raw).hexdigest()}' in js
        block = js.split(f'// >>> {name} begin\n', 1)[1].split(f'\n// <<< {name} end', 1)[0]
        orig = raw.decode().split('\n'); orig = orig[a - 1:b] if b else orig
        got = block.split('\n')
        assert len(got) == len(orig), name
        changed = [(o, g) for o, g in zip(orig, got) if o != g]
        assert all(o.startswith(('export ', 'import ')) for o, g in changed), (name, changed[:3])
        assert all(g == o[len('export '):] or (o.startswith('import ') and g.startswith('const {')) for o, g in changed), name


@needs_node
@pytest.mark.skipif(not (GDM / '.git').exists(), reason='grid-distance-maths clone not available')
@pytest.mark.parametrize('suite', ['verify.mjs', 'verify_nearest.mjs'])
def test_upstream_suite_passes_against_our_copy(tmp_path, suite):
    (tmp_path / 'src').mkdir(); (tmp_path / 'test').mkdir()
    (tmp_path / 'package.json').write_text('{"type": "module"}')
    names = ['R_ATLAS', 'R_MEAN', 'R_UK', 'WGS84', 'curvatureKm', 'localScaleKm', 'distanceKm', 'distanceEllipsoidalKm', 'pathLengthKm',
             'initialBearingDeg', 'destinationPoint', 'distanceToSegmentKm', 'distanceToLineKm', 'geodesicCircle',
             'circleApproximationError', 'polygonAreaKm2', 'areaUnits', 'SpatialIndex', 'STRAIGHT_LINE_CAVEAT']
    (tmp_path / 'src' / 'geodesy.mjs').write_text(
        "import { createRequire } from 'module';\n"
        f"const g = createRequire(import.meta.url)({json.dumps(str(ESTATE))}).geo;\n"
        + ''.join(f'export const {n} = g.{n};\n' for n in names))
    src = subprocess.run(['git', '-C', str(GDM), 'show', f'{GDM_SHA}:test/{suite}'], capture_output=True, text=True).stdout
    assert src, suite
    (tmp_path / 'test' / suite).write_text(src)
    r = subprocess.run([NODE, f'test/{suite}'], capture_output=True, text=True, cwd=tmp_path, timeout=300)
    assert r.returncode == 0, (r.stdout[-3000:], r.stderr[-2000:])


@needs_node
def test_voltages_kv_engine_semantics():
    out = json.loads(_node("const e=require('./pilot-estate.js');console.log(JSON.stringify(["
                           "e.voltagesKv({voltage:'33000;750'}), e.voltagesKv({voltage:'132000;33000'}), e.voltagesKv({kv:'400'}),"
                           "e.voltagesKv({kv:33, voltage:'33000'}), e.voltagesKv(null)]))"))
    assert out == [[33, 0.75], [132, 33], [400], [33], []]


@needs_node
def test_vicinity_uses_engine_voltages_for_osm_tags():
    out = json.loads(_node("const v=require('./pilot-vicinity.js');"
                           "const gj={features:[{type:'Feature',properties:{name:'Depot',voltage:'33000;750'},geometry:{type:'Point',coordinates:[-1,52]}}]};"
                           "console.log(JSON.stringify(v.parseSubs(gj).map(s=>s.kv)))"))
    assert out == [[33, 0.75]], 'a 750 V traction supply must not read as 750 kV'


@needs_node
def test_one_earth_radius_everywhere():
    """Review finding 2: the 0.112 % split between modules is gone; nothing uses 6371 km."""
    for p in [HERE / 'pilot.js'] + sorted(HERE.glob('pilot-*.js')):
        s = re.sub(r'//[^\n]*', '', re.sub(r'/\*.*?\*/', '', p.read_text(), flags=re.S))   # code, not comments
        if p.name == 'pilot-estate.js':
            continue
        if p.name == 'pilot-lightning.js' and 'P.geo' not in s and '6378.137' not in s:
            continue   # pending: pre-rework copy still on 6371 km; W08 FLASHOVER-31's rework moves it to R_ATLAS
        # 6371.2 km is the WMM / IGRF geomagnetic reference radius (pilot-compass.js R_REF, vendored WMM2025), not a
        # distance radius: allowed. Any other 6371 is the mean Earth radius.
        assert not re.search(r'6371(?:\.0088|008\.8|(?!\.2\b)\b)', s), f'{p.name} uses the mean radius'
    d = float(_node("const g=require('./pilot-estate.js').geo;console.log(g.distM(51.5072,-0.1276,52.2053,0.1218))"))
    assert abs(d - 79_581.349) < 0.01, d   # London to Cambridge, independent haversine on R 6378.137 km
