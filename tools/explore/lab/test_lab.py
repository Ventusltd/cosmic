"""Unit tests for the intelligence lab: tiny synthetic graphs with known answers, no network, no estate files.

    python3 -m unittest tools/explore/lab/test_lab.py
"""
import math
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import common  # noqa: E402
import communities  # noqa: E402
import drift  # noqa: E402
import importance  # noqa: E402
import links  # noqa: E402
import pipeline  # noqa: E402
import semantic  # noqa: E402
import wafer  # noqa: E402


def clique(nodes):
    return [(a, b) for i, a in enumerate(nodes) for b in nodes[i + 1:]]


TWO_CLIQUES = clique(list(range(6))) + clique(list(range(6, 12))) + [(5, 6)]


class Agreement(unittest.TestCase):
    def test_identical_partitions(self):
        self.assertAlmostEqual(common.nmi([0, 0, 1, 1], [5, 5, 9, 9]), 1.0)
        self.assertAlmostEqual(common.ari([0, 0, 1, 1], [5, 5, 9, 9]), 1.0)

    def test_known_values(self):
        # independent split: MI = 0; ARI of this pair is exactly -0.5
        self.assertAlmostEqual(common.nmi([0, 0, 1, 1], [0, 1, 0, 1]), 0.0)
        self.assertAlmostEqual(common.ari([0, 0, 1, 1], [0, 1, 0, 1]), -0.5)
        # a=[0,0,0,1,1,1], b=[0,0,1,1,2,2]: ARI = 0.24242...
        self.assertAlmostEqual(common.ari([0, 0, 0, 1, 1, 1], [0, 0, 1, 1, 2, 2]), 0.242424, places=5)

    def test_modularity_two_triangles(self):
        nbr = common.adjacency(6, clique([0, 1, 2]) + clique([3, 4, 5]))
        self.assertAlmostEqual(common.modularity(nbr, [0, 0, 0, 1, 1, 1]), 0.5)


class Communities(unittest.TestCase):
    def test_two_cliques_louvain(self):
        lab = communities.louvain(12, TWO_CLIQUES)
        self.assertEqual(len(set(lab)), 2)
        self.assertEqual(len(set(lab[:6])), 1)
        self.assertEqual(len(set(lab[6:])), 1)

    def test_two_cliques_label_propagation(self):
        lab = communities.label_propagation(common.adjacency(12, TWO_CLIQUES))
        self.assertEqual(len(set(lab[:6])), 1)
        self.assertEqual(len(set(lab[6:])), 1)
        self.assertNotEqual(lab[0], lab[11])

    def test_run_and_determinism(self):
        G = common.synthetic(14, TWO_CLIQUES, name_words=[['cable', 'route']] * 6 + [['solar', 'panel']] * 6 + [[], []])
        o1, m1, _ = communities.run(G)
        o2, m2, _ = communities.run(G)
        self.assertEqual(common.digest(o1), common.digest(o2))
        self.assertEqual(o1['cols']['c'][12], -1)              # isolated file has no community
        self.assertGreater(m1['modularity']['louvain'], 0.4)
        self.assertIn('cable', ' '.join(r[1] for r in o1['legend']['rows']))


class Importance(unittest.TestCase):
    def test_star_hub_top_pagerank(self):
        edges = [(i, 0) for i in range(1, 9)]           # every leaf imports the hub
        pr = importance.pagerank(9, edges)
        self.assertEqual(int(np.argmax(pr)), 0)
        self.assertAlmostEqual(pr.sum(), 1.0)
        rpr = importance.pagerank(9, [(b, a) for a, b in edges])
        self.assertNotEqual(int(np.argmax(rpr)), 0)

    def test_betweenness_path(self):
        out = [[1], [2], [3], []]                       # 0 -> 1 -> 2 -> 3
        bc = importance.betweenness(4, out, [0, 1, 2, 3])
        self.assertEqual(list(bc), [0.0, 2.0, 2.0, 0.0])

    def test_kcore(self):
        nbr = common.adjacency(5, clique([0, 1, 2, 3]) + [(3, 4)])
        self.assertEqual(importance.kcore(nbr), [3, 3, 3, 3, 1])


class Wafer(unittest.TestCase):
    KEYS = [('r%d' % (i % 3), 'f%03d.js' % i) for i in range(60)]

    def test_hash_key_invariant_under_insertion(self):
        a = wafer.hash_key(self.KEYS)
        b = wafer.hash_key(self.KEYS + [('r1', 'new.js'), ('r9', 'x.js')])
        for k in self.KEYS:
            self.assertEqual(a[k], b[k])

    def test_registry_and_dies_invariant_rank_not(self):
        reg = {}
        a = wafer.registry_spiral(self.KEYS, reg)
        b = wafer.registry_spiral(self.KEYS + [('r0', 'a000.js')], reg)
        self.assertTrue(all(a[k] == b[k] for k in self.KEYS))
        rr = {}
        da, _ = wafer.wafer_dies(self.KEYS, rr)
        db, _ = wafer.wafer_dies(self.KEYS + [('r0', 'zz.js')], rr)
        self.assertTrue(all(da[k] == db[k] for k in self.KEYS))
        ra = wafer.rank_spiral(self.KEYS)
        rb = wafer.rank_spiral(self.KEYS + [('r0', 'a000.js')])   # sorts first: shifts every ordinal
        self.assertTrue(any(ra[k] != rb[k] for k in self.KEYS))

    def test_law_and_hex(self):
        self.assertEqual(wafer.law(0), (0.0, 0.0))
        self.assertAlmostEqual(math.hypot(*wafer.law(49)), 7.0)
        cells = [wafer.hex_cell(i) for i in range(37)]
        self.assertEqual(len({(round(x, 6), round(y, 6)) for x, y in cells}), 37)
        d = min(math.dist(p, q) for i, p in enumerate(cells) for q in cells[:i])
        self.assertAlmostEqual(d, 1.0)

    def test_procrustes_recovers_rotation(self):
        rng = np.random.default_rng(1)
        A = rng.standard_normal((20, 2))
        th = 0.7
        R = np.array([[math.cos(th), -math.sin(th)], [math.sin(th), math.cos(th)]])
        B = 2.5 * A @ R + 3
        self.assertLess(np.abs(wafer.procrustes(A, B) - A).max(), 1e-9)


class Pipeline(unittest.TestCase):
    def test_tarjan(self):
        out = [[1], [2], [0, 3], [4], [3], []]
        comp, nc = pipeline.tarjan(6, out)
        self.assertEqual(nc, 3)
        self.assertEqual(len({comp[0], comp[1], comp[2]}), 1)
        self.assertEqual(comp[3], comp[4])
        self.assertNotEqual(comp[0], comp[3])
        self.assertGreater(comp[0], comp[3])            # successors numbered first (reverse topological)
        self.assertNotEqual(comp[5], comp[0])

    def test_layers(self):
        out = [[1], [2], [], [2]]                        # page 0 -> module 1 -> leaf 2 ; 3 -> 2
        comp, nc, h, d = pipeline.layers(4, out)
        self.assertEqual([h[comp[i]] for i in range(4)], [2, 1, 0, 1])
        self.assertEqual([d[comp[i]] for i in range(4)], [0, 1, 2, 0])


class LinkPrediction(unittest.TestCase):
    def test_common_neighbours_and_adamic_adar(self):
        # 0 and 1 share neighbours 2, 3, 4; 5 hangs off 4 only
        nbr = common.adjacency(6, [(0, 2), (0, 3), (0, 4), (1, 2), (1, 3), (1, 4), (4, 5)])
        sc = links.two_hop(nbr)
        best = max(sc, key=lambda k: (sc[k][1], k))
        self.assertEqual(best, (0, 1))
        self.assertEqual(sc[(0, 1)][0], 3)
        self.assertAlmostEqual(sc[(0, 1)][1], 2 / math.log(2) + 1 / math.log(3))
        self.assertNotIn((0, 2), sc)                     # existing edges are not proposed

    def test_precision_at(self):
        p = links.precision_at([(0, 1), (2, 3), (4, 5)], {(0, 1), (4, 5)}, [1, 2, 3])
        self.assertEqual(p, {'1': 1.0, '2': 0.5, '3': 0.6667})


class Semantic(unittest.TestCase):
    def test_kmeans_silhouette_separable(self):
        rng = np.random.default_rng(3)
        a = rng.normal([1, 0, 0], 0.05, (30, 3))
        b = rng.normal([0, 1, 0], 0.05, (30, 3))
        Z = np.vstack([a, b])
        Z /= np.linalg.norm(Z, axis=1, keepdims=True)
        lab, _ = semantic.kmeans(Z, 2)
        self.assertEqual(len(set(lab[:30])), 1)
        self.assertNotEqual(lab[0], lab[59])
        self.assertGreater(semantic.silhouette(Z, lab), 0.8)
        lab2, _ = semantic.kmeans(Z, 2)
        self.assertTrue(np.array_equal(lab, lab2))

    def test_rsvd_matches_svd(self):
        rng = np.random.default_rng(4)
        X = rng.standard_normal((40, 12))
        _, S, _ = semantic.rsvd(X, 5)
        self.assertTrue(np.allclose(S, np.linalg.svd(X, compute_uv=False)[:5], rtol=1e-6))

    def test_split_ident(self):
        self.assertEqual(common.split_ident('distanceKm_toXMLParser2'), ['distance', 'km', 'to', 'xml', 'parser'])


class Drift(unittest.TestCase):
    def test_families(self):
        sets = {0: {'a', 'b', 'c', 'd'}, 1: {'a', 'b', 'c', 'e'}, 2: {'x', 'y'}, 3: {'a', 'b', 'c', 'd'}}
        pairs, fams = drift.families(sets)
        self.assertEqual(fams, [[0, 1, 3]])
        self.assertAlmostEqual(pairs[(0, 3)][1], 1.0)

    def test_canonical_prefers_core_then_reachable(self):
        G = common.synthetic(3, [], repo=['side', 'core', 'side'], reachable=[True, False, True],
                             path=['a/202601010000/x.js', 'b/x.js', 'a/202612010000/x.js'])
        G.core_repos = {'core'}
        self.assertEqual(drift.canonical(G, [0, 1, 2]), 1)
        G.core_repos = set()
        self.assertEqual(drift.canonical(G, [0, 1, 2]), 2)   # reachable tie -> newest timestamp


if __name__ == '__main__':
    unittest.main()
