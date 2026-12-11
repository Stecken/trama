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

Check the installed version with `yosys -V`. On Windows, Yosys 0.9 rejects
the parameterized SystemVerilog size cast in the generated component library.
Use the [pinned Docker toolchain](DOCKER_EDA.md) to reproduce the synthesis checks.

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

For the pinned, reproducible project environment, prefer the repository Docker
configuration documented in [DOCKER_EDA.md](DOCKER_EDA.md). It uses a matched
OSS CAD Suite release and avoids mixing distribution-packaged Yosys with a
newer SBY installation.

## Verification

Run:

```sh
yosys -V
TMP=/tmp TEMP=/tmp TMPDIR=/tmp iverilog -V
vvp -V
verilator --version
sby --version
boolector --version
z3 --version
```

`verilator` and `sby` are optional for the current MVP. If unavailable, TRAMA
must report skipped status for flows that require them.

On WSL, inherited Windows `TMP`/`TEMP` values can point at `/mnt/c/...` and
make Icarus Verilog fail while opening its temporary file. TRAMA normalizes
EDA subprocesses to `/tmp` in that case. If you invoke Icarus directly, set
`TMP=/tmp TEMP=/tmp TMPDIR=/tmp` or export `TRAMA_EDA_TMPDIR=/tmp`.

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
- `TRAMA_EDA_TMPDIR=/tmp`

Skipped status is acceptable only when the necessary tool is genuinely absent
or when a required reference artifact, such as a traced TNet simulation, was
not produced. Tool failures are reported as failed, not skipped.

## Current Windows/WSL Validation Note

This repository was validated on 2026-05-24 in WSL2 Ubuntu 22.04.5:

- `yosys`: `/usr/bin/yosys`, Yosys 0.9 from Ubuntu Jammy.
- `iverilog`/`vvp`: Icarus Verilog 11.0 from Ubuntu Jammy.
- `verilator`: Verilator 4.038.
- `sby`: `/usr/local/bin/sby`, SBY v0.65.
- solvers: `boolector` and `z3` available; `yices` unavailable.

HDL simulation and Yosys synthesis run for real in this environment after the
WSL temporary-directory normalization above. Formal execution is attempted with
the system tools, but the current `sby`/Yosys combination is incompatible: SBY
v0.65 emits a Yosys script using `hierarchy -smtcheck`, which Ubuntu Jammy's
Yosys 0.9 rejects. That is a real toolchain failure, not a skipped pass.

OSS CAD Suite was also downloaded and extracted temporarily to `/tmp` from the
official 2026-05-08 Linux x64 release. That matched toolchain provides Yosys
0.64, Icarus Verilog 14, Verilator 5.049, SBY v0.64, Boolector, Z3, and Yices.
With this PATH:

```sh
PATH=/tmp/oss-cad-suite/bin:$PATH TRAMA_EDA_TMPDIR=/tmp python3 -m trama doctor
```

HDL simulation and synthesis still pass. With v1.4.1 formal hardening, the
checked primitive harnesses run cleanly under OSS CAD Suite for the current
minipipe, fork, and merge examples; the overall status is still `incomplete`
when graph obligations remain placeholder or report-only. Real BMC failures are
preserved as `failed`, not converted to skips.
