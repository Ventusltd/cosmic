"""Tests for the K2 navigation module (repokuiper-nav.js / .css). No network.

Static rules (palette, no CDN, scoped CSS, 44px taps, plugin registration) always run; the pure helpers
(hash parsing, ranking, common ancestor) run under node when it is installed."""
import json
import os
import re
import shutil
import subprocess

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
JS = os.path.join(HERE, "repokuiper-nav.js")
CSS = os.path.join(HERE, "repokuiper-nav.css")
PALETTE = {"#000", "#0b0e14", "#2f343d", "#fff", "#a6adbb", "#66ccff", "#00ffff"}
CORE_IDS = ["sky", "hud", "line1", "line2", "crumb", "tools", "card", "find", "q", "list", "help", "err"]


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def test_files_exist():
    assert os.path.isfile(JS) and os.path.isfile(CSS)


def test_registers_as_plugin_and_no_network():
    s = read(JS)
    assert "KUIPER.use('nav'" in s
    assert not re.search(r"https?://", s), "no absolute URLs (no CDN, no network)"
    assert "fetch(" not in s, "nav loads no data"
    assert "eval(" not in s and "innerHTML = location" not in s


def test_css_palette_only():
    s = re.sub(r"/\*.*?\*/", "", read(CSS), flags=re.S)
    cols = {c.lower() for c in re.findall(r"#[0-9a-fA-F]{3,8}\b", s)}
    # #000c etc. are palette black with alpha
    base = {c[:4] if len(c) == 5 else c for c in cols}
    assert base <= PALETTE, base - PALETTE


def test_css_does_not_restyle_core_ids():
    s = re.sub(r"/\*.*?\*/", "", read(CSS), flags=re.S)
    for sel in re.findall(r"([^{}]+)\{", s):
        if sel.strip().startswith("@"):
            continue
        for cid in CORE_IDS:
            assert not re.search(r"#%s(?![\w-])" % re.escape(cid), sel), (cid, sel)
        for part in sel.split(","):
            part = part.strip()
            assert part.startswith(("#kp-nav-", ".nav-")), part


def test_tap_targets_44px():
    s = read(CSS)
    assert re.search(r"\.nav-btn\{[^}]*min-height:44px", s)
    assert re.search(r"\.nav-list li\{[^}]*min-height:44px", s)
    assert "font-size:16px" in s  # search input: no iOS zoom-on-focus


def test_input_keys_do_not_reach_core():
    s = read(JS)
    assert "e.stopPropagation();" in s.split("qEl.addEventListener('keydown'")[1][:200]


def test_reduced_motion_respected():
    s = read(JS)
    assert "K.reducedMotion" in s and "reduced()" in s


NODE = shutil.which("node")


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_pure_helpers_under_node():
    prog = r"""
const n = require(process.argv[1]);
const out = {};
out.h1 = n.parseHash('#file=src/a%20b/c.js&fn=run');
out.h2 = n.parseHash('#folder=docs');
out.h3 = n.parseHash('#bad=%E0%A4%A&file=x');
out.m1 = n.makeHash('file', 'src/a b/c.js', 'run');
out.m2 = n.makeHash('folder', '');
out.round = n.parseHash(n.makeHash('file', 'a/b c#d.js')).file;
const L = (s) => s.toLowerCase();
out.s_exact = n.score('build.py', 'tools/build.py', 'build.py');
out.s_prefix = n.score('build.py', 'tools/build.py', 'bui');
out.s_sub = n.score('rebuild.py', 'tools/rebuild.py', 'build');
out.s_path = n.score('x.py', 'build/x.py', 'build');
out.s_fuzzy = n.score('repokuiper.js', 'tools/repokuiper.js', 'rkjs');
out.s_none = n.score('a.py', 'b/a.py', 'zzz');
// folders: 0 root, 1 a (0), 2 b (1), 3 c (1), 4 d (0)
const fpar = [-1, 0, 1, 1, 0], fdepth = [0, 1, 2, 2, 1];
out.ca1 = n.commonAncestor(2, 3, fpar, fdepth);
out.ca2 = n.commonAncestor(2, 4, fpar, fdepth);
out.ca3 = n.commonAncestor(2, 1, fpar, fdepth);
console.log(JSON.stringify(out));
"""
    r = subprocess.run([NODE, "-e", prog, JS], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    o = json.loads(r.stdout)
    assert o["h1"] == {"file": "src/a b/c.js", "fn": "run"}
    assert o["h2"] == {"folder": "docs"}
    assert o["h3"] == {"file": "x"}
    assert o["m1"] == "#file=src/a%20b/c.js&fn=run"
    assert o["m2"] == ""
    assert o["round"] == "a/b c#d.js"
    assert o["s_exact"] > o["s_prefix"] > o["s_sub"] > o["s_path"] > o["s_fuzzy"] > 0
    assert o["s_none"] == -1
    assert (o["ca1"], o["ca2"], o["ca3"]) == (1, 0, 1)
