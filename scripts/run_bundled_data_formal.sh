#!/usr/bin/env bash
set -eu

sby -f -d build/bundled_data_formal formal/bundled_data.sby
test -f build/bundled_data_formal/PASS
