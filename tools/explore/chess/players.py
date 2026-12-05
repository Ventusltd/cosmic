#!/usr/bin/env python3
"""Ten deterministic computer players for code chess (5 white, 5 black), scored by the furnace.

Rules interface the players rely on (documented so any rules engine can stand in; rules.py's
`Board(track_ids=True)` is the one used):
  bd.side                      +1 white / -1 black to move
  bd.b, rules.SQUARES          piece codes (pawn 1 .. king 6, white +), read through SQUARES a1..h8
  bd.ids                       board.json piece id per square (None if empty)
  bd.legal_moves()             legal moves (opaque tuples), bd.pseudo_moves() pseudo-legal ones
  bd.push(m) / bd.pop()        play / take back a legal move (records repetition keys)
  bd._make(m) / bd._unmake()   fast play / take back without repetition bookkeeping (search only)
  bd.in_check(), bd.outcome()  check; None or (result, reason) for mate/stalemate/draw rules
A move a player returns is always one of bd.legal_moves(); only search-internal plies use
pseudo-legal moves, where a king left en prise is caught by the furnace's 'king' feature (a captured
king scores -1000), so illegal internal lines are never preferred.

Every player is a weight vector over furnace.FEATURES plus a search shape:
  depth 1  every legal move's resulting position is scored in ONE furnace call
  depth 2  every (move, reply) position for all moves is scored in ONE furnace call; minimax
  depth 3  alpha-beta: replies ordered by a furnace call, each reply's leaves scored in one call
Terminal positions (mate, stalemate, repetition, fifty moves) come from rules.outcome(), not the furnace.
Determinism: the only randomness is random.Random(seed) for exact ties and, in a player's first two
moves, a choice among moves within OPENING_SPREAD of the best, so a seed fixes the whole game.
"""
import random

import numpy as np

import furnace as fz
import rules

MATE = 10000.0
KING_W = 1000.0
OPENING_SPREAD = 0.15


def w(**kw):
    v = np.zeros(fz.K)
    v[fz.F_IDX['king']] = KING_W
    for k, x in kw.items():
        v[fz.F_IDX[k]] = x
    return v


# id, side, name, strategy, weights, depth, extra
ROSTER = [
    ('w1', 'white', 'Line Counter', 'Counts material only and grabs the biggest capture one move ahead.',
     w(material=1), 1, {}),
    ('w2', 'white', 'Hub Finder', 'Positional: develops minor pieces and occupies the centre, one move ahead.',
     w(material=1, centre=0.3, develop=0.3), 1, {}),
    ('w3', 'white', 'Furnace', 'Alpha-beta to depth 3 on the batched furnace evaluator (material, centre, safety).',
     w(material=1, centre=0.1, advance=0.05, tropism=0.03, shelter=0.1, develop=0.15), 3, {}),
    ('w4', 'white', 'Reach Map', 'Values each piece by its community\'s reach, uniqueness and centrality; 2-ply minimax.',
     w(reach=1, centre=0.05), 2, {}),
    ('w5', 'white', 'Test Guard', 'Cautious defender: keeps a pawn shield round its king and never trades down; 2-ply.',
     w(material=1.2, shelter=0.5, develop=0.1), 2, {}),
    ('b1', 'black', 'Merge Conflict', 'Aggressive attacker: swarms officers towards the enemy king; 2-ply.',
     w(material=1, tropism=0.2, advance=0.05), 2, {}),
    ('b2', 'black', 'Deep Diff', 'Alpha-beta to depth 3 on the furnace, preferring space and pawn advances.',
     w(material=1, advance=0.15, centre=0.15, shelter=0.05), 3, {}),
    ('b3', 'black', 'Orphan Reach', 'Values pieces whose communities are least reached and least central most; 2-ply.',
     w(orphan=1, centre=0.05), 2, {}),
    ('b4', 'black', 'Linter', 'Restricts: picks the move that leaves the opponent fewest legal replies, material first.',
     w(material=1, centre=0.05), 1, {'mobility': 0.05}),
    ('b5', 'black', 'Pawn Pipeline', 'Pushes pawns down the pipeline towards promotion, material aware; 2-ply.',
     w(material=1, advance=0.4), 2, {}),
]


class Player:
    def __init__(self, pid, side, name, strategy, weights, depth, extra, furnace):
        self.id, self.side, self.name, self.strategy = pid, side, name, strategy
        self.w, self.depth, self.extra, self.fz = weights, depth, extra, furnace
        self.idx = dict(furnace.index)
        self.idx[None] = fz.EMPTY_ID
        self.nodes = 0

    def info(self):
        return {'id': self.id, 'side': self.side, 'name': self.name, 'strategy': self.strategy}

    # ---------------------------------------------------------------- encoding + scoring
    def enc(self, bd):
        b, ids, idx = bd.b, bd.ids, self.idx
        return [b[s] for s in rules.SQUARES], [idx[ids[s]] for s in rules.SQUARES]

    def scores(self, rows, persp):
        """Furnace scores of encoded positions, from side `persp`'s point of view."""
        if not rows:
            return np.zeros(0)
        self.nodes += len(rows)
        c, d = self.fz.encode([r[0] for r in rows], [r[1] for r in rows])
        # rounded so exact ties (and so seeded tie-breaks) do not depend on float summation order
        return np.round(self.fz.to_host(self.fz.score(c, d, self.w)) * persp, 9)

    @staticmethod
    def terminal(bd, persp):
        out = bd.outcome()
        if out is None:
            return None
        res = out[0]
        if res == '1/2-1/2':
            return 0.0
        return MATE if (res == '1-0') == (persp == 1) else -MATE

    # ---------------------------------------------------------------- move choice
    def choose(self, bd, rng, own_moves_played):
        me = bd.side
        legal = bd.legal_moves()
        vals = getattr(self, '_d%d' % self.depth)(bd, legal, me)
        best = max(vals)
        spread = OPENING_SPREAD if own_moves_played < 2 else 1e-9
        cands = [m for m, v in zip(legal, vals) if v >= best - spread]
        return rng.choice(cands) if len(cands) > 1 else cands[0]

    def _d1(self, bd, legal, me):
        rows, fixed, mob = [], {}, {}
        for i, m in enumerate(legal):
            bd.push(m)
            t = self.terminal(bd, me)
            if t is not None:
                fixed[i] = t
            elif 'mobility' in self.extra:
                mob[i] = len(bd.legal_moves())
            rows.append(self.enc(bd))
            bd.pop()
        s = self.scores(rows, me)
        out = []
        for i in range(len(legal)):
            v = fixed[i] if i in fixed else float(s[i]) - self.extra.get('mobility', 0) * mob.get(i, 0)
            out.append(v)
        return out

    def _d2(self, bd, legal, me):
        rows, owner, fixed = [], [], {}
        for i, m in enumerate(legal):
            bd.push(m)
            t = self.terminal(bd, me)
            if t is not None:
                fixed[i] = t
            else:
                for r in bd.pseudo_moves():
                    bd._make(r)
                    rows.append(self.enc(bd))
                    owner.append(i)
                    bd._unmake()
            bd.pop()
        s = self.scores(rows, me)
        best = [np.inf] * len(legal)
        for o, v in zip(owner, s):
            if v < best[o]:
                best[o] = float(v)
        return [fixed.get(i, best[i]) for i in range(len(legal))]

    def _d3(self, bd, legal, me):
        # order root moves by a one-call depth-1 furnace pass
        rows, fixed = [], {}
        for i, m in enumerate(legal):
            bd.push(m)
            t = self.terminal(bd, me)
            if t is not None:
                fixed[i] = t
            rows.append(self.enc(bd))
            bd.pop()
        s1 = self.scores(rows, me)
        order = sorted(range(len(legal)), key=lambda i: -(fixed.get(i, s1[i])))
        vals = [None] * len(legal)
        alpha = -np.inf
        for i in order:
            if i in fixed:
                vals[i] = fixed[i]
            else:
                bd.push(legal[i])
                vals[i] = self._min_node(bd, me, alpha - OPENING_SPREAD)
                bd.pop()
            alpha = max(alpha, vals[i])
        return vals

    def _min_node(self, bd, me, alpha):
        """Opponent to move (pseudo-legal replies); returns a fail-soft upper bound <= true value."""
        replies = bd.pseudo_moves()
        rows = []
        for r in replies:
            bd._make(r)
            rows.append(self.enc(bd))
            bd._unmake()
        s = self.scores(rows, me)
        v = np.inf
        for j in np.argsort(s, kind='stable'):
            bd._make(replies[j])
            leaf = self._max_leaf(bd, me)
            bd._unmake()
            v = min(v, leaf)
            if v <= alpha:
                break
        return float(v)

    def _max_leaf(self, bd, me):
        rows = []
        for m in bd.pseudo_moves():
            bd._make(m)
            rows.append(self.enc(bd))
            bd._unmake()
        if not rows:
            return float(self.scores([self.enc(bd)], me)[0])
        return float(self.scores(rows, me).max())


def roster(pieces, xp=np):
    furnace = fz.Furnace(pieces, xp=xp)
    return [Player(*r, furnace=furnace) for r in ROSTER]


# ---------------------------------------------------------------- notes from board.json facts
CENTRE = {'d4', 'e4', 'd5', 'e5'}


def _pct(x):
    return '%d%%' % round(100 * float(x))


def note(rec, by_id, mate=False):
    """One line tying a move to the communities involved, using only board.json fields."""
    p = by_id.get(rec['piece'], {})
    lab = '"%s" (%s, %d files)' % (p.get('label', rec['piece']), p.get('role', '?'), p.get('size', 0))
    kind = p.get('type', 'piece')
    if rec.get('castle'):
        rook_sq = {'g1': 'f1', 'c1': 'd1', 'g8': 'f8', 'c8': 'd8'}[rec['to']]
        s = 'king %s castles, bringing its rook to %s' % (lab, rook_sq)
    elif rec['capture']:
        c = by_id.get(rec['capture'], {})
        s = '%s %s takes the %s "%s" (%s, %d files, %s duplicate candidates, reach %s)' % (
            kind, lab, c.get('type', 'piece'), c.get('label', rec['capture']), c.get('role', '?'),
            c.get('size', 0), _pct(1 - float(c.get('unique', 1))), _pct(c.get('reach', 0)))
    else:
        s = '%s %s moves %s-%s' % (kind, lab, rec['from'], rec['to'])
        if rec['to'] in CENTRE:
            s += ' into the centre'
    if rec.get('promotion'):
        s += '; promotes to a %s, so a %d-line community now carries %s weight' % (
            rec['promotion'], p.get('lines', 0), rec['promotion'])
    if rec['check']:
        k = by_id.get(('b' if rec['piece'].startswith('w') else 'w') + '-k', {})
        s += '; %s the king "%s" (centrality %.2f)' % ('checkmates' if mate else 'checks',
                                                       k.get('label', 'king'), float(k.get('centrality', 0)))
    return s
