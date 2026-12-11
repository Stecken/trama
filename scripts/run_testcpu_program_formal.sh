#!/usr/bin/env bash
set -eu

sby -f -d build/testcpu_program_formal formal/testcpu_program.sby prove
sby -f -d build/testcpu_program_cover formal/testcpu_program.sby cover
test -f build/testcpu_program_formal/PASS
test -f build/testcpu_program_cover/PASS
test -s build/testcpu_program_cover/engine_0/trace0.vcd
sby -f -d build/testcpu_program_sync_prove formal/testcpu_program.sby sync_prove
sby -f -d build/testcpu_program_sync_cover formal/testcpu_program.sby sync_cover
test -f build/testcpu_program_sync_prove/PASS
test -f build/testcpu_program_sync_cover/PASS
test -s build/testcpu_program_sync_cover/engine_0/trace2.vcd
