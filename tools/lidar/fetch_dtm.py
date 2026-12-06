#!/usr/bin/env python3
"""Download the Environment Agency 1 m LiDAR DTM for one OS 10 km square (TRIGPOINT-62, LiDAR PoC).

Free sources only, tried in this order:
  1. Source Cooperative "rebalance-earth/ea-dem" COGs (EA LIDAR Composite DTM 1 m, OGL v3, EPSG:27700,
     5 km tiles named <10km square><quadrant>_DTM_1m.tif, e.g. TR06ne_DTM_1m.tif). The STAC item list
     ea-lidar-dtm-1m-items.json gives the hrefs (DTM/DEFLATE/...); the LERC copy (2 cm max error, smaller) is tried
     first at the same name under DTM/LERC/.
  2. The EA's own WCS 2.0.1 GetCoverage service for the same product (the service the estate already used;
     ventus-grid-engine docs/site-tile.md). It refused about 10 requests in 3 minutes, so requests are 40 s apart.

Writes <out>/*.tif and <out>/sources.json (URL, bytes, sha256 of every file). Standard library only.
Run:  python3 fetch_dtm.py --square TR06 --out work/src [--source auto|sourcecoop|ea-wcs]
"""
from __future__ import annotations

import argparse, hashlib, json, sys, time, urllib.error, urllib.request
from pathlib import Path

SC_BASE = 'https://data.source.coop/rebalance-earth/ea-dem/'
SC_ITEMS = SC_BASE + 'ea-lidar-dtm-1m-items.json'
WCS_BASE = 'https://environment.data.gov.uk/spatialdata/lidar-composite-digital-terrain-model-dtm-1m/wcs'
WCS_COVERAGE = '13787b9a-26a4-4775-8523-806d13af58fc__Lidar_Composite_Elevation_DTM_1m'
UA = 'cosmic-lidar-poc/1 (GitHub Actions)'
QUADS = {'sw': (0, 0), 'se': (5000, 0), 'nw': (0, 5000), 'ne': (5000, 5000)}


def os_ref_to_en(ref: str) -> tuple[int, int]:
    """OS grid reference of a 10 km square ('TR06') -> (easting, northing) of its south-west corner in metres."""
    ref = ref.strip().upper().replace(' ', '')
    if len(ref) != 4 or not ref[:2].isalpha() or not ref[2:].isdigit():
        raise ValueError(f'expected a 10 km square like TR06, got {ref!r}')
    def idx(c):
        i = ord(c) - ord('A')
        return i - 1 if i > 7 else i          # the grid has no I
    l1, l2 = idx(ref[0]), idx(ref[1])
    e100 = ((l1 - 2) % 5) * 5 + (l2 % 5)
    n100 = (19 - (l1 // 5) * 5) - (l2 // 5)
    return e100 * 100000 + int(ref[2]) * 10000, n100 * 100000 + int(ref[3]) * 10000


def _get(url: str, timeout: int = 120, method: str = 'GET') -> urllib.request.addinfourl:
    req = urllib.request.Request(url, method=method, headers={'User-Agent': UA})
    return urllib.request.urlopen(req, timeout=timeout)


def _download(url: str, dst: Path, tries: int = 3) -> dict:
    for k in range(tries):
        try:
            h = hashlib.sha256(); n = 0; t0 = time.time()
            with _get(url, timeout=300) as r, open(dst, 'wb') as f:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b); h.update(b); n += len(b)
            return {'url': url, 'file': dst.name, 'bytes': n, 'sha256': h.hexdigest(), 'seconds': round(time.time() - t0, 1)}
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if isinstance(e, urllib.error.HTTPError) and e.code in (403, 404):
                raise
            print(f'  retry {k + 1}/{tries} {url}: {e}', file=sys.stderr); time.sleep(10 * (k + 1))
    raise RuntimeError(f'could not download {url}')


def _exists(url: str) -> bool:
    try:
        with _get(url, timeout=60, method='HEAD') as r:
            return r.status == 200
    except Exception:
        return False


def sourcecoop_hrefs(square: str) -> list[str]:
    """DEFLATE hrefs of the 5 km tiles in this square, from the STAC item list (fallback: the known file names)."""
    sq = square.upper()
    try:
        with _get(SC_ITEMS, timeout=300) as r:
            items = json.load(r)
        hrefs = []
        for f in items.get('features', []):
            tile = str(f.get('properties', {}).get('ea:os_grid_tile', ''))
            if tile.upper().startswith(sq) and len(tile) == len(sq) + 2:
                href = (f.get('assets', {}).get('dtm') or {}).get('href')
                if href:
                    hrefs.append(href)
        print(f'STAC: {len(hrefs)} tiles for {sq}')
        if hrefs:
            return sorted(hrefs)
    except Exception as e:
        print(f'STAC item list unavailable ({e}); using the file-name pattern', file=sys.stderr)
    return [f'{SC_BASE}DTM/DEFLATE/{sq}{q}_DTM_1m.tif' for q in QUADS]


def fetch_sourcecoop(square: str, out: Path) -> list[dict]:
    got = []
    for href in sourcecoop_hrefs(square):
        name = href.rsplit('/', 1)[1]
        lerc = href.replace('/DTM/DEFLATE/', '/DTM/LERC/')
        for url, variant in ((lerc, 'LERC'), (href, 'DEFLATE')):
            if url == lerc and (lerc == href or not _exists(lerc)):
                continue
            try:
                rec = _download(url, out / name); rec['variant'] = variant
                got.append(rec); print(f"  {name} {variant} {rec['bytes']:,} B in {rec['seconds']} s"); break
            except urllib.error.HTTPError as e:
                print(f'  {url}: HTTP {e.code}', file=sys.stderr)
    return got


def fetch_wcs(square: str, out: Path, pause: float = 40.0) -> list[dict]:
    e0, n0 = os_ref_to_en(square)
    cuts = [0, 3400, 6800, 10000]          # 3 x 3 boxes of <= 3.4 km (<= 46 MB float32 each)
    got = []
    for j in range(3):
        for i in range(3):
            a, b, c, d = e0 + cuts[i], e0 + cuts[i + 1], n0 + cuts[j], n0 + cuts[j + 1]
            url = (f'{WCS_BASE}?service=WCS&version=2.0.1&request=GetCoverage&CoverageId={WCS_COVERAGE}'
                   f'&format=image/tiff&subset=E({a},{b})&subset=N({c},{d})')
            if got:
                time.sleep(pause)           # polite pace (estate rule: >= 40 s apart)
            rec = _download(url, out / f'{square}_wcs_{i}{j}.tif'); rec['variant'] = 'WCS float32'
            got.append(rec); print(f"  box {i}{j} {rec['bytes']:,} B in {rec['seconds']} s")
    return got


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--square', default='TR06')
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--source', choices=('auto', 'sourcecoop', 'ea-wcs'), default='auto')
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    e0, n0 = os_ref_to_en(a.square)
    files, used = [], None
    if a.source in ('auto', 'sourcecoop'):
        files = fetch_sourcecoop(a.square, a.out); used = 'sourcecoop'
    if not files and a.source in ('auto', 'ea-wcs'):
        files = fetch_wcs(a.square, a.out); used = 'ea-wcs'
    if not files:
        print('no DTM downloaded from any source', file=sys.stderr); return 2
    meta = {
        'square': a.square.upper(), 'bng_bbox': [e0, n0, e0 + 10000, n0 + 10000], 'crs': 'EPSG:27700',
        'source': used,
        'product': 'Environment Agency LIDAR Composite DTM, 1 m (National LIDAR Programme and earlier surveys)',
        'publisher': 'Environment Agency', 'licence': 'OGL-3.0',
        'licence_url': 'https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/',
        'host': {'sourcecoop': 'https://source.coop/rebalance-earth/ea-dem', 'ea-wcs': WCS_BASE}[used],
        'fetched_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'files': files,
        'bytes': sum(f['bytes'] for f in files),
    }
    (a.out / 'sources.json').write_text(json.dumps(meta, indent=1))
    print(f"{len(files)} files, {meta['bytes']:,} B from {used}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
