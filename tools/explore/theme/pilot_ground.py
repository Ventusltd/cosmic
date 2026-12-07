#!/usr/bin/env python3
"""Land and sea for Drone View's offline ground (lane TF1 under ART-1, orders VR-1 and ENGINE-1; coordinator's ruling
of 7 December 2026, 00:3xZ: "For land and sea, GridAtlas's data or Natural Earth through pip packages may give a
coastline; check before giving up").

What was found: no coastline in the GridAtlas clone or in any installed package. The pip package global-land-mask 1.0.0
(MIT, Todd Karin) carries the GLOBE land/sea mask: NOAA NCEI's Global Land One-km Base Elevation, 30 arc-second cells,
a United States government work in the public domain. This script reads that mask (one numpy file, no code of the
package is run) and writes the coastline pilot-ground.js carries between /*COAST:BEGIN*/ and /*COAST:END*/:

  box      47.5 to 62.5 N, 13 W to 5 E: Great Britain, Ireland, the Channel Islands, the near coast of France, Belgium
           and the Netherlands, so that no land in view near Britain is drawn as sea. Outside the box the ground is the
           plain slate, unknown, never sea.
  rings    every coast of the box as closed rings (islands and lakes are rings too; drawn with the even-odd rule), traced
           on the 1 km cells, simplified by Douglas-Peucker to SIMPLIFY_M, rings under MIN_KM2 left out, each ring in
           Google's encoded-polyline form at 1/Q of a degree.

The coast is approximate (about a kilometre). pilot-ground.js draws land and sea only from 10 km up, fully from 25 km,
where a kilometre is a few pixels, and says "approximate coastline" in the credit while it is on screen.

Run:  python3 tools/explore/theme/pilot_ground.py            prints the block
      python3 tools/explore/theme/pilot_ground.py --write    rewrites the block in pilot-ground.js
      python3 tools/explore/theme/pilot_ground.py --check    exit 1 if the block differs from a fresh build
GLOBE_MASK=<globe_combined_mask_compressed.npz> (from the global-land-mask 1.0.0 wheel; sha256 below). Without it, --check
says so and exits 0 (the build needs the file; the drawing does not). Apache-2.0.
"""
from __future__ import annotations

import hashlib, json, math, os, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
JS = HERE / 'pilot-ground.js'
MASK = Path(os.environ.get('GLOBE_MASK', '/tmp/vk/build/TF1/dl/glm/global_land_mask/globe_combined_mask_compressed.npz'))
MASK_SHA256 = 'ef089657594dcdd5bff443b96a24e6fa094fa65fd08c6cd1d7c8368ed6bcbeeb'   # global_land_mask-1.0.0 wheel, sha256 07751fbb...
BOX = (47.5, -13.0, 62.5, 5.0)          # s, w, n, e
SIMPLIFY_M, MIN_KM2, Q = 900.0, 30.0, 500   # Douglas-Peucker tolerance, smallest ring kept, quantum 1/500 degree
LAT0 = 54.5                              # metres per degree of longitude taken at this latitude for the simplification


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def rings():
    import numpy as np
    import contourpy
    z = np.load(MASK, allow_pickle=False)
    lat, lon = z['lat'], z['lon']                     # cell centres; lat descending
    i0, i1 = int(np.searchsorted(-lat, -BOX[2])), int(np.searchsorted(-lat, -BOX[0]))
    j0, j1 = int(np.searchsorted(lon, BOX[1])), int(np.searchsorted(lon, BOX[3]))
    ocean = z['mask'][i0:i1, j0:j1]
    land = (~ocean).astype(np.float64)
    la, lo = lat[i0:i1][::-1], lon[j0:j1]
    land = land[::-1, :]                              # ascending latitude for contourpy
    # pad with sea so every coast closes inside the box
    land = np.pad(land, 1, constant_values=0.0)
    dla, dlo = la[1] - la[0], lo[1] - lo[0]
    la = np.concatenate([[la[0] - dla], la, [la[-1] + dla]]); lo = np.concatenate([[lo[0] - dlo], lo, [lo[-1] + dlo]])
    gen = contourpy.contour_generator(lo, la, land, fill_type=contourpy.FillType.OuterOffset)
    polys, offs = gen.filled(0.5, 1.5)
    out = []
    kx = 111320.0 * math.cos(math.radians(LAT0)); ky = 110574.0
    for pts, off in zip(polys, offs):
        for a, b in zip(off[:-1], off[1:]):
            ring = pts[a:b]
            xy = [(p[0] * kx, p[1] * ky) for p in ring]
            area = abs(sum(xy[k][0] * xy[k + 1][1] - xy[k + 1][0] * xy[k][1] for k in range(len(xy) - 1))) / 2e6
            if area < MIN_KM2:
                continue
            keep = dp(xy, SIMPLIFY_M)
            if len(keep) < 4:
                continue
            out.append((area, [(ring[k][1], ring[k][0]) for k in keep]))   # (lat, lon)
    out.sort(key=lambda r: -r[0])                    # largest first: Great Britain, Ireland, France, ...
    return out


def dp(xy, tol):
    """Douglas-Peucker on a closed ring (first point repeated last): indices kept."""
    n = len(xy)
    keep = [False] * n; keep[0] = keep[-1] = True
    # split the ring at its farthest point from the start, so a closed ring does not collapse
    far = max(range(n), key=lambda k: (xy[k][0] - xy[0][0]) ** 2 + (xy[k][1] - xy[0][1]) ** 2)
    keep[far] = True
    stack = [(0, far), (far, n - 1)]
    while stack:
        a, b = stack.pop()
        if b <= a + 1:
            continue
        ax, ay = xy[a]; bx, by = xy[b]; dx, dy = bx - ax, by - ay; L = math.hypot(dx, dy) or 1e-9
        best, bi = -1.0, -1
        for k in range(a + 1, b):
            d = abs((xy[k][0] - ax) * dy - (xy[k][1] - ay) * dx) / L
            if d > best:
                best, bi = d, k
        if best > tol:
            keep[bi] = True; stack.append((a, bi)); stack.append((bi, b))
    return [k for k in range(n) if keep[k]]


def enc_num(v: int) -> str:
    v = ~(v << 1) if v < 0 else (v << 1)
    s = ''
    while v >= 0x20:
        s += chr((0x20 | (v & 0x1f)) + 63); v >>= 5
    return s + chr(v + 63)


def encode(ring) -> str:
    s, pla, plo = '', 0, 0
    for la, lo in ring[:-1]:                         # the closing point is implied
        qa, qo = round(la * Q), round(lo * Q)
        s += enc_num(qa - pla) + enc_num(qo - plo); pla, plo = qa, qo
    return s


def block():
    rs = rings()
    pts = sum(len(r) - 1 for _, r in rs)
    body = json.dumps([encode(r) for _, r in rs], separators=(',', ':'))
    return ('/*COAST:BEGIN*/\n  // built by pilot_ground.py from the GLOBE 1 km land/sea mask (NOAA NCEI, public domain; via global-land-mask 1.0.0, MIT),\n'
            f'  // mask sha256 {MASK_SHA256[:16]}; {len(rs)} rings, {pts} points, Douglas-Peucker {int(SIMPLIFY_M)} m, rings under {int(MIN_KM2)} km2 left out (do not edit by hand)\n'
            f'  var COAST = {{ box: {json.dumps(list(BOX))}, q: {Q}, rings: {body} }};\n  /*COAST:END*/')


def main(argv):
    if not MASK.is_file():
        print(f'pilot_ground: no GLOBE mask at {MASK} (set GLOBE_MASK)'); return 0 if '--check' in argv else 2
    got = sha256(MASK)
    if got != MASK_SHA256:
        print(f'pilot_ground: the mask is not the pinned file (sha256 {got})'); return 1
    b = block()
    if '--write' in argv or '--check' in argv:
        js = JS.read_text(encoding='utf-8')
        cur = re.search(r'/\*COAST:BEGIN\*/.*?/\*COAST:END\*/', js, re.S)
        if not cur:
            print('pilot_ground: no COAST block in pilot-ground.js'); return 1
        if '--check' in argv:
            ok = cur.group(0) == b
            print('pilot_ground: the coastline matches the GLOBE mask' if ok else 'pilot_ground: the coastline differs from a fresh build (run --write)')
            return 0 if ok else 1
        JS.write_text(js[:cur.start()] + b + js[cur.end():], encoding='utf-8')
        print('pilot_ground: written'); return 0
    print(b); return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
