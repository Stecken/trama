# TRAMA: A Functional Resource Language for Verifiable Asynchronous Hardware

This manuscript describes the original TestCPU artifact. Its experimental results and future-work sections refer to that version. The [claims matrix](CLAIMS_MATRIX.md) records what later versions have demonstrated.

## Abstract

TRAMA, the Typed Resource Asynchronous Mesh Architecture, is a language and compilation method for expressing asynchronous hardware as functional token-flow programs. The programmer specifies a typed network of linear resources. Tokens travel over finite channels, stream operators transform them, and services hold architectural state. Effects make mutation explicit. A `Speculative<T>` value must cross a commit boundary before it can update persistent state.

We describe the language, its resource discipline, the compiler and its four-phase bundled-data backend. The prototype includes an executable TNet graph, structural SystemVerilog, token accounting, graph invariant checks, reference simulation, HDL/TNet comparisons where tools are available, local formal harnesses and an abstract activity and energy model. Three case studies exercise different features: an event pipeline, TestCPU and a set of structured instruction tokens inspired by RISC-V. The experiments establish which semantic checks can be reproduced. Full CPU correctness, physical timing closure and calibrated energy remain outside the evidence in this manuscript.

**Keywords** — asynchronous hardware, functional languages, linear types, dataflow, hardware compilers, formal verification, SystemVerilog.

## 1. Introduction

A global clock simplifies coordination in synchronous circuits. Even when useful activity is sparse, control and interfaces still operate on a global schedule. Clock gating reduces some of the cost of idle cycles. Local handshakes offer a different way to coordinate event-driven pipelines, elastic stages and accelerators with long idle periods.

Local communication introduces its own design obligations. A producer must hold its data until a receiver can accept it. Buffers and arbiters must preserve ownership, and cycles need storage if tokens are to make progress. A mistake can duplicate a token, lose an event, stall a cycle indefinitely or write architectural state out of order.

TRAMA investigates how much of this coordination a compiler can derive from typed streams, linear resources, explicit effects and protocol contracts. The compiler elaborates the network and its buffers, emits HDL and produces reports and proof obligations tied to the graph.

> Can a restricted functional language with linear streams, explicit effects and typed protocols compile to asynchronous handshake hardware while generating useful safety and progress properties?

The prototype addresses a restricted class of event-oriented accelerators and pipelines. The contribution is a reproducible method for studying these designs. Metastability, tapeout readiness and correctness of arbitrary asynchronous hardware require additional evidence.

## 2. Contributions

1. **A resource language for asynchronous hardware.** Streams, tokens, channels, effects and services appear in source programs. The backend supplies the `req` and `ack` signals.
2. **Explicit changes in token count and order.** The programmer marks fanout, discard, conditional selection and arbitration with `fork`, `drop`, `filter` and `merge`.
3. **A common graph for compilation and evaluation.** TNet drives simulation, HDL generation, token accounting, structural checks and activity reports.
4. **Traceable verification results.** Reports distinguish static checks, reference simulation, observable equivalence, synthesis and local proofs. A placeholder, incomplete check or tool failure retains its own status.

## 3. Semantic model

A TRAMA program denotes a network of interacting computations. Its main entities are:

```trama
Token<T>
Stream<T>
Channel<T, Protocol, Capacity>
Node
Service
Effect<T>
Speculative<T>
Committed<T>
```

A `Stream<T>` carries a sequence of linear tokens with payload `T`. An elaborated `Channel<T, P, C>` specifies the payload type, protocol `P` and finite capacity `C`. A node can fire when its required inputs are available and its output channels can accept the results. Source-level firings have no global clock.

At a graph boundary, a token has one consumer unless an explicit operator specifies a different cardinality. A map consumes and produces one token. A filter consumes one and produces zero or one. A fork produces a copy for each arm when all arms can accept it. A merge selects one producer according to its declared policy.

These rules give the compiler a conservative account of token flow. Reports identify nodes that preserve, select, duplicate or join tokens and nodes that depend on arbitration. This account also supplies inputs to the structural checker and the activity model.

## 4. Source language

The source MVP supports fixed-width integers, booleans, records, enums, pure functions and stream pipelines. This event pipeline classifies each input, transforms retained events and buffers the result:

```trama
fn pipeline(input: Stream<Event>) -> Stream<Event> {
  input
    |> filter(fn e => classify(e) != Drop)
    |> map(transform)
    |> buffer(depth = 2)
}
```

A pure function can become combinational logic with handshake control. A call that mutates state uses `map_effect` and names its service:

```trama
fn writeback(results: Stream<Committed<Result>>, regs: RegFile) -> Stream<Ack> {
  results |> map_effect(fn r =>
    regs.write(r.rd, r.value)
  )
}
```

The compiler rejects an architectural write from a speculative value. The following sequence makes the commit boundary explicit:

```trama
results
  |> map(fn r => speculative(r))
  |> commit_in_order
  |> map_effect(fn committed =>
       regs.write(committed.rd, committed.value))
```

Unrestricted recursion, unbounded dynamic allocation, runtime higher-order behavior and unguarded recursive protocols fall outside the MVP. The restriction keeps the generated hardware finite and makes its obligations inspectable.

## 5. Compilation pipeline

The proposed compiler architecture separates source semantics, network structure and protocol elaboration:

```text
source.trama
  -> parser
  -> AST
  -> typechecker
  -> linearity checker
  -> effect checker
  -> protocol/session checker
  -> normalized core
  -> TIR
  -> TNet
  -> buffer/cycle analysis
  -> THIR
  -> protocol elaboration
  -> formal property generation
  -> SystemVerilog / netlist generation
  -> simulation and reports
```

The original prototype implements part of this architecture. TNet records nodes, ports, channels, payload types, protocols, capacities, effects, arbitration sites and source metadata. The same representation produces `tnet.json`, `graph.dot`, simulation traces, structural checks and backend inputs. The [source compiler guide](SOURCE_COMPILER.md) shows the executable path.

In the proposed architecture, THIR represents protocol components such as fork, join, FIFO, map, filter, merge, arbiters and service adapters. The initial backend uses four-phase bundled-data handshakes:

```text
sender places data
sender raises req
receiver samples data and raises ack
sender lowers req
receiver lowers ack
```

The backend states the data-validity and delay assumptions explicitly. The original experiments did not measure whether a routed circuit met those assumptions.

## 6. Graph invariants

Version 2.9 introduced native TNet checks that run before HDL simulation, synthesis or external formal tools. Each channel must have one producer and one consumer. Fanout, discard, merge and arbitration must be explicit. A cycle must contain storage such as a buffer, delay or FIFO.

Service calls carry an ordering domain. Architectural-state services have a visible writer restriction, speculative and committed values have distinct boundaries, and architectural writes require committed values. These checks catch structural errors early. Liveness, functional equivalence and physical timing have separate verification requirements.

## 7. Effects, services and architectural state

Persistent components are services. The prototype supplies `RegFile` and `MemoryService`. TestCPU fixes register `x0` at zero. A `RegFile` write consumes a `Committed<T>` value.

`MemoryService` uses 32-bit byte addresses aligned to four bytes. Reads from absent words return zero. Writes mask the committed value to 32 bits. Calls to one service share `ordering_domain=service:<id>`.

Treating registers and memory as typed protocol endpoints preserves the location of each read and write in the graph, together with the ordering domain and obligations for that call.

## 8. Demonstrators

### 8.1 Event pipeline

```text
Input -> Filter -> Transform -> FIFO(depth=2) -> Output
```

This case exercises filtering, mapping, FIFO capacity, backpressure and token accounting. A filter may suppress a word, a map emits one word per input, and the FIFO preserves the order of accepted words within its capacity.

### 8.2 TestCPU

TestCPU is a minimal processor-like demonstrator. Its graph exposes the progression from an instruction token to an acknowledged architectural effect:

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

The instruction set includes `Nop`, `MovImm`, `Add`, `AddImm`, `Sub`, `And`, `Or`, `Xor`, `Load`, `Store`, `Jump`, `Beq` and `Bne`. Loads and stores use `MemoryService`. The branch and jump model follows a reference PC and records decisions. Since version 2.4 the artifact also records bounded flush and rollback traces for taken redirects. Comparing the final state to a sequential interpreter tests the executed fixture. The scope of subsequent formal results is recorded in the [formal completeness plan](FORMAL_COMPLETENESS_PLAN.md).

### 8.3 Tiny RISC-V-like subset

Version 2.5 added structured tokens for `ADD`, `ADDI`, `SUB`, `AND`, `OR`, `XOR`, `LW`, `SW`, `BEQ` and `BNE`. They map to existing TestCPU operations and exercise arithmetic, memory and branches in a more familiar vocabulary. Binary decoding, ABI, ELF, privilege, CSRs, traps, atomics, fences and full RISC-V memory semantics are outside this layer.

## 9. Experimental evaluation

Three local Python runs exercised TNet simulation, activity counting and abstract energy estimation:

```sh
python3 -m trama examples/event_pipeline.trama \
  --simulate examples/event_pipeline.inputs.json \
  --activity --energy \
  -o build/paper_event_pipeline_energy

python3 -m trama examples/testcpu.trama \
  --simulate examples/testcpu.inputs.json \
  --activity --energy \
  -o build/paper_testcpu_energy

python3 -m trama examples/tiny_riscv.trama \
  --simulate examples/tiny_riscv.inputs.json \
  --activity --energy \
  -o build/paper_tiny_riscv_energy
```

| Case | Nodes | Channels | Simulation | Reference | Abstract energy | Energy per instruction or input event |
| --- | ---: | ---: | --- | --- | ---: | ---: |
| Event pipeline | 5 | 4 | `quiesced=True`, `stuck=False` | n/a | 8.5 | 2.83 per input |
| TestCPU | 8 | 7 | `quiesced=True`, `stuck=False` | `reference_match=True` | 85.6 | 10.7 |
| Tiny RISC-V-like | 8 | 7 | `quiesced=True`, `stuck=False` | `reference_match=True` | 175.5 | 11.7 |

The event pipeline executed 14 node firings and 18 channel transactions, using 4.25 abstract units per output token. TestCPU recorded 64 firings, 112 channel transactions and eight `regs0.write` calls. The Tiny RISC-V-like fixture recorded 120 firings, 210 transactions, 15 register writes, two memory reads and two memory writes. The configurable weights allow comparisons under the same cost model. These figures carry no calibration in watts or joules.

### 9.1 Local formal result

The original evaluation also ran:

```sh
python3 -m trama examples/testcpu.trama \
  --formal --formal-depth 10 \
  -o build/paper_testcpu_formal
```

The local `sby` generated a Yosys command, `hierarchy -smtcheck`, that the installed version could not execute. The run returned `status=failed`. Its `formal.json` recorded a tool compatibility failure and `formal_completeness.status=not_complete`. This example motivated separate reporting for incompatible tools, placeholders, incomplete checks and successful proofs.

## 10. Evidence

Static checks cover types, linearity, effects, services, capacities and graph invariants. Executable evidence comes from the TNet simulator and its token, buffer, service, commit and memory traces, together with the sequential reference. HDL evidence comes from structural SystemVerilog, testbenches and observable comparison. Yosys validates synthesis when available.

Bounded local harnesses check components, services, commit, pipeline invariants and effect discipline. The activity model counts TNet events and applies configurable energy weights. Formal reports distinguish checked, report-only, placeholder, unsupported, failed, skipped and incomplete obligations. Each result describes what its method actually observes.

## 11. Related work

Kahn process networks supply a denotational model for asynchronous dataflow [1]. CSP gives a formal account of communication through channels [2]. Micropipelines demonstrate elastic event-driven pipelines with local handshakes [3]. Linear types describe values as consumable resources [4], and session types express communication protocols in types [5].

TRAMA brings these ideas together in a hardware compiler. Linear resources may become physical tokens, state effects become services, and protocols become handshake channels. The compiler emits formal obligations alongside HDL and evidence reports. Programmers describe typed flows and contracts at source level.

### Comparison with prior implementations and proofs

Teak is a particularly close precedent. It compiles Balsa to asynchronous token-flow components and examines the performance implications of that representation. A TRAMA comparison should therefore identify the source resource restrictions, observable traces and physical costs on a common workload. A token-flow intermediate representation alone establishes little about originality. [Teak, ACSD 2009](https://research.manchester.ac.uk/en/publications/teak-a-token-flow-implementation-for-the-balsa-language/)

Kôika offers a comparison for ordered effects. Its Coq development relates rule execution to generated circuits. For asynchronous hardware specifically, Wu describes translation validation at the microarchitecture level, verification of logic and circuit refinements, and integration with layout checks. For TRAMA the corresponding compiler claim would need a relation covering shared-service state, canceled tokens and accepted port histories together across every supported lowering. The current [refinement results](ASYNC_BACKEND_REFINEMENT.md) specify the narrower classes for which evidence exists. [Kôika, PLDI 2020](https://dspace.mit.edu/entities/publication/c801f5ba-16bf-4ae7-b349-c385c431d917) · [Wu, Yale 2023](https://elischolar.library.yale.edu/gsas_dissertations/1168/)

Lee and Messerschmitt derive static schedules for dataflow systems with fixed token rates. A TRAMA filter can choose its rate from the data, which leaves input-balance conditions for a downstream join. Session calculi also establish deadlock freedom for specific typing and communication disciplines. Applying such a result to TNet would require relating finite FIFO capacity, fork acknowledgments and predicate-dependent consumption to the premises of that calculus. The current compiler exposes the unresolved condition and provides a [stuck execution](SEMANTICS.md#rates-and-progress). [Static scheduling of synchronous dataflow](https://ptolemy.berkeley.edu/publications/papers/87/staticscheduling/) · [Deadlock freedom in asynchronous cyclic process networks](https://lmcs.episciences.org/14412/pdf)

The [backend comparison](STREAM_BACKENDS.md#related-work-and-research-scope) covers ACT, Dynamatic, Dahlia and CIRCT Handshake. These comparisons identify relevant prior claims and testable differences. The survey is selective and does not establish academic priority.

## 12. Limitations of the original artifact

The source language, session types and refinements cover a restricted domain. TestCPU is a demonstrator, and the Tiny RISC-V-like layer accepts structured tokens. Memory lacks byte lanes, atomics, MMIO, caches and a hierarchy. Branch and flush evidence in the original study came from bounded simulation and reference comparison.

The original local harnesses were bounded. Global liveness and fairness, general CPU refinement and physical HDL/TNet equivalence remained open. Yosys synthesis established tool acceptance. The activity weights represented abstract estimates.

## 13. Future work identified in the original study

The proposed verification work included a formal TestCPU reference, a relation between the pipeline and architectural state, instruction-by-instruction refinement including memory and control, and explicit liveness assumptions. Language goals included richer protocol types, SMT-checkable refinements, capacity inference, feedback with progress proofs and broader source syntax.

The evaluation plan called for a matched synchronous baseline, VCD/SAIF activity, post-synthesis power estimation, technology-specific calibration and larger event-driven workloads. The [work catalog](PENDING_WORK.md) tracks the progress and remaining obligations for these goals.

## 14. Conclusion

TRAMA makes asynchronous coordination a compilation problem. A typed network of linear tokens, channels and explicit effects gives the compiler enough structure to emit handshake HDL and trace each design decision through simulation, structural checks and reports.

The prototype demonstrates a path from restricted functional programs to executable TNet graphs, SystemVerilog, reference comparisons and activity metrics. Making ownership, storage, arbitration and commit visible in the same representation lets a reviewer inspect both the generated design and the evidence required to support its claims.

## References

[1] G. Kahn. "The semantics of a simple language for parallel programming."
Proc. IFIP Congress 74, 1974.
https://cir.nii.ac.jp/crid/1570854176032488448?lang=en

[2] C. A. R. Hoare. "Communicating Sequential Processes." Communications of the
ACM, 21(8), 1978. https://cacm.acm.org/research/communicating-sequential-processes-2/

[3] I. E. Sutherland. "Micropipelines." Communications of the ACM, 32(6),
720-738, 1989. https://doi.org/10.1145/63526.63532

[4] P. Wadler. "Linear Types can Change the World!" Programming Concepts and
Methods, 1990. https://dblp.org/rec/conf/ifip2/Wadler90

[5] V. T. Vasconcelos and N. Yoshida. "Language Primitives and Type Discipline
for Structured Communication-Based Programming, Subject Reduction and Type
Safety Theorems." Technical report, 2006, discussing the original
Honda-Vasconcelos-Kubo session typing system. http://hdl.handle.net/10451/14108
