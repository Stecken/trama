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

## What This Establishes

The container makes RTL simulation, synthesis, local bounded formal checks,
and tool versions reproducible. It does not establish physical asynchronous
timing, metastability safety, post-layout equivalence, calibrated joules, or
silicon behavior. Those remain separate pending items in
`docs/PENDING_WORK.md`.
