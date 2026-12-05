#!/usr/bin/env python3
"""Code chess board: assigns 32 code communities to the 32 chess pieces (writes board.json, CONTRACT.md v1).

Usage: python tools/explore/chess/board.py [--graph build_graph.json] [--lab communities.json] [--out board.json]

Evidence only: every number comes from build_graph.json (files, edges, repos[].core, canonical_status,
role, reachable, name_words) or from the lab communities overlay. Nothing is invented.

Rules (deterministic; no clocks, no randomness):

1. Graph. Resolved edges of build_graph.json, excluding kind 'comment-url' (a mention, not a load),
   self-loops dropped, duplicates merged. Direction: importer -> imported file.
2. Communities. If --lab names a file that exists, is an explore-lab-overlay-v1 'communities'
   overlay and has the same cut and file count as build_graph.json, its Louvain column 'c' is used.
   Otherwise label propagation over the undirected graph: every file starts with its own id as
   label; sweeps in file id order, each file takes the label most frequent among its distinct
   neighbours (ties -> smallest label), until no label changes (at most 60 sweeps). Isolated files
   get no community. Computed communities are numbered by size (largest 0), ties by smallest file id.
3. Centrality ("the importance rule"). PageRank (d = 0.85, dangling mass spread uniformly) on the
   community graph: one node per community, an arc weighted by the number of file edges from files of
   one community to files of another. A community is central when other communities load its files.
   Scaled to 0..1 by the maximum. Files inside a community are ordered by file-level PageRank on the
   file graph (same parameters), most central first (ties by id); at most 200 are listed.
4. Selection. Score = size / largest size + centrality. The 32 highest-scoring communities (ties by
   smaller id) go on the board; every other community is listed in `reserve`.
5. Sides. core share = share of a community's files that are in a CORE repo (build_graph repos[].core)
   or have canonical_status production_core. The 16 with the highest core share are white, the other
   16 black (ties by score, then id). This is the contract default made exact so each side has 16.
6. Pieces, per side. King = most central; queen = largest of the rest; the remaining 14 ranked by
   centrality: rooks (a, h), bishops (c, f), knights (b, g), then pawns on files d, e, c, f, b, g, a, h
   (the more central the nearer the centre). Squares are the standard starting squares; ids come
   from rules.start_piece_ids() so games.json and the page share them.
7. Labels. From name_words (path words) shared by at least 2 files of the community: score = files in
   the community with the word x log(all files / files with the word); version tokens (v7), numbers,
   words under 3 letters and a few path fillers (index, src, lib, ...) are skipped, and a plural is
   dropped when its singular already scored higher (test/tests). The top three words, written "A, b and c"; if two communities would share a label, the later one (by id) gets
   its top repo appended in brackets, then its id.
8. why: one line from rules 5 and 6 with the measured numbers.
"""
import argparse
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rules  # noqa: E402

SCHEMA = 'explore-chess-board-v1'
# No host paths: extras.py sets EXPLORE_GRAPH / EXTRA_OUT; otherwise the current folder. Without a lab overlay
# communities are computed from build_graph.json (rule 2), so --lab is optional everywhere.
DEFAULT_GRAPH = os.environ.get('EXPLORE_GRAPH') or 'build_graph.json'
DEFAULT_LAB = os.environ.get('LAB_COMMUNITIES', '')
DEFAULT_OUT = os.path.join(os.environ.get('EXTRA_OUT') or '.', 'board.json')
EXCLUDED_KINDS = {'comment-url'}
MAX_FILES = 200
LP_SWEEPS = 60
LABEL_SKIP = {'index', 'src', 'lib', 'main', 'mod', 'modules', 'file', 'files', 'the', 'and', 'for', 'www', 'html'}
PAWN_FILES = 'decfbgah'
WHITE_RULE = ('the 16 board communities with the highest core share (files in a CORE repo of build_graph '
              'repos[].core or with canonical_status production_core)')
BLACK_RULE = 'the other 16 board communities (lower core share)'


def load_json(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def edge_lists(graph):
    """Directed deduplicated arcs (src, dst) from resolved edges, comment-url excluded."""
    n = len(graph['files'])
    arcs = set()
    for e in graph['edges']:
        s, d, kind = e[0], e[1], e[2]
        if kind in EXCLUDED_KINDS or s is None or d is None or s == d:
            continue
        if 0 <= s < n and 0 <= d < n:
            arcs.add((s, d))
    return sorted(arcs)


def label_propagation(n, arcs):
    nbrs = [set() for _ in range(n)]
    for s, d in arcs:
        nbrs[s].add(d)
        nbrs[d].add(s)
    nbrs = [sorted(x) for x in nbrs]
    lab = list(range(n))
    for _ in range(LP_SWEEPS):
        changed = 0
        for v in range(n):
            if not nbrs[v]:
                continue
            cnt = {}
            for u in nbrs[v]:
                cnt[lab[u]] = cnt.get(lab[u], 0) + 1
            best = max(cnt.values())
            new = min(k for k, c in cnt.items() if c == best)
            if new != lab[v]:
                lab[v] = new
                changed += 1
        if not changed:
            break
    groups = {}
    for v in range(n):
        if nbrs[v]:
            groups.setdefault(lab[v], []).append(v)
    order = sorted(groups.values(), key=lambda g: (-len(g), g[0]))
    out = [-1] * n
    for cid, members in enumerate(order):
        for v in members:
            out[v] = cid
    return out


def lab_communities(path, graph):
    """Column 'c' of a matching lab overlay, else None."""
    if not path or not os.path.exists(path):
        return None
    try:
        lab = load_json(path)
    except (OSError, ValueError):
        return None
    col = (lab.get('cols') or {}).get('c')
    if (lab.get('schema') != 'explore-lab-overlay-v1' or lab.get('exp') != 'communities'
            or lab.get('cut') != graph.get('cut') or not isinstance(col, list) or len(col) != len(graph['files'])):
        return None
    return col


def pagerank(n, weighted_arcs, d=0.85, tol=1e-12, max_iter=200):
    out_w = [0.0] * n
    for s, t, w in weighted_arcs:
        out_w[s] += w
    pr = [1.0 / n] * n
    for _ in range(max_iter):
        dangling = sum(pr[i] for i in range(n) if out_w[i] == 0)
        base = (1 - d) / n + d * dangling / n
        new = [base] * n
        for s, t, w in weighted_arcs:
            new[t] += d * pr[s] * w / out_w[s]
        err = sum(abs(a - b) for a, b in zip(new, pr))
        pr = new
        if err < tol:
            break
    return pr


def words_ok(w):
    return len(w) >= 3 and not re.fullmatch(r'v?\d+[a-z]?|\d.*', w) and w not in LABEL_SKIP


def make_labels(comms, files):
    n = len(files)
    df = {}
    for f in files:
        for w in set(f.get('name_words') or []):
            df[w] = df.get(w, 0) + 1
    labels, seen = {}, set()
    for cid in sorted(comms):
        members = comms[cid]
        cnt = {}
        for i in members:
            for w in set(files[i].get('name_words') or []):
                if words_ok(w):
                    cnt[w] = cnt.get(w, 0) + 1
        scored = sorted(((c * math.log(n / df[w]), w) for w, c in cnt.items() if c >= 2), key=lambda x: (-x[0], x[1]))
        top, stems = [], set()
        for _, w in scored:
            stem = w[:-1] if w.endswith('s') and len(w) > 3 else w
            if stem not in stems:
                stems.add(stem)
                top.append(w)
            if len(top) == 3:
                break
        if not top:
            label = 'Unnamed group of %d files' % len(members)
        elif len(top) == 1:
            label = top[0].capitalize()
        else:
            label = top[0].capitalize() + (', ' + ', '.join(top[1:-1]) if len(top) > 2 else '') + ' and ' + top[-1]
        if label in seen:
            label = '%s (%s)' % (label, top_repo(members, files))
        if label in seen:
            label = '%s #%d' % (label, cid)
        seen.add(label)
        labels[cid] = label
    return labels


def top_repo(members, files):
    cnt = {}
    for i in members:
        cnt[files[i]['repo']] = cnt.get(files[i]['repo'], 0) + 1
    return sorted(cnt.items(), key=lambda x: (-x[1], x[0]))[0][0]


def build_board(graph, lab_path=DEFAULT_LAB):
    files = graph['files']
    n = len(files)
    arcs = edge_lists(graph)
    col = lab_communities(lab_path, graph)
    source = 'lab' if col is not None else 'computed'
    if col is None:
        col = label_propagation(n, arcs)
    comms = {}
    for i, c in enumerate(col):
        if c is not None and c >= 0:
            comms.setdefault(c, []).append(i)

    file_pr = pagerank(n, [(s, d, 1.0) for s, d in arcs])
    cids = sorted(comms)
    index = {c: k for k, c in enumerate(cids)}
    qw = {}
    for s, d in arcs:
        cs, cd = col[s], col[d]
        if cs is None or cd is None or cs < 0 or cd < 0 or cs == cd:
            continue
        qw[(index[cs], index[cd])] = qw.get((index[cs], index[cd]), 0) + 1
    qpr = pagerank(len(cids), [(a, b, float(w)) for (a, b), w in sorted(qw.items())])
    qmax = max(qpr)
    central = {c: qpr[index[c]] / qmax for c in cids}

    core_repos = {r['repo'] for r in graph.get('repos', []) if r.get('core')}
    max_size = max(len(m) for m in comms.values())
    stats = {}
    for c in cids:
        m = comms[c]
        role_cnt, repo_cnt = {}, {}
        for i in m:
            role_cnt[files[i].get('role') or 'other'] = role_cnt.get(files[i].get('role') or 'other', 0) + 1
            repo_cnt[files[i]['repo']] = repo_cnt.get(files[i]['repo'], 0) + 1
        stats[c] = {
            'size': len(m),
            'lines': sum(files[i].get('lines') or 0 for i in m),
            'repos': [r for r, _ in sorted(repo_cnt.items(), key=lambda x: (-x[1], x[0]))],
            'role': sorted(role_cnt.items(), key=lambda x: (-x[1], x[0]))[0][0],
            'centrality': central[c],
            'reach': sum(1 for i in m if files[i].get('reachable')) / len(m),
            'unique': sum(1 for i in m if files[i].get('canonical_status') != 'duplicate_candidate') / len(m),
            'core': sum(1 for i in m if files[i]['repo'] in core_repos
                        or files[i].get('canonical_status') == 'production_core') / len(m),
            'score': len(m) / max_size + central[c],
            'files': sorted(m, key=lambda i: (-file_pr[i], i))[:MAX_FILES],
        }
    ranked = sorted(cids, key=lambda c: (-stats[c]['score'], c))
    board_c, reserve = ranked[:32], ranked[32:]
    if len(board_c) < 32:
        raise ValueError('only %d communities; the board needs 32' % len(board_c))
    by_core = sorted(board_c, key=lambda c: (-stats[c]['core'], -stats[c]['score'], c))
    sides = {'white': by_core[:16], 'black': by_core[16:]}
    labels = make_labels(comms, files)
    ids = rules.start_piece_ids()
    cut_core = stats[by_core[15]]['core']

    pieces = []
    for side in ('white', 'black'):
        members = sides[side]
        back, front = ('1', '2') if side == 'white' else ('8', '7')
        by_c = sorted(members, key=lambda c: (-stats[c]['centrality'], c))
        king = by_c[0]
        queen = sorted([c for c in members if c != king], key=lambda c: (-stats[c]['size'], c))[0]
        rest = [c for c in by_c if c not in (king, queen)]
        slots = [('king', 'e' + back, king, 'most central of the 16 %s communities' % side),
                 ('queen', 'd' + back, queen, 'largest %s community after the king' % side)]
        named = [('rook', 'a'), ('rook', 'h'), ('bishop', 'c'), ('bishop', 'f'), ('knight', 'b'), ('knight', 'g')]
        for k, (typ, f) in enumerate(named):
            slots.append((typ, f + back, rest[k], '%s most central %s community after king and queen'
                          % (ordinal(k + 1), side)))
        for k, f in enumerate(PAWN_FILES):
            slots.append(('pawn', f + front, rest[6 + k], '%s most central %s community after king and queen'
                          % (ordinal(k + 7), side)))
        for typ, square, c, rank_why in slots:
            s = stats[c]
            pct = round(100 * s['core'])
            if side == 'white':
                side_why = 'white: %d%% of its files are core or production_core, in the top 16 core shares' % pct
            else:
                side_why = ('black: %d%% of its files are core or production_core, below the 16 white communities '
                            '(lowest white share %d%%)' % (pct, round(100 * cut_core)))
            pieces.append({
                'id': ids[square], 'side': side, 'type': typ, 'square': square, 'community': c,
                'label': labels[c], 'size': s['size'], 'lines': s['lines'], 'repos': s['repos'], 'role': s['role'],
                'centrality': round(s['centrality'], 4), 'reach': round(s['reach'], 4),
                'unique': round(s['unique'], 4), 'files': s['files'],
                'why': '%s: %s (centrality %.2f, %d files); %s.' % (typ.capitalize(), rank_why, s['centrality'],
                                                                     s['size'], side_why),
            })
    return {
        'schema': SCHEMA,
        'cut': graph.get('cut'),
        'rules_version': rules.RULES_VERSION,
        'sides': {'white': WHITE_RULE, 'black': BLACK_RULE},
        'communities_source': source,
        'pieces': pieces,
        'reserve': [{'community': c, 'label': labels[c], 'size': stats[c]['size'],
                     'centrality': round(stats[c]['centrality'], 4)} for c in reserve],
    }


def ordinal(k):
    return '%d%s' % (k, 'th' if 10 <= k % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(k % 10, 'th'))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--graph', default=DEFAULT_GRAPH)
    ap.add_argument('--lab', default=DEFAULT_LAB, help="lab communities overlay; '' to compute communities")
    ap.add_argument('--out', default=DEFAULT_OUT)
    a = ap.parse_args(argv)
    if not os.path.isfile(a.graph):
        sys.exit('board.py: build_graph.json not found at %r; pass --graph or set EXPLORE_GRAPH' % a.graph)
    try:
        graph = load_json(a.graph)
    except ValueError as e:
        sys.exit('board.py: %s is not valid JSON (%s)' % (a.graph, e))
    if not isinstance(graph, dict) or not isinstance(graph.get('files'), list):
        sys.exit('board.py: %s has no files list; is it a build_graph.json?' % a.graph)
    board = build_board(graph, a.lab)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, 'w', encoding='utf-8') as fh:
        json.dump(board, fh, indent=1, ensure_ascii=False)
        fh.write('\n')
    print('wrote %s (%d pieces, %d reserve, communities %s)' % (a.out, len(board['pieces']), len(board['reserve']),
                                                               board['communities_source']))


if __name__ == '__main__':
    main()
