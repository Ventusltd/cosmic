#!/usr/bin/env python3
"""Code chess page builder (reads CONTRACT.md board.json + games.json, writes one self-contained page).

    python tools/explore/chess/page.py [--board B] [--games G] [--graph build_graph.json] [--out DIR]

Writes DIR/index.html (HTML, CSS, JS and data all inline; no network) and DIR/data.json (the same data).
The page is meant to sit at explore-code/chess/, so file links are ../s/NNNN.html#fB and topic links
../topics/<id>.html. If board.json or games.json are missing, a small deterministic fixture is used and the
page says so. build_graph.json is optional: it supplies file titles, sections, topics and the role palette;
without it file ids are listed without links.

Framing (owner brief, 5 December 2026): a playful map of how code communities relate, not a judgement.
"""
import argparse
import glob
import html
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, 'template')
BOARD_SCHEMA = 'explore-chess-board-v1'
GAMES_SCHEMA = 'explore-chess-games-v1'
PAGE_SCHEMA = 'explore-chess-page-v1'
# No host paths (CI has none): extras.py sets EXPLORE_GRAPH / EXTRA_OUT; otherwise the current folder.
_OUT = os.environ.get('EXTRA_OUT') or '.'
DEFAULT_BOARD = [os.path.join(_OUT, 'board.json')]
DEFAULT_GAMES = [os.path.join(_OUT, 'games.json')]
DEFAULT_GRAPH = [os.environ.get('EXPLORE_GRAPH', ''), 'build_graph.json',
                 os.path.join(HERE, '..', '..', '..', 'explore-code', 'build_graph.json')]
DEFAULT_GRAPH_GLOBS = []

# Same palette as build.py ROLES (GRAPH-CONTRACT.md "Palette"); used when no build_graph.json is given.
ROLES = [
    ('geodesy', 'Geodesy and coordinates', '#00ffff'), ('electrical', 'Electrical engineering', '#ffae00'),
    ('energy-data', 'Energy data and markets', '#ffff00'), ('ingest', 'Ingest (fetch, load, parse)', '#66ccff'),
    ('transform', 'Transform (pure maths and conversion)', '#00ff88'),
    ('render', 'Render (DOM, canvas, maps, HTML)', '#ff6666'),
    ('interaction', 'Interaction (events, input, navigation)', '#ffd24a'),
    ('storage', 'Storage (browser, DuckDB, files written)', '#86e1d1'), ('test', 'Tests and checks', '#aef7d1'),
    ('automation', 'Automation and CI', '#8d95a3'), ('docs-config', 'Configuration and manifests', '#a6adbb'),
    ('other', 'Other', '#4c5a65'),
]
TYPES = ['king', 'queen', 'rook', 'bishop', 'knight', 'pawn']
GLYPH = {'king': '♚', 'queen': '♛', 'rook': '♜', 'bishop': '♝', 'knight': '♞', 'pawn': '♟'}
MAX_FILES = 200


def first_existing(paths):
    for p in paths:
        if p and os.path.exists(p):
            return p
    return None


def peek_cut(path):
    """The graph's cut, read from the first bytes (build_graph.json is compact and starts with schema, cut)."""
    try:
        with open(path, encoding='utf-8') as fh:
            head = fh.read(400)
    except OSError:
        return None
    m = re.search(r'"cut"\s*:\s*"([^"]*)"', head)
    return m.group(1) if m else None


def find_graph(cut):
    """File ids are stable within one cut only: prefer a graph whose cut equals the board's."""
    cands = [p for p in DEFAULT_GRAPH if os.path.exists(p)]
    for g in DEFAULT_GRAPH_GLOBS:
        cands += sorted(glob.glob(g))
    for p in cands:
        if cut and peek_cut(p) == cut:
            return p
    return cands[0] if cands else None


def load_json(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


# ---------------------------------------------------------------- fixture (until the real files exist)

FIXTURE_GAMES = [  # short legal games: (white, black, result, [(from, to, promotion)])
    ('w1', 'b1', '1-0', ['e2e4', 'e7e5', 'f1c4', 'b8c6', 'd1h5', 'g8f6', 'h5f7']),
    ('w2', 'b2', '0-1', ['f2f3', 'e7e5', 'g2g4', 'd8h4']),
    ('w3', 'b3', '1/2-1/2', ['e2e4', 'g8f6', 'e4e5', 'd7d5', 'e5d6', 'e7d6', 'g1f3', 'f8e7', 'f1e2', 'e8g8', 'e1g1']),
    ('w4', 'b4', '1/2-1/2', ['a2a4', 'b7b5', 'a4b5', 'a7a6', 'b5a6', 'c8b7', 'a6b7', 'b8c6', 'b7a8q', 'd8a8']),
    ('w5', 'b5', '1-0', ['d2d4', 'd7d5', 'c2c4', 'e7e6', 'b1c3', 'g8f6', 'c1g5', 'f8e7']),
]


def start_squares():
    back = ['rook', 'knight', 'bishop', 'queen', 'king', 'bishop', 'knight', 'rook']
    out = []
    for side, r1, r2 in (('white', '1', '2'), ('black', '8', '7')):
        s = side[0]
        for i, f in enumerate('abcdefgh'):
            t = back[i]
            pid = '%s-%s' % (s, 'n' if t == 'knight' else t[0]) + ('' if t in ('king', 'queen') else '-' + f)
            out.append((pid, side, t, f + r1))
            out.append(('%s-p-%s' % (s, f), side, 'pawn', f + r2))
    return out


def fixture_board(graph):
    """Deterministic stand-in: communities = (repo) groups of the graph, largest first."""
    files = (graph or {}).get('files') or []
    groups = {}
    for f in files:
        groups.setdefault(f.get('repo', '?'), []).append(f)
    comms = sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:32]
    while len(comms) < 32:
        comms.append(('community %d' % (len(comms) + 1), []))
    core = {'gridatlas', 'ventus-grid-engine', 'globalgrid2050', 'satnav', 'pipelinenews',
            'solar-electrical-topology-analysis-engine-text-based'}
    white = [c for c in comms if c[0] in core]
    rest = [c for c in comms if c[0] not in core]
    white = (white + rest)[:16]
    black = [c for c in comms if c not in white][:16]
    slots = {'white': [s for s in start_squares() if s[1] == 'white'],
             'black': [s for s in start_squares() if s[1] == 'black']}
    order = {t: i for i, t in enumerate(TYPES)}
    pieces = []
    for side, cs in (('white', white), ('black', black)):
        sl = sorted(slots[side], key=lambda s: (order[s[2]], s[3]))
        for ci, ((name, fl), (pid, _, typ, sq)) in enumerate(zip(cs, sl)):
            roles = {}
            for f in fl:
                roles[f.get('role', 'other')] = roles.get(f.get('role', 'other'), 0) + 1
            role = max(sorted(roles), key=lambda r: roles[r]) if roles else 'other'
            n = len(fl) or 1
            fl2 = sorted(fl, key=lambda f: -len(f.get('dependents') or []))
            pieces.append({
                'id': pid, 'side': side, 'type': typ, 'square': sq, 'community': ci + (0 if side == 'white' else 16),
                'label': name.replace('-', ' '), 'size': len(fl), 'lines': sum(f.get('lines', 0) for f in fl),
                'repos': [name] if fl else [], 'role': role,
                'centrality': round(1 - ci / 16.0, 2),
                'reach': round(sum(1 for f in fl if f.get('reachable')) / n, 2),
                'unique': round(sum(1 for f in fl if f.get('canonical_status') != 'duplicate_candidate') / n, 2),
                'files': [f['id'] for f in fl2[:MAX_FILES]],
                'why': 'Fixture: repository %s, rank %d by size on the %s side.' % (name, ci + 1, side),
            })
    return {'schema': BOARD_SCHEMA, 'cut': (graph or {}).get('cut', ''), 'rules_version': 'fixture',
            'sides': {'white': 'fixture: core repositories first', 'black': 'fixture: the rest'},
            'pieces': pieces, 'fixture': True}


def fixture_games(board):
    by_sq = {p['square']: p for p in board['pieces']}
    names = ['Opening Theorist', 'Steady Builder', 'Gambiteer', 'Fortress', 'Tactician']
    strat = ['plays central pawns first', 'develops minor pieces before anything else',
             'gives material for activity', 'castles early and waits', 'looks for captures and checks']
    players = []
    for side in ('white', 'black'):
        for i in range(5):
            players.append({'id': '%s%d' % (side[0], i + 1), 'side': side,
                            'name': '%s %s' % (side.title(), names[i]), 'strategy': 'Fixture: ' + strat[i]})
    games = []
    for seed, (w, b, res, mv) in enumerate(FIXTURE_GAMES):
        state = {sq: p for sq, p in by_sq.items()}
        moves = []
        for ply, m in enumerate(mv, 1):
            fr, to, promo = m[:2], m[2:4], m[4:] or None
            p = state.pop(fr)
            cap = state.get(to)
            if p['type'] == 'pawn' and fr[0] != to[0] and not cap:  # en passant
                cap = state.pop(to[0] + fr[1], None)
            if p['type'] == 'king' and abs(ord(fr[0]) - ord(to[0])) == 2:
                rf, rt = ('h', 'f') if to[0] == 'g' else ('a', 'd')
                state[rt + fr[1]] = state.pop(rf + fr[1])
            state[to] = p
            note = 'The %s community (%s) moves %s to %s' % (p['label'], p['role'], fr, to)
            if cap:
                note += ' and takes the %s community (%d files, %d%% unique)' % (
                    cap['label'], cap['size'], round(cap['unique'] * 100))
            mo = {'ply': ply, 'piece': p['id'], 'from': fr, 'to': to, 'capture': cap['id'] if cap else None,
                  'check': ply == len(mv) and res != '1/2-1/2', 'note': note + '.'}
            if promo:
                mo['promotion'] = 'queen'
            moves.append(mo)
        games.append({'white': w, 'black': b, 'seed': seed, 'result': res, 'moves': moves})
    table = []
    for p in players:
        row = {'player': p['id'], 'played': 0, 'won': 0, 'drawn': 0, 'lost': 0}
        for g in games:
            if p['id'] not in (g['white'], g['black']):
                continue
            row['played'] += 1
            if g['result'] == '1/2-1/2':
                row['drawn'] += 1
            elif (g['result'] == '1-0') == (p['side'] == 'white'):
                row['won'] += 1
            else:
                row['lost'] += 1
        table.append(row)
    return {'schema': GAMES_SCHEMA, 'players': players, 'games': games, 'table': table, 'fixture': True}


# ---------------------------------------------------------------- data for the page

def build_data(board, games, graph):
    graph = graph or {}
    mismatch = bool(graph) and bool(board.get('cut')) and graph.get('cut') != board.get('cut')
    roles = graph.get('roles')
    if mismatch:  # ids would point at the wrong files: keep the palette and topics, drop file links
        graph = {'roles': roles, 'topics': graph.get('topics')}
    roles = graph.get('roles') or [{'id': k, 'title': t, 'colour': c} for k, t, c in ROLES]
    sections = {s['section']: s for s in graph.get('sections') or []}
    topics = {t['id']: t['title'] for t in graph.get('topics') or []}
    gfiles = graph.get('files') or []
    files = {}
    pieces = []
    for p in board.get('pieces') or []:
        q = dict(p)
        q['files'] = list(p.get('files') or [])[:MAX_FILES]
        tcount = {}
        for fid in q['files']:
            if isinstance(fid, int) and 0 <= fid < len(gfiles):
                f = gfiles[fid]
                sec = sections.get(f.get('section'))
                url = ('../' + sec['url']) if sec and sec.get('url') else (
                    '../s/%04d.html' % f['section'] if f.get('section') else '')
                if url and f.get('block'):
                    url += '#f%d' % f['block']
                files[str(fid)] = {'t': f.get('title') or f.get('path', ''), 'r': f.get('repo', ''),
                                   'p': f.get('path', ''), 'u': url}
                tp = sec.get('topic') if sec else None
                if tp:
                    tcount[tp] = tcount.get(tp, 0) + 1
        q['topics'] = [{'id': t, 'title': topics.get(t, t), 'n': n, 'u': '../topics/%s.html' % t}
                       for t, n in sorted(tcount.items(), key=lambda kv: (-kv[1], kv[0]))]
        pieces.append(q)
    return {
        'schema': PAGE_SCHEMA, 'cut': board.get('cut') or graph.get('cut', ''),
        'board_schema': board.get('schema'), 'games_schema': games.get('schema'),
        'rules_version': board.get('rules_version', ''), 'sides': board.get('sides') or {},
        'fixture': bool(board.get('fixture') or games.get('fixture')), 'graph_mismatch': mismatch,
        'fixture_board': bool(board.get('fixture')), 'fixture_games': bool(games.get('fixture')),
        'roles': roles, 'pieces': pieces, 'reserve': board.get('reserve') or [],
        'files': files, 'players': games.get('players') or [], 'games': games.get('games') or [],
        'table': games.get('table') or [],
    }


def E(s):
    return html.escape(str(s), quote=True)


def noscript_html(data):
    rows = []
    for side in ('white', 'black'):
        ps = [p for p in data['pieces'] if p.get('side') == side]
        ps.sort(key=lambda p: (TYPES.index(p['type']) if p.get('type') in TYPES else 9, p.get('square', '')))
        rows.append('<h3>%s pieces</h3><ul>' % side.title())
        for p in ps:
            links = []
            for fid in p['files'][:5]:
                f = data['files'].get(str(fid))
                if f and f['u']:
                    links.append('<a href="%s">%s</a>' % (E(f['u']), E(f['t'])))
            tl = ['<a href="%s">%s</a>' % (E(t['u']), E(t['title'])) for t in p.get('topics', [])[:3]]
            rows.append('<li>%s %s %s on %s: <b>%s</b> (%s; %s files)%s%s</li>' % (
                GLYPH.get(p.get('type'), '?'), E(side), E(p.get('type', '')), E(p.get('square', '')),
                E(p.get('label', '')), E(p.get('role', '')), E(p.get('size', 0)),
                ('<br>files: ' + ', '.join(links)) if links else '',
                ('<br>topics: ' + ', '.join(tl)) if tl else ''))
        rows.append('</ul>')
    return ('<noscript><section class="ns"><h2>Pieces and their code communities</h2>'
            '<p>The board and the replays need JavaScript. Here is every piece, its community and where to read the code. '
            'Also see the <a href="../index.html">Explore Code topics</a>.</p>%s</section></noscript>' % ''.join(rows))


def fixture_note(data):
    what = [w for w, f in (('board', data['fixture_board']), ('games', data['fixture_games'])) if f]
    if not what:
        return ''
    return ('<p class="fixture">Preview: the real %s %s not been built yet, so this page shows a small stand-in.</p>'
            % (' and '.join(what), 'has' if what == ['board'] else 'have'))


def read_template(name):
    with open(os.path.join(TEMPLATE, name), encoding='utf-8') as fh:
        return fh.read()


def render(data):
    blob = json.dumps(data, separators=(',', ':'), ensure_ascii=False)
    blob = blob.replace('</', '<\\/').replace('<!--', '<\\!--')
    page = read_template('index.html')
    subs = {
        '{{CSS}}': read_template('chess.css'),
        '{{JS}}': read_template('chess.js'),
        '{{DATA}}': blob,
        '{{NOSCRIPT}}': noscript_html(data),
        '{{CUT}}': E(data.get('cut') or 'unknown'),
        '{{FIXTURE}}': fixture_note(data),
    }
    for k, v in subs.items():
        page = page.replace(k, v)
    return page


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--board')
    ap.add_argument('--games')
    ap.add_argument('--graph')
    ap.add_argument('--out', default=_OUT)
    a = ap.parse_args(argv)
    bpath = a.board or first_existing(DEFAULT_BOARD)
    board = load_json(bpath) if bpath and os.path.exists(bpath) else None
    gpath = a.graph or find_graph(board.get('cut') if board else None)
    graph = load_json(gpath) if gpath and os.path.exists(gpath) else None
    if board is None and graph is not None and isinstance(graph.get('edges'), list):
        # Fallback computed from build_graph (communities by label propagation), not the fixture.
        sys.path.insert(0, HERE)
        import board as board_mod  # noqa: E402
        board, bpath = board_mod.build_board(graph, ''), 'computed from build_graph'
        print('page.py: no board.json; computed the board from %s' % gpath, file=sys.stderr)
    if board is None:
        print('page.py: warning: no board.json and no build_graph.json; writing the fixture page', file=sys.stderr)
        board = fixture_board(graph)
    if board.get('schema') != BOARD_SCHEMA:
        sys.exit('board schema %r, expected %r' % (board.get('schema'), BOARD_SCHEMA))
    gmpath = a.games or first_existing(DEFAULT_GAMES)
    if gmpath and os.path.exists(gmpath):
        games = load_json(gmpath)
    else:
        print('page.py: warning: no games.json (run tournament.py); using the fixture games', file=sys.stderr)
        games, gmpath = fixture_games(board), None
    if games.get('schema') != GAMES_SCHEMA:
        sys.exit('games schema %r, expected %r' % (games.get('schema'), GAMES_SCHEMA))
    data = build_data(board, games, graph)
    if data['graph_mismatch']:
        print('warning: graph cut %s != board cut %s; file links left out' % (graph.get('cut'), board.get('cut')),
              file=sys.stderr)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, 'index.html'), 'w', encoding='utf-8') as fh:
        fh.write(render(data))
    with open(os.path.join(a.out, 'data.json'), 'w', encoding='utf-8') as fh:
        json.dump(data, fh, separators=(',', ':'), ensure_ascii=False)
    print('wrote %s (%d pieces, %d games, board=%s, games=%s, graph=%s)' % (
        os.path.join(a.out, 'index.html'), len(data['pieces']), len(data['games']),
        bpath or 'fixture', gmpath or 'fixture', gpath or 'none'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
