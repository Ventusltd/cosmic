"""Tests for players.py, tournament.py and furnace.py: determinism, legality, table sums, furnace agreement.

    python -m pytest tools/explore/chess/test_players.py -q
Uses the board.json tournament.find_board() picks (CHESS_BOARD env var first). If /tmp/vk/5/games.json
(or $CHESS_GAMES) exists, the full tournament output is replayed and checked as well.
"""
import json
import os
import random
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import furnace as fz  # noqa: E402
import players as pl  # noqa: E402
import rules  # noqa: E402
import tournament as tn  # noqa: E402



def _board():
    """The board tournament.find_board() picks; on a clean machine (CI) one built by board.py from a synthetic graph."""
    try:
        return tn.find_board()
    except SystemExit:
        import tempfile
        import board as B
        from test_board import synthetic_graph
        p = os.path.join(tempfile.mkdtemp(), 'board.json')
        with open(p, 'w') as fh:
            json.dump(B.build_board(synthetic_graph(), ''), fh)
        return p


BOARD = _board()
PIECES = json.load(open(BOARD))['pieces']
BY_ID = {p['id']: p for p in PIECES}
PROMO = {'queen': 'q', 'rook': 'r', 'bishop': 'b', 'knight': 'n'}


@pytest.fixture(scope='module')
def small():
    """First 4 pairings (w1 v b1..b4, includes the depth-3 Deep Diff), short ply cap."""
    return tn.run(BOARD, ply_cap=40, only=4)


def replay(game):
    """Replay a games.json game through rules.py; every move must be legal and its fields true."""
    bd = rules.Board(track_ids=True)
    for mv in game['moves']:
        frm = mv['from']
        assert bd.id_at(frm) == mv['piece']
        m = bd.parse_uci(frm + mv['to'] + PROMO.get(mv.get('promotion'), ''))   # raises if illegal
        rec = bd.move_record(m)
        assert rec['capture'] == mv['capture'] and rec['check'] == mv['check']
        bd.push(m)
        assert mv['note']
    return bd


def check_doc(doc):
    assert doc['schema'] == 'explore-chess-games-v1'
    ids = {p['id'] for p in doc['players']}
    assert len(ids) == 10
    for g in doc['games']:
        bd = replay(g)
        assert [m['ply'] for m in g['moves']] == list(range(1, len(g['moves']) + 1))
        out = bd.outcome()
        if g['reason'] == 'checkmate':
            assert out == (g['result'], 'checkmate')
        elif g['reason'].startswith('ply cap'):
            assert len(g['moves']) == doc['meta']['ply_cap'] and out is None
            assert tn.adjudicate(bd) == (g['result'], g['reason'])
        else:
            assert out == (g['result'], g['reason'])
    rows = {r['player']: r for r in doc['table']}
    assert set(rows) == ids
    for r in rows.values():
        assert r['played'] == r['won'] + r['drawn'] + r['lost']
        assert r['points'] == r['won'] + 0.5 * r['drawn']
    n = len(doc['games'])
    assert sum(r['played'] for r in rows.values()) == 2 * n
    assert sum(r['won'] for r in rows.values()) == sum(r['lost'] for r in rows.values())
    assert sum(r['won'] for r in rows.values()) == sum(g['result'] != '1/2-1/2' for g in doc['games'])
    assert sum(r['drawn'] for r in rows.values()) == 2 * sum(g['result'] == '1/2-1/2' for g in doc['games'])
    for pid, r in rows.items():
        assert r['played'] == sum(pid in (g['white'], g['black']) for g in doc['games'])


def test_roster():
    ros = pl.roster(PIECES)
    assert [p.side for p in ros].count('white') == 5 and [p.side for p in ros].count('black') == 5
    assert len({p.name for p in ros}) == 10 and len({p.id for p in ros}) == 10
    assert all(p.strategy and '\n' not in p.strategy for p in ros)
    assert {p.depth for p in ros} == {1, 2, 3}


def test_small_tournament_legal_and_sums(small):
    check_doc(small)


def test_determinism_by_seed(small):
    again = tn.run(BOARD, ply_cap=40, only=4)
    strip = lambda d: [(g['seed'], [(m['from'], m['to']) for m in g['moves']], g['result']) for g in d['games']]  # noqa
    assert strip(small) == strip(again)
    assert [g['seed'] for g in small['games']] == [1, 2, 3, 4]


def test_seed_changes_opening():
    ros = {p.id: p for p in pl.roster(PIECES)}
    lines = {tuple((m['from'], m['to']) for m in tn.play(ros['w2'], ros['b4'], s, BY_ID, 6)['moves'])
             for s in range(1, 9)}
    assert len(lines) > 1


def test_mate_in_one_is_found():
    """Every player takes an immediate mate (terminal positions come from rules.outcome)."""
    for p in pl.roster(PIECES):
        bd = rules.Board('6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1')
        bd.ids = [None] * 128
        bd.side = 1 if p.side == 'white' else -1
        if bd.side == -1:
            bd.set_fen('r5k1/5ppp/8/8/8/8/5PPP/6K1 b - - 0 1')
            bd.ids = [None] * 128
        m = p.choose(bd, random.Random(0), 5)
        bd.push(m)
        assert bd.is_checkmate(), (p.id, rules.Board.uci(m))


def test_furnace_matches_reference_on_random_positions():
    rng = random.Random(5)
    f = fz.Furnace(PIECES)
    idx = dict(f.index)
    codes, ids = [], []
    for g in range(60):
        bd = rules.Board(track_ids=True)
        for _ in range(rng.randrange(0, 80)):
            legal = bd.legal_moves()
            if not legal:
                break
            bd.push(rng.choice(legal))
        codes.append([bd.b[s] for s in rules.SQUARES])
        ids.append([idx[bd.ids[s]] if bd.b[s] else fz.EMPTY_ID for s in rules.SQUARES])
    F = f.to_host(f.features(*f.encode(codes, ids)))
    ref = np.array([fz.reference_features(PIECES, codes[i], ids[i]) for i in range(len(codes))])
    assert np.abs(F - ref).max() < 1e-9
    W = np.stack([p.w for p in pl.roster(PIECES)], 1)               # all ten players in one product
    assert np.allclose(f.score(*f.encode(codes, ids), W), ref @ W)


def test_notes_use_board_labels(small):
    for g in small['games']:
        for m in g['moves']:
            assert BY_ID[m['piece']]['label'] in m['note']
            if m['capture']:
                assert BY_ID[m['capture']]['label'] in m['note']


GAMES = os.environ.get('CHESS_GAMES', '/tmp/vk/5/games.json')


@pytest.mark.skipif(not os.path.exists(GAMES), reason='no full tournament output')
def test_full_tournament_output():
    doc = json.load(open(GAMES))
    check_doc(doc)
    n_pairs = 25 * (2 if doc['meta']['both_colours'] else 1)
    assert len(doc['games']) == n_pairs
    assert len({(g['white'], g['black']) for g in doc['games']}) == n_pairs
