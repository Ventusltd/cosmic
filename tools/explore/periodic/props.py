#!/usr/bin/env python3
"""tools/explore/periodic/props.py - measurable PROPERTIES of every code element (PHYSICIST, QUANTA-19).

Every property is a deterministic formula over evidence already in the estate; nothing is guessed.
Inputs (read only):
  graph      Explore Code build_graph.json (files, edges, roles)          default /tmp/site8/explore-code/build_graph.json
  identity   identity-files.json (Elements blocks, verdicts, Vedic, twins) default /tmp/vk/7/identity-files.json
  catalogue  elements repo catalogue/elements.json (permanent block keys)  default /home/claude/src/elements/catalogue/elements.json
  periodic   MAPPER's periodic.json, used for membership when present      default /tmp/vk/periodic/periodic.json
  blobs      estate-blobs.tsv (every path at HEAD: older stamped versions)  default /tmp/vk/7/estate-blobs.tsv
Output: props.json (schema explore-periodic-props-v1).

CLI (build_graph alone is enough; every extra is an optional flag):
  python3 props.py --graph build_graph.json --out props.json
  python3 props.py --site _site/explore-code --periodic periodic.json [--identity F] [--blobs F] [--src clones]
  python3 props.py --dev   # team machine: all /tmp/vk inputs, writes /tmp/vk/periodic/props.json

Importable API (all pure functions of ctx; ids are build_graph file ids):
  load_ctx(...) -> ctx            element_members(ctx) -> [element dicts with 'members']
  mass(ctx, ids)                  valence(ctx, ids)            electronegativity(ctx, ids)
  isotopes(ctx, ids)              half_life(ctx, ids)          stability(ctx, ids, state=None)
  relatives(ctx, ids)  near_copies(ctx, ids)
  reactivity(ctx, ids)            spectrum(ctx, ids)           in_reach(ctx, ids)
  file_mass(ctx, i)  file_valence(ctx, i)  version_family(ctx, i)  stamp_time(path)
  compute_element(ctx, el)        compute_all(ctx)             PROPERTIES (formulas, also in EXPERIMENTS.md)
"""
import collections
import datetime
import hashlib
import json
import math
import os
import re
import sys

SCHEMA = 'explore-periodic-props-v1'
RULES = 'periodic-props-v1'
DEFAULTS = {
    'graph': '/tmp/site8/explore-code/build_graph.json',
    'identity': '/tmp/vk/7/identity-files.json',
    'catalogue': '/home/claude/src/elements/catalogue/elements.json',
    'periodic': '/tmp/vk/periodic/periodic.json',
    'blobs': '/tmp/vk/7/estate-blobs.tsv',
    'out': '/tmp/vk/periodic/props.json',
}
# Same stamp rule as build.py (paths equal once 20YYMMDD[hhmm] stamps are masked are one family).
STAMP = re.compile(r'(?<!\d)(20\d{6}(?:T?\d{4,6}Z?)?)(?!\d)')
EXCLUDED_EDGE_KINDS = {'comment-url'}  # same exclusion as the lab: a URL in a comment is not a dependency
VEDIC_JACCARD = 0.5                     # Vedic cluster Jaccard for a near-copy isotope
VEDIC_MIN_CLUSTERS = 2

PROPERTIES = [
    {'key': 'mass', 'label': 'Mass', 'unit': 'lines',
     'formula': 'sum(lines) over member files'},
    {'key': 'valence', 'label': 'Valence', 'unit': 'count',
     'formula': '|resolved import targets outside the element  U  external import strings| + |distinct defined names (exports)|'},
    {'key': 'in_degree', 'label': 'Dependents', 'unit': 'files',
     'formula': 'distinct non-member files with a resolved edge (not comment-url) into a member'},
    {'key': 'reach', 'label': 'Reverse reach', 'unit': 'files',
     'formula': 'distinct non-member files that transitively depend on a member (reverse BFS over resolved edges)'},
    {'key': 'electronegativity', 'label': 'Electronegativity', 'unit': 'bits',
     'formula': '0.5*log2(1+in_degree) + 0.5*log2(1+reach)'},
    {'key': 'electronegativity_pauling', 'label': 'Electronegativity (0.7-4.0 scale)', 'unit': 'scaled',
     'formula': '0.7 + 3.3*electronegativity/max(electronegativity over all elements); 0.7 when nothing pulls'},
    {'key': 'isotopes', 'label': 'Isotopes', 'unit': 'count',
     'formula': 'near_copies + verbatim_copies + versions; near_copies = distinct non-member graph files with the same sha256 '
                'or an identity near-copy-of verdict (line Jaccard >= 0.8) either way; '
                'verbatim_copies = sum of identity verdict.estate_verbatim_copies (same bytes elsewhere in the estate); '
                'versions = other stamped paths in the estate whose stamp-masked path equals a member path and whose blob '
                'differs from the member (same-blob versions are already verbatim copies)'},
    {'key': 'relatives', 'label': 'Relatives (not isotopes)', 'unit': 'files',
     'formula': 'non-member graph files linked by a Quantum Twin or Vedic cluster Jaccard >= 0.5 (>= 2 clusters), minus near copies'},
    {'key': 'half_life_days', 'label': 'Half-life', 'unit': 'days',
     'formula': 'median gap in days between consecutive stamps in the members\' version families (null: no stamped versions)'},
    {'key': 'stability', 'label': 'Stability', 'unit': 'settled|unsettled',
     'formula': 'catalogue state when the element has one; else unsettled if any member has drift constants, '
                'duplication_disagree functions or >= 2 versions, otherwise settled'},
    {'key': 'reactivity', 'label': 'Reactivity', 'unit': 'edges',
     'formula': 'resolved edges (not comment-url) with one end in the element and the other end in a different repository'},
    {'key': 'spectrum', 'label': 'Spectrum', 'unit': 'shares',
     'formula': 'share of member files in each build_graph role, in the graph\'s role order (12 lines)'},
]


# ------------------------------------------------------------------ loading
def _read_json(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def stamp_time(path):
    """Latest 20YYMMDD[hhmm[ss]] stamp in a path as a datetime (UTC), or None."""
    best = None
    for m in STAMP.finditer(path):
        s = m.group(1).replace('T', '').replace('Z', '')
        try:
            d = datetime.datetime.strptime(s[:8], '%Y%m%d')
        except ValueError:
            continue
        rest = s[8:]
        if len(rest) >= 4:
            hh, mm = int(rest[:2]), int(rest[2:4])
            if hh < 24 and mm < 60:
                d = d.replace(hour=hh, minute=mm)
        if best is None or d > best:
            best = d
    return best


def masked(path):
    return STAMP.sub('#', path)


def load_ctx(graph=None, identity=None, catalogue=None, periodic=None, blobs=None, g=None, ident=None):
    """Load everything once. g / ident may be passed already parsed (tests, furnace)."""
    graph = graph or DEFAULTS['graph']
    g = g if g is not None else _read_json(graph)
    ctx = {'graph_path': graph, 'graph_cut': g.get('cut'), 'files': g['files'], 'roles': [r['id'] for r in g['roles']],
           'repo_commit': {r['repo']: r['commit'] for r in g['repos']}}
    n = len(g['files'])
    out_adj = [set() for _ in range(n)]
    in_adj = [set() for _ in range(n)]
    edges = []
    for e in g['edges']:
        a, b, kind = e[0], e[1], e[2]
        if kind in EXCLUDED_EDGE_KINDS or a == b:
            continue
        edges.append((a, b, kind))
        out_adj[a].add(b)
        in_adj[b].add(a)
    ctx.update(edges=edges, out_adj=out_adj, in_adj=in_adj)
    ctx['by_repo_path'] = {(f['repo'], f['path']): f['id'] for f in g['files']}

    ipath = identity
    if ident is None and ipath and os.path.exists(ipath):
        ident = _read_json(ipath)
    idf = {}
    if ident:
        for k, v in ident['files'].items():
            idf[int(k)] = v
    ctx['identity'] = idf
    ctx['identity_graph_sha'] = (ident or {}).get('graph', {}).get('sha256')
    # sha256 index and Vedic cluster index
    by_sha = collections.defaultdict(list)
    by_cluster = collections.defaultdict(list)
    for i, v in idf.items():
        sha = v.get('keys', {}).get('sha256')
        if sha:
            by_sha[sha].append(i)
        for c in v.get('vedic', {}).get('clusters', []):
            by_cluster[c].append(i)
    ctx['by_sha'] = by_sha
    ctx['by_cluster'] = by_cluster

    cpath = catalogue
    ctx['catalogue'] = _read_json(cpath) if cpath and os.path.exists(cpath) else []
    ppath = periodic
    ctx['periodic'] = _read_json(ppath) if ppath and os.path.exists(ppath) else None
    ctx['periodic_path'] = ppath if ctx['periodic'] else None

    bpath = blobs
    fam = collections.defaultdict(list)
    if bpath and os.path.exists(bpath):
        with open(bpath, encoding='utf-8') as fh:
            for line in fh:
                parts = line.rstrip('\n').split('\t')
                if len(parts) != 3:
                    continue
                blob, repo, path = parts
                if STAMP.search(path):
                    fam[(repo, masked(path))].append((path, blob))
    ctx['stamp_families'] = fam
    ctx['_reach_cache'] = {}
    ctx['inputs'] = {'graph': graph, 'identity': ipath if idf else None, 'catalogue': cpath if ctx['catalogue'] else None,
                     'periodic': ctx['periodic_path'], 'blobs': bpath if fam else None}
    return ctx


def dev_ctx():
    """The team's local inputs (DEFAULTS); for experiments and tests on the dev machine only."""
    return load_ctx(**{k: (v if os.path.exists(v) else None) for k, v in DEFAULTS.items() if k != 'out'})


# ------------------------------------------------------------------ membership
def _member_ids_from_periodic(ctx, el):
    ids = set()
    for f in el.get('files') or []:
        if isinstance(f, int):
            ids.add(f)
        elif isinstance(f, dict) and isinstance(f.get('id'), int):
            ids.add(f['id'])
        elif isinstance(f, dict) and isinstance(f.get('file_id'), int):
            ids.add(f['file_id'])
    return ids


def element_members(ctx):
    """[{symbol, number, key, name, category, state, source, members:[ids]}], ordered by number then symbol."""
    out = []
    if ctx['periodic'] and isinstance(ctx['periodic'].get('elements'), list):
        for el in ctx['periodic']['elements']:
            sym = el.get('symbol') or el.get('proposed_symbol') or el.get('key')
            if not sym:
                continue
            out.append({'symbol': sym, 'number': el.get('number'), 'key': el.get('key') or 'block:%s' % sym,
                        'name': el.get('title') or el.get('name') or sym,
                        'category': el.get('category') or el.get('star_family') or el.get('group'),
                        'state': (el.get('state') or '').upper() or None,
                        'analogy': el.get('analogue') or el.get('analogy') or el.get('like'),
                        'status': el.get('status') or ('numbered' if el.get('number') is not None else 'candidate'),
                        'period': el.get('period'), 'group': el.get('group'),
                        'source': 'periodic.json', 'members': sorted(_member_ids_from_periodic(ctx, el))})
    elif not ctx['catalogue'] and not ctx['identity']:
        groups = collections.defaultdict(list)
        for f in ctx['files']:
            groups[(f['repo'], f['role'])].append(f['id'])
        for (repo, role), ids in sorted(groups.items()):
            k = 'graph:%s:%s' % (repo, role)
            out.append({'symbol': k, 'number': None, 'key': k, 'name': '%s %s files' % (repo, role), 'category': role,
                        'state': None, 'analogy': None, 'status': 'candidate', 'period': None, 'group': role,
                        'source': 'build_graph repo x role (no periodic.json given)', 'members': sorted(ids)})
    else:
        block_files = collections.defaultdict(set)
        for i, v in ctx['identity'].items():
            for b in v.get('elements', {}).get('blocks', []):
                block_files[b].add(i)
        for el in ctx['catalogue']:
            ids = set(block_files.get(el['key'], ()))
            for f in el.get('files') or []:
                repo = f.get('repo', '').split('/')[-1]
                i = ctx['by_repo_path'].get((repo, f.get('path')))
                if i is not None:
                    ids.add(i)
            out.append({'symbol': el['symbol'], 'number': el.get('number'), 'key': el['key'], 'name': el.get('title'),
                        'category': el.get('category'), 'state': el.get('state'), 'analogy': None,
                        'status': 'numbered', 'period': None, 'group': None,
                        'source': 'elements/catalogue/elements.json + identity blocks', 'members': sorted(ids)})
    out.sort(key=lambda e: (e['number'] is None, e['number'] or 0, e['symbol']))
    return out


# ------------------------------------------------------------------ file-level
def file_mass(ctx, i):
    return int(ctx['files'][i].get('lines') or 0)


def file_valence(ctx, i):
    f = ctx['files'][i]
    return len(set(f.get('imports') or []) | set(f.get('imports_external') or [])) + len(set(f.get('defines') or []))


def version_family(ctx, i):
    """Stamped versions of file i in the estate: [(datetime, path, blob)] oldest first; [] when unstamped."""
    f = ctx['files'][i]
    if not STAMP.search(f['path']):
        return []
    rows = ctx['stamp_families'].get((f['repo'], masked(f['path'])), [])
    out = []
    for path, blob in rows:
        t = stamp_time(path)
        if t is not None:
            out.append((t, path, blob))
    if not any(p == f['path'] for _, p, _ in out):
        t = stamp_time(f['path'])
        if t is not None:
            out.append((t, f['path'], None))
    out.sort()
    return out


# ------------------------------------------------------------------ element properties
def mass(ctx, ids):
    return sum(file_mass(ctx, i) for i in ids)


def valence(ctx, ids):
    ids = set(ids)
    imp, defs = set(), set()
    for i in ids:
        f = ctx['files'][i]
        imp.update(('f', t) for t in (f.get('imports') or []) if t not in ids)
        imp.update(('x', s) for s in (f.get('imports_external') or []))
        defs.update(f.get('defines') or [])
    return len(imp) + len(defs)


def in_reach(ctx, ids):
    """(in_degree, reach): direct and transitive non-member dependents."""
    ids = frozenset(ids)
    key = ids
    if key in ctx['_reach_cache']:
        return ctx['_reach_cache'][key]
    in_adj = ctx['in_adj']
    direct = set()
    for i in ids:
        direct |= in_adj[i]
    direct -= ids
    seen = set(ids)
    stack = list(ids)
    while stack:
        x = stack.pop()
        for y in in_adj[x]:
            if y not in seen:
                seen.add(y)
                stack.append(y)
    res = (len(direct), len(seen - ids))
    ctx['_reach_cache'][key] = res
    return res


def electronegativity(ctx, ids):
    d, r = in_reach(ctx, ids)
    return round(0.5 * math.log2(1 + d) + 0.5 * math.log2(1 + r), 4)


def _rev_index(ctx):
    rev = ctx.get('_rev')
    if rev is None:
        rev = {'near': collections.defaultdict(set), 'twin': collections.defaultdict(set)}
        for j, v in ctx['identity'].items():
            vd = v.get('verdict', {})
            if vd.get('verdict') == 'near-copy-of' and isinstance(vd.get('of_file'), int):
                rev['near'][vd['of_file']].add(j)
            tw = (v.get('quantum') or {}).get('twin') or {}
            if isinstance(tw.get('file'), int):
                rev['twin'][tw['file']].add(j)
        ctx['_rev'] = rev
    return rev


def near_copies(ctx, ids):
    """Non-member graph files that are near-copies of a member: same sha256, or an identity near-copy-of verdict
    (line Jaccard >= 0.8) in either direction."""
    ids = set(ids)
    out = set()
    rev = _rev_index(ctx)
    for i in ids:
        v = ctx['identity'].get(i)
        if not v:
            continue
        sha = v.get('keys', {}).get('sha256')
        if sha:
            out.update(ctx['by_sha'].get(sha, ()))
        vd = v.get('verdict', {})
        if vd.get('verdict') == 'near-copy-of' and isinstance(vd.get('of_file'), int):
            out.add(vd['of_file'])
        out |= rev['near'].get(i, set())
    return out - ids


def relatives(ctx, ids):
    """Looser kin, reported but NOT counted as isotopes: Quantum Twin links and Vedic cluster Jaccard >= 0.5
    (>= 2 clusters each). The isotope experiment showed these over-flag (precision 0.31 vs families.json)."""
    ids = set(ids)
    idf = ctx['identity']
    rev = _rev_index(ctx)
    out = set()
    for i in ids:
        v = idf.get(i)
        if not v:
            continue
        tw = (v.get('quantum') or {}).get('twin') or {}
        if isinstance(tw.get('file'), int):
            out.add(tw['file'])
        out |= rev['twin'].get(i, set())
        cl = set(v.get('vedic', {}).get('clusters', []))
        if len(cl) >= VEDIC_MIN_CLUSTERS:
            cand = collections.Counter()
            for c in cl:
                for j in ctx['by_cluster'].get(c, ()):
                    cand[j] += 1
            for j, shared in cand.items():
                if j == i:
                    continue
                other = set(idf[j].get('vedic', {}).get('clusters', []))
                if len(other) >= VEDIC_MIN_CLUSTERS and shared / len(cl | other) >= VEDIC_JACCARD:
                    out.add(j)
    return out - ids


def isotopes(ctx, ids):
    """{'isotopes', 'near_copies', 'verbatim_copies', 'versions', 'near_copy_ids'}."""
    nc = near_copies(ctx, ids)
    verb = sum(int((ctx['identity'].get(i) or {}).get('verdict', {}).get('estate_verbatim_copies') or 0) for i in ids)
    vers = 0
    for i in ids:
        own = (ctx['identity'].get(i) or {}).get('keys', {}).get('git_blob')
        vers += sum(1 for _, p, b in version_family(ctx, i) if p != ctx['files'][i]['path'] and b != own)
    return {'isotopes': len(nc) + verb + vers, 'near_copies': len(nc), 'verbatim_copies': verb, 'versions': vers,
            'near_copy_ids': sorted(nc), 'relatives': len(relatives(ctx, ids) - nc)}


def _median(xs):
    xs = sorted(xs)
    if not xs:
        return None
    m = len(xs) // 2
    return xs[m] if len(xs) % 2 else (xs[m - 1] + xs[m]) / 2


def half_life(ctx, ids):
    gaps = []
    for i in ids:
        fam = version_family(ctx, i)
        ts = sorted({t for t, _, _ in fam})
        gaps.extend((b - a).total_seconds() / 86400 for a, b in zip(ts, ts[1:]))
    m = _median(gaps)
    return None if m is None else round(m, 3)


def stability(ctx, ids, state=None):
    """('settled'|'unsettled', basis)."""
    if state in ('SETTLED', 'UNSETTLED'):
        return state.lower(), 'catalogue state'
    for i in ids:
        gen = (ctx['identity'].get(i) or {}).get('genome', {})
        if gen.get('drift_constants'):
            return 'unsettled', 'drift constants in file %d' % i
        if gen.get('duplication_disagree'):
            return 'unsettled', 'functions disagree with their copies in file %d' % i
        if len(version_family(ctx, i)) >= 2:
            return 'unsettled', 'stamped versions of file %d' % i
    return 'settled', 'no drift, no disagreeing copies, no versions'


def reactivity(ctx, ids):
    ids = set(ids)
    files = ctx['files']
    n = 0
    for a, b, _ in ctx['edges']:
        ia, ib = a in ids, b in ids
        if ia != ib:
            m, o = (a, b) if ia else (b, a)
            if files[m]['repo'] != files[o]['repo']:
                n += 1
    return n


def spectrum(ctx, ids):
    c = collections.Counter(ctx['files'][i]['role'] for i in ids)
    tot = sum(c.values())
    return [round(c[r] / tot, 4) if tot else 0.0 for r in ctx['roles']]


def evidence_key(ctx, i):
    v = ctx['identity'].get(i)
    if v and v.get('keys', {}).get('key'):
        return v['keys']['key']
    f = ctx['files'][i]
    return '%s@%s %s:1-%d' % (f['repo'], ctx['repo_commit'].get(f['repo'], '?'), f['path'], f.get('lines') or 0)


def compute_element(ctx, el):
    ids = el['members']
    d, r = in_reach(ctx, ids)
    iso = isotopes(ctx, ids)
    st, basis = stability(ctx, ids, el.get('state'))
    spec = spectrum(ctx, ids)
    return {
        'symbol': el['symbol'], 'number': el['number'], 'key': el['key'], 'name': el['name'],
        'category': el['category'], 'analogy': el.get('analogy'), 'status': el.get('status'),
        'period': el.get('period'), 'group': el.get('group'), 'members': len(ids), 'file_ids': list(ids),
        'mass': mass(ctx, ids), 'valence': valence(ctx, ids), 'in_degree': d, 'reach': r,
        'electronegativity': electronegativity(ctx, ids),
        'isotopes': iso['isotopes'], 'near_copies': iso['near_copies'], 'verbatim_copies': iso['verbatim_copies'],
        'versions': iso['versions'], 'relatives': iso['relatives'], 'near_copy_ids': iso['near_copy_ids'][:200],
        'half_life_days': half_life(ctx, ids), 'stability': st, 'stability_basis': basis,
        'reactivity': reactivity(ctx, ids), 'spectrum': spec,
        'dominant_role': ctx['roles'][max(range(len(spec)), key=lambda k: (spec[k], -k))] if ids else None,
        'repos': sorted({ctx['files'][i]['repo'] for i in ids}),
        'evidence': [evidence_key(ctx, i) for i in ids[:12]],
    }


def compute_all(ctx):
    els = element_members(ctx)
    rows = [compute_element(ctx, e) for e in els]
    mx = max([r['electronegativity'] for r in rows] or [0]) or 1
    for r in rows:
        r['electronegativity_pauling'] = round(0.7 + 3.3 * r['electronegativity'] / mx, 3)
    return {
        'schema': SCHEMA, 'rules': RULES, 'generated_by': 'tools/explore/periodic/props.py (QUANTA-19)',
        'graph_cut': ctx['graph_cut'], 'graph_path': ctx['graph_path'], 'identity_graph_sha256': ctx['identity_graph_sha'],
        'membership_source': els[0]['source'] if els else None, 'periodic_path': ctx['periodic_path'],
        'inputs': {k: (os.path.basename(v) if v else None) for k, v in ctx['inputs'].items()},
        'not_measured': [n for n, ok in (('near_copies, verbatim_copies, relatives (no identity)', ctx['inputs']['identity']),
                                         ('versions, half_life_days (no estate blobs)', ctx['inputs']['blobs'])) if not ok],
        'roles': ctx['roles'], 'properties': PROPERTIES,
        'counts': {'elements': len(rows), 'with_members': sum(1 for r in rows if r['members']),
                   'member_files': len({i for r in rows for i in r['file_ids']})},
        'elements': {r['symbol']: r for r in rows},
    }


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(description='Element properties from build_graph.json (+ optional extras).')
    ap.add_argument('--site', help='built explore-code directory (graph = <site>/build_graph.json)')
    ap.add_argument('--graph', help='build_graph.json (default <site>/build_graph.json)')
    ap.add_argument('--periodic', help='periodic.json from map.py (membership); else catalogue/identity blocks; else repo x role')
    ap.add_argument('--identity', help='identity-files.json or identity.json (near copies, verbatim copies, blocks)')
    ap.add_argument('--catalogue', help='elements/catalogue/elements.json (used when no periodic.json)')
    ap.add_argument('--blobs', help='estate-blobs.tsv: blob<TAB>repo<TAB>path for every estate path (versions, half-life)')
    ap.add_argument('--src', help='folder of clones; fills --catalogue from <src>/elements when not given')
    ap.add_argument('--out', help='output props.json (default <site>/periodic/props.json, else ./props.json)')
    ap.add_argument('--dev', action='store_true', help='use the team machine defaults (/tmp/vk...) for every input not given')
    a = ap.parse_args(argv)
    if a.dev:
        for k, v in DEFAULTS.items():
            if getattr(a, k, None) is None and os.path.exists(v):
                setattr(a, k, v)
    graph = a.graph or (os.path.join(a.site, 'build_graph.json') if a.site else None)
    if not graph:
        ap.error('give --graph or --site')
    if not a.catalogue and a.src and os.path.exists(os.path.join(a.src, 'elements', 'catalogue', 'elements.json')):
        a.catalogue = os.path.join(a.src, 'elements', 'catalogue', 'elements.json')
    out = a.out or (os.path.join(a.site, 'periodic', 'props.json') if a.site else 'props.json')
    ctx = load_ctx(graph, a.identity, a.catalogue, a.periodic, a.blobs)
    res = compute_all(ctx)
    res['digest'] = digest(res['elements'])
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, 'w', encoding='utf-8') as fh:
        json.dump(res, fh, indent=1, sort_keys=True)
    print('wrote %s: %d elements (%d with members, %d files), membership %s, digest %s'
          % (out, res['counts']['elements'], res['counts']['with_members'], res['counts']['member_files'],
             res['membership_source'], res['digest'][:16]))


if __name__ == '__main__':
    main(sys.argv[1:])
