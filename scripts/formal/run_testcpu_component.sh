#!/usr/bin/env bash
set -eu

case "${1:-}" in
  alu|step|arch_state|memory|control) component="$1" ;;
  *) echo "Usage: $0 {alu|step|arch_state|memory|control}" >&2; exit 2 ;;
esac

job="testcpu_$component"
sby -f -d "build/${job}_formal" "formal/$job.sby"
test -f "build/${job}_formal/PASS"
