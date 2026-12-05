"""Tests for clean/ci.py's fail-safe checks. Run: python3 -m pytest clean/test_ci.py"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ci  # noqa: E402


class CiTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.graph = os.path.join(self.d, 'g.json')
        json.dump({'files': [{'id': i} for i in range(10)]}, open(self.graph, 'w'))

    def man(self, kept, aside, reason='r'):
        p = os.path.join(self.d, 'm.json')
        json.dump({'schema': 'clean-manifest-v1', 'main_view': [{}] * kept,
                   'set_aside': [{'reason': reason}] * aside}, open(p, 'w'))
        return p

    def test_sane(self):
        self.assertIsNone(ci.sane(self.man(8, 2), self.graph, 0.25))
        self.assertIn('!=', ci.sane(self.man(8, 1), self.graph, 0.25))
        self.assertIn('limit', ci.sane(self.man(5, 5), self.graph, 0.25))
        self.assertIn('no reason', ci.sane(self.man(8, 2, ''), self.graph, 0.25))

    def test_required_step_failure_writes_no_manifest(self):
        out = os.path.join(self.d, 'out', 'manifest.json')
        rc = ci.main(['--graph', os.path.join(self.d, 'missing.json'), '--src', self.d,
                      '--work', os.path.join(self.d, 'w'), '--out', out])
        self.assertEqual(rc, 1)
        self.assertFalse(os.path.exists(out))


if __name__ == '__main__':
    unittest.main()
