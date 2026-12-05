#!/usr/bin/env python3
"""tools/explore/bigbang/judge.py - deterministic scoring of one translation (Big Bang arena, TALLY-58).

score(out, rec, src, evidence) -> {'total', 'fail', 'parts', 'detail'}

  out       {'title','synopsis','achieves'} from a player's translate()
  rec       the build_graph.json file record (as passed to the player, with rec['ctx'])
  src       the file's source text (first 400 kB)
  evidence  describe.evidence_text(ev) + source text: everything a player may draw words from

Components (all deterministic, no network):
  HARD FAIL  describe.invented(title+synopsis+achieves, evidence) is non-empty (a plain Titlecase word that starts a
             sentence is lower-cased first, see sentence_case_off), or the output is malformed,
             or a `quoted` identifier does not occur in the source. A failed translation loses every move
             against a non-failed one (two failures draw).
  spec  0..6 specificity: distinct `quoted` identifiers that occur in the source (+0.75 each, cap 3), plus
             recognised units / standards / formulas that occur in the source and in the text (+1 each, cap 3);
             a formula word must occur in the source as a whole word (v1.3: "elo" in "below" does not count).
  cov   0..4 coverage: share of the file's main functions (public defines, first 6 in file order) EXPLAINED in
             the text (see explained(): plain words "build tables" for build_tables, or `code` with 2+ content words
             before it in its clause); a bare list mention ("Defines `a`, `b`") counts half. 4 * share.
             Files with no defines score 2 (neutral).
  plain 0..3 plainness: 3, minus 1 per describe.flags() problem among jargon/identifiers, broken English,
             status/housekeeping; minus 1 if the mean sentence is over 28 words; minus 1 for a bare
             camelCase/snake_case dump (3+ raw identifiers outside backticks); minus 1 if any sentence lists 4+
             `quoted` names (v1.2: a backticked dump is still a dump).
  agree 0..2 agreement: distinct content words (4+ letters, not stock) shared with the README sentences,
             folder names and repo title: 0.4 each, cap 2.
  brief -2..2 brevity: synopsis 12-40 words +1 (else -1 per started 10 words outside, floor -2 overall);
             achieves present and not a copy of the synopsis +0.5; title 1-8 words +0.5;
             synopsis repeats the title verbatim (title 2+ words) -0.5.
total = spec + cov + plain + agree + brief. A move goes to the higher total if the gap is >= 0.25, else drawn.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import describe  # noqa: E402  (read-only import of tools/explore/describe.py)

UNIT_RX = re.compile(r'(?<![\w.])\d+(?:\.\d+)?\s?(?:kV|kVA|MVA|MVAr|kW|MW|GW|kWh|MWh|GWh|TWh|Hz|mm²|mm2|km|°C|K/W|'
                     r'W/m|Ω|ohm|A)\b|\b(?:kV|kVA|MVA|MVAr|kW|MW|GW|kWh|MWh|GWh|TWh|Hz|mm²|°C|K·m/W|W/m²|Ω/km)(?!\w)')
STD_RX = re.compile(r'\b(?:IEC|BS|EN|IEEE|ISO|ENA|ER|IET|NFPA|UL|ANSI)\s?[A-Z]?\s?\d{2,5}(?:[-‐:]\d+)*\b|'
                    r'\bG(?:59|83|98|99|100)\b|\bP2/[67]\b|\bEPSG:\d{4,5}\b|\bRFC\s?\d{3,5}\b')
FORMULA_WORDS = ['haversine', 'vincenty', 'newton-raphson', 'gauss-seidel', 'pagerank', 'dijkstra', 'a*', 'kruskal',
                 'prim', 'bradley-terry', 'elo', 'louvain', 'label propagation', 'least squares', 'kalman',
                 'fourier', 'fft', 'monte carlo', 'bisection', 'interpolation', 'bilinear', 'trilinear',
                 'douglas-peucker', 'delaunay', 'voronoi', 'convex hull', 'k-means', 'kmeans', 'sha-256', 'sha256',
                 'crc32', 'base64', 'mercator', 'web mercator', 'transverse mercator', 'helmert', 'ostn15', 'wgs84',
                 'ohm\'s law', 'i²r', 'i2r', 'voltage drop', 'power factor', 'derating', 'thermal resistance',
                 'short-circuit', 'fault level', 'load flow', 'power flow', 'per-unit', 'impedance', 'reactance',
                 'capacitance', 'skin effect', 'irradiance', 'mppt', 'levelised cost', 'lcoe', 'npv', 'irr',
                 'discount rate', 'regression', 'percentile', 'median', 'standard deviation', 'cosine similarity',
                 'jaccard', 'levenshtein', 'bfs', 'breadth-first', 'depth-first', 'topological sort', 'quadtree',
                 'r-tree', 'rtree', 'geohash', 'hilbert curve', 'raycast', 'ray casting', 'point in polygon']
STOCKW = set('''this that with from into which their there these those file files module script page code data
function functions uses used using defines define where when what does also each other only more than then them
they have will your about over under after before while through within without between using reads writes runs
makes builds shows draws loads returns gives takes keeps part tests test python javascript typescript workflow
github actions style sheet repository repo folder readme'''.split())


def _words(t):
    return {w.lower() for w in re.findall(r'[A-Za-z][A-Za-z\-]{3,}', t)} - STOCKW


def main_functions(rec, n=6):
    out = []
    for d in rec.get('defines') or []:
        if d.startswith('_') or d.startswith('test') or d in ('main', '__init__') or len(d) < 3:
            continue
        if d not in out:
            out.append(d)
    return out[:n]


def _plain_words(name):
    return ' '.join(describe.ident_words(name)).lower()


LIST_WORDS = set('defines define defined functions function and the its it including exports export also with or '
                 'plus classes class methods method helpers named called such as'.split())


def explained(name, text):
    """True if `name` is explained, not just listed: its plain words occur ("build tables" for build_tables), or a
    mention of it has 2+ content words in the same clause before it (since the previous backtick or ;:. boundary)."""
    if len(describe.ident_words(name)) > 1 and _plain_words(name) in text.lower():
        return True
    for m in re.finditer(r'`' + re.escape(name) + r'(?:\(\))?`', text):
        before = re.split(r'[`;:.!?]', text[:m.start()])[-1]
        ws = [w for w in re.findall(r'[A-Za-z]{3,}', before) if w.lower() not in LIST_WORDS]
        if len(ws) >= 2:
            return True
    return False


def _occurs(ident, src):
    """A quoted identifier counts if it occurs in the source (case-sensitive), or its path tail does."""
    i = ident.strip()
    if not i:
        return False
    if i in src:
        return True
    if i.endswith('()') and i[:-2] in src:
        return True
    tail = i.rsplit('/', 1)[-1]
    return len(tail) >= 3 and tail in src


INITIAL = re.compile(r'(^|[.!?:]\s+|\n)([A-Z][a-z]+)\b(?![\w\-])')


def sentence_case_off(text):
    """Lower-case a plain Titlecase word that starts a sentence ("Gives", "Reads") before invented(), so ordinary
    sentence starts are not taken for proper nouns. Acronyms, CamelCase and every later capitalised word are kept,
    so "National Grid ..." still fails on "Grid"."""
    return INITIAL.sub(lambda m: m.group(1) + m.group(2).lower(), text)


def score(out, rec, src, evidence):
    detail = {}
    if not isinstance(out, dict) or not all(isinstance(out.get(k, ''), str) for k in ('title', 'synopsis', 'achieves')):
        return {'total': 0.0, 'fail': 'malformed output', 'parts': {}, 'detail': {}}
    title, syn, ach = (out.get(k, '') or '' for k in ('title', 'synopsis', 'achieves'))
    text = ' '.join((title, syn, ach))
    if not syn.strip():
        return {'total': 0.0, 'fail': 'empty synopsis', 'parts': {}, 'detail': {}}
    bad = describe.invented(' \n'.join(sentence_case_off(t) for t in (title, syn, ach)), evidence)
    if bad:
        return {'total': 0.0, 'fail': 'invented: ' + ', '.join(sorted(set(bad)))[:160], 'parts': {}, 'detail': {}}
    quoted = [q for q in re.findall(r'`([^`]+)`', text)]
    missing = [q for q in quoted if not _occurs(q, src) and q not in evidence]
    if missing:
        return {'total': 0.0, 'fail': 'quoted identifier not in source: ' + ', '.join(missing[:4]), 'parts': {},
                'detail': {}}
    # specificity
    real = sorted({q for q in quoted if _occurs(q, src)})
    sl, tl = src.lower(), text.lower()
    terms = set()
    for m in UNIT_RX.findall(text) + STD_RX.findall(text):
        k = m.strip()
        if k.lower().replace(' ', '') in sl.replace(' ', ''):
            terms.add(k)
    for w in FORMULA_WORDS:
        rx = r'(?<![\w])' + re.escape(w) + r'(?![\w])'
        if re.search(rx, tl) and re.search(rx.replace(re.escape(w), re.escape(w).replace('\\ ', '[\\s_\\-]?')), sl):
            terms.add(w)
    spec = min(3.0, 0.75 * len(real)) + min(3.0, float(len(terms)))
    detail['quoted'] = real[:6]
    detail['terms'] = sorted(terms)[:6]
    # coverage
    mf = main_functions(rec)
    body = syn + ' ' + ach  # the title alone does not explain a function
    if mf:
        hit, named = [], []
        for d in mf:
            if explained(d, body):
                hit.append(d)
            elif d in body:
                named.append(d)
        cov = 4.0 * (len(hit) + 0.5 * len(named)) / len(mf)
        detail['covered'] = hit
        detail['named_only'] = named
        detail['main'] = mf
    else:
        cov = 2.0
    # plainness
    fl = describe.flags(title, syn, ach, '', rec.get('kind', ''))
    pf = sorted(fl & {'jargon/identifiers', 'broken English', 'status/housekeeping'})
    plain = 3.0 - len(pf)
    sents = [s for s in re.split(r'(?<=[.!?])\s+', (syn + ' ' + ach).strip()) if s]
    mean = sum(len(s.split()) for s in sents) / max(1, len(sents))
    if mean > 28:
        plain -= 1
        pf.append('long sentences (%.0f words)' % mean)
    raw = re.findall(r'(?<![`\w])(?:[a-z]+[A-Z]\w*|[a-z]+_\w+)(?![`\w])', re.sub(r'`[^`]*`', ' ', text))
    if len(raw) >= 3:
        plain -= 1
        pf.append('identifier dump')
    if any(len(re.findall(r'`[^`]+`', x)) >= 4 for x in sents):
        plain -= 1
        pf.append('list of 4+ `names` in one sentence')
    plain = max(0.0, plain)
    detail['plain_flags'] = pf
    # agreement
    ctx = rec.get('ctx') or {}
    ctxt = ' '.join(list(ctx.get('readme') or [])[:12] + list(rec.get('folder_hierarchy') or []) +
                    [ctx.get('repo_title', ''), rec.get('context', '') or ''])
    shared = sorted(_words(syn + ' ' + ach) & _words(ctxt))
    agree = min(2.0, 0.4 * len(shared))
    detail['agree_words'] = shared[:6]
    # brevity
    n = len(syn.split())
    brief = 1.0 if 12 <= n <= 40 else -float(-(-(12 - n if n < 12 else n - 40) // 10))
    if ach.strip() and ach.strip().rstrip('.').lower() != syn.strip().rstrip('.').lower():
        brief += 0.5
    if 1 <= len(title.split()) <= 8:
        brief += 0.5
    if len(title.split()) >= 2 and title.lower() in syn.lower():
        brief -= 0.5
    brief = max(-2.0, brief)
    detail['syn_words'] = n
    parts = {'spec': round(spec, 2), 'cov': round(cov, 2), 'plain': plain, 'agree': round(agree, 2),
             'brief': brief}
    return {'total': round(sum(parts.values()), 2), 'fail': '', 'parts': parts, 'detail': detail}


PART_NAMES = {'spec': 'specificity', 'cov': 'coverage', 'plain': 'plainness', 'agree': 'README agreement',
              'brief': 'brevity'}


def move(sw, sb, eps=0.25):
    """Compare two score dicts -> ('1-0'|'0-1'|'1/2-1/2', reason)."""
    if sw['fail'] and sb['fail']:
        return '1/2-1/2', 'both hard-fail (white: %s; black: %s)' % (sw['fail'], sb['fail'])
    if sw['fail']:
        return '0-1', 'white hard-fails: ' + sw['fail']
    if sb['fail']:
        return '1-0', 'black hard-fails: ' + sb['fail']
    d = sw['total'] - sb['total']
    if abs(d) < eps:
        return '1/2-1/2', 'level on points (%.2f v %.2f)' % (sw['total'], sb['total'])
    win, lose, res = (sw, sb, '1-0') if d > 0 else (sb, sw, '0-1')
    gaps = sorted(((win['parts'][k] - lose['parts'][k], k) for k in win['parts']), reverse=True)
    g, k = gaps[0]
    why = '%s wins on %s (+%.2f)' % ('white' if res == '1-0' else 'black', PART_NAMES[k], g)
    dt = win['detail']
    if k == 'spec' and (dt.get('quoted') or dt.get('terms')):
        why += ': ' + ', '.join(['`%s`' % q for q in dt.get('quoted', [])[:3]] + dt.get('terms', [])[:2])
    elif k == 'cov' and dt.get('covered'):
        why += ': explains ' + ', '.join('`%s`' % c for c in dt['covered'][:3])
    elif k == 'plain' and lose['detail'].get('plain_flags'):
        why += ': loser has ' + ', '.join(lose['detail']['plain_flags'])
    elif k == 'agree' and dt.get('agree_words'):
        why += ': shares ' + ', '.join(dt['agree_words'][:4])
    elif k == 'brief':
        why += ': synopsis %d v %d words' % (dt.get('syn_words', 0), lose['detail'].get('syn_words', 0))
    return res, why + ' (%.2f v %.2f)' % (max(sw['total'], sb['total']), min(sw['total'], sb['total']))
