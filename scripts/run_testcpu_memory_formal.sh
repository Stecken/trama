#!/usr/bin/env bash
set -eu

sby -f -d build/testcpu_memory_formal formal/testcpu_memory.sby
test -f build/testcpu_memory_formal/PASS
