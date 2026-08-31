#!/usr/bin/env bash
set -eu

sby -f -d build/async_progress_formal formal/async_progress.sby
test -f build/async_progress_formal/PASS
