import copy
import unittest

from gridatlas_build import derive


class GridAtlasBuildTests(unittest.TestCase):
    def setUp(self):
        self.graph = {
            "cut": "2026-12-12T00:00:00Z",
            "repos": [{"repo": r, "commit": r * 2} for r in ("gridatlas", "input", "caller", "unrelated")],
            "files": [{"id": i, "repo": r, "path": p, "role": "other"} for i, r, p in
                      [(0, "gridatlas", "main.js"), (1, "gridatlas", "ui.js"), (2, "input", "lib.js"),
                       (3, "caller", "index.html"), (4, "unrelated", "other.js")]],
            "edges": [[0, 1, "import"], [0, 2, "import"], [3, 1, "link"], [3, 4, "import"]],
        }
        self.kuiper = {"cut": self.graph["cut"], "commit": "gridatlasgridatlas",
                       "folders": [["", -1, 0]], "files": [["main.js", 0, 11], ["ui.js", 0, 12]],
                       "counts": {"edges_inside": 1, "edges_out": 1, "edges_in": 1}}
        self.contract = {"lanes": [{"id": "runtime", "files": ["main.js", "not-indexed.js"]}]}

    def test_only_core_and_direct_peers(self):
        data = derive(self.graph, self.kuiper, self.contract)
        self.assertEqual([r["repo"] for r in data["rim"]], ["caller", "input"])
        self.assertEqual(data["rim"][0]["edges"], [["inbound", "link", "index.html", "ui.js"]])
        self.assertEqual(data["rim"][1]["edges"], [["outbound", "import", "main.js", "lib.js"]])
        self.assertEqual(data["internal"], [["main.js", "ui.js", "import"]])
        self.assertNotIn("link", data["import_kinds"])
        refs = data["contract"]["lanes"][0]["indexed_refs"]
        self.assertEqual([r["key"] for r in refs], [11, None])
        self.assertIsNone(refs[1]["source"])

    def test_refuses_mixed_inputs_and_missing_edges(self):
        for field, invalid in [("cut", "elsewhere"), ("commit", "other")]:
            k = {**self.kuiper, field: invalid}
            with self.assertRaises(ValueError):
                derive(self.graph, k, self.contract)
        g = copy.deepcopy(self.graph)
        g["edges"].pop(1)
        with self.assertRaisesRegex(ValueError, "Edge inventory"):
            derive(g, self.kuiper, self.contract)


if __name__ == "__main__":
    unittest.main()
