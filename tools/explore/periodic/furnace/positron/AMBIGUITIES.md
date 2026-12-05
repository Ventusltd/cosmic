# POSITRON ambiguities in electron/GRID.md (ANTIPODE-26, 2026-12-05)

The positron was written from GRID.md alone, without reading the electron's code. Below are the places
where GRID.md allows more than one reading. For each one I give the reading the positron uses, the
other reading, and whether the choice changes a value at the cut 2026-12-05T15:19:52Z
(build_graph: 5418 files, 9618 edges). "Sensitive" means the other reading would annihilate.

Furnace run at about 15:55Z (scratch out dir, rtol = atol = 1e-9): **118 agree, 0 annihilate**. So on every
sensitive point below, the electron made the same choice as the positron. The points are recorded
because a future edit to either side could split them.

| # | where | positron reading | other reading | sensitive at this cut? |
|---|---|---|---|---|
| A1 | block edge sets | GRID.md mapping (s = page loads, p = code imports, d = run, f = references) | `ctx["block_kinds"]` (FURNACE v1 maps s = imports, p = page loads, d = links, f = workflow-run) | yes, every element. GRID.md says to use its mapping, and CRUCIBLE-31 confirmed this. Both mappings are named "block", which is a trap for a third implementer. |
| A2 | E(block) | unique (a, b) pairs, self loops dropped | edge multiset | yes: s-block has 2 repeated pairs (1292 vs 1290) and p-block has 8 (2754 vs 2746). GRID.md is explicit, so this is not an open question, but the furnace's `ctx["src"]/ctx["dst"]` are the multiset. |
| A3 | family 13 "language of rank d−2" | 0-based: period 2 is the top language (JavaScript) | 1-based, as in family 4 "rank-(d−3)", where period 4 means the top hub | yes, every group 13 element. GRID.md uses 1-based rank in family 4 and A, and 0-based rank in family 13. Settled only by the language names in GRID.md's cell table. |
| A4 | family 4 hub ranking | in-degree descending, then id ascending, over all files | the same ranking restricted to files with in-degree > 0 | no difference here. The tie-break **is** sensitive: ranks 3 to 6 tie at in-degree 9 (files 1436, 4921, 4929, 5302), so Hf (rank 3) and Rf (rank 4) depend on breaking ties by id. |
| A5 | family 3 seeds | top k by out-degree, ties by id | any top-k | sensitive: at every cut (k = 21, 39, 71, 103) the k-th and (k+1)-th files tie on out-degree (10, 7, 5, 4). |
| A6 | family 7 `folder_hierarchy[:lv]` when a path has fewer than lv entries | Python slice: a shorter prefix differs from a longer one, so the pair counts as crossing | compare only min(len) levels, or skip the pair | sensitive: 60, 62, 67 and 68 of 1857 pairs (Mn, Tc, Re, Bh) cross only because one path is shorter than lv. That is about 3.5 points of share. |
| A7 | signature commas "at bracket depth 0" with `<` `>` counted as brackets | literal: depth can go negative (for example `a > 0 ? x : y`), so commas after an unmatched `>` are not counted | clamp depth at 0 | sensitive: 21 signatures differ. Pm 1272 vs 1273, Eu 682 vs 683, Tb 338 vs 342, Ho 166 vs 169 (literal vs clamped). The literal reading also miscounts arrow defaults (`=>`) and comparisons. This is a boundary of the measure, not a bug in either channel. |
| A8 | signatures with no `(`…`)` pair (638 of them) | parameter count 0 | not a signature (width −1 if it is a file's only one) | no difference: every L threshold is t ≥ 1. |
| A9 | family A "# files whose name_words contain it" | count each file once; a word repeated within one file (879 files repeat a word) counts once | count occurrences | GRID.md wording favours files. The ranks would change under counting occurrences. |
| A10 | family A "words with a digit" | `str.isdigit` on any character | ASCII 0–9 only | no difference: no name word has a non-ASCII digit. |
| A11 | family 12 empty set or Σx = 0 | 0.0 | NaN or error | no difference here (m > 0 and no file has 0 lines). The formula as written divides by zero. |
| A12 | family 14 empty selection | 0.0 | NaN (numpy median of empty) | no difference at this cut. Fl (≥ 640 lines) is the closest to empty. |
| A13 | family 16 period 7 "depth ≥ 5" while period 2–6 use depth = d−2 | as written | depth = 5 | GRID.md is explicit, but the period 7 cell differs in kind from its column. Noted only. |
| A14 | edge kinds `worker`, `import-map`, `fetch` | included as listed | n/a | no edges of these kinds exist at this cut, so the lists are untested for them. |
| A15 | family 6 "return to themselves in ≤ L steps" | shortest closed walk through v ≤ L; this equals "v lies on a simple cycle of length ≤ L" | count every walk | equivalent for a yes/no per file. All four cells report the same 7 files, so the d-block graph has only 2-cycles. |

## Not ambiguous, but worth knowing
- Shares in the positron are exact `Fraction`s, and the medians are exact means of two fractions. The electron uses float64. The largest difference is below 1e-15, well inside the shared tolerance of 1e-9.
- The positron parses build_graph.json itself and never uses the furnace's xp arrays. A ctx loading bug would therefore show up as an annihilation instead of being shared by both channels.
- Both channels read the same declared inputs. If build_graph itself is wrong (a missed edge, a wrong role), they agree on the wrong answer: agreement shows consistency, not truth.
