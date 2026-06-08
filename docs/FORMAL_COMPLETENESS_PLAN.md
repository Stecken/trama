# Formal Completeness Plan

TRAMA v2.10 responds to a stricter verification goal: before moving into Path C,
the project should make the path toward a complete formal proof explicit and
reduce duplication in the formal infrastructure.

TRAMA v2.11 builds on this by closing the local effect/service placeholders
that can be checked with a bounded harness. That improves required coverage but
does not complete the full CPU proof.

This document is deliberately conservative. TRAMA does not yet have a complete
formal proof of TestCPU or any richer CPU-like design. Current evidence remains:

- static graph invariants
- bounded local primitive checks
- bounded state-service checks
- bounded commit-discipline checks
- bounded pipeline invariant checks
- simulation/reference matching
- HDL/TNet observable equivalence when HDL simulators are available
- synthesis sanity checking when Yosys is available

## What Complete Formal Proof Means

A complete TestCPU formal proof would require all of the following:

- every required semantic obligation is checked, with no placeholder or
  unsupported required obligations
- no obligation needed for the claim remains report-only
- every checked assertion passes under the selected formal toolchain
- RegFile and MemoryService models are tied to the architectural state used by
  the pipeline proof
- decode, operand read, execute, commit, writeback, memory access, control flow,
  and flush/rollback are checked in one coherent proof story
- final architectural state is proven equivalent to a formal reference model,
  not only compared by simulation
- assumptions are explicit, minimal, and audited
- liveness/fairness claims are either proven under a valid fairness model or
  excluded from the claim
- tool failures remain failed, not skipped or incomplete

## Current Status

TRAMA v2.10 reports a `formal_completeness` object in `formal.json`.

The expected current status is:

```json
{
  "status": "not_complete",
  "claim": "bounded_local_formal_only"
}
```

This is not a regression. It prevents the project from accidentally presenting
bounded local checks as full CPU correctness.

## Refactor In v2.10

The formal flow now separates reusable coverage/completeness logic into
`trama/formal_metrics.py`.

That module owns:

- formal obligation coverage metrics
- harness-family metrics
- service/commit/pipeline checked ratios
- complete-proof criteria
- the conservative proof claim summary

`trama/formal.py` still owns tool discovery, artifact generation, command
execution, transcript parsing, and harness rendering. This keeps existing CLI
behavior stable while making the verification bookkeeping easier to test.

## Remaining Proof Work

The next verification work should focus on proof architecture rather than more
report text:

1. Build a formal TestCPU reference model.
2. Connect the pipeline state to that reference model.
3. Prove instruction-by-instruction refinement for the current ISA subset.
4. Add bounded-to-inductive structure for in-order progress and state updates.
5. Model memory ordering in a proof-friendly way.
6. Decide which liveness claims are in scope and add fairness assumptions only
   when they are explicit and justified.
7. Remove or prove report-only obligations one family at a time.

## Non-Claims

TRAMA v2.11 still does not claim:

- full formal CPU correctness
- unbounded liveness
- silicon-proven ASIC behavior
- timing closure
- joule-level energy or real power accuracy

Those claims require generated evidence that does not exist yet.
