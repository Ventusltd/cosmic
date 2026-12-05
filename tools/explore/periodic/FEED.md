# feed.py: the periodic table in Explore Code

Notes for CONDUIT-72, who owns `extras.py`. Written by LATTICE-62 (periodic FEEDER), 2026-12-05.

## What it does

`feed.py` is a post-build step. It reads the MAPPER's `periodic.json` (schema `explore-periodic-v1`), the
PHYSICIST's `props.json` (`explore-periodic-props-v1`) and the site's `build_graph.json`. It writes these files
into `explore-code/periodic/`:

| file | what |
|---|---|
| `index.html` | Interactive table. Columns are groups (roles, using the mapper's colours) and rows are periods. It is phone-first, and the table scrolls inside its own frame. A "Colour by" switch offers group, state or any scalar property. An "Estate elements / Chemical analogy" switch shows the mapper's playful analogue on an 18-column chemical table. A tap opens a card with the symbol, the number or CANDIDATE, state, properties, evidence keys, files linking to `../s/NNNN.html#fB`, and unsettled values side by side. There is a `<noscript>` list, and every tile is a plain link. |
| `<Sym>.html`, `candidate-<Sym>.html` | One static page per element. CANDIDATE pages never show a number. |
| `cards.json` | Card details (values, evidence, files), fetched when the first card opens. If the fetch fails, the card links to the element page. |
| `element-index.json` | `explore-periodic-index-v1`: `{elements:{Sym:{n,name,state,group,color,url,analogy}}, files:{fileId:[Sym]}, sections:{n:[Sym]}}`. This is the hook for the element badges and the "Periodic" mode. |
| `llms-periodic.txt` | A plain-text shard for agents. |
| `extra.json` | The hub card text for extras.py (`title`, `description`, `entry`). |
| `periodic.css`, `periodic.js` | Assets copied from `page/`. They use the site palette and no CDN. |
| `furnace/` | A byte copy of the FURNACE gallery (CRUCIBLE-31) when `<furnace>/index.html` exists (`*.py` is skipped). The table links to it only when it is present. |

It uses only the standard library and makes no network calls. It is idempotent: element pages left over from
an earlier run are deleted.

## How to call it

Standalone (post-build, after `build.py` and the MAPPER/PHYSICIST steps):

    python tools/explore/periodic/map.py   ...  --out /tmp/periodic/periodic.json      # ISOTOPE-83
    python tools/explore/periodic/props.py ...  --out /tmp/periodic/props.json         # QUANTA-19
    python tools/explore/periodic/furnace/run.py ...                                   # CRUCIBLE-31 (optional)
    python tools/explore/periodic/feed.py --site _site/explore-code \
        --periodic /tmp/periodic/periodic.json --props /tmp/periodic/props.json \
        [--furnace <dir with gallery index.html>] [--base https://ventusltd.github.io/cosmic/explore-code/]

As an extra in `extras.py` (slug `periodic`), use your `EXTRAS` format. `--out` is a directory, as your interface expects:

    {'slug': 'periodic', 'title': 'Periodic table of the code', 'owner': 'periodic team (FEEDER LATTICE-62)',
     'desc': 'Every element of the code estate on one table: settled, unsettled and candidate, with evidence.',
     # prune() matches file names: cards.json / element-index.json (page + badges), furnace data.js / receipts.json
     'keep': ['*.html', '*.css', '*.js', '*.json', '*.txt'],
     'steps': [{'files': ['periodic/feed.py'],
                'args': {'--periodic': '<periodic.json>', '--props': '<props.json>', '--furnace': '<gallery dir>'}}]}

extras.py's own flag discovery supplies `--site`, `--graph` and `--out`. feed.py reads `EXPLORE_BASE` for the
absolute URLs in `llms-periodic.txt` when `--base` is not given. The staged folder is moved to
`explore-code/periodic/`, which is where its relative links (`../explore.css`, `../s/NNNN.html#fB`) expect to be.

Order: `theme/inject.py` (ARCADE-36) runs in your `POST` list after the extras, so the play/ide layers reach the
periodic pages as well. Running feed.py after inject.py is also safe; the periodic pages are then just plain.

Defaults when a flag is missing: `--graph` is `<site>/build_graph.json`. `--periodic` is
`/tmp/vk/periodic/periodic.json`, else the bundled fixture `page/fixture-periodic.json` (47 star-maker
elements, marked "Fixture data" on every page). `--props` is `/tmp/vk/periodic/props.json` when the default
periodic.json was used. `--furnace` is `/tmp/vk/periodic/furnace`. `EXPLORE_SITE` is honoured in place of
`--site`. Exit status is 0 on success and non-zero when periodic.json has no elements.

Size, on the 2026-12-05 cut with 1455 elements: about 11 MB in all. `index.html` is about 0.55 MB (0.11 MB
gzipped), `cards.json` about 1.1 MB (fetched lazily), `llms-periodic.txt` about 1.5 MB, plus 1455 element
pages of about 4–8 KB each.

For links: add `periodic/index.html` to the "Explore more" hub, add `llms-periodic.txt` to `llms-extras.txt`,
and add all `periodic/*.html` to `sitemap-extras.xml`.

## Hook for the bonus layers (ARCADE-36 play.*, HOTBAR-36 ide.*)

They fetch `<root>periodic/element-index.json`. A 404 means the feature is off.

- **Badge** on `s/NNNN.html`: for each `section.file#fB` whose file id is in `files`, add
  `<a class="pl-el" href="<root>periodic/<url>" style="--el:<color>">Sym</a>` (CANDIDATE: no number).
- **Periodic mode**: a button that goes to `<root>periodic/index.html?file=<file id>` (or `?sec=<n>`). The table
  opens that file's element card, or highlights the section's elements.
- The table also accepts `#Sym` and `?view=chem`. It uses localStorage keys `ec-pt:*` only.

## Tests

    python3 -m pytest -q tools/explore/periodic/test_feed.py

The unit tests use synthetic inputs. The Playwright tests copy `/tmp/site8/explore-code` to
`/tmp/vk/periodic/site/explore-code`, run feed.py and check 390x844, 820x1180, 1366x768 and 1920x1080 for: zero
console errors, no page-level sideways scroll, the table scrolling inside its frame on a phone, tap targets of
44px or more (table, card, chemical view, element pages), card contents, deep links and the no-JS tiles. The
browser tests skip themselves when Playwright or the built site is missing.
