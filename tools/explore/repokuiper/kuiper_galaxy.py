"""kuiper_galaxy: the estate galaxy for kuiper/index.html (K4 build hook, contract v1 section 2).

    build(ctx) -> {"index.galaxy.json": {...}}

Everything comes from the build cut in ctx (the explore-build-graph-v1 dict and the per-repo data build.py made):
no network, no other source, no code text (photon rule), no stored positions (placement law).

  communities  repositories that link to each other, found by greedy modularity (Clauset-Newman-Moore) on the
               count of resolved cross-repository edges; ties broken by name, so the same cut gives the same groups.
               A group is named after its hub (the member with the most cross-repository edges). Repositories with
               no cross-repository edge share one group, "standalone".
  arcs         one per linked pair of repositories: [a, b, edges a->b, edges b->a, commonest kind, example key]
               where the example key names one real edge as "<repo>/<path> -> <repo>/<path>".
  tour         5-8 stops, each a plain sentence plus the key that backs it (Kuiper's first law).

cluster_index(index, galaxy) is for build.py (K1): it turns the communities into the index page's folders, so the
core engine places each group by the ordinal of its name and each repository by the ordinal of its own name inside
it, with the same law as every other Kuiper. Without it the index stays one flat disc and the galaxy still works.
"""
from __future__ import annotations

import hashlib
from collections import Counter, defaultdict

SCHEMA = "repokuiper-galaxy-v1"
RULES = ("galaxy-communities-v1: greedy modularity (Clauset-Newman-Moore) on resolved cross-repository edge counts "
         "(all edge kinds, both directions summed), merge while modularity rises, ties by name; hub = member with the "
         "most cross-repository edges; repositories with none share the group 'standalone'")
STANDALONE = "standalone"


def ordinal(s: str) -> int:
    return int(hashlib.sha256(s.encode("utf-8")).hexdigest()[:8], 16)


def _pair_weights(graph, repos):
    """{(a, b): n} undirected, a < b, plus directed counts, kinds and one example edge per direction."""
    by_id = {f["id"]: f for f in graph.get("files", [])}
    und, dirc, kinds, ex = Counter(), Counter(), defaultdict(Counter), {}
    for e in graph.get("edges", []):
        fa, fb = by_id.get(e[0]), by_id.get(e[1])
        if not fa or not fb:
            continue
        ra, rb = fa["repo"], fb["repo"]
        if ra == rb or ra not in repos or rb not in repos:
            continue
        p = (ra, rb) if ra < rb else (rb, ra)
        und[p] += 1
        dirc[(ra, rb)] += 1
        kinds[p][e[2]] += 1
        k = (ra, rb)
        cand = (fa["path"], fb["path"])
        if k not in ex or cand < ex[k]:          # smallest path pair: stable across runs
            ex[k] = cand
    return und, dirc, kinds, ex


def communities(und, repos):
    """Greedy modularity merge. Returns [[label, hub, [members sorted]], ...] largest first, standalone last."""
    deg = Counter()
    for (a, b), n in und.items():
        deg[a] += n
        deg[b] += n
    linked = sorted(r for r in repos if deg[r])
    m = float(sum(und.values()))
    com = {r: r for r in linked}
    members = {r: {r} for r in linked}
    while m > 0:
        tot = {c: sum(deg[x] for x in ms) for c, ms in members.items()}
        between = Counter()
        for (a, b), n in und.items():
            ca, cb = com[a], com[b]
            if ca != cb:
                between[(ca, cb) if ca < cb else (cb, ca)] += n
        best = None
        for (c1, c2) in sorted(between):
            dq = between[(c1, c2)] / m - tot[c1] * tot[c2] / (2 * m * m)
            if dq > 1e-12 and (best is None or dq > best[0] + 1e-12):
                best = (dq, c1, c2)
        if best is None:
            break
        _, c1, c2 = best
        for x in members[c2]:
            com[x] = c1
        members[c1] |= members.pop(c2)
    groups = []
    for ms in members.values():
        hub = sorted(ms, key=lambda r: (-deg[r], r))[0]
        groups.append([hub, hub, sorted(ms)])
    groups.sort(key=lambda g: (-len(g[2]), g[1]))
    alone = sorted(r for r in repos if not deg[r])
    if alone:
        groups.append([STANDALONE, "", alone])
    return groups, deg


def _commit(graph, repo):
    for r in graph.get("repos", []):
        if r["repo"] == repo:
            return r.get("commit", "")
    return ""


def tour(graph, per_repo, groups, arcs, deg):
    """5-8 stops. Each: {kind, target, text, key}. Targets are names/paths, never indices or positions."""
    cut = graph.get("cut", "")
    nfiles = sum(d["counts"]["files"] for d in per_repo.values())
    nlines = sum(d["counts"]["lines"] for d in per_repo.values())
    nreach = sum(d["counts"]["reachable"] for d in per_repo.values())
    stops = [{
        "kind": "galaxy", "target": "", "title": "The whole estate",
        "text": f"Each star here is one public repository: {len(per_repo)} of them, {nfiles:,} files and "
                f"{nlines:,} lines. A star's place comes from the sha256 of its name, so it never moves when others change.",
        "key": f"build cut {cut}; k = sha256(repository name)[:32 bits]"}]
    linked = [g for g in groups if g[0] != STANDALONE]
    if linked:
        g = max(linked, key=lambda g: (sum(per_repo[r]["counts"]["files"] for r in g[2]), g[1]))
        inside = sum(a[2] + a[3] for a in arcs if a[0] in g[2] and a[1] in g[2])
        stops.append({
            "kind": "cluster", "target": g[0], "title": "Repositories that link gather together",
            "text": f"Repositories that link to each other sit in one group. The {g[0]} group holds {len(g[2])} "
                    f"repositories joined by {inside:,} links between them.",
            "key": f"{g[1]}@{_commit(graph, g[1])[:12]} is the hub; {RULES.split(':')[0]}"})
    big = max(per_repo, key=lambda r: (per_repo[r]["counts"]["files"], r))
    c = per_repo[big]["counts"]
    stops.append({
        "kind": "repo", "target": big, "title": f"{big}, the largest",
        "text": f"{big} is the largest repository: {c['files']:,} files and {c['lines']:,} lines, "
                f"{c['reachable']:,} of them reachable from {c['entries']:,} entry points.",
        "key": f"{big}@{per_repo[big]['commit'][:12]}"})
    if arcs:
        a = max(arcs, key=lambda a: (a[2] + a[3], a[0], a[1]))
        src, dst, n = (a[0], a[1], a[2]) if a[2] >= a[3] else (a[1], a[0], a[3])
        exk = a[5] if a[2] >= a[3] else a[6]
        stops.append({
            "kind": "arc", "target": [src, dst], "title": "The brightest arc",
            "text": f"Faint arcs join repositories whose files point at each other. The brightest runs from {src} "
                    f"to {dst}: {n:,} links, mostly of the kind '{a[4]}'.",
            "key": f"{src}@{per_repo[src]['commit'][:7]} {exk.split(' -> ')[0].split('/', 1)[1]} -> "
                   f"{dst}@{per_repo[dst]['commit'][:7]} {exk.split(' -> ')[1].split('/', 1)[1]}"})
    # a file deep inside the largest repository: the one reached from the most entry points
    d = per_repo[big]
    paths = _folder_paths(d["folders"])
    best = max(range(len(d["files"])), key=lambda i: (d["files"][i][10] or 0, -i)) if d["files"] else None
    if best is not None:
        f = d["files"][best]
        p = (paths[f[1]] + "/" if paths[f[1]] else "") + f[0]
        stops.append({
            "kind": "file", "target": [big, p], "title": "Inside a repository",
            "text": f"Zoom into a star and it opens into folders and files. {f[0]} is reached from {f[10]:,} entry "
                    f"points, more than any other file in {big}.",
            "key": f"{big}@{d['commit'][:12]} {p}:1-{f[3]}" + (f" blob {f[9]}" if f[9] else "")})
    if nfiles - nreach:
        # the repository with most unreached files, other than the largest (already a stop) when there is a choice
        pool = [r for r in per_repo if r != big and per_repo[r]["counts"]["files"] > per_repo[r]["counts"]["reachable"]]
        dim = max(pool or [big], key=lambda r: (per_repo[r]["counts"]["files"] - per_repo[r]["counts"]["reachable"], r))
        u = per_repo[dim]["counts"]["files"] - per_repo[dim]["counts"]["reachable"]
        stops.append({
            "kind": "repo", "target": dim, "title": "Dim stars",
            "text": f"Dim bodies are files that no entry point reaches: {nfiles - nreach:,} of {nfiles:,} in the estate. "
                    f"{dim} holds {u:,} of them.",
            "key": f"reachable flag in build_graph.json, cut {cut}; {dim}@{per_repo[dim]['commit'][:12]}"})
    # stop 7 (a real place) is added in the browser from Drone View's own places.json when it loads
    stops.append({
        "kind": "end", "target": "", "title": "Your turn",
        "text": "Tap any star for its card, pinch or scroll to zoom, drag to pan, back to pull out. "
                "Keys: w tour, g arcs, f find, r random star, e edges, l names, h home.",
        "key": "every card shows its key: repository@commit, path, blob and ordinal"})
    return stops[:8]


def _folder_paths(folders):
    out = []
    for name, parent, _ in folders:
        out.append("" if parent < 0 else (out[parent] + "/" + name if out[parent] else name))
    return out


def galaxy(graph, per_repo):
    repos = set(per_repo)
    und, dirc, kinds, ex = _pair_weights(graph, repos)
    groups, deg = communities(und, repos)
    arcs = []
    for (a, b) in sorted(und):
        kind = sorted(kinds[(a, b)].items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
        exa = ex.get((a, b))
        exb = ex.get((b, a))
        arcs.append([a, b, dirc[(a, b)], dirc[(b, a)], kind,
                     f"{a}/{exa[0]} -> {b}/{exa[1]}" if exa else "", f"{b}/{exb[0]} -> {a}/{exb[1]}" if exb else ""])
    return {
        "schema": SCHEMA, "cut": graph.get("cut", ""), "rules": RULES,
        "fields": {"communities": ["label", "hub", "members"],
                   "arcs": ["a", "b", "edges a->b", "edges b->a", "commonest kind", "example a->b", "example b->a"]},
        "communities": groups, "degree": {r: deg[r] for r in sorted(repos) if deg[r]},
        "arcs": arcs, "tour": tour(graph, per_repo, groups, arcs, deg),
    }


def cluster_index(index, gal):
    """For build.py: make each community a folder of the index universe (key = ordinal('group:' + label)) and put
    each repository in its group. Positions stay computed from ordinals in the browser; nothing is stored."""
    where = {}
    folders = [["", -1, 0]]
    for label, _hub, members in gal["communities"]:
        folders.append([label, 0, ordinal("group:" + label)])
        for r in members:
            where[r] = len(folders) - 1
    for f in index["files"]:
        f[1] = where.get(f[0], 0)
    index["folders"] = folders
    index["band"] = [0.08, 0.86]
    index["law"] = ("k = sha256(name)[:32 bits]; u = k/2^32; theta = frac(k*0.6180339887498949)*2pi; group k from "
                    "'group:'+label, d = R0*(0.44+0.40*sqrt(u)), R = 0.24*R0; repository d = R*(0.08+0.86*sqrt(u)); R0 = 1000")
    return index


def build(ctx):
    gal = galaxy(ctx["graph"], ctx["per_repo"])
    return {"index.galaxy.json": gal}
