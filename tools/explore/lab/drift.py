"""Experiment 5: duplication and drift from Vedic structural fingerprints."""
import os
import re
from collections import Counter

from common import VEDIC_UNITS, overlay, r4

NAME = 'drift'
RULES = ('lab-drift-v1 (units with >= 20 tokens; struct_hash in > 30 files dropped as boilerplate; near-copy = '
         'Jaccard of struct_hash sets >= 0.5 with >= 3 shared units; family = connected component; canonical = '
         'core repo > reachable > most dependents > newest path timestamp > lowest id)')
HYPOTHESIS = ('Structural fingerprints find families of near-identical files across repositories that blob identity '
              'misses, and most unreached files in such families have a reachable copy, which makes them the '
              'safest review candidates.')
ALGORITHM = ('Vedic units.parquet (one row per function/class: struct_hash = token stream with identifiers, numbers '
             'and strings abstracted) joined to Explore Code files by repo + path. Each file becomes the set of its '
             'struct hashes; an inverted index counts shared hashes per file pair; pairs above the threshold are '
             'joined by union-find into families. In each family one canonical copy is chosen by a fixed order; '
             'every other member gets a drift edge to it. All families are CANDIDATES for review, never deletions.')

TS = re.compile(r'(20\d{6}(?:\d{2,4})?)')


def load_units(path=VEDIC_UNITS):
    if not os.path.exists(path):
        return [], ''
    import duckdb
    rows = duckdb.sql("select repo, path, struct_hash, commit from '%s' where n_tokens >= 20 order by repo, path, line_from" % path).fetchall()
    return rows, path


def families(sets, min_jac=0.5, min_shared=3, max_df=30):
    """sets: dict id -> set(hash). Returns (pairs {(a,b): (shared, jaccard)}, families [sorted member lists])."""
    inv = {}
    for i in sorted(sets):
        for h in sets[i]:
            inv.setdefault(h, []).append(i)
    pc = Counter()
    for h in sorted(inv):
        mem = inv[h]
        if len(mem) < 2 or len(mem) > max_df:
            continue
        for x in range(len(mem)):
            for y in range(x + 1, len(mem)):
                pc[(mem[x], mem[y])] += 1
    pairs = {}
    for (a, b), s in pc.items():
        u = len(sets[a] | sets[b])
        j = s / u if u else 0
        if j >= min_jac and s >= min_shared:
            pairs[(a, b)] = (s, j)
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for a, b in sorted(pairs):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)
    fam = {}
    for x in sorted(parent):
        fam.setdefault(find(x), []).append(x)
    return pairs, sorted((sorted(v) for v in fam.values()), key=lambda v: (-len(v), v[0]))


def canonical(G, members):
    def key(i):
        f = G.files[i]
        ts = TS.findall(G.path[i])
        return (G.repo[i] in G.core_repos, bool(f.get('reachable')), len(f.get('dependents') or []),
                max(ts) if ts else '', -i)
    return max(members, key=key)


def run(G):
    rows, src = load_units()
    ix = {(G.repo[i], G.path[i]): i for i in range(G.n)}
    sets = {}
    commits = {}
    for repo, path, h, commit in rows:
        i = ix.get((repo, path))
        if i is not None:
            sets.setdefault(i, set()).add(h)
            commits[repo] = commit
    pairs, fams = families(sets)
    jac = {}
    for (a, b), (s, j) in pairs.items():
        jac[(a, b)] = j

    def jab(a, b):
        if (min(a, b), max(a, b)) in jac:
            return jac[(min(a, b), max(a, b))]
        u = len(sets[a] | sets[b])
        return len(sets[a] & sets[b]) / u if u else 0.0
    fam_id = [-1] * G.n
    canon = [-1] * G.n
    edges = []
    legend = []
    for fid, mem in enumerate(fams):
        c = canonical(G, mem)
        for i in mem:
            fam_id[i] = fid
            canon[i] = c
            if i != c:
                edges += [i, c, int(round(1000 * jab(i, c)))]
        legend.append([fid, len(mem), len({G.repo[i] for i in mem}), c])
    reach = [bool(f.get('reachable')) for f in G.files]
    unreached_in_vedic = [i for i in sets if not reach[i]]
    unreached = [i for i in range(G.n) if not reach[i]]
    safe = sorted(i for i in unreached if fam_id[i] >= 0 and any(reach[j] for j in fams[fam_id[i]]))
    known = {(i, f.get('duplicate_of')) for i, f in enumerate(G.files) if f.get('duplicate_of') is not None}
    known_any = {i for i, _ in known}
    in_fam = [i for i in range(G.n) if fam_id[i] >= 0]
    cross = sum(1 for l in legend if l[2] > 1)
    drifted = sum(1 for k in range(0, len(edges), 3) if edges[k + 2] < 1000)
    metrics = {
        'vedic_source': src, 'vedic_commits_seen': len(commits), 'files_with_fingerprints': len(sets),
        'exact_blob_duplicates_in_cut': len(G.files) - len({G.blob.get((G.repo[i], G.path[i])) or i for i in range(G.n)}),
        'near_copy_pairs': len(pairs), 'families': len(fams), 'files_in_families': len(in_fam),
        'cross_repo_families': cross, 'largest_families': [l[1] for l in legend[:8]],
        'drift_edges': len(edges) // 3, 'drifted_copies_jaccard_below_1': drifted,
        'unreached_files': len(unreached), 'unreached_with_fingerprints': len(unreached_in_vedic),
        'unreached_with_reachable_near_copy': len(safe),
        'share_of_unreached_with_reachable_copy': r4(len(safe) / max(1, len(unreached))),
        'share_of_fingerprinted_unreached_with_reachable_copy': r4(len(safe) / max(1, len(unreached_in_vedic))),
        'build_duplicate_of_marked': len(known_any),
        'family_members_not_marked_duplicate_by_build': sum(1 for i in in_fam if i != canon[i] and i not in known_any),
    }
    findings = []
    for l in legend[:5]:
        findings.append('family %d: %d files in %d repos, canonical CANDIDATE %s' % (l[0], l[1], l[2], G.ref(l[3])))
    for i in safe[:5]:
        findings.append('review CANDIDATE (unreached, reachable near-copy %s): %s' % (G.key(canon[i]), G.ref(i)))
    ov = overlay(G, NAME, RULES, cols={'fam': fam_id, 'canon': canon}, edges=edges,
                 legend={'fam': ['id', 'size', 'repos', 'canonical_file'], 'rows': legend,
                         'edges': 'flat [copy, canonical, jaccard x1000, ...]'},
                 state='CANDIDATE', extra={'safe_review': safe})
    return ov, metrics, findings
