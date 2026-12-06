# `gridatlas.navigate`: developer guide

**Contract v1 · shared core `gridnav-core.js` v1.0.0.** This guide explains `CONTRACT.md` (the Grid Highway navigate contract v1) for developers who build on the API. Where the two disagree, `CONTRACT.md` wins. Please report the mismatch.

One call moves the view to any point on the grid. It works the same way in both apps:

| App | View | Address | Namespace |
|---|---|---|---|
| **GridAtlas** | 2D map (MapLibre) | development preview only (DRAFT PR) until the owner merges it | `window.gridatlas` |
| **Drone View** (Pilot) | 3D flight view, Grid Highway mode | `https://code.globalgrid2050.com/explore-code/pilot/` | `window.gridatlas`, which is the same object as `window.PILOT.gridatlas` |

Both apps carry identical copies of `gridnav-core.js`, exposed as `window.GRIDNAV` and `gridatlas.core`. This shared core does the target parsing, resolution order, record normalising, geodesy, flight timing, zoom/altitude mapping and URL encoding. As a result, a place, a node or a flight means the same thing in either app, and each app can hand off to the other at the same spot.

> **What this is, and is not.** Wherever Highway is on, both apps show the label **"Illustrative network model from public data. Not live telemetry, not a connection study."** "SCADA" here means *SCADA-style* navigation and readouts only. The API returns no operating state: no load, flow, switch position, outage or availability. Values that the public data does not give are `null` and are shown as "unknown", **never as zero**. See [Honesty rules](#11-honesty-rules-for-anything-built-on-this-api).

---

## 1. Quick start

```js
// Works in either app. Wait for the API, then fly.
function withGridAtlas(fn) {
  if (window.gridatlas && window.gridatlas.version === '1') return fn(window.gridatlas);
  window.addEventListener('gridatlas:ready', () => fn(window.gridatlas), { once: true });
}

withGridAtlas(async (ga) => {
  try {
    const rec = await ga.navigate('Iron Acton', { speed: 'fast' });
    console.log(rec.id, rec.kind, rec.kv ?? 'unknown', 'kV', rec.arrival.distanceKm.toFixed(1), 'km');
  } catch (e) {
    if (e.code !== 'ABORTED') console.warn(e.code, e.message);
  }
});
```

This guide recommends `gridatlas:ready` as the readiness signal. If a build does not send it yet, poll until `window.gridatlas` exists. Never create `window.gridatlas` yourself.

---

## 2. The `window.gridatlas` object

```js
window.gridatlas = {
  version: '1',                            // contract major version
  app: 'gridatlas' | 'pilot',              // which app you are in
  navigate(target, opts) -> Promise<Record>,
  step(dir, opts) -> Promise<Record>,      // dir +1 / -1: next / previous connected node along the highway
  here() -> Record | null,                 // last arrived node (or the point under the camera); null before the first fix
  handoff(opts) -> string,                 // URL of the OTHER app at the current place
  on(name, fn), off(name, fn),             // events (section 7)
  core: GRIDNAV                            // the vendored shared core
};
```

- In Drone View, `PILOT.gridatlas === window.gridatlas`. The brief's "`node.gridatlas.navigate`" means `<appNamespace>.gridatlas.navigate`.
- An app never overwrites a `window.gridatlas` that another script created. It may extend one only if `version === '1'`.

---

## 3. `navigate(target, opts)`

```ts
gridatlas.navigate(target: Target, opts?: Options): Promise<Record & { arrival: Arrival }>
```

### 3.1 Options

| opt | values | default | meaning |
|---|---|---|---|
| `speed` | `'hyper'` \| `'fast'` \| `'normal'` | `'fast'` | Base flight time is 1.2 s, 2.5 s or 5 s. It grows with distance, up to 3x base (`GRIDNAV.flightDurationMs(distKm, speed, reducedMotion)`). |
| `via` | `'arc'` \| `'network'` | `'arc'` | `arc`: a great-circle flight. It climbs to a peak of 0.35 x the ground distance, kept between 300 m and 1000 km (`GRIDNAV.arcPeakAltitudeM`). `network`: hops node to node along `neighbours`. |
| `zoom` | number, 3 to 18 | set by node kind | GridAtlas zoom on arrival. Drone View converts it to altitude. |
| `alt` | metres, above 0 and up to 1 000 000 | set by node kind | Drone View altitude on arrival. GridAtlas converts it to zoom. |
| `updateUrl` | boolean | `true` (Drone View: `false` until it can read the link back on load) | On arrival, writes the section 8 params with `history.replaceState`. Nothing is pushed to history during the flight. |
| `signal` | `AbortSignal` | none | Aborting the signal rejects the call with `ABORTED`. |
| `source` | `'api'` \| `'go'` \| `'url'` \| `'step'` \| `'handoff'` | `'api'` | Who asked. Passed through in events. |

**`via: 'network'` and honesty.** If the model knows no connected path, the app flies an arc instead and reports it: `arrival.via` is `'arc'` and `arrival.note` is `'network path unknown'`. A path in the model only follows public line drawings. It does **not** show power flow, switching, capacity or whether a connection is possible.

### 3.2 Promise semantics

1. **Resolution comes first.** `GRIDNAV.resolve` runs before anything moves. If it fails, the Promise rejects, **no** event fires, and the camera does not move.
2. **One flight at a time.** A new `navigate` or `step`, an aborted `signal`, or the user taking control (stick, drag, pinch, wheel or key) cancels the current flight. Its Promise rejects with `ABORTED` and `navigate:abort` fires. The camera stays where it is, with no snap back and no snap forward.
3. **Arrival.** `navigate:arrive` fires. Then the Promise resolves with a frozen record plus `arrival`:
   ```ts
   interface Arrival { via: 'arc' | 'network'; speed: string; distanceKm: number; durationMs: number; at: string /* ISO 8601 */; note?: string }
   ```
4. **Reduced motion.** Under `prefers-reduced-motion: reduce`, `durationMs` is `0` and the camera jumps straight there. Events still fire in order, and the Promise still resolves asynchronously.
5. **No synchronous throws.** Every failure arrives as a rejection.
6. **Already there.** If the target is less than 1 m away, the call still resolves and the events still fire. `durationMs` may be `0`.

---

## 4. Targets

### 4.1 Resolution order

The order is fixed and implemented once, in `GRIDNAV.resolve`. The first match wins. Nothing is guessed.

| # | Form | Examples | Result |
|---|---|---|---|
| 1 | **Record object** with a node `id` and valid `lat`/`lon` | a value returned by an earlier call | used as given (normalised) |
| 2 | **Node id** | `'sub:iron-acton-400'`, `'ukpn:123456'`, `'line:…'`, `'repd:1234'`, `{ id: 'repd:1234' }` | looked up in the app's network model |
| 3 | **Coordinate** | `{ lat: 51.56, lon: -2.47 }` (also `lng`, `latitude`/`longitude`), `'51.56, -2.47'`, `'51.56 -2.47'`, `'pt:51.56,-2.47'` | `kind: 'point'` |
| 4 | **British National Grid easting, northing** | `'530000, 180000'` | `kind: 'point'` |
| 5 | **Full UK postcode** | `'SW1A 1AA'` | `kind: 'point'` at the postcode centroid (postcodes.io, location only) |
| 6 | **OS grid reference** | `'TQ 30 80'`, `'TQ3080'`, up to 10 digits | `kind: 'point'` at the centre of the square |
| 7 | **Postcode outcode** | `'M1'`, `'TQ12'` | the outcode centroid. If that lookup fails and the text is also a grid square (`TQ12`), the grid square is used. |
| 8 | **Node name** | `'Iron Acton'`, `'iron'` | case-insensitive: one exact match wins, otherwise one partial match wins, otherwise `AMBIGUOUS` with up to 10 `candidates` |

The node id pattern is `^(sub|ukpn|line|repd|pt):[A-Za-z0-9._\-~,+]{1,160}$`.

**Grid references are approximate.** The conversion uses a Helmert transform, which is about 3.5 m from OSTN15. Say so wherever a grid reference is shown, for example "OS grid via Helmert (about 3.5 m from OSTN15)".

**Free-text place search is not part of `navigate`.** The GO sheet may offer Nominatim place search and then call `navigate({lat, lon})`.

### 4.2 Id rules

| Prefix | Built from |
|---|---|
| `sub:` | `GRIDNAV.slug(name)`, plus `-<kv>` when one site has several voltages, for example `sub:iron-acton-400`. If the source has its own site code, that code is used and the name is kept as an alias. |
| `ukpn:` | the UKPN open-data secondary substation id |
| `repd:` | the REPD Ref ID |
| `line:` | the circuit or route id from the source |
| `pt:` | `lat,lon` to 5 decimals (about 1 m), from `GRIDNAV.pointId` |

If an app does not know an id, it rejects with `UNKNOWN_TARGET`. It never substitutes the nearest node.

---

## 5. The record

`GRIDNAV.nodeRecord` normalises every record. The key order is fixed:

```js
{
  id: 'sub:iron-acton-400',                 // namespaced, stable across both apps
  name: 'Iron Acton' | null,                // null = unknown
  kind: 'substation' | 'secondary' | 'line' | 'repd' | 'point',
  kv: 400 | null,                           // highest voltage, kV; null = unknown (0 or negative becomes null)
  lat: 51.56, lon: -2.47,                   // WGS84 degrees
  neighbours: ['sub:melksham-400'] | [] | null,  // connected ids; null = unknown, [] = known to have none
  source: 'OpenStreetMap contributors (ODbL), via GridAtlas atlas-v9' | null   // provenance for the readout
}
```

- Apps may add fields **after** these keys, such as `capacity_mw` or `operator`. Consumers must ignore keys they do not know.
- **Unknown is never zero.** Show `kv: null` as "unknown", never "0 kV" or "none". Show `neighbours: null` as "connections unknown", never "no connections". Only `[]` means none.
- Show `source` in readouts. Say where a record came from, not just "the grid".

---

## 6. `step(dir, opts)`: next or previous along the highway

```js
await gridatlas.step(+1);   // next connected node, closest to the camera heading
await gridatlas.step(-1);   // previous: closest to the reverse heading
```

- `step` picks the neighbour of `here()` whose bearing is closest to the camera heading (`+1`) or its reverse (`-1`). Ties are broken by id. It always uses `via: 'network'`.
- It rejects with `UNKNOWN_TARGET` if `here().neighbours` is `null` (connections unknown) or `[]` (known to have none). The message says which of the two it is.

---

## 7. Events

Subscribe with `gridatlas.on(name, fn)`, **or** listen for the `window` `CustomEvent` named `gridatlas:<name>`. The `detail` is the same in both.

| name | when | `detail` |
|---|---|---|
| `navigate:start` | after resolution succeeds, before the camera moves | `{ seq, target, record, from: {lat, lon, alt \| zoom}, via, speed, distanceKm, durationMs, source }` |
| `navigate:arrive` | the camera is at the target, before the Promise resolves | `{ seq, record, arrival, source }` |
| `navigate:abort` | the flight was superseded, the user took control, or `signal` aborted | `{ seq, record, reason: 'superseded' \| 'user' \| 'signal', at: {lat, lon}, source }` |

- `seq` is a counter that each app keeps. Every `start` is followed by exactly one `arrive` or `abort` with the same `seq`.
- A failed resolution emits **no** event. The rejection is the only signal.
- In Drone View, the core bus `PILOT.on('depart' | 'arrive')` still fires for every flight, including flights not started by `navigate`. For code that must work in both apps, use the `gridatlas` events.

```js
const off = gridatlas.on('navigate:arrive', ({ record, arrival }) => {
  status.textContent = `${record.name ?? 'Unnamed node'} · ${record.kv ?? 'unknown'} kV · ` +
                       `${arrival.distanceKm.toFixed(1)} km straight line`;
});
window.addEventListener('gridatlas:navigate:abort', (e) => console.log('aborted:', e.detail.reason));
```

---

## 8. URL parameters and handoff ("fuse")

### 8.1 Shared parameters

`GRIDNAV.encodeParams(state)` writes these parameters and `GRIDNAV.decodeParams(search)` reads them. They reuse GridAtlas's existing deep-link names. All are optional.

| param | example | meaning |
|---|---|---|
| `latitude`, `longitude` | `51.56`, `-2.47` | WGS84, 6 decimals |
| `zoom` | `12` | GridAtlas zoom, 3 to 18. Values out of range are listed in `failures`, not silently clamped. |
| `alt` | `900000` | Drone View camera altitude in metres (above 0, up to 1 000 000). Drone View writes it alongside `zoom`. GridAtlas ignores it. |
| `node` | `sub:iron-acton-400` | Node to fly to on load (`navigate(node, {source:'url'})`). If the node is unknown, the app uses `latitude`/`longitude`. |
| `layers` | `all` or `400,275,132,66,subs,ukpn,repd` | Grid layers that are on. The Highway default is `all`. |
| `mode` | `highway` | Opens in Grid Highway mode: dark, all grid layers, 3D in Drone View |
| `source_app` | `gridatlas` \| `pilot` | Set by handoff links |

`decodeParams` never throws. It drops unusable values and lists them in `.failures`. An empty string is not zero.

**Zoom and altitude.** `GRIDNAV.zoomToAltitudeM(zoom, lat)` and `altitudeToZoom(altM, lat)` assume 512 px tiles, a 60 deg vertical field of view and an 844 px reference viewport, so both apps show the same height of ground. The 1000 km ceiling, which puts the whole GB transmission network in view, is about zoom 5 at GB latitudes.

### 8.2 Handoff

`gridatlas.handoff()` returns a link to the *other* app at the current place. It calls `GRIDNAV.handoffUrl(app, state, base?)`:

```text
GridAtlas -> Drone View
https://code.globalgrid2050.com/explore-code/pilot/?latitude=51.56&longitude=-2.47&zoom=12&node=sub%3Airon-acton-400&layers=all&mode=highway&source_app=gridatlas

Drone View -> GridAtlas
<GridAtlas base>?latitude=51.56&longitude=-2.47&zoom=12&alt=4100&node=sub%3Airon-acton-400&layers=all&mode=highway&source_app=pilot
```

- Each side gets one control and no extra clutter. In Drone View it is **VIEW → "Open in GridAtlas (2D)"**. In GridAtlas it is the Highway preview control, **"Open in Drone View (3D)"**. Both open in the same tab, so Back returns you.
- On load, each app decodes the params, applies `layers` and `mode`, then calls `navigate(node || {lat, lon}, { source: 'handoff', speed: 'hyper', updateUrl: true })`.
- A round trip A → B → A lands within 1 m, at the same zoom or altitude.
- Local and test builds pass `base`, for example `GRIDNAV.handoffUrl('pilot', state, 'http://localhost:8000/pilot.html')`.
- The GridAtlas base is `GRIDNAV.APPS.gridatlas`. Until the owner merges the GridAtlas preview, production GridAtlas has no Highway mode and no `window.gridatlas`, so a handoff into it lands on the plain map. Do not describe that link as opening Highway in GridAtlas.

---

## 9. Errors

Every rejection is a `NavigateError` with `name === 'NavigateError'`, `.code`, `.message` and `.target`. Some also have `.candidates`.

| code | meaning | GO sheet wording |
|---|---|---|
| `BAD_TARGET` | malformed input (empty, wrong type, bad grid ref) | "Not a place or node I can read." |
| `OUT_OF_RANGE` | lat/lon or easting/northing outside the valid range | "That position is outside the map." |
| `UNKNOWN_TARGET` | the app looked and found nothing: not in the model, postcode not found, or no neighbours for `step` | "Not found in this network model." |
| `AMBIGUOUS` | several names matched; `.candidates` holds up to 10 records | list the candidates to pick from |
| `UNAVAILABLE` | a lookup could not run (offline, provider error) | "Postcode lookup is unavailable right now (unknown, not absent)." |
| `NOT_READY` | the network model is not loaded yet | "Network still loading." |
| `ABORTED` | superseded, user control or signal | silent (no toast) |

An `UNAVAILABLE` lookup is never reported as "not found". An error never moves the camera.

```js
try {
  await gridatlas.navigate('Grain');
} catch (e) {
  switch (e.code) {
    case 'AMBIGUOUS':   return pick(e.candidates).then((r) => gridatlas.navigate(r));
    case 'UNAVAILABLE': return toast('Lookup unavailable right now (unknown, not absent).');
    case 'ABORTED':     return;                       // silent
    default:            toast(e.message);
  }
}
```

---

## 10. More examples

```js
// Postcode, then on along the network to a named substation
await gridatlas.navigate('SW1A 1AA');
await gridatlas.navigate('sub:iron-acton-400', { via: 'network' });

// OS grid reference and BNG easting/northing
await gridatlas.navigate('TQ 30 80', { zoom: 13 });
await gridatlas.navigate('530000, 180000', { alt: 1500 });

// Zoom out to the whole GB transmission network (1000 km ceiling)
await gridatlas.navigate({ lat: 54.5, lon: -3.0 }, { speed: 'hyper', alt: 1000000 });

// Walk the highway, with a timeout on each hop
for (let i = 0; i < 5; i++) {
  const ac = new AbortController();
  const t = setTimeout(() => ac.abort(), 15000);
  try { await gridatlas.step(+1, { signal: ac.signal, speed: 'hyper' }); }
  catch (e) { if (e.code === 'UNKNOWN_TARGET') { console.log(e.message); break; } }
  finally { clearTimeout(t); }
}

// Send the current view to the other app
location.assign(gridatlas.handoff());

// The pure core in node (no DOM): build a link, or check a flight time
const GRIDNAV = require('./gridnav-core.js');
GRIDNAV.handoffUrl('pilot', { lat: 51.56, lon: -2.47, zoom: 12, node: 'sub:iron-acton-400', layers: 'all', mode: 'highway' });
GRIDNAV.flightDurationMs(GRIDNAV.haversineKm({ lat: 50.1, lon: -5.5 }, { lat: 58.6, lon: -3.1 }), 'hyper', false);
```

---

## 11. Honesty rules for anything built on this API

1. **Call it SCADA-style, not SCADA.** Never say "SCADA", "live", "real-time" or "telemetry". While Highway is on, the label **"Illustrative network model from public data. Not live telemetry, not a connection study."** stays visible.
2. **Unknown, never zero.** Show `null` as "unknown". Never show `0`, a blank or an estimate in its place. An unavailable lookup is "unknown", not "absent".
3. **Do not imply real-time state.** No "online" or "live" badges, no animated flow along lines, no clocks presented as data freshness, and no red/green that suggests operating state. A glow or colour by voltage means voltage class only. Beacons mark where nodes are, not their status.
4. **Not a connection study.** A network path, a neighbour list or a short distance does not show that capacity exists or that a connection is possible. Distances are straight lines on a sphere of R = 6378.137 km, not route or cable lengths.
5. **Credit the data.** Keep the app's credits line visible, and show `record.source` in readouts.

## 12. Data sources and credits

These are the credits the apps already show for the data Grid Highway uses. The live credits line in each app is the authoritative list.

- Grid lines and substations: "Data © OpenStreetMap contributors (ODbL), via GridAtlas atlas-v9".
- UKPN secondary substations (close range): "UK Power Networks · 27 Nov 2025 · CC BY 4.0". Installed ratings are not available capacity.
- Renewable sites: "Renewable Energy Planning Database (DESNZ), via GridAtlas. Contains public sector information licensed under the Open Government Licence v3.0".
- Postcodes and search: "postcodes.io · Nominatim / OpenStreetMap (as GridAtlas) · overview map © OpenStreetMap contributors".
- LiDAR where present (Drone View): "Contains Environment Agency information © Environment Agency and/or database right, OGL v3". Terrain and elevation tiles are credited in the app.
- Geodesy: sphere with R = 6378.137 km (Ventusltd/grid-distance-maths). The OS grid maths are copied from Drone View `pilot-goto.js` (Apache-2.0, by grant of Ventus Ltd) and use Helmert, about 3.5 m from OSTN15.

## 13. For implementers

- **Vendoring.** Drone View loads `cosmic/tools/explore/theme/gridnav-core.js` before the Highway module. GridAtlas uses `atlas/modules/gridnav-core.js` on a development-preview branch, with a DRAFT PR only. Production `atlas/current.json` and `STATE.md` are not touched.
- **Copying the core.** Copy it verbatim and never edit a vendored copy. To change it, edit the canonical file, bump `GRIDNAV.version`, then run `node test_gridnav_core.mjs <copy1> <copy2>`. The test checks the sha256 of each copy.
- **Resolver hooks** that each app passes to `GRIDNAV.resolve`: `byId(id)`, `byName(q)`, `postcode(q)` and `outcode(q)`. Each returns a value or a Promise. A rejection means "could not look" (`UNAVAILABLE`). Returning `null` means "looked, not there" (`UNKNOWN_TARGET`). A missing `byId` or `byName` means the model is not loaded (`NOT_READY`).
- **Drone View** wraps the core `PILOT.flyTo`, which rejects with the bare string `'cancelled'`. Map that rejection to `NavigateError('ABORTED')`. **GridAtlas** wraps `map.flyTo` on `window.__GRIDATLAS_V9_MAP__`, taking the duration and end view from the core.
- **Conformance.** Both apps run the 10 checks in `CONTRACT.md` section 9.
