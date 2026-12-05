---
title: What PipelineNews is and does
repo: pipelinenews
status: draft — AI-assisted, awaiting owner approval
sources:
  - pipelinenews/README.md (opening, repository structure, news collection, Companies House, "Cable engines")
  - Explore Code synopses and achieves: releases/202609010719-v8-fast-candidate.html, releases/javascript/202609010719-v8-fast-runtime.js, releases/javascript/202608271329-atlas-v8-deep-link-cartridge.js, tools/intelligence/release_builder.py, news/bbc/sources.py
  - legislation/README.md ("Pipeline News presents the project register.")
  - build_graph.json journeys: Journey A step "PipelineNews"
---
# What PipelineNews is and does

PipelineNews presents the UK renewables project register with news. Its README describes a repository that keeps
source data, interface modules, immutable dated compilers, dated releases, architecture reports and build instructions
apart, and that consumes a pinned compact Companies House manifest from the companies repository. In the code, its
release pages list Renewable Energy Planning Database (REPD) projects, with solar and battery storage among them, with
filters by county and sorting, charts and CSV download of the filtered register rows; a release builder compiles each
timestamped release, and a BBC RSS collector keeps a feed inventory with request limits. A deep-link cartridge builds
links into the GridAtlas V8 map, and the README states that the repository decides which cable engine answers each
project. It is the first step of Journey A (Substation-to-Site Feasibility).
