# Rapid-ship swarm (2026-12-05) — implement the top-10 next-wave priorities

Priorities (coordinator list): 1 phone basics (no sideways scroll, 16px inputs, 44px taps, focus rings, reduced motion, one-column dl.v); 2 search survives real networks (self-host DuckDB files in the Pages artifact, size notice, progress, fallback to Words/Topics); 3 fun on the first screen (play cards, fold build notes, move build_graph.json link out of nav); 4 visualiser on phones (galaxy default, collapsed legend, clear panel on view change, zoom to matches, fix "Topic: none" 404, loading bar); 5 publish the built extras; 6 cleaned view by default (clean manifest, set-aside one tap away with reasons); 8 adopt winning translation rules (bigbang + laws) only if better and invented()==0; 9 cockpit layers (theme inject: play/ide/seethrough/pilot/periodic).
Hardening = new GENERATOR versions, not copies: bump a GENERATOR_VERSION constant + CHANGELOG entry in tools/explore/CHANGELOG.md; keep every existing CLI flag and output path working; every new step must be optional and fail-safe in CI (missing input -> warning + skip, never a broken site).
Inputs for translation: file names, folder names, repo names, README (scored), code, links, plus the experiments (lab communities/wafer/drift, identity, clean manifest, periodic, laws).
CPU is scarce (2 cores shared by ~20 agents): use small samples (--repos/--limit flags or fixture graphs) for your own tests; only the SHIP agent runs full builds.
Ownership:
- SWARM-BUILD: build.py, test_build.py (priorities 1, 2, 3, 6 page side, CORE descriptors from /tmp/vk/11/*/ABOUT.md)
- SWARM-VISUAL: visualise.py, visual/*, test_visualise.py (priority 4 + new colour/overlay modes from lab: community, drift, wafer, clarity group, periodic element, laws)
- SWARM-SHIP: ship.py (one command: build -> clean -> extras -> theme inject -> periodic feed -> verify), test_ship.py, /tmp/vk/swarm/workflow.yml (proposed explore-code.yml), full builds into /tmp/ship/
- SWARM-WORDS (when a slot frees): describe.py, test_describe.py (priority 8)
- SWARM-SHOW (when a slot frees): tools/explore/presentations/ (guided "story mode" presentations of the most promising experiments)
Others still own: extras.py (CONDUIT-72), theme/* (bonus A/B, See Through), clean/* (PRISM-23 rules; read-only now), periodic/*, bigbang/*, laws/*, chess/*, repokuiper/*, translator/*, lab/*, verify/* (verifier).
Coordinate via the Neural Link (/tmp/vk/neural/README.md); pick your own code name. Do NOT commit — the coordinator commits after the SHIP agent's full build and the verifier pass.
