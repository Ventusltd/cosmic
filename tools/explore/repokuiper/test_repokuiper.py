"""Tests for repokuiper. Run: python3 -m pytest -q tools/explore/repokuiper/test_repokuiper.py"""
import copy
import filecmp
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build  # noqa: E402

GRAPH = os.environ.get("REPOKUIPER_GRAPH", build.DEFAULT_GRAPH)
MAX_JSON_BYTES = 1_500_000      # largest real repo (globalgrid2050, 2,439 files) is ~1.2 MB


@pytest.fixture(scope="module")
def graph():
    if not os.path.exists(GRAPH):
        pytest.skip("build graph not present")
    return json.load(open(GRAPH, encoding="utf-8"))


@pytest.fixture(scope="module")
def built(graph, tmp_path_factory):
    out = tmp_path_factory.mktemp("rk1")
    per = build.build(graph=graph, src="", out=str(out))
    return out, per


def _one_repo(graph, repo, extra_files=()):
    g = copy.deepcopy({k: graph[k] for k in ("roles", "edges", "sections", "repos", "cut", "base")})
    files = [f for f in graph["files"] if f["repo"] == repo] + list(extra_files)
    roles = [[r["id"], r["title"], r["colour"]] for r in g["roles"]]
    role_ix = {r[0]: i for i, r in enumerate(roles)}
    kinds = sorted({e[2] for e in g["edges"]})
    edges_by_src = {}
    for e in g["edges"]:
        edges_by_src.setdefault(e[0], []).append(e)
    return build.repo_data(g, repo, files, edges_by_src, {s["section"]: s["url"] for s in g["sections"]},
                           role_ix, {k: i for i, k in enumerate(kinds)}, {})


def _positions(d):
    paths = build.folder_paths(d["folders"])
    _, xy = build.layout(d["folders"], d["files"], d["band"])
    return {(paths[f[1]] + "/" if paths[f[1]] else "") + f[0]: p for f, p in zip(d["files"], xy)}


def _fake(repo, path, fid):
    return {"id": fid, "repo": repo, "path": path, "lines": 10, "role": "render", "reachable": True,
            "entry": False, "section": 1, "title": "new", "synopsis": "", "signatures": []}


@pytest.mark.parametrize("repo", ["gridatlas", "ventus-grid-engine", "satnav"])
def test_layout_invariant_when_a_file_is_added(graph, repo):
    before = _positions(_one_repo(graph, repo))
    some = next(iter(before))
    folder = some.rpartition("/")[0]
    extra = [_fake(repo, (folder + "/" if folder else "") + "zz_added_here.js", 10**7),
             _fake(repo, "brand-new-folder/deeper/aa_added.py", 10**7 + 1),
             _fake(repo, "0_root_added.md", 10**7 + 2)]
    after = _positions(_one_repo(graph, repo, extra))
    assert len(after) == len(before) + 3
    moved = [p for p in before if before[p] != after[p]]
    assert moved == [], f"adding files moved {len(moved)} others"


def test_position_depends_only_on_path():
    folders = [["", -1, 0], ["a", 0, build.ordinal("a/")]]
    one = build.layout(folders, [["x.js", 1, build.ordinal("a/x.js")]])[1][0]
    many = build.layout(folders, [["y.js", 1, build.ordinal("a/y.js")], ["x.js", 1, build.ordinal("a/x.js")]])[1][1]
    assert one == many
    assert build.ordinal("a/x.js") == int(__import__("hashlib").sha256(b"a/x.js").hexdigest()[:8], 16)


def test_deterministic(graph, built, tmp_path):
    out1, _ = built
    build.build(graph=graph, src="", out=str(tmp_path))
    def tree(root):
        return sorted(os.path.relpath(os.path.join(d, f), root) for d, _, fs in os.walk(root) for f in fs)
    names = tree(out1)
    assert names == tree(tmp_path)          # including module data folders such as api/
    match, mismatch, errors = filecmp.cmpfiles(out1, tmp_path, names, shallow=False)
    assert not mismatch and not errors


def test_every_repo_produced(graph, built):
    out, per = built
    have_files = {f["repo"] for f in graph["files"]}
    expected = {r["repo"] for r in graph["repos"] if r.get("visibility", "public") == "public" and r["repo"] in have_files}
    assert set(per) == expected and len(expected) > 0
    for repo in expected:
        s = build.slug(repo)
        assert os.path.exists(out / f"{s}.html") and os.path.exists(out / f"{s}.json")
        page = open(out / f"{s}.html", encoding="utf-8").read()
        assert "<noscript>" in page and 'data-json="%s.json"' % s in page and "http" not in page.split("<noscript>")[0].split("<body")[0]
        d = json.load(open(out / f"{s}.json", encoding="utf-8"))
        assert d["counts"]["files"] == sum(1 for f in graph["files"] if f["repo"] == repo)
        assert all(d["folders"][i][1] < i for i in range(1, len(d["folders"])))   # parent before child
    for asset in ("index.html", "index.json", "repokuiper.js", "repokuiper.css"):
        assert os.path.exists(out / asset)
    idx = json.load(open(out / "index.json", encoding="utf-8"))
    assert len(idx["files"]) == len(expected)


def test_json_size_per_repo(built):
    out, per = built
    for repo, d in per.items():
        size = os.path.getsize(out / f"{build.slug(repo)}.json")
        assert size <= MAX_JSON_BYTES, (repo, size)
        shown = sum(len(f[11]) for f in d["files"])          # function moons carried in the JSON
        budget = 4000 + 600 * d["counts"]["files"] + 45 * shown   # fixed header + per file + per function
        assert size <= budget, (repo, size, budget)


def test_no_cdn(built):
    out, _ = built
    for name in ("repokuiper.js", "index.html", "gridatlas.html"):
        text = open(out / name, encoding="utf-8").read()
        assert "<script src=\"http" not in text and "cdn" not in text.lower()


# ---------------------------------------------------------------- plugin API (window.KUIPER, CONTRACT.md v1)
JS = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "repokuiper.js"), encoding="utf-8").read()


def test_plugin_api_surface():
    assert "window.KUIPER = K" in JS
    for name in ("use(", "onFrame(", "addOverlay(", "setStyler(", "addCardSection(", "addButton(", "addKey(",
                 "on(", "panel(", "legend(", "loadJSON(", "findPath", "visibleBodies(", "flyTo", "redraw("):
        assert name in JS, name


def test_modules_tagged_in_contract_order(built):
    out, _ = built
    page = open(out / "gridatlas.html", encoding="utf-8").read()
    present = build.modules()
    pos = [page.index(f'src="repokuiper-{m}.js"') for m in present]
    assert pos == sorted(pos)
    assert all(page.index('src="repokuiper.js"') < p for p in pos)
    for m in present:
        assert os.path.exists(out / f"repokuiper-{m}.js")


def test_failing_hook_hides_data_not_build(tmp_path, monkeypatch, capsys):
    g = __import__("test_no_tmp").tiny_graph()
    hook = tmp_path / "kuiper_nav.py"
    hook.write_text("def build(ctx):\n    raise RuntimeError('boom')\n")
    real = build.HERE
    monkeypatch.setattr(build, "HERE", str(tmp_path))
    for a in ("repokuiper.js", "repokuiper.css"):
        (tmp_path / a).write_text(open(os.path.join(real, a), encoding="utf-8").read())
    out = tmp_path / "out"
    build.build(graph=g, src="", out=str(out))
    assert (out / "demo.html").exists() and "module nav data hook failed" in capsys.readouterr().err


def test_hook_cannot_overwrite_core_json(tmp_path, monkeypatch):
    g = __import__("test_no_tmp").tiny_graph()
    (tmp_path / "kuiper_overlays.py").write_text("def build(ctx):\n    return {'demo.json': {}, 'demo.overlays.json': {'a': 1}}\n")
    real = build.HERE
    monkeypatch.setattr(build, "HERE", str(tmp_path))
    for a in ("repokuiper.js", "repokuiper.css"):
        (tmp_path / a).write_text(open(os.path.join(real, a), encoding="utf-8").read())
    out = tmp_path / "out"
    build.build(graph=g, src="", out=str(out))
    assert json.load(open(out / "demo.json"))["files"]          # core data intact


def test_ordinal_collisions_broken_by_full_hash():
    rows = [["a.js", 1, 7], ["b.js", 1, 7], ["c.js", 2, 7], ["d.js", 1, 9]]
    paths = ["x/a.js", "x/b.js", "y/c.js", "x/d.js"]
    fixed = build.break_ties(rows, paths)
    assert fixed == 1
    first = min(("x/a.js", 0), ("x/b.js", 1), key=lambda p: __import__("hashlib").sha256(p[0].encode()).hexdigest())[1]
    assert rows[first][2] == 7                       # first by full hash keeps its ordinal
    other = 1 - first
    assert rows[other][2] == build.ordinal_window(paths[other], 1)
    assert rows[2][2] == 7 and rows[3][2] == 9       # other parents and non-colliders untouched
    again = [["a.js", 1, 7], ["b.js", 1, 7], ["c.js", 2, 7], ["d.js", 1, 9]]
    build.break_ties(again, paths)
    assert again == rows                             # deterministic


def test_no_sibling_ordinals_collide_in_real_data(built):
    _, per = built
    for repo, d in per.items():
        for rows in (d["folders"], d["files"]):
            keys = [(r[1], r[2]) for r in rows[1 if rows is d["folders"] else 0:]]
            assert len(keys) == len(set(keys)), repo


def test_llms_block_added_once(tmp_path):
    import kuiper_api
    (tmp_path / "kuiper" / "api").mkdir(parents=True)
    (tmp_path / "kuiper" / "api" / "index.json").write_text("{}")
    (tmp_path / "llms.txt").write_text("# x\n\n## Licences\n\n- a: MIT\n")
    assert kuiper_api.add_to_llms(str(tmp_path), "https://example.invalid/explore-code/")
    assert not kuiper_api.add_to_llms(str(tmp_path), "https://example.invalid/explore-code/")
    t = (tmp_path / "llms.txt").read_text()
    assert t.count("## Kuiper (agent API)") == 1 and t.index("## Kuiper") < t.index("## Licences")
    assert "https://example.invalid/explore-code/kuiper/api/lookup.json" in t


def test_lite_identity_cut_is_accepted(tmp_path):
    import kuiper_overlays as ko
    g = __import__("test_no_tmp").tiny_graph()
    per = {"demo": build.repo_data(g, "demo", g["files"], {}, {1: "s/0001.html"}, {"render": 0, "other": 1}, {"import": 0}, {})}
    lite = {"_mode": "lite", "graph_cut": g["cut"], "counts": {}, "checks": {}, "files": {
        "0": {"id": 0, "repo": "demo", "keys": {}, "verdict": {"verdict": "unique", "of_file": None, "similarity": None}}}}
    p = tmp_path / "identity-files.json"
    p.write_text(json.dumps(lite))
    ident, words = ko.mode_identity(str(p), g, ko.Join(g, per))
    assert "demo" in ident and words == {}           # verdicts shown; no VEDIC candidates in lite mode, so no words
    lite["graph_cut"] = "another cut"
    p.write_text(json.dumps(lite))
    assert ko.mode_identity(str(p), g, ko.Join(g, per)) == ({}, {})


def test_module_keys_do_not_clash():
    import re
    here = os.path.dirname(os.path.abspath(__file__))
    owners = {}
    for m in build.modules():
        src = open(os.path.join(here, f"repokuiper-{m}.js"), encoding="utf-8").read()
        keys = set(re.findall(r"addKey\('([^']+)'", src)) | set(re.findall(r"key: '([^']+)'", src))
        keys |= set(re.findall(r"^\s+'([^']{1,10})': \(", src, re.M))      # keymap objects
        for k in keys - {"Escape", "Backspace"}:                           # shared on purpose: close / step back
            assert k not in owners, f"key {k!r} used by {owners[k]} and {m}"
            owners[k] = m
