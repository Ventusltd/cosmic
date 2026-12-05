# Explore Code generator changelog

One entry per GENERATOR_VERSION bump (rapid-ship swarm rule, see SWARM.md).

## deploy-clean-1 (2026-12-05) - clean/ci.py (new), .github/workflows/explore-code.yml, extras.py
- The deploy now makes the clean view itself: build.py -> clean/ci.py (noise.py, identity/genome.py --lite,
  families.py, vedic-/fingerprints/extract.py + units.py when they run, apply.py --approve, sanity check) -> a second
  build.py with --clean-manifest. Every input is the build's own output or the clones; scratch goes to _work/. Any
  failure publishes the first build without the cleaned view. Local check on the 2026-12-05 clones: 5418 files,
  4931 main view, 487 set aside (444 near copies, 41 tool-written, 2 repeated code).
- DuckDB-WASM 1.29.0 (esbuild bundle + wasm + workers) and the v1.1.1 parquet extension are fetched into
  vendor/duckdb/ by a workflow step; any failure is a warning and search keeps its jsDelivr fallback.
- extras.py: periodic, Laws demo (committed demo copy; laws.py needs the full identity, which CI does not have),
  Pilot card, See Through, visualise overlays from the same-cut extras, Stories last. Hub wording for Clarity and chess.

## show-1 (2026-12-05, FLIPBOOK-16 / SWARM-SHOW) - presentations/show.py (new)
- Story mode: one shared player page (explore-code/show/) and small explore-show-story-v1 JSON stories (engines,
  communities, clean, periodic + furnace, laws, seethrough + pilot). Cards hold a picture spec, one or two plain
  sentences, evidence keys (linked to section pages by repo/path) and one go-deeper link checked against the site.
- Fail-safe: a missing or bad input skips its story with a warning; exit 0 when at least one story is written
  (--strict for 1). No CDN, site palette, reduced motion, noscript plain-text copy. Tests: presentations/test_show.py.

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

## build 2.0.0 (2026-12-05, MORTAR-52 / SWARM-BUILD) - build.py, test_build.py
- `GENERATOR_VERSION = '2.0.0'`, recorded in build_graph.json (`generator_version`), in each page's `<meta name="generator">` and in `--version`.
  All existing flags and output paths still work. New optional flags: `--repos a,b` (small test builds), `--clean-manifest`, `--duckdb-dir`.
- Phone basics (priority 1): a v2 CSS layer (after SWATCH-29's explore-v2.css) gives border-box sizing, no sideways scroll
  (tables scroll inside themselves, long words wrap anywhere), 16px body text and inputs, 44px nav, list, chip and summary taps,
  cyan focus rings, a reduced-motion rule, one-column `dl.v` under 600px, and a nav strip that scrolls sideways on phones.
  The "other" badge now uses white text to fix the V9 contrast failure.
- Search (priority 2): search.html loads DuckDB-WASM from `vendor/duckdb/` when `VERSION` is there (paths agreed with KEEL-84:
  `DUCKDB_FILES`, plus the optional parquet extension in `DUCKDB_EXT`). Otherwise it loads from jsDelivr 1.29.0, and if that also fails
  it shows a plain message linking Topics and Words A-Z. The page also has a size notice before the first search, a progress bar
  driven by instantiate's bytesLoaded/bytesTotal, a label, aria-live status, example chips and `?q=`. `size=40` and autofocus are gone.
- Fun first (priority 3): the index opens with a Play row of cards: Estate galaxy, Code chess, Kuiper, Journeys, Surprise me
  (a random section) and Explore more. The extras cards get their href only when the page answers a HEAD request, so no static link is dead.
  Topics are now cards with a strip of role colours. Build notes sit in "About this build". "(CORE_REPOS in build.py)" is no longer
  shown to people. build_graph.json has moved from the nav to "For AI agents", with its size. Supporting repositories, colours,
  about and licences are folded into details.
- Cleaned view (priority 6, page side, clean/CONTRACT.md section 6): with `--clean-manifest`, a set-aside file keeps its section page
  with one line giving the reason, category, proposer and dry-run status, a link to the file that stays and the evidence in details.
  It is hidden from the topic, repository and journey lists, and the repo and topic pages say how many files were set aside, with a link.
  A new `set-aside.html` ("Set aside (N), with reasons") links to the code and never repeats it. build_graph.json gains
  `files[].clean_status` and `clean`. A missing or invalid manifest gives a warning and the build continues as without the flag.
  Because every build has a new cut, a stale graph_cut is reported, not refused. Files are matched on repo + path, and a file
  whose blob has changed stays in the main view. Nothing is deleted.
- Core descriptors: `CORE_HOOKS` holds the first paragraph of LEDGER-41's ABOUT.md "What this is" for the 6 core engines.
  Each is labelled a draft awaiting owner approval: `descriptor_provenance` `core_hook_draft`, `descriptor_status`, `descriptor_source`,
  a note on the repo page and in llms.txt. A human essay on the repository (essays/<repo>/index.md) always overrides it.
- Tests: SwarmV2Test (7 tests; 36 in total pass when run with describe.py from git HEAD).

## ship-2 (2026-12-05, KEEL-84 / SWARM-SHIP) - tools/explore/ship.py
- Coordinator decision: ship.py is a LOCAL wrapper in deploy order: clean/apply.py -> build.py -> DuckDB vendor copy
  -> visualise.py -> extras.py -> verify. theme/inject.py and periodic/feed.py are no longer run by ship.py:
  extras.py owns the order of every extra. The deploy workflow keeps calling build.py, visualise.py, extras.py.
- --timeout-theme / --timeout-periodic removed; --timeout-extras default 2400 s.
