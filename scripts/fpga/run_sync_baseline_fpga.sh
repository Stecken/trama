#!/usr/bin/env bash
set -euo pipefail

BASELINE_DIR="${1:-build/testcpu_baseline}"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PCF="$ROOT_DIR/tests/rtl/testcpu_sync_hx8k.pcf"
cd "$BASELINE_DIR"
export TMP="${TRAMA_EDA_TMPDIR:-/tmp}"
export TEMP="$TMP"
export TMPDIR="$TMP"

yosys -ql sync_baseline_fpga_yosys.log -p 'read_verilog -sv sync_baseline.sv sync_baseline_fpga.sv; synth_ice40 -top trama_sync_fpga -json sync_baseline_fpga.json; rename trama_sync_fpga trama_sync_fpga_gate; write_verilog -noattr sync_baseline_fpga_gate.v'
nextpnr-ice40 --hx8k --package ct256 --json sync_baseline_fpga.json --asc sync_baseline_fpga.asc --pcf "$PCF" --freq 12 --seed 1 --report sync_baseline_fpga_report.json
icepack sync_baseline_fpga.asc sync_baseline_fpga.bin
icebox_vlog -s -c -d ct256 -p "$PCF" -n trama_sync_fpga_routed sync_baseline_fpga.asc \
  | python3 "$ROOT_DIR/scripts/fpga/normalize_icebox_ports.py" > sync_baseline_fpga_routed.v

iverilog -g2012 -s testcpu_sync_fpga_equivalence_tb -o sync_baseline_fpga_simv \
  sync_baseline.sv sync_baseline_fpga.sv sync_baseline_fpga_gate.v sync_baseline_fpga_routed.v \
  "$(yosys-config --datdir)/ice40/cells_sim.v" "$ROOT_DIR/tests/rtl/testcpu_sync_fpga_equivalence_tb.sv"
vvp sync_baseline_fpga_simv | tee sync_baseline_fpga_equivalence.log
grep -q '^SYNC_BASELINE_FPGA_EQUIVALENCE_PASS ' sync_baseline_fpga_equivalence.log

test -s sync_baseline_fpga.json
test -s sync_baseline_fpga.asc
test -s sync_baseline_fpga_report.json
test -s sync_baseline_fpga.bin
test -s sync_baseline_fpga_equivalence.vcd
