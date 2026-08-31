#!/usr/bin/env bash
set -eu

OUT_DIR="${1:-build/testcpu}"
cd "$OUT_DIR"
export TMP="${TRAMA_EDA_TMPDIR:-/tmp}"
export TEMP="$TMP"
export TMPDIR="$TMP"

iverilog -g2012 -s tb_testcpu_request_core -o testcpu_request_simv async_components.sv top.sv testcpu_request_tb.sv
vvp testcpu_request_simv
test -s testcpu_request.vcd
