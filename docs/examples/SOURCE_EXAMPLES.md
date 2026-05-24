# Source Examples

TRAMA v1.7 adds source-mode examples under `examples/source/`.

## Execute

```powershell
python -m trama compile examples/source/execute.trama --entry execute --out build/execute_source
python -m trama compile examples/source/execute.trama --entry execute --simulate examples/source/execute.inputs.json --activity --energy --out build/execute_source_energy
```

This example parses an `Op` enum, a pure `alu` function, and an `execute`
stream pipeline using `zip`, `map`, and `buffer`.

## Event Pipeline

```powershell
python -m trama compile examples/source/event_pipeline.trama --entry pipeline --out build/event_pipeline_source
python -m trama compile examples/source/event_pipeline.trama --entry pipeline --simulate examples/source/event_pipeline.inputs.json --activity --energy --out build/event_pipeline_source_energy
```

This example parses record and enum declarations, pure helper functions, and a
`filter -> map -> buffer` stream pipeline.

## Bad Examples

The bad examples are intentional diagnostics fixtures:

- `bad_type_error.trama`: filter predicate does not return `Bool`.
- `bad_stream_error.trama`: merge input stream types do not match.
- `bad_buffer_error.trama`: buffer depth is zero.

These files should fail in the source typechecker and are used by unit tests.

## WSL Formal Attempt

When WSL Ubuntu and SymbiYosys are reachable from the active process:

```powershell
$env:TRAMA_WSL_DISTRO="Ubuntu"
python -m trama compile examples/source/execute.trama --entry execute --formal --eda-backend wsl --formal-timeout 120 --out build/execute_source_wsl
```

If `sby` is unavailable or inaccessible, `formal.json` remains honest and uses
`skipped_tool_missing` rather than reporting a fake pass.
