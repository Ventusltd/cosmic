# See Through mode (PERISCOPE-64)

Adds the owner's See Through app as an extra mode in Explore Code. It reuses the live app by URL
(https://ventusltd.github.io/kuiper-belt/see-through/) and does not copy its 13 MB.

## Files

| file | what it does |
|---|---|
| `seethrough_index.py` | Post-build step. Writes `explore-code/seethrough/index.json` |
| `seethrough.js` | Adds the See Through buttons and the full-screen overlay. Loaded on `s/*.html` and `repos/*.html` |
| `seethrough.css` | The look, taken from See Through's `plain.css`: white on black, 1px white borders, square corners, the joystick ring |
| `test_seethrough.py` | `python -m unittest tools/explore/theme/test_seethrough.py` |

## Build

    python tools/explore/theme/seethrough_index.py --site _site/explore-code --src CLONES

The default `--base` is the live app. `--inject` is for test copies only. In the real build, `theme/inject.py`
(ARCADE-36) loads `seethrough.css` and `seethrough.js`.

## What counts as a match

- **Names.** Only names that See Through itself holds count. They come from
  `see-through/<newest>/grid-data.js`, in `window.KGGridData.substations.names` (OpenStreetMap, ODbL).
  There are 4,460 names, and 4,220 of them can be linked.
- **Match kinds.** `exact` is the name verbatim. `normalised` folds case and separators (`C-drax--thorpe-marsh--400`,
  `WEST BURTON`). `suffix` is the name's own words with the suffix written another way (`Norwich Main 400kV Substation`
  for `Norwich Main Substation`).
- **Guards.**
  - These names are never linked: placeholders (`____ 33 kV Substation`), names made only of generic words,
    ordinary English words, places elsewhere, companies (a stop list), and names that contain a belief word.
  - A name that is a single word, such as `Drax`, needs exact case and a grid word within 120 characters.
  - A match that is part of a longer proper name is dropped (`Berwick Bank`, `Thorpe Marsh Power Station`,
    `West Burton C`). So is lower-case prose (`blast furnaces`).
  - When matches overlap, the longest one wins.
- **Deep links.** `#sub=` opens the first of the first 200 names that contain the text, and prefers an exact one. Each
  linked name is checked against that rule. If a name would open somewhere else, it is dropped. One name was dropped:
  `Langley substation`. `twins` lists names that See Through holds more than once. The overlay says that the first
  one opens.
- **Evidence.** Each match records `[name, line, kind, evidence]`, taken from `<src>/<repo>/<path>` at the build commit.
  Line 0 means a `build_graph.json` field.

## Result on the 2026-12-05 cut

- **Files.** 57 files are linked, across 54 sections.
- **Substations.** 4,128 distinct substations are linked. Most of them come from 3 `globalgrid2050/kuiper-grid`
  cartridges that embed the substation table. Without those, 54 files name 37 substations.
- **Matches stored.** 280 matches are stored: 233 exact, 34 suffix and 13 normalised.
- **Repositories.** All 69 repositories map exactly to a `cosmos/repos.tsv` name for `#repo=`. Contains-matching is
  never used.

## Hooks (agreed through the outbox)

- **Mode button.** A `.pl-mode.st-mode` button goes in ARCADE-36's HUD slot `[data-pl-slot=modes]`. HOTBAR-36 also
  moves its modes into that slot. Without the slot, the button goes in `.ide-modes`. Without either, a fixed button
  (`.st-fab`) goes at the bottom right.
- **File button.** On section pages, there is one per matching file: in `.ide-head` (HOTBAR-36), or else a row under
  the file's `<h2>`.
- **What the buttons open.**
  - A file opens `#sub=<name>&view=3d`. With more than one name, a chooser comes first and shows each line.
  - A repo page opens `#repo=<name>&view=kuiper`.
- **Overlay.** The overlay is z-index 60. Its HUD shows the name and "mentioned in `repo/path:line`", with New tab and
  Close buttons. Esc also closes it. After 15 s without loading, it offers a new tab. On screens under 360 px it goes
  straight to a new tab.
- **Page.** Every added node carries `data-st`. The page text is unchanged (tested). Storage: none.
