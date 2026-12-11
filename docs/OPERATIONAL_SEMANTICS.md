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

## Preservation across a graph

Take any graph of these primitives with matching port types on connected
channels. Initially all buffered tokens inhabit their declared types. For Map
and Service, require the supplied function or state transition to return its
declared result type. For every finite prefix of an execution, all live tokens
still inhabit the types of their channels. This follows by induction on firings.
The firing premises supply each input type. Each local typing rule then supplies
the type of its new token, and FIFO insertion at its matching output port
preserves the channel type. Channels outside that firing keep their typed
tokens. The argument applies to cycles as well as acyclic graphs because it
uses only the current firing and the induction hypothesis.

For linear ownership, let `R(S)` be the sum of the root multisets of all tokens
in channels and internal FIFO storage at state `S`. Let `I`, `O`, `D`, and `F`
be the cumulative root multisets injected, exported, discarded by Drop or
Filter, and added by Fork. Then `R(S) + O + D = R(S₀) + I + F`. At the initial
state all four cumulative multisets are empty. FIFO moves, Map, Filter-pass,
Join, Merge, and Service preserve the sum locally. Drop and Filter-drop move
the removed roots from `R` to `D`. A Fork retains two copies of the consumed
bag, increasing `R` and `F` by exactly one copy. External inputs and outputs
change `I` and `O` by the bags crossing the boundary. Summing the local change
with the unchanged part of the graph preserves the equality at each step.
These two inductions prove preservation for networks of the stated rules. The
compiler and simulator still need a correspondence proof relating their full
operator implementations to those rules.

## Observable order under composition

Consider an acyclic graph built from the operators above. Fix the finite input
FIFO streams, the initial buffer and service state, and the total pure
functions. Consider complete executions that consume those input streams and
drain the pending work. If each shared service instance receives all its
requests through a single ordered stream and each merge has the same sequence
of selected input indices across the executions, the resulting output streams
and final service state are unique. A merge with only one live input meets the
selection condition without a supplied arbitration trace.

To prove the result, order the nodes topologically. The input streams are
fixed. For a node whose incoming streams are already determined, FIFO fixes
the token at each consumed position. Map applies the same function at each
position. Filter selects the same positions, and Drop produces an empty
stream. Fork reproduces the ordered stream on each output. Join pairs tokens
by their position on each input and stops when no full tuple remains. A buffer
preserves order. A service runs its deterministic transition on each request
in sequence, making both its responses and its final state unique by induction
on the request count. A fixed sequence of merge choices selects a unique next
FIFO head at each position. The outgoing streams of each node are therefore
fixed by induction on the topological order. Capacity and backpressure can
exclude some executions from completing. The result applies to executions
that complete and to the order of tokens on each output.

With both merge inputs ready, the fixed priority and, for Fair, the stored turn
determine the local choice. With different arrival orders even a fixed policy
can produce different observable streams. In the executable witness
`merge_arrival_counterexamples`, the left input supplies `[1]` and the right
supplies `[2]`. If the merge fires before the second input arrives, it emits
`[1, 2]` or `[2, 1]` according to the two arrival orders for each of
PriorityLeft, PriorityRight and Fair. Fair has no choice of lane when only one
is ready. This also gives graph-level counterexamples by wiring two independent
producers to the merge and observing its output.

## Progress in closed unit-rate graphs

Model a bounded FIFO of capacity `c` between two atomic firings as a forward
place with `m` data tokens and a reverse place with `c − m` free slots. A
firing consumes one token from every incoming place and produces one on every
outgoing place. A buffer is represented by a receive firing and a send firing
with a bounded internal FIFO. The theorem applies to the closed, weakly
connected graph formed from Map, Buffer, Fork and Join with unit rates and total
operators. An execution is maximal when its scheduler keeps taking an enabled
firing as long as one is available.

For any directed simple cycle of places the sum of its markings is invariant.
Every firing on that cycle removes one token and adds one token on the cycle.
Places remain nonnegative. Therefore a cycle whose initial sum is zero stays
empty and permanently blocks its members. Conversely, if every directed
cycle initially contains a token, a deadlocked marking is impossible. At a
deadlock, each firing would have an empty predecessor place. Following such
predecessors in the finite graph would find a cycle of empty places, violating
its invariant. The certificate checks the initial condition by topologically
ordering the zero-marking dependency graph and returns a cycle when that graph
is cyclic.

Every maximal execution is then infinite. Some firing must occur infinitely
often because there are finitely many firings. For each FIFO, the difference
between its producer and consumer firing counts remains bounded by its
capacity, since their difference plus the initial occupancy is its current
occupancy. Weak connectivity propagates infinite firing counts to every
firing. The result allows arbitrary choices among enabled firings and does not
give a time bound. External sources, merge arbitration, variable-rate
operators and physical timing need separate progress contracts.

`python3 scripts/formal/check_marked_progress.py` reproduces the positive seeded-ring
certificate and the negative empty-ring witness in `build/marked_progress.json`.
