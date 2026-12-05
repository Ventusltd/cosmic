#!/usr/bin/env python3
"""Explore Code visualiser: build_graph.json -> visual/index.html + visual/graph.json.

    python tools/explore/visualise.py --graph <explore-code>/build_graph.json --out <explore-code>/visual
    python tools/explore/visualise.py --from-parquet <explore-code>/data --out <explore-code>/visual

Reads the build graph (GRAPH-CONTRACT.md, schema explore-build-graph-v1) and writes:

  visual/graph.json  compact columnar data with every node's x/y precomputed here, deterministically,
                     for two layouts: the Pipeline (columns Ingest | Transform | Output | Unknown, repos
                     stacked inside each column) and the Estate map (repos packed as circles sized by
                     lines, top-level folders packed inside, files on a sunflower spiral in each folder).
  visual/index.html  one self-contained page (vanilla canvas, no library, works offline) with the
                     Pipeline, Estate map and Flow views, colour modes role | topic | stage | pattern,
                     a reachability overlay, search/command bar, filters and shareable URL hash state.
  visual/README.md   what the page shows and how it was made.

--from-parquet synthesises a contract-shaped graph from the build's Parquet tables (files.parquet,
sections.parquet) for use before build_graph.json exists: titles come from paths, `achieves` from the
stated capability, imports from the "Uses" links on the section pages (if ../s/ is beside the data
directory), role is approximated from path and capability words, stage is "unknown", entry/reachable
are null and pattern is the file name when the same name appears in 3+ files.

Same graph in, byte-identical files out: no clocks, no randomness, all orders sorted, coordinates
rounded to integers.
"""
import argparse
import colorsys
import glob
import html
import json
import math
import os
import posixpath
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, 'visual')

STAGES = ['ingest', 'transform', 'output', 'unknown']
STAGE_TITLES = ['Ingest', 'Transform', 'Engineering output', 'Unknown']
STAGE_COLOURS = ['#66ccff', '#00ff88', '#ff6666', '#4c5a65']

# Fallback palette, identical to GRAPH-CONTRACT.md "Palette" (website + Pipeline News scheme).
ROLES = [
    ('geodesy', 'Geodesy and coordinates', '#00ffff'),
    ('electrical', 'Electrical engineering', '#ffae00'),
    ('energy-data', 'Energy and market data', '#ffff00'),
    ('ingest', 'Ingest: fetch, load, parse', '#66ccff'),
    ('transform', 'Transform: maths, sorting, converting', '#00ff88'),
    ('render', 'Render: DOM, canvas, maps, HTML', '#ff6666'),
    ('interaction', 'Interaction: events, input, routing', '#ffd24a'),
    ('storage', 'Storage: DuckDB, Parquet, files', '#86e1d1'),
    ('test', 'Tests and checks', '#aef7d1'),
    ('automation', 'Automation, CI and build', '#8d95a3'),
    ('docs-config', 'Docs, config and manifests', '#a6adbb'),
    ('other', 'Other', '#4c5a65'),
]
TOPIC_TITLES = {
    'cables': 'Cables and conductors', 'solar-storage': 'Solar and storage design',
    'grid-network': 'Grid network and substations', 'maps-gis': 'Maps, GIS and field navigation',
    'markets-data': 'Electricity markets and data pipelines', 'kuiper-cosmos': 'Kuiper, cosmos and drawing engines',
    'agents-ai': 'AI agents and coordination', 'automation': 'Automation and CI', 'web-apps': 'Websites and apps',
}
# Topic colours: the same website/Pipeline News hues, in a different order so topic mode reads apart from role.
TOPIC_COLOURS = ['#ffae00', '#ffff00', '#0066ff', '#00ffff', '#00ff88', '#ff6666', '#ffd24a', '#8d95a3',
                 '#86e1d1', '#aef7d1', '#66ccff', '#a6adbb']
UNIQUE_GREY = '#2a3038'

# Pipeline layout (world units)
P_DOT, P_COLS, P_GAP, P_HEAD, P_GROUP_GAP, P_MARGIN = 22, 36, 520, 34, 26, 40
P_COLW = P_DOT * P_COLS
# Estate map layout
M_DOT, M_K, M_PAD = 10.0, 0.8, 6.0

TEXT_MAX = {'title': 100, 'achieves': 220, 'why': 180}
DEFINES_MAX = 12


# ---------------------------------------------------------------- utilities
def slug(s):
    return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-') or 'x'


def words_of(s):
    s = re.sub(r'([a-z0-9])([A-Z])', r'\1 \2', s or '')
    return [w for w in re.split(r'[^a-z0-9]+', s.lower()) if w]


def clip(s, n):
    s = ' '.join(str(s or '').split())
    return s if len(s) <= n else s[:n - 1].rstrip() + '…'


def fnv1a(s):
    h = 0x811c9dc5
    for b in s.encode('utf-8'):
        h = ((h ^ b) * 0x01000193) & 0xffffffff
    return h


def pattern_colour(key):
    """A stable, vivid hue per pattern key that sits on the black/cyan base."""
    h = fnv1a(key)
    hue = (h % 360) / 360.0
    light = 0.58 + ((h >> 9) % 3) * 0.06
    sat = 0.9 + ((h >> 13) % 2) * 0.1
    r, g, b = colorsys.hls_to_rgb(hue, light, sat)
    lum = lambda r, g, b: 0.2126 * r + 0.7152 * g + 0.0722 * b
    while lum(r, g, b) < 0.42:  # lift dark hues (blues, violets) so every pattern reads on black
        r, g, b = r + (1 - r) * 0.12, g + (1 - g) * 0.12, b + (1 - b) * 0.12
    return '#%02x%02x%02x' % (round(r * 255), round(g * 255), round(b * 255))


def humanise(path):
    base = posixpath.basename(path)
    stem = base.rsplit('.', 1)[0] if '.' in base[1:] else base
    w = ' '.join(re.sub(r'([a-z0-9])([A-Z])', r'\1 \2', stem).replace('_', ' ').replace('-', ' ').split())
    return (w[:1].upper() + w[1:]) if w else base


LANG = {'py': 'Python', 'js': 'JavaScript', 'mjs': 'JavaScript', 'cjs': 'JavaScript', 'ts': 'TypeScript',
        'html': 'HTML', 'htm': 'HTML', 'css': 'CSS', 'json': 'JSON', 'yml': 'YAML', 'yaml': 'YAML',
        'sh': 'Shell', 'md': 'Markdown', 'toml': 'TOML', 'sql': 'SQL', 'geojson': 'JSON'}

ROLE_WORDS = [  # adapter approximation only; build.py's own rule wins when build_graph.json exists
    ('geodesy', 'geo geodesy geodesic coord coords coordinates bearing bearings projection proj haversine lat lon '
                'latlon distance distances gis lidar terrain utm wgs84 osgb gps elevation'),
    ('electrical', 'cable cables voltage kv 132kv 33kv 11kv derating impedance ampacity conductor conductors '
                   'substation transformer current power fault busbar switchgear sld electrical'),
    ('energy-data', 'generation price prices market markets repd pipeline elexon bmrs energy tracking '
                    'interconnector interconnectors capacity'),
    ('ingest', 'fetch fetcher load loader loaders parse parser read reader import importer scrape scraper ingest '
               'crawler crawl download decode harvest'),
    ('storage', 'storage store db duckdb parquet sqlite cache persist save writer'),
    ('render', 'render renderer draw drawing canvas webgl svg view views ui chart charts paint style styles theme '
               'template templates page'),
    ('interaction', 'event events input nav navigation router routing controls control keyboard touch click'),
    ('transform', 'calc calcs calculate calculations compute math maths util utils convert converter sort index '
                  'transform engine model solver'),
]
ROLE_WORDSETS = [(r, set(w.split())) for r, w in ROLE_WORDS]


def approx_role(path, capability):
    e = path.rsplit('.', 1)[-1].lower() if '.' in posixpath.basename(path) else ''
    pw = set(words_of(path))
    if pw & {'test', 'tests', 'spec', 'smoke', 'proof', 'check', 'checks'} or re.search(r'(^|/)test_|_test\.|\.test\.|\.spec\.', path):
        return 'test'
    if '.github/workflows/' in path or pw & {'workflow', 'workflows', 'ci', 'build', 'release', 'deploy', 'makefile'}:
        return 'automation'
    if e in ('json', 'toml', 'yaml', 'yml', 'md', 'txt', 'cfg', 'ini', 'xml') and e != 'geojson':
        return 'docs-config'
    ws = pw | set(words_of(capability))
    for r, s in ROLE_WORDSETS:
        if ws & s:
            return r
    if e in ('html', 'htm', 'css'):
        return 'render'
    if e == 'sh':
        return 'automation'
    return 'other'


# ---------------------------------------------------------------- Parquet adapter
def graph_from_parquet(data_dir):
    import pyarrow.parquet as pq
    rows = pq.read_table(os.path.join(data_dir, 'files.parquet')).to_pylist()
    secs = pq.read_table(os.path.join(data_dir, 'sections.parquet')).to_pylist()
    rows.sort(key=lambda r: (r['section'], r['block']))
    files, key_of, at = [], {}, {}
    repo_commit = {}
    for r in rows:
        k = (r['repo'], r['path'])
        at[(r['section'], r['block'])] = k
        repo_commit.setdefault(r['repo'], r['commit_sha'])
        if k not in key_of:
            key_of[k] = len(files)
            files.append({'repo': r['repo'], 'path': r['path'], 'section': r['section'], 'block': r['block'],
                          'topic': r['topic'], 'capability': r['capability'] or '', 'lines': 0})
        f = files[key_of[k]]
        f['lines'] = max(f['lines'], r['line_to'])
        if not f['capability'] and r['capability']:
            f['capability'] = r['capability']
    # Imports from the "Uses" links of the section pages, when the pages sit beside data/.
    imports = {}
    sdir = os.path.join(os.path.dirname(os.path.abspath(data_dir)), 's')
    rx_sec = re.compile(r'<section id="f(\d+)">(.*?)</section>', re.S)
    rx_uses = re.compile(r'<dt>Uses</dt><dd>(.*?)</dd>', re.S)
    rx_link = re.compile(r'href="\.\./s/(\d+)\.html#f(\d+)"')
    for page in sorted(glob.glob(os.path.join(sdir, '*.html'))):
        m = re.match(r'(\d+)\.html$', os.path.basename(page))
        if not m:
            continue
        si = int(m.group(1))
        with open(page, encoding='utf-8') as fh:
            text = fh.read()
        for sm in rx_sec.finditer(text):
            src = at.get((si, int(sm.group(1))))
            um = rx_uses.search(sm.group(2))
            if src is None or not um:
                continue
            for lm in rx_link.finditer(um.group(1)):
                dst = at.get((int(lm.group(1)), int(lm.group(2))))
                if dst and dst != src:
                    imports.setdefault(key_of[src], set()).add(key_of[dst])
    names = {}
    for f in files:
        names[posixpath.basename(f['path'])] = names.get(posixpath.basename(f['path']), 0) + 1
    out_files, dependents = [], {}
    for i, f in enumerate(files):
        for j in imports.get(i, ()):
            dependents.setdefault(j, set()).add(i)
    width = max(4, len(str(len(secs))))
    for i, f in enumerate(files):
        base = posixpath.basename(f['path'])
        e = base.rsplit('.', 1)[-1].lower() if '.' in base else ''
        out_files.append({
            'id': i, 'repo': f['repo'], 'path': f['path'],
            'folder_hierarchy': [f['repo']] + f['path'].split('/')[:-1],
            'lang': LANG.get(e, e.upper() or 'Text'), 'lines': f['lines'],
            'section': f['section'], 'block': f['block'], 'topic': f['topic'],
            'title': humanise(f['path']), 'achieves': f['capability'], 'why': '', 'context': '',
            'essay_status': 'auto', 'stage': 'unknown',
            'imports': sorted(imports.get(i, ())), 'imports_external': [],
            'dependents': sorted(dependents.get(i, ())), 'defines': [], 'pure': False,
            'role': approx_role(f['path'], f['capability']),
            'pattern': base if names[base] >= 3 else '', 'entry': None, 'reachable': None,
        })
    tcount = {}
    for s in secs:
        tcount[s['topic']] = tcount.get(s['topic'], 0) + 1
    topics = [{'id': k, 'title': TOPIC_TITLES.get(k, k), 'sections': tcount[k]} for k in
              [t for t in TOPIC_TITLES if t in tcount] + sorted(t for t in tcount if t not in TOPIC_TITLES)]
    return {
        'schema': 'explore-build-graph-v1', 'cut': secs[0]['cut'] if secs else '',
        'base': 'https://ventusltd.github.io/cosmic/explore-code/',
        'topics': topics,
        'repos': [{'repo': r, 'commit': c, 'license': '', 'license_file': None, 'citation': False,
                   'readme_summary': ''} for r, c in sorted(repo_commit.items())],
        'sections': [{'section': s['section'], 'url': 's/%0*d.html' % (width, s['section']), 'topic': s['topic'],
                      'repos': list(s['repos']), 'lines': s['lines'], 'title': s['summary']} for s in secs],
        'files': out_files,
        'roles': [{'id': a, 'title': b, 'colour': c} for a, b, c in ROLES],
        'adapter': 'parquet',
    }


# ---------------------------------------------------------------- circle packing (port of d3 packSiblings)
def _place(b, a, c):
    dx, dy = b[0] - a[0], b[1] - a[1]
    d2 = dx * dx + dy * dy
    if d2:
        a2 = (a[2] + c[2]) ** 2
        b2 = (b[2] + c[2]) ** 2
        if a2 > b2:
            x = (d2 + b2 - a2) / (2 * d2)
            y = math.sqrt(max(0.0, b2 / d2 - x * x))
            c[0], c[1] = b[0] - x * dx - y * dy, b[1] - x * dy + y * dx
        else:
            x = (d2 + a2 - b2) / (2 * d2)
            y = math.sqrt(max(0.0, a2 / d2 - x * x))
            c[0], c[1] = a[0] + x * dx - y * dy, a[1] + x * dy + y * dx
    else:
        c[0], c[1] = a[0] + c[2], a[1]


def _intersects(a, b):
    dr = a[2] + b[2] - 1e-6
    dx, dy = b[0] - a[0], b[1] - a[1]
    return dr > 0 and dr * dr > dx * dx + dy * dy


class _N:
    __slots__ = ('c', 'next', 'prev')

    def __init__(self, c):
        self.c, self.next, self.prev = c, None, None


def _score(node):
    a, b = node.c, node.next.c
    ab = a[2] + b[2]
    dx = (a[0] * b[2] + b[0] * a[2]) / ab
    dy = (a[1] * b[2] + b[1] * a[2]) / ab
    return dx * dx + dy * dy


def pack_siblings(circles):
    """circles: list of [x, y, r] (mutated in place, centred on the origin). Returns the enclosing radius."""
    n = len(circles)
    if not n:
        return 0.0
    a = circles[0]
    a[0] = a[1] = 0.0
    if n == 1:
        return a[2]
    b = circles[1]
    a[0], b[0], b[1] = -b[2], a[2], 0.0
    if n > 2:
        _place(b, a, circles[2])
        a, b, c = _N(circles[0]), _N(circles[1]), _N(circles[2])
        a.next = c.prev = b
        b.next = a.prev = c
        c.next = b.prev = a
        i = 3
        while i < n:
            cc = circles[i]
            _place(a.c, b.c, cc)
            c = _N(cc)
            j, k, sj, sk = b.next, a.prev, b.c[2], a.c[2]
            retry = False
            while True:
                if sj <= sk:
                    if _intersects(j.c, c.c):
                        b = j
                        a.next, b.prev = b, a
                        retry = True
                        break
                    sj += j.c[2]
                    j = j.next
                else:
                    if _intersects(k.c, c.c):
                        a = k
                        a.next, b.prev = b, a
                        retry = True
                        break
                    sk += k.c[2]
                    k = k.prev
                if j is k.next:
                    break
            if retry:
                continue
            c.prev, c.next = a, b
            a.next = b.prev = c
            b = c
            aa = _score(a)
            c = c.next
            while c is not b:
                ca = _score(c)
                if ca < aa:
                    a, aa = c, ca
                c = c.next
            b = a.next
            i += 1
    # Enclosing circle: bounding-box centre, radius to the farthest edge (slightly loose, deterministic).
    x0 = min(c[0] - c[2] for c in circles)
    x1 = max(c[0] + c[2] for c in circles)
    y0 = min(c[1] - c[2] for c in circles)
    y1 = max(c[1] + c[2] for c in circles)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    r = max(math.hypot(c[0] - cx, c[1] - cy) + c[2] for c in circles)
    for c in circles:
        c[0] -= cx
        c[1] -= cy
    return r


# ---------------------------------------------------------------- layouts
def layout_pipeline(files, order_key):
    """Columns by stage; inside each column repos stacked (largest first), files on a dot grid."""
    xy = [None] * len(files)
    cols, groups = [], []
    H = 0
    for si, st in enumerate(STAGES):
        x0 = P_MARGIN + si * (P_COLW + P_GAP)
        members = [i for i, f in enumerate(files) if f['stage'] == st]
        by_repo = {}
        for i in members:
            by_repo.setdefault(files[i]['repo'], []).append(i)
        y = P_MARGIN + 60
        for repo in sorted(by_repo, key=lambda r: (-len(by_repo[r]), r)):
            ids = sorted(by_repo[repo], key=order_key)
            rows = (len(ids) + P_COLS - 1) // P_COLS
            gy = y
            y += P_HEAD
            for k, i in enumerate(ids):
                xy[i] = (x0 + (k % P_COLS) * P_DOT + P_DOT // 2, y + (k // P_COLS) * P_DOT + P_DOT // 2)
            h = P_HEAD + rows * P_DOT
            groups.append([si, x0, gy, P_COLW, h, repo, len(ids)])
            y += rows * P_DOT + P_GROUP_GAP
        cols.append([x0, x0 + P_COLW, STAGE_TITLES[si], len(members)])
        H = max(H, y)
    W = P_MARGIN * 2 + 4 * P_COLW + 3 * P_GAP
    return xy, {'W': W, 'H': H + P_MARGIN, 'cols': cols, 'groups': groups}


def layout_map(files, order_key):
    """Repos packed as circles (area ~ lines), top-level folders packed inside, files on a sunflower."""
    golden = math.pi * (3 - math.sqrt(5))
    by_repo = {}
    for i, f in enumerate(files):
        top = f['path'].split('/')[0] if '/' in f['path'] else '/'
        by_repo.setdefault(f['repo'], {}).setdefault(top, []).append(i)
    repo_circles = []  # [x, y, r, repo, folders]
    for repo in sorted(by_repo):
        folders = []
        for top in sorted(by_repo[repo]):
            ids = sorted(by_repo[repo][top], key=order_key)
            n = len(ids)
            lines = sum(max(1, files[i]['lines']) for i in ids)
            r = max(M_K * math.sqrt(lines), M_DOT * math.sqrt(n) * 0.62 + M_DOT)
            folders.append([0.0, 0.0, r + M_PAD, top, ids, r])
        folders.sort(key=lambda c: (-c[2], c[3]))
        R = pack_siblings(folders) + M_PAD * 3
        repo_circles.append([0.0, 0.0, R, repo, folders])
    repo_circles.sort(key=lambda c: (-c[2], c[3]))
    Rall = pack_siblings([c for c in repo_circles]) + 40
    xy = [None] * len(files)
    repos_out, dirs_out = [], []
    for rc in sorted(repo_circles, key=lambda c: c[3]):
        rx, ry = rc[0] + Rall, rc[1] + Rall
        repos_out.append([round(rx), round(ry), round(rc[2]), rc[3]])
        for fc in rc[4]:
            fx, fy, ids, r = rx + fc[0], ry + fc[1], fc[4], fc[5]
            dirs_out.append([round(fx), round(fy), round(r), fc[3]])
            n = len(ids)
            for k, i in enumerate(ids):
                rho = (r - M_DOT * 0.5) * math.sqrt((k + 0.5) / n)
                th = k * golden
                xy[i] = (round(fx + rho * math.cos(th), 1), round(fy + rho * math.sin(th), 1))
    return xy, {'W': round(2 * Rall), 'H': round(2 * Rall), 'repos': repos_out, 'dirs': dirs_out}


# ---------------------------------------------------------------- compile
def compile_visual(g, scale=1.0):
    """scale < 1 shortens the text fields (achieves, why, title, defines) to keep graph.json under budget."""
    files = [dict(f) for f in g['files']]
    tmax = {k: max(40, int(n * scale)) for k, n in TEXT_MAX.items()}
    dmax = max(3, int(DEFINES_MAX * scale))
    n = len(files)
    role_list = g.get('roles') or [{'id': a, 'title': b, 'colour': c} for a, b, c in ROLES]
    roles = [[r['id'], r.get('title', r['id']), r.get('colour') or dict((a, c) for a, _, c in ROLES).get(r['id'], '#4c5a65')]
             for r in role_list]
    role_ix = {r[0]: i for i, r in enumerate(roles)}
    if 'other' not in role_ix:
        role_ix['other'] = len(roles)
        roles.append(['other', 'Other', '#4c5a65'])
    topics = [[t['id'], t.get('title', t['id']), t.get('sections', 0)] for t in g.get('topics', [])]
    known = {t[0] for t in topics}
    for t in sorted({f.get('topic', '') for f in files} - known):
        topics.append([t, TOPIC_TITLES.get(t, t or 'none'), 0])
    for i, t in enumerate(topics):
        t.append(TOPIC_COLOURS[i % len(TOPIC_COLOURS)])
    topic_ix = {t[0]: i for i, t in enumerate(topics)}
    for f in files:
        if f.get('stage') not in STAGES:
            f['stage'] = 'unknown'
        if f.get('role') not in role_ix:
            f['role'] = 'other'

    def order_key(i):
        f = files[i]
        return (role_ix[f['role']], topic_ix.get(f.get('topic', ''), 0), f['path'])

    pxy, pipe = layout_pipeline(files, order_key)
    mxy, emap = layout_map(files, order_key)
    repo_names = sorted({f['repo'] for f in files})
    repo_ix = {r: i for i, r in enumerate(repo_names)}
    repo_lines = {}
    repo_files = {}
    for f in files:
        repo_lines[f['repo']] = repo_lines.get(f['repo'], 0) + int(f.get('lines') or 0)
        repo_files[f['repo']] = repo_files.get(f['repo'], 0) + 1
    repos = [[r, slug(r), repo_lines[r], repo_files[r]] for r in repo_names]
    for grp in pipe['groups']:
        grp[5] = repo_ix[grp[5]]
    for rc in emap['repos']:
        rc[3] = repo_ix[rc[3]]
    dirs, dir_ix = [], {}
    pat_count = {}
    for f in files:
        p = f.get('pattern') or ''
        if p:
            pat_count[p] = pat_count.get(p, 0) + 1
    pats = sorted((k for k, c in pat_count.items() if c >= 2), key=lambda k: (-pat_count[k], k))
    pat_ix = {k: i for i, k in enumerate(pats)}
    width = 4
    for s in g.get('sections', []):
        m = re.match(r's/(\d+)\.html', s.get('url', ''))
        if m:
            width = len(m.group(1))
            break
    col = {k: [] for k in ('r', 'd', 'b', 't', 'o', 's', 'l', 'sec', 'blk', 'ti', 'a', 'w', 'df', 'p', 'en', 're',
                           'px', 'py', 'mx', 'my')}
    tri = {True: 1, False: 0, None: 2}
    for i, f in enumerate(files):
        d, b = posixpath.split(f['path'])
        if d not in dir_ix:
            dir_ix[d] = len(dirs)
            dirs.append(d)
        title = clip(f.get('title') or humanise(f['path']), tmax['title'])
        col['r'].append(repo_ix[f['repo']])
        col['d'].append(dir_ix[d])
        col['b'].append(b)
        col['t'].append(topic_ix.get(f.get('topic', ''), 0))
        col['o'].append(role_ix[f['role']])
        col['s'].append(STAGES.index(f['stage']))
        col['l'].append(int(f.get('lines') or 0))
        col['sec'].append(int(f.get('section') or 0))
        col['blk'].append(int(f.get('block') or 0))
        col['ti'].append('' if title == humanise(f['path']) else title)
        col['a'].append(clip(f.get('achieves'), tmax['achieves']))
        col['w'].append(clip(f.get('why'), tmax['why']))
        col['df'].append(' '.join(str(x) for x in (f.get('defines') or [])[:dmax]))
        col['p'].append(pat_ix.get(f.get('pattern') or '', -1))
        col['en'].append(tri.get(f.get('entry'), 2))
        col['re'].append(tri.get(f.get('reachable'), 2))
        col['px'].append(pxy[i][0])
        col['py'].append(pxy[i][1])
        mx, my = mxy[i]
        col['mx'].append(int(mx) if mx == int(mx) else mx)
        col['my'].append(int(my) if my == int(my) else my)
    edges = set()
    for i, f in enumerate(files):
        for j in f.get('imports') or []:
            if isinstance(j, int) and 0 <= j < n and j != i:
                edges.add((i, j))
        for j in f.get('dependents') or []:
            if isinstance(j, int) and 0 <= j < n and j != i:
                edges.add((j, i))
    flat = []
    for a, b in sorted(edges):
        flat += [a, b]
    return {
        'schema': 'explore-visual-v1', 'cut': g.get('cut', ''), 'base': g.get('base', ''),
        'adapter': g.get('adapter', ''), 'sw': width,
        'roles': roles, 'topics': topics,
        'stages': [[STAGES[i], STAGE_TITLES[i], STAGE_COLOURS[i]] for i in range(4)],
        'repos': repos, 'dirs': dirs,
        'pats': [[k, pattern_colour(k), pat_count[k]] for k in pats], 'grey': UNIQUE_GREY,
        'n': col, 'e': flat, 'pipe': pipe, 'map': emap,
    }


# ---------------------------------------------------------------- page
def read_asset(name):
    with open(os.path.join(ASSETS, name), encoding='utf-8') as fh:
        return fh.read()


def render_page(v):
    E = lambda s: html.escape(str(s), quote=True)
    top_repos = sorted(v['repos'], key=lambda r: (-r[2], r[0]))[:30]
    repo_list = ''.join('<li><a href="../repos/%s.html">%s</a> (%d lines, %d files)</li>' % (E(r[1]), E(r[0]), r[2], r[3])
                        for r in top_repos)
    topic_list = ''.join('<li><a href="../topics/%s.html">%s</a></li>' % (E(t[0]), E(t[1])) for t in v['topics'] if t[0])
    legend = ''.join('<li data-k="%d"><i style="background:%s"></i>%s</li>' % (i, E(r[2]), E(r[1]))
                     for i, r in enumerate(v['roles']))
    page = read_asset('template.html')
    for k, val in (('{{CSS}}', read_asset('app.css')), ('{{JS}}', read_asset('app.js')),
                   ('{{REPO_LIST}}', repo_list), ('{{TOPIC_LIST}}', topic_list), ('{{LEGEND}}', legend),
                   ('{{NFILES}}', '%d' % len(v['n']['r'])), ('{{NREPOS}}', '%d' % len(v['repos'])),
                   ('{{NEDGES}}', '%d' % (len(v['e']) // 2)), ('{{CUT}}', E(v['cut']))):
        page = page.replace(k, val)
    return page


README = """# Explore Code visualiser

`index.html` draws the GlobalGrid2050 code estate ({nfiles} files, {nrepos} repositories, {nedges} resolved
imports) on one canvas, from `graph.json`, which `tools/explore/visualise.py` computes from `../build_graph.json`
(cut {cut}{adapter}). Every coordinate is computed in Python, deterministically; the browser only draws.

Views (keys 1, 2, 3):

- **Pipeline**: columns Ingest | Transform | Engineering output | Unknown (the build's stage rule), repositories
  stacked inside each column, files as dots. Edges of the hovered or selected file are drawn; "all edges"
  draws them bundled repository to repository.
- **Estate map**: repositories as circles sized by lines, top-level folders inside, files as dots.
- **Flow**: a matrix of import counts between categories of the current colour mode, plus stage to stage.

Colour modes (key c): **role** (default; the palette in build_graph.json `roles`, from the website and Pipeline
News scheme), topic, stage, and **pattern**: files sharing a pattern key get the same stable colour, unique files
are grey, so repeated logic shows as repeated colour across repositories. Legend entries filter.

Reachability (key r): entry points are drawn as bright rings and files not reached from any entry point are
hollow and counted as "candidates for review". This is a static reading, never a deletion list.

Search/command bar (key /): a file name, path, repository or defined name; or `repo:NAME`, `topic:ID`,
`role:ID`, `pipeline`, `map`, `flow`, `colour pattern`. The URL hash keeps the view, selection, colour mode and
filters, so links can be shared. Click a file to list what it uses and what uses it, and open its section page.
No script: the page still lists repositories and topics as plain links.
"""


BUDGET = 1900 * 1024  # bytes of graph.json; text is shortened step by step (deterministically) to fit


def write_outputs(g, out):
    for scale in (1.0, 0.8, 0.6, 0.45, 0.3, 0.0):
        v = compile_visual(g, scale)
        data = json.dumps(v, separators=(',', ':'), ensure_ascii=False)
        if len(data.encode('utf-8')) <= BUDGET:
            break
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, 'graph.json'), 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(data)
    with open(os.path.join(out, 'index.html'), 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(render_page(v))
    with open(os.path.join(out, 'README.md'), 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(README.format(nfiles=len(v['n']['r']), nrepos=len(v['repos']), nedges=len(v['e']) // 2,
                               cut=v['cut'] or 'unknown',
                               adapter='; synthesised from the Parquet tables' if v['adapter'] == 'parquet' else ''))
    return v, len(data.encode('utf-8'))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument('--graph', help='build_graph.json (contract explore-build-graph-v1)')
    src.add_argument('--from-parquet', metavar='DIR', help='explore-code/data directory (adapter)')
    ap.add_argument('--out', required=True, help='output directory, e.g. explore-code/visual')
    ap.add_argument('--dump-graph', help='with --from-parquet: also write the synthesised graph here')
    a = ap.parse_args(argv)
    if a.graph:
        with open(a.graph, encoding='utf-8') as fh:
            g = json.load(fh)
        if not str(g.get('schema', '')).startswith('explore-build-graph-v1'):
            print('WARNING: unexpected schema %r' % g.get('schema'), file=sys.stderr)
    else:
        g = graph_from_parquet(a.from_parquet)
        if a.dump_graph:
            with open(a.dump_graph, 'w', encoding='utf-8') as fh:
                json.dump(g, fh, separators=(',', ':'), ensure_ascii=False)
    v, size = write_outputs(g, a.out)
    print('visual: %d files, %d edges, %d repos, graph.json %.0f KB -> %s'
          % (len(v['n']['r']), len(v['e']) // 2, len(v['repos']), size / 1024, a.out))


if __name__ == '__main__':
    main()
