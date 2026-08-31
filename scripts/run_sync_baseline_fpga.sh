#!/usr/bin/env bash
set -eu

BASELINE_DIR="${1:-build/testcpu_baseline}"
cd "$BASELINE_DIR"
export TMP="${TRAMA_EDA_TMPDIR:-/tmp}"
export TEMP="$TMP"
export TMPDIR="$TMP"

yosys -ql sync_baseline_fpga_yosys.log -p 'read_verilog -sv sync_baseline.sv sync_baseline_fpga.sv; synth_ice40 -top trama_sync_fpga -json sync_baseline_fpga.json'
nextpnr-ice40 --hx8k --package ct256 --json sync_baseline_fpga.json --asc sync_baseline_fpga.asc --pcf /dev/null --pcf-allow-unconstrained --freq 12 --report sync_baseline_fpga_report.json
icepack sync_baseline_fpga.asc sync_baseline_fpga.bin

test -s sync_baseline_fpga.json
test -s sync_baseline_fpga.asc
test -s sync_baseline_fpga_report.json
test -s sync_baseline_fpga.bin
