# Drone View: go or no-go before the tester link goes out

This decides whether a release of Drone View (https://code.globalgrid2050.com/explore-code/pilot/) may go to testers.
Drone View is an illustrative network model built from public data. It is not live and not a connection study.

## How to use it
- Answer every row **Yes**, **No**, or leave it blank. Blank means **unknown**. Unknown is not a pass.
- **One No or one unknown stops the release.** The only way past a row is the owner's written acceptance of that one
  row, with the time, written in `device-results.csv` (note column: "accepted by owner, <time>").
- Answer on the release itself: write the time; the integrator matches the time to the commit in LIVE-LOG.
  "Last seen" says how the row stood on the live build (1b975ca) in the owner's recordings of 6 December. It is history, not an answer.
- Rows are ordered by what the owner complained about most recently and most strongly, not by part of the app.
- Who answers: **P** a person on a real phone (the owner's own iPhone first); **O** the owner himself; **W** the GitHub
  Actions workflow; **I** the integrator (LIVE-LOG read-back); **G** the automated gate run before the push.
  The agents' build machine cannot reach the live site. No row is ever answered "checked live" by an agent there.
- "Test" names the automated test that covers the row and where it is today: `live` = in the live tree (1b975ca);
  `train 4` = in the train 3 tree (wp01/train3) and every tree cut from it, not yet pushed; `pkg/X` = on a package
  branch, not yet in a train. "No browser" tests run the page's own code in node and need no phone and no browser slot:
  `python3 -m pytest -q $(python3 tools/explore/theme/test_highway_rules.py nobrowser)`. In that test a failure reads
  EXPECTED (its package has not landed) or BROKEN; for this checklist both mean the row is not yet Yes.
  A test passing here is evidence for the code with a local copy of the data, never for the live hosts.
  "By hand only" means no automated test covers it.
- Addendum numbers refer to the owner's brief (briefs/OWNER-BRIEF-WITH-ADDENDA.md in the Neural Link repository; addenda 1 to 4 in the Grid Highway brief).

## A. The same journey in both apps (addendum 23: when in doubt, do the same test in GridAtlas)
Same phone, same network, same hour. Start a stopwatch on the tap that opens each link. GridAtlas's result is the bar.

| # | Question (what to tap, what to expect) | Rule | Who | Test | Last seen |
|---|---|---|---|---|---|
| A1 | GridAtlas: open gridatlas.globalgrid2050.com, tap GRID and SUBS. Do 400, 275, 132 and 66 kV lines and the white substation dots cover the whole country? Write the seconds. | 23 | P | By hand only | Yes, rec. G |
| A2 | Drone View: open the link, GRID > Layers, switch on 400, 275, 132, 66 kV and substations, pull the height rail up until all of Great Britain shows. Are all four voltage colours and the substation dots there? Write the seconds. | 23, 21 | P | `test_highway_rules.py::test_h13_four_voltages_every_height` (train 4) | No: 132 kV gone by 13 km, rec. F |
| A3 | In both apps, switch the base to satellite (GridAtlas basemap; Drone View VIEW > Satellite). Are the lines and dots still drawn over the imagery? | 23, 8 | P | `test_pilot_view.py::test_fresh_profile_satellite_one_control_and_choice_sticks` (train 4) | Yes in both |
| A4 | In both apps, go down to one industrial estate (GridAtlas: pinch; Drone View: rail down, or tap the ground > Fly here). Are the 132 kV lines sharp over the roofs, with the substations as dots? Write the seconds. | 23 | P | By hand only | Unknown |
| A5 | On the way down in either app, did anything that was switched on disappear at any step? (Yes here means **No-go**.) | 23, 21 | P | By hand only | Drone View: yes, it did (rec. F) |
| A6 | Write both totals. Is Drone View's total at or under GridAtlas's total (the owner's GridAtlas take: about 17 s)? | 23 | P | `test_highway_rules.py::test_h34_the_same_journey_is_tested_in_gridatlas_side_by_side` (no browser; pkg/A8) names the side-by-side test once lane A9 has written it; by hand until then | Unknown |

## B. The owner's complaints, newest and strongest first

| # | Question (what to tap, what to expect) | Rule | Who | Test | Last seen |
|---|---|---|---|---|---|
| B1 | From the whole-country view, tap a substation, read the card, press Fly here. Do you arrive in a hover over it, with the picture moving the whole way? Write the seconds. | 22 | P | `test_highway_rules.py::test_h24_fly_here_from_the_whole_country_view_arrives_with_the_picture_moving` (no browser; pkg/A8); `test_pilot_hyperjump.py::test_51_miles_climbs_goes_supersonic_and_hovers` (live) covers the developer jump in a browser | No: no arrival after 16 s, rec. F |
| B2 | Switch on 132 kV, then raise the rail from a hover to the whole country. Is 132 kV visible at every height (thinner is fine), or does its layer row say in words why not? | 21 | P | `test_highway_rules.py::test_h26_a_switched_on_layer_is_drawn_at_every_height` (no browser; pkg/A8); `test_highway_rules.py::test_h13_four_voltages_every_height` (train 4); `test_pilot_wide_kinds.py` planned (B11) | No: screenshot at 302,973 m |
| B3 | Same climb with substations, UKPN secondaries and REPD sites on. Is each one still visible at every height, as dots or a faint cloud? | 21, 2, 3 | P | `test_highway_rules.py::test_h14_ukpn_cloud_unknown_never_zero`, `::test_h15_landmarks` (train 4) | Unknown |
| B4 | From a hover, use only the height rail: up to the whole country and back down. Does speed read 0 the whole time, about 15 s each way? | 20 rec. E | P | `test_highway_rules.py::test_h25_rail_fly_here_and_turning_on_the_spot_keep_working` (no browser; pkg/A8); `test_pilot_stick.py::test_rail_climbs_and_descends` (live); `test_pilot_law.mjs` (pkg/N1) | Yes, rec. E |
| B5 | Tap the ground, read the card, press Fly here. Does it end in a hover, speed 0, over the point you tapped? | 20 rec. E | P | `test_highway_rules.py::test_h25_rail_fly_here_and_turning_on_the_spot_keep_working` (no browser; pkg/A8); `test_pilot_flyhere.py::test_phone_tap_chip_holds_still_and_fly_here_flies_to_the_tapped_point` (live) | Yes, rec. E |
| B6 | In a hover, turn a full circle on the spot. Do position and height stay put? | 20 rec. E | P | `test_highway_rules.py::test_h25_rail_fly_here_and_turning_on_the_spot_keep_working` (no browser; pkg/A8); `test_pilot_stick.py::test_turn_left_and_right` (live); `test_pilot_law.mjs` (pkg/N1) | Yes, rec. E |
| B7 | Low down, push the stick fully forward, then let go. Does speed reach 0 and height hold within about a second? | 19 ("Can't stop") | P | `test_highway_rules.py::test_h22_release_means_hover` (no browser; pkg/A8); `test_pilot_stick.py::test_release_settles_to_a_hover_in_stated_time_height_held` (pkg/WP28); `test_pilot_law.mjs` (pkg/N1) | No: 504 km/h held, rec. C |
| B8 | Hold FAST, then let go of it and the stick. Does the boost end, with no climbing by itself and no speed kept? | 19 | P | `test_highway_rules.py::test_h23_fast_never_flies_by_itself_and_he_can_inch` (no browser; pkg/A8); `test_pilot_stick.py::test_fast_off_settles_to_a_hover` (pkg/WP28); `test_pilot_law.mjs` (pkg/N1) | No: climbed to 51 km, rec. A |
| B9 | After climbing high, is there one obvious control that brings you back down to where you started? | 19 | P | `test_pilot_pose.py::test_back_down_returns_to_where_the_climb_began` (pkg/B04) | No, rec. A |
| B10 | At about 100 m, give the stick a small push. Do you move slowly, a speed that grows with the push, not hundreds of km/h at once? | 19, 9 | P | `test_highway_rules.py::test_h23_fast_never_flies_by_itself_and_he_can_inch` (no browser; pkg/A8); `test_pilot_law.mjs` (pkg/N1) | No: 228 then 470 km/h, rec. B |
| B11 | GRID > Find, tap a substation. Does the sheet get out of the way so the whole flight can be seen? | 19 | P | `test_pilot_v2_guard.py::test_g8_after_a_jump_only_listed_exceptions` (train 4); `test_highway_rules.py::test_h36_a_flight_is_not_hidden_and_the_arrival_is_not_cryptic` (no browser; pkg/A8) | No: sheet stayed open, rec. B |
| B12 | On arrival at a substation, is its name drawn once (not two or four labels)? | 19 rec. C | P | By hand only | No: four labels, rec. C |
| B13 | In a hover at about 180 m, face west. Is the satellite ground lit out to the horizon, or the dark wire ground beyond it showing the grid (not an empty black screen)? | RELAY-1812 | P | `test_pilot_tiles.py::test_browser_ground_matches_base` (pkg/B06) | No, rec. E |
| B14 | Near London, do small substations show names where they have one, and nothing where not (no EPN-S or LPN-S codes as labels)? | RELAY-1812 | P | `test_highway_rules.py::test_h29_an_identifier_is_never_used_as_a_label` (no browser; pkg/A8) | No, rec. E and F |
| B15 | Fly low along a 400 kV line in open country, then over central London. Do towers stand only on lines mapped as overhead, and none over London's tunnels? | 5, 16, 19 | P | `test_highway_rules.py::test_h28_towers_only_on_sections_mapped_overhead_and_cables_never_animated` (no browser; pkg/A8); `test_highway_rules.py::test_h18_no_tower_where_none_mapped` (train 4); `test_pilot_lines3d.py::test_places_layer_has_no_assumed_towers_static` (train 4) | No: flat ribbon, wavy shapes, rec. B and C |
| B16 | Find an underground cable section. Is it drawn as a still line in its voltage colour, with nothing standing up or moving on it? Tap it: does the card say "overhead or underground: not recorded" where the data is silent? | 17, 18, 5 | P | `test_highway_rules.py::test_h28_towers_only_on_sections_mapped_overhead_and_cables_never_animated` (no browser; pkg/A8); `test_pilot_release.py::test_r18b_line_card_says_not_recorded` (train 4, expected to fail until WP15) | Unknown |
| B17 | Wherever a straight line between two assets is shown without a mapped route, is it labelled "straight-line estimate, not a route", with no towers? (None shown counts as Yes.) | 18 | P | `test_highway_rules.py::test_h33_a_straight_line_estimate_says_it_is_an_estimate` (no browser; pkg/A8) | Unknown |
| B18 | Open the link fresh. Does it open on satellite near you, dark wire to the horizon, dark sky and dark controls? | 4, 7, 8 | P | `test_highway_rules.py::test_h0_default_satellite_near_wire_far` (train 4) | Yes, 16:05 screenshot |
| B19 | Tap through every VIEW choice. Do the controls, sky and bare ground stay dark in every one? | 7 | P | `test_highway_rules.py::test_h27_always_dark_and_never_a_light_start` (no browser; pkg/A8); `test_pilot_view.py::test_always_dark_in_every_view_and_style`; `test_pilot_v2_guard.py::test_g10_chrome_always_dark` (train 4) | No at 16:03, not rechecked |
| B20 | VIEW > Map. Is it the CARTO dark map with a CARTO credit, light CARTO only as a comparison, and no OpenStreetMap street style? | 6, 8 | P | `test_pilot_view.py::test_map_styles_credits_url_and_no_light_restore`; `test_highway_rules.py::test_h20_map_is_carto_with_credit` (train 4) | No at 16:03, not rechecked |
| B21 | Leave the app on a light Map style, close it, open the link again. Does it come back on satellite? | 7, 8 | P | `test_highway_rules.py::test_h27_always_dark_and_never_a_light_start` (no browser; pkg/A8); `test_pilot_view.py::test_migration_and_url_rules` (train 4) | No at 16:03, not rechecked |
| B22 | Over central London, switch every GRID row off. Is there no line and no tower left on screen? | 5 | P | `test_pilot_gridoff.py::test_grid_off_draws_nothing_of_the_grid` (pkg/B08); `test_pilot_lines3d.py::test_places_layer_obeys_grid_toggles_over_london` (train 4) | No at 15:45, not rechecked |
| B23 | Fly somewhere and arrive. Is there no LiDAR during the flight, and after arrival a 5 second countdown you can skip or cancel by moving? | 1, 4 | P | `test_pilot_view.py::test_no_lidar_in_flight`; `test_pilot_arrival.py::test_cancel_on_jump_move_and_skip_wastes_nothing` (train 4) | Unknown |
| B24 | GO > Landmarks > Cleve Hill. Does it arrive on satellite with a card naming the project, its MW, status and REPD credit? | 3 | P | `test_highway_rules.py::test_h15_landmarks` (train 4); `test_pilot_landmarks.py` (pkg/WP16) | Unknown |
| B25 | Tap any substation card. Does it say it is an illustrative public-data model, not live, and is that line one tap away at every height? | brief | P | `test_highway_rules.py::test_h7_honesty_and_wording` (train 4) | Card yes, rec. F |
| B26 | Tap the location button. Is permission asked only then (never on opening), and does denying it show "location unknown"? | 1 | P | `test_highway_rules.py::test_h11_gps` (train 4) | Unknown |
| B27 | Tap "Open in GridAtlas (2D)". Does GridAtlas open at the same place and zoom? | brief, 20 | P | `test_highway_rules.py::test_h6_handoff` (train 4); `test_highway_rules.py::test_h32_the_way_out_to_gridatlas_and_the_way_back` (no browser; pkg/A8) | Unknown |

## C. Release conditions (the link to testers)

| # | Question and evidence | Who | Test | Last seen |
|---|---|---|---|---|
| C1 | On mobile data, no row anywhere says "Load failed", "could not load" or "Not loaded yet": 400, 275, 132, 66 kV, substations, UKPN secondaries, REPD, lightning. | P | `smoke_live.py` (pkg/WP06) through W | Lines yes 15:45; REPD "Not loaded yet" 17:48 |
| C2 | The live smoke workflow "pilot-live-smoke" is green on Chromium and WebKit for the deployed commit. Evidence: the run URL and its table of data requests (host, status, bytes, features). | W | `smoke_live.py` (pkg/WP06), `pilot-live-smoke.yml` (pkg/WP07) | Unknown: workflow not on main |
| C3 | The live site serves the pushed commit. Evidence: a LIVE-LOG line with the time (a file read-back proves text only, not drawing). | I | `readback.sh` | Yes for 1b975ca, 17:29Z |
| C4 | The "explore-code" deploy run is green, its "Data hosts answer" step green. Evidence: run URL. | W | `check_hosts.py` (pkg/WP07) | Unknown: step not applied |
| C5 | GridAtlas on gridatlas.globalgrid2050.com: switch on Lightning, tap a REPD row, switch on Offtakers. Do both load? | P | GridAtlas PR browser test (#171, #172, not merged) | No: "Load failed" |
| C6 | The owner-rules table on the pushed tree: every rule passes, or each failure is accepted by the owner in writing. | G | `test_highway_rules.py` (train 4) | No: 6 pass, 6 xfail, 10 fail on base/1 |
| C7 | Rollback ready: the last good commit is written in LIVE-LOG, and ROLLBACK.md's rehearsal record exists. | I | By hand only | Rehearsed 15:50Z on a scratch branch |
| C8 | Every must-have row of DEVICE-MATRIX.md has all eight checks answered, none blank, none No. | P | By hand only | Unknown |
| C9 | A test report sent through the feedback form reaches the owner. | O | By hand only | Unknown |
| C10 | A known-issues list is written and linked from the tester guide. | I | By hand only | Unknown |
| C11 | Last, the owner does A1 to A6 and B1 to B7 on his own iPhone on mobile data, and writes the time. | O | By hand only | Unknown |

## Then
Send to 10 testers first. Wait one hour with the live watch green and no blocker reported. Then send to the rest.
