"""ELECTRON shared helpers: graph arrays, element parameters, the 20 measure families.

Primary computation for the furnace (see GRID.md). Every e<Z>.py calls
run_element(Z, ctx, xp). All array work goes through `xp` (numpy now, CuPy
later); Python loops only run over parameters (hops, chunks), never over files.
Deterministic, no network, no randomness: ties are broken by file id.

Edge direction in build_graph.json: edges[i] = [a, b, kind, flags] means file a
depends on / loads / runs / links file b (b.dependents contains a).
"""
from __future__ import annotations

import json
import math
import os
import re

import numpy as _np  # host-side preparation only; measures use xp

GRAPH_PATH = "/tmp/site8/explore-code/build_graph.json"
HERE = os.path.dirname(os.path.abspath(__file__))
ELEMENTS_JSON = os.path.join(os.path.dirname(HERE), "elements118.json")

# ---------------------------------------------------------------- edge blocks
# block letter -> edge kinds (build_graph edge_kinds ids)
BLOCK_EDGES = {
    "s": ("script-src", "stylesheet", "iframe", "modulepreload", "import-map"),   # page loads
    "p": ("import", "python-relative", "sys-path", "require", "dynamic-import",
          "url-import-meta"),                                                     # code imports
    "d": ("workflow-run", "script-call", "worker"),                               # run / orchestration
    "f": ("link", "estate-url", "fetch", "comment-url"),                          # references
}
BLOCK_TITLE = {"s": "page-load edges", "p": "code-import edges",
               "d": "run/orchestration edges", "f": "reference edges"}
STAGE_ORDER = {"ingest": 0, "transform": 1, "output": 2}  # 'unknown' -> -1

PALETTE = {"bg": "#0b0e14", "line": "#2f343d", "text": "#a6adbb", "hi": "#00ffff",
           "accent": "#66ccff", "white": "#ffffff"}

# --------------------------------------------------------------- element data
_PERIOD_START = [1, 3, 11, 19, 37, 55, 87, 119]


def layout_from_z(z: int) -> dict:
    """Standard 18-column layout (IUPAC form: Sc/Y/Lu/Lr in group 3; La-Yb, Ac-No f-block)."""
    p = max(i for i in range(7) if _PERIOD_START[i] <= z) + 1
    start = _PERIOD_START[p - 1]
    i = z - start
    if p == 1:
        return {"period": 1, "group": 1 if z == 1 else 18, "block": "s"}
    if p in (2, 3):
        if i < 2:
            return {"period": p, "group": i + 1, "block": "s"}
        return {"period": p, "group": i + 11, "block": "p"}
    if p in (4, 5):
        g = i + 1
        return {"period": p, "group": g, "block": "s" if g <= 2 else ("d" if g <= 12 else "p")}
    # periods 6, 7
    if i < 2:
        return {"period": p, "group": i + 1, "block": "s"}
    if i < 16:
        return {"period": p, "group": None, "block": "f"}
    g = i - 13
    return {"period": p, "group": g, "block": "d" if g <= 12 else "p"}


def _valence_from_layout(lay: dict) -> int:
    b, g = lay["block"], lay["group"]
    if b == "s":
        return 2 if g == 18 else g
    if b == "p":
        return g - 10
    if b == "d":
        return g
    return 3


_ELEM_CACHE: dict | None = None


def _elements_file() -> dict:
    global _ELEM_CACHE
    if _ELEM_CACHE is None:
        _ELEM_CACHE = {}
        if os.path.exists(ELEMENTS_JSON):
            try:
                data = json.load(open(ELEMENTS_JSON))
                rows = data.get("elements", data) if isinstance(data, dict) else data
                for r in rows:
                    zz = r.get("Z", r.get("atomic_number", r.get("number")))
                    if zz is not None:
                        _ELEM_CACHE[int(zz)] = r
            except Exception:  # unreadable table: fall back to layout
                _ELEM_CACHE = {}
    return _ELEM_CACHE


def _pick(d: dict, *names):
    for n in names:
        if isinstance(d, dict) and d.get(n) is not None:
            return d[n]
    return None


def element_params(z: int, ctx: dict | None) -> dict:
    """Merge ctx element props > furnace/elements118.json > layout derived from Z."""
    lay = layout_from_z(z)
    src = {}
    if isinstance(ctx, dict):
        src = ctx.get("element") or ctx.get("props") or {}
    row = _elements_file().get(z, {})
    def get(*names):
        v = _pick(src, *names)
        return v if v is not None else _pick(row, *names)
    period = int(get("period") or lay["period"])
    block = str(get("block") or lay["block"]).lower()[:1]
    group = get("group")
    group = int(group) if group not in (None, "", "f") else lay["group"]
    en = get("electronegativity", "en", "electronegativity_pauling")
    try:
        en = float(en) if en is not None else None
    except (TypeError, ValueError):
        en = None
    val = get("valence_electrons", "valence")
    try:
        val = int(val) if val is not None else _valence_from_layout(lay)
    except (TypeError, ValueError):
        val = _valence_from_layout(lay)
    sym = get("symbol") or ""
    name = get("name") or ""
    if block == "f":
        family = "L" if period == 6 else "A"
        fidx = z - (56 if period == 6 else 88)          # La/Ac = 1
    else:
        family = str(group)
        fidx = 0
    return {
        "Z": z, "symbol": sym, "name": name, "period": period, "group": group,
        "block": block, "electronegativity": en, "valence": val, "family": family,
        "f_index": fidx,
        # experiment parameters
        "d": period,                                   # depth / scale / row selector
        "v": max(1, min(int(val), 8)),                 # max bonds drawn = top files named
        "q": round(en / 4.0, 6) if en is not None else 0.5,  # quantile reported
        "k": z,                                        # k / seed
        "edge_block": block,                           # which edge kinds (BLOCK_EDGES)
    }


# ----------------------------------------------------------------- graph load
_HOST: dict | None = None
_DEV: dict = {}


def _count_params(sig: str) -> int:
    a, b = sig.find("("), sig.rfind(")")
    if a < 0 or b <= a:
        return 0
    inner = sig[a + 1:b].strip()
    if not inner:
        return 0
    depth, n = 0, 1
    for ch in inner:
        if ch in "([{<":
            depth += 1
        elif ch in ")]}>":
            depth -= 1
        elif ch == "," and depth == 0:
            n += 1
    return n


def _graph_path(ctx) -> str:
    """build_graph.json path: from ctx["inputs"] (FURNACE v1) if named there, else default."""
    inputs = ctx.get("inputs") if isinstance(ctx, dict) else None
    if isinstance(inputs, dict):
        for p in sorted(inputs):
            if str(p).endswith("build_graph.json") and os.path.exists(p):
                return str(p)
    return GRAPH_PATH


def _host_graph(graph: dict | None = None, path: str = GRAPH_PATH) -> dict:
    global _HOST
    if graph is None and _HOST is not None:
        return _HOST
    g = graph if graph is not None else json.load(open(path))
    files = g["files"]
    n = len(files)
    commits = {r["repo"]: r["commit"] for r in g.get("repos", [])}

    def intern(values):
        table, out = {}, []
        for v in values:
            out.append(table.setdefault(v, len(table)))
        return _np.asarray(out, dtype=_np.int64), list(table)

    repo_id, repos = intern(f["repo"] for f in files)
    lang_id, langs = intern(f["lang"] for f in files)
    role_names = [r["id"] for r in g.get("roles", [])]
    role_id = _np.asarray([role_names.index(f["role"]) if f["role"] in role_names else -1
                           for f in files], dtype=_np.int64)
    dom_names = [d["id"] for d in g.get("domain_stages", [])]
    dom_id = _np.asarray([dom_names.index(f["domain_stage"]) if f["domain_stage"] in dom_names
                          else -1 for f in files], dtype=_np.int64)
    status_names = list(g.get("canonical_statuses", []))
    status_id = _np.asarray([status_names.index(f["canonical_status"])
                             if f["canonical_status"] in status_names else -1 for f in files],
                            dtype=_np.int64)
    stage_rank = _np.asarray([STAGE_ORDER.get(f["stage"], -1) for f in files], dtype=_np.int64)
    lines = _np.asarray([int(f.get("lines") or 0) for f in files], dtype=_np.int64)
    pure = _np.asarray([bool(f.get("pure")) for f in files])
    reachable = _np.asarray([bool(f.get("reachable")) for f in files])
    dup = _np.asarray([f.get("duplicate_of") is not None for f in files])
    n_def = _np.asarray([len(f.get("defines") or []) for f in files], dtype=_np.int64)
    maxpar = _np.asarray([max([_count_params(s) for s in (f.get("signatures") or [])] or [-1])
                          for f in files], dtype=_np.int64)
    fdepth = _np.asarray([len(f["folder_hierarchy"]) - 1 for f in files], dtype=_np.int64)
    # folder prefix ids: H[i, l] = id of folder_hierarchy[:l+1], -1 padded
    L = int(fdepth.max()) + 1
    H = -_np.ones((n, L), dtype=_np.int64)
    pref: dict = {}
    for i, f in enumerate(files):
        fh = tuple(f["folder_hierarchy"])
        for l in range(len(fh)):
            H[i, l] = pref.setdefault(fh[:l + 1], len(pref))
    # name words (no digits), file x word pairs
    wtable: dict = {}
    wf, ww = [], []
    for i, f in enumerate(files):
        for w in sorted(set(f.get("name_words") or [])):
            if w and not re.search(r"\d", w):
                wf.append(i)
                ww.append(wtable.setdefault(w, len(wtable)))
    words = list(wtable)
    # edges by kind
    kind_names = [k["id"] for k in g.get("edge_kinds", [])]
    E = g["edges"]
    e_src = _np.asarray([e[0] for e in E], dtype=_np.int64)
    e_dst = _np.asarray([e[1] for e in E], dtype=_np.int64)
    e_kind = _np.asarray([kind_names.index(e[2]) if e[2] in kind_names else -1 for e in E],
                         dtype=_np.int64)
    e_dupflag = _np.asarray(["duplicate" in (e[3] or "") for e in E])
    evidence = []
    for f in files:
        evidence.append("%s@%s %s:1-%d" % (f["repo"], commits.get(f["repo"], "?"), f["path"],
                                          max(1, int(f.get("lines") or 1))))
    _HOST = dict(
        n=n, repo_id=repo_id, repos=repos, lang_id=lang_id, langs=langs, role_id=role_id,
        roles=role_names, dom_id=dom_id, doms=dom_names, status_id=status_id,
        statuses=status_names, stage_rank=stage_rank, lines=lines, pure=pure,
        reachable=reachable, dup=dup, n_def=n_def, maxpar=maxpar, fdepth=fdepth, H=H,
        w_file=_np.asarray(wf, dtype=_np.int64), w_word=_np.asarray(ww, dtype=_np.int64),
        words=words, kind_names=kind_names, e_src=e_src, e_dst=e_dst, e_kind=e_kind,
        e_dupflag=e_dupflag, evidence=evidence,
        paths=[f["repo"] + "/" + f["path"] for f in files],
        dup_of=[f.get("duplicate_of") for f in files],
    )
    return _HOST


def graph_arrays(ctx, xp) -> dict:
    """Host graph -> arrays on xp (cached per backend). ctx may carry 'graph' (raw dict)."""
    raw = ctx.get("graph") if isinstance(ctx, dict) else None
    if isinstance(raw, dict) and "files" in raw and "edges" in raw:
        key = (xp.__name__, id(raw))
        if key not in _DEV:
            host = _host_graph(raw)
            _DEV[key] = _to_dev(host, xp)
        return _DEV[key]
    key = (xp.__name__, "default")
    if key not in _DEV:
        _DEV[key] = _to_dev(_host_graph(None, _graph_path(ctx)), xp)
    return _DEV[key]


def _to_dev(host: dict, xp) -> dict:
    out = {}
    for k, v in host.items():
        out[k] = xp.asarray(v) if isinstance(v, _np.ndarray) else v
    out["_edgesets"] = {}
    return out


def edge_set(G: dict, block: str, xp):
    """Unique (src, dst) pairs of the block's edge kinds, self loops dropped."""
    if block in G["_edgesets"]:
        return G["_edgesets"][block]
    ids = [G["kind_names"].index(k) for k in BLOCK_EDGES[block] if k in G["kind_names"]]
    m = xp.zeros(G["e_kind"].shape, dtype=bool)
    for i in ids:
        m |= G["e_kind"] == i
    m &= G["e_src"] != G["e_dst"]
    n = G["n"]
    key = xp.unique(G["e_src"][m] * n + G["e_dst"][m])
    src, dst = key // n, key % n
    dupflag_key = G["e_src"][m & G["e_dupflag"]] * n + G["e_dst"][m & G["e_dupflag"]]
    G["_edgesets"][block] = (src, dst, dupflag_key)
    return G["_edgesets"][block]


# -------------------------------------------------------------- small helpers
def py(x):
    """xp scalar -> python number (rounded floats)."""
    if hasattr(x, "item"):
        x = x.item()
    if isinstance(x, float):
        if math.isnan(x):
            return None
        return round(x, 6)
    return x


def scatter_max(idx, val, n, xp):
    """out[i] = max(val[idx == i]) (0 where absent), deterministic on any backend."""
    out = xp.zeros(n, dtype=val.dtype)
    order = xp.lexsort(xp.stack([-val, idx]))
    ii, vv = idx[order], val[order]
    first = xp.ones(ii.shape, dtype=bool)
    first[1:] = ii[1:] != ii[:-1]
    out[ii[first]] = vv[first]
    return out


def raw(x):
    """xp scalar -> python float/int, NOT rounded (experiment values)."""
    if hasattr(x, "item"):
        x = x.item()
    return float(x) if isinstance(x, float) else x


def degrees(src, dst, n, xp):
    return xp.bincount(src, minlength=n), xp.bincount(dst, minlength=n)


def rank_top(score, mask, v, xp):
    """Indices of the top-v files by score desc, file id asc, within mask."""
    idx = xp.nonzero(mask)[0]
    if idx.size == 0:
        return []
    s = score[idx].astype(xp.float64)
    order = xp.lexsort(xp.stack([idx.astype(xp.float64), -s]))
    return [int(i) for i in idx[order[:v]].tolist()]


def q_cut(values, q, xp):
    """Lower empirical quantile: sorted(values)[floor(q*(m-1))]."""
    if values.size == 0:
        return None
    s = xp.sort(values.astype(xp.float64))
    return py(s[int(math.floor(q * (int(s.size) - 1)))])


def bfs(src, dst, n, seeds_mask, hops, xp):
    """Frontier BFS following src->dst; returns (reached mask excl. seeds, new per hop)."""
    reached = seeds_mask.copy()
    frontier = seeds_mask.copy()
    per_hop = []
    for _ in range(hops):
        nxt = xp.zeros(n, dtype=bool)
        nxt[dst[frontier[src]]] = True
        nxt &= ~reached
        per_hop.append(int(nxt.sum()))
        reached |= nxt
        frontier = nxt
    return reached & ~seeds_mask, per_hop


def trim_to_cycles(src, dst, n, xp):
    """Repeatedly drop nodes with zero in- or out-degree; survivors may lie on cycles."""
    alive = xp.ones(n, dtype=bool)
    while True:
        m = alive[src] & alive[dst]
        o = xp.bincount(src[m], minlength=n)
        i = xp.bincount(dst[m], minlength=n)
        new = alive & (o > 0) & (i > 0)
        if int(new.sum()) == int(alive.sum()):
            return new
        alive = new


def on_cycle_within(src, dst, n, cand, L, xp, chunk=512):
    """Bool mask: candidate file returns to itself in <= L steps (batched BFS)."""
    res = xp.zeros(n, dtype=bool)
    cidx = xp.nonzero(cand)[0]
    for s in range(0, int(cidx.size), chunk):
        c = cidx[s:s + chunk]
        B = int(c.size)
        ar = xp.arange(B)
        R = xp.zeros((B, n), dtype=bool)
        Fr = xp.zeros((B, n), dtype=bool)
        Fr[ar, c] = True
        for _ in range(L):
            b, e = xp.nonzero(Fr[:, src])
            N = xp.zeros((B, n), dtype=bool)
            N[b, dst[e]] = True
            N &= ~R
            R |= N
            Fr = N
        res[c[R[ar, c]]] = True
    return res


def weak_components(src, dst, n, xp):
    """Min-label propagation on the undirected graph; returns label per file."""
    lab = xp.arange(n)
    a = xp.concatenate([src, dst])
    b = xp.concatenate([dst, src])
    while True:
        cand = xp.full(n, n, dtype=lab.dtype)
        # scatter-min via sort: for each target b keep min lab[a]
        vals = lab[a]
        order = xp.lexsort(xp.stack([vals, b]))
        bs, vs = b[order], vals[order]
        first = xp.ones(bs.shape, dtype=bool)
        first[1:] = bs[1:] != bs[:-1]
        cand[bs[first]] = vs[first]
        new = xp.minimum(lab, cand)
        new = new[new]  # pointer jumping
        if bool((new == lab).all()):
            return lab
        lab = new


def gini(x, xp):
    x = xp.sort(x.astype(xp.float64))
    m = int(x.size)
    if m == 0 or float(x.sum()) == 0.0:
        return 0.0
    i = xp.arange(1, m + 1, dtype=xp.float64)
    return raw(2.0 * (i * x).sum() / (m * x.sum()) - (m + 1.0) / m)


# ------------------------------------------------------------------- picture
def picture(bars, hi, named, src, dst, k, xp, labels=None):
    """FURNACE v1 primitives in a 100x100 box (y down), palette colour names.

    Top: bars of the measured distribution (log height, highlighted bars cyan).
    Bottom: molecule of the named files (first = cyan) with the block's edges among
    them, at most v bonds; start angle seeded by Z (golden angle).
    """
    prim = []
    bars = [float(b) for b in bars][:16]
    if bars:
        top = max(max(bars), 1.0)
        w = 92.0 / len(bars)
        for i, b in enumerate(bars):
            h = 0.0 if b <= 0 else 3.0 + 39.0 * math.log1p(b) / math.log1p(top)
            if h > 0:
                prim.append({"t": "rect", "x": round(4 + i * w, 3), "y": round(46 - h, 3),
                             "w": round(max(w - 1, 0.5), 3), "h": round(h, 3),
                             "c": "cyan" if i in hi else "blue"})
        prim.append({"t": "line", "x1": 4, "y1": 46.5, "x2": 96, "y2": 46.5, "c": "line", "w": 0.5})
    if labels:
        prim.append({"t": "text", "x": 4, "y": 53, "s": str(labels)[:40], "c": "grey", "h": 4})
    m = len(named)
    pos = {}
    for j, fid in enumerate(named):
        ang = (k * 2.399963 + j * 2 * math.pi / max(m, 1)) % (2 * math.pi)
        r = 0 if m == 1 else 18
        pos[fid] = (round(50 + r * math.cos(ang), 3), round(76 + r * math.sin(ang), 3))
    if m > 1:
        nn = xp.asarray(named)
        sel = xp.nonzero(xp.isin(src, nn) & xp.isin(dst, nn))[0][:m]  # at most v bonds
        for e in sel.tolist():
            a, b = int(src[e]), int(dst[e])
            prim.append({"t": "line", "x1": pos[a][0], "y1": pos[a][1], "x2": pos[b][0],
                         "y2": pos[b][1], "c": "grey", "w": 0.6})
    for j, fid in enumerate(named):
        prim.append({"t": "circle", "x": pos[fid][0], "y": pos[fid][1],
                     "r": 4 if j == 0 else 2.5, "c": "cyan" if j == 0 else "white"})
    return prim


# ------------------------------------------------------------------ families
def _hist(deg, xp, top=9):
    """Counts of files with degree 1..top-1 and >= top."""
    c = xp.bincount(xp.minimum(deg, top), minlength=top + 1)
    return [int(x) for x in c[1:top + 1].tolist()]


def fam_fanout(G, P, xp, rev=False):
    src, dst, _ = edge_set(G, P["edge_block"], xp)
    n, d = G["n"], P["d"]
    out, inn = degrees(src, dst, n, xp)
    deg = inn if rev else out
    val = int((deg >= d).sum())
    named = rank_top(deg, deg > 0, P["v"], xp)
    word = "in" if rev else "out"
    return dict(
        measure="files with %s-degree >= %d over %s" % (word, d, BLOCK_TITLE[P["edge_block"]]),
        value=val, score=deg[deg > 0],
        detail={"max_%s_degree" % word: py(deg.max()), "files_with_edges": int((deg > 0).sum())},
        named=named, bars=_hist(deg, xp), hi=list(range(d - 1, 9)),
        labels="%s-degree 1..9+" % word)


def fam_reach(G, P, xp):
    src, dst, _ = edge_set(G, P["edge_block"], xp)
    n, d = G["n"], P["d"]
    out, _i = degrees(src, dst, n, xp)
    k = min(P["k"], int((out > 0).sum()))
    seeds = rank_top(out, out > 0, k, xp)
    smask = xp.zeros(n, dtype=bool)
    if seeds:
        smask[xp.asarray(seeds)] = True
    reached, per_hop = bfs(src, dst, n, smask, d, xp)
    return dict(
        measure="files reached within %d hops from the top k=%d files by out-degree (%s)"
                % (d, k, BLOCK_TITLE[P["edge_block"]]),
        value=int(reached.sum()), score=out[out > 0],
        detail={"k_seeds": k, "per_hop": per_hop}, named=seeds[:P["v"]], bars=per_hop,
        hi=[len(per_hop) - 1], labels="new files per hop 1..%d" % d)


def fam_impact(G, P, xp):
    src, dst, _ = edge_set(G, P["edge_block"], xp)
    n, d = G["n"], P["d"]
    _o, inn = degrees(src, dst, n, xp)
    r = max(0, d - 4)                      # hub rank: period 4 -> top hub, 5 -> 2nd, ...
    ranked = rank_top(inn, inn > 0, r + 1, xp)
    hub = ranked[r:r + 1]
    hmask = xp.zeros(n, dtype=bool)
    if hub:
        hmask[hub[0]] = True
    reached, per_hop = bfs(dst, src, n, hmask, d, xp)  # reverse direction
    named = hub + rank_top(inn, reached, P["v"] - 1, xp) if P["v"] > 1 else hub
    return dict(
        measure="files depending on the rank-%d in-degree hub within %d hops (%s)"
                % (r + 1, d, BLOCK_TITLE[P["edge_block"]]),
        value=int(reached.sum()), score=inn[inn > 0],
        detail={"hub": G["paths"][hub[0]] if hub else None, "hub_rank": r + 1,
                "hub_in_degree": py(inn[hub[0]]) if hub else 0, "per_hop": per_hop},
        named=named, bars=per_hop, hi=[0], labels="dependents per hop 1..%d" % d)


def fam_components(G, P, xp):
    src, dst, _ = edge_set(G, P["edge_block"], xp)
    n, d = G["n"], P["d"]
    lab = weak_components(src, dst, n, xp)
    sizes = xp.bincount(lab, minlength=n)
    sizes = sizes[sizes > 0]
    ss = xp.sort(sizes)[::-1]
    val = int((sizes >= d + 1).sum())
    big = int(xp.argmax(xp.bincount(lab, minlength=n)))
    out, inn = degrees(src, dst, n, xp)
    named = rank_top(out + inn, lab == big, P["v"], xp)
    return dict(
        measure="weak components of size >= %d (%s)" % (d + 1, BLOCK_TITLE[P["edge_block"]]),
        value=val, score=sizes[sizes > 1],
        detail={"largest": py(ss[0]), "components_size_ge2": int((sizes >= 2).sum())},
        named=named, bars=[int(x) for x in ss[:12].tolist()], hi=[0],
        labels="largest 12 component sizes")


def fam_cycles(G, P, xp):
    src, dst, _ = edge_set(G, P["edge_block"], xp)
    n, d = G["n"], P["d"]
    L = max(2, d - 2)                      # period 4 -> 2-cycles ... period 7 -> length <= 5
    cand = trim_to_cycles(src, dst, n, xp)
    oc = on_cycle_within(src, dst, n, cand, L, xp)
    key = src * n + dst
    recip = int(xp.isin(dst * n + src, key).sum()) // 2
    out, inn = degrees(src, dst, n, xp)
    named = rank_top(out + inn, oc, P["v"], xp)
    per_len = []
    for l in range(2, L + 1):
        per_len.append(int(on_cycle_within(src, dst, n, oc, l, xp).sum()) if int(oc.sum()) else 0)
    return dict(
        measure="files on a directed cycle of length <= %d (%s)" % (L, BLOCK_TITLE[P["edge_block"]]),
        value=int(oc.sum()), score=(out + inn)[oc],
        detail={"reciprocal_pairs": recip, "cycle_core": int(cand.sum())},
        named=named, bars=per_len, hi=[len(per_len) - 1], labels="on cycle len<=2..%d" % L)


def fam_crossrepo(G, P, xp):
    """Boundary crossing: endpoints differ within the first (d-2) folder_hierarchy levels.

    Level 1 is the repository, so period 3 (if used) = repository crossing; period 4 =
    repository or top folder, ... period 7 = any of the first 5 levels.
    """
    src, dst, _ = edge_set(G, P["edge_block"], xp)
    n, d = G["n"], P["d"]
    lv = max(1, d - 2)
    H = G["H"]
    Hs, Hd = H[src][:, :lv], H[dst][:, :lv]
    cross = (Hs != Hd).any(axis=1)
    m = int(src.size)
    repo_cross = G["repo_id"][src] != G["repo_id"][dst]
    per_level = [int((H[src][:, :l] != H[dst][:, :l]).any(axis=1).sum()) if m else 0
                 for l in range(1, H.shape[1] + 1)]
    cdeg = xp.bincount(src[cross], minlength=n) + xp.bincount(dst[cross], minlength=n)
    named = rank_top(cdeg, cdeg > 0, P["v"], xp)
    return dict(
        measure="share of %s crossing a boundary in the first %d folder levels (level 1 = repo)"
                % (BLOCK_TITLE[P["edge_block"]], lv),
        value=raw(cross.sum() / m) if m else 0.0, score=cdeg[cdeg > 0],
        detail={"edges": m, "crossing": int(cross.sum()), "repo_crossing": int(repo_cross.sum())},
        named=named, bars=per_level, hi=[lv - 1], labels="edges crossing within levels 1..9")


def fam_folderdist(G, P, xp):
    src, dst, _ = edge_set(G, P["edge_block"], xp)
    d = P["d"]
    H = G["H"]
    eq = (H[src] == H[dst]) & (H[src] >= 0)
    common = xp.cumprod(eq.astype(xp.int64), axis=1).sum(axis=1)
    la = G["fdepth"][src] + 1
    lb = G["fdepth"][dst] + 1
    dist = la + lb - 2 * common
    m = int(src.size)
    val = raw((dist <= d).sum() / m) if m else 0.0
    far = scatter_max(src, dist, G["n"], xp) if m else xp.zeros(G["n"], dtype=xp.int64)
    named = rank_top(far, far > 0, P["v"], xp)
    return dict(
        measure="share of %s whose endpoints are <= %d folder steps apart"
                % (BLOCK_TITLE[P["edge_block"]], d),
        value=val, score=dist,
        detail={"edges": m, "max_distance": py(dist.max()) if m else 0},
        named=named, bars=[int(x) for x in xp.bincount(dist, minlength=12)[:12].tolist()],
        hi=list(range(0, d + 1)), labels="folder distance 0..11")


def _role_index(P):
    return P["d"] - 1


def fam_rolecohesion(G, P, xp):
    src, dst, _ = edge_set(G, P["edge_block"], xp)
    r = _role_index(P)
    R = G["roles"][r]
    fr = G["role_id"][src] == r
    same = fr & (G["role_id"][dst] == r)
    m = int(fr.sum())
    out = xp.bincount(src[fr], minlength=G["n"])
    named = rank_top(out, out > 0, P["v"], xp)
    dst_roles = xp.bincount(G["role_id"][dst[fr]] + 1, minlength=len(G["roles"]) + 1)[1:]
    return dict(
        measure="share of %s from role '%s' files that stay inside the role"
                % (BLOCK_TITLE[P["edge_block"]], R),
        value=raw(same.sum() / m) if m else 0.0, score=out[out > 0],
        detail={"role": R, "edges_from_role": m, "inside": int(same.sum())},
        named=named, bars=[int(x) for x in dst_roles.tolist()], hi=[r],
        labels="target role of edges (12 roles)")


def fam_domaincross(G, P, xp):
    src, dst, _ = edge_set(G, P["edge_block"], xp)
    di = P["d"] - 1
    D = G["doms"][di]
    fr = G["dom_id"][src] == di
    cross = fr & (G["dom_id"][dst] != di)
    deg = xp.bincount(src[cross], minlength=G["n"])
    named = rank_top(deg, deg > 0, P["v"], xp)
    tgt = xp.bincount(G["dom_id"][dst[fr]] + 1, minlength=len(G["doms"]) + 1)[1:]
    return dict(
        measure="%s leaving domain stage '%s' for another domain stage"
                % (BLOCK_TITLE[P["edge_block"]], D),
        value=int(cross.sum()), score=deg[deg > 0],
        detail={"domain_stage": D, "edges_from_stage": int(fr.sum())},
        named=named, bars=[int(x) for x in tgt.tolist()], hi=[di],
        labels="target domain stage (8)")


def fam_duplication(G, P, xp):
    src, dst, dupkey = edge_set(G, P["edge_block"], xp)
    r = _role_index(P)
    R = G["roles"][r]
    inrole = G["role_id"] == r
    dups = inrole & G["dup"]
    m = int(inrole.sum())
    named = rank_top(G["lines"], dups, P["v"], xp)
    per_role = [int(x) for x in xp.bincount(G["role_id"][G["dup"]], minlength=len(G["roles"])).tolist()]
    return dict(
        measure="share of role '%s' files marked duplicate_of another file" % R,
        value=raw(dups.sum() / m) if m else 0.0, score=G["lines"][dups],
        detail={"role": R, "files_in_role": m, "duplicates": int(dups.sum()),
                "duplicate_flagged_edges": int(xp.unique(dupkey).size)},
        named=named, bars=per_role, hi=[r], labels="duplicates per role (12)")


def fam_sizegini(G, P, xp):
    src, dst, _ = edge_set(G, P["edge_block"], xp)
    t = max(1, P["d"] - 3)
    out, inn = degrees(src, dst, G["n"], xp)
    m = (out + inn) >= t
    x = G["lines"][m]
    named = rank_top(G["lines"], m, P["v"], xp)
    bins = xp.bincount(xp.minimum(xp.floor(xp.log2(xp.maximum(x, 1))).astype(xp.int64), 15),
                       minlength=16) if int(x.size) else xp.zeros(16, dtype=xp.int64)
    return dict(
        measure="Gini of line counts over files with total degree >= %d (%s)"
                % (t, BLOCK_TITLE[P["edge_block"]]),
        value=gini(x, xp), score=x, detail={"files": int(m.sum()),
                                            "lines_total": py(x.sum()) if int(x.size) else 0},
        named=named, bars=[int(v) for v in bins.tolist()], hi=[], labels="files per log2(lines)")


def fam_langcross(G, P, xp):
    """Language L = (d-1)-th most common language by file count (ties: first seen)."""
    src, dst, _ = edge_set(G, P["edge_block"], xp)
    nl = len(G["langs"])
    lc = xp.bincount(G["lang_id"], minlength=nl)
    order = xp.lexsort(xp.stack([xp.arange(nl), -lc]))
    li = int(order[min(P["d"] - 2, nl - 1)])
    lang = G["langs"][li]
    fr = G["lang_id"][src] == li
    cross = fr & (G["lang_id"][dst] != li)
    m = int(fr.sum())
    cdeg = xp.bincount(src[cross], minlength=G["n"])
    named = rank_top(cdeg, cdeg > 0, P["v"], xp)
    tgt = xp.bincount(G["lang_id"][dst[fr]], minlength=nl)
    return dict(
        measure="share of %s from %s files that point to another language"
                % (BLOCK_TITLE[P["edge_block"]], lang),
        value=raw(cross.sum() / m) if m else 0.0, score=cdeg[cdeg > 0],
        detail={"language": lang, "edges_from_language": m, "crossing": int(cross.sum())},
        named=named, bars=[int(x) for x in tgt[order].tolist()],
        hi=[int(xp.nonzero(order == li)[0][0])], labels="target language (by file count)")


def fam_defdensity(G, P, xp):
    src, dst, _ = edge_set(G, P["edge_block"], xp)
    thr = 10 * 2 ** (P["d"] - 1)
    out, inn = degrees(src, dst, G["n"], xp)
    m = (G["lines"] >= thr) & ((out + inn) > 0)
    dens = G["n_def"].astype(xp.float64) * 100.0 / xp.maximum(G["lines"], 1)
    x = dens[m]
    named = rank_top(dens, m, P["v"], xp)
    med = raw(xp.median(x)) if int(x.size) else 0.0
    bins = xp.bincount(xp.minimum(x.astype(xp.int64), 15), minlength=16) if int(x.size) else []
    return dict(
        measure="median definitions per 100 lines, files >= %d lines with %s" %
                (thr, BLOCK_TITLE[P["edge_block"]]),
        value=med, score=x, detail={"files": int(m.sum())}, named=named,
        bars=[int(v) for v in bins.tolist()] if int(x.size) else [], hi=[],
        labels="defs/100 lines 0..15+")


def fam_purehubs(G, P, xp):
    src, dst, _ = edge_set(G, P["edge_block"], xp)
    _o, inn = degrees(src, dst, G["n"], xp)
    m = inn >= P["d"]
    pm = m & G["pure"]
    named = rank_top(inn, pm, P["v"], xp)
    return dict(
        measure="share of pure (no side effect) files among files with in-degree >= %d (%s)"
                % (P["d"], BLOCK_TITLE[P["edge_block"]]),
        value=raw(pm.sum() / m.sum()) if int(m.sum()) else 0.0, score=inn[pm],
        detail={"hubs": int(m.sum()), "pure_hubs": int(pm.sum())}, named=named,
        bars=[int((inn >= t).sum()) for t in range(1, 10)], hi=[P["d"] - 1],
        labels="files in-degree>=1..9")


def fam_unreach(G, P, xp):
    src, dst, _ = edge_set(G, P["edge_block"], xp)
    dep = P["d"] - 2                       # period 2 -> repo root files ... 7 -> depth >= 5
    out, inn = degrees(src, dst, G["n"], xp)
    fd = G["fdepth"]
    lvl = (fd >= dep) if P["d"] == 7 else (fd == dep)
    m = lvl & ((out + inn) > 0)
    um = m & ~G["reachable"]
    named = rank_top(G["lines"], um, P["v"], xp)
    per = [int(((fd == i) & ~G["reachable"]).sum()) for i in range(9)]
    return dict(
        measure="share of unreachable files at folder depth %s%d among files with %s"
                % (">=" if P["d"] == 7 else "", dep, BLOCK_TITLE[P["edge_block"]]),
        value=raw(um.sum() / m.sum()) if int(m.sum()) else 0.0, score=G["lines"][um],
        detail={"files": int(m.sum()), "unreachable": int(um.sum())}, named=named,
        bars=per, hi=[min(dep, 8)], labels="unreachable files per depth 0..8")


def fam_status(G, P, xp):
    src, dst, _ = edge_set(G, P["edge_block"], xp)
    m = int(src.size)
    ss, sd = G["status_id"][src], G["status_id"][dst]
    if P["d"] == 7:
        hit = ss == sd
        what = "any equal canonical status"
        si = -1
    else:
        si = (P["d"] - 2) % len(G["statuses"])
        hit = (ss == si) & (sd == si)
        what = "both '%s'" % G["statuses"][si]
    deg = xp.bincount(src[hit], minlength=G["n"]) + xp.bincount(dst[hit], minlength=G["n"])
    named = rank_top(deg, deg > 0, P["v"], xp)
    return dict(
        measure="share of %s whose endpoints have %s" % (BLOCK_TITLE[P["edge_block"]], what),
        value=raw(hit.sum() / m) if m else 0.0, score=deg[deg > 0],
        detail={"edges": m, "hits": int(hit.sum())}, named=named,
        bars=[int(x) for x in xp.bincount(ss + 1, minlength=6)[1:].tolist()],
        hi=[si] if si >= 0 else [], labels="edge source status (5)")


def fam_isolation(G, P, xp):
    src, dst, _ = edge_set(G, P["edge_block"], xp)
    r = _role_index(P)
    R = G["roles"][r]
    out, inn = degrees(src, dst, G["n"], xp)
    inrole = G["role_id"] == r
    iso = inrole & ((out + inn) == 0)
    named = rank_top(G["lines"], iso, P["v"], xp)
    per = []
    for j in range(len(G["roles"])):
        rm = G["role_id"] == j
        per.append(int((rm & ((out + inn) == 0)).sum()))
    return dict(
        measure="share of role '%s' files with no %s" % (R, BLOCK_TITLE[P["edge_block"]]),
        value=raw(iso.sum() / inrole.sum()) if int(inrole.sum()) else 0.0, score=G["lines"][iso],
        detail={"role": R, "files_in_role": int(inrole.sum()), "isolated": int(iso.sum())},
        named=named, bars=per, hi=[r], labels="isolated files per role (12)")


def fam_signatures(G, P, xp):
    i = P["f_index"]
    t = (i + 1) // 2
    lang = "JavaScript" if i % 2 == 1 else "Python"
    li = G["langs"].index(lang) if lang in G["langs"] else -1
    m = (G["lang_id"] == li) & (G["maxpar"] >= t)
    named = rank_top(G["maxpar"], m, P["v"], xp)
    mp = G["maxpar"][G["lang_id"] == li]
    bins = xp.bincount(xp.clip(mp, 0, 11), minlength=12) if int(mp.size) else []
    return dict(
        measure="%s files whose widest signature has >= %d parameters" % (lang, t),
        value=int(m.sum()), score=G["maxpar"][m],
        detail={"language": lang, "threshold": t,
                "files_with_signatures": int((mp >= 0).sum()) if int(mp.size) else 0},
        named=named, bars=[int(v) for v in bins.tolist()] if int(mp.size) else [],
        hi=list(range(t, 12)), labels="widest signature params 0..11+")


def fam_namewords(G, P, xp):
    src, dst, _ = edge_set(G, P["edge_block"], xp)
    i = P["f_index"]
    nw = len(G["words"])
    cnt = xp.bincount(G["w_word"], minlength=nw)
    order = xp.lexsort(xp.stack([xp.arange(nw), -cnt]))  # count desc, first-seen asc
    w = int(order[i - 1])
    word = G["words"][w]
    fm = xp.zeros(G["n"], dtype=bool)
    fm[G["w_file"][G["w_word"] == w]] = True
    out, inn = degrees(src, dst, G["n"], xp)
    named = rank_top(out + inn, fm, P["v"], xp)
    repos = int(xp.unique(G["repo_id"][fm]).size)
    return dict(
        measure="files whose name words include the rank-%d word '%s'" % (i, word),
        value=int(fm.sum()), score=(out + inn)[fm],
        detail={"word": word, "rank": i, "repos": repos},
        named=named, bars=[int(x) for x in cnt[order[:15]].tolist()], hi=[i - 1],
        labels="top 15 name words by files")


FAMILIES = {
    "1": ("fan-out", fam_fanout),
    "2": ("fan-in", lambda G, P, xp: fam_fanout(G, P, xp, rev=True)),
    "3": ("forward reach", fam_reach),
    "4": ("impact (reverse reach)", fam_impact),
    "5": ("weak components", fam_components),
    "6": ("short cycles", fam_cycles),
    "7": ("folder boundary crossing", fam_crossrepo),
    "8": ("folder distance", fam_folderdist),
    "9": ("role cohesion", fam_rolecohesion),
    "10": ("domain stage crossing", fam_domaincross),
    "11": ("duplication share by role", fam_duplication),
    "12": ("size inequality", fam_sizegini),
    "13": ("language crossing by language", fam_langcross),
    "14": ("definition density", fam_defdensity),
    "15": ("purity of hubs", fam_purehubs),
    "16": ("unreachable by folder depth", fam_unreach),
    "17": ("canonical status pairing", fam_status),
    "18": ("isolation by role", fam_isolation),
    "L": ("signature width", fam_signatures),
    "A": ("name vocabulary", fam_namewords),
}


def run_element(z: int, ctx, xp) -> dict:
    """Primary (electron) computation for element Z."""
    if xp is None:
        xp = _np
    P = element_params(z, ctx if isinstance(ctx, dict) else {})
    G = graph_arrays(ctx if isinstance(ctx, dict) else {}, xp)
    title, fn = FAMILIES[P["family"]]
    r = fn(G, P, xp)
    src, dst, _ = edge_set(G, P["edge_block"], xp)
    named = [int(i) for i in r["named"]][:P["v"]]
    detail = dict(r["detail"])
    detail["q_cut"] = q_cut(r["score"], P["q"], xp) if int(r["score"].size) else None
    value = r["value"]
    if hasattr(value, "item"):
        value = value.item()
    return {
        "Z": z,
        "value": value,
        "detail": detail,
        "family": P["family"],
        "family_title": title,
        "measure": r["measure"],
        "measures": "%s %s: %s" % (P["symbol"] or ("Z=%d" % z), title, r["measure"]),
        "params": {k: P[k] for k in ("d", "v", "q", "k", "edge_block", "f_index")},
        "element": {k: P[k] for k in ("symbol", "name", "group", "period", "block",
                                      "electronegativity", "valence")},
        "files": [G["paths"][i] for i in named],
        "evidence": [G["evidence"][i] for i in named],
        "picture": picture(r["bars"], set(r["hi"]), named, src, dst, z, xp, r.get("labels")),
    }
