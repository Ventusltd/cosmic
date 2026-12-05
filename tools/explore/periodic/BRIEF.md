# Periodic table of the code estate — brief (2026-12-05)

Question from the owner: if the entire code base were elements on a periodic table, what would they be, how would they feed Explore Code, and what visualisation experiments can the properties of each element drive?

Existing estate sources (reuse, never re-number):
- star-maker/PERIODIC-TABLE.md (47 elements: symbol, atomic number, settled/unsettled state, families physics/vocabulary/engine/...)
- elements repo (catalogue: block:<Sym>, family:<n>, line:<n>, surface:<url>; ELEMENTS.md, CATALOGUE.md, catalogue/, functions/)
- galaxies-wafers/layers/periodic-table.json and iterations/05-periodic-table; particle-physics-drawing-engine sample 03-periodic-table-of-blocks
- stars (Modular Star families), /tmp/vk/7/identity.json (Modular Star / Elements keys per file+function), Vedic dictionary words
- Explore Code graph: /tmp/site8/explore-code/build_graph.json (roles, stages, edges, signatures, reach)

Three agents, separate ownership inside tools/explore/periodic/:
1. MAPPER  — map.py, test_map.py, MAPPING.md -> /tmp/vk/periodic/periodic.json
2. PHYSICIST — props.py, experiments/*, test_props.py, EXPERIMENTS.md -> /tmp/vk/periodic/props.json, /tmp/vk/periodic/experiments/
3. FEEDER — feed.py, page/ (table page), test_feed.py, FEED.md -> explore-code/periodic/ pages, element badges/links for Explore Code
Contract: MAPPER publishes the periodic.json schema in its outbox within ~15 min.

Rules: existing keys and symbols only; new elements are CANDIDATE proposals (never assigned a permanent number); every element card shows evidence keys (repo@commit path:lines); no invented facts; no religious terms in our own wording. Mobile-first pages (390px primary), site palette (#000/#0b0e14/#2f343d/#fff/#a6adbb/#66ccff/#00ffff). Coordinate via the Neural Link (/tmp/vk/neural/README.md); each agent picks its own code name. Do NOT commit.
