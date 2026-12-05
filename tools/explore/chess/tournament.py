#!/usr/bin/env python3
"""Code chess tournament: every white player against every black player, fixed seeds -> games.json.

  python tournament.py --board board.json --out games.json [--both-colours] [--ply-cap 160]

Game k (white i, black j, 0-based) uses seed 1 + 5*i + j (with --both-colours the reversed games use
seed 101 + 5*i + j, the black-roster player taking white). A game ends by rules.outcome() (checkmate,
stalemate, insufficient material, threefold repetition, fifty-move rule) or at the ply cap, where it
is adjudicated on plain material (pawn 1, knight 3, bishop 3, rook 5, queen 9): a lead of
ADJUDICATE_MARGIN or more wins, anything less is a draw. Writes games.json per CONTRACT.md
(explore-chess-games-v1) plus a `meta` block (settings, runtime, furnace calls).
"""
import argparse
import json
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import players as pl  # noqa: E402
import rules  # noqa: E402

PLY_CAP = 160
ADJUDICATE_MARGIN = 3
PLAIN = (0, 1, 3, 3, 5, 9, 0)
BOARD_CANDIDATES = (os.environ.get('CHESS_BOARD', ''),
                    os.path.join(os.environ.get('EXTRA_OUT') or '.', 'board.json'), 'board.json')


def find_board():
    for p in BOARD_CANDIDATES:
        if p and os.path.exists(p):
            return p
    raise SystemExit('tournament.py: no board.json found (tried %s); run board.py first or pass --board'
                     % ', '.join(p for p in BOARD_CANDIDATES if p))


def adjudicate(bd):
    bal = sum((1 if p > 0 else -1) * PLAIN[abs(p)] for p in (bd.b[s] for s in rules.SQUARES) if p)
    if bal >= ADJUDICATE_MARGIN:
        return '1-0', 'ply cap: white ahead by %d on material' % bal
    if bal <= -ADJUDICATE_MARGIN:
        return '0-1', 'ply cap: black ahead by %d on material' % -bal
    return '1/2-1/2', 'ply cap: material within %d' % (ADJUDICATE_MARGIN - 1)


def play(white, black, seed, by_id, ply_cap=PLY_CAP):
    bd = rules.Board(track_ids=True)
    rng = random.Random(seed)
    moves, own = [], {1: 0, -1: 0}
    result = None
    while result is None:
        if len(moves) >= ply_cap:
            result = adjudicate(bd)
            break
        side = bd.side
        p = white if side == 1 else black
        m = p.choose(bd, rng, own[side])
        legal = bd.legal_moves()
        assert m in legal
        rec = bd.move_record(m, legal)
        own[side] += 1
        bd.push(m)
        result = bd.outcome()
        mate = bool(result and result[1] == 'checkmate')
        moves.append({'ply': len(moves) + 1, 'piece': rec['piece'], 'from': rec['from'], 'to': rec['to'],
                      'capture': rec['capture'], 'check': rec['check'], 'san': rec['san'],
                      'promotion': rec['promotion'], 'note': pl.note(rec, by_id, mate)})
    return {'white': white.id, 'black': black.id, 'seed': seed, 'result': result[0], 'reason': result[1],
            'plies': len(moves), 'moves': moves}


def table(games, roster):
    rows = {p.id: {'player': p.id, 'played': 0, 'won': 0, 'drawn': 0, 'lost': 0} for p in roster}
    for g in games:
        for pid, colour in ((g['white'], '1-0'), (g['black'], '0-1')):
            r = rows[pid]
            r['played'] += 1
            if g['result'] == '1/2-1/2':
                r['drawn'] += 1
            elif g['result'] == colour:
                r['won'] += 1
            else:
                r['lost'] += 1
    for r in rows.values():
        r['points'] = r['won'] + 0.5 * r['drawn']
    return [rows[p.id] for p in roster]


def run(board_path, both=False, ply_cap=PLY_CAP, only=None, log=None):
    board = json.load(open(board_path))
    pieces = board['pieces']
    by_id = {p['id']: p for p in pieces}
    roster = pl.roster(pieces)
    whites = [p for p in roster if p.side == 'white']
    blacks = [p for p in roster if p.side == 'black']
    pairs = [(wp, bp, 1 + 5 * i + j) for i, wp in enumerate(whites) for j, bp in enumerate(blacks)]
    if both:
        pairs += [(bp, wp, 101 + 5 * i + j) for i, wp in enumerate(whites) for j, bp in enumerate(blacks)]
    if only is not None:
        pairs = pairs[:only]
    t0 = time.perf_counter()
    games = []
    for wp, bp, seed in pairs:
        g0 = time.perf_counter()
        games.append(play(wp, bp, seed, by_id, ply_cap))
        if log:
            g = games[-1]
            print('%s v %s seed %d: %s (%s, %d plies) %.1fs' % (g['white'], g['black'], seed, g['result'],
                  g['reason'], g['plies'], time.perf_counter() - g0), file=log, flush=True)
    f = roster[0].fz
    return {'schema': 'explore-chess-games-v1',
            'players': [p.info() for p in roster],
            'games': games,
            'table': table(games, roster),
            'meta': {'board': os.path.abspath(board_path), 'board_cut': board.get('cut'),
                     'board_stub': bool(board.get('stub')), 'rules_version': rules.RULES_VERSION,
                     'ply_cap': ply_cap, 'adjudicate_margin': ADJUDICATE_MARGIN, 'both_colours': both,
                     'runtime_s': round(time.perf_counter() - t0, 1),
                     'furnace': {'backend': f.xp.__name__, 'calls': f.calls, 'positions': f.positions}}}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--board', default=None)
    ap.add_argument('--out', default=os.path.join(os.environ.get('EXTRA_OUT') or '.', 'games.json'))
    ap.add_argument('--both-colours', action='store_true')
    ap.add_argument('--ply-cap', type=int, default=PLY_CAP)
    ap.add_argument('--games', type=int, default=None, help='only the first N games (smoke runs)')
    a = ap.parse_args(argv)
    if a.board and not os.path.isfile(a.board):
        sys.exit('tournament.py: --board %r does not exist; run board.py first' % a.board)
    doc = run(a.board or find_board(), a.both_colours, a.ply_cap, a.games, log=sys.stderr)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, 'w') as fh:
        json.dump(doc, fh, indent=1)
    names = {p['id']: p['name'] for p in doc['players']}
    for r in doc['table']:
        print('%-3s %-15s P%-3d W%-3d D%-3d L%-3d %.1f' % (r['player'], names[r['player']], r['played'], r['won'],
                                                           r['drawn'], r['lost'], r['points']))
    print('runtime %.1fs, furnace %s' % (doc['meta']['runtime_s'], doc['meta']['furnace']))


if __name__ == '__main__':
    main()
