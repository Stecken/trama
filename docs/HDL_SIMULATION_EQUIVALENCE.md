# HDL simulation equivalence

TRAMA compares the simulator’s outputs with values sampled from the generated
DUT. The harness drives four-phase request and acknowledge transactions,
allows the data cone to settle, and checks that a pending output stays stable
until acknowledgment. The comparison is about accepted words and their order.

## Run a comparison

Use a supported fixture and Icarus Verilog (`iverilog` and `vvp`).

```sh
python -m trama compile examples/elastic_route.trama --entry elastic_route --simulate examples/elastic_route.inputs.json --require-hdl-sim -o build/elastic_route
```

Add `--require-post-synth-sim` to run the same comparison against the Yosys
netlist. The reports are `equivalence.json` and
`asic/reports/post_synth_equivalence.json` in the output directory.

For the supported deterministic graphs, the checker compares each output
stream and its token count. Each supported Counter also reports
its service state. The TestCPU request-stream harness compares acknowledgments,
all 32 registers, and all 256 aligned data words. Program-driven control flow
has a separate retirement comparison.

For supported merge graphs, two legal firing orders can yield different
output sequences. The checker uses the following decision when comparing
the captured transactions. The [refinement guide](ASYNC_BACKEND_REFINEMENT.md)
describes the replay algorithms and their bounds.

```mermaid
flowchart TD
    capture["Sample accepted RTL or netlist words"] --> match{"Match the reference trace and state?"}
    match -->|Yes| pass["Comparison passes"]
    match -->|No| replay{"Eligible for TNet schedule replay?"}
    replay -->|No| fail["Report mismatch"]
    replay -->|Yes| search["Look for a complete legal firing schedule"]
    search -->|Witness found| pass
    search -->|No legal schedule| fail
    search -->|Search bound reached| incomplete["Report incomplete comparison"]
```

## Interpret the result

- `passed` means the sampled DUT transactions matched the TNet fixture.
- `failed` means the DUT, simulator, or comparison exposed a failure.
- `skipped` records a reason such as a missing tool, an unsupported graph
  fixture, or a comparison that requires a different harness.

`--require-hdl-sim` gives the command a failing exit status whenever the
comparison does not pass. The checker compares completed transactions under a
fixture. The [backend refinement notes](ASYNC_BACKEND_REFINEMENT.md) describe
the proofs and assumptions. The [OpenROAD guide](tooling/OPENROAD_EDA.md)
covers extracted timing and layout evidence separately.
