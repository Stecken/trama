# Artifact Evaluation

This document explains how to reproduce the TestCPU artifact for TRAMA 2.12.0.
The [pinned Docker EDA environment](tooling/DOCKER_EDA.md) is the reference
setup. The manual commands below also work with a compatible native toolchain.

## Required Environment

Recommended environment:

- WSL2 Ubuntu 22.04 or a Linux environment
- Python 3.10 or newer
- OSS CAD Suite available at `/tmp/oss-cad-suite/bin`

The Python-only parts of the artifact run without EDA tools. HDL simulation,
Yosys synthesis, and SymbiYosys formal checks require the corresponding tools.
When a tool is unavailable, TRAMA should report `skipped` or
`skipped_tool_missing` honestly rather than reporting a false pass.

## WSL Ubuntu Setup

On WSL Ubuntu, install Python and common support packages:

```sh
sudo apt-get update
sudo apt-get install -y python3 python3-pip build-essential git
```

The recommended EDA path is OSS CAD Suite because it provides a consistent set
of open-source tools:

- `yosys`
- `iverilog`
- `verilator`
- `sby`
- SMT solvers such as `boolector` or `z3`

Unpack OSS CAD Suite under `/tmp/oss-cad-suite` or another stable path, then
run:

```sh
export PATH=/tmp/oss-cad-suite/bin:$PATH
```

Verify:

```sh
python3 --version
yosys -V
iverilog -V
verilator --version
sby --version
boolector --version || true
z3 --version || true
```

## Run The Artifact

Run the full reproduction with the pinned toolchain.

```sh
docker compose build eda
docker compose run --rm eda bash scripts/reproduce_testcpu.sh
```

The script runs unit tests, differential fuzzing, abstract simulation, real
request-edge RTL and synchronous-baseline simulation, VCD collection, HDL
equivalence, Yosys synthesis, formal checks, comparison gating, artifact hashes,
and a summary.

Manual commands:

```sh
python3 -m unittest discover -s tests
python3 -m compileall -q trama

python3 -m trama examples/testcpu.trama \
  --simulate examples/testcpu.inputs.json \
  -o build/testcpu

python3 -m trama examples/testcpu.trama \
  --simulate examples/testcpu.inputs.json \
  --activity \
  --energy \
  -o build/testcpu_energy

python3 -m trama examples/testcpu.trama \
  --simulate examples/testcpu.inputs.json \
  --sync-baseline \
  -o build/testcpu_baseline

python3 -m trama examples/testcpu.trama \
  --simulate examples/testcpu.inputs.json \
  --require-hdl-sim \
  -o build/testcpu_hdl

python3 scripts/rtl/check_async_graph_refinement.py

python3 -m trama examples/testcpu.trama \
  --asic-flow \
  --synth \
  -o build/testcpu_synth

python3 -m trama examples/testcpu.trama \
  --formal \
  --formal-depth 10 \
  -o build/testcpu_formal

python3 scripts/evaluation/collect_artifact_summary.py
```

## Expected Outputs

Primary artifacts:

- `build/testcpu/simulation.json`
- `build/testcpu/testcpu_request.vcd`
- `build/testcpu/traceability.json`
- `build/testcpu/report.txt`
- `build/testcpu/properties.sv`
- `build/testcpu_energy/activity.json`
- `build/testcpu_energy/energy.json`
- `build/testcpu_baseline/sync_baseline.json`
- `build/testcpu_baseline/sync_baseline.vcd`
- `build/testcpu_fuzz.json`
- `build/testcpu_comparison.json`
- `build/reproduction_manifest.json`
- `build/testcpu_hdl/equivalence.json`
- `build/testcpu_synth/asic/reports/synthesis.json`
- `build/testcpu_formal/formal.json`
- `build/artifact_summary.json`
- `build/artifact_summary.md`

Expected headline results for the current artifact:

- TestCPU `reference_match=True`
- HDL equivalence `match=True` when HDL simulation tools are available
- Yosys synthesis `synthesis_passed` when Yosys is available
- formal status `incomplete`
- formal `failed_assertions=[]`
- all runnable local `.sby` checks pass when OSS CAD Suite is available
- total energy `85.6` abstract units
- energy per instruction `10.7` abstract units
- differential fuzzing `status=passed`, fixed seed `20260830`
- request-edge RTL and synchronous RTL testbenches print their respective PASS markers
- physical comparison `inconclusive_physical_comparison`

## Known Limitations

- TestCPU is not RISC-V and not a full CPU.
- The abstract/reference model supports load/store and branch/jump and records
  flush traces. The request-edge RTL supports arithmetic and load/store, but PC,
  branch, and flush control remain outside that RTL datapath.
- HDL equivalence checks observable agreement for this artifact flow; it is not
  silicon signoff.
- Yosys synthesis validates generated HDL acceptance; it is not a signoff ASIC
  flow.
- The generated graph’s formal report can remain `incomplete` with zero failed
  assertions while obligations are outside the generated harness. Separate
  [inductive proofs](FORMAL_COMPLETENESS_PLAN.md) cover the stated TestCPU and
  asynchronous backend scopes.
- The default reproduction reports weighted TNet activity in abstract units.
  The separate [programmable ASIC experiment](tooling/OPENROAD_EDA.md#matched-programmable-asics)
  estimates pJ per retired instruction from VCD, extracted parasitics and a
  common Liberty library. Its separate 64-iteration workload records each
  retirement interval under dense, sparse and burst issue. Calibration
  against measured hardware is open.
- The [claims matrix](CLAIMS_MATRIX.md) records the normative claim boundary.
