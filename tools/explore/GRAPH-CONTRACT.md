# build_graph.json contract (v1)

Written by `tools/explore/build.py` beside `llms.txt` (`explore-code/build_graph.json`); read by
`tools/explore/visualise.py` and by distillation tools. Change only by bumping `schema` and updating
both scripts and their tests together. Compact JSON (no indentation), UTF-8.

```json
{
  "schema": "explore-build-graph-v1",
  "cut": "2026-12-05T01:36:02+00:00",
  "base": "https://ventusltd.github.io/cosmic/explore-code/",
  "topics":   [{"id": "cables", "title": "Cables and conductors", "sections": 39}],
  "repos":    [{"repo": "gridatlas", "commit": "<40 hex>", "license": "AGPL-3.0" | "MIT" | ... | "none found",
                "license_file": "LICENSE" | null, "citation": true | false,
                "readme_summary": "<best descriptive paragraph of the root README (readme_pick), plain text, <= 400 chars>" | "",
                "descriptor": "<one line>", "descriptor_provenance": "readme" | "code"}],
  "sections": [{"section": 1, "url": "s/0001.html", "topic": "cables", "repos": ["132kV"], "lines": 612,
                "title": "<plain-English page title>"}],
  "files": [{
    "id": 0,                              // index into this list; stable within one cut only
    "repo": "132kV", "path": "ohl/ohl_coordinates.py",
    "folder_hierarchy": ["132kV", "ohl"],
    "lang": "Python", "lines": 214,
    "section": 3, "block": 2,             // first section/block holding the file
    "title": "132kV Overhead Line (OHL) Coordinates",
    "achieves": "<what it achieves, one sentence, from evidence>" ,
    "why": "<why it matters, from what uses it>" | "",
    "context": "<nearest README summary for its folder; '' when that is the root README and its paragraph is weak>" | "",
    "essay_status": "human" | "readme_derived" | "auto",
    "stage": "ingest" | "transform" | "output" | "unknown",
    "imports": [12, 40],                  // file ids resolved inside the estate ("what it uses")
    "imports_external": ["numpy", "https://cdn..."],
    "dependents": [7],                    // file ids that import this file ("what uses it")
    "defines": ["coordsOf", "Line"],      // max 30
    "pure": true | false                  // no dom/network/storage/filesystem/process side effects found
  }]
}
```

Stage rule (deterministic, documented in build.py): a file that reads from network, files, storage or a
data source and defines no rendering is `ingest`; a file that touches the DOM, draws, renders or writes
outputs is `output`; a pure file (or one whose calls are only to estate files) is `transform`; otherwise
`unknown`. Evidence only; no guessing beyond these rules.

## v1 additions (owner request 2026-12-05 01:59: colour by function, show patterns, prepare dead-code rules)

Each file also carries:

- `role`: one functional category, deterministic from evidence (definitions, calls, imports, path words, Vedic match):
  `geodesy` (distances, bearings, coordinates, projections), `electrical` (voltage, current, power, cable, derating,
  impedance), `energy-data` (generation, prices, markets, REPD, pipelines), `ingest` (fetch, load, parse, read, decode),
  `transform` (pure maths, sorting, indexing, converting), `render` (DOM, canvas, WebGL, map drawing, HTML templates),
  `interaction` (events, input, navigation, routing), `storage` (localStorage, DuckDB, Parquet, files written),
  `test` (tests, assertions, smoke checks), `automation` (workflows, CI, build/release scripts), `docs-config`
  (config, manifests), `other`. Order of precedence documented in build.py.
- `pattern`: a stable pattern key so repeated logic shares a colour: the most specific shared defined name family
  (e.g. `distanceKm`), or, where available, a fingerprint/Modular Star family id; '' if unique.
- `entry`: true if the file is an entry point (an HTML page, a GitHub workflow, a Python file with `if __name__ ==
  "__main__"` or a CLI shebang, a package `main`/module referenced from an HTML `<script src>`).
- `reachable`: true if reachable from any entry point by following resolved `imports` (every edge kind, see
  "Edges" below); false otherwise. This is a candidate signal for future dead-code rules, never a deletion.

Top level also carries `roles`: [{"id": "geodesy", "title": "Geodesy and coordinates", "colour": "#xxxxxx"}] — the
single palette both the generator (colour stripes on section pages) and the visualiser use.

## Palette (owner request 2026-12-05 02:00: use the website and Pipeline News colour scheme)

Taken from globalgrid2050-homepage assets/versioned-homepage.css (--ink #fff, --muted #bbb, --line #333,
--green #66ccff, --cyan #00ffff) and Pipeline News 202611280922 (--bg #000, --panel #0b0e14, --accent #00ffff,
--solar #ffff00, --bess #ffae00, --off #0066ff, --ok #00ff88, --muted #a6adbb, --line #2f343d, plus #ff6666,
#ffd24a, #86e1d1, #aef7d1, #8d95a3 used there). Page chrome: background #000, panels #0b0e14, lines #2f343d,
text #fff, muted #a6adbb, links #66ccff, accent #00ffff.

| role | colour | source |
|---|---|---|
| geodesy | #00ffff | accent cyan |
| electrical | #ffae00 | Pipeline News BESS orange |
| energy-data | #ffff00 | Pipeline News solar yellow |
| ingest | #66ccff | site link blue |
| transform | #00ff88 | Pipeline News ok green |
| render | #ff6666 | Pipeline News alert red |
| interaction | #ffd24a | Pipeline News amber |
| storage | #86e1d1 | Pipeline News teal |
| test | #aef7d1 | Pipeline News mint |
| automation | #8d95a3 | Pipeline News slate |
| docs-config | #a6adbb | Pipeline News muted |
| other | #4c5a65 | Pipeline News dim |

Offshore blue #0066ff is reserved for highlights/selection outlines. Pattern mode may derive extra hues but
must stay on this black/cyan base.

## Name evidence and synopsis (owner request 2026-12-05: names are the strongest purpose signal)

Extra per-file fields (additive; readers must ignore fields they do not use):

- `title`: plain-English title from folder + file name (timestamps and extension dropped, abbreviation and
  spelling dictionaries; the raw `path` is never changed).
- `kind`: from name and extension: `page`, `test`, `workflow`, `style sheet`, `JavaScript module`, `script`,
  `TypeScript module`, `Python module`, `Python CLI`, `shell script`, `configuration`, ... Feeds `role` and `entry`.
- `name_words`: lower-case words of the folder and file names (timestamps/extension dropped, spelling corrected).
- `synopsis`: one or two sentences built deterministically from evidence (kind + subject, verb, data sources,
  layers/labels, domain nouns, where it is published); also the section page meta description.
- Since describe.py (2026-12-05): `synopsis` no longer repeats the title or ends with "Part of <repository>"; `achieves`
  may be '' when no purpose evidence exists (pages then say so).
- `achieves_provenance`: where `achieves` came from: `comment` | `code` (a VEDIC meaning matched by function
  name) | `readme` (file name + a README sentence naming it) | `name` (file name alone).

## Edges (owner request 2026-12-05: evidence-complete "what uses it")

`imports` / `dependents` keep their meaning (file ids, deduplicated) but now hold every resolved reference, of any
kind and across repositories. Added, all additive:

- per file `edge_kinds`: list of strings parallel to `imports` (`edge_kinds[k]` is the kind of the first evidence
  found for `imports[k]`).
- top level `edges`: `[[from_id, to_id, kind, via], ...]`, one row per distinct (from, to, kind); a pair may appear
  under several kinds.
- per file `mentions` / `mentioned_by`: file ids linked only by `comment-url` edges (an estate URL found only inside
  comments or docstrings). A mention is not a load: it is never in `imports`/`dependents`, never followed by
  reachability and never counted in "why it matters"; pages show "mentioned in <file> (comment link)".
- top level `edge_kinds`: `[{"id", "verb", "label", "evidence"}]` in this order (verb and label feed the "Used by"
  line on section pages, e.g. "loaded by <page> (script src)").

| kind | evidence |
|---|---|
| `import` | JS/TS static `import`/`export … from`; Python `import x`, `from x import y` (sibling folder, then repository root) |
| `python-relative` | `from . import x`, `from .x import y` |
| `sys-path` | Python import found only via a folder added by `sys.path.insert/append` (followable expressions only) |
| `require` | `require('./x')` |
| `dynamic-import` | `import('./x')` |
| `url-import-meta` | `new URL('./x', import.meta.url)` |
| `worker` | `new Worker`, `new SharedWorker`, `importScripts`, `serviceWorker.register` |
| `script-src` | `<script src>`, `el.src = "x.js"` |
| `stylesheet` | `<link rel=stylesheet href>`, CSS `@import` |
| `modulepreload` | `<link rel=modulepreload|preload|prefetch href>` |
| `import-map` | targets in `<script type=importmap>` |
| `iframe` | `<iframe src>`, `<frame src>` |
| `link` | `<a href>`, meta refresh, `location.href =`, `window.open(` to an estate page |
| `fetch` | `fetch('…')` of an estate file |
| `estate-url` | any other absolute URL into the estate (see below) |
| `comment-url` | an estate URL found only inside comments/docstrings (any language); in `edges` and `mentions` only, excluded from reachability |
| `script-call` | `python/node/bash x` in shell scripts; Python `subprocess`/`sys.executable`; `child_process`; script paths named in strings by a process-starting file |
| `workflow-run` | GitHub workflow `run:` lines (`python x.py`, `node x.mjs`, `bash x.sh`, `./x.sh`, `python -m mod`, globs, `"$VAR"` set to a script path), local `uses: ./…`, and test runners by their documented discovery rules (pytest, `python -m unittest [discover]`, `node --test`, `py_compile`) |

`via` says how the target was found: `''` the path as written; `url` an absolute estate URL; `index` a directory URL
resolved to `folder/index.html`; `pages-root` resolved against the repository's Pages root instead of the file's
folder; `family` the path names an older timestamped version and maps to the kept newest member; `duplicate` the
path holds a blob kept once elsewhere; `root` a script path from the repository root; `discover` collected by a test
runner; `glob` matched by a shell glob; `shell-dir` a `$HERE/x` path where HERE is the script's folder; `string` a
script path named in a string by a process-starting file. Several join with `+` (e.g. `url+family`).

Estate URLs map by repository + path: `https://ventusltd.github.io/<repo>/<path>`, a repository's CNAME host
(`https://globalgrid2050.com/<path>` -> `globalgrid2050`), `https://raw.githubusercontent.com/Ventusltd/<repo>/<ref>/<path>`
(also `refs/heads/<ref>`), `https://cdn.jsdelivr.net/gh/Ventusltd/<repo>@<ref>/<path>`,
`https://github.com/Ventusltd/<repo>/blob|raw/<ref>/<path>`. On github.io project sites a root-absolute `/<repo>/<path>`
names that repository. URLs containing template placeholders (`${…}`) are never guessed.

Entry points add: files a page loads (script, stylesheet, modulepreload, import map, worker), files a workflow
runs, files the Pages root index references, and npm `scripts` targets. Reachability is a breadth-first walk over
every edge kind. Unreached means no resolvable reference was found; blind spots are paths built at run time,
manifest-driven loading (JSON), shell loops over file lists and prose mentions.

## Agent ingestion fields (owner brief 2026-12-05: semantic and commercial understanding)

All additive; `schema` stays `explore-build-graph-v1`. Rules live in `agentdocs.py` (docstring and tables) and are
summarised in the build.py docstring; any rule change bumps top-level `rules_version` (now `explore-agent-rules-v1`).
Every value comes from a fixed rule over evidence the build already has; `unknown` or an empty list means no
evidence was found, never "none exists".

Top level adds `rules_version`, `domain_stages` ([{"id", "title", "meaning"}], meanings from the owner's brief),
`commercial_users`, `canonical_statuses`, `provenance_confidence` (`["human", "comment", "code", "readme", "name"]`,
highest first), `repos[].core` (in CORE_REPOS) and `journeys` (below).

Per file:

```json
{
  "published": "https://globalgrid2050.com/..." | "",
  "domain_stage": "upstream_foresight" | "site_feasibility" | "sub33kv_design" | "hv_procurement" |
                  "field_execution" | "agent_infra" | "experimental" | "unknown",
  "domain_stage_evidence": "path word 'cable'" | "repository name word 'satnav'" | "voltage levels ..." | "topic 'cables'" | "",
  "commercial_user": ["IPP_developer", "EPC_contractor", "ICP_grid_engineer", "landowner_planner", "procurement_buyer", "ai_agent"],
  "data_contracts": {"in": ["data source: UK Power Networks open data", "GeoJSON file 132kv_ohl.geojson"],
                     "out": ["interactive map", "CSV file routes.csv"],
                     "crs": ["OSGB36 / EPSG:27700 (British National Grid)", "WGS84 / EPSG:4326"],
                     "voltages": ["132kV", "11kV/400V"]},
  "canonical_status": "production_core" | "supporting_data" | "duplicate_candidate" | "unreached_review" | "unknown",
  "duplicate_of": 123 | null,
  "four_part": {"does": "...", "why": "...", "io": "...", "impact": "..."},   // keys omitted when no evidence
  "signatures": ["export haversine(a, b)", "class Route", "size(cable, length=1.0)"],
  "reached_from_entries": 3
}
```

`data_contracts` carries two keys beyond the brief's `in`/`out`: `crs` and `voltages` are not directional (the code
names them; it does not say whether it reads or writes in them), so they are listed separately rather than guessed.

| field | rule (first match wins where ordered) |
|---|---|
| `domain_stage` | 1 path words vs STAGE_WORDS in the order experimental, agent_infra, hv_procurement, field_execution, site_feasibility, sub33kv_design, upstream_foresight; 2 repository name words, same order; 3 voltages: all >= 132kV upstream_foresight, all <= 33kV sub33kv_design; 4 topic: agents-ai agent_infra, grid-network/markets-data upstream_foresight, solar-storage/cables sub33kv_design, maps-gis site_feasibility; 5 unknown |
| `commercial_user` | users of the stage (upstream_foresight: IPP_developer, ICP_grid_engineer; site_feasibility: IPP_developer, landowner_planner; sub33kv_design: EPC_contractor, ICP_grid_engineer; hv_procurement: procurement_buyer, EPC_contractor; field_execution: EPC_contractor, landowner_planner; agent_infra: ai_agent; experimental/unknown: none) plus users whose USER_WORDS occur in repository or path words; canonical order |
| `data_contracts.in` | data sources named by URL (only if the file reads/fetches); data files named in code (GeoJSON, CSV, Parquet, PMTiles, Excel, GeoPackage, KML, GPX, GeoTIFF, LAS/LAZ, Shapefile) not on a write line; storage reads; DuckDB/SQLite; form fields; file picker; command-line arguments |
| `data_contracts.out` | data files named on a write line; named downloads; storage writes; web page (kind page); interactive map; WebGL/WebGPU, canvas or SVG drawing; figure; GitHub Pages deployment; commits pushed |
| `data_contracts.crs` | epsg:27700, osgb, osgb36, british national grid, bng, or easting+northing -> OSGB36 / EPSG:27700; epsg:4326, wgs84 -> WGS84 / EPSG:4326; epsg:3857/900913, web mercator; etrs89/epsg:4258; utm zone/epsg:326NN. Latitude/longitude alone is not evidence of a datum |
| `data_contracts.voltages` | kV levels (1-3 digits, optional decimal, optional /NNNV) and 230/400/415/690/1000/1500 V written in code or path, highest first, max 8 |
| `canonical_status` | production_core: reachable, repo in CORE_REPOS, entry or has dependents. duplicate_candidate: same text ignoring whitespace/blank lines (>= 5 lines), or same `pattern` + same set of >= 2 defined names + lines within 25% of the kept member; kept member = first by production_core, reachable, entry, dependents, newest path stamp, lines, lowest id; never a production_core file. unreached_review: not reachable. supporting_data: reachable and repository name word `data` or role energy-data/storage. Else unknown |
| `four_part` | does: synopsis verb + elements, definitions, external libraries, side effects. why: stage meaning (not for unknown), domain terms (substations, cables, voltages ...), README sentence naming the file. io: data_contracts in words. impact: direct dependents and the entry points reaching the file (titles, published URLs); for entry points, where published |
| `signatures` | `def`/`class` (Python), `function`, `const f = (...) =>`, `class`, methods (JavaScript family, HTML scripts), `name() {` (shell); parameter text as written, comments dropped, <= 120 characters; `export` prefix only for JavaScript `export` statements; max 40, exported first |

Neither `duplicate_candidate` nor `unreached_review` is a reason to delete: both mean a person reviews first.

These labels (`domain_stage`, `commercial_user`, `canonical_status`) are rule-based first approximations from code and
path evidence under the rules above (`rules_version`), not observed facts; llms.txt and section pages say so and link here.

Size (2026-12-05): in `four_part.why` the stage meaning, identical for every file of a stage, is written as
"(meaning: see domain_stages)" and is read from top-level `domain_stages[].meaning`; section pages and text shards keep
the full sentence. No field was removed. The JSON is already compact (no indentation, `ensure_ascii=False`).

Repositories (2026-12-05) also carry `descriptor` (one line on what the repository is) and `descriptor_provenance`:
`readme` when a root README paragraph passes the descriptor score (`readme_pick` / `README_THRESHOLD` in build.py),
otherwise `code` (aggregated from its files' evidence). `readme_summary` is that chosen paragraph, or '' when it is weak.

`journeys`: the four journeys named in the owner's brief.

```json
{"id": "a", "title": "Journey A: Substation-to-Site Feasibility", "url": "journeys/a.html", "shard": "llms-journey-a.txt",
 "source": "named in Ventus Ltd's brief",
 "steps": [{"label": "GridAtlas", "found": true,
            "locations": [{"repo": "gridatlas", "folder": "", "evidence": "repository name" | "homepage launch link" |
                           "repository name (contains the label words)" | "folder name", "detail": "...", "files": 575,
                           "target": 12 | null}],
            "entry_files": [12, 40], "key_files": [7]}],
 "links": [{"from": "PipelineNews", "to": "GridAtlas", "adjacent": true, "count": 11, "edges": [[from_id, to_id, kind]]}]}
```

Step lookup order: repository name (label words = repository words, stop words dropped, or the same letters run
together); a launch link on the GlobalGrid2050 homepage whose text after Open/Read/Enter/the equals the label
(address resolved like any estate URL); when no repository name matched, repositories whose words contain the label's,
then folders whose words with the repository's contain the label's (shallowest depth). Unfound steps have
`found: false` and empty `locations`. `links` lists every adjacent pair (count 0 = "no direct code link found") and
non-adjacent pairs only where edges exist.

## Agent text files

`llms.txt` (routing index, < 15k tokens), `llms-<topic>.txt`, `llms-repo-<core repo>.txt`, `llms-journey-<id>.txt`
(plain Markdown; one `### <title>` block per file with Source = `https://github.com/Ventusltd/<repo>/blob/<commit>/<path>#L1-L<n>`),
`llms-full.txt` (every file; or `llms-full-index.txt` when it would pass 25 MB). Shards over 5 MB split into
`-01`, `-02` ... with the unsplit name as an index. All are listed in `sitemap-agents.xml`.
