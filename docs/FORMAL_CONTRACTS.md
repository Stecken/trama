# TRAMA v1.6 Formal Contracts

TRAMA v1.6 defines explicit formal contracts for the primitive dataflow and
asynchronous components used by generated TNet graphs. These contracts are not
claims of full-chip correctness. They are local, traceable descriptions of what
each primitive is allowed to consume, produce, order, buffer, duplicate, drop, or
arbitrate.

## Contract Model

Each primitive contract records:

- inputs and outputs
- token behavior
- allowed token ratio
- ordering behavior
- backpressure behavior
- whether nondeterminism is present
- safety properties
- liveness assumptions
- boundedness assumptions
- unsupported properties

The compiler emits `contracts.json` for every design. Each instance entry
contains the lowered TNet node ID, node kind, primitive name, semantic versions
where available, and the primitive contract.

## Covered Primitives

v1.6 registers contracts for:

- `source`
- `sink`
- `map`
- `function_unit`
- `filter`
- `fork2`
- `join2`
- `join3`
- `merge2`
- `fifo`
- `buffer`
- `delay`
- `route`
- `arbiter`
- `drop`

Some primitives, such as `delay`, `route`, and `arbiter`, are registered before
the source language exposes them broadly. This keeps the formal vocabulary
stable as the compiler grows.

## Generated Formal Artifacts

When formal output is requested, TRAMA writes primitive-level files under
`build/<design>/formal/`, including files such as:

- `fifo_safety.sv`
- `buffer_safety.sv`
- `join2_safety.sv`
- `join3_safety.sv`
- `fork2_safety.sv`
- `merge2_safety.sv`
- `map_safety.sv`
- `filter_safety.sv`
- `minipipe_safety.sv` when a minimal execution pipeline is present
- matching `.sby` files for SymbiYosys

If SymbiYosys is unavailable, the files are still generated and `formal.json`
uses `status = skipped_tool_missing`. TRAMA must not report a formal pass unless
an external formal tool actually ran and returned a pass.

## Safety Versus Liveness

The v1.6 contracts focus on bounded safety:

- no output without required input
- no FIFO underflow
- no FIFO overflow
- no undeclared duplication
- no undeclared merge
- no fork upstream acknowledgement before downstream obligations are met or stored
- no join output before all inputs are available

Unbounded liveness is harder because it depends on fairness, environment
behavior, downstream availability, and sometimes physical timing. v1.6 records
liveness as assumptions or unsupported properties unless a bounded harness
actually checks a finite approximation.

## What Is Proven

If `sby` is available and a generated harness passes, TRAMA has checked the
bounded local contract represented by that harness. It has not proven:

- post-synthesis behavior
- physical bundled-data delay matching
- metastability freedom
- full asynchronous progress
- full equivalence between source semantics and silicon

These limits are intentionally visible in `formal.json` and `report.txt`.
