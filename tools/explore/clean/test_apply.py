"""Tests for clean/apply.py (clean-manifest-v1). Run: python3 -m pytest clean/test_apply.py"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import apply  # noqa: E402

C = "a" * 40
B = "b" * 40


def graph(n=8):
    return {"cut": "cut-1", "repos": [{"repo": "r", "commit": C}, {"repo": "s", "commit": C}],
            "files": [{"id": i, "repo": "r" if i < 6 else "s", "path": "d/f%d.js" % i, "lines": 10} for i in range(n)]}


def key(i, a=1, b=10, repo=None):
    return "%s@%s d/f%d.js:%d-%d %s" % (repo or ("r" if i < 6 else "s"), C, i, a, b, B)


def rec(i, cat, conf=0.9, proposer="noise.py", target=None, **kw):
    r = {"file_id": i, "key": key(i), "category": cat + ((" " + target) if target else ""),
         "reason": "because", "evidence": ["fact"], "confidence": conf, "proposer": proposer}
    r.update(kw)
    return r


def run(recs, **kw):
    return apply.merge(graph(), [("p.json", {"schema": "clean-proposals-v1", "proposer": "t", "graph_cut": "cut-1"},
                                  recs)], **kw)


def aside(m):
    return {x["file_id"]: x for x in m["set_aside"]}


class KeyTests(unittest.TestCase):
    def test_parse_key(self):
        k = apply.parse_key("globalgrid2050@%s a b/c.js:3-9 %s" % (C, B))
        self.assertEqual(k, ("globalgrid2050", C, "a b/c.js", 3, 9, B))
        self.assertIsNone(apply.parse_key("r@%s x.js:9-3 %s" % (C, B)))
        self.assertIsNone(apply.parse_key("r x.js:1-3 %s" % B))
        self.assertEqual(apply.parse_key("r@%s x.js:1-3 -" % C)[5], "-")

    def test_parse_category(self):
        self.assertEqual(apply.parse_category("keep"), ("keep", None))
        self.assertEqual(apply.parse_category("near-copy-of " + key(1))[0], "near-copy-of")
        self.assertIsNone(apply.parse_category("near-copy-of")[0])
        self.assertIsNone(apply.parse_category("noise-generated " + key(1))[0])
        self.assertIsNone(apply.parse_category("delete-it")[0])


class MergeTests(unittest.TestCase):
    def test_partition_and_counts(self):
        m = run([rec(1, "noise-vendored"), rec(2, "near-copy-of", target=key(3), proposer="families.py")])
        c = m["counts"]
        self.assertEqual(c["main_view"] + c["set_aside"], c["files"])
        self.assertEqual(sorted(aside(m)), [1, 2])
        self.assertEqual(len(m["main_view"]), 6)
        self.assertEqual(c["by_category"], {"noise-vendored": 1, "near-copy-of": 1})
        self.assertEqual(sum(v["main_view"] + v["set_aside"] for v in c["by_repo"].values()), 8)
        self.assertTrue(m["dry_run"])
        self.assertIn("dry run", m["summary"])
        self.assertIn("Nothing was deleted", m["summary"])

    def test_threshold_and_keep(self):
        m = run([rec(1, "noise-minified", conf=0.5), rec(2, "noise-minified", conf=0.7), rec(2, "keep", conf=0.8),
                 rec(3, "noise-minified", conf=0.7), rec(3, "keep", conf=0.3)])
        self.assertEqual(sorted(aside(m)), [3])
        self.assertEqual(aside(m)[3]["also_proposed"][0]["category"], "keep")
        self.assertEqual(sorted(aside(run([rec(1, "noise-minified", conf=0.5)], min_confidence=0.4))), [1])

    def test_human_wins(self):
        m = run([rec(1, "noise-generated", conf=1.0), rec(1, "keep", conf=0.1, proposer="human:owner")])
        self.assertEqual(aside(m), {})

    def test_tie_breaks_by_category_order(self):
        m = run([rec(1, "unit-duplicate-of", target=key(2), proposer="units.py"), rec(1, "noise-generated")])
        self.assertEqual(aside(m)[1]["category"], "noise-generated")

    def test_partial_units_are_annotations(self):
        r = rec(1, "unit-duplicate-of", target=key(2, 3, 5), proposer="units.py")
        r["key"] = key(1, 3, 6)
        m = run([r])
        self.assertEqual(aside(m), {})
        self.assertEqual(m["annotations"][0]["file_id"], 1)
        self.assertEqual(m["annotations"][0]["target_file_ids"], [2])
        r2 = dict(r, covers_whole_file=True)
        self.assertEqual(sorted(aside(run([r2]))), [1])

    def test_chain_repointed(self):
        m = run([rec(1, "near-copy-of", target=key(2)), rec(2, "family-older-than", target=key(3))])
        a = aside(m)
        self.assertEqual(a[1]["target_file_id"], 3)
        self.assertEqual(a[1]["repointed_from"], key(2))
        self.assertNotIn(3, a)

    def test_cycle_keeps_smallest_key(self):
        m = run([rec(1, "near-copy-of", target=key(2)), rec(2, "near-copy-of", target=key(1))])
        self.assertEqual(sorted(aside(m)), [2])
        self.assertEqual(aside(m)[2]["target_file_id"], 1)
        self.assertTrue(any("cycle" in w for w in m["warnings"]))

    def test_copy_of_noise(self):
        m = run([rec(1, "noise-vendored"), rec(2, "near-copy-of", target=key(1))])
        self.assertEqual(aside(m)[2]["target_set_aside"], "noise-vendored")

    def test_rejections_and_bad_targets(self):
        bad = [rec(1, "nonsense"), dict(rec(2, "keep"), key="garbage"), {"key": key(3)},
               rec(4, "noise-generated", conf=1.5), dict(rec(5, "keep"), key=key(9, repo="zzz"))]
        m = run(bad + [rec(5, "near-copy-of", target="r@%s nope.js:1-2 %s" % (C, B))])
        self.assertEqual(m["counts"]["records_rejected"], 5)
        self.assertEqual(aside(m), {})
        self.assertTrue(any("does not resolve" in w for w in m["warnings"]))

    def test_wrong_schema_and_missing_input(self):
        m = apply.merge(graph(), [("x.json", {"schema": "other"}, [rec(1, "noise-generated")]),
                                  ("families.json", {"missing": True, "proposer": ""}, [])])
        self.assertEqual(m["counts"]["records_rejected"], 1)
        self.assertIn("Not yet available: families.json", m["summary"])

    def test_blob_mismatch_is_warning(self):
        m = run([rec(1, "noise-generated")], blob_lookup=lambda repo, specs: {s: "c" * 40 for s in specs})
        self.assertIn(1, aside(m))
        self.assertTrue(any("blob" in w for w in m["warnings"]))

    def test_deterministic_order_independent(self):
        recs = [rec(1, "noise-vendored"), rec(2, "near-copy-of", target=key(3)), rec(4, "keep"),
                rec(4, "noise-data-blob", conf=0.9)]
        a = json.dumps(run(recs), sort_keys=True)
        b = json.dumps(run(list(reversed(recs))), sort_keys=True)
        self.assertEqual(a, b)


class GuardTests(unittest.TestCase):
    def g2(self, specs):
        g = {"cut": "cut-1", "repos": [{"repo": "r", "commit": C}], "files": []}
        for i, (path, lines, reach) in enumerate(specs):
            g["files"].append({"id": i, "repo": "r", "path": path, "lines": lines, "reachable": reach})
        return g

    def k2(self, g, i):
        f = g["files"][i]
        return "r@%s %s:1-%d %s" % (C, f["path"], f["lines"], B)

    def r2(self, g, i, t, conf=0.95):
        return {"file_id": i, "key": self.k2(g, i), "category": "near-copy-of " + self.k2(g, t), "reason": "x",
                "evidence": ["e"], "confidence": conf, "proposer": "families.py"}

    def m2(self, g, recs):
        return apply.merge(g, [("f.json", {"schema": "clean-proposals-v1"}, recs)])

    def test_size_mismatch_kept(self):
        g = self.g2([("homepage_versions/a.html", 21, True), ("homepage_versions/b.html", 203, True),
                     ("x/c.js", 100, True), ("x/d.js", 80, True)])
        m = self.m2(g, [self.r2(g, 0, 1), self.r2(g, 3, 2)])
        self.assertEqual(sorted(aside(m)), [3])        # 80/100 = 0.8 passes, 21/203 does not
        m = apply.merge(g, [("f.json", {}, [self.r2(g, 0, 1), self.r2(g, 3, 2)])], size_ratio=0.85)
        self.assertEqual(aside(m), {})

    def test_version_helpers(self):
        self.assertEqual(apply.version_of("homepage_versions/v028/index.html"), 28)
        self.assertEqual(apply.version_of("iterations/i0083-x/a.js"), 83)
        self.assertEqual(apply.version_of("solar-bess-topology-v7/a.js"), 7)
        self.assertEqual(apply.version_of("src/view.js"), -1)
        self.assertEqual(apply.version_of("lib/vite.config.js"), -1)

    def test_canonical_rechosen_by_reach_then_version(self):
        g = self.g2([("h/v028/a.html", 100, True), ("h/v031/a.html", 100, True), ("h/v040/a.html", 100, False)])
        # proposer picked v028 by date; v031 is reachable and higher; v040 is higher but unreached
        m = self.m2(g, [self.r2(g, 1, 0), self.r2(g, 2, 0)])
        a = aside(m)
        self.assertEqual(sorted(a), [0, 2])
        self.assertEqual(a[0]["target_file_id"], 1)
        self.assertEqual(a[2]["target_file_id"], 1)
        self.assertTrue(any("re-chosen" in w for w in m["warnings"]))
        self.assertEqual(m["counts"]["main_view"] + m["counts"]["set_aside"], 3)

    def test_unversioned_canonical_not_beaten_by_version(self):
        g = self.g2([("m/202612020205-engine.js", 100, True), ("c/202611180026-sandbox-v9-8.js", 100, True)])
        self.assertEqual(aside(self.m2(g, [self.r2(g, 1, 0)]))[1]["target_file_id"], 0)

    def test_unreached_canonical_gives_way(self):
        g = self.g2([("a/x.js", 100, False), ("b/v2/x.js", 100, True)])
        a = aside(self.m2(g, [self.r2(g, 1, 0)]))
        self.assertEqual(a[0]["target_file_id"], 1)

    def test_no_versions_keeps_proposer_choice(self):
        g = self.g2([("a/x.js", 100, True), ("b/x.js", 100, True)])
        self.assertEqual(aside(self.m2(g, [self.r2(g, 1, 0)]))[1]["target_file_id"], 0)


class CliTests(unittest.TestCase):
    def test_cli_writes_manifest_and_jsonl(self):
        with tempfile.TemporaryDirectory() as d:
            g = os.path.join(d, "g.json")
            json.dump(graph(), open(g, "w"))
            p = os.path.join(d, "noise.json")
            with open(p, "w") as fh:
                fh.write(json.dumps({"schema": "clean-proposals-v1", "proposer": "noise.py"}) + "\n")
                fh.write(json.dumps(rec(1, "noise-generated")) + "\n")
            out = os.path.join(d, "m.json")
            subprocess.run([sys.executable, os.path.join(HERE, "apply.py"), "--graph", g, "--input", p, "--out", out,
                            "--no-verify-blobs"], check=True, capture_output=True)
            m = json.load(open(out))
            self.assertEqual(m["schema"], "clean-manifest-v1")
            self.assertEqual(m["counts"]["set_aside"], 1)
            self.assertEqual(len(m["graph_sha256"]), 64)
            first = open(out).read()
            subprocess.run([sys.executable, os.path.join(HERE, "apply.py"), "--graph", g, "--input", p, "--out", out,
                            "--no-verify-blobs"], check=True, capture_output=True)
            self.assertEqual(open(out).read(), first)


if __name__ == "__main__":
    unittest.main()
