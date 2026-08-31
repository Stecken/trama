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

TRAMA v1.8 expands formal coverage metrics and keeps local checked,
report-only, placeholder, unsupported, failed, skipped, and incomplete
obligations distinct. See
[docs/FORMAL_COVERAGE_EXPANSION.md](docs/FORMAL_COVERAGE_EXPANSION.md).

TRAMA v1.9 adds TestCPU, the canonical minimal processor-like demonstrator.
TestCPU is not RISC-V and not a full CPU. See
[docs/TESTCPU_ISA.md](docs/TESTCPU_ISA.md).

TRAMA v2.0 freezes the first paper artifact around TestCPU. See
[docs/PAPER_DRAFT.md](docs/PAPER_DRAFT.md) and
[docs/ARTIFACT_EVALUATION.md](docs/ARTIFACT_EVALUATION.md).

TRAMA v2.1 adds an explicit ordered `MemoryService` with committed-write
safety, simulator traces, memory obligations, and a report section. TestCPU
Load/Store instructions remain deferred. See
[docs/MEMORY_SERVICE.md](docs/MEMORY_SERVICE.md).

TRAMA v2.2 adds TestCPU `Load`/`Store` instructions using `MemoryService`.
Final RegFile and memory state are checked against the sequential reference
interpreter, with memory activity and abstract energy contributions reported.
See [docs/TESTCPU_ISA.md](docs/TESTCPU_ISA.md).

TRAMA v2.3 adds minimal TestCPU `Jump`, `Beq`, and `Bne` support through a
bounded simulator/reference PC model. The flow records PC and branch-decision
traces and keeps the HDL/formal claims conservative. See
[docs/TESTCPU_CONTROL_FLOW.md](docs/TESTCPU_CONTROL_FLOW.md).

TRAMA v2.4 adds a bounded TestCPU Flush/Rollback trace model for branch
redirects. It records canceled wrong-path tokens, rejects canceled tokens at
commit, and keeps the hardware/formal claims conservative. See
[docs/ROLLBACK_AND_FLUSH.md](docs/ROLLBACK_AND_FLUSH.md).

TRAMA v2.5 adds a tiny RISC-V-like structured-token subset over TestCPU:
`ADD`, `ADDI`, `SUB`, `AND`, `OR`, `XOR`, `LW`, `SW`, `BEQ`, and `BNE`.
It does not implement binary RISC-V decoding or full ISA semantics. See
[docs/TINY_RISCV_SUBSET.md](docs/TINY_RISCV_SUBSET.md).

TRAMA v2.6 adds bounded formal harnesses for architectural state services.
RegFile and MemoryService service-level checks now run through generated `.sby`
targets when SymbiYosys is available, and `formal.json` reports service and
architectural-state checked ratios. These remain bounded local checks, not full
CPU correctness proofs. See
[docs/STATE_SERVICE_FORMALIZATION.md](docs/STATE_SERVICE_FORMALIZATION.md).

TRAMA v2.7 adds a bounded commit-discipline formal harness for
`commit_in_order` and committed writeback safety. It checks local
speculative-to-committed conversion, bounded order, and architectural-write
gating without claiming full pipeline correctness. See
[docs/COMMIT_DISCIPLINE_FORMALIZATION.md](docs/COMMIT_DISCIPLINE_FORMALIZATION.md).

TRAMA v2.8 adds a bounded pipeline invariant harness for decode, operand read,
execute, commit, and writeback identity/order checks over small symbolic
program traces. It reports `pipeline_checked_ratio` while keeping full program
equivalence and final-state correctness in the simulation/reference lane. See
[docs/PIPELINE_INVARIANTS.md](docs/PIPELINE_INVARIANTS.md).

TRAMA v2.9 adds a TRAMA-native graph invariant checker. It emits
`graph_invariants.json` and `graph_invariants.md`, checking producer/consumer
ports, implicit fanout/merge/discard, unbuffered cycles, arbitration points,
effect ordering domains, service writer structure, and committed architectural
state writes before HDL tools are invoked. See
[docs/GRAPH_INVARIANT_CHECKER.md](docs/GRAPH_INVARIANT_CHECKER.md).

TRAMA v2.10 adds formal-completeness bookkeeping and refactors reusable formal
coverage logic out of the harness runner. `formal.json` now reports an explicit
`formal_completeness` claim. The current honest claim remains
`bounded_local_formal_only`, not full CPU correctness. See
[docs/FORMAL_COMPLETENESS_PLAN.md](docs/FORMAL_COMPLETENESS_PLAN.md).

TRAMA v2.11 closes the local TestCPU formal placeholders that are expressible
without a full reference-equivalence proof. It adds the bounded
`effect_service_discipline_safety` harness for pure/effect separation,
service-call 1:1 structure, service ordering domains, committed state writes,
and speculative-write blocking. See
[docs/FORMAL_PLACEHOLDER_CLOSURE.md](docs/FORMAL_PLACEHOLDER_CLOSURE.md).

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
python -m trama examples/memory_service.trama --simulate examples/memory_service.inputs.json -o build/memory_service
python -m trama examples/testcpu_load_store.trama --simulate examples/testcpu_load_store.inputs.json --activity --energy -o build/testcpu_load_store_energy
python -m trama examples/testcpu_branch.trama --simulate examples/testcpu_branch.inputs.json --activity --energy -o build/testcpu_branch_energy
python -m trama examples/testcpu_flush.trama --simulate examples/testcpu_flush.inputs.json -o build/testcpu_flush
python -m trama examples/tiny_riscv.trama --simulate examples/tiny_riscv.inputs.json --activity --energy -o build/tiny_riscv_energy
python -m trama doctor --eda-backend auto -o build/toolchain
python -m trama compile examples/source/execute.trama --entry execute --out build/execute_source
python -m trama compile examples/source/event_pipeline.trama --entry pipeline --out build/event_pipeline_source
```

Run tests:

```powershell
python -m unittest discover -s tests
```

For a pinned Docker EDA environment, see
[docs/tooling/DOCKER_EDA.md](docs/tooling/DOCKER_EDA.md).

## Reproducing The TestCPU Artifact

One-command reproduction:

```sh
bash scripts/reproduce_testcpu.sh
```

The script runs the unit tests, compiles Python modules, runs TestCPU
simulation, activity/energy evaluation, HDL equivalence, Yosys synthesis,
formal checks, and artifact summary collection.

Expected headline results:

- `build/testcpu/simulation.json`: `reference_match=true`
- `build/testcpu_hdl/equivalence.json`: `match=true` when HDL simulation tools
  are available
- `build/testcpu_synth/asic/reports/synthesis.json`: `status=synthesis_passed`
  when Yosys is available
- `build/testcpu_formal/formal.json`: `status=incomplete` with
  `failed_assertions=[]`
- all runnable local `.sby` checks pass when OSS CAD Suite is available
- `build/testcpu_energy/energy.json`: total energy `85.6` abstract units and
  energy per instruction `10.7` abstract units
- `build/artifact_summary.json` and `build/artifact_summary.md` summarize the
  run

Skipped and incomplete statuses are intentional parts of the artifact contract.
`skipped` means a required external tool was unavailable. `incomplete` means the
tool ran, but some obligations remain report-only, placeholder, or unsupported.
For TestCPU v2.0, formal `incomplete` is acceptable because the artifact only
claims bounded local formal checks plus simulation/reference matching, not full
design correctness.

Energy numbers are weighted activity estimates in abstract units. They are not
joule-level measurements and should not be read as silicon power claims.

## Roadmap And Version History

The current development roadmap is tracked in
[docs/ROADMAP.md](docs/ROADMAP.md). v2.11 closes the local placeholder
obligations that can be handled by bounded harnesses. The remaining proof work
is full TestCPU reference-equivalence and liveness/fairness, so the current
claim stays `bounded_local_formal_only`.
