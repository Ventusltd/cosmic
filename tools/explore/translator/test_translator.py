"""Tests for the pictorial translator: python3 -m pytest translator/test_translator.py (or run directly)."""
import collections
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import clarity  # noqa: E402
import glyphs  # noqa: E402

GRAPH = os.environ.get("CLARITY_GRAPH", clarity.DEFAULT_GRAPH)
ROLES = [{"id": "render", "title": "Render (DOM, canvas, maps, HTML)", "colour": "#ff6666"},
         {"id": "transform", "title": "Transform (pure maths and conversion)", "colour": "#00ff88"},
         {"id": "other", "title": "Other", "colour": "#4c5a65"}]
COL = glyphs.palette(ROLES)
RELIGIOUS = re.compile(r"\b(vedic|veda|sutras?|gods?|goddess|temple|karma|mantra|yoga|gita|prayer|divine|holy|sacred|"
                       r"angel|heaven|spiritual|church|bible|scripture|sanskrit|dharma|shiva|vishnu|krishna|brahma|"
                       r"buddha|religion|religious|worship|deity|puja|guru|upanishad)\b", re.I)


def f(i, **kw):
    base = dict(id=i, repo="r", path="a/f%d.js" % i, folder_hierarchy=["r", "a"], lines=100, section=1, block=i + 1,
                title="F%d" % i, synopsis="A JavaScript module in R that draws maps.", role="render", stage="output",
                reachable=True, entry=False, duplicate_of=None, imports=[], dependents=[], kind="JavaScript module")
    base.update(kw)
    return base


def mini_graph():
    # 0 entry -> 1 (core); 0 -> 2 (copy of 1) -> 3 (via: only through the copy); 4 unreached; 5 entry that is a copy
    files = [f(0, entry=True, imports=[1, 2]), f(1, dependents=[0]), f(2, duplicate_of=1, imports=[3], dependents=[0]),
             f(3, dependents=[2]), f(4, reachable=False), f(5, entry=True, duplicate_of=0, imports=[6]),
             f(6, dependents=[5], repo="s", path="b/x.py", folder_hierarchy=["s"])]
    return {"cut": "test", "roles": ROLES, "files": files}


class GlyphTests(unittest.TestCase):
    def test_encodings(self):
        g = glyphs.encode(f(0, lines=10, entry=True, imports=[1, 2, 3], dependents=[4]), COL)
        self.assertEqual((g.colour, g.shape, g.size, g.solid, g.stacked, g.ring, g.rays),
                         ("#ff6666", "square", "XS", True, False, True, 4))
        self.assertEqual(glyphs.encode(f(0, stage="ingest"), COL).shape, "funnel")
        self.assertEqual(glyphs.encode(f(0, stage="transform"), COL).shape, "diamond")
        self.assertEqual(glyphs.encode(f(0, stage="weird"), COL).shape, "circle")
        self.assertEqual([glyphs.encode(f(0, lines=n), COL).size for n in (1, 49, 50, 199, 200, 799, 800, 99999)],
                         ["XS", "XS", "S", "S", "M", "M", "L", "L"])
        self.assertEqual(glyphs.encode(f(0, imports=list(range(20))), COL).rays, 8)
        self.assertEqual(glyphs.encode(f(0, role="nope"), COL).colour, glyphs.FALLBACK_COLOUR)

    def test_svg_reflects_encoding(self):
        solid = glyphs.svg(glyphs.encode(f(0), COL))
        outline = glyphs.svg(glyphs.encode(f(0, reachable=False), COL))
        self.assertIn('fill="#ff6666"', solid)
        self.assertIn('fill="none" stroke="#ff6666"', outline)
        self.assertEqual(solid.count("<rect"), 1)
        self.assertEqual(glyphs.svg(glyphs.encode(f(0, duplicate_of=3), COL)).count("<rect"), 2)
        self.assertNotIn('r="15"', solid)
        self.assertIn('r="15"', glyphs.svg(glyphs.encode(f(0, entry=True), COL)))
        self.assertIn('data-n="3"', glyphs.svg(glyphs.encode(f(0, imports=[1, 2, 3]), COL)))
        self.assertEqual(glyphs.svg(glyphs.encode(f(0, imports=[1, 2, 3]), COL)).count("M"), 3)
        big = glyphs.body(glyphs.encode(f(0, lines=5000), COL))
        small = glyphs.body(glyphs.encode(f(0, lines=5), COL))
        self.assertNotEqual(big, small)

    def test_keys_unique_per_picture(self):
        seen = {}
        for st in glyphs.STAGES:
            for lines in (1, 100, 500, 5000):
                for reach in (True, False):
                    for dup in (None, 1):
                        for entry in (True, False):
                            for n in (0, 1, 8):
                                g = glyphs.encode(f(0, stage=st, lines=lines, reachable=reach, duplicate_of=dup,
                                                    entry=entry, imports=list(range(n))), COL)
                                b = glyphs.body(g)
                                self.assertEqual(seen.setdefault(glyphs.key(g), b), b)
        self.assertEqual(len(set(seen.values())), len(seen))

    def test_deterministic(self):
        a = glyphs.sprite(glyphs.encode(x, COL) for x in mini_graph()["files"])
        b = glyphs.sprite(glyphs.encode(x, COL) for x in reversed(mini_graph()["files"]))
        self.assertEqual(a, b)


class ClarityTests(unittest.TestCase):
    def test_classify_mini(self):
        cat = clarity.classify(mini_graph()["files"])
        self.assertEqual(cat, {0: "core", 1: "core", 2: "copy", 3: "via", 4: "unreached", 5: "copy", 6: "via"})

    def test_build_mini_deterministic_and_links(self):
        a, b = clarity.build(mini_graph()), clarity.build(mini_graph())
        self.assertEqual(a, b)
        self.assertIn('href="../s/0001.html#f4"', a["via-copies.html"])
        self.assertIn('href="repo-r.html"', a["index.html"])
        self.assertIn("repo-r.html", a)
        data = json.loads(a["clarity.json"])
        self.assertEqual(data["counts"], {"core": 2, "copy": 2, "via": 2, "unreached": 1})

    def test_synopsis_clause(self):
        self.assertEqual(clarity.synopsis_clause("A JavaScript module in GridAtlas that draws grid 400kV."),
                         "draws grid 400kV")
        self.assertEqual(clarity.synopsis_clause("A style sheet in GlobalGrid2050."), "")
        self.assertEqual(clarity.synopsis_clause("A file covering cables. Served at https://x.y/."), "covering cables")

    def test_neutral(self):
        # existing repo and tool names are shown exactly as they are
        self.assertEqual(clarity.neutral("VEDIC Snapshot from vedic- repo"), "VEDIC Snapshot from vedic- repo")
        self.assertEqual(clarity.slugify("vedic-"), "vedic")


@unittest.skipUnless(os.path.exists(GRAPH), "build_graph.json not present")
class RealGraphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(GRAPH, encoding="utf-8") as fh:
            cls.g = json.load(fh)
        cls.out = clarity.build(cls.g)
        cls.data = json.loads(cls.out["clarity.json"])

    def test_counts_add_up(self):
        files = self.g["files"]
        c = self.data["counts"]
        self.assertEqual(sum(c.values()), len(files))
        self.assertEqual(c["copy"], sum(1 for x in files if x["duplicate_of"] is not None))
        self.assertEqual(c["unreached"], sum(1 for x in files if not x["reachable"] and x["duplicate_of"] is None))
        self.assertEqual(c["core"] + c["via"], sum(1 for x in files if x["reachable"] and x["duplicate_of"] is None))
        for repo, rc in self.data["repos"].items():
            self.assertEqual(sum(rc.values()), sum(1 for x in files if x["repo"] == repo), repo)
        self.assertEqual({k: sum(r[k] for r in self.data["repos"].values()) for k in c}, c)

    def test_filter_pages_match_counts(self):
        for cat, page in clarity.CAT_PAGE.items():
            self.assertEqual(self.out[page].count('class="g c-%s"' % cat), self.data["counts"][cat], page)
        self.assertEqual(self.out["index.html"].count('class="g c-'), 0)
        repo_pages = sum(v.count('class="g c-') for k, v in self.out.items() if k.startswith("repo-"))
        self.assertEqual(repo_pages, len(self.g["files"]))

    def test_index_phone_sized(self):
        self.assertLess(len(self.out["index.html"].encode()), 300 * 1024)
        for repo in self.data["repos"]:
            self.assertIn(">%s <span" % repo, self.out["index.html"])

    def test_every_glyph_links_to_its_section(self):
        hrefs = [h for k in clarity.CAT_PAGE.values()
                 for h in re.findall(r'class="g c-\w+" href="([^"]+)"', self.out[k])]
        want = sorted("../s/%04d.html#f%d" % (x["section"], x["block"]) for x in self.g["files"])
        self.assertEqual(sorted(hrefs), want)

    def test_deterministic_real(self):
        self.assertEqual(clarity.build(self.g), self.out)

    def test_no_religious_terms(self):
        for name, text in self.out.items():
            if name.endswith(".html"):
                visible = re.sub(r"<[^>]+>", " ", text)
                titles = " ".join(re.findall(r'(?:title|aria-label|content)="([^"]*)"', text))
                # existing names (repo vedic-, the VEDIC tools) are the owner's real public names, shown as-is;
                # the rule covers our own generated wording
                words = re.sub(r"\bvedic\b", " ", visible + " " + titles, flags=re.I)
                self.assertIsNone(RELIGIOUS.search(words), name)

    def test_generated_wording_has_no_religious_terms(self):
        out = clarity.build(mini_graph())
        for name, text in out.items():
            self.assertIsNone(RELIGIOUS.search(text), name)

    def test_names_shown_as_is(self):
        if "vedic-" in self.data["repos"]:
            self.assertIn("repo-vedic.html", self.out)
            self.assertIn(">vedic- <span", self.out["index.html"])

    def test_palette_only(self):
        css = self.out["clarity.css"]
        for c in ("#000", "#0b0e14", "#2f343d", "#fff", "#a6adbb", "#66ccff", "#00ffff"):
            self.assertIn(c, css)


if __name__ == "__main__":
    unittest.main()
