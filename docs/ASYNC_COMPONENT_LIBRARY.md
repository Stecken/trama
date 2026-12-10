# TRAMA v1.1 Async Component Library

The [current asynchronous backend](ASYNC_BACKEND_REFINEMENT.md) has elastic
storage, transactional fork and rendezvous, held merge grants, stateful scalar
and grouping operators, and observed RTL/netlist comparisons. The v1.1 notes
below describe the original shells.

TRAMA v1.1 introduces a small reusable asynchronous SystemVerilog component library. The goal is to start grounding backend HDL emission in named components with explicit contracts rather than emitting only ad-hoc graph comments.

The library is still an MVP. It is not post-synthesis proven, not silicon-proven, and not a replacement for a production asynchronous standard-cell library.

## Purpose

The component library provides a stable backend vocabulary for TNet lowering:

- `async_buffer`
- `async_fork2`
- `async_join2`
- `async_join3`
- `async_drop`
- `async_merge2_priority`
- `async_merge2_fair`
- `async_map_shell`
- `async_filter_shell`

Each component has:

- a source `.sv` file under `trama/rtl/`
- a local protocol contract
- a monitor or formal hook where practical
- generated testbench compatibility through `tb.sv`
- generated formal target stubs under `build/.../formal/`
- traceable obligations in `properties.sv`, `formal.json`, and `report.txt`

## Common Channel Interface

The MVP channel interface is:

```systemverilog
data
req
ack
```

For every channel:

- the producer drives `data` and `req`
- the consumer drives `ack`
- a transfer is represented by `req && ack`
- `data` must remain stable while a request is waiting for acknowledgement
- the protocol is bundled-data four-phase request/acknowledge

## MVP Protocol

TRAMA v1.1 uses bundled-data four-phase request/acknowledge as the component protocol. The source language remains protocol-independent, but the generated backend library assumes:

1. producer presents stable data
2. producer raises `req`
3. consumer raises `ack` when it accepts
4. producer lowers `req`
5. consumer lowers `ack`

The generated `properties.sv` monitors assert local protocol intent where the skeleton can expose monitor signals.

## Component Contracts

`async_buffer` forwards a bounded stream position and records depth as a parameter. v1.1 treats depths greater than one as contractual metadata in the structural shell.

`async_fork2` duplicates one input token to two outputs. It acknowledges the input only when both outputs acknowledge.

`async_join2` and `async_join3` wait for all inputs, concatenate input data in source order, and acknowledge inputs when the output transfer is accepted.

`async_drop` explicitly consumes a token and produces no output.

`async_merge2_priority` selects one of two valid inputs according to a declared priority policy.

`async_merge2_fair` is currently a deterministic behavioral shell with an explicit limitation. Full fair arbitration is deferred.

`async_map_shell` and `async_filter_shell` provide protocol shells for pure function and predicate nodes. The actual function/predicate datapath remains abstract in v1.1.

## Structural vs Behavioral

Structurally implemented in v1.1:

- buffer shell
- fork2
- join2
- join3
- drop
- priority merge
- map shell
- filter shell

Behavioral or abstract in v1.1:

- fair merge policy
- arbitrary pure map datapaths
- arbitrary filter predicates
- stateful services and processor-like stages

These behavioral areas are reported explicitly.

## Timing Assumptions

The library assumes:

- bundled data is valid before `req` is asserted
- data remains stable until the request/acknowledge transaction completes
- downstream backpressure is represented by withholding `ack`
- local combinational request/acknowledge shells are eventually embedded in a delay-safe implementation

## Generated Artifacts

When the compiler emits HDL, it writes:

- `top.sv`
- `async_components.sv`
- `component_testbenches.sv`
- `properties.sv`
- `tb.sv`

`top.sv` instantiates component-library modules when a TNet node has a supported component mapping. `async_components.sv` bundles the source files from `trama/rtl/`.
`component_testbenches.sv` contains per-component smoke-test templates for
library-level work.

When `--formal` is requested, TRAMA also writes:

- `formal/component_targets.sv`
- `formal/local_contracts.sv`
- `formal/properties_formal_top.sv`
- `formal/trama_formal.sby`
- `formal.json`

## Limitations

TRAMA v1.1 does not prove:

- post-synthesis correctness
- silicon timing correctness
- metastability safety
- complete delay-insensitive behavior
- full fair arbitration correctness
- production-quality asynchronous cell implementation

The purpose of v1.1 is to create a reusable, named, traceable backend component layer that future versions can strengthen.
