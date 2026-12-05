```text
==============================================================================
TELEPRINT OF THE PURPOSE -- Pilot / Drone View, 200-step run (2026-12-05)
==============================================================================
Generation: 202612052056 (UTC, date -u)   Teleprinter: TICKERTAPE-19
Repository: https://github.com/Ventusltd/cosmic
Commit:     36b7d03 (tree bd494272fd9d05f48ba716c46a54be6583b85b3b)
Owner:      Vikram, Ventus Ltd     Integrator / committer: CAPSTAN-41 (W10)
Neural Link: issue #133, SESSIONS/2026-12-05-EXPLORE-CODE-20/PILOT-200-PLAN.md

WHAT THIS RUN IS FOR
  Pilot / Drone View lets anyone fly to any point: any substation (UK Power
  Networks secondary substations, and the 33 kV-and-above substations), any
  line (400, 275, 132 or 66 kV) or any REPD renewable site. You fly in MAP,
  SATELLITE or STREET view, with FAST MODE to cross ~100 miles in seconds,
  SatNav-style routes with turn cues and ETA, and Ventus Grid Engine
  proximity (what is near this point, how far, which way).

  The lightning part is GEOGRAPHICAL CONTEXT ONLY, in the code's own words
  ("Exploratory data, not a lightning risk assessment"). It shows
  satellite-observed optical flashes and, through the Ventus Grid Engine
  lightning context engine GridAtlas's lab uses, the six nearest substations
  and nearby REPD solar by straight-line distance. It is NOT a surge study,
  NOT a fault-current study, and NOT a fault path. No lightning fault-path,
  fault-record or ground-strike data exists in the estate.

WHAT IS NOT CLAIMED
  Nothing here is a connection offer, capacity, route, access or
  constructability assessment. Distances are straight lines. Installed
  transformer ratings are not available capacity. SatNav legs are air legs,
  not road routes. STREET view is the OpenStreetMap street map, not
  street-level photography.

HOW TO USE IT
  Attach this file in any AI chat with the source files listed below; every
  module is pinned by Git blob and SHA-256 so a claim can be traced to bytes.
==============================================================================
```

```text
==============================================================================
WORKSTREAMS -- module, data source and credit (as shown on screen), tests
==============================================================================

W01  CORE FLIGHT, FAST MODE, CONTRACT          ALTIMETER-58
  Module   pilot.js, pilot.css  (window.PILOT contract v1, CONTRACT.md)
  Data     Esri World Imagery tiles; AWS Terrain Tiles (terrarium DEM)
  Credit   "Imagery: Esri, Maxar, Earthstar Geographics"
           "Terrain: AWS Terrain Tiles (open)"
  Tests    w01/scripts/smoke.py + c*.js (Playwright): 158 km FAST arc in
           19.1 s sim, peak 10.1 km, 0 m arrival error; FAST 140/400/1000/
           2500 m/s; test_pilot_static.py + test_pilot_browser.py 48/48 with
           all 8 modules loaded (390x844 + 1366x768).

W02  FLY TO ANYWHERE                            WAYPOINT-27
  Module   pilot-goto.js, pilot-goto.css
  Data     typed lat/lon; OS grid ref / BNG maths (port of bng.mjs @9a12d0e);
           postcodes.io; Nominatim (explicit search only, >= 1.1 s spacing);
           overview picker on OpenStreetMap tiles. Geocoder lanes from
           GridAtlas place-global-search-v9-5.
  Credit   provider named on every result; "© OpenStreetMap contributors";
           arrival card says "Location only ... no asset identity claimed"
  Tests    w02/test_goto.mjs 72/72 (OS Annex C.1 within 2 mm);
           w02/smoke_goto.py 46/46 on mock core and 46/46 on real core.

W03  MAP / SATELLITE / STREET MODES, RELIEF     BASEMAP-46
  Module   pilot-modes.js, pilot-modes.css
  Data     CARTO dark_all (MAP), OpenStreetMap standard (STREET),
           Esri World Imagery (SAT), hillshade from core DEM
  Credit   "© OpenStreetMap contributors · © CARTO"; "© OpenStreetMap
           contributors"; "Imagery: Esri, Maxar, Earthstar Geographics";
           "Terrain: AWS Terrain Tiles (open)"; credits panel
  Tests    w03/harness.js 34/34; w03/browser.py 46/46; static 35/35.
           Real tile rendering unverified here (sandbox cannot reach CARTO/OSM).

W04  UKPN SECONDARY SUBSTATIONS + JUMP LIST     TAPCHANGER-58
  Module   pilot-ukpn.js, pilot-ukpn.css
  Data     UKPN secondary site transformers, pinned archive
           data-grid-gb@2502549 ukpn-secondary-site-transformers.zip
           (2,068,796 bytes, sha256 c75933d8...1b75c5); GridAtlas normalise
           port: 56,309 / 54,558 / 56,685 / 74,712 closure counts
  Credit   "UKPN secondary substations: UK Power Networks · 27 Nov 2025 ·
           CC BY 4.0" (exactly as GridAtlas's UKPN card)
  Tests    w04/test_ukpn.mjs (real archive; flipped byte rejected);
           smoke_ukpn.py both viewports; smoke_ukpn_real.py 22/22 real core.

W05  LINES 400/275/132/66 kV + 33 kV+ SUBSTATIONS   CONDUCTOR-466
  Module   pilot-grid.js, pilot-grid.css
  Data     GridAtlas atlas-v9 (atlas/releases/202608300453-atlas-v9/data/):
           line sections 4,106 (400) / 2,935 (275) / 6,227 (132) / 1,171 (66);
           5,800 substations (400:278 275:211 132:1187 66:290 33:3834)
  Credit   "Grid lines and substations: Data © OpenStreetMap contributors
           (ODbL), via GridAtlas atlas-v9"
  Tests    w05/node_test.js ALL PASS (counts match independent Python);
           w05/pw_test.py 57/57 at 1366x768 and 390x844; real-core check.

W06  REPD SITES                                 TURBINE-46
  Module   pilot-repd.js, pilot-repd.css
  Data     GridAtlas browser registry repd_browser_registry_202611132345.json
           (11,329 records, 0 skipped)
  Credit   "REPD sites: Renewable Energy Planning Database (DESNZ), via
           GridAtlas. Contains public sector information licensed under the
           Open Government Licence v3.0" (or registry.source when loaded)
  Tests    w06/test_repd.mjs ALL PASS (solar+operational 1,424 = independent
           count); browser_repd.py 28/28 + extra.py 9/9, both viewports.

W07  VENTUS GRID ENGINE VICINITY                RADIAL-38
  Module   pilot-vicinity.js, pilot-vicinity.css
  Data     Ventus Grid Engine geodesy via PILOT.estate (vendored verbatim
           since a3b0a06; earlier an ES5 transliteration); asks grid/ukpn/repd
           modules by event; fallback atlas-v9 grid_substations.geojson
  Credit   "Vicinity maths: Ventus Grid Engine (Apache-2.0); straight-line
           screening only"; "Substations: Data © OpenStreetMap contributors
           (ODbL), via GridAtlas atlas-v9"; caption "Vicinity only.
           Straight-line distances. Not connection, route or capacity
           assessment."
  Tests    w07/test-core.mjs 7 groups (0 difference vs engine modules);
           w07/pw-vicinity.py 39 checks; w07/real/pw-real.py on real core.

W08  LIGHTNING PROXIMITY -- CONTEXT ONLY        FLASHOVER-31
  Module   pilot-lightning.js, pilot-lightning.css (off by default)
  Data     EUMETSAT MTG Lightning Imager L2-LFL via Ventusltd/lightning
           (flashes, monthly density, day shards); lines from atlas-v9
  Credit   "Lightning: EUMETSAT MTG Lightning Imager L2-LFL
           (EO:EUM:DAT:0691), via Ventusltd/lightning - optical flashes, not
           confirmed ground strikes"; "Lines for lightning distance: Data ©
           OpenStreetMap contributors (via GridAtlas atlas-v9)"
  Purpose  geographical context only; rulers are labelled "distance only,
           not a fault path"; the feed shows STALE with its age, read at run
           time from the feed's own published_at_utc (2026-11-01 when read)
  Tests    w08/test_node.mjs ALL PASSED (2026-06 total 234,642 = file; top
           cell 668 = independent argmax); w08/test_browser.py ALL PASSED.

W09  SATNAV IN PILOT                            WAYMARK-09
  Module   pilot-nav.js, pilot-nav.css
  Data     geodesy port of satnav geodesy.mjs / place.mjs and GridAtlas
           route-follower.mjs; steers through PILOT.steer
  Credit   "SatNav: straight air legs (not a road route; access
           unverified), geodesy from Ventus grid-distance-maths, Apache-2.0"
  Tests    w09/test-nav.mjs 7/7 (equal to geodesy.mjs to 1e-9);
           w09/pw-nav.py 46/46 on stub, 36/36 on real core (?offline=1).

W10  INTEGRATION, QA, SHIP                      CAPSTAN-41
  Module   pilot.html wiring, inject.py pilot_modules()
  Tests    theme/test_pilot_static.py (contract shell, CSS prefix, host
           allow-list, attribution, photon sizes, words, offline, escaping);
           theme/test_pilot_browser.py (390x844 + 1366x768, offline, 44 px,
           reduced motion, 100 km arc, per-module smoke).

RULES KEPT ACROSS ALL TEN
  Photon rule: no big dataset copied into cosmic; streamed from published
  URLs, lazy and by viewport. Real data only, credits as GridAtlas gives
  them. ?offline=1 fetches nothing and says so. 390 px first, 44 px taps,
  reduced motion respected. No religious terms.
==============================================================================
```

```text
==============================================================================
CONTENTS -- files pinned (theme/ = tools/explore/theme/)
  git blob (commit 36b7d03)                 sha256 (working tree)    bytes
==============================================================================
pilot.html          45902ee8 (tree differs*)  03b8e21faf287157...    2914
pilot.js            67a69427                  b5066da97d0e9afc...   61847
pilot.css           8821834e                  70cd365097193d6f...    8669
pilot-goto.js       ccfda79b                  ffb61d3f665d05ac...   37988
pilot-goto.css      f6d11e3f                  0bd96425ef2770b9...    4702
pilot-modes.js      131c2a2e                  f84db1c66883f03b...   22976
pilot-modes.css     b68bd853                  9b784f141275821d...    1127
pilot-ukpn.js       1f249ab4                  33c95c3560ef4481...   33722
pilot-ukpn.css      56e99f45                  2f824b612b3490e4...    2565
pilot-grid.js       4e583bd3                  33996d8e50a185cc...   34958
pilot-grid.css      d2fe2043                  c08ece3ce3dd4dab...    3809
pilot-repd.js       b2dbc58e                  cb6ba3d576db1ca1...   27651
pilot-repd.css      f6b7264a                  281ead7d35f78440...    2522
pilot-vicinity.js   00bb2438                  c1aed45a79bdad5a...   29767
pilot-vicinity.css  9c6d3c22                  cb2bc3a1caf5ef32...    3364
pilot-lightning.js  fb388410                  a42f63bf0f70049f...   33237
pilot-lightning.css afef6acd                  73ae736741925ee7...    1865
pilot-nav.js        497a508c                  d75a5fe2451f5aa9...   30384
pilot-nav.css       3160d418                  49c143752da4d186...    1883
inject.py           37baca16                  98c86a993842a3e6...   11358
test_pilot_static.py  b43d552f                ca9312d4ba6c3dce...   10360
test_pilot_browser.py 75ac54de                2ec09103c824a853...    8703

NOTE (W10, batch 4): this CONTENTS table is the snapshot of cosmic 36b7d03
  (teleprint generation 202612052056). Later commits (66c5910, a3b0a06 and the
  lightning batch) change these files; read hashes from git, not from here.
* pilot.html has one uncommitted working-tree line at teleprint time
  (<body data-pl-nohud>); its sha256 above is the working tree, not 45902ee8.
  All other files: working tree equals the committed blob.

NOT READ / NOT HERE
  Full source text is not inlined; take it from the commit above.
  Map tiles and remote datasets are referenced by URL, never copied.
  CVAA: cosmic has no .cvaa opt-in and its workflow does not run the
  registry, so no CVAA marker block is required in this file's first
  2,048 bytes; the purpose statement is placed there anyway.
==============================================================================
END OF TELEPRINT
==============================================================================
```
