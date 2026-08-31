#!/usr/bin/env bash
set -eu

sby -f -d build/testcpu_step_formal formal/testcpu_step.sby
test -f build/testcpu_step_formal/PASS
