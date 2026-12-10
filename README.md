# TRAMA

TRAMA (Typed Resource Asynchronous Mesh Architecture) is a research compiler
for typed token-flow programs. It lowers `.trama` source to TNet, simulates the
graph, and emits SystemVerilog, verification reports, and synthesis inputs.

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
| [Asynchronous backend](docs/ASYNC_BACKEND_REFINEMENT.md) | Implemented operator cases and their verification scope |
| [Claims matrix](docs/CLAIMS_MATRIX.md) | Evidence required for correctness, timing, energy, and silicon claims |
| [Open work](docs/PENDING_WORK.md) | Remaining implementation, proof, and measurement tasks |
| [Changes](CHANGELOG.md) · [Releases](docs/RELEASING.md) | Version history, build artifacts, and release workflow |
| [Contributing](CONTRIBUTING.md) | Development setup, checks, and pull-request guidance |

The published evidence covers specific graphs, a scoped TestCPU model, and
digital layout experiments. Global TNet-to-RTL correctness, production
asynchronous timing, and calibrated hardware energy remain research work.

## Licensing status

The repository is awaiting a maintainer decision on licensing. For the
licensing implications of a public repository, see [GitHub’s licensing
guide](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository).
