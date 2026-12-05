"""Experiment 2: importance by PageRank, reverse PageRank, sampled betweenness and k-core."""
import random
from collections import deque

import numpy as np

from common import SEED, overlay, r4

NAME = 'importance'
RULES = 'lab-importance-v1 (pagerank d=0.85 over all resolved edges and over load edges only (no link/estate-url) tol 1e-10, dangling uniform; betweenness Brandes on 400 seeded sources; k-core undirected)'
HYPOTHESIS = ('Link-analysis ranks pick out the estate\'s load-bearing files better than counting dependents, and '
              'surface important files outside CORE_REPOS that a reader would otherwise miss.')
ALGORITHM = ('Directed graph importer -> imported (comment-url excluded). PageRank flows importance to what is used '
             '("used by important things"); reverse PageRank on the reversed graph ranks files that depend on many '
             '(orchestrators, pages). Betweenness: Brandes from 400 seeded sources, scaled n/400 (an estimate). '
             'k-core: peeling on the undirected graph. Overlay sizes are log-scaled ranks quantised 0..1000.')


def pagerank(n, edges, d=0.85, tol=1e-10, max_iter=200):
    if n == 0:
        return np.zeros(0)
    src = np.array([a for a, _ in edges], dtype=np.int64)
    dst = np.array([b for _, b in edges], dtype=np.int64)
    outdeg = np.bincount(src, minlength=n).astype(np.float64) if len(edges) else np.zeros(n)
    pr = np.full(n, 1.0 / n)
    dangling = outdeg == 0
    w = np.zeros(len(src))
    if len(src):
        w = 1.0 / outdeg[src]
    for _ in range(max_iter):
        new = np.full(n, (1 - d) / n + d * pr[dangling].sum() / n)
        if len(src):
            new += d * np.bincount(dst, weights=pr[src] * w, minlength=n)
        if np.abs(new - pr).sum() < tol:
            pr = new
            break
        pr = new
    return pr / pr.sum()


def betweenness(n, out_adj, sources):
    """Brandes (unweighted, directed) restricted to the given sources; unscaled."""
    bc = np.zeros(n)
    for s in sources:
        stack = []
        pred = {}
        sigma = {s: 1.0}
        dist = {s: 0}
        q = deque([s])
        while q:
            v = q.popleft()
            stack.append(v)
            for w in out_adj[v]:
                if w not in dist:
                    dist[w] = dist[v] + 1
                    q.append(w)
                if dist[w] == dist[v] + 1:
                    sigma[w] = sigma.get(w, 0.0) + sigma[v]
                    pred.setdefault(w, []).append(v)
        delta = {}
        while stack:
            w = stack.pop()
            for v in pred.get(w, ()):
                delta[v] = delta.get(v, 0.0) + sigma[v] / sigma[w] * (1 + delta.get(w, 0.0))
            if w != s:
                bc[w] += delta.get(w, 0.0)
    return bc


def kcore(nbr):
    """Core number of every node (lazy-heap peeling)."""
    import heapq
    n = len(nbr)
    deg = [len(l) for l in nbr]
    heap = [(d, i) for i, d in enumerate(deg)]
    heapq.heapify(heap)
    removed = [False] * n
    core = [0] * n
    k = 0
    while heap:
        d, v = heapq.heappop(heap)
        if removed[v] or d != deg[v]:
            continue
        k = max(k, d)
        core[v] = k
        removed[v] = True
        for w in nbr[v]:
            if not removed[w]:
                deg[w] -= 1
                heapq.heappush(heap, (deg[w], w))
    return core


def quant(x):
    x = np.log1p(np.asarray(x, dtype=np.float64) / max(1e-300, float(np.min(x[x > 0])) if np.any(x > 0) else 1.0))
    m = x.max() if len(x) else 0
    return [int(v) for v in np.round(1000 * x / m)] if m > 0 else [0] * len(x)


def topk(score, k):
    return [int(i) for i in sorted(range(len(score)), key=lambda i: (-score[i], i))[:k]]


def spearman(a, b):
    ra = np.argsort(np.argsort(-np.asarray(a), kind='stable'), kind='stable')
    rb = np.argsort(np.argsort(-np.asarray(b), kind='stable'), kind='stable')
    return float(np.corrcoef(ra, rb)[0, 1]) if len(a) > 1 else 1.0


def run(G, n_sources=400):
    n = G.n
    pr = pagerank(n, G.edges)
    rpr = pagerank(n, [(b, a) for a, b in G.edges])
    load = sorted({(int(e[0]), int(e[1])) for e in G.raw.get('edges', [])
                   if e[2] not in ('comment-url', 'link', 'estate-url') and e[0] != e[1]})
    prl = pagerank(n, load)
    rng = random.Random(SEED)
    active = [i for i in range(n) if G.out_adj[i]]
    src = sorted(rng.sample(active, min(n_sources, len(active)))) if active else []
    bc = betweenness(n, G.out_adj, src) * (len(active) / max(1, len(src)))
    core = kcore(G.nbr)
    indeg = np.array([len(l) for l in G.in_adj], dtype=float)
    entry = [bool(f.get('entry')) for f in G.files]
    reach = [bool(f.get('reachable')) for f in G.files]
    incore = [G.repo[i] in G.core_repos for i in range(n)]
    prod = [f.get('canonical_status') == 'production_core' for f in G.files]
    K = 50

    def profile(top):
        return {'entry': r4(np.mean([entry[i] for i in top])), 'reachable': r4(np.mean([reach[i] for i in top])),
                'core_repo': r4(np.mean([incore[i] for i in top])),
                'production_core': r4(np.mean([prod[i] for i in top]))}
    tops = {'pagerank': topk(pr, K), 'pagerank_load_only': topk(prl, K), 'reverse_pagerank': topk(rpr, K), 'betweenness': topk(bc, K),
            'in_degree': topk(indeg, K), 'kcore': topk(np.array(core) + 1e-6 * indeg, K)}
    base = {'entry': r4(np.mean(entry)), 'reachable': r4(np.mean(reach)), 'core_repo': r4(np.mean(incore)),
            'production_core': r4(np.mean(prod))}
    jac = lambda a, b: r4(len(set(a) & set(b)) / len(set(a) | set(b)))
    metrics = {
        'top50_profile': {k: profile(v) for k, v in tops.items()}, 'base_rates': base,
        'top50_overlap_jaccard': {'pagerank_vs_in_degree': jac(tops['pagerank'], tops['in_degree']),
                                  'pagerank_load_only_vs_in_degree': jac(tops['pagerank_load_only'], tops['in_degree']),
                                  'pagerank_vs_betweenness': jac(tops['pagerank'], tops['betweenness']),
                                  'reverse_pagerank_vs_pagerank': jac(tops['reverse_pagerank'], tops['pagerank'])},
        'spearman_pagerank_in_degree_over_linked': r4(spearman(pr[indeg > 0], indeg[indeg > 0])),
        'max_core': int(max(core) if core else 0), 'betweenness_sources': len(src),
        'pagerank_top50_outside_core_repos': sum(1 for i in tops['pagerank'] if not incore[i]),
    }
    surprising = [i for i in tops['pagerank'] if not incore[i]][:10]
    hub_bt = [i for i in tops['betweenness'] if not incore[i]][:5]
    metrics['surprising_pagerank_outside_core'] = [[i, G.key(i), round(float(pr[i]) * n, 2), int(indeg[i])] for i in surprising]
    metrics['betweenness_bridges_outside_core'] = [[i, G.key(i), round(float(bc[i]), 1)] for i in hub_bt]
    findings = ['high PageRank outside CORE_REPOS (x mean, in-degree %d): %s' % (int(indeg[i]), G.ref(i)) for i in surprising[:5]]
    findings += ['bridge (betweenness %.0f) outside core: %s' % (bc[i], G.ref(i)) for i in hub_bt[:3]]
    cols = {'pr': quant(pr), 'rpr': quant(rpr), 'bt': quant(bc + 0.0), 'k': core}
    size = [max(a, b) for a, b in zip(cols['pr'], cols['bt'])]
    cols['size'] = size
    ov = overlay(G, NAME, RULES, cols=cols,
                 extra={'scale': 'log1p(x / min positive) / max, x1000; size = max(pr, bt)'})
    return ov, metrics, findings
