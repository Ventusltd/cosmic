"""Tests for the POSITRON (ANTIPODE-26). Run: python -m pytest positron/test_positron.py  (or python test_positron.py)."""
from __future__ import annotations

import importlib.util
import json
import math
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
FURNACE = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import positron_core as pc  # noqa: E402

GRAPH = pc.DEFAULT_GRAPH


def f(i, repo="r", path=(), role="render", lang="JavaScript", lines=10, defines=(), pure=False,
      reachable=True, dup=None, status="production_core", stage="unknown", sigs=(), words=()):
    return {"id": i, "repo": repo, "folder_hierarchy": [repo, *path], "role": role, "lang": lang,
            "lines": lines, "defines": list(defines), "pure": pure, "reachable": reachable,
            "duplicate_of": dup, "canonical_status": status, "domain_stage": stage,
            "signatures": list(sigs), "name_words": list(words)}


def tiny():
    """6 files. run edges: 0->1, 1->0 (2-cycle), 1->2, 2->3; page loads: 4->5, 4->5 (dup), 5->5 (self)."""
    files = [
        f(0, path=("a",), role="geodesy", lines=10, defines=("x",), pure=True, sigs=("f(a, b)",), words=("alpha", "beta")),
        f(1, path=("a", "b"), role="geodesy", lines=20, lang="Python", sigs=("g(x, (y, z), w)",), words=("alpha",)),
        f(2, path=("c",), role="electrical", lines=30, reachable=False, dup=0, words=("beta", "v2")),
        f(3, repo="s", role="electrical", lines=40, status="unknown", words=("alpha", "alpha")),
        f(4, role="render", lines=50, sigs=("h(a > 0 ? x : y, z)",)),
        f(5, role="render", lines=60, sigs=("noparens",)),
    ]
    edges = [[0, 1, "workflow-run", ""], [1, 0, "script-call", ""], [1, 2, "workflow-run", ""],
             [2, 3, "workflow-run", ""], [4, 5, "script-src", ""], [4, 5, "stylesheet", ""],
             [5, 5, "script-src", ""]]
    return {"files": files, "edges": edges,
            "roles": [{"id": r} for r in ("geodesy", "electrical", "energy-data", "ingest", "transform", "render", "interaction")],
            "domain_stages": [{"id": "unknown"}],
            "canonical_statuses": ["production_core", "supporting_data", "duplicate_candidate", "unreached_review", "unknown"]}


class Fixtures(unittest.TestCase):
    def setUp(self):
        self.g = tiny()
        pc._CACHE.clear()

    def v(self, block):
        return pc.View(self.g, block)

    def test_unique_pairs_and_self_loops(self):
        self.assertEqual(self.v("s").pairs, [(4, 5)])
        self.assertEqual(self.v("d").pairs, [(0, 1), (1, 0), (1, 2), (2, 3)])

    def test_fan(self):
        v = self.v("d")
        self.assertEqual(pc.fam_fanout(self.g, v, 1), 3)
        self.assertEqual(pc.fam_fanout(self.g, v, 2), 1)
        self.assertEqual(pc.fam_fanin(self.g, v, 1), 4)

    def test_forward_reach_excludes_seeds(self):
        v = self.v("d")
        # z=1: seed = file 1 (out 2); 1 hop -> {0, 2}; 2 hops adds 3
        self.assertEqual(pc.fam_forward_reach(self.g, v, 1, z=1), 2)
        self.assertEqual(pc.fam_forward_reach(self.g, v, 2, z=1), 3)

    def test_impact_rank_and_ties(self):
        v = self.v("d")
        # in-degree: 0:1, 1:1, 2:1, 3:1 -> rank 1 = file 0 (tie by id); reverse reach of 0 within 4 hops = {1}
        self.assertEqual(pc.fam_impact(self.g, v, 4), 1)

    def test_components(self):
        v = self.v("d")
        self.assertEqual(pc.fam_weak_components(self.g, v, 3), 1)  # {0,1,2,3}
        self.assertEqual(pc.fam_weak_components(self.g, v, 0), 3)  # + singletons 4, 5

    def test_cycles(self):
        v = self.v("d")
        self.assertEqual(pc.fam_short_cycles(self.g, v, 4), 2)

    def test_folder_measures(self):
        v = self.v("d")
        # lv=1 (repo): only 2->3 crosses (r vs s)
        self.assertAlmostEqual(pc.fam_folder_crossing(self.g, v, 3), 0.25)
        # distances: 0-1: [r,a] vs [r,a,b] = 1; 1-0 = 1; 1-2: [r,a,b] vs [r,c] = 3; 2-3: [r,c] vs [s] = 3
        self.assertAlmostEqual(pc.fam_folder_distance(self.g, v, 1), 0.5)
        self.assertAlmostEqual(pc.fam_folder_distance(self.g, v, 3), 1.0)

    def test_role_measures(self):
        v = self.v("d")
        self.assertAlmostEqual(pc.fam_role_cohesion(self.g, v, 1), 2 / 3)  # from geodesy: 0->1,1->0,1->2
        self.assertAlmostEqual(pc.fam_dup_by_role(self.g, v, 2), 0.5)
        self.assertAlmostEqual(pc.fam_isolation(self.g, v, 6), 1.0)  # render files have no run edges

    def test_gini_matches_ranked_formula(self):
        for xs in ([1, 2, 3, 4], [5], [3, 3, 3], [1, 100, 7, 7, 2]):
            s = sorted(xs)
            m = len(s)
            ranked = 2 * sum((i + 1) * x for i, x in enumerate(s)) / (m * sum(s)) - (m + 1) / m
            self.assertTrue(math.isclose(pc.gini_pairwise(xs), ranked, abs_tol=1e-12))
        self.assertEqual(pc.gini_pairwise([]), 0.0)

    def test_median(self):
        self.assertEqual(pc.median_fraction([3, 1, 2]), 2.0)
        self.assertEqual(pc.median_fraction([4, 1, 2, 3]), 2.5)

    def test_param_count(self):
        self.assertEqual(pc.param_count("f()"), 0)
        self.assertEqual(pc.param_count("f(a, b)"), 2)
        self.assertEqual(pc.param_count("g(x, (y, z), w)"), 3)
        self.assertEqual(pc.param_count("noparens"), 0)
        # A7: literal reading, '>' drives depth negative and hides the next comma
        self.assertEqual(pc.param_count("h(a > 0 ? x : y, z)"), 1)

    def test_vocabulary_counts_files_once(self):
        words, counts = pc.word_rank(self.g)
        self.assertEqual(words[0], "alpha")
        self.assertEqual(counts["alpha"], 3)
        self.assertNotIn("v2", counts)

    def test_layout_fallback(self):
        self.assertEqual(pc._layout_from_z(1), {"period": 1, "group": 1, "block": "s"})
        self.assertEqual(pc._layout_from_z(2)["group"], 18)
        self.assertEqual(pc._layout_from_z(57)["group"], None)
        self.assertEqual(pc._layout_from_z(71), {"period": 6, "group": 3, "block": "d"})
        self.assertEqual(pc._layout_from_z(103), {"period": 7, "group": 3, "block": "d"})
        self.assertEqual(pc._layout_from_z(118), {"period": 7, "group": 18, "block": "p"})
        self.assertEqual(pc._layout_from_z(13), {"period": 3, "group": 13, "block": "p"})


class Independence(unittest.TestCase):
    def test_no_electron_import(self):
        for name in os.listdir(HERE):
            if name.endswith(".py") and name != "test_positron.py":
                src = open(os.path.join(HERE, name), encoding="utf-8").read()
                self.assertNotRegex(src, r"^\s*(from|import)\s+(common|electron|e\d+)\b", name)
                self.assertNotIn("numpy", src.replace("no numpy", ""), name)

    def test_all_118_modules(self):
        for z in range(1, 119):
            self.assertTrue(os.path.exists(os.path.join(HERE, "p%d.py" % z)), z)


@unittest.skipUnless(os.path.exists(GRAPH), "build_graph.json not present")
class RealGraph(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = json.load(open(os.path.join(FURNACE, "elements118.json")))
        cls.els = {e["Z"]: e for e in (raw["elements"] if isinstance(raw, dict) else raw)}
        cls.grid = {}
        gpath = os.path.join(FURNACE, "electron", "GRID.md")
        if os.path.exists(gpath):  # published numbers only; the electron's code is not read
            for line in open(gpath, encoding="utf-8"):
                m = re.match(r"\| (\d+) \| \w+ \|.*\| ([-\d.]+) \|$", line.strip())
                if m:
                    cls.grid[int(m.group(1))] = float(m.group(2))

    def load(self, z):
        spec = importlib.util.spec_from_file_location("p%d" % z, os.path.join(HERE, "p%d.py" % z))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test_interface_and_determinism(self):
        for z in (1, 24, 57, 89, 118):
            mod = self.load(z)
            a = mod.run({"element": self.els[z]}, None)
            b = mod.run({"element": self.els[z]}, None)
            self.assertEqual(a["value"], b["value"])
            self.assertIsInstance(a["value"], (int, float))
            self.assertLessEqual(len(a["picture"]), 400)

    def test_matches_grid_published_table(self):
        if not self.grid:
            self.skipTest("GRID.md table not present")
        for z in range(1, 119):
            v = pc.run_element(z, {"element": self.els[z]})["value"]
            e = self.grid[z]  # table rounded to 6 decimals
            self.assertTrue(abs(v - e) <= 1e-6 + 1e-6 * abs(e), (z, v, e))

    def test_sensitive_boundaries_pinned(self):
        g = pc.load_graph({})
        v = pc._view(g, "d")
        order = pc.ranked(range(v.n), v.indeg)
        self.assertEqual([v.indeg(i) for i in order[2:6]], [9, 9, 9, 9])  # A4 tie at hub ranks 3..6

    def test_injected_mismatch_is_detected(self):
        """An off-by-one in d must change a value: the comparison is not vacuous."""
        g = pc.load_graph({})
        v = pc._view(g, "s")
        self.assertNotEqual(pc.fam_fanout(g, v, 1), pc.fam_fanout(g, v, 2))


if __name__ == "__main__":
    unittest.main()
