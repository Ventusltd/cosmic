"""Tests for the fast Drone View release (drone_fast.py, IG6). No network, no browser.

Run: python3 -m pytest -q tools/explore/ci/test_drone_fast.py
"""
from __future__ import annotations

import hashlib, importlib.util, json, shutil, subprocess, sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
THEME = REPO / 'tools' / 'explore' / 'theme'
spec = importlib.util.spec_from_file_location('drone_fast', HERE / 'drone_fast.py')
df = importlib.util.module_from_spec(spec); spec.loader.exec_module(df)
SHA_A, SHA_B = 'a' * 40, 'b' * 40
INJECT = (THEME / 'inject.py').read_text(encoding='utf-8')


def git(repo, *a):
    return subprocess.run(['git', '-C', str(repo), *a], check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / 'r'
    (r / 'tools/explore/theme').mkdir(parents=True)
    git(tmp_path, 'init', '-q', str(r))
    git(r, 'config', 'user.email', 't@t'); git(r, 'config', 'user.name', 't')
    (r / 'tools/explore/theme/pilot.js').write_text('1\n')
    (r / 'tools/explore/theme/inject.py').write_text(INJECT)
    (r / 'README.md').write_text('x\n')
    git(r, 'add', '-A'); git(r, 'commit', '-qm', 'base')
    return r


def commit(r, files):
    for p, t in files.items():
        f = r / p
        if t is None:
            f.unlink()
        else:
            f.parent.mkdir(parents=True, exist_ok=True); f.write_text(t)
    git(r, 'add', '-A'); git(r, 'commit', '-qm', 'c')
    return git(r, 'rev-parse', 'HEAD')


# ------------------------------------------------------------------ classify
def test_drone_view_only_is_fast(repo):
    base = git(repo, 'rev-parse', 'HEAD')
    head = commit(repo, {'tools/explore/theme/pilot.js': '2\n', 'tools/explore/theme/pilot-new.css': 'a{}\n',
                         'tools/explore/theme/test_pilot_new.py': 'pass\n'})
    r = df.classify(repo, base, head)
    assert r['mode'] == 'fast', r
    assert r['changed'] == ['tools/explore/theme/pilot-new.css', 'tools/explore/theme/pilot.js', 'tools/explore/theme/test_pilot_new.py']


def test_any_other_change_since_the_last_full_build_is_full(repo):
    base = git(repo, 'rev-parse', 'HEAD')
    commit(repo, {'README.md': 'y\n'})                      # an earlier push whose full build never ran
    head = commit(repo, {'tools/explore/theme/pilot.js': '3\n'})
    r = df.classify(repo, base, head)
    assert r['mode'] == 'full' and 'README.md' in r['reason']


def test_deleting_a_drone_view_file_is_fast(repo):
    base = git(repo, 'rev-parse', 'HEAD')
    head = commit(repo, {'tools/explore/theme/pilot.js': None})
    assert df.classify(repo, base, head)['mode'] == 'fast'


def test_shared_theme_files_are_full(repo):
    base = git(repo, 'rev-parse', 'HEAD')
    for name in ('play.js', 'gridnav-core.js', 'PILOT-200-BRIEF.md', 'sub/pilot.js'):
        head = commit(repo, {f'tools/explore/theme/{name}': 'z\n'})
        assert df.classify(repo, base, head)['mode'] == 'full', name


def test_inject_pilot_part_is_fast_and_the_rest_is_full(repo):
    base = git(repo, 'rev-parse', 'HEAD')
    new = INJECT.replace("PILOT_MODULE_ORDER = (", "PILOT_MODULE_ORDER = ('zzz', ", 1)
    assert new != INJECT
    head = commit(repo, {'tools/explore/theme/inject.py': new + '\n# a comment\n'})
    assert df.classify(repo, base, head)['mode'] == 'fast'
    head = commit(repo, {'tools/explore/theme/inject.py': new.replace("IDE_GLOB = re.compile(r'^s/", "IDE_GLOB = re.compile(r'^t/", 1)})
    r = df.classify(repo, base, head)
    assert r['mode'] == 'full' and 'outside its Drone View part' in r['reason']


def test_no_base_or_not_an_ancestor_is_full(repo, tmp_path):
    head = git(repo, 'rev-parse', 'HEAD')
    assert df.classify(repo, '', head)['mode'] == 'full'
    git(repo, 'checkout', '-q', '-b', 'side', 'HEAD')
    side = commit(repo, {'tools/explore/theme/pilot.js': 'side\n'})
    git(repo, 'checkout', '-q', '-')
    main = commit(repo, {'tools/explore/theme/pilot.js': 'main\n'})
    r = df.classify(repo, side, main)
    assert r['mode'] == 'full' and 'not an ancestor' in r['reason']
    assert df.classify(repo, 'c' * 40, main)['mode'] == 'full'


def test_no_change_is_fast(repo):
    head = git(repo, 'rev-parse', 'HEAD')
    r = df.classify(repo, head, head)
    assert r['mode'] == 'fast' and r['changed'] == []


# ------------------------------------------------------------------ assemble and stamp against a full-path build
def _mini_site(root: Path) -> Path:
    ec = root / 'explore-code'
    (ec / 's').mkdir(parents=True)
    (ec / 'index.html').write_text('<!DOCTYPE html><html><head><meta charset="utf-8"><title>EC</title></head><body>hub</body></html>')
    (ec / 's' / '1.html').write_text('<!DOCTYPE html><html><head><title>1</title></head><body>s1</body></html>')
    (ec / 'build_graph.json').write_text(json.dumps({'cut': '2026-12-06T20:01Z', 'roles': [], 'topics': [], 'sections': [], 'files': []}))
    (ec / 'pilot').mkdir()
    (ec / 'pilot' / 'stale-module.js').write_text('old')       # a module the new commit no longer ships
    (root / 'old-root-file.txt').write_text('gone from the repo')
    (root / 'robots.txt').write_text('User-agent: *\n')
    (root / '.nojekyll').write_text('')
    return root


def _tree(p: Path) -> dict[str, str]:
    return {f.relative_to(p).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(p.rglob('*')) if f.is_file()}


@pytest.fixture
def sites(tmp_path, monkeypatch):
    monkeypatch.setenv('PILOT_BUILD_SHA', SHA_B)
    monkeypatch.setenv('PILOT_BUILT_UTC', '2026-12-06T23:00:00Z')
    full = _mini_site(tmp_path / 'full')
    sys.path.insert(0, str(THEME))
    inj = df._load_inject(REPO)
    shutil.rmtree(full / 'explore-code' / 'pilot')
    inj.run(full / 'explore-code', quiet=True)                   # what a full build's inject step makes of this commit
    base = _mini_site(tmp_path / 'base')
    inj.run(base / 'explore-code', quiet=True)                   # the last full build (estate)
    (base / 'explore-code' / 'pilot' / 'stale-module.js').write_text('old')
    df.write_estate(base / 'explore-code', SHA_A, '2026-12-06T20:01:27Z', '111')
    return full, base


def test_assemble_rebuilds_only_drone_view(sites, tmp_path):
    full, base = sites
    before = _tree(base / 'explore-code')
    cosmic = tmp_path / 'cosmic'
    (cosmic / 'tools/explore').mkdir(parents=True)
    shutil.copytree(THEME, cosmic / 'tools/explore/theme', ignore=shutil.ignore_patterns('__pycache__'))
    (cosmic / 'index.html').write_text('cosmic home')
    (cosmic / '.github').mkdir(); (cosmic / '.github' / 'x.yml').write_text('x')
    df.assemble(base, cosmic)
    after = _tree(base / 'explore-code')
    # every estate file outside pilot/ and drone/ is byte for byte the same
    for k, v in before.items():
        if not k.startswith(('pilot/', 'drone/')):
            assert after.get(k) == v, k
    assert {k for k in after if not k.startswith(('pilot/', 'drone/'))} == {k for k in before if not k.startswith(('pilot/', 'drone/'))}
    # pilot/ and drone/ equal what the full path makes from the same commit (the stale module is gone)
    want = {k: v for k, v in _tree(full / 'explore-code').items() if k.startswith(('pilot/', 'drone/'))}
    got = {k: v for k, v in after.items() if k.startswith(('pilot/', 'drone/'))}
    assert got == want
    assert 'pilot/stale-module.js' not in got
    # the root copy is this repository now (no .github), with the full build's robots.txt and .nojekyll kept
    assert (base / 'index.html').read_text() == 'cosmic home'
    assert not (base / 'old-root-file.txt').exists() and not (base / '.github').exists()
    assert (base / 'robots.txt').is_file() and (base / '.nojekyll').is_file()
    assert (base / 'tools/explore/theme/pilot.js').read_bytes() == (THEME / 'pilot.js').read_bytes()


def test_stamp_names_both_identities_and_never_claims_consistency(sites, tmp_path):
    _, base = sites
    ec = base / 'explore-code'
    b = df.stamp(ec, 'drone-view-fast', SHA_B, '2026-12-06T23:00:00Z', '222', ['tools/explore/theme/pilot.js'])
    bj = json.loads((ec / 'pilot' / 'build.json').read_text())
    assert bj == b
    assert bj['sha'] == SHA_B and bj['estate']['sha'] == SHA_A and bj['estate']['run'] == '111'
    assert bj['estate']['cut'] == '2026-12-06T20:01Z'
    assert bj['consistent_with_estate'] is False and bj['changed_since_estate'] == ['tools/explore/theme/pilot.js']
    assert bj['release'] == {'mode': 'drone-view-fast', 'run': '222'}
    page = (ec / 'pilot' / 'index.html').read_text()
    assert page.count('name="pilot-estate"') == 1 and f'content="{SHA_A}"' in page and 'data-consistent="false"' in page
    assert page.index('name="pilot-build"') < page.index('name="pilot-estate"') < page.index('</head>')
    first = _tree(ec / 'pilot')
    df.stamp(ec, 'drone-view-fast', SHA_B, '2026-12-06T23:00:00Z', '222', ['tools/explore/theme/pilot.js'])
    assert _tree(ec / 'pilot') == first                        # a re-run is byte-identical
    full = df.stamp(ec, 'full', SHA_A, '2026-12-06T20:01:27Z', '111', [])
    assert full['consistent_with_estate'] is True and full['changed_since_estate'] == []
    assert 'data-consistent="true"' in (ec / 'pilot' / 'index.html').read_text()


def test_assemble_refuses_a_base_without_an_estate_identity(sites, tmp_path):
    full, _ = sites
    with pytest.raises(SystemExit):
        df.assemble(full, REPO)


# ------------------------------------------------------------------ generations (PROTECT-1)
def _ec(tmp: Path, name: str, body: str, sha: str) -> Path:
    ec = tmp / name / 'explore-code'
    (ec / 'pilot').mkdir(parents=True)
    (ec / 'pilot' / 'index.html').write_text(body)
    (ec / 'pilot' / 'build.json').write_text(json.dumps({'sha': sha, 'release': {'mode': 'drone-view-fast', 'run': '1'},
                                                         'estate': {'sha': SHA_A}}))
    return ec


def test_each_release_is_a_new_generation_and_earlier_ones_are_carried_unchanged(tmp_path):
    one = _ec(tmp_path, 'one', 'v1', SHA_A)
    r1 = df.publish(one, None, None, SHA_A, '2026-12-06T23:00:00Z')
    assert r1['created'] and r1['live'] == '202612062300-aaaaaaa' and r1['chain'].startswith('started')
    two = _ec(tmp_path, 'two', 'v2', SHA_B)
    r2 = df.publish(two, one, None, SHA_B, '2026-12-06T23:40:00Z')
    assert r2['live'] == '202612062340-bbbbbbb' and r2['count'] == 2 and r2['chain'] == 'continued'
    assert (two / 'pilot-202612062300-aaaaaaa' / 'index.html').read_text().endswith('v1')   # sealed (GV1): guard + body
    assert (two / 'pilot' / 'index.html').read_text().endswith('v2')
    assert (two / 'pilot' / 'index.html').read_bytes() == (two / 'pilot-202612062340-bbbbbbb' / 'index.html').read_bytes()
    idx = json.loads((two / 'pilot-generations.json').read_text())
    assert [g['id'] for g in idx['generations']] == ['202612062300-aaaaaaa', '202612062340-bbbbbbb'] and idx['preview'] is None
    # the same commit again (a nightly full build) makes no new generation
    three = _ec(tmp_path, 'three', 'v2', SHA_B)
    r3 = df.publish(three, two, None, SHA_B, '2026-12-07T03:41:00Z')
    assert not r3['created'] and r3['count'] == 2


def _check(ec, gen):
    """A preview-check record as drone_preview.py writes it (here: stated, not run)."""
    raw = (ec / f'pilot-{gen}' / 'manifest.json').read_bytes()
    ok = {'result': 'pass', 'utc': '2026-12-06T23:30:00Z'}
    return {'generation': gen, 'manifest_sha256': hashlib.sha256(raw).hexdigest(), 'chromium_mobile': ok, 'webkit': ok}


def test_pointer_keeps_live_and_makes_the_new_build_a_preview_and_rolls_back(tmp_path):
    one = _ec(tmp_path, 'one', 'v1', SHA_A)
    df.publish(one, None, None, SHA_A, '2026-12-06T23:00:00Z')
    ptr = tmp_path / 'pilot-live.json'
    df.seal.move(ptr, '202612062300-aaaaaaa', str(one), _check(one, '202612062300-aaaaaaa'))
    two = _ec(tmp_path, 'two', 'v2', SHA_B)
    r = df.publish(two, one, ptr, SHA_B, '2026-12-06T23:40:00Z')
    assert r['live'] == '202612062300-aaaaaaa' and (two / 'pilot' / 'index.html').read_text().endswith('v1')
    assert (two / 'pilot-202612062340-bbbbbbb' / 'index.html').read_text().endswith('v2')
    assert json.loads((two / 'pilot-generations.json').read_text())['preview'] == '202612062340-bbbbbbb'
    # going live needs the preview check of the new generation; rolling back is the pointer's previous generation
    with pytest.raises(SystemExit, match='no phone-size preview check'):
        df.seal.move(ptr, '202612062340-bbbbbbb', str(two))
    df.seal.move(ptr, '202612062340-bbbbbbb', str(two), _check(two, '202612062340-bbbbbbb'))
    three = _ec(tmp_path, 'three', 'v2', SHA_B)
    assert df.publish(three, two, ptr, SHA_B, '2026-12-06T23:45:00Z')['live'] == '202612062340-bbbbbbb'
    df.seal.move(ptr, None, str(three))
    assert json.loads(ptr.read_text())['generation'] == '202612062300-aaaaaaa'
    four = _ec(tmp_path, 'four', 'v2', SHA_B)
    df.publish(four, three, ptr, SHA_B, '2026-12-06T23:50:00Z')
    assert (four / 'pilot' / 'index.html').read_text().endswith('v1')
    p = json.loads(ptr.read_text()); p['generation'] = '209912312359-ccccccc'; ptr.write_text(json.dumps(p))
    with pytest.raises(SystemExit, match='REFUSED'):
        df.publish(_ec(tmp_path, 'five', 'v3', 'c' * 40), four, ptr, 'c' * 40, '2026-12-06T23:55:00Z')


def test_an_edited_or_missing_generation_stops_the_deploy(tmp_path):
    one = _ec(tmp_path, 'one', 'v1', SHA_A)
    df.publish(one, None, None, SHA_A, '2026-12-06T23:00:00Z')
    (one / 'pilot-202612062300-aaaaaaa' / 'index.html').write_text('edited in place')
    with pytest.raises(SystemExit, match='edited after it was published'):
        df.publish(_ec(tmp_path, 'two', 'v2', SHA_B), one, None, SHA_B, '2026-12-06T23:40:00Z')
    shutil.rmtree(one / 'pilot-202612062300-aaaaaaa')
    with pytest.raises(SystemExit, match='missing'):
        df.publish(_ec(tmp_path, 'three', 'v2', SHA_B), one, None, SHA_B, '2026-12-06T23:40:00Z')
