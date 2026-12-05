#!/usr/bin/env python3
"""clean/families.py: near-copy proposals (clean-proposals-v1) built from identity/genome.py verdicts.

Minimal, conservative version (GENOTYPE-17, 2026-12-05). It covers only exact and near-exact groups:
- Edges: identity.json near-copy-of verdicts with line Jaccard >= MIN_SIM (0.9). copy-of edges are also
  used, but build.py already keeps one file per blob, so there are 0 of them today.
- Groups are the connected components of those edges.
- Canonical file (the one that stays), by the coordinator's rule: reachable, then newest (the largest
  20YYMMDD stamp in the path, using build.py's STAMP), then core repo (build.py CORE_REPOS), then the longest
  (most lines), then the smallest key.
- Every other member gets `near-copy-of <canonical key>`. Its similarity is its own line Jaccard to the
  canonical, recomputed here. A member whose Jaccard to the canonical is below MIN_SIM gets no proposal,
  so it stays. The members get no keep record either (uncertain = leave alone).
- confidence = similarity, capped at 0.99. 1.0 is reserved for byte-identical files.
Never deletes anything. Output: /tmp/vk/clean/families.json and /tmp/vk/clean/proposals/families.json.
Not done yet: renamed/v2/final/backup name families below 0.9 similarity (see identity/README.md handoff).
"""
import argparse
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "identity"))
from genome import norm_lines  # noqa: E402

MIN_SIM = 0.9
STAMP = re.compile(r"(?<!\d)(20\d{6}(?:T?\d{4,6}Z?)?)(?!\d)")  # build.py STAMP
CORE_REPOS = {"gridatlas", "ventus-grid-engine", "globalgrid2050", "satnav",
              "solar-electrical-topology-analysis-engine-text-based", "pipelinenews"}


def canon_order(f, key):
    stamp = max(STAMP.findall(f["path"]) or [""])
    return (0 if f["reachable"] else 1, _neg(stamp), 0 if f["repo"] in CORE_REPOS else 1, -f["lines"], key)


def _neg(s):
    return tuple(-ord(c) for c in s) + (1,)  # larger stamp sorts first; "" sorts last


def build(identity_path, graph_path, src):
    with open(identity_path) as fh:
        ident = json.load(fh)
    with open(graph_path) as fh:
        graph = json.load(fh)
    fid = {f["id"]: f for f in graph["files"]}
    files = ident["files"]
    parent = {}

    def find(x):
        while parent.get(x, x) != x:
            x = parent[x]
        return x

    for k, v in files.items():
        vd = v["verdict"]
        if vd["verdict"] in ("copy-of", "near-copy-of") and (vd["similarity"] or 0) >= MIN_SIM:
            a, b = find(v["id"]), find(vd["of_file"])
            if a != b:
                parent[max(a, b)] = min(a, b)
    groups = collections.defaultdict(list)
    for i in {x for x in parent} | set(parent.values()):
        groups[find(i)].append(i)
    proposals, checked = [], []
    for members in groups.values():
        members = sorted(set(members))
        key = {i: files[str(i)]["keys"]["key"] for i in members}
        canon = min(members, key=lambda i: canon_order(fid[i], key[i]))
        cl = norm_lines(os.path.join(src, fid[canon]["repo"], fid[canon]["path"]))
        for i in members:
            if i == canon:
                continue
            ml = norm_lines(os.path.join(src, fid[i]["repo"], fid[i]["path"]))
            sim = round(len(ml & cl) / len(ml | cl), 4) if (ml | cl) else 0.0
            if files[str(i)]["keys"]["sha256"] == files[str(canon)]["keys"]["sha256"]:
                sim = 1.0
            if sim < MIN_SIM:
                continue
            proposals.append({
                "file_id": i, "key": key[i], "category": f"near-copy-of {key[canon]}",
                "reason": f"{round(sim * 100)}% of its lines are the same as {fid[canon]['path']} "
                          f"({fid[canon]['repo']}), which stays.",
                "evidence": [f"line-jaccard {sim} to {key[canon]}",
                             f"sha256 {files[str(i)]['keys']['sha256']}",
                             f"target sha256 {files[str(canon)]['keys']['sha256']}",
                             f"group of {len(members)} (identity.json near-copy edges >= {MIN_SIM})",
                             "canonical rule: reachable, newest stamp, core repo, most lines"],
                "confidence": 1.0 if sim == 1.0 else min(0.99, sim),
                "proposer": "families.py", "similarity": sim, "target_file_id": canon,
            })
        checked.append((len(members), canon))
    proposals.sort(key=lambda r: r["file_id"])
    return {"schema": "clean-proposals-v1", "proposer": "families.py", "graph_cut": graph["cut"],
            "rules": {"min_similarity": MIN_SIM, "source": identity_path},
            "counts": {"groups": len(groups), "proposals": len(proposals)},
            "proposals": proposals}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--identity", default="/tmp/vk/7/identity-files.json")
    ap.add_argument("--graph", default="/tmp/site7/explore-code/build_graph.json")
    ap.add_argument("--src", default="/home/claude/src")
    ap.add_argument("--out", default="/tmp/vk/clean")
    a = ap.parse_args(argv)
    res = build(a.identity, a.graph, a.src)
    os.makedirs(os.path.join(a.out, "proposals"), exist_ok=True)
    for p in (os.path.join(a.out, "families.json"), os.path.join(a.out, "proposals", "families.json")):
        with open(p, "w") as fh:
            json.dump(res, fh, indent=1, sort_keys=True)
    print(json.dumps(res["counts"]))


if __name__ == "__main__":
    main()
