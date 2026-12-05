"""Tests for extras.py. Run: python -m unittest tools/explore/test_extras.py

Fake generators in a temporary search root stand in for the team's extras, so nothing real is run.
"""
import json
import os
import shutil
import sys
import tempfile
import textwrap
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extras as E  # noqa: E402

OK_GEN = textwrap.dedent('''
    import argparse, os
    ap = argparse.ArgumentParser()
    ap.add_argument('--graph', required=True)
    ap.add_argument('--out', default='/nonexistent')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    assert os.path.isfile(a.graph)
    open(os.path.join(a.out, 'index.html'), 'w').write('<title>Good</title><a href="../index.html">home</a>')
    open(os.path.join(a.out, 'page2.html'), 'w').write('<title>Two</title>')
    open(os.path.join(a.out, 'data.json'), 'w').write('{"schema": "x"}')
''')
FAIL_GEN = textwrap.dedent('''
    import argparse, os, sys
    ap = argparse.ArgumentParser(); ap.add_argument('--out'); a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    open(os.path.join(a.out, 'index.html'), 'w').write('partial')
    sys.exit('boom: generator crashed')
''')
EMPTY_GEN = 'import argparse; ap = argparse.ArgumentParser(); ap.add_argument("--out"); ap.parse_args()\n'
SLOW_GEN = 'import time, argparse; ap = argparse.ArgumentParser(); ap.add_argument("--out"); ap.parse_args(); time.sleep(30)\n'
NEEDS_GEN = 'import argparse; ap = argparse.ArgumentParser(); ap.add_argument("--secret-key", required=True); ap.parse_args()\n'
FILE_OUT_GEN = textwrap.dedent('''
    import argparse, json, os
    ap = argparse.ArgumentParser(); ap.add_argument('--out'); ap.add_argument('--games', type=int); a = ap.parse_args()
    assert a.games is None
    json.dump({"ok": 1}, open(a.out, 'w'))
''')
DATA_GEN = textwrap.dedent('''
    import argparse, json, os
    ap = argparse.ArgumentParser(); ap.add_argument('--out'); a = ap.parse_args()
    json.dump({"schema": "d"}, open(os.path.join(a.out, 'identity.json'), 'w'))
    os.makedirs(os.path.join(a.out, 'stage', 'x')); open(os.path.join(a.out, 'stage', 'x', 'scratch.mjs'), 'w').write('')
    open(os.path.join(a.out, 'jobs.json'), 'w').write('[]')
''')
POST_OK = textwrap.dedent('''
    import argparse, pathlib
    ap = argparse.ArgumentParser(); ap.add_argument('--site', required=True); a = ap.parse_args()
    p = pathlib.Path(a.site, 'more.html'); s = p.read_text()
    if 'data-ec-theme' not in s:
        p.write_text(s.replace('</head>', '<script data-ec-theme="play"></script></head>'))
''')
POST_BAD = 'import sys; sys.exit("theme broke")\n'
PAGE_GEN = textwrap.dedent('''
    import argparse, os
    ap = argparse.ArgumentParser(); ap.add_argument('--board'); ap.add_argument('--out'); a = ap.parse_args()
    assert os.path.isfile(a.board), a.board
    open(os.path.join(a.out, 'index.html'), 'w').write('<title>Board</title>')
''')


def ex(slug, *files, **kw):
    return {'slug': slug, 'title': slug.title(), 'owner': 't', 'desc': 'The %s experience.' % slug,
            'steps': kw.get('steps') or [{'files': [f]} for f in files]}


class ExtrasTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = os.path.join(self.tmp, 'gens')
        self.site = os.path.join(self.tmp, 'explore-code')
        os.makedirs(self.root)
        os.makedirs(self.site)
        with open(os.path.join(self.site, 'build_graph.json'), 'w') as fh:
            json.dump({'schema': 'explore-build-graph-v1', 'cut': '2026-12-05T13:33:26+00:00',
                       'base': 'https://example.org/explore-code/'}, fh)
        with open(os.path.join(self.site, 'index.html'), 'w') as fh:
            fh.write('<html><body><nav><a href="search.html">Search</a></nav></body></html>')
        with open(os.path.join(self.site, 'llms.txt'), 'w') as fh:
            fh.write('# Explore Code\n')
        with open(os.path.join(self.site, 'robots-sitemaps.txt'), 'w') as fh:
            fh.write('Sitemap: https://example.org/explore-code/sitemap.xml\n')
        for name, src in [('good/gen.py', OK_GEN), ('bad/gen.py', FAIL_GEN), ('empty/gen.py', EMPTY_GEN),
                          ('slow/gen.py', SLOW_GEN), ('needs/gen.py', NEEDS_GEN), ('chess/board.py', FILE_OUT_GEN),
                          ('chess/page.py', PAGE_GEN), ('data/gen.py', DATA_GEN), ('theme/inject.py', POST_OK),
                          ('theme/bad.py', POST_BAD)]:
            p = os.path.join(self.root, name)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'w') as fh:
                fh.write(src)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_extras(self, extras, *args, posts=()):
        rc = E.main(['--site', self.site] + list(args), extras=extras, roots=[self.root], posts=list(posts))
        with open(os.path.join(self.site, 'extras.json')) as fh:
            return rc, {r['slug']: r for r in json.load(fh)['extras']}

    def hub(self):
        with open(os.path.join(self.site, 'more.html')) as fh:
            return fh.read()

    def test_missing_and_failing_extras_are_skipped(self):
        rc, rec = self.run_extras([ex('good', 'good/gen.py'), ex('bad', 'bad/gen.py'), ex('gone', 'gone/gen.py'),
                                   ex('empty', 'empty/gen.py'), ex('needs', 'needs/gen.py')])
        self.assertEqual(rc, 0)
        self.assertEqual(rec['good']['status'], 'ok')
        self.assertEqual(rec['bad']['status'], 'failed')
        self.assertIn('boom', rec['bad']['reason'])
        self.assertEqual(rec['gone']['status'], 'pending')
        self.assertEqual(rec['empty']['status'], 'failed')
        self.assertEqual(rec['needs']['status'], 'failed')
        self.assertIn('--secret-key', rec['needs']['reason'])
        # partial output of a failed extra is discarded; staging is cleaned
        self.assertFalse(os.path.exists(os.path.join(self.site, 'bad')))
        self.assertFalse(os.path.exists(os.path.join(self.site, '.extras-staging')))
        self.assertTrue(os.path.isfile(os.path.join(self.site, 'good', 'index.html')))

    def test_strict_exit_code(self):
        rc, _ = self.run_extras([ex('bad', 'bad/gen.py')], '--strict')
        self.assertEqual(rc, 1)
        rc, _ = self.run_extras([ex('gone', 'gone/gen.py')], '--strict')
        self.assertEqual(rc, 0)  # a pending (not yet written) extra is not a failure

    def test_timeout_is_a_skip(self):
        _, rec = self.run_extras([ex('slow', 'slow/gen.py')], '--timeout', '2')
        self.assertEqual(rec['slow']['status'], 'failed')
        self.assertIn('timed out', rec['slow']['reason'])

    def test_hub_lists_only_existing_extras(self):
        self.run_extras([ex('good', 'good/gen.py'), ex('bad', 'bad/gen.py'), ex('gone', 'gone/gen.py')])
        h = self.hub()
        self.assertIn('href="good/index.html"', h)
        self.assertIn('The good experience.', h)
        self.assertNotIn('bad/', h)
        self.assertNotIn('gone/', h)
        self.assertNotIn('visual/index.html', h)  # built-in card only when the page exists
        self.assertEqual(h.count('class="card"'), 1)
        self.assertIn('<svg', h)  # every card has a picture
        self.assertIn('width=device-width', h)

    def test_builtin_cards_when_present(self):
        os.makedirs(os.path.join(self.site, 'visual'))
        open(os.path.join(self.site, 'visual', 'index.html'), 'w').write('x')
        self.run_extras([])
        h = self.hub()
        self.assertIn('href="visual/index.html"', h)
        self.assertNotIn('href="search.html" aria-label', h)

    def test_sitemap_llms_robots(self):
        self.run_extras([ex('good', 'good/gen.py'), ex('bad', 'bad/gen.py')])
        sm = open(os.path.join(self.site, 'sitemap-extras.xml')).read()
        self.assertIn('<loc>https://example.org/explore-code/more.html</loc>', sm)
        self.assertIn('<loc>https://example.org/explore-code/good/page2.html</loc>', sm)
        self.assertNotIn('/bad/', sm)
        ll = open(os.path.join(self.site, 'llms-extras.txt')).read()
        self.assertIn('https://example.org/explore-code/good/index.html', ll)
        self.assertIn('https://example.org/explore-code/good/data.json', ll)
        self.run_extras([ex('good', 'good/gen.py')])  # second run: robots line not duplicated
        rs = open(os.path.join(self.site, 'robots-sitemaps.txt')).read()
        self.assertEqual(rs.count('sitemap-extras.xml'), 1)

    def test_link_index_opt_in_and_idempotent(self):
        self.run_extras([ex('good', 'good/gen.py')])
        self.assertNotIn('more.html', open(os.path.join(self.site, 'index.html')).read())
        for _ in range(2):
            self.run_extras([ex('good', 'good/gen.py')], '--link-index')
        idx = open(os.path.join(self.site, 'index.html')).read()
        self.assertEqual(idx.count('href="more.html"'), 1)
        self.assertEqual(open(os.path.join(self.site, 'llms.txt')).read().count('llms-extras.txt'), 1)

    def test_step_overrides(self):
        steps = [{'files': ['chess/board.py'], 'args': {'--out': '{out}/board.json', '--games': None}},
                 {'files': ['chess/page.py'], 'args': {'--board': '{out}/board.json', '--out': '{out}'}}]
        _, rec = self.run_extras([ex('chess', steps=steps)])
        self.assertEqual(rec['chess']['status'], 'ok', rec['chess'].get('reason'))
        self.assertTrue(os.path.isfile(os.path.join(self.site, 'chess', 'board.json')))

    def test_data_only_extra_has_no_card(self):
        e = ex('ident', 'data/gen.py')
        e['data_ok'] = True
        e['keep'] = ['identity.json']
        _, rec = self.run_extras([e, ex('nodata', 'data/gen.py')])
        self.assertEqual(rec['ident']['status'], 'data')
        self.assertEqual(os.listdir(os.path.join(self.site, 'ident')), ['identity.json'])
        self.assertEqual(rec['nodata']['status'], 'failed')  # data without data_ok is not enough
        self.assertNotIn('ident/', self.hub())
        self.assertIn('ident/identity.json', open(os.path.join(self.site, 'llms-extras.txt')).read())

    def test_required_flag_missing_is_pending(self):
        _, rec = self.run_extras([ex('bb', steps=[{'files': ['empty/gen.py'], 'require_flags': ['--src']}])])
        self.assertEqual(rec['bb']['status'], 'pending')
        self.assertIn('--src', rec['bb']['reason'])

    def test_post_processors(self):
        ok = {'slug': 'theme', 'title': 't', 'files': ['theme/inject.py'], 'args': {'--site': '{site}'}}
        bad = {'slug': 'bad', 'title': 'b', 'files': ['theme/bad.py']}
        gone = {'slug': 'gone', 'title': 'g', 'files': ['nope/inject.py']}
        rc = E.main(['--site', self.site], extras=[ex('good', 'good/gen.py')], roots=[self.root], posts=[ok, bad, gone])
        self.assertEqual(rc, 0)
        post = {p['slug']: p['status'] for p in json.load(open(os.path.join(self.site, 'extras.json')))['post']}
        self.assertEqual(post, {'theme': 'ok', 'bad': 'failed', 'gone': 'pending'})
        self.assertIn('data-ec-theme', self.hub())  # post runs after the hub is written
        self.assertIn('href="good/index.html"', self.hub())

    def test_lab_graph_path(self):
        """lab.html's '../site7/explore-code/visual/graph.json' must become '../visual/graph.json', never '..../'."""
        d = os.path.join(self.tmp, 'labstage')
        os.makedirs(d)
        open(os.path.join(d, 'index.html'), 'w').write(
            "var GRAPH = '../site7/explore-code/visual/graph.json'; getJSON('keys.json'); x('/tmp/lab-out/a.json')")
        E.fix_paths(d, self.site, os.path.join(self.site, 'lab'))
        out = open(os.path.join(d, 'index.html')).read()
        self.assertIn("var GRAPH = '../visual/graph.json'", out)
        self.assertNotIn('..../', out)
        self.assertIn("x('a.json')", out)

    def test_slim_kuiper_keeps_shape(self):
        d = os.path.join(self.tmp, 'k')
        os.makedirs(d)
        rec = {'fields': ['name', 'synopsis', 'signatures'],
               'files': [['a.js', 'Draws the map. It also does many other things in great detail.',
                          ['export drawMap(w, ctx, {a=1})', 'def load(path)', 'async function go()']]]}
        json.dump(rec, open(os.path.join(d, 'r.json'), 'w'))
        E.slim_kuiper(d)
        out = json.load(open(os.path.join(d, 'r.json')))
        self.assertEqual(out['files'][0], ['a.js', 'Draws the map.', ['drawMap', 'load', 'go']])

    def test_audit_mass_flags_code_bodies(self):
        d = os.path.join(self.tmp, 'm')
        os.makedirs(d)
        json.dump({'ok': 'short', 'refs': ['repo@abc p.js:1-9 blob']}, open(os.path.join(d, 'a.json'), 'w'))
        self.assertEqual(E.audit_mass(d), [])
        json.dump({'code': 'line\n' * 40}, open(os.path.join(d, 'b.json'), 'w'))
        self.assertTrue(E.audit_mass(d)[0].startswith('b.json:/code'))

    def test_copy_step_and_optional_paths(self):
        os.makedirs(os.path.join(self.root, 'demo'))
        open(os.path.join(self.root, 'demo', 'index.html'), 'w').write('<title>Demo</title>')
        open(os.path.join(self.root, 'demo', 'data.js'), 'w').write('var D=1')
        steps = [{'files': ['demo/index.html'], 'copy': ['demo/index.html', 'demo/data.js']}]
        _, rec = self.run_extras([ex('laws', steps=steps)])
        self.assertEqual(rec['laws']['status'], 'ok')
        self.assertEqual(sorted(os.listdir(os.path.join(self.site, 'laws'))), ['data.js', 'index.html'])
        ctx = {'out': '/o', 'site': self.site, 'graph': 'g', 'base': '', 'src': None}
        self.assertIsNone(E.expand('?{site}/nope.json', ctx))
        self.assertEqual(E.expand('?{site}/build_graph.json', ctx), os.path.join(self.site, 'build_graph.json'))
        self.assertIsNone(E.expand('{src}/x', ctx))  # unknown value -> flag left out

    def test_loop_defined_flags_get_overrides(self):
        p = os.path.join(self.root, 'loop', 'gen.py')
        os.makedirs(os.path.dirname(p))
        open(p, 'w').write(textwrap.dedent('''
            import argparse, os
            ap = argparse.ArgumentParser()
            for k in ('graph', 'out'):
                ap.add_argument('--' + k)
            a = ap.parse_args()
            open(os.path.join(os.path.dirname(a.out), 'index.html'), 'w').write('<title>L</title>')
        '''))
        _, rec = self.run_extras([ex('loop', steps=[{'files': ['loop/gen.py'], 'args': {'--out': '{out}/x.json',
                                                                                      '--graph': '{graph}'}}])])
        self.assertEqual(rec['loop']['status'], 'ok', rec['loop'].get('reason'))

    def test_phases_late_extra_runs_after_pre_post(self):
        mark = textwrap.dedent('''
            import argparse, os
            ap = argparse.ArgumentParser(); ap.add_argument('--site', required=True); a = ap.parse_args()
            open(os.path.join(a.site, 'pilot.html'), 'w').write('<title>P</title>')
        ''')
        late = textwrap.dedent('''
            import argparse, os, sys
            ap = argparse.ArgumentParser(); ap.add_argument('--site'); ap.add_argument('--out'); a = ap.parse_args()
            if not os.path.exists(os.path.join(a.site, 'pilot.html')): sys.exit('pre post step has not run')
            open(os.path.join(a.out, 'index.html'), 'w').write('<title>S</title>')
        ''')
        for name, src in (('pre/mark.py', mark), ('late/show.py', late)):
            q = os.path.join(self.root, name)
            os.makedirs(os.path.dirname(q))
            open(q, 'w').write(src)
        show = ex('show', 'late/show.py')
        show['phase'] = 'late'
        show['steps'][0]['args'] = {'--site': '{site}', '--out': '{out}'}
        pre = {'slug': 'mark', 'title': 'm', 'when': 'pre', 'files': ['pre/mark.py'], 'args': {'--site': '{site}'}}
        _, rec = self.run_extras([ex('good', 'good/gen.py'), show], posts=[pre])
        self.assertEqual(rec['show']['status'], 'ok', rec['show'].get('reason'))
        h = self.hub()
        self.assertLess(h.index('good/index.html'), h.index('show/index.html'))

    def test_parse_flags(self):
        flags, pos = E.parse_flags("ap.add_argument('--graph', default=X)\nap.add_argument('-o', '--out', required=True)\n"
                                   "ap.add_argument('--fast', action='store_true')")
        self.assertIn('--graph', flags)
        self.assertTrue(flags['--out']['required'])
        self.assertIs(flags['-o'], flags['--out'])
        self.assertTrue(flags['--fast']['store_true'])
        self.assertEqual(pos, [])

    def test_paths_made_relative(self):
        d = os.path.join(self.tmp, 'stage')
        os.makedirs(os.path.join(d, 'sub'))
        open(os.path.join(d, 'index.html'), 'w').write("var G='../site7/explore-code/visual/graph.json'; f('%s/x.json')" % d)
        open(os.path.join(d, 'sub', 'a.html'), 'w').write('<a href="%s/s/0001.html">' % self.site)
        E.fix_paths(d, self.site, os.path.join(self.site, 'lab'))
        self.assertEqual(open(os.path.join(d, 'index.html')).read(), "var G='../visual/graph.json'; f('x.json')")
        self.assertEqual(open(os.path.join(d, 'sub', 'a.html')).read(), '<a href="../../s/0001.html">')


if __name__ == '__main__':
    unittest.main()
