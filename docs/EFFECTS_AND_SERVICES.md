# TRAMA v0.6 Effects and Services

TRAMA v0.6 introduces the first explicit stateful computation model. The goal is narrow: keep the pure token-flow core intact while allowing ordered calls to typed services.

## Pure Computation vs Effectful Computation

Pure operators such as `map`, `filter`, `buffer`, `join`, `fork`, `drop`, and `merge` do not mutate architectural state. A pure `map` may evaluate a pure function and may be reordered or optimized when the token-flow semantics are preserved.

Effectful computation is different. It interacts with a service that owns state. Effects must be visible in the source, visible in TNet, listed in reports, assigned obligations, and modeled by the simulator.

State mutation is forbidden inside pure functions because hidden mutation would break deterministic timing-independent dataflow reasoning. In asynchronous hardware, a hidden write inside `map` would also hide ordering, arbitration, and backpressure requirements from the compiler.

## `Effect<T>`

`Effect<T>` is the type of a stateful interaction that eventually produces a value of type `T`.

In v0.6, `Effect<T>` is not a first-class runtime value that can be stored, duplicated, or treated as `T`. It is represented by explicit service-call nodes and response streams. Effect results are linear resources: the produced response token must be consumed exactly once unless it is explicitly dropped.

The compiler rejects obvious attempts to treat `Effect<T>` as a plain value, including mapping a function that returns `Effect<T>` with pure `map`.

## Services

A service is a state-owning asynchronous component with typed methods. Services are declared at the entry boundary as non-stream parameters.

The only built-in v0.6 service is:

```trama
service Counter {
  inc : UInt<32> -> Effect<UInt<32>>
}
```

`Counter.inc(delta)` consumes one delta token, updates the counter state, and produces the updated counter value.
The unsigned 32-bit state and returned value wrap modulo `2^32`. A generated
Counter receives its initial value through a port and exposes
the current value for observation. The initial value is stable through reset
and the first accepted request.

## Service Request/Response Model

A service call is lowered to an explicit TNet node:

```text
ServiceCall {
  service_id
  service_type
  method
  effect_type
  ordering_domain
}
```

For `Counter.inc`, the node consumes one `UInt<32>` delta token and produces one `UInt<32>` response token. The effect type is recorded as `Effect<UInt<32>>`.

## Source Operator

The source-level v0.6 operator is:

```trama
input |> map_effect(fn x => counter0.inc(x))
```

`map_effect` is the explicit boundary between pure stream transformation and ordered stateful service invocation. Calling `counter0.inc(x)` inside pure `map` is rejected.

## Ordering

Each service instance has an ordering domain:

```text
service:<service_id>
```

An uninterrupted chain of `map_effect(fn x => count.inc(x))` calls can use
one counter. The emitter combines those calls into one update per input
and returns the last response. A merge can also order several input streams
before a counter. Independent writers to the same instance are rejected.
Different counter instances may proceed independently. The schedule and
arithmetic are documented in the [backend refinement](ASYNC_BACKEND_REFINEMENT.md#consecutive-calls-to-one-counter).

## TNet Appearance

`map_effect(fn x => counter0.inc(x))` lowers to a `ServiceCall` node with semantic versions:

- `map_effect.v0.6`
- `service_call.v0.6`
- `counter.inc.v0.6`

The node appears in `tnet.json`, `report.txt`, `properties.sv`, and simulator traces.

## Obligations

The v0.6 service obligations are:

- `EFFECT_NOT_ALLOWED_IN_PURE_MAP`
- `SERVICE_CALL_CONSUMES_ONE`
- `SERVICE_CALL_PRODUCES_ONE_RESPONSE`
- `SERVICE_CALLS_TO_SAME_INSTANCE_ARE_ORDERED`
- `COUNTER_STATE_UPDATES_IN_ORDER`
- `COUNTER_RESPONSE_MATCHES_UPDATED_STATE`

These are local obligations and monitor hooks. They do not constitute a complete proof of arbitrary asynchronous service correctness.

## Simulator Model

The abstract simulator keeps service state outside channel queues. A simulation fixture may specify initial state:

```json
{
  "input": [1, 2, 3],
  "services": {
    "counter0": { "initial": 0 }
  }
}
```

For the counter pipeline, the output is `[1, 3, 6]` and the final service state is `6`.

## MVP Limitations

TRAMA v0.6 intentionally did not implement:

- general service declarations
- memory systems
- multiple methods per service
- service arbitration routers
- CPU pipelines
- RISC-V

TRAMA v0.7 adds a first built-in `RegFile` service plus
`Speculative<T>`/`Committed<T>` metadata; the broader limitations still apply.

## Future Work

Later versions may add:

- `Memory`
- service protocols with multiple request/response phases
- explicit service arbiters and ordering queues
- transactional commit/rollback effects
