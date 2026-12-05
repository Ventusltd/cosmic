#!/usr/bin/env python3
"""Tests for chess/rules.py (unittest). Run: python -m unittest tools/explore/chess/test_rules.py"""
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rules as R  # noqa: E402

KIWIPETE = 'r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1'
POS3 = '8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1'
POS4 = 'r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1'
POS5 = 'rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8'


def play(board, *ucis):
    for u in ucis:
        board.push_uci(u)
    return board


class Perft(unittest.TestCase):
    def test_start(self):
        b = R.Board()
        for d, n in enumerate((20, 400, 8902, 197281), 1):
            self.assertEqual(b.perft(d), n, 'depth %d' % d)
        self.assertEqual(b.fen(), R.START_FEN)

    def test_kiwipete(self):
        b = R.Board(KIWIPETE)
        for d, n in enumerate((48, 2039, 97862), 1):
            self.assertEqual(b.perft(d), n, 'depth %d' % d)

    def test_more_positions(self):
        self.assertEqual(R.Board(POS3).perft(4), 43238)
        self.assertEqual(R.Board(POS4).perft(3), 9467)
        self.assertEqual(R.Board(POS5).perft(3), 62379)

    def test_legal_moves_match_perft1(self):
        for fen in (R.START_FEN, KIWIPETE, POS3, POS4, POS5):
            b = R.Board(fen)
            self.assertEqual(len(b.legal_moves()), b.perft(1))

    def test_pin_aware_generator(self):
        # legal_moves() skips make/unmake for safe moves; count trees with it against known perft values
        def count(b, d):
            if d == 1:
                return len(b.legal_moves())
            n = 0
            for m in b.legal_moves():
                b._make(m)
                n += count(b, d - 1)
                b._unmake()
            return n
        self.assertEqual(count(R.Board(KIWIPETE), 3), 97862)
        self.assertEqual(count(R.Board(POS3), 4), 43238)
        self.assertEqual(count(R.Board(POS4), 3), 9467)
        self.assertEqual(count(R.Board(POS5), 3), 62379)

    def test_speed(self):
        t = time.time()
        R.Board().perft(3)
        self.assertLess(time.time() - t, 2.0)


class Fen(unittest.TestCase):
    def test_round_trip(self):
        for fen in (R.START_FEN, KIWIPETE, POS3, POS4, POS5, '4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 3',
                    '8/8/8/8/8/8/8/K6k b - - 99 120'):
            self.assertEqual(R.Board(fen).fen(), fen)

    def test_push_pop_restores(self):
        b = R.Board(KIWIPETE)
        for m in b.legal_moves():
            b.push(m)
            b.pop()
            self.assertEqual(b.fen(), KIWIPETE)

    def test_counters(self):
        b = play(R.Board(), 'e2e4')
        self.assertEqual(b.fen(), 'rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1')
        play(b, 'g8f6', 'g1f3')
        self.assertEqual(b.fen().split()[-2:], ['2', '2'])

    def test_bad_fen(self):
        for bad in ('', '8/8/8 w - - 0 1', 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBN w KQkq - 0 1',
                    '8/8/8/8/8/8/8/8 w - - 0 1', 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR x KQkq - 0 1'):
            with self.assertRaises((ValueError, KeyError, IndexError)):
                R.Board(bad)


class SpecialMoves(unittest.TestCase):
    def test_castling_both_sides(self):
        b = R.Board('r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1')
        sans = sorted(b.san(m) for m in b.legal_moves() if m[3] == R.CASTLE)
        self.assertEqual(sans, ['O-O', 'O-O-O'])
        play(b, 'e1g1')
        self.assertEqual(b.fen(), 'r3k2r/8/8/8/8/8/8/R4RK1 b kq - 1 1')
        play(b, 'e8c8')
        self.assertEqual(b.fen(), '2kr3r/8/8/8/8/8/8/R4RK1 w - - 2 2')

    def test_castling_blocked_by_attack(self):
        # f1 attacked by the bishop on c4: no O-O; d1 free and unattacked: O-O-O allowed
        b = R.Board('4k3/8/8/8/2b5/8/8/R3K2R w KQ - 0 1')
        self.assertEqual([b.san(m) for m in b.legal_moves() if m[3] == R.CASTLE], ['O-O-O'])
        # in check: no castling at all
        b = R.Board('4k3/8/8/8/8/8/4r3/R3K2R w KQ - 0 1')
        self.assertFalse([m for m in b.legal_moves() if m[3] == R.CASTLE])
        # b1 attacked does not stop O-O-O (only the king's path matters)
        b = R.Board('4k3/8/8/8/8/8/8/Rn2K3 w Q - 0 1')
        self.assertFalse([m for m in b.legal_moves() if m[3] == R.CASTLE])  # b1 occupied
        b = R.Board('1r2k3/8/8/8/8/8/8/R3K3 w Q - 0 1')
        self.assertEqual([b.san(m) for m in b.legal_moves() if m[3] == R.CASTLE], ['O-O-O'])

    def test_castling_rights_lost(self):
        b = play(R.Board('r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1'), 'h1h8')
        self.assertEqual(b.fen().split()[2], 'Qq')  # white h-rook moved and took the black h-rook
        b = play(R.Board('r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1'), 'e1e2')
        self.assertEqual(b.fen().split()[2], 'kq')

    def test_en_passant(self):
        b = play(R.Board(), 'e2e4', 'a7a6', 'e4e5', 'd7d5')
        ep = [m for m in b.legal_moves() if m[3] == R.EP]
        self.assertEqual([b.san(m) for m in ep], ['exd6'])
        b.push(ep[0])
        self.assertIsNone(b.piece_at('d5'))
        self.assertEqual(b.piece_at('d6'), ('white', 'pawn'))
        b.pop()
        self.assertEqual(b.piece_at('d5'), ('black', 'pawn'))
        # only on the very next ply
        play(b, 'a2a3', 'a6a5')
        self.assertFalse([m for m in b.legal_moves() if m[3] == R.EP])

    def test_en_passant_pinned(self):
        # capturing en passant would expose the white king on the 5th rank
        b = R.Board('8/8/8/K2pP2r/8/8/8/7k w - d6 0 1')
        self.assertFalse([m for m in b.legal_moves() if m[3] == R.EP])

    def test_promotion(self):
        b = R.Board('8/4P1k1/8/8/8/8/8/4K3 w - - 0 1')
        promos = sorted(b.uci(m) for m in b.legal_moves() if m[2])
        self.assertEqual(promos, ['e7e8b', 'e7e8n', 'e7e8q', 'e7e8r'])
        m = b.parse_uci('e7e8q')
        self.assertEqual(b.san(m), 'e8=Q')
        b.push(m)
        self.assertEqual(b.piece_at('e8'), ('white', 'queen'))
        b.pop()
        self.assertEqual(b.piece_at('e7'), ('white', 'pawn'))
        b = R.Board('3r2k1/4P3/8/8/8/8/8/4K3 w - - 0 1')
        self.assertEqual(b.san(b.parse_uci('e7d8q')), 'exd8=Q+')


class GameEnd(unittest.TestCase):
    def test_fools_mate(self):
        b = play(R.Board(), 'f2f3', 'e7e5', 'g2g4')
        m = b.parse_uci('d8h4')
        self.assertEqual(b.san(m), 'Qh4#')
        b.push(m)
        self.assertTrue(b.is_checkmate())
        self.assertEqual(b.outcome(), ('0-1', 'checkmate'))

    def test_stalemate(self):
        b = R.Board('7k/5Q2/6K1/8/8/8/8/8 b - - 0 1')
        self.assertTrue(b.is_stalemate())
        self.assertEqual(b.outcome(), ('1/2-1/2', 'stalemate'))

    def test_threefold(self):
        b = R.Board()
        for _ in range(2):
            play(b, 'g1f3', 'g8f6', 'f3g1', 'f6g8')
        self.assertTrue(b.is_threefold())
        self.assertEqual(b.outcome(), ('1/2-1/2', 'threefold repetition'))
        self.assertIsNone(b.outcome(claim_draw=False))
        b.pop()
        self.assertFalse(b.is_threefold())

    def test_threefold_ignores_impossible_en_passant(self):
        # after 1.e4 the e3 square is in the FEN but no capture is possible: same position as later
        b = play(R.Board(), 'e2e4', 'g8f6', 'g1f3', 'f6g8', 'f3g1', 'g8f6', 'g1f3', 'f6g8', 'f3g1')
        self.assertTrue(b.is_threefold())

    def test_fifty_moves(self):
        b = R.Board('8/8/8/8/8/8/R7/K6k w - - 99 80')
        self.assertIsNone(b.outcome())
        play(b, 'a2b2')
        self.assertTrue(b.is_fifty_moves())
        self.assertEqual(b.outcome(), ('1/2-1/2', 'fifty-move rule'))

    def test_mate_beats_fifty(self):
        b = R.Board('7k/8/6K1/8/8/8/8/R7 w - - 99 80')
        play(b, 'a1a8')
        self.assertEqual(b.outcome(), ('1-0', 'checkmate'))

    def test_insufficient(self):
        for fen, dead in (('8/8/8/8/8/8/8/K6k w - - 0 1', True), ('8/8/8/8/8/8/8/KN5k w - - 0 1', True),
                          ('8/8/8/8/8/8/8/KB4bk w - - 0 1', False), ('8/8/8/8/8/8/8/KB3b1k w - - 0 1', True),
                          ('8/8/8/8/8/8/8/KNN4k w - - 0 1', False), ('8/8/8/8/8/8/8/KP5k w - - 0 1', False)):
            self.assertEqual(R.Board(fen).is_insufficient_material(), dead, fen)


class SanAndIds(unittest.TestCase):
    def test_disambiguation(self):
        b = R.Board('4k3/8/8/8/8/8/8/R4RK1 w - - 0 1')
        self.assertEqual(b.san(b.parse_uci('a1d1')), 'Rad1')
        b = R.Board('4k3/8/8/8/8/8/8/R3K2R w - - 0 1')
        self.assertEqual(b.san(b.parse_uci('a1d1')), 'Rd1')  # the h1 rook is blocked by the king
        b = R.Board('4k3/8/8/8/R7/8/8/R3K3 w - - 0 1')
        self.assertEqual(b.san(b.parse_uci('a1a2')), 'R1a2')
        b = R.Board('k7/8/8/8/8/2Q1Q3/8/2Q1K3 w - - 0 1')
        self.assertEqual(b.san(b.parse_uci('c3d2')), 'Qc3d2')

    def test_start_ids(self):
        ids = R.start_piece_ids()
        self.assertEqual(len(ids), 32)
        self.assertEqual(len(set(ids.values())), 32)
        self.assertEqual((ids['e1'], ids['d8'], ids['a1'], ids['g8'], ids['e2']), ('w-k', 'b-q', 'w-r-a', 'b-n-g', 'w-p-e'))

    def test_id_tracking(self):
        b = play(R.Board(track_ids=True), 'e2e4', 'd7d5')
        rec = b.move_record(b.parse_uci('e4d5'))
        self.assertEqual({k: rec[k] for k in ('piece', 'from', 'to', 'capture', 'check', 'san')},
                         {'piece': 'w-p-e', 'from': 'e4', 'to': 'd5', 'capture': 'b-p-d', 'check': False, 'san': 'exd5'})
        play(b, 'e4d5', 'g8f6', 'g1f3', 'e7e6', 'f1e2', 'f8e7')
        b.push_uci('e1g1')
        self.assertEqual((b.id_at('g1'), b.id_at('f1')), ('w-k', 'w-r-h'))
        b.pop()
        self.assertEqual((b.id_at('e1'), b.id_at('h1'), b.id_at('f1')), ('w-k', 'w-r-h', None))
        b = play(R.Board(track_ids=True), 'e2e4', 'a7a6', 'e4e5', 'd7d5')
        self.assertEqual(b.move_record(b.parse_uci('e5d6'))['capture'], 'b-p-d')

    def test_random_games_consistent(self):
        # deterministic pseudo-random playouts: push/pop and ids stay consistent with the board
        import random
        rng = random.Random(7)
        for _ in range(20):
            b = R.Board(track_ids=True)
            fens = [b.fen()]
            while b.outcome() is None and len(fens) < 300:
                legal = b.legal_moves()
                brute = []
                for m in b.pseudo_moves():
                    b._make(m)
                    if not b.in_check(-b.side):
                        brute.append(m)
                    b._unmake()
                self.assertEqual(sorted(legal), sorted(brute))
                b.push(rng.choice(legal))
                fens.append(b.fen())
                for sq in R.SQUARES:
                    self.assertEqual(bool(b.b[sq]), b.ids[sq] is not None)
            while b.stack:
                self.assertEqual(b.fen(), fens.pop())
                b.pop()
            self.assertEqual(b.fen(), R.START_FEN)


if __name__ == '__main__':
    unittest.main()
