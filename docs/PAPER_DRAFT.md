# Typed Resource Asynchronous Mesh Architecture: A Reproducible TestCPU Artifact

This manuscript describes the original TestCPU paper artifact. See the
[current evidence](CLAIMS_MATRIX.md) and [reproduction guide](ARTIFACT_EVALUATION.md)
for the repository version.

## Abstract

TRAMA, the Typed Resource Asynchronous Mesh Architecture, is a prototype
compiler and executable methodology for describing asynchronous token-flow
hardware with explicit resource ownership. This artifact freezes the first
end-to-end demonstration around TestCPU, a minimal processor-like design that
uses typed instruction tokens, a RegFile architectural state service,
speculative and committed value states, executable TNet semantics, generated
SystemVerilog, HDL/TNet observable equivalence, Yosys synthesis validation,
bounded local formal checks, and weighted activity/energy evaluation. TestCPU
is not RISC-V and not a complete CPU. In the current artifact, TestCPU
simulation reports `reference_match=True`, HDL equivalence reports
`match=True`, Yosys synthesis reports `synthesis_passed`, formal status is
`incomplete` with `failed_assertions=[]`, all runnable local `.sby` checks pass,
and activity/energy evaluation reports 85.6 abstract energy units, or 10.7
abstract energy units per instruction. These results are methodology evidence,
not silicon signoff.

## Introduction

Asynchronous hardware can reduce unnecessary work by making control and data
movement event-driven. However, practical asynchronous design remains difficult
because correctness obligations are often distributed across protocol logic,
resource arbitration, dataflow structure, and implementation-specific timing
assumptions. TRAMA explores a compiler-centered approach: express computations
as typed token-flow graphs, make resource effects explicit, execute the graph
as an abstract model, and emit traceable implementation and validation
artifacts.

This paper draft describes the v2.0 artifact release. The release does not add
new language features. It freezes a reproducible TestCPU demonstration and
documents what the current implementation can and cannot claim.

## Motivation: Asynchronous Hardware Needs Better Abstractions

Asynchronous circuits replace a global clock with local handshakes and explicit
availability. This can make computation naturally event-driven, but it also
moves complexity into protocol composition, buffering, ordering, and resource
ownership. Designers need abstractions that preserve the benefits of
asynchronous execution while exposing enough structure for simulation, HDL
generation, formal checks, synthesis, and activity accounting.

TRAMA's working hypothesis is that a typed token-flow IR with linear resource
discipline can make asynchronous hardware methodology more reproducible. A
token is consumed, transformed, duplicated, discarded, merged, or committed only
through explicit operators. This reduces hidden fanout and hidden effects, and
it gives each compiler artifact a common semantic spine.

## Background: Asynchronous Handshakes, Dataflow, Linear Resources

The generated backend models bundled-data four-phase `req`/`ack` components.
In this setting, local components communicate through explicit availability and
acceptance events rather than clocked global sampling. TRAMA does not claim to
solve physical delay matching, metastability, or layout-level timing closure in
v2.0. Those concerns remain documented limitations.

The dataflow view treats computation as tokens moving through operators. Linear
resource discipline prevents implicit duplication, implicit discard, and
implicit many-to-one merge. Explicit `fork`, `drop`, and policy-declared
`merge` operators make exceptions visible.

## TRAMA Overview

TRAMA lowers a small source language into TNet, a typed token-flow graph. The
compiler then emits:

- `tnet.json` and `graph.dot`
- generated SystemVerilog and async component shells
- `properties.sv` with traceable obligations
- abstract TNet `simulation.json`
- HDL/TNet `equivalence.json`
- ASIC/Yosys flow metadata and synthesis reports
- `formal.json` with checked/report-only/placeholder/unsupported categories
- `activity.json` and `energy.json`

The artifact focuses on reproducibility and honest classification. A skipped,
incomplete, failed, or passed status must mean a distinct thing.

## Operator Semantics

TRAMA attaches semantic versions and obligations to each supported operator.
Examples include `map.v0.1`, `buffer.v0.1`, `fork.v0.3`,
`commit_in_order.v0.7`, and TestCPU-specific `testcpu.*.v1.9` obligations.
The same obligation IDs are threaded through reports and generated SVA comments.

## Linear Token Discipline

The compiler rejects implicit fanout, implicit discard, and implicit
many-producer merges. A value may be consumed once unless the program uses an
explicit operator that explains the exception. This discipline is central to
making token accounting and hardware activity visible.

## Explicit Resource Operators

`fork` duplicates a token into two output streams. `drop` consumes a token
without producing an output. `merge` combines two streams through a declared
policy. These operators are intentionally explicit because they change token
cardinality or ordering.

## TNet Executable Semantics

The abstract simulator executes TNet directly. It tracks node firings, channel
transactions, buffer occupancy, service calls, commit events, instruction
pipeline traces, final RegFile state, and reference comparison status. For
TestCPU, the simulator emits instruction, decoded, operand-read, execution,
commit, and writeback traces.

## Effects and Services

Effects are represented as services rather than hidden function calls.
`map_effect` lowers to an explicit `ServiceCall`. The artifact includes
`Counter` and `RegFile` services. RegFile writeback is architectural state and
is therefore protected by the speculative/committed discipline.

## Speculative/Committed Architectural State

Values that may affect architectural state must pass through `speculative` and
`commit_in_order` before RegFile writeback. The compiler rejects speculative or
plain RegFile writes. This is a type/metadata discipline plus simulator
invariant, not a full out-of-order or rollback system.

## TestCPU Demonstrator

TestCPU is a minimal processor-like graph:

```trama
fn testcpu(instrs: Stream<Instr>) -> Stream<Ack> {
  instrs
    |> decode
    |> read_operands(regs0)
    |> execute_alu
    |> map(fn r => speculative(r))
    |> commit_in_order
    |> map_effect(fn committed => regs0.write(committed.rd, committed.value))
}
```

Supported instructions are `Nop`, `MovImm`, `Add`, `AddImm`, `Sub`, `And`,
`Or`, and `Xor`. Registers are `0..31`; `x0` is fixed zero. The reference
interpreter executes the fixture sequentially and compares its final RegFile
state against simulation.

For the release fixture, the final register state matches the reference:

```text
regs0 = {0: 0, 1: 10, 2: 20, 3: 30, 4: 20, 5: 20, 6: 30, 7: 25}
```

## HDL Generation and Equivalence

TRAMA emits SystemVerilog artifacts and a testbench. HDL simulation is compared
against normalized TNet observables. In this artifact run, HDL equivalence
reports `match=True`. This is a backend validation bridge, not a claim that the
generated design is silicon-proven.

## Synthesis Flow

The Yosys flow validates generated HDL syntax and synthesis acceptance. For
TestCPU, Yosys reports `synthesis_passed`. The generated netlist and reports are
prototype artifacts and are not signoff ASIC deliverables.

## Formal Harness and Coverage

The formal flow separates checked, report-only, placeholder, unsupported,
failed, skipped, and incomplete obligations. In the TestCPU artifact, formal
status is `incomplete` with `failed_assertions=[]`. All runnable local `.sby`
checks pass under OSS CAD Suite. TestCPU global/reference obligations remain
simulation/reference or report-only obligations; full design correctness is not
proved.

## Activity and Energy Evaluation

Activity is computed from traced TNet events. Energy is a weighted activity
estimate in abstract units, not joules. For the TestCPU fixture, the artifact
reports:

- total weighted energy: 85.6 abstract units
- energy per instruction: 10.7 abstract units

These numbers are useful for comparing methodology variants under the same
weights, not for claiming real silicon power.

## Limitations

- TestCPU is not RISC-V and not a full CPU.
- There are no load/store, branch/jump, memory service, interrupts, exceptions,
  caches, rollback, flush, or out-of-order execution.
- HDL equivalence is observable-level validation, not transistor-level proof.
- Yosys synthesis is prototype validation, not ASIC signoff.
- Formal verification is local and bounded; full design correctness is not
  proved.
- Energy is a weighted activity estimate in abstract units, not calibrated
  joule-level power analysis.

## Future Work

Future versions may add explicit memory services, load/store, branch/jump,
rollback and flush tokens, post-synthesis power estimation, VCD/SAIF activity
import, and a small RISC-V subset. Those features are deliberately excluded
from the frozen v2.0 artifact.

## Conclusion

TRAMA v2.0 freezes a reproducible research artifact around TestCPU. The
artifact demonstrates an end-to-end asynchronous token-flow methodology: typed
operators, linear resources, explicit effects, architectural state discipline,
reference simulation, HDL equivalence, synthesis validation, local bounded
formal checks, and abstract energy evaluation. The central contribution is not
a finished CPU or silicon-ready implementation, but a coherent and reproducible
path for evaluating asynchronous token-flow hardware ideas.
