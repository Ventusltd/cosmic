# Drone View: real-device matrix

Every cell is answered by a person holding that device, on the live link
(https://code.globalgrid2050.com/explore-code/pilot/). The agents' build machine cannot reach the live site, so no
cell here is ever filled by an agent there; the live workflow (pilot-live-smoke) adds machine evidence beside it,
never in place of it. Write each answer as one line in `device-results.csv`: `check` is a matrix check (M1 to M8) or a GO-NO-GO row (A1 to C11); `answer` is yes, no, or empty; `seconds` only where timed. An empty cell means not tested: it is
unknown, and unknown is not a pass. Never write "pass" by default.

## Must-have devices (each one blocks the release until all eight checks are Yes)

| # | Device | 1 | 2 (s) | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|---|
| D1 | **The owner's own iPhone, Safari, mobile data** (first, always) | | | | | | | | |
| D2 | iPhone, Safari, current iOS | | | | | | | | |
| D3 | iPhone, Safari, previous iOS | | | | | | | | |
| D4 | Small iPhone (SE size, 375 points wide), Safari | | | | | | | | |
| D5 | Android mid-range, Chrome | | | | | | | | |
| D6 | Android, Samsung Internet | | | | | | | | |
| D7 | iPad, Safari | | | | | | | | |
| D8 | Windows laptop, Chrome or Edge | | | | | | | | |
| D9 | Mac, Safari | | | | | | | | |

Should-have (record them; they do not block): Firefox desktop; Firefox on Android; an older low-memory Android;
Chrome on iPhone; a phone in landscape; a phone on a weak mobile signal; a phone in low-power mode.

## The eight checks (under a minute each)
1. **Opens and lines appear.** Open the link. Do grid lines and substations appear with no "Load failed" or "could not load"? (GO-NO-GO C1)
2. **Seconds to first lines.** From the tap on the link to the first grid line. Write the number, or leave it blank if you did not time it.
3. **Stick, release and FAST.** Push the stick, let go: does it stop and hold height within about a second? Hold FAST, let go: no climbing by itself? (B7, B8)
4. **GO jump.** GO, type a substation name, then a postcode. Does each end in a hover there? (B1, B5)
5. **Whole country and back.** Height rail up to all of Great Britain and back down, speed 0. Are the switched-on voltages there at every height? (A2, B2, B4)
6. **Arrival.** After a jump, does the countdown appear, and does moving the stick cancel it? (B23)
7. **Location.** Tap the location button: asked only now? Allow: "you are here" shown. Deny: "location unknown". (B26)
8. **Rotate and return.** Turn the device, switch to another app and back. Is the picture still there (no blank screen)?

Record with each device: model, OS version, browser version, network (mobile data, Wi-Fi, weak signal), tester
initials only (no names), time (UTC). The integrator fills the commit from LIVE-LOG by that time.

## What emulation did and did not cover
The automated suites run headless Chromium, and some WebKit, on Linux, against a local copy of the data, at phone
sizes such as 390 x 844 with touch turned on. That proves the code's layout, controls and drawing rules. It does not
prove: Safari on a real iPhone or iPad; Samsung Internet; real touch and thumb feel; the notch and the bottom bar;
mobile data speed and the real data hosts (CORS, redirects, certificates); phone memory, heat and frame rate;
going to the background and back. Only this matrix and the live workflow cover those.
