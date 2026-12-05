---
title: What Ventus Grid Engine is and does
repo: ventus-grid-engine
status: draft — AI-assisted, awaiting owner approval
sources:
  - ventus-grid-engine/README.md (opening, "The products", engine/ module table, bit-identical proof)
  - GlobalGrid2050 homepage launch link to genome/ (llms.txt "Start here", build_graph.json)
  - Explore Code synopses and achieves: engine/geo-core.js, engine/v9-geodesy.js, engine/published-fault-level.js, engine/firm-capacity.js, engine/diversified-demand.js
  - build_graph.json journeys: Journey B step "Ventus Grid Engine"
---
# What Ventus Grid Engine is and does

Ventus Grid Engine holds the grid engine's mathematics and the deep-link contract once, with proofs. Its README explains
why: Pipeline News built a deep-link URL and GridAtlas parsed it, the two applications had grown their own copies of the
maths, and nothing checked that they still agreed. The engine/ folder is pure maths with no DOM and no network: the
earth model and the one haversine in (lon, lat) GeoJSON order, polygon areas, a deduplicated circle generator, V9
geodesy and nearest-node search. Functions are
extracted verbatim from their sources, and a proof asserts that the V9 distanceKm and the V8 haversine are bit-identical
on every reference leg. Further modules cover published fault levels, firm substation capacity and diversified demand.
The homepage opens its genome page, and it is a step in Journey B (Inside-the-Fence Sub-33kV Design & BoQ).
