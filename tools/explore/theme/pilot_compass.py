"""Build theme/pilot-compass.js: GridAtlas SatNav compass, orientation and GPS code vendored verbatim into Drone View.

Sources are read with `git show <commit>:<path>` from the GridAtlas clone (Ventusltd/gridatlas, Apache-2.0) at the
PR #168 branch head engineering/pilotnav-v9224. Each blob id is checked before use. Rules (as pilot_estate.py):
  * ES modules: every line is kept; only 'export ' is removed, and an 'import {..} from' / 'export {..} from' line
    becomes one 'const {..} = M[...]' line (same line count). Nothing else changes.
  * Dock and compass DOM modules: the named line ranges are copied with NO change at all, inside a glue scope.
Run: python3 pilot_compass.py [--check] [--out PATH]   (GRIDATLAS=/path/to/clone overrides the clone path)
Apache-2.0.
"""
from __future__ import annotations

import os, posixpath, re, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLONE = Path(os.environ.get('GRIDATLAS', '/home/claude/gridatlas'))
REPO = 'Ventusltd/gridatlas'
COMMIT = 'c7c463a22bcebd082f7bb27eec77785c97ca1af2'   # engineering/pilotnav-v9224 (PR #168)
V = 'tools/satnav/vendor/9698781539e549deaa6ecaa4a2b34610c1f9fd29'
O = 'tools/satnav/orientation'
GEODESY = f'{V}/vendor/grid-distance-maths/src/geodesy.mjs'
GEODESY_BLOB = '5a0320ca6db05273fae14f786b20223b088bc60b'   # identical blob already vendored in pilot-estate.js -> PILOT.geo
# (path, blob) in dependency order
MODULES = [
    (f'{V}/nav/compass.mjs', '9813532f1df0ee0a6e99ab6952087d64814586ce'),
    ('tools/satnav/field-reliability/state.mjs', '65be28ceecca12c214fac0595f1599b935653d9f'),
    (f'{O}/wmm2025.mjs', 'c29e0dd59b9ab47f0d4d3733af66d30a6dfa21ca'),
    (f'{O}/heading.mjs', '4a72e94ee1fa07dc69650adafa25b6e3f9eddf2e'),
    (f'{O}/orient17a-v9212-heading.mjs', '265af1405ed7f635c67b2cd8b6b20ac1f4b1536a'),
    (f'{O}/orient17a-v9221-heading.mjs', '7588489c5fa31e028a9b9ecf54190b5d09b4b672'),
    (f'{O}/orient17a-heading-filter.mjs', 'ab70689f6f40587a97c2cc049b17dcb3779ad70f'),
    (f'{O}/orient17a-v9212-navigation.mjs', '0a897653a7f96c45d732886f0b48093aedb05b67'),
    (f'{O}/orient17a-v9221-navigation.mjs', 'fe53fdcf18bf5aed593c3ebb712cf66aaae09eaa'),
    (f'{O}/orient17a-v9221-event-clock.mjs', '623804fce76c191118a45834b94e01d759b573e1'),
]
# the API Drone View uses (flat): later modules win, matching the V9.221 boundary SatNav itself imports
FLAT_FROM = [f'{V}/nav/compass.mjs', 'tools/satnav/field-reliability/state.mjs', f'{O}/orient17a-heading-filter.mjs',
             f'{O}/orient17a-v9221-heading.mjs', f'{O}/orient17a-v9221-navigation.mjs', f'{O}/orient17a-v9221-event-clock.mjs']
RANGES = {
    'dock': ('atlas/modules/202612020205-unified-satnav-dock.js', 'ede342d6aa58e5afd5feefd40dce23cc864bda34'),
    'compass': ('atlas/modules/202612041230-orient17a-compass.js', '8dc35de9cced2254900cb656c1a49546bc14e5f4'),
}
GLUE = HERE / 'compass-glue.js'


def git(*a: str) -> str:
    r = subprocess.run(['git', '-C', str(CLONE), *a], capture_output=True, text=True)
    if r.returncode: raise SystemExit(r.stderr)
    return r.stdout


def source(path: str, blob: str) -> str:
    got = git('rev-parse', f'{COMMIT}:{path}').strip()
    if got != blob: raise SystemExit(f'blob mismatch for {path}: {got} != {blob}')
    return git('cat-file', 'blob', blob)


def _key(base: str, rel: str) -> str:
    return posixpath.normpath(posixpath.join(posixpath.dirname(base), rel))


def _braces(spec: str) -> str:
    return '{' + ','.join(p.strip().replace(' as ', ': ') for p in spec.split(',')) + '}'


def convert(path: str, text: str):
    """Return (lines, exported names, re-exports {name: key})."""
    out, names, reexp = [], [], {}
    for ln in text.split('\n'):
        m = re.match(r"^import\s*\{([^}]*)\}\s*from\s*'([^']+)';\s*$", ln)
        e = re.match(r"^export\s*\{([^}]*)\}\s*from\s*'([^']+)';\s*$", ln)
        if m or e:
            spec, rel = (m or e).groups(); k = _key(path, rel)
            ref = 'M.geodesy' if k == GEODESY else f"M[{k!r}]".replace("'", '"')
            out.append(f'const {_braces(spec)} = {ref};')
            if e: names += [p.strip().split(' as ')[-1] for p in spec.split(',')]
            continue
        if ln.startswith('import '): raise SystemExit(f'unsupported import in {path}: {ln}')
        if ln.startswith('export '):
            rest = ln[len('export '):]
            f = re.match(r'(?:async\s+)?(?:function\*?|class)\s+([A-Za-z_$][\w$]*)', rest)
            if f: names.append(f.group(1))
            elif rest.startswith(('const ', 'let ', 'var ')):
                decl = rest.split(' ', 1)[1]
                depth, cur, parts = 0, '', []
                for ch in decl:
                    if ch in '([{': depth += 1
                    elif ch in ')]}': depth -= 1
                    if ch == ',' and depth == 0: parts.append(cur); cur = ''
                    else: cur += ch
                parts.append(cur)
                names += [re.match(r'\s*([A-Za-z_$][\w$]*)\s*=', p).group(1) for p in parts if re.match(r'\s*([A-Za-z_$][\w$]*)\s*=', p)]
            else: raise SystemExit(f'unsupported export in {path}: {ln}')
            out.append(rest); continue
        out.append(ln)
    if out and out[-1] == '': out.pop()
    return out, names


def lines_of(name: str, a: int, b: int) -> list[str]:
    path, blob = RANGES[name]
    return source(path, blob).split('\n')[a - 1:b]


def build() -> str:
    head = ["/* Drone View compass, orientation and you-are-here (HWY lane COMPASS, BEARING-29). Generated by pilot_compass.py; do not edit by hand.",
            "   GridAtlas SatNav code, vendored verbatim from Ventusltd/gridatlas (Apache-2.0, Ventus Ltd)",
            f"   @{COMMIT} (branch engineering/pilotnav-v9224, PR #168). Blob = git object id of the origin file:"]
    for p, b in MODULES: head.append(f'     {p} blob {b} (ES module: only export/import lines rewritten)')
    for n, (p, b) in RANGES.items(): head.append(f'     {p} blob {b} (line ranges copied unchanged; see the // >>> markers)')
    head += [f'     {GEODESY} blob {GEODESY_BLOB}: not copied again; bound to PILOT.geo (the same blob, vendored in pilot-estate.js).',
             "   SatNav rules kept: GPS and the device compass start only on a user tap (never on load); denied or unavailable reads",
             "   'Location unknown'; a true device heading needs iOS webkitCompassHeading plus a fresh GPS fix (WMM2025 declination),",
             "   otherwise the heading is unknown. The HUD tape shows the camera heading (true north, heading-up); the cyan bug is the",
             "   great-circle bearing to the target at R = 6378.137 km (SatNav geometry). Not live telemetry; not a route.",
             "   Drone View glue: Apache-2.0. WMM2025 coefficients: NOAA NCEI / BGS, public domain (see the wmm2025 block). */",
             "(function () {",
             "  'use strict';",
             "  var W = typeof window !== 'undefined' ? window : globalThis;",
             "  var P = W.PILOT || null;",
             "  var GEO = (P && P.geo) || null;",
             "  if (!GEO && typeof module === 'object' && typeof require === 'function') { try { GEO = require('./pilot-estate.js').geo; } catch (e) { GEO = null; } }",
             "  // PILOT.geo is looked up at call time, so the load order against pilot-estate.js does not matter",
             "  function G() { return (P && P.geo) || (W.PILOT && W.PILOT.geo) || GEO || {}; }",
             "  function lazy(n) { return function () { return G()[n].apply(null, arguments); }; }",
             "  var M = { geodesy: { distanceKm: lazy('distanceKm'), initialBearingDeg: lazy('initialBearingDeg'), geodesicCircle: lazy('geodesicCircle'), destinationPoint: lazy('destinationPoint') } };"]
    body = []
    for p, b in MODULES:
        lines, names = convert(p, source(p, b))
        body.append(f'  M[{p!r}] = (function () {{'.replace("'", '"'))
        body.append(f'// >>> {p} begin')
        body += lines
        body.append(f'// <<< {p} end')
        body.append('    return { ' + ', '.join(f'{n}: {n}' for n in names) + ' };')
        body.append('  })();')
    body.append('  M.flat = Object.assign({}, ' + ', '.join(f'M["{p}"]' for p in FLAT_FROM) + ');')
    glue = []
    for ln in GLUE.read_text().split('\n'):
        m = re.match(r'^//@@VENDOR (\w+) (\d+) (\d+)$', ln)
        if m:
            n, a, b = m.group(1), int(m.group(2)), int(m.group(3))
            glue.append(f'// >>> {n} {a}-{b} begin'); glue += lines_of(n, a, b); glue.append(f'// <<< {n} {a}-{b} end')
        else: glue.append(ln)
    if glue and glue[-1] == '': glue.pop()
    return '\n'.join(head + body + glue + ['})();', ''])


if __name__ == '__main__':
    out = Path(sys.argv[sys.argv.index('--out') + 1]) if '--out' in sys.argv else HERE / 'pilot-compass.js'
    js = build()
    if '--check' in sys.argv:
        sys.exit(0 if out.exists() and out.read_text() == js else 'pilot-compass.js is stale')
    out.write_text(js); print(out, len(js), 'bytes')
