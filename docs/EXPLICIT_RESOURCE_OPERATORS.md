# TRAMA v0.3 Explicit Resource Operators

Status: normative for the v0.3 MVP compiler

TRAMA streams are linear by default. `fork`, `drop`, and `merge` are the first
explicit operators that legally relax the default one-producer/one-consumer
resource discipline.

Each operator must be visible in TNet, reported in `report.txt`, and assigned
named formal obligations in generated property artifacts.

## `fork`

Semantic identifier: `fork.v0.3`

### Input and Output Stream Types

Input:

```text
in: Stream<T>
```

Outputs:

```text
out0: Stream<T>
out1: Stream<T>
```

TRAMA v0.3 supports exactly two fork outputs.

### Token Consumption Rule

`fork` consumes one input token only when both output consumers can accept the
duplicated token.

### Token Production Rule

For every consumed input token, `fork` produces exactly one token on `out0` and
exactly one token on `out1`.

### Ordering Guarantees

Each output stream preserves the input token order. The kth token on both
outputs corresponds to the kth input token.

### Backpressure Behavior

Backpressure from either output must backpressure the input. The producer cannot
observe the input token as consumed until both output handshakes have completed.

### Safety Properties

- No output token appears without a corresponding input token.
- Each input token is duplicated exactly once to each output.
- No fork output receives two copies of the same input token.
- Input acknowledgement waits for all required output acceptances.
- Per-output order is preserved.

### Liveness Assumptions

If an input token is available and both downstream outputs eventually accept,
then `fork` eventually completes the duplicated transfer.

### Generated Property Obligations

- `FORK_DUPLICATES_EXACTLY_ONCE`
- `FORK_WAITS_FOR_ALL_OUTPUTS`
- `FORK_NO_EARLY_ACK`
- `FORK_PRESERVES_ORDER`

### Linearity Exception

`fork` is the only v0.3 operator that may turn one input stream into two output
streams. The two outputs are separate linear streams; each output must still
have exactly one consumer unless it reaches an external output boundary or a
future explicit resource operator.

## `drop`

Semantic identifier: `drop.v0.3`

### Input and Output Stream Types

Input:

```text
in: Stream<T>
```

Outputs:

```text
none
```

### Token Consumption Rule

For every input token, `drop` consumes the token explicitly.

### Token Production Rule

`drop` produces no output token.

### Ordering Guarantees

`drop` preserves the input stream's acknowledgement order. Since it has no
output stream, there is no downstream data ordering guarantee.

### Backpressure Behavior

`drop` may backpressure its input while it is unable to complete the explicit
discard handshake. It never waits for an output channel.

### Safety Properties

- Every discarded token is consumed by an explicit `drop` node.
- `drop` has no output ports and emits no tokens.
- `drop` acknowledges only valid input tokens.
- `drop` does not duplicate tokens.

### Liveness Assumptions

If an input token is available and the drop node is live, the token is
eventually consumed.

### Generated Property Obligations

- `DROP_CONSUMES_EXPLICITLY`
- `DROP_NO_OUTPUT`
- `DROP_ACKS_ONLY_VALID_INPUT`

### Linearity Exception

`drop` is the only v0.3 terminal internal consumer that may intentionally end a
stream without producing a downstream stream. `filter` may also discard
individual tokens according to its predicate, and graph outputs may hand tokens
to the environment.

## `merge`

Semantic identifier: `merge.v0.3`

### Input and Output Stream Types

Inputs:

```text
left: Stream<T>
right: Stream<T>
```

Output:

```text
out: Stream<T>
```

TRAMA v0.3 supports exactly two merge inputs. Both input payload types must be
identical.

### Token Consumption Rule

For each firing, `merge` consumes exactly one token from one input stream chosen
by its explicit policy.

### Token Production Rule

For each consumed input token, `merge` produces exactly one output token with
the same payload.

### Ordering Guarantees

`merge` preserves per-input order. It does not impose a total ordering between
the left and right inputs beyond the declared policy.

### Backpressure Behavior

If the output cannot accept, `merge` must backpressure the selected input and
must not consume a token that cannot be emitted. Policy-specific input
backpressure must be reported by the backend.

### Policy

The policy argument is mandatory:

```trama
merge(a, b, policy = PriorityLeft)
merge(a, b, policy = PriorityRight)
merge(a, b, policy = Fair)
```

`RoundRobin` is reserved for a later version.

`Fair` introduces an explicit fairness assumption. `PriorityLeft` and
`PriorityRight` are deterministic but can starve the lower-priority input.

### Safety Properties

- Every output token comes from a valid input token.
- No input token is duplicated.
- Per-input order is preserved.
- The merge policy is explicitly declared.
- Input payload types match.

### Liveness Assumptions

If the selected input has a token and downstream eventually accepts, `merge`
eventually emits the token. Under `Fair`, the compiler emits an additional
fairness assumption for contending valid inputs.

### Generated Property Obligations

- `MERGE_OUTPUT_FROM_VALID_INPUT`
- `MERGE_NO_TOKEN_DUPLICATION`
- `MERGE_PRESERVES_PER_INPUT_ORDER`
- `MERGE_POLICY_DECLARED`
- `MERGE_FAIRNESS_ASSUMPTION` when `policy = Fair`

### Linearity Exception

`merge` is the only v0.3 operator that may combine two input streams into one
output stream. This is not an implicit many-to-one wire connection: the merge
node owns the arbitration policy and must be visible in TNet and reports.

