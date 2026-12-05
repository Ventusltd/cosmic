# ELECTRON grid — 118 code experiments (ORBITAL-26, 2026-12-05)

Electron = the primary computation. `e<Z>.py` → `run(ctx, xp)` → `common.run_element(Z, ctx, xp)`.
Input: `/tmp/site8/explore-code/build_graph.json` (schema explore-build-graph-v1; cut 2026-12-05T15:19:52Z;
5418 files, 9618 edges). Element properties: `ctx["element"]` (FURNACE v1), falling back to
`furnace/elements118.json`, then to the IUPAC layout derived from Z (Lu, Lr in group 3; La–Yb, Ac–No f rows).
POSITRON compares on **`value` only** (a single number). Everything else (`detail`, `measures`,
`evidence`, `files`, `picture`) is for the card. `TOL = 1e-9` rtol/atol; floats are returned unrounded.

## The grid in one sentence
**Group picks the measured property (20 families: groups 1–18 plus the two f rows), period sets the
depth/scale/row selector `d`, block picks the edge kinds, Z is `k` (seed count, f-row index, layout
seed), valence is the number of files named and bonds drawn, and electronegativity picks the quantile
reported** — so a column is one experiment swept over scale, and a row is one scale over many experiments.

## Parameters (same rule for all 118)
| element property | parameter | use |
|---|---|---|
| group (1–18) / f row | family | which code property is measured (table below) |
| period (1–7) | `d` | hops, thresholds, which role / domain stage / language / status / folder depth |
| block s p d f | edge set | **s** = page loads: script-src, stylesheet, iframe, modulepreload, import-map · **p** = code imports: import, python-relative, sys-path, require, dynamic-import, url-import-meta · **d** = run/orchestration: workflow-run, script-call, worker · **f** = references: link, estate-url, fetch, comment-url |
| Z | `k` | group 3 seed count; f-row index `i` = Z−56 (La=1) or Z−88 (Ac=1); picture start angle |
| valence | `v` = clamp(valence, 1, 8) | top files named (evidence keys) and max bonds drawn in the picture |
| electronegativity (Pauling) | `q` = en/4 (null → 0.5) | `detail.q_cut` = sorted(score)[floor(q·(m−1))] of the family's score vector |

This mapping is ELECTRON's own; it intentionally differs from `ctx["block_kinds"]`. POSITRON must use this one.

## Shared definitions (the positron needs these exactly)
- **Edge set E(block)**: build_graph `edges[i] = [a, b, kind, flags]` means file a depends on / loads /
  runs / links file b. Keep edges whose kind is in the block's list, drop a == b, and take **unique
  (a, b) pairs**. out-degree(a), in-degree(b), total degree = out + in, all over unique pairs.
- **Ranking** ("top files"): score descending, then file id ascending.
- **Folder hierarchy** = `files[].folder_hierarchy` (first entry is the repo). depth = len − 1.
  Common prefix c(a, b) = number of leading equal entries; folder distance = len(a) + len(b) − 2c.
- Roles, domain stages, canonical statuses: the order of `roles`, `domain_stages`,
  `canonical_statuses` in build_graph.
- Shares are `hits / denominator` as float; empty denominator → 0.0.

## The 20 families (value = what is compared)
| family | elements | value |
|---|---|---|
| 1 fan-out | H Li Na K Rb Cs Fr | # files with out-degree ≥ d |
| 2 fan-in | Be Mg Ca Sr Ba Ra | # files with in-degree ≥ d |
| 3 forward reach | Sc Y Lu Lr | seeds = top min(Z, #files with out>0) by out-degree; # non-seed files reached within d hops along a→b |
| 4 impact | Ti Zr Hf Rf | hub = rank-(d−3) file by in-degree (period 4 → top hub); # files that reach the hub within d hops (reverse BFS), hub excluded |
| 5 weak components | V Nb Ta Db | # weakly connected components (undirected E, singletons included) of size ≥ d+1 |
| 6 short cycles | Cr Mo W Sg | # files that return to themselves along a→b in ≤ L = max(2, d−2) steps |
| 7 folder boundary crossing | Mn Tc Re Bh | share of E pairs with folder_hierarchy[:lv] different, lv = max(1, d−2) (level 1 = repo) |
| 8 folder distance | Fe Ru Os Hs | share of E pairs with folder distance ≤ d |
| 9 role cohesion | Co Rh Ir Mt | R = roles[d−1]; among E pairs with role(a)=R, share with role(b)=R |
| 10 domain stage crossing | Ni Pd Pt Ds | D = domain_stages[d−1]; # E pairs with domain(a)=D and domain(b)≠D |
| 11 duplication by role | Cu Ag Au Rg | R = roles[d−1]; share of role-R files with duplicate_of not null |
| 12 size inequality | Zn Cd Hg Cn | Gini of `lines` over files with total degree ≥ max(1, d−3); Gini = 2Σ i·x(i) / (m Σx) − (m+1)/m, x ascending, i = 1..m |
| 13 language crossing | B Al Ga In Tl Nh | L = language of rank d−2 by file count (desc, ties first seen in files order); among E pairs with lang(a)=L, share with lang(b)≠L |
| 14 definition density | C Si Ge Sn Pb Fl | median (numpy, mean of middle two) of len(defines)·100/max(lines,1) over files with lines ≥ 10·2^(d−1) and total degree > 0 |
| 15 purity of hubs | N P As Sb Bi Mc | among files with in-degree ≥ d, share with pure = true |
| 16 unreachable by depth | O S Se Te Po Lv | files with depth = d−2 (period 7: depth ≥ 5) and total degree > 0; share with reachable = false |
| 17 status pairing | F Cl Br I At Ts | period 2–6: S = canonical_statuses[(d−2) mod 5], share of E pairs with status(a)=status(b)=S; period 7: share with status(a)=status(b) |
| 18 isolation by role | He Ne Ar Kr Xe Rn Og | R = roles[d−1]; share of role-R files with total degree 0 |
| L signature width | La–Yb (i = 1..14) | t = (i+1)//2; L = JavaScript if i odd else Python; # files of language L whose widest signature has ≥ t parameters |
| A name vocabulary | Ac–No (i = 1..14) | word W = rank-i word by # files whose `name_words` contain it (words with a digit excluded; ties: first seen, files in id order, words sorted within a file); # files containing W |

Signature parameter count: text between the first `(` and the last `)`, stripped; empty → 0, else
1 + number of commas at bracket depth 0 (`([{<` open, `)]}>` close). A file with no signatures has width −1.

## Why neighbours are related
- Along a **column** the property is fixed and only `d` grows, so values form a curve (fan-out ≥1..7,
  reach at 1..7 hops, Gini at growing degree floors). Group 3–12 and 13–18 rows walk the 12 roles /
  8 domain stages / languages / statuses in the build_graph's order, so the same row means the same
  role across groups 9, 11 and 18 (cohesion, duplication, isolation of e.g. role 'render' in period 6).
- Along a **row** the edge set is mostly shared (all p-block elements use code imports; all d-block
  use run/orchestration edges), so groups 13–18 are six views of one import graph and groups 3–12 ten
  views of one orchestration graph. Groups 1–2 look at page loads; the f rows look at signatures and names.
- Groups 1↔2 (out vs in), 3↔4 (forward vs reverse reach), 5↔6 (weak components vs cycles), 7↔8
  (boundary crossing vs distance), 9↔11↔18 (role-selected) and 15↔16↔17 (file flags) are paired.

## Output of run(ctx, xp)
`{"value": number, "measures": str, "evidence": ["repo@commit path:1-<lines>", ...] (top v files),
"files", "detail" (incl. q_cut), "params", "element", "family", "picture"}`. Evidence keys use the
repo commit from build_graph `repos[]` and the whole-file line range (build_graph has no finer lines).
Picture: FURNACE v1 primitives, 100×100: top = bars of the family's distribution (log height, cyan =
bars selected by `d`), bottom = molecule of the v named files (first cyan) with up to v E-edges among them.

## Engineering
All measures are vectorised over files/edges with `xp` (numpy now; CuPy later): bincount, unique,
lexsort, boolean frontier BFS (`nxt[dst[frontier[src]]] = True`), batched BFS for cycles (chunks of
512 start files), min-label propagation with pointer jumping for components, cumprod for common
prefixes, sort-based scatter-max. Host-side Python only parses the JSON once (string fields:
signatures, folder prefixes, name words) and is cached per process. Deterministic, no randomness,
no network, no file writes, ctx arrays are not mutated. All 118 run in ~2.5 s on numpy.

## Findings visible in the grid (true for cut 2026-12-05T15:19:52Z)
- Every run/orchestration edge stays inside its repository (detail.repo_crossing = 0 for Mn..Bh),
  and every directed cycle in that graph is a 2-cycle: Cr, Mo, W, Sg all report the same 7 files.
- Code imports from HTML files always point to another language (In: 16 of 16 edges), from Python
  never (Al: 0 of 751), from JavaScript 34 of 1979 (B). Run edges: 4 reciprocal pairs over 7 files.
- 81% of geodesy files and 79% of render files take part in no page-load / code-import edge (He, Rn).

## All 118 cells (value at the cut above; regenerate with the tests)
| Z | sym | family | block | period | v | q | measure | value |
|---|---|---|---|---|---|---|---|---|
| 1 | H | 1 | s | 1 | 1 | 0.55 | files with out-degree >= 1 over page-load edges | 286 |
| 2 | He | 18 | s | 1 | 2 | 0.5 | share of role 'geodesy' files with no page-load edges | 0.810811 |
| 3 | Li | 1 | s | 2 | 1 | 0.245 | files with out-degree >= 2 over page-load edges | 214 |
| 4 | Be | 2 | s | 2 | 2 | 0.3925 | files with in-degree >= 2 over page-load edges | 126 |
| 5 | B | 13 | p | 2 | 3 | 0.51 | share of code-import edges from JavaScript files that point to another language | 0.017180 |
| 6 | C | 14 | p | 2 | 4 | 0.6375 | median definitions per 100 lines, files >= 20 lines with code-import edges | 5.172414 |
| 7 | N | 15 | p | 2 | 5 | 0.76 | share of pure (no side effect) files among files with in-degree >= 2 (code-import edges) | 0.551056 |
| 8 | O | 16 | p | 2 | 6 | 0.86 | share of unreachable files at folder depth 0 among files with code-import edges | 0.121212 |
| 9 | F | 17 | p | 2 | 7 | 0.995 | share of code-import edges whose endpoints have both 'production_core' | 0.392571 |
| 10 | Ne | 18 | p | 2 | 8 | 0.5 | share of role 'electrical' files with no code-import edges | 0.583732 |
| 11 | Na | 1 | s | 3 | 1 | 0.2325 | files with out-degree >= 3 over page-load edges | 137 |
| 12 | Mg | 2 | s | 3 | 2 | 0.3275 | files with in-degree >= 3 over page-load edges | 60 |
| 13 | Al | 13 | p | 3 | 3 | 0.4025 | share of code-import edges from Python files that point to another language | 0.000000 |
| 14 | Si | 14 | p | 3 | 4 | 0.475 | median definitions per 100 lines, files >= 40 lines with code-import edges | 5.146428 |
| 15 | P | 15 | p | 3 | 5 | 0.5475 | share of pure (no side effect) files among files with in-degree >= 3 (code-import edges) | 0.574830 |
| 16 | S | 16 | p | 3 | 6 | 0.645 | share of unreachable files at folder depth 1 among files with code-import edges | 0.167816 |
| 17 | Cl | 17 | p | 3 | 7 | 0.79 | share of code-import edges whose endpoints have both 'supporting_data' | 0.049527 |
| 18 | Ar | 18 | p | 3 | 8 | 0.5 | share of role 'energy-data' files with no code-import edges | 0.636986 |
| 19 | K | 1 | s | 4 | 1 | 0.205 | files with out-degree >= 4 over page-load edges | 117 |
| 20 | Ca | 2 | s | 4 | 2 | 0.25 | files with in-degree >= 4 over page-load edges | 46 |
| 21 | Sc | 3 | d | 4 | 3 | 0.34 | files reached within 4 hops from the top k=21 files by out-degree (run/orchestration edges) | 421 |
| 22 | Ti | 4 | d | 4 | 4 | 0.385 | files depending on the rank-1 in-degree hub within 4 hops (run/orchestration edges) | 13 |
| 23 | V | 5 | d | 4 | 5 | 0.4075 | weak components of size >= 5 (run/orchestration edges) | 53 |
| 24 | Cr | 6 | d | 4 | 6 | 0.415 | files on a directed cycle of length <= 2 (run/orchestration edges) | 7 |
| 25 | Mn | 7 | d | 4 | 7 | 0.3875 | share of run/orchestration edges crossing a boundary in the first 2 folder levels (level 1 = repo) | 0.810447 |
| 26 | Fe | 8 | d | 4 | 8 | 0.4575 | share of run/orchestration edges whose endpoints are <= 4 folder steps apart | 0.839526 |
| 27 | Co | 9 | d | 4 | 8 | 0.47 | share of run/orchestration edges from role 'ingest' files that stay inside the role | 0.266667 |
| 28 | Ni | 10 | d | 4 | 8 | 0.4775 | run/orchestration edges leaving domain stage 'hv_procurement' for another domain stage | 9 |
| 29 | Cu | 11 | d | 4 | 8 | 0.475 | share of role 'ingest' files marked duplicate_of another file | 0.075802 |
| 30 | Zn | 12 | d | 4 | 8 | 0.4125 | Gini of line counts over files with total degree >= 1 (run/orchestration edges) | 0.503025 |
| 31 | Ga | 13 | p | 4 | 3 | 0.4525 | share of code-import edges from YAML files that point to another language | 0.000000 |
| 32 | Ge | 14 | p | 4 | 4 | 0.5025 | median definitions per 100 lines, files >= 80 lines with code-import edges | 4.870143 |
| 33 | As | 15 | p | 4 | 5 | 0.545 | share of pure (no side effect) files among files with in-degree >= 4 (code-import edges) | 0.579545 |
| 34 | Se | 16 | p | 4 | 6 | 0.6375 | share of unreachable files at folder depth 2 among files with code-import edges | 0.275093 |
| 35 | Br | 17 | p | 4 | 7 | 0.74 | share of code-import edges whose endpoints have both 'duplicate_candidate' | 0.057174 |
| 36 | Kr | 18 | p | 4 | 8 | 0.75 | share of role 'ingest' files with no code-import edges | 0.440233 |
| 37 | Rb | 1 | s | 5 | 1 | 0.205 | files with out-degree >= 5 over page-load edges | 83 |
| 38 | Sr | 2 | s | 5 | 2 | 0.2375 | files with in-degree >= 5 over page-load edges | 40 |
| 39 | Y | 3 | d | 5 | 3 | 0.305 | files reached within 5 hops from the top k=39 files by out-degree (run/orchestration edges) | 526 |
| 40 | Zr | 4 | d | 5 | 4 | 0.3325 | files depending on the rank-2 in-degree hub within 5 hops (run/orchestration edges) | 14 |
| 41 | Nb | 5 | d | 5 | 5 | 0.4 | weak components of size >= 6 (run/orchestration edges) | 43 |
| 42 | Mo | 6 | d | 5 | 6 | 0.54 | files on a directed cycle of length <= 3 (run/orchestration edges) | 7 |
| 43 | Tc | 7 | d | 5 | 7 | 0.475 | share of run/orchestration edges crossing a boundary in the first 3 folder levels (level 1 = repo) | 0.857297 |
| 44 | Ru | 8 | d | 5 | 8 | 0.55 | share of run/orchestration edges whose endpoints are <= 5 folder steps apart | 0.985460 |
| 45 | Rh | 9 | d | 5 | 8 | 0.57 | share of run/orchestration edges from role 'transform' files that stay inside the role | 0.000000 |
| 46 | Pd | 10 | d | 5 | 8 | 0.55 | run/orchestration edges leaving domain stage 'field_execution' for another domain stage | 92 |
| 47 | Ag | 11 | d | 5 | 8 | 0.4825 | share of role 'transform' files marked duplicate_of another file | 0.148064 |
| 48 | Cd | 12 | d | 5 | 8 | 0.4225 | Gini of line counts over files with total degree >= 2 (run/orchestration edges) | 0.534399 |
| 49 | In | 13 | p | 5 | 3 | 0.445 | share of code-import edges from HTML files that point to another language | 1.000000 |
| 50 | Sn | 14 | p | 5 | 4 | 0.49 | median definitions per 100 lines, files >= 160 lines with code-import edges | 4.761905 |
| 51 | Sb | 15 | p | 5 | 5 | 0.5125 | share of pure (no side effect) files among files with in-degree >= 5 (code-import edges) | 0.534483 |
| 52 | Te | 16 | p | 5 | 6 | 0.525 | share of unreachable files at folder depth 3 among files with code-import edges | 0.407989 |
| 53 | I | 17 | p | 5 | 7 | 0.665 | share of code-import edges whose endpoints have both 'unreached_review' | 0.159141 |
| 54 | Xe | 18 | p | 5 | 8 | 0.65 | share of role 'transform' files with no code-import edges | 0.134396 |
| 55 | Cs | 1 | s | 6 | 1 | 0.1975 | files with out-degree >= 6 over page-load edges | 67 |
| 56 | Ba | 2 | s | 6 | 2 | 0.2225 | files with in-degree >= 6 over page-load edges | 36 |
| 57 | La | L | f | 6 | 3 | 0.275 | JavaScript files whose widest signature has >= 1 parameters | 2192 |
| 58 | Ce | L | f | 6 | 3 | 0.28 | Python files whose widest signature has >= 1 parameters | 1166 |
| 59 | Pr | L | f | 6 | 3 | 0.2825 | JavaScript files whose widest signature has >= 2 parameters | 1753 |
| 60 | Nd | L | f | 6 | 3 | 0.285 | Python files whose widest signature has >= 2 parameters | 931 |
| 61 | Pm | L | f | 6 | 3 | 0.2825 | JavaScript files whose widest signature has >= 3 parameters | 1272 |
| 62 | Sm | L | f | 6 | 3 | 0.2925 | Python files whose widest signature has >= 3 parameters | 677 |
| 63 | Eu | L | f | 6 | 3 | 0.3 | JavaScript files whose widest signature has >= 4 parameters | 682 |
| 64 | Gd | L | f | 6 | 3 | 0.3 | Python files whose widest signature has >= 4 parameters | 429 |
| 65 | Tb | L | f | 6 | 3 | 0.3 | JavaScript files whose widest signature has >= 5 parameters | 338 |
| 66 | Dy | L | f | 6 | 3 | 0.305 | Python files whose widest signature has >= 5 parameters | 245 |
| 67 | Ho | L | f | 6 | 3 | 0.3075 | JavaScript files whose widest signature has >= 6 parameters | 166 |
| 68 | Er | L | f | 6 | 3 | 0.31 | Python files whose widest signature has >= 6 parameters | 160 |
| 69 | Tm | L | f | 6 | 3 | 0.3125 | JavaScript files whose widest signature has >= 7 parameters | 80 |
| 70 | Yb | L | f | 6 | 3 | 0.275 | Python files whose widest signature has >= 7 parameters | 89 |
| 71 | Lu | 3 | d | 6 | 3 | 0.3175 | files reached within 6 hops from the top k=71 files by out-degree (run/orchestration edges) | 644 |
| 72 | Hf | 4 | d | 6 | 4 | 0.325 | files depending on the rank-3 in-degree hub within 6 hops (run/orchestration edges) | 10 |
| 73 | Ta | 5 | d | 6 | 5 | 0.375 | weak components of size >= 7 (run/orchestration edges) | 37 |
| 74 | W | 6 | d | 6 | 6 | 0.59 | files on a directed cycle of length <= 4 (run/orchestration edges) | 7 |
| 75 | Re | 7 | d | 6 | 7 | 0.475 | share of run/orchestration edges crossing a boundary in the first 4 folder levels (level 1 = repo) | 0.864836 |
| 76 | Os | 8 | d | 6 | 8 | 0.55 | share of run/orchestration edges whose endpoints are <= 6 folder steps apart | 0.999461 |
| 77 | Ir | 9 | d | 6 | 8 | 0.55 | share of run/orchestration edges from role 'render' files that stay inside the role | 0.054054 |
| 78 | Pt | 10 | d | 6 | 8 | 0.57 | run/orchestration edges leaving domain stage 'agent_infra' for another domain stage | 15 |
| 79 | Au | 11 | d | 6 | 8 | 0.635 | share of role 'render' files marked duplicate_of another file | 0.050139 |
| 80 | Hg | 12 | d | 6 | 8 | 0.5 | Gini of line counts over files with total degree >= 3 (run/orchestration edges) | 0.502581 |
| 81 | Tl | 13 | p | 6 | 3 | 0.405 | share of code-import edges from CSS files that point to another language | 0.000000 |
| 82 | Pb | 14 | p | 6 | 4 | 0.4675 | median definitions per 100 lines, files >= 320 lines with code-import edges | 4.373487 |
| 83 | Bi | 15 | p | 6 | 5 | 0.505 | share of pure (no side effect) files among files with in-degree >= 6 (code-import edges) | 0.524390 |
| 84 | Po | 16 | p | 6 | 6 | 0.5 | share of unreachable files at folder depth 4 among files with code-import edges | 0.558140 |
| 85 | At | 17 | p | 6 | 7 | 0.55 | share of code-import edges whose endpoints have both 'unknown' | 0.086307 |
| 86 | Rn | 18 | p | 6 | 8 | 0.55 | share of role 'render' files with no code-import edges | 0.791086 |
| 87 | Fr | 1 | s | 7 | 1 | 0.175 | files with out-degree >= 7 over page-load edges | 57 |
| 88 | Ra | 2 | s | 7 | 2 | 0.225 | files with in-degree >= 7 over page-load edges | 33 |
| 89 | Ac | A | f | 7 | 3 | 0.275 | files whose name words include the rank-1 word 'tools' | 778 |
| 90 | Th | A | f | 7 | 3 | 0.325 | files whose name words include the rank-2 word 'github' | 605 |
| 91 | Pa | A | f | 7 | 3 | 0.375 | files whose name words include the rank-3 word 'workflows' | 570 |
| 92 | U | A | f | 7 | 3 | 0.345 | files whose name words include the rank-4 word 'scripts' | 570 |
| 93 | Np | A | f | 7 | 3 | 0.34 | files whose name words include the rank-5 word 'solar' | 496 |
| 94 | Pu | A | f | 7 | 3 | 0.32 | files whose name words include the rank-6 word 'test' | 489 |
| 95 | Am | A | f | 7 | 3 | 0.2825 | files whose name words include the rank-7 word 'tests' | 475 |
| 96 | Cm | A | f | 7 | 3 | 0.32 | files whose name words include the rank-8 word 'pipeline' | 445 |
| 97 | Bk | A | f | 7 | 3 | 0.325 | files whose name words include the rank-9 word 'uk' | 431 |
| 98 | Cf | A | f | 7 | 3 | 0.325 | files whose name words include the rank-10 word 'testcode' | 379 |
| 99 | Es | A | f | 7 | 3 | 0.325 | files whose name words include the rank-11 word 'index' | 356 |
| 100 | Fm | A | f | 7 | 3 | 0.325 | files whose name words include the rank-12 word 'automation' | 317 |
| 101 | Md | A | f | 7 | 3 | 0.325 | files whose name words include the rank-13 word 'renewables' | 302 |
| 102 | No | A | f | 7 | 3 | 0.325 | files whose name words include the rank-14 word 'site' | 288 |
| 103 | Lr | 3 | d | 7 | 3 | 0.325 | files reached within 7 hops from the top k=103 files by out-degree (run/orchestration edges) | 708 |
| 104 | Rf | 4 | d | 7 | 4 | 0.5 | files depending on the rank-4 in-degree hub within 7 hops (run/orchestration edges) | 9 |
| 105 | Db | 5 | d | 7 | 5 | 0.5 | weak components of size >= 8 (run/orchestration edges) | 34 |
| 106 | Sg | 6 | d | 7 | 6 | 0.5 | files on a directed cycle of length <= 5 (run/orchestration edges) | 7 |
| 107 | Bh | 7 | d | 7 | 7 | 0.5 | share of run/orchestration edges crossing a boundary in the first 5 folder levels (level 1 = repo) | 0.865913 |
| 108 | Hs | 8 | d | 7 | 8 | 0.5 | share of run/orchestration edges whose endpoints are <= 7 folder steps apart | 1.000000 |
| 109 | Mt | 9 | d | 7 | 8 | 0.5 | share of run/orchestration edges from role 'interaction' files that stay inside the role | 0.000000 |
| 110 | Ds | 10 | d | 7 | 8 | 0.5 | run/orchestration edges leaving domain stage 'experimental' for another domain stage | 43 |
| 111 | Rg | 11 | d | 7 | 8 | 0.5 | share of role 'interaction' files marked duplicate_of another file | 0.074766 |
| 112 | Cn | 12 | d | 7 | 8 | 0.5 | Gini of line counts over files with total degree >= 4 (run/orchestration edges) | 0.504641 |
| 113 | Nh | 13 | p | 7 | 3 | 0.5 | share of code-import edges from Shell files that point to another language | 0.000000 |
| 114 | Fl | 14 | p | 7 | 4 | 0.5 | median definitions per 100 lines, files >= 640 lines with code-import edges | 2.831555 |
| 115 | Mc | 15 | p | 7 | 5 | 0.5 | share of pure (no side effect) files among files with in-degree >= 7 (code-import edges) | 0.551724 |
| 116 | Lv | 16 | p | 7 | 6 | 0.5 | share of unreachable files at folder depth >=5 among files with code-import edges | 0.311688 |
| 117 | Ts | 17 | p | 7 | 7 | 0.5 | share of code-import edges whose endpoints have any equal canonical status | 0.744720 |
| 118 | Og | 18 | p | 7 | 8 | 0.5 | share of role 'interaction' files with no code-import edges | 0.654206 |
