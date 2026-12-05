"""Pilot places for Explore Code (HOTBAR-36): real coordinates found in the estate's own code files.

Writes theme/pilot-places.json (schema explore-pilot-places-v1), which pilot.html reads as pilot/places.json.

Rules (never invent a location):
- A place is a coordinate pair written in a code file listed in build_graph.json, read from the clone at the
  build commit (git show <commit>:<path>), inside Great Britain and Ireland (lat 49.8..60.95, lon -10.7..1.9).
  Forms read: `lat: N ... lon|lng: N` within one statement, and bare pairs `N, N` that fall inside those bounds
  in only one order (lat,lon or lon,lat). A pair that fits both orders is skipped.
- Pairs within ~110 m (3 decimals) merge into one place. Its name is a quoted name/label/title/site string on the
  same line as the coordinate when there is one, otherwise "Coordinate in <file title>".
- Every place lists the files that mention it with their clean-contract key
  "<repo>@<commit> <path>:<line>-<line> <blob>", the line, and the section page.
- Context drawn round a place (all OpenStreetMap ODbL, as published in the GridAtlas atlas-v9 release in the
  estate): grid lines of 132/275/400 kV within RADIUS_KM, and substations (points) within RADIUS_KM, for the
  HUD's nearest asset and the pylons. Their key names the geojson file in the gridatlas clone.
- Clipping: a line is cut into runs of consecutive vertices inside RADIUS_KM (each run extended by one vertex at
  either end so it reaches the edge); separate runs stay separate polylines and are never joined across a gap.

Derived-cache exception (photon rule): pilot-places.json is a small DERIVED CACHE, not a copy of a dataset. It holds
rounded subsets (<= 24 line runs and <= 12 substations within RADIUS_KM of each code place) of the GridAtlas
atlas-v9 release named in GA_REL, pinned by commit and blob in context_sources, so the first view draws without a
network fetch. The live Pilot grid layers (pilot-grid.js) stream the current GridAtlas release instead; the two
releases can differ, and the file says which one it used (cache_exception).
"""
from __future__ import annotations

import argparse, json, math, re, subprocess
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = Path('/home/claude/src')
GA_REL = 'atlas/releases/202608292126-atlas-v9/data'
LAT0, LAT1, LON0, LON1 = 49.8, 60.95, -10.7, 1.9
RADIUS_KM = 6.0
MAX_PLACES = 240
MAX_PER_FILE = 12
NUM = r'(-?\d{1,3}\.\d{3,10})'
RE_PAIR = re.compile(NUM + r'\s*,\s*' + NUM)
RE_LATLON = re.compile(r'\blat(?:itude)?["\']?\s*[:=]\s*' + NUM + r'[^\n;]{0,80}?\b(?:lon|lng|long|longitude)["\']?\s*[:=]\s*' + NUM, re.I)
RE_LONLAT = re.compile(r'\b(?:lon|lng|long|longitude)["\']?\s*[:=]\s*' + NUM + r'[^\n;]{0,80}?\blat(?:itude)?["\']?\s*[:=]\s*' + NUM, re.I)
RE_NAME = re.compile(r'\b(?:name|label|title|site|substation|place)["\']?\s*[:=]\s*["\']([A-Za-z][^"\'\n]{2,60})["\']')


def inb(lat: float, lon: float) -> bool:
    return LAT0 <= lat <= LAT1 and LON0 <= lon <= LON1


def scan_text(text: str):
    """Yield (lat, lon, line_no, name_or_None) for coordinates in text, per the rules above."""
    for no, line in enumerate(text.split('\n'), 1):
        if len(line) > 4000:
            continue
        found = []
        for m in RE_LATLON.finditer(line):
            found.append((float(m.group(1)), float(m.group(2))))
        for m in RE_LONLAT.finditer(line):
            found.append((float(m.group(2)), float(m.group(1))))
        if not found:
            for m in RE_PAIR.finditer(line):
                a, b = float(m.group(1)), float(m.group(2))
                ab, ba = inb(a, b), inb(b, a)
                if ab and not ba:
                    found.append((a, b))
                elif ba and not ab:
                    found.append((b, a))
        if not found:
            continue
        nm = RE_NAME.search(line)
        for lat, lon in found:
            if inb(lat, lon):
                yield lat, lon, no, (nm.group(1).strip() if nm else None)


def git(repo: Path, *args: str, inp: str | None = None) -> str:
    return subprocess.run(['git', '-C', str(repo), *args], input=inp, capture_output=True, text=True, errors='replace').stdout


def blobs(repo: Path, commit: str, paths: list[str]) -> dict[str, str]:
    out = git(repo, 'cat-file', '--batch-check', inp=''.join(f'{commit}:{p}\n' for p in paths))
    res = {}
    for p, line in zip(paths, out.splitlines()):
        parts = line.split()
        res[p] = parts[0] if len(parts) >= 2 and parts[1] == 'blob' else '-'
    return res


def km(a, b):
    kx = 111.32 * math.cos(math.radians((a[0] + b[0]) / 2))
    return math.hypot((a[0] - b[0]) * 111.32, (a[1] - b[1]) * kx)


def build(graph_path: Path) -> dict:
    g = json.loads(graph_path.read_text())
    commits = {r['repo']: r['commit'] for r in g['repos']}
    by_repo = defaultdict(list)
    for f in g['files']:
        by_repo[f['repo']].append(f)
    hits = []  # (lat, lon, file, line, name)
    for repo, fl in sorted(by_repo.items()):
        clone = SRC / repo
        if not clone.is_dir():
            continue
        bl = blobs(clone, commits[repo], [f['path'] for f in fl])
        for f in fl:
            if f['lines'] > 20000:
                continue
            text = git(clone, 'show', f'{commits[repo]}:{f["path"]}')
            if not text or len(text) > 3_000_000:
                continue
            seen, named, plain = set(), [], []
            for lat, lon, no, nm in scan_text(text):
                k = (round(lat, 3), round(lon, 3))
                if k in seen:
                    continue
                seen.add(k)
                (named if nm else plain).append((lat, lon, no, nm))
            for lat, lon, no, nm in (named + plain)[:MAX_PER_FILE]:
                hits.append((lat, lon, f, no, nm, bl.get(f['path'], '-')))
    places = {}
    for lat, lon, f, no, nm, blob in hits:
        k = (round(lat, 3), round(lon, 3))
        p = places.setdefault(k, {'lat': round(lat, 6), 'lon': round(lon, 6), 'names': [], 'files': {}})
        if nm and nm not in p['names']:
            p['names'].append(nm)
        if f['id'] not in p['files']:
            key = f'{f["repo"]}@{commits[f["repo"]]} {f["path"]}:{no}-{no} {blob}'
            p['files'][f['id']] = {'id': f['id'], 'title': f['title'], 'line': no, 'key': key, 'section': f['section'],
                                   'block': f['block'], 'url': f's/{f["section"]:04d}.html#f{f["block"]}', 'role': f.get('role') or 'other'}
    ranked = sorted(places.values(), key=lambda p: (-len(p['files']), -len(p['names']), p['lat'], p['lon']))[:MAX_PLACES]
    # context: grid lines and substations near each place (OSM ODbL via the GridAtlas atlas-v9 release)
    ga = SRC / 'gridatlas'
    ga_commit = git(ga, 'rev-parse', 'HEAD').strip()
    lines_by_kv = {}
    for kv in ('400', '275', '132'):
        p = ga / GA_REL / f'grid_{kv}kv.geojson'
        if not p.exists():
            continue
        L = []
        for ft in json.loads(p.read_text()).get('features', []):
            geo = ft.get('geometry') or {}
            cs = [geo['coordinates']] if geo.get('type') == 'LineString' else geo.get('coordinates', []) if geo.get('type') == 'MultiLineString' else []
            for c in cs:
                if len(c) >= 2:
                    L.append(c)
        lines_by_kv[kv] = L
    subs = []
    sp = ga / GA_REL / 'grid_substations.geojson'
    if sp.exists():
        for ft in json.loads(sp.read_text()).get('features', []):
            geo = ft.get('geometry') or {}
            if geo.get('type') == 'Point':
                subs.append((geo['coordinates'][1], geo['coordinates'][0], (ft.get('properties') or {}).get('name') or ''))
    blob_of = {}
    for name in [f'grid_{kv}kv.geojson' for kv in lines_by_kv] + ['grid_substations.geojson']:
        blob_of[name] = blobs(ga, ga_commit, [f'{GA_REL}/{name}']).get(f'{GA_REL}/{name}', '-')
    out_places = []
    for i, p in enumerate(ranked):
        c = (p['lat'], p['lon'])
        near_lines = []
        for kv, L in lines_by_kv.items():
            for coords in L:
                for pts in clip_runs(coords, c):
                    near_lines.append({'kv': kv, 'c': [[round(q[0], 5), round(q[1], 5)] for q in pts]})
        near_lines = near_lines[:24]
        near_subs = sorted(([round(s[0], 5), round(s[1], 5), s[2][:60]] for s in subs if km(c, (s[0], s[1])) <= RADIUS_KM),
                           key=lambda s: km(c, (s[0], s[1])))[:12]
        name = p['names'][0] if p['names'] else 'Coordinate in ' + next(iter(p['files'].values()))['title']
        out_places.append({'i': i, 'name': name, 'other_names': p['names'][1:4], 'lat': p['lat'], 'lon': p['lon'],
                           'files': sorted(p['files'].values(), key=lambda x: x['id'])[:12], 'n_files': len(p['files']),
                           'lines': near_lines, 'subs': near_subs})
    return {
        'schema': 'explore-pilot-places-v1', 'cut': g.get('cut'), 'rules': __doc__.strip().split('\n\n')[1],
        'context_sources': {
            'lines': [f'gridatlas@{ga_commit} {GA_REL}/grid_{kv}kv.geojson {blob_of.get(f"grid_{kv}kv.geojson", "-")}' for kv in lines_by_kv],
            'substations': f'gridatlas@{ga_commit} {GA_REL}/grid_substations.geojson {blob_of.get("grid_substations.geojson", "-")}',
            'licence': 'OpenStreetMap contributors, ODbL 1.0'},
        'cache_exception': {'kind': 'derived cache (photon rule exception)', 'source_release': GA_REL,
                            'note': 'Rounded line/substation subsets within %g km of each code place; the live grid layers stream the current GridAtlas release.' % RADIUS_KM},
        'places': out_places,
    }


def clip_runs(coords, c, radius_km=RADIUS_KM):
    """Clip a polyline ([lon, lat] vertices) to the circle of radius_km round c = (lat, lon), segment by segment.

    Each segment is cut exactly where it crosses the circle (on a local tangent plane at c, R 6378.137 km), so no
    vertex inside is dropped and the line ends on the circle. Pieces chain into one run only where they connect (the
    segment ended inside and the next starts there); a line that leaves and re-enters gives separate runs, never a
    chord across the gap."""
    lat0, lon0 = c
    k = math.pi / 180 * 6378.137
    kx = k * math.cos(math.radians(lat0))
    P = [((q[0] - lon0) * kx, (q[1] - lat0) * k) for q in coords]
    back = lambda x, y: [lon0 + x / kx, lat0 + y / k]
    runs, cur = [], None
    for i in range(len(P) - 1):
        (ax, ay), (bx, by) = P[i], P[i + 1]
        dx, dy = bx - ax, by - ay
        A = dx * dx + dy * dy
        B = 2 * (ax * dx + ay * dy)
        C = ax * ax + ay * ay - radius_km * radius_km
        if A == 0:
            cur = None if C > 0 else cur
            continue
        disc = B * B - 4 * A * C
        if disc <= 0:
            cur = None
            continue
        r = math.sqrt(disc)
        t0, t1 = max(0.0, (-B - r) / (2 * A)), min(1.0, (-B + r) / (2 * A))
        if t0 >= t1:
            cur = None
            continue
        p0 = coords[i] if t0 == 0 else back(ax + dx * t0, ay + dy * t0)
        p1 = coords[i + 1] if t1 == 1 else back(ax + dx * t1, ay + dy * t1)
        if cur is not None and t0 == 0:
            cur.append(p1)
        else:
            cur = [p0, p1]
            runs.append(cur)
        if t1 < 1:
            cur = None
    return runs


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--graph', default='/tmp/site8/explore-code/build_graph.json')
    ap.add_argument('--out', default=str(HERE / 'pilot-places.json'))
    a = ap.parse_args(argv)
    data = build(Path(a.graph))
    Path(a.out).write_text(json.dumps(data, separators=(',', ':'), ensure_ascii=False))
    print(f'{len(data["places"])} places -> {a.out} ({Path(a.out).stat().st_size} bytes)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
