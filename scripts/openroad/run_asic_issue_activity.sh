#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
work="$root/build/openroad"
reset_dir="$work/activity/reset_recovery"
mkdir -p "$reset_dir"
(
  cd "$reset_dir"
  iverilog -g2012 -s tb_testcpu_reset_recovery -o reset.vvp "$work/nangate_models.v" \
    "$work/results/nangate45/request_core/base/6_final.v" "$root/tests/rtl/testcpu_reset_recovery_tb.sv"
  vvp reset.vvp | tee simulation.log
  grep -q '^TESTCPU_RESET_RECOVERY_PASS ' simulation.log
)
for variant in request baseline; do
  netlist="$work/results/nangate45/issue_$variant/base/6_final.v"
  for pattern in dense sparse burst; do
    dir="$work/activity/$variant/$pattern"
    mkdir -p "$dir"
    python3 "$root/scripts/openroad/write_asic_issue_bench.py" "$root/examples/testcpu_mixed.inputs.json" "$pattern" "$dir/bench.sv"
    (
      cd "$dir"
      iverilog -g2012 -s tb_asic_issue -o simulation.vvp "$work/nangate_models.v" "$netlist" bench.sv
      vvp simulation.vvp | tee simulation.log
      grep -q '^ASIC_ISSUE_PASS ' simulation.log
      python3 "$root/scripts/openroad/normalize_vcd_time.py" < activity.vcd > activity_normalized.vcd
    )
  done
done
