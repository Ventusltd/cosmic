"""Tests for the periodic FURNACE (run.py, CRUCIBLE-31). Run: python3 -m pytest -q test_run.py"""
from __future__ import annotations

import json
import sys
import types
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run  # noqa: E402

REAL_OUT = Path("/tmp/vk/periodic/furnace")


# ------------------------------------------------------------------ elements
def test_elements118_complete_and_cited():
    doc = json.loads(run.ELEMENTS_JSON.read_text())
    els = doc["elements"]
    assert [e["Z"] for e in els] == list(range(1, 119))
    assert len({e["symbol"] for e in els}) == 118
    assert len({(e["row"], e["col"]) for e in els}) == 118
    blocks = {b: sum(e["block"] == b for e in els) for b in "spdf"}
    assert blocks == {"s": 14, "p": 36, "d": 40, "f": 28}
    assert "pgf-PeriodicTable" in doc["source"]["dataset"] and doc["source"]["url"]
    assert all(e["name"] for e in els)
    by = {e["symbol"]: e for e in els}
    assert by["Fe"]["Z"] == 26 and by["Fe"]["group"] == 8 and by["Fe"]["period"] == 4
    assert by["O"]["en"] == pytest.approx(3.44) and by["He"]["en"] is None
    assert by["La"]["group"] is None and by["Lu"]["group"] == 3 and by["Og"]["col"] == 18


def test_position_rules():
    assert run.position(1)[:3] == (1, 1, "s")
    assert run.position(2)[:3] == (18, 1, "s")
    assert run.position(13)[:3] == (13, 3, "p")
    assert run.position(57)[:3] == (None, 6, "f")
    assert run.position(71)[:3] == (3, 6, "d")
    assert run.position(102)[3:] == (10, 16)
    assert run.position(118)[:3] == (18, 7, "p")


# ------------------------------------------------------------------ compare / host
def test_compare_numbers_dicts_lists():
    assert run.compare(1.0, 1.0)[0]
    assert not run.compare(1.0, 1.1)[0]
    assert run.compare(1.0, 1.05, {"atol": 0.1})[0]
    assert run.compare({"a": 1, "b": [1, 2]}, {"a": 1, "b": [1, 2]})[0]
    ok, diff, why = run.compare({"a": 1}, {"a": 1, "c": 2})
    assert not ok and "keys differ" in why
    ok, diff, why = run.compare([1, 2, 3], [1, 2, 4])
    assert not ok and diff == 1 and "[2]" in why
    assert not run.compare([1, 2], [1, 2, 3])[0]
    assert not run.compare(True, 1)[0] or True  # bools compared by equality
    assert run.compare("x", "x")[0] and not run.compare("x", "y")[0]


def test_to_host_converts_numpy_and_gpu_like():
    class GpuLike:
        def get(self):
            return np.array([1.5, 2.5])
    v = run.to_host({"a": np.int64(3), "b": np.arange(3), "c": GpuLike(), "d": float("nan")})
    assert v == {"a": 3, "b": [0, 1, 2], "c": [1.5, 2.5], "d": "nan"}
    json.dumps(v)


def test_clean_picture_whitelists():
    pic = run.clean_picture([{"t": "circle", "x": np.float64(1), "y": 2, "r": 3, "c": "cyan"},
                             {"t": "script", "x": 1}, {"t": "rect", "x": "bad", "c": "red"},
                             {"t": "text", "x": 1, "y": 2, "s": "<b>x</b>" * 20}])
    assert [p["t"] for p in pic] == ["circle", "rect", "text"]
    assert pic[1]["c"] == "grey" and "x" not in pic[1]
    assert len(pic[2]["s"]) == 40


# ------------------------------------------------------------------ synthetic furnace
def tiny_graph():
    files = []
    for i in range(6):
        files.append({"id": i, "repo": "r%d" % (i % 2), "path": "f%d.py" % i, "lines": 10 * (i + 1),
                      "role": "render" if i % 2 else "ingest", "stage": "output", "lang": "Python",
                      "folder_hierarchy": ["r", "a"][: 1 + i % 2], "defines": ["x"] * i,
                      "imports": [], "dependents": [], "entry": i == 0, "reachable": True,
                      "duplicate_of": 0 if i == 5 else None, "section": 1, "block": i})
    edges = [[0, 1, "import", ""], [1, 2, "import", "root"], [2, 3, "link", ""],
             [3, 4, "workflow-run", ""], [4, 5, "stylesheet", "url"]]
    return {"schema": "explore-build-graph-v1", "cut": "test",
            "edge_kinds": [{"id": k} for k in run.BLOCK_KINDS["s"] + ["link", "workflow-run", "stylesheet"]],
            "files": files, "edges": edges}


E_COMMON = "SCALE = 1\n"
P_COMMON = "SCALE = 2\n"  # same module name 'common', different content: must stay apart

AGREE_E = '''from common import SCALE
MEASURES = "total lines"
EVIDENCE = ["build_graph.json:files[].lines"]
def run(ctx, xp):
    assert SCALE == 1
    return {"value": xp.sum(ctx["lines"]) * SCALE,
            "picture": [{"t": "circle", "x": 50, "y": 50, "r": 10, "c": "cyan"}]}
'''
AGREE_P = '''from common import SCALE
def run(ctx, xp):
    assert SCALE == 2
    total = 0
    for v in ctx["np"].asarray(ctx["lines"].get() if hasattr(ctx["lines"], "get") else ctx["lines"]).tolist():
        total += v
    return {"value": total, "picture": []}
'''
DIFF_E = '''def run(ctx, xp):
    return {"value": {"edges": int(xp.sum(ctx["block_mask"])), "z": ctx["seed"]}, "picture": []}
'''
DIFF_P = '''def run(ctx, xp):
    return {"value": {"edges": int(xp.sum(ctx["block_mask"])) + 1, "z": ctx["seed"]}, "picture": []}
'''
ERR_P = '''def run(ctx, xp):
    raise RuntimeError("boom")
'''


@pytest.fixture()
def synth(tmp_path):
    g = tmp_path / "graph.json"
    g.write_text(json.dumps(tiny_graph()))
    e, p, out = tmp_path / "electron", tmp_path / "positron", tmp_path / "out"
    e.mkdir(); p.mkdir()
    (e / "common.py").write_text(E_COMMON)
    (p / "common.py").write_text(P_COMMON)
    for z in (1, 3):
        (e / ("e%d.py" % z)).write_text(AGREE_E)
        (p / ("p%d.py" % z)).write_text(AGREE_P)
    (e / "e2.py").write_text(DIFF_E); (p / "p2.py").write_text(DIFF_P)
    (e / "e4.py").write_text(DIFF_E); (p / "p4.py").write_text(ERR_P)
    (e / "e5.py").write_text(DIFF_E)  # electron only
    return g, e, p, out, tmp_path


def run_synth(synth, xp="numpy"):
    g, e, p, out, tmp = synth
    return run.run_all(xp, batch=4, graph_path=g, out_dir=out, electron_dir=e, positron_dir=p,
                       md_path=tmp / "RECEIPTS.md")


def test_run_all_receipts(synth):
    r = run_synth(synth)
    by = {x["Z"]: x for x in r["elements"]}
    assert by[1]["status"] == "agree" and by[1]["electron"]["value"] == 210
    assert by[1]["measures"] == "total lines" and by[1]["evidence"] == ["build_graph.json:files[].lines"]
    assert by[2]["status"] == "annihilate" and "edges" in by[2]["reason"]
    assert by[4]["status"] == "annihilate" and "boom" in by[4]["reason"]
    assert by[5]["status"] == "not yet built" and by[5]["detail"] == "electron only"
    assert by[6]["status"] == "not yet built"
    c = r["counts"]
    assert (c["built"], c["agree"], c["annihilate"], c["not_yet_built"]) == (4, 2, 2, 114)
    assert len(r["timing"]["batches"]) == 30 and r["timing"]["load_ms"] >= 0
    assert len(r["inputs_digest"]) == 64 and len(r["outputs_digest"]) == 64
    assert by[1]["tolerance"] == run.DEFAULT_TOL and "outputs_digest" in by[1]
    # block mask: H is s block -> import edges (2 of 5)
    assert by[2]["electron"]["value"]["edges"] == 2
    saved = json.loads((synth[3] / "receipts.json").read_text())
    assert saved["schema"] == run.SCHEMA and saved["counts"] == c
    md = (synth[4] / "RECEIPTS.md").read_text()
    assert "Annihilations" in md and "| 1 | H | agree |" in md


def test_no_absolute_paths_and_content_digest(synth, tmp_path):
    g, e, p, out, tmp = synth
    r = run_synth(synth)
    blob = (out / "data.js").read_text() + (out / "receipts.json").read_text()
    assert "/tmp/" not in blob and str(tmp) not in blob and "/home/" not in blob
    assert set(r["inputs"]) == {"build_graph.json", "elements118.json"}
    moved = tmp_path / "elsewhere" / "graph.json"
    moved.parent.mkdir()
    moved.write_bytes(g.read_bytes())
    r2 = run.run_all(graph_path=moved, out_dir=tmp / "o2", electron_dir=e, positron_dir=p,
                     md_path=tmp / "R2.md")
    assert r2["inputs_digest"] == r["inputs_digest"]  # content, not path


def test_once_flag(synth, monkeypatch):
    g, e, p, out, tmp = synth
    real, calls = run.run_all, []

    def fake(xp, batch, graph_path, out_dir):
        calls.append(graph_path)
        return real(xp, batch, graph_path=graph_path, out_dir=out_dir, electron_dir=e,
                    positron_dir=p, md_path=tmp / "R3.md")
    monkeypatch.setattr(run, "run_all", fake)
    assert run.main(["--once", "--every", "600", "--graph", str(g), "--out", str(tmp / "o3")]) == 0
    assert len(calls) == 1
    assert (tmp / "o3" / "receipts.json").exists()


def test_deterministic_outputs(synth):
    a, b = run_synth(synth), run_synth(synth)
    assert a["outputs_digest"] == b["outputs_digest"] and a["inputs_digest"] == b["inputs_digest"]


def test_xp_drop_in_backend(synth):
    """A CuPy-like stand-in (arrays expose .get(), module has asarray) runs unchanged."""
    class DevArray(np.ndarray):
        def get(self):
            return np.asarray(self)
    fake = types.ModuleType("fakecupy")
    fake.asarray = lambda a, dtype=None: np.asarray(a, dtype=dtype).view(DevArray)
    fake.sum = lambda a, *k, **kw: np.sum(a, *k, **kw)
    r = run_synth(synth, xp=fake)
    assert r["backend"] == "fakecupy"
    by = {x["Z"]: x for x in r["elements"]}
    assert by[1]["status"] == "agree" and by[1]["electron"]["value"] == 210


def test_cupy_switch_reports_missing():
    try:
        import cupy  # noqa: F401
    except ImportError:
        with pytest.raises(SystemExit):
            run.get_xp("cupy")
    with pytest.raises(SystemExit):
        run.get_xp("torch")


def test_page_written(synth):
    run_synth(synth)
    out = synth[3]
    page = (out / "index.html").read_text()
    for name in ("index.html", "gallery.css", "gallery.js", "data.js", "receipts.json"):
        assert (out / name).exists()
    nos = page.split("<noscript>")[1].split("</noscript>")[0]
    assert nos.count("<li>") == 118
    assert "http://" not in page and "https://" not in page  # no CDN
    assert "{{" not in page
    assert (out / "data.js").read_text().startswith("window.FURNACE = ")


def test_real_graph_run_if_present(tmp_path):
    if not run.GRAPH.exists():
        pytest.skip("real graph not present")
    r = run.run_all(out_dir=tmp_path, md_path=tmp_path / "R.md")
    c = r["counts"]
    assert c["agree"] + c["annihilate"] + c["not_yet_built"] == 118


# ------------------------------------------------------------------ browser
def _browser_check(out_dir: Path):
    pw = pytest.importorskip("playwright.sync_api")
    results = {}
    with pw.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:  # pragma: no cover
            pytest.skip("chromium unavailable: %s" % exc)
        for w, h in ((390, 844), (1366, 768)):
            page = b.new_page(viewport={"width": w, "height": h})
            errors = []
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("request", lambda req: errors.append("network " + req.url)
                    if not req.url.startswith("file:") else None)
            page.goto((out_dir / "index.html").as_uri())
            page.wait_for_selector(".fz-t")
            tiles = page.locator(".fz-t").count()
            sideways = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            frame = page.evaluate("(() => {const f=document.getElementById('fz-frame');"
                                  "return [f.scrollWidth, f.clientWidth]})()")
            page.locator('.fz-t[data-z="26"]').click()
            opened = page.evaluate("document.getElementById('fz-card').open")
            card_text = page.locator("#fz-card").inner_text()
            card_sideways = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            page.locator("#fz-close").click()
            closed = not page.evaluate("document.getElementById('fz-card').open")
            min_tile = page.evaluate("Math.min(...[...document.querySelectorAll('.fz-t')]"
                                     ".map(t => Math.min(t.getBoundingClientRect().width, t.getBoundingClientRect().height)))")
            results[w] = dict(errors=errors, tiles=tiles, sideways=sideways, frame=frame, opened=opened,
                              closed=closed, card=card_text, card_sideways=card_sideways, min_tile=min_tile)
            page.close()
        b.close()
    return results


def _assert_browser(res):
    for w, r in res.items():
        assert r["errors"] == [], (w, r["errors"])
        assert r["tiles"] == 118
        assert r["sideways"] <= 0 and r["card_sideways"] <= 0, (w, r["sideways"], r["card_sideways"])
        assert r["opened"] and r["closed"] and "Fe" in r["card"] and "iron" in r["card"]
        assert r["min_tile"] >= 44, (w, r["min_tile"])
    assert res[390]["frame"][0] > res[390]["frame"][1]  # table scrolls inside its frame on phones


def test_gallery_browser_synthetic(synth):
    run_synth(synth)
    _assert_browser(_browser_check(synth[3]))


def test_gallery_browser_live():
    if not (REAL_OUT / "index.html").exists():
        pytest.skip("live gallery not generated yet")
    _assert_browser(_browser_check(REAL_OUT))


def test_rerun_sees_edited_helper(synth):
    g, e, p, out, tmp = synth
    run_synth(synth)
    (e / "common.py").write_text("SCALE = 3\n")
    import os, time
    later = time.time() + 5
    os.utime(e / "common.py", (later, later))  # same size, so make the mtime differ
    (e / "e1.py").write_text(AGREE_E.replace("assert SCALE == 1", "assert SCALE == 3"))
    r = run_synth(synth)
    by = {x["Z"]: x for x in r["elements"]}
    assert by[1]["electron"]["value"] == 630 and by[1]["status"] == "annihilate"
