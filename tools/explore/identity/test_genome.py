"""Tests for identity/genome.py. Run: python3 -m unittest test_genome (from this folder).

Uses the real inputs (build_graph.json, /home/claude/src, Vedic fingerprints) and the committed run in
/tmp/vk/7; skips if they are absent. The determinism test rebuilds into a temp dir (reusing the extractor
output, which is itself a pure function of the file bytes) and compares bytes.
"""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import genome  # noqa: E402

GRAPH = "/tmp/site7/explore-code/build_graph.json"
OUT = "/tmp/vk/7"
IDENTITY = os.path.join(OUT, "identity.json")
VERDICTS = {"unique", "copy-of", "near-copy-of", "family-shared"}
EVIDENCE_PREFIXES = ("sha256:", "blob:", "file:", "line-jaccard:", "family:", "familysha:", "vedic:", "estate-copies:")


def sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


@unittest.skipUnless(os.path.exists(GRAPH) and os.path.exists(IDENTITY), "inputs or identity.json missing")
class IdentityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(GRAPH) as fh:
            cls.graph = json.load(fh)
        with open(IDENTITY) as fh:
            cls.ident = json.load(fh)

    def test_every_file_covered(self):
        ids = {str(f["id"]) for f in self.graph["files"]}
        self.assertEqual(ids, set(self.ident["files"]))
        self.assertEqual(self.ident["checks"]["files_covered"], len(ids))

    def test_verdict_counts_add_up(self):
        counts = self.ident["counts"]["verdicts"]
        self.assertTrue(set(counts) <= VERDICTS)
        self.assertEqual(sum(counts.values()), len(self.graph["files"]))
        seen = {}
        for v in self.ident["files"].values():
            seen[v["verdict"]["verdict"]] = seen.get(v["verdict"]["verdict"], 0) + 1
        self.assertEqual(seen, counts)

    def test_evidence_keys_present(self):
        for k, v in self.ident["files"].items():
            vd = v["verdict"]
            self.assertIn(vd["verdict"], VERDICTS, k)
            self.assertTrue(vd["evidence"], f"file {k} has no evidence")
            for e in vd["evidence"]:
                self.assertTrue(e.startswith(EVIDENCE_PREFIXES), f"file {k}: unkeyed evidence {e!r}")
            if vd["verdict"] in ("copy-of", "near-copy-of"):
                self.assertIsNotNone(vd["of"], k)
                self.assertIn(f"file:{vd['of_file']}", vd["evidence"])
                self.assertNotEqual(vd["of_file"], v["id"])
            else:
                self.assertIsNone(vd["of"], k)
            self.assertRegex(v["keys"]["sha256"], r"^[0-9a-f]{64}$")
            self.assertRegex(v["keys"]["git_blob"], r"^[0-9a-f]{40}$")

    def test_near_copy_targets_are_not_circular(self):
        files = self.ident["files"]
        for k, v in files.items():
            seen, cur = set(), v
            while cur["verdict"]["verdict"] in ("copy-of", "near-copy-of"):
                self.assertNotIn(cur["id"], seen, f"cycle from {k}")
                seen.add(cur["id"])
                cur = files[str(cur["verdict"]["of_file"])]

    def test_keys_match_bytes_on_disk(self):
        for f in self.graph["files"][:: max(1, len(self.graph["files"]) // 50)]:
            v = self.ident["files"][str(f["id"])]
            path = os.path.join("/home/claude/src", f["repo"], f["path"])
            self.assertEqual(sha(path), v["keys"]["sha256"])

    def test_function_view(self):
        n = 0
        for v in self.ident["files"].values():
            for fn in v["functions"]:
                n += 1
                self.assertIn(fn["family_basis"], ("exact", "matched", "unnumbered"))
                self.assertEqual(fn["family"] is None, fn["family_basis"] == "unnumbered")
                self.assertRegex(fn["family_sha"], r"^[0-9a-f]{64}$")
                self.assertIn(fn["verdict"], ("copy", "copy-estate", "name-twin", "unique"))
        self.assertEqual(n, self.ident["counts"]["functions"])

    def test_reproduction_checks(self):
        c = self.ident["checks"]
        self.assertEqual(c["vedic"]["candidate_clusters_reproduced"], c["vedic"]["candidate_clusters_published"])
        self.assertEqual(c["genome_spider"]["hash_reproduced"], c["genome_spider"]["recorded_copies_in_graph"])
        self.assertLessEqual(c["modular"]["family_sha_to_several_numbers"], 5)

    @unittest.skipUnless(os.path.exists(os.path.join(OUT, "extract.jsonl")), "extract.jsonl missing")
    def test_determinism(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            shutil.copyfile(os.path.join(OUT, "extract.jsonl"), os.path.join(tmp, "extract.jsonl"))
            genome.main(["--graph", GRAPH, "--src", "/home/claude/src", "--fingerprints",
                         "/home/claude/vedic-/fingerprints", "--out", tmp, "--reuse-extract"])
            self.assertEqual(sha(os.path.join(tmp, "identity.json")), sha(IDENTITY))


class UnitTests(unittest.TestCase):
    def test_logical_group_key_strips_timestamp(self):
        self.assertEqual(genome.logical_group_key("a/b/202609011950-geodesy.js"), "a/b::geodesy.js")
        self.assertEqual(genome.logical_group_key("geodesy.js"), "::geodesy.js")

    def test_preference_prefers_reachable_then_non_release(self):
        base = {"reachable": False, "canonical_status": "unknown", "repo": "r", "id": 1}
        a = dict(base, path="releases/202601010000/x.js", reachable=True, id=1)
        b = dict(base, path="x.js", id=2)
        c = dict(base, path="src/x.js", id=3)
        d = dict(base, path="releases/1/x.js", id=4)
        self.assertLess(genome.preference(a), genome.preference(b))
        self.assertLess(genome.preference(c), genome.preference(d))


if __name__ == "__main__":
    unittest.main()


def test_no_tmp_inputs_lite(tmp_path, monkeypatch):
    """CI layout only (_site/explore-code/build_graph.json + ./clones), no /tmp inputs, no node: lite identity."""
    import json as _json
    import genome as _g
    (tmp_path / "clones" / "r").mkdir(parents=True)
    body = "\n".join("line number %d of the shared code" % k for k in range(40)) + "\n"
    (tmp_path / "clones" / "r" / "a.js").write_text(body)
    (tmp_path / "clones" / "r" / "b.js").write_text(body)
    (tmp_path / "clones" / "r" / "c.js").write_text(body + "one more distinct line here\n")
    files = [{"id": k, "repo": "r", "path": p, "lines": 40, "reachable": k == 0, "canonical_status": "x"}
             for k, p in enumerate(("a.js", "b.js", "c.js", "missing.js"))]
    (tmp_path / "_site" / "explore-code").mkdir(parents=True)
    (tmp_path / "_site" / "explore-code" / "build_graph.json").write_text(_json.dumps(
        {"cut": "t", "repos": [{"repo": "r", "commit": "c0"}], "files": files}))
    monkeypatch.chdir(tmp_path)
    for k in ("EXPLORE_GRAPH", "EXPLORE_SRC", "EXPLORE_WORK", "EXPLORE_FINGERPRINTS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(_g.shutil, "which", lambda n: None)  # behave as if node were missing
    assert _g.main([]) == 0
    out = _json.loads((tmp_path / "_work" / "7" / "identity-files.json").read_text())
    assert out["mode"] == "lite" and "node" in out["lite_reason"]
    v = {int(k): f["verdict"]["verdict"] for k, f in out["files"].items()}
    assert v == {0: "unique", 1: "copy-of", 2: "near-copy-of", 3: "unknown"}
    blob = _json.dumps(out)
    assert "shared code" not in blob and "/tmp" not in blob  # photon rule: keys only, no code text
    assert out["files"]["1"]["keys"]["key"].startswith("r@c0 b.js:1-40 ")
