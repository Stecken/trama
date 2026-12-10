# TRAMA v1.2 ASIC Flow Prototype

For the current routed flow with OpenROAD, see the
[OpenROAD physical validation workflow](tooling/OPENROAD_EDA.md).

TRAMA v1.2 adds a reproducible ASIC-flow packaging path for generated asynchronous HDL. The flow prototype gathers the generated top module, asynchronous component library, property monitors, testbench templates, constraints, and flow configuration into a single project directory suitable for synthesis experiments.

This is not a tapeout claim. The v1.2 flow is a packaging and optional tool-invocation layer with explicit timing assumptions and honest pass/skip/fail reporting.

## Scope

HDL generation produces SystemVerilog artifacts such as `top.sv`, `async_components.sv`, and `properties.sv`.

Synthesis maps RTL into a technology-independent or technology-specific netlist. TRAMA v1.2 can optionally run a syntax/synthesis-only Yosys path when available.

Place-and-route physically places cells, routes wires, and produces layout data. TRAMA v1.2 only packages project files for future P&R integration; it does not complete physical implementation.

Tapeout is a manufacturing signoff process. TRAMA v1.2 does not attempt tapeout and does not claim silicon correctness.

## Status Values

`asic_flow.json` uses these statuses:

- `generated`: project files were generated and tool execution was intentionally disabled.
- `skipped`: project files were generated, but no supported tool was available.
- `passed`: an invoked tool completed successfully.
- `failed`: an invoked tool returned a failing result.
- `inconclusive`: a tool or flow path was identified, but v1.2 could not classify the result as pass or fail.

## Project Layout

The compiler writes:

```text
build/<design>/asic/
  src/
    top.sv
    async_components.sv
    properties.sv
  tb/
    component_testbenches.sv
    tb.sv
  formal/
    component_targets.sv
  constraints/
    async_assumptions.sdc
    README_TIMING_ASSUMPTIONS.md
  flow/
    config.json
    filelist.f
    yosys_synth.ys
    run.sh
  reports/
    asic_flow.json
```

## Async Timing Assumptions

The source semantics are clockless. The backend uses bundled-data four-phase request/acknowledge channels. The generated timing-assumptions document records:

- producer drives data and request
- consumer drives acknowledge
- data remains stable during request/acknowledge transaction
- no global source clock is declared
- delay matching is not yet generated
- post-layout validation is future work

`async_assumptions.sdc` is intentionally a placeholder. It documents incomplete constraints rather than pretending that physical asynchronous timing is solved.

## Tool Discovery

TRAMA v1.2 discovers:

- `yosys`
- `openlane`
- `openlane2`

The supported automatic execution path is `yosys-only`. OpenLane project metadata may be generated, but automatic OpenLane execution is deferred in v1.2.

CLI flags:

- `--asic-flow`
- `--require-asic-flow`
- `--asic-flow-tool auto|openlane|yosys-only|none`
- `--asic-top NAME`
- `--asic-clockless true|false`

`--asic-flow` always generates the ASIC project directory. If no supported tool is available, `asic_flow.json` reports `status = "skipped"`. `--require-asic-flow` fails the compiler invocation when no supported execution path passes.

## Reports

The flow writes `asic/reports/asic_flow.json` with:

- source file
- entry function
- TRAMA version
- generated files
- requested and selected tool
- discovered tools
- status and reason
- commands run
- synthesis report paths
- area report path when available
- warnings
- limitations

`report.txt` includes an `ASIC Flow Prototype` section summarizing generated artifacts, tool status, timing assumptions, constraints, and limitations.

## Limitations

TRAMA v1.2 does not prove:

- silicon correctness
- full asynchronous physical timing correctness
- delay matching for bundled-data paths
- post-synthesis or post-layout equivalence
- metastability safety
- signoff-quality DRC/LVS/timing closure

The goal is to create a reproducible ASIC project package for experiments while keeping the current guarantees honest.
