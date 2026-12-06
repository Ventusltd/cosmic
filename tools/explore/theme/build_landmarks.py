#!/usr/bin/env python3
"""Build pilot-landmarks.json: the Grid Highway landmark seed (Drone View, lane ARRIVALS ARR-1, package WP16).

Landmark rule (owner addendum 3, 2026-12-06 15:08 Europe/London; mirrored exactly by the pure part of
pilot-landmarks.js, which tests run in node against this script):
  REPD status is 'operational' AND
    (technology solar or solar_roof with capacity_mw strictly above SOLAR_MW_GT, OR
     technology bess with capacity_mw strictly above BESS_MW_GT)
  A blank, missing or non-numeric capacity is never a landmark (unknown is not assumed). A record without a usable
  latitude/longitude cannot be marked and is left out.

Input: the GridAtlas browser registry of the Renewable Energy Planning Database (DESNZ, OGL v3), the same file
pilot-repd.js streams. Default path: the local GridAtlas checkout. The output records the file's sha256, its
dataset label and generation, and the GridAtlas commit it was read at.

Usage:
  python3 build_landmarks.py [--registry PATH] [--out PATH] [--commit SHA] [--built YYYY-MM-DD] [--allow-change]
  python3 build_landmarks.py --check      # rebuild in memory and compare records with the shipped seed
The script fails when the count is not EXPECT_RECORDS unless --allow-change is given.
Standard library only. Licence: as the theme (Apache-2.0).
"""
from __future__ import annotations

import argparse, datetime as dt, hashlib, json, math, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# ---- thresholds: named constants, with their source and the extract they were checked against
SOLAR_MW_GT = 48.0      # solar (ground or roof): capacity strictly above 48 MW (owner addendum 3, 2026-12-06)
BESS_MW_GT = 100.0      # battery storage: capacity strictly above 100 MW (owner addendum 3, 2026-12-06)
STATUS_OK = 'operational'
SOLAR_TECH = ('solar', 'solar_roof')
BESS_TECH = ('bess',)
THRESHOLD_SOURCE = ('Owner addendum 3 (2026-12-06 15:08 Europe/London): landmark projects are REPD records with status '
                    'operational, solar over 48 MW or battery storage over 100 MW; strictly greater; unknown capacity is not a landmark.')
SITE_MERGE_M = 50.0     # records within 50 m are one site (Cleve Hill: solar 6502 and battery 7856 share one point)
R_M = 6378137.0         # shared geodesy (grid-distance-maths): 6378.137 km

DEFAULT_REGISTRY = Path('/home/claude/gridatlas/data/repd_browser_registry_202611132345.json')
DEFAULT_COMMIT = '98b5004c'
EXPECT_RECORDS, EXPECT_SITES = 30, 29
SCHEMA = 'pilot.landmarks.v1'
REG_SCHEMA = 'gridatlas.browser-registry.v1'
KEEP = ('repd_ref', 'name', 'technology', 'repd_technology', 'capacity_mw', 'status', 'latitude', 'longitude',
        'repd_operator_or_applicant', 'applicant_publication_state', 'source_record_updated', 'source_row_sha256',
        'county', 'region', 'country')
_NUM = re.compile(r'^\s*-?\d+(\.\d+)?\s*$')


def capacity(r: dict) -> float | None:
    """capacity_mw as a finite number, or None (blank, missing, boolean or non-numeric text)."""
    v = r.get('capacity_mw')
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(v) else None
    if isinstance(v, str) and _NUM.match(v):
        return float(v)
    return None


_COORD = re.compile(r'^\s*[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?\s*$')


def _coord(v) -> float | None:
    """A finite number, or numeric text (same pattern as the JS rule); anything else is None."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        f = float(v)
    elif isinstance(v, str) and _COORD.match(v):
        f = float(v)
    else:
        return None
    return f if math.isfinite(f) else None


def is_landmark(r: dict) -> bool:
    if not isinstance(r, dict) or str(r.get('status') or '').strip().lower() != STATUS_OK:
        return False
    la, lo = _coord(r.get('latitude')), _coord(r.get('longitude'))
    if la is None or lo is None or abs(la) > 90 or abs(lo) > 180:
        return False
    mw, tech = capacity(r), r.get('technology')
    if mw is None:
        return False
    return (tech in SOLAR_TECH and mw > SOLAR_MW_GT) or (tech in BESS_TECH and mw > BESS_MW_GT)


def tour_key(r: dict):
    """Fixed tour order: south to north (latitude), then west to east, then REPD ref as text."""
    return (_coord(r.get('latitude')), _coord(r.get('longitude')), str(r.get('repd_ref')))


def select(records) -> list[dict]:
    return sorted((r for r in records if is_landmark(r)), key=tour_key)


def dist_m(a, b) -> float:
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(b[1] - a[1]) / 2) ** 2
    return 2 * R_M * math.asin(min(1.0, math.sqrt(h)))


def sites(selected) -> list[list[dict]]:
    """Group records (already in tour order) into sites: a record within SITE_MERGE_M of a site's first record joins it."""
    out: list[list[dict]] = []
    for r in selected:
        p = (_coord(r['latitude']), _coord(r['longitude']))
        for s in out:
            if dist_m((_coord(s[0]['latitude']), _coord(s[0]['longitude'])), p) <= SITE_MERGE_M:
                s.append(r)
                break
        else:
            out.append([r])
    return out


def build(registry: Path, commit: str, built: str) -> dict:
    raw = registry.read_bytes()
    reg = json.loads(raw)
    if reg.get('schema') != REG_SCHEMA or not isinstance(reg.get('records'), list):
        raise SystemExit(f'{registry}: not a {REG_SCHEMA} registry')
    src = reg.get('source') or {}
    sel = select(reg['records'])
    label = f"{src.get('dataset', 'REPD')} · {src.get('publisher', 'DESNZ')}; GridAtlas registry generation {reg.get('generation')}"
    return {
        'schema': SCHEMA,
        'thresholds': {'solar_mw_gt': SOLAR_MW_GT, 'bess_mw_gt': BESS_MW_GT, 'status': STATUS_OK,
                       'solar_technologies': list(SOLAR_TECH), 'bess_technologies': list(BESS_TECH),
                       'strict': True, 'blank_capacity': 'never a landmark', 'source': THRESHOLD_SOURCE},
        'source': {'file': f'data/{registry.name}', 'repo': 'Ventusltd/gridatlas', 'commit': commit,
                   'registry_schema': reg.get('schema'), 'generation': reg.get('generation'),
                   'dataset': src.get('dataset'), 'publisher': src.get('publisher'),
                   'upstream_sha256': src.get('sha256'), 'records_in_registry': len(reg['records']),
                   'licence': 'Contains public sector information licensed under the Open Government Licence v3.0'},
        'extract_label': label,
        'source_sha256': hashlib.sha256(raw).hexdigest(),
        'built': built,
        'note': 'Seed only: replaced in the browser by the live REPD register when it loads. Illustrative public data, not live.',
        'records': [{k: r.get(k) for k in KEEP} for r in sel],
    }


def dumps(doc: dict) -> str:
    head = {k: v for k, v in doc.items() if k != 'records'}
    lines = json.dumps(head, ensure_ascii=False, indent=1)[:-2]
    recs = ',\n'.join('  ' + json.dumps(r, ensure_ascii=False, separators=(',', ':')) for r in doc['records'])
    return lines + ',\n "records": [\n' + recs + '\n ]\n}\n'


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--registry', type=Path, default=DEFAULT_REGISTRY)
    ap.add_argument('--out', type=Path, default=HERE / 'pilot-landmarks.json')
    ap.add_argument('--commit', default=DEFAULT_COMMIT)
    ap.add_argument('--built', default=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d'))
    ap.add_argument('--allow-change', action='store_true')
    ap.add_argument('--check', action='store_true', help='compare a fresh build with --out; write nothing')
    a = ap.parse_args(argv)
    doc = build(a.registry, a.commit, a.built)
    n, s = len(doc['records']), len(sites(doc['records']))
    if not a.allow_change and (n != EXPECT_RECORDS or s != EXPECT_SITES):
        print(f'landmark count changed: {n} records / {s} sites (expected {EXPECT_RECORDS} / {EXPECT_SITES}); '
              'rerun with --allow-change if the registry update is intended', file=sys.stderr)
        return 1
    if a.check:
        old = json.loads(a.out.read_text(encoding='utf-8'))
        same = old.get('records') == doc['records'] and old.get('source_sha256') == doc['source_sha256']
        print(f"{'OK' if same else 'DIFFERS'}: {n} records, {s} sites, sha256 {doc['source_sha256']}")
        return 0 if same else 1
    a.out.write_text(dumps(doc), encoding='utf-8')
    print(f"wrote {a.out}: {n} records, {s} sites, source sha256 {doc['source_sha256']}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
