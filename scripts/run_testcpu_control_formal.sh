#!/usr/bin/env bash
set -eu

sby -f -d build/testcpu_control_formal formal/testcpu_control.sby
test -f build/testcpu_control_formal/PASS
