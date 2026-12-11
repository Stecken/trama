#!/usr/bin/env bash
set -euo pipefail

openroad=/OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad
work=/work
target="${1:-all}"
case "$target" in
  all|timing|power|sweep|program_sweep|program_outputs|merge|merge_matched) ;;
  *) echo 'expected all, timing, power, sweep, program_sweep, program_outputs, merge or merge_matched' >&2; exit 2 ;;
esac
if [[ "$target" == program_outputs ]]; then
  for variant in request baseline; do
    report="$work/measurements/program_$variant/pc_outputs"
    mkdir -p "$report"
    TRAMA_PC_TIMING=1 TRAMA_RESULTS="$work/results/nangate45/program_$variant/base" TRAMA_REPORT="$report" \
      "$openroad" -exit /workspace/scripts/openroad/openroad_measure.tcl > "$report/openroad.log" 2>&1
  done
fi
if [[ "$target" == merge || "$target" == merge_matched ]]; then
  designs=(transactional_merge_0 transactional_merge_1)
  if [[ "$target" == merge_matched ]]; then designs=(merge_left_delay merge_right_delay merge_fair_delay); fi
  for design in "${designs[@]}"; do
    report="$work/measurements/$design"
    mkdir -p "$report"
    TRAMA_SDF_ONLY=1 TRAMA_RESULTS="$work/results/nangate45/$design/base" TRAMA_REPORT="$report" \
      "$openroad" -exit /workspace/scripts/openroad/openroad_measure.tcl > "$report/openroad.log" 2>&1
    test -s "$report/routed.sdf"
  done
fi
if [[ "$target" == all || "$target" == timing ]]; then
  report="$work/measurements/request_core"
  mkdir -p "$report"
  TRAMA_RESULTS="$work/results/nangate45/request_core/base" TRAMA_REPORT="$report" \
    "$openroad" -exit /workspace/scripts/openroad/openroad_measure.tcl > "$report/openroad.log" 2>&1
  report="$work/measurements/scalar_dataflow"
  mkdir -p "$report"
  TRAMA_BUNDLED=1 TRAMA_RESULTS="$work/results/nangate45/scalar_dataflow/base" TRAMA_REPORT="$report" \
    "$openroad" -exit /workspace/scripts/openroad/openroad_measure.tcl > "$report/openroad.log" 2>&1
fi
if [[ "$target" == all || "$target" == power ]]; then
  for variant in request baseline; do
    for pattern in dense sparse burst; do
      report="$work/activity/$variant/$pattern"
      test -s "$report/activity_normalized.vcd"
      TRAMA_ACTIVITY="$report/activity_normalized.vcd" TRAMA_REPORT="$report" \
        TRAMA_RESULTS="$work/results/nangate45/issue_$variant/base" \
        "$openroad" -exit /workspace/scripts/openroad/openroad_measure.tcl > "$report/openroad_power.log" 2>&1
    done
  done
fi
if [[ "$target" == all || "$target" == sweep || "$target" == program_sweep ]]; then
  prefix=issue
  variants=(request baseline)
  periods=(50 35 30 29 28 25 20 15 12 10 8 7 6)
  if [[ "$target" == program_sweep ]]; then
    prefix=program
    periods=(50 35 30 29 28 25 20 16 12 10 9 8.55 8.5 8 7 6 5)
    case "${2:-both}" in
      both) ;;
      request|baseline) variants=("$2") ;;
      *) echo 'expected request, baseline or both' >&2; exit 2 ;;
    esac
    if (( $# > 2 )); then
      periods=("${@:3}")
      for period in "${periods[@]}"; do
        [[ "$period" =~ ^[0-9]+(\.[0-9]+)?$ ]] || { echo 'expected numeric periods in ns' >&2; exit 2; }
      done
    fi
  fi
  for variant in "${variants[@]}"; do
    report="$work/measurements/${prefix}_$variant/sweep"
    mkdir -p "$report"
    for period in "${periods[@]}"; do
      TRAMA_PERIOD_NS="$period" TRAMA_REPORT="$report" TRAMA_RESULTS="$work/results/nangate45/${prefix}_$variant/base" \
        "$openroad" -exit /workspace/scripts/openroad/openroad_measure.tcl > "$report/period_$period.log" 2>&1
    done
  done
fi
