# Drone View v2 clean-screen rules (read before you add a control)

Binding owner rules: UI v2 brief (2026-12-06 11:07), Grid Highway brief and addenda 7 and 8. The checks are in `test_pilot_v2_guard.py`; run it through `brun.sh` before you hand in. It is part of gate tier B.

1. **Nothing in the middle.** The centre of the screen (x 15-85 %, y 20-70 %) shows only the map and the reticle. The one exception is the arrival countdown ring.
2. **Five zones at rest.** These are the near-transparent HUD strip at the top, the see-through stick cluster (stick, forward/back, FAST), one category row, the thin edge ticker and the attribution line. Nothing else is on screen at rest.
3. **One row, at most five categories:** GO, VIEW, SUBS, GRID, MORE. A new feature becomes a row or chip inside one of their sheets. It never gets a new floating button.
4. **One sheet at a time.** Opening a category closes the one before it. Escape or the same category closes the sheet.
5. **See-through.** HUD surfaces have background alpha at most 0.25. The stick fill is at most 0.15, the knob at most 0.35 and the ring at most 2 px. Forward/back/FAST have alpha at most 0.25.
6. **44 px taps.** Every control at rest and every button in a sheet is at least 44x44 CSS px. Text links inside prose or the attribution are exempt.
7. **No duplicates.** No two controls share a name in one state. No command appears under two categories or both in a sheet and at rest.
8. **Short-lived exceptions only, from one list (`TRANSIENT` in the test), each with its lifetime:**
   - Arrival Now / Skip (or the ring), shown only while the 5 s countdown runs.
   - One previous/next node set, shown only after a jump while on a connected node.
   - A note, which hides itself within 5 s.
   - Elements marked `data-p-transient`, which never show at rest.
9. **Always dark, CARTO only.** The chrome and the sky stay dark in every view, and no view may switch to a light theme. A remembered light choice is not restored at start. VIEW offers no OpenStreetMap "Street" choice. Map styles are CARTO as GridAtlas offers them (addenda 7, 8; strict once WP13 lands).
10. **Honest words.** Data is illustrative public data, not live. An unknown value is shown as "unknown", never 0. Do not add new labels where a sheet row will do.
