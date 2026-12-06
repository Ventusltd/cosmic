# Drone View headless draw harness

Most Drone View tests ask what is drawn at a given height with given layers on, not how it looks. This folder answers
that in node, in seconds, with no browser and no slot. It loads `pilot.html`'s own scripts in the page's order
(`pilot.js`, `gridnav-core.js`, every `pilot-*.js`, by `inject.py`'s rule) into a stand-in page whose canvas records
every drawing call. The clock is fixed and only the test moves it, so a run repeats exactly. No dependency.

## Run

    node tools/explore/theme/headless/run.mjs                 # all six files, about 14 s
    node tools/explore/theme/headless/test_stray_line.mjs     # one file, every check listed
    PILOT_THEME=/tmp/vk/build/wt/<ID>/tools/explore/theme node tools/explore/theme/headless/run.mjs   # another tree
    python3 -m pytest -q tools/explore/theme/headless/test_headless.py                                # the same, under pytest

A check of a feature the tree does not have yet reports `xfail` and the run stays green, as `test_highway_rules.py`
does. `--strict` (or `HEADLESS_STRICT=1`) makes it a failure: use that at a release gate.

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
await t.done(page);                                              // fails on any page error or swallowed exception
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
`shot.segments(q)` line segments stroked; `shot.onScreen(q)` those that cross the screen; `shot.strokes(q)`,
`shot.fills(q)`, `shot.texts(q)`, `shot.count(q)`, `shot.drew(layer)`, `shot.byLayer(q)`, `shot.byColour(q)`;
`shot.labelsDrawn` and `shot.duplicateLabels()` from the core's own label placer; `shot.cam`, `shot.view.lod`.
`page.requests(/grid_132kv/)` lists what the page asked for. Always end with `await t.done(page)`.

## What it proves, and what stays in the browser

It proves which layer drew what, in which colour, with how many segments, where, at which height, with which
switches; which labels the placer kept; which files were asked for and when; the phone budget's caps and grants.

It cannot prove, and says so rather than guess:
- **Pixels and compositing.** Nothing is painted. Alpha, glow, blending and what covers what are not computed
  (`shot.ink()` is an estimate for comparing none with some). A hue window over real pixels also counts blends of
  other colours: that is a browser test.
- **Layout and CSS.** No box has a size unless the test declares it (`page.rect(selector, [x, y, w, h])`); only
  `:root` custom properties are read from the style sheets. Tap targets, overlaps, contrast, fonts: browser.
  So labels are never pushed away by the controls here: assert on which labels are queued or drawn twice, not
  on exact boxes. Text width is 0.6 em a character for monospace, an estimate otherwise.
- **Real touch and gestures.** Events are sent to the element the test names; there is no hit-testing.
- **Timing.** Frames take no time, every answer arrives after 40 ms of page time, and a real network is slower
  and uneven. Frame rate, jank, load order races and the governor's reaction to a real device: browser.
  (`page.work(ms)` only pretends a frame cost, to exercise the governor's logic.)
- **Tiles, terrain, LiDAR, the UKPN archive, service workers.** Images fail unless told otherwise; there is no
  Worker, zip, Cache Storage or service worker. `page.stubs()` lists every stand-in stub a run leaned on.

## The ported tests

| file | browser twin | here | twin |
|---|---|---|---|
| `test_stray_line.mjs` | `test_pilot_lines3d.py::test_places_layer_obeys_grid_toggles_over_london`, T2's repro | 1.0 s | 21 to 36 s for its file |
| `test_wide_kinds.mjs` | pkg/B11 `test_pilot_wide_kinds.py` ink test | 4.8 s | 33 to 36 s |
| `test_duplicate_label.mjs` | owner addendum 22 (no earlier test) | 1.7 s | see twins |
| `test_h13_voltages.mjs` | `test_highway_rules.py` H13 | 3.3 s | 279 to 339 s for its suite |
| `test_h17_grid_off.mjs` | `test_highway_rules.py` H17 | 1.8 s | the same suite |

Twin times are pytest seconds from the slot's logs; the wait for the slot (mean 11 minutes between 15:38 and
17:38Z) comes on top. `test_selfcheck.mjs` checks the harness itself, including that its script order equals
`inject.py`'s output and that two runs give byte-identical records.

Agreement with the browser is shown by one list of scenarios (`twins.json`) and one set of in-page measurements
(`twin_probes.js`), run in Chromium by `twins_browser.py` (through the slot only) and in node by
`twins_headless.mjs`; `twins_compare.mjs` puts the two side by side and `twins/` holds both results.
