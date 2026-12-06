#!/usr/bin/env python3
"""kuiper_overlays: intelligence overlays for every repository Kuiper (K3, ALBEDO-47).

Build hook of the Kuiper-4 plugin contract: build(ctx) -> {filename: JSON object}. For each repository it writes
<slug>.overlays.json (a manifest: titles, legends, keys) and, per mode, <slug>.ov-<mode>.json, fetched only when
that mode is chosen; index.overlays.json (inline) serves the estate page. Every mode is a small per-body column (index =
position of the body in <slug>.json's files list) plus its own legend and the key of its source:

    community  lab communities (lab/communities.json, matched through lab/keys.json)
    drift      near-copy families and links (lab/drift.json; CANDIDATE)
    clarity    unique / copy / via / unreached (clarity/clarity.json)
    identity   unique / family-shared / near-copy-of verdicts (identity/identity-files.json)
    words      VEDIC words of the file's function clusters (identity-files.json 'vedic' candidates), with the
               GG2050-VEDIC id from vedic-@<graph commit>:data/dictionary.json where one exists (needs --src clones)
    element    periodic element of the code (periodic/periodic.json)
    importance size by lab importance (lab/importance.json)
    faraday    the measured Faraday rate (laws/laws.json law FA, only when it HOLDS)

Kuiper's first law: a mode is emitted only when its source lines up with the graph (same cut, or lab keys that name
repo@commit:path); otherwise it is left out and the page hides it. Photon rule: ids, short labels, numbers; never
code text. Positions are never stored. Readers are reused from tools/explore/visualise.py where they exist.

Standalone (to refresh after later extras have run):  python3 kuiper_overlays.py --graph G --site S [--out S/kuiper]
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA = 'repokuiper-overlays-v1'
MAX_WORDS = 3
DIM = '#2f343d'
OTHER = '#4c5a65'  # every category past the site palette
CLARITY_COLOURS = {'core': '#00ff88', 'copy': '#ffae00', 'via': '#66ccff', 'unreached': '#4c5a65'}
VERDICTS = [['unique', 'Unique', '#00ffff'], ['family-shared', 'Shares function families', '#66ccff'],
            ['near-copy-of', 'Near copy of another file', '#ffae00']]
WORD_COLOURS = ['#4c5a65', '#66ccff', '#00ffff', '#ffffff']  # 0 words .. 3 words


def _vis(extras_dir):
    """tools/explore/visualise.py, for its tested readers (lab, clarity, periodic, laws). None if unavailable."""
    for d in (extras_dir, os.path.dirname(HERE)):
        if d and os.path.isfile(os.path.join(d, 'visualise.py')):
            if d not in sys.path:
                sys.path.insert(0, d)
            try:
                import visualise  # noqa: E402
                return visualise
            except Exception as e:  # a broken sibling must not break the Kuiper build
                print('kuiper_overlays: visualise.py not importable (%s)' % e, file=sys.stderr)
                return None
    return None


def _load(p):
    try:
        with open(p, encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _exists(p):
    return bool(p) and os.path.exists(p)


def _key(site, rel, cut):
    return {'source': rel, 'cut': cut or ''}


class Join:
    """graph file id -> (repo, body index in <slug>.json). Bodies are sorted by path, as build.py writes them."""

    def __init__(self, g, per_repo):
        by = defaultdict(list)
        for gid, f in enumerate(g['files']):
            if f.get('repo') in per_repo:
                by[f['repo']].append((f['path'], gid))
        self.map = {}
        self.n = {}
        for repo, lst in by.items():
            lst.sort()
            names = [b[0] for b in per_repo[repo]['files']]
            if len(lst) != len(names) or any(p.rpartition('/')[2] != n for (p, _), n in zip(lst, names)):
                print('kuiper_overlays: %s bodies do not line up with the graph; skipped' % repo, file=sys.stderr)
                continue
            self.n[repo] = len(lst)
            for i, (_, gid) in enumerate(lst):
                self.map[gid] = (repo, i)

    def column(self, col, default=-1):
        """Graph-indexed column -> {repo: [value per body]}."""
        out = {r: [default] * n for r, n in self.n.items()}
        for gid, v in enumerate(col):
            hit = self.map.get(gid)
            if hit:
                out[hit[0]][hit[1]] = v
        return out


def _cats_local(col_by_repo, cats, palette, pattern):
    """Per repo: renumber categories to those present, largest first; the largest get the site palette."""
    res = {}
    for repo, col in col_by_repo.items():
        cnt = Counter(v for v in col if v >= 0)
        if not cnt:
            continue
        order = [c for c, _ in sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))]
        ix = {c: k for k, c in enumerate(order)}
        leg = []
        for k, c in enumerate(order):
            colour = palette[k] if k < len(palette) else OTHER  # few colours: fewer canvas batches, readable legend
            leg.append([cats[c][0], colour, cnt[c]])
        res[repo] = (leg, [ix.get(v, -1) for v in col], order)
    return res


def mode_community(vis, lab, g, J, pal):
    ov = vis.read_lab(lab, g).get('community') if vis else None
    if not ov:
        return {}
    out = {}
    hub_of = {k: c[2] for k, c in enumerate(ov['cats'])}
    for repo, (leg, v, order) in _cats_local(J.column(ov['v']), ov['cats'], pal,
                                             lambda c: vis.pattern_colour('community:%d' % c)).items():
        for k, c in enumerate(order):
            hit = J.map.get(hub_of.get(c, -1))
            leg[k].append(hit[1] if hit and hit[0] == repo else -1)  # hub body inside this repository, else -1
        out[repo] = {'title': 'Lab communities', 'state': 'measurement', 'legend': leg, 'v': v,
                     'key': _key(None, 'lab/communities.json', ov.get('cut')), 'rules': ov.get('rules', '')[:160]}
    return out


def mode_drift(vis, lab, g, J, pal):
    ov = vis.read_lab(lab, g).get('drift') if vis else None
    if not ov:
        return {}
    fam = J.column(ov['fam'])
    links, outside = defaultdict(list), defaultdict(Counter)
    e = ov['e']
    for k in range(0, len(e) - 2, 3):
        a, b, s = J.map.get(e[k]), J.map.get(e[k + 1]), e[k + 2]
        if a and b and a[0] == b[0]:
            links[a[0]].append([a[1], b[1], int(s)])
        else:
            for x, y in ((a, b), (b, a)):
                if x and y:
                    outside[x[0]][(x[1], y[0])] += 1
    safe = defaultdict(list)
    for gid in ov.get('safe') or []:
        hit = J.map.get(gid)
        if hit:
            safe[hit[0]].append(hit[1])
    out = {}
    cats = defaultdict(lambda: ['family'])
    for repo, (leg, v, order) in _cats_local(fam, cats, pal, lambda c: vis.pattern_colour('family:%d' % c)).items():
        for k, c in enumerate(order):
            leg[k][0] = 'family %d' % c
        xs = sorted([i, r, n] for (i, r), n in outside[repo].items())
        out[repo] = {'title': 'Near-copy drift', 'state': 'CANDIDATE', 'legend': leg, 'v': v,
                     'links': sorted(links[repo]), 'outside': xs, 'safe': sorted(safe[repo]),
                     'key': _key(None, 'lab/drift.json', ov.get('cut')), 'rules': ov.get('rules', '')[:160]}
    return out


def mode_clarity(vis, p, g, J):
    ov = vis.read_clarity(p, g) if vis and _exists(p) else None
    if not ov:
        return {}
    out = {}
    for repo, v in J.column(ov['v']).items():
        cnt = Counter(x for x in v if x >= 0)
        if not cnt:
            continue
        leg = [[c[0], c[1], cnt.get(k, 0)] for k, c in enumerate(ov['cats'])]
        out[repo] = {'title': 'Clarity', 'state': 'measurement', 'legend': leg, 'v': v,
                     'key': _key(None, 'clarity/clarity.json', ov.get('cut'))}
    return out


def mode_periodic(vis, p, g, J):
    ov = vis.read_periodic(p, g) if vis and _exists(p) else None
    if not ov:
        return {}
    out = {}
    per_ix = {c[2]: k for k, c in enumerate(ov['cats'])}
    for repo, col in J.column(ov['v']).items():
        used = sorted({x for x in col if x >= 0})
        if not used:
            continue
        ix = {e: k for k, e in enumerate(used)}
        els = [[x[0], x[1], str(x[2])[:40], x[3], x[4]] for x in (ov['els'][e] for e in used)]  # sym,num,title,period,status
        v = [ix.get(x, -1) for x in col]
        cnt = Counter(ov['els'][x][3] for x in col if x >= 0)
        leg = [[c[0], c[1], cnt.get(c[2], 0)] for c in ov['cats'] if cnt.get(c[2])]
        lix = {c[0]: k for k, c in enumerate(leg)}
        pc = [lix[ov['cats'][per_ix[e[3]]][0]] for e in els]  # element -> legend row (its period)
        out[repo] = {'title': 'Periodic element', 'state': 'measurement; CANDIDATE where marked', 'legend': leg,
                     'v': v, 'els': els, 'el_row': pc, 'key': _key(None, 'periodic/periodic.json', ov.get('cut'))}
    return out


def mode_importance(vis, lab, g, J):
    d = _load(os.path.join(lab, 'importance.json'))
    if not d or not vis:
        return {}
    keys = (_load(os.path.join(lab, 'keys.json')) or {}).get('k')
    al = vis.aligner(g, d.get('cut'), int(d.get('n') or 0) or None, keys)
    cols = d.get('cols') or {}
    pr, bt = cols.get('pr') or [], cols.get('bt') or []
    if al is None or not pr:
        return {}
    col = [-1] * len(g['files'])
    for i in range(len(pr)):
        j = al(i)
        if j is not None:
            col[j] = max(int(pr[i] or 0), int(bt[i] or 0) if i < len(bt) else 0)
    out = {}
    for repo, v in J.column(col).items():
        if max(v) <= 0:
            continue
        out[repo] = {'title': 'Importance (size)', 'state': 'measurement', 'size': True,
                     'legend': [['least important', '#2f343d', 0], ['most important', '#00ffff', 1000]], 'v': v,
                     'key': _key(None, 'lab/importance.json', d.get('cut')), 'rules': (d.get('scale') or '')[:120]}
    return out


def mode_identity(p, g, J, src=None):
    d = _load(p) if _exists(p) else None
    # full identity writes graph.cut; lite identity (CI without the full genome inputs) writes graph_cut
    if not d or ((d.get('graph') or {}).get('cut') or d.get('graph_cut')) != g.get('cut'):
        if d:
            print('kuiper_overlays: identity is from another cut; identity and words left out', file=sys.stderr)
        return {}, {}
    vix = {v[0]: k for k, v in enumerate(VERDICTS)}
    vids, vkey = vedic_ids(g, src)
    ident, words = {}, {}
    cols = {r: {'v': [-1] * n, 'sim': [0] * n, 'of': {}, 'w': [[] for _ in range(n)]} for r, n in J.n.items()}
    for sid, f in (d.get('files') or {}).items():
        hit = J.map.get(int(sid))
        if not hit:
            continue
        c = cols[hit[0]]
        ver = f.get('verdict') or {}
        c['v'][hit[1]] = vix.get(ver.get('verdict'), -1)
        if ver.get('similarity'):
            c['sim'][hit[1]] = int(round(100 * float(ver['similarity'])))
        of = J.map.get(ver.get('of_file')) if isinstance(ver.get('of_file'), int) else None
        if of:
            c['of'][hit[1]] = [of[0] if of[0] != hit[0] else '', of[1]]
        cand = sorted((f.get('vedic') or {}).get('candidates') or [], key=lambda x: -float(x.get('score') or 0))
        seen = []
        for x in cand:
            w = str(x.get('word') or '').strip().upper()[:32]
            if w and w not in seen:
                seen.append(w)
            if len(seen) >= MAX_WORDS:
                break
        c['w'][hit[1]] = seen
    key = {'source': 'identity/identity-files.json', 'cut': g.get('cut', ''),
           'graph_sha256': (d.get('graph') or {}).get('sha256', '')}
    for repo, c in cols.items():
        cnt = Counter(x for x in c['v'] if x >= 0)
        if cnt:
            ident[repo] = {'title': 'Identity', 'state': 'measurement',
                           'legend': [[t, col, cnt.get(k, 0)] for k, (_, t, col) in enumerate(VERDICTS)],
                           'v': c['v'], 'sim': c['sim'], 'of': sorted([i] + o for i, o in c['of'].items()), 'key': key}
        dic, fw = [], []
        dix = {}
        for ws in c['w']:
            row = []
            for w in ws:
                if w not in dix:
                    dix[w] = len(dic)
                    dic.append([w, vids.get(w, '')])  # VEDIC word and its GG2050-VEDIC id where the dictionary has one
                row.append(dix[w])
            fw.append(row)
        if dic:
            n = Counter(len(r) for r in fw)
            words[repo] = {'title': 'VEDIC words', 'state': 'CANDIDATE: VEDIC words for this file\'s function clusters',
                           'legend': [['%d word%s' % (k, '' if k == 1 else 's'), WORD_COLOURS[k], n.get(k, 0)]
                                      for k in range(MAX_WORDS + 1)],
                           'v': [len(r) for r in fw], 'dict': dic, 'fw': fw, 'key': key}
            if vkey:
                words[repo]['ids_key'] = vkey
    return ident, words


VEDIC_REPO = 'vedic-'
VEDIC_DICT = 'data/dictionary.json'


def vedic_ids(g, src):
    """VEDIC dictionary word -> GG2050-VEDIC id, read from the vedic- clone AT THE GRAPH'S COMMIT (same cut,
    read-only `git show`). Returns ({}, None) when there is no clone or no dictionary at that commit."""
    meta = next((r for r in g.get('repos') or [] if r.get('repo') == VEDIC_REPO), None)
    path = os.path.join(src or '', VEDIC_REPO)
    if not meta or not src or not os.path.isdir(path):
        return {}, None
    try:
        raw = subprocess.run(['git', '-C', path, 'show', '%s:%s' % (meta['commit'], VEDIC_DICT)],
                             capture_output=True, check=True, timeout=60).stdout
        d = json.loads(raw.decode('utf-8'))
    except (subprocess.SubprocessError, OSError, ValueError):
        return {}, None
    ids = {}
    for e in d.get('entries') or []:
        w, gid = str(e.get('word') or '').strip().upper(), str(e.get('gg_id') or '')
        if w and gid.startswith('GG2050-VEDIC-') and w not in ids:
            ids[w] = gid
    return ids, {'source': '%s@%s:%s' % (VEDIC_REPO, meta['commit'], VEDIC_DICT), 'cut': g.get('cut', '')}


def faraday(vis, p, g):
    if not vis or not _exists(p):
        return None
    try:
        fa = vis.read_faraday(p, g)
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not fa or fa.get('cut') != g.get('cut'):
        return None  # same build cut or nothing
    return {'title': 'Faraday pulse', 'state': 'law HOLDS (analogy, not physics)', 'k': fa['k'], 'n': fa['n'],
            'p': fa['p'], 'lift': fa.get('lift'), 'law': str(fa.get('law') or '')[:160],
            'key': {'source': 'laws/laws.json FA', 'cut': fa.get('cut', '')}}


def index_modes(per_repo_modes, index):
    """Estate page: one aggregate per repository body (bodies are repositories, in index.json order)."""
    repos = [b[0] for b in index.get('files') or []]
    modes = {}

    def share(mode, good, title, legend_title):
        vals = []
        for r in repos:
            m = per_repo_modes.get(r, {}).get(mode)
            if not m:
                vals.append(-1)
                continue
            n = sum(1 for x in m['v'] if x >= 0)
            vals.append(int(round(100 * sum(1 for x in m['v'] if x == good) / n)) if n else -1)
        if any(v >= 0 for v in vals):
            src = next(per_repo_modes[r][mode]['key'] for r in repos if mode in per_repo_modes.get(r, {}))
            modes[mode] = {'title': title, 'state': 'measurement', 'pct': True, 'v': vals, 'key': src,
                           'legend': [[legend_title + ' 0%', '#2f343d', 0], [legend_title + ' 100%', '#00ffff', 100]]}

    share('identity', 0, 'Identity: share of unique files', 'unique')
    share('clarity', 0, 'Clarity: share unique and in use', 'core')
    return modes


def build(ctx):
    g, per_repo, out = ctx['graph'], ctx['per_repo'], ctx.get('out') or ''
    slug = ctx.get('slug') or (lambda r: r.lower())
    site = ctx.get('site') or os.path.dirname(os.path.abspath(out))
    vis = _vis(ctx.get('extras_dir'))
    J = Join(g, per_repo)
    pal = list(getattr(vis, 'TOPIC_COLOURS', ['#00ffff', '#66ccff', '#ffffff']))
    lab = os.path.join(site, 'lab')
    modes = defaultdict(dict)

    def put(name, res):
        for repo, m in res.items():
            modes[repo][name] = m

    steps = [
        ('community', lambda: mode_community(vis, lab, g, J, pal) if os.path.isdir(lab) else {}),
        ('drift', lambda: mode_drift(vis, lab, g, J, pal) if os.path.isdir(lab) else {}),
        ('clarity', lambda: mode_clarity(vis, os.path.join(site, 'clarity', 'clarity.json'), g, J)),
        ('element', lambda: mode_periodic(vis, os.path.join(site, 'periodic', 'periodic.json'), g, J)),
        ('importance', lambda: mode_importance(vis, lab, g, J) if os.path.isdir(lab) else {}),
    ]
    for name, fn in steps:
        try:
            put(name, fn())
        except Exception as e:  # one bad source hides one mode, never the page
            print('kuiper_overlays: %s left out (%s: %s)' % (name, type(e).__name__, e), file=sys.stderr)
    try:
        ident, words = mode_identity(os.path.join(site, 'identity', 'identity-files.json'), g, J,
                                     ctx.get('src') or os.environ.get('EXPLORE_SRC', ''))
        put('identity', ident)
        put('words', words)
    except Exception as e:
        print('kuiper_overlays: identity left out (%s: %s)' % (type(e).__name__, e), file=sys.stderr)
    fa = faraday(vis, os.path.join(site, 'laws', 'laws.json'), g)
    files = {}
    for repo in per_repo:
        man = {}
        for name, m in sorted(modes.get(repo, {}).items()):
            fn = '%s.ov-%s.json' % (slug(repo), name)
            files[fn] = (dict(m, schema=SCHEMA, mode=name, repo=repo, n=len(per_repo[repo]['files'])))
            man[name] = {k: files[fn][k] for k in ('title', 'state', 'legend', 'key', 'size') if k in files[fn]}
            man[name]['file'] = 'ov-' + name
            if len(man[name]['legend']) > 12:  # the manifest stays small; the mode file has every row
                man[name]['legend'] = man[name]['legend'][:12] + [['%d more' % (len(m['legend']) - 12), DIM, 0]]
        if fa:
            man['faraday'] = fa
        files[slug(repo) + '.overlays.json'] = {'schema': SCHEMA, 'repo': repo, 'cut': g.get('cut', ''),
                                                'n': len(per_repo[repo]['files']), 'modes': man}
    idx = ctx.get('index')
    if idx:
        files['index.overlays.json'] = ({'schema': SCHEMA, 'repo': '', 'cut': g.get('cut', ''), 'inline': True,
                                              'n': len(idx.get('files') or []), 'modes': index_modes(modes, idx)})
    return files


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--graph', required=True)
    ap.add_argument('--site', required=True, help='explore-code folder holding lab/, clarity/, identity/, periodic/')
    ap.add_argument('--out', help='kuiper folder (default <site>/kuiper)')
    ap.add_argument('--src', default=os.environ.get('EXPLORE_SRC', ''), help='folder of clones (for VEDIC ids)')
    a = ap.parse_args(argv)
    out = a.out or os.path.join(a.site, 'kuiper')
    g = _load(a.graph)
    if not g:
        sys.exit('kuiper_overlays: cannot read %s' % a.graph)
    per_repo = {}
    for meta in g.get('repos') or []:
        d = _load(os.path.join(out, meta['repo'].lower() + '.json'))
        if d and d.get('repo') == meta['repo']:
            per_repo[meta['repo']] = d
    res = build({'graph': g, 'per_repo': per_repo, 'index': _load(os.path.join(out, 'index.json')), 'out': out,
                 'site': a.site, 'src': a.src, 'extras_dir': os.path.dirname(HERE), 'slug': lambda r: r.lower()})
    big = 0
    for name, obj in res.items():
        s = json.dumps(obj, separators=(',', ':'), ensure_ascii=False)
        big = max(big, len(s))
        with open(os.path.join(out, name), 'w', encoding='utf-8') as fh:
            fh.write(s)
    print('kuiper_overlays: wrote %d files to %s; largest %d bytes' % (len(res), out, big))


if __name__ == '__main__':
    sys.exit(main())
