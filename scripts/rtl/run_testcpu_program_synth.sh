#!/usr/bin/env bash
set -eu

test -s build/testcpu_branch/async_components.sv
yosys -q -s scripts/rtl/testcpu_program_synth.ys
test -s build/testcpu_branch/testcpu_program_synth_stats.json
