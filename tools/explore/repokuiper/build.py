#!/usr/bin/env python3
"""repokuiper: every repository gets its own Kuiper.

Reads the explore build graph (explore-build-graph-v1) and writes, per public repository in it:

    <out>/<repo>.html   a canvas universe of that repository (vanilla JS, no CDN)
    <out>/<repo>.json   the compact data the page draws, precomputed here

plus <out>/index.html (+ index.json), a universe whose bodies are the repositories, and the shared
engine <out>/repokuiper.js and <out>/repokuiper.css.

THE PLACEMENT LAW (Kuiper's first law, "no claim without a key", applied to position):
every body carries a permanent ordinal k = the first 32 bits of sha256(path), where the path is the
file's (or folder's) path inside its repository. Positions are computed from k, never stored:

    u = k / 2^32,  theta = frac(k * 0.6180339887498949) * 2*pi       (the golden-angle law)
    a folder sits in its parent's annulus:  d = R_parent * (0.44 + 0.40*sqrt(u)), R = 0.24*R_parent
    a file sits in its folder's core:       d = R_folder * (0.04 + 0.34*sqrt(u))

Nothing in a body's position depends on any other body, so adding, removing or editing a file never
moves another one (one exception: in the rare case of a 32-bit ordinal collision between siblings, break_ties()
gives the later one, by full hash, the next 32-bit window of its own hash). A position is stable for a given
simulation time t (orbits turn with t); a rename is a new path, so a renamed file gets a new ordinal and a new place. layout() below is the reference implementation; repokuiper.js computes the same
numbers in the browser (the Playwright check compares them).

The blob id shown in each card is the git blob of the file at the graph's commit, read from the local
clone with `git ls-tree` (read-only). Where no clone holds that commit the card says so.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
import os
import re
import shutil
import subprocess
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
# No host paths: extras.py passes --graph/--src/--out and sets EXPLORE_GRAPH / EXTRA_OUT; otherwise the current
# folder. Without clones (--src '' or a folder without the repo) cards say the blob id is unavailable.
DEFAULT_GRAPH = os.environ.get("EXPLORE_GRAPH") or "build_graph.json"
DEFAULT_SRC = os.environ.get("EXPLORE_SRC", "")
DEFAULT_OUT = os.environ.get("EXTRA_OUT") or "kuiper"
GITHUB_OWNER = "Ventusltd"

PHI_FRAC = 0.6180339887498949
TWO_PI = 2 * math.pi
R0 = 1000.0
CHILD_IN, CHILD_SPAN, CHILD_R = 0.44, 0.40, 0.24
FILE_IN, FILE_SPAN = 0.04, 0.34
MAX_SIGS = 80
# Plugin modules (contract /tmp/vk/kuiper4/CONTRACT.md, window.KUIPER in repokuiper.js): each repokuiper-<name>.js
# (+ .css) that exists beside this file is tagged on every page in this order and copied to <out>; an optional
# kuiper_<name>.py with build(ctx) -> {filename: obj} writes that module's small data JSON from the same build cut.
MODULES = ("nav", "overlays", "galaxy", "speed")
# data hooks run in MODULES order, then these (api, K5, last: it reads what the overlays and galaxy hooks wrote)
LATE_HOOKS = ("api",)
SIG_CHARS = 60


# Photon rule (owner, 2026-12-05): reference code by key or link, never copy code text. A signature becomes its
# function name (the page draws one moon per name) and a synopsis its first sentence; the section page has the rest.
_SIG_PREFIX = re.compile(r"^(?:export\s+|async\s+|def\s+|function\s+|class\s+)+")


def sig_name(sig) -> str:
    return _SIG_PREFIX.sub("", str(sig)).split("(")[0].strip()[:48]


def first_sentence(t: str, cap: int = 140) -> str:
    t = (t or "").strip()
    m = re.match(r"(.+?[.!?])(\s|$)", t)
    t = m.group(1) if m else t
    return t if len(t) <= cap else t[:cap - 1].rstrip() + "\u2026"


# ---------------------------------------------------------------- the law (reference implementation)

def ordinal(path: str) -> int:
    """Permanent ordinal: first 32 bits of sha256 of the path inside the repository."""
    return int(hashlib.sha256(path.encode("utf-8")).hexdigest()[:8], 16)


def ordinal_window(path: str, w: int) -> int:
    """32-bit window w of sha256(path); window 0 is the ordinal."""
    h = hashlib.sha256(path.encode("utf-8")).hexdigest()
    return int(h[8 * w:8 * w + 8], 16)


def break_ties(rows, paths, parent_ix=1, key_ix=2):
    """32-bit ordinals can collide (about 0.07% for 2,439 paths); two siblings with the same k would sit on the same
    spot. Within one parent, colliders are ordered by their full sha256; the first keeps k, each later one takes the
    next 32-bit window of its own hash that no sibling uses. Deterministic, and nothing else moves. Returns the count."""
    seen, groups = {}, {}
    for i, r in enumerate(rows):
        groups.setdefault((r[parent_ix], r[key_ix]), []).append(i)
        seen.setdefault(r[parent_ix], set()).add(r[key_ix])
    fixed = 0
    for (parent, _k), ix in sorted(groups.items(), key=lambda kv: (str(kv[0][0]), kv[0][1])):
        if len(ix) < 2:
            continue
        ix.sort(key=lambda i: hashlib.sha256(paths[i].encode("utf-8")).hexdigest())
        for i in ix[1:]:
            w = 1
            while ordinal_window(paths[i], w) in seen[parent] and w < 7:
                w += 1
            rows[i][key_ix] = ordinal_window(paths[i], w)
            seen[parent].add(rows[i][key_ix])
            fixed += 1
    return fixed


def polar(k: int, inner: float, span: float, radius: float):
    u = k / 4294967296.0
    th = ((k * PHI_FRAC) % 1.0) * TWO_PI
    d = radius * (inner + span * math.sqrt(u))
    return d * math.cos(th), d * math.sin(th)


def layout(folders, files, band=(FILE_IN, FILE_SPAN)):
    """Positions at t=0. folders: [[name, parent, key]] (parent < own index, root first);
    files: [[name, folder, key, ...]]. Returns (folder_xyR, file_xy)."""
    fx = []
    for i, f in enumerate(folders):
        if f[1] < 0:
            fx.append((0.0, 0.0, R0))
            continue
        px, py, pr = fx[f[1]]
        dx, dy = polar(f[2], CHILD_IN, CHILD_SPAN, pr)
        fx.append((px + dx, py + dy, pr * CHILD_R))
    out = []
    for f in files:
        px, py, pr = fx[f[1]]
        dx, dy = polar(f[2], band[0], band[1], pr)
        out.append((px + dx, py + dy))
    return fx, out


# ---------------------------------------------------------------- data

def slug(repo: str) -> str:
    return repo.lower()


def git_blobs(src: str, repo: str, commit: str) -> dict:
    path = os.path.join(src, repo)
    if not os.path.isdir(path):
        return {}
    try:
        out = subprocess.run(["git", "-C", path, "ls-tree", "-r", "--full-tree", commit],
                             capture_output=True, check=True, timeout=120).stdout
    except (subprocess.SubprocessError, OSError):
        return {}
    blobs = {}
    for line in out.decode("utf-8", "surrogateescape").splitlines():
        meta, _, p = line.partition("\t")
        parts = meta.split()
        if len(parts) == 3 and parts[1] == "blob":
            if p.startswith('"'):  # git quotes unusual paths; decode the C-style escapes
                try:
                    p = p[1:-1].encode("latin-1").decode("unicode_escape").encode("latin-1").decode("utf-8")
                except Exception:
                    pass
            blobs[p] = parts[2]
    return blobs


def repo_data(g, repo, files, edges_by_src, sec_url, role_ix, kind_ix, blobs):
    """Compact per-repo JSON. Files sorted by path (the listing order); position uses the key only."""
    files = sorted(files, key=lambda f: f["path"])
    local = {f["id"]: i for i, f in enumerate(files)}
    # folders: every directory prefix, sorted so a parent always precedes its children
    dirs = set()
    for f in files:
        parts = f["path"].split("/")[:-1]
        for n in range(1, len(parts) + 1):
            dirs.add("/".join(parts[:n]))
    dirs = sorted(dirs, key=lambda p: (p.count("/"), p))
    dix = {"": 0}
    folders = [["", -1, 0]]
    for p in dirs:
        parent = p.rpartition("/")[0]
        dix[p] = len(folders)
        folders.append([p.rpartition("/")[2], dix[parent], ordinal(p + "/")])
    out_files = []
    nsig = 0
    for f in files:
        d, _, name = f["path"].rpartition("/")
        flags = (1 if f.get("reachable") else 0) | (2 if f.get("entry") else 0) | (4 if f.get("pure") else 0)
        sigs = [sig_name(s) for s in (f.get("signatures") or [])[:MAX_SIGS]]
        nsig += len(f.get("signatures") or [])
        reached = f.get("reached_from_entries")
        reached = len(reached) if isinstance(reached, list) else (reached or 0)
        out_files.append([
            name, dix[d], ordinal(f["path"]), int(f.get("lines") or 0), role_ix.get(f.get("role"), role_ix["other"]),
            flags, sec_url.get(f.get("section"), ""), f.get("title") or name, first_sentence(f.get("synopsis") or ""),
            blobs.get(f["path"], ""), reached, sigs, f.get("lang") or "", f.get("canonical_status") or "",
        ])
    break_ties(folders, [""] + [p + "/" for p in dirs])
    break_ties(out_files, [f["path"] for f in files])
    inner, cross_out, cross_in = [], 0, 0
    for f in files:
        for e in edges_by_src.get(f["id"], ()):
            if e[1] in local:
                inner.append([local[f["id"]], local[e[1]], kind_ix[e[2]]])
            else:
                cross_out += 1
    ids = set(local)
    for e in g["edges"]:
        if e[1] in ids and e[0] not in ids:
            cross_in += 1
    inner.sort()
    meta = next(r for r in g["repos"] if r["repo"] == repo)
    counts = {
        "files": len(files),
        "lines": sum(f[3] for f in out_files),
        "reachable": sum(1 for f in out_files if f[5] & 1),
        "entries": sum(1 for f in out_files if f[5] & 2),
        "folders": len(folders) - 1,
        "sections": len({f[6] for f in out_files if f[6]}),
        "functions": nsig,
        "edges_inside": len(inner),
        "edges_out": cross_out,
        "edges_in": cross_in,
    }
    return {
        "schema": "repokuiper-v1",
        "law": "k = sha256(path)[:32 bits]; u = k/2^32; theta = frac(k*0.6180339887498949)*2pi; "
               "folder d = Rp*(0.44+0.40*sqrt(u)), R = 0.24*Rp; file d = Rf*(0.04+0.34*sqrt(u)); R0 = 1000",
        "repo": repo, "commit": meta["commit"], "license": meta.get("license") or "",
        "cut": g.get("cut", ""), "base": g.get("base", ""), "gh": f"https://github.com/{GITHUB_OWNER}/{repo}",
        "repo_page": f"repos/{slug(repo)}.html",
        "summary": meta.get("readme_summary") or "",
        "fields": ["name", "folder", "key", "lines", "role", "flags(1 reachable,2 entry,4 pure)", "section",
                   "title", "synopsis", "blob", "reached_from_entries", "signatures", "lang", "canonical_status"],
        "band": [FILE_IN, FILE_SPAN], "folders": folders, "files": out_files, "edges": inner, "counts": counts,
    }


def index_data(g, per_repo, role_ix):
    """The estate universe: each repository is one body, keyed by sha256 of its name."""
    files = []
    for repo in sorted(per_repo, key=str.lower):
        d = per_repo[repo]
        roles = Counter(f[4] for f in d["files"])
        dom = roles.most_common(1)[0][0] if roles else role_ix["other"]
        c = d["counts"]
        syn = (f"{c['files']} files, {c['lines']:,} lines, {c['reachable']} reachable, "
               f"{c['entries']} entries, {c['functions']} functions. ") + (d["summary"][:220])
        files.append([repo, 0, ordinal(repo), c["lines"], dom, 1 if c["reachable"] else 0,
                      d["repo_page"], repo, syn, "", 0, [], "", "", slug(repo) + ".html", d["commit"]])
    break_ties(files, [f[0] for f in files])
    counts = {"repos": len(files), "files": sum(d["counts"]["files"] for d in per_repo.values()),
              "lines": sum(d["counts"]["lines"] for d in per_repo.values()),
              "reachable": sum(d["counts"]["reachable"] for d in per_repo.values()),
              "functions": sum(d["counts"]["functions"] for d in per_repo.values())}
    return {"schema": "repokuiper-index-v1", "repo": "", "commit": "", "cut": g.get("cut", ""), "base": g.get("base", ""),
            "gh": f"https://github.com/{GITHUB_OWNER}", "law": "k = sha256(repository name)[:32 bits]; u = k/2^32; theta = frac(k*0.6180339887498949)*2pi; "
                   "d = R0*(0.08+0.86*sqrt(u)); R0 = 1000", "band": [0.08, 0.86],
            "folders": [["", -1, 0]], "files": files, "edges": [], "counts": counts}


# ---------------------------------------------------------------- pages

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="stylesheet" href="repokuiper.css">{mod_css}
</head><body data-json="{json}" data-index="{is_index}">
<canvas id="sky" aria-label="{aria}"></canvas>
<header id="hud"><div id="line1">{line1}</div><div id="line2"><span id="crumb"></span></div>
<nav id="tools"><button data-k="Backspace" title="pull back (backspace)">&#8592; back</button><button data-k="h" title="home (h)">home</button><button data-k="e" title="edges (e)">edges</button><button data-k="l" title="names (l)">names</button><button data-k="x" title="x-ray (x)">x-ray</button><button data-k="p" title="pause (p)">pause</button><button data-k="f" title="find (f)">find</button><button data-k="?" title="how this works">?</button>{up}</nav></header>
<aside id="card" hidden></aside>
<div id="find" hidden><input id="q" type="search" placeholder="filter by path or title" autocomplete="off"><ol id="list"></ol></div>
<div id="help" hidden><p><b>{law_title}</b></p><p>Every body's position is computed from its permanent ordinal, never stored: k is the first 32 bits of sha256 of its path, r grows with &radic;k and &theta; = k &times; golden angle. Folders are orbits; each folder's files sit in its core and its sub-folders in its annulus. Adding a file never moves another.</p><p>Colour = role, brightness = reachable from an entry point (dim = unreached), size = lines. Small moons = functions from the signatures.</p><p><b>tap</b> a body for its card &middot; <b>tap</b> inside an orbit to travel in &middot; <b>back</b> / backspace to pull back &middot; drag to pan &middot; pinch or scroll to zoom &middot; <b>e</b> edges &middot; <b>l</b> names &middot; <b>x</b> x-ray &middot; <b>p</b> pause</p><p class="m">Data: {cut}. {law}</p><button data-k="?">close</button></div>
<div id="err" hidden></div>
<noscript><div class="ns"><h1>{h1}</h1><p>{line1}</p>{nolist}</div></noscript>
<script src="repokuiper.js"></script>{mod_js}
</body></html>
"""


def header_line(d):
    c = d["counts"]
    unreached = c["files"] - c["reachable"]
    return (f"<b>{html.escape(d['repo'])}</b> @ <code>{d['commit'][:7]}</code> &middot; {c['files']:,} files "
            f"&middot; {c['lines']:,} lines &middot; {c['reachable']:,} reachable ({unreached:,} unreached) &middot; "
            f"{c['entries']:,} entries &middot; {c['functions']:,} functions &middot; {c['folders']:,} folders &middot; "
            f"{c['edges_inside']:,} resolved edges inside, {c['edges_out']:,} out / {c['edges_in']:,} in across repos")


def noscript_list(d):
    base = d["base"]
    by = defaultdict(list)
    paths = folder_paths(d["folders"])
    for f in d["files"]:
        by[f[1]].append(f)
    parts = []
    for fi in sorted(by, key=lambda i: paths[i]):
        parts.append(f"<h2>{html.escape(paths[fi] or '/')}</h2><ul>")
        for f in by[fi]:
            href = base + f[6] if f[6] else d["gh"]
            parts.append(f'<li><a href="{html.escape(href)}">{html.escape(f[0])}</a> '
                         f'&middot; {f[3]} lines &middot; {html.escape(f[7])}</li>')
        parts.append("</ul>")
    return "".join(parts)


def folder_paths(folders):
    out = []
    for name, parent, _ in folders:
        out.append("" if parent < 0 else (out[parent] + "/" + name if out[parent] else name))
    return out


def modules():
    return [m for m in MODULES if os.path.isfile(os.path.join(HERE, f"repokuiper-{m}.js"))]


def module_tags():
    css = "".join(f'\n<link rel="stylesheet" href="repokuiper-{m}.css">' for m in modules()
                  if os.path.isfile(os.path.join(HERE, f"repokuiper-{m}.css")))
    js = "".join(f'\n<script src="repokuiper-{m}.js"></script>' for m in modules())
    return css, js


_SAFE_NAME = re.compile(r"^[A-Za-z0-9_.-]+\.json$")


def run_hooks(g, per_repo, idx, out, src=""):
    """Call each kuiper_<name>.py build(ctx); a failing hook is reported and its data left out (the mode hides).
    A module may also define cluster_index(idx, result) to regroup the index universe (K4: one folder per repo
    community); it runs before index.html/index.json are written and a failure leaves the index flat."""
    import importlib.util
    written = {}
    for m in tuple(MODULES) + LATE_HOOKS:
        path = os.path.join(HERE, f"kuiper_{m}.py")
        if not os.path.isfile(path):
            continue
        try:
            spec = importlib.util.spec_from_file_location(f"kuiper_{m}", path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            res = mod.build({"graph": g, "per_repo": per_repo, "index": idx, "slug": slug, "out": out,
                             "extras_dir": os.path.dirname(HERE), "src": src}) or {}
            for fname, obj in sorted(res.items()):
                if not _SAFE_NAME.match(fname) or fname in ("index.json",) or any(fname == slug(r) + ".json" for r in per_repo):
                    raise ValueError(f"refusing output name {fname!r}")
                with open(os.path.join(out, fname), "w", encoding="utf-8") as fh:
                    json.dump(obj, fh, separators=(",", ":"), ensure_ascii=False, sort_keys=True)
                written[fname] = m
            if hasattr(mod, "cluster_index") and "index.galaxy.json" in res:
                trial = json.loads(json.dumps(idx))
                mod.cluster_index(trial, res["index.galaxy.json"])
                assert len(trial["files"]) == len(idx["files"])
                assert all(trial["folders"][i][1] < i for i in range(1, len(trial["folders"])))
                idx.clear()
                idx.update(trial)
        except Exception as e:  # noqa: BLE001 - a module's data is optional by contract
            print(f"repokuiper: warning: module {m} data hook failed ({type(e).__name__}: {e}); its mode stays hidden",
                  file=sys.stderr)
    return written


def write_page(out, name, d, is_index=False):
    if is_index:
        c = d["counts"]
        line1 = (f"<b>Every repository its own Kuiper</b> &middot; {c['repos']} repositories &middot; "
                 f"{c['files']:,} files &middot; {c['lines']:,} lines &middot; {c['reachable']:,} reachable "
                 f"&middot; {c['functions']:,} functions &middot; tap a body, then open its Kuiper")
        items = "".join(f'<li><a href="{f[14]}">{html.escape(f[0])}</a> &middot; {html.escape(f[8][:120])}</li>'
                        for f in d["files"])
        nolist = f"<ul>{items}</ul>"
        title, h1 = "Repository Kuipers", "Every repository its own Kuiper"
        up = ""
        desc = f"{c['repos']} repositories, each drawn as its own Kuiper universe."
    else:
        line1 = header_line(d)
        nolist = noscript_list(d)
        title = f"{d['repo']} Kuiper"
        h1 = f"{d['repo']} @ {d['commit'][:7]}"
        up = '<a id="up" href="index.html">all repos</a>'
        if d["repo"] == "gridatlas":
            up += ' <a href="gridatlas-build.html">GridAtlas build</a>'
        desc = f"Kuiper universe of {d['repo']}: {d['counts']['files']} files placed by permanent ordinal."
    mod_css, mod_js = module_tags()
    page = PAGE.format(mod_css=mod_css, mod_js=mod_js, title=html.escape(title), desc=html.escape(desc), json=name + ".json",
                       is_index="1" if is_index else "0", aria=html.escape(title + ": canvas universe"),
                       line1=line1, up=up, law_title="No claim without a key; no position without an ordinal.",
                       cut=html.escape(d["cut"]), law=html.escape(d["law"]), h1=html.escape(h1), nolist=nolist)
    with open(os.path.join(out, name + ".html"), "w", encoding="utf-8") as fh:
        fh.write(page)
    with open(os.path.join(out, name + ".json"), "w", encoding="utf-8") as fh:
        json.dump(d, fh, separators=(",", ":"), ensure_ascii=False, sort_keys=False)


def build(graph_path=DEFAULT_GRAPH, src=DEFAULT_SRC, out=DEFAULT_OUT, repos=None, graph=None):
    g = graph if graph is not None else json.load(open(graph_path, encoding="utf-8"))
    os.makedirs(out, exist_ok=True)
    roles = [[r["id"], r["title"], r["colour"]] for r in g["roles"]]
    role_ix = {r[0]: i for i, r in enumerate(roles)}
    if "other" not in role_ix:
        role_ix["other"] = len(roles)
        roles.append(["other", "Other", "#4c5a65"])
    kinds = sorted({e[2] for e in g["edges"]})
    kind_ix = {k: i for i, k in enumerate(kinds)}
    sec_url = {s["section"]: s["url"] for s in g["sections"]}
    by_repo = defaultdict(list)
    for f in g["files"]:
        by_repo[f["repo"]].append(f)
    edges_by_src = defaultdict(list)
    for e in g["edges"]:
        edges_by_src[e[0]].append(e)
    per_repo = {}
    for meta in g["repos"]:
        repo = meta["repo"]
        if repos and repo not in repos:
            continue
        if meta.get("visibility", "public") != "public" or not by_repo.get(repo):
            continue
        blobs = git_blobs(src, repo, meta["commit"]) if src else {}
        d = repo_data(g, repo, by_repo[repo], edges_by_src, sec_url, role_ix, kind_ix, blobs)
        d["roles"], d["kinds"] = roles, kinds
        per_repo[repo] = d
        write_page(out, slug(repo), d)
    if "gridatlas" in per_repo:
        from gridatlas_build import write as write_gridatlas_build
        write_gridatlas_build(out, g, per_repo["gridatlas"])
    idx = index_data(g, per_repo, role_ix)
    idx["roles"], idx["kinds"] = roles, kinds
    run_hooks(g, per_repo, idx, out, src)
    write_page(out, "index", idx, is_index=True)
    assets = ["repokuiper.js", "repokuiper.css"]
    for m in modules():
        assets += [a for a in (f"repokuiper-{m}.js", f"repokuiper-{m}.css") if os.path.isfile(os.path.join(HERE, a))]
    for asset in assets:
        shutil.copyfile(os.path.join(HERE, asset), os.path.join(out, asset))
    return per_repo


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--graph", default=DEFAULT_GRAPH)
    ap.add_argument("--src", default=DEFAULT_SRC, help="directory of git clones for blob ids ('' to skip)")
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--repo", action="append", help="only these repositories (repeatable)")
    a = ap.parse_args(argv)
    if not os.path.isfile(a.graph):
        sys.exit(f"repokuiper: build_graph.json not found at {a.graph!r}; pass --graph or set EXPLORE_GRAPH")
    try:
        with open(a.graph, encoding="utf-8") as fh:
            g = json.load(fh)
    except ValueError as e:
        sys.exit(f"repokuiper: {a.graph} is not valid JSON ({e})")
    missing = [k for k in ("files", "edges", "repos", "roles", "sections") if not isinstance(g.get(k), list)]
    if missing:
        sys.exit(f"repokuiper: {a.graph} lacks {', '.join(missing)}; is it an explore-build-graph-v1 file?")
    if a.src and not os.path.isdir(a.src):
        print(f"repokuiper: warning: --src {a.src!r} is not a folder; blob ids left out", file=sys.stderr)
        a.src = ""
    per = build(a.graph, a.src, a.out, a.repo, graph=g)
    sizes = {r: os.path.getsize(os.path.join(a.out, slug(r) + ".json")) for r in per}
    big = max(sizes, key=sizes.get) if sizes else None
    print(f"wrote {len(per)} repository Kuipers + index to {a.out}"
          + (f"; largest JSON {big} {sizes[big]:,} bytes" if big else ""))


if __name__ == "__main__":
    sys.exit(main())
