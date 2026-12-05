"""Tests for the Big Bang arena and judge (TALLY-58). Run: python3 -m pytest -q test_arena.py"""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena  # noqa: E402
import judge  # noqa: E402

SRC = 'def cable_rating(i, r):\n    """Ampacity per IEC 60287 at 90 °C."""\n    return i * i * r\n\ndef voltage_drop(x):\n    return x\n'
REC = {'title': 'Cable Rating', 'kind': 'Python module', 'defines': ['cable_rating', 'voltage_drop', '_h'],
       'folder_hierarchy': ['repo', 'cables'], 'ctx': {'readme': ['Cable rating tools for buried cables.'],
                                                       'repo_title': 'Repo'}}
EVID = 'Cable Rating cable_rating voltage_drop ' + SRC


def good():
    return {'title': 'Cable rating', 'synopsis': 'Works out the current a buried cable can carry with '
            '`cable_rating`, following IEC 60287, and estimates the voltage drop along it.',
            'achieves': 'Gives a quick cable rating check for buried cables.'}


def test_good_scores_and_counts_specifics():
    s = judge.score(good(), REC, SRC, EVID)
    assert not s['fail']
    assert 'cable_rating' in s['detail']['quoted']
    assert any('IEC' in t for t in s['detail']['terms'])
    assert s['parts']['cov'] == 4.0          # cable_rating as code, voltage_drop as plain words
    assert s['parts']['brief'] == 2.0


def test_bare_define_list_counts_half():
    o = good()
    o['synopsis'] = 'Defines `cable_rating` and `voltage_drop` for buried cables, with a short check on each.'
    o['achieves'] = 'A quick check for buried cables.'
    s = judge.score(o, REC, SRC, EVID)
    assert s['parts']['cov'] == 2.0 and s['detail']['named_only'] == ['cable_rating', 'voltage_drop']
    assert judge.explained('cable_rating', 'Works out the current with `cable_rating`.')


def test_invented_proper_noun_is_hard_fail():
    o = good()
    o['achieves'] = 'Used by National Grid planners.'
    assert judge.score(o, REC, SRC, EVID)['fail'].startswith('invented')


def test_quoted_identifier_not_in_source_is_hard_fail():
    o = good()
    o['synopsis'] = o['synopsis'].replace('`cable_rating`', '`cable_ratings_v2`')
    assert 'not in source' in judge.score(o, REC, SRC, EVID + ' cable_ratings_v2x')['fail'] or \
        judge.score(o, REC, SRC, EVID)['fail']


def test_malformed_and_empty():
    assert judge.score(None, REC, SRC, EVID)['fail']
    assert judge.score({'title': 'x', 'synopsis': '', 'achieves': ''}, REC, SRC, EVID)['fail']


def test_plainness_penalises_dumps_and_status():
    o = good()
    o['synopsis'] = 'Candidate: defines cableRating, voltageDrop and cable_temp_max for the draft model 20261205.'
    s = judge.score(o, REC, SRC, EVID + ' cableRating voltageDrop cable_temp_max draft model')
    assert not s['fail'] and s['parts']['plain'] < 2


def test_move_rules():
    a = judge.score(good(), REC, SRC, EVID)
    b = dict(a, total=a['total'] - 1, parts=dict(a['parts'], spec=a['parts']['spec'] - 1))
    assert judge.move(a, b)[0] == '1-0'
    assert judge.move(b, a)[0] == '0-1'
    assert judge.move(a, dict(a))[0] == '1/2-1/2'
    f = {'total': 0, 'fail': 'invented: X', 'parts': {}, 'detail': {}}
    assert judge.move(f, a)[0] == '0-1' and judge.move(f, f)[0] == '1/2-1/2'


def test_bt_elo_orders_players():
    games = [{'white': 'a', 'black': 'b', 'moves': [{'result': '1-0'}] * 8 + [{'result': '0-1'}] * 2},
             {'white': 'b', 'black': 'c', 'moves': [{'result': '1-0'}] * 7 + [{'result': '1/2-1/2'}] * 3}]
    e = arena.bt_elo(['a', 'b', 'c'], games)
    assert e['a'] > e['b'] > e['c']


def test_crosstable_points():
    g = [{'white': 'a', 'black': 'b', 'score': '40-20', 'result': '1-0'},
         {'white': 'c', 'black': 'a', 'score': '30-30', 'result': '1/2-1/2'}]
    ct, t = arena.crosstable(['a', 'b', 'c'], g)
    assert ct['a']['b'] == 1 and ct['b']['a'] == 0 and ct['a']['c'] == 0.5
    assert t['a']['points'] == 1.5 and t['a']['won'] == 1 and t['a']['drawn'] == 1


def test_sample_is_seeded_stratified_and_baseline_clean():
    if not os.path.exists(arena.GRAPH):
        return
    c = arena.Corpus()
    s1, s2 = c.sample(7, 24), c.sample(7, 24)
    assert s1 == s2 and len(s1) == 24 and len(set(s1)) == 24
    roles = {c.F[i]['role'] for i in s1}
    assert len(roles) == len({f['role'] for f in c.F})  # 24 >= 12 roles: every role represented
    base = arena.load_players({'baseline'})['baseline']
    for i in s1[:12]:
        rec, src, evt = c.prep(i)
        out, _ = arena.run_player(base, rec, src)
        assert judge.score(out, rec, src, evt)['fail'] == '', c.key(i)
    k = c.key(s1[0])
    assert '@' in k and ':1-' in k


def test_player_error_is_contained():
    bad = types.SimpleNamespace(translate=lambda r, s: 1 / 0)
    out, _ = arena.run_player(bad, {'title': 't'}, '')
    assert out['_error'].startswith('ZeroDivisionError')


def test_backtick_list_is_a_dump():
    o = good()
    o['achieves'] = 'It also defines `cable_rating`, `voltage_drop`, `i` and `r`.'
    s = judge.score(o, REC, SRC, EVID)
    assert any('4+' in f for f in s['detail']['plain_flags']) and s['parts']['plain'] == 2.0
