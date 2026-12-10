#!/usr/bin/env bash
set -euo pipefail

openroad=/OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad
work=/work
target="${1:-all}"
case "$target" in
  all|timing|power|sweep) ;;
  *) echo 'expected all, timing, power or sweep' >&2; exit 2 ;;
esac
if [[ "$target" == all || "$target" == timing ]]; then
  report="$work/measurements/request_core"
  mkdir -p "$report"
  TRAMA_RESULTS="$work/results/nangate45/request_core/base" TRAMA_REPORT="$report" \
    "$openroad" -exit /workspace/scripts/openroad_measure.tcl > "$report/openroad.log" 2>&1
  report="$work/measurements/scalar_dataflow"
  mkdir -p "$report"
  TRAMA_BUNDLED=1 TRAMA_RESULTS="$work/results/nangate45/scalar_dataflow/base" TRAMA_REPORT="$report" \
    "$openroad" -exit /workspace/scripts/openroad_measure.tcl > "$report/openroad.log" 2>&1
fi
if [[ "$target" == all || "$target" == power ]]; then
  for variant in request baseline; do
    for pattern in dense sparse burst; do
      report="$work/activity/$variant/$pattern"
      test -s "$report/activity_normalized.vcd"
      TRAMA_ACTIVITY="$report/activity_normalized.vcd" TRAMA_REPORT="$report" \
        TRAMA_RESULTS="$work/results/nangate45/issue_$variant/base" \
        "$openroad" -exit /workspace/scripts/openroad_measure.tcl > "$report/openroad_power.log" 2>&1
    done
  done
fi
if [[ "$target" == all || "$target" == sweep ]]; then
  for variant in request baseline; do
    report="$work/measurements/issue_$variant/sweep"
    mkdir -p "$report"
    for period in 50 35 30 29 28 25 20 15 12 10 8 7 6; do
      TRAMA_PERIOD_NS="$period" TRAMA_REPORT="$report" TRAMA_RESULTS="$work/results/nangate45/issue_$variant/base" \
        "$openroad" -exit /workspace/scripts/openroad_measure.tcl > "$report/period_$period.log" 2>&1
    done
  done
fi
