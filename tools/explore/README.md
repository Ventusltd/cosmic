# Explore Code

The open code behind GlobalGrid2050, explained in plain English and readable by people and AI agents.
Published at `/explore-code/` of this repository's Pages site (intended address
`https://code.globalgrid2050.com/explore-code/`).

`build.py` is the method; its docstring is the law. In short: every public Ventusltd repository is
read at HEAD; each code blob is kept once, and only the newest of each timestamped family; files
are grouped into topics and cut into sections of 350 to 700 lines (about 2,000 pages). Every page
carries its code as plain text, so Gemini and other agents can read it with no script. Every file
gets a VEDIC statement (Application, Capability, Uses, Used by, Produces, Cannot conclude, Evidence,
State) and is keyed `repo@commit path:from-to` with its blob SHA. Links are computed: breadcrumbs,
previous/next, imports and imported-by, words, topics and repositories. `search.html` runs DuckDB
in the browser over `data/code.parquet`.

Nothing generated is committed. `.github/workflows/explore-code.yml` clones the public
repositories on GitHub's machine, runs `build.py`, and publishes this repository's own files plus
`explore-code/` to Pages as one artifact, on every push, daily at 03:41 UTC, and on demand.

Run locally:

    pip install duckdb pyarrow
    python tools/explore/build.py --src CLONES --out _site/explore-code --kuiper-tools ../kuiper-belt/tools

One-time settings (repository admin):

    gh api -X PUT repos/Ventusltd/cosmic/pages -f build_type=workflow
    gh api -X PUT repos/Ventusltd/cosmic/pages -f cname=code.globalgrid2050.com   # after the DNS record exists

DNS: a CNAME record `code` → `ventusltd.github.io`.

## Since 5 December 2026 (overnight build)

- Titles come from folder and file names (abbreviations expanded, stamps dropped, common misspellings fixed);
  each file has a deterministic synopsis (data sources, layers and labels, domain terms, verb, published
  address), "What it achieves" and "Why it matters" with provenance (comment, code, readme, name).
- Nearest README context per folder; essays written by people in `essays/` override everything (see
  `essays/README.md`). Index: purpose statement, topics, core production engines (`CORE_REPOS`), supporting
  repos by topic with README descriptors and licence badges, full A–Z list.
- Every file has a role colour (GlobalGrid2050 / Pipeline News palette), a shared pattern key, and
  entry-point / reachability marks ("candidate for review", never deletion).
- SEO and provenance: unique titles and descriptions, author meta, JSON-LD, split sitemaps, attribution
  header in llms.txt, detected licences per repository (warnings for none found).
- `build_graph.json` (see `GRAPH-CONTRACT.md`) feeds `visualise.py`, which writes `visual/index.html`: pipeline
  (Ingest / Transform / Output), estate map and topic flow, coloured by role, topic, stage or pattern, with a
  reachability overlay. Tests: `python tools/explore/test_build.py`, `python -m unittest tools/explore/test_visualise.py`.

## Agent ingestion (owner brief, 5 December 2026)

- `llms.txt` is a routing index under ~15k tokens: Ventus Ltd's stated mission (attributed), the six core production
  engines with "Start here" links, the nine topic hubs (HTML page + text shard), the four user journeys, and an Agent
  Navigation Protocol (graph and Parquet queries, provenance confidence human > comment > code/VEDIC > readme > name,
  reachability, review-before-delete rule, how to verify at commit/line URLs).
- Text shards in plain Markdown: `llms-<topic>.txt`, `llms-repo-<core repo>.txt`, `llms-journey-<a..d>.txt` and
  `llms-full.txt` (split at 5 MB; index instead of full text past 25 MB). Listed in `sitemap-agents.xml`.
- `build_graph.json` adds per file `domain_stage`, `commercial_user`, `data_contracts` (in/out, coordinate systems,
  voltages), `canonical_status` (+ `duplicate_of`), `four_part`, `signatures`, and top-level `rules_version` and
  `journeys` (see GRAPH-CONTRACT.md, "Agent ingestion fields"). Rules: `agentdocs.py`.
- Section pages show a four-part block (What it does / Why it exists in the grid workflow / Inputs & outputs /
  Downstream impact) above the statement; parts without evidence are left out.
- `journeys/a..d.html`: the brief's four workflows mapped to real code, with links between steps found by the build or
  "no direct code link found"; unfound steps say "not found in the public estate".
- `PROMPT-TEMPLATE.md`: an optional, manual prompt for drafting Tier-1 essays offline (never used by CI).
- Tests: `python tools/explore/test_agentdocs.py` as well as the tests above.

## Review fixes (5 December 2026, afternoon)

- README descriptors: `readme_pick` scores README paragraphs (subject, present-tense descriptive verb, domain nouns,
  heading, position) and rejects process records, policies, session logs, change logs, instructions to agents and
  dated or hashed records. A weak root README (below `README_THRESHOLD`) is not shown as context; the repository
  descriptor then comes from its files' evidence (`descriptor_provenance: code`).
- Thin synopses: `describe.code_facts` adds what the code computes (verb-led names, recognised formulas, canvas/SVG
  drawing, form inputs, units), words only from identifiers, strings and fixed tables.
- Commercial labels (`domain_stage`, `commercial_user`, `canonical_status`) are framed on section pages and in llms.txt
  as rule-based first approximations, with a link to the rules in GRAPH-CONTRACT.md.
- `essays/drafts/`: AI-assisted drafts for the core engines, never rendered; see `essays/README.md` for approval.
- `build_graph.json`: the per-stage meaning in `four_part.why` points to `domain_stages` instead of being repeated.
