"""Tests for the Drone View release seal (drone_seal.py, GV1, PROTECT-1). No network, no browser.

The real Drone View page is built with inject.py (as the workflow does), published with drone_fast.py, and then:
every module tag is sealed with the SHA-256 in the manifest; one changed byte in a published generation is named and
stops the deploy; a pointer is refused when unchecked, malformed, naming a generation that does not exist, or pinning
a digest the generation does not have; the preservation record names what changed; STATE is in step with the pointer.

Run: python3 -m pytest -q tools/explore/ci/test_drone_seal.py
"""
from __future__ import annotations

import hashlib, importlib.util, json, re, shutil, subprocess, sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
THEME = REPO / 'tools' / 'explore' / 'theme'


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


df = _load('drone_fast_s', HERE / 'drone_fast.py')
ds = df.seal
inj = _load('inject_s', THEME / 'inject.py')
SHA_A, SHA_B = 'a' * 40, 'b' * 40
G1, G2 = '202612062300-aaaaaaa', '202612062340-bbbbbbb'


def build(tmp: Path, name: str, sha: str, edit=None) -> Path:
    """explore-code/ with the real pilot/ built by inject.py; <edit>(pilot_dir) may change a built file first."""
    ec = tmp / name / 'explore-code'
    ec.mkdir(parents=True)
    (ec / 'index.html').write_text('<!doctype html><title>Explore Code</title>')
    inj.sync_pilot(ec, {})
    bj = ec / 'pilot' / 'build.json'
    bj.write_text(json.dumps({'sha': sha, 'built_utc': '2026-12-06T23:00:00Z'}))
    if edit:
        edit(ec / 'pilot')
    return ec


def check(ec, gen, webkit='pass'):
    raw = (ec / f'pilot-{gen}' / 'manifest.json').read_bytes()
    wk = {'result': webkit, 'utc': '2026-12-06T23:30:00Z'} if webkit != 'waived' else {'result': 'waived', 'by': 'test', 'why': 'no WebKit here'}
    return {'generation': gen, 'manifest_sha256': hashlib.sha256(raw).hexdigest(),
            'chromium_mobile': {'result': 'pass', 'utc': '2026-12-06T23:30:00Z'}, 'webkit': wk}


@pytest.fixture(scope='module')
def one(tmp_path_factory):
    tmp = tmp_path_factory.mktemp('seal')
    ec = build(tmp, 'one', SHA_A)
    df.publish(ec, None, None, SHA_A, '2026-12-06T23:00:00Z')
    return ec


def test_every_core_and_module_tag_is_sealed_with_the_manifest_digest(one):
    g = one / f'pilot-{G1}'
    m = json.loads((g / 'manifest.json').read_text())
    assert m['schema'] == ds.MANIFEST_SCHEMA and m['generation'] == G1 and m['commit'] == SHA_A
    assert [c['file'] for c in m['shell']['core']] == sorted(ds.CORE)
    html = (g / 'index.html').read_text()
    page_mods = re.findall(r'(?:src|href)="(pilot-[a-z0-9]+\.(?:js|css))\?v=', html)
    assert page_mods and [c['file'] for c in m['cartridges'] if c['load'] == 'eager'] == \
        [f for f in page_mods if f not in ds.CORE]
    for c in m['cartridges'] + m['shell']['core']:
        assert hashlib.sha256((g / c['file']).read_bytes()).hexdigest() == c['sha256']
        assert f'integrity="{ds.sri(c["sha256"])}" data-dv-file="{c["file"]}"' in html, c['file']
    assert html.index('data-dv-guard') < html.index('integrity=')   # the guard is in place before the first sealed tag
    assert ds.verify(g) == []
    assert (one / 'pilot' / 'index.html').read_bytes() == (g / 'index.html').read_bytes()   # pilot/ is the live copy


def test_a_generation_is_sealed_once(one):
    with pytest.raises(SystemExit, match='sealed once'):
        ds.seal(one / f'pilot-{G1}', G1)


def test_one_changed_byte_is_named_and_stops_the_deploy(one, tmp_path):
    prev = tmp_path / 'prev'
    shutil.copytree(one, prev)
    f = prev / f'pilot-{G1}' / 'pilot-grid.js'
    f.write_bytes(f.read_bytes() + b' ')
    assert any('pilot-grid.js: SHA-256 mismatch' in p for p in ds.verify(prev / f'pilot-{G1}'))
    (prev / f'pilot-{G1}' / 'extra.js').write_text('1')
    assert any('extra.js: not in the manifest' in p for p in ds.verify(prev / f'pilot-{G1}'))
    with pytest.raises(SystemExit, match='REFUSED'):
        df.publish(build(tmp_path, 'two', SHA_B), prev, None, SHA_B, '2026-12-06T23:40:00Z')


def test_an_unsealed_tag_or_missing_guard_is_refused(one, tmp_path):
    g = tmp_path / f'pilot-{G1}'
    shutil.copytree(one / f'pilot-{G1}', g)
    html = (g / 'index.html').read_text()
    html = re.sub(r' integrity="[^"]+" data-dv-file="pilot-sheet.js"', '', html)
    (g / 'index.html').write_text(html.replace('data-dv-guard', 'data-x'))
    probs = ds.verify(g)
    assert any('pilot-sheet.js is not sealed' in p for p in probs) and any('guard is missing' in p for p in probs)


def test_preservation_record_and_the_pointer_gate(one, tmp_path):
    def edit(p):
        f = p / 'pilot-ticker.js'; f.write_bytes(f.read_bytes() + b'\n/* changed */\n')
    prev = tmp_path / 'p1'; shutil.copytree(one, prev)
    ptr = tmp_path / 'pilot-live.json'
    with pytest.raises(SystemExit, match='no phone-size preview check'):
        ds.move(ptr, G1, str(prev))
    ds.move(ptr, G1, str(prev), check(prev, G1, webkit='waived'))
    p = json.loads(ptr.read_text())
    assert p['schema'] == ds.POINTER_SCHEMA and p['previous_generation'] is None and 'pilot-ticker.js' in p['cartridges']
    two = build(tmp_path, 'two', SHA_B, edit)
    r = df.publish(two, prev, ptr, SHA_B, '2026-12-06T23:40:00Z')
    assert r['live'] == G1 and r['new'] == G2   # the new build is a preview; pilot/ still serves G1
    assert (two / 'pilot' / 'index.html').read_bytes() == (two / f'pilot-{G1}' / 'index.html').read_bytes()
    ch = json.loads((two / f'pilot-{G2}' / 'manifest.json').read_text())['changes']
    assert ch['inherits'] == G1 and ch['changed'] == ['pilot-ticker.js'] and not ch['shell_changed'] and not ch['removed']
    assert 'pilot-grid.js' in ch['inherited']
    # go live with G2, then roll back: each rewrites only the pointer
    ds.move(ptr, G2, str(two), check(two, G2))
    assert ds.gate(ptr, two) == []
    p = json.loads(ptr.read_text()); assert (p['generation'], p['previous_generation']) == (G2, G1)
    ds.move(ptr, None, str(two))
    p = json.loads(ptr.read_text()); assert (p['generation'], p['previous_generation']) == (G1, G2)
    # a pointer that pins a digest the generation does not have, or names one never published, is refused
    bad = dict(p); bad['cartridges'] = dict(p['cartridges']); bad['cartridges']['pilot-grid.js'] = {'sha256': '0' * 64, 'load': 'eager'}
    q = tmp_path / 'bad.json'; q.write_text(json.dumps(bad))
    assert any('cartridges differs' in x for x in ds.gate(q, two))
    bad = dict(p, generation='209912312359-ccccccc'); bad['checks'] = dict(p['checks'], **{'209912312359-ccccccc': p['checks'][G1]})
    q.write_text(json.dumps(bad))
    assert any('never published' in x for x in ds.gate(q, two))
    bad = dict(p); bad['checks'] = {G1: dict(p['checks'][G1], webkit={'result': 'fail'})}
    q.write_text(json.dumps(bad))
    assert any('webkit result' in x for x in ds.gate(q))
    # audit: what each generation is for
    rows = {r['generation']: r['class'] for r in ds.audit(two, p)}
    assert rows == {G1: 'LIVE', G2: 'ROLLBACK'}
    # STATE follows the pointer alone
    md = ds.state_md(p)
    assert f'Live generation: `{G1}`' in md and f'Previous generation (rollback target): `{G2}`' in md and 'pilot-ticker.js' in md


def test_committed_state_and_pointer_are_in_step():
    ptr = REPO / ds.POINTER_REL
    p = ds.read_pointer(ptr) if ptr.is_file() else None
    if p is not None:
        assert ds.pointer_problems(p) == []
    assert (REPO / ds.STATE_REL).read_text(encoding='utf-8') == ds.state_md(p), 'run: python3 tools/explore/ci/drone_seal.py state --write'
