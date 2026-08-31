# Advanced finite stream operators

TRAMA defines the following executable v1.0 operators for acyclic graphs:

- `delay(init=x)` emits `x` exactly once and then forwards every input in order.
- `scan(init=x, fn=fn (state, value) => ...)` applies one ordered state
  transition per input and emits each updated state.
- `reduce(size=N, fn=fn (left, right) => ...)` divides the input into
  non-overlapping groups of exactly `N`, reduces each group left-to-right, and
  emits one value per complete group. An incomplete final group remains blocked
  pending more input; it is not silently discarded.
- `window(size=N)` divides input into non-overlapping complete groups and emits
  one ordered tuple per group. It has the same incomplete-group behavior.
- `route(stream, predicate)` is bound as
  `let (matching, other) = route(stream, fn x => predicate)` and sends each
  token to exactly one branch. Only the selected branch applies backpressure.

Sizes must be positive compile-time integers. Initial values are integer or
boolean literals in this implementation. Scan/reduce functions and route
predicates are pure. Every operator carries a semantic version, obligation
registry entries, generated SVA traceability, simulator checks, and positive
and negative lowering tests.

Feedback and bounded recursion are deliberately separate: they require an
initial state and a statically declared bound. `feedback(init=x, limit=N,
fn=...)` performs at most `N` ordered state transitions and then applies
backpressure. `iterate(count=N, fn=...)` is bounded recursion implemented by
compile-time unrolling into exactly `N` pure Map nodes; counts outside `0..256`
are rejected. Neither construct can create unbounded runtime recursion.
