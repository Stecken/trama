# TRAMA v0.4 Abstract TNet Simulator

Status: normative for the v0.4 MVP compiler

The TNet simulator executes TRAMA dataflow graphs as an abstract token-flow
machine. It is independent from the SystemVerilog backend and exists to make
the graph semantics executable before protocol elaboration and HDL generation.

The simulator is not a cycle-accurate asynchronous hardware simulator. It is a
deterministic reference semantics for bounded queues, node firing, token
conservation, and graph-level progress.

## Tokens

A simulator token is an owned payload value flowing through a TNet stream. In
the implementation, a token contains:

- a unique simulator token id
- a payload value

Payload values may be integers, booleans, strings, records represented as JSON
objects, lists, tuples, or symbolic values produced when a function cannot be
evaluated concretely.

## Channel Queues

Each TNet channel is modeled as a bounded FIFO queue:

```text
ChannelState {
  id,
  capacity,
  queue<Token>
}
```

A node may enqueue onto a channel only when the channel queue has fewer tokens
than its declared capacity. A node may dequeue only when the channel queue is
non-empty.

## Graph Inputs

Each `Input` node is fed by an external input list keyed by the node id:

```json
{
  "input": [1, 2, 3]
}
```

For multiple graph inputs:

```json
{
  "a": [1, 2],
  "b": [10, 20],
  "op": ["Add", "Sub"]
}
```

An `Input` node fires when it has an unconsumed external token and its outgoing
channel has capacity.

## Graph Outputs

Each `Output` node collects tokens into an output list keyed by the node id. An
`Output` node fires when its input channel has at least one token.

## Node Firing

The simulator runs deterministic microsteps. In each step it scans nodes in TNet
order and fires the first node that can make progress. A fired node consumes and
produces tokens atomically according to its node semantics, except `buffer`,
which may either enqueue into internal storage or dequeue from storage to its
output.

```mermaid
flowchart TD
    scan["Start or resume a microstep"] --> drained{"Inputs and in-flight work drained?"}
    drained -->|Yes| quiet["Quiesced"]
    drained -->|No| limit{"Step budget exhausted?"}
    limit -->|Yes| stop["Report step limit"]
    limit -->|No| enabled{"Any enabled node in TNet order?"}
    enabled -->|No| stuck["Stuck"]
    enabled -->|Yes| fire["Fire the first enabled node and count one step"]
    fire --> scan
```

The simulator supports the v0.3 node set:

- `Input`
- `Output`
- `Map`
- `Filter`
- `Buffer`
- `JoinN`
- `Fork`
- `Drop`
- `Merge`

## Quiescence

A simulation quiesces when all external inputs are consumed, all channel queues
are empty, all buffer storages are empty, and no node can fire.

Quiescence is a successful terminal state.

## Stuck State

A simulation is stuck when it has not quiesced, but a full pass over the graph
finds no fireable node.

Common causes:

- a full downstream channel prevents progress
- a join is missing one input forever
- a malformed graph has no legal consumer or producer
- a bounded cycle has no enabled firing

## Bounded Buffers

`Buffer` nodes own bounded FIFO storage with depth `N`.

Rules:

- If storage is non-empty and the output channel has capacity, the buffer emits
  its oldest token.
- Otherwise, if storage is not full and the input channel has a token, the
  buffer accepts one token into storage.
- Storage occupancy must remain within `0..N`.
- Token order is FIFO.

The simulator prefers output emission before input acceptance so buffers release
pressure when possible.

## Merge Policies

`Merge` supports two input streams and one output stream.

Policies:

- `PriorityLeft`: choose the left input if available, otherwise right.
- `PriorityRight`: choose the right input if available, otherwise left.
- `Fair`: deterministic alternating choice when both inputs are available;
  otherwise choose the available input.

The simulator's `Fair` policy is deterministic so tests are repeatable. It is a
reference scheduling rule, not a complete hardware fairness proof.

## Function and Predicate Evaluation

`Map` and `Filter` may evaluate simple built-in functions and simple lambda
forms used by the MVP examples and tests. Test fixtures may also supply Python
callables for named functions or predicates.

If a `map` function cannot be evaluated, the simulator preserves a symbolic
value containing the function expression and input payload. If a `filter`
predicate cannot be evaluated, simulation raises an error because dropping or
passing a token cannot be guessed.

## Result Object

The simulator returns:

- output streams
- consumed input counts
- produced output counts
- step count
- quiesced/stuck status
- max-step status
- remaining channel queues
- node firing counts
- optional diagnostic messages

When run through the CLI, this result is emitted as `simulation.json` and
summarized in `report.txt`.

## Limitations

The v0.4 simulator does not model:

- electrical timing
- request/ack phase transitions
- metastability
- gate delays
- power or energy
- services/effects
- memory
- protocol-level arbitration internals
- nondeterministic schedules
- simultaneous node firing

It is a graph semantics simulator, not a replacement for HDL simulation or
formal verification.

