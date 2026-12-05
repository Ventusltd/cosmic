# Explore Code generator changelog

One entry per GENERATOR_VERSION bump (rapid-ship swarm rule, see SWARM.md).

## ship-1 (2026-12-05, KEEL-84 / SWARM-SHIP) - tools/explore/ship.py (new)
- One fail-safe command: clean/apply.py -> build.py (--clean-manifest only if build.py supports it) -> DuckDB-WASM
  vendor copy -> visualise.py -> extras.py --link-index -> theme/inject.py -> periodic/feed.py -> verify/vaccines.py.
- Per-step timeouts (--timeout-<step>); only build.py failing stops the run (exit 1); every other failure, timeout or
  missing script is a warning + skip. Writes SHIP-REPORT.md + SHIP-REPORT.json and logs/<step>.log.
- Size budget at the top of the report: artifact size/file count vs last build, warning when an extra adds > 15 MB or
  > 500 files, duplicate-content groups >= 50 KB (sha256).
- Tests: test_ship.py (stub steps, no clones).

## visualise 2.0.0 (2026-12-05, LOUPE-64 / SWARM-VISUAL) - visualise.py, visual/*, test_visualise.py
- `GENERATOR_VERSION = '2.0.0'` (also `graph.json` `gen`, `--version`). All existing flags and output paths kept;
  graph.json schema stays `explore-visual-v1` (new keys `gen`, `ov` only).
- Phones (priority 4): Estate galaxy is the default view under 760 px; legend starts collapsed (`l` toggles);
  controls fold behind a "filters" button; 16px controls and 44px taps (phones and coarse pointers); no sideways scroll.
- The info panel is cleared when the view changes or a filter hides the selection; the tooltip never sits over the panel.
- Search ("show all N matches", the new first suggestion), repo, topic, role, legend "only this" and safe-review
  filters zoom to the matches with a toast ("N files in X: tap one"; "No files ..." when empty).
- "Topic: none" is no longer a link to topics/.html (404); the panel opens with one plain sentence.
- Loading bar with the real size ("Loading map: 0.4 of 1.7 MB"), counts shown only after load.
- The plain topic/repo list stays in the page for screen readers (skip link, labelled combobox with
  aria-expanded/activedescendant, aria-live panel, focus to the panel heading after keyboard selection).
- History: each selection and view change is a pushState step, so Back walks the trail.
- Optional overlays, each a small id -> value file `visual/ov-<name>.json` fetched only when its control is first
  used (first load unchanged; graph.json holds only a {name: bytes} manifest). Missing or misaligned input ->
  warning + skip, and the control is not in the page:
  `--lab DIR` community colour mode, drift near-copy edges + "safe review" filter, and the Wafer view (4), whose
  positions the browser computes from each file's repo/path key (sha256 law of lab/wafer.py, tested equal);
  `--clarity FILE` clarity group; `--periodic FILE` element by period; `--laws PATH` generic per-file classes.
  Lab files are matched by key through keys.json (any cut); the others by id only when the cut matches.
- Full-estate sizes: community 28 KB, drift 22 KB, wafer 1 KB, clarity 10 KB, periodic 105 KB.

## describe-2 (2026-12-05, GLOSSA-58 / SWARM-WORDS) - tools/explore/describe.py
- GENERATOR_VERSION = 'describe-2 (2026-12-05)', also written to every describe() provenance as 'version'.
- Big Bang R1 adopted: code facts name one clause per defined name in file order, each `name` after its plain words
  ("computes trefoil spacing (`computeTrefoilSpacing`) and bend radius (`computeBendRadius`)"); wider verb table.
- Big Bang R4 adopted: standards (IEC/IEEE/ISO/ENA/BS, G99/1, EPSG) and named methods (haversine, Dijkstra, SHA-256,
  ...) are added to the synopsis only when the source names them (specifics()).
- An imperative leading comment ("Register the graphs ...") becomes the synopsis clause once ("that registers the
  graphs ..."); achieves moves on instead of repeating it.
- A repository descriptor sentence is never pasted into the synopsis as a place; the repository name is used.
- "Why" gets one status sentence from experiment facts in ev['context'] (clean manifest near copy / tool-written /
  all-duplicate, identity near copy or shared functions, Clarity "No entry point reaches it."). Inert when absent.
- Folder words in the place ("in the spider folder of Stars"): won on the arbiter judge (sample of 117 files: mean 7.73 -> 8.30, W67 D13 L37, invented 0); on by default, EXPLORE_DESCRIBE_FOLDER=0 turns it off.
- invented() stays 0 (evidence_text now includes specifics and context). Tests: test_describe.py 50 passed,
  test_build.py 29 passed.
