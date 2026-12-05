"""Experiment 4: semantic map. TF-IDF over identifier words, truncated SVD (numpy), spherical k-means."""
import math
import os
from collections import Counter

import numpy as np

from common import DATA_DIR, SEED, STOP, nmi, overlay, r4, split_ident

NAME = 'semantic'
RULES = 'lab-semantic-v1 (tf-idf sublinear, df >= 3 and <= 25%%, vocab <= 4000; randomized SVD k=40, 3 power iterations, seed %d; spherical k-means k=16, k-means++; silhouette cosine on 2000 sampled files)' % SEED
HYPOTHESIS = ('The words a file defines and is named with place it in a meaning space whose clusters are coherent '
              '(silhouette well above 0) and cut across repositories, giving a map by purpose that paths do not.')
ALGORITHM = ('Words per file: name words, defined names and signatures (camelCase/snake split), identifiers from '
             'words.parquet, normalised by a small glossary (lon/lng -> longitude, ...). TF-IDF (1 + log tf) x '
             'idf, rows L2-normalised; randomized truncated SVD to 40 dimensions; spherical k-means (k=16) on the '
             'normalised reduced vectors; 2D: raw SVD components 2 and 3 (x, y) and a cluster-island map (mx, my: centroid anchors by classical MDS, files pulled to the anchors they resemble). Clusters named by their top centroid '
             'words. Agreement by NMI against role, topic, repo, and against a label permutation (chance).')

GLOSSARY = {'lng': 'longitude', 'lon': 'longitude', 'long': 'longitude', 'lat': 'latitude', 'dist': 'distance',
            'km': 'distance', 'bess': 'battery', 'batt': 'battery', 'pv': 'solar', 'ohl': 'overhead', 'sub': 'substation',
            'subs': 'substation', 'substations': 'substation', 'kv': 'voltage', 'volt': 'voltage', 'volts': 'voltage',
            'amp': 'current', 'amps': 'current', 'btn': 'button', 'el': 'element', 'elem': 'element', 'cfg': 'config',
            'conf': 'config', 'img': 'image', 'msg': 'message', 'req': 'request', 'res': 'response', 'resp': 'response',
            'ctx': 'context', 'fn': 'function', 'num': 'number', 'str': 'string', 'idx': 'index', 'coords': 'coordinate',
            'coord': 'coordinate', 'cables': 'cable', 'routes': 'route', 'maps': 'map', 'tiles': 'tile', 'layers': 'layer',
            'points': 'point', 'lines': 'line', 'nodes': 'node', 'edges': 'edge', 'files': 'file', 'prices': 'price'}
EXTRA_STOP = STOP | set('function const var let return value values item items list obj object args arg options opts '
                        'self cls init type name names text string number true false none null undefined'.split())


def file_terms(G):
    ident = {}
    wp = os.path.join(DATA_DIR, 'words.parquet')
    if os.path.exists(wp):
        import duckdb
        for repo, path, word in duckdb.sql("select repo, path, word from '%s' order by repo, path, line, word" % wp).fetchall():
            ident.setdefault((repo, path), []).append(word)
    docs = []
    for i, f in enumerate(G.files):
        ws = list(f.get('name_words') or [])
        for d in (f.get('defines') or []):
            ws += split_ident(d)
        for s in (f.get('signatures') or []):
            ws += split_ident(s)
        for w in ident.get((G.repo[i], G.path[i]), []):
            ws += split_ident(w)
        out = []
        for w in ws:
            w = GLOSSARY.get(w, w)
            if len(w) > 2 and w not in EXTRA_STOP and not w.isdigit():
                out.append(w)
        docs.append(out)
    return docs


def tfidf(docs, min_df=3, max_df_share=0.25, max_vocab=4000):
    n = len(docs)
    df = Counter()
    for d in docs:
        df.update(set(d))
    vocab = sorted((w for w, c in df.items() if c >= min_df and c <= max_df_share * n), key=lambda w: (-df[w], w))[:max_vocab]
    vocab.sort()
    vix = {w: i for i, w in enumerate(vocab)}
    X = np.zeros((n, len(vocab)), dtype=np.float64)
    for r, d in enumerate(docs):
        for w, c in Counter(d).items():
            j = vix.get(w)
            if j is not None:
                X[r, j] = (1 + math.log(c)) * math.log((1 + n) / (1 + df[w]))
    nr = np.linalg.norm(X, axis=1)
    X[nr > 0] /= nr[nr > 0, None]
    return X, vocab, nr > 0


def rsvd(X, k, seed=SEED, power=3):
    rng = np.random.default_rng(seed)
    Om = rng.standard_normal((X.shape[1], min(X.shape[1], k + 10)))
    Y = X @ Om
    for _ in range(power):
        Y, _ = np.linalg.qr(Y)
        Y = X @ (X.T @ Y)
    Q, _ = np.linalg.qr(Y)
    U, S, Vt = np.linalg.svd(Q.T @ X, full_matrices=False)
    U = Q @ U
    # sign convention: largest |loading| positive, for determinism across BLAS
    sgn = np.sign(Vt[np.arange(Vt.shape[0]), np.abs(Vt).argmax(1)])
    sgn[sgn == 0] = 1
    return U[:, :k] * sgn[:k], S[:k], Vt[:k] * sgn[:k, None]


def kmeans(Z, k, seed=SEED, iters=60):
    """Spherical k-means with k-means++ seeding. Z rows L2-normalised. Returns labels, centroids."""
    rng = np.random.default_rng(seed)
    n = len(Z)
    k = min(k, n)
    C = [Z[rng.integers(n)]]
    for _ in range(1, k):
        d = 1 - np.max(Z @ np.array(C).T, axis=1)
        d = np.maximum(d, 0) ** 2
        p = d / d.sum() if d.sum() > 0 else np.full(n, 1.0 / n)
        C.append(Z[rng.choice(n, p=p)])
    C = np.array(C)
    lab = np.full(n, -1)
    for _ in range(iters):
        new = np.argmax(Z @ C.T, axis=1)
        if np.array_equal(new, lab):
            break
        lab = new
        for c in range(k):
            m = Z[lab == c]
            if len(m):
                v = m.sum(0)
                C[c] = v / (np.linalg.norm(v) or 1)
    return lab, C


def silhouette(Z, lab, sample=2000, seed=SEED):
    """Mean silhouette, cosine distance, on a seeded sample (distances among the sample only)."""
    rng = np.random.default_rng(seed)
    idx = np.sort(rng.choice(len(Z), min(sample, len(Z)), replace=False))
    S = Z[idx]
    L = lab[idx]
    D = 1 - S @ S.T
    ks = np.unique(L)
    if len(ks) < 2:
        return 0.0
    vals = []
    for i in range(len(idx)):
        own = L == L[i]
        cnt = own.sum() - 1
        if cnt == 0:
            vals.append(0.0)
            continue
        a = (D[i, own].sum()) / cnt
        b = min(D[i, L == c].mean() for c in ks if c != L[i])
        vals.append((b - a) / max(a, b) if max(a, b) > 0 else 0.0)
    return float(np.mean(vals))


def run(G, k=16, dims=40):
    docs = file_terms(G)
    X, vocab, has = tfidf(docs)
    U, S, Vt = rsvd(X[has], dims)
    Z = U * S
    nz = np.linalg.norm(Z, axis=1)
    Zn = Z / np.where(nz > 0, nz, 1)[:, None]
    lab, C = kmeans(Zn, k)
    sil = silhouette(Zn, lab)
    rng = np.random.default_rng(SEED)
    perm = rng.permutation(lab)
    sil_perm = silhouette(Zn, perm)
    hidx = np.where(has)[0]
    roles = [G.files[i].get('role', '') for i in hidx]
    topics = [G.topic[i] for i in hidx]
    repos = [G.repo[i] for i in hidx]
    agree = {nm: {'nmi': r4(nmi(lab, ref)), 'chance_nmi': r4(nmi(perm, ref))}
             for nm, ref in (('role', roles), ('topic', topics), ('repo', repos))}
    # names from centroid in word space: mean tf-idf of members
    legend = []
    full_lab = [-1] * G.n
    for j, i in enumerate(hidx):
        full_lab[int(i)] = int(lab[j])
    Xh = X[has]
    for c in range(len(C)):
        m = lab == c
        cen = Xh[m].mean(0) if m.any() else np.zeros(len(vocab))
        top = [vocab[t] for t in np.argsort(-cen, kind='stable')[:4]]
        rc = Counter(repos[j] for j in np.where(m)[0])
        legend.append([c, ' '.join(top), int(m.sum()), len(rc), rc.most_common(1)[0][0] if rc else ''])
    x = [None] * G.n
    y = [None] * G.n
    for j, i in enumerate(hidx):
        x[int(i)] = round(float(U[j, 1] * S[1]), 4)
        y[int(i)] = round(float(U[j, 2] * S[2]), 4)
    # cluster-island map: centroid anchors by classical MDS of centroid cosine distances, each file drawn
    # towards the anchors it resembles (softmax of similarity), plus a small offset from SVD components 2-3
    Dc = 1 - C @ C.T
    J = np.eye(len(C)) - 1.0 / len(C)
    B = -0.5 * J @ (Dc ** 2) @ J
    ev, evec = np.linalg.eigh(B)
    o = np.argsort(-ev, kind='stable')[:2]
    A = evec[:, o] * np.sqrt(np.maximum(ev[o], 0))
    A = A * np.sign(A[np.abs(A).argmax(0), [0, 1]])
    sim = Zn @ C.T
    w = np.exp(30 * (sim - sim.max(1, keepdims=True)))
    w /= w.sum(1, keepdims=True)
    loc = U[:, 1:3] * S[1:3]
    loc = loc / (np.abs(loc).max(0) + 1e-12)
    M = w @ A + 0.05 * loc * (np.abs(A).max())
    mx = [None] * G.n
    my = [None] * G.n
    for j, i in enumerate(hidx):
        mx[int(i)] = round(float(M[j, 0]), 4)
        my[int(i)] = round(float(M[j, 1]), 4)
    var = (S ** 2) / max(1e-12, (X[has] ** 2).sum())
    metrics = {'files_with_words': int(has.sum()), 'vocabulary': len(vocab), 'k': k, 'svd_dims': dims,
               'explained_variance_40d': r4(var.sum()), 'explained_variance_2d_map': r4(var[1:3].sum()),
               'silhouette_cosine': r4(sil), 'silhouette_permuted_labels': r4(sil_perm), 'agreement': agree,
               'clusters_spanning_ge5_repos': sum(1 for l in legend if l[3] >= 5),
               'cluster_sizes': sorted((l[2] for l in legend), reverse=True)}
    findings = ['semantic cluster %d "%s": %d files in %d repos (top %s)' % tuple(l) for l in
                sorted(legend, key=lambda l: -l[3])[:5]]
    ov = overlay(G, NAME, RULES, cols={'x': x, 'y': y, 'mx': mx, 'my': my, 'k': full_lab},
                 legend={'k': ['id', 'top_words', 'size', 'repos', 'top_repo'], 'rows': legend})
    return ov, metrics, findings
