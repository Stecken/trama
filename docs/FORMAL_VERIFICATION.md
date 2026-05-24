# Formal Verification

TRAMA v1.5 turned formal checking into an explicit lifecycle. TRAMA v1.6 adds
generated primitive contracts and primitive-level bounded safety harnesses.
Formal results are machine-readable and must distinguish missing tools from
attempted checks.

## Statuses

- `not_requested`: no formal run was requested.
- `skipped_tool_missing`: required formal tooling, usually SymbiYosys, was not
  available.
- `attempted`: reserved for an in-progress or externally managed run.
- `passed`: SymbiYosys completed and reported pass.
- `failed`: SymbiYosys completed and reported failure.
- `inconclusive`: the command completed without a recognizable pass/fail
  result.
- `timeout`: the formal command exceeded `--formal-timeout`.

`--formal` allows skipped missing-tool results. `--require-formal` turns
`skipped_tool_missing`, `failed`, `inconclusive`, and `timeout` into a non-zero
CLI exit.

## Tools

Preferred:

- `sby` / SymbiYosys
- `yosys`
- one SMT solver: `boolector`, `z3`, or `yices`

Use WSL Ubuntu when these are not available natively:

```sh
sudo apt update
sudo apt install -y build-essential git python3 python3-pip yosys z3 boolector
git clone https://github.com/YosysHQ/sby.git
cd sby
sudo make install
```

## Current Property Scope

v1.6 focuses on bounded safety properties for primitive contracts, local
components, and generated obligation harnesses:

- no output request without valid input availability
- FIFO occupancy remains bounded
- FIFO does not underflow
- FIFO does not overflow
- join emits only after all inputs are available
- fork does not acknowledge upstream until downstream consumers can accept
- merge output corresponds to exactly one accepted input
- filter output corresponds to an input whose predicate passed
- map/function-unit output is transaction-count equivalent to input

Unbounded liveness is future work. Reports must not claim unbounded progress
unless a future backend actually proves it.

See also:

- `docs/FORMAL_CONTRACTS.md`
- `docs/TOKEN_ACCOUNTING.md`

## Running

```powershell
python -m trama examples/minipipe.trama --formal --formal-depth 20 --formal-timeout 120 -o build/minipipe_formal
python -m trama examples/minipipe.trama --formal --require-formal --eda-backend wsl -o build/minipipe_formal_wsl
$env:TRAMA_WSL_DISTRO="Ubuntu"
python -m trama compile examples/source/execute.trama --entry execute --formal --eda-backend wsl --formal-timeout 120 -o build/execute_source_wsl
```

The output `formal.json` includes:

- TRAMA version
- platform and Python version
- backend
- selected tool and version
- solver
- command line
- stdout/stderr artifact paths
- duration
- checked, assumed, covered, and report-only properties
- generated contract files
- generated primitive property files
- generated SymbiYosys files
- per-primitive status
- skipped and unsupported properties
- final status and reason
