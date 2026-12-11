#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"
OUT_DIR=build/testcpu_program_ecp5
mkdir -p "$OUT_DIR"
SDF_TMP="$(mktemp)"
trap 'rm -f -- "$SDF_TMP"' EXIT

yosys -ql "$OUT_DIR/yosys.log" -p "
  read_verilog -sv build/testcpu_mixed/async_components.sv
  synth_ecp5 -top testcpu_program_core -json $OUT_DIR/core.json
  rename testcpu_program_core testcpu_program_ecp5_gate
  write_verilog -noattr $OUT_DIR/gate.v
"
nextpnr-ecp5 --85k --package CABGA381 --speed 6 --json "$OUT_DIR/core.json" \
  --textcfg "$OUT_DIR/core.config" --lpf-allow-unconstrained --freq 12 --seed 1 \
  --report "$OUT_DIR/route.json" --sdf "$SDF_TMP" --log "$OUT_DIR/route.log" --quiet
cp "$SDF_TMP" "$OUT_DIR/core.sdf"

python3 -c 'import json; from pathlib import Path; from trama.testcpu_layout import pack_testcpu_instruction
for instruction in json.loads(Path("examples/testcpu_mixed.inputs.json").read_text(encoding="utf-8"))["instrs"]:
    print(f"{pack_testcpu_instruction(instruction):015x}")' > "$OUT_DIR/mixed.hex"

cd "$OUT_DIR"
CELLS="$(yosys-config --datdir)/ecp5"
iverilog -g2012 -I "$CELLS" -s testcpu_program_ecp5_tb -o gate_simv \
  "$ROOT_DIR/build/testcpu_mixed/async_components.sv" gate.v \
  "$CELLS/common_sim.vh" "$CELLS/ccu2c_sim.vh" "$ROOT_DIR/tests/rtl/testcpu_program_ecp5_tb.sv"
vvp gate_simv | tee gate_equivalence.log
grep -q '^TESTCPU_ECP5_GATE_EQUIVALENCE_PASS ' gate_equivalence.log
test -s gate_equivalence.vcd
test -s core.config
test -s route.json
test -s core.sdf
