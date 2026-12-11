# TRAMA v1.7 Source Compiler

The v1.7 source compiler adds a structured front end before the existing TNet
lowering path.

```mermaid
flowchart TD
    src[".trama source"] --> parser["source_parser.py builds the AST"]
    parser --> types["source_types.py checks the entry function"]
    types --> bridge["Legacy Program representation"]
    bridge --> lower["lower.py builds TNet"]
    lower --> sim["Simulation, reports and activity"]
    lower --> rtl["RTL, formal harnesses and synthesis inputs"]
```

## Modules

- `trama/ast.py`: source AST dataclasses.
- `trama/source_parser.py`: parser bridge that builds the source AST and the
  existing `Program` model.
- `trama/source_types.py`: MVP typechecker and `source_report.json` rendering.

The source compiler intentionally reuses the existing lowering path. This keeps
the backend stable while the language front end becomes more explicit.

## Typechecker Scope

The MVP typechecker checks:

- unknown entry functions
- unknown types
- function arity in common `map(fn ... => f(...))` cases
- basic `Stream<T>` compatibility
- filter predicates returning `Bool`
- merge input stream compatibility
- positive buffer depth
- obvious pure/effect separation
- service-call presence for `map_effect`

It does not yet implement the complete future linear/effect/session type
system. Existing TNet validation still enforces linearity, effects, contracts,
and token accounting after lowering.

## Diagnostics

Type errors use `filename:line:column: code: message` formatting where location
is available. v1.7 mostly reports declaration-level locations; finer expression
spans are future work.

Examples:

- `E_UNKNOWN_IDENTIFIER`
- `E_ARITY`
- `E_FILTER_PREDICATE`
- `E_BUFFER_DEPTH`
- `E_STREAM_TYPE`
- `E_PURE_EFFECT`

## CLI

Preferred source mode:

```powershell
python -m trama compile examples/source/execute.trama --entry execute --out build/execute_source
```

Legacy mode remains supported:

```powershell
python -m trama examples/minipipe.trama -o build/minipipe
```

Source-mode builds emit `source_report.json` in addition to existing artifacts:

- `tnet.json`
- `contracts.json`
- `token_accounting.json`
- `properties.sv`
- `formal.json` when requested
- `activity.json` and `energy.json` when requested with simulation

## WSL Backend

Use WSL explicitly:

```powershell
$env:TRAMA_WSL_DISTRO="Ubuntu"
python -m trama doctor --eda-backend wsl -o build/toolchain_wsl
python -m trama compile examples/source/execute.trama --entry execute --formal --eda-backend wsl --formal-timeout 120 -o build/execute_source_wsl
```

If the active execution environment cannot see host WSL distributions, reports
distinguish that from the user's confirmed host setup using:

- `host_wsl_confirmed_by_user`
- `environment_can_access_wsl`
- `reason`
