#!/usr/bin/env bash
# Drone View pilot gate (review R8 item 1): the no-browser checks that must pass before the site is built and deployed.
# Run by the `pilot-gate` job in .github/workflows/explore-code.yml (build needs pilot-gate), and by hand:
#     tools/explore/live/pilot_gate.sh            # from the cosmic tree root, or any directory
# Needs: node, python3 with pytest. No browser, no Playwright, no network (target: under 2 minutes; about 15 s today).
# A red gate stops the build, so the last good site stays live (push, nightly and manual runs alike).
#
# The list lives here, not in the workflow, so adding a no-browser test needs no workflow change (workflow files need
# the owner's token). A test file is listed only if it runs without Playwright: whole files that never import it, and
# mixed files whose browser tests skip themselves when Playwright is absent (their static tests still run).
# Files marked optional are skipped while not yet in the tree; required ones fail the gate if missing.
set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
TH="$ROOT/tools/explore/theme"
LIVE="$ROOT/tools/explore/live"
PY="${PYTHON:-python3}"
cd "$ROOT" || exit 2

# required: in every tree from base/1 on
REQUIRED_TESTS="test_pilot_static.py test_pilot_geo.py test_pilot_bng.py test_pilot_graph.py test_theme.py test_pilot_release.py"
# optional: static tests of packages not merged yet (static part only; browser tests skip without Playwright)
# test_highway_rules.py: the owner's rules. Its browser rules (H0 to H21) skip themselves under PILOT_GATE=1; its
# no-browser rules (H22 onward) run the page's own code in node, about ten seconds. A rule whose package has not landed
# is an expected failure (xfail) and leaves the gate green; a BROKEN rule turns it red.
OPTIONAL_TESTS="test_pilot_stamp.py test_pilot_fuse.py test_highway_rules.py"

fail=0
step() { printf '\n== %s\n' "$*"; }
bad() { echo "::error::pilot gate: $*"; fail=1; }
t0=$(date +%s)

step "node --check (theme scripts and service worker)"
n=0
for f in "$TH"/pilot*.js "$TH"/gridnav-core.js "$TH"/gridnav-harness.js "$TH"/compass-glue.js "$TH"/sw.js; do
  [ -f "$f" ] || continue
  n=$((n + 1))
  node --check "$f" || bad "syntax error in ${f#$ROOT/}"
done
echo "$n files checked"
[ "$n" -gt 20 ] || bad "only $n theme scripts found under ${TH#$ROOT/}"

step "shared navigate core (test_gridnav_core.mjs)"
node "$TH/test_gridnav_core.mjs" || bad "test_gridnav_core.mjs"

step "shared pins, cosmic side (check_pins.py --local)"
"$PY" "$LIVE/check_pins.py" --local || bad "shared pins (tools/explore/live/shared_pins.json)"

step "no-browser theme tests (pytest)"
files=""
for t in $REQUIRED_TESTS; do
  if [ -f "$TH/$t" ]; then files="$files $TH/$t"; else bad "required test $t is missing"; fi
done
for t in $OPTIONAL_TESTS; do
  if [ -f "$TH/$t" ]; then files="$files $TH/$t"; else echo "optional $t not in this tree: skipped"; fi
done
# No browser even where Playwright is installed (a laptop): a stub package that refuses to import makes the browser
# tests of mixed files skip, exactly as on the CI runner, which has no Playwright.
NOPW="$(mktemp -d)"; mkdir -p "$NOPW/playwright"
echo 'raise ImportError("no browser in the pilot gate")' > "$NOPW/playwright/__init__.py"
# shellcheck disable=SC2086
PILOT_GATE=1 PYTHONPATH="$NOPW${PYTHONPATH:+:$PYTHONPATH}" "$PY" -m pytest -q -p no:cacheprovider -rfEsx $files || bad "theme tests"
rm -rf "$NOPW"

step "result"
echo "pilot gate took $(( $(date +%s) - t0 )) s"
if [ "$fail" -ne 0 ]; then
  echo "PILOT GATE RED: nothing is built or deployed; the last good site stays live."
  exit 1
fi
echo "PILOT GATE GREEN"
