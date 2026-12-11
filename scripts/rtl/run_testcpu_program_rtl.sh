#!/usr/bin/env bash
set -euo pipefail

OUT_DIR="${1:-build/testcpu}"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$OUT_DIR"
export TMP="${TRAMA_EDA_TMPDIR:-/tmp}"
export TEMP="$TMP"
export TMPDIR="$TMP"

iverilog -g2012 -s tb_testcpu_program_core -o testcpu_program_simv async_components.sv testcpu_program_tb.sv
vvp testcpu_program_simv | tee testcpu_program.log
test -s testcpu_program.vcd
python3 "$ROOT_DIR/scripts/rtl/collect_testcpu_program_result.py" --out-dir "$PWD"
