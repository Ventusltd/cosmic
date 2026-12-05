"""Tests for the code chess page builder: python -m unittest tools/explore/chess/test_page.py"""
import json
import os
import re
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import page  # noqa: E402

CUT = '2026-12-05T00:00:00+00:00'


def tiny_graph(cut=CUT):
    files = []
    for i in range(40):
        files.append({'id': i, 'repo': ['gridatlas', 'satnav', 'other'][i % 3], 'path': 'p/f%d.js' % i,
                      'title': 'File </script> %d' % i, 'lines': 10 + i, 'section': 1 + i % 4, 'block': 1 + i % 3,
                      'role': ['geodesy', 'render'][i % 2], 'reachable': i % 2 == 0, 'dependents': [],
                      'canonical_status': 'duplicate_candidate' if i % 5 == 0 else 'unknown'})
    return {'schema': 'explore-build-graph-v1', 'cut': cut,
            'roles': [{'id': k, 'title': t, 'colour': c} for k, t, c in page.ROLES],
            'topics': [{'id': 'cables', 'title': 'Cables and conductors'}],
            'sections': [{'section': s, 'url': 's/%04d.html' % s, 'topic': 'cables'} for s in range(1, 5)],
            'files': files}


class PageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        g = os.path.join(cls.tmp, 'graph.json')
        with open(g, 'w') as fh:
            json.dump(tiny_graph(), fh)
        cls.out = os.path.join(cls.tmp, 'out')
        missing = os.path.join(cls.tmp, 'missing.json')
        page.main(['--board', missing, '--games', missing, '--graph', g, '--out', cls.out])
        with open(os.path.join(cls.out, 'index.html'), encoding='utf-8') as fh:
            cls.html = fh.read()
        with open(os.path.join(cls.out, 'data.json'), encoding='utf-8') as fh:
            cls.data = json.load(fh)

    def test_noscript_lists_pieces_with_links(self):
        m = re.search(r'<noscript>(.*?)</noscript>', self.html, re.S)
        self.assertTrue(m)
        ns = m.group(1)
        self.assertGreaterEqual(ns.count('<li>'), 32)
        self.assertIn('href="../s/0001.html#f', ns)
        self.assertIn('href="../topics/cables.html"', ns)

    def test_no_external_hosts(self):
        self.assertIsNone(re.search(r'(src|href)\s*=\s*["\']?(https?:)?//', self.html, re.I))
        self.assertNotIn('@import', self.html)
        self.assertIsNone(re.search(r'\bfetch\(|XMLHttpRequest|import\(', self.html))
        self.assertIsNone(re.search(r'https?://(?!www\.w3\.org)', self.html))

    def test_data_embedded_and_matches_file(self):
        m = re.search(r'<script type="application/json" id="data">(.*?)</script>', self.html, re.S)
        self.assertTrue(m, 'data block')
        emb = json.loads(m.group(1))
        self.assertEqual(emb, self.data)
        self.assertEqual(emb['schema'], page.PAGE_SCHEMA)
        self.assertEqual(len(emb['pieces']), 32)
        self.assertEqual(len([p for p in emb['players'] if p['side'] == 'white']), 5)
        self.assertEqual(len([p for p in emb['players'] if p['side'] == 'black']), 5)
        self.assertTrue(emb['fixture'])
        # a title containing </script> must not end the data block early
        self.assertEqual(self.html.count('</script>'), 2)

    def test_theme_switch_and_controls_present(self):
        self.assertIn('id="theme"', self.html)
        self.assertIn('role="switch"', self.html)
        self.assertIn('data-theme=rb', self.html)  # red-and-black CSS
        for i in ('playbtn', 'prev', 'next', 'first', 'last', 'scrub', 'players', 'games', 'table', 'card'):
            self.assertIn('id="%s"' % i, self.html)
        self.assertIn('How to read this', self.html)
        self.assertIn('not a judgement', self.html)
        self.assertIn('width=device-width', self.html)

    def test_file_links_and_topics(self):
        p = self.data['pieces'][0]
        f = self.data['files'][str(p['files'][0])]
        self.assertRegex(f['u'], r'^\.\./s/\d{4}\.html#f\d+$')
        self.assertEqual(p['topics'][0]['u'], '../topics/cables.html')

    def test_fixture_games_replay_consistently(self):
        pos = {p['square']: p['id'] for p in self.data['pieces']}
        for g in self.data['games']:
            st = dict(pos)
            for m in g['moves']:
                self.assertEqual(st.get(m['from']), m['piece'], (g['white'], m))
                st.pop(m['from'])
                if m['piece'].endswith('-k') and abs(ord(m['from'][0]) - ord(m['to'][0])) == 2:
                    rf, rt = ('h', 'f') if m['to'][0] == 'g' else ('a', 'd')
                    st[rt + m['from'][1]] = st.pop(rf + m['from'][1])
                if '-p-' in m['piece'] and m['from'][0] != m['to'][0] and m['to'] not in st:
                    st.pop(m['to'][0] + m['from'][1])
                st[m['to']] = m['piece']

    def test_cut_mismatch_drops_links(self):
        board = page.fixture_board(tiny_graph())
        board['cut'] = 'another cut'
        d = page.build_data(board, page.fixture_games(board), tiny_graph())
        self.assertTrue(d['graph_mismatch'])
        self.assertEqual(d['files'], {})

    def test_template_has_no_cdn(self):
        for name in ('index.html', 'chess.js', 'chess.css'):
            src = page.read_template(name)
            self.assertNotRegex(src, r'https?://', name)


if __name__ == '__main__':
    unittest.main()
