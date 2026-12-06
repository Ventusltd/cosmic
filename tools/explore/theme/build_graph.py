#!/usr/bin/env python3
"""Build the Grid Highway transmission network graph (HWY lane GRAPH, SPANWISE-52).

Inputs (streamed, never copied into cosmic; photon rule): the GridAtlas atlas-v9 release files that Drone View already
loads through PILOT.data.GA (pilot-grid.js REL):
    grid_substations.geojson  substations 33 kV and above (points)  -> graph nodes
    grid_400kv / grid_275kv / grid_132kv .geojson (OSM ways)         -> graph edges
Data (c) OpenStreetMap contributors, ODbL, as GridAtlas publishes it.

Method (an illustrative model from public map data, not a connection study, not live):
 1. Each line way has two ends. An end SNAPS to the nearest substation within a tolerance by voltage class
    (400/275 kV: 700 m, 132 kV: 400 m; substation points are site centroids, big 400 kV sites span hundreds of metres).
    A substation that lists the line's voltage wins over a closer one that does not (distance x3 penalty).
 2. Ends that do not snap are clustered (25 m) into junction points: OSM splits one circuit into many ways.
    An unsnapped end within 25 m of the INTERIOR of another way of the same class splits that way (tee).
 3. Junctions joining exactly two ways are contracted away (lengths add). Junctions with three or more ways stay
    as 'tee' nodes. Dead ends (one way, no substation) are pruned repeatedly; each pruned stub is counted on the
    substation it hung from as an UNKNOWN connection ('u'), never as zero, and in stats.
 4. Ways that start and end on the same substation are dropped (counted). Parallel ways between the same two nodes
    and class collapse into one edge with a circuit count 'c' (ways, not verified circuits).
Lengths are along mapped vertices, great-circle on R = 6378.137 km (grid-distance-maths R_ATLAS).
No 66 kV line file is read: 66 kV connections are unknown in this graph, not absent (the loader's caveat says so).
A substation with no mapped voltage gets kv null (unknown), never 33; pilot-graph.js clsOf follows the same rule.

Usage:
    python3 -I build_graph.py [--src DIR_OR_URL] [--out pilot-graph.json]
--src defaults to the published release https://ventusltd.github.io/gridatlas/atlas/releases/202608300453-atlas-v9/
(a local checkout of that release directory also works). Each input's sha256 is checked against the release's
sha256sums.txt and written into the output's 'src' block.
"""
import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
import urllib.request

RELEASE = 'atlas/releases/202608300453-atlas-v9/'
DEFAULT_SRC = 'https://ventusltd.github.io/gridatlas/' + RELEASE
FILES = {'subs': 'grid_substations.geojson', 400: 'grid_400kv.geojson', 275: 'grid_275kv.geojson', 132: 'grid_132kv.geojson'}
TOL_M = {400: 700.0, 275: 700.0, 132: 400.0}
JOIN_M = 25.0
MISMATCH_PENALTY = 3.0
R_M = 6378137.0
RAD = math.pi / 180


def dist_m(la1, lo1, la2, lo2):
    a = math.sin((la2 - la1) * RAD / 2)
    b = math.sin((lo2 - lo1) * RAD / 2)
    h = a * a + math.cos(la1 * RAD) * math.cos(la2 * RAD) * b * b
    return R_M * 2 * math.atan2(math.sqrt(h), math.sqrt(1 - h))


def read(src, name):
    if src.startswith('http://') or src.startswith('https://'):
        req = urllib.request.Request(src.rstrip('/') + '/' + name, headers={'User-Agent': 'gridhighway-graph-build'})
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.read()
    with open(src.rstrip('/') + '/' + name, 'rb') as f:
        return f.read()


def voltages(v):
    out = []
    for t in str(v or '').replace(',', ';').replace(':', ';').split(';'):
        try:
            x = float(t)
        except ValueError:
            continue
        if x > 0:
            out.append(x)
    return out


def slug(t):
    """GRIDNAV.slug (CONTRACT gridnav-core.js) in Python."""
    import re
    t = str(t or '').lower().replace('&', ' and ')
    return re.sub(r'^-+|-+$', '', re.sub(r'[^a-z0-9]+', '-', t))[:120]


def cls_of(mx):
    """Voltage class of the highest mapped voltage in volts. No mapped voltage (None, 0 or below) is None: unknown,
    never the 33 kV class (lead decision 7). The 33 class covers mapped voltages above 0 and below 50 kV; the atlas-v9
    file is 33 kV and above (traced 2026-12-06: all 5,800 features carry a parseable voltage of at least 33 kV)."""
    if mx is None or not mx > 0:
        return None
    return 400 if mx >= 350000 else 275 if mx >= 200000 else 132 if mx >= 100000 else 66 if mx >= 50000 else 33


class Grid:
    """Point bucket index; cell size in degrees."""

    def __init__(self, cell):
        self.c = cell
        self.b = {}

    def key(self, la, lo):
        return (int(math.floor(la / self.c)), int(math.floor(lo / self.c)))

    def add(self, la, lo, item):
        self.b.setdefault(self.key(la, lo), []).append(item)

    def near(self, la, lo, r=1):
        ka, ko = self.key(la, lo)
        for a in range(ka - r, ka + r + 1):
            for o in range(ko - r, ko + r + 1):
                for it in self.b.get((a, o), ()):
                    yield it


def ga_commit(src):
    """Last GridAtlas commit touching the release data, when built from a local checkout; else None (unknown)."""
    if src.startswith('http') or not os.path.isdir(src):
        return None
    try:
        out = subprocess.run(['git', '-C', src, 'log', '-1', '--format=%H', '--', 'data'],
                             capture_output=True, text=True, timeout=30).stdout.strip()
        return out or None
    except Exception:
        return None


def build(src):
    raw = {k: read(src, 'data/' + f) for k, f in FILES.items()}
    sums = {}
    try:
        for line in read(src, 'sha256sums.txt').decode().splitlines():
            parts = line.split()
            if len(parts) == 2:
                sums[parts[1].split('/')[-1]] = parts[0]
    except Exception as e:  # recorded, not fatal
        print('warning: no sha256sums.txt (%s)' % e, file=sys.stderr)
    srcmeta = {}
    for k, f in FILES.items():
        h = hashlib.sha256(raw[k]).hexdigest()
        if f in sums and sums[f] != h:
            raise SystemExit('sha256 mismatch for %s: %s != release %s' % (f, h, sums[f]))
        srcmeta[f] = h

    # ---- nodes: substations
    subs = json.loads(raw['subs'])['features']
    S = []  # dicts
    sidx = Grid(0.01)
    for f in subs:
        lo, la = f['geometry']['coordinates'][:2]
        p = f.get('properties') or {}
        vs = voltages(p.get('voltage'))
        gid = int(str(f.get('id', '')).split(':')[-1])
        rec = {'id': 's%d' % gid, 'la': la, 'lo': lo, 'kv': cls_of(max(vs)) if vs else None,
               'vk': set(cls_of(v) for v in vs), 'name': (p.get('name') or '').strip() or None, 'u': 0, 'deg': 0}
        S.append(rec)
        sidx.add(la, lo, len(S) - 1)

    stats = {'substations': len(S), 'ways': {}, 'ends': {}, 'self_loops': 0, 'stubs_pruned': 0,
             'voltage_mismatch_snaps': 0}

    # ---- ways
    ways = []  # {kv, pts:[(la,lo)], len}
    for kv in (400, 275, 132):
        fs = json.loads(raw[kv])['features']
        stats['ways'][str(kv)] = len(fs)
        for f in fs:
            c = f['geometry']['coordinates']
            if f['geometry']['type'] != 'LineString' or len(c) < 2:
                continue
            pts = [(q[1], q[0]) for q in c]
            ways.append({'kv': kv, 'pts': pts})

    # ---- step 2a: tee splitting. Index interior vertices per class.
    vidx = {kv: Grid(0.002) for kv in (400, 275, 132)}
    for wi, w in enumerate(ways):
        for vi in range(1, len(w['pts']) - 1):
            la, lo = w['pts'][vi]
            vidx[w['kv']].add(la, lo, (wi, vi))

    def snap(la, lo, kv):
        best, bs, bd = None, None, None
        r = 1 if TOL_M[kv] < 1000 else 2
        for i in sidx.near(la, lo, r):
            s = S[i]
            d = dist_m(la, lo, s['la'], s['lo'])
            if d > TOL_M[kv]:
                continue
            sc = d if kv in s['vk'] else d * MISMATCH_PENALTY
            if bs is None or sc < bs:
                best, bs, bd = i, sc, d
        return best, bd

    splits = {}  # wi -> set(vi)
    end_snap = {}  # (wi, 0|1) -> sub index or None
    tee_ends = 0
    for wi, w in enumerate(ways):
        for e, (la, lo) in ((0, w['pts'][0]), (1, w['pts'][-1])):
            si, d = snap(la, lo, w['kv'])
            end_snap[(wi, e)] = si
            if si is not None:
                if w['kv'] not in S[si]['vk']:
                    stats['voltage_mismatch_snaps'] += 1
                continue
            for (wj, vj) in vidx[w['kv']].near(la, lo):
                if wj == wi:
                    continue
                q = ways[wj]['pts'][vj]
                if dist_m(la, lo, q[0], q[1]) <= JOIN_M:
                    splits.setdefault(wj, set()).add(vj)
                    tee_ends += 1
                    break
    stats['tee_splits'] = tee_ends

    # Pieces after splitting; each piece end is either a substation or a free point.
    pieces = []  # (kv, (la,lo) start, (la,lo) end, len_m, start_sub, end_sub)
    for wi, w in enumerate(ways):
        cut = sorted(splits.get(wi, ()))
        bounds = [0] + cut + [len(w['pts']) - 1]
        for k in range(len(bounds) - 1):
            a, b = bounds[k], bounds[k + 1]
            seg = w['pts'][a:b + 1]
            L = sum(dist_m(seg[i][0], seg[i][1], seg[i + 1][0], seg[i + 1][1]) for i in range(len(seg) - 1))
            s0 = end_snap[(wi, 0)] if a == 0 else None
            s1 = end_snap[(wi, 1)] if b == len(w['pts']) - 1 else None
            pieces.append((w['kv'], seg[0], seg[-1], L, s0, s1))

    # ---- step 2b: free points -> junction ids by clustering within JOIN_M
    jidx = Grid(0.001)
    J = []  # [la, lo, n]

    def junction(la, lo):
        for j in jidx.near(la, lo):
            if dist_m(la, lo, J[j][0], J[j][1]) <= JOIN_M:
                return j
        J.append([la, lo])
        jidx.add(la, lo, len(J) - 1)
        return len(J) - 1

    # node keys: ('s', i) or ('j', i)
    E = []  # [a, b, kv, len, alive]
    for kv, p0, p1, L, s0, s1 in pieces:
        a = ('s', s0) if s0 is not None else ('j', junction(*p0))
        b = ('s', s1) if s1 is not None else ('j', junction(*p1))
        if a == b:
            if a[0] == 's':
                stats['self_loops'] += 1
            continue
        ok = all(x is None or kv in S[x]['vk'] for x in (s0, s1))
        E.append([a, b, kv, L, True, ok])

    # ---- step 3: contract / prune
    inc = {}
    for ei, e in enumerate(E):
        inc.setdefault(e[0], set()).add(ei)
        inc.setdefault(e[1], set()).add(ei)
    stub_from = {}  # sub index -> count

    def other(ei, n):
        e = E[ei]
        return e[1] if e[0] == n else e[0]

    work = [n for n in inc if n[0] == 'j']
    while work:
        n = work.pop()
        if n not in inc:
            continue
        es = inc[n]
        if len(es) == 0:
            del inc[n]
        elif len(es) == 1:  # dead end: prune
            ei = next(iter(es))
            m = other(ei, n)
            E[ei][4] = False
            inc[m].discard(ei)
            del inc[n]
            stats['stubs_pruned'] += 1
            if m[0] == 's':
                stub_from[m[1]] = stub_from.get(m[1], 0) + 1
            else:
                work.append(m)
        elif len(es) == 2:
            e1, e2 = list(es)
            if E[e1][2] != E[e2][2]:
                continue  # class change at a free point: keep as a junction
            a, b = other(e1, n), other(e2, n)
            E[e1][4] = E[e2][4] = False
            inc[a].discard(e1)
            inc[b].discard(e2)
            del inc[n]
            if a == b:  # loop through junction collapses
                if a[0] == 'j':
                    work.append(a)
                continue
            E.append([a, b, E[e1][2], E[e1][3] + E[e2][3], True, E[e1][5] and E[e2][5]])
            ne = len(E) - 1
            inc[a].add(ne)
            inc[b].add(ne)
            # stub chains are handled when a or b becomes degree 1
            if a[0] == 'j':
                work.append(a)
            if b[0] == 'j':
                work.append(b)

    # ---- step 4: collapse parallels; emit
    agg = {}
    for e in E:
        if not e[4]:
            continue
        a, b = sorted([e[0], e[1]])
        k = (a, b, e[2])
        if k in agg:
            agg[k][0] += 1
            agg[k][1] = min(agg[k][1], e[3])
            agg[k][2] = agg[k][2] or e[5]
        else:
            agg[k] = [1, e[3], e[5]]
    used_j = sorted(set(n[1] for k in agg for n in k[:2] if n[0] == 'j'))
    jmap = {j: i for i, j in enumerate(used_j)}

    for (a, b, kv) in agg:
        for n in (a, b):
            if n[0] == 's':
                S[n[1]]['deg'] += 1
    nodes = []
    index = {}
    for i, s in enumerate(S):
        s['u'] = stub_from.get(i, 0)
        if s['deg'] == 0:
            continue  # not in the graph: the loader joins it from the streamed GridAtlas file as 'connection unknown'
        index[('s', i)] = len(nodes)
        nodes.append([s['id'], round(s['la'], 5), round(s['lo'], 5), s['kv'], s['name'], s['u']])
    for j in used_j:
        index[('j', j)] = len(nodes)
        nodes.append(['j%d' % jmap[j], round(J[j][0], 5), round(J[j][1], 5), None, None, 0])
    edges = []
    for (a, b, kv), (c, L, ok) in sorted(agg.items(), key=lambda t: (index[t[0][0]], index[t[0][1]], -t[0][2])):
        edges.append([index[a], index[b], kv, int(round(L)), c, 1 if ok else 0])

    connected = sum(1 for s in S if s['deg'] > 0)
    by = {}
    for s in S:
        k = str(s['kv'])
        by.setdefault(k, [0, 0])
        by[k][1] += 1
        if s['deg'] > 0:
            by[k][0] += 1
    stats.update({
        'junction_nodes': len(used_j), 'edges': len(edges),
        'edges_with_voltage_mismatch_snap': sum(1 for e in edges if not e[5]),
        'substations_connected': connected, 'substations_unconnected': len(S) - connected,
        'connected_by_class': {k: {'connected': v[0], 'of': v[1]} for k, v in sorted(by.items(), key=lambda t: -int(t[0]) if t[0] != 'None' else 0)},
        'substations_with_unknown_ends': sum(1 for s in S if s['u'] > 0),
    })
    par = list(range(len(nodes)))

    def find(x):
        while par[x] != x:
            par[x] = par[par[x]]
            x = par[x]
        return x
    for a, b, *_ in edges:
        ra, rb = find(a), find(b)
        if ra != rb:
            par[ra] = rb
    comp = {}
    for i in range(len(nodes)):
        r = find(i)
        comp[r] = comp.get(r, 0) + 1
    sizes = sorted(comp.values(), reverse=True)
    stats['components'] = len(sizes)
    stats['largest_component_nodes'] = sizes[0] if sizes else 0
    del stats['ends']

    # contract ids (CONTRACT.md 3.3): sub:<slug(name)>-<kv>; unnamed sub:ga-<N>; a name/kv clash anywhere in the
    # release gets ~<N> on every member. The loader applies the rule; only the clashing GA indices are listed here.
    seen = {}
    for s in S:
        if s['name']:
            seen.setdefault((slug(s['name']), s['kv']), []).append(int(s['id'][1:]))
    clash = sorted(i for v in seen.values() if len(v) > 1 for i in v)
    stats['id_clashes'] = len(clash)

    return {
        'schema': 'gridhighway.graph.v1',
        'cache_exception': {'kind': 'derived cache (photon rule exception)', 'source_release': RELEASE + 'data',
                            'note': 'Inferred connectivity only (node points, edge lengths); line geometry and the full '
                                    'substation list stream from the GridAtlas release. Rebuild with build_graph.py.'},
        'caveat': 'Illustrative network model from public map data (OpenStreetMap via GridAtlas). Not live, not '
                  'operational telemetry, not a connection study. Connectivity is inferred by snapping mapped line ends '
                  'to substation points; a missing link is unknown, never zero.',
        'credit': 'Data (c) OpenStreetMap contributors (ODbL), via GridAtlas atlas-v9',
        'src': {'base': DEFAULT_SRC, 'release': RELEASE.strip('/').split('/')[-1], 'sha256': srcmeta,
                'gridatlas_commit': ga_commit(src)},
        'params': {'snap_m': {str(k): v for k, v in TOL_M.items()}, 'join_m': JOIN_M,
                   'mismatch_penalty': MISMATCH_PENALTY, 'radius_km': 6378.137},
        'fields': {'nodes': ['id', 'lat', 'lon', 'kv', 'name', 'unknown_ends'],
                   'edges': ['a', 'b', 'kv', 'length_m', 'ways', 'voltage_match']},
        'notes': {'id': 's<N> = GridAtlas grid_substations:N; j<N> = inferred tee/junction (not stable across builds)',
                  'kv': 'highest voltage class of the substation (400/275/132/66/33); null for junctions',
                  'unknown_ends': 'mapped line ends that leave this substation and dead-end: connection unknown',
                  'voltage_match': '0 when an end snapped to a substation whose mapped voltages do not include the line class',
                  'ways': 'number of mapped OSM ways merged into this edge (not a verified circuit count)',
                  'absent': 'substations not listed here have no inferred 400/275/132 kV link: connection unknown, never zero'},
        'stats': stats,
        'id_clash': clash,
        'nodes': nodes,
        'edges': edges,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', default=DEFAULT_SRC)
    ap.add_argument('--out', default='pilot-graph.json')
    a = ap.parse_args()
    g = build(a.src)
    txt = json.dumps(g, separators=(',', ':'), ensure_ascii=False)
    with open(a.out, 'w', encoding='utf-8') as f:
        f.write(txt + '\n')
    print(json.dumps(g['stats'], indent=1))
    print('bytes', len(txt.encode()))


if __name__ == '__main__':
    main()
