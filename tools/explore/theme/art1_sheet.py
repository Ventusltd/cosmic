"""ART-1 contact sheets from art1_bench.py's pictures (no browser): September's overlay beside each Drone View.
  sheet.png        per place a block: rows = heights at 35 degrees, columns = versions
  sheet-angles.png 15 and 60 degrees at 100, 294 and 1,500 m
  sheet-anim.png   the rise, picture by picture (Thorpe Marsh, 294 m)
Run: python3 art1_sheet.py [bench folder] [out folder]
"""
from __future__ import annotations

import json, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

B = Path(sys.argv[1] if len(sys.argv) > 1 else '/tmp/vk/build/ART-1/bench')
O = Path(sys.argv[2] if len(sys.argv) > 2 else '/tmp/vk/build/ART-1')
TW, TH = 130, 281
NAMES = {'sept': 'September overlay\n202609282123', 'sepl': 'September overlay\nDrone View lens 77.8 deg', 'oct': 'October overlay\n202610290235', 'dv31': 'Drone View 31af5841\n(before removal)',
         'live': 'Drone View live\nac0be44', 'n4': 'N4 candidate\nd4702e0', 'art1': 'ART-1\n(N4, cuts relaxed)'}
PLACES = {'thorpe': 'Thorpe Marsh', 'abham': 'Abham', 'l132': '132 kV trunk (E of Abham)', 'l275': '275 kV line (W of Thorpe Marsh)'}
try:
    F = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 12); FB = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 15)
except Exception:
    F = FB = ImageFont.load_default()


def results():
    R = {}
    f = B / 'results.jsonl'
    if f.exists():
        for line in f.read_text().splitlines():
            try: r = json.loads(line)
            except Exception: continue
            if r.get('name'): R[(r['v'], r['name'])] = r
    return R


def caption(r):
    if not r: return 'no picture'
    if r.get('error'): return 'error'
    s = r.get('state') or {}
    if 'towerSegs' in s: return f"{s.get('towers', 0)} lattice towers"
    p = s.get('pylons')
    if p:
        if p.get('why'): return f"pylons off: {p['why'][:18]}"
        return f"{p.get('towers', 0)} tw, {p.get('lattice', 0) + p.get('exact', 0)} lattice"
    return 'no pylon layer'


def tile(v, name, R):
    f = B / v / f'{name}.png'
    if f.exists():
        im = Image.open(f).convert('RGB').resize((TW, TH), Image.LANCZOS)
    else:
        im = Image.new('RGB', (TW, TH), (40, 0, 0)); ImageDraw.Draw(im).text((8, TH // 2), 'not captured', fill=(255, 180, 180), font=F)
    return im, caption(R.get((v, name)))


def grid(rows, cols, R, title, rowlab, out):
    """rows: [(label, name)], cols: [version]; one block."""
    LW, HH, CH = 70, 44, 18
    img = Image.new('RGB', (LW + len(cols) * (TW + 6), HH + 22 + len(rows) * (TH + CH + 6)), (12, 14, 20))
    d = ImageDraw.Draw(img); d.text((6, 4), title, fill=(255, 255, 255), font=FB)
    for j, v in enumerate(cols):
        d.multiline_text((LW + j * (TW + 6), 24), NAMES[v], fill=(200, 220, 255), font=F)
    for i, (lab, name) in enumerate(rows):
        y = HH + 22 + i * (TH + CH + 6)
        d.text((4, y + TH // 2), lab, fill=(255, 255, 255), font=FB)
        for j, v in enumerate(cols):
            im, cap = tile(v, name, R); x = LW + j * (TW + 6)
            img.paste(im, (x, y)); d.text((x + 2, y + TH + 2), cap, fill=(230, 230, 160), font=F)
    return img


def stack(blocks, note, out):
    w = sum(b.width for b in blocks) + 10 * (len(blocks) - 1); h = max(b.height for b in blocks) + 76
    img = Image.new('RGB', (w, h), (12, 14, 20)); x = 0
    for b in blocks: img.paste(b, (x, 0)); x += b.width + 10
    ImageDraw.Draw(img).multiline_text((8, h - 72), note, fill=(200, 200, 200), font=F)
    img.save(out); print('wrote', out, img.size)


def main():
    R = results()
    cols = [v for v in ['sept', 'sepl', 'dv31', 'live', 'n4', 'art1'] if (B / v).exists()]
    note = ('ART-1 picture benchmark, headless Chromium phone profile 390x844 (WebKit not installable in this sandbox). Same place at the centre, same height above ground '
            'and tilt (35 degrees down here), each version with its own lens.\nNo network: imagery and terrain tiles refused for every version, so all draw on plain ground. '
            'September = the build the owner linked (globalgrid2050 f0e89d29 = 9a12d0e2); its pylons hide below map zoom 14. October overlay: pylons-real.js byte-identical to September.\n'
            'Captions: Drone View "tw" = pylons drawn, "lattice" = full lattice towers; September = lattice towers built.')
    try:
        m = json.loads((B / 'manifest.json').read_text())
        note += ('\nHashes (SHA-256, first 12): sept overlay.html ' + m['sept']['overlay.html'][:12] + ', pylons-real.js ' + m['sept']['mod/pylons-real.js'][:12] +
                 '; dv31 ' + m['dv31']['commit'][:8] + ' pilot.js ' + m['dv31']['pilot.js'][:12] + '; live ' + m['live']['commit'][:8] + ' pilot.js ' + m['live']['pilot.js'][:12] +
                 '; n4 ' + m['n4']['commit'][:8] + ' pilot-pylons.js ' + str(m['n4']['pilot-pylons.js'])[:12] + '; art1 ' + m['art1']['commit'][:8] + ' pilot-pylons.js ' + str(m['art1']['pilot-pylons.js'])[:12] +
                 ' pilot-budget.js ' + str(m['art1']['pilot-budget.js'])[:12] + '. Full list: bench/manifest.json')
    except Exception as e:
        note += '\n(no manifest: ' + str(e) + ')'
    blocks = []
    for p, pn in PLACES.items():
        rows = [(f'{h} m', f'{p}_{h}_35') for h in [40, 100, 233, 294, 500, 800, 1500, 2500]]
        blocks.append(grid(rows, cols, R, pn, None, None))
    stack(blocks, note, O / 'sheet.png')
    blocks = []
    for p, pn in PLACES.items():
        rows = [(f'{h} m\n{a} deg', f'{p}_{h}_{a}') for h in (100, 294, 1500) for a in (15, 60)]
        if any((B / v / f'{n}.png').exists() for _, n in rows for v in cols):
            blocks.append(grid(rows, cols, R, pn + ' (angles)', None, None))
    if blocks: stack(blocks, note, O / 'sheet-angles.png')
    acols = [v for v in ['sept', 'dv31', 'live', 'n4', 'art1'] if (B / v / 'anim_00.png').exists()]
    if acols:
        rows = [(f"#{k}\n{(R.get((acols[0], f'anim_{k:02d}')) or {}).get('ms', '')} ms", f'anim_{k:02d}') for k in range(12)]
        stack([grid(rows[:6], acols, R, 'The rise at Thorpe Marsh, 294 m (frames 0-5)', None, None),
               grid(rows[6:], acols, R, 'frames 6-11 (about 0.3 s apart)', None, None)], note, O / 'sheet-anim.png')


if __name__ == '__main__':
    main()
