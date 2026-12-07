"""A shell change is an event (SHELL-1 c; owner addendum 65). No network, no browser.

The shell is the page and the core (index.html, pilot.js, pilot.css, gridnav-core.js; its id is in each generation's
manifest). Moving the pointer to a generation whose shell id differs from the live one is refused unless a "shell
change" record names the change, the reason and the ruling; a cartridge change stays routine; a rollback to the shell
that was live just before records itself; a hand-edited pointer that drops the record is refused by the gate, also at
deploy time, where the previous generation's own manifest decides what the old shell was.

Run: python3 -m pytest -q tools/explore/ci/test_drone_shell_gate.py
"""
from __future__ import annotations

import hashlib, importlib.util, json
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
THEME = REPO / 'tools' / 'explore' / 'theme'


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


df = _load('drone_fast_sg', HERE / 'drone_fast.py')
ds = df.seal
inj = _load('inject_sg', THEME / 'inject.py')
SHA = {k: k * 40 for k in 'abcd'}
G = {'a': '202612070100-aaaaaaa', 'b': '202612070110-bbbbbbb', 'c': '202612070120-ccccccc'}
WHEN = {'a': '2026-12-07T01:00:00Z', 'b': '2026-12-07T01:10:00Z', 'c': '2026-12-07T01:20:00Z'}


def build(tmp: Path, k: str, edit=None) -> Path:
    ec = tmp / k / 'explore-code'
    ec.mkdir(parents=True)
    (ec / 'index.html').write_text('<!doctype html><title>Explore Code</title>')
    inj.sync_pilot(ec, {})
    (ec / 'pilot' / 'build.json').write_text(json.dumps({'sha': SHA[k], 'built_utc': WHEN[k]}))
    if edit:
        edit(ec / 'pilot')
    return ec


def check(ec: Path, gen: str) -> dict:
    raw = (ec / f'pilot-{gen}' / 'manifest.json').read_bytes()
    ok = {'result': 'pass', 'utc': '2026-12-07T01:30:00Z'}
    return {'generation': gen, 'manifest_sha256': hashlib.sha256(raw).hexdigest(), 'chromium_mobile': ok, 'webkit': ok}


def shell_edit(pilot: Path):      # one byte more in the core: a new shell id
    f = pilot / 'pilot.js'; f.write_text(f.read_text(encoding='utf-8') + '\n', encoding='utf-8')


def cartridge_edit(pilot: Path):  # a cartridge changes, the shell does not
    f = pilot / 'pilot-ticker.js'; f.write_text(f.read_text(encoding='utf-8') + '\n', encoding='utf-8')


@pytest.fixture
def world(tmp_path):
    """G[a] live by the pointer; G[b] (shell changed) and G[c] (only a cartridge changed) published as previews."""
    ptr = tmp_path / 'pilot-live.json'
    a = build(tmp_path, 'a'); df.publish(a, None, None, SHA['a'], WHEN['a'])
    ds.move(ptr, G['a'], str(a), check(a, G['a']))
    b = build(tmp_path, 'b', shell_edit); df.publish(b, a, ptr, SHA['b'], WHEN['b'])
    c = build(tmp_path, 'c', cartridge_edit); df.publish(c, b, ptr, SHA['c'], WHEN['c'])
    return ptr, c


def shell_of(ec: Path, k: str) -> str:
    return json.loads((ec / f'pilot-{G[k]}' / 'manifest.json').read_text())['shell']['id']


def test_the_fixture_changes_the_shell_only_where_meant(world):
    ptr, site = world
    assert shell_of(site, 'b') != shell_of(site, 'a') and shell_of(site, 'c') == shell_of(site, 'a')


def test_a_changed_shell_without_a_record_is_refused(world):
    ptr, site = world
    with pytest.raises(SystemExit, match='changes the shell'):
        ds.move(ptr, G['b'], str(site), check(site, G['b']))
    assert json.loads(ptr.read_text())['generation'] == G['a']   # the pointer did not move


def test_a_cartridge_change_stays_routine(world):
    ptr, site = world
    p = ds.move(ptr, G['c'], str(site), check(site, G['c']))
    assert p['generation'] == G['c'] and p['shell_change'] is None and ds.gate(ptr, site) == []


def test_a_recorded_shell_change_goes_live_and_rolls_back(world):
    ptr, site = world
    p = ds.move(ptr, G['b'], str(site), check(site, G['b']), 'the isolation boundary (SHELL-1 a)', 'coordinator', 'night ruling 01:50Z')
    sc = p['shell_change']
    assert sc == {'from': shell_of(site, 'a'), 'to': shell_of(site, 'b'), 'kind': 'change', 'reason': 'the isolation boundary (SHELL-1 a)',
                  'ruling': {'by': 'coordinator', 'note': 'night ruling 01:50Z'}}
    assert ds.gate(ptr, site) == []
    st = ds.state_md(json.loads(ptr.read_text()))
    assert '- Shell change: ' in st and 'ruling by coordinator' in st
    r = ds.move(ptr, None, str(site))   # rollback: back to the shell that was live just before, recorded by itself
    assert r['generation'] == G['a'] and r['shell_change']['kind'] == 'rollback' and ds.gate(ptr, site) == []


def test_a_record_needs_a_reason_and_a_ruling(world):
    ptr, site = world
    for reason, by in (('', 'owner'), ('why', ''), (None, None)):
        with pytest.raises(SystemExit, match='changes the shell'):
            ds.move(ptr, G['b'], str(site), check(site, G['b']), reason, by)


def test_a_hand_edited_pointer_without_the_record_is_refused(world):
    ptr, site = world
    ds.move(ptr, G['b'], str(site), check(site, G['b']), 'the isolation boundary', 'owner')
    p = json.loads(ptr.read_text())
    p['shell_change'] = None
    ptr.write_text(json.dumps(p))
    assert any('shell changed' in x for x in ds.gate(ptr))          # the pointer alone
    p['previous_shell'] = None                                          # and with the old shell id dropped as well:
    ptr.write_text(json.dumps(p))
    # (the pointer alone can no longer tell; the deploy gate reads the site)
    assert any('shell changed' in x for x in ds.gate(ptr, site))    # the previous generation's own manifest decides


# ---- pointers written before this rule (SHELL-2, on Drone View 5). Drone View 5's pointer is made on main by the drone_seal.py
# without this package, and Drone View 5 changes the shell (pilot.js), so the live pointer this package meets carries neither
# previous_shell nor shell_change. The deploy that lands the package must not stop on it, and the way back from it must work.
def made_before_the_rule(ptr: Path, site: Path) -> None:
    ds.move(ptr, G['b'], str(site), check(site, G['b']), 'the move', 'coordinator')
    p = json.loads(ptr.read_text())
    del p['previous_shell'], p['shell_change']           # what drone_seal.py wrote before SHELL-1 c
    ptr.write_text(json.dumps(p))


def test_a_pointer_made_before_the_rule_still_deploys(world):
    ptr, site = world
    made_before_the_rule(ptr, site)
    assert ds.gate(ptr, site) == []


def test_a_pointer_made_before_the_rule_rolls_back_without_a_ruling(world):
    ptr, site = world
    made_before_the_rule(ptr, site)
    r = ds.move(ptr, None, str(site))
    assert r['generation'] == G['a'] and r['shell_change']['kind'] == 'rollback' and ds.gate(ptr, site) == []


def test_the_first_move_under_the_rule_needs_the_record(world):
    ptr, site = world
    made_before_the_rule(ptr, site)                      # live: G[b]; G[c] has G[a]'s shell, so going there changes the shell
    with pytest.raises(SystemExit, match='changes the shell'):
        ds.move(ptr, G['c'], str(site), check(site, G['c']))
    p = ds.move(ptr, G['c'], str(site), check(site, G['c']), 'back to the earlier shell', 'owner')
    assert p['shell_change']['from'] == shell_of(site, 'b') and p['previous_shell'] == shell_of(site, 'b') and ds.gate(ptr, site) == []
