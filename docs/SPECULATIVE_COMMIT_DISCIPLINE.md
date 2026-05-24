# TRAMA v0.7 Speculative/Committed Discipline

TRAMA v0.7 introduces the first architectural state discipline. The goal is to let speculative token-flow computation exist without allowing speculative values to mutate committed architectural state.

## Architectural State

Architectural state is persistent machine-visible state. In v0.7, the only architectural state service is `RegFile`.

Architectural state must be mutated through an explicit service call. A pure function, pure `map`, `filter`, or other pure operator may not write architectural state.

## Speculative Values

`Speculative<T>` marks a value whose correctness depends on work that has not yet been committed. Speculative values may flow through pure dataflow, but they cannot directly update architectural state.

The MVP creates speculative values with:

```trama
input |> map(fn x => speculative(x))
```

This lowers to `speculative_tag.v0.7`.

## Committed Values

`Committed<T>` marks a value that has passed an explicit commit boundary and is allowed to update architectural state when a service method requires it.

The MVP commits in stream order with:

```trama
input |> commit_in_order
```

This lowers to `commit_in_order.v0.7`.

## Why Speculative Values Cannot Write Architectural State

If speculative values could write architectural state directly, a later rollback, exception, or branch correction would have no static boundary for undoing the mutation. In asynchronous hardware this is especially dangerous because local timing can reorder when effects become physically visible.

TRAMA therefore requires an explicit commit boundary before architectural writes. A RegFile write requires `Committed<UInt<32>>`, not `Speculative<UInt<32>>` or plain `UInt<32>`.

## `commit_in_order`

`commit_in_order` consumes a `Speculative<T>` stream and produces a `Committed<T>` stream. It preserves token order.

In v0.7, `commit_in_order` is a local stream-order commit marker. It does not implement branch recovery, exceptions, reorder buffers, or global transaction protocols.

## RegFile Service

The built-in v0.7 service is:

```trama
service RegFile {
  read  : UInt<5> -> Effect<UInt<32>>
  write : UInt<5> -> Committed<UInt<32>> -> Effect<Ack>
}
```

The MVP uses a single built-in instance:

```text
regs0
```

Registers are `UInt<32>`, and register IDs are `0..31`. Special `x0` behavior is deferred.

## TNet Metadata

RegFile calls lower to `ServiceCall` nodes with:

- `service_id`
- `method`
- `effect_type`
- `ordering_domain`
- `architectural_state = true`
- `input_value_state = speculative | committed | plain`

## Obligations

The v0.7 obligations are:

- `SPECULATIVE_VALUE_CANNOT_WRITE_ARCH_STATE`
- `COMMIT_CONSUMES_SPECULATIVE`
- `COMMIT_PRODUCES_COMMITTED`
- `COMMIT_PRESERVES_ORDER`
- `REGFILE_WRITE_REQUIRES_COMMITTED_VALUE`
- `REGFILE_WRITE_UPDATES_ARCH_STATE_IN_ORDER`
- `REGFILE_READ_RETURNS_CURRENT_COMMITTED_STATE`
- `REGFILE_SERVICE_CALLS_ARE_ORDERED`

## MVP Limitations

TRAMA v0.7 does not implement:

- rollback
- branch speculation
- exceptions
- reorder buffers
- memory ordering
- cache coherence
- RISC-V
- a full CPU pipeline

## Future Work

Later versions may add rollback tokens, branch speculation, exception ordering, memory services, transactional commit, and explicit service arbitration for multiple writers.
