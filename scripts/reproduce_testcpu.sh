#!/usr/bin/env bash
set -u

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [ -d /tmp/oss-cad-suite/bin ]; then
  export PATH="/tmp/oss-cad-suite/bin:$PATH"
fi
export TRAMA_EDA_TMPDIR="${TRAMA_EDA_TMPDIR:-/tmp}"

mkdir -p build

FAILURES=0
SUMMARY_LINES=()

run_step() {
  local label="$1"
  shift
  echo
  echo "==> $label"
  echo "+ $*"
  "$@"
  local status=$?
  if [ "$status" -eq 0 ]; then
    SUMMARY_LINES+=("PASS $label")
  else
    SUMMARY_LINES+=("FAIL $label (exit $status)")
    FAILURES=$((FAILURES + 1))
  fi
  return 0
}

run_step "unit tests" python3 -m unittest discover -s tests
run_step "compileall" python3 -m compileall -q trama
run_step "clocked stream RTL and netlist traces under backpressure" python3 scripts/rtl/check_stream_backends.py sync
run_step "clocked FIFO safety and reachability" sby -f --prefix build/sync_fifo formal/sync_channel_fifo.sby
run_step "stateless TNet to RTL and netlist port relation" python3 scripts/formal/check_scalar_stream_relation.py

run_step "TestCPU simulation" \
  python3 -m trama examples/testcpu.trama \
    --prove-commit-order \
    --simulate examples/testcpu.inputs.json \
    -o build/testcpu

run_step "TestCPU request-edge RTL" bash scripts/rtl/run_testcpu_request_rtl.sh build/testcpu

run_step "TestCPU reset/recovery RTL" bash scripts/rtl/run_reset_recovery_rtl.sh build/testcpu

run_step "TestCPU branch simulation" \
  python3 -m trama examples/testcpu_branch.trama \
    --simulate examples/testcpu_branch.inputs.json \
    -o build/testcpu_branch

run_step "TestCPU program-driven branch RTL" bash scripts/rtl/run_testcpu_program_rtl.sh build/testcpu_branch

run_step "TestCPU program-driven synthesis" bash scripts/rtl/run_testcpu_program_synth.sh

run_step "TestCPU flush simulation" \
  python3 -m trama examples/testcpu_flush.trama \
    --simulate examples/testcpu_flush.inputs.json \
    -o build/testcpu_flush

run_step "TestCPU program-driven flush RTL" bash scripts/rtl/run_testcpu_program_rtl.sh build/testcpu_flush

run_step "TestCPU mixed pipeline simulation" \
  python3 -m trama examples/testcpu_load_store.trama \
    --simulate examples/testcpu_mixed.inputs.json \
    --sync-baseline \
    -o build/testcpu_mixed

run_step "TestCPU program-driven mixed RTL" bash scripts/rtl/run_testcpu_program_rtl.sh build/testcpu_mixed

run_step "TestCPU synchronous mixed RTL" bash scripts/rtl/run_sync_baseline_eda.sh build/testcpu_mixed

run_step "TestCPU arithmetic RTL formal proof" bash scripts/formal/run_testcpu_component.sh alu

run_step "TestCPU instruction-step RTL formal proof" bash scripts/formal/run_testcpu_component.sh step

run_step "TestCPU architectural-state refinement proof" bash scripts/formal/run_testcpu_component.sh arch_state

run_step "TestCPU memory transition proof" bash scripts/formal/run_testcpu_component.sh memory

run_step "TestCPU control/flush proof" bash scripts/formal/run_testcpu_component.sh control

run_step "TestCPU mixed-program proof and reachability" bash scripts/formal/run_testcpu_program_formal.sh

run_step "TestCPU TNet commit and cancellation induction" python3 scripts/formal/check_testcpu_commit_induction.py

run_step "bounded async progress/fairness proof" bash scripts/formal/run_async_progress_formal.sh

run_step "closed marked-graph liveness theorem" python3 scripts/formal/check_marked_progress.py

run_step "scalar dataflow compilation" python3 -m trama compile examples/scalar_dataflow.trama --entry scalar_dataflow -o build/scalar_dataflow

run_step "scalar dataflow TNet/RTL refinement" sby -f -d build/scalar_dataflow_formal formal/scalar_dataflow.sby

run_step "bundled-data protocol proof" bash scripts/formal/run_bundled_data_formal.sh

run_step "elastic stage event safety and reachability" \
  sby -f --prefix build/async_elastic_stage formal/async_elastic_stage.sby

run_step "stateful recurrence and output order under stalls" \
  sby -f --prefix build/async_recurrence formal/async_recurrence.sby

run_step "transactional merge policy and handshake refinement" \
  sby -f --prefix build/async_merge2_transaction formal/async_merge2_transactional.sby

run_step "buffered fair merge order and capacity" \
  sby -f --prefix build/async_merge_fifo formal/async_merge_fifo.sby

run_step "async FIFO and handshake RTL" bash scripts/rtl/run_transactional_async_rtl.sh

run_step "generated asynchronous RTL and synthesized graph equivalence" \
  python3 scripts/rtl/check_async_graph_refinement.py

run_step "generated fork and merge order and draining under all three policies" \
  python3 scripts/formal/check_fork_merge_formal.py

run_step "TNet to request-edge RTL refinement" python3 scripts/rtl/check_tnet_rtl_refinement.py

run_step "TestCPU differential fuzzing" python3 scripts/evaluation/fuzz_testcpu.py

run_step "source to TNet differential refinement" python3 scripts/evaluation/check_source_refinement.py

run_step "source to TNet lowering certificates" python3 scripts/formal/check_lowering_certificates.py

run_step "TestCPU activity and energy" \
  python3 -m trama examples/testcpu.trama \
    --simulate examples/testcpu.inputs.json \
    --activity \
    --energy \
    -o build/testcpu_energy

run_step "TestCPU synchronous baseline" \
  python3 -m trama examples/testcpu.trama \
    --simulate examples/testcpu.inputs.json \
    --sync-baseline \
    -o build/testcpu_baseline

run_step "TestCPU synchronous baseline EDA" \
  bash scripts/rtl/run_sync_baseline_eda.sh build/testcpu_baseline

run_step "TestCPU synchronous FPGA mapped and routed equivalence" \
  bash scripts/fpga/run_sync_baseline_fpga.sh build/testcpu_baseline

run_step "TestCPU programmable FPGA fit measurement" python3 scripts/fpga/check_testcpu_program_fpga.py

run_step "TestCPU programmable ECP5 route and mapped equivalence" bash scripts/fpga/run_testcpu_program_ecp5.sh

run_step "Matched programmable ECP5 cores" bash scripts/fpga/run_program_pair_ecp5.sh

run_step "TestCPU request-stream HDL equivalence" \
  python3 -m trama examples/testcpu.trama \
    --simulate examples/testcpu.inputs.json \
    --require-hdl-sim \
    -o build/testcpu_hdl

run_step "TestCPU Yosys synthesis" \
  python3 -m trama examples/testcpu.trama \
    --asic-flow \
    --synth \
    -o build/testcpu_synth

run_step "TestCPU formal checks" \
  python3 -m trama examples/testcpu.trama \
    --formal \
    --formal-depth 10 \
    -o build/testcpu_formal

run_step "scoped formal completeness" python3 scripts/formal/collect_scoped_formal_completeness.py

run_step "benchmark/breakdown/sensitivity suite" python3 scripts/evaluation/run_benchmark_suite.py

run_step "TestCPU comparison matrix" python3 scripts/evaluation/compare_testcpu.py

run_step "reproduction manifest" python3 scripts/evaluation/collect_reproduction_manifest.py

run_step "collect artifact summary" python3 scripts/evaluation/collect_artifact_summary.py

echo
echo "==> Reproduction summary"
for line in "${SUMMARY_LINES[@]}"; do
  echo "$line"
done

if [ "$FAILURES" -ne 0 ]; then
  echo
  echo "Artifact reproduction completed with $FAILURES failing step(s)."
  exit 1
fi

echo
echo "Artifact reproduction completed successfully."
