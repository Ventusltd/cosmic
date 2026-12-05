"""Experiment 7: pipeline inference from structure alone (Tarjan SCC condensation + longest-path layering)."""
from collections import Counter

from common import nmi, overlay, r4

NAME = 'pipeline'
RULES = ('lab-pipeline-v1 (load edges = all resolved kinds except comment-url and navigation link; Tarjan SCC; '
         'height = longest path to a leaf, depth = longest path from a top importer in the condensation; '
         'p = height / (height + depth); p >= 0.67 output, p <= 0.33 ingest, else transform; isolated unknown)')
HYPOTHESIS = ('The position of a file in the load DAG (how far it is from the leaves it uses and the pages that load '
              'it) predicts the rule-based ingest -> transform -> output stage, so structure can fill stage '
              '"unknown" and order the pipeline view.')
ALGORITHM = ('Directed edges importer -> imported, without comment-url (not a load) and link (navigation between '
             'pages, which makes cycles that are not data flow). Strongly connected components by an iterative '
             'Tarjan; the condensation is a DAG; longest paths up and down by dynamic programming in topological '
             'order. Leaves (height 0) are the data end, top importers the output end. Agreement with the rule '
             'stage by accuracy, NMI and a confusion table, against the majority-class baseline.')

STAGES = ['ingest', 'transform', 'output', 'unknown']


def tarjan(n, out_adj):
    """Iterative Tarjan. Returns comp id per node; components numbered in reverse topological order
    (a component's successors have smaller ids)."""
    index = [-1] * n
    low = [0] * n
    onst = [False] * n
    comp = [-1] * n
    st = []
    idx = 0
    nc = 0
    for s in range(n):
        if index[s] != -1:
            continue
        work = [(s, 0)]
        index[s] = low[s] = idx
        idx += 1
        st.append(s)
        onst[s] = True
        while work:
            v, pi = work[-1]
            if pi < len(out_adj[v]):
                work[-1] = (v, pi + 1)
                w = out_adj[v][pi]
                if index[w] == -1:
                    index[w] = low[w] = idx
                    idx += 1
                    st.append(w)
                    onst[w] = True
                    work.append((w, 0))
                elif onst[w]:
                    low[v] = min(low[v], index[w])
            else:
                work.pop()
                if work:
                    u = work[-1][0]
                    low[u] = min(low[u], low[v])
                if low[v] == index[v]:
                    while True:
                        w = st.pop()
                        onst[w] = False
                        comp[w] = nc
                        if w == v:
                            break
                    nc += 1
    return comp, nc


def layers(n, out_adj):
    comp, nc = tarjan(n, out_adj)
    succ = [set() for _ in range(nc)]
    for v in range(n):
        for w in out_adj[v]:
            if comp[v] != comp[w]:
                succ[comp[v]].add(comp[w])
    height = [0] * nc
    for c in range(nc):                     # successors have smaller ids: increasing order is bottom-up
        if succ[c]:
            height[c] = 1 + max(height[d] for d in succ[c])
    depth = [0] * nc
    for c in range(nc - 1, -1, -1):          # top-down
        for d in succ[c]:
            depth[d] = max(depth[d], depth[c] + 1)
    return comp, nc, height, depth


def run(G):
    kinds = {}
    out_adj = [[] for _ in range(G.n)]
    seen = set()
    for e in G.raw.get('edges', []):
        a, b, k = int(e[0]), int(e[1]), e[2]
        kinds[k] = kinds.get(k, 0) + 1
        if k in ('comment-url', 'link') or a == b or (a, b) in seen:
            continue
        seen.add((a, b))
        out_adj[a].append(b)
    for l in out_adj:
        l.sort()
    comp, nc, height, depth = layers(G.n, out_adj)
    csize = Counter(comp)
    deg = [len(out_adj[i]) for i in range(G.n)]
    indeg = Counter(b for l in out_adj for b in l)
    inferred = []
    pval = []
    for i in range(G.n):
        h, d = height[comp[i]], depth[comp[i]]
        if deg[i] == 0 and indeg[i] == 0:
            inferred.append('unknown')
            pval.append(-1)
            continue
        p = h / (h + d) if h + d else 0.5
        pval.append(int(round(100 * p)))
        inferred.append('output' if p >= 0.67 else 'ingest' if p <= 0.33 else 'transform')
    rule = [f.get('stage', 'unknown') for f in G.files]
    linked = [i for i in range(G.n) if inferred[i] != 'unknown']
    known = [i for i in linked if rule[i] != 'unknown']
    acc = sum(1 for i in known if inferred[i] == rule[i]) / max(1, len(known))
    maj = Counter(rule[i] for i in known).most_common(1)[0] if known else ('', 0)
    conf = {r: dict(Counter(inferred[i] for i in known if rule[i] == r)) for r in STAGES[:3]}
    mean_p = {r: r4(sum(pval[i] for i in linked if rule[i] == r) / max(1, sum(1 for i in linked if rule[i] == r)) / 100)
              for r in STAGES}
    unk_fill = Counter(inferred[i] for i in linked if rule[i] == 'unknown')
    big = sorted(((s, c) for c, s in csize.items() if s > 1), reverse=True)
    rep = {}
    for i in range(G.n):
        rep.setdefault(comp[i], i)
    metrics = {
        'load_edges': sum(deg), 'sccs': nc, 'cyclic_sccs': len(big), 'files_in_cycles': sum(s for s, _ in big),
        'largest_cycles': [[s, G.key(rep[c])] for s, c in big[:5]],
        'max_height': max(height) if height else 0, 'max_depth': max(depth) if depth else 0,
        'linked_files': len(linked), 'linked_with_rule_stage': len(known),
        'accuracy_vs_rule_stage': r4(acc), 'majority_baseline': [maj[0], r4(maj[1] / max(1, len(known)))],
        'nmi_vs_rule_stage': r4(nmi([inferred[i] for i in known], [rule[i] for i in known])),
        'confusion_rule_to_inferred': conf, 'mean_position_by_rule_stage(1=top importer, 0=leaf)': mean_p,
        'rule_unknown_filled_by_structure': dict(unk_fill),
    }
    findings = ['cycle of %d files around %s' % (s, G.ref(rep[c])) for s, c in big[:3]]
    findings.append('rule stage "unknown" with a structural layer (CANDIDATE stage): %s' % dict(unk_fill))
    ov = overlay(G, NAME, RULES,
                 cols={'h': [height[comp[i]] for i in range(G.n)], 'd': [depth[comp[i]] for i in range(G.n)],
                       'p': pval, 'st': [STAGES.index(s) for s in inferred],
                       'scc': [comp[i] if csize[comp[i]] > 1 else -1 for i in range(G.n)]},
                 legend={'st': STAGES}, extra={'note': 'st is a structural CANDIDATE stage; the rule stage stays authoritative'})
    return ov, metrics, findings
