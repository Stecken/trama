#!/usr/bin/env bash
set -euo pipefail

flow=/OpenROAD-flow-scripts/flow
work=/work
cd "$flow"
designs=(request_core scalar_dataflow scalar_sky130 issue_request issue_baseline)
if (( $# > 0 )); then
  designs=("$@")
fi
for design in "${designs[@]}"; do
  [[ "$design" =~ ^[a-zA-Z_][a-zA-Z_0-9]*$ && -f "$work/config/$design.mk" ]]
  platform="$(awk '$1 == "export" && $2 == "PLATFORM" { print $4 }' "$work/config/$design.mk")"
  [[ "$platform" == nangate45 || "$platform" == sky130hd ]]
  make DESIGN_CONFIG="$work/config/$design.mk" WORK_HOME="$work" NUM_CORES=4 drc lvs \
    > "$work/transcripts/${design}_verification.log" 2>&1
  test -s "$work/reports/$platform/$design/base/6_drc.lyrdb"
  test -s "$work/results/$platform/$design/base/6_lvs.lvsdb"
done
