# Docker EDA Environment

TRAMA provides a pinned Linux x64 OSS CAD Suite environment so Yosys,
SymbiYosys, SMT solvers, Icarus Verilog, and Verilator are installed as one
compatible set. The image is fixed to OSS CAD Suite `2026-08-30`; do not
replace it with `latest` in validation claims.

## Build and Validate

From the repository root:

```sh
docker compose build eda
docker compose run --rm eda python3 -m trama doctor --eda-backend native -o build/docker_toolchain
docker compose run --rm eda bash scripts/reproduce_testcpu.sh
```

On WSL, Docker Desktop integration must be enabled. If the current shell was
opened before the user was added to the `docker` group, run the commands in a
new shell or prefix them with `sg docker -c '...'`.

The convenience command is:

```sh
bash scripts/docker_reproduce_testcpu.sh
```

The reproduction synthesizes, places, and routes the synchronous baseline
on iCE40 HX8K CT256 and generates a bitstream. It compares the RTL, mapped
netlist and netlist reconstructed from the routed configuration at the
`done` and `checksum` pins on each sampled cycle. This functional simulation
uses zero-delay logic. nextpnr reports timing separately for the 12 MHz target.

The programmable TestCPU also runs through the HX8K flow. Its fit report
records actual utilization and keeps placement failures visible. The two
builds have different program storage and ports, so the results characterize
implementation fit and the synchronous fixture. The programmable pair below
uses a common ECP5 target and instruction stream.

The programmable core also targets ECP5 LFE5U-85F CABGA381, speed grade 6.
The runner leaves pin placement unconstrained and uses a 12 MHz target. It
records post-route utilization, estimated timing and extracted SDF, and
compares the zero-delay mapped netlist against RTL at the public program and
debug ports on the same mixed program. The ECP5 gate simulation uses the
synthesis netlist. The SDF remains an input for future timed verification.

## Matched programmable ECP5 cores

Both variants implement the same 256-word writable program store, 1 KiB data
memory, 32 registers, branch logic, loader and debug ports. One gates the
execution clock after sampling issue enable. The synchronous variant applies
the same enable to state updates. Program loading and memory initialization
precede measurement. The public mixed program skips two wrong-path stores.
Two additional loads make both written memory words visible at the debug
ports. The checker compares the PC, redirect count and three visible registers
with the software reference after every retirement and requires stalls to
preserve them. Each profile retires nine instructions. Dense takes 9 cycles,
sparse takes 72 and burst takes 33.

```sh
docker compose run --rm eda bash scripts/fpga/run_program_pair_ecp5.sh
docker compose run --rm eda python3 scripts/fpga/sweep_program_pair_ecp5.py
```

All ten placements met the 12 MHz constraint on ECP5-85K CABGA381 speed
grade 6. Each variant used 1,050 flip-flops and 368 RAM write primitives.
The clock estimates below are the execution-domain values from nextpnr.
Pin placement was unconstrained. Functional simulation used the synthesized
ECP5 cell models. These figures describe placement variation on one device
model and the program loader was idle during execution.

| Variant | Combinational resources (seed 1) | Minimum MHz | Median MHz | Maximum MHz |
|---|---:|---:|---:|---:|
| Request edge | 6,411 | 39.51 | 39.81 | 42.91 |
| Synchronous enable | 6,270 | 38.02 | 41.01 | 41.97 |

Seeds 1 through 5 and their full results are in
`build/program_pair_ecp5/seed_sweep.json`. The default reproduction runs the
first seed and writes `build/program_pair_ecp5/report.json`.

## What This Establishes

The container makes RTL simulation, synthesis, local bounded formal checks,
and tool versions reproducible. It does not establish physical asynchronous
timing, metastability safety, post-layout equivalence, calibrated joules, or
silicon behavior. Those remain separate pending items in
`docs/PENDING_WORK.md`.

Use the pinned `physical` service for routed ASIC layouts, extracted timing,
layout-rule decks and the matched issue experiment. See the
[OpenROAD physical validation workflow](OPENROAD_EDA.md).
