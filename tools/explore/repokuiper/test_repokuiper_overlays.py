"""Tests for kuiper_overlays.py (K3 overlays build hook). pytest, no network."""
import json
import os
import sys

import subprocess

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build as kb  # noqa: E402
import kuiper_overlays as ko  # noqa: E402

CUT = '2026-12-05T00:00:00+00:00'


def graph():
    files = []
    for repo, paths in (('alpha', ['a/x.js', 'a/y.js', 'b/z.py', 'main.html']), ('beta', ['m.js', 'n/o.js'])):
        for p in paths:
            files.append({'id': len(files), 'repo': repo, 'path': p, 'lines': 10, 'role': 'logic',
                          'reachable': True, 'entry': p == 'main.html', 'signatures': ['def clampValue(x)'],
                          'section': '', 'title': p})
    return {'cut': CUT, 'base': '', 'files': files, 'edges': [[3, 0, 'load'], [0, 1, 'import'], [4, 5, 'import']],
            'repos': [{'repo': 'alpha', 'commit': 'a' * 40}, {'repo': 'beta', 'commit': 'b' * 40}],
            'roles': [{'id': 'logic', 'title': 'Logic', 'colour': '#66ccff'}], 'sections': []}


def site(tmp, g, cut=CUT, vedic=True):
    s = tmp / 'explore-code'
    (s / 'lab').mkdir(parents=True)
    keys = ['%s@%s:%s' % (f['repo'], 'c' * 12, f['path']) for f in g['files']]
    (s / 'lab' / 'keys.json').write_text(json.dumps({'cut': cut, 'k': keys}))
    (s / 'lab' / 'communities.json').write_text(json.dumps({
        'cut': cut, 'n': str(len(keys)), 'rules': 'r', 'cols': {'c': [0, 0, 1, 0, 1, -1]},
        'legend': {'c': ['id', 'label', 'size', 'hub_file'], 'rows': [[0, 'maps', 3, 3], [1, 'data', 2, 2]]}}))
    (s / 'lab' / 'drift.json').write_text(json.dumps({
        'cut': cut, 'n': str(len(keys)), 'rules': 'r', 'cols': {'fam': [0, 0, -1, -1, 0, -1]},
        'edges': [0, 1, 900, 0, 4, 800], 'safe_review': [1]}))
    (s / 'clarity').mkdir()
    (s / 'clarity' / 'clarity.json').write_text(json.dumps({
        'cut': cut, 'categories': ['core', 'copy'], 'titles': {'core': 'Unique', 'copy': 'Copy'},
        'file_category': ['core', 'copy', 'core', 'core', 'copy', 'core']}))
    (s / 'identity').mkdir()
    fl = {}
    for f in g['files']:
        fl[str(f['id'])] = {'verdict': {'verdict': 'near-copy-of' if f['id'] == 1 else 'unique',
                                        'of_file': 0 if f['id'] == 1 else None, 'similarity': 0.9 if f['id'] == 1 else None},
                            'vedic': {'candidates': [{'word': 'CLAMP', 'score': 60}, {'word': 'VALUE', 'score': 50}] if vedic else []}}
    (s / 'identity' / 'identity-files.json').write_text(json.dumps({'graph': {'cut': cut, 'sha256': 'f' * 64}, 'files': fl}))
    return s


def run(tmp, g, s, src=''):
    out = s / 'kuiper'
    per = kb.build(graph=g, out=str(out), src='')
    idx = json.load(open(out / 'index.json'))
    return ko.build({'graph': g, 'per_repo': per, 'index': idx, 'out': str(out), 'site': str(s), 'src': src,
                     'extras_dir': os.path.dirname(HERE), 'slug': kb.slug})


def test_modes_line_up_with_bodies(tmp_path):
    g = graph()
    res = run(tmp_path, g, site(tmp_path, g))
    man = res['alpha.overlays.json']
    assert {'community', 'drift', 'clarity', 'identity', 'words'} <= set(man['modes'])
    for name, m in man['modes'].items():
        d = res['alpha.ov-%s.json' % m['file'][3:]] if 'file' in m else None
        if d:
            assert len(d['v']) == man['n'] == 4
            assert d['key']['source'] and d['key']['cut'] == CUT     # no claim without a key
    # bodies sorted by path: a/x.js(0) a/y.js(1) b/z.py(2) main.html(3)
    com = res['alpha.ov-community.json']
    assert [com['legend'][v][0] for v in com['v']] == ['maps', 'maps', 'data', 'maps']
    assert com['legend'][0][3] == 3                          # hub main.html is body 3 of alpha
    dr = res['alpha.ov-drift.json']
    assert dr['links'] == [[0, 1, 900]] and dr['safe'] == [1] and dr['outside'] == [[0, 'beta', 1]]
    idn = res['alpha.ov-identity.json']
    assert idn['v'][1] == 2 and idn['sim'][1] == 90 and idn['of'] == [[1, '', 0]]
    w = res['alpha.ov-words.json']
    assert [w['dict'][k][0] for k in w['fw'][0]] == ['CLAMP', 'VALUE']
    assert w['title'] == 'VEDIC words'
    assert 'identity' in res['index.overlays.json']['modes']


def test_other_cut_hides_modes(tmp_path):
    g = graph()
    s = site(tmp_path, g, cut='1999-01-01T00:00:00+00:00')
    os.remove(s / 'lab' / 'keys.json')                       # without keys the cut must match
    res = run(tmp_path, g, s)
    assert res['alpha.overlays.json']['modes'] == {}
    assert not [k for k in res if '.ov-' in k]


def test_missing_sources_hide_modes(tmp_path):
    g = graph()
    s = tmp_path / 'explore-code'
    s.mkdir()
    res = run(tmp_path, g, s)
    assert res['beta.overlays.json']['modes'] == {}


def test_photon_rule_and_real_names_kept(tmp_path):
    g = graph()
    s = site(tmp_path, g)
    c = json.load(open(s / 'lab' / 'communities.json'))
    c['legend']['rows'][0][1] = 'shared VEDIC fingerprints'
    (s / 'lab' / 'communities.json').write_text(json.dumps(c))
    res = run(tmp_path, g, s)
    blob = json.dumps(res)
    assert 'shared VEDIC fingerprints' in blob               # real tool names are shown as they are
    assert 'def clampValue' not in blob                      # no code text
    for name, obj in res.items():
        assert len(json.dumps(obj, separators=(',', ':'))) <= 60000, name


def test_vedic_ids_from_dictionary_at_graph_commit(tmp_path):
    src = tmp_path / 'src'
    repo = src / 'vedic-'
    (repo / 'data').mkdir(parents=True)
    (repo / 'data' / 'dictionary.json').write_text(json.dumps({'entries': [
        {'word': 'CLAMP', 'gg_id': 'GG2050-VEDIC-000042'}]}))
    git = ['git', '-C', str(repo), '-c', 'user.email=t@t', '-c', 'user.name=t']
    subprocess.run(['git', 'init', '-q', str(repo)], check=True)
    subprocess.run(git + ['add', '.'], check=True)
    subprocess.run(git + ['commit', '-qm', 'd'], check=True)
    head = subprocess.run(git + ['rev-parse', 'HEAD'], capture_output=True, check=True, text=True).stdout.strip()
    g = graph()
    g['repos'].append({'repo': 'vedic-', 'commit': head})
    res = run(tmp_path, g, site(tmp_path, g), src=str(src))
    w = res['alpha.ov-words.json']
    assert dict(map(tuple, w['dict'])) == {'CLAMP': 'GG2050-VEDIC-000042', 'VALUE': ''}
    assert w['ids_key']['source'] == 'vedic-@%s:data/dictionary.json' % head
    g['repos'][-1]['commit'] = '0' * 40                      # another commit: no ids, words still shown
    res = run(tmp_path / 'b', g, site(tmp_path / 'b', g), src=str(src)) if (tmp_path / 'b').mkdir() is None else None
    assert all(not x[1] for x in res['alpha.ov-words.json']['dict'])


REAL = os.environ.get('KUIPER_SITE', '')


@pytest.mark.skipif(not (REAL and os.path.isdir(os.path.join(REAL, 'kuiper'))), reason='KUIPER_SITE not set')
def test_real_site_budget(tmp_path):
    g = json.load(open(os.path.join(REAL, 'build_graph.json')))
    out = tmp_path / 'kuiper'
    per = kb.build(graph=g, out=str(out), src='')
    res = ko.build({'graph': g, 'per_repo': per, 'index': json.load(open(out / 'index.json')), 'out': str(out),
                    'site': REAL, 'extras_dir': os.path.dirname(HERE), 'slug': kb.slug})
    for name, obj in res.items():
        assert len(json.dumps(obj, separators=(',', ':'), ensure_ascii=False).encode()) <= 60000, name
