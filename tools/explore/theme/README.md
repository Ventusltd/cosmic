# Explore Code page layer (theme/)

A progressive-enhancement layer for the built Explore Code pages, added after the build:

    python tools/explore/theme/inject.py --site <out>/explore-code        # add --no-ide to leave out theme/ide.* and the Pilot page

`inject.py` copies `play.css` and `play.js` to `<site>/theme/`. It writes `<site>/theme/play-index.json`, a compact digest of
`build_graph.json`, and adds one `<link>` and one deferred `<script>` (both tagged `data-ec-theme="play"`) just before
`</head>` on every page. Section pages (`s/*.html`) also get `ide.css`/`ide.js`, which bonus B (HOTBAR-36) owns. When
`theme/pilot.html` exists, the Pilot page files go to `<site>/pilot/`. Running it again gives byte-identical output. It
never touches the page body, text, ids or anchors, and it uses no external hosts and no CDN.

## What a reader gets (JS on)
Navigation and plain facts only. Since 6 December 2026 (owner addenda 38 to 40) there are no badges, streaks, visit
counts, scores, praise notes, daily picks or anything else built to bring a person back, and nothing is stored: entries an
earlier version left in localStorage under `ec-play:*` are removed on load. `test_no_reward_wording.py` holds the line.
- **Navigation bar**: a sticky bar in the Energy Transition Simulator's style (hairline edges, the pressed mode underlined). It holds the Explore Code home link, a mode slot for `ide.js`, Random file (key `r`) and, on section pages, Fly there. The arrow keys move between items.
- **Cards**: the index topic and core-engine lists become big tappable cards. Each topic card has a role-colour strip built from that topic's file roles.
- **Open the live tool**: a big button on section pages where a file has a `published` https URL, plus an "Open live" chip on each such file.
- **Fly there**: shown where a file's `data_contracts.crs` names a coordinate system. It links to `pilot/?file=<id>`.
- **About this build**: the `Cut …` build notes in the header fold into a `<details>`.

## Phone fixes (JS off too, from the reader reviews)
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
- `window.ExplorePlay` exposes `{root, rel, index(), hud, slot}`.
- A page can opt out of the HUD with `data-pl-nohud` on any element.

## Tests
`python -m pytest tools/explore/theme/test_theme.py` checks:
- injection is idempotent;
- page text and ids are unchanged;
- no external hosts are used;
- the digest values match the graph;
- the Pilot page hook works;
- the script keeps no progress and only removes old `ec-play:*` entries.

`python -m pytest tools/explore/theme/test_no_reward_wording.py` checks that no badge, streak, points, praise or
return-prompt wording appears in any theme script or built page (comments aside).

There is also an optional run against `/tmp/site8`.
