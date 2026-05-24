# WSL Ubuntu EDA Setup

WSL Ubuntu is the preferred optional environment for TRAMA tools that are
awkward or unavailable in native Windows package managers. TRAMA does not
require WSL, but TRAMA can detect and use it when configured.

## Detect WSL

```powershell
wsl -l -v
python -m trama doctor --eda-backend auto -o build/toolchain
```

If WSL is installed but no distribution is registered, install Ubuntu from
Microsoft's WSL tooling or the Microsoft Store, then rerun the doctor command.

## Recommended Ubuntu Packages

Inside WSL Ubuntu:

```sh
sudo apt update
sudo apt install -y build-essential git python3 python3-pip yosys iverilog verilator gtkwave z3 boolector
```

Package availability varies by Ubuntu release. `yices` may require upstream
packages. Ubuntu 22.04 currently provides Yosys 0.9; this is enough for TRAMA's
syntax/synthesis smoke flow, but it is too old for some newer SymbiYosys
scripts. SymbiYosys is not reliably available as an Ubuntu package, so install
it from source when needed, or prefer OSS CAD Suite for a matched Yosys/SBY
pair.

## SymbiYosys Source Install

Inside WSL Ubuntu:

```sh
git clone https://github.com/YosysHQ/sby.git
cd sby
sudo make install
sby --version
```

You also need at least one solver, such as `boolector` or `z3`.

If direct Icarus commands fail with a Windows temp path, run:

```sh
TMP=/tmp TEMP=/tmp TMPDIR=/tmp iverilog -V
```

TRAMA applies this normalization automatically to EDA subprocesses in WSL.

## Backend Selection

TRAMA supports:

```powershell
python -m trama doctor --eda-backend native
python -m trama doctor --eda-backend wsl
python -m trama doctor --eda-backend auto
```

Environment variables:

- `TRAMA_EDA_BACKEND=native|wsl|auto`
- `TRAMA_WSL_DISTRO=Ubuntu`
- `TRAMA_YOSYS=/path/to/yosys`
- `TRAMA_IVERILOG=/path/to/iverilog`
- `TRAMA_SBY=/path/to/sby`

`auto` prefers explicit environment tool paths, then native tools, then WSL
tools for missing commands.

## Reproduce v1.6 Checks

```powershell
python -m trama doctor --eda-backend auto -o build/toolchain
python -m trama examples/minipipe.trama --formal --eda-backend wsl -o build/minipipe_formal_wsl
python -m trama examples/minipipe.trama --simulate examples/minipipe.inputs.json --hdl-sim --equivalence --asic-flow --synth --activity --energy --eda-backend auto -o build/minipipe_full
```

If WSL or a tool is unavailable, TRAMA reports a skipped status with an install
hint. It does not convert missing tools into fake pass results.

If `sby` is present but Yosys is too old for its generated scripts, TRAMA reports
a failed formal run. On Ubuntu 22.04 this can appear as a Yosys error for
`hierarchy -smtcheck`; install OSS CAD Suite or a newer Yosys to make that path
actionable.

## Host WSL Versus Agent Visibility

If the user's Windows host has a working Ubuntu distro but the active execution
environment reports no registered distributions, TRAMA records this as an
environment visibility issue rather than claiming the host lacks WSL. When
`TRAMA_WSL_DISTRO=Ubuntu` and `--eda-backend wsl` are used, the doctor report
may include:

- `host_wsl_confirmed_by_user: true`
- `environment_can_access_wsl: false`
- `reason: execution environment isolation or no visible registered distributions`

This distinction matters for reproducibility: a missing tool in the current
process is different from a missing tool on the user's host.
