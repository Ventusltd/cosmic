#!/usr/bin/env python3
r"""tools/explore/build.py - Explore Code: the GlobalGrid2050 code estate as readable, linked web pages.

Run by .github/workflows/explore-code.yml on GitHub's machine. Nothing it writes is committed: the
pages and tables are published straight to GitHub Pages, so the repository does not grow.

  1. Read every public Ventusltd repository at its HEAD commit (one clone each, under --src).
  2. Code files only; no vendored, minified, binary or over-1 MB files.
  3. Unique: each git blob once, and only the newest of each family of timestamped versions
     (paths equal once 20YYMMDD[hhmm] stamps are masked).
  4. Anything matching a non-public repository digest (Kuiper's check_proof.leaks) is left out.
  5. Sorted by topic, repository and path, cut into sections of --min to --max lines.
  6. Each section is one static page with its code as plain text, so Gemini and other agents can
     read it with no script. Every file block is keyed repo@commit path:from-to with its blob SHA
     and a link to GitHub at those lines.
  7. Each file gets a VEDIC statement (docs/VEDIC-LANGUAGE.md in vedic-): Application, Capability,
     Uses, Produces, Cannot conclude, Evidence, State. Capability comes from a matching VEDIC
     dictionary meaning where one exists, otherwise from the file's own leading comment. It is a
     static reading and says so.
  8. The journey is computed, not designed: breadcrumbs (Explore Code > topic > repository >
     folder), previous/next, imports and imported-by, every definition linked to the dictionary,
     topic and repository pages linking down, every page linking back up.
  9. Parquet tables (code, files, sections, words) are the compact master copy. search.html runs
     DuckDB in the browser against code.parquet: full-text search with no search algorithm to tune.

Usage: python tools/explore/build.py --src CLONES --out _site/explore-code --base https://.../explore-code/
"""
import argparse
import collections
import datetime
import html
import json
import os
import posixpath
import re
import subprocess
import sys
import urllib.parse

E = html.escape
EXT = re.compile(r'\.(py|js|mjs|cjs|ts|tsx|jsx|html|htm|css|sh|ps1|bat|yml|yaml|sql|rs|go|c|cc|cpp|h|hpp|'
                 r'java|kt|swift|rb|php|r|jl|lua|toml|glsl|wgsl|vue|svelte)$', re.I)
SKIP = re.compile(r'(^|/)(node_modules|vendor|third_party|dist|build|\.git)/|\.min\.(js|css)$', re.I)
STAMP = re.compile(r'(?<!\d)(20\d{6}(?:T?\d{4,6}Z?)?)(?!\d)')
LANG = {'py': 'Python', 'js': 'JavaScript', 'mjs': 'JavaScript', 'cjs': 'JavaScript', 'ts': 'TypeScript',
        'tsx': 'TypeScript', 'jsx': 'JavaScript', 'html': 'HTML', 'htm': 'HTML', 'css': 'CSS', 'sh': 'Shell',
        'ps1': 'PowerShell', 'bat': 'Batch', 'yml': 'YAML', 'yaml': 'YAML', 'sql': 'SQL', 'toml': 'TOML'}
LINE_CAP = 400  # characters shown per line on a page; the Parquet table and GitHub keep every line whole
JSX = ('js', 'mjs', 'cjs', 'ts', 'tsx', 'jsx', 'html', 'htm', 'vue', 'svelte')
# Topics are assigned from whole words of the repository name and path (camelCase, snake_case and
# kebab-case split), first match wins, so "star" never matches "start". A word matches a keyword when it
# equals it, or, for keywords of 5+ letters, starts with it ("cables", "substations"). Order matters.
TOPICS = [
    ('cables', 'Cables and conductors', 'Sizing, derating, geometry and prices of AC and DC cables.',
     'cable conductor derating copper aluminium aluminum trench drill 132kv 33kv 11kv ampacity'),
    ('solar-storage', 'Solar and storage design', 'Solar PV layout, strings, battery storage and site design.',
     'solar pv bess battery inverter repower repowering floating panel panels irradiance yield array'),
    ('grid-network', 'Grid network and substations', 'Substations, network topology, single-line diagrams and connections.',
     'substation sld topology network dno tso interconnector interconnectors transformer feeder faraday ukpn ssen voltage busbar switchgear'),
    ('maps-gis', 'Maps, GIS and field navigation', 'Maps, geodesy, LiDAR, terrain and SatNav field journeys.',
     'atlas gridatlas satnav gis geo geodesy geojson lidar terrain map maps maplibre survey gps route routing walk soil tiles osm'),
    ('markets-data', 'Electricity markets and data pipelines', 'Generation, prices, project pipelines and news data.',
     'market markets price prices tracking generation elexon bmrs pipeline pipelinenews repd news datacentre datacentres federation registry companies dashboard energy'),
    ('kuiper-cosmos', 'Kuiper, cosmos and drawing engines', 'The code universe, wafers, stars and drawing engines.',
     'kuiper cosmic cosmos wafer galaxy galaxies star stars universe belt particle graphics drawing elements periodic stones trillion quantum'),
    ('agents-ai', 'AI agents and coordination', 'Agent start points, neural links, spiders, Vedic and Gemini bridges.',
     'agent agents neural spider spiders vedic gemini claude chatgpt codex llm prompt session sessions crawler teleprinter tokens'),
    ('automation', 'Automation and CI', 'GitHub workflows, checks, tests and build tooling.',
     'github workflow workflows test tests ci check checks proof tools scripts automation build'),
    ('web-apps', 'Websites and apps', 'Homepages, interfaces and the remaining applications.', ''),
]


def words_of(s):
    s = re.sub(r'([a-z0-9])([A-Z])', r'\1 \2', s)
    return [w for w in re.split(r'[^a-z0-9]+', s.lower()) if w]


TOPIC_RX = [(k, t, d, set(kw.split())) for k, t, d, kw in TOPICS]

JS_DEF = [(re.compile(r'^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)'), 'function'),
          (re.compile(r'^\s*(?:export\s+)?(?:default\s+)?class\s+([A-Za-z_$][\w$]*)'), 'class'),
          (re.compile(r'^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?'
                      r'(?:function\b|\([^)]*\)\s*=>|[A-Za-z_$][\w$]*\s*=>)'), 'function')]
PY_DEF = [(re.compile(r'^\s*(?:async\s+)?def\s+([A-Za-z_]\w*)'), 'function'),
          (re.compile(r'^\s*class\s+([A-Za-z_]\w*)'), 'class')]
SH_DEF = [(re.compile(r'^\s*(?:function\s+)?([A-Za-z_][\w-]*)\s*\(\)\s*\{'), 'function')]
YML_DEF = [(re.compile(r'^name:\s*["\']?([^"\'#\n]{2,80})'), 'workflow')]
JS_IMPORT = re.compile(r'''(?:^|\s)(?:import\s[^'"]*?from\s*|import\s*\(?\s*|require\(\s*)['"]([^'"]+)['"]''')
HTML_SRC = re.compile(r'''<script[^>]+src=["']([^"']+)["']''', re.I)
PY_IMPORT = re.compile(r'^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w.]+))')
JS_EXPORT = re.compile(r'^\s*export\s+(?:default\s+)?(?:async\s+)?(?:function\s*\*?|class|const|let|var)\s+([A-Za-z_$][\w$]*)')


def git(d, *a, binary=False):
    r = subprocess.run(['git', '-C', d] + list(a), capture_output=True)
    return r.stdout if binary else r.stdout.decode('utf-8', 'replace').strip()


def ext(path):
    return path.rsplit('.', 1)[-1].lower() if '.' in path.rsplit('/', 1)[-1] else ''


def slug(s):
    return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-') or 'x'


def load_leaks(kuiper_tools):
    if kuiper_tools and os.path.isfile(os.path.join(kuiper_tools, 'check_proof.py')):
        sys.path.insert(0, kuiper_tools)
        from check_proof import leaks
        return leaks
    print('WARNING: Kuiper check_proof not found; non-public digest check skipped', file=sys.stderr)
    return lambda text: 0


# ---------------------------------------------------------------- reading
def scan(src, leaks):
    files, left = [], collections.Counter()
    seen = set()
    for repo_dir in sorted(os.listdir(src), key=str.lower):
        d = os.path.join(src, repo_dir)
        if not os.path.isdir(os.path.join(d, '.git')):
            continue
        url = git(d, 'config', '--get', 'remote.origin.url')
        if not url.lower().startswith('https://github.com/ventusltd/'):
            continue
        repo = url.rstrip('/').split('/')[-1]
        repo = repo[:-4] if repo.endswith('.git') else repo
        if leaks(repo):
            continue
        commit = git(d, 'rev-parse', 'HEAD')
        listing = git(d, 'ls-tree', '-r', '-l', '-z', 'HEAD', binary=True).decode('utf-8', 'replace')
        items = []
        for ent in listing.split('\0'):
            if '\t' not in ent:
                continue
            meta, path = ent.split('\t', 1)
            mode, typ, sha, size = meta.split()
            if typ == 'blob' and size != '-' and 0 < int(size) <= 1_000_000 and EXT.search(path) and not SKIP.search(path):
                items.append((path, sha))
        p = subprocess.Popen(['git', '-C', d, 'cat-file', '--batch'], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        for path, sha in items:
            p.stdin.write((sha + '\n').encode())
            p.stdin.flush()
            hdr = p.stdout.readline().split()
            if len(hdr) < 3 or hdr[1] == b'missing':
                left['not fetched'] += 1
                continue
            n = int(hdr[2])
            data = p.stdout.read(n)
            p.stdout.read(1)
            if sha in seen or b'\0' in data[:8000]:
                continue
            seen.add(sha)
            lines = data.decode('utf-8', 'replace').split('\n')
            if lines and lines[-1] == '':
                lines.pop()
            if not lines or n / len(lines) > 400:
                left['minified or one-line'] += 1
                continue
            files.append({'repo': repo, 'commit': commit, 'path': path, 'blob': sha, 'lines': lines})
        p.stdin.close()
        p.wait()
    newest = {}
    for f in files:
        fam = f['repo'] + '|' + STAMP.sub('#', f['path'])
        key = (max(STAMP.findall(f['path']) or ['']), f['path'])
        if fam not in newest or key > newest[fam][0]:
            newest[fam] = (key, f)
    left['older timestamped versions'] = len(files) - len(newest)
    kept = []
    for _, f in newest.values():
        if leaks(f['path']) or leaks('\n'.join(f['lines'])):
            left['matches a non-public digest'] += 1
            continue
        kept.append(f)
    return kept, left


# ---------------------------------------------------------------- understanding
def definitions(path, lines):
    e = ext(path)
    rules = PY_DEF if e == 'py' else SH_DEF if e == 'sh' else YML_DEF if e in ('yml', 'yaml') else \
        JS_DEF if e in JSX else []
    out = []
    for i, line in enumerate(lines, 1):
        if len(line) <= 400:
            for rx, kind in rules:
                m = rx.match(line)
                if m:
                    out.append((m.group(1).strip(), kind, i))
                    break
    return out


STATUS_NOTE = re.compile(
    r'^\W*(copied|copy of|retired|deprecated|legacy|archived|frozen|superseded|do not (edit|modify)|auto-?generated|'
    r'generated (by|from)|candidate|regional candidate|v\d+(\.\d+)*\s*[:\-]|version\s+\d|orient-?\d|generation\s+\d|'
    r'eslint|@ts-|prettier|spdx|copyright|licen[cs]e|todo|fixme|hack|note:|see |https?://|family #|\d{8,})',
    re.I)


def clean_comment(text):
    text = re.sub(r'<[^>]+>', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip(' -=*#/!"\'')
    if len(text) < 12 or not re.search(r'[a-zA-Z]{3,}\s+[a-zA-Z]{2,}', text):
        return ''
    if STATUS_NOTE.search(text) or text.isupper():
        return ''
    m = re.match(r'(.{12,220}?[.!?])(\s|$)', text)
    return (m.group(1) if m else text[:200].rsplit(' ', 1)[0] + '…')


def capability_of(path, lines):
    """The file's own statement of purpose: leading docstring or comment, HTML title, workflow name."""
    e = ext(path)
    head = '\n'.join(lines[:60])
    if e in ('html', 'htm'):
        for rx in (r'<meta\s+name=["\']description["\']\s+content=["\']([^"\']+)', r'<title>([^<]+)</title>'):
            m = re.search(rx, head, re.I)
            if m and clean_comment(m.group(1)):
                return clean_comment(m.group(1))
    if e in ('yml', 'yaml'):
        m = re.search(r'^name:\s*["\']?([^"\'#\n]+)', head, re.M)
        c = ''
        cm = re.findall(r'^\s*#\s?(.*)$', head, re.M)
        if cm:
            c = clean_comment(' '.join(cm[:6]))
        return c or ('Workflow "%s".' % m.group(1).strip() if m else '')
    if e == 'py':
        m = re.search(r'^\s*(?:#![^\n]*\n)?(?:#[^\n]*\n)*\s*[rubRUB]*("""|\'\'\')(.*?)\1', head, re.S)
        if m and clean_comment(m.group(2)):
            return clean_comment(re.sub(r'^[\w./-]+\s+-\s+', '', m.group(2).strip()))
    block = re.match(r'\s*(?:#![^\n]*\n)?\s*/\*\*?(.*?)\*/', head, re.S)
    if block and clean_comment(block.group(1)):
        return clean_comment(block.group(1))
    cm = []
    for line in lines[:40]:
        s = line.strip()
        if s.startswith(('//', '#')) and not s.startswith('#!'):
            cm.append(s.lstrip('/#').strip())
        elif s and cm:
            break
        elif s and not s.startswith(("'use", '"use', '<!doctype', '<!DOCTYPE', '<html', '<meta', '<head')):
            if not cm:
                continue
    return clean_comment(' '.join(cm)) if cm else ''


def imports_of(path, lines):
    e = ext(path)
    out = []
    text = '\n'.join(lines[:400])
    if e in JSX:
        out += JS_IMPORT.findall(text)
        if e in ('html', 'htm'):
            out += HTML_SRC.findall(text)
    elif e == 'py':
        for line in lines[:200]:
            m = PY_IMPORT.match(line)
            if m:
                out.append(m.group(1) or m.group(2))
    seen, res = set(), []
    for x in out:
        if x not in seen and len(x) < 200:
            seen.add(x)
            res.append(x)
    return res


def exports_of(path, lines, defs):
    e = ext(path)
    if e in JSX:
        ex = [m.group(1) for l in lines if (m := JS_EXPORT.match(l))]
        if ex:
            return ex
    if e == 'py':
        return [n for n, k, i in defs if not n.startswith('_') and not lines[i - 1].startswith((' ', '\t'))]
    return [n for n, k, i in defs if k != 'workflow']


def load_vedic(src):
    """Curated meanings from vedic-/data/dictionary.json, indexed by the function each translates."""
    p = os.path.join(src, 'vedic-', 'data', 'dictionary.json')
    by_name = collections.defaultdict(list)
    if not os.path.isfile(p):
        print('VEDIC dictionary not found at %s; statements use comments only' % p, file=sys.stderr)
        return by_name
    for e in json.load(open(p, encoding='utf-8')).get('entries', []):
        parts = (e.get('translation_ref') or '').split(':')
        ref = parts[-1].strip()
        if ref and e.get('word'):
            e = dict(e, _modules=[t.lower() for t in parts[:-1] if t and not t.isdigit() and t not in ('source', 'engine')])
            by_name[ref].append(e)
    return by_name


def vedic_matches(f, vedic):
    """A meaning attaches only to a distinctive name, or where its module appears in the file's path."""
    out, path = [], (f['repo'] + '/' + f['path']).lower()
    for n, k, i in f['defs']:
        distinctive = len(n) >= 8 and re.search(r'[a-z][A-Z]', n)
        for e in vedic.get(n, []):
            if (distinctive or any(m in path for m in e['_modules'])) and e not in out:
                out.append(e)
    return out


def topic_of(f):
    words = words_of(f['repo'] + '/' + f['path'])
    if f['path'].startswith('.github/'):
        return 'automation'
    for k, t, d, kws in TOPIC_RX:
        for w in words:
            if w in kws or any(len(kw) >= 5 and w.startswith(kw) for kw in kws):
                return k
    return 'web-apps'


def resolve_import(f, spec, by_path):
    """A relative import resolved to another file in the same repository, or None."""
    if f['path'].endswith('.py'):
        cand = spec.replace('.', '/')
        base = posixpath.dirname(f['path'])
        for c in (posixpath.join(base, cand + '.py'), cand + '.py', posixpath.join(cand, '__init__.py')):
            if (f['repo'], c) in by_path:
                return by_path[(f['repo'], c)]
        return None
    if not spec.startswith(('.', '/')) or spec.startswith('//'):
        return None
    spec = spec.split('?')[0].split('#')[0]
    target = posixpath.normpath(posixpath.join(posixpath.dirname(f['path']), spec)) if spec.startswith('.') else spec.lstrip('/')
    for c in (target, target + '.js', target + '.mjs', target + '.ts', target + '/index.js'):
        if (f['repo'], c) in by_path:
            return by_path[(f['repo'], c)]
    return None


# ---------------------------------------------------------------- cutting
def sectionise(files, lo, hi):
    sections, cur, n = [], [], 0

    def flush():
        nonlocal cur, n
        if cur:
            sections.append(cur)
        cur, n = [], 0

    prev_topic = None
    for fi, f in enumerate(files):
        if prev_topic is not None and f['topic'] != prev_topic and n >= lo // 2:
            flush()
        prev_topic = f['topic']
        start, total = 1, len(f['lines'])
        while start <= total:
            left = total - start + 1
            if n + left <= hi:
                cur.append((fi, start, total))
                n += left
                start = total + 1
            elif n >= lo:
                flush()
            else:
                take = hi - n
                cur.append((fi, start, start + take - 1))
                start += take
                n += take
                flush()
    flush()
    return sections


# ---------------------------------------------------------------- writing
CSS = """body{background:#000;color:#e8e8e8;font:15px/1.55 ui-monospace,Menlo,Consolas,monospace;margin:0}
header,nav,main,footer{max-width:1100px;margin:0 auto;padding:0 18px}a{color:#66ccff}
.brand{color:#66ccff;margin:20px 0 2px;font-size:13px;letter-spacing:.06em}h1{font-size:22px;margin:4px 0 8px}
h2{font-size:16px;margin:28px 0 6px;overflow-wrap:anywhere}h3{font-size:14px;margin:18px 0 4px}
nav{display:flex;gap:16px;flex-wrap:wrap;padding-top:10px;padding-bottom:10px;border-bottom:1px solid #333}
.crumbs{font-size:13px;color:#aaa;margin:6px 0}.k{color:#999;font-size:12px;overflow-wrap:anywhere}
pre{background:#0b0b0b;border:1px solid #222;padding:12px;overflow-x:auto;font-size:13px;line-height:1.5;tab-size:4}
dl.v{display:grid;grid-template-columns:max-content 1fr;gap:2px 14px;font-size:13px;margin:8px 0}dl.v dt{color:#66ccff}
dl.v dd{margin:0;overflow-wrap:anywhere}table{border-collapse:collapse;width:100%;font-size:13px}
td,th{border-bottom:1px solid #222;padding:5px 8px;text-align:left;vertical-align:top}th{color:#66ccff}
input,button{background:#111;color:#eee;border:1px solid #444;padding:7px;font:inherit}p{max-width:900px}
:target{outline:1px solid #66ccff}ul.links{columns:2 320px}li{margin:4px 0}
"""


class Site:
    def __init__(self, out, base):
        self.out, self.base = out, base

    def write(self, rel, title, desc, body, depth):
        up = '../' * depth
        doc = ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
               '<meta name="viewport" content="width=device-width,initial-scale=1"><title>%s</title>'
               '<meta name="description" content="%s"><link rel="canonical" href="%s">'
               '<link rel="stylesheet" href="%sexplore.css"></head><body>%s'
               '<footer><p class="k">GlobalGrid2050 Explore Code · funded by VENTUS LTD · code under each repository\'s '
               'own licence · <a href="%sindex.html">index</a> · <a href="%ssearch.html">search</a> · '
               '<a href="%sllms.txt">llms.txt</a></p></footer></body></html>\n'
               % (E(title), E(desc[:300]), self.base + rel, up, body, up, up, up))
        p = os.path.join(self.out, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(doc)


def build(src, out, base, lo, hi, kuiper_tools):
    leaks = load_leaks(kuiper_tools)
    files, left = scan(src, leaks)
    vedic = load_vedic(src)
    for f in files:
        f['topic'] = topic_of(f)
    order = {k: i for i, (k, *_r) in enumerate(TOPICS)}
    files.sort(key=lambda f: (order[f['topic']], f['repo'].lower(), f['path']))
    by_path = {(f['repo'], f['path']): i for i, f in enumerate(files)}
    for f in files:
        f['defs'] = definitions(f['path'], f['lines'])
        f['cap'] = capability_of(f['path'], f['lines'])
        f['imports'] = imports_of(f['path'], f['lines'])
        f['exports'] = exports_of(f['path'], f['lines'], f['defs'])
        f['vedic'] = vedic_matches(f, vedic)
    imported_by = collections.defaultdict(list)
    for i, f in enumerate(files):
        f['links'] = []
        for spec in f['imports']:
            j = resolve_import(f, spec, by_path)
            if j is not None and j != i:
                f['links'].append(j)
                imported_by[j].append(i)

    sections = sectionise(files, lo, hi)
    width = max(4, len(str(len(sections))))
    sname = lambda i: 's/%0*d.html' % (width, i)
    first_section = {}
    for si, parts in enumerate(sections, 1):
        for bi, (fi, a, b) in enumerate(parts, 1):
            first_section.setdefault(fi, (si, bi))
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S+00:00')
    site = Site(out, base)
    os.makedirs(out, exist_ok=True)
    open(os.path.join(out, 'explore.css'), 'w').write(CSS)
    topic_title = {k: t for k, t, d, _ in TOPIC_RX}
    topic_desc = {k: d for k, t, d, _ in TOPIC_RX}

    def flink(fi, up):
        si, bi = first_section[fi]
        f = files[fi]
        return '<a href="%s%s#f%d">%s / %s</a>' % (up, sname(si), bi, E(f['repo']), E(f['path']))

    def crumbs(topic, repo=None, folder=None, up=''):
        c = ['<a href="%sindex.html">Explore Code</a>' % up,
             '<a href="%stopics/%s.html">%s</a>' % (up, topic, E(topic_title[topic]))]
        if repo:
            c.append('<a href="%srepos/%s.html">%s</a>' % (up, slug(repo), E(repo)))
        if folder:
            c.append(E(folder))
        return '<p class="crumbs">%s</p>' % ' › '.join(c)

    words = []
    code_rows = []
    section_meta = []
    for si, parts in enumerate(sections, 1):
        tcount = collections.Counter(files[fi]['topic'] for fi, a, b in parts)
        topic = tcount.most_common(1)[0][0]
        repos = list(dict.fromkeys(files[fi]['repo'] for fi, a, b in parts))
        lines_n = sum(b - a + 1 for fi, a, b in parts)
        langs = collections.Counter()
        blocks, toc = [], []
        for bi, (fi, a, b) in enumerate(parts, 1):
            f = files[fi]
            langs[LANG.get(ext(f['path']), ext(f['path']).upper() or 'text')] += b - a + 1
            q = urllib.parse.quote(f['path'])
            gh = 'https://github.com/Ventusltd/%s/blob/%s/%s#L%d-L%d' % (f['repo'], f['commit'], q, a, b)
            local_defs = [(n, k, i) for n, k, i in f['defs'] if a <= i <= b]
            for n, k, i in local_defs:
                if not leaks(n):
                    words.append((n, k, f['repo'], f['path'], i, si, bi))
            for i in range(a, b + 1):
                code_rows.append((f['repo'], f['path'], i, f['lines'][i - 1], si, bi))
            cont = '' if a == 1 else ' (continued from <a href="../%s#f%d">section %d</a>)' % (
                sname(first_section[fi][0]), first_section[fi][1], first_section[fi][0])
            ved = ''
            if f['vedic']:
                ved = ''.join('<dt>VEDIC</dt><dd><strong>%s</strong> (%s): %s%s. %s → %s</dd>'
                              % (E(e['word']), E(e.get('gg_id', '')), E(e.get('estate_group') or ''),
                                 (' · ' + E(e['discipline'])) if e.get('discipline') else '',
                                 E(', '.join(e.get('inputs') or [])), E(str(e.get('output') or '')))
                              for e in f['vedic'][:3])
            uses = [flink(j, '../') for j in f['links'][:8]]
            ext_uses = [E(s) for s in f['imports'] if resolve_import(f, s, by_path) is None][:8]
            usedby = [flink(j, '../') for j in imported_by.get(fi, [])[:8]]
            defs_html = ', '.join('<a href="../words/%s.html#%s">%s</a>' % (word_page_of(n), slug(n), E(n))
                                  for n, k, i in local_defs[:30])
            folder = posixpath.dirname(f['path']) or '/'
            blocks.append(
                '<section id="f%d"><h2>%s / %s · lines %d–%d of %d</h2>%s'
                '<dl class="v"><dt>Application</dt><dd><a href="../repos/%s.html">%s</a> · %s</dd>'
                '<dt>Capability</dt><dd>%s</dd>%s'
                '<dt>Uses</dt><dd>%s</dd><dt>Used by</dt><dd>%s</dd><dt>Produces</dt><dd>%s</dd>'
                '<dt>Defines here</dt><dd>%s</dd>'
                '<dt>Cannot conclude</dt><dd>Whether this code runs, is used by a live app today, or is correct. '
                'This is a static reading.</dd>'
                '<dt>Evidence</dt><dd>%s@%s %s:%d-%d · blob %s · <a href="%s">GitHub at these lines</a></dd>'
                '<dt>State</dt><dd>%s</dd></dl><pre><code>%s</code></pre></section>'
                % (bi, E(f['repo']), E(f['path']), a, b, len(f['lines']), cont,
                   slug(f['repo']), E(f['repo']), E(folder),
                   E(f['cap']) if f['cap'] else 'Not stated in the file. ' + (
                       'Defines ' + ', '.join(E(n) for n, k, i in f['defs'][:6]) + '.' if f['defs'] else ''),
                   ved, ', '.join(uses + ext_uses) or 'none found', ', '.join(usedby) or 'none found',
                   E(', '.join(f['exports'][:12])) or 'none declared', defs_html or 'none',
                   E(f['repo']), f['commit'], E(f['path']), a, b, f['blob'], E(gh),
                   ('VEDIC meaning matched by function name; ' if f['vedic'] else '') +
                   ('capability from the file\'s own comment' if f['cap'] else 'no stated capability'),
                   E('\n'.join(l if len(l) <= LINE_CAP else l[:LINE_CAP] + '  … [line shortened here: %s characters; full line on GitHub]' % format(len(l), ',')
                                for l in f['lines'][a - 1:b]))))
            toc.append('<li><a href="#f%d">%s / %s</a> lines %d–%d%s</li>'
                       % (bi, E(f['repo']), E(f['path']), a, b, (' · ' + E(f['cap'][:90])) if f['cap'] else ''))
        caps = [files[fi]['cap'] for fi, a, b in parts if files[fi]['cap']]
        summary = '%s lines of %s from %s, in %d file%s.' % (
            format(lines_n, ','), ' and '.join('%s' % l for l, c in langs.most_common(3)),
            ', '.join(repos[:3]) + (' and %d more' % (len(repos) - 3) if len(repos) > 3 else ''),
            len(parts), '' if len(parts) == 1 else 's')
        if caps:
            summary += ' ' + caps[0]
        section_meta.append({'section': si, 'topic': topic, 'repos': repos, 'lines': lines_n, 'summary': summary,
                             'parts': parts})
        prev = '<a href="../%s" rel="prev">← Section %d</a>' % (sname(si - 1), si - 1) if si > 1 else ''
        nxt = '<a href="../%s" rel="next">Section %d →</a>' % (sname(si + 1), si + 1) if si < len(sections) else ''
        nav = '<nav>%s<a href="../topics/%s.html">%s</a><a href="../index.html">All topics</a><a href="../search.html">Search</a>%s</nav>' % (
            prev, topic, E(topic_title[topic]), nxt)
        f0 = files[parts[0][0]]
        body = ('<header><p class="brand">GLOBALGRID2050 / EXPLORE CODE</p>%s<h1>Section %d of %d: %s</h1>'
                '<p>%s</p><p class="k">Cut %s. A copy for reading; the repository at the stated commit is the source.</p>'
                '</header>%s<main><h2>In this section</h2><ol>%s</ol>%s</main>%s'
                % (crumbs(topic, f0['repo'], posixpath.dirname(f0['path']) or '/', '../'), si, len(sections),
                   E(topic_title[topic]), E(summary), stamp, nav, ''.join(toc), ''.join(blocks), nav))
        site.write(sname(si), 'Explore Code %d: %s (%s)' % (si, ', '.join(repos[:2]), topic_title[topic]),
                   summary, body, 1)

    # Repository pages
    by_repo = collections.defaultdict(list)
    for m in section_meta:
        for r in m['repos']:
            by_repo[r].append(m)
    repo_files = collections.defaultdict(list)
    for fi, f in enumerate(files):
        repo_files[f['repo']].append(fi)
    for r, ms in by_repo.items():
        folders = collections.defaultdict(list)
        for fi in repo_files[r]:
            folders[posixpath.dirname(files[fi]['path']) or '/'].append(fi)
        main_topic = collections.Counter(files[fi]['topic'] for fi in repo_files[r]).most_common(1)[0][0]
        fl = ''.join('<h3>%s</h3><ul class="links">%s</ul>' % (
            E(folder), ''.join('<li>%s%s</li>' % (flink(fi, '../'), (' · ' + E(files[fi]['cap'][:80])) if files[fi]['cap'] else '')
                               for fi in fis)) for folder, fis in sorted(folders.items()))
        n_lines = sum(len(files[fi]['lines']) for fi in repo_files[r])
        body = ('<header><p class="brand">GLOBALGRID2050 / EXPLORE CODE</p>%s<h1>%s</h1><p>%s lines of unique code in %d '
                'files, across %d sections. <a href="https://github.com/Ventusltd/%s">Repository on GitHub</a>.</p></header>'
                '<nav><a href="../index.html">All topics</a><a href="../topics/%s.html">%s</a><a href="../search.html">Search</a></nav>'
                '<main><h2>Sections</h2><ul class="links">%s</ul><h2>Files by folder</h2>%s</main>'
                % (crumbs(main_topic, r, None, '../'), E(r), format(n_lines, ','), len(repo_files[r]), len(ms), E(r),
                   main_topic, E(topic_title[main_topic]),
                   ''.join('<li><a href="../%s">Section %d</a> · %s</li>' % (sname(m['section']), m['section'], E(m['summary'][:120]))
                           for m in ms), fl))
        site.write('repos/%s.html' % slug(r), '%s: code explained (Explore Code)' % r,
                   'Every unique code file in the %s repository, by folder, with plain-English capabilities.' % r, body, 1)

    # Topic pages
    for k, t, d, _ in TOPIC_RX:
        ms = [m for m in section_meta if m['topic'] == k]
        if not ms:
            continue
        rs = collections.Counter(files[fi]['repo'] for fi in range(len(files)) if files[fi]['topic'] == k)
        caps = [(fi, files[fi]['cap']) for fi in range(len(files)) if files[fi]['topic'] == k and files[fi]['cap']][:40]
        body = ('<header><p class="brand">GLOBALGRID2050 / EXPLORE CODE</p>%s<h1>%s</h1><p>%s</p><p>%d sections, %s lines '
                'from %d repositories.</p></header><nav><a href="../index.html">All topics</a><a href="../search.html">Search</a></nav>'
                '<main><h2>Repositories</h2><ul class="links">%s</ul><h2>What the code says it does</h2><ul>%s</ul>'
                '<h2>Sections</h2><ol>%s</ol></main>'
                % (crumbs(k, None, None, '../'), E(t), E(d), len(ms), format(sum(m['lines'] for m in ms), ','), len(rs),
                   ''.join('<li><a href="../repos/%s.html">%s</a> (%d files)</li>' % (slug(r), E(r), c) for r, c in rs.most_common()),
                   ''.join('<li>%s: %s</li>' % (flink(fi, '../'), E(c)) for fi, c in caps),
                   ''.join('<li value="%d"><a href="../%s">Section %d</a> · %s</li>' % (m['section'], sname(m['section']), m['section'], E(m['summary']))
                           for m in ms)))
        site.write('topics/%s.html' % k, '%s: GlobalGrid2050 code explained' % t, d, body, 1)

    # Words
    grouped = collections.OrderedDict()
    for w in sorted(words, key=lambda w: (w[0].lower(), w[0], w[5], w[6])):
        grouped.setdefault(w[0], []).append(w)
    pages = collections.defaultdict(list)
    for n, locs in grouped.items():
        pages[word_page_of(n)].append((n, locs))
    for pg, entries in pages.items():
        tr = ''.join('<tr id="%s"><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
            slug(n), E(n), E(locs[0][1]),
            ' '.join(sorted({'<a href="../%s#f%d">%d</a>' % (sname(w[5]), w[6], w[5]) for w in locs})),
            ' · '.join(E(e['word']) for e in vedic.get(n, [])[:2] if len(n) >= 8 and re.search(r'[a-z][A-Z]', n))) for n, locs in entries)
        body = ('<header><p class="brand">GLOBALGRID2050 / EXPLORE CODE / WORDS</p><h1>Words: %s</h1><p>Functions, classes and '
                'workflows defined in the code. The numbers are sections; each opens at the defining file. VEDIC shows a curated '
                'meaning where one exists.</p></header><nav><a href="index.html">Words A–Z</a><a href="../index.html">All topics</a>'
                '<a href="../search.html">Search</a></nav><main><table><thead><tr><th>Word</th><th>Kind</th><th>Sections</th>'
                '<th>VEDIC</th></tr></thead><tbody>%s</tbody></table></main>' % (E(pg), tr))
        site.write('words/%s.html' % pg, 'Code words %s (Explore Code)' % pg, 'Defined functions and classes: %s.' % pg, body, 1)
    body = ('<header><p class="brand">GLOBALGRID2050 / EXPLORE CODE</p><h1>Words A–Z</h1><p>%s distinct words naming %s '
            'definitions.</p></header><nav><a href="../index.html">All topics</a><a href="../search.html">Search</a></nav><main><ul class="links">%s</ul></main>'
            % (format(len(grouped), ','), format(len(words), ','),
               ''.join('<li><a href="%s.html">%s</a> (%d)</li>' % (p, E(p), len(pages[p])) for p in sorted(pages))))
    site.write('words/index.html', 'Code words A–Z (Explore Code)', 'Alphabetical dictionary of the code estate.', body, 1)

    # Index
    total = sum(len(f['lines']) for f in files)
    lefts = ', '.join('%s %s' % (format(v, ','), k) for k, v in sorted(left.items()) if v) or 'nothing'
    tlist = ''.join('<li><a href="topics/%s.html"><strong>%s</strong></a>: %s (%d sections)</li>' % (
        k, E(t), E(d), sum(1 for m in section_meta if m['topic'] == k)) for k, t, d, _ in TOPIC_RX
        if any(m['topic'] == k for m in section_meta))
    rlist = ''.join('<li><a href="repos/%s.html">%s</a> (%d sections)</li>' % (slug(r), E(r), len(ms))
                    for r, ms in sorted(by_repo.items(), key=lambda x: x[0].lower()))
    body = ('<header><p class="brand">GLOBALGRID2050</p><h1>Explore Code</h1><p>The open code behind GlobalGrid2050, built '
            'for the energy transition, explained in plain English and readable by people and AI agents. %s lines of unique '
            'code from %d public repositories in %d sections, grouped by what the code is for. Each file carries a short '
            'statement of what it does, what it uses and what uses it, and a link to the exact lines on GitHub.</p>'
            '<p class="k">Cut %s. Left out: %s. Companion to <a href="https://globalgrid2050.com/kuiper/">Kuiper</a>.</p></header>'
            '<nav><a href="https://globalgrid2050.com/">GlobalGrid2050</a><a href="search.html">Search all code</a>'
            '<a href="words/index.html">Words A–Z</a><a href="llms.txt">llms.txt</a></nav>'
            '<main><h2>Start with a topic</h2><ul>%s</ul><h2>Repositories</h2><ul class="links">%s</ul></main>'
            % (format(total, ','), len(by_repo), len(sections), stamp, E(lefts), tlist, rlist))
    site.write('index.html', 'Explore Code: GlobalGrid2050 open energy-transition code, explained',
               'The open code behind GlobalGrid2050 in plain English: cables, solar and storage, grid networks, maps, '
               'markets and AI agents, readable by people and AI.', body, 0)

    # Search (DuckDB in the browser over code.parquet)
    search_js = r"""
const MOD='https://cdn.jsdelivr.net/npm/@duckdb/duckdb-wasm@1.29.0/+esm';let conn=null;
const st=document.getElementById('st'),res=document.getElementById('res'),q=document.getElementById('q');
async function db(){if(conn)return conn;st.textContent='Loading DuckDB…';const duckdb=await import(MOD);
const b=await duckdb.selectBundle(duckdb.getJsDelivrBundles());const u=URL.createObjectURL(new Blob([`importScripts(${JSON.stringify(b.mainWorker)});`],{type:'text/javascript'}));
const d=new duckdb.AsyncDuckDB(new duckdb.ConsoleLogger(duckdb.LogLevel.WARNING),new Worker(u));await d.instantiate(b.mainModule,b.pthreadWorker);URL.revokeObjectURL(u);
conn=await d.connect();return conn}
const esc=s=>s.replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function run(e){e&&e.preventDefault();const t=q.value.trim();if(t.length<3){st.textContent='Type at least 3 characters.';return}
try{const c=await db();st.textContent='Searching '+NLINES+' lines…';const url=new URL('data/code.parquet',location.href).href;
const s=await c.prepare(`SELECT repo,path,line,text,section,block FROM read_parquet('${url}') WHERE text ILIKE ? LIMIT 300`);
const r=(await s.query('%'+t+'%')).toArray();await s.close();
res.innerHTML=r.map(x=>`<li><a href="s/${String(x.section).padStart(WIDTH,'0')}.html#f${x.block}">${esc(x.repo)} / ${esc(x.path)}:${x.line}</a><pre><code>${esc(String(x.text).slice(0,300))}</code></pre></li>`).join('');
st.textContent=r.length+(r.length==300?'+':'')+' matches'}catch(err){st.textContent='Search failed: '+err.message}}
document.getElementById('f').onsubmit=run;
"""
    body = ('<header><p class="brand">GLOBALGRID2050 / EXPLORE CODE</p><p class="crumbs"><a href="index.html">Explore Code</a> › Search</p>'
            '<h1>Search all code</h1><p>Searches every line of the %s with DuckDB running in your browser, reading the '
            '<a href="data/code.parquet">code.parquet</a> table (%s). The first search downloads the text column once.</p></header>'
            '<nav><a href="index.html">All topics</a><a href="words/index.html">Words A–Z</a></nav><main>'
            '<form id="f"><input id="q" type="search" size="40" placeholder="e.g. haversine, derating, substation" autofocus> '
            '<button>Search</button></form><p id="st" class="k"></p><ol id="res"></ol><noscript>Search needs JavaScript. '
            'Browse by <a href="index.html">topic</a> or <a href="words/index.html">word</a> instead.</noscript></main>'
            '<script type="module">const NLINES=%s,WIDTH=%d;%s</script>'
            % (format(total, ',') + ' lines', 'about 16 MB', json.dumps(format(total, ',')), width, search_js))
    site.write('search.html', 'Search the GlobalGrid2050 code', 'Full-text search over every line of the code estate.', body, 0)

    # Tables
    write_parquet(out, files, sections, section_meta, words, code_rows, stamp, topic_title)

    # Crawl aids
    urls = ['index.html', 'search.html', 'words/index.html'] + ['topics/%s.html' % k for k, *_ in TOPICS
                                                                if any(m['topic'] == k for m in section_meta)] + \
           ['repos/%s.html' % slug(r) for r in by_repo] + [sname(i) for i in range(1, len(sections) + 1)] + \
           ['words/%s.html' % p for p in sorted(pages)]
    with open(os.path.join(out, 'sitemap.xml'), 'w') as fh:
        fh.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                 + ''.join('<url><loc>%s%s</loc></url>\n' % (base, u) for u in urls) + '</urlset>\n')
    with open(os.path.join(out, 'llms.txt'), 'w') as fh:
        fh.write('# GlobalGrid2050 Explore Code\n\n> The open code behind GlobalGrid2050, for the energy transition: %s lines of '
                 'unique code from %d public Ventusltd repositories, in %d static pages with the code as plain text. Each file '
                 'has a plain-English statement (capability, uses, used by, produces) and is keyed repo@commit path:from-to with '
                 'its blob SHA. Cut %s.\n\n## Topics\n\n%s\n## Data\n\n- Parquet for DuckDB: %sdata/code.parquet (every line), '
                 '%sdata/files.parquet, %sdata/sections.parquet, %sdata/words.parquet\n- Sitemap: %ssitemap.xml\n\n## Sections\n\n%s'
                 % (format(total, ','), len(by_repo), len(sections), stamp,
                    ''.join('- [%s](%stopics/%s.html): %s\n' % (t, base, k, d) for k, t, d, _ in TOPIC_RX
                            if any(m['topic'] == k for m in section_meta)),
                    base, base, base, base, base,
                    ''.join('- [Section %d](%s%s): %s\n' % (m['section'], base, sname(m['section']), m['summary'])
                            for m in section_meta)))
    print('%s lines, %d files, %d sections, %d repositories, %d words; left out: %s'
          % (format(total, ','), len(files), len(sections), len(by_repo), len(words), lefts))


def word_page_of(n):
    c = n[:1].lower()
    if not c.isalpha():
        return 'symbols'
    c2 = n[1:2].lower()
    return c + (c2 if c2.isalpha() else '0')


def write_parquet(out, files, sections, section_meta, words, code_rows, stamp, topic_title):
    import duckdb
    import pyarrow as pa
    os.makedirs(os.path.join(out, 'data'), exist_ok=True)
    con = duckdb.connect()

    def put(name, table, order):
        con.register('t_' + name, table)
        con.execute("COPY (SELECT * FROM t_%s ORDER BY %s) TO '%s' (FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE 100000)"
                    % (name, order, os.path.join(out, 'data', name + '.parquet').replace("'", "''")))
    cols = list(zip(*code_rows))
    put('code', pa.table({'repo': cols[0], 'path': cols[1], 'line': cols[2], 'text': cols[3], 'section': cols[4],
                          'block': cols[5]}), 'section, block, line')
    fr = [(m['section'], bi, files[fi]['repo'], files[fi]['commit'], files[fi]['path'], files[fi]['blob'], a, b,
           files[fi]['topic'], files[fi]['cap']) for m in section_meta for bi, (fi, a, b) in enumerate(m['parts'], 1)]
    c = list(zip(*fr))
    put('files', pa.table({'section': c[0], 'block': c[1], 'repo': c[2], 'commit_sha': c[3], 'path': c[4], 'blob_sha': c[5],
                           'line_from': c[6], 'line_to': c[7], 'topic': c[8], 'capability': c[9]}), 'section, block')
    put('sections', pa.table({'section': [m['section'] for m in section_meta], 'topic': [m['topic'] for m in section_meta],
                              'lines': [m['lines'] for m in section_meta], 'repos': [m['repos'] for m in section_meta],
                              'summary': [m['summary'] for m in section_meta], 'cut': [stamp] * len(section_meta)}), 'section')
    w = list(zip(*words)) if words else [[]] * 7
    put('words', pa.table({'word': w[0], 'kind': w[1], 'repo': w[2], 'path': w[3], 'line': w[4], 'section': w[5],
                           'block': w[6]}), 'lower(word), repo, path, line')
    con.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--src', required=True, help='folder with one clone per public repository')
    ap.add_argument('--out', required=True)
    ap.add_argument('--base', default='https://ventusltd.github.io/cosmic/explore-code/')
    ap.add_argument('--min', type=int, default=350)
    ap.add_argument('--max', type=int, default=700)
    ap.add_argument('--kuiper-tools', default='', help='kuiper-belt/tools, for the non-public digest check')
    a = ap.parse_args()
    build(a.src, a.out, a.base.rstrip('/') + '/', a.min, a.max, a.kuiper_tools)


if __name__ == '__main__':
    main()
