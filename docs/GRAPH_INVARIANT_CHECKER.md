# Graph Invariant Checker

TRAMA v2.9 adds a TRAMA-native graph invariant checker. It runs on the lowered
TNet graph before HDL, synthesis, or external formal tools are involved.

The checker is intentionally static. It is not a replacement for HDL
simulation, SymbiYosys harnesses, synthesis, or the TestCPU reference
interpreter. Its job is to reject or flag graph shapes that would undermine the
methodology before later tools see them.

## Producer And Consumer Invariants

Every channel must connect exactly one declared output port to one declared
input port. A missing node, wrong port direction, or typo in a port name is a
graph invariant failure.

The current graph model represents a channel as one producer and one consumer.
Fanout, discard, and merge are only legal when represented by explicit resource
operators.

## No Implicit Fanout

One output port may not drive multiple consumers. A graph that needs to
duplicate a token must use an explicit `fork` operator with distinct output
ports.

This keeps duplication visible in token accounting, formal obligations, and
activity/energy reports.

## No Implicit Merge

One input port may not be driven by multiple producers. A graph that needs to
select between streams must use an explicit merge or arbitration operator.

This keeps arbitration policy visible and prevents hidden nondeterminism.

## No Unbuffered Cycle

Feedback cycles must include an explicit buffering point or remain separately
proven by a future progress model. In v2.9, a cycle without an explicit
`Buffer`, `Delay`, or FIFO-like node is reported as a graph invariant failure.

This check is conservative. It does not prove liveness or deadlock freedom; it
only prevents obviously unbuffered feedback from masquerading as a normal
acyclic pipeline.

## Explicit Arbitration Points

Many-to-one stream selection must be represented by an explicit arbitration
node. A `Merge` node must carry a declared policy, such as priority ordering,
so later reports and harnesses can identify the arbitration point.

## Effect Ordering Domains

Effectful service calls must name:

- `service_id`
- `service_type`
- `method`
- `effect_type`
- `ordering_domain`

For built-in state services, the ordering domain is currently expected to be
`service:<service_id>`. This makes calls to the same service instance auditable.

## Service Single-Writer Constraints

In v2.9, an architectural state service may have only one visible writer in the
lowered graph unless future versions add an explicit graph-level arbitration
model for multiple writers.

This applies to `RegFile.write` and `MemoryService.write`.

## Speculative-To-Committed Boundary Constraints

`SpeculativeTag` nodes must produce speculative values. `Commit` nodes must
consume speculative values and produce committed values. Architectural state
writes must receive committed values.

The graph checker does not prove that every possible runtime token is correct;
it verifies that the static pipeline exposes the intended boundary.

## Architectural State Write Constraints

Architectural state writes must be explicit `ServiceCall` nodes to a supported
state service method. For v2.9, the supported write methods are:

- `RegFile.write`
- `MemoryService.write`

Both require `Committed<T>` inputs.

## Generated Artifacts

Every CLI compile emits:

- `graph_invariants.json`
- `graph_invariants.md`

`report.txt` includes a Graph Invariants section with status, check counts,
failed diagnostics, and limitations. The artifact summary script includes the
TestCPU graph invariant status.

## Limitations

The graph invariant checker does not prove:

- full TestCPU correctness
- HDL/TNet equivalence
- liveness or fairness
- silicon timing closure
- real power or energy
- unbounded formal properties

Those claims remain tied to their existing evidence lanes: simulation/reference
comparison, HDL simulation, synthesis reports, bounded formal harnesses, and
abstract activity/energy evaluation.
