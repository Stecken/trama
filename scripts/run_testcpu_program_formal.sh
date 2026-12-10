#!/usr/bin/env bash
set -eu

sby -f -d build/testcpu_program_formal formal/testcpu_program.sby prove
sby -f -d build/testcpu_program_cover formal/testcpu_program.sby cover
test -f build/testcpu_program_formal/PASS
test -f build/testcpu_program_cover/PASS
test -s build/testcpu_program_cover/engine_0/trace0.vcd
