"""Tests for kuiper_api.py (K5 agent API build hook). pytest, no network."""
import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build as kb  # noqa: E402
import kuiper_api as ka  # noqa: E402

CUT = '2026-12-05T00:00:00+00:00'
BASE = 'https://example.org/explore-code/'


def graph():
    spec = (('alpha', ['a/x.js', 'a/y.js', 'b/z.py', 'main.html']), ('beta', ['m.js', 'n/o.js']))
    files = []
    for repo, paths in spec:
        for p in paths:
            files.append({'id': len(files), 'repo': repo, 'path': p, 'lines': 10 + len(files), 'role': 'logic',
                          'reachable': True, 'entry': p == 'main.html', 'signatures': ['def clampValue(x)'],
                          'section': 1 + len(files) % 2, 'block': 2, 'title': 'T ' + p, 'synopsis': 'SECRET CODE TEXT',
                          'canonical_status': 'production_core', 'duplicate_of': None, 'imports': [], 'dependents': []})
    # ids: alpha a/x.js 0, a/y.js 1, b/z.py 2, main.html 3; beta m.js 4, n/o.js 5
    edges = [[3, 0, 'script-src', ''], [0, 1, 'import', ''], [4, 5, 'import', ''], [5, 0, 'estate-url', ''],
             [2, 4, 'comment-url', '']]
    for a, b, k, _ in edges:
        if k != 'comment-url':
            files[a]['imports'].append(b)
            files[b]['dependents'].append(a)
    files[1]['duplicate_of'] = 0
    files[1]['canonical_status'] = 'duplicate_candidate'
    return {'cut': CUT, 'base': BASE, 'files': files, 'edges': edges,
            'repos': [{'repo': 'alpha', 'commit': 'a' * 40}, {'repo': 'beta', 'commit': 'b' * 40}],
            'roles': [{'id': 'logic', 'title': 'Logic', 'colour': '#66ccff'}],
            'sections': [{'section': 1, 'url': 's/0001.html'}, {'section': 2, 'url': 's/0002.html'}]}


def overlays(out, cut=CUT):
    """What K3's hook writes for alpha (bodies sorted by path: a/x.js a/y.js b/z.py main.html)."""
    k = {'source': 'x', 'cut': cut}
    w = lambda n, d: open(os.path.join(out, 'alpha.ov-%s.json' % n), 'w').write(json.dumps(dict(d, key=k, n=4)))
    w('community', {'legend': [['maps', '#00ffff', 3, 3], ['data', '#66ccff', 1, 2]], 'v': [0, 0, 1, -1]})
    w('clarity', {'legend': [['Unique and in use', '#0f8', 3], ['Copies of other code', '#fa0', 1]], 'v': [0, 1, 0, 0]})
    w('words', {'dict': [['CLAMP', 'GG2050-VEDIC-0007'], ['VALUE', '']], 'fw': [[0, 1], [0], [], []], 'v': [2, 1, 0, 0]})
    w('identity', {'v': [0, 2, 0, 0], 'sim': [0, 91, 0, 0], 'of': [[1, '', 0], [2, 'beta', 0]]})
    json.dump({'cut': cut, 'communities': [['grp', 'alpha', ['alpha', 'beta']]], 'rules': 'r'},
              open(os.path.join(out, 'index.galaxy.json'), 'w'))


def run(tmp, cut=CUT, with_overlays=True):
    g = graph()
    out = tmp / 'kuiper'
    out.mkdir()
    if with_overlays:
        overlays(str(out), cut)
    saved, kb.MODULES = kb.MODULES, ()  # only this hook: other modules' hooks must not overwrite the fixture files
    try:
        per = kb.build(graph=g, out=str(out), src='')
    finally:
        kb.MODULES = saved
    ka.build({'graph': g, 'per_repo': per, 'index': json.load(open(out / 'index.json')), 'out': str(out),
              'slug': kb.slug})
    rd = lambda n: json.load(open(out / 'api' / n))
    return g, out, rd


def test_rows_ids_keys_links(tmp_path):
    g, out, rd = run(tmp_path)
    a = rd('alpha.json')
    assert a['schema'] == 'repokuiper-api-v1' and a['n'] == 4 and a['cut'] == CUT
    rows = a['rows']
    assert [r['path'] for r in rows] == ['a/x.js', 'a/y.js', 'b/z.py', 'main.html']
    assert [r['id'] for r in rows] == ['alpha:0', 'alpha:1', 'alpha:2', 'alpha:3']
    x = rows[0]
    assert x['key'] == 'alpha@%s a/x.js:1-10' % ('a' * 40)          # no claim without a key
    assert x['k'] == json.load(open(out / 'alpha.json'))['files'][0][2]  # same resolved ordinal as the canvas
    assert x['uses'] == [1] and x['used_by'] == [3, 'beta:1']          # ints same repo, strings across
    assert rows[2]['uses'] == []                                       # comment links are mentions, not uses
    assert x['view'] == BASE + 'kuiper/alpha.html#file=a/x.js'
    assert x['page'] == BASE + 's/0001.html#f2'
    assert rows[3]['reach'] == 'entry' and x['reach'] == 'reachable'
    assert x['role'] == 'logic' and x['status'] == 'production_core'


def test_canonical_community_clarity_vedic(tmp_path):
    _, _, rd = run(tmp_path)
    rows = rd('alpha.json')['rows']
    assert rows[1]['canonical'] == 'alpha:0' and rows[1]['status'] == 'duplicate_candidate'
    assert rows[1]['near'] == 'alpha:0' and rows[1]['sim'] == 91
    assert rows[2]['near'] == 'beta:0'
    assert [r.get('community') for r in rows] == ['maps', 'maps', 'data', None]
    assert rows[1]['clarity'] == 'Copies of other code'
    assert rows[0]['vedic'] == [['CLAMP', 'GG2050-VEDIC-0007'], ['VALUE']]
    lk = rd('lookup.json')
    assert lk['paths']['alpha']['b/z.py'] == 2 and lk['paths']['beta']['n/o.js'] == 1
    assert lk['vedic']['CLAMP'] == ['alpha:0', 'alpha:1'] and lk['vedic_ids']['GG2050-VEDIC-0007'] == 'CLAMP'


def test_index_and_guide(tmp_path):
    _, out, rd = run(tmp_path)
    ix = rd('index.json')
    assert ix['counts'] == {'repos': 2, 'files': 6, 'lines': sum(10 + i for i in range(6)), 'links': 1}
    al = next(r for r in ix['repos'] if r['repo'] == 'alpha')
    assert al['community'] == 'grp' and al['entry_points'][0]['path'] == 'main.html' and al['entries'] == 1
    assert al['links_in'] == [['beta', 1, 'estate-url']] and al['links_out'] == []
    assert ['alpha', 'beta', 0, ''] not in ix['links'] and ['beta', 'alpha', 1, 'estate-url'] in ix['links']
    txt = open(out / 'llms-kuiper.txt').read()
    for s in ('api/lookup.json', 'used_by', 'canonical', '#file=', 'Worked examples', 'GET '):
        assert s in txt


def test_photon_rule_and_size(tmp_path):
    _, out, _ = run(tmp_path)
    for n in os.listdir(out / 'api'):
        s = open(out / 'api' / n).read()
        assert 'SECRET CODE TEXT' not in s and 'clampValue' not in s   # no synopses, no code text
    assert 'SECRET CODE TEXT' not in open(out / 'llms-kuiper.txt').read()


def test_other_cut_or_missing_overlays_are_left_out(tmp_path):
    _, _, rd = run(tmp_path, cut='1999-01-01T00:00:00+00:00')
    rows = rd('alpha.json')['rows']
    assert not any('community' in r or 'clarity' in r or 'vedic' in r for r in rows)
    assert rd('index.json')['repos'][0]['community'] is None


def test_shards_when_large(tmp_path, monkeypatch):
    monkeypatch.setattr(ka, 'MAX_BYTES', 10)
    monkeypatch.setattr(ka, 'SHARD', 3)
    _, out, rd = run(tmp_path, with_overlays=False)
    man = rd('alpha.json')
    assert 'rows' not in man and [s['file'] for s in man['shards']] == ['alpha.p0.json', 'alpha.p1.json']
    assert rd('alpha.p1.json')['rows'][0]['id'] == 'alpha:3'          # body i is in shards[i // SHARD]


def test_standalone_main(tmp_path):
    g, out, rd = run(tmp_path)
    (out / 'api' / 'lookup.json').unlink()
    gp = tmp_path / 'g.json'
    gp.write_text(json.dumps(g))
    ka.main(['--graph', str(gp), '--site', str(tmp_path), '--out', str(out)])
    assert rd('lookup.json')['paths']['alpha']['main.html'] == 3


@pytest.mark.skipif(not os.environ.get('KUIPER_SITE'), reason='set KUIPER_SITE=<explore-code> for the real-data budget')
def test_real_site_budget():
    api = os.path.join(os.environ['KUIPER_SITE'], 'kuiper', 'api')
    sizes = {n: os.path.getsize(os.path.join(api, n)) for n in os.listdir(api)}
    assert max(v for n, v in sizes.items() if n != 'lookup.json') <= 260_000
    assert sizes['lookup.json'] <= 400_000
