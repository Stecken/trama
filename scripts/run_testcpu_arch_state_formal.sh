#!/usr/bin/env bash
set -eu

sby -f -d build/testcpu_arch_state_formal formal/testcpu_arch_state.sby
test -f build/testcpu_arch_state_formal/PASS
