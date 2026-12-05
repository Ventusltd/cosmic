#!/usr/bin/env python3
r"""tools/explore/verify/vaccines.py - the independent verifier for Explore Code outputs, CVAA-style.

A vaccine is a named failure mode plus the executable check (its antibody) that makes an output
immune to it (after Ventusltd/cvaa). Each vaccine below carries the five CVAA sections in its
registry entry: Disease, Symptom, Antibody (the function), Dose (when it runs) and Provenance.
An antibody takes an Output and returns a list of finding strings; zero findings = immune.
The runner is fail-closed: an antibody that crashes is a finding, never a skip.

Vaccines (ids are stable; the report uses them):

  V1 first-law       every claim/card shows a key (repo@commit path:lines, blob SHA or file id);
                     anything inferred (duplicate, unreached, near-copy, dead code ...) says CANDIDATE/review
  V2 no-religion     no religious terms in generated text (quoted source code excluded); word list in
                     RELIGIOUS_WORDS or --words FILE (one word per line)
  V3 no-private      no token whose digest matches a non-public repository (Kuiper check_proof.leaks,
                     the guard that does not spell what it guards); HTML, text, JSON and Parquet strings
  V4 hosts           nothing is loaded from an external host except the allow-list
                     (cdn.jsdelivr.net for DuckDB search only); <a href> navigation is not a load
  V5 links           internal href/src targets exist and #anchors resolve to an id/name in the target
  V6 contracts       JSON matches its contract: GRAPH-CONTRACT.md (build_graph), chess/CONTRACT.md
                     (board, games: replayed with python-chess when available), lab overlay contract
                     (lab/common.py), lab metrics (overlay_sha256), visual graph; unknown schemas are
                     checked against any *CONTRACT*.md in the output or tools/explore that names them
  V7 determinism     rebuild twice -> identical bytes where promised (visualise.py; lab overlays by their
                     recorded sha256; chess board/players if present; the whole site with --rebuild-site,
                     identical after masking the wall-clock cut stamp, which build.py does not promise)
  V8 a11y-markup     <html lang>, non-empty <title>, alt on images, accessible names on controls and links
  V9 a11y-contrast   text/background colour pairs in CSS (files, <style>, style="") and the role palette
                     reach 4.5:1
  V11 clean-records  cleaning proposals/manifest (clean/CONTRACT.md): every record has a key and evidence, no record
                     proposes deleting source, categories are in the contract, nothing reachable is set aside
                     without a reason; the manifest partitions the graph
  V10 mobile         Playwright headless Chromium at 390x844 on a sample: no horizontal scroll, tap
                     targets >= 40px (controls and stand-alone links; links inside sentences exempt),
                     zero console errors, no request to a non-allow-listed host

Run:
    python vaccines.py run PATH [PATH ...] [--report R.md] [--rebuild-site SRC] [--no-mobile]
    python vaccines.py watch --minutes 90 --every 10      discover outputs, re-run, update the report
    python vaccines.py list                               print the registry (the five sections)

The verifier never edits what it checks, never publishes, never commits.
"""
import argparse
import collections
import colorsys  # noqa: F401  (kept for palette maths extensions)
import hashlib
import html
import html.parser
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.parse
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
EXPLORE = os.path.dirname(HERE)
KUIPER_TOOLS = os.environ.get('KUIPER_TOOLS', '/home/claude/kuiper2/tools')
PYLIB = os.environ.get('VACCINE_PYLIB', '/tmp/vk/8/pylib')  # optional python-chess
REPORT = '/tmp/vk/8/REPORT.md'
with open(os.path.abspath(__file__), 'rb') as _fh:
    CODE_VERSION = hashlib.sha256(_fh.read()).hexdigest()[:6]  # a changed antibody invalidates cached verdicts
STATE = '/tmp/vk/8/state'

TEXT_EXT = {'.html', '.htm', '.json', '.txt', '.md', '.xml', '.css', '.js', '.mjs', '.csv', '.tsv', '.svg'}
SKIP_DIRS = {'__pycache__', '.git', 'node_modules', 'shots', 'pylib', 'dl'}
CAP = 60  # findings listed per vaccine per output in the report (the count is always exact)

# ------------------------------------------------------------------ configuration
RELIGIOUS_WORDS = '''god gods goddess goddesses divine divinity holy sacred prayer prayers pray praying worship
scripture scriptures bible biblical quran koran torah talmud gospel gospels vedic vedas veda upanishad upanishads
bhagavad gita mahabharata ramayana purana puranas hindu hinduism christian christianity islam islamic muslim jewish
judaism buddhist buddhism sikh sikhism jesus christ allah buddha krishna shiva vishnu brahma karma dharma mantra
mantras sutra sutras temple temples church churches mosque mosques synagogue heaven heavenly hell soul souls
spiritual blessed blessing blessings miracle miracles prophet prophets angel angels deity deities sermon psalm
psalms pope priest priests monk monks salvation amen hallelujah guru chakra puja yajna rishi rishis brahmin
reincarnation nirvana enlightenment'''.split()

ALLOWED_HOSTS = {
    # host: predicate over the full URL; jsDelivr is allowed for the DuckDB search only.
    'cdn.jsdelivr.net': lambda url: 'duckdb' in url.lower(),
}
LOCAL_HOSTS = {'127.0.0.1', 'localhost', '::1', '0.0.0.0'}

KEY_RX = re.compile(r'[A-Za-z0-9_.-]+@[0-9a-f]{7,40}(?:[: ]+[^\s<>"]+)')       # repo@commit path or repo@commit:path
BLOB_RX = re.compile(r'\bblob[ :]+[0-9a-f]{40}\b|/blob/[0-9a-f]{7,40}/')
FILEID_RX = re.compile(r'\bfile(?: id)?[ #:]?\d+\b|\bfiles?\s*[:=]\s*\[?\d')
CANDIDATE_SIGNAL = re.compile(r'\b(duplicate of|duplicate_of|near[- ]copy|unreached|dead[ -]code|unused (?:file|code|module)|'
                              r'orphan(?:ed)? (?:file|code)|safe to (?:delete|remove)|can be (?:deleted|removed)|'
                              r'should be (?:deleted|removed)|set aside|redundant (?:file|copy|code))\b', re.I)
CANDIDATE_LABEL = re.compile(r'candidate|review', re.I)
NEGATION = re.compile(r'\b(never|not|no)\s+(a\s+)?(reason\s+to\s+)?(delet|remov)', re.I)


def now():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def overlay_digest_ok(path, recorded, o=None, vid='V6'):
    """True if the recorded overlay_sha256 matches the file bytes, or the lab's canonical digest
    (sha256 of json.dumps(obj, sort_keys=True, separators=(',', ':')), lab/common.py digest())."""
    if sha256_file(path) == recorded:
        return True
    try:
        obj = json.load(open(path, encoding='utf-8'))
    except Exception:
        return False
    canon = hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    if canon == recorded and o is not None:
        note = 'overlay_sha256 is the canonical-JSON digest (sorted keys), not the sha256 of the file bytes'
        if note not in o.notes[vid]:
            o.notes[vid].append(note)
    return canon == recorded


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as fh:
        for b in iter(lambda: fh.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def _leaks():
    sys.path.insert(0, KUIPER_TOOLS)
    try:
        from check_proof import leaks  # noqa
        return leaks
    finally:
        sys.path.pop(0)


# ------------------------------------------------------------------ HTML summary (parsed once per file)
VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'}
RAW_SKIP = {'pre', 'code', 'script', 'style', 'textarea', 'svg'}
CARD_CLASSES = {'file', 'card', 'claim', 'piece', 'finding', 'candidate', 'kcard'}
CONTROL_TAGS = {'button', 'select', 'textarea', 'input'}


class Summary(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lang = None
        self.title = None
        self._in_title = False
        self.ids = set()
        self.refs = []          # (tag, attr, value, rel, line)
        self.styles = []        # css text
        self.inline_styles = []  # (line, style)
        self.scripts = []       # executable inline script text
        self.importmaps = []
        self.ldjson = []
        self.text = []          # generated text pieces (outside RAW_SKIP)
        self.stack = []         # [tag, attrs, skip, card_index, name_parts]
        self.cards = []         # dict(label, line, text[], hrefs[])
        self.controls = []      # dict(tag, line, attrs, name_parts)
        self.label_for = set()
        self.imgs = []          # (line, attrs)
        self._script_type = None
        self._buf = None

    def _skip(self):
        return any(s[2] for s in self.stack)

    def handle_starttag(self, tag, attrs):
        a = {k: (v if v is not None else '') for k, v in attrs}
        line = self.getpos()[0]
        if tag == 'html' and self.lang is None:
            self.lang = a.get('lang', '')
        if tag == 'title' and not self._skip():
            self._in_title = True
            self.title = self.title or ''
        for k in ('id',):
            if a.get(k):
                self.ids.add(a[k])
        if tag == 'a' and a.get('name'):
            self.ids.add(a['name'])
        rel = a.get('rel', '').lower()
        for attr in ('href', 'src', 'data', 'action', 'poster'):
            if attr in a and a[attr] is not None:
                self.refs.append((tag, attr, a[attr].strip(), rel, line))
        if 'srcset' in a:
            for part in a['srcset'].split(','):
                u = part.strip().split(' ')[0]
                if u:
                    self.refs.append((tag, 'srcset', u, rel, line))
        if a.get('style'):
            self.inline_styles.append((line, a['style']))
        for k in ('title', 'alt', 'aria-label'):
            if a.get(k) and not self._skip():
                self.text.append(a[k])
        if tag == 'meta' and a.get('name', '').lower() in ('description', 'keywords') and a.get('content'):
            self.text.append(a['content'])
        if tag == 'label' and a.get('for'):
            self.label_for.add(a['for'])
        if tag == 'img':
            self.imgs.append((line, a))
        skip = tag in RAW_SKIP
        if tag == 'script':
            self._script_type = a.get('type', '').lower() if 'src' not in a else 'external'
            self._buf = []
        if tag == 'style':
            self._buf = []
        card = None
        classes = set(a.get('class', '').split())
        if (classes & CARD_CLASSES or 'data-key' in a or 'data-claim' in a or tag == 'article') and tag not in VOID:
            card = len(self.cards)
            ident = a.get('id') or (a.get('class', '').split() or [tag])[0]
            self.cards.append({'label': '%s#%s' % (tag, ident), 'line': line, 'text': [], 'hrefs': [],
                               'data': a.get('data-key', '') + ' ' + a.get('data-file', '')})
        name_parts = []
        role = a.get('role', '')
        is_control = tag in CONTROL_TAGS or role in ('button', 'link', 'checkbox', 'tab', 'switch', 'slider') or tag == 'a'
        if tag == 'input' and a.get('type', 'text').lower() == 'hidden':
            is_control = False
        if tag == 'a' and 'href' not in a and not role:
            is_control = False
        if is_control:
            ctl = {'tag': tag, 'line': line, 'attrs': a, 'name': name_parts,
                   'in_label': any(s[0] == 'label' for s in self.stack)}
            self.controls.append(ctl)
        for s in self.stack:
            if s[3] is not None and tag == 'a' and a.get('href'):
                self.cards[s[3]]['hrefs'].append(a['href'])
            if s[4] is not None and tag == 'img' and a.get('alt'):
                s[4].append(a['alt'])
        if tag in VOID:
            if tag == 'input' and is_control:
                pass
            return
        self.stack.append([tag, a, skip, card, name_parts if is_control else None])

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID and self.stack and self.stack[-1][0] == tag:
            self.stack.pop()

    def handle_endtag(self, tag):
        if tag == 'title':
            self._in_title = False
        if tag == 'script' and self._buf is not None:
            t = ''.join(self._buf)
            st = self._script_type or ''
            if st == 'application/ld+json':
                self.ldjson.append(t)
            elif st == 'importmap':
                self.importmaps.append(t)
            elif st in ('', 'module', 'text/javascript', 'application/javascript'):
                self.scripts.append(t)
            self._buf = None
        if tag == 'style' and self._buf is not None:
            self.styles.append(''.join(self._buf))
            self._buf = None
        if tag in VOID:
            return
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if self._buf is not None:
            self._buf.append(data)
        if self._in_title:
            self.title += data
        skip = self._skip()
        if not skip:
            self.text.append(data)
        for s in self.stack:
            if s[3] is not None and not (s[2] or skip and s[0] != 'pre'):
                pass
        for s in self.stack:
            if s[3] is not None:
                if not skip:
                    self.cards[s[3]]['text'].append(data)
            if s[4] is not None:
                s[4].append(data)


def _read(path):
    with io.open(path, encoding='utf-8', errors='replace') as fh:
        return fh.read()


def summarise(path):
    s = Summary()
    try:
        s.feed(_read(path))
        s.close()
    except Exception as e:  # malformed HTML is a finding elsewhere; keep what was parsed
        s.parse_error = str(e)
    for c in s.cards:
        c['text'] = ' '.join(''.join(c['text']).split())
    s.text = ' '.join(' '.join(s.text).split())
    return s


# ------------------------------------------------------------------ the output under test
class Output:
    def __init__(self, root, name=None, rebuild_site=None, mobile=True, words=None):
        self.root = os.path.abspath(root)
        self.name = name or self.root
        self.rebuild_site = rebuild_site
        self.mobile_enabled = mobile
        self.words = words or RELIGIOUS_WORDS
        self.files = []
        if os.path.isfile(self.root):
            self.files = [os.path.basename(self.root)]
            self.base_dir = os.path.dirname(self.root)
        else:
            self.base_dir = self.root
            for dp, dns, fns in os.walk(self.root):
                dns[:] = sorted(d for d in dns if d not in SKIP_DIRS)
                for fn in sorted(fns):
                    self.files.append(os.path.relpath(os.path.join(dp, fn), self.root))
        self._sum = {}
        self._json = {}
        self.notes = collections.defaultdict(list)   # vaccine -> notes (not findings)
        self.status_override = {}                    # vaccine -> 'N/A' | 'INCONCLUSIVE'

    def p(self, rel):
        return os.path.join(self.base_dir, rel)

    def by_ext(self, *exts):
        return [f for f in self.files if os.path.splitext(f)[1].lower() in exts]

    @property
    def html_files(self):
        return self.by_ext('.html', '.htm')

    @property
    def json_files(self):
        return self.by_ext('.json')

    def text(self, rel):
        return _read(self.p(rel))

    def summary(self, rel):
        if rel not in self._sum:
            self._sum[rel] = summarise(self.p(rel))
        return self._sum[rel]

    def summary_abs(self, absp):
        rel = os.path.relpath(absp, self.base_dir)
        if rel in self._sum or (not rel.startswith('..') and os.path.exists(absp)):
            return self.summary(rel)
        key = '@' + absp
        if key not in self._sum:
            self._sum[key] = summarise(absp)
        return self._sum[key]

    def json(self, rel):
        if rel not in self._json:
            try:
                self._json[rel] = json.load(io.open(self.p(rel), encoding='utf-8'))
            except Exception as e:
                self._json[rel] = e
        return self._json[rel]

    def kinds(self):
        k = set()
        names = {os.path.basename(f) for f in self.files}
        if 'build_graph.json' in names:
            k.add('explore-site')
        if 'keys.json' in names and any(f.endswith('.metrics.json') for f in self.files):
            k.add('lab-overlays')
        if names & {'board.json', 'games.json'}:
            k.add('chess')
        if 'identity.json' in names:
            k.add('identity')
        if self.html_files:
            k.add('html')
        return k

    def site_base(self):
        for f in self.files:
            if os.path.basename(f) == 'build_graph.json':
                g = self.json(f)
                if isinstance(g, dict) and g.get('base'):
                    return g['base']
        return 'https://ventusltd.github.io/cosmic/explore-code/'

    def fingerprint(self):
        h = hashlib.sha256()
        for f in self.files:
            try:
                st = os.stat(self.p(f))
                h.update(('%s %d %d\n' % (f, st.st_size, int(st.st_mtime))).encode())
            except OSError:
                pass
        return h.hexdigest()[:16]


# ------------------------------------------------------------------ registry
VACCINES = []


def vaccine(vid, name, disease, symptom, dose, provenance):
    def deco(fn):
        VACCINES.append({'id': vid, 'name': name, 'disease': disease, 'symptom': symptom, 'dose': dose,
                         'provenance': provenance, 'antibody': fn})
        return fn
    return deco


def has_key(text):
    return bool(KEY_RX.search(text) or BLOB_RX.search(text) or FILEID_RX.search(text))


def candidate_ok(text):
    """True unless the text names an inferred state without saying CANDIDATE/review (negations exempt)."""
    if not CANDIDATE_SIGNAL.search(text):
        return True
    if CANDIDATE_LABEL.search(text):
        return True
    t = NEGATION.sub('', text)
    return not CANDIDATE_SIGNAL.search(t)


# ---- V1
@vaccine('V1', 'first-law',
         'A claim is published without the key that lets anyone recompute it, or an inference is shown as a fact.',
         'A card or finding names a file with no repo@commit path:lines, blob or file id; a "duplicate" or '
         '"unreached" file is presented without CANDIDATE/review.',
         'every build',
         "Kuiper's first law (every claim carries its key); owner rule: candidates are reviewed, never deleted.")
def v_first_law(o):
    out = []
    checked = 0
    for rel in o.html_files:
        s = o.summary(rel)
        for c in s.cards:
            checked += 1
            txt = c['text'] + ' ' + c['data'] + ' ' + ' '.join(c['hrefs'])
            if not has_key(txt):
                out.append('%s:%d %s shows no key (repo@commit path:lines, blob or file id)' % (rel, c['line'], c['label']))
            if not candidate_ok(c['text']):
                m = CANDIDATE_SIGNAL.search(c['text'])
                out.append('%s:%d %s says "%s" without CANDIDATE/review' % (rel, c['line'], c['label'], m.group(0)))
    for rel in o.by_ext('.txt'):
        if not os.path.basename(rel).startswith('llms'):
            continue
        blocks = re.split(r'\n(?=### )', o.text(rel))
        for b in blocks[1:]:
            checked += 1
            if not re.search(r'github\.com/[^/\s]+/[^/\s]+/blob/[0-9a-f]{7,40}/\S+#L\d+', b) and not has_key(b):
                out.append('%s: block "%s" has no Source key' % (rel, b.split('\n', 1)[0][4:80]))
    for rel in o.json_files:
        d = o.json(rel)
        if not isinstance(d, dict):
            continue
        for fld in ('findings',):
            for i, f in enumerate(d.get(fld) or []):
                if not isinstance(f, str):
                    continue
                checked += 1
                if re.search(r'\bfiles? \d+', f) and not KEY_RX.search(f):
                    out.append('%s: findings[%d] names a file without repo@commit:path: %s' % (rel, i, f[:120]))
                if not candidate_ok(f):
                    out.append('%s: findings[%d] states an inference without CANDIDATE/review: %s' % (rel, i, f[:120]))
        if d.get('schema') == 'explore-lab-overlay-v1':
            checked += 1
            if d.get('state') not in ('measurement', 'CANDIDATE'):
                out.append('%s: state %r is neither "measurement" nor "CANDIDATE"' % (rel, d.get('state')))
            if not d.get('key'):
                out.append('%s: overlay has no "key" statement' % rel)
        if d.get('schema') == 'explore-chess-board-v1':
            for p in d.get('pieces') or []:
                checked += 1
                if not p.get('files') and not has_key(json.dumps(p)):
                    out.append('%s: piece %s carries no file ids or key' % (rel, p.get('id')))
        for rec_list in ('records', 'items', 'claims', 'cards'):
            for i, r in enumerate(d.get(rec_list) or []):
                if isinstance(r, dict):
                    checked += 1
                    blob = json.dumps(r)
                    if not (has_key(blob) or any(k in r for k in ('key', 'keys', 'blob', 'file', 'file_id', 'files', 'evidence'))):
                        out.append('%s: %s[%d] has no key/blob/file id' % (rel, rec_list, i))
                    if not candidate_ok(blob):
                        out.append('%s: %s[%d] states an inference without CANDIDATE/review' % (rel, rec_list, i))
    for rel in o.by_ext('.md'):
        for n, line in enumerate(o.text(rel).split('\n'), 1):
            if re.search(r'\bfile \d+\b', line):
                checked += 1
                if not KEY_RX.search(line):
                    out.append('%s:%d names "file N" without repo@commit:path' % (rel, n))
    if not checked:
        o.status_override['V1'] = 'N/A'
    o.notes['V1'].append('%d claims/cards/blocks checked' % checked)
    return out


# ---- V2
def _text_without_fences(t):
    return re.sub(r'```.*?```', ' ', t, flags=re.S)


GENERATED_JSON_KEYS = {'title', 'synopsis', 'achieves', 'why', 'context', 'label', 'note', 'strategy', 'meaning',
                       'hypothesis', 'algorithm', 'verdict', 'verdict_basis', 'description', 'summary', 'text', 'does',
                       'io', 'impact', 'name', 'headline', 'caption', 'plain', 'explanation', 'sentence', 'tagline'}


def _json_strings(x, out, key=None):
    if isinstance(x, dict):
        for k, v in x.items():
            _json_strings(v, out, k)
    elif isinstance(x, list):
        for v in x:
            _json_strings(v, out, key)
    elif isinstance(x, str) and key in GENERATED_JSON_KEYS:
        out.append(x)


@vaccine('V2', 'no-religion',
         'Generated prose borrows religious vocabulary, which the owner has ruled out of all generated text.',
         'A page, shard or JSON label written by a tool contains a word from the configured list.',
         'every build',
         'Owner instruction 2026-12-05 (Vikram): no religious terms in generated text. Quoted source code and '
         'repository-authored README text are not generated and are excluded.')
def v_religion(o):
    rx = re.compile(r'\b(%s)\b' % '|'.join(map(re.escape, sorted(set(o.words), key=len, reverse=True))), re.I)
    hits = collections.defaultdict(collections.Counter)  # term -> file -> n
    for rel in o.files:
        ext = os.path.splitext(rel)[1].lower()
        if ext in ('.html', '.htm'):
            s = o.summary(rel)
            t = ' '.join([s.title or '', s.text] + s.ldjson)
        elif ext in ('.txt', '.md'):
            t = _text_without_fences(o.text(rel))
            if os.path.basename(rel) == 'llms-full.txt' or re.match(r'llms-.*-\d\d\.txt$', os.path.basename(rel)):
                t = re.sub(r'(?m)^(?:    |\t).*$', ' ', t)
        elif ext == '.json':
            d = o.json(rel)
            if isinstance(d, Exception):
                continue
            parts = []
            _json_strings(d, parts)
            t = '\n'.join(parts)
        else:
            continue
        for m in rx.finditer(t):
            hits[m.group(1).lower()][rel] += 1
    out = []
    for term in sorted(hits, key=lambda k: -sum(hits[k].values())):
        files = hits[term]
        ex = ', '.join('%s (%d)' % (f, n) for f, n in files.most_common(6))
        out.append('"%s": %d occurrences in %d files, e.g. %s' % (term, sum(files.values()), len(files), ex))
    return out


# ---- V3
@vaccine('V3', 'no-private',
         'A non-public repository name is published.',
         'A token in any published text or Parquet string hashes to one of the Kuiper NOT_PUBLIC digests.',
         'every build',
         'Kuiper grid law L6 / ci_check K1; check_proof.leaks (names held as truncated SHA-256 digests, never spelled).')
def v_private(o):
    leaks = _leaks()
    out = []
    for rel in o.files:
        ext = os.path.splitext(rel)[1].lower()
        if ext in TEXT_EXT or ext in ('.py', '.yml', '.yaml'):
            n = leaks(o.text(rel))
            if n:
                out.append('%s: %d token(s) match a non-public digest (not spelled here)' % (rel, n))
        elif ext == '.parquet':
            try:
                import pyarrow.parquet as pq
                pf = pq.ParquetFile(o.p(rel))
                n = 0
                for rg in range(pf.num_row_groups):
                    t = pf.read_row_group(rg)
                    for col in t.columns:
                        if str(col.type) in ('string', 'large_string'):
                            n += leaks('\n'.join(x for x in col.to_pylist() if x))
                if n:
                    out.append('%s: %d token(s) in string columns match a non-public digest' % (rel, n))
            except ImportError:
                o.notes['V3'].append('%s: pyarrow missing, parquet not scanned' % rel)
    return out


# ---- V4
LOAD_CTX = re.compile(r'(fetch|import|Worker|importScripts|\.src\s*=|src\s*:|loadScript|XMLHttpRequest|\.open\(|'
                      r'WebSocket|EventSource|sendBeacon|@import|url\()\s*[\(\s\'"`]*$')
URL_LIT = re.compile(r'''["'`]((?:https?:)?//([A-Za-z0-9.-]+)(?::\d+)?[^"'`\s]*)''')
CSS_URL = re.compile(r'''(?:url\(\s*["']?|@import\s+["'])((?:https?:)?//([A-Za-z0-9.-]+)[^"')\s]*)''')
NON_LOAD_REL = {'canonical', 'alternate', 'next', 'prev', 'author', 'license', 'me', 'bookmark', 'help', 'search'}


def host_allowed(host, url):
    host = (host or '').lower()
    if host in LOCAL_HOSTS:
        return True
    pred = ALLOWED_HOSTS.get(host)
    return bool(pred and pred(url))


def external_loads(o, rel):
    """(line, kind, url, host) for every external load in an HTML/CSS/JS file."""
    found = []
    ext = os.path.splitext(rel)[1].lower()

    def js(text, kind):
        for m in URL_LIT.finditer(text):
            pre = text[max(0, m.start() - 48):m.start()]
            if LOAD_CTX.search(pre):
                found.append((text.count('\n', 0, m.start()) + 1, kind, m.group(1), m.group(2)))
        for m in re.finditer(r'''(?:import|from)\s*\(?\s*["'`]((?:https?:)?//([A-Za-z0-9.-]+)[^"'`]*)''', text):
            found.append((text.count('\n', 0, m.start()) + 1, kind + ' import', m.group(1), m.group(2)))

    def css(text, kind):
        for m in CSS_URL.finditer(text):
            found.append((text.count('\n', 0, m.start()) + 1, kind, m.group(1), m.group(2)))

    if ext in ('.html', '.htm'):
        s = o.summary(rel)
        for tag, attr, val, relv, line in s.refs:
            if tag == 'a' or tag == 'form' or (tag == 'link' and set(relv.split()) & NON_LOAD_REL and
                                               not set(relv.split()) & {'stylesheet', 'preload', 'modulepreload', 'icon', 'manifest', 'prefetch'}):
                continue
            u = urllib.parse.urlsplit(val)
            if u.scheme in ('http', 'https') or val.startswith('//'):
                found.append((line, '<%s %s>' % (tag, attr), val, u.hostname or ''))
        for t in s.scripts:
            js(t, 'inline script')
        for t in s.importmaps:
            for m in URL_LIT.finditer(t):
                found.append((0, 'importmap', m.group(1), m.group(2)))
        for t in s.styles:
            css(t, '<style>')
        for line, st in s.inline_styles:
            css(st, 'style=""')
    elif ext == '.css':
        css(o.text(rel), 'css')
    elif ext in ('.js', '.mjs'):
        js(o.text(rel), 'js')
    return found


@vaccine('V4', 'hosts',
         'A page silently depends on (and reports to) a third-party host.',
         'A script, stylesheet, image, frame, font, import or fetch points outside the site.',
         'every build',
         'Owner rule: self-contained pages; the one exception is jsDelivr serving DuckDB-WASM for search.')
def v_hosts(o):
    out = []
    agg = collections.defaultdict(list)
    for rel in o.by_ext('.html', '.htm', '.css', '.js', '.mjs'):
        for line, kind, url, host in external_loads(o, rel):
            if not host_allowed(host, url if not url.startswith('//') else 'https:' + url):
                agg[(host, kind)].append('%s:%d' % (rel, line))
    for (host, kind), where in sorted(agg.items(), key=lambda kv: -len(kv[1])):
        out.append('%s via %s: %d load(s), e.g. %s' % (host or '(no host)', kind, len(where), ', '.join(where[:5])))
    return out


# ---- V5
def _resolve_local(o, rel, val):
    """-> (absolute file path or None if not local, fragment)"""
    if not val or val.startswith(('mailto:', 'javascript:', 'data:', 'tel:', 'blob:', '{', '$')):
        return None, None
    base = o.site_base()
    if val.startswith(base):
        site_root = None
        for f in o.files:
            if os.path.basename(f) == 'build_graph.json':
                site_root = os.path.dirname(o.p(f))
        if site_root is None:
            return None, None
        u = urllib.parse.urlsplit(val[len(base):])
        target = os.path.join(site_root, urllib.parse.unquote(u.path))
    else:
        u = urllib.parse.urlsplit(val)
        if u.scheme or val.startswith('//'):
            return None, None
        if not u.path:
            target = o.p(rel)
        elif u.path.startswith('/'):
            return None, None  # root-absolute: depends on the host; not checkable offline
        else:
            target = os.path.normpath(os.path.join(os.path.dirname(o.p(rel)), urllib.parse.unquote(u.path)))
    if target.endswith(os.sep) or os.path.isdir(target):
        target = os.path.join(target, 'index.html')
    return target, urllib.parse.unquote(u.fragment) if u.fragment else None


@vaccine('V5', 'links',
         'A page links to something that is not there.',
         'An internal href/src names a missing file, or a #fragment names no id in its target.',
         'every build',
         'Links are computed by the build; a computed link that does not resolve is a build defect.')
def v_links(o):
    out = []
    n = 0
    for rel in o.html_files:
        s = o.summary(rel)
        for tag, attr, val, relv, line in s.refs:
            if attr not in ('href', 'src') or (tag == 'link' and 'canonical' in relv):
                continue
            target, frag = _resolve_local(o, rel, val)
            if target is None:
                continue
            n += 1
            if not os.path.exists(target):
                out.append('%s:%d <%s %s="%s"> -> missing file' % (rel, line, tag, attr, val[:120]))
                continue
            if frag and frag != 'top' and target.endswith(('.html', '.htm')):
                ids = s.ids if os.path.abspath(target) == os.path.abspath(o.p(rel)) else o.summary_abs(target).ids
                if frag not in ids:
                    out.append('%s:%d <%s %s="%s"> -> no id "%s" in target' % (rel, line, tag, attr, val[:120], frag))
    o.notes['V5'].append('%d internal references checked' % n)
    return out


# ---- V6 contracts
HEX40 = re.compile(r'^[0-9a-f]{40}$')
SQUARE = re.compile(r'^[a-h][1-8]$')
ROLES = {'geodesy', 'electrical', 'energy-data', 'ingest', 'transform', 'render', 'interaction', 'storage', 'test',
         'automation', 'docs-config', 'other'}
EDGE_KINDS = {'import', 'python-relative', 'sys-path', 'require', 'dynamic-import', 'url-import-meta', 'worker',
              'script-src', 'stylesheet', 'modulepreload', 'import-map', 'iframe', 'link', 'fetch', 'estate-url',
              'comment-url', 'script-call', 'workflow-run'}


def _type(v, t):
    return isinstance(v, t) and not (t in (int, (int, float)) and isinstance(v, bool))


def check_build_graph(g, rel, out, o=None):
    need = {'schema': str, 'cut': str, 'base': str, 'topics': list, 'repos': list, 'sections': list, 'files': list}
    for k, t in need.items():
        if not _type(g.get(k), t):
            out.append('%s: top-level "%s" missing or not %s' % (rel, k, t.__name__))
    if g.get('schema') != 'explore-build-graph-v1':
        out.append('%s: schema %r != explore-build-graph-v1' % (rel, g.get('schema')))
    files = g.get('files') or []
    n = len(files)
    for r in g.get('repos') or []:
        if not HEX40.match(str(r.get('commit', ''))):
            out.append('%s: repos[%s].commit is not 40 hex' % (rel, r.get('repo')))
        if len(r.get('readme_summary') or '') > 400:
            out.append('%s: repos[%s].readme_summary > 400 chars' % (rel, r.get('repo')))
        for k, t in (('repo', str), ('license', str), ('citation', bool)):
            if not _type(r.get(k), t):
                out.append('%s: repos[%s].%s missing or not %s' % (rel, r.get('repo'), k, t.__name__))
    secs = {s.get('section') for s in g.get('sections') or []}
    for s in g.get('sections') or []:
        for k, t in (('section', int), ('url', str), ('topic', str), ('repos', list), ('lines', int), ('title', str)):
            if not _type(s.get(k), t):
                out.append('%s: sections[%s].%s missing or not %s' % (rel, s.get('section'), k, t.__name__))
    req = {'id': int, 'repo': str, 'path': str, 'folder_hierarchy': list, 'lang': str, 'lines': int, 'section': int,
           'block': int, 'title': str, 'achieves': str, 'why': str, 'context': str, 'essay_status': str, 'stage': str,
           'imports': list, 'imports_external': list, 'dependents': list, 'defines': list, 'pure': bool,
           'role': str, 'pattern': str, 'entry': bool, 'reachable': bool, 'canonical_status': str,
           'domain_stage': str, 'commercial_user': list, 'data_contracts': dict, 'four_part': dict, 'signatures': list}
    enums = {'essay_status': {'human', 'readme_derived', 'auto'}, 'stage': {'ingest', 'transform', 'output', 'unknown'},
             'role': ROLES, 'canonical_status': {'production_core', 'supporting_data', 'duplicate_candidate',
                                                 'unreached_review', 'unknown'},
             'domain_stage': {'upstream_foresight', 'site_feasibility', 'sub33kv_design', 'hv_procurement',
                              'field_execution', 'agent_infra', 'experimental', 'unknown'}}
    users = {'IPP_developer', 'EPC_contractor', 'ICP_grid_engineer', 'landowner_planner', 'procurement_buyer', 'ai_agent'}
    bad = collections.Counter()
    ex = {}
    for i, f in enumerate(files):
        def b(msg):
            bad[msg] += 1
            ex.setdefault(msg, i)
        if f.get('id') != i:
            b('files[i].id != i')
        for k, t in req.items():
            if k not in f:
                b('file missing field "%s"' % k)
            elif not _type(f[k], t):
                b('file field "%s" not %s' % (k, t.__name__))
        for k, vals in enums.items():
            if k in f and f[k] not in vals:
                b('file field "%s" value %r outside the contract' % (k, f[k]))
        for k in ('imports', 'dependents', 'mentions', 'mentioned_by'):
            for j in f.get(k) or []:
                if not (_type(j, int) and 0 <= j < n):
                    b('file "%s" holds an id outside 0..n-1' % k)
                    break
        if 'edge_kinds' in f and len(f['edge_kinds']) != len(f.get('imports') or []):
            b('edge_kinds not parallel to imports')
        if len(f.get('defines') or []) > 30:
            b('defines longer than 30')
        if len(f.get('signatures') or []) > 40:
            b('signatures longer than 40')
        if set(f.get('commercial_user') or []) - users:
            b('commercial_user outside the contract')
        if set((f.get('four_part') or {}).keys()) - {'does', 'why', 'io', 'impact'}:
            b('four_part has keys outside does/why/io/impact')
        if f.get('duplicate_of') is not None and not (_type(f['duplicate_of'], int) and 0 <= f['duplicate_of'] < n):
            b('duplicate_of not a file id')
        if f.get('section') not in secs:
            b('section not in sections')
        if f.get('canonical_status') == 'duplicate_candidate' and f.get('duplicate_of') is None:
            b('duplicate_candidate without duplicate_of')
    for msg, c in sorted(bad.items()):
        out.append('%s: %s (%d files, first id %d)' % (rel, msg, c, ex[msg]))
    for k, e in enumerate(g.get('edges') or []):
        if not (isinstance(e, list) and len(e) == 4 and _type(e[0], int) and _type(e[1], int)
                and 0 <= e[0] < n and 0 <= e[1] < n and e[2] in EDGE_KINDS and isinstance(e[3], str)):
            out.append('%s: edges[%d] malformed: %s' % (rel, k, json.dumps(e)[:100]))
            break
    for r in g.get('roles') or []:
        if r.get('id') not in ROLES or not re.match(r'^#[0-9a-fA-F]{6}$', str(r.get('colour', ''))):
            out.append('%s: roles entry malformed: %s' % (rel, r))
    if 'roles' not in g:
        out.append('%s: top-level "roles" missing (v1 additions)' % rel)
    for j in g.get('journeys') or []:
        for k in ('id', 'title', 'url', 'steps', 'links'):
            if k not in j:
                out.append('%s: journey %s missing "%s"' % (rel, j.get('id'), k))


def _board_squares():
    order = ['rook', 'knight', 'bishop', 'queen', 'king', 'bishop', 'knight', 'rook']
    sq = {}
    for i, f in enumerate('abcdefgh'):
        sq[f + '1'] = ('white', order[i])
        sq[f + '2'] = ('white', 'pawn')
        sq[f + '7'] = ('black', 'pawn')
        sq[f + '8'] = ('black', order[i])
    return sq


def check_board(d, rel, out):
    for k, t in (('schema', str), ('cut', str), ('rules_version', str), ('sides', dict), ('pieces', list)):
        if not _type(d.get(k), t):
            out.append('%s: "%s" missing or not %s' % (rel, k, t.__name__))
    start = _board_squares()
    seen_id, seen_sq = set(), set()
    pieces = d.get('pieces') or []
    if len(pieces) > 32:
        out.append('%s: %d pieces (> 32)' % (rel, len(pieces)))
    req = {'id': str, 'side': str, 'type': str, 'square': str, 'community': int, 'label': str, 'size': int,
           'lines': int, 'repos': list, 'role': str, 'centrality': (int, float), 'reach': (int, float),
           'unique': (int, float), 'files': list, 'why': str}
    for p in pieces:
        pid = p.get('id')
        for k, t in req.items():
            if not _type(p.get(k), t):
                out.append('%s: piece %s field "%s" missing or wrong type' % (rel, pid, k))
        if pid in seen_id:
            out.append('%s: duplicate piece id %s' % (rel, pid))
        seen_id.add(pid)
        sq = p.get('square')
        if sq in seen_sq:
            out.append('%s: two pieces on %s' % (rel, sq))
        seen_sq.add(sq)
        if not SQUARE.match(str(sq)) or start.get(sq) != (p.get('side'), p.get('type')):
            out.append('%s: piece %s (%s %s) not on a standard starting square (%s)' % (rel, pid, p.get('side'), p.get('type'), sq))
        for k in ('centrality', 'reach', 'unique'):
            v = p.get(k)
            if _type(v, (int, float)) and not 0 <= v <= 1:
                out.append('%s: piece %s %s=%s outside 0..1' % (rel, pid, k, v))
        if len(p.get('files') or []) > 200:
            out.append('%s: piece %s lists > 200 files' % (rel, pid))
    if d.get('rules_version') and d.get('rules_version') != 'chess-rules-v1':
        out.append('%s: rules_version %r (contract says chess-rules-v1)' % (rel, d.get('rules_version')))


def check_games(d, rel, out, board=None):
    for k in ('schema', 'players', 'games', 'table'):
        if k not in d:
            out.append('%s: "%s" missing' % (rel, k))
    players = {p.get('id'): p for p in d.get('players') or []}
    sides = collections.Counter(p.get('side') for p in players.values())
    if sides.get('white') != 5 or sides.get('black') != 5:
        out.append('%s: players are %s (contract: 5 white, 5 black)' % (rel, dict(sides)))
    pieces = {p['id']: p for p in (board or {}).get('pieces') or [] if 'id' in p}
    try:
        if PYLIB not in sys.path:
            sys.path.append(PYLIB)
        import chess
    except ImportError:
        chess = None
        out.append('%s: python-chess unavailable; legality not replayed (INCONCLUSIVE)' % rel)
    for gi, g in enumerate(d.get('games') or []):
        tag = '%s: games[%d] (%s v %s seed %s)' % (rel, gi, g.get('white'), g.get('black'), g.get('seed'))
        if players.get(g.get('white'), {}).get('side') != 'white' or players.get(g.get('black'), {}).get('side') != 'black':
            out.append('%s players not on their sides' % tag)
        if g.get('result') not in ('1-0', '0-1', '1/2-1/2'):
            out.append('%s result %r' % (tag, g.get('result')))
        moves = g.get('moves') or []
        if [m.get('ply') for m in moves] != list(range(1, len(moves) + 1)):
            out.append('%s ply numbers not 1..%d' % (tag, len(moves)))
        if chess is None:
            continue
        bd = chess.Board()
        loc = {sq: pid for pid, p in pieces.items() for sq in [p.get('square')]}
        ok = True
        for m in moves:
            fr, to = m.get('from'), m.get('to')
            if not (SQUARE.match(str(fr)) and SQUARE.match(str(to))):
                out.append('%s ply %s bad squares %s-%s' % (tag, m.get('ply'), fr, to))
                ok = False
                break
            cand = [mv for mv in bd.legal_moves if chess.square_name(mv.from_square) == fr and chess.square_name(mv.to_square) == to]
            promo = m.get('promotion')
            if len(cand) > 1:
                want = {'q': chess.QUEEN, 'r': chess.ROOK, 'b': chess.BISHOP, 'n': chess.KNIGHT}.get(str(promo or 'q')[:1].lower(), chess.QUEEN)
                cand = [mv for mv in cand if mv.promotion == want] or cand[:1]
            if not cand:
                out.append('%s ply %s %s %s-%s is illegal' % (tag, m.get('ply'), m.get('piece'), fr, to))
                ok = False
                break
            mv = cand[0]
            if pieces:
                if loc.get(fr) != m.get('piece'):
                    out.append('%s ply %s piece %s but %s is on %s' % (tag, m.get('ply'), m.get('piece'), loc.get(fr), fr))
                    ok = False
                    break
            cap = bd.is_capture(mv)
            if bool(m.get('capture')) != cap:
                out.append('%s ply %s capture flag %r but capture=%s' % (tag, m.get('ply'), m.get('capture'), cap))
            if pieces and m.get('capture') and cap:
                cs = to
                if bd.is_en_passant(mv):
                    cs = to[0] + fr[1]
                if loc.get(cs) != m.get('capture'):
                    out.append('%s ply %s captures %r but %s is on %s' % (tag, m.get('ply'), m.get('capture'), loc.get(cs), cs))
            # move the ids
            if pieces:
                pid = loc.pop(fr, None)
                if bd.is_en_passant(mv):
                    loc.pop(to[0] + fr[1], None)
                loc[to] = pid
                if bd.is_castling(mv):
                    rank = fr[1]
                    rf, rt = ('h' + rank, 'f' + rank) if to[0] == 'g' else ('a' + rank, 'd' + rank)
                    loc[rt] = loc.pop(rf, None)
            bd.push(mv)
            if bool(m.get('check')) != bd.is_check():
                out.append('%s ply %s check flag %r but check=%s' % (tag, m.get('ply'), m.get('check'), bd.is_check()))
        if ok and moves:
            if bd.is_checkmate():
                want = '1-0' if bd.turn == chess.BLACK else '0-1'
                if g.get('result') != want:
                    out.append('%s ends in mate but result %r (expected %s)' % (tag, g.get('result'), want))
            elif bd.is_stalemate() or bd.is_insufficient_material():
                if g.get('result') != '1/2-1/2':
                    out.append('%s ends drawn by rule but result %r' % (tag, g.get('result')))
            elif not g.get('adjudication') and not g.get('reason') and g.get('result') != '1/2-1/2' and not bd.can_claim_draw():
                o_note = '%s decisive result %r without mate and no adjudication field' % (tag, g.get('result'))
                out.append(o_note)
    tab = {t.get('player'): t for t in d.get('table') or []}
    cnt = collections.defaultdict(lambda: [0, 0, 0, 0])
    for g in d.get('games') or []:
        for side, pid in (('white', g.get('white')), ('black', g.get('black'))):
            c = cnt[pid]
            c[0] += 1
            r = g.get('result')
            if r == '1/2-1/2':
                c[2] += 1
            elif (r == '1-0') == (side == 'white'):
                c[1] += 1
            else:
                c[3] += 1
    for pid, (pl, w, dr, l) in cnt.items():
        t = tab.get(pid)
        if not t or (t.get('played'), t.get('won'), t.get('drawn'), t.get('lost')) != (pl, w, dr, l):
            out.append('%s: table row for %s does not re-add from games (expected %d/%d/%d/%d)' % (rel, pid, pl, w, dr, l))


def check_overlay(d, rel, out, o):
    for k in ('schema', 'exp', 'rules', 'cut', 'n', 'state', 'key', 'cols'):
        if k not in d:
            out.append('%s: "%s" missing (lab overlay contract)' % (rel, k))
    n = d.get('n')
    for c, v in (d.get('cols') or {}).items():
        if not isinstance(v, list) or len(v) != n:
            out.append('%s: cols.%s length %s != n %s' % (rel, c, len(v) if isinstance(v, list) else '?', n))


def check_metrics(d, rel, out, o):
    ov = rel[:-len('.metrics.json')] + '.json'
    for k in ('exp', 'rules', 'hypothesis', 'algorithm', 'cut', 'deterministic', 'overlay_sha256', 'verdict'):
        if k not in d:
            out.append('%s: "%s" missing' % (rel, k))
    if os.path.exists(o.p(ov)):
        h = sha256_file(o.p(ov))
        if d.get('overlay_sha256') and not overlay_digest_ok(o.p(ov), d['overlay_sha256'], o, 'V6'):
            out.append('%s: overlay_sha256 %s.. but %s hashes to %s..' % (rel, d['overlay_sha256'][:12], ov, h[:12]))
        if d.get('overlay_bytes') is not None and os.path.getsize(o.p(ov)) != d['overlay_bytes']:
            out.append('%s: overlay_bytes %s but file is %d' % (rel, d['overlay_bytes'], os.path.getsize(o.p(ov))))


CONTRACT_FILES = None


def contract_keys_for(schema, o):
    """Generic: find a *CONTRACT*.md that names this schema and return the JSON keys its blocks name."""
    global CONTRACT_FILES
    if CONTRACT_FILES is None:
        CONTRACT_FILES = []
        for dp, dns, fns in os.walk(EXPLORE):
            dns[:] = [d for d in dns if d not in SKIP_DIRS]
            CONTRACT_FILES += sorted((os.path.join(dp, f) for f in fns if f.endswith('.md')),
                                     key=lambda p: 'CONTRACT' not in p.upper())
    cands = CONTRACT_FILES + [o.p(f) for f in o.files if 'CONTRACT' in f.upper() and f.endswith('.md')]
    for c in cands:
        t = io.open(c, encoding='utf-8', errors='replace').read()
        for blk in re.findall(r'```json\n(.*?)```', t, re.S):
            if '"%s"' % schema in blk:
                return c, _top_keys(re.sub(r'//[^\n]*', '', blk))
    return None, None


def _top_keys(blk):
    """Keys at depth 1 of a pseudo-JSON contract block (nested example items may be legitimately absent)."""
    keys, depth, i = set(), 0, 0
    for m in re.finditer(r'[{}\[\]]|"([A-Za-z_][A-Za-z0-9_]*)"\s*:', blk):
        s = m.group(0)
        if s in '{[':
            depth += 1
        elif s in '}]':
            depth -= 1
        elif depth == 1:
            keys.add(m.group(1))
    return keys


def _all_keys(x, acc):
    if isinstance(x, dict):
        for k, v in x.items():
            acc.add(k)
            _all_keys(v, acc)
    elif isinstance(x, list):
        for v in x[:200]:
            _all_keys(v, acc)
    return acc


@vaccine('V6', 'contracts',
         'A writer and its readers drift apart: a field is renamed, dropped or filled outside its contract.',
         'A JSON file fails its contract (GRAPH-CONTRACT.md, chess/CONTRACT.md, lab overlay contract) or a recorded '
         'hash/sum does not re-add.',
         'every build',
         'GRAPH-CONTRACT.md and chess/CONTRACT.md: change only by bumping schema and updating every reader.')
def v_contracts(o):
    out = []
    checked = 0
    board_by_dir = {}
    for rel in o.json_files:
        d = o.json(rel)
        if isinstance(d, dict) and d.get('schema') == 'explore-chess-board-v1':
            board_by_dir[os.path.dirname(rel)] = d
    for rel in o.json_files:
        d = o.json(rel)
        if isinstance(d, Exception):
            out.append('%s: not valid JSON (%s)' % (rel, str(d)[:100]))
            continue
        if not isinstance(d, dict):
            continue
        sch = d.get('schema')
        if sch == 'explore-build-graph-v1' or os.path.basename(rel) == 'build_graph.json':
            check_build_graph(d, rel, out, o)
        elif sch == 'explore-chess-board-v1':
            check_board(d, rel, out)
        elif sch == 'explore-chess-games-v1':
            check_games(d, rel, out, board_by_dir.get(os.path.dirname(rel)) or next(iter(board_by_dir.values()), None))
        elif sch == 'explore-lab-overlay-v1':
            check_overlay(d, rel, out, o)
        elif rel.endswith('.metrics.json') and 'overlay_sha256' in d:
            check_metrics(d, rel, out, o)
        elif sch == 'explore-lab-keys-v1':
            n = len(d.get('k') or [])
            if len(d.get('blob') or []) != n:
                out.append('%s: k and blob lengths differ' % rel)
            bad = [i for i, k in enumerate(d.get('k') or []) if not KEY_RX.match(k)]
            if bad:
                out.append('%s: %d keys not repo@commit:path (first index %d)' % (rel, len(bad), bad[0]))
        elif sch == 'explore-visual-v1':
            for k in ('cut', 'roles', 'n', 'e'):
                if k not in d:
                    out.append('%s: "%s" missing (visualise.py contract)' % (rel, k))
        elif sch:
            cf, keys = contract_keys_for(sch, o)
            if not cf:
                o.notes['V6'].append('%s: schema %r has no contract file to check against (UNCHECKED)' % (rel, sch))
                continue
            missing = sorted(keys - set(d))
            if missing:
                out.append('%s: keys named in %s absent: %s' % (rel, os.path.relpath(cf, EXPLORE), ', '.join(missing[:20])))
        else:
            o.notes['V6'].append('%s: no "schema" field (UNCHECKED)' % rel)
            continue
        checked += 1
    if not checked:
        o.status_override['V6'] = 'N/A'
    o.notes['V6'].append('%d JSON files checked against a contract' % checked)
    return out


# ---- V7 determinism
def _dir_digest(d, mask=None):
    res = {}
    for dp, dns, fns in os.walk(d):
        for fn in fns:
            p = os.path.join(dp, fn)
            b = open(p, 'rb').read()
            if mask:
                for m in mask:
                    b = b.replace(m.encode(), b'<MASKED>')
            res[os.path.relpath(p, d)] = hashlib.sha256(b).hexdigest()
    return res


def _cmp_digest(a, b, label, out, limit=12):
    diff = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
    for k in diff[:limit]:
        out.append('%s: %s differs (%s)' % (label, k, 'missing in one' if k not in a or k not in b else 'bytes'))
    if len(diff) > limit:
        out.append('%s: ... %d more differing files' % (label, len(diff) - limit))
    return diff


def _tools_hash():
    h = hashlib.sha256()
    for dp, dns, fns in os.walk(EXPLORE):
        dns[:] = sorted(d for d in dns if d not in SKIP_DIRS and d != 'verify')
        for fn in sorted(fns):
            if fn.endswith(('.py', '.html', '.css', '.js')):
                h.update(fn.encode())
                h.update(open(os.path.join(dp, fn), 'rb').read())
    return h.hexdigest()


@vaccine('V7', 'determinism',
         'The same input gives different bytes, so nobody can tell a change of evidence from noise.',
         'Two rebuilds from one input differ, or a recorded output hash does not match the file.',
         'every build',
         'visualise.py docstring ("same graph in, byte-identical files out"); lab common.py (each experiment ran twice, '
         'overlay_sha256 recorded); chess CONTRACT ("players are deterministic given a seed").')
def v_determinism(o):
    out = []
    did = 0
    tmp = tempfile.mkdtemp(prefix='vk8-det-', dir='/tmp/vk/8') if os.path.isdir('/tmp/vk/8') else tempfile.mkdtemp()
    try:
        for rel in o.files:
            if os.path.basename(rel) != 'build_graph.json':
                continue
            site = os.path.dirname(o.p(rel))
            vis = os.path.join(EXPLORE, 'visualise.py')
            if os.path.exists(vis):
                th = _tools_hash()
                digs = []
                for k in ('a', 'b'):
                    od = os.path.join(tmp, 'vis-' + k)
                    r = subprocess.run([sys.executable, vis, '--graph', o.p(rel), '--out', od], capture_output=True, text=True, timeout=600)
                    if r.returncode:
                        out.append('visualise.py failed: %s' % r.stderr.strip()[-300:])
                        break
                    digs.append(_dir_digest(od))
                if len(digs) == 2:
                    did += 1
                    if th != _tools_hash():
                        o.notes['V7'].append('tools changed during the visualise rebuild: INCONCLUSIVE')
                    else:
                        if not _cmp_digest(digs[0], digs[1], 'visualise.py rebuild A vs B', out):
                            o.notes['V7'].append('visualise.py run twice on %s: %d files byte-identical' % (rel, len(digs[0])))
                        pub = os.path.join(site, 'visual')
                        if os.path.isdir(pub):
                            d = _cmp_digest(digs[0], {k: v for k, v in _dir_digest(pub).items() if k in digs[0] or True},
                                            'visualise.py rebuild vs published visual/', [], 0)
                            if d:
                                o.notes['V7'].append('published visual/ differs from a fresh visualise.py run in %d files '
                                                     '(%s): built by older code or another graph, not a determinism fault'
                                                     % (len(d), ', '.join(d[:4])))
            if o.rebuild_site:
                g = o.json(rel)
                # Snapshot the tools (and essays) first, so teammates editing build.py mid-run cannot make the
                # two rebuilds differ: both runs use the same frozen code.
                snap = os.path.join(tmp, 'snap')
                shutil.copytree(EXPLORE, os.path.join(snap, 'tools', 'explore'),
                                ignore=shutil.ignore_patterns('__pycache__', 'verify'))
                essays = os.path.join(os.path.dirname(os.path.dirname(EXPLORE)), 'essays')
                if os.path.isdir(essays):
                    shutil.copytree(essays, os.path.join(snap, 'essays'))
                th = _tools_hash()
                digs = []
                for k in ('a', 'b'):
                    od = os.path.join(tmp, 'site-' + k)
                    cmd = [sys.executable, os.path.join(snap, 'tools', 'explore', 'build.py'), '--src', o.rebuild_site,
                           '--out', od, '--kuiper-tools', KUIPER_TOOLS]
                    r = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
                    if r.returncode:
                        out.append('build.py rebuild failed: %s' % r.stderr.strip()[-300:])
                        break
                    gg = json.load(open(os.path.join(od, 'build_graph.json')))
                    digs.append((gg['cut'], od))
                if len(digs) == 2:
                    did += 1
                    if th != _tools_hash():
                        o.notes['V7'].append('tools in the working tree changed during the rebuild; both rebuilds used '
                                             'one frozen snapshot, so the A/B comparison stands')
                    if True:
                        cuts = [digs[0][0], digs[1][0], digs[0][0][:10]]
                        da = {k: v for k, v in _dir_digest(digs[0][1], cuts).items() if not k.endswith('.parquet')}
                        db = {k: v for k, v in _dir_digest(digs[1][1], cuts).items() if not k.endswith('.parquet')}
                        if not _cmp_digest(da, db, 'build.py rebuild A vs B (cut stamp masked, parquet excluded)', out):
                            o.notes['V7'].append('build.py run twice: %d files identical after masking the cut stamp' % len(da))
                        dp_ = _cmp_digest(da, {k: v for k, v in _dir_digest(site, [g.get('cut', '@@'), g.get('cut', '@@')[:10]]).items()
                                               if not k.endswith('.parquet')}, 'x', [], 0)
                        o.notes['V7'].append('rebuild vs the published build under test: %d of %d files differ (expected if the '
                                             'tools changed since that build)' % (len(dp_), len(da)))
        for rel in o.files:
            if rel.endswith('.metrics.json'):
                d = o.json(rel)
                if isinstance(d, dict) and 'deterministic' in d:
                    did += 1
                    if d.get('deterministic') is not True:
                        out.append('%s: records deterministic=%r' % (rel, d.get('deterministic')))
                    ov = rel[:-len('.metrics.json')] + '.json'
                    if os.path.exists(o.p(ov)) and d.get('overlay_sha256') and not overlay_digest_ok(o.p(ov), d['overlay_sha256'], o, 'V7'):
                        out.append('%s: overlay bytes no longer match the recorded sha256' % ov)
        chess_dir = os.path.join(EXPLORE, 'chess')
        names = {os.path.basename(f): f for f in o.files}
        if 'board.json' in names and os.path.exists(os.path.join(chess_dir, 'board.py')):
            did += 1
            res = []
            for k in ('a', 'b'):
                od = os.path.join(tmp, 'chess-' + k)
                os.makedirs(od, exist_ok=True)
                r = subprocess.run([sys.executable, os.path.join(chess_dir, 'board.py'), '--help'], capture_output=True, text=True, timeout=60)
                args = []
                if '--out' in r.stdout:
                    args = ['--out', os.path.join(od, 'board.json')]
                r = subprocess.run([sys.executable, os.path.join(chess_dir, 'board.py')] + args, capture_output=True, text=True,
                                   timeout=600, cwd=od)
                f = os.path.join(od, 'board.json')
                res.append(sha256_file(f) if os.path.exists(f) else None)
            if None in res:
                o.notes['V7'].append('chess board.py has no --out option I could use; recorded only (INCONCLUSIVE for chess)')
            elif res[0] != res[1]:
                out.append('chess board.py: two runs give different board.json bytes')
            elif res[0] != sha256_file(o.p(names['board.json'])):
                o.notes['V7'].append('published board.json differs from a fresh board.py run (input or code changed)')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if not did:
        o.status_override['V7'] = 'N/A'
    return out


# ---- V8 accessibility markup
@vaccine('V8', 'a11y-markup',
         'A page cannot be used with a screen reader or found by title.',
         'No <html lang>, empty <title>, an image without alt, a control or link with no accessible name.',
         'every build',
         'WCAG 2.2 A: 3.1.1, 2.4.2, 1.1.1, 4.1.2.')
def v_a11y(o):
    out = []
    agg = collections.defaultdict(list)
    for rel in o.html_files:
        s = o.summary(rel)
        if not s.lang:
            agg['no <html lang>'].append(rel)
        if not (s.title or '').strip():
            agg['empty or missing <title>'].append(rel)
        for line, a in s.imgs:
            if 'alt' not in a and a.get('role') != 'presentation' and a.get('aria-hidden') != 'true':
                agg['<img> without alt'].append('%s:%d' % (rel, line))
        for c in s.controls:
            a = c['attrs']
            nm = ' '.join(''.join(c['name']).split())
            typ = a.get('type', '').lower()
            named = bool(nm or c.get('in_label') or a.get('aria-label') or a.get('aria-labelledby') or a.get('title')
                         or (a.get('id') and a['id'] in s.label_for)
                         or (c['tag'] == 'input' and typ in ('submit', 'button', 'reset', 'image') and (a.get('value') or a.get('alt'))))
            if not named:
                agg['<%s> with no accessible name' % c['tag']].append('%s:%d' % (rel, c['line']))
    for k, v in agg.items():
        out.append('%s: %d, e.g. %s' % (k, len(v), ', '.join(v[:8])))
    if not o.html_files:
        o.status_override['V8'] = 'N/A'
    return out


# ---- V9 contrast
NAMED = {'white': '#ffffff', 'black': '#000000', 'red': '#ff0000', 'green': '#008000', 'blue': '#0000ff',
         'yellow': '#ffff00', 'cyan': '#00ffff', 'aqua': '#00ffff', 'magenta': '#ff00ff', 'gray': '#808080',
         'grey': '#808080', 'silver': '#c0c0c0', 'orange': '#ffa500', 'navy': '#000080', 'lime': '#00ff00'}


def parse_colour(v, var=None):
    if not v:
        return None
    v = v.strip().lower()
    if var:
        for _ in range(4):
            m = re.search(r'var\(\s*(--[\w-]+)\s*(?:,\s*([^)]+))?\)', v)
            if not m:
                break
            v = v.replace(m.group(0), var.get(m.group(1), m.group(2) or ''))
    m = re.search(r'#([0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{3,4})\b', v)
    if m:
        h = m.group(1)
        if len(h) in (3, 4):
            h = ''.join(c * 2 for c in h)
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        a = int(h[6:8], 16) / 255 if len(h) == 8 else 1.0
        return (r, g, b, a)
    m = re.search(r'rgba?\(\s*([\d.]+)[ ,]+([\d.]+)[ ,]+([\d.]+)(?:\s*[,/]\s*([\d.]+%?))?\s*\)', v)
    if m:
        a = m.group(4)
        a = 1.0 if a is None else (float(a[:-1]) / 100 if a.endswith('%') else float(a))
        return (float(m.group(1)), float(m.group(2)), float(m.group(3)), a)
    for w in re.findall(r'[a-z]+', v):
        if w in NAMED:
            return parse_colour(NAMED[w])
        if w in ('transparent',):
            return (0, 0, 0, 0.0)
    return None


def blend(fg, bg):
    a = fg[3]
    return (fg[0] * a + bg[0] * (1 - a), fg[1] * a + bg[1] * (1 - a), fg[2] * a + bg[2] * (1 - a), 1.0)


def luminance(c):
    def ch(x):
        x = x / 255
        return x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(c[0]) + 0.7152 * ch(c[1]) + 0.0722 * ch(c[2])


def contrast(a, b):
    la, lb = luminance(a), luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def css_rules(css):
    css = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
    css = re.sub(r'@(media|supports|layer|container)[^{]*\{', '', css)
    rules = []
    for m in re.finditer(r'([^{}@]+)\{([^{}]*)\}', css):
        decl = {}
        for d in m.group(2).split(';'):
            if ':' in d:
                k, v = d.split(':', 1)
                decl[k.strip().lower()] = v.strip()
        for sel in m.group(1).split(','):
            rules.append((sel.strip(), decl))
    return rules


def hexs(c):
    return '#%02x%02x%02x' % tuple(int(round(x)) for x in c[:3])


@vaccine('V9', 'a11y-contrast',
         'Text is drawn in a colour too close to its background to read.',
         'A CSS rule (or palette colour used for text) gives a contrast ratio under 4.5:1.',
         'every build',
         'WCAG 2.2 AA 1.4.3 (4.5:1 for body text); palette from GRAPH-CONTRACT.md.')
def v_contrast(o):
    out = []
    sheets = []
    seen = set()
    for rel in o.by_ext('.css'):
        sheets.append((rel, o.text(rel)))
    for rel in o.html_files:
        s = o.summary(rel)
        for t in s.styles:
            h = hashlib.md5(t.encode()).hexdigest()
            if h not in seen:
                seen.add(h)
                sheets.append((rel + ' <style>', t))
    rules = []
    for src, css in sheets:
        rules += [(src, sel, d) for sel, d in css_rules(css)]
    var = {}
    for src, sel, d in rules:
        for k, v in d.items():
            if k.startswith('--'):
                var[k] = v
    page_bg = (255, 255, 255, 1.0)
    page_fg = (0, 0, 0, 1.0)
    for src, sel, d in rules:
        if sel in ('body', 'html', ':root'):
            bg = parse_colour(d.get('background-color') or d.get('background'), var)
            fg = parse_colour(d.get('color'), var)
            if bg and bg[3] > 0:
                page_bg = bg
            if fg:
                page_fg = fg
    page_bg = blend(page_bg, (255, 255, 255, 1))
    by_sel = collections.defaultdict(dict)
    for src, sel, d in rules:
        by_sel[sel].update(d)
    checked = 0
    bad = {}
    for src, sel, d in rules:
        fg = parse_colour(d.get('color'), var)
        bgv = d.get('background-color') or d.get('background')
        bg = parse_colour(bgv, var)
        if not fg and not bg:
            continue
        if ':hover' in sel or '::selection' in sel or 'placeholder' in sel:
            continue
        if bg and not fg:
            # text colour from a component rule: ".badge.r-x" -> ".badge"
            for part in re.findall(r'\.[\w-]+', sel):
                for cand in (part, sel.split(part)[0] + part):
                    c2 = parse_colour(by_sel.get(cand, {}).get('color'), var)
                    if c2:
                        fg = c2
                        break
                if fg:
                    break
            if not fg:
                continue  # a background with no text colour of its own: decorative
        if fg and (not bg or bg[3] == 0):
            if any(o2 != sel and o2.startswith(sel) and (by_sel[o2].get('background') or by_sel[o2].get('background-color'))
                   for o2 in by_sel):
                continue  # a base class whose variants set the background (".badge" -> ".badge.r-x"): checked there
            bg = page_bg
        bgb = blend(bg, page_bg)
        fgb = blend(fg, bgb)
        r = contrast(fgb, bgb)
        checked += 1
        if r < 4.5:
            bad[(sel, hexs(fgb), hexs(bgb))] = (src, r)
    for (sel, f, b), (src, r) in sorted(bad.items(), key=lambda kv: kv[1][1]):
        out.append('%s: "%s" text %s on %s = %.2f:1' % (src, sel, f, b, r))
    for rel in o.html_files[:400]:
        s = o.summary(rel)
        for line, st in s.inline_styles:
            d = dict((k.strip().lower(), v.strip()) for k, v in (x.split(':', 1) for x in st.split(';') if ':' in x))
            fg = parse_colour(d.get('color'), var)
            bg = parse_colour(d.get('background') or d.get('background-color'), var)
            if fg and bg:
                checked += 1
                r = contrast(blend(fg, page_bg), blend(bg, page_bg))
                if r < 4.5:
                    out.append('%s:%d style="%s" = %.2f:1' % (rel, line, st[:80], r))
    for rel in o.json_files:
        if os.path.basename(rel) in ('build_graph.json',):
            g = o.json(rel)
            for role in (g.get('roles') or []) if isinstance(g, dict) else []:
                c = parse_colour(role.get('colour'))
                if c:
                    checked += 1
                    r = contrast(c, page_bg)
                    if r < 4.5:
                        out.append('%s: role palette "%s" %s on page background %s = %.2f:1 (used for text/badges)'
                                   % (rel, role.get('id'), role.get('colour'), hexs(page_bg), r))
    if not checked:
        o.status_override['V9'] = 'N/A'
    o.notes['V9'].append('%d colour pairs checked; page background %s' % (checked, hexs(page_bg)))
    return out


# ---- V10 mobile
MOBILE_JS = r'''() => {
  const vw = document.documentElement.clientWidth;
  const sw = Math.max(document.documentElement.scrollWidth, document.body ? document.body.scrollWidth : 0);
  const small = [];
  const sel = 'a[href],button,input:not([type=hidden]),select,textarea,summary,[role=button],[role=link],[role=tab]';
  for (const el of document.querySelectorAll(sel)) {
    const r = el.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) continue;
    const cs = getComputedStyle(el);
    if (cs.visibility === 'hidden' || cs.display === 'none') continue;
    if (el.tagName === 'A' && cs.display === 'inline') {
      // links inside a sentence are exempt (WCAG 2.5.8 inline exception)
      const p = el.parentElement;
      const own = (el.textContent || '').trim().length;
      const ptxt = p ? (p.textContent || '').trim().length : 0;
      if (p && ptxt > own + 2 && !['NAV'].includes(p.tagName) && !p.closest('nav')) continue;
    }
    if (el.closest('pre,code')) continue;
    if (r.height < 40 || r.width < 40) {
      const label = (el.getAttribute('aria-label') || el.textContent || el.value || el.tagName).trim().slice(0, 40);
      small.push(`${el.tagName.toLowerCase()} "${label}" ${Math.round(r.width)}x${Math.round(r.height)}`);
    }
  }
  return {vw, sw, small};
}'''


def sample_pages(o, k=8):
    hs = o.html_files
    if not hs:
        return []
    pick = []
    prefs = ['index.html', 'search.html', 'visual/index.html', 'journeys/a.html', 'chess/index.html', 'clarity/index.html']
    for p in prefs:
        for h in hs:
            if h == p or h.endswith('/' + p):
                if h not in pick:
                    pick.append(h)
                break
    by_dir = collections.OrderedDict()
    for h in hs:
        by_dir.setdefault(os.path.dirname(h), []).append(h)
    for dname, lst in by_dir.items():
        if len(pick) >= k:
            break
        if not any(os.path.dirname(x) == dname for x in pick):
            pick.append(lst[0])
    i = 0
    while len(pick) < min(k, len(hs)):
        h = hs[(i * 7919) % len(hs)]
        if h not in pick:
            pick.append(h)
        i += 1
    return pick[:k]


class _Server:
    def __init__(self, root):
        import http.server
        import socketserver
        handler = lambda *a, **kw: http.server.SimpleHTTPRequestHandler(*a, directory=root, **kw)  # noqa
        http.server.SimpleHTTPRequestHandler.log_message = lambda *a, **k: None
        socketserver.TCPServer.allow_reuse_address = True
        self.httpd = socketserver.ThreadingTCPServer(('127.0.0.1', 0), handler)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


@vaccine('V10', 'mobile',
         'The site works on a desk and breaks on a phone.',
         'At 390x844 a sampled page scrolls sideways, has tap targets under 40px, logs console errors or requests a '
         'non-allow-listed host.',
         'every build',
         'Owner request: mobile sanity via Playwright headless Chromium at 390x844 on a sample of pages.')
def v_mobile(o):
    out = []
    if not o.mobile_enabled:
        o.status_override['V10'] = 'N/A'
        o.notes['V10'].append('disabled (--no-mobile)')
        return out
    pages = sample_pages(o)
    if not pages:
        o.status_override['V10'] = 'N/A'
        return out
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        o.status_override['V10'] = 'INCONCLUSIVE'
        o.notes['V10'].append('playwright not installed')
        return out
    serve_root = os.path.dirname(o.base_dir.rstrip('/'))
    prefix = '/' + os.path.basename(o.base_dir.rstrip('/'))
    srv = _Server(serve_root)
    inconclusive = []
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            ctx = b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
            for rel in pages:
                pg = ctx.new_page()
                errs, blocked_ok, blocked_bad = [], [], []

                def route(r, blocked_ok=blocked_ok, blocked_bad=blocked_bad):
                    u = urllib.parse.urlsplit(r.request.url)
                    if u.scheme in ('data', 'blob') or (u.hostname or '') in LOCAL_HOSTS:
                        return r.continue_()
                    (blocked_ok if host_allowed(u.hostname, r.request.url) else blocked_bad).append(r.request.url)
                    return r.abort()
                pg.route('**/*', route)
                pg.on('console', lambda m, errs=errs: errs.append(m.text[:160]) if m.type == 'error' else None)
                pg.on('pageerror', lambda e, errs=errs: errs.append('pageerror: ' + str(e)[:160]))
                url = 'http://127.0.0.1:%d%s/%s' % (srv.port, prefix, urllib.parse.quote(rel))
                try:
                    pg.goto(url, wait_until='load', timeout=45000)
                    pg.wait_for_timeout(1200)
                    m = pg.evaluate(MOBILE_JS)
                except Exception as e:
                    out.append('%s: failed to load (%s)' % (rel, str(e)[:120]))
                    pg.close()
                    continue
                if m['vw'] > 391:
                    out.append('%s: no responsive viewport (layout is %dpx wide on a 390px phone; add <meta name=viewport>)' % (rel, m['vw']))
                elif m['sw'] > m['vw'] + 1:
                    out.append('%s: horizontal scroll (content %dpx wide in a %dpx viewport)' % (rel, m['sw'], m['vw']))
                if m['small']:
                    out.append('%s: %d tap targets under 40px, e.g. %s' % (rel, len(m['small']), '; '.join(m['small'][:5])))
                for u in sorted(set(blocked_bad))[:5]:
                    out.append('%s: requested non-allow-listed host %s' % (rel, u[:120]))
                if errs:
                    if blocked_ok:
                        inconclusive.append('%s: %d console errors while the allow-listed CDN (%s) was unreachable offline; '
                                            'first: %s' % (rel, len(errs), urllib.parse.urlsplit(blocked_ok[0]).hostname, errs[0]))
                    else:
                        out.append('%s: %d console errors, first: %s' % (rel, len(errs), ' | '.join(errs[:2])))
                pg.close()
            b.close()
    finally:
        srv.close()
    o.notes['V10'].append('sampled: ' + ', '.join(pages))
    o.notes['V10'] += inconclusive
    return out


# ---- V11 cleaning records
CLEAN_KEY = re.compile(r'^[A-Za-z0-9_.-]+@[0-9a-f]{40} .+:\d+-\d+ (?:[0-9a-f]{40}|-)$')
CLEAN_CATS = {'noise-generated', 'noise-vendored', 'noise-minified', 'noise-data-blob', 'near-copy-of',
              'family-older-than', 'unit-duplicate-of', 'keep'}
DELETE_WORDS = re.compile(r'\b(delete|deleted|deleting|remove from (?:the )?(?:repo|repository|source)|rm -rf|git rm|'
                          r'unlink|purge|wipe)\b', re.I)
GRAPH_CACHE = {}


def _graph_for_cut(cut, o):
    cands = [o.p(f) for f in o.files if os.path.basename(f) == 'build_graph.json']
    cands += sorted(os.path.join('/tmp', x, 'explore-code', 'build_graph.json') for x in os.listdir('/tmp') if re.match(r'site\d+$', x))
    for c in cands:
        if not os.path.exists(c):
            continue
        if c not in GRAPH_CACHE:
            try:
                g = json.load(open(c))
                GRAPH_CACHE[c] = (g.get('cut'), g.get('files') or [])
            except Exception:
                continue
        if GRAPH_CACHE[c][0] == cut:
            return c, GRAPH_CACHE[c][1]
    return None, None


def _check_clean_record(r, where, out, files, setaside):
    if not isinstance(r, dict):
        out.append('%s: not an object' % where)
        return
    key = r.get('key', '')
    if not CLEAN_KEY.match(str(key)):
        out.append('%s: key missing or malformed: %r' % (where, str(key)[:100]))
    cat = str(r.get('category', ''))
    tok = cat.split(' ', 1)[0]
    if tok not in CLEAN_CATS:
        out.append('%s: category %r outside the contract' % (where, cat[:60]))
    elif ' ' in cat and not CLEAN_KEY.match(cat.split(' ', 1)[1]):
        out.append('%s: target key malformed in category %r' % (where, cat[:100]))
    if 'evidence' in r or 'reason' in r or not setaside:
        if not r.get('evidence') or not isinstance(r.get('evidence'), list):
            out.append('%s: no evidence list' % where)
    blob = ' '.join([str(r.get('reason', '')), cat] + [str(e) for e in r.get('evidence') or []])
    m = DELETE_WORDS.search(NEGATION.sub('', str(r.get('reason', '')) + ' ' + cat))
    if m:
        out.append('%s: proposes "%s" (cleaning may only set aside, never delete source)' % (where, m.group(0)))
    fid = r.get('file_id')
    if setaside and files is not None and isinstance(fid, int) and 0 <= fid < len(files):
        f = files[fid]
        if f.get('reachable') or f.get('canonical_status') == 'production_core' or f.get('entry'):
            reason = str(r.get('reason', '')).strip()
            if len(reason) < 12 or not r.get('evidence'):
                out.append('%s: file %d is reachable/entry/production_core but set aside without a reason and evidence'
                           % (where, fid))


@vaccine('V11', 'clean-records',
         'Cleaning quietly becomes deletion, or files leave the main view with no evidence anyone can check.',
         'A clean proposal or manifest record has no key or evidence, proposes deleting source, uses a category outside '
         'the contract, or sets aside a reachable file without a reason.',
         'every clean run',
         'clean/CONTRACT.md (clean-proposals-v1, clean-manifest-v1): "Nothing is ever deleted from any source repository."')
def v_clean(o):
    out = []
    checked = 0
    for rel in o.json_files:
        d = o.json(rel)
        if not isinstance(d, dict) or d.get('schema') not in ('clean-proposals-v1', 'clean-manifest-v1'):
            continue
        if os.path.islink(o.p(rel)):
            continue
        gp, files = _graph_for_cut(d.get('graph_cut'), o)
        if files is None:
            o.notes['V11'].append('%s: no build_graph.json with cut %s found; reachability not checked' % (rel, d.get('graph_cut')))
        if d['schema'] == 'clean-proposals-v1':
            for i, r in enumerate(d.get('proposals') or []):
                checked += 1
                sa = isinstance(r, dict) and str(r.get('category', '')).split(' ')[0] != 'keep' and not (
                    str(r.get('category', '')).startswith('unit-duplicate-of') and not r.get('covers_whole_file'))
                _check_clean_record(r, '%s: proposals[%d]' % (rel, i), out, files, sa)
        else:
            if d.get('dry_run') is not True:
                o.notes['V11'].append('%s: dry_run is %r (approved manifest)' % (rel, d.get('dry_run')))
            for i, r in enumerate(d.get('set_aside') or []):
                checked += 1
                _check_clean_record(r, '%s: set_aside[%d]' % (rel, i), out, files, True)
            for i, r in enumerate(d.get('main_view') or []):
                if not CLEAN_KEY.match(str(r.get('key', ''))):
                    out.append('%s: main_view[%d] key malformed' % (rel, i))
            c = d.get('counts') or {}
            mv, sa = len(d.get('main_view') or []), len(d.get('set_aside') or [])
            if files is not None and mv + sa != len(files):
                out.append('%s: main_view %d + set_aside %d != %d files in the graph' % (rel, mv, sa, len(files)))
            ids = [r.get('file_id') for r in (d.get('main_view') or []) + (d.get('set_aside') or [])]
            if len(ids) != len(set(ids)):
                out.append('%s: a file is in both main_view and set_aside (or twice)' % rel)
            if c.get('main_view') not in (None, mv) or c.get('set_aside') not in (None, sa):
                out.append('%s: counts do not re-add (main_view %s/%d, set_aside %s/%d)' % (rel, c.get('main_view'), mv, c.get('set_aside'), sa))
            if files is not None:
                reach = sum(1 for r in d.get('set_aside') or [] if isinstance(r.get('file_id'), int)
                            and r['file_id'] < len(files) and files[r['file_id']].get('reachable'))
                o.notes['V11'].append('%s: %d set aside, %d of them reachable (each must carry reason + evidence)' % (rel, sa, reach))
    if not checked:
        o.status_override['V11'] = 'N/A'
    o.notes['V11'].append('%d clean records checked' % checked)
    return out


# ------------------------------------------------------------------ runner
def run_output(o, only=None):
    res = {}
    for v in VACCINES:
        if only and v['id'] not in only and v['name'] not in only:
            continue
        t0 = time.time()
        try:
            f = v['antibody'](o)
        except Exception:
            f = ['ANTIBODY CRASHED (fail-closed): ' + traceback.format_exc().strip().split('\n')[-1]]
        st = o.status_override.get(v['id'])
        if f:
            st = 'FAIL'
        elif not st:
            st = 'PASS'
        res[v['id']] = {'status': st, 'findings': f, 'notes': list(o.notes.get(v['id'], [])),
                        'seconds': round(time.time() - t0, 1), 'at': now()}
    return res


def merge_newer(res, path):
    """Fold in per-vaccine results from findings.json that are newer than ours (a parallel partial run, e.g. the
    slow site-rebuild determinism check, must not be overwritten by the watch loop)."""
    if not os.path.exists(path):
        return res
    try:
        old = json.load(open(path))
    except Exception:
        return res
    for k, v in old.items():
        if k not in res:
            continue
        for vid, x in v.get('res', {}).items():
            mine = res[k]['res'].get(vid)
            if mine is None or x.get('at', '') > mine.get('at', ''):
                res[k]['res'][vid] = x
    return res


def discover():
    outs = []
    sites = sorted(d for d in (os.path.join('/tmp', x, 'explore-code') for x in os.listdir('/tmp') if re.match(r'site\d+$', x))
                   if os.path.isdir(d))
    sites = [s for s in sites if int(re.search(r'site(\d+)', s).group(1)) >= 7]
    outs += sites
    if os.path.isdir('/tmp/lab-out'):
        outs.append('/tmp/lab-out')
    if os.path.isdir('/tmp/vk'):
        for n in sorted(os.listdir('/tmp/vk')):
            d = os.path.join('/tmp/vk', n)
            if n == '8' or not os.path.isdir(d):
                continue
            has = False
            for dp, dns, fns in os.walk(d):
                dns[:] = [x for x in dns if x not in SKIP_DIRS]
                if 'build_graph.json' in fns and dp != d:
                    outs.append(dp)
                if any(os.path.splitext(f)[1].lower() in ('.html', '.json', '.txt', '.md') for f in fns):
                    has = True
            if has:
                outs.append(d)
    return outs


def run_paths(paths, args, cache=None):
    results = {}
    for pth in paths:
        o = Output(pth, rebuild_site=args.rebuild_site if '/tmp/site' in pth else None, mobile=not args.no_mobile,
                   words=load_words(args.words))
        # nested explore sites are reported on their own; skip them inside a parent output
        if any(q != pth and q.startswith(pth.rstrip('/') + '/') for q in paths):
            nested = [os.path.relpath(q, pth) for q in paths if q != pth and q.startswith(pth.rstrip('/') + '/')]
            o.files = [f for f in o.files if not any(f.startswith(n + '/') for n in nested)]
        fp = o.fingerprint() + CODE_VERSION + ('R' if o.rebuild_site else '')
        if cache is not None and cache.get(pth, {}).get('fp') in (fp, fp + 'R'):
            results[pth] = cache[pth]
            continue
        t0 = time.time()
        print('[%s] verifying %s (%d files, kinds %s)' % (now(), pth, len(o.files), ','.join(sorted(o.kinds())) or '-'), flush=True)
        r = run_output(o, args.only.split(',') if args.only else None)
        results[pth] = {'fp': fp, 'at': now(), 'files': len(o.files), 'kinds': sorted(o.kinds()), 'res': r,
                        'seconds': round(time.time() - t0)}
        if cache is not None:
            cache[pth] = results[pth]
        for vid, x in r.items():
            print('   %-4s %-13s %-12s %d findings (%ss)' % (vid, vname(vid), x['status'], len(x['findings']), x['seconds']), flush=True)
    return results


def vname(vid):
    return next(v['name'] for v in VACCINES if v['id'] == vid)


def load_words(path):
    if not path:
        return RELIGIOUS_WORDS
    return [w.strip().lower() for w in io.open(path, encoding='utf-8') if w.strip() and not w.startswith('#')]


def write_report(results, path, history=None, extra_sections=()):
    vids = [v['id'] for v in VACCINES]
    L = ['# Vaccines report: independent verification of Explore Code outputs', '',
         'Generated %s by `tools/explore/verify/vaccines.py` (Vikram\'s Assistant 8, the team\'s independent verifier). '
         'A vaccine is a named failure mode plus its executable antibody; zero findings = immune. FAIL lists the exact '
         'failing items (first %d per vaccine; counts are exact). N/A = nothing of that kind in the output. '
         'INCONCLUSIVE = could not be measured here (the reason is given). The verifier edits nothing it checks.' % (now(), CAP), '']
    L += ['## Matrix', '', '| output | kinds | ' + ' | '.join('%s %s' % (v, vname(v)) for v in vids) + ' |',
          '|---|---|' + '---|' * len(vids)]
    for pth, r in results.items():
        cells = []
        for v in vids:
            x = r['res'].get(v)
            if not x:
                cells.append('-')
            elif x['status'] == 'FAIL':
                cells.append('**FAIL** %d' % len(x['findings']))
            else:
                cells.append(x['status'])
        L.append('| `%s` | %s | %s |' % (pth, ', '.join(r['kinds']) or '-', ' | '.join(cells)))
    L += ['']
    for pth, r in results.items():
        L += ['## `%s`' % pth, '', '%d files, verified %s in %ss (fingerprint %s).' % (r['files'], r['at'], r['seconds'], r['fp']), '']
        for v in vids:
            x = r['res'].get(v)
            if not x:
                continue
            L.append('### %s %s: %s' % (v, vname(v), x['status'] + (' (%d)' % len(x['findings']) if x['findings'] else '')))
            for n in x['notes'][:8]:
                L.append('- note: ' + n.replace('\n', ' '))
            for f in x['findings'][:CAP]:
                L.append('- ' + f.replace('\n', ' ').replace('|', '\\|'))
            if len(x['findings']) > CAP:
                L.append('- ... and %d more (full list in /tmp/vk/8/findings.json)' % (len(x['findings']) - CAP))
            L.append('')
    for title, body in extra_sections:
        L += ['## ' + title, '', body.rstrip(), '']
    if history:
        L += ['## Run history', ''] + ['- ' + h for h in history] + ['']
    L += ['## The vaccines (CVAA five sections)', '']
    for v in VACCINES:
        L += ['### %s %s' % (v['id'], v['name']), '', '- Disease: ' + v['disease'], '- Symptom: ' + v['symptom'],
              '- Antibody: `%s()` in vaccines.py' % v['antibody'].__name__, '- Dose: ' + v['dose'],
              '- Provenance: ' + v['provenance'], '']
    os.makedirs(os.path.dirname(path), exist_ok=True)
    io.open(path, 'w', encoding='utf-8').write('\n'.join(L))
    json.dump(results, io.open(os.path.join(os.path.dirname(path), 'findings.json'), 'w', encoding='utf-8'), indent=1)


def extra_from_files():
    """Other sections (e.g. the code review) are kept in /tmp/vk/8/sections/*.md and appended verbatim."""
    d = '/tmp/vk/8/sections'
    res = []
    if os.path.isdir(d):
        for f in sorted(os.listdir(d)):
            if f.endswith('.md'):
                t = io.open(os.path.join(d, f), encoding='utf-8').read()
                title, _, body = t.partition('\n')
                res.append((title.lstrip('# ').strip(), body))
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    for name in ('run', 'watch'):
        s = sub.add_parser(name)
        if name == 'run':
            s.add_argument('paths', nargs='*')
        else:
            s.add_argument('--minutes', type=float, default=90)
            s.add_argument('--every', type=float, default=10)
        s.add_argument('--report', default=REPORT)
        s.add_argument('--rebuild-site', default=None, help='clones folder: rebuild the site twice (slow)')
        s.add_argument('--no-mobile', action='store_true')
        s.add_argument('--only', default='')
        s.add_argument('--words', default=None)
    sub.add_parser('list')
    a = ap.parse_args(argv)
    if a.cmd == 'list':
        for v in VACCINES:
            print('%s %s\n  Disease: %s\n  Symptom: %s\n  Dose: %s\n  Provenance: %s\n' % (
                v['id'], v['name'], v['disease'], v['symptom'], v['dose'], v['provenance']))
        return 0
    os.makedirs(STATE, exist_ok=True)
    cache_p = os.path.join(STATE, 'cache.json')
    cache = json.load(open(cache_p)) if os.path.exists(cache_p) and a.cmd == 'watch' else {}
    fj = os.path.join(os.path.dirname(a.report or REPORT), 'findings.json')
    if a.cmd == 'watch' and os.path.exists(fj):
        for k, v in json.load(open(fj)).items():
            cache.setdefault(k, v)
    hist_p = os.path.join(STATE, 'history.json')
    history = json.load(open(hist_p)) if os.path.exists(hist_p) else []
    if a.cmd == 'run':
        paths = a.paths or discover()
        res = run_paths(paths, a)
        cache = json.load(open(cache_p)) if os.path.exists(cache_p) else {}
        if not a.only:
            cache.update(res)
            json.dump(cache, open(cache_p, 'w'))
        fails = sum(1 for r in res.values() for x in r['res'].values() if x['status'] == 'FAIL')
        history.append('%s run over %d outputs: %d FAIL cells' % (now(), len(res), fails))
        json.dump(history, open(hist_p, 'w'))
        if a.report:
            old = {}
            if os.path.exists(os.path.join(os.path.dirname(a.report), 'findings.json')) and a.report == REPORT:
                old = json.load(open(os.path.join(os.path.dirname(a.report), 'findings.json')))
            for k, v in res.items():  # merge per vaccine, so a partial (--only) run keeps the other results
                if k in old and a.only:
                    old[k]['res'].update(v['res'])
                    old[k]['at'] = v['at']
                else:
                    old[k] = v
            write_report(old, a.report, history, extra_from_files())
        return 1 if fails else 0
    end = time.time() + a.minutes * 60
    while True:
        paths = discover()
        res = run_paths(paths, a, cache)
        json.dump(cache, open(cache_p, 'w'))
        fails = sum(1 for r in res.values() for x in r['res'].values() if x['status'] == 'FAIL')
        res = merge_newer(res, os.path.join(os.path.dirname(a.report), 'findings.json'))
        history.append('%s watch pass over %d outputs: %d FAIL cells' % (now(), len(res), fails))
        json.dump(history, open(hist_p, 'w'))
        write_report(res, a.report, history, extra_from_files())
        if time.time() + a.every * 60 > end:
            break
        time.sleep(a.every * 60)
    return 0


if __name__ == '__main__':
    sys.exit(main())
