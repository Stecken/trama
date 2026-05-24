# TRAMA v0.1 Operator Semantics

Status: normative for the current MVP compiler

This document defines the formal semantic contract for the only stream
operators supported by TRAMA v0.1:

- `map`
- `filter`
- `buffer`
- `zip` / `join`

The compiler must not accept new surface syntax by weakening these contracts.
Every supported operator lowers to a TNet node with a `semantics` identifier,
and generated reports, SVA/property obligations, and tests must refer back to
the contract in this document.

TRAMA v0.3 adds explicit resource operators that relax linear token discipline:
`fork`, `drop`, and `merge`. Their normative semantics are defined in
[EXPLICIT_RESOURCE_OPERATORS.md](EXPLICIT_RESOURCE_OPERATORS.md).

TRAMA v0.6 adds explicit effect/service operators. Their normative semantics
are defined in [EFFECTS_AND_SERVICES.md](EFFECTS_AND_SERVICES.md).

TRAMA v0.7 adds speculative/committed value tags and the RegFile architectural
state service. Their normative semantics are defined in
[SPECULATIVE_COMMIT_DISCIPLINE.md](SPECULATIVE_COMMIT_DISCIPLINE.md).

TRAMA v0.8 adds a minimal instruction execution pipeline. Its normative
semantics are defined in [MINIMAL_EXECUTION_PIPELINE.md](MINIMAL_EXECUTION_PIPELINE.md).

## Common Model

A stream is an ordered asynchronous sequence of linear tokens. A token is
transferred across a channel when that channel completes one bundled-data
four-phase handshake.

The MVP abstracts each completed handshake as a token transfer event:

```text
xfer(c) = one completed transfer on channel c
```

All channels are finite and have positive handshake capacity. Storage introduced
by `buffer(depth = N)` is represented by the buffer node's own capacity, not by
silently making an adjacent wire unbounded.

Unless stated otherwise:

- Operators are deterministic.
- Operators preserve per-stream token order.
- Operators do not duplicate tokens.
- Operators do not discard tokens except where explicitly specified.
- Backpressure is propagated upstream when an operator cannot accept a token.
- Liveness depends on fair handshakes and an eventually accepting downstream.

## `map`

Semantic identifier: `map.v0.1`

### 1. Inputs and Outputs

Input:

```text
in: Stream<A>
f: A -> B pure
```

Output:

```text
out: Stream<B>
```

### 2. Token Consumption Rule

For each firing, `map` consumes exactly one input token from `in`.

### 3. Token Production Rule

For each consumed input token `a`, `map` produces exactly one output token
`f(a)`.

### 4. Ordering Guarantees

If input token `a_i` precedes `a_j` on `in`, then `f(a_i)` precedes `f(a_j)` on
`out`.

### 5. Backpressure Behavior

`map` may accept a new input token only when it can either emit the corresponding
output token or store the in-flight result in bounded internal state. The v0.1
lowering uses no hidden internal queue, so downstream backpressure propagates to
the input.

### 6. Capacity and Boundedness Rules

`map` introduces no storage capacity in v0.1. Adjacent channels remain finite
and must have positive capacity.

### 7. Safety Properties

- No output token appears without one corresponding input token.
- No input token produces more than one output token.
- The output payload is the pure function result.
- Input order is preserved.
- The function must be pure.

### 8. Liveness Assumptions

If an input token is available, the downstream output channel eventually accepts,
and the generated function unit is live, then `map` eventually produces the
corresponding output token.

### 9. Generated SVA/Property Obligations

- `MAP_CONSUMES_ONE`
- `MAP_PRODUCES_ONE`
- `MAP_PRESERVES_ORDER`
- `MAP_BACKPRESSURE`
- `MAP_FUNCTION_PURITY`

### 10. Tests

Compiler tests must validate that `map(f)` lowers to one `Map` node with:

- one input port
- one output port
- `semantics = map.v0.1`
- function metadata naming `f` or the lambda expression
- positive-capacity adjacent channels
- generated report and SVA entries for the obligations above

## `filter`

Semantic identifier: `filter.v0.1`

### 1. Inputs and Outputs

Input:

```text
in: Stream<A>
p: A -> Bool pure
```

Output:

```text
out: Stream<A>
```

### 2. Token Consumption Rule

For each firing, `filter` consumes exactly one input token from `in`.

### 3. Token Production Rule

For each consumed input token `a`, `filter` produces one output token `a` if
`p(a)` is true and produces no output token if `p(a)` is false.

### 4. Ordering Guarantees

`filter` preserves the relative order of all tokens that pass the predicate.

### 5. Backpressure Behavior

If `p(a)` is true, `filter` may complete consumption of `a` only when the
downstream output can eventually accept `a`. If `p(a)` is false, `filter` may
drop `a` without requiring downstream capacity.

### 6. Capacity and Boundedness Rules

`filter` introduces no storage capacity in v0.1. Adjacent channels remain finite
and must have positive capacity.

### 7. Safety Properties

- Every output token corresponds to one consumed input token.
- Passing tokens are not modified.
- Dropped tokens are dropped only because the explicit predicate is false.
- No token is duplicated.
- Passing token order is preserved.
- The predicate must be pure.

### 8. Liveness Assumptions

If an input token is available, the predicate unit is live, and either the
predicate is false or downstream eventually accepts, then `filter` eventually
finishes processing the token.

### 9. Generated SVA/Property Obligations

- `FILTER_CONSUMES_ONE`
- `FILTER_PRODUCES_ZERO_OR_ONE`
- `FILTER_OUTPUT_IMPLIES_INPUT`
- `FILTER_PRESERVES_PASS_ORDER`
- `FILTER_BACKPRESSURE_ON_PASS`
- `FILTER_PREDICATE_PURITY`

### 10. Tests

Compiler tests must validate that `filter(p)` lowers to one `Filter` node with:

- one input port
- one output port
- `semantics = filter.v0.1`
- predicate metadata naming `p` or the lambda expression
- `discard = explicit`
- positive-capacity adjacent channels
- generated report and SVA entries for the obligations above

## `buffer`

Semantic identifier: `buffer.v0.1`

### 1. Inputs and Outputs

Input:

```text
in: Stream<A>
depth: Nat where depth > 0
```

Output:

```text
out: Stream<A>
```

### 2. Token Consumption Rule

`buffer(depth = N)` consumes one input token when its occupancy is less than
`N`.

### 3. Token Production Rule

`buffer(depth = N)` produces one output token when its occupancy is greater than
zero and downstream accepts.

### 4. Ordering Guarantees

The buffer is FIFO. If token `a_i` enters before `a_j`, then `a_i` exits before
`a_j`.

### 5. Backpressure Behavior

When occupancy equals `N`, the buffer is full and must backpressure its input.
When occupancy is zero, the buffer is empty and cannot produce an output token.

### 6. Capacity and Boundedness Rules

The depth must be a positive integer known at compile time. The buffer node owns
exactly `N` token slots. Adjacent channels still have positive finite handshake
capacity, but they do not encode the buffer's storage depth.

### 7. Safety Properties

- Occupancy is always between `0` and `N`.
- No enqueue occurs when full.
- No dequeue occurs when empty.
- Tokens leave in FIFO order.
- No token is duplicated.
- No token is lost.

### 8. Liveness Assumptions

If occupancy is non-zero and downstream eventually accepts, the oldest buffered
token is eventually produced. If the buffer is full and downstream eventually
accepts enough tokens, upstream can eventually enqueue again.

### 9. Generated SVA/Property Obligations

- `BUFFER_CAPACITY_POSITIVE`
- `BUFFER_OCCUPANCY_BOUNDED`
- `BUFFER_NO_ENQUEUE_WHEN_FULL`
- `BUFFER_NO_DEQUEUE_WHEN_EMPTY`
- `BUFFER_FIFO_ORDER`
- `BUFFER_BACKPRESSURE_WHEN_FULL`

### 10. Tests

Compiler tests must validate that `buffer(depth = N)` lowers to one `Buffer`
node with:

- one input port
- one output port
- `semantics = buffer.v0.1`
- `depth = N`
- `N > 0`
- no hidden reassignment of the downstream channel capacity to `N`
- generated report and SVA entries for the obligations above

## `zip` / `join`

Semantic identifier: `join.v0.1`

### 1. Inputs and Outputs

Input:

```text
in0: Stream<A0>
...
inN: Stream<AN>
```

Output:

```text
out: Stream<(A0, ..., AN)>
```

`zip` and `join` are synonyms in v0.1 lowering. Both require arity at least two.

### 2. Token Consumption Rule

For each firing, `join` consumes exactly one token from every input stream.

### 3. Token Production Rule

For each firing, `join` produces exactly one tuple token containing the consumed
input tokens in input argument order.

### 4. Ordering Guarantees

Per-input order is preserved. The kth output tuple contains the kth consumed
token from each input.

### 5. Backpressure Behavior

`join` cannot produce until all inputs have a token and downstream can accept.
If downstream is blocked, `join` backpressures all inputs. If one input is
missing, `join` may hold already-arrived partner tokens only in bounded
operator-local state. The v0.1 lowering uses no hidden unbounded queues.

### 6. Capacity and Boundedness Rules

`join` introduces no unbounded storage. Any skew buffering required by a later
backend must be explicit in THIR or reported as bounded internal capacity.
Adjacent channels must have positive finite capacity.

### 7. Safety Properties

- No output tuple appears before one token from every input has been consumed.
- Each output tuple contains exactly one token from each input.
- Input tokens are not duplicated.
- Input tokens are not discarded.
- Tuple field order matches source argument order.
- Per-input order is preserved.

### 8. Liveness Assumptions

If every input eventually provides the next token, downstream eventually
accepts, and the join control is fair, then `join` eventually produces the next
tuple.

### 9. Generated SVA/Property Obligations

- `JOIN_ARITY_AT_LEAST_TWO`
- `JOIN_CONSUMES_ALL_INPUTS`
- `JOIN_PRODUCES_ONE_TUPLE`
- `JOIN_NO_EARLY_OUTPUT`
- `JOIN_PRESERVES_INPUT_ORDER`
- `JOIN_BACKPRESSURE`

### 10. Tests

Compiler tests must validate that `zip(a, b, c)` or `join(a, b, c)` lowers to
one `Join3` node with:

- three input ports
- one output port
- `semantics = join.v0.1`
- `arity = 3`
- output payload type `(A, B, C)` in source argument order
- positive-capacity adjacent channels
- generated report and SVA entries for the obligations above
