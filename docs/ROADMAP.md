# TRAMA roadmap

The [changelog](../CHANGELOG.md) records implemented milestones. The
[open-work catalog](PENDING_WORK.md) tracks remaining items and their
completion criteria. Use the [claims matrix](CLAIMS_MATRIX.md) to interpret
individual checks.

## Current milestone

TRAMA 2.12.0 includes transactional asynchronous RTL, observed RTL and
netlist comparisons, scoped TestCPU proofs, and reproducible FPGA and
OpenROAD experiments. The [release notes](releases/v2.12.0.md) summarize the
evidence.

## Sequence of remaining work

1. Extend the TNet-to-RTL refinement to scheduler and capacity behavior,
   arbitrary supported functions, shared services, and TestCPU composition.
2. Implement remaining backend operators, characterize arbitration and
   asynchronous interfaces, and establish timing for composed hardware.
3. Compare the full programmable implementations with matched workloads and
   constraints. Quantify throughput, latency, power, and costs, then validate
   physical claims with a prototype and calibrated measurements.
4. Extend compatibility with existing Verilog, SystemVerilog, and OpenLane
   projects after the preceding work.

The [release workflow](RELEASING.md) describes the verification and
distribution steps for a version.
