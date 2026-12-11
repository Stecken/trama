#!/usr/bin/env bash
set -eu

sby -f -d build/testcpu_program_formal formal/testcpu_program.sby prove
sby -f -d build/testcpu_program_cover formal/testcpu_program.sby cover
test -f build/testcpu_program_formal/PASS
test -f build/testcpu_program_cover/PASS
test -s build/testcpu_program_cover/engine_0/trace0.vcd
for variant in sync gated; do
  sby -f -d "build/testcpu_program_${variant}_prove" formal/testcpu_program.sby "${variant}_prove"
  sby -f -d "build/testcpu_program_${variant}_cover" formal/testcpu_program.sby "${variant}_cover"
  test -f "build/testcpu_program_${variant}_prove/PASS"
  test -s "build/testcpu_program_${variant}_cover/engine_0/trace2.vcd"
done
sby -f -d build/testcpu_program_reset_collision formal/testcpu_program.sby gated_reset_collision
test -s build/testcpu_program_reset_collision/engine_0/trace0.vcd
