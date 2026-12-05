#!/usr/bin/env python3
"""Tests for tools/explore/clean/units.py (unittest, no network).
Run: python -m unittest tools/explore/clean/test_units.py"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import units as U  # noqa: E402

C1, C2, C3 = "a" * 40, "b" * 40, "c" * 40
RULES = dict(U.DEFAULT_RULES, min_tokens=5)


def mh(seed, change=0):
    """64-value MinHash; `change` values differ from the seed signature."""
    base = [(seed * 1000 + i) for i in range(64)]
    return [v + 7 if i < change else v for i, v in enumerate(base)]


def unit(uid, repo, path, a, b, name, exact, struct, sig, kind="function", tokens=40, commit=None, blob="f" * 40):
    return {"unit_id": uid, "repo": repo, "commit": commit or {"r1": C1, "r2": C2, "r3": C3}[repo], "path": path,
            "blob": blob, "kind": kind, "name": name, "line_from": a, "line_to": b, "n_tokens": tokens,
            "exact_hash": exact, "struct_hash": struct, "minhash": sig}


def graph(files, core=("r1",)):
    return {"schema": "explore-build-graph-v1", "cut": "2026-12-05T13:33:26+00:00",
            "repos": [{"repo": r, "commit": c, "core": r in core} for r, c in (("r1", C1), ("r2", C2), ("r3", C3))],
            "files": [dict({"canonical_status": "unknown", "reachable": False, "entry": False}, **f) for f in files]}


class KeyTests(unittest.TestCase):
    def test_key_round_trip_with_spaces_in_path(self):
        k = U.make_key("r1", C1, "dir with space/a b.js", 3, 9, "e" * 40)
        self.assertEqual(k, f"r1@{C1} dir with space/a b.js:3-9 {'e' * 40}")
        p = U.parse_key(k)
        self.assertEqual((p["repo"], p["commit"], p["path"], p["first"], p["last"], p["blob"]),
                         ("r1", C1, "dir with space/a b.js", 3, 9, "e" * 40))

    def test_jaccard(self):
        self.assertEqual(U.est_jaccard(mh(1), mh(1)), 1.0)
        self.assertAlmostEqual(U.est_jaccard(mh(1), mh(1, change=16)), 0.75)


class RunTests(unittest.TestCase):
    def setUp(self):
        self.files = [
            {"id": 0, "repo": "r1", "path": "core/geo.js", "lines": 100, "canonical_status": "production_core",
             "reachable": True},
            {"id": 1, "repo": "r2", "path": "copy/app.js", "lines": 50},
            {"id": 2, "repo": "r3", "path": "other/tool.js", "lines": 20},
            {"id": 3, "repo": "r2", "path": "single.js", "lines": 10},
        ]
        self.units = [
            # exact copy across three files; canonical must be file 0 (production_core, core repo)
            unit("u1", "r2", "copy/app.js", 1, 10, "dist", "E1", "S1", mh(1)),
            unit("u0", "r1", "core/geo.js", 20, 29, "dist", "E1", "S1", mh(1)),
            unit("u2", "r3", "other/tool.js", 1, 20, "dist", "E1", "S1", mh(1)),
            # struct-only copy (renamed)
            unit("u3", "r1", "core/geo.js", 40, 49, "bear", "E2", "S2", mh(2)),
            unit("u4", "r2", "copy/app.js", 20, 29, "heading", "E3", "S2", mh(2)),
            # nested unit inside u1's file range duplicates something too: must be dropped (outer kept)
            unit("u5", "r1", "core/geo.js", 60, 64, "inner", "E4", "S4", mh(4)),
            unit("u6", "r2", "copy/app.js", 3, 7, "inner", "E4", "S4", mh(4)),
            # near variant (Jaccard 0.875)
            unit("u7", "r1", "core/geo.js", 70, 79, "area", "E5", "S5", mh(5)),
            unit("u8", "r2", "copy/app.js", 31, 40, "area2", "E6", "S6", mh(5, change=8)),
            # same-file duplicate only: never proposed
            unit("u9", "r2", "single.js", 1, 4, "twice", "E7", "S7", mh(7)),
            unit("u10", "r2", "single.js", 5, 8, "twice", "E7", "S7", mh(7)),
            # too small and anonymous: ignored
            unit("u11", "r2", "copy/app.js", 41, 43, "tiny", "E8", "S8", mh(8), tokens=3),
            unit("u12", "r1", "core/geo.js", 90, 93, "tiny", "E8", "S8", mh(8), tokens=3),
            unit("u13", "r2", "copy/app.js", 44, 48, "<anonymous>", "E9", "S9", mh(9)),
            unit("u14", "r1", "core/geo.js", 94, 98, "<anonymous>", "E9", "S9", mh(9)),
            # not in the graph
            unit("u15", "r3", "missing.js", 1, 9, "dist", "E1", "S1", mh(1)),
        ]
        self.g = graph(self.files)

    def run_it(self, src=None, **kw):
        return U.run(self.g, self.units, RULES, src, **kw)

    def by_name(self, records):
        return {(r["file_id"], r["unit_name"]): r for r in records}

    def test_exact_struct_near_and_targets(self):
        records, shares, counts, top = self.run_it()
        r = self.by_name(records)
        target = U.make_key("r1", C1, "core/geo.js", 20, 29, "f" * 40)
        self.assertEqual(r[(1, "dist")]["category"], "unit-duplicate-of " + target)
        self.assertEqual(r[(1, "dist")]["confidence"], 0.9)          # no clone given: exact, not byte-identical
        self.assertEqual(r[(1, "dist")]["target_file_id"], 0)
        self.assertEqual(r[(1, "heading")]["confidence"], 0.55)
        self.assertEqual(r[(1, "heading")]["relation"], "struct")
        self.assertEqual(r[(1, "area2")]["relation"], "near")
        self.assertLess(r[(1, "area2")]["confidence"], 0.6)
        self.assertNotIn((0, "dist"), r)                              # the canonical is never proposed
        for rec in records:
            self.assertNotEqual(rec["file_id"], rec["target_file_id"])
            self.assertEqual(rec["proposer"], "units.py")
            for f in ("file_id", "key", "category", "reason", "evidence", "confidence", "proposer"):
                self.assertIn(f, rec)
            U.parse_key(rec["key"])
            U.parse_key(rec["category"].split(" ", 1)[1])

    def test_whole_file_unit(self):
        records, *_ = self.run_it()
        r = self.by_name(records)
        self.assertTrue(r[(2, "dist")]["covers_whole_file"])
        self.assertIn("whole file", r[(2, "dist")]["reason"])
        self.assertFalse(r[(1, "dist")]["covers_whole_file"])

    def test_nested_same_file_small_anonymous_ungraphed(self):
        records, shares, counts, top = self.run_it()
        names = {(r["file_id"], r["unit_name"]) for r in records}
        self.assertNotIn((1, "inner"), names)                         # inside dist 1-10 in file 1
        self.assertNotIn((3, "twice"), names)                         # duplicate only within one file
        self.assertFalse(any(n in ("tiny", "<anonymous>") for _, n in names))
        self.assertEqual(counts["units_dropped"], {"below_min_tokens": 2, "anonymous": 2, "not_in_build_graph": 1})
        self.assertGreaterEqual(counts["nested_dropped"], 1)

    def test_shares(self):
        records, shares, counts, top = self.run_it()
        s = {x["file_id"]: x for x in shares}
        self.assertEqual(len(shares), 4)
        # file 1: dist 1-10, heading 20-29, area2 31-40 -> 30 of 50 lines; exact (>=0.9) only dist -> 10
        self.assertEqual(s[1]["duplicated_lines"], 30)
        self.assertEqual(s[1]["share"], 0.6)
        self.assertEqual(s[1]["duplicated_lines_exact"], 10)
        self.assertEqual(s[0]["share"], 0.0)
        self.assertEqual(s[2]["share"], 1.0)
        self.assertEqual(s[3]["share"], 0.0)

    def test_near_copy_files_are_left_to_families(self):
        records, shares, counts, top = self.run_it(near_copy_files=0.1)
        self.assertFalse(any(r["file_id"] == 1 for r in records))
        self.assertGreater(counts["skipped_whole_file_near_copy"], 0)

    def test_byte_identical_with_clones(self):
        with tempfile.TemporaryDirectory() as d:
            for repo, path, lines in (("r1", "core/geo.js", 100), ("r2", "copy/app.js", 50),
                                      ("r3", "other/tool.js", 20), ("r2", "single.js", 10)):
                p = Path(d, repo, path)
                p.parent.mkdir(parents=True, exist_ok=True)
                body = [f"x{i}" for i in range(lines)]
                if path == "core/geo.js":
                    body[19:29] = [f"line {i}" for i in range(10)]
                if path == "copy/app.js":
                    body[0:10] = [f"line {i}" for i in range(10)]
                if path == "other/tool.js":
                    body[0:20] = [f"  line {i}" for i in range(20)]
                p.write_text("\n".join(body))
            records, *_ = self.run_it(src=d)
            r = self.by_name(records)
            self.assertEqual(r[(1, "dist")]["confidence"], 1.0)
            self.assertEqual(r[(1, "dist")]["relation"], "byte-identical")
            self.assertEqual(r[(2, "dist")]["confidence"], 0.9)        # indentation differs

    def test_canonical_prefers_core_and_status(self):
        self.files[0]["canonical_status"] = "duplicate_candidate"
        self.files[1]["canonical_status"] = "production_core"
        self.g = graph(self.files, core=("r2",))
        records, *_ = self.run_it()
        r = self.by_name(records)
        self.assertEqual(r[(0, "dist")]["target_file_id"], 1)

    def test_deterministic_and_top(self):
        a = self.run_it()
        b = U.run(self.g, list(reversed(self.units)), RULES, None)
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))
        self.assertEqual(a[3][0]["name"], "dist")
        self.assertEqual(a[3][0]["files"], 3)


class MainTests(unittest.TestCase):
    def test_main_writes_contract_files(self):
        try:
            import pyarrow as pa
            import pyarrow.parquet as pq
        except ImportError:
            self.skipTest("pyarrow not installed")
        t = RunTests()
        t.setUp()
        with tempfile.TemporaryDirectory() as d:
            gp, up = Path(d, "g.json"), Path(d, "u.parquet")
            gp.write_text(json.dumps(t.g))
            pq.write_table(pa.Table.from_pylist(t.units), up)
            out, sh = Path(d, "o", "units.json"), Path(d, "o", "shares.json")
            rules = Path(d, "rules.json")
            rules.write_text(json.dumps({"cluster": {"min_tokens": 5}}))
            import contextlib
            import io
            with contextlib.redirect_stdout(io.StringIO()):
                U.main(["--graph", str(gp), "--units", str(up), "--rules", str(rules), "--out", str(out),
                        "--shares", str(sh)])
            p = json.loads(out.read_text())
            self.assertEqual(p["schema"], "clean-proposals-v1")
            self.assertEqual(p["proposer"], "units.py")
            self.assertEqual(p["graph_cut"], t.g["cut"])
            self.assertTrue(p["proposals"])
            s = json.loads(sh.read_text())
            self.assertEqual(s["schema"], "clean-unit-shares-v1")
            self.assertEqual(len(s["files"]), 4)


if __name__ == "__main__":
    unittest.main()
