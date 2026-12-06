# Browser against harness

Browser: Chromium 158.0.8127.88, run 2026-12-06T20:14:57Z, 81.5 s in the slot. Harness: node v22.23.5 (headless harness), run 2026-12-06T20:29:38.704Z.
Site train: /tmp/vk/build/wt/A2/tools/explore/theme @ 604951f; harness: /tmp/vk/build/wt/A2/tools/explore/theme @ 604951f.
Site b11: /tmp/vk/build/A2/scratch/b11theme @ no commit (a snapshot); harness: /tmp/vk/build/A2/scratch/b11theme @ no commit (a snapshot).

## The engines themselves
  match    colours read back from the 2D context (11 samples): #0054ff ; rgba(0, 0, 0, 0.55) ; rgba(0, 84, 255, 0.28) ; #010203
  match    label font size and family from the style sheets: [12,"ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"]
  told apart monospace label advance, em per character: browser 0.60205 | headless 0.6 (the harness assumes 0.6; the browser measures its installed font)
  told apart a proportional font, em per character (system-ui, 12 px): browser 0.5185 | headless 0.55 (an estimate here; nothing in the ported tests rests on it)

## stray_off: test_pilot_lines3d.py::test_places_layer_obeys_grid_toggles_over_london (all GRID layers off)
  seconds: browser 2.87 (inside the slot, after the wait for it), headless 1.69
  match    page errors: []
  match    place, towers, switches: ["London",0,{"66":false,"132":false,"275":false,"400":false,"subs":false}]
  match    camera: {"lat":51.500131,"lon":-0.129678,"alt":230,"agl":230,"hdg":10.367817,"pitch":-0.26,"speed":0}
  match    stroke and fill calls in 8 frames, the four grid-type layers (the suite's COUNT): {"places":0,"grid":0,"grid-subs":0,"lines3d-beacons":0}
  match    the same by colour, with segments: {}
  match    every layer that drew: calls and segments in 8 frames: {"horizon":{"stroke":88,"fill":8,"segs":3096},"beacon":{"stroke":16,"fill":0,"segs":272}}
  match    the core's own calls (sky, ground, labels): {"stroke":0,"fill":16,"segs":0}
  match    labels queued and the cap: [1,8]
  match    modules in load order; key bindings: 29 modules, 25 keys
  match    the same layers (each on or off), the same panels, the same elements with an id: 27 layers, 13 panels, 80 ids
  told apart the order of layers, panels, ids: browser {"layers":["subfind (off)","compass-you"],"panels":["goto","credits","ukpn"],"ids":["h3#p-zoom-h","button#p-zoom-btn","h3#p-sheet-h-view"]} | headless {"layers":["compass-you","subfind (off)"],"panels":["offline","ticker","goto"],"ids":["h3#p-sheet-h-view","h3#p-zoom-h","button#p-zoom-btn"]} (registration order: in a browser an answer can arrive between two scripts, here every script runs before any answer; the browser's own two runs differ from each other in the order of panels and ids)
  match    elements in the body: 654

## stray_400: test_pilot_lines3d.py::test_places_layer_obeys_grid_toggles_over_london (control, 400 kV on)
  seconds: browser 2.04 (inside the slot, after the wait for it), headless 1.23
  match    page errors: []
  match    place, towers, switches: ["London",0,{"66":false,"132":false,"275":false,"400":true,"subs":false}]
  match    camera: {"lat":51.500131,"lon":-0.129678,"alt":230,"agl":230,"hdg":10.367817,"pitch":-0.26,"speed":0}
  match    stroke and fill calls in 8 frames, the four grid-type layers (the suite's COUNT): {"places":144,"grid":0,"grid-subs":0,"lines3d-beacons":0}
  match    the same by colour, with segments: {"places":{"0,84,255/1":{"stroke":144,"fill":0,"fillRect":0,"strokeRect":0,"text":0,"segs":872}}}
  match    every layer that drew: calls and segments in 8 frames: {"horizon":{"stroke":88,"fill":8,"segs":3096},"places":{"stroke":144,"fill":0,"segs":872},"beacon":{"stroke":16,"fill":0,"segs":272}}
  match    the core's own calls (sky, ground, labels): {"stroke":0,"fill":16,"segs":0}
  match    labels queued and the cap: [1,8]
  match    modules in load order; key bindings: 29 modules, 25 keys
  match    the same layers (each on or off), the same panels, the same elements with an id: 27 layers, 13 panels, 80 ids
  told apart the order of layers, panels: browser {"layers":["subfind (off)","compass-you"],"panels":["ticker","goto","credits"]} | headless {"layers":["compass-you","subfind (off)"],"panels":["offline","ticker","goto"]} (registration order: in a browser an answer can arrive between two scripts, here every script runs before any answer; the browser's own two runs differ from each other in the order of panels and ids)
  told apart elements in the body: browser 657 | headless 654 (time-keyed interface state at the instant of measurement; the browser's own two runs counted 657 and 654)

## dup_label: owner addendum 22 (no earlier browser test): labels over London, 1,091 m and a sweep
  seconds: browser 4.56 (inside the slot, after the wait for it), headless 3.34
  match    page errors: []
  match    camera at 1,091 m: {"lat":51.500131,"lon":-0.129678,"alt":1091,"agl":1091,"hdg":10.367817,"pitch":-0.26,"speed":0}
  match    labels queued at 1,091 m: text, layer, screen point: 17 labels; twice: Leicester Square Substation, Shorts Gardens Substation, Kingsway Substation, Fisher Street Substation
  match    the label cap at 1,091 m: 6
  match    the controls labels keep clear of (the core's selector list): the same elements by id, the same kinds without one: header#hud section#card p#note div#p-bl p#keys footer#credit section#p-sheet div#p-arrival nav#p-sheet-dock; div.p-hud-sub form.p-sheet-search.p-sheet-grp
  told apart status lines and state classes at the instant of measurement: browser {"statusLines":7,"classes":["section#card.min","div#p-bl.p-stick","p#keys.dim","div#p-arrival.p-arrival.p-arrival-count"]} | headless {"statusLines":5,"classes":["section#card.min","div#p-bl.p-stick","p#keys.dim","div#p-arrival.p-arrival"]} (time-keyed interface state: a status line appears when its module first reports, the arrival pill follows an answer from the network)
  match    sweep: labels queued and cap at each of 72 poses: 72 poses
  told apart sweep: the labels drawn at each pose: browser {"same":53,"of":72,"drawn":81,"twice":["Bloomfield Place Substation","South Bank Substation","Duke Street Substation"]} | headless {"drawn":105,"twice":["Bloomfield Place Substation","South Bank Substation","Kingsway Substation"]} (no layout here: the browser kept labels off 4 control rectangles)
  match    both see a name drawn twice in the sweep (the defect), or both see none: true
  replay with the browser's 4 control rectangles and its font metric (0.60205 em): labels drawn identical at 72 of 72 poses; cull counts identical at 72
  match    replay: with the browser's control rectangles declared, the labels drawn at each pose: 72 poses
  match    replay: the 1,091 m frame, labels drawn with box and side: London right; Shorts Gardens Substation left; Kingsway Substation below; Fisher Street Substation below; Fisher Street Substation above

## h13: test_highway_rules.py::test_h13_four_voltages_every_height (the suite's PROBE, LAYERS and NAV, unchanged)
  seconds: browser 25.9 (inside the slot, after the wait for it), headless 31.72
  match    page errors: []
  match    the page as it loads: view and switches: {"mode":"sat","grid":{"66":false,"132":false,"275":true,"400":true,"subs":true},"view":"sat"}
  match    the flight to central London: route, distance, profile: [null,["arc",2.295,"low"]]
  match    street: camera and level of detail: 260 m, level 0
  match    street: the suite's probe, layers that drew in each voltage's colour: {"66":["places"],"132":["grid-subs","lines3d-beacons"],"275":["grid"],"400":["grid","grid-subs","lines3d-beacons","places"]}
  match    street: calls and segments by colour in 4 frames, layers with no clock in them: grid 1564 segs, places 184 segs, grid-subs 304 segs
  match    street: the other layers, calls and segments: horizon, lines3d-beacons, beacon
  told apart street: frames the suite's 1.5 s window held: browser 86 | headless 90 (frame rate under load is the browser's; counts per window are not comparable, counts per frame are)
  match    regional: camera and level of detail: 35,000 m, level 4
  match    regional: the suite's probe, layers that drew in each voltage's colour: {"66":[],"132":[],"275":["zoom-wide"],"400":["zoom-wide"]}
  match    regional: calls and segments by colour in 4 frames, layers with no clock in them: zoom-wide 2000 segs
  match    regional: the other layers, calls and segments: horizon
  match    regional: frames the suite's 1.5 s window held: 0
  match    national: camera and level of detail: 676,076 m, level 5
  match    national: the suite's probe, layers that drew in each voltage's colour: {"66":[],"132":[],"275":["zoom-wide"],"400":["zoom-wide"]}
  match    national: calls and segments by colour in 4 frames, layers with no clock in them: zoom-wide 23368 segs
  told apart national: the other layers: browser {"horizon":{"stroke":28,"fill":0,"segs":1892}} | headless {"horizon":{"stroke":28,"fill":0,"segs":1896}} (animated or time-keyed layers)
  match    national: frames the suite's 1.5 s window held: 0
  match    substations counted by the app: [{"grid:ready {kind:'subs'}":5800},5800]

## h17: test_highway_rules.py::test_h17_grid_off_no_lines_towers_only_mapped (the suite's PROBE and LAYERS, unchanged)
  seconds: browser 14.82 (inside the slot, after the wait for it), headless 13.72
  match    page errors: []
  match    switches before, rows switched off, switches after: [{"66":false,"132":false,"275":true,"400":true,"subs":true},["400","275","subs"],0,{"66":false,"132":false,"275":false,"400":false,"subs":false}]
  match    layers visible; tour place and towers: [[["grid",false],["grid-subs",false],["places",true]],{"lat":51.5072,"lon":-0.1276,"towers":0,"name":"London"}]
  match    central London street: camera: {"lat":51.50519,"lon":-0.109693,"alt":230,"agl":230,"hdg":67.848608,"pitch":-0.27995,"speed":0}
  match    central London street: places operations, voltage-coloured operations, grid-type calls: [0,{},{}]
  match    central London street: layers the suite's probe saw drawing: ["beacon","horizon"]
  match    tour place: camera: {"lat":51.506194,"lon":-0.118647,"alt":230,"agl":230,"hdg":280.230906,"pitch":-0.349857,"speed":0}
  match    tour place: places operations, voltage-coloured operations, grid-type calls: [0,{},{}]
  match    tour place: layers the suite's probe saw drawing: ["beacon","horizon"]

## wide: pkg/B11 test_pilot_wide_kinds.py::test_ink_in_the_voltage_colour_at_every_height (its page setup, cases and pixel count)
  seconds: browser 28.06 (inside the slot, after the wait for it), headless 42.55
  match    page errors: []
  match    132 kV at 13,000 m: camera, level, colour: level 3, #00cc00
  match    132 kV at 13,000 m: ON, the line layers' calls and segments in its hue: {"grid":{"stroke":1,"fill":0,"segs":58}}
  match    132 kV at 13,000 m: OFF, the line layers' calls in its hue: {}
  match    132 kV at 13,000 m: the wide layer's own thin counts: {}
  told apart 132 kV at 13,000 m: other layers in its hue (on | off): browser [{"dark-grid":{"stroke":3,"fill":0,"segs":561},"darkfx":{"stroke":1,"fill":0,"segs":0}},{"darkfx":{"stroke":1,"fill":0,"segs":0}}] | headless [{"dark-grid":{"stroke":3,"fill":0,"segs":564},"darkfx":{"stroke":1,"fill":0,"segs":200}},{"darkfx":{"stroke":1,"fill":0,"segs":0}}] (pilot-dark and darkfx change what they draw with time and quality)
  match    132 kV at 13,000 m: verdict, pixels added by switching it on (browser) against segments stroked in its hue (harness): browser 9511 px on, 0 px off
  match    132 kV at 13,000 m: camera, level, colour: level 3, #00cc00
  match    132 kV at 13,000 m: ON, the line layers' calls and segments in its hue: {"grid":{"stroke":2,"fill":0,"segs":242}}
  match    132 kV at 13,000 m: OFF, the line layers' calls in its hue: {}
  match    132 kV at 13,000 m: the wide layer's own thin counts: {}
  match    132 kV at 13,000 m: other layers in its hue, on and off: [{"dark-grid":{"stroke":6,"fill":0,"segs":1164},"darkfx":{"stroke":1,"fill":0,"segs":0}},{"darkfx":{"stroke":1,"fill":0,"segs":0}}]
  match    132 kV at 13,000 m: verdict, pixels added by switching it on (browser) against segments stroked in its hue (harness): browser 12082 px on, 0 px off
  match    132 kV at 300,000 m: camera, level, colour: level 5, #00cc00
  match    132 kV at 300,000 m: ON, the line layers' calls and segments in its hue: {"zoom-wide":{"stroke":1,"fill":0,"segs":1503}}
  match    132 kV at 300,000 m: OFF, the line layers' calls in its hue: {}
  match    132 kV at 300,000 m: the wide layer's own thin counts: {"66":{"want":334,"given":334,"drawn":334,"pack":1},"132":{"want":1503,"given":1503,"drawn":1503,"pack":1}}
  match    132 kV at 300,000 m: other layers in its hue, on and off: [{},{}]
  match    132 kV at 300,000 m: verdict, pixels added by switching it on (browser) against segments stroked in its hue (harness): browser 13972 px on, 0 px off
  match    66 kV at 4,000 m: camera, level, colour: level 2, #b200ff
  match    66 kV at 4,000 m: ON, the line layers' calls and segments in its hue: {"grid":{"stroke":1,"fill":0,"segs":62}}
  match    66 kV at 4,000 m: OFF, the line layers' calls in its hue: {}
  match    66 kV at 4,000 m: the wide layer's own thin counts: {}
  match    66 kV at 4,000 m: other layers in its hue, on and off: [{"dark-grid":{"stroke":3,"fill":0,"segs":951},"repd":{"stroke":3,"fill":1,"segs":0}},{"repd":{"stroke":3,"fill":1,"segs":0}}]
  match    66 kV at 4,000 m: verdict, pixels added by switching it on (browser) against segments stroked in its hue (harness): browser 19005 px on, 1290 px off
  told apart 66 kV at 4,000 m: OFF, pixels in its hue: browser 1290 | headless 0 (other layers share the hue: repd; the harness reads no pixels)
  match    66 kV at 300,000 m: camera, level, colour: level 5, #b200ff
  match    66 kV at 300,000 m: ON, the line layers' calls and segments in its hue: {"zoom-wide":{"stroke":1,"fill":0,"segs":334}}
  match    66 kV at 300,000 m: OFF, the line layers' calls in its hue: {}
  match    66 kV at 300,000 m: the wide layer's own thin counts: {"66":{"want":334,"given":334,"drawn":334,"pack":1},"132":{"want":1503,"given":1503,"drawn":1503,"pack":1}}
  match    66 kV at 300,000 m: other layers in its hue, on and off: [{},{}]
  match    66 kV at 300,000 m: verdict, pixels added by switching it on (browser) against segments stroked in its hue (harness): browser 5044 px on, 1957 px off
  told apart 66 kV at 300,000 m: OFF, pixels in its hue: browser 1957 | headless 0 (no call in that hue from any layer in either engine: these pixels are blends of other colours, which only a browser shows)

88 must-match comparisons, 0 mismatched; 12 told apart with the reason.

| scenario | what | result | value |
|---|---|---|---|
| engine | colours read back from the 2D context (11 samples) | match | #0054ff ; rgba(0, 0, 0, 0.55) ; rgba(0, 84, 255, 0.28) ; #010203 |
| engine | label font size and family from the style sheets | match | [12,"ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"] |
| engine | monospace label advance, em per character | told apart | browser 0.60205, headless 0.6: the harness assumes 0.6; the browser measures its installed font |
| engine | a proportional font, em per character (system-ui, 12 px) | told apart | browser 0.5185, headless 0.55: an estimate here; nothing in the ported tests rests on it |
| stray_off | page errors | match | [] |
| stray_off | place, towers, switches | match | ["London",0,{"66":false,"132":false,"275":false,"400":false,"subs":false}] |
| stray_off | camera | match | {"lat":51.500131,"lon":-0.129678,"alt":230,"agl":230,"hdg":10.367817,"pitch":-0.26,"speed" |
| stray_off | stroke and fill calls in 8 frames, the four grid-type layers (the suite's COUNT) | match | {"places":0,"grid":0,"grid-subs":0,"lines3d-beacons":0} |
| stray_off | the same by colour, with segments | match | {} |
| stray_off | every layer that drew: calls and segments in 8 frames | match | {"horizon":{"stroke":88,"fill":8,"segs":3096},"beacon":{"stroke":16,"fill":0,"segs":272}} |
| stray_off | the core's own calls (sky, ground, labels) | match | {"stroke":0,"fill":16,"segs":0} |
| stray_off | labels queued and the cap | match | [1,8] |
| stray_off | modules in load order; key bindings | match | 29 modules, 25 keys |
| stray_off | the same layers (each on or off), the same panels, the same elements with an id | match | 27 layers, 13 panels, 80 ids |
| stray_off | the order of layers, panels, ids | told apart | browser {"layers":["subfind (off)","compass-you"],"panels", headless {"layers":["compass-you","subfind (off)"],"panels": registration order: in a browser an answer can arrive between two scripts, here every script runs before any answer; the browser's own two runs differ from each other in the order of panels and ids |
| stray_off | elements in the body | match | 654 |
| stray_400 | page errors | match | [] |
| stray_400 | place, towers, switches | match | ["London",0,{"66":false,"132":false,"275":false,"400":true,"subs":false}] |
| stray_400 | camera | match | {"lat":51.500131,"lon":-0.129678,"alt":230,"agl":230,"hdg":10.367817,"pitch":-0.26,"speed" |
| stray_400 | stroke and fill calls in 8 frames, the four grid-type layers (the suite's COUNT) | match | {"places":144,"grid":0,"grid-subs":0,"lines3d-beacons":0} |
| stray_400 | the same by colour, with segments | match | {"places":{"0,84,255/1":{"stroke":144,"fill":0,"fillRect":0,"strokeRect":0,"text":0,"segs" |
| stray_400 | every layer that drew: calls and segments in 8 frames | match | {"horizon":{"stroke":88,"fill":8,"segs":3096},"places":{"stroke":144,"fill":0,"segs":872}, |
| stray_400 | the core's own calls (sky, ground, labels) | match | {"stroke":0,"fill":16,"segs":0} |
| stray_400 | labels queued and the cap | match | [1,8] |
| stray_400 | modules in load order; key bindings | match | 29 modules, 25 keys |
| stray_400 | the same layers (each on or off), the same panels, the same elements with an id | match | 27 layers, 13 panels, 80 ids |
| stray_400 | the order of layers, panels | told apart | browser {"layers":["subfind (off)","compass-you"],"panels", headless {"layers":["compass-you","subfind (off)"],"panels": registration order: in a browser an answer can arrive between two scripts, here every script runs before any answer; the browser's own two runs differ from each other in the order of panels and ids |
| stray_400 | elements in the body | told apart | browser 657, headless 654: time-keyed interface state at the instant of measurement; the browser's own two runs counted 657 and 654 |
| dup_label | page errors | match | [] |
| dup_label | camera at 1,091 m | match | {"lat":51.500131,"lon":-0.129678,"alt":1091,"agl":1091,"hdg":10.367817,"pitch":-0.26,"spee |
| dup_label | labels queued at 1,091 m: text, layer, screen point | match | 17 labels; twice: Leicester Square Substation, Shorts Gardens Substation, Kingsway Substat |
| dup_label | the label cap at 1,091 m | match | 6 |
| dup_label | the controls labels keep clear of (the core's selector list): the same elements by id, the same kinds without one | match | header#hud section#card p#note div#p-bl p#keys footer#credit section#p-sheet div#p-arrival |
| dup_label | status lines and state classes at the instant of measurement | told apart | browser {"statusLines":7,"classes":["section#card.min","di, headless {"statusLines":5,"classes":["section#card.min","di: time-keyed interface state: a status line appears when its module first reports, the arrival pill follows an answer from the network |
| dup_label | sweep: labels queued and cap at each of 72 poses | match | 72 poses |
| dup_label | sweep: the labels drawn at each pose | told apart | browser {"same":53,"of":72,"drawn":81,"twice":["Bloomfield, headless {"drawn":105,"twice":["Bloomfield Place Substation: no layout here: the browser kept labels off 4 control rectangles |
| dup_label | both see a name drawn twice in the sweep (the defect), or both see none | match | true |
| dup_label | replay: with the browser's control rectangles declared, the labels drawn at each pose | match | 72 poses |
| dup_label | replay: the 1,091 m frame, labels drawn with box and side | match | London right; Shorts Gardens Substation left; Kingsway Substation below; Fisher Street Sub |
| h13 | page errors | match | [] |
| h13 | the page as it loads: view and switches | match | {"mode":"sat","grid":{"66":false,"132":false,"275":true,"400":true,"subs":true},"view":"sa |
| h13 | the flight to central London: route, distance, profile | match | [null,["arc",2.295,"low"]] |
| h13 | street: camera and level of detail | match | 260 m, level 0 |
| h13 | street: the suite's probe, layers that drew in each voltage's colour | match | {"66":["places"],"132":["grid-subs","lines3d-beacons"],"275":["grid"],"400":["grid","grid- |
| h13 | street: calls and segments by colour in 4 frames, layers with no clock in them | match | grid 1564 segs, places 184 segs, grid-subs 304 segs |
| h13 | street: the other layers, calls and segments | match | horizon, lines3d-beacons, beacon |
| h13 | street: frames the suite's 1.5 s window held | told apart | browser 86, headless 90: frame rate under load is the browser's; counts per window are not comparable, counts per frame are |
| h13 | regional: camera and level of detail | match | 35,000 m, level 4 |
| h13 | regional: the suite's probe, layers that drew in each voltage's colour | match | {"66":[],"132":[],"275":["zoom-wide"],"400":["zoom-wide"]} |
| h13 | regional: calls and segments by colour in 4 frames, layers with no clock in them | match | zoom-wide 2000 segs |
| h13 | regional: the other layers, calls and segments | match | horizon |
| h13 | regional: frames the suite's 1.5 s window held | match | 0 |
| h13 | national: camera and level of detail | match | 676,076 m, level 5 |
| h13 | national: the suite's probe, layers that drew in each voltage's colour | match | {"66":[],"132":[],"275":["zoom-wide"],"400":["zoom-wide"]} |
| h13 | national: calls and segments by colour in 4 frames, layers with no clock in them | match | zoom-wide 23368 segs |
| h13 | national: the other layers | told apart | browser {"horizon":{"stroke":28,"fill":0,"segs":1892}}, headless {"horizon":{"stroke":28,"fill":0,"segs":1896}}: animated or time-keyed layers |
| h13 | national: frames the suite's 1.5 s window held | match | 0 |
| h13 | substations counted by the app | match | [{"grid:ready {kind:'subs'}":5800},5800] |
| h17 | page errors | match | [] |
| h17 | switches before, rows switched off, switches after | match | [{"66":false,"132":false,"275":true,"400":true,"subs":true},["400","275","subs"],0,{"66":f |
| h17 | layers visible; tour place and towers | match | [[["grid",false],["grid-subs",false],["places",true]],{"lat":51.5072,"lon":-0.1276,"towers |
| h17 | central London street: camera | match | {"lat":51.50519,"lon":-0.109693,"alt":230,"agl":230,"hdg":67.848608,"pitch":-0.27995,"spee |
| h17 | central London street: places operations, voltage-coloured operations, grid-type calls | match | [0,{},{}] |
| h17 | central London street: layers the suite's probe saw drawing | match | ["beacon","horizon"] |
| h17 | tour place: camera | match | {"lat":51.506194,"lon":-0.118647,"alt":230,"agl":230,"hdg":280.230906,"pitch":-0.349857,"s |
| h17 | tour place: places operations, voltage-coloured operations, grid-type calls | match | [0,{},{}] |
| h17 | tour place: layers the suite's probe saw drawing | match | ["beacon","horizon"] |
| wide | page errors | match | [] |
| wide | 132 kV at 13,000 m: camera, level, colour | match | level 3, #00cc00 |
| wide | 132 kV at 13,000 m: ON, the line layers' calls and segments in its hue | match | {"grid":{"stroke":1,"fill":0,"segs":58}} |
| wide | 132 kV at 13,000 m: OFF, the line layers' calls in its hue | match | {} |
| wide | 132 kV at 13,000 m: the wide layer's own thin counts | match | {} |
| wide | 132 kV at 13,000 m: other layers in its hue (on / off) | told apart | browser [{"dark-grid":{"stroke":3,"fill":0,"segs":561},"da, headless [{"dark-grid":{"stroke":3,"fill":0,"segs":564},"da: pilot-dark and darkfx change what they draw with time and quality |
| wide | 132 kV at 13,000 m: verdict, pixels added by switching it on (browser) against segments stroked in its hue (harness) | match | browser 9511 px on, 0 px off |
| wide | 132 kV at 13,000 m: camera, level, colour | match | level 3, #00cc00 |
| wide | 132 kV at 13,000 m: ON, the line layers' calls and segments in its hue | match | {"grid":{"stroke":2,"fill":0,"segs":242}} |
| wide | 132 kV at 13,000 m: OFF, the line layers' calls in its hue | match | {} |
| wide | 132 kV at 13,000 m: the wide layer's own thin counts | match | {} |
| wide | 132 kV at 13,000 m: other layers in its hue, on and off | match | [{"dark-grid":{"stroke":6,"fill":0,"segs":1164},"darkfx":{"stroke":1,"fill":0,"segs":0}},{ |
| wide | 132 kV at 13,000 m: verdict, pixels added by switching it on (browser) against segments stroked in its hue (harness) | match | browser 12082 px on, 0 px off |
| wide | 132 kV at 300,000 m: camera, level, colour | match | level 5, #00cc00 |
| wide | 132 kV at 300,000 m: ON, the line layers' calls and segments in its hue | match | {"zoom-wide":{"stroke":1,"fill":0,"segs":1503}} |
| wide | 132 kV at 300,000 m: OFF, the line layers' calls in its hue | match | {} |
| wide | 132 kV at 300,000 m: the wide layer's own thin counts | match | {"66":{"want":334,"given":334,"drawn":334,"pack":1},"132":{"want":1503,"given":1503,"drawn |
| wide | 132 kV at 300,000 m: other layers in its hue, on and off | match | [{},{}] |
| wide | 132 kV at 300,000 m: verdict, pixels added by switching it on (browser) against segments stroked in its hue (harness) | match | browser 13972 px on, 0 px off |
| wide | 66 kV at 4,000 m: camera, level, colour | match | level 2, #b200ff |
| wide | 66 kV at 4,000 m: ON, the line layers' calls and segments in its hue | match | {"grid":{"stroke":1,"fill":0,"segs":62}} |
| wide | 66 kV at 4,000 m: OFF, the line layers' calls in its hue | match | {} |
| wide | 66 kV at 4,000 m: the wide layer's own thin counts | match | {} |
| wide | 66 kV at 4,000 m: other layers in its hue, on and off | match | [{"dark-grid":{"stroke":3,"fill":0,"segs":951},"repd":{"stroke":3,"fill":1,"segs":0}},{"re |
| wide | 66 kV at 4,000 m: verdict, pixels added by switching it on (browser) against segments stroked in its hue (harness) | match | browser 19005 px on, 1290 px off |
| wide | 66 kV at 4,000 m: OFF, pixels in its hue | told apart | browser 1290, headless 0: other layers share the hue: repd; the harness reads no pixels |
| wide | 66 kV at 300,000 m: camera, level, colour | match | level 5, #b200ff |
| wide | 66 kV at 300,000 m: ON, the line layers' calls and segments in its hue | match | {"zoom-wide":{"stroke":1,"fill":0,"segs":334}} |
| wide | 66 kV at 300,000 m: OFF, the line layers' calls in its hue | match | {} |
| wide | 66 kV at 300,000 m: the wide layer's own thin counts | match | {"66":{"want":334,"given":334,"drawn":334,"pack":1},"132":{"want":1503,"given":1503,"drawn |
| wide | 66 kV at 300,000 m: other layers in its hue, on and off | match | [{},{}] |
| wide | 66 kV at 300,000 m: verdict, pixels added by switching it on (browser) against segments stroked in its hue (harness) | match | browser 5044 px on, 1957 px off |
| wide | 66 kV at 300,000 m: OFF, pixels in its hue | told apart | browser 1957, headless 0: no call in that hue from any layer in either engine: these pixels are blends of other colours, which only a browser shows |
