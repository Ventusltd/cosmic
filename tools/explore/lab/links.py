"""Experiment 6: missing links and journey gaps by link prediction. Every proposal is a CANDIDATE."""
import math
import random
from collections import Counter

import numpy as np

from common import SEED, adjacency, file_words, overlay, r4

NAME = 'links'
RULES = ('lab-links-v1 (hold out 10%% of undirected edges, seed %d; common neighbours, Jaccard, Adamic-Adar, '
         'shared data items (idf, items in <= 60 files, producer->consumer by file name); journey gap score = '
         'Adamic-Adar + data + 0.5 x name-word Jaccard)' % SEED)
HYPOTHESIS = ('Neighbourhood link prediction recovers held-out real references far above chance, and the same '
              'scores propose plausible CANDIDATE connections between journey steps that have no code link today.')
ALGORITHM = ('Undirected resolved graph (comment-url excluded). 10% of edges are hidden; on the remaining graph every '
             'pair at distance two is scored by common neighbours (CN), Jaccard, Adamic-Adar (AA: sum of 1/log '
             'degree of shared neighbours); pairs sharing a specific data item (a named file or data source in '
             'data_contracts, idf-weighted; producer out -> consumer in by file name) get a data score. Precision@k '
             'counts hidden edges among the top k proposals; AUC compares hidden edges with random non-edges. For '
             'journeys B and C, every pair across adjacent steps with zero links is scored on the full graph and the '
             'top 5 per gap are published as CANDIDATE links with their evidence.')


def data_items(G, max_df=60):
    raw = []
    for f in G.files:
        dc = f.get('data_contracts') or {}
        items = set()
        for side in ('in', 'out'):
            for x in dc.get(side) or []:
                x = x.strip()
                if x.startswith('data source:'):
                    items.add((side, 'src:' + x.split(':', 1)[1].strip().lower()))
                elif ' file ' in x and '.' in x.split()[-1]:
                    items.add((side, 'file:' + x.split()[-1].lower()))
        raw.append(items)
    df = Counter()
    for s in raw:
        df.update({it for _, it in s})
    n = len(G.files)
    idf = {it: math.log((n + 1) / (c + 1)) for it, c in df.items() if c >= 2 and c <= max_df}
    ins = [{it for side, it in s if it in idf and side == 'in'} for s in raw]
    outs = [{it for side, it in s if it in idf and side == 'out'} for s in raw]
    return ins, outs, idf


def data_score(a, b, ins, outs, idf):
    shared = (ins[a] & ins[b]) | (outs[a] & ins[b]) | (outs[b] & ins[a])
    return sum(idf[x] for x in shared), sorted(shared)


def two_hop(nbr):
    """dict (a, b) a < b -> (cn, aa) over pairs at distance two that are not adjacent."""
    deg = [len(l) for l in nbr]
    sc = {}
    for z in range(len(nbr)):
        l = nbr[z]
        if len(l) < 2:
            continue
        w = 1.0 / math.log(deg[z])
        for x in range(len(l)):
            a = l[x]
            for y in range(x + 1, len(l)):
                b = l[y]
                k = (a, b)
                cn, aa = sc.get(k, (0, 0.0))
                sc[k] = (cn + 1, aa + w)
    adj = [set(l) for l in nbr]
    return {k: v for k, v in sc.items() if k[1] not in adj[k[0]]}


def precision_at(ranked, hidden, ks):
    out = {}
    for k in ks:
        top = ranked[:k]
        out[str(k)] = r4(sum(1 for p in top if p in hidden) / max(1, len(top)))
    return out


def run(G, hold=0.10):
    rng = random.Random(SEED)
    E = list(G.uedges)
    hidden = set(rng.sample(E, int(hold * len(E))))
    train = [e for e in E if e not in hidden]
    nbr = adjacency(G.n, train)
    deg = [len(l) for l in nbr]
    sc = two_hop(nbr)
    ins, outs, idf = data_items(G)
    # data pairs (inverted index over items)
    inv = {}
    for i in range(G.n):
        for it in ins[i] | outs[i]:
            inv.setdefault(it, []).append(i)
    dpairs = {}
    trainset = set(train)
    for it in sorted(inv):
        mem = inv[it]
        for x in range(len(mem)):
            for y in range(x + 1, len(mem)):
                k = (mem[x], mem[y])
                if k not in trainset and k not in dpairs:
                    dpairs[k] = data_score(k[0], k[1], ins, outs, idf)[0]
    cand = set(sc) | {k for k, v in dpairs.items() if v > 0}
    dirs = {i: G.path[i].rsplit('/', 1)[0] if '/' in G.path[i] else '' for i in range(G.n)}

    def feats(k):
        cn, aa = sc.get(k, (0, 0.0))
        u = deg[k[0]] + deg[k[1]] - cn
        return cn, (cn / u if u else 0.0), aa, dpairs.get(k, 0.0)
    F = {k: feats(k) for k in cand}
    order = sorted(cand)
    scorers = {
        'common_neighbours': lambda f, k: f[0],
        'jaccard': lambda f, k: f[1],
        'adamic_adar': lambda f, k: f[2],
        'data_items': lambda f, k: f[3],
        'adamic_adar_plus_data': lambda f, k: f[2] + f[3],
        'same_folder_then_aa': lambda f, k: (1000 if (G.repo[k[0]] == G.repo[k[1]] and dirs[k[0]] == dirs[k[1]]) else 0) + f[2],
    }
    ks = [100, 500, len(hidden)]
    res = {}
    nrand = np.random.default_rng(SEED)
    neg = []
    allset = set(E)
    while len(neg) < 3000:
        a, b = sorted(int(x) for x in nrand.integers(0, G.n, 2))
        if a != b and (a, b) not in allset:
            neg.append((a, b))
    hid = sorted(hidden)
    for nm, fn in scorers.items():
        ranked = sorted(order, key=lambda k: (-fn(F[k], k), k))
        ranked = [k for k in ranked if fn(F[k], k) > 0]
        pos_s = np.array([fn(F[k], k) if k in F else 0.0 for k in hid])
        neg_s = np.array([fn(F[k], k) if k in F else 0.0 for k in neg])
        auc = ((pos_s[:, None] > neg_s[None, :]).mean() + 0.5 * (pos_s[:, None] == neg_s[None, :]).mean())
        res[nm] = {'precision_at': precision_at(ranked, hidden, ks), 'auc': r4(auc),
                   'hidden_recoverable_share': r4(sum(1 for k in hid if fn(F.get(k, (0, 0, 0, 0)), k) > 0) / max(1, len(hid)))}
    density = len(hidden) / max(1, G.n * (G.n - 1) / 2 - len(train))
    # journey gaps on the full graph
    full_sc = two_hop(G.nbr)
    words = [set(file_words(f)) | {w.lower() for w in (f.get('defines') or [])} for f in G.files]
    wdf = Counter()
    for ws in words:
        wdf.update(ws)
    generic = {'github', 'workflows', 'workflow', 'import', 'main', 'num', 'strip', 'yml', 'yaml', 'tools', 'tool'}
    words = [{w for w in ws if wdf[w] <= 0.01 * G.n and w not in generic} for ws in words]
    proposals = []
    gaps = []
    for j in G.raw.get('journeys', []):
        if j.get('id') not in ('b', 'c'):
            continue
        steps = {s['label']: s for s in j['steps']}
        for ln in j.get('links', []):
            if ln.get('count', 0) != 0:
                continue
            A = step_files(G, steps.get(ln['from']))
            B = step_files(G, steps.get(ln['to']))
            gap = {'journey': j['id'], 'from': ln['from'], 'to': ln['to'], 'files_from': len(A), 'files_to': len(B),
                   'proposals': 0}
            best = []
            for a in A:
                for b in B:
                    if a == b:
                        continue
                    k = (min(a, b), max(a, b))
                    cn, aa = full_sc.get(k, (0, 0.0))
                    ds, shared = data_score(a, b, ins, outs, idf)
                    u = words[a] | words[b]
                    wj = len(words[a] & words[b]) / len(u) if u else 0.0
                    s = aa + ds + 0.5 * wj
                    if s > 0 and (aa > 0 or ds > 0 or wj >= 0.2):
                        best.append((-s, a, b, cn, aa, shared, sorted(words[a] & words[b])[:6]))
            best.sort()
            seen = set()
            per_file = Counter()
            for s, a, b, cn, aa, shared, sw in best:
                if len(seen) >= 5:
                    break
                if (a, b) in seen or per_file[a] >= 2 or per_file[b] >= 2:
                    continue
                seen.add((a, b))
                per_file[a] += 1
                per_file[b] += 1
                proposals.append({'state': 'CANDIDATE', 'journey': j['id'], 'gap': '%s -> %s' % (ln['from'], ln['to']),
                                  'from': a, 'to': b, 'from_key': G.key(a), 'to_key': G.key(b), 'score': round(-s, 3),
                                  'common_neighbours': cn, 'adamic_adar': round(aa, 3), 'shared_data': shared,
                                  'shared_words': sw})
            gap['proposals'] = len(seen)
            gaps.append(gap)
    metrics = {'edges': len(E), 'hidden': len(hidden), 'candidate_pairs_scored': len(cand),
               'chance_precision': float('%.3g' % density), 'scorers': res, 'journey_gaps': gaps,
               'journey_candidates': len(proposals)}
    findings = ['CANDIDATE %s gap %s: %s -> %s (score %.2f; shared data %s; words %s)' %
                (p['journey'], p['gap'], p['from_key'], p['to_key'], p['score'], ','.join(p['shared_data']) or '-',
                 ','.join(p['shared_words']) or '-') for p in proposals[:8]]
    # overlay: top predicted links on the full graph (AA + data) plus journey candidates
    full_cand = set(full_sc)
    top = sorted(full_cand, key=lambda k: (-(full_sc[k][1] + data_score(k[0], k[1], ins, outs, idf)[0]), k))[:300]
    edges = []
    for k in top:
        edges += [k[0], k[1], int(round(100 * (full_sc[k][1])))]
    jedges = []
    for p in proposals:
        jedges += [p['from'], p['to'], int(round(100 * p['score']))]
    ov = overlay(G, NAME, RULES, cols={}, edges=edges, state='CANDIDATE',
                 extra={'edges_format': 'flat [a, b, score x100]; undirected; top 300 by Adamic-Adar + data',
                        'journey_edges': jedges, 'journey_proposals': proposals})
    return ov, metrics, findings


def step_files(G, step):
    if not step:
        return []
    out = set()
    for loc in step.get('locations') or []:
        rp, folder = loc.get('repo'), (loc.get('folder') or '').strip('/')
        for i in range(G.n):
            if G.repo[i] == rp and (not folder or G.path[i].startswith(folder + '/')):
                out.add(i)
    for k in ('entry_files', 'key_files'):
        out.update(int(x) for x in step.get(k) or [])
    return sorted(out)
