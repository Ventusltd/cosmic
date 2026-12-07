# Grid Highway navigate contract v1

Lane CONTRACT (GAUGEWAY-58), 2026-12-06. One API, two apps: **GridAtlas** (2D, MapLibre) and **Drone View / Pilot** (3D).
Both implement this file exactly, both vendor `gridnav-core.js` byte-for-byte, so a place, a node or a flight means the
same thing in either app and each can hand off to the other at the same spot.

Honesty label (both apps, visible wherever Highway is on): **"Illustrative network model from public data. Not live
telemetry, not a connection study."** "SCADA" here means SCADA-style navigation and readouts only. Unknown values are
shown as unknown, never as zero.

## 1. Files

| File | Role |
|---|---|
| `gridnav-core.js` | Pure, shared core (ES5, UMD: `window.GRIDNAV` in a page, `module.exports` in node). Target parsing, resolution order, node record normaliser, geodesy at R = 6378.137 km, flight profile, zoom/altitude mapping, URL encode/decode, hand-off links, `NavigateError`. No DOM, no network, no map library. |
| `test_gridnav_core.mjs` | `node test_gridnav_core.mjs [vendored copies...]`. Unit tests, plus a sha256 identity check of every vendored copy passed as an argument. |
| `CONTRACT.md` | This file. |

### Vendoring

- Drone View: `cosmic/tools/explore/theme/gridnav-core.js`, loaded before the Highway module.
- GridAtlas: `atlas/modules/gridnav-core.js` (development preview branch, DRAFT PR only; production, `atlas/current.json`
  and `STATE.md` untouched).
- Copy verbatim. Never edit a vendored copy; change the canonical file, bump `GRIDNAV.version`, re-run the test with
  both copies as arguments. Each app's own test asserts `GRIDNAV.version === '1.0.0'` (or whatever it pins).

## 2. API

```js
window.gridatlas = {
  version: '1',                         // contract major
  app: 'gridatlas' | 'pilot',
  navigate(target, opts) -> Promise<NodeRecord>,
  here() -> NodeRecord | null,          // last arrived node (or point under the camera), null before first fix
  step(dir, opts) -> Promise<NodeRecord>, // dir +1 / -1: next/previous connected node along the highway
  handoff(opts) -> string,              // URL of the OTHER app at the current place (section 6)
  on(name, fn), off(name, fn),          // events (section 5)
  core: GRIDNAV                         // the vendored core
};
```

Alias: the app namespace carries the same object. In Drone View `window.PILOT.gridatlas === window.gridatlas`; the brief's
"node.gridatlas.navigate" means `<appNamespace>.gridatlas.navigate`. In GridAtlas `window.gridatlas` is the namespace.
Neither app may overwrite an existing `window.gridatlas` from another script; extend it only if `version === '1'`.

### 2.1 `navigate(target, opts)`

`target`: see section 3. `opts` (all optional):

| opt | values | default | meaning |
|---|---|---|---|
| `speed` | `'hyper'` \| `'fast'` \| `'normal'` | `'fast'` | base 1.2 s / 2.5 s / 5 s; `GRIDNAV.flightDurationMs(distKm, speed, reducedMotion)` gives the duration, capped at 3x base |
| `via` | `'arc'` \| `'network'` | `'arc'` | arc: great-circle flight with altitude hump `GRIDNAV.arcPeakAltitudeM(distKm)` = 0.35 x distance, clamped 300 m .. 1000 km. network: hop node-to-node along `neighbours` (app's graph search); if no path is known it flies an arc and says so (`arrival.via = 'arc'`, `arrival.note = 'network path unknown'`) |
| `zoom` / `alt` | number | app picks a sensible arrival view for the node kind | arrival view; GridAtlas uses zoom 3..18, Drone View uses altitude metres; convert with `GRIDNAV.zoomToAltitudeM` / `altitudeToZoom` |
| `updateUrl` | boolean | `true` (Drone View: `false` until its reader, `PILOT.fuse`, ships) | `history.replaceState` with section 4 params on arrival (never `pushState` during flight) |
| `signal` | `AbortSignal` | none | aborting rejects with `ABORTED` |
| `source` | string | `'api'` | who asked (`'api'`, `'go'`, `'url'`, `'step'`, `'handoff'`); echoed in events |

Promise semantics:

1. Resolution runs first (`GRIDNAV.resolve(target, hooks)`); if it fails the Promise rejects with that `NavigateError`
   and **no** `navigate:start` is fired, the camera does not move.
2. Exactly one navigation is in flight per app. A new `navigate`/`step`, an aborted `signal`, or the user taking control
   (stick, drag, pinch, wheel, key) aborts the current one: it rejects with `ABORTED`, fires `navigate:abort`, and the
   camera stays where it is (no snap back, no snap forward).
3. On arrival the Promise resolves with a frozen copy of the node record (section 3.2) plus
   `arrival: { via, speed, distanceKm, durationMs, at: ISO8601, note? }`. `navigate:arrive` fires before resolution.
4. Under `prefers-reduced-motion: reduce` the duration is 0: the camera jumps, events still fire in order, Promise still
   resolves asynchronously (never synchronously).
5. Never throws synchronously; every failure is a rejection.
6. Target already under the camera (distance < 1 m): still resolves, `durationMs` may be 0, events still fire.

### 2.2 `step(dir, opts)`

Moves to the next (`+1`) or previous (`-1`) node along the highway from `here()`: the neighbour chosen is the one whose
bearing is closest to the current camera heading (`+1`) or its reverse (`-1`), ties broken by id. Uses `via: 'network'`.
Rejects `UNKNOWN_TARGET` if `here()` has `neighbours === null` (unknown) or `[]` (known to have none); the message must
say which.

Drone View refinement (B01, review R1 item 1; Drone View only until GridAtlas adopts it, so parity cases for step are
marked Drone View only): the candidates are the first substation on every mapped branch (`PILOT.graph.hops`), walking
through inferred junctions (`pt:` nodes are flown past, never arrived at), so the arrival record is always kind
`substation`. Drone View keeps a trail (`PILOT.hyperjump.trail()`, the last 32 substations you came from, cleared when you
fly off by hand): `step(-1)` goes back along it, `step(+1)` never picks the trail top, and when nothing else remains it
rejects `UNKNOWN_TARGET` "Mapped line ends here; onward connection unknown." without moving. One step emits one
`navigate:start` and one `navigate:arrive`, never `navigate:hop`. A failed graph rejects `UNAVAILABLE` "Network model
could not be loaded; tap to try again." (not "loading").

`route(target, {from})` (Drone View addition): resolves `{known:true, km, hops, kv, stops, coords}` along mapped lines
or `{known:false, why}`; it never moves the camera.

## 3. Targets

### 3.1 Resolution order (fixed; implemented once, in `GRIDNAV.resolve`)

First hit wins; nothing is guessed.

1. **Record object** with a node `id` and valid `lat`/`lon`: used as given (normalised).
2. **Node id**: `sub:` substation, `ukpn:` UKPN secondary, `line:` circuit/line, `repd:` REPD site, `pt:lat,lon` point.
   Pattern `^(sub|ukpn|line|repd|pt):[A-Za-z0-9._\-~,+]{1,160}$`. Looked up with the app's `byId` hook.
   An object `{id}` without coordinates is treated the same.
3. **Coordinate**: `{lat, lon}` (also `lng`, `latitude`/`longitude`), text `"51.5, -0.1"` / `"51.5 -0.1"`, or `pt:51.5,-0.1`.
4. **British National Grid easting, northing**: `"530000, 180000"` (six and six-or-seven digits).
5. **Full UK postcode**: `"SW1A 1AA"` via the app's `postcode` hook (postcodes.io).
6. **OS grid reference**: `"TQ 30 80"`, `"TQ3080"`, up to 10 digits; lands at the centre of the square; label says
   "OS grid via Helmert (about 3.5 m from OSTN15)".
7. **Outcode**: `"M1"`, `"TQ12"` via the `outcode` hook; if it fails and the text is also a grid square (`TQ12`) the
   grid square is used.
8. **Node name**: case-insensitive via `byName`; one exact match wins, else one partial match wins, else `AMBIGUOUS`
   with up to 10 `candidates`.

Free-text place geocoding (Nominatim) is **not** part of `navigate`; the GO sheet may offer it and then call
`navigate({lat, lon})`.

App hooks passed to `resolve` (each may return a value or a Promise):
`byId(id) -> record|null`, `byName(q) -> record[]`, `postcode(q) -> {lat,lon,name}|null`, `outcode(q) -> {lat,lon,name}|null`.
A hook that rejects means "could not look" (`UNAVAILABLE`), a hook that returns null means "looked, not there"
(`UNKNOWN_TARGET`). A missing `byId`/`byName` hook means the model is not loaded yet (`NOT_READY`).

### 3.2 Node record (`GRIDNAV.nodeRecord` normalises; key order fixed)

```js
{
  id: 'sub:iron-acton-400',      // namespaced id, stable across both apps (section 3.3)
  name: 'Iron Acton' | null,     // null = unknown
  kind: 'substation' | 'secondary' | 'line' | 'repd' | 'point',
  kv: 400 | null,                // highest voltage in kV; null = unknown. 0 or negative is coerced to null
  lat: 51.56, lon: -2.47,        // WGS84 degrees, required
  neighbours: ['sub:melksham-400'] | [] | null,  // connected node ids; null = unknown, [] = known to have none
  source: 'OpenStreetMap contributors (ODbL), via GridAtlas atlas-v9' | null  // provenance string for the readout (the data actually loaded)
}
```

Apps may attach extra fields (e.g. `capacity_mw`, `operator`) **after** these keys; consumers must ignore unknown keys.
Readouts render `null` as "unknown" (or a dash with an "unknown" title), never "0", "0 kV" or "none".

### 3.3 Id rules

- `sub:` + `GRIDNAV.slug(name)` + `-` + kv when the same site has several voltage levels, e.g. `sub:iron-acton-400`.
  Where the source dataset has its own site code use it instead (`sub:IRAC4`) and keep a name alias for `byName`.
- `ukpn:` + UKPN open-data secondary id; `repd:` + REPD Ref ID; `line:` + circuit/route id from the source.
- `pt:` + lat,lon to 5 decimals (about 1 m), from `GRIDNAV.pointId`.
- Both apps build ids from the same public sources; an id unknown to one app rejects `UNKNOWN_TARGET` there (never
  re-mapped to "nearest").

## 4. Shared URL params (`GRIDNAV.encodeParams` / `decodeParams`)

Reuses GridAtlas's existing deep-link names. All optional.

| param | example | meaning |
|---|---|---|
| `latitude`, `longitude` | `51.56`, `-2.47` | WGS84, 6 decimals |
| `zoom` | `12` | GridAtlas zoom, accepted 3..18 (GridAtlas's existing rule); out-of-range is recorded in `failures`, not clamped silently |
| `alt` | `900000` | Drone View camera altitude in metres (0 < alt <= 1 000 000). Written by Drone View alongside `zoom`; GridAtlas ignores it |
| `node` | `sub:iron-acton-400` | node to select/fly to on load (via `navigate(node, {source:'url'})`), falling back to lat/lon if unknown |
| `layers` | `all` or `400,275,132,66,subs,ukpn,repd` | grid layers on; Highway default is `all` |
| `mode` | `highway` | open in Grid Highway mode (dark, all grid layers, 3D in Drone View) |
| `source_app` | `gridatlas` / `pilot` | set by hand-off links; existing GridAtlas param name |

Zoom and altitude are tied by `GRIDNAV.zoomToAltitudeM(zoom, lat)` (512 px tiles, 60 deg vertical FOV, 844 px reference
viewport), so the same ground height is in view in both apps. Decoding never throws: bad values are dropped and listed
in `.failures`, which apps surface in their diagnostics, not as a user error. Empty strings are not zero.

## 5. Events

Emitted through `gridatlas.on(name, fn)` **and** as `window` `CustomEvent`s named `gridatlas:<name>` (detail identical).

| name | when | `detail` |
|---|---|---|
| `ready` | once, when `window.gridatlas.navigate` is usable | `{ app, version }` |
| `navigate:start` | after resolution succeeds, before the camera moves | `{ seq, target, record, from: {lat, lon, alt|zoom}, via, speed, distanceKm, durationMs, source }` |
| `navigate:arrive` | camera at the target, before the Promise resolves | `{ seq, record, arrival, source }` |
| `navigate:abort` | superseded, user took control, or `signal` aborted | `{ seq, record, reason: 'superseded' \| 'user' \| 'signal', at: {lat, lon}, source }` |

`seq` is a per-app counter; `start` is always followed by exactly one `arrive` or `abort` with the same `seq`.
Resolution failures emit no event (the Promise rejection is the signal).

## 6. Hand-off GridAtlas <-> Drone View ("fuse")

`GRIDNAV.handoffUrl(app, state, base?)` builds the link; `gridatlas.handoff()` calls it with the current state.

- GridAtlas -> Drone View: `https://code.globalgrid2050.com/explore-code/pilot/?latitude=..&longitude=..&zoom=..&node=..&layers=all&mode=highway&source_app=gridatlas`
- Drone View -> GridAtlas: `https://gridatlas.globalgrid2050.com/?latitude=..&longitude=..&zoom=..&alt=..&node=..&layers=..&mode=highway&source_app=pilot`

UI: one control each side, no new clutter. Drone View: in VIEW, "Open in GridAtlas (2D)". GridAtlas: in the Highway
preview control, "Open in Drone View (3D)". Both open in the same tab (`location.assign`), so Back returns. On load, each
app reads params with `decodeParams(location.search)`, applies `layers`/`mode`, then `navigate(node || {lat, lon},
{source:'handoff', speed:'hyper', updateUrl:true})`. Round trip A -> B -> A lands within 1 m and the same zoom/alt.
Local and test builds pass `base` (e.g. `http://localhost:8000/pilot.html`).
### 6.1 As built in the page (pilot-fuse.js: package 1 of the design S1, the hand-off part of WP22)

The owner ruled that GridAtlas is where a visitor travels and Drone View is the 3D look at one place, and that the way
across lives where the visitor already is. So the page's own controls differ from the paragraph above in three ways:
where they sit, how Drone View arrives, and what the zoom means. `gridatlas.handoff()` is unchanged.

- **Where.** Drone View: a row in GO, "Open this place in GridAtlas (2D map)", and a link beside Fly here on the place
  card, "Open in GridAtlas (2D map)". Nothing is on screen at rest. GridAtlas (preview generation 202612061920, draft pull
  request 174 in Ventusltd/gridatlas): "3D" in every map card's own bar (named "Open in Drone View (3D)"; a card with
  no bar gets one line of that name), and one item in its View menu. All are plain links in the same tab, so the browser's Back returns.
- **GridAtlas -> Drone View** is this section's link to the byte: `handoffUrl('pilot', { lat, lon, zoom, node })`, with the
  card's own point (or the map centre), the map's zoom, and `node=repd:<ref>` only when the map's own address names that
  reference and the card prints it. The page reads it at its start (`pilot.js` `handoffParam` and `startAt`, B04) and asks
  `PILOT.fuse.flyOpts()` for the camera. It does **not** fly: it opens in a hover (`instant`), heading 0 because the map
  is drawn north up, looking straight at the point, from the range at which the map's ground fills the screen,
  `range = metres per pixel at that zoom x 0.62 x the longer side of the screen`. A link in GridAtlas's own deep-link
  form (`repd_ref`, as Pipeline News writes its MAP links) lands the same way. `alt`, when a link carries it, wins over
  `zoom`. A REPD reference is read from `node=repd:<ref>`, or from `repd_ref` when the link names no other node (after
  a jump the page's own address keeps `repd_ref` beside a new place and a new node, and that is not a reference for
  the new place). When the terrain arrives after the landing, the page lands once more on the real ground unless
  the visitor has moved. A link naming a REPD site or a substation lands no farther off than 8 km by its zoom (a map
  left at zoom 9 would otherwise put the asset 100 km away). A link naming a substation with its voltage
  (`node=sub:<slug>-<kv>`) lands once more through `PILOT.flyTo` as the page comes up, with `source: 'handoff'`, its
  name, `id` and `kv` and no heading, so the arrival (`pilot-inspect.js`, N3) frames it by its voltage class; the first
  landing stands 2 km back so that the core, which stands off at most half the way, keeps that framing pose exactly.
- **Drone View -> GridAtlas** (`PILOT.handoff.gridatlasURL()`) is the form production GridAtlas reads today
  (gridatlas@98b5004c `atlas/modules/202611222130-sld-without-layout.js:6694-6731`), with this section's `source_app`:
  `https://gridatlas.globalgrid2050.com/?latitude=..&longitude=..&zoom=..&repd_ref=..&source_app=pilot`, or, with no
  reference, `..&zoom=..&project=Place%20from%20Drone%20View&source_app=pilot`. Latitude and longitude to 5 decimals: the
  ground at the crosshair, or the card's own coordinates. `repd_ref` goes back out only when it came in on the link and
  the visitor is still looking at that place. `project` is one fixed card label, never anything typed. No `layers` or
  `mode`. The arrival's "Map" (N3) uses the same builder, `PILOT.fuse.gridatlasURL({ lat, lon, alt, node })`: it adds
  `alt` (the eye distance) and a non-REPD `node`, sends a REPD node as `repd_ref`, and names the card by the
  substation's name from the data (never a typed one). An unknown value is left out, never written as zero.
- **What the zoom means.** GridAtlas frames a link's zoom for a 393 px wide screen (`:6730-6731`): the map opens at
  `zoom + log2(max(width, 320) / 393)`. So the zoom Drone View writes names a width of ground:
  `zoom = log2(393 x 2 x pi x 6378137 x cos(latitude) / (512 x ground across the screen))`, and the ground across the
  screen is `range x width / (0.62 x the longer side)`, the page's real lens (`pilot.js` `resize()`). On a 390 x 844
  phone that lens is 77.8 degrees top to bottom. `GRIDNAV.zoomToAltitudeM` in section 4 assumes 60 degrees on an 844 px
  screen, which is 0.48 of a zoom level closer than the page shows; `gridnav-core.js` is frozen, so that is noted here
  and not changed there.
- **`PILOT.fuse`** = `{ flyOpts, link, gridatlasURL }` exists only on a core that reads this section's address at its start (the core
  that has `PILOT.pose`). `pilot-hyperjump.js` takes its existence as "the reader exists" and from then on writes the
  address after every jump (`updateUrl`), so the two land together or not at all. `PILOT.handoff` is the module's own
  surface: `gridatlasURL`, `zoomFor`, `rangeForZoom`, `lookFrom`, `aim`, `link`, `landed`, `NUMBERS`.
- **Back.** The module adds no history entry and no unload listener. Straight after a landing one press of Back is the
  map again. After the visitor has opened a sheet or flown away, Back first closes it or flies back (`pilot-back.js`),
  as everywhere else in the page.
- **Measured** (`test_pilot_fuse.py`, no browser; the real core on the headless harness): a link for REPD 6502 lands with
  the site on the crosshair of a 390 x 844 screen, at rest, with no flight; a link for Thorpe Marsh 400 kV from a map at
  zoom 9 lands framed by N3's arrival (506 m back, 316 m up), the substation on the crosshair. A round trip returns the place within 1 m and
  the zoom within 0.02 on the same screen, from zoom 5 to 18 for a bare place (to about 12 for a named asset). Limits: GridAtlas takes zoom 3 to 18; a screen narrower
  than 393 px comes back from zoom 18 up to `log2(393 / width)` wider; above 100 km Drone View widens its lens by up to
  28 percent, so the map shows that much less across. Both apps draw an illustrative model from public data; neither is
  live.


## 7. Errors ("unknown, never zero")

All rejections are `NavigateError` (`name === 'NavigateError'`, `.code`, `.message`, `.target`, sometimes `.candidates`).

| code | meaning | user wording (GO sheet) |
|---|---|---|
| `BAD_TARGET` | malformed input (empty, wrong type, bad grid ref) | "Not a place or node I can read." |
| `OUT_OF_RANGE` | lat/lon or easting/northing outside valid range | "That position is outside the map." |
| `UNKNOWN_TARGET` | looked, not found in the loaded model / postcode not found / no neighbours for `step` | "Not found in this network model." |
| `AMBIGUOUS` | several name matches; `.candidates` (<= 10 records) | list the candidates to pick from |
| `UNAVAILABLE` | a lookup could not run (offline, provider error) | "Postcode lookup is unavailable right now (unknown, not absent)." |
| `NOT_READY` | network model not loaded yet | "Network still loading." |
| `ABORTED` | superseded, user control or signal | silent (no toast) |

Rules: an unavailable lookup is never reported as "not found"; a failed count or voltage is `null`/"unknown", never 0;
`neighbours: null` (unknown) is never shown as "no connections". Errors never move the camera.

## 8. Geodesy and flight numbers (single source: `gridnav-core.js`)

- Sphere R = **6378.137 km** (Ventusltd/grid-distance-maths). Never mix in 6371.0088. The test fails if `6371` appears in code.
- `haversineKm`, `bearingDeg`, `interpolate` (great circle, fraction f), `destination`.
- Flight: `flightDurationMs`, `arcPeakAltitudeM`, `arcAltitudeM(f, start, peak, end)`, `easeInOut`. GridAtlas maps the
  arc altitude to zoom via `altitudeToZoom` (MapLibre `flyTo` with explicit duration/curve is acceptable as long as
  duration and end view match).
- Altitude ceiling 1000 km (`ALT_MAX_M`): whole GB transmission network in view; level of detail is the app's concern.
- OS grid: `bngToWgs84`, `wgs84ToBng`, `parseGridRef`, `gridRef`, `refOf` (Helmert, about 3.5 m from OSTN15; copied from
  Drone View `pilot-goto.js`, Apache-2.0 by Ventus Ltd grant; provenance in the file header).

## 9. Conformance checklist (each app's own test)

1. `typeof window.gridatlas.navigate === 'function'`; Drone View: `PILOT.gridatlas === window.gridatlas`.
2. `GRIDNAV.version` pinned; vendored file sha256 equals canonical.
3. `navigate('sub:<known>')` resolves with a record whose keys start `id,name,kind,kv,lat,lon,neighbours,source` and fires
   start then arrive with the same `seq`.
4. `navigate('sub:does-not-exist')` rejects `UNKNOWN_TARGET`, camera unchanged, no start event.
5. Two quick navigates: first rejects `ABORTED` + abort event `reason:'superseded'`; second resolves.
6. `navigate({lat:51.5, lon:-0.1})`, `'TQ 30 80'`, `'530000, 180000'` resolve to `kind:'point'` records.
7. Postcode with the provider offline rejects `UNAVAILABLE`, not `UNKNOWN_TARGET`.
8. Reduced motion: `arrival.durationMs === 0`, Promise still async.
9. `handoff()` URL decodes (`decodeParams`) to the current lat/lon/node with `failures: []`; loading it in the other app
   arrives at the same node.
10. Readouts: a node with `kv: null` shows "unknown", never "0 kV"; the honesty label is visible while Highway is on.
