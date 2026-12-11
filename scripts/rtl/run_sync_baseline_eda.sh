#!/usr/bin/env bash
set -eu

BASELINE_DIR="${1:-build/testcpu_baseline}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$BASELINE_DIR"
export TMP="${TRAMA_EDA_TMPDIR:-/tmp}"
export TEMP="$TMP"
export TMPDIR="$TMP"

iverilog -g2012 -s tb_trama_sync_testcpu -o sync_baseline_simv sync_baseline.sv sync_baseline_tb.sv
vvp sync_baseline_simv
yosys -q -s sync_baseline_synth.ys
python3 "$SCRIPT_DIR/parse_yosys_stats.py" sync_baseline_stats.txt sync_baseline_stats.json

test -s sync_baseline.vcd
test -s sync_baseline_stats.json
test -s sync_baseline_synth.v
