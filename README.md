# TRAMA Prototype

This repository contains the initial specification and a small executable
prototype for TRAMA, the Typed Resource Asynchronous Mesh Architecture.

The prototype is intentionally narrow. It parses an MVP source subset, lowers
stream pipelines into a typed dataflow graph, runs basic structural checks, and
emits early compiler artifacts:

- `tnet.json`
- `graph.dot`
- `report.txt`
- `top.sv`
- `properties.sv`
- `tb.sv`

The normative operator contract for v0.1 is in
[docs/OPERATOR_SEMANTICS.md](docs/OPERATOR_SEMANTICS.md). The supported
operators are intentionally limited to `map`, `filter`, `buffer`, and
`zip`/`join`.

The v0.2 linear resource discipline is in
[docs/LINEAR_TOKEN_DISCIPLINE.md](docs/LINEAR_TOKEN_DISCIPLINE.md). The compiler
rejects implicit fanout, implicit discard, and implicit many-to-one merges in
TNet graphs.

TRAMA v0.3 adds explicit resource operators in
[docs/EXPLICIT_RESOURCE_OPERATORS.md](docs/EXPLICIT_RESOURCE_OPERATORS.md):
`fork`, `drop`, and policy-declared `merge`.

TRAMA v0.4 adds an abstract TNet token-flow simulator documented in
[docs/TNET_SIMULATOR.md](docs/TNET_SIMULATOR.md). It emits `simulation.json`
when the CLI is run with `--simulate`.

TRAMA v0.5 aligns operator semantics, obligation metadata, reports, SVA
comments, and simulator traces. See
[docs/PROPERTY_ALIGNMENT.md](docs/PROPERTY_ALIGNMENT.md).

TRAMA v0.6 adds explicit ordered service effects, starting with a built-in
`Counter` service. See
[docs/EFFECTS_AND_SERVICES.md](docs/EFFECTS_AND_SERVICES.md).

TRAMA v0.7 adds a first speculative/committed discipline and a built-in
`RegFile` architectural state service. See
[docs/SPECULATIVE_COMMIT_DISCIPLINE.md](docs/SPECULATIVE_COMMIT_DISCIPLINE.md).

TRAMA v0.8 adds a tiny processor-like execution pipeline over instruction
tokens. See [docs/MINIMAL_EXECUTION_PIPELINE.md](docs/MINIMAL_EXECUTION_PIPELINE.md).

TRAMA v0.9 adds HDL/TNet observable simulation equivalence infrastructure. See
[docs/HDL_SIMULATION_EQUIVALENCE.md](docs/HDL_SIMULATION_EQUIVALENCE.md).

TRAMA v1.0 adds a reproducible formal-check harness for local generated
obligations. See [docs/FORMAL_CHECK_HARNESS.md](docs/FORMAL_CHECK_HARNESS.md).

TRAMA v1.1 adds a small verified-as-structure async component library and emits
component instances in `top.sv`. See
[docs/ASYNC_COMPONENT_LIBRARY.md](docs/ASYNC_COMPONENT_LIBRARY.md).

TRAMA v1.2 adds an ASIC-flow prototype that packages generated HDL, component
library files, constraints, and flow metadata. See
[docs/ASIC_FLOW_PROTOTYPE.md](docs/ASIC_FLOW_PROTOTYPE.md).

TRAMA v1.3 adds synthesis-aware validation and post-synthesis comparison
plumbing. See
[docs/SYNTHESIS_AND_POST_SYNTHESIS_VALIDATION.md](docs/SYNTHESIS_AND_POST_SYNTHESIS_VALIDATION.md).

TRAMA v1.4 adds traced activity metrics and abstract energy estimation. See
[docs/ACTIVITY_AND_ENERGY_EVALUATION.md](docs/ACTIVITY_AND_ENERGY_EVALUATION.md).

TRAMA v1.5 adds reproducible EDA toolchain diagnostics, optional WSL backend
support, and a real formal-check lifecycle. See
[docs/tooling/EDA_TOOLCHAIN.md](docs/tooling/EDA_TOOLCHAIN.md),
[docs/tooling/WSL_UBUNTU_EDA.md](docs/tooling/WSL_UBUNTU_EDA.md), and
[docs/FORMAL_VERIFICATION.md](docs/FORMAL_VERIFICATION.md).

TRAMA v1.6 adds primitive formal contracts, generated bounded safety harnesses,
`contracts.json`, and `token_accounting.json`. See
[docs/FORMAL_CONTRACTS.md](docs/FORMAL_CONTRACTS.md) and
[docs/TOKEN_ACCOUNTING.md](docs/TOKEN_ACCOUNTING.md).

TRAMA v1.7 adds an explicit source-language MVP, source AST/typechecker
modules, `source_report.json`, and WSL-oriented EDA validation hooks. See
[docs/SOURCE_LANGUAGE.md](docs/SOURCE_LANGUAGE.md),
[docs/SOURCE_COMPILER.md](docs/SOURCE_COMPILER.md), and
[docs/examples/SOURCE_EXAMPLES.md](docs/examples/SOURCE_EXAMPLES.md).

Run an example:

```powershell
python -m trama examples/event_pipeline.trama -o build/event_pipeline
python -m trama examples/alu.trama --entry execute -o build/alu
python -m trama examples/fork.trama -o build/fork
python -m trama examples/drop.trama -o build/drop
python -m trama examples/merge.trama -o build/merge
python -m trama examples/event_pipeline.trama --simulate examples/event_pipeline.inputs.json -o build/event_pipeline
python -m trama examples/counter.trama --simulate examples/counter.inputs.json -o build/counter
python -m trama examples/commit_writeback.trama --simulate examples/commit_writeback.inputs.json -o build/commit_writeback
python -m trama examples/minipipe.trama --simulate examples/minipipe.inputs.json -o build/minipipe
python -m trama examples/minipipe.trama --simulate examples/minipipe.inputs.json --hdl-sim --equivalence -o build/minipipe
python -m trama examples/minipipe.trama --formal -o build/minipipe_formal
python -m trama examples/minipipe.trama --asic-flow -o build/minipipe_asic
python -m trama examples/minipipe.trama --asic-flow --synth -o build/minipipe_synth
python -m trama examples/minipipe.trama --simulate examples/minipipe.inputs.json --activity --energy -o build/minipipe_energy
python -m trama doctor --eda-backend auto -o build/toolchain
python -m trama compile examples/source/execute.trama --entry execute --out build/execute_source
python -m trama compile examples/source/event_pipeline.trama --entry pipeline --out build/event_pipeline_source
```

Run tests:

```powershell
python -m unittest discover -s tests
```
