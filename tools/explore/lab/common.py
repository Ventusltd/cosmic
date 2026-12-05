"""Shared contract and helpers for the Explore Code intelligence lab.

Every experiment module exposes:

    NAME        short id, also the overlay file name (/tmp/lab-out/<NAME>.json)
    RULES       rules/algorithm version string; bump on any change of rule or parameter
    HYPOTHESIS  one sentence that the metrics can refute
    ALGORITHM   one paragraph, what is computed (printed with every run: Kuiper's "a run whose rules
                are not printed is not a run")
    run(G) -> (overlay: dict, metrics: dict, findings: list[str])

`G` is a Graph (below). Overlays are compact, columnar and keyed by file id (= index in
build_graph.json `files` of the named cut); the keys file /tmp/lab-out/keys.json maps every id to its
permanent key `repo@commit:path` and blob SHA, so every claim can be recomputed (the first law).
Anything inferred rather than measured carries state "CANDIDATE".

Only numpy, pyarrow, duckdb and the standard library are used.
"""
import hashlib
import json
import math
import os
import re

import numpy as np

BUILD_GRAPH = '/tmp/site7/explore-code/build_graph.json'
DATA_DIR = '/tmp/site7/explore-code/data'
VISUAL_GRAPH = '/tmp/site7/explore-code/visual/graph.json'
VEDIC_UNITS = '/home/claude/vedic-/fingerprints/out/units.parquet'
OUT = '/tmp/lab-out'
OVERLAY_SCHEMA = 'explore-lab-overlay-v1'
SEED = 20261205

STOP = set('''a an and are as at be by for from in into is it of on or the to with this that file files index
main app src lib test tests js py html mjs css json md new old v1 v2 v3 v4 v5 v6 v7 v8 v9 get set make
data tmp util utils helper helpers mod module page pages public docs doc readme run script scripts'''.split())


# ------------------------------------------------------------------ words
_CAMEL = re.compile(r'[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+')


def split_ident(s):
    """camelCase / snake_case / kebab-case -> lower-case words; digits and 1-letter words dropped."""
    out = []
    for part in re.split(r'[^A-Za-z0-9]+', s or ''):
        for w in _CAMEL.findall(part):
            w = w.lower()
            if len(w) > 1 and not w.isdigit():
                out.append(w)
    return out


# ------------------------------------------------------------------ graph
class Graph:
    """The estate as arrays. Edges: resolved references excluding `comment-url` (a mention is not a load)."""

    def __init__(self, g, blobs=None):
        self.raw = g
        self.files = g['files']
        self.n = len(self.files)
        self.cut = g.get('cut', '')
        self.rules_version = g.get('rules_version', '')
        self.repo_commit = {r['repo']: r.get('commit', '') for r in g.get('repos', [])}
        self.core_repos = {r['repo'] for r in g.get('repos', []) if r.get('core')}
        sec_topic = {s['section']: s.get('topic', '') for s in g.get('sections', [])}
        self.topic = [f.get('topic') or sec_topic.get(f.get('section'), '') or '' for f in self.files]
        self.repo = [f['repo'] for f in self.files]
        self.path = [f['path'] for f in self.files]
        self.blob = blobs or {}
        ed = set()
        for e in g.get('edges', []):
            a, b, kind = int(e[0]), int(e[1]), e[2]
            if kind == 'comment-url' or a == b or not (0 <= a < self.n and 0 <= b < self.n):
                continue
            ed.add((a, b))
        if not g.get('edges'):  # older cuts: imports only
            for i, f in enumerate(self.files):
                for j in f.get('imports') or []:
                    if isinstance(j, int) and j != i and 0 <= j < self.n:
                        ed.add((i, j))
        self.edges = sorted(ed)                 # directed (importer, imported)
        und = sorted({(min(a, b), max(a, b)) for a, b in self.edges})
        self.uedges = und
        self.out_adj = [[] for _ in range(self.n)]
        self.in_adj = [[] for _ in range(self.n)]
        for a, b in self.edges:
            self.out_adj[a].append(b)
            self.in_adj[b].append(a)
        self.nbr = adjacency(self.n, und)

    def key(self, i):
        """The permanent key of a file: repo@commit12:path (commit of the cut's clone)."""
        r = self.repo[i]
        return '%s@%s:%s' % (r, self.repo_commit.get(r, '')[:12], self.path[i])

    def ref(self, i):
        return 'file %d %s' % (i, self.key(i))


def adjacency(n, uedges):
    nbr = [[] for _ in range(n)]
    for a, b in uedges:
        nbr[a].append(b)
        nbr[b].append(a)
    for l in nbr:
        l.sort()
    return nbr


_CACHE = {}


def load(path=BUILD_GRAPH, data_dir=DATA_DIR):
    if path in _CACHE:
        return _CACHE[path]
    with open(path, 'rb') as fh:
        raw = fh.read()
    g = json.loads(raw)
    blobs = {}
    fp = os.path.join(data_dir, 'files.parquet')
    if os.path.exists(fp):
        import duckdb
        for repo, p, b in duckdb.sql("select distinct repo, path, blob_sha from '%s'" % fp).fetchall():
            blobs[(repo, p)] = b
    G = Graph(g, {(f['repo'], f['path']): blobs.get((f['repo'], f['path']), '') for f in g['files']})
    G.input_sha256 = hashlib.sha256(raw).hexdigest()
    _CACHE[path] = G
    return G


def synthetic(n, edges, **cols):
    """A tiny Graph for tests: files named f<i> in repo r, edges directed (a, b)."""
    files = []
    for i in range(n):
        f = {'id': i, 'repo': cols.get('repo', ['r'] * n)[i], 'path': 'p/f%d.js' % i, 'stage': 'unknown',
             'role': 'other', 'name_words': [], 'defines': [], 'entry': False, 'reachable': False,
             'data_contracts': {'in': [], 'out': []}, 'imports': [], 'dependents': [], 'lines': 10}
        for k, v in cols.items():
            f[k] = v[i]
        files.append(f)
    g = {'files': files, 'edges': [[a, b, 'import', ''] for a, b in edges], 'repos': [], 'sections': [],
         'cut': 'synthetic'}
    G = Graph(g)
    G.input_sha256 = 'synthetic'
    return G


# ------------------------------------------------------------------ agreement metrics (by hand)
def _contingency(a, b):
    a = np.asarray(a)
    b = np.asarray(b)
    _, ai = np.unique(a, return_inverse=True)
    _, bi = np.unique(b, return_inverse=True)
    m = np.zeros((ai.max() + 1, bi.max() + 1), dtype=np.float64)
    np.add.at(m, (ai, bi), 1)
    return m


def nmi(a, b):
    """Normalised mutual information, arithmetic-mean normalisation (sklearn default). 1 for equal partitions."""
    m = _contingency(a, b)
    n = m.sum()
    if n == 0:
        return 0.0
    pa = m.sum(1) / n
    pb = m.sum(0) / n
    pij = m / n
    nz = pij > 0
    mi = float((pij[nz] * np.log(pij[nz] / np.outer(pa, pb)[nz])).sum())
    ha = float(-(pa[pa > 0] * np.log(pa[pa > 0])).sum())
    hb = float(-(pb[pb > 0] * np.log(pb[pb > 0])).sum())
    if ha == 0 and hb == 0:
        return 1.0
    d = (ha + hb) / 2
    return max(0.0, mi / d) if d > 0 else 0.0


def ari(a, b):
    """Adjusted Rand index (Hubert & Arabie). 1 for equal partitions, ~0 for random."""
    m = _contingency(a, b)
    n = m.sum()
    c2 = lambda x: x * (x - 1) / 2
    sij = c2(m).sum()
    sa = c2(m.sum(1)).sum()
    sb = c2(m.sum(0)).sum()
    tot = c2(n)
    if tot == 0:
        return 1.0
    exp = sa * sb / tot
    mx = (sa + sb) / 2
    if mx == exp:
        return 1.0
    return float((sij - exp) / (mx - exp))


def modularity(nbr, labels, weights=None):
    """Newman modularity of an undirected unweighted graph given as sorted neighbour lists."""
    m2 = sum(len(l) for l in nbr)
    if m2 == 0:
        return 0.0
    inside = {}
    deg = {}
    for i, l in enumerate(nbr):
        c = labels[i]
        deg[c] = deg.get(c, 0) + len(l)
        for j in l:
            if labels[j] == c:
                inside[c] = inside.get(c, 0) + 1
    return float(sum(inside.get(c, 0) / m2 - (d / m2) ** 2 for c, d in deg.items()))


def top_words(members, words_of, df_all, n_all, k=3):
    """Name a set of files by the words most over-represented in it (tf x idf over member counts)."""
    cnt = {}
    for i in members:
        for w in set(words_of(i)):
            cnt[w] = cnt.get(w, 0) + 1
    sc = []
    for w, c in cnt.items():
        if c < 2 and len(members) > 2:
            continue
        sc.append((-(c / len(members)) * math.log((n_all + 1) / (df_all.get(w, 0) + 1)), w))
    sc.sort()
    return [w for _, w in sc[:k]]


def file_words(f):
    ws = [w for w in (f.get('name_words') or []) if w not in STOP and len(w) > 2 and not w.isdigit()]
    return ws


# ------------------------------------------------------------------ output
def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def r4(x):
    return float(round(float(x), 4))


def overlay(G, name, rules, cols=None, edges=None, legend=None, state='measurement', extra=None):
    o = {'schema': OVERLAY_SCHEMA, 'exp': name, 'rules': rules, 'cut': G.cut,
         'input_sha256': getattr(G, 'input_sha256', ''), 'n': G.n, 'state': state,
         'key': 'file id = index into build_graph.json files of this cut; keys.json maps id -> repo@commit:path',
         'cols': cols or {}}
    if edges is not None:
        o['edges'] = edges
    if legend is not None:
        o['legend'] = legend
    if extra:
        o.update(extra)
    return o


def write_json(path, obj, compact=True):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        if compact:
            json.dump(obj, fh, separators=(',', ':'), ensure_ascii=False)
        else:
            json.dump(obj, fh, indent=1, ensure_ascii=False)
