#!/usr/bin/env bash
set -euo pipefail

runner=/workspace/scripts/openroad/run_openroad_case.sh
sdc=/workspace/constraints/async_component_area_nangate.sdc
rtl=/workspace/trama/rtl/async_elastic_buffer.sv
export TRAMA_ORFS_TOP_PARAMETERS='DEPTH 2'

TRAMA_ORFS_PLATFORM=nangate45 TRAMA_ORFS_DIE_AREA='0 0 96 96' TRAMA_ORFS_CORE_AREA='5 5 91 91' \
  bash "$runner" elastic_depth_2_compact async_elastic_buffer "$sdc" "$rtl"
TRAMA_ORFS_PLATFORM=sky130hd TRAMA_ORFS_DIE_AREA='0 0 160 160' TRAMA_ORFS_CORE_AREA='8 8 152 152' \
  bash "$runner" elastic_depth_2_sky130 async_elastic_buffer "$sdc" "$rtl"

export TRAMA_ORFS_VERILOG_DEFINE=TRAMA_ASIC_SR_CONTROL
TRAMA_ORFS_PLATFORM=nangate45 TRAMA_ORFS_DIE_AREA='0 0 96 96' TRAMA_ORFS_CORE_AREA='5 5 91 91' \
  bash "$runner" elastic_depth_2_sr async_elastic_buffer "$sdc" "$rtl"
TRAMA_ORFS_PLATFORM=sky130hd TRAMA_ORFS_DIE_AREA='0 0 160 160' TRAMA_ORFS_CORE_AREA='8 8 152 152' \
  bash "$runner" elastic_depth_2_sr_sky130 async_elastic_buffer "$sdc" "$rtl"

bash /workspace/scripts/openroad/run_openroad_drc.sh elastic_depth_2_compact elastic_depth_2_sky130 elastic_depth_2_sr elastic_depth_2_sr_sky130
for design in elastic_depth_2_compact elastic_depth_2_sr; do
  report="/work/measurements/$design"
  mkdir -p "$report"
  TRAMA_SDF_ONLY=1 TRAMA_RESULTS="/work/results/nangate45/$design/base" TRAMA_REPORT="$report" \
    /OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad -exit /workspace/scripts/openroad/openroad_measure.tcl \
    > "$report/openroad.log" 2>&1
done
