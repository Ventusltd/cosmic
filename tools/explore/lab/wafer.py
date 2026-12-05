"""Experiment 3: Kuiper wafer layout. Positions are computed from a permanent ordinal, never stored.

Compares, across two estate snapshots (5% of files dropped, 5% added, seeded), the displacement of the files
present in both under six layouts: three ordinal laws, one hierarchical wafer of dies, and two state-free
baselines (a sorted shelf packing like the current map view, and a force-directed layout).
"""
import hashlib
import math
import random

import numpy as np

from common import SEED, overlay, r4

NAME = 'wafer'
RULES = ('lab-wafer-v1 (law r = sqrt(key), theta = 2 pi frac(key x 2654435769 / 2^32); hash key = first 32 bits '
         'of sha256("repo/path"); dies on a hex spiral by permanent repo number, die capacity 2^ceil(log2 files); '
         'snapshot B = drop 5%% + add 5%% seeded %d; force = Fruchterman-Reingold 60 iterations, Procrustes-aligned)' % SEED)
HYPOTHESIS = ('A layout computed from a permanent key (Kuiper\'s law) keeps every unchanged file exactly where it '
              'was when the estate changes, while sorted packing and force layouts move most files; a die per '
              'repository keeps that stability and adds locality.')
ALGORITHM = ('Six laws key -> (x, y). rank_spiral: ordinal = rank of (repo, path) in the current snapshot. '
             'registry_spiral: ordinal assigned once, new files appended (Modular Star: never renumbered). '
             'hash_key: the key is the file\'s own 32-bit hash, no registry needed. wafer_dies: repo die at a '
             'hex-spiral cell given by its permanent repo number; inside the die the hash-key law. shelf: '
             'repos in sorted rows, files row-major by path (like a packed map). force: Fruchterman-Reingold '
             'from a hash-seeded start, snapshot B aligned to A by Procrustes (generous to it). Metric: mean '
             'displacement of files in both snapshots, as a share of the snapshot-A diameter.')

PHI32 = 2654435769
GOLD = 2 * math.pi * PHI32 / 2 ** 32


def key32(repo, path):
    return int(hashlib.sha256(('%s/%s' % (repo, path)).encode()).hexdigest()[:8], 16)


def law(k):
    """Kuiper's placement law for an integer key k (the ordinal)."""
    r = math.sqrt(k)
    th = 2 * math.pi * ((k * PHI32) % 2 ** 32) / 2 ** 32
    return r * math.cos(th), r * math.sin(th)


def rank_spiral(keys):
    s = sorted(keys)
    return {k: law(i) for i, k in enumerate(s)}


def registry_spiral(keys, registry):
    """registry: dict key -> ordinal, extended in place (append-only) for unseen keys in sorted order."""
    for k in sorted(set(keys) - set(registry)):
        registry[k] = len(registry)
    return {k: law(registry[k]) for k in keys}


def hash_key(keys):
    out = {}
    for k in keys:
        u = key32(*k)
        r = math.sqrt(u / 2 ** 32)
        th = 2 * math.pi * ((u * PHI32) % 2 ** 32) / 2 ** 32
        out[k] = (r * math.cos(th), r * math.sin(th))
    return out


def hex_cell(i):
    """Ordinal -> hex cell centre on an outward spiral (0 at centre, ring 1 has 6 cells, ring r has 6r)."""
    if i == 0:
        return 0.0, 0.0
    ring = 1
    while 1 + 3 * ring * (ring + 1) <= i:
        ring += 1
    j = i - (1 + 3 * ring * (ring - 1))
    side, off = divmod(j, ring)
    dirs = [(1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1)]
    q, r = dirs[4][0] * ring, dirs[4][1] * ring
    for s in range(side):
        q += dirs[s][0] * ring
        r += dirs[s][1] * ring
    q += dirs[side][0] * off
    r += dirs[side][1] * off
    return q + r / 2.0, r * math.sqrt(3) / 2


def wafer_dies(keys, repo_registry):
    for rp in sorted({k[0] for k in keys} - set(repo_registry)):
        repo_registry[rp] = len(repo_registry)
    count = {}
    for rp, _ in keys:
        count[rp] = count.get(rp, 0) + 1
    cap = {rp: 2 ** math.ceil(math.log2(max(1, c))) for rp, c in count.items()}
    maxcap = max(cap.values()) if cap else 1
    dies = {}
    for rp in count:
        cx, cy = hex_cell(repo_registry[rp])
        dies[rp] = (cx, cy, max(0.14, 0.49 * math.sqrt(cap[rp] / maxcap)))
    out = {}
    for k in keys:
        cx, cy, rad = dies[k[0]]
        u = key32(*k)
        r = rad * math.sqrt(u / 2 ** 32)
        th = 2 * math.pi * ((u * PHI32) % 2 ** 32) / 2 ** 32
        out[k] = (cx + r * math.cos(th), cy + r * math.sin(th))
    return out, dies


def shelf(keys):
    """Repos in sorted order, each a square block of files row-major by path, blocks packed in rows of width W."""
    by = {}
    for k in sorted(keys):
        by.setdefault(k[0], []).append(k)
    total = len(keys)
    W = max(1, int(math.sqrt(total) * 1.6))
    out = {}
    x0 = y0 = rowh = 0
    for rp in sorted(by):
        fs = by[rp]
        side = max(1, int(math.ceil(math.sqrt(len(fs)))))
        if x0 + side > W and x0 > 0:
            x0, y0, rowh = 0, y0 + rowh + 1, 0
        for i, k in enumerate(fs):
            out[k] = (x0 + i % side, y0 + i // side)
        x0 += side + 1
        rowh = max(rowh, side)
    return out


def force(keys, edges, iters=60):
    """Fruchterman-Reingold in numpy, start positions from each key's hash (so unchanged files start equal)."""
    keys = sorted(keys)
    ix = {k: i for i, k in enumerate(keys)}
    n = len(keys)
    pos = np.array([[((key32(*k) & 0xffff) / 65535.0) - 0.5, ((key32(*k) >> 16) / 65535.0) - 0.5] for k in keys],
                   dtype=np.float32)
    E = np.array([(ix[a], ix[b]) for a, b in edges if a in ix and b in ix], dtype=np.int64).reshape(-1, 2)
    kk = math.sqrt(1.0 / max(1, n))
    t = 0.1
    chunk = 768
    for it in range(iters):
        disp = np.zeros_like(pos)
        for s in range(0, n, chunk):
            d = pos[s:s + chunk, None, :] - pos[None, :, :]
            dist2 = (d * d).sum(-1) + np.float32(1e-9)
            disp[s:s + chunk] += np.einsum('ijk,ij->ik', d, np.float32(kk * kk) / dist2)
        if len(E):
            d = pos[E[:, 0]] - pos[E[:, 1]]
            dist = np.sqrt((d ** 2).sum(-1)) + 1e-9
            f = (d * (dist / np.float32(kk))[:, None]).astype(np.float32)
            np.add.at(disp, E[:, 0], -f)
            np.add.at(disp, E[:, 1], f)
        ln = np.sqrt((disp ** 2).sum(-1)) + 1e-9
        pos += (disp / ln[:, None] * np.minimum(ln, np.float32(t))[:, None]).astype(np.float32)
        t *= 0.95
    return {k: (float(pos[i, 0]), float(pos[i, 1])) for i, k in enumerate(keys)}


def procrustes(A, B):
    """Similarity transform mapping B onto A (rows matched). Returns transformed B."""
    ma, mb = A.mean(0), B.mean(0)
    A0, B0 = A - ma, B - mb
    U, S, Vt = np.linalg.svd(B0.T @ A0)
    R = U @ Vt
    s = S.sum() / max(1e-12, (B0 ** 2).sum())
    return s * B0 @ R + ma


def diameter(P):
    P = np.asarray(list(P))
    return float(np.sqrt(((P.max(0) - P.min(0)) ** 2).sum())) if len(P) else 1.0


def snapshots(G, seed=SEED, frac=0.05):
    keys = [(G.repo[i], G.path[i]) for i in range(G.n)]
    rng = random.Random(seed)
    drop = set(rng.sample(range(G.n), int(frac * G.n)))
    keysB = [keys[i] for i in range(G.n) if i not in drop]
    repos = [keys[i][0] for i in range(G.n)]
    added = []
    for j in range(int(frac * G.n)):
        rp = repos[rng.randrange(G.n)]
        added.append((rp, 'zz-new/%05d-%s.js' % (j, hashlib.sha256(str(j).encode()).hexdigest()[:6])))
    keysB += added
    edgesA = [(keys[a], keys[b]) for a, b in G.uedges]
    edgesB = [(keys[a], keys[b]) for a, b in G.uedges if a not in drop and b not in drop]
    same_repo = {}
    for i in range(G.n):
        if i not in drop:
            same_repo.setdefault(keys[i][0], []).append(keys[i])
    for k in added:
        pool = same_repo.get(k[0]) or [keysB[0]]
        for _ in range(2):
            edgesB.append((k, pool[rng.randrange(len(pool))]))
    return keys, keysB, edgesA, edgesB


def measure(layA, layB, edgesA, keys_common, align=False):
    A = np.array([layA[k] for k in keys_common])
    B = np.array([layB[k] for k in keys_common])
    if align:
        B = procrustes(A, B)
    dia = diameter(layA.values())
    d = np.sqrt(((A - B) ** 2).sum(1)) / dia
    allk = sorted(layA)
    P = np.array([layA[k] for k in allk])
    ix = {k: i for i, k in enumerate(allk)}
    rng = np.random.default_rng(SEED)
    ra = rng.integers(0, len(allk), 20000)
    rb = rng.integers(0, len(allk), 20000)
    rnd = np.sqrt(((P[ra] - P[rb]) ** 2).sum(1)).mean()
    ea = np.array([ix[a] for a, b in edgesA])
    eb = np.array([ix[b] for a, b in edgesA])
    el = np.sqrt(((P[ea] - P[eb]) ** 2).sum(1)).mean() if len(ea) else 0.0
    return {'mean_displacement': r4(d.mean()), 'p95_displacement': r4(np.percentile(d, 95)),
            'share_moved_over_1pct': r4((d > 0.01).mean()),
            'edge_length_vs_random_pair': r4(el / rnd) if rnd > 0 else None}


def run(G):
    keysA, keysB, edgesA, edgesB = snapshots(G)
    common = sorted(set(keysA) & set(keysB))
    reg = {}
    regA = registry_spiral(keysA, reg)
    regB = registry_spiral(keysB, reg)
    rreg = {}
    diesA, dA = wafer_dies(keysA, rreg)
    diesB, _ = wafer_dies(keysB, rreg)
    lay = {
        'rank_spiral': (rank_spiral(keysA), rank_spiral(keysB), False),
        'registry_spiral': (regA, regB, False),
        'hash_key': (hash_key(keysA), hash_key(keysB), False),
        'wafer_dies': (diesA, diesB, False),
        'shelf': (shelf(keysA), shelf(keysB), False),
        'force': (force(keysA, edgesA), force(keysB, edgesB), True),
    }
    res = {nm: measure(a, b, edgesA, common, align) for nm, (a, b, align) in lay.items()}
    metrics = {'files_A': len(keysA), 'files_B': len(keysB), 'unchanged': len(common), 'layouts': res}
    findings = ['%s: mean displacement %.4f of diameter, %.1f%% of unchanged files moved >1%%, edge/random length %.3f'
                % (nm, m['mean_displacement'], 100 * m['share_moved_over_1pct'], m['edge_length_vs_random_pair'] or 0)
                for nm, m in res.items()]
    keys = [(G.repo[i], G.path[i]) for i in range(G.n)]
    rs = lay['rank_spiral'][0]
    fo = lay['force'][0]
    cols = {'wx': [round(diesA[k][0], 4) for k in keys], 'wy': [round(diesA[k][1], 4) for k in keys],
            'hx': [round(lay['hash_key'][0][k][0], 4) for k in keys], 'hy': [round(lay['hash_key'][0][k][1], 4) for k in keys],
            'sx': [round(rs[k][0], 2) for k in keys], 'sy': [round(rs[k][1], 2) for k in keys],
            'fx': [round(fo[k][0], 4) for k in keys], 'fy': [round(fo[k][1], 4) for k in keys]}
    legend = {'dies': ['repo', 'repo_number', 'cx', 'cy', 'radius'],
              'rows': [[rp, rreg[rp], round(dA[rp][0], 4), round(dA[rp][1], 4), round(dA[rp][2], 4)] for rp in sorted(dA)]}
    ov = overlay(G, NAME, RULES, cols=cols, legend=legend,
                 extra={'note': 'positions are computed from the key, never stored; recompute with lab/wafer.py law()'})
    return ov, metrics, findings
