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
    low = src[:200000].lower()
    for key, shown in METHODS:
        if key in low and shown not in found:
            found.append(shown)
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


def _place(ev, rec):
    """R3: where the file lives, as a short phrase from the repository descriptor or folder words."""
    rt = (ev.get('repo_title') or '').strip()
    if rt and len(rt.split()) <= 8 and _plain_ok(rt):
        return 'in %s' % rt.rstrip('.')
    folders = [w for w in (rec or {}).get('folder_hierarchy', [])[1:] if re.match(r'^[a-z][a-z\-]{2,}$', w)]
    if folders:
        return 'in the %s folder' % folders[-1].replace('-', ' ')
    return ''


def describe_bigbang(ev, src, rec=None):
    rec = rec or {}
    title = describe.polish_title(ev.get('title') or rec.get('title') or '')
    kind = ev.get('kind') or rec.get('kind') or ''
    noun = describe.KIND_NOUN.get(kind, 'file')
    if kind == 'page' and ev.get('has_map'):
        noun = 'map page'
    defines = ev.get('defines') or rec.get('defines') or []
    clauses = function_clauses(defines, src, title)
    specs = specifics(src)
    cf = ev.get('code') or {}
    # synopsis: "<A kind> in <place> that <clauses>[, following <specs>]."
    head = '%s %s' % (describe.article(noun), noun)
    place = _place(ev, rec)
    if place:
        head += ' ' + place
    if clauses:
        syn = '%s that %s' % (head, describe.join_words(clauses))
    elif cf.get('phrase') and _plain_ok(cf['phrase']):
        syn = '%s that %s' % (head, cf['phrase'])
    elif ev.get('verb') and ev.get('objects'):
        syn = '%s that %s %s' % (head, describe.VERBS.get(ev['verb'], (ev['verb'],))[0],
                                 describe.join_words(ev['objects'][:3]))
    else:
        own = describe.clean_comment(ev.get('comment', ''), os.path.basename(ev.get('path', '')), defines,
                                     max_words=24, title=title)
        syn = head + (': ' + own.rstrip('.') if own and _plain_ok(own) else '')
    if specs:
        syn += ', using %s' % describe.join_words(specs)
    deps = [d for d in (rec.get('ctx') or {}).get('dependents', []) if d and _plain_ok(d)]
    if deps and len(syn.split()) < 30:
        syn += '. Used by %s' % deps[0] + (' and %d other file%s' % (len(deps) - 1, 's' if len(deps) > 2 else '')
                                          if len(deps) > 1 else '')
    syn = _sentence(_cap_words(syn, 40))
    if len(syn.split()) < 12:
        rs = describe.readme_match(ev.get('readme') or [], ev.get('path', '')) if ev.get('path') else ''
        extra = _short_sentences(rs, 24, 1)
        if not extra and title and len(syn.split()) < 12:
            extra = ''
        if extra:
            syn = _sentence(_cap_words(syn + ' ' + extra, 40))
    # achieves: own comment, else README sentence naming the file, else first README sentence of the folder,
    # else remaining function clauses
    own = describe.clean_comment(ev.get('comment', ''), os.path.basename(ev.get('path', '')), defines,
                                 max_words=40, title=title)
    ach = _short_sentences(own, 28, 2)
    if not ach and ev.get('path'):
        ach = _short_sentences(describe.readme_match(ev.get('readme') or [], ev['path']), 28, 1)
    if not ach and ev.get('readme'):
        first = _short_sentences(' '.join(ev['readme'][:2]), 28, 1)
        if first:
            ach = 'Its folder README: ' + first[0].lower() + first[1:] if first[:2] != first[:2].upper() else \
                'Its folder README: ' + first
    if not ach:
        more = function_clauses(defines, src, title, n=6)[len(clauses):]
        if more:
            ach = _sentence('It also ' + describe.join_words(more))
    if ach and ach.rstrip('.').lower() == syn.rstrip('.').lower():
        ach = ''
    out = {'title': title, 'synopsis': syn, 'achieves': ach}
    return _guard(out, ev, src, rec)


def _guard(out, ev, src, rec):
    """R6: drop any sentence that invents a proper noun or quotes a name absent from the source."""
    evt = describe.evidence_text(ev) + '\n' + src + '\n' + ' '.join((rec.get('ctx') or {}).get('dependents', []))
    for k in ('synopsis', 'achieves'):
        keep = []
        for s in re.split(r'(?<=[.!?])\s+(?=[A-Z`])', out[k]):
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
