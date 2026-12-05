---
title: What SatNav is and does
repo: satnav
status: draft — AI-assisted, awaiting owner approval
sources:
  - satnav/README.md ("On Road and Off Road Grid Navigation- Subs, Projects, Powerlines, Open Source")
  - satnav/scope/index.html (headings and launch cards; published at https://ventusltd.github.io/satnav/scope/)
  - Explore Code synopsis and achieves: scope/index.html, preview/.../nav/compass.mjs (fixQuality)
  - build_graph.json journeys: Journey C step "SatNav"
---
# What SatNav is and does

SatNav is on-road and off-road navigation to grid assets: substations, projects and powerlines, as open source. Its
public scope page describes mobile location awareness for UK electricity infrastructure and is marked as a development
preview. The part available for testing is a GPS field compass: live position and accuracy, straight-line distance and
true bearing to a selected destination, with the location kept on the device; its code grades the quality of each
location fix. Destination selection through GridAtlas and positioning against a selected transmission line are listed
as in development and not yet available. The page states that the compass is north-up rather than turn-by-turn, and
that a mapped point or line does not establish permission to enter land. SatNav is the routing step of Journey C
(Farm-Gate Off-Road Field Routing).
