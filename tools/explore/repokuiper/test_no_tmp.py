"""CI check: repokuiper/build.py runs on a clean machine with only build_graph.json (no /tmp inputs, no clones).

    python -m pytest tools/explore/repokuiper/test_no_tmp.py -q
"""
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build  # noqa: E402


def tiny_graph():
    files = [{"id": i, "repo": "demo", "path": "src/f%d.js" % i, "lines": 10 + i, "role": "render",
              "reachable": i % 2 == 0, "entry": i == 0, "section": 1, "title": "F%d" % i,
              "synopsis": "Draws maps. " + "x" * 400, "signatures": ["export function draw%d(a, b) {" % i]}
             for i in range(6)]
    return {"schema": "explore-build-graph-v1", "cut": "ci", "files": files,
            "edges": [[i, 0, "import"] for i in range(1, 6)],
            "repos": [{"repo": "demo", "commit": "0" * 40, "visibility": "public"}],
            "roles": [{"id": "render", "title": "Render", "colour": "#ff6666"}],
            "sections": [{"section": 1, "url": "s/0001.html"}]}


def test_source_has_no_host_paths():
    with open(os.path.join(HERE, "build.py"), encoding="utf-8") as fh:
        assert re.search(r"['\"]/(tmp|home/claude)/", fh.read()) is None


def test_runs_from_env_only_and_copies_no_code():
    work = tempfile.mkdtemp()
    gpath = os.path.join(work, "build_graph.json")
    with open(gpath, "w") as fh:
        json.dump(tiny_graph(), fh)
    out = os.path.join(work, "out")
    env = dict(os.environ, EXPLORE_GRAPH=gpath, EXTRA_OUT=out)
    env.pop("EXPLORE_SRC", None)
    p = subprocess.run([sys.executable, os.path.join(HERE, "build.py")], cwd=work, env=env,
                       capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, p.stderr[-800:]
    with open(os.path.join(out, "demo.json"), encoding="utf-8") as fh:
        d = json.load(fh)
    F = d["fields"]
    for r in d["files"]:
        assert r[F.index("synopsis")] == "Draws maps."
        assert all("(" not in s and "function" not in s for s in r[F.index("signatures")])
    assert os.path.isfile(os.path.join(out, "index.html"))


def test_missing_graph_is_a_clear_error():
    work = tempfile.mkdtemp()
    env = dict(os.environ)
    env.pop("EXPLORE_GRAPH", None)
    p = subprocess.run([sys.executable, os.path.join(HERE, "build.py"), "--out", work], cwd=work, env=env,
                       capture_output=True, text=True, timeout=60)
    assert p.returncode != 0 and "build_graph.json not found" in p.stderr
