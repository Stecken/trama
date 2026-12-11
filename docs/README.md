# TRAMA documentation

Start with the [repository README](../README.md) to install and run the
compiler. The [claims matrix](CLAIMS_MATRIX.md) gives the current evidence
boundary. Documents titled with an older version describe that version of the
prototype.

## Illustrated guides

| Question | Diagram |
| --- | --- |
| What does a source file produce? | [Compilation flow](figures/compilation_flow.md) |
| Who owns each token and who can write state? | [Token and resource discipline](figures/token_resource_discipline.md) |
| Where does a TestCPU instruction commit? | [TestCPU pipeline](figures/testcpu_pipeline.md) |
| How do simulation, synthesis and proof relate? | [Validation paths](figures/validation_stack.md) |

## Language and compiler

- [Implemented semantics](SEMANTICS.md) and [stream backend comparison](STREAM_BACKENDS.md)

- [Specification](../SPEC.md)
- [Source language](SOURCE_LANGUAGE.md), [compiler](SOURCE_COMPILER.md), and
  [example programs](examples/SOURCE_EXAMPLES.md)
- [Operational semantics](OPERATIONAL_SEMANTICS.md), [operator contracts](OPERATOR_SEMANTICS.md),
  and [simulator](TNET_SIMULATOR.md)
- [Linear token discipline](LINEAR_TOKEN_DISCIPLINE.md), [explicit resources](EXPLICIT_RESOURCE_OPERATORS.md),
  and [advanced stream operators](ADVANCED_STREAM_OPERATORS.md)
- [Effects and services](EFFECTS_AND_SERVICES.md) and [MemoryService](MEMORY_SERVICE.md)

## TestCPU and verification

- [TestCPU instructions](TESTCPU_ISA.md), [control flow](TESTCPU_CONTROL_FLOW.md),
  [rollback and flush](ROLLBACK_AND_FLUSH.md), and [RISC-V-like subset](TINY_RISCV_SUBSET.md)
- [Asynchronous backend and refinement](ASYNC_BACKEND_REFINEMENT.md),
  [HDL equivalence](HDL_SIMULATION_EQUIVALENCE.md), and [synthesis](SYNTHESIS_AND_POST_SYNTHESIS_VALIDATION.md)
- [Formal verification workflow](FORMAL_VERIFICATION.md), [completeness plan](FORMAL_COMPLETENESS_PLAN.md),
  and [graph invariants](GRAPH_INVARIANT_CHECKER.md)
- [Claims matrix](CLAIMS_MATRIX.md), [open-work catalog](PENDING_WORK.md),
  and [roadmap](ROADMAP.md)

## Tools and measurements

- [Docker EDA](tooling/DOCKER_EDA.md), [toolchain and diagnostics](tooling/EDA_TOOLCHAIN.md),
  and [WSL setup](tooling/WSL_UBUNTU_EDA.md)
- [Artifact reproduction](ARTIFACT_EVALUATION.md), [OpenROAD layouts](tooling/OPENROAD_EDA.md),
  and [benchmark protocol](EVALUATION_PROTOCOL.md)
- [Benchmark suite](BENCHMARK_SUITE.md), [activity and energy](ACTIVITY_AND_ENERGY_EVALUATION.md),
  and [TestCPU paper draft](PAPER_DRAFT.md)
- [Resource-language paper](RESOURCE_LANGUAGE_PAPER.md) — the original language design, case studies and evaluation

## Project maintenance

- [Contributing](../CONTRIBUTING.md)
- [Repository scripts by task](../scripts/README.md)
- [Release workflow](RELEASING.md) and [changelog](../CHANGELOG.md)
- [Release notes for 2.12.0](releases/v2.12.0.md)
