#!/usr/bin/env bash
set -euo pipefail

yosys=/OpenROAD-flow-scripts/tools/install/yosys/bin/yosys
liberty=/OpenROAD-flow-scripts/flow/platforms/nangate45/lib/NangateOpenCellLibrary_typical.lib
"$yosys" -Q -T -ql /work/nangate_models.log -p \
  "read_liberty -ignore_miss_func -ignore_miss_dir -ignore_miss_data_latch $liberty; write_verilog -noattr /work/nangate_models.v"
test -s /work/nangate_models.v
