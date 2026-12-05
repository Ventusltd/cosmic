# DISTILLED — Big Bang translation rules (arbiter TALLY-58)

Proposal only: `describe_bigbang.py` (tests: `test_describe_bigbang.py`, 6 passed). The coordinator decides whether to wire it into describe.py.

## Evidence

Final round (judge v1.3, 60 seeded files per match, stratified by role and repo): TRUSS-47 2.5 pts (Elo 1713), CADASTRE-27 2.5 (1709), FEEDER-47 1 (1581), baseline 0 (997); PRIMER-48 skipped (import error in its file, reported). 0 hard fails. Full crosstable: /tmp/vk/bigbang/arena/games.json, results.md.
Over all 280 arena files: describe_bigbang mean judge total 12.18 vs baseline (describe.py) 7.90; beats baseline on 258/280 files; invented() = 0; quoted identifiers absent from the source = 0.
Not yet entered as a ranked player against the writers; scores are judge totals, not owner review.

## Rules merged (source player -> rule)

1. R1 verb-led function clauses, file order, max 3 in the synopsis: "computes rating (`compute_rating`)" (TRUSS-47, PRIMER-48). Coverage was the largest gap over baseline.
2. R1b non-verb names said by their own words: "the seg dist helper (`segDist`)", never turned into invented verbs (PRIMER-48).
3. R7 literal I/O facts: files read/written, `--flags`, events, map/canvas/GPU drawing, from source patterns only (TRUSS-47).
4. R4 verified specifics in the source's own spelling: standards (IEC/BS/ISO numbers, G99, EPSG), method words (haversine, Vincenty ...), ratings with numbers ("33 kV") (FEEDER-47).
5. R2/R3 own words then estate context: cleaned leading comment, else README sentence naming the file, else nearest README; repo descriptor or non-generic folder as place; "Used by <title>" (CADASTRE-27).
6. R5/R6 guards: synopsis padded/cut to 12-40 words, no 4+ `names` per sentence, per-sentence invented() and quote-in-source checks (drop clause, then sentence); R0 fall back to describe.py when nothing better.

## 20 before/after examples (before = describe.py, after = describe_bigbang)

Every `quoted` identifier below was checked to occur in the file's source (script: /tmp/vk/bigbang/arena/distil.py).

### 1. `faraday@e439b450f37a bench/traction_cases.py:1-45` (transform) — judge 3.40 -> 15.40

- before: **Traction Cases** — A Python module in Faraday. DC TRACTION: solar fed straight into a metro's direct current traction system, as sums that can fail.
- after: **Traction Cases** — A Python module in the bench folder that is built from the t chain helper (`t_chain`), the t scale helper (`t_scale`) and the t known helper (`t_known`). DC TRACTION: solar fed straight into a metro's direct current traction system, as sums that can fail. It is built from the registry step (`registry`). Its code works with 80 GWh, 64 MW and 100 GWh.
- verified identifiers: `t_chain`, `t_scale`, `t_known`, `registry`

### 2. `ventus-grid-engine@ad566356a44e proofs/interconnector-economics.proof.mjs:1-166` (energy-data) — judge 3.80 -> 15.05

- before: **Interconnector Economics Proof** — A JavaScript module in Ventus Grid Engine. An edge between two systems, priced.
- after: **Interconnector Economics Proof** — A JavaScript module in the proofs folder that is built from the check step (`check`), the near step (`near`) and the throws step (`throws`). An edge between two systems, priced. Its code works with 10.3 GW, 1 GW and 7.65 GW.
- verified identifiers: `check`, `near`, `throws`

### 3. `gridmachine1@c6cbf9686eea 202609071322-linux-handover/probes/cd-trace.mjs:1-70` (ingest) — judge 3.40 -> 14.25

- before: **CD Trace** — A JavaScript module in Gridmachine1 that uses SHA-256. For each artefact a commit produced, is the live origin serving exactly the bytes git holds?
- after: **CD Trace** — A JavaScript module in the probes folder that is built from the sha step (`sha`), the blob step (`blob`) and the head step (`head`), using sha256. For each artefact a commit produced, is the live origin serving exactly the bytes git holds? Read in this order, then do section 6 of the runbook.
- verified identifiers: `sha`, `blob`, `head`

### 4. `gridatlas@f944f8dcbc09 atlas/modules/202609012250-rating-envelope.js:1-213` (electrical) — judge 3.80 -> 14.30

- before: **Rating Envelope** — A JavaScript file in GridAtlas. What the operator publishes a circuit can carry, season by season - and a structural refusal to add those numbers up.
- after: **Rating Envelope** — A JavaScript file in the atlas folder that is built from the seasons of helper (`seasonsOf`) and the flags for helper (`flagsFor`). What the operator publishes a circuit can carry, season by season - and a structural refusal to add those numbers up. Its code works with 000 MVA, 400 kV and 132 kV.
- verified identifiers: `seasonsOf`, `flagsFor`

### 5. `teleprinter@7c54ba808f64 drivers/gridatlas/ci.mjs:1-236` (automation) — judge 4.40 -> 14.85

- before: **GridAtlas CI** — A JavaScript module in Teleprinter that uses SHA-256. One command, a JSON verdict, and an exit code — so the same check runs on this laptop, in a hook, or in a workflow, and gives the same answer.
- after: **GridAtlas CI** — A JavaScript module in the gridatlas folder that is built from the record step (`record`), the parses step (`parses`) and the git step (`git`), using SHA-256 and sha256. Emit the record exactly as it was.
- verified identifiers: `record`, `parses`, `git`

### 6. `lightning@2882145e28a0 tests/test_history.py:1-453` (test) — judge 4.60 -> 15.00

- before: **Test History** — A test in Lightning that checks History and Collect, using SHA-256. Offline contracts for the one-year lightning archive (index v2); no network.
- after: **Test History** — A test in Open-source UK-wide lightning visualisation for GridAtlas that sets up (`setUp`) and is built from the rows with flashes helper (`rows_with_flashes`) and the lightning history tests class (`LightningHistoryTests`), using sha256. Offline contracts for the one-year lightning archive (index v2); no network. It is built from the tear down helper (`tearDown`), the flash step (`flash`) and the scan step (`scan`).
- verified identifiers: `setUp`, `rows_with_flashes`, `LightningHistoryTests`, `tearDown`, `flash`, `scan`

### 7. `testcode@a8a215982b13 sandbox/capsules/grid-compute/publication-candidate.py:1-41` (render) — judge 4.20 -> 14.60

- before: **Publication Candidate** — A Python module in Testcode that uses SHA-256. Freeze browser-neutral industrial data delivery and public-safe local logging.
- after: **Publication Candidate** — A Python module in the grid compute folder that reads `atlas/current.json` and is built from the read step (`read`) and the write step (`write`), using sha256. Freeze browser-neutral industrial data delivery and public-safe local logging. It is built from the dump step (`dump`).
- verified identifiers: `atlas/current.json`, `read`, `write`, `dump`

### 8. `ventus-grid-engine@ad566356a44e proofs/connection-capacity.proof.mjs:1-154` (energy-data) — judge 3.80 -> 14.05

- before: **Connection Capacity Proof** — A JavaScript module in Ventus Grid Engine. Sizing an asset against a stated cap.
- after: **Connection Capacity Proof** — A JavaScript module in the proofs folder that is built from the check step (`check`), the near step (`near`) and the throws step (`throws`). Sizing an asset against a stated cap. Its code works with 30 MW and 20 MW.
- verified identifiers: `check`, `near`, `throws`

### 9. `gemini@d65cb4c4266b scripts/build_manifest.py:1-105` (storage) — judge 3.40 -> 13.40

- before: **Gemini Build Manifest** — A Python command-line tool that uses SHA-256. Deterministic static publication; Python 3.11+, standard library.
- after: **Gemini Build Manifest** — A Python command-line tool that writes `robots.txt` and is built from the esc step (`esc`) and the write step (`write`), using sha256. Deterministic static publication; Python 3.11+, standard library. It is built from the build step (`build`) and the publish step (`publish`).
- verified identifiers: `robots.txt`, `esc`, `write`, `build`, `publish`

### 10. `worlds-@b5f15716486c src/substation.py:1-283` (electrical) — judge 4.40 -> 14.30

- before: **Substation** — A Python command-line tool in Worlds. 500MW down to one substation, every loop enumerated.
- after: **Substation** — A Python command-line tool that is built from the bins step (`bins`) and the reference step (`reference`). 500MW down to one substation, every loop enumerated. Its code works with 500 MW, 33 kV and 0.8 kV.
- verified identifiers: `bins`, `reference`

### 11. `energy-transition-simulator@a6b5ae63cc0e tests/trench-measure.cjs:1-110` (test) — judge 6.45 -> 16.00

- before: **Trench Measure** — A JavaScript module in Energy Transition Simulator. Trench-measure test: serves `prototype/` with a scratch module list (the page's own `index.json` plus trench-measure), opens `overlay.html`, runs connect-here (straight route, so no road router is called), draws the trench with the cited section.
- after: **Trench Measure** — A JavaScript module that is built from the launch step (`launch`). Trench-measure test: serves `prototype/` with a scratch module list (the page's own `index.json` plus trench-measure), opens `overlay.html`, runs connect-here (straight route. Its code works with 132 kV and 33 kV. Walk real grid connections, see them, and model real trenches.
- verified identifiers: `launch`, `prototype/`, `index.json`, `overlay.html`

### 12. `worlds-@b5f15716486c src/loop_geometry.py:1-166` (other) — judge 3.40 -> 12.90

- before: **Loop Geometry** — A Python command-line tool in Worlds. Inductance from geometry, not from a guess.
- after: **Loop Geometry** — A Python command-line tool that is built from the conductor m helper (`conductor_m`) and the inductance h helper (`inductance_h`). Inductance from geometry, not from a guess. Its code works with 3 kV and 2 kV.
- verified identifiers: `conductor_m`, `inductance_h`

### 13. `gemini@d65cb4c4266b scripts/ui/render_home.py:1-32` (transform) — judge 4.80 -> 14.25

- before: **UI Render Home** — A Python module in Gemini that uses SHA-256. Static presentation, independent of manifest data and API endpoints.
- after: **UI Render Home** — A Python module that renders home (`render_home`) and is built from the link step (`link`) and the section step (`section`), using SHA-256. Static presentation, independent of manifest data and API endpoints. Start with active tasks, source pins and agent protocol.
- verified identifiers: `render_home`, `link`, `section`

### 14. `cable-trench-or-drill@958449237b6f releases/202609052001/solar-bess-topology-v7/cable-geometry-visualiser/render-readiness.js:1-32` (interaction) — judge 5.60 -> 15.00

- before: **Render Readiness** — A JavaScript file in Cable Trench Or Drill that uses SHA-256. Observe completed original render snapshots; never invoke or replace calculations.
- after: **Render Readiness** — A JavaScript file in the cable geometry visualiser folder that is built from the publish step (`publish`), the pending step (`pending`) and the on input helper (`onInput`), using SHA-256 and Sha256. Observe completed original render snapshots; never invoke or replace calculations. It is built from the on change helper (`onChange`) and the completed step (`completed`). It responds to input, change and resize events.
- verified identifiers: `publish`, `pending`, `onInput`, `onChange`, `completed`

### 15. `data-grid-gb@4a9cef6c7c79 pipelines/fetch_assets.py:1-71` (other) — judge 3.40 -> 12.75

- before: **Fetch Assets** — A Python command-line tool in Data Grid GB that uses SHA-256. Fetch, pin and normalise the data-centre and conventional-generation sources.
- after: **Fetch Assets** — A Python command-line tool in the pipelines folder that is built from the cmd list helper (`cmd_list`), using sha256. Fetch, pin and normalise the data-centre and conventional-generation sources. The GB electricity network, as its operator publishes it, turned into data products a browser can read.
- verified identifiers: `cmd_list`

### 16. `pipelinenews@ce0a1a16f0e1 releases/202609020010-pipelinenews/202609020010-codex-atlas-lab.proof.mjs:1-123` (ingest) — judge 3.00 -> 12.00

- before: **PipelineNews Codex Atlas Lab Proof** — A JavaScript module. Executable acceptance proof for the isolated Codex MAP journey.
- after: **PipelineNews Codex Atlas Lab Proof** — A JavaScript module that is built from the check step (`check`), the text step (`text`) and the JSON step (`json`). Executable acceptance proof for the isolated Codex MAP journey. It is built from the decode step (`decode`).
- verified identifiers: `check`, `text`, `json`, `decode`

### 17. `globalgrid2050-ip-and-mac-addresses@2ba77a48351e registry.py:1-154` (storage) — judge 4.60 -> 13.60

- before: **Registry** — A Python command-line tool in GlobalGrid2050 Ip And Mac Addresses. Small public identity registry. UUIDs identify assets, not network interfaces.
- after: **Registry** — A Python command-line tool that is built from the require step (`require`), the identifier step (`identifier`) and the number step (`number`). Small public identity registry. UUIDs identify assets, not network interfaces. It is built from the timestamp step (`timestamp`), the text step (`text`) and the https step (`https`).
- verified identifiers: `require`, `identifier`, `number`, `timestamp`, `text`, `https`

### 18. `ventus-grid-engine@ad566356a44e proofs/electrical-distance.proof.mjs:1-148` (geodesy) — judge 4.20 -> 12.95

- before: **Electrical Distance Proof** — A JavaScript module in Ventus Grid Engine. How far a substation is in the network operator's own published circuits, not in kilometres.
- after: **Electrical Distance Proof** — A JavaScript module in the proofs folder that is built from the check step (`check`). How far a substation is in the network operator's own published circuits, not in kilometres. Its code works with 132 kV and 400 kV.
- verified identifiers: `check`

### 19. `satnav@ea69138ca5d5 scope/index.html:1-63` (render) — judge 4.55 -> 12.80

- before: **SatNav — Scope Page** — A web page that sets reading (`setReading`). UK electricity infrastructure navigation in development, with a GPS field compass test preview.
- after: **SatNav — Scope Page** — A web page in the scope folder that sets reading (`setReading`) and is built from the safe link helper (`safeLink`) and the valid step (`valid`). SatNav: UK electricity infrastructure navigation in development, with a GPS field compass test preview. It is built from the render step (`render`) and the load step (`load`). It responds to click, focusin and pointerdown events.
- verified identifiers: `setReading`, `safeLink`, `valid`, `render`, `load`

### 20. `kuiper-belt@2b2d48dac5d1 agents/examples/notify-kuiper.yml:1-21` (docs-config) — judge 4.20 -> 11.75

- before: **Notify Kuiper** — A configuration file in Kuiper Belt. Runs on pull requests. Install in the source repository after approval and secret configuration.
- after: **Notify Kuiper** — A configuration file in This is the framework file that refreshes kuiper after merge (`Refresh Kuiper after merge`). Install in the source repository after approval and secret configuration. Use the existing Kuiper engine for full measurements.
- verified identifiers: `Refresh Kuiper after merge`

