"""CI check: clarity.py runs on a clean machine with only build_graph.json (no /tmp inputs), as extras.py runs it.

    python -m unittest tools/explore/translator/test_no_tmp.py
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
from test_translator import f  # noqa: E402


class NoTmpTest(unittest.TestCase):
    def test_source_has_no_host_paths(self):
        for g in ('clarity.py', 'glyphs.py'):
            with open(os.path.join(HERE, g), encoding='utf-8') as fh:
                self.assertIsNone(re.search(r"['\"]/(tmp|home/claude)/", fh.read()), g)

    def test_runs_from_env_only(self):
        work = tempfile.mkdtemp()
        g = {'schema': 'explore-build-graph-v1', 'cut': 'ci', 'roles': [], 'edges': [],
             'files': [f(0, entry=True), f(1, imports=[0]), f(2, duplicate_of=1), f(3, reachable=False)]}
        gpath = os.path.join(work, 'build_graph.json')
        with open(gpath, 'w') as fh:
            json.dump(g, fh)
        out = os.path.join(work, 'out')
        env = dict(os.environ, EXPLORE_GRAPH=gpath, EXTRA_OUT=out)
        p = subprocess.run([sys.executable, os.path.join(HERE, 'clarity.py')], cwd=work, env=env,
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(p.returncode, 0, p.stderr[-800:])
        for name in ('index.html', 'clarity.json', 'core.html'):
            self.assertTrue(os.path.isfile(os.path.join(out, name)), name)

    def test_missing_graph_is_a_clear_error(self):
        work = tempfile.mkdtemp()
        env = dict(os.environ)
        env.pop('EXPLORE_GRAPH', None)
        p = subprocess.run([sys.executable, os.path.join(HERE, 'clarity.py'), '--out', work], cwd=work, env=env,
                           capture_output=True, text=True, timeout=60)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn('build_graph.json not found', p.stderr)


if __name__ == '__main__':
    unittest.main()
