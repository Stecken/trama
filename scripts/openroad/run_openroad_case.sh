#!/usr/bin/env bash
set -euo pipefail

if (( $# < 4 )); then
  echo 'usage: run_openroad_case.sh CASE TOP SDC RTL [RTL ...]' >&2
  exit 2
fi
case_name="$1"
top="$2"
sdc="$3"
shift 3
if [[ ! "$case_name" =~ ^[a-zA-Z_][a-zA-Z_0-9]*$ || ! "$top" =~ ^[a-zA-Z_][a-zA-Z_0-9]*$ ]]; then
  echo 'case and top must be Verilog-style identifiers' >&2
  exit 2
fi
for file in "$sdc" "$@"; do
  if [[ "$file" != /* || "$file" =~ [[:space:]] || ! -f "$file" ]]; then
    printf 'expected an existing absolute path without whitespace: %s\n' "$file" >&2
    exit 2
  fi
done

flow="${ORFS_FLOW_DIR:-/OpenROAD-flow-scripts/flow}"
work="${TRAMA_ORFS_WORK_DIR:-/work}"
platform="${TRAMA_ORFS_PLATFORM:-nangate45}"
case "$platform" in
  nangate45|sky130hd) ;;
  *) echo 'unsupported platform' >&2; exit 2 ;;
esac
mkdir -p "$work/config" "$work/transcripts"
config="$work/config/$case_name.mk"
candidate_config="$(mktemp "$work/config/$case_name.XXXXXX")"
trap 'rm -f -- "$candidate_config"' EXIT
parameters="${TRAMA_ORFS_TOP_PARAMETERS:-}"
define="${TRAMA_ORFS_VERILOG_DEFINE:-}"
if [[ -n "$define" && ! "$define" =~ ^[a-zA-Z_][a-zA-Z_0-9]*$ ]]; then
  echo 'TRAMA_ORFS_VERILOG_DEFINE must be a Verilog identifier' >&2
  exit 2
fi
die_area="${TRAMA_ORFS_DIE_AREA:-}"
core_area="${TRAMA_ORFS_CORE_AREA:-}"
if [[ -n "$parameters" && ! "$parameters" =~ ^[a-zA-Z_][a-zA-Z_0-9]*\ [0-9]+$ ]]; then
  echo 'TRAMA_ORFS_TOP_PARAMETERS must be an identifier followed by an integer' >&2
  exit 2
fi
area_pattern='^[0-9]+(\.[0-9]+)?( [0-9]+(\.[0-9]+)?){3}$'
if [[ -n "$die_area$core_area" && (! "$die_area" =~ $area_pattern || ! "$core_area" =~ $area_pattern) ]]; then
  echo 'die and core areas require four nonnegative coordinates each' >&2
  exit 2
fi
{
  printf 'export PLATFORM = %s\nexport DESIGN_NAME = %s\nexport DESIGN_NICKNAME = %s\n' "$platform" "$top" "$case_name"
  printf 'export SDC_FILE = %s\nexport VERILOG_FILES = %s\n' "$sdc" "$*"
  if [[ -z "$die_area" ]]; then
    printf 'export CORE_UTILIZATION = 35\n'
  fi
  printf 'export SYNTH_REPEATABLE_BUILD = 1\n'
  printf 'export SYNTH_MEMORY_MAX_BITS = 16384\n'
  if [[ -n "$define" ]]; then
    printf 'export VERILOG_DEFINES = -D%s\n' "$define"
  fi
  if [[ -n "$parameters" || -n "$die_area" ]]; then
    printf 'export VERILOG_TOP_PARAMS = %s\n' "$parameters"
  fi
  if [[ -n "$die_area" ]]; then
    printf 'export DIE_AREA = %s\nexport CORE_AREA = %s\n' "$die_area" "$core_area"
  fi
} > "$candidate_config"
make_flags=()
if ! cmp -s "$config" "$candidate_config"; then
  if [[ -f "$config" ]]; then
    make_flags+=(-B)
  fi
  mv "$candidate_config" "$config"
fi

cd "$flow"
make "${make_flags[@]}" DESIGN_CONFIG="$config" WORK_HOME="$work" NUM_CORES=4 finish | tee "$work/transcripts/$case_name.log"
results="$work/results/$platform/$case_name/base"
for artifact in 6_final.odb 6_final.gds 6_final.v 6_final.spef; do
  test -s "$results/$artifact"
done
