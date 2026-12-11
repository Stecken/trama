#!/usr/bin/env bash
set -euo pipefail

openroad=/OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad
base=/work/program_pair_sim
test -s "$base/report.json"
for profile in dense sparse burst; do
  for variant in request baseline; do
    dir="$base/$profile/$variant"
    mkdir -p "$dir"
    TRAMA_ACTIVITY="$base/$profile/activity_normalized.vcd" TRAMA_ACTIVITY_SCOPE="program_pair_tb/$variant" \
      TRAMA_REPORT="$dir" TRAMA_RESULTS="/work/results/nangate45/program_$variant/base" \
      "$openroad" -exit /workspace/scripts/openroad/openroad_measure.tcl > "$dir/openroad_power.log" 2>&1
    test -s "$dir/power.txt"
  done
done
