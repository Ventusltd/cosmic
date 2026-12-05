# MAPPING: the periodic table of the code estate

Owner: ISOTOPE-83 (MAPPER). Writer: `map.py`. Tests: `test_map.py` (11 tests, all pass).
Output: `/tmp/vk/periodic/periodic.json` (schema `explore-periodic-v1`; field list in `/tmp/vk/neural/outbox/ISOTOPE-83.md`).
Run: `python3 map.py` (stdlib only, about 9 s). Two runs give byte-identical output (sha256 `b3fd7ef9ee7c…` for this build).

The question is "if the whole code base were elements on a periodic table, what would they be?". The answer below uses only the estate's own tables and keys. No existing number or symbol is changed. Code that matches no existing element becomes a CANDIDATE: it gets a proposed symbol and no number.

## Sources (pinned in `sources` with commit and sha256)

| source | what it gives |
|---|---|
| star-maker `elements/table.json` @ f65c2f3 | the 47 elements: number, symbol, family, SETTLED/UNSETTLED, competing values |
| elements `catalogue/elements.json` @ f7a92fb | 244 register blocks `block:<Sym>` (the same numbers as star-maker for the 47) |
| elements `catalogue/functions.json` @ f7a92fb | Modular Star family `family:<n>` -> block, including 475 pack blocks `block:x<n>` that are not in the register |
| stars `blocks/blocks.json` @ d77e468 | live register: 794 blocks, a superset of the catalogue with the same numbers |
| `/tmp/vk/7/identity.json` (GENOTYPE-17) | for each graph file: blocks, family keys, Vedic clusters and words, evidence key `repo@commit path:1-N` |
| `/tmp/site8/explore-code/build_graph.json` (cut 2026-12-05T15:19:52Z) | 5,418 files: roles, stages, kinds, edges, reachability |

## Rules (deterministic; also stored in `rules` and `analogue_rules`)

1. **Numbers.** Number and symbol are copied from star-maker, then the catalogue, then the stars register, then pack blocks. A pack block takes its number from its own symbol `x<n>`; `number_basis` records this. The build aborts if a symbol has two numbers or a number has two symbols. In the data no such conflict exists, and pack numbers never clash with register numbers.
2. **Files.** Each file is assigned by the first rule that applies:
   - the blocks identity.json lists for it (`via: block`);
   - else the live-register blocks that list its repo and path (`register`);
   - else the blocks that own any of its Modular Star families (`family`);
   - else a candidate (`candidate`).

   When a file has several blocks, the primary one owns the most of the file's families, with ties going to the lower number. The others go in `also`.
3. **Candidates.** An unmapped file is clustered by the first rule it meets:
   - its strongest Vedic word (highest score, then alphabetical), when that word covers at least 3 unmapped files;
   - else its most shared path-name word, when that word covers at least 3 files. Stop words and version or timestamp tokens are removed. Ties go to the most files, then the word nearest the file name, then alphabetical order;
   - else `<ROLE>-RESIDUE`.

   Proposed symbols look like `*Xy`. They are unique and never equal an existing symbol. `number` is always null.
4. **Families.** A `family:<n>` belongs to its catalogue or register block when one is named. Otherwise it belongs to the element holding most of its occurrences, with ties going to numbered elements and then the lower number. identity's unnumbered `familysha:<hex>` families are mapped the same way and never numbered.
5. **Group (column)** is the graph role (the 12 roles, in graph order):
   - numbered elements: by catalogue category (constants->docs-config, geodesy->geodesy, network/connections/solar->electrical, layers->storage, cartridges->render, interface/arrival->interaction, news->energy-data, proofs->test);
   - everything else: the dominant role of the member files;
   - elements with no files: the star family (physics->transform, vocabulary->docs-config).
6. **Period (row)** is the abstraction level: 1 constant, 2 data-contract, 3 function, 4 module, 5 engine, 6 cartridge-tool, 7 app-page.
   - Catalogue kind decides it for numbered elements: constant 1, layer/deeplink 2, auto/pack 4, engine 5, cartridge/tool 6, app 7.
   - Vedic candidates go in period 3.
   - Other candidates take the dominant graph kind: configuration/SQL/style sheet 2, modules/scripts/tests 4, CLI/workflow/shell 6, page 7.
7. **State.** SETTLED or UNSETTLED is copied from star-maker (else from the catalogue). All 12 UNSETTLED elements carry star-maker's `competing_values` with file counts. Example: `T` has 4 values, `At` has 3, the other 10 have 2 each.
8. **Valence** is the number of distinct other elements joined by at least one graph edge between member files. `bonds` lists the top 12. **Importance** is dependents + files + 10 x valence. It is used only to rank the list below.

## Chemical analogue (a playful lens, field `analogue`)

Every element gets one real element, H to Og: `{Z, symbol, name, rule, basis}`. The analogue never replaces the estate number or symbol. The rules run in order, and the first that matches wins. Within a rule, elements are sorted by the rule's metric and spread over the rule's pool by quantile, so smaller code gets a lighter real element. Several code elements can share one real element. All 118 real elements are used.

| order | rule | real elements | evidence rule | count |
|---|---|---|---|---|
| 1 | halogen | F Cl Br I At Ts | UNSETTLED (competing values in the code): one step short of a stable shell; metric = number of values | 12 |
| 2 | hydrogen | H | most tiny helpers (function occurrences of 5 lines or fewer): `block:x1247` "Fire", 1,433 tiny helpers | 1 |
| 3 | carbon-group | C Si Ge Sn Pb Fl | the 6 highest-valence hubs (residue clusters excluded); carbon = `block:Ss` sld-sandbox, valence 203 | 6 |
| 4 | noble | He Ne Ar Kr Xe Rn Og | valence 0 and no member reachable from an entry point (inert, isolated) | 276 |
| 5 | heavy-unstable | Ac..Lv (89-116, except Fl) | 50% or more of files under timestamp/release/archive/version folders, and lines per file above the median | 211 |
| 6 | alkali | Li..Fr | dominant role ingest | 67 |
| 6 | alkaline-earth | Be..Ra | storage or docs-config | 182 |
| 6 | transition-geodesy / -electrical / -energy | groups 3-5 / 6-9 / 10-12 | geodesy / electrical / energy-data | 38 / 50 / 100 |
| 6 | lanthanide-test / -automation | La..Gd / Tb..Lu | test / automation | 81 / 52 |
| 6 | boron-group | B..Tl | render or other | 254 |
| 6 | pnictogen | N..Bi | transform | 73 |
| 6 | chalcogen | O..Po | interaction | 52 |

## Counts

- Graph files: 5,418, all mapped. 1,278 via block, 475 via register, 377 via family, 3,288 to candidates.
- Elements: 1,455 in total.
  - 1,285 numbered: 47 star-maker, 197 more catalogue blocks, 569 stars register, 472 pack. 1,111 of them have graph files.
  - 170 candidates, none numbered: 25 Vedic, 133 name, 12 residue.
- Families mapped: 28,531 (24,708 `family:<n>` and 3,823 `familysha:`). 9,987 via catalogue/register, 18,544 via files.
- Periods: 1:12, 2:20, 3:25, 4:1,294, 5:19, 6:64, 7:21. Most numbered blocks are auto/pack (one file's functions), so period 4 dominates.

## The 20 most important elements (by importance)

| symbol | # | element | status | group / period | files | valence | analogue | first evidence key | keys |
|---|---|---|---|---|---|---|---|---|---|
| *Rr | - | RENDER-RESIDUE | candidate | render / 7 | 179 | 157 | Tl | globalgrid2050@9a12d0e2 historical_builds.html:1-358 | role:render, family:1462 |
| *Pl | - | PIPELINE | candidate | test / 4 | 265 | 76 | Sn | globalgrid2050@9a12d0e2 uk_renewables_pipeline/dashboard_v2_2026-08-22.html:1-29 | name:pipeline, family:9029 |
| Ss | 34 | sld-sandbox | numbered, SETTLED | render / 6 | 33 | 203 | C | ventus-grid-engine@ad566356 engine/v9-geodesy.js:1-141 | block:Ss, star-maker:cartridge:sld-sandbox |
| *Sol | - | SOLAR | candidate | render / 4 | 188 | 116 | Si | globalgrid2050@9a12d0e2 cartridges/202609052157-solar-scenario/scenario.mjs:1-2 | name:solar, family:1314 |
| *Aut | - | AUTOMATION-RESIDUE | candidate | automation / 6 | 109 | 117 | Lu | kuiper-belt@2b2d48da tools/ci_check.py:1-102 | role:automation, family:71099 |
| *Ao | - | AUTOMATION | candidate | test / 4 | 212 | 61 | Gd | globalgrid2050@9a12d0e2 automation/news/acquisition/research_queue.py:1-53 | name:automation, family:169469 |
| *Pro | - | PROOF | candidate | render / 4 | 141 | 81 | Ge | globalgrid2050@9a12d0e2 testcode/wafer-development-environment/202609192215-proof-s0004/index.html:1-63 | name:proof, family:67964 |
| Pn | 53 | Pipeline News app | numbered | energy-data / 7 | 129 | 37 | Lv | globalgrid2050@9a12d0e2 uk_renewables_pipeline/dashboard.html:1-820 | block:Pn, family:975 |
| Sp | 32 | streaming-parquet-bridge | numbered, SETTLED | render / 6 | 10 | 75 | Pb | gridatlas@f944f8dc atlas/index.html:1-124 | block:Sp, star-maker:cartridge:streaming-parquet-bridge |
| *Vr | - | VERIFY | candidate | automation / 6 | 82 | 64 | Fl | gridatlas@f944f8dc tools/scope/verify-compose.mjs:1-111 | name:verify, family:32797 |
| *Sd | - | SANDBOX | candidate | render / 4 | 34 | 39 | Tl | data-federation-map-for-globalgrid2050-all-repos@b759a7d2 dashboard/sandbox/spider_full_po_test.html:1-208 | name:sandbox, family:80085 |
| *Red | - | REPD | candidate | automation / 2 | 71 | 45 | Lu | globalgrid2050@9a12d0e2 repd_grid_atlasv8/index.html:1-267 | name:repd, family:70964 |
| St | 52 | Solar electrical topology (text engine) | numbered | electrical / 7 | 146 | 17 | Ir | solar-electrical-topology-analysis-engine-text-based@d3b4c497 v7-development/index.html:1-147 | block:St, family:76405 |
| Pr | 61 | Proofs and checks | numbered | test / 6 | 130 | 35 | Lv | data-gridatlas@8bf88da9 atman/202608291507-current-integrity.py:1-1017 | block:Pr, family:89 |
| *Tr | - | TEST-RESIDUE | candidate | test / 4 | 52 | 45 | Gd | globalgrid2050-homepage@65473d62 tests/test_cyber_resilience_entry.py:1-33 | role:test, family:762 |
| Dt | 47 | The MAP button (deep-link contract) | numbered, SETTLED | interaction / 2 | 41 | 39 | Po | globalgrid2050@9a12d0e2 testcode/wafer-development-environment/202609170020-estate/app.mjs:1-819 | block:Dt, star-maker:contract:deeplink |
| *Sv | - | SATNAV | candidate | render / 4 | 126 | 24 | Tl | compass@e200c888 upstream/tools/satnav/line/route-follower.mjs:1-21 | name:satnav, family:177819 |
| *Grd | - | GRID | candidate | render / 7 | 57 | 28 | Tl | globalgrid2050@9a12d0e2 kuiper-grid/index.html:1-83 | name:grid, family:80079 |
| *Ci | - | CANDIDATE | candidate | automation / 6 | 23 | 36 | Mc | pipelinenews@ce0a1a16 releases/202609010719-v8-fast-candidate.html:1-191 | name:candidate, family:178198 |
| *En | - | ENERGY | candidate | automation / 6 | 63 | 31 | Lu | globalgrid2050@9a12d0e2 cartridges/202609052143-open-energy/energy.css:1-12 | name:energy, family:1294 |

Commits are shortened here. periodic.json holds the full 40-character commits.

## Findings and limits

- Most of the estate (3,288 of 5,418 files) has no existing element. Only 25 Vedic word clusters reach 3 files, so most candidates are clustered by path name. Name clusters such as PIPELINE and SOLAR are broad, and they are proposals only.
- Residue clusters (`*-RESIDUE`) are grab-bags with high valence. They are kept out of the carbon-group ranking. They should not be read as cohesive elements.
- `Vg` (v9-geodesy.js) has no graph file of its own. The register lists `engine/v9-geodesy.js` under the `Ss`/`Si` cartridges, so that file maps to `Ss`. The constants (period 1) have no graph files. Their evidence keys point to star-maker `logic/*.json` and the catalogue.
- The register states for the stars-register and pack blocks are null (neither settled nor unsettled). Only the 47 star-maker elements and the catalogue carry states.
