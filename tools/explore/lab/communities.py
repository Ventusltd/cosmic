"""Experiment 1: communities by modularity (Louvain) and label propagation."""
import random
from collections import Counter

from common import (SEED, ari, file_words, modularity, nmi, overlay, r4, top_words)

NAME = 'communities'
RULES = 'lab-communities-v1 (louvain resolution 1.0, seeded node order %d; label propagation async, ties -> smallest label, 60 sweeps max)' % SEED
HYPOTHESIS = ('Communities found from resolved references alone recover structure that repositories and topics '
              'do not already give (cross-repository working sets), with modularity well above the repo partition.')
ALGORITHM = ('Undirected graph of resolved edges (comment-url excluded). Louvain: local moving by modularity gain '
             'in a seeded order, then aggregation, repeated until no gain. Label propagation: each node takes the '
             'most frequent neighbour label. Isolated files get no community (-1). Agreement with topic, repo and '
             'role by NMI and ARI over files with at least one edge. Names: the three name words most '
             'over-represented in the community (tf x idf).')


def louvain(n, uedges, seed=SEED, resolution=1.0, max_levels=12):
    """Return a list of community labels (0..k-1, numbered by first appearance in node order)."""
    adj = [dict() for _ in range(n)]
    for a, b in uedges:
        if a == b:
            continue
        adj[a][b] = adj[a].get(b, 0.0) + 1.0
        adj[b][a] = adj[b].get(a, 0.0) + 1.0
    k = [sum(d.values()) for d in adj]
    m2 = sum(k)
    member = list(range(n))           # original node -> current super node
    if m2 == 0:
        return list(range(n))
    rng = random.Random(seed)
    for _level in range(max_levels):
        nn = len(adj)
        comm = list(range(nn))
        tot = list(k)
        order = list(range(nn))
        rng.shuffle(order)
        moved_any = False
        improved = True
        sweeps = 0
        while improved and sweeps < 50:
            improved = False
            sweeps += 1
            for i in order:
                ci = comm[i]
                ki = k[i]
                links = {}
                for j, w in adj[i].items():
                    if j != i:
                        links[comm[j]] = links.get(comm[j], 0.0) + w
                tot[ci] -= ki
                best_c = ci
                best_gain = links.get(ci, 0.0) - resolution * tot[ci] * ki / m2
                for c in sorted(links):
                    gain = links[c] - resolution * tot[c] * ki / m2
                    if gain > best_gain + 1e-12:
                        best_gain, best_c = gain, c
                tot[best_c] += ki
                if best_c != ci:
                    comm[i] = best_c
                    improved = True
                    moved_any = True
        if not moved_any:
            break
        relabel = {}
        for i in range(nn):
            if comm[i] not in relabel:
                relabel[comm[i]] = len(relabel)
        new_n = len(relabel)
        new_adj = [dict() for _ in range(new_n)]
        new_k = [0.0] * new_n
        for i in range(nn):
            ci = relabel[comm[i]]
            new_k[ci] += k[i]
            for j, w in adj[i].items():
                cj = relabel[comm[j]]
                new_adj[ci][cj] = new_adj[ci].get(cj, 0.0) + w
        member = [relabel[comm[s]] for s in member]
        if new_n == nn:
            break
        adj, k = new_adj, new_k
    relabel = {}
    out = []
    for s in member:
        if s not in relabel:
            relabel[s] = len(relabel)
        out.append(relabel[s])
    return out


def label_propagation(nbr, seed=SEED, sweeps=60):
    n = len(nbr)
    lab = list(range(n))
    rng = random.Random(seed)
    order = list(range(n))
    for _ in range(sweeps):
        rng.shuffle(order)
        changed = 0
        for i in order:
            if not nbr[i]:
                continue
            c = Counter(lab[j] for j in nbr[i])
            top = max(c.values())
            best = min(l for l, v in c.items() if v == top)
            if lab[i] in c and c[lab[i]] == top:
                best = lab[i]          # keep own label on ties: converges
            if best != lab[i]:
                lab[i] = best
                changed += 1
        if not changed:
            break
    return lab


def by_size(labels, active):
    """Renumber communities by size (largest 0); inactive (isolated) files get -1."""
    cnt = Counter(labels[i] for i in range(len(labels)) if active[i])
    order = sorted(cnt, key=lambda c: (-cnt[c], min(i for i in range(len(labels)) if labels[i] == c)))
    ren = {c: r for r, c in enumerate(order)}
    return [ren[labels[i]] if active[i] else -1 for i in range(len(labels))]


def run(G):
    active = [len(l) > 0 for l in G.nbr]
    lv = by_size(louvain(G.n, G.uedges), active)
    lp = by_size(label_propagation(G.nbr), active)
    idx = [i for i in range(G.n) if active[i]]
    # isolated files count as their own singleton for modularity (they contribute nothing)
    lv_full = [lv[i] if lv[i] >= 0 else 10 ** 6 + i for i in range(G.n)]
    lp_full = [lp[i] if lp[i] >= 0 else 10 ** 6 + i for i in range(G.n)]
    q_lv = modularity(G.nbr, lv_full)
    q_lp = modularity(G.nbr, lp_full)
    q_repo = modularity(G.nbr, G.repo)
    q_topic = modularity(G.nbr, G.topic)
    sub = lambda arr: [arr[i] for i in idx]
    roles = [f.get('role', '') for f in G.files]
    agree = {}
    for nm, part in (('louvain', lv), ('label_propagation', lp)):
        agree[nm] = {t: {'nmi': r4(nmi(sub(part), sub(ref))), 'ari': r4(ari(sub(part), sub(ref)))}
                     for t, ref in (('topic', G.topic), ('repo', G.repo), ('role', roles))}
    agree['louvain_vs_label_propagation'] = {'nmi': r4(nmi(sub(lv), sub(lp))), 'ari': r4(ari(sub(lv), sub(lp)))}
    sizes = Counter(c for c in lv if c >= 0)
    sz = sorted(sizes.values(), reverse=True)
    # names
    df = Counter()
    for f in G.files:
        df.update(set(file_words(f)))
    members = {}
    for i, c in enumerate(lv):
        if c >= 0:
            members.setdefault(c, []).append(i)
    legend = []
    cross = 0
    for c in sorted(members):
        mem = members[c]
        words = top_words(mem, lambda i: file_words(G.files[i]), df, G.n)
        rc = Counter(G.repo[i] for i in mem)
        top_repo, top_n = rc.most_common(1)[0]
        if len(rc) > 1 and top_n / len(mem) < 0.8:
            cross += 1
        hub = max(mem, key=lambda i: (len(G.nbr[i]), -i))
        legend.append([c, ' '.join(words) or top_repo, len(mem), top_repo, round(top_n / len(mem), 3), len(rc), hub])
    cross_examples = [l for l in legend if l[5] > 1 and l[4] < 0.8 and l[2] >= 8][:8]
    metrics = {
        'files_with_edges': len(idx), 'isolated_files': G.n - len(idx),
        'undirected_edges': len(G.uedges),
        'modularity': {'louvain': r4(q_lv), 'label_propagation': r4(q_lp), 'repo_partition': r4(q_repo),
                       'topic_partition': r4(q_topic)},
        'agreement': agree,
        'louvain_communities': len(sizes), 'label_propagation_communities': len(set(c for c in lp if c >= 0)),
        'size_distribution': {'largest': sz[:10], 'median': sz[len(sz) // 2] if sz else 0,
                              'singletons_or_pairs': sum(1 for s in sz if s <= 2),
                              'share_in_top10': r4(sum(sz[:10]) / max(1, sum(sz)))},
        'cross_repo_communities_ge8_files': sum(1 for l in legend if l[5] > 1 and l[4] < 0.8 and l[2] >= 8),
        'cross_repo_communities_any': cross,
    }
    findings = []
    for l in cross_examples[:5]:
        findings.append('community %d "%s": %d files across %d repos (top %s %.0f%%), hub %s' %
                        (l[0], l[1], l[2], l[5], l[3], 100 * l[4], G.ref(l[6])))
    ov = overlay(G, NAME, RULES, cols={'c': lv, 'lp': lp},
                 legend={'c': ['id', 'label', 'size', 'top_repo', 'top_repo_share', 'repos', 'hub_file'],
                         'rows': legend})
    return ov, metrics, findings
