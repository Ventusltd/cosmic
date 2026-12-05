#!/usr/bin/env python3
r"""tools/explore/describe.py - careful one-line descriptions for Explore Code, from evidence only.

build.py gathers the evidence (title, kind, role, names, the file's own comments, README sentences, data
sources, layer and UI labels, domain nouns, what imports the file, where it is published). This module turns
that evidence into the four texts a reader sees: title, synopsis, achieves (What it achieves) and why (Why it
matters), plus where each came from. It reads no files and makes no network calls; every function is pure
and deterministic, so the same evidence always gives the same words.

Statement discipline (vedic- docs/VEDIC-LANGUAGE.md): say what the evidence shows, say less when it is thin,
and never add a fact (a proper noun, data source, number or URL) that is not in the evidence. Text that comes
from the file is cleaned, not rewritten: status notes, version stamps, hashes, dates, run instructions and
AI banners are dropped; raw identifiers are kept only as `code`.

Entry points
  describe(ev)               -> {'title', 'synopsis', 'achieves', 'why', 'provenance'}
  evidence_from_build(i, files, imported_by, metas, repo_title, titles_by_path, leaks) -> ev for build.py
  leading_comment(path, text) -> the file's raw leading comment/docstring (for build.py's capability_of)
  clean_comment(raw, ...)     -> one or two plain sentences, or ''
  readme_sentences(text)      -> complete sentences of a README (paragraph lines joined first)
  readme_match(sentences, path) -> the sentence that names the file, or ''
  config_summary(path, text)  -> a configuration file's own title/summary/purpose/description
  workflow_facts(text)        -> {'name', 'triggers', 'runs', 'publishes'} of a GitHub Actions workflow
  polish_title(title)         -> title with glued versions split, placeholders dropped, acronyms cased
  invented(output, evidence)  -> proper nouns / URLs in output that the evidence does not contain

Evidence dict for describe() (every key optional except title and kind):
  title, kind, role, repo, repo_title, path, name_words      what build.py already has per file
  comment            raw leading comment (leading_comment) or build.py's cleaned capability text
  config             config_summary() text;  workflow: workflow_facts() dict, plus optional 'run_titles' {script path: estate title}
  readme             list of README sentences, nearest folder first (readme_sentences)
  vedic              {'function', 'output', 'inputs': [...], 'word'} for a matched VEDIC meaning
  defines            defined names, in file order
  verb, objects, sources   build.py synopsis parts (f['syn_parts']); sources may be '<repo> data'
  has_map            the file draws a map (MapLibre/Leaflet evidence)
  published          public URL where the repository shows Pages evidence
  dependents         [{'title', 'kind', 'role', 'repo', 'published', 'is_map'}] files that import this one
  imports            [{'title', 'kind', 'repo'}] estate files this one imports (used for tests)
  repo_titles        {slug: title} to name '<slug> data' sources;  entry: bool;  main_only: thin entry file
  specifics          standards and method names found in the source (specifics(text))
  context            estate experiment facts for this file (attach_context): clarity, verdict, twin, set_aside,
                     community, element. Optional: load_context() reads the experiment files once (missing -> skip).

Version 2 (GENERATOR_VERSION, CHANGELOG.md): place from folder + repository name, verb-led function clauses one
name each (Big Bang R1), verified standards/methods (R4), an imperative leading comment folded into the synopsis
instead of repeated, and one status line from the experiments (clean manifest, identity, Clarity, lab communities,
periodic elements) in "why". Repository descriptor sentences are never pasted into the synopsis.
"""
import argparse
import collections
import json
import os
import posixpath
import re
import sys

GENERATOR_VERSION = 'describe-3 (2026-12-05)'  # bump with a CHANGELOG.md entry when the words change
# Folder words in the synopsis place (won on the Big Bang judge, invented 0). EXPLORE_DESCRIBE_FOLDER=0 turns it off.
FOLDER_PLACE = os.environ.get('EXPLORE_DESCRIBE_FOLDER', '1') != '0'

# ---------------------------------------------------------------- glossary
# lower-case key -> (shown form, expansion or None). Expansions are given once, on first use in a description
# set (title + synopsis + achieves + why), and never when the title already carries them.
GLOSSARY = {
    'ohl': ('OHL', 'overhead line'), 'sld': ('SLD', 'single-line diagram'),
    'bess': ('BESS', 'battery energy storage system'), 'dno': ('DNO', 'distribution network operator'),
    'tso': ('TSO', 'transmission system operator'), 'repd': ('REPD', 'Renewable Energy Planning Database'),
    'ugc': ('UGC', 'underground cable'), 'etys': ('ETYS', 'Electricity Ten Year Statement'),
    'naei': ('NAEI', 'National Atmospheric Emissions Inventory'), 'ukpn': ('UKPN', 'UK Power Networks'),
    'neso': ('NESO', 'National Energy System Operator'), 'bmrs': ('BMRS', 'Balancing Mechanism Reporting Service'),
    'ssen': ('SSEN', None), 'pv': ('PV', None), 'gb': ('GB', None), 'uk': ('UK', None), 'gis': ('GIS', None),
}
for _w in ('hv lv mv ac dc api csv json ui ci html css url gpu llm svg pdf kml osm cli http https sql xml dem dtm '
           'dsm crs utm rgb mcp cvaa iec bbc rss ckan cfd ppa ev cad bom iso dom ostn15 wgs84 osgb lccc desnz '
           'ukceh ngr xlpe ehv mpan mppt sha hs2'.split()):
    GLOSSARY.setdefault(_w, (_w.upper(), None))
for _w in ('LiDAR SatNav GridAtlas GeoJSON TopoJSON WebGL WebGPU DuckDB GitHub MapLibre Elexon JavaScript TypeScript '
           'GlobalGrid2050 OpenStreetMap PipelineNews Parquet Leaflet ChatGPT PMTiles Playwright pandapower'.split()):
    GLOSSARY[_w.lower()] = (_w, None)
UNITS = {'kv': 'kV', 'mv': 'MV', 'kva': 'kVA', 'mva': 'MVA', 'kw': 'kW', 'mw': 'MW', 'gw': 'GW', 'kwh': 'kWh',
         'mwh': 'MWh', 'gwh': 'GWh', 'twh': 'TWh', 'hz': 'Hz', 'mm2': 'mm²'}
# Words never re-cased even if they look like a glossary key in running English.
CASE_SKIP = {'ev', 'dom', 'sha', 'mv', 'ci', 'ui', 'cad', 'iso', 'bom', 'ac', 'dc', 'cli', 'gpu', 'ngr', 'http', 'https',
             'dem', 'crs', 'utm', 'iec', 'bbc', 'rss', 'cfd', 'ppa', 'mcp'}

# ---------------------------------------------------------------- phrase bank
# (article-free kind noun, map variant). Keyed by build.py's kind.
KIND_NOUN = {
    'page': 'web page', 'test': 'test', 'workflow': 'GitHub Actions workflow', 'style sheet': 'style sheet',
    'JavaScript module': 'JavaScript module', 'script': 'JavaScript file', 'TypeScript module': 'TypeScript module',
    'Python module': 'Python module', 'Python CLI': 'Python command-line tool', 'shell script': 'shell script',
    'PowerShell script': 'PowerShell script', 'batch script': 'batch script', 'configuration': 'configuration file',
    'SQL query': 'SQL query', 'component': 'UI component', 'shader': 'shader',
}
# build.py verbs -> (verb with objects, verb alone or None). None = too vague to say without objects.
VERBS = {
    'maps': ('maps', None), 'draws': ('draws', None), 'fetches': ('fetches', None), 'loads': ('reads', None),
    'calculates': ('works with', None), 'tests': ('tests', None), 'runs': ('runs', None),
    'builds and publishes': ('builds and publishes', 'builds and publishes the site'),
    'lists and searches': ('lists and searches', None),
}
TRIGGER_WORDS = {'push': 'on push', 'pull_request': 'on pull requests', 'pull_request_target': 'on pull requests',
                 'schedule': 'on a schedule', 'workflow_dispatch': 'by hand', 'workflow_run': 'after another workflow',
                 'release': 'on release', 'repository_dispatch': 'on an external trigger', 'workflow_call': 'when called'}
VERB_LEAD = {  # file names that start with a verb: stem -> third person
    'fetch': 'fetches', 'build': 'builds', 'make': 'makes', 'create': 'creates', 'generate': 'generates',
    'compile': 'compiles', 'parse': 'parses', 'load': 'loads', 'import': 'imports', 'export': 'exports',
    'convert': 'converts', 'validate': 'validates', 'verify': 'verifies', 'check': 'checks', 'compute': 'computes',
    'calculate': 'calculates', 'render': 'renders', 'draw': 'draws', 'plot': 'plots', 'update': 'updates',
    'sync': 'syncs', 'download': 'downloads', 'merge': 'merges', 'publish': 'publishes', 'deploy': 'deploys',
    'scan': 'scans', 'extract': 'extracts', 'clean': 'cleans', 'audit': 'audits',
    'derive': 'derives', 'monitor': 'monitors',
    'apply': 'applies', 'patch': 'patches', 'refresh': 'refreshes', 'rebuild': 'rebuilds',
    'repair': 'repairs', 'track': 'tracks', 'resume': 'resumes', 'promote': 'promotes', 'attest': 'attests',
    'backfill': 'backfills', 'restore': 'restores', 'split': 'splits', 'compress': 'compresses', 'sign': 'signs',
    'estimate': 'estimates', 'detect': 'detects', 'find': 'finds', 'measure': 'measures',
    'collect': 'collects', 'summarise': 'summarises', 'summarize': 'summarizes', 'prepare': 'prepares',
}

# ---------------------------------------------------------------- comment cleaning
BOX = re.compile(r'[─━═│┃┌┐└┘├┤┬┴┼╔╗╚╝║▀▄█■□▪●◆★☆✓✔✗✘→←↑↓⇒•·]{2,}|[─━═]+')
DROP_LINE = re.compile(
    r'^\W*(20\d{6,}\b|notice\s*:|(?:module|file|filename|name)\s*:\s*\S+$|spdx|copyright|\(c\)|©|all rights reserved|licen[cs]ed? (under|to)|apache|mit licen|copied unchanged|'
    r'copy of|do not (edit|modify|change)|byte-identical|everything below|auto-?generated|generated (by|with|from|on)|'
    r'eslint|@ts-|prettier|jshint|global |todo|fixme|xxx|hack\b|usage\s*:|run with|example\s*:|\$ |>>> |'
    r'(python3?|node|bash|sh|npm|npx|pip|pwsh|deno)\s+[\w./-]+|modular star family|family #|commit [0-9a-f]{6}|'
    r'owner direction|opus team|team-?\d|nl-\d{3}|neural-link|coordination\s*:|-\*-|vim:|@(param|returns?|type|'
    r'typedef|module|file|author|license|see|example|throws)\b)', re.I)
AI_BANNER = re.compile(r'\b(chatgpt|claude|codex|gemini|opus|gpt-?\d|copilot)\b.{0,40}\b(generated|wrote|written|'
                       r'authored|team|session|made|built|created)\b|\b(generated|written|authored|made|built|created)'
                       r' (by|with) (chatgpt|claude|codex|gemini|opus|gpt-?\d|copilot)', re.I)
STATUS_SENT = re.compile(r'^\W*(?:[\w\-]+\s+){0,2}(?:candidate|retired|deprecated|superseded|frozen|unreviewed|'
                         r'quarantined|example only|legacy|archived|placeholder|draft)\s*(?:[,:;—–.]|$)|^\W*(?:retired|'
                         r'deprecated|superseded|unreviewed|quarantined|legacy|archived|placeholder)\b|\b(?:not composed|'
                         r'not published|no production|do not use|work in progress|preview only|copied (?:unchanged|from)|'
                         r'generation \d{8,}|version \d|v\d+\.\d+(?:\.\d+)*:)', re.I)
STATUS_PREFIX = re.compile(r'^(?:(?:unreviewed|quarantined|research|regional|candidate|draft|legacy|deprecated|'
                           r'experimental|example only|retired|archived|preview only|[A-Z]{1,4}-\d{1,3})[\s,]*)+[:;—–-]\s*', re.I)
HASH = re.compile(r'@?\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,64}\b', re.I)
STAMP = re.compile(r'(?<!\d)20\d{6}(?:T?\d{4,6}Z?)?(?!\d)|\b20\d\d-\d\d-\d\d(?:[T ]\d\d:\d\d(?::\d\d)?Z?)?\b')
URL = re.compile(r'https?://[^\s\'"`)<>\]]+')
CODE_EXT = r'(?:mjs|cjs|js|ts|tsx|jsx|py|html?|css|sh|ps1|ya?ml|json|geojson|csv|parquet|md|sql|toml)'
FILE_PREFIX = re.compile(r'^`?[\w.\-/{}]+\.' + CODE_EXT + r'`?(?:\s*(?:[—–:]|-(?=\s)|,)|\s[^—–:`]{0,80}?\s[—–])\s*', re.I)
IDENT = re.compile(r'(?<![`\w./\-])(?:\.{0,2}/?(?:[\w.\-{}*\[\]]+/){2,}[\w.\-{}*\[\]]*|'
                   r'\.{0,2}/?[\w.\-{}*\[\]]+/(?:[\w\-{}*\[\]]+\.\w+)?(?![\w/])|'
                   r'[\w\-]+\.' + CODE_EXT + r'\b|[a-z]+[A-Z]\w*|[A-Za-z]+_\w+|\w+\(\))(?![`\w])')
SENT_SPLIT = re.compile(r'(?<=[.!?])\s+(?=[A-Z0-9`"“(\'])')
HEADING = re.compile(r'^[A-Z0-9][A-Z0-9 &/,:()\'\-–—.]{2,}$')


def _strip_markers(line):
    s = line.strip()
    s = re.sub(r'^(?:/\*+|\*+/|\*+(?=\s|$)|//+|#+(?!!)|<!--|-->|"""|\'\'\'|<#|#>|--(?=\s)|;;+|rem\s)', '', s, flags=re.I)
    s = re.sub(r'(?:\*+/|-->|"""|\'\'\'|#>)\s*$', '', s)
    s = BOX.sub(' ', s)
    return s.strip(' \t*=~_')


def _is_heading(s):
    letters = [c for c in s if c.isalpha()]
    return bool(letters) and len(s.split()) <= 9 and sum(c.isupper() for c in letters) / len(letters) > 0.8 \
        and HEADING.match(s) is not None


def _codeish(s):
    """A line that is code, a command or a column-aligned usage table, not prose."""
    return bool(re.search(r'\S {3,}\S', s) or re.match(r'^[\w.]+\s*[=(:{]\s*\S*[)};]?\s*$', s) or
                re.search(r'[{}]\s*$|[)\]\'"]\s*;\s*$|=>|\bfunction\s*\w*\s*\(|^\s*(?:import|from)\s+\S+\s+(?:import|from)\b|'
                          r'\breturn\b.*;|^\s*(?:const|let|var|def|class)\s+\w+', s) or
                (sum(c in '{}[]()=<>;|$' for c in s) > max(3, len(s) / 12)))


def _quote(m):
    w = m.group(0)
    if w.lower() in UNITS or w.lower() in GLOSSARY or re.match(r'^\d', w):
        return w
    tail = ''
    while w and w[-1] in '.,:;':
        w, tail = w[:-1], w[-1] + tail
    return '`%s`%s' % (w, tail) if w else tail


def code_quote(text):
    """Wrap raw identifiers (camelCase, snake_case, file names, paths, calls) in backticks; URLs and text
    already in backticks untouched."""
    if '`' in text:
        return ''.join(seg if seg.startswith('`') and seg.endswith('`') and len(seg) > 1 else code_quote(seg)
                       for seg in re.split(r'(`[^`]*`)', text))
    out, last = [], 0
    for m in URL.finditer(text):
        out.append(IDENT.sub(_quote, text[last:m.start()]))
        out.append(m.group(0))
        last = m.end()
    out.append(IDENT.sub(_quote, text[last:]))
    return ''.join(out)


def _sentences(text):
    return [s.strip() for s in SENT_SPLIT.split(text) if s.strip()]


def _cap_words(text, n):
    """At most n words, cut at a clause boundary when possible; ends with punctuation."""
    ws = text.split()
    if len(ws) <= n:
        return text
    head = ' '.join(ws[:n])
    for sep in ('; ', ' — ', ' – ', ': ', ', '):
        k = head.rfind(sep)
        if k >= len(head) * 0.5:
            return head[:k].rstrip(',;:—– ') + '.'
    return head.rstrip(',;:—– ') + '…'


def _finish(s):
    s = re.sub(r'\s+', ' ', s).strip(' ,;:-—–')
    s = re.sub(r'…\.+$', '…', s)
    if s and s[-1] not in '.!?…':
        s += '…' if re.search(r'\b(the|a|an|so|and|or|of|to|for|in|on|with|that|by|from|as)$', s, re.I) else '.'
    if s and s[0].islower() and not s.startswith('`'):
        s = s[0].upper() + s[1:]
    return s


def _strip_name_prefix(s, names):
    """Drop a leading 'name — ', 'name: ', 'name - ' where name is the file, its stem, or the repository."""
    s2 = FILE_PREFIX.sub('', s, count=1)
    if s2 != s:
        return s2
    for n in names:
        if not n:
            continue
        variants = {n, n.replace('_', ' '), n.replace('-', ' '), n.replace('_', '-'), n.replace('-', '_')}
        for v in sorted(variants, key=len, reverse=True):
            m = re.match(r'^`?%s`?\s*(?:[—–:]|-(?=\s))\s*' % re.escape(v), s, re.I)
            if m and len(s) - m.end() > 8:
                return s[m.end():]
    return s


def clean_comment(raw, file_name='', names=(), max_words=40, title=''):
    """Developer comment -> one or two plain sentences ('' if nothing usable remains). Sentences that only
    restate `title` are skipped, so a docstring whose first line repeats the file name yields its next line."""
    if not raw:
        return ''
    raw = re.sub(r'<[^>]{1,200}>', ' ', raw)
    paras, cur = [], []
    for line in raw.replace('\r', '').split('\n'):
        s = _strip_markers(line)
        s = re.sub(r'(?:^|[\s,;(-])(?:usage|run|run with|example|requires)\s*:\s.*$', '', s, flags=re.I).strip()
        if not s:
            if cur:
                paras.append(cur)
                cur = []
            continue
        if DROP_LINE.match(s) or AI_BANNER.search(s) or _codeish(s):
            if cur and DROP_LINE.match(s) is None and not _codeish(s):
                paras.append(cur)
                cur = []
            continue
        if _is_heading(s) or re.match(r'^[\w ]{2,30}:$', s):
            if cur:
                paras.append(cur)
                cur = []
            continue
        cur.append(s)
    if cur:
        paras.append(cur)
    stem = posixpath.basename(file_name).split('.')[0] if file_name else ''
    keep = []
    for p in paras:
        text = ''
        for s in p:
            if text and not re.search(r'[.!?:;,(\-—–]$', text) and (re.match(r'^[A-Z][a-z]+(?:s|ed)\b', s) or
                                                                  (len(text.split()) <= 5 and re.match(r'^[A-Z][a-z]', s))):
                text += '.'  # "... from energysecurity.gov.uk" / "Parses to GeoJSON": a new sentence
            text = (text + ' ' + s).strip()
        text = URL.sub(lambda m: re.sub(r'^https?://(www\.)?', '', m.group(0)).split('/')[0], text)
        text = re.sub(r'[,;]?\s*\bgeneration\s+20\d{6,}\w*(?:\s*\(UTC\))?|[,;]?\s*\bApache-2\.0\b(?:\s*\([^)]*\))?', '',
                      text, flags=re.I)
        text = code_quote(text)
        text = re.sub(r'(?::\s*|\s)(?:python3?|node|bash|npx|pwsh|deno)(?:\s+-[-\w]+)*\s+`[^`]+`[^.;]*', '', text)
        text = ''.join(seg if seg.startswith('`') else STAMP.sub('', HASH.sub('', seg))
                       for seg in re.split(r'(`[^`]*`)', text))
        text = re.sub(r'\(\s*(?:UTC)?\s*\)|\s+,', lambda m: '' if m.group(0).startswith('(') else ',', text)
        text = _strip_name_prefix(text, [file_name and posixpath.basename(file_name), stem] + list(names))
        for sent in _sentences(text):
            sent = STATUS_PREFIX.sub('', sent).strip()
            sent = re.sub(r'^(?:Tests?|Checks?)\s*:\s*', 'Tests ', sent)
            sent = re.sub(r'^(?:Step|Purpose|Summary|What|Why)\s*:\s*', '', sent)
            sent = _strip_name_prefix(sent, [stem] + list(names))
            words = re.findall(r'[A-Za-z]{2,}', sent)
            if len(words) < 3 or (STATUS_SENT.search(sent) and len(sent.split()) <= 14):
                continue
            if re.match(r'^(see|usage|example|note|todo|copyright)\b', sent, re.I):
                continue
            letters = re.sub(r'`[^`]*`|[^A-Za-z]', '', sent)
            if letters and sum(c.isupper() for c in letters) / len(letters) > 0.7 and len(sent.split()) > 3:
                continue  # SHOUTED banner sentences
            if re.search(r'\bcopyright\b|©|all rights reserved', sent, re.I):
                continue
            if len(re.findall(r':\d+', sent)) >= 3:
                continue  # line-number reference lists
            if title and _restates(sent, title + ' ' + ' '.join(names)):
                continue
            keep.append(sent)
        if keep:
            break
    if not keep:
        return ''
    out = keep[0]
    if len(out.split()) < 6 and len(keep) > 1:
        out = out.rstrip() + ('' if out.rstrip()[-1:] in '.!?' else '.') + ' ' + keep[1]
    out = _cap_words(out, max_words)
    return fix_case(_finish(out))


# ---------------------------------------------------------------- reading the file's own words
def leading_comment(path, text):
    """Raw leading comment / docstring / HTML description of a file (uncleaned; '' if none)."""
    e = path.rsplit('.', 1)[-1].lower() if '.' in path else ''
    lines = text.replace('\r', '').split('\n')[:80]
    head = '\n'.join(lines)
    if e in ('html', 'htm'):
        out = []
        for rx in (r'<meta\s+name=["\']description["\']\s+content=["\']([^"\']+)', r'<!--(.*?)-->',
                   r'<title>([^<]+)</title>'):
            m = re.search(rx, head, re.I | re.S)
            if m:
                out.append(re.sub(r'\s+[|·]\s+', '.\n\n', m.group(1).strip()))
        return '\n\n'.join(out)
    if e == 'py':
        m = re.match(r'\s*(?:#[^\n]*\n|\s*\n)*\s*[rubRUB]*("""|\'\'\')(.*?)\1', head, re.S)
        cm = []
        for l in lines[:30]:
            if l.strip().startswith('#'):
                if not l.startswith('#!') and not re.match(r'^#.*coding[:=]', l):
                    cm.append(l)
            elif l.strip() and not (not cm and re.match(r'^(import|from)\s', l)):
                break
        return '\n'.join(([m.group(2), ''] if m else []) + cm[:12])
    if e in ('ps1',):
        m = re.search(r'<#(.*?)#>', head, re.S)
        if m:
            return m.group(1)
    block = re.match(r'\s*(?:#![^\n]*\n)?(?:\s*(?:[\'"]use \w+[\'"];?|import\b[^\n]*|//[^\n]*)\n)*?\s*/\*(.*?)\*/', head, re.S)
    out, started = [], False
    for l in lines[:50]:
        s = l.strip()
        if s.startswith(('//', '#')) and not s.startswith('#!'):
            out.append(s)
            started = True
        elif started and s:
            break
        elif s and not re.match(r"""^(['"]use \w+['"];?|import\b|<!doctype|<html|---$|%YAML)""", s, re.I) and not started:
            if block is None:
                break
    parts = []
    if block:
        parts.append(block.group(1))
    if out:
        parts.append('\n'.join(out))
    return '\n\n'.join(parts)


def config_summary(path, text):
    """A configuration file's own statement: top-level description/summary/purpose/title (YAML, JSON, TOML)."""
    keys = ('description', 'summary', 'purpose', 'title', 'about')
    found = {}
    for line in text.replace('\r', '').split('\n')[:120]:
        m = re.match(r'^["\']?(%s)["\']?\s*[:=]\s*["\']?(.*?)["\']?,?\s*$' % '|'.join(keys), line, re.I)
        if m and m.group(1).lower() not in found:
            v = m.group(2).strip()
            if v in ('>', '|', '>-', '|-', ''):
                rest = text.split(line, 1)[1].split('\n')
                v = ' '.join(l.strip() for l in rest[:6] if l.startswith(('  ', '\t')) and l.strip())
            found[m.group(1).lower()] = v
    for k in ('description', 'summary', 'purpose', 'about'):
        if len(found.get(k, '').split()) >= 4:
            return found[k]
    if len(found.get('title', '').split()) >= 3:
        return found['title']
    return ''


def workflow_facts(text):
    """Name, triggers, scripts run and whether it publishes, from a GitHub Actions workflow file."""
    m = re.search(r'^name:\s*["\']?([^"\'#\n]+?)["\']?\s*$', text, re.M)
    trig = []
    on = re.search(r'^(?:on|"on"|\'on\'|true):\s*(.*?)(?=^\S)', text + '\nx', re.M | re.S)
    if on:
        body = on.group(1)
        for k in TRIGGER_WORDS:
            if re.search(r'(^|[\s\[,])%s\b' % k, body):
                trig.append(k)
    runs = []
    for r in re.findall(r'(?:python3?|node|bash|sh|pwsh|deno run)\s+(?:-\w+\s+)*([\w./-]+\.(?:py|mjs|js|cjs|sh|ps1|ts))', text):
        if r not in runs:
            runs.append(r)
    pub = bool(re.search(r'deploy-pages|upload-pages-artifact|gh-pages|peaceiris/actions-gh-pages', text))
    return {'name': m.group(1).strip() if m else '', 'triggers': trig, 'runs': runs[:4], 'publishes': pub}


def main_only(text):
    """A thin entry file: only imports and a call to main(); returns the module it runs, or ''."""
    code = [l.strip() for l in text.split('\n') if l.strip() and not l.strip().startswith(('#', '"""', "'''"))]
    if not code or len(code) > 6 or not any(re.match(r'^(?:raise SystemExit\()?main\(\)\)?$', l) or
                                             l.startswith('sys.exit(main())') for l in code):
        return ''
    for l in code:
        m = re.match(r'^from\s+([\w.]+)\s+import\s+main\b', l)
        if m:
            return m.group(1)
    return 'main'


# ---------------------------------------------------------------- READMEs
def _md_inline(t):
    t = re.sub(r'!\[[^\]]*\]\([^)]*\)', '', t)
    t = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', t)
    t = re.sub(r'(\*\*|__)(.+?)\1', r'\2', t)
    t = re.sub(r'(?<![\w*])\*(?!\s)(.+?)\*(?!\w)', r'\1', t)
    t = re.sub(r'<[^>]+>', '', t)
    return re.sub(r'\s+', ' ', t).strip()


def readme_sentences(text, cap=300):
    """Complete sentences of a README: paragraph lines joined first (so wrapped lines are not cut), list
    items kept whole, code, tables, headings, HTML and badges skipped."""
    text = re.sub(r'<!--.*?-->', '', text.replace('\r', ''), flags=re.S)
    if text.startswith('---\n'):
        end = text.find('\n---', 4)
        text = text[end + 4:] if end > 0 else text
    paras, cur, fence = [], [], False

    def flush():
        if cur:
            paras.append(' '.join(cur))
            cur.clear()
    for line in text.split('\n'):
        s = line.strip()
        if s.startswith(('```', '~~~')):
            fence = not fence
            flush()
            continue
        if fence or line.startswith(('    ', '\t')) and not cur:
            continue
        if not s or s.startswith(('#', '|', '<', '[![', '![')) or re.match(r'^[-=*_]{3,}$', s):
            flush()
            continue
        if re.match(r'^([-*+]|\d+[.)])\s+', s):
            flush()
            s = re.sub(r'^([-*+]|\d+[.)])\s+', '', s)
        cur.append(s.lstrip('> ').strip())
    flush()
    out = []
    for p in paras:
        for sent in _sentences(_md_inline(p)):
            if 5 <= len(sent.split()) <= 60 and re.search(r'[.!?:)]$|[a-z]$', sent):
                out.append(sent)
                if len(out) >= cap:
                    return out
    return out


README_REJECT = re.compile(r'^(run|use|open|install|see|click|clone|copy|then|to run|type|press|go to|visit|cd|'
                           r'validation|commands?|example|usage)\b|`[^`]*\b(node|python3?|npm|npx|bash)\b|'
                           r'\bPR #\d|\bmerged\b|\bvalidated\b|\bpassed\b|\breceipt\b|\bcommit\b|^\W*$', re.I)
README_STOP = {'index', 'main', 'app', 'page', 'script', 'module', 'utils', 'util', 'core', 'data', 'file', 'test',
               'tests', 'tools', 'tool', 'html', 'style', 'styles', 'version', 'final', 'copy', 'with', 'from', 'this',
               'that', 'browser', 'build', 'check', 'config', 'common', 'shared', 'lib', 'helpers', 'run'}


def readme_match(sentences, path):
    """The README sentence that names this file (exact file name, or its stem as a word); the clause about
    the file when a sentence names several files. '' if none: a sentence that only shares words is not used."""
    name = posixpath.basename(path)
    stem = name.split('.')[0]
    stem_words = [w for w in re.split(r'[_\-\s.]+', re.sub(r'(?<!\d)20\d{6,}', '', stem).lower())
                  if len(w) >= 4 and w not in README_STOP]
    best, best_score = '', 0
    for sent in sentences:
        if README_REJECT.search(sent):
            continue
        low = sent.lower()
        score = 0
        if re.search(r'(?<![\w-])%s(?![\w-])' % re.escape(name.lower()), low):
            score = 3
        elif len(stem) >= 5 and re.search(r'[-_]', stem) and \
                re.search(r'(?<![\w-])%s(?![\w-])' % re.escape(stem.lower()), low):
            score = 2
        elif len(stem_words) >= 3 and all(re.search(r'\b%s' % w, low) for w in stem_words):
            score = 1
        if score > best_score:
            best, best_score = sent, score
    if not best:
        return ''
    clauses = re.split(r';\s+|\.\s+', best)
    if len(clauses) > 1:
        for c in clauses:
            if name.lower() in c.lower() or stem.lower() in c.lower():
                best = c
                break
    return best


# ---------------------------------------------------------------- English helpers
def fix_case(text):
    """Domain capitalisation (kV, GB, DNO, REPD, LiDAR, SatNav, GridAtlas ...) outside code and URLs."""
    def fix(seg):
        def word(m):
            w = m.group(0)
            lo = w.lower()
            mu = re.match(r'^(\d+(?:\.\d+)?)\s?(%s)$' % '|'.join(UNITS), lo)
            if mu:
                return mu.group(1) + UNITS[mu.group(2)]
            if lo in GLOSSARY and lo not in CASE_SKIP:
                shown = GLOSSARY[lo][0]
                return shown
            return w
        return re.sub(r'\b\d+(?:\.\d+)?\s?(?:%s)\b|\b[A-Za-z][A-Za-z0-9]*\b' % '|'.join(UNITS), word, seg, flags=re.I)
    parts = re.split(r'(`[^`]*`|https?://\S+|"[^"]*"|\b[\w-]+(?:\.[\w-]+)+\b)', text)
    return ''.join(p if i % 2 else fix(p) for i, p in enumerate(parts))


def article(phrase):
    w = phrase.split()[0] if phrase.split() else ''
    if not w:
        return 'a'
    if w.isupper() and len(w) <= 5:
        return 'an' if w[0] in 'AEFHILMNORSX' else 'a'
    lo = w.lower()
    if lo.startswith(('uni', 'use', 'usa', 'one', 'eu', 'ure')):
        return 'a'
    if lo.startswith(('hour', 'honest')):
        return 'an'
    return 'an' if lo[0] in 'aeiou' else 'a'


def join_words(xs):
    xs = [x for x in xs if x]
    if not xs:
        return ''
    return xs[0] if len(xs) == 1 else ', '.join(xs[:-1]) + ' and ' + xs[-1]


def dedupe_words(text):
    """'data data' -> 'data'; 'Test for Test X' style doubles."""
    return re.sub(r'\b(\w+)(\s+\1\b)+', r'\1', text, flags=re.I)


def expand_once(text, already, protect=()):
    """Expand glossary abbreviations on first use ('DNO' -> 'distribution network operator (DNO)'), skipping any
    that `already` (the title, where the reader meets it first) contains, any earlier in this text, and any inside
    a `protect` phrase (a repository name is a name, not prose)."""
    seen = set(a for a in GLOSSARY if GLOSSARY[a][1] and re.search(r'\b%s\b' % GLOSSARY[a][0], already))
    for ph in protect:
        if ph and ph in text:
            text = text.replace(ph, '\x00%d\x00' % protect.index(ph))
    restore = lambda t: re.sub(r'\x00(\d+)\x00', lambda m: protect[int(m.group(1))], t)

    def rep(m):
        lo = m.group(0).lower()
        if lo in seen or not GLOSSARY.get(lo, (0, None))[1]:
            return m.group(0)
        seen.add(lo)
        long_ = GLOSSARY[lo][1]
        return '%s (%s)' % (long_, GLOSSARY[lo][0])
    parts = re.split(r'(`[^`]*`|https?://\S+|"[^"]*"|\([A-Z]{2,5}\))', text)
    for i, p in enumerate(parts):
        if i % 2 == 0:
            parts[i] = re.sub(r'\b(?:%s)\b' % '|'.join(GLOSSARY[k][0] for k in GLOSSARY if GLOSSARY[k][1]), rep, p)
        else:
            mm = re.match(r'^\(([A-Z]{2,5})\)$', p)
            if mm:
                seen.add(mm.group(1).lower())
    return restore(''.join(parts))


def collapse_expansions(text):
    """'Renewable Energy Planning Database (REPD) Source' -> 'REPD Source': the words before '(ABBR)' whose
    initials spell ABBR are replaced by ABBR."""
    def rep(m):
        ab = m.group(2)
        ws = m.group(1).split()
        for n in range(min(len(ws), len(ab) + 2), 0, -1):
            init = ''.join(w[0] for w in re.split(r'[\s-]+', ' '.join(ws[-n:])) if w).upper()
            if init == ab.upper():
                return ' '.join(ws[:-n] + [ab]).strip()
        return m.group(0)
    return re.sub(r'((?:[A-Za-z][\w-]*\s+){1,7}?)\(([A-Z]{2,6})\)', lambda m: rep(m) + ' ', text).replace('  ', ' ').strip()


def polish_title(title):
    """Light title repair: glued version suffixes split ('Sourcesv7' -> 'Sources v7'), template placeholders
    dropped ('{GEN} '), acronyms cased from the glossary ('Bbc Rss' -> 'BBC RSS', 'Mwh' -> 'MWh')."""
    t = re.sub(r'\{[A-Z_]+\}\s*', '', title)
    t = re.sub(r'\b([A-Za-z]{3,}?)v(\d+(?:[._]\d+)*)\b', lambda m: '%s v%s' % (m.group(1), m.group(2))
               if m.group(1).lower() not in ('dri', 'ser', 'mo') else m.group(0), t)

    def word(m):
        w = m.group(0)
        lo = w.lower()
        if lo in UNITS:
            return UNITS[lo]
        if lo in GLOSSARY and (w.istitle() or w.islower()) and lo not in ('ev', 'dom', 'iso', 'bom', 'cad', 'sha'):
            return GLOSSARY[lo][0]
        return w
    t = re.sub(r'(?<![\w(])[A-Za-z][a-z0-9]*\b', word, t)
    t = re.sub(r'(?<=\w) a$', ' A', t)
    return dedupe_words(re.sub(r'\s+', ' ', t)).strip(' —-') or title


# ---------------------------------------------------------------- evidence filters
JUNK_OBJ = {'style', 'data', 'its inputs', 'current', 'next', 'negative', 'code', 'array', 'run', 'result', 'results',
            'none', 'absent', 'seed', 'receipt', 'status', 'choice', 'output', 'input', 'value', 'values', 'item',
            'items', 'list', 'state', 'main', 'default', 'config', 'library', 'graph', 'random', 'record', 'report',
            'evidence', 'nodes', 'edges', 'keys', 'modules', 'layers', 'editions', 'universe', 'derived', 'apps',
            'automation', 'release', 'live set', 'browser registry', 'candidate', 'candidates', 'build', 'registry',
            'manifest', 'snapshot', 'proof', 'check', 'checks', 'verification', 'replacement', 'presentation',
            'homepage', 'entity types', 'scopes preflight', 'center only', 'cells result', 'coords', 'atoms', 'rb'}
DOMAIN_OBJ = re.compile(r'^(substations|overhead lines( \(OHL\))?|underground cables|cables|solar|battery storage'
                        r'( \(BESS\))?|the REPD register|interconnectors|transformers|wind|LiDAR terrain|postcodes|'
                        r'A roads|B roads|motorways|\d{2,3}kV(/\d{3}V)?)$')


def clean_objects(objects, title='', kind='', role=''):
    """Drop object phrases that are code, hashes, placeholders, generic words or the title itself."""
    out = []
    tl = title.lower()
    for o in objects or []:
        o = o.strip()
        lo = o.lower().strip('"')
        if not o or len(lo) < 3 or lo in JUNK_OBJ or HASH.search(o) or STAMP.search(o):
            continue
        if re.search(r'[%${}+<>\\|=]|\besc\(|\(|\)\s*$|^\W|\d{4,}', o.replace('(OHL)', '').replace('(BESS)', '')):
            continue
        if o.startswith('"'):
            label = o.strip('"')
            if label.lower() in tl or tl in label.lower() or not re.search(r'[a-z]', label) or len(label.split()) > 6:
                continue  # UI labels that repeat the title, are shouted, or are long sentences say little
            o = '“%s”' % label
        elif (lo in tl or (len(tl.split()) >= 2 and tl in lo)) and not DOMAIN_OBJ.match(o):
            continue
        if kind in ('test', 'workflow') and not DOMAIN_OBJ.match(o):
            continue  # fixture words in tests are not what the test covers
        if any(lo == x.lower().strip('“”') for x in out):
            continue
        out.append(o)
    return out[:4]


def clean_sources(sources, repo='', repo_titles=None):
    out = []
    for s in sources or []:
        s = s.strip()
        if not s or re.search(r'[%${}]|127\.0\.0\.1|localhost|0\.0\.0\.0|:\d+$', s):
            continue
        m = re.match(r'^([\w.\-]+) data$', s)
        if m:
            slug = m.group(1)
            if slug.lower() == (repo or '').lower():
                continue
            name = (repo_titles or {}).get(slug) or slug
            s = name + ' repository'
        if s not in out:
            out.append(s)
    return out[:3]


def _repo_list(srcs):
    """['GridAtlas repository', 'Spiders repository', 'NESO data portal'] -> 'the GridAtlas and Spiders
    repositories and NESO data portal'."""
    repos = [s[:-11] for s in srcs if s.endswith(' repository')]
    other = [s for s in srcs if not s.endswith(' repository')]
    parts = list(other)
    if repos:
        parts.append('the %s %s' % (join_words(repos), 'repository' if len(repos) == 1 else 'repositories'))
    return join_words(parts)


def _page_name(title):
    parts = [p.strip() for p in title.split(' — ')]
    name = parts[-1]
    if re.sub(r'\s*(Index )?Page$', '', name).strip().lower() in ('', 'index', 'app', 'main') and len(parts) > 1:
        name = parts[-2]
    return re.sub(r'\s*(Index )?Page$', '', name).strip() or title


# ---------------------------------------------------------------- code evidence (owner review 2026-12-05)
# When a file has no comment or README evidence its synopsis used to say only kind + repository + topic. code_facts()
# reads what the code itself computes and gives one evidence-only verb phrase. Words come only from the file's
# identifiers and strings (split camelCase / snake_case, GLOSSARY and UNITS applied) or from the fixed FORMULAS,
# DRAWING and UNIT_WORDS tables below, whose phrases name a recognised formula or call, never a fact about the world.
CODE_VERBS = dict(VERB_LEAD, calc='calculates', format='formats', sort='sorts', filter='filters', normalise='normalises',
                  normalize='normalizes', resolve='resolves', read='reads', write='writes', save='saves', show='shows',
                  toggle='toggles', search='searches', add='adds', remove='removes', snap='snaps', score='scores',
                  rank='ranks', match='matches', group='groups', count='counts', list='lists', encode='encodes',
                  decode='decodes', interpolate='interpolates', simulate='simulates', solve='solves', optimise='optimises',
                  optimize='optimizes', classify='classifies', assign='assigns', place='places', animate='animates',
                  highlight='highlights', reconcile='reconciles', resample='resamples', aggregate='aggregates',
                  rotate='rotates', scale='scales', convert='converts', to='converts to', bin='bins', clip='clips',
                  buffer='buffers', simplify='simplifies', reproject='reprojects', geocode='geocodes', size='sizes',
                  derate='derates', route='routes', trace='traces', sum='sums', mean='averages', average='averages',
                  get='gets', set='sets', hide='hides', run='runs', open='opens', close='closes', send='sends',
                  post='posts', bind='binds', attach='attaches', mount='mounts', select='selects', project='projects',
                  start='starts', stop='stops', step='steps', reset='resets', paint='paints', label='labels',
                  mark='marks', join='joins', mask='masks', query='queries', lookup='looks up', serve='serves',
                  emit='emits', append='appends', insert='inserts', delete='deletes', replace='replaces', wrap='wraps',
                  clamp='clamps', integrate='integrates', translate='translates', describe='describes',
                  explain='explains', compare='compares', diff='compares', pick='picks', fit='fits', zoom='zooms',
                  store='stores', cache='caches', print='prints', dump='dumps', strip='strips', split='splits',
                  hash='hashes', tile='tiles', judge='judges', rate='rates', is_=None, has=None, on=None, handle=None,
                  init=None, setup=None, test=None, assert_=None, expect=None, log=None)
CODE_STOP = {'data', 'value', 'values', 'it', 'all', 'one', 'item', 'items', 'list', 'obj', 'fn', 'x', 'y', 'z', 'info',
             'el', 'node', 'thing', 'stuff', 'result', 'results', 'args', 'arg', 'opts', 'options', 'state', 'cb', 'e',
             'evt', 'event', 'str', 'string', 'num', 'number', 'text', 'json', 'html', 'id', 'ids', 'key', 'keys', 'out',
             'in', 'of', 'the', 'a', 'an', 'and', 'or', 'by', 'for', 'from', 'with', 'on', 'at', 'is', 'as', 'all', 'if',
             'tmp', 'temp', 'helper', 'helpers', 'util', 'utils', 'impl', 'internal', 'safe', 'raw', 'new', 'old', 'v',
             'el', 'els', 'dom', 'ui', 'main', 'init', 'self', 'this', 'that', 'once', 'now', 'test', 'tests', 'case'}
FORMULAS = [  # (all of these regular expressions match the code, phrase); phrase verb is "calculates"
    ((r'\b(?:sin|cos)\(', r'\b(?:atan2|asin)\(', r'\b637[18](?:\.\d+)?\b|earth_?radius|r_earth'), 'great-circle distances'),
    ((r'\bhypot\(|sqrt\(\s*\(?\s*(d[\w.]*)\s*\*\s*\1\s*\+\s*(d[\w.]*)\s*\*\s*\2\b|'
      r'sqrt\(\s*\(?\s*(d[\w.]*)\s*\*\*\s*2\s*\+\s*(d[\w.]*)\s*\*\*\s*2',), 'planar distances'),
    ((r'\batan2\(', r'pi\s*/\s*180|180\s*/\s*(?:math\.)?pi|\btorad|\bradians\(|deg2rad|\btodeg|\bdegrees\('), 'angles'),
    ((r'\b[Ii](?:_\w+)?\s*\*\*\s*2\s*\*\s*[Rr]\b|\b[Ii]\s*\*\s*[Ii]\s*\*\s*[Rr]\b|pow\(\s*[Ii]\w*\s*,\s*2\s*\)\s*\*\s*[Rr]\b',),
     'resistive (I²R) losses'),
    ((r'(?:sqrt\(\s*3\s*\)|\b1\.732\d*|\bsqrt_?3)\s*\*\s*\(?\s*(?:\w+\.)?(?:kv|volt|voltage|current|amps?|i|v|vll|u)\b|'
      r'\b(?:kv|volt|voltage|current|amps?|i|v|vll|u)\s*\*\s*(?:math\.)?(?:sqrt\(\s*3\s*\)|1\.732\d*|sqrt_?3\b)',),
     'three-phase power'),
]
DRAWING = [  # (regular expression, phrase)
    (r"getcontext\(\s*['\"]2d|\b(?:ctx|context|g)\.(?:arc|lineto|fillrect|strokerect|filltext|beginpath)\(", 'draws on a canvas'),
    (r"createelementns\([^)]*svg|<svg\b|\bd3\.select", 'draws SVG graphics'),
    (r"getcontext\(\s*['\"]webgl", 'renders with WebGL'),
]
UNIT_WORDS = {'kv': 'kV', 'kva': 'kVA', 'mva': 'MVA', 'mvar': 'MVAr', 'mw': 'MW', 'kw': 'kW', 'mwh': 'MWh', 'kwh': 'kWh',
              'ohm': 'Ω', 'ohms': 'Ω', 'mm2': 'mm²', 'sqmm': 'mm²', 'degc': '°C', 'celsius': '°C'}
INPUT_ID = re.compile(r"getElementById\(\s*['\"]([\w-]+)['\"]\s*\)\.(?:value|valueAsNumber|checked)|"
                      r"querySelector\(\s*['\"]#([\w-]+)['\"]\s*\)\.(?:value|valueAsNumber|checked)|"
                      r"<(?:input|select|textarea)\b[^>]*?\b(?:id|name)\s*=\s*[\"']([\w-]+)", re.I)
WEB_KINDS = {'script', 'JavaScript module', 'TypeScript module', 'page', 'component'}  # drawing and form evidence
CODE_KINDS = {'script', 'JavaScript module', 'TypeScript module', 'Python module', 'Python CLI', 'page', 'component',
              'shell script', 'shader'}


def ident_words(name):
    """'trefoilSpacingMm2' -> ['trefoil', 'spacing', 'mm2']; snake, kebab and acronyms split; lower case."""
    n = re.sub(r'([a-z0-9])([A-Z])', r'\1 \2', name)
    n = re.sub(r'([A-Z]+)([A-Z][a-z])', r'\1 \2', n)
    return [w.lower() for w in re.split(r'[\s_\-.$]+', n) if w]


def _shown(w):
    if w in UNITS:
        return UNITS[w]
    if w in GLOSSARY and w not in CASE_SKIP:
        return GLOSSARY[w][0]
    return w


def code_facts(text, kind='', defines=(), title=''):
    """{'phrase': 'computes trefoil spacing and bend radius (`trefoilSpacing`, `bendRadius`) and draws on a canvas',
    'terms': [every identifier and word the phrase used]} or {} when the code gives nothing to say. Evidence only:
    defined names led by a CODE_VERBS verb (one clause per name in file order, at most three names, each shown as
    `code` after its plain words; consecutive names with the same verb share it; Big Bang rule R1); with none, up to two multi-word noun names as "works with ..."),
    FORMULAS (sin/cos with atan2/asin and an earth radius -> great-circle distances; hypot, or sqrt(dx*dx + dy*dy) or
    sqrt(dx**2 + dy**2) over d-named differences -> planar distances; atan2 with a degree/radian conversion -> angles;
    I**2*R -> resistive losses; sqrt(3) times a voltage or current -> three-phase power), DRAWING calls (canvas 2D,
    SVG, WebGL) and form inputs read by id (their words) in JavaScript
    family files and pages only, and units named in
    identifiers or strings (UNIT_WORDS, two mentions or more). A name whose phrase repeats the title is skipped."""
    if kind not in CODE_KINDS or not text:
        return {}
    low = text.lower()
    tl = re.sub(r'[^a-z0-9]+', ' ', polish_title(title).lower()).strip() if title else ''

    def in_title(ph):
        p = re.sub(r'[^a-z0-9]+', ' ', ph.lower()).strip()
        return bool(tl) and (p in tl or tl in p)
    terms, parts, used, seen = [], [], [], set()
    for name in defines or []:  # Big Bang R1: one verb-led clause per defined name, in file order, at most three
        if name.startswith('_') or len(name) < 5 or name in ('constructor', 'main') or name.isupper():
            continue
        ws = ident_words(name)
        if len(ws) < 2 or not CODE_VERBS.get(ws[0]):
            continue
        obj = [w for w in ws[1:] if w not in CODE_STOP and not w.isdigit() and len(w) > 1]
        if not obj or len(obj) > 3:
            continue
        phrase = ' '.join(_shown(w) for w in obj)
        verb = CODE_VERBS[ws[0]]
        if in_title(phrase) or in_title(' '.join(ws)) or (verb, phrase.lower()) in seen:
            continue
        seen.add((verb, phrase.lower()))
        same = parts and parts[-1].startswith(verb + ' ') and ' and ' not in parts[-1]
        if same:  # "computes trefoil spacing (`a`) and bend radius (`b`)": the verb is said once
            parts[-1] += ' and %s (`%s`)' % (phrase, name)
        else:
            parts.append('%s %s (`%s`)' % (verb, phrase, name))
        terms += [name, phrase]
        if len(terms) >= 6:
            break
    if not parts:  # no verb-led names: the first two multi-word noun names, as "works with ..."
        nouns = []
        for name in defines or []:
            ws = [w for w in ident_words(name) if w not in CODE_STOP and not w.isdigit() and len(w) > 1]
            if name.startswith('_') or len(ws) < 2 or len(ws) > 3 or len(ws) != len(ident_words(name)) or \
                    name.isupper() or ws[0] in CODE_VERBS or ws[0] in ('get', 'set', 'is', 'has', 'on', 'handle', 'make'):
                continue
            ph = ' '.join(_shown(w) for w in ws)
            if in_title(ph):
                continue
            if ph not in (x for x, _ in nouns):
                nouns.append((ph, name))
            if len(nouns) == 2:
                break
        if nouns:
            parts.append('works with %s' % join_words('%s (`%s`)' % (x, n) for x, n in nouns))
            terms += [n for _, n in nouns] + [x for x, _ in nouns]
    formulas = [ph for rxs, ph in FORMULAS if all(re.search(rx, text if 'I' in rx else low) for rx in rxs)]
    if formulas:
        terms += formulas
        parts.append('calculates %s' % join_words(formulas[:2]))
    web = kind in WEB_KINDS
    if web and not any(p.startswith(('draws', 'renders', 'plots')) for p in parts):
        for rx, ph in DRAWING:
            if re.search(rx, low):
                parts.append(ph)
                terms.append(ph)
                break
    ids = []
    for m in (INPUT_ID.finditer(text) if web else ()):
        i = next(x for x in m.groups() if x)
        ws = [w for w in ident_words(i) if w not in CODE_STOP and not w.isdigit() and len(w) > 1
              and w not in ('input', 'select', 'field', 'btn', 'button', 'box', 'val', 'q', 'search', 'file')]
        p = ' '.join(_shown(w) for w in ws)
        if p and p not in ids:
            ids.append(p)
            terms.append(i)
    if ids:
        parts.append('reads inputs for %s' % join_words(ids[:3]))
    if not parts:
        return {}
    phrase = join_words(parts[:4])
    units = collections.Counter()
    for w in re.findall(r'[A-Za-z][A-Za-z0-9]*', text[:200000]):
        for x in ident_words(w):
            if x in UNIT_WORDS:
                units[UNIT_WORDS[x]] += 1
    for ch, u in (('Ω', 'Ω'), ('mm²', 'mm²'), ('°C', '°C')):
        units[u] += text.count(ch)
    us = [u for u, c in units.most_common() if c >= 2][:3]
    if us:
        phrase += ' (units: %s)' % ', '.join(us)
        terms += us
    return {'phrase': phrase, 'terms': terms}


# Big Bang rule R4: standards and named methods, said only when the source itself names them.
STD_RX = re.compile(r'\b(?:IEC|IEEE|ISO|ENA)\s?\d{3,5}(?:-\d+)*\b|\bBS\s?(?:EN\s?)?\d{3,5}(?:-\d+)*\b|'
                    r'\bG(?:59|83|98|99|100)/\d\b|\bEPSG:\d{4,5}\b')
METHODS = [('haversine', 'haversine'), ('vincenty', 'Vincenty'), ('newton-raphson', 'Newton-Raphson'),
           ('newton_raphson', 'Newton-Raphson'), ('gauss-seidel', 'Gauss-Seidel'), ('pagerank', 'PageRank'),
           ('dijkstra', 'Dijkstra'), ('louvain', 'Louvain'), ('bradley-terry', 'Bradley-Terry'),
           ('douglas-peucker', 'Douglas-Peucker'), ('delaunay', 'Delaunay'), ('voronoi', 'Voronoi'),
           ('k-means', 'k-means'), ('kmeans', 'k-means'), ('monte carlo', 'Monte Carlo'), ('kalman', 'Kalman'),
           ('sha-256', 'SHA-256'), ('sha256', 'SHA-256'), ('helmert', 'Helmert'), ('ostn15', 'OSTN15'),
           ('web mercator', 'Web Mercator'), ('levenshtein', 'Levenshtein'), ('topological sort', 'topological sort'),
           ('point in polygon', 'point in polygon'), ('ray casting', 'ray casting'), ('least squares', 'least squares')]


def specifics(text):
    """Standards (IEC/IEEE/ISO/ENA/BS numbers, G99/1-style, EPSG codes) and named methods that occur in the source,
    first seen first, at most three: ['IEC 60287', 'haversine']."""
    if not text:
        return []
    out = []
    for m in STD_RX.finditer(text[:200000]):
        k = re.sub(r'\s+', ' ', m.group(0))
        if k not in out:
            out.append(k)
    low = text[:200000].lower()
    hits = sorted((m.start(), shown) for key, shown in METHODS
                  for m in [re.search(r'(?<![\w])' + re.escape(key) + r'(?![\w])', low)] if m)
    for _, shown in hits:
        if shown not in out:
            out.append(shown)
    return out[:3]


GENERIC_SYN = re.compile(r'^An? [\w\- ]+?(?: in [^.]*?)?(?:,? covering [^.]*)?\.\s*$')


def generic_synopsis(synopsis):
    """True when a synopsis says only kind + repository (+ topic nouns): 'A JavaScript file in X covering cables.'"""
    core = re.sub(r'\s*(?:Published at|Served with|Runs) .*$', '', synopsis).strip()
    return bool(GENERIC_SYN.match(core)) and ' that ' not in core and ' using data ' not in core


# ---------------------------------------------------------------- the four texts
def _synopsis(ev, title):
    kind = ev.get('kind', '')
    noun = KIND_NOUN.get(kind, (kind or 'file').lower() if kind.isupper() is False else kind)
    if kind == 'page' and ev.get('has_map'):
        noun = 'map page'
    objects = clean_objects(ev.get('objects'), title, kind, ev.get('role', ''))
    sources = clean_sources(ev.get('sources'), ev.get('repo', ''), ev.get('repo_titles'))
    verb = ev.get('verb') or ''
    role = ev.get('role', '')
    if verb == 'draws' and not (role in ('render', 'interaction') or kind in ('page', 'component')):
        verb = ''  # drawing evidence in a formula library or a test harness is not its job
    if verb == 'lists and searches' and not (role == 'interaction' or kind == 'page'):
        verb = ''
    if verb == 'calculates' and not any(DOMAIN_OBJ.match(o) for o in objects):
        verb = ''
    if verb == 'tests' and kind != 'test' and role != 'test':
        verb = ''
    if kind == 'workflow':
        objects = []
    if verb == 'draws' and objects and all(DOMAIN_OBJ.match(o) for o in objects):
        verb = ''  # domain nouns are counted words, not drawn layers: say "covering"

    repo_t = repo_name(ev)
    where = _where(ev, title, repo_t)
    s = '%s %s%s' % (article(noun).capitalize(), noun, where)
    with_v, alone = VERBS.get(verb, (verb, None)) if verb else ('', None)
    if kind == 'test':
        imps = [polish_title(i['title']) for i in ev.get('imports') or [] if i.get('title') and i['title'] != title][:2]
        if imps:
            s += ' that checks %s' % join_words(imps)
            objects = []
    cf = (ev.get('code') or {}).get('phrase', '') if not sources and kind not in ('test', 'workflow') else ''
    if objects and with_v and kind != 'test':
        s += ' that %s %s' % (with_v, join_words(objects))
    elif cf and not (kind == 'test' and ' that checks ' in s):
        s += ' that %s' % cf  # code evidence (code_facts) instead of kind + repository + topic alone
        if objects and len(cf.split()) < 14:
            s += ', covering %s' % join_words(objects)
    elif objects:
        s += ' covering %s' % join_words(objects)
    elif alone:
        s += ' that %s' % alone
    elif not sources and ev.get('_fold'):
        s += ' that %s' % ev['_fold']  # the file's own imperative first sentence, said once (not again in achieves)
    sp = [x for x in ev.get('specifics') or [] if x.lower() not in s.lower()][:2]
    if sp and kind not in ('workflow', 'configuration'):
        s += (', using %s' if (' that ' in s or ' covering ' in s) else ' that uses %s') % join_words(sp)
    if sources:
        if objects and with_v in ('fetches', 'reads'):
            s += ' from %s' % _repo_list(sources)
        elif objects:
            s += '%s and uses data from %s' % (',' if len(objects) > 1 else '', _repo_list(sources))
        else:
            s += ' using data from %s' % _repo_list(sources)
    s = _finish(s)
    extra = []
    wf = ev.get('workflow') or {}
    if wf.get('triggers'):
        extra.append('Runs %s.' % join_words([TRIGGER_WORDS[t] for t in wf['triggers']][:3]))
    url = ev.get('published', '')
    if url:
        if kind == 'page':
            extra.append('Published at %s.' % url)
        elif kind in ('style sheet', 'script', 'JavaScript module', 'TypeScript module', 'component', 'shader'):
            extra.append('Served with the page at %s.' % url)
    s = ' '.join([s] + extra)
    if len(expand_once(s, title, (repo_t,)).split()) > 30:
        cf0 = (ev.get('code') or {}).get('phrase', '')
        if cf0 and ' (units: ' in cf0:
            return _synopsis(dict(ev, code=dict(ev['code'], phrase=re.sub(r' \(units: [^)]*\)', '', cf0))), title)
        if cf0 and ' (`' in cf0:
            return _synopsis(dict(ev, code=dict(ev['code'], phrase=re.sub(r' \(`[^)]*\)', '', cf0))), title)
        if len(objects) > 1:
            return _synopsis(dict(ev, objects=objects[:-1]), title)
        if len(ev.get('sources') or []) > 1:
            return _synopsis(dict(ev, sources=(ev.get('sources') or [])[:1]), title)
        if ev.get('specifics'):
            return _synopsis(dict(ev, specifics=[]), title)
        if FOLDER_PLACE and not ev.get('_no_folder') and _folder(ev, title, repo_t):
            return _synopsis(dict(ev, _no_folder=True), title)
        if not ev.get('_no_where'):
            return _synopsis(dict(ev, _no_where=True), title)
    return s


def repo_name(ev):
    """The repository as a name: repo_title when it reads as a name, else the slug in words. A descriptor sentence
    ('GlobalGrid2050 is being built as ...') is README context, never pasted into every synopsis."""
    rt = (ev.get('repo_title') or '').strip()
    if rt and len(rt.split()) <= 7 and not re.search(r'[.!?:;]$|\b(is|are|was|does|this|that)\b', rt, re.I):
        return rt
    slug = ev.get('repo') or ''
    ws = [w for w in re.split(r'[-_\s]+', slug) if w]
    return ' '.join(w[0].upper() + w[1:] if w.islower() else w for w in ws) or rt


FOLDER_SKIP = {'src', 'lib', 'libs', 'dist', 'js', 'css', 'web', 'www', 'app', 'apps', 'workflows', 'github', 'code',
               'files', 'misc', 'tmp', 'old', 'new', 'public', 'static', 'site', 'docs', 'releases', 'release',
               'versions', 'version', 'archive', 'preview', 'build', 'out', 'mod', 'modules', 'pkg', 'main'}


def _folder(ev, title, repo_t=''):
    """The nearest folder that names something ('spider', 'solar billion'): letters only (no stamps, versions or
    hashes), not a generic container, and not already said by the title or the repository name."""
    tw = {w.lower() for w in re.findall(r'[A-Za-z]+', title + ' ' + repo_t + ' ' + (ev.get('repo') or ''))}
    for d in reversed((ev.get('path') or '').split('/')[:-1]):
        if not re.match(r'^[a-z][a-z\-_]{2,24}$', d) or d in FOLDER_SKIP:
            continue
        ws = [w for w in re.split(r'[-_]', d) if w]
        if all(w in tw for w in ws) or any(len(w) < 3 for w in ws) and len(ws) == 1:
            continue
        return ' '.join(ws)
    return ''


def _where(ev, title, repo_t):
    """' in the spider folder of Stars' / ' in the spider folder' / ' in Stars' / ''."""
    repo_ok = bool(repo_t) and repo_t.lower() not in title.lower() and not ev.get('_no_where')
    fold = '' if ev.get('_no_folder') or not FOLDER_PLACE else _folder(ev, title, repo_t)
    if fold and repo_ok:
        return ' in the %s folder of %s' % (fold, repo_t)
    if fold:
        return ' in the %s folder' % fold
    return ' in %s' % repo_t if repo_ok else ''


def _defines_phrase(defs, n=3):
    names = [d for d in (defs or []) if not d.startswith('_') and d not in ('__init__', 'main', 'constructor')
             and len(d) > 2][:n]
    if not names:
        return ''
    more = len([d for d in defs if not d.startswith('_') and d not in ('__init__', 'main', 'constructor')
                and len(d) > 2]) - len(names)
    return 'Defines %s%s.' % (join_words('`%s`' % d for d in names) if more <= 0 else
                              ', '.join('`%s`' % d for d in names), ' and %d more' % more if more > 0 else '')


def _name_says(title, kind):
    """'Fetch NESO DNO Boundaries' -> 'Its name says it fetches NESO DNO boundaries.' (verb-led names only)."""
    core = re.sub(r'\s*\(.*?\)|\s+Workflow$', '', collapse_expansions(title.split(' — ')[-1]))
    ws = core.split()
    if len(ws) < 2:
        return ''
    v = VERB_LEAD.get(ws[0].lower())
    if not v:
        return ''
    rest = ' '.join(w if (w.isupper() or re.search(r'\d|[A-Z].*[A-Z]', w)) else w.lower() for w in ws[1:])
    rest = re.sub(r'\b[vV]\s?\d+(\.\d+)*\b|\b\d+\b', '', rest).strip()
    if not re.search(r'[A-Za-z]{3,}', rest):
        return ''
    return 'Its name says it %s %s.' % (v, rest) if rest else ''


def _achieves(ev, title):
    kind = ev.get('kind', '')
    path = ev.get('path', '')
    names = [ev.get('repo_title', ''), ev.get('repo', ''), title]
    c = ev.get('comment') or ''
    folded = ev.get('_folded') or ''
    if c:
        cc = clean_comment(c, path, names, title=title)
        if folded and cc.startswith(folded):
            cc = cc[len(folded):].strip()  # its first sentence is already the synopsis
        if cc and not _restates(cc, title):
            return cc, 'comment', 'comment'
    if ev.get('config'):
        cc = clean_comment(ev['config'], path, names, title=title)
        if folded and cc.startswith(folded):
            cc = cc[len(folded):].strip()
        if cc and not _restates(cc, title):
            return cc, 'comment', 'config'
    wf = ev.get('workflow') or {}
    if wf and (wf.get('name') or wf.get('runs') or wf.get('publishes')):
        bits = []
        nm = STATUS_PREFIX.sub('', re.sub(r'\s+', ' ', STAMP.sub('', wf.get('name', ''))).strip())
        if nm and not _restates(nm, title):
            bits.append('Named “%s”' % nm)
        if wf.get('runs'):
            rt = wf.get('run_titles') or {}
            bits.append('runs %s' % join_words(('%s (`%s`)' % (rt[r], r)) if rt.get(r) else '`%s`' % r
                                               for r in wf['runs'][:3]))
        if wf.get('publishes'):
            bits.append('publishes to GitHub Pages')
        if bits:
            return _finish('; '.join(bits)), 'comment', 'workflow'
    if ev.get('main_only'):
        mod = ev['main_only']
        return ('Entry point only: it runs `main()`%s.' % (' from `%s`' % mod if mod != 'main' else '')), 'code', 'entry'
    vd = ev.get('vedic')
    if vd and vd.get('function'):
        out = str(vd.get('output') or '').replace('_', ' ').strip().rstrip('.')
        ins = [re.sub(r'^(.+?) optional$', r'optional \1', str(x).replace('_', ' ')) for x in vd.get('inputs') or []]
        s = 'Its `%s` function gives %s' % (vd['function'], out[:1].lower() + out[1:] if out else 'a result')
        if len(ins) == 2 and ins[0] == ins[1]:
            ins = ['two %ss' % ins[0]]
        if ins:
            s += ' from %s' % join_words(ins[:3])
        s = _cap_words(_finish(s), 32)
        if vd.get('word'):
            s = s.rstrip('.') + ' (VEDIC: %s).' % vd['word'].lower()
        return fix_case(s), 'code', 'vedic'
    for sent in ev.get('readme') or []:
        hit = readme_match([sent], path)
        if hit:
            cc = clean_comment(hit, path, names, max_words=36)
            if cc and not _restates(cc, title):
                return 'The README says: %s' % cc, 'readme', 'readme'
    said = _name_says(title, kind)
    d = _defines_phrase(ev.get('defines')) if kind not in ('workflow', 'configuration', 'style sheet') else ''
    out = ' '.join(x for x in (said, d) if x)
    return out, 'name', 'name' if out else 'none'


def _restates(text, title):
    """True when text says no more than the title (same content words)."""
    tw = {w.lower() for w in re.findall(r'[A-Za-z0-9]+', title)} | {'the', 'a', 'an', 'for', 'of', 'and', 'page',
                                                                    'script', 'module', 'workflow', 'file', 'tool'}
    xw = [w.lower() for w in re.findall(r'[A-Za-z0-9]+', text)]
    return bool(xw) and sum(w not in tw for w in xw) < 2


def _why(ev, title):
    kind = ev.get('kind', '')
    deps = [dict(d, title=polish_title(d['title'])) for d in ev.get('dependents') or [] if d.get('title')]
    repo = ev.get('repo', '')
    if not deps:
        if kind == 'test':
            imps = [polish_title(i['title']) for i in ev.get('imports') or [] if i.get('title')]
            if imps:
                return 'Guards the behaviour of %s.' % join_words(imps[:3]), 'imports'
        return '', ''
    tests = [d for d in deps if d.get('kind') == 'test' or d.get('role') == 'test']
    pages = [d for d in deps if d.get('kind') == 'page' and d not in tests]
    # a dependent that runs this file (workflow run, script call) is said so, not "imported by"
    runners = [d for d in deps if d not in tests and d not in pages and d.get('edge') in ('workflow-run', 'script-call')]
    others = [d for d in deps if d not in tests and d not in pages and d not in runners]
    sents = []
    if pages:
        p = pages[0]
        name = _page_name(p['title'])
        same = name.lower() == _page_name(title).lower()
        label = 'the page of the same name' if same else 'the %s %s' % (name, 'map page' if p.get('is_map') else 'page')
        if p.get('repo') and p['repo'] != repo:
            label += ' in %s' % (ev.get('repo_titles') or {}).get(p['repo'], p['repo'])
        objs = [o for o in clean_objects(ev.get('objects'), title) if DOMAIN_OBJ.match(o)][:2]
        if p.get('is_map') and objs:
            s = 'Feeds %s (%s)' % (label, join_words(objs))
        else:
            s = 'Loaded by %s' % label
        if p.get('published'):
            s += ' at %s' % p['published']
        if len(pages) > 1:
            s += ' and %d other page%s' % (len(pages) - 1, '' if len(pages) == 2 else 's')
        sents.append(s + '.')
    if others:
        names = []
        for d in others:
            t = d['title'] if d['title'] != title else 'a file of the same name'
            if t not in names:
                names.append(t)
        lead = 'Also imported by' if pages else 'Imported by'
        if len(others) <= 3:
            s = '%s %s' % (lead, join_words(names[:3]))
        else:
            s = '%s %d files, including %s' % (lead, len(others), join_words(names[:3]))
        xr = sorted({d['repo'] for d in others if d.get('repo') and d['repo'] != repo})
        if xr:
            rt = ev.get('repo_titles') or {}
            s += ', from %s' % join_words([rt.get(r, r) for r in xr[:3]] + (['others'] if len(xr) > 3 else []))
        sents.append(s + '.')
    if runners:
        rn = list(dict.fromkeys(d['title'] for d in runners))
        sents.append('Run by %s.' % (join_words(rn) if len(rn) <= 3 else '%d workflows and scripts, including %s'
                                     % (len(rn), join_words(rn[:3]))))
    if tests:
        tn = [d['title'] for d in tests]
        sents.append('Checked by %s.' % (tn[0] if len(tn) == 1 else '%d tests, including %s' % (len(tn), tn[0])))
    return ' '.join(sents), 'dependents'


def describe(ev):
    """Evidence -> {'title', 'synopsis', 'achieves', 'why', 'provenance'}. Pure and deterministic."""
    title = polish_title(ev.get('title') or '')
    clause, first = _imperative(ev, title)
    syn = _synopsis(dict(ev, _fold=clause) if clause else ev, title)
    folded = bool(clause) and (' that %s' % clause) in syn
    ach, prov, detail = _achieves(dict(ev, _folded=first) if folded else ev, title)
    why, why_src = _why(ev, title)
    status = _status(ev, title)
    if status and status not in why:
        why = (why + ' ' + status).strip()
        why_src = (why_src + '+context') if why_src else 'context'
    prot = tuple(p for p in (ev.get('repo_title'),) if p)
    syn = fix_case(dedupe_words(expand_once(syn, title, prot)))
    ach = fix_case(dedupe_words(expand_once(ach, title + ' ' + syn, prot))) if ach else ''
    why = fix_case(dedupe_words(why))
    if ach and syn and ach.rstrip('.').lower() == syn.rstrip('.').lower():
        ach = ''
    syn2, ach2 = _bigbang(ev, title, syn, ach)
    from_code = (syn2, ach2) != (syn, ach)
    syn, ach = syn2, ach2
    syn_prov = [k for k in ('verb', 'objects', 'sources', 'published', 'workflow', 'code', 'specifics') if ev.get(k)]
    if prov == 'name' and not syn_prov and not folded and not from_code:
        note = NAME_ONLY  # LAWS K1: a description with no key behind it says it is a candidate (shown beside achieves)
    else:
        note = ''
    return {'title': title, 'synopsis': syn, 'achieves': ach, 'why': why, 'note': note,
            'provenance': {'achieves': prov, 'achieves_detail': detail, 'why': why_src,
                           'synopsis': [k for k in ('verb', 'objects', 'sources', 'published', 'workflow', 'code',
                                                    'specifics') if ev.get(k)] + (['comment'] if folded else []),
                           'bigbang': from_code, 'candidate': bool(note),
                           'version': GENERATOR_VERSION}}



def _status(ev, title):
    """One sentence from the estate experiments (ev['context'], see attach_context), or ''."""
    c = ev.get('context') or {}
    if not c:
        return ''
    tw = c.get('twin') or {}
    tname = tw.get('title') or ('`%s`' % tw['path'] if tw.get('path') else '')
    if tname and tw.get('repo') and tw['repo'] != ev.get('repo'):
        tname += ' in %s' % repo_name({'repo': tw['repo']})
    sa = c.get('set_aside')
    if sa == 'noise-generated':
        return 'Written by a tool, so the cleaned view sets it aside.'
    if sa == 'near-copy-of' or c.get('verdict') == 'near-copy-of':
        if tname:
            return 'A near copy of %s%s.' % (tname, '; the cleaned view keeps that one' if sa else '')
        return 'A near copy of another file.' if not sa else 'A near copy of another file; the cleaned view sets it aside.'
    if sa == 'unit-duplicate-of':
        return 'All of its code also lives in other files, so the cleaned view sets it aside.'
    if c.get('clarity') == 'unreached' and not ev.get('dependents') and not ev.get('entry'):
        return 'No entry point reaches it.'
    if c.get('verdict') == 'family-shared' and tname and (tw.get('shared') or 0) >= 3:
        return 'Shares %d functions with %s.' % (tw['shared'], tname)
    return ''

FOLD_VERBS = dict(VERB_LEAD, register='registers', read='reads', write='writes', show='shows', serve='serves',
                  turn='turns', keep='keeps', give='gives', draw='draws', run='runs', wire='wires', hold='holds',
                  record='records', store='stores', send='sends', map='maps', sort='sorts', filter='filters',
                  normalise='normalises', resolve='resolves', compare='compares', rank='ranks', score='scores',
                  list='lists', emit='emits', write_='writes', convert='converts', copy='copies', mirror='mirrors',
                  guard='guards', prove='proves', replay='replays', serialise='serialises', index='indexes')


# ---------------------------------------------------------------- describe-3: distilled Big Bang rules
# Adopted one rule at a time from bigbang/describe_bigbang.py (DISTILLED.md), each kept only when the Big Bang judge
# (bigbang/judge.py) shows a win with invented() == 0; scores in CHANGELOG.md. EXPLORE_DESCRIBE_BIGBANG=0 turns them off.
NAME_ONLY = 'Described from its file name only (a candidate, not yet checked against the code).'  # LAWS K1 template
BIGBANG = os.environ.get('EXPLORE_DESCRIBE_BIGBANG', '1') != '0'
BB_VERBS = dict(FOLD_VERBS, get='gets', save='saves', hide='hides', add='adds', remove='removes', set='sets',
                format='formats', normalize='normalizes', group='groups', count='counts', solve='solves',
                simulate='simulates', select='selects', open='opens', close='closes', post='posts', bind='binds',
                attach='attaches', toggle='toggles', make='makes', search='searches', match='matches', snap='snaps',
                zoom='zooms', fit='fits', pick='picks', place='places', route='routes', size='sizes', rate='rates',
                classify='classifies', encode='encodes', decode='decodes', hash='hashes', append='appends',
                insert='inserts', delete='deletes', replace='replaces', wrap='wraps', clamp='clamps',
                interpolate='interpolates', integrate='integrates', aggregate='aggregates', summarise='summarises',
                translate='translates', describe='describes', explain='explains', reset='resets', start='starts',
                stop='stops', animate='animates', paint='paints', highlight='highlights', label='labels',
                mark='marks', join='joins', split='splits', reproject='reprojects', query='queries',
                lookup='looks up', dump='dumps', cache='caches')
for _k in ('handle', 'on', 'is', 'has', 'to', 'init', 'setup', 'test', 'assert', 'expect', 'log', 'write_'):
    BB_VERBS.pop(_k, None)
BB_HELPERS = BIGBANG
BB_UNITS = BIGBANG
BB_IO = BIGBANG
BB_STOP = {'the', 'a', 'an', 'of', 'to', 'for', 'and', 'or', 'by', 'from', 'with', 'in', 'on', 'at', 'it', 'all',
           'data', 'value', 'values', 'item', 'items', 'obj', 'fn', 'cb', 'el', 'tmp', 'impl', 'helper', 'async'}


def bb_verb_clause(name):
    """R1: a verb-led defined name in its own words: 'computeRating' -> 'computes rating (`computeRating`)'."""
    ws = ident_words(name)
    if len(ws) < 2 or name.startswith('_') or name.isupper():
        return ''
    v = BB_VERBS.get(ws[0])
    obj = [w for w in ws[1:] if w not in BB_STOP and not w.isdigit() and len(w) > 1]
    if not v or not obj or len(obj) > 4:
        return ''
    return '%s %s (`%s`)' % (v, ' '.join(_shown(w) for w in obj), name)


def bb_function_clauses(defines, title='', n=3):
    """R1: up to n verb-led clauses for public defined names, in file order, de-duplicated by phrase."""
    out, seen, tl = [], set(), title.lower()
    for d in defines or []:
        if d.startswith('test') or d in ('main', 'constructor') or len(d) < 3:
            continue
        c = bb_verb_clause(d)
        ph = c.split(' (`')[0]
        if not c or ph in seen or ph.split(' ', 1)[-1] == tl:
            continue
        seen.add(ph)
        out.append(c)
        if len(out) == n:
            break
    return out


def bb_helper_clause(name):
    """R1b: a defined name that is not verb-led, said by its own words: 'segDist' -> 'the seg dist helper (`segDist`)'."""
    ws = ident_words(name)
    if name.startswith('_') or not ws or len(ws) > 4 or name.isupper() or len(name) < 3:
        return ''
    words = ' '.join(_shown(w) for w in ws)
    if name[:1].isupper():
        return 'the %s class (`%s`)' % (words, name)
    return 'the %s %s (`%s`)' % (words, 'step' if len(ws) == 1 else 'helper', name)


BB_UNIT_NUM = re.compile(r'(?<![\w.,])(\d+(?:\.\d+)?)\s?(kV|kVA|MVA|MW|GW|kW|MWh|GWh|kWh|kA|Hz)\b')
BB_READS = [re.compile(r"fetch\(\s*[`'\"]([\w./\-]+\.(?:json|geojson|csv|parquet|txt|pmtiles|topojson|xml))[`'\"]"),
            re.compile(r"read(?:File|FileSync|_text|_csv|_json|_parquet)?\w*\(\s*[^,)]*?['\"`]([\w./\-]+\.(?:json|"
                       r"geojson|csv|parquet|txt|tsv|ya?ml))['\"`]"),
            re.compile(r"open\(\s*[^,)]*?['\"]([\w./\-]+\.(?:json|geojson|csv|txt|tsv|ya?ml))['\"]\s*\)")]
BB_WRITES = [re.compile(r"write(?:File|FileSync|_text)?\w*\(\s*[^,)]*?['\"`]([\w./\-]+\.(?:json|geojson|csv|html|md|"
                        r"txt|parquet|svg|png))['\"`]"),
             re.compile(r"open\(\s*[^,)]*?['\"]([\w./\-]+\.(?:json|geojson|csv|html|md|txt|svg))['\"]\s*,\s*['\"][wa]")]
BB_FLAGS = re.compile(r"add_argument\(\s*['\"](--[\w\-]+)")
BB_EVENTS = re.compile(r"addEventListener\(\s*['\"](\w+)")


def bb_source_facts(text, kind=''):
    """Literal source facts for the Big Bang rules (R4b ratings with their numbers, R7 files read and written,
    flags and events), from source patterns only. build.py's evidence_from_build adds them to the evidence."""
    head = (text or '')[:200000]
    out = {}
    c = collections.Counter('%s %s' % m.groups() for m in BB_UNIT_NUM.finditer(head))
    units = [k for k, _ in sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))][:3]
    if units:
        out['bb_units'] = units

    def first(rxs, n):
        got = []
        for rx in rxs:
            for m in rx.finditer(head):
                v = m.group(1)
                if v not in got and '${' not in v:
                    got.append(v)
        return got[:n]
    io = {'reads': first(BB_READS, 2), 'writes': first(BB_WRITES, 2), 'flags': first([BB_FLAGS], 3),
          'events': first([BB_EVENTS], 3) if kind in WEB_KINDS else []}
    io = {k: v for k, v in io.items() if v}
    if io:
        out['bb_io'] = io
    return out


def _bigbang(ev, title, syn, ach):
    """Apply the adopted Big Bang rules to describe-2's synopsis and achieves. Every added sentence must pass
    invented() against the evidence, or it is dropped."""
    if not BIGBANG or ev.get('kind') in ('workflow', 'configuration'):
        return syn, ach
    evt = evidence_text(ev)
    low = (syn + ' ' + ach).lower()
    cl = [c for c in bb_function_clauses(ev.get('defines'), title) if '`%s`' % c.split('`')[1] not in low]
    s = 'It %s.' % join_words(cl) if cl else ''
    if BB_HELPERS and len(cl) < 2:  # R1b: when verbs are scarce, name the main helpers by their own words
        used = {c.split('`')[1] for c in cl}
        hl = []
        for d in ev.get('defines') or []:
            if d in used or d.startswith('test') or d in ('main', 'constructor') or '`%s`' % d in low:
                continue
            h = '' if bb_verb_clause(d) else bb_helper_clause(d)
            if h and h not in hl:
                hl.append(h)
            if len(hl) + len(cl) >= 3:
                break
        if hl:
            s = ('It %s and is built from %s.' % (join_words(cl), join_words(hl)) if cl
                 else 'It is built from %s.' % join_words(hl))
    if s:
        test = re.sub(r'`[^`]*`', '', s)
        if not invented(test, evt):
            if len(syn.split()) + len(s.split()) <= 30:  # synopsis cap (test_describe)
                syn = (syn.rstrip() + ' ' + s).strip()
            else:
                ach = (s + ' ' + ach).strip()
    more = []
    units = [u for u in ev.get('bb_units') or [] if u.lower() not in (syn + ' ' + ach).lower()]
    if BB_UNITS and units:  # R4b: ratings exactly as the source writes them
        more.append('Its code works with %s.' % join_words(units))
    io = ev.get('bb_io') or {}
    if BB_IO and io:  # R7: what it reads, writes, accepts and responds to, from literal source patterns
        low = (syn + ' ' + ach).lower()
        acts = []
        if io.get('reads') and io['reads'][0].lower() not in low:
            acts.append('reads `%s`' % io['reads'][0])
        if io.get('writes') and io['writes'][0].lower() not in low:
            acts.append('writes `%s`' % io['writes'][0])
        if acts:
            more.append('It %s.' % join_words(acts))
        fl = [f for f in io.get('flags') or [] if f.lower() not in low]
        if fl:
            more.append('It accepts %s.' % join_words('`%s`' % f for f in fl))
        if io.get('events'):
            more.append('It responds to %s events.' % join_words(io['events']))
    for m in more:
        if not invented(re.sub(r'`[^`]*`', '', m), evt):
            ach = (ach.rstrip() + ' ' + m).strip()
    return syn, ach


def _imperative(ev, title):
    """(clause, first sentence) when the file's own cleaned comment opens with an imperative ('Register the graphs
    this repository publishes ...'): the synopsis says it once in the third person ('that registers the graphs ...')
    and achieves moves on to the next sentence. ('', '') otherwise."""
    names = [ev.get('repo_title', ''), ev.get('repo', ''), title]
    raw = ev.get('comment') or ev.get('config') or ''
    if not raw or ev.get('kind') in ('workflow', 'test'):
        return '', ''
    cc = clean_comment(raw, ev.get('path', ''), names, title=title)
    ss = _sentences(cc)
    if not ss:
        return '', ''
    first = ss[0]
    ws = first.rstrip('.!?…').split()
    if not (4 <= len(ws) <= 22) or first.endswith('…') or not re.match(r'^[A-Z][a-z]+$', ws[0]):
        return '', ''
    v = FOLD_VERBS.get(ws[0].lower())
    if not v or (len(ws) > 1 and ws[1].lower() in ('is', 'are', 'was', 'of', 'for', 'and', 'or', 'by')):
        return '', ''
    return '%s %s' % (v, ' '.join(ws[1:])), first


# ---------------------------------------------------------------- build.py adapter
MAP_EVIDENCE = re.compile(r'maplibregl\.|\bL\.map\(|addLayer\(|new\s+ol\.Map|mapboxgl\.|leaflet', re.I)


def evidence_from_build(i, files, imported_by, metas, repo_title, titles_by_path=None, leaks=lambda s: 0):
    """Evidence dict for build.py's files[i]. Call after synopsis_of() has run for every file (it sets
    f['syn_parts'] and f['published'], which this reads for the file and for its dependents).
    repo_title: build.py's repo_title function; titles_by_path: {(repo, path): title}; leaks: Kuiper's
    non-public check, applied to every name and sentence taken from the file or its READMEs."""
    f = files[i]
    text = f.get('text') or '\n'.join(f.get('lines') or [])
    meta = metas.get(f['repo'], {})
    verb, objects, sources = (f.get('syn_parts') or ('', [], []))
    rs, d = [], posixpath.dirname(f['path'])
    while True:
        rs.extend(x for x in meta.get('readme_sentences', {}).get(d, []) if not leaks(x))
        if not d:
            break
        d = posixpath.dirname(d)
    comment = leading_comment(f['path'], text)
    ev = {'title': f['title'], 'kind': f['kind'], 'role': f.get('role', ''), 'repo': f['repo'], 'path': f['path'],
          'repo_title': repo_title(f['repo']), 'comment': '' if leaks(comment) else comment, 'readme': rs,
          'defines': [n for n, k, _ in f.get('defs') or [] if k != 'workflow' and not leaks(n)],
          'verb': verb, 'objects': list(objects), 'sources': list(sources), 'published': f.get('published', ''),
          'has_map': f['kind'] == 'page' and bool(MAP_EVIDENCE.search(text)), 'entry': f.get('entry')}
    cf = code_facts(text, f['kind'], ev['defines'], f['title'])
    if cf and not any(leaks(t) for t in cf['terms']):
        ev['code'] = cf
    sp = [x for x in specifics(text) if not leaks(x)]
    if sp:
        ev['specifics'] = sp
    if f['kind'] == 'configuration' or f['path'].endswith(('.json', '.toml')):
        ev['config'] = config_summary(f['path'], text)
    if f['kind'] == 'workflow' or (f['kind'] == 'configuration' and re.search(r'^jobs:', text, re.M)):
        wf = workflow_facts(text)
        tb = titles_by_path or {}
        wf['run_titles'] = {r: tb[(f['repo'], r.lstrip('./'))] for r in wf['runs'] if (f['repo'], r.lstrip('./')) in tb}
        ev['workflow'] = wf
    if f['path'].endswith('.py'):
        ev['main_only'] = main_only(text)
    for k, v in bb_source_facts(text, f['kind']).items():  # describe-3 R4b/R7 literal source facts
        if not leaks(json.dumps(v)):
            ev[k] = v
    if f.get('vedic'):
        e = f['vedic'][0]
        ev['vedic'] = {'function': (e.get('translation_ref') or '').split(':')[-1].strip(), 'output': e.get('output'),
                       'inputs': list(e.get('inputs') or []), 'word': e.get('word', '')}
    deps = []
    for j in imported_by.get(i, []):
        h = files[j]
        lk = dict(zip(h.get('links') or [], h.get('link_kinds') or []))  # build.py edge kind of j -> i, if known
        deps.append({'title': h['title'], 'kind': h['kind'], 'role': h.get('role', ''), 'repo': h['repo'],
                     'edge': lk.get(i, ''),
                     'published': h.get('published', ''), 'is_map': h['kind'] == 'page' and
                     bool(MAP_EVIDENCE.search(h.get('text') or ''))})
    ev['dependents'] = deps
    ev['imports'] = [{'title': files[j]['title'], 'kind': files[j]['kind'], 'repo': files[j]['repo']}
                     for j in f.get('links') or [] if isinstance(j, int)]
    ev['repo_titles'] = {r: repo_title(r) for r in {f['repo']} | {x['repo'] for x in deps}}
    return ev


# ---------------------------------------------------------------- never-invent check
STOCK = set('''A An The It Its In On By Also Imported Loaded Feeds Checked Guards Defines Runs Published Served
Named Entry Python JavaScript TypeScript GitHub Actions PowerShell SQL UI README VEDIC Pages Its Is Of Name Says
Using Data From Covering That Checks Works With And Other Including Test Tests Map Page Web Configuration
Style Sheet Shell Batch Shader Component Module Tool'''.split())


def invented(output, evidence_text):
    """Capitalised words, acronyms, numbers with units and URLs in `output` that do not appear anywhere in the
    evidence text (case-insensitive) and are not stock phrase-bank or glossary words."""
    hay = evidence_text.lower()
    gloss = {v[1].lower() for v in GLOSSARY.values() if v[1]}
    bad = []
    for u in URL.findall(output):
        if u.rstrip('.,;)').lower() not in hay:
            bad.append(u)
    text = URL.sub(' ', output)
    for w in re.findall(r'`[^`]+`|\b[A-Z][\w\-]*[A-Za-z0-9]|\b\d+(?:\.\d+)?\s?(?:kV|MW|GW|MWh|km)\b', text):
        k = w.strip('`').lower()
        if w.strip('`') in STOCK or any(k in g.split() for g in gloss):
            continue
        if k not in hay and k.replace('-', ' ') not in hay and k.replace(' ', '') not in hay.replace(' ', ''):
            bad.append(w)
    return bad


# ---------------------------------------------------------------- evaluation over build_graph.json
SYN_RX = re.compile(r'^(?P<label>.*?) for (?P<subject>.*?)(?: that (?P<verb>builds and publishes|lists and searches|'
                    r'\w+)(?: (?P<obj>.*?))?|, covering (?P<cov>.*?))?(?: from (?P<src>.*?))?\.(?: Part of |$|…)', re.S)


def _split_list(s):
    if not s:
        return []
    out, buf, q = [], '', False
    for tok in re.split(r'(, | and |")', s):
        if tok == '"':
            q = not q
            buf += tok
        elif tok in (', ', ' and ') and not q:
            out.append(buf.strip())
            buf = ''
        else:
            buf += tok
    if buf.strip():
        out.append(buf.strip())
    return [o for o in out if o]


def parse_synopsis(s, title=''):
    """Recover build.py's synopsis parts (verb, objects, sources, published, repo title) from its text."""
    for subj in sorted({title, title.split(' — ')[0], title.split(' — ')[-1]} - {''}, key=len, reverse=True):
        k = s.find(' for %s' % subj)
        if 0 < k < 30:
            s = s[:k] + ' for X' + s[k + 5 + len(subj):]
            break
    m = SYN_RX.match(s)
    d = {'verb': '', 'objects': [], 'sources': [], 'published': '', 'repo_title': ''}
    if m:
        d['verb'] = m.group('verb') or ''
        if d['verb'] in ('fetches', 'loads', 'calculates', 'tests', 'runs', 'draws', 'maps') and not m.group('obj'):
            pass
        d['objects'] = _split_list(m.group('obj') or m.group('cov') or '')
        if s.rstrip().endswith('…') and not m.group('src') and d['objects']:
            d['objects'] = d['objects'][:-1]  # build.py trimmed this synopsis mid-list
        d['objects'] = [o for o in d['objects'] if o not in ('data', 'its inputs')]
        d['sources'] = _split_list(m.group('src') or '')
        d['has_map'] = m.group('label') == 'Map page'
    p = re.search(r'published at (https?://\S+?)(?:;|\.(?:\s|$)|\s)', s + ' ')
    if p:
        d['published'] = p.group(1)
    r = re.search(r'Part of (.+?)(?:;|\.(?:\s|$))', s)
    if r:
        d['repo_title'] = r.group(1)
    return d


VEDIC_RX = re.compile(r'Contains (\w+), which produces (.*?) from (.*?) \(VEDIC meaning (.*?), ', re.S)


def _readme_chain(src, repo, path, cache):
    d = posixpath.dirname(path)
    out = []
    while True:
        key = (repo, d)
        if key not in cache:
            cache[key] = []
            base = os.path.join(src, repo, d)
            try:
                for n in sorted(os.listdir(base)):
                    if re.match(r'^readme(\.(md|markdown|txt))?$', n, re.I):
                        with open(os.path.join(base, n), errors='replace') as fh:
                            cache[key] = readme_sentences(fh.read())
                        break
            except OSError:
                pass
        out.extend(cache[key])
        if not d:
            break
        d = posixpath.dirname(d)
    return out


def evidence_from_graph(g, i, src, cache, repo_titles):
    """Evidence for file i of build_graph.json, reading its source and READMEs from the clones."""
    F = g['files']
    f = F[i]
    syn = parse_synopsis(f['synopsis'], f['title'])
    try:
        with open(os.path.join(src, f['repo'], f['path']), errors='replace') as fh:
            text = fh.read(400000)
    except OSError:
        text = ''
    ev = dict(title=f['title'], kind=f['kind'], role=f['role'], repo=f['repo'], path=f['path'],
              name_words=f.get('name_words', []), defines=f.get('defines', []), verb=syn['verb'],
              objects=syn['objects'], sources=syn['sources'], has_map=syn.get('has_map', False),
              published=syn['published'], repo_title=repo_titles.get(f['repo'], f['repo']), repo_titles=repo_titles,
              entry=f.get('entry'))
    ev['comment'] = leading_comment(f['path'], text)
    cf = code_facts(text, f['kind'], f.get('defines', []), f['title'])
    if cf:
        ev['code'] = cf
    if specifics(text):
        ev['specifics'] = specifics(text)
    if f['kind'] == 'configuration' or f['path'].endswith(('.json', '.toml')):
        ev['config'] = config_summary(f['path'], text)
    if f['kind'] == 'workflow' or (f['kind'] == 'configuration' and re.search(r'^jobs:', text, re.M)):
        ev['workflow'] = workflow_facts(text)
        if '_bypath' not in cache:
            cache['_bypath'] = {(h['repo'], h['path']): h['title'] for h in F}
        ev['workflow']['run_titles'] = {r: cache['_bypath'][(f['repo'], r.lstrip('./'))]
                                        for r in ev['workflow']['runs'] if (f['repo'], r.lstrip('./')) in cache['_bypath']}
    if f['path'].endswith('.py'):
        ev['main_only'] = main_only(text)
    if f['achieves_provenance'] == 'code':
        m = VEDIC_RX.search(f['achieves'])
        if m:
            ev['vedic'] = {'function': m.group(1), 'output': m.group(2), 'inputs': _split_list(m.group(3)),
                           'word': m.group(4)}
    ev['readme'] = _readme_chain(src, f['repo'], f['path'], cache)
    deps = []
    for j in f.get('dependents', []):
        h = F[j]
        hs = parse_synopsis(h['synopsis'], h['title'])
        deps.append({'title': h['title'], 'kind': h['kind'], 'role': h['role'], 'repo': h['repo'],
                     'published': hs['published'], 'is_map': hs.get('has_map', False)})
    ev['dependents'] = deps
    ev['imports'] = [{'title': F[j]['title'], 'kind': F[j]['kind'], 'repo': F[j]['repo']} for j in f.get('imports', [])]
    ev['_text'] = text
    return ev


def evidence_text(ev):
    """Everything describe() may draw words from, as one string (for the never-invent check)."""
    parts = [ev.get('title', ''), polish_title(ev.get('title', '')), ev.get('kind', ''), ev.get('role', ''),
             ev.get('repo', ''), ev.get('repo_title', ''), ev.get('path', ''), ' '.join(ev.get('name_words') or []),
             ev.get('comment', ''), ev.get('config', ''), ' '.join(ev.get('readme') or []),
             ' '.join(ev.get('defines') or []), ev.get('verb', ''), ' '.join(ev.get('objects') or []),
             ' '.join(ev.get('sources') or []), ev.get('published', ''),
             (ev.get('main_only') or '') + (' main()' if ev.get('main_only') else ''),
             json.dumps(ev.get('workflow') or {}), json.dumps(ev.get('vedic') or {}),
             ' '.join(d.get('title', '') + ' ' + (d.get('published') or '') + ' ' + d.get('repo', '')
                      for d in ev.get('dependents') or []),
             ' '.join(d.get('title', '') for d in ev.get('imports') or []),
             ' '.join('%s %s' % kv for kv in (ev.get('repo_titles') or {}).items()),
             ' '.join((ev.get('code') or {}).get('terms') or []), ' '.join(ev.get('specifics') or []),
             ' '.join(ev.get('bb_units') or []), json.dumps(ev.get('bb_io') or {}),
             json.dumps(ev.get('context') or {}, ensure_ascii=False)]
    return '\n'.join(str(p) for p in parts)


# Problem detectors: the same mechanical rules applied before and after (see DESCRIBE-REVIEW.md).
def flags(title, synopsis, achieves, why, kind=''):
    out = set()
    syn_core = re.sub(r'\s*Part of .*$', '', synopsis)
    tw = {w.lower() for w in re.findall(r'[A-Za-z0-9]+', title)}
    stock = {'the', 'a', 'an', 'for', 'of', 'and', 'in', 'that', 'page', 'script', 'module', 'workflow', 'file',
             'tool', 'test', 'tests', 'python', 'javascript', 'typescript', 'configuration', 'style', 'sheet',
             'shell', 'command', 'line', 'web', 'github', 'actions', 'defines', 'runs', 'calculates', 'its', 'inputs',
             'draws', 'loads', 'fetches', 'data', 'lists', 'searches', 'covering'}
    # generic: synopsis and achieves together tell the reader fewer than three content words beyond the title,
    # the kind and stock words (identifiers in backticks do not count as content)
    ws = [w.lower() for w in re.findall(r'[A-Za-z0-9]+', re.sub(r'`[^`]*`', '', syn_core + ' ' + achieves))]
    if len({w for w in ws if w not in tw and w not in stock}) < 3:
        out.add('generic')
    # repetitive: the synopsis repeats the title, or achieves is "<kind> for <title>"
    if (len(title.split()) >= 2 or len(title) >= 8) and title.lower() in syn_core.lower() or \
            re.search(r'\bfor %s\b' % re.escape(title), achieves, re.I):
        out.add('repetitive')
    allt = ' '.join((synopsis, achieves, why))
    plain = re.sub(r'`[^`]*`|https?://\S+', '', allt)
    if re.search(r'(?<![\w`])(?:[a-z]+[A-Z]\w+|[a-z]+_\w+|\w+\.(?:mjs|cjs|py|js)\b)|\{[A-Z]+\}|%[sd]|\$\{|VEDIC meaning'
                 r'|esc\(', plain):
        out.add('jargon/identifiers')
    if re.search(r'\b(\w+) \1\b|Used by 1 file[^.]*including|that (?:tests|draws|calculates|loads|fetches)\.'
                 r'|its inputs|^[a-z]|\. [a-z]|\s\*\s|…\.|including [^.;]*…|: defines [^.]*,[^.]*,[^.]*,'
                 r'|says: "[^"]*[a-z]"\s*$|Test for Test', allt) or re.search(r'"[^"]*\b(?:and|for|an|the|of|to)"', allt):
        out.add('broken English')
    nourl = re.sub(r'`[^`]*`|https?://\S+', '', achieves + ' ' + why)
    if re.search(r'\b(candidate|not composed|not published|no production|retired|deprecated|superseded|unreviewed|'
                 r'quarantined|example only|copied|placeholder)\b|COPIED|run with:|usage:|Opus team|NL-\d{3}|'
                 r'Apache-2\.0|\b20\d{6,}\b|\b[0-9a-f]{10,}\b|generation \d', nourl, re.I):
        out.add('status/housekeeping')
    if re.search(r'127\.0\.0\.1|localhost|%s:|\$\{', synopsis) or \
            (re.search(r'published at', synopsis) and kind in ('Python CLI', 'Python module', 'test', 'shell script',
                                                                'workflow', 'configuration')):
        out.add('wrong place/URL')
    if re.search(r'Used by 1 file[^.]*including|feeds: [^;]*(?:\|…|…\.|\|)', why) or len(why.split()) > 45:
        out.add('misleading why')
    return out


def _main():
    ap = argparse.ArgumentParser(description='Evaluate describe.py over build_graph.json (before vs after).')
    ap.add_argument('--graph', default='/tmp/site5/explore-code/build_graph.json')
    ap.add_argument('--src', default='/home/claude/src')
    ap.add_argument('--sample', default='', help='JSON list of file ids for the before/after table')
    ap.add_argument('--out', default='', help='write per-file results (JSON) here')
    a = ap.parse_args()
    g = json.load(open(a.graph))
    F = g['files']
    repo_titles = {}
    for f in F:
        r = parse_synopsis(f['synopsis'])['repo_title']
        if r and f['repo'] not in repo_titles:
            repo_titles[f['repo']] = r
    cache, results = {}, []
    before, after = collections.Counter(), collections.Counter()
    any_b = any_a = inv_n = 0
    lb, la, dupb, dupa = [], [], 0, 0
    for i, f in enumerate(F):
        ev = evidence_from_graph(g, i, a.src, cache, repo_titles)
        d = describe(ev)
        fb = flags(f['title'], f['synopsis'], f['achieves'], f['why'], f['kind'])
        fa = flags(d['title'], d['synopsis'], d['achieves'], d['why'], f['kind'])
        before.update(fb)
        after.update(fa)
        any_b += bool(fb)
        any_a += bool(fa)
        bad = invented(' '.join((d['synopsis'], d['achieves'], d['why'])), evidence_text(ev))
        inv_n += bool(bad)
        lb.append(len(f['synopsis'].split()))
        la.append(len(d['synopsis'].split()))
        dupb += f['title'].lower() in (f['synopsis'] + f['achieves']).lower()
        dupa += d['title'].lower() in (d['synopsis'] + d['achieves']).lower()
        results.append({'id': i, 'before': {k: f[k] for k in ('title', 'synopsis', 'achieves', 'why')},
                        'after': {k: d[k] for k in ('title', 'synopsis', 'achieves', 'why')},
                        'prov': d['provenance'], 'flags_before': sorted(fb), 'flags_after': sorted(fa),
                        'invented': bad})
    n = len(F)
    print('files %d' % n)
    for k in sorted(set(before) | set(after)):
        print('%-22s before %5d (%4.1f%%)  after %5d (%4.1f%%)' % (k, before[k], 100 * before[k] / n, after[k],
                                                                   100 * after[k] / n))
    print('any flag              before %5d (%4.1f%%)  after %5d (%4.1f%%)' % (any_b, 100 * any_b / n, any_a,
                                                                              100 * any_a / n))
    print('synopsis words mean   before %.1f  after %.1f  (max after %d)' % (sum(lb) / n, sum(la) / n, max(la)))
    print('title repeated        before %d  after %d' % (dupb, dupa))
    print('invented (any)        after %d' % inv_n)
    pc = collections.Counter(r['prov']['achieves'] for r in results)
    print('achieves provenance after', dict(pc), 'before', dict(collections.Counter(f['achieves_provenance'] for f in F)))
    if a.out:
        json.dump(results, open(a.out, 'w'), ensure_ascii=False)


if __name__ == '__main__':
    _main()
