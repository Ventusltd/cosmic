#!/usr/bin/env python3
r"""tools/explore/build.py - Explore Code: the GlobalGrid2050 code estate as readable, linked web pages.

Run by .github/workflows/explore-code.yml on GitHub's machine. Nothing it writes is committed: the
pages and tables are published straight to GitHub Pages, so the repository does not grow.

  1. Read every public Ventusltd repository at its HEAD commit (one clone each, under --src).
  2. Code files only; no vendored, minified, binary or over-1 MB files.
  3. Unique: each git blob once, and only the newest of each family of timestamped versions
     (paths equal once 20YYMMDD[hhmm] stamps are masked).
  4. Anything matching a non-public repository digest (Kuiper's check_proof.leaks) is left out.
  5. Sorted by topic, repository and path, cut into sections of --min to --max lines.
  6. Each section is one static page with its code as plain text, so Gemini and other agents can
     read it with no script. Every file block is keyed repo@commit path:from-to with its blob SHA
     and a link to GitHub at those lines.
  7. Each file gets a VEDIC statement (docs/VEDIC-LANGUAGE.md in vedic-): What it achieves, Why it
     matters, Application, Uses, Used by, Produces, Cannot conclude, Evidence, State. It is a static
     reading and says so.
  8. The journey is computed, not designed: breadcrumbs ("Part of: topic / repository / folder /
     essay"), previous/next, imports and imported-by, every definition linked to the dictionary,
     topic and repository pages linking down, every page linking back up.
  9. Parquet tables (code, files, sections, words) are the compact master copy. search.html runs
     DuckDB in the browser against code.parquet: full-text search with no search algorithm to tune.

Context, in strict priority (top of each page, above the code):
  Tier 1  Human essays (--essays, default the cosmic repository's essays/ folder; see essays/README.md):
          essays/<repo>/index.md (the repository page), essays/<repo>/<folder path>.md (that folder and
          below) and essays/<repo>/<file path>.essay.md (one file). Optional front matter "title:".
          Rendered as written, labelled "Written by people"; essay_status = human. Never generated.
  Tier 2  Plain-English titles from folder + file name (title_of: timestamps and extensions dropped,
          an abbreviation dictionary, OHL -> "Overhead Line (OHL)" on first use), and the nearest
          README (README*, .md/.txt/none, case-insensitive) walking up from the file's folder to the
          repository root: its summary (readme_pick: the first paragraph, in reading order, whose
          descriptor score reaches README_THRESHOLD, else the best-scoring one; badges/headings/lists/
          tables skipped, markdown stripped, <= 400 characters; process records, policies, session logs,
          change logs, instructions to agents, dated or hashed records rejected; see readme_score) is
          shown once per folder per page as "Environment and domain context"; essay_status =
          readme_derived. A root README whose chosen paragraph scores below README_THRESHOLD is not
          shown as context, and the repository descriptor then comes from its files' evidence
          (provenance code). Essays under essays/drafts/ or with status: draft are never loaded.
  Tier 3  Per file, the synopsis (describe.py; when no data source or verb-and-object evidence exists,
          describe.code_facts adds what the code computes: verb-led defined names, recognised formulas,
          drawing calls, form inputs and units), "What it achieves" (first of: a matching VEDIC dictionary meaning, the file's own
          leading comment, the names it defines) and "Why it matters" (built only from the files that
          import it). Otherwise essay_status = auto. Nothing is invented: absent evidence says so.

Licences come only from the text of a LICENSE/LICENCE/COPYING file at the repository root, matched on
SPDX-identifying phrases (license_of); anything else is "other (see LICENSE)", and no file is "none
found" plus a WARNING line in the build log. CITATION.cff presence is reported per repository.

Side effects (effects_of) are regular expressions over the file text, by kind: dom, network, storage,
filesystem, process. HTML/CSS count as dom; shell, PowerShell, batch and workflow files as process.
A file with none is "pure".

Stage rule (build_graph.json "stage", deterministic, evidence only):
  output     touches the DOM, draws, renders, or writes outputs (files, Parquet, figures);
  ingest     otherwise, reads from network, files, storage or a data source;
  transform  otherwise, pure (no side effects; its calls go only to its own code, estate files or
             libraries) and defines at least one function or class;
  unknown    everything else (e.g. process-only scripts, data-only config).

Role rule (one of ROLES, first match wins, in this order of precedence):
  1 test         path words test/tests/spec/smoke, test_*.py, *_test.*, *.test.*, *.spec.*
  2 automation   .github/ files, shell/PowerShell/batch, path words ci/workflow/deploy/release
  3 docs-config  TOML, non-workflow YAML, file names config/settings/manifest
  4 geodesy / electrical / energy-data   domain keyword score >= 2, from the words of defined names
                 (1 each), the file name (2 each) and any matched VEDIC meaning (2 each); highest
                 wins, ties in that order
  5 render / interaction   HTML/CSS, or DOM/drawing evidence: interaction when event-handling
                 matches outnumber drawing matches, otherwise render
  6 storage      storage effects or file writes
  7 ingest       network or file reads, or a defined name starting fetch/load/parse/read/decode
  8 transform    pure and defines something
  9 other
Pattern: the most specific defined-name family (name minus trailing version digits, >= 5 characters,
not a generic name) shared by 2..100 files; fewest files wins, then longest name; '' if none.
Edges ("what it uses" / "what uses it"; refs_of finds references, Resolver maps them to estate files, any
repository). Each edge is one of EDGE_KINDS, read over the whole file:
  import            JS/TS static import / export-from; Python import and from-import (sibling, then repository root)
  python-relative   from . import x, from .x import y (package-relative; names tried as submodules)
  sys-path          a Python import found only through a folder added by sys.path.insert/append, where the
                    expression can be followed (HERE, Path(__file__).resolve().parents[1] / "x", os.path.join(...))
  require / dynamic-import / url-import-meta   require('./x'), import('./x'), new URL('./x', import.meta.url)
  worker            new Worker / SharedWorker, importScripts, serviceWorker.register
  script-src        <script src>, el.src = "x.js"
  stylesheet        <link rel=stylesheet href>, CSS @import
  modulepreload     <link rel=modulepreload|preload|prefetch href>
  import-map        targets in <script type=importmap>
  iframe            <iframe src>, <frame src>
  link              <a href>, meta refresh, location.href = / window.open( (same-site pages only resolve)
  fetch             fetch('...') of an estate file (relative path or estate URL)
  estate-url        any other absolute URL into the estate: https://ventusltd.github.io/<repo>/<path>, a CNAME host
                    (https://globalgrid2050.com/<path> -> globalgrid2050), raw.githubusercontent.com/Ventusltd/<repo>/<ref>/
                    <path>, cdn.jsdelivr.net/gh/Ventusltd/<repo>@<ref>/<path>, github.com/Ventusltd/<repo>/blob|raw/<ref>/<path>
  script-call       python/node/bash x in shell scripts, Python subprocess, child_process, sys.executable; in a file that
                    starts processes, a string literal naming a repository script; package.json scripts (entry points)
  workflow-run      GitHub workflow lines: python x.py, node x.mjs, bash x.sh, ./x.sh, python -m pkg.mod, globs
                    (node tools/*/proof.mjs), "$VAR" set to a script path, local uses: ./action, and test runners by
                    their documented discovery rules (pytest: test_*.py, *_test.py, conftest.py; python -m unittest
                    [discover -s DIR -p PAT]; node --test: *.test.js, test-*.js, test/ folders; py_compile files)
Resolution, in order: the path as written (relative to the file; for pages also root-absolute, where /<repo>/ on a
github.io project site names that repository); a directory URL (folder/ -> folder/index.html, via "index"); for
document-relative kinds, the repository's Pages root (repo root, or docs/ when only docs/index.html exists; via
"pages-root"); an older timestamped version maps to the kept newest member of its family (via "family"); a path whose
blob was kept once elsewhere maps to that copy (via "duplicate"). Script paths are tried from the repository root,
then cd / working-directory folders, then the file's folder. Each edge records via; build_graph.json carries
per-file "edge_kinds" (parallel to "imports") and a top-level "edges" list (GRAPH-CONTRACT.md, "Edges").
Entry points: HTML pages, GitHub workflows, Python with `if __name__ == "__main__"`, shebang scripts, package.json
main/bin/exports targets and npm script targets, files a page loads (<script src>, stylesheet, modulepreload,
import map, worker), files a workflow runs, and files the Pages root index references. "Reachable" is a
breadth-first walk from entry points over every edge kind. Unreached means no resolvable reference was found; it is
a candidate signal for review, never a reason to delete. Known blind spots: paths built at run time (string
concatenation, template literals, manifests in JSON), loops over file lists in shell, and prose mentions.

Agent ingestion (owner brief 2026-12-05; agentdocs.py holds the tables, RULES_VERSION in build_graph.json
"rules_version"; GRAPH-CONTRACT.md "Agent ingestion fields"). Evidence only; `unknown` / empty when absent:
  domain_stage      first of: (1) path words against STAGE_WORDS, stages tried in the order experimental, agent_infra,
                    hv_procurement, field_execution, site_feasibility, sub33kv_design, upstream_foresight; (2) the same
                    over repository name words; (3) voltages in the code: all >= 132kV -> upstream_foresight, all <= 33kV
                    -> sub33kv_design; (4) topic: agents-ai -> agent_infra, grid-network / markets-data ->
                    upstream_foresight, solar-storage / cables -> sub33kv_design, maps-gis -> site_feasibility;
                    (5) unknown. domain_stage_evidence names the rule and word.
  commercial_user   STAGE_USERS of the stage (upstream_foresight: IPP_developer, ICP_grid_engineer; site_feasibility:
                    IPP_developer, landowner_planner; sub33kv_design: EPC_contractor, ICP_grid_engineer; hv_procurement:
                    procurement_buyer, EPC_contractor; field_execution: EPC_contractor, landowner_planner; agent_infra:
                    ai_agent; experimental / unknown: none) plus any user whose USER_WORDS occur in repository or path words.
  data_contracts    {"in", "out", "crs", "voltages"}: in = data sources named by URL (only when the file reads or fetches),
                    data files named in code but not on a write line, browser storage reads, DuckDB / SQLite, form
                    fields, file pickers, command-line arguments; out = data files named on a write line, named downloads,
                    storage writes, web page, interactive map, canvas / WebGL / SVG drawing, figures, GitHub Pages
                    deployment, commits pushed; crs = OSGB36 / EPSG:27700 (epsg:27700, osgb, osgb36, british national
                    grid, bng, easting + northing), WGS84 / EPSG:4326, Web Mercator / EPSG:3857, ETRS89, UTM, each only when
                    written in the code; voltages = kV and V levels written in code or path, highest first.
  canonical_status  production_core (reachable, in CORE_REPOS, entry point or has dependents) > duplicate_candidate
                    (same text ignoring whitespace, >= 5 lines; or same pattern + same >= 2 defined names + lines within
                    25%, as a kept member chosen by production_core, reachable, entry, dependents, newest stamp, lines,
                    id; duplicate_of names it) > unreached_review (not reachable) > supporting_data (reachable, repository
                    name word "data" or role energy-data / storage) > unknown. None of these is a reason to delete.
  four-part block   What it does (verb, elements, definitions, libraries, side effects), Why it exists in the grid
                    workflow (stage meaning from the brief, domain terms, a README sentence naming the file), Inputs &
                    outputs (data_contracts in words), Downstream impact (dependents and the entry points that reach the
                    file, with published addresses). Each part is omitted when it has no evidence. Shown on section pages
                    above the statement, and in the shards.
  signatures        function / class / method names with their parameter text from the code (Python, JavaScript family,
                    shell); JavaScript exports from `export` statements only.
  llms.txt          routing index (< 15k tokens, about characters / 4): Ventus Ltd's stated mission (brief facts only,
                    attributed), CORE_REPOS with "Start here" (repository page + one entry point: a homepage launch
                    button into the repository, Pages root first; else the Pages root page; else the published entry
                    point reaching most files; else any entry point reaching most files),
                    topic hubs (HTML + text shard), journeys, Agent Navigation Protocol, shard list, licences.
  shards            llms-<topic>.txt, llms-repo-<core repo>.txt, llms-journey-<a..d>.txt: per file title, synopsis,
                    achieves, four-part block, signatures, VEDIC, labels, data contracts, edges, GitHub commit#L URL.
                    Over 5 MB a shard splits into -01, -02 ... and the unsplit name becomes an index of the parts.
                    llms-full.txt (every file) is written when under 25 MB, otherwise llms-full-index.txt.
  journeys          the four journeys named in the brief; each step found by repository name, a GlobalGrid2050 homepage
                    launch link, a repository containing the label words, or a folder name (agentdocs docstring); steps
                    not found say "not found in the public estate"; links between steps are resolved edges only.

Usage: python tools/explore/build.py --src CLONES --out _site/explore-code --base https://.../explore-code/
"""
import argparse
import collections
import datetime
import fnmatch
import html
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import describe  # noqa: E402  natural descriptions (DESCRIBE-REVIEW.md)
import agentdocs  # noqa: E402  agent ingestion fields, shards and journeys (GRAPH-CONTRACT.md)

E = html.escape
EXT = re.compile(r'\.(py|js|mjs|cjs|ts|tsx|jsx|html|htm|css|sh|ps1|bat|yml|yaml|sql|rs|go|c|cc|cpp|h|hpp|'
                 r'java|kt|swift|rb|php|r|jl|lua|toml|glsl|wgsl|vue|svelte)$', re.I)
SKIP = re.compile(r'(^|/)(node_modules|vendor|third_party|dist|build|\.git)/|\.min\.(js|css)$', re.I)
STAMP = re.compile(r'(?<!\d)(20\d{6}(?:T?\d{4,6}Z?)?)(?!\d)')
LANG = {'py': 'Python', 'js': 'JavaScript', 'mjs': 'JavaScript', 'cjs': 'JavaScript', 'ts': 'TypeScript',
        'tsx': 'TypeScript', 'jsx': 'JavaScript', 'html': 'HTML', 'htm': 'HTML', 'css': 'CSS', 'sh': 'Shell',
        'ps1': 'PowerShell', 'bat': 'Batch', 'yml': 'YAML', 'yaml': 'YAML', 'sql': 'SQL', 'toml': 'TOML'}
LINE_CAP = 400  # characters shown per line on a page; the Parquet table and GitHub keep every line whole
JSX = ('js', 'mjs', 'cjs', 'ts', 'tsx', 'jsx', 'html', 'htm', 'vue', 'svelte')
SITE = 'GlobalGrid2050 Explore Code'
AUTHOR = 'Ventus Ltd — GlobalGrid2050'
# Topics are assigned from whole words of the repository name and path (camelCase, snake_case and
# kebab-case split), first match wins, so "star" never matches "start". A word matches a keyword when it
# equals it, or, for keywords of 5+ letters, starts with it ("cables", "substations"). Order matters.
TOPICS = [
    ('cables', 'Cables and conductors', 'Sizing, derating, geometry and prices of AC and DC cables.',
     'cable conductor derating copper aluminium aluminum trench drill 132kv 33kv 11kv ampacity'),
    ('solar-storage', 'Solar and storage design', 'Solar PV layout, strings, battery storage and site design.',
     'solar pv bess battery inverter repower repowering floating panel panels irradiance yield array'),
    ('grid-network', 'Grid network and substations', 'Substations, network topology, single-line diagrams and connections.',
     'substation sld topology network dno tso interconnector interconnectors transformer feeder faraday ukpn ssen voltage busbar switchgear'),
    ('maps-gis', 'Maps, GIS and field navigation', 'Maps, geodesy, LiDAR, terrain and SatNav field journeys.',
     'atlas gridatlas satnav gis geo geodesy geojson lidar terrain map maps maplibre survey gps route routing walk soil tiles osm'),
    ('markets-data', 'Electricity markets and data pipelines', 'Generation, prices, project pipelines and news data.',
     'market markets price prices tracking generation elexon bmrs pipeline pipelinenews repd news datacentre datacentres federation registry companies dashboard energy'),
    ('kuiper-cosmos', 'Kuiper, cosmos and drawing engines', 'The code universe, wafers, stars and drawing engines.',
     'kuiper cosmic cosmos wafer galaxy galaxies star stars universe belt particle graphics drawing elements periodic stones trillion quantum'),
    ('agents-ai', 'AI agents and coordination', 'Agent start points, neural links, spiders, Vedic and Gemini bridges.',
     'agent agents neural spider spiders vedic gemini claude chatgpt codex llm prompt session sessions crawler teleprinter tokens'),
    ('automation', 'Automation and CI', 'GitHub workflows, checks, tests and build tooling.',
     'github workflow workflows test tests ci check checks proof tools scripts automation build'),
    ('web-apps', 'Websites and apps', 'Homepages, interfaces and the remaining applications.', ''),
]
# One palette for the site and the visualiser (GRAPH-CONTRACT.md "Palette": homepage + Pipeline News).
ROLES = [
    ('geodesy', 'Geodesy and coordinates', '#00ffff'),
    ('electrical', 'Electrical engineering', '#ffae00'),
    ('energy-data', 'Energy data and markets', '#ffff00'),
    ('ingest', 'Ingest (fetch, load, parse)', '#66ccff'),
    ('transform', 'Transform (pure maths and conversion)', '#00ff88'),
    ('render', 'Render (DOM, canvas, maps, HTML)', '#ff6666'),
    ('interaction', 'Interaction (events, input, navigation)', '#ffd24a'),
    ('storage', 'Storage (browser, DuckDB, files written)', '#86e1d1'),
    ('test', 'Tests and checks', '#aef7d1'),
    ('automation', 'Automation and CI', '#8d95a3'),
    ('docs-config', 'Configuration and manifests', '#a6adbb'),
    ('other', 'Other', '#4c5a65'),
]
ROLE_TITLE = {k: t for k, t, c in ROLES}
# Owner-curated (editable): the repositories shown first on the index as core production engines.
CORE_REPOS = ['gridatlas', 'ventus-grid-engine', 'globalgrid2050', 'satnav',
              'solar-electrical-topology-analysis-engine-text-based', 'pipelinenews']
ROLE_COLOUR = {k: c for k, t, c in ROLES}
# Generator version (rapid-ship swarm 2026-12-05): bump on every output change; recorded in build_graph.json and
# each page's <meta name="generator">. History: tools/explore/CHANGELOG.md.
GENERATOR_VERSION = '2.1.0'
# Owner-pending one-paragraph descriptors for the core engines: the first paragraph of LEDGER-41's "What this is"
# drafts (/tmp/vk/11/<repo>/ABOUT.md), written by an AI assistant from evidence. They are DRAFTS awaiting owner
# approval: shown with that label, recorded as descriptor_provenance "core_hook_draft" in build_graph.json, and
# always overridden by a human essay (essays/<repo>/index.md). The owner approves by moving a text into an essay or
# by changing CORE_HOOKS_STATUS to 'owner_approved'.
CORE_HOOKS_STATUS = 'draft_awaiting_owner_approval'
CORE_HOOKS_SOURCE = 'LEDGER-41 "What this is" drafts (AI-assisted, from evidence), 2026-12-05'
CORE_HOOKS = {
    'gridatlas':
        'GridAtlas is an open-source browser map of UK renewable energy projects and the electricity grid around them, published at https://ventusltd.github.io/gridatlas/. It compiles the official DESNZ Renewable Energy Planning Database (REPD) into a searchable registry with project addresses and postcodes, and draws transmission circuits and substations beside it.',
    'ventus-grid-engine':
        "Ventus Grid Engine is the calculation library for GlobalGrid2050's grid tools, taken out of GridAtlas and Pipeline News, which had each grown their own copies. It holds the distance, area and nearest-substation mathematics and the deep-link contract between the two applications, once each and checked by proofs. Its home page is published at https://ventusltd.github.io/ventus-grid-engine/.",
    'globalgrid2050':
        "GlobalGrid2050 is the repository that publishes globalgrid2050.com, Ventus Ltd's open website for electricity infrastructure, through GitHub Pages. It holds the site's public pages and historical tools, which process their data in the browser: maps of UK renewable projects from the Renewable Energy Planning Database, engineering estimators and design sandboxes.",
    'satnav':
        "SatNav is GlobalGrid2050's open-source project for reaching UK electricity infrastructure on and off road: substations, projects and powerlines. It is a development preview, published at https://ventusltd.github.io/satnav/scope/, and the part available for testing is a GPS field compass for mobile devices.",
    'solar-electrical-topology-analysis-engine-text-based':
        'The Solar Electrical Topology Analysis Engine is an open-source, text-based engine that models the DC electrical network of a solar PV plant from its physical geometry and electrical parameters. Its browser workbenches are published at https://ventusltd.github.io/solar-electrical-topology-analysis-engine-text-based/.',
    'pipelinenews':
        "PipelineNews is GlobalGrid2050's UK renewables pipeline application. It presents solar, battery storage and wind projects from the official DESNZ Renewable Energy Planning Database (REPD) as a filterable register, with daily project news and sector intelligence beside it, and lets readers export the register as CSV.",
}
# Repository pages (phone first, agent reading review 2026-12-05): above this many main-view files the folder lists
# give names only (the synopsis is on each section page); more sections than SECTION_FOLD go behind a fold.
REPO_SYNOPSIS_MAX = 300
SECTION_FOLD = 12
# Opens a folded <details> when the address names it (#d-<folder>), so breadcrumb links still land on the folder.
FOLD_OPEN_JS = ('<script>(function(){function o(){var h=location.hash.slice(1),d=h&&document.getElementById(h);'
                'if(d&&d.tagName==="DETAILS"){d.open=true;d.scrollIntoView();}}addEventListener("hashchange",o);o();})();</script>')
# Self-hosted DuckDB-WASM for search.html (contract agreed with SWARM-SHIP / KEEL-84): the workflow or ship.py places
# these files under <out>/vendor/duckdb/ after build.py; search.html probes VERSION and falls back to jsDelivr, then
# to the Topics and Words pages. duckdb-browser.mjs is the esbuild bundle of dist/duckdb-browser.mjs + apache-arrow.
DUCKDB_VERSION = '1.29.0'
DUCKDB_PATH = 'vendor/duckdb/'
DUCKDB_FILES = ('duckdb-browser.mjs', 'duckdb-eh.wasm', 'duckdb-browser-eh.worker.js', 'duckdb-mvp.wasm',
                'duckdb-browser-mvp.worker.js', 'VERSION')
# The parquet extension DuckDB loads on first read_parquet (core v1.1.1 inside duckdb-wasm 1.29.0), self-hosted from
# https://extensions.duckdb.org/v1.1.1/<variant>/parquet.duckdb_extension.wasm; absent -> DuckDB fetches it from there.
DUCKDB_EXT = ('ext/v1.1.1/wasm_eh/parquet.duckdb_extension.wasm', 'ext/v1.1.1/wasm_mvp/parquet.duckdb_extension.wasm')
# Honest framing of the commercial labels (owner review 2026-12-05): shown on section pages and in llms.txt.
RULES_URL = ('https://github.com/Ventusltd/cosmic/blob/main/tools/explore/GRAPH-CONTRACT.md'
             '#agent-ingestion-fields-owner-brief-2026-12-05-semantic-and-commercial-understanding')
LABELS_NOTE = ('domain_stage, commercial_user and canonical_status are rule-based first approximations from code and path '
               'evidence (rules %s), not observed facts')


def words_of(s):
    s = re.sub(r'([a-z0-9])([A-Z])', r'\1 \2', s)
    return [w for w in re.split(r'[^a-z0-9]+', s.lower()) if w]


TOPIC_RX = [(k, t, d, set(kw.split())) for k, t, d, kw in TOPICS]

JS_DEF = [(re.compile(r'^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)'), 'function'),
          (re.compile(r'^\s*(?:export\s+)?(?:default\s+)?class\s+([A-Za-z_$][\w$]*)'), 'class'),
          (re.compile(r'^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?'
                      r'(?:function\b|\([^)]*\)\s*=>|[A-Za-z_$][\w$]*\s*=>)'), 'function')]
PY_DEF = [(re.compile(r'^\s*(?:async\s+)?def\s+([A-Za-z_]\w*)'), 'function'),
          (re.compile(r'^\s*class\s+([A-Za-z_]\w*)'), 'class')]
SH_DEF = [(re.compile(r'^\s*(?:function\s+)?([A-Za-z_][\w-]*)\s*\(\)\s*\{'), 'function')]
YML_DEF = [(re.compile(r'^name:\s*["\']?([^"\'#\n]{2,80})'), 'workflow')]
JS_EXPORT = re.compile(r'^\s*export\s+(?:default\s+)?(?:async\s+)?(?:function\s*\*?|class|const|let|var)\s+([A-Za-z_$][\w$]*)')


def git(d, *a, binary=False):
    r = subprocess.run(['git', '-C', d] + list(a), capture_output=True)
    return r.stdout if binary else r.stdout.decode('utf-8', 'replace').strip()


def ext(path):
    return path.rsplit('.', 1)[-1].lower() if '.' in path.rsplit('/', 1)[-1] else ''


def slug(s):
    return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-') or 'x'


def load_leaks(kuiper_tools):
    if kuiper_tools and os.path.isfile(os.path.join(kuiper_tools, 'check_proof.py')):
        sys.path.insert(0, kuiper_tools)
        from check_proof import leaks
        return leaks
    print('WARNING: Kuiper check_proof not found; non-public digest check skipped', file=sys.stderr)
    return lambda text: 0


# ---------------------------------------------------------------- titles (Tier 2)
# Abbreviations: (shown form, expansion or None). Expanded on first use in a title: "Overhead Line (OHL)".
TERMS = {
    'ohl': ('OHL', 'Overhead Line'), 'sld': ('SLD', 'Single-Line Diagram'),
    'bess': ('BESS', 'Battery Energy Storage System'), 'pv': ('PV', 'Photovoltaic'),
    'dno': ('DNO', 'Distribution Network Operator'), 'tso': ('TSO', 'Transmission System Operator'),
    'repd': ('REPD', 'Renewable Energy Planning Database'), 'ugc': ('UGC', 'Underground Cable'),
}
for _w in ('gis ukpn ssen hv lv mv ac dc api csv json ui ci ux html css js url uk gb gpu ai llm svg pdf kml osm '
           'bmrs id cli http https sql xml dem dtm dsm crs wgs84 osgb utm rgb mcp ip mac cvaa dpu iso iec bs '
           'npm pr qa cd os neso cfd ppa ev cad bom').split():
    TERMS[_w] = (_w.upper(), None)
for _w in ('LiDAR SatNav GridAtlas Kuiper GeoJSON WebGL DuckDB GitHub MapLibre Elexon JavaScript TypeScript '
           'GlobalGrid2050 OpenStreetMap PipelineNews Parquet WebGPU Leaflet ChatGPT Gemini Claude Codex Vedic').split():
    TERMS[_w.lower()] = (_w, None)
TERMS['vedic'] = ('VEDIC', None)
UNITS = {'v': 'V', 'kv': 'kV', 'va': 'VA', 'kva': 'kVA', 'mva': 'MVA', 'w': 'W', 'kw': 'kW', 'mw': 'MW', 'gw': 'GW',
         'wh': 'Wh', 'kwh': 'kWh', 'mwh': 'MWh', 'gwh': 'GWh', 'km': 'km', 'mm': 'mm', 'mm2': 'mm²', 'hz': 'Hz'}
UNIT_RX = re.compile(r'^(\d+(?:\.\d+)?)(%s)$' % '|'.join(sorted(UNITS, key=len, reverse=True)), re.I)
SMALL = {'of', 'and', 'to', 'for', 'in', 'on', 'the', 'a', 'an', 'by', 'with', 'or', 'at', 'from', 'vs'}
GENERIC_DIRS = {'src', 'lib', 'libs', 'js', 'css', 'scripts', 'script', 'tools', 'tool', 'app', 'apps', 'public',
                'static', 'assets', 'asset', 'docs', 'doc', '.github', 'github', 'workflows', 'components', 'component',
                'utils', 'util', 'modules', 'module', 'pages', 'page', 'core', 'common', 'shared', 'www', 'web',
                'site', 'code', 'source', 'sources', 'bin', 'includes', 'inc', 'helpers', 'styles', 'style',
                'frontend', 'backend', 'server', 'client', 'files', 'misc', 'main'}


def _tokens(s):
    """Plain-English word tokens of a path component: (shown, expansion or None)."""
    s = STAMP.sub(' ', s)
    out = []
    for raw in re.split(r'[_\-\s./()\[\]+,]+', s):
        if not raw or (raw.isdigit() and len(raw) >= 6) or re.match(r'^[0-9a-f]{12,}$', raw, re.I):
            continue  # timestamps, long numbers and commit hashes say nothing about purpose
        lo = raw.lower()
        if lo in TERMS:
            out.append(TERMS[lo])
            continue
        m = UNIT_RX.match(raw)
        if m:
            out.append((m.group(1) + UNITS[m.group(2).lower()], None))
            continue
        sub = re.sub(r'([a-z])([A-Z])', r'\1 \2', raw)
        sub = re.sub(r'([A-Z]+)([A-Z][a-z])', r'\1 \2', sub)
        for t in sub.split():
            tl = t.lower()
            if tl in TERMS:
                out.append(TERMS[tl])
            elif UNIT_RX.match(t):
                m = UNIT_RX.match(t)
                out.append((m.group(1) + UNITS[m.group(2).lower()], None))
            elif t.isupper() and len(t) <= 5:
                out.append((t, None))
            else:
                out.append((t[:1].upper() + t[1:].lower() if (t.islower() or t.isupper()) else t[:1].upper() + t[1:], None))
    return out


def humanise(*parts):
    """Join token lists into a title: small words lower-case, abbreviations expanded on first use."""
    toks = []
    for p in parts:
        for t in _tokens(p):
            if not toks or toks[-1][0].lower() != t[0].lower():
                toks.append(t)
    used, words = set(), []
    for i, (shown, long_) in enumerate(toks):
        if long_ and shown not in used:
            used.add(shown)
            words.append('%s (%s)' % (long_, shown))
        elif i and shown.lower() in SMALL:
            words.append(shown.lower())
        else:
            words.append(shown)
    return ' '.join(words)


# Estate misspellings seen in paths; the raw path is never changed, only the title.
SPELLING = {'requirments': 'requirements', 'distibution': 'distribution', 'hompage': 'homepage',
            'storeage': 'storage', 'sorage': 'storage'}
# Multi-word phrases, matched on lower-case word runs after spelling: shown form.
PHRASES = [(('employers', 'requirements'), "Employers' Requirements"), (('large', 'scale'), 'Large-Scale'),
           (('single', 'line', 'diagram'), 'Single-Line Diagram'), (('off', 'grid'), 'Off-Grid'),
           (('on', 'road'), 'On-Road'), (('off', 'road'), 'Off-Road')]
GENERIC_STEMS = {'index', 'main', 'app', 'package', 'default', 'home', 'init', 'mod', 'utils', 'util', 'helpers',
                 'helper', 'script', 'scripts', 'style', 'styles', 'common', 'lib', 'core', 'module', 'readme', 'run',
                 'cli', 'setup', 'config', 'settings', 'constants', 'types', 'globals', 'shared', 'base', 'data'}


def kind_of(path, lines=None):
    """Kind of file from its name and extension (name evidence)."""
    e = ext(path)
    name = path.rsplit('/', 1)[-1].lower()
    if re.search(r'(^test_|_test\.|\.test\.|\.spec\.)', name):
        return 'test'
    if path.startswith('.github/workflows/') and e in ('yml', 'yaml'):
        return 'workflow'
    if e in ('html', 'htm'):
        return 'page'
    if e == 'css':
        return 'style sheet'
    if e == 'py':
        text = '\n'.join(lines or [])
        return 'Python CLI' if re.search(r"""if\s+__name__\s*==\s*['"]__main__['"]""", text) else 'Python module'
    if e in ('mjs', 'ts', 'tsx'):
        return 'TypeScript module' if e in ('ts', 'tsx') else 'JavaScript module'
    if e in ('js', 'cjs', 'jsx'):
        text = '\n'.join((lines or [])[:400])
        return 'JavaScript module' if re.search(r'^\s*(import\s|export\s)|module\.exports|require\(', text, re.M) \
            else 'script'
    return {'sh': 'shell script', 'ps1': 'PowerShell script', 'bat': 'batch script', 'yml': 'configuration',
            'yaml': 'configuration', 'toml': 'configuration', 'sql': 'SQL query', 'vue': 'component',
            'svelte': 'component', 'glsl': 'shader', 'wgsl': 'shader'}.get(e, (LANG.get(e) or e.upper() or 'text') + ' file')


def _spell(s):
    return re.sub(r'[A-Za-z]+', lambda m: SPELLING.get(m.group(0).lower(), m.group(0)), s)


def name_words(path):
    """Words of the folder and file names, timestamps and extension dropped, spelling corrected."""
    p = STAMP.sub(' ', path)
    p = p.rsplit('.', 1)[0] if '.' in p.rsplit('/', 1)[-1].lstrip('.') else p
    return [SPELLING.get(w, w) for w in words_of(p) if not w.isdigit()]


def stamp_note(path):
    m = STAMP.findall(path.rsplit('/', 1)[-1]) or STAMP.findall(path)
    if not m:
        return ''
    s = re.sub(r'\D', '', m[-1])
    out = 'version %s-%s-%s' % (s[:4], s[4:6], s[6:8])
    return out + (' %s:%s' % (s[8:10], s[10:12]) if len(s) >= 12 else '')


def _phrased(title):
    for words, shown in PHRASES:
        rx = r'\b' + r'[\s-]+'.join(w.capitalize() for w in words) + r'\b'
        title = re.sub(rx, shown, title, flags=re.I)
    # "Employers' Requirements Large-Scale Solar" -> comma after a possessive phrase that is followed by more words
    return re.sub(r"(Employers' Requirements) (?=\w)", r'\1, ', title)


def _is_term(s):
    toks = _tokens(s)
    return bool(toks) and all(UNIT_RX.match(t[0]) or t[0] in {v[0] for v in TERMS.values()} for t in toks)


def title_parts(repo, path, lines=None):
    """(title, subject, qualifier, kind) from folder + file name."""
    path_t = _spell(path)
    name = path_t.rsplit('/', 1)[-1]
    stem = name.rsplit('.', 1)[0] if '.' in name.lstrip('.') else name
    if stem == '__init__':
        stem = 'package'
    kind = kind_of(path, lines)
    folders = [d for d in path_t.split('/')[:-1] if d.lower() not in GENERIC_DIRS and humanise(d)]
    stem_h = humanise(stem)
    generic = not stem_h or stem_h.lower() in GENERIC_STEMS or STAMP.sub('', stem).strip('-_ ').lower() in GENERIC_STEMS
    if generic:
        leaf = folders[-1] if folders else ''
        parent = folders[-2] if len(folders) >= 2 else (repo if leaf else repo)
        kword = {'page': 'Page', 'style sheet': 'Style Sheet', 'workflow': 'Workflow'}.get(kind, '')
        qual = ' '.join(x for x in (humanise(leaf or stem), kword) if x).strip()
        subject = _phrased(humanise(_spell(parent)))
        if qual.lower() == subject.lower():
            qual = kword or humanise(stem)
        title = '%s — %s' % (subject, qual)
    else:
        context = folders[-1] if folders else repo
        subject = _phrased(humanise(context, stem) if _is_term(context) and context.lower() not in stem.lower() else stem_h)
        subject = _phrased(subject)
        qual = 'Workflow' if kind == 'workflow' else ''
        title = subject + (' Workflow' if qual and not subject.lower().endswith('workflow') else '')
    if len(title) > 110:
        title = title[:107].rsplit(' ', 1)[0] + '…'
    return title, subject, qual, kind


def title_of(repo, path, lines=None):
    """Folder + file name -> plain-English title, e.g. 132kV/ohl_coordinates.py -> 132kV Overhead Line (OHL) Coordinates."""
    return title_parts(repo, path, lines)[0]


def repo_title(repo):
    return humanise(repo) or repo


# ---------------------------------------------------------------- READMEs, licences, essays
README_RX = re.compile(r'(^|/)readme(\.(md|markdown|txt))?$', re.I)
LICENSE_RX = re.compile(r'^(licen[cs]e|copying)([.\-][\w.\-]*)?$', re.I)


def md_strip(t):
    t = re.sub(r'\[!\[[^\]]*\]\([^)]*\)\]\([^)]*\)', ' ', t)
    t = re.sub(r'!\[[^\]]*\]\([^)]*\)', ' ', t)
    t = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', t)
    t = re.sub(r'\[([^\]]*)\]\[[^\]]*\]', r'\1', t)
    t = re.sub(r'<[^>]+>', ' ', t)
    t = re.sub(r'`([^`]*)`', r'\1', t)
    t = re.sub(r'(\*\*|__)(.+?)\1', r'\2', t)
    t = re.sub(r'(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])', r'\1', t)
    t = re.sub(r'(?<![\w])_(?!\s)(.+?)(?<!\s)_(?![\w])', r'\1', t)
    return re.sub(r'\s+', ' ', html.unescape(t)).strip()


def trim(t, n=400):
    if len(t) <= n:
        return t
    cut = t[:n]
    m = re.match(r'(.{80,}[.!?])\s', cut + ' ')
    return m.group(1) if m else cut[:n - 1].rsplit(' ', 1)[0] + '…'


def front_matter(text):
    meta = {}
    text = text.lstrip('﻿')
    m = re.match(r'---\s*\n(.*?)\n---\s*\n', text, re.S)
    if m:
        for line in m.group(1).split('\n'):
            if ':' in line:
                k, v = line.split(':', 1)
                meta[k.strip().lower()] = v.strip().strip('"\'')
        text = text[m.end():]
    return meta, text


# README descriptor selection (owner review 2026-12-05): a root README often opens with a process record, a policy
# or a status table instead of saying what the software is. Candidate paragraphs are scored; process records,
# policies, session logs, change logs, instructions to agents, dated or hashed records are rejected outright.
README_REJECT = re.compile(  # the whole paragraph is a record of process, not a description
    r'\bthis (?:record|document|file|note|section|readme|log|report|block|ledger|page) (?:documents|records|describes how|'
    r'explains how|exists|is (?:generated|maintained|written|deliberately|placed|kept))|\baudit record\b|'
    r'\b(?:during|from) (?:an?|the|this) [\w\- ]{0,30}session\b|\b(?:ai|assistant|chat|claude|codex|gpt) sessions?\b|'
    r'\bprogress policy\b|\bpolicy\s*:|\bchange ?log\b|\brelease notes\b|\bis claimed\b|\bthe assistant\b|'
    r'^dated\b|\bdated\s*:|^(?:status|baseline|backlog|future objective|objective|roadmap|plan|todo|next steps?)\s*:|'
    r'\b(?:this|the) (?:block|status|manifest) is generated\b|\bgenerated from\b', re.I)
README_DROP = re.compile(  # one sentence is an instruction, a date or a hash: dropped, the rest of the paragraph kept
    r'\bfuture (?:ai|agents?|sessions?)\b|\b(?:agents?|ai|assistants?|captains?) (?:should|must|shall)\b|\byou must\b|'
    r'\bmust not\b|\bread (?:it|this) (?:first|before)\b|\bif you are reading\b|\bbefore (?:you|proposing|editing|'
    r'modifying|introducing)\b|\bdo not (?:edit|treat|modify|change|patch)\b|\b(?:date|commit|hash|run)\s*:|'
    r'\b20\d\d-\d\d-\d\d\b|(?<!\d)20\d{6}(?:T\d{4,6}Z?)?(?!\d)|\b[0-9a-f]{40,64}\b|\bsha-?256\b', re.I)
README_BAD_HEAD = re.compile(r'\b(?:audit|polic(?:y|ies)|status|progress|change ?log|history|session|agents?|ai|instructions?|'
                             r'ci|cd|releases?|discipline|governance|disclaimer|licen[cs]e|deploy\w*|contribut\w*|install\w*|'
                             r'usage|setup|how to|fast start|state|doctrine|rules?|laws?|workflows?|hygiene|notes?|todo|'
                             r'entanglement|size)\b', re.I)
README_GOOD_HEAD = re.compile(r'\b(?:overview|about|what (?:it|this) (?:is|does)|introduction|summary|purpose|architecture|'
                              r'description|primary modules|the products?|what is)\b', re.I)
README_SUBJECT = re.compile(r'^(?:(?:this|the|our) (?:[\w\-]+ ){0,3}(?:repository|repo|project|engine|platform|application|app|'
                            r'tool|site|library|package|instrument|simulator|atlas|system|layer|software|estate|code|map)\b|'
                            r'an? (?:[\w\-,]+ ){0,8}(?:engine|tool|platform|library|application|app|repository|map|'
                            r'simulator|instrument|layer|system|site|database|registry|page|drawing|visuali[sz]ation|bench|'
                            r'catalogue|toolkit|tooling|model|calculator|producer|prototype|viewer|explorer)\b)', re.I)
README_VERB = re.compile(r'\b(?:is|are|provides?|maps|models|computes|calculates|holds|keeps|compiles|publishes|shows|tracks|'
                         r'draws|builds|turns|reads|delivers|uses|utili[sz]es|runs|measures|answers|owns|separates|watches|'
                         r'emits|offers|lets|helps|contains|serves|generates|visuali[sz]es|simulates|joins|converts|'
                         r'analy[sz]es|searches|looks at|assists|lists|stores|renders|plans|routes|connects|exposes|'
                         r'checks|verifies|produces|describes|explains|turned into|for (?:scoping|modelling|modeling|'
                         r'compiling|mapping|drawing|designing|visuali[sz]ing))\b', re.I)
README_DOMAIN = re.compile(r'\b(?:grid|cables?|substations?|solar|pv|voltages?|\d*kv|network|maps?|atlas|energy|power|'
                           r'electric\w*|generation|storage|battery|bess|transmission|distribution|routes?|routing|navigation|'
                           r'geodesy|geospatial|geometry|gis|lidar|terrain|projects?|pipelines?|data|parquet|duckdb|browser|'
                           r'registry|interconnectors?|wind|offshore|topology|strings?|inverters?|engine|calculators?|'
                           r'estimat\w+|layout|drawings?|survey|coordinates|postcodes?|repd|news|markets?|prices?|'
                           r'infrastructure|electrification|net zero|powerlines?|trench\w*|conductors?|weather|tiles?)\b', re.I)
README_THRESHOLD = 5  # a root README paragraph scoring below this is not shown as context nor used as the descriptor


def _readme_paragraphs(text):
    """(heading, raw paragraph) pairs of a README: badges, lists, tables, code and HTML-only lines skipped."""
    _, text = front_matter(re.sub(r'<!--.*?-->', '', text, flags=re.S))
    paras, cur, fence, head = [], [], False, ['']

    def flush():
        if cur:
            paras.append((head[0], ' '.join(cur)))
        cur.clear()
    for line in text.split('\n'):
        s = line.strip()
        if s.startswith(('```', '~~~')):
            flush()
            fence = not fence
            continue
        if fence:
            continue
        if not s or s.startswith('#'):
            flush()
            if s.startswith('#'):
                head[0] = md_strip(s.lstrip('#').strip())
            continue
        if re.match(r'^(=+|-{2,})$', s):
            if cur and s.startswith('=') or (cur and len(cur) == 1 and s.startswith('-')):
                head[0] = md_strip(cur[0])  # setext heading
            cur.clear()
            continue
        if s.startswith(('|', '- ', '* ', '+ ', '[!', '![')) or re.match(r'^\d+[.)]\s', s) or line.startswith(('    ', '\t')):
            flush()
            continue
        if s.startswith('<') and not re.sub(r'<[^>]+>', '', s).strip():
            continue
        cur.append(s.lstrip('>').strip())
    flush()
    return paras


def _readme_usable(p):
    """Plain text of a paragraph that passes the original filters (length, links, banners), with README_DROP
    sentences removed, else ''."""
    plain = md_strip(p)
    sents = re.split(r'(?<=[.!?])\s+(?=[A-Z0-9"“(])', plain)
    if any(README_DROP.search(x) for x in sents):
        plain = ' '.join(x for x in sents if not README_DROP.search(x))
    links = len(re.findall(r'\]\(', p))
    nonlink = md_strip(re.sub(r'\[[^\]]*\]\([^)]*\)', ' ', p))
    if len(plain) < 25 or not re.search(r'[A-Za-z]{3,}(\W+[A-Za-z0-9]{1,}){2,}', plain):
        return ''
    if links >= 3 and len(nonlink.split()) < 8:
        return ''
    if re.match(r'^(status|version|license|licence|copyright|built with|last updated)\b', plain, re.I):
        return ''
    # Housekeeping banners for agents and generators are not a description of the code.
    if re.search(r'^(ai\b|agents?\b|for (ai|agents|llms?)\b|read (this )?first|this (block|file|section) is '
                 r'(generated|maintained|written)|generated (by|from)|do not edit|auto-?generated|note to|warning\b|'
                 r'before (you|proposing|editing)|dated\b|date:|comparison hash|sha-?256|hash:|commit:)|\bread first\b|\bai read\b|'
                 r'\b[0-9a-f]{40,64}\b', plain, re.I):
        return ''
    return plain


def readme_score(plain, heading='', names=(), opening=False, lead=False):
    """Score of one README paragraph as a description of what the software or estate is or does; None = rejected.
    +2 in the opening section (before any heading other than the title), +1 more for the first usable paragraph; +3 a subject (the repository's name or title words in its first words, 'This repository/engine/...', 'An ...
    engine/tool/...'); +2 a present-tense descriptive verb (+1 more within the first 12 words); +1 per distinct domain
    noun (max 4); +2 under an Overview/About/Architecture-like heading, -3 under a housekeeping heading (status,
    policy, agents, CI, licence, ...); -2 per imperative sentence; -1 per past-tense or future auxiliary (max -3);
    -1 per negation (max -3); -3 when it ends with ':' (introduces a list); a paragraph starting lower-case is a
    fragment (rejected); -2 when it opens with a word leaning on an earlier paragraph (That, They, It, Also ...);
    +1 a verbless tagline of at most 20 words with a domain noun in the opening section; -1 when shorter than 40
    characters. Rejected: process records, policies, session logs, change logs, instructions
    records and generated blocks (README_REJECT), or a heading naming an audit record / AI fast start. Sentences that
    instruct agents or carry dates or hashes (README_DROP) are removed before scoring (_readme_usable)."""
    if not plain or README_REJECT.search(plain) or README_REJECT.search(heading) or \
            re.search(r'\b(?:audit record|fast start for ai|programme state|disclaimer)\b', heading, re.I):
        return None
    lo = plain.lower()
    first = ' '.join(re.findall(r'[\w\-]+', lo)[:8])
    squash = re.sub(r'[^a-z0-9]', '', first)
    score = (2 if opening else 0) + (1 if lead else 0)
    if re.match(r'^[a-z]', plain):
        return None  # a fragment continuing an earlier line
    subj = any(n and (n in squash or n in first) for n in names) or README_SUBJECT.search(lo)
    score += 3 if subj else 0
    if README_VERB.search(plain):
        score += 2 + (1 if README_VERB.search(' '.join(plain.split()[:12])) else 0)
    score += min(4, len({m.group(0).lower().rstrip('s') for m in README_DOMAIN.finditer(plain)}))
    if heading and README_GOOD_HEAD.search(heading):
        score += 2
    elif heading and README_BAD_HEAD.search(heading):
        score -= 3
    sents = re.split(r'(?<=[.!?])\s+', plain)
    score -= 2 * sum(1 for x in sents if re.match(r'^(?:read|run|use|do|don\'t|never|always|update|inspect|verify|keep|'
                                                   r'install|clone|click|start|note|please|retain|preserve|record|open|drag|tap|move|choose|enter|see|go|'
                                                   r'visit|press|select|scroll|type|follow)\b', x, re.I))
    score -= min(3, len(re.findall(r'\b(?:was|were|had|did|will)\b', lo)))
    score -= min(3, len(re.findall(r"\b(?:not|never|no|nothing|isn't|doesn't)\b", lo)))
    if plain.rstrip().endswith(':'):
        score -= 3  # introduces a list the summary cannot show
    if re.match(r'^(?:that|they|it|its|those|these|there|here|then|also|so|but|and)\b', lo):
        score -= 2  # leans on a previous paragraph
    if opening and not README_VERB.search(plain) and len(plain.split()) <= 20 and README_DOMAIN.search(plain):
        score += 1
    if len(plain) < 40:
        score -= 1
    return score


def readme_pick(text, repo=''):
    """(summary, score) of a README: the first usable paragraph, in reading order, that scores README_THRESHOLD or more
    (README_REJECT paragraphs never count); when none does, the best-scoring one (earliest wins ties), which callers
    treat as weak. The next usable paragraph of the same section is appended when the pick is shorter than 80
    characters; trimmed to 400 characters. ('', None) when no paragraph qualifies. repo (the repository slug) and
    the README's first heading count as the subject; paragraphs before the second heading are the opening."""
    paras = _readme_paragraphs(text)
    title = next((h for h, _ in paras if h), '')
    names = {re.sub(r'[^a-z0-9]', '', x.lower()) for x in (repo, repo.replace('-', ' '))} | \
            {re.sub(r'[^a-z0-9]', '', title.lower())} | {w for w in re.findall(r'[a-z0-9]{4,}', title.lower())}
    names = {n for n in names if len(n) >= 4 or n == re.sub(r'[^a-z0-9]', '', repo.lower())}
    cands = []
    for k, (h, p) in enumerate(paras):
        plain = _readme_usable(p)
        if plain:
            cands.append((k, h, plain, readme_score(plain, h, names, opening=h in ('', title), lead=not cands)))
    ok = [c for c in cands if c[3] is not None]
    if not ok:
        return '', None
    good = [c for c in ok if c[3] >= README_THRESHOLD]
    best = good[0] if good else max(ok, key=lambda c: (c[3], -c[0]))
    out = best[2]
    if len(out) < 80:
        nxt = [c for c in ok if c[0] > best[0] and c[1] == best[1]]
        if nxt and nxt[0][3] >= 3:
            out = out + ' ' + nxt[0][2]
    return trim(out, 400), best[3]


def readme_summary(text, repo=''):
    """Opening summary of a README: the best-scoring descriptive paragraph (readme_pick), badges, headings, lists and
    tables skipped; '' when every paragraph is a process record, policy, log or instruction."""
    return readme_pick(text, repo)[0]


LICENCE_RULES = [
    ('AGPL-3.0', r'GNU AFFERO GENERAL PUBLIC LICENSE'),
    ('LGPL-2.1', r'GNU LESSER GENERAL PUBLIC LICENSE[\s\S]{0,200}Version 2\.1'),
    ('LGPL-3.0', r'GNU LESSER GENERAL PUBLIC LICENSE[\s\S]{0,200}Version 3'),
    ('LGPL', r'GNU LESSER GENERAL PUBLIC LICENSE'),
    ('GPL-3.0', r'GNU GENERAL PUBLIC LICENSE[\s\S]{0,200}Version 3'),
    ('GPL-2.0', r'GNU GENERAL PUBLIC LICENSE[\s\S]{0,200}Version 2'),
    ('Apache-2.0', r'Apache License[\s\S]{0,200}Version 2\.0'),
    ('MPL-2.0', r'Mozilla Public License,?\s+(Version|v\.?)\s*2\.0'),
    ('MIT', r'\bMIT License\b|Permission is hereby granted, free of charge'),
    ('BSD-3-Clause', r'Redistribution and use in source and binary forms[\s\S]*Neither the name'),
    ('BSD-2-Clause', r'Redistribution and use in source and binary forms'),
    ('CC-BY-4.0', r'Attribution 4\.0 International'),
    ('CC0-1.0', r'CC0 1\.0 Universal'),
    ('Unlicense', r'This is free and unencumbered software released into the public domain'),
]


def license_of(text):
    """SPDX id from a licence file's own text; never assumed."""
    if text is None:
        return 'none found'
    for spdx, rx in LICENCE_RULES:
        if re.search(rx, text, re.I if spdx in ('MIT', 'Unlicense') else 0):
            return spdx
    return 'other (see LICENSE)'


def load_essays(essays_dir):
    """Tier 1: {(repo, kind, path): essay}; kind is 'repo', 'folder' or 'file'. Never loaded: essays/drafts/ (AI-assisted
    drafts awaiting the owner's approval) and any file whose front matter status begins with 'draft'; only approved
    essays under essays/<repo>/ are shown as "Written by people"."""
    out = {}
    if not essays_dir or not os.path.isdir(essays_dir):
        return out
    for root, dirs, names in os.walk(essays_dir):
        if os.path.relpath(root, essays_dir) == '.':
            dirs[:] = [d for d in dirs if d.lower() != 'drafts']
        dirs.sort()
        for n in sorted(names):
            if not n.lower().endswith('.md'):
                continue
            full = os.path.join(root, n)
            rel = os.path.relpath(full, essays_dir).replace(os.sep, '/')
            if '/' not in rel:
                continue  # essays/README.md and other top-level notes describe the format
            repo, rest = rel.split('/', 1)
            if rest == 'index.md':
                key = (repo, 'repo', '')
            elif rest.endswith('.essay.md'):
                key = (repo, 'file', rest[:-len('.essay.md')])
            else:
                key = (repo, 'folder', rest[:-3])
            meta, body = front_matter(open(full, encoding='utf-8').read())
            if meta.get('status', '').lower().startswith('draft'):
                continue
            m = re.search(r'^#\s+(.+)$', body, re.M)
            title = meta.get('title') or (md_strip(m.group(1)) if m else '') or \
                (repo_title(repo) if key[1] == 'repo' else title_of(repo, key[2] if key[1] == 'file' else key[2] + '/x')
                 .replace(' X', '').strip())
            out[key] = {'key': key, 'title': title, 'body': body, 'source': 'essays/' + rel, 'id': 'essay-' + slug(rel[:-3])}
    return out


CLEAN_CATEGORY_TITLE = {  # clean/CONTRACT.md section 3, in plain English, in its category order
    'noise-generated': 'Written by a tool', 'noise-vendored': 'Third-party code copied in',
    'noise-minified': 'Minified or bundled', 'noise-data-blob': 'Data written as code',
    'near-copy-of': 'Near copy of a file that stays', 'family-older-than': 'Older version of a file that stays',
    'unit-duplicate-of': 'Made entirely of code repeated from elsewhere'}


def near_copy_pct(rec):
    """Share of lines a near copy has in common with the file that stays, from the clean manifest's evidence
    ('line-jaccard 0.93 to <key>', clean/families.py) as a whole percentage, or None."""
    if (rec or {}).get('category') != 'near-copy-of':
        return None
    for x in rec.get('evidence') or []:
        m = re.match(r'line-jaccard\s+([01](?:\.\d+)?)\b', str(x))
        if m:
            return int(float(m.group(1)) * 100)
    return None


def clean_key(key):
    """Parse a clean-contract key '<repo>@<commit> <path>:<first>-<last> <blob>' -> (repo, path, blob) or None."""
    if not isinstance(key, str) or '@' not in key:
        return None
    repo, rest = key.split('@', 1)
    if ' ' not in rest:
        return None
    rest = rest.split(' ', 1)[1]
    if ' ' not in rest:
        return None
    loc, blob = rest.rsplit(' ', 1)
    if ':' not in loc:
        return None
    return repo, loc.rsplit(':', 1)[0], blob


def load_clean_manifest(path, files, cut=None):
    """--clean-manifest (clean/CONTRACT.md section 6). Returns ({file index: set-aside record}, info) where each record
    gains 'target_fi' (the file that stays, or None). Fail-safe: a missing or unreadable manifest, or a wrong schema,
    is a WARNING and returns ({}, None) so the site builds as without the flag. Files are matched on repo + path (a
    new build always has a new cut, so graph_cut is only compared and reported); when the key carries a blob that
    differs from the file built now, the file changed since the manifest and stays in the main view."""
    warn = lambda m: print('WARNING: --clean-manifest: %s' % m, file=sys.stderr)
    if not path:
        return {}, None
    try:
        with open(path, encoding='utf-8') as fh:
            man = json.load(fh)
    except (OSError, ValueError) as e:
        warn('%s not read (%s); building without it' % (path, e))
        return {}, None
    if not isinstance(man, dict) or man.get('schema') != 'clean-manifest-v1':
        warn('%s: schema is not clean-manifest-v1; building without it' % path)
        return {}, None
    at = {(f['repo'], f['path']): i for i, f in enumerate(files)}
    out, stale, missing = {}, 0, 0
    for rec in man.get('set_aside') or []:
        k = clean_key(rec.get('key'))
        if not k or rec.get('category') not in CLEAN_CATEGORY_TITLE:
            missing += 1
            continue
        fi = at.get(k[:2])
        if fi is None:
            missing += 1
            continue
        if k[2] not in ('-', '') and files[fi].get('blob') and k[2] != files[fi]['blob']:
            stale += 1
            continue
        t = clean_key(rec.get('target')) if rec.get('target') else None
        out[fi] = dict(rec, target_fi=at.get(t[:2]) if t else None)
    info = {'path': path, 'graph_cut': man.get('graph_cut'), 'dry_run': man.get('dry_run'),
            'summary': man.get('summary', ''), 'stale': stale, 'not_in_build': missing, 'set_aside': len(out)}
    if cut and man.get('graph_cut') and man['graph_cut'] != cut:
        info['cut_note'] = 'manifest cut %s; matched on repository and path' % man['graph_cut']
    if stale:
        warn('%d set-aside records name a file whose blob changed since the manifest; those files stay in the main view' % stale)
    if missing:
        warn('%d set-aside records name files not in this build (or are malformed); ignored' % missing)
    return out, info


def md_inline(t):
    out = []
    for p in re.split(r'(`[^`\n]+`)', t):
        if len(p) > 1 and p.startswith('`') and p.endswith('`'):
            out.append('<code>%s</code>' % E(p[1:-1]))
            continue
        p = E(p, quote=False)

        def link(m):
            url = html.unescape(m.group(2))
            if re.match(r'(https?://|mailto:)', url):
                return '<a href="%s">%s</a>' % (E(url), m.group(1))
            return m.group(1)
        p = re.sub(r'\[([^\]]+)\]\(([^)\s]+)\)', link, p)
        p = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', p)
        p = re.sub(r'(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])', r'<em>\1</em>', p)
        out.append(p)
    return ''.join(out)


def md_html(text):
    """Minimal markdown: headings, paragraphs, lists, links, inline and fenced code."""
    out, para, items, fence, code = [], [], [], None, []
    lt = [None]

    def flush():
        if para:
            out.append('<p>%s</p>' % md_inline(' '.join(para)))
            para.clear()
        if items:
            out.append('<%s>%s</%s>' % (lt[0], ''.join('<li>%s</li>' % md_inline(i) for i in items), lt[0]))
            items.clear()
    for line in text.split('\n'):
        s = line.strip()
        if fence is not None:
            if s.startswith(fence):
                out.append('<pre><code>%s</code></pre>' % E('\n'.join(code)))
                fence, code = None, []
            else:
                code.append(line)
            continue
        if s.startswith(('```', '~~~')):
            flush()
            fence, code = s[:3], []
            continue
        h = re.match(r'^(#{1,6})\s+(.*)$', s)
        lm = re.match(r'^([-*+]|\d+[.)])\s+(.*)$', s)
        if not s:
            flush()
        elif h:
            flush()
            lv = min(6, len(h.group(1)) + 1)
            out.append('<h%d>%s</h%d>' % (lv, md_inline(h.group(2).strip('# ')), lv))
        elif lm:
            if para:
                flush()
            kind = 'ol' if lm.group(1)[0].isdigit() else 'ul'
            if items and lt[0] != kind:
                flush()
            lt[0] = kind
            items.append(lm.group(2))
        elif items and line.startswith((' ', '\t')):
            items[-1] += ' ' + s
        else:
            if items:
                flush()
            para.append(s)
    if fence is not None:
        out.append('<pre><code>%s</code></pre>' % E('\n'.join(code)))
    flush()
    return ''.join(out)


def essay_html(es):
    return ('<article class="essay" id="%s"><p class="prov">Written by people · provenance: human · '
            '<span class="k">%s</span></p>%s</article>' % (es['id'], E(es['source']), md_html(es['body'])))


# ---------------------------------------------------------------- reading
def scan(src, leaks, only=None):
    """Read every public clone under src; only = optional set of repository names (--repos, for small test builds)."""
    files, left = [], collections.Counter()
    seen = {}
    metas = {}
    for repo_dir in sorted(os.listdir(src), key=str.lower):
        d = os.path.join(src, repo_dir)
        if not os.path.isdir(os.path.join(d, '.git')):
            continue
        url = git(d, 'config', '--get', 'remote.origin.url')
        if not url.lower().startswith('https://github.com/ventusltd/'):
            continue
        repo = url.rstrip('/').split('/')[-1]
        repo = repo[:-4] if repo.endswith('.git') else repo
        if leaks(repo) or (only and repo not in only):
            continue
        commit = git(d, 'rev-parse', 'HEAD')
        listing = git(d, 'ls-tree', '-r', '-l', '-z', 'HEAD', binary=True).decode('utf-8', 'replace')
        items, extra = [], []
        meta = {'repo': repo, 'dir': d, 'commit': commit, 'readmes': {}, 'license_text': None, 'license_file': None,
                'citation': False, 'packages': {}}
        for ent in listing.split('\0'):
            if '\t' not in ent:
                continue
            m_, path = ent.split('\t', 1)
            mode, typ, sha, size = m_.split()
            if typ != 'blob' or size == '-':
                continue
            if path == '.nojekyll':
                meta['nojekyll'] = True
            elif path == 'CNAME' and 0 < int(size) < 300:
                extra.append(('cname', path, sha))
            if 0 < int(size) <= 1_000_000 and EXT.search(path) and not SKIP.search(path):
                items.append((path, sha))
            if SKIP.search(path) or not 0 < int(size) <= 1_000_000:
                continue
            base_ = path.rsplit('/', 1)[-1]
            if README_RX.search(path):
                extra.append(('readme', path, sha))
            elif '/' not in path and LICENSE_RX.match(base_):
                if meta['license_file'] is None or len(path) < len(meta['license_file']):
                    meta['license_file'] = path
                    meta['_license_sha'] = sha
            elif path.lower() == 'citation.cff':
                meta['citation'] = True
            elif base_ == 'package.json':
                extra.append(('package', path, sha))
        if meta.get('_license_sha'):
            extra.append(('license', meta['license_file'], meta.pop('_license_sha')))
        p = subprocess.Popen(['git', '-C', d, 'cat-file', '--batch'], stdin=subprocess.PIPE, stdout=subprocess.PIPE)

        def blob(sha):
            p.stdin.write((sha + '\n').encode())
            p.stdin.flush()
            hdr = p.stdout.readline().split()
            if len(hdr) < 3 or hdr[1] == b'missing':
                return None
            data = p.stdout.read(int(hdr[2]))
            p.stdout.read(1)
            return data
        for kind, path, sha in extra:
            data = blob(sha)
            if data is None:
                continue
            text = data.decode('utf-8', 'replace')
            if kind == 'readme':
                folder = posixpath.dirname(path)
                prev = meta['readmes'].get(folder)
                if prev and prev[0].lower().endswith('.md') and not path.lower().endswith('.md'):
                    continue
                s, sc = readme_pick(text, repo)
                if s and leaks(s):
                    s, sc = '', None
                meta['readmes'][folder] = (path, s, sc)
                meta.setdefault('readme_sentences', {})[folder] = describe.readme_sentences(text)
            elif kind == 'cname':
                cn = text.strip().split('\n')[0].strip()
                if re.match(r'^[a-z0-9.-]+\.[a-z]{2,}$', cn, re.I):
                    meta['cname'] = cn
            elif kind == 'license':
                meta['license_text'] = text
            elif kind == 'package':
                try:
                    meta['packages'][path] = json.loads(text)
                except ValueError:
                    pass
        meta['license'] = license_of(meta['license_text'])
        metas[repo] = meta
        for path, sha in items:
            data = blob(sha)
            if data is None:
                left['not fetched'] += 1
                continue
            n = len(data)
            if sha in seen:
                meta.setdefault('dups', {})[path] = seen[sha]  # same blob kept once elsewhere; edges follow it
                continue
            if b'\0' in data[:8000]:
                continue
            seen[sha] = (repo, path)
            lines = data.decode('utf-8', 'replace').split('\n')
            if lines and lines[-1] == '':
                lines.pop()
            if not lines or n / len(lines) > 400:
                left['minified or one-line'] += 1
                continue
            files.append({'repo': repo, 'commit': commit, 'path': path, 'blob': sha, 'lines': lines})
        p.stdin.close()
        p.wait()
    newest = {}
    for f in files:
        fam = f['repo'] + '|' + STAMP.sub('#', f['path'])
        key = (max(STAMP.findall(f['path']) or ['']), f['path'])
        if fam not in newest or key > newest[fam][0]:
            newest[fam] = (key, f)
    left['older timestamped versions'] = len(files) - len(newest)
    kept = []
    for _, f in newest.values():
        if leaks(f['path']) or leaks('\n'.join(f['lines'])):
            left['matches a non-public digest'] += 1
            continue
        kept.append(f)
    return kept, left, metas


# ---------------------------------------------------------------- understanding
def definitions(path, lines):
    e = ext(path)
    rules = PY_DEF if e == 'py' else SH_DEF if e == 'sh' else YML_DEF if e in ('yml', 'yaml') else \
        JS_DEF if e in JSX else []
    out = []
    for i, line in enumerate(lines, 1):
        if len(line) <= 400:
            for rx, kind in rules:
                m = rx.match(line)
                if m:
                    out.append((m.group(1).strip(), kind, i))
                    break
    return out


STATUS_NOTE = re.compile(
    r'^\W*(copied|copy of|retired|deprecated|legacy|archived|frozen|superseded|do not (edit|modify)|auto-?generated|'
    r'generated (by|from)|candidate|regional candidate|v\d+(\.\d+)*\s*[:\-]|version\s+\d|orient-?\d|generation\s+\d|'
    r'eslint|@ts-|prettier|spdx|copyright|licen[cs]e|todo|fixme|hack|note:|see |https?://|family #|\d{8,})',
    re.I)


def clean_comment(text):
    text = re.sub(r'<[^>]+>', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip(' -=*#/!"\'')
    if len(text) < 12 or not re.search(r'[a-zA-Z]{3,}\s+[a-zA-Z]{2,}', text):
        return ''
    if STATUS_NOTE.search(text) or text.isupper():
        return ''
    m = re.match(r'(.{12,220}?[.!?])(\s|$)', text)
    return (m.group(1) if m else text[:200].rsplit(' ', 1)[0] + '…')


def capability_of(path, lines):
    """The file's own statement of purpose: leading docstring or comment, HTML title, workflow name."""
    e = ext(path)
    head = '\n'.join(lines[:60])
    if e in ('html', 'htm'):
        for rx in (r'<meta\s+name=["\']description["\']\s+content=["\']([^"\']+)', r'<title>([^<]+)</title>'):
            m = re.search(rx, head, re.I)
            if m and clean_comment(m.group(1)):
                return clean_comment(m.group(1))
    if e in ('yml', 'yaml'):
        m = re.search(r'^name:\s*["\']?([^"\'#\n]+)', head, re.M)
        c = ''
        cm = re.findall(r'^\s*#\s?(.*)$', head, re.M)
        if cm:
            c = clean_comment(' '.join(cm[:6]))
        return c or ('Workflow "%s".' % m.group(1).strip() if m else '')
    if e == 'py':
        m = re.search(r'^\s*(?:#![^\n]*\n)?(?:#[^\n]*\n)*\s*[rubRUB]*("""|\'\'\')(.*?)\1', head, re.S)
        if m and clean_comment(m.group(2)):
            return clean_comment(re.sub(r'^[\w./-]+\s+-\s+', '', m.group(2).strip()))
    block = re.match(r'\s*(?:#![^\n]*\n)?\s*/\*\*?(.*?)\*/', head, re.S)
    if block and clean_comment(block.group(1)):
        return clean_comment(block.group(1))
    cm = []
    for line in lines[:40]:
        s = line.strip()
        if s.startswith(('//', '#')) and not s.startswith('#!'):
            cm.append(s.lstrip('/#').strip())
        elif s and cm:
            break
        elif s and not s.startswith(("'use", '"use', '<!doctype', '<!DOCTYPE', '<html', '<meta', '<head')):
            if not cm:
                continue
    return clean_comment(' '.join(cm)) if cm else ''


def exports_of(path, lines, defs):
    e = ext(path)
    if e in JSX:
        ex = [m.group(1) for l in lines if (m := JS_EXPORT.match(l))]
        if ex:
            return ex
    if e == 'py':
        return [n for n, k, i in defs if not n.startswith('_') and not lines[i - 1].startswith((' ', '\t'))]
    return [n for n, k, i in defs if k != 'workflow']


def load_vedic(src):
    """Curated meanings from vedic-/data/dictionary.json, indexed by the function each translates."""
    p = os.path.join(src, 'vedic-', 'data', 'dictionary.json')
    by_name = collections.defaultdict(list)
    if not os.path.isfile(p):
        print('VEDIC dictionary not found at %s; statements use comments only' % p, file=sys.stderr)
        return by_name
    for e in json.load(open(p, encoding='utf-8')).get('entries', []):
        parts = (e.get('translation_ref') or '').split(':')
        ref = parts[-1].strip()
        if ref and e.get('word'):
            e = dict(e, _modules=[t.lower() for t in parts[:-1] if t and not t.isdigit() and t not in ('source', 'engine')])
            by_name[ref].append(e)
    return by_name


def vedic_matches(f, vedic):
    """A meaning attaches only to a distinctive name, or where its module appears in the file's path."""
    out, path = [], (f['repo'] + '/' + f['path']).lower()
    for n, k, i in f['defs']:
        distinctive = len(n) >= 8 and re.search(r'[a-z][A-Z]', n)
        for e in vedic.get(n, []):
            if (distinctive or any(m in path for m in e['_modules'])) and e not in out:
                out.append(e)
    return out


def topic_of(f):
    words = words_of(f['repo'] + '/' + f['path'])
    if f['path'].startswith('.github/'):
        return 'automation'
    for k, t, d, kws in TOPIC_RX:
        for w in words:
            if w in kws or any(len(kw) >= 5 and w.startswith(kw) for kw in kws):
                return k
    return 'web-apps'


# ---------------------------------------------------------------- references (edges), evidence only
# Every edge is (from file, to file, kind, via). Kinds, each found by its own expression below:
EDGE_KINDS = [
    # kind              used-by verb        label                     where it is read
    ('import',          'imported by',      'import',                 'JS/TS static import/export-from; Python import / from-import'),
    ('python-relative', 'imported by',      'relative import',        'Python from . import x / from .x import y'),
    ('sys-path',        'imported by',      'sys.path import',        'Python import found through a sys.path.insert/append dir'),
    ('require',         'required by',      'require',                "JS require('./x')"),
    ('dynamic-import',  'imported by',      'dynamic import',         "JS import('./x')"),
    ('url-import-meta', 'referenced by',    'new URL import.meta.url', "JS new URL('./x', import.meta.url)"),
    ('worker',          'started by',       'worker',                 'new Worker / SharedWorker / importScripts / serviceWorker.register'),
    ('script-src',      'loaded by',        'script src',             '<script src>, el.src = "x.js"'),
    ('stylesheet',      'loaded by',        'stylesheet',             '<link rel=stylesheet href>, CSS @import'),
    ('modulepreload',   'preloaded by',     'modulepreload',          '<link rel=modulepreload|preload|prefetch href>'),
    ('import-map',      'mapped by',        'import map',             '<script type=importmap> imports/scopes targets'),
    ('iframe',          'embedded by',      'iframe',                 '<iframe src>, <frame src>'),
    ('link',            'linked from',      'link',                   '<a href>, meta refresh, location.href = / window.open( to a same-site page'),
    ('fetch',           'fetched by',       'fetch',                  "fetch('x.js|.mjs|.json|.html'), relative or estate URL"),
    ('estate-url',      'named by URL in',  'estate URL',             'any other absolute URL into the estate (Pages, CNAME host, raw, jsDelivr, GitHub blob)'),
    ('comment-url',     'mentioned in',     'comment link',           'an estate URL found only inside comments or docstrings (a mention, not a load: '
                                                                          'kept in "edges", never in imports/dependents or reachability)'),
    ('script-call',     'run by',           'script call',            'python/node/bash x in shell, Python subprocess, child_process, package.json scripts'),
    ('workflow-run',    'run by',           'workflow run',           'GitHub workflow run: lines (python x.py, node x.mjs, bash x.sh, ./x.sh) and local uses:'),
]
EDGE_VERB = {k: v for k, v, l, d in EDGE_KINDS}
EDGE_LABEL = {k: l for k, v, l, d in EDGE_KINDS}
# via: how the target was found. '' = the path as written; 'url' = an absolute estate URL; 'index' = a
# directory URL resolved to folder/index.html; 'family' = the path names an older timestamped version, mapped
# to the kept newest member; 'duplicate' = the path holds a blob kept once elsewhere; 'pages-root' = resolved
# against the repository's Pages root, not the file's folder; 'root' = a script path resolved from the
# repository root. Joined with '+' when more than one applies.
EXT_KINDS = ('import', 'python-relative', 'require', 'dynamic-import', 'worker', 'script-src', 'stylesheet',
             'modulepreload', 'import-map')  # unresolved specs of these kinds are listed as external uses
Q = r'''['"`]'''
JS_STATIC = re.compile(r'''(?m)^[ \t]*(?:import|export)\s+(?:[^'"`;()]*?\sfrom\s*)?['"]([^'"\n]+)['"]''')
JS_DYN = re.compile(r'''(?<![\w.$])import\(\s*['"`]([^'"`\n$]+)['"`]\s*[,)]''')
JS_REQ = re.compile(r'''(?<![\w.$])require\(\s*['"]([^'"\n]+)['"]\s*\)''')
JS_URL = re.compile(r'''new\s+URL\(\s*['"`]([^'"`\n$]+)['"`]\s*,\s*import\.meta\.url''')
JS_WORK = re.compile(r'''(?:new\s+(?:Shared)?Worker\(\s*|importScripts\(\s*|serviceWorker\.register\(\s*)['"`]([^'"`\n$]+)['"`]''')
JS_SRCSET = re.compile(r'''\.src\s*=\s*['"`]([^'"`\n$]+\.m?js(?:\?[^'"`]*)?)['"`]''')
JS_FETCH = re.compile(r'''(?<![\w.$])fetch\(\s*['"`]([^'"`\n$]+)['"`]''')
JS_NAV = re.compile(r'''(?:location(?:\.href)?\s*=|location\.(?:assign|replace)\(|window\.open\()\s*['"`]([^'"`\n$]+)['"`]''')
HTML_TAG = re.compile(r'''<(script|link|iframe|frame|a|area)\b([^>]*)>''', re.I)
HTML_ATTR = re.compile(r'''([\w:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))''')
HTML_IMAPS = re.compile(r'''<script[^>]*type=["']?importmap["']?[^>]*>(.*?)</script>''', re.I | re.S)
HTML_REFRESH = re.compile(r'''<meta[^>]+http-equiv=["']?refresh["']?[^>]*content=["'][^"']*url=([^"'>\s]+)''', re.I)
CSS_IMPORT = re.compile(r'''@import\s+(?:url\(\s*)?['"]?([^'")\s;]+)''')
PY_FROM = re.compile(r'^\s*from\s+(\.*)([\w.]*)\s+import\s+(.+)$')
PY_IMP = re.compile(r'^\s*import\s+([\w.]+(?:\s+as\s+\w+)?(?:\s*,\s*[\w.]+(?:\s+as\s+\w+)?)*)\s*(?:#.*)?$')
PY_SYSPATH = re.compile(r'sys\.path\.(?:insert\(\s*-?\d+\s*,|append\()\s*(.+?)\)\s*(?:#.*)?$')
PY_ASSIGN = re.compile(r'^([A-Za-z_]\w*)\s*=\s*(.+?)\s*(?:#.*)?$')
SCRIPT_EXT = r'(?:py|m?js|cjs|ts|sh|ps1|bat|R|rb)'
CMD = re.compile(r'''(?:^|[\s;&|('"`\[=]|run:\s*)(?:python3?(?:\.\d+)?|py|node|deno\s+run|bash|sh|zsh|pwsh|powershell'''
                 r'''(?:\s+-File)?|Rscript|ruby|tsx|ts-node|npx\s+(?:tsx|ts-node))\s+(?:-[\w-]+(?:=\S+)?\s+)*['"]?'''
                 r'''([\w./$*{][\w./{}$*-]*?\.''' + SCRIPT_EXT + r''')(?![\w.])''')
# Test runners that discover files by their documented default rules: pytest (test_*.py, *_test.py, conftest.py),
# python -m unittest [discover -s DIR -p PATTERN] (test*.py), node --test (*.test.js, test-*.js, test/ folders, ...).
TEST_RUN = re.compile(r'''(?:^|[\s;&|('"`]|run:\s*)(?:python3?(?:\.\d+)?\s+-m\s+)?(pytest|unittest|py_compile|node\s+--test)(?![\w=<>.-])([^;&|\n#]*)''')
CMD_MOD = re.compile(r'''(?:^|[\s;&|('"`])python3?(?:\.\d+)?\s+-m\s+([A-Za-z_][\w.]*)''')
CMD_EXEC = re.compile(r'''(?:^|[\s;&|('"`]|run:\s*)(\.{1,2}/[\w./-]+\.(?:sh|py|mjs|js|ps1))\b''')
PY_SUB = re.compile(r'''(?:['"](?:python3?|node|bash|sh)['"]|sys\.executable)\s*,\s*(?:['"]-[\w-]+['"]\s*,\s*)*'''
                    r'''(?:str\()?[^,\]\n]*?['"]([\w./-]+\.(?:py|m?js|sh))['"]''')
SH_HERE = re.compile(r'''^\s*(?:export\s+|local\s+|readonly\s+)?([A-Za-z_]\w*)=["']?\$\((?:cd\s+)?["']?\$\(dirname\s''', re.M)
SH_ENV = re.compile(r'''^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*[:=]\s*['"]?([\w./-]+\.''' + SCRIPT_EXT + r''')['"]?\s*$''', re.M)
CMD_VAR = re.compile(r'''(?:python3?|node|bash|sh|pwsh)\s+(?:-[\w-]+\s+)*["']?\$(?:\{\{\s*env\.(\w+)\s*\}\}|\{?(\w+)\}?)["']?(?:\s|$)''')
STR_PATH = re.compile(r'''['"`]((?:\.{1,2}/)?[\w.-]+(?:/[\w.-]+)*\.''' + SCRIPT_EXT + r''')['"`]''')
WF_USES = re.compile(r'''^\s*-?\s*uses:\s*['"]?(\./[\w./-]+)''', re.M)
WF_WD = re.compile(r'''working-directory:\s*['"]?([\w./-]+)''')
CD_RX = re.compile(r'''(?:^|[;&|]\s*|\s)cd\s+['"]?([\w./-]+)['"]?\s*(?:&&|;)''')


def _attrs(s):
    return {m.group(1).lower(): next(g for g in m.groups()[1:] if g is not None) for m in HTML_ATTR.finditer(s)}


def _python_refs(lines):
    out = []
    i, n = 0, len(lines)
    while i < n:
        line = lines[i]
        i += 1
        if 'import' not in line or len(line) > 400:
            continue
        m = PY_FROM.match(line)
        if m:
            names = m.group(3)
            if names.strip().startswith('(') and ')' not in names:
                while i < n and ')' not in names:
                    names += ' ' + lines[i]
                    i += 1
            names = [w.split(' as ')[0].strip() for w in re.sub(r'#[^\n]*', '', names).strip('() \\').split(',')]
            names = tuple(w for w in names if re.match(r'^[A-Za-z_]\w*$', w))
            dots, mod = m.group(1), m.group(2)
            out.append(('python-relative' if dots else 'import', dots + mod, names))
            continue
        m = PY_IMP.match(line)
        if m:
            for part in m.group(1).split(','):
                out.append(('import', part.split(' as ')[0].strip(), ()))
    return out


def _split_top(s, sep):
    parts, depth, cur, q = [], 0, '', None
    i = 0
    while i < len(s):
        c = s[i]
        if q:
            cur += c
            if c == q:
                q = None
        elif c in '\'"':
            q = c
            cur += c
        elif c in '([{':
            depth += 1
            cur += c
        elif c in ')]}':
            depth -= 1
            cur += c
        elif depth == 0 and s.startswith(sep, i):
            parts.append(cur)
            cur = ''
            i += len(sep)
            continue
        else:
            cur += c
        i += 1
    parts.append(cur)
    return [p.strip() for p in parts]


def py_path_expr(expr, env, fpath, depth=0):
    """A repository-relative path for a simple Python path expression (Path(__file__).resolve().parents[1] / "x",
    os.path.join(os.path.dirname(__file__), '..', 'src'), HERE, str(ROOT / "scripts")), or None."""
    if depth > 12:
        return None
    e = re.sub(r'\.(?:resolve|absolute|expanduser)\(\)', '', expr.strip())
    m = re.match(r'^[rbuf]?([\'"])(.*)\1$', e)
    if m:
        return ('lit', m.group(2))
    if e == '__file__':
        return ('path', fpath)
    if re.match(r'^[A-Za-z_]\w*$', e):
        return env.get(e)
    parts = _split_top(e, '/')
    if len(parts) > 1:
        base = py_path_expr(parts[0], env, fpath, depth + 1)
        if not base or base[0] != 'path':
            return None
        p = base[1]
        for x in parts[1:]:
            v = py_path_expr(x, env, fpath, depth + 1)
            if not v:
                return None
            p = posixpath.join(p, v[1])
        return ('path', posixpath.normpath(p))
    m = re.match(r'^(.*)\.parent$', e)
    if m:
        v = py_path_expr(m.group(1), env, fpath, depth + 1)
        return ('path', posixpath.dirname(v[1])) if v and v[0] == 'path' else None
    m = re.match(r'^(.*)\.parents\[(\d+)\]$', e)
    if m:
        v = py_path_expr(m.group(1), env, fpath, depth + 1)
        if not v or v[0] != 'path':
            return None
        p = v[1]
        for _ in range(int(m.group(2)) + 1):
            p = posixpath.dirname(p)
        return ('path', p)
    m = re.match(r'^([\w.]+)\((.*)\)$', e, re.S)
    if m:
        fn, args = m.group(1), _split_top(m.group(2), ',')
        if fn in ('str', 'Path', 'pathlib.Path', 'os.path.abspath', 'os.path.realpath', 'os.fspath', 'os.path.normpath') and len(args) == 1:
            return py_path_expr(args[0], env, fpath, depth + 1)
        if fn == 'os.path.dirname' and len(args) == 1:
            v = py_path_expr(args[0], env, fpath, depth + 1)
            return ('path', posixpath.dirname(v[1])) if v and v[0] == 'path' else None
        if fn in ('os.path.join', 'Path', 'pathlib.Path') and len(args) > 1:
            vs = [py_path_expr(a, env, fpath, depth + 1) for a in args]
            if not all(vs) or vs[0][0] != 'path':
                return None
            return ('path', posixpath.normpath(posixpath.join(*[v[1] for v in vs])))
    return None


def python_syspath_dirs(path, lines):
    """Repository-relative folders added to sys.path by this file (only those the expression evaluator can follow)."""
    env, dirs = {}, []
    text_has = any('sys.path' in l for l in lines)
    if not text_has:
        return dirs
    for line in lines:
        if len(line) > 300:
            continue
        m = PY_ASSIGN.match(line)
        if m and m.group(1) != 'sys':
            v = py_path_expr(m.group(2), env, path)
            if v:
                env[m.group(1)] = v
            continue
        m = PY_SYSPATH.search(line)
        if m:
            v = py_path_expr(m.group(1), env, path)
            if v and v[0] == 'path':
                d = posixpath.normpath(v[1]) if v[1] else ''
                d = '' if d == '.' else d
                if not d.startswith('..') and not d.startswith('/') and d not in dirs:
                    dirs.append(d)
    return dirs


def refs_of(path, lines):
    """Every reference this file makes, as (kind, spec, extra). Read over the whole file."""
    e = ext(path)
    out = []
    text = '\n'.join(lines)
    low = text.lower()
    if e == 'py':
        out += _python_refs(lines)
        if 'subprocess' in low or 'sys.executable' in low or 'os.system' in low or 'python' in low:
            out += [('script-call', s, ()) for s in PY_SUB.findall(text)]
            out += [('script-call', s, ()) for s in CMD.findall(text)]
    if (e == 'py' and ('subprocess' in low or 'os.system' in low)) or \
            (e in JSX and ('child_process' in low or 'spawnsync' in low or 'execfile' in low)):
        # a file that starts processes and names a script path in a string: that script is run by it
        out += [('script-call', 'string:' + s, ()) for s in STR_PATH.findall(text)
                if ('/' in s or e == 'py') and (e != 'py' or s.endswith(('.py', '.sh')))]  # Python runs .py/.sh
    if e in JSX:
        if 'import' in low or 'export' in low:
            out += [('import', s, ()) for s in JS_STATIC.findall(text)]
            out += [('dynamic-import', s, ()) for s in JS_DYN.findall(text)]
        if 'require(' in low:
            out += [('require', s, ()) for s in JS_REQ.findall(text)]
            if 'child_process' in low or 'exec' in low or 'spawn' in low:
                out += [('script-call', s, ()) for s in CMD.findall(text)]
        if 'import.meta' in low:
            out += [('url-import-meta', s, ()) for s in JS_URL.findall(text)]
        if 'worker' in low or 'importscripts' in low:
            out += [('worker', s, ()) for s in JS_WORK.findall(text)]
        if '.src' in low:
            out += [('script-src', s, ()) for s in JS_SRCSET.findall(text)]
        if 'fetch(' in low:
            out += [('fetch', s, ()) for s in JS_FETCH.findall(text)]
        if 'location' in low or 'window.open' in low:
            out += [('link', s, ()) for s in JS_NAV.findall(text)]
    if e in ('html', 'htm', 'vue', 'svelte'):
        for m in HTML_TAG.finditer(text):
            tag, a = m.group(1).lower(), _attrs(m.group(2))
            if tag == 'script' and a.get('src'):
                out.append(('script-src', a['src'], ()))
            elif tag == 'link' and a.get('href'):
                rel = (a.get('rel') or '').lower()
                if 'stylesheet' in rel or a['href'].split('?')[0].lower().endswith('.css'):
                    out.append(('stylesheet', a['href'], ()))
                elif any(r in rel for r in ('modulepreload', 'preload', 'prefetch')):
                    out.append(('modulepreload', a['href'], ()))
            elif tag in ('iframe', 'frame') and a.get('src'):
                out.append(('iframe', a['src'], ()))
            elif tag in ('a', 'area') and a.get('href'):
                out.append(('link', a['href'], ()))
        for m in HTML_IMAPS.finditer(text):
            try:
                im = json.loads(m.group(1))
            except ValueError:
                continue
            vals = list((im.get('imports') or {}).values())
            for sc in (im.get('scopes') or {}).values():
                if isinstance(sc, dict):
                    vals += list(sc.values())
            out += [('import-map', v, ()) for v in vals if isinstance(v, str)]
        out += [('link', s, ()) for s in HTML_REFRESH.findall(text)]
    if e in ('css', 'html', 'htm') and '@import' in low:
        out += [('stylesheet', s, ()) for s in CSS_IMPORT.findall(text)]
    workflow = path.startswith('.github/workflows/') and e in ('yml', 'yaml')
    if workflow or e in ('sh', 'ps1', 'bat') or (e in ('yml', 'yaml') and path.startswith('.github/')):
        kind = 'workflow-run' if path.startswith('.github/') else 'script-call'
        wds = WF_WD.findall(text) if workflow else []
        # Variables: HERE=$(dirname "$0") style folders mean the script's own folder; NAME: path.mjs / NAME=path.py
        # values are substituted where a command runs "$NAME".
        here_vars = set(SH_HERE.findall(text))
        env = dict(SH_ENV.findall(text))
        for line in lines:
            if len(line) > 600:
                continue
            cds = CD_RX.findall(line)
            specs = CMD.findall(line) + CMD_EXEC.findall(line)
            specs += [env[a or b] for a, b in CMD_VAR.findall(line) if (a or b) in env]
            for s in specs:
                m = re.match(r'^\$\{?(\w+)\}?/(.+)$', s) or re.match(r'^\$\(dirname\s+"?\$(?:0|\{?BASH_SOURCE(?:\[0\])?\}?)"?\)/(.+)$', s)
                if m and (m.lastindex == 1 or m.group(1) in here_vars):
                    s = 'filedir:' + m.group(m.lastindex)
                out.append((kind, s, tuple(cds + wds)))
            for s in CMD_MOD.findall(line):
                if s not in ('pytest', 'unittest', 'py_compile'):
                    out.append((kind, 'python-module:' + s, tuple(cds + wds)))
            for m in TEST_RUN.finditer(line):
                if not re.search(r'\b(?:install|uninstall)\b', line[:m.start()]):  # pip install pytest is not a run
                    out.append((kind, 'discover:%s:%s' % (m.group(1).split()[0], m.group(2).strip()), tuple(cds + wds)))
        if kind == 'workflow-run':
            out += [(kind, s, ()) for s in WF_USES.findall(text)]
    seen, res = set(), []
    for r in out:
        if r[:2] not in seen and 0 < len(r[1]) < 300:
            seen.add(r[:2])
            res.append(r)
    return res


COMMENT_RX = {
    'c': re.compile(r'/\*[\s\S]*?\*/|(?<![:\w\'"`\\/])//[^\n]*'),
    'html': re.compile(r'<!--[\s\S]*?-->'),
    'py': re.compile(r'(?:^|(?<=\s))#[^\n]*|"""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\''),
    'hash': re.compile(r'(?:^|(?<=\s))#[^\n]*'),
}


def comment_spans(path, text):
    """Sorted (start, end) character spans of comments (and Python docstrings / triple-quoted strings)."""
    e = ext(path)
    rxs = []
    if e in JSX or e == 'css':
        rxs.append(COMMENT_RX['c'])
    if e in ('html', 'htm', 'vue', 'svelte'):
        rxs.append(COMMENT_RX['html'])
    if e == 'py':
        rxs.append(COMMENT_RX['py'])
    if e in ('sh', 'yml', 'yaml', 'toml', 'r', 'rb', 'ps1'):
        rxs.append(COMMENT_RX['hash'])
    spans = []
    for rx in rxs:
        spans += [m.span() for m in rx.finditer(text)]
    return sorted(spans)


def in_spans(spans, pos):
    import bisect
    k = bisect.bisect_right(spans, (pos, float('inf'))) - 1
    return k >= 0 and spans[k][0] <= pos < spans[k][1]


class Resolver:
    """Resolves references to estate files (any repository) by path, estate URL, directory index, timestamp
    family (older version -> kept newest member) and duplicate blob (path -> the copy kept elsewhere)."""

    def __init__(self, files, metas):
        self.files = files
        self.by_path = {(f['repo'], f['path']): i for i, f in enumerate(files)}
        self.fam = {}
        for i, f in enumerate(files):
            if STAMP.search(f['path']):
                self.fam[(f['repo'], STAMP.sub('#', f['path']))] = i
        self.dups = {}
        for r, m in metas.items():
            for p, tgt in (m.get('dups') or {}).items():
                self.dups[(r, p)] = tgt
        self.listing = collections.defaultdict(list)
        for i, f in enumerate(files):
            self.listing[f['repo']].append((f['path'], i))
        self.repos = {r.lower(): r for r in metas}
        # cosmic is served on its own domain (Pages custom domain, set in repo settings; no CNAME file in the repo)
        self.hosts = {'globalgrid2050.com': 'globalgrid2050', 'www.globalgrid2050.com': 'globalgrid2050', 'code.globalgrid2050.com': 'cosmic'}
        for r, m in metas.items():
            if m.get('cname'):
                self.hosts[m['cname'].lower()] = r
                self.hosts['www.' + m['cname'].lower()] = r
        self.hosts = {h: r for h, r in self.hosts.items() if r in metas}
        self.pages_root = {}
        for r in metas:
            self.pages_root[r] = 'docs' if (r, 'index.html') not in self.by_path and (r, 'docs/index.html') in self.by_path else ''
        hosts = '|'.join(re.escape(h) for h in sorted(self.hosts, key=len, reverse=True))
        self.url_rx = re.compile(r'''https?://(?:ventusltd\.github\.io/|raw\.githubusercontent\.com/ventusltd/|'''
                                 r'''cdn\.jsdelivr\.net/gh/ventusltd/|github\.com/ventusltd/''' +
                                 ((r'|(?:%s)(?=[/\'"`\s)<]|$)' % hosts) if hosts else '') +
                                 r''')[^\s'"`)<>\]\\{}$|*]*''', re.I)

    def lookup(self, repo, p, depth=0):
        """(index, via) for repository path p (no leading slash; '' or a trailing slash means a folder)."""
        folder = p == '' or p.endswith('/')
        p = posixpath.normpath(p) if p not in ('', '/') else ''
        p = '' if p == '.' else p
        if p.startswith('..') or p.startswith('/'):
            return None
        cands = [] if folder else [p, p + '.js', p + '.mjs', p + '.ts', p + '/index.js']
        for c in cands:
            if (repo, c) in self.by_path:
                return self.by_path[(repo, c)], ''
        for c in ([p + '/index.html', p + '/index.htm'] if p else ['index.html', 'index.htm']):
            if (repo, c) in self.by_path:
                return self.by_path[(repo, c)], 'index'
        for c in cands[:3]:
            if STAMP.search(c) and (repo, STAMP.sub('#', c)) in self.fam:
                return self.fam[(repo, STAMP.sub('#', c))], 'family'
        if depth < 3:
            for c in cands[:1]:
                if (repo, c) in self.dups:
                    r2, p2 = self.dups[(repo, c)]
                    hit = self.lookup(r2, p2, depth + 1)
                    if hit:
                        return hit[0], '+'.join(x for x in ('duplicate', hit[1]) if x)
        return None

    def url(self, u):
        """(repo, path) for an absolute URL into the estate, or None."""
        try:
            s = urllib.parse.urlsplit(u.strip())
        except ValueError:
            return None
        host = (s.hostname or '').lower()
        parts = [urllib.parse.unquote(x) for x in s.path.split('/')]
        trail = s.path.endswith('/')
        parts = [x for x in parts if x]
        repo, rest = None, None
        if host == 'ventusltd.github.io' and parts:
            repo, rest = self.repos.get(parts[0].lower()), parts[1:]
        elif host in self.hosts:
            repo, rest = self.hosts[host], parts
        elif host == 'raw.githubusercontent.com' and len(parts) >= 3 and parts[0].lower() == 'ventusltd':
            repo = self.repos.get(parts[1].lower())
            rest = parts[5:] if parts[2] == 'refs' and len(parts) > 4 and parts[3] in ('heads', 'tags') else parts[3:]
        elif host == 'cdn.jsdelivr.net' and len(parts) >= 3 and parts[0] == 'gh' and parts[1].lower() == 'ventusltd':
            repo, rest = self.repos.get(parts[2].split('@')[0].lower()), parts[3:]
        elif host in ('github.com', 'www.github.com') and len(parts) >= 5 and parts[0].lower() == 'ventusltd' \
                and parts[2] in ('blob', 'raw'):
            repo, rest = self.repos.get(parts[1].lower()), parts[4:]
            trail = False
            if not rest:
                return None
        if not repo:
            return None
        return repo, '/'.join(rest) + ('/' if trail and rest else '')

    def resolve_url(self, u):
        t = self.url(u)
        if not t:
            return None
        repo, p = t
        hit = self.lookup(repo, p)
        if not hit and self.pages_root.get(repo):
            hit = self.lookup(repo, posixpath.join(self.pages_root[repo], p) + ('/' if p.endswith('/') else ''))
        if hit:
            return hit[0], '+'.join(x for x in ('url', hit[1]) if x)
        return None

    def resolve_path(self, f, spec, kind):
        """A path or URL written in file f -> (index, via) or None."""
        spec = spec.strip()
        if not spec or spec.startswith(('#', 'data:', 'mailto:', 'javascript:', 'tel:')):
            return None
        if re.match(r'^(?:https?:)?//', spec, re.I):
            return self.resolve_url('https:' + spec if spec.startswith('//') else spec)
        if re.match(r'^[a-z][a-z0-9+.-]*:', spec, re.I) or '${' in spec or '{{' in spec:
            return None
        path_part = urllib.parse.unquote(spec.split('#')[0].split('?')[0])
        if not path_part:
            return None
        repo = f['repo']
        if path_part.startswith('/'):
            segs = path_part.lstrip('/').split('/', 1)
            if repo in self.hosts.values():
                cands = [(repo, path_part.lstrip('/'))]
            elif segs[0].lower() == repo.lower():
                cands = [(repo, segs[1] if len(segs) > 1 else '')]
            elif segs[0].lower() in self.repos:
                cands = [(self.repos[segs[0].lower()], segs[1] if len(segs) > 1 else '')]
            else:
                cands = [(repo, path_part.lstrip('/'))]
            for r, p in cands:
                hit = self.lookup(r, p + ('/' if path_part.endswith('/') and p else ''))
                if hit:
                    return hit
            return None
        if not path_part.startswith('.'):
            bare_is_package = kind in ('import', 'require', 'dynamic-import') and ext(f['path']) not in ('html', 'htm')
            if bare_is_package:
                return None
        base = posixpath.dirname(f['path'])
        trail = '/' if path_part.endswith('/') else ''
        hit = self.lookup(repo, posixpath.join(base, path_part) + trail)
        if hit:
            return hit
        doc_relative = kind in ('script-src', 'stylesheet', 'modulepreload', 'iframe', 'link', 'fetch', 'worker', 'import-map')
        root = self.pages_root.get(repo, '')
        if doc_relative and base != root:
            hit = self.lookup(repo, posixpath.join(root, path_part) + trail)
            if hit:
                return hit[0], '+'.join(x for x in ('pages-root', hit[1]) if x)
        return None

    def resolve_python(self, f, spec, names, syspath):
        """Python module spec (dots + dotted name) and imported names -> list of (index, via, kind)."""
        out = []
        dots = len(spec) - len(spec.lstrip('.'))
        mod = spec.lstrip('.').replace('.', '/')
        repo = f['repo']
        base = posixpath.dirname(f['path'])
        for _ in range(max(0, dots - 1)):
            base = posixpath.dirname(base)

        def mod_in(d, m):
            for c in ([posixpath.join(d, m + '.py'), posixpath.join(d, m, '__init__.py')] if m else
                      [posixpath.join(d, '__init__.py')]):
                c = posixpath.normpath(c)
                if (repo, c) in self.by_path:
                    return self.by_path[(repo, c)]
                if STAMP.search(c) and (repo, STAMP.sub('#', c)) in self.fam:
                    return self.fam[(repo, STAMP.sub('#', c))]
            return None
        roots = [(base, '')] if dots else [(base, ''), ('', '')] + [(d, 'sys-path') for d in syspath]
        kind = 'python-relative' if dots else 'import'
        for d, how in roots:
            found = []
            pkg = posixpath.join(d, mod) if mod else d
            for n in names:  # from pkg import submodule
                j = mod_in(pkg, n)
                if j is not None:
                    found.append(j)
            j = mod_in(d, mod) if mod else None
            if j is not None:
                found.append(j)
            if not found and not mod and dots:
                j = mod_in(d, '')
                if j is not None:
                    found.append(j)
            if found:
                return [(j, '', how or kind) for j in found]
        return out

    def discover(self, f, spec, bases):
        """Files a test runner collects: [(index, via)]. Paths given on the command line narrow the search; with
        none, the repository root (or the cd / working-directory folder) is searched."""
        _, tool, args = spec.split(':', 2)
        toks = args.split()
        repo = f['repo']
        if tool == 'unittest':
            if 'discover' in toks:
                d, pat = '.', 'test*.py'
                for k, v in zip(toks, toks[1:]):
                    if k in ('-s', '--start-directory'):
                        d = v
                    elif k in ('-p', '--pattern'):
                        pat = v
                rules, paths = [lambda n, pat=pat.strip('\'"'): fnmatch.fnmatch(n, pat)], [d]
            else:
                mods = [t for t in toks if not t.startswith('-')]
                if not mods:
                    rules, paths = [lambda n: fnmatch.fnmatch(n, 'test*.py')], ['.']
                else:
                    out = []
                    for m in mods:
                        p = m if m.endswith('.py') else m.replace('.', '/') + '.py'
                        hit = self.resolve_script(f, p, bases)
                        if hit:
                            out.append((hit[0], 'discover'))
                    return out
        elif tool == 'py_compile':  # python -m py_compile a.py b.py: those files, checked by the workflow
            out = []
            for t in toks:
                hit = self.resolve_script(f, t, bases) if t.endswith('.py') else None
                if hit:
                    out.append((hit[0], 'discover'))
            return out
        elif tool == 'pytest':
            rules = [lambda n: fnmatch.fnmatch(n, 'test_*.py') or fnmatch.fnmatch(n, '*_test.py') or n == 'conftest.py']
            skip = False
            paths = []
            for t in toks:
                if skip:
                    skip = False
                    continue
                if t in ('-k', '-m', '-p', '-c', '-o', '--rootdir', '--maxfail', '--tb', '--junitxml', '--cov', '-n'):
                    skip = True
                    continue
                if not t.startswith('-') and '=' not in t and not t.startswith(('"', "'")):
                    paths.append(t.split('::')[0])
            paths = paths or ['.']
        else:  # node --test
            rules = [lambda n: re.match(r'^(?:test|.*[.\-_]test|test[\-_].*)\.[cm]?js$', n) is not None]
            paths = [t.strip('\'"') for t in toks if not t.startswith('-')] or ['.']
        out = []
        for b in ([''] + list(bases)):
            for p in paths:
                p = posixpath.normpath(posixpath.join(b, p))
                if p.startswith('..'):
                    continue
                p = '' if p == '.' else p
                for path, i in self.listing[repo]:
                    if path == p or (any(c in p for c in '*?[') and fnmatch.fnmatch(path, p)):
                        out.append((i, 'discover'))
                    elif (not p or path.startswith(p + '/')) and (
                            any(r(path.rsplit('/', 1)[-1]) for r in rules) or
                            (tool == 'node' and re.search(r'(?:^|/)test/[^/]*\.[cm]?js$', path[len(p):].lstrip('/')))):
                        out.append((i, 'discover'))
            if out:
                break
        return out

    def resolve_script(self, f, spec, bases):
        """A script path in a command line -> (index, via) or None. Repository root first (workflows and most
        commands run there), then the folders named by cd / working-directory, then the file's own folder."""
        repo = f['repo']
        if spec.startswith('python-module:'):
            m = spec.split(':', 1)[1].replace('.', '/')
            for c in (m + '.py', m + '/__main__.py', m + '/__init__.py'):
                if (repo, c) in self.by_path:
                    return self.by_path[(repo, c)], 'root'
            return None
        if spec.startswith('filedir:'):
            p = posixpath.normpath(posixpath.join(posixpath.dirname(f['path']), spec[8:]))
            hit = self.lookup(repo, p) if not p.startswith('..') else None
            return (hit[0], 'shell-dir') if hit and not hit[1] else None
        string = spec.startswith('string:')
        if string:
            spec = spec[7:]
        if '$' in spec or '{' in spec:
            return None
        spec = spec.strip('\'"')
        if '*' in spec:  # a glob such as tools/*/proof.mjs: every estate file it matches (first hit returned here)
            hits = self.glob(f, spec, bases)
            return hits[0] if hits else None
        if spec.startswith('/'):
            return None
        tries = [('', 'root')] + [(b, 'root') for b in bases] + [(posixpath.dirname(f['path']), '')]
        if string:
            tries = [(b, 'string' if not v else v + '+string') for b, v in tries]
        for b, via in tries:
            p = posixpath.normpath(posixpath.join(b, spec))
            if p.startswith('..'):
                continue
            if (repo, p) in self.by_path:
                return self.by_path[(repo, p)], via
            if STAMP.search(p) and (repo, STAMP.sub('#', p)) in self.fam:
                return self.fam[(repo, STAMP.sub('#', p))], '+'.join(x for x in (via, 'family') if x)
        return None

    def glob(self, f, spec, bases):
        for b in [''] + list(bases) + [posixpath.dirname(f['path'])]:
            pat = posixpath.normpath(posixpath.join(b, spec))
            hits = [(i, 'glob') for path, i in self.listing[f['repo']] if fnmatch.fnmatchcase(path, pat)]
            if hits:
                return hits
        return []

    def edges_of(self, i):
        """[(target, kind, via)] for file i, and its unresolved external specs."""
        f = self.files[i]
        out, ext_specs, used = [], [], set()
        url_out = {}  # index in out -> the absolute URL it was written as
        for kind, spec, extra in f['refs']:
            if kind in ('import', 'python-relative') and f['path'].endswith('.py'):
                hits = self.resolve_python(f, spec, extra, f.get('syspath', []))
                for j, via, k in hits:
                    out.append((j, k, via))
                if not hits:
                    ext_specs.append(spec)
                continue
            if kind in ('script-call', 'workflow-run') and spec.startswith('discover:'):
                out += [(j, kind, via) for j, via in self.discover(f, spec, extra)]
                continue
            if kind in ('script-call', 'workflow-run') and '*' in spec and '$' not in spec:
                out += [(j, kind, via) for j, via in self.glob(f, spec.strip('\'"'), extra)]
                continue
            if kind in ('script-call', 'workflow-run'):
                if kind == 'workflow-run' and spec.startswith('./') and not re.search(r'\.\w+$', spec):
                    hit = None
                    for c in ('action.yml', 'action.yaml'):
                        hit = hit or self.resolve_script(f, posixpath.join(spec, c), ())
                else:
                    hit = self.resolve_script(f, spec, extra)
                if hit:
                    out.append((hit[0], kind, hit[1]))
                continue
            hit = self.resolve_path(f, spec, kind)
            if re.match(r'^(?:https?:)?//', spec, re.I):
                used.add(spec.rstrip('.,;:'))
            if hit:
                if re.match(r'^https?://', spec, re.I):
                    url_out[len(out)] = spec.rstrip('.,;:')
                out.append((hit[0], kind, hit[1]))
            elif kind in EXT_KINDS:
                ext_specs.append(spec)
        if 'http' in f['low']:
            spans = None
            in_code = {}  # url -> True if any occurrence lies outside comments
            for m in self.url_rx.finditer(f['text']):
                u = m.group(0).rstrip('.,;:')
                if f['text'][m.end():m.end() + 1] in ('$', '{'):
                    continue
                if spans is None:
                    spans = comment_spans(f['path'], f['text'])
                in_code[u] = in_code.get(u, False) or not in_spans(spans, m.start())
            # contextual references written as URLs that occur only in comments become mentions
            for n, spec in url_out.items():
                if in_code.get(spec) is False:
                    out[n] = (out[n][0], 'comment-url', out[n][2])
            for u, code in in_code.items():
                if u in used:
                    continue
                hit = self.resolve_url(u)
                if hit:
                    out.append((hit[0], 'estate-url' if code else 'comment-url', hit[1]))
        return [(j, k, v) for j, k, v in out if j != i], ext_specs


# ---------------------------------------------------------------- function: effects, stage, role, pattern, entry
EFFECTS = {
    'dom': re.compile(r'\bdocument\.|\bwindow\.|\.innerHTML\b|getElementById|querySelector|createElement\(|appendChild\(|'
                      r'\.getContext\(|\bd3\.select|\bL\.map\(|maplibregl\.|new\s+THREE\.|<canvas|<svg\b'),
    'network': re.compile(r'\bfetch\(|XMLHttpRequest|\baxios\b|new\s+WebSocket|EventSource\(|\brequests\.(?:get|post|put|Session)|'
                          r'urllib\.request|urlopen\(|http\.client|\baiohttp\b|\bhttpx\b|(?:^|\s)curl\s|(?:^|\s)wget\s|sendBeacon'),
    'storage': re.compile(r'localStorage|sessionStorage|indexedDB|\bduckdb\b|\bsqlite3\b|\.parquet\b|caches\.open|document\.cookie'),
    'filesystem': re.compile(r'(?<![\w.])open\(|\bos\.(?:remove|unlink|makedirs|mkdir|rename|walk|listdir)\b|\bshutil\.|\bpathlib\b|'
                             r'readFileSync|writeFileSync|\breadFile\(|\bwriteFile\(|require\([\'"](?:node:)?fs[\'"]\)|'
                             r'from\s+[\'"](?:node:)?fs(?:/promises)?[\'"]|json\.(?:dump|load)\(|\.to_csv\(|read_csv\(|np\.(?:save|load)\('),
    'process': re.compile(r'\bsubprocess\b|os\.system\(|child_process|process\.exit\(|sys\.exit\(|\bspawn\(|\bexecSync\(|Popen\('),
}
WRITES = re.compile(r'(?<![\w.])open\([^)\n]*[\'"][wax]b?\+?[\'"]|writeFileSync|\bwriteFile\(|json\.dump\(|\.to_csv\(|'
                    r'\.to_parquet\(|\.write_text\(|\.write_bytes\(|\bCOPY\b[^\n]*\bTO\b|np\.save\(|savefig\(')
READS = re.compile(r'(?<![\w.])open\(|readFileSync|\breadFile\(|json\.load\(|read_csv\(|read_parquet|pd\.read_|np\.load\(|'
                   r'\.read_text\(|\bfetch\(|XMLHttpRequest|urlopen\(|requests\.get')
DRAW = re.compile(r'\.getContext\(|<canvas|<svg\b|\.fillRect\(|\.stroke\(|\.fill\(|drawArrays|drawElements|'
                  r'\.beginPath\(|\bmatplotlib\b|\bplt\.|\.innerHTML\b|createElement\(|addLayer\(|maplibregl\.|\bL\.map\(')
EVENTS = re.compile(r'addEventListener\(|\bon(?:click|change|input|key\w+|mouse\w+|pointer\w+|touch\w+|submit)\b|'
                    r'history\.pushState|hashchange|popstate|\brouter\b|\bnavigate\(')
DOMAIN = [
    ('geodesy', set('haversine bearing bearings geodesy geodesic geodetic latlon latlng lat lng lon longitude latitude coord '
                    'coords coordinate coordinates projection utm wgs84 osgb bng easting northing distance distances geohash '
                    'mercator vincenty azimuth geojson km elevation terrain lidar polygon geodesic'.split())),
    ('electrical', set('voltage volt volts kv ampacity amps amp cable cables conductor derating impedance resistance reactance '
                       'ohm ohms transformer busbar fault earthing kva mva inverter sld substation switchgear feeder '
                       'vdrop electrical current watts phase harmonic rating'.split())),
    ('energy-data', set('generation prices price market markets repd elexon bmrs tariff demand interconnector interconnectors '
                        'carbon intensity mwh capacity dno tso neso ukpn ssen datacentre auction fuelinst wind solar '
                        'register pipeline'.split())),
]
# Cheap substring gates (on lower-case text) before each costly expression: same results, much faster.
GATES = {
    'dom': ('document.', 'window.', 'innerhtml', 'getelementbyid', 'queryselector', 'createelement', 'appendchild',
            'getcontext', 'd3.select', 'l.map(', 'maplibregl', 'three', '<canvas', '<svg'),
    'network': ('fetch(', 'xmlhttprequest', 'axios', 'websocket', 'eventsource', 'requests.', 'urllib', 'urlopen',
                'http.client', 'aiohttp', 'httpx', 'curl', 'wget', 'sendbeacon'),
    'storage': ('localstorage', 'sessionstorage', 'indexeddb', 'duckdb', 'sqlite3', '.parquet', 'caches.open', 'document.cookie'),
    'filesystem': ('open(', 'os.', 'shutil', 'pathlib', 'readfile', 'writefile', 'fs', 'json.dump', 'json.load', 'to_csv',
                   'read_csv', 'np.save', 'np.load'),
    'process': ('subprocess', 'os.system', 'child_process', 'process.exit', 'sys.exit', 'spawn(', 'execsync', 'popen('),
    'writes': ('open(', 'writefile', 'json.dump', 'to_csv', 'to_parquet', 'write_text', 'write_bytes', 'copy', 'np.save', 'savefig'),
    'reads': ('open(', 'readfile', 'json.load', 'read_csv', 'read_parquet', 'pd.read_', 'np.load', 'read_text', 'fetch(',
              'xmlhttprequest', 'urlopen', 'requests.get'),
    'draw': ('getcontext', '<canvas', '<svg', 'fillrect', '.stroke(', '.fill(', 'drawarrays', 'drawelements', 'beginpath',
             'matplotlib', 'plt.', 'innerhtml', 'createelement', 'addlayer', 'maplibregl', 'l.map('),
    'events': ('addeventlistener', 'onclick', 'onchange', 'oninput', 'onkey', 'onmouse', 'onpointer', 'ontouch', 'onsubmit',
               'pushstate', 'hashchange', 'popstate', 'router', 'navigate('),
}


def gate(f, key):
    low = f['low']
    return any(t in low for t in (GATES[key] if isinstance(key, str) else key))


GENERIC_NAMES = set('main init setup render update run test get set handler constructor start draw resize onload tostring '
                    'apply build create load parse fetch reset clear close open show hide toggle format process handle '
                    'helper wrapper default index value values items element elements status error errors config '
                    'options callback listener refresh redraw remove append insert select filter search compute '
                    'calculate validate normalize normalise convert transform write read save print debug log '
                    'escape escapehtml sleep delay noop'.split())


def effects_of(f):
    e = ext(f['path'])
    text = f['text']
    eff = {k for k, rx in EFFECTS.items() if gate(f, k) and rx.search(text)}
    if e in ('html', 'htm', 'css', 'vue', 'svelte'):
        eff.add('dom')
    if e in ('sh', 'ps1', 'bat') or f['path'].startswith('.github/workflows/'):
        eff.add('process')
    f['effects'] = sorted(eff)
    f['writes'] = gate(f, 'writes') and bool(WRITES.search(text))
    f['reads'] = (gate(f, 'reads') and bool(READS.search(text))) or bool(eff & {'network', 'storage'})
    f['draw_n'] = (len(DRAW.findall(text)) if gate(f, 'draw') else 0) + (5 if e in ('html', 'htm', 'css') else 0)
    f['event_n'] = len(EVENTS.findall(text)) if gate(f, 'events') else 0
    f['entry_main'] = bool(re.search(r'''if\s+__name__\s*==\s*['"]__main__['"]''', text)) or \
        bool(f['lines'] and f['lines'][0].startswith('#!'))


def stage_of(f):
    """The documented stage rule (module docstring)."""
    if 'dom' in f['effects'] or f['draw_n'] or f['writes']:
        return 'output'
    if f['reads'] or set(f['effects']) & {'network', 'storage', 'filesystem'}:
        return 'ingest'
    if not f['effects'] and f['defs'] and any(k != 'workflow' for n, k, i in f['defs']):
        return 'transform'
    return 'unknown'


def role_of(f):
    """The documented role rule (module docstring): first match wins."""
    path = f['path']
    e = ext(path)
    name = path.rsplit('/', 1)[-1].lower()
    pw = set(words_of(path))
    kind = f.get('kind') or kind_of(path, f['lines'])
    if kind == 'test' or pw & {'test', 'tests', 'spec', 'specs', 'smoke'}:
        return 'test'
    if kind == 'workflow' or path.startswith('.github/') or e in ('sh', 'ps1', 'bat') or pw & {'ci', 'workflow', 'workflows', 'deploy', 'release'}:
        return 'automation'
    if e in ('toml', 'yml', 'yaml') or re.match(r'(config|settings|manifest)\b', name):
        return 'docs-config'
    stem_words = name_words(name)
    folder_words = name_words(path.rsplit('/', 1)[0]) if '/' in path else []
    def_words = set()
    for n, k, i in f['defs']:
        def_words.update(words_of(n))
    vw = []
    for v in f.get('vedic') or []:
        vw += words_of(' '.join(str(v.get(x) or '') for x in ('periodic_category', 'estate_group', 'discipline')))
    best, best_s = None, 1
    for role, kws in DOMAIN:
        s = sum(1 for w in def_words if w in kws) + 2 * sum(1 for w in set(stem_words) if w in kws) + \
            sum(1 for w in set(folder_words[-1:]) if w in kws) + 2 * sum(1 for w in set(vw) if w in kws)
        if s > best_s:
            best, best_s = role, s
    if best:
        return best
    if kind in ('page', 'style sheet'):
        return 'render'
    if 'dom' in f['effects'] or f['draw_n']:
        return 'interaction' if f['event_n'] > f['draw_n'] else 'render'
    if 'storage' in f['effects'] or f['writes']:
        return 'storage'
    if f['reads'] or 'network' in f['effects'] or \
            any(re.match(r'(fetch|load|parse|read|decode)', n, re.I) for n, k, i in f['defs']):
        return 'ingest'
    if not f['effects'] and f['defs']:
        return 'transform'
    return 'other'


def family_of(name):
    fam = re.sub(r'(?:[_\-]?[vV]?\d+)+$', '', name)
    return fam if len(fam) >= 5 and fam.lower().replace('_', '') not in GENERIC_NAMES else ''


def assign_patterns(files, leaks):
    holders = collections.defaultdict(set)
    for i, f in enumerate(files):
        for n, k, ln in f['defs']:
            if k in ('function', 'class'):
                fam = family_of(n)
                if fam:
                    holders[fam].add(i)
    for i, f in enumerate(files):
        best = None
        for fam in {family_of(n) for n, k, ln in f['defs'] if k in ('function', 'class')}:
            c = len(holders.get(fam, ()))
            if fam and 2 <= c <= 100 and not leaks(fam):
                key = (c, -len(fam), fam)
                if best is None or key < best[0]:
                    best = (key, fam)
        f['pattern'] = best[1] if best else ''
        f['pattern_n'] = best[0][0] if best else 0


def package_entries(metas, by_path):
    """Files named as main, bin or exports, or run by a script command, in any package.json."""
    out = set()
    for repo, meta in metas.items():
        for ppath, pkg in meta['packages'].items():
            if not isinstance(pkg, dict):
                continue
            base = posixpath.dirname(ppath)
            targets = []
            for key in ('main', 'module', 'browser', 'bin', 'exports'):
                v = pkg.get(key)
                stack = [v]
                while stack:
                    x = stack.pop()
                    if isinstance(x, str):
                        targets.append(x)
                    elif isinstance(x, dict):
                        stack += list(x.values())
                    elif isinstance(x, list):
                        stack += x
            scripts = pkg.get('scripts')
            if isinstance(scripts, dict):  # npm scripts: "build": "node scripts/build.mjs"
                for cmd in scripts.values():
                    if isinstance(cmd, str):
                        targets += [s for s in CMD.findall(cmd) + CMD_EXEC.findall(cmd) if '$' not in s]
            for t in targets:
                p = posixpath.normpath(posixpath.join(base, t))
                for c in (p, p + '.js', p + '/index.js'):
                    if (repo, c) in by_path:
                        out.add(by_path[(repo, c)])
                        break
    return out


# ---------------------------------------------------------------- synopsis (evidence only)
# Known hosts -> plain names. A URL to an unknown host counts only where it is fetched, and then by host name.
HOSTS = [
    (r'raw\.githubusercontent\.com/ventusltd/([\w.-]+)', lambda m: '%s data' % m.group(1)),
    (r'ventusltd\.github\.io/([\w.-]+)', lambda m: '%s data' % m.group(1)),
    (r'api\.postcodes\.io', 'postcodes.io'), (r'overpass', 'OpenStreetMap (Overpass)'),
    (r'environment\.data\.gov\.uk', 'Environment Agency'), (r'basemaps\.cartocdn\.com', 'CARTO basemap'),
    (r'nominatim', 'OpenStreetMap Nominatim'), (r'elexon|bmrs', 'Elexon BMRS'),
    (r'nationalgrideso\.com|neso\.energy', 'NESO data portal'),
    (r'ukpowernetworks\.opendatasoft\.com|ukpowernetworks', 'UK Power Networks open data'),
    (r'ssen\.co\.uk|ssen-', 'SSEN'), (r'tile\.openstreetmap\.org', 'OpenStreetMap tiles'),
    (r'api\.github\.com', 'GitHub API'), (r'carbonintensity\.org\.uk', 'Carbon Intensity API'),
    (r'api\.os\.uk', 'Ordnance Survey'), (r'opentopodata|open-elevation', 'open elevation data'),
]
NOT_DATA = re.compile(r'cdn\.|jsdelivr|unpkg|cdnjs|fonts\.(googleapis|gstatic)|w3\.org|schema\.org|^github\.com|'
                      r'shields\.io|googletagmanager|creativecommons|spdx\.org|example\.(com|org)|localhost', re.I)
URL_RX = re.compile(r'''https?://[^\s'"`)<>{}\\]+''')
FETCH_URL = re.compile(r'''(?:fetch|axios(?:\.get)?|requests\.(?:get|post)|urlopen|read_csv|read_json|read_parquet|'''
                       r'''read_file|getJSON|\.load)\(\s*[fr]?[`'"](https?://[^`'"\s]+)''')
DATA_FILE = re.compile(r'''[`'"/]([\w.\-]+\.(?:geojson|topojson|json|csv|parquet|pmtiles|xlsx|gpkg|kml|gpx))(?:\?[^`'"]*)?[`'"]''', re.I)
LAYER_ID = re.compile(r'''add(?:Layer|Source)\(\s*(?:\{[^}]{0,200}?\bid\s*:\s*)?['"]([\w\- ]{3,40})['"]''')
UI_TEXT = re.compile(r'<(h[1-3]|button|label|title)\b[^>]*>([^<]{3,60})</\1>', re.I)
DATA_STOP = {'data', 'latest', 'final', 'new', 'old', 'index', 'all', 'export', 'output', 'out', 'tmp', 'test',
             'sample', 'demo', 'package', 'lock', 'manifest', 'config', 'settings', 'tsconfig', 'src', 'layer', 'source',
             'json', 'geojson', 'csv', 'parquet', 'min', 'v', 'file', 'files'}
NOUNS = [(r'\b(?:a)[-_ ]roads?\b', 'A roads'), (r'\b(?:b)[-_ ]roads?\b', 'B roads'), (r'\bmotorways?\b', 'motorways'),
         (r'\bsubstations?\b', 'substations'), (r'\boverhead[-_ ]lines?\b|\bohl\b', 'overhead lines (OHL)'),
         (r'\bunderground[-_ ]cables?\b', 'underground cables'), (r'\bcables?\b', 'cables'), (r'\bsolar\b', 'solar'),
         (r'\bbess\b|\bbattery[-_ ]storage\b', 'battery storage (BESS)'), (r'\brepd\b', 'the REPD register'),
         (r'\binterconnectors?\b', 'interconnectors'), (r'\btransformers?\b', 'transformers'),
         (r'\bwind\b', 'wind'), (r'\blidar\b', 'LiDAR terrain'), (r'\bpostcodes?\b', 'postcodes')]
NOUN_RX = [(re.compile(r), p) for r, p in NOUNS]
NOUN_ANY = re.compile('|'.join('(?:%s)' % r for r, p in NOUNS))
VOLT_RX = re.compile(r'(?<![\w.])(\d{2,3})\s?kv(?:\s?/\s?(\d{3})\s?v)?\b')
KIND_LABEL = {'page': 'Page', 'style sheet': 'Style sheet', 'workflow': 'Workflow', 'test': 'Test',
              'Python CLI': 'Python tool', 'Python module': 'Python module', 'JavaScript module': 'JavaScript module',
              'TypeScript module': 'TypeScript module', 'script': 'Script', 'shell script': 'Shell script',
              'PowerShell script': 'PowerShell script', 'batch script': 'Batch script', 'configuration': 'Configuration',
              'SQL query': 'SQL query', 'component': 'Component', 'shader': 'Shader'}
LAYER_STOP = {'style', 'source', 'data', 'layer', 'base', 'basemap', 'background', 'find', 'main', 'default', 'points',
              'lines', 'polygons', 'labels', 'highlight', 'selected', 'hover', 'temp', 'tmp', 'osm', 'tiles', 'raster'}
MAP_RX = re.compile(r'maplibregl\.|\bL\.map\(|addLayer\(|new\s+ol\.Map|mapboxgl\.|leaflet', re.I)


def data_phrase(name):
    """A data file or layer name in words: 132kv_ohl.geojson -> 132kV overhead lines; a_roads -> A roads."""
    ws = name_words(name)
    out, i = [], 0
    while i < len(ws):
        w = ws[i]
        nxt = ws[i + 1] if i + 1 < len(ws) else ''
        if w in ('a', 'b') and nxt in ('road', 'roads'):
            out.append(w.upper() + ' roads')
            i += 2
            continue
        i += 1
        if w in DATA_STOP or w.isdigit() or re.match(r'^v\d+$', w):
            continue
        m = UNIT_RX.match(w)
        if m:
            out.append(m.group(1) + UNITS[m.group(2).lower()])
        elif w == 'ohl':
            out.append('overhead lines')
        elif w == 'ugc':
            out.append('underground cables')
        elif w in TERMS:
            out.append(TERMS[w][0])
        else:
            out.append(w)
    return ' '.join(out)


def pages_url(meta, path, has_index):
    """Public address of a page, only where the repository shows Pages evidence (CNAME, .nojekyll, a Pages
    workflow, or its own files naming ventusltd.github.io/<repo>)."""
    base = meta.get('pages')
    if not base:
        return ''
    e = ext(path)
    d = posixpath.dirname(path)
    if e in ('html', 'htm'):
        name = path.rsplit('/', 1)[-1]
        return base + (d + '/' if d else '') if name.lower() in ('index.html', 'index.htm') else base + path
    if has_index(meta['repo'], d):
        return base + (d + '/' if d else '')
    return ''


def join_words(xs):
    xs = list(xs)
    return xs[0] if len(xs) == 1 else ', '.join(xs[:-1]) + ' and ' + xs[-1] if xs else ''


def synopsis_of(f, meta, has_index, repo_t):
    """One or two sentences: kind + subject, verb, key elements, sources, where it runs. Evidence only."""
    text = f['text']
    sources, seen_src = [], set()
    fetched = FETCH_URL.findall(text) if gate(f, ('fetch', 'axios', 'requests.', 'urlopen', 'read_', 'getjson', '.load(')) else []
    fetched_set = set(fetched)
    for u in fetched + (URL_RX.findall(text) if 'http' in f['low'] else []):
        host = re.sub(r'^https?://(www\.)?', '', u)
        if NOT_DATA.search(host):
            continue
        name = None
        for rx, nm in HOSTS:
            m = re.search(rx, host, re.I)
            if m:
                name = nm(m) if callable(nm) else nm
                break
        if name is None and u in fetched_set:
            name = host.split('/')[0]
        if name and name.lower() != ('%s data' % f['repo']).lower() and name.lower() not in seen_src:
            seen_src.add(name.lower())
            sources.append(name)
    objects = []

    def add(p):
        p = p.strip()
        if len(p) < 2 or len(p) > 50:
            return
        lo = p.lower()
        for i, o in enumerate(objects):
            if lo in o.lower():
                return
            if o.lower() in lo:
                objects[i] = p
                return
        objects.append(p)
    for fn in (DATA_FILE.findall(text)[:20] if gate(f, ('.json', '.geojson', '.csv', '.parquet', '.pmtiles', '.xlsx', '.gpkg', '.kml', '.gpx')) else []):
        if fn.lower() not in ('package.json', 'package-lock.json', 'tsconfig.json', 'manifest.json'):
            add(data_phrase(fn))
    for lid in (LAYER_ID.findall(text)[:20] if gate(f, ('addlayer', 'addsource')) else []):
        if lid.lower() not in LAYER_STOP:
            add(data_phrase(lid))
    hay = ' '.join(name_words(f['path'])) + '\n' + f['low'][:200000]
    counts = []
    if 'kv' in hay:
        for m in VOLT_RX.finditer(hay):
            counts.append(m.group(1) + 'kV' + ('/' + m.group(2) + 'V' if m.group(2) else ''))
    vc = collections.Counter(counts)
    nc = collections.Counter()
    for m in NOUN_ANY.finditer(hay):
        w = m.group(0)
        for rx, p in NOUN_RX:
            if rx.fullmatch(w):
                nc[p] += 1
                break
    ranked = [(c, v) for v, c in vc.items()] + [(c, p) for p, c in nc.items()]
    for c, p in sorted(ranked, key=lambda x: -x[0]):
        if c >= 2 and len(objects) < 5:
            add(p)
    ui = 0
    for tag, label in (UI_TEXT.findall(text)[:8] if gate(f, ('<h1', '<h2', '<h3', '<button', '<label', '<title')) else []):
        label = re.sub(r'\s+', ' ', html.unescape(label)).strip()
        if ui < 2 and len(objects) < 5 and re.search(r'[A-Za-z]{3,}', label) and '{' not in label and '$' not in label \
                and label.lower() != f['subject'].lower():
            n0 = len(objects)
            add('"%s"' % label)
            ui += len(objects) - n0
    objects = objects[:5]
    kind = f['kind']
    label = KIND_LABEL.get(kind, kind[:1].upper() + kind[1:])
    has_map = gate(f, ('maplibregl', 'l.map(', 'addlayer', 'ol.map', 'mapboxgl', 'leaflet')) and bool(MAP_RX.search(text))
    if kind == 'page' and has_map:
        label = 'Map page'
    if f['role'] == 'test' or kind == 'test':
        verb = 'tests'
    elif kind == 'workflow':
        verb = 'builds and publishes' if re.search(r'deploy-pages|upload-pages-artifact|gh-pages|publish', text) else 'runs'
    elif has_map:
        verb = 'maps'
    elif 'dom' in f['effects'] and f['draw_n'] and kind != 'style sheet':
        verb = 'draws'
    elif 'network' in f['effects']:
        verb = 'fetches'
    elif f['reads']:
        verb = 'loads'
    elif not f['effects'] and f['role'] in ('geodesy', 'electrical', 'transform', 'energy-data') and f['defs']:
        verb = 'calculates'
    elif re.search(r'\b(search|filter)\w*\(', text):
        verb = 'lists and searches'
    else:
        verb = ''
    f['syn_parts'] = (verb, list(objects), list(sources))
    s = '%s for %s' % (label, f['subject']) if f['subject'] else label
    if verb and objects:
        s += ' that %s %s' % (verb, join_words(objects))
    elif objects:
        s += ', covering %s' % join_words(objects)
    elif verb and verb != 'runs':
        s += (' that %s %s' % (verb, 'data' if verb in ('fetches', 'loads') else 'its inputs' if verb == 'calculates' else '')).rstrip()
    if sources:
        s += ' from %s' % join_words(sources[:3])
    s += '.'
    tail = ['Part of %s' % repo_t]
    url = pages_url(meta, f['path'], has_index)
    if url:
        tail.append('published at %s' % url)
        f['published'] = url
    links = []
    for u in re.findall(r'''href=["'](https?://(?:globalgrid2050\.com|ventusltd\.github\.io)[^"'#?]*)''', text):
        u = u.rstrip('/') + '/'
        short = re.sub(r'^https?://', '', u).rstrip('/')
        if short not in links and u != url:
            links.append(short)
    if links:
        tail.append('links to %s' % join_words(links[:3]))
    return trim(s + ' ' + '; '.join(tail) + '.', 420)


# ---------------------------------------------------------------- cutting
def sectionise(files, lo, hi):
    sections, cur, n = [], [], 0

    def flush():
        nonlocal cur, n
        if cur:
            sections.append(cur)
        cur, n = [], 0

    prev_topic = None
    for fi, f in enumerate(files):
        if prev_topic is not None and f['topic'] != prev_topic and n >= lo // 2:
            flush()
        prev_topic = f['topic']
        start, total = 1, len(f['lines'])
        while start <= total:
            left = total - start + 1
            if n + left <= hi:
                cur.append((fi, start, total))
                n += left
                start = total + 1
            elif n >= lo:
                flush()
            else:
                take = hi - n
                cur.append((fi, start, start + take - 1))
                start += take
                n += take
                flush()
    flush()
    return sections


# ---------------------------------------------------------------- writing
CSS = """body{background:#000;color:#fff;font:15px/1.55 ui-monospace,Menlo,Consolas,monospace;margin:0}
header,nav,main,footer{max-width:1100px;margin:0 auto;padding:0 18px}a{color:#66ccff}
.brand{color:#00ffff;margin:20px 0 2px;font-size:13px;letter-spacing:.06em}h1{font-size:22px;margin:4px 0 8px}
h2{font-size:16px;margin:28px 0 4px;overflow-wrap:anywhere}h3{font-size:14px;margin:18px 0 4px}
nav{display:flex;gap:16px;flex-wrap:wrap;padding-top:10px;padding-bottom:10px;border-bottom:1px solid #2f343d}
.crumbs{font-size:13px;color:#a6adbb;margin:6px 0}.k{color:#a6adbb;font-size:12px;overflow-wrap:anywhere}
pre{background:#0b0e14;border:1px solid #2f343d;padding:12px;overflow-x:auto;font-size:13px;line-height:1.5;tab-size:4}
dl.v{display:grid;grid-template-columns:max-content 1fr;gap:2px 14px;font-size:13px;margin:8px 0}dl.v dt{color:#66ccff}
dl.v dd{margin:0;overflow-wrap:anywhere}table{border-collapse:collapse;width:100%;font-size:13px}
td,th{border-bottom:1px solid #2f343d;padding:5px 8px;text-align:left;vertical-align:top}th{color:#00ffff}
input,button{background:#0b0e14;color:#fff;border:1px solid #2f343d;padding:7px;font:inherit}p{max-width:900px}
:target{outline:1px solid #0066ff}ul.links{columns:2 320px}li{margin:4px 0}
section.file{border-left:4px solid #4c5a65;padding-left:12px;margin-left:-16px}
.syn{background:#0b0e14;border-left:2px solid #00ffff;padding:6px 10px;margin:4px 0 6px;max-width:none}
.badge{display:inline-block;color:#000;border-radius:3px;padding:0 6px;font-size:11px;margin-right:6px}
.ctx,.essay{background:#0b0e14;border:1px solid #2f343d;padding:8px 14px;margin:14px 0}
.ctx h3{margin-top:4px;color:#00ffff}.prov{color:#00ff88;font-size:12px;margin:2px 0 6px}
.flag{color:#ffd24a}.cand{display:block;color:#ffd24a;font-size:14px}.entry{color:#00ff88}dl.four{border-left:2px solid #00ff88;padding-left:10px}
.lic{display:inline-block;border:1px solid #00ffff;color:#00ffff;border-radius:3px;padding:0 5px;font-size:11px}
.lic.none{border-color:#ffd24a;color:#ffd24a}details summary{cursor:pointer;color:#66ccff}
.tldr{margin:8px 0;padding-left:1.4em;line-height:1.5}.tldr li{margin:2px 0}
details.fold summary h3{display:inline;margin:0 .6em 0 0;font-size:1em}details.fold{margin:4px 0}
""" + ''.join('section.r-%s{border-left-color:%s}.badge.r-%s{background:%s}\n' % (k, c, k, c) for k, t, c in ROLES) + \
    """/* v2 layer (GENERATOR 2.0.0): phone basics, focus, reduced motion, cards; after SWATCH-29's explore-v2.css */
*,*::before,*::after{box-sizing:border-box}
body{font-size:16px;line-height:1.6;-webkit-text-size-adjust:100%}
header,nav,main,footer{max-width:1100px}
h1{font-size:clamp(26px,6vw,44px);font-weight:500;line-height:1.15;letter-spacing:-.03em;margin:12px 0;overflow-wrap:anywhere}
a,dd,td,li,p,.crumbs,main{overflow-wrap:anywhere;min-width:0}
a{text-underline-offset:3px}
a:focus-visible,button:focus-visible,input:focus-visible,summary:focus-visible,select:focus-visible,[tabindex]:focus-visible{outline:2px solid #00ffff;outline-offset:3px;border-radius:2px}
nav{gap:8px;align-items:center}
nav a{display:inline-flex;align-items:center;min-height:44px;padding:4px 12px;border:1px solid #2f343d;border-radius:999px;text-decoration:none;font-size:14px}
nav a:hover{border-color:#00ffff;background:#0b0e14}
table{display:block;overflow-x:auto;max-width:100%}
input,button,select,textarea{font-size:16px;min-height:44px;border-radius:6px}
input[type=search],#q{width:100%;max-width:640px;padding:10px 12px}
button{padding:8px 16px;cursor:pointer;color:#66ccff}button:hover{border-color:#00ffff}
details summary{min-height:44px;display:flex;align-items:center}
.badge.r-other{color:#fff}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
ul.cards{list-style:none;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:12px;margin:12px 0}
ul.cards>li{margin:0;background:#0b0e14;border:1px solid #2f343d;border-radius:6px;padding:14px 16px;color:#a6adbb;font-size:14px;transition:border-color .16s,transform .16s}
ul.cards>li:hover{border-color:#00ffff;transform:translateY(-2px)}
ul.cards .t{display:flex;align-items:center;min-height:44px;font-size:17px;text-decoration:none;color:#66ccff}
ul.cards .n{display:block;margin-top:8px;font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:#00ffff}
.strip{display:flex;height:6px;border-radius:3px;overflow:hidden;margin-top:10px}.strip i{display:block;height:6px}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0;padding:0;list-style:none}
.chips a,.chips button{display:inline-flex;align-items:center;min-height:44px;padding:4px 14px;border:1px solid #2f343d;border-radius:999px;background:#0b0e14;color:#66ccff;text-decoration:none;font:inherit;font-size:14px}
.aside{background:#140f00;border-left:3px solid #ffd24a;padding:6px 10px;margin:6px 0;font-size:14px}
.bar{height:6px;background:#0b0e14;border:1px solid #2f343d;border-radius:3px;max-width:640px;overflow:hidden}.bar i{display:block;height:100%;width:0;background:#00ffff}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important;scroll-behavior:auto!important}ul.cards>li:hover{transform:none}}
@media (max-width:600px){header,nav,main,footer{padding-left:14px;padding-right:14px}
 nav{flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none}nav a{flex:none}
 dl.v{grid-template-columns:1fr;gap:0}dl.v dt{margin-top:10px}
 ul.links{columns:1}main li{margin:0;padding:2px 0}main li a,main h3 a,.crumbs a,footer a{display:inline-block;padding:10px 0;min-height:44px}
 section.file{margin-left:0;padding-left:10px}pre{font-size:12px}}
"""


# Index play row: reveal cards whose page exists in this publish (extras are added after build.py, so their links are
# set only when the page answers, never as a dead href), and "Surprise me" opens a random section. %d = section count.
PLAY_JS = """(function(){var n=%d,w=String(n).length<4?4:String(n).length;
var s=document.getElementById('surprise');if(s)s.addEventListener('click',function(e){e.preventDefault();
var k=String(1+Math.floor(Math.random()*n));while(k.length<w)k='0'+k;location.href='s/'+k+'.html'});
if(!window.fetch||location.protocol==='file:')return;
document.querySelectorAll('[data-probe]').forEach(function(el){var u=el.getAttribute('data-probe');
if(el.tagName==='A'&&document.querySelector('nav a[href="'+u+'"]'))return;
fetch(u,{method:'HEAD'}).then(function(r){if(!r.ok)return;var a=el.tagName==='A'?el:el.querySelector('a');
if(a)a.href=u;el.hidden=false}).catch(function(){})})})();"""


class Site:
    def __init__(self, out, base):
        self.out, self.base = out, base
        self.titles = collections.Counter()

    def write(self, rel, title, desc, body, depth, jsonld=None):
        up = '../' * depth
        self.titles[title] += 1
        ld = ('<script type="application/ld+json">%s</script>' % json.dumps(jsonld, ensure_ascii=False).replace('</', '<\\/')
              if jsonld else '')
        doc = ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
               '<meta name="viewport" content="width=device-width,initial-scale=1"><title>%s</title>'
               '<meta name="generator" content="explore build.py %s">'
               '<meta name="description" content="%s"><meta name="author" content="%s"><link rel="canonical" href="%s">'
               '<link rel="stylesheet" href="%sexplore.css">%s</head><body>%s'
               '<footer><p class="k">GlobalGrid2050 Explore Code · funded by VENTUS LTD · code under each repository\'s '
               'own licence · <a href="%sindex.html">index</a> · <a href="%ssearch.html">search</a> · '
               '<a href="%sllms.txt">llms.txt</a></p></footer></body></html>\n'
               % (E(title), GENERATOR_VERSION, E(desc[:300]), E(AUTHOR), self.base + rel, up, ld, body, up, up, up))
        p = os.path.join(self.out, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(doc)


def ventus_org():
    return {'@type': 'Organization', 'name': 'Ventus Ltd'}


def badge(role):
    return '<span class="badge r-%s">%s</span>' % (role, role)


def build(src, out, base, lo, hi, kuiper_tools, essays_dir=None, repos=None, clean_manifest=None, duckdb_dir=None):
    leaks = load_leaks(kuiper_tools)
    files, left, metas = scan(src, leaks, set(repos) if repos else None)
    vedic = load_vedic(src)
    essays = load_essays(essays_dir)
    for f in files:
        f['topic'] = topic_of(f)
    order = {k: i for i, (k, *_r) in enumerate(TOPICS)}
    files.sort(key=lambda f: (order[f['topic']], f['repo'].lower(), f['path']))
    by_path = {(f['repo'], f['path']): i for i, f in enumerate(files)}
    set_aside, clean_info = load_clean_manifest(clean_manifest, files)
    main_view = lambda fi: fi not in set_aside
    index_dirs = {(f['repo'], posixpath.dirname(f['path'])) for f in files
                  if f['path'].rsplit('/', 1)[-1].lower() in ('index.html', 'index.htm')}
    has_index = lambda repo, d: (repo, d) in index_dirs
    for f in files:
        f['defs'] = definitions(f['path'], f['lines'])
        f['cap'] = capability_of(f['path'], f['lines'])
        f['refs'] = refs_of(f['path'], f['lines'])
        f['syspath'] = python_syspath_dirs(f['path'], f['lines']) if f['path'].endswith('.py') else []
        f['exports'] = exports_of(f['path'], f['lines'], f['defs'])
        f['vedic'] = vedic_matches(f, vedic)
        f['title'], f['subject'], f['qual'], f['kind'] = title_parts(f['repo'], f['path'], f['lines'])
        f['title'] = describe.polish_title(f['title'])
        f['name_words'] = name_words(f['path'])
        f['version'] = stamp_note(f['path'])
        f['text'] = '\n'.join(f['lines'])
        f['low'] = f['text'].lower()
        effects_of(f)
    # Edges: every reference resolved to an estate file, any repository (Resolver; kinds in EDGE_KINDS)
    resolver = Resolver(files, metas)
    imported_by = collections.defaultdict(list)
    mentioned_by = collections.defaultdict(list)  # comment-url only
    used_kind = {}  # (from, to) -> first kind, for "Used by ... (kind)"
    edges = []
    for i, f in enumerate(files):
        f['links'], f['link_kinds'], f['link_via'] = [], [], []
        out_edges, f['ext_imports'] = resolver.edges_of(i)
        seen_k = set()
        f.setdefault('mentions', [])
        code_targets = {j for j, kind, via in out_edges if kind != 'comment-url'}
        for j, kind, via in out_edges:
            if kind == 'comment-url':  # a mention, not a load: kept in edges, never in imports/reachability
                if j not in code_targets and j not in f['mentions']:
                    f['mentions'].append(j)
                    mentioned_by[j].append(i)
                    edges.append([i, j, kind, via])
                continue
            if (j, kind) not in seen_k:
                seen_k.add((j, kind))
                edges.append([i, j, kind, via])
            if j not in f['links']:
                f['links'].append(j)
                f['link_kinds'].append(kind)
                f['link_via'].append(via)
                imported_by[j].append(i)
                used_kind[(i, j)] = kind
        f['ext_imports'] = list(dict.fromkeys(f['ext_imports']))

    # Pages evidence per repository, for "published at"
    for r, meta in metas.items():
        own = 'ventusltd.github.io/%s' % r.lower()
        if meta.get('cname'):
            meta['pages'] = 'https://%s/' % meta['cname']
        elif meta.get('nojekyll') or any(
                f['repo'] == r and ((f['path'].startswith('.github/workflows/') and
                                     re.search(r'deploy-pages|upload-pages-artifact', f['text']))
                                    or own in f['low']) for f in files):
            meta['pages'] = 'https://ventusltd.github.io/%s/' % r
        else:
            meta['pages'] = ''

    # Function: role, stage, pattern, entry points, reachability
    pkg_entries = package_entries(metas, by_path)
    script_targets = set()  # loaded by a page's <script src>, or called from a workflow or the Pages root index
    for i, f in enumerate(files):
        root_index = posixpath.join(resolver.pages_root.get(f['repo'], ''), 'index.html')
        for j, k in zip(f['links'], f['link_kinds']):
            if (ext(f['path']) in ('html', 'htm') and k in EXT_KINDS) or k == 'workflow-run' or \
                    (f['path'] == root_index and k != 'estate-url'):
                script_targets.add(j)
    for i, f in enumerate(files):
        f['role'] = role_of(f)
        f['stage'] = stage_of(f)
        f['entry'] = (f['kind'] == 'page' or f['kind'] == 'workflow' or f['kind'] == 'Python CLI' or f['entry_main']
                      or i in pkg_entries or i in script_targets)
    assign_patterns(files, leaks)
    reach = set(i for i, f in enumerate(files) if f['entry'])
    queue = collections.deque(reach)
    while queue:
        i = queue.popleft()
        for j in files[i]['links']:
            if j not in reach:
                reach.add(j)
                queue.append(j)
    for i, f in enumerate(files):
        f['reachable'] = i in reach

    # Context tiers: essays (human), nearest README (readme_derived), else auto
    def root_ok(r):
        """The root README's chosen paragraph scores README_THRESHOLD or more (readme_pick)."""
        rd = metas[r]['readmes'].get('')
        return bool(rd and rd[1] and rd[2] is not None and rd[2] >= README_THRESHOLD)

    for f in files:
        meta = metas[f['repo']]
        d = posixpath.dirname(f['path'])
        f['essay'] = essays.get((f['repo'], 'file', f['path']))
        f['context'], f['context_src'] = '', ''
        chain = []
        while True:
            chain.append(d)
            if not d:
                break
            d = posixpath.dirname(d)
        if not f['essay']:
            for c in chain:
                if c and (f['repo'], 'folder', c) in essays:
                    f['essay'] = essays[(f['repo'], 'folder', c)]
                    break
        f['repo_essay'] = essays.get((f['repo'], 'repo', ''))
        for c in chain:
            rd = meta['readmes'].get(c)
            if rd and rd[1]:
                if c == '' and not root_ok(f['repo']):
                    break  # a weak root README paragraph is not shown as context (README_THRESHOLD)
                f['context'], f['context_src'] = rd[1], rd[0]
                break
        f['essay_status'] = 'human' if (f['essay'] or f['repo_essay']) else 'readme_derived' if f['context'] else 'auto'

    # Tier 3: synopsis, what it achieves, why it matters (describe.py; provenance comment | code | readme | name).
    # Synopsis parts and published URLs for every file first: a file's why reads its dependents' "published".
    titles_by_path = {(g['repo'], g['path']): g['title'] for g in files}
    for f in files:
        synopsis_of(f, metas[f['repo']], has_index, repo_title(f['repo']))
    for i, f in enumerate(files):
        d = describe.describe(describe.evidence_from_build(i, files, imported_by, metas, repo_title,
                                                           titles_by_path, leaks))
        f['synopsis'], f['achieves'], f['why'] = d['synopsis'], d['achieves'], d['why']
        f['achieves_src'] = d['provenance']['achieves']
        f['desc_note'] = d.get('note', '')  # LAWS K1: "Described from its file name only (a candidate ...)"

    # Agent ingestion fields (agentdocs.py; GRAPH-CONTRACT.md "Agent ingestion fields"): domain_stage,
    # commercial_user, data_contracts, canonical_status, signatures and the four-part block. Evidence only.
    entries = [i for i, f in enumerate(files) if f['entry']]
    reached_by, reach_size = agentdocs.entry_reach([f['links'] for f in files], entries)
    for i, f in enumerate(files):
        f['published'] = f.get('published', '')
        f['sigs'] = agentdocs.signatures_of(f['path'], f['text'], f['exports'], leaks)
        srcs = [s for s in f['syn_parts'][2] if not leaks(s)]
        f['dc'] = agentdocs.data_contracts_of(f, srcs)
        f['dstage'], f['dstage_ev'] = agentdocs.domain_stage_of(f['repo'], f['name_words'], f['topic'], f['dc']['voltages'])
        f['users'] = agentdocs.commercial_users_of(f['dstage'], agentdocs.words_of(f['repo']) + f['name_words'])
    statuses = agentdocs.canonical_statuses(
        [{'repo': f['repo'], 'path': f['path'], 'text': f['text'], 'reachable': f['reachable'], 'entry': f['entry'],
          'pattern': f['pattern'], 'defines': [n for n, k, ln in f['defs'] if k != 'workflow'], 'lines': f['lines'],
          'role': f['role']} for f in files], imported_by, set(CORE_REPOS))
    for i, f in enumerate(files):
        f['canon'], f['dup_of'] = statuses[i]
        verb, objects, _s = f['syn_parts']
        meta = metas[f['repo']]
        rs, d = [], posixpath.dirname(f['path'])
        while True:
            rs.extend(x for x in meta.get('readme_sentences', {}).get(d, []) if not leaks(x))
            if not d:
                break
            d = posixpath.dirname(d)
        terms = [o for o in describe.clean_objects(objects, f['title'], f['kind'], f['role']) if describe.DOMAIN_OBJ.match(o)]
        terms += [v for v in f['dc']['voltages'] if v not in terms]
        f['four'] = {
            'does': agentdocs.what_it_does(verb, describe.clean_objects(objects, f['title'], f['kind'], f['role']),
                                           [n for n, k, ln in f['defs'] if k != 'workflow' and not leaks(n)],
                                           f['ext_imports'], f['effects'], f['kind']),
            'why': agentdocs.why_it_exists(f['dstage'], f['dstage_ev'], terms, describe.readme_match(rs, f['path'])),
            'io': agentdocs.contracts_words(f['dc']),
            'impact': agentdocs.downstream_impact(i, files, imported_by, reached_by),
        }

    sections = sectionise(files, lo, hi)
    width = max(4, len(str(len(sections))))
    sname = lambda i: 's/%0*d.html' % (width, i)
    first_section = {}
    for si, parts in enumerate(sections, 1):
        for bi, (fi, a, b) in enumerate(parts, 1):
            first_section.setdefault(fi, (si, bi))
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S+00:00')
    site = Site(out, base)
    os.makedirs(out, exist_ok=True)
    open(os.path.join(out, 'explore.css'), 'w').write(CSS)
    topic_title = {k: t for k, t, d, _ in TOPIC_RX}
    all_names = {n for f in files for n, k, i in f['defs'] if not leaks(n)}

    # Section titles: from the file holding most lines; repeated titles get "part k"
    sec_titles, seen_t = [], collections.Counter()
    for parts in sections:
        dom = max(parts, key=lambda p: p[2] - p[1] + 1)[0]
        others = len({fi for fi, a, b in parts}) - 1
        t = files[dom]['title'] + (' and %d more file%s' % (others, '' if others == 1 else 's') if others else '')
        seen_t[t] += 1
        sec_titles.append((t, dom, seen_t[t]))
    totals = collections.Counter(t for t, d, k in sec_titles)
    sec_titles = [t + (' (part %d)' % k if totals[t] > 1 else '') for t, d, k in sec_titles], [d for t, d, k in sec_titles]
    sec_title, sec_dom = sec_titles

    # Essays: the first section holding any file each folder/file essay covers
    essay_home = {}
    for si, parts in enumerate(sections, 1):
        for fi, a, b in parts:
            es = files[fi]['essay']
            if es and es['id'] not in essay_home:
                essay_home[es['id']] = si

    def flink(fi, up):
        si, bi = first_section[fi]
        f = files[fi]
        return '<a href="%s%s#f%d">%s</a>' % (up, sname(si), bi, E(f['title']))

    def aside_note(fi, up):
        """The one set-aside line on a file's own section page (clean/CONTRACT.md section 6), with its evidence."""
        rec = set_aside.get(fi)
        if not rec:
            return ''
        cat = rec['category']
        tgt = ''
        if rec.get('target_fi') is not None and rec['target_fi'] in first_section:
            tgt = ' The file that stays: %s.' % flink(rec['target_fi'], up)
            pct = near_copy_pct(rec)
            if pct is not None:
                tgt = ' %d%% of lines shared with %s; read that one first.' % (pct, flink(rec['target_fi'], up))
        ev = ''.join('<li>%s</li>' % E(str(x)) for x in (rec.get('evidence') or [])[:8])
        return ('<p class="aside">Set aside from the main view: %s (%s, proposed by %s%s).%s '
                '<a href="%sset-aside.html#c-%s">All set-aside files, with reasons</a>. Nothing was deleted.</p>%s'
                % (E(rec.get('reason') or CLEAN_CATEGORY_TITLE[cat]), E(cat), E(str(rec.get('proposer') or 'unknown')),
                   ', a dry run awaiting owner review' if clean_info and clean_info.get('dry_run') else '',
                   tgt, up, cat, ('<details><summary>Evidence</summary><ul>%s</ul></details>' % ev) if ev else ''))

    def crumbs(topic, repo=None, folder=None, up='', essay=None):
        c = ['<a href="%sindex.html">Explore Code</a>' % up,
             '<a href="%stopics/%s.html">%s</a>' % (up, topic, E(topic_title[topic]))]
        if repo:
            c.append('<a href="%srepos/%s.html">%s</a>' % (up, slug(repo), E(repo)))
        if folder:
            c.append('<a href="%srepos/%s.html#d-%s">%s</a>' % (up, slug(repo), slug(folder), E(folder)) if repo else E(folder))
        if essay:
            c.append(essay)
        return '<p class="crumbs">Part of: %s</p>' % ' / '.join(c)

    def lic_of(repo):
        m = metas[repo]
        return m['license']

    def lic_url(repo):
        m = metas[repo]
        if not m['license_file']:
            return None
        return 'https://github.com/Ventusltd/%s/blob/%s/%s' % (repo, m['commit'], urllib.parse.quote(m['license_file']))

    words = []
    code_rows = []
    section_meta = []
    readme_files = set()
    for si, parts in enumerate(sections, 1):
        tcount = collections.Counter(files[fi]['topic'] for fi, a, b in parts)
        topic = tcount.most_common(1)[0][0]
        repos = list(dict.fromkeys(files[fi]['repo'] for fi, a, b in parts))
        lines_n = sum(b - a + 1 for fi, a, b in parts)
        langs = collections.Counter()
        blocks, toc = [], []
        shown_ctx = set()
        essays_here = []
        for bi, (fi, a, b) in enumerate(parts, 1):
            f = files[fi]
            if f['essay'] and f['essay'] not in essays_here:
                essays_here.append(f['essay'])
            langs[LANG.get(ext(f['path']), ext(f['path']).upper() or 'text')] += b - a + 1
            q = urllib.parse.quote(f['path'])
            gh = 'https://github.com/Ventusltd/%s/blob/%s/%s#L%d-L%d' % (f['repo'], f['commit'], q, a, b)
            local_defs = [(n, k, i) for n, k, i in f['defs'] if a <= i <= b]
            for n, k, i in local_defs:
                if not leaks(n):
                    words.append((n, k, f['repo'], f['path'], i, si, bi))
            for i in range(a, b + 1):
                code_rows.append((f['repo'], f['path'], i, f['lines'][i - 1], si, bi))
            cont = '' if a == 1 else ' (continued from <a href="../%s#f%d">section %d</a>)' % (
                sname(first_section[fi][0]), first_section[fi][1], first_section[fi][0])
            ctx = ''
            if f['context'] and (f['repo'], f['context_src']) not in shown_ctx:
                shown_ctx.add((f['repo'], f['context_src']))
                readme_files.add(fi)
                ctx = ('<aside class="ctx"><h3>Environment and domain context</h3><p>%s</p><p class="k">From the nearest '
                       'README: <a href="https://github.com/Ventusltd/%s/blob/%s/%s">%s/%s</a></p></aside>'
                       % (E(f['context']), E(f['repo']), f['commit'], urllib.parse.quote(f['context_src']),
                          E(f['repo']), E(f['context_src'])))
            elif f['context']:
                readme_files.add(fi)
            ved = ''
            if f['vedic']:
                ved = ''.join('<dt>VEDIC</dt><dd><strong>%s</strong> (%s): %s%s. %s → %s</dd>'
                              % (E(e['word']), E(e.get('gg_id', '')), E(e.get('estate_group') or ''),
                                 (' · ' + E(e['discipline'])) if e.get('discipline') else '',
                                 E(', '.join(e.get('inputs') or [])), E(str(e.get('output') or '')))
                              for e in f['vedic'][:3])
            uses = ['%s (%s)' % (flink(j, '../'), EDGE_LABEL[k]) for j, k in zip(f['links'][:8], f['link_kinds'])]
            if len(f['links']) > 8:
                uses.append('and %d more' % (len(f['links']) - 8))
            ext_uses = [E(s) for s in f['ext_imports']][:8]
            ub = imported_by.get(fi, [])
            usedby = ['%s %s (%s)' % (EDGE_VERB[used_kind[(j, fi)]], flink(j, '../'), EDGE_LABEL[used_kind[(j, fi)]])
                      for j in ub[:8]]
            if len(ub) > 8:
                usedby.append('and %d more' % (len(ub) - 8))
            mb = mentioned_by.get(fi, [])
            usedby += ['mentioned in %s (comment link)' % flink(j, '../') for j in mb[:4]]
            if len(mb) > 4:
                usedby.append('mentioned in %d more (comment links)' % (len(mb) - 4))
            defs_html = ', '.join('<a href="../words/%s.html#%s">%s</a>' % (word_page_of(n), slug(n), E(n))
                                  for n, k, i in local_defs[:30])
            folder = posixpath.dirname(f['path']) or '/'
            flags = []
            if f['entry']:
                flags.append('<span class="entry">Entry point</span>')
            elif not f['reachable']:
                flags.append('<span class="flag">Not reached from any entry point (candidate for review)</span>')
            if f['pattern']:
                pt = E(f['pattern'])
                if f['pattern'] in all_names:
                    pt = '<a href="../words/%s.html#%s">%s</a>' % (word_page_of(f['pattern']), slug(f['pattern']), pt)
                flags.append('pattern %s (shared by %d files)' % (pt, f['pattern_n']))
            why = E(f['why']) if f['why'] else (
                'No other file in the estate was found to import it' + ('; it is an entry point.' if f['entry'] else '.'))
            blocks.append(
                '%s<section id="f%d" class="file r-%s"><h2>%s</h2><p class="syn">%s</p>%s'
                '<p class="k">%s%s / %s · lines %d–%d of %d%s%s%s</p>%s'
                '<dl class="v"><dt>What it achieves</dt><dd>%s</dd><dt>Why it matters</dt><dd>%s</dd>'
                '<dt>Application</dt><dd><a href="../repos/%s.html">%s</a> · %s · %s</dd>%s'
                '<dt>Uses</dt><dd>%s</dd><dt>Used by</dt><dd>%s</dd><dt>Produces</dt><dd>%s</dd>'
                '<dt>Defines here</dt><dd>%s</dd>'
                '<dt>Cannot conclude</dt><dd>Whether this code runs, is used by a live app today, or is correct. '
                'This is a static reading.</dd>'
                '<dt>Evidence</dt><dd>%s@%s %s:%d-%d · blob %s · <a href="%s">GitHub at these lines</a></dd>'
                '<dt>State</dt><dd>%s</dd></dl><pre><code>%s</code></pre></section>'
                % (ctx, bi, f['role'], E(f['title']), E(f['synopsis']), aside_note(fi, '../'),
                   badge(f['role']), E(f['repo']), E(f['path']), a, b, len(f['lines']),
                   (' · ' + E(f['version'])) if f['version'] else '', cont,
                   (' · ' + ' · '.join(flags)) if flags else '', agentdocs.four_part_html(f['four']),
                   (E(f['achieves']) or 'No statement of purpose was found in the file, a README line naming it, or its name.')
                   + (' <span class="cand">%s</span>' % E(f['desc_note']) if f.get('desc_note') else ''), why,
                   slug(f['repo']), E(f['repo']), E(folder), E(f['kind']), ved,
                   ', '.join(uses + ext_uses) or 'none found', ', '.join(usedby) or 'none found',
                   E(', '.join(f['exports'][:12])) or 'none declared', defs_html or 'none',
                   E(f['repo']), f['commit'], E(f['path']), a, b, f['blob'], E(gh),
                   'achieves: %s · context: %s · stage: %s · effects: %s · domain stage: %s · users: %s · canonical: %s'
                   % (f['achieves_src'], f['essay_status'], f['stage'], ', '.join(f['effects']) or 'none found',
                      f['dstage'], ', '.join(f['users']) or 'none', f['canon']),
                   E('\n'.join(l if len(l) <= LINE_CAP else l[:LINE_CAP] + '  … [line shortened here: %s characters; full line on GitHub]' % format(len(l), ',')
                               for l in f['lines'][a - 1:b]))))
            toc.append('<li><a href="#f%d">%s</a> %s · %s / %s lines %d–%d</li>'
                       % (bi, E(f['title']), badge(f['role']), E(f['repo']), E(f['path']), a, b))
        dom = files[sec_dom[si - 1]]
        summary = '%s lines of %s from %s, in %d file%s.' % (
            format(lines_n, ','), ' and '.join('%s' % l for l, c in langs.most_common(3)),
            ', '.join(repos[:3]) + (' and %d more' % (len(repos) - 3) if len(repos) > 3 else ''),
            len(parts), '' if len(parts) == 1 else 's')
        title = sec_title[si - 1]
        desc = '%s %s' % (dom['synopsis'], summary)
        section_meta.append({'section': si, 'topic': topic, 'repos': repos, 'lines': lines_n, 'summary': summary,
                             'parts': parts, 'title': title, 'synopsis': dom['synopsis']})
        prev = '<a href="../%s" rel="prev">← Section %d</a>' % (sname(si - 1), si - 1) if si > 1 else ''
        nxt = '<a href="../%s" rel="next">Section %d →</a>' % (sname(si + 1), si + 1) if si < len(sections) else ''
        nav = ('<nav>%s<a href="../topics/%s.html">%s</a><a href="../repos/%s.html">%s</a><a href="../index.html">All topics</a>'
               '<a href="../search.html">Search</a>%s</nav>' % (prev, topic, E(topic_title[topic]), slug(dom['repo']),
                                                                E(dom['repo']), nxt))
        f0 = files[parts[0][0]]
        ess_link = None
        if f0['essay']:
            ess_link = '<a href="../%s#%s">%s</a>' % (sname(essay_home[f0['essay']['id']]), f0['essay']['id'], E(f0['essay']['title']))
        elif f0['repo_essay']:
            ess_link = '<a href="../repos/%s.html#%s">%s</a>' % (slug(f0['repo']), f0['repo_essay']['id'], E(f0['repo_essay']['title']))
        essays_html = ''.join(essay_html(es) for es in essays_here if essay_home.get(es['id']) == si) + \
            ''.join('<p class="prov">Written by people: <a href="../%s#%s">%s</a> (essay on this folder)</p>'
                    % (sname(essay_home[es['id']]), es['id'], E(es['title'])) for es in essays_here if essay_home.get(es['id']) != si)
        langs1 = langs.most_common(1)[0][0]
        ld = {'@context': 'https://schema.org', '@type': 'SoftwareSourceCode', 'name': title, 'description': desc[:300],
              'url': base + sname(si), 'codeRepository': 'https://github.com/Ventusltd/%s' % f0['repo'],
              'programmingLanguage': langs1, 'author': ventus_org(), 'provider': ventus_org(),
              'isPartOf': {'@type': 'WebSite', 'name': SITE, 'url': base}}
        if lic_url(f0['repo']) and lic_of(f0['repo']) != 'none found':
            ld['license'] = lic_url(f0['repo'])
        body = ('<header><p class="brand">GLOBALGRID2050 / EXPLORE CODE</p>%s<h1>%s</h1><p class="syn">%s</p>'
                '<p>%s Topic: %s. Section %d of %d.</p><p class="k">Cut %s. A copy for reading; the repository at the stated commit is the source.</p>'
                '<p class="k labels">In the State lines below, %s: <a href="%s">the rules</a>.</p>'
                '</header>%s<main>%s<h2>In this section</h2><ol>%s</ol>%s</main>%s'
                % (crumbs(topic, f0['repo'], posixpath.dirname(f0['path']) or '/', '../', ess_link), E(title),
                   E(dom['synopsis']), E(summary), E(topic_title[topic]), si, len(sections), stamp,
                   E((LABELS_NOTE % agentdocs.RULES_VERSION).replace('domain_stage, commercial_user and canonical_status',
                                                                     'domain stage, users and canonical status')),
                   E(RULES_URL), nav, essays_html,
                   ''.join(toc), ''.join(blocks), nav))
        site.write(sname(si), '%s — %s' % (title, SITE), desc, body, 1, ld)

    # Repository pages
    by_repo = collections.defaultdict(list)
    for m in section_meta:
        for r in m['repos']:
            by_repo[r].append(m)
    repo_files = collections.defaultdict(list)
    for fi, f in enumerate(files):
        repo_files[f['repo']].append(fi)

    # Cross-repository use: other repositories' files that load this one's published data or code by URL
    xref = collections.defaultdict(set)
    XREF = re.compile(r'(?:ventusltd\.github\.io|raw\.githubusercontent\.com/ventusltd|cdn\.jsdelivr\.net/gh/ventusltd)/([\w.-]+)')
    lower_repo = {r.lower(): r for r in metas}
    for i, f in enumerate(files):
        if 'ventusltd' in f['low']:
            for m in set(XREF.findall(f['low'])):
                r = lower_repo.get(m.rstrip('.'))
                if r and r != f['repo']:
                    xref[r].add(i)

    def repo_story(r):
        fis = repo_files[r]
        verbs, objs, srcs = collections.Counter(), collections.Counter(), collections.Counter()
        for fi in fis:
            v, o, sr = files[fi].get('syn_parts', ('', [], []))
            if v:
                verbs[v] += 1
            objs.update(set(o))
            srcs.update(set(sr))
        roles = collections.Counter(files[fi]['role'] for fi in fis)
        top_o = [o for o, c in objs.most_common(5) if c >= 2] or [o for o, c in objs.most_common(3)]
        ach = 'Across its %d file%s' % (len(fis), '' if len(fis) == 1 else 's')
        vs = [v for v, c in verbs.most_common(3)]
        ach += (', the code mostly %s.' % join_words(vs)) if vs else ':'
        if top_o:
            ach += ' Key elements: %s.' % join_words(top_o)
        if srcs:
            ach += ' Data sources: %s.' % join_words([x for x, c in srcs.most_common(4)])
        ach += ' Main functions: %s.' % ', '.join('%s (%d files)' % (ROLE_TITLE[k].split(' (')[0].lower(), c)
                                                 for k, c in roles.most_common(3))
        users = xref.get(r, set())
        inner = sum(1 for fi in fis if imported_by.get(fi))
        why = []
        if users:
            ur = collections.Counter(files[i]['repo'] for i in users)
            why.append('Loaded by URL from %d file%s in %d other repositor%s: %s.' % (
                len(users), '' if len(users) == 1 else 's', len(ur), 'y' if len(ur) == 1 else 'ies',
                join_words(['%s (%d)' % (x, c) for x, c in ur.most_common(5)])))
        if inner:
            most = sorted(fis, key=lambda fi: -len(imported_by.get(fi, [])))[:3]
            why.append('%d of its files %s imported by other files in the repository; most used: %s.' % (
                inner, 'is' if inner == 1 else 'are', join_words(['%s (%d)' % (files[fi]['title'], len(imported_by[fi])) for fi in most if imported_by.get(fi)])))
        return ach, ' '.join(why), users

    def hook_of(r):
        """An owner-pending CORE_HOOKS draft, used only when no human essay covers the repository page."""
        return CORE_HOOKS.get(r, '') if (r, 'repo', '') not in essays else ''

    def descriptor_src(r):
        """'core_hook_draft' for a CORE_HOOKS text (draft awaiting owner approval; a human essay overrides it),
        'readme' when the root README's chosen paragraph is strong enough (root_ok), else 'code'."""
        if hook_of(r):
            return 'core_hook' if CORE_HOOKS_STATUS == 'owner_approved' else 'core_hook_draft'
        return 'readme' if root_ok(r) else 'code'

    def descriptor(r, n=160):
        """One line on what a repository is: the root README's chosen paragraph (first sentence) when root_ok, else
        a synopsis aggregated from its files' evidence (repo_story: verbs, key elements, data sources, functions)."""
        root = metas[r]['readmes'].get('', ('', '', None))[1]
        if hook_of(r):
            m = re.match(r'(.{20,}?[.!?])(\s|$)', hook_of(r))
            return trim(hook_of(r) if n >= 400 else (m.group(1) if m else hook_of(r)), n)
        if root and root_ok(r):
            m = re.match(r'(.{20,}?[.!?])(\s|$)', root)
            return trim(m.group(1) if m else root, n)
        fis = repo_files[r]
        if fis:
            return trim(repo_story(r)[0], n)
        tops = collections.Counter(files[fi]['path'].split('/')[0] for fi in fis if '/' in files[fi]['path'])
        roles = collections.Counter(files[fi]['role'] for fi in fis)
        return trim('Code%s; mostly %s.' % (
            (' in ' + join_words([humanise(t) or t for t, c in tops.most_common(3)])) if tops else '',
            join_words([ROLE_TITLE[k].split(' (')[0].lower() for k, c in roles.most_common(2)])), n)

    def lic_badges(r):
        m = metas[r]
        out = '<span class="lic">%s</span>' % E(m['license']) if m['license_file'] else '<span class="lic none">no licence found</span>'
        return out + (' <span class="lic">CITATION</span>' if m['citation'] else '')

    def lic_html(r, up):
        m = metas[r]
        lic = m['license']
        if m['license_file']:
            lic = '<a href="%s">%s</a> (from %s)' % (E(lic_url(r)), E(lic), E(m['license_file']))
        else:
            lic = '<span class="flag">none found</span> (no LICENSE file at the repository root)'
        return 'Licence: %s · CITATION.cff: %s' % (lic, 'present' if m['citation'] else 'not found')

    for r, ms in by_repo.items():
        meta = metas[r]
        folders = collections.defaultdict(list)
        for fi in repo_files[r]:
            if main_view(fi):
                folders[posixpath.dirname(files[fi]['path']) or '/'].append(fi)
        n_aside_r = sum(1 for fi in repo_files[r] if not main_view(fi))
        main_topic = collections.Counter(files[fi]['topic'] for fi in repo_files[r]).most_common(1)[0][0]

        # Folder lists fold (phone first): each folder is a <details>, open only when the repository has few folders.
        # Large repositories list names only; the synopsis lives once on the section page (photon rule: link by key).
        n_main = sum(len(v) for v in folders.values())
        big = n_main > REPO_SYNOPSIS_MAX
        few = len(folders) <= 3

        def folder_block(folder, fis):
            rd = meta['readmes'].get('' if folder == '/' else folder)
            ctx = ('<p class="k">README: %s</p>' % E(rd[1])) if rd and rd[1] and folder != '/' else ''
            items = ''.join(('<li>%s %s</li>' % (flink(fi, '../'), badge(files[fi]['role']))) if big else
                            ('<li>%s %s<br><span class="k">%s</span></li>' % (flink(fi, '../'), badge(files[fi]['role']),
                                                                              E(files[fi]['synopsis']))) for fi in fis)
            return '<details class="fold" id="d-%s"%s><summary><h3>%s</h3> <span class="k">%d file%s</span></summary>%s<ul>%s</ul></details>' % (
                slug(folder), ' open' if few else '', E(folder), len(fis), '' if len(fis) == 1 else 's', ctx, items)
        fl = ''.join(folder_block(folder, fis) for folder, fis in sorted(folders.items()))
        if big:
            fl = ('<p class="k">%s files: names only here; each file\'s synopsis is on its section page.</p>'
                  % format(n_main, ',')) + fl
        n_lines = sum(len(files[fi]['lines']) for fi in repo_files[r])
        root = meta['readmes'].get('', ('', '', None))
        if not root_ok(r):
            root = (root[0], '', root[2])
        tier = ''
        if (r, 'repo', '') in essays:
            tier = essay_html(essays[(r, 'repo', '')])
        elif hook_of(r):
            tier = '<p class="k">Descriptor above: %s (%s). A human essay on this repository replaces it.</p>' % (
                'approved by the owner' if CORE_HOOKS_STATUS == 'owner_approved' else 'a draft awaiting owner approval',
                E(CORE_HOOKS_SOURCE))
        elif root[1]:
            tier = ('<p class="k">Descriptor above: the descriptive paragraph chosen from <a href="https://github.com/Ventusltd/%s/blob/%s/%s">%s</a> '
                    '(environment and domain context, readme_derived).</p>' % (E(r), meta['commit'], urllib.parse.quote(root[0]), E(root[0])))
        else:
            tier = ('<p class="k">Descriptor above: aggregated from the evidence of its files (provenance: code); %s</p>'
                    % ('no paragraph of %s describes what the code is or does strongly enough to be shown.' % E(root[0])
                       if root[0] else 'no README at the repository root.'))
        ess_list = [es for k, es in sorted(essays.items()) if k[0] == r and k[1] != 'repo' and es['id'] in essay_home]
        ess_html = ('<h2>Written by people</h2><ul>%s</ul>' % ''.join(
            '<li><a href="../%s#%s">%s</a> · %s</li>' % (sname(essay_home[es['id']]), es['id'], E(es['title']), E(es['source']))
            for es in ess_list)) if ess_list else ''
        rt = repo_title(r)
        n_entry = sum(1 for fi in repo_files[r] if files[fi]['entry'])
        n_unr = sum(1 for fi in repo_files[r] if not files[fi]['reachable'])
        syn = ('%s: %s lines of unique code in %d files.' % (rt, format(n_lines, ','), len(repo_files[r])) +
               (' Published at %s.' % meta['pages'] if meta['pages'] else ''))
        ach, why, users = repo_story(r)
        # TL;DR (agent reading review): five lines at most, each from evidence already on this page or linked by key.
        ents_r = [fi for fi in repo_files[r] if files[fi]['entry'] and main_view(fi)]
        top_entry = max(ents_r, key=lambda i: (bool(files[i]['published']), reach_size.get(i, 0), -i)) if ents_r else None
        top_secs = sorted(ms, key=lambda m: (-m['lines'], m['section']))[:3]
        tldr = ['<li><b>What:</b> %s%s</li>' % (E(descriptor(r, 160)), ' <span class="k">(draft)</span>'
                                                 if descriptor_src(r) == 'core_hook_draft' else ''),
                '<li><b>Size:</b> %s lines in %d files, %d sections.</li>' % (format(n_lines, ','), len(repo_files[r]), len(ms))]
        if meta['pages']:
            tldr.append('<li><b>Live:</b> <a href="%s">%s</a></li>' % (E(meta['pages']), E(meta['pages'])))
        if top_entry is not None:
            tldr.append('<li><b>Start here:</b> %s</li>' % flink(top_entry, '../'))
        if top_secs:
            tldr.append('<li><b>Largest sections:</b> %s</li>' % ', '.join(
                '<a href="../%s">%s</a>' % (sname(m['section']), E(m['title'])) for m in top_secs))
        tldr_html = '<ol class="tldr" aria-label="In short">%s</ol>' % ''.join(tldr[:5])
        sec_items = ['<li><a href="../%s">%s</a> · section %d</li>' % (sname(m['section']), E(m['title']), m['section'])
                     for m in ms]
        if len(sec_items) > SECTION_FOLD:
            sec_html = ('<ul class="links">%s</ul><details class="fold"><summary>All %d sections</summary>'
                        '<ul class="links">%s</ul></details>' % (''.join(sec_items[:SECTION_FOLD]), len(sec_items),
                                                                 ''.join(sec_items[SECTION_FOLD:])))
        else:
            sec_html = '<ul class="links">%s</ul>' % ''.join(sec_items)
        users_html = ''
        if users:
            seen_u, links_u = set(), []
            for i in sorted(users, key=lambda i: (files[i]['repo'], files[i]['title'])):
                key = (files[i]['repo'], files[i]['title'])
                if key not in seen_u and len(links_u) < 12:
                    seen_u.add(key)
                    si_, bi_ = first_section[i]
                    links_u.append('<a href="../%s#f%d">%s / %s</a>' % (sname(si_), bi_, E(files[i]['repo']), E(files[i]['title'])))
            users_html = '<p class="k">Used from: %s</p>' % ', '.join(links_u)
        body = ('<header><p class="brand">GLOBALGRID2050 / EXPLORE CODE</p>%s<h1>%s</h1>%s'
                '<details class="fold more"><summary>More about this repository</summary><p class="syn">%s</p>'
                '<dl class="v"><dt>What it achieves</dt><dd>%s</dd><dt>Why it matters</dt><dd>%s</dd></dl>%s'
                '<p class="k">%s</p>'
                '<p>%s lines of unique code in %d files, across %d sections. %d entry points; %d files not reached from any '
                'entry point (candidates for review, not deletion). <a href="https://github.com/Ventusltd/%s">Repository on '
                'GitHub</a> at %s.%s</p></details></header>'
                '<nav><a href="../index.html">All topics</a><a href="../topics/%s.html">%s</a><a href="../search.html">Search</a></nav>'
                '<main>%s%s<h2>Sections</h2>%s<h2>Files by folder</h2>%s%s</main>%s'
                % (crumbs(main_topic, r, None, '../'), E('%s (%s)' % (rt, r) if rt != r else r), tldr_html,
                   E(hook_of(r) or root[1] or descriptor(r, 400)), E(ach),
                   E(why) or 'No other repository was found loading it by URL, and no file inside it is imported by another.',
                   users_html, lic_html(r, '../'),
                   format(n_lines, ','), len(repo_files[r]), len(ms), n_entry, n_unr, E(r), meta['commit'][:12],
                   (' Published at <a href="%s">%s</a>.' % (E(meta['pages']), E(meta['pages']))) if meta['pages'] else '',
                   main_topic, E(topic_title[main_topic]), tier, ess_html, sec_html, fl,
                   ('<p class="k">%d file%s of this repository %s set aside from this list (copies, older versions or '
                    'tool output); each keeps its section page. <a href="../set-aside.html#r-%s">Set aside (%d), with '
                    'reasons</a>.</p>' % (n_aside_r, '' if n_aside_r == 1 else 's', 'is' if n_aside_r == 1 else 'are',
                                          slug(r), n_aside_r)) if n_aside_r else '', FOLD_OPEN_JS))
        desc = (hook_of(r) or root[1] or 'Every unique code file in the %s repository, by folder, with plain-English titles and synopses.' % r)
        site.write('repos/%s.html' % slug(r), '%s (%s): code explained — %s' % (rt, r, SITE) if rt != r else
                   '%s: code explained — %s' % (r, SITE), desc, body, 1)

    # Topic pages
    for k, t, d, _ in TOPIC_RX:
        ms = [m for m in section_meta if m['topic'] == k]
        if not ms:
            continue
        rs = collections.Counter(files[fi]['repo'] for fi in range(len(files)) if files[fi]['topic'] == k and main_view(fi))
        caps = [(fi, files[fi]['cap']) for fi in range(len(files))
                if files[fi]['topic'] == k and files[fi]['cap'] and main_view(fi)][:40]
        n_aside_t = sum(1 for fi in set_aside if files[fi]['topic'] == k)
        body = ('<header><p class="brand">GLOBALGRID2050 / EXPLORE CODE</p>%s<h1>%s</h1><p>%s</p><p>%d sections, %s lines '
                'from %d repositories.</p></header><nav><a href="../index.html">All topics</a><a href="../search.html">Search</a></nav>'
                '<main><h2>Repositories</h2><ul class="links">%s</ul><h2>What the code says it does</h2><ul>%s</ul>'
                '<h2>Sections</h2><ol>%s</ol>%s</main>'
                % (crumbs(k, None, None, '../'), E(t), E(d), len(ms), format(sum(m['lines'] for m in ms), ','), len(rs),
                   ''.join('<li><a href="../repos/%s.html">%s</a> (%d files)</li>' % (slug(r), E(r), c) for r, c in rs.most_common()),
                   ''.join('<li>%s: %s</li>' % (flink(fi, '../'), E(c)) for fi, c in caps),
                   ''.join('<li value="%d"><a href="../%s">%s</a> · %s</li>' % (m['section'], sname(m['section']), E(m['title']), E(m['summary']))
                           for m in ms),
                   ('<p class="k">%d file%s in this topic %s set aside from the lists above. <a href="../set-aside.html">'
                    'Set aside, with reasons</a>.</p>' % (n_aside_t, '' if n_aside_t == 1 else 's',
                                                          'is' if n_aside_t == 1 else 'are')) if n_aside_t else ''))
        site.write('topics/%s.html' % k, '%s: GlobalGrid2050 code explained — %s' % (t, SITE), d, body, 1)

    # Words
    grouped = collections.OrderedDict()
    for w in sorted(words, key=lambda w: (w[0].lower(), w[0], w[5], w[6])):
        grouped.setdefault(w[0], []).append(w)
    pages = collections.defaultdict(list)
    for n, locs in grouped.items():
        pages[word_page_of(n)].append((n, locs))
    wcrumb = '<p class="crumbs">Part of: <a href="../index.html">Explore Code</a> / <a href="index.html">Words A–Z</a></p>'
    for pg, entries in pages.items():
        tr = ''.join('<tr id="%s"><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
            slug(n), E(n), E(locs[0][1]),
            ' '.join(sorted({'<a href="../%s#f%d">%d</a>' % (sname(w[5]), w[6], w[5]) for w in locs})),
            ' · '.join(E(e['word']) for e in vedic.get(n, [])[:2] if len(n) >= 8 and re.search(r'[a-z][A-Z]', n))) for n, locs in entries)
        body = ('<header><p class="brand">GLOBALGRID2050 / EXPLORE CODE / WORDS</p>%s<h1>Words: %s</h1><p>Functions, classes and '
                'workflows defined in the code. The numbers are sections; each opens at the defining file. VEDIC shows a curated '
                'meaning where one exists.</p></header><nav><a href="index.html">Words A–Z</a><a href="../index.html">All topics</a>'
                '<a href="../search.html">Search</a></nav><main><table><thead><tr><th>Word</th><th>Kind</th><th>Sections</th>'
                '<th>VEDIC</th></tr></thead><tbody>%s</tbody></table></main>' % (wcrumb, E(pg), tr))
        site.write('words/%s.html' % pg, 'Code words %s — %s' % (pg, SITE),
                   'Defined functions and classes beginning %s: %s.' % (pg, ', '.join(n for n, l in entries[:8])), body, 1)
    body = ('<header><p class="brand">GLOBALGRID2050 / EXPLORE CODE</p><p class="crumbs">Part of: <a href="../index.html">'
            'Explore Code</a></p><h1>Words A–Z</h1><p>%s distinct words naming %s '
            'definitions.</p></header><nav><a href="../index.html">All topics</a><a href="../search.html">Search</a></nav><main><ul class="links">%s</ul></main>'
            % (format(len(grouped), ','), format(len(words), ','),
               ''.join('<li><a href="%s.html">%s</a> (%d)</li>' % (p, E(p), len(pages[p])) for p in sorted(pages))))
    site.write('words/index.html', 'Code words A–Z — %s' % SITE, 'Alphabetical dictionary of the code estate.', body, 1)

    # Set aside, with reasons (--clean-manifest; clean/CONTRACT.md section 6). Links only: the code stays on its one
    # section page, the evidence beside it there.
    if clean_info:
        cat_n = collections.Counter(rec['category'] for rec in set_aside.values())
        by_r = collections.defaultdict(list)
        for fi in sorted(set_aside, key=lambda i: (files[i]['repo'].lower(), files[i]['path'])):
            by_r[files[fi]['repo']].append(fi)

        def aside_li(fi):
            rec = set_aside[fi]
            stays = rec.get('target_fi')
            return '<li>%s · %s / %s<br><span class="k">%s: %s%s</span></li>' % (
                flink(fi, ''), E(files[fi]['repo']), E(files[fi]['path']), E(CLEAN_CATEGORY_TITLE[rec['category']]),
                E(rec.get('reason') or ''), (' Stays: %s.' % flink(stays, '')) if stays in first_section else '')
        rows = ''.join('<tr id="c-%s"><td>%s</td><td>%s</td><td>%d</td></tr>' % (c, E(t), E(c), cat_n[c])
                       for c, t in CLEAN_CATEGORY_TITLE.items())
        body = ('<header><p class="brand">GLOBALGRID2050 / EXPLORE CODE</p><p class="crumbs">Part of: <a href="index.html">'
                'Explore Code</a> / Set aside</p><h1>Set aside (%d), with reasons</h1><p class="syn">These files are left out '
                'of the topic and repository lists so the main view shows authored, unique code. Nothing was deleted: each '
                'file keeps its section page, which says why it was set aside and shows the evidence. They are candidates '
                'for review by a person.</p><p class="k">%s%s</p></header>'
                '<nav><a href="index.html">All topics</a><a href="search.html">Search</a></nav><main>'
                '<h2>By reason</h2><table><thead><tr><th>Reason</th><th>Category</th><th>Files</th></tr></thead><tbody>%s'
                '</tbody></table><h2>By repository</h2>%s</main>'
                % (len(set_aside), E(clean_info.get('summary') or ''),
                   ' Status: a dry run awaiting owner review.' if clean_info.get('dry_run') else '', rows,
                   ''.join('<h3 id="r-%s"><a href="repos/%s.html">%s</a> (%d)</h3><ul>%s</ul>' % (
                       slug(r), slug(r), E(r), len(fis), ''.join(aside_li(fi) for fi in fis)) for r, fis in sorted(by_r.items()))
                   or '<p>No file in this build is set aside.</p>'))
        site.write('set-aside.html', 'Set aside, with reasons — %s' % SITE,
                   'Files left out of the main Explore Code view (copies, older versions, tool output), each with its reason.',
                   body, 0)

    # Licences, reachability
    pub = sorted(by_repo, key=str.lower)
    for r in pub:
        if metas[r]['license'] == 'none found':
            print('WARNING: %s: no LICENSE file found at the repository root' % r, file=sys.stderr)
    lic_count = collections.Counter(metas[r]['license'] for r in pub)
    n_entry = sum(1 for f in files if f['entry'])
    n_reach = sum(1 for f in files if f['reachable'])
    edge_count = collections.Counter(e[2] for e in edges)
    reach_line = 'Reachability: %d entry points, %d files reachable from them, %d files not reached (candidates for review, never deletion).' % (
        n_entry, n_reach, len(files) - n_reach) + (' Reached means: by a walk over %d resolved references of %d kinds '
                                                   '(imports, page loads, links, estate URLs, workflow and script calls; '
                                                   'comment links are shown as mentions, not followed).'
                                                   % (sum(1 for e in edges if e[2] != 'comment-url'),
                                                      len(edge_count) - ('comment-url' in edge_count)))

    # User journey slices (agentdocs.JOURNEYS, the four journeys named in the owner's brief)
    # The homepage is read from the clone even when its page is left out (very long lines); only link texts and
    # addresses are used, each checked against the non-public digests.
    hp = by_path.get(('globalgrid2050', 'index.html'))
    hp_text = files[hp]['text'] if hp is not None else (
        git(metas['globalgrid2050']['dir'], 'show', 'HEAD:index.html') if metas.get('globalgrid2050', {}).get('dir') else '')
    hp_links = [(t, h) for t, h in agentdocs.homepage_links(hp_text) if not leaks(t) and not leaks(h)]
    resolve_id = lambda u: (resolver.resolve_url(u) or (None,))[0]
    trees = {}

    def other_file(r, p):
        if r not in trees:
            d = metas.get(r, {}).get('dir')
            trees[r] = set(git(d, 'ls-tree', '-r', '--name-only', 'HEAD').split('\n')) if d else set()
        p = p.rstrip('/')
        for c in (p, p + '.md', p + '/index.md', p + '/README.md', p + '.html', p + '/index.html'):
            if c and c in trees[r] and not leaks(c):
                return c
        return ''
    journeys = agentdocs.resolve_journeys(files, list(metas), hp_links, resolve_id, edges, reach_size, imported_by,
                                          resolver.url, other_file)
    # "Start here" per core repository: a homepage launch button into it (its Pages root page first, else the one
    # reaching most files), else its Pages root page, else its published entry point reaching most files, else any
    # entry point reaching most files.
    hp_targets = [j for j in (resolve_id(h) for t, h in agentdocs.homepage_links(hp_text, launch_only=True)
                              if not leaks(t) and not leaks(h)) if j is not None]

    def start_of(r):
        fis = repo_files_all.get(r, [])
        root = by_path.get((r, posixpath.join(resolver.pages_root.get(r, ''), 'index.html')))
        cands = [j for j in hp_targets if files[j]['repo'] == r]
        if cands:
            return max(cands, key=lambda j: (j == root, reach_size.get(j, 0), -j)), 'homepage launch button'
        if root is not None:
            return root, 'Pages root page'
        ents = [i for i in fis if files[i]['entry']]
        pubs = [i for i in ents if files[i]['published']]
        if pubs:
            return max(pubs, key=lambda i: (reach_size.get(i, 0), -i)), 'published entry point reaching most files'
        if ents:
            return max(ents, key=lambda i: (reach_size.get(i, 0), -i)), 'entry point reaching most files'
        return (fis[0], 'first file') if fis else (None, '')
    repo_files_all = collections.defaultdict(list)
    for i, f in enumerate(files):
        repo_files_all[f['repo']].append(i)
    for jn in journeys:
        rows = []
        for k, st in enumerate(jn['steps'], 1):
            notes = ''.join('<p class="k">%s</p>' % E(n) for n in st['notes'])
            if not st['found']:
                rows.append('<h2 id="step-%d">Step %d: %s</h2><p class="flag">Not found in the public estate (no repository, '
                            'homepage launch link or folder name maps this step to code).</p>%s' % (k, k, E(st['label']), notes))
                continue
            def anchor(l):  # repository pages anchor folders that hold files directly: the first at or below
                if not l['folder']:
                    return ''
                ds = sorted({posixpath.dirname(files[i]['path']) for i in repo_files_all[l['repo']]
                             if files[i]['path'].startswith(l['folder'] + '/')})
                return '#d-%s' % slug(ds[0]) if ds else ''
            locs = ''.join('<li><a href="../repos/%s.html%s">%s%s</a> · found by %s: %s · %d files</li>' % (
                slug(l['repo']), anchor(l), E(l['repo']),
                ('/' + E(l['folder'])) if l['folder'] else '', E(l['evidence']), E(l['detail']), l['files'])
                for l in st['locations'])
            ents = ''.join('<li>%s %s · %s%s</li>' % (flink(i, '../'), badge(files[i]['role']), E(files[i]['repo']),
                                                      (' · published at <a href="%s">%s</a>' % (E(files[i]['published']), E(files[i]['published'])))
                                                      if files[i]['published'] else '') for i in st['entry_files'] if main_view(i))
            keys = ''.join('<li>%s · used by %d files</li>' % (flink(i, '../'), len(imported_by[i])) for i in st['key_files']
                           if main_view(i))
            rows.append('<h2 id="step-%d">Step %d: %s</h2><ul>%s</ul>%s<h3>Entry points</h3><ul>%s</ul>%s' % (
                k, k, E(st['label']), locs, notes, ents or '<li>none found</li>',
                ('<h3>Most-used files</h3><ul>%s</ul>' % keys) if keys else ''))
        lk = ''.join('<li>%s</li>' % E(agentdocs.link_sentence(p, files)) for p in jn['links'])
        body = ('<header><p class="brand">GLOBALGRID2050 / EXPLORE CODE / JOURNEYS</p><p class="crumbs">Part of: '
                '<a href="../index.html">Explore Code</a> / User journey slices</p><h1>%s</h1><p class="syn">A cross-repository '
                'workflow %s: %s. Each step is mapped to public code by fixed rules (repository name, a GlobalGrid2050 '
                'homepage launch link, or folder name); links between steps are the resolved references the build found. '
                'A step or link that is not found is said plainly, never filled in.</p></header>'
                '<nav><a href="../index.html">All topics</a>%s<a href="../%s">Text for agents</a></nav>'
                '<main>%s<h2>Links between steps</h2><ul>%s</ul></main>'
                % (E(jn['title']), E(jn['source']), E(' → '.join(s['label'] for s in jn['steps'])),
                   ''.join('<a href="%s.html">Journey %s</a>' % (j2['id'], j2['id'].upper()) for j2 in journeys if j2 is not jn),
                   jn['shard'], ''.join(rows), lk))
        site.write(jn['url'], '%s — %s' % (jn['title'], SITE),
                   '%s: %s, mapped to public GlobalGrid2050 code with evidence.' % (jn['title'], ' → '.join(s['label'] for s in jn['steps'])),
                   body, 1)

    # Index
    total = sum(len(f['lines']) for f in files)
    lefts = ', '.join('%s %s' % (format(v, ','), k) for k, v in sorted(left.items()) if v) or 'nothing'
    def role_strip(k):  # a 6px bar of the topic's file roles, in the visualiser's palette (real counts)
        rc = collections.Counter(f['role'] for fi, f in enumerate(files) if f['topic'] == k and main_view(fi))
        n = sum(rc.values()) or 1
        return '<span class="strip" aria-hidden="true">%s</span>' % ''.join(
            '<i style="width:%.1f%%;background:%s"></i>' % (100.0 * rc[rk] / n, c) for rk, t, c in ROLES if rc[rk])
    tlist = ''.join('<li><a class="t" href="topics/%s.html">%s</a>%s<span class="n">%d sections</span>%s</li>' % (
        k, E(t), E(d), sum(1 for m in section_meta if m['topic'] == k), role_strip(k)) for k, t, d, _ in TOPIC_RX
        if any(m['topic'] == k for m in section_meta))
    def repo_line(r):
        rt = repo_title(r)
        return '<li><a href="repos/%s.html"><strong>%s</strong></a>%s · %s · %d sections %s</li>' % (
            slug(r), E(rt), (' <span class="k">(%s)</span>' % E(r)) if rt != r else '', E(descriptor(r)),
            len(by_repo[r]), ('<span class="k">(draft description awaiting owner approval)</span>'
                              if descriptor_src(r) == 'core_hook_draft' else ''))
    core = [r for r in CORE_REPOS if r in by_repo]
    support = collections.defaultdict(list)
    for r in pub:
        if r not in core:
            support[collections.Counter(files[fi]['topic'] for fi in repo_files[r]).most_common(1)[0][0]].append(r)
    rlist = ('<h2>Core production engines</h2><p class="k">Chosen by the owner.</p><ul>%s</ul>'
             '<details><summary>Supporting data, simulation and R&amp;D</summary>%s</details>'
             % (''.join(repo_line(r) for r in core),
                ''.join('<h3>%s</h3><ul>%s</ul>' % (E(topic_title[k]), ''.join(repo_line(r) for r in support[k]))
                        for k, *_x in TOPICS if support.get(k))))
    azlist = ('<details><summary>All repositories A–Z (%d)</summary><ul class="links">%s</ul></details>'
              % (len(pub), ''.join('<li><a href="repos/%s.html">%s</a> (%d sections)</li>' % (slug(r), E(r), len(by_repo[r])) for r in pub)))
    jlist = ('<h2>User journey slices</h2><p class="k">The four cross-repository workflows named in Ventus Ltd\'s brief, '
             'mapped to public code with evidence; steps or links not found are said plainly.</p><ul>%s</ul>'
             '<h2>For AI agents</h2><p><a href="llms.txt">llms.txt</a> (routing index and agent navigation protocol), '
             'per-topic, per-engine and per-journey text shards listed there, <a href="build_graph.json">build_graph.json</a> '
             '(@@GRAPHSIZE@@; every file with its edges, domain stage, users, data contracts and canonical status) and the Parquet tables '
             'in <a href="search.html">search</a>.</p>'
             % ''.join('<li><a href="%s">%s</a>: %s (<a href="%s">text</a>)</li>' % (
                 jn['url'], E(jn['title']), E(' → '.join(s['label'] + ('' if s['found'] else ' (not found)') for s in jn['steps'])),
                 jn['shard']) for jn in journeys))
    role_n = collections.Counter(f['role'] for f in files)
    legend = ''.join('<li>%s %s: %d files</li>' % (badge(k), E(t), role_n[k]) for k, t, c in ROLES)
    ltable = ''.join('<tr><td><a href="repos/%s.html">%s</a></td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
        slug(r), E(r), E(metas[r]['license']) if metas[r]['license_file'] else '<span class="flag">none found</span>',
        E(metas[r]['license_file'] or '—'), 'yes' if metas[r]['citation'] else 'no') for r in pub)
    j0 = journeys[0]['url'] if journeys else None
    play = ''.join([
        '<li><a class="t" href="visual/index.html">Estate galaxy</a>Fly through every file as a map of stars; tap one to '
        'read what it does.<span class="n">Visualiser</span></li>',
        '<li hidden data-probe="chess/index.html"><a class="t">Code chess</a>Groups of related code play chess, every move '
        'explained.<span class="n">Game</span></li>',
        '<li hidden data-probe="kuiper/index.html"><a class="t">Kuiper for each repository</a>Each repository as its own '
        'small solar system of files.<span class="n">Worlds</span></li>',
        ('<li><a class="t" href="%s">Journeys</a>Follow real work across repositories, step by step: %s.<span class="n">%d '
         'journeys</span></li>' % (j0, E(journeys[0]['title']), len(journeys))) if j0 else '',
        '<li><a class="t" id="surprise" href="%s">Surprise me</a>Open a random page of the code estate.<span class="n">'
        '%d sections</span></li>' % (sname(1), len(sections)),
        '<li hidden data-probe="more.html"><a class="t">Explore more</a>Every extra experience in one place.'
        '<span class="n">Hub</span></li>'])
    aside_link = ('<p class="k">Clean view: copies, older versions and tool output are left out of these lists. '
                  '<a href="set-aside.html">Set aside (%d), with reasons</a>.</p>' % len(set_aside)) if clean_info else ''
    about = ('<h2>About this estate</h2><p>Ventus Ltd states its purpose for Explore Code as follows. It is a plain-English '
             'translation layer and dependency map, so that people who do not use GitHub (energy professionals, planners, '
             'landowners, procurement teams) and AI agents can read, search and understand this domain engineering code '
             'without cloning each repository. Ventus Ltd describes the code volume as the byproduct of rapid, ground-up '
             'application iteration and fine-tuning, and this map as the first step before dead-code distillation and '
             'functional visualisation.</p><p>In Ventus Ltd\'s words, modelling the full upstream TSO/DNO network '
             '(gridatlas, 132kV, data-interconnectors) provides upstream engineering foresight, while its commercial '
             'execution is deliberately bounded to HV materials procurement and inside-the-fence electrical and civil design '
             'below 33kV. Its on-road and off-road SatNav work (satnav, lidar, soil) starts from the observation, as Ventus '
             'Ltd puts it, that about 92% of the UK landmass is off-road private land while roads and homes cover about 8%, '
             'and that standard SatNavs fail at the farm gate: using open utility coordinates (for example UK Power Networks\' '
             'secondary 11kV/400V substations), it aims to bridge the public road network to exact off-road coordinates, '
             'access gates, terrain slope (LiDAR), ground-bearing limits (soil) and overhead or buried electrical hazards.</p>')
    body = ('<header><p class="brand">GLOBALGRID2050</p><p class="crumbs">Part of: <a href="https://globalgrid2050.com/">'
            'GlobalGrid2050</a></p><h1>Explore Code</h1><section class="playrow" aria-label="Play"><h2>Play</h2>'
            '<ul class="cards play">%s</ul></section><p>The open code behind GlobalGrid2050, built '
            'for the energy transition, explained in plain English and readable by people and AI agents. %s lines of unique '
            'code from %d public repositories in %d sections, grouped by what the code is for. Each file carries a plain-English '
            'title and synopsis, what it achieves, why it matters (what uses it), and a link to the exact lines on GitHub.</p>'
            '<p class="syn">Ventus Ltd states that this estate is for engineers, developers, procurement teams, landowners and '
            'planners, and AI agents who need to read the code without cloning it. In its words, it bridges upstream GB grid '
            'topology (the TSO/DNO network) with sub-33kV inside-the-fence site design, HV materials procurement, and on-road '
            'and off-road field SatNav.</p>'
            '<details class="k"><summary>About this build</summary><p class="k">Generator %s. Cut %s. Left out: %s. %s%s '
            'Companion to <a href="https://globalgrid2050.com/kuiper/">Kuiper</a>.</p></details></header>'
            '<nav aria-label="Site"><a href="https://globalgrid2050.com/">GlobalGrid2050</a><a href="visual/index.html">Visualiser</a>'
            '<a href="search.html">Search all code</a><a href="words/index.html">Words A–Z</a>'
            '<a data-probe="more.html" hidden>Explore more</a><a data-probe="pilot/index.html" hidden>Drone View</a>'
            '<a href="llms.txt">llms.txt</a></nav>'
            '<main><h2>Start with a topic</h2><ul class="cards">%s</ul>%s%s%s<details><summary>Colours: what each file does</summary>'
            '<p>Each file block on a '
            'section page has a coloured stripe and badge for its function, decided by fixed rules from its names, '
            'definitions and calls. The State line names where "What it achieves" came from: comment (the file\'s own '
            'comment), code (a VEDIC meaning matched by function name), readme (file name plus a README sentence naming it) '
            'or name (the file name alone).</p><ul class="links">%s</ul></details><details><summary>About this estate</summary>%s</details>'
            '<details><summary>Licences</summary><p>Detected from each repository\'s own LICENSE file; code is under each '
            'repository\'s own licence.</p><table><thead><tr><th>Repository</th><th>Licence</th><th>File</th><th>CITATION.cff</th></tr></thead>'
            '<tbody>%s</tbody></table></details>%s</main><script>%s</script>'
            % (play, format(total, ','), len(by_repo), len(sections), GENERATOR_VERSION, stamp, E(lefts), E(reach_line),
               (' Clean view: %d files set aside from the lists (<a href="set-aside.html">with reasons</a>).' % len(set_aside))
               if clean_info else '', tlist, aside_link, rlist, jlist, legend,
               about.replace('<h2>About this estate</h2>', ''), ltable, azlist, PLAY_JS % len(sections)))
    ld = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'WebSite', '@id': base + '#site', 'name': SITE, 'url': base, 'publisher': ventus_org(), 'author': ventus_org(),
         'potentialAction': {'@type': 'SearchAction', 'target': base + 'search.html'}},
        {'@type': 'CollectionPage', 'name': 'Explore Code', 'url': base + 'index.html', 'isPartOf': {'@id': base + '#site'},
         'about': 'Open energy-transition code from public Ventusltd repositories', 'author': ventus_org(),
         'hasPart': [{'@type': 'CollectionPage', 'name': t, 'url': base + 'topics/%s.html' % k} for k, t, d, _ in TOPIC_RX
                     if any(m['topic'] == k for m in section_meta)]}]}
    index_page = (body, ld)  # written after build_graph.json, whose size it names

    # Tables
    write_parquet(out, files, sections, section_meta, words, code_rows, stamp, topic_title)

    # Search (DuckDB in the browser over code.parquet)
    search_js = r"""
const VER='1.29.0',EXTV='v1.1.1',CDN='https://cdn.jsdelivr.net/npm/@duckdb/duckdb-wasm@'+VER+'/dist/',LOCAL=new URL(DUCK,location.href).href;let conn=null,loading=null;
const st=document.getElementById('st'),res=document.getElementById('res'),q=document.getElementById('q'),bar=document.getElementById('bar'),fb=document.getElementById('fb');
const say=t=>{st.textContent=t};const prog=p=>{bar.hidden=false;bar.firstChild.style.width=Math.max(2,Math.min(100,p))+'%'};
const mb=b=>(b/1048576).toFixed(1)+' MB';
async function have(u){try{const r=await fetch(u,{method:'HEAD',cache:'no-cache'});return r.ok}catch(e){return false}}
async function engine(){
 const local=await have(LOCAL+'VERSION');let duckdb,bundles;
 if(local){duckdb=await import(LOCAL+'duckdb-browser.mjs');const m=await have(LOCAL+'duckdb-mvp.wasm');
  bundles={eh:{mainModule:LOCAL+'duckdb-eh.wasm',mainWorker:LOCAL+'duckdb-browser-eh.worker.js'},
   mvp:m?{mainModule:LOCAL+'duckdb-mvp.wasm',mainWorker:LOCAL+'duckdb-browser-mvp.worker.js'}:{mainModule:CDN+'duckdb-mvp.wasm',mainWorker:CDN+'duckdb-browser-mvp.worker.js'}}}
 else{duckdb=await import('https://cdn.jsdelivr.net/npm/@duckdb/duckdb-wasm@'+VER+'/+esm');bundles=duckdb.getJsDelivrBundles()}
 const b=await duckdb.selectBundle(bundles);const same=b.mainWorker.startsWith(location.origin);
 const u=same?null:URL.createObjectURL(new Blob([`importScripts(${JSON.stringify(b.mainWorker)});`],{type:'text/javascript'}));
 const d=new duckdb.AsyncDuckDB(new duckdb.ConsoleLogger(duckdb.LogLevel.WARNING),new Worker(u||b.mainWorker));
 await d.instantiate(b.mainModule,b.pthreadWorker,p=>{if(p&&p.bytesTotal){prog(80*p.bytesLoaded/p.bytesTotal);say('Loading the search engine ('+(local?'from this site':'from jsDelivr')+'): '+mb(p.bytesLoaded)+' of '+mb(p.bytesTotal)+'…')}});
 if(u)URL.revokeObjectURL(u);prog(85);const c=await d.connect();
 if(local){const v=b.mainModule.includes('-eh')?'wasm_eh':'wasm_mvp';
  if(await have(LOCAL+'ext/'+EXTV+'/'+v+'/parquet.duckdb_extension.wasm'))await c.query(`SET custom_extension_repository='${LOCAL}ext'`)}
 return c}
function db(){if(conn)return Promise.resolve(conn);if(!loading){say('Loading the search engine…');prog(2);loading=engine().then(c=>conn=c,e=>{loading=null;throw e})}return loading}
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function run(e){e&&e.preventDefault();const t=q.value.trim();if(t.length<3){say('Type at least 3 characters.');return}
 fb.hidden=true;history.replaceState(null,'','?q='+encodeURIComponent(t));
 try{const c=await db();say('Searching '+NLINES+' lines…');prog(90);const url=new URL('data/code.parquet',location.href).href;
 const s=await c.prepare(`SELECT repo,path,line,text,section,block FROM read_parquet('${url}') WHERE text ILIKE ? LIMIT 300`);
 const r=(await s.query('%'+t+'%')).toArray();await s.close();prog(100);bar.hidden=true;
 res.innerHTML=r.map(x=>`<li><a href="s/${String(x.section).padStart(WIDTH,'0')}.html#f${x.block}">${esc(x.repo)} / ${esc(x.path)}:${x.line}</a><pre><code>${esc(String(x.text).slice(0,300))}</code></pre></li>`).join('');
 say(r.length+(r.length==300?'+':'')+' matches for “'+t+'”')}
 catch(err){bar.hidden=true;console.warn(err);say('Search could not load (the network is slow or offline, or a download was blocked).');fb.hidden=false}}
document.getElementById('f').onsubmit=run;
document.querySelectorAll('[data-q]').forEach(b=>b.addEventListener('click',()=>{q.value=b.dataset.q;run()}));
const q0=new URLSearchParams(location.search).get('q');if(q0){q.value=q0;run()}
"""
    pq = os.path.join(out, 'data', 'code.parquet')
    pq_note = '%.0f MB' % (os.path.getsize(pq) / 1048576.0) if os.path.exists(pq) else 'about 16 MB'
    chips = ''.join('<li><button type="button" data-q="%s">%s</button></li>' % (E(w), E(w))
                    for w in ('haversine', 'derating', 'substation', '33kV'))
    body = ('<header><p class="brand">GLOBALGRID2050 / EXPLORE CODE</p><p class="crumbs">Part of: <a href="index.html">Explore Code</a> / Search</p>'
            '<h1>Search all code</h1><p>Searches every line of the %s with DuckDB running in your browser, reading the '
            '<a href="data/code.parquet">code.parquet</a> table.</p>'
            '<p class="k">The first search downloads the search engine (about 36 MB, served compressed where the browser '
            'allows) and the code table (%s), so it is best on Wi-Fi; later searches reuse them. Browsing by '
            '<a href="index.html">topic</a> or <a href="words/index.html">Words A–Z</a> needs no download.</p></header>'
            '<nav aria-label="Site"><a href="index.html">All topics</a><a href="words/index.html">Words A–Z</a></nav><main>'
            '<form id="f" role="search"><label for="q">Search all code</label> <input id="q" type="search" name="q" '
            'placeholder="e.g. haversine, derating, substation" autocomplete="off" enterkeyhint="search"> '
            '<button>Search</button></form><ul class="chips" aria-label="Examples">%s</ul>'
            '<div id="bar" class="bar" hidden><i></i></div><p id="st" class="k" role="status" aria-live="polite"></p>'
            '<div id="fb" class="aside" hidden><p>Search could not load here. Try a <a href="index.html">topic</a> or '
            '<a href="words/index.html">Words A–Z</a>; every file is also listed on its <a href="index.html">repository page</a>.</p></div>'
            '<ol id="res"></ol><noscript>Search needs JavaScript. '
            'Browse by <a href="index.html">topic</a> or <a href="words/index.html">word</a> instead.</noscript></main>'
            '<script type="module">const NLINES=%s,WIDTH=%d,DUCK=%s;%s</script>'
            % (format(total, ',') + ' lines', pq_note, chips, json.dumps(format(total, ',')), width, json.dumps(DUCKDB_PATH), search_js))
    site.write('search.html', 'Search the GlobalGrid2050 code — %s' % SITE, 'Full-text search over every line of the code estate.', body, 0)
    if duckdb_dir:  # optional: place a prepared vendor folder (see DUCKDB_FILES); missing -> warning, CDN fallback stays
        dd = os.path.join(out, DUCKDB_PATH)
        have = [n for n in DUCKDB_FILES if os.path.isfile(os.path.join(duckdb_dir, n))]
        if 'duckdb-browser.mjs' in have and 'duckdb-eh.wasm' in have and 'duckdb-browser-eh.worker.js' in have and 'VERSION' in have:
            os.makedirs(dd, exist_ok=True)
            for n in have + [e for e in DUCKDB_EXT if os.path.isfile(os.path.join(duckdb_dir, e))]:
                os.makedirs(os.path.dirname(os.path.join(dd, n)), exist_ok=True)
                shutil.copyfile(os.path.join(duckdb_dir, n), os.path.join(dd, n))
        else:
            print('WARNING: --duckdb-dir %s lacks %s; search.html will use jsDelivr' % (
                duckdb_dir, ', '.join(n for n in DUCKDB_FILES[:3] + ('VERSION',) if n not in have)), file=sys.stderr)


    # Machine-readable graph (GRAPH-CONTRACT.md)
    def gh_url(i):
        f = files[i]
        return 'https://github.com/Ventusltd/%s/blob/%s/%s#L1-L%d' % (f['repo'], f['commit'], urllib.parse.quote(f['path']),
                                                                    max(1, len(f['lines'])))

    def vedic_lines(f):
        return ['%s (%s): %s%s. %s -> %s' % (e['word'], e.get('gg_id', ''), e.get('estate_group') or '',
                                             (' · ' + e['discipline']) if e.get('discipline') else '',
                                             ', '.join(e.get('inputs') or []), e.get('output') or '') for e in f['vedic'][:3]]
    gfiles = [{
        'id': i, 'repo': f['repo'], 'path': f['path'],
        'folder_hierarchy': [f['repo']] + f['path'].split('/')[:-1],
        'lang': LANG.get(ext(f['path']), ext(f['path']).upper() or 'text'), 'lines': len(f['lines']),
        'section': first_section[i][0], 'block': first_section[i][1], 'title': f['title'],
        'synopsis': f['synopsis'], 'achieves': f['achieves'], 'achieves_provenance': f['achieves_src'], 'description_note': f.get('desc_note', ''), 'why': f['why'], 'context': f['context'],
        'essay_status': f['essay_status'], 'stage': f['stage'], 'role': f['role'], 'pattern': f['pattern'],
        'entry': f['entry'], 'reachable': f['reachable'], 'kind': f['kind'], 'name_words': f['name_words'],
        'imports': f['links'], 'edge_kinds': f['link_kinds'], 'imports_external': f['ext_imports'],
        'dependents': imported_by.get(i, []), 'mentions': f['mentions'], 'mentioned_by': mentioned_by.get(i, []),
        'defines': [n for n, k, ln in f['defs'] if not leaks(n)][:30], 'pure': not f['effects'],
        'published': f['published'], 'domain_stage': f['dstage'], 'domain_stage_evidence': f['dstage_ev'],
        'commercial_user': f['users'], 'data_contracts': f['dc'], 'canonical_status': f['canon'],
        'duplicate_of': f['dup_of'], 'four_part': agentdocs.compact_four_part({k: v for k, v in f['four'].items() if v}, f['dstage']),
        'signatures': f['sigs'], 'reached_from_entries': len(reached_by.get(i, [])),
    } for i, f in enumerate(files)]
    if clean_info:  # additive (clean/CONTRACT.md section 6): main | <category>
        for i, g in enumerate(gfiles):
            g['clean_status'] = set_aside[i]['category'] if i in set_aside else 'main'
    graph = {
        'schema': 'explore-build-graph-v1', 'rules_version': agentdocs.RULES_VERSION, 'cut': stamp, 'base': base,
        'generator_version': GENERATOR_VERSION,
        'roles': [{'id': k, 'title': t, 'colour': c} for k, t, c in ROLES],
        'domain_stages': [{'id': k, 'title': t, 'meaning': d} for k, t, d in agentdocs.DOMAIN_STAGES],
        'commercial_users': agentdocs.USERS, 'canonical_statuses': agentdocs.CANONICAL,
        'provenance_confidence': agentdocs.CONFIDENCE,
        'topics': [{'id': k, 'title': t, 'sections': sum(1 for m in section_meta if m['topic'] == k)} for k, t, d, _ in TOPIC_RX
                   if any(m['topic'] == k for m in section_meta)],
        'repos': [{'repo': r, 'commit': metas[r]['commit'], 'license': metas[r]['license'],
                   'license_file': metas[r]['license_file'], 'citation': metas[r]['citation'],
                   'readme_summary': metas[r]['readmes'].get('', ('', ''))[1] if root_ok(r) else '',
                   'descriptor': descriptor(r, 400), 'descriptor_provenance': descriptor_src(r),
                   **({'descriptor_status': CORE_HOOKS_STATUS, 'descriptor_source': CORE_HOOKS_SOURCE} if hook_of(r) else {}),
                   'core': r in CORE_REPOS} for r in pub],
        'sections': [{'section': m['section'], 'url': sname(m['section']), 'topic': m['topic'], 'repos': m['repos'],
                      'lines': m['lines'], 'title': m['title']} for m in section_meta],
        'files': gfiles,
        'edge_kinds': [{'id': k, 'verb': v, 'label': l, 'evidence': d} for k, v, l, d in EDGE_KINDS],
        'edges': edges,
        'journeys': journeys,
    }
    if clean_info:
        graph['clean'] = {k: clean_info[k] for k in ('graph_cut', 'dry_run', 'summary', 'set_aside', 'stale', 'not_in_build')}
        graph['clean']['page'] = 'set-aside.html'
    with open(os.path.join(out, 'build_graph.json'), 'w', encoding='utf-8') as fh:
        json.dump(graph, fh, ensure_ascii=False, separators=(',', ':'))
    gz = os.path.getsize(os.path.join(out, 'build_graph.json'))
    site.write('index.html', 'Explore Code: GlobalGrid2050 open energy-transition code, explained',
               'The open code behind GlobalGrid2050 in plain English: cables, solar and storage, grid networks, maps, '
               'markets and AI agents, readable by people and AI.',
               index_page[0].replace('@@GRAPHSIZE@@', '%.1f MB' % (gz / 1048576.0) if gz >= 1048576 else '%d KB' % max(1, gz // 1024)),
               0, index_page[1])

    # Agent text shards (agentdocs.py): per topic, per core repository, per journey; llms-full.txt if small enough
    def block(i):
        g = dict(gfiles[i], vedic=vedic_lines(files[i]), four=files[i]['four'])
        if files[i]['dup_of'] is not None:
            d = files[files[i]['dup_of']]
            g['duplicate_of_label'] = '%s/%s' % (d['repo'], d['path'])
        kinds = collections.Counter(files[i]['link_kinds'])
        g['edges_summary'] = 'uses %d estate file%s%s; used by %d; mentioned by %d' % (
            len(files[i]['links']), '' if len(files[i]['links']) == 1 else 's',
            (' (%s)' % ', '.join('%s %d' % kv for kv in kinds.most_common())) if kinds else '',
            len(imported_by.get(i, [])), len(mentioned_by.get(i, [])))
        return agentdocs.shard_block(g, base, '%s#f%d' % (sname(first_section[i][0]), first_section[i][1]), gh_url(i))
    blocks = [block(i) for i in range(len(files))]
    legend_txt = ('Attribution: %s. Cut %s. Generated deterministically from the public Ventusltd repositories by '
                  'tools/explore/build.py (rules %s); every statement is evidence-keyed and links to the exact commit and '
                  'lines. Fields per file: Source (GitHub commit URL with line range), Page (Explore Code section), '
                  'Synopsis, What it achieves (provenance), the four-part block, Signatures, VEDIC, domain_stage, '
                  'commercial_user, canonical_status, data_contracts, Edges. Rules: %sllms.txt (Agent Navigation Protocol) '
                  'and GRAPH-CONTRACT.md.\n' % (AUTHOR, stamp, agentdocs.RULES_VERSION, base))
    shards = []  # (group, label, [(name, size)])

    def write_shard(group, label, stem, title, intro, fis):
        header = '# %s\n\n%s\n%s\n' % (title, legend_txt, intro)
        parts = agentdocs.split_parts(stem, header, [blocks[i] for i in fis])
        out_parts = []
        for name, text in parts:
            with open(os.path.join(out, name), 'w', encoding='utf-8', newline='\n') as fh:
                fh.write(text)
            out_parts.append((name, len(text.encode('utf-8'))))
        shards.append((group, label, out_parts))
        return out_parts
    topic_shards = {}
    for k, t, d, _ in TOPIC_RX:
        fis = [i for i, f in enumerate(files) if f['topic'] == k]
        if fis:
            topic_shards[k] = write_shard('topic', t, k, '%s — %s (text shard)' % (t, SITE),
                                          'Topic page: %stopics/%s.html. %s %d files.\n' % (base, k, d, len(fis)), fis)
    core = [r for r in CORE_REPOS if r in by_repo]
    start_here, repo_shards = {}, {}
    for r in core:
        # The front teaches (agent reading review): summary and live pages first, the most-used files next,
        # tests and CI last (agentdocs.shard_order).
        fis = sorted(repo_files[r], key=lambda i: agentdocs.shard_order(dict(
            path=files[i]['path'], kind=files[i]['kind'], role=files[i]['role'], entry=files[i]['entry'],
            published=files[i]['published'], n_dependents=len(imported_by.get(i, [])))))
        start_here[r] = start_of(r)
        live = [i for i in fis if files[i]['entry'] and files[i]['published']][:5]
        summary = ('Summary%s: %s\n' % ({'core_hook_draft': ' (draft awaiting owner approval)', 'code': ' (from code evidence)'}
                                         .get(descriptor_src(r), ''), descriptor(r, 1200)))
        if live:
            summary += 'Live pages: %s\n' % '; '.join('%s %s' % (files[i]['title'], files[i]['published']) for i in live)
        summary += 'Order below: live entry pages, other entry points, most-used files; tests and CI last.\n'
        repo_shards[r] = write_shard('repo', r, 'repo-' + slug(r), '%s (%s) — core production engine — %s (text shard)'
                                     % (repo_title(r), r, SITE),
                                     'Repository page: %srepos/%s.html. Licence: %s. Commit %s. %d files.\n%s'
                                     % (base, slug(r), metas[r]['license'], metas[r]['commit'], len(fis), summary), fis)
    for jn in journeys:
        intro = ['Journey page: %s%s. Steps (%s):' % (base, jn['url'], jn['source'])]
        for k, st in enumerate(jn['steps'], 1):
            if not st['found']:
                intro.append('%d. %s: not found in the public estate.%s' % (k, st['label'], ''.join(' ' + n for n in st['notes'])))
            else:
                intro.append('%d. %s: %s' % (k, st['label'], '; '.join('%s%s (found by %s: %s)' % (
                    l['repo'], '/' + l['folder'] if l['folder'] else '', l['evidence'], l['detail']) for l in st['locations'])))
        intro.append('\nLinks between steps:')
        intro += ['- ' + agentdocs.link_sentence(p, files) for p in jn['links']]
        header = '# %s — %s (text shard)\n\n%s\n%s\n' % (jn['title'], SITE, legend_txt, '\n'.join(intro) + '\n')
        body = []
        for k, st in enumerate(jn['steps'], 1):
            body.append('## Step %d: %s\n\n' % (k, st['label']) + ('' if st['found'] else 'Not found in the public estate.\n\n'))
            body += [blocks[i] for i in dict.fromkeys(st['entry_files'] + st['key_files'])]
        parts = agentdocs.split_parts('journey-' + jn['id'], header, body)
        out_parts = []
        for name, text in parts:
            with open(os.path.join(out, name), 'w', encoding='utf-8', newline='\n') as fh:
                fh.write(text)
            out_parts.append((name, len(text.encode('utf-8'))))
        jn['shard'] = out_parts[0][0]
        shards.append(('journey', jn['title'], out_parts))
    full_size = sum(len(b.encode('utf-8')) for b in blocks)
    full_name = None
    if full_size < 25 * 1024 * 1024:
        full_name = 'llms-full.txt'
        with open(os.path.join(out, full_name), 'w', encoding='utf-8', newline='\n') as fh:
            fh.write('# %s — every file (text)\n\n%s\nOrdered by topic, repository and path.\n\n' % (SITE, legend_txt))
            fh.writelines(blocks)
    else:
        full_name = 'llms-full-index.txt'
        with open(os.path.join(out, full_name), 'w', encoding='utf-8', newline='\n') as fh:
            fh.write('# %s — shard index\n\nllms-full.txt would be %d bytes, so it is not written; fetch the shards.\n\n%s'
                     % (SITE, full_size, ''.join('- %s%s (%d bytes)\n' % (base, n, z) for g, l, ps in shards for n, z in ps)))
    full_bytes = os.path.getsize(os.path.join(out, full_name))
    agent_files = ['llms.txt', full_name] + [n for g, l, ps in shards for n, z in ps]

    # Crawl aids: sitemap index of an "essays" sitemap (hubs), a "code" sitemap (sections), an "agents" sitemap (text)
    hubs = ['index.html', 'search.html', 'words/index.html'] + ['topics/%s.html' % k for k, *_ in TOPICS
                                                                if any(m['topic'] == k for m in section_meta)] + \
           ['repos/%s.html' % slug(r) for r in pub] + [jn['url'] for jn in journeys] + ['words/%s.html' % p for p in sorted(pages)]
    code = [sname(i) for i in range(1, len(sections) + 1)]
    lastmod = stamp[:10]
    smaps = ('sitemap-essays.xml', 'sitemap-code.xml', 'sitemap-agents.xml')
    for name, urls in zip(smaps, (hubs, code, agent_files + ['build_graph.json'])):
        with open(os.path.join(out, name), 'w') as fh:
            fh.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                     + ''.join('<url><loc>%s%s</loc><lastmod>%s</lastmod></url>\n' % (base, E(u), lastmod) for u in urls)
                     + '</urlset>\n')
    with open(os.path.join(out, 'sitemap.xml'), 'w') as fh:
        fh.write('<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                 + ''.join('<sitemap><loc>%s%s</loc><lastmod>%s</lastmod></sitemap>\n' % (base, n, lastmod)
                           for n in smaps) + '</sitemapindex>\n')
    with open(os.path.join(out, 'robots-sitemaps.txt'), 'w') as fh:
        fh.write(''.join('Sitemap: %s%s\n' % (base, n) for n in ('sitemap.xml',) + smaps))

    # llms.txt: the routing index (agentdocs; owner brief requirement 1a), kept under ~15k tokens
    def kb(z):
        return '%.0f KB' % (z / 1024) if z < 1024 * 1024 else '%.1f MB' % (z / 1024 / 1024)

    def shard_refs(parts):
        return ', '.join('%s%s (%s)' % (base, n, agentdocs.size_label(z)) for n, z in parts)

    def page_cost(rel):
        pth = os.path.join(out, rel)
        return ' (%s)' % agentdocs.size_label(os.path.getsize(pth)) if os.path.exists(pth) else ''
    n_unr = len(files) - n_reach
    canon_n = collections.Counter(f['canon'] for f in files)
    L = ['# GlobalGrid2050 Explore Code', '',
         'Attribution: %s. Source repositories: https://github.com/Ventusltd (%d public repositories, each read at its HEAD '
         'commit). Code is under each repository\'s own licence (see Licences). Cut %s. Rules %s.' % (
             AUTHOR, len(pub), stamp, agentdocs.RULES_VERSION), '',
         '> The open code behind GlobalGrid2050: %s lines of unique code from %d public Ventusltd repositories, %d files in '
         '%d static pages with the code as plain text. This file is a routing index: start from a core engine, a topic or '
         'a journey below, then fetch the matching text shard or build_graph.json.' % (
             format(total, ','), len(by_repo), len(files), len(sections)), '',
         '## Elevator (read this first)', ''] + agentdocs.elevator(
        ' '.join(agentdocs.mission_sentences()[k] for k in agentdocs.ELEVATOR_MISSION),
        [(repo_title(r), ('(draft) ' if descriptor_src(r) == 'core_hook_draft' else '') + descriptor(r, 200),
          '%srepos/%s.html%s' % (base, slug(r), page_cost('repos/%s.html' % slug(r)))) for r in core],
        'Sizes and token costs (characters / 4) stand beside every link; anything over 200k tokens says so.') + [
         '', '## Domain and commercial mission (continued)', '',
         ' '.join(x for k, x in enumerate(agentdocs.mission_sentences()) if k not in agentdocs.ELEVATOR_MISSION)] + [
         '', '## Core production engines (start here)', '',
         'Chosen by the owner (CORE_REPOS in build.py). "Start here" is the repository page plus one entry point: a '
         'GlobalGrid2050 homepage launch button into the repository (its Pages root page first), else its Pages root page, '
         'else its published entry point reaching the most files, else any entry point reaching the most files.', '']
    for r in core:
        i, why_start = start_here[r]
        L.append('- **%s** (%s): %sStart here: %srepos/%s.html%s%s · text shard: %s' % (
            repo_title(r), r, {'readme': '', 'core_hook': '', 'core_hook_draft': '(one-line draft above, awaiting owner approval) '}.get(
                descriptor_src(r), '(one line above from code evidence) '),
            base, slug(r),
            (' · entry point "%s" %s%s#f%d (%s; reaches %d files%s)' % (
                files[i]['title'], base, sname(first_section[i][0]), first_section[i][1], why_start, reach_size.get(i, 0),
                ('; live at %s' % files[i]['published']) if files[i]['published'] else '')) if i is not None else '',
            (' · site: %s' % metas[r]['pages']) if metas[r]['pages'] else '', shard_refs(repo_shards[r])))
    L += ['', '## Topic hubs', '']
    for k, t, d, _ in TOPIC_RX:
        if k in topic_shards:
            L.append('- **%s**: %s HTML: %stopics/%s.html · text: %s' % (t, d, base, k, shard_refs(topic_shards[k])))
    L += ['', '## User journey slices', '',
          'The four cross-repository workflows named in Ventus Ltd\'s brief, mapped to code by fixed rules (repository name, '
          'GlobalGrid2050 homepage launch link, folder name). Steps or links that were not found are stated, never filled in.', '']
    for jn in journeys:
        L.append('- **%s**: %s. HTML: %s%s · text: %s%s' % (
            jn['title'], ' → '.join(s['label'] + ('' if s['found'] else ' (not found in the public estate)') for s in jn['steps']),
            base, jn['url'], base, jn['shard']))
    L += ['', '## Agent navigation protocol', '',
          '1. **Graph.** Fetch %sbuild_graph.json (one compact JSON file; contract: GRAPH-CONTRACT.md in Ventusltd/cosmic, '
          'tools/explore). `files[i]` has repo, path, title, synopsis, achieves (+ achieves_provenance), why, role, stage, '
          'entry, reachable, imports / dependents (file ids, "what it uses" / "what uses it"), edge_kinds, domain_stage, '
          'commercial_user, data_contracts, canonical_status, duplicate_of, four_part, signatures, section and block. '
          '`edges` is [[from_id, to_id, kind, via]]; `journeys` holds the slices above. Ids are stable within one cut only: '
          'key on repo + path across cuts. Example: `jq \'.files[] | select(.repo=="satnav" and .entry) | .path\'`.' % base,
          '2. **Tables.** DuckDB reads the Parquet tables over HTTP: `SELECT repo, path, line, text FROM '
          'read_parquet(\'%sdata/code.parquet\') WHERE text ILIKE \'%%haversine%%\'` (every line; columns repo, path, line, '
          'text, section, block). Also data/files.parquet (section, block, repo, commit_sha, path, blob_sha, line_from, '
          'line_to, topic, capability), data/sections.parquet and data/words.parquet (definitions).' % base,
          '3. **Confidence.** Where a statement came from, highest first: human (an essay written by people, '
          'essay_status human) > comment (the file\'s own comment) > code (a VEDIC dictionary meaning matched by function '
          'name) > readme (a README sentence naming the file) > name (the file name alone). Section pages show this as the '
          'State line. Prefer higher tiers; treat name-only statements as hints.',
          '4. **Labels.** domain_stage, commercial_user, data_contracts and canonical_status are fixed rules over evidence '
          '(path and repository words, voltages and coordinate systems in the code, edges); `unknown` or empty means no '
          'evidence, not "none". `domain_stage_evidence` says which rule decided. Note: %s; rules: %s' % (
              LABELS_NOTE % agentdocs.RULES_VERSION, RULES_URL),
          '5. **Reachability.** entry = an HTML page, workflow, CLI script, package entry or file a page/workflow loads. '
          'reachable = reached from an entry point over resolved references of every kind (imports, page loads, links, '
          'estate URLs, workflow and script calls; comment links are mentions and are not followed). Blind spots: paths '
          'built at run time, JSON manifests, shell loops. %s' % reach_line,
          '6. **Review rule.** %d files are not reached (canonical_status unreached_review or duplicate_candidate: %d '
          'unreached_review, %d duplicate_candidate). They are candidates for review: never delete them, and never rely on '
          'them as live behaviour, without review by a person.' % (n_unr, canon_n['unreached_review'],
                                                                    canon_n['duplicate_candidate']),
          '7. **Verify.** Every file is keyed repo@commit path:from-to with its blob SHA. Check any claim at '
          'https://github.com/Ventusltd/<repo>/blob/<commit>/<path>#L<from>-L<to> (raw: '
          'https://raw.githubusercontent.com/Ventusltd/<repo>/<commit>/<path>). Pages state what cannot be concluded: '
          'whether code runs, is live, or is correct.',
          '', '## Text shards and data', '',
          '- Every file, one text: %s%s (%s)%s' % (base, full_name, agentdocs.size_label(full_bytes),
                                                   '' if full_name == 'llms-full.txt' else ' (index of shards; the full text would be too large)'),
          '- Shards: %d topic, %d core engine and %d journey files listed above; each under 5 MB, split into -01, -02 parts '
          'when larger.' % (sum(len(ps) for g, l, ps in shards if g == 'topic'), sum(len(ps) for g, l, ps in shards if g == 'repo'),
                            sum(len(ps) for g, l, ps in shards if g == 'journey')),
          '- Graph: %sbuild_graph.json · Parquet: %sdata/code.parquet, %sdata/files.parquet, %sdata/sections.parquet, '
          '%sdata/words.parquet' % (base, base, base, base, base),
          '- Sitemaps: %ssitemap.xml (pages, sections, agent text) · visual explorer: %svisual/index.html' % (base, base),
          '- Drone View (3D flight over Britain\'s electricity grid; illustrative public data, not live): %spilot/index.html'
          % base,
          '', '## Licences', '']
    L += ['- %s: %s%s' % (r, metas[r]['license'], ' (CITATION.cff)' if metas[r]['citation'] else '') for r in pub]
    llms = '\n'.join(L) + '\n'
    with open(os.path.join(out, 'llms.txt'), 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(llms)
    if agentdocs.approx_tokens(llms) > 15000:
        print('WARNING: llms.txt is about %d tokens (budget 15000)' % agentdocs.approx_tokens(llms), file=sys.stderr)
    dup = sum(c - 1 for c in site.titles.values() if c > 1)
    print('%s lines, %d files, %d sections, %d repositories, %d words; left out: %s'
          % (format(total, ','), len(files), len(sections), len(by_repo), len(words), lefts))
    print('Licences: %s' % ', '.join('%s %d' % (k, v) for k, v in lic_count.most_common()))
    print('Context: %d files with README context, %d with human essays; %d duplicate page titles'
          % (sum(1 for f in files if f['context']), sum(1 for f in files if f['essay_status'] == 'human'), dup))
    print(reach_line)
    print('Edges: %d (%s); via: %s' % (len(edges), ', '.join('%s %d' % kv for kv in edge_count.most_common()),
                                       ', '.join('%s %d' % kv for kv in collections.Counter(e[3] or 'path' for e in edges).most_common())))
    return {'edges': dict(edge_count),'files': len(files), 'sections': len(sections), 'readme_context': sum(1 for f in files if f['context']),
            'licences': {r: metas[r]['license'] for r in pub}, 'entry': n_entry, 'reachable': n_reach,
            'duplicate_titles': dup, 'llms_chars': len(llms), 'shards': [n for g, l, ps in shards for n, z in ps],
            'largest_shard': max((z for g, l, ps in shards for n, z in ps), default=0), 'full': full_name,
            'domain_stage': dict(collections.Counter(f['dstage'] for f in files)),
            'commercial_user': dict(collections.Counter(u for f in files for u in f['users'])),
            'canonical_status': dict(canon_n)}


def word_page_of(n):
    c = n[:1].lower()
    if not c.isalpha():
        return 'symbols'
    c2 = n[1:2].lower()
    return c + (c2 if c2.isalpha() else '0')


def write_parquet(out, files, sections, section_meta, words, code_rows, stamp, topic_title):
    import duckdb
    import pyarrow as pa
    os.makedirs(os.path.join(out, 'data'), exist_ok=True)
    con = duckdb.connect()

    def put(name, table, order):
        con.register('t_' + name, table)
        con.execute("COPY (SELECT * FROM t_%s ORDER BY %s) TO '%s' (FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE 100000)"
                    % (name, order, os.path.join(out, 'data', name + '.parquet').replace("'", "''")))
    cols = list(zip(*code_rows))
    put('code', pa.table({'repo': cols[0], 'path': cols[1], 'line': cols[2], 'text': cols[3], 'section': cols[4],
                          'block': cols[5]}), 'section, block, line')
    fr = [(m['section'], bi, files[fi]['repo'], files[fi]['commit'], files[fi]['path'], files[fi]['blob'], a, b,
           files[fi]['topic'], files[fi]['cap']) for m in section_meta for bi, (fi, a, b) in enumerate(m['parts'], 1)]
    c = list(zip(*fr))
    put('files', pa.table({'section': c[0], 'block': c[1], 'repo': c[2], 'commit_sha': c[3], 'path': c[4], 'blob_sha': c[5],
                           'line_from': c[6], 'line_to': c[7], 'topic': c[8], 'capability': c[9]}), 'section, block')
    put('sections', pa.table({'section': [m['section'] for m in section_meta], 'topic': [m['topic'] for m in section_meta],
                              'lines': [m['lines'] for m in section_meta], 'repos': [m['repos'] for m in section_meta],
                              'summary': [m['summary'] for m in section_meta], 'cut': [stamp] * len(section_meta)}), 'section')
    w = list(zip(*words)) if words else [[]] * 7
    put('words', pa.table({'word': w[0], 'kind': w[1], 'repo': w[2], 'path': w[3], 'line': w[4], 'section': w[5],
                           'block': w[6]}), 'lower(word), repo, path, line')
    con.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--src', required=True, help='folder with one clone per public repository')
    ap.add_argument('--out', required=True)
    ap.add_argument('--base', default='https://code.globalgrid2050.com/explore-code/')
    ap.add_argument('--min', type=int, default=350)
    ap.add_argument('--max', type=int, default=700)
    ap.add_argument('--kuiper-tools', default='', help='kuiper-belt/tools, for the non-public digest check')
    ap.add_argument('--essays', default=os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'essays'),
                    help='Tier 1 human essays folder (default: essays/ in this repository)')
    ap.add_argument('--repos', default='', help='comma-separated repository names to build (small test builds); default all')
    ap.add_argument('--clean-manifest', default='', help='clean-manifest-v1 JSON (clean/CONTRACT.md section 6): set-aside '
                    'files leave the topic and repository lists and get a reason line; a "Set aside" page is added. '
                    'Missing or invalid: a warning, and the build runs as without it')
    ap.add_argument('--duckdb-dir', default='', help='folder holding DUCKDB_FILES to copy into %s for self-hosted search '
                    '(optional; otherwise ship.py or the workflow places them; search falls back to jsDelivr)' % DUCKDB_PATH)
    ap.add_argument('--version', action='version', version='explore build.py ' + GENERATOR_VERSION)
    a = ap.parse_args()
    build(a.src, a.out, a.base.rstrip('/') + '/', a.min, a.max, a.kuiper_tools, a.essays,
          repos=[r.strip() for r in a.repos.split(',') if r.strip()] or None,
          clean_manifest=a.clean_manifest or None, duckdb_dir=a.duckdb_dir or None)


if __name__ == '__main__':
    main()
