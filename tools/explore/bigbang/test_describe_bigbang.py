"""Tests for describe_bigbang.py (TALLY-58). Run: python3 -m pytest -q test_describe_bigbang.py"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import describe_bigbang as D  # noqa: E402
import judge  # noqa: E402

SRC = ('"""Rates buried cables per IEC 60287."""\nimport argparse\ndef compute_rating(i):\n    return i\n'
       'def segDist(a):\n    return a\np = argparse.ArgumentParser()\np.add_argument("--cable")\n'
       'open("ratings.json", "w")\n# 33 kV and 33 kV feeders\n')
EV = {'title': 'cable_rate', 'kind': 'Python CLI', 'path': 'tools/cable_rate.py', 'repo_title': 'Cable Tools',
      'defines': ['compute_rating', 'segDist', '_x'], 'comment': 'Rates buried cables per IEC 60287.',
      'readme': ['Cable Tools rate buried cables.']}


def out():
    return D.describe_bigbang(EV, SRC, {'ctx': {}})


def test_verb_clause_and_helper():
    assert D._verb_clause('compute_rating') == 'computes rating (`compute_rating`)'
    assert D._verb_clause('kernel') == '' and D.helper_clause('segDist') == 'the seg dist helper (`segDist`)'


def test_specifics_use_source_spelling():
    assert 'IEC 60287' in D.specifics(SRC)
    assert D.specifics('h = hashlib.sha256(b)') == ['sha256']
    assert D.units_with_numbers(SRC) == ['33 kV']


def test_io_facts():
    f = D.io_facts(SRC)
    assert f['writes'] == ['ratings.json'] and f['flags'] == ['--cable']


def test_output_is_honest_and_scored_well():
    o = out()
    text = o['synopsis'] + ' ' + o['achieves']
    assert all(q in SRC for q in re.findall(r'`([^`]+)`', text))
    evt = ' '.join(str(v) for v in EV.values()) + SRC
    s = judge.score(o, {'defines': EV['defines'], 'ctx': {'readme': EV['readme']}}, SRC, evt)
    assert not s['fail'], s
    assert 12 <= len(o['synopsis'].split()) <= 40
    assert s['parts']['cov'] == 4.0 and 'compute_rating' in s['detail']['covered']


def test_guard_drops_invented_sentence():
    o = D._guard({'title': 't', 'synopsis': 'A tool. Used by National Grid.', 'achieves': ''}, EV, SRC, {})
    assert 'National' not in o['synopsis'] and o['synopsis'] == 'A tool.'


def test_deterministic():
    assert out() == out()
