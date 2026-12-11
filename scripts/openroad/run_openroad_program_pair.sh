#!/usr/bin/env bash
set -euo pipefail

rtl=/workspace/trama/rtl
case "${1:-both}" in
  both) variants=(request baseline) ;;
  request|baseline) variants=("$1") ;;
  *) echo 'expected request, baseline or both' >&2; exit 2 ;;
esac
for variant in "${variants[@]}"; do
  request=0
  if [[ "$variant" == request ]]; then request=1; fi
  TRAMA_ORFS_TOP_PARAMETERS="REQUEST_EDGE $request" \
    bash /workspace/scripts/openroad/run_openroad_case.sh "program_$variant" testcpu_program_pair \
      /workspace/constraints/testcpu_program_pair_nangate.sdc \
      "$rtl/testcpu_alu.sv" "$rtl/testcpu_step.sv" "$rtl/testcpu_memory.sv" "$rtl/testcpu_arch_state.sv" \
      "$rtl/testcpu_control.sv" "$rtl/testcpu_program_core.sv" "$rtl/testcpu_program_pair.sv"
done
