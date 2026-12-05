#!/usr/bin/env python3
"""tools/explore/bigbang/arena.py - Big Bang translation tournament (ARBITER: TALLY-58).

PLAYER INTERFACE (v1)
  A player is tools/explore/bigbang/rules/<CODENAME>.py exposing

      translate(rec, src) -> {"title": str, "synopsis": str, "achieves": str}

  rec  one build_graph.json file record (a copy; keys as in /tmp/site8/explore-code/build_graph.json: repo, path,
       title, synopsis, achieves, why, kind, role, lang, lines, defines, signatures, imports_external,
       data_contracts, four_part, context, folder_hierarchy, name_words, ...) plus
       rec["ctx"] = {"readme":     [README sentences, nearest folder first],
                     "repo_title": "<repo display title>",
                     "evidence":   describe.py evidence dict for the file (describe.evidence_from_graph, no _text),
                     "dependents": [titles of files importing this one], "imports": [titles it imports]}
  src  the file's source text (first 400 kB; '' if unreadable).
  Optional module constants: NAME (display), STRATEGY (one line).
  Rules: deterministic, stdlib (+numpy) only, no network, no LLM, no file writes, < 1 s per file.
  Exceptions or malformed output = hard fail for that file.

JUDGE (judge.py, deterministic): hard fail if describe.invented(title+synopsis+achieves, evidence) is non-empty
  (evidence = describe.evidence_text(ev) + the record's JSON + source) or a `quoted` identifier is not in the source. Otherwise
  total = specificity(0-6: real `identifiers` in source, units/standards/formulas in source) + coverage(0-4: share
  of main public defines named) + plainness(0-3: describe.flags jargon/broken/status, long sentences, raw dumps)
  + README agreement(0-2) + brevity(-2..2: synopsis 12-40 words, achieves distinct, short title).
  Per file: higher total wins the move (gap >= 0.25, else draw). Match: more moves won = 1, equal = 1/2.

MATCHES: round robin, every pair once (white = earlier in sorted order, swapped on odd pairing index).
  Sample per match: N (default 60) files, seeded by the pair names, stratified round-robin over roles and, within a
  role, over repos (one file per repo before a second), source must be readable and non-empty.

CACHE: <out>/cache/<player>-<hash>.json keeps each player's outputs and scores; the hash covers the player file,
  judge.py and describe.py, so only changed players are re-run.

OUTPUT (/tmp/vk/bigbang/arena/): games.json (schema explore-bigbang-games-v1, chess-style crosstable with per-file
  moves: ply, file key repo@commit path:1-N, result, reason, both totals), results.md (standings + Elo from a
  Bradley-Terry fit over all moves, 1500-centred, 400 log10 scale), translations.json (every output per player).

Usage: python3 arena.py [--n 60] [--players a,b] [--out /tmp/vk/bigbang/arena]
"""
import argparse
import hashlib
import importlib.util
import json
import math
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import describe  # noqa: E402
import judge  # noqa: E402

GRAPH = '/tmp/site8/explore-code/build_graph.json'
SRC = '/home/claude/src'
OUT = '/tmp/vk/bigbang/arena'
RULES = os.path.join(HERE, 'rules')


def load_players(names=None):
    ps = {}
    for fn in sorted(os.listdir(RULES)):
        if not fn.endswith('.py') or fn.startswith(('test_', '_')):
            continue
        name = fn[:-3]
        if names and name not in names:
            continue
        spec = importlib.util.spec_from_file_location('bbplayer_' + name.replace('-', '_'), os.path.join(RULES, fn))
        try:
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
        except Exception as e:  # a broken player is reported, not fatal
            print('skip %s: %s' % (name, e), file=sys.stderr)
            continue
        if callable(getattr(mod, 'translate', None)):
            ps[name] = mod
    return ps


class Corpus:
    def __init__(self, graph=GRAPH, src=SRC):
        self.g = json.load(open(graph))
        self.F = self.g['files']
        self.src = src
        self.commit = {r['repo']: r.get('commit', '')[:12] for r in self.g['repos']}
        self.repo_titles = {}
        for f in self.F:
            r = describe.parse_synopsis(f['synopsis'])['repo_title']
            if r and f['repo'] not in self.repo_titles:
                self.repo_titles[f['repo']] = r
        for r in self.g['repos']:
            self.repo_titles.setdefault(r['repo'], r.get('descriptor') or r['repo'])
        self.cache = {}
        self._prep = {}

    def prep(self, i):
        """-> (rec, src, evidence_text) for file i, cached."""
        if i not in self._prep:
            ev = describe.evidence_from_graph(self.g, i, self.src, self.cache, self.repo_titles)
            src = ev.pop('_text', '')
            rec = json.loads(json.dumps(self.F[i]))
            rec['ctx'] = {'readme': list(ev.get('readme') or []), 'repo_title': ev.get('repo_title', ''),
                          'evidence': ev, 'dependents': [self.F[j]['title'] for j in self.F[i].get('dependents', [])],
                          'imports': [self.F[j]['title'] for j in self.F[i].get('imports', [])]}
            recj = json.dumps({k: v for k, v in self.F[i].items() if k != 'ctx'}, ensure_ascii=False)
            self._prep[i] = (rec, src, describe.evidence_text(ev) + '\n' + recj + '\n' + src)
        return self._prep[i]

    def key(self, i):
        f = self.F[i]
        return '%s@%s %s:1-%d' % (f['repo'], self.commit.get(f['repo'], '?'), f['path'], max(1, f.get('lines') or 1))

    def readable(self, i):
        f = self.F[i]
        p = os.path.join(self.src, f['repo'], f['path'])
        try:
            return os.path.getsize(p) > 0
        except OSError:
            return False

    def sample(self, seed, n=60):
        rng = random.Random(seed)
        by_role = {}
        for i, f in enumerate(self.F):
            by_role.setdefault(f['role'], {}).setdefault(f['repo'], []).append(i)
        queues = {}
        for role in sorted(by_role):
            repos = sorted(by_role[role])
            rng.shuffle(repos)
            for r in repos:
                rng.shuffle(by_role[role][r])
            order, depth = [], 0
            while True:  # one file per repo, then a second, ...
                layer = [by_role[role][r][depth] for r in repos if depth < len(by_role[role][r])]
                if not layer:
                    break
                order.extend(layer)
                depth += 1
            queues[role] = order
        out, roles = [], sorted(queues)
        while len(out) < n and any(queues.values()):
            for role in roles:
                while queues[role]:
                    i = queues[role].pop(0)
                    if self.readable(i):
                        out.append(i)
                        break
                if len(out) >= n:
                    break
        return out


def run_player(mod, rec, src):
    t = time.time()
    try:
        out = mod.translate(json.loads(json.dumps(rec)), src)
    except Exception as e:
        return {'title': '', 'synopsis': '', 'achieves': '', '_error': '%s: %s' % (type(e).__name__, e)}, time.time() - t
    if not isinstance(out, dict):
        return {'title': '', 'synopsis': '', 'achieves': '', '_error': 'not a dict'}, time.time() - t
    return {k: out.get(k, '') if isinstance(out.get(k, ''), str) else '' for k in ('title', 'synopsis', 'achieves')}, \
        time.time() - t


def bt_elo(players, games, iters=200):
    """Bradley-Terry over all moves (draw = half win each), as 1500-centred Elo."""
    w = {p: {q: 0.0 for q in players} for p in players}
    for g in games:
        for m in g['moves']:
            a, b = g['white'], g['black']
            s = {'1-0': 1.0, '0-1': 0.0}.get(m['result'], 0.5)
            w[a][b] += s
            w[b][a] += 1 - s
    r = {p: 1.0 for p in players}
    for _ in range(iters):
        nr = {}
        for p in players:
            num = sum(w[p][q] for q in players) + 0.5  # +0.5 prior keeps zero-win players finite
            den = sum((w[p][q] + w[q][p]) / (r[p] + r[q]) for q in players if q != p) + 1.0 / (r[p] + 1.0)
            nr[p] = num / den if den else r[p]
        gm = math.exp(sum(math.log(v) for v in nr.values()) / len(nr))
        r = {p: v / gm for p, v in nr.items()}
    return {p: round(1500 + 400 * math.log10(r[p])) for p in players}


def _sha(path):
    try:
        return hashlib.sha256(open(path, 'rb').read()).hexdigest()[:16]
    except OSError:
        return 'none'


def player_hash(mod):
    """Cache key: the player's own file + judge.py + describe.py (any change re-runs that player)."""
    return _sha(getattr(mod, '__file__', '') or '') + _sha(judge.__file__)[:8] + _sha(describe.__file__)[:8]


def load_cache(cache_dir, name, mod):
    p = os.path.join(cache_dir, '%s-%s.json' % (name, player_hash(mod)))
    try:
        return {int(k): v for k, v in json.load(open(p)).items()}, p
    except (OSError, ValueError):
        return {}, p


def tournament(corpus, players, n=60, log=print, cache_dir=None):
    names = sorted(players)
    games, trans, fails = [], {p: {} for p in names}, {p: [0, 0] for p in names}
    paths = {}
    if cache_dir:
        os.makedirs(cache_dir, exist_ok=True)
        for p in names:
            trans[p], paths[p] = load_cache(cache_dir, p, players[p])
    pairs = [(a, b) for k, a in enumerate(names) for b in names[k + 1:]]
    for k, (a, b) in enumerate(pairs):
        white, black = (a, b) if k % 2 == 0 else (b, a)
        seed = int(hashlib.sha256(('%s|%s' % (a, b)).encode()).hexdigest()[:8], 16)
        ids = corpus.sample(seed, n)
        moves, sc = [], [0.0, 0.0]
        for ply, i in enumerate(ids, 1):
            res = []
            for p in (white, black):
                if i not in trans[p]:
                    rec, src, evt = corpus.prep(i)
                    out, dt = run_player(players[p], rec, src)
                    s = judge.score(out, rec, src, evt)
                    if out.get('_error'):
                        s = {'total': 0.0, 'fail': 'player error: ' + out['_error'][:120], 'parts': {}, 'detail': {}}
                    trans[p][i] = {'out': out, 'score': s, 'secs': round(dt, 3)}
                res.append(trans[p][i]['score'])
            r, why = judge.move(res[0], res[1])
            sc[0] += {'1-0': 1, '0-1': 0}.get(r, 0.5)
            sc[1] += {'1-0': 0, '0-1': 1}.get(r, 0.5)
            moves.append({'ply': ply, 'file_id': i, 'key': corpus.key(i), 'role': corpus.F[i]['role'],
                          'result': r, 'white_total': res[0]['total'], 'black_total': res[1]['total'],
                          'note': '%s: %s' % (corpus.key(i), why)})
        result = '1-0' if sc[0] > sc[1] else '0-1' if sc[1] > sc[0] else '1/2-1/2'
        games.append({'white': white, 'black': black, 'seed': seed, 'files': len(ids), 'result': result,
                      'score': '%g-%g' % tuple(sc), 'moves': moves})
        log('%-12s v %-12s %s (%s)' % (white, black, result, games[-1]['score']))
        sys.stdout.flush()
    used = {i for g in games for m in g['moves'] for i in [m['file_id']]}
    for p in names:
        if cache_dir:
            json.dump({str(i): v for i, v in trans[p].items()}, open(paths[p], 'w'), ensure_ascii=False)
        trans[p] = {i: v for i, v in trans[p].items() if i in used}
        fails[p] = [len(trans[p]), sum(bool(v['score']['fail']) for v in trans[p].values())]
    return games, trans, fails


def crosstable(names, games):
    ct = {p: {q: None for q in names if q != p} for p in names}
    table = {p: {'player': p, 'played': 0, 'won': 0, 'drawn': 0, 'lost': 0, 'points': 0.0, 'moves_for': 0.0,
                 'moves_against': 0.0} for p in names}
    for g in games:
        w, b = g['white'], g['black']
        sw, sb = (float(x) for x in g['score'].split('-'))
        pw = {'1-0': 1.0, '0-1': 0.0}.get(g['result'], 0.5)
        ct[w][b], ct[b][w] = pw, 1 - pw
        for p, pts, mf, ma in ((w, pw, sw, sb), (b, 1 - pw, sb, sw)):
            t = table[p]
            t['played'] += 1
            t['won' if pts == 1 else 'lost' if pts == 0 else 'drawn'] += 1
            t['points'] += pts
            t['moves_for'] += mf
            t['moves_against'] += ma
    return ct, table


def write(out_dir, corpus, players, games, trans, fails):
    os.makedirs(out_dir, exist_ok=True)
    names = sorted(players)
    elo = bt_elo(names, games)
    ct, table = crosstable(names, games)
    rows = sorted(table.values(), key=lambda t: (-t['points'], -t['moves_for'], t['player']))
    for t in rows:
        t['elo'] = elo[t['player']]
        t['hard_fails'] = '%d/%d' % (fails[t['player']][1], fails[t['player']][0])
    doc = {'schema': 'explore-bigbang-games-v1', 'arbiter': 'TALLY-58', 'graph_cut': corpus.g.get('cut'),
           'judge': 'judge.py (see docstring): hard fail on invented(); spec+cov+plain+agree+brief; move eps 0.25',
           'players': [{'id': p, 'name': getattr(players[p], 'NAME', p),
                        'strategy': getattr(players[p], 'STRATEGY', '')} for p in names],
           'crosstable': ct, 'table': rows, 'games': games}
    json.dump(doc, open(os.path.join(out_dir, 'games.json'), 'w'), indent=1, ensure_ascii=False)
    json.dump({p: {str(i): v for i, v in trans[p].items()} for p in names},
              open(os.path.join(out_dir, 'translations.json'), 'w'), ensure_ascii=False)
    L = ['# Big Bang arena results (TALLY-58, arbiter)', '',
         'Graph cut `%s`; %d games, %d files per match, judge in `bigbang/judge.py`.' %
         (corpus.g.get('cut'), len(games), games[0]['files'] if games else 0), '',
         '| # | player | pts | W-D-L | moves for-against | Elo (BT) | hard fails |', '|---|---|---|---|---|---|---|']
    for k, t in enumerate(rows, 1):
        L.append('| %d | %s | %g | %d-%d-%d | %g-%g | %d | %s |' % (k, t['player'], t['points'], t['won'], t['drawn'],
                 t['lost'], t['moves_for'], t['moves_against'], t['elo'], t['hard_fails']))
    L += ['', '## Crosstable (row v column, 1 / 0.5 / 0)', '', '| | ' + ' | '.join(names) + ' |',
          '|---' * (len(names) + 1) + '|']
    for p in names:
        L.append('| %s | ' % p + ' | '.join('x' if q == p else '%g' % ct[p][q] for q in names) + ' |')
    L += ['', '## Mean component scores per translation (non-failed)', '',
          '| player | spec | cov | plain | agree | brief | total |', '|---|---|---|---|---|---|---|']
    for p in names:
        ok = [v['score'] for v in trans[p].values() if not v['score']['fail']]
        m = lambda k: sum(s['parts'][k] for s in ok) / max(1, len(ok))  # noqa: E731
        L.append('| %s | %.2f | %.2f | %.2f | %.2f | %.2f | %.2f |' % (p, m('spec'), m('cov'), m('plain'), m('agree'),
                 m('brief'), sum(s['total'] for s in ok) / max(1, len(ok))))
    L += ['', '## Hard-fail reasons (first 3 per player)', '']
    for p in names:
        fl = [(i, v['score']['fail']) for i, v in sorted(trans[p].items()) if v['score']['fail']][:3]
        for i, why in fl:
            L.append('- %s: `%s` %s' % (p, corpus.key(i), why))
    open(os.path.join(out_dir, 'results.md'), 'w').write('\n'.join(L) + '\n')
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--n', type=int, default=60)
    ap.add_argument('--players', default='')
    ap.add_argument('--out', default=OUT)
    ap.add_argument('--graph', default=GRAPH)
    ap.add_argument('--with-distilled', action='store_true',
                    help='exhibition: add describe_bigbang.py as player "distilled" (use a separate --out)')
    a = ap.parse_args()
    players = load_players(set(a.players.split(',')) if a.players else None)
    if a.with_distilled:
        import describe_bigbang
        players['distilled'] = describe_bigbang
    corpus = Corpus(a.graph)
    games, trans, fails = tournament(corpus, players, a.n, cache_dir=os.path.join(a.out, 'cache'))
    rows = write(a.out, corpus, players, games, trans, fails)
    for t in rows:
        print('%-14s %4g pts  Elo %d  fails %s' % (t['player'], t['points'], t['elo'], t['hard_fails']))


if __name__ == '__main__':
    main()
