# Explore more: extras.py

`extras.py` runs after `build.py` and `visualise.py`. It adds the team's extra experiences to the built site
without changing the core generator:

    python tools/explore/extras.py --site _site/explore-code --graph _site/explore-code/build_graph.json \
        [--src clones] [--link-index] [--only lab,chess] [--skip lab] [--timeout 900] [--strict]

For each extra whose generator exists, it runs the generator(s) as subprocesses into
`explore-code/.extras-staging/<slug>/`. It moves the result to `explore-code/<slug>/` only if every step
succeeded and at least one HTML page came out. A missing generator is listed as **pending**. A failing,
timing-out or empty one is listed as **failed**: you get a warning line, plus `::warning::` on GitHub
Actions, and its partial output is deleted. The site is never broken, and the exit status is 0 unless
`--strict` is given.

Outputs (all inside `explore-code/`):

| file | what |
|---|---|
| `<slug>/...` | each integrated extra (`lab/`, `clarity/`, `kuiper/`, `identity/`, `chess/`) |
| `more.html` | "Explore more" hub: one card per available experience (picture, one line, link); mobile first, site palette |
| `sitemap-extras.xml` | more.html plus every page of every integrated extra; its `Sitemap:` line is appended to `robots-sitemaps.txt` |
| `llms-extras.txt` | plain-text routing list for agents: each experience's URL plus its JSON/TXT/CSV data files |
| `extras.json` | `explore-extras-v1`: what ran, with which arguments, status, reason, pages, seconds |

The hub also shows cards for the core Visualiser (`visual/index.html`) and Search (`search.html`) when those
pages exist. A failed or pending extra never gets a card.

## The extras and their interfaces (as found on 2026-12-05)

| slug | generator(s) | invocation used by extras.py | status |
|---|---|---|---|
| lab | `lab/run.py` | `--out <stage> --graph G`; `lab.html` copied to `index.html`; its `../site7/explore-code/` and `/lab-out/` paths are rewritten to relative ones | integrated |
| clarity | `translator/clarity.py` | `--graph G --out <stage>` | integrated |
| kuiper | `repokuiper/build.py` | `--graph G --out <stage> [--src clones]` (clones give blob ids) | integrated |
| chess | `chess/board.py`, `chess/tournament.py`, `chess/page.py` | board: `--graph G --lab <lab>/communities.json --out <stage>/board.json`; tournament: `--board <stage>/board.json --out <stage>/games.json`; page: `--board … --games … --graph G --out <stage>` | integrated |
| identity | `identity/genome.py` | `--graph G --out <stage> [--src clones --fingerprints clones/vedic-/fingerprints]`; only `identity-files.json` is kept (identity.json 42 MB, extract.jsonl, jobs.json, stage/ are scratch). Needs Node + acorn/acorn-walk in `/opt/npm-tools/node_modules` | **data only**: listed in llms-extras.txt; no hub card until it writes a page (expected: `index.html` in `--out`) |
| bigbang | `bigbang/page.py` or `bigbang/arena.py` | arena.py reads sources from a hard-coded folder, so it is held as **pending** until it takes `--src` (`require_flags`). Expected: `--graph G --src clones --out <dir>` writing `index.html` (crosstable + replays) and `games.json` | pending |

Site-wide post-processors (`POST`), run in place after the hub is written so they reach more.html and the
extras too; each must be idempotent; a failure is a warning:

| slug | generator | invocation | status |
|---|---|---|---|
| theme | `theme/inject.py` | `--site <explore-code>` (play layer on every page, IDE layer on s/*.html; see-through when it lands there) | integrated |

Statuses in `extras.json`: `ok` (card + sitemap + llms), `data` (llms data list only), `pending` (generator
missing or interface not ready), `failed` (skipped with a warning). With `--only`/`--skip`, earlier `ok`/`data`
results whose folders still exist are kept, so the hub does not lose cards on a partial run. An extra may
carry `keep` globs: everything else it wrote is deleted before publishing (no scratch, no absolute paths).

Generators are looked for in `tools/explore/<pkg>/`, then at the repository root, then in `tools/`.

### Expected interface for any extra (and for identity/genome.py)

    python tools/explore/<pkg>/<gen>.py --graph <explore-code>/build_graph.json --out <dir> [--src <clones>] [--site <explore-code>]

- `--out` is a **directory**. Write `index.html` there, plus any other pages and assets. Pages sit at
  `explore-code/<slug>/`, so link to the core site with `../s/NNNN.html#fB`, `../topics/<id>.html` and
  `../explore.css`. Use no absolute `/tmp` paths.
- Exit with a non-zero status on failure. Don't hang on network access: the build machine has no
  browser and limited network.
- Optional: `extra.json` (`{"title": "...", "description": "one line", "entry": "index.html"}`) overrides the
  hub card's text and link. `preview.svg` or `preview.png` (16:9) replaces the drawn card picture.
- Optional: JSON data with a `schema` field. It is listed in `llms-extras.txt` for agents.
- Identity specifically: `sudo npm install --prefix /opt/npm-tools acorn acorn-walk` on the runner (in workflow-step.yml).

How extras.py discovers flags: it reads the generator source for `add_argument(...)` and supplies the flags
it recognises: `--graph/--build-graph/--input`, `--site`, `--out/--output/--out-dir`, `--base`, `--src`,
`--communities` and `--visual`. Where a generator uses a flag differently (chess: `--out` is a file and
`--games` is a count), the extra's entry in `EXTRAS` carries explicit per-step `args` templates (`{out}`,
`{graph}`, `{site}`, `{src}`, `{lab}`, `{lab_communities}`; `None` omits a flag). If a generator has a
required flag that extras.py cannot supply, it is skipped and the warning names the flag. Every step
also gets `EXPLORE_SITE`, `EXPLORE_GRAPH`, `EXPLORE_BASE`, `EXTRA_OUT` and `EXTRA_SLUG` in its
environment, and runs with its staging folder as the working directory.

To add an extra: append an entry to `EXTRAS` in extras.py (slug, title, one-line plain-English `desc`,
`steps`), and optionally an SVG picture in `SVG`.

## Mass: "be like a photon without mass" (owner rule)

An installed extra refers to code and data by key (`repo@commit path:from-to blob`) or by link: the section
pages `../s/NNNN.html#fB` carry the code. It never copies code text or slices of `build_graph.json` again.
Views that need bulk data should load the existing `data/*.parquet` through the site's self-hosted DuckDB,
not ship their own copy. extras.py enforces this in three ways:

- `keep` globs drop scratch and duplicates: identity publishes only `identity-files.json`; chess publishes
  `index.html` (with its data inline) plus `data.json`, and does not republish board.json/games.json.
- `slim` hooks trim copied graph text while keeping each page whole. `slim_kuiper` cuts synopsis to the
  first sentence (at most 140 chars) and signatures to function names: 3.9 MB down to 3.3 MB.
  `slim_identity` drops the per-file `path` and `keys.commit`, which `keys.key` already holds. The owners
  have been asked to write these slim forms at source.
- `audit_mass` lists any JSON string longer than 2,000 chars or longer than 8 lines as `mass_findings` in
  `extras.json`, with a warning. Current extras: none.

## For the coordinator: linking more.html permanently

`--link-index` is a stop-gap. It adds `<a href="more.html">Explore more</a>` to the end of `index.html`'s
`<nav>` and a section to `llms.txt`, idempotently, and only when the hub has at least one card. The durable
fix, in files extras.py must not edit:

1. **build.py**, in the index page's `<nav>` (the line that writes
   `<a href="visual/index.html">Visualiser</a><a href="search.html">Search all code</a>…`): add
   `<a href="more.html">Explore more</a>` after Visualiser. Optionally add a card on the index:
   "Explore more: plain-English readings, per-repository Kuiper, code chess and lab views".
2. **agentdocs.py**, in `llms.txt` after the topic hubs: add
   `## Explore more` and `- Extra experiences: HTML <base>more.html · text <base>llms-extras.txt`.
3. **build.py / agentdocs.py**, in `robots-sitemaps.txt`: nothing is needed, because extras.py appends
   `sitemap-extras.xml` itself. If build.py ever writes a sitemap index, add `sitemap-extras.xml` to it.
4. Then drop `--link-index` from the workflow.

Workflow lines: see `/tmp/vk/10/workflow-step.yml`. In short: add `numpy` to `pip install`, add an
`npm install` of acorn for identity, and put the `extras.py` call right after the visualise.py block, with
`timeout 1800 … || echo ::warning::`. About 10 minutes are added to the build.

Tests: `python -m unittest tools/explore/test_extras.py` (16 tests). They use fake generators:
- missing, failing, empty, timing out and needing an unknown flag are all skipped;
- the hub lists only existing extras;
- data-only extras get no card and are pruned to `keep`;
- `require_flags` holds an extra as pending;
- post-processors run after the hub and tolerate failure;
- the sitemap, llms and robots files are written once, and `--link-index` is idempotent;
- per-step overrides work;
- Kuiper slimming keeps the record shape, and the mass audit flags code bodies;
- paths are made relative, including the lab's `../site7/explore-code/visual/graph.json`, which becomes `../visual/graph.json` and never `..../`.
