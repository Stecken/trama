#!/usr/bin/env bash
set -euo pipefail

rtl=/workspace/trama/rtl
out=/work/program_pair_area
yosys=/OpenROAD-flow-scripts/tools/install/yosys/bin/yosys
lib=/OpenROAD-flow-scripts/flow/platforms/nangate45/lib/NangateOpenCellLibrary_typical.lib
mkdir -p "$out"
"$yosys" -V > "$out/yosys-version.txt"
sha256sum "$lib" > "$out/liberty.sha256"
# The complete generated pipeline exercises FIFO and arbitration hardware
# which the single-issue CPUs do not instantiate.
graph=/workspace/build/async_graph_refinement/merged_counter
case "${1:-all}" in
  all) variants=(request baseline merged_counter) ;;
  request|baseline|merged_counter) variants=("$1") ;;
  *) echo 'expected all, request, baseline or merged_counter' >&2; exit 2 ;;
esac
for variant in "${variants[@]}"; do
  top=testcpu_program_pair
  read_rtl="read_verilog -sv $rtl/testcpu_alu.sv $rtl/testcpu_step.sv $rtl/testcpu_memory.sv $rtl/testcpu_arch_state.sv $rtl/testcpu_control.sv $rtl/testcpu_program_core.sv $rtl/testcpu_program_pair.sv"
  request=0
  if [[ "$variant" == request ]]; then request=1; fi
  parameters="chparam -set REQUEST_EDGE $request $top"
  if [[ "$variant" == merged_counter ]]; then
    top=trial_async
    read_rtl="read_verilog -sv -DTRAMA_ASIC_SR_CONTROL $graph/async_components.sv $graph/top.sv"
    parameters=""
  fi
  for view in hierarchy flat; do
    flatten=""
    if [[ "$view" == flat ]]; then flatten="-flatten"; fi
    dir="$out/${variant}_$view"
    mkdir -p "$dir"
    /usr/bin/time -f '%e %U %S %M' -o "$dir/time.txt" \
      "$yosys" -Q -T -ql "$dir/map.log" -p "
      $read_rtl
      $parameters
      synth -top $top -noabc $flatten
      dfflibmap -liberty $lib
      abc -liberty $lib
      clean
      tee -o $dir/stats.json stat -json -liberty $lib
    "
  done
done
