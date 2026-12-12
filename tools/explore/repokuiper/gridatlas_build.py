"""Generate a GridAtlas-only work view and matching machine-readable metadata."""
import json
from collections import Counter, defaultdict
from pathlib import Path
import re
from urllib.parse import quote

CORE = "gridatlas"
HERE = Path(__file__).resolve().parent
PAGE = "gridatlas-build"
RUNTIME = {"import", "dynamic-import", "require", "script-src", "stylesheet",
           "python-relative", "sys-path", "modulepreload", "url-import-meta"}


def derive(graph, kuiper, contract):
    if graph["cut"] != kuiper["cut"]:
        raise ValueError("The estate and repository cuts differ")
    meta = {r["repo"]: r for r in graph["repos"] if r.get("visibility", "public") == "public"}
    if meta[CORE]["commit"] != kuiper["commit"]:
        raise ValueError("GridAtlas commit differs across inputs")
    files = {f["id"]: f for f in graph["files"] if f["repo"] in meta}
    paths = [""]
    for name, parent, _ in kuiper["folders"][1:]:
        paths.append("/".join(filter(None, (paths[parent], name))))
    keys = {"/".join(filter(None, (paths[f[1]], f[0]))): f[2] for f in kuiper["files"]}
    core = {f["path"]: f for f in files.values() if f["repo"] == CORE}
    if set(core) != set(keys):
        raise ValueError("GridAtlas file sets differ")
    lanes = contract["lanes"]
    if any(not re.fullmatch(r"[a-z][a-z0-9-]*", lane["id"]) for lane in lanes):
        raise ValueError("Invalid lane ID")
    if len({s["id"] for s in lanes}) != len(lanes):
        raise ValueError("Duplicate lane IDs")
    counts = Counter()
    peers = defaultdict(list)
    internal = []
    for a, b, kind, *_ in graph["edges"]:
        if a not in files or b not in files:
            continue
        src, dst = files[a], files[b]
        ra, rb = src["repo"], dst["repo"]
        if CORE not in (ra, rb):
            continue
        if ra == rb:
            internal.append([src["path"], dst["path"], kind])
        else:
            peer, direction = (rb, "outbound") if ra == CORE else (ra, "inbound")
            counts[direction] += 1
            peers[peer].append([direction, kind, src["path"], dst["path"]])
    if len(internal) != kuiper["counts"]["edges_inside"] or counts["outbound"] != kuiper["counts"]["edges_out"] or counts["inbound"] != kuiper["counts"]["edges_in"]:
        raise ValueError("Edge inventory does not reconcile with Repository Kuiper")
    return {
        "schema": "gridatlas-build-kuiper-v1", "index_cut": graph["cut"],
        "index_commit": kuiper["commit"],
        "contract": {**contract, "lanes": [{**lane, "indexed_refs": [
            {"path": p, "key": keys.get(p), "source": f"https://github.com/Ventusltd/gridatlas/blob/{kuiper['commit']}/{quote(p)}"
             if p in keys else None} for p in lane["files"]]} for lane in lanes]},
        "core": [{"path": p, "key": keys[p], "role": f["role"]} for p, f in sorted(core.items())],
        "internal": sorted(internal), "cross_counts": dict(counts),
        "rim": [{"repo": r, "commit": meta[r]["commit"], "edges": sorted(es)}
                for r, es in sorted(peers.items())],
        "import_kinds": sorted(RUNTIME),
        "coverage": "Indexed direct references only. Imports, app links and comments are not equivalent; dynamic and third-party relationships may be absent.",
    }


def write(out, graph, kuiper):
    contract = json.loads((HERE / "gridatlas-work.json").read_text(encoding="utf8"))
    data = derive(graph, kuiper, contract)
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    out = Path(out)
    (out / (PAGE + ".json")).write_text(raw + "\n", encoding="utf8")
    template = (HERE / (PAGE + ".html")).read_text(encoding="utf8")
    (out / (PAGE + ".html")).write_text(template.replace("__BUILD_DATA__", raw.replace("<", "\\u003c")), encoding="utf8")
    for lane in data["contract"]["lanes"]:
        refs = "\n".join(f"- {r['path']} | " + (f"ordinal {r['key']} | {r['source']}" if r['source']
                          else "not indexed in this cut; resolve at the pinned work revision")
                         for r in lane["indexed_refs"])
        (out / f"{PAGE}-{lane['id']}.txt").write_text(
            f"{contract['build_id']} / {lane['id']}\n\nGoal: {contract['goal']}\n"
            f"Lane: {lane['scope']}\nReuse: {lane['reuse']}\nChange boundary: {lane['boundary']}\n"
            f"Expected proof: {lane['proof']}\nNext: {lane['next']}\nHandover: {contract['handover']}\n"
            f"Indexed references ({kuiper['commit']}; not candidate pins):\n{refs}\n", encoding="utf8")
