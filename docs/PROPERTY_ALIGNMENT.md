# TRAMA v0.5 Property Alignment and Semantic Traceability

Status: normative for the v0.5 MVP compiler

TRAMA v0.5 aligns four artifacts for every supported operator:

- the operator semantics document
- the obligation registry
- generated `report.txt`
- generated `properties.sv`
- abstract simulator traces and invariant checks

The goal is traceability. For every operator node in a generated graph, TRAMA
should show what the node means, what obligations it carries, how the simulator
executes it, and what local properties are emitted for it.

## Obligations

An obligation is a named semantic condition attached to an operator semantic
version.

Example:

```text
operator: map.v0.1
obligation: MAP_PRODUCES_ONE
kind: safety
intent: each accepted input token produces exactly one output token
```

Obligation IDs are stable names used across documentation, reports,
simulation-side checks, and generated SVA monitor skeletons.

## Obligation Kinds

Safety obligations state that bad things do not happen. Examples include no
token duplication, no output without input, and no dequeue from an empty buffer.

Liveness obligations state that progress eventually happens under declared
environment assumptions. The current MVP mostly records these in documentation;
the generated SVA monitors are local safety-style skeletons.

Boundedness obligations state that finite resources remain within declared
capacity, such as FIFO occupancy staying within `0..depth`.

Fairness obligations state scheduler or arbiter assumptions. In v0.5, a fair
merge emits `MERGE_FAIRNESS_ASSUMPTION` as an assumption rather than an
assertion.

Assumption obligations state facts provided by the frontend or environment,
such as function purity or declared merge policy.

## Attachment to Semantic Versions

Obligations are attached to semantic versions such as:

- `map.v0.1`
- `filter.v0.1`
- `buffer.v0.1`
- `join.v0.1`
- `fork.v0.3`
- `drop.v0.3`
- `merge.v0.3`
- `map_effect.v0.6`
- `service_call.v0.6`
- `counter.inc.v0.6`
- `speculative_tag.v0.7`
- `commit_in_order.v0.7`
- `regfile.read.v0.7`
- `regfile.write.v0.7`
- `decode.v0.8`
- `read_operands.v0.8`
- `execute_alu.v0.8`

The registry entry for each obligation records:

- semantic version
- obligation ID
- obligation kind
- natural language intent
- simulator check name, when applicable
- SVA monitor name, when applicable
- severity: `assert`, `assume`, `cover`, or `report_only`

## Reports

`report.txt` includes:

- `Operator Semantics`
- `Property Obligations By Node`
- `Obligation Coverage`

The coverage section reports whether each semantic version used by the graph
has:

- documented semantics
- registered obligations
- report rendering
- `properties.sv` emission metadata
- simulator support

## Generated Properties

Every generated property includes comments with:

```text
TRAMA_OBLIGATION
operator semantic version
node id
obligation kind
intent
```

The generated properties are local monitor skeletons. They are intended to make
semantic intent explicit and machine-checkable where possible, but they are not
a complete proof of full asynchronous circuit correctness.

## Simulator Traces

When simulation tracing is enabled, `simulation.json` includes lightweight trace
entries:

- step
- fired node
- operator kind
- consumed tokens
- produced tokens
- buffer occupancy changes
- merge decision when applicable
- service-call state transition when applicable
- commit transition when applicable
- instruction decode/read/execute stage event when applicable

The simulator also performs runtime invariant checks that mirror obligation
intent where the abstract execution model can observe it. These checks validate
the executable semantics; they do not replace formal properties.

## Current Limitations

The v0.5 generated properties are local monitors and assumption skeletons. They
do not prove:

- global asynchronous correctness
- physical timing correctness
- metastability safety
- complete liveness under all environments
- equivalence between generated HDL and a gate-level implementation

TRAMA currently provides traceable obligations, executable graph semantics, and
local property artifacts as a foundation for later formal backends.

TRAMA v0.9 adds HDL/TNet observable simulation equivalence. That comparison
uses the obligation-aligned simulation outputs as observables, but it does not
turn local monitor skeletons into a full RTL proof.

TRAMA v1.0 adds `formal.json` and a reproducible formal-check harness. The
harness records which obligations are assertions, assumptions, covers, or
report-only items and attempts local bounded checks when SymbiYosys is
available.
