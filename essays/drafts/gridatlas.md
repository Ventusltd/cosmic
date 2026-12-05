---
title: What GridAtlas is and does
repo: gridatlas
status: draft — AI-assisted, awaiting owner approval
sources:
  - gridatlas/README.md (opening paragraphs: V9 compile, verify, publish; address/fly-to search)
  - GlobalGrid2050 homepage launch link "Open GridAtlas" -> https://ventusltd.github.io/gridatlas/atlas/ (build_graph.json journeys)
  - Explore Code synopses: atlas/releases/202608292311-atlas-v9/index.html, atlas/modules/202609012128-declared-connections.js, atlas/releases/202608291818-atlas-v9/202608291818-place-postcode-search.js
  - build_graph.json journeys: Journey A step "GridAtlas"
---
# What GridAtlas is and does

GridAtlas (Grid Atlas V9) is a browser map of UK electricity projects and the grid around them. Its README calls it the
standalone, evidence-gated successor to GlobalGrid Atlas V8: it compiles the official DESNZ REPD extract into typed
Parquet with DuckDB, checks it against the pinned V8 project and coordinate oracle, and publishes a browser registry with
official project addresses and postcodes. Its address and fly-to search covers project name, address, postcode, county,
planning authority and REPD reference, and never uses proximity to claim project identity or ownership. In the code,
atlas pages draw the 400kV, 275kV, 220kV and 132kV grid layers, map REPD projects and postcodes, and carry declared
400kV connection points. The GlobalGrid2050 homepage opens it at /gridatlas/atlas/, and it is the second step of
Journey A (Substation-to-Site Feasibility), after PipelineNews.
