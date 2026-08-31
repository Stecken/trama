# Formal Verification

TRAMA v1.5 turned formal checking into an explicit lifecycle. TRAMA v1.6 added
generated primitive contracts and primitive-level bounded safety harnesses.
TRAMA v1.4.1 hardens the reporting model so checked, placeholder, report-only,
unsupported, skipped, incomplete, and failed results are not conflated.
TRAMA v1.8 adds formal coverage metrics and expands checked local safety
coverage for buffer, fork, join, drop, and priority merge harnesses.

## Statuses

- `not_requested`: no formal run was requested.
- `skipped_tool_missing`: required formal tooling, usually SymbiYosys, was not
  available.
- `skipped_tool_incompatible`: SymbiYosys and Yosys were found, but the Yosys
  commands required by that SBY version are unavailable.
- `attempted`: reserved for an in-progress or externally managed run.
- `passed`: every runnable checked assertion passed and no graph obligation is
  still placeholder, report-only, or unsupported.
- `failed`: SymbiYosys completed and reported failure.
- `incomplete`: commands ran without checked assertion failures, but some graph
  obligations were not actually checked.
- `inconclusive`: the command completed without a recognizable pass/fail
  result.
- `timeout`: the formal command exceeded `--formal-timeout`.

`--formal` allows skipped tool results. `--require-formal` turns
`skipped_tool_missing`, `skipped_tool_incompatible`, `failed`, `incomplete`, `inconclusive`, and `timeout`
into a non-zero CLI exit.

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

v1.8 focuses checked bounded safety harnesses on hardened primitive/component
contracts:

- no output request without valid input availability
- FIFO occupancy remains bounded
- FIFO does not underflow
- FIFO does not overflow
- join emits only after all inputs are available
- fork does not acknowledge upstream until downstream consumers can accept
- merge output corresponds to exactly one accepted input
- drop never produces output and only acknowledges valid input

Unbounded liveness is future work. Reports must not claim unbounded progress
unless a future backend actually proves it.

See also:

- `docs/FORMAL_CONTRACTS.md`
- `docs/FORMAL_HARNESS_HARDENING.md`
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
- placeholder and unsupported obligations
- formal coverage metrics and incomplete reason summary
- failed assertions and trace/log paths when available
- pass/fail/incomplete summary
- generated contract files
- generated primitive property files
- generated SymbiYosys files
- per-primitive status
- skipped and unsupported properties
- final status and reason
