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
implementation fit and the synchronous fixture. The common-workload physical
performance and power comparison remains open.

The programmable core also targets ECP5 LFE5U-85F CABGA381, speed grade 6.
The runner leaves pin placement unconstrained and uses a 12 MHz target. It
records post-route utilization, estimated timing and extracted SDF, and
compares the zero-delay mapped netlist against RTL at the public program and
debug ports on the same mixed program. The ECP5 gate simulation uses the
synthesis netlist. The SDF remains an input for future timed verification.

## What This Establishes

The container makes RTL simulation, synthesis, local bounded formal checks,
and tool versions reproducible. It does not establish physical asynchronous
timing, metastability safety, post-layout equivalence, calibrated joules, or
silicon behavior. Those remain separate pending items in
`docs/PENDING_WORK.md`.

Use the pinned `physical` service for routed ASIC layouts, extracted timing,
layout-rule decks and the matched issue experiment. See the
[OpenROAD physical validation workflow](OPENROAD_EDA.md).
