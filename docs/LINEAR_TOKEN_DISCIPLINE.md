# TRAMA v0.2 Linear Token Discipline

Status: normative for the v0.2 MVP compiler

TRAMA streams are linear resources. A stream token represents a concrete unit of
data and protocol ownership moving through asynchronous hardware. The compiler
must reject graph structures that would implicitly duplicate, discard, or merge
tokens without an explicit operator that makes the resource behavior visible.

The v0.2 goal is deliberately small:

- no implicit token duplication
- no implicit token loss
- no implicit many-to-one merging

## Streams as Linear Resources

A `Stream<T>` is an ordered asynchronous sequence of linear `T` tokens. Each
token has exactly one logical owner at a time. Passing a token across a channel
transfers ownership from the producer side to the consumer side.

At the TNet level, a stream segment is represented by a channel or by an open
node port that is waiting to become a channel. Every internal stream segment
must have:

- one producer
- one consumer
- positive finite capacity

External graph boundaries are the only ordinary open ends.

## One Producer / One Consumer Rule

For every internal stream:

```text
producer count == 1
consumer count == 1
```

The rule applies both to explicit TNet channels and to node ports:

- A node input port must be driven by exactly one incoming stream unless the
  node is an explicit external input boundary.
- A node output port must feed exactly one outgoing stream unless the node is an
  explicit external output boundary or an explicit discard operator.
- A node output port may not fan out to multiple consumers unless the producer
  is an explicit `fork`.
- A node input port may not receive multiple producers unless the consumer is an
  explicit `merge`.

## External Boundaries

Graph inputs and graph outputs are explicit boundary markers.

Graph input:

- Represented in v0.2 TNet as an `Input` node.
- Has no internal producer.
- May produce exactly one internal stream per output port.

Graph output:

- Represented in v0.2 TNet as an `Output` node.
- Has no internal consumer after the boundary.
- May consume exactly one internal stream per input port.

These are not loopholes. They are the typed interface between the TRAMA graph
and its environment.

## Explicit Exceptions

The current MVP supports these operators:

- `filter`
- `buffer`
- `zip` / `join`

Their linear behavior is:

- `filter` is an explicit conditional discard point. It consumes one token and
  produces zero or one token according to its predicate.
- `buffer` preserves linear ownership. It stores tokens temporarily but does not
  duplicate, drop, or merge them.
- `zip` / `join` consumes one token from each distinct input stream and
  produces one tuple token. This is not a many-to-one merge because every input
  has a named port and the output payload contains one token from each input.

Reserved future explicit operators:

- `fork`: may consume one token and produce multiple owned copies.
- `drop`: may consume one token and produce no output.
- `merge`: may combine multiple producer streams into one stream under an
  explicit arbitration policy.

Until these operators are implemented, the compiler must reject graph shapes
that would require them.

## Why Implicit Fanout Is Forbidden

Implicit fanout duplicates token ownership. In hardware, connecting one
producer to two consumers without an explicit fork raises immediate semantic and
protocol questions:

- Does each consumer receive the same token?
- Can one slow consumer backpressure the other?
- When is the producer allowed to release ownership?
- Are acknowledgements joined correctly?
- Is token duplication intended or accidental?

TRAMA requires a future `fork` operator so the source program and generated
hardware both expose this behavior.

## Why Implicit Discard Is Forbidden

An unconsumed internal stream means tokens may disappear. In asynchronous
hardware, token loss can break protocol progress, hide backpressure bugs, and
make formal token-conservation checks unsound.

TRAMA allows discard only at explicit operators:

- current `filter`, when the predicate is false
- future `drop`
- graph output boundary, which hands the token to the environment

## Why Implicit Many-to-One Merge Is Forbidden

Two producers driving one consumer port create implicit arbitration. In
asynchronous hardware, arbitration affects ordering, fairness, backpressure,
metastability handling, and determinism.

TRAMA requires a future `merge` operator with an explicit policy, such as
priority or round-robin. Until then, multiple producers for one stream are
invalid.

## Relation to Asynchronous Hardware Safety

The linear discipline supports:

- token conservation
- protocol ownership
- explicit backpressure paths
- deterministic dataflow by default
- structurally checkable fanout and merge points
- local reasoning about handshake completion
- clearer generated proof obligations

Without the discipline, a generated asynchronous net could accidentally create
unjoined acknowledgements, dropped requests, duplicate data, unbounded queues,
or hidden arbiters.

## What v0.2 Enforces Now

The v0.2 compiler enforces these TNet invariants:

- A stream with no producer is rejected unless it begins at an `Input` boundary.
- A stream with more than one producer is rejected.
- A stream with no consumer is rejected unless it ends at an `Output` boundary
  or an explicit discard point.
- A stream with more than one consumer is rejected unless it is produced by an
  explicit `Fork` node.
- Multiple channels targeting the same node input port are rejected as an
  implicit merge.
- Multiple channels sourced from the same node output port are rejected as
  hidden fanout unless the producer is an explicit `Fork` node.
- Internal node input ports must have exactly one incoming channel.
- Internal node output ports must have exactly one outgoing channel.

The v0.2 lowering path emits explicit `Input` and `Output` boundary nodes and
validates the generated graph before returning it to later compiler stages.

## Deferred to Later Versions

Later versions may add:

- source-level `fork`
- source-level `drop`
- source-level `merge(policy = ...)`
- linear aliases in the source typechecker
- token-level proofs across optimization passes
- capability-based discard rights
- explicit external service boundary protocols
- richer session-typed merge and arbitration rules
- automatic repair suggestions for linearity diagnostics

These are intentionally deferred. TRAMA v0.2 is a small resource discipline over
the current TNet, not a broad syntax expansion.

