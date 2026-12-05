#!/usr/bin/env python3
"""Periodic table of the code estate: the MAPPER.

Answers "if the whole code base were elements on a periodic table, what would
they be?" using only the estate's existing tables and keys:

  * star-maker/elements/table.json      the 47 elements (number, symbol, state)
  * elements/catalogue/elements.json    the Elements catalogue blocks (block:<Sym>)
  * elements/catalogue/functions.json   catalogue family -> block
  * /tmp/vk/7/identity.json             per graph file: blocks, Modular Star
                                        families (family:<n>), Vedic clusters
  * /tmp/site8/explore-code/build_graph.json  roles, stages, kinds, edges

Existing numbers and symbols are copied, never changed. Code that fits no
existing element becomes a CANDIDATE element (proposed symbol, number null).
Each element also carries a playful "analogue" (a real chemical element H..Og)
chosen by documented rules; it never replaces the estate number or symbol.

Output: /tmp/vk/periodic/periodic.json (schema explore-periodic-v1).
Deterministic: same inputs -> byte-identical output (no clocks, sorted keys).
Stdlib only.
"""
import argparse
import collections
import hashlib
import json
import os
import re
import subprocess
import sys

SCHEMA = "explore-periodic-v1"
HOME = "/home/claude/src"
DEFAULTS = {
    "graph": "/tmp/site8/explore-code/build_graph.json",
    "identity": "/tmp/vk/7/identity.json",
    "starmaker": os.path.join(HOME, "star-maker"),
    "elements": os.path.join(HOME, "elements"),
    "stars": os.path.join(HOME, "stars"),
    "out": "/tmp/vk/periodic/periodic.json",
}

# ---------------------------------------------------------------- axes
# Groups (columns) are the Explore Code graph roles, in the graph's own order.
# Periods (rows) are abstraction levels.
PERIODS = [
    (1, "constant", "Constants and vocabularies"),
    (2, "data-contract", "Data layers, contracts, configuration, styles"),
    (3, "function", "Function-level clusters (shared Vedic fingerprints)"),
    (4, "module", "Modules: one file's functions, libraries, scripts, tests"),
    (5, "engine", "Engines (settled shared maths)"),
    (6, "cartridge-tool", "Cartridges, tools, command lines, workflows"),
    (7, "app-page", "Apps and pages"),
]
PERIOD_BY_KIND = {  # Elements catalogue kind -> period
    "constant": 1, "layer": 2, "deeplink": 2, "auto": 4, "pack": 4, "engine": 5,
    "cartridge": 6, "tool": 6, "app": 7,
}
PERIOD_BY_GRAPH_KIND = {  # build_graph file kind -> period (candidates by name)
    "configuration": 2, "SQL query": 2, "style sheet": 2,
    "JavaScript module": 4, "Python module": 4, "script": 4, "test": 4,
    "Python CLI": 6, "workflow": 6, "shell script": 6, "PowerShell script": 6,
    "page": 7,
}
GROUP_BY_CATEGORY = {  # Elements catalogue category -> graph role (column)
    "constants": "docs-config", "geodesy": "geodesy", "network": "electrical",
    "connections": "electrical", "solar": "electrical", "layers": "storage",
    "cartridges": "render", "interface": "interaction", "arrival": "interaction",
    "news": "energy-data", "proofs": "test",
}
GROUP_BY_STAR_FAMILY = {"physics": "transform", "vocabulary": "docs-config"}

NAME_STOP = set("""tools tool github workflows workflow scripts script test tests testcode
index src modules module mod archive archives versions version fixes iterations iteration
build check run app apps main lib libs utils util common shared assets static public dist
releases release prototype new old copy final backup tmp temp docs doc data page pages
config readme init js css html py mjs cjs ts json yml yaml md cli core min bundle vendor
site homepage studio ui web www nl the and of for""".split())
TIMESTAMP_RE = re.compile(r"(^|/)(\d{8,14}[^/]*|releases?|archives?|versions|history|backup)(/|$)")
VERSION_RE = re.compile(r"^(v\d+|r\d+|\d+.*)$")
MIN_CLUSTER = 3

# ------------------------------------------------- real periodic table
REAL = ("H Hydrogen,He Helium,Li Lithium,Be Beryllium,B Boron,C Carbon,N Nitrogen,O Oxygen,"
        "F Fluorine,Ne Neon,Na Sodium,Mg Magnesium,Al Aluminium,Si Silicon,P Phosphorus,S Sulfur,"
        "Cl Chlorine,Ar Argon,K Potassium,Ca Calcium,Sc Scandium,Ti Titanium,V Vanadium,Cr Chromium,"
        "Mn Manganese,Fe Iron,Co Cobalt,Ni Nickel,Cu Copper,Zn Zinc,Ga Gallium,Ge Germanium,"
        "As Arsenic,Se Selenium,Br Bromine,Kr Krypton,Rb Rubidium,Sr Strontium,Y Yttrium,"
        "Zr Zirconium,Nb Niobium,Mo Molybdenum,Tc Technetium,Ru Ruthenium,Rh Rhodium,Pd Palladium,"
        "Ag Silver,Cd Cadmium,In Indium,Sn Tin,Sb Antimony,Te Tellurium,I Iodine,Xe Xenon,"
        "Cs Caesium,Ba Barium,La Lanthanum,Ce Cerium,Pr Praseodymium,Nd Neodymium,Pm Promethium,"
        "Sm Samarium,Eu Europium,Gd Gadolinium,Tb Terbium,Dy Dysprosium,Ho Holmium,Er Erbium,"
        "Tm Thulium,Yb Ytterbium,Lu Lutetium,Hf Hafnium,Ta Tantalum,W Tungsten,Re Rhenium,"
        "Os Osmium,Ir Iridium,Pt Platinum,Au Gold,Hg Mercury,Tl Thallium,Pb Lead,Bi Bismuth,"
        "Po Polonium,At Astatine,Rn Radon,Fr Francium,Ra Radium,Ac Actinium,Th Thorium,"
        "Pa Protactinium,U Uranium,Np Neptunium,Pu Plutonium,Am Americium,Cm Curium,"
        "Bk Berkelium,Cf Californium,Es Einsteinium,Fm Fermium,Md Mendelevium,No Nobelium,"
        "Lr Lawrencium,Rf Rutherfordium,Db Dubnium,Sg Seaborgium,Bh Bohrium,Hs Hassium,"
        "Mt Meitnerium,Ds Darmstadtium,Rg Roentgenium,Cn Copernicium,Nh Nihonium,Fl Flerovium,"
        "Mc Moscovium,Lv Livermorium,Ts Tennessine,Og Oganesson")
REAL_TABLE = [dict(Z=i + 1, symbol=s.split()[0], name=s.split()[1])
              for i, s in enumerate(REAL.split(","))]
assert len(REAL_TABLE) == 118
SYM2Z = {r["symbol"]: r["Z"] for r in REAL_TABLE}


def zs(syms):
    return [SYM2Z[s] for s in syms.split()]


# Rule pools, in priority order. Each pool is a list of real Z values; the
# code elements a rule selects are sorted by its size metric ascending and
# spread over the pool by quantile (lighter real element = smaller code).
ANALOGUE_RULES = [
    ("halogen", zs("F Cl Br I At Ts"),
     "UNSETTLED elements (competing values in the code) -> halogens (group 17): one step short of a "
     "stable shell; ranked by number of competing values"),
    ("hydrogen", zs("H"),
     "the element holding the most tiny helpers (function occurrences of at most 5 lines) -> hydrogen: "
     "the smallest, most common building block"),
    ("carbon-group", zs("C Si Ge Sn Pb Fl"),
     "the 6 highest-valence hubs (most distinct elements bonded through graph edges; residue clusters excluded) -> group 14, "
     "carbon first: the most bonded backbone code"),
    ("noble", zs("He Ne Ar Kr Xe Rn Og"),
     "valence 0 and nothing reachable from an entry point -> noble gases: inert, isolated code; "
     "ranked by file count"),
    ("heavy-unstable", [z for z in range(89, 117) if z not in (114,)],
     "at least half of the files under timestamp/release/archive/version folders and above-median "
     "lines per file -> actinides and superheavies (Ac..Lv): large, short-lived versions; ranked by lines"),
    ("alkali", zs("Li Na K Rb Cs Fr"),
     "dominant role ingest -> alkali metals (group 1): reactive, hand data on"),
    ("alkaline-earth", zs("Be Mg Ca Sr Ba Ra"),
     "dominant role storage or docs-config -> alkaline earth metals (group 2): hold and keep"),
    ("transition-geodesy", zs("Sc Ti V Y Zr Nb Hf Ta"),
     "dominant role geodesy -> transition metals groups 3-5"),
    ("transition-electrical", zs("Cr Mn Fe Co Mo Tc Ru Rh W Re Os Ir"),
     "dominant role electrical -> transition metals groups 6-9 (the structural workhorses)"),
    ("transition-energy", zs("Ni Cu Zn Pd Ag Cd Pt Au Hg"),
     "dominant role energy-data -> transition metals groups 10-12 (the trade metals)"),
    ("lanthanide-test", zs("La Ce Pr Nd Pm Sm Eu Gd"),
     "dominant role test -> lanthanides La..Gd: many near-identical members"),
    ("lanthanide-automation", zs("Tb Dy Ho Er Tm Yb Lu"),
     "dominant role automation -> lanthanides Tb..Lu"),
    ("boron-group", zs("B Al Ga In Tl"),
     "dominant role render or other -> group 13 (B..Tl)"),
    ("pnictogen", zs("N P As Sb Bi"),
     "dominant role transform -> group 15 (N..Bi): conversion chemistry"),
    ("chalcogen", zs("O S Se Te Po"),
     "dominant role interaction -> group 16 (O..Po): binds to almost everything"),
]
ROLE_RULE = {
    "ingest": "alkali", "storage": "alkaline-earth", "docs-config": "alkaline-earth",
    "geodesy": "transition-geodesy", "electrical": "transition-electrical",
    "energy-data": "transition-energy", "test": "lanthanide-test",
    "automation": "lanthanide-automation", "render": "boron-group", "other": "boron-group",
    "transform": "pnictogen", "interaction": "chalcogen",
}


# ------------------------------------------------------------- helpers
def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git_head(repo):
    try:
        return subprocess.check_output(["git", "-C", repo, "rev-parse", "HEAD"],
                                       text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:
        return None


def load(path):
    with open(path) as fh:
        return json.load(fh)


def top(counter, order=None):
    """Most common key; ties broken by `order` index then key text."""
    if not counter:
        return None
    rank = {k: i for i, k in enumerate(order or [])}
    return sorted(counter.items(), key=lambda kv: (-kv[1], rank.get(kv[0], 1e9), str(kv[0])))[0][0]


def quantile_assign(items, pool):
    """items: list of (metric, key) -> {key: Z}; spread ascending over pool."""
    items = sorted(items)
    n = len(items)
    return {key: pool[min(len(pool) - 1, (i * len(pool)) // n)] for i, (_, key) in enumerate(items)}


def propose_symbol(word, taken):
    w = re.sub(r"[^A-Za-z]", "", word).capitalize() or "X"
    low = w[1:].lower()
    tries = ([w[0] + c for c in low] + [w[0] + a + b for i, a in enumerate(low) for b in low[i + 1:]]
             + [w[0] + c for c in "abcdefghijklmnopqrstuvwxyz"])
    for t in tries:
        if t not in taken:
            taken.add(t)
            return t
    for i in range(2, 1000):
        t = w[:2] + str(i)
        if t not in taken:
            taken.add(t)
            return t


def fam_sort(k):
    """family:<n> numerically first, then identity's unnumbered familysha:<hex> keys."""
    pre, _, rest = k.partition(":")
    return (0, int(rest), "") if pre == "family" and rest.isdigit() else (1, 0, k)


def evidence_key(idf):
    k = idf["keys"]["key"]  # repo@commit path:1-N blob
    return k.rsplit(" ", 1)[0] if k.count(" ") >= 2 else k


# ------------------------------------------------------------- mapping
def load_identity(path, graph):
    """identity.json (full) or identity-files.json (published slim view: no per-function list) or nothing.
    Missing pieces become empty, so map.py runs from a clean build output alone (CI: identity extra optional).
    Patched by QUANTA-19 (SHIPPER-PERIODIC) after the MAPPER finished."""
    ident = load(path) if path and os.path.exists(path) else {"files": {}, "schema": None}
    commit = {r["repo"]: r["commit"] for r in graph["repos"]}
    files = ident.setdefault("files", {})
    for f in graph["files"]:
        v = files.setdefault(str(f["id"]), {})
        if "functions" not in v:
            v["functions"] = [{"family_key": "family:%d" % n} for n in (v.get("modular") or {}).get("families") or []]
        v.setdefault("elements", {}).setdefault("blocks", [])
        v.setdefault("vedic", {}).setdefault("candidates", [])
        v.setdefault("keys", {}).setdefault("key", "%s@%s %s:1-%d" % (f["repo"], commit.get(f["repo"], "?"), f["path"],
                                                                      f.get("lines") or 0))
    return ident


def build(args):
    graph = load(args.graph)
    ident = load_identity(args.identity, graph)
    sm_path = os.path.join(args.starmaker, "elements", "table.json")
    cat_path = os.path.join(args.elements, "catalogue", "elements.json")
    fn_path = os.path.join(args.elements, "catalogue", "functions.json")
    star = load(sm_path)["elements"]
    cat = load(cat_path)
    catfn = load(fn_path)
    sm_head, el_head = git_head(args.starmaker), git_head(args.elements)

    roles = [r["id"] for r in graph["roles"]]
    gfiles = {f["id"]: f for f in graph["files"]}
    ifiles = {int(k): v for k, v in ident["files"].items()}
    star_by_sym = {s["symbol"]: s for s in star}

    reg_path = os.path.join(args.stars, "blocks", "blocks.json")
    reg = load(reg_path)["blocks"] if os.path.exists(reg_path) else []
    st_head = git_head(args.stars)

    # family -> block: catalogue elements.json function_keys, then catalogue
    # functions.json block field (includes pack blocks), then live register 'inside'
    fam_block = {}
    for e in cat:
        for k in e["function_keys"]:
            fam_block[k] = e["key"]
    for x in catfn:
        if x.get("block") and x["key"] not in fam_block:
            fam_block[x["key"]] = x["block"]
    for b in reg:
        for x in b.get("inside", []):
            fam_block.setdefault("family:%d" % x["family"], "block:" + b["symbol"])

    # ---- numbered elements (never re-numbered)
    elements = {}
    num_owner = {}

    def add_numbered(key, number, sym, **kw):
        if key in elements:
            if elements[key]["number"] != number:
                raise SystemExit("number conflict for %s: %s vs %s" % (key, elements[key]["number"], number))
            return False
        if num_owner.get(number, key) != key:
            raise SystemExit("number %s used by %s and %s" % (number, num_owner[number], key))
        num_owner[number] = key
        elements[key] = dict(key=key, status="numbered", number=number, symbol=sym, proposed_symbol=None, **kw)
        return True

    for e in cat:
        s = star_by_sym.get(e["symbol"])
        if s is not None and s["number"] != e["number"]:
            raise SystemExit("number conflict %s" % e["symbol"])
        state = (s or {}).get("state") or e.get("state")
        add_numbered(
            e["key"], e["number"], e["symbol"],
            name=(s or {}).get("name") or e["title"], title=e["title"],
            source="star-maker" if s else "elements-catalogue",
            number_basis="star-maker table.json + elements catalogue" if s else "elements catalogue",
            star_family=(s or {}).get("family"), kind=e["kind"], category=e["category"],
            state=state,
            competing_values=[dict(value=c["value"], files=c["files"])
                              for c in (s or {}).get("candidates", [])] if state == "UNSETTLED" else [],
            catalogue_evidence=(["%s@%s %s" % (f["repo"].split("/")[-1], f["commit"], f["path"])
                                 for f in e.get("files", [])][:4]
                                + (["star-maker@%s %s" % (sm_head, s["evidence"])] if s and s.get("evidence") else [])
                                + (["star-maker@%s elements/table.json (%s)" % (sm_head, s["key"])] if s else [])
                                + ["elements@%s catalogue/elements.json (%s)" % (el_head, e["key"])]),
            evidence_keys=[e["key"]] + (["star-maker:" + s["key"]] if s else []),
        )
    for s in star:  # every star-maker element must be in the catalogue
        if "block:" + s["symbol"] not in elements:
            raise SystemExit("star-maker element missing from catalogue: " + s["symbol"])
    for b in reg:  # live register in the stars repo (superset of the catalogue)
        add_numbered(
            "block:" + b["symbol"], b["number"], b["symbol"], name=b["title"], title=b["title"],
            source="stars-register", number_basis="stars blocks/blocks.json",
            star_family=None, kind=b["kind"], category=b["category"], state=b.get("state"),
            competing_values=[],
            catalogue_evidence=["%s@%s %s" % (f["repo"].split("/")[-1], f["commit"], f["path"])
                                for f in b.get("files", [])][:4]
                               + ["stars@%s blocks/blocks.json (block:%s)" % (st_head, b["symbol"])],
            evidence_keys=["block:" + b["symbol"]],
        )
    pack_names = collections.defaultdict(list)
    for x in catfn:
        if x.get("block"):
            pack_names[x["block"]].append(x["name"])
    for key in sorted(pack_names, key=lambda k: (len(k), k)):
        m = re.fullmatch(r"block:x(\d+)", key)
        if key in elements or not m:
            continue
        names = sorted(set(pack_names[key]))
        add_numbered(
            key, int(m.group(1)), key[6:], name=key[6:],
            title="Pack block %s (%s)" % (key[6:], ", ".join(names[:3]) + (" ..." if len(names) > 3 else "")),
            source="elements-pack", number_basis="symbol x<n> of a pack block named in elements catalogue/functions.json "
                                                   "(not in the current register; same numbering space, no clash)",
            star_family=None, kind="pack", category="other", state=None, competing_values=[],
            catalogue_evidence=["elements@%s catalogue/functions.json" % el_head], evidence_keys=[key],
        )
    block_num = {k: e["number"] for k, e in elements.items()}
    reg_files = collections.defaultdict(set)
    for b in reg:
        for f in b.get("files", []):
            reg_files[(f["repo"].split("/")[-1], f["path"])].add("block:" + b["symbol"])

    # ---- files with a block (identity blocks, live register files, catalogue family)
    file_el, file_via, file_also = {}, {}, {}
    for fid in sorted(gfiles):
        idf = ifiles[fid]
        fks = [x["family_key"] for x in idf["functions"] if x.get("family_key")]
        blocks, via = list(idf["elements"]["blocks"]), "block"
        if not blocks:
            blocks, via = sorted(reg_files.get((gfiles[fid]["repo"], gfiles[fid]["path"]), ())), "register"
        if not blocks:
            blocks, via = sorted({fam_block[k] for k in fks if k in fam_block}), "family"
        blocks = [b for b in blocks if b in elements]
        if not blocks:
            continue
        cnt = collections.Counter(fam_block.get(k) for k in fks)
        primary = sorted(blocks, key=lambda b: (-cnt.get(b, 0), block_num[b], b))[0]
        file_el[fid], file_via[fid] = primary, via
        file_also[fid] = sorted(b for b in blocks if b != primary)

    # ---- candidates: unmapped files clustered by Vedic word, then by name
    unm = [fid for fid in sorted(gfiles) if fid not in file_el]
    vword = {}
    for fid in unm:
        c = [x for x in ifiles[fid]["vedic"]["candidates"] if x.get("word")]
        if c:
            vword[fid] = sorted(c, key=lambda x: (-x["score"], x["word"]))[0]
    vcount = collections.Counter(v["word"] for v in vword.values())
    df = collections.Counter()
    words = {}
    for fid in unm:
        ws = [w for w in gfiles[fid]["name_words"] if w not in NAME_STOP and not VERSION_RE.match(w) and len(w) > 2]
        words[fid] = ws
        df.update(set(ws))
    cand_of, cand_basis = {}, {}
    for fid in unm:
        v = vword.get(fid)
        if v and vcount[v["word"]] >= MIN_CLUSTER:
            cand_of[fid] = ("vedic", v["word"].upper())
            cand_basis[fid] = "vedic:%s" % v["cluster_id"]
            continue
        ws = words[fid]
        if ws:
            pos = {w: i for i, w in enumerate(ws)}
            best = sorted(set(ws), key=lambda w: (-df[w], -pos[w], w))[0]
            if df[best] >= MIN_CLUSTER:
                cand_of[fid] = ("name", best.upper())
                cand_basis[fid] = "name:%s" % best
                continue
        role = gfiles[fid]["role"]
        cand_of[fid] = ("residue", (role.upper() + "-RESIDUE"))
        cand_basis[fid] = "role:%s" % role
    # name clusters can shrink below MIN once vedic took members: fold into residue
    csize = collections.Counter(cand_of.values())
    for fid in unm:
        if csize[cand_of[fid]] < MIN_CLUSTER and cand_of[fid][0] != "residue":
            role = gfiles[fid]["role"]
            cand_of[fid] = ("residue", role.upper() + "-RESIDUE")
            cand_basis[fid] = "role:%s" % role
    taken = set(e["symbol"] for e in elements.values()) | set(SYM2Z)
    for (basis, word) in sorted(set(cand_of.values()), key=lambda t: (t[1], t[0])):
        key = "candidate:" + word
        if key in elements:  # vedic and name produced the same word: keep apart
            key = "candidate:%s-%s" % (word, basis.upper())
        elements[key] = dict(
            key=key, status="candidate", number=None, symbol=None,
            proposed_symbol="*" + propose_symbol(word, taken), name=word,
            title="%s (candidate, clustered by %s)" % (word.title(), basis),
            source="candidate", cluster_basis=basis, star_family=None, kind=None, category=None,
            state=None, competing_values=[], catalogue_evidence=[], evidence_keys=[],
        )
        for fid in unm:
            if cand_of[fid] == (basis, word) and fid not in file_el:
                file_el[fid], file_via[fid], file_also[fid] = key, "candidate", []
    for fid in unm:
        elements[file_el[fid]]["evidence_keys"].append(cand_basis[fid])

    # ---- families -> element
    fam_files = collections.defaultdict(collections.Counter)
    tiny = collections.Counter()
    unnumbered = 0
    for fid in sorted(gfiles):
        for x in ifiles[fid]["functions"]:
            if not x.get("family_key"):
                unnumbered += 1
                continue
            fam_files[x["family_key"]][file_el[fid]] += 1
            if x.get("first") is not None and x.get("last") is not None and x["last"] - x["first"] + 1 <= 5:
                tiny[file_el[fid]] += 1
    family_map = {}
    for fk in sorted(fam_files, key=fam_sort):
        if fk in fam_block:
            family_map[fk] = dict(element=fam_block[fk], via="catalogue")
        else:
            c = fam_files[fk]
            best = sorted(c, key=lambda k: (-c[k], elements[k]["number"] is None,
                                            elements[k]["number"] or 0, k))[0]
            family_map[fk] = dict(element=best, via="files")
    for fk in sorted(fam_block):  # catalogue families never seen in the graph still map
        family_map.setdefault(fk, dict(element=fam_block[fk], via="catalogue"))

    # ---- per element metrics
    members = collections.defaultdict(list)
    for fid, k in file_el.items():
        members[k].append(fid)
    fams_of = collections.defaultdict(list)
    for fk, v in family_map.items():
        fams_of[v["element"]].append(fk)
    bonds = collections.defaultdict(collections.Counter)
    for e in graph["edges"]:
        a, b = file_el.get(e[0]), file_el.get(e[1])
        if a and b and a != b:
            bonds[a][b] += 1
            bonds[b][a] += 1
    for k, el in elements.items():
        fids = sorted(members.get(k, []))
        fl = [gfiles[i] for i in fids]
        el["files"] = fids
        el["file_count"] = len(fids)
        el["families"] = sorted(fams_of.get(k, []), key=fam_sort)
        el["family_count"] = len(el["families"])
        el["lines"] = sum(f["lines"] for f in fl)
        el["roles"] = dict(sorted(collections.Counter(f["role"] for f in fl).items()))
        el["stages"] = dict(sorted(collections.Counter(f["stage"] for f in fl).items()))
        el["graph_kinds"] = dict(sorted(collections.Counter(f["kind"] for f in fl).items()))
        el["valence"] = len(bonds[k])
        el["bonds"] = [dict(key=b, edges=n) for b, n in
                       sorted(bonds[k].items(), key=lambda kv: (-kv[1], kv[0]))[:12]]
        el["reachable_share"] = round(sum(1 for f in fl if f.get("reachable")) / len(fl), 4) if fl else 0.0
        el["timestamp_share"] = round(sum(1 for f in fl if TIMESTAMP_RE.search(f["path"])) / len(fl), 4) if fl else 0.0
        el["dependents"] = sum(len(f.get("dependents") or []) for f in fl)
        el["tiny_helpers"] = tiny.get(k, 0)
        repos = collections.Counter(f["repo"] for f in fl)
        el["repos"] = sorted(repos)
        # group (column)
        dom_role = top(collections.Counter(f["role"] for f in fl), roles)
        if el["status"] == "numbered" and GROUP_BY_CATEGORY.get(el["category"]):
            el["group"], el["group_rule"] = GROUP_BY_CATEGORY[el["category"]], "category"
        elif dom_role:
            el["group"], el["group_rule"] = dom_role, "dominant-role"
        elif el["star_family"] in GROUP_BY_STAR_FAMILY:
            el["group"], el["group_rule"] = GROUP_BY_STAR_FAMILY[el["star_family"]], "star-family"
        else:
            el["group"], el["group_rule"] = "other", "none"
        el["dominant_role"] = dom_role
        # period (row)
        if el["status"] == "numbered":
            el["period"] = PERIOD_BY_KIND.get(el["kind"], 4)
        elif el.get("cluster_basis") == "vedic":
            el["period"] = 3
        else:
            el["period"] = PERIOD_BY_GRAPH_KIND.get(top(collections.Counter(f["kind"] for f in fl)), 4)
        # evidence: repo@commit path:lines for the members most depended on
        ev_f = sorted(fids, key=lambda i: (-len(gfiles[i].get("dependents") or []), gfiles[i]["repo"], gfiles[i]["path"]))
        el["evidence"] = [evidence_key(ifiles[i]) for i in ev_f[:8]] or el.pop("catalogue_evidence")
        el.pop("catalogue_evidence", None)
        ek = list(dict.fromkeys(el["evidence_keys"]))
        el["evidence_keys"] = (ek[:6] + el["families"][:6])
        el["importance"] = el["dependents"] + el["file_count"] + 10 * el["valence"]

    assign_analogues(elements, roles)

    # ---- order: numbered by number, then candidates by key
    ordered = sorted(elements.values(), key=lambda e: (e["number"] is None, e["number"] or 0, e["key"]))
    files_out = {str(fid): dict(element=file_el[fid], via=file_via[fid], also=file_also[fid])
                 for fid in sorted(file_el)}
    counts = dict(
        files=len(gfiles), files_mapped=len(file_el),
        files_by_via=dict(sorted(collections.Counter(file_via.values()).items())),
        elements=len(ordered), numbered=sum(1 for e in ordered if e["status"] == "numbered"),
        numbered_with_files=sum(1 for e in ordered if e["status"] == "numbered" and e["file_count"]),
        candidates=sum(1 for e in ordered if e["status"] == "candidate"),
        candidates_by_basis=dict(sorted(collections.Counter(e["cluster_basis"] for e in ordered if e["status"] == "candidate").items())),
        star_maker=sum(1 for e in ordered if e["source"] == "star-maker"),
        unsettled=sum(1 for e in ordered if e["state"] == "UNSETTLED"),
        families=len(family_map),
        families_modular_star=sum(1 for k in family_map if k.startswith("family:")),
        families_unnumbered_familysha=sum(1 for k in family_map if k.startswith("familysha:")),
        families_by_via=dict(sorted(collections.Counter(v["via"] for v in family_map.values()).items())),
        function_occurrences_without_family=unnumbered,
    )
    return dict(
        schema=SCHEMA,
        cut=graph.get("cut"),
        sources=dict(
            build_graph=dict(path=args.graph, sha256=sha256(args.graph), cut=graph.get("cut")),
            identity=dict(path=args.identity, sha256=sha256(args.identity) if args.identity and os.path.exists(args.identity) else None,
                          schema=ident.get("schema")),
            star_maker=dict(repo="star-maker", commit=sm_head, path="elements/table.json", sha256=sha256(sm_path)),
            elements_catalogue=dict(repo="elements", commit=el_head, path="catalogue/elements.json", sha256=sha256(cat_path)),
            stars_register=dict(repo="stars", commit=st_head, path="blocks/blocks.json",
                                sha256=sha256(reg_path) if os.path.exists(reg_path) else None),
            elements_functions=dict(repo="elements", commit=el_head, path="catalogue/functions.json", sha256=sha256(fn_path)),
        ),
        rules=RULES,
        axes=dict(groups=graph["roles"],
                  periods=[dict(n=n, id=i, title=t) for n, i, t in PERIODS]),
        analogue_rules=[dict(id=r, pool=[REAL_TABLE[z - 1]["symbol"] for z in pool], text=t)
                        for r, pool, t in ANALOGUE_RULES],
        real_elements=REAL_TABLE,
        counts=counts,
        elements=ordered,
        files=files_out,
        families=family_map,
    )


def assign_analogues(elements, roles):
    els = sorted(elements.values(), key=lambda e: e["key"])
    done = {}
    basis = {}
    pools = {r: (pool, t) for r, pool, t in ANALOGUE_RULES}

    def give(rule, chosen, metric_name, metric):
        pool = pools[rule][0]
        for k, z in quantile_assign([(metric(elements[k]), k) for k in chosen], pool).items():
            done[k] = (rule, z)
            basis[k] = {metric_name: metric(elements[k])}

    # 1 halogen
    give("halogen", [e["key"] for e in els if e["state"] == "UNSETTLED"],
         "competing_values", lambda e: len(e["competing_values"]))
    # 2 hydrogen
    rest = [e for e in els if e["key"] not in done and e["tiny_helpers"] > 0]
    if rest:
        h = sorted(rest, key=lambda e: (-e["tiny_helpers"], e["key"]))[0]
        give("hydrogen", [h["key"]], "tiny_helpers", lambda e: e["tiny_helpers"])
    # 3 carbon group: top 6 valence, carbon = highest
    rest = [e for e in els if e["key"] not in done and e["valence"] > 0
            and e.get("cluster_basis") != "residue"]
    hubs = sorted(rest, key=lambda e: (-e["valence"], e["key"]))[:6]
    for i, e in enumerate(hubs):
        done[e["key"]] = ("carbon-group", pools["carbon-group"][0][i])
        basis[e["key"]] = {"valence": e["valence"], "valence_rank": i + 1}
    # 4 noble
    give("noble", [e["key"] for e in els if e["key"] not in done and e["valence"] == 0
                   and e["reachable_share"] == 0],
         "file_count", lambda e: e["file_count"])
    # 5 heavy unstable
    lpf = sorted(e["lines"] / e["file_count"] for e in els if e["file_count"])
    median = lpf[len(lpf) // 2] if lpf else 0
    give("heavy-unstable", [e["key"] for e in els if e["key"] not in done and e["file_count"]
                            and e["timestamp_share"] >= 0.5 and e["lines"] / e["file_count"] > median],
         "lines", lambda e: e["lines"])
    # 6 by group column
    by_rule = collections.defaultdict(list)
    for e in els:
        if e["key"] not in done:
            by_rule[ROLE_RULE.get(e["group"], "boron-group")].append(e["key"])
    for rule in sorted(by_rule):
        give(rule, by_rule[rule], "lines", lambda e: e["lines"])
    for k, (rule, z) in done.items():
        r = REAL_TABLE[z - 1]
        elements[k]["analogue"] = dict(Z=z, symbol=r["symbol"], name=r["name"], rule=rule, basis=basis[k])
    elements_median = median
    return elements_median


RULES = {
    "numbers": "number and symbol are copied from star-maker/elements/table.json (47) and elements/catalogue/elements.json "
               "(all register blocks, same numbers for the shared 47); a mismatch aborts the build; candidates get number null",
    "file_assignment": "a graph file belongs to the block(s) identity.json lists for it; if none, to the catalogue blocks that own "
                       "any of its Modular Star families (family:<n>); with several, the primary is the block owning most of the "
                       "file's families, then the lower number; the others are listed in 'also'",
    "candidates": "a file with no block is clustered by its strongest Vedic candidate word (highest score, then word) when that "
                  "word covers >= %d unmapped files (period 3); else by its most shared path name word (stop words and "
                  "version/timestamp tokens removed; most files, then nearest the file name, then alphabetical) when >= %d "
                  "files; else into <ROLE>-RESIDUE. Candidates get a proposed symbol '*Xy' and never a number" % (MIN_CLUSTER, MIN_CLUSTER),
    "families": "a Modular Star family maps to its catalogue block when the catalogue names one; otherwise to the element "
                "holding most of its occurrences (ties: numbered first, lower number, key); unnumbered function "
                "occurrences (no family key) are counted, not mapped",
    "group": "column = Explore Code graph role: numbered elements by catalogue category (constants->docs-config, geodesy, "
             "network/connections/solar->electrical, layers->storage, cartridges->render, interface/arrival->interaction, "
             "news->energy-data, proofs->test); otherwise the dominant role of member files (ties in graph role order); "
             "elements with no files use star family (physics->transform, vocabulary->docs-config)",
    "period": "row = abstraction level: catalogue kind constant 1, layer/deeplink 2, auto 4, engine 5, cartridge/tool 6, app 7; "
              "Vedic candidates 3; other candidates by dominant graph kind (configuration/SQL/style 2, modules/scripts/tests 4, "
              "CLI/workflow/shell 6, page 7)",
    "state": "state SETTLED/UNSETTLED copied from star-maker (else catalogue); UNSETTLED elements carry star-maker's competing "
             "values with their file counts",
    "valence": "number of distinct other elements joined to this one by at least one build_graph edge between member files",
    "importance": "dependents of member files + file count + 10 x valence (used only to rank MAPPING.md)",
    "analogue": "playful chemical lens only: rules applied in order (halogen, hydrogen, carbon-group, noble, heavy-unstable, "
                "then by group column); within a rule, elements are sorted by the rule's metric and spread over its pool by "
                "quantile; it never replaces number or symbol",
}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for k, v in DEFAULTS.items():
        p.add_argument("--" + k, default=v)
    args = p.parse_args(argv)
    out = build(args)
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    tmp = args.out + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(out, fh, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    os.replace(tmp, args.out)
    print(json.dumps(out["counts"], sort_keys=True))
    return out


if __name__ == "__main__":
    main()
