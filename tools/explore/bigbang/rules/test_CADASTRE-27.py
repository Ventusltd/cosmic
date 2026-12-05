#!/usr/bin/env python3
"""Tests for bigbang/rules/CADASTRE-27.py (ESTATE CONTEXT player). Run: python3 -m pytest test_CADASTRE-27.py"""
import importlib.util
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
import describe  # noqa: E402

spec = importlib.util.spec_from_file_location('cadastre27', os.path.join(HERE, 'CADASTRE-27.py'))
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)

PY = '''"""Tool."""
def build_tables(config, data_dir):
    """Build the summary tables from local sources."""
    return 1

def run(cmd, args):
    return 2
'''
JS = '''// Distance helpers.
/** Distance in km between two points. */
export function distanceKm(a, b) { return 0; }
// Initial bearing in degrees.
export function initialBearingDeg(a, b) { return 0; }
export const snapLines = (lines, tol) => lines;
'''


def rec(**kw):
    r = {'id': -1, 'repo': 'gridatlas', 'path': 'atlas/places/202609111007/geodesy.mjs', 'title': 'Geodesy',
         'kind': 'JavaScript module', 'defines': ['distanceKm', 'initialBearingDeg', 'snapLines'], 'signatures': [],
         'dependents': [], 'imports': [], 'published': '', 'ctx': {'repo_title': 'GridAtlas', 'readme': []}}
    r.update(kw)
    return r


def test_shape_and_determinism():
    a = P.translate(rec(), JS)
    b = P.translate(rec(), JS)
    assert a == b
    assert set(a) == {'title', 'synopsis', 'achieves'} and all(isinstance(v, str) for v in a.values())


def test_synopsis_leads_with_estate_context():
    out = P.translate(rec(), JS)
    assert out['synopsis'].startswith("Part of GridAtlas's")
    assert 12 <= len(out['synopsis'].split()) <= 40


def test_quoted_identifiers_occur_in_source():
    out = P.translate(rec(), JS)
    for q in re.findall(r'`([^`]+)`', ' '.join(out.values())):
        assert q in JS


def test_function_explained_from_doc_comment():
    s = P._explain('build_tables', rec(path='x/tool.py', defines=['build_tables', 'run']), PY)
    assert s == 'It builds the summary tables from local sources (`build_tables`).'


def test_function_explained_from_params():
    s = P._explain('run', rec(path='x/tool.py'), PY)
    assert s == 'It takes cmd and args in `run`.'


def test_no_timestamp_or_date_in_text():
    out = P.translate(rec(), JS)
    assert not re.search(r'20\d{6,}', out['synopsis'] + out['achieves'])


def test_area_strips_stamps_and_generic_folders():
    assert P._area('solar-design-studio/202609271853-site-world/world/module-view.mjs') == 'solar design studio'
    assert P._area('src/js/x.js') == ''


def test_long_descriptor_repo_title_replaced():
    r = rec(ctx={'repo_title': 'This platform is deployed via GitHub Pages as a static site.', 'readme': []})
    assert P.translate(r, JS)['synopsis'].startswith("Part of GridAtlas")


def test_context_sentence_filters():
    assert P._context_sentence('Open Grid maps substations and lines across Great Britain. More text here.') == \
        'Open Grid maps substations and lines across Great Britain'
    assert P._context_sentence('Built on 20260901 with hash abcdef1234567.') == ''
    assert P._context_sentence('uses fooBar to load things in the browser now') == ''


def test_no_religious_words_in_own_phrasing():
    src = open(os.path.join(HERE, 'CADASTRE-27.py'), encoding='utf-8').read()
    phrases = re.findall(r"'([A-Z][^']{8,})'", src)
    for p in phrases:
        assert not P.RELIGIOUS.search(p.replace('vedic-', '')), p


def test_never_invents_on_graph_sample():
    st = P._graph()
    F = st['F']
    if not F:
        return
    for i in range(0, len(F), max(1, len(F) // 40)):
        r = json.loads(json.dumps(F[i]))
        try:
            src = open(os.path.join(P.SRC, r['repo'], r['path']), encoding='utf-8', errors='replace').read(400000)
        except OSError:
            continue
        r['ctx'] = {'repo_title': '', 'readme': []}
        out = P.translate(r, src)
        ev = json.dumps(F[i]) + '\n' + src + '\n' + ' '.join(F[j]['title'] for j in F[i]['dependents'] + F[i]['imports'])
        for k in ('README',):
            pass
        bad = [w for w in describe.invented(out['synopsis'], ev + _readmes(r)) if w not in ('Part',)]
        assert not bad, (i, bad, out['synopsis'])


def _readmes(r):
    out, d = [], os.path.dirname(r['path'])
    while True:
        for n in ('README.md', 'readme.md', 'README'):
            p = os.path.join(P.SRC, r['repo'], d, n)
            if os.path.isfile(p):
                out.append(open(p, encoding='utf-8', errors='replace').read())
        if not d:
            break
        d = os.path.dirname(d)
    return '\n'.join(out) + ' ' + P.build.repo_title(r['repo'])


if __name__ == '__main__':
    import pytest
    sys.exit(pytest.main([__file__, '-q']))
