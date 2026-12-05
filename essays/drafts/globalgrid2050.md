---
title: What GlobalGrid2050 is and does
repo: globalgrid2050
status: draft — AI-assisted, awaiting owner approval
sources:
  - globalgrid2050/README.md ("System Architecture", "Core Dependencies", "Primary Modules")
  - GlobalGrid2050 homepage launch links into the repository (build_graph.json journeys: "Open Pipeline News", "Open Solar Design Studio", "Open the Kuiper editions")
  - Explore Code synopses: repd_grid_atlasv8/index.html, uk_renewables_pipeline/dashboard.html, cable_geometry/index.html, solar-bess-topology-v3/index.html
  - build_graph.json journeys: Journey A (PipelineNews), Journey B (Solar Design Studio), Journey D (Kuiper Editions)
---
# What GlobalGrid2050 is and does

GlobalGrid2050 is the static website at globalgrid2050.com, deployed through GitHub Pages. Its README describes
client-side data processing that delivers geospatial intelligence and parametric cost estimates without backend
latency, using Leaflet for maps, Proj4js for OSGB36 to WGS84 coordinate transformation, PapaParse for government CSV
datasets and DataTables for filtering and search. Its primary modules are geospatial energy atlases built from the
Renewable Energy Planning Database (onshore wind, large-scale solar and battery storage maps among them), engineering
and procurement estimators such as a 33 kV DAP price estimator and an LV AC and DC cables estimator, and a technical
knowledge base. In the code, pages draw grid layers from 132kV to 400kV, the UK renewables pipeline dashboard, a cable
geometry visualiser and solar and BESS single-line diagram sandboxes. Homepage launch links place its pages in
Journeys A, B and D.
