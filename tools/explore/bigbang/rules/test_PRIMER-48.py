"""Tests for PRIMER-48 (plain learner). Run: python3 -m pytest bigbang/rules/test_PRIMER-48.py -q"""
import importlib.util
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location('primer48', os.path.join(HERE, 'PRIMER-48.py'))
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)

SRC = '''// Cable helpers
function computeLayout(a) { return a; }
function getInputs() { return byId('x'); }
function byId(id) { return document.getElementById(id); }
function osgb_to_wgs84(e, n) { return [e, n]; }
const rating = "33kV feeder, 33kV cable, 20 MW";
'''


def _rec(**kw):
    r = {'repo': 'cable-trench-or-drill', 'path': 'tools/cable-geometry-visualiser/calculations.js',
         'title': 'Calculations', 'kind': 'script', 'role': 'render',
         'defines': ['computeLayout', 'getInputs', 'byId', 'osgb_to_wgs84'],
         'folder_hierarchy': ['cable-trench-or-drill', 'tools', 'cable-geometry-visualiser'],
         'ctx': {'readme': ['Owner of the standalone Cable Geometry Visualiser and future civil-route assessment '
                            'cartridges.'], 'repo_title': 'Cable Trench or Drill',
                 'dependents': ['Solar BESS Topology V7 — Cable Geometry Visualiser Page'], 'imports': [],
                 'evidence': {}}}
    r.update(kw)
    r['ctx']['evidence'] = {'title': r['title'], 'kind': r['kind'], 'role': r['role'], 'repo': r['repo'],
                            'path': r['path'], 'defines': r['defines'], 'comment': '// Cable helpers',
                            'readme': r['ctx']['readme'],
                            'dependents': [{'title': t} for t in r['ctx']['dependents']]}
    return r


def test_shape_and_determinism():
    a = P.translate(_rec(), SRC)
    b = P.translate(_rec(), SRC)
    assert a == b
    assert set(a) == {'title', 'synopsis', 'achieves'} and all(isinstance(v, str) for v in a.values())
    assert 12 <= len(a['synopsis'].split()) <= 40


def test_never_invents_and_quotes_only_source():
    r = _rec()
    out = P.translate(r, SRC)
    ev = P.describe.evidence_text(r['ctx']['evidence']) + '\n' + SRC
    for v in out.values():
        assert P._invented(v, ev) == []
    for q in re.findall(r'`([^`]+)`', ' '.join(out.values())):
        assert q in SRC


def test_functions_explained_in_plain_verbs():
    out = P.translate(_rec(), SRC)
    assert 'computes layout (`computeLayout`)' in out['achieves']
    assert 'gets inputs (`getInputs`)' in out['achieves']
    assert 'converts OSGB to WGS84 (`osgb_to_wgs84`)' in out['achieves']


def test_units_get_plain_meaning():
    out = P.translate(_rec(), SRC)
    assert 'kV (kilovolts, a measure of voltage)' in out['achieves']


def test_why_it_matters_only_with_dependents():
    assert 'Why it matters' in P.translate(_rec(), SRC)['synopsis']
    r = _rec()
    r['ctx']['dependents'] = []
    assert 'Why it matters' not in P.translate(r, SRC)['synopsis']


def test_glossary_meanings_are_lower_case_and_used_once():
    for k, v in P.GLOSSARY.items():
        assert v == v.lower() or re.search(r'Python', v), k
    seen = set()
    t = P._gloss('A BESS page; the BESS again.', seen)
    assert t.count('(a large battery') == 1 and 'BESS' in seen


def test_imperative_comment_becomes_third_person():
    s, ok = P._verbify('Extract an approved star definition and write its stable path')
    assert ok and s.startswith('extracts') and 'and writes' in s


def test_no_religious_terms():
    text = open(os.path.join(HERE, 'PRIMER-48.py')).read().lower()
    for w in ('god', 'divine', 'holy', 'sacred', 'prayer', 'church', 'temple', 'scripture'):
        assert not re.search(r'\b%s\b' % w, text), w


def test_real_graph_sample_no_invented():
    g = '/tmp/site8/explore-code/build_graph.json'
    if not os.path.exists(g):
        return
    import sys
    sys.path.insert(0, os.path.dirname(HERE))
    import arena
    c = arena.Corpus(g)
    for i in c.sample(12345, 25):
        rec, src, evt = c.prep(i)
        out = P.translate(json.loads(json.dumps(rec)), src)
        assert all(P._invented(v, evt) == [] for v in out.values()), (c.key(i), out)
