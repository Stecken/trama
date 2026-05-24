# EDA Toolchain

TRAMA can generate reports without local EDA tools, but real HDL simulation,
synthesis, post-synthesis validation, and formal checks require external tools.

## Supported Tools

- `iverilog` and `vvp`: compile and run generated SystemVerilog testbenches.
- `yosys`: syntax and synthesis validation for generated structural HDL.
- `verilator`: reserved for later HDL simulation support.
- `sby` / SymbiYosys: formal-check execution when available.
- `boolector`, `z3`, `yices`: SMT solvers for formal checks.
- `gtkwave`: optional waveform inspection.

## Recommended Installation

The preferred complete route is OSS CAD Suite because it packages Yosys,
Icarus Verilog, Verilator, and often SymbiYosys together. On Windows native
PowerShell, Scoop is a practical fallback when OSS CAD Suite is not already
available:

```powershell
scoop install yosys iverilog
```

On Ubuntu or WSL:

```sh
sudo apt update
sudo apt install -y build-essential git python3 python3-pip yosys iverilog verilator gtkwave z3 boolector
```

SymbiYosys may require a source install:

```sh
git clone https://github.com/YosysHQ/sby.git
cd sby
sudo make install
```

On macOS:

```sh
brew install yosys icarus-verilog verilator
```

## Verification

Run:

```sh
yosys -V
iverilog -V
vvp -V
verilator --version
sby --version
boolector --version
z3 --version
```

`verilator` and `sby` are optional for the current MVP. If unavailable, TRAMA
must report skipped status for flows that require them.

## Tool Use In TRAMA

- HDL simulation: `iverilog` compiles `top.sv`, `async_components.sv`, and
  `tb.sv`; `vvp` runs the compiled simulation.
- Synthesis validation: `yosys` runs the generated `yosys_synth.ys` flow.
- Post-synthesis comparison: `iverilog` and `vvp` attempt observable simulation
  of `top_synth.v` when a synthesized netlist and TNet simulation reference
  are available.
- Formal checks: `sby` is preferred. Without it, v1.6 formal contract files,
  primitive safety harnesses, and reports are generated but marked
  `skipped_tool_missing`.

## Doctor Command

```powershell
python -m trama doctor --eda-backend auto -o build/toolchain
python -m trama --doctor --eda-backend native -o build/toolchain_native
python -m trama --toolchain-report build/toolchain/toolchain.json
```

Backends:

- `native`: use the host PATH and explicit `TRAMA_*` tool paths.
- `wsl`: execute tools through WSL Ubuntu.
- `auto`: prefer explicit tool paths, then native tools, then WSL tools for
  missing commands.

Environment overrides:

- `TRAMA_EDA_BACKEND=native|wsl|auto`
- `TRAMA_WSL_DISTRO=Ubuntu`
- `TRAMA_YOSYS=/path/to/yosys`
- `TRAMA_IVERILOG=/path/to/iverilog`
- `TRAMA_SBY=/path/to/sby`

Skipped status is acceptable only when the necessary tool is genuinely absent
or when a required reference artifact, such as a traced TNet simulation, was
not produced. Tool failures are reported as failed, not skipped.

## Current Windows PowerShell Validation Note

This repository was validated in a Windows native PowerShell environment where:

- WSL is supported by TRAMA v1.5. In this PowerShell session, WSL reported no
  registered distributions even though Ubuntu may be available in other user
  contexts; the doctor command records the active-session result.
- `winget` was present, but unusable from this session because it reported a
  logon-session failure.
- Scoop was present but required an execution-policy bypass for its shim.
- Scoop successfully installed `yosys` and `iverilog`/`vvp`.
- Scoop search found no `verilator` or `symbiyosys` manifests in the installed
  buckets, and `oss-cad-suite` was not directly installable from the current
  bucket set, so Verilator and SymbiYosys remained unavailable.

As a result, HDL simulation and Yosys synthesis can run for real in this
environment, while SymbiYosys-backed formal execution remains honestly skipped.
