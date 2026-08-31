#!/usr/bin/env bash
set -eu

sby -f -d build/testcpu_alu_formal formal/testcpu_alu.sby
test -f build/testcpu_alu_formal/PASS
