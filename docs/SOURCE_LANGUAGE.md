# TRAMA v1.7 Source Language MVP

This page introduces the original source subset. See the
[advanced stream operators](ADVANCED_STREAM_OPERATORS.md) and the
[current RTL scope](ASYNC_BACKEND_REFINEMENT.md) for later additions.

TRAMA v1.7 introduces an explicit source-language front end for a small,
synthesizable subset of `.trama`.

This is an MVP, not the final TRAMA language.

## Supported Declarations

Type aliases:

```trama
type Word = UInt<32>
```

Enums:

```trama
type Op =
  | Add
  | Sub
  | And
  | Or
```

Records:

```trama
type Event = {
  id: UInt<16>,
  value: UInt<32>,
  kind: UInt<4>
}
```

Functions:

```trama
fn transform(e: Event) -> Event pure {
  {
    id: e.id,
    value: e.value * 2,
    kind: e.kind
  }
}
```

Stream pipeline entries:

```trama
fn pipeline(input: Stream<Event>) -> Stream<Event> {
  input
    |> filter(fn e => e.kind != 0)
    |> map(transform)
    |> buffer(depth = 2)
}
```

## Supported Stream Operators

- `map`
- `filter`
- `zip` / `join`
- `fork` through `let (a, b) = fork(stream)`
- `drop(stream)`
- `merge(a, b, policy = PriorityLeft|PriorityRight|Fair)`
- `buffer(depth = N)`
- `map_effect` for existing service-call examples
- existing built-ins such as `decode`, `read_operands`, `execute_alu`, and
  `commit_in_order`

## Expressions

The parser recognizes:

- names
- calls
- lambdas of the form `fn x => expr`
- simple binary expressions
- `if` expressions
- `match` expressions
- pipeline expressions

In v1.7, `match` is parsed and preserved. Deep data-level exhaustiveness and
pattern typechecking are intentionally deferred.

## Unsupported Or Limited

v1.7 does not implement:

- general recursive functions
- arbitrary higher-order runtime behavior
- full pattern/exhaustiveness checking
- full session typing in the source checker
- full effect typing beyond obvious service-call checks
- general expression evaluation or dependent refinements

Unsupported features should produce explicit diagnostics rather than silently
lowering to ambiguous hardware.
