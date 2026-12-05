# Survey: tools in the estate that can feed a pictorial translator of code

Written 5 December 2026 by PRISM-41. Read-only survey of `/home/claude/src` (public Ventusltd clones),
`/home/claude/cosmic`, `/home/claude/kuiper2` and `/home/claude/vedic-`. Every path below was opened during the
survey. Sizes are on-disk sizes at the time of reading. "Browser" means a static page with no build step; "Python"
or "Node" means a script run on a machine or in GitHub Actions.

The translator's job is to let a reader see, as pictures and as plain text, what code is truly unique, what it
does, and which parts are illusion: copies, dead ends, generated noise. The estate already holds nearly every
ingredient. What it lacks is one place that joins them.

A note on names: the plain-English dictionary and fingerprint work lives in a repository whose folder is named
`vedic-`. Its name appears below only inside paths. In the text it is called "the dictionary repo".

---

## 1. The big picture in five lines

1. **Identity already exists, three times.** Modular Star gives every unique line and every function family a
   permanent number. Git gives every file version a blob SHA. Kuiper gives every line ever committed a time-ordered
   wafer address. The translator should reuse these and never invent numbers.
2. **Layouts already exist.** The wafer law (`r = sqrt(key)`, `theta = key x golden angle`) places any numbered thing
   with no stored coordinates, and its inverse turns a position back into a key. The cosmic telescope adds
   hierarchical zoom. The particle engine adds schematic, metro-map style network drawing.
3. **Classification already exists.** Explore Code gives role, stage, reachability and duplicates per file. The
   dictionary repo's fingerprints give structural hashes, MinHash near-copy clusters and purity per function.
   The periodic table of blocks groups functions into named categories with colours.
4. **Verification already exists.** Permanence checks, random-key proofs, CVAA vaccines, double-run determinism and
   the two-channel GPU pair rule all refuse when evidence is missing.
5. **Encoding rules already exist.** One palette (Kuiper `PALETTE.md`), one edge vocabulary
   (`stars/relationships/VOCABULARY.md`), one display grammar (testcode `202609142225/GRAMMAR.md`).

---

## 2. Tool by tool

### 2.1 Modular Star (stars repo): permanent numbering of every unique line and function

- **What it is.** A Node pipeline that walks the full git history of every public repository, gives every
  never-seen-before line a permanent number, and groups functions with identical logic (ignoring whitespace and
  comments) into numbered families. Numbers are append-only. A run that would change an old number fails.
- **Key paths.**
  - Explanation: `src/stars/MODULAR-STAR.md`, `src/stars/CODE-UNIVERSE.md`, `src/stars/LINES.md` (the line list itself).
  - Builders: `src/stars/modular-star/wandering.mjs` (history walk), `build.mjs` (summary, graph, library,
    catalogue), `check-permanent.mjs` (the permanence gate), `find-prior.mjs` (prints new / SAME CODE / SAME LOGIC
    per function in a file), `blocks.mjs` (periodic table of blocks), `sense.mjs` (story graph: purposes, blocks,
    canonical homes, copies that should import them, open decisions), `structure.mjs` (estate to repo to category to
    block), `relate.mjs` (counts wires per node into one text line), `reactions.mjs` (which block pairs are proven
    together), `universe-viewer/index.html` + `view.js` (a browser record viewer that checks each line's SHA-256 in the page).
  - Star builders: `src/stars/builders/chemistry.mjs` (compounds from composition tests), `src/stars/builders/random.mjs`
    (date-seeded random links), and a five-class sorter in the `builders/` folder whose classes are Structure,
    Movement, Computation, Flow and Data.
- **Data produced.**
  - `src/stars/LINES.md`, 49 MB, tab-separated `number<TAB>code`: 501,632 unique lines, numbered 1 to 912,075 (gaps
    are numbers never issued). Generated 2026-12-04.
  - `src/stars/code/f/<bucket>.json`, 265 files, 70 MB in total, 500 families per bucket, 28,844 families. Each record:
    `n, names[], kind, standalone, needs[], first_written, files, versions, repos[], lines[] (permanent line keys),
    uses[], used_by[], places[{repo, commit, path, first, last, name, live}]`.
  - `src/stars/code/index.json` (bucket index), `src/stars/code/names.json` (464 KB, name to family numbers).
  - `src/stars/blocks/blocks.json` (1.3 MB): 12 categories, each with id, title and **colour**, and 794 blocks,
    each with number, two-letter **symbol**, title, category, kind, state, functions, needs, repos.
    `blocks/families.json` (block to families), `blocks/numbers.json` (persisted auto-block numbers),
    `blocks/graph.json`, `blocks/reactions.json`.
  - `src/stars/modular/graph.json` (537 KB, 303 nodes, 1,013 edges, the most-repeated families wired to repositories,
    red/amber/green by self-containment), `modular/decays.json`, `dependencies.json`, `engine-join.json`, `source.json`, `SUMMARY.md`.
  - `src/stars/library/standalone.mjs` (one copy of each self-contained function that appears twice or more).
  - The full SQLite database is a release asset (`modular-star` release), not in the clone.
- **Idea.** Identity is the number; files are lists of numbers ("tablets"); duplication becomes a lookup.
- **Runs in.** Node (GitHub Actions hourly). Viewer runs in a browser.
- **For the translator.** The **permanent identity layer** for lines and functions. Family records give the
  "copies of this logic" count (glyph brightness or a stacked glyph), `standalone` vs `needs` (solid vs open glyph),
  `uses`/`used_by` (wires), and `first_written` (age). Block symbols and category colours are a ready-made glyph
  alphabet (a two-letter tile like a periodic table). `find-prior.mjs` is the "is this real or a copy?" question as a
  command.

### 2.2 Star Quantum Twin (star-quantum-twin repo): the whole line set on the GPU

- **What it is.** One WebGL2 page (`src/star-quantum-twin/index.html`, `quantum.js`) that uploads every family line
  and every unique numbered line to the GPU once and places each point in the vertex shader from its key, family,
  block and category. A mirrored "twin" is drawn at 40 % brightness. A per-function two-state model is driven by a
  seeded generator (FNV-1a hash + mulberry32) whose seed is on the record.
- **Data produced.** `src/star-quantum-twin/data/`: `lines.bin` (2.66 MB, 664,940 little-endian Uint32 family-line
  entries), `all-lines.bin` (1.0 MB, 250,174 Uint32 line keys), `all-lines.family.bin` (Uint8 flag), `all-lines.len.bin`
  (Uint16 code length), `families.json` (2.2 MB), `blocks.json` (55 KB), `electron.json` (caller shell counts, 221 KB),
  `provenance.json` (every fetch URL). Builders `build_state.mjs`, `amend_pack.mjs`; proofs and screenshots in `proof/`.
- **Idea.** Binary columnar packs + positions computed in the shader = hundreds of thousands of points with zero
  stored coordinates. Category sectors with arc width proportional to family count.
- **Runs in.** Browser (WebGL2). Builders in Node.
- **For the translator.** The **binary pack format** and **shader placement** pattern for the "see everything at once"
  view. The sector-by-category, arc-by-block radial layout is a good overview picture. The seeded, logged generator
  is a pattern for any randomness (none should be unlogged).

### 2.3 Spiders: genome spider, federation viewer, build plan, and the "maths genome"

- **Genome spider.** `src/spiders/species/genome-spider/spider.mjs` (Node stdlib only) walks local clones and emits
  nodes (repos and significant units), evidenced edges (each with file, line, pattern, snippet) and five markers:
  **duplication, drift, dead code, re-doing, uncomposed**. Proof: `genome.proof.mjs`. Libraries in `lib/`
  (`classify.mjs`, `edges.mjs`, `git.mjs`, `markers.mjs`, `schema.mjs`), `lineage.mjs` for file ancestry.
  Data: `data/genome.json` (3.2 MB, schema `genome-spider.genome.v1`, 19 repos), `nodes.json` (777 KB),
  `edges.json` (184 KB), `gridatlas-lineage.json`, plus timestamped receipts in `receipts/`.
- **Federation and seer viewers.** `src/spiders/species/federation-spider/index.html`,
  `src/spiders/species/seer-spider/index.html`: the Spider card dashboard (column view and spider view, focused node
  plus neighbours only).
- **Build plan.** `src/spiders/codex/build-plan/` (`build.mjs`, `viewer.mjs`, `viewer.browser.mjs`,
  `master-plan.geojson`, `data/nodes.json`, `edges.json`, `evidence.json`): a planning graph kept separate from the
  observed dependency graph, with immutable plan revisions. `estate-audit.py` audits the estate.
- **The "maths genome".** The dictionary repo's `data/dictionary.json` names its maths genome as the engine graph:
  `src/ventus-grid-engine/genome/engine-graph.json` (53 file nodes, 51 edges typed `duplicates` 18, `supersedes` 13,
  `should_import` 10, `drifts_from` 7, `imports` 3; each edge carries file, line range and method). Builder
  `genome/build-graph.mjs`. It names `engine/geo-core.js` as "the one haversine". The Spider receiver that loads all
  these graphs is `src/ventus-grid-engine/index.html` with `spider/manifest.json` (graph list with measured counts)
  and `spider/manifest.proof.mjs` (fails if a served count differs).
- **Runs in.** Node (spider, build plan) and browser (dashboards).
- **For the translator.** The five genome markers are exactly the **illusion classes** (copy, drift, dead,
  re-done, uncomposed). The engine graph's edge types are the **debt vocabulary** (should import, supersedes,
  drifts from). The Spider node format `{label, type, rag, reason, gh, ext}` / edge `{from, to, type}` is the card
  and wire format every existing dashboard already reads, so the translator can publish into it for free.

### 2.4 CVAA (cvaa repo): executable checks that refuse

- **What it is.** "Vaccines": 48 markdown files in `src/cvaa/vaccines/`, each a named failure mode with an
  executable antibody (a JavaScript function of a data-only repo snapshot that returns findings). `inoculate.mjs`
  runs them fail-closed in workers with no network, shell or environment, 5 s cap, each vaccine pinned by SHA-256 in
  `vaccines.lock`. Writes SARIF. `tools/selftest.mjs` proves every antibody fires on its diseased fixture.
- **Relevant vaccines.** `no-app-copies` (whole app copied into timestamped folders), `derived-state-not-authored`,
  `dead-ends-explained`, `observed-before-asserted`, `gpu-reuse-before-new-infrastructure`, `star-grammar`,
  `quantum-star-protocol`, `kuiper-belt-record-paths-not-prose`.
- **Runs in.** Node.
- **For the translator.** A **verification gate**: the translator's own output can be inoculated (for example "no
  number on a page without a source", "no copy drawn as unique"). The vaccine findings per repo are also a layer:
  a repo that fails `no-app-copies` should show its copies as stacked ghosts.

### 2.5 The GPU furnace work

- **Paths.** `cosmic/docs/CUDA-FURNACE-PROGRESS-20260925.md`, `cosmic/docs/APOLOGY-TO-FUTURE-GPU-REUSE-20260925.md`,
  `src/worlds-/src/furnace.py` and `annihilate.py`, `src/gpu-drivers-for-global-grid/engine/` (`ventus_engine.py`,
  `fused.py`, `selftest.py`), `src/gpu-drivers-for-global-grid/studies/homepage-two-photons-20260925/` (pair, browser
  and rejection receipts), `src/gpu-drivers-for-global-grid/claude/` (WebGPU bench), `src/gpu-drivers-for-global-grid/codex/`
  (`review-repo.py` writes a commit-pinned source review without running code; `learn-repo.py` is a local lexical
  model that only proposes), `docs/GPU-TESTING-LESSONS-20260924.md`.
- **Idea.** Two independent channels compute the same arithmetic (NVRTC-compiled kernel and CuPy array graph); any
  disagreement fails the run. One billion synthetic identifiers agreed with zero mismatches in about 2.5 s. Lessons:
  keep arrays resident on the card, reduce before transfer, size batches from free memory, and a rate is not a
  result until checked against a reference. The WebGPU bench found the card loses end-to-end on a 26 MB text parse
  unless the buffer stays resident (then 3.15 times faster).
- **Runs in.** Python with CUDA/CuPy (local machine), browser WebGPU.
- **For the translator.** Not needed for drawing at today's scale (hundreds of thousands of points render fine in
  WebGL2). Reusable as the **pair rule** for verification: compute every glyph property two independent ways (for
  example Python builder and in-page JavaScript) and refuse on disagreement. Also a ready path if the translator ever
  needs all-pairs similarity over every function (MinHash comparisons) at billions of pairs.

### 2.6 Kuiper (kuiper2): the wafer, the cosmos tables, editions and keys

- **What it is.** The estate drawn as a classified belt of bodies, each placed by a key (commit SHA, tree SHA or
  file SHA-256), never by narrative. Laws in `kuiper2/README.md`, `LAWS.md`, `SPEC.md`, `SPEC-INFINITE.md`.
- **Six orbital elements per body** (`README.md`): distance from the shepherd (reference distance in the federation
  graph), eccentricity (variance of commit intervals), inclination (1 minus shared references over total), mass
  (bytes or lines), resonance (commit cadence ratio), epoch. **Classes**: shepherd, resonant, classical cold
  (frozen), classical hot (active), scattered (thrown out and returning), detached (no shared references and no
  commit in 60 days). **Seventh law**: a body without an openable destination is drawn dim and counted.
- **The wafer.** `kuiper2/cosmos/wafer.tsv` (727 KB, one row per commit: unix time, lines, repo index, sha12, gap
  before), `cosmos/wafer-meta.json` (18,114 commits, 104 repositories, 119.9 billion address space, 16 % "silence";
  law `r = sqrt(key), theta = 2 pi frac(key x 2654435769 / 2^32)`), `cosmos/belt.tsv`, `repos.tsv`, `standing.tsv`,
  `pulse.tsv`, `permanence.json`. Built by `tools/wafer_keys.py` (every line ever written gets a key in time order;
  gaps between commits are unissued keys proportional to elapsed time, so the dark rings are time) and
  `tools/wafer_topup.py`, checked by `tools/permanence.py`.
- **Blob-depth estate.** `tools/estate.py` writes `estate-network.json` (1.2 MB, 19,441 stations): one body per
  distinct blob SHA; identical content anywhere is one body whose mass carries its membership count ("copies are
  brightness, not clutter"); `rules.txt` prints every constant. `data/blob-lines.tsv` (792 KB, blob to line count).
- **Editions.** `kuiper2/editions/<stamp>/` (12 editions, 1.6 to 10 MB each). `keys.json` (1.7 MB) holds 346 hand
  picked lines, each with blob, repo, commit, path, line, title, pattern, quote, destination URL, wafer key, x, y,
  and verified/quote-match flags; `keys-min.json` is the page subset. Builders `tools/edition_keys.py`,
  `tools/edition_min.py`, `tools/element_keys.py` (gives each periodic-table element a wafer key).
- **Keys and proof.** `tools/key.py` (unattended proof: random keys from the whole, each followed to its line, hard
  stop on the first refusal), `tools/check_proof.py`, `tools/drift.py` (is each quoted line still at head; ground
  truth by `git show`), `kuiper2/proof/*.json`.
- **Other.** `kuiper2/PALETTE.md` (one colour, one meaning), `kuiper2/explore-code/` (an earlier Explore Code
  publication), `kuiper2/see-through/` (stars to 3D substation), `kuiper2/index.html` (48 KB WebGL2 belt).
- **Runs in.** Python builders, browser pages.
- **For the translator.** (a) **Copies as brightness** at blob depth is the cleanest illusion-removal rule in the
  estate. (b) **Time encoding**: wafer keys make radius equal time, so age and silence are visible. (c) **Activity
  classes** (frozen, active, scattered, detached) are a ready per-repo or per-file badge. (d) **Dim and counted** for
  anything with no destination. (e) `key.py` is the model for the translator's own random-sample proof.

### 2.7 Cosmic's telescope (cosmic/index.html)

- **What it is.** A 49 KB WebGL2 page that draws a measured hierarchy (estate to repository to commit to line,
  37.93 billion lines with copies counted) from a cartridge file: `cosmic/universe.json` (the estate),
  `cosmic/kuiper.json` (repositories only, unsorted), `cosmic/wafer.json` (a 300 mm wafer, computed geometry).
  Data: `cosmic/belt.tsv` (per repo totals), `cosmic/commits/NN.tsv` (one file per repository, fetched only when
  entered), `cosmic/estate-index.tsv` (2.8 MB, 17,599 rows: blob SHA, lines, repo, commit, path). Builders:
  `cosmic/tools/clusters.py`, `cosmic/tools/belt_split.py` (independent second walk, agreed to the digit),
  `cosmic/tools/wafer.py`.
- **Ideas worth taking whole.**
  - **A universe is a cartridge**: the engine knows nothing about git; it is given a hierarchy, a named placement
    law per level (`areal` golden spiral, `grid` stepper grid, `explicit`), and totals. It refuses on screen if a
    law is unknown or a level does not sum to its parent.
  - **Accounting every frame**: resolved + held + outside the field = the whole, else it prints MISACCOUNTED.
  - **Source confusion**: draw at most about one item per thirty pixels; beyond that a body is drawn whole with its
    count until you zoom in.
  - **Invertible addressing**: any ordinal is one fetch away (binary search of cumulative counts).
  - **Distance is time; area is share** (radius goes as the square root of the count).
- **Runs in.** Browser (WebGL2 with 2D canvas). Builders in Python.
- **For the translator.** The **zoom engine**. Feed it a cartridge whose levels are repository to folder to file
  to function and it draws the estate with honest counts and no thinning.

### 2.8 The underground reader (globalgrid2050 testcode)

- **Path.** `src/globalgrid2050/testcode/wafer-development-environment/202609180205-underground/` (siblings in the
  same folder: `202609170036-estate`, `...-block-39885`, `...-key-to-code`, `...-cable-cross-sections`, plus
  `versions.json`).
- **Files.** `lib.mjs` (the wafer logic with no DOM: `GOLDEN`, `SPACING`, placement and its inverse; the page and
  the proofs import the same file), `pick.mjs` (which line is under the finger: a uniform grid, because the wafer law
  gives every key exactly the same area, so density is uniform), `read.mjs` (reads one numbered line out of the 25 MB
  `LINES.md` with one HTTP Range request using `line-index.json`, which stores the byte offset of every 512th row),
  `app.mjs`, `pilot.mjs` + `pilot-rules.js` (typed plain-word commands mapped to actions by visible rules, no model),
  `underground-network.json` (20 KB: 341 London Underground stations and edges, unit square), `proof/*.check.mjs`,
  `QUANTUM-STAR-PROTOCOL.md` (laws: identity never moves; positions computed, never stored; links drawn between keys,
  not positions; colour only when something happens; pink reserved for a broken pair).
- **Runs in.** Browser.
- **For the translator.** Three small, proven modules to lift unchanged: **placement + inverse**, **constant-time
  picking**, and **range reading of source text** so a glyph can show its real line without loading the estate.
  The protocol is a good rule set for the translator's own page.

### 2.9 galaxies-wafers

- **What it is.** The wafer as a fixed basemap (`src/galaxies-wafers/wafer.mjs`) with GridAtlas-style toggleable
  layers (`layers-panel.mjs`, states WAIT / LOAD / OK / EMPTY / FAIL), 33 iterations in `iterations/` (code card,
  periodic table, tunnels, spider and galaxy, journey...).
- **Layer format.** A **CodeFeatureCollection**: GeoJSON shape, but geometry holds permanent keys, never coordinates
  (`{"type":"Point","key":8285}`, `{"type":"LineString","keys":[3,4]}`). `build/build_layers.py` refuses any key the
  numbered database does not hold and records the hash of every source.
- **Data.** `src/galaxies-wafers/layers/` (11 MB): `copying.json` (4.1 MB, lines carried by 2 to 40 functions),
  `crossname.json` (differently named functions sharing lines), `blocks.json`, `engine.json`, `grid-engine-shell.json`,
  `declared.json`, `learned.json`, `tunnels.json` (787 KB), `manifest.json`, `modules/`, `tiles/`.
- **Deep links.** `src/galaxies-wafers/engine/code-galaxy-engine.mjs` + `receivers.json`: one identity parameter
  (`line`), a frozen parameter table, pure build/parse functions, and a link to a retired receiver throws.
- **Runs in.** Browser; Python builders.
- **For the translator.** The **layer format** lets every analysis (copies, dead code, purity, pipeline stage) be an
  overlay on one stable map without disagreeing about positions. The deep-link contract makes every glyph linkable.

### 2.10 kuiper-drawing-engine and sld

- **What it is.** `src/kuiper-drawing-engine/web/` (`geometry.mjs` validates numeric layout settings with ranges and
  throws on unknown keys; `app.mjs` plan and 3D views of a solar array). `vendor/powsybl-symbols/` holds seven open
  electrical symbols (SVG + manifest + licence). The full open symbol catalogue is `src/sld/data/library.json` (64 KB)
  with `source-lock.json`.
- **Runs in.** Browser; Python checks in `tools/`.
- **For the translator.** Minor. The symbol library is a model for a **glyph catalogue with provenance and
  licence per symbol**. The strict input validator is a pattern for the translator's settings.

### 2.11 particle-physics-drawing-engine

- **What it is.** A framework repo (`src/particle-physics-drawing-engine/README.md`, `FORMULA.md`, `FRAMEWORK.md`,
  `SCOPE.md`) whose thesis is: every drawn thing is a same-sized particle with a permanent address; meaning is carried
  by position and density; **any complex system is a scope plus a law**.
- **Tools.** `tools/networks.py` (GeoJSON to `{stations, edges}` in the unit square: equirectangular projection,
  Douglas-Peucker simplification, shared vertices merged), `tools/underground.py` (a network drawn by a schematic law
  that snaps edges toward the eight compass directions, 200 passes), `tools/particles.py` (generated layers of
  2^18 = 262,144 slots from recipe + seed, hashed on two operating systems), `tools/spiral_vs_stack.py`,
  `tools/fault.py`, `tools/png.py`.
- **Measurements.** `measurements/` (exactness of the integer angle law: 0.19 px inside a 2^18 layer; 4,194,304
  points placed in a shader in 1.8 ms per frame; zero overlaps for 250,174 points). `results/` is 312 MB of run
  output, mostly images. `sample-images/` shows six views of the same lines (wafer, code card, twin star, ring
  journey, chord dependencies, periodic table).
- **Runs in.** Python builders, browser pages.
- **For the translator.** The **schematic network law** is the right drawing for a code pipeline (ingest to transform
  to output as a metro map whose stations are files and lines are data flows). The **integer angle law**
  (`frac = slot x 2654435769 mod 2^32 / 2^32`) gives identical positions on every device.

### 2.12 graphics-engines-open-source

- **What it is.** A dependency-free WebGL electrical site explorer (`src/graphics-engines-open-source/web/explore.mjs`,
  `index.html`, `route-file.mjs`), with GridAtlas pickers and a `source-manifest.json` recording SHA-256 of every file
  copied from kuiper-drawing-engine. `gridatlas_gpu.py` and `check_scene_gpu.py` do GPU proximity with a CPU witness.
- **For the translator.** Little direct reuse. The **source manifest with hashes** for copied files is the right
  provenance pattern when the translator lifts modules from other repos.

### 2.13 The Elements catalogue (elements repo)

- **What it is.** `src/elements/build/build_catalogue.py` builds a catalogue of every element (block), app, served
  surface and function over 10 line occurrences, keyed with keys the estate already uses (`block:<Sym>`,
  `surface:<url>`, `family:<n>`, `line:<n>`). `tests/check_catalogue.py` rebuilds every row independently and
  compares field by field, and prints what it cannot prove.
- **Data.** `src/elements/catalogue/functions.json` (4.5 MB), `elements.json` (278 KB), `apps.json`, `surfaces.json`,
  `provenance.json` (inputs pinned by SHA-256); readable pages `CATALOGUE.md`, `APPS.md`, `ELEMENTS.md`,
  `SURFACES.md`, `functions/<category>.md`; pinned input `inputs/blocks-2026-09-15T182826149Z.json`.
- **Runs in.** Python.
- **For the translator.** The **assembly level**: which functions make which element, which elements make which
  app, which app is served where. That is the middle zoom level between "file" and "estate", and the place to show
  that a feature is real (it has a live surface) or not (no surface).

### 2.14 The dictionary repo: dictionary and fingerprints

- **Dictionary.** `vedic-/data/dictionary.json` (228 KB, 102 entries, next number 103).
  Each entry: number, a permanent GG2050 id, a plain-English **word** (MEASURE, BEARING, DESTINATION, VOLTAGE,
  FIND NEARBY PROJECTS, CHECK FIRM CAPACITY ...), kind, translation reference (for example `geodesy:distanceKm`),
  inputs, output, state, periodic category and block candidate, five-class candidate, application and its URL.
  Statement structure in `vedic-/docs/VEDIC-LANGUAGE.md`: Application, Capability, When, Uses, Produces,
  Cannot conclude, Evidence, Identity, State. Tests and validators in `vedic-/tools/`.
- **Fingerprints** (local work, present only in `/home/claude/vedic-/fingerprints/`, not in the public clone).
  `extract.py` writes `out/units.parquet` (6.9 MB, 35,362 units: function, method or class), contract in
  `fingerprints/CONTRACT.md`: per unit `unit_id`, repo, commit, path, blob, lang, kind, name, params, line range,
  sizes, **`exact_hash`** (whitespace and comments removed), **`struct_hash`** (identifiers, numbers and strings
  replaced by placeholders), **`minhash`** (64 values over 5-token shingles), doc, calls, **`unit_terms`** (km, kV,
  MW, lat, lon ...), **`side_effects`** (dom, network, storage, filesystem, process, console, random, time) and
  **`pure`**. `candidates.py` clusters exact groups then near-copies by banded MinHash with union-find
  (14,390 clusters, 902 candidate words, rules version 6 in `rules.json`); `modular_join.py` joins
  to Modular Star families; `enrich.py` joins to the Elements catalogue; `review_page.py` writes
  `out/candidates.html` (3.3 MB). Summary in `fingerprints/LATEST.md`.
- **Runs in.** Python (pyarrow); output pages are static.
- **For the translator.** The richest **per-function evidence** in the estate. Exact and structural hashes separate
  word-for-word copies from same-shape copies; MinHash clusters give near-copies; side-effect categories and `pure`
  give a direct glyph encoding (a pure function is a clean shape; each side effect adds a mark); unit terms give
  the domain badge (geodesy, power, energy). Dictionary words are the **plain-English label** on the glyph.

### 2.15 Explore Code (cosmic/tools/explore): the current backbone

- **What it is.** `cosmic/tools/explore/build.py` (202 KB) reads every public repo at HEAD, keeps each code blob
  once and only the newest of each timestamped family, groups files into topics and about 2,000 pages, and writes a
  plain-English statement per file. `describe.py` and `agentdocs.py` produce titles, synopses, the four-part block
  and per-file `domain_stage`, `canonical_status` + `duplicate_of`, `data_contracts`. `visualise.py` writes
  `visual/index.html` (pipeline, estate map and topic flow, coloured by role, topic, stage or pattern, with a
  reachability overlay). `chess/CONTRACT.md` maps communities to chess pieces.
- **Data.** `build_graph.json` (schema `explore-build-graph-v1`, contract `cosmic/tools/explore/GRAPH-CONTRACT.md`):
  per file repo, path, lang, lines, title, achieves, why, stage, imports, dependents, defines, pure, role,
  reachability, duplicate_of. `data/code.parquet` searchable in the browser with DuckDB.
- **Lab.** `cosmic/tools/explore/lab/`: `communities.py` (Louvain and label propagation), `importance.py`
  (PageRank, reverse PageRank, betweenness, k-core), `pipeline.py` (strongly connected components then longest-path
  layering), `semantic.py` (TF-IDF over identifier words, SVD, spherical k-means), `drift.py` (duplication and drift
  from structural fingerprints), `links.py` (missing-link candidates), `wafer.py` (compares six layouts for stability
  when files are added and removed). `run.py` runs each experiment twice and refuses if the outputs differ.
- **Already started here.** `cosmic/tools/explore/translator/glyphs.py` (one deterministic SVG pictogram per file:
  role colour, stage shape, size steps, solid if reachable, stacked if a copy, rays for links) and `clarity.py`
  (pages that split every file into core, copies, reached only via copies, and unreached).
- **Runs in.** Python builders; static pages.
- **For the translator.** The **graph the translator should read**. It already holds stage, role, reachability and
  duplicates per file, and the lab adds layers and communities. The translator is the picture layer on top.

### 2.16 Other things that draw, lay out, classify, fingerprint or verify

| Tool | Path | What it gives |
|---|---|---|
| Ten views of the code universe | `src/globalgrid2050/testcode/202609141522/` (`SPEC.md`, `core.js`, `v01-spider-drill` ... `v10-ide-search`: radial sunburst, particle universe, periodic arrows, chord dependencies, treemap of lines, flow of repos, ring journey, line river) | ten tested layouts over the same live data, each a single HTML file; `SPEC.md` lists the data URLs and shapes and caps labelled elements at about 400 |
| Star Generator grammar | `src/globalgrid2050/testcode/202609142225/GRAMMAR.md`, `core.js`, `gl.js`, `lenses/{chord,column,particle,ring,river,table}.js` | a fixed vocabulary of keys (`cat:`, `repo:`, `block:`, `family:`, `line:`), one display label per key, relationship words with fixed colours |
| Line Wafer pages | `src/globalgrid2050/testcode/202609151339/`, `202609160207/` (with `read.mjs`, `pick.mjs`) | earlier versions of the underground reader's wafer |
| Edge vocabulary | `src/stars/relationships/VOCABULARY.md`, `ENGINE-PATCH.md` | one meaning and one glyph per wire type (depends-on, contains, found-in, canonical, should-import, supersedes, unstable ...) |
| SCADA palette | `kuiper2/PALETTE.md` | grey-blue record, cyan instrument, green energised, amber attention, magenta selected, navy ground; no decorative colour |
| Star-maker | `src/star-maker/` (`elements/table.json` the 47-element periodic table, `electron/atoms.json` caller shells, `chemistry/`, `logic/`) | compositions driven in a browser and recorded as green or red; the source of block numbers 1 to 47 |
| Star electron | `src/star-electron-star/` | the published Line Wafer with typed commands |
| Code generator | `src/code-generator/generate.mjs`, `rules.mjs` | assembles new apps from family numbers, copied exactly at the recorded commit |
| Registry | `src/registry_of_all_content_in_repos_and_dependencies/registry/` (`registry_v000N.json` 1.4 MB each, `graph_latest.json`, `kernel.json`, `registry.md` 3.7 MB) | versioned registry of repo content and dependencies |
| Wire-frame scanner | `src/wire-frame-scanner/scanner/core.py` | deterministic rules on GPU (CuPy) or CPU (NumPy) that must agree exactly; the pair rule again |
| Grid-engine spider receiver | `src/ventus-grid-engine/index.html`, `spider-sandbox.html`, `spider/manifest.json`, `spider/manifest.proof.mjs` | the card dashboard every graph can be published into |
| Maths notes | `src/maths/10-kuiper-placement-law.md`, `08-golden-ratio-and-golden-angle.md`, `07a-powers-of-two-and-the-32-bit-odometer.md` | plain-English derivation of the placement law, good for the translator's "how to read this picture" page |
| Federation spider | `src/data-federation-map-for-globalgrid2050-all-repos/dashboard/` | the original spider dashboard and radial view |

---

## 3. The ten most reusable pieces, ranked

1. **Modular Star permanent numbers** (`src/stars/LINES.md`, `src/stars/code/f/*.json`, `src/stars/code/names.json`,
   `src/stars/modular-star/check-permanent.mjs`). Identity for every unique line and function family, with copy
   counts, needs, uses and first-written dates. Everything else should key off these.
2. **The wafer placement law, its inverse, picking and range reading** (`.../202609180205-underground/lib.mjs`,
   `pick.mjs`, `read.mjs`, `line-index.json`; `src/galaxies-wafers/wafer.mjs`; integer law in
   `src/particle-physics-drawing-engine/FORMULA.md`). A map that never moves, costs no stored coordinates, and can show
   any line's text with one request.
3. **Fingerprints per function** (`/home/claude/vedic-/fingerprints/out/units.parquet`, `candidates.parquet`,
   `CONTRACT.md`, `candidates.py`). Exact, structural and near-copy identity, purity and side effects, domain terms.
4. **Explore Code graph and lab** (`cosmic/tools/explore/build.py`, `GRAPH-CONTRACT.md`, `lab/pipeline.py`,
   `lab/communities.py`, `lab/importance.py`, `lab/semantic.py`). Per-file stage, role, reachability, duplicates,
   pipeline layers and communities: the structure of the picture.
5. **Cosmic telescope engine and cartridge format** (`cosmic/index.html`, `cosmic/universe.json`, `cosmic/tools/clusters.py`).
   Zoom from estate to line with honest accounting and a density cap.
6. **The periodic table of blocks, the Elements catalogue and the dictionary words** (`src/stars/blocks/blocks.json`,
   `src/elements/catalogue/*.json`, `vedic-/data/dictionary.json`). A ready glyph alphabet (two-letter symbols,
   12 category colours) and plain-English names, plus the function to element to app to surface assembly.
7. **The key-based layer format and deep-link contract** (`src/galaxies-wafers/README.md` layer format,
   `build/build_layers.py`, `engine/code-galaxy-engine.mjs`). Every analysis becomes a toggleable overlay that cannot
   disagree with the map; every glyph is a link.
8. **The encoding legend: edge vocabulary, palette and display grammar** (`src/stars/relationships/VOCABULARY.md`,
   `kuiper2/PALETTE.md`, `src/globalgrid2050/testcode/202609142225/GRAMMAR.md`). One meaning per colour, per wire
   and per label, already agreed across the estate.
9. **Blob-depth estate with copies as brightness, and the Kuiper activity classes** (`kuiper2/tools/estate.py`,
   `kuiper2/estate-network.json`, `kuiper2/README.md` classes, `src/spiders/species/genome-spider/lib/markers.mjs`).
   The rule that makes illusion visible: one body per distinct content, copies add brightness, dead and detached
   things are dim and counted.
10. **The verification stack** (`kuiper2/tools/key.py` random-key proof, `src/stars/modular-star/check-permanent.mjs`,
    `src/cvaa/inoculate.mjs` + `vaccines/`, `cosmic/tools/explore/lab/run.py` double-run, `src/elements/tests/check_catalogue.py`
    independent rebuild, the furnace pair rule in `src/worlds-/src/furnace.py`). Every published picture can be
    re-derived and refused.

Honourable mentions: the schematic metro law (`src/particle-physics-drawing-engine/tools/underground.py`) for
pipeline drawings; the ten layouts in `src/globalgrid2050/testcode/202609141522/`; the GPU binary pack pattern in
`src/star-quantum-twin/data/`.

---

## 4. Proposed design for the pictorial translator

### 4.1 Principles (taken from the estate's own laws)

- **No invented identity.** A file is its blob SHA; a function is its Modular Star family number (or its fingerprint
  `unit_id` where no family exists yet); a line is its Modular Star line key. Missing identity is shown as "not yet
  numbered", never filled in.
- **Positions are computed, never stored.** Each view is a named law `key to (x, y)` printed with its constants.
- **Copies are brightness, not clutter.** Draw one glyph per distinct content; its copy count changes brightness
  and a small stack mark. The copies themselves appear only when asked.
- **Every number has a source and a failure path.** Each count on a page names the script that produced it; the page
  checks that its parts add up to its whole.
- **Candidate, not verdict.** "Copy", "unreached" and "generated" are proposals with evidence. Nothing is deleted.

### 4.2 Data pipeline (Python, in `cosmic/tools/explore/translator/`)

1. **Read** `build_graph.json` (files, stage, role, reachability, duplicate_of, imports, dependents), the lab overlays
   (communities, importance, pipeline layers), `units.parquet` and `candidates.parquet` (per-function hashes,
   clusters, purity, side effects, unit terms), Modular Star family buckets (`code/f/*.json`) and blocks
   (`blocks/blocks.json`), the dictionary (`data/dictionary.json`) and the Elements catalogue.
2. **Join on keys only**: file by repo + path + blob; function by repo + path + line range to family (as
   `fingerprints/modular_join.py` already does); block by family membership; word by dictionary translation reference.
3. **Classify for illusion** (each with its evidence field):
   - *exact copy*: same blob or same `exact_hash`; *same-shape copy*: same `struct_hash`; *near copy*: same MinHash cluster;
   - *superseded or should import*: engine-graph and `sense.mjs` edges;
   - *unreached*: not reachable from an entry point; *reached only via copies*: as in `clarity.py`;
   - *noise*: minified, vendored, generated or data blobs (the clean/ tools);
   - *real core*: everything else. The four or five classes are disjoint and must sum to the whole.
4. **Write** `translator.json` (one record per unique file and per unique function with glyph fields and evidence),
   key-based layers in the galaxies-wafers format, and a cartridge in the cosmic format.
5. **Prove**: run twice and compare bytes; rebuild a random sample of records from source (as `key.py` does) and follow
   each key to its line with `git show`; refuse on any mismatch; optionally add a CVAA vaccine for the translator.

### 4.3 The glyph (one per unique file, and one per unique function inside it)

| Visual channel | Meaning | Source |
|---|---|---|
| shape | pipeline stage: ingest, transform, output, unknown | `build_graph.json` stage (already in `glyphs.py`) |
| fill colour | category (12 periodic-table colours) or role, legend fixed | `blocks.json` categories / `roles` |
| two-letter tile | block symbol where the function belongs to a named block | `blocks.json` symbol |
| area | lines of unique code (area proportional to lines, square-root radius) | Modular Star / build graph |
| solid vs outline | reachable from an entry point vs not | build graph reachability |
| brightness and stack mark | number of copies collapsed into this one glyph | blob counts, `exact_hash`, family `files` |
| edge ticks | side effects: one tick per category (DOM, network, storage, file system, process) | fingerprints `side_effects` |
| clean centre dot | pure function | fingerprints `pure` |
| amber outline | should import / superseded (debt) | engine graph, `sense.mjs` |
| magenta | selected; pink | a broken pair (key does not resolve) | palette and protocol |
| label | the dictionary word if one exists, else the plain-English title | dictionary, `describe.py` |

### 4.4 Views (same glyphs, different laws)

1. **Map of everything** (stable): every unique line on the wafer law, with function and file glyphs as key-based
   layers on top. Rendered with the Quantum Twin binary pack pattern in WebGL2, 2D fallback.
2. **Zoom** (cosmic engine): cartridge levels estate, repository, folder, file, function, line; accounting checked
   every frame; one item per thirty pixels.
3. **Pipeline as a metro map**: lab pipeline layers placed left to right, edges snapped to eight directions as in
   `underground.py`; stations are files, lines are imports and data contracts; dim stations are unreached.
4. **Periodic table**: blocks as tiles in category columns; tile brightness is copies, tile outline is debt.
5. **Illusion vs real**: two fields side by side, real core on the left, collapsed copies, unreached and noise on the
   right, each with its count and a sentence of evidence (extends `clarity.py`).

### 4.5 The text card (every glyph opens one)

Title and dictionary word; the four-part block (what it does, why it exists, inputs and outputs, downstream impact)
from `describe.py` / `agentdocs.py`; identity line (`repo@commit path:from-to`, blob, family #, line keys); the first
lines of real code fetched by HTTP Range from `LINES.md` (`read.mjs`); copies and near copies with links; what it
cannot conclude; evidence state (declared, inferred, tested, unknown).

### 4.6 Build order

1. Join and classify in Python, write `translator.json`, prove determinism (one day; most fields exist).
2. Extend `glyphs.py` with the fingerprint channels (ticks, purity, brightness) and the dictionary label.
3. Emit layers and a cosmic cartridge; lift `lib.mjs`, `pick.mjs`, `read.mjs` unchanged with a hash manifest.
4. Add the metro and periodic views; publish a Spider manifest entry so existing dashboards can open it.
5. Add the random-key proof and a CVAA vaccine; publish counts that add to the whole on every page.
