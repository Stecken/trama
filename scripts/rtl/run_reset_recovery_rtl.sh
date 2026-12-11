#!/usr/bin/env bash
set -euo pipefail

OUT_DIR="${1:-build/testcpu}"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
# Some WSL installations inherit a Windows TEMP directory that native Linux
# Icarus cannot open. Keep all compiler scratch files in the portable POSIX
# temporary directory used by the reproducible container as well.
export TMP=/tmp
export TEMP=/tmp
export TMPDIR=/tmp
iverilog -g2012 -s tb_testcpu_reset_recovery -o "$OUT_DIR/reset_recovery_simv" \
  "$OUT_DIR/async_components.sv" "$ROOT_DIR/tests/rtl/testcpu_reset_recovery_tb.sv"
cd "$OUT_DIR"
vvp reset_recovery_simv | tee reset_recovery.log
test -s reset_recovery.vcd
python3 "$ROOT_DIR/scripts/rtl/collect_reset_recovery.py" --out-dir "$PWD"
