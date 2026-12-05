#!/usr/bin/env python3
"""Chess rules engine in pure Python (no dependencies): chess-rules-v1.

Board: 0x88 mailbox (128 cells, square = rank * 16 + file, a1 = 0, h8 = 119); off-board test is
`sq & 0x88`. Pieces are small ints: pawn 1, knight 2, bishop 3, rook 4, queen 5, king 6; white
positive, black negative, empty 0.

Rules implemented (FIDE Laws of Chess): all piece moves, castling (rights, empty path, king not in,
through or into check), en passant (only on the ply right after the double push), promotion to
Q/R/B/N, check, checkmate, stalemate, threefold repetition (same placement, side to move, castling
rights and en passant possibility, which counts only if an en passant capture is actually legal),
fifty-move rule (100 plies without a pawn move or capture), and dead positions by insufficient
material (K v K, K+minor v K, K+B v K+B with bishops on one colour). FEN in and out, SAN and UCI out.

Move = tuple (from_sq, to_sq, promo, flag); promo is a positive piece code or 0; flag is NORMAL,
DOUBLE (pawn two-step), EP (en passant) or CASTLE. Legal generation: pseudo-legal moves; a move that
could expose the king (side in check, king move, en passant, pinned piece) is made and unmade and kept
only if the king is then safe; all others are legal outright. legal_moves() is cached per position
between push/pop. Speed (CPython 3.13): perft(4) from the start in about 0.5 s; random playouts with
outcome() checks at about 5,000 plies per second (roughly 0.05 s per game).

Optional piece identity tracking (`Board(track_ids=True)` from the standard start) follows every
piece from its starting square, with ids shared with board.json: side letter + piece letter
(+ starting file for rooks, bishops, knights and pawns), e.g. "w-k", "b-q", "w-r-a", "w-p-e".
A promoted pawn keeps its id. `move_record(m)` returns the games.json move fields for a move.

Validated by perft (see test_rules.py): start position 20 / 400 / 8902 / 197281 (depth 1-4),
Kiwipete 48 / 2039 / 97862 (depth 1-3), plus the standard positions 3-5 of the perft suite.
"""
RULES_VERSION = 'chess-rules-v1'

PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING = 1, 2, 3, 4, 5, 6
WHITE, BLACK = 1, -1
NORMAL, DOUBLE, EP, CASTLE = 0, 1, 2, 3
PIECE_NAMES = {1: 'pawn', 2: 'knight', 3: 'bishop', 4: 'rook', 5: 'queen', 6: 'king'}
PIECE_LETTERS = {1: 'p', 2: 'n', 3: 'b', 4: 'r', 5: 'q', 6: 'k'}
LETTER_PIECE = {v: k for k, v in PIECE_LETTERS.items()}
START_FEN = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1'

SQUARES = tuple(r * 16 + f for r in range(8) for f in range(8))
KNIGHT_D = (33, 31, 18, 14, -33, -31, -18, -14)
KING_D = (1, -1, 16, -16, 15, 17, -15, -17)
BISHOP_D = (15, 17, -15, -17)
ROOK_D = (1, -1, 16, -16)
SLIDES = {BISHOP: BISHOP_D, ROOK: ROOK_D, QUEEN: KING_D}
# castling rights bits and the mask applied when a move touches a square
WK, WQ, BK, BQ = 1, 2, 4, 8
CR_MASK = [15] * 128
CR_MASK[4], CR_MASK[7], CR_MASK[0] = 15 & ~(WK | WQ), 15 & ~WK, 15 & ~WQ
CR_MASK[116], CR_MASK[119], CR_MASK[112] = 15 & ~(BK | BQ), 15 & ~BK, 15 & ~BQ


def sq_name(sq):
    return 'abcdefgh'[sq & 7] + str((sq >> 4) + 1)


def sq_parse(name):
    f, r = 'abcdefgh'.index(name[0]), int(name[1]) - 1
    if not 0 <= r < 8:
        raise ValueError('bad square %r' % name)
    return r * 16 + f


def square_colour(sq):
    """0 dark, 1 light (a1 is dark)."""
    return ((sq >> 4) + (sq & 7)) & 1


def start_piece_ids():
    """{square name: piece id} for the standard start; shared with board.json."""
    ids = {}
    back = 'rnbqkbnr'
    for side, rank, prank in (('w', 1, 2), ('b', 8, 7)):
        for i, f in enumerate('abcdefgh'):
            letter = back[i]
            ids[f + str(rank)] = '%s-%s' % (side, letter) if letter in 'kq' else '%s-%s-%s' % (side, letter, f)
            ids[f + str(prank)] = '%s-p-%s' % (side, f)
    return ids


class Board:
    __slots__ = ('b', 'side', 'castling', 'ep', 'halfmove', 'fullmove', 'kings', 'stack', 'keys', 'rep', 'ids', '_cache')

    def __init__(self, fen=START_FEN, track_ids=False):
        self.set_fen(fen)
        if track_ids:
            if fen.split()[0] != START_FEN.split()[0]:
                raise ValueError('piece ids are defined only from the standard start position')
            self.ids = [None] * 128
            for name, pid in start_piece_ids().items():
                self.ids[sq_parse(name)] = pid

    # ---------------------------------------------------------------- FEN
    def set_fen(self, fen):
        parts = fen.split()
        if len(parts) == 4:
            parts += ['0', '1']
        if len(parts) != 6:
            raise ValueError('FEN needs 6 fields: %r' % fen)
        place, side, cas, ep, half, full = parts
        rows = place.split('/')
        if len(rows) != 8:
            raise ValueError('FEN placement needs 8 ranks')
        b = [0] * 128
        kings = [None, None, None]
        for i, row in enumerate(rows):
            r, f = 7 - i, 0
            for ch in row:
                if ch.isdigit():
                    f += int(ch)
                else:
                    if ch.lower() not in LETTER_PIECE or f > 7:
                        raise ValueError('bad FEN rank %r' % row)
                    p = LETTER_PIECE[ch.lower()] * (WHITE if ch.isupper() else BLACK)
                    b[r * 16 + f] = p
                    if abs(p) == KING:
                        kings[(p > 0) * 2] = r * 16 + f
                    f += 1
            if f != 8:
                raise ValueError('bad FEN rank %r' % row)
        if kings[0] is None or kings[2] is None:
            raise ValueError('FEN needs one king per side')
        if side not in ('w', 'b'):
            raise ValueError('bad side to move %r' % side)
        self.b, self.kings = b, kings
        self.side = WHITE if side == 'w' else BLACK
        self.castling = 0 if cas == '-' else sum({'K': WK, 'Q': WQ, 'k': BK, 'q': BQ}[c] for c in cas)
        self.ep = -1 if ep == '-' else sq_parse(ep)
        self.halfmove, self.fullmove = int(half), int(full)
        self.ids = None  # identities are defined only from the standard start (see __init__)
        self.stack = []
        self.keys = []
        self.rep = {}
        self._cache = None
        self._record_key()

    def fen(self):
        rows = []
        for r in range(7, -1, -1):
            row, empty = '', 0
            for f in range(8):
                p = self.b[r * 16 + f]
                if not p:
                    empty += 1
                    continue
                if empty:
                    row, empty = row + str(empty), 0
                ch = PIECE_LETTERS[abs(p)]
                row += ch.upper() if p > 0 else ch
            rows.append(row + (str(empty) if empty else ''))
        cas = ''.join(c for c, bit in (('K', WK), ('Q', WQ), ('k', BK), ('q', BQ)) if self.castling & bit) or '-'
        ep = sq_name(self.ep) if self.ep >= 0 else '-'
        return '%s %s %s %s %d %d' % ('/'.join(rows), 'w' if self.side == WHITE else 'b', cas, ep,
                                      self.halfmove, self.fullmove)

    def copy(self):
        c = Board.__new__(Board)
        c.b, c.side, c.castling, c.ep = self.b[:], self.side, self.castling, self.ep
        c.halfmove, c.fullmove, c.kings = self.halfmove, self.fullmove, self.kings[:]
        c.stack, c.keys, c.rep = self.stack[:], self.keys[:], dict(self.rep)
        c.ids = self.ids[:] if self.ids is not None else None
        c._cache = self._cache
        return c

    # ---------------------------------------------------------------- attacks
    def attacked(self, sq, by):
        """True if side `by` attacks square sq."""
        b = self.b
        if by == WHITE:
            for s in (sq - 15, sq - 17):
                if not s & 0x88 and b[s] == PAWN:
                    return True
        else:
            for s in (sq + 15, sq + 17):
                if not s & 0x88 and b[s] == -PAWN:
                    return True
        kn, kg = KNIGHT * by, KING * by
        for d in KNIGHT_D:
            s = sq + d
            if not s & 0x88 and b[s] == kn:
                return True
        for d in KING_D:
            s = sq + d
            if not s & 0x88 and b[s] == kg:
                return True
        bi, ro, qu = BISHOP * by, ROOK * by, QUEEN * by
        for d in BISHOP_D:
            s = sq + d
            while not s & 0x88:
                p = b[s]
                if p:
                    if p == bi or p == qu:
                        return True
                    break
                s += d
        for d in ROOK_D:
            s = sq + d
            while not s & 0x88:
                p = b[s]
                if p:
                    if p == ro or p == qu:
                        return True
                    break
                s += d
        return False

    def in_check(self, side=None):
        side = self.side if side is None else side
        return self.attacked(self.kings[side + 1], -side)

    # ---------------------------------------------------------------- generation
    def pseudo_moves(self):
        b, side = self.b, self.side
        out = []
        add = out.append
        fwd = 16 * side
        start_rank, promo_rank = (1, 7) if side == WHITE else (6, 0)
        for frm in SQUARES:
            p = b[frm]
            if not p or (p > 0) != (side > 0):
                continue
            t = p * side
            if t == PAWN:
                to = frm + fwd
                if not to & 0x88 and not b[to]:
                    if to >> 4 == promo_rank:
                        for pr in (QUEEN, ROOK, BISHOP, KNIGHT):
                            add((frm, to, pr, NORMAL))
                    else:
                        add((frm, to, 0, NORMAL))
                        if frm >> 4 == start_rank and not b[to + fwd]:
                            add((frm, to + fwd, 0, DOUBLE))
                for to in (frm + fwd - 1, frm + fwd + 1):
                    if to & 0x88:
                        continue
                    q = b[to]
                    if q and (q > 0) != (side > 0):
                        if to >> 4 == promo_rank:
                            for pr in (QUEEN, ROOK, BISHOP, KNIGHT):
                                add((frm, to, pr, NORMAL))
                        else:
                            add((frm, to, 0, NORMAL))
                    elif to == self.ep:
                        add((frm, to, 0, EP))
            elif t == KNIGHT or t == KING:
                for d in (KNIGHT_D if t == KNIGHT else KING_D):
                    to = frm + d
                    if to & 0x88:
                        continue
                    q = b[to]
                    if not q or (q > 0) != (side > 0):
                        add((frm, to, 0, NORMAL))
            else:
                for d in SLIDES[t]:
                    to = frm + d
                    while not to & 0x88:
                        q = b[to]
                        if not q:
                            add((frm, to, 0, NORMAL))
                        else:
                            if (q > 0) != (side > 0):
                                add((frm, to, 0, NORMAL))
                            break
                        to += d
        # castling
        cr = self.castling
        if side == WHITE and cr & (WK | WQ):
            if cr & WK and b[4] == KING and b[7] == ROOK and not b[5] and not b[6] and \
                    not self.attacked(4, BLACK) and not self.attacked(5, BLACK) and not self.attacked(6, BLACK):
                add((4, 6, 0, CASTLE))
            if cr & WQ and b[4] == KING and b[0] == ROOK and not b[1] and not b[2] and not b[3] and \
                    not self.attacked(4, BLACK) and not self.attacked(3, BLACK) and not self.attacked(2, BLACK):
                add((4, 2, 0, CASTLE))
        elif side == BLACK and cr & (BK | BQ):
            if cr & BK and b[116] == -KING and b[119] == -ROOK and not b[117] and not b[118] and \
                    not self.attacked(116, WHITE) and not self.attacked(117, WHITE) and not self.attacked(118, WHITE):
                add((116, 118, 0, CASTLE))
            if cr & BQ and b[116] == -KING and b[112] == -ROOK and not b[113] and not b[114] and not b[115] and \
                    not self.attacked(116, WHITE) and not self.attacked(115, WHITE) and not self.attacked(114, WHITE):
                add((116, 114, 0, CASTLE))
        return out

    def pinned(self, side=None):
        """Squares of `side`'s pieces that stand alone between their king and an enemy slider."""
        side = self.side if side is None else side
        b, ksq = self.b, self.kings[side + 1]
        out = set()
        for d in KING_D:
            diag = d in BISHOP_D
            s, own = ksq + d, -1
            while not s & 0x88:
                p = b[s]
                if p:
                    if (p > 0) == (side > 0):
                        if own >= 0:
                            break
                        own = s
                    else:
                        t = -p * side
                        if own >= 0 and (t == QUEEN or t == (BISHOP if diag else ROOK)):
                            out.add(own)
                        break
                s += d
        return out

    def legal_moves(self):
        """Legal moves (a fresh list). Cached per position between push/pop calls. A move is tested by
        make/unmake only when it could expose the king: in check, king moves, en passant, pinned pieces."""
        stable = len(self.stack) == len(self.keys) - 1
        if stable and self._cache is not None:
            return list(self._cache)
        side = self.side
        ksq = self.kings[side + 1]
        check = self.attacked(ksq, -side)
        pins = () if check else self.pinned(side)
        out = []
        for m in self.pseudo_moves():
            if check or m[0] == ksq or m[3] == EP or m[0] in pins:
                self._make(m)
                if not self.attacked(self.kings[side + 1], -side):
                    out.append(m)
                self._unmake()
            else:
                out.append(m)
        if stable:
            self._cache = out
            return list(out)
        return out

    # ---------------------------------------------------------------- make / unmake
    def _make(self, m):
        frm, to, promo, flag = m
        b, side = self.b, self.side
        p = b[frm]
        cap_sq = to - 16 * side if flag == EP else to
        cap = b[cap_sq]
        ids = self.ids
        cap_id = None
        if ids is not None:
            cap_id = ids[cap_sq]
        self.stack.append((m, cap, self.castling, self.ep, self.halfmove, cap_id))
        if flag == EP:
            b[cap_sq] = 0
        b[to] = promo * side if promo else p
        b[frm] = 0
        if ids is not None:
            if flag == EP:
                ids[cap_sq] = None
            ids[to], ids[frm] = ids[frm], None
        if flag == CASTLE:
            rf, rt = (frm + 3, frm + 1) if to > frm else (frm - 4, frm - 1)
            b[rt], b[rf] = b[rf], 0
            if ids is not None:
                ids[rt], ids[rf] = ids[rf], None
        if p == KING * side:
            self.kings[side + 1] = to
        self.castling &= CR_MASK[frm] & CR_MASK[to]
        self.ep = (frm + to) >> 1 if flag == DOUBLE else -1
        self.halfmove = 0 if (p == PAWN * side or cap) else self.halfmove + 1
        if side == BLACK:
            self.fullmove += 1
        self.side = -side

    def _unmake(self):
        m, cap, self.castling, self.ep, self.halfmove, cap_id = self.stack.pop()
        frm, to, promo, flag = m
        side = self.side = -self.side
        b, ids = self.b, self.ids
        p = PAWN * side if promo else b[to]
        b[frm] = p
        if ids is not None:
            ids[frm] = ids[to]
        if flag == EP:
            b[to] = 0
            b[to - 16 * side] = cap
            if ids is not None:
                ids[to], ids[to - 16 * side] = None, cap_id
        else:
            b[to] = cap
            if ids is not None:
                ids[to] = cap_id
        if flag == CASTLE:
            rf, rt = (frm + 3, frm + 1) if to > frm else (frm - 4, frm - 1)
            b[rf], b[rt] = b[rt], 0
            if ids is not None:
                ids[rf], ids[rt] = ids[rt], None
        if p == KING * side:
            self.kings[side + 1] = frm
        if side == BLACK:
            self.fullmove -= 1

    # ---------------------------------------------------------------- public play
    def _ep_legal(self):
        if self.ep < 0:
            return False
        return any(m[3] == EP for m in self.legal_moves())

    def _record_key(self):
        self._cache = None
        self.keys.append(None)  # placeholder: the position is now stable, so legal_moves() caches
        k = (tuple(self.b), self.side, self.castling, self.ep if self._ep_legal() else -1)
        self.keys[-1] = k
        self.rep[k] = self.rep.get(k, 0) + 1

    def push(self, m):
        """Play a move (assumed legal: pass one from legal_moves())."""
        self._make(m)
        self._record_key()

    def pop(self):
        k = self.keys.pop()
        self.rep[k] -= 1
        self._cache = None
        self._unmake()

    def push_uci(self, uci):
        m = self.parse_uci(uci)
        self.push(m)
        return m

    def parse_uci(self, uci):
        frm, to = sq_parse(uci[:2]), sq_parse(uci[2:4])
        promo = LETTER_PIECE[uci[4]] if len(uci) > 4 else 0
        for m in self.legal_moves():
            if m[0] == frm and m[1] == to and m[2] == promo:
                return m
        raise ValueError('illegal move %s in %s' % (uci, self.fen()))

    @staticmethod
    def uci(m):
        return sq_name(m[0]) + sq_name(m[1]) + (PIECE_LETTERS[m[2]] if m[2] else '')

    def is_capture(self, m):
        return m[3] == EP or bool(self.b[m[1]])

    def piece_at(self, square):
        """(side, type name) or None, square as name ('e4') or 0x88 index."""
        sq = sq_parse(square) if isinstance(square, str) else square
        p = self.b[sq]
        return None if not p else ('white' if p > 0 else 'black', PIECE_NAMES[abs(p)])

    def id_at(self, square):
        sq = sq_parse(square) if isinstance(square, str) else square
        return self.ids[sq] if self.ids is not None else None

    def san(self, m, legal=None):
        frm, to, promo, flag = m
        b = self.b
        if flag == CASTLE:
            s = 'O-O' if to > frm else 'O-O-O'
        else:
            t = abs(b[frm])
            cap = self.is_capture(m)
            if t == PAWN:
                s = ('abcdefgh'[frm & 7] + 'x' if cap else '') + sq_name(to)
                if promo:
                    s += '=' + PIECE_LETTERS[promo].upper()
            else:
                legal = self.legal_moves() if legal is None else legal
                rivals = [o[0] for o in legal if o[1] == to and o[0] != frm and abs(b[o[0]]) == t]
                dis = ''
                if rivals:
                    if all((r & 7) != (frm & 7) for r in rivals):
                        dis = 'abcdefgh'[frm & 7]
                    elif all((r >> 4) != (frm >> 4) for r in rivals):
                        dis = str((frm >> 4) + 1)
                    else:
                        dis = sq_name(frm)
                s = PIECE_LETTERS[t].upper() + dis + ('x' if cap else '') + sq_name(to)
        self._make(m)
        if self.in_check():
            s += '#' if not self.legal_moves() else '+'
        self._unmake()
        return s

    def move_record(self, m, legal=None):
        """games.json move fields for m (before it is played): piece id, from, to, capture id, check, san."""
        frm, to, promo, flag = m
        cap_sq = to - 16 * self.side if flag == EP else to
        cap = None
        if self.b[cap_sq]:
            cap = self.ids[cap_sq] if self.ids is not None else PIECE_NAMES[abs(self.b[cap_sq])]
        san = self.san(m, legal)
        return {'piece': self.ids[frm] if self.ids is not None else PIECE_NAMES[abs(self.b[frm])],
                'from': sq_name(frm), 'to': sq_name(to), 'capture': cap, 'check': san[-1] in '+#',
                'san': san, 'promotion': PIECE_NAMES[promo] if promo else None,
                'castle': flag == CASTLE, 'en_passant': flag == EP}

    # ---------------------------------------------------------------- game end
    def is_check(self):
        return self.in_check()

    def is_checkmate(self):
        return self.in_check() and not self.legal_moves()

    def is_stalemate(self):
        return not self.in_check() and not self.legal_moves()

    def is_insufficient_material(self):
        minors = []
        for sq in SQUARES:
            p = self.b[sq]
            if not p or abs(p) == KING:
                continue
            t = abs(p)
            if t in (PAWN, ROOK, QUEEN):
                return False
            minors.append((t, p > 0, square_colour(sq)))
        if len(minors) <= 1:
            return True
        # only bishops, all on one square colour (any sides): no mate possible
        return all(t == BISHOP for t, _, _ in minors) and len({c for _, _, c in minors}) == 1

    def is_threefold(self):
        return self.rep.get(self.keys[-1], 0) >= 3

    def is_fifty_moves(self):
        return self.halfmove >= 100

    def outcome(self, claim_draw=True):
        """None while the game goes on, else (result, reason). With claim_draw (default) threefold
        repetition and the fifty-move rule end the game as if claimed; mate takes precedence."""
        legal = self.legal_moves()
        if not legal:
            if self.in_check():
                return ('0-1' if self.side == WHITE else '1-0', 'checkmate')
            return ('1/2-1/2', 'stalemate')
        if self.is_insufficient_material():
            return ('1/2-1/2', 'insufficient material')
        if self.rep.get(self.keys[-1], 0) >= (3 if claim_draw else 5):
            return ('1/2-1/2', 'threefold repetition' if claim_draw else 'fivefold repetition')
        if self.halfmove >= (100 if claim_draw else 150):
            return ('1/2-1/2', 'fifty-move rule' if claim_draw else 'seventy-five-move rule')
        return None

    # ---------------------------------------------------------------- perft
    def perft(self, depth):
        if depth == 0:
            return 1
        side = self.side
        n = 0
        for m in self.pseudo_moves():
            self._make(m)
            if not self.attacked(self.kings[side + 1], -side):
                n += 1 if depth == 1 else self.perft(depth - 1)
            self._unmake()
        return n


if __name__ == '__main__':
    import sys
    import time
    fen = sys.argv[2] if len(sys.argv) > 2 else START_FEN
    d = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    t = time.time()
    n = Board(fen).perft(d)
    print('perft(%d) = %d in %.2fs' % (d, n, time.time() - t))
