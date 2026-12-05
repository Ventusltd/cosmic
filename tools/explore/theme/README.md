# Explore Code play layer (theme/)

A progressive-enhancement game layer for the built Explore Code pages, added after the build:

    python tools/explore/theme/inject.py --site <out>/explore-code        # add --no-ide to leave out theme/ide.* and the Pilot page

`inject.py` copies `play.css` and `play.js` to `<site>/theme/`. It writes `<site>/theme/play-index.json`, a compact digest of
`build_graph.json`, and adds one `<link>` and one deferred `<script>` (both tagged `data-ec-theme="play"`) just before
`</head>` on every page. Section pages (`s/*.html`) also get `ide.css`/`ide.js`, which bonus B (HOTBAR-36) owns. When
`theme/pilot.html` exists, the Pilot page files go to `<site>/pilot/`. Running it again gives byte-identical output. It
never touches the page body, text, ids or anchors, and it uses no external hosts and no CDN.

## What the player gets (JS on)
- **Cockpit HUD**: a sticky bar in the Energy Transition Simulator's style (`mod/menu-style.js` and `menu-bar.js` tokens: hairline edges, one dropdown panel at a time, the pressed title underlined, a tabular readout). It holds a mode slot for `ide.js`, Today, Hunt (with a found counter), Badges (with a count), Random (key `r`), Fly there and a pages/streak readout. Esc closes a panel, and the arrow keys move between items.
- **Code of the day**: one file per UTC date, the same for everyone (FNV-1a hash of the date over `files`).
- **Pattern hunt**: "find all N files that share pattern X", using patterns with 3 to 8 files across 2 or more sections in `build_graph.json`. A file counts as found when you scroll to it on its section page. A clue and a new hunt are on offer.
- **Badges and streak**: 13 badges, all earned from actions in this browser. They are stored in localStorage under `ec-play:*`, with every access inside try/catch. Sound is off by default.
- **Cards**: the index topic and core-engine lists become big tappable cards. Each topic card has a role-colour strip built from that topic's file roles.
- **Open the live tool**: a big button on section pages where a file has a `published` https URL, plus an "Open live" chip on each such file.
- **Fly there**: shown where a file's `data_contracts.crs` names a coordinate system. It links to `pilot/?file=<id>`.
- **About this build**: the `Cut …` build notes in the header fold into a `<details>`.

## Phone fixes (JS off too, from the player reviews)
- `dl.v` drops to one column below 600px.
- The page never scrolls sideways: tables and code blocks scroll inside themselves, and long text wraps.
- Nav, buttons, inputs, summaries, crumbs and the first link of each list item are at least 44px tall.
- Inputs use 16px text so iOS does not zoom in.
- Focus rings are visible.
- `prefers-reduced-motion` is respected.
- The rules are written inside `:where(body:not(:has(> main#stage)))` so the visualiser app is left alone.

## Contract with ide.js
- `#pl-hud .pl-modes[data-pl-slot=modes]` holds the mode buttons.
- When the HUD is ready, `<html data-pl-hud="ready">` is set and the event `pl:hud-ready` fires with `{slot, hud}`.
- `window.ExplorePlay` exposes `{root, rel, index(), hud, slot, toast, award}`.
- A page can opt out of the HUD with `data-pl-nohud` on any element.

## Tests
`python -m pytest tools/explore/theme/test_theme.py` checks:
- injection is idempotent;
- page text and ids are unchanged;
- no external hosts are used;
- the digest values match the graph;
- the Pilot page hook works;
- storage access is wrapped and sound is off.

There is also an optional run against `/tmp/site8`.
