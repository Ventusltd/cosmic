# Fast Drone View release (IG6)

## What it changes

`.github/workflows/explore-code.yml` gets two new jobs in front of the full build, and `tools/explore/ci/drone_fast.py`
does the work (tests: `tools/explore/ci/test_drone_fast.py`).

- **plan** finds the last *full* build that still has its site artifact (a full build now also uploads a tiny
  `estate-identity` artifact; fast runs do not, so they are never used as a base). It compares that build's commit with
  the pushed commit. The run is **fast** only when every file changed between them is a Drone View file:
  `tools/explore/theme/pilot*`, `tools/explore/theme/test_pilot_*`, or `tools/explore/theme/inject.py` when everything
  outside its Drone View part is unchanged (compared as Python code). Anything else is **full**.
  Comparing with the last full build, not just the previous push, means a change whose full build never ran (for
  example a queued run that a newer push replaced) still gets its full build.
- **fast** downloads the last full build's site, replaces the copy of this repository at the site root and
  `explore-code/pilot/` (with the `drone/` short link), and leaves every other Explore Code file exactly as the full
  build made it. Then it is uploaded and deployed as before.
- **build** (the full rebuild, unchanged) runs for every other change, for the nightly schedule, for a manual run
  (`mode: full`, the default), when the plan itself fails, and as the fallback when a fast run fails, in the same run.

The full build keeps its 7-day site artifact (it was 1 day) so a fast run has something to start from; the nightly
full build keeps it fresh.

## The two identities

A fast release does not rebuild the Explore Code estate, so the site would be wrong to say it is one consistent build.
Both are written down:

- `explore-code/estate-build.json` (written only by a full build): the commit, UTC time, run and `cut` of the build
  that made every Explore Code page, `build_graph.json` and the search tables.
- `explore-code/pilot/build.json`: `sha` and `built_utc` are the Drone View release (as before, so the page's "new
  version available" check keeps working); `release` says `full` or `drone-view-fast` and the run; `estate` copies the
  estate identity; `consistent_with_estate` is true only when both are the same commit; `changed_since_estate` lists the
  Drone View files that differ; `note` says it in words.
- The page carries `<meta name="pilot-estate" content="<estate sha>" data-built=... data-release=... data-consistent=...>`
  beside the existing `<meta name="pilot-build">`. (Showing the estate line in MORE > About is left to the stamp's
  owner, `pilot-stamp.js`.)

## Generations (PROTECT-1, with lane GV1)

Every run that deploys, fast or full, also publishes this Drone View build as an immutable dated generation,
`explore-code/pilot-<YYYYMMDDHHMM>-<sha7>/` (a full build of a commit that already has a generation reuses it).

- Every generation published before is carried forward from the last deployed site's artifact and checked against the
  digest recorded when it was published. A generation that is missing or changed stops the deploy (`publish REFUSED`).
- `explore-code/pilot-generations.json` lists them: id, commit, time, digest, release mode, estate commit; `live`;
  `preview` (the new build when it is not live); `chain` (says so plainly if the list had to start again because no
  earlier deployed site was kept).
- Which generation `explore-code/pilot/` serves: `tools/explore/theme/pilot-live.json` (`{"generation": "<id>"}`)
  when that file exists. Then a new build is only a preview at its own link until a commit moves the pointer; moving
  it back is the rollback. The pointer is a `pilot*` file, so a pointer commit takes the fast path (minutes). Without
  the file (today) the newest build is live, as before. Adding the pointer, the phone-size preview check and the
  release manifest are GV1's part.
- Generations sit beside `pilot/`, not under `pilot/v/`, because the page's relative links (`../index.html`, section
  pages, `../../lidar/`) assume one level under `explore-code/`. If GV1 makes those links depth-free, the folder can
  move under `pilot/v/` by changing `GEN_PREFIX` in drone_fast.py (old generations keep their links).
- Each generation adds about 2 MB to the site. Nothing is ever pruned automatically; pruning would be an owner
  decision. Previews are not added to the sitemap.

## How to use it

Nothing to do: push as before. To force a full rebuild, run the workflow by hand (default `mode: full`). To try the
fast path without a push, run it by hand with `mode: auto` (on a commit that a full build already covers, it is fast
and says `consistent_with_estate: true`).

## How to roll back

Revert the commit that added this (`git revert <commit>` on main and push). The workflow goes back to one full build
for every push and stops publishing generations (pilot/ is the newest build again, as before); `drone_fast.py`, its test and this file leave with it. Nothing else depends on them: `inject.py`,
`build.py` and the Drone View files are not changed by this commit. Artifacts already uploaded expire on their own.

While it is in place, a Drone View rollback (a revert of a Drone View-only commit) is itself a Drone View-only change, so
it also takes the fast path: minutes instead of a full deploy. The sw.js rule in the swarm's ROLLBACK.md is unchanged
(`sw.js` is not a `pilot*` file, so a change to it is a full build).
