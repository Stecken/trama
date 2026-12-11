# OpenROAD physical validation

The `physical` Compose service pins OpenROAD Flow Scripts by image digest. It
mounts the source tree read-only and writes to `build/openroad`. The `eda`
service provides the pinned RTL and gate-level simulation tools.

Run from the repository root. The two CPU routes can take several minutes each.

```sh
docker compose run --rm eda python3 -m trama compile examples/scalar_dataflow.trama --entry scalar_dataflow -o build/scalar_dataflow
docker compose run --rm eda sby -f -d build/scalar_dataflow_formal formal/scalar_dataflow.sby
docker compose run --rm physical bash /workspace/scripts/run_openroad_layouts.sh all
docker compose run --rm physical bash /workspace/scripts/run_openroad_drc.sh
docker compose run --rm physical bash /workspace/scripts/export_nangate_models.sh
docker compose run --rm physical bash /workspace/scripts/run_openroad_measurements.sh timing
docker compose run --rm eda bash scripts/run_scalar_routed_timing.sh
docker compose run --rm eda bash scripts/run_asic_issue_activity.sh
docker compose run --rm physical bash /workspace/scripts/run_openroad_measurements.sh power
docker compose run --rm physical bash /workspace/scripts/run_openroad_measurements.sh sweep
docker compose run --rm eda python3 scripts/collect_openroad_evidence.py
docker compose run --rm eda python3 scripts/collect_reproduction_manifest.py
```

The layout runner also accepts `request`, `scalar`, `sky130`, or `pair`. Each
layout produces a routed ODB, GDS, mapped Verilog, SDC, and extracted SPEF under
`build/openroad/results`. The collector writes `build/openroad/evidence.json`.
Routing violations, layout-rule violations and LVS are reported individually.
The DRC count uses the individual items in the KLayout report database.
The Nangate45 flow reports LVS as unsupported. The Sky130HD result uses the
platform's DRC and LVS decks. Pass design names to the DRC runner to check
only those layouts.

## Generated bundled-data circuit

The example filters out zero, forks a byte, applies modular addition and XOR,
then joins the two results from that same input. For a retained input, the
predicate keeps request and acknowledge connected to the fork and join. Both
arms receive identical requests, and each combinational map forwards request
and acknowledge while transforming its data. The join therefore emits exactly
one ordered pair for the retained input. For a rejected input the filter
acknowledges locally and holds the downstream request low. Under the four-phase
source/sink contract, a new input can enter after the previous request and
acknowledge return low, so induction over transactions preserves output order.

The formal harness verifies the data and handshake equations for every byte
and handshake value. The TNet regression verifies ordered output for every
byte. For an implemented scalar `UInt<N>` map, the simulator and emitted
datapath use arithmetic modulo `2^N`. The routed timing simulation uses all
256 bytes and annotates cell and wire delays from the extracted SDF.

In Nangate45, the measured maximum data propagation was **0.215 ns** and the
minimum request propagation was **1.080 ns**, giving **0.865 ns** of separation
under the SDC constraints. The fastest request observed in the SDF simulation
was **1.079 ns**. The Sky130HD layout passed the independent DRC and LVS decks
and reported positive setup and hold slack. These results cover this circuit,
its constraints, and the supplied technology corners.

## Routed TestCPU request interface

The Nangate45 route produced setup and hold slacks of **20.559 ns** and
**0.116 ns** for the 50 ns request clock model. The sampled asynchronous reset
endpoints reported **45.3 ns** of recovery slack and **0.584 ns** of removal
slack. A functional simulation of the routed netlist passed initial reset,
reset between transactions, and resumption. The KLayout deck reported **27
antenna violations** on metal layers 3 through 6. Metastability characterization
and validation on physical hardware remain open.

## Matched issue experiment

Both variants use the same TestCPU architectural state RTL, 32 registers, a
256-word data store, instruction input and debug ports. The variant called
`request` gates the issue clock using an enable sampled on the falling edge.
The baseline keeps the clock running and uses the same sampled enable to
guard architectural writes. Both use the same 20 MHz source clock, Nangate45
typical library, SDC and flow effort. Instruction fetch and redirection run in
the reference before replay, so the experiment measures the issue mechanism.

For the logical issue interface, start with equal memory contents and reset
both register files. At each source rising edge, the sampled enable is the
same in both variants. With enable low, the gated variant has no rising edge
and the baseline suppresses writes. With enable high, both apply the same
architectural transition to the same state and input word. Reset clears both
register files and suppresses memory writes. Induction proves equality at
each issue boundary for any input stream that meets the setup, hold and reset
contract.

Each capture replays 112 instructions from the mixed program and checks every
register and touched memory word against the reference. The capture excludes
memory initialization and debug readback. OpenSTA annotates the normalized
gate-level VCD on the extracted layout and reports average power in watts.
Energy per instruction is average power multiplied by capture duration and
divided by the number of committed instructions.

| Event profile | Issue rate (M instr/s) | Request power (mW) | Baseline power (mW) | Request energy (pJ/instr) | Baseline energy (pJ/instr) |
|---|---:|---:|---:|---:|---:|
| Dense | 20.000 | 4.128 | 4.066 | 206.4 | 203.3 |
| Sparse | 2.500 | 2.045 | 3.896 | 817.9 | 1558.3 |
| Burst | 5.138 | 2.353 | 3.916 | 458.0 | 762.2 |

Standard-cell area was 100,916 µm² for request and 100,841 µm² for baseline.
The independent DRC deck reported 7 antenna violations for request and 11
for baseline.
The baseline clock group used about 0.953 mW at all three rates. The request
clock group varied from about 0.955 mW in dense replay to 0.191 mW in sparse
replay. The power reports also attribute sequential and combinational energy
and separate internal power, switching and leakage.

With the routing held fixed, the static timing sweep found **10 ns** to be
the shortest sampled period with nonnegative setup and hold slack for both
variants. Setup slack at 10 ns was 0.09 ns for request and 0.37 ns for
baseline. Both violated setup at 8 ns. The power measurements use 50 ns.

Each variant used one layout and deterministic captures. The results estimate
average power at the tested condition. Calibrated energy, peak power, maximum
sustainable throughput, p99 latency, and sensitivity to physical timing,
buffers and contention are open criteria under the [evaluation protocol](../EVALUATION_PROTOCOL.md).

The same captures can be partitioned into four equal-duration windows per
profile. Each window begins with its inherited VCD state. The evidence reports
the maximum of the four average-power estimates and the window length. This
method measures variation at that temporal resolution.

| Event profile | Window length (ns) | Request maximum window average (mW) | Baseline maximum window average (mW) |
|---|---:|---:|---:|
| Dense | 1,400 | 4.138 | 4.066 |
| Sparse | 11,200 | 2.046 | 3.896 |
| Burst | 5,450 | 2.357 | 3.917 |

```sh
docker compose run --rm eda python3 scripts/split_issue_activity.py
docker compose run --rm physical bash /workspace/scripts/run_openroad_window_power.sh
docker compose run --rm eda python3 scripts/collect_openroad_evidence.py
```

## Isolated asynchronous component area

Run the same Nangate45 mapping and floorplan for four FIFO capacities, both
arbitration configurations, and the TestCPU branch-control logic.

```sh
docker compose run --rm physical bash /workspace/scripts/run_openroad_async_components.sh
docker compose run --rm physical bash /workspace/scripts/run_openroad_drc.sh elastic_depth_1 elastic_depth_2 elastic_depth_4 elastic_depth_8 transactional_merge_0 transactional_merge_1 testcpu_control_area
docker compose run --rm eda python3 scripts/collect_openroad_evidence.py
```

| Component | Standard-cell area (µm²) | Yosys wall time (s) | Independent DRC items |
|---|---:|---:|---:|
| 32-bit FIFO, depth 1 | 292.068 | 0.49 | 0 |
| 32-bit FIFO, depth 2 | 487.312 | 0.38 | 1 |
| 32-bit FIFO, depth 4 | 880.194 | 0.46 | 0 |
| 32-bit FIFO, depth 8 | 1657.180 | 0.43 | 0 |
| 32-bit fixed-priority merge | 198.170 | 0.41 | 0 |
| 32-bit fair merge | 204.554 | 0.41 | 0 |
| TestCPU branch control | 251.370 | 0.60 | 0 |

The depth-two FIFO marker is a metal-5 antenna violation. All seven layouts
had zero detailed-router violations. Each runtime is one observed mapping
stage. The experiment uses a virtual timing reference and does not establish
closure for local event clocks, physical arbitration, or power of the
stateful components in a composed pipeline.

### Depth-two FIFO layout verification

In the 120 × 120 µm Nangate45 floorplan, a 60.085 µm metal-5 segment
produced an antenna ratio of 320.45 against a deck limit of 300. Rerouting
the same 32-bit RTL on a 96 × 96 µm die cleared the violation. The table above
uses the original floorplan for the four-depth area comparison.

| Platform and die | Standard-cell area (µm²) | Detailed-route violations | Independent DRC items | LVS |
|---|---:|---:|---:|---|
| Nangate45, 96 × 96 µm | 479.332 | 0 | 0 | Deck unavailable |
| Sky130HD, 160 × 160 µm | 2,457.36 | 0 | 0 | Extracted and schematic netlists match |
| Nangate45, 96 × 96 µm, set/reset control | 483.056 | 0 | 0 | Deck unavailable |
| Sky130HD, 160 × 160 µm, set/reset control | 2,426.08 | 0 | 0 | Extracted and schematic netlists match |

```sh
docker compose run --rm physical bash /workspace/scripts/run_openroad_fifo_layouts.sh
docker compose run --rm physical bash /workspace/scripts/export_nangate_models.sh
docker compose run --rm eda python3 scripts/check_fifo_routed_timing.py
docker compose run --rm eda python3 scripts/collect_openroad_evidence.py
```

The four `layouts` entries record route results, independent deck checks and
GDS paths. All builds use the same virtual 50 ns interface constraint.

### Timed FIFO backpressure and reset

In the compact Nangate45 layout with inferred transparent latches, a blocked
request can reach the latch data before its enable closes. The routed
simulation observed the output change before the consumer acknowledged it.
To reproduce the failing comparison, pass `elastic_depth_2_compact` to
`scripts/check_fifo_routed_timing.py`.

The ASIC option `-DTRAMA_ASIC_SR_CONTROL` selects cross-coupled NOR equations
with separate set and clear conditions for the local request and acknowledgment.
The routed test presents 256 distinct 32-bit words per case. It checks the
data at the request edge, monitors the complete stall interval, then holds
two more words pending, resets the FIFO and verifies delivery of a fresh word.

| Receiver delay before acknowledgment (ns) | p99 request-to-offer latency, SDF minimum (ns) | p99, SDF maximum (ns) |
|---:|---:|---:|
| 1 | 0.715 | 0.718 |
| 8 | 15.268 | 15.277 |
| 24 | 47.268 | 47.277 |

Latency runs from the producer raising the input request to the corresponding
output request. Each p99 is the nearest-rank percentile of 256 observations
from one deterministic layout run. The six logs and `latency.json` live under
`build/openroad/measurements/elastic_depth_2_sr`. The timing run uses the two
delay entries from a typical Nangate45 extraction with cell and interconnect
delays annotated. Icarus skips 68 sequential `TIMINGCHECK` blocks per run.
Setup, hold, recovery, removal, other PVT conditions and metastability still
require independent verification. Sky130HD evidence here covers layout DRC
and LVS.
