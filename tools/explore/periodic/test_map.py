#!/usr/bin/env python3
"""Tests for map.py (MAPPER). Run: python3 -m unittest test_map -v
Builds the table twice from the live inputs (about 20 s)."""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import map as M  # noqa: E402

HAVE = all(os.path.exists(p) for p in (M.DEFAULTS["graph"], M.DEFAULTS["identity"],
                                       M.DEFAULTS["starmaker"], M.DEFAULTS["elements"]))


class Units(unittest.TestCase):
    def test_quantile_spreads_over_pool(self):
        got = M.quantile_assign([(3, "c"), (1, "a"), (2, "b")], [1, 2, 3])
        self.assertEqual(got, {"a": 1, "b": 2, "c": 3})
        many = M.quantile_assign([(i, "k%02d" % i) for i in range(10)], [7, 8])
        self.assertEqual(sorted(set(many.values())), [7, 8])

    def test_proposed_symbols_unique(self):
        taken = {"Pa", "Pr"}
        a = M.propose_symbol("PARSE", taken)
        b = M.propose_symbol("PARSE", taken)
        self.assertNotIn(a, {"Pa", "Pr"})
        self.assertNotEqual(a, b)

    def test_family_sort(self):
        keys = ["familysha:ab", "family:10", "family:2"]
        self.assertEqual(sorted(keys, key=M.fam_sort), ["family:2", "family:10", "familysha:ab"])

    def test_real_table(self):
        self.assertEqual(len(M.REAL_TABLE), 118)
        self.assertEqual(M.REAL_TABLE[0]["symbol"], "H")
        self.assertEqual(M.REAL_TABLE[117]["symbol"], "Og")


@unittest.skipUnless(HAVE, "estate inputs not present")
class Live(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.out1 = os.path.join(cls.tmp, "a.json")
        cls.out2 = os.path.join(cls.tmp, "b.json")
        cls.d = M.main(["--out", cls.out1])
        M.main(["--out", cls.out2])
        cls.E = {e["key"]: e for e in cls.d["elements"]}
        with open(M.DEFAULTS["graph"]) as fh:
            cls.graph = json.load(fh)

    def test_deterministic(self):
        with open(self.out1, "rb") as a, open(self.out2, "rb") as b:
            self.assertEqual(a.read(), b.read())

    def test_every_file_mapped(self):
        ids = {str(f["id"]) for f in self.graph["files"]}
        self.assertEqual(set(self.d["files"]), ids)
        members = []
        for fid, v in self.d["files"].items():
            self.assertIn(v["element"], self.E)
            self.assertIn(int(fid), self.E[v["element"]]["files"])
        for e in self.E.values():
            members += e["files"]
        self.assertEqual(sorted(members), sorted(int(i) for i in ids))  # each file in exactly one element

    def test_every_family_mapped(self):
        with open(M.DEFAULTS["identity"]) as fh:
            ident = json.load(fh)
        fams = {x["family_key"] for f in ident["files"].values() for x in f["functions"] if x.get("family_key")}
        self.assertTrue(fams <= set(self.d["families"]))
        for v in self.d["families"].values():
            self.assertIn(v["element"], self.E)

    def test_existing_numbers_unchanged(self):
        with open(os.path.join(M.DEFAULTS["starmaker"], "elements", "table.json")) as fh:
            star = json.load(fh)["elements"]
        self.assertEqual(len(star), 47)
        for s in star:
            e = self.E["block:" + s["symbol"]]
            self.assertEqual((e["number"], e["symbol"], e["state"]), (s["number"], s["symbol"], s["state"]))
            self.assertEqual(e["source"], "star-maker")
        with open(os.path.join(M.DEFAULTS["elements"], "catalogue", "elements.json")) as fh:
            cat = json.load(fh)
        for c in cat:
            self.assertEqual((self.E[c["key"]]["number"], self.E[c["key"]]["symbol"]), (c["number"], c["symbol"]))
        reg = os.path.join(M.DEFAULTS["stars"], "blocks", "blocks.json")
        if os.path.exists(reg):
            with open(reg) as fh:
                for b in json.load(fh)["blocks"]:
                    self.assertEqual(self.E["block:" + b["symbol"]]["number"], b["number"])
        nums = [e["number"] for e in self.E.values() if e["number"] is not None]
        self.assertEqual(len(nums), len(set(nums)))

    def test_candidates_never_numbered(self):
        existing = {e["symbol"] for e in self.E.values() if e["status"] == "numbered"}
        cands = [e for e in self.E.values() if e["status"] == "candidate"]
        self.assertTrue(cands)
        props = [e["proposed_symbol"] for e in cands]
        self.assertEqual(len(props), len(set(props)))
        for e in cands:
            self.assertIsNone(e["number"])
            self.assertIsNone(e["symbol"])
            self.assertTrue(e["key"].startswith("candidate:"))
            self.assertTrue(e["proposed_symbol"].startswith("*"))
            self.assertNotIn(e["proposed_symbol"][1:], existing)
        for e in self.E.values():
            if e["status"] == "numbered":
                self.assertIsNone(e["proposed_symbol"])

    def test_unsettled_keep_competing_values(self):
        uns = [e for e in self.E.values() if e["state"] == "UNSETTLED"]
        self.assertEqual(len(uns), 12)
        for e in uns:
            self.assertGreaterEqual(len(e["competing_values"]), 2)
        for e in self.E.values():
            if e["state"] != "UNSETTLED":
                self.assertEqual(e["competing_values"], [])

    def test_axes_and_analogue(self):
        groups = {g["id"] for g in self.d["axes"]["groups"]}
        periods = {p["n"] for p in self.d["axes"]["periods"]}
        for e in self.E.values():
            self.assertIn(e["group"], groups)
            self.assertIn(e["period"], periods)
            a = e["analogue"]
            self.assertTrue(1 <= a["Z"] <= 118)
            self.assertEqual(M.REAL_TABLE[a["Z"] - 1]["symbol"], a["symbol"])
            self.assertTrue(e["evidence"], e["key"])
        self.assertEqual(sum(1 for e in self.E.values() if e["analogue"]["symbol"] == "H"), 1)
        self.assertEqual(sum(1 for e in self.E.values() if e["analogue"]["symbol"] == "C"), 1)


if __name__ == "__main__":
    unittest.main()
