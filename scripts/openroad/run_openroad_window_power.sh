#!/usr/bin/env bash
set -euo pipefail

openroad=/OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad
for variant in request baseline; do
  for profile in dense sparse burst; do
    windows="/work/activity/$variant/$profile/windows"
    test -s "$windows/capture.json"
    for index in 0 1 2 3; do
      input="$windows/window_$index.vcd"
      report="$windows/window_$index"
      test -s "$input"
      mkdir -p "$report"
      TRAMA_ACTIVITY="$input" TRAMA_REPORT="$report" TRAMA_RESULTS="/work/results/nangate45/issue_$variant/base" \
        "$openroad" -exit /workspace/scripts/openroad/openroad_measure.tcl > "$report/openroad_power.log" 2>&1
    done
  done
done
