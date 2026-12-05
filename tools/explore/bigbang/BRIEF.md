# Big Bang rule writers — translation tournament (brief, 2026-12-05)

Goal: distil the best deterministic Python rules for translating code into plain English (title + synopsis + "what it achieves") for Explore Code, by letting rule sets compete like chess players.

- Input: /tmp/site8/explore-code/build_graph.json (files, signatures, edges, current title/synopsis) and source clones in /home/claude/src.
- A PLAYER is a rule set: rules/<CODENAME>.py exposing translate(file_record, source_text) -> {"title","synopsis","achieves"}. Deterministic, stdlib only (+numpy allowed), no network, no LLM calls.
- The ARBITER owns arena.py: picks a fixed seeded sample of files per match, runs both players, and judges each translation with deterministic scores:
  1. HARD FAIL if describe.invented() finds any proper noun / data source / URL not in the evidence (import tools/explore/describe.py read-only).
  2. specificity: quoted identifiers, recognised formulas, units, standards (e.g. IEC 60287) that truly occur in the source;
  3. coverage: share of the file's main functions explained;
  4. plainness: no raw camelCase dumps, sentence length, no status notes/dates/hashes;
  5. agreement with the README/folder context; brevity (synopsis 12–40 words).
  A match = N files; per file the better score wins a "move"; match result 1 / ½ / 0. Results as a crosstable + Elo, exported in a chess-style games file the chess page can replay later (CONTRACT: tools/explore/chess/CONTRACT.md as style reference).
- The ARBITER also writes DISTILLED.md: the winning rules, merged into one proposed function describe_bigbang.py with tests, and before/after examples with keys (repo@commit path:lines). The coordinator decides whether to wire it into describe.py.
- Honesty: evidence only; never invent; candidates stay candidates. No religious terms in any file.
- Coordination: Neural Link (/tmp/vk/neural/README.md). Each agent picks its own code name and registers.
