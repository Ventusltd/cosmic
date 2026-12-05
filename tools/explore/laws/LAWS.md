# If the code base obeyed physical laws

The owner asked: if the whole code base were laws like gravity and electromagnetism, what laws would
they be, and how would they change the drawing and the plain-English translation?

This folder answers by **measuring**. Nine laws are proposed, each a physical analogy with an exact
definition on the Explore Code graph. Each was measured on the real estate by `laws.py` against a
threshold written down in the code before the run. Three hold, three hold in part and three do not.
A law that does not hold is reported as not holding.

These are analogies, not physics. A "force" here is a drawing rule and a "field" is a set of named
data files. In the same way, the VGE20 scope says the neon pulse is "a visual cursor, not a physical
charge packet".

Measured by GRAVITON-64 on 2026-12-05. Every number below is in `/tmp/vk/laws/laws.json`, together
with its evidence keys.

## Where the idea comes from

- **Ventusltd/law**: every law is written in parts: the law in one sentence, what it means, how it is
  measured, a worked number, how to show it is wrong, and the keys. A law that cannot be falsified "is
  not a law, it is an opinion". L9 ("what flows into a junction flows out of it"), L11 ("everything
  you see is the past") and L14 ("every drop is the ocean") are used directly. The same README lists
  gravity and Faraday under "still to write".
- **Ventusltd/faraday**: entries are numbered and never renumbered, and REFUTED is recorded as
  readily as CONFIRMED. This file follows that rule.
- **Kuiper**: the first law is "no claim without a key". L5 sets mass as `radius ∝ log(1 + m)`.
  The wafer law places a body from its permanent key: `r = sqrt(key)`, angle = golden turn.
  ci_check K2 checks that sums close and K4 checks that keys are in time order.
- **stars/LINES.md**: "The number is the line's permanent key: it never changes and is never reused."
- **galaxies-wafers CODEX-LAYERS.md**: separates what is established from what is not, and says
  "an unanchored result means no exact anchor was established, not that none exists". The field law
  below follows this.
- **FARADAY-LOADING.md**: "Missing values are not zeros". Keep source time separate from fetch time.
- **VGE20 scope**: three separate meanings of "direction". Show no direction arrow without data.

## The laws, measured

| id | law | verdict | the number |
|---|---|---|---|
| G1 | Gravity: use concentrates in a few files | **does not hold** | top 5% of used files take 31% of uses (threshold 50%) |
| F1 | Fields: every named data file that is read is written in the estate | **does not hold** | 13% have a recorded writer (threshold 50%) |
| C1 | Conservation: keys never change, words may | **partly** | 5418/5418 files kept id, lines, commit across two cuts; 52 modular numbers map to more than one family hash |
| S1 | Entropy: copies accumulate unless distilled | **partly** | 59% of functions are copies; no clear growth over time |
| I1 | Inertia: heavy files resist change | **does not hold** | rho = -0.09 (needed > 0) |
| K9 | Kirchhoff: what flows in flows out | **does not hold** | 28% of files that take something in give nothing out (threshold 5%) |
| FA | Faraday induction: change in a used file induces change in its users | **holds** | lift 3.4 (32 of 37 vs 61 of 238) |
| K1 | Kuiper: no claim without a key | **partly** | every structural claim keyed; 1784 descriptions (33%) rest on the file name only |
| L11 | Light: every layer is as old as its cut | **holds** | all layers stamped with offset; identity and clean layers are 106 min older than the graph |

### G1 Gravity: does not hold

- **Law.** Use concentrates: a few files carry most of the estate's uses.
- **Measure.** The mass of a file is the number of distinct files with a use edge to it. Use edges
  are every edge kind except `comment-url`, `link` and `estate-url`. The test is that the top 5% of
  used files receive at least half of all use edges.
- **Number.** There are 5774 use edges and 2559 files used at least once. The top 128 files (5%)
  receive 30.6% of uses and the top 26 (1%) receive 15.1%. The Gini coefficient is 0.45. The
  heaviest files are `globalgrid2050 assets/dashboard.css` and `assets/dashboard.js`, used by 55
  files each.
- **What does hold.** Attraction is local: 90% of the uses of the 50 heaviest files come from their
  own repository. Only 4 of the 10 heaviest files are used from more than one repository.
- **Falsified by.** The top 5% receiving less than half of all uses, which is what was found.

### F1 Fields (electromagnetism): does not hold

- **Law.** Every named data file that is read is written somewhere in the estate.
- **Measure.** Take the named items in `data_contracts` (for example "JSON file current.json"). The
  closed share is the number of items read that some file also writes, divided by all items read.
- **Number.** 1590 named items are read and 394 are written. 200 are both, so the closed share is
  12.6%. The strongest field is `current.json`, with 7 writers and 259 readers. There are 8388
  writer-reader pairs, and only 150 of them (1.8%) are also joined by a code edge.
- **What it shows.** Data files are a second wiring that the import graph does not show.
- **Limit.** The 87% "open" share is an upper bound on what comes from outside. A writer that builds
  its file name at run time may not be recorded. As CODEX-LAYERS puts it, no recorded writer does
  not mean that no writer exists.

### C1 Conservation: partly holds

- **Law.** A key, once issued, never changes and is never reused. Descriptions may change freely.
- **Number.** The graph cuts at 13:33 and 15:19 were compared. All 5418 files kept their id, line
  count and section. All 69 repository commits are unchanged, and all 9618 edges are identical.
  Titles are unchanged, but **1161 synopses were rewritten**: the words changed and the keys did not.
- **Identity keys.** All 5418 blobs were found at the clone head, and the commit matches the graph
  for all 5418 files.
- **LINES.md.** It has 501,632 rows, rising, with no number repeated, and the highest number is
  912,075. Both match its header.
- **Why only partly.** In the modular function index (identity.json checks), 52 numbers map to more
  than one function-family hash and 1 hash maps to more than one number. The one-to-one rule is
  broken there in a few places.

### S1 Entropy: partly holds

- **Law.** Copies accumulate over time unless someone distils them.
- **Number (level).** 27,585 of 46,956 functions (58.7%) have the identity verdict copy or
  copy-estate.
- **Number (trend).** The trend uses 32 dated days, from 2026-08-26 to 2026-12-03. Both day-rank
  correlations are positive but weak: rho = 0.30 for near-copy files and 0.19 for copied functions.
  The pooled copied share fell from 75% in the earlier half of the days to 68% in the later half.
  Accumulation is shown; growth is not.
- **Distillation.** The clean manifest sets aside 487 of 5418 files (9.0%).

### I1 Inertia: does not hold

- **Law.** The more a file is used, the less its copies drift from it.
- **Number.** There are 720 near copies. The correlation between similarity and the mass of the
  kept file is rho = -0.088. Mean similarity is 0.933 when the kept file has a mass of 5 or more
  (n = 33) and 0.938 when its mass is 0 (n = 369).
- **Repository level.** Across 68 repositories, the share of commits in the wafer's last 30 days,
  compared with cross-repository uses, gives rho = +0.07. Inertia predicts a negative value.
- **What it shows.** Heavy code here is copied and changed like everything else.

### K9 Kirchhoff: does not hold

- **Law.** Every file that takes something in gives something out. This is law L9 applied to modules.
- **Measure.** "In" means named inputs, or a use edge out of the file. "Out" means named outputs, or
  a file that uses it. A leak is a file with in and no out.
- **Number.** Of 3936 files that take something in, 1089 (27.7%) are leaks. 225 of the leaks are
  tests or checks, whose result is a pass or fail. Treating those as the earth return still leaves
  23%. By status, 545 leaks are `unreached_review` and 268 are `production_core`.

### FA Faraday induction: holds

- **Law.** When a used file changes, the files that use it change with it.
- **Measure.** Copy families are files joined by the identity verdict near-copy-of. A replicated
  pair is two use edges, A→B and A2→B2, where A and A2 are in one family and B and B2 in another.
  "Changed" means the set of function-family hashes differs.
- **Number.** There are 275 replicated pairs. Where the used file changed, the user changed in 32
  of 37 pairs (86%). Where it did not, the user changed in 61 of 238 (26%). The lift is 3.37.
- **Example.** `cable-trench-or-drill tools/verify_derived.py` and its test, and their copies in
  `layout-tool`.
- **Caveat.** The pairs share files, so they are not independent trials. Only 37 pairs have a
  changed used file.

### K1 Kuiper's first law: partly holds

- **Law.** Every statement carries a key that anyone can recompute. A statement without one is a
  candidate.
- **Number.** All 5418 files have a sha256 and a git blob. All 4931 clean main-view rows have a key,
  and all 487 set-aside rows have evidence.
- **Why only partly.** The `achieves_provenance` field shows that 1784 descriptions (33%) come from
  the file name alone. Under this law they are candidates, and the page does not say so today.

### L11 Light: holds

- **Law.** Every layer of the picture is as old as its cut, and must say so.
- **Number.** All four layers carry a cut time with an offset. The graph is from 15:19:52+00:00.
  identity.json and the clean manifest were computed on the 13:33:26+00:00 graph, so they are 106
  minutes older.
- **Why this is safe.** The age difference is only harmless because of C1: the keys did not change
  between the two cuts.

## How the laws should change the drawing

These rules come in order of how strongly the data supports them. The demo, `demo/index.html`, has
a toggle for each law.

1. **Faraday pulse (holds).** Tap a file and a pulse travels along the use edges to its users. Each
   user lights with p = 0.86, the measured rate, and then passes the pulse on to its own users. This
   is the most useful visual change: it shows what to check when you edit a file.
2. **Conservation pins (holds for files).** Place every body from its permanent key with the Kuiper
   wafer law, and hold it there with a soft spring. Other forces then only displace bodies locally,
   so a body never jumps between builds. Rewriting a description changes nothing in the picture.
3. **Light (holds).** Print each layer's cut. Draw layers from an older cut, such as the near-copy
   dust from identity.json, dimmer in proportion to their age.
4. **Gravity, local version.** Set radius to log(1 + mass), as in Kuiper L5. Each use edge acts as
   a spring whose strength grows with the used file's mass. Use is not concentrated, so do not draw
   a "sun". The 90% same-repository attraction means bodies naturally cluster by repository.
5. **Fields.** Draw dashed curved lines from writers to readers of each named data file, coloured
   by item and kept apart from import edges. An item with no recorded writer gets a short stub from
   the rim labelled "no recorded writer", never "external".
6. **Entropy.** Draw near copies as faint dust that jitters around the file they copy. A "Distil"
   button collapses the dust into the kept file.
7. **Kirchhoff rings.** The left half-ring lights for "takes in" and the right half-ring for "gives
   out". Leaks pulse red. Because the law does not hold, the rings work as a review tool rather
   than a promise.
8. **Keys.** A body whose description rests on its name alone is drawn hollow.
9. **Inertia: not adopted.** Damping by mass would show heavy code as stable, and the data says it
   is not. The toggle stays in the demo, labelled "does not hold".

## How the laws should change the translation

Each rule is a sentence template that the Big Bang rule writers can adopt. Every value in a
template comes from the record. `laws.sentences()` implements them, and samples are in
`/tmp/vk/laws/sentences.json`.

| law | when | sentence |
|---|---|---|
| G1 | mass ≥ top-5% cut | "Used by {m} files in {r} repositories: one of the heaviest 5% of files in the estate." Otherwise: "Used by {m} files." |
| F1 | a named input | "Reads {item}, which {writer} writes." Otherwise: "Reads {item}; no file in the estate is recorded as writing it." |
| S1 | near-copy-of | "A near copy ({sim}% of lines shared) of {kept title}; read that one first." |
| K9 | leak | "Takes in {inputs}, but no file in the graph uses its result and it records no named output: a possible dead end to review." |
| FA | has users and a copy family | "Across the estate's copies, when a used file changed its users changed too in 32 of 37 cases (86%); this file has {m} users to check when it changes." |
| K1 | provenance = name | "Described from its file name only (a candidate, not yet checked against the code)." |
| C1 | footer | "Key: {repo@commit path:1-N blob}." |
| L11 | footer | "As of {cut}." |
| I1 | never | Do not write "stable" or "core, rarely changes": inertia does not hold. |

The best single translation change is **K1**. One third of the descriptions are built from the file
name alone, and saying so costs one sentence. It also makes the rest of the description honest.

## Reproduce

```text
python3 laws.py                 # writes /tmp/vk/laws/laws.json, sentences.json, demo/data.js
python3 -m unittest test_laws   # 20 tests: synthetic estate (each law both ways) + real-estate smoke
```

The run is deterministic: two runs give byte-identical `laws.json` and `data.js`. It uses the
standard library only, with no network and no clock. The demo is offline and makes no external
requests. It was checked with Playwright at 390x844 and 1366x768: zero console errors, no
horizontal overflow, and all touch targets at least 44 px.
