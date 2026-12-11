#!/usr/bin/env bash
set -euo pipefail

root=/workspace
rtl="$root/trama/rtl"
runner="$root/scripts/openroad/run_openroad_case.sh"
sdc="$root/constraints/async_component_area_nangate.sdc"

export TRAMA_ORFS_DIE_AREA='0 0 120 120'
export TRAMA_ORFS_CORE_AREA='5 5 115 115'
for depth in 1 2 4 8; do
  TRAMA_ORFS_TOP_PARAMETERS="DEPTH $depth" \
    bash "$runner" "elastic_depth_$depth" async_elastic_buffer "$sdc" "$rtl/async_elastic_buffer.sv"
done
for fair in 0 1; do
  TRAMA_ORFS_TOP_PARAMETERS="FAIR $fair" \
    bash "$runner" "transactional_merge_$fair" async_merge2_transactional "$sdc" "$rtl/async_merge2_transactional.sv"
done
bash "$runner" testcpu_control_area testcpu_control "$sdc" "$rtl/testcpu_control.sv"
