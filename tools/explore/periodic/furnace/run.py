#!/usr/bin/env python3
"""FURNACE: batched runner for the 118 periodic code experiments.

Each real element Z has an ELECTRON (electron/e<Z>.py, the primary computation)
and a POSITRON (positron/p<Z>.py, an independent second method). Both expose
run(ctx, xp) -> {"value": ..., "picture": [...]}. The furnace loads the Explore
Code graph into arrays ONCE, runs every available pair in batches, compares the
two values within a tolerance and writes receipts:

    /tmp/vk/periodic/furnace/receipts.json   (machine receipts)
    /tmp/vk/periodic/furnace/index.html      (gallery, + gallery.css/js, data.js)
    furnace/RECEIPTS.md                      (human summary)

A disagreement is an ANNIHILATION: it is recorded, never hidden.
Backend: --xp numpy (default) or --xp cupy; experiments must only use the xp
module they are given on ctx arrays, so CuPy is a drop-in replacement.

Usage:
    python3 run.py                      # run once
    python3 run.py --every 600 --until-minutes 75
    python3 run.py --elements           # rebuild elements118.json from the cited source
"""
from __future__ import annotations

import argparse
import hashlib
import html
import importlib.util
import json
import math
import os
import re
import shutil
import sys
import time
import traceback
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True  # never drop __pycache__ into electron/ or positron/

HERE = Path(__file__).resolve().parent
ELECTRON_DIR = HERE / "electron"
POSITRON_DIR = HERE / "positron"
PAGE_DIR = HERE / "page"
ELEMENTS_JSON = HERE / "elements118.json"
RECEIPTS_MD = HERE / "RECEIPTS.md"
GRAPH = Path("/tmp/site8/explore-code/build_graph.json")
OUT = Path("/tmp/vk/periodic/furnace")
OPTIONAL_INPUTS = [
    Path("/tmp/vk/7/identity.json"),
    Path("/tmp/vk/clean/manifest.json"),
    Path("/tmp/vk/periodic/periodic.json"),
]
SCHEMA = "periodic-furnace-receipts-v1"
DEFAULT_TOL = {"rtol": 1e-9, "atol": 1e-9}
MAX_PICTURE = 400
MAX_LIST = 64
COLOURS = {"cyan": "#00ffff", "blue": "#66ccff", "grey": "#a6adbb",
           "white": "#ffffff", "line": "#2f343d"}

BLOCK_KINDS = {
    "s": ["import", "python-relative", "sys-path", "require", "dynamic-import",
          "url-import-meta", "worker", "import-map"],
    "p": ["script-src", "stylesheet", "modulepreload", "iframe", "script-call", "fetch"],
    "d": ["link", "estate-url", "comment-url"],
    "f": ["workflow-run"],
}


# --------------------------------------------------------------------------- backend
def get_xp(name: str = "numpy"):
    """Return the array module. 'cupy' needs CuPy installed (CUDA). A module
    object is passed through (tests use an array-module stand-in)."""
    if not isinstance(name, str) and name is not None:
        return name
    if name in ("numpy", "np", None):
        return np
    if name in ("cupy", "cp"):
        try:
            import cupy  # type: ignore
        except ImportError as exc:  # pragma: no cover - depends on host
            raise SystemExit("--xp cupy requested but CuPy is not installed: %s" % exc)
        return cupy
    raise SystemExit("unknown --xp backend %r (use numpy or cupy)" % name)


def to_host(v):
    """Convert xp arrays / numpy scalars to plain python (json-safe)."""
    if hasattr(v, "get") and callable(getattr(v, "get")) and not isinstance(v, dict):
        try:  # CuPy ndarray / scalar
            v = v.get()
        except TypeError:
            pass
    if isinstance(v, np.ndarray):
        return to_host(v.tolist())
    if isinstance(v, np.generic):
        return to_host(v.item())
    if isinstance(v, dict):
        return {str(k): to_host(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [to_host(x) for x in v]
    if isinstance(v, bool) or v is None or isinstance(v, str):
        return v
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        if math.isnan(v) or math.isinf(v):
            return str(v)
        return v
    return str(v)


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def digest(obj) -> str:
    return sha256_bytes(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode())


# --------------------------------------------------------------------------- elements
PGF_DATA = Path("/usr/share/texlive/texmf-dist/tex/latex/pgf-periodictable/pgfPT.data.tex")
PGF_NAMES = Path("/usr/share/texlive/texmf-dist/tex/latex/pgf-periodictable/pgfPT.names.tex")
PGF_STY = Path("/usr/share/texlive/texmf-dist/tex/latex/pgf-periodictable/pgf-PeriodicTable.sty")

_ROMAN = [(100, "c"), (90, "xc"), (50, "l"), (40, "xl"), (10, "x"), (9, "ix"),
          (5, "v"), (4, "iv"), (1, "i")]


def roman(n: int) -> str:
    out = ""
    for v, s in _ROMAN:
        while n >= v:
            out += s
            n -= v
    return out


def position(z: int):
    """(group or None, period, block, layout row, layout col) for the IUPAC form
    with Lu/Lr in group 3 and La-Yb / Ac-No in the separate f rows."""
    starts = [(1, 1), (3, 2), (11, 3), (19, 4), (37, 5), (55, 6), (87, 7), (119, 8)]
    period = max(p for s, p in starts if z >= s)
    first = dict((p, s) for s, p in starts)[period]
    i = z - first  # 0-based index in the period
    if period == 1:
        group = 1 if z == 1 else 18
    elif period in (2, 3):
        group = i + 1 if i < 2 else i + 11
    elif period in (4, 5):
        group = i + 1
    else:  # 6, 7: 32 elements, f run at index 2..15
        if i < 2:
            group = i + 1
        elif i < 16:
            group = None
        else:
            group = i - 13  # index 16 (Lu/Lr) -> group 3
    if group is None:
        block = "f"
    elif z == 2:
        block = "s"
    elif group <= 2:
        block = "s"
    elif group <= 12:
        block = "d"
    else:
        block = "p"
    if group is None:
        row = 9 if period == 6 else 10
        col = i + 1  # La/Ac at col 3 .. Yb/No at col 16
    else:
        row, col = period, group
    return group, period, block, row, col


METALLOIDS = {5, 14, 32, 33, 51, 52}
REACTIVE_NONMETALS = {1, 6, 7, 8, 9, 15, 16, 17, 34, 35, 53}
NOBLE = {2, 10, 18, 36, 54, 86}
POST_TRANSITION = {13, 31, 49, 50, 81, 82, 83, 84, 85}


def category(z: int, group, block) -> str:
    if z >= 109:
        return "unknown chemical properties"
    if z in NOBLE:
        return "noble gas"
    if z in REACTIVE_NONMETALS:
        return "reactive nonmetal"
    if z in METALLOIDS:
        return "metalloid"
    if z in POST_TRANSITION:
        return "post-transition metal"
    if group == 1:
        return "alkali metal"
    if group == 2:
        return "alkaline earth metal"
    if 57 <= z <= 71:
        return "lanthanide"
    if 89 <= z <= 103:
        return "actinide"
    return "transition metal"


def valence(z: int, group, block) -> int:
    """Valence electron count by the group convention: s/p main group = group (1,2)
    or group-10 (13-18), He = 2; d block = group number; f block = 3."""
    if z == 2:
        return 2
    if block == "f":
        return 3
    if group <= 12:
        return group
    return group - 10


def build_elements(data_path: Path = PGF_DATA, names_path: Path = PGF_NAMES):
    data_txt = data_path.read_text(encoding="latin-1")
    names_txt = names_path.read_text(encoding="latin-1")
    out = []
    for z in range(1, 119):
        r = roman(z)
        m = re.search(r"\\def\\pgfPT@data@%s\{(.*)\}%%" % r, data_txt)
        if not m:
            raise ValueError("no pgfPT data for Z=%d" % z)
        fields = {}
        for item in m.group(1).split(","):
            if "/" in item:
                val, key = item.rsplit("/", 1)
                fields[key.strip()] = val.strip()
        nm = re.search(r"\\def\\pgfPT@nomes@%s\{(.*)\}%%" % r, names_txt)
        name = None
        if nm:
            for item in nm.group(1).split(","):
                if item.endswith("/en"):
                    name = item[:-3]
        sym = fields["CS"]
        ar = fields.get("Ar", "")
        mass_number = ar.startswith("[")
        weight = float(ar.strip("[] "))
        en_raw = fields.get("eneg", "---")
        try:
            en = float(en_raw)
        except ValueError:
            en = None
        group, period, block, row, col = position(z)
        out.append({
            "Z": z, "symbol": sym, "name": name, "group": group, "period": period,
            "block": block, "weight": weight, "weight_is_mass_number": mass_number,
            "en": en, "valence": valence(z, group, block),
            "category": category(z, group, block), "row": row, "col": col,
        })
    return out


def write_elements(path: Path = ELEMENTS_JSON):
    els = build_elements()
    sty = PGF_STY.read_text(encoding="latin-1")
    ver = re.search(r"\\ProvidesPackage\{pgf-PeriodicTable\}\[([^\]]*)\]", sty)
    doc = {
        "schema": "elements118-v1",
        "source": {
            "dataset": "pgf-PeriodicTable LaTeX package (CTAN), %s" % (ver.group(1) if ver else "?"),
            "files": {
                str(PGF_DATA): sha256_file(PGF_DATA),
                str(PGF_NAMES): sha256_file(PGF_NAMES),
            },
            "url": "https://ctan.org/pkg/pgf-periodictable",
            "fields_from_source": {
                "symbol": "CS", "name": "English name (pgfPT.names.tex /en)",
                "weight": "Ar (relative atomic mass; [n] = mass number of the longest-lived isotope, flagged weight_is_mass_number)",
                "en": "eneg (Pauling electronegativity; '---' -> null)",
            },
            "fields_derived": {
                "group/period/block/row/col": "from Z by the IUPAC layout with Lu and Lr in group 3 and La-Yb, Ac-No in the f rows (group null)",
                "valence": "group convention: groups 1-2 -> group, 13-18 -> group-10, He -> 2, d block -> group number, f block -> 3",
                "category": "common periodic-table colour classes: metalloids B Si Ge As Sb Te; reactive nonmetals H C N O F P S Se Cl Br I; noble gases He-Rn; post-transition Al Ga In Sn Tl Pb Bi Po At; Z>=109 'unknown chemical properties'",
            },
            "built_by": "furnace/run.py --elements",
        },
        "elements": els,
    }
    path.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    return doc


def load_elements(path: Path = ELEMENTS_JSON):
    return json.loads(path.read_text())["elements"]


# --------------------------------------------------------------------------- context
def _index(values):
    names = sorted({"" if v is None else str(v) for v in values})
    lut = {n: i for i, n in enumerate(names)}
    return names, np.array([lut["" if v is None else str(v)] for v in values], dtype=np.int16)


def build_base(graph: dict, xp=np, inputs: dict | None = None) -> dict:
    """Load the graph into arrays once. Returns the shared part of ctx."""
    files = graph["files"]
    edges = graph["edges"]
    n = len(files)
    by_id = {f["id"]: i for i, f in enumerate(files)}
    kinds = [k["id"] for k in graph.get("edge_kinds", [])]
    for e in edges:
        if e[2] not in kinds:
            kinds.append(e[2])
    klut = {k: i for i, k in enumerate(kinds)}
    res_names, res_idx = _index([e[3] if len(e) > 3 else "" for e in edges])
    src = np.array([by_id[e[0]] for e in edges], dtype=np.int32)
    dst = np.array([by_id[e[1]] for e in edges], dtype=np.int32)
    ekind = np.array([klut[e[2]] for e in edges], dtype=np.int16)

    def ln(f, key):
        v = f.get(key)
        return len(v) if isinstance(v, (list, dict)) else 0

    host = {}
    for key, listname in [("role", "roles"), ("stage", "stages"),
                          ("domain_stage", "domain_stages"), ("lang", "langs"),
                          ("repo", "repos"), ("kind", "kinds"),
                          ("canonical_status", "canonical_statuses")]:
        names, idx = _index([f.get(key) for f in files])
        host[listname] = names
        host[key] = idx
    for key, src_key in [("n_defines", "defines"), ("n_imports", "imports"),
                         ("n_dependents", "dependents"), ("n_mentions", "mentions"),
                         ("n_mentioned_by", "mentioned_by"),
                         ("n_reached", "reached_from_entries"),
                         ("n_signatures", "signatures")]:
        host[key] = np.array([ln(f, src_key) for f in files], dtype=np.int32)
    host["lines"] = np.array([int(f.get("lines") or 0) for f in files], dtype=np.int32)
    host["section"] = np.array([int(f.get("section") or 0) for f in files], dtype=np.int32)
    host["block_no"] = np.array([int(f.get("block") or 0) for f in files], dtype=np.int32)
    host["depth"] = np.array([len(f.get("folder_hierarchy") or []) for f in files], dtype=np.int32)
    for key in ("entry", "reachable", "pure"):
        host[key] = np.array([bool(f.get(key)) for f in files], dtype=bool)
    dup = [f.get("duplicate_of") for f in files]
    host["duplicate_of"] = np.array([by_id.get(d, -1) if d is not None else -1 for d in dup], dtype=np.int32)
    host["is_duplicate"] = host["duplicate_of"] >= 0

    base = {"np": np, "xp": xp, "N": n, "E": len(edges),
            "edge_kinds": kinds, "edge_resolutions": res_names,
            "block_kinds": BLOCK_KINDS,
            "paths": ["%s/%s" % (f.get("repo"), f.get("path")) for f in files],
            "titles": [f.get("title") or "" for f in files],
            "name_words": [list(f.get("name_words") or []) for f in files],
            "inputs": dict(inputs or {}),
            "graph_cut": graph.get("cut"), "graph_schema": graph.get("schema")}
    base["src"], base["dst"] = xp.asarray(src), xp.asarray(dst)
    base["edge_kind"], base["edge_res"] = xp.asarray(ekind), xp.asarray(res_idx)
    for k, v in host.items():
        base[k] = xp.asarray(v) if isinstance(v, np.ndarray) else v
    # host copy of edge kinds for block masks
    base["_ekind_host"] = ekind
    return base


def element_ctx(base: dict, el: dict, xp=np) -> dict:
    ctx = dict(base)
    ctx.pop("_ekind_host", None)
    ctx["element"] = {k: el[k] for k in ("Z", "symbol", "name", "group", "period", "block",
                                          "weight", "en", "valence", "category")}
    ctx["seed"] = el["Z"]
    wanted = {i for i, k in enumerate(base["edge_kinds"]) if k in BLOCK_KINDS[el["block"]]}
    mask = np.isin(base["_ekind_host"], sorted(wanted)) if wanted else np.zeros(base["E"], bool)
    ctx["block_mask"] = xp.asarray(mask)
    return ctx


# --------------------------------------------------------------------------- experiments
_SIDE_DIRS: set = set()
_STASH: dict = {}


def _enter_side(d: Path):
    """Make d importable (e.g. electron/common.py) while keeping helper modules of
    the electron and positron dirs apart, even if both name a module 'common'."""
    d = str(Path(d).resolve())
    _SIDE_DIRS.add(d)
    for name, m in list(sys.modules.items()):
        f = getattr(m, "__file__", None) or ""
        owner = os.path.dirname(os.path.abspath(f)) if f else ""
        if owner in _SIDE_DIRS and owner != d:
            _STASH.setdefault(owner, {})[name] = sys.modules.pop(name)
    sys.modules.update(_STASH.pop(d, {}))
    while d in sys.path:
        sys.path.remove(d)
    sys.path.insert(0, d)


def _forget_sides(dirs):
    """Drop cached helper modules so a re-run sees files edited since the last tick."""
    dirs = {str(Path(d).resolve()) for d in dirs} | _SIDE_DIRS
    _STASH.clear()
    for name, m in list(sys.modules.items()):
        f = getattr(m, "__file__", None) or ""
        if f and os.path.dirname(os.path.abspath(f)) in dirs:
            del sys.modules[name]
    importlib.invalidate_caches()


def load_module(path: Path):
    path = Path(path)
    _enter_side(path.parent)
    name = "periodic_%s_%s" % (path.parent.name, path.stem)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def clean_picture(pic):
    """Keep only known primitives with numeric geometry and palette colours."""
    out = []
    if not isinstance(pic, list):
        return out
    num = ("x", "y", "r", "x1", "y1", "x2", "y2", "w", "h")
    for p in pic[:MAX_PICTURE]:
        if not isinstance(p, dict) or p.get("t") not in ("circle", "line", "rect", "poly", "text"):
            continue
        q = {"t": p["t"]}
        for k in num:
            if k in p:
                try:
                    v = float(to_host(p[k]))
                    if math.isfinite(v):
                        q[k] = round(v, 3)
                except (TypeError, ValueError):
                    pass
        c = p.get("c", "grey")
        q["c"] = c if c in COLOURS else "grey"
        if p["t"] == "poly":
            pts = []
            for pt in to_host(p.get("pts") or [])[:200]:
                try:
                    pts.append([round(float(pt[0]), 3), round(float(pt[1]), 3)])
                except (TypeError, ValueError, IndexError):
                    pass
            q["pts"] = pts
        if p["t"] == "text":
            q["s"] = str(p.get("s", ""))[:40]
        if "fill" in p:
            q["fill"] = bool(p["fill"])
        out.append(q)
    return out


def compare(e, p, tol=None):
    """Return (agree, max_abs_diff, reason)."""
    tol = dict(DEFAULT_TOL, **(tol or {}))
    rtol, atol = float(tol["rtol"]), float(tol["atol"])
    worst = [0.0]

    def num_ok(a, b):
        if isinstance(a, bool) or isinstance(b, bool):
            return a == b
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            d = abs(float(a) - float(b))
            worst[0] = max(worst[0], d)
            return d <= atol + rtol * abs(float(a))
        return a == b

    def walk(a, b, where):
        if isinstance(a, dict) and isinstance(b, dict):
            if set(a) != set(b):
                return "keys differ at %s: %s" % (where or "value", sorted(set(a) ^ set(b))[:6])
            for k in sorted(a):
                r = walk(a[k], b[k], "%s.%s" % (where, k) if where else k)
                if r:
                    return r
            return None
        if isinstance(a, list) and isinstance(b, list):
            if len(a) != len(b):
                return "length differs at %s: %d vs %d" % (where or "value", len(a), len(b))
            for i, (x, y) in enumerate(zip(a, b)):
                r = walk(x, y, "%s[%d]" % (where, i))
                if r:
                    return r
            return None
        if not num_ok(a, b):
            return "differs at %s: %r vs %r" % (where or "value", a, b)
        return None

    reason = walk(e, p, "")
    return reason is None, worst[0], reason


def rel_name(path: Path) -> str:
    """'electron/e1.py': the side folder and file name, never an absolute path."""
    path = Path(path)
    return "%s/%s" % (path.parent.name, path.name)


def scrub(text: str) -> str:
    """Remove absolute directory prefixes from error text (receipts are published)."""
    text = str(text).replace(str(HERE) + os.sep, "")
    return re.sub(r"(/[^\s\"':]+)+/(?=[^/\s\"']+)", "", text)


def run_side(path: Path, ctx: dict, xp):
    rec = {"file": rel_name(path), "file_sha256": sha256_file(path)}
    t0 = time.perf_counter()
    try:
        mod = load_module(path)
        out = mod.run(ctx, xp)
        if not isinstance(out, dict) or "value" not in out:
            raise TypeError("run() must return a dict with 'value' (and 'picture')")
        value = to_host(out["value"])
        if isinstance(value, list) and len(value) > MAX_LIST:
            raise ValueError("value list longer than %d" % MAX_LIST)
        rec["value"] = value
        rec["picture"] = clean_picture(out.get("picture") or [])
        for attr, key in (("MEASURES", "measures"), ("EVIDENCE", "evidence"), ("TOL", "tol")):
            if hasattr(mod, attr):
                rec[key] = to_host(getattr(mod, attr))
        for key in ("measures", "evidence"):
            if key in out and key not in rec:
                rec[key] = to_host(out[key])
    except Exception as exc:  # recorded, never hidden
        rec["error"] = scrub("%s: %s" % (type(exc).__name__, exc))
        rec["traceback"] = scrub(traceback.format_exc(limit=4)[-1500:])
    rec["ms"] = round((time.perf_counter() - t0) * 1000, 3)
    return rec


def run_element(base: dict, el: dict, xp, electron_dir: Path, positron_dir: Path, inputs_digest: str):
    z = el["Z"]
    ep, pp = electron_dir / ("e%d.py" % z), positron_dir / ("p%d.py" % z)
    rec = {k: el[k] for k in ("Z", "symbol", "name", "group", "period", "block", "weight",
                              "en", "valence", "category", "row", "col")}
    rec["inputs_digest"] = inputs_digest
    have_e, have_p = ep.exists(), pp.exists()
    if not (have_e and have_p):
        rec["status"] = "not yet built"
        rec["detail"] = ("electron only" if have_e else "positron only" if have_p else "neither file")
        return rec
    ctx_e = element_ctx(base, el, xp)
    ctx_p = element_ctx(base, el, xp)
    e = run_side(ep, ctx_e, xp)
    p = run_side(pp, ctx_p, xp)
    rec["electron"], rec["positron"] = e, p
    rec["measures"] = e.get("measures") or p.get("measures") or ""
    rec["evidence"] = sorted(set(map(str, (e.get("evidence") or []) + (p.get("evidence") or []))))
    tol = dict(DEFAULT_TOL, **(e.get("tol") or p.get("tol") or {}))
    rec["tolerance"] = tol
    if "error" in e or "error" in p:
        rec["status"] = "annihilate"
        rec["reason"] = "error: " + "; ".join(
            "%s %s" % (side, r["error"]) for side, r in (("electron", e), ("positron", p)) if "error" in r)
        rec["max_abs_diff"] = None
    else:
        agree, diff, reason = compare(e["value"], p["value"], tol)
        rec["status"] = "agree" if agree else "annihilate"
        rec["max_abs_diff"] = diff
        if reason:
            rec["reason"] = reason
    rec["outputs_digest"] = digest({"electron": e.get("value", e.get("error")),
                                    "positron": p.get("value", p.get("error")),
                                    "status": rec["status"]})
    return rec


# --------------------------------------------------------------------------- run
def run_all(xp_name="numpy", batch=16, graph_path: Path = GRAPH, out_dir: Path = OUT,
            electron_dir: Path = ELECTRON_DIR, positron_dir: Path = POSITRON_DIR,
            elements=None, write_page=True, write_md=True, md_path: Path = RECEIPTS_MD):
    xp = get_xp(xp_name)
    t_all = time.perf_counter()
    _forget_sides([electron_dir, positron_dir])
    elements = elements or load_elements()
    # keyed by file name only; the digest covers content hashes, not paths
    inputs = {"build_graph.json": sha256_file(graph_path),
              "elements118.json": sha256_file(ELEMENTS_JSON)}
    t0 = time.perf_counter()
    graph = json.loads(Path(graph_path).read_text())
    base = build_base(graph, xp, inputs)
    del graph
    load_ms = (time.perf_counter() - t0) * 1000
    inputs_digest = digest(sorted(inputs.values()))
    records, batches = [], []
    for bi in range(0, len(elements), batch):
        chunk = elements[bi:bi + batch]
        tb = time.perf_counter()
        for el in chunk:
            records.append(run_element(base, el, xp, electron_dir, positron_dir, inputs_digest))
        if hasattr(xp, "cuda"):  # make GPU timings honest
            try:
                xp.cuda.Stream.null.synchronize()
            except Exception:
                pass
        batches.append({"index": len(batches), "Z": [el["Z"] for el in chunk],
                        "ms": round((time.perf_counter() - tb) * 1000, 3)})
    counts = {"elements": len(records),
              "built": sum(r["status"] != "not yet built" for r in records),
              "agree": sum(r["status"] == "agree" for r in records),
              "annihilate": sum(r["status"] == "annihilate" for r in records),
              "not_yet_built": sum(r["status"] == "not yet built" for r in records),
              "electron_files": sum((electron_dir / ("e%d.py" % r["Z"])).exists() for r in records),
              "positron_files": sum((positron_dir / ("p%d.py" % r["Z"])).exists() for r in records)}
    receipts = {
        "schema": SCHEMA,
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "backend": getattr(xp, "__name__", str(xp)),
        "graph_cut": base.get("graph_cut"),
        "inputs": inputs, "inputs_digest": inputs_digest,
        "elements_source": "elements118.json",
        "contract": "electron/e<Z>.py + positron/p<Z>.py: run(ctx, xp) -> {value, picture}",
        "default_tolerance": DEFAULT_TOL,
        "counts": counts,
        "outputs_digest": digest([[r["Z"], r["status"], r.get("outputs_digest")] for r in records]),
        "timing": {"load_ms": round(load_ms, 3), "batches": batches,
                   "total_ms": round((time.perf_counter() - t_all) * 1000, 3)},
        "elements": records,
    }
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = out_dir / "receipts.json.tmp"
    tmp.write_text(json.dumps(receipts, indent=1, ensure_ascii=False))
    os.replace(tmp, out_dir / "receipts.json")
    if write_page:
        render_page(receipts, out_dir)
    if write_md:
        write_receipts_md(receipts, md_path)
    return receipts


# --------------------------------------------------------------------------- page
def fmt_value(v, limit=120):
    s = json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v
    return s if len(s) <= limit else s[:limit - 1] + "\u2026"


def render_page(receipts: dict, out_dir: Path):
    tpl = (PAGE_DIR / "index.template.html").read_text()
    c = receipts["counts"]
    items = []
    for r in receipts["elements"]:
        if r["status"] == "not yet built":
            tail = "not yet built"
        else:
            tail = "%s; electron %s; positron %s" % (
                r["status"], fmt_value(r["electron"].get("value", r["electron"].get("error")), 60),
                fmt_value(r["positron"].get("value", r["positron"].get("error")), 60))
            if r.get("measures"):
                tail = html.escape(r["measures"][:100]) + " \u2014 " + html.escape(tail)
            else:
                tail = html.escape(tail)
        items.append("<li>%d %s %s: %s</li>" % (r["Z"], html.escape(r["symbol"]),
                                                html.escape(r["name"] or ""), tail))
    summary = ("%d of 118 built: %d agree, %d annihilate, %d not yet built. Backend %s, graph cut %s."
               % (c["built"], c["agree"], c["annihilate"], c["not_yet_built"],
                  receipts["backend"], receipts.get("graph_cut")))
    page = (tpl.replace("{{SUMMARY}}", html.escape(summary))
               .replace("{{NOSCRIPT_LIST}}", "\n".join(items))
               .replace("{{GENERATED}}", html.escape(receipts["generated_utc"])))
    # slim copy for the page (no tracebacks)
    slim = json.loads(json.dumps(receipts))
    for r in slim["elements"]:
        for side in ("electron", "positron"):
            if side in r:
                r[side].pop("traceback", None)
    data = "window.FURNACE = " + json.dumps(slim, ensure_ascii=False).replace("</", "<\\/") + ";\n"
    (out_dir / "data.js").write_text(data)
    for name in ("gallery.css", "gallery.js"):
        shutil.copyfile(PAGE_DIR / name, out_dir / name)
    (out_dir / "index.html").write_text(page)


def write_receipts_md(receipts: dict, path: Path):
    c = receipts["counts"]
    lines = ["# Furnace receipts (generated by run.py; do not edit by hand)", "",
             "Generated %s, backend `%s`, graph cut `%s`." % (
                 receipts["generated_utc"], receipts["backend"], receipts.get("graph_cut")),
             "", "Inputs digest `%s`, outputs digest `%s`." % (
                 receipts["inputs_digest"][:16], receipts["outputs_digest"][:16]),
             "", "| built | agree | annihilate | not yet built | load ms | total ms |",
             "|---|---|---|---|---|---|",
             "| %d | %d | %d | %d | %.0f | %.0f |" % (c["built"], c["agree"], c["annihilate"],
                                                    c["not_yet_built"], receipts["timing"]["load_ms"],
                                                    receipts["timing"]["total_ms"]), "",
             "Machine receipts: `receipts.json`; gallery: `index.html` (both in the furnace output folder).",
             "", "| Z | El | status | measures | electron | positron | max diff | ms e/p |",
             "|---|---|---|---|---|---|---|---|"]
    for r in receipts["elements"]:
        if r["status"] == "not yet built":
            continue
        e, p = r["electron"], r["positron"]
        cell = lambda s: str(s).replace("|", "\\|").replace("\n", " ")
        lines.append("| %d | %s | %s | %s | %s | %s | %s | %s/%s |" % (
            r["Z"], r["symbol"], r["status"], cell(r.get("measures", "")[:80]),
            cell(fmt_value(e.get("value", e.get("error")), 50)),
            cell(fmt_value(p.get("value", p.get("error")), 50)),
            "" if r.get("max_abs_diff") is None else "%.3g" % r["max_abs_diff"],
            e["ms"], p["ms"]))
    ann = [r for r in receipts["elements"] if r["status"] == "annihilate"]
    if ann:
        lines += ["", "## Annihilations (kept, never hidden)", ""]
        for r in ann:
            lines.append("- %d %s: %s" % (r["Z"], r["symbol"], cell(r.get("reason", ""))[:300]))
    path.write_text("\n".join(lines) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--xp", default="numpy", help="numpy (default) or cupy")
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--graph", default=str(GRAPH), help="build_graph.json (the only graph input)")
    ap.add_argument("--once", action="store_true", help="single pass (the default; overrides --every)")
    ap.add_argument("--elements", action="store_true", help="rebuild elements118.json and exit")
    ap.add_argument("--every", type=float, default=0, help="re-run every N seconds")
    ap.add_argument("--until-minutes", type=float, default=75)
    a = ap.parse_args(argv)
    if a.elements:
        doc = write_elements()
        print("wrote %s (%d elements)" % (ELEMENTS_JSON, len(doc["elements"])))
        return 0
    stop = time.time() + a.until_minutes * 60
    while True:
        r = run_all(a.xp, a.batch, graph_path=Path(a.graph), out_dir=Path(a.out))
        c = r["counts"]
        print("%s built %d agree %d annihilate %d not-yet %d (e files %d, p files %d) %.0f ms" % (
            r["generated_utc"], c["built"], c["agree"], c["annihilate"], c["not_yet_built"],
            c["electron_files"], c["positron_files"], r["timing"]["total_ms"]), flush=True)
        if a.once or not a.every or time.time() + a.every > stop:
            return 0
        time.sleep(a.every)


if __name__ == "__main__":
    sys.exit(main())
