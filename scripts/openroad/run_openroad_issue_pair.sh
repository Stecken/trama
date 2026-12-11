#!/usr/bin/env bash
set -euo pipefail

root=/workspace
case_runner="$root/scripts/openroad/run_openroad_case.sh"
sdc="$root/constraints/testcpu_issue_nangate.sdc"
sources=("$root/trama/rtl/testcpu_alu.sv" "$root/trama/rtl/testcpu_step.sv"
         "$root/trama/rtl/testcpu_memory.sv" "$root/trama/rtl/testcpu_arch_state.sv"
         "$root/trama/rtl/testcpu_asic_issue.sv")

case "${1:-both}" in
  request|baseline|both) target="${1:-both}" ;;
  *) echo 'expected request, baseline or both' >&2; exit 2 ;;
esac
if [[ "$target" != baseline ]]; then
  TRAMA_ORFS_TOP_PARAMETERS='REQUEST_EDGE 1' bash "$case_runner" issue_request testcpu_asic_issue "$sdc" "${sources[@]}"
fi
if [[ "$target" != request ]]; then
  TRAMA_ORFS_TOP_PARAMETERS='REQUEST_EDGE 0' bash "$case_runner" issue_baseline testcpu_asic_issue "$sdc" "${sources[@]}"
fi
