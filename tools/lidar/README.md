# LiDAR height tiles (proof of concept: OS square TR06, Faversham / Cleve Hill)

Built by `.github/workflows/lidar-tr06.yml`. Run it by hand from the Actions tab: lidar-tr06, then Run workflow. Nothing is committed. Data: Environment Agency LIDAR Composite DTM 1 m, OGL v3.
Credit wherever it is shown: "Contains Environment Agency information © Environment Agency and/or database right, OGL v3".

## What the job runs (Ubuntu 24.04 runner, GDAL 3.8.4 from apt)
```sh
sudo apt-get install -y gdal-bin python3-gdal python3-numpy python3-pil proj-bin proj-data
/usr/bin/python3 -m pip install --user --break-system-packages 'pmtiles>=3.4,<4'
projsync --file uk_os_OSTN15_NTv2_OSGBtoETRS.tif --user-writable-directory   # OSTN15 grid; without it PROJ uses a Helmert step (~2 m)
projinfo -s EPSG:27700 -t EPSG:3857 --spatial-test intersects --summary     # first line = the operation used (recorded in index.json)
python3 tools/lidar/fetch_dtm.py --square TR06 --source auto --out work/src
#   1) Source Cooperative rebalance-earth/ea-dem: STAC ea-lidar-dtm-1m-items.json -> TR06{sw,se,nw,ne}_DTM_1m.tif (LERC copy first, then DEFLATE)
#   2) fallback: the EA WCS 2.0.1 GetCoverage (same product), 9 boxes of up to 3.4 km, 40 s apart
python3 tools/lidar/build_tiles.py --src work/src/*.tif --square TR06 --sources work/src/sources.json \
  --out work/site/lidar --zooms 14 15 16 --format png --vstep 0.0625 --probe --max-total-mb 300
#   each zoom: gdalwarp (Python API) of the 1 m source to EPSG:3857, on bounds snapped to the z/x/y tile grid, -r average
#   -> heights rounded to vstep -> Terrarium RGB(A) PNG 256 px (alpha 0 = no LiDAR) -> lidar/tr06/{z}/{x}/{y}.png
#   -> lidar/index.json (every tile's bytes, per-zoom stats, source, sha256s, licence) + lidar-tr06.pmtiles + probe.json
tar -czf dist/lidar-tr06-tiles.tar.gz -C work/site lidar
```
Outputs: workflow artifact `lidar-tr06` (30 days) and Release `lidar-tr06` (assets replaced on each run): `lidar-tr06-tiles.tar.gz`, `lidar-tr06.pmtiles`, `index.json`, `probe.json`, `sources.json`. The job summary shows the measured bytes per zoom and the bytes of the other encodings tested (`probe.json`).

## Getting the tiles onto Pages (for the deploy owner; optional, fail-safe)
Put this in `explore-code.yml` after "Assemble the site". It needs only `contents: read`:
```yaml
      - name: LiDAR tiles from the lidar-tr06 release (optional)
        env:
          GH_TOKEN: ${{ github.token }}
        run: |
          if gh release download lidar-tr06 -R "$GITHUB_REPOSITORY" -p 'lidar-tr06-tiles.tar.gz' -D _work/lidar; then
            tar -xzf _work/lidar/lidar-tr06-tiles.tar.gz -C _site && du -sh _site/lidar
          else
            echo "::warning::no lidar-tr06 release yet; Pilot keeps AWS terrain"
          fi
          du -sh _site
```
The tiles are then served at `/cosmic/lidar/` and the index at `/cosmic/lidar/index.json`, which is where `pilot-lidar.js` looks by default (`../../lidar/index.json` from `/cosmic/explore-code/pilot/`). Pages allows 1 GB for the whole site. The job fails above 300 MB, and the summary gives the size to check before you deploy.

## Stop rule (VERDICT)
If the z16 median comes out above 150 KB, the job prints a warning. In that case, stay on AWS terrain plus a hillshade.
