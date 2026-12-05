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

## describe-3 (2026-12-05, Track B) - describe.py, test_describe.py
- Distilled Big Bang rules (bigbang/DISTILLED.md) adopted one at a time, each kept only after a win on the Big Bang
  judge (bigbang/judge.py; 180 files = arena.Corpus seeds 11-13 x 60; script /tmp/vkB/score.py; baseline = describe.py
  at git HEAD b874ccb, describe-2). Mean judge total, invented() hard fails in brackets:
  - describe-2 baseline: 8.14 (0)
  - + R1 verb-led function clauses ("computes rating (`computeRating`)", max 3): 8.45 (0)
  - + R1b non-verb names in their own words ("the seg dist helper (`segDist`)") when verbs are scarce: 10.31 (0)
  - + R4b ratings exactly as the source writes them ("Its code works with 400 kV and 132 kV"): 10.42 (0)
  - + R7 literal I/O facts (reads/writes a named file, `--flags`, events): 10.55 (0)
  - Final: 10.55 vs 8.14; moves W121 D59 L0; invented() = 0 on all 180. EXPLORE_DESCRIBE_BIGBANG=0 restores describe-2
    exactly (8.14, D180). describe_bigbang.py itself scores 11.95 on the same sample; R2/R3 (estate place, own words
    first) were not adopted this round.
- Every added sentence passes invented() against the evidence or is dropped; the synopsis stays at most 30 words
  (longer additions go to achieves). Source facts come from build.py's evidence (bb_source_facts) and pass Kuiper's
  non-public check like every other name.
- LAWS K1 label: a description whose achieves rests on the file name alone, with no code evidence, gets
  note = "Described from its file name only (a candidate, not yet checked against the code)." It is shown beside
  "What it achieves" on the section page and stored as files[].description_note in build_graph.json (judge-neutral).

## build 2.1.0 / visualise 2.1.0 (2026-12-05, Track B) - build.py, agentdocs.py, visualise.py, visual/app.js
- Near copies: the set-aside line reads "93% of lines shared with <file>; read that one first." (line Jaccard from the
  clean manifest's evidence, clean/families.py).
- llms.txt: an "Elevator (read this first)" block of at most 300 words (links not counted): three sentences of Ventus
  Ltd's stated mission and one line per core engine (draft hooks marked), with size and token cost beside each link.
  The other mission sentences follow under "Domain and commercial mission (continued)": no sentence appears twice.
  Every shard link shows "~Nk tokens"; above 200k tokens it says it is too big for one read.
- Core engine shards open with a summary (descriptor, draft label) and live pages; files run live entry pages,
  other entry points, most-used files, then tests and CI last (agentdocs.shard_order).
- Repository pages: a 5-line TL;DR (what, size, live link, start here, largest sections) above a folded "More about
  this repository"; each folder is a <details> (open when there are 3 folders or fewer; #d-<folder> links open it);
  above 300 files the folder lists give names only (synopses stay on section pages, photon rule); more than 12
  sections go behind "All N sections". globalgrid2050: 512 KB -> 452 KB.
- Index: the Play row sits directly under the title, above the introduction paragraphs (phone first screen).
- Visualiser: optional Faraday pulse (law FA). With --faraday laws.json, or --laws pointing at laws.json, a few
  hundred bytes (ov-faraday.json: k 32 of n 37, p 0.86) enable a "Faraday pulse" toggle (key p): tap a file and its
  users light at the measured rate, their users at p squared; the card says how many files to check. Nothing appears
  when the law does not hold or the file is missing.

## chess page / repokuiper drawing (2026-12-05, Track B) - chess/template/chess.css, repokuiper/repokuiper.js
- Chess: under 1000 px the board comes first and the introduction after it. Red theme: white pieces stay white
  (red glyph) and black stay black, each with an outer ring of the opposite colour; dark squares #2a0507.
- Kuiper per repository: level of detail (a folder smaller than lodPx on screen is one dot in its most common role
  colour; its files are neither drawn nor tappable, tapping the dot travels into it), bodies batched by colour, edges
  culled and stroked in paths of 48, frames skipped while paused and unchanged, and a frame budget (lodPx 7-48 px,
  driven by the frame interval, target 24 ms). globalgrid2050 (2,439 files) at 390x844 DPR 3, headless Chromium:
  edges+names zoomed out 26 -> 50 fps, zoomed in with edges 15 -> 18 fps, default view 60 fps (unchanged).
  verify_playwright.py: ALL PASS (index, satnav, globalgrid2050 at four sizes). Kuiper K1 non-public check untouched.
