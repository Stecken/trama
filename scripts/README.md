# Repository scripts

Run these commands from the root of a TRAMA checkout. The main entry point is [reproduce_testcpu.sh](reproduce_testcpu.sh). It runs each check in the pinned EDA environment and prints a pass or fail for every stage. The [Docker wrapper](docker_reproduce_testcpu.sh) builds the image and starts the same run.

| Directory | When to use it | Example |
| --- | --- | --- |
| [formal](formal) | Prove component, ISA and protocol properties, or check a lowering certificate | `bash scripts/formal/run_testcpu_component.sh memory` |
| [rtl](rtl) | Simulate SystemVerilog, compare observed traces with TNet and check synthesized netlists | `python3 scripts/rtl/check_async_graph_refinement.py` |
| [fpga](fpga) | Map and route the iCE40 or ECP5 designs and compare placement seeds | `bash scripts/fpga/run_program_pair_ecp5.sh` |
| [openroad](openroad) | Route ASICs, run DRC/LVS, annotate delays and estimate power | [OpenROAD commands and prerequisites](../docs/tooling/OPENROAD_EDA.md) |
| [evaluation](evaluation) | Run benchmarks, compare implementations and collect evidence from `build/` | `python3 scripts/evaluation/collect_artifact_summary.py` |
| [maintenance](maintenance) | Check documentation, prepare a version or build release packages | `python scripts/maintenance/check_doc_links.py` |

For an individual formal or RTL check, prefix the example command with `docker compose run --rm eda`. Some checks read generated files from an earlier stage. The [EDA guide](../docs/tooling/DOCKER_EDA.md) gives the execution order and the [release guide](../docs/RELEASING.md) describes the packaging environment.
