---
title: What the Solar Electrical Topology Analysis Engine is and does
repo: solar-electrical-topology-analysis-engine-text-based
status: draft — AI-assisted, awaiting owner approval
sources:
  - solar-electrical-topology-analysis-engine-text-based/README.md (purpose paragraphs, "Initial scope", "Modelling principle", "Current public workbenches")
  - Explore Code synopses and achieves: index.html, v7-development/index.html, v8-leapfrog/index.html, v9-sandbox/index.html, v10-development/index.html
  - llms.txt "Start here": Pages root page https://ventusltd.github.io/solar-electrical-topology-analysis-engine-text-based/
---
# What the Solar Electrical Topology Analysis Engine is and does

The Solar Electrical Topology Analysis Engine is an open-source, text-based engine for modelling solar PV electrical
topology from physical geometry and electrical parameters. Its README sets out the question it tests: whether
conventional DC string design, based mainly on conductor resistance, voltage drop and current-carrying capacity, omits
electrical behaviour that matters in large systems. Physical inputs come first, in editable text rather than GIS:
module count and data, cable lengths, conductor material and cross-section, conductor spacing and frame bonding. The
engine derives resistance, inductance and capacitance, voltage drop, power loss and stored energy. Its published
browser workbenches model sequential and leapfrog string circuits, home-run cables, module leads and connectors, MPPT
allocation and inverter distances derived from geometry, ending in the Solar DC Topology Studio.
