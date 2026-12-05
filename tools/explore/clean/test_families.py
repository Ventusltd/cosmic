"""Tests for clean/families.py (contract shape, targets stay, determinism)."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import families  # noqa: E402

IDENT = "/tmp/vk/7/identity-files.json"
GRAPH = "/tmp/site7/explore-code/build_graph.json"


@unittest.skipUnless(os.path.exists(IDENT) and os.path.exists(GRAPH), "inputs missing")
class FamiliesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = families.build(IDENT, GRAPH, "/home/claude/src")

    def test_contract_shape(self):
        self.assertEqual(self.res["schema"], "clean-proposals-v1")
        for r in self.res["proposals"]:
            for k in ("file_id", "key", "category", "reason", "evidence", "confidence", "proposer"):
                self.assertIn(k, r)
            self.assertTrue(r["category"].startswith("near-copy-of "))
            self.assertGreaterEqual(r["similarity"], families.MIN_SIM)
            self.assertTrue(0 < r["confidence"] <= 1)
            self.assertTrue(r["evidence"])

    def test_targets_stay(self):
        set_aside = {r["file_id"] for r in self.res["proposals"]}
        for r in self.res["proposals"]:
            self.assertNotIn(r["target_file_id"], set_aside)
            self.assertNotEqual(r["target_file_id"], r["file_id"])

    def test_deterministic(self):
        self.assertEqual(json.dumps(self.res, sort_keys=True),
                         json.dumps(families.build(IDENT, GRAPH, "/home/claude/src"), sort_keys=True))


if __name__ == "__main__":
    unittest.main()
