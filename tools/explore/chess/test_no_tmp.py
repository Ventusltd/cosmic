"""CI check: the chess generators run on a clean machine (no /tmp inputs, no lab overlay), as extras.py runs them.

    python -m unittest tools/explore/chess/test_no_tmp.py
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_board import synthetic_graph  # noqa: E402

GENERATORS = ['board.py', 'tournament.py', 'page.py']


class NoTmpTest(unittest.TestCase):
    def test_sources_have_no_host_paths(self):
        for g in GENERATORS:
            with open(os.path.join(HERE, g), encoding='utf-8') as fh:
                src = fh.read()
            self.assertIsNone(re.search(r"['\"]/(tmp|home/claude)/", src), g)

    def test_pipeline_from_build_graph_only(self):
        work = tempfile.mkdtemp()
        g = synthetic_graph()
        g['cut'] = 'ci'
        gpath = os.path.join(work, 'build_graph.json')
        with open(gpath, 'w') as fh:
            json.dump(g, fh)
        out = os.path.join(work, 'out')
        os.makedirs(out)
        env = dict(os.environ, EXPLORE_GRAPH=gpath, EXTRA_OUT=out)
        env.pop('CHESS_BOARD', None)
        steps = [['board.py', '--out', os.path.join(out, 'board.json'), '--lab', ''],
                 ['tournament.py', '--board', os.path.join(out, 'board.json'), '--out',
                  os.path.join(out, 'games.json'), '--games', '2', '--ply-cap', '20'],
                 ['page.py', '--board', os.path.join(out, 'board.json'), '--games', os.path.join(out, 'games.json'),
                  '--out', out]]
        for st in steps:
            p = subprocess.run([sys.executable, os.path.join(HERE, st[0])] + st[1:], cwd=out, env=env,
                               capture_output=True, text=True, timeout=300)
            self.assertEqual(p.returncode, 0, st[0] + ': ' + p.stderr[-800:])
        with open(os.path.join(out, 'board.json')) as fh:
            self.assertEqual(json.load(fh)['communities_source'], 'computed')
        self.assertTrue(os.path.getsize(os.path.join(out, 'index.html')) > 1000)

    def test_page_computes_board_when_missing(self):
        work = tempfile.mkdtemp()
        g = synthetic_graph()
        gpath = os.path.join(work, 'build_graph.json')
        with open(gpath, 'w') as fh:
            json.dump(g, fh)
        env = dict(os.environ, EXPLORE_GRAPH=gpath, EXTRA_OUT=work)
        p = subprocess.run([sys.executable, os.path.join(HERE, 'page.py')], cwd=work, env=env,
                           capture_output=True, text=True, timeout=300)
        self.assertEqual(p.returncode, 0, p.stderr[-800:])
        self.assertIn('computed the board', p.stderr)

    def test_missing_graph_is_a_clear_error(self):
        work = tempfile.mkdtemp()
        env = dict(os.environ, EXTRA_OUT=work)
        env.pop('EXPLORE_GRAPH', None)
        p = subprocess.run([sys.executable, os.path.join(HERE, 'board.py')], cwd=work, env=env,
                           capture_output=True, text=True, timeout=60)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn('build_graph.json not found', p.stderr)


if __name__ == '__main__':
    unittest.main()
