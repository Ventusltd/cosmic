# Story mode: show.py

Short guided stories about the most promising experiments, written for a newcomer to infrastructure on a phone.
One shared player page; each story is a small JSON file of cards. Each card has one picture, one or two plain
sentences, its evidence keys and one "go deeper" link into the real page.

    python tools/explore/presentations/show.py --site _site/explore-code [--out _site/explore-code/show] \
        [--clean M] [--clarity J] [--lab DIR] [--periodic J] [--furnace J] [--laws J] [--seethrough J] [--pilot J] \
        [--about DIR] [--only engines,clean] [--strict]

Run it after extras.py, theme injection and periodic/feed.py, so that the "go deeper" pages exist when it checks
for them. extras.py runs it as the `show` extra, with `--site {site} --graph {graph} --out {out}`.

## Stories (`stories/<id>.json`, schema `explore-show-story-v1`)

| id | input (flag, else looked for in --site) | go deeper |
|---|---|---|
| engines | build_graph.json: core repos, roles, journeys; `--about` ABOUT.md drafts (optional) | repos/*.html, journeys/*.html |
| communities | `--lab` or `lab/`: communities.json (+ .metrics.json, keys.json) | visual `#colour=community&file=`, lab, chess |
| clean | `--clean` or `clean/manifest.json`; `--clarity` or `clarity/clarity.json` | set-aside.html, clarity/ |
| periodic | `--periodic` or `periodic/periodic.json`; `--furnace` or `periodic/furnace/receipts.json` | periodic/<symbol>.html, furnace gallery |
| laws | `--laws` or `laws/laws.json` (estate-laws-v1) | laws demo, visual `#colour=laws` |
| seethrough | `--seethrough` or `seethrough/index.json`; `--pilot` or `pilot/places.json` | section page, pilot/?file= |

If an input is missing or unreadable, that story is skipped with a warning (`::warning::` on Actions). The exit
status is 0 if at least one story is written, or 1 with `--strict` when any story is skipped. A missing build
graph exits 1.

## Rules

- No mass: cards hold counts, labels and keys (`repo@commit path`, `schema field @ cut`), never code text. A key
  links to its section page, found by repo and path, so keys from an older cut still resolve. Bulk data stays in
  the pages it links to, which read the site's own JSON, parquet and DuckDB files.
- Every number is read from an input at build time. The sentences are templates filled from those numbers.
- A "go deeper" link points only at a page that exists in `--site`. Otherwise it uses the next candidate, and in
  the end the site home.
- Player: no CDN, site palette, 44 px taps, no sideways scroll. Swipe, arrow keys, Home/End and Escape all work.
  It honours `prefers-reduced-motion`. A `<noscript>` block shows every card as plain text with its evidence.
- Outputs: `index.html`, `show.css`, `show.js`, `stories.json` (`explore-show-index-v1`), `stories/*.json`, and
  `extra.json` for the hub card.

Tests: `python3 -m pytest -q tools/explore/presentations/test_show.py`. Unit tests use a fixture site. The
Playwright checks run at 390x844, 820x1180, 1366x768 and 1920x1080. Set `SHOW_SITE=<explore-code>` to run them
on a real build, or `SHOW_NO_BROWSER=1` to skip them.
