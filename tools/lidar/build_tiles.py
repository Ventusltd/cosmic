#!/usr/bin/env python3
"""EA 1 m DTM (EPSG:27700) -> Terrarium height tiles on the Web-Mercator z/x/y grid (TRIGPOINT-62, LiDAR PoC).

Each zoom is warped straight from the 1 m source (never from encoded tiles), on bounds snapped to the exact
tile grid, so every height tile lines up 1:1 with the Esri/AWS z/x/y tiles. Heights are quantised to --vstep metres
and encoded Terrarium (h = R*256 + G + B/256 - 32768, the AWS elevation-tiles-prod encoding Pilot already reads).
Pixels with no LiDAR (sea, voids, outside the source) get alpha 0, so the reader falls back to AWS there; tiles with
no LiDAR at all are not written.

Outputs, under --out:
  <dir>/{z}/{x}/{y}.png|webp   small tile files (what Pages serves)
  <name>.pmtiles               the same tiles in one PMTiles v3 file (for object storage later), if pmtiles is installed
  index.json                   square, bbox, zooms, URL template, every tile's bytes, per-zoom byte stats, source,
                               licence, reprojection used
  probe.json                   (--probe) z16 bytes for other encodings, measured on the same tiles
Needs GDAL Python bindings (apt python3-gdal), numpy, Pillow.
Run:  python3 build_tiles.py --src work/src/*.tif --square TR06 --sources work/src/sources.json --out work/out
"""
from __future__ import annotations

import argparse, io, json, math, statistics, subprocess, sys, time
from pathlib import Path

import numpy as np
from PIL import Image

R = 6378137.0
ORIGIN = math.pi * R                       # 20037508.342789244
NODATA = -99999.0
ATTRIBUTION = 'Contains Environment Agency information © Environment Agency and/or database right, OGL v3'


def tile_res(z: int) -> float:
    return 2 * ORIGIN / (256 * 2 ** z)


def lonlat_to_tile(lon: float, lat: float, z: int) -> tuple[float, float]:
    n = 2 ** z
    r = math.radians(lat)
    return (lon + 180) / 360 * n, (1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * n


def tile_bounds_3857(x: int, y: int, z: int) -> tuple[float, float, float, float]:
    s = 2 * ORIGIN / 2 ** z
    return -ORIGIN + x * s, ORIGIN - (y + 1) * s, -ORIGIN + (x + 1) * s, ORIGIN - y * s


def tile_range(bbox_ll: tuple[float, float, float, float], z: int) -> tuple[int, int, int, int]:
    """(x0, y0, x1, y1) inclusive tile range covering a lon/lat bbox (w, s, e, n)."""
    w, s, e, n = bbox_ll
    x0, y0 = lonlat_to_tile(w, n, z)
    x1, y1 = lonlat_to_tile(e, s, z)
    return int(math.floor(x0)), int(math.floor(y0)), int(math.floor(x1 - 1e-9)), int(math.floor(y1 - 1e-9))


def terrarium_encode(h: np.ndarray, vstep: float) -> np.ndarray:
    """float heights (NaN = none) -> HxWx4 uint8 RGBA, alpha 0 where NaN. Quantised to vstep metres."""
    ok = np.isfinite(h)
    q = np.where(ok, h, 0.0).astype(np.float64)
    if vstep > 0:
        q = np.round(q / vstep) * vstep
    v = np.clip(q + 32768.0, 0, 65535.99609375)
    fl = np.floor(v)
    out = np.zeros(h.shape + (4,), np.uint8)
    out[..., 0] = (fl // 256).astype(np.uint8)
    out[..., 1] = (fl % 256).astype(np.uint8)
    out[..., 2] = np.floor((v - fl) * 256).astype(np.uint8)
    out[..., 3] = np.where(ok, 255, 0).astype(np.uint8)
    out[~ok, :3] = 0
    return out


def terrarium_decode(rgba: np.ndarray) -> np.ndarray:
    r, g, b = (rgba[..., i].astype(np.float64) for i in range(3))
    h = r * 256 + g + b / 256 - 32768
    if rgba.shape[-1] == 4:
        h = np.where(rgba[..., 3] > 0, h, np.nan)
    return h


def encode_image(rgba: np.ndarray, fmt: str) -> bytes:
    """PNG (RGB when every pixel has data, else RGBA) or lossless WebP."""
    full = bool((rgba[..., 3] == 255).all())
    im = Image.fromarray(rgba[..., :3] if full else rgba, 'RGB' if full else 'RGBA')
    b = io.BytesIO()
    if fmt == 'webp':
        im.save(b, 'WEBP', lossless=True, quality=100, method=6, exact=True)
    else:
        im.save(b, 'PNG', optimize=True, compress_level=9)
    return b.getvalue()


def _gdal():
    from osgeo import gdal
    gdal.UseExceptions()
    return gdal


def square_bbox_ll(bng: tuple[int, int, int, int]):
    """WGS84 lon/lat bbox (w, s, e, n) of a BNG box, densified edges, with whatever transformation PROJ picks."""
    from osgeo import osr
    src = osr.SpatialReference(); src.ImportFromEPSG(27700)
    dst = osr.SpatialReference(); dst.ImportFromEPSG(4326)
    dst.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    src.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    ct = osr.CoordinateTransformation(src, dst)
    e0, n0, e1, n1 = bng
    pts = [(e0 + (e1 - e0) * i / 20, n) for i in range(21) for n in (n0, n1)] + \
          [(e, n0 + (n1 - n0) * i / 20) for i in range(21) for e in (e0, e1)]
    ll = [ct.TransformPoint(e, n)[:2] for e, n in pts]
    return (min(p[0] for p in ll), min(p[1] for p in ll), max(p[0] for p in ll), max(p[1] for p in ll))


def projection_used() -> dict:
    """The EPSG:27700 -> EPSG:3857 operation PROJ chooses here (first candidate), and whether it is OSTN15."""
    try:
        out = subprocess.run(['projinfo', '-s', 'EPSG:27700', '-t', 'EPSG:3857', '--spatial-test', 'intersects',
                              '--summary'], capture_output=True, text=True, timeout=60).stdout
        lines = [l.strip() for l in out.splitlines() if l.strip() and not l.startswith('Candidate')]
        first = lines[0] if lines else ''
        return {'operation': first, 'ostn15': 'OSTN15' in first}
    except Exception as e:
        return {'operation': f'unknown ({e})', 'ostn15': False}


def warp_zoom(src_paths: list[str], rng, z: int, resample: str) -> np.ndarray:
    """Float32 heights (NaN = none) for tile range rng at zoom z, warped from the 1 m source on the tile grid."""
    from osgeo import gdal
    x0, y0, x1, y1 = rng
    w0, _, _, n1 = tile_bounds_3857(x0, y0, z)
    _, s0, e1, _ = tile_bounds_3857(x1, y1, z)
    vrt = gdal.BuildVRT('/vsimem/src.vrt', src_paths)
    nd = vrt.GetRasterBand(1).GetNoDataValue()
    res = tile_res(z)
    ds = gdal.Warp('', vrt, format='MEM', dstSRS='EPSG:3857', outputBounds=(w0, s0, e1, n1),
                   width=(x1 - x0 + 1) * 256, height=(y1 - y0 + 1) * 256, resampleAlg=resample,
                   srcNodata=nd, dstNodata=NODATA, outputType=gdal.GDT_Float32, multithread=True,
                   warpMemoryLimit=1024, errorThreshold=0.0)
    a = ds.GetRasterBand(1).ReadAsArray().astype(np.float32)
    assert abs(ds.GetGeoTransform()[1] - res) < 1e-6, 'warp did not land on the tile grid'
    ds = None; vrt = None; gdal.Unlink('/vsimem/src.vrt')
    a[(a <= NODATA + 1) | (a < -1000) | (a > 2000)] = np.nan    # EA heights are metres ODN; outside this is not ground
    return a


def stats(sizes: list[int]) -> dict:
    if not sizes:
        return {'count': 0}
    s = sorted(sizes)
    return {'count': len(s), 'bytes_total': sum(s), 'bytes_mean': round(sum(s) / len(s)),
            'bytes_median': int(statistics.median(s)), 'bytes_p95': s[min(len(s) - 1, int(0.95 * len(s)))],
            'bytes_min': s[0], 'bytes_max': s[-1]}


def write_pmtiles(path: Path, tiles: dict, zooms, bbox_ll, fmt: str, meta: dict) -> bool:
    try:
        from pmtiles.tile import zxy_to_tileid, TileType, Compression
        from pmtiles.writer import Writer
    except Exception:
        print('pmtiles not installed; skipping the .pmtiles file', file=sys.stderr)
        return False
    w_, s_, e_, n_ = bbox_ll
    with open(path, 'wb') as f:
        wr = Writer(f)
        for tid, data in sorted((zxy_to_tileid(z, x, y), d) for (z, x, y), d in tiles.items()):
            wr.write_tile(tid, data)
        wr.finalize({'tile_type': TileType.WEBP if fmt == 'webp' else TileType.PNG,
                     'tile_compression': Compression.NONE, 'min_zoom': min(zooms), 'max_zoom': max(zooms),
                     'min_lon_e7': int(w_ * 1e7), 'min_lat_e7': int(s_ * 1e7), 'max_lon_e7': int(e_ * 1e7),
                     'max_lat_e7': int(n_ * 1e7), 'center_zoom': max(zooms),
                     'center_lon_e7': int((w_ + e_) / 2 * 1e7), 'center_lat_e7': int((s_ + n_) / 2 * 1e7)}, meta)
    return True


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--src', nargs='+', required=True, help='EPSG:27700 GeoTIFF(s) covering the square')
    ap.add_argument('--square', default='TR06')
    ap.add_argument('--bng', nargs=4, type=int, help='e0 n0 e1 n1 (default: from --sources or the square name)')
    ap.add_argument('--sources', type=Path, help='sources.json from fetch_dtm.py')
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--zooms', nargs='+', type=int, default=[14, 15, 16])
    ap.add_argument('--format', choices=('png', 'webp'), default='png')
    ap.add_argument('--vstep', type=float, default=0.0625, help='height quantum in metres (0 = keep 1/256 m)')
    ap.add_argument('--resample', default='average')
    ap.add_argument('--probe', action='store_true', help='also measure z16 bytes for other encodings')
    ap.add_argument('--probe-every', type=int, default=25, help='probe every Nth z16 tile (WebP method 6 is slow)')
    ap.add_argument('--max-total-mb', type=float, default=300.0, help='fail above this (protects the 1 GB Pages site)')
    ap.add_argument('--run-url', default='')
    a = ap.parse_args(argv)

    src_meta = json.loads(a.sources.read_text()) if a.sources and a.sources.is_file() else {}
    if a.bng:
        bng = tuple(a.bng)
    elif src_meta.get('bng_bbox'):
        bng = tuple(src_meta['bng_bbox'])
    else:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from fetch_dtm import os_ref_to_en
        e0, n0 = os_ref_to_en(a.square); bng = (e0, n0, e0 + 10000, n0 + 10000)
    _gdal()
    sq = a.square.lower()
    bbox_ll = square_bbox_ll(bng)
    proj = projection_used()
    print(f'{a.square}: BNG {bng} -> lon/lat {tuple(round(v, 5) for v in bbox_ll)}; {proj["operation"]}')

    tiles: dict[tuple[int, int, int], bytes] = {}
    sizes: dict[int, list[int]] = {}
    probe: dict = {}
    t0 = time.time()
    for z in sorted(a.zooms):
        rng = tile_range(bbox_ll, z)
        h = warp_zoom(a.src, rng, z, a.resample)
        x0, y0, x1, y1 = rng
        sizes[z] = []
        for ty in range(y0, y1 + 1):
            for tx in range(x0, x1 + 1):
                blk = h[(ty - y0) * 256:(ty - y0 + 1) * 256, (tx - x0) * 256:(tx - x0 + 1) * 256]
                if not np.isfinite(blk).any():
                    continue
                rgba = terrarium_encode(blk, a.vstep)
                data = encode_image(rgba, a.format)
                tiles[(z, tx, ty)] = data
                sizes[z].append(len(data))
                p = a.out / sq / str(z) / str(tx) / f'{ty}.{a.format}'
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(data)
                if a.probe and z == max(a.zooms) and len(sizes[z]) % a.probe_every == 1:
                    for name, vs, fm in (('png_vstep_1/256', 0, 'png'), ('png_vstep_0.0625', 0.0625, 'png'),
                                         ('png_vstep_0.25', 0.25, 'png'), ('webp_vstep_0.0625', 0.0625, 'webp'),
                                         ('webp_vstep_1/256', 0, 'webp')):
                        probe.setdefault(name, []).append(len(encode_image(terrarium_encode(blk, vs), fm)))
        print(f'z{z}: range x {x0}-{x1} y {y0}-{y1}, {len(sizes[z])} tiles, {sum(sizes[z]):,} B '
              f'({time.time() - t0:.0f} s)')
        del h

    total = sum(len(d) for d in tiles.values())
    zst = {str(z): stats(sizes[z]) for z in sorted(sizes)}
    z16 = sizes.get(max(a.zooms), [])
    tile_m = 2 * ORIGIN / 2 ** max(a.zooms) * math.cos(math.radians((bbox_ll[1] + bbox_ll[3]) / 2))
    rel = f'{sq}/{{z}}/{{x}}/{{y}}.{a.format}'
    entry = {
        'id': a.square.upper(), 'bng_bbox': list(bng), 'bbox': [round(v, 6) for v in bbox_ll],
        'zooms': sorted(a.zooms), 'encoding': 'terrarium', 'format': a.format, 'vstep_m': a.vstep,
        'nodata': 'alpha 0', 'tile_px': 256, 'tile_m_at_centre': round(tile_m, 1),
        'tiles_url': rel, 'pmtiles': f'lidar-{sq}.pmtiles',
        'tiles': {f'{z}/{x}/{y}': len(d) for (z, x, y), d in sorted(tiles.items())},
        'stats': zst, 'total_bytes': total,
        'built_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'build_seconds': round(time.time() - t0),
        'reprojection': proj, 'resample': a.resample,
        'source': {k: src_meta.get(k) for k in ('source', 'product', 'publisher', 'host', 'fetched_utc', 'files')}
                  if src_meta else {'files': [Path(p).name for p in a.src]},
        'licence': 'OGL-3.0', 'licence_url': 'https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/',
        'attribution': ATTRIBUTION, 'run_url': a.run_url,
    }
    a.out.mkdir(parents=True, exist_ok=True)
    idx = {'schema': 'cosmic.lidar-index.v1', 'generated_utc': entry['built_utc'], 'squares': [entry]}
    (a.out / 'index.json').write_text(json.dumps(idx, separators=(',', ':')))
    if probe:
        (a.out / 'probe.json').write_text(json.dumps({'note': f'every {a.probe_every}th z{max(a.zooms)} tile, same heights',
                                                       **{k: stats(v) for k, v in probe.items()}}, indent=1))
    pm = write_pmtiles(a.out.parent / f'lidar-{sq}.pmtiles', tiles, a.zooms, bbox_ll, a.format,
                       {'name': f'EA LiDAR DTM {a.square.upper()}', 'attribution': ATTRIBUTION, 'encoding': 'terrarium',
                        'vstep_m': a.vstep, 'licence': 'OGL-3.0'})
    print(json.dumps({'total_bytes': total, 'tiles': len(tiles), 'stats': zst, 'pmtiles': pm}, indent=1))
    if z16 and statistics.median(z16) > 150_000:
        print(f'::warning::z16 median {int(statistics.median(z16)):,} B is over the VERDICT stop line (150 KB)')
    if total > a.max_total_mb * 1e6:
        print(f'::error::{total:,} B is over --max-total-mb {a.max_total_mb}', file=sys.stderr)
        return 3
    return 0


if __name__ == '__main__':
    sys.exit(main())
