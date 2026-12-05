"""ELECTRON tests: every Z present, runs on xp=numpy, deterministic, evidence keys well formed."""
import importlib.util
import json
import os
import re
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
GRAPH = "/tmp/site8/explore-code/build_graph.json"


def load(z):
    spec = importlib.util.spec_from_file_location("electron_test_e%d" % z, os.path.join(HERE, "e%d.py" % z))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def common():
    load(1)._common()
    return sys.modules["furnace_electron_common"]


EVIDENCE = re.compile(r"^[^@\s]+@[0-9a-f]{40} \S.*:1-\d+$")
PRIMS = {"circle", "line", "rect", "poly", "text"}
COLOURS = {"cyan", "blue", "grey", "white", "line"}


@unittest.skipUnless(os.path.exists(GRAPH), "build_graph.json not present")
class TestElectron(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = {z: load(z).run({}, np) for z in range(1, 119)}

    def test_every_z_present(self):
        names = {f for f in os.listdir(HERE) if re.fullmatch(r"e\d+\.py", f)}
        self.assertEqual(names, {"e%d.py" % z for z in range(1, 119)})
        for z in range(1, 119):
            self.assertEqual(load(z).Z, z)

    def test_runs_numpy_and_shape(self):
        for z, r in self.out.items():
            self.assertEqual(r["Z"], z)
            v = r["value"]
            self.assertIsInstance(v, (int, float), z)
            self.assertNotIsInstance(v, bool)
            self.assertTrue(v == v, "NaN at Z=%d" % z)
            self.assertTrue(r["measures"])
            pic = r["picture"]
            self.assertTrue(0 < len(pic) <= 400, z)
            for p in pic:
                self.assertIn(p["t"], PRIMS)
                self.assertIn(p["c"], COLOURS)
            json.dumps(r)

    def test_evidence_keys(self):
        named = 0
        for z, r in self.out.items():
            self.assertLessEqual(len(r["evidence"]), r["params"]["v"])
            self.assertEqual(len(r["evidence"]), len(r["files"]))
            for e in r["evidence"]:
                self.assertRegex(e, EVIDENCE)
            named += bool(r["evidence"])
        self.assertGreaterEqual(named, 110)

    def test_deterministic(self):
        again = {z: load(z).run({}, np) for z in range(1, 119)}
        self.assertEqual(json.dumps(self.out, sort_keys=True), json.dumps(again, sort_keys=True))

    def test_layout_and_families(self):
        c = common()
        fams = {}
        for z in range(1, 119):
            fams.setdefault(c.element_params(z, {})["family"], []).append(z)
        self.assertEqual(len(fams), 20)
        self.assertEqual(fams["L"], list(range(57, 71)))
        self.assertEqual(fams["A"], list(range(89, 103)))
        self.assertEqual(fams["3"], [21, 39, 71, 103])
        self.assertEqual(fams["18"], [2, 10, 18, 36, 54, 86, 118])
        # ctx["element"] (FURNACE v1 keys) wins over fallbacks
        p = c.element_params(26, {"element": {"Z": 26, "group": 8, "period": 4, "block": "d",
                                              "en": 2.0, "valence": 8}})
        self.assertEqual((p["d"], p["v"], p["q"], p["edge_block"]), (4, 8, 0.5, "d"))

    def test_column_monotone(self):
        # fan-out / fan-in counts fall as the threshold d (period) rises
        for col in ([1, 3, 11, 19, 37, 55, 87], [4, 12, 20, 38, 56, 88]):
            vals = [self.out[z]["value"] for z in col]
            self.assertEqual(vals, sorted(vals, reverse=True), col)

    def test_hand_check_fanout(self):
        g = json.load(open(GRAPH))
        kinds = set(common().BLOCK_EDGES["s"])
        pairs = {(a, b) for a, b, k, _ in g["edges"] if k in kinds and a != b}
        out = {}
        for a, _b in pairs:
            out[a] = out.get(a, 0) + 1
        self.assertEqual(self.out[1]["value"], sum(1 for x in out.values() if x >= 1))
        self.assertEqual(self.out[11]["value"], sum(1 for x in out.values() if x >= 3))


if __name__ == "__main__":
    unittest.main()
