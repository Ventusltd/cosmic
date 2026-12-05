#!/usr/bin/env python3
"""tools/explore/bigbang/describe_bigbang.py - distilled Big Bang translation rules (arbiter TALLY-58).

A PROPOSAL for describe.py, merged from the rule sets that won moves in the Big Bang arena (see DISTILLED.md for
which player each rule came from and the arena evidence). Pure, deterministic, stdlib only; reads no files.

    translate(rec, src) -> {'title', 'synopsis', 'achieves'}     (arena player interface)
    describe_bigbang(ev, src, rec=None) -> same, from a describe.py evidence dict

Rules, in order (R-numbers are referenced in DISTILLED.md):
  R1 verb-led function clauses: public defined names whose first word is a verb become "<verb>s <object words>
     (`name`)", in file order, up to 3 in the synopsis; nouns are never turned into verbs.
  R2 own words first: the file's cleaned leading comment (describe.clean_comment) is the achieves line; else the
     README sentence that names the file (describe.readme_match); else the code-facts phrase.
  R3 place in the estate: the synopsis opens with the kind noun and the repository's descriptor or the folder words,
     and names the page/file that uses it ("used by <title>") when the graph has one.
  R4 verified specifics: standards (IEC/BS/EN/IEEE/ISO numbers, G99, EPSG codes) and recognised method words
     (haversine, Newton-Raphson, PageRank, ...) are named only when they occur in the source; units only when the
     source uses them at least twice (describe.code_facts).
  R5 plain English guard: no raw identifiers outside backticks, sentences <= 28 words, status notes, dates, hashes and
     URLs dropped; synopsis cut to 12-40 words; achieves never repeats the synopsis.
  R6 never invent: every sentence is checked with describe.invented() against the evidence and dropped if it adds a
     proper noun; every `quoted` name must occur in the source.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import describe  # noqa: E402

VERBS3 = dict(describe.VERB_LEAD)
VERBS3.update({'get': 'gets', 'read': 'reads', 'write': 'writes', 'save': 'saves', 'show': 'shows', 'hide': 'hides',
               'add': 'adds', 'remove': 'removes', 'init': None, 'setup': None, 'set': 'sets', 'run': 'runs',
               'format': 'formats', 'normalise': 'normalises', 'normalize': 'normalizes', 'sort': 'sorts',
               'filter': 'filters', 'group': 'groups', 'count': 'counts', 'score': 'scores', 'rank': 'ranks',
               'solve': 'solves', 'simulate': 'simulates', 'project': 'projects', 'resolve': 'resolves',
               'select': 'selects', 'open': 'opens', 'close': 'closes', 'send': 'sends', 'post': 'posts',
               'write': 'writes', 'bind': 'binds', 'attach': 'attaches', 'mount': 'mounts', 'toggle': 'toggles',
               'handle': None, 'on': None, 'is': None, 'has': None, 'to': None, 'make': 'makes', 'list': 'lists',
               'search': 'searches', 'match': 'matches', 'test': None, 'assert': None, 'expect': None,
               'snap': 'snaps', 'zoom': 'zooms', 'pan': 'pans', 'fit': 'fits', 'pick': 'picks', 'place': 'places',
               'route': 'routes', 'size': 'sizes', 'rate': 'rates', 'classify': 'classifies', 'encode': 'encodes',
               'decode': 'decodes', 'hash': 'hashes', 'write_': 'writes', 'emit': 'emits', 'append': 'appends',
               'insert': 'inserts', 'delete': 'deletes', 'replace': 'replaces', 'wrap': 'wraps', 'clamp': 'clamps',
               'interpolate': 'interpolates', 'integrate': 'integrates', 'aggregate': 'aggregates',
               'summarise': 'summarises', 'translate': 'translates', 'describe': 'describes', 'explain': 'explains',
               'judge': 'judges', 'compare': 'compares', 'diff': 'compares', 'reset': 'resets', 'start': 'starts',
               'stop': 'stops', 'step': 'steps', 'tick': 'advances', 'animate': 'animates', 'paint': 'paints',
               'highlight': 'highlights', 'label': 'labels', 'mark': 'marks', 'join': 'joins', 'split': 'splits',
               'resample': 'resamples', 'reproject': 'reprojects', 'tile': 'tiles', 'mosaic': 'mosaics',
               'mask': 'masks', 'warp': 'warps', 'query': 'queries', 'lookup': 'looks up', 'serve': 'serves',
               'emit_': 'emits', 'log': None, 'print': 'prints', 'dump': 'dumps', 'cache': 'caches', 'store': 'stores'})
OBJ_STOP = {'the', 'a', 'an', 'of', 'to', 'for', 'and', 'or', 'by', 'from', 'with', 'in', 'on', 'at', 'it', 'all',
            'data', 'value', 'values', 'item', 'items', 'obj', 'fn', 'cb', 'el', 'tmp', 'impl', 'helper', 'async'}
STD_RX = re.compile(r'\b(?:IEC|BS|IEEE|ISO|ENA|IET)\s?[A-Z]?\s?\d{3,5}(?:-\d+)*\b|\bBS\s?EN\s?\d{3,5}(?:-\d+)*\b|'
                    r'\bG(?:59|83|98|99|100)(?:/\d)?\b|\bEPSG:\d{4,5}\b')
METHODS = [('haversine', 'haversine'), ('vincenty', 'Vincenty'), ('newton-raphson', 'Newton-Raphson'),
           ('newton_raphson', 'Newton-Raphson'), ('gauss-seidel', 'Gauss-Seidel'), ('pagerank', 'PageRank'),
           ('dijkstra', 'Dijkstra'), ('louvain', 'Louvain'), ('bradley-terry', 'Bradley-Terry'),
           ('douglas-peucker', 'Douglas-Peucker'), ('delaunay', 'Delaunay'), ('voronoi', 'Voronoi'),
           ('k-means', 'k-means'), ('kmeans', 'k-means'), ('monte carlo', 'Monte Carlo'), ('kalman', 'Kalman'),
           ('fft', 'FFT'), ('sha-256', 'SHA-256'), ('sha256', 'SHA-256'), ('helmert', 'Helmert'),
           ('ostn15', 'OSTN15'), ('web mercator', 'Web Mercator'), ('levenshtein', 'Levenshtein'),
           ('topological sort', 'topological sort'), ('point in polygon', 'point in polygon'),
           ('ray casting', 'ray casting'), ('bilinear', 'bilinear'), ('least squares', 'least squares')]
RAW_ID = re.compile(r'(?<![`\w])(?:[a-z]+[A-Z]\w*|[a-z]+_\w+|\w+\.(?:mjs|cjs|py|js|ts))(?![`\w])')
HOUSE = re.compile(r'\b(candidate|retired|deprecated|superseded|unreviewed|quarantined|placeholder|copied|draft|'
                   r'legacy|archived|todo|fixme)\b|\b20\d{6,}\b|\b20\d\d-\d\d-\d\d\b|\b[0-9a-f]{10,}\b|https?://|'
                   r'run with|usage:', re.I)


def _verb_clause(name):
    ws = describe.ident_words(name)
    if len(ws) < 2 or name.startswith('_') or name.isupper():
        return ''
    v = VERBS3.get(ws[0])
    if not v:
        return ''
    obj = [w for w in ws[1:] if w not in OBJ_STOP and not w.isdigit() and len(w) > 1]
    if not obj or len(obj) > 4:
        return ''
    return '%s %s (`%s`)' % (v, ' '.join(describe._shown(w) for w in obj), name)


def function_clauses(defines, src, title='', n=3):
    """R1: verb-led clauses for public defined names that occur in the source, file order, de-duplicated by phrase."""
    out, seen = [], set()
    tl = title.lower()
    for d in defines or []:
        if d not in src:
            continue
        c = _verb_clause(d)
        if not c:
            continue
        ph = c.split(' (`')[0]
        if ph in seen or (len(ph) > 8 and ph.split(' ', 1)[-1] == tl):
            continue
        seen.add(ph)
        out.append(c)
        if len(out) == n:
            break
    return out


def specifics(src):
    """R4: standards and method words that occur in the source (comments or code), in first-seen order."""
    found = []
    for m in STD_RX.finditer(src[:200000]):
        s = re.sub(r'\s+', ' ', m.group(0))
        if s not in found:
            found.append(s)
    head = src[:200000]
    low = head.lower()
    for key, _shown in METHODS:
        k = low.find(key)
        if k >= 0 and re.match(r'(?<![a-z])', low[k - 1:k] if k else ''):
            lit = head[k:k + len(key)]  # the source's own spelling, so the never-invent check holds
            if lit.lower() not in (f.lower() for f in found):
                found.append(lit)
    return found[:3]


def _plain_ok(s):
    return s and not RAW_ID.search(re.sub(r'`[^`]*`', '', s)) and not HOUSE.search(re.sub(r'`[^`]*`', '', s))


def _cap_words(s, n):
    ws = s.split()
    if len(ws) <= n:
        return s
    cut = ' '.join(ws[:n])
    # do not cut inside a backtick pair
    if cut.count('`') % 2:
        cut = cut[:cut.rfind('`')].rstrip(' (,')
    return cut.rstrip(',;:( ') + '.'


def _sentence(s):
    s = s.strip()
    if not s:
        return ''
    s = s[0].upper() + s[1:]
    return s if s.endswith(('.', '!', '?')) else s + '.'


def _short_sentences(text, max_words=28, n=2):
    out = []
    for s in describe._sentences(text):
        s = s.strip()
        if 3 <= len(s.split()) <= max_words and _plain_ok(s):
            out.append(_sentence(s))
        if len(out) == n:
            break
    return ' '.join(out)


GENERIC_DIRS = set('src js lib libs assets static public dist scripts script app apps modules module core css styles '
                   'releases release versions build web site docs pages www code tools utils util helpers common '
                   'shared engine original current latest data files test tests archive workflows github'.split())


def _place(ev, rec):
    """R3: where the file lives, as a short phrase from the repository descriptor or folder words."""
    rt = (ev.get('repo_title') or '').strip()
    if rt and len(rt.split()) <= 8 and _plain_ok(rt):
        return 'in %s' % rt.rstrip('.')
    folders = [w for w in (rec or {}).get('folder_hierarchy', [])[1:] if re.match(r'^[a-z][a-z\-]{2,}$', w)
               and w not in GENERIC_DIRS]
    if folders:
        return 'in the %s folder' % folders[-1].replace('-', ' ')
    return ''


UNIT_NUM = re.compile(r'(?<![\w.])(\d+(?:\.\d+)?)\s?(kV|kVA|MVA|MW|GW|kW|MWh|GWh|kWh|kA|mm²|Hz)\b')
READS = [re.compile(r"fetch\(\s*[`'\"]([\w./\-]+\.(?:json|geojson|csv|parquet|txt|pmtiles|topojson|xml))[`'\"]"),
         re.compile(r"read(?:File|FileSync|_text|_csv|_json|_parquet)?\w*\(\s*[^,)]*?['\"`]([\w./\-]+\.(?:json|geojson|"
                    r"csv|parquet|txt|tsv|ya?ml))['\"`]"),
         re.compile(r"open\(\s*[^,)]*?['\"]([\w./\-]+\.(?:json|geojson|csv|txt|tsv|ya?ml))['\"]\s*\)")]
WRITES = [re.compile(r"write(?:File|FileSync|_text)?\w*\(\s*[^,)]*?['\"`]([\w./\-]+\.(?:json|geojson|csv|html|md|txt|"
                     r"parquet|svg|png))['\"`]"),
          re.compile(r"open\(\s*[^,)]*?['\"]([\w./\-]+\.(?:json|geojson|csv|html|md|txt|svg))['\"]\s*,\s*['\"][wa]")]
FLAGS = re.compile(r"add_argument\(\s*['\"](--[\w\-]+)")
EVENTS = re.compile(r"addEventListener\(\s*['\"](\w+)")
DRAWS = [(re.compile(r"maplibregl\.|mapboxgl\.|\bL\.map\(|new\s+ol\.Map"), 'draws a map'),
         (re.compile(r"getContext\(\s*['\"]webgl|WebGLRenderer|navigator\.gpu"), 'draws with the GPU'),
         (re.compile(r"getContext\(\s*['\"]2d"), 'draws on a canvas'),
         (re.compile(r"createElementNS\([^)]*svg|d3\.select"), 'draws SVG graphics')]


def io_facts(src, kind=''):
    """R7 (TRUSS-47): what the file reads, writes, accepts and draws, from literal source patterns only."""
    def first(rxs, n):
        out = []
        for rx in rxs:
            for m in rx.finditer(src[:200000]):
                v = m.group(1)
                if v not in out and '${' not in v:
                    out.append(v)
        return out[:n]
    f = {'reads': first(READS, 2), 'writes': first(WRITES, 2), 'flags': first([FLAGS], 3), 'draws': ''}
    ev = []
    for m in EVENTS.finditer(src[:200000]):
        if m.group(1) not in ev:
            ev.append(m.group(1))
    f['events'] = ev[:3]
    for rx, ph in DRAWS:
        if rx.search(src[:200000]):
            f['draws'] = ph
            break
    return f


def units_with_numbers(src, n=3):
    """R4b (FEEDER-47): ratings written with their numbers in the source ("400 kV"), most frequent first."""
    c = {}
    for m in UNIT_NUM.finditer(src[:200000]):
        k = '%s %s' % (m.group(1), m.group(2))
        c[k] = c.get(k, 0) + 1
    return [k for k, _ in sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))][:n]


def helper_clause(name):
    """R1b (PRIMER-48): a defined name that is not verb-led, said by its own words: "the seg dist helper (`segDist`)"."""
    ws = describe.ident_words(name)
    if name.startswith('_') or not ws or len(ws) > 4 or name.isupper():
        return ''
    words = ' '.join(describe._shown(w) for w in ws)
    if name[:1].isupper():
        return 'the %s class (`%s`)' % (words, name)
    return 'the %s step (`%s`)' % (words, name) if len(ws) == 1 else 'the %s helper (`%s`)' % (words, name)


def main_names(defines, src, n=6):
    out = []
    for d in defines or []:
        if d.startswith('_') or d.startswith('test') or d in ('main', '__init__', 'constructor') or len(d) < 3:
            continue
        if d in src and d not in out:
            out.append(d)
    return out[:n]


def describe_bigbang(ev, src, rec=None):
    rec = rec or {}
    title = describe.polish_title(ev.get('title') or rec.get('title') or '')
    kind = ev.get('kind') or rec.get('kind') or ''
    noun = describe.KIND_NOUN.get(kind, 'file')
    if kind == 'page' and ev.get('has_map'):
        noun = 'map page'
    defines = ev.get('defines') or rec.get('defines') or []
    names = main_names(defines, src)
    verb_cl, helper_cl = [], []
    for d in names:
        c = _verb_clause(d)
        if c:
            verb_cl.append(c)
        else:
            h = helper_clause(d)
            if h:
                helper_cl.append(h)
    io = io_facts(src, kind)
    specs = specifics(src)
    units = units_with_numbers(src)
    cf = ev.get('code') or {}
    # R3 synopsis head
    head = '%s %s' % (describe.article(noun), noun)
    place = _place(ev, rec)
    if place:
        head += ' ' + place
    acts = list(verb_cl[:3])
    if io['reads'] and len(acts) < 3:
        acts.append('reads `%s`' % io['reads'][0])
    if io['draws'] and len(acts) < 3:
        acts.append(io['draws'])
    if io['writes'] and len(acts) < 3:
        acts.append('writes `%s`' % io['writes'][0])
    if not acts and cf.get('phrase') and _plain_ok(cf['phrase']):
        acts.append(cf['phrase'])
    if not acts and ev.get('verb') and ev.get('objects'):
        acts.append('%s %s' % (describe.VERBS.get(ev['verb'], (ev['verb'],))[0], describe.join_words(ev['objects'][:3])))
    used_helpers = 0
    if len(acts) < 2 and helper_cl:  # R1b in the synopsis when verbs are scarce
        used_helpers = min(len(helper_cl), 3 - len(acts))
        acts.append('is built from ' + describe.join_words(helper_cl[:used_helpers]))
    own = describe.clean_comment(ev.get('comment', ''), os.path.basename(ev.get('path', '')), defines,
                                 max_words=24, title=title)
    if acts:
        syn = '%s that %s' % (head, describe.join_words(acts))
    elif own and _plain_ok(own):
        syn = head + ': ' + own.rstrip('.')
        own = ''
    else:  # R0: nothing better in the code; keep describe.py's synopsis
        syn = describe.describe(ev)['synopsis'].rstrip('.')
    if specs and len(syn.split()) < 32:
        syn += ', using %s' % describe.join_words(specs[:2])
    syn = _sentence(_cap_words(syn, 40))
    if len(syn.split()) < 12 and io['flags']:
        syn += ' It accepts %s.' % describe.join_words('`%s`' % f for f in io['flags'])
    if len(syn.split()) < 12:
        deps = [d for d in (rec.get('ctx') or {}).get('dependents', []) if d and _plain_ok(d)]
        if deps:
            syn += ' Used by %s%s.' % (deps[0], ' and %d other file%s' % (len(deps) - 1, 's' * (len(deps) > 2))
                                       if len(deps) > 1 else '')
    if len(syn.split()) < 12 and own and _plain_ok(own) and len(own.split()) <= 26:
        syn += ' ' + _sentence(own)
        own = ''
    # achieves (R2 own words first, then the rest of the functions, specifics, README context)
    ach = []
    if own:
        own = describe.clean_comment(ev.get('comment', ''), os.path.basename(ev.get('path', '')), defines,
                                     max_words=40, title=title)
    o = _short_sentences(own, 28, 2)
    if o and o.rstrip('.').lower() not in syn.lower():
        ach.append(o)
    rest = verb_cl[3:] + helper_cl[used_helpers:]
    if rest:
        ach.append(_sentence(('It also ' if verb_cl[3:] else 'It is built from ') + describe.join_words(rest[:3])))
    facts = [x for x in specs[2:] + units if x.lower() not in syn.lower()]
    if facts:
        ach.append(_sentence('Its code works with %s' % describe.join_words(facts[:3])))
    if io['events'] and kind in ('page', 'script', 'JavaScript module', 'component'):
        ach.append(_sentence('It responds to %s events' % describe.join_words(io['events'])))
    if len(ach) < 2 and ev.get('path'):
        r = _short_sentences(describe.readme_match(ev.get('readme') or [], ev['path']), 28, 1)
        if not r and ev.get('readme'):
            r = _short_sentences(' '.join(ev['readme'][:3]), 28, 1)
        if r and r.rstrip('.').lower() not in (syn + ' '.join(ach)).lower():
            ach.append(r)
    out = {'title': title, 'synopsis': syn, 'achieves': ' '.join(a for a in ach if a)}
    return _guard(out, ev, src, rec)


def _bad(s, evt, src):
    if any(x not in src for x in re.findall(r'`([^`]+)`', s)):
        return True
    test = re.sub(r'(^|[.!?:]\s+)([A-Z][a-z]+)\b(?![\w\-])', lambda m: m.group(1) + m.group(2).lower(), s)
    return bool(describe.invented(test, evt))


def _guard(out, ev, src, rec):
    """R6: drop any sentence that invents a proper noun or quotes a name absent from the source."""
    evt = describe.evidence_text(ev) + '\n' + src + '\n' + ' '.join((rec.get('ctx') or {}).get('dependents', []))
    for k in ('synopsis', 'achieves'):
        keep = []
        for s in re.split(r'(?<=[.!?])\s+(?=[A-Z`])', out[k]):
            if ', using ' in s and _bad(s, evt, src):
                s = re.sub(r', using [^.]*', '', s)
            q = re.findall(r'`([^`]+)`', s)
            if any(x not in src for x in q):
                continue
            test = re.sub(r'(^|[.!?:]\s+)([A-Z][a-z]+)\b(?![\w\-])', lambda m: m.group(1) + m.group(2).lower(), s)
            if describe.invented(test, evt):
                continue
            keep.append(s)
        out[k] = ' '.join(keep)
    if not out['synopsis']:
        noun = describe.KIND_NOUN.get(ev.get('kind', ''), 'file')
        out['synopsis'] = _sentence('%s %s' % (describe.article(noun), noun))
    return out


NAME = 'describe_bigbang (distilled)'
STRATEGY = 'Merged winning rules: verb-led function clauses, own words first, estate place, verified specifics.'


def translate(rec, src):
    ev = dict((rec.get('ctx') or {}).get('evidence') or {})
    if not ev:
        ev = {k: rec.get(k) for k in ('title', 'kind', 'role', 'repo', 'path', 'defines')}
        ev['readme'] = (rec.get('ctx') or {}).get('readme', [])
        ev['repo_title'] = (rec.get('ctx') or {}).get('repo_title', '')
    return describe_bigbang(ev, src or '', rec)
