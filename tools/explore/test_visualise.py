"""Tests for tools/explore/visualise.py (unittest, no network).

    python -m unittest tools/explore/test_visualise.py
"""
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import visualise  # noqa: E402

CONTRACT_PALETTE = {
    'geodesy': '#00ffff', 'electrical': '#ffae00', 'energy-data': '#ffff00', 'ingest': '#66ccff',
    'transform': '#00ff88', 'render': '#ff6666', 'interaction': '#ffd24a', 'storage': '#86e1d1',
    'test': '#aef7d1', 'automation': '#8d95a3', 'docs-config': '#a6adbb', 'other': '#4c5a65',
}


def tiny_graph(with_roles=True):
    stages = ['ingest', 'transform', 'output', 'unknown', 'transform', 'output', 'ingest', 'transform']
    roles = ['ingest', 'geodesy', 'render', 'other', 'electrical', 'render', 'storage', 'transform']
    files = []
    for i in range(8):
        repo = 'alpha' if i < 5 else 'beta-repo'
        files.append({
            'id': i, 'repo': repo, 'path': ('src/' if i % 2 else 'lib/deep/') + 'file%d.js' % i,
            'folder_hierarchy': [repo, 'src'], 'lang': 'JavaScript', 'lines': 10 + 37 * i,
            'section': 1 + i // 3, 'block': 1 + i % 3, 'title': 'File %d <b>' % i,
            'achieves': 'Does thing %d' % i, 'why': 'Used by %d' % ((i + 1) % 8), 'context': '',
            'essay_status': 'auto', 'stage': stages[i], 'imports': [(i + 1) % 8] if i < 7 else [99, 7],
            'imports_external': ['numpy'], 'dependents': [(i - 1) % 8], 'defines': ['fn%d' % i, 'Shared'],
            'pure': i % 2 == 0, 'role': roles[i], 'pattern': 'distanceKm' if i in (1, 4, 6) else '',
            'entry': i == 0, 'reachable': i not in (3, 5),
        })
    g = {
        'schema': 'explore-build-graph-v1', 'cut': '2026-12-05T00:00:00+00:00',
        'base': 'https://example.invalid/explore-code/',
        'topics': [{'id': 'cables', 'title': 'Cables and conductors', 'sections': 2},
                   {'id': 'maps-gis', 'title': 'Maps', 'sections': 1}],
        'repos': [{'repo': 'alpha', 'commit': 'a' * 40, 'license': 'MIT', 'license_file': 'LICENSE',
                   'citation': False, 'readme_summary': ''},
                  {'repo': 'beta-repo', 'commit': 'b' * 40, 'license': 'none found', 'license_file': None,
                   'citation': False, 'readme_summary': ''}],
        'sections': [{'section': s, 'url': 's/%04d.html' % s, 'topic': 'cables', 'repos': ['alpha'], 'lines': 100,
                      'title': 'S%d' % s} for s in (1, 2, 3)],
        'files': files,
    }
    for i, f in enumerate(files):
        f['topic'] = 'cables' if i < 6 else 'maps-gis'
    if with_roles:
        g['roles'] = [{'id': k, 'title': k.title(), 'colour': c} for k, c in CONTRACT_PALETTE.items()]
    return g


class VisualiseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.gpath = os.path.join(self.tmp, 'build_graph.json')
        with open(self.gpath, 'w') as fh:
            json.dump(tiny_graph(), fh)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_vis(self, out, graph=None):
        visualise.main(['--graph', graph or self.gpath, '--out', out])
        with open(os.path.join(out, 'graph.json'), encoding='utf-8') as fh:
            raw = fh.read()
        with open(os.path.join(out, 'index.html'), encoding='utf-8') as fh:
            page = fh.read()
        return raw, json.loads(raw), page

    def test_outputs_exist_and_compact(self):
        out = os.path.join(self.tmp, 'v')
        raw, v, _ = self.run_vis(out)
        for name in ('index.html', 'graph.json', 'README.md'):
            self.assertTrue(os.path.getsize(os.path.join(out, name)) > 0, name)
        self.assertNotIn('\n', raw)
        self.assertNotIn(': ', raw.replace('": "', ''))  # no pretty-print separators
        self.assertEqual(v['schema'], 'explore-visual-v1')
        self.assertEqual(len(v['n']['r']), 8)
        for k, col in v['n'].items():
            self.assertEqual(len(col), 8, k)

    def test_coordinates_finite_and_in_bounds(self):
        _, v, _ = self.run_vis(os.path.join(self.tmp, 'v'))
        n = v['n']
        for xs, ys, box in (('px', 'py', v['pipe']), ('mx', 'my', v['map'])):
            for x, y in zip(n[xs], n[ys]):
                self.assertTrue(math.isfinite(x) and math.isfinite(y))
                self.assertTrue(0 <= x <= box['W'] and 0 <= y <= box['H'], (xs, x, y, box['W'], box['H']))

    def test_stage_columns_respected(self):
        _, v, _ = self.run_vis(os.path.join(self.tmp, 'v'))
        cols = v['pipe']['cols']
        stages = [s[0] for s in v['stages']]
        self.assertEqual(stages, ['ingest', 'transform', 'output', 'unknown'])
        for i, s in enumerate(v['n']['s']):
            x0, x1 = cols[s][0], cols[s][1]
            self.assertTrue(x0 <= v['n']['px'][i] <= x1, (i, s))
        self.assertEqual([c[3] for c in cols], [2, 3, 2, 1])
        for a, b in zip(cols, cols[1:]):
            self.assertLess(a[1], b[0])

    def test_edges_resolved_and_bad_ids_dropped(self):
        _, v, _ = self.run_vis(os.path.join(self.tmp, 'v'))
        e = v['e']
        pairs = list(zip(e[::2], e[1::2]))
        self.assertIn((0, 1), pairs)
        self.assertTrue(all(0 <= a < 8 and 0 <= b < 8 and a != b for a, b in pairs))
        self.assertEqual(pairs, sorted(set(pairs)))

    def test_deterministic(self):
        a, b = os.path.join(self.tmp, 'a'), os.path.join(self.tmp, 'b')
        self.run_vis(a)
        self.run_vis(b)
        for name in ('index.html', 'graph.json', 'README.md'):
            with open(os.path.join(a, name), 'rb') as f1, open(os.path.join(b, name), 'rb') as f2:
                self.assertEqual(f1.read(), f2.read(), name)

    def test_html_noscript_links_title_author_hosts(self):
        _, _, page = self.run_vis(os.path.join(self.tmp, 'v'))
        self.assertIn('<title>Explore Code visualiser — GlobalGrid2050</title>', page)
        self.assertIn('<meta name="author" content="Ventus Ltd — GlobalGrid2050">', page)
        self.assertIn('<noscript>', page)
        self.assertIn('href="../repos/beta-repo.html"', page)
        self.assertIn('href="../topics/cables.html"', page)
        self.assertIn('href="../topics/maps-gis.html"', page)
        hosts = set(re.findall(r'(?:https?:)?//([a-z0-9.-]+\.[a-z]{2,})', page, re.I))
        self.assertTrue(hosts <= {'cdn.jsdelivr.net'}, hosts)
        self.assertNotIn('File 3 <b>', page)

    def test_colour_modes_and_legend(self):
        _, v, page = self.run_vis(os.path.join(self.tmp, 'v'))
        for m in ('role', 'topic', 'stage', 'pattern'):
            self.assertIn('<option value="%s">' % m, page)
        self.assertLess(page.index('<option value="role">'), page.index('<option value="topic">'))  # default
        self.assertEqual({r[0]: r[2] for r in v['roles']}, CONTRACT_PALETTE)
        self.assertIn('id="legend"', page)
        for colour in CONTRACT_PALETTE.values():
            self.assertIn('background:%s' % colour, page)  # static legend, also the filter targets
        roles = [v['roles'][o][0] for o in v['n']['o']]
        self.assertEqual(roles[:3], ['ingest', 'geodesy', 'render'])
        self.assertTrue(all(len(t) == 4 and re.match(r'#[0-9a-f]{6}$', t[3]) for t in v['topics']))
        self.assertTrue(all(re.match(r'#[0-9a-f]{6}$', s[2]) for s in v['stages']))
        # pattern: shared key gets one stable colour; unique files point at -1 (grey)
        self.assertEqual(v['pats'], [['distanceKm', visualise.pattern_colour('distanceKm'), 3]])
        self.assertEqual([i for i, p in enumerate(v['n']['p']) if p == 0], [1, 4, 6])
        self.assertEqual(v['n']['p'].count(-1), 5)
        self.assertEqual(visualise.pattern_colour('distanceKm'), visualise.pattern_colour('distanceKm'))
        self.assertNotEqual(visualise.pattern_colour('distanceKm'), visualise.pattern_colour('haversine'))
        for k in ('a', 'b', 'renderMap', 'index.html', 'x' * 40):  # every pattern hue is bright on black
            c = visualise.pattern_colour(k)
            r, g, b = (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))
            self.assertGreaterEqual(0.2126 * r + 0.7152 * g + 0.0722 * b, 0.42, c)
        # reachability tri-state: 1 true, 0 false, 2 unknown
        self.assertEqual(v['n']['en'][0], 1)
        self.assertEqual([i for i, r in enumerate(v['n']['re']) if r == 0], [3, 5])
        self.assertIn('candidates for review', page)
        self.assertNotRegex(page.lower(), r'>[^<]*\bdead\b')

    def test_fallback_palette_when_roles_absent(self):
        g = tiny_graph(with_roles=False)
        g['files'][2]['role'] = 'no-such-role'
        p = os.path.join(self.tmp, 'g2.json')
        with open(p, 'w') as fh:
            json.dump(g, fh)
        _, v, _ = self.run_vis(os.path.join(self.tmp, 'v2'), p)
        self.assertEqual({r[0]: r[2] for r in v['roles']}, CONTRACT_PALETTE)
        self.assertEqual(v['roles'][v['n']['o'][2]][0], 'other')

    def test_script_passes_node_check(self):
        node = shutil.which('node')
        if not node:
            self.skipTest('node not installed')
        _, _, page = self.run_vis(os.path.join(self.tmp, 'v'))
        scripts = re.findall(r'<script>(.*?)</script>', page, re.S)
        self.assertEqual(len(scripts), 1)
        js = os.path.join(self.tmp, 'app.js')
        with open(js, 'w', encoding='utf-8') as fh:
            fh.write(scripts[0])
        r = subprocess.run([node, '--check', js], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_pack_siblings_no_overlap(self):
        circles = [[0.0, 0.0, float(r), i] for i, r in enumerate([30, 20, 20, 12, 9, 9, 5, 4, 3, 3, 2, 1])]
        R = visualise.pack_siblings(circles)
        for i, a in enumerate(circles):
            self.assertLessEqual(math.hypot(a[0], a[1]) + a[2], R + 1e-6)
            for b in circles[i + 1:]:
                self.assertGreaterEqual(math.hypot(a[0] - b[0], a[1] - b[1]), a[2] + b[2] - 1e-3)

    def test_approx_role(self):
        self.assertEqual(visualise.approx_role('tests/test_cable.py', ''), 'test')
        self.assertEqual(visualise.approx_role('.github/workflows/ci.yml', ''), 'automation')
        self.assertEqual(visualise.approx_role('src/haversine.js', ''), 'geodesy')
        self.assertEqual(visualise.approx_role('src/cable_derating.py', ''), 'electrical')
        self.assertEqual(visualise.approx_role('app/style.css', ''), 'render')
        self.assertEqual(visualise.approx_role('package.json', ''), 'docs-config')
        self.assertEqual(visualise.approx_role('x/qq.js', ''), 'other')

    def test_parquet_adapter(self):
        try:
            import pyarrow as pa
            import pyarrow.parquet as pq
        except ImportError:
            self.skipTest('pyarrow not installed')
        data = os.path.join(self.tmp, 'site', 'data')
        os.makedirs(data)
        os.makedirs(os.path.join(self.tmp, 'site', 's'))
        rows = [(1, 1, 'r1', 'src/a.js', 1, 100, 'cables', 'Load cable data.'),
                (1, 2, 'r1', 'src/b.js', 1, 50, 'cables', ''),
                (2, 1, 'r1', 'src/b.js', 51, 80, 'cables', ''),
                (2, 2, 'r2', 'tests/test_x.py', 1, 20, 'automation', '')]
        cols = list(zip(*rows))
        pq.write_table(pa.table({'section': list(cols[0]), 'block': list(cols[1]), 'repo': list(cols[2]),
                                 'commit_sha': ['c' * 40] * 4, 'path': list(cols[3]), 'blob_sha': ['d' * 40] * 4,
                                 'line_from': list(cols[4]), 'line_to': list(cols[5]), 'topic': list(cols[6]),
                                 'capability': list(cols[7])}), os.path.join(data, 'files.parquet'))
        pq.write_table(pa.table({'section': [1, 2], 'topic': ['cables', 'automation'], 'lines': [150, 50],
                                 'repos': [['r1'], ['r1', 'r2']], 'summary': ['s1', 's2'],
                                 'cut': ['2026-12-05T00:00:00+00:00'] * 2}), os.path.join(data, 'sections.parquet'))
        with open(os.path.join(self.tmp, 'site', 's', '0001.html'), 'w') as fh:
            fh.write('<section id="f1"><dl class="v"><dt>Uses</dt><dd><a href="../s/0001.html#f2">r1 / src/b.js</a>'
                     '</dd></dl></section>')
        g = visualise.graph_from_parquet(data)
        self.assertEqual([(f['repo'], f['path'], f['lines']) for f in g['files']],
                         [('r1', 'src/a.js', 100), ('r1', 'src/b.js', 80), ('r2', 'tests/test_x.py', 20)])
        self.assertEqual(g['files'][0]['imports'], [1])
        self.assertEqual(g['files'][1]['dependents'], [0])
        self.assertEqual(g['files'][2]['role'], 'test')
        self.assertTrue(all(f['stage'] == 'unknown' and f['entry'] is None and f['reachable'] is None
                            for f in g['files']))
        out = os.path.join(self.tmp, 'pv')
        visualise.main(['--from-parquet', data, '--out', out])
        self.assertTrue(os.path.isfile(os.path.join(out, 'index.html')))


if __name__ == '__main__':
    unittest.main()
