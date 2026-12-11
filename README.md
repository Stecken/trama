# TRAMA

TRAMA (Typed Resource Asynchronous Mesh Architecture) is a research compiler
for typed token-flow programs. It lowers `.trama` source to TNet, simulates the
graph, and emits SystemVerilog, verification reports, and synthesis inputs.

```mermaid
flowchart TD
    source["TRAMA source"] --> tnet["Type-check and lower to TNet"]
    tnet --> sim["Simulate tokens and service state"]
    tnet --> rtl["Generate SystemVerilog"]
    tnet --> act["Generate ACT CHP for supported linear streams"]
    act --> prs["Synthesize bundled-data production rules"]
    prs --> compare
    rtl --> dut["Simulate RTL or a Yosys netlist"]
    sim --> compare["Compare accepted output transactions"]
    dut --> compare
```

## Quick start

Use Python 3.10 or newer and run these commands from a clone of the repository.

```sh
python -m pip install -e .
trama --version
trama compile examples/elastic_route.trama --entry elastic_route --simulate examples/elastic_route.inputs.json -o build/elastic_route
```

The example routes unsigned words, discards one branch, seeds a delay, and
drains an elastic FIFO. Inspect `build/elastic_route/simulation.json` for the
output stream, `tnet.json` for the graph, and `top.sv` with
`async_components.sv` for the generated hardware. The same command is
available as `python -m trama`.

```mermaid
flowchart LR
    input["Input byte"] --> route{"Below 128?"}
    route -->|Yes| delay["Delay seeded with 7"]
    route -->|No| drop["Drop"]
    delay --> fifo["FIFO, depth 3"]
    fifo --> map["Add 1"]
    map --> output["Output byte"]
```

The seed makes `8` the first output. The fixture's first input, `200`, goes to
the drop branch. The next input, `1`, reaches the map and produces `2`.

## Verify the emitted hardware

With Icarus Verilog and Yosys on your path, compare the observed port
transactions at RTL and after synthesis.

```sh
trama compile examples/elastic_route.trama --entry elastic_route --simulate examples/elastic_route.inputs.json --require-hdl-sim --require-post-synth-sim -o build/elastic_route
```

TRAMA writes `equivalence.json` and
`asic/reports/post_synth_equivalence.json`. For the available tools and EDA
backends on your computer, run `trama doctor`.

## Reproduce the TestCPU artifact

The Docker setup runs Python tests, simulator and RTL comparisons, formal
checks, and FPGA synthesis and routing with the pinned EDA environment.
The OpenROAD experiments use a separate Compose service.

```sh
docker compose build eda
docker compose run --rm eda bash scripts/reproduce_testcpu.sh
```

The reproduction writes `build/artifact_summary.md` and
`build/reproduction_manifest.json`. See the [EDA setup](docs/tooling/DOCKER_EDA.md)
and the [OpenROAD workflow](docs/tooling/OPENROAD_EDA.md).

## Documentation

| Start here | What you will find |
| --- | --- |
| [Documentation index](docs/README.md) | Language, model, hardware backend, and tool guides |
| [Specification](SPEC.md) | Architectural goals and semantic conventions |
| [Implemented semantics](docs/SEMANTICS.md) | Which values can be copied, when a join can block, and how to read a proof result |
| [Alternative stream backends](docs/STREAM_BACKENDS.md) | Compile one unsigned stream pipeline to asynchronous RTL, clocked RTL and ACT CHP |
| [Asynchronous backend](docs/ASYNC_BACKEND_REFINEMENT.md) | Implemented operator cases and their verification scope |
| [Matched programmable CPUs](docs/tooling/OPENROAD_EDA.md#matched-programmable-asics) | Routed ASIC area, timing and workload energy estimates for both issue mechanisms |
| [Claims matrix](docs/CLAIMS_MATRIX.md) | Evidence required for correctness, timing, energy, and silicon claims |
| [Open work](docs/PENDING_WORK.md) | Remaining implementation, proof, and measurement tasks |
| [Changes](CHANGELOG.md) · [Releases](docs/RELEASING.md) | Version history, build artifacts, and release workflow |
| [Contributing](CONTRIBUTING.md) | Development setup, checks, and pull-request guidance |
| [Repository scripts](scripts/README.md) | Entry points for simulation, proofs, FPGA, OpenROAD, evaluation and releases |

The published evidence covers specific graphs, a scoped TestCPU model, and
digital layout experiments. Global TNet-to-RTL correctness, production
asynchronous timing, and calibrated hardware energy remain research work.

## License

TRAMA is licensed under the [Apache License 2.0](LICENSE).
