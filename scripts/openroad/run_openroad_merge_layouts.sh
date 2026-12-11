#!/usr/bin/env bash
set -euo pipefail
export TRAMA_ORFS_VERILOG_DEFINE=TRAMA_NANGATE45_MERGE_DELAY
export TRAMA_ORFS_DIE_AREA='0 0 80 80'
export TRAMA_ORFS_CORE_AREA='5 5 75 75'
for policy in left right fair; do
  case "$policy" in
    left) parameters='FAIR 0' ;;
    right) parameters='PREFER_RIGHT 1' ;;
    fair) parameters='FAIR 1' ;;
  esac
  design="merge_${policy}_delay"
  TRAMA_ORFS_TOP_PARAMETERS="$parameters" bash /workspace/scripts/openroad/run_openroad_case.sh \
    "$design" async_merge2_transactional /workspace/constraints/async_component_area_nangate.sdc \
    /workspace/trama/rtl/async_merge2_transactional.sv
done
bash /workspace/scripts/openroad/run_openroad_drc.sh merge_left_delay merge_right_delay merge_fair_delay
bash /workspace/scripts/openroad/run_openroad_measurements.sh merge_matched
