# Executable core operational semantics

This document defines the small-step core used to audit TRAMA independently of
the main graph simulator. The executable counterpart is
`trama/core_semantics.py`; exhaustive finite-domain tests are in
`tests/test_core_semantics.py`.

Write a token as `t = (id, value, roots)`. `roots` records linear ownership and
is not available to source programs. A transition is written
`inputs --operator--> outputs`.

- Map: `t --map(f)--> (id(t), f(value(t)), roots(t))`.
- Filter-pass: `t --filter(p), p(t)--> t`.
- Filter-drop: `t --filter(p), not p(t)--> epsilon`; this is an explicit discard.
- Drop: `t --drop--> epsilon`; this is an explicit discard.
- Fork: `t --fork--> (t/0, t/1)`; both outputs retain the same roots and the
  transition is the sole explicit duplication rule.
- Join: one token from every input becomes one tuple token whose root multiset
  is the union of the input root multisets.
- Merge: exactly one available token is preserved. PriorityLeft,
  PriorityRight, and Fair are deterministic only together with their policy
  (and the Fair turn state). An undeclared policy has no transition.
- Service: one request token and service state produce one response token and
  the next service state atomically. Calls are ordered by repeated state
  transition.
- Channel/Buffer: state is a FIFO sequence of length at most its positive
  capacity. Enqueue appends one token only when occupancy is below capacity;
  otherwise backpressure forbids the transition. Dequeue removes only the
  oldest token and is forbidden when empty.

The derived linear invariant is equality of consumed and produced root
multisets, except at the explicitly tagged Fork and Drop/Filter rules. Tests
enumerate map, filter, drop, fork, pairwise join, all two-input merge policies,
and ordered service transitions over a finite token domain. This is bounded
executable evidence, not a machine-checked unbounded theorem.

The executable model also derives a typing judgment for each transition:
map changes `T` to its declared result `U`; filter/drop preserve or eliminate
`T`; fork produces two explicitly owned `T` branches; join produces a tuple;
merge requires equal alternatives; and a service maps its request type to its
declared response type. `type_preservation_holds` checks that the runtime
transition arity and the derived output types agree. The source typechecker
additionally rejects implicit stream duplication, unused linear branches,
binding shadowing, effect calls in pure `map`, invalid service arity, and writes
that do not consume a committed input capability.

Determinism is relative to arbitration policy and service-call order. With both
merge inputs available, PriorityLeft returns the left observation and
PriorityRight returns the right observation; the executable counterexample
records that difference. Thus a graph cannot claim policy-independent
determinism when competing producers reach a merge.
