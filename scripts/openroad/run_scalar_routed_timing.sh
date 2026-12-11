#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
work="$root/build/openroad"
cd "$work/measurements/scalar_dataflow"
python3 "$root/scripts/openroad/add_sdf_paths.py" "$work/nangate_models.v" routed.sdf model_paths.v
iverilog -g2012 -gspecify -ginterconnect -Tmax -s scalar_dataflow_timed_tb -o timed.vvp \
  model_paths.v "$work/results/nangate45/scalar_dataflow/base/6_final.v" "$root/tests/rtl/scalar_dataflow_timed_tb.sv"
vvp timed.vvp 2>&1 | tee timed.log
grep -q '^SCALAR_ROUTED_TIMED_PASS ' timed.log
if grep -Eiq 'SDF (error|warning)|SDF ERROR|sdf_interconnect:|Unable to match' timed.log; then
  echo 'timing annotation reported unsupported or unbound paths' >&2
  exit 1
fi
