# OpenROAD physical validation

The `physical` Compose service pins OpenROAD Flow Scripts by image digest. It
mounts the source tree read-only and writes to `build/openroad`. The `eda`
service provides the pinned RTL and gate-level simulation tools.

```mermaid
flowchart TD
    inputs["RTL, constraints and target library"] --> route["Synthesize, place and route"]
    route --> gds["GDS layout"]
    gds --> rules["DRC and platform-dependent LVS"]
    route --> parasitics["Extracted parasitics"]
    parasitics --> sta["Static timing analysis"]
    route --> gates["Routed netlist"]
    gates --> activity["Simulate workload and record VCD"]
    activity --> power["Estimate power with Liberty and SPEF"]
    parasitics --> power
```

Run from the repository root. The two CPU routes can take several minutes each.

```sh
docker compose run --rm eda python3 -m trama compile examples/scalar_dataflow.trama --entry scalar_dataflow -o build/scalar_dataflow
docker compose run --rm eda sby -f -d build/scalar_dataflow_formal formal/scalar_dataflow.sby
docker compose run --rm physical bash /workspace/scripts/openroad/run_openroad_layouts.sh all
docker compose run --rm physical bash /workspace/scripts/openroad/run_openroad_drc.sh
docker compose run --rm physical bash /workspace/scripts/openroad/export_nangate_models.sh
docker compose run --rm physical bash /workspace/scripts/openroad/run_openroad_measurements.sh timing
docker compose run --rm eda bash scripts/openroad/run_scalar_routed_timing.sh
docker compose run --rm eda bash scripts/openroad/run_asic_issue_activity.sh
docker compose run --rm physical bash /workspace/scripts/openroad/run_openroad_measurements.sh power
docker compose run --rm physical bash /workspace/scripts/openroad/run_openroad_measurements.sh sweep
docker compose run --rm eda python3 scripts/openroad/collect_openroad_evidence.py
docker compose run --rm eda python3 scripts/evaluation/collect_reproduction_manifest.py
```

The layout runner also accepts `request`, `scalar`, `sky130`, or `pair`. Each
layout produces a routed ODB, GDS, mapped Verilog, SDC, and extracted SPEF under
`build/openroad/results`. The collector writes `build/openroad/evidence.json`.
Routing violations, layout-rule violations and LVS are reported individually.
The DRC count uses the individual items in the KLayout report database.
The Nangate45 flow reports LVS as unsupported. The Sky130HD result uses the
platform's DRC and LVS decks. Pass design names to the DRC runner to check
only those layouts.

## Three Sky130HD cell corners

The original scalar layout meets the 5 ns minimum request delay at the
typical corner. At fast silicon, −40 °C and 1.95 V, request propagation drops
to 3.48 ns. The request still trails the slowest data path by 2.814 ns, but it
misses the specified request minimum by 1.52 ns. A second placement and route
uses an 8.5 ns implementation target at typical conditions. Both layouts are
verified against the original 4 ns maximum data delay and 5 ns minimum request
delay. The guardbanded layout has zero KLayout DRC markers and matching LVS.

| Cell corner | Original request slack (ns) | Revised max data (ns) | Revised min request (ns) | Revised request slack (ns) |
| --- | ---: | ---: | ---: | ---: |
| FF, −40 °C, 1.95 V | −1.52 | 0.667 | 6.11 | 1.11 |
| TT, 25 °C, 1.80 V | 0.17 | 1.03 | 9.08 | 4.08 |
| SS, 100 °C, 1.60 V | 5.07 | 1.97 | 17.70 | 12.70 |

Each run uses its layout's extracted nominal SPEF. This is a forward timing
check under the fixture's interface assumptions. Receiver hold time, hazards,
local variation, interconnect corners and analog arbitration require other
checks. The minimum revised request-minus-data separation is 5.443 ns.

First generate the scalar RTL and the original Sky130HD layout using the
commands above. On the host, extract the three Liberty files with a
zstd-capable tar. The runner checks the SHA-256 of each Liberty file before
starting OpenROAD. The pinned archive comes from the [Ciel Sky130 release](https://github.com/fossi-foundation/ciel-releases/releases/tag/sky130-ff08c23db8359afce3f134c454e7930586d0641c).

```sh
out=build/openroad/measurements/scalar_sky130_pvt
lib=sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__
mkdir -p "$out"
curl -fL https://github.com/fossi-foundation/ciel-releases/releases/download/sky130-ff08c23db8359afce3f134c454e7930586d0641c/sky130_fd_sc_hd.tar.zst -o build/openroad/sky130_hd_corners.tar.zst
tar -xf build/openroad/sky130_hd_corners.tar.zst -C "$out" "${lib}ff_n40C_1v95.lib" "${lib}tt_025C_1v80.lib" "${lib}ss_100C_1v60.lib"
docker compose run --rm physical bash /workspace/scripts/openroad/run_openroad_layouts.sh sky130_guardband
docker compose run --rm physical bash /workspace/scripts/openroad/run_scalar_pvt.sh
docker compose run --rm physical bash /workspace/scripts/openroad/run_openroad_drc.sh scalar_sky130_guardband
python scripts/openroad/check_scalar_pvt.py
```

## Routed programmable PC visibility

With the two programmable Nangate45 layouts available, the following commands
measure the eight observable PC outputs and record their bounds in
`program_pc_visibility` in `build/openroad/evidence.json`.

```sh
docker compose run --rm physical bash /workspace/scripts/openroad/run_openroad_measurements.sh program_outputs
python scripts/openroad/collect_openroad_evidence.py
```

For an enabled retirement that changes the PC, OpenSTA times the rising source
clock at the input port through its propagated clock tree, the register and
the path to each debug output. Across the eight bits, earliest and latest
arrival are **0.561–0.720 ns** for request-edge issue and **0.546–0.675 ns**
for synchronous issue. The 32 min/max path reports use the typical library
and each routed design's SPEF. These bounds describe when a PC change becomes
visible after the clock edge. The workload retirement intervals below also
include waiting for issue and execution of the instruction sequence.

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
docker compose run --rm eda python3 scripts/openroad/split_issue_activity.py
docker compose run --rm physical bash /workspace/scripts/openroad/run_openroad_window_power.sh
docker compose run --rm eda python3 scripts/openroad/collect_openroad_evidence.py
```

## Isolated asynchronous component area

Run the same Nangate45 mapping and floorplan for four FIFO capacities, both
arbitration configurations, and the TestCPU branch-control logic.

```sh
docker compose run --rm physical bash /workspace/scripts/openroad/run_openroad_async_components.sh
docker compose run --rm physical bash /workspace/scripts/openroad/run_openroad_drc.sh elastic_depth_1 elastic_depth_2 elastic_depth_4 elastic_depth_8 transactional_merge_0 transactional_merge_1 testcpu_control_area
docker compose run --rm eda python3 scripts/openroad/collect_openroad_evidence.py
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
docker compose run --rm physical bash /workspace/scripts/openroad/run_openroad_fifo_layouts.sh
docker compose run --rm physical bash /workspace/scripts/openroad/export_nangate_models.sh
docker compose run --rm eda python3 scripts/openroad/check_fifo_routed_timing.py
docker compose run --rm eda python3 scripts/openroad/collect_openroad_evidence.py
```

The four `layouts` entries record route results, independent deck checks and
GDS paths. All builds use the same virtual 50 ns interface constraint.

### Timed FIFO backpressure and reset

In the compact Nangate45 layout with inferred transparent latches, a blocked
request can reach the latch data before its enable closes. The routed
simulation observed the output change before the consumer acknowledged it.
To reproduce the failing comparison, pass `elastic_depth_2_compact` to
`scripts/openroad/check_fifo_routed_timing.py`.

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

## Area of complete designs

The matched programmable TestCPUs have a 256 × 59-bit instruction store,
256 × 32-bit data store, and the same architectural interface. The generated
`merged_counter` stream pipeline arbitrates two 32-bit producers, buffers
the declared channels, and returns the updated shared counter. Both CPU
variants and the complete generated stream pipeline are mapped using the
same Nangate45 typical Liberty file and Yosys/ABC settings.

```sh
docker compose run --rm eda python3 scripts/rtl/check_async_graph_refinement.py
docker compose run --rm physical bash /workspace/scripts/openroad/measure_program_pair_area.sh
docker compose run --rm eda python3 scripts/openroad/collect_openroad_evidence.py
```

The default reproduction already generates the merged-counter workload.
The area runner reads its `top.sv` and component bundle under
`build/async_graph_refinement/merged_counter`.

| Design | Hierarchical area (µm²) | Flat area (µm²) | Hierarchical / flat mapping time (s) |
|---|---:|---:|---:|
| Programmable request edge | 208,538.148 | 189,351.036 | 18.82 / 60.05 |
| Programmable synchronous enable | 208,535.488 | 189,363.006 | 17.09 / 58.22 |
| Two inputs, merge and counter | 1,197.798 | 1,186.892 | 0.55 / 0.33 |

In the generated pipeline, the three channel FIFOs use 656.754 µm², the
arbiter uses 68.362 µm² and the counter with its response slot uses
472.682 µm². These sum to the complete hierarchical design. The CPU memory
module uses 79,936.990 µm² in each variant, the register-state module's own
logic uses 10,371.872 µm², the ALU uses 644.518 µm², its instruction-step
wrapper adds 246.316 µm², and branch control uses 127.680 µm². The remaining
area includes program storage, fetch, redirects and clock or issue control.
The two CPUs use single-issue execution and instantiate no transactional
merge or stream FIFOs. All values here are mapped cell area before placement.
`build/openroad/evidence.json` includes peak memory, CPU time, tool version,
library digest, exclusive module area and the independent flat mapping.

## Contention between two producers

The 32-bit merge test drives two different payloads and skews the right
request relative to the left by −2000, −500, −100, −25, 0, 25, 100, 500 or
2000 ps. Each case runs 32 pairs, stalls the consumer for 8 ns per offer,
and checks the data at the output request edge and throughout the stall.
It checks for overlapping input acknowledgments, wrong-source acknowledgment,
duplicates and loss. The two original area layouts completed 7 of 36 cases.
The other cases exposed an output request that preceded the selected data.

The Nangate45 option `TRAMA_NANGATE45_MERGE_DELAY` places 24 inverters on the
output request path. The three layouts below use the same 80 × 80 µm die.
Each passed all 18 combinations of skew and minimum/maximum delay entries
from the typical extracted SDF, with zero routing and deck DRC violations.
The p99 values are nearest-rank statistics over 64 request-to-offer times
per case and include waiting behind the other producer.

| Policy | Standard-cell area (µm²) | Range of per-case p99 (ns) |
|---|---:|---:|
| PriorityLeft | 195.510 | 9.594–11.713 |
| PriorityRight | 195.510 | 9.601–11.648 |
| Fair | 202.426 | 9.597–11.721 |

For the maximum-delay entries, advancing the right request by 500 ps made
it win the first grant in all 32 pairs for every policy. At simultaneous
pin arrival, PriorityLeft and Fair granted the left first and PriorityRight
granted the right first. Both sources drained in every round. These samples
characterize digital arrival skew under this traffic pattern. Analog
metastability, simultaneous-contender resolution time and other PVT corners
remain unmeasured. The JSON reports record omitted sequential timing checks.

```sh
docker compose run --rm physical bash /workspace/scripts/openroad/run_openroad_merge_layouts.sh
docker compose run --rm physical bash /workspace/scripts/openroad/export_nangate_models.sh
docker compose run --rm eda python3 scripts/openroad/check_merge_routed_contention.py --matched
```

The report is `build/openroad/measurements/merge_contention_matched.json`.
To reproduce the original failures, run the isolated component flow, then
`scripts/openroad/run_openroad_measurements.sh merge` in the physical service and
`scripts/openroad/check_merge_routed_contention.py` in the EDA service. The checker
returns a failing exit status for the original layouts.

## Matched programmable ASICs

Both designs load the same program into their own instruction memory, fetch
by PC, execute two taken branches, and read back the two data words written
by the mixed workload. They use the same Nangate45 typical library, Yosys
mapping effort, ORFS flow, 35% target utilization and two 50 ns clocks.
The program loader operates while reset is asserted and is idle during
execution. The constraints put it in a separate clock group. The source
clock runs for every offered issue slot in both variants. One implementation
gates the execution clock and the other uses an issue enable on state
updates. This experiment compares those two implementations of the ISA.

```sh
docker compose run --rm physical bash /workspace/scripts/openroad/run_openroad_program_pair.sh
docker compose run --rm physical bash /workspace/scripts/openroad/run_openroad_drc.sh program_request program_baseline
docker compose run --rm physical bash /workspace/scripts/openroad/export_nangate_models.sh
docker compose run --rm eda python3 scripts/rtl/check_program_pair.py build/openroad/program_pair_sim --nangate build/openroad
docker compose run --rm eda python3 scripts/rtl/check_program_pair.py build/openroad/program_pair_latency --nangate build/openroad --latency-workload
docker compose run --rm physical bash /workspace/scripts/openroad/measure_program_pair_power.sh
docker compose run --rm physical bash /workspace/scripts/openroad/run_openroad_measurements.sh program_sweep
docker compose run --rm eda python3 scripts/openroad/collect_openroad_evidence.py
docker compose run --rm eda python3 scripts/evaluation/compare_testcpu.py
```

Before capturing activity, the testbench initializes every program word,
uses ordinary instructions to initialize all data words, resets the registers,
and installs the mixed program. The three captures include only the program
execution and the two memory readback instructions. Both routed netlists run
in the same Icarus testbench. A software reference checks the visible
registers, PC and redirect count at every retirement. The checker also
requires a stalled cycle to preserve the observed state. OpenSTA combines
each run's VCD with that variant's extracted parasitics and Liberty power
model. The functional VCD uses zero-delay gates, so the power estimate
excludes delay-induced glitches.

| Implementation | Routed standard-cell area (µm²) | Setup / hold slack at 50 ns (ns) | Shortest passing sampled period (ns) |
|---|---:|---:|---:|
| Request edge | 216,080 | 21.393 / 0.094 | 9.00 |
| Synchronous enable | 229,112 | 21.253 / 0.094 | 8.55 |

Across 17 fixed-layout STA samples, both pass at 9 ns. At 8.55 ns the
synchronous design has 0.04 ns setup slack and the request-edge design
has −0.05 ns. Both fail setup at 8.50 ns. These are samples of source-clock
timing with the loader at 50 ns. Routing completed with zero detailed-router
violations on both designs. KLayout found 24 antenna violations on the
request-edge layout (11 on metal 2, 7 on metal 3 and 2 each on metals 4–6).
The baseline had 31 (12 on metal 2, 15 on metal 3 and 2 each on metals 5–6).
The router reported that the library had no diode with LEF class
`CORE ANTENNACELL` for automatic repair. The Nangate45 platform supplies
no LVS deck.

| Profile | Nine retirements in | Throughput (M instr/s) | Mean power, request / sync (mW) | Energy, request / sync (pJ/instr) |
|---|---:|---:|---:|---:|
| Dense | 450 ns | 20.00 | 9.758 / 10.407 | 487.90 / 520.37 |
| Sparse | 3,600 ns | 2.50 | 7.523 / 9.892 | 3,009.05 / 3,956.67 |
| Burst | 1,650 ns | 5.45 | 7.895 / 9.981 | 1,447.49 / 1,829.79 |

Each VCD annotates 321,110 request-edge pins or 372,346 synchronous pins.
OpenSTA reports 2,834 and 2,668 unannotated pins respectively. The loader
clock has zero transitions during each window. Estimated energy per
instruction falls by 6.2%, 24.0% and 20.9% for the request-edge design
across those profiles. The 10% energy threshold is crossed in the sparse and
burst samples. The experiment has one ASIC placement per variant.

The separate load/store loop runs 64 iterations with a dependent branch.
The testbench checks 260 retirements per profile, including two final
readbacks. For the first instruction it starts the timer after reset and
program loading. For each later instruction it measures from the previous
verified retirement. Both netlists see the same issue signal, run at 50 ns,
and produce the expected state at the same sample. The intervals include
waiting for issue and use the routed netlists with zero gate delays.

| Issue profile | Intervals | Median (ns) | p99 (ns) | Maximum (ns) |
|---|---:|---:|---:|---:|
| Dense | 260 | 50 | 50 | 50 |
| Sparse | 260 | 400 | 400 | 400 |
| Burst | 260 | 50 | 650 | 650 |

The burst trace contains 196 intervals of 50 ns and 64 of 650 ns.
The report records every interval and uses the nearest-rank percentile.
Physical propagation latency, maximum sustainable throughput, instantaneous
peak power, replicated ASIC statistics and energy calibration remain open.
