# Drone View headless draw harness

Most Drone View tests ask what is drawn at a given height with given layers on, not how it looks. This folder answers
that in node, in seconds, with no browser and no slot. It loads `pilot.html`'s own scripts in the page's order
(`pilot.js`, `gridnav-core.js`, every `pilot-*.js`, by `inject.py`'s rule) into a stand-in page whose canvas records
every drawing call. The clock is fixed and only the test moves it, so a run repeats exactly. No dependency.

## Run

    node tools/explore/theme/headless/run.mjs                 # all six files: 10 s of processor time
    node tools/explore/theme/headless/test_stray_line.mjs     # one file, every check listed
    PILOT_THEME=/tmp/vk/build/wt/<ID>/tools/explore/theme node tools/explore/theme/headless/run.mjs   # another tree
    python3 -m pytest -q tools/explore/theme/headless/test_headless.py                                # the same, under pytest

A check of a feature the tree does not have yet reports `xfail` and the run stays green, as `test_highway_rules.py`
does: every rule whose feature is in the tree is still enforced. `--strict` makes xfail a failure: use it on the head
that claims to be complete, not on every merge. `--no-skip` fails a test that had to skip for want of data.
`node view_cost.mjs --lat 52.5 --lon -1.5 --agl 13000` prints, per voltage, what is mapped in view, what the line
layers asked the phone budget for, what they got, what was stroked and how much of that is on screen.

## Write a test

```js
import { openPage, gaData } from './pilot-headless.mjs';
import { suite, assert } from './check.mjs';
const t = suite('132 kV at 4 km');
const page = openPage({ storage: { 'p-grid-on': { 400: true, 275: true, 132: true, 66: false, subs: true } }, ga: gaData() });
page.until(() => PILOT.layer('grid')._api.state['132'].state === 'ready', { idle: 250 });   // the file is loaded
page.pose({ lat: 52.5, lon: -1.5, agl: 4000, pitch: -1.45 });    // straight down from 4 km
const shot = page.frames(3).shot();                              // the record of the last frame
t.ok('132 kV is stroked on screen', () => assert.ok(shot.onScreen({ colour: '#00cc00', layer: 'grid' }) > 0));
page.grid({ 132: false }); page.sleep(1200);                     // the modules re-read switches once a second
t.ok('and not when switched off', () => assert.equal(page.frames(3).shot().segments({ colour: '#00cc00', layer: 'grid' }), 0));
await t.done(page);                                              // fails on any page error or core warning
```

**Open.** `openPage({ ... })`: `width`, `height` (390 x 844), `dpr` (1), `reducedMotion` (true: flights are instant),
`url` (query and hash, e.g. `'?offline=1#at=51.5,-0.12'`), `storage` (localStorage; objects are JSON-encoded), `theme`.
Data: `ga` is a folder of GridAtlas release files (`gaData()` finds the local clone) or fixtures made with
`fixtures()`, `lineFeature()`, `subFeature()`; it is served through the `?ga=` override the browser suites use.
`mirror: '/home/claude/gridatlas'` answers the three GridAtlas hosts from the clone instead. `routes` adds your own.
Any other request fails, as an aborted request does in the browser suites. Nothing is fetched from the network.

**Time.** `frames(n)` runs n frames of 16.67 ms; `run(ms)` the same by time; `sleep(ms)` lets time pass with no frame
drawn (cheap); `until(fn, { idle })` and `wait(fn)` run frames until a condition holds or a promise settles.
`eval(fn, ...args)` runs a function in the page and returns a copy; `script(text)` runs script text.

**Camera and switches.** `pose({ lat, lon, agl, hdg, pitch, hold })` puts the camera over a point with the core's
own instant flight (pitch in radians: -1.45 is straight down, the core's limit; `hold` pins it every frame).
`grid({ 132: true })` is the GRID panel's row. `click(selector)`, `tap(x, y)`, `key('z')`, `type(selector, text)`
are a person's input. Anything else: `page.eval(() => PILOT...)`.

**Assert.** A `shot` holds every drawing call of one frame with its layer, colour, line width, segment count and
box. Filters: `{ layer, colour, hue: [colour, degrees], op, text }`. Name the layer: substation squares and beacons
share the voltage colours, so a colour alone also finds them.
`shot.segments(q)` line segments stroked; `shot.onScreen(q)` those that cross the screen; `shot.lineStrokes(q)`
strokes that draw a line (an open path, or a long thin filled ribbon; a ring or box round a pin is not one; a
gradient matches through its stops); `shot.strokes(q)`, `shot.fills(q)`,
`shot.texts(q)`, `shot.count(q)`, `shot.drew(layer)`, `shot.byLayer(q)`, `shot.byColour(q)`;
`shot.labelsDrawn` and `shot.duplicateLabels()` from the core's own label placer; `shot.cam`, `shot.view.lod`.
`page.requests(/grid_132kv/)` lists what the page asked for. Always end with `await t.done(page)`: it fails on
every page error and every `PILOT ...` warning of the core. A warning your own probe layer causes is named with
`page.allow(/^PILOT layer my-probe group: /, 'why')`, never one of the page's own.

## What it proves, and what stays in the browser

It proves which layer drew what, in which colour, with how many segments, where, at which height, with which
switches; which labels the placer kept; which files were asked for and when; the phone budget's caps and grants.

It cannot prove, and says so rather than guess:
- **Pixels and compositing.** Nothing is painted. Alpha, glow, blending and what covers what are not computed
  (`shot.ink()` is an estimate for comparing none with some). A hue window over real pixels also counts blends of
  other colours: that is a browser test. Blind spots of a count by colour (V4's review): a line drawn through
  `drawImage` (a sprite, a glow), with a pattern, or as a ribbon that bends. `shot.select({ op: 'drawImage' })`
  lists the image calls of a layer; it cannot say what colour they carry.
- **Layout and CSS.** No box has a size unless the test declares it (`page.rect(selector, [x, y, w, h])`); only
  `:root` custom properties are read from the style sheets. Tap targets, overlaps, contrast, fonts: browser.
  So labels are never pushed away by the controls here: assert on which labels are queued or drawn twice, not
  on exact boxes. Text width is 0.6 em a character for monospace, an estimate otherwise.
- **Real touch and gestures.** Events are sent to the element the test names; there is no hit-testing.
- **Timing.** Frames take no time, every answer arrives after 40 ms of page time, and a real network is slower
  and uneven. Frame rate, jank and the governor's reaction to a real device: browser. (`page.work(ms)` only
  pretends a frame cost, to exercise the governor's logic.) Every script runs before any answer here; in a browser
  an answer can arrive between two scripts, so the order of panels, and of layers with the same `order`, varies
  from load to load there (its own two runs differed). Do not assert that order, nor interface state keyed to
  elapsed time (status lines, the arrival pill).
- **Tiles, terrain, LiDAR, the UKPN archive, service workers.** Images fail unless told otherwise; there is no
  Worker, zip, Cache Storage or service worker. `page.stubs()` lists every stand-in stub a run leaned on.

## The ported tests

| file | browser twin | here | same scenario in Chromium | twin under pytest |
|---|---|---|---|---|
| `test_stray_line.mjs` | `test_pilot_lines3d.py::test_places_layer_obeys_grid_toggles_over_london`, T2's repro | 0.8 s | 2.9 + 2.0 s | 21 to 38 s its file; the repro 11 s |
| `test_wide_kinds.mjs` | pkg/B11 `test_pilot_wide_kinds.py` ink test | 3.0 s | 28.1 s | 33 to 36 s |
| `test_duplicate_label.mjs` | owner addendum 22 (no earlier test; `twins_browser.py` holds its twin) | 1.1 s | 4.6 s | none |
| `test_h13_voltages.mjs` | `test_highway_rules.py` H13 | 2.6 s | 25.9 s | 279 to 339 s its suite |
| `test_h17_grid_off.mjs` | `test_highway_rules.py` H17 | 1.2 s | 14.8 s | the same suite |

"Here" is processor time, which is the wall time on a free machine; on this two-core machine at a load average of
29 the same files took 4 to 16 s each. The Chromium column is the one run through the slot (2026-12-06 20:14Z,
81.5 s for the six scenarios, on the same loaded machine); it waited 37 minutes for the slot first. Pytest
seconds are from the slot's logs. "GRID off" is the coordinator's ruling (RELAY-1959): the grid's own layers make
no call and no layer strokes a line in a voltage's colour; a filled pin of a data layer is noted, not failed.
`test_selfcheck.mjs` checks the harness itself: its script order equals `inject.py`'s output (both forms of its
module list), and two runs give byte-identical records.

## Agreement with the browser

One list of scenarios (`twins.json`) and one set of in-page measurements (`twin_probes.js`) ran in Chromium 158
(`twins_browser.py`, through the slot only) and in node (`twins_headless.mjs`); `twins_compare.mjs` puts them side
by side, and `twins/` holds both results and the table (`compare.md`). Of 88 comparisons that must match, 88 match:
every call and segment count of the grid's layers by colour at each height, cameras, switches, the suites' own
probes' verdicts, labels queued, the wide layer's thin counts, page errors. With the browser's four control
rectangles and its font metric declared, the label placer drew the same labels at 72 of 72 poses. Twelve are told
apart, each with its reason: text width (0.602 em measured there, 0.6 assumed here); registration order and
time-keyed state (above); labels drawn when no rectangle is declared (53 of 72 poses the same); frames a loaded
browser dropped (86 of 90); effect layers that change with time (horizon, darkfx); and pixel counts, which only a
browser has (1,957 px "in the 66 kV hue" at 300 km with 66 kV off: no stroke or fill in that hue in either
engine, so blends or sprites, which a count by colour cannot tell apart).
The run corrected the recorder once: alpha now reads back as the 8-bit value a browser keeps (0.0985 gives 0.098).
