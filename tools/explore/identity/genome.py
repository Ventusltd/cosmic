#!/usr/bin/env python3
"""identity/genome.py: the estate's own permanent identities and genome for every Explore Code file.

Writes /tmp/vk/7/identity.json (full, with a per-function view) and identity-files.json (files only),
keyed by build_graph file id. Every claim carries a key (Kuiper's first law: no claim without a key):
a file sha256, a git blob id, a Modular Star family number or family sha, a genome-spider function hash,
or a Vedic cluster id. Nothing is placed by narrative or model judgement.

Sources (see README.md for exact-versus-approximate):
  file keys        sha256 of bytes and git blob id (= Modular Star tablet key), commit from build_graph
  Modular Star     stars/modular-star/lib.mjs run unchanged (identity/extract.mjs) for family/element shas;
                   family numbers from stars/code/f/*.json places at the pinned commit
  Spiders genome   spiders/species/genome-spider/lib/markers.mjs run unchanged; markers recomputed over
                   the build_graph files; dead code / uncomposed matched from the committed genome.json
  Quantum Twin     star-quantum-twin concepts: shells K/L/M, P(AWAY)=M/(K+L+M), theta, twin, entanglement
  Elements         family:<n>, block:<Sym>, surface:<url> keys from elements/catalogue + its pinned register
  Vedic            fingerprints/candidates.py cluster_units() re-run in memory over out/units.parquet

Usage: python3 genome.py [--graph G] [--src S] [--out DIR] [--reuse-extract] [--lite]
Defaults work on a clean CI machine: graph $EXPLORE_GRAPH or _site/explore-code/build_graph.json, src $EXPLORE_SRC or
./clones, out $EXPLORE_WORK/7 or _work/7. Without node, acorn, a needed clone or the fingerprints parquet, it writes the
keys-only lite identity (build_lite) instead of failing.
"""
import argparse
import collections
import glob
import hashlib
import importlib.util
import json
import math
import os
import posixpath
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA = "explore-identity-v1"
SUBSTANTIAL_LINES = 5      # a shared function counts towards "family-shared" only if it spans >= 5 lines
NEAR_JACCARD = 0.8         # same threshold as Vedic fingerprints rules.json cluster.near_jaccard
COMMON_LINE_FILES = 60     # lines found in more files than this are ignored when proposing near pairs
TS_PREFIX = re.compile(r"^(\d{8,14})-(.+)$")  # genome-spider lib/classify.mjs TIMESTAMP_PREFIX
RELEASE_SEG = re.compile(r"(^|/)(releases?|archive|backup|old|site_versions|homepage_versions|nightly|\d{8,14})(/|$)")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


# ----------------------------------------------------------------------------------------- extraction
def run_extract(graph, src, out_dir, reuse):
    """Run identity/extract.mjs (estate code, unchanged) over every file. Returns {id: record}."""
    out = os.path.join(out_dir, "extract.jsonl")
    if not (reuse and os.path.exists(out)):
        stage = os.path.join(out_dir, "stage")
        shutil.rmtree(stage, ignore_errors=True)
        os.makedirs(os.path.join(stage, "node_modules", "acorn-loose"))
        ms = os.path.join(src, "stars", "modular-star")
        for name in ("lib.mjs", "functions.py"):
            shutil.copyfile(os.path.join(ms, name), os.path.join(stage, name))
        for mod in ("acorn", "acorn-walk"):
            target = next((p for p in (f"/opt/node-tools/node_modules/{mod}", f"/opt/npm-tools/node_modules/{mod}")
                           if os.path.isdir(p)), None)
            if not target:
                raise SystemExit(f"{mod} not installed; cannot run the Modular Star extractor")
            os.symlink(target, os.path.join(stage, "node_modules", mod))
        shim = os.path.join(stage, "node_modules", "acorn-loose")
        with open(os.path.join(shim, "package.json"), "w") as fh:
            fh.write('{"name":"acorn-loose","type":"module","exports":"./index.js"}')
        with open(os.path.join(shim, "index.js"), "w") as fh:
            fh.write("export function parse(){ throw new Error('acorn-loose is not installed on this machine'); }\n")
        jobs = [{"id": f["id"], "abs": os.path.join(src, f["repo"], f["path"]), "path": f["path"]} for f in graph["files"]]
        jobs_path = os.path.join(out_dir, "jobs.json")
        with open(jobs_path, "w") as fh:
            json.dump(jobs, fh)
        markers = os.path.join(src, "spiders", "species", "genome-spider", "lib", "markers.mjs")
        subprocess.run(["node", "--no-warnings", os.path.join(HERE, "extract.mjs"),
                        os.path.join(stage, "lib.mjs"), markers, jobs_path, out], check=True)
    recs = {}
    with open(out, encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            recs[r["id"]] = r
    return recs


# ----------------------------------------------------------------------------------------- Modular Star
def modular_numbers(graph, recs, src):
    """Family numbers: exact where a published place sits at the pinned commit on the same lines and name;
    matched where our reproduced family sha was calibrated to a number by such a place."""
    commit = {r["repo"]: r["commit"] for r in graph["repos"]}
    by_path = {(f["repo"], f["path"]): f["id"] for f in graph["files"]}
    fams = {}
    for path in sorted(glob.glob(os.path.join(src, "stars", "code", "f", "*.json"))):
        for k, v in load_json(path).items():
            fams[int(k)] = v
    exact = {}                                   # (file id, first, last, name) -> n
    sha2n = collections.defaultdict(set)
    n2sha = collections.defaultdict(set)
    estate_places = collections.defaultdict(set)  # n -> {(repo, path)} across the whole published record
    unmatched = 0
    for n, v in fams.items():
        for p in v["places"]:
            repo = p["repo"].split("/", 1)[1]
            estate_places[n].add((repo, p["path"]))
            fid = by_path.get((repo, p["path"]))
            if fid is None or p["commit"] != commit.get(repo):
                continue
            hits = [x for x in recs[fid].get("ms_functions") or []
                    if x["first"] == p["first"] and x["last"] == p["last"] and x["name"] == p["name"]]
            if not hits:
                unmatched += 1
                continue
            for x in hits:
                exact[(fid, x["first"], x["last"], x["name"])] = n
                sha2n[x["family_sha"]].add(n)
                n2sha[n].add(x["family_sha"])
    calib = {s: next(iter(ns)) for s, ns in sha2n.items() if len(ns) == 1}
    checks = {
        "published_families": len(fams),
        "places_at_pinned_commit_matched": len(exact),
        "places_at_pinned_commit_unmatched": unmatched,
        "family_sha_to_several_numbers": sum(1 for ns in sha2n.values() if len(ns) > 1),
        "number_to_several_family_shas": sum(1 for ss in n2sha.values() if len(ss) > 1),
        "calibrated_family_shas": len(calib),
    }
    return fams, exact, calib, estate_places, checks


# ----------------------------------------------------------------------------------------- Vedic
def vedic_clusters(fp_dir):
    spec = importlib.util.spec_from_file_location("vedic_candidates", os.path.join(fp_dir, "candidates.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, fp_dir)
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(fp_dir)
    rules = mod.load_rules(os.path.join(fp_dir, "rules.json"))
    units = mod.load_units(os.path.join(fp_dir, "out", "units.parquet"))
    is_stop = mod.stop_matcher(rules)
    kept, dropped = [], {}
    for u in units:
        if (u["n_tokens"] or 0) < rules["cluster"]["min_tokens"]:
            dropped[u["unit_id"]] = "below min_tokens"
        elif is_stop(u["name"]):
            dropped[u["unit_id"]] = "stop name"
        else:
            kept.append(u)
    kept.sort(key=lambda u: u["unit_id"])
    clusters, _stats = mod.cluster_units(kept, rules)
    unit_cluster, cluster_size, cluster_repos = {}, {}, {}
    for idx in clusters:
        ids = [kept[i]["unit_id"] for i in idx]
        cid = mod.cluster_id(ids)
        cluster_size[cid] = len(ids)
        cluster_repos[cid] = len({kept[i]["repo"] for i in idx})
        for i in ids:
            unit_cluster[i] = cid
    import pyarrow.parquet as pq
    cand = pq.read_table(os.path.join(fp_dir, "out", "candidates.parquet"),
                         columns=["cluster_id", "suggested_word", "score"]).to_pylist()
    cand = {c["cluster_id"]: c for c in cand}
    check = {"units": len(units), "clusters_reproduced": len(cluster_size),
             "candidate_clusters_published": len(cand),
             "candidate_clusters_reproduced": sum(1 for c in cand if c in cluster_size)}
    return units, unit_cluster, cluster_size, cluster_repos, cand, dropped, check


# ----------------------------------------------------------------------------------------- estate blobs
def estate_blobs(graph, src):
    """git blob id -> [(repo, path)] for every tracked file at HEAD of every graph repo (exact, from git)."""
    out = collections.defaultdict(list)
    heads = {}
    for r in sorted(x["repo"] for x in graph["repos"]):
        d = os.path.join(src, r)
        try:
            heads[r] = subprocess.run(["git", "-C", d, "rev-parse", "HEAD"], capture_output=True, text=True,
                                      check=True).stdout.strip()
            tree = subprocess.run(["git", "-C", d, "ls-tree", "-r", "-z", "HEAD"], capture_output=True,
                                  check=True).stdout
        except (subprocess.CalledProcessError, FileNotFoundError):
            continue
        for ent in tree.split(b"\0"):
            if not ent:
                continue
            meta, _, path = ent.partition(b"\t")
            parts = meta.split()
            if len(parts) == 3 and parts[1] == b"blob":
                out[parts[2].decode()].append((r, path.decode("utf-8", "surrogateescape")))
    return out, heads


# ----------------------------------------------------------------------------------------- helpers
def norm_lines(path):
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError:
        return set()
    out = set()
    for raw in data.split(b"\n"):
        s = b" ".join(raw.split())
        if len(s) >= 4:
            out.add(hashlib.blake2b(s, digest_size=8).digest())
    return out


def preference(f):
    """Deterministic 'which copy is the original' order (smaller is preferred). Documented in README."""
    p = f["path"]
    return (0 if f["reachable"] else 1,
            0 if f["canonical_status"] == "production_core" else 1,
            1 if RELEASE_SEG.search(p) else 0,
            len(p), f["repo"], p, f["id"])


def logical_group_key(path):
    d, _, base = path.rpartition("/")
    m = TS_PREFIX.match(base)
    return f"{d}::{m.group(2) if m else base}"


# ----------------------------------------------------------------------------------------- build
def build(args):
    graph = load_json(args.graph)
    files = graph["files"]
    fid = {f["id"]: f for f in files}
    commit = {r["repo"]: r["commit"] for r in graph["repos"]}
    os.makedirs(args.out, exist_ok=True)
    recs = run_extract(graph, args.src, args.out, args.reuse_extract)
    missing = [f["id"] for f in files if f["id"] not in recs]
    if missing:
        raise SystemExit(f"extract.jsonl misses {len(missing)} files")

    def key_of(f):
        r = recs[f["id"]]
        return f"{f['repo']}@{commit.get(f['repo'], '-')} {f['path']}:1-{max(1, f['lines'])} {r['blob']}"

    # --- Modular Star numbers
    fams, exact, calib, estate_places, ms_check = modular_numbers(graph, recs, args.src)

    # --- Star Quantum Twin, Elements, genome-spider records
    sqt = os.path.join(args.src, "star-quantum-twin", "data")
    atoms = load_json(os.path.join(sqt, "electron.json"))["atoms"]
    atoms_by_name = collections.defaultdict(list)
    for a in atoms:
        atoms_by_name[a["name"]].append(a)
    entangled = load_json(os.path.join(sqt, "entangled.json"))["entanglements"]
    ent_by_def = {(e["defined_in"], e["name"]): e for e in entangled}
    el = os.path.join(args.src, "elements")
    el_funcs = {int(x["key"].split(":")[1]): x for x in load_json(os.path.join(el, "catalogue", "functions.json"))}
    surfaces = sorted((x["url"] for x in load_json(os.path.join(el, "catalogue", "surfaces.json"))), key=len, reverse=True)
    reg_path = sorted(glob.glob(os.path.join(el, "inputs", "blocks-*.json")))[-1]
    blocks_by_file = collections.defaultdict(set)
    for b in load_json(reg_path)["blocks"]:
        for fl in b["files"]:
            blocks_by_file[(fl["repo"].split("/", 1)[-1], fl["path"])].add("block:" + b["symbol"])
    gs_genome = load_json(os.path.join(args.src, "spiders", "species", "genome-spider", "data", "genome.json"))
    gs_dead = {(d.get("repo", "").split("/")[-1], d.get("path")) for d in gs_genome["markers"].get("dead_code", [])}
    gs_uncomposed = {(d.get("repo", "").split("/")[-1], d.get("path")) for d in gs_genome["markers"].get("uncomposed", [])}

    # --- Vedic
    units, unit_cluster, cluster_size, cluster_repos, cand, dropped, vd_check = vedic_clusters(args.fingerprints)
    units_by_file = collections.defaultdict(list)
    for u in units:
        if commit.get(u["repo"]) == u["commit"]:
            units_by_file[(u["repo"], u["path"])].append(u)

    blobs, heads = estate_blobs(graph, args.src)
    head_mismatch = sorted(r for r, h in heads.items() if commit.get(r) != h)

    # --- exact copy groups (sha256 of bytes)
    by_sha = collections.defaultdict(list)
    for f in files:
        by_sha[recs[f["id"]]["sha256"]].append(f["id"])
    group_of, canon_of = {}, {}
    for sha, ids in by_sha.items():
        ordered = sorted(ids, key=lambda i: preference(fid[i]))
        for i in ids:
            group_of[i] = sha
            canon_of[i] = ordered[0]

    # --- near copies: line-set Jaccard over normalised lines, on canonical representatives only
    reps = sorted({canon_of[f["id"]] for f in files})
    lines = {i: norm_lines(os.path.join(args.src, fid[i]["repo"], fid[i]["path"])) for i in reps}
    inv = collections.defaultdict(list)
    for i in reps:
        for h in lines[i]:
            inv[h].append(i)
    shared = collections.Counter()
    for h, ids in inv.items():
        if 1 < len(ids) <= COMMON_LINE_FILES:
            for a in range(len(ids)):
                for b in range(a + 1, len(ids)):
                    shared[(ids[a], ids[b])] += 1
    near = collections.defaultdict(list)       # rep -> [(jaccard, other rep)]
    for (a, b), c in shared.items():
        la, lb = lines[a], lines[b]
        if not la or not lb or c < NEAR_JACCARD * min(len(la), len(lb)) * 0.5:
            continue
        inter = len(la & lb)
        jac = inter / len(la | lb)
        if jac >= NEAR_JACCARD:
            near[a].append((round(jac, 4), b))
            near[b].append((round(jac, 4), a))
    near_target = {}
    for i in reps:
        better = [(j, o) for j, o in near[i] if preference(fid[o]) < preference(fid[i])]
        if better:
            j, o = sorted(better, key=lambda t: (-t[0], preference(fid[t[1]])))[0]
            near_target[i] = (o, j)
    # a near-copy's target may itself be a near-copy: follow to the root (preference strictly decreases)
    def near_root(i):
        seen, j_min = set(), 1.0
        while i in near_target and i not in seen:
            seen.add(i)
            i, j = near_target[i]
            j_min = min(j_min, j)
        return i, j_min
    # "group" for excluding internal sharing: exact group + near-copy cluster root
    cluster_root = {}
    for f in files:
        r = canon_of[f["id"]]
        cluster_root[f["id"]] = near_root(r)[0] if r in near_target else r

    # --- function-level indexes
    fam_files = collections.defaultdict(set)    # family key -> file ids (graph)
    name_fams = collections.defaultdict(set)    # name -> {(family key, repo)}
    gs_name = collections.defaultdict(set)      # genome-spider name -> {(hash, file id)}
    const_vals = collections.defaultdict(set)
    redo = collections.defaultdict(list)
    func_rows = {}
    for f in files:
        r = recs[f["id"]]
        rows = []
        for x in r.get("ms_functions") or []:
            n = exact.get((f["id"], x["first"], x["last"], x["name"]))
            basis = "exact"
            if n is None:
                n = calib.get(x["family_sha"])
                basis = "matched" if n is not None else "unnumbered"
            fkey = f"family:{n}" if n is not None else "familysha:" + x["family_sha"][:16]
            rows.append({**x, "family": n, "family_basis": basis, "fkey": fkey})
            fam_files[fkey].add(f["id"])
            if x["name"] not in ("(anonymous)", "default"):
                name_fams[x["name"]].add((fkey, f["repo"]))
        func_rows[f["id"]] = rows
        for g in r.get("gs_functions") or []:
            gs_name[g["name"]].add((g["hash"], f["id"]))
        for c in r.get("gs_constants") or []:
            const_vals[c["name"]].add(c["value"])
        redo[(f["repo"], logical_group_key(f["path"]))].append(f["id"])

    # --- quantum shells from build_graph dependents
    def shells(f):
        K = L = M = 0
        valence, paired = set(), False
        fdir = posixpath.dirname(f["path"])
        for d in f["dependents"]:
            g = fid.get(d)
            if g is None:
                continue
            if re.search(r"(test|proof|spec)", g["path"], re.I):
                paired = True
            if g["repo"] != f["repo"]:
                M += 1
                valence.add(g["repo"])
            elif posixpath.dirname(g["path"]) == fdir:
                K += 1
            else:
                L += 1
        tot = K + L + M
        p = M / tot if tot else None
        if tot == 0:
            pole = "unbound"
        elif M == 0:
            pole = "HOME"
        elif K + L == 0:
            pole = "AWAY"
        else:
            pole = "superposed"
        return {"K": K, "L": L, "M": M, "p_away": None if p is None else round(p, 4),
                "theta": None if p is None else round(2 * math.asin(math.sqrt(p)), 4),
                "pole": pole, "valence": len(valence), "valence_repos": sorted(valence),
                "spin": "paired" if paired else "unpaired"}

    sigs = {}
    for f in files:
        m = {}
        for s in f.get("signatures") or []:
            nm = s.split("(", 1)[0].strip()
            m.setdefault(nm, s)
        sigs[f["id"]] = m

    out_files = {}
    verdicts = collections.Counter()
    for f in files:
        i = f["id"]
        r = recs[i]
        own_cluster = cluster_root[i]
        keys = {"sha256": r["sha256"], "git_blob": r["blob"], "commit": commit.get(f["repo"]), "key": key_of(f)}

        # genome-spider genome
        gsf = r.get("gs_functions")
        dup_agree, dup_disagree = [], []
        for g in gsf or []:
            others = {(h, o) for h, o in gs_name[g["name"]] if o != i and cluster_root[o] != own_cluster}
            if not others:
                continue
            if any(h == g["hash"] for h, _ in others):
                dup_agree.append(g["name"])
            else:
                dup_disagree.append(g["name"])
        drift = sorted({c["name"] for c in r.get("gs_constants") or [] if len(const_vals[c["name"]]) > 1})
        earth = sorted({h["value"] for h in r.get("gs_family_hits") or []})
        rgroup = redo[(f["repo"], logical_group_key(f["path"]))]
        if gsf is None:
            gcode, ghash = "GS-none", None
        else:
            ghash = hashlib.sha256("\n".join(sorted(g["hash"] for g in gsf)).encode()).hexdigest()[:12] if gsf else "0"
            gcode = (f"GS-{ghash}-D{len(set(dup_agree))}V{len(set(dup_disagree))}"
                     f"K{len(drift)}E{len(earth)}R{len(rgroup) - 1}")
        genome = {"code": gcode, "functions_hash": ghash, "functions": len(gsf or []),
                  "duplication_agree": sorted(set(dup_agree)), "duplication_disagree": sorted(set(dup_disagree)),
                  "drift_constants": drift, "earth_radius_values": earth,
                  "re_doing_group": sorted(rgroup) if len(rgroup) > 1 else [],
                  "dead_code_record": (f["repo"], f["path"]) in gs_dead,
                  "uncomposed_record": (f["repo"], f["path"]) in gs_uncomposed}

        # Modular Star + Elements + function view
        funcs, shared_keys, fam_list = [], set(), []
        el_fams, el_blocks = set(), set(blocks_by_file.get((f["repo"], f["path"]), ()))
        for x in func_rows[i]:
            span = x["last"] - x["first"] + 1
            in_graph = {o for o in fam_files[x["fkey"]] if o != i and cluster_root[o] != own_cluster}
            estate = set()
            if x["family"] is not None:
                fam_list.append(x["family"])
                estate = {pl for pl in estate_places.get(x["family"], ()) if pl != (f["repo"], f["path"])}
                if x["family"] in el_funcs:
                    el_fams.add(f"family:{x['family']}")
                    if el_funcs[x["family"]].get("block"):
                        el_blocks.add(el_funcs[x["family"]]["block"])
            twins = sorted({rp for fk, rp in name_fams.get(x["name"], ()) if fk != x["fkey"] and rp != f["repo"]})
            if in_graph:
                fv = "copy"
            elif estate and x["family"] is not None and fams[x["family"]]["files"] > 1:
                fv = "copy-estate"
            elif twins:
                fv = "name-twin"
            else:
                fv = "unique"
            if fv in ("copy", "copy-estate") and span >= SUBSTANTIAL_LINES:
                shared_keys.add(x["fkey"])
            atom = [a["n"] for a in atoms_by_name.get(x["name"], ()) if f["repo"] in a.get("homes", [])]
            ent = ent_by_def.get((f"{f['repo']}/{f['path']}", x["name"]))
            funcs.append({
                "name": x["name"], "kind": x["kind"], "first": x["first"], "last": x["last"], "family_key": x["fkey"],
                "signature": sigs[i].get(x["name"]),
                "family": x["family"], "family_basis": x["family_basis"], "family_sha": x["family_sha"],
                "element_sha": x["element_sha"], "standalone": x["standalone"],
                "elements_key": f"family:{x['family']}" if x["family"] in el_funcs else None,
                "line_keys": ([f"line:{fams[x['family']]['lines'][0]}", f"line:{fams[x['family']]['lines'][-1]}"]
                              if x["family"] is not None and fams[x["family"]].get("lines") else None),
                "copies_in_graph": sorted(in_graph)[:20], "copies_in_graph_count": len(in_graph),
                "name_twin_repos": twins, "state_atoms": atom,
                "entangled": {"n": ent["n"], "called_from": ent["called_from"]} if ent else None,
                "verdict": fv,
            })
        # attach genome-spider hash + Vedic unit per function (by first line)
        gs_by_line = collections.defaultdict(list)
        for g in gsf or []:
            gs_by_line[g["line"]].append(g)
        vunits = units_by_file.get((f["repo"], f["path"]), [])
        v_by_line = {(u["line_from"], u["name"]): u for u in vunits}
        for fn in funcs:
            g = [g for g in gs_by_line.get(fn["first"], []) if g["name"] == fn["name"]]
            fn["spider_hash"] = g[0]["hash"] if g else None
            u = v_by_line.get((fn["first"], fn["name"]))
            fn["vedic_unit"] = u["unit_id"] if u else None
            fn["vedic_cluster"] = unit_cluster.get(u["unit_id"]) if u else None
        # functions known to Vedic / build_graph signatures but not split by the Modular Star (e.g. other langs)
        seen_names = {fn["name"] for fn in funcs}
        extra_sigs = [s for nm, s in sorted(sigs[i].items()) if nm not in seen_names]

        vclusters = sorted({unit_cluster[u["unit_id"]] for u in vunits if u["unit_id"] in unit_cluster})
        v_shared = sorted(c for c in vclusters if cluster_size[c] > 1 and cluster_shared_outside(c, i, own_cluster,
                          unit_cluster, units_by_file, fid, cluster_root, by_path_cache(files)))
        vedic = {"units": len(vunits), "clusters": vclusters, "shared_clusters": v_shared,
                 "dropped_units": sum(1 for u in vunits if u["unit_id"] in dropped),
                 "candidates": [{"cluster_id": c, "word": cand[c]["suggested_word"], "score": cand[c]["score"]}
                                for c in vclusters if c in cand]}

        surf = None
        if f.get("published"):
            surf = next((s for s in surfaces if f["published"].startswith(s)), None)
        elements = {"family_keys": sorted(el_fams, key=lambda k: int(k.split(":")[1])), "blocks": sorted(el_blocks),
                    "surface": f"surface:{surf}" if surf else None}
        modular = {"tablet": r["blob"], "lang": r.get("ms_lang"), "issue": r.get("ms_issue"),
                   "elements": len(funcs), "families": sorted(set(fam_list)),
                   "exact": sum(1 for fn in funcs if fn["family_basis"] == "exact"),
                   "matched": sum(1 for fn in funcs if fn["family_basis"] == "matched"),
                   "unnumbered": sum(1 for fn in funcs if fn["family_basis"] == "unnumbered")}

        # ---- the single uniqueness verdict (Kuiper: every verdict carries keys)
        canon = canon_of[i]
        if canon != i:
            verdict, of = "copy-of", fid[canon]
            evidence = [f"sha256:{r['sha256']}", f"blob:{r['blob']}", f"file:{canon}"]
            reason = "byte-identical to the preferred copy"
            sim = 1.0
        elif i in near_target:
            root, jac = near_root(i)
            tgt, j1 = near_target[i]
            verdict, of = "near-copy-of", fid[tgt]
            evidence = [f"sha256:{r['sha256']}", f"sha256:{recs[tgt]['sha256']}", f"line-jaccard:{j1}", f"file:{tgt}"]
            reason = f"{round(j1 * 100)}% of normalised lines shared with the preferred file"
            sim = j1
        elif shared_keys or v_shared:
            verdict, of = "family-shared", None
            evidence = sorted(shared_keys)[:12] + [f"vedic:{c}" for c in v_shared[:6]]
            reason = (f"{len(shared_keys)} substantial function famil{'y' if len(shared_keys) == 1 else 'ies'} "
                      f"and {len(v_shared)} Vedic cluster(s) also live in other files")
            sim = None
        else:
            verdict, of = "unique", None
            fam_keys = [fn["elements_key"] or (f"family:{fn['family']}" if fn["family"] is not None else
                        "familysha:" + fn["family_sha"][:16]) for fn in funcs]
            evidence = [f"sha256:{r['sha256']}", f"blob:{r['blob']}"] + sorted(set(fam_keys))[:10]
            reason = "no other file holds these bytes, these lines, or these function families"
            sim = None
        verdicts[verdict] += 1
        copies = sorted(o for o in by_sha[r["sha256"]] if o != i) if canon == i else []
        graph_paths = {(fid[o]["repo"], fid[o]["path"]) for o in by_sha[r["sha256"]]}
        outside = sorted(pl for pl in blobs.get(r["blob"], ()) if pl not in graph_paths)
        if outside:
            evidence = evidence + [f"estate-copies:{len(outside)}"]
        twin = None
        if of is not None:
            twin = {"kind": verdict.replace("-of", ""), "file": of["id"], "key": key_of(of)}
        elif shared_keys:
            cnt = collections.Counter(o for fn in funcs for o in fam_files[fn["family_key"]] if o != i and cluster_root[o] != own_cluster)
            if cnt:
                o, c = sorted(cnt.items(), key=lambda t: (-t[1], t[0]))[0]
                twin = {"kind": "family", "file": o, "key": key_of(fid[o]), "shared_functions": c}
        out_files[str(i)] = {
            "id": i, "repo": f["repo"], "path": f["path"], "keys": keys,
            "genome": genome, "modular": modular, "elements": elements, "vedic": vedic,
            "quantum": {**shells(f), "twin": twin},
            "verdict": {"verdict": verdict, "of": key_of(of) if of else None, "of_file": of["id"] if of else None,
                        "similarity": sim, "evidence": evidence, "reason": reason,
                        "verbatim_copies": copies,
                        "estate_verbatim_copies": len(outside),
                        "estate_verbatim_examples": [f"{rp}@{heads.get(rp, '-')} {pp}" for rp, pp in outside[:5]]},
            "functions": funcs, "signatures_not_split": extra_sigs,
        }

    # ---- checks: genome-spider hash reproduction against its committed genome.json
    gs_cmp = gs_hit = 0
    by_path = {(f["repo"], f["path"]): f["id"] for f in files}
    for grp in gs_genome["markers"].get("duplication", []):
        for c in grp.get("copies", []):
            o = by_path.get((c["repo"].split("/")[-1], c["path"]))
            if o is None or grp.get("kind") != "function":
                continue
            gs_cmp += 1
            gs_hit += any(g["name"] == grp["name"] and g["hash"] == c["hash"] for g in recs[o].get("gs_functions") or [])
    result = {
        "schema": SCHEMA,
        "graph": {"path": args.graph, "schema": graph["schema"], "cut": graph["cut"], "sha256": sha256_file(args.graph)},
        "sources": {
            "modular_lib_sha256": sha256_file(os.path.join(args.src, "stars/modular-star/lib.mjs")),
            "modular_functions_py_sha256": sha256_file(os.path.join(args.src, "stars/modular-star/functions.py")),
            "modular_code_index_sha256": sha256_file(os.path.join(args.src, "stars/code/index.json")),
            "genome_spider_markers_sha256": sha256_file(os.path.join(args.src, "spiders/species/genome-spider/lib/markers.mjs")),
            "genome_spider_genome_generated_at": gs_genome.get("generated_at"),
            "sqt_electron_sha256": sha256_file(os.path.join(sqt, "electron.json")),
            "elements_functions_sha256": sha256_file(os.path.join(el, "catalogue", "functions.json")),
            "elements_register": os.path.basename(reg_path),
            "vedic_units_sha256": sha256_file(os.path.join(args.fingerprints, "out", "units.parquet")),
            "vedic_rules_sha256": sha256_file(os.path.join(args.fingerprints, "rules.json")),
        },
        "rules": {"substantial_lines": SUBSTANTIAL_LINES, "near_jaccard": NEAR_JACCARD,
                  "common_line_files": COMMON_LINE_FILES,
                  "preference": "reachable, production_core, not under a release/archive/timestamp folder, shorter path, repo, path, id"},
        "checks": {"modular": ms_check, "vedic": vd_check,
                   "genome_spider": {"recorded_copies_in_graph": gs_cmp, "hash_reproduced": gs_hit},
                   "files": len(files), "files_covered": len(out_files),
                   "clone_head_differs_from_graph_commit": head_mismatch,
                   "files_blob_found_at_clone_head": sum(1 for f in files if blobs.get(recs[f["id"]]["blob"]))},
        "counts": {"verdicts": dict(sorted(verdicts.items())),
                   "functions": sum(len(v["functions"]) for v in out_files.values()),
                   "function_verdicts": dict(sorted(collections.Counter(fn["verdict"] for v in out_files.values()
                                                                          for fn in v["functions"]).items())),
                   "family_basis": dict(sorted(collections.Counter(fn["family_basis"] for v in out_files.values()
                                                                     for fn in v["functions"]).items()))},
        "files": out_files,
    }
    return result


# ----------------------------------------------------------------------------------------- lite (CI) mode
def default_path(env, *cands):
    """$env if set, else the first candidate that exists, else the first candidate (CI layout first)."""
    if os.environ.get(env):
        return os.environ[env]
    return next((c for c in cands if os.path.exists(c)), cands[0])


def work_dir(sub):
    """Where intermediate outputs go: $EXPLORE_WORK/<sub>, else _work/<sub> under the current folder (never /tmp)."""
    base = os.environ.get("EXPLORE_WORK") or "_work"
    return os.path.join(base, sub)


def full_prerequisites(src, fingerprints):
    """Names of what the full build needs and this machine lacks ([] = full build possible)."""
    miss = []
    if not shutil.which("node"):
        miss.append("node")
    if not any(os.path.isdir(f"{p}/acorn") and os.path.isdir(f"{p}/acorn-walk")
               for p in ("/opt/node-tools/node_modules", "/opt/npm-tools/node_modules")):
        miss.append("acorn")
    for rel in ("stars/modular-star/lib.mjs", "spiders/species/genome-spider/lib/markers.mjs",
                "star-quantum-twin/data/electron.json", "elements/catalogue/functions.json"):
        if not os.path.exists(os.path.join(src, rel)):
            miss.append("clone:" + rel.split("/")[0])
    for rel in ("candidates.py", "rules.json", "out/units.parquet", "out/candidates.parquet"):
        if not os.path.exists(os.path.join(fingerprints, rel)):
            miss.append("fingerprints:" + rel)
    try:
        import pyarrow  # noqa: F401
    except ImportError:
        miss.append("pyarrow")
    return miss


def file_keys(path):
    """(sha256, git blob id) of a file's bytes, or (None, None) if the clone lacks it."""
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError:
        return None, None
    return hashlib.sha256(data).hexdigest(), hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def build_lite(graph, src, missing=()):
    """Keys-only identity from build_graph + clones (photon rule: ids and keys, never code text): file sha256 and git
    blob, exact copy groups and line-Jaccard near copies, with the same preference order and thresholds as build()."""
    files = graph["files"]
    fid = {f["id"]: f for f in files}
    commit = {r["repo"]: r["commit"] for r in graph["repos"]}
    keys = {}
    for f in files:
        sha, blob = file_keys(os.path.join(src, f["repo"], f["path"]))
        keys[f["id"]] = (sha, blob)

    def key_of(f):
        return f"{f['repo']}@{commit.get(f['repo'], '-')} {f['path']}:1-{max(1, f['lines'])} {keys[f['id']][1] or '-'}"
    by_sha = collections.defaultdict(list)
    for f in files:
        if keys[f["id"]][0]:
            by_sha[keys[f["id"]][0]].append(f["id"])
    canon_of = {f["id"]: f["id"] for f in files}
    for ids in by_sha.values():
        best = min(ids, key=lambda i: preference(fid[i]))
        for i in ids:
            canon_of[i] = best
    reps = sorted({canon_of[f["id"]] for f in files if keys[f["id"]][0]})
    lines = {i: norm_lines(os.path.join(src, fid[i]["repo"], fid[i]["path"])) for i in reps}
    inv = collections.defaultdict(list)
    for i in reps:
        for h in lines[i]:
            inv[h].append(i)
    shared = collections.Counter()
    for ids in inv.values():
        if 1 < len(ids) <= COMMON_LINE_FILES:
            for a in range(len(ids)):
                for b in range(a + 1, len(ids)):
                    shared[(ids[a], ids[b])] += 1
    near = collections.defaultdict(list)
    for (a, b), c in shared.items():
        la, lb = lines[a], lines[b]
        if not la or not lb or c < NEAR_JACCARD * min(len(la), len(lb)) * 0.5:
            continue
        jac = len(la & lb) / len(la | lb)
        if jac >= NEAR_JACCARD:
            near[a].append((round(jac, 4), b))
            near[b].append((round(jac, 4), a))
    out_files, verdicts = {}, collections.Counter()
    for f in files:
        i = f["id"]
        sha, blob = keys[i]
        better = [(j, o) for j, o in near.get(i, []) if preference(fid[o]) < preference(fid[i])]
        if sha is None:
            verdict, of, sim, ev, reason = "unknown", None, None, [], "the clone does not hold this file"
        elif canon_of[i] != i:
            of = fid[canon_of[i]]
            verdict, sim, ev, reason = "copy-of", 1.0, [f"sha256:{sha}", f"blob:{blob}", f"file:{of['id']}"], \
                "byte-identical to the preferred copy"
        elif better:
            j, o = sorted(better, key=lambda t: (-t[0], preference(fid[t[1]])))[0]
            of = fid[o]
            verdict, sim = "near-copy-of", j
            ev = [f"sha256:{sha}", f"sha256:{keys[o][0]}", f"line-jaccard:{j}", f"file:{o}"]
            reason = f"{round(j * 100)}% of normalised lines shared with the preferred file"
        else:
            verdict, of, sim, ev, reason = "unique", None, None, [f"sha256:{sha}", f"blob:{blob}"], \
                "no other file holds these bytes or these lines"
        verdicts[verdict] += 1
        out_files[str(i)] = {"id": i, "repo": f["repo"], "path": f["path"],
                             "keys": {"sha256": sha, "git_blob": blob, "commit": commit.get(f["repo"]), "key": key_of(f)},
                             "verdict": {"verdict": verdict, "of": key_of(of) if of else None,
                                         "of_file": of["id"] if of else None, "similarity": sim, "evidence": ev,
                                         "reason": reason}}
    return {"schema": SCHEMA, "mode": "lite", "_mode": "lite", "graph_cut": graph.get("cut"),
            "lite_reason": "missing: " + ", ".join(missing) if missing else "requested",
            "counts": {"files": len(files), "verdicts": dict(sorted(verdicts.items()))},
            "checks": {"files_without_clone": verdicts.get("unknown", 0)}, "files": out_files}



_BP = {}


def by_path_cache(files):
    if not _BP:
        _BP.update({(f["repo"], f["path"]): f["id"] for f in files})
    return _BP


def files_in_cluster(root, cluster_root):
    return [i for i, r in cluster_root.items() if r == root]


_VC = {}


def cluster_shared_outside(cid, i, own_cluster, unit_cluster, units_by_file, fid, cluster_root, bp):
    """True if Vedic cluster cid has a member unit in a graph file outside this file's copy cluster,
    or in a unit file not in the graph at all."""
    if not _VC:
        for (repo, path), us in units_by_file.items():
            for u in us:
                c = unit_cluster.get(u["unit_id"])
                if c:
                    _VC.setdefault(c, set()).add(bp.get((repo, path), ("ext", repo, path)))
    for o in _VC.get(cid, ()):
        if isinstance(o, tuple):
            return True
        if o != i and cluster_root[o] != own_cluster:
            return True
    return False


def write(result, out_dir):
    full = os.path.join(out_dir, "identity.json")
    with open(full, "w", encoding="utf-8") as fh:
        json.dump(result, fh, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    slim = dict(result)
    slim["files"] = {k: {kk: vv for kk, vv in v.items() if kk != "functions"} for k, v in result["files"].items()}
    with open(os.path.join(out_dir, "identity-files.json"), "w", encoding="utf-8") as fh:
        json.dump(slim, fh, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return full


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--graph", default=default_path("EXPLORE_GRAPH", "_site/explore-code/build_graph.json",
                                                    "/tmp/site8/explore-code/build_graph.json",
                                                    "/tmp/site7/explore-code/build_graph.json"))
    ap.add_argument("--src", default=default_path("EXPLORE_SRC", "clones", "/home/claude/src"))
    ap.add_argument("--fingerprints", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--reuse-extract", action="store_true", help="reuse OUT/extract.jsonl if present")
    ap.add_argument("--lite", action="store_true", help="keys-only identity (no node, no Vedic, no estate data files)")
    args = ap.parse_args(argv)
    args.fingerprints = args.fingerprints or default_path("EXPLORE_FINGERPRINTS",
                                                          os.path.join(args.src, "vedic-", "fingerprints"),
                                                          "/home/claude/vedic-/fingerprints")
    args.out = args.out or work_dir("7")
    if not os.path.exists(args.graph):
        print(f"genome.py: no build graph at {args.graph}; skipped", file=sys.stderr)
        return 0
    os.makedirs(args.out, exist_ok=True)
    missing = [] if args.lite else full_prerequisites(args.src, args.fingerprints)
    result = None
    if not args.lite and not missing:
        try:
            result = build(args)
        except (SystemExit, Exception) as e:  # one broken estate input must not stop the site build
            missing = [f"full build failed: {e}"[:200]]
    if result is None:
        print("genome.py: lite mode (%s)" % (", ".join(missing) or "requested"), file=sys.stderr)
        result = build_lite(load_json(args.graph), args.src, missing)
        prev = os.path.join(args.out, "identity.json")
        if os.path.exists(prev) and not os.environ.get("GENOME_LITE_OVERWRITE"):
            try:
                with open(prev, encoding="utf-8") as fh:
                    head = fh.read(4096)
            except OSError:
                head = ""
            if head and '"_mode":"lite"' not in head:
                print(f"genome.py: {prev} is a full identity; lite output not written over it", file=sys.stderr)
                return 0
    path = write(result, args.out)
    print(json.dumps({"wrote": path, "mode": result.get("mode", "full"), "counts": result["counts"]}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
