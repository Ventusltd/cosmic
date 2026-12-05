"""OS grid parity: pilot-goto.js's 11 BNG functions vs their source bng.mjs (W10 CAPSTAN-41; THEODOLITE-19 STAR-1 #1).

Source: Ventusltd/globalgrid2050@9a12d0e24526a90dc1c75ac7d372c95e58d0c8ad
solar-design-studio/202609271853-site-world/world/bng.mjs:45-212 (families 144670-144680). The block between the
"OS National Grid (pure maths)" and "query classifier" markers in pilot-goto.js is evaluated on its own and compared
with the original over a lattice across GB. Needs node and the globalgrid2050 clone (skips otherwise).
Run: python3 -m pytest -q tools/explore/theme/test_pilot_bng.py
"""
from __future__ import annotations

import json, shutil, subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
GG = Path('/home/claude/src/globalgrid2050')
SHA = '9a12d0e24526a90dc1c75ac7d372c95e58d0c8ad'
PATH = 'solar-design-studio/202609271853-site-world/world/bng.mjs'


@pytest.mark.skipif(not shutil.which('node') or not (GG / '.git').exists(), reason='node or globalgrid2050 clone unavailable')
def test_goto_bng_matches_source(tmp_path):
    src = subprocess.run(['git', '-C', str(GG), 'show', f'{SHA}:{PATH}'], capture_output=True, text=True).stdout
    assert 'wgs84ToBng' in src
    (tmp_path / 'bng.mjs').write_text(src)
    goto = (HERE / 'pilot-goto.js').read_text()
    a = goto.index('OS National Grid (pure maths)'); a = goto.index('\n', a) + 1
    b = goto.index('// ----', a)
    (tmp_path / 'block.js').write_text(goto[a:b])
    (tmp_path / 't.mjs').write_text('''
import fs from 'node:fs';
const B = await import('./bng.mjs');
const G = new Function(fs.readFileSync(new URL('./block.js', import.meta.url), 'utf8') + '\\nreturn {bngToWgs84, wgs84ToBng, parseGridRef, gridRef};')();
const v = (p, k, i) => p[k] ?? p[i];
let maxEN = 0, maxLL = 0, diff = 0, n = 0;
for (let lat = 50; lat <= 58.5; lat += 0.37) for (let lon = -6; lon <= 1.7; lon += 0.29) {
  n++;
  const a = B.wgs84ToBng(lat, lon), b = G.wgs84ToBng(lat, lon);
  const ae = v(a, 'e', 0), an = v(a, 'n', 1);
  maxEN = Math.max(maxEN, Math.hypot(ae - v(b, 'e', 0), an - v(b, 'n', 1)));
  const c = B.bngToWgs84(ae, an), d = G.bngToWgs84(ae, an);
  maxLL = Math.max(maxLL, Math.abs(v(c, 'lat', 0) - v(d, 'lat', 0)), Math.abs(v(c, 'lon', 1) - v(d, 'lon', 1)));
  if (String(B.gridRef(ae, an, 10)) !== String(G.gridRef(ae, an, 10))) diff++;
}
const pb = B.parseGridRef('TQ 30624 78388'), pg = G.parseGridRef('TQ 30624 78388');
console.log(JSON.stringify({n, maxEN, maxLL, diff, parse: [v(pb, 'e', 0), v(pb, 'n', 1), v(pg, 'e', 0), v(pg, 'n', 1)]}));
''')
    r = subprocess.run(['node', 't.mjs'], capture_output=True, text=True, cwd=tmp_path, timeout=120)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out['n'] > 600
    assert out['maxEN'] < 1e-6, out          # metres
    assert out['maxLL'] < 1e-12, out         # degrees
    assert out['diff'] == 0, out             # 10-figure grid references identical
    assert out['parse'][:2] == out['parse'][2:] == [530624, 178388], out
