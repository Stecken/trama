#!/usr/bin/env bash
set -euo pipefail

root=/workspace
runner="$root/scripts/openroad/run_openroad_case.sh"
rtl="$root/trama/rtl"
case "${1:-all}" in
  all|request|scalar|pair|sky130|sky130_guardband) target="${1:-all}" ;;
  *) echo 'expected all, request, scalar, pair, sky130 or sky130_guardband' >&2; exit 2 ;;
esac
if [[ "$target" == all || "$target" == request ]]; then
  bash "$runner" request_core testcpu_request_core "$root/constraints/testcpu_request_nangate.sdc" \
    "$rtl/testcpu_alu.sv" "$rtl/testcpu_step.sv" "$rtl/testcpu_memory.sv" "$rtl/testcpu_arch_state.sv" \
    "$rtl/testcpu_request_handshake.sv" "$rtl/testcpu_request_core.sv"
fi
if [[ "$target" == all || "$target" == scalar ]]; then
  TRAMA_ORFS_DIE_AREA='0 0 120 120' TRAMA_ORFS_CORE_AREA='5 5 115 115' \
    bash "$runner" scalar_dataflow scalar_dataflow_async "$root/constraints/scalar_dataflow_nangate.sdc" \
      "$root/build/scalar_dataflow/async_components.sv" "$root/build/scalar_dataflow/top.sv"
fi
if [[ "$target" == all || "$target" == pair ]]; then
  bash "$root/scripts/openroad/run_openroad_issue_pair.sh"
fi
if [[ "$target" == all || "$target" == sky130 ]]; then
  TRAMA_ORFS_PLATFORM=sky130hd TRAMA_ORFS_DIE_AREA='0 0 180 180' TRAMA_ORFS_CORE_AREA='10 10 170 170' \
    bash "$runner" scalar_sky130 scalar_dataflow_async "$root/constraints/scalar_dataflow_sky130.sdc" \
      "$root/build/scalar_dataflow/async_components.sv" "$root/build/scalar_dataflow/top.sv"
fi
if [[ "$target" == sky130_guardband ]]; then
  TRAMA_ORFS_PLATFORM=sky130hd TRAMA_ORFS_DIE_AREA='0 0 180 180' TRAMA_ORFS_CORE_AREA='10 10 170 170' \
    bash "$runner" scalar_sky130_guardband scalar_dataflow_async "$root/constraints/scalar_dataflow_sky130_guardband.sdc" \
      "$root/build/scalar_dataflow/async_components.sv" "$root/build/scalar_dataflow/top.sv"
fi
