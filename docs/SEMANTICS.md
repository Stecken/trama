# Semantics of the implemented stream core

This document defines the fragment for which the compiler has executable checks. The source front end lowers to TNet. The simulator and hardware emitters consume TNet directly. TIR and THIR in the [design specification](../SPEC.md) describe the proposed architecture. The [operational semantics](OPERATIONAL_SEMANTICS.md) give the transition-level preservation and ownership arguments.

## Types and ownership

Write Γ for reusable data and named service instances, Δ for available stream endpoints, and Σ for the current state of services. In a judgment Γ; Δ ⊢ e : Stream<T>, using a stream removes it from Δ. Parallel operands receive disjoint portions of Δ. A stream can be bound once and must be returned, consumed by an operator or explicitly dropped.

| Premise | Conclusion |
| --- | --- |
| x : Stream<T> in Δ | Reading x transfers its endpoint to the consumer. |
| x : Stream<T>, T copyable | fork(x) yields two independently owned Stream<T> endpoints. Each accepted value appears once on each branch. |
| x : Stream<T>, p : T → Bool | route(x,p) consumes x and sends each value to exactly one of two branches. |
| x : Stream<T>, y : Stream<U> | zip(x,y) consumes the oldest value of each input together and emits a pair. |
| x : Stream<Speculative<T>> | commit_in_order(x) yields Stream<Committed<T>>. The TestCPU window additionally checks fetch identity and order. |
| x : Stream<Committed<UInt<32>>>, m : MemoryService in Γ | An accepted write consumes the committed value and returns Ack while updating Σ[m]. |

A word such as UInt<8> is copyable. Source stream endpoints have linear ownership. RegFile, MemoryService and Counter denote named service instances and cannot travel inside a stream, including through aliases and record fields. Speculative, Committed and Effect payloads carry restricted authority. A tuple, alias or record containing any such payload retains the restriction. Pure map permits direct identity transport of a protected value. Fork, seed injection, or an unchecked pure helper cannot duplicate or manufacture that authority. An explicitly declared committed entry port is a boundary contract on its caller.

## Values, state and order

The implemented enums contain bare tags. The parser rejects a variant with a
payload, including a service handle. Records and tuples can carry typed fields.

For a supported unsigned term of width w, each arithmetic or bitwise result is reduced modulo 2ʷ. For example, adding one to 255 at width eight produces zero. Comparisons use the resulting unsigned values. This rule covers the implemented UInt expression grammar. Signed arithmetic, arbitrary pure helper bodies and complete session-type inference need separate rules and implementations.

For scan with private state s and total update f, consuming x emits s′ = f(s,x) and updates the actor to s′. It changes exactly once per accepted input. Its initial state belongs to that actor. Other actors cannot address it. A service instead exposes shared architectural state through named methods. Two accepted requests r₁, r₂ on the same instance execute as Σ₀ → Σ₁ → Σ₂. FIFO order fixes order on a single request stream. Independent clients require an explicit arbitration or dependency if the program needs one order. Different admissible schedules can produce different final states.

## Rates and progress

For N inputs accepted by a map or a fork, a map produces N words and each fork lane produces N words. A filter can produce any count from zero through N. A zip consumes one word per input per firing. For its inputs to drain, all lanes must deliver equal totals. This equality is necessary. Finite capacities, arrival order, the environment and backpressure also affect progress.

The compiler tracks a symbol for the count on each stream. A fork copies that symbol, a map or buffer preserves it, and a filter starts a fresh symbol. A join whose inputs have the same symbol has a static count-equality derivation. Independent symbols leave an obligation on the input or the predicates. Cyclic graphs fall outside this analysis. The [marked-graph theorem](OPERATIONAL_SEMANTICS.md#progress-in-closed-unit-rate-graphs) treats closed unit-rate cycles with initial data and credit markings.

```mermaid
flowchart LR
    zero["Eight zeroes offered"] --> fork["fork"]
    fork --> filter["filter(x != 0)"]
    fork --> buffer["buffer"]
    filter -->|"0 waiting"| zip["zip"]
    buffer -->|"1 waiting"| zip
    zip -->|"0 outputs"| sink["sink"]
```

Run the counterexample from the repository root:

~~~sh
python -m trama compile examples/unbalanced_zip.trama --simulate examples/unbalanced_zip.inputs.json -o build/unbalanced
~~~

Eight zeroes are offered. The filter discards every accepted zero, while the sibling of the fork supplies a buffered zip lane. Simulation reaches a stuck state with zero words on one join input and one on the other. The input source still has work. The same graph drains with inputs [1, 2, 3]. The report distinguishes the structural rate obligation, the stuck fixture and an exhausted step budget.

## Observable refinement

For a fixed initial state and finite ordered inputs, observe accepted words per output and final service states. A hardware trace refines TNet when one legal TNet firing sequence reproduces **all** of those observations together. For a complete drain, that sequence must consume the inputs and empty the pending queues. Internal actor firings, clock cycles and wire transitions have different time scales. An output sequence alone cannot establish liveness, timing, glitch freedom, or a particular arbitration decision. The [backend argument](ASYNC_BACKEND_REFINEMENT.md) names the compositions with proofs or executable comparisons.

Two models are observationally equivalent in this finite-trace sense if their
sets of complete port traces and corresponding final service states coincide
for each admissible input and initial state. Refinement needs inclusion in
one direction. A fixture replay establishes membership for that observation.

## Reading compiler evidence

The compiler writes per-obligation and graph-level entries to `traceability.json`. Its top-level alignment status describes links among artifacts. Read the `guarantee`, `scope` or node semantics, and the evidence for the particular claim.

| Guarantee | Evidence required |
| --- | --- |
| Proved | A checked derivation for the stated domain. Examples include equal counts propagated from a common fork and an explicitly executed TestCPU commit-window induction. |
| Generated | The compiler emitted an assert statement. A linked bounded harness may have passed for its recorded model and depth. |
| Assumed | The claim depends on an external premise, such as source data stability at physical capture or a fairness condition. |
| Unknown | The claim lacks a derivation, is only described in a comment, or has unresolved verification results. A failed linked harness retains its failure status. |

To exercise the inductive case, run `python -m trama compile examples/testcpu.trama --prove-commit-order -o build/order`. The report links `commit_order_proof.json` from that run. The proof covers the executable commit window for arbitrary nonnegative fetch IDs and redirects. Safety of the whole RTL CPU and physical timing have their own evidence. With `--formal`, the same traceability report links available bounded node and service harnesses, their actual status, their depth and their model.
