# Artifact Evaluation

This document explains how to reproduce the TRAMA v2.0 TestCPU artifact.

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

One-command reproduction:

```sh
bash scripts/reproduce_testcpu.sh
```

The script runs unit tests, compiles Python modules, builds the TestCPU
simulation artifact, evaluates activity/energy, runs HDL equivalence, runs
Yosys synthesis, runs formal checks, and writes a summary.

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
  --hdl-sim \
  --equivalence \
  -o build/testcpu_hdl

python3 -m trama examples/testcpu.trama \
  --asic-flow \
  --synth \
  -o build/testcpu_synth

python3 -m trama examples/testcpu.trama \
  --formal \
  --formal-depth 10 \
  -o build/testcpu_formal

python3 scripts/collect_artifact_summary.py
```

## Expected Outputs

Primary artifacts:

- `build/testcpu/simulation.json`
- `build/testcpu/report.txt`
- `build/testcpu/properties.sv`
- `build/testcpu_energy/activity.json`
- `build/testcpu_energy/energy.json`
- `build/testcpu_baseline/sync_baseline.json`
- `build/testcpu_hdl/equivalence.json`
- `build/testcpu_synth/asic/reports/synthesis.json`
- `build/testcpu_formal/formal.json`
- `build/artifact_summary.json`
- `build/artifact_summary.md`

Expected headline results for the v2.0 artifact:

- TestCPU `reference_match=True`
- HDL equivalence `match=True` when HDL simulation tools are available
- Yosys synthesis `synthesis_passed` when Yosys is available
- formal status `incomplete`
- formal `failed_assertions=[]`
- all runnable local `.sby` checks pass when OSS CAD Suite is available
- total energy `85.6` abstract units
- energy per instruction `10.7` abstract units

## Known Limitations

- TestCPU is not RISC-V and not a full CPU.
- The frozen v2.0 artifact intentionally excludes load/store, branch/jump,
  memory service, interrupts, exceptions, caches, rollback, flush, and
  out-of-order execution. Later TRAMA versions may add features outside this
  artifact baseline while keeping these reproduction commands valid.
- HDL equivalence checks observable agreement for this artifact flow; it is not
  silicon signoff.
- Yosys synthesis validates generated HDL acceptance; it is not a signoff ASIC
  flow.
- Formal verification is local and bounded. An `incomplete` formal status is
  acceptable when remaining obligations are report-only or placeholder and
  `failed_assertions=[]`.
- Energy is a weighted activity estimate in abstract units, not a calibrated
  joule-level power measurement.
