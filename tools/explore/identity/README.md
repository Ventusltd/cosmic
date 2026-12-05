# identity: permanent identities and genome for every Explore Code file

`genome.py` gives every file in `build_graph.json`, and every function inside it, the identity keys the
estate already uses. It also gives each file one uniqueness verdict. Every statement carries a key, following
Kuiper's first law (*no claim without a key*): a file sha256, a git blob id, a Modular Star family number or
family sha, a genome-spider function hash, or a Vedic cluster id. No key is invented here, and no model
judgement goes into any of them.

```
python3 genome.py                    # about 6 min: runs the extractors, then builds (about 30 s)
python3 genome.py --reuse-extract    # rebuild from /tmp/vk/7/extract.jsonl
python3 -m unittest test_genome      # 10 tests: coverage, counts, evidence, determinism
```

Outputs (in `/tmp/vk/7/`):

- `identity.json` (about 42 MB): the full output, keyed by build_graph file id, including the per-function view.
- `identity-files.json` (about 11 MB): the same without `functions`. Visualisers should load this one first.
- `extract.jsonl`: one line per file of raw extractor output.

Inputs are read-only. The run of 2026-12-05 used graph cut 2026-12-05T13:33:26Z. The sha256 of each input
source is recorded under `sources`.

## Identity sources, and what is exact

| source | what you get per file / function | exact or approximate |
|---|---|---|
| **File keys** | `keys.sha256`, `keys.git_blob` (also the Modular Star *tablet* key), `keys.commit`, `keys.key` in the clean-contract format | **Exact.** All 5,418 blob ids were found at the clones' HEAD, and every clone HEAD equals the graph commit. |
| **Modular Star** (`stars/modular-star`) | per function: `family_sha` (sha256 of `js\0`+acorn token key, or of functions.py's `ast.dump`), `element_sha` (sha256 of the body lines), `family` number, `line_keys` (first/last permanent line numbers of the family) | **The shas are exact.** `lib.mjs` and `functions.py` run unchanged from a staged byte-identical copy. **Family numbers are exact for 32,954 functions** (a published place in `stars/code/f/*.json` sits at the pinned commit on the same lines with the same name), **matched for 7,597** (the reproduced sha was calibrated to a number by such a place), and **unnumbered for 6,405**: the sha is real, but `stars/code` publishes only 28,844 of the 34,977 families, and the database release asset (`modular.sqlite`) cannot be downloaded here. Calibration: 1 sha maps to two numbers. 52 numbers map to two of our shas, which is local acorn 8.18 against CI's version; those functions get the right number but split one family. 39 files need `acorn-loose`, which is not installed. lib.mjs records them as `Parse failed` (`modular.issue`) and their functions are missing. |
| **Spiders genome** (`spiders/species/genome-spider`) | `genome.code` = `GS-<functions_hash>-D<n>V<n>K<n>E<n>R<n>`, plus the lists behind it | **Function hashes are exact.** `lib/markers.mjs` is imported unchanged, and all 1,405 copies in the committed `data/genome.json` that sit in graph files reproduce hash for hash. **The markers are recomputed over the build_graph files, not over genome-spider's own repo list and folder rules**, so the counts differ from its receipts. D = names whose body hash agrees with a copy in another file (DUPLICATION, agree). V = same name with a different body elsewhere (disagreeing duplication). K = SCREAMING_CASE constants whose value differs across files (DRIFT). E = earth-radius family values. R = other members of the timestamp RE-DOING group. `functions_hash` = sha256 of the sorted function hashes (12 hex), as a genome fingerprint. `dead_code_record` and `uncomposed_record` are **matched from the committed genome.json (2026-09-13)**, not recomputed. `GS-none` = not a .js/.mjs/.cjs/.py file. |
| **Star Quantum Twin** (`star-quantum-twin`) | `quantum`: shells K/L/M, `p_away`, `theta`, `pole`, `valence`, `spin`, `twin`. Per function: `state_atoms`, `entangled` | **Approximate (an analogue).** The SQT definitions are applied to build_graph `dependents`: K = callers in the same folder, L = same repo, M = other repos; P(AWAY) = sin²(θ/2) = M/(K+L+M); `pole` is HOME (M=0), AWAY (K+L=0), superposed, or unbound (no callers). valence = other repos that call it. spin is paired when a test or proof file depends on it. **twin** = the file this one mirrors: the preferred copy for a near-copy, or else the file sharing the most families. Per function, `state_atoms` gives star-maker soul *state* numbers from `electron.json` joined **by name and home repo only**. SQT itself joins by name, because state numbers and family keys are different numberings. `entangled` is an exact match on `defined_in` path + name in `entangled.json`. |
| **Elements** (`elements/catalogue`) | `family_keys` (`family:<n>`, catalogued when it has more than 10 line occurrences), `blocks` (`block:<Sym>`), `surface` (`surface:<url>`); per function `elements_key`, `line_keys` | **Keys are exact** (family numbers agree 5,699/5,699 with the Modular Star). **Membership is partly approximate:** blocks come from register files (exact repo+path) plus a family's catalogued block. surface = the longest catalogued surface URL that prefixes the file's `published` URL. |
| **Vedic fingerprints** (`vedic-/fingerprints`) | `vedic.clusters`, `shared_clusters`, `candidates` (word, score); per function `vedic_unit`, `vedic_cluster` | **Exact.** `candidates.cluster_units()` is re-run in memory over `out/units.parquet` (same commits as the graph for all 66 repos). This reproduces 14,390 clusters, including all 902 published candidate cluster ids. Units are joined to functions by first line + name. |

## The uniqueness verdict (one per file)

Rules are applied in order. Each verdict lists `evidence` keys, and these are checked by the tests.

1. **copy-of `<key>`**: byte-identical (sha256) to a preferred graph file. **0 in this graph**, because
   build.py already keeps one file per identical content. Verbatim copies *outside* the graph are counted in
   `estate_verbatim_copies`, from `git ls-tree` over every graph repo (1,010 files have some), and are added as
   `estate-copies:<n>` evidence.
2. **near-copy-of `<key>`**: at least 80% Jaccard over the sets of whitespace-normalised lines (lines under 4
   characters ignored) with a preferred file. Evidence: both sha256s, `line-jaccard:`, and `file:<id>`.
3. **family-shared**: at least one function spanning 5 or more lines has the same Modular Star family in
   another graph file outside this file's copy cluster, or in another place in the published estate record.
   A Vedic cluster shared with another file also counts. Evidence: `family:<n>` / `familysha:` and `vedic:` keys.
4. **unique**: none of the above. Evidence: the file's own sha256, blob, and family keys.

"Preferred" (the file that stays) is ordered by: reachable, then `production_core`, then not under a
release/archive/timestamp folder, then the shorter path, then repo/path/id. Near-copy chains always point to a
more preferred file, so the tests check that no cycle can occur.

**Counts (2026-12-05 run): unique 3,281 · family-shared 1,417 · near-copy-of 720 · copy-of 0** (total 5,418).
Functions: 46,956, of which copy 20,640, copy-estate 6,945, name-twin 5,366, and unique 14,005.

Per-function `verdict`:

- `copy`: the same family is in another graph file.
- `copy-estate`: the published record holds the family in another file, outside the graph.
- `name-twin`: the same name exists in another repo with a different family (SOUL.md's "twins").
- `unique`

## How visualisers should use it

- Load `identity-files.json` and join on file id. Colour by `verdict.verdict`, and draw `near-copy-of` as a
  faint ghost pointing at `verdict.of_file`. Show `unique` at full strength: that is what is truly unique.
- To label a function, use `family:<n>` (link it to `https://ventusltd.github.io/stars/code.html?family=<n>`).
  Fall back to `familysha:<16 hex>` when it is unnumbered. Never show a number for `family_basis: unnumbered`.
- Use `genome.code` as a compact glyph seed. Its letters are counts, so they are stable across rebuilds for
  identical bytes.
- Use `quantum.theta` / `pole` for the Bloch-style position (HOME at the north pole, AWAY at the south).
  `quantum.twin` gives the mirrored partner.
- Anything marked approximate above must be labelled as such on screen. That covers SQT shells (they come from
  build_graph edges), `state_atoms` (a join by name), and the Elements surface prefix match.

## Handoff (GENOTYPE-17, 2026-12-05, the window closed)

- Done and tested: `genome.py` → `/tmp/vk/7/identity.json` (10/10 tests pass, output is byte-deterministic).
- `clean/families.py` → `/tmp/vk/clean/families.json` and `/tmp/vk/clean/proposals/families.json`. This is the
  minimal version: 249 near-exact groups (identity near-copy edges, line Jaccard of 0.9 or more), giving 444
  `near-copy-of` proposals. confidence = similarity. Files I was unsure about get no record, so they stay.
  3/3 tests pass.
- Open items:
  1. The "newest" rule reads only 20YYMMDD path stamps, so `v028` / `i0083` style version numbers are not
     ranked. Add a version-number parse.
  2. Some groups pair files of very different `lines`, because set Jaccard ignores repeated lines. Check
     `homepage_versions/*` before trusting them.
  3. `family-older-than` and renamed/v2/final/backup families below 0.9 similarity are not proposed yet.
  4. Installing `acorn-loose` would recover the 39 files that cannot be parsed now.
