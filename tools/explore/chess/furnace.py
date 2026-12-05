#!/usr/bin/env python3
"""Furnace: batched, vectorised chess evaluation (numpy now, CuPy/CUDA later).

The GPU lesson this reuses (gpu-drivers-for-global-grid engine/fused.py, CUDA-FURNACE-PROGRESS):
keep small lookup tables resident, push MANY cases through one pass instead of one call per case,
reduce before transfer, and check the batched channel against an independent per-case reference.
Here a "case" is a chess position, encoded as two (N, 64) int8 arrays:

  codes[n, s]  piece code on square s (a1 = 0 ... h8 = 63): pawn 1 .. king 6, white +, black -, 0 empty
  ids[n, s]    index of the board.json piece standing on s (0..31), or 32 for an empty square

`Furnace.features(codes, ids)` returns an (N, K) float matrix of white-minus-black features (FEATURES
below); a player is a weight vector w (K,), so scoring is one matrix product F @ w, and scoring the
same batch for all ten players at once is F @ W with W (K, 10). Every step is an array op over the
whole batch: gathers from tables, comparisons, sums. No Python loop runs per position.

Backends: `Furnace(board, xp=numpy)` (default). A CUDA backend slots in as `xp=cupy`: tables are
moved to the device once in __init__ (`xp.asarray`), batches are sent once per call, and only the
(N,) or (N, P) scores come back (`to_host`). Nothing else changes; a fused RawKernel can later replace
`features` behind the same signature, validated against `reference_features` exactly as here.

`reference_features` is the independent per-position channel: plain Python loops over 64 squares,
written separately from the vector code. `python furnace.py` compares the two on a batch of positions
(max |difference| must be 0 up to float rounding) and times both, writing a compact JSON receipt.
"""
import json
import sys
import time

import numpy as np

FEATURES = ('material', 'centre', 'advance', 'reach', 'orphan', 'tropism', 'shelter', 'king', 'develop')
K = len(FEATURES)
F_IDX = {f: i for i, f in enumerate(FEATURES)}
TYPE_VALUE = (0.0, 1.0, 3.0, 3.25, 5.0, 9.0, 0.0)      # king's worth is the separate 'king' feature
CENTRE_MULT = (0.0, 0.5, 1.0, 0.6, 0.1, 0.3, -0.5)      # how much each piece type likes the centre
EMPTY_ID = 32


def _cheb(a, b):
    return max(abs((a & 7) - (b & 7)), abs((a >> 3) - (b >> 3)))


def _centre(s):
    f, r = s & 7, s >> 3
    return 3.5 - max(abs(f - 3.5), abs(r - 3.5))          # 3.0 on d4/e4/d5/e5 .. 0.0 on the rim


def _shelter(k, s, side):
    """Is square s one of the (up to) six squares in front of a king on k?"""
    dr = ((s >> 3) - (k >> 3)) * side
    return 1 <= dr <= 2 and abs((s & 7) - (k & 7)) <= 1


def piece_values(pieces):
    """Per-piece values from board.json community facts (indexed like pieces).

    reach value  = type value x (reach + unique + centrality) / 1.5   (well-reached, unique, central = precious)
    orphan value = type value x ((1 - reach) + unique + (1 - centrality)) / 1.5   (the unreached are precious)
    Kings get 0 here: their survival is the 'king' feature.
    """
    names = {'pawn': 1, 'knight': 2, 'bishop': 3, 'rook': 4, 'queen': 5, 'king': 6}
    reach, orphan = [], []
    for p in pieces:
        tv = TYPE_VALUE[names[p['type']]]
        r, u, c = float(p['reach']), float(p['unique']), float(p['centrality'])
        reach.append(tv * (r + u + c) / 1.5)
        orphan.append(tv * ((1 - r) + u + (1 - c)) / 1.5)
    return reach, orphan


class Furnace:
    def __init__(self, pieces, xp=np):
        self.xp = xp
        self.pieces = pieces
        self.index = {p['id']: i for i, p in enumerate(pieces)}
        sign = [1.0 if p['side'] == 'white' else -1.0 for p in pieces]
        reach, orphan = piece_values(pieces)
        # host tables, then one transfer to the backend; they stay resident
        mat = np.array(TYPE_VALUE)
        cen = np.array([[CENTRE_MULT[t] * _centre(s) for s in range(64)] for t in range(7)])
        adv_w = np.array([max(0, (s >> 3) - 1) for s in range(64)], float)
        adv_b = np.array([max(0, 6 - (s >> 3)) for s in range(64)], float)
        idr = np.zeros(EMPTY_ID + 1)
        ido = np.zeros(EMPTY_ID + 1)
        idr[:len(pieces)] = np.array(reach) * sign
        ido[:len(pieces)] = np.array(orphan) * sign
        cheb = np.array([[7 - _cheb(a, b) for b in range(64)] for a in range(64)], float)
        sh_w = np.array([[_shelter(k, s, 1) for s in range(64)] for k in range(64)], float)
        sh_b = np.array([[_shelter(k, s, -1) for s in range(64)] for k in range(64)], float)
        rank = np.array([s >> 3 for s in range(64)])
        # every feature that depends only on (piece code, square) folded into one table, so the batch
        # needs one gather + one sum for all of them (fewer full-size temporaries: the fused.py lesson)
        lin = np.zeros((13, 64, 4))                         # material, centre, advance, develop
        for c in range(-6, 7):
            t, sg = abs(c), (1 if c > 0 else -1)
            if not c:
                continue
            lin[c + 6, :, 0] = sg * mat[t]
            lin[c + 6, :, 1] = sg * cen[t]
            if c == 1:
                lin[c + 6, :, 2] = adv_w
            elif c == -1:
                lin[c + 6, :, 2] = -adv_b
            if c in (2, 3):
                lin[c + 6, :, 3] = rank != 0
            elif c in (-2, -3):
                lin[c + 6, :, 3] = -(rank != 7).astype(float)
        self.t = {k: xp.asarray(v) for k, v in dict(
            lin=np.ascontiguousarray(lin.reshape(13 * 64, 4).T), ids=np.stack([idr, ido]),
            sq=np.arange(64), cheb=cheb, sh_w=sh_w, sh_b=sh_b).items()}
        self.calls = 0
        self.positions = 0

    def encode(self, codes, ids):
        """Lists of 64-lists (or arrays) to backend int arrays."""
        xp = self.xp
        return xp.asarray(np.asarray(codes, dtype=np.int8)), xp.asarray(np.asarray(ids, dtype=np.int8))

    def features(self, codes, ids):
        xp, t = self.xp, self.t
        codes = codes.astype(xp.intp)
        n = codes.shape[0]
        F = xp.empty((n, K))
        flat = (codes + 6) * 64 + t['sq']                                 # (N, 64) index into (code, square)
        lin = t['lin'][:, flat].sum(2)                                     # (4, N): contiguous gathers
        F[:, 0], F[:, 1], F[:, 2], F[:, 8] = lin[0], lin[1], lin[2], lin[3]
        idv = t['ids'][:, ids.astype(xp.intp)].sum(2)                     # (2, N)
        F[:, 3], F[:, 4] = idv[0], idv[1]
        wk_on, bk_on = codes == 6, codes == -6
        wk_alive, bk_alive = wk_on.any(1), bk_on.any(1)
        wk, bk = xp.argmax(wk_on, 1), xp.argmax(bk_on, 1)
        w_off = (codes >= 2) & (codes <= 5)
        b_off = (codes <= -2) & (codes >= -5)
        # tropism: closeness of each side's officers to the enemy king (0 if that king is gone)
        F[:, 5] = (w_off * t['cheb'][bk]).sum(1) * bk_alive - (b_off * t['cheb'][wk]).sum(1) * wk_alive
        F[:, 6] = ((codes == 1) * t['sh_w'][wk]).sum(1) * wk_alive - ((codes == -1) * t['sh_b'][bk]).sum(1) * bk_alive
        F[:, 7] = wk_alive.astype(xp.float64) - bk_alive.astype(xp.float64)
        self.calls += 1
        self.positions += n
        return F

    def score(self, codes, ids, w):
        """White-perspective scores: (N,) for w (K,), (N, P) for W (K, P)."""
        return self.features(codes, ids) @ self.xp.asarray(w)

    def to_host(self, a):
        return a.get() if hasattr(a, 'get') else np.asarray(a)


def reference_features(pieces, code64, id64):
    """Independent per-position channel: Python loops, no numpy. Same definitions as Furnace."""
    reach, orphan = piece_values(pieces)
    sign = [1 if p['side'] == 'white' else -1 for p in pieces]
    f = [0.0] * K
    wk = bk = None
    for s in range(64):
        if code64[s] == 6:
            wk = s
        elif code64[s] == -6:
            bk = s
    for s in range(64):
        c = code64[s]
        if not c:
            continue
        side = 1 if c > 0 else -1
        t = abs(c)
        f[0] += side * TYPE_VALUE[t]
        f[1] += side * CENTRE_MULT[t] * _centre(s)
        if c == 1:
            f[2] += max(0, (s >> 3) - 1)
        elif c == -1:
            f[2] -= max(0, 6 - (s >> 3))
        i = id64[s]
        if i != EMPTY_ID:
            f[3] += sign[i] * reach[i]
            f[4] += sign[i] * orphan[i]
        if 2 <= t <= 5:
            enemy_k = bk if side == 1 else wk
            if enemy_k is not None:
                f[5] += side * (7 - _cheb(s, enemy_k))
            if t <= 3 and (s >> 3) != (0 if side == 1 else 7):
                f[8] += side
        if t == 1:
            own_k = wk if side == 1 else bk
            if own_k is not None and _shelter(own_k, s, side):
                f[6] += side
    f[7] = (wk is not None) - (bk is not None)
    return f


def benchmark(pieces, codes, ids, repeat=5, xp=np, clock=time.process_time):
    """Furnace vs per-position reference on the same positions: agreement and timing receipt.

    Timed in CPU seconds (process_time) by default: shared runners and busy hosts make wall time noisy.
    The furnace time includes encoding the Python lists into arrays (what search pays per call).
    """
    furnace = Furnace(pieces, xp=xp)
    n = len(codes)

    def best(fn):
        ts = []
        for _ in range(repeat):
            t0 = clock()
            out = fn()
            ts.append(clock() - t0)
        return min(ts), out

    t_ref, ref = best(lambda: [reference_features(pieces, codes[i], ids[i]) for i in range(n)])
    t_enc, (c, d) = best(lambda: furnace.encode(codes, ids))
    t_feat, F = best(lambda: furnace.to_host(furnace.features(c, d)))
    t_chunk, _ = best(lambda: [furnace.to_host(furnace.features(*furnace.encode(codes[i:i + 32], ids[i:i + 32])))
                               for i in range(0, n, 32)])
    t_one, _ = best(lambda: [furnace.to_host(furnace.features(*furnace.encode(codes[i:i + 1], ids[i:i + 1])))
                             for i in range(n)])
    t_batch = t_enc + t_feat
    diff = float(np.abs(np.array(ref) - F).max()) if n else 0.0
    r = lambda x: round(x, 6)  # noqa: E731
    return {'positions': n, 'features': list(FEATURES), 'backend': xp.__name__, 'clock': clock.__name__,
            'reference_s': r(t_ref), 'furnace_encode_s': r(t_enc), 'furnace_features_s': r(t_feat),
            'furnace_s': r(t_batch), 'furnace_chunk32_s': r(t_chunk),
            'speedup_full_batch': round(t_ref / t_batch, 1) if t_batch else None,
            'speedup_features_only': round(t_ref / t_feat, 1) if t_feat else None,
            'speedup_chunk32': round(t_ref / t_chunk, 1) if t_chunk else None,
            'furnace_one_call_per_position_s': r(t_one),
            'speedup_batch_vs_one_call_per_position': round(t_one / t_batch, 1) if t_batch else None,
            'max_abs_diff': diff, 'agree': diff < 1e-9,
            'per_position_us': {'reference': round(1e6 * t_ref / max(n, 1), 2),
                                'furnace': round(1e6 * t_batch / max(n, 1), 3)}}


def positions_from_games(games_path, pieces):
    """Replay games.json through rules.py and encode every position reached."""
    sys.path.insert(0, __file__.rsplit('/', 1)[0])
    import rules
    idx = {p['id']: i for i, p in enumerate(pieces)}
    codes, ids = [], []
    for g in json.load(open(games_path))['games']:
        bd = rules.Board(track_ids=True)
        for mv in g['moves']:
            promo = {'queen': 'q', 'rook': 'r', 'bishop': 'b', 'knight': 'n'}.get(mv.get('promotion'), '')
            bd.push_uci(mv['from'] + mv['to'] + promo)
            codes.append([bd.b[s] for s in rules.SQUARES])
            ids.append([idx.get(bd.ids[s], EMPTY_ID) if bd.b[s] else EMPTY_ID for s in rules.SQUARES])
    return codes, ids


if __name__ == '__main__':                                  # pragma: no cover
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--board', required=True)
    ap.add_argument('--games', required=True, help='games.json whose positions to evaluate')
    ap.add_argument('--out', default='/tmp/vk/5/furnace-receipt.json')
    a = ap.parse_args()
    pcs = json.load(open(a.board))['pieces']
    cs, ds = positions_from_games(a.games, pcs)
    rec = benchmark(pcs, cs, ds)
    json.dump(rec, open(a.out, 'w'), indent=1)
    print(json.dumps(rec))
