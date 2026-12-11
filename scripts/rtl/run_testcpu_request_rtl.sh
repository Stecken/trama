#!/usr/bin/env bash
set -euo pipefail

OUT_DIR="${1:-build/testcpu}"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$OUT_DIR"
export TMP="${TRAMA_EDA_TMPDIR:-/tmp}"
export TEMP="$TMP"
export TMPDIR="$TMP"

iverilog -g2012 -s tb_testcpu_request_core -o testcpu_request_simv async_components.sv top.sv testcpu_request_tb.sv
vvp testcpu_request_simv | tee testcpu_request.log
test -s testcpu_request.vcd
python3 "$ROOT_DIR/scripts/rtl/collect_testcpu_request_result.py" --out-dir "$PWD"
