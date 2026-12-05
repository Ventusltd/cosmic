#!/usr/bin/env python3
"""Tests for chess/board.py (unittest, no network). Run: python -m unittest tools/explore/chess/test_board.py

Synthetic build graphs exercise the rules; the real build_graph.json (and the lab overlay) are used
when present on this machine, otherwise those tests are skipped.
"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import board as B  # noqa: E402
import rules as R  # noqa: E402

TYPES = {'king': 1, 'queen': 1, 'rook': 2, 'bishop': 2, 'knight': 2, 'pawn': 8}
KEYS = ['id', 'side', 'type', 'square', 'community', 'label', 'size', 'lines', 'repos', 'role', 'centrality',
        'reach', 'unique', 'files', 'why']


def synthetic_graph(n_comm=40):
    """n_comm chains of files; community k has 3 + (n_comm - k) files, lives in repo 'core' when k is even.
    Every chain's last file imports the hub file 0 of community 0 (making it central); comment-url edges
    that would merge everything are added and must be ignored."""
    files, edges = [], []
    heads = []
    for k in range(n_comm):
        size = 3 + (n_comm - k)
        start = len(files)
        heads.append(start)
        word = 'alpha%s' % chr(97 + k % 26) + chr(97 + k // 26)
        for j in range(size):
            files.append({'id': len(files), 'repo': 'core' if k % 2 == 0 else 'side%d' % k, 'lines': 10 + j,
                          'role': 'render' if j % 3 else 'test', 'reachable': j % 4 != 0,
                          'canonical_status': 'duplicate_candidate' if j == 1 else 'unknown',
                          'name_words': ['tools', word, 'v%d' % j, 'widget', 'index']})
            if j:
                edges.append([start + j, start + j - 1, 'import', ''])
            if j > 1:
                edges.append([start + j, start + j - 2, 'script-src', ''])
        if k:
            edges.append([len(files) - 1, 0, 'import', ''])
    files.append({'id': len(files), 'repo': 'side1', 'lines': 1, 'role': 'other', 'reachable': False,
                  'canonical_status': 'unknown', 'name_words': []})  # isolated: no community
    for k in range(1, n_comm):
        edges.append([heads[k], heads[k - 1], 'comment-url', 'url'])
    return {'cut': 'test-cut', 'files': files, 'edges': edges,
            'repos': [{'repo': 'core', 'core': True}] + [{'repo': 'side%d' % k, 'core': False} for k in range(n_comm)]}


def check_schema(tc, board):
    tc.assertEqual(board['schema'], 'explore-chess-board-v1')
    tc.assertEqual(board['rules_version'], R.RULES_VERSION)
    tc.assertEqual(set(board['sides']), {'white', 'black'})
    pieces = board['pieces']
    tc.assertEqual(len(pieces), 32)
    start = R.start_piece_ids()
    tc.assertEqual({p['square']: p['id'] for p in pieces}, start)
    tc.assertEqual(len({p['community'] for p in pieces}), 32)
    for side in ('white', 'black'):
        mine = [p for p in pieces if p['side'] == side]
        tc.assertEqual(len(mine), 16)
        tc.assertEqual({t: sum(1 for p in mine if p['type'] == t) for t in TYPES}, TYPES)
        for p in mine:
            tc.assertEqual(p['id'][0], side[0])
            tc.assertEqual(R.Board().piece_at(p['square']), (side, p['type']))
        king = [p for p in mine if p['type'] == 'king'][0]
        queen = [p for p in mine if p['type'] == 'queen'][0]
        tc.assertEqual(king['centrality'], max(p['centrality'] for p in mine))
        tc.assertEqual(queen['size'], max(p['size'] for p in mine if p is not king))
        rest = sorted((p for p in mine if p['type'] not in ('king', 'queen')),
                      key=lambda p: (1, B.PAWN_FILES.index(p['square'][0])) if p['type'] == 'pawn'
                      else (0, 'ahcfbg'.index(p['square'][0])))
        cs = [p['centrality'] for p in rest]
        tc.assertEqual(cs, sorted(cs, reverse=True))
    for p in pieces:
        tc.assertEqual(list(p), KEYS)
        for k in ('centrality', 'reach', 'unique'):
            tc.assertTrue(0 <= p[k] <= 1, (k, p[k]))
        tc.assertTrue(0 < len(p['files']) <= 200)
        tc.assertLessEqual(len(p['files']), p['size'])
        tc.assertTrue(p['label'] and p['why'] and '\n' not in p['why'])
        tc.assertTrue(p['why'].startswith(p['type'].capitalize()))
    tc.assertEqual(len({p['label'] for p in pieces}), 32)
    white_core = set(p['community'] for p in pieces if p['side'] == 'white')
    tc.assertEqual(len(white_core), 16)
    tc.assertTrue(all(r['community'] not in {p['community'] for p in pieces} for r in board['reserve']))


class Synthetic(unittest.TestCase):
    def setUp(self):
        self.g = synthetic_graph()

    def test_label_propagation_ignores_comment_url(self):
        col = B.label_propagation(len(self.g['files']), B.edge_lists(self.g))
        self.assertEqual(col[-1], -1)
        arcs = set(B.edge_lists(self.g))
        for e in self.g['edges']:
            if e[2] == 'comment-url':
                self.assertNotIn((e[0], e[1]), arcs)
        self.assertEqual(len({c for c in col if c >= 0}), 40)  # one community per chain

    def test_schema_and_rules(self):
        board = B.build_board(self.g, lab_path='')
        self.assertEqual(board['communities_source'], 'computed')
        check_schema(self, board)
        # white = higher core share: the core repo holds the even communities
        for p in board['pieces']:
            if p['side'] == 'white':
                self.assertEqual(p['repos'], ['core'])

    def test_metrics_from_evidence(self):
        board = B.build_board(self.g, lab_path='')
        files = self.g['files']
        for p in board['pieces']:
            members = [f for f in files if f['id'] in set(p['files'])]
            self.assertTrue(all(f['repo'] in p['repos'] for f in members))
            if len(p['files']) == p['size']:
                self.assertEqual(p['lines'], sum(f['lines'] for f in members))
                self.assertAlmostEqual(p['reach'], round(sum(f['reachable'] for f in members) / p['size'], 4))
                self.assertAlmostEqual(p['unique'], round(sum(f['canonical_status'] != 'duplicate_candidate'
                                                              for f in members) / p['size'], 4))
            self.assertNotIn('index', p['label'].lower().split())
            self.assertFalse(any(w.startswith('v') and w[1:].isdigit() for w in p['label'].lower().replace(',', '').split()))

    def test_deterministic(self):
        a = json.dumps(B.build_board(self.g, lab_path=''), sort_keys=True)
        b = json.dumps(B.build_board(synthetic_graph(), lab_path=''), sort_keys=True)
        self.assertEqual(a, b)

    def test_lab_overlay_used_only_when_matching(self):
        n = len(self.g['files'])
        col = B.label_propagation(n, B.edge_lists(self.g))
        lab = {'schema': 'explore-lab-overlay-v1', 'exp': 'communities', 'cut': 'test-cut', 'n': n,
               'cols': {'c': [c + 100 if c >= 0 else -1 for c in col]}}
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'communities.json')
            with open(path, 'w') as fh:
                json.dump(lab, fh)
            board = B.build_board(self.g, lab_path=path)
            self.assertEqual(board['communities_source'], 'lab')
            self.assertTrue(all(p['community'] >= 100 for p in board['pieces']))
            lab['cut'] = 'other-cut'
            with open(path, 'w') as fh:
                json.dump(lab, fh)
            self.assertEqual(B.build_board(self.g, lab_path=path)['communities_source'], 'computed')

    def test_too_few_communities(self):
        with self.assertRaises(ValueError):
            B.build_board(synthetic_graph(20), lab_path='')

    def test_main_writes_file(self):
        with tempfile.TemporaryDirectory() as d:
            gp, out = os.path.join(d, 'g.json'), os.path.join(d, 'sub', 'board.json')
            with open(gp, 'w') as fh:
                json.dump(self.g, fh)
            B.main(['--graph', gp, '--lab', '', '--out', out])
            with open(out) as fh:
                first = fh.read()
            B.main(['--graph', gp, '--lab', '', '--out', out])
            with open(out) as fh:
                self.assertEqual(fh.read(), first)
            check_schema(self, json.loads(first))


@unittest.skipUnless(os.path.exists(B.DEFAULT_GRAPH), 'real build_graph.json not on this machine')
class RealGraph(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = B.load_json(B.DEFAULT_GRAPH)

    def test_computed(self):
        a = B.build_board(self.g, lab_path='')
        check_schema(self, a)
        self.assertEqual(a['cut'], self.g['cut'])
        self.assertEqual(json.dumps(a), json.dumps(B.build_board(self.g, lab_path='')))
        n = len(self.g['files'])
        for p in a['pieces']:
            self.assertTrue(all(0 <= i < n for i in p['files']))

    @unittest.skipUnless(os.path.exists(B.DEFAULT_LAB), 'lab overlay absent')
    def test_lab(self):
        a = B.build_board(self.g, lab_path=B.DEFAULT_LAB)
        check_schema(self, a)


if __name__ == '__main__':
    unittest.main()
