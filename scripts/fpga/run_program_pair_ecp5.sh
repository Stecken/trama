#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$root"
out=build/program_pair_ecp5
mkdir -p "$out"
rm -f -- "$out/report.json"
sources="trama/rtl/testcpu_alu.sv trama/rtl/testcpu_step.sv trama/rtl/testcpu_memory.sv trama/rtl/testcpu_arch_state.sv trama/rtl/testcpu_control.sv trama/rtl/testcpu_program_core.sv trama/rtl/testcpu_program_pair.sv"
for variant in request baseline; do
  request=0
  if [[ "$variant" == request ]]; then request=1; fi
  dir="$out/$variant"
  mkdir -p "$dir"
  yosys -ql "$dir/yosys.log" -p "
    read_verilog -sv $sources
    chparam -set REQUEST_EDGE $request testcpu_program_pair
    synth_ecp5 -top testcpu_program_pair -json $dir/core.json
    rename testcpu_program_pair mapped_$variant
    write_verilog -noattr $dir/gate.v
  "
  nextpnr-ecp5 --85k --package CABGA381 --speed 6 --json "$dir/core.json" \
    --textcfg "$dir/core.config" --lpf-allow-unconstrained --freq 12 --seed 1 \
    --report "$dir/route.json" --log "$dir/route.log" --quiet
done

python3 scripts/rtl/check_program_pair.py "$out"
