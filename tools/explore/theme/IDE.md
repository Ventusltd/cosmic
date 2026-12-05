# Explore Code IDE layer and Pilot (HOTBAR-36)

Progressive enhancement for the section pages `s/NNNN.html`, plus the Pilot page `pilot/index.html`.
With JavaScript off the pages are byte-for-byte what `build.py` wrote: `ide.css` only styles `body.ide`, which
only `ide.js` sets, and `ide.js` only adds elements (marked `data-ide`). It never edits page text, links or keys.

## Files

| File | What |
|---|---|
| `ide.css`, `ide.js` | the IDE layer, loaded on `s/*.html` by `inject.py` (ARCADE-36) |
| `pilot.html`, `pilot.css`, `pilot.js` | the Pilot page; `inject.py` copies them to `pilot/index.html`, `pilot/pilot.css`, `pilot/pilot.js` |
| `pilot.py` | builds `pilot-places.json` (copied to `pilot/places.json`) from `build_graph.json` and the clones |
| `test_ide.py` | static tests, plus Playwright tests when a Chromium build and the site copy exist |

## IDE layer

- **Wide (1200 px and up):** left file rail (files in the section with role colour and line count, section
  prev/next, topic, trail), centre code with a line-number gutter and a sticky bar showing the current file and
  its key, right facts panel (title, role, synopsis, Uses / Used by, key, Copy key, Copy lines, Show in map,
  Pilot, GitHub) and a minimap of every code line in the section coloured by role (click to jump).
  Panels widen at 1700 px.
- **Phone and tablet:** single column; each file shows a compact card, then its code (which scrolls inside
  itself), then the facts. Bottom bar: previous / next section, previous / next file and the command palette,
  all 44 px. No sideways page scroll.
- **Keys:** `j`/`k` file, `[`/`]` section, `u`/`U` Uses / Used by, `/` search the section's code (and hand off to
  the estate search), `v` visualiser, `c` copy key, `1`-`4` modes, `?` help, `Ctrl K` / `Cmd K` palette (files,
  modes, topics, sections). File jumps push `#fN`, so Back walks the trail; the last eight sections are kept in
  sessionStorage as the trail.
- **Modes:** Read; Map (the visualiser in a panel on wide screens, `visual/#file=ID`); Pilot (opens the Pilot
  page at this section); Clarity (folds files the page itself marks as not reached from any entry point or as
  duplicate candidates, so the unique, in-use code stands out; each fold can be opened).
  When ARCADE-36's cockpit HUD exists, the mode buttons go in its `[data-pl-slot=modes]` slot.
- **Data:** only the page itself. The key is read from the page's Evidence line
  (`<repo>@<commit> <path>:<first>-<last> <blob>`, the clean contract's format, for the lines shown).
  File ids for the visualiser come from `data-fid` if a later build adds it, else from `../visual/graph.json`
  (`n.sec` / `n.blk`), fetched only when Map or `v` is used. Topics come from `../index.html` when the palette opens.
- Storage keys are `ec-ide:*`. `prefers-reduced-motion` turns off smooth scrolling and animation.

## Pilot

- Places are coordinates written in the estate's code files (`pilot.py` rules: GB and Ireland bounds,
  `lat: … lon: …` statements or unambiguous bare pairs, merged within ~110 m). Each place card lists the
  files that name it with their keys, line and section link. No location is invented; a section with no
  coordinate says so and starts at the most-named place.
- Around each place: 132/275/400 kV lines and substations within 6 km from the GridAtlas atlas-v9 release in the
  estate (OpenStreetMap, ODbL). Pylons and conductors use the owner's `pylons-real.js` geometry (copied, with
  a provenance header); they rise on arrival and a pulse runs along each span.
- HUD: heading tape, heading, altitude (AGL, plus AMSL when terrain loads), speed, nearest asset, position,
  imagery state. Desktop: W/S, A/D, arrows, E/Q, drag, wheel, N/P. Touch: a virtual stick and 44 px hold buttons.
- Ground: Esri World Imagery and AWS Terrain Tiles, the sources and credits of the owner's simulator, listed in
  `/tmp/vk/bonusB/pilot/HOSTS.md`. Offline (or `?offline=1`) it draws a stylised grid and stops asking after
  a few failures.

Rebuild places: `python3 tools/explore/theme/pilot.py --graph <site>/build_graph.json` (about 3 minutes).
