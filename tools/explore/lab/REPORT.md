# Explore Code intelligence lab: report

Generated 2026-12-05T16:58:36+00:00 by `tools/explore/lab/run.py` (explore-lab-v1). Input: `build_graph.json` cut `2026-12-05T16:56:55+00:00`, sha256 `c689b18cb1bda0b786a129a3b32d77e41a9a90c7d98d592c0220e2e625dbab74`, 5418 files, 9159 resolved edges (comment-url excluded), build rules `explore-agent-rules-v1`.

The first law applies: every file named here carries its key `repo@commit:path` (commit = the clone the cut read) and its file id in this cut; `keys.json` maps every id. Every number is recomputed by `run.py`; each experiment ran twice and its overlay digest compared (determinism). Anything inferred, not measured, is labelled CANDIDATE. Verdicts come from the fixed thresholds in `run.py: verdict()`, not from judgement.

## Summary

| experiment | verdict | key metric | runtime | deterministic |
|---|---|---|---|---|
| communities | **adds intelligence** | Louvain Q 0.846 vs repo partition 0.460 (gain 0.385) | 0.3 s | yes |
| importance | **marginal** | top-50 PageRank: 44% production_core (base 46%, lift 0.96), 92% reachable, 78% entry | 0.1 s | yes |
| wafer | **adds intelligence** | mean displacement of unchanged files (share of diameter): rank_spiral 0.3200, registry_spiral 0.0000, hash_key 0.0000, wafer_dies 0.0000, shelf 0.0631, force 0.0497 | 36.8 s | yes |
| semantic | **adds intelligence** | silhouette 0.237 vs -0.033 permuted | 2.3 s | yes |
| drift | **adds intelligence** | 185 families (86 cross-repo, 599 files) | 0.1 s | yes |
| links | **marginal** | best scorer common_neighbours: precision@100 0.12, @909 0.013, AUC 0.715 (chance precision 6.2e-05, lift 1935x) | 1.6 s | yes |
| pipeline | **no** | accuracy 0.334 vs majority baseline 0.636 (output), NMI 0.032 | 0.0 s | yes |

## Recommendations: what to integrate into build.py / visualise.py next

1. **Kuiper wafer view (law, not layout).** Add `wafer` as a third view in visualise.py, computed in the browser from
   each file's key with `r = sqrt(u), theta = 2 pi frac(u x 2654435769 / 2^32)` inside a die per repository
   (die on a hex spiral by permanent repo number). Store only a permanent repo number in build_graph.json
   (`repos[].number`, assigned once, appended, never renumbered: Modular Star) and nothing per file: the
   position is a pure function of `repo/path`. Only the key-derived laws (hash key, registry, dies) kept every
   unchanged file exactly in place when 5% of the estate changed (force moved them 0.050 of the diameter,
   sorted packing 0.063, rank spiral 0.320), and of those only the dies keep locality (edge length 0.28 of a
   random pair vs 0.98 for a plain hash spiral).
2. **`community` field + colour mode.** Add per-file `community` (Louvain id, numbered by size) and top-level
   `communities: [[id, label, size, hub_file]]` to build_graph.json and a `community` colour mode in the
   visualiser; label from the three most over-represented name words. Louvain modularity is far above the
   repo partition (see communities below) and several large communities span many repositories (e.g. a
   "homepage versions atlas" working set across 17 repos), which neither repo nor topic colouring shows.
3. **Drift and safe-review layer.** Add `near_copies: [file ids]` and `canonical_copy` (fixed order: core repo >
   reachable > dependents > newest timestamp) from Vedic struct-hash Jaccard, and a "drift edges" toggle plus a
   "safe review" filter (unreached files with a reachable near-copy) to the visualiser. These are the
   lowest-risk review CANDIDATES and the build's own `duplicate_of` misses most of them.
4. Also worth it: node size by PageRank (`rank` 0..1000, log-scaled) as a size toggle; CANDIDATE journey links
   drawn dashed in journey pages only, never in `imports`. Not worth integrating now: the structural stage
   (below the rule stage and the majority baseline) and the 2D SVD semantic map as a primary view (clusters are
   useful as a colour, the map itself is a blob).

## communities: adds intelligence

- Hypothesis: Communities found from resolved references alone recover structure that repositories and topics do not already give (cross-repository working sets), with modularity well above the repo partition.
- Algorithm: Undirected graph of resolved edges (comment-url excluded). Louvain: local moving by modularity gain in a seeded order, then aggregation, repeated until no gain. Label propagation: each node takes the most frequent neighbour label. Isolated files get no community (-1). Agreement with topic, repo and role by NMI and ARI over files with at least one edge. Names: the three name words most over-represented in the community (tf x idf).
- Rules: `lab-communities-v1 (louvain resolution 1.0, seeded node order 20261205; label propagation async, ties -> smallest label, 60 sweeps max)`
- Overlay: `/tmp/lab-out/communities.json` (54011 bytes, sha256 `4f2c763998d5c2af`), metrics `/tmp/lab-out/communities.metrics.json`
- Runtime 0.35 s; deterministic: True
- Verdict basis: Louvain Q 0.846 vs repo partition 0.460 (gain 0.385); 7 cross-repo communities >= 8 files; NMI vs repo 0.57, topic 0.39

Findings (keys carried):

- community 0 "pipeline renewables plugins": 259 files across 6 repos (top globalgrid2050 74%), hub file 1069 globalgrid2050@9a12d0e24526:repd_grid_atlasv8/index.html
- community 3 "testcode iterations line": 233 files across 9 repos (top globalgrid2050 39%), hub file 3531 stars@d77e46859507:index.html
- community 4 "iterations wafer environment": 216 files across 3 repos (top globalgrid2050 52%), hub file 5060 globalgrid2050@9a12d0e24526:homepage-before-four-nests-20260925.html
- community 7 "homepage versions atlas": 165 files across 17 repos (top globalgrid2050 48%), hub file 1137 gridatlas@f944f8dcbc09:atlas/index.html
- community 10 "substation finder atlas": 110 files across 8 repos (top ventus-grid-engine 44%), hub file 4959 ventus-grid-engine@ad566356a44e:genome/build-graph.mjs

<details><summary>metrics</summary>

```json
{
 "files_with_edges": 4086,
 "isolated_files": 1332,
 "undirected_edges": 9095,
 "modularity": {
  "louvain": 0.8457,
  "label_propagation": 0.7455,
  "repo_partition": 0.4604,
  "topic_partition": 0.3708
 },
 "agreement": {
  "louvain": {
   "topic": {
    "nmi": 0.3946,
    "ari": 0.1393
   },
   "repo": {
    "nmi": 0.5705,
    "ari": 0.0895
   },
   "role": {
    "nmi": 0.2396,
    "ari": 0.0638
   }
  },
  "label_propagation": {
   "topic": {
    "nmi": 0.3771,
    "ari": 0.0395
   },
   "repo": {
    "nmi": 0.5145,
    "ari": 0.0276
   },
   "role": {
    "nmi": 0.2992,
    "ari": 0.034
   }
  },
  "louvain_vs_label_propagation": {
   "nmi": 0.8252,
   "ari": 0.3501
  }
 },
 "louvain_communities": 356,
 "label_propagation_communities": 759,
 "size_distribution": {
  "largest": [
   259,
   250,
   243,
   233,
   216,
   212,
   167,
   165,
   121,
   119
  ],
  "median": 2,
  "singletons_or_pairs": 208,
  "share_in_top10": 0.4858
 },
 "cross_repo_communities_ge8_files": 7,
 "cross_repo_communities_any": 11
}
```
</details>

## importance: marginal

- Hypothesis: Link-analysis ranks pick out the estate's load-bearing files better than counting dependents, and surface important files outside CORE_REPOS that a reader would otherwise miss.
- Algorithm: Directed graph importer -> imported (comment-url excluded). PageRank flows importance to what is used ("used by important things"); reverse PageRank on the reversed graph ranks files that depend on many (orchestrators, pages). Betweenness: Brandes from 400 seeded sources, scaled n/400 (an estimate). k-core: peeling on the undirected graph. Overlay sizes are log-scaled ranks quantised 0..1000.
- Rules: `lab-importance-v1 (pagerank d=0.85 over all resolved edges and over load edges only (no link/estate-url) tol 1e-10, dangling uniform; betweenness Brandes on 400 seeded sources; k-core undirected)`
- Overlay: `/tmp/lab-out/importance.json` (88290 bytes, sha256 `aa8e1ab71bcbf413`), metrics `/tmp/lab-out/importance.metrics.json`
- Runtime 0.06 s; deterministic: True
- Verdict basis: top-50 PageRank: 44% production_core (base 46%, lift 0.96), 92% reachable, 78% entry; Jaccard with in-degree top-50 0.14; 24 of 50 outside CORE_REPOS

Findings (keys carried):

- high PageRank outside CORE_REPOS (x mean, in-degree 28): file 3559 stars@d77e46859507:table.html
- high PageRank outside CORE_REPOS (x mean, in-degree 4): file 3558 stars@d77e46859507:start.html
- high PageRank outside CORE_REPOS (x mean, in-degree 37): file 3531 stars@d77e46859507:index.html
- high PageRank outside CORE_REPOS (x mean, in-degree 45): file 3162 galaxies-wafers@fff6fc6ad4f9:lib.mjs
- high PageRank outside CORE_REPOS (x mean, in-degree 15): file 4992 code-generator@857ea8124484:index.html
- bridge (betweenness 5769) outside core: file 2967 registry_of_all_content_in_repos_and_dependencies@27f6cdd62c34:index.html
- bridge (betweenness 2821) outside core: file 3859 spiders@d1e0451b3b83:index.html
- bridge (betweenness 1917) outside core: file 3876 spiders@d1e0451b3b83:species/seer-spider/estate-menu/estate-menu.js

<details><summary>metrics</summary>

```json
{
 "top50_profile": {
  "pagerank": {
   "entry": 0.78,
   "reachable": 0.92,
   "core_repo": 0.52,
   "production_core": 0.44
  },
  "pagerank_load_only": {
   "entry": 0.48,
   "reachable": 0.9,
   "core_repo": 0.68,
   "production_core": 0.58
  },
  "reverse_pagerank": {
   "entry": 0.74,
   "reachable": 0.82,
   "core_repo": 0.74,
   "production_core": 0.58
  },
  "betweenness": {
   "entry": 0.98,
   "reachable": 1.0,
   "core_repo": 0.7,
   "production_core": 0.7
  },
  "in_degree": {
   "entry": 0.92,
   "reachable": 1.0,
   "core_repo": 0.82,
   "production_core": 0.82
  },
  "kcore": {
   "entry": 1.0,
   "reachable": 1.0,
   "core_repo": 0.96,
   "production_core": 0.96
  }
 },
 "base_rates": {
  "entry": 0.5945,
  "reachable": 0.6925,
  "core_repo": 0.6724,
  "production_core": 0.4575
 },
 "top50_overlap_jaccard": {
  "pagerank_vs_in_degree": 0.1364,
  "pagerank_load_only_vs_in_degree": 0.0638,
  "pagerank_vs_betweenness": 0.1765,
  "reverse_pagerank_vs_pagerank": 0.0204
 },
 "spearman_pagerank_in_degree_over_linked": 0.4534,
 "max_core": 29,
 "betweenness_sources": 400,
 "pagerank_top50_outside_core_repos": 24,
 "surprising_pagerank_outside_core": [
  [
   3559,
   "stars@d77e46859507:table.html",
   45.62,
   28
  ],
  [
   3558,
   "stars@d77e46859507:start.html",
   35.06,
   4
  ],
  [
   3531,
   "stars@d77e46859507:index.html",
   32.7,
   37
  ],
  [
   3162,
   "galaxies-wafers@fff6fc6ad4f9:lib.mjs",
   28.11,
   45
  ],
  [
   4992,
   "code-generator@857ea8124484:index.html",
   26.94,
   15
  ],
  [
   3530,
   "stars@d77e46859507:code.html",
   26.61,
   10
  ],
  [
   781,
   "code-generator@857ea8124484:apps/substation-finder/Si/ventus-corev8engine.js",
   18.18,
   3
  ],
  [
   978,
   "data-federation-map-for-globalgrid2050-all-repos@b759a7d2b5ec:live_sandbox/federation_control_ledger/index.html",
   15.99,
   12
  ],
  [
   5297,
   "lightning@2882145e28a0:collect.py",
   13.98,
   25
  ],
  [
   840,
   "faraday@e439b450f37a:index.html",
   13.21,
   51
  ]
 ],
 "betweenness_bridges_outside_core": [
  [
   2967,
   "registry_of_all_content_in_repos_and_dependencies@27f6cdd62c34:index.html",
   5769.3
  ],
  [
   3859,
   "spiders@d1e0451b3b83:index.html",
   2820.7
  ],
  [
   3876,
   "spiders@d1e0451b3b83:species/seer-spider/estate-menu/estate-menu.js",
   1917.0
  ],
  [
   3530,
   "stars@d77e46859507:code.html",
   1881.9
  ],
  [
   3559,
   "stars@d77e46859507:table.html",
   1778.9
  ]
 ]
}
```
</details>

## wafer: adds intelligence

- Hypothesis: A layout computed from a permanent key (Kuiper's law) keeps every unchanged file exactly where it was when the estate changes, while sorted packing and force layouts move most files; a die per repository keeps that stability and adds locality.
- Algorithm: Six laws key -> (x, y). rank_spiral: ordinal = rank of (repo, path) in the current snapshot. registry_spiral: ordinal assigned once, new files appended (Modular Star: never renumbered). hash_key: the key is the file's own 32-bit hash, no registry needed. wafer_dies: repo die at a hex-spiral cell given by its permanent repo number; inside the die the hash-key law. shelf: repos in sorted rows, files row-major by path (like a packed map). force: Fruchterman-Reingold from a hash-seeded start, snapshot B aligned to A by Procrustes (generous to it). Metric: mean displacement of files in both snapshots, as a share of the snapshot-A diameter.
- Rules: `lab-wafer-v1 (law r = sqrt(key), theta = 2 pi frac(key x 2654435769 / 2^32); hash key = first 32 bits of sha256("repo/path"); dies on a hex spiral by permanent repo number, die capacity 2^ceil(log2 files); snapshot B = drop 5% + add 5% seeded 20261205; force = Fruchterman-Reingold 60 iterations, Procrustes-aligned)`
- Overlay: `/tmp/lab-out/wafer.json` (309204 bytes, sha256 `267e48810f78ace0`), metrics `/tmp/lab-out/wafer.metrics.json`
- Runtime 36.75 s; deterministic: True
- Verdict basis: mean displacement of unchanged files (share of diameter): rank_spiral 0.3200, registry_spiral 0.0000, hash_key 0.0000, wafer_dies 0.0000, shelf 0.0631, force 0.0497; edge/random length: rank_spiral 0.96, registry_spiral 0.96, hash_key 0.98, wafer_dies 0.28, shelf 0.43, force 0.04

Findings (keys carried):

- rank_spiral: mean displacement 0.3200 of diameter, 97.8% of unchanged files moved >1%, edge/random length 0.962
- registry_spiral: mean displacement 0.0000 of diameter, 0.0% of unchanged files moved >1%, edge/random length 0.962
- hash_key: mean displacement 0.0000 of diameter, 0.0% of unchanged files moved >1%, edge/random length 0.978
- wafer_dies: mean displacement 0.0000 of diameter, 0.0% of unchanged files moved >1%, edge/random length 0.284
- shelf: mean displacement 0.0631 of diameter, 80.0% of unchanged files moved >1%, edge/random length 0.428
- force: mean displacement 0.0497 of diameter, 86.1% of unchanged files moved >1%, edge/random length 0.035

<details><summary>metrics</summary>

```json
{
 "files_A": 5418,
 "files_B": 5418,
 "unchanged": 5148,
 "layouts": {
  "rank_spiral": {
   "mean_displacement": 0.32,
   "p95_displacement": 0.635,
   "share_moved_over_1pct": 0.9777,
   "edge_length_vs_random_pair": 0.9624
  },
  "registry_spiral": {
   "mean_displacement": 0.0,
   "p95_displacement": 0.0,
   "share_moved_over_1pct": 0.0,
   "edge_length_vs_random_pair": 0.9624
  },
  "hash_key": {
   "mean_displacement": 0.0,
   "p95_displacement": 0.0,
   "share_moved_over_1pct": 0.0,
   "edge_length_vs_random_pair": 0.9776
  },
  "wafer_dies": {
   "mean_displacement": 0.0,
   "p95_displacement": 0.0,
   "share_moved_over_1pct": 0.0,
   "edge_length_vs_random_pair": 0.2845
  },
  "shelf": {
   "mean_displacement": 0.0631,
   "p95_displacement": 0.2045,
   "share_moved_over_1pct": 0.7997,
   "edge_length_vs_random_pair": 0.4282
  },
  "force": {
   "mean_displacement": 0.0497,
   "p95_displacement": 0.2172,
   "share_moved_over_1pct": 0.8613,
   "edge_length_vs_random_pair": 0.0353
  }
 }
}
```
</details>

## semantic: adds intelligence

- Hypothesis: The words a file defines and is named with place it in a meaning space whose clusters are coherent (silhouette well above 0) and cut across repositories, giving a map by purpose that paths do not.
- Algorithm: Words per file: name words, defined names and signatures (camelCase/snake split), identifiers from words.parquet, normalised by a small glossary (lon/lng -> longitude, ...). TF-IDF (1 + log tf) x idf, rows L2-normalised; randomized truncated SVD to 40 dimensions; spherical k-means (k=16) on the normalised reduced vectors; 2D: raw SVD components 2 and 3 (x, y) and a cluster-island map (mx, my: centroid anchors by classical MDS, files pulled to the anchors they resemble). Clusters named by their top centroid words. Agreement by NMI against role, topic, repo, and against a label permutation (chance).
- Rules: `lab-semantic-v1 (tf-idf sublinear, df >= 3 and <= 25%, vocab <= 4000; randomized SVD k=40, 3 power iterations, seed 20261205; spherical k-means k=16, k-means++; silhouette cosine on 2000 sampled files)`
- Overlay: `/tmp/lab-out/semantic.json` (179861 bytes, sha256 `1b7a0827427dcd2e`), metrics `/tmp/lab-out/semantic.metrics.json`
- Runtime 2.27 s; deterministic: True
- Verdict basis: silhouette 0.237 vs -0.033 permuted; NMI role 0.24 (chance 0.01), topic 0.25, repo 0.23; 16 clusters span >= 5 repos

Findings (keys carried):

- semantic cluster 9 "github workflows repair grid": 515 files in 52 repos (top globalgrid2050)
- semantic cluster 2 "source class reference validate": 519 files in 47 repos (top solar-electrical-topology-analysis-engine-text-based)
- semantic cluster 15 "read sha path write": 574 files in 46 repos (top globalgrid2050)
- semantic cluster 5 "draw render open distance": 582 files in 43 repos (top gridatlas)
- semantic cluster 0 "load project projects render": 448 files in 39 repos (top globalgrid2050)

<details><summary>metrics</summary>

```json
{
 "files_with_words": 5401,
 "vocabulary": 3346,
 "k": 16,
 "svd_dims": 40,
 "explained_variance_40d": 0.2135,
 "explained_variance_2d_map": 0.0287,
 "silhouette_cosine": 0.237,
 "silhouette_permuted_labels": -0.0327,
 "agreement": {
  "role": {
   "nmi": 0.2351,
   "chance_nmi": 0.0067
  },
  "topic": {
   "nmi": 0.2509,
   "chance_nmi": 0.0052
  },
  "repo": {
   "nmi": 0.2315,
   "chance_nmi": 0.0353
  }
 },
 "clusters_spanning_ge5_repos": 16,
 "cluster_sizes": [
  582,
  574,
  519,
  515,
  491,
  448,
  306,
  291,
  286,
  271,
  228,
  210,
  202,
  172,
  170,
  136
 ]
}
```
</details>

## drift: adds intelligence

- Hypothesis: Structural fingerprints find families of near-identical files across repositories that blob identity misses, and most unreached files in such families have a reachable copy, which makes them the safest review candidates.
- Algorithm: Vedic units.parquet (one row per function/class: struct_hash = token stream with identifiers, numbers and strings abstracted) joined to Explore Code files by repo + path. Each file becomes the set of its struct hashes; an inverted index counts shared hashes per file pair; pairs above the threshold are joined by union-find into families. In each family one canonical copy is chosen by a fixed order; every other member gets a drift edge to it. All families are CANDIDATES for review, never deletions.
- Rules: `lab-drift-v1 (units with >= 20 tokens; struct_hash in > 30 files dropped as boilerplate; near-copy = Jaccard of struct_hash sets >= 0.5 with >= 3 shared units; family = connected component; canonical = core repo > reachable > most dependents > newest path timestamp > lowest id)`
- Overlay: `/tmp/lab-out/drift.json` (43083 bytes, sha256 `5cb294d1bba0ccf6`), metrics `/tmp/lab-out/drift.metrics.json`
- Runtime 0.12 s; deterministic: True
- Verdict basis: 185 families (86 cross-repo, 599 files); 136 of 1666 unreached files (8.2%; 13.2% of fingerprinted unreached) have a reachable near-copy; 248 family members not marked duplicate by build

Findings (keys carried):

- family 0: 29 files in 1 repos, canonical CANDIDATE file 5060 globalgrid2050@9a12d0e24526:homepage-before-four-nests-20260925.html
- family 1: 21 files in 3 repos, canonical CANDIDATE file 3359 globalgrid2050@9a12d0e24526:testcode/wafer-development-environment/202609192238-proof-k0030/index.html
- family 2: 16 files in 3 repos, canonical CANDIDATE file 3320 globalgrid2050@9a12d0e24526:testcode/wafer-development-environment/202609170020-estate/app.mjs
- family 3: 16 files in 2 repos, canonical CANDIDATE file 2311 globalgrid2050@9a12d0e24526:testcode/202609051344/pipeline/scripts/plugins/projects-v9-5-1.js
- family 4: 9 files in 2 repos, canonical CANDIDATE file 1215 gridatlas@f944f8dcbc09:atlas/parts/202609040229-ventus-corev8engine-exact-repd-delegation.js
- review CANDIDATE (unreached, reachable near-copy globalgrid2050@9a12d0e24526:solar-design-studio/202609271853-site-world/world/block-trenches.mjs): file 18 energy-transition-simulator@a6b5ae63cc0e:prototype/mod/engine/block-trenches.mjs
- review CANDIDATE (unreached, reachable near-copy globalgrid2050@9a12d0e24526:solar-design-studio/202609271740-site-world/world/cable-iec.mjs): file 19 energy-transition-simulator@a6b5ae63cc0e:prototype/mod/engine/cable-iec.mjs
- review CANDIDATE (unreached, reachable near-copy globalgrid2050@9a12d0e24526:solar-design-studio/202609271740-site-world/world/cable-rating.mjs): file 20 energy-transition-simulator@a6b5ae63cc0e:prototype/mod/engine/cable-rating.mjs
- review CANDIDATE (unreached, reachable near-copy globalgrid2050@9a12d0e24526:solar-design-studio/202609270005-site-world-v3/world/cable-route.mjs): file 21 energy-transition-simulator@a6b5ae63cc0e:prototype/mod/engine/cable-route.mjs
- review CANDIDATE (unreached, reachable near-copy globalgrid2050@9a12d0e24526:solar-design-studio/202609271740-site-world/world/cmd-trench.mjs): file 23 energy-transition-simulator@a6b5ae63cc0e:prototype/mod/engine/cmd-trench.mjs

<details><summary>metrics</summary>

```json
{
 "vedic_source": "/home/claude/vedic-/fingerprints/out/units.parquet",
 "vedic_commits_seen": 66,
 "files_with_fingerprints": 3279,
 "exact_blob_duplicates_in_cut": 0,
 "near_copy_pairs": 1251,
 "families": 185,
 "files_in_families": 599,
 "cross_repo_families": 86,
 "largest_families": [
  29,
  21,
  16,
  16,
  9,
  9,
  9,
  8
 ],
 "drift_edges": 414,
 "drifted_copies_jaccard_below_1": 270,
 "unreached_files": 1666,
 "unreached_with_fingerprints": 1034,
 "unreached_with_reachable_near_copy": 136,
 "share_of_unreached_with_reachable_copy": 0.0816,
 "share_of_fingerprinted_unreached_with_reachable_copy": 0.1315,
 "build_duplicate_of_marked": 267,
 "family_members_not_marked_duplicate_by_build": 248
}
```
</details>

## links: marginal

- Hypothesis: Neighbourhood link prediction recovers held-out real references far above chance, and the same scores propose plausible CANDIDATE connections between journey steps that have no code link today.
- Algorithm: Undirected resolved graph (comment-url excluded). 10% of edges are hidden; on the remaining graph every pair at distance two is scored by common neighbours (CN), Jaccard, Adamic-Adar (AA: sum of 1/log degree of shared neighbours); pairs sharing a specific data item (a named file or data source in data_contracts, idf-weighted; producer out -> consumer in by file name) get a data score. Precision@k counts hidden edges among the top k proposals; AUC compares hidden edges with random non-edges. For journeys B and C, every pair across adjacent steps with zero links is scored on the full graph and the top 5 per gap are published as CANDIDATE links with their evidence.
- Rules: `lab-links-v1 (hold out 10% of undirected edges, seed 20261205; common neighbours, Jaccard, Adamic-Adar, shared data items (idf, items in <= 60 files, producer->consumer by file name); journey gap score = Adamic-Adar + data + 0.5 x name-word Jaccard)`
- Overlay: `/tmp/lab-out/links.json` (7372 bytes, sha256 `2e46f576e2bf67ce`), metrics `/tmp/lab-out/links.metrics.json`
- Runtime 1.62 s; deterministic: True
- Verdict basis: best scorer common_neighbours: precision@100 0.12, @909 0.013, AUC 0.715 (chance precision 6.2e-05, lift 1935x); Adamic-Adar AUC 0.715, data-only AUC 0.522; 6 CANDIDATE journey links over 7 gaps

Findings (keys carried):

- CANDIDATE b gap Solar Design Studio -> Ventus Grid Engine: globalgrid2050@9a12d0e24526:solar-design-studio/202609270402-site-world-v3/world/find-mount.mjs -> ventus-grid-engine@ad566356a44e:tools/audit-receivers.mjs (score 4.84; shared data file:projects.json; words -)
- CANDIDATE b gap Solar Design Studio -> Ventus Grid Engine: globalgrid2050@9a12d0e24526:solar-design-studio/202609270439-site-world/world/find-mount.mjs -> ventus-grid-engine@ad566356a44e:tools/audit-receivers.mjs (score 4.84; shared data file:projects.json; words -)
- CANDIDATE b gap Solar Design Studio -> Ventus Grid Engine: globalgrid2050@9a12d0e24526:energy-transition-simulator/202609280014/mod/substations.js -> ventus-grid-engine@ad566356a44e:sources/deeplink-extracts/receiver/sld-sandbox-technology-vocabulary.excerpt.js (score 4.52; shared data file:grid_substations.geojson; words -)
- CANDIDATE b gap Solar Design Studio -> Ventus Grid Engine: globalgrid2050@9a12d0e24526:energy-transition-simulator/202609280014/overlay.html -> ventus-grid-engine@ad566356a44e:sources/deeplink-extracts/receiver/sld-sandbox-technology-vocabulary.excerpt.js (score 4.52; shared data file:grid_substations.geojson; words -)
- CANDIDATE b gap Solar Design Studio -> Ventus Grid Engine: globalgrid2050@9a12d0e24526:solar-design-studio/202609270005-site-world-v3/world/links.mjs -> ventus-grid-engine@ad566356a44e:sources/deeplink-extracts/emitter/atlas-pointer-deep-link.mjs (score 0.41; shared data -; words -)
- CANDIDATE b gap Ventus Grid Engine -> Cable Trench or Drill: ventus-grid-engine@ad566356a44e:sources/deeplink-extracts/receiver/sld-sandbox-technology-vocabulary.excerpt.js -> cable-trench-or-drill@958449237b6f:tools/import_original.py (score 4.52; shared data file:grid_substations.geojson; words -)

<details><summary>metrics</summary>

```json
{
 "edges": 9095,
 "hidden": 909,
 "candidate_pairs_scored": 91011,
 "chance_precision": 6.2e-05,
 "scorers": {
  "common_neighbours": {
   "precision_at": {
    "100": 0.12,
    "500": 0.024,
    "909": 0.0132
   },
   "auc": 0.7146,
   "hidden_recoverable_share": 0.4323
  },
  "jaccard": {
   "precision_at": {
    "100": 0.01,
    "500": 0.002,
    "909": 0.0022
   },
   "auc": 0.7145,
   "hidden_recoverable_share": 0.4323
  },
  "adamic_adar": {
   "precision_at": {
    "100": 0.12,
    "500": 0.024,
    "909": 0.0132
   },
   "auc": 0.7148,
   "hidden_recoverable_share": 0.4323
  },
  "data_items": {
   "precision_at": {
    "100": 0.0,
    "500": 0.0,
    "909": 0.0011
   },
   "auc": 0.522,
   "hidden_recoverable_share": 0.0462
  },
  "adamic_adar_plus_data": {
   "precision_at": {
    "100": 0.0,
    "500": 0.0,
    "909": 0.0022
   },
   "auc": 0.726,
   "hidden_recoverable_share": 0.4576
  },
  "same_folder_then_aa": {
   "precision_at": {
    "100": 0.0,
    "500": 0.0,
    "909": 0.0011
   },
   "auc": 0.7177,
   "hidden_recoverable_share": 0.5457
  }
 },
 "journey_gaps": [
  {
   "journey": "b",
   "from": "Solar Design Studio",
   "to": "Ventus Grid Engine",
   "files_from": 306,
   "files_to": 82,
   "proposals": 5
  },
  {
   "journey": "b",
   "from": "Ventus Grid Engine",
   "to": "Cable Trench or Drill",
   "files_from": 82,
   "files_to": 20,
   "proposals": 1
  },
  {
   "journey": "b",
   "from": "Cable Trench or Drill",
   "to": "Soil",
   "files_from": 20,
   "files_to": 6,
   "proposals": 0
  },
  {
   "journey": "b",
   "from": "Soil",
   "to": "Metals & Cable Prices",
   "files_from": 6,
   "files_to": 0,
   "proposals": 0
  },
  {
   "journey": "c",
   "from": "Data UK DNO/TSO",
   "to": "SatNav",
   "files_from": 12,
   "files_to": 5,
   "proposals": 0
  },
  {
   "journey": "c",
   "from": "SatNav",
   "to": "Compass",
   "files_from": 5,
   "files_to": 8,
   "proposals": 0
  },
  {
   "journey": "c",
   "from": "Compass",
   "to": "LiDAR",
   "files_from": 8,
   "files_to": 13,
   "proposals": 0
  }
 ],
 "journey_candidates": 6
}
```
</details>

## pipeline: no

- Hypothesis: The position of a file in the load DAG (how far it is from the leaves it uses and the pages that load it) predicts the rule-based ingest -> transform -> output stage, so structure can fill stage "unknown" and order the pipeline view.
- Algorithm: Directed edges importer -> imported, without comment-url (not a load) and link (navigation between pages, which makes cycles that are not data flow). Strongly connected components by an iterative Tarjan; the condensation is a DAG; longest paths up and down by dynamic programming in topological order. Leaves (height 0) are the data end, top importers the output end. Agreement with the rule stage by accuracy, NMI and a confusion table, against the majority-class baseline.
- Rules: `lab-pipeline-v1 (load edges = all resolved kinds except comment-url and navigation link; Tarjan SCC; height = longest path to a leaf, depth = longest path from a top importer in the condensation; p = height / (height + depth); p >= 0.67 output, p <= 0.33 ingest, else transform; isolated unknown)`
- Overlay: `/tmp/lab-out/pipeline.json` (65709 bytes, sha256 `e3fd2a892b12e6bd`), metrics `/tmp/lab-out/pipeline.metrics.json`
- Runtime 0.02 s; deterministic: True
- Verdict basis: accuracy 0.334 vs majority baseline 0.636 (output), NMI 0.032; 8 cyclic SCCs holding 20 files; max height 11

Findings (keys carried):

- cycle of 4 files around file 614 solar-electrical-topology-analysis-engine-text-based@d3b4c497144c:src/solar_topology/circuit.py
- cycle of 4 files around file 592 solar-electrical-topology-analysis-engine-text-based@d3b4c497144c:scripts/run_microbuild.py
- cycle of 2 files around file 4746 lightning@2882145e28a0:ci/push-with-replay.sh
- rule stage "unknown" with a structural layer (CANDIDATE stage): {'ingest': 58, 'output': 455, 'transform': 34}

<details><summary>metrics</summary>

```json
{
 "load_edges": 6741,
 "sccs": 5406,
 "cyclic_sccs": 8,
 "files_in_cycles": 20,
 "largest_cycles": [
  [
   4,
   "solar-electrical-topology-analysis-engine-text-based@d3b4c497144c:src/solar_topology/circuit.py"
  ],
  [
   4,
   "solar-electrical-topology-analysis-engine-text-based@d3b4c497144c:scripts/run_microbuild.py"
  ],
  [
   2,
   "lightning@2882145e28a0:ci/push-with-replay.sh"
  ],
  [
   2,
   "lightning@2882145e28a0:grid.py"
  ],
  [
   2,
   "vedic-@1a2433bd5605:tools/daily_source_policy.py"
  ]
 ],
 "max_height": 11,
 "max_depth": 11,
 "linked_files": 3956,
 "linked_with_rule_stage": 3409,
 "accuracy_vs_rule_stage": 0.3335,
 "majority_baseline": [
  "output",
  0.636
 ],
 "nmi_vs_rule_stage": 0.0318,
 "confusion_rule_to_inferred": {
  "ingest": {
   "transform": 167,
   "ingest": 190,
   "output": 220
  },
  "transform": {
   "ingest": 413,
   "transform": 176,
   "output": 75
  },
  "output": {
   "ingest": 968,
   "transform": 429,
   "output": 771
  }
 },
 "mean_position_by_rule_stage(1=top importer, 0=leaf)": {
  "ingest": 0.5326,
  "transform": 0.2495,
  "output": 0.4537,
  "unknown": 0.8602
 },
 "rule_unknown_filled_by_structure": {
  "ingest": 58,
  "output": 455,
  "transform": 34
 }
}
```
</details>

## Demo

`/tmp/lab-out/lab.html` (copy of `tools/explore/lab/lab.html`): serve `/tmp` over http and open `/lab-out/lab.html`; it loads `/site7/explore-code/visual/graph.json` and the overlays. Views: wafer, communities, importance size, semantic map, drift edges, predicted links. Screenshots in `/tmp/lab-out/shots/`.
