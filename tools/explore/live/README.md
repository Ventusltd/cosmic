# Drone View live smoke test

This folder answers one question with a machine result: **does the grid load on the live site?**

- `live_urls.json`: the one list of data requests Drone View makes, the host order it tries for each, and minimum
  bytes and feature counts. `smoke_live.py` uses it, and so do `check_hosts.py` (WP07) and the GridAtlas live probe (WP05).
  To change a host or a file, change this list. Do not keep a copy anywhere else. It also lists the basemap tile
  hosts: CARTO (`basemaps.cartocdn.com`, the MAP view, as in GridAtlas) and, for now, OpenStreetMap
  (`tile.openstreetmap.org`, the old STREET view). The OpenStreetMap entry carries `retire_when`. When WP13
  removes the street tiles (owner addendum 8), delete that entry, the `osm` group and the `osm_tiles` host.
  Tile entries are optional (`required: false`): a missing basemap is reported, but it is not a grid failure.
- `smoke_live.py`: opens the deployed page in real browsers and checks that the grid layers really arrive.

## What it does

`python3 smoke_live.py --url LIVE` (LIVE = `https://code.globalgrid2050.com/explore-code/pilot/`) runs four
profiles: Chromium desktop at 1366x768, Chromium phone (Pixel 7), WebKit phone (iPhone, 390x844) and a slow
Chromium phone (about 0.5 Mbit/s with 400 ms latency, emulated with Chromium's network conditions). There is
**no route interception and no local mirror**.

The slow phone checks the grid layers only, because the 9.5 MB REPD register alone would take minutes at that speed.
It is **advisory**: its problems are printed as a loud SLOW NETWORK warning and stored in `advisory_fails`, and
they do not fail the run unless you pass `--strict-slow`. At 0.5 Mbit/s the app's own timeouts (8 s for the first
choice, then 30 s) are shorter than the time needed for a 1 to 3 MB grid file, so expect this profile to show
what a tester on a weak signal sees. In each profile it:

1. loads the page, waits for the app, and fails on any page error;
2. logs every request to a data host in `live_urls.json`: URL asked, final URL after redirects, status,
   `access-control-allow-origin`, bytes, feature count and time;
3. opens GRID and SUBS from the bottom row (the result is recorded but not required, because button names change),
   switches on 400, 275, 132 and 66 kV lines and substations, and flies to central London;
4. reads the app's own layer state through one probe (`PROBE_JS` / `STATE_JS` / `ACT_JS` at the top of the
   script, so a renamed `PILOT` field is a one-line fix). Every class needs a feature count at or above the floor,
   and draw operations above zero;
5. switches REPD on and searches for "Cleve Hill", then switches lightning on. It fails if any text on the page reads
   "Load failed" or "could not load", if the lightning archive reports an error, or if a month file fails;
6. records which host served each file: first choice (`gridatlas.globalgrid2050.com`), the pinned raw copy or
   the old address. A file served by a fallback is a **PASS WITH WARNING**, printed loudly, because testers on
   slow phones wait 8 s before the fallback starts;
7. with `--expect-marker TEXT`, checks that the served `pilot.js` contains the marker for the pushed commit.

A CORS refusal looks like a failed request with no status. The script reports it as "blocked by browser", never
as zero. A count it could not read is reported as "unknown", never as zero.

Output (in `--out`, default `live_smoke_out/`): `live_smoke.json` has one row per request (`requests`), one row
per file in the list (`files`: served by, status, bytes, features, verdict, reason) and one row per grid layer
(`layers`). There is also one screenshot per profile.

| Exit | Meaning |
|---|---|
| 0 | PASS, or PASS WITH WARNING (a fallback host served a file) |
| 1 | FAIL. Every failure has a reason in the output and in `live_smoke.json` |
| 2 | COULD NOT RUN from this machine: the site or a data host is unreachable from the runner, or a browser engine is missing. **Exit 2 is never a pass.** |

## Where it can run

- **GitHub Actions**, through `.github/workflows/pilot-live-smoke.yml` (WP07). This run is the evidence that counts.
- **Any laptop**:
  ```
  pip install playwright && playwright install chromium webkit
  python3 tools/explore/live/smoke_live.py --url https://code.globalgrid2050.com/explore-code/pilot/
  ```
- **Not in the agent sandbox.** The sandbox proxy refuses the live hosts. There the script exits 2 with
  "host not reachable from this machine". That result is not a pass and not a fail. It means the test was not run.

## Honesty rules (QA.md section 2)

A statement that the grid loads on LIVE counts only with one of these pieces of evidence, named in the report:

1. A GitHub Actions run of this smoke test: run URL, commit, and the table of data requests with final host,
   status, bytes and feature count. This is the only machine evidence that includes CORS.
2. The owner's phone check from the go/no-go list, with the time.
3. A WebFetch read-back of a live file, for the narrow claim "this text is in the served file" only. It does not
   prove CORS, browser redirects, rendering or Safari, and it caches for 15 minutes.

A local Playwright run with the mirror route is evidence about the code, never about the hosts. Call it a "local
mirror" run. WebKit on Linux is not Safari on an iPhone, so the real-device matrix covers that gap. The data is
illustrative public data, not live telemetry.

## Self-test (no network)

```
python3 tools/explore/live/smoke_live.py --selftest --profiles chromium-desktop
python3 tools/explore/live/smoke_live.py --selftest healthy,redirect,cors,cert,timeout,http404,html,fallback --profiles chromium-desktop
```

The self-test builds the local site with `theme/inject.py` and serves it on 127.0.0.1. Playwright adds an
allow-origin header to every response it fulfils itself, so a plain route cannot fake a CORS fault. The GridAtlas
hosts are therefore sent with `route.continue_(url=...)` to a real local HTTPS fake with a self-signed
certificate (it needs `openssl`). The fake serves files from the local GridAtlas clone (`GA_CLONE`, default
`/home/claude/gridatlas`), and the browser applies its own CORS, redirect and certificate rules to it. The
lightning host gets synthetic FIXTURE files. Each case puts one fault on every GridAtlas host:

| Case | Fault | Expected |
|---|---|---|
| healthy | none | exit 0, served by first choice |
| redirect | 301 to another origin, no allow-origin on the redirect | exit 1, "redirect across origins" |
| cors | 200 without `access-control-allow-origin` | exit 1, "missing CORS header" |
| cert | self-signed certificate on the fake host | exit 1, "bad certificate" |
| timeout | connection timed out | exit 1, "timeout" |
| http404 | 404 page | exit 1, "HTTP 404" |
| html | 200 with an HTML page instead of JSON | exit 1, "HTML returned for JSON" |
| fallback | only the first choice times out | exit 0 with a loud WARNING, "served by fallback" |

The self-test checks this script and the local build. It says nothing about the live hosts.
