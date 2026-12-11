# TRAMA Specification

Typed Resource Asynchronous Mesh Architecture

Status: initial research and prototype specification

The [implemented semantics](docs/SEMANTICS.md) define the current core and
its evidence categories. The compiler uses TNet directly. TIR and THIR below
describe the target design. The [stream backend comparison](docs/STREAM_BACKENDS.md)
shows the supported clocked and ACT experiments.

TRAMA is a functional, resource-oriented language that compiles typed dataflow
programs into formally constrained asynchronous hardware networks. It is not a
traditional HDL. A TRAMA programmer describes computation, streams, resources,
effects, services, protocols, and contracts; the compiler elaborates the
handshake networks, buffers, structural HDL, tests, reports, and formal
obligations needed to implement the design.

## 1. Thesis

Asynchrony should not be manually programmed. It should emerge from compiling a
functional, typed, resource-aware language into formally constrained
asynchronous hardware.

TRAMA explores the following research question:

Can a restricted functional language with linear streams, explicit effects, and
typed protocols compile into asynchronous handshake hardware while
automatically generating useful safety and progress proofs?

The first experimental question is:

For event-driven workloads, can TRAMA-generated asynchronous hardware reduce
energy per event compared to a clock-gated synchronous baseline while
maintaining acceptable area and latency?

## 2. Scope

The first TRAMA implementation is a small synthesizable core language for
event-driven accelerators and simple streaming pipelines.

The MVP supports:

- Fixed-width integers, bits, booleans, tuples, records, and enums.
- Pure first-order functions.
- Streams of linear tokens.
- Core stream operators: `map`, `filter`, `zip`, `fork`, `join`, `merge`,
  `route`, `buffer`, `delay`, `scan`, `reduce`, and `window`.
- Bounded typed channels.
- Simple services for stateful resources.
- Explicit effects.
- Basic protocol/session typing.
- Basic linearity checking.
- Structural graph IR.
- Bundled-data four-phase handshake lowering.
- Structural SystemVerilog output.
- Testbench generation.
- Local SVA protocol assertions.
- Basic deadlock and cycle analysis.
- Human-readable compiler reports.

The MVP explicitly does not target:

- Full Bend compatibility.
- Full Haskell-style laziness.
- Unrestricted recursion.
- Unbounded dynamic allocation.
- Arbitrary higher-order runtime behavior.
- Unrestricted first-class continuations.
- Automatic synthesis of modern out-of-order CPUs.
- Full cache coherence.
- General-purpose operating system support.
- Real ASIC tapeout as the first milestone.

TRAMA should first prove that a functional typed language can generate
correct-by-construction asynchronous dataflow hardware for non-trivial
workloads.

## 3. Design Principles

1. There is no global clock in the source semantics.
2. Computation is flow of typed tokens.
3. Tokens are linear resources.
4. Communication protocols are types.
5. State mutation is an explicit effect.
6. Speculative values cannot affect committed state.
7. Arbitration is explicit.
8. Cycles require buffers, delays, initial tokens, or proofs.
9. Hardware asynchrony is generated, not hand-written.
10. Formal obligations are generated with the hardware.
11. HDL is a backend, not the programming model.
12. Energy per event matters more than peak clock frequency.
13. Determinism is the default.
14. Nondeterminism must be declared.
15. The compiler is responsible for protocol elaboration.

## 4. Semantic Model

TRAMA programs denote networks of interacting computations rather than
sequences of instructions.

Core semantic entities:

```trama
Token<T>
Stream<T>
Channel<T, Protocol, Capacity>
Node
Service
Effect<T>
Speculative<T>
Committed<T>
```

A program elaborates into a graph:

- Nodes are computations, services, routers, buffers, arbiters, and function
  units.
- Edges are typed asynchronous channels.
- Tokens are linear values flowing through the graph.
- Effects are explicit interactions with stateful services.

A node may fire when all required input tokens are available and all required
output channels can accept the resulting tokens. The source language has no
global clock and no visible request/acknowledge signals.

## 5. Source Language Overview

TRAMA source uses a readable functional pipeline style:

```trama
input
  |> filter(is_valid)
  |> map(transform)
  |> buffer(depth = 2)
```

Functions declare purity or effects:

```trama
fn f(x: UInt<32>) -> UInt<32> pure
fn g(x: UInt<32>) -> Effect<Ack>
fn h(x: Stream<Event>) -> Stream<Result>
```

Type definitions:

```trama
type Op =
  | Add
  | Sub
  | And
  | Or

type Event = {
  id: UInt<16>,
  value: UInt<32>,
  kind: UInt<4>
}
```

Pattern matching:

```trama
fn alu(x: UInt<32>, y: UInt<32>, op: Op) -> UInt<32> pure {
  match op {
    Add => x + y
    Sub => x - y
    And => x & y
    Or  => x | y
  }
}
```

Streams:

```trama
fn increment(input: Stream<UInt<32>>) -> Stream<UInt<32>> {
  input |> map(fn x => x + 1)
}
```

## 6. Types

The MVP type language contains:

```text
Type ::=
    Unit
  | Bool
  | Bit<N>
  | UInt<N>
  | SInt<N>
  | Tuple<Type...>
  | Record{field: Type...}
  | Enum{case...}
  | ADT
  | Token<Type>
  | Stream<Type>
  | Channel<Type, Protocol, Capacity>
  | Effect<Type>
  | Speculative<Type>
  | Committed<Type>
  | ServiceType
```

`Stream<T>` denotes a temporal sequence of linear tokens carrying payloads of
type `T`. `Channel<T, P, C>` is the elaborated transport form with protocol `P`
and finite capacity `C`.

Pure scalar payloads may be used freely inside one atomic pure function
evaluation. Linear ownership is enforced at token, stream, channel, and graph
composition boundaries. Returning two copies of an input token requires an
explicit `fork`.

## 7. Linear Tokens

Tokens are resources. By default, a token must be consumed exactly once.

Illegal:

```trama
fn bad(x: Token<UInt<32>>) -> (Token<UInt<32>>, Token<UInt<32>>) {
  (x, x)
}
```

Legal:

```trama
fn good(x: Token<UInt<32>>) -> (Token<UInt<32>>, Token<UInt<32>>) {
  fork(x)
}
```

Discarding a token requires `drop`, `filter`, or another explicit discarding
operator:

```trama
fn discard(x: Token<Event>) -> Unit {
  drop(x)
}
```

The linear checker must prove:

- No accidental token duplication.
- No accidental token loss.
- No double consumption.
- Explicit fanout through `fork`.
- Explicit discard through `drop` or `filter`.
- Resource ownership is preserved through graph lowering.

## 8. Streams and Operators

Core stream operators:

```trama
map     : Stream<A> -> (A -> B pure) -> Stream<B>
filter  : Stream<A> -> (A -> Bool pure) -> Stream<A>
zip     : Stream<T0> ... Stream<Tn> -> Stream<(T0, ..., Tn)>
fork    : Stream<A> -> (Stream<A>, Stream<A>)
join    : Stream<T0> ... Stream<Tn> -> Stream<(T0, ..., Tn)>
merge   : Stream<A> -> Stream<A> -> Policy -> Stream<A>
route   : Stream<A> -> (A -> K pure) -> Routes<K, A>
buffer  : Stream<A> -> Depth -> Stream<A>
delay   : Stream<A> -> Init<A> -> Stream<A>
scan    : Stream<A> -> State<S> -> (S, A -> (S, B)) -> Stream<B>
reduce  : Stream<A> -> Window -> (A, A -> A) -> Stream<A>
window  : Stream<A> -> Size -> Stream<Vector<A, Size>>
```

`filter` is a controlled discard point. It consumes exactly one input token and
produces zero or one output token.

`map` consumes exactly one input token and produces exactly one output token.

`zip` and `join` consume one token from each input and produce one tuple token.

`fork` duplicates a token explicitly and must lower to a hardware fork that
waits until every output consumer can accept the token.

`merge` is the only MVP operator that combines competing token sources. It must
declare an arbitration policy.

## 9. Pure Functions

Pure functions have no side effects and may be reordered, fused, replicated, or
optimized when semantic equivalence is preserved.

```trama
fn add(x: UInt<32>, y: UInt<32>) -> UInt<32> pure {
  x + y
}
```

Pure functions lower to combinational function units unless the backend chooses
to pipeline or decompose them. Such decomposition must preserve functional
semantics and protocol behavior.

## 10. Explicit Effects

State mutation and interaction with external resources must be explicit.

Initial effect categories:

- `State`
- `Memory`
- `IO`
- `Ordered`
- `Speculative`
- `Committed`
- `Rollback`

The MVP may represent effects simply as `Effect<T>` plus service-specific
typing rules. A later version should use effect rows or capabilities:

```trama
Effect<{State, Ordered}, Ack>
```

Invalid:

```trama
fn bad(x: UInt<32>, regs: RegFile) -> Unit pure {
  regs.write(1, x)
}
```

Valid:

```trama
fn writeback(x: Committed<Result>, regs: RegFile) -> Effect<Ack> {
  regs.write(x.rd, x.value)
}
```

The effect checker enforces:

- Pure computation is freely parallelizable.
- Stateful effects are explicit.
- Ordered effects preserve required ordering.
- Speculative values cannot modify committed state.
- Service capabilities are required for service operations.

## 11. Speculative and Committed Values

TRAMA distinguishes tentative values from architecturally committed values:

```trama
Speculative<T>
Committed<T>
```

A `Speculative<T>` value cannot directly affect committed architectural state.

Invalid:

```trama
regs.write(speculative.rd, speculative.value)
```

Valid:

```trama
commit(speculative)
  |> map_effect(fn committed =>
       regs.write(committed.rd, committed.value))
```

The MVP should model `commit` as an ordered service boundary. A later version
may add rollback tokens, branch epochs, and transaction IDs.

## 12. Services

Stateful components are modeled as services with typed asynchronous protocols.

```trama
service RegFile {
  read  : RegId -> Effect<Value>
  write : RegId -> Value -> Effect<Ack>
}
```

Services are the only way to mutate persistent hardware state. The programmer
does not directly write global variables, registers, memories, or IO pins.

Initial services:

- `RegFile`
- `Memory`
- `IOPort`
- `CommitUnit`
- `Queue`
- `Arbiter`

Each service operation elaborates to a request/response protocol endpoint.

## 13. Protocol and Session Types

Channels carry both data and protocol information:

```trama
Channel<UInt<32>, Bundled4Phase, depth = 2>
```

Protocol syntax:

```trama
protocol MemoryLoad {
  send LoadReq;
  recv LoadResp;
  end;
}

protocol RegWrite {
  send WriteReq;
  recv Ack;
  end;
}
```

The protocol checker rejects behavior such as:

- Receiving a response before sending its request.
- Sending two ordered requests without waiting for the required acknowledgement.
- Acknowledging a token that was never requested.
- Ending a session before all protocol obligations are discharged.

MVP protocols are finite-state session types. Recursive protocols may be
introduced later only when guarded and bounded by channel capacity or service
contracts.

## 14. Typestate

Some resources change usable operations over time:

```text
EmptyBuffer -> FullBuffer -> EmptyBuffer
RequestCreated -> RequestSent -> ResponseReceived -> Done
Speculative -> Committed
```

Typestate checking ensures operations are only applied in valid states. For
example, a direct buffer read is valid only when the buffer is known, assumed,
or protocol-guaranteed to be non-empty.

## 15. Refinements

The MVP supports lightweight refinements for hardware constraints:

```trama
UInt<32>
Bit<8>
Address where aligned(4)
Queue<T> where depth >= 2
Stream<T> where rate <= 1
Channel<T, P, C> where C > 0
```

Initial refinement checking should handle:

- Bit width.
- Integer ranges when statically known.
- Alignment predicates.
- Buffer capacity predicates.
- Simple rate and latency assumptions as annotations.

Refinements that cannot be discharged statically become formal assumptions or
compiler warnings, depending on severity.

## 16. Bounded Channels and Backpressure

Hardware channels are finite. Every elaborated channel has a capacity:

```trama
Stream<Event, capacity = 4>
Channel<Event, Bundled4Phase, depth = 4>
```

The compiler analyzes:

- Queue capacity.
- Cycle safety.
- Backpressure propagation.
- Boundedness.
- Possible overflow.
- Possible deadlock.

Unbounded streams are allowed only as source-level abstractions before
elaboration. The TNet and THIR representations must have explicit finite
capacities.

## 17. Cycles

Feedback cycles are allowed only with explicit storage, delay, initial tokens,
or a progress proof.

Invalid:

```text
A -> B -> C -> A
```

when the cycle has no storage and no proof.

Valid:

```trama
feedback(x, buffer = 1, init = 0)
```

or:

```trama
cycle {
  A -> B -> C -> delay(init = token0) -> A
}
```

The cycle checker must identify strongly connected components and prove or
require:

- At least one storage element or delay on cyclic paths.
- Required initial tokens for data-dependent feedback.
- No zero-capacity combinational handshake loop.
- Declared fairness assumptions for cyclic arbiters.

## 18. Arbitration and Determinism

Nondeterminism is explicit.

```trama
merge(a, b, policy = Fair)
merge(a, b, policy = Priority(a, b))
arbiter(requests, policy = RoundRobin)
```

A program without explicit arbitration, randomness, or nondeterministic external
services must produce the same output streams for the same input streams,
regardless of internal timing variations.

The compiler must report every arbitration point and policy.

## 19. Recursion and Productivity

The MVP disallows unrestricted recursion.

Allowed:

- Bounded loops.
- Structural recursion over statically bounded data.
- `map` over streams.
- `reduce` and `scan` with explicit accumulators.
- Feedback with explicit delay or buffer.

Disallowed:

- Unbounded recursion.
- Dynamic hardware generation.
- Unbounded memory allocation.
- `while` loops without termination or productivity proof.

Long-term work may add guarded recursion and productivity checking.

## 20. Continuations

TRAMA may use continuation-passing style internally. Returning a result can be
modeled as sending a token to a typed continuation channel:

```text
f(x) -> y
```

may lower conceptually to:

```text
f(x, continuation_channel)
```

The MVP does not expose unrestricted first-class continuations. Any internal
continuation must be typed, bounded, and synthesizable.

## 21. Compilation Pipeline

The intended compiler pipeline is:

```text
source.trama
  -> parser
  -> AST
  -> typechecker
  -> linearity checker
  -> effect checker
  -> session/protocol checker
  -> normalized core calculus
  -> TIR: Trama Intermediate Representation
  -> TNet: Trama Dataflow / Interaction Net IR
  -> buffer and cycle analysis
  -> THIR: Trama Handshake IR
  -> protocol elaboration
  -> formal property generation
  -> SystemVerilog / netlist generation
  -> simulation and reports
```

Each lowering stage must preserve:

- Functional semantics.
- Protocol correctness.
- Linearity.
- Effect ordering.
- Safety properties.
- Declared progress assumptions.

## 22. TIR: Typed Functional Core

TIR is a normalized typed functional IR.

Contains:

- Lambda-lifted functions.
- `let` bindings.
- Normalized pattern matching.
- Explicit stream operators.
- Explicit token operations.
- Explicit effects.
- Service calls.
- Type and refinement annotations.

Example shape:

```text
fn pipeline(input: Stream<Event>) -> Stream<Event> =
  let s0 = filter(input, classify_not_drop)
  let s1 = map(s0, transform)
  let s2 = buffer(s1, depth = 2)
  s2
```

TIR is still source-like and typed. It is the primary target for type-directed
optimization such as map fusion.

## 23. TNet: Dataflow Graph IR

TNet is a graph representation.

Contains:

- Nodes.
- Ports.
- Channels.
- Payload types.
- Protocol types.
- Capacities.
- Effects.
- Cycle annotations.
- Arbitration points.
- Source locations.

Example node schema:

```text
Node {
  id: NodeId,
  kind: Map | Filter | Join | Fork | Buffer | Service | Arbiter | FunctionUnit,
  inputs: [Port],
  outputs: [Port],
  effect: EffectSummary,
  contract: ContractRef,
  source_span: SourceSpan
}
```

Example channel schema:

```text
Channel {
  id: ChannelId,
  from: PortRef,
  to: PortRef,
  type: PayloadType,
  protocol: Protocol,
  capacity: Nat,
  ordering: Ordering,
  source_span: SourceSpan
}
```

TNet is the main representation for graph visualization, deadlock analysis,
buffer analysis, and token conservation checks.

## 24. THIR: Handshake IR

THIR is a structural protocol-level IR.

Contains:

- Request/acknowledge signals.
- Bundled data assumptions.
- C-elements.
- FIFOs.
- Joins.
- Forks.
- Merges.
- Arbiters.
- Function units.
- Routers.
- Service adapters.
- Timing assumptions.

Example THIR components:

```text
hs_join3<T0, T1, T2>
hs_fork<T, N>
hs_fifo<T, depth>
hs_map<T, U, function>
hs_filter<T, predicate>
hs_merge<T, policy>
hs_service_client<Req, Resp, protocol>
```

THIR is the direct input to SystemVerilog and formal artifact generation.

## 25. Backend Protocol

The MVP backend uses bundled-data four-phase request/acknowledge.

For each channel:

```text
data  : T
req   : Bool
ack   : Bool
```

Nominal four-phase sequence:

```text
sender places data
sender raises req
receiver samples data and raises ack
sender lowers req
receiver lowers ack
```

The backend must generate local SVA properties for legal phase sequencing.

Bundled-data timing assumptions must be explicit:

- Data must be stable before `req` is observed.
- Data must remain stable until the receiver acknowledges.
- Matched delays or conservative constraints are backend obligations, not
  source-language concepts.

Later backends may support two-phase protocols, QDI, dual-rail, micropipelines,
elastic ready/valid-like protocols, and custom asynchronous cell libraries.

## 26. Handshake Components

The initial backend component library includes:

- `Fork`
- `Join`
- `Merge`
- `Arbiter`
- `FIFO`
- `Buffer`
- `Delay`
- `CElement`
- `FunctionUnit`
- `Router`
- `Mux`
- `Demux`
- `RegisterService`
- `MemoryService`
- `CommitUnit`
- `RollbackUnit`

Lowering examples:

```text
zip(a, b, op)
  -> Join3

map(f)
  -> FunctionUnit(f) wrapped in handshake control

filter(p)
  -> FunctionUnit(p) + conditional forward/drop control

fork(x)
  -> Fork that waits for all consumers

buffer(depth = 2)
  -> FIFO(depth = 2)
```

## 27. Formal Obligations

For every accepted program, TRAMA should generate or check obligations in four
classes.

Safety:

- No output token appears without a corresponding input token.
- No token is duplicated unless `fork` is used.
- No token is discarded unless `drop`, `filter`, or another explicit discard
  point is used.
- No channel violates its protocol.
- No module consumes invalid data.
- No effect occurs without the required capability.
- No speculative value reaches committed state.
- No service receives malformed requests.

Liveness:

- If input is available and downstream can accept, progress eventually occurs
  under declared fairness assumptions.
- Every valid request eventually receives an acknowledgement under declared
  service assumptions.
- Cycles with valid buffering eventually make progress under declared fairness
  assumptions.
- Non-blocked modules do not stall forever.

Boundedness:

- Queues do not exceed declared capacity.
- Backpressure propagates correctly.
- Cycles contain sufficient buffering or proof annotations.
- Bounded channels remain bounded.

Determinism:

- Programs without explicit arbitration are deterministic.
- Explicit arbiters are the only internal source of nondeterministic ordering.

## 28. Formal Output Targets

The MVP formal outputs are:

- SVA for local handshake and protocol properties.
- A Petri-net-like graph for structural deadlock analysis.
- SMT constraints for linear token conservation and capacity checks.

Possible later outputs:

- TLA+ models.
- LTS models.
- Coq skeletons.
- Lean skeletons.
- Dedicated model checker input.

## 29. Compiler Reports

The compiler produces human-readable reports:

- Dataflow graph.
- Channel list.
- Buffer list.
- Cycle analysis.
- Arbitration points.
- Protocol summary.
- Effect summary.
- Linearity report.
- Deadlock and livelock risk report.
- Formal property summary.
- Estimated area.
- Estimated switching activity.
- Estimated energy per token when possible.

Example:

```text
Program: event_pipeline.trama

Nodes:
  input
  filter_valid
  transform
  buffer_0
  output

Channels:
  c0: Stream<Event>, depth=1, Bundled4Phase
  c1: Stream<Event>, depth=1, Bundled4Phase
  c2: Stream<Event>, depth=2, Bundled4Phase

Cycles:
  none

Arbiters:
  none

Formal:
  token conservation: proved
  protocol compliance: generated SVA
  deadlock structural check: passed
```

## 30. Optimizations

TRAMA may perform graph transformations when they preserve semantics,
linearity, effects, and protocol behavior.

Examples:

```trama
map(f) |> map(g)
```

may become:

```trama
map(fn x => g(f(x)))
```

and:

```trama
filter(p) |> filter(q)
```

may become:

```trama
filter(fn x => p(x) && q(x))
```

Candidate optimizations:

- Stage fusion.
- Dead node elimination.
- Buffer removal.
- Buffer insertion.
- Operator sharing.
- Constant folding.
- Map fusion.
- Filter fusion.
- Protocol simplification.
- Channel width minimization.

Each optimization must emit or preserve enough proof metadata for later reports.

## 31. Example: ALU

Source:

```trama
type Op =
  | Add
  | Sub
  | And
  | Or

fn alu(x: UInt<32>, y: UInt<32>, op: Op) -> UInt<32> pure {
  match op {
    Add => x + y
    Sub => x - y
    And => x & y
    Or  => x | y
  }
}

fn execute(
  a: Stream<UInt<32>>,
  b: Stream<UInt<32>>,
  op: Stream<Op>
) -> Stream<UInt<32>> {
  zip(a, b, op)
    |> map(fn (x, y, o) => alu(x, y, o))
}
```

Expected graph:

```text
a ----\
       Join3 -> ALU FunctionUnit -> output
b ----/
op ---/
```

Compiler output includes:

- Join3 node for `a`, `b`, and `op`.
- ALU function unit.
- Output channel.
- Bundled-data handshake protocol.
- SystemVerilog module.
- Testbench.
- SVA properties.

Required properties:

- Each joined tuple produces exactly one output token.
- No output occurs before all three inputs arrive.
- Input ordering is preserved.
- No token duplication.
- No token loss.

## 32. Example: Event Pipeline

Source:

```trama
type Event = {
  id: UInt<16>,
  value: UInt<32>,
  kind: UInt<4>
}

type Class =
  | Normal
  | Alert
  | Drop

fn classify(e: Event) -> Class pure {
  if e.kind == 0 {
    Drop
  } else if e.value > 1000 {
    Alert
  } else {
    Normal
  }
}

fn transform(e: Event) -> Event pure {
  {
    id: e.id,
    value: e.value * 2,
    kind: e.kind
  }
}

fn pipeline(input: Stream<Event>) -> Stream<Event> {
  input
    |> filter(fn e => classify(e) != Drop)
    |> map(transform)
    |> buffer(depth = 2)
}
```

Expected graph:

```text
Input -> Filter -> Transform -> FIFO(depth=2) -> Output
```

Required properties:

- Filter produces zero or one output per input.
- Map produces exactly one output per input.
- FIFO never exceeds depth 2 under valid backpressure.
- There are no cycles.
- Structural deadlock check passes.
- Protocol compliance SVA is generated.

## 33. Example: Controlled State Effect

Source:

```trama
type Result = {
  rd: RegId,
  value: UInt<32>
}

fn writeback(
  results: Stream<Committed<Result>>,
  regs: RegFile
) -> Stream<Ack> {
  results |> map_effect(fn r =>
    regs.write(r.rd, r.value)
  )
}
```

Invalid source:

```trama
fn bad_writeback(
  results: Stream<Speculative<Result>>,
  regs: RegFile
) -> Stream<Ack> {
  results |> map_effect(fn r =>
    regs.write(r.rd, r.value)
  )
}
```

Required compiler diagnostic:

```text
Cannot write Speculative<Result> to committed architectural state.
Required: Committed<Result>
Found: Speculative<Result>
Hint: pass the value through commit_in_order before writeback.
```

## 34. MVP Implementation Phases

Phase 1: Language core

- Parser.
- AST.
- Fixed-width types.
- Functions.
- Records.
- Enums.
- Streams.
- `map`, `filter`, `zip`, `fork`, `join`, and `buffer`.

Phase 2: Type system

- Linear token checking.
- Basic stream typing.
- Effect typing.
- Simple protocol typing.
- Capacity annotations.

Phase 3: Graph IR

- TNet graph generation.
- Node and edge representation.
- Cycle detection.
- Buffer analysis.
- Graph visualization.

Phase 4: Handshake backend

- Bundled-data four-phase protocol.
- Join.
- Fork.
- FIFO.
- Map node.
- Filter node.
- Function unit.
- Basic arbiter.

Phase 5: HDL generation

- Structural SystemVerilog output.
- Testbench generation.
- Simple simulation harness.

Phase 6: Formal artifacts

- SVA protocol assertions.
- Token conservation checks.
- Deadlock structural report.
- Bounded queue report.

Phase 7: Evaluation

- Event pipeline benchmark.
- Synchronous baseline.
- Simulation traces.
- Switching activity estimation.
- Energy, area, and latency comparison.

## 35. First Case Study

The first case study is an event-driven accelerator:

```text
input events
  -> parse
  -> classify
  -> transform
  -> aggregate
  -> emit
```

This is the preferred first target because:

- Activity is naturally sparse.
- Idle periods are common.
- Computation is stream-oriented.
- State is limited.
- Dataflow is visible.
- Energy per event is meaningful.

The evaluation should compare TRAMA-generated asynchronous hardware against a
clock-gated synchronous baseline implementing the same behavior.

## 36. Second Case Study

The second case study may be a minimal asynchronous execution pipeline:

```text
decode
  -> read operands
  -> execute ALU
  -> commit
  -> writeback
```

Start with a tiny instruction subset:

- `ADD`
- `SUB`
- `AND`
- `OR`
- `MOV`
- Optional `LOAD`
- Optional `STORE`

The goal is to demonstrate typed state effects, commit discipline, register
services, streaming instruction execution, token safety, and basic formal
guarantees.

## 37. Evaluation Methodology

Metrics:

- Energy per token.
- Energy per event.
- Idle energy.
- Average latency.
- p95 latency.
- Throughput.
- Area.
- Estimated switching activity.
- Buffer overhead.
- Protocol overhead.
- Lines of source code.
- Formal properties generated and proved.

Fair comparison requirements:

- Same functionality.
- Same input workloads.
- Same target technology when possible.
- Same optimization effort where possible.
- Clock-gated synchronous baseline where possible.

The intended claim is not that asynchronous hardware is always better. The
intended claim is that, for selected event-driven workloads, TRAMA-generated
asynchronous hardware can provide useful energy or latency/energy tradeoffs
while reducing the burden of manually designing asynchronous protocols.

## 38. Diagnostics

TRAMA diagnostics should name the violated semantic rule and suggest the
nearest valid construct.

Examples:

```text
error[E0101]: token used more than once
  --> example.trama:2:4
   |
 2 |   (x, x)
   |    ^  ^ second use of linear token
   |
hint: use fork(x) to duplicate a token explicitly
```

```text
error[E0204]: feedback cycle has no storage
  --> loop.trama:8:1
   |
   = cycle A -> B -> C -> A has no buffer, delay, initial token, or proof
hint: insert buffer(depth = 1), delay(init = ...), or provide a progress proof
```

```text
error[E0302]: protocol order violation
  --> mem.trama:14:3
   |
   = attempted to receive LoadResp before sending LoadReq
```

## 39. Research Contributions

A TRAMA paper should claim contributions conservatively:

1. A functional resource-oriented language for asynchronous hardware design.
2. A type system combining linear tokens, stream types, explicit effects, and
   protocol/session types.
3. A compiler pipeline from functional source programs to asynchronous
   handshake networks.
4. Automatic generation of formal safety and progress obligations.
5. A prototype backend generating structural SystemVerilog.
6. An evaluation against synchronous baselines on event-driven workloads.

The work should not claim that TRAMA replaces Verilog, proves all asynchronous
hardware correct, beats all synchronous ASICs, or solves metastability. It
should claim that TRAMA demonstrates a method for making a useful subset of
asynchronous hardware easier to describe, generate, and verify.

## 40. Open Design Questions

Questions for the prototype:

- Should `Stream<T>` surface capacity in source syntax, or should capacity be
  attached during elaboration unless explicitly constrained?
- Should the MVP effect system use simple service-specific checks or an effect
  row calculus from the beginning?
- How expressive should refinement types be before lowering to SMT?
- What is the smallest useful protocol type language for services?
- Which subset of SVA can be generated without committing to one simulator or
  formal tool too early?
- How should bundled-data timing assumptions be represented in reports?
- How much automatic buffer insertion is acceptable before source-level
  resource intent becomes unclear?
- What is the minimal synchronous baseline generator needed for fair
  evaluation?

## 41. One-Sentence Definition

TRAMA is a functional, resource-oriented language that compiles typed dataflow
programs into formally constrained asynchronous hardware networks.

## 42. Abstract

TRAMA is a proposed programming language and compiler methodology for designing
asynchronous hardware from typed functional dataflow programs. Instead of
exposing designers to low-level handshake protocols, TRAMA models computation as
networks of linear tokens flowing through typed channels and services. The
language combines linear types, stream processing, protocol/session types,
explicit effects, and interaction-net-inspired compilation to generate
asynchronous handshake networks together with formal safety and progress
obligations. By making token ownership, state mutation, arbitration, and
buffering explicit at the language level, TRAMA aims to reduce the difficulty of
designing correct asynchronous circuits while preserving their potential
energy-efficiency advantages. The initial prototype targets event-driven
accelerators and generates structural SystemVerilog, testbenches, protocol
assertions, and deadlock-analysis artifacts for comparison against synchronous
baselines.
